"""Eintritt vor die älteste Verlaufszeile vorverlegt.

Tage vor der ältesten Verlaufszeile lösen über die User-Zeile (= heutiger
Vertrag) auf. Ohne Lückenzeile rechneten die neu abgedeckten Tage deshalb mit dem
heutigen Vertrag statt mit dem bei Eintritt gültigen. Das Vorverlegen legt eine
Zeile ab dem neuen Eintritt mit dem Vertrag des bisher frühesten gedeckten Tages
an (Hinweis ``BASELINE_ROW_NOTE``), die bisherigen Tage rechnen unverändert."""
import uuid
from datetime import date, time

import pytest

from app.models import User, WorkingHoursChange
from app.services import calculation_service as cs
from app.services.reclamp_audit import BASELINE_ROW_NOTE
from tests.test_endpoints import test_app
from tests.wh_change_helpers import RETRO_REASON, admin_client, freeze

PW = "Kiefernzapfen-73Q-f"


@pytest.fixture
def c(db, default_tenant, test_admin, monkeypatch):
    freeze(monkeypatch, date(2026, 12, 1), time(9, 0))
    cl = admin_client(db, test_admin)
    yield cl
    test_app.dependency_overrides.clear()


def _user(c, name, **kw):
    body = dict(username=name, first_name="Frieda", last_name=name.capitalize(), weekly_hours=30,
                vacation_days=30, work_days_per_week=5, password=PW, role="employee",
                first_work_day="2026-02-01", receives_company_closures=False)
    body.update(kw)
    r = c.post("/api/admin/users", json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()["user"]["id"]


def _raise_to_40(c, uid):
    r = c.post(f"/api/admin/users/{uid}/working-hours-changes", json={
        "effective_from": "2026-11-02", "weekly_hours": 40, "work_days_per_week": 5,
        "use_daily_schedule": False, **RETRO_REASON})
    assert r.status_code == 201, r.text


def _rows(db, uid):
    db.expire_all()
    return [(w.effective_from, float(w.weekly_hours), w.note) for w in db.query(WorkingHoursChange).filter(
        WorkingHoursChange.user_id == uuid.UUID(uid)).order_by(WorkingHoursChange.effective_from)]


def _u(db, uid):
    db.expire_all()
    return db.get(User, uuid.UUID(uid))


def test_new_days_get_contract_of_oldest_row(db, c):
    uid = _user(c, "fearly")
    _raise_to_40(c, uid)
    assert [r[:2] for r in _rows(db, uid)] == [(date(2026, 2, 1), 30.0), (date(2026, 11, 2), 40.0)]
    soll_march = float(cs.get_monthly_target(db, _u(db, uid), 2026, 3))

    r = c.put(f"/api/admin/users/{uid}", json={"first_work_day": "2025-12-01"})
    assert r.status_code == 200, r.text
    rows = _rows(db, uid)
    assert rows[0] == (date(2025, 12, 1), 30.0, BASELINE_ROW_NOTE)
    u = _u(db, uid)
    jan = date(2026, 1, 12)
    assert float(cs.get_daily_target_for_date(u, jan, cs.get_schedule_for_date(db, u, jan))) == 6.0
    assert float(cs.get_monthly_target(db, u, 2026, 3)) == soll_march  # Bestand unverändert


def test_no_row_without_history(db, c):
    uid = _user(c, "fnohist")
    r = c.put(f"/api/admin/users/{uid}", json={"first_work_day": "2025-12-01"})
    assert r.status_code == 200, r.text
    assert _rows(db, uid) == []


def test_later_entry_adds_no_row(db, c):
    uid = _user(c, "flater")
    _raise_to_40(c, uid)
    before = _rows(db, uid)
    r = c.put(f"/api/admin/users/{uid}", json={"first_work_day": "2026-03-01"})
    assert r.status_code == 200, r.text
    assert _rows(db, uid) == before


def test_future_oldest_row_keeps_current_contract(db, c):
    """Älteste Zeile liegt in der Zukunft: vor ihr gilt der heutige Vertrag, also
    bekommen auch die neuen Tage ihn (nicht den künftigen)."""
    uid = _user(c, "ffuture", first_work_day="2026-06-01")
    r = c.post(f"/api/admin/users/{uid}/working-hours-changes", json={
        "effective_from": "2027-01-04", "weekly_hours": 40, "work_days_per_week": 5,
        "use_daily_schedule": False})
    assert r.status_code == 201, r.text
    r = c.put(f"/api/admin/users/{uid}", json={"first_work_day": "2026-01-01"})
    assert r.status_code == 200, r.text
    u = _u(db, uid)
    d = date(2026, 3, 2)
    assert float(cs.get_daily_target_for_date(u, d, cs.get_schedule_for_date(db, u, d))) == 6.0


# ── R5-B1-01/B2-01: Quelle der Basiszeile = Vertrag am bisher frühesten Tag ──
# Die älteste Zeile ist oft die Ankerzeile am Vortag der ersten Änderung — sie
# trägt die Anlagewerte, die am bisherigen Eintritt nie galten.

def _day(db, uid, d):
    u = _u(db, uid)
    return float(cs.get_daily_target_for_date(u, d, cs.get_schedule_for_date(db, u, d)))


@pytest.mark.parametrize("change_from, expected", [("2026-09-07", 4.0), ("2026-09-14", 8.0)])
def test_new_days_get_contract_at_old_entry(db, c, change_from, expected):
    """Änderung genau ab Eintritt (20 h): neue Tage 4,0 h, nicht 8,0 h der
    Anlagewerte; Änderung nach Eintritt: am Eintritt galten noch 40 h."""
    uid = _user(c, f"fentry{change_from[-2:]}", weekly_hours=40, first_work_day="2026-09-07")
    r = c.post(f"/api/admin/users/{uid}/working-hours-changes", json={
        "effective_from": change_from, "weekly_hours": 20, "work_days_per_week": 5,
        "use_daily_schedule": False, **RETRO_REASON})
    assert r.status_code == 201, r.text
    at_entry = _day(db, uid, date(2026, 9, 7))
    assert at_entry == expected
    octo = float(cs.get_monthly_target(db, _u(db, uid), 2026, 10))

    r = c.put(f"/api/admin/users/{uid}", json={"first_work_day": "2026-08-03"})
    assert r.status_code == 200, r.text
    assert _day(db, uid, date(2026, 8, 10)) == at_entry
    assert float(cs.get_monthly_target(db, _u(db, uid), 2026, 10)) == octo  # Bestand unverändert


def test_new_days_keep_rotation_at_old_entry(db, c):
    """#613: galt am bisherigen Eintritt ein Wechsel, läuft er rückwärts weiter."""
    uid = _user(c, "frot", weekly_hours=40, first_work_day="2026-09-07")
    rot = {"anchor": "2026-09-07", "weeks": [{"hours": [5, 0, 0, 0, 0]}, {"hours": [9.75, 0, 0, 0, 0]}]}
    r = c.post(f"/api/admin/users/{uid}/working-hours-changes", json={
        "effective_from": "2026-09-07", "rotation": rot, **RETRO_REASON})
    assert r.status_code == 201, r.text
    r = c.put(f"/api/admin/users/{uid}", json={"first_work_day": "2026-08-03"})
    assert r.status_code == 200, r.text
    assert _day(db, uid, date(2026, 8, 10)) == 5.0    # 4 Wochen vor dem Anker = Woche 1
    assert _day(db, uid, date(2026, 8, 3)) == 9.75    # 5 Wochen vor dem Anker = Woche 2
    assert _day(db, uid, date(2026, 8, 4)) == 0.0


def test_new_days_keep_blocks_at_old_entry(db, c):
    """Blöcke des Vertrags am bisherigen Eintritt werden mit eingefroren."""
    from tests.work_blocks_fixtures import block_week
    uid = _user(c, "fblk", weekly_hours=40, first_work_day="2026-09-07")
    week = block_week(mon=[("08:00", "12:00")], tue=[("08:00", "12:00")])
    r = c.post(f"/api/admin/users/{uid}/working-hours-changes", json={
        "effective_from": "2026-09-07", "blocks": week, **RETRO_REASON})
    assert r.status_code == 201, r.text
    entry_sched = cs.get_schedule_for_date(db, _u(db, uid), date(2026, 9, 7))
    r = c.put(f"/api/admin/users/{uid}", json={"first_work_day": "2026-08-03"})
    assert r.status_code == 200, r.text
    new_sched = cs.get_schedule_for_date(db, _u(db, uid), date(2026, 8, 10))
    assert new_sched.blocks == entry_sched.blocks
    assert _day(db, uid, date(2026, 8, 10)) == 4.0
    assert _day(db, uid, date(2026, 8, 12)) == 0.0
