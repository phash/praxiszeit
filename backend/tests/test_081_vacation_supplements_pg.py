"""R2-D-01 (Postgres-only): Migration 081 ``vacation_supplements``.

Wegwerf-Datenbank (Muster ``test_080_rotation_pg.py``), Alembic als Unterprozess:

* 080 → 081 → 080 → 081 mit Bestandsdaten: Bestand bleibt bitgleich, die Tabelle
  hat RLS (ENABLE + FORCE + Policy ``tenant_isolation``).
* Mandantentrennung als Rolle ohne Superuser-Recht (wie ``praxiszeit_app``).
* ``user_id`` ON DELETE CASCADE, ``updated_by`` ON DELETE SET NULL (Art. 17).
* Downgrade bricht ab, solange eine Ergänzung eingetragen ist.
* Ergänzte Tage wirken auf PG im Anspruch (Numeric-Rundreise).

Eingehängt in ``scripts/local-ci.sh`` Schritt 2 und den PostgreSQL-Schritt von
``.github/workflows/cross-tenant-ci.yml`` (im SQLite-Schritt per ``--ignore``).
"""
import os
import subprocess
import sys
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from tests.pg_migration_helpers import BACKEND, alembic as _alembic, md5, scratch_database

ADMIN_URL = os.environ.get("ADMIN_DB_URL") or os.environ.get("DATABASE_URL_MIGRATIONS")
if not ADMIN_URL or not ADMIN_URL.startswith("postgresql"):
    pytest.skip(
        "test_081_vacation_supplements_pg.py braucht PostgreSQL (ADMIN_DB_URL / DATABASE_URL_MIGRATIONS)",
        allow_module_level=True,
    )

from app.models import User  # noqa: E402
from app.services import calculation_service as cs  # noqa: E402

TENANT = "00000000-0000-0000-0000-000000000001"  # legt Migration 027 an
OTHER = "00000000-0000-0000-0000-0000000000f1"
BASE_REV = "080_wh_change_rotation"
HEAD_REV = "081_vacation_supplements"
USER = "08100000-0000-4000-8000-000000000001"
ADMIN = "08100000-0000-4000-8000-000000000002"


@pytest.fixture
def scratch():
    with scratch_database(ADMIN_URL, "pz081") as db:
        yield db


def _seed(conn):
    conn.execute(text("INSERT INTO tenants (id, name, slug) VALUES (:id, 'Zweite Praxis', 'zweite') "
                      "ON CONFLICT DO NOTHING"), {"id": OTHER})
    for uid, name in ((USER, "petra"), (ADMIN, "chef")):
        conn.execute(text(
            "INSERT INTO users (id, tenant_id, username, email, password_hash, first_name, last_name, role, "
            "weekly_hours, work_days_per_week, use_daily_schedule, track_hours, vacation_days, is_active, "
            "first_work_day, last_work_day) VALUES (:id, :t, :n, :n || '@example.invalid', 'h', 'Petra', "
            "'Schulz', 'EMPLOYEE', 40, 5, false, true, 20, true, '2020-01-01', "
            "CASE WHEN :n = 'petra' THEN DATE '2026-08-31' END)"
        ), {"id": uid, "t": TENANT, "n": name})


def _snapshot(conn):
    return md5(conn, "SELECT id, username, vacation_days, first_work_day, last_work_day FROM users")


def _rls(conn):
    return conn.execute(text(
        "SELECT c.relrowsecurity, c.relforcerowsecurity, "
        "(SELECT count(*) FROM pg_policies p WHERE p.tablename = c.relname AND p.policyname = 'tenant_isolation') "
        "FROM pg_class c WHERE c.relname = 'vacation_supplements'"
    )).one_or_none()


def _insert(conn, tenant=TENANT, user=USER, days="6.7"):
    conn.execute(text(
        "INSERT INTO vacation_supplements (tenant_id, user_id, year, days, note, updated_by) "
        "VALUES (:t, :u, 2026, :d, 'Mindesturlaub', :a)"
    ), {"t": tenant, "u": user, "d": days, "a": ADMIN})


