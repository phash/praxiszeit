"""1.30.2: Einstellung ``admin_self_approval_allowed`` („Administratoren dürfen eigene
Anträge selbst genehmigen“, Standard aus) und der direkte Weg für eigene Zeiten.

Geprüft werden beide Stellungen, je mit einem und mit zwei aktiven Administratoren,
einzeln und als Sammelgenehmigung. Eigene Pausenausnahmen (§ 4 ArbZG) bleiben immer
gesperrt, eine Einstellung eines anderen Mandanten wirkt nicht.
"""
import uuid
from datetime import date, time

import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.middleware.auth import get_current_user
from app.models import (
    Absence, ChangeRequest, ChangeRequestStatus, ChangeRequestType, TimeEntry,
    TimeEntryAuditLog, User, UserRole,
)
from app.models.system_setting import SystemSetting
from app.models.tenant import Tenant
from app.models.vacation_request import VacationRequest
from app.services import work_window_service as wws
from tests.conftest import DEFAULT_TENANT_ID
from tests.wh_change_helpers import freeze, test_app
from tests.work_blocks_fixtures import block_week

KEY = "admin_self_approval_allowed"
TODAY = date(2026, 12, 9)       # Mittwoch
DAY = date(2026, 12, 7)         # Montag davor
VACATION_DAY = date(2026, 12, 14)


@pytest.fixture(autouse=True)
def _today(monkeypatch):
    freeze(monkeypatch, TODAY)
    yield
    test_app.dependency_overrides.clear()


def _user(db, username, role=UserRole.ADMIN, tenant_id=DEFAULT_TENANT_ID, **kw):
    user = User(**{**dict(
        username=username, email=f"{username}@example.invalid", password_hash="x",
        first_name="Petra", last_name=username.title(), role=role, weekly_hours=40,
        vacation_days=30, work_days_per_week=5, is_active=True, tenant_id=tenant_id), **kw})
    db.add(user)
    db.commit()
    return user


def _setting(db, value, tenant_id=DEFAULT_TENANT_ID, key=KEY):
    if value is not None:
        db.add(SystemSetting(key=key, tenant_id=tenant_id, value=value))
        db.commit()


def _as(db, user) -> TestClient:
    """Nur die Anmeldung ist ersetzt — ``require_admin`` prüft die Rolle wirklich."""
    def _db():
        yield db
    test_app.dependency_overrides[get_db] = _db
    test_app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(test_app)


def _cr(db, user, **kw):
    cr = ChangeRequest(**{**dict(
        user_id=user.id, tenant_id=user.tenant_id, request_type=ChangeRequestType.CREATE,
        entry_kind="time_entry", status=ChangeRequestStatus.PENDING, proposed_date=DAY,
        proposed_start_time=time(8, 0), proposed_end_time=time(12, 0),
        proposed_break_minutes=0, reason="Nachtrag"), **kw})
    db.add(cr)
    db.commit()
    return cr


def _waiver_cr(db, user):
    return _cr(db, user, proposed_end_time=time(15, 30),
               break_waiver_reason="Notfall ohne Vertretung")


def _vr(db, user):
    vr = VacationRequest(user_id=user.id, tenant_id=user.tenant_id, date=VACATION_DAY,
                         absence_type="vacation", hours=8, status="pending")
    db.add(vr)
    db.commit()
    return vr


def _approve(client, kind, obj):
    """(genehmigt?, Text der Ablehnung) auf dem jeweiligen Weg."""
    if kind == "sammel":
        resp = client.post("/api/admin/change-requests/bulk-review",
                           json={"request_ids": [str(obj.id)], "action": "approve"})
        assert resp.status_code == 200, resp.text
        item = resp.json()["items"][0]
        return item["status"] == "approved", item.get("error")
    path = "vacation-requests" if kind == "urlaub" else "change-requests"
    resp = client.post(f"/api/admin/{path}/{obj.id}/review", json={"action": "approve"})
    assert resp.status_code in (200, 403), resp.text
    return resp.status_code == 200, resp.json().get("detail")


