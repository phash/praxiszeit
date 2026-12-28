"""Postgres-only: Migration 083 ``overtime_payouts`` („Stunden auszahlen“).

Wegwerf-Datenbank, Alembic als Unterprozess (Muster ``test_081_…_pg.py``):
Rundreise 082 → 083 → 082 → 083, RLS samt Mandantentrennung als Rolle ohne
Superuser-Recht, Löschregeln (Art. 17), Downgrade-Sperre, Wirkung auf das Konto.
"""
import os
import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from tests.pg_migration_helpers import alembic as _alembic, scratch_database

ADMIN_URL = os.environ.get("ADMIN_DB_URL") or os.environ.get("DATABASE_URL_MIGRATIONS")
if not ADMIN_URL or not ADMIN_URL.startswith("postgresql"):
    pytest.skip("braucht PostgreSQL (ADMIN_DB_URL / DATABASE_URL_MIGRATIONS)", allow_module_level=True)

from app.models import User  # noqa: E402
from app.services import calculation_service as cs  # noqa: E402

TENANT = "00000000-0000-0000-0000-000000000001"
OTHER = "00000000-0000-0000-0000-0000000000f1"
BASE_REV, HEAD_REV = "082_user_last_seen_notice", "083_overtime_payouts"
USER = "08300000-0000-4000-8000-000000000001"
ADMIN = "08300000-0000-4000-8000-000000000002"


@pytest.fixture
def scratch():
    with scratch_database(ADMIN_URL, "pz083") as db:
        yield db


def _seed(conn):
    conn.execute(text("INSERT INTO tenants (id, name, slug) VALUES (:id, 'Zweite Praxis', 'zweite')"), {"id": OTHER})
    for uid, name in ((USER, "petra"), (ADMIN, "chef")):
        conn.execute(text(
            "INSERT INTO users (id, tenant_id, username, email, password_hash, first_name, last_name, role, "
            "weekly_hours, work_days_per_week, use_daily_schedule, track_hours, vacation_days, is_active) "
            "VALUES (:id, :t, :n, :n || '@example.invalid', 'h', 'Petra', 'Schulz', 'EMPLOYEE', 40, 5, "
            "false, true, 20, true)"), {"id": uid, "t": TENANT, "n": name})


def _insert(conn, tenant=TENANT, month=11, minutes=725):
    conn.execute(text(
        "INSERT INTO overtime_payouts (tenant_id, user_id, year, month, minutes, booked_on, reason, updated_by) "
        "VALUES (:t, :u, 2026, :m, :min, '2026-11-30', 'overtime', :a)"),
        {"t": tenant, "u": USER, "m": month, "min": minutes, "a": ADMIN})


def _rls(conn):
    return conn.execute(text(
        "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = 'overtime_payouts'")).one_or_none()


def test_round_trip_and_downgrade_lock(scratch):
    url, engine = scratch
    _alembic(url, "upgrade", BASE_REV)
    with engine.begin() as conn:
        _seed(conn)
        assert _rls(conn) is None
    _alembic(url, "upgrade", HEAD_REV)
    with engine.begin() as conn:
        assert _rls(conn) == (True, True)
        _insert(conn)
    with pytest.raises(Exception):
        _alembic(url, "downgrade", BASE_REV)
    with engine.begin() as conn:
        assert conn.execute(text("SELECT count(*) FROM overtime_payouts")).scalar() == 1
        conn.execute(text("DELETE FROM overtime_payouts"))
    _alembic(url, "downgrade", BASE_REV)
    with engine.begin() as conn:
        assert _rls(conn) is None
    _alembic(url, "upgrade", HEAD_REV)
    with engine.begin() as conn:
        assert _rls(conn) == (True, True)
        assert conn.execute(text("SELECT count(*) FROM users")).scalar() == 2


def test_isolation_cascade_and_account(scratch):
    url, engine = scratch
    _alembic(url, "upgrade", "head")
    role = f"pz083_app_{uuid.uuid4().hex[:8]}"
    with engine.begin() as conn:
        _seed(conn)
        _insert(conn)
        conn.execute(text("INSERT INTO year_carryovers (id, tenant_id, user_id, year, overtime_hours, vacation_days) "
                          "VALUES (gen_random_uuid(), :t, :u, 2026, 0, 0)"), {"t": TENANT, "u": USER})
        conn.execute(text(f'CREATE ROLE "{role}" NOLOGIN NOSUPERUSER NOBYPASSRLS'))
        conn.execute(text(f'GRANT SELECT, INSERT ON overtime_payouts TO "{role}"'))
    try:
        with engine.begin() as conn:
            conn.execute(text(f'SET LOCAL ROLE "{role}"'))
            for tenant, seen in ((TENANT, 1), (OTHER, 0)):
                conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant})
                assert conn.execute(text("SELECT count(*) FROM overtime_payouts")).scalar() == seen
            with pytest.raises(Exception):
                with conn.begin_nested():
                    _insert(conn, month=10)  # Kontext OTHER, Zeile TENANT
    finally:
        with engine.begin() as conn:
            conn.execute(text(f'DROP OWNED BY "{role}"'))
            conn.execute(text(f'DROP ROLE "{role}"'))

    db = sessionmaker(bind=engine, autoflush=False)()
    try:
        user = db.get(User, uuid.UUID(USER))
        paid = Decimal(725) / 60
        nov = cs.get_monthly_balance(db, user, 2026, 11)
        diff = cs.get_overtime_account(db, user, 2026, 11) - cs.get_overtime_account(db, user, 2026, 10)
        assert abs(diff - (nov - paid)) <= Decimal("0.02")
        assert cs.payout_hours(db, user, 2026, 11, date(2026, 11, 29)) == 0
        assert cs.payout_hours(db, user, 2026) == paid
    finally:
        db.close()

    with engine.begin() as conn:
        conn.execute(text("DELETE FROM users WHERE id = :a"), {"a": ADMIN})
        assert conn.execute(text("SELECT updated_by FROM overtime_payouts")).scalar_one() is None
        conn.execute(text("DELETE FROM year_carryovers"))
        conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": USER})
        assert conn.execute(text("SELECT count(*) FROM overtime_payouts")).scalar() == 0
