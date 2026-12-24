"""R1-B2-E1: #314 an — Privaturlaub NACH angelegten Betriebsferien.

BERECHNUNGEN §9.4: der Re-Split zieht den privaten Urlaub VORWEG vom Jahresbudget
ab, die Schließtage nehmen nur den Rest, der Überschuss wird Überstundenausgleich.
Die Budget-Vorprüfung der Privaturlaubs-Pfade zählte die Schließtage aber als
verbraucht: erst Betriebsferien, dann Privaturlaub → 400; umgekehrte Reihenfolge →
angenommen. Jetzt rechnen die Vorprüfungen bei eingeschaltetem Schalter die
Schließtage, die der Re-Split in Überstundenausgleich verschieben kann, nicht
gegen den Privaturlaub (`calculation_service.private_vacation_available_days`).
Nach dem Re-Split steht derselbe Zustand wie in umgekehrter Reihenfolge.
"""
import uuid
from datetime import date, time

import pytest

from app.models import Absence, AbsenceType, User
from app.models.system_setting import SystemSetting
from app.services import calculation_service as cs
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze

PW = "Sommerpause2027!x"


@pytest.fixture
def client(db, default_tenant, test_admin, monkeypatch):
    freeze(monkeypatch, date(2027, 1, 15), time(18, 0))
    yield admin_client(db, test_admin)
    test_app.dependency_overrides.clear()


def _set(db, key, value):
    db.merge(SystemSetting(key=key, tenant_id=DEFAULT_TENANT_ID, value=value))
    db.commit()


