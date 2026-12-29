from pydantic import BaseModel, ConfigDict, Field, field_serializer
from uuid import UUID
from datetime import datetime
from typing import Optional


class YearCarryoverCreate(BaseModel):
    """Create or update year carryover for a user."""
    overtime_hours: float = Field(default=0, ge=-9999, le=9999)
    vacation_days: float = Field(default=0, ge=-50, le=50)


class CarryoverSuggestion(BaseModel):
    """#627: berechneter Stand zum 31.12. des Vorjahres als Vorschlag für die
    Vorjahresübernahme. ``available=False``, solange das Vorjahr läuft oder wenn die
    Person erst danach angelegt wurde."""
    available: bool
    overtime_hours: Optional[float] = None
    vacation_days: Optional[float] = None  # None trotz ``available``: Urlaub vor dem Start fehlt


class YearCarryoverResponse(BaseModel):
    """Year carryover response."""
    id: UUID
    user_id: UUID
    year: int
    overtime_hours: float
    vacation_days: float
    created_at: datetime
    updated_at: datetime
    # R-RF-04: 'manual' (von Hand, löschbar über DELETE …/carryovers/{year}) oder
    # 'year_closing' (nur über „Jahresabschluss löschen“).
    source: Optional[str] = None
    # R3-B2-01 / Fix #5: Hinweis nach dem Speichern (Betriebsferien neu aufgeteilt,
    # abgeschlossenes Jahr); im GET-Listing leer.
    warning: Optional[str] = None

    @field_serializer('id', 'user_id')
    def serialize_uuid(self, value: UUID) -> str:
        return str(value)

    model_config = ConfigDict(from_attributes=True)