def test_round_trip_081_keeps_existing_data(scratch):
    url, engine = scratch
    _alembic(url, "upgrade", BASE_REV)
    with engine.begin() as conn:
        _seed(conn)
        before = _snapshot(conn)
        assert _rls(conn) is None
    _alembic(url, "upgrade", HEAD_REV)
    with engine.begin() as conn:
        assert _rls(conn) == (True, True, 1)
        assert _snapshot(conn) == before
    _alembic(url, "downgrade", BASE_REV)
    with engine.begin() as conn:
        assert _rls(conn) is None and _snapshot(conn) == before
    _alembic(url, "upgrade", HEAD_REV)
    with engine.begin() as conn:
        assert _rls(conn) == (True, True, 1) and _snapshot(conn) == before


def test_tenant_isolation_cascade_and_entitlement(scratch):
    url, engine = scratch
    # "head": das ORM (``User``) kennt die Spalten späterer Migrationen (082).
    _alembic(url, "upgrade", "head")
    role = f"pz081_app_{uuid.uuid4().hex[:8]}"
    with engine.begin() as conn:
        _seed(conn)
        _insert(conn)
        conn.execute(text(f'CREATE ROLE "{role}" NOLOGIN NOSUPERUSER NOBYPASSRLS'))
        conn.execute(text(f'GRANT SELECT, INSERT ON vacation_supplements TO "{role}"'))
    try:
        with engine.begin() as conn:
            conn.execute(text(f'SET LOCAL ROLE "{role}"'))
            conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": TENANT})
            assert conn.execute(text("SELECT count(*) FROM vacation_supplements")).scalar() == 1
            conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": OTHER})
            assert conn.execute(text("SELECT count(*) FROM vacation_supplements")).scalar() == 0
            with pytest.raises(Exception):
                with conn.begin_nested():
                    _insert(conn)  # fremder Mandant → WITH CHECK
    finally:
        with engine.begin() as conn:
            conn.execute(text(f'REVOKE ALL ON vacation_supplements FROM "{role}"'))
            conn.execute(text(f'DROP ROLE "{role}"'))

    session = sessionmaker(bind=engine)()
    try:
        user = session.get(User, USER)
        assert cs.vacation_supplement_days(session, user, 2026) == Decimal("6.70")
        assert cs.vacation_entitlement_days(session, user, 2026) == Decimal("20.00")
        assert cs.statutory_vacation_shortfall(session, user, 2026) is None
    finally:
        session.close()

    # Downgrade bricht ab, solange Ergänzungen eingetragen sind.
    env = {**os.environ, "DATABASE_URL_MIGRATIONS": url}
    proc = subprocess.run(
        [sys.executable, "-c", f"from alembic.config import main; main({['downgrade', BASE_REV]!r})"],
        cwd=BACKEND, env=env, capture_output=True, text=True, timeout=900,
    )
    assert proc.returncode != 0 and "Downgrade von 081 abgebrochen" in proc.stdout + proc.stderr

    with engine.begin() as conn:
        conn.execute(text("DELETE FROM users WHERE id = :id"), {"id": ADMIN})
        assert conn.execute(text("SELECT updated_by FROM vacation_supplements")).scalar() is None
        conn.execute(text("DELETE FROM users WHERE id = :id"), {"id": USER})
        assert conn.execute(text("SELECT count(*) FROM vacation_supplements")).scalar() == 0


def test_restore_checks_match_the_migrated_database(scratch):
    """Restore-Prüfungen (Tabellen + Zeilenschutz aus den Migrationen) passen auf
    eine frisch bis 081 migrierte Datenbank. Braucht ``praxiszeit-server.py``
    (Repo-Wurzel gemountet), sonst übersprungen."""
    import importlib.util
    import json
    path = BACKEND.parent / "praxiszeit-server.py"
    if not path.exists():
        pytest.skip("praxiszeit-server.py fehlt (nur Backend gemountet)")
    spec = importlib.util.spec_from_file_location("praxiszeit_server_081", path)
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    url, engine = scratch
    _alembic(url, "upgrade", HEAD_REV)
    versions = BACKEND / "alembic" / "versions"
    tables_expected = srv.expected_db_tables(versions, HEAD_REV)
    rls = srv.expected_db_rls(versions, HEAD_REV)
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
    assert "vacation_supplements" in tables
    assert srv.check_restored_tables(found, tables_expected) == []
    assert srv.check_restored_rls(found["tables"], rls, deparsed, order) == []
