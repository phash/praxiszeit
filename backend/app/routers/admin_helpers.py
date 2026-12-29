"""Shared helpers used by the router layer (admin sub-routers + Buchungspfade)."""

from fastapi import HTTPException, status
from pydantic import BaseModel
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session
from app.models import User, UserRole, ChangeRequest, TimeEntry, TimeEntryAuditLog, WorkingHoursChange, AbsenceReason
from app.models.vacation_request import VacationRequest
from app.schemas.change_request import ChangeRequestResponse
from app.schemas.time_entry_audit_log import AuditLogResponse
from app.schemas.vacation_request import VacationRequestResponse
from app.services.calculation_service import request_day_count
from app.services import calculation_service, work_window_service


# ── Anker-Sperre auf Benutzerzeilen ──────────────────────────────────────────
#
# DIE EINE REGEL (Audit 2026-07-31, Restklasse Kreuz-Sperren):
#
#   Jede Sperre auf einer ``users``-Zeile, die als ANKER dient (also nur
#   serialisieren, nicht die Zeile selbst ändern soll), läuft über
#   ``lock_user_rows`` / ``lock_user_row`` und ist damit ``FOR NO KEY UPDATE``.
#   Ein nacktes ``db.query(User)…with_for_update()`` gehört NICHT mehr in einen
#   Router — ``tests/test_concurrency.py::test_no_router_locks_user_rows_directly``
#   hält das fest.
#
# WARUM NICHT ``FOR UPDATE``:
#   Jede Zeile mit einem Fremdschlüssel auf ``users`` (``absences.user_id``,
#   ``time_entries.user_id``, ``company_closures.created_by`` und vor allem
#   ``time_entry_audit_logs.user_id``/``changed_by``) nimmt beim INSERT über den
#   RI-Trigger ein ``FOR KEY SHARE`` auf der referenzierten Benutzerzeile —
#   implizit, bis zum Commit gehalten, und in einer Reihenfolge, die wir NICHT
#   bestimmen können (mehrere Fremdschlüssel je Zeile, Trigger-Reihenfolge,
#   Flush-Reihenfolge der Session). Gemessene Konfliktmatrix (Postgres 18,
#   eigene Messung gegen die Projekt-DB):
#
#     gehalten \ angefordert   KEY SHARE  SHARE     NO KEY UPDATE  UPDATE
#     FOR KEY SHARE            frei       frei      frei           KONFLIKT
#     FOR SHARE                frei       frei      KONFLIKT       KONFLIKT
#     FOR NO KEY UPDATE        frei       KONFLIKT  KONFLIKT       KONFLIKT
#     FOR UPDATE               KONFLIKT   KONFLIKT  KONFLIKT       KONFLIKT
#
#   Mit ``FOR UPDATE`` (Zeile 4, Spalte 1) wird also JEDER dieser impliziten
#   FK-Sperrversuche zu einer möglichen Wartekante gegen einen Anker — und
#   damit zur Ecke eines Sperr-Zyklus. Zwei real reproduzierte Fälle:
#
#     (1) ``create_absence`` hält die MA-Zeile und schreibt eine Audit-Zeile mit
#         ``changed_by = handelnder Admin`` → ``KEY SHARE`` auf einer ZWEITEN
#         Benutzerzeile. Die Betriebsferien halten die Admin-Zeile (sortiert
#         zuerst) und wollen die MA-Zeile → Zyklus.
#     (2) ``admin_time_entries`` hält die ZEITEINTRAGS-Zeile und will
#         ``KEY SHARE`` auf der Benutzerzeile; die Betriebsferien halten die
#         Benutzerzeile und wollen den Zeiteintrag → Zyklus über nur EINE
#         Benutzerzeile. (Befund vor Spec 2026-10-08; seit P5 sperrt
#         ``admin_time_entries`` zuerst die Benutzerzeile.)
#
#   ``FOR NO KEY UPDATE`` (Zeile 3) entfernt genau diese Kante (Spalte 1 =
#   frei) und behält alles, wofür der Anker da ist: er schließt sich weiterhin
#   gegen sich selbst aus (Spalte 3) sowie gegen ``FOR SHARE``/``FOR UPDATE``
#   und gegen jedes echte ``UPDATE users`` — alle Buchungspfade serialisieren
#   also unverändert pro Mitarbeiterin. Aufgegeben wird nur die INZIDENTELLE
#   Nebenwirkung, auch fremde, nicht geankerte Kind-INSERTs zu blockieren; die
#   war nie eine Zusicherung, sondern die Ursache der Zyklen.
#
# WARUM NICHT „beide Zeilen sperren" (Ziel + Handelnder, sortiert):
#   Das schließt den Zyklus nur, wenn BEIDE Beteiligten ankern. Zeilen mit
#   Benutzer-Fremdschlüsseln entstehen aber an ~30 Stellen, darunter reine
#   Lese-/Protokollpfade ohne jeden Anker (``reports.py``-Exportvermerke,
#   ``journal.py``, ``me.py``, ``auth.py``, ``superadmin.py``,
#   ``admin_users.py``, XLS-Import) und der Fehler-Middleware-Pfad, der gar
#   keine ``FOR UPDATE``-Sperre auf Benutzerzeilen nehmen darf. Mehrere davon
#   schreiben ZWEI Benutzer-Fremdschlüssel in EINEM INSERT, dessen interne
#   Sperrreihenfolge nicht steuerbar ist. Zusätzlich würde das Mitsperren der
#   Admin-Zeile jede Buchung desselben Admins für VERSCHIEDENE Mitarbeiter
#   gegeneinander serialisieren (die Admin-Zeile wird zum Flaschenhals).
#
# Die projektweite Reihenfolge „Benutzerzeile zuerst, dann die abhängige Zeile"
# bleibt unverändert gültig und ist weiterhin einzuhalten — sie regelt die
# EXPLIZITEN Sperren. ``FOR NO KEY UPDATE`` macht zusätzlich die IMPLIZITEN,
# nicht sortierbaren FK-Sperren harmlos.


