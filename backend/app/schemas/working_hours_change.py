import logging
import math

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator
from typing import Any, List, Literal, Optional
from datetime import date, datetime, time
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID
from app.schemas.vacation_supplement import StatutoryVacationWarning

from app.schemas.validators import (
    WEEK_SUM_TOLERANCE, quantize_agreed_hours, quantize_one_decimal, validate_week_blocks,
)
from app.services import work_blocks_service
# Plan 2026-11-21 Task 4: Obergrenze/Text des Anerkennens in einem Schritt (einzige Quelle).
from app.services.credit_override_service import RECOGNIZE_LIMIT, RECOGNIZE_LIMIT_DETAIL

logger = logging.getLogger(__name__)

# Spec 11.4: blocks + weekly_hours/hours_* im selben Body.
BLOCKS_WITH_HOURS_DETAIL = "Tagesstunden werden aus den Arbeitszeit-Blöcken abgeleitet."
_HOURS_INPUT_FIELDS = frozenset({"weekly_hours", *work_blocks_service.HOURS_FIELDS})

# Spec 9.5 / 19.1 Nr. 7: Schlüssel eingefroren; Beschriftungen leben in
# reclamp_audit.REASON_TYPES.
# #613: Wechsel alle N Wochen.
ROTATION_WITH_HOURS_DETAIL = (
    "Im Wechsel kommen Wochenstunden, Tagesstunden und Arbeitszeit-Blöcke aus den Wochen des Wechsels."
)
ROTATION_LENGTH_DETAIL = "Ein Wechsel umfasst 2 bis 12 Wochen."
ROTATION_MODE_DETAIL = (
    "Alle Wochen des Wechsels brauchen die gleiche Art: Stunden je Tag oder Arbeitszeit-Blöcke."
)
ROTATION_EMPTY_DETAIL = "Im Wechsel braucht mindestens eine Woche Stunden."
ROTATION_DAYS_DETAIL = "Woche {n}: genau fünf Tageswerte (Mo–Fr) erwartet."
ROTATION_DAY_RANGE_DETAIL = "Woche {n}: Tagesstunden müssen zwischen 0 und 24 liegen."
ROTATION_WEEK_MAX_DETAIL = "Woche {n}: Die Summe der Tagesstunden darf 60 nicht überschreiten."
_ROTATION_EXCLUSIVE_FIELDS = frozenset({"weekly_hours", "blocks", *work_blocks_service.HOURS_FIELDS})

RetroReasonType = Literal["erfassungsfehler", "einvernehmlich", "sonstiges"]

# Plausibilitätsgrenze des Wirkungsdatums (Review Task 10) — dieselben Jahre wie
# ``admin_carryovers`` (2000–2100). Chrome/Edge melden beim Tippen der Jahreszahl
# Zwischenwerte (``0002-…``, ``0020-…``, ``0202-…``) als vollständiges Datum; ohne
# Grenze rechnete der Rechenpfad über Jahrhunderte (73 s je Vorschau, beim Jahr 1
# ``OverflowError`` → 500). Speichern → deutsche 422, Vorschau → derselbe Text als
# ``blocked_reason`` (``effective_from_plausible`` im Router, vor jeder Rechnung).
EFFECTIVE_FROM_MIN = date(2000, 1, 1)
EFFECTIVE_FROM_MAX = date(2100, 12, 31)
EFFECTIVE_FROM_RANGE_DETAIL = "Das Wirkungsdatum muss zwischen dem 01.01.2000 und dem 31.12.2100 liegen."


# Teil A: Vertragsfelder, deren ausdrückliches ``null`` 422 ist (nicht
# ``agreed_monthly_hours``: dort heißt ``null`` „abgeleitet").
NULL_REJECTED_CONTRACT_FIELDS = {
    "vacation_days": "Der Urlaubsanspruch",
    "track_hours": "Die Stundenzählung",
    "milog_working_time_account": "Das MiLoG-Arbeitszeitkonto",
    "use_fixed_monthly_target": "Der feste Monats-Soll",
}


def effective_from_plausible(value: date) -> bool:
    """DIE eine Grenze für Anlegen (Validator) und Vorschau (Router)."""
    return EFFECTIVE_FROM_MIN <= value <= EFFECTIVE_FROM_MAX


class TimeBlockIn(BaseModel):
    """Ein Block „von–bis" als ``"HH:MM"`` (Raster und Reihenfolge prüft
    ``validate_week_blocks`` mit deutschem Text). Kein String (z. B. ``8``) →
    Pydantic-Typfehler, den ``_schedule_input_error`` als „Mo, Block 1, Beginn:
    ungültiger Wert." meldet (Spec 3.4)."""
    start: str
    end: str


