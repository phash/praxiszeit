"""R2-D-01: Mindesturlaub-Warnung an die Verwaltung und „Urlaub ergänzen“.

Warnung → Ergänzen → Warnung weg, über die echten Routen; Protokollzeile; nur
offene Jahre; nie in Antworten an Mitarbeitende; ergänzte Tage wirken wie
Jahresanspruch (Konto, Planung, Jahresabschluss) und nur in ihrem Jahr.
"""
from datetime import date, time
from decimal import Decimal

import json

import pytest

from app.middleware.auth import get_current_user
from app.models import TimeEntryAuditLog, User, VacationSupplement, YearCarryover
from app.services import calculation_service as cs
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, changes_url, freeze

TODAY = date(2026, 12, 20)


@pytest.fixture
def client(db, test_admin, monkeypatch):
    freeze(monkeypatch, TODAY, time(9, 0))
    yield admin_client(db, test_admin)
    test_app.dependency_overrides.clear()


def _leaver(db, test_user, last=date(2026, 8, 31), vacation=20):
    """Austritt 31.08.2026 nach erfüllter Wartezeit, 20 Tage: App 13,3, Gesetz 20."""
    test_user.first_work_day = date(2020, 1, 1)
    test_user.last_work_day = last
    test_user.vacation_days = Decimal(str(vacation))
    db.commit()
    return test_user


def _overview_row(client, user):
    r = client.get("/api/admin/users-overview", params={"include_inactive": True})
    assert r.status_code == 200, r.text
    return next(x for x in r.json() if x["user_id"] == str(user.id))


def _supplement_url(user, year=2026):
    return f"/api/admin/users/{user.id}/vacation-supplements/{year}"


def test_warning_supplement_warning_gone(db, test_user, client):
    _leaver(db, test_user)
    row = _overview_row(client, test_user)
    warnings = row["vacation_minimum_warnings"]
    assert [w["year"] for w in warnings] == [2026]
    w = warnings[0]
    assert (w["entered_days"], w["statutory_days"], w["missing_days"]) == (13.3, 20.0, 6.7)
    assert w["reason_code"] == "full_exit" and "ohne Rechtsberatung" in w["text"]
    assert row["vacation"]["budget_days"] == 13.3  # nur Warnung, Zahl unverändert

    r = client.put(_supplement_url(test_user), json={"days": w["missing_days"], "note": "Mindesturlaub"})
    assert r.status_code == 200, r.text
    assert r.json()["days"] == 6.7 and r.json()["warnings"] == []

    row = _overview_row(client, test_user)
    assert row["vacation_minimum_warnings"] == []
    assert row["vacation"]["budget_days"] == 20.0

    log = db.query(TimeEntryAuditLog).filter(TimeEntryAuditLog.source == "vacation_supplement").one()
    assert log.action == "vacation_supplement_set" and log.user_id == test_user.id
    assert log.old_note is None and log.new_note == "Urlaub ergänzt 2026: 6,70 Tage – Mindesturlaub"


def test_smaller_supplement_keeps_the_warning_with_rest(db, test_user, client):
    _leaver(db, test_user)
    r = client.put(_supplement_url(test_user), json={"days": 4})
    assert r.status_code == 200
    (w,) = r.json()["warnings"]
    assert (w["entered_days"], w["missing_days"], w["supplement_days"]) == (17.3, 2.7, 4.0)


def test_zero_removes_and_logs(db, test_user, client):
    _leaver(db, test_user)
    client.put(_supplement_url(test_user), json={"days": 6.7})
    r = client.put(_supplement_url(test_user), json={"days": 0})
    assert r.status_code == 200 and r.json()["days"] == 0.0 and len(r.json()["warnings"]) == 1
    assert db.query(VacationSupplement).count() == 0
    actions = [x.action for x in db.query(TimeEntryAuditLog).filter(
        TimeEntryAuditLog.source == "vacation_supplement").order_by(TimeEntryAuditLog.created_at)]
    assert actions == ["vacation_supplement_set", "vacation_supplement_delete"]
    # unveränderter Wert → keine weitere Zeile
    client.put(_supplement_url(test_user), json={"days": 0})
    assert db.query(TimeEntryAuditLog).filter(TimeEntryAuditLog.source == "vacation_supplement").count() == 2


def test_closed_year_and_outside_window_are_refused(db, test_user, client):
    _leaver(db, test_user)
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=test_user.id, year=2027,
                         overtime_hours=0, vacation_days=0, source="year_closing"))
    db.commit()
    assert client.put(_supplement_url(test_user), json={"days": 1}).status_code == 409
    assert client.put(_supplement_url(test_user, 2027), json={"days": 1}).status_code == 400  # nach Austritt
    # abgeschlossenes Jahr wird nicht mehr gewarnt
    assert _overview_row(client, test_user)["vacation_minimum_warnings"] == []


