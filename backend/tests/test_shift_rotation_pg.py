"""#607 (Postgres-only): Migration 079 und SQL-Zwilling der Wechselregel.

Wegwerf-Datenbank auf demselben Server (Muster ``test_078_exact_soll_pg.py``),
Alembic als Unterprozess. Geprüft:

* 078 → 079: Bestandspläne behalten NULL (= jede Woche); die CHECK-Regeln
  lehnen unvollständigen Rhythmus, N außerhalb 2–12, Position ≥ N und einen
  Stichtag, der kein Montag ist, ab; down → up ist stabil.
* ``plan_active_filter`` liefert auf PostgreSQL an jedem Tag dieselben Pläne
  wie ``is_plan_active_on`` — auch vor dem Stichtag (``/`` und ``%`` runden in
  SQL Richtung null) und über KW 53/2026 → KW 1/2027.

Eingehängt in ``scripts/local-ci.sh`` Schritt 2 und den PostgreSQL-Schritt von
``.github/workflows/cross-tenant-ci.yml`` (im SQLite-Schritt per ``--ignore``).
"""
import os
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from tests.pg_migration_helpers import alembic as _alembic, scratch_database

ADMIN_URL = os.environ.get("ADMIN_DB_URL") or os.environ.get("DATABASE_URL_MIGRATIONS")
if not ADMIN_URL or not ADMIN_URL.startswith("postgresql"):
    pytest.skip(
        "test_shift_rotation_pg.py braucht PostgreSQL (ADMIN_DB_URL / DATABASE_URL_MIGRATIONS)",
        allow_module_level=True,
    )

from app.models.shift_planning import ShiftPlan  # noqa: E402
from app.services import shift_planning_service as sps  # noqa: E402
from tests.shift_rotation_cases import R_CASES  # noqa: E402

TENANT = "00000000-0000-0000-0000-000000000001"  # legt Migration 027 an
BASE_REV = "078_exact_soll_minutes"
HEAD_REV = "079_shift_plan_rotation"
USER = "07900000-0000-4000-8000-000000000001"
OLD_PLAN = "07900000-0000-4000-8000-000000000002"


@pytest.fixture
def scratch():
    with scratch_database(ADMIN_URL, "pz079") as db:
        yield db


def _seed_user(conn):
    conn.execute(text(
        "INSERT INTO users (id, tenant_id, username, email, password_hash, first_name, last_name, role, "
        "weekly_hours, work_days_per_week, use_daily_schedule, track_hours, vacation_days, is_active) "
        "VALUES (:id, :t, 'planer', 'planer@x.de', 'h', 'P', 'L', 'ADMIN', 40, 5, false, true, 30, true)"
    ), {"id": USER, "t": TENANT})


def _insert_plan(conn, name, n, k, anchor):
    conn.execute(text(
        "INSERT INTO shift_plans (id, tenant_id, name, is_active, created_by, rotation_weeks, "
        "rotation_position, rotation_anchor_date) VALUES (:id, :t, :n, true, :u, :w, :k, :a)"
    ), {"id": str(uuid.uuid4()), "t": TENANT, "n": name, "u": USER, "w": n, "k": k, "a": anchor})


def _rotation_columns(conn):
    return {r[0] for r in conn.execute(text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name = 'shift_plans' AND column_name LIKE 'rotation%'"
    ))}


@pytest.mark.parametrize("n, k, anchor", [
    (2, None, "2026-12-14"),      # unvollständig
    (None, None, "2026-12-14"),   # Stichtag ohne Rhythmus
    (1, 0, "2026-12-14"),         # N < 2
    (13, 0, "2026-12-14"),        # N > 12
    (2, 2, "2026-12-14"),         # Position ≥ N
    (2, -1, "2026-12-14"),
    (2, 0, "2026-12-17"),         # Donnerstag
])
def test_check_constraints_reject(scratch, n, k, anchor):
    url, engine = scratch
    _alembic(url, "upgrade", HEAD_REV)
    with engine.begin() as conn:
        _seed_user(conn)
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            _insert_plan(conn, "kaputt", n, k, anchor)