class DayBlocksIn(BaseModel):
    """Ein Wochentag. Bewusst OHNE ``max_length``/``ge``: „höchstens drei Blöcke"
    und die Pausenregeln meldet ``validate_week_blocks`` mit dem Wortlaut aus 3.4 —
    eine Pydantic-Feldgrenze käme mit englischer Meldung zuerst.

    ``pause_minutes`` ist deshalb auch UNTYPISIERT: als ``int`` wandelte Pydantic
    ``"30"``, ``30.0`` und ``True`` still in eine Zahl um, und die Regel „ganzzahlig —
    kein bool, keine Zeichenkette, keine Kommazahl" (3.4) liefe ins Leere. Der Typ
    wird allein in ``validate_week_blocks`` geprüft (wortgleich mit dem
    Frontend-Zwilling)."""
    blocks: List[TimeBlockIn] = Field(default_factory=list)
    pause_minutes: Optional[Any] = None


class RotationWeekIn(BaseModel):
    """#613: eine Zykluswoche — ``hours`` (Mo–Fr) im Tagesmodus ODER ``blocks``
    (kanonische Woche) im Blockmodus; die Stunden leitet dann ``derive_targets`` ab."""
    hours: Optional[List[float]] = None
    blocks: Optional[List[DayBlocksIn]] = None


def _is_free_block_week(blocks) -> bool:
    """Fünf Tage ohne Block und ohne Pause (0 oder leer) — eine freie Woche im Wechsel."""
    return (isinstance(blocks, list) and len(blocks) == 5
            and all(not d.blocks and d.pause_minutes in (None, 0) for d in blocks))


class RotationIn(BaseModel):
    """#613: Wechsel alle N Wochen. ``anchor`` = ein Tag der Woche 1 (der Server
    normiert auf deren Montag)."""
    anchor: date
    weeks: List[RotationWeekIn]


class RetroReasonFields(BaseModel):
    """Spec 9.5/11.2: Schutzpaket — Pflicht, sobald die Änderung (bzw. das
    Löschen) nach 9.5 (a)–(c) verkürzt. Gleicher Body für Anlegen und DELETE."""
    retroactive_reason_type: Optional[RetroReasonType] = None
    retroactive_reason_text: Optional[str] = Field(None, min_length=10, max_length=400)  # P15
    wage_risk_confirmed: bool = False
    other_reason_risk_confirmed: bool = False  # P26: Pflicht bei „sonstiges"

    @field_validator('retroactive_reason_text', mode='before')
    @classmethod
    def strip_reason_text(cls, value):
        """P15: die 10–400 Zeichen zählen den Text, nicht umgebende Leerzeichen —
        ``compose_change_note`` speichert die Begründung ohnehin getrimmt."""
        return value.strip() if isinstance(value, str) else value


class WorkingHoursChangeBase(BaseModel):
    """#431: die Zeile ist ein vollstaendiger Vertrags-Snapshot ab
    ``effective_from`` — Modus, Tageswerte, Arbeitstage und Wochenstunden.

    ``weekly_hours`` ist deshalb Optional: im Tagesplan-Modus schickt der Client
    keinen eigenen Wert, der Server setzt ihn als Summe der Tageswerte (siehe
    ``WorkingHoursChangeCreate.check_mode``). Persistiert ist er immer.
    """
    effective_from: date
    weekly_hours: Optional[float] = Field(None, ge=0, le=60)
    use_daily_schedule: bool = False
    hours_monday: Optional[float] = Field(None, ge=0, le=24)
    hours_tuesday: Optional[float] = Field(None, ge=0, le=24)
    hours_wednesday: Optional[float] = Field(None, ge=0, le=24)
    hours_thursday: Optional[float] = Field(None, ge=0, le=24)
    hours_friday: Optional[float] = Field(None, ge=0, le=24)
    work_days_per_week: Optional[int] = Field(None, ge=1, le=7)
    # Teil A (Vertragsverlauf): Anspruch, Stundenzählung, Minijob. Beim Anlegen
    # heißt ein NICHT gesendetes Feld (nicht in ``model_fields_set``) „vom
    # Snapshot zum Wirkungsdatum übernehmen"; ein ausdrücklich gesendetes
    # ``agreed_monthly_hours: null`` heißt „aus weekly_hours abgeleitet".
    vacation_days: Optional[float] = Field(None, ge=0, le=50)
    track_hours: Optional[bool] = None
    milog_working_time_account: Optional[bool] = None
    agreed_monthly_hours: Optional[float] = Field(None, gt=0, le=400)
    use_fixed_monthly_target: Optional[bool] = None
    note: Optional[str] = None


