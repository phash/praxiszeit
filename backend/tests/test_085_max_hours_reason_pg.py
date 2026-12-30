"""Postgres-only: Migration 085 — Begründung für mehr als 10 Stunden.

Wegwerf-Datenbank, Alembic als Unterprozess (Muster ``test_084_…_pg.py``):
Rundreise 084 → 085 → 084 → 085 mit Bestand, Downgrade-Sperre bei erfassten
Begründungen, danach ein Antrag über 10 Stunden mit Genehmigung auf PG.
"""
import os
import uuid
from datetime import date, time

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from tests.pg_migration_helpers import alembic as _alembic, md5, scratch_database

ADMIN_URL = os.environ.get("ADMIN_DB_URL") or os.environ.get("DATABASE_URL_MIGRATIONS")
if not ADMIN_URL or not ADMIN_URL.startswith("postgresql"):
    pytest.skip("braucht PostgreSQL (ADMIN_DB_URL / DATABASE_URL_MIGRATIONS)", allow_module_level=True)

from app.models import TimeEntry, User  # noqa: E402
from app.routers import admin_change_requests, change_requests  # noqa: E402
from app.schemas.change_request import ChangeRequestCreate, ChangeRequestReview  # noqa: E402
from tests.wh_change_helpers import freeze  # noqa: E402

TENANT = "00000000-0000-0000-0000-000000000001"
BASE_REV, HEAD_REV = "084_vacation_taken_before", "085_max_hours_reason"
USER = "08500000-0000-4000-8000-000000000001"
ADMIN = "08500000-0000-4000-8000-000000000002"
REASON = "Notfall kurz vor Feierabend"
OLD_ENTRIES = "SELECT id, tenant_id, user_id, date, start_time, end_time, break_minutes, note, break_waiver_reason FROM time_entries"
OLD_REQUESTS = "SELECT id, tenant_id, user_id, status, reason, proposed_date, break_waiver_reason FROM change_requests"


@pytest.fixture
def scratch():
    with scratch_database(ADMIN_URL, "pz085") as db:
        yield db


def _seed(conn):
    for uid, name, role in ((USER, "petra", "EMPLOYEE"), (ADMIN, "chef", "ADMIN")):
        conn.execute(text(
            "INSERT INTO users (id, tenant_id, username, email, password_hash, first_name, last_name, role, "
            "weekly_hours, work_days_per_week, use_daily_schedule, track_hours, vacation_days, is_active, created_at) "
            "VALUES (:id, :t, :n, :n || '@example.invalid', 'h', 'Petra', 'Schulz', :r, 40, 5, "
            "false, true, 30, true, '2026-01-02')"), {"id": uid, "t": TENANT, "n": name, "r": role})


def _rows(conn):
    conn.execute(text(
        "INSERT INTO time_entries (id, tenant_id, user_id, date, start_time, end_time, break_minutes, note) "
        "VALUES (:id, :t, :u, '2026-12-01', '07:00', '18:45', 45, 'Bestand')"),
        {"id": str(uuid.uuid4()), "t": TENANT, "u": USER})
    conn.execute(text(
        "INSERT INTO change_requests (id, tenant_id, user_id, request_type, status, reason, proposed_date) "
        "VALUES (:id, :t, :u, 'create', 'pending', 'Bestand', '2026-12-01')"),
        {"id": str(uuid.uuid4()), "t": TENANT, "u": USER})


def _columns(conn):
    return conn.execute(text(
        "SELECT table_name, column_name, data_type, is_nullable FROM information_schema.columns "
        "WHERE column_name LIKE '%max_hours_exception_reason' ORDER BY table_name")).all()


COLUMNS = [("change_requests", "proposed_max_hours_exception_reason", "text", "YES"),
           ("time_entries", "max_hours_exception_reason", "text", "YES")]


def test_round_trip_and_downgrade_lock(scratch):
    url, engine = scratch
    _alembic(url, "upgrade", BASE_REV)
    with engine.begin() as conn:
        _seed(conn)
        _rows(conn)
        before = md5(conn, OLD_ENTRIES), md5(conn, OLD_REQUESTS)
    _alembic(url, "upgrade", HEAD_REV)
    for table, column, _type, _null in COLUMNS:
        with engine.begin() as conn:
            assert _columns(conn) == COLUMNS
            assert (md5(conn, OLD_ENTRIES), md5(conn, OLD_REQUESTS)) == before
            conn.execute(text(f"UPDATE {table} SET {column} = :r"), {"r": REASON})
        with pytest.raises(AssertionError, match="mehr als 10 Stunden"):
            _alembic(url, "downgrade", BASE_REV)
        with engine.begin() as conn:
            conn.execute(text(f"UPDATE {table} SET {column} = NULL"))
    _alembic(url, "downgrade", BASE_REV)
    with engine.begin() as conn:
        assert _columns(conn) == []
        assert (md5(conn, OLD_ENTRIES), md5(conn, OLD_REQUESTS)) == before
    _alembic(url, "upgrade", HEAD_REV)
    with engine.begin() as conn:
        assert _columns(conn) == COLUMNS


def test_request_and_approval_on_postgres(scratch, monkeypatch):
    url, engine = scratch
    _alembic(url, "upgrade", "head")
    freeze(monkeypatch, date(2026, 12, 3))
    with engine.begin() as conn:
        _seed(conn)
    db = sessionmaker(bind=engine, autoflush=False)()
    body = dict(request_type="create", proposed_date=date(2026, 12, 1), proposed_start_time=time(7),
                proposed_end_time=time(18, 45), proposed_break_minutes=45, reason="Nachtrag")
    try:
        user, admin = db.get(User, uuid.UUID(USER)), db.get(User, uuid.UUID(ADMIN))
        with pytest.raises(HTTPException) as exc:
            change_requests.build_change_request(db, ChangeRequestCreate(**body), user)
        assert exc.value.status_code == 422
        db.rollback()
        cr = change_requests.build_change_request(
            db, ChangeRequestCreate(**body, proposed_max_hours_exception_reason=REASON), user).cr
        db.add(cr)
        db.commit()
        admin_change_requests.review_change_request(
            request_id=str(cr.id), review=ChangeRequestReview(action="approve"), db=db, current_user=admin)
        assert db.query(TimeEntry).one().max_hours_exception_reason == REASON
        assert db.execute(text("SELECT source FROM time_entry_audit_logs")).scalars().all() == ["max_hours_exception"]
    finally:
        db.close()
