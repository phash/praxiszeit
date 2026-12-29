"""Admin sub-router: „Urlaub vor dem Start“ (#627).

Praxen, die mitten im Jahr mit PraxisZeit begonnen haben, tragen hier für alle
Personen auf einmal ein, wie viele Urlaubstage schon vorher genommen waren
(``VacationSupplement.taken_before_days``). Wer gefragt wird, entscheidet allein
``calculation_service.vacation_start_open_user_ids``."""
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.middleware.auth import require_admin
from app.models import PublicHoliday, User, VacationSupplement
from app.routers.admin_carryovers import lock_year_closing, previous_year_open
from app.routers.admin_helpers import lock_user_rows
from app.routers.admin_users import ANONYMIZED_USERNAME_PREFIX
from app.schemas.vacation_start import (
    VacationStartList, VacationStartRow, VacationStartSet, VacationStartSetResponse,
    VacationStartStatus, VacationStartYear,
)
from app.services import admin_change_audit, calculation_service
from app.services.closure_split_service import resplit_after_budget_change
from app.services.date_filters import date_in_year
from app.services.timezone_service import today_local

router = APIRouter(prefix="/api/admin/vacation-start", tags=["admin"], dependencies=[Depends(require_admin)])

OUTSIDE_WINDOW_DETAIL = (
    "{name}: {year} liegt außerhalb des Beschäftigungszeitraums (erster/letzter Arbeitstag)."
)


def _assert_year(year: int) -> None:
    if year < 2000 or year > 2100:
        raise HTTPException(status_code=400, detail=f"Ungültiges Jahr: {year} (erlaubt 2000–2100)")
    if year > today_local().year:
        raise HTTPException(status_code=400, detail=f"Das Jahr {year} hat noch nicht begonnen.")


def _supplements(db: Session, tenant_id, year: int) -> dict:
    return {r.user_id: r for r in db.query(VacationSupplement).filter(
        VacationSupplement.tenant_id == tenant_id,  # F-026
        VacationSupplement.year == year,
    ).all()}


@router.get("/status", response_model=VacationStartStatus)
def vacation_start_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Jahre mit fehlender Angabe: das laufende Jahr und das Vorjahr, solange es
    noch auf den Übertrag wirkt. Dazu das Vorjahr, falls es noch abzuschließen ist."""
    tid, current = current_user.tenant_id, today_local().year
    missing = {y: calculation_service.vacation_start_open_user_ids(db, tid, y)
               for y in (current - 1, current)}
    years = [y for y in sorted(missing) if missing[y]]
    closed = set(calculation_service.closed_years_in_range(db, tid, years))
    return VacationStartStatus(years=[
        VacationStartYear(year=y, open_count=len(missing[y]), closed=y in closed) for y in years
    ], previous_year_open=previous_year_open(db, tid, current))


def _list(db: Session, current_user: User, year: int) -> dict:
    tid = current_user.tenant_id
    supplements = _supplements(db, tid, year)
    answered = [uid for uid, r in supplements.items() if r.taken_before_days is not None]
    users = db.query(User).filter(
        User.tenant_id == tid,  # F-026
        ~User.username.startswith(ANONYMIZED_USERNAME_PREFIX, autoescape=True),
        or_(User.is_active.is_(True), date_in_year(User.last_work_day, year), User.id.in_(answered)),
    ).order_by(User.last_name, User.first_name).all()
    wh_by_user = calculation_service.wh_changes_by_user(db, tid, [u.id for u in users])
    holidays = {h for (h,) in db.query(PublicHoliday.date).filter(
        PublicHoliday.tenant_id == tid,  # F-026
        date_in_year(PublicHoliday.date, year),
    ).all()}
    missing = calculation_service.vacation_start_open_user_ids(db, tid, year, users=users, wh_by_user=wh_by_user)

    rows = []
    for u in users:
        row = supplements.get(u.id)
        taken = row.taken_before_days if row is not None else None
        account = calculation_service.get_vacation_account(
            db, u, year, holidays=holidays, wh_changes=wh_by_user.get(u.id, []))
        if taken is None and account["entitlement_days"] <= 0:
            continue  # nicht beschäftigt oder ohne Urlaubsanspruch
        carryover = Decimal(str(account["budget_days"])) - Decimal(str(account["entitlement_days"]))
        rows.append(VacationStartRow(
            user_id=str(u.id), first_name=u.first_name, last_name=u.last_name,
            created_on=calculation_service.user_created_on(u),
            entitlement_days=account["entitlement_days"], carryover_days=float(carryover),
            booked_days=account["booked_days"],
            taken_before_days=float(taken) if taken is not None else None,
            remaining_days=account["remaining_days"], needs_check=u.id in missing,
        ))
    rows.sort(key=lambda r: not r.needs_check)  # stabil: je Gruppe nach Namen
    return {
        "year": year,
        "closed": bool(calculation_service.closed_years_in_range(db, tid, [year])),
        "open_count": len(missing),
        "rows": rows,
    }


@router.get("/{year}", response_model=VacationStartList)
def list_vacation_start(
    year: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Alle im Jahr beschäftigten Personen mit Urlaubsanspruch, auch ausgeblendete;
    wer noch gefragt ist, steht oben."""
    _assert_year(year)
    return _list(db, current_user, year)


@router.put("/{year}", response_model=VacationStartSetResponse)
def set_vacation_start(
    year: int,
    data: VacationStartSet,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Angaben mehrerer Personen speichern, alles oder nichts (``null`` entfernt).

    Ein abgeschlossenes Jahr ist erlaubt: Es wird nur gemeldet, Übertrag und
    Betriebsferien-Aufteilung folgen beim erneuten Jahresabschluss."""
    _assert_year(year)
    tid = current_user.tenant_id
    wanted = {i.user_id: i.taken_before_days for i in data.items}
    # Reihenfolge wie set_vacation_supplement: Jahresabschluss-Sperre, dann Ankersperren.
    lock_year_closing(db, tid, year)
    users = lock_user_rows(db, tid, wanted)
    if len(users) != len(wanted):
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")

    supplements = _supplements(db, tid, year)
    changed = []
    for user in users:
        db.refresh(user)
        value = wanted[user.id]
        days = Decimal(str(value)).quantize(Decimal("0.1")) if value is not None else None
        if days is not None and calculation_service._entitlement_window(user, year) is None:
            raise HTTPException(status_code=400, detail=OUTSIDE_WINDOW_DETAIL.format(
                name=f"{user.first_name} {user.last_name}", year=year))
        row = supplements.get(user.id)
        before = row.taken_before_days if row is not None else None
        if days == before:
            continue
        if row is None:
            db.add(VacationSupplement(tenant_id=tid, user_id=user.id, year=year, days=0,
                                      taken_before_days=days, updated_by=current_user.id))
        elif days is None and row.days == 0:
            db.delete(row)  # die Zeile trug nur diese Angabe
        else:
            row.taken_before_days, row.updated_by = days, current_user.id
        admin_change_audit.log_vacation_start(
            db, user_id=user.id, tenant_id=tid, changed_by=current_user.id,
            year=year, before=before, after=days,
        )
        changed.append(user.id)

    hints = []
    if changed:
        db.flush()
        hints = [
            calculation_service.stale_year_closing_warning(db, tid, [year]),
            resplit_after_budget_change(db, tid, {year}, changed),
        ]
    db.commit()
    return {**_list(db, current_user, year), "warning": " ".join(h for h in hints if h) or None}
