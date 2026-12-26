"""Spec 2026-10-08, Abschnitt 9: Rückwirkung einer Arbeitszeit-Änderung.

EIN Rechenpfad (9.3 Schritte 2–7) für Anlegen, Löschen und beide Vorschauen:

2. offene Einträge vergangener Tage im Wirkungsbereich schließen (P23) — unter
   dem ALTEN Snapshot, mit der handelnden Admin als ``changed_by``;
3. Saldo, heutigen Tag und volles Tagessoll je Abwesenheit VORHER festhalten;
4. die Änderung anwenden (Callback: Zeile anlegen bzw. löschen);
5. Einträge der geänderten Wochentage neu kappen (aktueller Puffer, E47);
6. Abwesenheiten mit F1-Klemmung nachziehen (E51 — erst Einträge, dann
   Abwesenheiten);
7. Saldo nachher und Klassifikation nach 9.4/9.5 (a)–(c).

Kein commit: das gehört dem Router — die Vorschau rollt danach zurück und darf
nichts festschreiben (E57). Protokoll und Sperren schreibt der Router; einzige
Ausnahme ist das Nachbuchen der Betriebsferien (Schritt 6b, R-RF-01), das beim
Speichern wie das Anlegen einer Schließung sperrt und je Schließung eine
Sammelzeile schreibt — gesteuert über das Pflicht-Schlüsselwort ``preview``.
"""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from types import MappingProxyType
from typing import Callable, Dict, List, NamedTuple, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import TimeEntry, User, WorkingHoursChange
from app.services import (
    calculation_service, credit_override_service, presence_service, reclamp_audit, timezone_service,
    work_blocks_service, work_window_service,
)

SHORTENING_ENTRIES = "entries"
SHORTENING_SALDO = "saldo"
SHORTENING_ABSENCE_CREDIT = "absence_credit"
# Teil A, Task 7: eine RÜCKWIRKENDE Senkung des Urlaubsanspruchs eines Jahres
# (Wirkungsdatum < heute); ab heute/künftig bleibt der erworbene Anteil durch die
# anteilige Rechnung erhalten und ist keine Verkürzung.
SHORTENING_VACATION_ENTITLEMENT = "vacation_entitlement"

P25_NOTE = "Die Änderung liegt vollständig vor der Änderung ab {date}; nur rückwirkend mit Begründung oder abbrechen."
MILOG_ACCOUNT_WARNING = (
    "Diese Person führt ein Arbeitszeitkonto nach § 2 Abs. 2 MiLoG bzw. hat eine vereinbarte "
    "Monatsarbeitszeit. Eine rückwirkende Kürzung angerechneter Zeit verändert den Kontostand und kann "
    "Mindestlohnansprüche sowie die 12-Monats-Ausgleichsfrist berühren."
)
MILOG_GENERAL_WARNING = (
    "Bei Minijob oder Vergütung in Mindestlohnhöhe kann die Kürzung Mindestlohnansprüche (§§ 1, 3 MiLoG) "
    "und die Aufzeichnung nach § 17 MiLoG berühren."
)
SONSTIGES_CONFIRM_DETAIL = (
    "Bei „Sonstiges“ bitte bestätigen, dass eine einseitige rückwirkende Kürzung vom Direktionsrecht "
    "nicht gedeckt ist."
)
_ASK = "Bitte Grund, Begründung und die Bestätigung zum Vergütungsrisiko angeben"
_ZERO = Decimal("0")
# Plan 2026-11-21 Task 3: eine zum Anerkennen gewählte ID, die die Neukappung
# dieser Änderung nicht verändert hat (anderer Zeitraum, offen, unverändert).
NOT_AFFECTED_DETAIL = "Der Eintrag vom {date} ist von dieser Änderung nicht betroffen."
_NO_FLAGS = MappingProxyType({})


class ChangeImpact(NamedTuple):
    window: object                 # calculation_service.RetargetWindow
    grace: int                     # angewandter (aktueller) Mandanten-Puffer, E47
    old_schedule: object           # Snapshot am Wirkungsdatum VOR der Änderung
    new_schedule: object           # … und danach
    changed_weekdays: list
    stale_closed: int              # P23: vorher geschlossene Alteinträge
    reclamp: object                # work_window_service.ReclampResult
    open_entry_loses: bool         # P1: offener Eintrag von heute verliert
    absences: list                 # alle nachgezogenen AbsenceRetarget
    credit_reductions: list        # davon 9.5 (c)
    target_delta: Decimal
    credited_delta: Decimal
    saldo_delta: Decimal
    open_day_saldo_delta: Decimal
    shortening_reasons: list
    shortening_closed_years: list
    earliest_lossless_date: Optional[date]
    earliest_lossless_note: Optional[str]
    months: list
    arbzg: dict
    entries_before: dict           # id → transiente Kopie „vorher" (Protokoll 10.1)
    # Teil A, Task 7: Jahr → (Anspruch vorher, nachher), ``vacation_entitlement_days``
    # (ohne Übertrag) für {Wirkungsjahr, Folgejahr} ∪ Wirkungsjahr…heute.
    entitlement: dict
    # Die Jahre der Vorschau (Wirkungsjahr, Folgejahr) — ausdrücklich, nicht „die
    # beiden kleinsten Schlüssel" von ``entitlement`` (F072).
    entitlement_preview_years: tuple
    # Jahre, deren Anspruch rückwirkend sinkt — DIE eine Entscheidung aus
    # ``run_change`` (mit dessen „heute"), ``criteria_text`` liest sie (F071).
    entitlement_lost_years: tuple
    # Plan 2026-11-21 Task 3: in diesem Lauf anerkannte Eintrags-IDs und je ID in
    # ``reclamp.changed`` die Kennzeichen der Vorschau (``recognizable``,
    # ``blockless_workday``, ``newly_clamped``).
    recognized_ids: frozenset = frozenset()
    entry_flags: dict = _NO_FLAGS
    # R-RF-01: Schließtage, die durch die Änderung neu ein Soll bekommen haben
    # und nachgebucht wurden (Hinweis ``closure_split_service.closure_rebook_hint``).
    closure_rebooked: int = 0
    # R-RF-03: Schließtage, die ihr Soll verloren und entfernt wurden
    # (Hinweis ``closure_split_service.closure_removed_hint``).
    closure_removed: int = 0

    @property
    def is_shortening(self) -> bool:
        return bool(self.shortening_reasons)

    @property
    def logged_changes(self) -> list:
        """``reclamp.changed`` ohne die anerkannten Einträge — DIE Liste für
        Verlust, Monatsstatistik, Protokoll und Zähler. Ein anerkannter Eintrag
        verliert nichts und erscheint nur in seiner ``credit_override``-Zeile."""
        return _without(self.reclamp.changed, self.recognized_ids)


