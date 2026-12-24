"""PraxisZeit-Backend.

SQLAlchemy 2.1 verbindet ``postgresql://…`` standardmäßig über psycopg 3
(Migrationsleitfaden 2.1, „Default PostgreSQL driver changed to psycopg“).
PraxisZeit liefert psycopg2 aus, und die Verbindungs-URLs der Bestands-
installationen (Docker ``.env``/compose, nativ ``praxiszeit-server.py``,
Kunden-``DATABASE_URL``) lauten ``postgresql://`` ohne Treiber. Damit sie
unverändert weiterlaufen, bleibt ``postgresql://`` hier für den ganzen Prozess
psycopg2 — EINE Stelle für App, alembic (``alembic/env.py`` importiert ``app``),
Backup-Rolle und Tests. Ausdrückliche Treiber (``postgresql+psycopg2://``)
wirken wie bisher.
"""
from sqlalchemy.dialects import registry as _sa_dialects

_sa_dialects.register(
    "postgresql", "sqlalchemy.dialects.postgresql.psycopg2", "PGDialect_psycopg2"
)
