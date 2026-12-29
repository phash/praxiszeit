"""#628: Vorschau eines Änderungsantrags für die antragstellende Person.

Keine zweite Rechnung: Der Antrag läuft durch dieselben Schritte wie beim Stellen
(``change_requests.build_change_request``) und bei der Genehmigung
(``admin_change_requests.check_approval`` / ``apply_approval``, danach die
#314-Neuaufteilung), nur mit ``flush`` statt ``commit``. Gemessen wird vorher und
nachher mit den Funktionen, die auch Konto, Urlaub und Journal speisen.

Zurückgerollt wird IMMER, auch bei Ausnahmen (:func:`preview_change_request`).
Aufgerufene Helfer dürfen deshalb weder committen noch nach außen wirken (Mail,
Datei, zweite Sitzung); der Test ``test_628_change_request_preview.py`` hält das fest.
"""
import re
from datetime import date
from typing import Dict, List

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.hours_format import format_hours_hm
from app.models import Absence, AbsenceReason, AbsenceType, TimeEntry, User, UserRole
from app.schemas.change_request import (
    ChangeRequestCreate, ChangeRequestPreview, PreviewDay, PreviewOvertime,
    PreviewRemovedEntry, PreviewVacationYear,
)
from app.services import calculation_service, timezone_service
from app.services.closure_split_service import resplit_after_budget_change
from app.services.export_service import ABSENCE_TYPE_LABELS_DE

# Hinweise tragen vorn einen Code für ``utils/arbzgWarnings.ts``; die Vorschau
# liefert fertige Sätze. Der einzige Code ohne eigenen Text ist die 8-h-Warnung
# nach dem Anerkennen (``credit_override_service.override_warnings``).
_CODE_PREFIX = re.compile(r"^[A-Z][A-Z0-9_]+:\s*")
_BARE_CODE_TEXTS = {"DAILY_HOURS_WARNING": "Tagesarbeitszeit über 8 Stunden (§3 ArbZG)."}


def preview_change_request(db: Session, data: ChangeRequestCreate, user: User) -> ChangeRequestPreview:
    """Was der Antrag nach der Genehmigung ändern würde. Was schon das Stellen ablehnt,
    wirft dieselbe ``HTTPException``; was erst die Genehmigung ablehnt, steht in
    ``approval_blocker``. Hinterlässt nichts in der Datenbank."""
    try:
        return _simulate(db, data, user)
    finally:
        db.rollback()


def _simulate(db: Session, data: ChangeRequestCreate, user: User) -> ChangeRequestPreview:
    # Lazy: die Router importieren diesen Dienst (sonst Zirkelbezug).
    from app.routers.admin_change_requests import (
        OWN_WAIVER_SELF_APPROVAL_DETAIL, OWN_WAIVER_SOLE_ADMIN_HINT,
        apply_approval, approval_warnings, check_approval, effective_waiver,
    )
    from app.routers.admin_users import _tenant_has_other_active_admin
    from app.routers.change_requests import build_change_request

    cr = build_change_request(db, data, user).cr
    db.add(cr)
    db.flush()
    db.refresh(cr)

    # Den Stichtag (#313) nur einmal bestimmen: vorher und nachher zählen dieselben Tage.
    today = timezone_service.today_local()
    cutoff = calculation_service.get_soll_cutoff_date(db, user, today)
    days = sorted({d for d in (cr.original_date, cr.proposed_date) if d is not None})
    before = _measure(db, user, days, today, cutoff)

    waiver_reason, waiver_disabled = effective_waiver(db, cr)
    # Die Vier-Augen-Regel prüft sonst nur der Router: Wer genehmigt, steht noch nicht
    # fest. Die eigene Pausen-Ausnahme der einzigen Verwaltung kann aber niemand genehmigen.
    if (waiver_reason is not None and user.role == UserRole.ADMIN
            and not _tenant_has_other_active_admin(db, user)):
        return ChangeRequestPreview(
            approval_blocker=f"{OWN_WAIVER_SELF_APPROVAL_DETAIL} {OWN_WAIVER_SOLE_ADMIN_HINT}")
    try:
        # Wie die Genehmigung ohne eigene Angabe zum Anerkennen (Sammel-Genehmigung).
        approval = check_approval(
            db, cr, grant_override=bool(cr.request_credit_override),
            waiver_reason=waiver_reason, waiver_disabled=waiver_disabled,
        )
        apply_approval(db, approval, user)
    except HTTPException as exc:
        return ChangeRequestPreview(approval_blocker=str(exc.detail))
    db.flush()
    resplit_hint = resplit_after_budget_change(db, cr.tenant_id, approval.resplit_years, [user.id])
    db.flush()
    db.expire_all()  # gespeicherte statt gesetzter Werte lesen, wie nach dem Commit

    after = _measure(db, user, days, today, cutoff)
    warnings = approval_warnings(db, approval, for_employee=True)
    if resplit_hint:
        warnings.append(resplit_hint)
    if (
        cr.entry_kind == "absence" and cr.proposed_absence_type == AbsenceType.OVERTIME.value
        and after["overtime"] is not None and after["overtime"] < 0
    ):
        warnings.append("Nach der Genehmigung läge das Stundenkonto bei "
                        f"−{format_hours_hm(-after['overtime'])} h.")

    remaining_entries = {
        row.id for row in db.query(TimeEntry.id).filter(
            TimeEntry.tenant_id == user.tenant_id,  # F-026
            TimeEntry.id.in_([e[0] for e in before["entries"]]),
        ).all()
    } if before["entries"] else set()

    return ChangeRequestPreview(
        days=[PreviewDay(
            date=d,
            actual_before=before["actual"][d], actual_after=after["actual"][d],
            absence_before=before["absences"].get(d), absence_after=after["absences"].get(d),
        ) for d in days],
        overtime=None if before["overtime"] is None else PreviewOvertime(
            before=before["overtime"], after=after["overtime"]),
        vacation=[
            PreviewVacationYear(year=y, before=before["vacation"][y], after=after["vacation"][y])
            for y in sorted(before["vacation"])
            if before["vacation"][y] != after["vacation"][y]
            or y in before["vacation_years"] | after["vacation_years"]
        ],
        removed_time_entries=[
            PreviewRemovedEntry(date=d, start_time=start, end_time=end)
            for entry_id, d, start, end in before["entries"] if entry_id not in remaining_entries
        ],
        warnings=[_sentence(w) for w in warnings],
    )


