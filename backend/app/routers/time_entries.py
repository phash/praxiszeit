from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from app.core.hours_format import format_hours_hm
from app.schemas.validators import PlausibleDate  # Audit 2026-12 (R1-E2-03)
from app.services.date_filters import date_in_year, date_in_month
from typing import List, Optional
from datetime import datetime, date, time, timezone
from app.services.timezone_service import LOCAL_TZ, now_local as _now_local, today_local as _today_local
from app.database import get_db
from app.models import (
    User, TimeEntry, UserRole, TimeEntryAuditLog,
    ChangeRequest, ChangeRequestType, ChangeRequestStatus, YearCarryover,
)
from app.services import settings_service, milog_service, calculation_service, presence_service, special_days_service
from app.services import entry_guard_service, mixed_day_service, rest_time_service
from app.middleware.auth import get_current_user
from app.schemas.time_entry import (
    TimeEntryCreate, TimeEntryUpdate, TimeEntryResponse,
    ClockInRequest, ClockOutRequest, ClockStatusResponse, DayBlocksResponse,
)
from app.schemas.time_entry import assert_date_change_not_future
from app.services.holiday_service import is_holiday
from app.services.break_validation_service import validate_daily_break, break_waiver_rejection
from app.services.arbzg_utils import (
    MAX_DAILY_HOURS_HARD, MAX_HOURS_REASON_TOO_SHORT_HINT, MAX_HOURS_SOURCE,
    drop_obsolete_max_hours_reasons, enforce_max_hours, is_night_work, max_hours_reason_too_short, max_hours_warning,
)
from app.routers.admin_helpers import _create_audit_log, lock_user_row
from uuid import UUID as UUIDType

router = APIRouter(prefix="/api/time-entries", tags=["time-entries"])


# #144 §4 ArbZG: audit-log source marker for a documented break waiver.
# Must stay < 40 chars (time_entry_audit_logs.source is varchar(40)).
BREAK_WAIVER_SOURCE = "break_waiver"  # 12 chars

# #120 (Review N3, 2026-10-10): EIN Text für „unbekannte ID" und „fremder Eintrag".
# Ein Mitarbeiter darf weder am Statuscode noch am Antworttext erkennen, dass die ID
# eines Kollegen existiert — bis dahin sagte der Text es („Eintrag nicht gefunden"
# gegen „Zeiteintrag nicht gefunden"). Beide Zweige in GET/PUT/DELETE nutzen diese
# Konstante, damit sie nicht wieder auseinanderlaufen.
ENTRY_NOT_FOUND = "Zeiteintrag nicht gefunden"

# P3 (Spec 2026-10-08): ein anerkannter Eintrag (``credit_override``) ändert sich
# für Mitarbeitende nur per Änderungsantrag — Bearbeiten UND Löschen (PUT/DELETE
# und die löschende Abwesenheitsbuchung ``absences.create_absence`` teilen den
# Text, damit sie nicht auseinanderlaufen).
CREDIT_OVERRIDE_EMPLOYEE_DETAIL = "Anerkannter Eintrag – Änderung bitte per Änderungsantrag."


def audit_entry_with_exceptions(
    db: Session, entry: TimeEntry, changed_by_id, *, action: str, old_entry=None,
    break_waiver: bool, max_hours: bool, source: str = "manual", change_request_id=None,
) -> None:
    """Protokollzeile eines gespeicherten Eintrags. Eine dokumentierte Ausnahme steht als
    Quelle: §4-Pause ``break_waiver``, mehr als 10 Stunden ``max_hours_exception``.
    Kommen beide zusammen, folgt für die zweite eine eigene Zeile (wie beim Ausstempeln)."""
    sources = ([BREAK_WAIVER_SOURCE] if break_waiver else []) + ([MAX_HOURS_SOURCE] if max_hours else [])
    common = dict(change_request_id=change_request_id, tenant_id=entry.tenant_id)
    _create_audit_log(
        db, entry.id, entry.user_id, changed_by_id, action=action, old_entry=old_entry,
        new_entry=entry, source=sources[0] if sources else source, **common,
    )
    for extra in sources[1:]:
        _create_audit_log(
            db, entry.id, entry.user_id, changed_by_id, action="update",
            new_entry=entry, source=extra, **common,
        )


def _pending_approval_response(cr: ChangeRequest, *, change: bool, break_error: Optional[str],
                               max_hours: Optional[float]) -> JSONResponse:
    """202: die Eingabe wurde als Antrag eingereicht (§4-Ausnahme und/oder mehr als 10 h)."""
    what = "Die Änderung" if change else "Der Eintrag"
    if max_hours is None:
        detail = ("Pflicht-Pause-Ausnahme zur Genehmigung eingereicht. "
                  f"{what} wird nach Admin-Freigabe wirksam.")
    else:
        detail = ("Mehr als 10 Stunden am Tag muss die Verwaltung genehmigen. Der Antrag ist "
                  f"eingereicht; {what[0].lower()}{what[1:]} wird mit der Genehmigung wirksam.")
    warnings = [f"BREAK_WAIVER_PENDING: {break_error}"] if break_error else []
    if max_hours is not None:
        warnings.append(
            f"MAX_HOURS_PENDING: Tagesarbeitszeit würde {format_hours_hm(max_hours)} h betragen und "
            f"überschreitet die gesetzliche Höchstgrenze von {MAX_DAILY_HOURS_HARD:.0f} h (§3 ArbZG)."
        )
    return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content={
        "status": "pending_approval",
        "change_request_id": str(cr.id),
        "detail": detail,
        "warnings": warnings,
    })


def _break_exception_requires_approval(db: Session, tenant_id) -> bool:
    """Read the per-practice toggle whether break-waivers need admin approval."""
    return settings_service.get_bool_setting(
        db, "break_exception_requires_approval", tenant_id=tenant_id
    )


MAX_DAILY_HOURS_WARN = 8.0          # §3 ArbZG: Regelgrenze (Warnung)
MAX_WEEKLY_HOURS_WARN = 48.0        # §3 ArbZG: 6 Werktage × 8h Durchschnitt = 48h/Woche
MAX_NIGHT_WORKER_DAILY_WARN = 8.0   # §6 Abs. 2 ArbZG: Tageslimit für Nachtarbeitnehmer


def _net_minutes(st: time, et: time, brk: int, uncredited: int) -> int:
    """Netto-Arbeitszeit eines Eintrags in GANZEN Minuten (Grundlage von
    ``_net_hours`` und der Tages-/Wochensummen, Invarianten siehe dort)."""
    mins = (et.hour * 60 + et.minute) - (st.hour * 60 + st.minute)
    return max(0, mins - brk - uncredited)


def _net_hours(st: time, et: time, brk: int, uncredited: int) -> float:
    """Calculate net working hours from start/end time, break minutes and the
    uncredited minutes between work blocks (Spec 2026-10-08, E13).

    Invariant: et > st. This is NOT over-midnight aware on purpose — the system
    models over-midnight shifts as two separate entries, and end<=start is
    rejected on every write path (schema + router validation; the XLS importer
    skips such rows in execute_import). Reinterpreting et<st as "+1 day" would
    silently turn a data-entry error (e.g. swapped start/end) into a 16h shift,
    so we keep the max(0, …) floor as a last-resort guard instead.

    ``uncredited`` ist Pflicht: ohne ihn ergäbe „gestempelt 08:00–18:30,
    gekappt auf 18:15" bei einer Lücke von 2:30 h 10,25 h und HTTP 422, obwohl
    nur 7,75 h angerechnet sind (Spec 7.1).
    """
    return _net_minutes(st, et, brk, uncredited) / 60.0


def _calculate_daily_net_hours(
    db: Session,
    user_id: UUIDType,
    entry_date: date,
    start_time: time,
    end_time: time,
    break_minutes: int,
    *,
    uncredited_minutes: int,
    exclude_entry_id=None,
    tenant_id=None,
) -> float:
    """Sum up all net hours for a user on a given date, including the new/updated entry.

    Bestehende Einträge tragen ihr gespeichertes ``uncredited_minutes`` bei;
    ``uncredited_minutes`` des neuen/geänderten Eintrags ist Pflicht (Spec 7.1),
    damit keine Aufrufstelle die Lücke still mitzählt.

    Summiert GANZE Minuten und teilt erst die Summe durch 60: die Summe der
    Gleitkommastunden je Eintrag lag genau auf der Grenze knapp darüber
    (2:00 + 6:10 + 1:50 h = 10.000000000000002 > ``MAX_DAILY_HOURS_HARD`` →
    HTTP 422 bei genau 10:00 h). So gilt ``> 10.0`` genau bei > 600 Minuten —
    deckungsgleich mit ``presence_service`` („angerechnet ≤ 10 h", P14).
    """
    query = db.query(TimeEntry).filter(
        TimeEntry.user_id == user_id,
        TimeEntry.date == entry_date,
        TimeEntry.end_time.isnot(None),
    )
    # F-026: expliziter Tenant-Filter zusätzlich zu RLS (belt-and-suspenders).
    if tenant_id is not None:
        query = query.filter(TimeEntry.tenant_id == tenant_id)
    if exclude_entry_id:
        query = query.filter(TimeEntry.id != exclude_entry_id)
    existing = query.all()

    total_min = sum(
        _net_minutes(e.start_time, e.end_time, e.break_minutes, e.uncredited_minutes or 0)
        for e in existing
    )
    total_min += _net_minutes(start_time, end_time, break_minutes, uncredited_minutes)
    return total_min / 60.0


def _calculate_weekly_net_hours(
    db: Session,
    user_id: UUIDType,
    entry_date: date,
    start_time: time,
    end_time: time,
    break_minutes: int,
    *,
    uncredited_minutes: int,
    exclude_entry_id=None,
    tenant_id=None,
) -> float:
    """Sum all net hours for the ISO calendar week containing entry_date, including the new/updated entry.

    ``uncredited_minutes`` wie im Tageshelfer (Pflicht; bestehende Einträge
    mit ihrem gespeicherten Wert). Summe in ganzen Minuten wie dort — sonst
    ergaben genau 48:00 h 48.00000000000001 und eine ``WEEKLY_HOURS_WARNING``
    neben ``PRESENCE_WEEKLY_HOURS`` (P22).
    """
    from datetime import timedelta
    # Monday of that ISO week
    monday = entry_date - timedelta(days=entry_date.weekday())
    sunday = monday + timedelta(days=6)

    query = db.query(TimeEntry).filter(
        TimeEntry.user_id == user_id,
        TimeEntry.date >= monday,
        TimeEntry.date <= sunday,
        TimeEntry.end_time.isnot(None),
    )
    # F-026: expliziter Tenant-Filter zusätzlich zu RLS (belt-and-suspenders).
    if tenant_id is not None:
        query = query.filter(TimeEntry.tenant_id == tenant_id)
    if exclude_entry_id:
        query = query.filter(TimeEntry.id != exclude_entry_id)
    existing = query.all()

    total_min = sum(
        _net_minutes(e.start_time, e.end_time, e.break_minutes, e.uncredited_minutes or 0)
        for e in existing
    )
    total_min += _net_minutes(start_time, end_time, break_minutes, uncredited_minutes)
    return total_min / 60.0



def _enrich_response(
    response: "TimeEntryResponse",
    entry: TimeEntry,
    current_user: User,
    db: Session,
    warnings: "list[str] | None" = None,
) -> "TimeEntryResponse":
    """Set computed fields on a TimeEntryResponse."""
    response.is_editable = _compute_is_editable(entry, current_user)
    weekday = entry.date.weekday()
    holiday = is_holiday(db, entry.date, tenant_id=current_user.tenant_id)
    response.is_sunday_or_holiday = weekday == 6 or bool(holiday)
    response.is_night_work = (
        is_night_work(entry.start_time, entry.end_time)
        if entry.end_time else False
    )
    response.warnings = warnings or []
    return response


def _compute_is_editable(entry: TimeEntry, current_user: User) -> bool:
    """Check if a time entry is editable by the current user."""
    if current_user.role == UserRole.ADMIN:
        return True
    return entry.date == _today_local()


def _assert_within_employment_window(user: User, d: date) -> None:
    """400, wenn ``d`` vor ``first_work_day`` oder nach ``last_work_day`` der
    Person liegt. Eine Quelle für Einstempeln, Anlegen und den Datumswechsel
    beim Bearbeiten (#502) — gleicher Wortlaut an allen drei Stellen."""
    if user.first_work_day and d < user.first_work_day:
        raise HTTPException(status_code=400, detail="Datum liegt vor dem ersten Arbeitstag")
    if user.last_work_day and d > user.last_work_day:
        raise HTTPException(status_code=400, detail="Datum liegt nach dem letzten Arbeitstag")


def _milog_account_in_month(db: Session, user: User, d: date) -> bool:
    """Teil A (Task 11): #377-Push-Warnungen nur, wenn der Monatsvertrag des
    EINTRAGS-Monats ein MiLoG-Arbeitszeitkonto führt (nie das Live-Feld der
    User-Zeile, nie der Monat von heute — ein nachträglich bearbeiteter Eintrag
    eines Kontomonats warnt auch, wenn das Konto inzwischen beendet ist)."""
    return calculation_service.month_contract(db, user, d.year, d.month).milog_working_time_account


def _clock_in_start_taken_detail(start: time) -> str:
    """409-Text, wenn das Einstempeln auf dem Beginn eines heutigen Eintrags
    landen würde (Gesamtreview 1.20). Nennt den Ausweg: den vorhandenen Eintrag
    bearbeiten oder ab der Folgeminute stempeln (dann ist der Beginn frei)."""
    hhmm = start.strftime("%H:%M")
    return (
        f"Einstempeln nicht möglich: Ein Zeiteintrag von heute beginnt bereits um "
        f"{hhmm}, und der neue Eintrag würde ebenfalls um {hhmm} beginnen. Bitte den "
        f"vorhandenen Eintrag in der Zeiterfassung bearbeiten oder nach {hhmm} "
        f"erneut einstempeln."
    )


def _get_open_entry(db: Session, user_id, with_lock: bool = False, tenant_id=None) -> Optional[TimeEntry]:
    """Find an open (clocked-in, no end_time) entry for the user."""
    query = db.query(TimeEntry).filter(
        TimeEntry.user_id == user_id,
        TimeEntry.end_time.is_(None),
    )
    # F-026: expliziter Tenant-Filter zusätzlich zu RLS (belt-and-suspenders) —
    # dieser Lookup liegt im Clock-in/out-Schreibpfad.
    if tenant_id is not None:
        query = query.filter(TimeEntry.tenant_id == tenant_id)
    if with_lock:
        query = query.with_for_update()
    return query.first()


AUTO_CLOSED_CODE = "AUTO_CLOSED"
# Präfix der Notiz eines automatisch geschlossenen Eintrags (Bestand seit F-043;
# nichts parst ihn, der deutsche Vermerk folgt dahinter).
AUTO_CLOSE_NOTE_MARK = "[auto-closed]"


def _fmt_hm(minutes: int) -> str:
    return f"{minutes // 60}:{minutes % 60:02d}"


