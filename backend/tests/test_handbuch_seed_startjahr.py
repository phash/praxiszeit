"""#627: der Handbuch-Seed zeigt den Hinweis „Urlaub vor dem Start“ nur mit den
Zusatzdaten ``startjahr`` (Aufnahme ``pl-urlaub-vor-dem-start``). Die übrigen Konten
gelten als seit Jahresbeginn geführt, sonst stünde der Hinweis auf jedem Dashboard."""
from datetime import date, datetime, timedelta, timezone

from app.models import Absence, User
from app.services import calculation_service
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_handbuch_seed_guard import _load
from tests.wh_change_helpers import freeze

STICHTAG = date(2026, 11, 11)


def _open(db, year=STICHTAG.year):
    ids = calculation_service.vacation_start_open_user_ids(db, DEFAULT_TENANT_ID, year)
    return {u.username for u in db.query(User).filter(User.tenant_id == DEFAULT_TENANT_ID) if u.id in ids}


def test_only_the_startjahr_fixture_shows_the_hint(db, default_tenant, monkeypatch):
    freeze(monkeypatch, STICHTAG)
    seed = _load()
    users = seed.create_employees(db)
    for u in users:  # wie der Server beim Aufnehmen: angelegt „jetzt“
        u.created_at = datetime(2026, 11, 11, 9, 30, tzinfo=timezone.utc)
    db.commit()
    assert _open(db) == {"maria", "thomas", "sarah", "petra", "julia"}

    seed.backdate_accounts(db, users, STICHTAG)
    assert _open(db) == set()
    assert _open(db, STICHTAG.year - 1) == set()

    seed.create_aushilfe(db, STICHTAG, set())
    seed.create_mindesturlaub(db, STICHTAG)
    seed.create_wechsel(db, STICHTAG, set())
    assert _open(db) == set()

    seed.create_startjahr(db, STICHTAG, set())
    assert _open(db) == {"hanna", "jan"}
    booked = [a.date for a in db.query(Absence).join(User, User.id == Absence.user_id)
              .filter(Absence.tenant_id == DEFAULT_TENANT_ID, User.username == "hanna")]
    assert booked and min(booked) > STICHTAG - timedelta(days=1)

    seed._purge_users(db, [p["username"] for p in seed.STARTJAHR])
    assert db.query(User).filter(User.username.in_(["hanna", "jan"])).count() == 0


def test_seed_knows_every_setting_of_the_restore_list():
    import re
    from pathlib import Path

    import pytest

    ts = Path(__file__).resolve().parents[2] / "frontend" / "src" / "handbuch" / "settingsRestore.ts"
    if not ts.exists():  # im Backend-Container ohne Frontend-Quellen
        pytest.skip("frontend/src/handbuch/settingsRestore.ts nicht erreichbar")
    block = re.search(r"SETTING_DEFAULTS[^{]*\{(.*?)\n\};", ts.read_text(encoding="utf-8"), re.S).group(1)
    assert _load().SETTING_DEFAULTS == dict(re.findall(r"(\w+):\s*'([^']*)'", block))