def _measure(db: Session, user: User, days: List[date], today: date, cutoff: date) -> dict:
    """Stand der Person: Ist und Abwesenheit je Tag, Überstundenkonto zum Stichtag,
    Urlaubsrest der berührten Jahre, Zeiteinträge der Tage."""
    absences = db.query(Absence).filter(
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.user_id == user.id,
        Absence.date.in_(days),
    ).order_by(Absence.date, Absence.type).all()
    entries = db.query(TimeEntry).filter(
        TimeEntry.tenant_id == user.tenant_id,  # F-026
        TimeEntry.user_id == user.id,
        TimeEntry.date.in_(days),
    ).order_by(TimeEntry.date, TimeEntry.start_time).all()
    # Folgejahre zählen mit, solange der Rest dorthin weiterwirkt (#627): die
    # Neuaufteilung kann dort Schließtage umbuchen.
    years = {d.year for d in days}
    following = max(years) + 1
    while calculation_service.takes_provisional_carryover(following):
        years.add(following)
        following += 1
    return {
        "actual": {d: float(calculation_service.get_range_actual(db, user, d, d)) for d in days},
        "absences": _absence_labels(db, user, absences),
        "overtime": float(calculation_service.get_overtime_account(
            db, user, today.year, today.month, cutoff_date=cutoff,
        )) if calculation_service.tracks_hours_on(db, user, today) else None,
        "vacation": {
            y: float(calculation_service.get_vacation_account(db, user, y)["remaining_days"])
            for y in years
        },
        "vacation_years": {a.date.year for a in absences if a.type == AbsenceType.VACATION},
        "entries": [(e.id, e.date, e.start_time, e.end_time) for e in entries],
    }


def _absence_labels(db: Session, user: User, absences: List[Absence]) -> Dict[date, str]:
    """Je Tag der Typ (``vacation``, ``sick`` …) bzw. der Name des eigenen Grundes —
    wie ``journal_service``. Stehen zwei Abwesenheiten am Tag, beide im Klartext."""
    reason_ids = {a.reason_id for a in absences if a.reason_id is not None}
    names = {
        r.id: r.name for r in db.query(AbsenceReason).filter(
            AbsenceReason.tenant_id == user.tenant_id,  # F-026
            AbsenceReason.id.in_(reason_ids),
        ).all()
    } if reason_ids else {}
    by_day: Dict[date, List[Absence]] = {}
    for a in absences:
        by_day.setdefault(a.date, []).append(a)

    def label(a: Absence, plain: bool) -> str:
        value = a.type.value
        return names.get(a.reason_id) or (ABSENCE_TYPE_LABELS_DE.get(value, value) if plain else value)

    return {d: ", ".join(label(a, len(rows) > 1) for a in rows) for d, rows in by_day.items()}


def _sentence(warning: str) -> str:
    return _BARE_CODE_TEXTS.get(warning) or _CODE_PREFIX.sub("", warning)
