"""Postgres-only: Migration 084 ``vacation_supplements.taken_before_days`` („Urlaub vor dem Start“, #627).

Wegwerf-Datenbank, Alembic als Unterprozess (Muster ``test_083_…_pg.py``):
Rundreise 083 → 084 → 083 → 084 mit Bestand, Downgrade-Sperre bei eingetragenen
Tagen, danach Fragen, Speichern (Jahres- und Ankersperren) und Konto auf PG.
"""
import os
import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from tests.pg_migration_helpers import alembic as _alembic, md5, scratch_database

ADMIN_URL = os.environ.get("ADMIN_DB_URL") or os.environ.get("DATABASE_URL_MIGRATIONS")
if not ADMIN_URL or not ADMIN_URL.startswith("postgresql"):
    pytest.skip("braucht PostgreSQL (ADMIN_DB_URL / DATABASE_URL_MIGRATIONS)", allow_module_level=True)

from app.models import User  # noqa: E402
from app.routers import admin_vacation_start  # noqa: E402
from app.schemas.vacation_start import VacationStartSet  # noqa: E402
from app.services import calculation_service as cs  # noqa: E402
from tests.wh_change_helpers import freeze  # noqa: E402

TENANT = "00000000-0000-0000-0000-000000000001"
BASE_REV, HEAD_REV = "083_overtime_payouts", "084_vacation_taken_before"
USER = "08400000-0000-4000-8000-000000000001"
ADMIN = "08400000-0000-4000-8000-000000000002"
OLD_COLUMNS = "SELECT id, tenant_id, user_id, year, days, note, created_at, updated_at, updated_by FROM vacation_supplements"


@pytest.fixture
def scratch():
    with scratch_database(ADMIN_URL, "pz084") as db:
        yield db


def _seed(conn):
    for uid, name, role, created in ((USER, "petra", "EMPLOYEE", "2026-06-01"), (ADMIN, "chef", "ADMIN", "2026-01-02")):
        conn.execute(text(
            "INSERT INTO users (id, tenant_id, username, email, password_hash, first_name, last_name, role, "
            "weekly_hours, work_days_per_week, use_daily_schedule, track_hours, vacation_days, is_active, created_at) "
            "VALUES (:id, :t, :n, :n || '@example.invalid', 'h', 'Petra', 'Schulz', :r, 40, 5, "
            "false, true, 30, true, :c)"), {"id": uid, "t": TENANT, "n": name, "r": role, "c": created})


def _supplement(conn, year=2026, days=2):
    conn.execute(text(
        "INSERT INTO vacation_supplements (tenant_id, user_id, year, days, note) VALUES (:t, :u, :y, :d, 'x')"),
        {"t": TENANT, "u": USER, "y": year, "d": days})


def _column(conn):
    return conn.execute(text(
        "SELECT data_type, numeric_precision, numeric_scale, is_nullable FROM information_schema.columns "
        "WHERE table_name = 'vacation_supplements' AND column_name = 'taken_before_days'")).one_or_none()


def test_round_trip_and_downgrade_lock(scratch):
    url, engine = scratch
    _alembic(url, "upgrade", BASE_REV)
    with engine.begin() as conn:
        _seed(conn)
        _supplement(conn)
        before = md5(conn, OLD_COLUMNS)
    _alembic(url, "upgrade", HEAD_REV)
    with engine.begin() as conn:
        assert _column(conn) == ("numeric", 5, 2, "YES")
        assert md5(conn, OLD_COLUMNS) == before
        assert conn.execute(text("SELECT taken_before_days FROM vacation_supplements")).scalar_one() is None
        conn.execute(text("UPDATE vacation_supplements SET taken_before_days = 12.5"))
    with pytest.raises(AssertionError, match="Urlaub vor dem Start"):
        _alembic(url, "downgrade", BASE_REV)
    with engine.begin() as conn:
        # geprüfte 0 sperrt nicht; eine Zeile, die nur sie trägt, fällt weg
        conn.execute(text("UPDATE vacation_supplements SET taken_before_days = 0"))
        _supplement(conn, year=2025, days=0)
        conn.execute(text("UPDATE vacation_supplements SET taken_before_days = 0 WHERE year = 2025"))
    _alembic(url, "downgrade", BASE_REV)
    with engine.begin() as conn:
        assert _column(conn) is None
        assert md5(conn, OLD_COLUMNS) == before
    _alembic(url, "upgrade", HEAD_REV)
    with engine.begin() as conn:
        assert _column(conn) == ("numeric", 5, 2, "YES")
        assert md5(conn, OLD_COLUMNS) == before


def test_question_save_and_account_on_postgres(scratch, monkeypatch):
    url, engine = scratch
    _alembic(url, "upgrade", "head")
    freeze(monkeypatch, date(2026, 12, 20))
    with engine.begin() as conn:
        _seed(conn)
    db = sessionmaker(bind=engine, autoflush=False)()
    try:
        admin = db.get(User, uuid.UUID(ADMIN))
        status = admin_vacation_start.vacation_start_status(db=db, current_user=admin)
        assert [(y.year, y.open_count, y.closed) for y in status.years] == [(2026, 1, False)]
        body = VacationStartSet(items=[{"user_id": USER, "taken_before_days": 12.5}])
        result = admin_vacation_start.set_vacation_start(year=2026, data=body, db=db, current_user=admin)
        assert result["open_count"] == 0 and result["warning"] is None
        account = cs.get_vacation_account(db, db.get(User, uuid.UUID(USER)), 2026)
        assert (account["taken_before_days"], account["remaining_days"]) == (12.5, 17.5)
        assert db.execute(text("SELECT taken_before_days FROM vacation_supplements")).scalar_one() == Decimal("12.50")
        assert admin_vacation_start.vacation_start_status(db=db, current_user=admin).years == []
    finally:
        db.close()
