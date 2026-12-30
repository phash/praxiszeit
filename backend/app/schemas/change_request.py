from pydantic import BaseModel, ConfigDict, Field, field_serializer
from typing import List, Optional
from datetime import date, time, datetime
from uuid import UUID

from app.schemas.validators import MinuteTime, PlausibleDate


class ChangeRequestCreate(BaseModel):
    request_type: str  # "create", "update", "delete"
    time_entry_id: Optional[str] = None  # required for update/delete
    entry_kind: str = "time_entry"  # 'time_entry' | 'absence'
    absence_id: Optional[str] = None
    proposed_date: Optional[PlausibleDate] = None  # Audit 2026-12 (R1-E2-03/04)
    # Gesamtreview 1.20 (B1): minutengenau wie jeder Schreibweg (``MinuteTime``).
    proposed_start_time: Optional[MinuteTime] = None
    proposed_end_time: Optional[MinuteTime] = None
    # Audit 2026-11-07 (S2-2): Obergrenzen — ohne sie lief ein Riesenwert bis
    # in die DB (Integer/Numeric(4,2) → SQLSTATE 22003 → HTTP 500, Zeile im
    # Fehler-Monitoring und Werte im PG-Log). 422 statt 500.
    proposed_break_minutes: Optional[int] = Field(None, ge=0, le=1440)
    proposed_note: Optional[str] = Field(None, max_length=2000)
    # Fix-Runde: Grenze = Spalte ``change_requests.proposed_absence_type`` (String(20)).
    # Der Loesch-Antrag speichert den Wert ohne AbsenceType-Pruefung; 21+ Zeichen
    # waeren auf PG SQLSTATE 22001 → HTTP 500 gewesen.
    proposed_absence_type: Optional[str] = Field(None, max_length=20)
    proposed_absence_hours: Optional[float] = Field(None, ge=0, le=24)
    reason_id: Optional[UUID] = None  # #312: custom absence reason (overrides type via its behaviour)
    reason: str = Field(..., min_length=1, max_length=2000)
    # SEC-D: cap length to prevent storage DoS via unbounded free text.
    break_waiver_reason: Optional[str] = Field(None, max_length=2000)  # #144 §4 ArbZG
    proposed_sunday_exception_reason: Optional[str] = Field(None, max_length=2000)  # #485 §10 ArbZG
    # §3/§14 ArbZG: Begründung für mehr als 10 Stunden (``arbzg_utils.enforce_max_hours``).
    proposed_max_hours_exception_reason: Optional[str] = Field(None, max_length=2000)
    # Spec 2026-10-08 P21: „Anrechnung beantragen" — die Genehmigung erkennt
    # standardmäßig an; die Verwaltung kann auch ohne Anerkennen genehmigen.
    request_credit_override: bool = False


class ChangeRequestReview(BaseModel):
    action: str  # "approve" or "reject"
    rejection_reason: Optional[str] = Field(None, max_length=2000)  # S2-2
    # Spec 2026-10-08 P21 / 13.3: None = Wert des Antrags (request_credit_override);
    # True auch für „genehmigen und anerkennen" eines gewöhnlichen UPDATE-Antrags.
    grant_credit_override: Optional[bool] = None
    # §3/§14 ArbZG: Begründung für mehr als 10 Stunden, falls der Antrag keine
    # trägt (z. B. seither ein weiterer Eintrag am selben Tag); sonst gilt die des Antrags.
    max_hours_exception_reason: Optional[str] = Field(None, max_length=2000)


class ChangeRequestBulkReview(BaseModel):
    request_ids: List[UUID] = Field(..., min_length=1, max_length=200)
    action: str  # "approve" or "reject"
    rejection_reason: Optional[str] = Field(None, max_length=2000)  # S2-2


class ChangeRequestBulkReviewItemResult(BaseModel):
    request_id: UUID
    status: str  # "approved" | "rejected" | "failed"
    error: Optional[str] = None
    # #486: dieselben weichen Warnungen wie bei der Einzel-Genehmigung (Kappung,
    # §6 Nacht, §3 Woche, Kind-krank-Limit). Vorher verwarf die Sammel-Route sie.
    warnings: List[str] = []

    @field_serializer('request_id')
    def serialize_request_id(self, value):
        return str(value)


class ChangeRequestBulkReviewResult(BaseModel):
    succeeded: int
    failed: int
    items: List[ChangeRequestBulkReviewItemResult]


