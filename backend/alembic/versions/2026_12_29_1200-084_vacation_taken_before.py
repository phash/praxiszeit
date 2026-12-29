"""Urlaub vor dem Start von PraxisZeit (#627)

``vacation_supplements.taken_before_days``: Urlaubstage, die eine Person im Jahr
schon genommen hatte, bevor die Praxis mit PraxisZeit begann. NULL = nicht
geprüft, 0 = geprüft und nichts genommen. Die Migration legt nur die Spalte an
(NULL) und ändert kein Altergebnis. Eine Zeile mit ``days = 0`` trägt dann nur
diese Angabe. RLS und Kaskade bestehen seit 081.

Revision ID: 084_vacation_taken_before
Revises: 083_overtime_payouts
Create Date: 2026-12-29
"""
from alembic import op
import sqlalchemy as sa


revision = "084_vacation_taken_before"
down_revision = "083_overtime_payouts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("vacation_supplements", sa.Column("taken_before_days", sa.Numeric(5, 2), nullable=True))


def downgrade() -> None:
    """Bricht ab, solange Tage eingetragen sind: ohne die Spalte stiege der
    Resturlaub dieser Personen still (Muster 081). Eine geprüfte 0 ändert keine
    Zahl; Zeilen, die nur sie trugen, fallen weg."""
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        # FORCE RLS: ohne den Schalter sähe ein Eigentümer ohne Superuser-Recht 0 Zeilen.
        conn.execute(sa.text("SET LOCAL app.is_superadmin = 'true'"))
    count = conn.execute(sa.text(
        "SELECT count(*) FROM vacation_supplements WHERE taken_before_days > 0")).scalar()
    if count:
        raise RuntimeError(
            f"Downgrade von 084 abgebrochen: {count} Eintrag/Einträge „Urlaub vor dem Start“. "
            "Bitte zuerst auf 0 Tage setzen."
        )
    conn.execute(sa.text(
        "DELETE FROM vacation_supplements WHERE days = 0 AND taken_before_days IS NOT NULL"))
    op.drop_column("vacation_supplements", "taken_before_days")