def lock_user_rows(db: Session, tenant_id, user_ids) -> list:
    """Anker-Sperre auf mehreren Benutzerzeilen — sortiert, in EINER Anweisung.

    Sortiert nach ``User.id``, damit zwei gleichzeitige Vorgänge die Sperren in
    identischer Reihenfolge erwerben und sich nicht über Kreuz verklemmen.
    ``FOR NO KEY UPDATE`` statt ``FOR UPDATE`` — Begründung siehe oben.

    F-026: der Lock-Read wird zusätzlich am Mandanten gefiltert.
    Gibt die gesperrten Zeilen zurück (leer, wenn keine passt).
    """
    ids = sorted({uid for uid in user_ids if uid is not None}, key=str)
    if not ids:
        return []
    return (
        db.query(User)
        .filter(User.id.in_(ids), User.tenant_id == tenant_id)
        .order_by(User.id)
        .with_for_update(key_share=True)
        .all()
    )


def lock_user_row(db: Session, tenant_id, user_id):
    """Anker-Sperre auf EINER Benutzerzeile (siehe ``lock_user_rows``).

    Gibt die gesperrte Zeile zurück oder ``None`` (unbekannt / fremder Mandant).
    """
    rows = lock_user_rows(db, tenant_id, [user_id])
    return rows[0] if rows else None


