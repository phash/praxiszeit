import hashlib
import json
from decimal import Decimal

from sqlalchemy import Column, String, Numeric, Date, DateTime, ForeignKey, Boolean, Integer, JSON
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
import uuid
from app.database import Base


class WorkingHoursChange(Base):
    """
    Historical record of working hours changes for a user.
    Allows tracking when a user's weekly hours changed (e.g., part-time adjustments).
    """

    __tablename__ = "working_hours_changes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    effective_from = Column(Date, nullable=False, index=True)  # Date from which these hours are valid
    # #431: zwei Nachkommastellen — im Tagesplan-Modus ist dieser Wert die
    # ABGELEITETE Summe der fuenf Tageswerte (je Numeric(4,2)). Mit nur einer
    # Nachkommastelle waere 8,25 + 5,00 + 4,50 = 17,75 als 17,8 gelandet: der
    # Wert widerspraeche der eigenen Zeile, taeuschte in der #415-Berichtsspalte
    # „Wochenstunden" eine Aenderung vor und liesse den Snapshot-Vergleich in
    # create_working_hours_change eine ueberfluessige Basis-Zeile anlegen.
    # (``users.weekly_hours`` bleibt bewusst Numeric(4,1) — andere Tabelle,
    # eigene Entscheidung.)
    weekly_hours = Column(Numeric(8, 6), nullable=False)  # e.g., 20.0, 30.0, 38.5, 17.75
    # #431: die Zeile ist ein vollstaendiger Vertrags-Snapshot ab
    # ``effective_from`` — nicht nur die Wochenstunden. Damit ist „die naechste
    # Zeile" immer die richtige Fenstergrenze, egal WELCHER Soll-Treiber sich
    # geaendert hat (Modus, Tageswerte, Arbeitstage, Wochenstunden).
    use_daily_schedule = Column(Boolean, nullable=False, default=False, server_default='false')
    hours_monday = Column(Numeric(8, 6), nullable=True)
    hours_tuesday = Column(Numeric(8, 6), nullable=True)
    hours_wednesday = Column(Numeric(8, 6), nullable=True)
    hours_thursday = Column(Numeric(8, 6), nullable=True)
    hours_friday = Column(Numeric(8, 6), nullable=True)
    # NULL = Rueckfall auf user.work_days_per_week (Bestandszeilen vor #431
    # tragen den Backfill-Wert, neue Zeilen setzen ihn immer).
    work_days_per_week = Column(Integer, nullable=True)
    # Spec 2026-10-08 (E8): Blöcke ab effective_from. NULL heißt „keine Blöcke"
    # — NIE Rückfall auf users.work_blocks (sonst schlüge jede Sync der
    # User-Zeile rückwirkend in alle Altzeilen durch, #431-Fehlerklasse).
    # Änderung nur per Neuzuweisung des ganzen Werts (keine In-place-Mutation).
    # ``none_as_null`` an BEIDEN Varianten (auf PG zählt das Flag des JSONB-
    # Typs): ein ausdrücklich zugewiesenes ``None`` landet sonst als JSON-Wert
    # ``null`` statt SQL-NULL — zwei DB-Darstellungen von „keine Blöcke", die
    # das ORM gleich liest, jede ``IS NULL``-Abfrage aber verschieden zählt.
    blocks = Column(
        JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql"),
        nullable=True,
    )
    # 075: Vertrags-Snapshot; NULL in agreed = abgeleitet, nie Rückfall auf users.
    # Bewusst ohne Python-Default: jeder Schreibweg setzt alle fünf ausdrücklich.
    # #613 (Migration 080): Wechsel alle N Wochen. NULL = kein Wechsel. Nur als
    # ganzer Wert neu zuweisen (wie ``blocks``); die übrigen Spalten tragen dann
    # das Mittel über den Zyklus, die Zykluswoche löst ``get_schedule_for_date`` auf.
    rotation = Column(
        JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql"),
        nullable=True,
    )
    vacation_days = Column(Numeric(4, 1), nullable=False)
    track_hours = Column(Boolean, nullable=False)
    milog_working_time_account = Column(Boolean, nullable=False)
    agreed_monthly_hours = Column(Numeric(5, 1), nullable=True)
    use_fixed_monthly_target = Column(Boolean, nullable=False)
    note = Column(String(500), nullable=True)  # Optional note about the change
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    @property
    def revision(self) -> str:
        """#629: Kennung des Zeileninhalts. „Korrigieren“ schickt sie mit, damit ein
        veralteter Dialog keine zwischenzeitliche Korrektur derselben Zeile überschreibt
        (id und effective_from bleiben beim Ersetzen gleich)."""
        def plain(value):
            return format(value.normalize(), "f") if isinstance(value, Decimal) else value
        content = {c.key: plain(getattr(self, c.key)) for c in self.__table__.columns
                   if c.key not in ("id", "tenant_id", "user_id", "created_at")}
        return hashlib.sha256(json.dumps(content, sort_keys=True, default=str).encode()).hexdigest()[:16]

    def __repr__(self):
        return f"<WorkingHoursChange(user_id={self.user_id}, effective_from={self.effective_from}, weekly_hours={self.weekly_hours})>"
