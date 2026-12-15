"""#607: Schichtpläne im Wechsel (alle N Wochen).

Regel (``shift_planning_service.is_plan_active_on`` / ``plan_active_filter``):
ein Plan gilt am Tag d, wenn er eingeschaltet ist (manuell oder Datumsfenster)
UND — mit Rhythmus — ``((d − Stichtag).days // 7) % N == k``.

Geprüft: Falltabelle (gemeinsam mit dem Frontend), Parität Python ↔ SQL über
gut ein Jahr Tage (vor dem Stichtag, KW 53/2026 → KW 1/2027) auf SQLite (der
PostgreSQL-Zwilling steht in ``test_shift_rotation_pg.py``), API (Anlegen,
Bearbeiten, Normierung, 422, Duplizieren), "heute"-Einteilung, Sichtbarkeit,
Generator-Konflikte und PDF-Kopfzeile.
"""
import uuid
from datetime import date, time, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.middleware.auth import get_current_user, require_admin
from app.models import User, UserRole
from app.models.shift_planning import (
    ShiftAssignment, ShiftPlan, ShiftSlot, Workstation, WorkstationQualification,
)
from app.models.system_setting import SystemSetting
from app.services import auth_service, shift_plan_export_service, shift_planning_service as sps
from app.services.timezone_service import today_local
from tests.conftest import DEFAULT_TENANT_ID
from tests.shift_rotation_cases import LABEL, NEXT_CASES, R_CASES
from tests.test_endpoints import test_app
from tests.test_shift_plan_pdf import _pdf_text, _render

BASE = "/api/shift-planning"


def _plan_ns(anchor, n, k, *, is_active=True, frm=None, until=None):
    return SimpleNamespace(
        is_active=is_active, active_from_date=frm, active_until_date=until,
        rotation_weeks=n, rotation_position=k,
        rotation_anchor_date=date.fromisoformat(anchor) if isinstance(anchor, str) else anchor,
    )


# ─── Regel ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("case", R_CASES, ids=[c.id for c in R_CASES])
def test_case_table(case):
    plan = _plan_ns(case.anchor, case.weeks, case.position)
    assert sps.is_plan_active_on(plan, date.fromisoformat(case.day)) is case.applies


@pytest.mark.parametrize("case", NEXT_CASES, ids=[c[0] for c in NEXT_CASES])
def test_next_weeks(case):
    _id, anchor, n, k, day, expected = case
    got = sps.rotation_next_weeks(_plan_ns(anchor, n, k), date.fromisoformat(day))
    assert [m.isoformat() for m in got] == expected


def test_label():
    assert sps.rotation_label(_plan_ns("2026-12-14", 2, 0), date(2026, 12, 15)) == LABEL
    assert sps.rotation_label(_plan_ns(None, None, None), date(2026, 12, 15)) is None


def test_without_rotation_every_week():
    plan = _plan_ns(None, None, None)
    assert all(sps.is_plan_active_on(plan, date(2026, 12, 14) + timedelta(days=i)) for i in range(30))


def test_rotation_never_activates_a_switched_off_plan():
    plan = _plan_ns("2026-12-14", 2, 0, is_active=False)
    assert not sps.is_plan_active_on(plan, date(2026, 12, 14))
    windowed = _plan_ns("2026-12-14", 2, 0, is_active=False, frm=date(2026, 12, 21))
    assert not sps.is_plan_active_on(windowed, date(2026, 12, 14))  # vor dem Fenster
    assert not sps.is_plan_active_on(windowed, date(2026, 12, 21))  # im Fenster, falsche Woche
    assert sps.is_plan_active_on(windowed, date(2026, 12, 28))


def test_two_plans_alternate_every_week():
    """Kundenfall: Do-Nachmittag A (k=0) / B (k=1), N=2, beide dauerhaft aktiv —
    an jedem Tag gilt genau einer, auch über den Jahreswechsel mit KW 53."""
    a, b = _plan_ns("2026-12-14", 2, 0), _plan_ns("2026-12-14", 2, 1)
    d = date(2026, 1, 1)
    while d <= date(2027, 12, 31):
        assert sps.is_plan_active_on(a, d) != sps.is_plan_active_on(b, d), d
        d += timedelta(days=1)


# ─── Parität Python ↔ SQL (SQLite) ───────────────────────────────────


