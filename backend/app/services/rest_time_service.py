"""
Service for calculating rest time violations between work shifts.

German law requires minimum 11 hours of rest between two working days.
"""
from datetime import date, datetime, timedelta
from typing import List, Dict, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.core.hours_format import format_rest_hm
from app.services.timezone_service import hours_between
from app.services.date_filters import date_in_year, date_in_month
from app.services import work_window_service
from app.models import User, TimeEntry
from app.config import settings


DEFAULT_MIN_REST_HOURS = 11  # German law default


def get_min_rest_hours() -> float:
    """Get configured minimum rest time in hours."""
    return getattr(settings, 'MIN_REST_HOURS', DEFAULT_MIN_REST_HOURS)


def check_rest_time_violations(
    db: Session,
    user: User,
    year: int,
    month: Optional[int] = None,
    min_rest_hours: Optional[float] = None
) -> List[Dict]:
    """
    Check for rest time violations for a user.

    A violation occurs when the time between the end of the last entry
    of one work day and the start of the first entry of the next work day
    is less than min_rest_hours. Split shifts (multiple entries on the same
    day) are correctly handled by grouping entries by date first.

    Args:
        db: Database session
        user: User to check
        year: Year to check
        month: Optional month to check (None = full year)
        min_rest_hours: Minimum required rest hours (default: 11)

    Returns:
        List of violation dicts with date info and actual rest hours
    """
    if min_rest_hours is None:
        min_rest_hours = get_min_rest_hours()

    # Build query
    query = db.query(TimeEntry).filter(
        TimeEntry.tenant_id == user.tenant_id,  # F-026
        TimeEntry.user_id == user.id,
        TimeEntry.end_time.isnot(None)
    )

    if month:
        query = query.filter(date_in_month(TimeEntry.date, year, month))
    else:
        query = query.filter(date_in_year(TimeEntry.date, year))

    entries = query.order_by(TimeEntry.date, TimeEntry.start_time).all()

    # zeit-05: der letzte Arbeitstag VOR dem Zeitraum gehört in die Paarbildung,
    # sonst bleibt ein Verstoß über die Monats-/Jahresgrenze (30.04. → 01.05.,
    # 31.12. → 01.01.) in jedem Bericht unsichtbar. Gemeldet wird nur, wenn
    # day2 im Zeitraum liegt (unten: der erste Tag der Liste ist Vorlauf).
    period_start = date(year, month or 1, 1)
    prev_day = db.query(func.max(TimeEntry.date)).filter(
        TimeEntry.tenant_id == user.tenant_id,  # F-026
        TimeEntry.user_id == user.id,
        TimeEntry.end_time.isnot(None),
        TimeEntry.date < period_start,
    ).scalar()
    if prev_day is not None:
        entries = db.query(TimeEntry).filter(
            TimeEntry.tenant_id == user.tenant_id,  # F-026
            TimeEntry.user_id == user.id,
            TimeEntry.end_time.isnot(None),
            TimeEntry.date == prev_day,
        ).all() + entries

    # Group entries by date: find the last end_time and first start_time per day.
    # This correctly handles split shifts (e.g. 08:00-12:00 + 14:00-18:00)
    # by not treating the intra-day gap as a rest-time violation.
    day_last_end: Dict = {}
    day_first_start: Dict = {}
    for entry in entries:
        if not entry.end_time or not entry.start_time:
            continue
        d = entry.date
        # §5 misst die TATSÄCHLICHE Anwesenheit → die ungekappten Rohstempel (#201),
        # nicht die work-window-gekappten Zeiten. Sonst erscheint die Ruhelücke
        # größer als sie ist (spätes Ausstempeln / frühes Einstempeln) und ein
        # echter §5-Verstoß bleibt unentdeckt. Fallback für Rows ohne Kappung.
        # Ende über ``presence_end``: beim automatisch geschlossenen Eintrag ist
        # das Rohende 23:59 kein Stempel (P18, Gesamtreview 1.20 B1).
        eff_end = work_window_service.presence_end(entry)
        eff_start = entry.raw_start_time or entry.start_time
        if d not in day_last_end or eff_end > day_last_end[d]:
            day_last_end[d] = eff_end
        if d not in day_first_start or eff_start < day_first_start[d]:
            day_first_start[d] = eff_start

    # Check rest time between consecutive days that have entries
    sorted_days = sorted(day_last_end.keys())
    violations = []

    for i in range(1, len(sorted_days)):
        prev_date = sorted_days[i - 1]
        curr_date = sorted_days[i]
        if curr_date < period_start:
            continue

        # #540 (A1-10): über UTC — über die Zeitumstellung ±1 h richtig.
        rest_hours = hours_between(
            prev_date, day_last_end[prev_date], curr_date, day_first_start[curr_date],
        )

        if rest_hours < min_rest_hours:
            violations.append({
                "day1_date": str(prev_date),
                "day1_end": str(day_last_end[prev_date]),
                "day2_date": str(curr_date),
                "day2_start": str(day_first_start[curr_date]),
                "actual_rest_hours": round(rest_hours, 2),
                "min_rest_hours": min_rest_hours,
                "deficit_hours": round(min_rest_hours - rest_hours, 2),
            })

    return violations


