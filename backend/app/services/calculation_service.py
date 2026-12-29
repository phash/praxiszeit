import logging
from datetime import date, datetime, timedelta, timezone
from app.services.timezone_service import LOCAL_TZ, today_local
from app.services.date_filters import date_in_year, date_in_month, date_in_range
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from calendar import monthrange
from typing import Any, Dict, Iterable, List, NamedTuple, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import and_, func, extract, or_
from app.models import User, TimeEntry, Absence, AbsenceReason, PublicHoliday, AbsenceType, WorkingHoursChange, YearCarryover, OvertimePayout
from app.services import special_days_service, settings_service, work_blocks_service
from app.services.work_blocks_service import SOLL_SCALE

logger = logging.getLogger(__name__)


class Schedule(NamedTuple):
    """#431: der vollstaendige Vertrags-Snapshot fuer EIN Datum.

    Aufgeloest aus der jeweils juengsten ``WorkingHoursChange`` mit
    ``effective_from <= target_date``; gibt es keine, aus den aktuellen
    User-Feldern (der Rueckfallwert fuer die Zeit vor der ersten erfassten
    Aenderung — dieselbe Semantik wie ``user.weekly_hours`` seit #415).

    Spec 2026-10-08 (P6): ``blocks``/``block_pauses`` OHNE Vorgabewert — eine
    uebersehene Konstruktor-Stelle soll laut scheitern.
    """

    weekly_hours: Decimal
    use_daily_schedule: bool
    day_hours: tuple          # (Mo, Di, Mi, Do, Fr), je Optional[Decimal]
    work_days_per_week: int
    blocks: Optional[tuple]        # 5 × tuple[(start_min, end_min), …] oder None
    block_pauses: Optional[tuple]  # 5 × Optional[int]; None-Einträge = Altzeile
    # Teil A (Vertragsverlauf): Anspruch, Stundenzählung, Minijob — ohne Vorgabewert.
    vacation_days: Decimal
    track_hours: bool
    milog_working_time_account: bool
    agreed_monthly_hours: Optional[Decimal]  # None = aus weekly_hours abgeleitet
    use_fixed_monthly_target: bool
    # #613: Wechsel alle N Wochen (``ScheduleRotation``) oder None — ohne
    # Vorgabewert. ``day_hours``/``blocks``/``block_pauses`` sind dann die der
    # Zykluswoche des aufgelösten Datums, ``weekly_hours``/``work_days_per_week``
    # das Mittel über den Zyklus (MiLoG ``× 13/3``, Anzeige).
    rotation: Optional["ScheduleRotation"]


class ScheduleRotation(NamedTuple):
    """#613: der Wechsel einer Verlaufszeile, gesehen von EINEM Datum aus."""

    rotation: work_blocks_service.Rotation
    week: int                 # Zykluswoche des Datums (0 … N−1)
    mean_day_hours: tuple     # 5 × Optional[Decimal] — die Mittelspalten der Zeile


