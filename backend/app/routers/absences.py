from fastapi import APIRouter, Depends, HTTPException, Request, status, Query
from fastapi.responses import JSONResponse
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.schemas.validators import PlausibleDate  # Audit 2026-12 (R1-E2-03)
from app.services.date_filters import date_in_year, date_in_month, parse_year_month
from typing import List, Optional
from datetime import date, timedelta
from decimal import Decimal
from app.services.timezone_service import today_local
from app.database import get_db
from app.models import (
    User, Absence, AbsenceType, UserRole, TimeEntry, TimeEntryAuditLog,
    AbsenceReason, AbsenceReasonBehavior, BEHAVIOR_TO_ABSENCE_TYPE, ChangeRequest,
    WorkingHoursChange, CompanyClosure, VacationRequest, VacationRequestStatus, MASKED_ABSENCE_TYPES,
)
from app.middleware.auth import get_current_user
from app.schemas.absence import AbsenceCreate, AbsenceResponse, AbsenceCalendarEntry, TeamAbsenceEntry, NextVacationResponse
from app.services import calculation_service, settings_service, special_days_service
from app.services.closure_split_service import rebook_freed_closure_days, resplit_after_budget_change
from app.routers.admin_helpers import (
    _create_audit_log, ensure_vacation_budget, lock_user_row, zero_hours_absence_detail,
)


# R5-E2-03: Höchstdauer einer direkten Buchung (Tage Abstand Beginn → Ende),
# wie ``vacation_requests``/``company_closures``; Frontend-Zwilling
# ``utils/absenceRules.ts::MAX_SPAN_DAYS``.
MAX_ABSENCE_SPAN_DAYS = 366
ABSENCE_SPAN_DETAIL = "Der Zeitraum darf maximal ein Jahr umfassen"

router = APIRouter(prefix="/api/absences", tags=["absences"])

# P3 / Gesamtreview 1.20 (B1): Abwesenheit buchen (Mitarbeitende) an einem Tag
# mit anerkanntem Zeiteintrag — 409 in ``create_absence``. Wortlaut in
# HANDBUCH-MITARBEITER 4.1, DocViewer und pzweb (Doku-Gate check-doc-sync.sh).
CREDIT_OVERRIDE_ABSENCE_DETAIL = (
    "Am {day} gibt es einen anerkannten Zeiteintrag – bitte an die Verwaltung wenden."
)

# Audit 2026-11-07 (S1-01, #542): für Mitarbeitende gilt bei Abwesenheiten
# dieselbe Regel wie bei Zeiteinträgen — vergangene Tage nur per
# Änderungsantrag (Journal, „Antrag"), weder Anlegen (Zeitraum: Beginn in der
# Vergangenheit) noch Löschen. Vorher war eine nachträglich selbst gebuchte
# Fortbildung angerechnete Arbeitszeit ohne Freigabe, und ein von der
# Verwaltung gebuchter Urlaubstag ließ sich löschen und als Fortbildung neu
# buchen (Urlaubskonto +1). Ersetzt die engere Regel der Security-Review
# 2026-10-26 (nur Tage mit Zeiteinträgen). Wortlaut in HANDBUCH-MITARBEITER 4.1
# und DocViewer (Doku-Gate check-doc-sync.sh).
OVERTIME_HOURS_DETAIL = "Für Überstundenausgleich bitte die Stunden pro Tag angeben (mehr als 0)."
PAST_DAY_ABSENCE_DETAIL = "Für vergangene Tage bitte einen Änderungsantrag stellen."
# S1-01: Tage eines abgeschlossenen Jahres (Jahresabschluss, ``YearCarryover``
# Y+1 mit ``source='year_closing'``) ändern Mitarbeitende nie selbst — der
# eingefrorene Übertrag passte sonst nicht mehr zu den Buchungen.
CLOSED_YEAR_ABSENCE_DETAIL = (
    "Das Jahr {year} ist bereits abgeschlossen – bitte an die Verwaltung wenden."
)
# S1-01: eine Abwesenheit, die jemand anders (die Verwaltung) gebucht hat,
# löschen Mitarbeitende nie selbst — erkannt an der Buchungszeile im
# Änderungsprotokoll (``_booked_by_someone_else``).
FOREIGN_ABSENCE_DELETE_DETAIL = (
    "Diese Abwesenheit hat die Verwaltung eingetragen – bitte an die Verwaltung wenden."
)

# Release-Review 1.20.1: Löschsperren für Mitarbeitende in ``delete_absence``
# (Gegenstück zu MA-ABS-01 in ``create_absence``). Betriebsferien-Tage gehören
# der Verwaltung; genehmigter Urlaub läuft über das Zurückziehen des Antrags
# (nur vor Beginn, ``vacation_requests.withdraw_vacation_request``) oder einen
# Änderungsantrag — sonst kämen die Urlaubstage zurück, der Antrag bliebe
# ``approved`` ohne Abwesenheiten.
CLOSURE_ABSENCE_DELETE_DETAIL = "Betriebsferien-Tage kann nur die Verwaltung ändern."
APPROVED_VACATION_DELETE_DETAIL = (
    "Genehmigter Urlaub – bitte unter „Meine Anträge“ zurückziehen "
    "oder einen Änderungsantrag stellen."
)

# DSGVO Art. 9: in the colleague-facing feeds (team calendar / upcoming), the
# masked bucket must NOT be a 1:1 tell for sick-leave. If only SICK were
# rewritten to "absent" while every other type kept its real value, the unique
# "absent" bucket would let any non-admin deterministically infer a coworker's
# health status. We therefore collapse the sensitive / unspecified types into
# the same generic "absent" bucket; non-sensitive planning types (VACATION,
# TRAINING, OVERTIME) stay truthful so colleagues can still coordinate cover.
_MASKED_ABSENCE_TYPES = MASKED_ABSENCE_TYPES


def _is_sensitive(absence: Absence) -> bool:
    """Art. 9 DSGVO: Krank/Sonstiges/bezahlte Freistellung und jeder eigene
    Grund (#312, z. B. „Reha") gelten als Gesundheitsdaten."""
    return absence.type in _MASKED_ABSENCE_TYPES or absence.reason_id is not None


def _hide_health_data(request: Request, current_user: User, absence: Absence) -> bool:
    """Maskieren? Kolleg:innen sehen fremde sensible Abwesenheiten nur als
    "absent" (Admins und die Person selbst sehen sie). #514: unter
    Impersonation („Login als …") liest ein Admin ohne Art.-9-Protokollzeile
    — dann ist auch die eigene Abwesenheit der Person maskiert, wie in
    ``/journal/me``."""
    if not _is_sensitive(absence):
        return False
    if getattr(request.state, "is_impersonating", False):
        return True
    return current_user.role != UserRole.ADMIN and absence.user_id != current_user.id


