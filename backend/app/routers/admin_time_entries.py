"""Admin sub-router: Admin Time Entry CRUD + Audit Log."""

from fastapi import APIRouter, Depends, HTTPException, Request, status, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.hours_format import format_hours_hm
from app.services.date_filters import date_in_year, date_in_month
from sqlalchemy import extract, or_, and_
from typing import List, Optional
from app.database import get_db
from app.models import User, TimeEntry, TimeEntryAuditLog
from app.middleware.auth import require_admin
from app.schemas.time_entry import (
    BulkCreditOverrideRequest, BulkCreditOverrideResponse,
    TimeEntryCreate, TimeEntryResponse, TimeEntryUpdate, assert_date_change_not_future,
)
from app.schemas.time_entry_audit_log import AuditLogResponse
from app.routers.admin_helpers import _create_audit_log, _enrich_audit_response, _enrich_audit_responses, lock_user_row
# Plan 2026-11-21 Task 9: dieselbe Personen- und ID-Prüfung wie beim Anerkennen
# im Dialog der Arbeitszeit-Änderung (admin_users importiert diesen Router nicht).
from app.routers.admin_users import _assert_entries_of_user, _get_user_in_tenant
from app.services.break_validation_service import validate_daily_break, break_waiver_rejection
from app.routers.time_entries import (
    _calculate_daily_net_hours, _calculate_weekly_net_hours,
    MAX_DAILY_HOURS_HARD, MAX_DAILY_HOURS_WARN, MAX_NIGHT_WORKER_DAILY_WARN, MAX_WEEKLY_HOURS_WARN,
    audit_entry_with_exceptions, _assert_within_employment_window,
    auto_close_findings, stale_carryover_hint, uncorrected_auto_closed, ENTRY_NOT_FOUND,
)
from app.routers import time_entries as _te
from app.schemas.time_entry import AutoClosedEntryResponse
from app.services import entry_guard_service, mixed_day_service
from app.services.holiday_service import is_holiday
from app.services.arbzg_utils import (
    drop_obsolete_max_hours_reasons, enforce_max_hours, is_night_work, max_hours_warning,
)
from app.services import credit_override_service, presence_service, rest_time_service, work_window_service
from app.routers.absences import _MASKED_ABSENCE_TYPES
from app.services.export_service import ABSENCE_TYPE_LABELS_DE

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])

# #284: The audit table stores BOTH real changes to time entries/absences
# (create/update/delete) AND access/system events (e.g. DSGVO read-access markers
# 'absence_list_read'/'health_data_read' written on every admin open of an
# employee, #208). The operational per-employee "Änderungsprotokoll" must show
# only the former; otherwise every open spawns a fresh access-log row that the
# UI rendered as a phantom "Gelöscht". The dedicated compliance audit page keeps
# full visibility (changes_only=False).
_CHANGE_ACTIONS = ("create", "update", "delete")

# #431 / Art. 5(2) + Art. 9 DSGVO: Marker der Zugriffsvermerke dieser Fläche.
# `action` ist varchar(40) (Migration 044) — beide Werte bleiben deutlich darunter.
# ``audit_log_read`` wird seit Fix-Welle 4 (#2) nicht mehr NEU geschrieben
# (siehe Kommentar in list_audit_log) — bleibt hier für ältere Bestandszeilen
# und den varchar-Limit-Test erhalten.
_AUDIT_READ_ACTIONS = ("health_data_read", "audit_log_read")

# Welche Audit-Notiz trägt einen gesundheitsbezogenen Abwesenheitstyp?
# Zwei Notiz-Formate können einen Typ führen:
#   * maschinell  ``absence:<typ>:<stunden>h``   (Buchung/Storno/CR-Genehmigung)
#   * Klartext    ``Krank 8,0 h — <Auslöser>``   (#431 Rückrechnung, _wh_change_audit)
# Beide Muster werden aus DERSELBEN Quelle abgeleitet wie die Maskierung der
# Kollegen-Feeds (``absences._MASKED_ABSENCE_TYPES``) — kommt dort ein Typ hinzu,
# greift er hier automatisch mit, statt still zu divergieren.
_SENSITIVE_NOTE_TOKENS = tuple(
    f"absence:{t.value}:" for t in _MASKED_ABSENCE_TYPES
) + tuple(
    ABSENCE_TYPE_LABELS_DE[t.value] + " "
    for t in _MASKED_ABSENCE_TYPES
    if t.value in ABSENCE_TYPE_LABELS_DE
)


def _audit_note_is_health_sensitive(log: TimeEntryAuditLog) -> bool:
    """True, wenn ``old_note``/``new_note`` einen maskierten Abwesenheitstyp nennt."""
    for note in (log.old_note, log.new_note):
        if note and any(token in note for token in _SENSITIVE_NOTE_TOKENS):
            return True
    return False


# ── Admin Time Entry Management ─────────────────────────────────────────

def _sunday_holiday_warnings(db: Session, tenant_id, d, reason) -> list[str]:
    """#540 (A1-11): Sonn-/Feiertagsarbeit auch auf den Verwaltungswegen melden
    (bis dahin nur in den Mitarbeiterpfaden). Mit eingetragenem §10-Grund
    bleibt es bei der Feststellung ohne Aufforderung."""
    out: list[str] = []
    suffix = "" if reason else " – bitte Ausnahmegrund (§10 ArbZG) angeben"
    if d.weekday() == 6:
        out.append(f"SUNDAY_WORK: Sonntagsarbeit eingetragen (§9 ArbZG){suffix}.")
    if is_holiday(db, d, tenant_id=tenant_id):
        out.append(f"HOLIDAY_WORK: Feiertagsarbeit eingetragen (§9 ArbZG){suffix}.")
    return out


