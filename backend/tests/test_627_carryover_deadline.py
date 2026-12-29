"""#627: Frist für alten Urlaub — Einstellung der Praxis statt fest 31.03.

Regel (``calculation_service.vacation_carryover_deadline``): Datum der Person, wenn es
nach dem betrachteten Jahr liegt, sonst die Frist der Praxis
(``vacation_carryover_deadline_default``), sonst keine. PraxisZeit streicht nichts,
die Frist steuert nur Hinweise. ``GET /api/dashboard/vacation`` nennt im Folgejahr den
noch offenen Urlaub aus dem Vorjahr bis zur Frist.
"""
import uuid
from datetime import date
from types import SimpleNamespace

import pytest

from app.models import Absence, AbsenceType, YearCarryover
from app.models.system_setting import SystemSetting
from app.models.time_entry_audit_log import TimeEntryAuditLog
from app.services import settings_service
from app.services.calculation_service import vacation_carryover_deadline
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze

KEY = "vacation_carryover_deadline_default"
URL = f"/api/admin/settings/{KEY}"
TODAY = date(2027, 2, 1)


@pytest.fixture
def adm(db, test_user, test_admin, monkeypatch):
    freeze(monkeypatch, TODAY)
    yield admin_client(db, test_admin)
    test_app.dependency_overrides.clear()


def _practice(db, value, tenant_id=DEFAULT_TENANT_ID):
    db.add(SystemSetting(key=KEY, value=value, description=KEY, tenant_id=tenant_id))
    db.commit()


def _carry(db, user, days, year=2027):
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=user.id, year=year,
                         overtime_hours=0, vacation_days=days, source="year_closing"))
    db.commit()


def _vacation(db, user, *days, **kw):
    for d in days:
        db.add(Absence(tenant_id=DEFAULT_TENANT_ID, user_id=user.id, date=d,
                       type=kw.get("type", AbsenceType.VACATION), hours=8, half_day=kw.get("half", False)))
    db.commit()


def _account(client, user, year=2027):
    r = client.get(f"/api/dashboard/vacation?year={year}&user_id={user.id}")
    assert r.status_code == 200, r.text
    return r.json()


# ── Regel ────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("person,practice,expected", [
    (None, None, None),
    (None, (3, 31), date(2027, 3, 31)),
    (date(2027, 6, 30), None, date(2027, 6, 30)),
    (date(2027, 6, 30), (3, 31), date(2027, 6, 30)),
    # Ein altes Datum (Frist für den Urlaub aus 2025) gilt nicht für 2026.
    (date(2026, 6, 30), (3, 31), date(2027, 3, 31)),
    (date(2026, 12, 31), None, None),
])
def test_rule(person, practice, expected):
    user = SimpleNamespace(vacation_carryover_deadline=person)
    assert vacation_carryover_deadline(user, 2026, practice) == expected


# ── Einstellung ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("sent,stored", [("03-31", "03-31"), (" 12-31 ", "12-31"), ("", "")])
def test_setting_is_saved_and_logged(adm, db, sent, stored):
    r = adm.put(URL, json={"value": sent})
    assert r.status_code == 200, r.text
    assert r.json()["value"] == stored
    listed = {s["key"]: s["value"] for s in adm.get("/api/admin/settings").json()}
    assert listed[KEY] == stored
    assert db.query(TimeEntryAuditLog).filter(TimeEntryAuditLog.new_note.like(f"%{KEY}%")).count() == 1


@pytest.mark.parametrize("value", ["03-30", "01-15", "02-29", "13-01", "04-31", "31.03.", "2027-03-31", "3-31", "abc"])
def test_invalid_setting_is_rejected(adm, db, value):
    r = adm.put(URL, json={"value": value})
    assert r.status_code == 400, r.text
    assert "31.03." in r.json()["detail"]
    assert db.query(SystemSetting).filter(SystemSetting.key == KEY).count() == 0