@router.get("/daily-target")
def get_daily_target_for_date_endpoint(
    target_date: PlausibleDate = Query(..., alias="date"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get daily target hours for a specific date (for pre-filling absence forms)."""
    schedule = calculation_service.get_schedule_for_date(db, current_user, target_date)
    daily = calculation_service.get_daily_target_for_date(current_user, target_date, schedule)
    # Teil B: Sondertag-/Verkürzungsregel (min(Soll, X), halber Tag, frei) anwenden.
    cfg = special_days_service.get_special_day_config(db, current_user.tenant_id, target_date.year)
    daily = special_days_service.special_day_target(target_date, daily, cfg)
    return {"date": str(target_date), "hours": float(daily)}


@router.get("/", response_model=List[AbsenceResponse])
def list_absences(
    request: Request,
    year: Optional[int] = Query(None, ge=2000, le=2100, description="Filter by year"),
    user_id: Optional[str] = Query(None, description="Filter by user ID (admin only)"),
    skip: int = Query(0, ge=0, le=1_000_000),  # Audit 2026-11-07 (S2-2): OFFSET-Überlauf → 422
    limit: int = Query(default=500, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    List absences.
    Regular users can only see their own absences.
    Admins can filter by user_id.
    """
    # F-026 belt-and-suspenders: explicit tenant scope on top of RLS — the admin
    # branch below accepts an arbitrary user_id from the caller.
    query = db.query(Absence).filter(Absence.tenant_id == current_user.tenant_id)

    # If user_id is provided, only admin can filter by it
    if user_id:
        if current_user.role != UserRole.ADMIN:
            raise HTTPException(status_code=403, detail="Zugriff verweigert")
        # Release-Review 1.29.0: unbekannte Person (gelöscht, fremder Mandant) → 404,
        # bevor die Protokollzeile unten mit ihrer user_id auf PG den FK verletzt (500).
        if not db.query(User.id).filter(
            User.id == user_id,
            User.tenant_id == current_user.tenant_id,  # F-026
        ).first():
            raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")
        query = query.filter(Absence.user_id == user_id)
    else:
        # Regular users only see their own absences
        query = query.filter(Absence.user_id == current_user.id)

    # Filter by year if provided
    if year:
        query = query.filter(date_in_year(Absence.date, year))

    absences = query.order_by(Absence.date.desc()).offset(skip).limit(limit).all()

    # DSGVO Art. 9/32 (Audit M): Admin-Zugriff auf FREMDE Gesundheitsdaten
    # (Krank/Sonstiges/bezahlte Freistellung) protokollieren — eine Zeile pro
    # Request (nicht pro Eintrag), nur beim gezielten Einzel-MA-Adminblick.
    if (
        current_user.role == UserRole.ADMIN
        and user_id
        and str(user_id) != str(current_user.id)
    ):
        # #208 / Art. 9 + Art. 5(2): JEDEN gezielten Admin-Lesezugriff auf fremde
        # Abwesenheiten protokollieren (eine Zeile pro Request) — nicht nur, wenn
        # Gesundheitsdaten IM ERGEBNIS landen. Sonst haengt die Spur am Inhalt:
        # eine gezielte Suche nach Krankmeldungen, die (noch) nichts findet,
        # bliebe unprotokolliert.
        # #312: a custom-reason absence may be health-sensitive (e.g. "Reha"
        # mapped to TRAINING), so it counts as sensitive for the audit trail too
        # — consistent with the colleague-feed masking.
        sensitive = any(
            a.type in _MASKED_ABSENCE_TYPES or a.reason_id is not None
            for a in absences
        )
        db.add(TimeEntryAuditLog(
            time_entry_id=None,
            user_id=user_id,
            changed_by=current_user.id,
            action="health_data_read" if sensitive else "absence_list_read",
            new_note=("Admin-Lesezugriff auf fremde Abwesenheiten "
                      + ("inkl. Gesundheitsdaten" if sensitive else "ohne Gesundheitsdaten")),
            source="dsgvo",
            tenant_id=current_user.tenant_id,
        ))
        db.commit()

    # #514: unter Impersonation Gesundheitsdaten maskieren — Typ "absent",
    # ohne Notiz und Grund (beide können die Diagnose verraten).
    if getattr(request.state, "is_impersonating", False):
        return [
            AbsenceResponse.model_validate(a).model_copy(
                update={"type": "absent", "note": None, "reason_id": None}
            ) if _is_sensitive(a) else a
            for a in absences
        ]
    return absences


@router.get("/calendar", response_model=List[AbsenceCalendarEntry])
def get_absence_calendar(
    request: Request,
    month: str = Query(..., description="Month in YYYY-MM format"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get absence calendar for all employees for a specific month.
    Visible to all authenticated users.
    """
    try:
        year, month_num = parse_year_month(month)
    except ValueError:
        raise HTTPException(status_code=400, detail="Ungültiges Monatsformat (YYYY-MM erwartet)")

    # Get all absences for the month, fetching User columns in the same query
    rows = db.query(
        Absence, User.first_name, User.last_name, User.calendar_color, User.department
    ).join(User).filter(
        # F-026: this standalone calendar query broadcasts absences tenant-wide
        # — pin it to the caller's tenant explicitly, not just via RLS.
        Absence.tenant_id == current_user.tenant_id,
        User.is_active == True,
        User.is_hidden == False,
        date_in_month(Absence.date, year, month_num)
    ).order_by(Absence.date).all()

    # #312: custom-reason labels (batch-loaded once) — shown to admins/owners,
    # masked for colleagues (a custom reason may be health-sensitive, e.g. "Reha").
    # Key on str(id) so the lookup is robust to UUID-vs-string typing (SQLite).
    reason_names = {
        str(r.id): r.name for r in db.query(AbsenceReason.id, AbsenceReason.name)
        .filter(AbsenceReason.tenant_id == current_user.tenant_id).all()
    }

    # Convert to calendar entries (no extra queries needed)
    # DSGVO Art. 9: Krankheitsdaten sind besonders schützenswert.
    # Nicht-Admins sehen fremde Krankmeldungen nur als "absent".
    calendar_entries = []
    for absence, first_name, last_name, calendar_color, department in rows:
        display_type = absence.type.value
        # #312: any custom-reason absence is masked for non-admin colleagues too.
        if _hide_health_data(request, current_user, absence):
            display_type = "absent"
        elif absence.reason_id is not None:
            display_type = reason_names.get(str(absence.reason_id), display_type)
        # DSGVO-Minimierung: die Abteilung (Org-Zuordnung) wird nur Admins
        # ausgeliefert (Filter-Use-Case). Kolleg:innen erhalten den Team-Kalender
        # ohne Abteilungsmerkmal → kein tenant-weites Org-Chart-Broadcast.
        entry_department = department if current_user.role == UserRole.ADMIN else None
        calendar_entries.append(AbsenceCalendarEntry(
            date=absence.date,
            user_first_name=first_name,
            user_last_name=last_name,
            user_color=calendar_color,
            department=entry_department,
            type=display_type,
            hours=absence.hours
        ))

    return calendar_entries


@router.get("/team/upcoming", response_model=List[TeamAbsenceEntry])
def get_team_upcoming_absences(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get upcoming absences for all active employees.
    Visible to all authenticated users.
    Shows unique absence periods (groups consecutive days with same end_date).
    """
    today = today_local()

    # Get all future absences from active users, fetching User columns in the same query
    rows = db.query(
        Absence, User.first_name, User.last_name, User.calendar_color
    ).join(User).filter(
        # F-026: explicit tenant scope on the tenant-wide upcoming-absences feed.
        Absence.tenant_id == current_user.tenant_id,
        User.is_active == True,
        User.is_hidden == False,
        Absence.date >= today
    ).order_by(Absence.date, User.last_name, User.first_name).all()

    # Group by user and end_date to avoid duplicates for date ranges
    seen = set()
    team_absences = []

    # #312: custom-reason labels (shown to admins/owners, masked for colleagues),
    # mirroring the /calendar feed. Key on str(id) (robust to UUID-vs-string).
    reason_names = {
        str(r.id): r.name for r in db.query(AbsenceReason.id, AbsenceReason.name)
        .filter(AbsenceReason.tenant_id == current_user.tenant_id).all()
    }

    # DSGVO Art. 9: Krankheitsdaten sind besonders schützenswert. Es muss
    # derselbe sensible Satz maskiert werden wie im /calendar-Feed
    # (_MASKED_ABSENCE_TYPES), sonst wäre "absent" hier ein 1:1-Indikator für
    # Krankheit (SICK→absent, während OTHER/PAID_LEAVE wahr blieben).
    for absence, first_name, last_name, calendar_color in rows:
        # Create a unique key for this absence period
        key = (absence.user_id, absence.date, absence.end_date or absence.date, absence.type)

        if key not in seen:
            seen.add(key)
            display_type = absence.type.value
            # #312: custom-reason absences are masked for non-admin colleagues too.
            if _hide_health_data(request, current_user, absence):
                display_type = "absent"
            elif absence.reason_id is not None:
                display_type = reason_names.get(str(absence.reason_id), display_type)
            team_absences.append(TeamAbsenceEntry(
                date=absence.date,
                end_date=absence.end_date,
                user_first_name=first_name,
                user_last_name=last_name,
                user_color=calendar_color,
                type=display_type,
                hours=absence.hours,
            ))

    return team_absences


def _vacation_is_running(db: Session, user: User, next_row: Absence, today: date) -> bool:
    """Hat der Urlaub von ``next_row`` (nächster Urlaubstag ab ``today``) schon begonnen?

    Jede Zeile einer Zeitraumbuchung trägt dasselbe ``end_date``. Ein genehmigter
    Änderungsantrag verschiebt einzelne Tage, lässt ``end_date`` aber stehen: deshalb
    muss der nächste Tag noch in der Buchung liegen, und zwischen ihm und dem letzten
    früheren Tag darf kein Arbeitstag ohne Abwesenheit sein (Feiertag, Wochenende und
    Krankheit unterbrechen den Urlaub nicht)."""
    if next_row.end_date is None or next_row.date > next_row.end_date:
        return False
    previous = db.query(func.max(Absence.date)).filter(
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.user_id == user.id,
        Absence.type == AbsenceType.VACATION,
        Absence.closure_id.is_(None),
        Absence.date < today,
        Absence.end_date == next_row.end_date,
    ).scalar()
    if previous is None:
        return False
    absent = {d for (d,) in db.query(Absence.date).filter(
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.user_id == user.id,
        Absence.date > previous,
        Absence.date < next_row.date,
    ).all()}
    between = calculation_service.request_workday_candidates(
        db, user.tenant_id, previous + timedelta(days=1), next_row.date - timedelta(days=1))
    return not calculation_service.absence_booking_dates(
        db, user, [d for d in between if d not in absent], AbsenceType.VACATION)


@router.get("/next-vacation", response_model=Optional[NextVacationResponse])
def get_next_vacation(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get the next upcoming vacation OR company closure for the current user.

    #476: Betriebsferien koennen per #314-Split komplett als
    Ueberstundenausgleich gebucht sein — ein reiner VACATION-Filter liesse den
    Countdown dann leer, obwohl die Praxis bald zu hat. Grundlage fuer die
    Schliessung sind die GEBUCHTEN Abwesenheiten der Person (``closure_id``),
    nicht ``company_closures`` selbst: so gelten ``receives_company_closures``,
    das Beschaeftigungsfenster und Fremd-Abwesenheiten von selbst. Das fruehere
    Ziel gewinnt. Returns null if neither is found.
    """
    today = today_local()

    next_vacation = db.query(Absence).filter(
        Absence.tenant_id == current_user.tenant_id,  # F-026: explizit, nicht nur RLS
        Absence.user_id == current_user.id,
        Absence.type == AbsenceType.VACATION,
        Absence.closure_id.is_(None),  # Schliessungstage laufen unten als "closure"
        Absence.date >= today
    ).order_by(Absence.date.asc()).first()

    next_closure_row = db.query(Absence, CompanyClosure).join(
        CompanyClosure, CompanyClosure.id == Absence.closure_id
    ).filter(
        Absence.tenant_id == current_user.tenant_id,  # F-026
        CompanyClosure.tenant_id == current_user.tenant_id,  # F-026
        Absence.user_id == current_user.id,
        Absence.date >= today,
    ).order_by(Absence.date.asc()).first()

    vacation_started = next_vacation is not None and _vacation_is_running(db, current_user, next_vacation, today)
    vacation_start = today if vacation_started else (next_vacation.date if next_vacation else None)

    if next_closure_row and (not next_vacation or next_closure_row[0].date <= vacation_start):
        closure_absence, closure = next_closure_row
        # Release-Review 1.19.2: die Spanne kommt aus den GEBUCHTEN Tagen der
        # Person, nicht aus closure.start_date/end_date — sonst zaehlte eine im
        # Oktober eintretende Person bis zum Schliessungsbeginn davor, und wer
        # mitten in der Schliessung austritt, saehe deren volles Ende.
        first_booked, last_booked = db.query(
            func.min(Absence.date), func.max(Absence.date)
        ).filter(
            Absence.tenant_id == current_user.tenant_id,  # F-026
            Absence.user_id == current_user.id,
            Absence.closure_id == closure.id,
        ).one()
        # Hat die Schliessung fuer die Person schon begonnen (auch wenn heute
        # ein Wochenende dazwischen liegt), zaehlt sie ab heute.
        start = today if first_booked <= today else closure_absence.date
        return NextVacationResponse(
            date=start,
            end_date=last_booked,
            days_until=(start - today).days,
            kind="closure",
            closure_name=closure.name,
            started=first_booked < today,
        )

    if not next_vacation:
        return None

    return NextVacationResponse(
        date=vacation_start,
        # Per Änderungsantrag hinter das Ende der Buchung verschobener Tag: kein „Bis“ davor.
        end_date=(next_vacation.end_date
                  if next_vacation.end_date and next_vacation.end_date >= next_vacation.date else None),
        days_until=(vacation_start - today).days,
        started=vacation_started,
    )


@router.post("/", response_model=List[AbsenceResponse], status_code=status.HTTP_201_CREATED)
def create_absence(
    absence_data: AbsenceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Create absence entry/entries.
    If end_date is provided, creates entries for all weekdays (Mon-Fri) in the range.
    For vacation type, check if remaining vacation is sufficient.
    """

    # Determine target user (admin can create for others)
    target_user = current_user
    if absence_data.user_id:
        if current_user.role != UserRole.ADMIN:
            raise HTTPException(status_code=403, detail="Zugriff verweigert")
        # F-026: explicit tenant scoping on admin cross-user absence creation
        target_user = db.query(User).filter(
            User.id == absence_data.user_id,
            User.tenant_id == current_user.tenant_id,
        ).first()
        if not target_user:
            raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")

    # #312: a custom absence reason determines the absence TYPE via its base
    # behaviour (the calculation runs on `type`). Resolve it up front so all
    # downstream type-specific logic uses the mapped built-in type; reason_id is
    # stored on the row for the display label/colour.
    reason_id = absence_data.reason_id
    if reason_id is not None:
        reason = db.query(AbsenceReason).filter(
            AbsenceReason.id == reason_id,
            AbsenceReason.tenant_id == current_user.tenant_id,  # F-026
            AbsenceReason.is_active.is_(True),
        ).first()
        if not reason:
            raise HTTPException(status_code=404, detail="Abwesenheitsgrund nicht gefunden oder inaktiv")
        try:
            absence_data.type = BEHAVIOR_TO_ABSENCE_TYPE[AbsenceReasonBehavior(reason.base_behavior)]
        except (KeyError, ValueError):
            raise HTTPException(status_code=400, detail="Ungültiges Basis-Verhalten des Abwesenheitsgrundes")

    # MA-ABS-01: Bei aktivierter Genehmigungspflicht dürfen NICHT-Admins Urlaub
    # nicht direkt buchen (sonst Approval-Bypass über die API) — sie müssen einen
    # Urlaubsantrag stellen. Admins (auch für sich) buchen weiterhin direkt. Greift
    # auch für eigene Gründe, die auf VACATION mappen (Auflösung steht oben).
    if (absence_data.type == AbsenceType.VACATION
            and current_user.role != UserRole.ADMIN
            and settings_service.get_bool_setting(
                db, "vacation_approval_required", current_user.tenant_id, False)):
        raise HTTPException(
            status_code=400,
            detail="Urlaub ist genehmigungspflichtig — bitte einen Urlaubsantrag stellen.",
        )

    # Determine date range
    start_date = absence_data.date
    end_date = absence_data.end_date if absence_data.end_date else absence_data.date

    # Validate date range (equal start/end is a valid single-day absence)
    if end_date < start_date:
        raise HTTPException(
            status_code=400,
            detail="Enddatum darf nicht vor dem Startdatum liegen"
        )
    # R5-E2-03: höchstens ein Jahr je Buchung, alle Rollen — gleiche Grenze und
    # gleicher Wortlaut wie Urlaubsantrag und Betriebsferien. Ein Zahlendreher im
    # Jahr buchte sonst tausende Tage (und ohne ``keep_time_entries`` löschte der
    # Verwaltungsweg die Zeiteinträge dieser Tage).
    if (end_date - start_date).days > MAX_ABSENCE_SPAN_DAYS:
        raise HTTPException(status_code=400, detail=ABSENCE_SPAN_DETAIL)

    # abw-12: Überstundenausgleich mit 0 Stunden bucht 0-h-Zeilen ohne Wirkung.
    if absence_data.type == AbsenceType.OVERTIME and float(absence_data.hours) <= 0:
        raise HTTPException(status_code=400, detail=OVERTIME_HOURS_DETAIL)

    # Audit 2026-11-07 (S1-01): Mitarbeitende buchen vergangene Tage nur per
    # Änderungsantrag, Tage abgeschlossener Jahre gar nicht selbst. VOR jeder
    # Sperre und jedem Schreiben; Admins unverändert.
    if current_user.role != UserRole.ADMIN:
        _assert_employee_may_book_range(db, current_user, start_date, end_date)

    # Arbeitszeitraum-Prüfung (I2)
    if target_user.first_work_day and start_date < target_user.first_work_day:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Datum liegt vor dem ersten Arbeitstag ({target_user.first_work_day.strftime('%d.%m.%Y')})"
        )
    if target_user.last_work_day and end_date > target_user.last_work_day:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Datum liegt nach dem letzten Arbeitstag ({target_user.last_work_day.strftime('%d.%m.%Y')})"
        )

    # Kandidaten-Tage: Mo–Fr ohne Feiertage des Mandanten (F-026) und ohne
    # 'free'-Sondertage (AC-11: soll-freie Tage bekommen keine Absence — sonst
    # kostete ein freier Tag bei VACATION fälschlich einen Urlaubstag).
    # Ultrareview 1.20 (Fund 4): derselbe Helfer wie in den Antragspfaden
    # (``request_workday_candidates``, #496) statt einer eigenen Fassung;
    # ``year_cache`` lädt die Jahresdaten EINMAL je Jahr.
    year_cache: dict = {}
    dates_to_create = calculation_service.request_workday_candidates(
        db, target_user.tenant_id, start_date, end_date, year_cache=year_cache
    )
    # Feiertage ∪ 'free'-Sondertage aus demselben Cache — für die Gutschrifts-
    # Gewichtung der F1-Klemmung unten (``credit_day_weight``).
    holidays: set = set()
    for info in year_cache.values():
        holidays |= info["holidays"] | info["free_special"]

    if not dates_to_create:
        raise HTTPException(
            status_code=400,
            detail="Keine gültigen Arbeitstage im angegebenen Zeitraum"
        )

    # BUG-3 / Review 2026-06-23 (2. Schleife): die User-Zeile ZUERST sperren —
    # VOR den per-Datum-Absence-Locks unten — damit alle Absence-Buchungspfade
    # (create_absence, review_vacation_request, review_change_request,
    # Betriebsferien) dieselbe Lock-Reihenfolge (User -> Absence) nutzen und kein
    # ABBA-Deadlock moeglich ist. Der Lock serialisiert zugleich den Budget-Check
    # + Insert pro MA (kein Budget-Overrun).
    #
    # Audit 2026-07-31 (A2): die Sperre gilt fuer JEDEN Absence-Typ, nicht nur
    # VACATION. Ohne sie schuetzte bei allen anderen Typen allein das
    # ``with_for_update()`` auf der Existenz-Sonde unten — und die laeuft im
    # Normalfall auf eine LEERE Ergebnismenge, die unter READ COMMITTED nichts
    # sperrt. Da das UNIQUE ``(tenant, user, date, TYPE)`` lautet, kollidieren
    # zwei gleichzeitige Buchungen UNTERSCHIEDLICHEN Typs auch auf DB-Ebene
    # nicht: beide gehen durch, und der Tag traegt danach Soll 0 UND Ist +8 h
    # (und ggf. einen verbrauchten Urlaubstag). Das Fenster ist bei
    # Mehrtages-Buchungen deutlich breiter als bei Einzeltagen.
    #
    # Audit 2026-07-31 (Restklasse): die Sperre laeuft ueber den gemeinsamen
    # Helfer und ist damit ``FOR NO KEY UPDATE``. Grund: dieser Pfad schreibt
    # danach Audit-Zeilen mit ``changed_by = handelnder Admin`` — ein
    # impliziter ``FOR KEY SHARE`` auf einer ZWEITEN, nicht geankerten
    # Benutzerzeile, der gegen die sortierte Teilnehmer-Sperre der
    # Betriebsferien ein Sperr-Zyklus war. Ausfuehrliche Begruendung im Kopf
    # von ``admin_helpers``. F-026 steckt im Helfer.
    lock_user_row(db, target_user.tenant_id, target_user.id)

    # Check for existing absences (any type — no double-booking allowed).
    # F-028: with_for_update() on the existence probe closes the race window
    # between this check and the INSERT below. The DB-level unique constraint
    # is (tenant_id, user_id, date, type) — different types on the same day
    # would slip through without the row lock, causing double-booking.
    # Fix #6: alle bestehenden Absences der Ziel-Tage in EINER gesperrten Query
    # laden statt N× .with_for_update().first() (eine Query pro Datum). setdefault
    # behält die erste Zeile je Datum und spiegelt damit das frühere
    # .first()-Verhalten für den Regelfall (höchstens eine Absence je
    # (user, date); das UNIQUE ist (tenant, user, date, type)). Es werden
    # dieselben Zeilen gesperrt; die User-Zeile ist für VACATION bereits oben
    # gesperrt (gleiche Lock-Reihenfolge User -> Absence).
    existing_rows = (
        db.query(Absence)
        .filter(
            Absence.user_id == target_user.id,
            Absence.tenant_id == target_user.tenant_id,
            Absence.date.in_(dates_to_create),
        )
        .with_for_update()
        .all()
    )
    existing_by_date = {}
    for a in existing_rows:
        existing_by_date.setdefault(a.date, a)

    skip_dates = []
    for d in dates_to_create:
        existing = existing_by_date.get(d)

        if existing:
            if existing.type == absence_data.type:
                skip_dates.append(d)  # Skip duplicate of same type (idempotent)
            elif (
                absence_data.type == AbsenceType.SICK
                and absence_data.refund_vacation
                and existing.type == AbsenceType.VACATION
            ):
                # "Krank während Urlaub": die SICK-Buchung ersetzt den Urlaub an
                # diesem Tag. Der Refund-Block weiter unten löscht den VACATION-
                # Eintrag (mit Audit-Log), bevor die SICK-Abwesenheit angelegt
                # wird — daher hier KEIN 409. Ohne diese Ausnahme war
                # refund_vacation totes Feature: der Konflikt-Check schlug immer
                # vor der Urlaubsrückgabe zu (Code-Review 1.8.9, F-B).
                pass
            else:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Am {d.strftime('%d.%m.%Y')} existiert bereits eine Abwesenheit."
                )
    dates_to_create = [d for d in dates_to_create if d not in skip_dates]

    if not dates_to_create:
        raise HTTPException(
            status_code=400,
            detail="Alle Tage im Zeitraum haben bereits eine Abwesenheit dieses Typs"
        )

    # Fix-Welle 4 #3: Vertragshistorie EINMAL je Anfrage laden statt je Tag eine
    # Query in ``get_schedule_for_date`` (F-026: tenant-gefiltert, wie die
    # anderen wh_changes-Preloads). Gesamtreview 1.20 B5 (Nachzug): fuer jeden
    # Typ — die gebuchten Tage unten werden fuer jeden Typ bestimmt.
    wh_changes = calculation_service.user_wh_changes(db, target_user)

    # Gesamtreview 1.20 B5 (Nachzug): welche Tage diese Buchung tatsaechlich
    # bucht, steht VOR dem ersten Schreibschritt fest. Bis hier entschied das
    # erst die Buchungsschleife (Tag ohne Tagessoll bei Stundenzaehlung →
    # ueberspringen) — NACH der Urlaubsrueckgabe und dem Loeschen der
    # Zeiteintraege, die alle Kandidaten-Tage erfassten. An einem
    # uebersprungenen Tag blieb nichts zurueck: der Vertretungsdienst einer
    # Teilzeitkraft am freien Dienstag verschwand mit einer Urlaubswoche, Ist
    # und Saldo sanken. Die Betriebsferien pruefen dieselbe Bedingung bewusst
    # vor dem Loeschen. Rueckgabe, Loeschen, F1-Klemmung und Schleife arbeiten
    # jetzt nur auf ``booked_dates``; Konfliktpruefung und Budget-Vorpruefung
    # sehen weiter alle Kandidaten (die Kosten zaehlen ohnehin nur gebuchte Tage).
    booked_dates = calculation_service.absence_booking_dates(
        db, target_user, dates_to_create, absence_data.type, wh_changes=wh_changes,
    )

    # Audit 2026-07-31 (U1, Serverseite): eine Buchung, die NICHTS bucht, ist ein
    # Fehler — keine 201 mit leerer Liste. Erreichbar, wenn jeder Zieltag ein
    # 0-Stunden-Tag ist (Tagesplan-MA mit ``track_hours``, z. B. Di/Do frei;
    # Zeitraum mit 0 Wochenstunden). Das Monatsjournal meldete sonst
    # „Gespeichert", obwohl nichts entstand. Gesamtreview 1.20 B5 (Nachzug):
    # VOR jedem Schreibschritt — vorher stand die Pruefung hinter der Schleife,
    # und die Zeiteintraege waren bereits zum Loeschen vorgemerkt.
    if not booked_dates:
        raise HTTPException(
            status_code=400,
            detail=zero_hours_absence_detail(dates_to_create),
        )

    # P3 (Spec 2026-10-08, Review PR2 Task 5): ohne ``keep_time_entries`` löscht
    # diese Buchung unten alle Zeiteinträge der Zieltage — auch einen anerkannten
    # (``credit_override``). Für Mitarbeitende ist das derselbe Weg wie das
    # gesperrte DELETE (SEC-PR1-ROLE-03), nur ohne dessen Sperre auf heute:
    # Abwesenheit buchen, wieder löschen, Eintrag neu anlegen — die neue Zeile
    # wäre wieder gekappt (stille Rücknahme ohne Antrag, P11). Deshalb 409, VOR
    # der ersten Schreiboperation (Urlaubsrückgabe, Löschschleife). Die
    # Verwaltung bucht weiter darüber (P3), mit ``keep_time_entries`` bleibt der
    # Eintrag ohnehin stehen. Gesamtreview 1.20 (B1): eigener Text — „bitte per
    # Änderungsantrag" (PUT/DELETE) führte hier ins Leere: einen Antrag, der die
    # Abwesenheit bucht und den Eintrag löscht, gibt es nicht (für heute gar
    # keinen Antrag); die Verwaltung trägt den Tag ein. Das Datum nennt den Tag.
    # Gesamtreview 1.20 B5 (Nachzug): nur gebuchte Tage — an einem Tag ohne
    # Buchung bleibt der Eintrag stehen, es gibt nichts zu schützen.
    if current_user.role != UserRole.ADMIN and not absence_data.keep_time_entries:
        recognized_day = db.query(TimeEntry.date).filter(
            TimeEntry.user_id == target_user.id,
            TimeEntry.tenant_id == current_user.tenant_id,  # F-026
            TimeEntry.date.in_(booked_dates),
            TimeEntry.credit_override.is_(True),
        ).order_by(TimeEntry.date).first()
        if recognized_day:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=CREDIT_OVERRIDE_ABSENCE_DETAIL.format(
                    day=recognized_day[0].strftime('%d.%m.%Y')),
            )

    # For vacation, check remaining vacation days (per year for cross-year ranges).
    # Die User-Zeile ist oben bereits per with_for_update gesperrt (BUG-3 +
    # ABBA-Fix) -> Budget-Check + Insert sind pro MA serialisiert.
    if absence_data.type == AbsenceType.VACATION:
        # #156/T2 + #167: tagebasiert (jeder Tag = 1, Halbtag = 0,5). R1-3: Tage
        # mit 0 h Tagessoll zaehlen nicht — sie fehlen in ``booked_dates``;
        # #431: Modus PRO TAG aufgeloest; #394: Halbtags-Sondertag = 0,5.
        # Alles in ``vacation_day_cost_by_year`` — derselbe Helfer wie in den
        # Antragspfaden (#496). Gesamtreview 1.20 B5: vorher zaehlte hier eine
        # eigene Fassung, die im gleichmaessigen Modus jeden Werktag als
        # Urlaubstag nahm — in einem Zeitraum mit 0 Wochenstunden (Elternzeit)
        # verlangte sie Budget fuer Tage, die danach nie gebucht werden.
        # ``year_cache``: Sondertags-Konfiguration je Jahr EINMAL laden statt je Tag.
        # Nur Jahre mit Kosten > 0 (Gesamtreview 1.20 B5, Nachzug): ein Jahr im
        # Minus sperrt keine Buchung, die dort nichts verbraucht — reine
        # 0-h-Zeitraeume enden schon oben bei „0 Stunden geplant".
        ensure_vacation_budget(
            db, target_user, dates_to_create, bool(absence_data.half_day),
            wh_changes=wh_changes, year_cache=year_cache,
        )

    # If sick leave with vacation refund: remove overlapping vacation entries first
    # (nur gebuchte Tage — Gesamtreview 1.20 B5: an einem Tag ohne Krankbuchung
    # verschwand sonst der Urlaub ersatzlos)
    refunded_vacation_dates = []
    if absence_data.type == AbsenceType.SICK and absence_data.refund_vacation:
        for date in booked_dates:
            vacation_entry = db.query(Absence).filter(
                Absence.user_id == target_user.id,
                Absence.tenant_id == target_user.tenant_id,  # F-026
                Absence.date == date,
                Absence.type == AbsenceType.VACATION
            ).first()
            if vacation_entry:
                # Audit-Log: Urlaubsrückgabe dokumentieren
                audit_log = TimeEntryAuditLog(
                    time_entry_id=None,
                    user_id=target_user.id,
                    changed_by=current_user.id,
                    action="delete",
                    old_date=vacation_entry.date,
                    old_start_time=vacation_entry.start_time,
                    old_end_time=vacation_entry.end_time,
                    old_note=f"absence:{vacation_entry.type.value}:{round(float(vacation_entry.hours), 2)}h",
                    source="vacation_refund",
                    tenant_id=current_user.tenant_id,
                )
                db.add(audit_log)
                # Fix #1 (belt-and-suspenders): null any ChangeRequest referencing
                # the refunded vacation absence before deleting it, so the delete
                # cannot FK-violate (500) on a not-yet-migrated DB. Tenant-scoped.
                db.query(ChangeRequest).filter(
                    ChangeRequest.absence_id == vacation_entry.id,
                    ChangeRequest.tenant_id == target_user.tenant_id,
                ).update({ChangeRequest.absence_id: None}, synchronize_session=False)
                db.delete(vacation_entry)
                refunded_vacation_dates.append(date)

    # Delete existing time entries on affected dates (unless keep_time_entries for mixed days)
    # Gesamtreview 1.20 B5 (Nachzug): nur an gebuchten Tagen — die Abwesenheit
    # ersetzt den Eintrag; wo keine entsteht, bleibt er stehen.
    if not absence_data.keep_time_entries:
        existing_entries = db.query(TimeEntry).filter(
            TimeEntry.user_id == target_user.id,
            TimeEntry.tenant_id == current_user.tenant_id,
            TimeEntry.date.in_(booked_dates),
        ).all()
        for entry in existing_entries:
            _create_audit_log(
                db, entry.id, target_user.id, current_user.id,
                action="delete", old_entry=entry,
                source="absence_creation",
                tenant_id=current_user.tenant_id,
            )
            db.delete(entry)

    # F1 (1.18.0): bleiben Zeiteintraege stehen (keep_time_entries — der „+"-Knopf
    # im Monatsjournal schickt das automatisch, sobald am Tag schon gestempelt
    # wurde), darf die Abwesenheit NICHT das volle Tagessoll bekommen: Ist-
    # gutgeschriebene Typen (SICK/TRAINING) zaehlten sonst gearbeitete Stunden UND
    # volles Tagessoll (8 h Soll, 08–12 gearbeitet ⇒ Ist 12 ⇒ +4 h Phantom-Saldo).
    # Die Stunden werden je Tag auf den NICHT gearbeiteten Rest geklemmt. Die
    # Soll-Seite spiegelt das in calculation_service._day_soll_contribution.
    kept_net_by_date: dict = {}
    if absence_data.keep_time_entries:
        for entry in db.query(TimeEntry).filter(
            TimeEntry.user_id == target_user.id,
            TimeEntry.tenant_id == current_user.tenant_id,  # F-026
            TimeEntry.date.in_(booked_dates),
        ).all():
            kept_net_by_date[entry.date] = (
                kept_net_by_date.get(entry.date, 0.0) + float(entry.net_hours)
            )
    # Spec 9.6 (Review Task 6): die Klemmung rechnet in GUTSCHRIFTS-Einheiten
    # (``credit_day_weight``) — am halben 24./31.12. trägt der Tag nur das halbe
    # Tagessoll, am verkürzten Tag min(t, X). Die Sondertags-Konfiguration
    # braucht es nur für Misch-Tage; kein 24./31.12.-Vorfilter (Teil B: eigene
    # verkürzte Tage wie Rosenmontag stehen in derselben Jahres-Config).
    kept_special_cfgs = special_days_service.configs_for_years(
        db, target_user.tenant_id, {d.year for d in kept_net_by_date})

    # Create absences for all booked dates
    created_absences = []
    for date in booked_dates:
        # #156 Sofortmaßnahme: a full-day absence is always credited with the
        # employee's *own* scheduled daily target — never a caller-supplied value
        # (which the booking form defaults to 8h). That guarantees one absent
        # working day == exactly one day for everyone, regardless of contracted
        # daily hours (Teilzeit). §3 EntgFG requires this for SICK anyway.
        # Only OVERTIME compensation keeps its explicit hours (the amount of
        # overtime being drawn down), unless a per-weekday schedule applies.
        # #431: der Modus kommt aus dem zum DATUM aufgeloesten Snapshot, nicht vom
        # Live-Flag — eine rueckwirkende OVERTIME-Buchung in einen Tagesplan-Zeitraum
        # muss dessen Tagessoll nehmen, nicht das des heutigen Vertrags.
        schedule = calculation_service.get_schedule_for_date(
            db, target_user, date, wh_changes=wh_changes)
        if absence_data.type != AbsenceType.OVERTIME or schedule.use_daily_schedule:
            hours_for_day = float(calculation_service.get_daily_target_for_date(target_user, date, schedule))
            # Review R3 (HIGH): echte 0-h-Tage (z. B. Di/Do einer Mo/Mi/Fr-
            # Teilzeitkraft) bucht nur, wer Stunden zaehlt, NICHT — ohne
            # Stundenzaehlung ist das Tagessoll IMMER 0, und jeder Werktag muss
            # gebucht werden (Stunden 0, tagebasiert gezaehlt, #191). Diese
            # Auswahl steckt seit Gesamtreview 1.20 B5 in ``booked_dates``
            # (``calculation_service.absence_booking_dates``), getroffen vor dem
            # ersten Schreibschritt — hier kommt kein 0-h-Tag mehr an.
            # #167: halber Tag = 0,5 × Tagessoll → zählt diskriminierungsfrei als 0,5
            # Urlaubstag (8h-Tag: 4h; 3h-Tag: 1,5h — je 0,5 Tag). Nicht für OVERTIME.
            if absence_data.half_day:
                hours_for_day = round(hours_for_day / 2, 6)  # #592: Skala des Solls
            # F1 (1.18.0): auf den nicht gearbeiteten Rest des Tages klemmen, wenn
            # ein Zeiteintrag stehen bleibt. Der gewollte Halbtagsfall (½ Urlaub
            # vormittags, nachmittags gearbeitet) bleibt unberuehrt — dort ist
            # bereits 0,5 × Tagessoll ≤ Rest. Nur der Ganztags-Fall wird gekappt.
            # Spec 9.6: DIESELBE Regel wie die Rueckrechnung
            # (``calculation_service.f1_clamp_hours``, Gutschrifts-Einheiten) —
            # sonst meldete ``retarget_absence_hours`` bei unveraendertem Vertrag
            # eine Senkung (9.5 (c)) fuer eine Zeile, die hier gebucht wurde.
            kept_net = kept_net_by_date.get(date, 0.0)
            if kept_net > 0:
                full_target = float(
                    calculation_service.get_daily_target_for_date(target_user, date, schedule)
                )
                w = float(calculation_service.credit_day_weight(
                    date, holidays, kept_special_cfgs.get(date.year),
                    daily_target=Decimal(str(full_target))))
                hours_for_day = calculation_service.f1_clamp_hours(
                    hours_for_day, full_target, kept_net, w)
        else:
            hours_for_day = absence_data.hours

        absence = Absence(
            user_id=target_user.id,
            tenant_id=current_user.tenant_id,
            date=date,
            end_date=end_date if absence_data.end_date else None,  # Store end_date for reference
            type=absence_data.type,
            hours=hours_for_day,
            start_time=absence_data.start_time,
            end_time=absence_data.end_time,
            # #205: Buchungs-Intent persistieren -> tagebasierter, WHChange-stabiler
            # Urlaubsverbrauch (Voll-Tag False, Halbtag True). Bei Zeitraeumen ist
            # half_day per Schema False (Halbtag ist ein Einzeltag-Konzept).
            half_day=absence_data.half_day,
            note=absence_data.note,
            reason_id=reason_id,  # #312
        )
        db.add(absence)
        created_absences.append(absence)
        # Audit 2026-11-07 (S1-01): die Buchung selbst ins Änderungsprotokoll
        # (Art. 5 Abs. 2 DSGVO, §16 ArbZG) — wer gebucht hat, entscheidet beim
        # Löschen durch Mitarbeitende (``_booked_by_someone_else``). Format wie
        # die Antragsgenehmigung (``admin_change_requests``), maskiert über
        # ``admin_time_entries._SENSITIVE_NOTE_TOKENS``.
        db.add(TimeEntryAuditLog(
            time_entry_id=None,
            user_id=target_user.id,
            changed_by=current_user.id,
            action="create",
            new_date=date,
            new_start_time=absence_data.start_time,
            new_end_time=absence_data.end_time,
            new_note=f"absence:{absence_data.type.value}:{round(float(hours_for_day), 2)}h",
            source="manual",
            tenant_id=current_user.tenant_id,
        ))

    # Audit 2026-07-31 (A2): letzte Verteidigungslinie. Die Existenz-Sonde oben
    # laeuft unter der Anker-Sperre, aber eine parallele Sitzung kann ihre Zeile
    # bereits eingefuegt und noch nicht committed haben (die Sonde sieht sie dann
    # nicht, der eigene INSERT wartet am Unique-Index und scheitert nach deren
    # Commit). Das darf keinen nackten IntegrityError -> HTTP 500 geben, sondern
    # dieselbe verstaendliche 409 wie der geprueefte Konfliktfall.
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        _span = (
            dates_to_create[0].strftime("%d.%m.%Y")
            if len(dates_to_create) == 1
            else f"{dates_to_create[0].strftime('%d.%m.%Y')}–{dates_to_create[-1].strftime('%d.%m.%Y')}"
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Für mindestens einen Tag ({_span}) wurde zeitgleich bereits "
                f"eine Abwesenheit gebucht. Bitte die Ansicht neu laden und "
                f"erneut versuchen."
            ),
        )

    # Refresh all created absences
    for absence in created_absences:
        db.refresh(absence)

    # Fix #3 / Fix #8: changes to a user's private vacation shift the remaining
    # budget that the #314 Betriebsferien split reserves up front. Re-split the
    # affected years so a closure day can flip VACATION<->OVERTIME accordingly:
    #  - a freshly booked VACATION (consumes budget), and
    #  - a SICK refund that DELETED overlapping VACATION (frees budget → a closure
    #    OVERTIME day may flip back to VACATION).
    # Nur diese Person, nur offene Jahre; toggle-gated im Helfer.
    _resplit_years: set = set()
    if absence_data.type == AbsenceType.VACATION and created_absences:
        _resplit_years |= {a.date.year for a in created_absences}
    if refunded_vacation_dates:
        _resplit_years |= {d.year for d in refunded_vacation_dates}
    if _resplit_years:
        resplit_after_budget_change(db, target_user.tenant_id, _resplit_years, [target_user.id])
        db.commit()
        for absence in created_absences:
            db.refresh(absence)

    # #376: weiche (nicht blockierende) §45-SGB-V-Warnung. Zählt der aufgelöste
    # Grund gegen das Kind-krank-Limit und überschreitet die Jahres-Summe (inkl.
    # der eben gebuchten Tage) den persönlichen Cap, hänge einen Hinweis an die
    # erzeugten Rows. Die Buchung bleibt bestehen — der Fehltag muss erfassbar
    # sein, auch wenn die Krankenkasse nicht mehr zahlt. Pro distinktem Jahr
    # (Range kann eine Kalendergrenze überspannen; §45 setzt je Jahr zurück).
    child_sick_warnings: list = []
    if reason_id is not None and getattr(reason, "tracks_child_sick_limit", False):
        cap = calculation_service.child_sick_cap(db, target_user)
        for yr in sorted({a.date.year for a in created_absences}):
            used = calculation_service.child_sick_days_used(db, target_user, yr)
            if used > cap:
                child_sick_warnings.append(
                    f"CHILD_SICK_LIMIT: Kind-krank-Anspruch überschritten "
                    f"({used:.1f} von {cap} Tagen {yr} verbraucht, §45 SGB V)."
                )
    # abw-05 (Fix #5): Admin-Direktbuchung in einem abgeschlossenen Jahr — der
    # eingefrorene Übertrag ist danach veraltet. Nur melden, nie neu berechnen.
    stale_warning = calculation_service.stale_year_closing_warning(
        db, target_user.tenant_id, {a.date.year for a in created_absences})
    all_warnings = child_sick_warnings + ([stale_warning] if stale_warning else [])
    for a in created_absences:
        a.warnings = all_warnings

    return created_absences


