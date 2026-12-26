"""Migration 082 (Postgres-only): ``users.last_seen_notice``.

Wegwerf-Datenbank (Muster ``test_081_vacation_supplements_pg.py``), Alembic als
Unterprozess:

* 081 → 082 → 081 → 082 mit Bestandsdaten: Bestand bleibt bitgleich, die Spalte
  ist ``varchar(40)`` NULL und fehlt nach dem Downgrade wieder.
* Schreiben über das ORM und die Längengrenze 40 auf PG (SQLite prüft sie nicht).
* Restore-Prüfungen (Tabellen + Zeilenschutz) passen auf eine bis 082 migrierte DB.

Eingehängt in ``scripts/local-ci.sh`` Schritt 2 und den PostgreSQL-Schritt von
``.github/workflows/cross-tenant-ci.yml`` (im SQLite-Schritt per ``--ignore``).
"""
import os

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from tests.pg_migration_helpers import BACKEND, alembic as _alembic, md5, scratch_database

ADMIN_URL = os.environ.get("ADMIN_DB_URL") or os.environ.get("DATABASE_URL_MIGRATIONS")
if not ADMIN_URL or not ADMIN_URL.startswith("postgresql"):
    pytest.skip(
        "test_082_last_seen_notice_pg.py braucht PostgreSQL (ADMIN_DB_URL / DATABASE_URL_MIGRATIONS)",
        allow_module_level=True,
    )

from app.core.notices import YEAR_GREETING_NOTICE_KEY  # noqa: E402
from app.models import User  # noqa: E402

TENANT = "00000000-0000-0000-0000-000000000001"  # legt Migration 027 an
BASE_REV = "081_vacation_supplements"
HEAD_REV = "082_user_last_seen_notice"
ADMIN = "08200000-0000-4000-8000-000000000001"
EMPLOYEE = "08200000-0000-4000-8000-000000000002"


@pytest.fixture
def scratch():
    with scratch_database(ADMIN_URL, "pz082") as db:
        yield db


def _seed(conn):
    for uid, name, role in ((ADMIN, "chef", "ADMIN"), (EMPLOYEE, "petra", "EMPLOYEE")):
        conn.execute(text(
            "INSERT INTO users (id, tenant_id, username, email, password_hash, first_name, last_name, role, "
            "weekly_hours, work_days_per_week, use_daily_schedule, track_hours, vacation_days, is_active, "
            "onboarding_completed_at) VALUES (:id, :t, :n, :n || '@example.invalid', 'h', 'Petra', "
            "'Schulz', :r, 40, 5, false, true, 30, true, now())"
        ), {"id": uid, "t": TENANT, "n": name, "r": role})


def _snapshot(conn):
    return md5(conn, "SELECT id, username, role, email, onboarding_completed_at, updated_at FROM users")


def _column(conn):
    return conn.execute(text(
        "SELECT data_type, character_maximum_length, is_nullable FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = 'users' AND column_name = 'last_seen_notice'"
    )).one_or_none()


def test_round_trip_082_keeps_existing_data(scratch):
    url, engine = scratch
    _alembic(url, "upgrade", BASE_REV)
    with engine.begin() as conn:
        _seed(conn)
        before = _snapshot(conn)
        assert _column(conn) is None
    _alembic(url, "upgrade", HEAD_REV)
    with engine.begin() as conn:
        assert _column(conn) == ("character varying", 40, "YES")
        assert _snapshot(conn) == before
        assert conn.execute(text("SELECT count(*) FROM users WHERE last_seen_notice IS NOT NULL")).scalar() == 0
        conn.execute(text("UPDATE users SET last_seen_notice = :k WHERE id = :id"),
                     {"k": YEAR_GREETING_NOTICE_KEY, "id": ADMIN})
    _alembic(url, "downgrade", BASE_REV)
    with engine.begin() as conn:
        assert _column(conn) is None
        assert _snapshot(conn) == before
    _alembic(url, "upgrade", HEAD_REV)
    with engine.begin() as conn:
        assert _column(conn) == ("character varying", 40, "YES")
        assert _snapshot(conn) == before


def test_orm_write_and_length_limit(scratch):
    url, engine = scratch
    _alembic(url, "upgrade", HEAD_REV)
    with engine.begin() as conn:
        _seed(conn)
    session = sessionmaker(bind=engine)()
    try:
        session.execute(text("SET app.is_superadmin = 'true'"))
        admin = session.get(User, ADMIN)
        assert admin.last_seen_notice is None
        admin.last_seen_notice = YEAR_GREETING_NOTICE_KEY
        session.commit()
        session.expire_all()
        assert session.get(User, ADMIN).last_seen_notice == YEAR_GREETING_NOTICE_KEY
        assert session.get(User, EMPLOYEE).last_seen_notice is None
    finally:
        session.close()
    with pytest.raises(Exception, match="too long|zu lang"):
        with engine.begin() as conn:
            conn.execute(text("UPDATE users SET last_seen_notice = :k WHERE id = :id"),
                         {"k": "x" * 41, "id": ADMIN})


def test_restore_checks_match_the_migrated_database(scratch):
    """Restore-Prüfungen passen auf eine frisch bis 082 migrierte Datenbank (eine
    neue Spalte ändert weder Tabellen- noch Zeilenschutz-Erwartung). Braucht
    ``praxiszeit-server.py`` (Repo-Wurzel gemountet), sonst übersprungen."""
    import importlib.util
    import json
    path = BACKEND.parent / "praxiszeit-server.py"
    if not path.exists():
        pytest.skip("praxiszeit-server.py fehlt (nur Backend gemountet)")
    spec = importlib.util.spec_from_file_location("praxiszeit_server_082", path)
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    url, engine = scratch
    _alembic(url, "upgrade", HEAD_REV)
    versions = BACKEND / "alembic" / "versions"
    tables_expected = srv.expected_db_tables(versions, HEAD_REV)
    rls = srv.expected_db_rls(versions, HEAD_REV)
    functions, triggers = srv.expected_db_routines(versions, HEAD_REV)
    with engine.connect() as conn:
        raw = conn.exec_driver_sql(srv._ROUTINE_CATALOG_SQL.replace("%", "%%")).scalar()
        found = raw if isinstance(raw, dict) else json.loads(raw)
        tables = {t["name"] for t in found["tables"] if t["schema"] == "public"}
        script, order = srv.rls_deparse_sql(rls, tables)
        statements = [st for st in script.split(";\n") if st.strip()]
        for st in statements[1:-2]:
            conn.exec_driver_sql(st.replace("%", "%%"))
        raw = conn.exec_driver_sql(statements[-2].replace("%", "%%")).scalar()
        conn.rollback()
    deparsed = raw if isinstance(raw, dict) else json.loads(raw)
    assert srv.check_restored_tables(found, tables_expected) == []
    assert srv.check_restored_rls(found["tables"], rls, deparsed, order) == []
    assert srv.check_restored_routines(found, functions, triggers) == []
