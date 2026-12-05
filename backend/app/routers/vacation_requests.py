from fastapi import APIRouter, Depends, HTTPException, Request, status, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from app.core.limiter import limiter
from app.services.date_filters import date_in_year, date_in_month
from typing import List, Optional
from datetime import datetime, timezone, date

from app.database import get_db
from app.models import User, UserRole, Absence, AbsenceType, TimeEntryAuditLog, WorkingHoursChange
from app.models.vacation_request import VacationRequest, VacationRequestStatus
from app.middleware.auth import get_current_user
from app.schemas.vacation_request import VacationRequestCreate, VacationRequestResponse, VacationRequestUpdate
from app.services.timezone_service import today_local
from app.services import settings_service
from app.services.closure_split_service import rebook_freed_closure_days, resplit_year_closures
# #219: single shared VR-enricher (was duplicated here as a per-item N+1 copy of
# admin_vacations._enrich_vr_responses). _enrich = thin single-item alias.
from app.routers.admin_helpers import (
    _enrich_vr_response as _enrich, _enrich_vr_responses, ensure_vacation_budget,
    lock_user_row,
)
from app.routers.absences import _MASKED_ABSENCE_TYPES, OVERTIME_HOURS_DETAIL, _assert_employee_may_book_range

router = APIRouter(prefix="/api/vacation-requests", tags=["vacation-requests"])

VR_NOT_FOUND = "Urlaubsantrag nicht gefunden"


def _mask_health_data(request: Request, responses: list) -> list:
    """#514: unter Impersonation („Login als …") Anträge mit sensiblem Typ
    (``absences._MASKED_ABSENCE_TYPES``, hier nur „Sonstiges") als "absent"
    ohne Notiz und Ablehnungsgrund — wie ``/absences/``."""
    if not getattr(request.state, "is_impersonating", False):
        return responses
    masked_values = {t.value for t in _MASKED_ABSENCE_TYPES}
    return [
        r.model_copy(update={"absence_type": "absent", "note": None, "rejection_reason": None})
        if r.absence_type in masked_values else r
        for r in responses
    ]



def _assert_request_range_allowed(
    db: Session, target_user: User, acting_user: User, start: date, end: date,
    absence_type: Optional[str], hours: float, *, check_range: bool,
) -> None:
    """abw-03/abw-12: Antragsweg spiegelt die Guards von ``create_absence``.

    * Überstundenausgleich ohne Stunden → 400 (``hours = 0`` buchte 0-h-Zeilen).
    * ``check_range``: Mitarbeitende (nicht die Verwaltung) beantragen keine
      vergangenen Tage / abgeschlossenen Jahre (S1-01 → Änderungsantrag), und
      eine bestehende Abwesenheit im Zeitraum scheitert schon hier statt erst
      bei der Genehmigung (409)."""
    if (absence_type or "vacation") == "overtime" and float(hours) <= 0:
        raise HTTPException(status_code=400, detail=OVERTIME_HOURS_DETAIL)
    if not check_range:
        return
    if acting_user.role != UserRole.ADMIN:
        _assert_employee_may_book_range(db, acting_user, start, end)
    # Nur Tage prüfen, die die Genehmigung wirklich bucht (Mo–Fr ohne Feiertage/
    # ``free``-Sondertage, ``admin_vacations.review_vacation_request``): eine
    # Alt-Abwesenheit an einem Wochenende/Feiertag blockiert den Antrag nicht.
    from app.services import calculation_service
    candidates = calculation_service.request_workday_candidates(
        db, target_user.tenant_id, start, end)
    existing = db.query(Absence).filter(
        Absence.tenant_id == target_user.tenant_id,  # F-026
        Absence.user_id == target_user.id,
        Absence.date.in_(candidates),
    ).order_by(Absence.date).first() if candidates else None
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            # api-01: ohne Art — unter Impersonation (#514) verriet sie sonst
            # Gesundheitsdaten (Art. 9), und der englische Enum-Wert stand im Toast.
            detail=f"Am {existing.date.strftime('%d.%m.%Y')} existiert bereits eine Abwesenheit.",
        )


