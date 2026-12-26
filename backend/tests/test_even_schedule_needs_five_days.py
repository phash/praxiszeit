"""„Gleichmäßig“ mit weniger als 5 Arbeitstagen ergibt ein zu hohes Soll: das
Tagessoll (Wochenstunden ÷ Arbeitstage) gilt an JEDEM Werktag Mo–Fr. Neue
Verträge dieser Art lehnt der Server ab, bestehende rechnen unverändert weiter
und werden in der Benutzerübersicht gemeldet (Doku-Prüfung 2026-12-22)."""
from datetime import date
from decimal import Decimal

import pytest

from app.models import User
from app.routers.admin_users import EVEN_SCHEDULE_DAYS_DETAIL
from app.services import calculation_service as cs
from tests.wh_change_helpers import contract_client_fixture, changes_url as url, rows_of

client = pytest.fixture(name="client")(contract_client_fixture)


def _legacy(db, user, hours=20, days=4):
    user.weekly_hours, user.work_days_per_week, user.use_daily_schedule = hours, days, False
    db.commit()


def _new_user(**extra) -> dict:
    return {"username": "neu.person", "password": "Erstzugang2026!", "first_name": "Petra", "last_name": "Schulz",
            "role": "employee", "weekly_hours": 20, "vacation_days": 24, **extra}


def _overview_row(client, user):
    r = client.get("/api/admin/users-overview", params={"year": 2026})
    assert r.status_code == 200, r.text
    return next(x for x in r.json() if x["user_id"] == str(user.id))


def test_change_with_four_even_days_is_rejected(db, test_user, client):
    body = {"effective_from": "2026-11-01", "weekly_hours": 20, "work_days_per_week": 4}
    r = client.post(url(test_user), json=body)
    assert r.status_code == 400 and r.json()["detail"] == EVEN_SCHEDULE_DAYS_DETAIL
    assert rows_of(db, test_user) == []
    p = client.post(url(test_user) + "/preview", json=body)
    assert p.status_code == 200 and p.json()["blocked_reason"] == EVEN_SCHEDULE_DAYS_DETAIL


@pytest.mark.parametrize("extra", [
    {"weekly_hours": 20, "work_days_per_week": 5},
    {"weekly_hours": 0, "work_days_per_week": 4},
    {"weekly_hours": 20, "work_days_per_week": 4, "track_hours": False},
    {"use_daily_schedule": True, "hours_monday": 5, "hours_tuesday": 5, "hours_wednesday": 5,
     "hours_thursday": 5, "work_days_per_week": 4},
])
def test_unaffected_changes_stay_possible(test_user, client, extra):
    r = client.post(url(test_user), json={"effective_from": "2026-11-01", **extra})
    assert r.status_code == 201, r.text


def test_existing_contract_keeps_its_target_and_other_fields_stay_editable(db, test_user, client):
    _legacy(db, test_user)
    monday = date(2026, 11, 2)
    before = cs.get_daily_target_for_date(test_user, monday, cs.get_schedule_for_date(db, test_user, monday))
    r = client.post(url(test_user), json={"effective_from": "2026-11-01", "weekly_hours": 20,
                                          "work_days_per_week": 4, "vacation_days": 31})
    assert r.status_code == 201, r.text
    db.expire_all()
    user = db.get(User, test_user.id)
    after = cs.get_daily_target_for_date(user, monday, cs.get_schedule_for_date(db, user, monday))
    assert before == after == Decimal("5")


def test_reset_to_an_existing_even_contract_stays_possible(db, test_user, client):
    _legacy(db, test_user)
    created = client.post(url(test_user), json={"effective_from": "2026-10-01", "weekly_hours": 25,
                                                "work_days_per_week": 5})
    assert created.status_code == 201, created.text
    r = client.post(url(test_user), json={"effective_from": "2026-11-01", "weekly_hours": 20,
                                          "work_days_per_week": 4, "reset_of_change_id": created.json()["id"]})
    assert r.status_code == 201, r.text


def test_create_user_applies_the_same_rule(db, client):
    r = client.post("/api/admin/users", json=_new_user(work_days_per_week=4))
    assert r.status_code == 400 and r.json()["detail"] == EVEN_SCHEDULE_DAYS_DETAIL
    assert db.query(User).filter(User.username == "neu.person").first() is None
    assert client.post("/api/admin/users", json=_new_user(work_days_per_week=5)).status_code == 201


def test_overview_names_existing_cases(db, test_user, client):
    assert _overview_row(client, test_user)["even_schedule_warning"] is None
    _legacy(db, test_user)
    warning = _overview_row(client, test_user)["even_schedule_warning"]
    assert "20 h" in warning and "25 h" in warning and "4 Arbeitstage" in warning


_FIXED = {"milog_working_time_account": True, "agreed_monthly_hours": 43, "use_fixed_monthly_target": True}


def test_fixed_monthly_target_is_no_exception(db, test_user, client):
    """Release-Review 1.28.2: auch mit festem Monats-Soll rechnen Feiertage,
    Urlaub und Fehltage über das Tagessoll an JEDEM Werktag (``_fixed_planned_hours``)
    — eine Urlaubswoche kostete 5 statt 2 Tage. Deshalb keine Ausnahme."""
    body = {"effective_from": "2026-11-01", "weekly_hours": 10, "work_days_per_week": 2, **_FIXED}
    r = client.post(url(test_user), json=body)
    assert r.status_code == 400 and r.json()["detail"] == EVEN_SCHEDULE_DAYS_DETAIL
    p = client.post(url(test_user) + "/preview", json=body)
    assert p.status_code == 200 and p.json()["blocked_reason"] == EVEN_SCHEDULE_DAYS_DETAIL
    r = client.post("/api/admin/users", json=_new_user(weekly_hours=10, work_days_per_week=2, **_FIXED))
    assert r.status_code == 400 and r.json()["detail"] == EVEN_SCHEDULE_DAYS_DETAIL


def test_overview_names_existing_fixed_target_cases(db, test_user, client):
    _legacy(db, test_user, hours=10, days=2)
    test_user.milog_working_time_account, test_user.agreed_monthly_hours = True, 43
    test_user.use_fixed_monthly_target = True
    db.commit()
    warning = _overview_row(client, test_user)["even_schedule_warning"]
    assert warning is not None and "2 Arbeitstage" in warning