def lock_active_admins_and_user(db: Session, tenant_id, user_id) -> list:
    """#491 API-2 (Nachzug): Admin-Menge UND Zielzeile in EINER sortierten Sperre.

    Grundlage der Regel „der letzte aktive Admin bleibt aktiv" (#489) fuer den
    Rollenwechsel (``admin_users.update_user``) und das Deaktivieren
    (``admin_users._lock_admins_and_reload``, Gesamtreview B3): beide brauchen
    die Admin-Menge (Letzter-Admin-Regel) und die Zielzeile (Stand nach der
    Sperre lesen). Zwei Anweisungen nacheinander — erst die Admin-Menge, dann die
    Zielzeile — verklemmen sich mit jeder sortierten Mehrzeilen-Sperre
    (``lock_user_rows``, z. B. Betriebsferien-Buchung), sobald die Ziel-ID vor
    einer Admin-ID liegt: jene haelt das Ziel und wartet auf den Admin, diese
    haelt den Admin und wartet auf das Ziel (``DeadlockDetected``, belegt in
    ``test_concurrency.py``). In EINER Anweisung mit ``ORDER BY id`` werden
    alle Zeilen in derselben globalen Reihenfolge gesperrt wie dort.

    READ COMMITTED: die Bedingung wird nach dem Warten an der neuesten Version
    neu geprueft — ein inzwischen herabgestufter Admin faellt heraus, die
    Zielzeile bleibt (``id``-Treffer) immer drin und kommt mit ihrem neuesten
    Stand zurueck.

    Gibt die IDs der AKTIVEN ADMINS unter den gesperrten Zeilen zurueck
    (sortiert; die Zielzeile nur, wenn sie selbst aktiver Admin ist).
    """
    rows = (
        db.query(User.id, User.role, User.is_active)
        .filter(
            User.tenant_id == tenant_id,  # F-026
            or_(
                and_(User.role == UserRole.ADMIN, User.is_active == True),  # noqa: E712
                User.id == user_id,
            ),
        )
        .order_by(User.id)
        .with_for_update(key_share=True)
        .all()
    )
    return [r.id for r in rows if r.role == UserRole.ADMIN and r.is_active]


def _get_field(entry, field: str):
    """Get a field from either an ORM object or a dict."""
    return getattr(entry, field, None) if hasattr(entry, field) else entry.get(field)


def _create_audit_log(
    db: Session,
    time_entry_id,
    user_id,
    changed_by,
    action: str,
    old_entry=None,
    new_entry=None,
    source: str = "manual",
    change_request_id=None,
    tenant_id=None,
):
    """Create an audit log entry for a time entry change."""
    log = TimeEntryAuditLog(
        time_entry_id=time_entry_id,
        user_id=user_id,
        changed_by=changed_by,
        action=action,
        source=source,
        change_request_id=change_request_id,
        tenant_id=tenant_id,
    )
    if old_entry:
        log.old_date = _get_field(old_entry, 'date')
        log.old_start_time = _get_field(old_entry, 'start_time')
        log.old_end_time = _get_field(old_entry, 'end_time')
        log.old_break_minutes = _get_field(old_entry, 'break_minutes')
        log.old_note = _get_field(old_entry, 'note')
    if new_entry:
        log.new_date = _get_field(new_entry, 'date')
        log.new_start_time = _get_field(new_entry, 'start_time')
        log.new_end_time = _get_field(new_entry, 'end_time')
        log.new_break_minutes = _get_field(new_entry, 'break_minutes')
        log.new_note = _get_field(new_entry, 'note')
    db.add(log)
    return log


# Audit 2026-07-31 (U1) / Gesamtreview 1.20 B5: eine Buchung, die an keinem Tag
# bucht (alle Zieltage ohne Tagessoll), ist ein Fehler — keine Erfolgsantwort
# ohne Inhalt. EIN Wortlaut für Direktbuchung (``absences.create_absence``) und
# Antrags-Genehmigung (``admin_vacations.review_vacation_request``); zitiert im
# Admin-Handbuch (Doku-Gate check-doc-sync.sh).
ZERO_HOURS_ABSENCE_DETAIL = (
    "Für {days} sind 0 Stunden geplant — an einem Tag ohne geplante Arbeitszeit kann keine Abwesenheit gebucht werden."
)


