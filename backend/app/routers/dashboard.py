from fastapi import APIRouter, Depends, Query, HTTPException, Request
from sqlalchemy.orm import Session
from datetime import date, timedelta
from decimal import Decimal
from typing import List, Optional
from app.database import get_db
from app.models import User, TimeEntry, UserRole, WorkingHoursChange
from app.models.absence import Absence, AbsenceType
from app.services.date_filters import date_in_year
from app.middleware.auth import get_current_user
from app.schemas.reports import AbsenceYearSummary, MonthlyDashboard, OvertimeAccount, OvertimeHistory, VacationAccount, YtdOvertime, MissingBookings, MissingBookingEntry, WeeklyOverviewRow
from app.services import calculation_service, milog_service, reclamp_audit
from app.services.calculation_service import get_schedule_for_date, get_daily_target_for_date
from app.services.holiday_service import is_holiday
from app.services.special_days_service import get_special_day_config, special_day_target
from app.services.timezone_service import today_local, now_local
from app.services.settings_service import (
    SHOW_YEAR_END_OVERTIME_EMPLOYEE_DASHBOARD, get_bool_setting, get_carryover_deadline_default,
)

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


def _get_missing_bookings_for_user(db: Session, user: User, tenant_id=None,
                                   wh_changes: Optional[List[WorkingHoursChange]] = None) -> List[MissingBookingEntry]:
    """Find open entries (end_time NULL) and workdays without any entry/absence.

    tenant_id is the explicit tenant context for the caller. It is forwarded
    to is_holiday() — CLAUDE.md mandates passing tenant_id on every
    holiday lookup (multi-tenant correctness). ``wh_changes`` = optionaler
    Preload der Verlaufszeilen (Team-Widget: eine Query für alle).
    """
    today = today_local()
    if wh_changes is None:
        wh_changes = calculation_service.user_wh_changes(db, user)
    # Nutzer ohne Soll/Ist-Zeiterfassung (z.B. das technische Bootstrap-Admin-
    # Konto, track_hours=False) werden nicht zur Buchung erwartet -> keine
    # "Buchung fehlt"-Warnungen. Teil A: laut Vertrags-Snapshot, nie die
    # User-Zeile — je TAG: offene Einträge an Tagen mit Stundenzählung bleiben
    # sichtbar, auch wenn heute nicht gezählt wird; fehlende Tage entscheidet die
    # Tagesschleife unten über das Tagessoll (0 an Tagen ohne Stundenzählung).
    track_values = calculation_service._track_hours_values(db, user, wh_changes)
    if True not in track_values:
        return []
    tracked_on = calculation_service._tracked_day_predicate(db, user, wh_changes, track_values)

    if tenant_id is None:
        tenant_id = user.tenant_id
    entries: List[MissingBookingEntry] = []

    # 1) Open entries: end_time is NULL, date < today
    open_entries = db.query(TimeEntry).filter(
        TimeEntry.user_id == user.id,
        TimeEntry.tenant_id == tenant_id,  # F-026
        TimeEntry.end_time.is_(None),
        TimeEntry.date < today,
    ).order_by(TimeEntry.date).all()

    for te in open_entries:
        if not tracked_on(te.date):
            continue
        entries.append(MissingBookingEntry(
            date=te.date,
            type="open",
            start_time=te.start_time.strftime("%H:%M") if te.start_time else None,
        ))

    # 2) Workdays without any time entry or absence (current month only)
    first_of_month = today.replace(day=1)
    # Respect first_work_day
    start_date = max(first_of_month, user.first_work_day) if user.first_work_day else first_of_month
    # Respect last_work_day
    end_date = min(today - timedelta(days=1), user.last_work_day) if user.last_work_day and user.last_work_day < today else today - timedelta(days=1)

    if start_date > end_date:
        return entries

    # Get all dates with time entries this month
    entry_dates = set(
        row[0] for row in db.query(TimeEntry.date).filter(
            TimeEntry.user_id == user.id,
            TimeEntry.tenant_id == tenant_id,  # F-026
            TimeEntry.date >= start_date,
            TimeEntry.date <= end_date,
        ).all()
    )

    # Get all dates with absences this month
    absence_dates = set()
    absences = db.query(Absence).filter(
        Absence.user_id == user.id,
        Absence.tenant_id == tenant_id,  # F-026
        Absence.date >= start_date,
        Absence.date <= end_date,
    ).all()
    for absence in absences:
        a_end = absence.end_date or absence.date
        d = max(absence.date, start_date)
        while d <= min(a_end, end_date):
            absence_dates.add(d)
            d += timedelta(days=1)

    # calc-02: freie/verkuerzte Sondertage (24./31.12., Verkuerzungen) mitrechnen —
    # ein Tag mit Sondertag-Soll 0 ist kein Tag mit fehlender Buchung.
    special_cfg = get_special_day_config(db, tenant_id, today.year)

    # Check each day using calculation_service for correct per-date targets
    d = start_date
    while d <= end_date:
        schedule = get_schedule_for_date(db, user, d, wh_changes)
        daily_target = float(special_day_target(
            d, get_daily_target_for_date(user, d, schedule), special_cfg))
        is_workday = daily_target > 0
        if is_workday and d not in entry_dates and d not in absence_dates:
            if not is_holiday(db, d, tenant_id=tenant_id):
                entries.append(MissingBookingEntry(date=d, type="missing"))
        d += timedelta(days=1)

    entries.sort(key=lambda e: e.date)
    return entries


