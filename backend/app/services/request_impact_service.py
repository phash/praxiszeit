"""#628: Was bewirkt ein Antrag? Vorschau vor dem Absenden.

Setzt nur zusammen: Tage, Grenzen und Stunden kommen aus ``calculation_service``, die
Aufteilung der Betriebsferien (#314) aus ``closure_split_service``. Liest nur — keine
Sperre, kein ``flush``; verbindlich prüft weiter die Genehmigung.
"""
from datetime import date, timedelta
from decimal import Decimal
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.hours_format import format_hours_hm
from app.models import Absence, AbsenceType, TimeEntry, User, YearCarryover
from app.models.change_request import ChangeRequest, ChangeRequestStatus, ChangeRequestType
from app.models.vacation_request import VacationRequest, VacationRequestStatus
from app.services import calculation_service as cs
from app.services import closure_split_service, settings_service
from app.services.timezone_service import today_local

ZERO = Decimal('0')


def vacation_request_impact(
    db: Session, user: User, start: date, end: date, absence_type: AbsenceType, half_day: bool,
    replaced: Optional[VacationRequest] = None,
) -> dict:
    """Auswirkung eines Urlaubsantrags (``VacationRequestPreview``). Der Aufrufer hat die
    Prüfungen des Anlegens schon ausgeführt. ``replaced`` = der offene Antrag, den diese
    Eingaben beim Bearbeiten ersetzen; er zählt nicht als anderer offener Antrag."""
    wh_changes = cs.user_wh_changes(db, user)  # F-026
    year_cache: dict = {}
    candidates = cs.request_workday_candidates(db, user.tenant_id, start, end, year_cache=year_cache)
    costs = cs.vacation_day_costs(
        db, user, candidates, half_day, wh_changes=wh_changes, year_cache=year_cache)
    booked = cs.absence_booking_dates(db, user, candidates, absence_type, wh_changes=wh_changes)

    years: List[dict] = []
    conversion: List[dict] = []
    warnings: List[str] = []
    released = ZERO  # Stunden, um die umgebuchte Schließtage das Konto ändern
    overtime_dates: List[date] = []
    if absence_type == AbsenceType.VACATION:
        cost_by_year = cs.sum_by_year(costs)
        conversion, released, freed_days = _closure_conversion(
            db, user, {d.year for d in candidates}, cost_by_year, wh_changes, year_cache)
        years = _vacation_years(
            db, user, costs, cost_by_year, freed_days, replaced, wh_changes, year_cache, warnings)
    elif absence_type == AbsenceType.OVERTIME:
        overtime_dates = booked

    warnings += _removed_entries_warnings(db, user, booked)
    for year in cs.closed_years_in_range(db, user.tenant_id, sorted({d.year for d in booked})):
        warnings.append(f"{year} ist bereits abgeschlossen. Nach der Genehmigung muss die Verwaltung "
                        "den Jahresabschluss erneut ausführen.")

    overtime = None
    if conversion or any(cs.tracks_hours_on(db, user, d, wh_changes) for d in overtime_dates):
        overtime = _overtime(db, user, overtime_dates, released, replaced, wh_changes, year_cache)
        if overtime["balance_after"] < 0:
            warnings.append("Nach allen geplanten und beantragten Tagen läge das Stundenkonto bei "
                            f"−{format_hours_hm(-overtime['balance_after'])} h.")

    return {
        "days": float(sum(costs.values(), ZERO)),
        "counted_dates": sorted(costs),
        "approval_blocker": _approval_blocker(db, user, candidates, booked),
        "warnings": warnings,
        "years": years,
        "closure_conversion": conversion,
        "overtime": overtime,
    }


def _approval_blocker(db: Session, user: User, candidates: List[date], booked: List[date]) -> Optional[str]:
    """Was ``admin_vacations.review_vacation_request`` ablehnt, das Stellen aber nicht."""
    from app.routers.admin_helpers import zero_hours_absence_detail  # lokal: kein Router-Import beim Laden

    if not candidates:
        return "Keine gültigen Arbeitstage im Zeitraum"
    # Beim Bearbeiten ohne neuen Zeitraum prüft das Speichern die Tage nicht erneut.
    taken = db.query(Absence.date).filter(
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.user_id == user.id,
        Absence.date.in_(candidates),
    ).order_by(Absence.date).first()
    if taken:
        return f"Am {taken[0].strftime('%d.%m.%Y')} existiert bereits eine Abwesenheit."
    if not booked:
        return zero_hours_absence_detail(candidates)
    return None


