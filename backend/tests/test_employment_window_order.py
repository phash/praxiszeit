"""Erster Arbeitstag muss vor dem letzten liegen (#193) — auf allen Schreibwegen.

Der Teil-PUT mit nur einem der beiden Felder prüft gegen den zusammengesetzten
Endzustand (gesendet, sonst gespeichert) mit derselben Regel wie das Schema
(``>=`` wird abgelehnt). Eine Beschäftigung von genau einem Tag bleibt damit wie
beim Anlegen unzulässig. Bestand, der die Regel verletzt (Altdaten vor dieser
Prüfung), bleibt lesbar und korrigierbar: die Regel steckt nur in den
Eingabeschemas, nie in den Antwortschemas."""
import uuid
from datetime import date, time

import pytest

from app.middleware.auth import get_current_user
from app.models import User
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze

PW = "Kiefernzapfen-73Q-o"
ORDER_DETAIL = "Erster Arbeitstag muss vor dem letzten Arbeitstag liegen."


@pytest.fixture
def c(db, default_tenant, test_admin, monkeypatch):
    freeze(monkeypatch, date(2026, 12, 1), time(9, 0))
    cl = admin_client(db, test_admin)
    yield cl
    test_app.dependency_overrides.clear()


def _user(c, name, **kw):
    body = dict(username=name, first_name="Olga", last_name=name.capitalize(), weekly_hours=40,
                vacation_days=30, work_days_per_week=5, password=PW, role="employee",
                first_work_day="2027-01-04", receives_company_closures=False)
    body.update(kw)
    r = c.post("/api/admin/users", json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()["user"]["id"]


def _u(db, uid):
    db.expire_all()
    return db.get(User, uuid.UUID(uid))


@pytest.mark.parametrize("payload", [
    {"last_work_day": "2027-01-04"},            # last = gespeichertes first
    {"last_work_day": "2026-12-31"},            # last vor gespeichertem first
])
def test_partial_put_last_not_after_first_is_400(db, c, payload):
    uid = _user(c, "oeqlast")
    r = c.put(f"/api/admin/users/{uid}", json=payload)
    assert r.status_code == 400, r.text
    assert r.json()["detail"] == ORDER_DETAIL
    assert _u(db, uid).last_work_day is None


def test_partial_put_first_equal_stored_last_is_400(db, c):
    uid = _user(c, "oeqfirst", last_work_day="2027-01-29")
    r = c.put(f"/api/admin/users/{uid}", json={"first_work_day": "2027-01-29"})
    assert r.status_code == 400, r.text
    assert r.json()["detail"] == ORDER_DETAIL
    assert _u(db, uid).first_work_day == date(2027, 1, 4)


def test_put_both_equal_is_422_german(db, c):
    uid = _user(c, "oeqboth")
    r = c.put(f"/api/admin/users/{uid}",
              json={"first_work_day": "2027-01-04", "last_work_day": "2027-01-04"})
    assert r.status_code == 422, r.text
    assert "Erster Arbeitstag muss vor dem letzten Arbeitstag liegen" in r.text


def test_create_equal_days_still_422(db, c):
    body = dict(username="oeqcreate", first_name="Olga", last_name="Neu", weekly_hours=40,
                vacation_days=30, work_days_per_week=5, password=PW, role="employee",
                first_work_day="2027-01-04", last_work_day="2027-01-04")
    r = c.post("/api/admin/users", json=body)
    assert r.status_code == 422, r.text


def test_other_fields_do_not_trip_over_legacy_window(db, c):
    """Teil-PUT ohne Fensterfeld prüft das Fenster nicht — Altbestand sperrt nichts."""
    uid = _user(c, "oeqother")
    u = _u(db, uid)
    u.last_work_day = date(2027, 1, 4)
    db.commit()
    r = c.put(f"/api/admin/users/{uid}", json={"first_name": "Olgi"})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("last", [date(2027, 1, 4), date(2027, 1, 1)])
def test_legacy_row_with_bad_window_is_readable_and_fixable(db, c, last):
    """Bestand mit erster = letzter (oder erster > letzter) Arbeitstag: lesen und
    Profil gehen, Korrektur per PUT geht."""
    uid = _user(c, f"oeqbest{last.day}")
    u = _u(db, uid)
    u.last_work_day = last
    db.commit()

    assert c.get(f"/api/admin/users/{uid}").status_code == 200
    assert c.get("/api/admin/users").status_code == 200
    emp = _u(db, uid)
    test_app.dependency_overrides[get_current_user] = lambda: emp
    r = c.get("/api/auth/me")
    assert r.status_code == 200, r.text
    assert r.json()["last_work_day"] == last.isoformat()
    test_app.dependency_overrides.pop(get_current_user)

    r = c.put(f"/api/admin/users/{uid}", json={"last_work_day": "2027-06-30"})
    assert r.status_code == 200, r.text
    assert _u(db, uid).last_work_day == date(2027, 6, 30)