def auto_close_findings(db: Session, owner: User, entry: TimeEntry) -> list[str]:
    """#540 (A1-04): §3/§4-Befunde eines automatisch geschlossenen Eintrags —
    dieselben Regeln wie beim Ausstempeln (Tagessumme in ganzen Minuten,
    §4 über den ganzen Tag mit den Lückensegmenten des Eintrags). Leer für
    §18-befreite Personen und offene Einträge. Lesend; DIE eine Quelle für den
    Vermerk am Eintrag, den Hinweis an die Person und die Verwaltungsliste."""
    if owner is None or owner.exempt_from_arbzg or entry.end_time is None:
        return []
    from app.services import work_window_service
    findings: list[str] = []
    daily = _calculate_daily_net_hours(
        db=db, user_id=entry.user_id, entry_date=entry.date,
        start_time=entry.start_time, end_time=entry.end_time,
        break_minutes=entry.break_minutes or 0,
        uncredited_minutes=entry.uncredited_minutes or 0,
        exclude_entry_id=entry.id, tenant_id=entry.tenant_id,
    )
    if daily > MAX_DAILY_HOURS_HARD:
        findings.append(
            f"Tagesarbeitszeit {_fmt_hm(round(daily * 60))} h über der Höchstgrenze von "
            f"{MAX_DAILY_HOURS_HARD:.0f} h (§ 3 ArbZG)"
        )
    segs = [] if entry.credit_override else work_window_service.gap_segments(
        db, owner, entry.date, entry.start_time, entry.end_time,
        work_window_service.grace_for_entry(db, entry), credit_override=False,
    )
    if validate_daily_break(
        db=db, user=owner, entry_date=entry.date,
        start_time=entry.start_time, end_time=entry.end_time,
        break_minutes=entry.break_minutes or 0, uncredited_segments=segs,
        exclude_entry_id=entry.id, tenant_id=entry.tenant_id,
    ):
        findings.append("Pflicht-Pause fehlt (§ 4 ArbZG)")
    return findings


def auto_close_notice(entry: TimeEntry, findings: list[str]) -> str:
    """Hinweis an die Person (``warnings``-Fläche, Code ``AUTO_CLOSED``)."""
    text = (
        f"{AUTO_CLOSED_CODE}: Ihr offener Eintrag vom {entry.date.strftime('%d.%m.%Y')} "
        f"(ab {entry.start_time.strftime('%H:%M')}) wurde automatisch geschlossen – "
        f"angerechnet bis {entry.end_time.strftime('%H:%M')}."
    )
    if findings:
        text += " Prüfung: " + "; ".join(findings) + "."
    return text + " Bitte das tatsächliche Arbeitsende per Änderungsantrag nachtragen."


def _close_stale_entry(
    db: Session,
    entry: TimeEntry,
    *,
    changed_by_id=None,
    attempted_end: Optional[datetime] = None,
    reclamp_mixed_day: bool = True,
) -> str:
    """Close a stale open entry of a previous day.

    Spec E36/E42 (7.1 Nr. 13): läuft über ``clamp`` — das Ende 23:59 wird auf
    die Hülle (letzter Block + Puffer) gekappt, ``raw_end_time`` = 23:59, die
    Lückenminuten folgen dem Zeitpaar. Puffer = der gespeicherte des Eintrags
    aus ``clock_in`` (E80, ``grace_for_entry``). P18: ``auto_closed`` = True —
    23:59 ist dann ein synthetischer Wert, kein Stempel (nie anerkennen, nie als
    Anwesenheit oder „nicht angerechnet" zählen). Ohne Blöcke bleibt 23:59
    ungekappt (wie bisher) — ebenso bei ``track_hours=False``, halboffenem
    Altfenster und Hülle bis 23:59 —, gekennzeichnet wird trotzdem
    (Grenzfall von ``work_window_service.end_is_correction``).

    #540 (A1-04): danach §3/§4 wie beim Ausstempeln (``auto_close_findings``);
    Befunde und — beim Ausstempeln nach Mitternacht (A2-7) — der Zeitpunkt des
    Ausstempelversuchs (``attempted_end``) stehen als Vermerk in der Notiz (und
    damit im Protokoll und in den Exporten). Rückgabe: der Hinweis an die
    Person (``AUTO_CLOSED: …``); die Verwaltung sieht offene Fälle über
    ``GET /api/admin/time-entries/auto-closed``.

    F-043: Does NOT commit — the caller's transaction owns the commit (und hält
    die Ankersperre, P5). Writes a TimeEntryAuditLog row with action=update /
    source=auto_close so stale auto-closes can be traced and so §3 ArbZG
    violations on previous days are not silently lost.
    """
    from app.services import work_window_service

    # Gekappt wird gegen die Person des Eintrags, nicht gegen den Aufrufer
    # (``changed_by_id`` kann künftig eine Admin sein, PR3/P23).
    owner = db.query(User).filter(
        User.id == entry.user_id,
        User.tenant_id == entry.tenant_id,  # F-026
    ).first()
    old_end_time = entry.end_time
    old_note = entry.note

    r = work_window_service.clamp(
        db, owner, entry.date, entry.start_time, work_window_service.AUTO_CLOSE_RAW_END,
        work_window_service.grace_for_entry(db, entry),
        credit_override=entry.credit_override,
    )
    entry.end_time = r.eff_end
    entry.raw_end_time = r.raw_end
    entry.uncredited_minutes = r.uncredited_minutes
    if r.grace_minutes is not None:
        entry.clamp_grace_minutes = r.grace_minutes
    entry.auto_closed = True
    db.flush()

    findings = auto_close_findings(db, owner, entry)
    trace = (
        f"{AUTO_CLOSE_NOTE_MARK} Nicht ausgestempelt – automatisch geschlossen, "
        f"angerechnet bis {entry.end_time.strftime('%H:%M')}."
    )
    if findings:
        trace += " Prüfung: " + "; ".join(findings) + "."
    if attempted_end is not None:
        trace += (
            f" Ausstempelversuch am {attempted_end.strftime('%d.%m.%Y')} "
            f"um {attempted_end.strftime('%H:%M')}."
        )
    entry.note = f"{entry.note} {trace}" if entry.note else trace

    audit = TimeEntryAuditLog(
        time_entry_id=entry.id,
        user_id=entry.user_id,
        changed_by=changed_by_id or entry.user_id,
        action="update",
        source="auto_close",
        old_date=entry.date,
        old_start_time=entry.start_time,
        old_end_time=old_end_time,
        old_break_minutes=entry.break_minutes,
        old_note=old_note,
        new_date=entry.date,
        new_start_time=entry.start_time,
        new_end_time=entry.end_time,
        new_break_minutes=entry.break_minutes,
        new_note=entry.note,
        tenant_id=entry.tenant_id,
    )
    db.add(audit)
    db.flush()
    # R1-B2-E2: Misch-Tag neu klemmen. ``reclamp_mixed_day=False`` nur für die
    # Arbeitszeit-Änderung (``wh_change_service.run_change``): deren Schritt 6
    # klemmt den Wirkungsbereich selbst, ihre Vorschau schreibt kein Protokoll.
    if reclamp_mixed_day:
        mixed_day_service.reclamp_days(db, owner, [entry.date],
                                       changed_by=changed_by_id or entry.user_id,
                                       source="auto_close")
    return auto_close_notice(entry, findings)


# #540 (A1-04/A2-7): wie weit die Stempeluhr nach unkorrigierten automatisch
# geschlossenen Einträgen zurückschaut, und wie viele sie höchstens nennt.
AUTO_CLOSED_LOOKBACK_DAYS = 62
AUTO_CLOSED_MAX_LISTED = 5


def uncorrected_auto_closed(db: Session, *, tenant_id, user_id=None, since: date,
                            until: date, limit: int) -> list:
    """Automatisch geschlossene Einträge, deren Ende noch niemand eingetragen hat
    (``auto_closed`` fällt erst mit einem tatsächlichen Ende, P18), neueste zuerst
    — mit dem Kennzeichen, ob schon ein offener Änderungsantrag dazu läuft.
    F-026: Mandantenfilter auf beiden Tabellen."""
    q = db.query(TimeEntry).filter(
        TimeEntry.tenant_id == tenant_id,
        TimeEntry.auto_closed.is_(True),
        TimeEntry.end_time.isnot(None),
        TimeEntry.date >= since,
        TimeEntry.date <= until,
    )
    if user_id is not None:
        q = q.filter(TimeEntry.user_id == user_id)
    entries = q.order_by(TimeEntry.date.desc(), TimeEntry.start_time.desc()).limit(limit).all()
    if not entries:
        return []
    pending = {
        row[0] for row in db.query(ChangeRequest.time_entry_id).filter(
            ChangeRequest.tenant_id == tenant_id,
            ChangeRequest.status == ChangeRequestStatus.PENDING,
            ChangeRequest.time_entry_id.in_([e.id for e in entries]),
        ).all()
    }
    return [(e, e.id in pending) for e in entries]


def stale_carryover_hint(db: Session, owner: User, year: int) -> Optional[str]:
    """Hinweis für die Verwaltungsliste „automatisch geschlossen“: der Übertrag der
    Person aus dem Jahresabschluss ``year`` weicht vom heutigen Kontostand ab — das
    automatische Ende kam nach dem Abschluss dazu. Verglichen wird der Wert, damit der
    Hinweis nach einem erneuten Abschluss verschwindet. Nur melden (Fix #5)."""
    row = db.query(YearCarryover.overtime_hours).filter(
        YearCarryover.tenant_id == owner.tenant_id,  # F-026
        YearCarryover.user_id == owner.id,
        YearCarryover.year == year + 1,
        YearCarryover.source == "year_closing",
    ).first()
    if row is None:
        return None
    account = calculation_service.get_overtime_account(db, owner, year, 12)
    if abs(float(account) - float(row[0])) < 0.01:  # Spalte trägt zwei Stellen
        return None
    return calculation_service.closed_year_warning_text([year])


def _auto_closed_for_clock_status(db: Session, user: User, today: date) -> list:
    """Für die Stempeluhr: eigene unkorrigierte Auto-Close-Einträge ohne
    offenen Antrag, mit dem Hinweis samt §3/§4-Befunden in ``warnings``."""
    from datetime import timedelta
    out = []
    for e, has_pending in uncorrected_auto_closed(
        db, tenant_id=user.tenant_id, user_id=user.id,
        since=today - timedelta(days=AUTO_CLOSED_LOOKBACK_DAYS), until=today,
        limit=AUTO_CLOSED_MAX_LISTED,
    ):
        if has_pending:
            continue
        resp = TimeEntryResponse.model_validate(e)
        _enrich_response(resp, e, user, db,
                         warnings=[auto_close_notice(e, auto_close_findings(db, user, e))])
        out.append(resp)
    return out


# --- Clock endpoints (must be BEFORE /{entry_id} to avoid route conflicts) ---

def _toblockless_workday_net_minutes(db: Session, user: User, today: date) -> int:
    """#494: angerechnete Minuten der HEUTE abgeschlossenen Einträge.

    ``net_hours`` ist derselbe Wert, der ins Ist geht (gekappte Zeit #201, Pause
    abgezogen, nie negativ) — die Karte rechnet ihn bewusst nicht aus Start/Ende
    nach. Über ``presence_service.credited_minutes`` in ganzen Minuten
    (``TimeEntry.net_minutes``, #592); bis 1.26 trug ``net_hours`` nur 0,01 h,
    drei Einträge à 20 Min. ergaben summiert 59 statt 60.
    ``closed_entries`` filtert wie bisher auf Person, Mandant (F-026), den Tag
    und gesetztes Ende.
    """
    return presence_service.credited_minutes(
        presence_service.closed_entries(db, user, today, today)
    )


def _running_credited_minutes(db: Session, user: User, open_entry, now: datetime) -> int:
    """#494 / Ultrareview: angerechnete Minuten des LAUFENDEN Eintrags bis „jetzt"
    — dieselbe Regel wie beim Ausstempeln (``clamp`` mit ``grace_for_entry``):
    Hüllenende und die Lücke zwischen den Arbeitszeit-Blöcken zählen nicht, eine
    schon erfasste Pause wird abgezogen. Vorher zählte die Wanduhrzeit (Mo 08–12
    + 15–18, eingestempelt 08:00, jetzt 16:00 → 480 statt 330 Min.).

    Ein an der Hülle gekappter Beginn kann nach „jetzt" liegen (#201) — dann 0,
    ``clamp`` wird mit verkehrter Reihenfolge gar nicht erst aufgerufen.
    Frontend-Zwilling (lokales Weiterzählen): ``utils/workBlocks.ts::runningCreditedMinutes``."""
    from app.services import work_window_service

    now_time = now.time().replace(second=0, microsecond=0, tzinfo=None)
    if open_entry.start_time is None or now_time <= open_entry.start_time:
        return 0
    r = work_window_service.clamp(
        db, user, open_entry.date, open_entry.start_time, now_time,
        work_window_service.grace_for_entry(db, open_entry),
        credit_override=open_entry.credit_override,
    )
    span = (r.eff_end.hour * 60 + r.eff_end.minute) - (r.eff_start.hour * 60 + r.eff_start.minute)
    return max(0, span - r.uncredited_minutes - (open_entry.break_minutes or 0))


def _today_target_hours(db: Session, user: User, today: date) -> float:
    """#494 F1: heute zu stempelnde Stunden (Präsenz-Soll), kein Vertrags-Tagessoll.

    Vorher las das Frontend ``user.hours_<wochentag>`` bzw. ``weekly_hours /
    work_days_per_week`` live von der User-Zeile — bei einer heute wirksamen
    Stundenänderung der falsche Wert.

    Review F1: über ``get_day_presence_target`` statt des reinen
    Wochentags-Vertragswerts — Feiertag, ganztägige Abwesenheit (jeden Typs),
    halber/freier 24./31.12. und das Beschäftigungsfenster ergeben 0 bzw. das
    anteilige Soll, sonst stand die Karte dort rot auf „0:00 von 8:00 h heute".
    """
    return float(calculation_service.get_day_presence_target(db, user, today))


def _today_special_day_label(db: Session, user: User, today: date, target_hours: float) -> Optional[str]:
    """Teil B: Beschriftung eines verkürzten Tages — nur, wenn die Person heute
    ein Präsenz-Soll hat (``target_hours`` aus :func:`_today_target_hours`). Das
    deckt Wochenende, Feiertag, Beschäftigungsfenster, Tag ohne Stundenzählung,
    freien Wochentag und ganztägige Abwesenheit ab — ohne eigene Abfragen."""
    if target_hours <= 0:
        return None
    cfg = special_days_service.get_special_day_config(db, user.tenant_id, today.year)
    return special_days_service.day_label(today, cfg)