def _latest_change(
    db: Session,
    user: User,
    target_date: date,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Optional[WorkingHoursChange]:
    """Juengste Aenderung mit ``effective_from <= target_date``. Query-Pfad und
    In-Memory-Pfad mit identischer Semantik (``ORDER BY effective_from DESC
    LIMIT 1``)."""
    if wh_changes is None:
        return db.query(WorkingHoursChange).filter(
            WorkingHoursChange.user_id == user.id,
            WorkingHoursChange.tenant_id == user.tenant_id,  # F-026
            WorkingHoursChange.effective_from <= target_date,
        ).order_by(WorkingHoursChange.effective_from.desc()).first()
    change = None
    for c in wh_changes:
        if c.effective_from <= target_date and (
            change is None or c.effective_from > change.effective_from
        ):
            change = c
    return change


def _earliest_change(
    db: Session,
    user: User,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Optional[WorkingHoursChange]:
    """Aelteste Aenderung der Person (Zwilling von ``_latest_change``; ``ORDER BY
    effective_from ASC LIMIT 1``). Query- und In-Memory-Pfad gleich."""
    if wh_changes is None:
        return db.query(WorkingHoursChange).filter(
            WorkingHoursChange.user_id == user.id,
            WorkingHoursChange.tenant_id == user.tenant_id,  # F-026
        ).order_by(WorkingHoursChange.effective_from.asc()).first()
    change = None
    for c in wh_changes:
        if change is None or c.effective_from < change.effective_from:
            change = c
    return change


def _contract_fields(row: WorkingHoursChange) -> dict:
    """Die fuenf Vertragsfelder aus einer Verlaufszeile. Den Rückfall auf die
    User-Zeile (keine Verlaufszeile) liest allein ``get_schedule_for_date`` —
    dort sieht ihn der Wächter ``test_no_live_contract_field_read``."""
    return dict(
        vacation_days=Decimal(str(row.vacation_days)),
        track_hours=bool(row.track_hours),
        milog_working_time_account=bool(row.milog_working_time_account),
        agreed_monthly_hours=_dec_or_none(row.agreed_monthly_hours),
        use_fixed_monthly_target=bool(row.use_fixed_monthly_target),
    )


def _dec_or_none(value) -> Optional[Decimal]:
    return None if value is None else Decimal(str(value))


def _parsed_blocks(holder, raw) -> Optional[work_blocks_service.ParsedWeek]:
    """Parse-Cache am ORM-Objekt (Spec 3.6): der Preload-Pfad (#449) löst
    hunderte Tage gegen dieselbe Zeile auf. Geprüft wird die IDENTITÄT des
    JSON-Werts — eine Neuzuweisung (einziger erlaubter Änderungsweg) macht den
    Cache ungültig.

    Gesamtreview B3: strukturell kaputtes JSON (nur per Hand in der Datenbank
    erzeugbar — jeder Schreibweg prüft streng) gilt wie NULL als „keine Blöcke"
    (E8) und wird geloggt, statt ``ValueError`` zu werfen. Vorher endeten
    ``/me/work-schedule``, Dashboard, der Admin-Monatsbericht (eine kaputte
    Person sperrte die ganze Team-Tabelle), Stempeln und jede Soll-Rechnung der
    Person in HTTP 500. Folgen: das Soll bleibt unberührt (es liest Blöcke nie,
    sondern die materialisierten ``hours_*``), die Kappung entfällt an diesen
    Tagen wie an jedem Tag ohne Blöcke, gestempelt werden kann weiter (§16).
    Auch das Scheitern landet im Cache — eine Warnung je Zeile, nicht je Tag."""
    cache = getattr(holder, "_parsed_blocks", None)
    if cache is not None and cache[0] is raw:
        return cache[1]
    try:
        parsed = work_blocks_service.parse_week_blocks(raw)
    except ValueError as exc:
        logger.warning(
            "Arbeitszeit-Blöcke nicht lesbar (%s %s): %r — gelten als „keine Blöcke“",
            type(holder).__name__, getattr(holder, "id", None), str(exc),
        )
        parsed = None
    holder._parsed_blocks = (raw, parsed)
    return parsed


def _parsed_rotation(change) -> Optional[work_blocks_service.Rotation]:
    """#613: Parse-Cache am ORM-Objekt wie :func:`_parsed_blocks`. Kaputtes JSON
    (nur per Hand in der Datenbank erzeugbar) → Log-Warnung und Rückfall auf das
    Mittel der Zeile, nie 500."""
    raw = getattr(change, "rotation", None)
    cache = getattr(change, "_parsed_rotation", None)
    if cache is not None and cache[0] is raw:
        return cache[1]
    try:
        parsed = work_blocks_service.parse_rotation(raw)
    except (ValueError, ArithmeticError) as exc:
        logger.warning(
            "Wechsel der Arbeitszeit nicht lesbar (%s %s): %r — es gilt das Mittel der Zeile",
            type(change).__name__, getattr(change, "id", None), str(exc),
        )
        parsed = None
    change._parsed_rotation = (raw, parsed)
    return parsed


def schedule_from_row(user: User, change: WorkingHoursChange, target_date: date) -> Schedule:
    """Snapshot einer Verlaufszeile für ``target_date`` — von
    :func:`get_schedule_for_date` genutzt und von der Vorschau für eine noch
    nicht gespeicherte (transiente) Zeile. #613: im Wechsel die Tageswerte und
    Blöcke der Zykluswoche des Datums."""
    mean = (
        _dec_or_none(change.hours_monday),
        _dec_or_none(change.hours_tuesday),
        _dec_or_none(change.hours_wednesday),
        _dec_or_none(change.hours_thursday),
        _dec_or_none(change.hours_friday),
    )
    rot = _parsed_rotation(change)
    if rot is not None:
        k = work_blocks_service.rotation_week_index(rot, target_date)
        week = rot.weeks[k]
        day_hours, blocks, pauses = week.day_hours, week.blocks, week.pauses
        use_daily, rotation = True, ScheduleRotation(rot, k, mean)
    else:
        # E8: NULL in der Verlaufszeile = keine Blöcke, KEIN Rückfall.
        parsed = _parsed_blocks(change, change.blocks)
        day_hours = mean
        blocks = parsed.blocks if parsed else None
        pauses = parsed.pauses if parsed else None
        use_daily, rotation = bool(change.use_daily_schedule), None
    return Schedule(
        weekly_hours=Decimal(str(change.weekly_hours)),
        use_daily_schedule=use_daily,
        day_hours=day_hours,
        work_days_per_week=int(
            change.work_days_per_week
            if change.work_days_per_week is not None
            else user.work_days_per_week
        ),
        blocks=blocks,
        block_pauses=pauses,
        **_contract_fields(change),
        rotation=rotation,
    )


def get_schedule_for_date(
    db: Session,
    user: User,
    target_date: date,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Schedule:
    """#431: DIE eine Aufloesung des Vertragszustands zu einem Datum.

    Vor #431 war nur ``weekly_hours`` historisiert; Modus, Tageswerte und
    Arbeitstage kamen live von der User-Zeile — jede Aenderung verschob damit
    still das Soll der gesamten Vergangenheit. Alle vier Werte stecken jetzt in
    derselben Snapshot-Zeile, deshalb genuegt EIN Lookup (und der bereits
    vorhandene ``wh_changes``-Preload der Hot-Loops).

    Teil A: ``vacation_days``, ``track_hours``, ``milog_working_time_account``,
    ``agreed_monthly_hours``, ``use_fixed_monthly_target`` folgen einer eigenen
    Regel: keine Zeile → User-Zeile; Datum vor der ersten Zeile → Werte der
    ERSTEN Zeile (die User-Zeile ist nur Spiegel des Heute); sonst juengste
    Zeile ≤ Datum. Stunden/Modus/Tage/Bloecke fallen weiter auf die User-Zeile.
    """
    change = _latest_change(db, user, target_date, wh_changes)
    if change is not None:
        return schedule_from_row(user, change, target_date)
    first = _earliest_change(db, user, wh_changes)
    if first is not None:
        contract = _contract_fields(first)
    else:
        contract = dict(
            vacation_days=Decimal(str(user.vacation_days)),
            track_hours=bool(user.track_hours),
            milog_working_time_account=bool(user.milog_working_time_account),
            agreed_monthly_hours=_dec_or_none(user.agreed_monthly_hours),
            use_fixed_monthly_target=bool(user.use_fixed_monthly_target),
        )
    # Kein Eintrag → aktuelle User-Felder. Dies ist die EINZIGE Stelle im Code,
    # die user.weekly_hours / user.hours_* / user.work_days_per_week /
    # user.work_blocks sowie die fuenf Vertragsfelder (vacation_days, track_hours,
    # milog_working_time_account, agreed_monthly_hours, use_fixed_monthly_target)
    # direkt lesen darf.
    parsed = _parsed_blocks(user, getattr(user, "work_blocks", None))
    return Schedule(
        weekly_hours=Decimal(str(user.weekly_hours)),
        use_daily_schedule=bool(getattr(user, 'use_daily_schedule', False)),
        day_hours=(
            _dec_or_none(user.hours_monday),
            _dec_or_none(user.hours_tuesday),
            _dec_or_none(user.hours_wednesday),
            _dec_or_none(user.hours_thursday),
            _dec_or_none(user.hours_friday),
        ),
        work_days_per_week=int(user.work_days_per_week),
        blocks=parsed.blocks if parsed else None,
        block_pauses=parsed.pauses if parsed else None,
        **contract,
        rotation=None,  # #613: die User-Zeile trägt keinen Wechsel (nur das Mittel)
    )


def tracks_hours_on(
    db: Session,
    user: User,
    d: date,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> bool:
    """Zaehlt die Person an diesem Tag Stunden (``track_hours`` laut Snapshot)?"""
    return get_schedule_for_date(db, user, d, wh_changes).track_hours


class MonthContract(NamedTuple):
    """Teil A, Task 11: die Minijob-Felder (und ``track_hours``) eines MONATS —
    Snapshot am Monatsersten. Minijob-Felder ändern sich nur zum Monatsersten
    (Schreibregel), deshalb gilt der Wert des 1. für den ganzen Monat.
    ``track_hours`` darf dagegen an jedem Tag wechseln: „hat der Monat ein
    Arbeitszeitkonto?" fragt :func:`tracks_hours_in_range` (F002), nicht dieses Feld."""

    track_hours: bool
    milog_working_time_account: bool
    agreed_monthly_hours: Optional[Decimal]  # None = aus weekly_hours abgeleitet
    use_fixed_monthly_target: bool

    @property
    def fixed_mode(self) -> bool:
        """Festes Monats-Soll (#377 2b): Flag UND eine vereinbarte Zahl > 0."""
        agreed = self.agreed_monthly_hours
        return bool(self.use_fixed_monthly_target and agreed and agreed > 0)


def month_contract(
    db: Session,
    user: User,
    year: int,
    month: int,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> MonthContract:
    """Teil A, Task 11: DER Monatsvertrag (Snapshot am 1. des Monats)."""
    schedule = get_schedule_for_date(db, user, date(year, month, 1), wh_changes)
    return MonthContract(
        track_hours=schedule.track_hours,
        milog_working_time_account=schedule.milog_working_time_account,
        agreed_monthly_hours=schedule.agreed_monthly_hours,
        use_fixed_monthly_target=schedule.use_fixed_monthly_target,
    )


def user_wh_changes(db: Session, user: User) -> List[WorkingHoursChange]:
    """EIN Preload der Verlaufszeilen einer Person (F-026), aufsteigend nach
    ``effective_from`` — DIE Stelle fuer den Einzelpersonen-Preload."""
    return db.query(WorkingHoursChange).filter(
        WorkingHoursChange.user_id == user.id,
        WorkingHoursChange.tenant_id == user.tenant_id,  # F-026
    ).order_by(WorkingHoursChange.effective_from).all()




def wh_changes_by_user(db: Session, tenant_id, user_ids) -> Dict:
    """EIN Preload der Verlaufszeilen mehrerer Personen (F-026):
    ``{user_id: [WorkingHoursChange, …]}`` aufsteigend nach ``effective_from``;
    Personen ohne Zeile fehlen im Dict (Aufrufer: ``.get(uid, [])``)."""
    by_user: Dict = {}
    ids = list(user_ids)
    if not ids:
        return by_user
    for row in db.query(WorkingHoursChange).filter(
        WorkingHoursChange.tenant_id == tenant_id,  # F-026
        WorkingHoursChange.user_id.in_(ids),
    ).order_by(WorkingHoursChange.effective_from).all():
        by_user.setdefault(row.user_id, []).append(row)
    return by_user


def _months_between(start: date, end: date):
    """(Jahr, Monat) von ``start`` bis ``end`` einschließlich."""
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        m += 1
        if m > 12:
            m = 1
            y += 1


def tracks_hours_in_range(
    db: Session,
    user: User,
    start: date,
    end: date,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> bool:
    """Zaehlt die Person an IRGENDEINEM Tag in ``start``..``end`` Stunden?

    Der Snapshot ist stueckweise konstant: innerhalb des Zeitraums gilt der Wert
    am ``start`` oder der einer Zeile, die im Zeitraum wirksam wird. Damit genuegt
    ein Blick auf diese Zeilen — keine Schleife je Tag, eine Query ohne Preload."""
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)
    if tracks_hours_on(db, user, start, wh_changes):
        return True
    return any(start < c.effective_from <= end and bool(c.track_hours) for c in wh_changes)


# Ohne Verlaufszeile (``wh_changes=[]``) liest der Resolver die User-Zeile —
# unabhaengig vom Datum; dieser Wert ist nur ein Platzhalter fuer den Aufruf.
_ANY_DATE = date(2000, 1, 1)


def _track_hours_values(db: Session, user: User, wh_changes: List[WorkingHoursChange]) -> set:
    """Alle ``track_hours``-Werte, die der Snapshot der Person je annehmen kann:
    die der Verlaufszeilen (vor der ersten Zeile gelten deren Werte), ohne Zeile
    der der User-Zeile — Aufloesungsregel Teil A, ueber den Resolver gelesen
    (ohne Verlaufszeile haengt das Ergebnis nicht vom Datum ab)."""
    if wh_changes:
        return {bool(c.track_hours) for c in wh_changes}
    return {get_schedule_for_date(db, user, _ANY_DATE, wh_changes=[]).track_hours}


def _ever_tracks_hours(db: Session, user: User, wh_changes: List[WorkingHoursChange]) -> bool:
    """Zaehlt die Person an IRGENDEINEM Tag Stunden? Nein → die Konto-Funktionen
    liefern wie vor Teil A ihre Null-Form (kein Startwert aus einem Uebertrag)."""
    return True in _track_hours_values(db, user, wh_changes)


def _tracked_day_predicate(
    db: Session,
    user: User,
    wh_changes: List[WorkingHoursChange],
    values: Optional[set] = None,
):
    """Teil A, Task 8: ``d -> bool`` „zaehlt die Person an ``d`` Stunden?" fuer die
    Konto-Schleifen, mit dem vorhandenen Preload ``wh_changes`` (keine Query je Tag).
    ``values`` = bereits berechnetes :func:`_track_hours_values` (spart die
    zweite Berechnung neben :func:`_ever_tracks_hours`).

    Ist die Person durchgehend im selben Modus, liefert die Funktion eine
    Konstante: der Regelfall bleibt ohne Mehraufwand und bitgleich."""
    if values is None:
        values = _track_hours_values(db, user, wh_changes)
    if values == {True}:
        return lambda d: True
    if values == {False}:
        return lambda d: False
    return lambda d: tracks_hours_on(db, user, d, wh_changes)


def ist_counted_predicate(db: Session, user: User, wh_changes: List[WorkingHoursChange]):
    """F001/F901: ``d -> bool`` „zählt das Ist dieses Tages?" — DIE Regel für
    ``get_range_actual`` und die Tageszeilen (Journal-Saldo, Spalte „Differenz"
    der Datei-Exporte). An Tagen ohne Stundenzählung zählt kein Ist (sonst Saldo
    +Ist gegen Soll 0) — dieselbe Regel wie Konto, Verlauf und Jahressaldo.

    Audit 2026-12 (R1-B3-01/R1-B1-05): das gilt auch für Personen, die NIE
    Stunden zählen. Bis 1.28.2 behielten sie das ungefilterte Ist, in der
    Annahme, die Berichte blendeten die Stundenspalten aus — das taten Admin-
    Dashboard, Journal und Exporte nicht (Saldo Monat +x neben Konto 0)."""
    return _tracked_day_predicate(db, user, wh_changes)


def get_weekly_hours_for_date(
    db: Session,
    user: User,
    target_date: date,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Decimal:
    """
    Get the weekly hours that were valid for a specific date.
    Considers historical working hours changes.

    This is the SINGLE authoritative lookup — other call-sites must NEVER
    read ``user.weekly_hours`` directly (CLAUDE.md rule). Hot-path callers
    that need many lookups per request may pass a pre-loaded ``wh_changes``
    list to avoid one SELECT per day; the change-search is then performed
    in memory with identical semantics.

    Args:
        db: Database session (unused when wh_changes is provided)
        user: User object
        target_date: Date to get hours for
        wh_changes: Optional pre-loaded list of WorkingHoursChange for this
            user. When supplied, no DB query is issued. Must be filtered to
            ``user_id == user.id`` by the caller — this function does not
            re-filter.

    Returns:
        Weekly hours as Decimal

    #431: thin wrapper around ``get_schedule_for_date`` — the resolver above
    is now the single place that reads ``user.weekly_hours`` directly.
    """
    return get_schedule_for_date(db, user, target_date, wh_changes).weekly_hours


def get_blocks_json_for_date(
    db: Session,
    user: User,
    target_date: date,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Optional[list]:
    """Spec 11.1 ``work_blocks_today``: die datumsaufgelösten Blöcke als
    kanonische JSON-Woche (Strings, nie ``time``) oder None."""
    schedule = get_schedule_for_date(db, user, target_date, wh_changes)
    return work_blocks_service.week_blocks_to_json(schedule.blocks, schedule.block_pauses)


def schedule_display_json(schedule: Schedule) -> dict:
    """Gesamtreview 1.20 (Fund 25): die vier Anzeigewerte eines Snapshots als
    JSON (``float`` statt ``Decimal``, Pydantic-Regel) — Feld ``schedule_today``."""
    def _f(value):
        return None if value is None else float(value)

    mon, tue, wed, thu, fri = schedule.day_hours
    return {
        "weekly_hours": float(schedule.weekly_hours),
        "use_daily_schedule": bool(schedule.use_daily_schedule),
        "hours_monday": _f(mon),
        "hours_tuesday": _f(tue),
        "hours_wednesday": _f(wed),
        "hours_thursday": _f(thu),
        "hours_friday": _f(fri),
        "work_days_per_week": int(schedule.work_days_per_week),
        "vacation_days": float(schedule.vacation_days),
        "track_hours": bool(schedule.track_hours),
        "milog_working_time_account": bool(schedule.milog_working_time_account),
        "agreed_monthly_hours": _f(schedule.agreed_monthly_hours),
        "use_fixed_monthly_target": bool(schedule.use_fixed_monthly_target),
        "rotation": rotation_display_json(schedule),
    }


def rotation_display_json(schedule: Schedule, on_date: Optional[date] = None) -> Optional[dict]:
    """#613: der Wechsel eines Snapshots für die Anzeige — alle Zykluswochen
    (Tagesstunden, Blöcke, Wochensumme) und die laufende Woche (``current_week``,
    0-basiert): die Woche von ``on_date`` (z. B. heute für eine Verlaufszeile),
    sonst die des aufgelösten Datums. ``None`` ohne Wechsel."""
    if schedule.rotation is None:
        return None
    rot = schedule.rotation.rotation
    week = (schedule.rotation.week if on_date is None
            else work_blocks_service.rotation_week_index(rot, on_date))
    return {
        "anchor": rot.anchor.isoformat(),
        "current_week": week,
        "weeks": [
            {"hours": [float(h) for h in w.day_hours],
             "blocks": None if w.blocks is None else work_blocks_service.week_blocks_to_json(w.blocks, w.pauses),
             "weekly_hours": float(sum(w.day_hours, Decimal("0")))}
            for w in rot.weeks
        ],
    }


def attach_work_blocks_today(db: Session, users, on_date: date) -> None:
    """Spec 11.1 ``work_blocks_today``: hängt die für ``on_date`` aufgelösten
    Blöcke als transientes Attribut an jede User-Instanz — die Leseschemas
    lesen es per ``from_attributes``. EIN Preload der Verlaufszeilen für alle
    übergebenen Personen (Muster #449/#204).

    Gesamtreview 1.20 (Fund 25): aus DEMSELBEN Snapshot zusätzlich
    ``schedule_today`` (Wochenstunden, Modus, Tageswerte, Arbeitstage). Die
    User-Zeile zieht eine zukunftsdatierte Änderung erst beim nächsten
    Schreibvorgang nach (``_sync_user_to_current_change``, kein Scheduler,
    Spec 9.8) — Liste und Formular widersprachen sonst den Blöcken daneben.

    Locker wie ein Leseschema (E29): strukturell kaputtes JSON (nur per Hand in
    der Datenbank erzeugbar) liefert schon der Resolver als ``None`` (geloggt,
    ``_parsed_blocks``) — Login und Benutzerliste sperrt es nicht."""
    users = [u for u in users if u is not None]
    if not users:
        return
    tenant_ids = sorted({u.tenant_id for u in users if u.tenant_id is not None}, key=str)
    by_user: dict = {}
    for row in db.query(WorkingHoursChange).filter(
        WorkingHoursChange.user_id.in_([u.id for u in users]),
        WorkingHoursChange.tenant_id.in_(tenant_ids),  # F-026
    ).all():
        by_user.setdefault(row.user_id, []).append(row)
    for user in users:
        schedule = get_schedule_for_date(db, user, on_date, by_user.get(user.id, []))
        user.work_blocks_today = work_blocks_service.week_blocks_to_json(
            schedule.blocks, schedule.block_pauses)
        user.schedule_today = schedule_display_json(schedule)


class ScheduleSegment(NamedTuple):
    """#415/#431: ein zusammenhaengender Zeitraum KONSTANTEN Vertragszustands.

    Bis #431 war das ein 3er-Tupel ``(von, bis, wochenstunden)``. Fuer
    Mitarbeitende mit individuellem Tagesplan sagte das nichts Brauchbares:
    ``weekly_hours`` ist dort nur die Summe der fuenf Tageswerte und steuert kein
    einziges Tagessoll — die sechs §16-Flaechen zeigten eine Zahl ohne Bezug zu
    ihren eigenen Soll-Spalten. Und zwei Zeilen mit gleicher Wochensumme, aber
    verschobenem Tagesplan (Mo 8/Di 5/Mi 4 → Mo 4/Di 5/Mi 8) verschmolzen zu
    EINEM Segment: der Bericht behauptete „keine Aenderung", obwohl sich jedes
    Tagessoll verschoben hatte.

    ``day_hours`` ist im gleichmaessigen Modus IMMER ``(None,) * 5``, auch wenn
    die Zeile Reste traegt: ``get_daily_target_for_date`` liest die Tageswerte
    dort gar nicht, und ``update_user`` raeumt sie beim Abschalten des Tagesplans
    nicht ab. Solche inerten Reste duerfen weder eine Pseudo-Aenderung erzeugen
    noch in einem Bericht auftauchen — dieselbe Maskierung wie in
    ``admin_users._comparable_snapshot``.
    """

    start: date
    end: date
    weekly_hours: Decimal
    use_daily_schedule: bool
    day_hours: tuple          # (Mo, Di, Mi, Do, Fr), je Optional[Decimal]
    work_days_per_week: int
    # Spec 15.2: Blöcke und Pausen des Segments (Schedule-Format). Mit
    # Vorgabewert: eine übersehene Konstruktion meint „keine Blöcke" und schreibt
    # den bisherigen Wortlaut byte-identisch. Teil des Snapshot-Vergleichs in
    # ``weekly_hours_segments`` (``[2:]``) — eine reine Blockänderung (auch nur
    # der Pause) ist eine sichtbare Vertragsänderung.
    blocks: Optional[tuple] = None
    block_pauses: Optional[tuple] = None
    # #613: der Wechsel des Segments (``work_blocks_service.Rotation``) oder None.
    # Im Wechsel tragen ``day_hours`` das Mittel und ``blocks`` None — nie die
    # Zykluswoche des Segmentbeginns. Verglichen wird nach Wirkung (``rotation_key``).
    rotation: Optional[work_blocks_service.Rotation] = None


def _segment_key(segment: "ScheduleSegment") -> tuple:
    """Vergleichsform ab Feld 2 — ein Wochenwechsel innerhalb des Zyklus ist
    keine Vertragsänderung, ein um ganze Zyklen verschobener Stichtag auch nicht."""
    return tuple(segment[2:-1]) + (work_blocks_service.rotation_key(segment.rotation),)


def weekly_hours_segments(
    db: Session,
    user: User,
    start: date,
    end: date,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> List[ScheduleSegment]:
    """#415: die Vertragshistorie eines Zeitraums als zusammenhaengende
    :class:`ScheduleSegment`, lueckenlos ueber ``[start, end]``.

    DIE eine Quelle fuer die Darstellung von Stundenaenderungen in Berichten und
    Exporten. Vorher zeigten die Kopfzeilen/Spalten „Wochenstunden" den
    AKTUELLEN Vertragswert (``user.weekly_hours``), waehrend die Tageszeilen
    darunter historisch korrekt ueber ``get_weekly_hours_for_date`` rechneten —
    ein in sich widerspruechlicher §16-Beleg.

    Semantik:

    * Aenderungen VOR ``start`` gelten fuer den gesamten Zeitraum (ein Segment).
    * Aenderungen NACH ``end`` sind unsichtbar.
    * Eine Aenderung, die am Vertragszustand nichts aendert, erzeugt KEIN neues
      Segment — sie ist im Bericht keine sichtbare Aenderung.
    * ``start > end`` → ``[]``.

    Verglichen wird der VOLLSTAENDIGE Snapshot (Wochenstunden, Modus, Tageswerte,
    Arbeitstage), nicht mehr nur ``weekly_hours``: sonst bliebe genau der
    Tagesplan-Fall unsichtbar, fuer den #431 die Historie ueberhaupt erweitert
    hat (gleiche Wochensumme, anderes Tagessoll).

    Die Werte kommen ausschliesslich aus ``get_schedule_for_date``, damit
    Darstellung und Berechnung nie auseinanderlaufen koennen. ``wh_changes`` ist
    der Preload fuer Hot-Loops (identische Semantik, keine Query) und muss — wie
    dort — bereits auf diesen User gefiltert sein.
    """
    if start > end:
        return []

    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)  # F-026

    boundaries = [start]
    for change in sorted(wh_changes, key=lambda c: c.effective_from):
        if start < change.effective_from <= end and change.effective_from not in boundaries:
            boundaries.append(change.effective_from)

    segments: List[ScheduleSegment] = []
    for i, boundary in enumerate(boundaries):
        seg_end = boundaries[i + 1] - timedelta(days=1) if i + 1 < len(boundaries) else end
        schedule = get_schedule_for_date(db, user, boundary, wh_changes=wh_changes)
        if schedule.rotation is not None:
            segment = ScheduleSegment(
                start=boundary, end=seg_end, weekly_hours=schedule.weekly_hours,
                use_daily_schedule=True, day_hours=schedule.rotation.mean_day_hours,
                work_days_per_week=schedule.work_days_per_week, blocks=None, block_pauses=None,
                rotation=schedule.rotation.rotation,
            )
        else:
            segment = ScheduleSegment(
                start=boundary,
                end=seg_end,
                weekly_hours=schedule.weekly_hours,
                use_daily_schedule=schedule.use_daily_schedule,
                day_hours=schedule.day_hours if schedule.use_daily_schedule else (None,) * 5,
                work_days_per_week=schedule.work_days_per_week,
                blocks=schedule.blocks,
                block_pauses=schedule.block_pauses if schedule.blocks is not None else None,
            )
        # Ab Feld 2 stehen genau die Snapshot-Werte — der Vergleich deckt damit
        # automatisch jedes kuenftige Feld mit ab.
        if segments and _segment_key(segments[-1]) == _segment_key(segment):
            segments[-1] = segments[-1]._replace(end=seg_end)
        else:
            segments.append(segment)
    return segments


def work_days_changed(previous, segment) -> bool:
    """#431: Aendert dieses Segment die ARBEITSTAGE gegenueber dem
    vorhergehenden?

    DIE eine Definition dieser Frage — genutzt vom Datei-Export
    (``export_service._format_segment_change``) und vom API-Schema
    (``schemas.reports.WeeklyHoursChangeInPeriod.from_segment``, das den Befund
    als ``work_days_changed`` an den Frontend-Zwilling weiterreicht). Der
    Bildschirm sieht nur die Aenderungen (``segments[1:]``), nicht das
    Basissegment davor — ohne diesen mitgelieferten Befund koennte er die Frage
    fuer die ERSTE Aenderung eines Zeitraums gar nicht beantworten und muesste
    einen anderen Satz schreiben als die Datei.

    Hintergrund: ``weekly_hours_segments`` splittet auf dem VOLLSTAENDIGEN
    Snapshot, die #415-Formulierung des gleichmaessigen Modus nennt aber nur die
    Wochenstunden. Ein Wechsel „40 h auf 5 Tage" → „40 h auf 4 Tage" erzeugte so
    eine Aenderungszeile, die zeichengleich zur Kopfzeile war — waehrend das
    Tagessoll derselben Tageszeilen von 8,00 h auf 10,00 h sprang.

    ``previous is None`` (das erste Segment, oder eine Altantwort ohne Vorgaenger)
    → ``False``: ohne Vergleichspunkt wird nichts behauptet.
    """
    if previous is None:
        return False
    before = getattr(previous, "work_days_per_week", None)
    after = getattr(segment, "work_days_per_week", None)
    if before is None or after is None:
        return False
    return int(before) != int(after)


def blocks_changed(previous, segment) -> bool:
    """Spec 15.2: Ändert dieses Segment die Arbeitszeit-Blöcke (inkl. Pausen)
    gegenüber dem vorhergehenden? DIE eine Quelle für Datei-Export
    (``export_service._format_segment_change``) und API-Feld
    (``WeeklyHoursChangeInPeriod.blocks_changed``) — Zwilling von
    :func:`work_days_changed`. ``previous is None`` → False.

    Nach Migration 073 trägt jede Verlaufszeile einer Person dasselbe
    Altfenster (E20) — dort ist die Antwort immer ``False`` und der
    eingefrorene #415/#431-Wortlaut bleibt byte-identisch."""
    if previous is None:
        return False

    def key(seg):
        blocks = getattr(seg, "blocks", None)
        return blocks, (getattr(seg, "block_pauses", None) if blocks is not None else None)

    return key(previous) != key(segment)


class RetargetWindow(NamedTuple):
    """Der WIRKUNGSBEREICH einer ``WorkingHoursChange`` — siehe
    ``retarget_window``."""

    start: date
    """``effective_from`` der betrachteten Aenderung."""

    end: date
    """Letzter Tag des Wirkungsbereichs (immer konkret, nie offen)."""

    last_absence: Optional[date]
    """Spaetestes Abwesenheitsdatum im Bereich; ``None`` = keine vorhanden."""

    last_time_entry: Optional[date]
    """Spec 9.1: spätestes Zeiteintragsdatum im Bereich; ``None`` = keiner."""

    @property
    def has_time_entries(self) -> bool:
        return self.last_time_entry is not None

    @property
    def has_absences(self) -> bool:
        """Der AUSLOESER fuer das Nachziehen: gibt es ueberhaupt eine bereits
        gebuchte Abwesenheit im Wirkungsbereich? (NICHT „liegt das Datum in der
        Vergangenheit" — siehe ``retarget_window``.)"""
        return self.last_absence is not None


def retarget_window(db: Session, user: User, effective_from: date) -> RetargetWindow:
    """Bestimmt den Wirkungsbereich einer ``WorkingHoursChange`` zum
    ``effective_from``: ab diesem Tag bis zum Tag VOR der naechsten Aenderung
    mit groesserem ``effective_from`` — gibt es keine, ist der Bereich offen und
    wird praktisch auf die spaeteste bereits gebuchte Abwesenheit bzw. den
    spaetesten Zeiteintrag (Spec 9.1: die Neukappung muss jeden erfassten
    Eintrag erreichen) begrenzt, mindestens aber bis heute bzw. zum
    Wirkungsdatum selbst.

    DIE eine Stelle, die dieses Fenster kennt — Anlegen, Loeschen und Vorschau
    fragen alle hier (Release-Review 1.17.0; vorher klemmte jeder Aufrufer das
    Fenster selbst auf ``[effective_from, heute]``).

    Warum NICHT „bis heute": ``create_absence`` hat keinerlei Zukunftssperre.
    Genehmigte Urlaubsantraege, Betriebsferien und geplante Fortbildungen werden
    routinemaessig im Voraus gebucht — mit ``hours`` = Tagessoll ZUM
    Buchungszeitpunkt. Das Soll dieser Tage folgt einer spaeteren
    Wochenstunden-Aenderung datumsbasiert automatisch, die gespeicherten Stunden
    nicht. Bei ``SICK``/``TRAINING`` ist das ein direkter Saldo-Fehler (die
    ``hours`` sind dort die Ist-Gutschrift), bei ``VACATION``/``PAID_LEAVE``/
    ``OTHER`` ein in sich widerspruechlicher §16-Beleg. Und der REGELFALL des
    Dialogs ist ein Wirkungsdatum in der ZUKUNFT („ab dem 1.9. arbeitet sie 20
    Stunden") — dort griffe ein „nur rueckwirkend"-Trigger nie.

    Warum die Obergrenze an der naechsten Aenderung: was danach liegt, gehoert
    bereits einem anderen Vertragswert. Diese Zeile darf es nicht mit
    umschreiben.

    ``OVERTIME`` bleibt bei der Abwesenheits-Suche aussen vor — genau wie in
    ``retarget_absence_hours``, damit der Ausloeser nicht fuer Zeilen feuert,
    die ohnehin nie angefasst wuerden (ausser Schließtag-Zeilen, R-RF-03).
    """
    next_change = db.query(WorkingHoursChange).filter(
        WorkingHoursChange.user_id == user.id,
        WorkingHoursChange.tenant_id == user.tenant_id,  # F-026
        WorkingHoursChange.effective_from > effective_from,
    ).order_by(WorkingHoursChange.effective_from.asc()).first()
    hard_end = (next_change.effective_from - timedelta(days=1)) if next_change else None

    absence_q = db.query(func.max(Absence.date)).filter(
        Absence.user_id == user.id,
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.date >= effective_from,
        # R-RF-03: Schließtag-Zeilen als OVERTIME zieht die Rückrechnung mit.
        or_(Absence.type != AbsenceType.OVERTIME, Absence.closure_id.isnot(None)),
    )
    if hard_end is not None:
        absence_q = absence_q.filter(Absence.date <= hard_end)
    last_absence = absence_q.scalar()

    # Spec 9.1: auch Zeiteinträge bestimmen das offene Ende — die Neukappung
    # muss jeden bereits erfassten Eintrag im Wirkungsbereich erreichen.
    entry_q = db.query(func.max(TimeEntry.date)).filter(
        TimeEntry.user_id == user.id,
        TimeEntry.tenant_id == user.tenant_id,  # F-026
        TimeEntry.date >= effective_from,
    )
    if hard_end is not None:
        entry_q = entry_q.filter(TimeEntry.date <= hard_end)
    last_time_entry = entry_q.scalar()

    if hard_end is not None:
        end = hard_end
    else:
        # Offener Bereich: praktisch bis zur spaetesten gebuchten Abwesenheit
        # bzw. zum spaetesten Zeiteintrag (Spec 9.1: die Neukappung muss jeden
        # erfassten Eintrag erreichen) — weiter zu laufen brauechte niemand.
        # Mindestens bis heute (bzw. bis zum Wirkungsdatum, wenn das in der
        # Zukunft liegt), damit das Fenster auch ohne Abwesenheiten und
        # Zeiteintraege einen sinnvollen Anzeigewert hat.
        end = max(d for d in (effective_from, today_local(), last_absence, last_time_entry)
                  if d is not None)

    return RetargetWindow(start=effective_from, end=end, last_absence=last_absence,
                          last_time_entry=last_time_entry)


# Die Abwesenheitstypen, deren ``hours`` dem IST gutgeschrieben werden (§ 3
# EntgFG / Fortbildung außer Haus) — dieselbe Menge wie die ``credited_absences``
# in ``get_range_actual``/``get_overtime_account``/``get_ytd_summary`` und
# :func:`credited_absence_hours`. Bei VACATION/PAID_LEAVE/OTHER hängt nichts
# Saldo-wirksames an ``hours``: das Soll rechnet :func:`_day_soll_contribution`
# aus Tagessoll, ``half_day`` und gearbeiteter Zeit (ganztägig
# ``min(Tagessoll, gearbeitet)``), der #377-Fix-Modus mit den geplanten Stunden.
_IST_CREDITED_ABSENCE_TYPES = frozenset({AbsenceType.SICK, AbsenceType.TRAINING})


class AbsenceRetarget(NamedTuple):
    """Task 15: EINE tatsaechlich nachgezogene Abwesenheit.

    ``retarget_absence_hours`` gab frueher nur die ANZAHL zurueck — welche Zeile
    von welchem Wert auf welchen ging, wusste danach niemand mehr, obwohl genau
    das der Weg zurueck ist, wenn sich eine Berechnung als falsch herausstellt.
    Der Aufrufer schreibt daraus das Einzelprotokoll (die Audit-Zeilen gehoeren
    in den Router, nicht hierher: die Vorschau ruft dieselbe Funktion und rollt
    danach zurueck — sie darf nichts protokollieren).

    ``absence_type`` ist mit dabei, damit der Router das deutsche Klartext-Label
    bilden kann, ohne die eben gelesenen Zeilen ein zweites Mal zu holen.
    """

    absence_id: Any           # UUID (auf SQLite ggf. str — nie selbst parsen)
    date: date
    old_hours: Decimal
    new_hours: Decimal
    absence_type: AbsenceType
    # Spec 9.6 (P6: ohne Vorgabewert): hat die F1-Klemmung gegriffen, und senkt
    # sie die Gutschrift STÄRKER als das Tagessoll des Tages (9.5 (c))?
    # ``credit_reduction`` nur für Ist-gutgeschriebene Typen (SICK/TRAINING) —
    # siehe ``_IST_CREDITED_ABSENCE_TYPES``.
    f1_clamped: bool
    credit_reduction: bool


def f1_clamp_hours(hours: float, full_target: float, kept_net: float, w: float) -> float:
    """Spec 9.6 / F1 (1.18.0): DIE eine Klemmregel für Abwesenheits-``hours`` an
    einem Tag, an dem GESCHLOSSENE Zeiteinträge stehen bleiben (Misch-Tag) —
    ``absences.create_absence`` (Direktbuchung mit ``keep_time_entries``) und
    :func:`retarget_absence_hours` rufen beide hier hinein, ebenso
    :func:`f1_clamp_for_day` (Abwesenheits-Antrag UPDATE) und über die
    Rückrechnung :func:`reapply_f1_for_day` (Anerkennen). Nicht nachbauen.

    Gerechnet wird in GUTSCHRIFTS-Einheiten: die Gutschrift ist ``hours × w``
    (:func:`credit_day_weight` — Halbtags-Sondertag 0,5, frei/Feiertag 0, sonst
    1,0), das wirksame Tagessoll trägt denselben Faktor. Übrig bleibt der nicht
    gearbeitete Rest ``max(0, full_target × w − kept_net)``, zurückgerechnet in
    Stunden (÷ w). ``full_target`` ist das UNGEWICHTETE Tagessoll (Fund A: der
    Faktor gehört nicht in den gespeicherten Wert).

    Review Task 6: die Direktbuchung klemmte bis dahin OHNE Gewicht
    (``full_target − kept_net``) — am halben 24.12. buchte sie bei 3 h Arbeit
    5 h statt 2 h (Ist 3 + 5 × 0,5 gegen Soll 4 ⇒ +1,5 h Phantom-Saldo), und die
    Rückrechnung meldete danach bei UNVERÄNDERTEM Vertrag eine Senkung (9.5 (c)).

    Für ``w = 1`` gleich der Regel ``round(max(0, min(hours,
    full_target − kept_net)), 6)`` (#592: 6 statt 2 Stellen). Ohne Gewicht (``w <= 0``) gibt es keine
    Gutschrift, die die Arbeit verdrängen könnte — ``hours`` bleibt unverändert.
    """
    if w <= 0:
        return hours
    cap_credit = max(0.0, full_target * w - kept_net)
    # #592: auf 6 Stellen (Skala von Soll und ``net_hours``), vorher 0,01 h.
    return round(max(0.0, min(hours, cap_credit / w)), 6)


def retarget_absence_hours(
    db: Session,
    user: User,
    start: date,
    end: date,
    *,
    old_full_target_by_date: Dict[date, Decimal],
    old_tracked_by_date: Optional[Dict[date, bool]] = None,
    old_kept_net_by_date: Optional[Dict[date, float]] = None,
    dry_run: bool = False,
) -> List[AbsenceRetarget]:
    """Setzt ``Absence.hours`` im Fenster ``[start, end]`` auf das Tagessoll des
    jeweiligen Tages. Gibt die tatsaechlich abweichenden Zeilen zurueck (die
    frueher zurueckgegebene Anzahl ist ``len(...)``).
    Das Fenster liefert ``retarget_window`` (DIE eine Stelle dafuer).

    Warum es das braucht: das SOLL rechnet datumsbasiert automatisch neu
    (``get_weekly_hours_for_date``), die beim Buchen festgeschriebenen ``hours``
    einer Abwesenheit tun das NICHT. Nach einer Wochenstunden-Aenderung von 40
    auf 20 h/Woche schriebe ein Krankentag weiterhin 8 h dem Ist gut, waehrend
    das Soll desselben Tages nur noch 4 h betraegt — Soll und Ist widersprechen
    sich dann im selben Monat und im selben §16-Beleg.

    Das gilt fuer rueckwirkende UND fuer zukunftsdatierte Aenderungen: bereits
    gebuchte kuenftige Abwesenheiten (genehmigter Urlaub, Betriebsferien,
    geplante Fortbildung) tragen die Stunden des alten Vertrags. Der Auf- und
    Abbau des Fensters gehoert deshalb ausschliesslich ``retarget_window``.

    Bewusst ausgenommen:

    * ``OVERTIME`` — Freizeitausgleich traegt explizit beantragte Stunden, kein
      abgeleitetes Tagessoll (CLAUDE.md: Soll bleibt, Ist = 0). Ausnahme
      (R-RF-03): Schließtag-Zeilen (``closure_id``) als OVERTIME tragen das
      Tagessoll wie beim Anlegen der Schließung und werden mitgezogen.
    * Teil A (Task 10, Variante A): ``track_hours`` gilt je TAG laut Snapshot,
      nicht nach der User-Zeile. Ein Tag, der VORHER Stunden zaehlte
      (``old_tracked_by_date``, :func:`track_hours_by_date`) und nachher nicht,
      bekommt fuer JEDEN Typ (ausser OVERTIME) das Ziel 0; ein Tag, der vorher
      und nachher ohne Stundenzaehlung ist, bleibt unberuehrt (dort zaehlt allein
      die Tageszaehlung, Stunden zu bewegen waere nur Rauschen). Ohne
      ``old_tracked_by_date`` gilt der Tag als unveraendert.
    * Wochenenden und Feiertage — sie werden uebersprungen, NICHT auf 0 gesetzt
      (die Leseseite wertet sie ohnehin mit 0, :func:`credit_day_weight`).
    * Tage ohne Soll (freier Wochentag im Tagesplan bzw. ohne Bloecke) fuer
      alle Typen AUSSER der Ist-Gutschrift: SICK/TRAINING werden dort auf 0
      gesetzt (Gesamtreview 1.20, Fund 4 — kein Soll, keine Gutschrift; die
      Leseseite wertet einen Wochentag mit 1,0 und verlaesst sich darauf).
    * Tage ausserhalb des Beschaeftigungsfensters (#193).
    * ``half_day IS NULL`` (Legacy-Zeilen von vor #205) — siehe Begruendung in
      der Schleife.
    * #431: Tagesplan-Mitarbeitende sind NICHT mehr ausgenommen. Ihr Tagessoll
      kommt jetzt ebenfalls aus der Historien-Zeile; aendert eine Aenderung nur
      einen Wochentag, ueberspringt die Gleichheitspruefung die uebrigen Tage
      von selbst — es braucht keinen Wochentagsfilter.

    ``half_day`` halbiert, der #146/#394-Sondertagsfaktor (24./31.12.) wird
    angewandt. Die Abwesenheits-TAGE aendern sich dadurch nie — die sind
    tagebasiert (§3 BUrlG) und haengen nicht an ``hours``.

    ``Absence.raw_hours`` bleibt BEWUSST unberuehrt (Task 15): das ist der beim
    Buchen festgeschriebene Wert und damit die einzige Rueckversicherung, falls
    sich diese Rechnung als falsch herausstellt. Diese Funktion ist der einzige
    ``hours``-Schreiber, der ihn nicht mitzieht — jeder menschliche Schreiber
    setzt beide. Siehe den Kommentar an ``Absence.raw_hours``.

    Spec 9.6 (E51): F1-Klemmung — bleiben am Tag GESCHLOSSENE Zeiteinträge
    stehen, wird ``hours`` auf den nicht gearbeiteten Rest geklemmt — über
    :func:`f1_clamp_hours`, dieselbe Regel wie ``absences.create_absence``, in
    Gutschrifts-Einheiten über :func:`credit_day_weight`. ``kept_net_by_date``
    wird hier geladen — nach dem flush der Neukappung, also mit den neuen
    Netto-Werten. ``credit_reduction``
    markiert eine Senkung STÄRKER als das Tagessoll (9.5 (c)); dafür braucht es
    das volle Tagessoll VOR der Änderung (``old_full_target_by_date``, Pflicht,
    :func:`absence_full_targets`). Gesetzt wird es nur für SICK/TRAINING — nur
    dort ist ``hours`` eine Ist-Gutschrift (P27: „nehmen gutgeschriebene Zeit
    zurück"); geklemmt (``f1_clamped``) wird wie in ``create_absence`` jeder Typ.

    ``old_kept_net_by_date`` (Branch-Review Plan 2026-11-21): für die hier
    genannten Tage zählt (c) die GESAMTE Tagesgutschrift — Arbeit plus
    Abwesenheit. Der Aufrufer nennt nur Tage mit einem im selben Lauf
    anerkannten Eintrag (``wh_change_service.run_change``): dort hebt das
    Anerkennen die Arbeit, die F1-Klemmung senkt die Gutschrift um höchstens
    denselben Betrag — der Tag gewinnt, eine Verkürzung ist das nicht (Spec
    6.1/6.2). Für alle übrigen Tage bleibt (c) beim Vergleich der Gutschrift
    allein (Bestand, ``test_entry_gaining_on_a_mixed_day``).

    ``dry_run=True`` ermittelt nur (fuer die Vorschau vor dem Speichern).

    DIE eine Stelle, die Abwesenheits-Stunden nachzieht — Anlegen, Loeschen und
    Vorschau rufen alle hier hinein.
    """
    if start > end:
        return []

    holidays = {
        h.date for h in db.query(PublicHoliday).filter(
            PublicHoliday.tenant_id == user.tenant_id,  # F-026
            PublicHoliday.date >= start,
            PublicHoliday.date <= end,
        ).all()
    }
    # Die Sondertags-Konfiguration fliesst NICHT ins Tagessoll — siehe die
    # Begruendung an ``target`` in der Schleife (Fund A): der Faktor gehoert auf
    # die Leseseite, nicht in den gespeicherten Wert. Geladen wird sie unten nur
    # fuer das Gewicht der F1-Klemmung (Spec 9.6, Gutschrifts-Einheiten).
    wh_changes = user_wh_changes(db, user)  # F-026

    absences = db.query(Absence).filter(
        Absence.user_id == user.id,
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.date >= start,
        Absence.date <= end,
        # R-RF-03: Schließtag-Zeilen auch als OVERTIME — ihre Stunden sind das
        # Tagessoll des Tages (wie beim Anlegen der Schließung), keine
        # beantragten Stunden; sonst hinge die Zeile von der Reihenfolge ab
        # (der #314-Re-Split flippt nur den Typ).
        or_(Absence.type != AbsenceType.OVERTIME, Absence.closure_id.isnot(None)),
    ).all()

    # Spec 9.6: Σ Netto der GESCHLOSSENEN Einträge je Tag (ein offener Eintrag
    # hat noch keine Arbeitszeit, die die Gutschrift verdrängen könnte).
    kept_net_by_date: Dict[date, float] = {}
    for kept in db.query(TimeEntry).filter(
        TimeEntry.user_id == user.id,
        TimeEntry.tenant_id == user.tenant_id,  # F-026
        TimeEntry.date >= start,
        TimeEntry.date <= end,
        TimeEntry.end_time.isnot(None),
    ).all():
        kept_net_by_date[kept.date] = kept_net_by_date.get(kept.date, 0.0) + float(kept.net_hours)
    # Teil B: kein 24./31.12.-Vorfilter mehr — eigene verkürzte Tage (z. B.
    # Rosenmontag) stehen in derselben Jahres-Config.
    special_cfgs = special_days_service.configs_for_years(
        db, user.tenant_id, {a.date.year for a in absences})

    changed: List[AbsenceRetarget] = []
    for a in absences:
        d = a.date
        if d.weekday() >= 5 or d in holidays:
            continue
        if not _within_employment_window(user, d):
            continue
        # C1 (Abschluss-Review): Legacy-Zeilen ohne Halbtags-Information
        # (``half_day IS NULL``, gebucht vor #205) NIE anfassen. Genau fuer
        # diese Zeilen zaehlen ``get_vacation_account`` und ``absence_days``
        # die TAGE stundenbasiert (``hours / Tagessoll``) — ein Retarget auf
        # das volle Tagessoll wuerde also den Urlaubs-TAGE-Verbrauch
        # verschieben (ein Legacy-Halbtag: 0,5 -> 1,0) und dabei die einzige
        # verbliebene Spur davon, dass es ein halber Tag war (die ``hours``
        # selbst), unwiederbringlich ueberschreiben — auch das Loeschen der
        # Aenderung stellt sie nicht wieder her. Die tagebasierte Invariante
        # (§3 BUrlG) ist unantastbar; dieselbe Begruendung wie das bewusste
        # "kein unzuverlaessiges Raten" in ``get_vacation_account``.
        # Alle vier heutigen Buchungspfade setzen ``half_day`` explizit — es
        # entstehen keine neuen NULL-Zeilen, der Ausschluss laeuft aus.
        if a.half_day is None:
            continue

        schedule = get_schedule_for_date(db, user, d, wh_changes=wh_changes)
        if not schedule.track_hours and not tracked_before(old_tracked_by_date, d, False):
            continue  # vorher und nachher ohne Stundenzaehlung: unberuehrt
        # Audit 2026-07-31 (Fund A): BEWUSST das UNGEWICHTETE Tagessoll — der
        # #146/#394-Sondertagsfaktor (24./31.12.) gehoert NICHT in den
        # gespeicherten Wert. ``Absence.hours`` traegt in dieser Anwendung das
        # volle Tagessoll des Tages; der Faktor lebt auf der LESESEITE
        # (``_day_soll_contribution`` fuers Soll, :func:`credit_day_weight` fuers
        # Ist, :func:`half_special_day_weight` fuer die Urlaubstage) — genau so
        # buchen auch die beiden menschlichen Schreiber
        # (``absences.create_absence``, ``admin_change_requests``).
        #
        # Solange die Leseseite den Faktor nicht anwandte, war das Hineinrechnen
        # hier zufaellig richtig. Seit ``credit_day_weight`` (Fund K) ist es
        # doppelt: ein halber 24.12. mit Krankmeldung stand danach mit 2,00 Soll
        # gegen 1,00 Ist — ein stilles Defizit an einem Tag, der nach § 3 EntgFG
        # saldo-neutral sein MUSS. Verschaerfend wich der gespeicherte Wert am
        # Sondertag dadurch IMMER vom neu berechneten ab, sodass die
        # Gleichheitspruefung unten bei JEDEM Lauf ansprang (nicht idempotent).
        target = get_daily_target_for_date(user, d, schedule)
        # Teil A (Task 10): Stundenzaehlung eben abgeschaltet → Ziel fuer jeden
        # Typ 0 (``get_daily_target_for_date`` liefert dort 0) — nicht nur fuer
        # SICK/TRAINING. Mit Stundenzaehlung gelten die Regeln darunter
        # unveraendert.
        # R-RF-03: Schließtag-Zeilen an einem Tag ohne Soll entfernt
        # ``closure_split_service.remove_closure_days_without_target`` (wie B5).
        if target <= 0 and schedule.track_hours and a.closure_id is not None:
            continue

        # Gesamtreview 1.20 (Fund 4): an einem Tag OHNE Soll (Wochentag ohne
        # Blöcke bzw. 0 h im Tagesplan, Wochenstunden 0) fällt die Ist-Gutschrift
        # von SICK/TRAINING auf 0 — kein Soll, keine Gutschrift (Fund K). Bis
        # dahin übersprang die Rückrechnung den Tag auch für diese Typen; die
        # Gutschrift blieb auf dem alten Tagessoll stehen, und weil
        # :func:`credit_day_weight` einen Wochentag mit 1,0 wertet (seine
        # Annahme: dort ist ``hours`` 0), stand Soll 0 gegen eine volle
        # Gutschrift — Phantom-Überstunden, ohne Zeile in der Vorschau, ohne
        # Protokoll. R-RF-03 (2026-12-26): dasselbe für die übrigen Typen
        # (Urlaub, bezahlt/unbezahlt frei) — die Zeile bleibt als Beleg stehen,
        # ihre ``hours`` gehen auf 0 (``raw_hours`` behält den Buchungswert).
        # Vorher behielt sie die Stunden des letzten Vertrags mit Soll, und der
        # Wert hing von der Reihenfolge der Änderungen ab. Saldo und
        # Urlaubsverbrauch ändert das nicht (Tag ohne Soll kostet 0). Das Löschen
        # der Änderung zieht die Zeile über denselben Weg wieder auf das
        # Tagessoll hoch. Die F1-Klemmung unten ändert daran
        # nichts (``f1_clamp_hours`` mit Tagessoll 0 ergibt 0, keine Klemmung).
        if target <= 0:
            target = Decimal('0')

        # Auf SOLL_SCALE (#592; bis 1.26 0,01 h) quantisiert VOR der F1-Klemmung (Spec 9.6: „nach der
        # Berechnung von new_hours" — im Bestand war das an dieser Stelle schon
        # quantisiert). Sonst meldete ein Halbtag bei ungeradem Cent-Tagessoll
        # (7,25 h → 3,625) eine Schein-Klemmung, weil round(…, 2) = 3,62 < 3,625.
        # Ohne Klemmung byte-gleich zum Bestand (quantize, ROUND_HALF_EVEN).
        #
        # Ausnahme Betriebsferien (Smoke-Fund 1.22.0): Zeilen mit ``closure_id``
        # bucht ``company_closures._create_closure_absences`` an einem
        # verkürzten Tag bzw. ``half_day``-Sondertag mit
        # ``special_day_target(...)`` (``half_day=False``). Die Rückrechnung
        # folgt für diese Zeilen derselben Regel — sonst zog sie den 24.12.
        # einer Schließung von 4 h auf das volle Tagessoll, und Rückrechnung und
        # Neuspeichern der Schließung widersprachen sich. Ein inzwischen
        # ``free`` gewordener Tag ergibt 0 (die Schließung bucht dort nichts).
        # ``target`` selbst bleibt ungewichtet (9.5 (c)); die F1-Klemmung
        # rechnet für diese Zeilen mit dem gewichteten Wert, siehe unten.
        closure_weighted = a.closure_id is not None and target > 0
        stored_target = target
        if closure_weighted:
            stored_target = special_days_service.special_day_target(
                d, target, special_cfgs.get(d.year) or {})
        new_hours_f = float(Decimal(str((stored_target / 2) if a.half_day else stored_target)).quantize(SOLL_SCALE))
        old_hours_f = float(a.hours)
        f1_clamped = False
        credit_reduction = False
        kept_net = kept_net_by_date.get(d, 0.0)
        if kept_net > 0:
            # Spec 9.6: Vergleich in GUTSCHRIFTS-Einheiten — die Gutschrift ist
            # new_hours × w (Halbtags-Sondertag 0,5, frei 0, sonst 1,0); das
            # wirksame Tagessoll trägt denselben Faktor. Die Klemmregel selbst
            # teilt sich dieser Pfad mit ``absences.create_absence``
            # (:func:`f1_clamp_hours`).
            w = float(credit_day_weight(d, holidays, special_cfgs.get(d.year), daily_target=target))
            full_target = float(target)
            if closure_weighted:
                # Betriebsferien-Zeile: ``new_hours_f`` trägt den Faktor schon
                # (``special_day_target``) — dieselbe Regel in Gutschrifts-
                # Einheiten heißt hier Gewicht 1 gegen das gewichtete Tagessoll.
                # Sonst ergäbe min(t·w, (t·w − kept)/w) am halben 24.12. bei 1 h
                # Arbeit 4 statt 3 h.
                w, full_target = 1.0, float(stored_target)
            if w > 0:
                clamped = f1_clamp_hours(new_hours_f, full_target, kept_net, w)
                f1_clamped = clamped < new_hours_f
                new_hours_f = clamped
                if (f1_clamped and new_hours_f < old_hours_f
                        and a.type in _IST_CREDITED_ABSENCE_TYPES):
                    # 9.5 (c) nur, wenn die Gutschrift STÄRKER sinkt als das
                    # Tagessoll des Tages; sinkt sie nur mit dem Soll (regulär
                    # geklemmter Misch-Tag bei einer Soll-Senkung), bleibt der
                    # Tag saldo-neutral. Und nur für die Typen, deren ``hours``
                    # überhaupt Ist-Gutschrift SIND (SICK/TRAINING): bei
                    # VACATION/PAID_LEAVE/OTHER hängt das Soll nicht an ``hours``
                    # (``_IST_CREDITED_ABSENCE_TYPES``) — ihre Angleichung an den
                    # nicht gearbeiteten Rest kostet kein Saldo.
                    old_full = float(old_full_target_by_date[d])
                    credit_delta = (new_hours_f - old_hours_f) * w
                    old_kept = (old_kept_net_by_date or {}).get(d)
                    if old_kept is not None:
                        # Tag mit anerkanntem Eintrag: Arbeit + Gutschrift
                        # zusammen (Gutschrifts-Einheiten; Arbeit trägt kein Gewicht).
                        credit_delta += kept_net - old_kept
                    credit_reduction = (round(credit_delta, 2)
                                        < round((full_target - old_full) * w, 2))
        # #592: geschrieben wird der minutengenaue Wert, protokolliert auf
        # 0,01 h. Unverändert ist eine Zeile, wenn sie dem neuen Wert entspricht:
        # minutengenau gebuchte Zeilen exakt (Toleranz 2·10⁻⁶ für die
        # Float-Rundung der Buchungspfade), Bestand mit höchstens 2 Stellen
        # (gebucht vor Migration 078, Krank 4,08 gegen 4,083333) auf 0,01 h
        # gerundet wie bis 1.26 — so zieht ein unveränderter Vertrag keine
        # Zeile nach, eine echte Änderung um eine Minute aber schon.
        new_exact = Decimal(str(new_hours_f)).quantize(SOLL_SCALE)
        new_hours = new_exact.quantize(Decimal('0.01'))
        stored = Decimal(str(a.hours))
        old_hours = stored.quantize(Decimal('0.01'))
        if stored == old_hours:
            unchanged = old_hours == new_hours
        else:
            unchanged = abs(stored - new_exact) <= Decimal('0.000002')
        if unchanged:
            continue

        # KEINE stille Obergrenze (CLAUDE.md „no silent caps"): beruehrt ein
        # Vorgang viele Zeilen, stehen sie alle in der Liste — und damit alle im
        # Protokoll.
        changed.append(AbsenceRetarget(
            absence_id=a.id, date=d, old_hours=old_hours,
            new_hours=new_hours, absence_type=a.type,
            f1_clamped=f1_clamped, credit_reduction=credit_reduction,
        ))
        if not dry_run:
            # NUR ``hours``. ``raw_hours`` bleibt stehen — siehe Docstring.
            a.hours = float(new_exact)

    if changed and not dry_run:
        db.flush()
    return changed


def absence_full_targets(db: Session, user: User, start: date, end: date) -> Dict[date, Decimal]:
    """Spec 9.3 Schritt 3: das VOLLE Tagessoll je Abwesenheitsdatum (ohne
    OVERTIME) im Fenster, mit dem zum Aufrufzeitpunkt gültigen Snapshot. Der
    Aufrufer ruft das VOR dem Anwenden der Änderung — es ist das „vorher" für
    das Kriterium 9.5 (c)."""
    if start > end:
        return {}
    wh_changes = user_wh_changes(db, user)  # F-026
    dates = {
        row[0] for row in db.query(Absence.date).filter(
            Absence.user_id == user.id,
            Absence.tenant_id == user.tenant_id,  # F-026
            Absence.date >= start,
            Absence.date <= end,
            Absence.type != AbsenceType.OVERTIME,
        ).all()
    }
    return {
        d: get_daily_target_for_date(user, d, get_schedule_for_date(db, user, d, wh_changes))
        for d in dates
    }


def track_hours_by_date(db: Session, user: User, start: date, end: date) -> Dict[date, bool]:
    """Teil A (Task 10, Fix-Runde 1): die Stundenzählung VOR der Änderung je
    Datum, an dem im Fenster eine Abwesenheit (ohne OVERTIME) oder ein
    Zeiteintrag steht. Der Aufrufer ruft das wie :func:`absence_full_targets`
    VOR dem Anwenden der Änderung (``apply`` kann die früheste Zeile an Ort und
    Stelle ersetzen — deshalb Werte, keine Zeilen).

    Rückrechnung und Neukappung handeln an einem Tag ohne Stundenzählung nur,
    wenn dieser Tag VORHER Stunden zählte (Wechsel des Kennzeichens). Ein Tag,
    der vorher und nachher ohne Stundenzählung ist, bleibt unberührt — sonst
    zöge jede gewöhnliche Stundenänderung einer Person, die schon immer ohne
    Stundenzählung arbeitet (oder deren Verlauf Migration 075 mit dem heutigen
    Wert aufgefüllt hat), Altbestand auf 0 und verlangte einen Grund."""
    if start > end:
        return {}
    wh_changes = user_wh_changes(db, user)  # F-026
    dates = {
        row[0] for row in db.query(Absence.date).filter(
            Absence.user_id == user.id,
            Absence.tenant_id == user.tenant_id,  # F-026
            Absence.date >= start,
            Absence.date <= end,
            Absence.type != AbsenceType.OVERTIME,
        ).all()
    } | {
        row[0] for row in db.query(TimeEntry.date).filter(
            TimeEntry.user_id == user.id,
            TimeEntry.tenant_id == user.tenant_id,  # F-026
            TimeEntry.date >= start,
            TimeEntry.date <= end,
        ).all()
    }
    return {d: bool(get_schedule_for_date(db, user, d, wh_changes).track_hours) for d in dates}


def tracked_before(old_tracked_by_date: Optional[Dict[date, bool]], d: date, now_tracked: bool) -> bool:
    """Stundenzählung an ``d`` VOR der Änderung. Ohne Angabe (``None``, z. B.
    :func:`reapply_f1_for_day`) oder ohne Eintrag gilt: unverändert."""
    if old_tracked_by_date is None:
        return now_tracked
    return old_tracked_by_date.get(d, now_tracked)


def reapply_f1_for_day(db: Session, user: User, d: date) -> List[AbsenceRetarget]:
    """Gesamtreview 1.20 (Fund 1): die F1-Klemmung (Spec 9.6) an EINEM Tag neu
    anwenden, nachdem ein Einzel-Schreibpfad die ARBEITS-Seite eines Misch-Tags
    geändert hat — „Anerkennen" (``credit_override_service.apply_credit_override``,
    Admin-Aktion und „Genehmigen und anerkennen") hebt das Netto auf die volle
    gestempelte Zeit. Ohne Neuklemmung stünde die beim Buchen geklemmte
    Gutschrift daneben weiter (Phantom-Saldo, reihenfolgeabhängig: erst
    anerkennen und dann buchen ergab das Richtige), und die nächste
    Arbeitszeit-Änderung über den Tag meldete das Zurückklemmen als Verkürzung
    9.5 (c) — im abgeschlossenen Jahr gesperrt.

    Bewusst KEINE eigene Rechnung: :func:`retarget_absence_hours` mit dem
    Fenster ``[d, d]`` und dem heute gültigen vollen Tagessoll als „vorher" —
    genau das, was die nächste Rückrechnung ohnehin täte. Damit bleibt sie der
    einzige ``hours``-Schreiber, der ``raw_hours`` stehen lässt (der gebuchte
    Wert bleibt die Rückversicherung), und es gibt keine dritte Fassung der
    Klemmregel. Den Rückgabewert protokolliert der Aufrufer.
    """
    return retarget_absence_hours(
        db, user, d, d, old_full_target_by_date=absence_full_targets(db, user, d, d),
    )


def f1_clamp_for_day(db: Session, user: User, d: date, hours: float, full_target: float) -> float:
    """Gesamtreview 1.20 (Fund 1): F1 (Spec 9.6) für EINE neu gebuchte
    Abwesenheit an ``d`` gegen die dort stehenbleibenden GESCHLOSSENEN
    Zeiteinträge — für einen menschlichen Schreiber, der ``hours`` (und mit ihm
    ``raw_hours``) selbst setzt: die Genehmigung eines Abwesenheits-Antrags
    UPDATE, der Tag und Typ behält (sonst ersetzt die Abwesenheit die Einträge
    des Tages, ``admin_change_requests._delete_day_time_entries``). Dieselbe
    Regel wie ``absences.create_absence`` beim Buchen mit
    ``keep_time_entries`` (:func:`f1_clamp_hours`, Gutschrifts-Einheiten über
    :func:`credit_day_weight`); ``full_target`` ist das UNGEWICHTETE Tagessoll.
    Ohne Arbeit am Tag bleibt ``hours`` unverändert."""
    kept_net = sum(
        float(e.net_hours) for e in db.query(TimeEntry).filter(
            TimeEntry.user_id == user.id,
            TimeEntry.tenant_id == user.tenant_id,  # F-026
            TimeEntry.date == d,
            TimeEntry.end_time.isnot(None),
        ).all()
    )
    if kept_net <= 0:
        return hours
    holidays = {
        h.date for h in db.query(PublicHoliday).filter(
            PublicHoliday.tenant_id == user.tenant_id,  # F-026
            PublicHoliday.date == d,
        ).all()
    }
    special_cfg = special_days_service.get_special_day_config(db, user.tenant_id, d.year)
    w = float(credit_day_weight(d, holidays, special_cfg,
                                daily_target=Decimal(str(full_target))))
    return f1_clamp_hours(hours, full_target, kept_net, w)


def counts_vacation_by_day_only(
    db: Session,
    user: User,
    d: date,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> bool:
    """Zählt das Urlaubskonto der Person AM TAG ``d`` rein tagebasiert, ohne Stunden
    („ohne Stundenzählung", #191: jede Urlaubszeile 1 Tag, Halbtag 0,5, der freie
    Sondertag mit Urlaubsabzug 1 Tag, alle Stundenwerte 0)?

    DIE eine Regel für ``get_vacation_account``, ``absence_days`` und
    ``admin_change_requests._vacation_day_contribution``: allein
    ``track_hours=False`` (Gesamtreview 1.20 B11, Produktentscheidung
    2026-10-17). Bis hierher entschied das LIVE-Tagessoll
    (``get_daily_target(user) <= 0``) — eine Person mit Stundenzählung, die
    heute auf 0 Wochenstunden steht (Elternzeit), zählte dadurch jede
    Urlaubszeile als ganzen Tag, auch an Tagen ohne Soll, während Buchung und
    Vorprüfung (``is_vacation_billable_day``) solche Tage nach dem Snapshot
    überspringen. Mit Stundenzählung zählen nur Tage, an denen der zum Datum
    aufgelöste Snapshot ein Tagessoll hat.

    Teil A (Task 8): der Modus kommt je TAG aus dem Vertrags-Snapshot
    (:func:`tracks_hours_on`), nie von der User-Zeile — in einem Jahr mit
    Wechsel zählt jeder Urlaubstag in seinem eigenen Modus."""
    return not tracks_hours_on(db, user, d, wh_changes)


def get_daily_target(user: User, weekly_hours: Decimal = None) -> Decimal:
    """
    Calculate daily target hours based on weekly hours and work days.

    Formula: weekly_hours / work_days_per_week

    Examples:
    - 20h at 2 days → 10h/day
    - 20h at 5 days → 4h/day
    - 40h at 5 days → 8h/day

    NOTE: Does NOT consider per-day schedule. Use get_daily_target_for_date()
    for date-aware calculations.

    #431: kennt keinen Tagesplan und keine Historie. Fuer alles Datumsbezogene
    ``get_daily_target_for_date`` mit ``get_schedule_for_date`` nutzen.

    Args:
        user: User object
        weekly_hours: Optional weekly hours to use (if None, uses user.weekly_hours)

    Returns:
        Daily target hours as Decimal (0 if track_hours is False)
    """
    if not user.track_hours:
        return Decimal('0')

    if weekly_hours is None:
        weekly_hours = Decimal(str(user.weekly_hours))

    # Use work_days_per_week instead of hardcoded 5
    work_days = Decimal(str(user.work_days_per_week))

    if work_days == 0:  # Safety check
        return Decimal('0')

    return (weekly_hours / work_days).quantize(Decimal('0.01'))


def get_daily_target_for_date(user: User, target_date: date, schedule: Schedule) -> Decimal:
    """Tagessoll fuer ein konkretes Datum aus dem aufgeloesten Vertrags-Snapshot.

    ``schedule`` ist PFLICHT (#431): frueher las der Tagesplan-Zweig live
    ``user.hours_monday…friday`` und verwarf dabei das datumsaufgeloeste
    ``weekly_hours`` — eine Historien-Zeile hatte fuer Tagesplan-Mitarbeitende
    also keinerlei Wirkung aufs Soll. Ohne Pflichtparameter bliebe eine
    uebersehene Call-Site lautlos auf dem AKTUELLEN Plan stehen und erzeugte ein
    halb-historisches §16-Dokument (Abwesenheitstage historisch gerechnet,
    regulaere Arbeitstage nicht). Den Snapshot liefert
    ``get_schedule_for_date`` — in Tagesschleifen mit dem vorhandenen
    ``wh_changes``-Preload.

    Wochenende ist immer 0; ``track_hours=False`` laut Snapshot ebenfalls —
    Teil A (Task 8): DER zentrale Schalter fuer jede Per-Tag-Soll-Schleife.
    """
    if not schedule.track_hours:
        return Decimal('0')

    weekday = target_date.weekday()  # 0=Mo, 4=Fr, 5=Sa, 6=So
    if weekday >= 5:
        return Decimal('0')

    if schedule.use_daily_schedule:
        day_hours = schedule.day_hours[weekday]
        if day_hours is None:
            return Decimal('0')
        # #592: minutengenau (Migration 078: Spalten mit 6 Nachkommastellen) —
        # vorher auf 0,01 gerundet, 08:00–12:05 ergab 4,08 statt 4,083333.
        return Decimal(str(day_hours)).quantize(SOLL_SCALE)

    work_days = Decimal(str(schedule.work_days_per_week))
    if work_days == 0:
        return Decimal('0')
    return (Decimal(str(schedule.weekly_hours)) / work_days).quantize(SOLL_SCALE)


def even_schedule_overcounts(schedule) -> bool:
    """„Gleichmäßig“ mit weniger als 5 Arbeitstagen: das Tagessoll
    (Wochenstunden ÷ Arbeitstage) gilt an JEDEM Werktag Mo–Fr, das Wochensoll
    liegt dadurch über dem Vertrag (20 h an 4 Tagen → 25 h).

    Die Rechnung selbst bleibt bewusst unverändert (sonst verschöben sich Salden
    still); neue Verträge lehnt ``admin_users`` ab, bestehende meldet die
    Benutzerübersicht. Ohne Stundenzählung und ohne Wochenstunden entsteht kein
    falsches Soll. Ein festes Monats-Soll ist KEINE Ausnahme (Release-Review
    1.28.2): Feiertage, Urlaub und Fehltage rechnen dort über das Tagessoll an
    jedem Werktag (``_fixed_planned_hours``), eine Urlaubswoche kostet 5 Tage.
    ``schedule`` = jedes Objekt mit den Vertragsfeldern (``Schedule``,
    normalisierte Eingabe, ``UserCreate``)."""
    return bool(
        schedule.track_hours
        and not schedule.use_daily_schedule
        and (schedule.weekly_hours or 0) > 0
        and 0 < schedule.work_days_per_week < 5
    )


def is_vacation_billable_day(
    db: Session,
    user: User,
    target_date: date,
    schedule: Optional['Schedule'] = None,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> bool:
    """#431: bucht eine Urlaubs-Buchungsschleife an ``target_date`` einen Tag?

    Genau die Ueberspring-Bedingung der Buchungsschleifen (Direkt-Buchung,
    Antrags-Genehmigung, Betriebsferien): mit Stundenzaehlung und Tagessoll 0
    laut dem zum Datum aufgeloesten Snapshot wird nichts gebucht. Die
    Budget-Vorpruefungen zaehlen ueber :func:`vacation_day_cost_by_year`, das
    diese Funktion je Tag fragt (Direkt-Buchung, Antrag anlegen/bearbeiten/
    genehmigen, Anzeige „Arbeitstage" #496). Eine Vorpruefung muss exakt das
    sagen, was die zugehoerige Buchungsschleife danach tut — laufen die beiden
    auseinander, lehnt der Check eine Buchung mit 400 ab, die nachher weniger
    Budget verbraucht haette (oder laesst eine durch, die mehr kostet).

    Der Aenderungsantrag bucht dagegen IMMER genau eine Zeile (auch an einem
    Tag ohne Soll, z. B. am Wochenende) und prueft deshalb gegen das, was das
    Urlaubskonto fuer diese Zeile zaehlt
    (``admin_change_requests._vacation_day_contribution``).

    Der Modus wird zum DATUM aufgeloest, nicht von der User-Zeile gelesen: seit
    #431 ist ``use_daily_schedule`` Teil des historisierten Vertrags-Snapshots,
    die User-Zeile traegt nur den HEUTE gueltigen Wert. Eine rueckwirkende (oder
    zukunftsdatierte) Buchung in einen Zeitraum mit abweichendem Modus rechnete
    sonst mit dem falschen Zweig, waehrend der Filterwert daneben — das
    Tagessoll — laengst datumsaufgeloest war. Vor #431 konnten die beiden nie
    divergieren, deshalb war der Live-Zugriff damals korrekt.

    ``track_hours=False`` (leitende Angestellte, #191) zaehlt JEDEN Werktag:
    deren Tagessoll ist immer 0, tagebasiert kostet der Tag trotzdem 1 — sie
    duerfen hier nie mitgefiltert werden.

    Das #193-Beschaeftigungsfenster gehoert bewusst NICHT hierher, obwohl die
    Verbrauchs-Seite (``get_vacation_account``) es seit dem Audit 2026-07-31
    anwendet (Release-Review 1.18.1 geprueft): jeder Vorpruefungspfad sperrt
    Tage ausserhalb des Fensters VORHER mit einer eigenen, praeziseren 400
    ("Datum liegt nach dem letzten Arbeitstag") — ``absences.create_absence``,
    ``admin_vacations.review_vacation_request`` und ``vacation_requests``
    ueber einen Bereichs-Guard auf Start/Ende, ``admin_change_requests`` ueber
    ``proposed_date``. Da das Fenster ein zusammenhaengender Zeitraum ist,
    folgt aus "ein Tag des Bereichs liegt draussen" zwingend "Start < Eintritt
    ODER Ende > Austritt"; ein solcher Tag erreicht diese Funktion also nie.
    Ein Filter hier waere tot und wuerde die Reihenfolge verschleiern.
    Faellt einer der Guards weg, muss er hier nachgezogen werden — festgenagelt
    in ``tests/test_vacation_precheck_employment_window.py``. Die einzige
    Lesestelle ohne vorgeschalteten Guard, die Tage-Anzeige am Antrag
    (``request_day_count``, #496), filtert das Fenster deshalb selbst: ein
    offener Antrag kann aelter sein als ein spaeter gesetzter Austritt.
    """
    if schedule is None:
        schedule = get_schedule_for_date(db, user, target_date, wh_changes=wh_changes)
    # Teil A (Task 8): Stundenzaehlung je Tag laut Snapshot.
    if not schedule.track_hours:
        return True
    # In BEIDEN Modi das Tagessoll fragen (Gesamtreview 1.20 B5). Die fruehere
    # Abkuerzung „gleichmaessiger Modus → immer True" stimmte nur, solange
    # ``weekly_hours > 0``; ``weekly_hours`` darf aber 0 sein (Schema ge=0, z. B.
    # Elternzeit), und die Buchungsschleifen ueberspringen solche Tage — die
    # Direkt-Buchung verlangte dadurch Budget fuer Tage, die sie nie bucht.
    return get_daily_target_for_date(user, target_date, schedule) > 0


def absence_booking_dates(
    db: Session,
    user: User,
    dates: List[date],
    absence_type: AbsenceType,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> List[date]:
    """Die Tage aus ``dates``, an denen Direktbuchung
    (``absences.create_absence``) und Antrags-Genehmigung
    (``admin_vacations.review_vacation_request``) tatsaechlich eine Abwesenheit
    anlegen — in der Reihenfolge von ``dates``.

    Ueberspringen wird ein Tag ohne Tagessoll laut dem zum Datum aufgeloesten
    Snapshot (#431), solange die Person Stunden zaehlt
    (:func:`is_vacation_billable_day`, fuer jeden Typ dieselbe Regel); ohne
    Stundenzaehlung (#191) wird jeder Tag gebucht. Ausnahme: Ueberstundenausgleich
    im gleichmaessigen Modus bucht die beantragten Stunden und kennt keinen
    Tagessoll-Skip.

    Gesamtreview 1.20 B5 (Nachzug): beide Pfade entschieden das bis hier erst in
    der Buchungsschleife — NACH dem Loeschen der Zeiteintraege und der
    Urlaubsrueckgabe, die alle Kandidaten-Tage erfassten. An einem uebersprungenen
    Tag blieb deshalb nichts zurueck (Vertretungsdienst einer Teilzeitkraft am
    freien Wochentag: Ist und Saldo sanken). Die Betriebsferien pruefen dieselbe
    Bedingung bewusst vor dem Loeschen. Jetzt steht die Menge vor dem ersten
    Schreibschritt fest, und jeder Schreibschritt nutzt nur sie.
    """
    result: List[date] = []
    for d in dates:
        schedule = get_schedule_for_date(db, user, d, wh_changes=wh_changes)
        if absence_type == AbsenceType.OVERTIME and not schedule.use_daily_schedule:
            result.append(d)
        elif is_vacation_billable_day(db, user, d, schedule=schedule):
            result.append(d)
    return result


def fixed_monthly_target(
    db: Session, user: User, year: int, month: int,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Decimal:
    """#377 Baustein 2b: festes Monats-Soll = agreed_monthly_hours, anteilig bei
    Eintritt/Austritt (Kalendertag-Bruchteil des Beschäftigungsfensters im Monat).
    Gibt 0, wenn der Modus aus ist oder agreed fehlt (Caller → wie Modus aus).

    Teil A (Task 11): Modus und Zahl aus dem Monatsvertrag (:func:`month_contract`),
    nie aus der User-Zeile — eine Anhebung ab 2027 laesst 2026 unveraendert."""
    mc = month_contract(db, user, year, month, wh_changes)
    if not mc.fixed_mode:
        return Decimal('0')
    agreed = mc.agreed_monthly_hours
    days_in_month = monthrange(year, month)[1]
    in_window = sum(
        1 for day in range(1, days_in_month + 1)
        if _within_employment_window(user, date(year, month, day))
    )
    if in_window == 0:
        return Decimal('0')
    if in_window == days_in_month:
        return agreed
    # R1-B1-07: ungerundet — gerundet wird erst der angezeigte Wert.
    return agreed * Decimal(in_window) / Decimal(days_in_month)


# #377 Baustein 2b: bezahlte Fehltag-Typen, die im Fix-Modus geplante Stunden dem
# Ist gutschreiben. SICK/TRAINING NICHT hier — die laufen über credited_absences
# (get_range_actual); erneut addieren wäre Doppelgutschrift.
_FIXED_PAID_CREDIT_TYPES = frozenset({AbsenceType.VACATION, AbsenceType.PAID_LEAVE})
# unbezahlt entschuldigt → mindert das feste Soll.
_FIXED_UNPAID_TYPES = frozenset({AbsenceType.OTHER})


def _fixed_planned_hours(
    db: Session, user: User, d: date, special_cfg: dict,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Decimal:
    """Geplante Tagesstunden an ``d`` (0 an ungeplanten Tagen/Wochenende) nach
    der Sondertag-/Verkürzungsregel :func:`special_days_service.special_day_target`
    (``half_day`` 0,5 × geplant, verkürzter Tag ``min(geplant, X)``). Nur im
    use_daily_schedule-Sinn sinnvoll.

    Ausnahme ``free`` (24./31.12. frei): dort bleiben die vollen Planstunden
    stehen (``special_day_target`` gäbe 0) — sie werden wie an einem Feiertag
    gutgeschrieben (:func:`is_fixed_mode_holiday`).

    #431: der Plan wird zum Datum aufgeloest. Ohne das schriebe der Fix-Modus
    einem vergangenen Urlaubs-/Feiertag die HEUTIGEN Planstunden gut.
    ``wh_changes`` ist der optionale Preload der aufrufenden Tagesschleife."""
    schedule = get_schedule_for_date(db, user, d, wh_changes=wh_changes)
    planned = get_daily_target_for_date(user, d, schedule)
    if planned <= 0:
        return Decimal('0')
    if special_days_service.special_day_mode(d, special_cfg) == special_days_service.MODE_FREE:
        return planned
    return special_days_service.special_day_target(d, planned, special_cfg)


def is_fixed_mode_holiday(d: date, holiday_dates, special_cfg: dict) -> bool:
    """Festes Monats-Soll (#377 2b): gilt ``d`` als Feiertag? Gesetzliche/eigene
    Feiertage und der auf „Frei“ gestellte 24./31.12. — unabhängig davon, ob er als
    Urlaub zählt. Das flache Soll sinkt dort nicht, also schreibt der Tag die
    geplanten Stunden gut (BERECHNUNGEN §10.5). DIE eine Regel für Monatsschleife,
    Jahresende-Projektion und Tageszeilen des Journals."""
    return (d in holiday_dates
            or special_days_service.special_day_mode(d, special_cfg) == special_days_service.MODE_FREE)


def fixed_day_covered_hours(planned: Decimal, day_absences, worked: Decimal,
                            is_holiday: bool) -> Decimal:
    """Die geplanten Stunden eines Tages, die ein bezahlter Fehltag abdeckt (#377 2b).

    DIE eine Quelle der Regel — genutzt von der Monatsschleife
    (:func:`_fixed_month_absence_hours`) UND von den Tageszeilen des
    Monatsjournals (#463). Ein zweiter Nachbau ist im Projekt schon mehrfach
    auseinandergelaufen; hier faellt das sofort auf, weil beide Zahlen im
    SELBEN Bildschirm nebeneinander stehen.

    ``day_absences`` sind die bereits gefilterten **ganztaegigen** Abwesenheiten
    der passenden Typen (``start_time IS NULL``). Halbtage decken 0,5 ab; mehr
    als ein voller Tag wird nie gutgeschrieben. ``worked`` (L1, Audit
    2026-07-31) geht zuerst gegen den NICHT abgedeckten Teil des Tages, nur der
    Ueberhang zehrt an der Gutschrift.
    """
    coverage = Decimal('1') if is_holiday else Decimal('0')
    for a in day_absences:
        coverage += Decimal('0.5') if a.half_day else Decimal('1')
    coverage = min(coverage, Decimal('1'))  # nie mehr als ein voller Tag
    if coverage <= 0:
        return Decimal('0')
    covered = planned * coverage
    if worked > 0:
        rest = max(Decimal('0'), worked - (planned - covered))
        covered = max(Decimal('0'), covered - rest)
    return covered


def _fixed_month_absence_hours(db, user, year, month, types, up_to_date, include_holidays,
                                from_date=None, wh_changes=None):
    """Σ von :func:`_fixed_month_absence_hours_by_day` (ungerundet)."""
    return sum(_fixed_month_absence_hours_by_day(
        db, user, year, month, types, up_to_date, include_holidays,
        from_date=from_date, wh_changes=wh_changes).values(), Decimal('0'))


def _fixed_month_absence_hours_by_day(db, user, year, month, types, up_to_date, include_holidays,
                                      from_date=None, wh_changes=None) -> Dict[date, Decimal]:
    """Gemeinsame Schleife (je Tag): Σ geplante Stunden für Tage mit einem passenden
    ganztägigen Absence-Typ (bzw. Feiertag/freiem 24./31.12. laut
    :func:`is_fixed_mode_holiday`, wenn include_holidays), im Fenster,
    ≥ from_date (falls gesetzt) und ≤ up_to_date.

    L1 (Audit 2026-07-31): Ein TimeEntry am selben Tag ließ den Tag früher
    KOMPLETT ausfallen („reale Erfassung gewinnt"). Das feste Monats-Soll bleibt
    aber flach ``agreed_monthly_hours`` — wer an einem Feiertag zwei Stunden
    arbeitete, hatte am Monatsende WENIGER Ist als wer gar nicht arbeitete
    (2,00 statt 3,00 Planstunden), und das Phantom-Defizit zehrte im FIFO von
    ``milog_service.settlement_aging`` die älteste Einlage auf und unterdrückte
    ``MILOG_SETTLEMENT_DUE``. Erreichbar über den „+"-Knopf im Monatsjournal
    (``keep_time_entries``, seit 1.18.0 der Regelweg) UND über normales Stempeln
    an einem Feiertag/Urlaubstag (dort gibt es keinen Guard).

    Statt des Skips wird jetzt geklemmt — deckungsgleich mit
    :func:`_day_soll_contribution` (dort bleibt ``min(Tagessoll, gearbeitete
    Stunden)`` als Rest-Soll stehen): die erfassten Stunden füllen zuerst den von
    der Abwesenheit NICHT abgedeckten Teil des Tages, nur der Überhang zehrt an
    der Gutschrift bzw. an der unbezahlten Minderung. Bei voller Abdeckung
    (``coverage == 1``, der beschriebene Fall) ist das exakt
    ``max(0, geplant − gearbeitet)``; bei einem Halbtag bleibt die Gutschrift der
    freien Hälfte erhalten, wenn nur die Arbeitshälfte gestempelt wurde (sonst
    wäre der Halbtag dieselbe Falle in klein).

    Byte-identisch für alle Tage OHNE Zeiteintrag (``worked == 0``) und für
    ``gearbeitet ≥ geplant`` (dort war der Skip schon das richtige Ergebnis)."""
    days_in_month = monthrange(year, month)[1]
    cfg = special_days_service.get_special_day_config(db, user.tenant_id, year)
    # Finding 2 (Whole-Branch-Review, cross-set double-count guard): holiday
    # dates are needed on BOTH paths now — on the paid-credit path to grant the
    # credit (unchanged), on the unpaid path to SKIP a day that is already
    # handled by the credit side. Without this, a day that is both a public
    # holiday and carries a full-day OTHER/UNPAID_FREE absence would get
    # +planned (holiday credit) AND −planned (unpaid reduction) = +2×planned
    # net balance movement instead of the correct +1×planned.
    holiday_dates = {h.date for h in db.query(PublicHoliday).filter(
        date_in_month(PublicHoliday.date, year, month),
        PublicHoliday.tenant_id == user.tenant_id,
    ).all()}
    by_date = {}
    for a in db.query(Absence).filter(
        Absence.user_id == user.id, Absence.tenant_id == user.tenant_id,
        date_in_month(Absence.date, year, month),
        Absence.type.in_(list(types)), Absence.start_time.is_(None),  # nur ganztägig
    ).all():
        by_date.setdefault(a.date, []).append(a)  # Liste: Misch-Tag ½+½ nicht verlieren
    # L1: die erfassten Netto-Stunden je Tag (nicht mehr nur „hat einen Eintrag").
    worked_by_date: Dict[date, Decimal] = {}
    for e in db.query(TimeEntry).filter(
        TimeEntry.user_id == user.id, TimeEntry.tenant_id == user.tenant_id,
        date_in_month(TimeEntry.date, year, month),
    ).all():
        worked_by_date[e.date] = worked_by_date.get(e.date, Decimal('0')) + e.net_hours
    # #431: EIN Preload für die ganze Monatsschleife statt einer Query je Tag —
    # _fixed_planned_hours löst den Vertrags-Snapshot jetzt pro Datum auf.
    # Teil A (Task 12): ein übergebener Preload (users-overview) wird genutzt.
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)
    by_day: Dict[date, Decimal] = {}
    for day in range(1, days_in_month + 1):
        d = date(year, month, day)
        if up_to_date is not None and d > up_to_date:
            continue
        if from_date is not None and d < from_date:
            continue
        if not _within_employment_window(user, d):
            continue
        is_holiday_day = is_fixed_mode_holiday(d, holiday_dates, cfg)
        if not include_holidays and is_holiday_day:
            continue  # Finding 2: Feiertag bereits über die Credit-Seite abgedeckt
        day_absences = by_date.get(d, [])
        if not is_holiday_day and not day_absences:
            continue  # nichts abzudecken — spart das Aufloesen der Planstunden
        planned = _fixed_planned_hours(db, user, d, cfg, wh_changes=wh_changes)
        # Die Deckungs-/Klemm-Regel steht in fixed_day_covered_hours — dieselbe
        # Funktion nutzt journal_service fuer die Tageszeile (#463).
        by_day[d] = fixed_day_covered_hours(
            planned, day_absences, worked_by_date.get(d, Decimal('0')), is_holiday_day,
        )
    return by_day  # R1-B1-07: ungerundet, gerundet wird der angezeigte Wert


def fixed_month_credit(db: Session, user: User, year: int, month: int, up_to_date: date = None,
                        from_date: date = None,
                        wh_changes: Optional[List[WorkingHoursChange]] = None) -> Decimal:
    """#377 Baustein 2b: geplante Stunden, die BEZAHLTE Fehltage (Feiertag, freier
    24./31.12. + VACATION/PAID_LEAVE) dem Ist gutschreiben. SICK/TRAINING NICHT (Doppelguard).
    ``from_date`` (Review-Medium): optionale Untergrenze für Range-genaue Aufrufe
    — None (Default) = ganzer Monat, unverändertes Verhalten."""
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)
    if not month_contract(db, user, year, month, wh_changes).use_fixed_monthly_target:  # Teil A: je Monat
        return Decimal('0')
    return _fixed_month_absence_hours(db, user, year, month, _FIXED_PAID_CREDIT_TYPES,
                                      up_to_date, include_holidays=True, from_date=from_date,
                                      wh_changes=wh_changes)


def fixed_month_unpaid_reduction(db: Session, user: User, year: int, month: int, up_to_date: date = None,
                                  from_date: date = None,
                                  wh_changes: Optional[List[WorkingHoursChange]] = None) -> Decimal:
    """#377 Baustein 2b: geplante Stunden UNBEZAHLTER Fehltage (OTHER), die das
    feste Monats-Soll mindern (statt Ist+). ``from_date`` (Review-Medium):
    optionale Untergrenze für Range-genaue Aufrufe — None (Default) = ganzer
    Monat, unverändertes Verhalten."""
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)
    if not month_contract(db, user, year, month, wh_changes).use_fixed_monthly_target:  # Teil A: je Monat
        return Decimal('0')
    return _fixed_month_absence_hours(db, user, year, month, _FIXED_UNPAID_TYPES,
                                      up_to_date, include_holidays=False, from_date=from_date,
                                      wh_changes=wh_changes)


def get_working_days_in_month(db: Session, year: int, month: int) -> int:
    """
    Calculate number of working days (Mon-Fri) in a month.
    Excludes weekends but does NOT exclude holidays or absences.

    Args:
        db: Database session (unused, kept for consistency)
        year: Year
        month: Month (1-12)

    Returns:
        Number of working days (weekdays)
    """
    _, last_day = monthrange(year, month)
    working_days = 0

    for day in range(1, last_day + 1):
        d = date(year, month, day)
        # Count only weekdays (Mon-Fri)
        if d.weekday() < 5:
            working_days += 1

    return working_days


# NOTE: §3 ArbZG allows extending daily work to 10h if compensated to 8h average
# within 6 calendar months / 24 weeks. This averaging period is not tracked
# automatically — it requires manual monitoring by the employer.


def _within_employment_window(user: User, d: date) -> bool:
    """#193: True if ``d`` lies within the user's employment window.

    Days before ``first_work_day`` or after ``last_work_day`` contribute no
    target — the user was not employed then. Mirrors the pro-rata logic already
    used in get_vacation_account so Soll- and Urlaubsberechnung stay consistent.
    Open bounds when the respective field is unset.
    """
    if user.first_work_day and d < user.first_work_day:
        return False
    if user.last_work_day and d > user.last_work_day:
        return False
    return True


def credit_day_weight(d: date, holiday_dates: set, special_cfg: Optional[dict] = None, *,
                      daily_target: Optional[Decimal] = None) -> Decimal:
    """Audit 2026-07-31 (Fund K): Gewicht, mit dem eine ist-gutgeschriebene
    Abwesenheit (TRAINING/SICK) an ``d`` ins Ist eingeht.

    TRAINING/SICK reduzieren das Soll NICHT — stattdessen bekommt die Ist-Seite
    die Stunden der Abwesenheit gutgeschrieben (``credited_absences``). Der Sinn
    dieser Konstruktion ist **Saldo-Neutralitaet**: das Soll des Tages bleibt
    stehen, die Gutschrift gleicht es aus, der Saldo bewegt sich nicht. Das
    funktioniert nur, solange die Gutschrift denselben strukturellen Regeln folgt
    wie das Soll. Genau das tat sie nicht — die vier Gutschrift-Schleifen
    summierten ``Absence.hours`` roh, waehrend :func:`_day_soll_contribution`
    daneben Feiertage auf 0 setzt, die Aufrufer Wochenenden ueberspringen und der
    #146-Sondertagsfaktor das Tagessoll skaliert.

    Diese Funktion ist der **Spiegel** dieser strukturellen Regeln — dieselbe
    Reihenfolge, dieselben Quellen:

    * **Wochenende / gesetzlicher Feiertag → 0.** An einem Tag ohne
      Arbeitspflicht kann keine Arbeitspflicht ausfallen; es gibt kein Soll, das
      auszugleichen waere. Vorher machte die Gutschrift aus einer Krankmeldung
      ein volles Tagessoll **Ueberstunden** — wer ueber Weihnachten
      krankgeschrieben war, sammelte je Feiertag +8 h. Auch rechtlich falsch:
      fuer den Feiertag gilt die Feiertagsverguetung (§ 2 EntgFG), nicht
      zusaetzlich eine Entgeltfortzahlung wegen Krankheit (§ 3 EntgFG) — § 4
      Abs. 2 EntgFG ordnet den Feiertag ausdruecklich § 2 zu.
    * **Sondertag / verkürzter Tag → dieselbe Regel wie das Soll** (``half_day``
      0,5, ``free`` 0, ``max_hours`` ``min(t, X) ÷ t``). ``create_absence`` bucht
      dort das VOLLE Tagessoll als ``hours`` (die Regel lebt allein auf der
      Soll-Seite), also standen an einem halben 24.12. 8 h Gutschrift gegen 4 h
      Soll = +4 h aus dem Nichts. Der Modus kommt aus
      ``special_days_service.special_day_mode`` — derselben Config, die auch
      ``_day_soll_contribution`` über ``special_day_target`` liest.
    * **Verkürzter Tag (``max_hours``, Teil B):** das Gewicht hängt vom
      UNGEWICHTETEN Tagessoll laut Snapshot ab (``daily_target`` = t): ``min(t,
      X) ÷ t``, bei t ≤ 0 → 0. Für eine 3-h-Kraft an einem auf 4 h verkürzten
      Tag also 1, für eine 8-h-Kraft 0,5. Fehlt ``daily_target`` an einem
      solchen Tag, ist das ein übersehener Aufrufer → ``ValueError`` (laut
      scheitern statt still 1,0 werten). Aufrufer mit DB greifen zu
      :func:`_credit_weight`, das t nur an verkürzten Tagen auflöst.

    Bewusst NICHT abgedeckt (die Regel lautet „die Gutschrift folgt der
    Soll-STRUKTUR des Tages", nicht „Gutschrift = Soll"):

    * ``hours > Tagessoll`` an einem regulaeren Arbeitstag bleibt unangetastet —
      eine Fortbildung, die laenger dauerte als der Arbeitstag, ist echte
      Mehrarbeit. Ein Deckel darauf waere eine andere Regel mit anderer
      fachlicher Begruendung.
    * Ein **0-Stunden-Wochentag** im Tagesplan-Modus traegt zwar kein Soll,
      braucht hier aber keinen Zweig: dort bucht ``create_absence`` ``hours=0``,
      die Gutschrift ist also von sich aus 0 (und eine Buchung, die an allen
      Zieltagen 0 waere, lehnt der Endpunkt seit 1.18.0 mit 400 ab). Wird ein
      Wochentag erst NACH dem Buchen frei (Arbeitszeit-Aenderung), setzt
      :func:`retarget_absence_hours` die SICK/TRAINING-Zeilen dort auf 0
      (Gesamtreview 1.20, Fund 4) — die Annahme gilt also auch dann.
    * Das **Beschaeftigungsfenster** (#195) filtern alle Aufrufstellen bereits
      selbst — wie auf der Soll-Seite auch.

    ``special_cfg`` ist die ``get_special_day_config``-Map des Jahres von ``d``
    (24./31.12. UND alle eigenen verkürzten Tage des Mandanten, z. B.
    Rosenmontag). ``None``/``{}`` heißt „kein Sondertag" (Gewicht 1) — das darf
    ein Aufrufer nur übergeben, wenn er die Config des Jahres wirklich nicht
    braucht; einen Datums-Vorfilter auf 24./31.12. gibt es nicht mehr.
    """
    if d.weekday() >= 5 or d in holiday_dates:
        return Decimal('0')
    cfg = special_cfg or {}
    mode = special_days_service.special_day_mode(d, cfg)
    if mode == special_days_service.MODE_HALF_DAY:
        return Decimal('0.5')
    if mode == special_days_service.MODE_FREE:
        return Decimal('0')
    if mode == special_days_service.MODE_MAX_HOURS:
        if daily_target is None:
            raise ValueError("credit_day_weight: daily_target ist an einem verkürzten Tag Pflicht")
        t = Decimal(str(daily_target))
        if t <= 0:
            return Decimal('0')
        return special_days_service.special_day_target(d, t, cfg) / t
    return Decimal('1')


def _credit_weight(db: Session, user: User, d: date, holiday_dates: set,
                   special_cfg: Optional[dict], wh_changes=None) -> Decimal:
    """:func:`credit_day_weight` für Aufrufer mit DB: löst das UNGEWICHTETE
    Tagessoll laut Snapshot nur an einem verkürzten Tag (``max_hours``) auf —
    an allen anderen Tagen entsteht keine zusätzliche Arbeit."""
    daily_target = None
    if special_days_service.special_day_mode(d, special_cfg or {}) == special_days_service.MODE_MAX_HOURS:
        daily_target = get_daily_target_for_date(
            user, d, get_schedule_for_date(db, user, d, wh_changes=wh_changes))
    return credit_day_weight(d, holiday_dates, special_cfg, daily_target=daily_target)


# Gewichte, deren Produkt mit ``hours`` exakt ist (alles außer verkürzten Tagen).
_EXACT_CREDIT_WEIGHTS = (Decimal('0'), Decimal('0.5'), Decimal('1'))


def _weighted_credit(hours, weight: Decimal) -> Decimal:
    """``hours × weight`` einer Ist-Gutschrift. An einem verkürzten Tag ist das
    Gewicht ``min(t, X) ÷ t`` periodisch (3,75 ÷ 11,93) — das Produkt lag dann
    1e-27 unter dem Soll und ergab ``-0,00`` im Saldo (F014). Dort wird auf
    ``SOLL_SCALE`` gerundet (#592, vorher 0,01); alle anderen Gewichte bleiben
    exakt und bitgleich."""
    product = Decimal(str(hours)) * weight
    if weight in _EXACT_CREDIT_WEIGHTS:
        return product
    return product.quantize(SOLL_SCALE)


def credited_absence_hours(day_absences, d: date, holiday_dates: set,
                           special_cfg: Optional[dict] = None, *,
                           daily_target: Optional[Decimal] = None) -> Decimal:
    """#497: Ist-Gutschrift EINES Tages — Σ ``hours`` der TRAINING/SICK-
    Abwesenheiten × :func:`credit_day_weight`.

    Dieselbe Regel wie ``get_range_actual`` (und damit ``get_monthly_actual``),
    hier nur fuer die Abwesenheiten eines einzelnen Tages. Gedacht fuer die
    PER-TAG-Zeilen (Monatsjournal, §16-Datei-Exporte), die ihren Tages-Saldo
    sonst ohne Gutschrift rechneten: ein Kranktag stand dort als −Tagessoll,
    waehrend die Summenzeile darunter (``get_monthly_actual``) ihn korrekt
    saldo-neutral zaehlte. Nicht nachbauen — diese Funktion aufrufen.

    Das Beschaeftigungsfenster (#195) bleibt Sache des Aufrufers, wie bei
    :func:`credit_day_weight`. ``daily_target`` (ungewichtetes Tagessoll laut
    Snapshot) ist an einem verkürzten Tag Pflicht — siehe dort.
    """
    hours = sum(
        (Decimal(str(a.hours)) for a in day_absences
         if a.type in _IST_CREDITED_ABSENCE_TYPES),
        Decimal('0'),
    )
    if not hours:
        return Decimal('0')
    return _weighted_credit(hours, credit_day_weight(d, holiday_dates, special_cfg,
                                                     daily_target=daily_target))


def _credited_day_context(db: Session, user: User, credited_absences: List[Absence]):
    """Feiertage + Sondertags-Konfiguration fuer :func:`get_range_actual`.

    Die drei anderen Gutschrift-Stellen laden beides ohnehin schon fuer ihre
    Soll-Schleife; ``get_range_actual`` (und damit ``get_monthly_actual``) tut das
    nicht und ist eine heisse Fläche. Deshalb wird hier **nur** geladen, was die
    vorhandenen Abwesenheiten wirklich brauchen:

    * Feiertage nur an den Werktagen mit einer solchen Abwesenheit,
    * die Sondertags-Konfiguration nur fuer Jahre, in denen eine solche
      Abwesenheit an einem Werktag liegt (kein 24./31.12.-Vorfilter mehr —
      eigene verkürzte Tage wie Rosenmontag stehen in derselben Config).

    Ohne TRAINING/SICK-Abwesenheit im Zeitraum (der Regelfall) entsteht **keine**
    zusaetzliche Query — ``get_monthly_actual`` bleibt unveraendert schnell.
    """
    weekday_dates = sorted({a.date for a in credited_absences if a.date.weekday() < 5})
    if not weekday_dates:
        return set(), {}
    holiday_dates = {h.date for h in db.query(PublicHoliday).filter(
        PublicHoliday.date.in_(weekday_dates),
        PublicHoliday.tenant_id == user.tenant_id,  # F-026 belt-and-suspenders
    ).all()}
    special_cfgs = special_days_service.configs_for_years(
        db, user.tenant_id, {d.year for d in weekday_dates})
    return holiday_dates, special_cfgs


def _soll_reducing_absence_half_map(absences: List[Absence]) -> Dict[date, bool]:
    """Fix #1: map each soll-reducing absence (VACATION/OTHER/PAID_LEAVE) date to
    whether it is a HALF day, for the shared per-day Soll helper below.

    Value semantics:

    * date NOT in map → no soll-reducing absence that day (full Tagessoll counts)
    * value ``False`` → full-day absence → the whole day's Soll is removed
    * value ``True``  → half-day absence → only 0,5 × Tagessoll is removed
                        (half the Soll remains so the worked half still counts)

    ``half_day`` only counts as half when explicitly ``True``; legacy rows
    (``None``) and full-day rows (``False``) keep the historic full-skip
    behaviour. If two rows ever shared a date (the unique constraint normally
    prevents it), a full day wins (more Soll removed = conservative).
    """
    m: Dict[date, bool] = {}
    for a in absences:
        is_half = a.half_day is True
        m[a.date] = (m[a.date] and is_half) if a.date in m else is_half
    return m


def worked_hours_map(
    db: Session, user: User, absence_half_map: Dict[date, bool]
) -> Dict[date, Decimal]:
    """F1 (1.18.0): erfasste Netto-Stunden je Tag mit GANZTÄGIGER soll-reduzierender
    Abwesenheit — die einzige Konstellation, in der ``_day_soll_contribution`` sie
    braucht.

    Bleibt beim Buchen einer Abwesenheit ein Zeiteintrag stehen
    (``keep_time_entries``, Regelfall über den „+"-Knopf im Monatsjournal), zählte
    der Tag bisher die gearbeiteten Stunden im Ist UND verlor sein ganzes Soll →
    Phantom-Überstunden in Höhe der gearbeiteten Zeit. Die Abwesenheit darf nur
    den NICHT gearbeiteten Teil des Tages streichen.

    Bewusst nur für ``half is False``-Tage geladen: ohne solchen Tag entsteht
    keine Query (der Normalfall bleibt unverändert schnell), und Tage ohne
    Zeiteintrag liefern keinen Eintrag → das Verhalten bleibt dort byte-identisch.
    Halbtage (``half is True``) sind bereits korrekt (0,5 × Soll bleibt stehen)
    und werden hier absichtlich NICHT angefasst.
    """
    full_days = [d for d, half in absence_half_map.items() if half is False]
    if not full_days:
        return {}
    entries = db.query(TimeEntry).filter(
        TimeEntry.user_id == user.id,
        TimeEntry.tenant_id == user.tenant_id,  # F-026 belt-and-suspenders
        TimeEntry.date.in_(full_days),
    ).all()
    worked: Dict[date, Decimal] = {}
    for e in entries:
        worked[e.date] = worked.get(e.date, Decimal('0')) + e.net_hours
    return worked


def _day_soll_contribution(
    db: Session,
    user: User,
    d: date,
    *,
    holiday_dates: set,
    absence_half_map: Dict[date, bool],
    wh_changes: Optional[List[WorkingHoursChange]],
    special_cfg: dict,
    worked_map: Optional[Dict[date, Decimal]] = None,
) -> Decimal:
    """Fix #1: single source of truth for ONE weekday's Soll contribution, shared
    by all four per-day Soll loops (get_range_target, get_overtime_account,
    get_overtime_history, get_ytd_summary) so half-day handling never diverges.

    The CALLER is responsible for the weekend / employment-window / up_to_date
    cutoff skips. This helper handles, in order: holidays, soll-reducing
    absences (full vs. half day), the per-date weekly-hours lookup, the
    special-day rule (``special_day_target``: #146 plus reduced days,
    min(target, X)) and finally the half-day halving — special-day rule
    FIRST, then ×0,5 for a half day. Returns 0 for a holiday or a full-day
    soll-reducing absence.

    F1 (1.18.0): ``worked_map`` (aus :func:`worked_hours_map`) hält die erfassten
    Netto-Stunden der Tage mit GANZTÄGIGER soll-reduzierender Abwesenheit. Wurde
    an so einem Tag gearbeitet (Abwesenheit über ``keep_time_entries`` gebucht,
    ohne den Zeiteintrag zu löschen), streicht die Abwesenheit nur den nicht
    gearbeiteten Teil: ``min(Tagessoll, gearbeitete Stunden)`` bleibt Soll stehen,
    sonst stünde die gearbeitete Zeit als Phantom-Überstunde im Saldo. Ohne
    Zeiteintrag (Normalfall) ist das Ergebnis unverändert 0.
    """
    if d in holiday_dates:
        return Decimal('0')
    half = absence_half_map.get(d)
    worked = (worked_map or {}).get(d) or Decimal('0')
    if half is False and worked <= 0:
        return Decimal('0')  # full-day soll-reducing absence → no Soll this day
    schedule = get_schedule_for_date(db, user, d, wh_changes=wh_changes)
    daily_target = get_daily_target_for_date(user, d, schedule)
    daily_target = special_days_service.special_day_target(d, daily_target, special_cfg)
    if half is True:
        daily_target = daily_target * Decimal('0.5')
    elif half is False:
        # F1: nur der NICHT gearbeitete Teil des Tages fällt weg.
        daily_target = min(daily_target, worked)
    return daily_target


def get_day_presence_target(db: Session, user: User, d: date) -> Decimal:
    """#494 (Review F1): Stunden, die ``user`` am Tag ``d`` zu stempeln hat — das
    Tagessoll der mobilen Stempelkarte („x von y h heute", rot „Noch nicht
    eingestempelt" nur bei Wert > 0).

    Die Soll-STRUKTUR des Tages kommt aus :func:`_day_soll_contribution` (Feiertag
    des Mandanten, datumsaufgelöster Vertrags-Snapshot #431,
    ``special_days_service.special_day_target``: Sondertag 24./31.12. und
    verkürzte Tage); Wochenende, Beschäftigungsfenster (#193) und ``track_hours``
    (#191) prüft — wie in jeder Soll-Schleife — der Aufrufer, also hier.

    Abwesenheiten zählen hier anders als in der Saldo-Rechnung: dort senken
    SICK/TRAINING/OVERTIME das Soll NICHT (Ist-Gutschrift bzw. Konto-Abbau). Für
    die Karte zählt aber nur, ob heute gestempelt werden muss — und das muss bei
    keiner ganztägigen Abwesenheit, gleich welchen Typs. Deshalb:

    * ganztägige Abwesenheit (``start_time IS NULL``, nicht ``half_day``) → 0
    * ``half_day``-Abwesenheiten decken je einen halben Tag ab (zwei Hälften,
      z. B. ½ Urlaub + ½ Krank, den ganzen Tag) — derselbe Halbierungs-Pfad wie
      im Soll (``special_day_target`` ZUERST, dann × 0,5)
    * stundenweise Abwesenheit (Uhrzeiten gesetzt) lässt das Soll stehen — die
      Person kommt an dem Tag noch

    Gilt bewusst auch im festen Monats-Soll-Modus (#377 2b): ``get_range_target``
    lieferte dort für einen Einzeltag den kalendertag-anteiligen Monatswert, nicht
    die für den Wochentag geplanten Stunden.

    Reine Lesefunktion, keine Berechnungswirkung (Saldo/Exporte unberührt).
    """
    if d.weekday() >= 5 or not _within_employment_window(user, d):
        return Decimal('0')
    # EIN Preload fuer Stundenzaehlung und Tagessoll (statt zweier Aufloesungen).
    wh_changes = user_wh_changes(db, user)
    if not tracks_hours_on(db, user, d, wh_changes):  # Teil A: Snapshot des Tages
        return Decimal('0')

    absences = db.query(Absence).filter(
        Absence.user_id == user.id,
        Absence.tenant_id == user.tenant_id,  # F-026 belt-and-suspenders
        Absence.date == d,
    ).all()
    if any(a.start_time is None and a.half_day is not True for a in absences):
        return Decimal('0')
    halves = sum(1 for a in absences if a.half_day is True)
    if halves >= 2:
        return Decimal('0')

    is_holiday = db.query(PublicHoliday.id).filter(
        PublicHoliday.date == d,
        PublicHoliday.tenant_id == user.tenant_id,
    ).first() is not None

    return _day_soll_contribution(
        db, user, d,
        holiday_dates={d} if is_holiday else set(),
        absence_half_map={d: True} if halves == 1 else {},
        wh_changes=wh_changes,
        special_cfg=special_days_service.get_special_day_config(db, user.tenant_id, d.year),
    ).quantize(Decimal('0.01'))


def get_soll_cutoff_date(db: Session, user: User, today: date = None) -> date:
    """#313: last date (inclusive) that counts toward the running Soll/Ist.

    ``today`` counts only once it is a *completed* workday — i.e. a clocked-out
    ``TimeEntry`` exists for today; otherwise the cutoff is *yesterday*. This way
    the running month no longer starts on the 1st with the whole month's Soll as
    a deficit; the balance is built up to the last finished working day.
    """
    if today is None:
        today = today_local()
    has_completed_today = db.query(TimeEntry.id).filter(
        TimeEntry.user_id == user.id,
        TimeEntry.tenant_id == user.tenant_id,  # F-026 belt-and-suspenders
        TimeEntry.date == today,
        TimeEntry.end_time.isnot(None),
    ).first() is not None
    return today if has_completed_today else today - timedelta(days=1)


def future_freizeitausgleich_impact(
    db: Session, user: User, *, cutoff_date: date = None, today: date = None
) -> Decimal:
    """#402: Σ Tages-Soll der bereits FESTSTEHENDEN künftigen Freizeitausgleich-Tage.

    Summiert das Tages-Soll aller OVERTIME-Abwesenheiten ab dem Tag NACH dem
    Saldo-Stichtag (#313) bis zum 31.12. des laufenden Jahres — im Beschäftigungs-
    fenster, ohne Wochenende/Feiertag. Genau um diesen Betrag wird das Über-
    stundenkonto durch die schon geplanten Freizeitausgleich-Tage noch sinken
    (bei OVERTIME bleibt das Soll stehen, das Ist ist 0 → Konto −= Tages-Soll).

    Bewusst **Soll-basiert** (dieselbe Quelle `_day_soll_contribution` wie
    `get_overtime_account`), NICHT das `hours`-Feld — so wird die Projektion im
    Dezember bitgleich zum dann tatsächlich gebuchten Saldo. `> cutoff_date`
    verhindert Doppelzählung mit dem aktuellen (bis-heute-)Saldo.

    Teil A (Task 8): Tage ohne Stundenzählung laut Snapshot tragen 0 bei.
    """
    if today is None:
        today = today_local()
    if cutoff_date is None:
        cutoff_date = get_soll_cutoff_date(db, user, today)
    year_end = date(today.year, 12, 31)
    if cutoff_date >= year_end:
        return Decimal('0')

    dates = [d for (d,) in db.query(Absence.date).filter(
        Absence.user_id == user.id,
        Absence.tenant_id == user.tenant_id,  # F-026 belt-and-suspenders
        Absence.type == AbsenceType.OVERTIME,
        Absence.date > cutoff_date,
        Absence.date <= year_end,
    ).all()]
    if not dates:
        return Decimal('0')
    return sum(
        freizeitausgleich_hours_by_day(db, user, dates).values(), Decimal('0')
    ).quantize(Decimal('0.01'))


def freizeitausgleich_hours_by_day(
    db: Session,
    user: User,
    dates: Iterable[date],
    wh_changes: Optional[List[WorkingHoursChange]] = None,
    year_cache: Optional[dict] = None,
) -> Dict[date, Decimal]:
    """Um wie viele Stunden ein ganzer Tag Überstundenausgleich das Konto senkt, je Tag
    in ``dates`` (auch über mehrere Jahre). Tage ohne Wirkung (Wochenende, Feiertag,
    außerhalb der Beschäftigung, ohne Stundenzählung, ohne Soll) fehlen im Ergebnis.
    Quelle für die Jahresende-Projektion und die Antragsvorschau (#628)."""
    # #377 Baustein 2b — Fix-Soll-Modus. Release-Review 1.16.0: die frühere
    # Begründung („OVERTIME steht in keinem _FIXED_*_TYPES, bewegt das Konto also
    # nicht") war genau verkehrt herum. Dass OVERTIME weder in
    # _FIXED_PAID_CREDIT_TYPES noch in _FIXED_UNPAID_TYPES steht, heißt: es gibt
    # (a) KEINE Ist-Gutschrift über fixed_month_credit und (b) KEINE Soll-Minderung
    # über fixed_month_unpaid_reduction. Das Soll bleibt das volle flache
    # agreed_monthly_hours, das Ist zählt für den Ausgleichstag 0 — der Saldo sinkt
    # also um exakt die GEPLANTEN Stunden des Tages, genau wie im Tages-Modell.
    # Die Projektion war damit ausgerechnet für die Gruppe dunkel, deren Konto nach
    # § 2 Abs. 2 MiLoG binnen 12 Monaten ausgeglichen sein muss.
    #
    # Im Fix-Modus ist die maßgebliche Größe die geplante Tagesarbeitszeit
    # (_fixed_planned_hours), nicht das aus den Wochenstunden abgeleitete Tages-Soll.
    # Teil A (Task 11): der Modus gilt je MONAT laut Monatsvertrag (unten je Tag).
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)  # F-026
    if year_cache is None:
        year_cache = {}
    hours: Dict[date, Decimal] = {}
    for d in sorted(set(dates)):
        if d.weekday() >= 5:  # Wochenende → 0 Soll
            continue
        if not _within_employment_window(user, d):
            continue
        if not tracks_hours_on(db, user, d, wh_changes):  # Teil A: Snapshot des Tages
            continue
        info = _request_year_info(db, user.tenant_id, d.year, year_cache)
        if month_contract(db, user, d.year, d.month, wh_changes).fixed_mode:
            # Fix-Soll: das Monats-Soll ist flach und wird von einem OVERTIME-Tag
            # nicht gemindert; das Ist bekommt für ihn nichts gutgeschrieben. Der
            # Saldo sinkt also um die GEPLANTEN Stunden dieses Tages. An einem
            # Feiertag/freien 24./31.12. ist die geplante Zeit ohnehin nicht zu leisten → 0.
            if is_fixed_mode_holiday(d, info["holidays"], info["special_cfg"]):
                continue
            impact = _fixed_planned_hours(db, user, d, info["special_cfg"], wh_changes=wh_changes)
        else:
            # OVERTIME ist NICHT soll-reduzierend → leere half_map → volles Tages-Soll
            # (nach ``special_day_target``: Sondertag/verkürzter Tag). Exakt der
            # Betrag, um den dieser Tag später den Saldo senkt.
            impact = _day_soll_contribution(
                db, user, d,
                holiday_dates=info["holidays"],
                absence_half_map={},
                wh_changes=wh_changes,
                special_cfg=info["special_cfg"],
            )
        if impact > 0:
            hours[d] = impact
    return hours


def get_range_target(
    db: Session, user: User, start: date, end: date, up_to_date: date = None,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Decimal:
    """Soll hours for an arbitrary inclusive ``[start, end]`` range.

    Same per-day logic as :func:`get_monthly_target` (skip weekends / public
    holidays / soll-reducing absences, respect the employment window #193 and the
    #313 ``up_to_date`` cutoff, apply ``special_day_target`` (Sondertag/verkürzter Tag)), but over a
    range that may cross a month or year boundary. ``get_monthly_target``
    delegates here so there is a single source of truth.

    Absences REDUCE the target (the employee need not work those days), except
    TRAINING/SICK/OVERTIME (credited / Überstundenausgleich — see
    get_monthly_target's original note). The special-day config is fetched per
    year so a range spanning Dec/Jan stays correct.

    Returns 0 for an empty range. Days without hours tracking (``track_hours``
    of the day's snapshot, Teil A) contribute 0 through
    :func:`get_daily_target_for_date`.

    Auf 0,01 gerundet (Anzeige). Summen über mehrere Monate (Konto, Verlauf,
    Jahressaldo) nehmen :func:`_range_target` mit ``exact=True``.
    """
    return _range_target(db, user, start, end, up_to_date, wh_changes, exact=False)


def _range_target(
    db: Session, user: User, start: date, end: date, up_to_date: Optional[date],
    wh_changes: Optional[List[WorkingHoursChange]], *, exact: bool,
) -> Decimal:
    """Rechnung hinter :func:`get_range_target`. ``exact=True`` liefert den
    ungerundeten Wert (Konto/Verlauf/Jahressaldo, #592: gerundet wird nur die
    Anzeige), ``exact=False`` den angezeigten Wert auf 0,01."""
    if end < start:
        return Decimal('0')

    # Preload the user's WorkingHoursChange rows ONCE and resolve the per-day
    # weekly hours in memory (avoids one SELECT per day — N+1 — for a multi-day
    # range; mirrors get_overtime_account). F-026: tenant-scoped.
    # Teil A (Task 12): ein übergebener Preload (users-overview) wird genutzt.
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)
    # Wer an keinem Tag Stunden zaehlt, bekommt wie vor Teil A das blanke
    # ``Decimal('0')`` (nicht ``0.00`` — Bitgleichheit der Rohwerte, F900).
    if not _ever_tracks_hours(db, user, wh_changes):
        return Decimal('0')

    # #377 Baustein 2b: fester Monats-Soll-Modus — statt der Per-Tag-Summe die
    # (pro-rata + unpaid-geminderten) festen Monats-Solls über die Range summieren.
    # Teil A (Task 11): der Modus gilt je MONAT laut Monatsvertrag; ein Bereich
    # über einen Moduswechsel rechnet jeden Monat in seinem eigenen Modus.
    fixed_months = {ym for ym in _months_between(start, end)
                    if month_contract(db, user, ym[0], ym[1], wh_changes).fixed_mode}
    if not fixed_months:
        total = _range_target_by_day(db, user, start, end, up_to_date, wh_changes)
        return total if exact else total.quantize(Decimal('0.01'))

    total_fixed = Decimal('0')
    for y, m in _months_between(start, end):
        first = date(y, m, 1)
        last = date(y, m, monthrange(y, m)[1])
        month_start = max(first, start)
        month_end = min(last, end if up_to_date is None else min(end, up_to_date))
        if month_end < month_start:
            continue
        if (y, m) not in fixed_months:
            total_fixed += _range_target_by_day(db, user, month_start, month_end, None, wh_changes)
            continue
        # Audit 2026-12 (R1-B2-02/-04): die Scheibe ist die Differenz zweier
        # aufgelaufener Monatswerte, S(Scheibenende) − S(Tag vor Scheibenbeginn)
        # (:func:`_fixed_month_cumulative_series`). Teleskopsumme: alle Scheiben
        # eines Monats ergeben genau den Monat — auch mit Stichtag und gleich,
        # wie der Monat zerlegt wird (Wochen, Tage). Bis 1.28.2 klemmte L4 je
        # Scheibe auf 0, Σ Wochen lag dann über dem Monat (60 h vereinbart, eine
        # Woche unbezahlt: Monat 40, Σ Wochen 46). Für die Anzeige werden die
        # AUFGELAUFENEN Werte gerundet, nicht die Scheibe — so bleibt Σ der
        # angezeigten Wochen = angezeigter Monat (vorher 39,98 gegen 40,00).
        horizon = last if up_to_date is None else min(last, up_to_date)
        series = _fixed_month_cumulative_series(db, user, y, m, horizon, wh_changes)
        upper = series[month_end.day]
        lower = series[month_start.day - 1]
        if exact:
            total_fixed += upper - lower
        else:
            total_fixed += upper.quantize(Decimal('0.01')) - lower.quantize(Decimal('0.01'))
    return total_fixed if exact else total_fixed.quantize(Decimal('0.01'))


def _fixed_month_cumulative_series(
    db: Session, user: User, y: int, m: int, horizon: date,
    wh_changes: List[WorkingHoursChange],
) -> List[Decimal]:
    """#377 2b: aufgelaufenes festes Monats-Soll je Tag, ungerundet —
    ``series[k]`` = Soll vom Monatsersten bis einschließlich Tag ``k``
    (``series[0]`` = 0), für ``k`` bis ``horizon`` (Monatsende bzw. Stichtag).

    Roh S(k) = agreed × Fenstertage(1..k) ÷ Fenstertage des Monats − Planstunden
    der unbezahlten Fehltage (OTHER) bis k. Ziel und Minderung haben
    unterschiedliche Basen (Kalendertage gegen Planstunden), deshalb kann S
    zwischendurch fallen. Verwendet wird ``min(S(j) für k ≤ j ≤ horizon)``, nie
    unter 0 (L4, Audit 2026-07-31: mehr als das Soll kann eine unbezahlte
    Freistellung nie streichen):

    * nicht fallend → jede Scheibe ≥ 0 (ein ganzer Monat unbezahlt frei hat in
      jeder Woche 0),
    * ``series[horizon]`` = S(horizon) = das Monats-Soll (bis zum Stichtag),
    * Σ Scheiben = Monat für jede Zerlegung (Teleskopsumme, R1-B2-02).

    Die Minderung, die eine Woche über ihren Kalendertag-Anteil hinaus trägt,
    geht damit zulasten der Tage davor im selben Monat."""
    first = date(y, m, 1)
    mt = fixed_monthly_target(db, user, y, m, wh_changes)
    days = monthrange(y, m)[1]
    in_window = [_within_employment_window(user, date(y, m, dd)) for dd in range(1, days + 1)]
    win_days = sum(in_window)
    reduction = _fixed_month_absence_hours_by_day(
        db, user, y, m, _FIXED_UNPAID_TYPES, horizon, include_holidays=False,
        from_date=first, wh_changes=wh_changes,
    ) if month_contract(db, user, y, m, wh_changes).use_fixed_monthly_target else {}
    raw: List[Decimal] = [Decimal('0')]
    in_days = 0
    reduced = Decimal('0')
    for k in range(1, horizon.day + 1):
        in_days += 1 if in_window[k - 1] else 0
        reduced += reduction.get(date(y, m, k), Decimal('0'))
        target = mt if (win_days == 0 or in_days >= win_days) else mt * Decimal(in_days) / Decimal(win_days)
        raw.append(max(Decimal('0'), target - reduced))
    # Laufendes Minimum von hinten: nicht fallend, Endwert unverändert.
    for k in range(horizon.day - 1, -1, -1):
        if raw[k + 1] < raw[k]:
            raw[k] = raw[k + 1]
    return raw


def _range_target_by_day(
    db: Session, user: User, start: date, end: date, up_to_date: Optional[date],
    wh_changes: List[WorkingHoursChange], *, ignore_vacation: bool = False,
) -> Decimal:
    """Tagesrechnung des Solls über ``[start, end]`` (ungerundet) — der Pfad
    ohne festes Monats-Soll von :func:`get_range_target`. ``ignore_vacation``
    lässt Urlaub außer Acht (:func:`get_gross_monthly_target`)."""
    # F-033: sargable date range.
    holidays = db.query(PublicHoliday).filter(
        date_in_range(PublicHoliday.date, start, end),
        PublicHoliday.tenant_id == user.tenant_id,
    ).all()
    holiday_dates = {h.date for h in holidays}

    absences = db.query(Absence).filter(
        Absence.user_id == user.id,
        Absence.tenant_id == user.tenant_id,  # F-026 belt-and-suspenders
        date_in_range(Absence.date, start, end),
        Absence.type.notin_([AbsenceType.TRAINING, AbsenceType.SICK, AbsenceType.OVERTIME]),
    ).all()
    if ignore_vacation:
        absences = [a for a in absences if a.type != AbsenceType.VACATION]
    # Fix #1: half-day-aware map (full day → skip, half day → halve Soll).
    absence_half_map = _soll_reducing_absence_half_map(absences)
    # F1 (1.18.0): erfasste Arbeitszeit auf Ganztags-Abwesenheitstagen (nur dann
    # eine Query) — die Abwesenheit darf nur den nicht gearbeiteten Teil streichen.
    worked_map = worked_hours_map(db, user, absence_half_map)

    # #146: special-day config can differ per year (a week may cross Dec/Jan).
    _special_cfg_cache: dict = {}

    def _special_cfg(yr: int) -> dict:
        if yr not in _special_cfg_cache:
            _special_cfg_cache[yr] = special_days_service.get_special_day_config(
                db, user.tenant_id, yr
            )
        return _special_cfg_cache[yr]

    total = Decimal('0')
    d = start
    while d <= end:
        # Skip weekends
        if d.weekday() >= 5:  # Saturday or Sunday
            d += timedelta(days=1)
            continue
        # #313: only count up to the running cutoff (e.g. last finished workday)
        if up_to_date is not None and d > up_to_date:
            d += timedelta(days=1)
            continue
        # #193: skip days outside the employment window (before entry / after exit)
        if not _within_employment_window(user, d):
            d += timedelta(days=1)
            continue

        # Fix #1: holidays / soll-reducing absences (full vs. half day) + the
        # special_day_target rule (Sondertag/verkürzter Tag) live in the shared per-day helper so all four Soll
        # loops behave identically (full-day absence → 0; half-day → 0,5×Soll).
        total += _day_soll_contribution(
            db, user, d,
            holiday_dates=holiday_dates,
            absence_half_map=absence_half_map,
            wh_changes=wh_changes,
            special_cfg=_special_cfg(d.year),
            worked_map=worked_map,
        )
        d += timedelta(days=1)

    return total


def get_range_actual(
    db: Session, user: User, start: date, end: date, up_to_date: date = None,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Decimal:
    """Ist hours worked in an arbitrary inclusive ``[start, end]`` range.

    Sum of TimeEntry net_hours + credited TRAINING/SICK hours, both windowed by
    the employment window (#195) and the optional ``up_to_date`` cutoff.
    ``get_monthly_actual`` delegates here.

    Auf 0,01 gerundet (Anzeige); ungerundet über :func:`_range_actual`.
    """
    return _range_actual(db, user, start, end, up_to_date, wh_changes, exact=False)


def _range_actual(
    db: Session, user: User, start: date, end: date, up_to_date: Optional[date] = None,
    wh_changes: Optional[List[WorkingHoursChange]] = None, *, exact: bool,
) -> Decimal:
    """Rechnung hinter :func:`get_range_actual`; ``exact=True`` ungerundet."""
    if end < start:
        return Decimal('0')

    if wh_changes is None:  # Teil A (Task 12): Preload nutzen, sonst einmal laden
        wh_changes = user_wh_changes(db, user)
    # F001: Ist zaehlt nur an Tagen MIT Stundenzaehlung (Snapshot des Tages) —
    # dieselbe Regel wie Konto/Verlauf/YTD, sonst Saldo +Ist gegen Soll 0.
    # Wer nie Stunden zaehlt, hat kein Ist (R1-B3-01) — ohne Abfragen.
    track_values = _track_hours_values(db, user, wh_changes)
    if True not in track_values:
        return Decimal('0.00')
    tracked_on = _tracked_day_predicate(db, user, wh_changes, track_values)

    # F-033: sargable date range. The Python-level Decimal sum is kept because
    # the SQL @expression for net_hours relies on Postgres EXTRACT(EPOCH ...)
    # semantics that do not port to the SQLite test suite.
    entries = db.query(TimeEntry).filter(
        TimeEntry.tenant_id == user.tenant_id,  # F-026
        TimeEntry.user_id == user.id,
        date_in_range(TimeEntry.date, start, end),
    ).all()
    # #195: only count Ist within the employment window — symmetric to the Soll
    # guard. A TimeEntry before first_work_day / after last_work_day must
    # contribute neither Soll nor Ist, otherwise the balance shows phantom overtime.
    total = sum((entry.net_hours for entry in entries
                 if _within_employment_window(user, entry.date)
                 and (up_to_date is None or entry.date <= up_to_date)
                 and tracked_on(entry.date)), start=Decimal('0'))

    # Training and sick hours count as actual worked hours (außer Haus / §3 EntgFG).
    credited_hours = _range_credited_hours(db, user, start, end, up_to_date, wh_changes, tracked_on)

    # #377 Baustein 2b: fester Monats-Soll-Modus — Feiertage/VACATION/PAID_LEAVE
    # auf geplanten Tagen schreiben dem Ist die geplanten Stunden gut (statt
    # Ist=0 auf einem bezahlten Fehltag). Monatsweise, da fixed_month_credit
    # monatsweise arbeitet; from_date=month_start hält es range-genau (mirror
    # von get_range_target — eine Gutschrift in Woche A darf nicht in eine
    # Abfrage für Woche B desselben Monats durchsickern).
    # Teil A (Task 11): der Modus gilt je MONAT laut Monatsvertrag.
    fixed_credit = Decimal('0')
    for y, m in _months_between(start, end):
        if not month_contract(db, user, y, m, wh_changes).fixed_mode:
            continue
        first = date(y, m, 1)
        last = date(y, m, monthrange(y, m)[1])
        month_start = max(first, start)
        month_end = min(last, end if up_to_date is None else min(end, up_to_date))
        if month_end >= month_start:
            fixed_credit += fixed_month_credit(db, user, y, m, from_date=month_start, up_to_date=month_end,
                                               wh_changes=wh_changes)

    result = Decimal(str(total)) + credited_hours + fixed_credit
    return result if exact else result.quantize(Decimal('0.01'))


def _range_credited_hours(
    db: Session, user: User, start: date, end: date, up_to_date: Optional[date],
    wh_changes: List[WorkingHoursChange], tracked_on,
    types: tuple = (AbsenceType.TRAINING, AbsenceType.SICK),
) -> Decimal:
    """Ist-Gutschrift der Abwesenheiten ``types`` in ``[start, end]`` (ungerundet):
    nur im Beschäftigungsfenster, bis zum Stichtag und an Tagen mit
    Stundenzählung (``tracked_on``)."""
    credited_absences = db.query(Absence).filter(
        Absence.user_id == user.id,
        Absence.tenant_id == user.tenant_id,  # F-026 belt-and-suspenders
        Absence.type.in_(types),
        date_in_range(Absence.date, start, end),
    ).all()
    # Audit 2026-07-31 (Fund K): die Gutschrift folgt der Soll-Struktur des Tages
    # — Wochenende/Feiertag 0, Sondertag/verkürzter Tag über ``special_day_target``.
    # Siehe :func:`credit_day_weight`. Ohne solche Abwesenheit im Zeitraum ist der
    # Kontext leer und es entsteht keine zusaetzliche Query.
    credit_holidays, credit_cfgs = _credited_day_context(db, user, credited_absences)
    return sum((_weighted_credit(a.hours,
                                 _credit_weight(db, user, a.date, credit_holidays,
                                                credit_cfgs.get(a.date.year),
                                                wh_changes=wh_changes))
                for a in credited_absences
                if _within_employment_window(user, a.date)
                and (up_to_date is None or a.date <= up_to_date)
                and tracked_on(a.date)), Decimal('0'))


def get_monthly_target(
    db: Session, user: User, year: int, month: int, up_to_date: date = None,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Decimal:
    """
    Calculate monthly target hours (thin wrapper over :func:`get_range_target`).

    For each weekday (Mon-Fri) in the month: skip public holidays + soll-reducing
    absences, add the daily target (based on the weekly hours valid for that date,
    so a mid-month WorkingHoursChange is handled correctly). Absences REDUCE the
    target. Returns 0 if track_hours is False.
    """
    _, last_day = monthrange(year, month)
    return get_range_target(
        db, user, date(year, month, 1), date(year, month, last_day), up_to_date=up_to_date,
        wh_changes=wh_changes,
    )


def get_monthly_actual(
    db: Session, user: User, year: int, month: int, up_to_date: date = None,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Decimal:
    """
    Calculate actual hours worked in a month (thin wrapper over
    :func:`get_range_actual`). Sum of TimeEntry net_hours + credited
    TRAINING/SICK hours (§3 EntgFG / Fortbildung außer Haus).
    """
    _, last_day = monthrange(year, month)
    return get_range_actual(
        db, user, date(year, month, 1), date(year, month, last_day), up_to_date=up_to_date,
        wh_changes=wh_changes,
    )


def _monthly_exact(
    db: Session, user: User, year: int, month: int, up_to_date: Optional[date],
    wh_changes: Optional[List[WorkingHoursChange]],
) -> tuple:
    """(Soll, Ist) eines Monats UNGERUNDET — für die Fix-Modus-Zweige von Konto,
    Verlauf und Jahressaldo (R1-B1-07): summiert wird wie im Normalmodus über
    ungerundete Monatswerte, gerundet erst das Ergebnis. Gerundet entsprechen
    die Werte genau :func:`get_monthly_target`/:func:`get_monthly_actual`."""
    first = date(year, month, 1)
    last = date(year, month, monthrange(year, month)[1])
    return (_range_target(db, user, first, last, up_to_date, wh_changes, exact=True),
            _range_actual(db, user, first, last, up_to_date, wh_changes, exact=True))


def get_gross_monthly_target(
    db: Session, user: User, year: int, month: int,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Decimal:
    """Monats-Soll VOR Abzug des Urlaubs — sonst wie :func:`get_monthly_target`
    (Sonstiges und bezahlte Freistellung sind also schon abgezogen). Im festen
    Monats-Soll senkt Urlaub das Soll nicht, dort sind beide Werte gleich.

    Nur für den Jahresreport „Classic“ (:func:`classic_month_figures`), der den
    Urlaub in einer eigenen Zeile abzieht.
    """
    if wh_changes is None:  # #431: EIN Preload für die Monatsschleife
        wh_changes = user_wh_changes(db, user)
    # Nie Stunden gezählt → ``Decimal('0')`` wie vor Teil A (F900).
    if not _ever_tracks_hours(db, user, wh_changes):
        return Decimal('0')
    if month_contract(db, user, year, month, wh_changes).fixed_mode:
        return get_monthly_target(db, user, year, month, wh_changes=wh_changes)
    return _range_target_by_day(
        db, user, date(year, month, 1), month_end(year, month), None, wh_changes, ignore_vacation=True,
    ).quantize(Decimal('0.01'))


class ClassicMonth(NamedTuple):
    """Ein Monat des Jahresreports „Classic“ (Excel). Es gilt immer
    ``(worked − (gross_target − sick_hours − vacation_hours))`` =
    :func:`get_monthly_balance`."""

    gross_target: Decimal    # Soll vor Abzug von Krank und Urlaub
    sick_hours: Decimal      # Krank, mit dem Soll des Tages gewichtet
    vacation_hours: Decimal  # was der Urlaub vom Soll nimmt (fest: dem Ist gutschreibt)
    worked: Decimal          # gearbeitet + Gutschriften außer Krank und Urlaub


def classic_month_figures(
    db: Session, user: User, year: int, month: int,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> ClassicMonth:
    """Soll und Ist des Monatsberichts, umsortiert in das Schema „Soll − Krank −
    Urlaub = aktuelle Sollstunden; erbrachte Stunden − aktuelle Sollstunden =
    Saldo“.

    Keine zweite Saldorechnung: Ausgangspunkt sind :func:`get_monthly_target` und
    :func:`get_monthly_actual`. Krank steht dort als Gutschrift im Ist, Urlaub
    fehlt im Soll (bzw. steht beim festen Monats-Soll als Gutschrift im Ist) —
    beide wandern hier mit genau diesem Betrag in ihre Abzugszeile. Damit gelten
    Tagesgewicht am 24./31.12., Feiertage, Beschäftigungsfenster und
    Stundenzählung von selbst.
    """
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)
    target = get_monthly_target(db, user, year, month, wh_changes=wh_changes)
    actual = get_monthly_actual(db, user, year, month, wh_changes=wh_changes)
    first, last = date(year, month, 1), month_end(year, month)

    gross = get_gross_monthly_target(db, user, year, month, wh_changes=wh_changes)
    vacation = gross - target
    if month_contract(db, user, year, month, wh_changes).fixed_mode:
        # Anteil des Urlaubs an fixed_month_credit; der Rest (Feiertage, bezahlte
        # Freistellung) bleibt als Gutschrift im Ist.
        without_vacation = _fixed_month_absence_hours(
            db, user, year, month, _FIXED_PAID_CREDIT_TYPES - {AbsenceType.VACATION},
            None, include_holidays=True, wh_changes=wh_changes)
        vacation = (fixed_month_credit(db, user, year, month, wh_changes=wh_changes)
                    - without_vacation).quantize(Decimal('0.01'))
        actual -= vacation

    sick = _range_credited_hours(
        db, user, first, last, None, wh_changes, _tracked_day_predicate(db, user, wh_changes),
        types=(AbsenceType.SICK,)).quantize(Decimal('0.01'))
    return ClassicMonth(gross, sick, vacation, actual - sick)


def month_end(year: int, month: int) -> date:
    return date(year, month, monthrange(year, month)[1])


def payout_hours_by_month(db: Session, user: User, cutoff_date: date = None) -> Dict[tuple, Decimal]:
    """Ausgezahlte Stunden je Monat (``OvertimePayout``, ungerundet). Mit Stichtag
    zählen nur Auszahlungen mit ``booked_on`` ≤ Stichtag.

    Konto, Verlauf und Jahressaldo ziehen sie ab; Ist, Soll und Monatssaldo kennen
    sie nie. Auswahl und Umrechnung stehen allein in :func:`_payouts_by_month`."""
    return _payouts_by_month(_payout_rows(db, user), cutoff_date)


def _payouts_by_month(rows: list, cutoff_date: date = None) -> Dict[tuple, Decimal]:
    """EINZIGE Regel, welche Auszahlung wann mit wie vielen Stunden zählt (für
    Aufrufer mit geladenen Zeilen und mehreren Stichtagen)."""
    return {
        (p.year, p.month): Decimal(p.minutes) / 60
        for p in rows
        if cutoff_date is None or p.booked_on <= cutoff_date
    }


def _payout_rows(db: Session, user: User) -> list:
    return db.query(OvertimePayout).filter(
        OvertimePayout.tenant_id == user.tenant_id,  # F-026
        OvertimePayout.user_id == user.id,
    ).all()


def payout_hours(db: Session, user: User, year: int, month: int = None, cutoff_date: date = None) -> Decimal:
    """Ausgezahlte Stunden eines Monats bzw. (``month=None``) eines Jahres."""
    return sum((h for (y, m), h in payout_hours_by_month(db, user, cutoff_date).items()
                if y == year and (month is None or m == month)), start=Decimal('0'))


def get_monthly_balance(
    db: Session, user: User, year: int, month: int, up_to_date: date = None
) -> Decimal:
    """
    Calculate monthly balance (Actual - Target).

    Args:
        db: Database session
        user: User object
        year: Year
        month: Month (1-12)

    Returns:
        Monthly balance as Decimal (positive = overtime, negative = deficit)
    """
    target = get_monthly_target(db, user, year, month, up_to_date=up_to_date)
    actual = get_monthly_actual(db, user, year, month, up_to_date=up_to_date)

    balance = actual - target

    return balance.quantize(Decimal('0.01'))


def get_overtime_account(
    db: Session, user: User, up_to_year: int, up_to_month: int, cutoff_date: date = None
) -> Decimal:
    """
    Calculate cumulative overtime account up to specified month.

    If a YearCarryover exists, uses it as the starting balance and only
    iterates months from that year forward (avoids double-counting).
    Otherwise falls back to calculating from the first time entry.

    Dünner Wrapper über :func:`get_overtime_accounts` mit genau einem Punkt —
    eine Rechnung für Einzel- und Mehrfachabfrage.

    Args:
        db: Database session
        user: User object
        up_to_year: Year to calculate up to (inclusive)
        up_to_month: Month to calculate up to (inclusive)

    Returns:
        Cumulative overtime as Decimal
    """
    return get_overtime_accounts(db, user, [(up_to_year, up_to_month, cutoff_date)])[0]


def get_overtime_accounts(
    db: Session, user: User, points: List[tuple]
) -> List[Decimal]:
    """Überstundenkonto für mehrere Punkte ``(up_to_year, up_to_month, cutoff_date)``
    in EINER Rechnung — je Punkt exakt der Wert von :func:`get_overtime_account`.

    Ultrareview (Performance): die Wochenübersicht (#500) brauchte das Konto für
    bis zu 53 Wochen und rechnete es je Woche komplett neu. Hier werden die
    Daten einmal geladen (vom frühesten Start bis zum spätesten Monatsende) und
    das Delta (Ist − Soll) je Monat einmal je *wirksamem* Stichtag gerechnet:
    ein Stichtag am oder nach dem Monatsende wirkt in diesem Monat wie kein
    Stichtag (alle Tage ≤ Stichtag), daher teilen sich alle Punkte mit späterem
    Stichtag die volle Monatsrechnung. Je Punkt werden die Deltas in derselben
    Reihenfolge wie bisher auf den Startwert addiert — byte-identisch.

    Der Startpunkt (jüngster YearCarryover ≤ up_to_year, sonst Monat des ersten
    Zeiteintrags) wird je Punkt bestimmt.

    Teil A (Task 8): Stundenzählung je TAG laut Snapshot — an Tagen ohne
    Stundenzählung ist das Soll 0 (zentraler Schalter in
    :func:`get_daily_target_for_date`), Zeiteinträge und die Gutschrift
    Krank/Fortbildung zählen dort 0. Wer nie Stunden zählt, bekommt wie bisher 0.
    """
    if not points:
        return []
    # All working-hours changes for this user (pre-loaded for the hot loop).
    # F-027: routed through get_weekly_hours_for_date() with in-memory path
    # to satisfy the CLAUDE.md invariant "never read user.weekly_hours
    # directly" without paying the per-day DB-query cost.
    wh_changes = user_wh_changes(db, user)
    track_values = _track_hours_values(db, user, wh_changes)
    if True not in track_values:  # nie Stunden gezählt
        return [Decimal('0.00') for _ in points]
    tracked_on = _tracked_day_predicate(db, user, wh_changes, track_values)

    # --- determine starting point per point ---
    # The most recent carryover at or before up_to_year (one query for all points).
    carryovers = db.query(YearCarryover).filter(
        YearCarryover.tenant_id == user.tenant_id,  # F-026
        YearCarryover.user_id == user.id,
        YearCarryover.year <= max(p[0] for p in points),
    ).order_by(YearCarryover.year.desc()).all()

    first_entry = None
    first_entry_loaded = False

    starts: List[Optional[tuple]] = []  # (start_year, start_month, initial_balance) or None → 0.00
    for (up_to_year, _up_to_month, _cutoff) in points:
        latest_carryover = next((c for c in carryovers if c.year <= up_to_year), None)
        if latest_carryover:
            # Start from Jan of the carryover year with the carryover value
            starts.append((latest_carryover.year, 1, Decimal(str(latest_carryover.overtime_hours))))
            continue
        # No carryover: start from first time entry
        if not first_entry_loaded:
            first_entry = db.query(TimeEntry).filter(
                TimeEntry.tenant_id == user.tenant_id,  # F-026
                TimeEntry.user_id == user.id
            ).order_by(TimeEntry.date).first()
            first_entry_loaded = True
        if not first_entry:
            starts.append(None)
            continue
        starts.append((first_entry.date.year, first_entry.date.month, Decimal('0.00')))

    live = [s for s in starts if s is not None]
    if not live:
        return [Decimal('0.00') for _ in points]

    start_date = min(date(s[0], s[1], 1) for s in live)
    up_to_date = max(
        date(p[0], p[1], monthrange(p[0], p[1])[1])
        for p, s in zip(points, starts) if s is not None
    )

    # --- single-pass bulk fetches ---
    # All time entries in range (grouped by month in memory; the #313 cutoff
    # is applied per month in _month_delta, because points differ in cutoff).
    entries = db.query(TimeEntry).filter(
        TimeEntry.tenant_id == user.tenant_id,  # F-026
        TimeEntry.user_id == user.id,
        TimeEntry.date >= start_date,
        TimeEntry.date <= up_to_date,
    ).all()
    # #195: skip Ist outside the employment window (symmetric to the Soll guard
    # in the month loop below) so out-of-window entries don't create phantom
    # overtime.
    entries_by_month: Dict[tuple, list] = {}
    for e in entries:
        if not _within_employment_window(user, e.date):
            continue
        if not tracked_on(e.date):  # Teil A: ohne Stundenzählung kein Ist
            continue
        entries_by_month.setdefault((e.date.year, e.date.month), []).append(e)

    # All public holidays in range
    # Audit 2026-07-31 (Fund K): VOR die Gutschrift-Schleife gezogen — die
    # braucht das Set jetzt ebenfalls (credit_day_weight), nicht mehr nur die
    # Soll-Schleife weiter unten.
    holidays = db.query(PublicHoliday).filter(
        PublicHoliday.date >= start_date,
        PublicHoliday.date <= up_to_date,
        PublicHoliday.tenant_id == user.tenant_id,
    ).all()
    holiday_dates: set[date] = {h.date for h in holidays}

    # #146: special-day configs are per-year; cache them across the month loop
    # so a multi-year overtime calculation issues one settings query per year.
    # Audit 2026-07-31 (Fund K): ebenfalls vorgezogen, aus demselben Grund.
    special_day_configs: Dict[int, dict] = {}

    def _special_day_config(yr: int) -> dict:
        cfg = special_day_configs.get(yr)
        if cfg is None:
            cfg = special_days_service.get_special_day_config(db, user.tenant_id, yr)
            special_day_configs[yr] = cfg
        return cfg

    # Training and sick hours count as actual worked hours (§3 EntgFG)
    credited_absences = db.query(Absence).filter(
        Absence.user_id == user.id,
        Absence.tenant_id == user.tenant_id,  # F-026 belt-and-suspenders
        Absence.date >= start_date,
        Absence.date <= up_to_date,
        Absence.type.in_([AbsenceType.TRAINING, AbsenceType.SICK]),
    ).all()
    credited_by_month: Dict[tuple, list] = {}
    for ca in credited_absences:
        if not _within_employment_window(user, ca.date):
            continue
        if not tracked_on(ca.date):  # Teil A: ohne Stundenzählung keine Gutschrift
            continue
        credited_by_month.setdefault((ca.date.year, ca.date.month), []).append(ca)

    # All absences in range (exclude TRAINING, SICK, OVERTIME — same rule as
    # get_monthly_target). VACATION/OTHER/PAID_LEAVE reduce the target and are
    # therefore balance-neutral (target drops, actual unaffected). PAID_LEAVE
    # (#145) is intentionally treated exactly like OTHER here.
    absences = db.query(Absence).filter(
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.user_id == user.id,
        Absence.date >= start_date,
        Absence.date <= up_to_date,
        Absence.type.notin_([AbsenceType.TRAINING, AbsenceType.SICK, AbsenceType.OVERTIME]),
    ).all()
    # Fix #1: half-day-aware map (full day → skip, half day → halve Soll).
    absence_half_map: Dict[date, bool] = _soll_reducing_absence_half_map(absences)
    # F1 (1.18.0): siehe worked_hours_map — Ganztags-Abwesenheit auf einem Tag mit
    # erfasster Arbeitszeit streicht nur den nicht gearbeiteten Teil des Solls.
    worked_map = worked_hours_map(db, user, absence_half_map)

    month_deltas: Dict[tuple, Decimal] = {}

    def _month_delta(current_year: int, current_month: int, cutoff_date: Optional[date]) -> Decimal:
        _, last_day = monthrange(current_year, current_month)
        # Ein Stichtag am/nach dem Monatsende lässt jeden Tag des Monats zu —
        # identisch zu „kein Stichtag" (auch im Fix-Modus: get_range_* clampen
        # auf min(Monatsende, Stichtag)). Gemeinsamer Cache-Schlüssel.
        if cutoff_date is not None and cutoff_date >= date(current_year, current_month, last_day):
            cutoff_date = None
        cache_key = (current_year, current_month, cutoff_date)
        cached = month_deltas.get(cache_key)
        if cached is not None:
            return cached

        # #377 Baustein 2b: fest-Monats-Soll-Modus — statt die per-Tag-Summe
        # unten neu zu rekonstruieren (Risiko, die SICK/TRAINING-Gutschrift +
        # den unbezahlt-Abzug/Fix-Credit zu vergessen/zu duplizieren), an die
        # bereits modus-korrekten Wrapper (Tasks 3+4) delegieren — Single
        # Source of Truth. `cutoff_date` (#313, "bis heute") ist derselbe Wert,
        # den der nicht-modus-Pfad unten pro Tag gegen `d` prüft; get_range_target/
        # get_range_actual clampen intern selbst gegen das jeweilige Monatsende
        # (`min(end, up_to_date)`), daher hier unverändert durchreichen — NICHT
        # die oben berechnete `up_to_date` (= spätestes Monatsende der Punkte,
        # nur für den Bulk-Fetch-Query-Bound gedacht).
        # Teil A (Task 11): Modus je Monat laut Monatsvertrag, nicht je Person.
        if month_contract(db, user, current_year, current_month, wh_changes).fixed_mode:
            # R1-B1-07: ungerundete Monatswerte, gerundet wird nur das Konto.
            monthly_target, monthly_actual = _monthly_exact(
                db, user, current_year, current_month, cutoff_date, wh_changes)
            delta = monthly_actual - monthly_target
            month_deltas[cache_key] = delta
            return delta

        key = (current_year, current_month)
        # Ist: Zeiteinträge, dann Gutschrift Krank/Fortbildung (Reihenfolge wie bisher).
        monthly_actual = Decimal('0')
        for e in entries_by_month.get(key, ()):
            if cutoff_date is not None and e.date > cutoff_date:  # #313
                continue
            monthly_actual = monthly_actual + Decimal(str(e.net_hours))
        for ca in credited_by_month.get(key, ()):
            if cutoff_date is not None and ca.date > cutoff_date:  # #313
                continue
            # Audit 2026-07-31 (Fund K): die Gutschrift folgt der Soll-Struktur des
            # Tages (Wochenende/Feiertag 0, Sondertag/verkürzter Tag über
            # ``special_day_target``).
            weight = _credit_weight(db, user, ca.date, holiday_dates,
                                    _special_day_config(ca.date.year), wh_changes=wh_changes)
            if weight <= 0:
                continue
            monthly_actual = monthly_actual + _weighted_credit(ca.hours, weight)

        # Monthly target (mirrors get_monthly_target logic)
        cfg = _special_day_config(current_year)
        monthly_target = Decimal('0')
        for day in range(1, last_day + 1):
            d = date(current_year, current_month, day)
            if d.weekday() >= 5:
                continue
            # #313: only count Soll up to the running cutoff (last finished workday)
            if cutoff_date is not None and d > cutoff_date:
                continue
            # #193: skip days outside the employment window (before entry / after exit)
            if not _within_employment_window(user, d):
                continue
            # Fix #1: shared per-day helper (full-day absence → 0; half-day →
            # 0,5×Soll; holiday → 0; ``special_day_target`` (Sondertag/verkürzter Tag) applied first).
            monthly_target += _day_soll_contribution(
                db, user, d,
                holiday_dates=holiday_dates,
                absence_half_map=absence_half_map,
                wh_changes=wh_changes,
                special_cfg=cfg,
                worked_map=worked_map,
            )

        delta = monthly_actual - monthly_target
        month_deltas[cache_key] = delta
        return delta

    payouts = _payout_rows(db, user)

    # --- iterate months per point and compute balance in memory ---
    results: List[Decimal] = []
    for (up_to_year, up_to_month, cutoff_date), start in zip(points, starts):
        if start is None:
            results.append(Decimal('0.00'))
            continue
        current_year, current_month, total_balance = start
        paid = _payouts_by_month(payouts, cutoff_date)
        while (current_year < up_to_year) or (current_year == up_to_year and current_month <= up_to_month):
            total_balance += _month_delta(current_year, current_month, cutoff_date)
            total_balance -= paid.get((current_year, current_month), Decimal('0'))
            if current_month == 12:
                current_month = 1
                current_year += 1
            else:
                current_month += 1
        results.append(total_balance.quantize(Decimal('0.01')))
    return results


class WeekSummary(NamedTuple):
    """Soll/Ist/Saldo einer ISO-Woche (Mo–So) + Überstundenkonto zum Wochenende.

    Aus :func:`get_week_summary`; ``ot_cutoff`` ist der letzte Tag, bis zu dem
    das Konto gerechnet wurde (Wochenende bzw. der #313-Stichtag in der
    laufenden Woche) — der Admin-Wochenbericht braucht ihn als Grenze der
    #402-Jahresende-Projektion.
    """
    week_start: date
    week_end: date
    target: Decimal
    actual: Decimal
    balance: Decimal
    cumulative: Decimal
    ot_cutoff: date
    paid_out: Decimal = Decimal('0')  # in DIESER Woche vom Konto abgezogene Auszahlungen


def get_week_summary(
    db: Session, user: User, any_day: date, cutoff: Optional[date] = None
) -> WeekSummary:
    """#329/#500: DIE eine Wochenrechnung — Admin-Wochenbericht
    (``/admin/reports/weekly``) UND Wochenübersicht des Mitarbeiter-Dashboards
    (``/dashboard/weekly-overview``) rufen sie, damit beide Flächen für dieselbe
    Woche dieselben Zahlen zeigen.

    ``any_day`` wird auf den Montag seiner ISO-Woche normalisiert (die Woche darf
    eine Monats-/Jahresgrenze überschreiten). ``cutoff`` ist der #313-Stichtag
    („bis heute") oder ``None`` für die volle Woche. Soll/Ist über
    :func:`get_range_target` / :func:`get_range_actual` (damit auch der feste
    Monats-Soll-Modus #377 und die Gutschrift-Regeln mitkommen), das Konto über
    :func:`get_overtime_account` zum Wochenende bzw. zum Stichtag.
    """
    return get_week_summaries(db, user, [any_day], cutoff)[0]


def _carryover_contains_payouts(db: Session, user: User, year: int) -> bool:
    """Ist das Konto am 01.01. ``year`` um die Auszahlungen des Vorjahres gesunken?

    Mit Übertrag für ``year`` beginnt das Konto dort neu; eine danach eingetragene
    Auszahlung fürs Vorjahr wirkt erst, wenn er erneuert ist (BERECHNUNGEN §7.6).
    Gesunken heißt: der Übertrag liegt nicht über dem Stand zum 31.12. NACH
    Auszahlung. Ohne Übertrag läuft das Konto durch."""
    carryover = db.query(YearCarryover.overtime_hours).filter(
        YearCarryover.tenant_id == user.tenant_id,  # F-026
        YearCarryover.user_id == user.id,
        YearCarryover.year == year,
    ).scalar()
    return carryover is None or Decimal(str(carryover)) <= get_overtime_account(db, user, year - 1, 12)


def get_week_summaries(
    db: Session, user: User, days: List[date], cutoff: Optional[date] = None
) -> List[WeekSummary]:
    """:func:`get_week_summary` für mehrere Wochen (je Eintrag in ``days`` eine,
    gleiche Reihenfolge) — dieselbe Rechnung, das Konto aber für alle Wochen in
    EINER Kontoberechnung (:func:`get_overtime_accounts`) statt je Woche neu
    (Ultrareview: bis zu 53 volle Kontoberechnungen je Aufruf der
    Wochenübersicht). Werte byte-identisch zur Einzelrechnung.
    """
    today = today_local()
    partial = []
    for any_day in days:
        wk_start = any_day - timedelta(days=any_day.weekday())  # Monday
        wk_end = wk_start + timedelta(days=6)                   # Sunday
        target = get_range_target(db, user, wk_start, wk_end, up_to_date=cutoff)
        actual = get_range_actual(db, user, wk_start, wk_end, up_to_date=cutoff)
        balance = (actual - target).quantize(Decimal('0.01'))
        # Konto = kumulativer laufender Saldo zum Wochenende (in der laufenden
        # Woche am bis_heute-Stichtag gekappt).
        ot_cutoff = wk_end if cutoff is None else min(wk_end, cutoff)
        # Laufende Woche über den Jahreswechsel, heute noch im alten Jahr: der Stand
        # gehört zum Dezember. Ein schon vorhandener Übertrag fürs neue Jahr wäre sonst
        # der Startwert, und die Jahresende-Projektion zöge Freizeitausgleich doppelt ab.
        in_old_year = cutoff is not None and wk_start.year <= today.year < wk_end.year
        point = (today.year, 12) if in_old_year else (wk_end.year, wk_end.month)
        partial.append((wk_start, wk_end, target, actual, balance, ot_cutoff, point))

    cumulatives = get_overtime_accounts(
        db, user, [(*point, ot_cutoff) for (*_, ot_cutoff, point) in partial]
    )
    payouts = _payout_rows(db, user)

    def _paid_out_until(month: tuple, booked_until: date) -> Dict[tuple, Decimal]:
        # Gleiche Auswahl wie das Konto: Monat der Zeile UND Buchungstag. Am
        # Monatsersten eingetragen, liegt ``booked_on`` noch im Vormonat.
        return {m: h for m, h in _payouts_by_month(payouts, booked_until).items() if m <= month}

    def _paid_out_in_week(wk_start: date, ot_cutoff: date, point: tuple) -> Decimal:
        before = wk_start - timedelta(days=1)
        known = _paid_out_until((before.year, before.month), min(before, ot_cutoff))
        new = {m: h for m, h in _paid_out_until(point, ot_cutoff).items() if m not in known}
        if any(m[0] < point[0] for m in new) and not _carryover_contains_payouts(db, user, point[0]):
            new = {m: h for m, h in new.items() if m[0] >= point[0]}
        return sum(new.values(), start=Decimal('0'))

    return [
        WeekSummary(
            week_start=wk_start,
            week_end=wk_end,
            target=target,
            actual=actual,
            balance=balance,
            cumulative=cumulative,
            ot_cutoff=ot_cutoff,
            paid_out=_paid_out_in_week(wk_start, ot_cutoff, point),
        )
        for (wk_start, wk_end, target, actual, balance, ot_cutoff, point), cumulative in zip(partial, cumulatives)
    ]


class MonthlyOvertime(NamedTuple):
    """Per-Monat-Aufschlüsselung aus :func:`get_overtime_history_detailed`.

    ``target``/``actual`` sind auf 0.01 quantisiert und damit bitgleich zu
    :func:`get_monthly_target` / :func:`get_monthly_actual` (gleicher cutoff);
    ``cumulative`` ist bitgleich zu :func:`get_overtime_account`. ``paid_out`` =
    ausgezahlte Stunden des Monats (ungerundet): in ``cumulative`` abgezogen, nie
    in ``actual``/``target``. ``exact_balance`` = ungerundetes Ist − Soll.
    """
    target: Decimal
    actual: Decimal
    cumulative: Decimal
    paid_out: Decimal = Decimal('0')
    exact_balance: Optional[Decimal] = None


def get_overtime_history_detailed(
    db: Session, user: User, up_to_year: int, up_to_month: int, cutoff_date: date = None,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Dict[tuple, "MonthlyOvertime"]:
    """Soll/Ist/Konto NACH jedem Monat (Start..up_to) in EINEM Pass.

    Liefert je Monat (y, m) ein :class:`MonthlyOvertime` mit ``target``,
    ``actual`` und ``cumulative``. Invarianten (gepinnt):
        detailed[(y, m)].cumulative == get_overtime_account(db, user, y, m)
        detailed[(y, m)].target     == get_monthly_target(db, user, y, m)
        detailed[(y, m)].actual     == get_monthly_actual(db, user, y, m)
    (jeweils mit demselben cutoff_date).

    #150 / Fix #3: damit baut das Dashboard Soll/Ist/Saldo/Konto je Monat aus
    EINEM Single-Pass — statt get_monthly_target + get_monthly_actual ZUSÄTZLICH
    pro Monat zu rufen (jede Einzelrufung iteriert neu -> O(Monate²)).
    :func:`get_overtime_history` ist ein dünner Wrapper, der nur ``cumulative``
    zurückgibt (alter Vertrag + Invariante unverändert). Leeres Dict bei
    track_hours=False / keinen Daten.

    Wie get_overtime_account ist ein YearCarryover ein Reset-Punkt: im Januar
    eines Jahres MIT eigenem Carryover startet der laufende Saldo neu vom
    Carryover-Wert (spiegelt die "latest carryover <= year"-Auswahl der
    Einzelfunktion).

    Teil A (Task 8): Stundenzählung je TAG laut Snapshot — Zeiteinträge und
    Gutschrift Krank/Fortbildung an Tagen ohne Stundenzählung zählen 0, das
    Soll ist dort 0 (zentraler Schalter). Wer nie Stunden zählt → ``{}``.

    Teil A (Task 12): ``wh_changes`` = optionaler Preload (users-overview).
    """
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)
    track_values = _track_hours_values(db, user, wh_changes)
    if True not in track_values:  # nie Stunden gezählt
        return {}
    tracked_on = _tracked_day_predicate(db, user, wh_changes, track_values)

    up_to_date = date(up_to_year, up_to_month, monthrange(up_to_year, up_to_month)[1])

    carryovers: Dict[int, Decimal] = {
        c.year: Decimal(str(c.overtime_hours))
        for c in db.query(YearCarryover).filter(YearCarryover.tenant_id == user.tenant_id, YearCarryover.user_id == user.id).all()
    }

    first_entry = db.query(TimeEntry).filter(
        TimeEntry.tenant_id == user.tenant_id,  # F-026
        TimeEntry.user_id == user.id
    ).order_by(TimeEntry.date).first()
    if first_entry is None and not carryovers:
        return {}

    if first_entry is not None:
        fe_year, fe_month = first_entry.date.year, first_entry.date.month
    else:
        fe_year, fe_month = min(carryovers), 1

    # Start-Punkt = der Carryover, den get_overtime_account fuer den ersten Monat
    # waehlen wuerde (latest <= fe_year), sonst der erste Time-Entry.
    applicable = [y for y in carryovers if y <= fe_year]
    if applicable:
        start_year, start_month = max(applicable), 1
        initial_balance = carryovers[start_year]
    else:
        start_year, start_month = fe_year, fe_month
        initial_balance = Decimal('0.00')

    start_date = date(start_year, start_month, 1)

    # --- ein Bulk-Fetch ueber den ganzen Bereich (wie get_overtime_account) ---
    actual_by_month: Dict[tuple, Decimal] = {}
    for e in db.query(TimeEntry).filter(
        TimeEntry.tenant_id == user.tenant_id,  # F-026
        TimeEntry.user_id == user.id,
        TimeEntry.date >= start_date,
        TimeEntry.date <= up_to_date,
    ).all():
        if not _within_employment_window(user, e.date):
            continue
        if cutoff_date is not None and e.date > cutoff_date:  # #313
            continue
        if not tracked_on(e.date):  # Teil A: ohne Stundenzählung kein Ist
            continue
        k = (e.date.year, e.date.month)
        actual_by_month[k] = actual_by_month.get(k, Decimal('0')) + Decimal(str(e.net_hours))

    # Audit 2026-07-31 (Fund K): Feiertags-Set + Sondertags-Cache VOR die
    # Gutschrift-Schleife gezogen (Parität zu get_overtime_account) — die
    # Gutschrift folgt jetzt der Soll-Struktur des Tages.
    holiday_dates = {h.date for h in db.query(PublicHoliday).filter(
        PublicHoliday.date >= start_date,
        PublicHoliday.date <= up_to_date,
        PublicHoliday.tenant_id == user.tenant_id,
    ).all()}

    # Teil B: ``wh_changes`` (oben geladen) braucht ``_credit_weight`` an
    # verkürzten Tagen (ungewichtetes Tagessoll laut Snapshot).

    special_day_configs: Dict[int, dict] = {}

    def _cfg(yr: int) -> dict:
        c = special_day_configs.get(yr)
        if c is None:
            c = special_days_service.get_special_day_config(db, user.tenant_id, yr)
            special_day_configs[yr] = c
        return c

    for ca in db.query(Absence).filter(
        Absence.user_id == user.id,
        Absence.tenant_id == user.tenant_id,  # F-026 belt-and-suspenders
        Absence.date >= start_date,
        Absence.date <= up_to_date,
        Absence.type.in_([AbsenceType.TRAINING, AbsenceType.SICK]),
    ).all():
        if not _within_employment_window(user, ca.date):
            continue
        if cutoff_date is not None and ca.date > cutoff_date:  # #313
            continue
        if not tracked_on(ca.date):  # Teil A: ohne Stundenzählung keine Gutschrift
            continue
        weight = _credit_weight(db, user, ca.date, holiday_dates, _cfg(ca.date.year),
                                wh_changes=wh_changes)
        if weight <= 0:
            continue
        k = (ca.date.year, ca.date.month)
        actual_by_month[k] = actual_by_month.get(k, Decimal('0')) + _weighted_credit(ca.hours, weight)

    # Fix #1: half-day-aware map (full day → skip, half day → halve Soll).
    absence_half_map = _soll_reducing_absence_half_map(db.query(Absence).filter(
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.user_id == user.id,
        Absence.date >= start_date,
        Absence.date <= up_to_date,
        Absence.type.notin_([AbsenceType.TRAINING, AbsenceType.SICK, AbsenceType.OVERTIME]),
    ).all())
    # F1 (1.18.0): siehe worked_hours_map.
    worked_map = worked_hours_map(db, user, absence_half_map)

    history: Dict[tuple, MonthlyOvertime] = {}
    total_balance = initial_balance
    cy, cm = start_year, start_month
    payouts = payout_hours_by_month(db, user, cutoff_date)

    while (cy < up_to_year) or (cy == up_to_year and cm <= up_to_month):
        # Reset im Januar eines Jahres mit eigenem Carryover (ausser dem Start).
        if cm == 1 and cy in carryovers and (cy, cm) != (start_year, start_month):
            total_balance = carryovers[cy]
        paid_out = payouts.get((cy, cm), Decimal('0'))

        # #377 Baustein 2b (Task 8): fest-Monats-Soll-Modus — wie im Task-5-Branch
        # von get_overtime_account an die bereits modus-korrekten Wrapper
        # (get_monthly_target/get_monthly_actual, Tasks 3+4) delegieren statt die
        # Per-Tag-Summe unten neu zu rekonstruieren. Das hält die in der
        # MonthlyOvertime-Docstring gepinnte Invariante
        # (detailed[(y,m)].target == get_monthly_target(...) / .actual ==
        # get_monthly_actual(...)) auch für Modus-MA — und macht die von
        # settlement_aging konsumierten Monats-Deltas (actual − target)
        # modus-korrekt (kein Phantom-Defizit durch gutgeschriebene
        # Feiertage/Urlaub). `cutoff_date` unveraendert durchreichen (wie
        # Task 5) — get_range_target/get_range_actual clampen intern selbst
        # gegen das jeweilige Monatsende.
        # Teil A (Task 11): Modus je Monat laut Monatsvertrag, nicht je Person.
        if month_contract(db, user, cy, cm, wh_changes).fixed_mode:
            # R1-B1-07: ungerundet akkumulieren (bitgleich zum Konto); die
            # gespeicherten Monatswerte sind gerundet = get_monthly_target/actual.
            monthly_target, monthly_actual = _monthly_exact(db, user, cy, cm, cutoff_date, wh_changes)
            total_balance += (monthly_actual - monthly_target)
            total_balance -= paid_out
            history[(cy, cm)] = MonthlyOvertime(
                target=monthly_target.quantize(Decimal('0.01')),
                actual=monthly_actual.quantize(Decimal('0.01')),
                cumulative=total_balance.quantize(Decimal('0.01')),
                paid_out=paid_out,
                exact_balance=monthly_actual - monthly_target,
            )
            if cm == 12:
                cm = 1
                cy += 1
            else:
                cm += 1
            continue

        _, last_day = monthrange(cy, cm)
        cfg = _cfg(cy)
        monthly_target = Decimal('0')
        for day in range(1, last_day + 1):
            d = date(cy, cm, day)
            if d.weekday() >= 5:
                continue
            if cutoff_date is not None and d > cutoff_date:  # #313
                continue
            if not _within_employment_window(user, d):
                continue
            # Fix #1: shared per-day helper (kept bit-identical with
            # get_overtime_account so the history invariant holds).
            monthly_target += _day_soll_contribution(
                db, user, d,
                holiday_dates=holiday_dates,
                absence_half_map=absence_half_map,
                wh_changes=wh_changes,
                special_cfg=cfg,
                worked_map=worked_map,
            )

        monthly_actual = actual_by_month.get((cy, cm), Decimal('0'))
        total_balance += (monthly_actual - monthly_target)
        total_balance -= paid_out
        # cumulative wird (wie zuvor) aus den UNquantisierten Monatswerten
        # akkumuliert und erst beim Speichern quantisiert -> bitgleich zu
        # get_overtime_account. target/actual zusätzlich auf 0.01 quantisiert,
        # damit sie get_monthly_target/get_monthly_actual exakt entsprechen.
        history[(cy, cm)] = MonthlyOvertime(
            target=monthly_target.quantize(Decimal('0.01')),
            actual=monthly_actual.quantize(Decimal('0.01')),
            cumulative=total_balance.quantize(Decimal('0.01')),
            paid_out=paid_out,
            exact_balance=monthly_actual - monthly_target,
        )

        if cm == 12:
            cm = 1
            cy += 1
        else:
            cm += 1

    return history


def get_overtime_history(
    db: Session, user: User, up_to_year: int, up_to_month: int, cutoff_date: date = None
) -> Dict[tuple, Decimal]:
    """Kumulatives Überstundenkonto NACH jedem Monat (Start..up_to) in EINEM Pass.

    Invariante: für jeden Monat (y, m) im Bereich gilt
        get_overtime_history(...)[(y, m)] == get_overtime_account(db, user, y, m)
    (gepinnt durch test_overtime_history_matches_account). Dünner Wrapper um
    :func:`get_overtime_history_detailed` — gibt nur den kumulativen Saldo
    zurück (alter Vertrag unverändert).
    """
    return {
        k: v.cumulative
        for k, v in get_overtime_history_detailed(
            db, user, up_to_year, up_to_month, cutoff_date=cutoff_date
        ).items()
    }


def get_ytd_summary(
    db: Session,
    user: User,
    year: int = None,
    cutoff_date: date = None,
    holidays: Optional[set] = None,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Dict:
    """
    Calculate year-to-date summary from Jan 1 to today.

    #204: ``holidays`` (tenant+year-Set) und ``wh_changes`` (dieses Users) sind
    optionale Preloads für den users-overview-Hot-Loop; Default ``None`` = wie
    bisher querien (byte-identisch, Test ``test_calc_preload``). Der YTD-Range
    liegt immer im Jahr ``year`` → das Jahres-Holiday-Set ist ein deckungsgleicher
    Superset für die Membership-Tests.

    Sums daily targets and actual hours for all working days from Jan 1
    of the given year up to and including today.

    Args:
        db: Database session
        user: User object
        year: Year (default: current year)

    Returns:
        Dict with target_hours, actual_hours, overtime

    Teil A (Task 8): Stundenzählung je TAG laut Snapshot (Soll über den
    zentralen Schalter, Ist und Gutschrift an Tagen ohne Stundenzählung 0). Wer
    nie Stunden zählt, bekommt wie bisher die Null-Form.
    """
    # Fetch working hours changes (pre-loaded for the per-day loop).
    # F-027: routed through get_weekly_hours_for_date() with in-memory path.
    # #204: use the passed-in list if given (users-overview preload).
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)
    track_values = _track_hours_values(db, user, wh_changes)
    if True not in track_values:  # nie Stunden gezählt
        return {"target_hours": 0.0, "actual_hours": 0.0, "overtime": 0.0}
    tracked_on = _tracked_day_predicate(db, user, wh_changes, track_values)

    today = today_local()
    if year is None:
        year = today.year

    # End date: today if current year, else Dec 31.
    # #313: when a cutoff is given, the running year ends at the cutoff (= last
    # finished workday) instead of always "today", so the YTD-Soll doesn't
    # include today before it's a completed workday.
    if year == today.year:
        end = cutoff_date if cutoff_date is not None else today
    else:
        end = date(year, 12, 31)
    start = date(year, 1, 1)

    # Include overtime carryover for this year
    carryover = db.query(YearCarryover).filter(
        YearCarryover.tenant_id == user.tenant_id,  # F-026
        YearCarryover.user_id == user.id,
        YearCarryover.year == year,
    ).first()
    carryover_hours = Decimal(str(carryover.overtime_hours)) if carryover else Decimal('0')
    paid_out = payout_hours(db, user, year, cutoff_date=end)

    def _summary(target: Decimal, actual: Decimal) -> Dict:
        overtime = actual - target + carryover_hours - paid_out
        return {
            "target_hours": float(target.quantize(Decimal('0.01'))),
            "actual_hours": float(actual.quantize(Decimal('0.01'))),
            "overtime": float(overtime.quantize(Decimal('0.01'))),
            "carryover_hours": float(carryover_hours.quantize(Decimal('0.01'))),
            "paid_out_hours": float(paid_out.quantize(Decimal('0.01'))),
        }

    if start > end:  # 1. Januar: Stichtag noch im Vorjahr → nur der Übertrag (wie das Konto)
        return _summary(Decimal('0'), Decimal('0'))

    # #377 Baustein 2b: fest-Monats-Soll-Modus — analog Task 5 (get_overtime_
    # account) an die bereits modus-korrekten Wrapper (Tasks 3+4) delegieren,
    # statt die Per-Tag-Schleife unten (_day_soll_contribution + Inline-Ist)
    # zu duplizieren. `end` (oben aus year/today/cutoff_date hergeleitet)
    # ist bereits die korrekte YTD-Obergrenze für BEIDE Fälle (laufendes Jahr
    # mit/ohne #313-cutoff, oder Vorjahr = 31.12.) — get_monthly_target/
    # get_monthly_actual clampen intern selbst gegen das jeweilige Monatsende
    # (min(Monatsende, up_to_date)), daher hier unverändert durchreichen.
    # Teil A (Task 11): Modus je MONAT laut Monatsvertrag. Ein Jahr mit
    # Moduswechsel rechnet die Monate mit festem Soll ueber die Wrapper und die
    # uebrigen Tage in der Tagesschleife weiter unten.
    fixed_months = {m for m in range(1, end.month + 1)
                    if month_contract(db, user, year, m, wh_changes).fixed_mode}
    fixed_target = Decimal('0')
    fixed_actual = Decimal('0')
    for m in sorted(fixed_months):
        # R1-B1-07: ungerundete Monatswerte, gerundet wird die Jahressumme.
        m_target, m_actual = _monthly_exact(db, user, year, m, end, wh_changes)
        fixed_target += m_target
        fixed_actual += m_actual
    # Sind alle Monate fest, laeuft die Tagesschleife unten leer (jeder Monat
    # steht in ``fixed_months``) — EIN Uebertrags-/Rueckgabeblock fuer beide Faelle.

    # Fetch holidays in range (#204: use the preloaded tenant+year set if given).
    if holidays is not None:
        holiday_dates: set = holidays
    else:
        holiday_dates = {
            h.date for h in db.query(PublicHoliday).filter(
                PublicHoliday.date >= start,
                PublicHoliday.date <= end,
                PublicHoliday.tenant_id == user.tenant_id,
            ).all()
        }

    # Fetch absences in range (exclude TRAINING, SICK, OVERTIME - same as
    # get_monthly_target). PAID_LEAVE (#145) is treated like OTHER and falls
    # through this filter, so it reduces the target like a normal absence day.
    absences = db.query(Absence).filter(
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.user_id == user.id,
        Absence.date >= start,
        Absence.date <= end,
        Absence.type.notin_([AbsenceType.TRAINING, AbsenceType.SICK, AbsenceType.OVERTIME]),
    ).all()
    # Fix #1: half-day-aware map (full day → skip, half day → halve Soll).
    absence_half_map: Dict[date, bool] = _soll_reducing_absence_half_map(absences)
    # F1 (1.18.0): siehe worked_hours_map (Parität zu get_overtime_account — die
    # History muss bitgleich zum Konto bleiben).
    worked_map = worked_hours_map(db, user, absence_half_map)

    # #146: special-day config for the YTD year (24./31.12. always fall in
    # the same `year`, so a single lookup suffices).
    special_day_config = special_days_service.get_special_day_config(
        db, user.tenant_id, year
    )

    # Sum daily targets
    total_target = Decimal('0')
    current = start
    while current <= end:
        if (current.weekday() < 5
                and current.month not in fixed_months  # Teil A: Monat mit festem Soll s. o.
                and _within_employment_window(user, current)):  # #193
            # Fix #1: holiday / soll-reducing absence (full vs. half day) +
            # ``special_day_target`` (Sondertag/verkürzter Tag) via the shared per-day helper.
            total_target += _day_soll_contribution(
                db, user, current,
                holiday_dates=holiday_dates,
                absence_half_map=absence_half_map,
                wh_changes=wh_changes,
                special_cfg=special_day_config,
                worked_map=worked_map,
            )
        current += timedelta(days=1)

    # Sum actual hours (time entries + credited absence hours: training + sick)
    entries = db.query(TimeEntry).filter(
        TimeEntry.tenant_id == user.tenant_id,  # F-026
        TimeEntry.user_id == user.id,
        TimeEntry.date >= start,
        TimeEntry.date <= end,
    ).all()
    # #195: count Ist only within the employment window (symmetric to the Soll
    # loop above) — avoids phantom YTD overtime from out-of-window entries.
    total_actual = sum((Decimal(str(e.net_hours)) for e in entries
                        if _within_employment_window(user, e.date)
                        and e.date.month not in fixed_months
                        and tracked_on(e.date)), start=Decimal('0'))  # Teil A

    credited_absences = db.query(Absence).filter(
        Absence.user_id == user.id,
        Absence.tenant_id == user.tenant_id,  # F-026 belt-and-suspenders
        Absence.date >= start,
        Absence.date <= end,
        Absence.type.in_([AbsenceType.TRAINING, AbsenceType.SICK]),
    ).all()
    # Audit 2026-07-31 (Fund K): die Gutschrift folgt der Soll-Struktur des Tages
    # (Wochenende/Feiertag 0, Sondertag/verkürzter Tag über ``special_day_target``)
    # — dieselbe ``holiday_dates``/``special_day_config``-Quelle wie die Soll-Schleife oben.
    total_actual += sum((_weighted_credit(a.hours,
                                          _credit_weight(db, user, a.date, holiday_dates,
                                                         special_day_config, wh_changes=wh_changes))
                         for a in credited_absences
                         if _within_employment_window(user, a.date)
                         and a.date.month not in fixed_months
                         and tracked_on(a.date)), start=Decimal('0'))  # Teil A
    # Teil A (Task 11): Monate mit festem Soll (oben ueber die Wrapper gerechnet).
    total_target += fixed_target
    total_actual += fixed_actual

    return _summary(total_target, total_actual)


def half_special_day_weight(d: date, special_cfg: dict) -> Decimal:
    """#394: Tage-Kosten-Gewicht EINES Tages für die tagebasierte Urlaubs-/Absenz-
    Zählung. ``Decimal('0.5')`` wenn ``d`` als „halber Feiertag" (``half_day``)
    ODER als verkürzter Tag (``max_hours``, Teil B — 24./31.12. oder ein eigener
    verkürzter Tag des Mandanten) konfiguriert ist, sonst ``Decimal('1')``. Der
    verkürzte Tag kostet 0,5 für ALLE, unabhängig vom Tagessoll der Person
    (auch für eine 3-h-Kraft, deren Soll dort gar nicht sinkt).

    DIE eine Quelle für alle tagebasierten Urlaubs-/Absenz-Kosten — ``get_vacation_
    account``, ``absence_days``, ``closure_split_service`` UND die Budget-Pre-Checks
    (absences/admin_vacations/vacation_requests/admin_change_requests). So kann die
    #394-Halbtags-Regel nie wieder zwischen den Buchungspfaden divergieren (der
    Re-Split + die Pre-Checks hatten den Faktor zunächst NICHT — Release-Review 1.14.3).
    ``special_cfg`` ist die je Jahr geladene ``get_special_day_config``-Map.
    """
    mode = special_days_service.special_day_mode(d, special_cfg or {})
    if mode in (special_days_service.MODE_HALF_DAY, special_days_service.MODE_MAX_HOURS):
        return Decimal('0.5')
    return Decimal('1')


def vacation_day_weight(d: date, holiday_dates, special_cfg: dict) -> Decimal:
    """R1-B2-01: was eine gebuchte Abwesenheitszeile am Tag ``d`` an Urlaubs-/
    Abwesenheitstagen zählt (vor dem Halbtags-Faktor der Zeile): **0** an einem
    Feiertag (§ 3 Abs. 2 BUrlG) und an einem als ``free`` eingestellten
    24./31.12., sonst ``half_special_day_weight`` (0,5 am halben/verkürzten Tag,
    sonst 1,0).

    Die Buchungspfade lassen solche Tage beim Buchen schon aus; eine Zeile kann
    aber NACHTRÄGLICH dort liegen (eigener Feiertag, Bundesland-Wechsel,
    Feiertage eines Jahres erst nach der Buchung angelegt, 24./31.12. auf
    ``free`` umgestellt). Vorher zählte sie weiter als ganzer Urlaubstag — der
    Stand hing von der Reihenfolge ab. Eine Regel beim LESEN für alle Zähler
    (``get_vacation_account`` in beiden Modi, ``absence_days``,
    ``closure_split_service``, ``vacation_day_contribution``) und die
    Budget-Vorprüfungen (``vacation_day_cost_by_year``); die Zeile selbst bleibt
    stehen (§16-Beleg). Ein ``free`` + ``counts_as_vacation``-Tag kostet seinen
    Urlaubstag über ``vacation_deduction_dates_for_year`` — genau einmal, mit
    oder ohne Zeile. Wie die Gutschrift (``credit_day_weight``)."""
    if d in (holiday_dates or ()):
        return Decimal('0')
    if special_days_service.special_day_mode(d, special_cfg or {}) == special_days_service.MODE_FREE:
        return Decimal('0')
    return half_special_day_weight(d, special_cfg)


def _tenant_holiday_dates_in_year(db: Session, tenant_id, year: int) -> set:
    """Feiertagsdaten (alle Quellen) des Mandanten in ``year`` (F-026)."""
    return {
        h for (h,) in db.query(PublicHoliday.date).filter(
            PublicHoliday.tenant_id == tenant_id,
            date_in_year(PublicHoliday.date, year),
        ).all()
    }


def absence_days(db: Session, user: User, absences: list,
                 wh_changes: Optional[List[WorkingHoursChange]] = None) -> Decimal:
    """Zähle Abwesenheiten TAGEBASIERT (Tagesprinzip §3 BUrlG, #156/#205) — exakt
    nach derselben Regel wie ``used_days`` in ``get_vacation_account``: voller Tag
    = 1,0, ``half_day=True`` = 0,5, Legacy-Row (``half_day=None``) = Stunden ÷
    Tagessoll DES TAGES. Ein Tag mit Tagessoll 0 (Urlaub an einem Nicht-Arbeitstag)
    zählt 0. Ohne Stundenzählung (``counts_vacation_by_day_only``, #191 —
    allein ``track_hours=False``, B11): rein tagebasiert (Halbtag 0,5, sonst 1,0). Quelle für die Tage-Anzeige in den
    Reports — NICHT die naive Σh ÷ Ø-Tagessoll (die für ungleichmäßige Tagespläne
    bzw. Halbtage falsch ist).

    Tage außerhalb des Beschäftigungsfensters zählen 0, wie im Urlaubskonto: ein
    Austrittsdatum räumt gebuchte Abwesenheiten nicht auf, die Jahresübersichten
    zählten sie sonst mit, der Monatsbericht nicht.

    Teil A (Task 8): jeder Abwesenheitstag zählt im Modus SEINES Tages
    (:func:`counts_vacation_by_day_only` laut Snapshot); die Verlaufszeilen
    werden einmal geladen, falls der Aufrufer sie nicht mitgibt."""
    if wh_changes is None and absences:
        wh_changes = user_wh_changes(db, user)  # F-026
    total = Decimal('0')
    # #394: Halbtags-Sondertag (24./31.12.) → ein Absenz-Tag darauf zählt 0,5
    # (halber Arbeitstag). Config lazy je Jahr (Liste kann jahresübergreifend sein).
    # R1-B2-01: Feiertag/`free`-Sondertag zählt 0 (``vacation_day_weight``).
    _sd_cfg: dict = {}
    _hol: dict = {}

    def _weight(d: date) -> Decimal:
        cfg = _sd_cfg.get(d.year)
        if cfg is None:
            cfg = special_days_service.get_special_day_config(db, user.tenant_id, d.year)
            _sd_cfg[d.year] = cfg
        hol = _hol.get(d.year)
        if hol is None:
            hol = _tenant_holiday_dates_in_year(db, user.tenant_id, d.year)
            _hol[d.year] = hol
        return vacation_day_weight(d, hol, cfg)

    for a in absences:
        if not _within_employment_window(user, a.date):
            continue
        weight = _weight(a.date)
        if weight <= 0:
            continue
        schedule = get_schedule_for_date(db, user, a.date, wh_changes=wh_changes)
        if not schedule.track_hours:  # = counts_vacation_by_day_only an diesem Tag
            base = Decimal('0.5') if a.half_day else Decimal('1')
            total += base * weight
            continue
        dt_day = get_daily_target_for_date(user, a.date, schedule)
        if dt_day > 0:
            if a.half_day is None:
                total += Decimal(str(a.hours)) / Decimal(str(dt_day))
            else:
                base = Decimal('0.5') if a.half_day else Decimal('1')
                total += base * weight
    return total


def child_sick_cap(db: Session, user: User) -> int:
    """#376 §45 SGB V: persönlicher Kind-krank-Jahresanspruch in Tagen.
    per-MA-Feld → Tenant-Setting child_sick_days_default → 15."""
    if user.child_sick_days_per_year is not None:
        return int(user.child_sick_days_per_year)
    return settings_service.get_int_setting(db, "child_sick_days_default", user.tenant_id, 15)


def child_sick_days_used(db: Session, user: User, year: int,
                         wh_changes: Optional[List[WorkingHoursChange]] = None) -> Decimal:
    """#376: tagebasierte Summe (Tagesprinzip) der Kind-krank-Absencen im
    Kalenderjahr — nur Absencen, deren Grund tracks_child_sick_limit trägt.
    Beschäftigungsfenster wird respektiert; Zählregel identisch zu absence_days."""
    rows = (
        db.query(Absence)
        .join(AbsenceReason, Absence.reason_id == AbsenceReason.id)
        .filter(
            Absence.tenant_id == user.tenant_id,          # F-026
            Absence.user_id == user.id,
            AbsenceReason.tenant_id == user.tenant_id,     # F-026 (Join)
            AbsenceReason.tracks_child_sick_limit.is_(True),
            Absence.date >= date(year, 1, 1),
            Absence.date <= date(year, 12, 31),
        )
        .all()
    )
    windowed = [a for a in rows if _within_employment_window(user, a.date)]
    return absence_days(db, user, windowed, wh_changes=wh_changes)


# #501: Ab so vielen offenen Urlaubstagen warnt die Jahresend-Warnung. Ein
# kleinerer Rest (Teilzeit-Bruchteile wie 0,3 / 0,5 Tage) wandert ins Folgejahr
# und wird dort mit weiteren Bruchteilen zu ganzen Tagen zusammengelegt — als
# „verfallender Urlaub, jetzt noch nehmen" lässt er sich gar nicht nehmen.
YEAR_END_VACATION_WARNING_MIN_DAYS = Decimal('1')


def vacation_carryover_deadline(
    user: User, year: int, practice_deadline: Optional[Tuple[int, int]],
) -> Optional[date]:
    """#627: Bis wann der Resturlaub des Jahres ``year`` genommen sein soll:

    1. Datum der Person (``users.vacation_carryover_deadline``), wenn es nach dem
       31.12. von ``year`` liegt — ein älteres galt für ein früheres Jahr;
    2. sonst die Frist der Praxis im Folgejahr (``practice_deadline`` = Monat, Tag aus
       ``settings_service.get_carryover_deadline_default``, EINMAL je Anfrage laden);
    3. sonst None = keine Frist.

    Steuert nur Hinweise, PraxisZeit streicht nichts. DIE eine Regel für das
    Mitarbeiter-Dashboard (``/dashboard/vacation``) und den Banner „Jahresend-Warnung"
    im Admin-Dashboard (``/admin/reports/yearly-absences``).
    """
    own = user.vacation_carryover_deadline
    if own and own > date(year, 12, 31):
        return own
    if practice_deadline is None:
        return None
    return date(year + 1, *practice_deadline)


def previous_year_open_vacation_days(
    db: Session, user: User, year: int, carryover_days, taken_before_days,
    deadline: Optional[date], today: date,
) -> Decimal:
    """#627: Wie viel Urlaub aus ``year - 1`` ist in ``year`` noch offen?

    max(0, Übertrag − Verbrauch in ``year`` bis zur Frist; ohne Frist im ganzen Jahr).
    Alter Urlaub wird zuerst verbraucht, Betriebsferien und Urlaub vor dem Start von
    PraxisZeit (``taken_before_days``) zählen mit. Nach Ablauf 0: der Hinweis endet,
    das Urlaubskonto bleibt unverändert. Verbrauch je Tag wie ``get_vacation_account``.
    """
    end = min(deadline or date(year, 12, 31), date(year, 12, 31))
    open_days = Decimal(str(carryover_days)) - Decimal(str(taken_before_days))
    if open_days <= 0 or today > (deadline or end):
        return Decimal('0')
    wh_changes = user_wh_changes(db, user)  # F-026
    rows = db.query(Absence).filter(
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.user_id == user.id,
        Absence.type == AbsenceType.VACATION,
        Absence.date >= date(year, 1, 1),
        Absence.date <= end,
    ).all()
    open_days -= absence_days(
        db, user, [a for a in rows if _within_employment_window(user, a.date)], wh_changes=wh_changes)
    # #146: freier 24./31.12. mit „zählt als Urlaub“ kostet einen Tag ohne Buchung.
    for d in special_days_service.vacation_deduction_dates_for_year(
        db, user.tenant_id, year, _tenant_holiday_dates_in_year(db, user.tenant_id, year)
    ):
        if d > end or not _within_employment_window(user, d):
            continue
        schedule = get_schedule_for_date(db, user, d, wh_changes=wh_changes)
        if not schedule.track_hours or get_daily_target_for_date(user, d, schedule) > 0:
            open_days -= 1
    return max(Decimal('0'), open_days).quantize(Decimal('0.1'))


def has_year_end_vacation_warning(remaining_days, year: int, today: date) -> bool:
    """#501: DIE eine Regel für die plakative Jahresend-Warnung vor verfallendem
    Urlaub — gespeist in ``/dashboard/vacation`` (``has_carryover_warning``) UND
    ``/admin/reports/yearly-absences`` (``has_year_end_warning``). Vorher lebte
    sie zweimal (Backend ``> 0`` und Admin-Frontend ``> 0``).

    Warnt nur im 4. Quartal des betrachteten Jahres und erst ab
    ``YEAR_END_VACATION_WARNING_MIN_DAYS`` (1,0) offenen Tagen. Der Wert ist im
    Urlaubskonto bereits auf 0,1 Tag gerundet; der Vergleich läuft über
    ``Decimal(str(…))``, damit 1,0 als float nicht knapp darunter landet.
    Reine Anzeige-Schwelle: das Urlaubskonto, der Übertrag und der
    Jahresabschluss rechnen den Rest unverändert weiter."""
    return (
        Decimal(str(remaining_days)) >= YEAR_END_VACATION_WARNING_MIN_DAYS
        and today.year == year
        and today.month >= 10
    )


def _vacation_reference_daily_target(
    db: Session, user: User, year: int,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
    schedule: Optional[Schedule] = None,
) -> Decimal:
    """Tagessoll, mit dem ``get_vacation_account`` die Urlaubstage eines Jahres
    in Stunden umrechnet: Wochenstunden ÷ Arbeitstage des Vertrags-Snapshots am
    Stichtag des Jahres — heute im laufenden Jahr (byte-identisch zum bisherigen
    Live-Wert, die User-Zeile spiegelt den heutigen Snapshot), 31.12. in einem
    vergangenen, 01.01. in einem künftigen Jahr, jeweils ins
    Beschäftigungsfenster geklemmt. Ohne Stundenzählung laut DIESEM Snapshot
    (Teil A, Task 8) → 0. ``schedule`` = bereits aufgelöster Snapshot am Stichtag
    (spart die zweite Auflösung und einen zweiten Uhr-Lesezugriff, F077)."""
    if schedule is None:
        schedule = get_schedule_for_date(db, user, _vacation_reference_date(user, year), wh_changes=wh_changes)
    if not schedule.track_hours:
        return Decimal('0')
    if schedule.rotation is not None:
        # #613: Zyklusstunden ÷ Zyklustage mit Soll (das gerundete Mittel der
        # Arbeitstage gäbe bei 4,5 Tagen ein falsches Tagessoll).
        return rotation_cycle_day_mean(schedule.rotation.rotation).quantize(Decimal('0.01'))
    work_days = Decimal(str(schedule.work_days_per_week or 0))
    if work_days == 0:
        return Decimal('0')
    return (Decimal(str(schedule.weekly_hours)) / work_days).quantize(Decimal('0.01'))


def rotation_cycle_day_mean(rot: work_blocks_service.Rotation) -> Decimal:
    """#613: mittleres Tagessoll über den Zyklus = Σ Stunden ÷ Tage mit Soll (0 ohne)."""
    hours = [h for w in rot.weeks for h in w.day_hours]
    days = sum(1 for h in hours if h > 0)
    return sum(hours, Decimal('0')) / days if days else Decimal('0')


def _vacation_reference_date(user: User, year: int) -> date:
    """Stichtag des Urlaubskontos eines Jahres: heute im laufenden Jahr, 31.12.
    in einem vergangenen, 01.01. in einem künftigen, ins Beschäftigungsfenster
    geklemmt."""
    today = today_local()
    if year == today.year:
        ref = today
    elif year < today.year:
        ref = date(year, 12, 31)
    else:
        ref = date(year, 1, 1)
    if user.last_work_day and user.last_work_day.year == year and user.last_work_day < ref:
        ref = user.last_work_day
    if user.first_work_day and user.first_work_day.year == year and user.first_work_day > ref:
        ref = user.first_work_day
    return ref


def _legacy_window_pro_rata(value: Decimal, year: int, first_work_day, last_work_day) -> Decimal:
    """Ein-Segment-Fall von ``vacation_entitlement_days``: die drei Pro-rata-Zweige
    der Ein-/Austrittsjahre aus ``get_vacation_account`` vor Teil A, WÖRTLICH
    übernommen (``user.vacation_days`` → ``value``) — bitgleich zur Altlogik
    (``test_contract_history_entitlement``). Jahre ganz außerhalb des Fensters
    behandelt der Aufrufer (Fix #1)."""
    budget_days = Decimal(str(value))
    first_in_year = first_work_day and first_work_day.year == year
    last_in_year = last_work_day and last_work_day.year == year
    if first_in_year and last_in_year:
        # Eintritt UND Austritt im selben Jahr: Beschäftigungsdauer ist die echte
        # Überlappung beider Grenzen (nicht min() zweier einseitiger Pro-Ratas).
        # employed_months = months_remaining + months_worked − 12  (≥ 0)
        fwd = first_work_day
        fwd_days_in_month = monthrange(fwd.year, fwd.month)[1]
        fwd_days_remaining = fwd_days_in_month - fwd.day + 1  # inklusive Starttag
        months_remaining = (Decimal(str(12 - fwd.month))
                            + Decimal(str(fwd_days_remaining)) / Decimal(str(fwd_days_in_month)))
        lwd = last_work_day
        lwd_days_in_month = monthrange(lwd.year, lwd.month)[1]
        lwd_days_worked = lwd.day  # inklusive letzten Tag
        months_worked = (Decimal(str(lwd.month - 1))
                         + Decimal(str(lwd_days_worked)) / Decimal(str(lwd_days_in_month)))
        employed_months = max(Decimal('0'), months_remaining + months_worked - Decimal('12'))
        budget_days = (Decimal(str(value)) * employed_months / Decimal('12')).quantize(Decimal('0.1'))
    elif first_in_year:
        fwd = first_work_day
        days_in_month = monthrange(fwd.year, fwd.month)[1]
        days_remaining = days_in_month - fwd.day + 1  # inklusive Starttag
        # Vollständige Monate nach Startmonat + Anteil des Startmonats
        months_remaining = Decimal(str(12 - fwd.month)) + Decimal(str(days_remaining)) / Decimal(str(days_in_month))
        budget_days = (Decimal(str(value)) * months_remaining / Decimal('12')).quantize(Decimal('0.1'))
    elif last_in_year:
        lwd = last_work_day
        days_in_month = monthrange(lwd.year, lwd.month)[1]
        days_worked = lwd.day  # inklusive letzten Tag
        # Vollständige Monate vor Endmonat + Anteil des Endmonats
        months_worked = Decimal(str(lwd.month - 1)) + Decimal(str(days_worked)) / Decimal(str(days_in_month))
        budget_days = (Decimal(str(value)) * months_worked / Decimal('12')).quantize(Decimal('0.1'))
    return budget_days


def _month_share(start: date, end: date) -> Decimal:
    """Monatsanteil eines Abschnitts [start, end] (inklusive, ein Kalenderjahr):
    ganze Monate als ganze Zahl + angebrochene Monate taggenau (Tage im Abschnitt
    ÷ Tage im Monat) — dieselbe Bruchrechnung wie beim Ein-/Austritt."""
    full = 0
    partial = Decimal('0')
    for month in range(start.month, end.month + 1):
        days_in_month = monthrange(start.year, month)[1]
        first = start.day if month == start.month else 1
        last = end.day if month == end.month else days_in_month
        days = last - first + 1
        if days == days_in_month:
            full += 1
        else:
            partial += Decimal(str(days)) / Decimal(str(days_in_month))
    return Decimal(str(full)) + partial


def _entitlement_window(user: User, year: int):
    """Beschäftigungsfenster im Jahr ``(start, end)`` oder ``None`` (Jahr ganz außerhalb)."""
    window_start = date(year, 1, 1)
    window_end = date(year, 12, 31)
    if user.first_work_day and user.first_work_day > window_start:
        window_start = user.first_work_day
    if user.last_work_day and user.last_work_day < window_end:
        window_end = user.last_work_day
    if window_start > window_end:
        return None
    return window_start, window_end


def vacation_entitlement_days(
    db: Session,
    user: User,
    year: int,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Decimal:
    """Teil A: Urlaubsanspruch des Jahres OHNE Übertrag — die EINZIGE Rechenstelle.

    = vertraglicher Anteil (``contract_entitlement_days``) + von der Verwaltung
    ergänzter Urlaub GENAU dieses Jahres (``vacation_supplement_days``, R2-D-01
    „Urlaub ergänzen“, nicht anteilig gekürzt). Ohne Ergänzung bitgleich zum
    vertraglichen Anteil. Der gesetzliche Mindesturlaub wird hier bewusst NICHT
    eingerechnet (Entscheidung 2026-12-25: nur warnen, ``statutory_vacation_shortfall``).
    Jahr ganz außerhalb des Fensters → 0 (Fix #1), auch mit Ergänzung."""
    contract = contract_entitlement_days(db, user, year, wh_changes)
    if _entitlement_window(user, year) is None:
        return contract
    supplement = vacation_supplement_days(db, user, year)
    return contract + supplement if supplement else contract


def vacation_supplement_days(db: Session, user: User, year: int) -> Decimal:
    """R2-D-01: ergänzter Urlaub (``VacationSupplement``) der Person im Jahr, sonst 0."""
    from app.models.vacation_supplement import VacationSupplement
    days = db.query(VacationSupplement.days).filter(
        VacationSupplement.tenant_id == user.tenant_id,  # F-026
        VacationSupplement.user_id == user.id,
        VacationSupplement.year == year,
    ).scalar()
    return Decimal(str(days)) if days else Decimal('0')


def vacation_taken_before_days(db: Session, user: User, year: int) -> Decimal:
    """#627: Urlaubstage, die die Person im Jahr vor dem Start von PraxisZeit
    genommen hatte (``VacationSupplement.taken_before_days``), sonst 0.

    Verbrauch, keine Kürzung des Anspruchs. Zählt wie Urlaub ganz am
    Jahresanfang: vor jedem gebuchten Tag, also zuerst aus dem Übertrag des
    Vorjahres. Jahr ganz außerhalb der Beschäftigung → 0."""
    from app.models.vacation_supplement import VacationSupplement
    if _entitlement_window(user, year) is None:
        return Decimal('0')
    days = db.query(VacationSupplement.taken_before_days).filter(
        VacationSupplement.tenant_id == user.tenant_id,  # F-026
        VacationSupplement.user_id == user.id,
        VacationSupplement.year == year,
    ).scalar()
    return Decimal(str(days)) if days else Decimal('0')


# #627: So lange nach dem Beginn des Jahres (bzw. dem Eintritt) darf eine Person
# angelegt sein, damit ihr Urlaubsjahr als vollständig erfasst gilt.
VACATION_START_GRACE_DAYS = 31


def user_created_on(user: User) -> Optional[date]:
    """Tag, an dem die Person in PraxisZeit angelegt wurde (Ortszeit)."""
    created = user.created_at
    if created is None:
        return None
    if created.tzinfo is None:  # SQLite liefert UTC ohne Zeitzone
        created = created.replace(tzinfo=timezone.utc)
    return created.astimezone(LOCAL_TZ).date()


def created_after_year(user: User, year: int) -> bool:
    """#627: erst nach Ende des Jahres angelegt (und nicht bloß in der Schonfrist nach
    dem Eintritt) — PraxisZeit kennt dieses Jahr der Person nicht."""
    created, window = user_created_on(user), _entitlement_window(user, year)
    return (created is not None and window is not None and created.year > year
            and (created - window[0]).days > VACATION_START_GRACE_DAYS)


def vacation_start_gap_user_ids(
    db: Session,
    tenant_id,
    year: int,
    users: Optional[List[User]] = None,
    wh_by_user: Optional[Dict] = None,
) -> set:
    """#627 — DIE Regel „Angabe zum Urlaub vor dem Start fehlt“, für viele Personen
    auf einmal (``users=None`` = alle des Mandanten). Gemeldet wird, wer im Jahr
    Urlaubsanspruch hat, aktiv oder in dem Jahr ausgeschieden und nicht
    anonymisiert ist und für wen ALLES gilt:

    - mehr als ``VACATION_START_GRACE_DAYS`` nach dem 01.01. bzw. dem Eintritt angelegt,
    - kein Übertrag FÜR das Jahr (aus einem Abschluss, oder von Hand mit Urlaubstagen;
      von Hand mit 0 Tagen ist meist nur der Anfangsstand der Überstunden),
    - keine Angabe gespeichert (auch 0 ist eine Angabe),
    - kein Urlaub (privat oder Betriebsferien) an einem Tag vor dem Anlegen gebucht.

    Dieselbe Regel sagt, ob das Jahr vollständig erfasst ist: Wer hier steht,
    bekommt aus dem Jahr keinen vorläufigen Übertrag."""
    from app.models.vacation_supplement import VacationSupplement
    from app.routers.admin_users import ANONYMIZED_USERNAME_PREFIX  # spät: Router lädt diesen Dienst

    if users is None:
        users = db.query(User).filter(
            User.tenant_id == tenant_id,  # F-026
            or_(User.is_active.is_(True), date_in_year(User.last_work_day, year)),
        ).all()
    candidates: Dict = {}
    for user in users:
        window = _entitlement_window(user, year)
        created = user_created_on(user)
        if window is None or created is None:
            continue
        if not user.is_active and not (user.last_work_day and user.last_work_day.year == year):
            continue
        if user.username.startswith(ANONYMIZED_USERNAME_PREFIX):
            continue
        if (created - window[0]).days > VACATION_START_GRACE_DAYS:
            candidates[user.id] = (user, created)
    if not candidates:
        return set()

    ids = list(candidates)
    supplements = {
        r.user_id: r for r in db.query(VacationSupplement).filter(
            VacationSupplement.tenant_id == tenant_id,  # F-026
            VacationSupplement.user_id.in_(ids),
            VacationSupplement.year == year,
        ).all()
    }
    answered = {uid for uid, r in supplements.items() if r.taken_before_days is not None}
    answered |= {uid for (uid,) in db.query(YearCarryover.user_id).filter(
        YearCarryover.tenant_id == tenant_id,  # F-026
        YearCarryover.user_id.in_(ids),
        YearCarryover.year == year,
        or_(YearCarryover.source != "manual", YearCarryover.vacation_days != 0),
    ).all()}
    # Schließtage auch dann, wenn die #314-Aufteilung sie zu Überstundenausgleich machte.
    first_vacation = dict(db.query(Absence.user_id, func.min(Absence.date)).join(
        User, User.id == Absence.user_id,
    ).filter(
        Absence.tenant_id == tenant_id,  # F-026
        User.tenant_id == tenant_id,
        Absence.user_id.in_(ids),
        or_(Absence.type == AbsenceType.VACATION,
            and_(Absence.type == AbsenceType.OVERTIME, Absence.closure_id.isnot(None))),
        date_in_year(Absence.date, year),
        or_(User.first_work_day.is_(None), Absence.date >= User.first_work_day),
    ).group_by(Absence.user_id).all())
    if wh_by_user is None:
        wh_by_user = wh_changes_by_user(db, tenant_id, ids)  # F-026

    missing = set()
    for uid, (user, created) in candidates.items():
        if uid in answered or (uid in first_vacation and first_vacation[uid] < created):
            continue
        supplement = supplements.get(uid)
        entitlement = contract_entitlement_days(db, user, year, wh_by_user.get(uid, []))
        if supplement is not None:
            entitlement += Decimal(str(supplement.days))
        if entitlement > 0:
            missing.add(uid)
    return missing


def vacation_start_open_user_ids(
    db: Session,
    tenant_id,
    year: int,
    users: Optional[List[User]] = None,
    wh_by_user: Optional[Dict] = None,
    for_closing: bool = False,
) -> set:
    """#627: nach wem die Verwaltung noch gefragt wird — EINE Zahl für Hinweis, Liste
    und Jahresabschluss (``users``/``wh_by_user`` wie :func:`vacation_start_gap_user_ids`).

    Im laufenden Jahr alle mit fehlender Angabe. In einem vergangenen Jahr (und
    ``for_closing``) nur, solange der Rest noch auf den Übertrag wirkt: Die Person ist im
    Folgejahr beschäftigt, und ihr Übertrag dorthin kommt aus einem Jahresabschluss oder
    fehlt noch. Von Hand eingetragen steht er schon fest, und wer erst nach dem Jahr
    angelegt wurde, hat dort ohne Abschluss keinen Rest."""
    missing = vacation_start_gap_user_ids(db, tenant_id, year, users=users, wh_by_user=wh_by_user)
    if not missing or (year >= today_local().year and not for_closing):
        return missing
    source = dict(db.query(YearCarryover.user_id, YearCarryover.source).filter(
        YearCarryover.tenant_id == tenant_id,  # F-026
        YearCarryover.year == year + 1,
        YearCarryover.user_id.in_(missing),
    ).all())
    people = db.query(User).filter(User.tenant_id == tenant_id, User.id.in_(missing)).all()  # F-026
    return {
        u.id for u in people
        if _entitlement_window(u, year + 1) is not None
        and (source.get(u.id) == "year_closing"
             or (u.id not in source and not created_after_year(u, year)))
    }


def vacation_start_gap(
    db: Session,
    user: User,
    year: int,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> bool:
    """#627: Fehlt für diese Person die Angabe zum Urlaub vor dem Start?
    (:func:`vacation_start_gap_user_ids` für eine Person.)"""
    return user.id in vacation_start_gap_user_ids(
        db, user.tenant_id, year, users=[user],
        wh_by_user=None if wh_changes is None else {user.id: wh_changes},
    )


def contract_entitlement_days(
    db: Session,
    user: User,
    year: int,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Decimal:
    """Vertraglicher Anspruch des Jahres ohne Ergänzung — die Rechnung vor R2-D-01.

    Segmente = Abschnitte gleichen ``vacation_days`` laut Vertragsverlauf
    (``get_schedule_for_date``: keine Zeile → User-Zeile, vor der ersten Zeile →
    erste Zeile), geschnitten mit dem Beschäftigungsfenster.
    Anspruch = Σ Wert × Monatsanteil ÷ 12, gerundet auf 0,1. Genau ein Segment:
    Altlogik ``_legacy_window_pro_rata`` (ganzes Jahr → Wert ungerundet)."""
    window = _entitlement_window(user, year)
    if window is None:
        return Decimal('0')
    window_start, window_end = window
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)  # F-026

    def value_on(d: date) -> Decimal:
        return get_schedule_for_date(db, user, d, wh_changes=wh_changes).vacation_days

    boundaries = sorted({c.effective_from for c in wh_changes
                         if window_start < c.effective_from <= window_end})
    runs = []  # [start, end, value], benachbarte gleiche Werte zusammengefasst
    for seg_start, next_start in zip([window_start] + boundaries, boundaries + [None]):
        seg_end = next_start - timedelta(days=1) if next_start else window_end
        value = value_on(seg_start)
        if runs and runs[-1][2] == value:
            runs[-1][1] = seg_end
        else:
            runs.append([seg_start, seg_end, value])

    if len(runs) == 1:
        return _legacy_window_pro_rata(runs[0][2], year, user.first_work_day, user.last_work_day)
    total = sum(
        (value * _month_share(start, end) / Decimal('12') for start, end, value in runs),
        Decimal('0'),
    )
    return total.quantize(Decimal('0.1'))


STATUTORY_VACATION_WEEKS = Decimal('4')  # § 3 BUrlG: 24 Werktage = 4 Wochen


def statutory_work_days_per_week(schedule: Schedule) -> Decimal:
    """Arbeitstage je Woche für den gesetzlichen Mindesturlaub (R2-D-01), aus dem
    Vertrags-Snapshot: Wechsel alle N Wochen (#613) → Tage mit Soll im Zyklus ÷ N;
    ohne Stundenzählung → ``work_days_per_week``; Tagesplan → Wochentage mit Soll
    > 0; gleichmäßig → ``work_days_per_week``, 0 bei 0 Wochenstunden (kein
    Arbeitstag, z. B. Elternzeit — der eingetragene Anspruch bleibt dann maßgeblich)."""
    if not schedule.track_hours:
        return Decimal(max(0, int(schedule.work_days_per_week or 0)))
    if schedule.rotation is not None:
        weeks = schedule.rotation.rotation.weeks
        days = sum(1 for w in weeks for h in w.day_hours if h and h > 0)
        return Decimal(days) / Decimal(len(weeks)) if weeks else Decimal('0')
    if schedule.use_daily_schedule:
        return Decimal(sum(1 for h in schedule.day_hours if h and h > 0))
    if not schedule.weekly_hours or schedule.weekly_hours <= 0:
        return Decimal('0')
    return Decimal(max(0, int(schedule.work_days_per_week or 0)))


def _months_later_minus_one_day(start: date, months: int) -> date:
    """Ende einer Frist von ``months`` Monaten ab ``start`` (Beginn zählt mit,
    §§ 187 Abs. 2, 188 Abs. 2/3 BGB): Tag vor dem gleichnamigen Tag, fehlt er im
    Zielmonat, dessen letzter Tag (31.08. + 1 Monat → 30.09.)."""
    total = start.month - 1 + months
    y, m = start.year + total // 12, total % 12 + 1
    last = monthrange(y, m)[1]
    if start.day > last:
        return date(y, m, last)
    return date(y, m, start.day) - timedelta(days=1)


def _full_months(start: date, end: date) -> int:
    """Volle Monate des Bestehens in [start, end], gezählt ab ``start`` (§ 5 Abs. 1)."""
    n = 0
    while _months_later_minus_one_day(start, n + 1) <= end:
        n += 1
    return n


class StatutoryMinimum(NamedTuple):
    """Gesetzlicher Mindesturlaub eines Jahres (``statutory_vacation_minimum``)."""
    days: Decimal          # Anzeige: auf 0,1 kaufmännisch (R3-D-01)
    reason_code: str       # Schlüssel aus ``STATUTORY_VACATION_REASONS``
    exact: Decimal = Decimal('0')  # ungerundeter Wert (Vergleich in ``statutory_vacation_shortfall``)


# Begründungen der Warnung (Wortlaut im Hinweis; Handbuch „Urlaub ergänzen“).
STATUTORY_VACATION_REASONS = {
    "full_year": "ganzes Jahr beschäftigt: mindestens vier Wochen (§ 3 BUrlG)",
    "full_entry": ("Eintritt bis 30.06.: Wartezeit von sechs Monaten im Eintrittsjahr erfüllt, "
                   "voller gesetzlicher Jahresurlaub (§§ 3, 4 BUrlG)"),
    "full_exit": ("Austritt nach dem 30.06. nach erfüllter Wartezeit: voller gesetzlicher "
                  "Jahresurlaub (§ 5 Abs. 1 c BUrlG gilt nur bis 30.06.)"),
    "full_entry_exit": ("Eintritt bis 30.06. und Austritt nach erfüllter Wartezeit in der zweiten "
                        "Jahreshälfte: voller gesetzlicher Jahresurlaub (§§ 3–5 BUrlG)"),
    "partial_entry": ("Eintritt ab 01.07.: Wartezeit im Eintrittsjahr nicht erfüllt, Teilurlaub "
                      "1/12 je vollem Monat, Bruchteile ab 0,5 aufgerundet (§ 5 Abs. 1 a, Abs. 2 BUrlG)"),
    "partial_exit_waiting": ("Austritt vor erfüllter Wartezeit: Teilurlaub 1/12 je vollem Monat, "
                             "Bruchteile ab 0,5 aufgerundet (§ 5 Abs. 1 b, Abs. 2 BUrlG)"),
    "partial_exit_first_half": ("Austritt bis 30.06. nach erfüllter Wartezeit: Teilurlaub 1/12 je vollem "
                                "Monat, Bruchteile ab 0,5 aufgerundet (§ 5 Abs. 1 c, Abs. 2 BUrlG)"),
}


def statutory_vacation_minimum(
    db: Session,
    user: User,
    year: int,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Optional[StatutoryMinimum]:
    """R2-D-01: gesetzlicher Mindesturlaub des Jahres nach BUrlG §§ 3–5 — reine
    PRÜFfunktion, fließt in keine Rechnung ein (nur ``statutory_vacation_shortfall``).

    - § 3: 24 Werktage = 4 Wochen × Arbeitstage je Woche
      (``statutory_work_days_per_week``); wechseln die Arbeitstage im Fenster,
      nach Kalendertagen gemittelt.
    - § 4: der volle Anspruch entsteht erst NACH sechs Monaten Bestand — Wartezeit
      endet ``_months_later_minus_one_day(Eintritt, 6)``; ohne Eintrittsdatum gilt
      sie als erfüllt. Eintritt genau am 01.07. → Ende 31.12. → im Eintrittsjahr
      KEIN Vollurlaub (BAG 17.11.2015, 9 AZR 179/15, Leitsatz).
    - § 5 Abs. 1: 1/12 je vollem Monat des Bestehens im Jahr nur, wenn a) der
      volle Anspruch im Eintrittsjahr nicht mehr entsteht (Wartezeitende ≥ 31.12.),
      b) vor Entstehen des vollen Anspruchs ausgeschieden wird (Austritt ≤
      Wartezeitende), c) nach erfüllter Wartezeit bis einschließlich 30.06.
      ausgeschieden wird (BAG a. a. O.: Ausscheiden zum 30.06. = erste Hälfte).
      Sonst voller Anspruch, auch bei Ein- und Austritt im selben Jahr.
    - § 5 Abs. 2: nur beim Teilurlaub Bruchteile ab 0,5 auf volle Tage; kleinere
      Bruchteile bleiben stehen. Volle Ansprüche werden nicht gerundet (4,5-Tage-
      Woche → 18). Anzeige auf 0,1 kaufmännisch (Raster der App, R3-D-01: der
      gesetzliche Wert wird NICHT künstlich aufgerundet — 2/12 × 20 = 3,33 bleibt
      3,3 wie der anteilige Vertragswert; § 5 Abs. 2 rundet erst ab 0,5).

    ``None``: Jahr ganz außerhalb des Fensters oder kein Arbeitstag (Elternzeit,
    0-Stunden-Vertrag) — dann keine Warnung. Urlaub eines Vorarbeitgebers (§ 6)
    und Zusatzurlaub (SGB IX, JArbSchG, Tarif) kennt PraxisZeit nicht."""
    window = _entitlement_window(user, year)
    if window is None:
        return None
    window_start, window_end = window
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)  # F-026

    boundaries = sorted({c.effective_from for c in wh_changes
                         if window_start < c.effective_from <= window_end})
    weighted = Decimal('0')
    for seg_start, next_start in zip([window_start] + boundaries, boundaries + [None]):
        seg_end = next_start - timedelta(days=1) if next_start else window_end
        days = Decimal((seg_end - seg_start).days + 1)
        schedule = get_schedule_for_date(db, user, seg_start, wh_changes=wh_changes)
        weighted += statutory_work_days_per_week(schedule) * days
    work_days = weighted / Decimal((window_end - window_start).days + 1)
    full = STATUTORY_VACATION_WEEKS * work_days
    if full <= 0:
        return None

    fwd, lwd = user.first_work_day, user.last_work_day
    wait_end = _months_later_minus_one_day(fwd, 6) if fwd else None
    year_end = date(year, 12, 31)
    entered = bool(fwd and fwd.year == year)
    leaves = bool(lwd and lwd.year == year)
    if entered and wait_end >= year_end:
        reason = "partial_entry"                                         # § 5 Abs. 1 a
    elif leaves and wait_end is not None and lwd <= wait_end:
        reason = "partial_exit_waiting"                                  # b
    elif leaves and lwd <= date(year, 6, 30):
        reason = "partial_exit_first_half"                               # c
    elif entered and leaves:
        reason = "full_entry_exit"
    elif entered:
        reason = "full_entry"
    elif leaves:
        reason = "full_exit"
    else:
        reason = "full_year"
    if reason.startswith("partial"):
        value = full * Decimal(_full_months(window_start, window_end)) / Decimal('12')
        if value - int(value) >= Decimal('0.5'):
            value = Decimal(int(value) + 1)                              # § 5 Abs. 2
    else:
        value = full
    return StatutoryMinimum(value.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP), reason, value)


def statutory_minimum_vacation_days(
    db: Session,
    user: User,
    year: int,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Decimal:
    """Tageszahl von ``statutory_vacation_minimum`` (0 ohne Arbeitstage/außerhalb)."""
    minimum = statutory_vacation_minimum(db, user, year, wh_changes)
    return minimum.days if minimum else Decimal('0')


def _de_days(value: Decimal) -> str:
    text = f"{value:.1f}".replace(".", ",")
    return text[:-2] if text.endswith(",0") else text


def _de_day_count(value: Decimal) -> str:
    """„1 Tag“ / „3,3 Tage“ (R4-D-03)."""
    return "1 Tag" if value == 1 else f"{_de_days(value)} Tage"


def statutory_vacation_shortfall(
    db: Session,
    user: User,
    year: int,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Optional[Dict]:
    """R2-D-01 — DIE Regel der Mindesturlaub-Warnung (nur Verwaltung, nur Hinweis).

    Vergleicht den eingetragenen Jahresanspruch (``vacation_entitlement_days``:
    Vertrag + ergänzter Urlaub, ohne Übertrag) mit ``statutory_vacation_minimum``.
    ``None`` = keine Unterschreitung. Sonst die Felder der Warnung samt Text; das
    Frontend rechnet nichts nach. Ändert keine Zahl."""
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)  # F-026
    minimum = statutory_vacation_minimum(db, user, year, wh_changes)
    if minimum is None:
        return None
    entered = vacation_entitlement_days(db, user, year, wh_changes)
    # R3-D-01: gegen den UNGERUNDETEN gesetzlichen Wert vergleichen; eine Lücke unter
    # einem halben Rasterschritt (0,05) ist reine 0,1-Rundung des Anspruchs, keine
    # Unterschreitung (sonst „es fehlen 0,1 Tage“ bei 3,3 gegen 3,33). Der Vorschlag
    # rundet auf 0,1 AUF, damit er die Lücke sicher schließt.
    gap = minimum.exact - entered
    if gap < Decimal('0.05'):
        return None
    # R4-D-03: „fehlt“ = ANGEZEIGTER gesetzlicher Wert − eingetragen (sonst „3,3 gegen
    # 3,2 – es fehlen 0,2“). Er schließt die Lücke: danach bleibt höchstens die
    # Rundungslücke unter 0,05. Rückfall (eingetragen nicht im 0,1-Raster): aufrunden.
    missing = (minimum.days - entered).quantize(Decimal('0.1'), rounding=ROUND_CEILING)
    if missing <= 0 or entered + missing <= minimum.exact - Decimal('0.05'):
        missing = gap.quantize(Decimal('0.1'), rounding=ROUND_CEILING)
    reason = STATUTORY_VACATION_REASONS[minimum.reason_code]
    missing_text = "es fehlt 1 Tag" if missing == 1 else f"es fehlen {_de_days(missing)} Tage"
    text = (
        f"Urlaub {year}: eingetragen {_de_day_count(entered)}, gesetzlicher Mindesturlaub "
        f"{_de_day_count(minimum.days)} – {missing_text}. Grund: {reason}. "
        "Zusatzurlaub (z. B. Schwerbehinderung, Jugendliche, Tarifvertrag) und Urlaub eines "
        "früheren Arbeitgebers im selben Jahr (§ 6 BUrlG) kennt PraxisZeit nicht. "
        "Hinweis ohne Rechtsberatung."
    )
    return {
        "year": year,
        "entered_days": float(entered),
        "statutory_days": float(minimum.days),
        "missing_days": float(missing),
        "supplement_days": float(vacation_supplement_days(db, user, year)),
        "reason_code": minimum.reason_code,
        "reason": reason,
        "text": text,
    }


def statutory_vacation_warnings(
    db: Session,
    user: User,
    today: date,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
    closed_years: Optional[set] = None,
) -> List[Dict]:
    """R2-D-01: Warnungen für das laufende und das nächste Jahr, ohne Jahre mit
    Jahresabschluss (``closed_years_in_range``; ``closed_years`` = Preload)."""
    years = [today.year, today.year + 1]
    if closed_years is None:
        closed_years = set(closed_years_in_range(db, user.tenant_id, years))
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)  # F-026
    result = []
    for year in years:
        if year in closed_years:
            continue
        shortfall = statutory_vacation_shortfall(db, user, year, wh_changes)
        if shortfall:
            result.append(shortfall)
    return result


def get_vacation_account(
    db: Session,
    user: User,
    year: int,
    holidays: Optional[set] = None,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Dict:
    """
    Calculate vacation account for a given year.

    #204: ``holidays`` (das tenant+year-PublicHoliday-Datumsset) und ``wh_changes``
    (die WorkingHoursChange-Liste DIESES Users) sind optionale Preloads für den
    users-overview-Hot-Loop. Default ``None`` = wie bisher pro Aufruf querien →
    byte-identische Ergebnisse (Test ``test_calc_preload``).

    Returns:
        budget_hours: budget_hours = budget_days × Tagessoll des Snapshots am Stichtag
            (``_vacation_reference_daily_target``; informativ)
        budget_days: Anspruch (``vacation_entitlement_days``) + Übertrag
        entitlement_days: Anspruch des Jahres ohne Übertrag (anteilig je Vertragssegment)
        used_hours: Hours of vacation taken
        used_days: verbrauchte Urlaubstage = booked_days + taken_before_days
        booked_days: davon in PraxisZeit gebucht (samt Sondertagen, die Urlaub kosten)
        taken_before_days: davon vor dem Start von PraxisZeit genommen (#627)
        remaining_hours: Remaining vacation hours
        remaining_days: Remaining vacation days

    NOTE: Umrechnung Tage ↔ Stunden über das Tagessoll des Snapshots am Stichtag
    (``_vacation_reference_daily_target``).
    This ensures consistent display even if hours changed during the year.

    Args:
        db: Database session
        user: User object
        year: Year to calculate for

    Returns:
        Dict with vacation account details
    """
    # track_hours=False (leitende Angestellte, #191) means no Soll/Ist
    # tracking — ``counts_vacation_by_day_only``, Gesamtreview B11; NICHT ein
    # heute auf 0 stehendes Tagessoll (Elternzeit mit Stundenzählung zählt nur
    # Tage mit Soll laut Snapshot, Zweig weiter unten).
    # Such users still get a DAY-BASED vacation account — they are NOT shortcut
    # here. The pure day count happens further down (reine Tageszählung, hours
    # stay 0); the day-based budget below is shared with tracked users.
    # (Replaces the old F-046 "not applicable" zero shape, which made the
    # tagebasierte Budget-Check ins Leere laufen — Über-Buchung war möglich.)
    # Stundenfelder (informativ, Tage maßgeblich) rechnen mit dem Tagessoll des
    # Vertrags im berechneten JAHR, nicht mit dem heutigen Live-Wert der
    # User-Zeile (Ultrareview 2026-10-17): sonst zeigte das Konto eines
    # Vorjahres nach einem Wechsel in Elternzeit 0 h bzw. umgekehrt Stunden
    # für ein Jahr ohne Soll.
    # Teil A (Task 8): EIN Preload für die Tagesschleifen unten; der Modus des
    # Kontos (Stundenfelder, Sentinel ``track_hours``) folgt dem Snapshot am
    # Stichtag, der Verbrauch zählt jeden Tag in SEINEM Modus.
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)  # F-026
    # F077: Stichtag und Snapshot EINMAL — Stundenzählung und Umrechnungs-Tagessoll
    # stammen so sicher aus demselben Snapshot (auch um Mitternacht).
    ref_schedule = get_schedule_for_date(db, user, _vacation_reference_date(user, year), wh_changes=wh_changes)
    ref_tracked = ref_schedule.track_hours
    daily_target = _vacation_reference_daily_target(db, user, year, wh_changes, schedule=ref_schedule)

    # Fix #1: a year that lies ENTIRELY outside the employment window grants no
    # budget — and must not inherit a carryover either (double entitlement).
    year_outside_window = bool(
        (user.last_work_day and user.last_work_day.year < year)
        or (user.first_work_day and user.first_work_day.year > year)
    )
    # Teil A: Anspruch anteilig je Vertragssegment — EINE Rechenstelle.
    entitlement_days = vacation_entitlement_days(db, user, year, wh_changes)
    budget_days = entitlement_days
    # Add carryover vacation days from previous year — but only for a year the
    # employee was (at least partly) employed. An out-of-window year gets zero
    # budget and must not inherit a carryover either (Fix #1).
    if not year_outside_window:
        carryover = db.query(YearCarryover).filter(
            YearCarryover.tenant_id == user.tenant_id,  # F-026
            YearCarryover.user_id == user.id,
            YearCarryover.year == year,
        ).first()
        carryover_days = Decimal(str(carryover.vacation_days)) if carryover else Decimal('0')
        budget_days += carryover_days

    budget_hours = budget_days * daily_target

    # Calculate used vacation hours (F-033: sargable date range).
    # Only VACATION deducts the budget. PAID_LEAVE (#145) is paid leave like a
    # holiday and is intentionally NOT counted here, so a Betriebsferien booked
    # as bezahlte Freistellung leaves the vacation budget untouched.
    vacation_absences = db.query(Absence).filter(
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.user_id == user.id,
        Absence.type == AbsenceType.VACATION,
        date_in_year(Absence.date, year),
    ).all()
    # Audit 2026-07-31 (Fund B): #193-Beschaeftigungsfenster — dieselbe Funktion
    # wandte es bis hier DREIMAL an (Budget-Pro-rata oben, freie Sondertage in
    # beiden Zweigen unten) und auf der Schleife ueber die echten Urlaubszeilen
    # NICHT. Erreichbar im Regelbetrieb: ``admin_users.update_user`` setzt
    # ``last_work_day`` und raeumt KEINE Abwesenheiten ab — im Maerz Urlaub fuer
    # Juli genehmigt, im Mai Kuendigung zum 30.06. Das Budget wurde dann korrekt
    # auf 15 Tage anteilig gekuerzt, die fuenf Juli-Tage aber trotzdem als
    # verbraucht gezaehlt: Resturlaub 10 statt 15. Das ist die Grundlage der
    # Urlaubsabgeltung (§ 7 Abs. 4 BUrlG, also Geld) und geht ueber den
    # Jahresabschluss in den Uebertrag. Die Soll-Seite
    # (``get_monthly_target``) kannte das Fenster laengst — ein Monat, fuer den
    # gar kein Soll mehr entsteht, kann keinen Urlaub verbrauchen.
    # Der Filter steht VOR beiden Verbrauchszweigen (tracked + untracked/#191)
    # und speist auch ``existing_vacation_dates``; die Sondertags-Schleifen
    # darunter blenden dieselben Daten ueber ihre eigenen Fenster-Guards aus,
    # die Entdopplung bleibt also intakt.
    vacation_absences = [a for a in vacation_absences if _within_employment_window(user, a.date)]

    # #156/T2 — Tagesprinzip (§3 BUrlG, BAG): der Urlaubsverbrauch wird in
    # TAGEN gezählt, nicht als Stundensumme ÷ Durchschnitts-Tagessoll. Jeder
    # Urlaubstag zählt als Anteil seines EIGENEN Tagessolls (voller Tag = 1,0;
    # Halbtag = 0,5) — unabhängig vom Wochentag. Das verhindert, dass ein
    # Montag-Urlaub (z. B. 8h) mehr kostet als ein Dienstag-Urlaub (z. B. 3h)
    # bei ungleichmäßigem Tagesplan. Die Stundensumme bleibt nur informativ.
    # #394: config der Halbtags-Sondertage (24./31.12.) — ein Urlaubstag an einem
    # solchen Tag ist nur ein halber Arbeitstag und kostet daher 0,5 (§3 BUrlG).
    # Für alle anderen Tage bleibt der Faktor 1,0 → byte-identisch zur Altlogik.
    special_cfg_vac = special_days_service.get_special_day_config(db, user.tenant_id, year)
    holiday_dates_year = holidays if holidays is not None else _tenant_holiday_dates_in_year(
        db, user.tenant_id, year
    )
    used_hours = Decimal('0')
    used_days = Decimal('0')
    for a in vacation_absences:
        h = Decimal(str(a.hours))
        # R1-B2-01: eine Zeile, die nachträglich auf einem Feiertag oder einem
        # `free`-Sondertag liegt, kostet keinen Urlaub (§ 3 Abs. 2 BUrlG) — in
        # beiden Modi, auch keine (informativen) Stunden.
        weight = vacation_day_weight(a.date, holiday_dates_year, special_cfg_vac)
        if weight <= 0:
            continue
        schedule = get_schedule_for_date(db, user, a.date, wh_changes=wh_changes)
        if not schedule.track_hours:
            # #191/B11, Teil A: Tag ohne Stundenzählung — reine Tageszählung
            # (Halbtag 0,5, sonst 1,0; × 0,5 am Halbtags-Sondertag), keine Stunden.
            base = Decimal('0.5') if a.half_day else Decimal('1')
            used_days += base * weight
            continue
        used_hours += h
        dt_day = get_daily_target_for_date(user, a.date, schedule)
        # §3 BUrlG / Tagesprinzip: Urlaub an einem NICHT-Arbeitstag des MA
        # (dt_day == 0, z. B. Di/Do bei einer Mo/Mi/Fr-Kraft) verbraucht 0 Urlaubs-
        # tage — das Überspringen ist gewollt, KEIN Buchungsverlust (Funktions-
        # Review 2026-06-17 verifiziert).
        if dt_day > 0:
            if a.half_day is None:
                # #205: Legacy-Row (vor dem half_day-Feld) — tagebasierte Info
                # fehlt, daher wie bisher Stunden ÷ (live) Tagessoll. Das driftet
                # nur im seltenen Fall einer NACHTRAEGLICHEN WorkingHoursChange auf
                # ein bereits gebuchtes Datum (ohne gespeicherte Buchungszeit nicht
                # rekonstruierbar — bewusst kein unzuverlaessiges Raten).
                used_days += (h / Decimal(str(dt_day)))
            else:
                # #205: tagebasiert (Voll-Tag 1,0; Halbtag 0,5) — unabhaengig von
                # spaeteren Aenderungen des Tagessolls (kein Drift mehr).
                # #394: × 0,5 an einem Halbtags-Sondertag (zentraler Helper).
                base = Decimal('0.5') if a.half_day else Decimal('1')
                used_days += base * weight

    # #146: a special day (24./31.12.) configured as `free` + counts_as_vacation
    # consumes one vacation day too. We account for it non-invasively here
    # (no generated Absence rows): each such day is one full vacation day,
    # unless the employee already has a real VACATION absence on that day
    # (already counted above) or it falls outside their employment window.
    # Weekends / existing holidays are excluded inside the helper.
    # R1-B2-01: eine echte Urlaubszeile auf einem `free`-Tag zählt oben 0
    # (``vacation_day_weight``) — der Tag kostet hier genau einmal, mit oder
    # ohne Zeile (vorher: Zeile zählte, Tag hier übersprungen; nach der
    # Umstellung auf `free` ohne counts_as_vacation kostete die Zeile weiter).
    deduction_dates = special_days_service.vacation_deduction_dates_for_year(
        db, user.tenant_id, year, holiday_dates_year
    )

    for d in deduction_dates:
        if user.first_work_day and d < user.first_work_day:
            continue
        if user.last_work_day and d > user.last_work_day:
            continue
        schedule = get_schedule_for_date(db, user, d, wh_changes=wh_changes)
        if not schedule.track_hours:
            # #189/#191, Teil A: ohne Stundenzählung zählt der Tag 1, ohne Stunden.
            used_days += Decimal('1')
            continue
        dt_day = get_daily_target_for_date(user, d, schedule)
        if dt_day <= 0:
            continue
        used_hours += Decimal(str(dt_day))
        used_days += Decimal('1')  # ein freier Sondertag = 1 Urlaubstag

    # #627: vor dem Start von PraxisZeit genommene Tage sind Verbrauch wie
    # gebuchter Urlaub (Stunden mit demselben Tagessoll wie ``budget_hours``).
    booked_days = used_days
    taken_before_days = vacation_taken_before_days(db, user, year)
    used_days += taken_before_days
    used_hours += taken_before_days * daily_target

    # #189 / leitende Angestellte: ohne Stundenzählung (track_hours=False laut
    # Snapshot am Stichtag, Teil A) — alle Stundenfelder 0, Budget (budget_days)
    # wie bei jedem MA (Pro-rata + Übertrag, „sonst wie ein normaler MA").
    # Der Tagesverbrauch oben zählt jeden Tag in seinem eigenen Modus.
    if not ref_tracked:
        return {
            "budget_hours": 0.0,
            "budget_days": float(budget_days),
            "entitlement_days": float(entitlement_days),
            "used_hours": 0.0,
            "used_days": float(used_days.quantize(Decimal('0.1'))),
            "booked_days": float(booked_days.quantize(Decimal('0.1'))),
            "taken_before_days": float(taken_before_days),
            "taken_before_hours": 0.0,
            "remaining_hours": 0.0,
            "remaining_days": float((budget_days - used_days).quantize(Decimal('0.1'))),
            "track_hours": False,  # sentinel for callers (hide hours columns)
        }

    # Calculate remaining — days are authoritative (Tagesprinzip); hours informativ.
    remaining_days = budget_days - used_days
    remaining_hours = budget_hours - used_hours
    if daily_target <= 0:
        # Review-Fund zu B11: mit Stundenzählung, aber im Jahr 0 h Tagessoll
        # (Elternzeit) lassen sich die Tage nicht in Stunden umrechnen
        # (budget_hours = Tage × 0). Gebuchte Stunden davon abzuziehen ergäbe
        # „Urlaub Rest (Std): −8,00" neben offenen Tagen in den Datei-Exporten
        # (lesen die Felder ungeprüft). Stundenfelder wie vor B11 bei 0; die
        # Tage (maßgeblich) kommen aus der Snapshot-Zählung oben.
        used_hours = Decimal('0')
        remaining_hours = Decimal('0')

    return {
        "budget_hours": float(budget_hours.quantize(Decimal('0.01'))),
        "budget_days": float(budget_days),
        "entitlement_days": float(entitlement_days),
        "used_hours": float(used_hours.quantize(Decimal('0.01'))),
        "used_days": float(used_days.quantize(Decimal('0.1'))),
        "booked_days": float(booked_days.quantize(Decimal('0.1'))),
        "taken_before_days": float(taken_before_days),
        "taken_before_hours": float((taken_before_days * daily_target).quantize(Decimal('0.01'))),
        "remaining_hours": float(remaining_hours.quantize(Decimal('0.01'))),
        "remaining_days": float(remaining_days.quantize(Decimal('0.1'))),
        "track_hours": True,
    }


def _request_year_info(db: Session, tenant_id, year: int, year_cache: Optional[dict]) -> dict:
    """Je (Mandant, Jahr) einmal geladen: Feiertage, 'free'-Sondertage und die
    Sondertags-Config. ``year_cache`` ist ein optionaler, vom Aufrufer gehaltener
    Dict (der Antrags-Enricher listet bis zu 500 Antraege — ohne Cache liefen je
    Antrag mehrere Abfragen auf dieselben Jahres-Daten)."""
    key = (str(tenant_id), year)
    if year_cache is not None and key in year_cache:
        return year_cache[key]
    # F-026 + CLAUDE.md PublicHoliday-Regel: Feiertage IMMER tenant-gefiltert.
    holidays = {
        h.date for h in db.query(PublicHoliday).filter(
            PublicHoliday.year == year,
            PublicHoliday.tenant_id == tenant_id,
        ).all()
    }
    info = {
        "holidays": holidays,
        # AC-11: 'free'-Sondertage (24./31.12.) sind soll-frei wie Feiertage.
        "free_special": special_days_service.free_special_days_in_range(
            db, tenant_id, date(year, 1, 1), date(year, 12, 31)
        ),
        "special_cfg": special_days_service.get_special_day_config(db, tenant_id, year),
    }
    if year_cache is not None:
        year_cache[key] = info
    return info


def request_workday_candidates(
    db: Session,
    tenant_id,
    start: date,
    end: date,
    year_cache: Optional[dict] = None,
) -> List[date]:
    """#496: die Kandidaten-Tage eines Urlaubs-/Abwesenheitszeitraums — Mo–Fr
    ohne gesetzliche Feiertage und ohne 'free'-Sondertage (AC-11), aufsteigend.

    Das ist die ERSTE Haelfte der Regel, nach der ein Antrag gebucht wird
    (``admin_vacations.review_vacation_request``: genau diese Tage bekommen eine
    Abwesenheit, sofern die Person dort arbeitet). Ob ein Kandidat fuer DIESE
    Person ein Arbeitstag ist, entscheidet danach :func:`vacation_day_cost_by_year`
    (Tagessoll laut Snapshot je Datum > 0, #431).
    Mandanten-, nicht personenbezogen: das Beschaeftigungsfenster prueft der
    Aufrufer.
    """
    excluded: set = set()
    for year in range(start.year, end.year + 1):
        info = _request_year_info(db, tenant_id, year, year_cache)
        excluded |= info["holidays"]
        excluded |= info["free_special"]
    result: List[date] = []
    cur = start
    while cur <= end:
        if cur.weekday() < 5 and cur not in excluded:
            result.append(cur)
        cur += timedelta(days=1)
    return result


def vacation_day_costs(
    db: Session,
    user: User,
    dates: List[date],
    half_day: bool,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
    year_cache: Optional[dict] = None,
) -> Dict[date, Decimal]:
    """#496: was die Buchung dieser Kandidaten-Tage im Urlaubskonto kostet, je
    zählendem Tag — tagebasiert (Tagesprinzip §3 BUrlG).

    DIE eine Regel fuer die Budget-Vorpruefungen der Antragspfade (Anlegen,
    Bearbeiten, Genehmigen) UND fuer die Anzeige „Arbeitstage" am Antrag
    (:func:`request_day_count`). Vorher stand die Anzeige als eigene, stumpfe
    Mo–Fr-Zaehlung daneben (``count_workdays``) und widersprach bei jeder
    Teilzeitkraft mit Tagesplan dem, was die Genehmigung danach verbrauchte.

    - ein Tag zaehlt nur, wenn die Buchungsschleife der Genehmigung ihn bucht:
      Tagessoll laut dem zum Datum aufgeloesten Snapshot > 0 (#431),
      ``track_hours=False`` zaehlt jeden Werktag (#191);
    - Halbtags-Antrag = 0,5 je Tag (#167);
    - ein als „halber Feiertag" eingestellter 24./31.12. kostet nur die Haelfte
      (``half_special_day_weight``, #394).

    Ob ein Tag zaehlt, entscheidet :func:`is_vacation_billable_day` — woertlich
    die Ueberspring-Bedingung der Buchungsschleifen (``hours_for_day == 0 and
    track_hours``) fuer jeden Typ ausser OVERTIME im gleichmaessigen Modus; auch
    dort zaehlt ``absence_days`` einen Tag mit Tagessoll 0 als 0 Tage. Das gilt
    ebenso in einem Zeitraum mit 0 Wochenstunden (Schema ``ge=0``, z. B.
    Elternzeit) — dort zeigte die Anzeige frueher „5 Tage", gebucht wurde nichts,
    und die Vorpruefung verlangte Budget fuer nie verbrauchte Tage (Review
    496-R1, Gesamtreview 1.20 B5).

    Exakt die Regel von ``get_vacation_account.used_days`` fuer die danach
    gebuchten Zeilen. Nicht zaehlende Tage fehlen im Ergebnis.
    """
    base = Decimal('0.5') if half_day else Decimal('1')
    costs: Dict[date, Decimal] = {}
    for d in dates:
        if not is_vacation_billable_day(db, user, d, wh_changes=wh_changes):
            continue
        info = _request_year_info(db, user.tenant_id, d.year, year_cache)
        # R1-B2-01: dieselbe Tagesregel wie das Konto (Feiertag/`free` = 0).
        costs[d] = base * vacation_day_weight(d, info["holidays"], info["special_cfg"])
    return costs


def sum_by_year(costs: Dict[date, Decimal]) -> Dict[int, Decimal]:
    """Tageskosten je Kalenderjahr; Jahre ohne Tag fehlen."""
    result: Dict[int, Decimal] = {}
    for d, cost in costs.items():
        result[d.year] = result.get(d.year, Decimal('0')) + cost
    return result


def vacation_day_cost_by_year(
    db: Session,
    user: User,
    dates: List[date],
    half_day: bool,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
    year_cache: Optional[dict] = None,
) -> Dict[int, Decimal]:
    """:func:`vacation_day_costs`, je Kalenderjahr summiert."""
    return sum_by_year(vacation_day_costs(
        db, user, dates, half_day, wh_changes=wh_changes, year_cache=year_cache))


def closure_days_convertible_to_overtime(
    db: Session,
    user: User,
    year: int,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Decimal:
    """R1-B2-E1: Urlaubstage der Betriebsferien-Zeilen im Jahr, die der #314-Re-Split
    (``closure_split_service.resplit_year_closures``) in Überstundenausgleich
    verschieben kann, wenn der Privaturlaub das Budget braucht — 0 bei
    ausgeschaltetem ``closure_overtime_after_vacation``.

    §9.4: der Re-Split zieht den privaten Urlaub VORWEG vom Jahresbudget ab, die
    Schließtage nehmen nur den Rest. Die Vorprüfung des Privaturlaubs zählte die
    schon gebuchten Schließtage aber als Verbrauch: erst Betriebsferien, dann
    Privaturlaub → 400, umgekehrt angenommen. Gezählt wird genau, was der Walk
    des Re-Splits auf OVERTIME setzen darf: VACATION-Zeile einer Schließung im
    Beschäftigungsfenster, an einem Tag mit Stundenzählung und Tagessoll > 0, mit
    ihren Tageskosten (``vacation_day_weight``). Tage ohne Stundenzählung haben
    kein Überstundenkonto, bleiben Urlaub und zählen weiter."""
    return _split_closure_days(db, user, year, AbsenceType.VACATION, wh_changes)


def _split_closure_days(
    db: Session,
    user: User,
    year: int,
    booked_as: AbsenceType,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Decimal:
    """Urlaubstage der Schließtage, die der #314-Re-Split umbuchen kann und die
    gerade auf ``booked_as`` stehen (Urlaub oder Überstundenausgleich)."""
    if not settings_service.get_bool_setting(
        db, "closure_overtime_after_vacation", user.tenant_id, False
    ):
        return Decimal('0')
    rows = db.query(Absence).filter(
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.user_id == user.id,
        Absence.type == booked_as,
        Absence.closure_id.isnot(None),
        date_in_year(Absence.date, year),
    ).all()
    if not rows:
        return Decimal('0')
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)
    holiday_dates = _tenant_holiday_dates_in_year(db, user.tenant_id, year)
    special_cfg = special_days_service.get_special_day_config(db, user.tenant_id, year)
    total = Decimal('0')
    for a in rows:
        if not _within_employment_window(user, a.date):
            continue
        weight = vacation_day_weight(a.date, holiday_dates, special_cfg)
        if weight <= 0:
            continue
        schedule = get_schedule_for_date(db, user, a.date, wh_changes=wh_changes)
        if not schedule.track_hours:
            continue
        if get_daily_target_for_date(user, a.date, schedule) <= 0:
            continue
        total += weight
    return total


def _rest_after(db: Session, user: User, year: int, remaining: Decimal, delta: Decimal,
                wh_changes: Optional[List[WorkingHoursChange]]) -> Decimal:
    """Resturlaub des Jahres, nachdem ``delta`` Tage gebucht (+) oder frei (−) wurden.

    #314: Was über den Rest hinausgeht, deckt die Umbuchung von Schließtagen in
    Überstundenausgleich (kein Minus); frei werdende Tage gehen umgekehrt zuerst an
    Schließtage, die schon Überstundenausgleich sind."""
    if delta > 0:
        return max(remaining - delta, min(remaining, Decimal('0')))
    if delta < 0:
        return remaining - delta - min(
            -delta, _split_closure_days(db, user, year, AbsenceType.OVERTIME, wh_changes))
    return remaining


def takes_provisional_carryover(year: int) -> bool:
    """#627: Der Rest des Vorjahres zählt vorläufig im laufenden und im nächsten Jahr, und
    im gerade beendeten Jahr weiter wie bis zum 31.12. — sonst sänken die Grenzen und
    kippten Schließtage (#314) allein durch den Jahreswechsel."""
    return year - today_local().year in (-1, 0, 1)


def provisional_carryover(
    db: Session,
    user: User,
    year: int,
    delta: Decimal = Decimal('0'),
    wh_changes: Optional[List[WorkingHoursChange]] = None,
    incomplete_users: Optional[set] = None,
) -> tuple:
    """#627: ``(Tage, noch offen)`` — der Rest des Vorjahres, der im Jahr ``year`` schon
    vor dem Jahresabschluss zählt. Dieselbe Zahl, die der Abschluss danach festschreibt
    (``remaining_days`` des Vorjahres, auch ein Minus), damit sich nichts verschiebt.

    Nur in den Jahren aus :func:`takes_provisional_carryover`, solange das Vorjahr offen
    ist und die Person keinen Übertrag für ``year`` hat; nie aus einem Jahr, das
    PraxisZeit für sie nicht kennt (:func:`created_after_year`, auch bei einer
    gespeicherten Angabe 0). ``delta`` = Tage, die derselbe Antrag im Vorjahr
    kostet (+) oder frei macht (−). ``noch offen`` heißt: angerechnet wird nichts, weil
    für das Vorjahr die Angabe zum Urlaub vor dem Start fehlt
    (:func:`vacation_start_gap_user_ids`; ``incomplete_users`` = deren Ergebnis als Preload)."""
    nothing = Decimal('0'), False
    previous = year - 1
    if not takes_provisional_carryover(year):
        return nothing
    if _entitlement_window(user, year) is None or _entitlement_window(user, previous) is None:
        return nothing
    if created_after_year(user, previous):
        return nothing
    if db.query(YearCarryover.id).filter(
        YearCarryover.tenant_id == user.tenant_id,  # F-026
        YearCarryover.user_id == user.id,
        YearCarryover.year == year,
    ).first() is not None or closed_years_in_range(db, user.tenant_id, [previous]):
        return nothing
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)  # F-026
    if incomplete_users is None:
        incomplete_users = vacation_start_gap_user_ids(
            db, user.tenant_id, previous, users=[user], wh_by_user={user.id: wh_changes})
    if user.id in incomplete_users:
        return Decimal('0'), True
    remaining = Decimal(str(
        get_vacation_account(db, user, previous, wh_changes=wh_changes)["remaining_days"]))
    rest = _rest_after(db, user, previous, remaining, delta, wh_changes)
    if rest < 0:
        # Tage, die das Vorjahr selbst nur aus SEINEM offenen Vorjahr geliehen hat, sind
        # kein Minus. Ein ungenutzter Rest aus dem vorletzten Jahr zählt hier nicht mit.
        borrowed, _ = provisional_carryover(db, user, previous, wh_changes=wh_changes)
        rest += min(borrowed, -rest)
    return rest, False


def _days_lent_to_next_year(
    db: Session,
    user: User,
    year: int,
    delta: Decimal,
    wh_changes: List[WorkingHoursChange],
    onward: bool = True,
) -> Decimal:
    """#627: Privaturlaub des Folgejahres, den dessen eigener Anspruch nicht deckt — er
    kommt aus ``year`` und lässt sich dort nicht noch einmal verplanen. Der Übertrag des
    Folgejahres zählt bewusst nicht als eigener Anspruch: So gilt die Regel vor und nach
    dem Jahresabschluss gleich. ``delta`` wie in :func:`vacation_limits`.

    ``onward``: Was das Folgejahr selbst schon an das übernächste verliehen hat, zählt
    dort wie Verbrauch (ein Schritt genügt, weiter voraus zählt kein vorläufiger Rest)."""
    next_year = year + 1
    if _entitlement_window(user, next_year) is None:
        return Decimal('0')
    lent_on = _days_lent_to_next_year(
        db, user, next_year, Decimal('0'), wh_changes, onward=False) if onward else Decimal('0')
    account = get_vacation_account(db, user, next_year, wh_changes=wh_changes)
    shortage = (Decimal(str(account["used_days"])) + delta + lent_on
                - Decimal(str(account["entitlement_days"])))
    if shortage <= 0:
        return Decimal('0')
    if not lent_on:  # sonst hält die #314-Aufteilung nichts frei, siehe vacation_limits
        shortage -= closure_days_convertible_to_overtime(db, user, next_year, wh_changes)
        if shortage <= 0:
            return Decimal('0')
    private = [a for a in db.query(Absence).filter(
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.user_id == user.id,
        Absence.type == AbsenceType.VACATION,
        Absence.closure_id.is_(None),
        date_in_year(Absence.date, next_year),
    ).all() if _within_employment_window(user, a.date)]
    private_days = absence_days(db, user, private, wh_changes=wh_changes) + delta + lent_on
    return max(Decimal('0'), min(private_days, shortage))


class VacationLimits(NamedTuple):
    """#627: woraus sich die Grenze für Privaturlaub eines Jahres zusammensetzt."""
    remaining: Decimal               # Resturlaub laut Konto
    convertible_closure: Decimal     # Schließtage, die Überstundenausgleich werden können (#314);
    #                                  0, sobald etwas für das Folgejahr verplant ist
    provisional_carryover: Decimal   # voraussichtlicher Übertrag aus dem offenen Vorjahr
    carryover_pending: bool          # Vorjahresrest wird noch nicht angerechnet (Angabe fehlt)
    reserved_for_next_year: Decimal  # schon im Folgejahr verplant

    @property
    def available(self) -> Decimal:
        return (self.remaining + self.convertible_closure + self.provisional_carryover
                - self.reserved_for_next_year)


def vacation_limits(
    db: Session,
    user: User,
    year: int,
    delta_by_year: Optional[Dict[int, Decimal]] = None,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
    account: Optional[Dict] = None,
) -> VacationLimits:
    """R1-B2-E1/#627: wie viele Tage PRIVATER Urlaub das Jahr noch kosten darf. EINE
    Rechnung für die Prüfungen (:func:`vacation_budget_shortfall`), die Planungskarte
    und die Antragsvorschau; schreibt nichts.

    ``delta_by_year``: was derselbe Antrag je Jahr kostet (+) oder frei macht (−). Es
    wirkt nur aus den NACHBARjahren auf die Grenze; die Kosten im Jahr selbst zieht der
    Aufrufer ab. ``account`` = bereits berechnetes Konto des Jahres.

    #314 an: Schließtage, die der Re-Split danach in Überstundenausgleich verschiebt,
    zählen nicht gegen den Privaturlaub — nach Buchung und Re-Split steht dasselbe Konto
    wie in umgekehrter Reihenfolge. Ist schon etwas ans Folgejahr verliehen, zählen sie
    nicht: Die Aufteilung gibt jeden freien Tag zuerst den Schließtagen und hielte den
    verliehenen nicht frei."""
    delta = delta_by_year or {}
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)  # F-026
    if account is None:
        account = get_vacation_account(db, user, year, wh_changes=wh_changes)
    carryover, pending = provisional_carryover(
        db, user, year, Decimal(delta.get(year - 1, 0)), wh_changes)
    lent = _days_lent_to_next_year(db, user, year, Decimal(delta.get(year + 1, 0)), wh_changes)
    return VacationLimits(
        remaining=Decimal(str(account["remaining_days"])),
        convertible_closure=(Decimal('0') if lent > 0 else
                             closure_days_convertible_to_overtime(db, user, year, wh_changes)),
        provisional_carryover=carryover,
        carryover_pending=pending,
        reserved_for_next_year=lent,
    )


def private_vacation_available_days(
    db: Session,
    user: User,
    year: int,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
    delta_by_year: Optional[Dict[int, Decimal]] = None,
) -> float:
    """Grenze der Privaturlaubs-Vorprüfungen in Tagen (:func:`vacation_limits`)."""
    return float(vacation_limits(db, user, year, delta_by_year, wh_changes=wh_changes).available)


def vacation_budget_shortfall(
    db: Session,
    user: User,
    cost_by_year: Dict[int, Decimal],
    wh_changes: Optional[List[WorkingHoursChange]] = None,
) -> Optional[tuple]:
    """Erstes Kalenderjahr (aufsteigend), dessen Kosten die Grenze uebersteigen
    (:func:`vacation_limits`), als ``(jahr, verfuegbare_tage)`` — sonst ``None``.

    Die eine Budget-Pruefung aller Urlaubs-Vorpruefungen (Direktbuchung, Antrag
    anlegen/bearbeiten, Antrags-Genehmigung, Aenderungsantrag); die Kosten kommen
    aus :func:`vacation_day_costs`. Negative Kosten sind Tage, die derselbe Antrag
    in dem Jahr frei macht (Verschieben, #627). Geprueft wird nur ein Jahr, in
    dem die Buchung tatsaechlich etwas kostet (Gesamtreview 1.20 B5, Nachzug):
    vorher lief die Schleife ueber jedes Jahr des Zeitraums und verglich dort
    ``0 > Resturlaub`` — ein Resturlaub im Minus (zulaessig: Betriebsferien
    buchen bewusst ohne Deckel, Fix #6) sperrte damit eine Buchung, die in
    diesem Jahr nichts verbraucht (Zeitraum mit 0 Wochenstunden ueber den
    Jahreswechsel). Der Einzeltag-Check des Aenderungsantrags prueft ebenso nur
    bei Kosten > 0.
    """
    for year in sorted(cost_by_year):
        needed = float(cost_by_year[year])
        if needed <= 1e-9:
            continue
        available = private_vacation_available_days(
            db, user, year, wh_changes=wh_changes, delta_by_year=cost_by_year)
        if needed > available + 1e-9:
            return year, available
    return None


def request_day_count(
    db: Session,
    user: User,
    start: date,
    end: date,
    half_day: bool,
    wh_changes: Optional[List[WorkingHoursChange]] = None,
    year_cache: Optional[dict] = None,
) -> Decimal:
    """#496: die Tage, die ein Antrag ``start``…``end`` die Person kostet — die
    Zahl hinter „Arbeitstage" in der Admin-Antragsliste und hinter dem Zeitraum
    in „Meine Anträge".

    Gleiche Quelle wie Buchung und Budget-Vorpruefung (Kandidaten-Tage +
    :func:`vacation_day_cost_by_year`), plus das #193-Beschaeftigungsfenster:
    ein offener Antrag kann aelter sein als ein spaeter gesetzter Austritt, und
    Tage ausserhalb des Fensters zaehlt das Urlaubskonto nicht (Audit
    2026-07-31, Fund B). In den Vorpruefungen ist das Fenster bereits per 400
    vorweg gesperrt, dort waere der Filter wirkungslos.

    Fuer jeden Antragstyp dieselbe Zahl: auch Fortbildung/Sonstiges bucht nur
    die Arbeitstage der Person, und ``absence_days`` zaehlt sie in den
    Berichten mit demselben Halbtags-/Sondertagsgewicht.
    """
    dates = [
        d for d in request_workday_candidates(db, user.tenant_id, start, end, year_cache=year_cache)
        if _within_employment_window(user, d)
    ]
    cost = vacation_day_cost_by_year(
        db, user, dates, half_day, wh_changes=wh_changes, year_cache=year_cache
    )
    return sum(cost.values(), Decimal('0'))


def vacation_day_contribution(db: Session, user: User, d: date, half_day,
                              wh_changes=None, special_cfg=None, holiday_dates=None) -> float:
    """Fix #4: tagebasierter Urlaubsverbrauch EINES VACATION-Tags am Datum ``d``,
    exakt nach der Regel in ``get_vacation_account``: ohne Stundenzählung
    (``counts_vacation_by_day_only``, allein ``track_hours=False``, B11) →
    0,5/1,0; sonst Tagessoll-des-Tages ≤ 0 → 0, sonst 0,5 (Halbtag)
    bzw. 1,0 (voller Tag). ``half_day=None`` (Legacy/CR-Default) zählt als voller
    Tag (ein CR bucht ganztags). Wird für den Netto-Neuverbrauch-Vergleich im
    UPDATE-Budget-Check verwendet und (Gesamtreview 1.20 B5) für die
    Budget-Prüfung im CREATE-Zweig — beide Zweige legen die Zeile in jedem Fall
    an, verlangt wird also genau, was das Konto für sie zählt."""
    # #394: an einem Halbtags-Sondertag (24./31.12.) kostet der Urlaubstag 0,5 —
    # exakt wie get_vacation_account/absence_days (zentraler Helper).
    # ``wh_changes``/``special_cfg`` (Konfiguration des Jahres von ``d``) darf ein
    # Aufrufer mit vielen Tagen vorab laden (N+1, Folgeaufgabe 1.26.0).
    _cfg = (special_cfg if special_cfg is not None
            else special_days_service.get_special_day_config(db, user.tenant_id, d.year))
    # R1-B2-01: Feiertag/`free`-Sondertag = 0 wie im Konto (``holiday_dates``
    # = Feiertage des Jahres von ``d``, optional vorab geladen).
    _hol = (holiday_dates if holiday_dates is not None
            else _tenant_holiday_dates_in_year(db, user.tenant_id, d.year))
    weight = float(vacation_day_weight(d, _hol, _cfg))
    if weight <= 0:
        return 0.0
    # EIN Preload der Verlaufszeilen fuer Modus und Tagessoll (statt zweier Aufloesungen).
    if wh_changes is None:
        wh_changes = user_wh_changes(db, user)
    if counts_vacation_by_day_only(db, user, d, wh_changes):  # #191, Gesamtreview B11; Teil A: je Tag
        return (0.5 if half_day else 1.0) * weight
    dt = get_daily_target_for_date(user, d, get_schedule_for_date(db, user, d, wh_changes))
    if dt <= 0:
        return 0.0
    return (0.5 if half_day else 1.0) * weight


def _pending_change_request_vacation_days(db: Session, user: User, year: int) -> Decimal:
    """#585: Urlaubstage, die offene Änderungsanträge auf Abwesenheiten
    (``entry_kind="absence"``) im Jahr ``year`` zusätzlich kosten würden.

    Dieselbe Rechnung wie die Budget-Prüfung der Genehmigung
    (``admin_change_requests.review_change_request``):
    - CREATE mit Typ Urlaub: der Tag nach :func:`vacation_day_contribution`
      (ein CR kennt keinen Halbtag, also voller Tag).
    - UPDATE: Netto-Neuverbrauch = Verbrauch nach der Änderung − was die
      bestehende Abwesenheit im Jahr schon zählt; nur positive Werte, ein
      Antrag gibt erst mit der Genehmigung Tage frei.
    - DELETE: 0 (gibt erst mit der Genehmigung frei).
    Tage, die die Genehmigung ablehnt (Feiertag, soll-freier Sondertag,
    außerhalb des Beschäftigungsfensters), zählen 0.
    """
    from app.models.change_request import ChangeRequest, ChangeRequestStatus, ChangeRequestType

    crs = db.query(ChangeRequest).filter(
        ChangeRequest.tenant_id == user.tenant_id,  # F-026
        ChangeRequest.user_id == user.id,
        ChangeRequest.entry_kind == "absence",
        ChangeRequest.status == ChangeRequestStatus.PENDING,
        ChangeRequest.request_type.in_([ChangeRequestType.CREATE, ChangeRequestType.UPDATE]),
    ).all()
    if not crs:
        return Decimal('0')

    # Alles Nötige EINMAL laden (vorher je Antrag: Abwesenheit, Feiertag,
    # Sondertage, Sondertag-Konfiguration, Vertragsverlauf — N+1).
    absence_ids = {cr.absence_id for cr in crs if cr.absence_id}
    create_dates = {
        cr.proposed_date for cr in crs
        if cr.request_type == ChangeRequestType.CREATE and cr.proposed_date
        and cr.proposed_absence_type == AbsenceType.VACATION.value
    }
    absences_by_id: Dict = {}
    occupied_dates: set = set()
    if absence_ids or create_dates:
        conds = []
        if absence_ids:
            conds.append(Absence.id.in_(absence_ids))
        if create_dates:
            conds.append(Absence.date.in_(create_dates))
        for a in db.query(Absence).filter(
            Absence.tenant_id == user.tenant_id,  # F-026
            Absence.user_id == user.id,
            or_(*conds),
        ).all():
            absences_by_id[a.id] = a
            occupied_dates.add(a.date)
    year_start, year_end = date(year, 1, 1), date(year, 12, 31)
    holiday_dates = {
        h for (h,) in db.query(PublicHoliday.date).filter(
            PublicHoliday.tenant_id == user.tenant_id,  # F-026
            PublicHoliday.date >= year_start,
            PublicHoliday.date <= year_end,
        ).all()
    }
    free_days = set(special_days_service.free_special_days_in_range(
        db, user.tenant_id, year_start, year_end))
    special_cfg = special_days_service.get_special_day_config(db, user.tenant_id, year)
    wh_changes = user_wh_changes(db, user)  # F-026

    def _bookable_vacation_day(d: date) -> bool:
        if d.year != year or not _within_employment_window(user, d):
            return False
        return d not in holiday_dates and d not in free_days

    def _contribution(d: date, half_day) -> float:
        # Nur Tage in ``year`` (``_bookable_vacation_day`` bzw. ``absence.date.year``).
        return vacation_day_contribution(db, user, d, half_day,
                                         wh_changes=wh_changes, special_cfg=special_cfg,
                                         holiday_dates=holiday_dates)

    total = Decimal('0')
    for cr in crs:
        if cr.request_type == ChangeRequestType.CREATE:
            if cr.proposed_absence_type != AbsenceType.VACATION.value or not cr.proposed_date:
                continue
            # Steht am Tag schon eine Abwesenheit, kostet der Antrag nichts: die
            # Genehmigung verknüpft bei gleichem Typ nur und lehnt einen anderen
            # Typ mit 409 ab (Release-Review 1.26.0).
            if cr.proposed_date in occupied_dates:
                continue
            if _bookable_vacation_day(cr.proposed_date):
                total += Decimal(str(_contribution(cr.proposed_date, False)))
            continue
        absence = absences_by_id.get(cr.absence_id) if cr.absence_id else None
        if absence is None:
            continue
        target_type = cr.proposed_absence_type or absence.type.value
        target_date = cr.proposed_date or absence.date
        post = 0.0
        if target_type == AbsenceType.VACATION.value and _bookable_vacation_day(target_date):
            post = _contribution(target_date, absence.half_day)
        current = 0.0
        # Eine Urlaubszeile außerhalb des Beschäftigungsfensters zählt das
        # Konto nicht (get_vacation_account) — sie gibt also nichts frei.
        if (absence.type == AbsenceType.VACATION and absence.date.year == year
                and _within_employment_window(user, absence.date)):
            current = _contribution(absence.date, absence.half_day)
        if post - current > 1e-9:
            total += Decimal(str(post - current))
    return total


def _pending_vacation_days(db: Session, user: User, year: int,
                           wh_changes: List[WorkingHoursChange]) -> Decimal:
    """#585: Urlaubstage der offenen Anträge im Jahr — Urlaubsanträge nach der Regel der
    Antrags-Vorprüfung (``request_workday_candidates`` + Beschäftigungsfenster +
    :func:`vacation_day_cost_by_year`, #496), nur der Anteil in ``year``, dazu offene
    Änderungsanträge auf Abwesenheiten (:func:`_pending_change_request_vacation_days`)."""
    from app.models.vacation_request import VacationRequest, VacationRequestStatus

    year_start, year_end = date(year, 1, 1), date(year, 12, 31)
    pending = db.query(VacationRequest).filter(
        VacationRequest.tenant_id == user.tenant_id,  # F-026
        VacationRequest.user_id == user.id,
        VacationRequest.status == VacationRequestStatus.PENDING.value,
        VacationRequest.absence_type == "vacation",
        VacationRequest.date <= year_end,
    ).all()
    year_cache: dict = {}
    pending_days = Decimal('0')
    for vr in pending:
        end = vr.end_date or vr.date
        if end < year_start:
            continue
        dates = [
            d for d in request_workday_candidates(
                db, user.tenant_id, max(vr.date, year_start), min(end, year_end),
                year_cache=year_cache,
            )
            if _within_employment_window(user, d)
        ]
        cost = vacation_day_cost_by_year(
            db, user, dates, bool(vr.half_day), wh_changes=wh_changes, year_cache=year_cache
        )
        pending_days += cost.get(year, Decimal('0'))

    pending_days += _pending_change_request_vacation_days(db, user, year)
    return pending_days


def vacation_planning_figures(db: Session, user: User, year: int, account: Dict) -> Dict:
    """#585: Planungszahlen zum Urlaubskonto eines Jahres für die Seite
    „Abwesenheiten" (Kundenwunsch: wie viele Tage kann ich im kommenden Jahr
    noch verplanen?).

    ``account`` ist das Ergebnis von :func:`get_vacation_account` für dasselbe
    Jahr; hier entsteht keine zweite Kontorechnung.

    - ``carryover_days``: Übertrag = Budget − Anspruch des Jahres.
    - ``closure_days``: davon Betriebsferien — die gebuchten VACATION-Zeilen mit
      ``closure_id``, gezählt über :func:`absence_days` (Regel von ``used_days``).
    - ``pending_days``: offene Anträge im Jahr (:func:`_pending_vacation_days`).
    - ``provisional_carryover_days``: voraussichtlicher Übertrag aus dem offenen
      Vorjahr, um dessen offene Anträge gemindert; ``carryover_pending``: das Vorjahr
      ist offen, aber die Angabe zum Urlaub vor dem Start fehlt noch (#627).
    - ``reserved_for_next_year_days``: schon im Folgejahr verplant (gebucht oder beantragt).
    - ``plannable_days``: die Grenze der Antragsprüfung (:func:`vacation_limits`)
      − offene Anträge.
    """
    wh_changes = user_wh_changes(db, user)  # F-026
    closure_absences = db.query(Absence).filter(
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.user_id == user.id,
        Absence.type == AbsenceType.VACATION,
        Absence.closure_id.isnot(None),
        date_in_year(Absence.date, year),
    ).all()
    closure_absences = [a for a in closure_absences if _within_employment_window(user, a.date)]
    closure_days = absence_days(db, user, closure_absences, wh_changes=wh_changes)

    pending = {y: _pending_vacation_days(db, user, y, wh_changes) for y in (year - 1, year, year + 1)}
    pending_days = pending[year]
    limits = vacation_limits(db, user, year, pending, wh_changes=wh_changes, account=account)

    carryover_days = Decimal(str(account["budget_days"])) - Decimal(str(account["entitlement_days"]))
    return {
        "entitlement_days": float(Decimal(str(account["entitlement_days"])).quantize(Decimal('0.1'))),
        "carryover_days": float(carryover_days.quantize(Decimal('0.1'))),
        "closure_days": float(closure_days.quantize(Decimal('0.1'))),
        "pending_days": float(pending_days.quantize(Decimal('0.1'))),
        "provisional_carryover_days": float(limits.provisional_carryover.quantize(Decimal('0.1'))),
        "carryover_pending": limits.carryover_pending,
        "reserved_for_next_year_days": float(limits.reserved_for_next_year.quantize(Decimal('0.1'))),
        "plannable_days": float((limits.available - pending_days).quantize(Decimal('0.1'))),
    }


def closed_years_in_range(db: Session, tenant_id, years) -> List[int]:
    """Return, ascending, every year Y in ``years`` whose Jahresabschluss was
    already done — i.e. a ``YearCarryover`` for Y+1 with ``source='year_closing'``
    exists in the tenant. Von Hand eingetragene Überträge (``source='manual'``,
    Dialog „Übernahme") sind KEIN Jahresabschluss (Kundenfall 2026-11-02: ein
    Resturlaub-Übertrag für 2027 machte 2026 mandantenweit „abgeschlossen").

    This is THE definition of "closed year" shared by ``stale_year_closing_warning``
    (single-year warning text) and any caller that needs the full list (e.g. the
    working-hours-change preview's ``closed_years`` field) — kept in one place so
    both stay consistent.
    """
    return sorted({
        y for y in years
        if db.query(YearCarryover.id).filter(
            YearCarryover.tenant_id == tenant_id,
            YearCarryover.year == y + 1,
            YearCarryover.source == "year_closing",
        ).first() is not None
    })


def all_closed_years(db: Session, tenant_id) -> List[int]:
    """Alle Jahre Y des Mandanten mit Jahresabschluss (``YearCarryover`` für
    Y+1 mit ``source='year_closing'`` vorhanden), aufsteigend — dieselbe Definition wie
    ``closed_years_in_range``, nur ohne vorgegebenen Jahresbereich. Für
    Änderungen ohne Jahresgrenze (Sondertag-Einstellungen, Gesamtreview)."""
    rows = (
        db.query(YearCarryover.year)
        .filter(YearCarryover.tenant_id == tenant_id, YearCarryover.source == "year_closing")
        .distinct()
        .all()
    )
    return sorted({r[0] - 1 for r in rows})


def closed_year_warning_text(closed_years: List[int]) -> Optional[str]:
    """Build the German warning string naming EVERY year in ``closed_years``
    (one year: the historic wording; empty/falsy -> no warning). Pure/no DB access — split out
    of ``stale_year_closing_warning`` so callers that already computed the full
    list via ``closed_years_in_range`` don't need a second DB round-trip to get
    the display text.
    """
    if not closed_years:
        return None
    years = sorted(closed_years)
    if len(years) == 1:
        y = years[0]
        return (
            f"Jahresabschluss {y} bereits erfolgt — Carryover {y + 1} ist nun "
            f"veraltet, bitte Jahresabschluss erneut ausführen."
        )
    # Release-Review 1.21.1: ALLE Jahre nennen — wer nur das früheste neu
    # abschließt, lässt den Übertrag der späteren Jahre veraltet stehen.
    closed = ", ".join(str(y) for y in years)
    carried = ", ".join(str(y + 1) for y in years)
    return (
        f"Jahresabschlüsse {closed} bereits erfolgt — Carryover {carried} ist nun "
        f"veraltet, bitte die Jahresabschlüsse {closed} in dieser Reihenfolge erneut ausführen."
    )


def stale_year_closing_warning(db: Session, tenant_id, years) -> Optional[str]:
    """Fix #5: warn (non-destructively) when a retroactive change touches a year
    whose Jahresabschluss was already done.

    A year ``Y`` counts as closed when a ``YearCarryover`` for ``Y+1`` with
    ``source='year_closing'`` exists in the tenant (see ``closed_years_in_range``). After a retroactive storno /
    closure deletion the frozen carryover ``Y+1`` is now stale. We deliberately
    do NOT recompute it (that could overwrite manual adjustments) — we only
    return a German warning string naming every affected closed year so the
    caller can surface it. Returns None when no touched year was closed.
    """
    return closed_year_warning_text(closed_years_in_range(db, tenant_id, years))


def year_end_values(db: Session, user: User, year: int) -> Tuple[Decimal, Decimal]:
    """(Überstundenkonto, Resturlaub in Tagen) zum 31.12. von ``year`` — EINE Quelle für
    den Jahresabschluss und den Vorschlag der Vorjahresübernahme (#627)."""
    return (
        get_overtime_account(db, user, year, 12),
        Decimal(str(get_vacation_account(db, user, year)['remaining_days'])),
    )


def create_year_closing(db: Session, year: int, users: list, changed_by=None, commit: bool = True) -> list:
    """
    Create year-end closing for all given users.

    For each user, calculates the cumulative overtime balance at Dec 31
    and the remaining vacation days, then creates/updates a YearCarryover
    record for year+1.

    Args:
        db: Database session
        year: The year being closed (carryovers are created for year+1)
        users: List of User objects
        changed_by: handelnder Verwalter — gesetzt, schreibt je Person eine
            Protokollzeile mit dem Uebertrag vorher/nachher (#537, A2-5)
        commit: False = nur flushen; der Router zieht danach die #314-Aufteilung
            des Folgejahres in derselben Transaktion nach (R3-B2-01)

    Returns:
        List of dicts with user info and carryover values
    """
    next_year = year + 1
    results = []

    for user in users:
        overtime_balance, remaining_vacation = year_end_values(db, user, year)

        # Create or update carryover for next year (F-026: explicit tenant scope)
        carryover = db.query(YearCarryover).filter(
            YearCarryover.user_id == user.id,
            YearCarryover.tenant_id == user.tenant_id,
            YearCarryover.year == next_year,
        ).first()
        before = None
        if changed_by is not None:
            from app.services import admin_change_audit
            before = admin_change_audit.carryover_state(carryover)

        if carryover:
            carryover.overtime_hours = overtime_balance
            carryover.vacation_days = remaining_vacation
            # Fix #7: the year-closing owns this row (so delete_year_closing may
            # remove it) — even if it previously existed as a manual entry.
            carryover.source = "year_closing"
        else:
            carryover = YearCarryover(
                user_id=user.id,
                tenant_id=user.tenant_id,
                year=next_year,
                overtime_hours=overtime_balance,
                vacation_days=remaining_vacation,
                source="year_closing",  # Fix #7
            )
            db.add(carryover)

        if changed_by is not None:
            admin_change_audit.log_carryover(
                db, carryover_user_id=user.id, tenant_id=user.tenant_id,
                changed_by=changed_by, year=next_year, before=before,
                after=admin_change_audit.carryover_state(carryover),
                source=admin_change_audit.SOURCE_YEAR_CLOSING,
            )

        results.append({
            "user_id": str(user.id),
            "first_name": user.first_name,
            "last_name": user.last_name,
            "overtime_hours": float(overtime_balance),
            "vacation_days": float(remaining_vacation.quantize(Decimal('0.1'))),
        })

    if commit:
        db.commit()
    else:
        db.flush()  # R3-B2-01: der Router teilt das Folgejahr in derselben Transaktion neu auf
    return results