def _saldo_by_year(db: Session, user: User, start: date, end: date, cutoff: date) -> Dict[int, tuple]:
    """Spec 9.5 (b): (Soll, Ist) je Jahr über die Monate des Wirkungsbereichs bis
    zum Saldo-Stichtag (#313), über ``get_monthly_target``/``get_monthly_actual``
    (der #377-Fix-Modus geht so mit), OHNE Jahresüberträge. Tage vor ``start``
    im ersten Monat ändern sich durch die Änderung nicht — sie fallen in der
    Differenz heraus."""
    last = min(end, cutoff)
    result: Dict[int, tuple] = {}
    if last < start:
        return result
    y, m = start.year, start.month
    while (y, m) <= (last.year, last.month):
        target = calculation_service.get_monthly_target(db, user, y, m, up_to_date=cutoff)
        actual = calculation_service.get_monthly_actual(db, user, y, m, up_to_date=cutoff)
        t0, a0 = result.get(y, (_ZERO, _ZERO))
        result[y] = (t0 + target, a0 + actual)
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return result


def _day_saldo(db: Session, user: User, d: date) -> Decimal:
    """Saldo-Anteil EINES Tages (Gutschrift/Ist − Soll), wie die Monatsfunktionen
    ihn zählen; ein offener Eintrag trägt 0 h bei (``net_hours`` ohne Ende)."""
    return (calculation_service.get_range_actual(db, user, d, d)
            - calculation_service.get_range_target(db, user, d, d))


def _snapshot(e: TimeEntry) -> TimeEntry:
    """Transiente Kopie (nie in der Session) — „vorher" für Protokoll (10.1) und
    ArbZG-Befunde (P22)."""
    return TimeEntry(date=e.date, start_time=e.start_time, end_time=e.end_time,
                     raw_start_time=e.raw_start_time, raw_end_time=e.raw_end_time,
                     break_minutes=e.break_minutes, uncredited_minutes=e.uncredited_minutes,
                     auto_closed=e.auto_closed)


def _arbzg_counts(entries, edge_entries, minutes_of: Callable) -> tuple:
    """(Tage > 10 h, Kalenderwochen > 48 h) — Grenzen und Minutenrechnung wie die
    weichen Anwesenheits-Warnungen (``presence_service``, P22), damit Vorschau
    und Warnung an der Grenze nicht auseinanderlaufen.

    ``entries`` = Einträge im Wirkungsbereich; nur sie zählen als Tage.
    ``edge_entries`` = Einträge der angeschnittenen Randwochen AUSSERHALB davon
    (:func:`_edge_week_entries`): die Wochen summieren über volle Mo–So wie
    ``presence_service`` — sonst verschwände an einem Wirkungsdatum bzw. einer
    nächsten Änderung mitten in der Woche ein §3-Verstoß aus der Vorschau."""
    per_day: Dict = defaultdict(int)
    per_week: Dict = defaultdict(int)
    for e in entries:
        minutes = minutes_of(e)
        per_day[e.date] += minutes
        per_week[e.date.isocalendar()[:2]] += minutes
    for e in edge_entries:
        per_week[e.date.isocalendar()[:2]] += minutes_of(e)
    return (sum(1 for v in per_day.values() if v > presence_service.DAILY_LIMIT_MINUTES),
            sum(1 for v in per_week.values() if v > presence_service.WEEKLY_LIMIT_MINUTES))


def _edge_week_entries(db: Session, user: User, window) -> list:
    """Geschlossene Einträge der Kalenderwochen, in die Wirkungsdatum und Ende des
    Wirkungsbereichs fallen, soweit sie AUSSERHALB des Bereichs liegen. Die
    Änderung fasst sie nicht an — sie gehen unverändert in „vorher" und
    „nachher" ein."""
    week_lo = window.start - timedelta(days=window.start.weekday())
    week_hi = window.end + timedelta(days=6 - window.end.weekday())
    out = []
    if week_lo < window.start:
        out += presence_service.closed_entries(db, user, week_lo, window.start - timedelta(days=1))
    if window.end < week_hi:
        out += presence_service.closed_entries(db, user, window.end + timedelta(days=1), week_hi)
    return out


def _credited_minutes(e) -> int:
    return presence_service.credited_minutes([e])


def entitlement_years(effective_from: date, today: date) -> list:
    """Teil A, Task 7: die Jahre, deren Anspruch ``run_change`` vergleicht —
    {Wirkungsjahr, Folgejahr} (Vorschau) ∪ Wirkungsjahr … heute (Klassifikation)."""
    return sorted({effective_from.year, effective_from.year + 1}
                  | set(range(effective_from.year, today.year + 1)))


def _entitlements(db: Session, user: User, years) -> Dict[int, Decimal]:
    """Anspruch je Jahr — der Verlauf wird EINMAL geladen (F-026), nicht je Jahr."""
    rows = calculation_service.user_wh_changes(db, user)  # F-026
    return {y: calculation_service.vacation_entitlement_days(db, user, y, wh_changes=rows) for y in years}


_MINIJOB_FIELDS = ("milog_working_time_account", "agreed_monthly_hours", "use_fixed_monthly_target")


def _minijob_changed(old, new) -> bool:
    """Unterscheiden sich zwei Snapshots in einem Minijob-Feld?"""
    def norm(value):
        return value if value is None or isinstance(value, bool) else Decimal(str(value))

    return any(norm(getattr(old, f)) != norm(getattr(new, f)) for f in _MINIJOB_FIELDS)


def _without(changes, ids) -> list:
    keys = {str(i) for i in ids}
    return [c for c in changes if str(c.entry_id) not in keys]


