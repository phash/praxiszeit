"""
ArbZG utility functions shared across routers and services.
"""
from datetime import date, time
from typing import Iterable, NamedTuple, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.hours_format import format_hours_hm

# §2 Abs. 4 ArbZG: mindestens 2 Stunden Nachtzeit = Nachtarbeit
NIGHT_THRESHOLD_MINUTES = 120


def is_night_work(start_time: Optional[time], end_time: Optional[time]) -> bool:
    """
    Gibt True zurück wenn >2h Nachtzeit (23:00–06:00) überschnitten werden (§2 Abs. 4 / §6 ArbZG).
    Returns False if either argument is None.
    """
    if not start_time or not end_time:
        return False

    def to_min(t: time) -> int:
        return t.hour * 60 + t.minute

    s = to_min(start_time)
    e = to_min(end_time)
    # Gesamtreview 1.20 (Fund 32): Beginn == Ende ist kein 24-h-Dienst, sondern
    # ein vollständig gekappter Eintrag (Kollaps außerhalb der Hülle, 0 h,
    # ``work_window_service._clamp_core``) — jeder Schreibweg verlangt sonst
    # Ende > Beginn. Ohne diese Abfrage zählte jeder solche Eintrag als
    # Nachtarbeit (420 Nachtminuten, gleich welche Uhrzeit).
    if e == s:
        return False
    if e < s:  # Mitternachtsübergang
        e += 1440

    # Nachtzeit-Segmente in Minuten seit Tagesbeginn:
    # 0–360 = 00:00–06:00, 1380–1440 = 23:00–24:00, 1440–1800 = 00:00–06:00 (Folgetag)
    night_minutes = (
        max(0, min(e, 360) - max(s, 0))        # 00:00–06:00
        + max(0, min(e, 1440) - max(s, 1380))  # 23:00–24:00
        + max(0, min(e, 1800) - max(s, 1440))  # 00:00–06:00 (nach Mitternacht)
    )
    return night_minutes > NIGHT_THRESHOLD_MINUTES


# ---------------------------------------------------------------------------
# § 3 ArbZG: mehr als 10 Stunden am Tag nur mit Begründung
# ---------------------------------------------------------------------------

MAX_DAILY_HOURS_HARD = 10.0  # § 3 ArbZG: Höchstgrenze je Tag

# Quelle der Protokollzeile (``time_entry_audit_logs.source``, varchar(40)).
MAX_HOURS_SOURCE = "max_hours_exception"

# Mindestlänge nach ``strip()`` wie bei der Pausenausnahme (``BREAK_WAIVER_MIN_LENGTH``).
MAX_HOURS_REASON_MIN_LENGTH = 10

# Beide 422-Texte enthalten „Begründung für mehr als 10 Stunden“ — daran erkennt
# die Oberfläche, dass sie nach der Begründung fragen kann.
MAX_HOURS_REASON_HINT = (
    "Mit einer Begründung für mehr als 10 Stunden lässt sich die geleistete Zeit trotzdem speichern."
)
MAX_HOURS_REASON_TOO_SHORT_HINT = (
    "Die Begründung für mehr als 10 Stunden ist zu kurz – bitte mindestens "
    f"{MAX_HOURS_REASON_MIN_LENGTH} Zeichen angeben."
)


# Protokoll, wenn die Begründung mit dem ANDEREN Eintrag des Tages entfällt (ohne ihren Text).
MAX_HOURS_REASON_OLD_NOTE = "Mehr als 10 Stunden: mit Begründung"
MAX_HOURS_REASON_DROPPED_NOTE = "Begründung entfallen, der Tag liegt nicht mehr über 10 Stunden"


class MaxHoursCheck(NamedTuple):
    hours: float           # angerechnete Tagessumme mit dem neuen/geänderten Eintrag
    reason: Optional[str]  # Begründung, die der Eintrag nach dem Speichern trägt
    required: bool         # diese Eingabe braucht eine Begründung (und hat sie)
    documented: bool       # Begründung neu erfasst oder für diese Eingabe genutzt → Protokollvermerk
    replaces: bool = False  # ersetzt eine gespeicherte Begründung durch einen anderen Text


def max_hours_reason_too_short(reason: Optional[str]) -> bool:
    text = (reason or "").strip()
    return bool(text) and len(text) < MAX_HOURS_REASON_MIN_LENGTH


def checked_max_hours_reason(reason: Optional[str]) -> Optional[str]:
    """Getrimmte Begründung, ``None`` ohne Text; zu kurz → 422."""
    if max_hours_reason_too_short(reason):
        raise HTTPException(status_code=422, detail=MAX_HOURS_REASON_TOO_SHORT_HINT)
    return (reason or "").strip() or None


def max_hours_warning(hours: float) -> str:
    return (
        f"DAILY_HOURS_HARD: Tagesarbeitszeit beträgt {format_hours_hm(hours)} h und "
        f"überschreitet die gesetzliche Höchstgrenze von {MAX_DAILY_HOURS_HARD:.0f}h (§3 ArbZG)."
    )