class WorkingHoursChangeCreate(WorkingHoursChangeBase, RetroReasonFields):
    # Spec 11.2: gesetzt → Block-Modus; Soll wird abgeleitet (4.1/4.2).
    blocks: Optional[List[DayBlocksIn]] = None
    remove_legacy_window: bool = False   # P2: Altfenster ausdrücklich entfernen
    reset_of_change_id: Optional[UUID] = None  # P13: „auf vorherigen Stand zurücksetzen"
    # #629: „Korrigieren“ im Verlauf — ersetzt genau diese Zeile an Ort und Stelle.
    # Ohne ID bleibt ein belegtes Datum abgelehnt (außer an der frühesten Zeile).
    replace_change_id: Optional[UUID] = None
    # Stand der Zeile, den der Dialog geladen hat; weicht er ab → 409.
    replace_revision: Optional[str] = Field(None, max_length=64)
    # Plan 2026-11-21 Task 4: diese Einträge werden in ``run_change`` nach der
    # Neukappung anerkannt (Vorschau und Speichern, ein Rechenpfad). Leer = wie
    # bisher. Fremde/unbekannte IDs → 404 vor jeder Sperre (Router).
    recognize_entry_ids: List[UUID] = Field(default_factory=list)
    rotation: Optional[RotationIn] = None  # #613

    def rotation_json(self) -> Optional[dict]:
        """#613: kanonische Speicherform (Montag, ``hours`` je Woche immer
        gefüllt) oder ``None`` — erst nach ``derive_from_rotation`` gültig."""
        if self.rotation is None:
            return None
        return {
            "anchor": self.rotation.anchor.isoformat(),
            "weeks": [
                {"hours": [float(h) for h in w.hours],
                 "blocks": None if w.blocks is None else [d.model_dump() for d in w.blocks]}
                for w in self.rotation.weeks
            ],
        }

    def blocks_json(self) -> Optional[list]:
        """Kanonische JSON-Woche (Spec 3.1) oder ``None``."""
        return None if self.blocks is None else [d.model_dump() for d in self.blocks]

    @field_validator('recognize_entry_ids')
    @classmethod
    def check_recognize_limit(cls, value: List[UUID]) -> List[UUID]:
        """Deutscher Satz statt Pydantic-``max_length`` (``_schedule_input_error``
        reicht ``value_error``-Texte unverändert durch)."""
        if len(value) > RECOGNIZE_LIMIT:
            raise ValueError(RECOGNIZE_LIMIT_DETAIL)
        return value

    @field_validator('effective_from')
    @classmethod
    def check_effective_from_range(cls, value: date) -> date:
        """Review Task 10: nur am Create-Schema — beim LESEN (``Response``) soll
        eine Bestandszeile nie an einer Eingabegrenze scheitern."""
        if not effective_from_plausible(value):
            raise ValueError(EFFECTIVE_FROM_RANGE_DETAIL)
        return value

    @field_validator('vacation_days')
    @classmethod
    def round_vacation_days(cls, value):
        return quantize_one_decimal(value)  # Numeric(4,1), wie PostgreSQL rundet

    @field_validator('agreed_monthly_hours')
    @classmethod
    def round_agreed_monthly_hours(cls, value):
        return quantize_agreed_hours(value)  # Numeric(5,1), danach > 0

    @model_validator(mode='after')
    def reject_null_contract_fields(self):
        """Teil A: ein ausdrückliches ``null`` für Anspruch, Stundenzählung oder
        Minijob-Schalter ist keine Aussage, die eine Verlaufszeile tragen kann —
        422 statt still zu übernehmen. ``agreed_monthly_hours: null`` heißt
        dagegen „aus weekly_hours abgeleitet" und bleibt erlaubt."""
        for field, label in NULL_REJECTED_CONTRACT_FIELDS.items():
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{label} darf nicht leer sein.")
        return self

    # Reihenfolge zählt: Pydantic führt die ``after``-Validatoren einer Klasse in
    # Definitionsreihenfolge aus — ``derive_from_blocks`` muss das Soll setzen,
    # BEVOR ``check_mode`` den Tagesplan prüft und ``weekly_hours`` summiert.
    @model_validator(mode='after')
    def derive_from_rotation(self):
        """#613: Wechsel prüfen, je Woche die Stunden festlegen und die Spalten
        der Zeile auf das MITTEL über den Zyklus setzen (``weekly_hours`` =
        Zyklussumme ÷ N, ``hours_*`` = Mittel je Wochentag, Tagesplan-Modus,
        ``work_days_per_week`` = kaufmännisch gerundetes Mittel der Tage mit
        Soll, mindestens 1, ``blocks`` keine). Daneben gesendete Wochen-/
        Tagesstunden oder Blöcke sind ein Widerspruch → 422."""
        if self.rotation is None:
            return self
        if any(getattr(self, f) is not None for f in self.model_fields_set & _ROTATION_EXCLUSIVE_FIELDS):
            raise ValueError(ROTATION_WITH_HOURS_DETAIL)
        from app.services.rotation_service import ROTATION_MAX_WEEKS, ROTATION_MIN_WEEKS, week_monday
        weeks = self.rotation.weeks
        if not ROTATION_MIN_WEEKS <= len(weeks) <= ROTATION_MAX_WEEKS:
            raise ValueError(ROTATION_LENGTH_DETAIL)
        block_mode = weeks[0].blocks is not None
        week_hours = []
        for n, week in enumerate(weeks, start=1):
            if (week.blocks is not None) != block_mode or (block_mode and week.hours is not None):
                raise ValueError(ROTATION_MODE_DETAIL)
            if block_mode and _is_free_block_week(week.blocks):
                # Freie Blockwoche (fünf Tage ohne Block, Pause 0): im Wechsel Teil des
                # Vertrags — ``validate_week_blocks`` verlangt sonst einen Block.
                week.blocks = [DayBlocksIn(blocks=[], pause_minutes=0) for _ in range(5)]
                hours = [Decimal("0")] * 5
            elif block_mode:
                try:
                    canonical = validate_week_blocks(week.blocks)
                except ValueError as exc:
                    raise ValueError(f"Woche {n}: {exc}") from None
                derived = work_blocks_service.derive_targets(canonical)
                week.blocks = [DayBlocksIn.model_validate(d) for d in canonical]
                hours = [derived[f] for f in work_blocks_service.HOURS_FIELDS]
            else:
                if week.hours is None or len(week.hours) != 5:
                    raise ValueError(ROTATION_DAYS_DETAIL.format(n=n))
                if any(not math.isfinite(h) or h < 0 or h > 24 for h in week.hours):
                    raise ValueError(ROTATION_DAY_RANGE_DETAIL.format(n=n))
                hours = [Decimal(str(h)).quantize(work_blocks_service.SOLL_SCALE) for h in week.hours]
            if float(sum(hours)) > 60 + WEEK_SUM_TOLERANCE:
                raise ValueError(ROTATION_WEEK_MAX_DETAIL.format(n=n))
            week.hours = [float(h) for h in hours]
            week_hours.append(hours)
        if not any(h > 0 for hours in week_hours for h in hours):
            raise ValueError(ROTATION_EMPTY_DETAIL)
        self.rotation.anchor = week_monday(self.rotation.anchor)
        n = Decimal(len(week_hours))
        scale = work_blocks_service.SOLL_SCALE
        for i, field in enumerate(work_blocks_service.HOURS_FIELDS):
            setattr(self, field, float((sum(w[i] for w in week_hours) / n).quantize(scale)))
        self.weekly_hours = float((sum(sum(w) for w in week_hours) / n).quantize(scale))
        days = Decimal(sum(1 for w in week_hours for h in w if h > 0)) / n
        self.work_days_per_week = max(1, int(days.quantize(Decimal("1"), ROUND_HALF_UP)))
        self.use_daily_schedule = True
        self.blocks = None
        return self

    @model_validator(mode='after')
    def derive_from_blocks(self):
        """Spec 4.2/11.2: Blöcke streng prüfen und das Soll ABLEITEN. Ein
        mitgeschickter ``weekly_hours``/``hours_*``-Wert neben ``blocks`` ist ein
        Widerspruch → 422 (anders als ``UserCreate``, das überschreibt).
        ``use_daily_schedule``/``work_days_per_week`` aus dem Body werden still
        überschrieben — sie folgen aus den Blöcken."""
        if self.blocks is None or self.rotation is not None:
            return self
        if self.model_fields_set & _HOURS_INPUT_FIELDS:
            raise ValueError(BLOCKS_WITH_HOURS_DETAIL)
        week = validate_week_blocks(self.blocks)
        derived = work_blocks_service.derive_targets(week)
        self.blocks = [DayBlocksIn.model_validate(d) for d in week]
        self.use_daily_schedule = True
        for field in work_blocks_service.HOURS_FIELDS:
            setattr(self, field, float(derived[field]))
        self.weekly_hours = float(derived["weekly_hours"])
        self.work_days_per_week = derived["work_days_per_week"]
        return self

    @model_validator(mode='after')
    def check_mode(self):
        """Die beiden Modi schliessen einander aus — und der jeweils andere
        Satz Felder waere inert.

        Bewusst NUR am Create-Schema, nicht an ``WorkingHoursChangeBase``: ein
        ``mode='after'``-Validator wuerde sonst auch beim LESEN
        (``from_attributes``) laufen und dort (a) eine Bestandszeile mit
        inerten Werten in einen HTTP 500 verwandeln und (b) ``weekly_hours``
        aus den Tageswerten neu berechnen — also einen anderen Wert anzeigen,
        als in der §16-relevanten Zeile steht.
        """
        if self.rotation is not None:
            return self  # #613: Mittelspalten setzt ``derive_from_rotation``
        days = [self.hours_monday, self.hours_tuesday, self.hours_wednesday,
                self.hours_thursday, self.hours_friday]
        if self.use_daily_schedule:
            if not any(d for d in days if d):
                raise ValueError("Im Tagesplan-Modus muss mindestens ein Wochentag Stunden haben.")
            total = sum(d or 0 for d in days)
            if total > 60 + WEEK_SUM_TOLERANCE:  # #592: 6-stellige Tageswerte
                raise ValueError("Die Summe der Tagesstunden darf 60 nicht überschreiten.")
            self.weekly_hours = round(total, 6)  # #592: Blocksoll trägt 6 Stellen
        else:
            if self.weekly_hours is None:
                raise ValueError("Wochenstunden sind im gleichmäßigen Modus Pflicht.")
            for d in days:
                if d is not None:
                    raise ValueError("Tagesstunden gehören zum Tagesplan-Modus.")
        return self

    @model_validator(mode='after')
    def check_note_length(self):
        """Spec 9.5: Grund (mit Präfix) + Notiz ≤ 500 Zeichen (``note`` ist
        ``String(500)``) — keine stille Kürzung. Geprüft wird jeder Text, den der
        Schreibpfad über ``compose_change_note`` speichern KANN: ob die Änderung
        verkürzt (und der Grund davorkommt), weiß erst der Router. Verkürzt sie
        nicht, landet die Notiz allein und ungetrimmt in der Spalte — die braucht
        deshalb immer ihre eigene Prüfung, sonst bricht PostgreSQL mit 22001 ab
        (HTTP 500, Review Task 3). Lokaler Import: ``reclamp_audit`` zieht den
        Export-Service."""
        from app.services.reclamp_audit import (
            NOTE_MAX_LENGTH, NOTE_ONLY_TOO_LONG_DETAIL, NOTE_TOO_LONG_DETAIL, compose_change_note,
        )
        if self.retroactive_reason_type and self.retroactive_reason_text:
            composed = compose_change_note(self.note, self.retroactive_reason_type, self.retroactive_reason_text)
            if composed is not None and len(composed) > NOTE_MAX_LENGTH:
                raise ValueError(NOTE_TOO_LONG_DETAIL)
        alone = compose_change_note(self.note, None, None)
        if alone is not None and len(alone) > NOTE_MAX_LENGTH:
            raise ValueError(NOTE_ONLY_TOO_LONG_DETAIL)
        return self