def check_all_users_violations(
    db: Session,
    year: int,
    month: Optional[int] = None,
    min_rest_hours: Optional[float] = None,
    tenant_id=None,
    users: Optional[List[User]] = None,
) -> List[Dict]:
    """
    Check rest time violations for the given employees (default: all active).

    A2-6 (Audit 2026-11-07): der Bericht übergibt ``users`` aus
    ``export_service.export_users`` — auch Ausgeschiedene mit Einträgen im
    Zeitraum, Ausgeblendete nur auf Wunsch. Vorher fielen Ausgeschiedene aus
    der Vorjahres-Auswertung.

    Returns list of violations grouped by employee.
    """
    if users is None:
        # F-026: zusaetzlich explizit auf den Tenant scopen (belt-and-suspenders ueber RLS).
        user_query = db.query(User).filter(User.is_active == True)  # noqa: E712
        if tenant_id is not None:
            user_query = user_query.filter(User.tenant_id == tenant_id)
        users = user_query.all()
    # H-1 (Review 2026-06-23): §18 ArbZG — exempt_from_arbzg-MA (leitende
    # Angestellte) gehoeren NICHT in den Ruhezeit-Report (der Echtzeit-Check beim
    # Einstempeln schliesst sie bereits aus).
    users = [u for u in users if not u.exempt_from_arbzg]

    all_violations = []
    for user in users:
        violations = check_rest_time_violations(db, user, year, month, min_rest_hours)
        if violations:
            all_violations.append({
                "user_id": str(user.id),
                "first_name": user.first_name,
                "last_name": user.last_name,
                "violations": violations,
                "violation_count": len(violations),
            })

    return all_violations


REST_TIME_WARNING_CODE = "REST_TIME_WARNING"


# Ruhezeit als H:MM, abgerundet — 10:59 h bleibt 10:59, nie „11.0h“ (eine
# Quelle mit dem XLS-Import, ``app.core.hours_format``).
_fmt_rest = format_rest_hm


def _presence_start(entry):
    return entry.raw_start_time or entry.start_time


