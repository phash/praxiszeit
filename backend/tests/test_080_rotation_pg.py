"""#613 (Postgres-only): Migration 080 ``working_hours_changes.rotation``.

Wegwerf-Datenbank auf demselben Server (Muster ``test_shift_rotation_pg.py``),
Alembic als Unterprozess. Geprüft:

* 079 → 080 → 079 → 080: Bestandszeilen behalten NULL (= kein Wechsel); der
  Spaltentyp ist JSONB; ein gespeicherter Wechsel liest sich als JSON zurück
  und löst über ``get_schedule_for_date`` die Zykluswoche auf.
* Downgrade bricht ab, solange eine Zeile einen Wechsel trägt (kein stiller
  Datenverlust am Soll).

Eingehängt in ``scripts/local-ci.sh`` Schritt 2 und den PostgreSQL-Schritt von
``.github/workflows/cross-tenant-ci.yml`` (im SQLite-Schritt per ``--ignore``).
"""
import json
import os
import subprocess
import sys
from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from tests.pg_migration_helpers import BACKEND, alembic as _alembic, scratch_database

ADMIN_URL = os.environ.get("ADMIN_DB_URL") or os.environ.get("DATABASE_URL_MIGRATIONS")
if not ADMIN_URL or not ADMIN_URL.startswith("postgresql"):
    pytest.skip(
        "test_080_rotation_pg.py braucht PostgreSQL (ADMIN_DB_URL / DATABASE_URL_MIGRATIONS)",
        allow_module_level=True,
    )

from app.models import User, WorkingHoursChange  # noqa: E402
from app.services import calculation_service as cs  # noqa: E402

TENANT = "00000000-0000-0000-0000-000000000001"  # legt Migration 027 an
BASE_REV = "079_shift_plan_rotation"
HEAD_REV = "080_wh_change_rotation"
USER = "08000000-0000-4000-8000-000000000001"
ROW = "08000000-0000-4000-8000-000000000002"
ROTATION = {"anchor": "2026-12-14", "weeks": [{"hours": [5.0, 0, 0, 0, 0], "blocks": None},
                                             {"hours": [9.75, 0, 0, 0, 0], "blocks": None}]}


@pytest.fixture
def scratch():
    with scratch_database(ADMIN_URL, "pz080") as db:
        yield db


def _seed(conn):
    conn.execute(text(
        "INSERT INTO users (id, tenant_id, username, email, password_hash, first_name, last_name, role, "
        "weekly_hours, work_days_per_week, use_daily_schedule, track_hours, vacation_days, is_active) "
        "VALUES (:id, :t, 'petra', 'petra@x.de', 'h', 'Petra', 'Schulz', 'EMPLOYEE', 40, 5, false, true, 30, true)"
    ), {"id": USER, "t": TENANT})
    conn.execute(text(
        "INSERT INTO working_hours_changes (id, tenant_id, user_id, effective_from, weekly_hours, "
        "use_daily_schedule, work_days_per_week, vacation_days, track_hours, milog_working_time_account, "
        "use_fixed_monthly_target) VALUES (:id, :t, :u, '2026-01-01', 40, false, 5, 30, true, false, false)"
    ), {"id": ROW, "t": TENANT, "u": USER})


def _column_type(conn):
    return conn.execute(text(
        "SELECT data_type FROM information_schema.columns "
        "WHERE table_name = 'working_hours_changes' AND column_name = 'rotation'"
    )).scalar()


def test_round_trip_080(scratch):
    url, engine = scratch
    _alembic(url, "upgrade", BASE_REV)
    with engine.begin() as conn:
        _seed(conn)
        assert _column_type(conn) is None
    _alembic(url, "upgrade", HEAD_REV)
    with engine.begin() as conn:
        assert _column_type(conn) == "jsonb"
        assert conn.execute(text("SELECT rotation IS NULL FROM working_hours_changes WHERE id = :id"),
                            {"id": ROW}).scalar() is True
    _alembic(url, "downgrade", BASE_REV)
    with engine.begin() as conn:
        assert _column_type(conn) is None
        assert conn.execute(text("SELECT count(*) FROM working_hours_changes")).scalar() == 1
    _alembic(url, "upgrade", HEAD_REV)
    with engine.begin() as conn:
        assert _column_type(conn) == "jsonb"


def test_rotation_resolves_on_postgres_and_blocks_downgrade(scratch):
    url, engine = scratch
    # "head": das ORM (``User``) kennt die Spalten späterer Migrationen (082).
    _alembic(url, "upgrade", "head")
    with engine.begin() as conn:
        _seed(conn)
        conn.execute(text(
            "INSERT INTO working_hours_changes (id, tenant_id, user_id, effective_from, weekly_hours, "
            "use_daily_schedule, hours_monday, hours_tuesday, hours_wednesday, hours_thursday, hours_friday, "
            "work_days_per_week, vacation_days, track_hours, milog_working_time_account, use_fixed_monthly_target, "
            "rotation) VALUES (gen_random_uuid(), :t, :u, '2026-12-14', 7.375, true, 7.375, 0, 0, 0, 0, 1, 30, "
            "true, false, false, CAST(:r AS jsonb))"
        ), {"t": TENANT, "u": USER, "r": json.dumps(ROTATION)})
    session = sessionmaker(bind=engine)()
    try:
        user = session.get(User, USER)
        s1 = cs.get_schedule_for_date(session, user, date(2026, 12, 14))
        s2 = cs.get_schedule_for_date(session, user, date(2026, 12, 21))
        assert s1.rotation.week == 0 and s2.rotation.week == 1
        assert cs.get_daily_target_for_date(user, date(2026, 12, 21), s2) == cs.Decimal("9.75")
        row = session.query(WorkingHoursChange).filter(WorkingHoursChange.rotation.isnot(None)).one()
        assert row.rotation["weeks"][1]["hours"][0] == 9.75
    finally:
        session.close()
    env = {**os.environ, "DATABASE_URL_MIGRATIONS": url}
    proc = subprocess.run(
        [sys.executable, "-c", f"from alembic.config import main; main({['downgrade', BASE_REV]!r})"],
        cwd=BACKEND, env=env, capture_output=True, text=True, timeout=900,
    )
    assert proc.returncode != 0
    assert "Downgrade von 080 abgebrochen" in proc.stdout + proc.stderr
    with engine.begin() as conn:
        assert _column_type(conn) == "jsonb"
