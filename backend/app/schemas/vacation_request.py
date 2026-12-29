from pydantic import BaseModel, ConfigDict, Field, field_validator
from datetime import date, datetime
from datetime import date as _date_type
from typing import List, Optional, Literal
import uuid

from app.schemas.validators import (
    PlausibleDate,
    validate_half_day_single_day,
    validate_vr_absence_type,
)


class VacationRequestCreate(BaseModel):
    date: PlausibleDate  # Audit 2026-12 (R1-E2-03/04): Eingabegrenze
    end_date: Optional[PlausibleDate] = None
    # Release-Review 1.16.0: Grenzen wie in VacationRequestUpdate und AbsenceBase.
    # Ohne sie ergab `hours: 1000` beim COMMIT einen numeric-Overflow der
    # numeric(5,2)-Spalte → HTTP 500 statt 422, und `hours: -8` legte einen Antrag
    # an, den die Genehmigung unverändert als negative Absence-Stunden buchte.
    hours: float = Field(..., ge=0, le=24)
    note: Optional[str] = Field(None, max_length=2000)  # Audit 2026-11-07 (S2-2)
    absence_type: Optional[str] = "vacation"
    half_day: bool = False  # #167: halber Urlaubstag

    @field_validator('absence_type')
    @classmethod
    def validate_absence_type(cls, v):
        return validate_vr_absence_type(v, allow_none=False)  # #219: shared

    @field_validator('end_date')
    @classmethod
    def end_date_after_start(cls, v, info):
        if v is not None and 'date' in info.data and v < info.data['date']:
            raise ValueError('end_date muss nach date liegen')
        return v

    @field_validator('half_day')
    @classmethod
    def half_day_single_day(cls, v, info):
        return validate_half_day_single_day(v, info)  # #219: shared


class VacationRequestPreviewCreate(VacationRequestCreate):
    """#628: wie beim Anlegen; ``request_id`` = der eigene offene Antrag, den diese
    Eingaben ersetzen würden (Bearbeiten)."""
    request_id: Optional[uuid.UUID] = None


class VacationPreviewYear(BaseModel):
    """Urlaub eines Jahres in Tagen: ``available − pending_other − cost = plannable_after``."""
    year: int
    remaining: float               # Resturlaub laut Konto
    # Rest + umwandelbare Schließtage (#314) + voraussichtlicher Übertrag − fürs Folgejahr
    # verplant; vor den offenen Anträgen DIESES Jahres (die der Nachbarjahre wirken schon)
    available: float
    provisional_carryover: float   # auch negativ; wie auf der Karte „Urlaub {Jahr}“
    reserved_for_next_year: float
    pending_other: float           # andere offene Anträge
    cost: float                    # dieser Antrag
    from_previous_year: float      # davon aus dem Rest des Vorjahres
    plannable_after: float         # „noch verplanbar“ auf der Karte nach der Genehmigung


class ClosureConversion(BaseModel):
    """#314: Schließtag, der durch den Antrag Überstundenausgleich wird."""
    date: date
    hours: float  # um so viel sinkt das Konto


class OvertimePreview(BaseModel):
    """Stunden mit Vorzeichen, negativ = senkt das Konto; die Summe ist ``balance_after``."""
    balance: float       # Konto jetzt
    planned: float       # schon gebuchter künftiger Ausgleich, auch nach dem 31.12.
    pending: float       # andere offene Urlaubs- und Änderungsanträge vom Typ Ausgleich
    this_request: float
    balance_after: float


class VacationRequestPreview(BaseModel):
    """#628: was der Antrag bewirkt, bevor er gestellt wird."""
    days: float
    counted_dates: List[date]
    approval_blocker: Optional[str] = None  # was erst die Genehmigung ablehnen würde
    warnings: List[str] = Field(default_factory=list)
    years: List[VacationPreviewYear] = Field(default_factory=list)
    closure_conversion: List[ClosureConversion] = Field(default_factory=list)
    overtime: Optional[OvertimePreview] = None


class VacationRequestUpdate(BaseModel):
    """Partial update for a PENDING vacation request.

    All fields optional — caller may patch any subset. The router
    re-validates the full effective state (start <= end, budget,
    work-day window, overlap with other pending) after merging.

    `extra="forbid"` rejects unknown fields so a future refactor that
    blindly assigns `data.model_dump(exclude_unset=True)` cannot become
    a mass-assignment vector (e.g. status, reviewed_by, user_id).
    """

    model_config = ConfigDict(extra="forbid")

    date: Optional[PlausibleDate] = None
    end_date: Optional[PlausibleDate] = None
    hours: Optional[float] = Field(None, ge=0, le=24)
    note: Optional[str] = Field(None, max_length=2000)  # S2-2
    absence_type: Optional[str] = None
    # Release-Review 1.18.2: half_day war hier bisher nicht führbar (extra="forbid"
    # → 422). Die Flagge blieb beim Umbau auf einen Zeitraum still gesetzt, und die
    # Genehmigung halbierte danach JEDEN Werktag der Spanne. Der Router prüft die
    # Einzeltag-Invariante gegen den EFFEKTIVEN Wert (gemergt aus Payload + DB) —
    # damit ist der Umbau auf einen Zeitraum möglich, aber nur mit half_day=False.
    half_day: Optional[bool] = None

    @field_validator('absence_type')
    @classmethod
    def validate_absence_type(cls, v):
        return validate_vr_absence_type(v, allow_none=True)  # #219: shared


class VacationRequestReview(BaseModel):
    action: Literal["approve", "reject"]
    rejection_reason: Optional[str] = Field(None, max_length=2000)  # S2-2


class VacationRequestResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    date: date
    end_date: Optional[date] = None
    hours: float
    # #496: Tage, die der Antrag kostet — Regel der Buchung (Tagesplan je Datum,
    # Halbtag 0,5, freie/halbe Sondertage), siehe calculation_service.request_day_count.
    days: Optional[float] = None
    absence_type: str = "vacation"
    half_day: bool = False  # #167
    note: Optional[str] = None
    status: str
    rejection_reason: Optional[str] = None
    reviewed_by: Optional[uuid.UUID] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    # Last-edit tracking (Issue: DSGVO transparency) — drives the
    # "Bearbeitet von Admin XY am ..." badge on the MA's view.
    last_modified_by: Optional[uuid.UUID] = None
    last_modified_at: Optional[datetime] = None
    last_modifier_first_name: Optional[str] = None
    last_modifier_last_name: Optional[str] = None

    # Enriched fields (populated by router)
    user_first_name: Optional[str] = None
    user_last_name: Optional[str] = None
    reviewer_first_name: Optional[str] = None
    reviewer_last_name: Optional[str] = None

    # Fix #5: nur nach der Genehmigung — Tage in einem abgeschlossenen Jahr.
    warning: Optional[str] = None
    # Weitere Hinweise nach der Genehmigung (#314: Betriebsferien neu aufgeteilt).
    warnings: List[str] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)