def _load_own_vr_locked(db: Session, request_id: str, current_user: User) -> VacationRequest:
    """Den EIGENEN Antrag gesperrt laden — fremd oder unbekannt → 404 VOR jeder
    Sperre (Spec 16.2 Nr. 8, Gesamtreview B3; Muster ``time_entries.update_time_entry``).

    Bis dahin lud ``FOR UPDATE`` die Zeile, bevor die Eigentümerprüfung griff:
    die ID eines Antrags der Kollegin sperrte deren Zeile — und wartete, solange
    die Verwaltung sie gerade genehmigte. Die Wartezeit verriet als
    Timing-Orakel, dass die ID existiert; #120 verbirgt das nur in Statuscode
    und Text. Der Eigentümer eines Antrags ist unveränderlich, ein ungesperrter
    Lesezugriff genügt deshalb für die Prüfung. Eine unbekannte ID bricht an
    derselben Stelle ab — sonst kostete sie einen Zugriff mehr als eine fremde.
    """
    owner_id = db.query(VacationRequest.user_id).filter(
        VacationRequest.id == request_id,
        VacationRequest.tenant_id == current_user.tenant_id,  # F-026
    ).scalar()
    if owner_id is None or str(owner_id) != str(current_user.id):
        # #120: 404 statt 403 — ein fremder (Same-Tenant-)Antrag wird wie ein
        # unbekannter behandelt (gleiche Meldung wie "not found").
        raise HTTPException(status_code=404, detail=VR_NOT_FOUND)
    # #511: Anker-Sperre auf der eigenen Benutzerzeile VOR der Antragszeile —
    # Reihenfolge Benutzer → Antrag wie in allen Buchungspfaden. Das Zurückziehen
    # bucht seitdem Betriebsferientage nach (``rebook_freed_closure_days`` →
    # ``_create_closure_absences`` sperrt die Benutzerzeile); erst danach zu
    # sperren, verklemmte sich mit einer gleichzeitigen Genehmigung.
    lock_user_row(db, current_user.tenant_id, current_user.id)
    vr = (
        db.query(VacationRequest)
        .filter(
            VacationRequest.id == request_id,
            VacationRequest.tenant_id == current_user.tenant_id,  # F-026
            VacationRequest.user_id == current_user.id,
        )
        .with_for_update()
        .first()
    )
    if not vr:
        # Rückversicherung: zwischen Eigentümer-Lesen und Sperre gelöscht.
        raise HTTPException(status_code=404, detail=VR_NOT_FOUND)
    return vr


def format_vacation_request_audit_text(vr: VacationRequest) -> str:
    """Compact one-line representation of a vacation request for audit logs.

    Used as `old_note` / `new_note` payload on edit/cancel events. Note is
    truncated to 200 chars to keep audit-log queries cheap. The `|`
    separator is also stripped from the note so users can't forge fake
    audit-row shapes via log injection (CWE-117).
    """
    end = vr.end_date if vr.end_date else vr.date
    note = (vr.note or "").replace("\n", " ").replace("|", "/").strip()[:200]
    text = (
        f"vacation_request {vr.id} | "
        f"{vr.date}..{end} | "
        f"{vr.absence_type or 'vacation'} | "
        f"{float(vr.hours):.2f}h"
    )
    if note:
        text += f" | {note}"
    return text


