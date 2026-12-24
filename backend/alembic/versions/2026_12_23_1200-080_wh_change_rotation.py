"""#613: Soll-Arbeitszeit im Wechsel alle N Wochen

``working_hours_changes.rotation`` (JSON/JSONB, NULL = kein Wechsel)
    ``{"anchor": "<Montag der Woche 1>", "weeks": [{"hours": [Mo…Fr], "blocks": <Woche>|null}, …]}``
    mit 2 ≤ N ≤ 12 Wochen. Die übrigen Spalten der Zeile tragen das Mittel über
    den Zyklus; ``calculation_service.get_schedule_for_date`` löst je Datum die
    Zykluswoche auf. Geprüft wird die Form beim Schreiben (Schema), nicht per CHECK.

Reine Spalten-Ergänzung an einer Tabelle mit bestehender RLS-Policy — keine
Policy, keine Funktion, kein Trigger.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "080_wh_change_rotation"
down_revision = "079_shift_plan_rotation"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "working_hours_changes",
        sa.Column(
            "rotation",
            sa.JSON(none_as_null=True).with_variant(postgresql.JSONB(none_as_null=True), "postgresql"),
            nullable=True,
        ),
    )


def downgrade():
    """Bricht ab, solange eine Zeile einen Wechsel trägt: ohne die Spalte rechnete
    die Zeile still mit dem Mittel — ein stiller Datenverlust am Soll."""
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        # FORCE RLS (Migration 027): ohne den Schalter sähe ein Eigentümer ohne
        # Superuser-Recht 0 Zeilen und die Sperre liefe ins Leere (Muster 075/078).
        conn.execute(sa.text("SET LOCAL app.is_superadmin = 'true'"))
    count = conn.execute(
        sa.text("SELECT count(*) FROM working_hours_changes WHERE rotation IS NOT NULL")
    ).scalar()
    if count:
        raise RuntimeError(
            f"Downgrade von 080 abgebrochen: {count} Arbeitszeit-Änderung(en) im Wechsel. "
            "Bitte zuerst durch eine feste Woche ersetzen."
        )
    op.drop_column("working_hours_changes", "rotation")