def enforce_max_hours(
    db: Session, user, day: date, start: time, end: time, *,
    break_minutes: int, uncredited_minutes: int, reason: Optional[str],
    before=None, time_relevant: bool = True,
) -> MaxHoursCheck:
    """§ 3 ArbZG: DIE eine Regel für mehr als 10 Stunden an allen Eingabewegen
    (MA- und Admin-Anlegen/-Bearbeiten, Antrag stellen und genehmigen). § 18-Befreite
    prüft der Aufrufer nicht. Geleistete Zeit muss sich erfassen lassen (§ 16), daher
    keine absolute Sperre: ohne Begründung 422, mit Begründung (mindestens
    ``MAX_HOURS_REASON_MIN_LENGTH`` Zeichen) wird gespeichert.

    Maßstab ist die ANGERECHNETE Tagessumme. ``before`` = gespeicherter Stand des
    Eintrags (Objekt oder Snapshot-Dict), ``None`` bei einer Neuanlage. Keine
    Begründung braucht

    * eine Bearbeitung ohne Zeitänderung (``time_relevant``), und
    * die Korrektur nach UNTEN eines Tages, der schon über 10 h liegt — außer am
      automatisch geschlossenen Eintrag: 23:59 ist kein Stempel, jedes echte Ende
      wäre dort eine „Verkürzung“.

    Fehlt ``reason``, gilt die gespeicherte Begründung weiter, solange der Eintrag am
    selben Tag bleibt und der Tag schon über 10 h lag. Liegt der Tag nicht mehr über
    10 h, entfällt sie; die der übrigen Einträge leert :func:`drop_obsolete_max_hours_reasons`."""
    from app.routers.time_entries import _calculate_daily_net_hours  # Lazy: Zirkelbezug

    get = before.get if isinstance(before, dict) else (lambda k: getattr(before, k))
    same_day = before is not None and get("date") == day
    entry_id = get("id") if before is not None else None

    def day_hours(s, e, brk, unc) -> float:
        return _calculate_daily_net_hours(
            db=db, user_id=user.id, entry_date=day, start_time=s, end_time=e,
            break_minutes=brk or 0, uncredited_minutes=unc or 0,
            exclude_entry_id=entry_id, tenant_id=user.tenant_id,
        )

    hours = day_hours(start, end, break_minutes, uncredited_minutes)
    stored = get("max_hours_exception_reason") if same_day else None
    previous = (
        day_hours(get("start_time"), get("end_time"), get("break_minutes"), get("uncredited_minutes"))
        if same_day and get("end_time") is not None else None
    )
    # Ohne Zeitänderung zählt der gespeicherte Stand (``hours`` kann neu gekappt sein).
    if (hours if time_relevant or previous is None else previous) <= MAX_DAILY_HOURS_HARD:
        return MaxHoursCheck(hours, None if time_relevant else stored, False, False)

    # Lag der Tag nicht über 10 h, gehört ein gespeicherter Text nicht zu dieser neuen Zeit
    # (z. B. nach einer Neukappung, die Begründungen stehen lässt).
    if previous is None or previous <= MAX_DAILY_HOURS_HARD:
        stored = None
    text = checked_max_hours_reason(reason) or stored
    shortens_real_stamp = (
        previous is not None and not get("auto_closed")
        and previous > MAX_DAILY_HOURS_HARD and hours < previous
    )
    required = time_relevant and not shortens_real_stamp
    if required and not text:
        raise HTTPException(status_code=422, detail=(
            f"Tagesarbeitszeit würde {format_hours_hm(hours)} h betragen und überschreitet die "
            f"gesetzliche Höchstgrenze von {MAX_DAILY_HOURS_HARD:.0f} h (§3 ArbZG). {MAX_HOURS_REASON_HINT}"
        ))
    return MaxHoursCheck(
        hours, text, required, documented=bool(text) and (required or text != stored),
        replaces=bool(stored) and text != stored,
    )


def drop_obsolete_max_hours_reasons(
    db: Session, user_id, tenant_id, days: Iterable[Optional[date]], *,
    changed_by, source: str, change_request_id=None,
) -> None:
    """Begründungen für mehr als 10 Stunden an Tagen leeren, deren angerechnete
    Summe nicht mehr über 10 h liegt — auch am NICHT bearbeiteten Eintrag des Tages.
    Sonst nennen Journal und Exporte eine Überschreitung, die es nicht mehr gibt, und
    der alte Text deckte später neue Zeit. Nach jedem Ändern oder Löschen eines
    Eintrags aufrufen (bei Datumswechsel alter und neuer Tag), vor dem Commit; die
    Ankersperre der Person hält der Aufrufer. Je geleertem Eintrag eine Protokollzeile."""
    from app.models import TimeEntry
    from app.routers.admin_helpers import _create_audit_log  # Lazy: Zirkelbezug
    from app.routers.time_entries import _net_minutes

    db.flush()  # die Session läuft mit ``autoflush=False``
    for day in {d for d in days if d is not None}:
        entries = db.query(TimeEntry).filter(
            TimeEntry.user_id == user_id,
            TimeEntry.tenant_id == tenant_id,  # F-026
            TimeEntry.date == day,
            TimeEntry.end_time.isnot(None),
        ).all()
        minutes = sum(
            _net_minutes(e.start_time, e.end_time, e.break_minutes or 0, e.uncredited_minutes or 0)
            for e in entries
        )
        if minutes > MAX_DAILY_HOURS_HARD * 60:
            continue
        for entry in entries:
            if entry.max_hours_exception_reason is None:
                continue
            entry.max_hours_exception_reason = None
            log = _create_audit_log(
                db, entry.id, user_id, changed_by, action="update", old_entry=entry, new_entry=entry,
                source=source, change_request_id=change_request_id, tenant_id=tenant_id,
            )
            log.old_note, log.new_note = MAX_HOURS_REASON_OLD_NOTE, MAX_HOURS_REASON_DROPPED_NOTE