@router.get("/time-entries/auto-closed", response_model=List[AutoClosedEntryResponse])
def list_auto_closed_entries(
    days: int = Query(90, ge=1, le=730),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """#540 (A1-04): automatisch geschlossene Einträge, deren tatsächliches Ende
    noch fehlt — mit den §3/§4-Befunden (live gerechnet) und dem Kennzeichen,
    ob schon ein Änderungsantrag läuft. Nur lesend; der Ausweg ist die
    Korrektur des Endes (Monatsjournal) bzw. die Genehmigung des Antrags."""
    from datetime import timedelta
    today = _te._today_local()
    rows = uncorrected_auto_closed(
        db, tenant_id=current_user.tenant_id,
        since=today - timedelta(days=days), until=today, limit=200,
    )
    users = {
        u.id: u for u in db.query(User).filter(
            User.tenant_id == current_user.tenant_id,  # F-026
            User.id.in_({e.user_id for e, _ in rows}),
        ).all()
    } if rows else {}
    out = []
    stale: dict = {}  # (Person, Jahr) → Hinweis: je Jahr nur einmal rechnen
    for e, has_pending in rows:
        owner = users.get(e.user_id)
        key = (e.user_id, e.date.year)
        if owner and key not in stale:
            stale[key] = stale_carryover_hint(db, owner, e.date.year)
        out.append(AutoClosedEntryResponse(
            id=e.id, user_id=e.user_id,
            user_name=f"{owner.first_name} {owner.last_name}" if owner else "",
            date=e.date, start_time=e.raw_start_time or e.start_time, end_time=e.end_time,
            net_hours=float(e.net_hours),
            findings=(auto_close_findings(db, owner, e) + ([stale[key]] if stale[key] else [])
                      if owner else []),
            pending_change_request=has_pending,
        ))
    return out


@router.post("/users/{user_id}/time-entries", response_model=TimeEntryResponse, status_code=status.HTTP_201_CREATED)
def admin_create_time_entry(
    user_id: str,
    entry_data: TimeEntryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Admin creates a time entry for an employee."""
    # F-026: explicit tenant scoping on user lookup (don't rely on RLS alone)
    user = db.query(User).filter(
        User.id == user_id,
        User.tenant_id == current_user.tenant_id,
    ).first()
    if not user:
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")

    # #502-Review: Parallelpfad zu ``create_time_entry`` — dasselbe
    # Beschäftigungsfenster der Zielperson (nicht der Admin). Ein Eintrag vor
    # dem ersten / nach dem letzten Arbeitstag fiele sonst still aus dem Ist
    # (#195 fenstert die Ist-Seite).
    _assert_within_employment_window(user, entry_data.date)

    # P5: Ankersperre auf die Zielperson vor Puffer, Snapshot und clamp.
    lock_user_row(db, current_user.tenant_id, user.id)

    # #201: Clamp start/end to the employee's soll window (grace from tenant setting).
    # The affected employee is `user`, NOT the admin (current_user).
    _grace = work_window_service.get_grace_minutes(db, current_user.tenant_id)
    # Spec 8.2: Lückensegmente für §4 aus DEMSELBEN Kappungslauf (Ultrareview 1.20).
    _r, _segs = work_window_service.clamp_with_segments(
        db, user, entry_data.date, entry_data.start_time, entry_data.end_time, _grace,
        credit_override=False,
    )
    eff_start, eff_end, raw_start, raw_end = _r.eff_start, _r.eff_end, _r.raw_start, _r.raw_end

    # #375-Review: mirror the employee path's duplicate-start guard, BEFORE the
    # ArbZG aggregate checks. The admin per-day journal add is now available for
    # TODAY, where a manual entry can collide with an existing/open clock-in
    # sharing the (clamped) start minute. Without this the (tenant, user, date,
    # start_time) UNIQUE constraint raises an IntegrityError on commit → HTTP 500;
    # return a clean 409 instead (SQLite ignores the constraint, so this app-level
    # check is what actually protects both engines).
    duplicate = db.query(TimeEntry).filter(
        TimeEntry.user_id == user.id,
        TimeEntry.tenant_id == current_user.tenant_id,  # F-026
        TimeEntry.date == entry_data.date,
        TimeEntry.start_time == eff_start,
    ).first()
    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Es existiert bereits ein Eintrag mit dieser Startzeit an diesem Datum",
        )

    # #540 (A1-09) / #538 (A1-02): dieselben Plausibilitäts- und
    # Überschneidungsprüfungen wie in ``create_time_entry`` (Person des Eintrags).
    _now = _te._now_local()
    _plaus = (
        entry_guard_service.future_end_error(entry_data.date, entry_data.end_time, today=_now.date(), now=_now)
        or entry_guard_service.break_span_error(entry_data.start_time, entry_data.end_time, entry_data.break_minutes)
    )
    if _plaus:
        raise HTTPException(status_code=400, detail=_plaus)
    entry_guard_service.assert_no_overlap(
        db, tenant_id=current_user.tenant_id, user_id=user.id, day=entry_data.date,
        candidate=entry_guard_service.interval(
            entry_data.start_time, entry_data.end_time, on=entry_data.date,
            today=_now.date(), now=_now.time()),
        today=_now.date(), now=_now.time(),
    )

    admin_create_warnings: list[str] = []
    # #462: Die Kappung darf nicht stumm passieren — genau der Fall, den der
    # Melder als "Rundung auf Viertelstunden" wahrgenommen hat.
    _clamp_warn = work_window_service.clamp_warning(
        db, user, entry_data.date, _r, for_employee=False,
    )
    if _clamp_warn:
        admin_create_warnings.append(_clamp_warn)
    waiver_reason = (entry_data.break_waiver_reason or "").strip()
    break_waiver_active = False
    max_hours = None
    if not user.exempt_from_arbzg:
        # Break validation (§4 ArbZG) — use clamped times
        break_error = validate_daily_break(
            db=db, user=user, entry_date=entry_data.date,
            start_time=eff_start, end_time=eff_end,
            break_minutes=entry_data.break_minutes,
            uncredited_segments=_segs,
            tenant_id=current_user.tenant_id,
        )
        if break_error:
            # M-ARB3: parity with the employee path (#144) — a documented break
            # waiver lets the admin record the §4 deviation instead of being
            # hard-blocked. §3 (10 h, below) braucht eine eigene Begründung.
            # #499: gilt nur, solange der Mandant die Ausnahme nicht abgeschaltet hat — dann auch für Admins nicht.
            rejection = break_waiver_rejection(
                db, current_user.tenant_id, break_error, waiver_reason,
            )
            if rejection:
                raise HTTPException(status_code=400, detail=rejection)
            break_waiver_active = True
            admin_create_warnings.append(f"BREAK_WAIVER: {break_error}")

        # §3 ArbZG: mehr als 10 h nur mit Begründung (422 ohne) — use clamped times
        max_hours = enforce_max_hours(
            db, user, entry_data.date, eff_start, eff_end,
            break_minutes=entry_data.break_minutes, uncredited_minutes=_r.uncredited_minutes,
            reason=entry_data.max_hours_exception_reason,
        )
        daily_hours = max_hours.hours

        # §3 ArbZG: Warnung über 10 h bzw. über der Regelgrenze (8h)
        if daily_hours > MAX_DAILY_HOURS_HARD:
            admin_create_warnings.append(max_hours_warning(daily_hours))
        elif daily_hours > MAX_DAILY_HOURS_WARN:
            admin_create_warnings.append(f"DAILY_HOURS_WARNING: Tagesarbeitszeit beträgt {format_hours_hm(daily_hours)} h (> {MAX_DAILY_HOURS_WARN:.0f} h)")

        # §3 ArbZG: Warnung bei Überschreitung der 48h-Wochengrenze
        weekly_hours = _calculate_weekly_net_hours(
            db=db, user_id=user.id, entry_date=entry_data.date,
            start_time=eff_start, end_time=eff_end,
            break_minutes=entry_data.break_minutes,
            uncredited_minutes=_r.uncredited_minutes,
            tenant_id=current_user.tenant_id,
        )
        if weekly_hours > MAX_WEEKLY_HOURS_WARN:
            admin_create_warnings.append(f"WEEKLY_HOURS_WARNING: Wochenarbeitszeit beträgt {format_hours_hm(weekly_hours)} h (> {MAX_WEEKLY_HOURS_WARN:.0f} h, §3 ArbZG)")

        # #540 (A1-11): §9/§10 wie die übrigen Schreibwege — ohne Grund mit
        # Hinweis auf den fehlenden Ausnahmegrund.
        admin_create_warnings.extend(_sunday_holiday_warnings(
            db, current_user.tenant_id, entry_data.date, entry_data.sunday_exception_reason,
        ))

        # SS6 Abs. 2 ArbZG: Warnung für Nachtarbeitnehmer
        if (
            user.is_night_worker
            and is_night_work(eff_start, eff_end)
            and daily_hours > MAX_NIGHT_WORKER_DAILY_WARN
        ):
            admin_create_warnings.append(
                f"§6 ArbZG: Nachtarbeitnehmer – Tageslimit 8h überschritten ({format_hours_hm(daily_hours)} h). "
                "Verlängerung auf 10h nur mit 1-Monats-Ausgleich zulässig."
            )

    entry = TimeEntry(
        user_id=user.id,
        tenant_id=current_user.tenant_id,
        date=entry_data.date,
        start_time=eff_start,
        end_time=eff_end,
        break_minutes=entry_data.break_minutes,
        note=entry_data.note,
        # #485 §10 ArbZG: bis 1.19.2 nahm das Schema den Grund an, hier fiel er weg.
        sunday_exception_reason=entry_data.sunday_exception_reason,
        break_waiver_reason=waiver_reason if break_waiver_active else None,
        max_hours_exception_reason=max_hours.reason if max_hours else None,
        raw_start_time=raw_start,
        raw_end_time=raw_end,
        # Spec 7.1 Nr. 5 (E11): Lückenminuten immer serverseitig aus clamp().
        uncredited_minutes=_r.uncredited_minutes,
        # Spec E79/E80: Neuanlage merkt sich den aktuellen Puffer.
        clamp_grace_minutes=_r.grace_minutes,
    )
    db.add(entry)
    db.flush()

    audit_entry_with_exceptions(
        db, entry, current_user.id, action="create", break_waiver=break_waiver_active,
        max_hours=bool(max_hours and max_hours.documented),
    )
    # R1-B2-E2: Misch-Tag — die Gutschrift einer Abwesenheit am Tag neu klemmen.
    mixed_day_service.reclamp_days(db, user, [entry.date], changed_by=current_user.id, source="manual")

    db.commit()
    db.refresh(entry)
    # R1-D-01: §5-Ruhezeit (weich, beide Richtungen) wie beim Einstempeln.
    admin_create_warnings.extend(rest_time_service.rest_time_warnings(
        db, user, entry, exclude_entry_id=entry.id,
    ))
    # Spec 8.3/8.4 (P14, P22): weiche Anwesenheits-Warnungen für die Person.
    admin_create_warnings.extend(presence_service.presence_warnings(
        db, user, entry.date, break_check_passed=not break_waiver_active, entry=entry,
    ))
    # R2-F-04: Tag in einem abgeschlossenen Jahr → Übertrag veraltet (nur melden).
    _closed_warn = mixed_day_service.closed_year_warning(db, current_user.tenant_id, [entry.date])
    if _closed_warn:
        admin_create_warnings.append(_closed_warn)
    response = TimeEntryResponse.model_validate(entry)
    response.warnings = admin_create_warnings
    return response


@router.put("/time-entries/{entry_id}", response_model=TimeEntryResponse)
def admin_update_time_entry(
    entry_id: str,
    entry_data: TimeEntryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Admin updates a time entry with audit logging."""
    # P5: Ankersperre (Eigentümer) VOR der Zeilensperre F-028 — feste
    # Reihenfolge gegen Deadlocks (40P01 → 500).
    _owner_id = db.query(TimeEntry.user_id).filter(
        TimeEntry.id == entry_id,
        TimeEntry.tenant_id == current_user.tenant_id,
    ).scalar()
    if _owner_id is not None:
        lock_user_row(db, current_user.tenant_id, _owner_id)
    # F-028: lock the row so two concurrent admin edits can't race between
    # validation and apply — otherwise state-B is written while state-A was
    # validated.
    entry = (
        db.query(TimeEntry)
        .filter(
            TimeEntry.id == entry_id,
            TimeEntry.tenant_id == current_user.tenant_id,
        )
        .with_for_update()
        .first()
    )
    if not entry:
        raise HTTPException(status_code=404, detail="Eintrag nicht gefunden")
    # #538 (A1-02): Anwesenheit vor der Bearbeitung (unverändert → keine Prüfung).
    _now = _te._now_local()
    _before_presence = entry_guard_service.snapshot(entry, today=_now.date(), now=_now.time())
    # R1-D-01: §5 meldet beim Bearbeiten nur, wenn sich die Anwesenheit ändert.
    _orig_rest_key = rest_time_service.presence_key(entry)

    # Get user for SS18 exempt check and night worker warning.
    # F-026: expliziter Tenant-Filter zusätzlich zu RLS (belt-and-suspenders).
    affected_user = db.query(User).filter(
        User.id == entry.user_id,
        User.tenant_id == current_user.tenant_id,
    ).first()
    # Spec 8.2: §4 und die Lückensegmente brauchen die betroffene Person.
    if affected_user is None:
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")

    # #502-Review: ein Datums**wechsel** landet nur im Beschäftigungsfenster der
    # Person des Eintrags — wie in ``update_time_entry``. Diese Route ist die,
    # über die AdminDashboard und Monatsjournal fremde Einträge tatsächlich
    # bearbeiten. Das unverändert mitgeschickte Datum wird nicht geprüft
    # (Alteintrag außerhalb eines später gesetzten Fensters bleibt korrigierbar).
    # Ultrareview 1.20 (Fund 2): Zukunftsprüfung ebenso nur beim Datumswechsel.
    assert_date_change_not_future(entry_data, entry.date)
    if (entry_data.date is not None
            and "date" in entry_data.model_fields_set
            and entry_data.date != entry.date):
        _assert_within_employment_window(affected_user, entry_data.date)

    # Use provided values or fall back to existing.
    # Release-Review 1.18.2: der Rückfallwert ist der ROHSTEMPEL, nicht die
    # gespeicherte (bereits gekappte) Zeit. ``entry.start_time`` als Kappungs-
    # Eingabe hieß: eine reine Datumsänderung kappte das Ergebnis der letzten
    # Kappung ein zweites Mal und schrieb es anschließend als neuen „Rohwert"
    # fest (``_times_affected`` gilt auch bei einem Datums-only-PUT). Der echte
    # Stempel war damit unwiederbringlich weg — das Audit-Log führt nur
    # date/start/end/break, keine raw_*-Felder. Er ist aber der §16-Nachweis der
    # tatsächlichen Anwesenheit und laut CLAUDE.md die Grundlage der
    # §5-Ruhezeitprüfung; danach rechnete § 5 gegen die geschönte Zeit und ein
    # echter Verstoß blieb unentdeckt. ``clamp`` leitet aus dem Rohwert für den
    # neuen Wochentag wieder korrekt eff_* UND raw_* ab.
    update_date = entry_data.date if entry_data.date is not None else entry.date
    update_start_time = (
        entry_data.start_time if entry_data.start_time is not None
        else (entry.raw_start_time or entry.start_time)
    )
    # Entschieden 2026-10-11 (P18): der Rückfall für das ENDE ist das gespeicherte
    # WIRKSAME Ende, nie das Rohende. ``end_input_for`` unten stellt daraus den
    # Rohstempel wieder her (``unclamp_input`` — dasselbe Ergebnis wie der frühere
    # Rückfall ``raw_end_time or end_time``, 1.18.2 bleibt gewahrt), beim
    # automatisch geschlossenen Eintrag am selben Tag das Protokoll-23:59 und beim
    # Verschieben das wirksame Ende. Das eingesetzte Rohende 23:59 hielt
    # ``end_is_correction`` seit der Entscheidung für ein eingetragenes Ende —
    # ein reiner Datums-PUT rechnete am Samstag wieder 15:00–23:59 an (F1).
    update_end_time = (
        entry_data.end_time if entry_data.end_time is not None else entry.end_time
    )
    update_break_minutes = entry_data.break_minutes if entry_data.break_minutes is not None else entry.break_minutes

    # Release-Review 1.16.0: die Reihenfolge des GEMERGTEN Paars prüfen.
    # `TimeEntryUpdate.validate_end_after_start` sieht nur den Payload — ein PUT mit
    # ausschliesslich `end_time` kommt daran vorbei, und der Router schrieb bisher
    # end < start durch; `net_hours` fiel dann still über den max(0,…)-Floor auf 0
    # und der Tag verschwand aus Saldo und §16-Beleg. Ohne Ende im Payload prüft
    # erst ``input_order_error`` unten die tatsächliche Kappungseingabe: das
    # gespeicherte wirksame Ende eines gekappten Eintrags (Kollaps 19:00–19:00)
    # ist kein Ende, gegen das eine Notiz-Korrektur scheitern darf.
    if (
        update_start_time is not None
        and entry_data.end_time is not None
        and update_end_time <= update_start_time
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Endzeit muss nach Startzeit liegen",
        )

    # Release-Review 1.19.1: Schickt das Formular die ANGERECHNETE Zeit unveraendert
    # zurueck (es fuellt sich damit), ist das keine Eingabe — sondern derselbe
    # Eintrag. Ohne diese Ruecksetzung sah ``clamp`` darin eine neue,
    # fensterkonforme Zeit und setzte raw_* auf None: der §16-Rohstempel war nach
    # einer blossen Notiz- oder Pausenkorrektur weg (und mit ihm die Grundlage der
    # §5-Ruhezeitpruefung). Derselbe Schaden wie beim Datums-Edit aus 1.18.2, nur
    # ueber den zweiten Weg.
    update_start_time = work_window_service.unclamp_input(
        update_start_time, entry.start_time, entry.raw_start_time,
    )
    # PR1-Review F1 (P18): auch der Rückfall eines reinen Datums-PUT (wirksames
    # Ende oben) läuft hier durch — beim Verschieben eines automatisch
    # geschlossenen Eintrags gilt das wirksame Ende, ein eingetragenes 23:59 ist
    # eine Korrektur (Entschieden 2026-10-11).
    update_end_time = work_window_service.end_input_for(
        update_end_time, entry.end_time, entry.raw_end_time,
        auto_closed=entry.auto_closed, prev_date=entry.date, target_date=update_date,
    )
    # Die Prüfung oben sah die rohe Eingabe; ``end_input_for`` kann das Ende davor
    # legen (verschobener Auto-Close-Eintrag, späterer Beginn) — gespeichert würde
    # end < start mit net 0, ohne Warnung.
    _order_error = work_window_service.input_order_error(
        update_start_time, update_end_time, auto_closed=entry.auto_closed,
    )
    if _order_error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=_order_error)
    # #540 (A1-09): kein NEUES Ende in der Zukunft (heute); Pause kürzer als die
    # Spanne der Eingabe — wie die MA-Route.
    if entry_data.end_time is not None and entry_data.end_time not in (entry.end_time, entry.raw_end_time):
        _fe = entry_guard_service.future_end_error(update_date, entry_data.end_time, today=_now.date(), now=_now)
        if _fe:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=_fe)
    if (update_end_time is not None and entry.end_time is not None
            and (entry_data.break_minutes is not None or entry_data.start_time is not None
                 or entry_data.end_time is not None)):
        _se = entry_guard_service.break_span_error(update_start_time, update_end_time, update_break_minutes)
        if _se:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=_se)

    # #201: Clamp start/end to the affected employee's soll window.
    # Use `affected_user` (the employee whose entry this is), NOT current_user (admin).
    # E80: Einzel-Neukappung eines gespeicherten Eintrags (auch Datumswechsel)
    # mit SEINEM Puffer; NULL (Bestand vor 073) → aktueller Mandanten-Puffer.
    _grace = work_window_service.grace_for_entry(db, entry)
    # Spec 8.2: Lückensegmente für §4 aus DEMSELBEN Kappungslauf (Ultrareview 1.20).
    _r, _segs = work_window_service.clamp_with_segments(
        db, affected_user, update_date, update_start_time, update_end_time, _grace,
        credit_override=entry.credit_override,
    )
    eff_start, eff_end, raw_start, raw_end = _r.eff_start, _r.eff_end, _r.raw_start, _r.raw_end

    # #375-Review: mirror the create-path duplicate-start guard (exclude self) —
    # editing start_time/date onto an existing sibling entry would otherwise hit
    # the (tenant, user, date, start_time) UNIQUE constraint → IntegrityError →
    # HTTP 500 on Postgres. Return a clean 409 instead.
    dup = db.query(TimeEntry).filter(
        TimeEntry.user_id == entry.user_id,
        TimeEntry.tenant_id == current_user.tenant_id,  # F-026
        TimeEntry.date == update_date,
        TimeEntry.start_time == eff_start,
        TimeEntry.id != entry.id,
    ).first()
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Es existiert bereits ein Eintrag mit dieser Startzeit an diesem Datum",
        )

    # P18: VOR dem Überschreiben festhalten — ``entry.end_time`` trägt hier noch
    # das gespeicherte wirksame Ende. Nur ein ANDERES Ende ist eine echte
    # Korrektur; das Formular schickt das wirksame Ende sonst unverändert mit.
    # Entschieden 2026-10-11: auch ein eingetragenes 23:59 (gleiche Regel wie
    # MA-Route und Antragsgenehmigung).
    _end_corrected = entry.auto_closed and entry_data.end_time is not None \
        and work_window_service.end_is_correction(entry_data.end_time, entry.end_time)

    # #538 (A1-02): Überschneidung mit einem anderen Eintrag des Tages — mit der
    # Anwesenheit, die unten gespeichert wird (Rohstempel; ohne tatsächliches
    # Ende bleibt beim automatisch geschlossenen Eintrag das wirksame Ende).
    # Vor §3/§4 (deren Zahlen bei einer Überschneidung nichts aussagen) und vor
    # jedem Schreiben; unveränderte Anwesenheit prüft nicht (Bestand bleibt
    # bearbeitbar).
    # R2-B1-01: jedes Zeit- oder Datumsfeld schreibt beide Seiten (unten).
    _any_time = (entry_data.start_time is not None or entry_data.end_time is not None
                 or entry_data.date is not None)
    _ws = _we = _any_time
    _p_start = (raw_start or eff_start) if _ws else (entry.raw_start_time or entry.start_time)
    _new_end = eff_end if _we else entry.end_time
    if _new_end is None:
        _p_end = None
    elif entry.auto_closed and not _end_corrected:
        _p_end = _new_end
    else:
        _p_end = (raw_end or eff_end) if _we else work_window_service.presence_end(entry)
    _cand = entry_guard_service.interval(
        _p_start, _p_end, on=update_date, today=_now.date(), now=_now.time(),
    )
    _b_day, _b_int = _before_presence
    _same_presence = _b_day == update_date and (
        (_b_int.start, _b_int.end, _b_int.running) == (_cand.start, _cand.end, _cand.running)
        or (_b_int.running and _cand.running and _b_int.start == _cand.start)
    )
    if not _same_presence:
        entry_guard_service.assert_no_overlap(
            db, tenant_id=current_user.tenant_id, user_id=entry.user_id, day=update_date,
            candidate=_cand, today=_now.date(), now=_now.time(), exclude_ids=(entry.id,),
        )

    admin_update_warnings: list[str] = []
    # #462: wie im Anlege-Pfad — eine stille Aenderung fremder Arbeitszeit ist
    # das eigentliche Problem, nicht die Kappung selbst. Nur melden, wenn die
    # gekappte Zeit auch tatsaechlich geschrieben wird: eine reine
    # Notiz-Aenderung fasst start/end nicht an (Fix #2 weiter unten) und darf
    # deshalb auch nicht ueber eine Kappung berichten.
    # Release-Review 1.19.1: Massstab ist nicht "war ein Zeitfeld im Payload",
    # sondern "hat sich die eingereichte Zeit gegenueber der gespeicherten
    # geaendert". Das Formular schickt die angerechnete Zeit immer mit; ohne
    # diesen Vergleich meldete jede Notiz- oder Pausenkorrektur erneut eine
    # Kappung, die laengst passiert ist — derselbe Laerm, den der Notiz-Gate
    # vermeiden sollte. ``entry.*`` traegt an dieser Stelle noch den gespeicherten
    # Stand (geschrieben wird weiter unten). Ein eingetragenes 23:59 trifft beim
    # automatisch geschlossenen Eintrag dasselbe Rohende wie vorher — es ist aber
    # jetzt ein Stempel statt einer Protokollzeile, die Kappung damit neu.
    _times_written = (
        entry_data.date is not None
        and entry_data.date != entry.date
    ) or update_start_time != (entry.raw_start_time or entry.start_time) \
      or update_end_time != (entry.raw_end_time or entry.end_time) \
      or _end_corrected
    # Release-Review 1.21 (Fund 3): unverändert eingereichte Zeiten, deren
    # Neukappung die gespeicherte Anrechnung trotzdem ändert (Eintrag von vor
    # einer Regeländerung, z. B. Werktag ohne Blöcke seit 1.21), sind nie still.
    _credit_changed = (
        (entry_data.start_time is not None or entry_data.end_time is not None)
        and (eff_start != entry.start_time or eff_end != entry.end_time
             or _r.uncredited_minutes != (entry.uncredited_minutes or 0))
    )
    if _times_written or _credit_changed:
        _clamp_warn = work_window_service.clamp_warning(
            db, affected_user, update_date, _r, for_employee=False,
        )
        if _clamp_warn:
            admin_update_warnings.append(_clamp_warn)
    waiver_reason = (entry_data.break_waiver_reason or "").strip()
    # Gesamtreview 1.20 (B1), wie ``update_time_entry``: die gespeicherte
    # Begründung unverändert zurückgeschickt ist keine NEUE Ausnahme (kein 400
    # bei abgeschalteter Ausnahme #499, keine erneute Dokumentation).
    # ``entry.break_waiver_reason`` trägt hier noch den gespeicherten Stand.
    _new_waiver = bool(waiver_reason) and waiver_reason != (
        entry.break_waiver_reason or ""
    ).strip()
    break_waiver_active = False
    # Gesamtreview 1.20 (B1): ändert die Bearbeitung nichts, was §3/§4 rechnen
    # (Datum, angerechneter Beginn/Ende, Pause, nicht angerechnete Minuten),
    # bleiben die HARTEN Prüfungen aus — ihr Ergebnis wäre das des gespeicherten
    # Stands. Sonst scheiterte an einem anerkannten Eintrag über 10 h bzw. ohne
    # §4-Pause (13.3, P4: dort nur weich) schon eine reine Notiz oder das
    # unverändert gespeicherte Formular (400/422). Weiche Warnungen bleiben; ein
    # unverändert bestehender §4-Befund wird nicht erneut gemeldet und
    # unterdrückt wie sonst ``PRESENCE_BREAK`` (P14, ``break_check_passed``).
    # Kommt eine neue Begründung mit, läuft §4 wie bisher (die Ausnahme zu
    # dokumentieren ist eine §4-Änderung, Schalter #499 inklusive).
    # Ultrareview 1.20 (Fund B): EINE Regel (``time_relevant_change``), gemessen
    # am Stand, der unten GESPEICHERT wird — wie die MA-Route. Eine reine Notiz
    # (ohne Datum/Zeit) schreibt die Zeiten nicht; der Vergleich mit der neu
    # gekappten Zeit liess sie an einem Eintrag scheitern, dessen gespeicherte
    # Kappung nicht mehr zum Snapshot passt. Dasselbe Gate wie das Schreiben unten.
    _writes_start = _writes_end = _any_time
    _time_relevant_change = work_window_service.time_relevant_change(
        entry,
        date=update_date,
        start=eff_start if _writes_start else entry.start_time,
        end=eff_end if _writes_end else entry.end_time,
        break_minutes=update_break_minutes,
        uncredited_minutes=(
            _r.uncredited_minutes if (_writes_start or _writes_end)
            else entry.uncredited_minutes
        ),
    )
    break_error = None
    max_hours = None
    # Gesamtreview 1.20 (B1, Nachzug): §4, §3 (hart und weich), 48 h und §6
    # rechnen mit einem Ende — ein laufender Eintrag (Ende fehlt im Payload)
    # wird wie in ``update_time_entry`` nicht geprüft. Sonst endete schon eine
    # Notiz an einem offenen Eintrag mit 500.
    if not affected_user.exempt_from_arbzg and eff_end is not None:
        # Break validation (§4 ArbZG) — use clamped times
        break_error = validate_daily_break(
            db=db, user=affected_user, entry_date=update_date,
            start_time=eff_start, end_time=eff_end,
            break_minutes=update_break_minutes,
            uncredited_segments=_segs, exclude_entry_id=entry.id,
            tenant_id=current_user.tenant_id,
        )
        if break_error and (_time_relevant_change or _new_waiver):
            # M-ARB3: parity with the employee path (#144) — documented waiver
            # records the §4 deviation instead of a hard 400. §3 (below) braucht
            # eine eigene Begründung. #499: Mandanten-Schalter beachten.
            rejection = break_waiver_rejection(
                db, current_user.tenant_id, break_error, waiver_reason,
            )
            if rejection:
                raise HTTPException(status_code=400, detail=rejection)
            break_waiver_active = True
            admin_update_warnings.append(f"BREAK_WAIVER: {break_error}")

        # §3 ArbZG: mehr als 10 h nur mit Begründung (422 ohne) — use clamped times
        max_hours = enforce_max_hours(
            db, affected_user, update_date, eff_start, eff_end,
            break_minutes=update_break_minutes, uncredited_minutes=_r.uncredited_minutes,
            reason=entry_data.max_hours_exception_reason,
            before=entry, time_relevant=_time_relevant_change,
        )
        daily_hours = max_hours.hours

        # §3 ArbZG: Warnung über 10 h bzw. über der Regelgrenze (8h)
        if daily_hours > MAX_DAILY_HOURS_HARD:
            admin_update_warnings.append(max_hours_warning(daily_hours))
        elif daily_hours > MAX_DAILY_HOURS_WARN:
            admin_update_warnings.append(f"DAILY_HOURS_WARNING: Tagesarbeitszeit beträgt {format_hours_hm(daily_hours)} h (> {MAX_DAILY_HOURS_WARN:.0f} h)")

        # §3 ArbZG: Warnung bei Überschreitung der 48h-Wochengrenze
        weekly_hours = _calculate_weekly_net_hours(
            db=db, user_id=entry.user_id, entry_date=update_date,
            start_time=eff_start, end_time=eff_end,
            break_minutes=update_break_minutes,
            uncredited_minutes=_r.uncredited_minutes,
            exclude_entry_id=entry.id,
            tenant_id=current_user.tenant_id,
        )
        if weekly_hours > MAX_WEEKLY_HOURS_WARN:
            admin_update_warnings.append(f"WEEKLY_HOURS_WARNING: Wochenarbeitszeit beträgt {format_hours_hm(weekly_hours)} h (> {MAX_WEEKLY_HOURS_WARN:.0f} h, §3 ArbZG)")

        # #540 (A1-11): §9/§10 wie beim Anlegen.
        admin_update_warnings.extend(_sunday_holiday_warnings(
            db, current_user.tenant_id, update_date,
            entry_data.sunday_exception_reason
            if "sunday_exception_reason" in entry_data.model_fields_set
            else entry.sunday_exception_reason,
        ))

        # SS6 Abs. 2 ArbZG: Warnung für Nachtarbeitnehmer
        if (
            affected_user
            and affected_user.is_night_worker
            and is_night_work(eff_start, eff_end)
            and daily_hours > MAX_NIGHT_WORKER_DAILY_WARN
        ):
            admin_update_warnings.append(
                f"§6 ArbZG: Nachtarbeitnehmer – Tageslimit 8h überschritten ({format_hours_hm(daily_hours)} h). "
                "Verlängerung auf 10h nur mit 1-Monats-Ausgleich zulässig."
            )

    # Vorher-Stand sichern; protokolliert wird NACH dem Schreiben (unten).
    _audit_before = {
        "date": entry.date,
        "start_time": entry.start_time,
        "end_time": entry.end_time,
        "break_minutes": entry.break_minutes,
        "note": entry.note,
    }

    # Apply only provided updates (always write clamped effective times).
    # Release-Review 1.16.0: ein Datumswechsel ändert das Soll-Fenster des Tages und
    # damit das Kappungsergebnis, auch wenn keine Zeit mitgeschickt wurde. Vorher
    # wurden Validierung, Duplikatsprüfung und Audit-Log mit den NEU gekappten Zeiten
    # gefahren, in die DB aber die alten geschrieben — der Audit-Eintrag behauptete
    # eine Zeit, die nie gespeichert wurde, und das #201-Arbeitszeitfenster liess
    # sich per reinem Datums-PUT umgehen.
    _prev_date = entry.date
    if entry_data.date is not None:
        entry.date = entry_data.date
    # R2-B1-01: kommt irgendein Zeit- oder Datumsfeld mit, schreibt dieser Pfad
    # BEIDE Seiten aus dem einen Kappungslauf oben (die fehlende Seite ist aus
    # den Rohstempeln rekonstruiert und bleibt im Normalfall bitgleich). Bei
    # einem zusammengezogenen Eintrag verschiebt die neue Kappung auch die nicht
    # geschickte Seite; nur eine Seite zu übernehmen liess die andere ungekappt.
    if _any_time:
        entry.start_time = eff_start
        entry.end_time = eff_end
    if entry_data.break_minutes is not None:
        entry.break_minutes = entry_data.break_minutes
    if entry_data.note is not None:
        entry.note = entry_data.note
    # #485 §10 ArbZG: nur anfassen, wenn das Feld mitgeschickt wurde. Ein leeres
    # Feld kommt vom Schema als None an und loescht den Grund.
    if "sunday_exception_reason" in entry_data.model_fields_set:
        entry.sunday_exception_reason = entry_data.sunday_exception_reason
    # M-ARB3: persist the documented §4 break waiver when one was supplied.
    if break_waiver_active:
        entry.break_waiver_reason = waiver_reason
    if max_hours is not None:
        entry.max_hours_exception_reason = max_hours.reason
    # #201: raw_* — reset to None when not capped, set when capped.
    # Only update raw_* when start_time or end_time was explicitly provided in the request.
    if _any_time:
        entry.raw_start_time = raw_start
        entry.raw_end_time = raw_end
    # Spec 7.1 Nr. 6 (E11/E79): Lückenminuten und angewandter Puffer folgen dem
    # geschriebenen Zeitpaar — dasselbe Gate wie start/end; eine reine Notiz-
    # oder Pausenkorrektur lässt die gespeicherten Werte stehen, ein None-Puffer
    # (Tag ohne Blöcke) ebenso.
    if _any_time:
        entry.uncredited_minutes = _r.uncredited_minutes
        if _r.grace_minutes is not None:
            entry.clamp_grace_minutes = _r.grace_minutes
    if _end_corrected:
        entry.auto_closed = False  # P18: tatsächliches Ende eingetragen
    # §16 ArbZG: erst nach der Änderung — ``audit_stamps`` liest die Rohstempel des
    # Nachher-Stands beim Hinzufügen der Zeile vom Eintrag. Davor protokolliert,
    # standen dort die alten Stempel, und eine reine Notizänderung konnte neu
    # gekappte Zeiten nennen, die nie gespeichert wurden.
    audit_entry_with_exceptions(
        db, entry, current_user.id, action="update", old_entry=_audit_before,
        break_waiver=break_waiver_active, max_hours=bool(max_hours and max_hours.documented),
    )
    # R1-B2-E2: Misch-Tag — alter und neuer Tag (Datumswechsel) neu klemmen.
    mixed_day_service.reclamp_days(db, affected_user, [_prev_date, entry.date],
                                   changed_by=current_user.id, source="manual")
    drop_obsolete_max_hours_reasons(db, entry.user_id, current_user.tenant_id, [_prev_date, entry.date],
                                    changed_by=current_user.id, source="manual")

    db.commit()
    db.refresh(entry)

    if rest_time_service.presence_key(entry) != _orig_rest_key:
        admin_update_warnings.extend(rest_time_service.rest_time_warnings(
            db, affected_user, entry, exclude_entry_id=entry.id,
        ))

    # Spec 8.3/8.4 (P14, P22): weiche Anwesenheits-Warnungen für die Person —
    # nur für geschlossene Einträge (``affected_user`` ist oben schon geprüft).
    if entry.end_time is not None:
        admin_update_warnings.extend(presence_service.presence_warnings(
            db, affected_user, entry.date,
            break_check_passed=break_error is None, entry=entry,
        ))

    # R2-F-04: alter oder neuer Tag in einem abgeschlossenen Jahr (nur melden).
    _closed_warn = mixed_day_service.closed_year_warning(
        db, current_user.tenant_id, [_prev_date, entry.date])
    if _closed_warn:
        admin_update_warnings.append(_closed_warn)
    response = TimeEntryResponse.model_validate(entry)
    response.warnings = admin_update_warnings
    return response


