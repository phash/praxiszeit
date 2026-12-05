"""#592 (Postgres-only): Migration 078 — Soll aus Blöcken minutengenau.

Wegwerf-Datenbank auf demselben Server (Muster ``test_077_legacy_half_day_pg.py``),
Alembic als Unterprozess. Geprüft: Spaltentypen ``Numeric(8,6)`` nach Upgrade
und ``Numeric(4,2)`` nach Downgrade; Blockzeilen (Verlauf + User-Zeile) werden
aus ihren Blöcken neu gerechnet (4,08 → 4,083333), Altfenster (``pause_minutes``
NULL) und Zeilen ohne Blöcke bleiben; Abwesenheiten, die genau dem alten
Tagessoll (bzw. der Hälfte) entsprachen, werden nachgezogen — auch im
gleichmäßigen Modus (20 h / 3 Tage: 6,67 → 6,666667) —, ``OVERTIME``,
abweichende Werte und ``raw_hours`` nie. Down → up ist stabil.

Eingehängt in ``scripts/local-ci.sh`` Schritt 2 und den PostgreSQL-Schritt von
``.github/workflows/cross-tenant-ci.yml`` (im SQLite-Schritt per ``--ignore``).
"""
import json
import os
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import text
from tests.pg_migration_helpers import alembic as _alembic, scratch_database

ADMIN_URL = os.environ.get("ADMIN_DB_URL") or os.environ.get("DATABASE_URL_MIGRATIONS")
if not ADMIN_URL or not ADMIN_URL.startswith("postgresql"):
    pytest.skip(
        "test_078_exact_soll_pg.py braucht PostgreSQL (ADMIN_DB_URL / DATABASE_URL_MIGRATIONS)",
        allow_module_level=True,
    )

TENANT = "00000000-0000-0000-0000-000000000001"  # legt Migration 027 an
BASE_REV = "077_legacy_half_day"
HEAD_REV = "078_exact_soll_minutes"
DAYS = ("hours_monday", "hours_tuesday", "hours_wednesday", "hours_thursday", "hours_friday")


def _uid(n: int) -> str:
    return str(uuid.UUID(int=0x7878_0000_0000_4000_8000_0000_0000_0000 + n))


BLOCK, LEGACY, MANUAL, EVEN3 = _uid(1), _uid(2), _uid(3), _uid(4)
WH_BLOCK, WH_LEGACY, WH_MANUAL, WH_BLOCK_OLD = _uid(11), _uid(12), _uid(13), _uid(14)

WEEK_0805 = [{"blocks": [{"start": "08:00", "end": "12:05"}], "pause_minutes": 0} for _ in range(5)]
LEGACY_WEEK = [{"blocks": [{"start": "07:37", "end": "15:42"}], "pause_minutes": None} for _ in range(5)]

# (Schlüssel, Person, Datum, Typ, Stunden, raw_hours, half_day, erwartet nach 078)
# 2026-06-01 = Montag (Blockzeile ab 2026-01-01).
ABSENCES = [
    ("krank_block", BLOCK, "2026-06-01", "SICK", "4.08", "4.08", False, Decimal("4.083333")),
    ("urlaub_halb", BLOCK, "2026-06-02", "VACATION", "2.04", "2.04", True, Decimal("2.041666")),  # HALF_EVEN wie round(x / 2, 6)
    ("ueberstunden", BLOCK, "2026-06-03", "OVERTIME", "4.08", None, False, Decimal("4.08")),
    ("abweichend", BLOCK, "2026-06-04", "SICK", "3.00", None, False, Decimal("3.00")),
    ("vor_blockzeile", BLOCK, "2025-12-01", "SICK", "6.00", None, False, Decimal("6.00")),
    ("heiligabend", BLOCK, "2026-12-24", "VACATION", "4.08", None, False, Decimal("4.08")),
    ("altfenster", LEGACY, "2026-06-01", "SICK", "8.00", None, False, Decimal("8.00")),
    ("handwert", MANUAL, "2026-06-01", "SICK", "4.08", None, False, Decimal("4.08")),
    ("gleichmaessig", EVEN3, "2026-06-01", "SICK", "6.67", "6.67", False, Decimal("6.666667")),
    # Review: Buchungspfade rundeten round(6.67 / 2, 2) = 3,33 (binär abwärts)
    ("gleichmaessig_halb", EVEN3, "2026-06-02", "VACATION", "3.33", None, True, Decimal("3.333334")),
]
ABS = {key: _uid(100 + i) for i, (key, *_r) in enumerate(ABSENCES)}


