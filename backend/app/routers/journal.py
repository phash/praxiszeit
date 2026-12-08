# backend/app/routers/journal.py
"""Journal-Router: Monatsjournal für Admin und Mitarbeiter."""
import logging
import re
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from datetime import datetime, timedelta, timezone

from app.database import get_db
from app.models import User, TimeEntryAuditLog
from app.middleware.auth import get_current_user, require_admin
from app.core.limiter import limiter
from app.services import journal_service, export_service, ods_export_service
from app.services.date_filters import parse_year_month
from app.services.timezone_service import now_local
from app.schemas.journal import JournalResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["journal"])

# calc-12: Entprellfenster des Art.-9-Leseprotokolls je (Admin, Person, Monat).
HEALTH_READ_AUDIT_DEBOUNCE = timedelta(minutes=10)


@router.get("/admin/users/{user_id}/journal", response_model=JournalResponse)
def get_user_journal(
    user_id: str,
    year: int = Query(default=None, ge=2000, le=2100, description="Jahr (Standard: aktuell)"),
    month: int = Query(default=None, ge=1, le=12, description="Monat 1-12 (Standard: aktuell)"),
    include_health_data: bool = Query(False, description="Krankheitsdaten einschließen (Art. 9 DSGVO)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Monatsjournal eines Mitarbeiters (Admin-Zugriff).

    Fix #6 (Art. 9 DSGVO): SICK-Tage sind standardmäßig maskiert; mit
    ``include_health_data=true`` werden sie ausgeliefert und der Zugriff im
    F-020-Audit (action="health_data_read") protokolliert — konsistent zu
    reports.py.
    """
    now = now_local()
    year = year or now.year
    month = month or now.month

    # F-026: explicit tenant scoping
    user = db.query(User).filter(
        User.id == user_id,
        User.tenant_id == current_user.tenant_id,
    ).first()
    if not user:
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")

    result = journal_service.get_journal(
        db, user, year, month, include_health_data=include_health_data,
    )

    # F-020: audit the sensitive health-data read (Art. 9) — only persisted after
    # the journal was built successfully (no orphan audit on a failed build).
    if include_health_data:
        logger.info(
            "DSGVO-Datenzugriff: Monatsjournal %s-%02d von %s gelesen von Admin %s",
            year, month, user.username, current_user.username,
        )
        note = (
            f"Monatsjournal {year}-{month:02d} von {user.username} "
            f"(inkl. Krankheitsdaten) gelesen von Admin: {current_user.username}"
        )
        # calc-12: das Journal lädt nach jedem Speichern neu — ein Bearbeitungs-
        # vorgang soll EIN Protokollzeile (Admin, Person, Monat) ergeben, nicht
        # eine je Neuladen. Innerhalb des Fensters wird nicht erneut protokolliert.
        recent = db.query(TimeEntryAuditLog.id).filter(
            TimeEntryAuditLog.tenant_id == current_user.tenant_id,  # F-026
            TimeEntryAuditLog.action == "health_data_read",
            TimeEntryAuditLog.user_id == user.id,
            TimeEntryAuditLog.changed_by == current_user.id,
            TimeEntryAuditLog.new_note == note,
            TimeEntryAuditLog.created_at >= datetime.now(timezone.utc) - HEALTH_READ_AUDIT_DEBOUNCE,
        ).first()
        if recent is None:
            db.add(TimeEntryAuditLog(
                time_entry_id=None,
                # Security-Review 2026-10-26: ``user_id`` = betroffene Person (wie
                # absences.list_absences), ``changed_by`` = lesender Admin.
                user_id=user.id,
                changed_by=current_user.id,
                action="health_data_read",
                source="dsgvo",
                new_note=note,
                tenant_id=current_user.tenant_id,
            ))
            db.commit()

    return result


@router.get("/journal/me", response_model=JournalResponse)
def get_my_journal(
    request: Request,
    year: int = Query(default=None, ge=2000, le=2100, description="Jahr (Standard: aktuell)"),
    month: int = Query(default=None, ge=1, le=12, description="Monat 1-12 (Standard: aktuell)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Monatsjournal des aktuell eingeloggten Mitarbeiters.

    Security-Review 2026-10-26 (Art. 9 DSGVO): unter Impersonation (#370) liest
    ein Admin — Gesundheitsdaten dann maskiert wie im Admin-Journal ohne
    ``include_health_data``.
    """
    now = now_local()
    year = year or now.year
    month = month or now.month

    impersonating = bool(getattr(request.state, "is_impersonating", False))
    return journal_service.get_journal(
        db, current_user, year, month, include_health_data=not impersonating,
    )


# #596: Media-Types wie die Admin-Exporte in ``routers/reports.py``.
_EXPORT_MEDIA_TYPES = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "ods": "application/vnd.oasis.opendocument.spreadsheet",
}
_UMLAUTS = str.maketrans({
    "ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss",
})


def _safe_filename_part(name: str) -> str:
    """#596: Nachname für den Dateinamen — nur ``[A-Za-z0-9_-]``.

    Umlaute werden umschrieben (ä→ae, ö→oe, ü→ue, ß→ss), jedes andere Zeichen
    wird ``_``; ein leerer Name ergibt ``Mitarbeiter``.
    """
    part = re.sub(r"[^A-Za-z0-9_-]", "_", (name or "").translate(_UMLAUTS))
    return part or "Mitarbeiter"


@router.get("/journal/me/export")
@limiter.limit("20/minute")
def export_my_month(
    request: Request,
    month: str = Query(..., description="Monat im Format YYYY-MM"),
    format: Literal["pdf", "xlsx", "ods"] = Query(..., description="Dateiformat"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """#596: eigene Monatsübersicht als PDF/Excel/ODS herunterladen.

    Dieselben Exporter wie der Admin-Monatsreport, aber nur mit der
    angemeldeten Person (``only_user``) und im eigenen Mandanten (F-026) — es
    gibt bewusst keinen Parameter für eine fremde Person. Ein Monat außerhalb
    des Beschäftigungsfensters liefert trotzdem eine Datei (Blatt mit Nullen),
    wie der Admin-Export für eine aktive Person. Rechtsbeleg: voller Monat,
    kein Saldo-Stichtag.
    """
    try:
        year, month_num = parse_year_month(month)
    except ValueError:
        raise HTTPException(status_code=422, detail="Ungültiges Monatsformat (YYYY-MM erwartet)")
    # Wie ``GET /journal/me`` (2000–2100): ein unbegrenztes Jahr ließe die
    # Kontoberechnung Jahrtausende iterieren bzw. ``date()`` mit 500 scheitern.
    if not 2000 <= year <= 2100:
        raise HTTPException(status_code=422, detail="Ungültiges Monatsformat (YYYY-MM erwartet)")

    # Art. 9 DSGVO (Security-Review 2026-10-26, wie ``GET /journal/me``): die
    # eigenen Gesundheitsdaten stehen im Klartext; unter Impersonation (#370)
    # liest ein Admin → maskiert. Kein ``_audit_health_export``: das
    # Leseprotokoll gilt dem Zugriff der Verwaltung auf FREMDE Daten, hier lädt
    # die Person ihre eigenen herunter (unter Impersonation ist ohnehin maskiert).
    impersonating = bool(getattr(request.state, "is_impersonating", False))
    include_health_data = not impersonating

    if format == "pdf":
        generate = export_service.generate_monthly_report_pdf
    elif format == "ods":
        generate = ods_export_service.generate_monthly_report
    else:
        generate = export_service.generate_monthly_report
    file_obj = generate(
        db, year, month_num, include_health_data,
        tenant_id=current_user.tenant_id, only_user=current_user,
    )

    filename = (
        f"PraxisZeit_Monat_{year}-{month_num:02d}_"
        f"{_safe_filename_part(current_user.last_name)}.{format}"
    )
    db.close()  # F-053: Verbindung vor dem Streamen freigeben
    return StreamingResponse(
        file_obj,
        media_type=_EXPORT_MEDIA_TYPES[format],
        headers={"Content-Disposition": f'attachment; filename="{filename}"; filename*=UTF-8\'\'{quote(filename)}'},
    )
