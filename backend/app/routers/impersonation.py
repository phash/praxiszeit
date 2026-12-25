"""Read-only Impersonation ("Login als …", #370).

An admin may view the app from an employee's perspective (dashboard, calendar,
etc.) to reproduce reports or test the UI. The session is **strictly read-only**
(``ImpersonationReadOnlyMiddleware`` blocks every write) so no action can ever be
falsely attributed to the employee — the legal core of #370 (§16 ArbZG /
Willenserklärungen). Each session is logged in ``impersonation_sessions`` for
DSGVO Art. 5(2) accountability.

Two endpoints:
* ``POST /api/admin/users/{user_id}/impersonate`` (admin only) — start a session,
  returns a read-only impersonation access token (``imp`` claim = the admin).
* ``POST /api/admin/impersonate/end`` — end the current session. Callable *with
  the impersonation token* (the effective role is ``employee``, so it must NOT be
  admin-gated); whitelisted in the read-only middleware.
"""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session, aliased

from app.database import get_db
from app.models import User, UserRole, ImpersonationSession
from app.middleware.auth import get_current_user, require_admin
from app.schemas.user import UserListResponse
from app.services import auth_service
from app.services.timezone_service import now_local
from app.config import settings
from datetime import datetime, timedelta, timezone

router = APIRouter(prefix="/api/admin", tags=["impersonation"])


def impersonation_token_lifetime() -> timedelta:
    """Ein Impersonation-Token lebt so lange wie ein Access-Token und wird nie
    erneuert (``create_access_token``)."""
    return timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)


def _aware(dt: datetime) -> datetime:
    # SQLite liefert naive UTC-Werte, PostgreSQL timestamptz.
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def effective_ended_at(session: ImpersonationSession, now: datetime | None = None):
    """Audit 2026-11-07 (S1-08): Ende einer Sitzung fuer das Protokoll — das
    gespeicherte Ende oder, wenn der Tab einfach geschlossen wurde, der Ablauf
    des Tokens (spaetestens dann war der Zugriff vorbei). Offen nur, solange das
    Token noch gilt."""
    expiry = _aware(session.started_at) + impersonation_token_lifetime()
    if session.ended_at is not None:
        return min(_aware(session.ended_at), expiry)
    now = now or datetime.now(timezone.utc)
    return expiry if now >= expiry else None


def close_expired_impersonation_sessions(db: Session, tenant_id, impersonator_id=None) -> int:
    """S1-08: offene Sitzungen mit abgelaufenem Token schliessen
    (``ended_at`` = Ablauf des Tokens). Aufgerufen beim naechsten Login des
    Admins. Mandantenfilter Pflicht (F-026; der Login laeuft im
    Superadmin-Kontext). Rueckgabe: Anzahl geschlossener Zeilen."""
    now = datetime.now(timezone.utc)
    q = db.query(ImpersonationSession).filter(ImpersonationSession.ended_at.is_(None))
    q = q.filter(ImpersonationSession.tenant_id == tenant_id) if tenant_id is not None else \
        q.filter(ImpersonationSession.tenant_id.is_(None))
    if impersonator_id is not None:
        q = q.filter(ImpersonationSession.impersonator_id == impersonator_id)
    closed = 0
    for session in q.all():
        end = effective_ended_at(session, now)
        if end is not None:
            session.ended_at = end
            closed += 1
    return closed


def _decode_bearer(request: Request) -> dict | None:
    """Decode the request's bearer token (already authenticated upstream)."""
    token = auth_service.bearer_token(request.headers.get("authorization"))
    if token is None:
        return None
    return auth_service.decode_token(token)


@router.post("/users/{user_id}/impersonate")
def start_impersonation(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Start a read-only impersonation session for an employee.

    Only non-admin users of the caller's own tenant can be impersonated.
    """
    target = (
        db.query(User)
        .filter(User.id == user_id, User.tenant_id == current_user.tenant_id)
        .first()
    )
    if not target:
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")
    if target.id == current_user.id:
        raise HTTPException(status_code=400, detail="Sie können sich nicht selbst impersonieren.")
    if target.role == UserRole.ADMIN:
        raise HTTPException(
            status_code=403,
            detail="Administrator:innen können nicht impersoniert werden — nur Mitarbeiter:innen.",
        )
    if not target.is_active:
        raise HTTPException(status_code=400, detail="Benutzer ist deaktiviert.")

    session = ImpersonationSession(
        tenant_id=current_user.tenant_id,
        impersonator_id=current_user.id,
        target_id=target.id,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    tenant_id_str = str(current_user.tenant_id) if current_user.tenant_id else None
    token = auth_service.create_access_token(
        user_id=str(target.id),
        role=target.role.value,
        token_version=target.token_version,
        tenant_id=tenant_id_str,
        impersonator_id=str(current_user.id),
        impersonation_session_id=str(session.id),
        # Security-Audit 2026-07-25 (F2): bindet das Token an die Admin-Session.
        # Logout / set-password / Rollenwechsel des Admins bumpen token_version
        # und entwerten damit auch das Impersonation-Token sofort.
        impersonator_token_version=current_user.token_version or 0,
    )
    # Spec 11.1: wie der Login.
    from app.services import calculation_service
    from app.services.timezone_service import today_local
    calculation_service.attach_work_blocks_today(db, [target], today_local())
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": UserListResponse.model_validate(target),
    }


@router.get("/impersonation-sessions")
def list_impersonation_sessions(
    limit: int = Query(200, ge=1, le=500),  # R3-E2-01: Grenzen sichtbar, außerhalb → 422
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """#370: the DSGVO Art. 5(2) accountability log — who viewed the app as whom,
    and when. Admin-only, tenant-scoped (RLS + F-026), most recent first."""
    imp = aliased(User)
    tgt = aliased(User)
    rows = (
        db.query(ImpersonationSession, imp, tgt)
        .join(imp, ImpersonationSession.impersonator_id == imp.id)
        .join(tgt, ImpersonationSession.target_id == tgt.id)
        .filter(ImpersonationSession.tenant_id == current_user.tenant_id)
        .order_by(ImpersonationSession.started_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": str(s.id),
            "impersonator_name": f"{a.first_name} {a.last_name}".strip() or a.username,
            "target_name": f"{t.first_name} {t.last_name}".strip() or t.username,
            "started_at": s.started_at,
            # S1-08: Tab geschlossen → Ende = Ablauf des Tokens (ohne Schreiben im GET).
            "ended_at": effective_ended_at(s),
        }
        for s, a, t in rows
    ]


@router.post("/impersonate/end")
def end_impersonation(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """End the active impersonation session (idempotent).

    Must be reachable *with the impersonation token* (effective role = employee),
    so it is only ``get_current_user``-gated and whitelisted in the read-only
    middleware. The session id is the token's ``imp_sid`` claim; the token is
    already authenticated by ``get_current_user``.
    """
    payload = _decode_bearer(request) or {}
    sid = payload.get("imp_sid")
    if not sid:
        raise HTTPException(status_code=400, detail="Keine aktive Impersonation-Session.")

    session = (
        db.query(ImpersonationSession)
        .filter(
            ImpersonationSession.id == sid,
            ImpersonationSession.tenant_id == current_user.tenant_id,
        )
        .first()
    )
    if session and session.ended_at is None:
        session.ended_at = now_local()
        db.commit()
    return {"message": "Impersonation beendet."}