def _removed_entries_warnings(db: Session, user: User, booked: List[date]) -> List[str]:
    """``review_vacation_request`` löscht die Zeiteinträge der gebuchten Tage — für
    Mitarbeitende kann das nur heute sein."""
    by_day: Dict[date, List[str]] = {}
    for entry in db.query(TimeEntry).filter(
        TimeEntry.tenant_id == user.tenant_id,  # F-026
        TimeEntry.user_id == user.id,
        TimeEntry.date.in_(booked),
    ).order_by(TimeEntry.date, TimeEntry.start_time).all():
        start = entry.start_time.strftime('%H:%M')
        by_day.setdefault(entry.date, []).append(
            f"{start}–{entry.end_time.strftime('%H:%M')}" if entry.end_time else f"ab {start}")
    return [f"Am {d.strftime('%d.%m.%Y')} sind schon Zeiten erfasst ({', '.join(times)}). "
            "Die Genehmigung löscht sie." for d, times in by_day.items()]


def _vacation_years(db, user, costs, cost_by_year, freed_days, replaced, wh_changes, year_cache,
                    warnings) -> List[dict]:
    """Je Jahr mit Kosten die Zahlen der Karte „Urlaub {Jahr}“ vor und nach dem Antrag.

    Gerechnet wird wie die Karte (``vacation_planning_figures``): offene Anträge — auch der
    neue — wirken über die Nachbarjahre auf Übertrag und verplante Tage. Deshalb gilt
    ``available − pending_other − cost = plannable_after``."""
    own: Dict[int, Decimal] = {}
    if replaced is not None and replaced.absence_type == AbsenceType.VACATION.value:
        old_dates = [
            d for d in cs.request_workday_candidates(
                db, user.tenant_id, replaced.date, replaced.end_date or replaced.date, year_cache=year_cache)
            if cs._within_employment_window(user, d)
        ]
        own = cs.vacation_day_cost_by_year(
            db, user, old_dates, bool(replaced.half_day), wh_changes=wh_changes, year_cache=year_cache)
    cost_years = sorted(y for y, cost in cost_by_year.items() if cost > 0)
    pending = {
        y: cs._pending_vacation_days(db, user, y, wh_changes) - own.get(y, ZERO)
        for y in {n for y in cost_years for n in (y - 1, y, y + 1)}
    }
    delta = {y: days + cost_by_year.get(y, ZERO) for y, days in pending.items()}
    practice_deadline = settings_service.get_carryover_deadline_default(db, user.tenant_id)

    result = []
    for year in cost_years:
        account = cs.get_vacation_account(db, user, year, wh_changes=wh_changes)
        limits = cs.vacation_limits(db, user, year, delta, wh_changes=wh_changes, account=account)
        cost = cost_by_year[year]
        available = limits.available
        if limits.reserved_for_next_year > 0:
            # Die Grenze lässt umwandelbare Schließtage dann weg; was die Genehmigung
            # tatsächlich umbucht, wird trotzdem frei.
            available += freed_days.get(year, ZERO)
        after = _day(available - delta[year])
        # Alter Urlaub geht zuerst weg: was gebucht und sonst beantragt ist, vor diesem Antrag.
        deadline = cs.vacation_carryover_deadline(user, year - 1, practice_deadline)
        carryover = (Decimal(str(account["budget_days"])) - Decimal(str(account["entitlement_days"]))
                     + limits.provisional_carryover)
        old_open = max(ZERO, cs.previous_year_open_vacation_days(
            db, user, year, carryover, account["taken_before_days"], deadline, today_local(),
        ) - pending[year])
        in_time = sum((c for d, c in costs.items()
                       if d.year == year and (deadline is None or d <= deadline)), ZERO)
        result.append({
            "year": year,
            "remaining": _day(account["remaining_days"]),
            "available": _day(available),
            "provisional_carryover": _day(limits.provisional_carryover),
            "reserved_for_next_year": _day(limits.reserved_for_next_year),
            "pending_other": _day(pending[year]),
            "cost": _day(cost),
            "from_previous_year": _day(min(in_time, old_open)),
            "plannable_after": after,
        })
        if limits.carryover_pending:
            warnings.append(f"Der Rest aus {year - 1} kommt mit dem Jahresabschluss dazu.")
        if after < 0:
            missing = f"{-after:.1f}".replace(".", ",")
            warnings.append(
                "Zusammen mit den anderen offenen Anträgen "
                + (f"fehlt {missing} Urlaubstag" if after == -1 else f"fehlen {missing} Urlaubstage")
                + f" für {year}. Die Verwaltung entscheidet.")
    return result