def apply_vacation_request_patch(
    db: Session,
    vr: VacationRequest,
    data: "VacationRequestUpdate",
    target_user: User,
    acting_user: User,
) -> VacationRequestResponse:
    """Shared edit logic for the MA + Admin PATCH endpoints.

    Caller is responsible for:
      * loading `vr` with `with_for_update()` and a tenant filter,
      * verifying status == PENDING,
      * authorising the actor (owner check for MA, role check for Admin),
      * resolving `target_user` (== current user for MA, == vr owner for
        Admin) so validation runs against the right account.

    This helper handles the actual mutation + audit. Inputs are
    normalised (notes stripped, hours rounded) so trivially-different
    payloads don't flood the audit log (CWE-117 amplification + DSGVO
    Art. 5(1)(c) data minimisation).
    """
    old_audit_text = format_vacation_request_audit_text(vr)
    old_date = vr.date

    # Apply patch. model_fields_set distinguishes "field absent" (keep DB)
    # from "field=null" (clear nullable). Inputs are normalised before any
    # equality compare so " x " vs "x" doesn't trigger a spurious audit.
    fields_set = data.model_fields_set
    new_date = data.date if "date" in fields_set and data.date is not None else vr.date
    new_end_date = data.end_date if "end_date" in fields_set else vr.end_date
    if "hours" in fields_set and data.hours is not None:
        new_hours = round(float(data.hours), 2)
    else:
        new_hours = round(float(vr.hours), 2)
    if "note" in fields_set:
        new_note = (data.note or "").strip() if data.note is not None else None
    else:
        new_note = vr.note
    new_absence_type = data.absence_type if "absence_type" in fields_set and data.absence_type is not None else vr.absence_type
    # Release-Review 1.18.2: half_day ist im Edit jetzt führbar (vorher gar nicht
    # im Schema) — der Merge folgt dem Muster der übrigen Felder.
    new_half_day = bool(
        data.half_day if "half_day" in fields_set and data.half_day is not None else vr.half_day
    )

    no_change = (
        new_date == vr.date
        and new_end_date == vr.end_date
        and new_hours == round(float(vr.hours), 2)
        and (new_note or None) == (vr.note or None)
        and new_absence_type == vr.absence_type
        and new_half_day == bool(vr.half_day)
    )
    if no_change:
        return _enrich(vr, db)

    effective_end = new_end_date if new_end_date else new_date
    if effective_end < new_date:
        raise HTTPException(status_code=400, detail="Enddatum muss nach dem Startdatum liegen")
    # Same bound as the POST path: an approved request overwrites time entries
    # per workday — a PATCH must not be able to silently extend to an unbounded span.
    if (effective_end - new_date).days > 366:
        raise HTTPException(status_code=400, detail="Der Zeitraum darf maximal ein Jahr umfassen")
    # Release-Review 1.18.2: dieselbe Einzeltag-Regel wie im Create-Schema
    # (``validate_half_day_single_day``), hier gegen den EFFEKTIVEN Zustand.
    # Ohne sie kam ein halber Tag über den Bearbeiten-Dialog zu einem Zeitraum,
    # und die Genehmigung buchte JEDEN Werktag als halben Tag: 5 freie Tage für
    # 2,5 Urlaubstage, an jedem Tag ein halbes Tagessoll unabgedeckt.
    if new_half_day and effective_end != new_date:
        raise HTTPException(
            status_code=400,
            detail="Halbe Tage sind nur für Einzeltage möglich",
        )
    if target_user.first_work_day and new_date < target_user.first_work_day:
        raise HTTPException(status_code=400, detail="Datum liegt vor dem ersten Arbeitstag")
    if target_user.last_work_day and effective_end > target_user.last_work_day:
        raise HTTPException(status_code=400, detail="Datum liegt nach dem letzten Arbeitstag")

    _assert_request_range_allowed(
        db, target_user, acting_user, new_date, effective_end, new_absence_type, new_hours,
        check_range=(new_date != vr.date or new_end_date != vr.end_date))

    other_pending = db.query(VacationRequest).filter(
        VacationRequest.id != vr.id,
        VacationRequest.user_id == target_user.id,
        VacationRequest.tenant_id == vr.tenant_id,
        VacationRequest.status == VacationRequestStatus.PENDING.value,
        VacationRequest.date <= effective_end,
    ).all()
    for e in other_pending:
        e_end = e.end_date if e.end_date else e.date
        if e_end >= new_date:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Offener Urlaubsantrag für Zeitraum {e.date}–{e_end} existiert bereits",
            )

    if new_absence_type == "vacation":
        from app.services import calculation_service
        # #196: tagebasiert pruefen (konsistent mit POST-Pfad / create_absence /
        # review_vacation_request). half_day ist seit 1.18.2 im Edit aenderbar →
        # new_half_day. Kandidaten-Tage (Feiertage + 'free'-Sondertage raus,
        # AC-11/F-10) und Kosten (0-h-Tage raus R1-3, Modus je Datum #431,
        # Halbtags-Sondertag 0,5 #394) kommen aus denselben Helfern wie die
        # Genehmigung und die Anzeige „Arbeitstage" (#496) — ohne die
        # Feiertags-Bereinigung meldete der PATCH faelschlich „nicht genuegend
        # Urlaubstage" fuer Zeitraeume, die die Genehmigung nie verbraucht.
        year_cache: dict = {}
        candidates = calculation_service.request_workday_candidates(
            db, vr.tenant_id, new_date, effective_end, year_cache=year_cache
        )
        # Fix-Welle 4 #3: EINMAL je Anfrage laden statt je Tag eine Query in
        # ``get_schedule_for_date`` (F-026: tenant-gefiltert).
        wh_changes = calculation_service.user_wh_changes(db, target_user)
        # Nur Jahre mit Kosten > 0 (Gesamtreview 1.20 B5, Nachzug).
        ensure_vacation_budget(
            db, target_user, candidates, new_half_day,
            wh_changes=wh_changes, year_cache=year_cache,
        )

    vr.date = new_date
    vr.end_date = new_end_date
    vr.half_day = new_half_day
    vr.hours = new_hours
    vr.note = new_note
    vr.absence_type = new_absence_type
    vr.last_modified_by = acting_user.id
    vr.last_modified_at = datetime.now(timezone.utc)

    new_audit_text = format_vacation_request_audit_text(vr)
    audit = TimeEntryAuditLog(
        time_entry_id=None,
        user_id=vr.user_id,
        changed_by=acting_user.id,
        action="update",
        old_date=old_date,
        new_date=vr.date,
        old_note=old_audit_text,
        new_note=new_audit_text,
        source="vacation_request_edit",
        tenant_id=vr.tenant_id,
    )
    db.add(audit)
    db.commit()
    db.refresh(vr)
    return _enrich(vr, db)