def zero_hours_absence_detail(dates) -> str:
    """Fehlertext für eine Buchung ohne buchbaren Tag (die ersten fünf Tage)."""
    return ZERO_HOURS_ABSENCE_DETAIL.format(
        days=", ".join(d.strftime("%d.%m.%Y") for d in list(dates)[:5])
    )


# Ultrareview 1.20 (Fund 3): EIN Wortlaut und EIN Ablauf für die Urlaubsbudget-
# Vorprüfung — Direktbuchung (``absences.create_absence``), Antrag anlegen/bearbeiten
# (``vacation_requests``), Antrags-Genehmigung (``admin_vacations.
# review_vacation_request``) und Änderungsantrag (``admin_change_requests``).
VACATION_BUDGET_DETAIL = (
    "Nicht genügend Urlaubstage für {year} ({remaining:.1f} Tage verfügbar), benötigt {needed:.1f}: {days}"
)
_MAX_NAMED_DAYS = 10


def vacation_budget_detail(year: int, remaining: float, costs: dict) -> str:
    """Fehlertext mit den Tagen, die in diesem Jahr Urlaub kosten (``costs`` je Tag)."""
    days = sorted(d for d, cost in costs.items() if d.year == year and cost > 0)
    named = ", ".join(d.strftime("%d.%m.") for d in days[:_MAX_NAMED_DAYS])
    if len(days) > _MAX_NAMED_DAYS:
        named += f" und {len(days) - _MAX_NAMED_DAYS} weitere"
    return VACATION_BUDGET_DETAIL.format(
        year=year, remaining=remaining, needed=sum(costs[d] for d in days), days=named)


def ensure_vacation_costs(db: Session, user: User, costs: dict, freed_by_year=None, wh_changes=None) -> None:
    """400, wenn diese Tageskosten in einem Kalenderjahr die Grenze übersteigen
    (``calculation_service.vacation_budget_shortfall``, nur Jahre mit Kosten > 0,
    Gesamtreview 1.20 B5). ``freed_by_year``: Tage, die derselbe Antrag je Jahr frei
    macht (Verschieben einer Abwesenheit, #627)."""
    by_year = calculation_service.sum_by_year(costs)
    for year, freed in (freed_by_year or {}).items():
        by_year[year] = by_year.get(year, 0) - freed
    shortfall = calculation_service.vacation_budget_shortfall(db, user, by_year, wh_changes=wh_changes)
    if shortfall:
        year, remaining = shortfall
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=vacation_budget_detail(year, remaining, costs),
        )


def ensure_vacation_budget(
    db: Session,
    user: User,
    dates,
    half_day: bool,
    wh_changes=None,
    year_cache=None,
) -> None:
    """:func:`ensure_vacation_costs` für einen Zeitraum — Kosten je Tag über
    ``calculation_service.vacation_day_costs``."""
    costs = calculation_service.vacation_day_costs(
        db, user, dates, half_day, wh_changes=wh_changes, year_cache=year_cache,
    )
    ensure_vacation_costs(db, user, costs, wh_changes=wh_changes)


def _enrich_cr_response(cr: ChangeRequest, db: Session) -> ChangeRequestResponse:
    """Add user names to the change request response (single item)."""
    return _enrich_cr_responses([cr], db)[0]


