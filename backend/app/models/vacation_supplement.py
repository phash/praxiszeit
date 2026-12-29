"""R2-D-01: von der Verwaltung ergänzter Urlaub eines Jahres („Urlaub ergänzen“).

Eine Zeile je Person und Jahr: zusätzliche Urlaubstage, die GENAU in diesem Jahr
gelten. Sie werden zum Jahresanspruch addiert (``calculation_service.
vacation_entitlement_days``) und nicht anteilig gekürzt; ins Folgejahr wirken sie
nur über den normalen Resturlaub-Übertrag. Anlass ist die Warnung „Anspruch unter
dem gesetzlichen Mindesturlaub“ (``statutory_vacation_shortfall``), der Wert ist
aber frei wählbar. Kein Feld der Vertragszeile (würde anteilig gekürzt und gälte
im Folgejahr weiter) und kein ``YearCarryover`` (Übertrag aus dem Vorjahr mit
Verfallsdatum, wird vom Jahresabschluss des Vorjahres überschrieben).

``taken_before_days`` (#627, „Urlaub vor dem Start“): Tage, die die Person im Jahr
schon vor dem Start von PraxisZeit genommen hatte — VERBRAUCH, kein Anspruch
(``calculation_service.vacation_taken_before_days``). NULL = nicht geprüft, 0 =
geprüft, nichts genommen. Eine Zeile mit ``days = 0`` trägt nur diese Angabe und
ist kein ergänzter Urlaub.
"""
import uuid

from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.database import Base


class VacationSupplement(Base):
    __tablename__ = "vacation_supplements"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", "year", name="uq_vacation_supplements_tenant_user_year"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Kein index=True auf tenant_id: das UNIQUE (tenant_id, user_id, year) deckt es ab.
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    # Art. 17 (purge_user): die Zeile gehört der Person und geht mit ihr.
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    year = Column(Integer, nullable=False)
    days = Column(Numeric(5, 2), nullable=False)
    taken_before_days = Column(Numeric(5, 2), nullable=True)
    note = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    # ON DELETE SET NULL: darf den Hard-Delete der handelnden Verwaltung nie blockieren.
    updated_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    def __repr__(self):
        return f"<VacationSupplement(user_id={self.user_id}, year={self.year}, days={self.days})>"
