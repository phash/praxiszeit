"""R2-D-01: Mindesturlaub-Warnung und „Urlaub ergänzen“ (nur Verwaltung)."""
from datetime import datetime
from decimal import Decimal, InvalidOperation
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


SUPPLEMENT_STEP_DETAIL = (
    "Ergänzter Urlaub nur in Schritten von 0,1 Tagen (z. B. 2,5); 0 entfernt die Ergänzung."
)


class VacationSupplementSet(BaseModel):
    """``PUT /api/admin/users/{id}/vacation-supplements/{year}``: GESAMTWERT der
    Ergänzung des Jahres (0 = entfernen)."""
    days: float = Field(..., ge=0, le=100, allow_inf_nan=False)
    note: Optional[str] = Field(None, max_length=400)

    @field_validator("days", mode="before")
    @classmethod
    def _no_bool(cls, v):
        # R3-E2-09: ``true`` ist keine Tageszahl (sonst still 1 Tag).
        if isinstance(v, bool):
            raise ValueError(SUPPLEMENT_STEP_DETAIL)
        return v

    @field_validator("days")
    @classmethod
    def _step(cls, v: float) -> float:
        # R3-B1-01/R3-B3-02/R3-E2-09: Urlaub rechnet auf 0,1 Tage (Anspruch, Rest,
        # Übertrag). Hundertstel würden still gerundet, Werte unter 0,1 löschten
        # eine bestehende Ergänzung — beides abweisen statt umdeuten.
        try:
            exact = Decimal(str(v))
        except InvalidOperation:  # pragma: no cover — float ist immer darstellbar
            raise ValueError(SUPPLEMENT_STEP_DETAIL)
        if exact % Decimal("0.1") != 0:
            raise ValueError(SUPPLEMENT_STEP_DETAIL)
        return v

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
    # R3-F-02 (nur Liste): wer zuletzt geändert hat, und ob das Jahr abgeschlossen
    # ist (dann nicht mehr änderbar → Übertrag anpassen).
    updated_by_name: Optional[str] = None
    closed: bool = False


class VacationSupplementSetResponse(VacationSupplementResponse):
    # Warnungen der Person NACH dem Speichern (laufendes + nächstes Jahr).
    warnings: List[StatutoryVacationWarning] = []
    # R3-B2-01: Betriebsferien neu aufgeteilt (Urlaub ↔ Überstundenausgleich).
    warning: Optional[str] = None