@pytest.mark.parametrize("value, second_admin, allowed", [
    (None, False, True), (None, True, False),
    ("false", False, True), ("false", True, False),
    ("true", False, True), ("true", True, True),
])
@pytest.mark.parametrize("kind", ["einzeln", "sammel", "urlaub"])
def test_own_request(db, test_admin, kind, value, second_admin, allowed):
    if second_admin:
        _user(db, "zweite")
    _setting(db, value)
    obj = _vr(db, test_admin) if kind == "urlaub" else _cr(db, test_admin)

    ok, error = _approve(_as(db, test_admin), kind, obj)

    assert ok is allowed, error
    db.expire_all()
    model = Absence if kind == "urlaub" else TimeEntry
    assert db.query(model).filter(model.user_id == test_admin.id).count() == int(allowed)
    if allowed:
        assert obj.reviewed_by == test_admin.id
    else:
        assert obj.reviewed_by is None
        # Die Sperre nennt den direkten Weg.
        assert "selbst genehmigt" in error and "4-Augen-Prinzip" in error
        assert ("„Abwesenheiten“" if kind == "urlaub" else "Zeiterfassung → „Journal“") in error


@pytest.mark.parametrize("value", [None, "true"])
@pytest.mark.parametrize("second_admin", [False, True])
@pytest.mark.parametrize("kind", ["einzeln", "sammel"])
def test_own_break_waiver_stays_blocked(db, test_admin, kind, second_admin, value):
    if second_admin:
        _user(db, "zweite")
    _setting(db, value)
    cr = _waiver_cr(db, test_admin)

    ok, error = _approve(_as(db, test_admin), kind, cr)

    assert not ok
    assert "Pflicht-Pause-Ausnahmen" in error
    db.refresh(cr)
    assert cr.status == ChangeRequestStatus.PENDING
    assert db.query(TimeEntry).count() == 0


def test_bulk_with_waiver_approves_only_the_ordinary_request(db, test_admin):
    _user(db, "zweite")
    _setting(db, "true")
    ordinary, waiver = _cr(db, test_admin), _waiver_cr(db, test_admin)
    waiver.proposed_date = date(2026, 12, 8)
    db.commit()
    resp = _as(db, test_admin).post("/api/admin/change-requests/bulk-review", json={
        "request_ids": [str(waiver.id), str(ordinary.id)], "action": "approve"})
    assert [i["status"] for i in resp.json()["items"]] == ["failed", "approved"]


def test_own_day_over_ten_hours_follows_the_ordinary_rule(db, test_admin):
    """Mehr als 10 h ist keine Pausenausnahme: mit der Einstellung genehmigt die Person selbst."""
    _user(db, "zweite")
    _setting(db, "true")
    cr = _cr(db, test_admin, proposed_start_time=time(7, 0), proposed_end_time=time(19, 0),
             proposed_break_minutes=45,
             proposed_max_hours_exception_reason="Notfall in der Praxis")
    ok, error = _approve(_as(db, test_admin), "einzeln", cr)
    assert ok, error


def test_setting_of_another_tenant_has_no_effect(db, test_admin):
    other = Tenant(id=uuid.uuid4(), name="Andere", slug="andere", is_active=True, mode="multi")
    db.add(other)
    db.commit()
    _user(db, "zweite")
    _setting(db, "true", tenant_id=other.id)
    ok, _ = _approve(_as(db, test_admin), "einzeln", _cr(db, test_admin))
    assert not ok
    ok, _ = _approve(_as(db, test_admin), "urlaub", _vr(db, test_admin))
    assert not ok


def test_admin_of_another_tenant_cannot_touch_the_request(db, test_admin):
    other = Tenant(id=uuid.uuid4(), name="Andere", slug="andere", is_active=True, mode="multi")
    db.add(other)
    db.commit()
    stranger = _user(db, "fremd", tenant_id=other.id)
    _setting(db, "true", tenant_id=other.id)
    _setting(db, "true")
    client = _as(db, stranger)
    for path, obj in (("change-requests", _cr(db, test_admin)), ("vacation-requests", _vr(db, test_admin))):
        resp = client.post(f"/api/admin/{path}/{obj.id}/review", json={"action": "approve"})
        assert resp.status_code == 404, resp.text