def _enrich_cr_responses(crs: list, db: Session) -> list[ChangeRequestResponse]:
    """Add user names to change request responses (batch, single query)."""
    if not crs:
        return []
    user_ids = set()
    for cr in crs:
        user_ids.add(cr.user_id)
        if cr.reviewed_by:
            user_ids.add(cr.reviewed_by)
    user_ids.discard(None)
    # F-026: scope referenced users (incl. reviewed_by) to the tenants of the
    # requests they belong to — sonst könnte ein reviewed_by/user_id aus einem
    # fremden Tenant durchsickern. Mirrors _enrich_vr_responses.
    tenant_ids = {cr.tenant_id for cr in crs}
    users = (
        db.query(User)
        .filter(User.id.in_(user_ids), User.tenant_id.in_(tenant_ids))
        .all()
        if user_ids
        else []
    )
    user_map = {u.id: u for u in users}
    # Spec 2026-10-08 P3/P21: aktueller Zustand der Zieleinträge — EIN Query, F-026.
    entry_ids = {cr.time_entry_id for cr in crs if cr.time_entry_id}
    entries = {
        e.id: e for e in db.query(TimeEntry).filter(
            TimeEntry.id.in_(entry_ids), TimeEntry.tenant_id.in_(tenant_ids),
        ).all()
    } if entry_ids else {}
    # antrag-18: Namen der beantragten Abwesenheitsgründe — EIN Query, F-026.
    reason_ids = {cr.proposed_reason_id for cr in crs if cr.proposed_reason_id}
    reason_names = {
        r.id: r.name for r in db.query(AbsenceReason).filter(
            AbsenceReason.id.in_(reason_ids), AbsenceReason.tenant_id.in_(tenant_ids),
        ).all()
    } if reason_ids else {}

    results = []
    for cr in crs:
        response = ChangeRequestResponse.model_validate(cr)
        if cr.proposed_reason_id:
            response.proposed_reason_label = reason_names.get(cr.proposed_reason_id)
        target = entries.get(cr.time_entry_id)
        # Security-Review 2026-10-26: nur ein Eintrag der antragstellenden
        # Person — ein Altbestand-CREATE mit fremder ``time_entry_id`` darf
        # keine Zeiten eines Kollegen ausliefern.
        if target is not None and target.user_id != cr.user_id:
            target = None
        if target is not None:
            response.entry_credit_override = bool(target.credit_override)
            response.entry_auto_closed = bool(target.auto_closed)
            response.entry_not_credited_minutes = work_window_service.not_credited_minutes(target)
            # Gesamtreview PR2 (Fund 2): gestempelte Spanne wie beim Anerkennen
            # (13.3 Schritt 3); 23:59 des Auto-Close ist kein Stempel (P18).
            response.entry_raw_start_time = target.raw_start_time or target.start_time
            response.entry_raw_end_time = (
                None if target.auto_closed else (target.raw_end_time or target.end_time)
            )
            # Gesamtreview 1.20 (B2): aktuelles wirksames Ende und aktueller
            # angerechneter Beginn — Echo-Regel der Genehmigung
            # (``request_end_for_approval``/``request_start_for_approval``,
            # ``end_is_correction``, ``unclamp_input``).
            response.entry_end_time = target.end_time
            response.entry_start_time = target.start_time
        user = user_map.get(cr.user_id)
        if user:
            response.user_first_name = user.first_name
            response.user_last_name = user.last_name
        if cr.reviewed_by:
            reviewer = user_map.get(cr.reviewed_by)
            if reviewer:
                response.reviewer_first_name = reviewer.first_name
                response.reviewer_last_name = reviewer.last_name
        results.append(response)
    return results


def _enrich_vr_response(vr: VacationRequest, db: Session) -> VacationRequestResponse:
    """Add user names + workdays to a vacation request response (single item)."""
    return _enrich_vr_responses([vr], db)[0]