class ChangeRequestResponse(BaseModel):
    id: UUID
    user_id: UUID
    request_type: str
    status: str
    time_entry_id: Optional[UUID] = None
    entry_kind: str = "time_entry"
    absence_id: Optional[UUID] = None

    proposed_date: Optional[date] = None
    proposed_start_time: Optional[time] = None
    proposed_end_time: Optional[time] = None
    proposed_break_minutes: Optional[int] = None
    proposed_note: Optional[str] = None

    proposed_absence_type: Optional[str] = None
    proposed_absence_hours: Optional[float] = None
    # antrag-18: beantragter eigener Abwesenheitsgrund (#312) — Id + Name, damit die
    # Verwaltung ihn vor der Genehmigung sieht (Kind-krank-Kontingent, Maskierung).
    proposed_reason_id: Optional[UUID] = None
    proposed_reason_label: Optional[str] = None

    original_date: Optional[date] = None
    original_start_time: Optional[time] = None
    original_end_time: Optional[time] = None
    original_break_minutes: Optional[int] = None
    original_note: Optional[str] = None
    original_absence_type: Optional[str] = None
    original_absence_hours: Optional[float] = None
    # Spec 2026-10-08 P21/P28: Antragskennzeichen und Vorher-Snapshot der Lücke.
    request_credit_override: bool = False
    original_uncredited_minutes: Optional[int] = None
    # Spec P3/P21: AKTUELLER Zustand des Zieleintrags (batch-geladen in
    # admin_helpers._enrich_cr_responses) — Hinweis „Eintrag ist anerkannt …"
    # und die Option „genehmigen und anerkennen".
    entry_credit_override: bool = False
    entry_not_credited_minutes: int = 0
    entry_auto_closed: bool = False
    # Gesamtreview PR2 (Fund 2): die STEMPEL des Zieleintrags (``raw_* or
    # start/end``) — dagegen prüft die Verwaltung die vorgeschlagenen Zeiten,
    # bevor „genehmigen und anerkennen" sie dauerhaft anrechnet (P11). Das Ende
    # eines automatisch geschlossenen Eintrags ist kein Stempel (P18) → None.
    entry_raw_start_time: Optional[time] = None
    entry_raw_end_time: Optional[time] = None
    # Gesamtreview 1.20 (B2): das AKTUELLE wirksame Ende des Zieleintrags. Die
    # Genehmigung wertet ein beantragtes Ende auch dann als Echo, wenn es genau
    # darauf fällt (``end_is_correction``) — beim automatisch geschlossenen
    # Eintrag gibt es dann kein „genehmigen und anerkennen" (400, P18). Nach
    # einer Neukappung weicht es von ``original_end_time`` ab.
    entry_end_time: Optional[time] = None
    # Gesamtreview 1.20 (B2, Folgefund): ebenso der AKTUELLE angerechnete
    # Beginn — ein beantragter Beginn darauf (oder auf ``original_start_time``)
    # ist Echo (``request_start_for_approval`` + ``unclamp_input``), die
    # Genehmigung rechnet mit dem Stempel weiter; die Prüfung meldet dann
    # keine Abweichung von den Stempeln.
    entry_start_time: Optional[time] = None

    reason: str
    break_waiver_reason: Optional[str] = None  # #144 §4 ArbZG
    proposed_sunday_exception_reason: Optional[str] = None  # #485 §10 ArbZG
    proposed_max_hours_exception_reason: Optional[str] = None  # §3/§14 ArbZG
    reviewed_by: Optional[UUID] = None
    reviewed_at: Optional[datetime] = None
    rejection_reason: Optional[str] = None

    # Joined fields for display
    user_first_name: Optional[str] = None
    user_last_name: Optional[str] = None
    reviewer_first_name: Optional[str] = None
    reviewer_last_name: Optional[str] = None

    created_at: datetime
    updated_at: datetime
    warnings: List[str] = []

    @field_serializer('id', 'user_id', 'time_entry_id', 'absence_id', 'reviewed_by')
    def serialize_uuid(self, value):
        return str(value) if value else None

    model_config = ConfigDict(from_attributes=True)


# #628: Vorschau vor dem Absenden (``change_request_preview_service``). Stunden und
# Tage sind Anzeigewerte; ``warnings`` sind fertige Sätze für die antragstellende
# Person. Lehnte die Genehmigung den Antrag in dieser Form ab, steht der Grund in
# ``approval_blocker`` und alle Zahlen bleiben leer.
class PreviewDay(BaseModel):
    date: date
    actual_before: float
    actual_after: float
    # Abwesenheitstyp (``vacation`` …) bzw. Name des eigenen Grundes.
    absence_before: Optional[str] = None
    absence_after: Optional[str] = None


class PreviewOvertime(BaseModel):
    before: float
    after: float


class PreviewVacationYear(BaseModel):
    year: int
    before: float
    after: float


class PreviewRemovedEntry(BaseModel):
    date: date
    start_time: time
    end_time: Optional[time] = None


class ChangeRequestPreview(BaseModel):
    days: List[PreviewDay] = []
    overtime: Optional[PreviewOvertime] = None  # None: Person ohne Stundenzählung
    vacation: List[PreviewVacationYear] = []
    removed_time_entries: List[PreviewRemovedEntry] = []
    approval_blocker: Optional[str] = None
    warnings: List[str] = []
