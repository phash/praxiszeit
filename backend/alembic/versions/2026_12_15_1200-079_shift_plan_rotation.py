"""#607: Schichtpläne im Wechsel (alle N Wochen)

``shift_plans.rotation_weeks`` / ``rotation_position`` / ``rotation_anchor_date``
    Ein Plan gilt bisher an jedem Tag, an dem er eingeschaltet ist (manuell
    ``is_active`` oder Datumsfenster). Mit Rhythmus gilt er nur in jeder N-ten
    Woche: ``((Tag − Stichtag).days // 7) % rotation_weeks == rotation_position``.
    Der Stichtag ist immer ein Montag. NULL in allen drei Spalten = jede Woche
    (Bestand, unverändert).

    Bewusst NICHT über gerade/ungerade Kalenderwoche: 2026 hat 53 ISO-Wochen,
    KW 53 und KW 1 wären beide ungerade.

Prüfregeln (CHECK): alle drei gesetzt oder keine; 2 ≤ N ≤ 12;
0 ≤ Position < N; Stichtag ist ein Montag (ISODOW 1).

Reine Spalten-Ergänzung an einer Tabelle mit bestehender RLS-Policy (053) —
keine Policy, keine Funktion, kein Trigger.
"""
from alembic import op
import sqlalchemy as sa

revision = "079_shift_plan_rotation"
down_revision = "078_exact_soll_minutes"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("shift_plans", sa.Column("rotation_weeks", sa.SmallInteger(), nullable=True))
    op.add_column("shift_plans", sa.Column("rotation_position", sa.SmallInteger(), nullable=True))
    op.add_column("shift_plans", sa.Column("rotation_anchor_date", sa.Date(), nullable=True))
    op.create_check_constraint(
        "ck_shift_plans_rotation_complete",
        "shift_plans",
        "(rotation_weeks IS NULL AND rotation_position IS NULL AND rotation_anchor_date IS NULL)"
        " OR (rotation_weeks IS NOT NULL AND rotation_position IS NOT NULL"
        " AND rotation_anchor_date IS NOT NULL)",
    )
    op.create_check_constraint(
        "ck_shift_plans_rotation_weeks",
        "shift_plans",
        "rotation_weeks IS NULL OR (rotation_weeks >= 2 AND rotation_weeks <= 12)",
    )
    op.create_check_constraint(
        "ck_shift_plans_rotation_position",
        "shift_plans",
        "rotation_position IS NULL OR (rotation_position >= 0 AND rotation_position < rotation_weeks)",
    )
    op.create_check_constraint(
        "ck_shift_plans_rotation_monday",
        "shift_plans",
        "rotation_anchor_date IS NULL OR EXTRACT(ISODOW FROM rotation_anchor_date) = 1",
    )


def downgrade():
    """Verloren geht nur der Rhythmus — den gab es vor dieser Migration nicht.
    Ein Plan im Wechsel gilt danach wieder jede Woche, in der er eingeschaltet ist."""
    for name in (
        "ck_shift_plans_rotation_monday",
        "ck_shift_plans_rotation_position",
        "ck_shift_plans_rotation_weeks",
        "ck_shift_plans_rotation_complete",
    ):
        op.drop_constraint(name, "shift_plans", type_="check")
    op.drop_column("shift_plans", "rotation_anchor_date")
    op.drop_column("shift_plans", "rotation_position")
    op.drop_column("shift_plans", "rotation_weeks")
