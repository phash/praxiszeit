"""#627: „Urlaub vor dem Start“ — Tage, die vor PraxisZeit genommen wurden (nur Verwaltung)."""
from datetime import date
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

TAKEN_BEFORE_STEP_DETAIL = (
    "Urlaub vor dem Start nur in Schritten von 0,1 Tagen (z. B. 2,5); leer = noch nicht geprüft."
)


class VacationStartYear(BaseModel):
    year: int
    open_count: int   # Personen ohne Angabe
    closed: bool


class VacationStartStatus(BaseModel):
    years: List[VacationStartYear] = []
    # Vorjahr mit Daten, das noch nicht abgeschlossen ist: Sein Resturlaub zählt nur vorläufig.
    previous_year_open: Optional[int] = None


class VacationStartRow(BaseModel):
    user_id: str
    first_name: str
    last_name: str
    created_on: Optional[date] = None
    entitlement_days: float
    carryover_days: float
    booked_days: float
    taken_before_days: Optional[float] = None  # None = nicht geprüft
    remaining_days: float
    needs_check: bool


class VacationStartList(BaseModel):
    year: int
    closed: bool
    open_count: int
    rows: List[VacationStartRow] = []


class VacationStartSetResponse(VacationStartList):
    warning: Optional[str] = None


class VacationStartItem(BaseModel):
    user_id: UUID
    # Pflichtfeld: ``null`` entfernt die Angabe, ein vergessenes Feld nicht.
    taken_before_days: Optional[float] = Field(..., ge=0, le=100, allow_inf_nan=False)

    @field_validator("taken_before_days", mode="before")
    @classmethod
    def _no_bool(cls, v):
        if isinstance(v, bool):
            raise ValueError(TAKEN_BEFORE_STEP_DETAIL)
        return v

    @field_validator("taken_before_days")
    @classmethod
    def _step(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and Decimal(str(v)) % Decimal("0.1") != 0:
            raise ValueError(TAKEN_BEFORE_STEP_DETAIL)
        return v


class VacationStartSet(BaseModel):
    items: List[VacationStartItem] = Field(..., min_length=1, max_length=2000)

    @field_validator("items")
    @classmethod
    def _once_per_person(cls, v: List[VacationStartItem]) -> List[VacationStartItem]:
        if len({i.user_id for i in v}) != len(v):
            raise ValueError("Jede Person darf nur einmal vorkommen.")
        return v