def _first_closed_year(db: Session, tenant_id, start: date, end: date) -> Optional[int]:
    """Erstes Jahr im Bereich ``start..end`` mit Jahresabschluss (EINE
    Definition: ``calculation_service.closed_years_in_range``), sonst None."""
    closed = calculation_service.closed_years_in_range(
        db, tenant_id, range(start.year, end.year + 1))
    return closed[0] if closed else None


def _assert_employee_may_book_range(
    db: Session, current_user: User, start: date, end: date, *, as_request: bool = False,
) -> None:
    """S1-01: 409, wenn Mitarbeitende diesen Zeitraum nicht selbst buchen dürfen
    (Beginn vor heute → Änderungsantrag; Jahr abgeschlossen → Verwaltung).

    #627: ``as_request`` (Urlaubsantrag) lässt künftige Tage auch in einem
    abgeschlossenen Jahr zu — die Verwaltung entscheidet, und die Genehmigung nennt den
    nötigen erneuten Jahresabschluss. Die Direktbuchung prüft niemand, sie bleibt gesperrt."""
    if as_request and start >= today_local():
        return
    closed_year = _first_closed_year(db, current_user.tenant_id, start, end)
    if closed_year is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=CLOSED_YEAR_ABSENCE_DETAIL.format(year=closed_year),
        )
    if start < today_local():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=PAST_DAY_ABSENCE_DETAIL)


