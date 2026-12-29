"""#627 (Entscheidung 3): Urlaubsantrag für künftige Tage in einem schon abgeschlossenen Jahr.

Hat die Praxis 2026 schon im Dezember abgeschlossen, geht ein Antrag für den 28.12.
trotzdem durch — die Verwaltung entscheidet, und die Genehmigung nennt den nötigen
erneuten Jahresabschluss. Vergangene Tage und Direktbuchungen bleiben gesperrt.
"""
from datetime import date

import pytest

from app.middleware.auth import get_current_user
from app.models import Absence, YearCarryover
from app.models.system_setting import SystemSetting
from app.models.vacation_request import VacationRequest
from app.routers.absences import CLOSED_YEAR_ABSENCE_DETAIL, PAST_DAY_ABSENCE_DETAIL
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze

TODAY = date(2026, 12, 16)  # Mittwoch
CLOSED = CLOSED_YEAR_ABSENCE_DETAIL.format(year=2026)


@pytest.fixture
def client(db, test_user, test_admin, monkeypatch):
    freeze(monkeypatch, TODAY)
    test_user.first_work_day = date(2020, 1, 1)
    db.add(SystemSetting(key="vacation_approval_required", value="true",
                         description="", tenant_id=DEFAULT_TENANT_ID))
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=test_user.id, year=2027,
                         overtime_hours=0, vacation_days=30, source="year_closing"))
    db.commit()
    c = admin_client(db, test_admin)
    test_app.dependency_overrides[get_current_user] = lambda: test_user
    yield c
    test_app.dependency_overrides.clear()


def _request(client, start, end=None, typ="vacation"):
    return client.post("/api/vacation-requests/", json={
        "date": start.isoformat(), "end_date": end.isoformat() if end else None,
        "hours": 8, "absence_type": typ})


def test_future_days_can_be_requested_and_approval_names_the_closing(client, db, test_admin):
    r = _request(client, date(2026, 12, 28), date(2026, 12, 29))
    assert r.status_code == 201, r.text
    test_app.dependency_overrides[get_current_user] = lambda: test_admin
    r = client.post(f"/api/admin/vacation-requests/{r.json()['id']}/review", json={"action": "approve"})
    assert r.status_code == 200, r.text
    assert "Jahresabschluss 2026 bereits erfolgt" in r.json()["warning"]
    assert db.query(Absence).count() == 2


@pytest.mark.parametrize("start,end", [
    (TODAY, None), (date(2026, 12, 30), date(2027, 1, 5)),
])
def test_today_and_range_over_new_year(client, start, end):
    assert _request(client, start, end).status_code == 201


def test_other_types_can_be_requested_too(client):
    assert _request(client, date(2026, 12, 28), typ="overtime").status_code == 201


def test_request_can_be_moved_within_the_closed_year(client):
    vr = _request(client, date(2027, 1, 12)).json()
    r = client.patch(f"/api/vacation-requests/{vr['id']}", json={"date": "2026-12-29"})
    assert r.status_code == 200, r.text
    r = client.patch(f"/api/vacation-requests/{vr['id']}", json={"date": "2026-12-15"})
    assert r.status_code == 409 and r.json()["detail"] == CLOSED


def test_past_days_stay_blocked(client, db):
    r = _request(client, date(2026, 12, 15), date(2026, 12, 28))
    assert r.status_code == 409 and r.json()["detail"] == CLOSED
    db.query(YearCarryover).delete()
    db.commit()
    r = _request(client, date(2026, 12, 15))
    assert r.status_code == 409 and r.json()["detail"] == PAST_DAY_ABSENCE_DETAIL
    assert db.query(VacationRequest).count() == 0


def test_direct_booking_stays_blocked(client, db):
    body = {"date": "2026-12-28", "type": "training", "hours": 8}
    r = client.post("/api/absences/", json=body)
    assert r.status_code == 409 and r.json()["detail"] == CLOSED
    db.query(SystemSetting).delete()
    db.commit()
    r = client.post("/api/absences/", json={**body, "type": "vacation"})
    assert r.status_code == 409 and r.json()["detail"] == CLOSED
    assert db.query(Absence).count() == 0
