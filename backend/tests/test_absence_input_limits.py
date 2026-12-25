"""Eingabegrenzen der direkten Abwesenheitsbuchung (POST /api/absences/).

- R5-E2-03: höchstens ein Jahr je Buchung (366 Tage Abstand), für alle Rollen —
  wortgleich mit Urlaubsantrag und Betriebsferien. Ein Zahlendreher im Jahr
  buchte sonst tausende Tage und löschte (Verwaltung, ohne „Zeiteinträge
  behalten“) die Zeiteinträge dieser Tage.
- R5-E2-04: Uhrzeiten (Teilzeit-Abwesenheit) ohne Zeitzone und nicht als Zahl."""
import uuid
from datetime import date, time

import pytest

from app.middleware.auth import get_current_user
from app.models import Absence, User
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze

PW = "Kiefernzapfen-73Q-l"
SPAN_DETAIL = "Der Zeitraum darf maximal ein Jahr umfassen"


@pytest.fixture
def c(db, default_tenant, test_admin, monkeypatch):
    freeze(monkeypatch, date(2026, 12, 1), time(9, 0))
    cl = admin_client(db, test_admin)
    yield cl
    test_app.dependency_overrides.clear()


def _user(c, name):
    r = c.post("/api/admin/users", json=dict(
        username=name, first_name="Lene", last_name=name.capitalize(), weekly_hours=40,
        vacation_days=30, work_days_per_week=5, password=PW, role="employee",
        first_work_day="2016-01-01", receives_company_closures=False))
    assert r.status_code in (200, 201), r.text
    return r.json()["user"]["id"]


def _count(db, uid):
    db.expire_all()
    return db.query(Absence).filter(Absence.user_id == uuid.UUID(uid)).count()


def test_admin_span_over_one_year_is_400(db, c):
    uid = _user(c, "lspanadm")
    r = c.post("/api/absences/", json={"user_id": uid, "date": "2016-11-02", "end_date": "2026-11-30",
                                        "type": "training", "hours": 8})
    assert r.status_code == 400, r.text
    assert r.json()["detail"] == SPAN_DETAIL
    assert _count(db, uid) == 0


def test_employee_span_over_one_year_is_400(db, c):
    uid = _user(c, "lspanma")
    emp = db.get(User, uuid.UUID(uid))
    test_app.dependency_overrides[get_current_user] = lambda: emp
    r = c.post("/api/absences/", json={"date": "2027-03-01", "end_date": "2029-02-28",
                                        "type": "sick", "hours": 8})
    assert r.status_code == 400, r.text
    assert r.json()["detail"] == SPAN_DETAIL
    assert _count(db, uid) == 0


def test_span_of_exactly_one_year_is_allowed(db, c):
    """Grenze wie Urlaubsantrag/Betriebsferien: 366 Tage Abstand gehen noch
    (Krank über den Jahreswechsel, Langzeitkrank bis zu einem Jahr)."""
    uid = _user(c, "lspanok")
    r = c.post("/api/absences/", json={"user_id": uid, "date": "2027-01-04", "end_date": "2028-01-05",
                                        "type": "sick", "hours": 8})
    assert r.status_code == 201, r.text
    r = c.post("/api/absences/", json={"user_id": uid, "date": "2028-02-01", "end_date": "2029-02-02",
                                        "type": "sick", "hours": 8})
    assert r.status_code == 400, r.text


@pytest.mark.parametrize("bad", ["10:00+02:00", "10:00Z", 480])
def test_absence_time_with_zone_or_number_is_422(db, c, bad):
    uid = _user(c, "ltime")
    r = c.post("/api/absences/", json={"user_id": uid, "date": "2027-01-05", "type": "training",
                                        "hours": 2, "start_time": bad, "end_time": "12:00",
                                        "keep_time_entries": True})
    assert r.status_code == 422, r.text
    assert "Uhrzeit ohne Zeitzone" in r.text
    assert _count(db, uid) == 0