def _old_day_unclamped(old_schedule, old_tracked: dict, d: date, old_by_date: Optional[dict] = None) -> bool:
    """Hätte der ALTE Snapshot am Tag ``d`` nicht gekappt? Ohne Stundenzählung
    vorher, ohne Blockmodell (Stundenmodell, ``blocks`` None) oder ein Tag ohne
    Fenster in einer Altzeile aus Migration 073 (``pause_minutes`` None) —
    dieselbe Unterscheidung wie ``work_window_service.credit_blocks``. Ein
    Werktag ohne Blöcke im Blockmodell kappte dagegen schon (auf 0 h)."""
    if old_tracked.get(d) is False:
        return True
    if old_by_date and d in old_by_date:  # #613: Wechsel — Snapshot des Datums
        old_schedule = old_by_date[d]
    if d.weekday() > 4 or old_schedule.blocks is None:
        return True
    day = old_schedule.blocks[d.weekday()]
    return not day and any(p is None for p in (old_schedule.block_pauses or ()))


def _recognize(db: Session, user: User, reclamp, wanted_ids, *, admin_id, before: dict,
               lock: bool, old_schedule, old_tracked: dict, window, old_by_date: Optional[dict] = None) -> tuple:
    """Plan 2026-11-21 Task 3 — Kennzeichen je neu gekapptem Eintrag und
    Anerkennen der gewählten (nach Schritt 5, vor Schritt 6). Gibt
    ``(entry_flags, recognized_ids)`` zurück.

    Fremde oder unbekannte IDs weist der Router vorher mit 404 ab (vor jeder
    Sperre, P5); eine ID, die die Neukappung nicht verändert hat, ergibt hier
    400 ``NOT_AFFECTED_DETAIL`` mit ihrem Datum. Beim Speichern (``lock``)
    nimmt jeder Eintrag seine Zeilensperre über ``load_entry_locked``,
    aufsteigend nach ``id`` — die Ankersperre hält der Router. Die Vorschau
    sperrt nicht. Offene/``auto_closed``-Einträge und Kollisionen lehnt
    ``apply_credit_override`` mit seinen Texten ab. Die F1-Neuklemmung eines
    Misch-Tags übernimmt Schritt 6 (``reapply_f1=False``) — sonst fehlte die
    Abwesenheit in ``impact.absences``."""
    ids = [c.entry_id for c in reclamp.changed]
    entries = {}
    if ids:
        entries = {str(e.id): e for e in db.query(TimeEntry).filter(
            TimeEntry.id.in_(ids),
            TimeEntry.user_id == user.id,
            TimeEntry.tenant_id == user.tenant_id,  # F-026
        ).all()}
    wh_changes = calculation_service.user_wh_changes(db, user)  # F-026
    soll_free = work_window_service._soll_free_dates(db, user.tenant_id, window.start, window.end)
    flags = {}
    for c in reclamp.changed:
        e = entries.get(str(c.entry_id))
        flags[c.entry_id] = {
            # Vor dem Anerkennen erhoben: „nicht schon anerkannt" meint den Stand vor dem Lauf.
            "recognizable": bool(e is not None and e.end_time is not None
                                 and not e.auto_closed and not e.credit_override),
            "blockless_workday": work_window_service.credit_blocks(
                db, user, c.date, wh_changes=wh_changes, soll_free_dates=soll_free) == [],
            "newly_clamped": _old_day_unclamped(old_schedule, old_tracked, c.date, old_by_date),
        }

    wanted = {str(i): i for i in wanted_ids}
    missing = [wanted[k] for k in sorted(wanted) if k not in entries]
    if missing:
        rows = db.query(TimeEntry.id, TimeEntry.date).filter(
            TimeEntry.id.in_(missing),
            TimeEntry.user_id == user.id,
            TimeEntry.tenant_id == user.tenant_id,  # F-026
        ).all()
        if len(rows) < len(missing):
            from app.routers.time_entries import ENTRY_NOT_FOUND  # lokal: kein Router-Import beim Laden
            raise HTTPException(status_code=404, detail=ENTRY_NOT_FOUND)
        first = min(r.date for r in rows)
        raise HTTPException(status_code=400, detail=NOT_AFFECTED_DETAIL.format(date=f"{first:%d.%m.%Y}"))

    recognized = set()
    for key in sorted(wanted):
        e = entries[key]
        if lock:
            e = credit_override_service.load_entry_locked(db, user.tenant_id, e.id)
        if credit_override_service.apply_credit_override(
                db, e, changed_by_id=admin_id, on_request=False, audit_before=before.get(e.id),
                reapply_f1=False):  # Schritt 6 klemmt den Tag gleich danach (Misch-Tag)
            recognized.add(e.id)
    return flags, frozenset(recognized)


# #613: Bereich, über den die geänderten Wochentage eines Wechsels erhoben werden —
# eine volle gemeinsame Periode zweier Zyklen (kgV(12, 11) = 132 Wochen).
_ROTATION_SCAN_DAYS = 132 * 7


def _old_schedules_by_date(db: Session, user: User, window, today: date) -> Dict[date, object]:
    """#613: alter Snapshot je Datum, VOR ``apply()`` festgehalten (Muster
    ``absence_full_targets``) — für jedes Datum mit Eintrag im Wirkungsbereich,
    heute und eine volle Periode ab Beginn. Die Periode endet bewusst NICHT am
    Ende des Wirkungsbereichs: bei einem künftigen Beginn ist der nur ein Tag
    lang, die „geänderten Tage“ der Vorschau gelten aber für den ganzen Zyklus.
    Ab einer späteren Zeile sind alter und neuer Stand gleich, dort entsteht
    also keine Abweichung; die Neukappung bleibt auf den Wirkungsbereich
    begrenzt. ``Schedule`` ist unveränderlich; die ORM-Zeilen dagegen ändert
    ``apply()`` (Korrektur der frühesten Zeile)."""
    rows = list(calculation_service.user_wh_changes(db, user))  # F-026
    dates = {d for (d,) in db.query(TimeEntry.date).filter(
        TimeEntry.user_id == user.id,
        TimeEntry.tenant_id == user.tenant_id,  # F-026
        TimeEntry.date >= window.start,
        TimeEntry.date <= window.end,
    ).distinct().all()}
    if window.start <= today <= window.end:
        dates.add(today)
    scan_end = window.start + timedelta(days=_ROTATION_SCAN_DAYS - 1)
    d = window.start
    while d <= scan_end:
        dates.add(d)
        d += timedelta(days=1)
    return {d: calculation_service.get_schedule_for_date(db, user, d, rows) for d in dates}


