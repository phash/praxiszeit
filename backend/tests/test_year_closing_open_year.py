"""calc-01 (R35): Jahresabschluss fuer kuenftige/laufende Jahre.

* kuenftiges Jahr -> 400
* laufendes Jahr -> 409 ohne ``confirm_open_year=true``, mit Flag erlaubt
* abgeschlossenes Jahr unveraendert
* ``GET /year-closing/{year}/preview`` nennt die Zahl manueller Uebertraege Y+1
"""
from datetime import date, datetime

from app.models import YearCarryover
from app.services.timezone_service import today_local
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_year_closing_guards import (  # noqa: F401 (Fixtures)
    _app, _client_as, _make_user, admin, db, default_tenant, emp,
)


def test_future_year_is_rejected(db, default_tenant, admin, emp):
    year = today_local().year + 1
    c = _client_as(db, admin)
    r = c.post(f"/api/admin/year-closing/{year}")
    r2 = c.post(f"/api/admin/year-closing/{year}?confirm_open_year=true")
    _app.dependency_overrides.clear()
    assert r.status_code == 400, r.text
    assert r2.status_code == 400, r2.text
    assert db.query(YearCarryover).count() == 0


def test_current_year_needs_confirmation(db, default_tenant, admin, emp):
    year = today_local().year
    c = _client_as(db, admin)
    r = c.post(f"/api/admin/year-closing/{year}")
    assert r.status_code == 409, r.text
    assert "noch nicht abgelaufen" in r.json()["detail"]
    assert db.query(YearCarryover).count() == 0
    r2 = c.post(f"/api/admin/year-closing/{year}?confirm_open_year=true")
    _app.dependency_overrides.clear()
    assert r2.status_code == 200, r2.text
    assert db.query(YearCarryover).filter(YearCarryover.year == year + 1).count() > 0


def test_past_year_needs_no_confirmation(db, default_tenant, admin, emp):
    r = _client_as(db, admin).post(f"/api/admin/year-closing/{today_local().year - 1}")
    _app.dependency_overrides.clear()
    assert r.status_code == 200, r.text


def test_preview_counts_manual_carryovers(db, default_tenant, admin, emp):
    year = today_local().year
    db.add(YearCarryover(user_id=emp.id, tenant_id=DEFAULT_TENANT_ID, year=year + 1,
                         overtime_hours=1, vacation_days=2, source="manual"))
    db.add(YearCarryover(user_id=admin.id, tenant_id=DEFAULT_TENANT_ID, year=year + 1,
                         overtime_hours=1, vacation_days=2, source="year_closing"))
    emp.created_at = admin.created_at = datetime(year - 1, 1, 2, 12)  # von Anfang an erfasst (#627)
    db.commit()
    c = _client_as(db, admin)
    cur = c.get(f"/api/admin/year-closing/{year}/preview").json()
    past = c.get(f"/api/admin/year-closing/{year - 1}/preview").json()
    fut = c.get(f"/api/admin/year-closing/{year + 1}/preview")
    _app.dependency_overrides.clear()
    assert cur == {"year": year, "next_year": year + 1, "is_open_year": True,
                   "manual_carryover_count": 1, "closing_carryover_count": 1,
                   "open_entry_count": 0, "open_entries": [], "previous_year_open": None,
                   "vacation_start_open_count": 0}
    assert past["is_open_year"] is False and past["manual_carryover_count"] == 0
    assert past["closing_carryover_count"] == 0
    assert fut.status_code == 400


def test_new_closing_replaces_the_old_one_completely(db, default_tenant, admin, emp):
    """Alter Abschluss mit falschen Werten: der neue ersetzt jede seiner Zeilen, auch
    die einer inzwischen deaktivierten Person; je Person bleibt genau ein Übertrag."""
    year = today_local().year - 1
    gone = _make_user(db, "gone1")
    never = _make_user(db, "never1")
    gone.is_active = never.is_active = False
    for u in (emp, gone):
        db.add(YearCarryover(user_id=u.id, tenant_id=DEFAULT_TENANT_ID, year=year + 1,
                             overtime_hours=-955.5, vacation_days=0, source="year_closing"))
    # Von Hand gepflegter Übertrag einer deaktivierten Person gehört keinem Abschluss.
    db.add(YearCarryover(user_id=never.id, tenant_id=DEFAULT_TENANT_ID, year=year + 1,
                         overtime_hours=7, vacation_days=3, source="manual"))
    db.commit()
    r = _client_as(db, admin).post(f"/api/admin/year-closing/{year}")
    _app.dependency_overrides.clear()
    assert r.status_code == 200, r.text
    db.expire_all()
    rows = db.query(YearCarryover).filter(YearCarryover.year == year + 1).all()
    assert sorted(str(x.user_id) for x in rows) == sorted(str(u.id) for u in (admin, emp, gone, never))
    by_user = {x.user_id: x for x in rows}
    assert all(float(by_user[u.id].overtime_hours) == 0 for u in (emp, gone))
    assert float(by_user[never.id].overtime_hours) == 7 and by_user[never.id].source == "manual"
    assert {e["user_id"] for e in r.json()["employees"]} == {str(u.id) for u in (admin, emp, gone)}


def test_closing_another_year_leaves_the_wrong_one_alone(db, default_tenant, admin, emp):
    """Ersetzt wird nur der Abschluss des gewählten Jahres."""
    year = today_local().year
    db.add(YearCarryover(user_id=emp.id, tenant_id=DEFAULT_TENANT_ID, year=year + 1,
                         overtime_hours=-10, vacation_days=0, source="year_closing"))
    db.commit()
    r = _client_as(db, admin).post(f"/api/admin/year-closing/{year - 1}")
    _app.dependency_overrides.clear()
    assert r.status_code == 200, r.text
    row = db.query(YearCarryover).filter(YearCarryover.user_id == emp.id, YearCarryover.year == year + 1).one()
    assert float(row.overtime_hours) == -10