def test_clearing_the_setting_restores_no_deadline(adm, db):
    assert adm.put(URL, json={"value": "03-31"}).status_code == 200
    assert settings_service.get_carryover_deadline_default(db, DEFAULT_TENANT_ID) == (3, 31)
    assert adm.put(URL, json={"value": ""}).status_code == 200
    assert settings_service.get_carryover_deadline_default(db, DEFAULT_TENANT_ID) is None


def test_setting_of_another_tenant_is_ignored(adm, db, test_user):
    _practice(db, "03-31", tenant_id=uuid.uuid4())
    assert _account(adm, test_user)["carryover_deadline"] is None


# ── Flächen ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("practice,person,expected", [
    (None, None, None),
    ("06-30", None, "2027-06-30"),
    ("06-30", date(2027, 9, 30), "2027-09-30"),
])
def test_dashboard_and_yearly_report_name_the_same_deadline(adm, db, test_user, practice, person, expected):
    if practice:
        _practice(db, practice)
    test_user.vacation_carryover_deadline = person
    db.commit()
    assert _account(adm, test_user, 2026)["carryover_deadline"] == expected
    r = adm.get("/api/admin/reports/yearly-absences?year=2026")
    assert r.status_code == 200, r.text
    row = next(x for x in r.json() if x["user_id"] == str(test_user.id))
    assert row["carryover_deadline"] == expected


def test_open_days_from_previous_year(adm, db, test_user):
    _carry(db, test_user, 5)
    _vacation(db, test_user, date(2027, 1, 11), date(2027, 1, 12))
    _vacation(db, test_user, date(2027, 1, 13), half=True)
    _vacation(db, test_user, date(2027, 1, 14), type=AbsenceType.SICK)
    acc = _account(adm, test_user)
    assert acc["previous_year_open_days"] == 2.5
    assert acc["previous_year_deadline"] is None


def test_only_days_up_to_the_deadline_use_old_vacation(adm, db, test_user):
    _practice(db, "03-31")
    _carry(db, test_user, 3)
    _vacation(db, test_user, date(2027, 3, 31), date(2027, 4, 1))   # 01.04. zählt schon aus 2027
    acc = _account(adm, test_user)
    assert acc["previous_year_open_days"] == 2
    assert acc["previous_year_deadline"] == "2027-03-31"


@pytest.mark.parametrize("days,booked", [(0, 0), (-2, 0), (1, 2)])
def test_never_negative(adm, db, test_user, days, booked):
    _carry(db, test_user, days)
    _vacation(db, test_user, *[date(2027, 1, 11 + i) for i in range(booked)])
    assert _account(adm, test_user)["previous_year_open_days"] == 0


def test_hint_ends_with_the_deadline(adm, db, test_user, monkeypatch):
    _practice(db, "03-31")
    _carry(db, test_user, 3)
    freeze(monkeypatch, date(2027, 3, 31))
    assert _account(adm, test_user)["previous_year_open_days"] == 3
    freeze(monkeypatch, date(2027, 4, 1))
    acc = _account(adm, test_user)
    assert acc["previous_year_open_days"] == 0
    assert acc["remaining_days"] == 33   # nichts wird gestrichen


def test_free_special_days_count_as_used(adm, db, test_user):
    """24./31.12. „frei, zählt als Urlaub“ kosten je einen Tag, auch ohne Buchung."""
    for key, value in (("special_day_dec24_mode", "free"), ("special_day_dec24_counts_as_vacation", "true"),
                       ("special_day_dec31_mode", "free"), ("special_day_dec31_counts_as_vacation", "true")):
        db.add(SystemSetting(key=key, value=value, description=key, tenant_id=DEFAULT_TENANT_ID))
    db.commit()
    _carry(db, test_user, 3)
    acc = _account(adm, test_user)
    assert acc["used_days"] == 2 and acc["previous_year_open_days"] == 1
    # Mit einer Frist davor bleiben die drei Tage offen.
    _practice(db, "03-31")
    assert _account(adm, test_user)["previous_year_open_days"] == 3
