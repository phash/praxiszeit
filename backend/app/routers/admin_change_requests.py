"""Admin sub-router: Change Request Management."""

from dataclasses import dataclass, field
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import Callable, List, Optional
from datetime import datetime, timezone, date, time, timedelta
from decimal import Decimal
import logging
from app.core.hours_format import format_hours_hm
from app.schemas.validators import PlausibleDate  # Audit 2026-12 (R1-E2-03)
from app.services.timezone_service import LOCAL_TZ
from app.database import get_db
from app.models import User, TimeEntry, ChangeRequest, ChangeRequestStatus, ChangeRequestType, Absence, AbsenceType, AbsenceReason, PublicHoliday
from app.middleware.auth import require_admin
from app.schemas.change_request import (
    ChangeRequestResponse,
    ChangeRequestReview,
    ChangeRequestBulkReview,
    ChangeRequestBulkReviewItemResult,
    ChangeRequestBulkReviewResult,
)
from app.schemas.time_entry import TimeEntryResponse
from app.routers.admin_helpers import (
    _create_audit_log, _enrich_cr_response, _enrich_cr_responses, ensure_vacation_costs, lock_user_row,
)
from app.routers.admin_users import _tenant_has_other_active_admin, self_approval_forbidden
from app.routers.absences import CLOSURE_ABSENCE_DELETE_DETAIL
from app.routers.time_entries import (
    _calculate_daily_net_hours, _calculate_weekly_net_hours,
    MAX_DAILY_HOURS_HARD, MAX_NIGHT_WORKER_DAILY_WARN, MAX_WEEKLY_HOURS_WARN,
    _assert_within_employment_window,
)
from app.services.break_validation_service import (
    validate_daily_break, is_break_exception_allowed, BREAK_EXCEPTION_DISABLED_HINT,
)
from app.services.arbzg_utils import (
    MAX_HOURS_SOURCE, MaxHoursCheck, checked_max_hours_reason, drop_obsolete_max_hours_reasons, enforce_max_hours,
    is_night_work, max_hours_warning,
)
from app.services.calculation_service import (
    get_schedule_for_date, get_daily_target_for_date, get_vacation_account,
    counts_vacation_by_day_only, child_sick_cap, child_sick_days_used, half_special_day_weight,
    f1_clamp_for_day, user_wh_changes, vacation_day_contribution, _within_employment_window,
)
from app.services import (
    credit_override_service, presence_service, special_days_service,
    work_window_service,
)
from app.services.closure_split_service import rebook_freed_closure_days, resplit_after_budget_change
from app.services.export_service import ABSENCE_TYPE_LABELS_DE
from app.models.time_entry_audit_log import TimeEntryAuditLog
from app.services import entry_guard_service, mixed_day_service, rest_time_service
from app.routers import time_entries as _te

OWN_WAIVER_SELF_APPROVAL_DETAIL = "Eigene Pflicht-Pause-Ausnahmen dürfen nicht selbst genehmigt werden."
OWN_WAIVER_SOLE_ADMIN_HINT = (
    "Ohne weiteren aktiven Admin lässt sich dieser Antrag nur ablehnen; der Tag "
    "bleibt ohne anerkannte Ausnahme und erscheint in der Auswertung "
    "„Höchstarbeitszeit und Pausenausnahmen“ unter „Pause zu kurz“."
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])

# Spec 2026-10-08 P21 / 13.3: Anerkennen bei der Genehmigung („Genehmigen und
# anerkennen") nur an Änderungsanträgen zu einem bestehenden Zeiteintrag.
GRANT_ONLY_UPDATE_DETAIL = (
    "Anerkennen ist nur bei einem Änderungsantrag zu einem bestehenden Zeiteintrag möglich."
)


# #585: die Regel lebt jetzt in calculation_service (auch die Anzeige
# „Beantragt (offen)" auf der Seite Abwesenheiten zählt damit).
_vacation_day_contribution = vacation_day_contribution


def _type_label(absence: Absence) -> str:
    """Deutsche Art — die Texte sieht über die Vorschau (#628) auch die beantragende Person."""
    return ABSENCE_TYPE_LABELS_DE.get(absence.type.value, absence.type.value)


def _assert_absence_date_bookable(db, tenant_id, target_date) -> None:
    """Audit 2026-07-31: gesetzlicher Feiertag → keine Abwesenheit an ``target_date``.

    Die Regel stammt aus dem Release-Review 1.16.0 und lebte bis dahin nur im
    CREATE-Zweig von :func:`review_change_request`. Der UPDATE-Zweig verschob das
    Datum einer bestehenden Abwesenheit voellig ungeprueft — ein Mitarbeiter
    konnte seine Krankmeldung per Aenderungsantrag auf den 25.12. legen lassen.
    Ein Feiertag traegt bereits 0 Soll; eine Abwesenheit darauf kostet je nach Typ
    einen Urlaubstag fuer einen ohnehin freien Tag bzw. verfaelscht die
    Abwesenheitstage in Reports und §16-Exporten.

    Bewusst als GEMEINSAMER Helper und nicht als zweite Kopie: die Regel existiert
    ohnehin schon in vier Fassungen (Direktbuchung ``absences.create_absence``,
    Antrags-Genehmigung ``admin_vacations.review_vacation_request``,
    Betriebsferien ``company_closures._get_workdays`` und hier). Beide Zweige
    dieses Endpunkts teilen sich jetzt EINE — der Wortlaut der Fehlermeldung
    bleibt exakt der des CREATE-Zweigs, dessen Verhalten damit unveraendert ist.

    **Wochenenden sind hier bewusst NICHT gesperrt** — anders als in der
    Direktbuchung, die ueber ``weekday() < 5`` filtert. Das ist die im
    CREATE-Zweig getroffene und hier uebernommene Entscheidung: Praxen mit
    Samstagsdienst buchen dort reale Abwesenheiten, und ein CR bucht immer genau
    EINEN vom Menschen benannten Tag (kein Bereich, aus dem stillschweigend Tage
    herausfallen koennten). Wuerde nur der UPDATE-Zweig Wochenenden sperren,
    widerspraechen sich die beiden Zweige DESSELBEN Endpunkts — genau die fuenfte
    Variante, die dieser Helper verhindert. Die Ist-Gutschrift eines Wochenendtags
    ist seit Fund K ohnehin 0 (``calculation_service.credit_day_weight``).
    """
    if target_date is None:
        return
    holiday = db.query(PublicHoliday).filter(
        PublicHoliday.date == target_date,
        PublicHoliday.tenant_id == tenant_id,  # F-026
    ).first()
    if holiday:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"{target_date.strftime('%d.%m.%Y')} ist ein Feiertag "
                f"({holiday.name}) — dort kann keine Abwesenheit gebucht werden."
            ),
        )


def _delete_day_time_entries(db, user_id, tenant_id, target_date, changed_by, cr_id):
    """Fix #3: delete all time entries of a user on a given day (with audit),
    mirroring create_absence — an absence and a time entry on the same day must
    not both count toward Ist. Tenant-scoped (F-026)."""
    if target_date is None:
        return
    entries = db.query(TimeEntry).filter(
        TimeEntry.user_id == user_id,
        TimeEntry.tenant_id == tenant_id,
        TimeEntry.date == target_date,
    ).all()
    for te in entries:
        _create_audit_log(
            db, te.id, user_id, changed_by,
            action="delete", old_entry=te,
            source="change_request", change_request_id=cr_id,
            tenant_id=tenant_id,
        )
        db.delete(te)


