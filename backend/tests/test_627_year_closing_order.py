"""#627: Vorjahr zuerst abschließen; Vorschlag für den Übertrag von Hand.

* Ist das Vorjahr offen und hat eine Person dort Daten, ginge ihr Resturlaub beim
  Abschluss verloren → ``previous_year_open`` in der Vorschau, derselbe Hinweis im POST.
* ``GET …/carryovers/{year}/suggestion`` liefert den berechneten Stand zum 31.12. des
  Vorjahres — dieselben Zahlen, die der Jahresabschluss schreibt.
"""
import uuid
from datetime import date, datetime, time

import pytest

from app.models import Absence, AbsenceType, TimeEntry, User, YearCarryover
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze

TODAY = date(2028, 1, 10)
HINT = "Das Jahr 2026 ist noch nicht abgeschlossen"


@pytest.fixture
def adm(db, test_user, test_admin, monkeypatch):
    freeze(monkeypatch, TODAY)
    test_user.first_work_day = date(2026, 1, 1)
    db.commit()
    yield admin_client(db, test_admin)
    test_app.dependency_overrides.clear()


def _entry(db, user, d=date(2026, 12, 14), tenant_id=DEFAULT_TENANT_ID):
    db.add(TimeEntry(tenant_id=tenant_id, user_id=user.id, date=d, start_time=time(8, 0),
                     end_time=time(16, 0), break_minutes=0))
    db.commit()


def _absence(db, user, d=date(2026, 12, 14)):
    db.add(Absence(tenant_id=DEFAULT_TENANT_ID, user_id=user.id, date=d, hours=8,
                   type=AbsenceType.VACATION, half_day=False))
    db.commit()


def _carry(db, user, year=2027, source="year_closing"):
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=user.id, year=year,
                         overtime_hours=0, vacation_days=0, source=source))
    db.commit()


def _preview(adm, year=2027):
    r = adm.get(f"/api/admin/year-closing/{year}/preview")
    assert r.status_code == 200, r.text
    return r.json()["previous_year_open"]


@pytest.mark.parametrize("add", [_entry, _absence])
def test_open_previous_year_is_named_but_does_not_block(adm, db, test_user, add):
    add(db, test_user)
    assert _preview(adm) == 2026
    assert _preview(adm, 2026) is None
    r = adm.post("/api/admin/year-closing/2027")
    assert r.status_code == 200, r.text
    assert HINT in r.json()["warning"] and "zuerst 2026" in r.json()["warning"]


def test_no_hint_without_data_or_after_closing(adm, db, test_user):
    assert _preview(adm) is None
    _entry(db, test_user)
    r = adm.post("/api/admin/year-closing/2026")
    assert r.status_code == 200, r.text
    assert _preview(adm) is None
    assert HINT not in (adm.post("/api/admin/year-closing/2027").json()["warning"] or "")


def test_manual_carryover_of_everyone_is_enough(adm, db, test_user, test_admin):
    _entry(db, test_user)
    _entry(db, test_admin)
    _carry(db, test_user, source="manual")
    assert _preview(adm) == 2026          # die zweite Person verlöre ihren Rest
    _carry(db, test_admin, source="manual")
    assert _preview(adm) is None


def test_left_deactivated_or_foreign_people_do_not_count(adm, db, test_user):
    _entry(db, test_user)
    _entry(db, test_user, tenant_id=uuid.uuid4())
    test_user.last_work_day = date(2026, 12, 31)
    db.commit()
    assert _preview(adm) is None
    test_user.last_work_day, test_user.is_active = None, False
    db.commit()
    assert _preview(adm) is None
    test_user.is_active = True
    db.commit()
    assert _preview(adm) == 2026


# ── Vorschlag für die Vorjahresübernahme ─────────────────────────────────────

def _suggest(adm, user_id, year):
    return adm.get(f"/api/admin/users/{user_id}/carryovers/{year}/suggestion")


def test_suggestion_equals_the_year_closing(adm, db, test_user):
    _entry(db, test_user, date(2027, 12, 14))
    _absence(db, test_user, date(2027, 12, 15))
    r = _suggest(adm, test_user.id, 2028)
    assert r.status_code == 200, r.text
    s = r.json()
    assert db.query(YearCarryover).count() == 0   # rein lesend
    row = next(e for e in adm.post("/api/admin/year-closing/2027").json()["employees"]
               if e["user_id"] == str(test_user.id))
    assert s == {"available": True, "overtime_hours": row["overtime_hours"], "vacation_days": row["vacation_days"]}
    assert s["vacation_days"] == 29 and s["overtime_hours"] < 0


@pytest.mark.parametrize("year,available", [(2028, True), (2029, False), (2030, False)])
def test_suggestion_only_after_the_previous_year(adm, test_user, year, available):
    s = _suggest(adm, test_user.id, year).json()
    assert s["available"] is available
    assert (s["vacation_days"] is not None) is available
    assert (s["overtime_hours"] is not None) is available


def test_suggestion_without_the_start_answer_names_no_vacation(adm, db, test_user, monkeypatch):
    """Am 01.06.2026 angelegt, vorher genommener Urlaub unbekannt: 30 Tage Rest wären
    falsch und schalteten den Hinweis ab. Mit der Angabe stimmt der Vorschlag."""
    freeze(monkeypatch, date(2027, 1, 12))
    test_user.first_work_day = date(2020, 1, 1)
    test_user.created_at = datetime(2026, 6, 1, 12)
    db.commit()
    assert _suggest(adm, test_user.id, 2027).json() == {
        "available": True, "overtime_hours": 0, "vacation_days": None}
    r = adm.put("/api/admin/vacation-start/2026", json={"items": [
        {"user_id": str(test_user.id), "taken_before_days": 12}]})
    assert r.status_code == 200, r.text
    assert _suggest(adm, test_user.id, 2027).json()["vacation_days"] == 18


def test_no_suggestion_for_a_year_before_praxiszeit(adm, db, test_user, monkeypatch):
    freeze(monkeypatch, date(2027, 1, 12))
    test_user.first_work_day = date(2020, 1, 1)
    test_user.created_at = datetime(2027, 1, 11, 12)
    db.commit()
    assert _suggest(adm, test_user.id, 2027).json() == {
        "available": False, "overtime_hours": None, "vacation_days": None}


def test_suggestion_on_new_years_eve(adm, test_user, monkeypatch):
    freeze(monkeypatch, date(2027, 12, 31))
    assert _suggest(adm, test_user.id, 2028).json() == {
        "available": False, "overtime_hours": None, "vacation_days": None}


def test_suggestion_guards(adm, db, test_user):
    assert _suggest(adm, uuid.uuid4(), 2028).status_code == 404
    assert _suggest(adm, test_user.id, 1999).status_code == 400
    foreign = User(username="petra", email="petra@example.invalid", password_hash="x", first_name="Petra",
                   last_name="Schulz", weekly_hours=40, vacation_days=30, work_days_per_week=5,
                   tenant_id=uuid.uuid4())
    db.add(foreign)
    db.commit()
    assert _suggest(adm, foreign.id, 2028).status_code == 404