def _rotation_changed_dates(db: Session, user: User, old_by_date: dict, all_weekdays: bool) -> set:
    """#613: Werktage, an denen sich die Anrechnung zwischen altem und neuem
    Snapshot ändern kann — je DATUM nach derselben Regel wie
    ``work_blocks_service.changed_weekdays``; ``all_weekdays`` (Wechsel der
    Stundenzählung) = jeder Werktag."""
    rows = calculation_service.user_wh_changes(db, user)  # F-026
    out = set()
    for d, old in old_by_date.items():
        wd = d.weekday()
        if wd > 4:
            continue
        if all_weekdays:
            out.add(d)
            continue
        new = calculation_service.get_schedule_for_date(db, user, d, rows)
        if wd in work_blocks_service.changed_weekdays(old.blocks, new.blocks, old.block_pauses, new.block_pauses):
            out.add(d)
    return out


def _next_change(db: Session, user: User, effective_from: date) -> Optional[WorkingHoursChange]:
    return db.query(WorkingHoursChange).filter(
        WorkingHoursChange.user_id == user.id,
        WorkingHoursChange.tenant_id == user.tenant_id,  # F-026
        WorkingHoursChange.effective_from > effective_from,
    ).order_by(WorkingHoursChange.effective_from.asc()).first()