@router.post("/time-entries/{entry_id}/credit-override", response_model=TimeEntryResponse)
def admin_credit_override(
    entry_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Spec 2026-10-08, 13.3 „Anerkennen": die gesamte gestempelte Zeit des
    Eintrags wird angerechnet — dauerhaft, auch über spätere Neukappungen.
    §3/§4/48 h und Anwesenheit nur als weiche Warnung (P4)."""
    # 13.3 Schritt 1: Eigentümer ungesperrt lesen; unbekannt oder fremder
    # Mandant → 404 VOR jeder Sperre (Spec 16.2 Nr. 8).
    owner_id = db.query(TimeEntry.user_id).filter(
        TimeEntry.id == entry_id,
        TimeEntry.tenant_id == current_user.tenant_id,  # F-026
    ).scalar()
    if owner_id is None:
        raise HTTPException(status_code=404, detail="Zeiteintrag nicht gefunden")
    # P5: Anker VOR der Eintragszeile — dieselbe Reihenfolge wie jede Neukappung.
    owner = lock_user_row(db, current_user.tenant_id, owner_id)
    entry = credit_override_service.load_entry_locked(db, current_user.tenant_id, entry_id)
    # Rückversicherung: zwischen Eigentümer-Lesen und Sperre gelöscht.
    if entry is None:
        raise HTTPException(status_code=404, detail="Zeiteintrag nicht gefunden")
    changed = credit_override_service.apply_credit_override(
        db, entry, changed_by_id=current_user.id, on_request=False,
    )
    db.commit()
    db.refresh(entry)
    response = TimeEntryResponse.model_validate(entry)
    # Idempotent (Schritt 2): ohne Änderung keine erneuten Warnungen.
    response.warnings = (
        credit_override_service.override_warnings(db, owner, entry) if changed else []
    )
    # R3-B3-01: Anerkennen erhöht das Ist — im abgeschlossenen Jahr nur melden (Fix #5).
    _closed_warn = (
        mixed_day_service.closed_year_warning(db, current_user.tenant_id, [entry.date]) if changed else None
    )
    if _closed_warn:
        response.warnings.append(_closed_warn)
    return response


@router.post("/users/{user_id}/time-entries/credit-override", response_model=BulkCreditOverrideResponse)
def admin_bulk_credit_override(
    user_id: str,
    body: BulkCreditOverrideRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Plan 2026-11-21 Task 9 (Spec 7, Teil 2B): mehrere Einträge EINER Person
    in einem Schritt anerkennen (Monatsjournal) — alles oder nichts.

    Dieselben Schritte wie ``admin_credit_override`` je Eintrag, dieselbe
    Prüfreihenfolge wie das Anerkennen beim Speichern einer Arbeitszeit-Änderung
    (``admin_users._assert_entries_of_user``): alle IDs gehören der Person, sonst
    404 VOR jeder Sperre (P5, #120); dann die Ankersperre, danach die
    Eintragszeilen aufsteigend nach ID (gleiche Reihenfolge in jedem Aufruf, kein
    40P01). Scheitert ein Eintrag (offen, automatisch geschlossen, Kollision),
    wird alles zurückgerollt und der Fehler mit dem Datum davor gemeldet."""
    user = _get_user_in_tenant(db, user_id, current_user)
    ids = body.entry_ids
    _assert_entries_of_user(db, user, current_user.tenant_id, ids)
    # P5: Anker VOR den Eintragszeilen; danach den Stand der Person neu lesen
    # (``_get_user_in_tenant`` las ungesperrt, #491 API-2).
    lock_user_row(db, current_user.tenant_id, user.id)
    db.refresh(user)

    recognized, already = [], 0
    for entry_id in sorted(ids, key=str):
        entry = credit_override_service.load_entry_locked(db, current_user.tenant_id, entry_id)
        # Rückversicherung: zwischen Prüfung und Sperre gelöscht.
        if entry is None or entry.user_id != user.id:
            db.rollback()
            raise HTTPException(status_code=404, detail=ENTRY_NOT_FOUND)
        day = entry.date
        try:
            changed = credit_override_service.apply_credit_override(
                db, entry, changed_by_id=current_user.id, on_request=False,
            )
        except HTTPException as exc:
            db.rollback()
            raise HTTPException(
                status_code=exc.status_code, detail=f"{day.strftime('%d.%m.%Y')}: {exc.detail}",
            ) from exc
        if changed:
            recognized.append(entry)
        else:
            already += 1
    db.commit()

    # Spec 13.3 Schritt 6 / P4: weiche Warnungen nach dem Commit, je anerkanntem
    # Eintrag; gleiche Texte (z. B. derselbe Tag) nur einmal, Reihenfolge bleibt.
    warnings: list = []
    for entry in recognized:
        db.refresh(entry)
        for w in credit_override_service.override_warnings(db, user, entry):
            if w not in warnings:
                warnings.append(w)
    # R3-B3-01: wie beim Einzel-Anerkennen — abgeschlossenes Jahr nur melden.
    _closed_warn = mixed_day_service.closed_year_warning(
        db, current_user.tenant_id, [e.date for e in recognized])
    if _closed_warn:
        warnings.append(_closed_warn)
    return BulkCreditOverrideResponse(recognized=len(recognized), already=already, warnings=warnings)


@router.delete("/time-entries/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def admin_delete_time_entry(
    entry_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Admin deletes a time entry with audit logging."""
    # Security-Review 2026-10-26 (P5): Eigentümer ungesperrt lesen — unbekannt
    # oder fremder Mandant → 404 VOR jeder Sperre (Spec 16.2 Nr. 8) —, dann
    # Ankersperre, erst danach die Eintragszeile (wie admin_credit_override).
    owner_id = db.query(TimeEntry.user_id).filter(
        TimeEntry.id == entry_id,
        TimeEntry.tenant_id == current_user.tenant_id,  # F-026
    ).scalar()
    if owner_id is None:
        raise HTTPException(status_code=404, detail="Eintrag nicht gefunden")
    lock_user_row(db, current_user.tenant_id, owner_id)
    # F-026: explicit tenant scope so a guessed UUID from another tenant 404s.
    # F-028/S-M04: lock the row so a concurrent edit/delete can't race between
    # the lookup and the db.delete() below. Mirrors admin_update_time_entry.
    entry = (
        db.query(TimeEntry)
        .filter(
            TimeEntry.id == entry_id,
            TimeEntry.tenant_id == current_user.tenant_id,
        )
        .with_for_update()
        .first()
    )
    if not entry:
        raise HTTPException(status_code=404, detail="Eintrag nicht gefunden")

    _create_audit_log(
        db, entry.id, entry.user_id, current_user.id,
        action="delete", old_entry=entry, source="manual",
        tenant_id=current_user.tenant_id,
    )

    deleted_date = entry.date
    db.delete(entry)
    # R1-B2-E2: Misch-Tag — ohne den Eintrag steht der Abwesenheit wieder der Tag zu.
    owner = db.query(User).filter(User.id == owner_id,
                                  User.tenant_id == current_user.tenant_id).first()  # F-026
    mixed_day_service.reclamp_days(db, owner, [deleted_date], changed_by=current_user.id,
                                   source="manual")
    drop_obsolete_max_hours_reasons(db, owner_id, current_user.tenant_id, [deleted_date],
                                    changed_by=current_user.id, source="manual")
    db.commit()
    # R2-F-04: wie delete_closure — abgeschlossenes Jahr → 200 + {"warning"}.
    _closed_warn = mixed_day_service.closed_year_warning(db, current_user.tenant_id, [deleted_date])
    if _closed_warn:
        return JSONResponse(status_code=200, content={"warning": _closed_warn})
    return None


# ── Audit Log ────────────────────────────────────────────────────────────

@router.get("/audit-log", response_model=List[AuditLogResponse])
def list_audit_log(
    user_id: Optional[str] = Query(None, description="Filter by affected user"),
    month: Optional[str] = Query(None, description="Filter by month (YYYY-MM)"),
    before: Optional[str] = Query(
        None,
        description="Keyset cursor — ISO-8601 timestamp; return entries strictly older than this",
    ),
    before_id: Optional[str] = Query(
        None,
        description="Keyset-Tiebreaker — id der letzten Zeile; nötig, weil created_at "
        "(func.now() = Transaktionszeit) bei Bulk-Inserts mehrfach identisch ist (ADM-12).",
    ),
    changes_only: bool = Query(
        False,
        description="Return only real change actions (create/update/delete), "
        "excluding access/system events such as DSGVO read-access markers (#284).",
    ),
    skip: int = Query(0, ge=0, le=1_000_000),  # Audit 2026-11-07 (S2-2): OFFSET-Überlauf → 422
    limit: int = Query(default=100, ge=1, le=500),  # R3-E2-01: negativ → 422 statt 500
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """
    List audit log entries.

    F-054: Supports two pagination modes — cursor-based (preferred) and
    offset-based (legacy). The audit log grows indefinitely; OFFSET N on
    a table with 100k+ rows forces Postgres to materialise and discard N
    rows on every page load, so the admin UI should switch to the
    ``before`` cursor ASAP. Pass the ``created_at`` of the last row from
    the previous page as ``before`` to fetch the next older page.
    """
    # F-026: explicit tenant scoping on top of RLS — the audit log carries the
    # most sensitive cross-tenant data (old/new note text, user ids).
    query = db.query(TimeEntryAuditLog).filter(
        TimeEntryAuditLog.tenant_id == current_user.tenant_id
    )

    if user_id:
        query = query.filter(TimeEntryAuditLog.user_id == user_id)

    if changes_only:
        # #284: keep the per-employee change log free of access/system events.
        query = query.filter(TimeEntryAuditLog.action.in_(_CHANGE_ACTIONS))

    if month:
        try:
            year, month_num = map(int, month.split('-'))
            query = query.filter(
                date_in_month(TimeEntryAuditLog.created_at, year, month_num),
            )
        except ValueError:
            raise HTTPException(status_code=400, detail="Ungültiges Monatsformat (YYYY-MM erwartet)")

    if before:
        # Keyset pagination: skip OFFSET entirely, use a strict ``<`` on
        # the indexed created_at column.
        try:
            from datetime import datetime as _dt
            before_ts = _dt.fromisoformat(before.replace("Z", "+00:00"))
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Ungültiges 'before' Format (ISO-8601 erwartet)",
            )
        # ADM-12: created_at allein ist KEIN eindeutiger Cursor — func.now() ist die
        # Transaktionszeit, also tragen alle Audit-Rows EINER Transaktion (Bulk-Import,
        # Betriebsferien, Jahresabschluss) denselben Timestamp. Ein striktes `< ts`
        # würde an der Seitengrenze die restliche Gleichstands-Gruppe still verschlucken.
        # Daher Komposit-Keyset (created_at, id) mit stabilem Sekundärsort.
        if before_id:
            query = query.filter(
                or_(
                    TimeEntryAuditLog.created_at < before_ts,
                    and_(
                        TimeEntryAuditLog.created_at == before_ts,
                        TimeEntryAuditLog.id < before_id,
                    ),
                )
            )
        else:
            query = query.filter(TimeEntryAuditLog.created_at < before_ts)
        logs = (
            query.order_by(
                TimeEntryAuditLog.created_at.desc(), TimeEntryAuditLog.id.desc()
            )
            .limit(limit)
            .all()
        )
    else:
        # Legacy offset-based path — kept for backward compatibility with
        # the current frontend. Grows linearly with page index, deprecated
        # once the UI switches to 'before'.
        logs = (
            query.order_by(
                TimeEntryAuditLog.created_at.desc(), TimeEntryAuditLog.id.desc()
            )
            .offset(skip)
            .limit(limit)
            .all()
        )

    # #431 / Art. 5(2) + Art. 9: Admin-Lesezugriff auf das Protokoll einer
    # FREMDEN Person vermerken. Diese Fläche zeigt seit #431 ``old_note``/
    # ``new_note`` an, und die Rückrechnung nach einer Wochenstunden-Änderung
    # schreibt dort je nachgezogener Abwesenheit deutschen Klartext
    # („Krank 8,0 h"). Damit sieht ein Admin hier dieselben Gesundheitsdaten
    # wie über Abwesenheitsliste, Journal und Berichte — die alle
    # protokollieren; nur diese Fläche tat es nicht.
    #
    # ⚠️ ANDERS als absences.py (Vorbild): dort wird JEDER gezielte Zugriff
    # vermerkt, weil die Spur am Zugriff hängt und ``Absence`` eine andere
    # Tabelle als das eigene Protokoll ist — kein Feedback-Loop. Hier läuft
    # die Vermerk-Zeile in ``time_entry_audit_logs`` ein, also GENAU in die
    # Tabelle, die dieser Endpoint selbst auflistet: ein Vermerk pro Aufruf
    # (jeder Seitenaufruf, MA-/Monatswechsel, "Mehr laden") würde beim
    # nächsten Aufruf oben in derselben Liste stehen und echte Änderungen
    # Richtung Seitenlimit verdrängen (Fund Fix-Welle 4 #2). Der Zweck des
    # Vermerks ist der Nachweis „wer hat wann fremde GESUNDHEITSDATEN
    # eingesehen" — ein Aufruf ohne sensiblen Inhalt in der Antwort ist kein
    # solcher Zugriff. Deshalb wird NUR geschrieben, wenn ``sensitive`` True
    # ist (action ist dann immer ``health_data_read``, nie ``audit_log_read``
    # — der zweite Marker existiert nur für ältere, vor diesem Fix
    # geschriebene Zeilen). NICHT „konsistent zu absences.py" zurückbauen.
    if user_id and str(user_id) != str(current_user.id):
        sensitive = any(_audit_note_is_health_sensitive(log) for log in logs)
        if sensitive:
            db.add(TimeEntryAuditLog(
                time_entry_id=None,
                user_id=user_id,
                changed_by=current_user.id,
                action="health_data_read",
                new_note="Admin-Lesezugriff auf fremdes Änderungsprotokoll inkl. Gesundheitsdaten",
                source="dsgvo",
                tenant_id=current_user.tenant_id,
            ))
            db.commit()

    return _enrich_audit_responses(logs, db)


@router.get("/audit/verify-integrity")
def verify_audit_integrity(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """#121/#537: Tamper-Evidence-Check aller Audit-Rows des Tenants (nur lesend).

    Prueft je Zeile die Pruefsumme (v2-Altbestand gegen die festen Verweise aus
    Migration 076, v3 inkl. ``created_at`` und Rohstempel), die Kettenglieder,
    Luecken in der Kette (eine geloeschte Zeile ohne Vermerk) und das gesiegelte
    Kettenende. Eine ungehashte Zeile, die juenger ist als die erste gehashte,
    gilt als manipuliert (A2-2). Altbestand ohne Hash (``legacy_unhashed``) und
    Altbestand eines vor 076 geloeschten Eintrags (``legacy_entry_deleted``)
    werden getrennt gezaehlt und brechen ``intact`` nicht.
    """
    from app.services import audit_chain_service

    # F-026: explizit auf den Tenant gescoped (im Service, zusaetzlich zu RLS).
    return audit_chain_service.verify_tenant(db, current_user.tenant_id)


@router.post("/audit/verify-integrity")
def check_audit_integrity(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """#537 (A2-12): Pruefung auf Knopfdruck (Karte im Aenderungsprotokoll) —
    versiegelt erst die neuen Zeilen, prueft dann und legt das Ergebnis als
    „letzte Pruefung" ab. Abweichungen landen wie beim taeglichen Lauf in den
    Konto-Vorgaengen und in der Fehlerueberwachung."""
    from app.services import audit_chain_service

    result = audit_chain_service.check_tenant(
        db, current_user.tenant_id, actor=f"user:{current_user.id}", record_failure=True,
    )
    result["last_check"] = audit_chain_service.read_last_check(db, current_user.tenant_id)
    return result


class AuditReanchorRequest(BaseModel):
    reason: str = Field(..., min_length=10, max_length=300)


@router.post("/audit/reanchor")
def reanchor_audit_chain(
    body: AuditReanchorRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """#537 (Review-Runde): Kettenende neu setzen, nachdem die Pruefung ein
    fehlendes oder ungueltiges Kettenende gemeldet hat. Bis dahin sind
    Versiegeln und Loeschen von Protokollzeilen gesperrt. Das Neusetzen
    hinterlaesst eine gehashte Vermerk-Zeile mit Grund und einen
    Konto-Vorgang; 400, wenn das Kettenende stimmt."""
    from app.services import audit_chain_service

    reason = body.reason.strip()
    if len(reason) < 10:
        raise HTTPException(status_code=422, detail="Bitte einen Grund mit mindestens 10 Zeichen angeben.")
    try:
        result = audit_chain_service.reanchor_chain(
            db, current_user.tenant_id, changed_by=current_user.id, reason=reason,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    result["last_check"] = audit_chain_service.read_last_check(db, current_user.tenant_id)
    return result


@router.get("/audit/legacy-key-candidates")
def audit_legacy_key_candidates(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """#595: Altzeilen (v2), die nach einem Schluesselwechsel anerkannt werden
    koennen — Anzahl und Zeitraum (nur lesend)."""
    from app.services import audit_chain_service

    rows = audit_chain_service.legacy_key_candidates(db, current_user.tenant_id)
    stamps = [r.created_at for r in rows if r.created_at is not None]
    return {
        "count": len(rows),
        "oldest": min(stamps).isoformat() if stamps else None,
        "newest": max(stamps).isoformat() if stamps else None,
    }


class AuditAcceptLegacyKeyRequest(BaseModel):
    reason: str = Field(..., max_length=300)
    # EXT-01-Muster: Passwort der HANDELNDEN Verwaltung, nie in Antwort/Log.
    current_password: Optional[str] = Field(None, exclude=True)


@router.post("/audit/accept-legacy-key")
def accept_audit_legacy_key(
    body: AuditAcceptLegacyKeyRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """#595: Altzeilen nach einem Schluesselwechsel (Serverumzug mit neuem
    ``SECRET_KEY``) bewusst anerkennen. Verlangt einen Grund und die
    Passwort-Rueckfrage; hinterlaesst eine gehashte Vermerk-Zeile mit den
    Fingerabdruecken und einen Konto-Vorgang. 400, wenn es nichts anzuerkennen
    gibt."""
    from app.routers.admin_users import _require_admin_stepup
    from app.services import audit_chain_service

    reason = body.reason.strip()
    if len(reason) < 10:
        raise HTTPException(status_code=422, detail="Bitte einen Grund mit mindestens 10 Zeichen angeben.")
    _require_admin_stepup(db, request, current_user, body.current_password,
                          purpose="audit_accept_legacy_key")
    try:
        result = audit_chain_service.accept_legacy_key_rows(
            db, current_user.tenant_id, changed_by=current_user.id, reason=reason,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except audit_chain_service.AuditChainBroken:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Das Kettenende fehlt oder stimmt nicht. Bitte zuerst das Kettenende neu setzen.",
        )
    result["last_check"] = audit_chain_service.read_last_check(db, current_user.tenant_id)
    return result


@router.get("/audit/integrity-status")
def audit_integrity_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """#537 (A2-12): Ergebnis der letzten Pruefung (taeglich oder per Knopf)."""
    from app.services import audit_chain_service

    return {"last_check": audit_chain_service.read_last_check(db, current_user.tenant_id)}