def _user(conn, uid, name, *, weekly, days=None, work_days=5, blocks=None):
    daily = days is not None
    params = {"id": uid, "t": TENANT, "n": name, "e": f"{name}@x.de", "w": weekly, "wd": work_days,
              "daily": daily, "b": json.dumps(blocks) if blocks is not None else None}
    params.update({c: (days[i] if daily else None) for i, c in enumerate(DAYS)})
    conn.execute(text(
        "INSERT INTO users (id, tenant_id, username, email, password_hash, first_name, last_name, role, "
        "weekly_hours, work_days_per_week, use_daily_schedule, hours_monday, hours_tuesday, hours_wednesday, "
        "hours_thursday, hours_friday, work_blocks, track_hours, vacation_days, is_active) VALUES "
        "(:id, :t, :n, :e, 'h', :n, 'T', 'EMPLOYEE', :w, :wd, :daily, :hours_monday, :hours_tuesday, "
        ":hours_wednesday, :hours_thursday, :hours_friday, CAST(:b AS JSON), true, 30, true)"
    ), params)


def _change(conn, cid, uid, eff, *, weekly, days, blocks):
    params = {"id": cid, "t": TENANT, "u": uid, "d": eff, "w": weekly,
              "b": json.dumps(blocks) if blocks is not None else None}
    params.update(dict(zip(DAYS, days)))
    conn.execute(text(
        "INSERT INTO working_hours_changes (id, tenant_id, user_id, effective_from, weekly_hours, "
        "use_daily_schedule, hours_monday, hours_tuesday, hours_wednesday, hours_thursday, hours_friday, "
        "work_days_per_week, blocks, vacation_days, track_hours, milog_working_time_account, "
        "use_fixed_monthly_target, note) VALUES (:id, :t, :u, :d, :w, true, :hours_monday, :hours_tuesday, "
        ":hours_wednesday, :hours_thursday, :hours_friday, 5, CAST(:b AS JSON), 30, true, false, false, 'x')"
    ), params)


def _seed(conn):
    _user(conn, BLOCK, "block", weekly=20.40, days=[4.08] * 5, blocks=WEEK_0805)
    _user(conn, LEGACY, "altfenster", weekly=40, days=[8] * 5, blocks=LEGACY_WEEK)
    _user(conn, MANUAL, "hand", weekly=20.40, days=[4.08] * 5)
    _user(conn, EVEN3, "drei_tage", weekly=20, work_days=3)
    _change(conn, WH_BLOCK_OLD, BLOCK, "2025-01-01", weekly=30, days=[6] * 5, blocks=None)
    _change(conn, WH_BLOCK, BLOCK, "2026-01-01", weekly=20.40, days=[4.08] * 5, blocks=WEEK_0805)
    _change(conn, WH_LEGACY, LEGACY, "2026-01-01", weekly=40, days=[8] * 5, blocks=LEGACY_WEEK)
    _change(conn, WH_MANUAL, MANUAL, "2026-01-01", weekly=20.40, days=[4.08] * 5, blocks=None)
    for key, uid, day, typ, hours, raw, half, _exp in ABSENCES:
        conn.execute(text(
            "INSERT INTO absences (id, tenant_id, user_id, date, type, hours, raw_hours, half_day, note) "
            "VALUES (:id, :t, :u, :d, :typ, :h, :raw, :hd, :n)"
        ), {"id": ABS[key], "t": TENANT, "u": uid, "d": day, "typ": typ, "h": hours, "raw": raw,
            "hd": half, "n": key})