def run_change(db: Session, user: User, *, admin_id, effective_from: date,
               apply: Callable[[], None],
               after_close: Optional[Callable[[], None]] = None,
               recognize_entry_ids: frozenset = frozenset(),
               lock_recognized: bool = False,
               new_has_rotation: bool = False,
               preview: bool) -> ChangeImpact:
    """Spec 9.3 Schritte 2–7 (Docstring des Moduls). ``apply`` legt die neue Zeile
    an bzw. löscht die bestehende — ohne commit.

    ``recognize_entry_ids`` (Plan 2026-11-21 Task 3): diese Einträge werden
    nach der Neukappung (Schritt 5) und vor der Abwesenheits-Rückrechnung
    (Schritt 6) anerkannt — die F1-Klemmung und die Klassifikation sehen so den
    Endzustand. ``lock_recognized`` nur beim Speichern (Zeilensperre je
    Eintrag); die Vorschau sperrt nicht und rollt zurück.

    ``new_has_rotation`` (#613): der neue Stand ist ein Wechsel — dann hält
    ``run_change`` den alten Snapshot je Datum vor ``apply()`` fest.

    ``preview`` (R-RF-01, Pflicht-Schlüsselwort ohne Vorgabe): Aufruf aus einer
    Vorschau, die zurückrollt — das Nachbuchen der Betriebsferien (Schritt 6b)
    nimmt dann keine Ankersperre und schreibt keine Protokollzeile. Beim
    Speichern (``preview=False``) sperrt und protokolliert Schritt 6b selbst.

    ``after_close`` (Gesamtreview 1.20, Fund 10) läuft nach Schritt 2 und vor
    Schritt 3 — dort, wo auch der Saldo „vorher" entsteht. Die Vorschauen erheben
    darin ihr ``overtime_before``/``vacation_days_before``: vor dem Lauf erhoben,
    zählte ein offener Alteintrag dort 0 h und nach dem Schließen mit der Hülle —
    das Überstunden-Δ der Box enthielt dann die Stunden eines vergessenen
    Ausstempelns, Soll- und Angerechnet-Δ daneben nicht (Spec 9.5 (b):
    ``saldo_delta_hours`` = ``overtime_after − overtime_before``). Die neue Zeile
    sieht der Callback noch nicht (``apply`` folgt erst in Schritt 4)."""
    from app.routers.time_entries import _close_stale_entry  # lokal: kein Router-Import beim Modul-Laden
    from app.services import closure_split_service  # lokal wie oben

    today = timezone_service.today_local()
    window = calculation_service.retarget_window(db, user, effective_from)

    # Schritt 2 (P23): offene Einträge vergangener Tage — unter dem alten Snapshot,
    # mit ihrem gespeicherten Puffer, Audit ``auto_close`` mit der Admin.
    stale = db.query(TimeEntry).filter(
        TimeEntry.user_id == user.id,
        TimeEntry.tenant_id == user.tenant_id,  # F-026
        TimeEntry.end_time.is_(None),
        TimeEntry.date >= window.start,
        TimeEntry.date <= window.end,
        TimeEntry.date < today,
    ).order_by(TimeEntry.date).all()
    for e in stale:
        _close_stale_entry(db, e, changed_by_id=admin_id, reclamp_mixed_day=False)
    if stale:
        db.flush()
    if after_close is not None:
        after_close()

    # Schritt 3 — nach Schritt 2: das Schließen ist nicht Wirkung der Änderung.
    old_schedule = calculation_service.get_schedule_for_date(db, user, effective_from)
    cutoff = calculation_service.get_soll_cutoff_date(db, user, today)
    today_in_window = window.start <= today <= window.end
    open_today = None
    if today_in_window:
        open_today = db.query(TimeEntry).filter(
            TimeEntry.user_id == user.id,
            TimeEntry.tenant_id == user.tenant_id,  # F-026
            TimeEntry.date == today,
            TimeEntry.end_time.is_(None),
        ).first()
    # Heute offener Tag (9.5 (b)): offener Eintrag, kein geschlossener — der Tag
    # liegt hinter dem Stichtag. Zählt heute schon (Stichtag heute), gehört sein
    # Anteil zu ``saldo_delta`` und entscheidet über H (``earliest_lossless_date``).
    open_day = open_today is not None and cutoff < today
    today_counts = today_in_window and cutoff == today
    saldo_before = _saldo_by_year(db, user, window.start, window.end, cutoff)
    today_before = _day_saldo(db, user, today) if (open_day or today_counts) else _ZERO
    old_full = calculation_service.absence_full_targets(db, user, window.start, window.end)
    old_tracked = calculation_service.track_hours_by_date(db, user, window.start, window.end)
    old_today_blocks = work_window_service.credit_blocks(db, user, today) if open_today else None
    before = {e.id: _snapshot(e) for e in presence_service.closed_entries(db, user, window.start, window.end)}
    ent_years = entitlement_years(effective_from, today)
    ent_before = _entitlements(db, user, ent_years)
    # #613: alter Snapshot je Datum nur, wenn eine Seite ein Wechsel ist — ohne
    # Wechsel läuft exakt der bisherige Pfad. ``new_has_rotation`` meldet der
    # Aufrufer (Eingabe bzw. der Vorgänger der gelöschten Zeile).
    old_by_date = (_old_schedules_by_date(db, user, window, today)
                   if old_schedule.rotation is not None or new_has_rotation else None)

    # R-RF-01: welche Schließtage im Wirkungsbereich würden VORHER gebucht?
    # Bis zum Tag vor der nächsten Änderung — nicht ``window.end``, das bei
    # offenem Ende an der letzten Abwesenheit endet.
    nxt_row = _next_change(db, user, effective_from)
    closure_before = closure_split_service.closure_billable_days(
        db, user, effective_from,
        (nxt_row.effective_from - timedelta(days=1)) if nxt_row is not None else date.max)

    # Schritt 4
    apply()
    db.flush()

    # Schritt 5
    new_schedule = calculation_service.get_schedule_for_date(db, user, effective_from)
    # Teil A (Task 10, Variante A): ein Wechsel der Stundenzählung ändert die
    # Anrechnung an JEDEM Wochentag (kappen bzw. entkappen).
    # #613: ist alter oder neuer Stand ein Wechsel, wird je DATUM verglichen.
    rotation_involved = old_schedule.rotation is not None or new_schedule.rotation is not None
    if rotation_involved and old_by_date is None:
        # Übersehener Aufrufer: laut scheitern statt still je Wochentag zu kappen.
        raise RuntimeError("run_change: neuer Stand im Wechsel ohne new_has_rotation")
    changed_dates = None
    if rotation_involved:
        changed_dates = _rotation_changed_dates(
            db, user, old_by_date, old_schedule.track_hours != new_schedule.track_hours)
        weekdays = sorted({d.weekday() for d in changed_dates})
    elif old_schedule.track_hours != new_schedule.track_hours:
        weekdays = [0, 1, 2, 3, 4]
    else:
        weekdays = work_blocks_service.changed_weekdays(
            old_schedule.blocks, new_schedule.blocks, old_schedule.block_pauses, new_schedule.block_pauses)
    grace = work_window_service.get_grace_minutes(db, user.tenant_id)
    if rotation_involved:
        reclamp = work_window_service.reclamp_time_entries(
            db, user, window.start, window.end, set(weekdays), None, grace,
            prev_tracked_by_date=old_tracked, dates=changed_dates,
            prev_blocks_by_date={d: s.blocks for d, s in old_by_date.items()})
    else:
        reclamp = work_window_service.reclamp_time_entries(
            db, user, window.start, window.end, set(weekdays), old_schedule.blocks, grace,
            prev_tracked_by_date=old_tracked)
    db.flush()
    open_loses = False
    # Teil A: Stundenzählung laut NEUEM Snapshot von heute (nach ``apply``).
    if (open_today is not None and calculation_service.tracks_hours_on(db, user, today)
            and not open_today.credit_override
            and (today in changed_dates if changed_dates is not None else today.weekday() in weekdays)):
        # P1: das Ausstempeln kappt mit dem gespeicherten Puffer des Eintrags (E80).
        open_loses = work_window_service.open_entry_loses(
            old_today_blocks, work_window_service.credit_blocks(db, user, today),
            work_window_service.grace_for_entry(db, open_today), open_today.start_time,
            timezone_service.now_local().time(),
        )

    # Plan 2026-11-21 Task 3: gewählte Einträge anerkennen (vor Schritt 6).
    entry_flags, recognized = _recognize(
        db, user, reclamp, recognize_entry_ids, admin_id=admin_id, before=before, lock=lock_recognized,
        old_schedule=old_schedule, old_tracked=old_tracked, window=window,
        old_by_date=old_by_date if rotation_involved else None)
    logged = _without(reclamp.changed, recognized)

    # Schritt 6 (E51: erst Einträge, dann Abwesenheiten)
    absences = []
    if window.has_absences:
        # Branch-Review: an Tagen mit anerkanntem Eintrag misst (c) die ganze
        # Tagesgutschrift (Arbeit vorher aus ``before``) — das Anerkennen hebt
        # die Arbeit, die F1-Klemmung senkt die Abwesenheit um höchstens so viel.
        recognized_keys = {str(i) for i in recognized}
        recognized_days = {c.date for c in reclamp.changed if str(c.entry_id) in recognized_keys}
        old_kept = {d: float(sum((s.net_hours for s in before.values() if s.date == d), Decimal("0")))
                    for d in recognized_days}
        absences = calculation_service.retarget_absence_hours(
            db, user, window.start, window.end, old_full_target_by_date=old_full,
            old_tracked_by_date=old_tracked, old_kept_net_by_date=old_kept)

    # Schritt 6b (R-RF-01): Schließtage, die NEU ein Soll bekommen, nachbuchen —
    # wie beim Anlegen der Schließung (Reihenfolge-Unabhängigkeit), vor der
    # Klassifikation: Vorschau und Speichern sehen so dieselben Zahlen.
    closure_rebooked = 0
    closure_removed = 0
    if closure_before:
        acting = db.query(User).filter(
            User.id == admin_id, User.tenant_id == user.tenant_id,  # F-026
        ).first()
        if acting is not None:
            closure_rebooked = closure_split_service.rebook_closure_days_with_new_target(
                db, user, closure_before, acting, lock=not preview, audit=not preview)
            # R-RF-03: Schließtage, die ihr Soll VERLIEREN, räumen (wie B5).
            closure_removed = closure_split_service.remove_closure_days_without_target(
                db, user, closure_before, acting, audit=not preview)

    # Schritt 7
    ent_after = _entitlements(db, user, ent_years)
    ent_lost = ([y for y in range(effective_from.year, today.year + 1) if ent_after[y] < ent_before[y]]
                if effective_from < today else [])
    saldo_after = _saldo_by_year(db, user, window.start, window.end, cutoff)
    years = sorted(set(saldo_before) | set(saldo_after))
    zero = (_ZERO, _ZERO)
    target_delta = sum((saldo_after.get(y, zero)[0] - saldo_before.get(y, zero)[0] for y in years), _ZERO)
    credited_delta = sum((saldo_after.get(y, zero)[1] - saldo_before.get(y, zero)[1] for y in years), _ZERO)
    saldo_by_year = {
        y: (saldo_after.get(y, zero)[1] - saldo_after.get(y, zero)[0])
        - (saldo_before.get(y, zero)[1] - saldo_before.get(y, zero)[0])
        for y in years
    }
    saldo_delta = credited_delta - target_delta
    today_delta = (_day_saldo(db, user, today) - today_before) if (open_day or today_counts) else _ZERO
    open_day_delta = today_delta if open_day else _ZERO

    losing = [c for c in logged if c.new_net < c.old_net]
    reductions = [a for a in absences if a.credit_reduction]
    closed = calculation_service.closed_years_in_range(
        db, user.tenant_id, range(window.start.year, window.end.year + 1))
    reasons = []
    if losing or open_loses:
        reasons.append(SHORTENING_ENTRIES)
    if saldo_delta < 0 or open_day_delta < 0 or any(saldo_by_year.get(y, _ZERO) < 0 for y in closed):
        reasons.append(SHORTENING_SALDO)
    if reductions:
        reasons.append(SHORTENING_ABSENCE_CREDIT)
    if ent_lost:
        reasons.append(SHORTENING_VACATION_ENTITLEMENT)
    loss_years = ({c.date.year for c in losing} | {a.date.year for a in reductions}
                  | {y for y, d in saldo_by_year.items() if d < 0} | set(ent_lost))
    if open_loses or open_day_delta < 0:
        loss_years.add(today.year)

    # 9.5: earliest_lossless_date = max(heute, A + 1, C + 1, H), begrenzt durch P25.
    earliest, note = None, None
    if reasons:
        tomorrow = today + timedelta(days=1)
        candidates = [today]
        if losing:
            candidates.append(max(c.date for c in losing) + timedelta(days=1))           # A
        if reductions:
            candidates.append(max(a.date for a in reductions) + timedelta(days=1))       # C
        if open_loses or (today_counts and today_delta < 0) or open_day_delta < 0:
            candidates.append(tomorrow)                                                   # A heute / H (P1)
        earliest = max(candidates)
        if _minijob_changed(old_schedule, new_schedule) and earliest.day != 1:
            # F017: Minijob-Felder wechseln nur zum Monatsersten — ein Datum
            # mitten im Monat bekäme beim Speichern 422 (auch der Reset-Body).
            earliest = (date(earliest.year + 1, 1, 1) if earliest.month == 12
                        else date(earliest.year, earliest.month + 1, 1))
        nxt = _next_change(db, user, effective_from)
        if nxt is not None and earliest >= nxt.effective_from:                            # P25
            note = P25_NOTE.format(date=nxt.effective_from.strftime("%d.%m.%Y"))
            earliest = None

    months: Dict[str, list] = defaultdict(lambda: [0, _ZERO, _ZERO])
    for c in logged:
        bucket = months[c.date.strftime("%Y-%m")]
        bucket[0] += 1
        bucket[1] += c.old_net
        bucket[2] += c.new_net
    after = presence_service.closed_entries(db, user, window.start, window.end)
    edge = _edge_week_entries(db, user, window)
    credited_before = _arbzg_counts(before.values(), edge, _credited_minutes)
    credited_after = _arbzg_counts(after, edge, _credited_minutes)
    presence = _arbzg_counts(after, edge, work_window_service.presence_minutes)

    return ChangeImpact(
        window=window, grace=grace, old_schedule=old_schedule, new_schedule=new_schedule,
        changed_weekdays=weekdays, stale_closed=len(stale), reclamp=reclamp, open_entry_loses=open_loses,
        absences=absences, credit_reductions=reductions, target_delta=target_delta,
        credited_delta=credited_delta, saldo_delta=saldo_delta, open_day_saldo_delta=open_day_delta,
        shortening_reasons=reasons,
        shortening_closed_years=sorted(y for y in closed if y in loss_years) if reasons else [],
        earliest_lossless_date=earliest, earliest_lossless_note=note,
        # #592: Summen exakt, ausgegeben auf 0,01 h (Anzeige).
        months=[{"month": k, "entries": v[0], "net_before": round(float(v[1]), 2), "net_after": round(float(v[2]), 2)}
                for k, v in sorted(months.items())],
        arbzg={
            "days_over_10_credited_before": credited_before[0],
            "days_over_10_credited_after": credited_after[0],
            "days_over_10_presence": presence[0],
            "weeks_over_48_credited_before": credited_before[1],
            "weeks_over_48_credited_after": credited_after[1],
            "weeks_over_48_presence": presence[1],
        },
        entries_before=before,
        entitlement={y: (ent_before[y], ent_after[y]) for y in ent_years},
        entitlement_preview_years=(effective_from.year, effective_from.year + 1),
        entitlement_lost_years=tuple(ent_lost),
        recognized_ids=recognized,
        entry_flags=entry_flags,
        closure_rebooked=closure_rebooked,
        closure_removed=closure_removed,
    )


