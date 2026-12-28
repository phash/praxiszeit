"""Ausgezahlte Stunden je Person und Monat („Stunden auszahlen“).

Die Zeile senkt NUR das Überstundenkonto. Ist, Soll und Monatssaldo bleiben
unverändert: die Stunden wurden gearbeitet und müssen im Nachweis (§ 16 ArbZG,
§ 17 MiLoG) stehen bleiben. Anlass ist der Minijob mit Arbeitszeitkonto: bei
gelegentlichem, unvorhersehbarem Mehrbedarf werden Mehrstunden direkt bezahlt
und nicht auf das Konto eingestellt (§ 8 Abs. 1b SGB IV).

``minutes`` ist ganzzahlig, damit das minutengenaue Konto (#592) exakt aufgeht.
``booked_on`` ist der Tag, ab dem die Auszahlung in Ständen „bis Datum X“ zählt:
Monatsende, im laufenden Monat der Vortag der Eingabe (nie nach dem
Saldo-Stichtag #313, sonst bliebe die Anzeige bis zum nächsten Tag stehen).
"""
import uuid

from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.database import Base

REASON_MINIJOB_EXCEEDANCE = "minijob_exceedance"
REASON_OVERTIME = "overtime"


class OvertimePayout(Base):
    __tablename__ = "overtime_payouts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", "year", "month",
                         name="uq_overtime_payouts_tenant_user_month"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Kein index=True auf tenant_id: das UNIQUE deckt es ab.
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    # Art. 17 (purge_user): die Zeile gehört der Person und geht mit ihr.
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    year = Column(Integer, nullable=False)
    month = Column(Integer, nullable=False)
    minutes = Column(Integer, nullable=False)
    booked_on = Column(Date, nullable=False)
    reason = Column(String(40), nullable=False)
    note = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    # ON DELETE SET NULL: darf den Hard-Delete der handelnden Verwaltung nie blockieren.
    updated_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    def __repr__(self):
        return f"<OvertimePayout(user_id={self.user_id}, {self.year}-{self.month:02d}, minutes={self.minutes})>"
