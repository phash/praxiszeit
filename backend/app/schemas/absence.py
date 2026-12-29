from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator
from typing import Literal, Optional
from datetime import date, datetime, time
from decimal import Decimal
from uuid import UUID
from app.models.absence import AbsenceType
from app.schemas.validators import MinuteTime, PlausibleDate, validate_half_day_single_day


class AbsenceBase(BaseModel):
    date: date  # Start date
    end_date: Optional[date] = None  # End date for ranges (NULL for single day)
    type: AbsenceType
    hours: float = Field(..., ge=0, le=24)  # Hours per day
    # R5-E2-04: minutengenau, ohne Zeitzone (Zahl/Offset → 422 statt still 00:08).
    start_time: Optional[MinuteTime] = None  # NULL = ganzer Tag
    end_time: Optional[MinuteTime] = None    # NULL = ganzer Tag
    note: Optional[str] = Field(None, max_length=2000)  # Audit 2026-11-07 (S2-2)


class AbsenceCreate(AbsenceBase):
    date: PlausibleDate  # Audit 2026-12 (R1-E2-03/04): Eingabegrenze
    end_date: Optional[PlausibleDate] = None
    user_id: Optional[UUID] = None  # Admin only: create absence for another user (#483: UUID → 422 statt 500)
    refund_vacation: bool = False  # If sick: refund overlapping vacation days
    keep_time_entries: bool = False  # Don't delete existing time entries (mixed days)
    half_day: bool = False  # #167: half vacation day (0.5 × Tagessoll, diskriminierungsfrei)
    reason_id: Optional[UUID] = None  # #312: custom absence reason; sets `type` from its behaviour

    @field_validator('half_day')
    @classmethod
    def half_day_single_day(cls, v, info):
        return validate_half_day_single_day(v, info)  # #219: shared


class AbsenceResponse(AbsenceBase):
    # #514: unter Impersonation maskiert ``absences.list_absences`` Gesundheits-
    # daten wie die Kollegen-Feeds — der Typ ist dann der Pseudo-Typ "absent".
    type: AbsenceType | Literal["absent"]
    id: UUID
    user_id: UUID
    end_date: Optional[date] = None
    created_at: datetime
    reason_id: Optional[UUID] = None  # #312
    # Release-Review 1.20.1: Betriebsferien-Tag — Mitarbeitende dürfen ihn nicht
    # löschen (``absences.delete_absence``); das Frontend blendet „Löschen" aus.
    closure_id: Optional[UUID] = None
    # #376: weiche, non-blocking Hinweise (z. B. CHILD_SICK_LIMIT). Leer auf GET
    # (ORM-Row hat kein `warnings`-Attribut → default_factory greift); create_absence
    # setzt es als transientes Attribut auf die erzeugte Row.
    warnings: list[str] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)

    @field_serializer('id', 'user_id')
    def serialize_uuid(self, value: UUID) -> str:
        return str(value)

    @field_serializer('reason_id', 'closure_id')
    def serialize_reason_id(self, value: Optional[UUID]) -> Optional[str]:
        return str(value) if value else None


class AbsenceCalendarEntry(BaseModel):
    """Entry for the absence calendar showing all employees."""
    model_config = ConfigDict(from_attributes=True)

    date: date
    user_first_name: str
    user_last_name: str
    user_color: str  # #157: Mitarbeiterfarbe für den Badge-Ring im Kalender
    department: Optional[str] = None  # #162: Abteilung/Bereich (für Filter)
    type: str  # str statt AbsenceType: DSGVO Art. 9 — "sick" wird ggf. zu "absent" maskiert
    hours: float


class TeamAbsenceEntry(BaseModel):
    """Entry for team absence overview with date range support."""
    model_config = ConfigDict(from_attributes=True)

    date: date
    end_date: Optional[date] = None
    user_first_name: str
    user_last_name: str
    user_color: str
    type: str  # str statt AbsenceType: DSGVO Art. 9 — "sick" wird ggf. zu "absent" maskiert
    hours: float


class NextVacationResponse(BaseModel):
    """Response for the next upcoming vacation countdown."""
    date: date
    end_date: Optional[date] = None
    days_until: int
    # #476: "closure" = naechste Praxisschliessung, an der die Person teilnimmt
    # (egal ob als Urlaub, Ueberstundenausgleich oder bezahlt frei gebucht).
    kind: Literal["vacation", "closure"] = "vacation"
    closure_name: Optional[str] = None
    # Beginn liegt vor heute: „läuft“, nicht „beginnt heute“ (``days_until`` 0).
    started: bool = False