def _change_out(c, impact: Optional[ChangeImpact] = None, recognized_keys: frozenset = frozenset()) -> dict:
    """Ein neu gekappter Eintrag für die Vorschau; mit ``impact`` samt den
    Kennzeichen zum Anerkennen (Plan 2026-11-21 Task 3). ``recognized_keys`` =
    anerkannte IDs als Strings, einmal je Vorschau gebaut."""
    flags = impact.entry_flags.get(c.entry_id, {}) if impact is not None else {}
    recognized = str(c.entry_id) in recognized_keys
    before = impact.entries_before.get(c.entry_id) if impact is not None else None
    return {
        "entry_id": str(c.entry_id), "date": c.date,
        "old_start": c.old_start, "old_end": c.old_end, "old_uncredited": c.old_uncredited,
        "old_net": round(float(c.old_net), 2), "new_start": c.new_start, "new_end": c.new_end,
        "new_uncredited": c.new_uncredited, "new_net": round(float(c.new_net), 2),
        "not_extendable": c.not_extendable,
        "recognizable": bool(flags.get("recognizable", False)),
        "recognized": recognized,
        "blockless_workday": bool(flags.get("blockless_workday", False)),
        "newly_clamped": bool(flags.get("newly_clamped", False)),
        "raw_start": (before.raw_start_time or before.start_time) if before is not None else None,
        # Ende über ``presence_end``: beim ``auto_closed``-Eintrag ist das Rohende
        # (23:59) kein Stempel (P18) — dort zählt das wirksame Ende.
        "raw_end": work_window_service.presence_end(before) if before is not None else None,
    }


