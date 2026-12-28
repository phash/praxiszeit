"""„Stunden auszahlen“ (nur Verwaltung)."""
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, StrictInt, field_validator

PayoutReason = Literal["minijob_exceedance", "overtime"]


class OvertimePayoutSet(BaseModel):
    """``PUT /api/admin/users/{id}/overtime-payouts/{year}/{month}``: GESAMTWERT
    des Monats in ganzen Minuten (entfernen über DELETE)."""
    minutes: StrictInt = Field(..., ge=1, le=60 * 744)
    reason: PayoutReason
    note: Optional[str] = Field(None, max_length=400)

    @field_validator("note")
    @classmethod
    def _strip(cls, v: Optional[str]) -> Optional[str]:
        return (v or "").strip() or None


class OvertimePayoutResponse(BaseModel):
    year: int
    month: int
    minutes: int
    hours: float
    reason: str
    note: Optional[str] = None
    updated_at: Optional[datetime] = None
    updated_by_name: Optional[str] = None
    closed: bool = False  # Jahr mit Jahresabschluss: wirkt nicht in den Übertrag
    # Die Person hat einen späteren Übertrag (Abschluss oder von Hand): das heutige
    # Konto beginnt dort, die Zeile ändert es nicht.
    carried_over: bool = False


class OvertimePayoutSetResponse(OvertimePayoutResponse):
    warning: Optional[str] = None


class OvertimePayoutLimit(BaseModel):
    """Vorschlag und Obergrenze für einen Monat — das Frontend rechnet nichts nach."""
    year: int
    month: int
    month_surplus_minutes: int  # Plus des Monats (Ist − Soll), mindestens 0
    max_minutes: int            # höchstens auszahlbar (ohne die schon eingetragene Zeile)