class WorkingHoursChangeDelete(RetroReasonFields):
    """Spec 9.7/P8: optionaler JSON-Body von ``DELETE …/working-hours-changes/{id}``
    — dieselben Schutzpaket-Felder wie beim Anlegen."""


class WorkingHoursChangeResponse(WorkingHoursChangeBase):
    # Release-Review 1.26.1 (M1): Leseschema ohne ``le=60`` (Blockwoche mit
    # genau 60:00 h → gespeichert 60,000001, s. ``UserResponse``).
    weekly_hours: Optional[float] = Field(None, ge=0)
    id: UUID
    user_id: UUID
    created_at: datetime
    # Task 3 (#Wochenstunden-Dialog): Rückrechnungs-Summary einer rückwirkenden
    # Änderung. Default 0/None fürs GET-Listing (die ORM-Row hat dort kein
    # solches Attribut -> die Defaults greifen, analog AbsenceResponse.warnings).
    # create_working_hours_change setzt beide als transientes Attribut auf die
    # erzeugte Row, BEVOR sie zurückgegeben wird.
    adjusted_absences: int = 0
    warning: Optional[str] = None
    # R2-D-01: Mindesturlaub nach der Änderung unterschritten (transientes Attribut
    # wie ``warning``; GET-Listing → leer).
    vacation_minimum_warnings: List[StatutoryVacationWarning] = []
    # Spec 11.1: Anzahl neu gekappter bzw. übersprungener Zeiteinträge (Toast).
    # Gleiches Muster wie ``adjusted_absences``: transientes Attribut, sonst 0.
    adjusted_time_entries: int = 0
    skipped_time_entries: int = 0
    # Spec 11.1/11.5: Blöcke der Zeile, LOCKER (kein strenger Validator —
    # Altzeilen aus Migration 073 tragen 07:37/23:59). Bewusst nicht auf
    # WorkingHoursChangeBase: das Create-Schema erbte sonst ein ungeprüftes
    # Eingabefeld (PR3 typisiert es).
    blocks: Optional[Any] = None
    rotation: Optional[Any] = None  # #613: gespeicherte Form (locker wie ``blocks``)
    # Plan 2026-11-21 Task 1: die automatisch erfasste Ausgangszeile
    # (``reclamp_audit.BASELINE_ROW_NOTE``). Abgeleitet, nie aus der Eingabe —
    # der Validator überschreibt jeden mitgeschickten Wert. Erkannt allein am
    # Notiztext (keine eigene Spalte): auch die Lückenzeile aus
    # ``_freeze_gap_before`` trägt das Kennzeichen, es kann also mehrere
    # geben; eine von Hand wortgleich eingetippte Notiz würde ebenfalls
    # markiert (bewusst hingenommen).
    is_baseline: bool = False
    revision: Optional[str] = None  # #629: ``WorkingHoursChange.revision``

    @model_validator(mode="after")
    def flag_baseline_row(self):
        from app.services.reclamp_audit import BASELINE_ROW_NOTE
        self.is_baseline = self.note == BASELINE_ROW_NOTE
        return self

    @field_validator('rotation')
    @classmethod
    def unreadable_rotation_as_none(cls, value, info):
        """#613: wie ``unreadable_blocks_as_none`` — ein per Hand kaputter Wechsel
        geht als ``null`` hinaus (der Resolver rechnet dann mit dem Mittel der Zeile)."""
        try:
            work_blocks_service.parse_rotation(value)
        except (ValueError, ArithmeticError):
            logger.warning("Wechsel der Verlaufszeile %s nicht lesbar — als „kein Wechsel“ ausgegeben",
                           info.data.get("id"))
            return None
        return value

    @field_validator('blocks')
    @classmethod
    def unreadable_blocks_as_none(cls, value, info):
        """Gesamtreview B3: strukturell kaputtes JSON (nur per Hand in der
        Datenbank erzeugbar) geht als ``null`` hinaus — dieselbe Antwort, mit
        der der Resolver rechnet („keine Blöcke"). Der Arbeitszeit-Dialog
        formatiert jede Verlaufszeile (``day.blocks.map``) und stürzte an einem
        Tag mit ``"blocks": "kaputt"`` ab. Wirft nie (E29); Altwerte bleiben
        wie gespeichert."""
        if work_blocks_service.is_readable_week(value):
            return value
        logger.warning(
            "Arbeitszeit-Blöcke der Verlaufszeile %s nicht lesbar — als „keine Blöcke“ ausgegeben",
            info.data.get("id"),
        )
        return None

    @field_serializer('id', 'user_id')
    def serialize_uuid(self, value: UUID) -> str:
        return str(value)

    model_config = ConfigDict(from_attributes=True)