def _clock_blocks_and_grace(db: Session, user: User, today: date, open_entry) -> tuple:
    """Spec 2026-10-08, 8.4/11.1/14 (PR2): Blöcke des Tages ``today`` als
    ``{"start", "end"}`` und der Puffer, mit dem ``clock_out`` kappen wird — der
    gespeicherte des offenen Eintrags (E80), sonst der aktuelle
    Mandanten-Puffer. Ohne Stundenzählung kappt nichts → keine Blöcke.
    Drittes Element: Werktag ohne Blöcke (``credit_blocks`` → ``[]``) — dort
    wird nichts angerechnet, das Frontend rechnet dann mit 0.

    Die Blöcke kommen datumsaufgelöst über ``get_scheduled_blocks`` (leer am
    Wochenende, an Feiertagen und freien Sondertagen, #484) — nie aus der
    Live-Spalte ``users.work_blocks``. ``/day-blocks`` ruft die Funktion mit
    einem beliebigen Datum und ohne offenen Eintrag (Gesamtreview B6)."""
    from app.services import work_blocks_service, work_window_service

    grace = (
        work_window_service.grace_for_entry(db, open_entry)
        if open_entry is not None
        else work_window_service.get_grace_minutes(db, user.tenant_id)
    )
    # Teil A: Stundenzählung laut Snapshot des Tages, nicht die User-Zeile.
    if not calculation_service.tracks_hours_on(db, user, today):
        return [], grace, False
    day = work_window_service.credit_blocks(db, user, today)
    blocks = [
        {
            "start": work_blocks_service.minutes_to_hhmm(start),
            "end": work_blocks_service.minutes_to_hhmm(end),
        }
        for start, end in day or []
    ]
    return blocks, grace, day == []


@router.get("/clock-status", response_model=ClockStatusResponse)
def get_clock_status(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get the current clock-in/out status for the authenticated user.

    #494: zusätzlich ``today_net_minutes`` (Tages-Ist inkl. bereits
    abgeschlossener Einträge) und ``today_target_hours`` (heute zu stempelnde
    Stunden aus ``get_day_presence_target`` — 0 an freien Tagen, siehe
    ``_today_target_hours``).
    """
    today = _today_local()
    open_entry = _get_open_entry(db, current_user.id, tenant_id=current_user.tenant_id)

    # Security-Review 2026-10-26: unter Impersonation (#370, rein lesend) wird
    # nichts geschrieben — auch dieser GET schließt dann keinen alten Eintrag
    # (sonst entstünde ein Protokolleintrag im Namen der Person). Angezeigt
    # wird der Stand, den die Person nach dem Auto-Close sähe: nicht
    # eingestempelt.
    if (open_entry is not None and open_entry.date != today
            and getattr(request.state, "is_impersonating", False)):
        open_entry = None

    # If the open entry is from a previous day, auto-close it.
    # P5: Ankersperre, danach den offenen Eintrag NEU lesen (ein paralleler
    # Schreiber kann ihn inzwischen geschlossen oder ersetzt haben).
    if open_entry is not None and open_entry.date != today:
        lock_user_row(db, current_user.tenant_id, current_user.id)
        # Ohne ``expire`` gäbe die zweite Abfrage dasselbe Objekt der
        # Identity-Map mit den VOR der Sperre gelesenen Werten zurück (Datum,
        # Notiz) — „neu lesen" hieße dann nur „Filter neu auswerten".
        db.expire(open_entry)
        open_entry = _get_open_entry(
            db, current_user.id, with_lock=True, tenant_id=current_user.tenant_id,
        )
        if open_entry is not None and open_entry.date != today:
            _close_stale_entry(db, open_entry, changed_by_id=current_user.id)
            db.commit()  # F-043: /clock-status owns the commit
            open_entry = None

    closed_minutes = _toblockless_workday_net_minutes(db, current_user, today)
    target_hours = _today_target_hours(db, current_user, today)
    special_day_label = _today_special_day_label(db, current_user, today, target_hours)
    # Spec 2026-10-08 (11.1): in JEDEM Zweig — auch nach dem Stale-Auto-Close
    # (``open_entry`` ist dann None → Mandanten-Puffer) und gerade im nicht
    # eingestempelten Zustand (Dashboard-Status in der Lücke, E69).
    blocks_today, grace_minutes, blockless_workday = _clock_blocks_and_grace(db, current_user, today, open_entry)
    # Gesamtreview 1.20 (Fund 24): eine Neuanlage kappt mit dem AKTUELLEN
    # Mandanten-Puffer (E80), nicht mit dem des offenen Eintrags.
    from app.services import work_window_service
    tenant_grace_minutes = (
        grace_minutes if open_entry is None
        else work_window_service.get_grace_minutes(db, current_user.tenant_id)
    )

    auto_closed_entries = _auto_closed_for_clock_status(db, current_user, today)

    if not open_entry:
        return ClockStatusResponse(
            auto_closed_entries=auto_closed_entries,
            is_clocked_in=False,
            today_net_minutes=closed_minutes,
            today_target_hours=target_hours,
            today_special_day_label=special_day_label,
            blocks_today=blocks_today,
            blockless_workday=blockless_workday,
            grace_minutes=grace_minutes,
            tenant_grace_minutes=tenant_grace_minutes,
        )

    # Calculate elapsed minutes in local time
    now = _now_local()
    start_dt = datetime.combine(open_entry.date, open_entry.start_time, tzinfo=LOCAL_TZ)
    elapsed = int((now - start_dt).total_seconds() / 60)
    running_net = _running_credited_minutes(db, current_user, open_entry, now)

    response_entry = TimeEntryResponse.model_validate(open_entry)
    _enrich_response(response_entry, open_entry, current_user, db)

    return ClockStatusResponse(
        auto_closed_entries=auto_closed_entries,
        is_clocked_in=True,
        current_entry=response_entry,
        elapsed_minutes=elapsed,
        today_net_minutes=closed_minutes + running_net,
        today_target_hours=target_hours,
        today_special_day_label=special_day_label,
        blocks_today=blocks_today,
        blockless_workday=blockless_workday,
        grace_minutes=grace_minutes,
        tenant_grace_minutes=tenant_grace_minutes,
    )


@router.get("/day-blocks", response_model=DayBlocksResponse)
def get_day_blocks(
    day: PlausibleDate = Query(..., alias="date", description="Tag (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Gesamtreview 1.20 B6 (PR2 Task 17): Arbeitszeit-Blöcke und Puffer eines
    beliebigen Tages der EIGENEN Person.

    Die Zeiterfassung prüft §4 vor dem Speichern und ergänzt bei einem neuen
    Eintrag > 6 h ohne Pause 30 Min (Spec 8.4: nicht, wenn die Lücke zwischen den
    Blöcken §4 deckt). Beides brauchte die Blöcke des ZIELdatums — sie kannte aber
    nur die von heute (``/clock-status``) und rechnete an jedem anderen Tag ohne
    Blöcke: bei geteiltem Dienst fälschlich gesperrt bzw. Pause zusätzlich zur
    Lücke. Kein ``user_id``: die Zeiterfassung ist die eigene Ansicht. Rein
    lesend, keine Ankersperre (wie die Vorschauen, Spec 9.3).
    """
    blocks, grace, blockless = _clock_blocks_and_grace(db, current_user, day, None)
    return DayBlocksResponse(date=day, blocks=blocks, blockless_workday=blockless, grace_minutes=grace)


