"""Admin sub-router: Year Carryovers + Year Closing."""

import hashlib
from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, or_, text
from sqlalchemy.orm import Session
from typing import List, Optional
from app.database import get_db
from app.models import Absence, OvertimePayout, TimeEntry, User, VacationSupplement, YearCarryover
from app.middleware.auth import require_admin
from app.routers.admin_helpers import lock_user_row
from app.schemas.overtime_payout import (
    OvertimePayoutLimit, OvertimePayoutResponse, OvertimePayoutSet, OvertimePayoutSetResponse,
)
from app.schemas.vacation_supplement import (
    VacationSupplementResponse, VacationSupplementSet, VacationSupplementSetResponse,
)
from app.schemas.year_carryover import CarryoverSuggestion, YearCarryoverCreate, YearCarryoverResponse
from app.core.hours_format import format_hours_hm
from app.services import admin_change_audit, calculation_service, overtime_payout_service
from app.services.closure_split_service import resplit_after_budget_change
from app.services.timezone_service import today_local

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/users/{user_id}/carryovers", response_model=List[YearCarryoverResponse])
def list_carryovers(
    user_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """List all year carryovers for a user."""
    # F-026: explicit tenant scoping
    user = db.query(User).filter(
        User.id == user_id,
        User.tenant_id == current_user.tenant_id,
    ).first()
    if not user:
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")

    carryovers = db.query(YearCarryover).filter(
        YearCarryover.user_id == user_id,
        YearCarryover.tenant_id == current_user.tenant_id,  # F-026
    ).order_by(YearCarryover.year.desc()).all()

    return carryovers


def year_closing_lock_key(tenant_id, year: int) -> int:
    """Deterministic signed 64-bit key for the year-closing advisory lock.

    ``hash()`` is randomized per process (PYTHONHASHSEED), so workers would not
    share a key; a digest is stable everywhere. The namespace ``year_closing``
    is part of the digest input, so the one-argument bigint form is enough.
    """
    digest = hashlib.blake2b(f"year_closing:{tenant_id}:{year}".encode(), digest_size=8).digest()
    return int.from_bytes(digest, "big", signed=True)


def lock_year_closing(db: Session, tenant_id, year: int) -> None:
    """F-029: serialize year closing per (tenant, year) until the transaction ends.

    Two admins clicking at once would otherwise race on the YearCarryover upsert.
    Only PostgreSQL has advisory locks; SQLite tests run single-threaded. Never
    wrap this in ``try/except``: a failed statement aborts the PostgreSQL
    transaction, and every later query of the request fails (until 1.21.1 every
    year closing ended in HTTP 500 because the old call used a bigint as second
    argument of ``pg_advisory_xact_lock(int, int)``).
    """
    if db.get_bind().dialect.name != "postgresql":
        return
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": year_closing_lock_key(tenant_id, year)})


@router.put("/users/{user_id}/carryovers/{year}", response_model=YearCarryoverResponse)
def upsert_carryover(
    user_id: str,
    year: int,
    data: YearCarryoverCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Create or update year carryover (overtime hours & vacation days from previous year)."""
    # F-026: explicit tenant scoping
    user = db.query(User).filter(
        User.id == user_id,
        User.tenant_id == current_user.tenant_id,
    ).first()
    if not user:
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")

    if year < 2000 or year > 2100:
        raise HTTPException(status_code=400, detail=f"Ungültiges Jahr: {year} (erlaubt 2000–2100)")

    carryover = db.query(YearCarryover).filter(
        YearCarryover.user_id == user_id,
        YearCarryover.tenant_id == current_user.tenant_id,  # F-026
        YearCarryover.year == year,
    ).first()

    # #537 (A2-5): Vorher-Stand fuer die Protokollzeile.
    before = admin_change_audit.carryover_state(carryover)

    if carryover:
        carryover.overtime_hours = data.overtime_hours
        carryover.vacation_days = data.vacation_days
        # Fix #7: a manual edit takes ownership — protect it from
        # delete_year_closing (which removes only source='year_closing').
        carryover.source = "manual"
    else:
        carryover = YearCarryover(
            user_id=user_id,
            tenant_id=current_user.tenant_id,
            year=year,
            overtime_hours=data.overtime_hours,
            vacation_days=data.vacation_days,
            source="manual",  # Fix #7
        )
        db.add(carryover)

    admin_change_audit.log_carryover(
        db, carryover_user_id=user.id, tenant_id=current_user.tenant_id,
        changed_by=current_user.id, year=year, before=before,
        after=admin_change_audit.carryover_state(carryover),
        source=admin_change_audit.SOURCE_CARRYOVER,
    )
    # R3-B2-01: der Übertrag ist Budget des Jahres → #314-Aufteilung nachziehen
    # (offene Jahre); ein abgeschlossenes Jahr nur melden (Fix #5).
    hint = resplit_after_budget_change(db, current_user.tenant_id, {year}, [user.id])
    stale = calculation_service.stale_year_closing_warning(db, current_user.tenant_id, [year])
    db.commit()
    db.refresh(carryover)
    carryover.warning = " ".join(w for w in (stale, hint) if w) or None
    return carryover


@router.get("/users/{user_id}/carryovers/{year}/suggestion", response_model=CarryoverSuggestion)
def suggest_carryover(
    user_id: str,
    year: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """#627: Stand zum 31.12. des Vorjahres — dieselben Zahlen, die der
    Jahresabschluss des Vorjahres schriebe. Rein lesend.

    Kein Resturlaub, solange die Angabe zum Urlaub vor dem Start fehlt (er wäre zu hoch,
    und ein gespeicherter Übertrag von Hand beendet die Frage danach); gar kein Vorschlag
    aus einem Jahr, das PraxisZeit für die Person nicht kennt."""
    user = _user_in_tenant(db, user_id, current_user)
    if year < 2000 or year > 2100:
        raise HTTPException(status_code=400, detail=f"Ungültiges Jahr: {year} (erlaubt 2000–2100)")
    if today_local().year < year or calculation_service.created_after_year(user, year - 1):
        return CarryoverSuggestion(available=False)
    overtime, vacation = calculation_service.year_end_values(db, user, year - 1)
    unknown = calculation_service.vacation_start_gap(db, user, year - 1)
    return CarryoverSuggestion(available=True, overtime_hours=float(overtime),
                               vacation_days=None if unknown else float(vacation))


CARRYOVER_FROM_YEAR_CLOSING_DETAIL = (
    "Dieser Übertrag gilt als Übertrag aus dem Jahresabschluss {prev} und lässt sich nur über "
    "„Abschluss löschen“ im Admin-Dashboard entfernen. Haben Sie ihn vor Version 1.12.3 von Hand "
    "eingetragen, speichern Sie ihn einmal unverändert – danach lässt er sich hier löschen "
    "(nicht für Überträge aus einem Jahresabschluss)."
)


@router.delete("/users/{user_id}/carryovers/{year}")
def delete_carryover(
    user_id: str,
    year: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """R-RF-04 (Entscheidung 2026-12-26): einen MANUELL eingetragenen Übertrag löschen.

    Eine eingetragene 0 ist ein Startpunkt des Überstundenkontos (01.01. des
    Jahres) — erst das Löschen stellt „kein Übertrag“ wieder her. Überträge aus
    dem Jahresabschluss (``source='year_closing'``) nur über
    ``DELETE /year-closing/{year-1}`` (409). Protokoll ``carryover_delete``,
    #314-Neuaufteilung (Budget ändert sich), Hinweis bei abgeschlossenem Jahr."""
    user = db.query(User).filter(
        User.id == user_id,
        User.tenant_id == current_user.tenant_id,  # F-026
    ).first()
    if not user:
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")
    if year < 2000 or year > 2100:
        raise HTTPException(status_code=400, detail=f"Ungültiges Jahr: {year} (erlaubt 2000–2100)")
    # Prüferfund: erst die Jahresabschluss-Sperre des Vorjahres (ein paralleler Abschluss
    # überschreibt die Zeile mit source='year_closing'), dann die Ankersperre; ``source``
    # erst NACH den Sperren lesen.
    lock_year_closing(db, current_user.tenant_id, year - 1)
    lock_user_row(db, current_user.tenant_id, user.id)
    carryover = db.query(YearCarryover).filter(
        YearCarryover.user_id == user.id,
        YearCarryover.tenant_id == current_user.tenant_id,  # F-026
        YearCarryover.year == year,
    ).first()
    if carryover is None:
        raise HTTPException(status_code=404, detail=f"Kein Übertrag für {year} eingetragen")
    if carryover.source != "manual":
        raise HTTPException(status_code=409,
                            detail=CARRYOVER_FROM_YEAR_CLOSING_DETAIL.format(prev=year - 1))
    admin_change_audit.log_carryover(
        db, carryover_user_id=user.id, tenant_id=current_user.tenant_id,
        changed_by=current_user.id, year=year,
        before=admin_change_audit.carryover_state(carryover), after=None,
        source=admin_change_audit.SOURCE_CARRYOVER,
    )
    db.delete(carryover)
    hint = resplit_after_budget_change(db, current_user.tenant_id, {year}, [user.id])
    stale = calculation_service.stale_year_closing_warning(db, current_user.tenant_id, [year])
    db.commit()
    return {"year": year, "deleted": True,
            "warning": " ".join(w for w in (stale, hint) if w) or None}


# ---- R2-D-01: „Urlaub ergänzen“ -------------------------------------------------

SUPPLEMENT_CLOSED_YEAR_DETAIL = (
    "Für {year} ist der Jahresabschluss bereits gemacht. Ergänzter Urlaub ist nur für "
    "offene Jahre möglich (sonst bitte den Übertrag anpassen)."
)
SUPPLEMENT_OUTSIDE_WINDOW_DETAIL = (
    "{year} liegt außerhalb des Beschäftigungszeitraums (erster/letzter Arbeitstag)."
)


@router.get("/users/{user_id}/vacation-supplements", response_model=List[VacationSupplementResponse])
def list_vacation_supplements(
    user_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Ergänzter Urlaub der Person je Jahr (absteigend), mit letzter Änderung
    (wer/wann) und Kennzeichen „Jahr abgeschlossen“ (R3-F-02)."""
    user = _user_in_tenant(db, user_id, current_user)
    rows = db.query(VacationSupplement).filter(
        VacationSupplement.tenant_id == current_user.tenant_id,  # F-026
        VacationSupplement.user_id == user.id,
        VacationSupplement.days != 0,  # 0 = Zeile trägt nur „Urlaub vor dem Start“ (#627)
    ).order_by(VacationSupplement.year.desc()).all()
    editors = _editor_names(db, current_user, rows)
    closed = set(calculation_service.closed_years_in_range(
        db, current_user.tenant_id, {r.year for r in rows}))
    return [
        VacationSupplementResponse(
            year=r.year, days=float(r.days), note=r.note, updated_at=r.updated_at,
            updated_by_name=editors.get(r.updated_by), closed=r.year in closed,
        )
        for r in rows
    ]


def _editor_names(db: Session, current_user: User, rows) -> dict:
    editor_ids = {r.updated_by for r in rows if r.updated_by is not None}
    if not editor_ids:
        return {}
    return {
        u.id: f"{(u.first_name or '').strip()} {(u.last_name or '').strip()}".strip() or u.username
        for u in db.query(User).filter(
            User.tenant_id == current_user.tenant_id,  # F-026
            User.id.in_(list(editor_ids)),
        ).all()
    }


def _user_in_tenant(db: Session, user_id: str, current_user: User) -> User:
    user = db.query(User).filter(
        User.id == user_id,
        User.tenant_id == current_user.tenant_id,  # F-026
    ).first()
    if not user:
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")
    return user


@router.put("/users/{user_id}/vacation-supplements/{year}", response_model=VacationSupplementSetResponse)
def set_vacation_supplement(
    user_id: str,
    year: int,
    data: VacationSupplementSet,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """R2-D-01: ergänzten Urlaub GENAU dieses Jahres setzen (Gesamtwert, 0 = entfernen).

    Die Tage kommen ungekürzt zum Jahresanspruch (``vacation_entitlement_days``) und
    wirken damit in Konto, Budget, Planung, Berichten, Exporten und Jahresabschluss.
    Nur offene Jahre im Beschäftigungsfenster; je Änderung eine Protokollzeile."""
    user = _user_in_tenant(db, user_id, current_user)
    if year < 2000 or year > 2100:
        raise HTTPException(status_code=400, detail=f"Ungültiges Jahr: {year} (erlaubt 2000–2100)")
    # Erst die Jahresabschluss-Sperre dieses Jahres (ein paralleler Abschluss friert den
    # Rest sonst ohne die Ergänzung ein, Release-Review 1.29.0; Reihenfolge wie
    # delete_carryover), dann die Ankersperre: parallele Ergänzungen nacheinander.
    lock_year_closing(db, current_user.tenant_id, year)
    lock_user_row(db, current_user.tenant_id, user.id)
    db.refresh(user)
    if calculation_service.closed_years_in_range(db, current_user.tenant_id, [year]):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail=SUPPLEMENT_CLOSED_YEAR_DETAIL.format(year=year))
    if calculation_service._entitlement_window(user, year) is None:
        raise HTTPException(status_code=400, detail=SUPPLEMENT_OUTSIDE_WINDOW_DETAIL.format(year=year))

    row = db.query(VacationSupplement).filter(
        VacationSupplement.tenant_id == current_user.tenant_id,  # F-026
        VacationSupplement.user_id == user.id,
        VacationSupplement.year == year,
    ).first()
    before = admin_change_audit.supplement_state(row)
    days = Decimal(str(data.days)).quantize(Decimal("0.1"))  # Schema: nur 0,1-Schritte
    if days == 0:
        if row is not None and row.taken_before_days is not None:
            # #627: die Angabe „Urlaub vor dem Start“ derselben Zeile bleibt.
            if row.days:
                row.days, row.note, row.updated_by = days, None, current_user.id
        elif row is not None:
            db.delete(row)
            row = None
    elif row is None:
        row = VacationSupplement(tenant_id=current_user.tenant_id, user_id=user.id, year=year,
                                 days=days, note=data.note, updated_by=current_user.id)
        db.add(row)
    else:
        row.days, row.note, row.updated_by = days, data.note, current_user.id
    db.flush()
    admin_change_audit.log_supplement(
        db, user_id=user.id, tenant_id=current_user.tenant_id, changed_by=current_user.id,
        year=year, before=before, after=admin_change_audit.supplement_state(row),
    )
    # R3-B2-01: ergänzter Urlaub ist Budget → #314-Aufteilung des Jahres nachziehen.
    hint = resplit_after_budget_change(db, current_user.tenant_id, {year}, [user.id])
    db.commit()
    if row is not None:
        db.refresh(row)
        if not row.days:
            row = None  # keine Ergänzung mehr
    return VacationSupplementSetResponse(
        year=year,
        days=float(row.days) if row is not None else 0.0,
        note=row.note if row is not None else None,
        updated_at=row.updated_at if row is not None else None,
        warnings=calculation_service.statutory_vacation_warnings(db, user, today_local()),
        warning=hint,
    )


# ---- „Stunden auszahlen“ ----------------------------------------------------------

PAYOUT_FUTURE_DETAIL = "Auszahlungen lassen sich nur für den laufenden oder einen vergangenen Monat eintragen."
PAYOUT_NO_TRACKING_DETAIL = (
    "Für {month:02d}/{year} zählt PraxisZeit bei dieser Person keine Stunden (Stundenzählung aus oder "
    "außerhalb des Beschäftigungszeitraums)."
)
PAYOUT_LIMIT_DETAIL = (
    "Für {month:02d}/{year} sind höchstens {limit} h auszahlbar (Plus des Monats bzw. Stand des "
    "Überstundenkontos nach dem Monat)."
)


def _assert_payout_month(year: int, month: int) -> date:
    """Gibt heute zurück; 400 bei ungültigem oder künftigem Monat."""
    if year < 2000 or year > 2100 or not 1 <= month <= 12:
        raise HTTPException(status_code=400, detail=f"Ungültiger Monat: {month}/{year}")
    today = today_local()
    if (year, month) > (today.year, today.month):
        raise HTTPException(status_code=400, detail=PAYOUT_FUTURE_DETAIL)
    return today


def _payout_row(db: Session, user: User, year: int, month: int):
    return db.query(OvertimePayout).filter(
        OvertimePayout.tenant_id == user.tenant_id,  # F-026
        OvertimePayout.user_id == user.id,
        OvertimePayout.year == year,
        OvertimePayout.month == month,
    ).first()


def _payout_fields(row: OvertimePayout) -> dict:
    return {"year": row.year, "month": row.month, "minutes": row.minutes,
            "hours": round(row.minutes / 60, 2), "reason": row.reason, "note": row.note,
            "updated_at": row.updated_at}


@router.get("/users/{user_id}/overtime-payouts", response_model=List[OvertimePayoutResponse])
def list_overtime_payouts(
    user_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Ausgezahlte Stunden der Person (jüngster Monat zuerst)."""
    user = _user_in_tenant(db, user_id, current_user)
    rows = db.query(OvertimePayout).filter(
        OvertimePayout.tenant_id == current_user.tenant_id,  # F-026
        OvertimePayout.user_id == user.id,
    ).order_by(OvertimePayout.year.desc(), OvertimePayout.month.desc()).all()
    editors = _editor_names(db, current_user, rows)
    closed = set(calculation_service.closed_years_in_range(
        db, current_user.tenant_id, {r.year for r in rows}))
    return [
        OvertimePayoutResponse(**_payout_fields(r), updated_by_name=editors.get(r.updated_by),
                               closed=r.year in closed,
                               carried_over=overtime_payout_service.next_carryover(db, user, r.year) is not None)
        for r in rows
    ]


def _assert_payout_trackable(db: Session, user: User, year: int, month: int) -> None:
    first, last = date(year, month, 1), calculation_service.month_end(year, month)
    outside = ((user.first_work_day and last < user.first_work_day)
               or (user.last_work_day and first > user.last_work_day))
    if outside or not calculation_service.tracks_hours_in_range(db, user, first, last):
        raise HTTPException(status_code=400,
                            detail=PAYOUT_NO_TRACKING_DETAIL.format(year=year, month=month))


@router.get("/users/{user_id}/overtime-payouts/{year}/{month}/limit", response_model=OvertimePayoutLimit)
def get_overtime_payout_limit(
    user_id: str,
    year: int,
    month: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Plus des Monats (Vorschlag) und Obergrenze für den Dialog."""
    user = _user_in_tenant(db, user_id, current_user)
    today = _assert_payout_month(year, month)
    _assert_payout_trackable(db, user, year, month)  # sonst nennte der Dialog einen Betrag, den PUT ablehnt
    limit = overtime_payout_service.payout_limit(db, user, year, month, today)
    return OvertimePayoutLimit(year=year, month=month, **limit._asdict())


@router.put("/users/{user_id}/overtime-payouts/{year}/{month}", response_model=OvertimePayoutSetResponse)
def set_overtime_payout(
    user_id: str,
    year: int,
    month: int,
    data: OvertimePayoutSet,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Ausgezahlte Stunden EINES Monats setzen (Gesamtwert des Monats).

    Senkt nur das Überstundenkonto; Ist, Soll und Monatssaldo bleiben. Ein
    abgeschlossenes Jahr wird gemeldet, nie neu gerechnet (Fix #5)."""
    user = _user_in_tenant(db, user_id, current_user)
    today = _assert_payout_month(year, month)
    # Reihenfolge wie set_vacation_supplement: Jahresabschluss-Sperre, dann Ankersperre.
    lock_year_closing(db, current_user.tenant_id, year)
    lock_user_row(db, current_user.tenant_id, user.id)
    db.refresh(user)
    _assert_payout_trackable(db, user, year, month)
    limit = overtime_payout_service.payout_limit(db, user, year, month, today)
    if data.minutes > limit.max_minutes:
        raise HTTPException(status_code=400, detail=PAYOUT_LIMIT_DETAIL.format(
            year=year, month=month, limit=format_hours_hm(Decimal(limit.max_minutes) / 60)))

    row = _payout_row(db, user, year, month)
    before = admin_change_audit.payout_state(row)
    if row is None:
        row = OvertimePayout(tenant_id=current_user.tenant_id, user_id=user.id, year=year, month=month)
        db.add(row)
    row.minutes, row.reason, row.note = data.minutes, data.reason, data.note
    row.booked_on = overtime_payout_service.booked_on_for(year, month, today)
    row.updated_by = current_user.id
    db.flush()
    admin_change_audit.log_payout(
        db, user_id=user.id, tenant_id=current_user.tenant_id, changed_by=current_user.id,
        year=year, month=month, before=before, after=admin_change_audit.payout_state(row),
    )
    warnings = [
        overtime_payout_service.carryover_warning(db, user, year),
        overtime_payout_service.exceedance_warning(db, user, year, month)
        if data.reason == "minijob_exceedance" else None,
        overtime_payout_service.negative_account_warning(db, user, today),
    ]
    db.commit()
    db.refresh(row)
    return OvertimePayoutSetResponse(**_payout_fields(row), warning=" ".join(w for w in warnings if w) or None)


@router.delete("/users/{user_id}/overtime-payouts/{year}/{month}")
def delete_overtime_payout(
    user_id: str,
    year: int,
    month: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Auszahlung entfernen — die Stunden zählen wieder zum Überstundenkonto."""
    user = _user_in_tenant(db, user_id, current_user)
    lock_year_closing(db, current_user.tenant_id, year)
    lock_user_row(db, current_user.tenant_id, user.id)
    row = _payout_row(db, user, year, month)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Keine Auszahlung für {month:02d}/{year} eingetragen")
    admin_change_audit.log_payout(
        db, user_id=user.id, tenant_id=current_user.tenant_id, changed_by=current_user.id,
        year=year, month=month, before=admin_change_audit.payout_state(row), after=None,
    )
    db.delete(row)
    warning = overtime_payout_service.carryover_warning(db, user, year)
    db.commit()
    return {"year": year, "month": month, "deleted": True, "warning": warning}


def _manual_carryover_count(db: Session, tenant_id, next_year: int) -> int:
    return db.query(func.count(YearCarryover.id)).filter(
        YearCarryover.tenant_id == tenant_id,  # F-026
        YearCarryover.year == next_year,
        YearCarryover.source == "manual",
    ).scalar() or 0


def _closing_carryover_count(db: Session, tenant_id, next_year: int) -> int:
    """Überträge eines schon gemachten Abschlusses — der neue ersetzt sie."""
    return db.query(func.count(YearCarryover.id)).filter(
        YearCarryover.tenant_id == tenant_id,  # F-026
        YearCarryover.year == next_year,
        YearCarryover.source == "year_closing",
    ).scalar() or 0


def _closing_values(db: Session, tenant_id, next_year: int) -> dict:
    """Übertragswerte je Person — vorher/nachher-Vergleich beim erneuten Abschluss."""
    rows = db.query(YearCarryover).filter(
        YearCarryover.tenant_id == tenant_id,  # F-026
        YearCarryover.year == next_year,
    ).all()
    return {r.user_id: (round(float(r.overtime_hours), 2), round(float(r.vacation_days), 2)) for r in rows}


def _later_closings_warning(db: Session, tenant_id, year: int) -> Optional[str]:
    """Abschlüsse nach ``year`` rechnen auf dem Übertrag aus ``year`` weiter — ändert
    er sich, sind sie veraltet (wie bei einem Übertrag von Hand, ``upsert_carryover``)."""
    later = [y for y in calculation_service.all_closed_years(db, tenant_id) if y > year]
    return calculation_service.closed_year_warning_text(later)


def _join_hints(*hints: Optional[str]) -> Optional[str]:
    return " ".join(h for h in hints if h) or None


def _closing_users(db: Session, tenant_id, year: int):
    """Personen, die der Abschluss von ``year`` rechnet: Aktive und Deaktivierte, die
    im alten Abschluss standen."""
    closed_before = db.query(YearCarryover.user_id).filter(
        YearCarryover.tenant_id == tenant_id,  # F-026
        YearCarryover.year == year + 1,
        YearCarryover.source == "year_closing",
    )
    return db.query(User).filter(
        User.tenant_id == tenant_id,  # F-026
        or_(User.is_active == True, User.id.in_(closed_before)),
    )


def _vacation_start_open_count(db: Session, tenant_id, year: int) -> int:
    """#627: Personen ohne Angabe zum Urlaub vor dem Start — ihr Übertrag wäre zu hoch."""
    return len(calculation_service.vacation_start_open_user_ids(db, tenant_id, year, for_closing=True))


def _vacation_start_warning(year: int, count: int) -> Optional[str]:
    if not count:
        return None
    who = "1 Person" if count == 1 else f"{count} Personen"
    return (
        f"Bei {who} fehlt die Angabe, wie viele Urlaubstage {year} vor dem Start von PraxisZeit "
        f"genommen wurden; der Übertrag ist sonst zu hoch. Bitte den Urlaub nachtragen und den "
        f"Jahresabschluss erneut ausführen."
    )


def _open_entries(db: Session, tenant_id, year: int) -> list:
    """``(User, TimeEntry)`` je Eintrag ohne Ende im Jahr — er zählt im Übertrag 0 h."""
    users = {u.id: u for u in _closing_users(db, tenant_id, year).all()}
    entries = db.query(TimeEntry).filter(
        TimeEntry.tenant_id == tenant_id,  # F-026
        TimeEntry.end_time.is_(None),
        TimeEntry.date >= date(year, 1, 1),
        TimeEntry.date <= date(year, 12, 31),
    ).order_by(TimeEntry.date, TimeEntry.start_time).all()
    return [(users[e.user_id], e) for e in entries if e.user_id in users]


OPEN_ENTRIES_MAX_LISTED = 5


def _open_entries_warning(year: int, rows: list) -> Optional[str]:
    if not rows:
        return None
    named = ", ".join(
        f"{u.first_name} {u.last_name} ({e.date.strftime('%d.%m.%Y')})"
        for u, e in rows[:OPEN_ENTRIES_MAX_LISTED]
    )
    if len(rows) > OPEN_ENTRIES_MAX_LISTED:
        named += f" und {len(rows) - OPEN_ENTRIES_MAX_LISTED} weitere"
    count = "1 Zeiteintrag" if len(rows) == 1 else f"{len(rows)} Zeiteinträge"
    return (
        f"{count} ohne Ende in {year}, im Übertrag mit 0 h gerechnet: {named}. Bitte ausstempeln "
        f"bzw. das Ende nachtragen und den Jahresabschluss erneut ausführen."
    )


def previous_year_open(db: Session, tenant_id, year: int) -> Optional[int]:
    """#627: Vorjahr, das vor ``year`` abgeschlossen werden sollte, sonst None.

    Der Abschluss geht nur ein Jahr zurück: Ist das Vorjahr offen, ginge der Resturlaub
    daraus verloren. Betroffen ist, wer im Vorjahr Daten hat, in ``year`` noch
    beschäftigt ist und keinen Übertrag für ``year`` hat (auch keinen von Hand)."""
    previous = year - 1
    if calculation_service.closed_years_in_range(db, tenant_id, [previous]):
        return None

    def _in_previous(model):
        return db.query(model.user_id).filter(
            model.tenant_id == tenant_id,  # F-026
            model.date >= date(previous, 1, 1),
            model.date <= date(previous, 12, 31),
        )

    carried = db.query(YearCarryover.user_id).filter(
        YearCarryover.tenant_id == tenant_id,  # F-026
        YearCarryover.year == year,
    )
    affected = _closing_users(db, tenant_id, year).filter(
        or_(User.id.in_(_in_previous(TimeEntry)), User.id.in_(_in_previous(Absence))),
        or_(User.last_work_day.is_(None), User.last_work_day >= date(year, 1, 1)),
        User.id.notin_(carried),
    ).first()
    return previous if affected else None


def _previous_year_open_warning(previous: Optional[int]) -> Optional[str]:
    if previous is None:
        return None
    return (
        f"Das Jahr {previous} ist noch nicht abgeschlossen: Der Resturlaub aus {previous} fehlt im "
        f"Übertrag nach {previous + 2}. Bitte zuerst {previous} abschließen, danach {previous + 1} erneut."
    )


def _assert_year_closable(year: int) -> bool:
    """calc-01 (R35): returns True when ``year`` is the still-running year.

    Future years are refused (400). The current year is only allowed with an
    explicit confirmation (checked by the caller): its Soll for the remaining
    months would be frozen without Ist.
    """
    if year < 2000 or year > 2100:
        raise HTTPException(status_code=400, detail=f"Ungültiges Jahr: {year} (erlaubt 2000–2100)")
    current = today_local().year
    if year > current:
        raise HTTPException(
            status_code=400,
            detail=f"Jahresabschluss {year} nicht möglich: das Jahr hat noch nicht begonnen.",
        )
    return year == current


@router.get("/year-closing/{year}/preview")
def preview_year_closing(
    year: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Read-only facts for the confirm dialog of the year closing."""
    is_open = _assert_year_closable(year)
    open_entries = _open_entries(db, current_user.tenant_id, year)
    return {
        "year": year,
        "next_year": year + 1,
        "is_open_year": is_open,
        "manual_carryover_count": _manual_carryover_count(db, current_user.tenant_id, year + 1),
        "closing_carryover_count": _closing_carryover_count(db, current_user.tenant_id, year + 1),
        "open_entry_count": len(open_entries),
        "vacation_start_open_count": _vacation_start_open_count(db, current_user.tenant_id, year),
        "open_entries": [
            {"user_name": f"{u.first_name} {u.last_name}", "date": e.date.isoformat(),
             "start_time": e.start_time.strftime("%H:%M")}
            for u, e in open_entries
        ],
        "previous_year_open": previous_year_open(db, current_user.tenant_id, year),
    }


@router.post("/year-closing/{year}")
def create_year_closing(
    year: int,
    confirm_open_year: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """
    Create year-end closing: calculates overtime balance and remaining vacation
    for all active users at Dec 31 and creates carryover records for year+1.

    Ein neuer Abschluss ersetzt den alten vollständig: Wer im alten Abschluss
    stand und inzwischen deaktiviert ist, wird mit neu berechnet — sonst bliebe
    sein alter Übertrag neben den neuen Werten stehen.
    """
    if _assert_year_closable(year) and not confirm_open_year:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Das Jahr {year} ist noch nicht abgelaufen: das Soll der verbleibenden Monate "
                f"würde ohne Ist als Übertrag eingefroren. Bitte den Abschluss ausdrücklich bestätigen."
            ),
        )

    # F-029: serialize year closing per (tenant, year), see lock_year_closing.
    lock_year_closing(db, current_user.tenant_id, year)

    # F-029: refuse the operation if any change request for the closing
    # year is still pending — approving it later would retroactively move
    # the balance we just froze.
    from app.models.change_request import ChangeRequest, ChangeRequestStatus
    start_of_year = date(year, 1, 1)
    end_of_year = date(year, 12, 31)

    def _in_closing_year(col):
        return and_(col >= start_of_year, col <= end_of_year)

    # Audit 2026-07-31 (A1): über BEIDE Datumsspalten prüfen, nicht nur
    # ``proposed_date``.
    #  * Ein LÖSCH-Antrag trägt in ``proposed_date`` NULL — sein Tagesbezug steht
    #    ausschließlich in ``original_date``. Er wurde bisher still nicht
    #    gezählt: der Jahresabschluss lief durch, und eine spätere Genehmigung
    #    löschte den Zeiteintrag, während der eingefrorene Übertrag falsch
    #    stehen blieb (der Genehmigungspfad kennt dafür keine Warnung).
    #  * Ebenso ein Antrag, der einen Eintrag AUS dem Abschlussjahr HERAUS
    #    schiebt (``original_date`` im Jahr, ``proposed_date`` danach) — auch
    #    der bewegt den eingefrorenen Saldo nachträglich.
    # Die Oder-Verknüpfung deckt beide Richtungen ab (hinein UND heraus);
    # ``coalesce`` allein täte das nicht.
    pending_cr_count = db.query(func.count(ChangeRequest.id)).filter(
        ChangeRequest.tenant_id == current_user.tenant_id,
        ChangeRequest.status == ChangeRequestStatus.PENDING,
        or_(
            _in_closing_year(ChangeRequest.proposed_date),
            _in_closing_year(ChangeRequest.original_date),
        ),
    ).scalar() or 0
    if pending_cr_count > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Jahresabschluss {year} abgelehnt: es gibt noch "
                f"{pending_cr_count} offene Änderungsanträge für dieses Jahr. "
                f"Bitte erst bearbeiten, dann erneut versuchen."
            ),
        )

    # Fix #4: likewise refuse while a PENDING vacation request OVERLAPS the
    # closing year — approving it later would book absences into the year and
    # retroactively move the remaining-vacation balance we are about to freeze.
    from app.models.vacation_request import VacationRequest, VacationRequestStatus
    pending_vr_count = db.query(func.count(VacationRequest.id)).filter(
        VacationRequest.tenant_id == current_user.tenant_id,
        VacationRequest.status == VacationRequestStatus.PENDING.value,
        VacationRequest.date <= end_of_year,
        func.coalesce(VacationRequest.end_date, VacationRequest.date) >= start_of_year,
    ).scalar() or 0
    if pending_vr_count > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Jahresabschluss {year} abgelehnt: es gibt noch "
                f"{pending_vr_count} offene Urlaubsanträge für dieses Jahr. "
                f"Bitte erst bearbeiten, dann erneut versuchen."
            ),
        )

    # ABV-14: auch MA OHNE Stundenzählung (#191) einbeziehen — sie führen
    # tagebasiert Urlaub (Pro-rata + Vortrag). create_year_closing liefert für sie
    # Überstunden = 0 und den korrekten Resturlaub-Vortrag; ohne sie ginge ihr
    # Resturlaub beim Jahreswechsel verloren.
    users = _closing_users(db, current_user.tenant_id, year).all()

    # Erneuter Abschluss: Solange das Jahr als abgeschlossen galt, blieb seine #314-
    # Aufteilung bei Budgetänderungen liegen (z. B. korrigierter Urlaubsanspruch, #629).
    # Vor dem Rechnen nachziehen — sonst andere Zahlen als „löschen und neu abschließen“.
    own_hint = None
    if _closing_carryover_count(db, current_user.tenant_id, year + 1):
        own_hint = resplit_after_budget_change(db, current_user.tenant_id, {year}, include_closed=True)
    values_before = _closing_values(db, current_user.tenant_id, year + 1)

    # #537 (A2-5): je Person eine Protokollzeile (Uebertrag vorher/nachher).
    results = calculation_service.create_year_closing(
        db, year, users, changed_by=current_user.id, commit=False,
    )
    # R3-B2-01: der Übertrag ist Budget des Folgejahres → dessen #314-Aufteilung
    # in derselben Transaktion nachziehen (z. B. Betriebsferien schon eingetragen).
    hint = resplit_after_budget_change(db, current_user.tenant_id, {year + 1})
    # Nur bei geänderten Werten: ein wertgleicher erneuter Abschluss veraltet nichts.
    later = None
    if _closing_values(db, current_user.tenant_id, year + 1) != values_before:
        later = _later_closings_warning(db, current_user.tenant_id, year)
    open_hint = _open_entries_warning(year, _open_entries(db, current_user.tenant_id, year))
    start_hint = _vacation_start_warning(year, _vacation_start_open_count(db, current_user.tenant_id, year))
    previous_hint = _previous_year_open_warning(previous_year_open(db, current_user.tenant_id, year))
    db.commit()

    return {
        "year": year,
        "next_year": year + 1,
        "employees": results,
        "warning": _join_hints(previous_hint, start_hint, open_hint, own_hint, hint, later),
    }


@router.delete("/year-closing/{year}")
def delete_year_closing(
    year: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """
    Delete year-end closing: removes all carryover records for year+1
    that were created by the year closing.
    """
    if year < 2000 or year > 2100:
        raise HTTPException(status_code=400, detail=f"Ungültiges Jahr: {year} (erlaubt 2000–2100)")

    next_year = year + 1
    # Fix #7: remove ONLY the carryovers this year-closing created — manual
    # carryovers (source='manual', entered via upsert_carryover) must survive.
    rows = db.query(YearCarryover).filter(
        YearCarryover.year == next_year,
        YearCarryover.tenant_id == current_user.tenant_id,
        YearCarryover.source == "year_closing",
    ).all()
    # #537 (A2-5): je geloeschtem Uebertrag eine Protokollzeile.
    for row in rows:
        admin_change_audit.log_carryover(
            db, carryover_user_id=row.user_id, tenant_id=current_user.tenant_id,
            changed_by=current_user.id, year=next_year,
            before=admin_change_audit.carryover_state(row), after=None,
            source=admin_change_audit.SOURCE_YEAR_CLOSING,
        )
        db.delete(row)
    deleted = len(rows)

    if deleted == 0:
        raise HTTPException(status_code=404, detail=f"Kein Jahresabschluss für {year} gefunden")

    # R3-B2-01: ohne Übertrag sinkt das Budget des Folgejahres → Aufteilung nachziehen
    # (nie Urlaub ins Minus). ``year`` ist durch das Löschen wieder offen: solange es als
    # abgeschlossen galt, blieb eine Budgetänderung dort liegen (z. B. der nachgeholte
    # Abschluss des Vorjahres) → mit neu aufteilen, sonst hängt sie an der Reihenfolge.
    hint = resplit_after_budget_change(db, current_user.tenant_id, {year, next_year})
    later = _later_closings_warning(db, current_user.tenant_id, year)
    db.commit()

    return {
        "year": year,
        "next_year": next_year,
        "deleted_count": deleted,
        "warning": _join_hints(hint, later),
    }
