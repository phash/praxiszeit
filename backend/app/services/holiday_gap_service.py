"""R3-B2-02: ein weggefallener Feiertag mitten in einer eigenen Abwesenheit.

Die Buchungspfade (Direktbuchung, Urlaubsantrag, Änderungsantrag) überspringen
Feiertage. Fällt ein Feiertag danach weg (eigener Feiertag gelöscht oder
verschoben, Bundesland-Wechsel), steht der Tag in der Spanne ohne Buchung da:
volles Tagessoll ohne Abwesenheit, Saldo −Tagessoll, im Kalender eine Lücke.

Ob dort nachgebucht werden soll, ist fachlich nicht geregelt (Urlaub kostet einen
Tag, war so nicht beantragt und kann das Budget überschreiten). Deshalb wird
NICHTS gebucht — die Feiertagswege nennen die betroffenen Personen und Tage im
``warning`` der Antwort, die Verwaltung entscheidet. Betriebsferien-Zeilen bucht
``company_closures.resave_closures_for_dates`` selbst nach (R2-B2-02) und zählen
hier nicht.

Erkannt wird eine Lücke, wenn die Person am weggefallenen Tag ein Tagessoll > 0
hat (Snapshot, Beschäftigungsfenster), dort weder Abwesenheit noch Zeiteintrag
trägt und am vorherigen UND nächsten Arbeitstag DER PERSON (Tagessoll > 0 laut
Snapshot, kein Feiertag, kein freier Sondertag, im Beschäftigungsfenster — R4-B2-02:
Tagesplan, Blöcke und Wechsel haben freie Werktage ohne Zeile) eine Abwesenheit
desselben Typs liegt. Die Art der Abwesenheit wird bewusst nicht
genannt (Art. 9 DSGVO: Krank).
"""
from datetime import date, timedelta
from typing import Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models import Absence, PublicHoliday, TimeEntry, User
from app.services import calculation_service, special_days_service

GAP_HINT_MAX = 10
_SEARCH_DAYS = 10  # so weit links/rechts nach dem Nachbar-Arbeitstag suchen


def _neighbour(db: Session, user: User, d: date, step: int, off_days: set, wh) -> Optional[date]:
    """Vorheriger (``step=-1``) bzw. nächster Arbeitstag der Person: Tagessoll > 0
    laut Snapshot, kein Feiertag/freier Sondertag, im Beschäftigungsfenster."""
    cur = d
    for _ in range(_SEARCH_DAYS):
        cur = cur + timedelta(days=step)
        if cur.weekday() >= 5 or cur in off_days:
            continue
        if not calculation_service._within_employment_window(user, cur):
            return None
        schedule = calculation_service.get_schedule_for_date(db, user, cur, wh_changes=wh)
        if calculation_service.get_daily_target_for_date(user, cur, schedule) > 0:
            return cur
    return None


def absence_gaps(db: Session, tenant_id, removed_dates: Iterable[date]) -> List[Tuple[User, date]]:
    """(Person, Tag) je Lücke, sortiert nach Tag und Name."""
    days = sorted({d for d in removed_dates if d.weekday() < 5})
    if not days:
        return []
    lo, hi = days[0] - timedelta(days=_SEARCH_DAYS), days[-1] + timedelta(days=_SEARCH_DAYS)
    holidays = {
        h.date for h in db.query(PublicHoliday.date).filter(
            PublicHoliday.tenant_id == tenant_id,  # F-026
            PublicHoliday.date >= lo, PublicHoliday.date <= hi,
        ).all()
    }
    rows = db.query(Absence.user_id, Absence.date, Absence.type, Absence.closure_id).filter(
        Absence.tenant_id == tenant_id,  # F-026
        Absence.date >= lo, Absence.date <= hi,
    ).all()
    by_user: dict = {}
    for r in rows:
        by_user.setdefault(r.user_id, {}).setdefault(r.date, []).append(r)
    if not by_user:
        return []
    users = {
        u.id: u for u in db.query(User).filter(
            User.tenant_id == tenant_id,  # F-026
            User.id.in_(list(by_user.keys())),
        ).all()
    }
    worked = {
        (r.user_id, r.date) for r in db.query(TimeEntry.user_id, TimeEntry.date).filter(
            TimeEntry.tenant_id == tenant_id,  # F-026
            TimeEntry.user_id.in_(list(by_user.keys())),
            TimeEntry.date.in_(days),
        ).all()
    }
    off_days = holidays | special_days_service.free_special_days_in_range(db, tenant_id, lo, hi)
    wh_by_user = calculation_service.wh_changes_by_user(db, tenant_id, list(users.keys()))
    gaps: List[Tuple[User, date]] = []
    for d in days:
        if d in holidays:
            continue  # (noch/wieder) Feiertag — keine Lücke
        for uid, per_day in by_user.items():
            user = users.get(uid)
            if user is None or per_day.get(d) or (uid, d) in worked:
                continue
            wh = wh_by_user.get(uid, [])
            prev_d = _neighbour(db, user, d, -1, off_days, wh)
            next_d = _neighbour(db, user, d, 1, off_days, wh)
            if prev_d is None or next_d is None:
                continue
            left = {r.type for r in per_day.get(prev_d, []) if r.closure_id is None}
            right = {r.type for r in per_day.get(next_d, []) if r.closure_id is None}
            if not (left & right):
                continue
            if not calculation_service._within_employment_window(user, d):
                continue
            schedule = calculation_service.get_schedule_for_date(db, user, d, wh_changes=wh)
            if calculation_service.get_daily_target_for_date(user, d, schedule) <= 0:
                continue
            gaps.append((user, d))
    gaps.sort(key=lambda g: (g[1], g[0].last_name or "", g[0].first_name or ""))
    return gaps


def absence_gap_hint(db: Session, tenant_id, removed_dates: Iterable[date]) -> Optional[str]:
    """Hinweistext zu ``absence_gaps`` (None = keine Lücke)."""
    gaps = absence_gaps(db, tenant_id, removed_dates)
    if not gaps:
        return None
    shown = ", ".join(
        f"{(u.first_name or '').strip()} {(u.last_name or '').strip()} ({d.strftime('%d.%m.%Y')})".strip()
        for u, d in gaps[:GAP_HINT_MAX]
    )
    if len(gaps) > GAP_HINT_MAX:
        shown += f" und {len(gaps) - GAP_HINT_MAX} weitere"
    return (
        "Ein weggefallener Feiertag liegt mitten in einer Abwesenheit, die an diesem Tag keine "
        f"Buchung hat: {shown}. Dort gilt jetzt das volle Tagessoll. PraxisZeit bucht nichts nach — "
        "bitte prüfen und die Abwesenheit für den Tag bei Bedarf nachtragen."
    )
