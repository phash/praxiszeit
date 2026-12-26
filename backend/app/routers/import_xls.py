"""
Admin-Endpoints für den XLS-Import von historischen Zeiterfassungsdaten.
POST /api/admin/import/preview  — Datei parsen, Vorschau zurückgeben
POST /api/admin/import/confirm  — Import ausführen
"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ValidationError, field_validator
from sqlalchemy.orm import Session
from typing import Optional
import uuid

from app.database import get_db
from app.middleware.auth import require_admin
from app.models import User
from app.services.xls_import_service import (
    ImportedEntry,
    ImportedEntryIn,
    ImportResult,
    MAX_DATA_ROWS,
    parse_xls,
    execute_import,
)

router = APIRouter(
    prefix="/api/admin/import",
    tags=["admin-import"],
    dependencies=[Depends(require_admin)],
)


class PreviewResponse(BaseModel):
    entries: list[ImportedEntry]
    total: int
    conflicts: int
    arbzg_warnings: int
    will_skip: int = 0  # ops-04: Zeilen, die /confirm überspringt


class ConfirmRequest(BaseModel):
    user_id: uuid.UUID
    overwrite: bool
    # E11: Eingabeform ohne die serverseitig abgeleiteten Felder der Vorschau.
    entries: list[ImportedEntryIn]
    filename: Optional[str] = "import.xls"

    @field_validator("entries")
    @classmethod
    def check_row_limit(cls, v):
        # R3-E2-05: dieselbe Obergrenze wie die Vorschau (``parse_xls``).
        if len(v) > MAX_DATA_ROWS:
            raise ValueError(
                f"Es wurden {len(v)} Zeiteinträge übergeben, höchstens {MAX_DATA_ROWS} "
                "sind je Import möglich. Bitte kleinere Zeiträume einzeln importieren."
            )
        return v


@router.post("/preview", response_model=PreviewResponse)
def preview_import(
    file: UploadFile = File(...),
    user_id: uuid.UUID = Form(...),
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    """
    Parst die hochgeladene XLS-Datei und gibt eine Vorschau der zu importierenden
    Einträge zurück, inklusive Konflikt- und ArbZG-Warnung-Flags.
    Führt noch KEINEN Import durch.
    """
    # Benutzer verifizieren (F-026: explicit tenant scoping)
    target_user = db.query(User).filter(
        User.id == user_id,
        User.tenant_id == current_admin.tenant_id,
    ).first()
    if not target_user:
        raise HTTPException(status_code=400, detail="Benutzer nicht gefunden")

    # Size check before reading entire file into memory (5MB limit)
    content = file.file.read(5 * 1024 * 1024 + 1)
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Datei zu groß (max. 5 MB)")

    # Magic-Byte-Guard (Review 2026-06-23): xlrd (seit 2.0 ausschliesslich) liest nur echtes
    # BIFF/.xls (OLE2-Header D0 CF 11 E0). Eine .xlsx/ZIP (PK\x03\x04) oder anderes
    # vorab klar ablehnen, statt xlrd auf Fremdformat laufen zu lassen.
    if not content.startswith(b"\xd0\xcf\x11\xe0"):
        if content[:4] == b"PK\x03\x04":
            raise HTTPException(status_code=400, detail="Bitte eine .xls-Datei hochladen (kein .xlsx/ZIP).")
        raise HTTPException(status_code=400, detail="Ungültiges Dateiformat — es wird eine .xls-Datei (BIFF) erwartet.")

    try:
        entries = parse_xls(content, user_id, db, tenant_id=current_admin.tenant_id)
    except ValidationError:
        # R3-E1-01: Netz für künftige Felder — nie die rohe Pydantic-Meldung
        # (ValidationError ist ein ValueError und landete sonst unten).
        raise HTTPException(
            status_code=400,
            detail="Die Datei enthält eine ungültige Angabe. Bitte die Datei prüfen und erneut hochladen.",
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return PreviewResponse(
        entries=entries,
        total=len(entries),
        conflicts=sum(1 for e in entries if e.has_conflict),
        arbzg_warnings=sum(len(e.arbzg_warnings) for e in entries),
        will_skip=sum(1 for e in entries if e.skip_reason is not None),
    )


@router.post("/confirm", response_model=ImportResult)
def confirm_import(
    body: ConfirmRequest,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    """
    Führt den Import aus. Bei overwrite=True werden Konflikte überschrieben,
    sonst übersprungen. Schreibt Audit-Log-Einträge.
    """
    # F-026: explicit tenant scoping
    target_user = db.query(User).filter(
        User.id == body.user_id,
        User.tenant_id == current_admin.tenant_id,
    ).first()
    if not target_user:
        raise HTTPException(status_code=400, detail="Benutzer nicht gefunden")

    try:
        return execute_import(
            user_id=body.user_id,
            entries=body.entries,
            overwrite=body.overwrite,
            db=db,
            changed_by_id=current_admin.id,
            filename=body.filename or "import.xls",
            tenant_id=current_admin.tenant_id,
        )
    except ValueError as exc:
        # execute_import meldet erwartbare Fehler als ValueError (ops-01)
        raise HTTPException(status_code=400, detail=str(exc))
