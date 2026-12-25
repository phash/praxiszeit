"""R2-D-01: ergänzter Urlaub je Person und Jahr („Urlaub ergänzen“)

``vacation_supplements`` (eine Zeile je Mandant, Person, Jahr): zusätzliche
Urlaubstage, die genau in diesem Jahr zum Anspruch addiert werden (nicht anteilig
gekürzt). Die Migration legt nur die Tabelle an und ändert kein Altergebnis.

``user_id`` ``ON DELETE CASCADE`` (die Zeile gehört der Person, Art.-17-Hard-Delete
``purge_user``), ``updated_by`` ``ON DELETE SET NULL`` (die handelnde Verwaltung
darf den Hard-Delete nie blockieren). RLS wie ``reduced_days`` (074).

Revision ID: 081_vacation_supplements
Revises: 080_wh_change_rotation
Create Date: 2026-12-25
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "081_vacation_supplements"
down_revision = "080_wh_change_rotation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "vacation_supplements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("days", sa.Numeric(5, 2), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.UniqueConstraint("tenant_id", "user_id", "year",
                            name="uq_vacation_supplements_tenant_user_year"),
    )
    op.create_index("ix_vacation_supplements_user_id", "vacation_supplements", ["user_id"])

    op.execute("ALTER TABLE vacation_supplements ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE vacation_supplements FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON vacation_supplements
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
    """Bricht ab, solange ergänzter Urlaub eingetragen ist: ohne die Tabelle sänke
    der Urlaubsanspruch dieser Personen still (Muster 080)."""
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        # FORCE RLS: ohne den Schalter sähe ein Eigentümer ohne Superuser-Recht 0 Zeilen.
        conn.execute(sa.text("SET LOCAL app.is_superadmin = 'true'"))
    count = conn.execute(sa.text("SELECT count(*) FROM vacation_supplements")).scalar()
    if count:
        raise RuntimeError(
            f"Downgrade von 081 abgebrochen: {count} Eintrag/Einträge „Urlaub ergänzen“. "
            "Bitte zuerst auf 0 Tage setzen."
        )
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON vacation_supplements")
    op.drop_index("ix_vacation_supplements_user_id", table_name="vacation_supplements")
    op.drop_table("vacation_supplements")
