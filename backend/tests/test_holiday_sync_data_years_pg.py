"""R1-B1-01 (Postgres-only): Feiertage für Jahre mit Datenbestand auf echtem PG.

Auf PostgreSQL gilt ``uq_tenant_holiday_date`` (Migration 027). Ohne ``flush`` vor
der Lückenprüfung sähe ``sync_current_and_next_year`` (autoflush aus) die gerade
in ``resync_state`` angelegten Zeilen nicht und legte sie ein zweites Mal an —
SQLite merkt das nicht, PostgreSQL bricht den Bundesland-Wechsel mit
IntegrityError ab. Wegwerf-Datenbank, Alembic auf ``head``, dann Start-Lauf,
Bundesland-Wechsel und erneuter Start-Lauf.

Eingehängt in ``scripts/local-ci.sh`` Schritt 2 und den PostgreSQL-Schritt von
``.github/workflows/cross-tenant-ci.yml`` (im SQLite-Schritt per ``--ignore``).
"""
import os
import uuid
from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from tests.pg_migration_helpers import alembic as _alembic, scratch_database

ADMIN_URL = os.environ.get("ADMIN_DB_URL") or os.environ.get("DATABASE_URL_MIGRATIONS")
if not ADMIN_URL or not ADMIN_URL.startswith("postgresql"):
    pytest.skip(
        "test_holiday_sync_data_years_pg.py braucht PostgreSQL (ADMIN_DB_URL / DATABASE_URL_MIGRATIONS)",
        allow_module_level=True,
    )

from app.services import holiday_service  # noqa: E402
from tests.wh_change_helpers import freeze  # noqa: E402

TENANT = uuid.UUID("00000000-0000-0000-0000-000000000001")  # legt Migration 027 an


@pytest.fixture
def scratch():
    with scratch_database(ADMIN_URL, "pzhol") as db:
        yield db


def _counts(conn):
    return dict(conn.execute(text(
        "SELECT year, count(*) FROM public_holidays WHERE tenant_id = :t AND source = 'workalendar' "
        "GROUP BY year ORDER BY year"), {"t": str(TENANT)}).all())


def test_startup_and_state_change_fill_data_years_once(scratch, monkeypatch):
    url, engine = scratch
    _alembic(url, "upgrade", "head")
    freeze(monkeypatch, date(2027, 1, 12))
    holiday_service.invalidate_holiday_cache()
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO users (id, tenant_id, username, email, password_hash, first_name, last_name, role, "
            "weekly_hours, work_days_per_week, use_daily_schedule, track_hours, vacation_days, is_active, "
            "first_work_day) VALUES (:id, :t, 'hwinter', 'hwinter@example.invalid', 'h', 'Hanna', 'Winter', "
            "'EMPLOYEE', 40, 5, false, true, 30, true, '2025-07-01')"
        ), {"id": str(uuid.uuid4()), "t": str(TENANT)})
        conn.execute(text("DELETE FROM public_holidays WHERE tenant_id = :t"), {"t": str(TENANT)})

    session = sessionmaker(bind=engine, autoflush=False)()
    try:
        res = holiday_service.sync_current_and_next_year(session, state="Bayern", tenant_id=TENANT)
        assert res["filled_years"] == [2025, 2026]
        changed = holiday_service.resync_state(session, "Hessen", tenant_id=TENANT)
        assert {2025, 2026, 2027, 2028} <= set(changed)
        again = holiday_service.sync_current_and_next_year(session, state="Hessen", tenant_id=TENANT)
        assert again["filled_years"] == []
    finally:
        session.close()

    with engine.connect() as conn:
        counts = _counts(conn)
        dupes = conn.execute(text(
            "SELECT count(*) FROM (SELECT date FROM public_holidays WHERE tenant_id = :t "
            "GROUP BY date HAVING count(*) > 1) d"), {"t": str(TENANT)}).scalar()
    assert set(counts) == {2025, 2026, 2027, 2028}
    assert all(n >= 10 for n in counts.values())
    assert dupes == 0
