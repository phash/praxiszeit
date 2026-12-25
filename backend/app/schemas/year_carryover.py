from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator
from uuid import UUID
from datetime import datetime
from typing import Optional

CARRYOVER_STEP_DETAIL = "Resturlaub nur in Schritten von 0,1 Tagen (z. B. 2,5)."


class YearCarryoverCreate(BaseModel):
    """Create or update year carryover for a user."""
    overtime_hours: float = Field(default=0, ge=-9999, le=9999)
    vacation_days: float = Field(default=0, ge=-50, le=50)

    @field_validator("vacation_days")
    @classmethod
    def _tenth_step(cls, v: float) -> float:
        # R4-B3-01: Urlaub rechnet auf 0,1 Tage (wie „Urlaub ergänzen“,
        # ``vacation_supplement.SUPPLEMENT_STEP_DETAIL``) — Hundertstel abweisen
        # statt still runden. Frontend-Zwilling ``utils/vacationMinimum.isTenthStep``.
        if Decimal(str(v)) % Decimal("0.1") != 0:
            raise ValueError(CARRYOVER_STEP_DETAIL)
        return v


class YearCarryoverResponse(BaseModel):
    """Year carryover response."""
    id: UUID
    user_id: UUID
    year: int
    overtime_hours: float
    vacation_days: float
    created_at: datetime
    updated_at: datetime
    # R3-B2-01 / Fix #5: Hinweis nach dem Speichern (Betriebsferien neu aufgeteilt,
    # abgeschlossenes Jahr); im GET-Listing leer.
    warning: Optional[str] = None

    @field_serializer('id', 'user_id')
    def serialize_uuid(self, value: UUID) -> str:
        return str(value)

    model_config = ConfigDict(from_attributes=True)