def test_employees_never_approve_and_never_change_the_setting(db, test_admin, test_user):
    _setting(db, "true")
    client = _as(db, test_user)
    cr, vr = _cr(db, test_user), _vr(db, test_user)
    for path, body in (
        (f"/api/admin/change-requests/{cr.id}/review", {"action": "approve"}),
        ("/api/admin/change-requests/bulk-review", {"request_ids": [str(cr.id)], "action": "approve"}),
        (f"/api/admin/vacation-requests/{vr.id}/review", {"action": "approve"}),
    ):
        assert client.post(path, json=body).status_code == 403, path
    assert client.put(f"/api/admin/settings/{KEY}", json={"value": "true"}).status_code == 403
    db.refresh(cr)
    assert cr.status == ChangeRequestStatus.PENDING
    # Der direkte Weg an einem vergangenen Tag bleibt Administratoren vorbehalten.
    resp = client.post("/api/time-entries/", json={
        "date": DAY.isoformat(), "start_time": "08:00", "end_time": "12:00", "break_minutes": 0})
    assert resp.status_code == 403, resp.text


def test_setting_is_validated_and_logged(db, test_admin):
    client = _as(db, test_admin)
    assert client.put(f"/api/admin/settings/{KEY}", json={"value": "vielleicht"}).status_code == 400
    resp = client.put(f"/api/admin/settings/{KEY}", json={"value": "True"})
    assert resp.status_code == 200 and resp.json()["value"] == "true"
    row = db.query(TimeEntryAuditLog).filter(TimeEntryAuditLog.action == "setting_change").one()
    assert (row.changed_by, row.tenant_id) == (test_admin.id, test_admin.tenant_id)
    assert row.old_note == f"{KEY} (nicht gesetzt)" and row.new_note == f"{KEY} = true"


def test_second_admin_corrects_own_past_day_directly(db, test_admin):
    """Der Weg, den die Sperrmeldung nennt: ohne Antrag, auch mit zwei Administratoren."""
    _user(db, "zweite")
    client = _as(db, test_admin)
    body = {"start_time": "08:00", "end_time": "12:00", "break_minutes": 0}
    created = client.post("/api/time-entries/", json={"date": DAY.isoformat(), **body})
    assert created.status_code == 201, created.text
    url = f"/api/time-entries/{created.json()['id']}"
    changed = client.put(url, json={**body, "end_time": "13:00"})
    assert changed.status_code == 200, changed.text
    assert db.query(ChangeRequest).count() == 0
    assert client.delete(f"/api/admin{url[4:]}").status_code in (200, 204)
    assert {r.action for r in db.query(TimeEntryAuditLog).all()} >= {"create", "update", "delete"}


def test_gap_hint_does_not_send_admins_to_the_request(db, test_admin):
    """Administratoren erkennen eigene Zeit selbst an — der Hinweis „beantragen“ entfällt."""
    test_admin.work_blocks = block_week(mon=[("08:00", "12:00"), ("15:00", "18:00")])
    db.commit()
    client = _as(db, test_admin)
    resp = client.post("/api/time-entries/", json={
        "date": DAY.isoformat(), "start_time": "08:00", "end_time": "18:00", "break_minutes": 45})
    assert resp.status_code == 201, resp.text
    clamped = [w for w in resp.json()["warnings"] if w.startswith(wws.CLAMP_WARNING_CODE)]
    assert clamped and wws.EMPLOYEE_CREDIT_HINT not in clamped[0]
    resp = client.put(f"/api/time-entries/{resp.json()['id']}", json={"end_time": "17:30"})
    clamped = [w for w in resp.json()["warnings"] if w.startswith(wws.CLAMP_WARNING_CODE)]
    assert clamped and wws.EMPLOYEE_CREDIT_HINT not in clamped[0]