class TimeEntryMonthOut(BaseModel):
    """Spec 11.3 ``time_entry_months``: Summen der neu gekappten Einträge je Monat."""
    month: str            # "2026-09"
    entries: int
    net_before: float
    net_after: float


class TimeEntryChangeOut(BaseModel):
    """Spec 11.3 ``time_entry_changes``: ein neu gekappter Eintrag vorher/nachher
    (vollständig, ohne Obergrenze — E52). ``not_extendable`` (E50): welche Kante
    der neue Plan nicht mehr verlängern konnte."""
    entry_id: str
    date: date
    old_start: Optional[time] = None
    old_end: Optional[time] = None
    old_uncredited: int = 0
    old_net: float = 0.0
    new_start: Optional[time] = None
    new_end: Optional[time] = None
    new_uncredited: int = 0
    new_net: float = 0.0
    not_extendable: Optional[Literal["start", "end", "both"]] = None
    # Plan 2026-11-21 Task 3 (Anerkennen im Dialog): ``recognizable`` = geschlossen,
    # nicht ``auto_closed``, vor dem Lauf nicht anerkannt; ``recognized`` = in
    # diesem Lauf anerkannt; ``blockless_workday`` = Werktag ohne Block
    # (``credit_blocks == []``, fällt auf 0 h); ``newly_clamped`` = der alte
    # Snapshot kappte an diesem Tag nicht.
    recognizable: bool = False
    recognized: bool = False
    blockless_workday: bool = False
    newly_clamped: bool = False
    # Rohstempel VOR der Änderung (``raw_start_time or start_time`` bzw.
    # ``work_window_service.presence_end`` aus ``impact.entries_before``; beim
    # ``auto_closed``-Eintrag also das wirksame Ende, nie 23:59) — ``old_*`` sind
    # die damals angerechneten Zeiten, die Liste „Einträge, die Zeit verlieren"
    # nennt unter „gestempelt" den Stempel. ``None``, wenn der Eintrag nicht im
    # Vorher-Stand steht (z. B. offen).
    raw_start: Optional[time] = None
    raw_end: Optional[time] = None