def milog_warnings(impact: ChangeImpact) -> List[str]:
    """Spec 9.5/P26: nur bei einer Verkürzung — Konto-/Monatszeit-Satz bei
    ``milog_working_time_account`` oder ``agreed_monthly_hours``, der allgemeine
    Mindestlohnsatz bei JEDER (Minijobber ohne Kennzeichen, Risiko 9).

    Teil A (Task 11): die Kennzeichen aus dem Snapshot am Wirkungsdatum
    (``impact.new_schedule``), nie aus der User-Zeile."""
    if not impact.is_shortening:
        return []
    out = []
    schedule = impact.new_schedule
    if schedule.milog_working_time_account or schedule.agreed_monthly_hours:
        out.append(MILOG_ACCOUNT_WARNING)
    out.append(MILOG_GENERAL_WARNING)
    return out


def preview_fields(impact: ChangeImpact) -> dict:
    """Spec 11.3: die neuen Vorschau-Felder aus EINEM flush/Rollback-Lauf.

    Plan 2026-11-21 Task 3: ``time_entry_changes`` listet ALLE neu gekappten
    Einträge (auch die anerkannten — die Liste bleibt stabil, während Häkchen
    gesetzt werden), Zähler und Verlust rechnen über ``logged_changes``."""
    changed = impact.logged_changes
    recognized_keys = frozenset(str(i) for i in impact.recognized_ids)
    return {
        "changed_weekdays": impact.changed_weekdays,
        "affected_time_entries": len(changed),
        "time_entry_months": impact.months,
        "time_entry_changes": [_change_out(c, impact, recognized_keys) for c in impact.reclamp.changed],
        "skipped_time_entries": [
            {"entry_id": str(s.entry_id), "date": s.date, "reason": s.reason} for s in impact.reclamp.skipped],
        "not_extendable_count": len(impact.reclamp.flagged),
        "not_extendable_entries": [_change_out(c, impact, recognized_keys) for c in impact.reclamp.flagged],
        "is_shortening": impact.is_shortening,
        "shortening_reasons": impact.shortening_reasons,
        "shortening_closed_years": impact.shortening_closed_years,
        "earliest_lossless_date": impact.earliest_lossless_date,
        "earliest_lossless_note": impact.earliest_lossless_note,
        # Spec 9.5 (a)/12.1: der heute offene Eintrag (P1) zählt zu den verlierenden
        # Einträgen, steht aber nicht in ``time_entry_changes`` — ohne das Feld
        # nennte der Kasten eine kleinere Zahl als ``criteria_text`` in der 400.
        "open_entry_loses": impact.open_entry_loses,
        "lost_credited_hours": round(float(sum((c.old_net - c.new_net for c in changed if c.new_net < c.old_net),
                                               _ZERO)), 2),  # #592: exakt summiert, Anzeige 0,01 h
        "target_delta_hours": float(impact.target_delta),
        "credited_delta_hours": float(impact.credited_delta),
        "saldo_delta_hours": float(impact.saldo_delta),
        "open_day_saldo_delta_hours": float(impact.open_day_saldo_delta),
        "absence_f1_adjustments": sum(1 for a in impact.absences if a.f1_clamped),
        "absence_credit_reductions": [
            {"absence_id": str(a.absence_id), "date": a.date, "old_hours": float(a.old_hours),
             "new_hours": float(a.new_hours)} for a in impact.credit_reductions],
        "stale_entries_closed": impact.stale_closed,
        "arbzg_findings": impact.arbzg,
        "milog_warning": milog_warnings(impact),
        "affected_absences": len(impact.absences),
        "vacation_entitlement": entitlement_out(impact.entitlement, impact.entitlement_preview_years),
    }


def entitlement_out(entitlement: dict, years) -> List[dict]:
    """Spec A4 Vorschau: Anspruch bisher → neu für die übergebenen Jahre
    (Wirkungsjahr und Folgejahr, ``ChangeImpact.entitlement_preview_years``)."""
    return [{"year": y, "before": float(entitlement[y][0]), "after": float(entitlement[y][1])}
            for y in years]


def entitlement_unchanged_out(db: Session, user: User, effective_from: date) -> List[dict]:
    """Vorschau ohne Lauf (Snapshot unverändert oder blockiert): bisher == neu
    aus EINER Berechnung je Jahr."""
    years = (effective_from.year, effective_from.year + 1)
    current = _entitlements(db, user, years)
    return entitlement_out({y: (v, v) for y, v in current.items()}, years)


def _hm(hours) -> str:
    """Stunden als „H:MM" (Betrag) — Minutenformat aus ``work_window_service``."""
    return work_window_service._hm(int(round(abs(Decimal(str(hours))) * 60)))


def _signed(hours) -> str:
    """Anzeige-Vorzeichen: echtes Minus U+2212 (Spec 11.4), sonst „+"."""
    return ("−" if Decimal(str(hours)) < 0 else "+") + _hm(hours)