def _day(value) -> float:
    return float(Decimal(str(value)).quantize(Decimal('0.1')))  # gerundet wie die Karte


def _closure_conversion(db, user, years, cost_by_year, wh_changes, year_cache) -> tuple:
    """#314: ``(Schließtage, die Überstundenausgleich werden; Änderung des Kontos in Stunden;
    dadurch frei werdende Urlaubstage je Jahr)`` — dieselben Jahre und dieselbe Reihenfolge
    wie ``resplit_after_budget_change``."""
    if not settings_service.get_bool_setting(
        db, "closure_overtime_after_vacation", user.tenant_id, False
    ):
        return [], ZERO, {}
    new_types: dict = {}
    for year in sorted(years - set(cs.closed_years_in_range(db, user.tenant_id, years))):
        following = closure_split_service._following_years(db, user.tenant_id, year)
        for y in [year, *following]:
            for absence, new_type in closure_split_service.closure_split(
                    db, user.tenant_id, y, {user.id}, without_carryover=y != year, delta_by_year=cost_by_year):
                new_types[absence.id] = (absence.date, absence.type, new_type)
    changed = {d: new for d, old, new in new_types.values() if new != old}
    hours = cs.freizeitausgleich_hours_by_day(db, user, changed, wh_changes=wh_changes, year_cache=year_cache)
    conversion = [{"date": d, "hours": _hours(hours.get(d, ZERO))}
                  for d in sorted(changed) if changed[d] == AbsenceType.OVERTIME]
    freed_days: Dict[int, Decimal] = {}
    for d, new in changed.items():
        info = cs._request_year_info(db, user.tenant_id, d.year, year_cache)
        weight = cs.vacation_day_weight(d, info["holidays"], info["special_cfg"])
        freed_days[d.year] = freed_days.get(d.year, ZERO) + (weight if new == AbsenceType.OVERTIME else -weight)
    released = sum((-h if changed[d] == AbsenceType.OVERTIME else h for d, h in hours.items()), ZERO)
    return conversion, released, freed_days


def _hours(value: Decimal) -> float:
    return float(value.quantize(Decimal('0.01')))


def _overtime(db, user, dates, released, replaced, wh_changes, year_cache) -> dict:
    """Stundenkonto jetzt und nach allen feststehenden, beantragten und neuen Tagen —
    ohne Ende am 31.12., anders als die Jahresende-Projektion (#402)."""
    today = today_local()
    cutoff = cs.get_soll_cutoff_date(db, user, today)
    if cutoff in dates:
        cutoff -= timedelta(days=1)  # die Genehmigung löscht die heutigen Zeiten

    def lost(days) -> Decimal:
        return sum(cs.freizeitausgleich_hours_by_day(
            db, user, days, wh_changes=wh_changes, year_cache=year_cache).values(), ZERO)

    # Das Konto beginnt am 01.01. des jüngsten Übertrags; frühere Tage bewegen es nicht.
    first_year = db.query(func.max(YearCarryover.year)).filter(
        YearCarryover.tenant_id == user.tenant_id,  # F-026
        YearCarryover.user_id == user.id,
        YearCarryover.year <= today.year,
    ).scalar() or 0

    def cleared(days) -> Decimal:
        """Bis zum Stichtag steht das Soll schon im Konto; dort kostet ein Ausgleichstag
        das Ist, das die Genehmigung löscht."""
        return sum((cs.get_range_actual(db, user, d, d, wh_changes=wh_changes)
                    for d in days if d <= cutoff and d.year >= first_year), ZERO)

    planned = {d for (d,) in db.query(Absence.date).filter(
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.user_id == user.id,
        Absence.type == AbsenceType.OVERTIME,
        Absence.date > cutoff,
    ).all()}
    parts = {
        "balance": cs.get_overtime_account(db, user, today.year, today.month, cutoff_date=cutoff),
        "planned": -lost(planned),
        "pending": -_pending_overtime(
            db, user, cutoff, set(dates), replaced, lost, cleared, wh_changes, year_cache),
        "this_request": released - lost(d for d in dates if d > cutoff) - cleared(dates),
    }
    return {**{k: _hours(v) for k, v in parts.items()}, "balance_after": _hours(sum(parts.values(), ZERO))}


