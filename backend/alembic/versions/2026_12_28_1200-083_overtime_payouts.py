"""Ausgezahlte Stunden je Person und Monat („Stunden auszahlen“)

``overtime_payouts``: eine Zeile je Mandant, Person und Monat. Sie senkt nur das
Überstundenkonto, nie Ist oder Soll. Die Migration legt nur die Tabelle an und
ändert kein Altergebnis.

``user_id`` ``ON DELETE CASCADE`` (die Zeile gehört der Person, Art.-17-Hard-Delete
``purge_user``), ``updated_by`` ``ON DELETE SET NULL``. RLS wie 081.

Revision ID: 083_overtime_payouts
Revises: 082_user_last_seen_notice
Create Date: 2026-12-28
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "083_overtime_payouts"
down_revision = "082_user_last_seen_notice"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "overtime_payouts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False),
        sa.Column("booked_on", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(40), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.UniqueConstraint("tenant_id", "user_id", "year", "month",
                            name="uq_overtime_payouts_tenant_user_month"),
    )
    op.create_index("ix_overtime_payouts_user_id", "overtime_payouts", ["user_id"])

    op.execute("ALTER TABLE overtime_payouts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE overtime_payouts FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON overtime_payouts
        USING (
            current_setting('app.is_superadmin', true) = 'true'
            OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
        )
        WITH CHECK (
            current_setting('app.is_superadmin', true) = 'true'
            OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
        )
    """)


def downgrade() -> None:
    """Bricht ab, solange Auszahlungen eingetragen sind: ohne die Tabelle stiege
    das Überstundenkonto dieser Personen still (Muster 081)."""
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        # FORCE RLS: ohne den Schalter sähe ein Eigentümer ohne Superuser-Recht 0 Zeilen.
        conn.execute(sa.text("SET LOCAL app.is_superadmin = 'true'"))
    count = conn.execute(sa.text("SELECT count(*) FROM overtime_payouts")).scalar()
    if count:
        raise RuntimeError(
            f"Downgrade von 083 abgebrochen: {count} Eintrag/Einträge „Stunden auszahlen“. "
            "Bitte zuerst entfernen."
        )
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON overtime_payouts")
    op.drop_index("ix_overtime_payouts_user_id", table_name="overtime_payouts")
    op.drop_table("overtime_payouts")