def _booked_by_someone_else(db: Session, absence: Absence) -> bool:
    """S1-01: hat jemand anders als die Person selbst diese Abwesenheit gebucht?

    ``absences`` trägt (noch) keinen ``created_by``. Die Buchung steht aber im
    Änderungsprotokoll: ``create_absence`` und die Antragsgenehmigung schreiben
    je gebuchtem Tag eine Zeile ``action='create'``, ``new_date`` = Tag,
    ``new_note`` = ``absence:<typ>:…``. Maßgeblich ist die JÜNGSTE solche Zeile
    des Tages (je Person und Tag gibt es höchstens eine Abwesenheit). Fehlt sie
    (Bestand vor 1.22.1, Betriebsferien, Urlaubsantrag — die beiden letzten sind
    in ``_assert_employee_may_delete_absence`` eigens gesperrt), gilt die Zeile
    als selbst gebucht."""
    row = (
        db.query(TimeEntryAuditLog.changed_by)
        .filter(
            TimeEntryAuditLog.tenant_id == absence.tenant_id,  # F-026
            TimeEntryAuditLog.user_id == absence.user_id,
            TimeEntryAuditLog.time_entry_id.is_(None),
            TimeEntryAuditLog.action == "create",
            TimeEntryAuditLog.new_date == absence.date,
            TimeEntryAuditLog.new_note.like(f"absence:{absence.type.value}:%"),
        )
        .order_by(TimeEntryAuditLog.created_at.desc())
        .first()
    )
    return row is not None and row[0] is not None and row[0] != absence.user_id