class SkippedEntryOut(BaseModel):
    """Spec 11.3 ``skipped_time_entries`` (E49); ``reason`` = Schlüssel aus
    ``reclamp_audit.SKIP_LABELS``."""
    entry_id: str
    date: date
    reason: str


class AbsenceCreditReductionOut(BaseModel):
    """Spec 9.6/11.3: eine durch F1 STÄRKER als das Tagessoll gesenkte Gutschrift."""
    absence_id: str
    date: date
    old_hours: float
    new_hours: float


class VacationEntitlementOut(BaseModel):
    """Teil A, Task 7 (Spec A4): Urlaubsanspruch eines Jahres ohne Übertrag
    (``calculation_service.vacation_entitlement_days``) bisher → nach der Änderung."""
    year: int
    before: float
    after: float


class ArbzgFindingsOut(BaseModel):
    """Spec 11.3/P22: geänderte ArbZG-Befunde im Wirkungsbereich."""
    days_over_10_credited_before: int = 0
    days_over_10_credited_after: int = 0
    days_over_10_presence: int = 0
    weeks_over_48_credited_before: int = 0
    weeks_over_48_credited_after: int = 0
    weeks_over_48_presence: int = 0


class WorkingHoursChangePreview(BaseModel):
    """Strikt lesende Vorschau vor dem Speichern einer Wochenstunden-Änderung.

    Zeigt, was eine (ggf. rückwirkende) Änderung anfassen WÜRDE — ohne selbst
    etwas zu schreiben. ``blocked_reason``/``closed_year_warning`` == None
    heißt „kein Problem"; ist ``blocked_reason`` gesetzt, würde der
    schreibende POST-Endpoint mit HTTP 400 ablehnen.

    ``closed_years`` listet ALLE im Zeitraum berührten abgeschlossenen Jahre
    (aufsteigend) gemäß Spec; ``closed_year_warning`` bleibt zusätzlich der
    fertige, auf das früheste Jahr bezogene Anzeigetext — beide Felder nutzen
    dieselbe "abgeschlossen"-Definition (``calculation_service.closed_years_in_range``).

    Feldbedeutungen (Release-Review 1.17.0 präzisiert, unverändert im Typ):

    * ``is_retroactive`` — „das Wirkungsdatum liegt VOR heute". Genau die
      Aussage, die der Admin im Warnhinweis liest. NICHT „es wird etwas
      umgeschrieben": auch ein Datum in der Zukunft kann bereits gebuchte
      Abwesenheiten anfassen (genehmigter Urlaub, Betriebsferien, geplante
      Fortbildung).
    * ``period_start``/``period_end`` — der WIRKUNGSBEREICH der Änderung
      (``calculation_service.retarget_window``): ab dem Wirkungsdatum bis zum
      Tag vor der nächsten Stundenänderung, sonst offen und praktisch bis zur
      spätesten gebuchten Abwesenheit bzw. zum spätesten Zeiteintrag (Spec 9.1:
      die Neukappung muss jeden erfassten Eintrag erreichen), mindestens bis
      heute bzw. zum Wirkungsdatum. Früher hart auf „heute" geklemmt — das
      verschwieg genau die künftigen Abwesenheiten, die das Speichern trotzdem
      umschreibt.
    * ``affected_absences`` — Zeilen in diesem Bereich, deren ``hours`` sich
      tatsächlich ändern würden (> 0 ⇒ das Speichern schreibt §16-relevante
      Daten um, egal ob das Datum rückwirkend ist).
    * ``day_targets_current``/``day_targets_new`` (#431) — das Tagessoll je
      Wochentag, Montag bis Freitag, vor und nach der Änderung. EIN Skalar
      bildet einen individuellen Tagesplan nicht ab: „Tagessoll 5,67 h → 4,33 h"
      sagt über eine Änderung von Mo 8/Di 5/Mi 4 auf Mo 4/Di 5/Mi 4 nichts
      Brauchbares aus. Nicht geplante Tage stehen als ``0.0`` drin (die Liste
      ist immer fünf Einträge lang, Index 0 = Montag).
    * ``current_daily_target``/``new_daily_target`` — Teil der bestehenden API
      und deshalb erhalten: das MITTEL der Tage mit Soll > 0 (``0.0``, wenn
      keiner). Bewusst nicht der Mittelwert über alle fünf Wochentage — ein
      freier Donnerstag/Freitag zöge den Wert sonst künstlich nach unten. Für
      Mitarbeitende ohne Tagesplan ist das unverändert das gleichmäßige
      Tagessoll. Früher war es das Soll eines „repräsentativen Arbeitstags"
      (nicht des Stichtags — der kann auf ein Wochenende fallen); die
      Wochenend-Falle bleibt durch die Wochentags-Betrachtung ausgeschlossen.
    * ``overtime_before``/``overtime_after`` und
      ``vacation_days_before``/``vacation_days_after`` (#431) — Überstundensaldo
      (Stichtag #313) und verbrauchte Urlaubstage des Jahres von
      ``period_start``, jeweils „bisher" und im simulierten Zustand NACH dem
      Speichern. Beide Wertepaare stammen aus DEMSELBEN, wieder
      zurückgerollten Dry-Run wie ``affected_absences`` — ein Flush, ein
      Rollback, kein zweiter Rechenpfad. „Bisher" ist dabei der Stand NACH dem
      simulierten Schließen offener Einträge vergangener Tage (P23, Schritt 2
      von ``run_change``, erhoben über ``after_close``; Gesamtreview 1.20,
      Fund 10) — das Schließen ist nicht Wirkung der Änderung. Steht ein
      solcher Eintrag offen, weicht „bisher" deshalb vom aktuellen Kontostand
      (z. B. in der Benutzerübersicht) ab; dafür ist ohne abgeschlossenes Jahr
      im Bereich ``overtime_after − overtime_before`` genau
      ``saldo_delta_hours`` (Spec 9.5 (b)).

      Der Dry-Run entfällt (und „nachher" == „vorher" == aktueller Stand,
      ``affected_absences`` == 0) in zwei Fällen: bei gesetztem
      ``blocked_reason`` (es gibt nichts zu simulieren) und wenn der
      eingegebene Snapshot dem aktuell gültigen entspricht — dann verschiebt
      die Änderung im gesamten Wirkungsbereich kein Tagessoll, das Ergebnis ist
      also exakt und nicht genähert. Dieser zweite Fall ist der Normalzustand
      des vorbefüllten Dialogs. Für die Lösch-Vorschau gilt dasselbe (dort
      entfällt der Lauf nur bei ``blocked_reason``).
    """
    is_retroactive: bool
    period_start: date
    period_end: date
    current_daily_target: float
    new_daily_target: float
    day_targets_current: List[float]
    day_targets_new: List[float]
    overtime_before: float
    overtime_after: float
    vacation_days_before: float
    vacation_days_after: float
    affected_absences: int
    blocked_reason: Optional[str] = None
    closed_years: List[int] = Field(default_factory=list)
    closed_year_warning: Optional[str] = None
    # Spec 11.3 (PR3): Neukappung, Verkürzung/Schutzpaket, ArbZG, Plan-Hinweise.
    # Alle mit Vorgabewert — die Vorschau befüllt sie schrittweise (Task 8–11).
    # ``not_extendable_entries`` trägt zusätzlich Datum und Kante für die Anzeige
    # „14.09., Ende 18:15", die ``not_extendable_count`` allein nicht liefert;
    # ``open_entry_loses`` (Review Task 19), ob der heute offene Eintrag nach P1
    # verliert — er zählt zu „n Einträge verlieren" (9.5 (a), 12.1), steht aber
    # nicht in ``time_entry_changes`` (``skipped_time_entries`` nennt ihn als
    # „open" auch ohne Verlust).
    grace_minutes: int = 0
    blocks_current: Optional[Any] = None
    blocks_new: Optional[Any] = None
    changed_weekdays: List[int] = Field(default_factory=list)
    affected_time_entries: int = 0
    time_entry_months: List[TimeEntryMonthOut] = Field(default_factory=list)
    time_entry_changes: List[TimeEntryChangeOut] = Field(default_factory=list)
    skipped_time_entries: List[SkippedEntryOut] = Field(default_factory=list)
    not_extendable_count: int = 0
    not_extendable_entries: List[TimeEntryChangeOut] = Field(default_factory=list)
    is_shortening: bool = False
    shortening_reasons: List[Literal["entries", "saldo", "absence_credit", "vacation_entitlement"]] = Field(
        default_factory=list)
    shortening_closed_years: List[int] = Field(default_factory=list)
    earliest_lossless_date: Optional[date] = None
    earliest_lossless_note: Optional[str] = None
    open_entry_loses: bool = False
    lost_credited_hours: float = 0.0
    target_delta_hours: float = 0.0
    credited_delta_hours: float = 0.0
    saldo_delta_hours: float = 0.0
    open_day_saldo_delta_hours: float = 0.0
    absence_f1_adjustments: int = 0
    absence_credit_reductions: List[AbsenceCreditReductionOut] = Field(default_factory=list)
    reset_body: Optional[dict] = None
    stale_entries_closed: int = 0
    arbzg_findings: ArbzgFindingsOut = Field(default_factory=ArbzgFindingsOut)
    # Teil A, Task 7: Anspruch für Wirkungsjahr und Folgejahr, in BEIDEN Vorschauen;
    # ohne Lauf (Snapshot unverändert, blockiert) ist bisher == neu.
    vacation_entitlement: List[VacationEntitlementOut] = Field(default_factory=list)
    milog_warning: List[str] = Field(default_factory=list)
    block_break_notices: List[str] = Field(default_factory=list)