def _user(client, uname, **kw):
    body = dict(username=uname, first_name="Lena", last_name="Brandt", weekly_hours=40,
                vacation_days=12, work_days_per_week=5, password=PW, role="employee",
                first_work_day="2026-01-01")
    body.update(kw)
    r = client.post("/api/admin/users", json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()["user"]["id"]


def _u(db, uid):
    db.expire_all()
    return db.query(User).filter(User.id == uuid.UUID(str(uid))).one()


def _closure(client):
    # Mo 02.08.–Fr 13.08.2027 = 10 Arbeitstage
    r = client.post("/api/company-closures/", json={"name": "Sommerpause", "start_date": "2027-08-02",
                                                    "end_date": "2027-08-13", "counts_as_vacation": True})
    assert r.status_code == 201, r.text


def _private(client, uid, start="2027-03-08", end="2027-03-12"):
    return client.post("/api/absences/", json={"user_id": uid, "date": start, "end_date": end,
                                               "type": "vacation", "hours": 8})


def _closure_types(db, uid):
    u = _u(db, uid)
    rows = db.query(Absence).filter(Absence.user_id == u.id, Absence.closure_id.isnot(None))
    return [a.type for a in sorted(rows, key=lambda a: a.date)]


def test_private_vacation_after_closure_is_accepted_and_resplit(db, client):
    _set(db, "closure_overtime_after_vacation", "true")
    first = _user(client, "lbrandt")
    _closure(client)
    assert cs.get_vacation_account(db, _u(db, first), 2027)["remaining_days"] == 2.0

    r = _private(client, first)
    assert r.status_code == 201, r.text

    expected = [AbsenceType.VACATION] * 7 + [AbsenceType.OVERTIME] * 3
    assert _closure_types(db, first) == expected
    acc = cs.get_vacation_account(db, _u(db, first), 2027)
    assert acc["used_days"] == 12.0
    assert acc["remaining_days"] == 0.0


def test_reverse_order_gives_the_same_state(db, client):
    _set(db, "closure_overtime_after_vacation", "true")
    a = _user(client, "lerste")
    _closure(client)
    assert _private(client, a).status_code == 201
    b = _user(client, "lzweite")
    # b: Privaturlaub zuerst (b nimmt an der schon angelegten Sommerpause erst nach
    # dem Anlegen teil — dafür die Sommerpause für b entfernen und neu buchen lassen)
    db.query(Absence).filter(Absence.user_id == _u(db, b).id).delete(synchronize_session=False)
    db.commit()
    assert _private(client, b).status_code == 201
    from app.models import CompanyClosure
    closure = db.query(CompanyClosure).one()
    r = client.put(f"/api/company-closures/{closure.id}", json={
        "name": "Sommerpause", "start_date": "2027-08-02", "end_date": "2027-08-13",
        "counts_as_vacation": True})
    assert r.status_code == 200, r.text
    assert _closure_types(db, a) == _closure_types(db, b)
    assert (cs.get_vacation_account(db, _u(db, a), 2027)
            == cs.get_vacation_account(db, _u(db, b), 2027))


def test_private_vacation_beyond_budget_still_rejected(db, client):
    """Privaturlaub hat Vorrang vor den Schließtagen — über das Jahresbudget hinaus
    bleibt er hart gesperrt (400), mit dem tatsächlich verfügbaren Wert."""
    _set(db, "closure_overtime_after_vacation", "true")
    uid = _user(client, "lgrenze")
    _closure(client)
    r = _private(client, uid, "2027-03-01", "2027-03-17")  # 13 Arbeitstage
    assert r.status_code == 400, r.text
    assert "12.0 Tage verfügbar" in r.json()["detail"]
    assert _private(client, uid, "2027-03-01", "2027-03-16").status_code == 201  # 12 Tage


def test_toggle_off_keeps_closure_consumption(db, client):
    """Schalter aus: Betriebsferien bleiben Urlaub — der Rest gilt wie bisher."""
    uid = _user(client, "lohne")
    _closure(client)
    r = _private(client, uid)
    assert r.status_code == 400, r.text
    assert "2.0 Tage verfügbar" in r.json()["detail"]


def test_vacation_request_and_approval_use_same_rule(db, client):
    """Antrag (Mitarbeitende) und Genehmigung prüfen gleich wie die Direktbuchung."""
    from app.middleware.auth import get_current_user
    from app.models.vacation_request import VacationRequest
    _set(db, "closure_overtime_after_vacation", "true")
    _set(db, "vacation_approval_required", "true")
    uid = _user(client, "lantrag")
    _closure(client)
    emp = _u(db, uid)
    admin = test_app.dependency_overrides[get_current_user]
    test_app.dependency_overrides[get_current_user] = lambda: emp
    r = client.post("/api/vacation-requests/", json={"date": "2027-03-08", "end_date": "2027-03-12",
                                                    "hours": 8})
    test_app.dependency_overrides[get_current_user] = admin
    assert r.status_code in (200, 201), r.text
    vr = db.query(VacationRequest).one()
    r = client.post(f"/api/admin/vacation-requests/{vr.id}/review", json={"action": "approve"})
    assert r.status_code == 200, r.text
    assert _closure_types(db, uid) == [AbsenceType.VACATION] * 7 + [AbsenceType.OVERTIME] * 3


def test_change_request_create_uses_same_rule(db, client):
    """Änderungsantrag CREATE (Urlaubstag) nach den Betriebsferien: angenommen."""
    from app.models.change_request import ChangeRequest, ChangeRequestStatus, ChangeRequestType
    _set(db, "closure_overtime_after_vacation", "true")
    uid = _user(client, "lcr", vacation_days=10)
    _closure(client)  # 10 Schließtage = ganzes Budget, Rest 0
    emp = _u(db, uid)
    cr = ChangeRequest(tenant_id=DEFAULT_TENANT_ID, user_id=emp.id, request_type=ChangeRequestType.CREATE,
                       status=ChangeRequestStatus.PENDING, entry_kind="absence",
                       proposed_date=date(2027, 3, 9), proposed_absence_type="vacation",
                       reason="Arzttermin der Tochter, Urlaub")
    db.add(cr)
    db.commit()
    r = client.post(f"/api/admin/change-requests/{cr.id}/review", json={"action": "approve"})
    assert r.status_code == 200, r.text
    assert _closure_types(db, uid) == [AbsenceType.VACATION] * 9 + [AbsenceType.OVERTIME]
