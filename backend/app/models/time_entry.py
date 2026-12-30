from sqlalchemy import Boolean, Column, Date, Time, Integer, Text, DateTime, Numeric, ForeignKey, UniqueConstraint, case
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.ext.hybrid import hybrid_property
from decimal import Decimal
import uuid
from app.database import Base

# #592: feste Skala von ``net_hours`` (minutengenau, deterministisch je Minutenzahl).
NET_HOURS_SCALE = Decimal('0.000001')


class TimeEntry(Base):
    """Time entry model for tracking work hours."""

    __tablename__ = "time_entries"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    date = Column(Date, nullable=False, index=True)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=True)
    break_minutes = Column(Integer, default=0, nullable=False)
    # #201: tatsächlich gestempelte/eingegebene Zeit, falls die Soll-Fenster-
    # Kappung die jeweilige Seite verändert hat (sonst NULL = nicht gekappt).
    raw_start_time = Column(Time, nullable=True)
    raw_end_time = Column(Time, nullable=True)
    # Spec 2026-10-08: nicht angerechnete Minuten in der Lücke zwischen zwei
    # Arbeitsblöcken (E11). NIE Eingabefeld, immer serverseitig aus clamp().
    uncredited_minutes = Column(Integer, nullable=False, default=0, server_default="0")
    # „Anerkennen" (E12, Endpunkt in PR2): Eintrag wird nie gekappt.
    credit_override = Column(Boolean, nullable=False, default=False, server_default="false")
    # P18: vom Auto-Close geschlossen — raw_end_time 23:59 ist dann kein Stempel.
    auto_closed = Column(Boolean, nullable=False, default=False, server_default="false")
    # E79: Puffer der letzten Kappung gegen Blöcke; NULL = nie gegen Blöcke
    # gekappt bzw. Bestand vor 073 („unbekannt → aktueller Puffer").
    clamp_grace_minutes = Column(Integer, nullable=True)
    note = Column(Text, nullable=True)
    sunday_exception_reason = Column(Text, nullable=True)  # §10 ArbZG: reason for Sunday/holiday work
    break_waiver_reason = Column(Text, nullable=True)  # #144 §4 ArbZG: reason a mandatory break was not possible
    # §3/§14 ArbZG: warum am Tag mehr als 10 h angerechnet werden (Migration 085).
    # Dokumentiert die Überschreitung, macht sie nicht zulässig.
    max_hours_exception_reason = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint('tenant_id', 'user_id', 'date', 'start_time', name='uq_tenant_user_date_start'),
    )

    def _net_seconds(self) -> int:
        """#592: Netto-Sekunden als GANZE Zahl (Ende − Beginn − Pause −
        ``uncredited_minutes``), nie negativ, 0 bei offenem Eintrag. Einzige
        Grundlage von ``net_hours`` und ``net_minutes`` — kein float, damit
        dieselbe Minutenzahl immer denselben Wert ergibt (Verkürzungsprüfung
        ``new_net < old_net`` in ``wh_change_service``)."""
        if not self.start_time or not self.end_time:
            return 0
        start_seconds = self.start_time.hour * 3600 + self.start_time.minute * 60 + self.start_time.second
        end_seconds = self.end_time.hour * 3600 + self.end_time.minute * 60 + self.end_time.second
        net = (end_seconds - start_seconds
               - (self.break_minutes or 0) * 60
               - (self.uncredited_minutes or 0) * 60)
        return max(net, 0)

    @property
    def net_minutes(self) -> int:
        """#592: angerechnete Minuten des Eintrags, exakt (Schreibwege speichern
        ganze Minuten; Altbestand mit Sekunden wird auf die Minute gerundet).
        Gleiche Formel wie ``routers/time_entries._net_minutes`` (harte
        §3-Prüfungen)."""
        return (self._net_seconds() + 30) // 60

    @hybrid_property
    def net_hours(self) -> Decimal:
        """
        Angerechnete Stunden (Ende − Beginn − Pause − ``uncredited_minutes``).

        #592: MINUTENGENAU, nicht mehr je Eintrag auf 0,01 h gerundet — aus
        ganzen Sekunden als ``Decimal`` mit fester Skala 0,000001 (4 h 10 →
        4.166667). Summen über Einträge sind damit exakt bis auf 5·10⁻⁷ h je
        Eintrag; gerundet wird erst für die Anzeige (H:MM bzw. 2 Stellen).

        Spec 2026-10-08 (E13): ``uncredited_minutes`` = Zeit zwischen zwei
        Arbeitsblöcken, die nicht angerechnet wird. ``or 0`` deckt transiente
        Einträge vor dem flush ab (der Spalten-Default greift erst dort).
        """
        return (Decimal(self._net_seconds()) / Decimal(3600)).quantize(NET_HOURS_SCALE)

    @net_hours.expression
    def net_hours(cls):
        """
        F-032: SQL-level expression for net_hours so callers can push
        aggregation into Postgres via ``func.sum(TimeEntry.net_hours)`` and
        avoid loading every row into Python. The Python path above stays
        authoritative for single-row access (exact Decimal);
        this expression mirrors it for aggregate queries.

        NULL-safe: returns 0 when end_time is NULL (open entries).
        Dialect-portable: uses CASE for the max(..., 0) floor instead of
        Postgres-only GREATEST(), so the test suite on SQLite still works.

        Spec 2026-10-08 (E13/6.1): zieht ``uncredited_minutes`` ab wie der
        Python-Pfad. #592: beide rechnen ungerundet; Parität bis auf die
        sechste Nachkommastelle je Zeile (``test_net_hours_parity_pg.py``).
        """
        duration = (
            func.extract("epoch", cls.end_time - cls.start_time) / 3600.0
            - cls.break_minutes / 60.0
            - func.coalesce(cls.uncredited_minutes, 0) / 60.0
        )
        return case(
            (cls.end_time.is_(None), 0),
            (duration < 0, 0),
            else_=duration,
        )

    def __repr__(self):
        return f"<TimeEntry(id={self.id}, user_id={self.user_id}, date={self.date}, net_hours={self.net_hours})>"