def _assert_employee_may_delete_absence(db: Session, current_user: User, absence: Absence) -> None:
    """409, wenn Mitarbeitende diese eigene Abwesenheit nicht selbst löschen dürfen.

    - Betriebsferien-Tag (``closure_id`` gesetzt) → ``CLOSURE_ABSENCE_DELETE_DETAIL``.
    - Urlaub bei Genehmigungspflicht (``vacation_approval_required``) ODER eine
      Abwesenheit, deren Datum und Typ ein genehmigter Antrag desselben Users abdeckt
      (``date..end_date``; Abwesenheiten tragen keinen Fremdschlüssel auf den
      Antrag, deshalb Abgleich über User + Datum + Status) →
      ``APPROVED_VACATION_DELETE_DETAIL``.
    - S1-01: Tag in einem abgeschlossenen Jahr → ``CLOSED_YEAR_ABSENCE_DETAIL``;
      vergangener Tag → ``PAST_DAY_ABSENCE_DETAIL`` (Änderungsantrag); von
      jemand anderem gebucht → ``FOREIGN_ABSENCE_DELETE_DETAIL``.
    """
    if absence.closure_id is not None:
        raise HTTPException(status_code=409, detail=CLOSURE_ABSENCE_DELETE_DETAIL)
    if absence.type == AbsenceType.VACATION and settings_service.get_bool_setting(
            db, "vacation_approval_required", current_user.tenant_id, False):
        raise HTTPException(status_code=409, detail=APPROVED_VACATION_DELETE_DETAIL)
    # Antraege buchen auch Fortbildung, Ueberstundenausgleich und Sonstiges
    # (``VacationRequest.absence_type``, NULL = vacation; review_vacation_request
    # bucht genau diesen Typ) — die Abdeckung gilt deshalb fuer jeden Typ.
    covered = db.query(VacationRequest.id).filter(
        VacationRequest.tenant_id == current_user.tenant_id,  # F-026
        VacationRequest.user_id == absence.user_id,
        VacationRequest.status == VacationRequestStatus.APPROVED.value,
        func.coalesce(VacationRequest.absence_type, AbsenceType.VACATION.value)
        == absence.type.value,
        VacationRequest.date <= absence.date,
        func.coalesce(VacationRequest.end_date, VacationRequest.date) >= absence.date,
    ).first()
    if covered is not None:
        raise HTTPException(status_code=409, detail=APPROVED_VACATION_DELETE_DETAIL)
    # Audit 2026-11-07 (S1-01): abgeschlossenes Jahr, vergangener Tag, fremde Buchung.
    abs_end = absence.end_date or absence.date
    closed_year = _first_closed_year(db, current_user.tenant_id, absence.date, abs_end)
    if closed_year is not None:
        raise HTTPException(status_code=409, detail=CLOSED_YEAR_ABSENCE_DETAIL.format(year=closed_year))
    if absence.date < today_local():
        raise HTTPException(status_code=409, detail=PAST_DAY_ABSENCE_DETAIL)
    if _booked_by_someone_else(db, absence):
        raise HTTPException(status_code=409, detail=FOREIGN_ABSENCE_DELETE_DETAIL)