@pytest.mark.parametrize("body", [{"days": -1}, {"days": 101}, {"days": "nan"}, {"note": "x"}])
def test_invalid_body_is_422(db, test_user, client, body):
    assert client.put(_supplement_url(test_user), json=body).status_code == 422


def test_employee_cannot_use_the_routes(db, test_user, client):
    _leaver(db, test_user)
    test_app.dependency_overrides.pop(__import__("app.middleware.auth", fromlist=["x"]).require_admin)
    test_app.dependency_overrides[get_current_user] = lambda: test_user
    assert client.put(_supplement_url(test_user), json={"days": 6.7}).status_code == 403
    assert client.get(f"/api/admin/users/{test_user.id}/vacation-supplements").status_code == 403
    me = client.get("/api/auth/me")
    assert me.status_code == 200 and "vacation_minimum_warnings" not in me.json()


def test_list_route(db, test_user, client):
    _leaver(db, test_user)
    client.put(_supplement_url(test_user), json={"days": 6.7, "note": "  "})
    r = client.get(f"/api/admin/users/{test_user.id}/vacation-supplements")
    assert r.status_code == 200 and r.json()[0]["year"] == 2026 and r.json()[0]["note"] is None


def test_write_paths_answer_with_the_warning(db, test_user, client):
    # Ein-/Austritt geändert → Warnung in der Antwort
    test_user.vacation_days = Decimal("20")
    db.commit()
    r = client.put(f"/api/admin/users/{test_user.id}", json={"last_work_day": "2026-08-31"})
    assert r.status_code == 200, r.text
    assert [w["year"] for w in r.json()["vacation_minimum_warnings"]] == [2026]
    # anderes Feld → kein erneuter Hinweis
    r = client.put(f"/api/admin/users/{test_user.id}", json={"first_name": "Petra"})
    assert r.status_code == 200 and r.json()["vacation_minimum_warnings"] == []

    # Neues Konto mit 15 Urlaubstagen → laufendes und nächstes Jahr
    r = client.post("/api/admin/users", json={
        "username": "neu.person", "password": "Erstzugang2026!", "first_name": "Nina", "last_name": "Berg",
        "role": "employee", "weekly_hours": 40, "work_days_per_week": 5, "vacation_days": 15})
    assert r.status_code == 201, r.text
    assert [w["year"] for w in r.json()["vacation_minimum_warnings"]] == [2026, 2027]

    # Arbeitszeit-Änderung mit Urlaubstagen unter dem Minimum (ab 2027)
    test_user.last_work_day = None
    db.commit()
    r = client.post(changes_url(test_user), json={"effective_from": "2027-01-01", "weekly_hours": 40,
                                                  "work_days_per_week": 5, "vacation_days": 18})
    assert r.status_code == 201, r.text
    assert [w["year"] for w in r.json()["vacation_minimum_warnings"]] == [2027]


def test_supplement_flows_into_planning_and_year_closing(db, test_user, client):
    _leaver(db, test_user)
    client.put(_supplement_url(test_user), json={"days": 6.7})
    db.expire_all()
    user = db.get(User, test_user.id)
    acc = cs.get_vacation_account(db, user, 2026)
    plan = cs.vacation_planning_figures(db, user, 2026, acc)
    assert plan["entitlement_days"] == 20.0 and plan["carryover_days"] == 0.0
    result = cs.create_year_closing(db, 2026, [user])
    carry = db.query(YearCarryover).filter(YearCarryover.user_id == user.id, YearCarryover.year == 2027).one()
    assert Decimal(str(carry.vacation_days)) == Decimal("20.00")
    assert result


# ---- R3-B1-01 / R3-B3-02 / R3-E2-09: nur Schritte von 0,1 Tagen ------------------

@pytest.mark.parametrize("days", [0.25, 0.05, 0.004, 12.345, True])
def test_only_tenth_steps_are_accepted(db, test_user, client, days):
    _leaver(db, test_user)
    assert client.put(_supplement_url(test_user), json={"days": 3}).status_code == 200
    r = client.put(_supplement_url(test_user), json={"days": days})
    assert r.status_code == 422, r.text
    assert "Schritten von 0,1 Tagen" in r.text
    # Die bestehende Ergänzung bleibt unangetastet (kein stilles Löschen/Runden).
    db.expire_all()
    row = db.query(VacationSupplement).filter(VacationSupplement.user_id == test_user.id).one()
    assert row.days == Decimal("3.00")