def _parity_plans(db):
    combos = [(None, None, None)]
    for anchor in (date(2026, 12, 14), date(2026, 3, 2)):
        for n in (2, 3, 5, 12):
            for k in sorted({0, 1, n - 1}):
                combos.append((anchor, n, k))
    plans = []
    for i, (anchor, n, k) in enumerate(combos):
        for j, (act, frm, until) in enumerate([
            (True, None, None),
            (False, date(2026, 11, 1), date(2027, 1, 31)),
            (False, None, None),
        ]):
            plans.append(ShiftPlan(
                tenant_id=DEFAULT_TENANT_ID, name=f"R{i}-{j}", is_active=act,
                active_from_date=frm, active_until_date=until, created_by=uuid.uuid4(),
                rotation_weeks=n, rotation_position=k, rotation_anchor_date=anchor,
            ))
    db.add_all(plans)
    db.commit()
    return plans


def test_sql_filter_matches_python(db, default_tenant):
    plans = _parity_plans(db)
    d = date(2026, 1, 26)  # deutlich vor beiden Stichtagen bis nach KW 1/2027
    checked = 0
    while d <= date(2027, 2, 28):
        sql_ids = {
            pid for (pid,) in db.query(ShiftPlan.id)
            .filter(ShiftPlan.tenant_id == DEFAULT_TENANT_ID, sps.plan_active_filter(d)).all()
        }
        py_ids = {p.id for p in plans if sps.is_plan_active_on(p, d)}
        assert sql_ids == py_ids, d
        checked += 1
        d += timedelta(days=3)
    assert checked > 100


def test_model_rejects_incomplete_rotation(db, default_tenant):
    from sqlalchemy.exc import IntegrityError
    db.add(ShiftPlan(tenant_id=DEFAULT_TENANT_ID, name="kaputt", created_by=uuid.uuid4(),
                     rotation_weeks=2, rotation_position=None, rotation_anchor_date=None))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


# ─── API ─────────────────────────────────────────────────────────────


@pytest.fixture
def enabled(db, default_tenant):
    db.add(SystemSetting(key="shift_planning_enabled", tenant_id=DEFAULT_TENANT_ID, value="true"))
    db.add(SystemSetting(key="shift_planning_weekdays", tenant_id=DEFAULT_TENANT_ID, value="0,1,2,3,4,5,6"))
    db.commit()


def _client(db, user, *, admin=False):
    def _override_db():
        yield db

    test_app.dependency_overrides[get_db] = _override_db
    test_app.dependency_overrides[get_current_user] = lambda: user
    if admin:
        test_app.dependency_overrides[require_admin] = lambda: user
    return TestClient(test_app)


@pytest.fixture
def admin_client(db, test_admin):
    c = _client(db, test_admin, admin=True)
    yield c
    test_app.dependency_overrides.clear()


@pytest.fixture
def employee_client(db, test_user):
    c = _client(db, test_user, admin=False)
    yield c
    test_app.dependency_overrides.clear()


def _body(name="Do-Nachmittag A", **over):
    body = {"name": name, "description": None, "active_from_date": None, "active_until_date": None,
            "visible_to_employees": False}
    body.update(over)
    return body


