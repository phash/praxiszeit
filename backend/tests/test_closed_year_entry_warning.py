"""R2-F-04: Zeiteintrags-Schreibwege an einem Tag eines abgeschlossenen Jahres.

Ändert sich die Arbeit an einem Tag eines Jahres mit Jahresabschluss
(``YearCarryover`` Y+1, ``source='year_closing'``), ändern sich Ist und am
Misch-Tag die Gutschrift der Abwesenheit (``mixed_day_service.reclamp_days``).
Der eingefrorene Übertrag ist dann veraltet: jede dieser Antworten nennt das
(Fix #5) — gerechnet wird nichts neu.
"""
from datetime import date, datetime, time

import pytest

import app.routers.time_entries as te
from app.models import ChangeRequest, TimeEntry
from app.models.change_request import ChangeRequestStatus, ChangeRequestType
from app.models.year_carryover import YearCarryover
from app.services import timezone_service
from app.services.xls_import_service import ImportedEntry, execute_import
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze

DAY = date(2026, 11, 10)   # Dienstag im abgeschlossenen Jahr 2026
OPEN = date(2027, 1, 12)   # Dienstag im offenen Jahr 2027
TODAY = date(2027, 1, 20)
WARN = "Jahresabschluss 2026 bereits erfolgt"


@pytest.fixture
def adm(db, test_user, test_admin, monkeypatch):
    freeze(monkeypatch, TODAY, time(18, 0))
    monkeypatch.setattr(te, "_now_local",
                        lambda: datetime.combine(TODAY, time(18, 0), tzinfo=timezone_service.LOCAL_TZ))
    db.add(YearCarryover(tenant_id=test_user.tenant_id, user_id=test_user.id, year=2027,
                         overtime_hours=0, vacation_days=0, source="year_closing"))
    db.commit()
    yield admin_client(db, test_admin)
    test_app.dependency_overrides.clear()


def _entry(db, user, d):
    e = TimeEntry(tenant_id=user.tenant_id, user_id=user.id, date=d, start_time=time(8, 0),
                  end_time=time(12, 0), break_minutes=0)
    db.add(e)
    db.commit()
    return e


def _warned(r):
    assert r.status_code in (200, 201), r.text
    return any(WARN in w for w in r.json().get("warnings") or [])


def test_admin_create_in_closed_year_warns(adm, test_user):
    r = adm.post(f"/api/admin/users/{test_user.id}/time-entries",
                 json={"date": DAY.isoformat(), "start_time": "08:00", "end_time": "12:00",
                       "break_minutes": 0})
    assert _warned(r)


def test_admin_create_in_open_year_does_not_warn(adm, test_user):
    r = adm.post(f"/api/admin/users/{test_user.id}/time-entries",
                 json={"date": OPEN.isoformat(), "start_time": "08:00", "end_time": "12:00",
                       "break_minutes": 0})
    assert not _warned(r)


def test_admin_update_in_closed_year_warns(adm, db, test_user):
    e = _entry(db, test_user, DAY)
    assert _warned(adm.put(f"/api/admin/time-entries/{e.id}", json={"end_time": "11:00"}))


def test_admin_delete_in_closed_year_returns_warning(adm, db, test_user):
    e = _entry(db, test_user, DAY)
    r = adm.delete(f"/api/admin/time-entries/{e.id}")
    assert r.status_code == 200, r.text
    assert WARN in r.json()["warning"]


def test_admin_delete_in_open_year_stays_204(adm, db, test_user):
    e = _entry(db, test_user, OPEN)
    assert adm.delete(f"/api/admin/time-entries/{e.id}").status_code == 204


def test_cr_approval_in_closed_year_warns(adm, db, test_user):
    e = _entry(db, test_user, DAY)
    cr = ChangeRequest(
        tenant_id=test_user.tenant_id, user_id=test_user.id, entry_kind="time_entry",
        request_type=ChangeRequestType.UPDATE, status=ChangeRequestStatus.PENDING,
        time_entry_id=e.id, proposed_date=DAY, proposed_start_time=time(8, 0),
        proposed_end_time=time(11, 0), proposed_break_minutes=0, original_date=DAY,
        original_start_time=time(8, 0), original_end_time=time(12, 0),
        original_break_minutes=0, reason="Ende korrigiert")
    db.add(cr)
    db.commit()
    assert _warned(adm.post(f"/api/admin/change-requests/{cr.id}/review", json={"action": "approve"}))


def test_xls_import_in_closed_year_warns(adm, db, test_user, test_admin):
    row = ImportedEntry(date=DAY, start_time=time(8, 0), end_time=time(12, 0), break_minutes=0,
                        note=None, has_conflict=False, arbzg_warnings=[])
    result = execute_import(test_user.id, [row], overwrite=False, db=db, changed_by_id=test_admin.id,
                            filename="t.xls", tenant_id=test_user.tenant_id)
    assert result.imported == 1, result
    assert any(WARN in w for w in result.warnings)
