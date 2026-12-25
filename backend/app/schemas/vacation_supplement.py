"""R2-D-01: Mindesturlaub-Warnung und „Urlaub ergänzen“ (nur Verwaltung)."""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class StatutoryVacationWarning(BaseModel):
    """``calculation_service.statutory_vacation_shortfall`` — das Frontend rechnet nichts nach."""
    year: int
    entered_days: float      # eingetragener Jahresanspruch (Vertrag + ergänzt, ohne Übertrag)
    statutory_days: float    # gesetzlicher Mindesturlaub (BUrlG §§ 3–5)
    missing_days: float      # Vorschlag für „Urlaub ergänzen“
    supplement_days: float   # bisher ergänzt
    reason_code: str
    reason: str
    text: str


class VacationSupplementSet(BaseModel):
    """``PUT /api/admin/users/{id}/vacation-supplements/{year}``: GESAMTWERT der
    Ergänzung des Jahres (0 = entfernen)."""
    days: float = Field(..., ge=0, le=100, allow_inf_nan=False)
    note: Optional[str] = Field(None, max_length=400)

    @field_validator("note")
    @classmethod
    def _strip(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None


class VacationSupplementResponse(BaseModel):
    year: int
    days: float
    note: Optional[str] = None
    updated_at: Optional[datetime] = None


class VacationSupplementSetResponse(VacationSupplementResponse):
    # Warnungen der Person NACH dem Speichern (laufendes + nächstes Jahr).
    warnings: List[StatutoryVacationWarning] = []
    # R3-B2-01: Betriebsferien neu aufgeteilt (Urlaub ↔ Überstundenausgleich).
    warning: Optional[str] = None