def test_round_trip_079(scratch):
    url, engine = scratch
    _alembic(url, "upgrade", BASE_REV)
    with engine.begin() as conn:
        _seed_user(conn)
        conn.execute(text(
            "INSERT INTO shift_plans (id, tenant_id, name, is_active, created_by) "
            "VALUES (:id, :t, 'Bestand', true, :u)"
        ), {"id": OLD_PLAN, "t": TENANT, "u": USER})
        assert _rotation_columns(conn) == set()
    _alembic(url, "upgrade", HEAD_REV)
    with engine.begin() as conn:
        assert _rotation_columns(conn) == {"rotation_weeks", "rotation_position", "rotation_anchor_date"}
        row = conn.execute(text(
            "SELECT rotation_weeks, rotation_position, rotation_anchor_date FROM shift_plans WHERE id = :id"
        ), {"id": OLD_PLAN}).one()
        assert tuple(row) == (None, None, None)
        _insert_plan(conn, "Do-Nachmittag A", 2, 0, "2026-12-14")
    _alembic(url, "downgrade", BASE_REV)
    with engine.begin() as conn:
        assert _rotation_columns(conn) == set()
        assert conn.execute(text("SELECT count(*) FROM shift_plans")).scalar() == 2
    _alembic(url, "upgrade", HEAD_REV)
    with engine.begin() as conn:
        assert _rotation_columns(conn) == {"rotation_weeks", "rotation_position", "rotation_anchor_date"}


def test_sql_filter_matches_python_on_postgres(scratch):
    url, engine = scratch
    _alembic(url, "upgrade", HEAD_REV)
    with engine.begin() as conn:
        _seed_user(conn)
    session = sessionmaker(bind=engine)()
    try:
        combos = [(None, None, None)]
        for anchor in (date(2026, 12, 14), date(2026, 3, 2)):
            for n in (2, 3, 5, 12):
                for k in sorted({0, 1, n - 1}):
                    combos.append((anchor, n, k))
        plans = []
        for i, (anchor, n, k) in enumerate(combos):
            for j, (act, frm, until) in enumerate([
                (True, None, None),
                (False, date(2026, 11, 1), date(2027, 1, 31)),
                (False, None, None),
            ]):
                plans.append(ShiftPlan(
                    tenant_id=uuid.UUID(TENANT), name=f"R{i}-{j}", is_active=act,
                    active_from_date=frm, active_until_date=until, created_by=uuid.UUID(USER),
                    rotation_weeks=n, rotation_position=k, rotation_anchor_date=anchor,
                ))
        session.add_all(plans)
        session.commit()
        d = date(2026, 1, 26)
        while d <= date(2027, 2, 28):
            sql_ids = {pid for (pid,) in session.query(ShiftPlan.id).filter(sps.plan_active_filter(d)).all()}
            py_ids = {p.id for p in plans if sps.is_plan_active_on(p, d)}
            assert sql_ids == py_ids, d
            d += timedelta(days=1)
        # Falltabelle zusätzlich als SQL (Stichtag ist dort immer ein Montag)
        for case in R_CASES:
            p = ShiftPlan(tenant_id=uuid.UUID(TENANT), name=f"Fall {case.id}", is_active=True,
                          created_by=uuid.UUID(USER), rotation_weeks=case.weeks,
                          rotation_position=case.position,
                          rotation_anchor_date=date.fromisoformat(case.anchor))
            session.add(p)
            session.flush()
            hit = session.query(ShiftPlan.id).filter(
                ShiftPlan.id == p.id, sps.plan_active_filter(date.fromisoformat(case.day))
            ).first()
            assert (hit is not None) is case.applies, case.id
        session.rollback()
    finally:
        session.close()