def _enrich_vr_responses(vrs: list, db: Session) -> list[VacationRequestResponse]:
    """#219: single shared enricher for vacation requests (was duplicated in
    admin_vacations._enrich_vr_responses + vacation_requests._enrich, the latter
    doing 3 DB queries PER item). Batch: one user query for the whole list."""
    if not vrs:
        return []
    user_ids = set()
    for vr in vrs:
        user_ids.add(vr.user_id)
        if vr.reviewed_by:
            user_ids.add(vr.reviewed_by)
        if vr.last_modified_by:
            user_ids.add(vr.last_modified_by)
    user_ids.discard(None)
    # F-026: scope referenced users to the tenants of the requests they belong to.
    tenant_ids = {vr.tenant_id for vr in vrs}
    users = (
        db.query(User)
        .filter(User.id.in_(user_ids), User.tenant_id.in_(tenant_ids))
        .all()
        if user_ids
        else []
    )
    user_map = {u.id: u for u in users}

    # #496: Vertrags-Historie der ANTRAGSTELLENDEN einmal fuer die ganze Liste
    # laden (die Tage-Zaehlung loest den Tagesplan je Datum auf, #431) — sonst
    # eine Abfrage je Tag und Antrag. F-026: tenant-gefiltert wie oben.
    requester_ids = {vr.user_id for vr in vrs}
    wh_by_user: dict = {}
    for change in (
        db.query(WorkingHoursChange)
        .filter(
            WorkingHoursChange.user_id.in_(requester_ids),
            WorkingHoursChange.tenant_id.in_(tenant_ids),
        )
        .order_by(WorkingHoursChange.effective_from)
        .all()
    ):
        wh_by_user.setdefault(change.user_id, []).append(change)
    year_cache: dict = {}

    results = []
    for vr in vrs:
        resp = VacationRequestResponse.model_validate(vr)
        user = user_map.get(vr.user_id)
        if user:
            resp.user_first_name = user.first_name
            resp.user_last_name = user.last_name
        if vr.reviewed_by:
            reviewer = user_map.get(vr.reviewed_by)
            if reviewer:
                resp.reviewer_first_name = reviewer.first_name
                resp.reviewer_last_name = reviewer.last_name
        if vr.last_modified_by:
            modifier = user_map.get(vr.last_modified_by)
            if modifier:
                resp.last_modifier_first_name = modifier.first_name
                resp.last_modifier_last_name = modifier.last_name
        # #496: dieselbe Regel wie Genehmigung + Budget-Vorpruefung (Tagesplan je
        # Datum, Halbtag 0,5, freie/halbe Sondertage) — vorher stumpf Mo–Fr, die
        # Admin sah bei einer 4-Tage-Kraft „5 Tage", gebucht wurden 4.
        if user:
            end = vr.end_date if vr.end_date else vr.date
            resp.days = float(request_day_count(
                db, user, vr.date, end, bool(vr.half_day),
                wh_changes=[c for c in wh_by_user.get(user.id, []) if c.tenant_id == user.tenant_id],
                year_cache=year_cache,
            ))
        results.append(resp)
    return results


def _enrich_audit_response(log: TimeEntryAuditLog, db: Session) -> AuditLogResponse:
    """Add user names to the audit log response (single item)."""
    return _enrich_audit_responses([log], db)[0]


def _enrich_audit_responses(logs: list, db: Session) -> list[AuditLogResponse]:
    """Add user names to audit log responses (batch, single query)."""
    if not logs:
        return []
    user_ids = set()
    for log in logs:
        user_ids.add(log.user_id)
        if log.changed_by:
            user_ids.add(log.changed_by)
    user_ids.discard(None)
    # F-026: scope referenced users (incl. changed_by) to the tenants of the
    # audit rows they belong to — sonst könnte ein changed_by/user_id aus einem
    # fremden Tenant durchsickern. Mirrors _enrich_vr_responses.
    tenant_ids = {log.tenant_id for log in logs}
    users = (
        db.query(User)
        .filter(User.id.in_(user_ids), User.tenant_id.in_(tenant_ids))
        .all()
        if user_ids
        else []
    )
    user_map = {u.id: u for u in users}

    results = []
    for log in logs:
        response = AuditLogResponse.model_validate(log)
        user = user_map.get(log.user_id)
        if user:
            response.user_first_name = user.first_name
            response.user_last_name = user.last_name
        changer = user_map.get(log.changed_by)
        if changer:
            response.changed_by_first_name = changer.first_name
            response.changed_by_last_name = changer.last_name
        results.append(response)
    return results


class SettingUpdate(BaseModel):
    value: str
