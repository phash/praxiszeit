"""Einmalige Hinweise für Verwaltungskonten: ``users.last_seen_notice``

Schlüssel des zuletzt gesehenen Hinweises (z. B. ``jahresgruss-2026``), gesetzt
über ``POST /api/auth/notice/seen`` (Positivliste ``app.core.notices``). NULL =
noch keinen Hinweis gesehen. Wiederverwendbar: ein späterer Hinweis bekommt
einen neuen Schlüssel, keine neue Spalte.

Keine Datenänderung; die Spalte hängt an ``users`` (RLS unverändert).

Revision ID: 082_user_last_seen_notice
Revises: 081_vacation_supplements
Create Date: 2026-12-26
"""
from alembic import op
import sqlalchemy as sa


revision = "082_user_last_seen_notice"
down_revision = "081_vacation_supplements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("last_seen_notice", sa.String(40), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "last_seen_notice")