@router.get("/", response_model=MonthlyDashboard)
def get_dashboard(
    year: Optional[int] = Query(None, ge=2000, le=2100, description="Year (default: current year)"),
    month: Optional[int] = Query(None, ge=1, le=12, description="Month (default: current month)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get dashboard data for current or specified month.
    Shows target, actual, and balance for the month.
    """
    # Use current month if not specified
    now = now_local()
    year = year or now.year
    month = month or now.month

    # #313: Soll/Ist/Saldo nur bis zum letzten abgeschlossenen Arbeitstag → kein
    # Monatsanfangs-Minus. Für vergangene Monate liegt der Stichtag nach dem
    # Monatsende, der volle Monat zählt also unverändert.
    cutoff = calculation_service.get_soll_cutoff_date(db, current_user)
    target = calculation_service.get_monthly_target(db, current_user, year, month, up_to_date=cutoff)
    actual = calculation_service.get_monthly_actual(db, current_user, year, month, up_to_date=cutoff)
    balance = calculation_service.get_monthly_balance(db, current_user, year, month, up_to_date=cutoff)

    return MonthlyDashboard(
        year=year,
        month=month,
        target_hours=target,
        actual_hours=actual,
        balance=balance,
        # Spec 14/P20: nur eigene Sammelzeilen (current_user), auch unter Impersonation.
        schedule_change_notices=reclamp_audit.schedule_change_notices(db, current_user),
    )


@router.get("/overtime", response_model=OvertimeAccount)
def get_overtime_account(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get overtime account with monthly history.
    Shows cumulative overtime balance and history for each month.
    """
    # Get first time entry to determine start
    first_entry = db.query(TimeEntry).filter(
        TimeEntry.user_id == current_user.id,
        TimeEntry.tenant_id == current_user.tenant_id,  # F-026
    ).order_by(TimeEntry.date).first()

    history = []
    now = now_local()

    # #313: laufender Monat nur bis zum letzten abgeschlossenen Arbeitstag — der
    # Stichtag trimmt allein den aktuellen Monat (vergangene Monate liegen davor).
    cutoff = calculation_service.get_soll_cutoff_date(db, current_user)

    # #150 / Fix #3: Soll/Ist/Saldo/Konto je Monat in EINEM Single-Pass holen.
    # detailed[(y,m)] liefert target/actual (bitgleich zu get_monthly_target/
    # get_monthly_actual) UND cumulative (bitgleich zu get_overtime_account) —
    # so entfallen die zusätzlichen Per-Monat-Calls (vorher O(Monate²)).
    # Invarianten gepinnt in test_overtime_history_matches_account /
    # test_overtime_history_detailed_matches_monthly.
    history_detail = calculation_service.get_overtime_history_detailed(
        db, current_user, now.year, now.month, cutoff_date=cutoff
    )

    if first_entry:
        start_year = first_entry.date.year
        start_month = first_entry.date.month

        current_year = start_year
        current_month = start_month

        # Build history month by month
        while (current_year < now.year) or (current_year == now.year and current_month <= now.month):
            entry = history_detail.get((current_year, current_month))
            if entry is not None:
                target = entry.target
                actual = entry.actual
                cumulative = entry.cumulative
                paid_out = entry.paid_out
            else:
                # Months before the history range (e.g. before the first time
                # entry / carryover in an untracked-or-empty case) — fall back to
                # the exact previous behaviour: 0 cumulative + direct per-month
                # Soll/Ist (get_overtime_account would also yield 0.00 here).
                target = calculation_service.get_monthly_target(db, current_user, current_year, current_month, up_to_date=cutoff)
                actual = calculation_service.get_monthly_actual(db, current_user, current_year, current_month, up_to_date=cutoff)
                cumulative = Decimal('0.00')
                paid_out = Decimal('0')
            balance = actual - target

            history.append(OvertimeHistory(
                year=current_year,
                month=current_month,
                target=target,
                actual=actual,
                balance=balance,
                cumulative=cumulative,
                paid_out_hours=float(paid_out.quantize(Decimal('0.01'))),
            ))

            # Move to next month
            if current_month == 12:
                current_month = 1
                current_year += 1
            else:
                current_month += 1

    # Current balance
    current_month_detail = history_detail.get((now.year, now.month))
    current_balance = current_month_detail.cumulative if current_month_detail is not None else Decimal('0.00')

    # #377 § 2 Abs. 2 MiLoG: self-scoped weiche Warnungen im EIGENEN Überstundenkonto
    # (der manuell buchende Minijobber sieht sie hier, unabhängig vom clock_out-Push).
    # Perf: KEIN zweiter Overtime-Pass — history_detail/current_month_detail sind
    # oben bereits berechnet (mit cutoff = month-to-date).
    milog_warnings: list[str] = []
    # Teil A (Task 11): beide Flags aus dem Monatsvertrag des laufenden Monats.
    # F002: Stundenzählung an irgendeinem Tag des Monats (``month_has_account``).
    if milog_service.month_has_account(db, current_user, now.year, now.month):
        _actual = current_month_detail.actual if current_month_detail is not None else Decimal('0.00')
        _chk = milog_service.milog_50_check(db, current_user, now.year, now.month, monthly_actual=_actual)
        if _chk:
            milog_warnings.append(milog_service.milog_50_warning_text(_chk))
        _aging = milog_service.settlement_aging(db, current_user, today_local(), detailed=history_detail)
        if _aging and (_aging["overdue"] or _aging["due_soon"] or _aging.get("incomplete")):
            milog_warnings.append(milog_service.settlement_warning_text(_aging))
        # #377 Baustein 2b: weiche Plausibilitäts-Warnung, wenn ein Fix-Modus-MA
        # sein Monats-Ist über der vereinbarten Monatszeit erfasst hat.
        _exceeded = milog_service.monthly_exceeded_check(db, current_user, now.year, now.month, up_to_date=cutoff)
        if _exceeded:
            milog_warnings.append(milog_service.monthly_exceeded_warning_text(_exceeded))

    # #402: bereits feststehender künftiger Freizeitausgleich + projizierter
    # Jahresende-Saldo. projected nur setzen, wenn künftiger Ausgleich existiert
    # (sonst None → Frontend blendet die Zeile aus).
    
    # Die Berechnung und Anzeige der Jahresende-Projektion kann der Tenant
    # für das Mitarbeiter-Dashboard deaktivieren.
    show_year_end_projection = get_bool_setting(
        db,
        SHOW_YEAR_END_OVERTIME_EMPLOYEE_DASHBOARD,
        tenant_id=current_user.tenant_id,
        default=True,
    )

    future_comp = Decimal("0")
    projected = None

    if show_year_end_projection:
        future_comp = calculation_service.future_freizeitausgleich_impact(
            db,
            current_user,
            cutoff_date=cutoff,
        )

        if future_comp > 0:
            projected = float(current_balance) - float(future_comp)

    return OvertimeAccount(
        current_balance=current_balance,
        history=history,
        milog_warnings=milog_warnings,
        future_comp_hours=float(future_comp),
        projected_year_end=projected,
    )


@router.get("/weekly-overview", response_model=List[WeeklyOverviewRow])
def get_weekly_overview(
    weeks: int = Query(8, ge=1, le=53, description="Anzahl Wochen bis einschließlich der laufenden"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """#500: Wochenübersicht der angemeldeten Person — die letzten ``weeks``
    ISO-Wochen bis einschließlich der laufenden, **älteste zuerst** (wie
    ``/dashboard/overtime``.history).

    Pro Woche Soll/Ist/Saldo und das Überstundenkonto zum Wochenende — exakt die
    Rechnung des Admin-Wochenberichts (#329) über
    ``calculation_service.get_week_summary``. Die laufende Woche zählt „bis heute"
    (#313-Stichtag, wie die Monatsübersicht dieses Dashboards).

    Wie die Monatsübersicht beginnt die Liste frühestens mit der Woche des ersten
    Zeiteintrags; ohne Zeiteinträge oder ohne Stundenzählung ist sie leer.
    """
    first_entry = db.query(TimeEntry).filter(
        TimeEntry.user_id == current_user.id,
        TimeEntry.tenant_id == current_user.tenant_id,  # F-026
    ).order_by(TimeEntry.date).first()
    if not first_entry:
        return []

    today = today_local()
    current_monday = today - timedelta(days=today.weekday())
    first_monday = first_entry.date - timedelta(days=first_entry.date.weekday())
    monday = max(current_monday - timedelta(weeks=weeks - 1), first_monday)

    # Teil A: Stundenzählung an IRGENDEINEM Tag des Zeitraums (wie die
    # Admin-Wochen-/Monatsberichte, ``tracks_hours_in_range``), nicht nur heute.
    if not calculation_service.tracks_hours_in_range(db, current_user, monday, today):
        return []

    cutoff = calculation_service.get_soll_cutoff_date(db, current_user)  # #313

    mondays: List[date] = []
    while monday <= current_monday:
        mondays.append(monday)
        monday += timedelta(weeks=1)

    # Ultrareview: alle Wochen in EINER Kontoberechnung (gleiche Zahlen wie
    # get_week_summary je Woche, das der Admin-Wochenbericht nutzt).
    rows: List[WeeklyOverviewRow] = []
    for week in calculation_service.get_week_summaries(db, current_user, mondays, cutoff):
        iso = week.week_start.isocalendar()
        rows.append(WeeklyOverviewRow(
            week_start=week.week_start,
            week_end=week.week_end,
            iso_year=iso[0],
            iso_week=iso[1],
            target=float(week.target),
            actual=float(week.actual),
            balance=float(week.balance),
            cumulative=float(week.cumulative),
            paid_out_hours=float(week.paid_out.quantize(Decimal('0.01'))),
        ))
    return rows


@router.get("/ytd-overtime", response_model=YtdOvertime)
def get_ytd_overtime(
    year: Optional[int] = Query(None, ge=2000, le=2100, description="Year (default: current year)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get year-to-date overtime summary.
    Calculates target and actual hours from Jan 1 to today.
    """
    now = now_local()
    year = year or now.year

    cutoff = calculation_service.get_soll_cutoff_date(db, current_user)  # #313
    summary = calculation_service.get_ytd_summary(db, current_user, year, cutoff_date=cutoff)

    return YtdOvertime(
        year=year,
        **summary
    )


@router.get("/absence-summary", response_model=AbsenceYearSummary)
def get_absence_summary(
    request: Request,
    year: Optional[int] = Query(None, ge=2000, le=2100, description="Year (default: current year)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """calc-03: Abwesenheitstage des Jahres für die Kachel im Mitarbeiter-Dashboard.

    Alle Spalten tagebasiert über ``calculation_service.absence_days`` (Tagessoll
    DES TAGES, Halbtag, MA ohne Stundenzählung), Urlaub wie im Urlaubskonto — dieselben
    Zahlen wie ``/admin/reports/yearly-absences``.
    """
    year = year or now_local().year
    absences = db.query(Absence).filter(
        Absence.user_id == current_user.id,
        Absence.tenant_id == current_user.tenant_id,  # F-026
        date_in_year(Absence.date, year),
    ).all()
    impersonating = getattr(request.state, "is_impersonating", False)
    if impersonating:
        # Art. 9: auch Abwesenheiten mit eigenem Grund (z. B. „Reha“) sind
        # sensibel — dieselbe Regel wie absences._is_sensitive.
        from app.routers.absences import _is_sensitive
        absences = [a for a in absences if not _is_sensitive(a)]
    by_type: dict = {}
    for a in absences:
        by_type.setdefault(a.type, []).append(a)

    def _days(absence_type) -> float:
        return float(
            calculation_service.absence_days(
                db, current_user, by_type.get(absence_type, [])
            ).quantize(Decimal('0.1'))
        )

    vacation_days = float(calculation_service.get_vacation_account(db, current_user, year)['booked_days'])
    sick = _days(AbsenceType.SICK)
    training = _days(AbsenceType.TRAINING)
    overtime = _days(AbsenceType.OVERTIME)
    other = _days(AbsenceType.OTHER)
    paid = _days(AbsenceType.PAID_LEAVE)
    if impersonating:
        # Art. 9 DSGVO (wie absences.py, #514): unter „Login als …" liest ein Admin
        # ohne Protokollzeile — Krank/Sonstiges/Bez. Freistellung werden nicht
        # ausgeliefert (null) und zählen nicht in „Gesamt".
        return AbsenceYearSummary(
            year=year,
            vacation_days=vacation_days,
            sick_days=None,
            training_days=training,
            overtime_days=overtime,
            other_days=None,
            paid_leave_days=None,
            total_days=vacation_days + training + overtime,
        )
    return AbsenceYearSummary(
        year=year,
        vacation_days=vacation_days,
        sick_days=sick,
        training_days=training,
        overtime_days=overtime,
        other_days=other,
        paid_leave_days=paid,
        total_days=vacation_days + sick + training + overtime + other + paid,
    )


@router.get("/vacation", response_model=VacationAccount)
def get_vacation_account(
    year: Optional[int] = Query(None, ge=2000, le=2100, description="Year (default: current year)"),
    user_id: Optional[str] = Query(None, description="User ID (admin only)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get vacation account for a year.
    Shows budget, used, and remaining vacation in hours and days.

    Regular users can only query their own data.
    Admins can query any user's data by providing user_id.
    """
    year = year or now_local().year

    # Determine which user to query
    target_user = current_user

    if user_id:
        # Only admins can query other users
        if current_user.role != UserRole.ADMIN:
            raise HTTPException(status_code=403, detail="Zugriff verweigert")

        # F-026: explicit tenant scoping
        target_user = db.query(User).filter(
            User.id == user_id,
            User.tenant_id == current_user.tenant_id,
        ).first()
        if not target_user:
            raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")

    account = calculation_service.get_vacation_account(db, target_user, year)

    # #627: Frist der Person, sonst der Praxis, sonst keine — dieselbe Regel wie der
    # Admin-Banner (Gesamtreview 1.20 B5).
    practice_deadline = get_carryover_deadline_default(db, target_user.tenant_id)
    carryover_deadline = calculation_service.vacation_carryover_deadline(target_user, year, practice_deadline)

    # Jahresend-Warnung (Q4 des laufenden Jahres, #501: erst ab einem ganzen
    # offenen Urlaubstag) — dieselbe Regel wie der Admin-Banner.
    has_warning = calculation_service.has_year_end_vacation_warning(
        account["remaining_days"], year, today_local()
    )

    planning = calculation_service.vacation_planning_figures(db, target_user, year, account)  # #585
    fields = {**account, **planning}

    # #627: Urlaub aus dem Vorjahr (Übertrag oder voraussichtlicher Übertrag) bis zur Frist.
    previous_deadline = calculation_service.vacation_carryover_deadline(target_user, year - 1, practice_deadline)
    previous_open = calculation_service.previous_year_open_vacation_days(
        db, target_user, year,
        planning["carryover_days"] + planning["provisional_carryover_days"],
        account["taken_before_days"], previous_deadline, today_local(),
    )

    return VacationAccount(
        year=year,
        carryover_deadline=carryover_deadline,
        has_carryover_warning=has_warning,
        previous_year_open_days=float(previous_open),
        previous_year_deadline=previous_deadline,
        **fields
    )


@router.get("/missing-bookings", response_model=MissingBookings)
def get_missing_bookings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get missing/open bookings for current user."""
    # Ohne Stundenzählung (Snapshot von heute) liefert der Helper [].
    missing = _get_missing_bookings_for_user(db, current_user, tenant_id=current_user.tenant_id)
    return MissingBookings(
        user_id=str(current_user.id),
        first_name=current_user.first_name,
        last_name=current_user.last_name,
        entries=missing
    )


@router.get("/missing-bookings/team", response_model=List[MissingBookings])
def get_team_missing_bookings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get missing/open bookings for all active employees (admin only)."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Zugriff verweigert")

    users = db.query(User).filter(
        User.is_active == True,
        User.is_hidden == False,
        User.tenant_id == current_user.tenant_id,  # F-026: explicit tenant scoping
    ).order_by(User.last_name).all()
    # Teil A: Stundenzählung laut Snapshot von heute statt SQL-Filter auf die
    # User-Zeile (die zukunftsdatierte Zeilen erst beim nächsten Schreiben
    # spiegelt). EIN Preload der Verlaufszeilen für alle Personen.
    wh_by_user = calculation_service.wh_changes_by_user(
        db, current_user.tenant_id, [u.id for u in users])  # F-026

    results = []
    for user in users:
        missing = _get_missing_bookings_for_user(
            db, user, tenant_id=current_user.tenant_id, wh_changes=wh_by_user.get(user.id, []),
        )
        if missing:
            results.append(MissingBookings(
                user_id=str(user.id),
                first_name=user.first_name,
                last_name=user.last_name,
                entries=missing
            ))
    return results