def rest_time_warnings(db: Session, user: User, entry, *, exclude_entry_id=None) -> List[str]:
    """R1-D-01: weiche § 5-Warnung (11 h Ruhezeit) für einen neuen oder
    geänderten Eintrag — DIE eine Prüfung für ``clock_in``, Anlegen/Bearbeiten
    (MA und Verwaltung) und Änderungsantrag (Stellen und Genehmigung).

    ``entry`` ist ein Eintrag oder ein gleich gebautes Objekt (``date``,
    ``start_time``, ``end_time``, ``raw_start_time``, ``raw_end_time``,
    ``auto_closed``) mit den Zeiten, die gespeichert werden (sollen).
    Gemessen wird wie in ``check_rest_time_violations``: Rohstempel
    (``raw_start_time or start_time``, Ende über
    ``work_window_service.presence_end`` — das synthetische 23:59 eines
    automatisch geschlossenen Eintrags ist kein Ende), über UTC
    (``hours_between``), Tage mit Einträgen; ein geteilter Dienst am selben Tag
    ist Pause, keine Ruhezeit.

    Zwei Richtungen:
    - zurück: letztes Arbeitsende des letzten Arbeitstags davor → erster Beginn
      des Tages, wenn DIESER Eintrag den Tag beginnt;
    - vor: Arbeitsende des Tages → erster Beginn des nächsten Arbeitstags, wenn
      dieser Eintrag geschlossen ist und den Tag beendet.
    Keine Sperre (§ 5 Abs. 2/§ 7 erlauben Kürzungen; die Aufzeichnung muss wahr
    bleiben). §18-Personen (``exempt_from_arbzg``) → keine Warnung."""
    if user is None or user.exempt_from_arbzg or entry.start_time is None:
        return []
    min_rest = get_min_rest_hours()
    d = entry.date
    start = _presence_start(entry)
    end = work_window_service.presence_end(entry) if entry.end_time is not None else None

    def _others(q):
        q = q.filter(TimeEntry.tenant_id == user.tenant_id, TimeEntry.user_id == user.id)  # F-026
        if exclude_entry_id is not None:
            q = q.filter(TimeEntry.id != exclude_entry_id)
        return q

    same_day = _others(db.query(TimeEntry)).filter(TimeEntry.date == d).all()
    warnings: List[str] = []

    if all(_presence_start(e) >= start for e in same_day):
        prev_day = _others(db.query(func.max(TimeEntry.date))).filter(
            TimeEntry.date < d, TimeEntry.end_time.isnot(None),
        ).scalar()
        if prev_day is not None:
            prev_end = max(
                work_window_service.presence_end(e)
                for e in _others(db.query(TimeEntry)).filter(
                    TimeEntry.date == prev_day, TimeEntry.end_time.isnot(None),
                ).all()
            )
            rest = hours_between(prev_day, prev_end, d, start)
            if rest < min_rest:
                warnings.append(
                    f"{REST_TIME_WARNING_CODE}: Nur {_fmt_rest(rest)} h Ruhezeit seit dem "
                    f"Arbeitsende am {prev_day.strftime('%d.%m.%Y')} um {prev_end.strftime('%H:%M')} "
                    f"(Minimum: {min_rest:g} h, §5 ArbZG)"
                )

    closed_same_day = [e for e in same_day if e.end_time is not None]
    if end is not None and all(work_window_service.presence_end(e) <= end for e in closed_same_day):
        next_day = _others(db.query(func.min(TimeEntry.date))).filter(TimeEntry.date > d).scalar()
        if next_day is not None:
            next_start = min(
                _presence_start(e)
                for e in _others(db.query(TimeEntry)).filter(TimeEntry.date == next_day).all()
            )
            rest = hours_between(d, end, next_day, next_start)
            if rest < min_rest:
                warnings.append(
                    f"{REST_TIME_WARNING_CODE}: Nur {_fmt_rest(rest)} h Ruhezeit bis zum "
                    f"Arbeitsbeginn am {next_day.strftime('%d.%m.%Y')} um {next_start.strftime('%H:%M')} "
                    f"(Minimum: {min_rest:g} h, §5 ArbZG)"
                )
    return warnings


def presence_key(entry) -> tuple:
    """(Datum, Beginn, Ende) der Anwesenheit — ändert sich nichts daran, ist eine
    Bearbeitung für § 5 unerheblich (keine erneute Warnung für eine reine
    Notiz- oder Pausenänderung)."""
    end = work_window_service.presence_end(entry) if entry.end_time is not None else None
    return (entry.date, _presence_start(entry), end)