def _types(conn) -> dict:
    return {(t, c): (p, s) for t, c, p, s in conn.execute(text(
        "SELECT table_name, column_name, numeric_precision, numeric_scale FROM information_schema.columns "
        "WHERE table_schema = 'public' AND ((table_name IN ('users', 'working_hours_changes') AND "
        "(column_name = 'weekly_hours' OR column_name LIKE 'hours\\_%')) OR "
        "(table_name = 'absences' AND column_name IN ('hours', 'raw_hours')))"
    )).all()}


def _change_row(conn, cid) -> tuple:
    return tuple(conn.execute(text(
        f"SELECT weekly_hours, {', '.join(DAYS)} FROM working_hours_changes WHERE id = :id"), {"id": cid}).one())


def _user_row(conn, uid) -> tuple:
    return tuple(conn.execute(text(
        f"SELECT weekly_hours, {', '.join(DAYS)} FROM users WHERE id = :id"), {"id": uid}).one())


def _absences(conn) -> dict:
    return {n: (h, r) for n, h, r in conn.execute(text("SELECT note, hours, raw_hours FROM absences")).all()}


@pytest.fixture
def scratch():
    with scratch_database(ADMIN_URL, "pz078") as db:
        yield db


def test_round_trip_078_and_recompute(scratch):
    url, engine = scratch
    _alembic(url, "upgrade", BASE_REV)
    with engine.begin() as conn:
        _seed(conn)

    out = _alembic(url, "upgrade", HEAD_REV)
    assert "078: Soll aus Blöcken minutengenau: 1 Verlaufszeilen, 1 Personen, 4 Abwesenheiten" in out

    exact = Decimal("4.083333")
    with engine.connect() as conn:
        types = _types(conn)
        assert len(types) == 6 + 6 + 2
        assert set(types.values()) == {(8, 6)}
        assert _change_row(conn, WH_BLOCK) == (exact * 5,) + (exact,) * 5
        assert _user_row(conn, BLOCK) == (exact * 5,) + (exact,) * 5
        assert _change_row(conn, WH_BLOCK_OLD) == (Decimal(30),) + (Decimal(6),) * 5
        assert _change_row(conn, WH_LEGACY) == (Decimal(40),) + (Decimal(8),) * 5
        assert _change_row(conn, WH_MANUAL) == (Decimal("20.40"),) + (Decimal("4.08"),) * 5
        assert _user_row(conn, LEGACY) == (Decimal(40),) + (Decimal(8),) * 5
        assert _user_row(conn, MANUAL) == (Decimal("20.40"),) + (Decimal("4.08"),) * 5
        absences = _absences(conn)
        for key, *_r, half, expected in ABSENCES:
            assert absences[key][0] == expected, key
        assert absences["krank_block"][1] == Decimal("4.08")    # raw_hours bleibt
        assert absences["gleichmaessig"][1] == Decimal("6.67")

    _alembic(url, "downgrade", BASE_REV)
    with engine.connect() as conn:
        assert set(_types(conn).values()) == {(4, 2)}
        assert _change_row(conn, WH_BLOCK) == (Decimal("20.40"),) + (Decimal("4.08"),) * 5
        assert _user_row(conn, BLOCK) == (Decimal("20.40"),) + (Decimal("4.08"),) * 5
        assert _absences(conn)["krank_block"][0] == Decimal("4.08")
        assert _absences(conn)["gleichmaessig"][0] == Decimal("6.67")

    _alembic(url, "upgrade", HEAD_REV)
    with engine.connect() as conn:
        assert set(_types(conn).values()) == {(8, 6)}
        assert _change_row(conn, WH_BLOCK) == (exact * 5,) + (exact,) * 5
        assert _absences(conn)["krank_block"][0] == exact
        assert _absences(conn)["gleichmaessig"][0] == Decimal("6.666667")