def _pending_overtime(db, user, cutoff, own_dates, replaced, lost, cleared, wh_changes, year_cache) -> Decimal:
    """Stunden, um die die ANDEREN offenen Anträge auf Überstundenausgleich das Konto
    senken: Urlaubsanträge und Änderungsanträge. Jeder Tag zählt einmal; Tage, deren
    Genehmigung an einer vorhandenen Abwesenheit scheitert, zählen nicht."""
    days: set = set()
    for vr in db.query(VacationRequest).filter(
        VacationRequest.tenant_id == user.tenant_id,  # F-026
        VacationRequest.user_id == user.id,
        VacationRequest.status == VacationRequestStatus.PENDING.value,
        VacationRequest.absence_type == AbsenceType.OVERTIME.value,
    ).all():
        if replaced is None or vr.id != replaced.id:
            days.update(cs.absence_booking_dates(db, user, cs.request_workday_candidates(
                db, user.tenant_id, vr.date, vr.end_date or vr.date, year_cache=year_cache,
            ), AbsenceType.OVERTIME, wh_changes=wh_changes))

    changes = db.query(ChangeRequest).filter(
        ChangeRequest.tenant_id == user.tenant_id,  # F-026
        ChangeRequest.user_id == user.id,
        ChangeRequest.entry_kind == "absence",
        ChangeRequest.status == ChangeRequestStatus.PENDING,
        ChangeRequest.request_type.in_([ChangeRequestType.CREATE, ChangeRequestType.UPDATE]),
    ).all()
    days.update(cr.proposed_date for cr in changes
                if cr.request_type == ChangeRequestType.CREATE and cr.proposed_date
                and cr.proposed_absence_type == AbsenceType.OVERTIME.value)
    absences = {a.id: a for a in db.query(Absence).filter(
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.user_id == user.id,
        Absence.date.in_(days | {cr.proposed_date for cr in changes if cr.proposed_date})
        | Absence.id.in_({cr.absence_id for cr in changes if cr.absence_id}),
    ).all()}
    taken = own_dates | {a.date for a in absences.values()}
    days -= taken
    total = lost(d for d in days if d > cutoff) + cleared(days)

    # Bis zum Stichtag fehlt ein leerer Tag dem Konto schon (Soll ohne Ist), danach nicht.
    def loss(d: date, booked: Optional[AbsenceType]) -> Decimal:
        return lost([d]) if booked == AbsenceType.OVERTIME or (booked is None and d <= cutoff) else ZERO

    for cr in changes:
        absence = absences.get(cr.absence_id)
        if cr.request_type != ChangeRequestType.UPDATE or absence is None:
            continue
        if (cr.proposed_absence_type or absence.type.value) != AbsenceType.OVERTIME.value:
            continue
        old, new = absence.date, cr.proposed_date or absence.date
        if new != old and new in days | taken:
            continue
        change = loss(new, AbsenceType.OVERTIME) - loss(old, absence.type)
        if new != old:
            change += loss(old, None) - loss(new, None) + cleared([new])
        total += max(ZERO, change)  # frei wird erst mit der Genehmigung etwas
    return total