def _mk(client, name="Do-Nachmittag A"):
    r = client.post(f"{BASE}/plans", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


class TestApi:
    def test_create_with_rotation_normalises_anchor_to_monday(self, enabled, admin_client):
        r = admin_client.post(f"{BASE}/plans", json=_body(
            rotation_weeks=2, rotation_position=1, rotation_anchor_date="2026-12-17"))  # Donnerstag
        assert r.status_code == 201, r.text
        data = r.json()
        assert data["rotation_weeks"] == 2 and data["rotation_position"] == 1
        assert data["rotation_anchor_date"] == "2026-12-14"
        assert data["rotation_label"].startswith("Im Wechsel: Woche 2 von 2 (Wochen ab ")

    def test_put_sets_and_clears_rotation(self, enabled, admin_client):
        pid = _mk(admin_client)
        r = admin_client.put(f"{BASE}/plans/{pid}", json=_body(
            rotation_weeks=3, rotation_position=0, rotation_anchor_date="2026-12-14"))
        assert r.status_code == 200, r.text
        detail = admin_client.get(f"{BASE}/plans/{pid}").json()
        assert (detail["rotation_weeks"], detail["rotation_position"], detail["rotation_anchor_date"]) == (
            3, 0, "2026-12-14")
        assert len(detail["rotation_next_weeks"]) == 3
        listed = {p["id"]: p for p in admin_client.get(f"{BASE}/plans").json()}[pid]
        assert listed["rotation_weeks"] == 3
        # Vollersatz: ohne die Felder ist der Rhythmus weg
        r = admin_client.put(f"{BASE}/plans/{pid}", json=_body())
        assert r.status_code == 200
        assert r.json()["rotation_weeks"] is None and r.json()["rotation_label"] is None

    @pytest.mark.parametrize("over, fragment", [
        ({"rotation_weeks": 1, "rotation_position": 0, "rotation_anchor_date": "2026-12-14"}, "2 bis 12 Wochen"),
        ({"rotation_weeks": 13, "rotation_position": 0, "rotation_anchor_date": "2026-12-14"}, "2 bis 12 Wochen"),
        ({"rotation_weeks": 2, "rotation_position": 2, "rotation_anchor_date": "2026-12-14"}, "zwischen 1 und 2"),
        ({"rotation_weeks": 2, "rotation_position": -1, "rotation_anchor_date": "2026-12-14"}, "zwischen 1 und 2"),
        ({"rotation_weeks": 2, "rotation_position": 0}, "Stichtag"),
        ({"rotation_anchor_date": "2026-12-14"}, "Stichtag"),
    ])
    def test_invalid_rotation_is_422_in_german(self, enabled, admin_client, over, fragment):
        pid = _mk(admin_client)
        r = admin_client.put(f"{BASE}/plans/{pid}", json=_body(**over))
        assert r.status_code == 422, r.text
        assert fragment in r.json()["detail"]
        r = admin_client.post(f"{BASE}/plans", json=_body(name="Neu", **over))
        assert r.status_code == 422, r.text

    def test_duplicate_keeps_rotation(self, enabled, admin_client):
        pid = _mk(admin_client)
        admin_client.put(f"{BASE}/plans/{pid}", json=_body(
            rotation_weeks=2, rotation_position=0, rotation_anchor_date="2026-12-14"))
        r = admin_client.post(f"{BASE}/plans/{pid}/duplicate", json={"name": "Do-Nachmittag B"})
        assert r.status_code == 201, r.text
        assert (r.json()["rotation_weeks"], r.json()["rotation_position"], r.json()["rotation_anchor_date"]) == (
            2, 0, "2026-12-14")


# ─── Verbraucher: heute, Sichtbarkeit ────────────────────────────────


def _rotating_plan_today(admin_client, user_id, *, on_week: bool, name="Wechsel"):
    """Dauerhaft aktiver Plan, N=2, mit Slot heute für ``user_id``. ``on_week``
    wählt die Position so, dass die laufende Woche seine Woche ist (oder nicht)."""
    today = today_local()
    pid = _mk(admin_client, name)
    r = admin_client.put(f"{BASE}/plans/{pid}", json=_body(
        name=name, rotation_weeks=2, rotation_position=0 if on_week else 1,
        rotation_anchor_date=sps.week_monday(today).isoformat()))
    assert r.status_code == 200, r.text
    assert admin_client.post(f"{BASE}/plans/{pid}/activate").status_code == 200
    ws = admin_client.post(f"{BASE}/workstations", json={"name": f"WS-{name}"}).json()["id"]
    sid = admin_client.post(f"{BASE}/plans/{pid}/slots", json={
        "workstation_id": ws, "weekday": today.weekday(), "start_time": "13:00", "end_time": "18:00",
        "min_staff": 1,
    }).json()["id"]
    admin_client.put(f"{BASE}/slots/{sid}/assignments", json={"user_ids": [user_id]})
    return pid


class TestConsumers:
    def test_my_today_only_in_the_plans_week(self, enabled, admin_client, employee_client, test_user):
        _rotating_plan_today(admin_client, str(test_user.id), on_week=False, name="B")
        assert employee_client.get(f"{BASE}/my-today").json()["entries"] == []
        _rotating_plan_today(admin_client, str(test_user.id), on_week=True, name="A")
        entries = employee_client.get(f"{BASE}/my-today").json()["entries"]
        assert [e["plan_name"] for e in entries] == ["A"]

    def test_off_week_plan_is_not_active_today_but_stays_visible(
        self, enabled, admin_client, employee_client, test_user
    ):
        pid = _rotating_plan_today(admin_client, str(test_user.id), on_week=False, name="B")
        listed = {p["id"]: p for p in employee_client.get(f"{BASE}/plans").json()}
        assert pid in listed  # eingeschaltet → sichtbar, auch in der freien Woche
        assert listed[pid]["active_today"] is False
        assert listed[pid]["in_force_today"] is True
        detail = employee_client.get(f"{BASE}/plans/{pid}")
        assert detail.status_code == 200
        assert detail.json()["rotation_label"].startswith("Im Wechsel: Woche 2 von 2")


# ─── Generator: Pläne in ihrer freien Woche belegen niemanden ────────

_d = date(2026, 7, 1)
TARGET_MONDAY = _d - timedelta(days=_d.weekday())


def _emp(db, username):
    u = User(
        username=username, email=f"{username}@x.de", password_hash=auth_service.hash_password("Test2025!Password"),
        first_name=username, last_name="E", role=UserRole.EMPLOYEE,
        weekly_hours=40.0, vacation_days=30, work_days_per_week=5, is_active=True, tenant_id=DEFAULT_TENANT_ID,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


@pytest.mark.parametrize("other_position, blocked", [(0, True), (1, False)])
def test_generator_ignores_other_plan_in_its_off_week(enabled, admin_client, db, other_position, blocked):
    mfa = _emp(db, f"mfa{other_position}")
    ws = Workstation(tenant_id=DEFAULT_TENANT_ID, name="Tresen")
    db.add(ws)
    db.commit()
    db.add(WorkstationQualification(tenant_id=DEFAULT_TENANT_ID, user_id=mfa.id, workstation_id=ws.id))
    other = ShiftPlan(tenant_id=DEFAULT_TENANT_ID, name="Anderer", is_active=True, created_by=uuid.uuid4(),
                      rotation_weeks=2, rotation_position=other_position, rotation_anchor_date=TARGET_MONDAY)
    target = ShiftPlan(tenant_id=DEFAULT_TENANT_ID, name="Ziel", is_active=False, created_by=uuid.uuid4())
    db.add_all([other, target])
    db.commit()
    o_slot = ShiftSlot(tenant_id=DEFAULT_TENANT_ID, shift_plan_id=other.id, workstation_id=ws.id, weekday=3,
                       start_time=time(13, 0), end_time=time(18, 0), min_staff=1)
    t_slot = ShiftSlot(tenant_id=DEFAULT_TENANT_ID, shift_plan_id=target.id, workstation_id=ws.id, weekday=3,
                       start_time=time(13, 0), end_time=time(18, 0), min_staff=1)
    db.add_all([o_slot, t_slot])
    db.commit()
    db.add(ShiftAssignment(tenant_id=DEFAULT_TENANT_ID, shift_slot_id=o_slot.id, user_id=mfa.id))
    db.commit()
    r = admin_client.post(f"{BASE}/plans/{target.id}/generate",
                          json={"target_monday": TARGET_MONDAY.isoformat(), "mode": "replace"})
    assert r.status_code == 200, r.text
    result = r.json()["generation"]
    assert not result["skipped_slot_ids"], result
    if blocked:
        assert str(t_slot.id) in result["unfilled_slot_ids"]
    else:
        assert result["assigned"] == 1 and result["unfilled_slot_ids"] == []


# ─── PDF-Aushang ─────────────────────────────────────────────────────


def test_pdf_header_names_the_rotation():
    text = _pdf_text(_render(rotation_weeks=2, rotation_label=LABEL, in_force_today=True))
    assert "Im Wechsel: Woche 1 von 2" in text


def test_pdf_off_week_is_not_marked_as_preview():
    text = _pdf_text(_render(active_today=False, in_force_today=True, rotation_weeks=2, rotation_label=LABEL))
    assert "Vorschau" not in text and "Nicht mehr gültig" not in text
    # ohne Rhythmus bleibt der Vermerk (#443 I-1)
    text = _pdf_text(_render(active_today=False, in_force_today=False))
    assert "Vorschau" in text


def test_pdf_renderer_stays_db_free():
    """Der Renderer nimmt den Vermerk aus dem Detail-Dict, keine eigene Abfrage."""
    shift_plan_export_service.generate_plan_pdf(
        {"name": "X", "slots": [], "rotation_label": LABEL, "rotation_weeks": 2, "active_today": True},
        weekdays=[0], workstation_order=[], practice_name=None, generated_on=date(2026, 12, 15),
    )