def criteria_text(impact: ChangeImpact) -> str:
    """Spec 11.4: {Kriterien} — „3 Einträge verlieren angerechnete Zeit;
    Überstundenkonto −3:45 h; 1 Abwesenheits-Gutschrift sinkt" bzw. „Soll heute
    +1:00 h während eingestempelt"."""
    parts = []
    if SHORTENING_ENTRIES in impact.shortening_reasons:
        n = sum(1 for c in impact.logged_changes if c.new_net < c.old_net) + (1 if impact.open_entry_loses else 0)
        parts.append("1 Eintrag verliert angerechnete Zeit" if n == 1 else f"{n} Einträge verlieren angerechnete Zeit")
    if SHORTENING_SALDO in impact.shortening_reasons:
        if impact.saldo_delta < 0:
            parts.append(f"Überstundenkonto {_signed(impact.saldo_delta)} h")
        if impact.open_day_saldo_delta < 0:
            parts.append(f"Soll heute {_signed(-impact.open_day_saldo_delta)} h während eingestempelt")
        if impact.saldo_delta >= 0 and impact.open_day_saldo_delta >= 0:
            years = ", ".join(str(y) for y in impact.shortening_closed_years)
            parts.append(f"Überstundenkonto im abgeschlossenen Jahr {years} gesenkt")
    if SHORTENING_ABSENCE_CREDIT in impact.shortening_reasons:
        n = len(impact.credit_reductions)
        parts.append("1 Abwesenheits-Gutschrift sinkt" if n == 1 else f"{n} Abwesenheits-Gutschriften sinken")
    if SHORTENING_VACATION_ENTITLEMENT in impact.shortening_reasons:
        # Nur die Jahre, deren Anspruch rückwirkend sinkt — dieselbe Menge, die
        # ``run_change`` klassifiziert hat (kein zweites „heute", F071/F122).
        for y in impact.entitlement_lost_years:
            old, new = impact.entitlement[y]
            parts.append(f"Urlaubsanspruch {y} {reclamp_audit.format_days_de(old)} → "
                         f"{reclamp_audit.format_days_de(new)} Tage")
    return "; ".join(parts)


def protection_error(impact: ChangeImpact, reason, *, deleting: bool, reset_offered: bool) -> Optional[str]:
    """Spec 9.5/11.4 — ``None`` = speicherbar, sonst der 400-Text. Reihenfolge:
    fehlender Grund/Haken → „Sonstiges" ohne zweiten Haken. ``reason`` trägt die
    vier ``RetroReasonFields`` (Anlege- bzw. DELETE-Body) oder ist ``None``.

    Ein abgeschlossenes Jahr sperrt NICHT (Kundenfall 2026-11-02, war bis 1.21.0
    eine harte 400): die Verkürzung braucht wie jede rückwirkende Verkürzung
    Grund und Haken, die Sammelzeile protokolliert beides, und die Antwort trägt
    ``stale_year_closing_warning`` („Jahresabschluss erneut ausführen")."""
    if not impact.is_shortening:
        return None
    complete = bool(reason is not None and reason.retroactive_reason_type
                    and reason.retroactive_reason_text and reason.wage_risk_confirmed)
    if not complete:
        crit = criteria_text(impact)
        if deleting:
            head = f"Das Löschen verkürzt rückwirkend ({crit}): {_ASK}"
            if reset_offered and impact.earliest_lossless_date is not None:
                return (f"{head} – oder ab dem {impact.earliest_lossless_date:%d.%m.%Y} "
                        f"auf den vorherigen Stand zurücksetzen.")
        else:
            head = f"Rückwirkende Verkürzung ({crit}): {_ASK}"
            earliest = impact.earliest_lossless_date
            if earliest is not None:
                text = f"{head} – oder die Änderung ab dem {earliest:%d.%m.%Y} wirksam werden lassen"
                if (SHORTENING_VACATION_ENTITLEMENT in impact.shortening_reasons
                        and (earliest.month, earliest.day) != (1, 1)):
                    # F122: auch ab diesem Datum sinkt der Anspruch des Jahres —
                    # nur nicht rückwirkend, sondern anteilig für den Rest.
                    text += f" (der Urlaubsanspruch {earliest.year} sinkt dann anteilig)"
                return f"{text}."
        if impact.earliest_lossless_note:
            return f"{head} – oder abbrechen: {impact.earliest_lossless_note}"
        return f"{head} – oder abbrechen."
    if reason.retroactive_reason_type == "sonstiges" and not reason.other_reason_risk_confirmed:
        return SONSTIGES_CONFIRM_DETAIL
    return None


def reset_body(predecessor, effective_from: date, change_id) -> dict:
    """P13/9.7 — fertiger Anlege-Body „ab ‹Datum› auf den vorherigen Stand
    zurücksetzen": der Vorgänger-Snapshot samt neuen Blöcken; ein Altfenster
    trägt der Server selbst nach (der Schreibweg nimmt keine Altfenster an),
    deshalb nur Modusfelder und — ohne Fenster — ``remove_legacy_window``.

    Teil A: immer mit den fünf Vertragsfeldern des Vorgängers (auch im
    Block-Modus; ``agreed_monthly_hours`` ``None`` = abgeleitet)."""
    agreed = predecessor.agreed_monthly_hours
    body: dict = {
        "effective_from": effective_from.isoformat(), "reset_of_change_id": str(change_id),
        "vacation_days": float(predecessor.vacation_days),
        "track_hours": bool(predecessor.track_hours),
        "milog_working_time_account": bool(predecessor.milog_working_time_account),
        "agreed_monthly_hours": None if agreed is None else float(agreed),
        "use_fixed_monthly_target": bool(predecessor.use_fixed_monthly_target),
    }
    if predecessor.rotation is not None:
        # #613: der Wechsel als Ganzes (die Mittelspalten leitet der Server ab).
        body["rotation"] = work_blocks_service.rotation_to_input(predecessor.rotation.rotation)
        return body
    parsed = (None if predecessor.blocks is None
              else work_blocks_service.ParsedWeek(predecessor.blocks, predecessor.block_pauses))
    if parsed is not None and not work_blocks_service.is_legacy_week(parsed):
        body["blocks"] = work_blocks_service.week_blocks_to_json(parsed.blocks, parsed.pauses)
        return body
    if predecessor.use_daily_schedule:
        body["use_daily_schedule"] = True
        for key, value in zip(work_blocks_service.HOURS_FIELDS, predecessor.day_hours):
            body[key] = None if value is None else float(value)
    else:
        body["use_daily_schedule"] = False
        body["weekly_hours"] = float(predecessor.weekly_hours)
    body["work_days_per_week"] = int(predecessor.work_days_per_week)
    if parsed is None:
        body["remove_legacy_window"] = True
    return body