@router.delete("/{absence_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_absence(
    absence_id: str,
    rebook_closure: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Delete an absence entry."""
    # F-026: the rule explicitly requires an explicit tenant filter on .delete()
    # lookups, not RLS alone.
    absence = db.query(Absence).filter(
        Absence.id == absence_id,
        Absence.tenant_id == current_user.tenant_id,
    ).first()

    if not absence:
        raise HTTPException(status_code=404, detail="Abwesenheit nicht gefunden")

    # Check permissions
    if absence.user_id != current_user.id and current_user.role != UserRole.ADMIN:
        # #120: 404 statt 403 — fremde (Same-Tenant-)Abwesenheit wird wie eine
        # unbekannte behandelt, kein Existenz-Leak via Response-Code.
        raise HTTPException(status_code=404, detail="Abwesenheit nicht gefunden")

    # Release-Review 1.20.1: Löschsperren für Mitarbeitende — VOR jeder Sperre
    # und jedem Schreiben. Admins unverändert.
    if current_user.role != UserRole.ADMIN:
        _assert_employee_may_delete_absence(db, current_user, absence)

    # Audit 2026-07-31 (uebernommen aus Welle C): Anker-Sperre auf der
    # Benutzerzeile VOR dem Anfassen der abhaengigen Zeilen. Die Sperrreihenfolge
    # ist im ganzen Projekt Benutzer -> Antrag/Abwesenheit (create_absence,
    # review_change_request, Betriebsferien). Der Loeschpfad wich als einziger ab:
    # die Session ist ``autoflush=False``, der oben per ``db.add`` vorgemerkte
    # Audit-Log-INSERT (der ueber seinen Fremdschluessel implizit ein
    # ``FOR KEY SHARE`` auf ``users`` nimmt) wird erst beim ``flush()`` unten
    # ausgefuehrt — die ChangeRequest-Zeile wurde also ZUERST gesperrt. Damit
    # konnten ein Loeschen und eine gleichzeitige Antrags-Genehmigung ueber Kreuz
    # aufeinander warten (ABBA); Postgres schoss einen der beiden mit
    # ``deadlock detected`` ab (HTTP 500 fuer den Anwender).
    # Audit 2026-07-31 (Restklasse): ueber den gemeinsamen Helfer, also
    # ``FOR NO KEY UPDATE`` — siehe Kopf von ``admin_helpers``. F-026 im Helfer.
    lock_user_row(db, current_user.tenant_id, absence.user_id)

    # DSGVO Art. 5 Abs. 2: Audit-Log vor Löschung.
    # Abschluss-Review 2026-07-31: steht NACH der Anker-Sperre. Fachlich ist die
    # Reihenfolge egal (beides landet in derselben Transaktion), fuer die
    # Sperrreihenfolge nicht: der INSERT nimmt ueber ``user_id``/``changed_by``
    # ein ``FOR KEY SHARE`` auf ``users``. Vor dem Anker platziert, haengt die
    # Korrektheit allein daran, dass ``SessionLocal`` mit ``autoflush=False``
    # laeuft — ein spaeteres Einschalten von autoflush (oder ein
    # zwischengeschobenes ``db.flush()``) wuerde ihn VOR die Sperre ziehen und
    # dieselbe Sperr-Eskalation ausloesen wie in ``company_closures``. Nach dem
    # Anker ist die Reihenfolge unabhaengig von der Session-Konfiguration richtig.
    db.add(TimeEntryAuditLog(
        time_entry_id=None,
        user_id=absence.user_id,
        changed_by=current_user.id,
        action="delete",
        old_date=absence.date,
        old_note=f"absence:{absence.type.value}:{round(float(absence.hours), 2)}h",
        source="manual",
        tenant_id=current_user.tenant_id,
    ))

    # Fix #1 (belt-and-suspenders): null any ChangeRequest referencing this
    # absence so the delete cannot FK-violate (500) on a not-yet-migrated DB
    # where the FK is still NO ACTION. Tenant-scoped.
    db.query(ChangeRequest).filter(
        ChangeRequest.absence_id == absence.id,
        ChangeRequest.tenant_id == current_user.tenant_id,
    ).update({ChangeRequest.absence_id: None}, synchronize_session=False)

    # Fix #8: snapshot the year/type/tenant BEFORE the delete (attributes expire
    # after flush) so we can re-split the closures of the affected year.
    _was_vacation = absence.type == AbsenceType.VACATION
    _abs_year = absence.date.year
    _abs_tenant = absence.tenant_id
    # #511: snapshot for the closure rebooking below (a closure day the admin
    # deletes on purpose is never rebooked).
    _abs_user_id = absence.user_id
    _abs_date = absence.date
    _was_closure_day = absence.closure_id is not None

    # abw-05 (Fix #5): Löschen in abgeschlossenem Jahr → 200 + {"warning"} wie
    # ``delete_closure`` (nur die Verwaltung erreicht das; MA sind gesperrt).
    stale_warning = calculation_service.stale_year_closing_warning(
        db, absence.tenant_id, [absence.date.year])

    db.delete(absence)
    db.flush()

    # #511: a day freed inside a Betriebsferien gets its closure absence back.
    # Release review 1.20.3: an admin who REPLACES the absence (journal: DELETE
    # then POST of the new type) sends ``rebook_closure=false``; rebooking here
    # made that POST fail with 409 and the original record was lost.
    skip_rebook = not rebook_closure and current_user.role == UserRole.ADMIN
    if not _was_closure_day and not skip_rebook:
        rebook_freed_closure_days(db, _abs_tenant, _abs_user_id, [_abs_date], current_user)

    # Fix #8: deleting a VACATION absence frees budget that the #314 Betriebsferien
    # split reserves up front → a closure OVERTIME day may flip back to VACATION.
    # Re-split the affected year (toggle-gated, open years only; flush above ensures
    # the deleted day no longer counts in the budget snapshot).
    if _was_vacation:
        resplit_after_budget_change(db, _abs_tenant, {_abs_year}, [_abs_user_id])

    db.commit()

    if stale_warning:
        return JSONResponse(status_code=200, content={"warning": stale_warning})
    return None