@router.post("/", response_model=VacationRequestResponse, status_code=status.HTTP_201_CREATED)
def create_vacation_request(
    data: VacationRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Create a vacation approval request.
    Only available when vacation_approval_required=true.

    F-045: validation parity with create_absence — reject invalid ranges,
    past dates, first/last_work_day violations and duplicate-pending
    requests up front so they don't reach the admin review queue as
    garbage.
    """
    if not settings_service.get_bool_setting(db, "vacation_approval_required", tenant_id=current_user.tenant_id):
        raise HTTPException(
            status_code=400,
            detail="Urlaubsanträge sind nicht aktiviert. Urlaub direkt über Abwesenheiten buchen.",
        )

    # 1. date range sanity
    start_date = data.date
    end_date = data.end_date if data.end_date else data.date
    if end_date < start_date:
        raise HTTPException(
            status_code=400,
            detail="Enddatum muss nach dem Startdatum liegen",
        )
    # Bound the range: an approved request books an absence per workday AND
    # overwrites time entries on those days — an unbounded span is a data-loss
    # amplifier and never a legitimate single request.
    if (end_date - start_date).days > 366:
        raise HTTPException(
            status_code=400,
            detail="Der Zeitraum darf maximal ein Jahr umfassen",
        )

    # 2. first_work_day / last_work_day (parity with create_absence)
    if current_user.first_work_day and start_date < current_user.first_work_day:
        raise HTTPException(
            status_code=400,
            detail="Datum liegt vor dem ersten Arbeitstag",
        )
    if current_user.last_work_day and end_date > current_user.last_work_day:
        raise HTTPException(
            status_code=400,
            detail="Datum liegt nach dem letzten Arbeitstag",
        )

    _assert_request_range_allowed(
        db, current_user, current_user, start_date, end_date,
        data.absence_type, data.hours, check_range=True)

    # 3. reject duplicate PENDING requests that overlap this range for
    # the same user (prevents double-submission from impatient users)
    existing_pending = db.query(VacationRequest).filter(
        VacationRequest.user_id == current_user.id,
        VacationRequest.tenant_id == current_user.tenant_id,
        VacationRequest.status == VacationRequestStatus.PENDING.value,
        VacationRequest.date <= end_date,
        # range overlap: existing.end_date >= new.start_date
        # end_date is NULL-safe via COALESCE to date
    ).all()
    for e in existing_pending:
        e_end = e.end_date if e.end_date else e.date
        if e_end >= start_date:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Offener Urlaubsantrag für Zeitraum {e.date}–{e_end} existiert bereits",
            )

    # 4. vacation budget check — only for the default 'vacation' type
    absence_type = data.absence_type or "vacation"
    if absence_type == "vacation":
        from app.services import calculation_service
        # Tagesprinzip: tagebasiert pruefen (konsistent mit create_absence /
        # review_vacation_request). half_day verbraucht 0,5 Tage pro Tag — sonst
        # wuerde ein halber Tag bei genau 0,5 Resttagen faelschlich abgelehnt.
        # Kandidaten-Tage (Feiertage R2-c + 'free'-Sondertage F-10/AC-11 raus)
        # und Kosten (0-h-Tage raus R1-3, Modus je Datum #431, Halbtags-
        # Sondertag 0,5 #394) kommen aus denselben Helfern wie die Genehmigung
        # und die Anzeige „Arbeitstage" (#496).
        year_cache: dict = {}
        candidates = calculation_service.request_workday_candidates(
            db, current_user.tenant_id, start_date, end_date, year_cache=year_cache
        )
        # Fix-Welle 4 #3: EINMAL je Anfrage laden statt je Tag eine Query in
        # ``get_schedule_for_date`` (F-026: tenant-gefiltert).
        wh_changes = calculation_service.user_wh_changes(db, current_user)
        # Nur Jahre mit Kosten > 0 (Gesamtreview 1.20 B5, Nachzug).
        ensure_vacation_budget(
            db, current_user, candidates, bool(data.half_day),
            wh_changes=wh_changes, year_cache=year_cache,
        )

    vr = VacationRequest(
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
        date=data.date,
        end_date=data.end_date,
        hours=data.hours,
        absence_type=absence_type,
        half_day=data.half_day,
        note=data.note,
        status=VacationRequestStatus.PENDING.value,
    )
    db.add(vr)
    db.commit()
    db.refresh(vr)
    return _enrich(vr, db)


@router.get("/", response_model=List[VacationRequestResponse])
def list_my_vacation_requests(
    request: Request,
    year: Optional[int] = Query(None, ge=2000, le=2100),
    status: Optional[str] = Query(None),
    skip: int = Query(0, ge=0, le=1_000_000),  # Audit 2026-11-07 (S2-2): OFFSET-Überlauf → 422
    limit: int = Query(default=500, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List the current user's vacation requests."""
    query = db.query(VacationRequest).filter(
        VacationRequest.user_id == current_user.id,
        VacationRequest.tenant_id == current_user.tenant_id,  # F-026
    )
    if year:
        from sqlalchemy import extract
        query = query.filter(date_in_year(VacationRequest.date, year))
    if status:
        query = query.filter(VacationRequest.status == status)
    requests = query.order_by(VacationRequest.created_at.desc()).offset(skip).limit(limit).all()
    return _mask_health_data(request, _enrich_vr_responses(requests, db))  # #219: batch


def cancel_approved_vacation_request(
    db: Session,
    vr: VacationRequest,
    cancelled_by: User,
) -> Optional[str]:
    """Delete absences created by an APPROVED vacation request and mark it WITHDRAWN.

    Precondition (caller-enforced): vr.status == APPROVED and the entire
    vacation range lies in the future (vr.date > today). Uses an audit log row
    per deleted absence (DSGVO Art. 5 Abs. 2).

    Fix #5: returns a non-destructive ``warning`` string when the cancelled
    range touches an already-closed year (a YearCarryover for year+1 with
    source='year_closing' exists, see ``closed_years_in_range``) —
    that frozen carryover is now stale. Returns None otherwise. (No automatic
    recompute: that could overwrite manual carryover adjustments.)
    """
    end_date = vr.end_date if vr.end_date else vr.date
    try:
        absence_type_enum = AbsenceType(vr.absence_type or "vacation")
    except ValueError:
        absence_type_enum = AbsenceType.VACATION

    absences_to_remove = db.query(Absence).filter(
        Absence.tenant_id == vr.tenant_id,
        Absence.user_id == vr.user_id,
        Absence.date >= vr.date,
        Absence.date <= end_date,
        Absence.type == absence_type_enum,
        # #511: closure days inside the request range belong to the closure,
        # not to this request — never take them along.
        Absence.closure_id.is_(None),
    ).all()
    freed_dates = [a.date for a in absences_to_remove]

    for absence in absences_to_remove:
        audit = TimeEntryAuditLog(
            time_entry_id=None,
            user_id=absence.user_id,
            changed_by=cancelled_by.id,
            action="delete",
            old_date=absence.date,
            old_note=f"absence:{absence.type.value}:{round(float(absence.hours), 2)}h (cancelled vacation_request {vr.id})",
            source="vacation_request_cancel",
            tenant_id=vr.tenant_id,
        )
        db.add(audit)
        db.delete(absence)

    vr.status = VacationRequestStatus.WITHDRAWN.value

    # #511: the freed days inside a Betriebsferien get their closure absence.
    rebook_freed_closure_days(db, vr.tenant_id, vr.user_id, freed_dates, cancelled_by)

    # Fix #5: non-destructive stale-closing warning for the touched year(s).
    from app.services import calculation_service
    return calculation_service.stale_year_closing_warning(
        db, vr.tenant_id, range(vr.date.year, end_date.year + 1)
    )


@router.patch("/{request_id}", response_model=VacationRequestResponse)
@limiter.limit("60/minute")
def update_vacation_request(
    request: Request,
    request_id: str,
    data: VacationRequestUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Edit an own PENDING vacation request. Delegates the patch /
    validation / audit work to ``apply_vacation_request_patch``."""
    vr = _load_own_vr_locked(db, request_id, current_user)  # 404 vor jeder Sperre
    if vr.status != VacationRequestStatus.PENDING.value:
        raise HTTPException(
            status_code=400,
            detail="Nur offene Anträge können bearbeitet werden",
        )
    return apply_vacation_request_patch(
        db, vr, data, target_user=current_user, acting_user=current_user
    )


@router.delete("/{request_id}", status_code=status.HTTP_204_NO_CONTENT)
def withdraw_vacation_request(
    request_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Withdraw / cancel a vacation request (own only).

    - PENDING → delete the request row.
    - APPROVED with start date strictly in the future → delete the
      associated Absence rows and flip the request to WITHDRAWN. Past /
      started vacations cannot be cancelled because the work day has
      already happened (or is happening).

    Row is locked via ``with_for_update`` to close the
    edit-vs-withdraw race the edit-feature review flagged: if an admin
    is mid-PATCH on a pending request and the user clicks Withdraw, we
    don't want a torn state where the audit row is written for an edit
    that lost to a concurrent delete.
    """
    vr = _load_own_vr_locked(db, request_id, current_user)  # 404 vor jeder Sperre

    if vr.status == VacationRequestStatus.PENDING.value:
        db.delete(vr)
        db.commit()
        return None

    if vr.status == VacationRequestStatus.APPROVED.value:
        if vr.date <= today_local():
            raise HTTPException(
                status_code=400,
                detail="Genehmigte Anträge können nur storniert werden, wenn der Zeitraum noch nicht begonnen hat",
            )
        vr_end = vr.end_date if vr.end_date else vr.date
        years = set(range(vr.date.year, vr_end.year + 1))
        warning = cancel_approved_vacation_request(db, vr, current_user)
        # Fix #3: cancelling a VACATION frees budget → re-split the affected years
        # so a closure OVERTIME day can flip back to VACATION (only when the
        # toggle is on). Flush the deletes first so they leave the budget snapshot.
        if settings_service.get_bool_setting(
            db, "closure_overtime_after_vacation", current_user.tenant_id, False
        ):
            db.flush()
            for yr in years:
                resplit_year_closures(db, current_user.tenant_id, yr)
        db.commit()
        # Fix #5: surface the stale-closing warning (200 + body) when present;
        # otherwise the normal 204 No Content.
        if warning:
            return JSONResponse(status_code=200, content={"warning": warning})
        return None

    raise HTTPException(
        status_code=400,
        detail="Nur offene oder genehmigte zukünftige Anträge können storniert werden",
    )
