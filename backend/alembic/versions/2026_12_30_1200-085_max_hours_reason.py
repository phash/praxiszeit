"""Begründung für mehr als 10 Stunden am Tag (§ 3, § 14 ArbZG)

``time_entries.max_hours_exception_reason`` und
``change_requests.proposed_max_hours_exception_reason``: warum an einem Tag mehr
als 10 Stunden angerechnet werden. NULL = keine Begründung erfasst. Die Migration
legt nur die beiden leeren Spalten an.

Revision ID: 085_max_hours_reason
Revises: 084_vacation_taken_before
Create Date: 2026-12-30
"""
from alembic import op
import sqlalchemy as sa


revision = "085_max_hours_reason"
down_revision = "084_vacation_taken_before"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("time_entries", sa.Column("max_hours_exception_reason", sa.Text(), nullable=True))
    op.add_column("change_requests", sa.Column("proposed_max_hours_exception_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    """Bricht ab, solange Begründungen erfasst sind: sie gehören zur
    Arbeitszeitaufzeichnung und gingen mit der Spalte still verloren (Muster 084)."""
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        # FORCE RLS: ohne den Schalter sähe ein Eigentümer ohne Superuser-Recht 0 Zeilen.
        conn.execute(sa.text("SET LOCAL app.is_superadmin = 'true'"))
    count = conn.execute(sa.text(
        "SELECT (SELECT count(*) FROM time_entries WHERE max_hours_exception_reason IS NOT NULL)"
        " + (SELECT count(*) FROM change_requests WHERE proposed_max_hours_exception_reason IS NOT NULL)"
    )).scalar()
    if count:
        raise RuntimeError(
            f"Downgrade von 085 abgebrochen: {count} Begründung(en) für mehr als 10 Stunden sind erfasst. "
            "Sie gingen mit der Spalte verloren."
        )
    op.drop_column("change_requests", "proposed_max_hours_exception_reason")
    op.drop_column("time_entries", "max_hours_exception_reason")