@router.post("/clock-in", response_model=TimeEntryResponse, status_code=status.HTTP_201_CREATED)
def clock_in(
    body: ClockInRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Clock in: create a time entry with start_time=now, end_time=NULL."""
    # VULN-009 / Review 2026-07-14: unter READ COMMITTED sperrt ein
    # `SELECT ... FOR UPDATE` auf NULL Treffer (die typische Lage vor dem
    # ERSTEN Einstempeln des Tages) gar nichts — man kann keine Phantomzeile
    # sperren. Zwei echt-gleichzeitige clock-in-Requests sehen dann BEIDE
    # "kein offener Eintrag" und legen beide eine neue Zeile an; bisher wurde
    # das nur zufällig durch `uq_tenant_user_date_start` aufgefangen (weil
    # start_time auf die Minute gerundet wird), nicht durch den Lock unten.
    # Serialize concurrent clock-ins for THIS user: die Anker-Sperre auf der
    # (existierenden) User-Zeile greift wirklich (anders als ein FOR UPDATE auf
    # dem noch nicht existierenden offenen TimeEntry), so a truly-concurrent
    # second clock-in blocks here, then sees the first's committed open entry via
    # _get_open_entry and returns the "already clocked in" path instead of
    # inserting a duplicate. (Same pattern as absences.py's User-row anchor lock.)
    # Audit 2026-07-31 (Restklasse): ueber den gemeinsamen Helfer, also
    # ``FOR NO KEY UPDATE`` — clock_in schreibt danach TimeEntry- und
    # Audit-Zeilen mit Fremdschluesseln auf ``users``. Zwei Anker schliessen
    # sich weiterhin gegenseitig aus, die Serialisierung bleibt also erhalten;
    # Begruendung im Kopf von ``admin_helpers``.
    lock_user_row(db, current_user.tenant_id, current_user.id)

    # `_get_open_entry(with_lock=True)` bleibt als defense-in-depth: sobald die
    # Zeile existiert (Stale-Entry von gestern, s.u.), sperrt FOR UPDATE hier
    # echt und verhindert eine parallele Änderung/Auto-Close-Race auf genau
    # dieser Zeile. Gegen den Kaltstart-Wettlauf genügt bei clock_out
    # (existierende offene Zeile) diese Zeilensperre; den Anker nimmt clock_out
    # trotzdem zuerst, wegen P5 (Spec 2026-10-08: Snapshot-Konsistenz gegenüber
    # laufenden Arbeitszeit-Änderungen) — nicht zurückbauen.
    open_entry = _get_open_entry(db, current_user.id, with_lock=True, tenant_id=current_user.tenant_id)
    auto_close_notice_text = None
    if open_entry:
        if open_entry.date != _today_local():
            # Stale entry from a previous day: auto-close in the same
            # transaction as the new clock-in. F-043: no intermediate
            # commit, so the row-lock held by _get_open_entry stays alive
            # until the new entry is persisted.
            # #540 (A1-04): der Hinweis (§3/§4-Befunde) geht an die Person.
            auto_close_notice_text = _close_stale_entry(db, open_entry, changed_by_id=current_user.id)
        else:
            raise HTTPException(
                status_code=400,
                detail="Bereits eingestempelt. Bitte zuerst ausstempeln.",
            )

    now = _now_local()

    # Check first/last work day
    _assert_within_employment_window(current_user, now.date())

    # #201: clamp early start to [soll_start − grace]; preserve raw stamp.
    from app.services import work_window_service
    grace = work_window_service.get_grace_minutes(db, current_user.tenant_id)
    start_t = now.time().replace(second=0, microsecond=0)
    _r = work_window_service.clamp(
        db, current_user, now.date(), start_t, None, grace, credit_override=False,
    )
    eff_start, raw_start = _r.eff_start, _r.raw_start

    # UNIQUE (tenant, user, date, start_time): Duplikatprüfung auf dem Beginn,
    # der unten tatsächlich geschrieben wird — wie ``create_time_entry``, beide
    # Bearbeiten-Routen und die Antragsgenehmigung (Gesamtreview 1.20). Vor der
    # Hülle landet jedes Einstempeln auf deren Beginn (07:30 und 07:40 → 07:45);
    # wer nach einem Fehlstempel aus- und gleich wieder einstempelt, kollidierte
    # bis dahin erst am Index (IntegrityError → HTTP 500, der Stempel war weg).
    # Ohne Blöcke dasselbe, wenn Aus- und Einstempeln in dieselbe Minute fallen.
    # Ein offener Eintrag von heute ist oben schon abgefangen — der Treffer ist
    # also immer ein abgeschlossener, den die Person heute bearbeiten darf.
    _taken = db.query(TimeEntry.id).filter(
        TimeEntry.user_id == current_user.id,
        TimeEntry.tenant_id == current_user.tenant_id,  # F-026
        TimeEntry.date == now.date(),
        TimeEntry.start_time == eff_start,
    ).first()
    if _taken is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_clock_in_start_taken_detail(eff_start),
        )
    # #538 (A1-02): kein Einstempeln INNERHALB eines heutigen Eintrags — die
    # Stempelminute gegen die Anwesenheit der übrigen Einträge des Tages (ein
    # Eintrag, der genau jetzt endet, stößt nur an).
    entry_guard_service.assert_no_overlap(
        db, tenant_id=current_user.tenant_id, user_id=current_user.id, day=now.date(),
        candidate=entry_guard_service.interval(start_t, None, on=now.date(), today=now.date(), now=start_t),
        today=now.date(), now=start_t,
    )

    entry = TimeEntry(
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
        date=now.date(),
        start_time=eff_start,
        raw_start_time=raw_start,
        # Spec 7.1 Nr. 1: offen → 0, Lücken zählen erst mit dem Ende.
        uncredited_minutes=_r.uncredited_minutes,
        # Spec E79/E80: Neuanlage merkt sich den aktuellen Puffer; clock_out
        # kappt das Ende später mit genau diesem Wert (None = keine Blöcke).
        clamp_grace_minutes=_r.grace_minutes,
        end_time=None,
        break_minutes=0,
        note=body.note,
    )

    # §5 ArbZG: Ruhezeit-Warnung (11h seit letztem Arbeitsende)
    clock_in_warnings: list[str] = []
    if auto_close_notice_text:
        clock_in_warnings.append(auto_close_notice_text)
    # #462: Vor der Hülle meldet EARLY_START die Kappung (zielgruppengerecht,
    # keine zweite WORK_WINDOW_CLAMPED-Meldung — zwei Warnungen fuer eine
    # Kappung waeren Laerm). Spec 6.2/7.1 Nr. 1: wer ZWISCHEN zwei Bloecken
    # einstempelt, bekommt den gemeinsamen Lueckentext („angerechnet wird erst
    # ab …").
    if raw_start is not None:
        clock_in_warnings.append(
            f"EARLY_START: Du hast vor deinem Soll-Beginn eingestempelt — angerechnet ab {eff_start.strftime('%H:%M')}."
        )
    else:
        # Spec 6.2: Einstempeln zwischen zwei Bloecken (K2) — derselbe Text wie
        # ueberall, angerechnet wird erst ab dem Ende der Luecke.
        _gap_warn = work_window_service.clamp_warning(
            db, current_user, now.date(), _r, for_employee=current_user.role != UserRole.ADMIN,
        )
        if _gap_warn:
            clock_in_warnings.append(_gap_warn)
    # §5 ArbZG (11 h Ruhezeit) — R1-D-01: dieselbe Prüfung wie an allen
    # Schreibwegen (``rest_time_service.rest_time_warnings``): Rohstempel, beim
    # automatisch geschlossenen Vortag (auch dem eben im selben Request
    # geschlossenen) das wirksame Ende statt 23:59 (P18, Gesamtreview 1.20 B1),
    # über UTC (#540 A1-10). MZ-01: ein früherer Eintrag am selben Tag
    # (geteilter Dienst) ist Pause, keine Ruhezeit — dann beginnt dieser
    # Eintrag den Tag nicht und es wird nichts gemeldet.
    clock_in_warnings.extend(rest_time_service.rest_time_warnings(db, current_user, entry))

    db.add(entry)
    db.commit()
    db.refresh(entry)

    # Dieselben berechneten Felder wie /clock-status und /clock-out
    # (is_sunday_or_holiday stand hier vorher fest auf False).
    response = _enrich_response(
        TimeEntryResponse.model_validate(entry), entry, current_user, db, clock_in_warnings,
    )
    response.is_editable = True
    return response


@router.post("/clock-out", response_model=TimeEntryResponse)
def clock_out(
    body: ClockOutRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Clock out: set end_time=now and break_minutes on the open entry."""
    # P5 (Spec 2.10): Ankersperre als ERSTE Datenbankaktion — vor Puffer,
    # Snapshot und clamp, vor der Zeilensperre auf den offenen Eintrag. Sonst
    # kappt ein Ausstempeln während einer laufenden Arbeitszeit-Änderung noch
    # gegen den alten Snapshot und entgeht deren Neuberechnung.
    lock_user_row(db, current_user.tenant_id, current_user.id)
    open_entry = _get_open_entry(db, current_user.id, with_lock=True, tenant_id=current_user.tenant_id)

    if not open_entry:
        raise HTTPException(
            status_code=400,
            detail="Nicht eingestempelt. Bitte zuerst einstempeln.",
        )

    # Stale entry from a previous day (z. B. Ausstempeln am Morgen danach).
    # #540 (A2-7): bis dahin schloss der Pfad den Eintrag auf 23:59 und
    # antwortete 400 — der Zeitpunkt des Ausstempelns war nirgends gespeichert.
    # Jetzt steht er im Vermerk des automatisch geschlossenen Eintrags (Notiz,
    # Protokoll ``auto_close``), die Antwort ist der geschlossene Eintrag samt
    # Hinweis ``AUTO_CLOSED``, und die Stempeluhr bietet den vorbelegten
    # Änderungsantrag für das tatsächliche Ende an (``auto_closed_entries`` in
    # ``/clock-status``). Dienste über Mitternacht gibt es nicht (Produkt-
    # entscheidung, Handbuch) — der Stempel nach Mitternacht ist deshalb kein
    # Ende des alten Eintrags.
    if open_entry.date != _today_local():
        notice = _close_stale_entry(
            db, open_entry, changed_by_id=current_user.id, attempted_end=_now_local(),
        )
        # B-H1: get_db only commits on a successful return — commit here.
        db.commit()
        db.refresh(open_entry)
        stale_response = TimeEntryResponse.model_validate(open_entry)
        _enrich_response(stale_response, open_entry, current_user, db, warnings=[notice])
        return stale_response

    now = _now_local()
    new_end_time = now.time().replace(second=0, microsecond=0)
    exempt = current_user.exempt_from_arbzg

    # #201: clamp late end to [soll_end + grace]; preserve raw stamp.
    from app.services import work_window_service
    # E80: Einzel-Neukappung des offenen Eintrags mit SEINEM Puffer aus clock_in.
    grace = work_window_service.grace_for_entry(db, open_entry)
    # Spec 8.2: Lückensegmente für §4 aus DEMSELBEN Kappungslauf (Ultrareview 1.20).
    _r, _segs = work_window_service.clamp_with_segments(
        db, current_user, open_entry.date, open_entry.start_time, new_end_time, grace,
        credit_override=open_entry.credit_override,
    )
    eff_end, raw_end = _r.eff_end, _r.raw_end

    # #540 (A1-09): eine Pause so lang wie die Anwesenheit oder länger ist keine
    # Pause — vor dem Schreiben (der Eintrag bleibt offen, die Pause lässt sich
    # im selben Dialog korrigieren).
    _span_error = entry_guard_service.break_span_error(
        open_entry.raw_start_time or open_entry.start_time, raw_end or eff_end, body.break_minutes,
    )
    if _span_error:
        raise HTTPException(status_code=400, detail=_span_error)

    # §3 ArbZG: check daily hours before committing – skipped for exempt users
    daily_hours = _calculate_daily_net_hours(
        db=db,
        user_id=current_user.id,
        entry_date=open_entry.date,
        start_time=open_entry.start_time,
        end_time=eff_end,
        break_minutes=body.break_minutes,
        uncredited_minutes=_r.uncredited_minutes,
        exclude_entry_id=open_entry.id,
        tenant_id=current_user.tenant_id,
    )
    # Review R2-b: §3 ArbZG (10h-Höchstgrenze) darf das Ausstempeln NICHT mit
    # 422 blockieren. Die Arbeitszeit IST zum Ausstempel-Zeitpunkt bereits
    # geleistet — ein 422 ließe (über das get_db-Rollback) den offenen Eintrag
    # ohne end_time zurück, sodass der MA dauerhaft eingestempelt bleibt und
    # jeder Ausstempel-Versuch erneut 422t. Stattdessen wird der Eintrag
    # wahrheitsgemäß geschlossen (§16-Nachweis) und der §3-Verstoß weiter unten
    # als deutliche Warnung ausgegeben — analog zur nicht-blockierenden
    # §4-Pausen-Prüfung. Die harte 422-Sperre bleibt an den Pfaden mit frei
    # wählbaren Zeiten (manueller Eintrag, Antrag) bestehen, solange dort keine
    # Begründung mitkommt (``enforce_max_hours``).

    # #499 (Kundenmeldung): §4 ArbZG wird über den ganzen TAG geprüft — und
    # anders als §3 BLOCKIERT ein Verstoß das Ausstempeln jetzt (400), solange
    # weder ausreichende Pause noch eine zulässige Begründung mitkommt. Bis
    # 1.19.x war das nur eine weiche Warnung; zusammen mit dem Ausstempel-Dialog,
    # der allein den laufenden Eintrag ansah, ließen sich so zwei aneinander-
    # gereihte Einträge (08:49–13:59 + 13:59–18:00) ohne Pause und ohne
    # Begründung schließen. Anders als bei §3 kann die Person den Verstoß im
    # selben Aufruf beheben (Pause eintragen oder — falls erlaubt — begründen),
    # sie bleibt also nicht dauerhaft eingestempelt. Geprüft wird VOR dem
    # Schreiben: der get_db-Rollback lässt den Eintrag dann unverändert offen.
    waiver_reason = (body.break_waiver_reason or "").strip()
    break_error = None
    if not exempt:
        break_error = validate_daily_break(
            db=db,
            user=current_user,
            entry_date=open_entry.date,
            start_time=open_entry.start_time,
            end_time=eff_end,
            break_minutes=body.break_minutes,
            uncredited_segments=_segs,
            exclude_entry_id=open_entry.id,
            tenant_id=current_user.tenant_id,
        )
        if break_error:
            rejection = break_waiver_rejection(
                db, current_user.tenant_id, break_error, waiver_reason,
            )
            if rejection:
                raise HTTPException(status_code=400, detail=rejection)

    open_entry.end_time = eff_end
    open_entry.raw_end_time = raw_end
    open_entry.auto_closed = False  # P18: echtes Ende gestempelt
    # Spec 7.1 Nr. 2 (E11): die Lückenminuten folgen dem geschriebenen Ende.
    open_entry.uncredited_minutes = _r.uncredited_minutes
    if _r.grace_minutes is not None:
        open_entry.clamp_grace_minutes = _r.grace_minutes
    open_entry.break_minutes = body.break_minutes
    if body.note:
        open_entry.note = body.note
    # #540 (A1-11): §10-Ausnahmegrund direkt beim Ausstempeln (Sonn-/Feiertag);
    # ohne Angabe bleibt ein vorhandener Grund stehen.
    if body.sunday_exception_reason:
        open_entry.sunday_exception_reason = body.sunday_exception_reason
    # §3/§14 ArbZG: Begründung für mehr als 10 Stunden — hier freiwillig und nie ein
    # Grund, nicht auszustempeln (auch nicht, wenn sie zu kurz ist: dann nur Hinweis).
    _over_max_hours = not exempt and daily_hours > MAX_DAILY_HOURS_HARD
    _max_hours_too_short = _over_max_hours and max_hours_reason_too_short(body.max_hours_exception_reason)
    _max_hours_reason = (body.max_hours_exception_reason or "").strip()
    _max_hours_documented = _over_max_hours and bool(_max_hours_reason) and not _max_hours_too_short
    if _max_hours_documented:
        open_entry.max_hours_exception_reason = _max_hours_reason
    # R1-B2-E2: Misch-Tag — erst mit dem Ende hat der Eintrag Arbeitszeit.
    mixed_day_service.reclamp_days(db, current_user, [open_entry.date], changed_by=current_user.id,
                                   source="clock_out")

    db.commit()
    db.refresh(open_entry)

    # H-2 (§16 ArbZG / EuGH C-55/18, Review 2026-06-23): jeden normalen
    # Ausstempelvorgang protokollieren — bisher nur bei break_waiver. Ohne Audit
    # zeigte ein spaeteres Admin-Edit als "original" die Admin-gesetzte Zeit statt
    # des echten Stempelzeitpunkts. Quelle 'clock_out' (<= varchar(40)).
    _create_audit_log(
        db,
        open_entry.id,
        open_entry.user_id,
        current_user.id,
        action="update",
        new_entry=open_entry,
        source="clock_out",
        tenant_id=current_user.tenant_id,
    )
    if _max_hours_documented:
        _create_audit_log(
            db, open_entry.id, open_entry.user_id, current_user.id, action="update",
            new_entry=open_entry, source=MAX_HOURS_SOURCE, tenant_id=current_user.tenant_id,
        )
    db.commit()
    db.refresh(open_entry)

    clock_out_warnings: list[str] = []
    # #462: dasselbe beim Ausstempeln — hier wird das ENDE gekappt. Gemeldet wird
    # nur, was tatsächlich gespeichert ist: clock_out schreibt allein das Ende, der
    # Beginn bleibt, wie clock_in ihn gespeichert hat. Haben sich Blöcke oder
    # Puffer seit dem Einstempeln geändert, kappt clamp den gespeicherten Beginn
    # rechnerisch erneut — eine daraus gemeldete Beginn-Kappung widerspräche dem
    # gespeicherten Eintrag (#462-Klasse, Review Task 3). Der Kollaps-Text bleibt
    # gleich (dort ist eff_start == start), der Lückenanteil ebenso (Lücken liegen
    # hinter der Hüllkante).
    _clamp_warn = work_window_service.clamp_warning(
        db, current_user, open_entry.date,
        _r._replace(eff_start=open_entry.start_time, raw_start=None),
        for_employee=current_user.role != UserRole.ADMIN,
    )
    if _clamp_warn:
        clock_out_warnings.append(_clamp_warn)
    if break_error and _break_exception_requires_approval(db, current_user.tenant_id):
        # #540 (A1-06): Genehmigungspflicht gilt auch beim Ausstempeln. Die
        # Arbeitszeit IST geleistet — der Eintrag wird mit dem echten Ende
        # geschlossen (§16, R2-b: nie eingestempelt hängen lassen), die
        # Ausnahme aber nur BEANTRAGT: ein UPDATE-Antrag mit unveränderten
        # Zeiten und der Begründung, den die Verwaltung genehmigt (dann erst
        # steht ``break_waiver_reason`` am Eintrag, Quelle ``break_waiver``)
        # oder ablehnt (der §4-Befund bleibt sichtbar). Zeiten als Echo des
        # wirksamen Stands (``original_*`` = ``proposed_*``): die Genehmigung
        # liest daraus über ``request_*_for_approval`` + ``unclamp_input``
        # wieder genau den gespeicherten Rohstempel.
        cr = ChangeRequest(
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            request_type=ChangeRequestType.UPDATE,
            entry_kind="time_entry",
            status=ChangeRequestStatus.PENDING,
            time_entry_id=open_entry.id,
            proposed_date=open_entry.date,
            proposed_start_time=open_entry.start_time,
            proposed_end_time=open_entry.end_time,
            proposed_break_minutes=open_entry.break_minutes,
            proposed_note=open_entry.note,
            original_date=open_entry.date,
            original_start_time=open_entry.start_time,
            original_end_time=open_entry.end_time,
            original_break_minutes=open_entry.break_minutes,
            original_note=open_entry.note,
            original_uncredited_minutes=open_entry.uncredited_minutes,
            reason=waiver_reason,
            break_waiver_reason=waiver_reason,
            proposed_sunday_exception_reason=open_entry.sunday_exception_reason,
        )
        db.add(cr)
        db.commit()
        db.refresh(open_entry)
        clock_out_warnings.append(f"BREAK_WAIVER_PENDING: {break_error}")
    elif break_error:
        # M-ARB1: die zulässige Begründung (oben durch break_waiver_rejection
        # freigegeben) dokumentiert die §4-Abweichung am Eintrag + im
        # Änderungsprotokoll (source='break_waiver'), wie bei Anlage/Antrag (#144).
        open_entry.break_waiver_reason = waiver_reason
        _create_audit_log(
            db,
            open_entry.id,
            open_entry.user_id,
            current_user.id,
            action="update",
            new_entry=open_entry,
            source=BREAK_WAIVER_SOURCE,
            tenant_id=current_user.tenant_id,
        )
        db.commit()
        db.refresh(open_entry)
        clock_out_warnings.append(f"BREAK_WAIVER: {break_error}")
    if not exempt:
        if daily_hours > MAX_DAILY_HOURS_HARD:
            # Review R2-b: §3-Höchstgrenze überschritten — der Eintrag wurde
            # geschlossen (nicht blockiert), der Verstoß wird hier deutlich
            # gemeldet, damit er sichtbar/auditierbar bleibt.
            _hard = max_hours_warning(daily_hours)
            if _max_hours_too_short:
                _hard = f"{_hard} {MAX_HOURS_REASON_TOO_SHORT_HINT}"
            elif not open_entry.max_hours_exception_reason:
                _hard = f"{_hard} Bitte eine Begründung für mehr als 10 Stunden nachtragen."
            clock_out_warnings.append(_hard)
        elif daily_hours > MAX_DAILY_HOURS_WARN:
            clock_out_warnings.append("DAILY_HOURS_WARNING")
        weekly_hours_out = _calculate_weekly_net_hours(
            db=db,
            user_id=current_user.id,
            entry_date=open_entry.date,
            start_time=open_entry.start_time,
            end_time=eff_end,
            break_minutes=body.break_minutes,
            uncredited_minutes=_r.uncredited_minutes,
            exclude_entry_id=open_entry.id,
            tenant_id=current_user.tenant_id,
        )
        if weekly_hours_out > MAX_WEEKLY_HOURS_WARN:
            clock_out_warnings.append("WEEKLY_HOURS_WARNING")
        if open_entry.date.weekday() == 6:
            clock_out_warnings.append("SUNDAY_WORK")
        if is_holiday(db, open_entry.date, tenant_id=current_user.tenant_id):
            clock_out_warnings.append("HOLIDAY_WORK")
        if (
            current_user.is_night_worker
            and is_night_work(open_entry.start_time, eff_end)
            and daily_hours > MAX_NIGHT_WORKER_DAILY_WARN
        ):
            clock_out_warnings.append(
                f"§6 ArbZG: Nachtarbeitnehmer – Tageslimit 8h überschritten ({format_hours_hm(daily_hours)} h). "
                "Verlängerung auf 10h nur mit 1-Monats-Ausgleich zulässig."
            )

    # #538 (A1-02): das Ausstempeln sperrt NICHT (die Zeit ist geleistet, R2-b)
    # — alle anderen Schreibwege verhindern Überschneidungen; eine dennoch
    # bestehende (Bestand) wird hier deutlich gemeldet.
    _now_t = _now_local()
    _other = entry_guard_service.find_overlap(
        db, tenant_id=current_user.tenant_id, user_id=current_user.id, day=open_entry.date,
        candidate=entry_guard_service.entry_interval(open_entry, today=_now_t.date(), now=_now_t.time()),
        today=_now_t.date(), now=_now_t.time(), exclude_ids=(open_entry.id,),
    )
    if _other is not None:
        clock_out_warnings.append(
            f"ENTRY_OVERLAP: {entry_guard_service.overlap_detail(_other, open_entry.date)}"
        )

    # Spec 8.3/8.4 (P14, P22): weiche Warnungen auf der Anwesenheit laut Stempel
    # und der Pausen-Doppelabzug — nach dem Commit, die Tagessumme enthält den
    # eben geschlossenen Eintrag. §4 „bestanden" = weder 400 (oben) noch Ausnahme.
    clock_out_warnings.extend(presence_service.presence_warnings(
        db, current_user, open_entry.date,
        break_check_passed=break_error is None, entry=open_entry,
    ))

    # #377 § 2 Abs. 2 MiLoG: weiche Warnung, wenn die Konto-Plusstunden dieses
    # Monats (month-to-date, inkl. des eben geschlossenen Eintrags) 50 % der
    # vereinbarten Monatszeit reißen. Unabhängig von `exempt` (keine ArbZG-§18-Frage).
    # Teil A (Task 11): Gate aus dem Monatsvertrag des Eintrags-Monats.
    if _milog_account_in_month(db, current_user, open_entry.date):
        _m = milog_service.milog_50_check(
            db, current_user, open_entry.date.year, open_entry.date.month, up_to_date=open_entry.date)
        if _m:
            clock_out_warnings.append(milog_service.milog_50_warning_text(_m))
        # #377 Baustein 2b: weiche Plausibilitäts-Warnung für Fix-Modus-MA.
        _mx = milog_service.monthly_exceeded_check(
            db, current_user, open_entry.date.year, open_entry.date.month, up_to_date=open_entry.date)
        if _mx:
            clock_out_warnings.append(milog_service.monthly_exceeded_warning_text(_mx))

    response = TimeEntryResponse.model_validate(open_entry)
    _enrich_response(response, open_entry, current_user, db, warnings=clock_out_warnings)
    return response


# --- Standard CRUD endpoints ---

@router.get("/", response_model=List[TimeEntryResponse])
def list_time_entries(
    month: Optional[str] = Query(None, description="Filter by month (YYYY-MM)"),
    user_id: Optional[str] = Query(None, description="Filter by user ID (admin only)"),
    skip: int = Query(0, ge=0, le=1_000_000),  # Audit 2026-11-07 (S2-2): OFFSET-Überlauf → 422
    # zeit-06: Monatsliste nie still abschneiden (Teilstempel/geteilte Dienste), Untergrenze 1.
    limit: int = Query(default=500, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    List time entries.
    Regular users can only see their own entries.
    Admins can filter by user_id.
    """
    # F-026: expliziter Tenant-Filter zusätzlich zu RLS
    query = db.query(TimeEntry).filter(TimeEntry.tenant_id == current_user.tenant_id)

    # If user_id is provided, only admin can filter by it
    if user_id:
        if current_user.role != UserRole.ADMIN:
            raise HTTPException(status_code=403, detail="Zugriff verweigert")
        query = query.filter(TimeEntry.user_id == user_id)
    else:
        # Regular users only see their own entries
        query = query.filter(TimeEntry.user_id == current_user.id)

    # Filter by month if provided
    if month:
        try:
            year, month_num = map(int, month.split('-'))
            query = query.filter(
                date_in_month(TimeEntry.date, year, month_num)
            )
        except ValueError:
            raise HTTPException(status_code=400, detail="Ungültiges Monatsformat (YYYY-MM erwartet)")

    entries = query.order_by(
        TimeEntry.date.desc(), TimeEntry.start_time.desc()
    ).offset(skip).limit(limit).all()

    results = []
    for entry in entries:
        response = TimeEntryResponse.model_validate(entry)
        _enrich_response(response, entry, current_user, db)
        results.append(response)

    return results


@router.get("/{entry_id}", response_model=TimeEntryResponse)
def get_time_entry(
    entry_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get a specific time entry."""
    entry = db.query(TimeEntry).filter(
        TimeEntry.id == entry_id,
        TimeEntry.tenant_id == current_user.tenant_id,  # F-026
    ).first()

    if not entry:
        raise HTTPException(status_code=404, detail=ENTRY_NOT_FOUND)

    # Check permissions
    if entry.user_id != current_user.id and current_user.role != UserRole.ADMIN:
        # #120 (Review 2026-06-23): 404 statt 403 — ein fremder Same-Tenant-Eintrag
        # wird wie ein unbekannter behandelt (kein Existenz-Leak über Statuscode
        # oder Antworttext — ENTRY_NOT_FOUND, Review N3 2026-10-10).
        raise HTTPException(status_code=404, detail=ENTRY_NOT_FOUND)

    response = TimeEntryResponse.model_validate(entry)
    _enrich_response(response, entry, current_user, db)
    return response


@router.post("/", response_model=TimeEntryResponse, status_code=status.HTTP_201_CREATED)
def create_time_entry(
    entry_data: TimeEntryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new time entry."""
    # P5 (Spec 2.10): Ankersperre als ERSTE Datenbankaktion — vor Puffer,
    # Snapshot und clamp. Sonst kappt eine Neuanlage während einer laufenden
    # Arbeitszeit-Änderung noch gegen den alten Snapshot und entgeht deren
    # Neuberechnung.
    lock_user_row(db, current_user.tenant_id, current_user.id)

    # Edit protection: employees can only create entries for today
    if current_user.role != UserRole.ADMIN and entry_data.date != _today_local():
        raise HTTPException(
            status_code=403,
            detail="Einträge für vergangene Tage können nur per Änderungsantrag erstellt werden"
        )

    # Check first/last work day
    _assert_within_employment_window(current_user, entry_data.date)

    exempt = current_user.exempt_from_arbzg

    # #201: clamp start/end to [soll − grace, soll + grace] BEFORE all §4/§3
    # checks so that compliance is assessed on the credited (angerechnete) time,
    # not on the raw input. raw_* store the original stamp when clamping occurs.
    from app.services import work_window_service
    _grace = work_window_service.get_grace_minutes(db, current_user.tenant_id)
    # Spec 8.2: Lückensegmente für §4 aus DEMSELBEN Kappungslauf (Ultrareview 1.20).
    _r, _segs = work_window_service.clamp_with_segments(
        db, current_user, entry_data.date, entry_data.start_time, entry_data.end_time, _grace,
        credit_override=False,
    )
    eff_start, eff_end, raw_start, raw_end = _r.eff_start, _r.eff_end, _r.raw_start, _r.raw_end

    # Duplikatsprüfung NACH dem Kappen (Release-Review 1.16.0). Gespeichert wird
    # `eff_start`, geprüft wurde vorher die ROHE `entry_data.start_time` — zwei
    # verschiedene Rohzeiten innerhalb des Puffers werden aber auf dieselbe
    # Startzeit gekappt. Die Sonde lief dann ins Leere und erst der UNIQUE-Index
    # `uq_tenant_user_date_start` schlug zu: HTTP 500 statt des gemeinten 409.
    # `admin_time_entries` prüft bereits gegen die gekappte Zeit.
    existing = db.query(TimeEntry).filter(
        TimeEntry.user_id == current_user.id,
        TimeEntry.tenant_id == current_user.tenant_id,  # F-026
        TimeEntry.date == entry_data.date,
        TimeEntry.start_time == eff_start,
    ).first()

    if existing:
        # B-L4: duplicate entry is a conflict, not a bad request — align with
        # the 409 used by the CR-approval and absence duplicate paths.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Es existiert bereits ein Eintrag mit dieser Startzeit an diesem Datum"
        )

    # #540 (A1-09): kein Ende in der Zukunft (heute), keine Pause über die
    # ganze Spanne — beides erfundene Zeit im §16-Beleg. Vor §3/§4 und vor dem
    # Antrag (202), wie die Duplikatprüfung.
    _now = _now_local()
    _plaus = (
        entry_guard_service.future_end_error(entry_data.date, entry_data.end_time, today=_now.date(), now=_now)
        or entry_guard_service.break_span_error(entry_data.start_time, entry_data.end_time, entry_data.break_minutes)
    )
    if _plaus:
        raise HTTPException(status_code=400, detail=_plaus)
    # #538 (A1-02): keine Überschneidung mit einem Eintrag desselben Tages
    # (Anwesenheit laut Stempel; die Eingabe ist der Rohstempel).
    entry_guard_service.assert_no_overlap(
        db, tenant_id=current_user.tenant_id, user_id=current_user.id, day=entry_data.date,
        candidate=entry_guard_service.interval(
            entry_data.start_time, entry_data.end_time, on=entry_data.date,
            today=_now.date(), now=_now.time()),
        today=_now.date(), now=_now.time(),
    )

    # §3 ArbZG: mehr als 10 h nur mit Begründung (422 ohne) — skipped for exempt
    # users. VOR dem §4-Zweig: eine Pausenausnahme hebt die 10-h-Prüfung nie auf.
    max_hours = None if exempt else enforce_max_hours(
        db, current_user, entry_data.date, eff_start, eff_end,
        break_minutes=entry_data.break_minutes, uncredited_minutes=_r.uncredited_minutes,
        reason=entry_data.max_hours_exception_reason,
    )
    daily_hours = max_hours.hours if max_hours else 0.0
    # Mitarbeitende beantragen einen solchen Tag, die Verwaltung speichert direkt.
    max_hours_request = bool(
        max_hours and max_hours.required and current_user.role != UserRole.ADMIN
    )

    # #144 §4 ArbZG: a documented exception when the mandatory break was not
    # possible. Only for non-exempt users (exempt skip §4 entirely, #141).
    waiver_reason = (entry_data.break_waiver_reason or "").strip()
    break_waiver_active = False  # set True once a valid waiver overrides §4
    break_error = None

    # Break validation (ArbZG §4) – skipped for exempt users
    if not exempt:
        break_error = validate_daily_break(
            db=db,
            user=current_user,
            entry_date=entry_data.date,
            start_time=eff_start,
            end_time=eff_end,
            break_minutes=entry_data.break_minutes,
            uncredited_segments=_segs,
            tenant_id=current_user.tenant_id,
        )
        if break_error:
            # No (permitted) documented exception → the §4 block stands.
            # #499: the tenant may switch the exception off altogether — then
            # even a supplied reason is rejected (and no approval CR is filed).
            rejection = break_waiver_rejection(
                db, current_user.tenant_id, break_error, waiver_reason,
            )
            if rejection:
                raise HTTPException(status_code=400, detail=rejection)

            # Valid waiver → persist it with the entry and surface the §4
            # deviation as a warning — unless the entry becomes a request (below).
            break_waiver_active = True

    # Genehmigungspflicht (§4-Ausnahme je nach Einstellung der Praxis, mehr als 10 h
    # bei Mitarbeitenden immer): do NOT write the entry — file a ChangeRequest
    # (request_type=CREATE) that materialises the entry on approval.
    # §16/#201: store the employee's RAW (un-clamped) times in the CR.
    # The clamp is applied once, at approval (admin_change_requests), which
    # derives entry.raw_start/raw_end from these raw values. Storing the
    # already-clamped time here would make the approval-time clamp a no-op
    # (raw_* = None) and permanently lose the original stamp (§16 ArbZG).
    if max_hours_request or (
        break_waiver_active and _break_exception_requires_approval(db, current_user.tenant_id)
    ):
        entry_guard_service.assert_no_open_request(
            db, tenant_id=current_user.tenant_id, user_id=current_user.id,
            day=entry_data.date, start=entry_data.start_time,
        )
        cr = ChangeRequest(
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            request_type=ChangeRequestType.CREATE,
            entry_kind="time_entry",
            status=ChangeRequestStatus.PENDING,
            proposed_date=entry_data.date,
            proposed_start_time=entry_data.start_time,
            proposed_end_time=entry_data.end_time,
            proposed_break_minutes=entry_data.break_minutes,
            proposed_note=entry_data.note,
            reason=waiver_reason if break_waiver_active else max_hours.reason,
            break_waiver_reason=waiver_reason if break_waiver_active else None,
            # Release-Review 1.19.3 (F3): §10-Grund mitnehmen (#485).
            proposed_sunday_exception_reason=entry_data.sunday_exception_reason,
            proposed_max_hours_exception_reason=max_hours.reason if max_hours else None,
        )
        db.add(cr)
        db.commit()
        db.refresh(cr)
        return _pending_approval_response(
            cr, change=False, break_error=break_error,
            max_hours=max_hours.hours if max_hours_request else None,
        )

    # Collect warnings (also skipped for exempt users)
    warnings: list[str] = []
    # #462: Kappung melden (manuelles Anlegen durch die MA selbst).
    _clamp_warn = work_window_service.clamp_warning(
        db, current_user, entry_data.date, _r, for_employee=current_user.role != UserRole.ADMIN,
    )
    if _clamp_warn:
        warnings.append(_clamp_warn)
    if break_waiver_active:
        # Re-run validation to surface the concrete §4 detail in the warning.
        waiver_detail = validate_daily_break(
            db=db,
            user=current_user,
            entry_date=entry_data.date,
            start_time=eff_start,
            end_time=eff_end,
            break_minutes=entry_data.break_minutes,
            uncredited_segments=_segs,
            tenant_id=current_user.tenant_id,
        )
        warnings.append(f"BREAK_WAIVER: {waiver_detail}")
    if not exempt:
        if daily_hours > MAX_DAILY_HOURS_HARD:
            warnings.append(max_hours_warning(daily_hours))
        elif daily_hours > MAX_DAILY_HOURS_WARN:
            warnings.append("DAILY_HOURS_WARNING")
        weekly_hours = _calculate_weekly_net_hours(
            db=db,
            user_id=current_user.id,
            entry_date=entry_data.date,
            start_time=eff_start,
            end_time=eff_end,
            break_minutes=entry_data.break_minutes,
            uncredited_minutes=_r.uncredited_minutes,
            tenant_id=current_user.tenant_id,
        )
        if weekly_hours > MAX_WEEKLY_HOURS_WARN:
            warnings.append("WEEKLY_HOURS_WARNING")
        weekday = entry_data.date.weekday()
        is_sunday = weekday == 6
        holiday = is_holiday(db, entry_data.date, tenant_id=current_user.tenant_id)
        if is_sunday:
            warnings.append("SUNDAY_WORK")
        if holiday:
            warnings.append("HOLIDAY_WORK")
        if (
            current_user.is_night_worker
            and is_night_work(eff_start, eff_end)
            and daily_hours > MAX_NIGHT_WORKER_DAILY_WARN
        ):
            warnings.append(
                f"§6 ArbZG: Nachtarbeitnehmer – Tageslimit 8h überschritten ({format_hours_hm(daily_hours)} h). "
                "Verlängerung auf 10h nur mit 1-Monats-Ausgleich zulässig."
            )

    # Create entry with clamped times; raw_* capture the original input when clamped.
    entry = TimeEntry(
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
        date=entry_data.date,
        start_time=eff_start,
        end_time=eff_end,
        raw_start_time=raw_start,
        raw_end_time=raw_end,
        # Spec 7.1 Nr. 3 (E11): Lückenminuten immer serverseitig aus clamp().
        uncredited_minutes=_r.uncredited_minutes,
        # Spec E79/E80: Neuanlage merkt sich den aktuellen Puffer.
        clamp_grace_minutes=_r.grace_minutes,
        break_minutes=entry_data.break_minutes,
        note=entry_data.note,
        sunday_exception_reason=entry_data.sunday_exception_reason,
        break_waiver_reason=waiver_reason if break_waiver_active else None,
        max_hours_exception_reason=max_hours.reason if max_hours else None,
    )

    db.add(entry)
    db.flush()

    # §16 ArbZG: jede Neuanlage hinterlässt eine Protokollzeile — wie
    # ``admin_create_time_entry`` (Gesamtreview 1.20, Fund 3; bis dahin nur bei
    # einer §4-Ausnahme, und Admins legen über die Zeiterfassung Einträge für
    # jeden Tag an). #144: Quelle ``break_waiver`` bei einer dokumentierten
    # §4-Ausnahme (< 40 Zeichen), ``max_hours_exception`` bei mehr als 10 h, sonst ``manual``.
    audit_entry_with_exceptions(
        db, entry, current_user.id, action="create", break_waiver=break_waiver_active,
        max_hours=bool(max_hours and max_hours.documented),
    )
    # R1-B2-E2: Misch-Tag — die Gutschrift einer Abwesenheit am Tag neu klemmen.
    mixed_day_service.reclamp_days(db, current_user, [entry.date], changed_by=current_user.id,
                                   source="manual")

    db.commit()
    db.refresh(entry)

    # R1-D-01: §5-Ruhezeit (weich, beide Richtungen) wie beim Einstempeln.
    warnings.extend(rest_time_service.rest_time_warnings(
        db, current_user, entry, exclude_entry_id=entry.id,
    ))

    # Spec 8.3/8.4 (P14, P22): §4 „bestanden" = keine Ausnahme nötig (400 und
    # der 202-Antrag sind oben schon zurückgekehrt).
    warnings.extend(presence_service.presence_warnings(
        db, current_user, entry.date,
        break_check_passed=not break_waiver_active, entry=entry,
    ))

    # #377 § 2 Abs. 2 MiLoG: manuell buchende Minijobber erreichen clock_out nie —
    # daher auch hier die weiche 50-%-Warnung (month-to-date inkl. dieses Eintrags).
    # Teil A (Task 11): Gate aus dem Monatsvertrag des Eintrags-Monats.
    if _milog_account_in_month(db, current_user, entry.date):
        _m = milog_service.milog_50_check(
            db, current_user, entry.date.year, entry.date.month, up_to_date=entry.date)
        if _m:
            warnings.append(milog_service.milog_50_warning_text(_m))
        # #377 Baustein 2b: weiche Plausibilitäts-Warnung für Fix-Modus-MA.
        _mx = milog_service.monthly_exceeded_check(
            db, current_user, entry.date.year, entry.date.month, up_to_date=entry.date)
        if _mx:
            warnings.append(milog_service.monthly_exceeded_warning_text(_mx))

    response = TimeEntryResponse.model_validate(entry)
    # R2-F-04: Tag in einem abgeschlossenen Jahr → Übertrag veraltet (nur melden).
    _closed_warn = mixed_day_service.closed_year_warning(db, current_user.tenant_id, [entry.date])
    if _closed_warn:
        warnings.append(_closed_warn)
    _enrich_response(response, entry, current_user, db, warnings=warnings)
    return response


@router.put("/{entry_id}", response_model=TimeEntryResponse)
def update_time_entry(
    entry_id: str,
    entry_data: TimeEntryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Update a time entry."""
    # P5: Ankersperre auf den EIGENTÜMER vor jeder Zeilensperre. Der Eigentümer
    # eines Eintrags ist unveränderlich — ein ungesperrter Lesezugriff genügt.
    _owner_id = db.query(TimeEntry.user_id).filter(
        TimeEntry.id == entry_id,
        TimeEntry.tenant_id == current_user.tenant_id,  # F-026
    ).scalar()
    # Härtung (Nachzug PR1/P5, 2026-10-10): ein fremder Eintrag bricht für
    # Mitarbeitende SOFORT ab — vor Anker- und Zeilensperre. Sonst sperrte ein
    # PUT auf die ID eines Kollegen dessen Benutzerzeile (und blockierte dessen
    # Schreibpfade), und die Wartezeit verriete als Timing-Orakel, dass die ID
    # existiert — #120 verbirgt das nur in Statuscode und Antworttext
    # (ENTRY_NOT_FOUND, derselbe Text wie für eine unbekannte ID). Die Prüfung
    # nach dem gesperrten Laden unten bleibt als Rückversicherung stehen.
    # Eine UNBEKANNTE ID bricht an derselben Stelle ab (Review N3, Nachzug
    # 2026-10-10): sonst lud sie danach noch einmal mit FOR UPDATE und kostete
    # einen Datenbankzugriff mehr als eine fremde — das Orakel nur umgedreht.
    if _owner_id is None or (_owner_id != current_user.id
                             and current_user.role != UserRole.ADMIN):
        raise HTTPException(status_code=404, detail=ENTRY_NOT_FOUND)
    lock_user_row(db, current_user.tenant_id, _owner_id)
    entry = db.query(TimeEntry).filter(
        TimeEntry.id == entry_id,
        TimeEntry.tenant_id == current_user.tenant_id,  # F-026
    ).with_for_update().first()

    # Rückversicherung: zwischen Eigentümer-Lesen und Sperre gelöscht.
    if not entry:
        raise HTTPException(status_code=404, detail=ENTRY_NOT_FOUND)

    # Check permissions
    if entry.user_id != current_user.id and current_user.role != UserRole.ADMIN:
        # #120 (Review 2026-06-23): 404 statt 403 — ein fremder Same-Tenant-Eintrag
        # wird wie ein unbekannter behandelt (kein Existenz-Leak über Statuscode
        # oder Antworttext — ENTRY_NOT_FOUND, Review N3 2026-10-10).
        raise HTTPException(status_code=404, detail=ENTRY_NOT_FOUND)

    # #502 / Ultrareview 1.20 (Fund 2): kein Datumswechsel in die Zukunft (422,
    # wie zuvor das Schema) — das unverändert mitgeschickte Datum bleibt erlaubt.
    assert_date_change_not_future(entry_data, entry.date)

    # Edit protection: employees can only edit today's entries
    if current_user.role != UserRole.ADMIN and entry.date != _today_local():
        raise HTTPException(
            status_code=403,
            detail="Einträge vergangener Tage können nur per Änderungsantrag geändert werden"
        )
    # #502: die Sperre oben prüft nur das GESPEICHERTE Datum. Ohne diese zweite
    # Hälfte verschob ein ``{"date": "<vergangener Sonntag>"}`` den heutigen,
    # noch offenen Eintrag in die Vergangenheit — ohne Ende liefen §3/§4 nicht,
    # und der Auto-Close schloss ihn danach um 23:59 (bis rund 16 h an einem
    # vergangenen Tag, ohne Antrag). Für Mitarbeitende bleibt nur heute → heute
    # (das Formular schickt das Datum immer mit). Vor dem Übernehmen der Felder.
    if (current_user.role != UserRole.ADMIN
            and "date" in entry_data.model_fields_set
            and entry_data.date != _today_local()):
        raise HTTPException(
            status_code=403,
            detail="Einträge vergangener Tage können nur per Änderungsantrag geändert werden"
        )

    # P3: ein anerkannter Eintrag wird nicht still per MA-PUT neu gekappt —
    # die Änderung läuft über einen Antrag (die Verwaltung bestätigt dort).
    # Admins auf dieser Route SIND die Verwaltung: Flag bleibt, keine Kappung.
    if entry.credit_override and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=409, detail=CREDIT_OVERRIDE_EMPLOYEE_DETAIL)

    # #144: snapshot the persisted values BEFORE mutating in-memory, so an
    # approval-required waiver can file an UPDATE ChangeRequest against the
    # unchanged entry without first committing the edit.
    # R1-D-01: Anwesenheit vor der Änderung — §5 meldet nur, wenn sie sich ändert.
    _orig_presence = rest_time_service.presence_key(entry)
    orig_snapshot = {
        "id": entry.id,
        "date": entry.date,
        "start_time": entry.start_time,
        "end_time": entry.end_time,
        "break_minutes": entry.break_minutes,
        "note": entry.note,
        # §16: keep the persisted raw stamp so an approval-required waiver CR
        # can preserve it when start/end are not part of this partial update.
        "raw_start_time": entry.raw_start_time,
        "raw_end_time": entry.raw_end_time,
        # P18: ob 23:59 im Rohende ein synthetischer Wert des Auto-Close ist.
        "auto_closed": entry.auto_closed,
        # P28: Vorher-Stand der nicht angerechneten Lückenminuten für den
        # Snapshot eines Waiver-Antrags.
        "uncredited_minutes": entry.uncredited_minutes,
        # Gesamtreview 1.20 (B1): schon dokumentierte §4-Ausnahme — die
        # setattr-Schleife unten überschreibt das Feld mit dem Payload.
        "break_waiver_reason": entry.break_waiver_reason,
        "max_hours_exception_reason": entry.max_hours_exception_reason,
    }
    # #538 (A1-02): Anwesenheit VOR der Bearbeitung — unverändert bleibt eine
    # (Bestands-)Überschneidung bearbeitbar (Notiz, Pause).
    _now = _now_local()
    _before_presence = entry_guard_service.snapshot(entry, today=_now.date(), now=_now.time())

    # Release-Review 1.16.0: gegen den EIGENTÜMER des Eintrags kappen und prüfen,
    # nicht gegen den Aufrufer. Diese Route lässt Admins fremde Einträge bearbeiten
    # (Ownership-Check weiter oben) — mit `current_user` las der Code dann das
    # Arbeitszeitfenster, `exempt_from_arbzg` und `is_night_worker` des ADMINS.
    # Ein §18-befreiter Praxisinhaber konnte so für eine nicht befreite MFA einen
    # 12-Stunden-Tag ohne Pause speichern, weil die §3-Hartgrenze übersprungen
    # wurde. `admin_time_entries.admin_update_time_entry` macht es bereits richtig.
    _entry_owner = (
        current_user if entry.user_id == current_user.id
        else db.query(User).filter(
            User.id == entry.user_id,
            User.tenant_id == current_user.tenant_id,  # F-026
        ).first()
    )
    # Spec 8.2: §4 rechnet mit den Einträgen der Person des Eintrags, §3 mit
    # ``entry.user_id`` — beides muss dieselbe Person sein. Kein Rückfall auf den
    # Aufrufer (falsch zugeordnete Zeile, F-026): dann prüfte §4 die Einträge der
    # bearbeitenden Admin. 404 wie in ``admin_update_time_entry``.
    if _entry_owner is None:
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")

    # #502: ein Datumswechsel landet nur im Beschäftigungsfenster der Person des
    # Eintrags — wie beim Anlegen (``create_time_entry``), auch für Admins. Nur
    # ein tatsächlicher WECHSEL: das Formular schickt das gespeicherte Datum
    # immer mit, und ein Alteintrag außerhalb eines später gesetzten Fensters
    # muss per Zeit-/Notizkorrektur reparierbar bleiben.
    if (entry_data.date is not None
            and "date" in entry_data.model_fields_set
            and entry_data.date != entry.date):
        _assert_within_employment_window(_entry_owner, entry_data.date)

    # Update fields
    update_data = entry_data.model_dump(exclude_unset=True)
    # Über die Begründung für mehr als 10 h entscheidet ``enforce_max_hours`` unten.
    update_data.pop("max_hours_exception_reason", None)
    for field, value in update_data.items():
        setattr(entry, field, value)

    # Validate end_time > start_time — nur wenn ein Ende mitkam, wie im Admin-Pfad.
    # Release-Review 1.21 (Fund 2): das gespeicherte wirksame Paar eines auf 0 h
    # zusammengezogenen Eintrags (Beginn = Ende, Werktag ohne Blöcke) ist kein
    # Ende, an dem eine Notiz-Korrektur scheitern darf; die tatsächliche
    # Kappungseingabe prüft ``input_order_error`` unten.
    if ("end_time" in update_data and entry.end_time is not None
            and entry.end_time <= entry.start_time):
        raise HTTPException(status_code=400, detail="Endzeit muss nach Startzeit liegen")

    # Audit 2026-07-31 (U2): einen LAUFENDEN Eintrag (bisher ohne Ende) darf
    # dieser Pfad nicht mit einer noch nicht erreichten Uhrzeit schliessen. Das
    # Bearbeiten-Formular belegte „Bis" mit dem festen Wert 17:00 vor und schickte
    # es immer mit — wer mittags eine Notiz nachtrug, schloss damit unbemerkt
    # seinen laufenden Eintrag auf 17:00. Beim naechsten Einstempeln entstand eine
    # zweite, ueberlappende Zeile (eine Ueberschneidungspruefung gibt es nicht),
    # und §4 meldete eine verwirrende Pausenverletzung fuer nie gearbeitete Zeit.
    # Fuer §16 ist eine Endzeit in der Zukunft eine erfundene Zeit.
    #
    # Bewusst eng: der Anlege-Pfad laesst fuer HEUTE weiterhin eine spaetere
    # Uhrzeit zu (nur das Datum ist auf „nicht in der Zukunft" begrenzt, siehe
    # TimeEntryBase.validate_not_future). Eine Sperre auch fuer bereits
    # geschlossene Eintraege waere dazu asymmetrisch (loeschen + neu anlegen
    # umginge sie) und gehoert an beide Pfade gemeinsam — siehe Bericht.
    if (orig_snapshot["end_time"] is None
            and update_data.get("end_time") is not None
            and entry.date == _today_local()
            and update_data["end_time"] > _now_local().time()):
        raise HTTPException(
            status_code=400,
            detail=(
                "Das Ende darf nicht in der Zukunft liegen — der Eintrag läuft "
                "noch. Bitte die tatsächliche Endzeit eintragen oder ausstempeln."
            ),
        )

    # #540 (A1-09): dieselbe Grenze auch für einen geschlossenen Eintrag von
    # heute — nur bei einem NEUEN Ende (das unverändert mitgeschickte gespeicherte
    # Ende eines Alteintrags bleibt bearbeitbar).
    if ("end_time" in update_data and orig_snapshot["end_time"] is not None
            and update_data["end_time"] not in (orig_snapshot["end_time"], orig_snapshot["raw_end_time"])):
        _fe = entry_guard_service.future_end_error(
            entry.date, update_data["end_time"], today=_now.date(), now=_now,
        )
        if _fe:
            raise HTTPException(status_code=400, detail=_fe)

    # §16/#201: snapshot the employee's intended RAW times BEFORE the clamp below
    # overwrites entry.start/end with credited time. An approval-required waiver
    # CR (further down) must carry these raw values so the clamp at approval can
    # reconstruct raw_start/raw_end. If start/end were not part of this partial
    # update, fall back to the entry's existing raw stamp (or its start/end).
    _intended_start = (
        entry.start_time if "start_time" in update_data
        else (orig_snapshot["raw_start_time"] or orig_snapshot["start_time"])
    )
    # P18 (Review Task 8): beim automatisch geschlossenen Eintrag ist das
    # Rohende 23:59 kein Stempel — der Antrag trägt dann das wirksame Ende und
    # behauptet kein Ende, das niemand eingetragen hat. Die Genehmigung stellt
    # am selben Tag über ``end_input_for`` das Rohende 23:59 trotzdem wieder her
    # (bei einem Datumswechsel bleibt es beim wirksamen Ende, PR1-Review F1).
    # Entschieden 2026-10-11: Voraussetzung dafür, dass ein beantragtes 23:59
    # als echtes Ende gilt (``end_is_correction``) — nie das Rohende auffüllen.
    _intended_end = (
        entry.end_time if "end_time" in update_data
        else orig_snapshot["end_time"] if orig_snapshot["auto_closed"]
        else (orig_snapshot["raw_end_time"] or orig_snapshot["end_time"])
    )

    # #201: clamp start/end to [soll − grace, soll + grace] BEFORE all §4/§3
    # checks so compliance is assessed on credited time.
    from app.services import work_window_service
    # E80: Einzel-Neukappung eines gespeicherten Eintrags mit SEINEM Puffer
    # (NULL → aktueller Mandanten-Puffer); eine spätere Puffer-Senkung kürzt
    # die angerechnete Zeit damit nicht nebenbei.
    _grace = work_window_service.grace_for_entry(db, entry)
    # Release-Review 1.19.1: wie im Admin-Pfad — kommt die bereits gekappte Zeit
    # unveraendert zurueck, mit dem Rohwert weiterrechnen, statt raw_* zu loeschen.
    # ``entry.start_time`` traegt hier bereits den Wert aus ``update_data``; der
    # zuvor gespeicherte Stand steckt in ``orig_snapshot``. Fuer ein Feld, das gar
    # nicht Teil des Updates war, liefert die Ruecksetzung den Rohwert und die
    # Kappung daraus wieder exakt dieselbe angerechnete Zeit — §3/§4 pruefen also
    # unveraendert gegen die angerechnete Zeit.
    _clamp_start = work_window_service.unclamp_input(
        entry.start_time, orig_snapshot["start_time"], orig_snapshot["raw_start_time"],
    )
    # PR1-Review F1 (P18): wird ein automatisch geschlossener Eintrag (nur Admins, MA
    # verschieben nicht, #502) auf einen anderen Tag gelegt, gilt das wirksame
    # Ende statt des Rohendes 23:59.
    _clamp_end = work_window_service.end_input_for(
        entry.end_time, orig_snapshot["end_time"], orig_snapshot["raw_end_time"],
        auto_closed=orig_snapshot["auto_closed"], prev_date=orig_snapshot["date"],
        target_date=entry.date,
    )
    # Die Prüfung oben sah die rohe Eingabe; ``end_input_for`` kann das Ende davor
    # legen (verschobener Auto-Close-Eintrag, späterer Beginn) — gespeichert würde
    # end < start mit net 0, ohne Warnung.
    _order_error = work_window_service.input_order_error(
        _clamp_start, _clamp_end, auto_closed=orig_snapshot["auto_closed"],
    )
    if _order_error:
        raise HTTPException(status_code=400, detail=_order_error)
    # #540 (A1-09): Pause höchstens kürzer als die Spanne der Eingabe.
    if entry.end_time is not None and any(
            k in update_data for k in ("break_minutes", "start_time", "end_time")):
        _se = entry_guard_service.break_span_error(_clamp_start, _clamp_end, entry.break_minutes)
        if _se:
            raise HTTPException(status_code=400, detail=_se)
    # Spec 8.2: Lückensegmente für §4 aus DEMSELBEN Kappungslauf (Ultrareview 1.20).
    _r, _segs = work_window_service.clamp_with_segments(
        db, _entry_owner, entry.date, _clamp_start, _clamp_end, _grace,
        credit_override=entry.credit_override,
    )
    _eff_start, _eff_end, _raw_start, _raw_end = _r.eff_start, _r.eff_end, _r.raw_start, _r.raw_end
    # UNIQUE (tenant, user, date, start_time): Duplikatprüfung auf dem Beginn,
    # der unten tatsächlich geschrieben wird — wie ``create_time_entry``
    # (Release-Review 1.16.0), ``admin_update_time_entry`` (#375-Review) und die
    # Antragsgenehmigung (Gesamtreview B2). Ein Beginn vor der Hülle (07:40 →
    # 07:45) oder ein Datumswechsel, der mit dem Rohstempel neu kappt (E39),
    # kann auf den Beginn eines anderen Eintrags des Tages fallen; ohne Sonde
    # scheiterte das erst am Index (IntegrityError → HTTP 500). Ohne Beginn oder
    # Datum im Update bleibt der gespeicherte Beginn stehen — dann keine
    # Kollision möglich. Vor §3/§4 und vor dem Antrag (202), wie beim Anlegen.
    # R2-B1-01: seit beide Seiten aus EINEM Kappungslauf geschrieben werden,
    # kann auch ein Teil-Update nur mit Ende den Beginn verschieben
    # (zusammengezogener Eintrag) — geprüft wird jeder geänderte Beginn.
    _times_in_update = any(k in update_data for k in ("start_time", "end_time", "date"))
    if ("start_time" in update_data or "date" in update_data
            or (_times_in_update and _eff_start != orig_snapshot["start_time"])):
        _dup = db.query(TimeEntry.id).filter(
            TimeEntry.user_id == entry.user_id,
            TimeEntry.tenant_id == current_user.tenant_id,  # F-026
            TimeEntry.date == entry.date,
            TimeEntry.start_time == _eff_start,
            TimeEntry.id != entry.id,
        ).first()
        if _dup is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Es existiert bereits ein Eintrag mit dieser Startzeit an diesem Datum",
            )
    # Fix #2: only overwrite start/end + raw_* when the respective time was
    # actually part of this partial update — mirrors the admin path
    # (admin_time_entries.py). A note-only edit must NOT re-clamp the stored
    # (already-credited) times and must NOT wipe raw_start/raw_end (§16 evidence;
    # §5 rest-time also reads the raw stamp). Without this gate a reine
    # Notiz-Änderung set raw_*=None and could lower Ist on a shifted soll window.
    # E39 (Spec 2026-10-08): ein reiner Datumswechsel auf einen anderen
    # Wochentag kappt neu — das gespeicherte Paar gehört zum alten Tag. Die
    # Rücksetzung oben liefert dafür den Rohstempel, die Kappung rechnet ihn
    # gegen die Blöcke des NEUEN Datums.
    #
    # R2-B1-01: kommt irgendein Zeit- oder Datumsfeld mit, werden BEIDE Seiten
    # aus diesem einen Kappungslauf geschrieben. Die fehlende Seite ist oben aus
    # den Rohstempeln rekonstruiert (``unclamp_input``/``end_input_for``) und
    # bleibt im Normalfall bitgleich; bei einem zusammengezogenen Eintrag
    # (Beginn = Ende = Rohbeginn) verschiebt die neue Kappung aber auch die
    # nicht geschickte Seite. Nur eine Seite zu übernehmen liess die andere
    # ungekappt stehen — die Kappung war per Teil-Update umgehbar.
    _times_written = _times_in_update
    if _times_written:
        entry.start_time = _eff_start
        entry.raw_start_time = _raw_start
        entry.end_time = _eff_end
        entry.raw_end_time = _raw_end
    if _times_written:
        # Spec E11/E79: Lückenminuten und angewandter Puffer folgen dem
        # geschriebenen Zeitpaar. Ohne Zeit- oder Datumsfeld im Update bleibt der
        # gespeicherte Wert stehen (passend zu den unverändert gespeicherten
        # Zeiten, Fix #2); ein None-Puffer (Tag ohne Blöcke) lässt den
        # gespeicherten Wert stehen.
        entry.uncredited_minutes = _r.uncredited_minutes
        if _r.grace_minutes is not None:
            entry.clamp_grace_minutes = _r.grace_minutes
    # P18: nur ein ANDERES Ende als das gespeicherte wirksame ist eine echte
    # Korrektur; das Formular schickt das wirksame Ende sonst unverändert mit
    # (``end_input_for`` rechnet am selben Tag dann mit dem synthetischen 23:59
    # weiter, das Kennzeichen bleibt). Entschieden 2026-10-11: auch ein
    # eingetragenes 23:59 ist eine Korrektur — echter Stempel, gekappt wie jedes
    # andere Ende. Nie über die generische ``setattr``-Schleife oben —
    # ``auto_closed`` ist kein Schemafeld (E11).
    _auto_close_corrected = (
        orig_snapshot["auto_closed"]
        and "end_time" in update_data
        and work_window_service.end_is_correction(
            update_data["end_time"], orig_snapshot["end_time"],
        )
    )
    if _auto_close_corrected:
        entry.auto_closed = False

    # #538 (A1-02): keine Überschneidung mit einem anderen Eintrag des Tages,
    # sobald sich die Anwesenheit (Datum, Rohstempel) ändert. Vor §3/§4 und vor
    # dem Antrag (202).
    entry_guard_service.assert_entry_no_overlap(
        db, entry, today=_now.date(), now=_now.time(), before=_before_presence,
    )

    exempt = _entry_owner.exempt_from_arbzg

    # Gesamtreview 1.20 (B1): wie ``admin_update_time_entry`` — ändert die
    # Bearbeitung nichts, was §3/§4 rechnen (Datum, angerechneter Beginn/Ende,
    # Pause, nicht angerechnete Minuten), bleiben die HARTEN Prüfungen aus (ihr
    # Ergebnis wäre das des gespeicherten Stands). Sonst ließ sich ein
    # anerkannter Eintrag über 10 h bzw. ohne §4-Pause (13.3, P4) nicht einmal
    # mit einer Notiz versehen. Weiche Warnungen bleiben.
    # Ultrareview 1.20 (Fund B): EINE Regel (``time_relevant_change``) für
    # beide Bearbeiten-Routen und den Änderungsantrag.
    _time_relevant_change = work_window_service.time_relevant_change(
        orig_snapshot,
        date=entry.date,
        start=entry.start_time,
        end=entry.end_time,
        break_minutes=entry.break_minutes,
        uncredited_minutes=entry.uncredited_minutes,
    )

    # §3 ArbZG: mehr als 10 h nur mit Begründung (422 ohne), Person des Eintrags.
    # VOR dem §4-Zweig: eine Pausenausnahme hebt die 10-h-Prüfung nie auf.
    max_hours = None
    if not exempt and entry.end_time is not None:
        max_hours = enforce_max_hours(
            db, _entry_owner, entry.date, entry.start_time, entry.end_time,
            break_minutes=entry.break_minutes, uncredited_minutes=entry.uncredited_minutes,
            reason=entry_data.max_hours_exception_reason,
            before=orig_snapshot, time_relevant=_time_relevant_change,
        )
        entry.max_hours_exception_reason = max_hours.reason
    # Mitarbeitende beantragen einen solchen Tag, die Verwaltung speichert direkt.
    # Auch einen anderen Text für eine gespeicherte (womöglich genehmigte) Begründung;
    # in ein leeres Feld tragen sie direkt nach.
    max_hours_request = bool(
        max_hours and (max_hours.required or max_hours.replaces) and current_user.role != UserRole.ADMIN
    )

    # #144 §4 ArbZG: documented break-exception (only non-exempt users).
    waiver_reason = (entry_data.break_waiver_reason or "").strip()
    # Gesamtreview 1.20 (B1): das Bearbeiten-Formular belegt Haken und
    # Begründung mit der gespeicherten Ausnahme vor und schickt sie unverändert
    # zurück. Das ist keine NEUE Ausnahme — sonst wurde eine reine Notiz an
    # einem mit Begründung ausgestempelten Eintrag (wirkt sofort, Entscheidung
    # 2026-10-12) bei Genehmigungspflicht zum Antrag (202) bzw. bei
    # abgeschalteter Ausnahme (#499) zum 400.
    _new_waiver = bool(waiver_reason) and waiver_reason != (
        orig_snapshot["break_waiver_reason"] or ""
    ).strip()
    break_waiver_active = False
    break_error = None

    # Break validation (ArbZG §4) – skipped for exempt users
    if not exempt and entry.end_time is not None:
        break_error = validate_daily_break(
            db=db,
            user=_entry_owner,
            entry_date=entry.date,
            start_time=entry.start_time,
            end_time=entry.end_time,
            break_minutes=entry.break_minutes,
            uncredited_segments=_segs,
            exclude_entry_id=entry.id,
            tenant_id=entry.tenant_id,
        )
        # Unverändert bestehender §4-Befund (B1, siehe oben): keine Sperre — außer
        # es kommt eine NEUE Begründung mit; die Ausnahme zu dokumentieren (samt
        # Genehmigungspflicht #144 und Schalter #499) bleibt eine §4-Änderung.
        # Sonst hält ``break_error`` nur ``PRESENCE_BREAK`` zurück (P14), und die
        # schon dokumentierte Ausnahme bleibt stehen — auch wenn die Begründung
        # leer oder ``null`` mitkommt (die setattr-Schleife hätte sie gelöscht,
        # der Befund besteht aber unverändert).
        if break_error and not (_time_relevant_change or _new_waiver):
            entry.break_waiver_reason = orig_snapshot["break_waiver_reason"]
        if break_error and (_time_relevant_change or _new_waiver):
            # #499: einheitliche Entscheidung (Begründung fehlt / Ausnahme
            # im Mandanten abgeschaltet → 400).
            rejection = break_waiver_rejection(
                db, current_user.tenant_id, break_error, waiver_reason,
            )
            if rejection:
                raise HTTPException(status_code=400, detail=rejection)

            break_waiver_active = True
            entry.break_waiver_reason = waiver_reason

    if max_hours_request or (
        break_waiver_active and _break_exception_requires_approval(db, current_user.tenant_id)
    ):
        entry_guard_service.assert_no_open_request(
            db, tenant_id=current_user.tenant_id, user_id=entry.user_id, entry_id=entry.id,
        )
        # Do not persist the edit — file an UPDATE ChangeRequest with the
        # employee's RAW (un-clamped) proposed times (§16, see snapshot
        # above) and revert the in-memory mutation. Clamping is applied
        # once, at approval, so raw_start/raw_end are preserved.
        cr = ChangeRequest(
            user_id=entry.user_id,
            tenant_id=current_user.tenant_id,
            request_type=ChangeRequestType.UPDATE,
            entry_kind="time_entry",
            status=ChangeRequestStatus.PENDING,
            time_entry_id=entry.id,
            proposed_date=entry.date,
            proposed_start_time=_intended_start,
            proposed_end_time=_intended_end,
            proposed_break_minutes=entry.break_minutes,
            proposed_note=entry.note,
            original_date=orig_snapshot["date"],
            original_start_time=orig_snapshot["start_time"],
            original_end_time=orig_snapshot["end_time"],
            original_break_minutes=orig_snapshot["break_minutes"],
            original_note=orig_snapshot["note"],
            original_uncredited_minutes=orig_snapshot["uncredited_minutes"],  # P28
            reason=waiver_reason if break_waiver_active else max_hours.reason,
            break_waiver_reason=waiver_reason if break_waiver_active else None,
            # Release-Review 1.19.3 (F3): §10-Grund vor dem Rollback sichern
            # (neuer Wert, falls mitgeschickt, sonst der bestehende — die
            # Genehmigung schreibt beides korrekt zurueck).
            proposed_sunday_exception_reason=entry.sunday_exception_reason,
            proposed_max_hours_exception_reason=max_hours.reason if max_hours else None,
        )
        db.rollback()  # discard the in-memory edit on `entry`
        db.add(cr)
        db.commit()
        db.refresh(cr)
        return _pending_approval_response(
            cr, change=True, break_error=break_error if break_waiver_active else None,
            max_hours=max_hours.hours if max_hours_request else None,
        )

    # §16 ArbZG: jede gespeicherte Bearbeitung hinterlässt eine Protokollzeile —
    # wie ``admin_update_time_entry`` und wie Löschen/Ausstempeln auf dieser
    # Route (Gesamtreview 1.20, Fund 3). Bis dahin nur bei einer §4-Ausnahme:
    # Admins bearbeiten über die Zeiterfassung ihre eigenen Einträge an jedem
    # Tag (und fremde), und eine nachträgliche Änderung eines vergangenen Tages
    # — auch die Korrektur des Auto-Close-Endes (P18) oder ein Datumswechsel mit
    # Neukappung (E39) — blieb ohne Spur. Quelle ``break_waiver`` bei einer
    # dokumentierten §4-Ausnahme (#144), sonst ``manual``. Der 202-Antrag oben
    # ist schon zurückgekehrt (nichts gespeichert, die Genehmigung protokolliert).
    audit_entry_with_exceptions(
        db, entry, current_user.id, action="update", old_entry=orig_snapshot,
        break_waiver=break_waiver_active, max_hours=bool(max_hours and max_hours.documented),
    )
    # R1-B2-E2: Misch-Tag — alter und neuer Tag (Datumswechsel) neu klemmen.
    mixed_day_service.reclamp_days(db, _entry_owner, [orig_snapshot["date"], entry.date],
                                   changed_by=current_user.id, source="manual")
    drop_obsolete_max_hours_reasons(
        db, entry.user_id, entry.tenant_id, [orig_snapshot["date"], entry.date],
        changed_by=current_user.id, source="manual",
    )

    db.commit()
    db.refresh(entry)

    update_warnings: list[str] = []
    # #462: nur wenn die gekappte Zeit auch geschrieben wird — eine reine
    # Notiz-Aenderung fasst start/end nicht an (Fix #2) und darf nichts melden.
    # Release-Review 1.19.1: zusaetzlich muss sich die eingereichte Zeit von der
    # gespeicherten unterscheiden — das Formular schickt die angerechnete Zeit
    # immer mit, und eine erneute Meldung derselben alten Kappung ist Laerm.
    # E39: ein Datumswechsel ist nie „unveraendert" — dieselbe Rohzeit an einem
    # anderen Wochentag kappt anders und muss gemeldet werden (#462-Klasse).
    # Entschieden 2026-10-11 (P18): ein eingetragenes 23:59 trifft beim
    # automatisch geschlossenen Eintrag dasselbe Rohende wie vorher — es ist aber
    # jetzt ein Stempel statt einer Protokollzeile, die Kappung bis 18:15 neu.
    _resubmitted_unchanged = (
        entry.date == orig_snapshot["date"]
        and _clamp_start == (orig_snapshot["raw_start_time"] or orig_snapshot["start_time"])
        and _clamp_end == (orig_snapshot["raw_end_time"] or orig_snapshot["end_time"])
        and not _auto_close_corrected
    )
    # Release-Review 1.21 (Fund 3): ändert die Neukappung die gespeicherte
    # Anrechnung trotz unveränderter Zeiten (Eintrag von vor einer
    # Regeländerung, z. B. Werktag ohne Blöcke seit 1.21), wird es gemeldet.
    _credit_changed = (
        entry.start_time, entry.end_time, int(entry.uncredited_minutes or 0),
    ) != (
        orig_snapshot["start_time"], orig_snapshot["end_time"], int(orig_snapshot["uncredited_minutes"] or 0),
    )
    if _times_written and (not _resubmitted_unchanged or _credit_changed):
        # Spec 6.2: der Hinweis „Anrechnung beantragen" gilt der Person des
        # Eintrags. Die Verwaltung (P3, siehe oben) erkennt selbst an, seit
        # 1.30.2 auch am eigenen Eintrag (Zeiterfassung und eigenes Journal).
        _clamp_warn = work_window_service.clamp_warning(
            db, _entry_owner, entry.date, _r,
            for_employee=current_user.role != UserRole.ADMIN,
        )
        if _clamp_warn:
            update_warnings.append(_clamp_warn)
    if break_waiver_active:
        waiver_detail = validate_daily_break(
            db=db,
            user=_entry_owner,
            entry_date=entry.date,
            start_time=entry.start_time,
            end_time=entry.end_time,
            break_minutes=entry.break_minutes,
            uncredited_segments=_segs,
            exclude_entry_id=entry.id,
            tenant_id=entry.tenant_id,
        )
        update_warnings.append(f"BREAK_WAIVER: {waiver_detail}")
    saved_hours = 0.0  # defined here so the night-worker check below can always reference it
    if not exempt and entry.end_time is not None:
        # #252: Diese Warn-Berechnung läuft NACH db.commit() — der bearbeitete
        # Eintrag steckt also schon (mit dem NEUEN Wert) in der DB. _calculate_*_
        # net_hours addiert die übergebenen Zeiten ZUSÄTZLICH zur Tabellen-Summe,
        # daher MUSS der Eintrag per exclude_entry_id ausgeschlossen werden, sonst
        # wird er doppelt gezählt (6h-Eintrag -> 12h -> fälschliche >8h-Warnung).
        saved_hours = _calculate_daily_net_hours(
            db=db,
            user_id=entry.user_id,
            entry_date=entry.date,
            start_time=entry.start_time,
            end_time=entry.end_time,
            break_minutes=entry.break_minutes,
            uncredited_minutes=entry.uncredited_minutes,
            exclude_entry_id=entry.id,
            tenant_id=entry.tenant_id,
        )
        if saved_hours > MAX_DAILY_HOURS_HARD:
            update_warnings.append(max_hours_warning(saved_hours))
        elif saved_hours > MAX_DAILY_HOURS_WARN:
            update_warnings.append("DAILY_HOURS_WARNING")
        weekly = _calculate_weekly_net_hours(
            db=db,
            user_id=entry.user_id,
            entry_date=entry.date,
            start_time=entry.start_time,
            end_time=entry.end_time,
            break_minutes=entry.break_minutes,
            uncredited_minutes=entry.uncredited_minutes,
            exclude_entry_id=entry.id,
            tenant_id=entry.tenant_id,
        )
        if weekly > MAX_WEEKLY_HOURS_WARN:
            update_warnings.append("WEEKLY_HOURS_WARNING")

    if not exempt:
        entry_weekday = entry.date.weekday()
        if entry_weekday == 6:
            update_warnings.append("SUNDAY_WORK")
        entry_is_holiday = is_holiday(db, entry.date, tenant_id=current_user.tenant_id)
        if entry_is_holiday:
            update_warnings.append("HOLIDAY_WORK")
        if (
            entry.end_time is not None
            and _entry_owner.is_night_worker
            and is_night_work(entry.start_time, entry.end_time)
            and saved_hours > MAX_NIGHT_WORKER_DAILY_WARN
        ):
            update_warnings.append(
                f"§6 ArbZG: Nachtarbeitnehmer – Tageslimit 8h überschritten ({format_hours_hm(saved_hours)} h). "
                "Verlängerung auf 10h nur mit 1-Monats-Ausgleich zulässig."
            )

    # R1-D-01: §5-Ruhezeit (weich) für die Person des Eintrags, nur wenn sich
    # Datum oder Anwesenheit geändert haben.
    if rest_time_service.presence_key(entry) != _orig_presence:
        update_warnings.extend(rest_time_service.rest_time_warnings(
            db, _entry_owner, entry, exclude_entry_id=entry.id,
        ))

    # Spec 8.3/8.4 (P14, P22): wie beim Anlegen; nur für geschlossene Einträge.
    # Die Person des Eintrags (``_entry_owner``) — auch wenn eine Admin hier
    # einen fremden Eintrag bearbeitet; §18 entscheidet deren Freistellung.
    if entry.end_time is not None:
        update_warnings.extend(presence_service.presence_warnings(
            db, _entry_owner, entry.date,
            break_check_passed=break_error is None, entry=entry,
        ))

    # #377 § 2 Abs. 2 MiLoG: auch beim Bearbeiten (verändert die Monatssumme).
    # Nur bei Selbst-Bearbeitung — die Warnung gilt dem Eintrags-Eigentümer, nicht
    # einem (evtl. selbst geflaggten) fremd-bearbeitenden Akteur.
    # Teil A (Task 11): Gate aus dem Monatsvertrag des Eintrags-Monats.
    if entry.user_id == current_user.id and _milog_account_in_month(db, current_user, entry.date):
        _m = milog_service.milog_50_check(
            db, current_user, entry.date.year, entry.date.month, up_to_date=entry.date)
        if _m:
            update_warnings.append(milog_service.milog_50_warning_text(_m))
        # #377 Baustein 2b: weiche Plausibilitäts-Warnung für Fix-Modus-MA.
        _mx = milog_service.monthly_exceeded_check(
            db, current_user, entry.date.year, entry.date.month, up_to_date=entry.date)
        if _mx:
            update_warnings.append(milog_service.monthly_exceeded_warning_text(_mx))

    response = TimeEntryResponse.model_validate(entry)
    # R2-F-04: alter oder neuer Tag in einem abgeschlossenen Jahr (nur melden).
    _closed_warn = mixed_day_service.closed_year_warning(
        db, current_user.tenant_id, [orig_snapshot["date"], entry.date])
    if _closed_warn:
        update_warnings.append(_closed_warn)
    _enrich_response(response, entry, current_user, db, warnings=update_warnings)
    return response


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_time_entry(
    entry_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Delete a time entry."""
    # P5 (Ultrareview): wie ``update_time_entry`` — Eigentümer ungesperrt lesen,
    # fremd/unbekannt → 404 VOR jeder Sperre (kein Timing-Orakel, keine Sperre
    # fremder Benutzerzeilen), dann Ankersperre, dann den Eintrag mit FOR UPDATE
    # laden. Erst danach ist ``credit_override`` belastbar: ungesperrt gelesen sah
    # der Pfad ein paralleles „Anerkennen" der Verwaltung nicht und löschte den
    # anerkannten Eintrag.
    _owner_id = db.query(TimeEntry.user_id).filter(
        TimeEntry.id == entry_id,
        TimeEntry.tenant_id == current_user.tenant_id,  # F-026
    ).scalar()
    if _owner_id is None or (_owner_id != current_user.id
                             and current_user.role != UserRole.ADMIN):
        raise HTTPException(status_code=404, detail=ENTRY_NOT_FOUND)
    lock_user_row(db, current_user.tenant_id, _owner_id)
    entry = db.query(TimeEntry).filter(
        TimeEntry.id == entry_id,
        TimeEntry.tenant_id == current_user.tenant_id,  # F-026
    ).with_for_update().first()

    # Rückversicherung: zwischen Eigentümer-Lesen und Sperre gelöscht.
    if not entry:
        raise HTTPException(status_code=404, detail=ENTRY_NOT_FOUND)

    # Check permissions
    if entry.user_id != current_user.id and current_user.role != UserRole.ADMIN:
        # #120 (Review 2026-06-23): 404 statt 403 — ein fremder Same-Tenant-Eintrag
        # wird wie ein unbekannter behandelt (kein Existenz-Leak über Statuscode
        # oder Antworttext — ENTRY_NOT_FOUND, Review N3 2026-10-10).
        raise HTTPException(status_code=404, detail=ENTRY_NOT_FOUND)

    # Edit protection: employees can only delete today's entries
    if current_user.role != UserRole.ADMIN and entry.date != _today_local():
        raise HTTPException(
            status_code=403,
            detail="Einträge vergangener Tage können nur per Änderungsantrag gelöscht werden"
        )

    # P3 / Sicherheitsprüfung SEC-PR1-ROLE-03: wie beim Bearbeiten — sonst
    # löschte die Person den anerkannten Eintrag und legte ihn neu an; die neue
    # Zeile wäre wieder gekappt (stille Rücknahme ohne Antrag, P11). Die
    # Verwaltung (Admin, auch auf dieser Route) darf weiter löschen.
    if entry.credit_override and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=409, detail=CREDIT_OVERRIDE_EMPLOYEE_DETAIL)

    # §16 ArbZG / EuGH C-55/18: every deletion must leave an audit trail,
    # even when the user deletes their own same-day entry. The admin delete
    # path already logs — this mirrors that behaviour for employee self-delete.
    _create_audit_log(
        db,
        entry.id,
        entry.user_id,
        current_user.id,
        action="delete",
        old_entry=entry,
        source="manual",
        tenant_id=current_user.tenant_id,
    )

    deleted_date = entry.date
    db.delete(entry)
    # R1-B2-E2: Misch-Tag — ohne den Eintrag steht der Abwesenheit wieder der Tag zu.
    owner = db.query(User).filter(User.id == _owner_id,
                                  User.tenant_id == current_user.tenant_id).first()  # F-026
    mixed_day_service.reclamp_days(db, owner, [deleted_date], changed_by=current_user.id,
                                   source="manual")
    drop_obsolete_max_hours_reasons(db, _owner_id, current_user.tenant_id, [deleted_date],
                                    changed_by=current_user.id, source="manual")
    db.commit()

    return None