@router.get("/change-requests/pending-count")
def get_pending_change_request_count(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Return count of pending change requests for admin badge."""
    # F-026: explicit tenant filter (RLS is the second line of defense).
    count = db.query(ChangeRequest).filter(
        ChangeRequest.status == ChangeRequestStatus.PENDING,
        ChangeRequest.tenant_id == current_user.tenant_id,
    ).count()
    return {"count": count}


@router.get("/change-requests", response_model=List[ChangeRequestResponse])
def list_all_change_requests(
    request_status: Optional[str] = Query(None, alias="status", description="Filter by status"),
    user_id: Optional[str] = Query(None, description="Filter by user"),
    date_from: Optional[PlausibleDate] = Query(None, description="Filter: created_at >= date_from"),
    date_to: Optional[PlausibleDate] = Query(None, description="Filter: created_at <= date_to"),
    skip: int = Query(0, ge=0, le=1_000_000),  # Audit 2026-11-07 (S2-2): OFFSET-Überlauf → 422
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """List all change requests (admin view)."""
    # F-026: explicit tenant scope before any optional filter.
    query = db.query(ChangeRequest).filter(
        ChangeRequest.tenant_id == current_user.tenant_id,
    )
    if request_status:
        try:
            status_enum = ChangeRequestStatus(request_status)
            query = query.filter(ChangeRequest.status == status_enum)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Ungültiger Status: {request_status}")
    if user_id:
        query = query.filter(ChangeRequest.user_id == user_id)
    if date_from:
        # antrag-17: Tagesgrenzen in Ortszeit (Europe/Berlin), nicht UTC — die
        # Anzeige läuft in Ortszeit, sonst rutscht 00:30 am Monatsersten in den Vormonat.
        query = query.filter(ChangeRequest.created_at >= datetime.combine(date_from, datetime.min.time(), tzinfo=LOCAL_TZ).astimezone(timezone.utc))
    if date_to:
        query = query.filter(ChangeRequest.created_at < datetime.combine(date_to + timedelta(days=1), datetime.min.time(), tzinfo=LOCAL_TZ).astimezone(timezone.utc))
    requests = query.order_by(ChangeRequest.created_at.desc()).offset(skip).limit(limit).all()
    return _enrich_cr_responses(requests, db)


@router.get("/change-requests/{request_id}", response_model=ChangeRequestResponse)
def get_change_request_admin(
    request_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Get a specific change request (admin view)."""
    # F-026: scope by tenant so a guessed UUID from another tenant 404s
    # instead of leaking via RLS-bypass paths.
    cr = (
        db.query(ChangeRequest)
        .filter(
            ChangeRequest.id == request_id,
            ChangeRequest.tenant_id == current_user.tenant_id,
        )
        .first()
    )
    if not cr:
        raise HTTPException(status_code=404, detail="Antrag nicht gefunden")
    return _enrich_cr_response(cr, db)


@router.post("/change-requests/{request_id}/review", response_model=ChangeRequestResponse)
def review_change_request(
    request_id: str,
    review: ChangeRequestReview,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Approve or reject a change request."""
    # Audit 2026-07-31 (A2): Anker-Sperre auf der MITARBEITER-Zeile, VOR der
    # Antragszeile. Die Genehmigung ist ein PARALLELER Absence-Buchungspfad
    # (materialisiert unten Abwesenheiten am Zieltag); die FOR-UPDATE-Sonde auf
    # der Absence-Tabelle trifft im Normalfall eine LEERE Ergebnismenge und
    # sperrt unter READ COMMITTED nichts. Da das UNIQUE
    # ``(tenant, user, date, TYPE)`` lautet, konnte eine gleichzeitige
    # Direkt-Buchung (``absences.create_absence``) am selben Tag mit einem
    # ANDEREN Typ durchrutschen. Die Benutzerzeile ist der gemeinsame Anker
    # aller Buchungspfade (create_absence, review_vacation_request,
    # Betriebsferien).
    #
    # REIHENFOLGE (bindend): Benutzer ZUERST, dann Antrag/Abwesenheit.
    # ``absences.create_absence`` haelt die Benutzer-Sperre und aktualisiert im
    # Krank-mit-Urlaubsrueckgabe-Pfad ChangeRequest-Zeilen (absence_id → NULL);
    # wuerde hier zuerst die CR-Zeile gesperrt, entstuende ein ABBA-Deadlock.
    # Die Vorabfrage liest nur den Eigentümer des Antrags — der ist
    # unveraenderlich, ein ungesperrter Lesezugriff genuegt dafuer.
    _cr_owner = (
        db.query(ChangeRequest.user_id)
        .filter(
            ChangeRequest.id == request_id,
            ChangeRequest.tenant_id == current_user.tenant_id,
        )
        .first()
    )
    if _cr_owner:
        # Audit 2026-07-31 (Restklasse): gemeinsamer Anker-Helfer, also
        # ``FOR NO KEY UPDATE`` — dieser Pfad schreibt danach Audit-Zeilen mit
        # ``changed_by = handelnder Admin`` (zweite, nicht geankerte
        # Benutzerzeile). Begruendung im Kopf von ``admin_helpers``.
        lock_user_row(db, current_user.tenant_id, _cr_owner[0])

    # F-028: Lock the CR row for the duration of this transaction so that
    # two concurrent approval requests cannot both pass the status check
    # and mutate state. Without with_for_update(), a double-click on "Approve"
    # for a DELETE CR would execute db.delete(entry) twice and raise 500;
    # for an UPDATE CR it would write the same audit log twice.
    cr = (
        db.query(ChangeRequest)
        .filter(
            ChangeRequest.id == request_id,
            ChangeRequest.tenant_id == current_user.tenant_id,
        )
        .with_for_update()
        .first()
    )
    if not cr:
        raise HTTPException(status_code=404, detail="Antrag nicht gefunden")
    if cr.status != ChangeRequestStatus.PENDING:
        raise HTTPException(status_code=400, detail="Antrag wurde bereits bearbeitet")

    if review.action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Ungültige Aktion (approve/reject)")

    if review.action == "reject":
        cr.status = ChangeRequestStatus.REJECTED
        cr.reviewed_by = current_user.id
        cr.reviewed_at = datetime.now(timezone.utc)
        cr.rejection_reason = review.rejection_reason
        db.commit()
        db.refresh(cr)
        return _enrich_cr_response(cr, db)

    waiver_reason, waiver_disabled = effective_waiver(db, cr)

    # SEC-E: 4-eyes principle for the break-waiver workflow. An admin must not
    # approve their OWN documented break-exception (#144 §4 ArbZG) — the whole
    # point of the approval mode is independent oversight.
    # #499-Review (F3): maßgeblich ist die WIRKSAME Ausnahme (``waiver_reason``
    # nach der Neutralisierung oben), nicht die gespeicherte. Ist der Schalter
    # aus, gewährt die Genehmigung keine Ausnahme mehr (§4 wird neu geprüft) —
    # dann ist es ein gewöhnlicher Antrag, für den die A01-Regel darunter gilt.
    # Final-Review (A1-06-Rest): bewusst auch in der Einzel-Admin-Praxis hart
    # (strengere Seite). Dort kann der Antrag nur abgelehnt werden — die
    # Meldung sagt das, statt den Antrag kommentarlos offen zu lassen; der Tag
    # steht danach in /arbzg-limits unter „Pause zu kurz".
    if waiver_reason is not None and cr.user_id == current_user.id:
        detail = OWN_WAIVER_SELF_APPROVAL_DETAIL
        if not _tenant_has_other_active_admin(db, current_user):
            detail = f"{detail} {OWN_WAIVER_SOLE_ADMIN_HINT}"
        raise HTTPException(status_code=403, detail=detail)

    # Audit A01: 4-eyes principle for ORDINARY change-requests. An admin who is
    # also a tracked employee must not approve their OWN time-entry/absence CR —
    # but ONLY when independent oversight is actually possible (another active
    # admin exists) and the practice has not allowed it (``self_approval_forbidden``).
    # The break-waiver block above stays unconditional/stricter for §4 waivers.
    # reviewed_by == user_id already records an allowed self-approval.
    if self_approval_forbidden(db, current_user, cr.user_id):
        raise HTTPException(
            status_code=403,
            detail=(
                "Eigene Änderungsanträge dürfen nicht selbst genehmigt werden, "
                "wenn ein weiterer Admin vorhanden ist (4-Augen-Prinzip). "
                "Eigene Zeiten und Abwesenheiten ändern Sie ohne Antrag unter "
                "Zeiterfassung → „Journal“; den Antrag lehnen Sie dann ab."
            ),
        )

    # Spec 2026-10-08 P21 / 13.3: ob die Genehmigung zugleich anerkennt, entscheidet
    # ``grant_credit_override`` („Genehmigen und anerkennen" bzw. „Ohne Anerkennen
    # genehmigen"). Ohne Angabe gilt der Wert des Antrags — auch in der
    # Sammel-Genehmigung (ChangeRequestReview ohne grant_credit_override).
    # Precondition VOR der Statusänderung.
    grant_override = (
        review.grant_credit_override
        if review.grant_credit_override is not None
        else bool(cr.request_credit_override)
    )
    if grant_override and (
        cr.entry_kind == "absence" or cr.request_type != ChangeRequestType.UPDATE
    ):
        raise HTTPException(status_code=400, detail=GRANT_ONLY_UPDATE_DETAIL)

    # Approve: validate preconditions BEFORE changing status
    approval = check_approval(
        db, cr, grant_override=grant_override,
        waiver_reason=waiver_reason, waiver_disabled=waiver_disabled,
        max_hours_reason=review.max_hours_exception_reason,
    )
    apply_approval(db, approval, current_user)
    db.commit()
    db.refresh(cr)

    # Fix #5: re-split the affected years' Betriebsferien so closure days flip
    # VACATION<->OVERTIME after a VACATION-relevant approval — mirrors the direct
    # booking / vacation-request paths. Toggle-gated im Helfer; the main commit above made
    # the absence change visible to the budget snapshot inside resplit.
    if approval.resplit_years:
        # antrag-21: die Genehmigung ist oben schon committet — ein Fehler im
        # Re-Split darf sie nicht als 500 („Fehler beim Genehmigen") melden.
        try:
            resplit_after_budget_change(db, cr.tenant_id, approval.resplit_years, [cr.user_id])
            db.commit()
        except Exception:
            db.rollback()
            logger.exception(
                "Re-Split der Betriebsferien nach Antragsgenehmigung %s fehlgeschlagen", cr.id,
            )
        db.refresh(cr)

    cr_response = _enrich_cr_response(cr, db)
    cr_response.warnings.extend(approval_warnings(db, approval, for_employee=False))
    return cr_response


@dataclass
class Approval:
    """Ein Antrag auf dem Weg durch die Genehmigung: :func:`check_approval` prüft,
    :func:`apply_approval` schreibt, :func:`approval_warnings` nennt die Hinweise.

    Keiner der drei Schritte committet. Das tut nur :func:`review_change_request`;
    die Vorschau für Mitarbeitende (``change_request_preview_service``, #628) läuft
    durch dieselben Schritte und rollt danach zurück. Rollen, Vier-Augen-Regel,
    Status und Sperren prüft der Router."""
    cr: ChangeRequest
    grant_override: bool
    # Wirksame Pflicht-Pause-Ausnahme (:func:`effective_waiver`).
    waiver_reason: Optional[str]
    # P14: ``PRESENCE_BREAK`` nur, wenn die §4-Vorprüfung auf angerechneter Zeit
    # bestanden hat — mit wirksamer Ausnahme nie (Gesamtreview 1.20 B1).
    break_check_passed: bool = False
    # §3 ArbZG: Ergebnis der 10-h-Prüfung (None: §18-befreit, Abwesenheit, Löschen) und
    # die Begründung aus Antrag bzw. Genehmigung für „Genehmigen und anerkennen“.
    max_hours: Optional[MaxHoursCheck] = None
    grant_max_hours_reason: Optional[str] = None
    entry: Optional[TimeEntry] = None
    # Beantragtes Ende, wie die Genehmigung es liest (P18).
    proposed_end: Optional[time] = None
    # Der eine Kappungslauf dieser Genehmigung (nur Zeiteinträge).
    clamp: Optional[Callable] = None
    absence: Optional[Absence] = None
    existing_absence: Optional[Absence] = None
    # Von ``apply_approval`` gesetzt: angewandte Kappung (#462; None nach dem
    # Anerkennen) und Jahre, deren Betriebsferien neu aufzuteilen sind (Fix #5).
    clamp_result: Optional[work_window_service.ClampResult] = None
    resplit_years: set = field(default_factory=set)


def effective_waiver(db: Session, cr: ChangeRequest) -> tuple:
    """``(wirksame Begründung, inzwischen abgeschaltet)`` der Pflicht-Pause-Ausnahme."""
    # #499: Eine im Antrag mitgebrachte Pflicht-Pause-Ausnahme gilt nur, solange
    # der Mandant sie erlaubt. Wurde sie nach dem Stellen abgeschaltet, wird der
    # Antrag wie einer OHNE Ausnahme behandelt: §4 erneut prüfen (422 bei
    # Verstoß), und die Begründung landet weder am Eintrag noch als
    # 'break_waiver'-Quelle im Protokoll.
    if cr.break_waiver_reason is not None and not is_break_exception_allowed(db, cr.tenant_id):
        return None, True
    return cr.break_waiver_reason, False


def check_approval(
    db: Session, cr: ChangeRequest, *, grant_override: bool,
    waiver_reason: Optional[str], waiver_disabled: bool,
    max_hours_reason: Optional[str] = None,
) -> Approval:
    """Vorprüfungen der Genehmigung — VOR jeder Statusänderung, schreibt nichts.
    ``max_hours_reason`` = Begründung für mehr als 10 Stunden von der genehmigenden
    Person; sie zählt nur, wenn der Antrag keine trägt."""
    _break_check_passed = waiver_reason is None
    max_hours_reason = cr.proposed_max_hours_exception_reason or max_hours_reason
    _max_hours = None
    _approval_clamp = None
    entry = None
    # Release-Review 1.19.3 (F1): Eingabezeiten fuer clamp. Bei UPDATE unten durch
    # unclamp_input bzw. end_input_for ersetzt; hier der Antragswert, damit jeder
    # Pfad sie kennt.
    _in_start, _in_end = cr.proposed_start_time, cr.proposed_end_time
    # P18 (Review V1, Folgefund): das beantragte Ende, wie die Genehmigung es
    # liest — bei UPDATE unten über ``request_end_for_approval`` bestimmt;
    # ebenso der Beginn (Gesamtreview 1.20 B2, ``request_start_for_approval``).
    _proposed_end = cr.proposed_end_time
    _proposed_start = cr.proposed_start_time
    if cr.entry_kind != "absence":
        # Die Duplikatprüfung (CREATE und UPDATE) läuft unten auf dem GEKAPPTEN
        # Beginn, sobald die Eingabezeiten feststehen (Gesamtreview 1.20 B2).
        if cr.request_type == ChangeRequestType.UPDATE:
            # N-3: lock the target entry for the duration of the approval txn,
            # matching the update_time_entry path — prevents a concurrent admin
            # edit from racing the re-validation/materialisation below.
            entry = db.query(TimeEntry).filter(
                TimeEntry.id == cr.time_entry_id,
                TimeEntry.tenant_id == cr.tenant_id,
            ).with_for_update().first()
            if not entry:
                raise HTTPException(status_code=404, detail="Zeiteintrag nicht mehr vorhanden")
            # P18 (Review V1, Folgefund): ein offener Antrag trägt das
            # Formular-Echo des wirksamen Endes ZUM ZEITPUNKT DES ANTRAGS
            # (``original_end_time``). Hat eine Neukappung (9.2) das wirksame
            # Ende seither geändert, bleibt dieses Echo trotzdem Echo — sonst
            # würde das Protokoll-23:59 bzw. das frühere wirksame Ende hier zum
            # Stempel. Vorprüfung, ``end_input_for`` und ``end_is_correction``
            # lesen deshalb alle drei ``_proposed_end``. Gesamtreview 1.20 (B2):
            # an jedem Eintrag, auch ohne ``auto_closed``, und ebenso am Beginn
            # (``original_start_time``) — sonst legte ``clamp`` das veraltete
            # Echo als Rohwert ab, und der Stempel (§16) war weg.
            _proposed_end = work_window_service.request_end_for_approval(
                entry, cr.proposed_end_time, cr.original_end_time,
            )
            _proposed_start = work_window_service.request_start_for_approval(
                entry, cr.proposed_start_time, cr.original_start_time,
            )
            # P18/P21: Anerkennen setzt ein tatsächliches Ende voraus. Ohne es
            # bliebe der Eintrag nach dem UPDATE-Zweig ``auto_closed`` und
            # ``apply_credit_override`` lehnte erst NACH der Statusänderung ab.
            # Dieselbe Regel wie beim Stellen des Antrags und wie
            # ``end_is_correction`` (ein beantragtes 23:59 ist seit 2026-10-11 ein
            # tatsächliches Ende, sofern es kein Echo ist) — sie greift auch für
            # ältere Anträge.
            if grant_override and credit_override_service.lacks_actual_end(
                entry, _proposed_end,
            ):
                raise HTTPException(
                    status_code=400, detail=credit_override_service.AUTO_CLOSED_DETAIL,
                )

        elif cr.request_type == ChangeRequestType.DELETE:
            # N-3: lock the target entry for the duration of the approval txn,
            # matching the update_time_entry path — prevents a concurrent admin
            # edit from racing the re-validation/materialisation below.
            entry = db.query(TimeEntry).filter(
                TimeEntry.id == cr.time_entry_id,
                TimeEntry.tenant_id == cr.tenant_id,
            ).with_for_update().first()
            if not entry:
                raise HTTPException(status_code=404, detail="Zeiteintrag nicht mehr vorhanden")

        # Gesamtreview 1.20 (Fund 8): Beschäftigungsfenster der Person des
        # Antrags NEU prüfen — wie der Abwesenheitszweig unten und die
        # Verwaltungswege (``admin_create/update_time_entry``, #502). Beim
        # Stellen geprüft zu haben genügt nicht: setzt die Verwaltung danach den
        # ersten/letzten Arbeitstag, fiele der genehmigte Eintrag still aus dem
        # gefensterten Ist (#195). Bei UPDATE nur ein tatsächlicher
        # Datumswechsel — ein Alteintrag außerhalb eines später gesetzten
        # Fensters bleibt per Zeitkorrektur reparierbar. Vor der Statusänderung.
        if cr.proposed_date is not None and (
            cr.request_type == ChangeRequestType.CREATE
            or (
                cr.request_type == ChangeRequestType.UPDATE
                and entry is not None
                and cr.proposed_date != entry.date
            )
        ):
            _window_user = db.query(User).filter(
                User.id == cr.user_id,
                User.tenant_id == cr.tenant_id,
            ).first()
            if _window_user is not None:
                _assert_within_employment_window(_window_user, cr.proposed_date)

        # Release-Review 1.19.3 (F1): die Genehmigung ist ein dritter Schreibpfad
        # neben den beiden Bearbeiten-Wegen. Die Antragsformulare belegen die
        # Zeiten mit der ANGERECHNETEN Zeit vor — ein Antrag, der nur die Pause
        # oder den §10-Grund korrigiert, schickt die gekappte Zeit zurueck. Ohne
        # unclamp_input hielt clamp sie fuer eine neue Eingabe und loeschte den
        # Rohstempel (§16-Nachweis, Grundlage der §5-Ruhezeit). Hier festhalten,
        # bevor ``entry`` unten ueberschrieben wird. Die informative
        # Nachpruefung nach dem Commit liest dagegen den gespeicherten Eintrag
        # (E41) — der traegt das Ergebnis genau dieser Kappung.
        if cr.request_type == ChangeRequestType.UPDATE and entry is not None:
            _in_start = work_window_service.unclamp_input(
                _proposed_start, entry.start_time, entry.raw_start_time)
            # PR1-Review F1 (P18): Vorprüfung und Schreiben teilen sich diese Eingabe — ein
            # automatisch geschlossener Eintrag, der nur auf einen anderen Tag
            # wandert, rechnet mit dem wirksamen Ende statt dem Rohende 23:59.
            _in_end = work_window_service.end_input_for(
                _proposed_end, entry.end_time, entry.raw_end_time,
                auto_closed=entry.auto_closed, prev_date=entry.date,
                target_date=cr.proposed_date,
            )
            # Die Genehmigung prüft die Reihenfolge sonst gar nicht: ``end_input_for``
            # kann das Ende vor den Beginn legen (verschobener Auto-Close-Eintrag,
            # späterer Beginn) — auch bei einem Antrag, der vor dieser Prüfung
            # gestellt wurde. Vor der Vorprüfung und vor jeder Statusänderung.
            _order_error = work_window_service.input_order_error(
                _in_start, _in_end, auto_closed=entry.auto_closed,
            )
            if _order_error:
                raise HTTPException(status_code=400, detail=_order_error)

        # Ultrareview 1.20 (Fund A): Duplikat-Sonde, Vorprüfung (C-1) und
        # Schreibzweig kappen mit IDENTISCHEN Eingaben — Person des Antrags,
        # ``cr.proposed_date``, ``_in_start``/``_in_end``, Puffer (UPDATE: der
        # gespeicherte des Eintrags, E80; CREATE: der aktuelle Mandanten-Puffer)
        # und ``credit_override`` des Eintrags. Bis dahin lief ``_clamp_core`` bis
        # zu viermal; jetzt EIN Lauf (bei erstem Bedarf), alle lesen ihn. Weder
        # Snapshot noch Puffer noch ``credit_override`` ändern sich zwischen
        # Vorprüfung und Schreiben (Anerkennen folgt erst nach dem Schreiben).
        _approval_clamp_cache: list = []

        def _approval_clamp():
            if not _approval_clamp_cache:
                _cr_owner = db.query(User).filter(
                    User.id == cr.user_id,
                    User.tenant_id == cr.tenant_id,
                ).first()
                _cr_grace = (
                    work_window_service.grace_for_entry(db, entry)
                    if cr.request_type == ChangeRequestType.UPDATE and entry is not None
                    else work_window_service.get_grace_minutes(db, cr.tenant_id)
                )
                _approval_clamp_cache.append(work_window_service.clamp_with_segments(
                    db, _cr_owner, cr.proposed_date, _in_start, _in_end, _cr_grace,
                    credit_override=bool(entry is not None and entry.credit_override),
                ))
            return _approval_clamp_cache[0]

        # UNIQUE (tenant, user, date, start_time): Duplikatprüfung NACH dem
        # Kappen, wie ``time_entries.create_time_entry`` und
        # ``admin_time_entries`` seit Release-Review 1.16.0 — gespeichert wird
        # unten ``clamp(...).eff_start``, nicht der beantragte Beginn
        # (Gesamtreview 1.20 B2). Ein Beginn vor der Hülle (07:30 → 07:45) oder
        # ein Echo, dessen Rohstempel auf einem anderen Tag gilt (07:45 mit
        # Rohstempel 07:00 → 07:00), kann so auf den Beginn eines anderen
        # Eintrags fallen; eine Sonde auf dem ungekappten Wert sah das nicht,
        # und die Genehmigung scheiterte erst am INSERT/UPDATE (IntegrityError →
        # 500, Antrag blieb offen, die Sammel-Genehmigung brach ganz ab).
        # Dieselben Eingaben, derselbe Puffer und dasselbe ``credit_override``
        # wie der Schreibzweig; unabhängig von ``exempt_from_arbzg`` (C-1 unten
        # läuft dort nicht). Die Ankersperre oben deckt den Wettlauf ab (P5).
        if (
            cr.request_type in (ChangeRequestType.CREATE, ChangeRequestType.UPDATE)
            and _in_start is not None
            and cr.proposed_date is not None
        ):
            _dup_r = _approval_clamp()[0]
            _dup_q = db.query(TimeEntry.id).filter(
                TimeEntry.tenant_id == cr.tenant_id,
                TimeEntry.user_id == cr.user_id,
                TimeEntry.date == cr.proposed_date,
                TimeEntry.start_time == _dup_r.eff_start,
            )
            if entry is not None:
                _dup_q = _dup_q.filter(TimeEntry.id != entry.id)
            if _dup_q.first() is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Ein Zeiteintrag mit diesem Datum und dieser Startzeit existiert bereits.",
                )
            # #538 (A1-02): keine Überschneidung mit einem anderen Eintrag des
            # Zieltags — dieselbe Anwesenheit, die der Schreibzweig unten
            # speichert (Rohstempel; ein automatisch geschlossener Eintrag ohne
            # tatsächliches Ende behält sein wirksames Ende). Ein UPDATE, das die
            # Anwesenheit nicht ändert, prüft nicht (Bestand bleibt genehmigbar).
            # Vor der Statusänderung (die Sammel-Genehmigung meldet den Antrag).
            if _dup_r.eff_end is not None:
                _now = _te._now_local()
                _stays_auto = bool(
                    entry is not None and entry.auto_closed
                    and not (_proposed_end is not None
                             and work_window_service.end_is_correction(_proposed_end, entry.end_time))
                )
                _ps, _pe = entry_guard_service.presence_bounds(
                    _dup_r.eff_start, _dup_r.raw_start, _dup_r.eff_end, _dup_r.raw_end,
                    auto_closed=_stays_auto,
                )
                _cand = entry_guard_service.interval(
                    _ps, _pe, on=cr.proposed_date, today=_now.date(), now=_now.time(),
                )
                _unchanged = False
                if entry is not None:
                    _b_day, _b_int = entry_guard_service.snapshot(entry, today=_now.date(), now=_now.time())
                    _unchanged = _b_day == cr.proposed_date and (_b_int.start, _b_int.end) == (_cand.start, _cand.end)
                if not _unchanged:
                    entry_guard_service.assert_no_overlap(
                        db, tenant_id=cr.tenant_id, user_id=cr.user_id, day=cr.proposed_date,
                        candidate=_cand, today=_now.date(), now=_now.time(),
                        exclude_ids=(entry.id if entry is not None else None,),
                    )

        # C-1: Re-validate §3 (more than 10 h) and §4 (breaks) against the
        # CURRENT DB state before materialising a CREATE/UPDATE. The CR was
        # validated at creation time, but other same-day entries may have been
        # added in the meantime — without this re-check an approval could push
        # the day over the legal limits. A break-waiver (cr.break_waiver_reason)
        # excuses §4 only; more than 10h (§3) needs its own reason.
        if (
            cr.request_type in (ChangeRequestType.CREATE, ChangeRequestType.UPDATE)
            and cr.proposed_start_time
            and cr.proposed_end_time
        ):
            cr_user = db.query(User).filter(
                User.id == cr.user_id,
                User.tenant_id == cr.tenant_id,
            ).first()
            if cr_user and not cr_user.exempt_from_arbzg:
                # On UPDATE the proposed values replace the existing entry, so
                # exclude it from the daily picture (mirrors update_time_entry).
                exclude_id = entry.id if cr.request_type == ChangeRequestType.UPDATE and entry else None

                # §16/#201: the CR carries the employee's RAW proposed times.
                # §3/§4 compliance is assessed on the CREDITED (clamped) time —
                # exactly as create_time_entry/update_time_entry do — so clamp to
                # the soll-window first, then re-validate. Checking the raw span
                # here would wrongly reject an entry whose credited time is legal
                # (e.g. a wide raw stamp the window clamps back under 10h).
                # E80: dieselbe Puffer-Herkunft wie der Schreibzweig unten —
                # UPDATE kappt mit dem gespeicherten Puffer des Eintrags,
                # CREATE (Neuanlage) mit dem aktuellen Mandanten-Puffer. Spec
                # 8.2: Lückensegmente für §4 aus demselben Lauf
                # (``_approval_clamp``, Ultrareview 1.20).
                _r_pre, _segs_pre = _approval_clamp()
                _eff_start, _eff_end = _r_pre.eff_start, _r_pre.eff_end

                # Gesamtreview 1.20 (B1, Nachzug zu Punkt 4): wie in beiden
                # Bearbeiten-Routen und beim Stellen des Antrags — ändert ein
                # UPDATE-Antrag nichts, was §3/§4 rechnen (Datum, angerechneter
                # Beginn/Ende, Pause, nicht angerechnete Minuten), bleiben die
                # HARTEN Prüfungen aus; ihr Ergebnis wäre das des gespeicherten
                # Stands. Sonst liess sich ein anerkannter Eintrag über 10 h bzw.
                # ohne §4-Pause (13.3, P4) auch per Antrag nicht mit einer Notiz
                # versehen. Verglichen wird mit dem, was der Schreibzweig unten
                # speichert (EINE Regel ``time_relevant_change``, Ultrareview
                # 1.20: eine fehlende Pause bleibt stehen — vorher ``or 0``, der
                # Schreibzweig behält aber die gespeicherte). Eine inzwischen
                # abgeschaltete Ausnahme (#499, ``waiver_disabled``) prüft §4
                # weiter — wie eine mitgeschickte Begründung in den
                # Bearbeiten-Routen.
                _time_relevant_change = (
                    cr.request_type != ChangeRequestType.UPDATE
                    or work_window_service.time_relevant_change(
                        entry,
                        date=cr.proposed_date,
                        start=_eff_start,
                        end=_eff_end,
                        break_minutes=cr.proposed_break_minutes,
                        uncredited_minutes=_r_pre.uncredited_minutes,
                    )
                )
                # Geprüft wird die Pause, die gespeichert wird (s. o.).
                _chk_break = work_window_service.effective_break_minutes(
                    cr.proposed_break_minutes,
                    entry if cr.request_type == ChangeRequestType.UPDATE else None,
                )

                # §3: mehr als 10 h nur mit Begründung aus Antrag oder Genehmigung (422 ohne).
                _max_hours = enforce_max_hours(
                    db, cr_user, cr.proposed_date, _eff_start, _eff_end,
                    break_minutes=_chk_break, uncredited_minutes=_r_pre.uncredited_minutes,
                    reason=max_hours_reason,
                    before=entry if cr.request_type == ChangeRequestType.UPDATE else None,
                    time_relevant=_time_relevant_change,
                )

                # §4 break validation — skipped only when a documented waiver
                # is attached (waiver excuses §4, never §3). B1: ein unverändert
                # bestehender §4-Befund sperrt nicht (siehe oben); er hält nur
                # ``PRESENCE_BREAK`` zurück (P14, wie ``break_check_passed`` in
                # den Bearbeiten-Routen).
                if waiver_reason is None:
                    break_error = validate_daily_break(
                        db=db,
                        user=cr_user,
                        entry_date=cr.proposed_date,
                        start_time=_eff_start,
                        end_time=_eff_end,
                        break_minutes=_chk_break,
                        uncredited_segments=_segs_pre,
                        exclude_entry_id=exclude_id,
                        tenant_id=cr.tenant_id,
                    )
                    if break_error and (_time_relevant_change or waiver_disabled):
                        if waiver_disabled:
                            break_error = f"{break_error} {BREAK_EXCEPTION_DISABLED_HINT}"
                        raise HTTPException(status_code=422, detail=break_error)
                    _break_check_passed = break_error is None

    # Absence CR preconditions
    absence = None
    # Review R2-a: a pre-existing absence on the target day that the CREATE
    # path would collide with. Same type → idempotent (skip the insert below);
    # different type → raised as 409 here, before any state change.
    existing_absence = None
    if cr.entry_kind == "absence":
        if cr.request_type in (ChangeRequestType.UPDATE, ChangeRequestType.DELETE):
            absence = db.query(Absence).filter(Absence.id == cr.absence_id, Absence.tenant_id == cr.tenant_id).first()
            if not absence:
                raise HTTPException(status_code=404, detail="Abwesenheit nicht mehr vorhanden")
            # antrag-04: Betriebsferien-Zeilen ändert nur die Verwaltung. Seit dem
            # Stellen kann die Zeile (Re-Split, neue Schließung) eine closure_id
            # bekommen haben — vor jeder Statusänderung ablehnen.
            if absence.closure_id is not None:
                raise HTTPException(status_code=400, detail=CLOSURE_ABSENCE_DELETE_DETAIL)

        # Arbeitszeitraum-Prüfung für Absence CREATE/UPDATE
        if cr.request_type in (ChangeRequestType.CREATE, ChangeRequestType.UPDATE):
            cr_user = db.query(User).filter(User.id == cr.user_id, User.tenant_id == cr.tenant_id).first()
            if cr_user and cr.proposed_date:
                if cr_user.first_work_day and cr.proposed_date < cr_user.first_work_day:
                    raise HTTPException(status_code=400, detail="Datum liegt vor dem ersten Arbeitstag")
                if cr_user.last_work_day and cr.proposed_date > cr_user.last_work_day:
                    raise HTTPException(status_code=400, detail="Datum liegt nach dem letzten Arbeitstag")

        # Review R2-a: guard the CREATE materialisation against double-booking.
        # Without this, approving a CREATE-CR whose target day already has an
        # absence either crashes with 500 (uq_tenant_user_date_type violation
        # for the SAME type — which then rolls back the status flip and wedges
        # the CR PENDING / un-approvable) or silently double-books (a DIFFERENT
        # type slips past the unique constraint). Mirror create_absence: same
        # type = idempotent skip, different type = clean 409. with_for_update()
        # closes the race between this probe and the INSERT below.
        if cr.request_type == ChangeRequestType.CREATE and cr.proposed_date:
            existing_absence = (
                db.query(Absence)
                .filter(
                    Absence.user_id == cr.user_id,
                    Absence.tenant_id == cr.tenant_id,
                    Absence.date == cr.proposed_date,
                )
                .with_for_update()
                .first()
            )
            if existing_absence and existing_absence.type.value != cr.proposed_absence_type:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"Am {cr.proposed_date.strftime('%d.%m.%Y')} existiert bereits "
                        f"eine Abwesenheit ({_type_label(existing_absence)})"
                    ),
                )

    return Approval(
        cr=cr, grant_override=grant_override, waiver_reason=waiver_reason,
        break_check_passed=_break_check_passed, max_hours=_max_hours,
        grant_max_hours_reason=(
            checked_max_hours_reason(max_hours_reason) if grant_override and _max_hours else None),
        entry=entry, proposed_end=_proposed_end,
        clamp=_approval_clamp, absence=absence, existing_absence=existing_absence,
    )


def apply_approval(db: Session, approval: Approval, current_user: User) -> None:
    """Den geprüften Antrag schreiben (Status, Eintrag bzw. Abwesenheit, Protokoll) —
    bis vor den Commit. ``current_user`` = wer genehmigt."""
    cr, entry = approval.cr, approval.entry
    absence, existing_absence = approval.absence, approval.existing_absence
    waiver_reason, grant_override = approval.waiver_reason, approval.grant_override
    _approval_clamp, _proposed_end = approval.clamp, approval.proposed_end
    max_hours = approval.max_hours

    # All preconditions met — now mark as approved
    cr.status = ChangeRequestStatus.APPROVED
    cr.reviewed_by = current_user.id
    cr.reviewed_at = datetime.now(timezone.utc)

    # Use the CR's tenant_id (from the requesting user), not the admin's
    cr_tenant_id = cr.tenant_id

    # TimeEntry CR actions
    # R1-B2-E2: Tage, deren Arbeits-Seite die Genehmigung ändert (Misch-Tag-Klemmung).
    _mixed_days: list = []
    if cr.entry_kind != "absence":
        if cr.request_type == ChangeRequestType.CREATE:
            # #201: clamp proposed times to the CR employee's soll window.
            # Aktueller Mandanten-Puffer, ohne Anerkennung — derselbe Lauf wie
            # Duplikat-Sonde und Vorprüfung (``_approval_clamp``).
            _r = _approval_clamp()[0]
            eff_start, eff_end, raw_start, raw_end = _r.eff_start, _r.eff_end, _r.raw_start, _r.raw_end
            approval.clamp_result = _r
            entry = TimeEntry(
                user_id=cr.user_id,
                tenant_id=cr_tenant_id,
                date=cr.proposed_date,
                start_time=eff_start,
                end_time=eff_end,
                raw_start_time=raw_start,
                raw_end_time=raw_end,
                # Spec 7.1 Nr. 8 (E11): Lückenminuten immer serverseitig aus clamp().
                uncredited_minutes=_r.uncredited_minutes,
                # Spec E79/E80: Neuanlage merkt sich den aktuellen Puffer.
                clamp_grace_minutes=_r.grace_minutes,
                break_minutes=cr.proposed_break_minutes or 0,
                note=cr.proposed_note,
                # #144 §4 ArbZG: materialise the documented break-exception on
                # the entry so the deviation stays auditable after approval.
                # #499: nur, solange der Mandant die Ausnahme erlaubt.
                break_waiver_reason=waiver_reason,
                max_hours_exception_reason=max_hours.reason if max_hours else None,
                # #485 §10 ArbZG: Ausnahmegrund aus dem Antrag uebernehmen.
                sunday_exception_reason=cr.proposed_sunday_exception_reason,
            )
            db.add(entry)
            db.flush()
            _mixed_days.append(entry.date)
            cr.time_entry_id = entry.id
            # #144 §4 ArbZG: if this CR materialises a break-waiver, mark the
            # audit source as 'break_waiver' so the waiver origin is traceable
            # consistently with the direct (non-approval) path.
            _te.audit_entry_with_exceptions(
                db, entry, current_user.id, action="create",
                break_waiver=waiver_reason is not None,
                max_hours=bool(max_hours and max_hours.documented),
                source="change_request", change_request_id=cr.id,
            )

        elif cr.request_type == ChangeRequestType.UPDATE:
            # entry already fetched in precondition check above
            # #201: clamp proposed times to the CR employee's soll window.
            # E80: Einzel-Neukappung des gespeicherten Eintrags mit SEINEM Puffer
            # — derselbe Lauf wie Duplikat-Sonde und Vorprüfung (``_approval_clamp``).
            _r = _approval_clamp()[0]
            eff_start, eff_end, raw_start, raw_end = _r.eff_start, _r.eff_end, _r.raw_start, _r.raw_end
            approval.clamp_result = _r
            # Vorher-Stand sichern; protokolliert wird NACH dem Schreiben (unten).
            _audit_before = {
                "date": entry.date,
                "start_time": entry.start_time,
                "end_time": entry.end_time,
                "break_minutes": entry.break_minutes,
                "note": entry.note,
            }
            # P18: VOR dem Überschreiben festhalten — nur ein ANDERES Ende als das
            # gespeicherte wirksame ist eine echte Korrektur; ein Antrag, der nur
            # Pause oder Notiz ändert, schickt das wirksame Ende unverändert mit
            # (``end_input_for`` rechnet oben am selben Tag mit dem Rohende 23:59
            # weiter, bei einem Datumswechsel gilt das wirksame Ende, PR1-Review
            # F1). Entschieden 2026-10-11: ein beantragtes 23:59 ist eine
            # Korrektur — echter Stempel, gekappt wie jedes andere Ende. Das
            # Echo des damals wirksamen Endes hat ``request_end_for_approval``
            # oben schon auf das aktuelle wirksame Ende abgebildet (Review V1).
            _end_corrected = (
                entry.auto_closed
                and _proposed_end is not None
                and work_window_service.end_is_correction(_proposed_end, entry.end_time)
            )
            _mixed_days.extend([entry.date, cr.proposed_date])
            entry.date = cr.proposed_date
            entry.start_time = eff_start
            entry.end_time = eff_end
            entry.raw_start_time = raw_start
            entry.raw_end_time = raw_end
            # Spec 7.1 Nr. 9 (E11): die Lückenminuten folgen dem übernommenen Zeitpaar.
            entry.uncredited_minutes = _r.uncredited_minutes
            # E79: angewandten Puffer merken; None (Tag ohne Blöcke) lässt den
            # gespeicherten Wert stehen.
            if _r.grace_minutes is not None:
                entry.clamp_grace_minutes = _r.grace_minutes
            if _end_corrected:
                entry.auto_closed = False  # P18: tatsächliches Ende genehmigt
            entry.break_minutes = cr.proposed_break_minutes if cr.proposed_break_minutes is not None else entry.break_minutes
            if cr.proposed_note is not None:
                entry.note = cr.proposed_note
            # #144 §4 ArbZG: carry the documented break-exception onto the entry.
            if waiver_reason is not None:
                entry.break_waiver_reason = waiver_reason
            if max_hours is not None:
                entry.max_hours_exception_reason = max_hours.reason
            # #485 §10 ArbZG: ein mitgebrachter Ausnahmegrund ersetzt den alten;
            # ohne Angabe bleibt der bestehende stehen.
            if cr.proposed_sunday_exception_reason is not None:
                entry.sunday_exception_reason = cr.proposed_sunday_exception_reason
            # §16 ArbZG: erst nach der Änderung — ``audit_stamps`` liest die
            # Rohstempel des Nachher-Stands beim Hinzufügen der Zeile vom Eintrag.
            # Vor dem Anerkennen (unten): das schreibt seine eigene Zeile, deren
            # Vorher-Stand dieser Nachher-Stand ist.
            # #144 §4 ArbZG: mark the audit source as 'break_waiver' when this
            # CR carries a documented break-exception, mirroring the direct path.
            _te.audit_entry_with_exceptions(
                db, entry, current_user.id, action="update", old_entry=_audit_before,
                break_waiver=waiver_reason is not None,
                max_hours=bool(max_hours and max_hours.documented),
                source="change_request", change_request_id=cr.id,
            )
            # Spec 13.3 Schritte 2–6 im Genehmigungspfad (P21) — die Ankersperre
            # hält dieser Pfad schon (Anker vor Antrag vor Eintrag, P5).
            if grant_override:
                credit_override_service.apply_credit_override(
                    db, entry,
                    changed_by_id=current_user.id,
                    on_request=bool(cr.request_credit_override),
                    change_request_id=cr.id,
                )
                # Die Kappungswarnung dieser Genehmigung gilt nicht mehr.
                approval.clamp_result = None
                # Erst das Anerkennen kann den Tag über 10 h heben — es sperrt nie,
                # eine mitgegebene Begründung gehört dann aber an den Eintrag.
                if approval.grant_max_hours_reason and not entry.max_hours_exception_reason:
                    db.flush()
                    if _calculate_daily_net_hours(
                        db=db, user_id=entry.user_id, entry_date=entry.date,
                        start_time=entry.start_time, end_time=entry.end_time,
                        break_minutes=entry.break_minutes, uncredited_minutes=entry.uncredited_minutes or 0,
                        exclude_entry_id=entry.id, tenant_id=cr_tenant_id,
                    ) > MAX_DAILY_HOURS_HARD:
                        entry.max_hours_exception_reason = approval.grant_max_hours_reason
                        _create_audit_log(
                            db, entry.id, entry.user_id, current_user.id, action="update",
                            new_entry=entry, source=MAX_HOURS_SOURCE,
                            change_request_id=cr.id, tenant_id=cr_tenant_id,
                        )

        elif cr.request_type == ChangeRequestType.DELETE:
            # entry already fetched in precondition check above
            _create_audit_log(
                db, entry.id, cr.user_id, current_user.id,
                action="delete", old_entry=entry,
                source="change_request", change_request_id=cr.id,
                tenant_id=cr_tenant_id,
            )
            _mixed_days.append(entry.date)
            db.delete(entry)

        # R1-B2-E2: Misch-Tag — die Gutschrift einer Abwesenheit an den Tagen neu
        # klemmen (beim Anerkennen hat ``apply_credit_override`` das schon getan,
        # der zweite Lauf ändert dann nichts). Die Ankersperre hält dieser Pfad.
        mixed_day_service.reclamp_days(
            db,
            db.query(User).filter(User.id == cr.user_id, User.tenant_id == cr.tenant_id).first(),
            _mixed_days, changed_by=current_user.id, source="change_request",
            change_request_id=cr.id,
        )
        drop_obsolete_max_hours_reasons(
            db, cr.user_id, cr.tenant_id, _mixed_days,
            changed_by=current_user.id, source="change_request", change_request_id=cr.id,
        )

    # Absence CR actions
    # Fix #5: collect the years whose Betriebsferien must be re-split after this
    # approval — every VACATION-creating/-removing path triggers resplit so a
    # closure day can flip VACATION<->OVERTIME (toggle-gated, after the commit).
    _resplit_years = approval.resplit_years
    # #511: days this approval frees inside a Betriebsferien (DELETE, or an
    # UPDATE that moves the absence away). Closure days themselves never count.
    _freed_closure_dates: list = []
    if cr.entry_kind == "absence":
        if cr.request_type == ChangeRequestType.CREATE and existing_absence is not None:
            # Review R2-a: idempotent — an absence of the SAME type already
            # exists for this day (different types were rejected with 409 in the
            # precondition above). Approve the CR and link it to the existing
            # row instead of inserting a duplicate (which would violate
            # uq_tenant_user_date_type and 500/wedge the CR).
            cr.absence_id = existing_absence.id
            # Review R3: still record an audit row so the approval-against-an-
            # existing-absence stays traceable (§16) — every other CR branch
            # writes one; the idempotent link must not be the silent exception.
            audit = TimeEntryAuditLog(
                time_entry_id=None,
                user_id=cr.user_id,
                changed_by=current_user.id,
                action="create",
                new_date=existing_absence.date,
                new_start_time=existing_absence.start_time,
                new_end_time=existing_absence.end_time,
                new_note=(
                    f"absence:{existing_absence.type.value}:"
                    f"{round(float(existing_absence.hours), 2)}h (link-existing)"
                ),
                source="change_request",
                change_request_id=cr.id,
                tenant_id=cr_tenant_id,
            )
            db.add(audit)
        elif cr.request_type == ChangeRequestType.CREATE:
            # CLAUDE.md / Tagesprinzip: Voll-Tag-Abwesenheitstypen buchen das
            # TAGESSOLL des Tages, NICHT den vom Antragsteller eingetragenen Wert
            # (8h-Client-Default). Nur der Überstundenausgleich (OVERTIME) behält
            # seine explizit beantragten Stunden — identisch zu create_absence
            # und review_vacation_request (die §3-EntgFG-Krank-Gutschrift ist
            # derselbe Tagessoll-Wert). Ohne diese Regel buchte ein per CR
            # genehmigter Urlaub die 8h und verbrauchte bei Teilzeit (4h/Tag)
            # doppelten Urlaub (8/4 = 2 Tage statt 1).
            cr_user = db.query(User).filter(User.id == cr.user_id, User.tenant_id == cr.tenant_id).first()

            # Release-Review 1.16.0: gesetzliche Feiertage ausschließen. Von den vier
            # Buchungspfaden war dies der einzige ohne Feiertags-Guard — create_absence
            # (absences.py), review_vacation_request und _create_closure_absences
            # nehmen Feiertage über ihre _get_workdays-/holidays-Mengen heraus.
            # Audit 2026-07-31: die Regel liegt jetzt in
            # ``_assert_absence_date_bookable`` (Begruendung + Wochenend-Entscheidung
            # dort), damit der UPDATE-Zweig unten dieselbe benutzt statt einer Kopie.
            if cr.proposed_date and cr_user:
                _assert_absence_date_bookable(db, cr_tenant_id, cr.proposed_date)

            _is_overtime = cr.proposed_absence_type == AbsenceType.OVERTIME.value
            # #431: der Modus kommt aus dem zum DATUM aufgeloesten Snapshot, nicht
            # vom Live-Flag der User-Zeile — identisch zu create_absence /
            # review_vacation_request.
            schedule = (
                get_schedule_for_date(db, cr_user, cr.proposed_date) if cr_user else None
            )
            if cr_user and (not _is_overtime or schedule.use_daily_schedule):
                hours = float(get_daily_target_for_date(cr_user, cr.proposed_date, schedule))
            else:
                hours = float(cr.proposed_absence_hours) if cr.proposed_absence_hours else 0

            # M-2: Urlaubsbudget-Prüfung VOR dem INSERT — wie review_vacation_request
            # und create_absence. Ohne diese Prüfung konnte ein per CR genehmigter
            # Urlaub das verbleibende Budget überziehen (der Direkt-Buchungs- und der
            # Antrags-Pfad prüfen, dieser nicht). Tagesprinzip (#156/#167): 1 freier
            # Arbeitstag = 1 Urlaubstag. Die CR bucht genau EINEN Tag (cr.proposed_date)
            # und kennt KEIN half_day-Feld → days_needed = 1,0 für einen abrechenbaren
            # Tag. Ein Tag ohne Tagessoll (in beiden Modi) zählt nicht.
            if (
                cr_user
                and cr.proposed_absence_type == AbsenceType.VACATION.value
                and cr.proposed_date
            ):
                # AC-11 / F-5: 'free'-Sondertage (24./31.12.) sind soll-frei —
                # sie dürfen keine VACATION-Absence bekommen (mirrors
                # create_absence/review_vacation_request, wo der Tag komplett
                # aus dates_to_create ausgeschlossen wird). half_special_day_weight
                # kennt nur half_day=0,5, NICHT free=0 (free läuft separat über
                # vacation_deduction_dates in get_vacation_account) — ohne diesen
                # Ausschluss lud der Check hier fälschlich 1,0 Tage für einen
                # counts_as_vacation=False-Freitag.
                if cr.proposed_date in special_days_service.free_special_days_in_range(
                    db, cr_user.tenant_id, cr.proposed_date, cr.proposed_date
                ):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Kein gültiger Arbeitstag (soll-freier Sondertag) — es kann kein Urlaubstag gebucht werden.",
                    )
                # Gesamtreview 1.20 B5: verlangt wird genau, was das Konto fuer
                # die gleich angelegte Zeile zaehlt — derselbe Helfer wie im
                # UPDATE-Zweig unten (Tagessoll des Tages laut Snapshot #431,
                # Halbtags-Sondertag 0,5 #394). Dieser Zweig bucht IMMER eine
                # Zeile, auch an einem Tag ohne Soll (Wochenende, Zeitraum mit
                # 0 Wochenstunden) — die fruehere Abkuerzung „gleichmaessiger
                # Modus → jeder Tag kostet 1" verlangte dort einen Urlaubstag,
                # den das Konto nie abzog.
                days_needed = _vacation_day_contribution(db, cr_user, cr.proposed_date, False)
                ensure_vacation_costs(
                    db, cr_user, {cr.proposed_date: Decimal(str(days_needed))})

            new_absence = Absence(
                user_id=cr.user_id,
                tenant_id=cr_tenant_id,
                date=cr.proposed_date,
                type=AbsenceType(cr.proposed_absence_type),
                hours=hours,
                # Release-Review 1.16.0: half_day MUSS gesetzt werden. Die Spalte ist
                # nullable ohne Default; NULL bedeutet laut #205 „Legacy-Row vor dem
                # Feld" und schaltet get_vacation_account/absence_days auf die
                # stunden-basierte Zählung um — die den #394-Halbtags-Sondertagsfaktor
                # NICHT anwendet und nach einer rückwirkenden WorkingHoursChange
                # driftet (8h-Urlaub kostet nach Rückstufung auf 4h/Tag plötzlich 2,0
                # Tage). Der Änderungsantrag kennt kein Halbtags-Konzept und bucht
                # immer ganztags → False, analog _create_closure_absences.
                half_day=False,
                start_time=cr.proposed_start_time,
                end_time=cr.proposed_end_time,
                reason_id=cr.proposed_reason_id,  # #312: carry the custom reason through
            )
            db.add(new_absence)
            db.flush()
            cr.absence_id = new_absence.id

            # Fix #5: a newly materialised VACATION consumes budget the closure
            # split reserves up front → re-split that year.
            if new_absence.type == AbsenceType.VACATION and cr.proposed_date:
                _resplit_years.add(cr.proposed_date.year)

            # Fix #3: mirror create_absence — a newly materialised absence must
            # clear the day's time entries, otherwise the absence AND the time
            # entry both count → Ist/Saldo inflation. Audited (§16) with the CR
            # origin as source. The direct booking path does this; the CR
            # approval path previously did not.
            _delete_day_time_entries(
                db, cr.user_id, cr_tenant_id, cr.proposed_date, current_user.id, cr.id,
            )

            # Audit-Log für Absence-CR CREATE
            audit = TimeEntryAuditLog(
                time_entry_id=None,
                user_id=cr.user_id,
                changed_by=current_user.id,
                action="create",
                new_date=cr.proposed_date,
                new_start_time=cr.proposed_start_time,
                new_end_time=cr.proposed_end_time,
                new_note=f"absence:{cr.proposed_absence_type}:{round(float(hours), 2)}h",
                source="change_request",
                change_request_id=cr.id,
                tenant_id=cr_tenant_id,
            )
            db.add(audit)

        elif cr.request_type == ChangeRequestType.UPDATE:
            # absence already fetched in precondition check above
            # Fix #3: snapshot the pre-mutation date/type so we can clear the
            # target day's time entries when the absence moves to a new day or
            # changes into a full-day type (parity with create_absence).
            _orig_abs_date = absence.date
            _orig_abs_type = absence.type
            # M-4: Bei Datumswechsel prüfen, ob am Zieltag bereits eine andere
            # Abwesenheit liegt — sonst verletzt das UPDATE den Unique-Constraint
            # (tenant_id, user_id, date, type) und crasht mit 500. Spiegelt die
            # Existenz-Prüfung des CREATE-Pfads (Z.307-325); with_for_update()
            # schließt die Race zwischen Prüfung und Schreiben. Die eigene
            # Absence (absence.id) wird ausgeklammert.
            if cr.proposed_date and cr.proposed_date != absence.date:
                conflicting_absence = (
                    db.query(Absence)
                    .filter(
                        Absence.user_id == cr.user_id,
                        Absence.tenant_id == cr.tenant_id,
                        Absence.date == cr.proposed_date,
                        Absence.id != absence.id,
                    )
                    .with_for_update()
                    .first()
                )
                if conflicting_absence:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=(
                            f"Am {cr.proposed_date.strftime('%d.%m.%Y')} existiert bereits "
                            f"eine Abwesenheit ({_type_label(conflicting_absence)})"
                        ),
                    )

            # Fix #4: Urlaubsbudget-Prüfung VOR der Mutation — der CREATE-Branch
            # prüft sie (M-2), der UPDATE-Branch tat es nicht → ein per CR
            # genehmigtes UPDATE auf VACATION (insb. Typwechsel→VACATION oder
            # Datumswechsel) konnte das Budget überziehen. Tagebasiert
            # (#156/#167). Self-Exclude: geprüft wird der NETTO-Neuverbrauch
            # (post − bisher schon gezählt) gegen die Grenze des ZIEL-Jahres, damit
            # ein reiner Zeit-Edit eines bestehenden Urlaubstags (net_new=0) nicht
            # an einem evtl. negativen Rest scheitert.
            _bud_user = db.query(User).filter(
                User.id == cr.user_id, User.tenant_id == cr_tenant_id
            ).first()
            _target_type = (
                AbsenceType(cr.proposed_absence_type)
                if cr.proposed_absence_type else absence.type
            )
            _target_date = cr.proposed_date or absence.date
            # Audit 2026-07-31: derselbe Feiertags-Guard wie im CREATE-Zweig — der
            # UPDATE-Zweig verschob das Datum bisher ohne jede Pruefung (der
            # einzige Datums-Check darunter ist hart auf VACATION gegated, ein
            # Kranktag rutschte also frei durch). Nur wenn der Antrag ein Datum
            # trägt: ein reiner Zeit-Edit an einer bestehenden — womoeglich aus
            # Altdaten stammenden — Abwesenheit auf einem Feiertag bleibt
            # aenderbar, statt sie unreparierbar einzufrieren. Typ-agnostisch, wie
            # im CREATE-Zweig.
            if cr.proposed_date:
                _assert_absence_date_bookable(db, cr_tenant_id, cr.proposed_date)
            if _bud_user and _target_type == AbsenceType.VACATION and _target_date:
                # AC-11 / F-5: dasselbe Free-Sondertag-Verbot wie im CREATE-Branch —
                # ein UPDATE darf einen Urlaubstag nicht auf einen soll-freien
                # 24./31.12. verschieben (oder ihn als VACATION dort belassen).
                if _target_date in special_days_service.free_special_days_in_range(
                    db, _bud_user.tenant_id, _target_date, _target_date
                ):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Kein gültiger Arbeitstag (soll-freier Sondertag) — es kann kein Urlaubstag gebucht werden.",
                    )
                _post_days = _vacation_day_contribution(
                    db, _bud_user, _target_date, absence.half_day
                )
                _current_days = (
                    _vacation_day_contribution(db, _bud_user, absence.date, absence.half_day)
                    if (absence.type == AbsenceType.VACATION
                        # wie get_vacation_account: außerhalb des Fensters
                        # zählt die Zeile nicht, gibt also nichts frei
                        and _within_employment_window(_bud_user, absence.date))
                    else 0.0
                )
                # #627: verschiebt der Antrag den Tag über den Jahreswechsel, zählt der
                # frei werdende Tag im anderen Jahr mit.
                ensure_vacation_costs(
                    db, _bud_user, {_target_date: Decimal(str(_post_days))},
                    freed_by_year={absence.date.year: Decimal(str(_current_days))})

            # Audit-Log für Absence-CR UPDATE (alte Werte sichern)
            audit = TimeEntryAuditLog(
                time_entry_id=None,
                user_id=cr.user_id,
                changed_by=current_user.id,
                action="update",
                old_date=absence.date,
                old_start_time=absence.start_time,
                old_end_time=absence.end_time,
                old_note=f"absence:{absence.type.value}:{round(float(absence.hours), 2)}h",
                source="change_request",
                change_request_id=cr.id,
                tenant_id=cr_tenant_id,
            )

            _type_before_update = absence.type
            if cr.proposed_absence_type:
                absence.type = AbsenceType(cr.proposed_absence_type)
            # #312: only set the reason when the CR actually carried one — mirror the
            # type guard above so an unrelated absence-UPDATE (no reason proposed)
            # does not silently clear an existing custom reason.
            if cr.proposed_reason_id is not None:
                absence.reason_id = cr.proposed_reason_id
            elif absence.type != _type_before_update:
                # antrag-14: Typwechsel ohne neuen Grund — der alte Grund passt nicht
                # mehr zum Typ (Label, Maskierung, Kind-krank-Zählung) → löschen.
                absence.reason_id = None
            # H-1: Voll-Tag-Typen aufs Tagessoll des Tages umbuchen — identisch zum
            # CREATE-Pfad (Z.460-466), create_absence und review_vacation_request.
            # Bei Typwechsel (z.B. OVERTIME→VACATION) dürfen NICHT die alten
            # expliziten Stunden bleiben, sonst verbraucht Teilzeit (4h/Tag) bei
            # 8h doppelten Urlaub. Nur OVERTIME behält explizite Stunden.
            _upd_user = db.query(User).filter(
                User.id == cr.user_id, User.tenant_id == cr_tenant_id
            ).first()
            _upd_date = cr.proposed_date or absence.date
            # Fix #3 / Gesamtreview 1.20 (Fund 1): zieht die Abwesenheit auf einen
            # anderen Tag oder wechselt sie den Typ, ersetzt sie die Einträge des
            # Zieltags (unten). Sonst bleiben sie stehen — ein Misch-Tag.
            _clears_day_entries = (
                _upd_date != _orig_abs_date or absence.type != _orig_abs_type
            )
            _upd_is_overtime = absence.type == AbsenceType.OVERTIME
            # #431: Modus aus dem zum DATUM aufgeloesten Snapshot, nicht vom Live-Flag.
            _upd_schedule = (
                get_schedule_for_date(db, _upd_user, _upd_date) if _upd_user else None
            )
            if _upd_user and (not _upd_is_overtime or _upd_schedule.use_daily_schedule):
                _upd_target = float(get_daily_target_for_date(_upd_user, _upd_date, _upd_schedule))
                # Release-Review 1.16.0: half_day mitziehen. Ohne die Halbierung
                # bläht ein reiner Zeit-Edit an einer halbtägigen Abwesenheit die
                # Stunden auf das VOLLE Tagessoll auf — bei SICK/TRAINING wird das
                # als Ist gutgeschrieben, sodass ein halber Krank-Tag plus halber
                # Arbeitstag plötzlich 12 statt 8 Ist-Stunden ergibt.
                absence.hours = round(_upd_target / 2, 6) if absence.half_day else _upd_target  # #592
                # Gesamtreview 1.20 (Fund 1): bleiben die Einträge des Tages
                # stehen (gleicher Tag, gleicher Typ — z. B. nur Uhrzeit oder
                # Notiz geändert an einer mit ``keep_time_entries`` gebuchten
                # Abwesenheit), gilt F1 wie beim Buchen: nur der nicht gearbeitete
                # Rest. Bis hierher fiel die Gutschrift auf das volle Tagessoll
                # zurück — Arbeit UND volle Gutschrift im Ist (Phantom-Saldo).
                if not _clears_day_entries:
                    absence.hours = f1_clamp_for_day(
                        db, _upd_user, _upd_date, float(absence.hours), _upd_target,
                    )
                # Task 15: eine genehmigte Änderung ist eine NEUBUCHUNG durch
                # einen Menschen — hier IST der neue Wert der gebuchte, also
                # wandert er auch in den Rohwert. Nur die gerechnete
                # Rückrechnung (retarget_absence_hours) lässt ihn stehen.
                absence.raw_hours = absence.hours
            elif cr.proposed_absence_hours is not None:
                absence.hours = float(cr.proposed_absence_hours)
                absence.raw_hours = absence.hours
            if cr.proposed_date:
                absence.date = cr.proposed_date
            absence.start_time = cr.proposed_start_time
            absence.end_time = cr.proposed_end_time

            # Neue Werte im Audit nachtragen
            audit.new_date = absence.date
            audit.new_start_time = absence.start_time
            audit.new_end_time = absence.end_time
            audit.new_note = f"absence:{absence.type.value}:{round(float(absence.hours), 2)}h"
            db.add(audit)

            # Fix #3: when the absence moved to a new day or changed type, clear
            # the (new) target day's time entries so absence + entry don't
            # double-count (mirror create_absence). A pure time-only edit on the
            # same day/type leaves entries alone — at creation they were either
            # cleared or kept on purpose (``keep_time_entries``, Misch-Tag: the
            # F1 clamp above then keeps the credit at the unworked rest).
            if _clears_day_entries:
                _delete_day_time_entries(
                    db, cr.user_id, cr_tenant_id, absence.date, current_user.id, cr.id,
                )

            # Fix #5: a VACATION added or removed (type change) or moved (date
            # change) shifts the closure-split budget → re-split BOTH the old and
            # the new year when VACATION is involved on either side.
            if _orig_abs_type == AbsenceType.VACATION:
                _resplit_years.add(_orig_abs_date.year)
            if absence.type == AbsenceType.VACATION:
                _resplit_years.add(absence.date.year)
            if absence.date != _orig_abs_date and absence.closure_id is None:
                _freed_closure_dates.append(_orig_abs_date)

        elif cr.request_type == ChangeRequestType.DELETE:
            # Audit-Log für Absence-CR DELETE
            audit = TimeEntryAuditLog(
                time_entry_id=None,
                user_id=cr.user_id,
                changed_by=current_user.id,
                action="delete",
                old_date=absence.date,
                old_start_time=absence.start_time,
                old_end_time=absence.end_time,
                old_note=f"absence:{absence.type.value}:{round(float(absence.hours), 2)}h",
                source="change_request",
                change_request_id=cr.id,
                tenant_id=cr_tenant_id,
            )
            db.add(audit)
            # Fix #1 (belt-and-suspenders): null any ChangeRequest still
            # referencing this absence before deleting it. The FK is ON DELETE
            # SET NULL on new DBs, but a not-yet-migrated install may still have
            # NO ACTION → the delete would FK-violate (500). Tenant-scoped.
            db.query(ChangeRequest).filter(
                ChangeRequest.absence_id == absence.id,
                ChangeRequest.tenant_id == cr_tenant_id,
            ).update({ChangeRequest.absence_id: None}, synchronize_session=False)
            # Fix #5: deleting a VACATION frees budget the closure split reserved
            # → a closure OVERTIME day can flip back to VACATION (capture the year
            # BEFORE delete, attributes expire afterwards).
            if absence.type == AbsenceType.VACATION:
                _resplit_years.add(absence.date.year)
            if absence.closure_id is None:
                _freed_closure_dates.append(absence.date)
            db.delete(absence)

        # #511: the freed day gets its closure absence back. The employee's
        # anchor lock is held since the top of this function.
        if _freed_closure_dates:
            rebook_freed_closure_days(
                db, cr_tenant_id, cr.user_id, _freed_closure_dates, current_user,
            )


def approval_warnings(db: Session, approval: Approval, *, for_employee: bool) -> List[str]:
    """Hinweise NACH dem Schreiben (:func:`apply_approval`). ``for_employee`` = Text für
    die antragstellende Person (Vorschau) statt für die Verwaltung."""
    cr = approval.cr
    grant_override = approval.grant_override
    warnings: List[str] = []
    # #462: Die Genehmigung ist ein eigener Schreibpfad — auch hier darf die
    # Kappung nicht stumm bleiben. Die Verwaltung genehmigt sonst 07:37 und
    # speichert 07:45, ohne dass es jemand erfaehrt.
    if approval.clamp_result is not None:
        _clamp_user = db.query(User).filter(
            User.id == cr.user_id, User.tenant_id == cr.tenant_id
        ).first()
        _clamp_warn = work_window_service.clamp_warning(
            db, _clamp_user, cr.proposed_date, approval.clamp_result, for_employee=for_employee,
        )
        if _clamp_warn:
            warnings.append(_clamp_warn)
    # R2-F-04: genehmigte Änderung (Zeiteintrag oder Abwesenheit) an einem Tag
    # eines abgeschlossenen Jahres → nur melden, wie die Direktbuchung.
    _closed_warn = mixed_day_service.closed_year_warning(
        db, cr.tenant_id, [cr.proposed_date, cr.original_date], for_employee=for_employee)
    if _closed_warn:
        warnings.append(_closed_warn)

    # #376: weiche Kind-krank-Limit-Warnung (spiegelt create_absence). TOP-LEVEL —
    # NICHT im ArbZG-Block unten, der bei Ganztags-Absencen (kein proposed_start/
    # end_time) übersprungen würde. Deckt CREATE UND UPDATE-in-Kind-krank ab
    # (beide setzen absence.reason_id = cr.proposed_reason_id). Nicht blockierend.
    if (
        cr.entry_kind == "absence"
        and cr.request_type in (ChangeRequestType.CREATE, ChangeRequestType.UPDATE)
        and cr.proposed_reason_id is not None
        and cr.proposed_date is not None
    ):
        cs_reason = db.query(AbsenceReason).filter(
            AbsenceReason.id == cr.proposed_reason_id,
            AbsenceReason.tenant_id == cr.tenant_id,  # F-026
        ).first()
        if cs_reason is not None and cs_reason.tracks_child_sick_limit:
            cs_user = db.query(User).filter(
                User.id == cr.user_id, User.tenant_id == cr.tenant_id
            ).first()
            if cs_user is not None:
                _cs_cap = child_sick_cap(db, cs_user)
                _cs_used = child_sick_days_used(db, cs_user, cr.proposed_date.year)
                if _cs_used > _cs_cap:
                    warnings.append(
                        f"CHILD_SICK_LIMIT: Kind-krank-Anspruch überschritten "
                        f"({_cs_used:.1f} von {_cs_cap} Tagen {cr.proposed_date.year} verbraucht, §45 SGB V)."
                    )

    # NOTE: ArbZG warnings are informational and calculated post-commit.
    # Hard limits (§3 daily max, §4 breaks) are enforced at CR creation time.
    # §6 Abs. 2 / §3 ArbZG: Warnungen bei CREATE/UPDATE-Genehmigung
    if (
        cr.request_type in (ChangeRequestType.CREATE, ChangeRequestType.UPDATE)
        and cr.proposed_start_time
        and cr.proposed_end_time
    ):
        cr_user = db.query(User).filter(User.id == cr.user_id, User.tenant_id == cr.tenant_id).first()
        # E41 (Spec 2026-10-08): der eben geschriebene Eintrag steht schon in der
        # Tabelle — er wird ausgeschlossen und mit seinen GESPEICHERTEN Werten
        # (gekappt, uncredited, Pause) einmal addiert, statt doppelt gezählt zu
        # werden. Die gespeicherten Werte sind genau die angerechnete Zeit, die
        # der Schreibzweig oben aus ``clamp`` übernommen hat (CREATE setzt
        # ``cr.time_entry_id`` auf die neue Zeile) — eine zweite Kappung entfällt.
        _w_entry = (
            db.query(TimeEntry).filter(
                TimeEntry.id == cr.time_entry_id,
                TimeEntry.tenant_id == cr.tenant_id,  # F-026
            ).first()
            if cr.time_entry_id else None
        )
        if cr_user and not cr_user.exempt_from_arbzg and _w_entry is not None and _w_entry.end_time is not None:
            _w_kwargs = dict(
                db=db,
                user_id=cr.user_id,
                entry_date=_w_entry.date,
                start_time=_w_entry.start_time,
                end_time=_w_entry.end_time,
                break_minutes=_w_entry.break_minutes,
                uncredited_minutes=_w_entry.uncredited_minutes,
                exclude_entry_id=_w_entry.id,
                tenant_id=cr.tenant_id,
            )
            daily_hours_cr = _calculate_daily_net_hours(**_w_kwargs)

            # §3 ArbZG: mehr als 10 h (nach „Anerkennen" meldet es ``override_warnings``)
            if daily_hours_cr > MAX_DAILY_HOURS_HARD and not grant_override:
                warnings.append(max_hours_warning(daily_hours_cr))

            # SS6 Abs. 2: Nachtarbeitnehmer-Tageslimit
            if (
                cr_user.is_night_worker
                and is_night_work(_w_entry.start_time, _w_entry.end_time)
                and daily_hours_cr > MAX_NIGHT_WORKER_DAILY_WARN
            ):
                warnings.append(
                    f"§6 ArbZG: Nachtarbeitnehmer – Tageslimit 8h überschritten ({format_hours_hm(daily_hours_cr)} h). "
                    "Verlängerung auf 10h nur mit 1-Monats-Ausgleich zulässig."
                )

            # §3 ArbZG: Wochenarbeitszeit-Warnung (48h)
            weekly = _calculate_weekly_net_hours(**_w_kwargs)
            if weekly > MAX_WEEKLY_HOURS_WARN:
                warnings.append(
                    f"§3 ArbZG: Wochenarbeitszeit {format_hours_hm(weekly)} h überschreitet 48h-Grenze."
                )

            # R1-D-01: §5-Ruhezeit (weich, beide Richtungen) am geschriebenen
            # Eintrag; beim UPDATE nur, wenn sich Datum oder Zeiten geändert haben.
            if (
                cr.request_type == ChangeRequestType.CREATE
                or (_w_entry.date, _w_entry.start_time, _w_entry.end_time)
                != (cr.original_date, cr.original_start_time, cr.original_end_time)
            ):
                warnings.extend(rest_time_service.rest_time_warnings(
                    db, cr_user, _w_entry, exclude_entry_id=_w_entry.id,
                ))

            # Spec 8.3/8.4: weiche Anwesenheits-Warnungen und Pausen-Doppelabzug —
            # nach „Anerkennen" stattdessen die weichen Warnungen aus 13.3 Schritt 6
            # (P4; die 48-h-Warnung steht schon oben). ``_w_entry`` ist der eben
            # geschriebene Eintrag (CREATE- bzw. UPDATE-Zweig). §4 hat die
            # Vorprüfung auf angerechneter Zeit hart geprüft — außer bei einer
            # mitgebrachten Ausnahme oder einem unverändert bestehenden Befund
            # (B1; P14: dann jeweils kein PRESENCE_BREAK zusätzlich).
            if grant_override:
                warnings.extend(credit_override_service.override_warnings(
                    db, cr_user, _w_entry, include_weekly=False,
                ))
            else:
                warnings.extend(presence_service.presence_warnings(
                    db, cr_user, _w_entry.date,
                    break_check_passed=approval.break_check_passed, entry=_w_entry,
                ))

    return warnings


@router.post("/change-requests/bulk-review", response_model=ChangeRequestBulkReviewResult)
def bulk_review_change_requests(
    body: ChangeRequestBulkReview,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """
    Approve or reject many change requests in one call. Each item runs through
    the same precondition checks as the single-review endpoint; failures for
    individual items (stale state, conflicts, non-pending status) are reported
    per-item but do not abort the remaining items.
    """
    if body.action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Ungültige Aktion (approve/reject)")

    items: list[ChangeRequestBulkReviewItemResult] = []
    succeeded = 0
    failed = 0

    single_body = ChangeRequestReview(action=body.action, rejection_reason=body.rejection_reason)

    for request_id in body.request_ids:
        try:
            reviewed = review_change_request(
                request_id=str(request_id),
                review=single_body,
                db=db,
                current_user=current_user,
            )
            items.append(ChangeRequestBulkReviewItemResult(
                request_id=request_id,
                status="approved" if body.action == "approve" else "rejected",
                # #486: die Warnungen der Einzel-Genehmigung durchreichen.
                warnings=list(getattr(reviewed, "warnings", None) or []),
            ))
            succeeded += 1
        except HTTPException as exc:
            # N-4: each successful review_change_request commits before
            # returning, so this rollback only discards the FAILED item's
            # partial (un-committed) flush — earlier successes are already
            # persisted. Continue so the admin doesn't have to retry a 50-item
            # batch after one stale row.
            db.rollback()
            items.append(ChangeRequestBulkReviewItemResult(
                request_id=request_id,
                status="failed",
                error=str(exc.detail),
            ))
            failed += 1
        except Exception:
            # antrag-21: ein DB-Fehler (z. B. Rennen auf uq_tenant_user_date_start)
            # bricht nicht die ganze Sammelgenehmigung ab — Eintrag als fehlgeschlagen
            # melden, die schon genehmigten bleiben gemeldet.
            db.rollback()
            logger.exception("Sammelgenehmigung: Antrag %s fehlgeschlagen", request_id)
            items.append(ChangeRequestBulkReviewItemResult(
                request_id=request_id,
                status="failed",
                error="Unerwarteter Fehler beim Verarbeiten des Antrags.",
            ))
            failed += 1

    return ChangeRequestBulkReviewResult(
        succeeded=succeeded,
        failed=failed,
        items=items,
    )
