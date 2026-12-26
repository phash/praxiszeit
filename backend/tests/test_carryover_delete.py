"""„Übertrag löschen“ (R-RF-04, Entscheidung 2026-12-26).

``DELETE /api/admin/users/{id}/carryovers/{year}`` löscht nur einen manuell
eingetragenen Übertrag (``source='manual'``). Überträge aus dem Jahresabschluss
bleiben dem Weg „Jahresabschluss löschen“ vorbehalten (409). Eine eingetragene 0
bleibt ein Startpunkt des Überstundenkontos — erst das Löschen entfernt ihn.
Protokoll über ``admin_change_audit`` (``carryover_delete``), Mandantenfilter,
Hinweis bei abgeschlossenem Jahr, #314-Neuaufteilung (der Anspruch ändert sich).
"""
import uuid
from datetime import date, time

import pytest

from app.models import Absence, TimeEntryAuditLog, User, YearCarryover
from app.models.system_setting import SystemSetting
from app.services import calculation_service as cs
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze

PW = "Kiefernzapfen-73Q-w"


@pytest.fixture
def c(db, default_tenant, test_admin, monkeypatch):
    freeze(monkeypatch, date(2026, 12, 1), time(9, 0))
    cl = admin_client(db, test_admin)
    yield cl
    test_app.dependency_overrides.clear()


def _user(c, name, **kw):
    body = dict(username=name, first_name="Wanda", last_name=name.capitalize(), weekly_hours=40,
                vacation_days=30, work_days_per_week=5, password=PW, role="employee",
                first_work_day="2026-01-01")
    body.update(kw)
    r = c.post("/api/admin/users", json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()["user"]["id"]


def _carry(db, uid, year):
    db.expire_all()
    return db.query(YearCarryover).filter(
        YearCarryover.user_id == uuid.UUID(uid), YearCarryover.year == year).first()


def test_delete_manual_carryover_removes_row_and_logs(db, c):
    uid = _user(c, "cdel")
    r = c.put(f"/api/admin/users/{uid}/carryovers/2026", json={"overtime_hours": 0, "vacation_days": 2})
    assert r.status_code == 200, r.text
    u = db.get(User, uuid.UUID(uid))
    with_carry = cs.get_vacation_account(db, u, 2026)["budget_days"]

    r = c.delete(f"/api/admin/users/{uid}/carryovers/2026")
    assert r.status_code == 200, r.text
    assert _carry(db, uid, 2026) is None
    db.expire_all()
    assert float(cs.get_vacation_account(db, db.get(User, uuid.UUID(uid)), 2026)["budget_days"]) == \
        float(with_carry) - 2
    logs = db.query(TimeEntryAuditLog).filter(
        TimeEntryAuditLog.user_id == uuid.UUID(uid),
        TimeEntryAuditLog.action == "carryover_delete",
    ).all()
    assert len(logs) == 1 and logs[0].new_note is None and "2026" in (logs[0].old_note or "")


def test_delete_restores_state_without_carryover(db, c):
    """0/0 eingetragen ist ein Startpunkt; erst Löschen stellt „kein Übertrag“ her."""
    uid = _user(c, "czero")
    ref = _user(c, "czref")
    u, r_ = db.get(User, uuid.UUID(uid)), db.get(User, uuid.UUID(ref))
    assert c.put(f"/api/admin/users/{uid}/carryovers/2026",
                 json={"overtime_hours": 0, "vacation_days": 0}).status_code == 200
    assert _carry(db, uid, 2026) is not None   # 0 bleibt ein Eintrag (Startpunkt)
    assert c.delete(f"/api/admin/users/{uid}/carryovers/2026").status_code == 200
    db.expire_all()
    assert cs.get_overtime_account(db, u, 2026, 11) == cs.get_overtime_account(db, r_, 2026, 11)
    assert cs.get_vacation_account(db, u, 2026) == cs.get_vacation_account(db, r_, 2026)


def test_year_closing_carryover_is_not_deletable_here(db, c):
    uid = _user(c, "cyc")
    db.add(YearCarryover(user_id=uuid.UUID(uid), tenant_id=DEFAULT_TENANT_ID, year=2026,
                         overtime_hours=5, vacation_days=3, source="year_closing"))
    db.commit()
    r = c.delete(f"/api/admin/users/{uid}/carryovers/2026")
    assert r.status_code == 409, r.text
    assert "Jahresabschluss" in r.json()["detail"]
    assert _carry(db, uid, 2026) is not None


def test_delete_unknown_carryover_is_404(db, c):
    uid = _user(c, "cnone")
    assert c.delete(f"/api/admin/users/{uid}/carryovers/2026").status_code == 404


def test_delete_foreign_tenant_user_is_404(db, c, monkeypatch):
    other_tenant = uuid.uuid4()
    from app.models import Tenant
    db.add(Tenant(id=other_tenant, name="Andere", slug=f"andere-{other_tenant.hex[:6]}"))
    db.flush()
    stranger = User(username="fremd", first_name="F", last_name="R", email=None,
                    password_hash="x", role="employee", weekly_hours=40, tenant_id=other_tenant)
    db.add(stranger)
    db.flush()
    db.add(YearCarryover(user_id=stranger.id, tenant_id=other_tenant, year=2026,
                         overtime_hours=0, vacation_days=1, source="manual"))
    db.commit()
    r = c.delete(f"/api/admin/users/{stranger.id}/carryovers/2026")
    assert r.status_code == 404
    db.expire_all()
    assert db.query(YearCarryover).filter(YearCarryover.user_id == stranger.id).count() == 1


def test_delete_warns_if_year_is_closed(db, c):
    uid = _user(c, "cstale", first_work_day="2025-01-01")
    assert c.put(f"/api/admin/users/{uid}/carryovers/2025",
                 json={"overtime_hours": 0, "vacation_days": 2}).status_code == 200
    db.add(YearCarryover(user_id=uuid.UUID(uid), tenant_id=DEFAULT_TENANT_ID, year=2026,
                         overtime_hours=0, vacation_days=0, source="year_closing"))
    db.commit()
    r = c.delete(f"/api/admin/users/{uid}/carryovers/2025")
    assert r.status_code == 200, r.text
    assert "2025" in (r.json().get("warning") or "")


def test_delete_resplits_closures_314(db, c):
    db.merge(SystemSetting(key="closure_overtime_after_vacation", tenant_id=DEFAULT_TENANT_ID,
                           value="true"))
    db.commit()
    uid = _user(c, "csplit", vacation_days=1, first_work_day="2026-12-01")
    # Budget Dez 2026: 1/12 von 1 Tag ≈ 0,1 → mit Übertrag 3 Tage reichen die drei Schließtage
    assert c.put(f"/api/admin/users/{uid}/carryovers/2026",
                 json={"overtime_hours": 0, "vacation_days": 3}).status_code == 200
    r = c.post("/api/company-closures/", json={"name": "Pause", "start_date": "2026-12-14",
                                               "end_date": "2026-12-16", "counts_as_vacation": True})
    assert r.status_code == 201, r.text

    def types():
        db.expire_all()
        return [a.type.value for a in db.query(Absence).filter(
            Absence.user_id == uuid.UUID(uid)).order_by(Absence.date)]
    assert types() == ["vacation"] * 3
    r = c.delete(f"/api/admin/users/{uid}/carryovers/2026")
    assert r.status_code == 200, r.text
    assert types() == ["overtime"] * 3
    assert "neu aufgeteilt" in (r.json().get("warning") or "")