@pytest.mark.parametrize("days,stored", [(0.1, "0.10"), (2.5, "2.50"), (6.7, "6.70"), (100, "100.00")])
def test_tenth_steps_are_stored_exactly(db, test_user, client, days, stored):
    _leaver(db, test_user)
    assert client.put(_supplement_url(test_user), json={"days": days}).status_code == 200
    db.expire_all()
    assert db.query(VacationSupplement).filter(
        VacationSupplement.user_id == test_user.id).one().days == Decimal(stored)


# ---- R3-F-02: Liste mit wer/wann und „abgeschlossen“ ----------------------------

def test_list_names_editor_and_closed_years(db, test_user, test_admin, client):
    _leaver(db, test_user, last=None)
    assert client.put(_supplement_url(test_user, 2025), json={"days": 1}).status_code == 200
    assert client.put(_supplement_url(test_user, 2026), json={"days": 2.5, "note": "Tarif"}).status_code == 200
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=test_user.id, year=2026,
                         overtime_hours=0, vacation_days=0, source="year_closing"))
    db.commit()
    rows = client.get(f"/api/admin/users/{test_user.id}/vacation-supplements").json()
    assert [(r["year"], r["days"], r["closed"]) for r in rows] == [(2026, 2.5, False), (2025, 1.0, True)]
    assert rows[0]["note"] == "Tarif" and rows[0]["updated_at"]
    assert rows[0]["updated_by_name"] == f"{test_admin.first_name} {test_admin.last_name}"


# ---- R3-E2-08: eigener Datenauszug (Art. 15) --------------------------------------

def test_own_data_export_contains_supplements(db, test_user, client):
    _leaver(db, test_user)
    assert client.put(_supplement_url(test_user), json={"days": 6.7, "note": "Mindesturlaub"}).status_code == 200
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=test_user.id, year=2026,
                         overtime_hours=1.5, vacation_days=2, source="manual"))
    db.commit()
    test_app.dependency_overrides[get_current_user] = lambda: test_user
    r = client.get("/api/auth/me/export")
    assert r.status_code == 200, r.text
    data = r.json()
    (sup,) = data["urlaub_ergaenzt"]
    assert (sup["year"], sup["days"], sup["note"]) == (2026, 6.7, "Mindesturlaub") and sup["updated_at"]
    (co,) = data["uebertraege"]
    assert (co["year"], co["vacation_days"], co["overtime_hours"], co["source"]) == (2026, 2.0, 1.5, "manual")


def test_self_service_data_export_contains_carryovers_and_supplements(db, test_user, client):
    """R4-B3-03: der Knopf „Meine Daten“ (``/api/me/data-export``, Art. 15) enthält
    Überträge und Ergänzungen mit denselben Feldern wie ``/auth/me/export``."""
    _leaver(db, test_user)
    assert client.put(_supplement_url(test_user), json={"days": 6.7, "note": "Mindesturlaub"}).status_code == 200
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=test_user.id, year=2026,
                         overtime_hours=7.25, vacation_days=3.75, source="manual"))
    db.commit()
    test_app.dependency_overrides[get_current_user] = lambda: test_user
    from app.services import lifecycle_service
    payload = lifecycle_service.build_self_export_payload(db, test_user)
    subject = json.loads(lifecycle_service.export_as_json_bytes(payload))["subject"]
    art20 = client.get("/api/auth/me/export").json()
    assert subject["year_carryovers"] == art20["uebertraege"] == [
        {"year": 2026, "overtime_hours": 7.25, "vacation_days": 3.75, "source": "manual"}]
    assert subject["vacation_supplements"] == art20["urlaub_ergaenzt"]


def test_supplement_takes_year_closing_lock_before_user_lock(db, test_user, client, monkeypatch):
    """Release-Review 1.29.0: ein paralleler Jahresabschluss desselben Jahres darf den
    Rest nicht ohne die Ergänzung einfrieren → erst die Jahresabschluss-Sperre des
    Jahres, dann die Ankersperre (Reihenfolge wie ``delete_carryover``)."""
    from app.routers import admin_carryovers
    calls = []
    monkeypatch.setattr(admin_carryovers, "lock_year_closing",
                        lambda db_, tid, year: calls.append(("year", year)))
    real_lock = admin_carryovers.lock_user_row
    monkeypatch.setattr(admin_carryovers, "lock_user_row",
                        lambda db_, tid, uid: (calls.append(("user", uid)), real_lock(db_, tid, uid))[1])
    _leaver(db, test_user)
    r = client.put(_supplement_url(test_user), json={"days": 2, "note": "Mindesturlaub"})
    assert r.status_code == 200, r.text
    assert calls[:2] == [("year", 2026), ("user", test_user.id)]
