"""Jahresabschluss: offene Zeiteinträge und veraltete Überträge bleiben nicht still.

* Vorschau und Abschluss nennen Einträge ohne Ende (sie zählen im Übertrag 0 h).
* Schließt PraxisZeit so einen Eintrag nach dem Abschluss selbst, steht der Hinweis
  auf den veralteten Übertrag in der Verwaltungsliste „automatisch geschlossen“.
* Genehmigte Anträge auf Abwesenheiten in einem abgeschlossenen Jahr warnen wie die
  Direktbuchung (Fix #5), ebenso ein geänderter Ein-/Austritt ohne Betriebsferien.
"""
import uuid
from datetime import date, datetime, time

import pytest

import app.routers.time_entries as te
from app.models import Absence, AbsenceType, ChangeRequest, TimeEntry
from app.models.change_request import ChangeRequestStatus, ChangeRequestType
from app.models.vacation_request import VacationRequest, VacationRequestStatus
from app.models.year_carryover import YearCarryover
from app.services import timezone_service
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze

TODAY = date(2027, 1, 5)     # Dienstag
DAY = date(2026, 12, 30)     # Mittwoch im Jahr 2026
WARN = "Jahresabschluss 2026 bereits erfolgt"


@pytest.fixture
def adm(db, test_user, test_admin, monkeypatch):
    freeze(monkeypatch, TODAY, time(7, 30))
    monkeypatch.setattr(te, "_now_local",
                        lambda: datetime.combine(TODAY, time(7, 30), tzinfo=timezone_service.LOCAL_TZ))
    test_user.first_name, test_user.last_name = "Petra", "Schulz"
    test_user.first_work_day = DAY
    # Von Anfang an erfasst: sonst fragt der Abschluss nach dem Urlaub vor dem Start (#627).
    test_user.created_at = test_admin.created_at = datetime(2026, 1, 2, 12)
    db.commit()
    yield admin_client(db, test_admin)
    test_app.dependency_overrides.clear()


def _entry(db, user, d, end=None, tenant_id=DEFAULT_TENANT_ID):
    e = TimeEntry(tenant_id=tenant_id, user_id=user.id, date=d, start_time=time(8, 0),
                  end_time=end, break_minutes=0)
    db.add(e)
    db.commit()
    return e


def _closed(db, *users, year=2026):
    for u in users:
        db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=getattr(u, "id", u), year=year + 1,
                             overtime_hours=0, vacation_days=0, source="year_closing"))
    db.commit()


# ── offene Zeiteinträge ──────────────────────────────────────────────────────

def test_preview_and_closing_name_open_entries(adm, db, test_user):
    _entry(db, test_user, DAY)
    _entry(db, test_user, date(2026, 12, 29), end=time(12, 0))   # hat ein Ende
    _entry(db, test_user, date(2027, 1, 4))                      # anderes Jahr
    _entry(db, test_user, date(2026, 12, 28), tenant_id=uuid.uuid4())  # fremder Mandant

    p = adm.get("/api/admin/year-closing/2026/preview").json()
    assert p["open_entry_count"] == 1
    assert p["open_entries"] == [
        {"user_name": "Petra Schulz", "date": "2026-12-30", "start_time": "08:00"}]

    r = adm.post("/api/admin/year-closing/2026")
    assert r.status_code == 200, r.text   # Hinweis, keine Sperre
    assert "1 Zeiteintrag ohne Ende" in r.json()["warning"]
    assert "Petra Schulz (30.12.2026)" in r.json()["warning"]


def test_open_entry_of_person_without_carryover_is_not_named(adm, db, test_user):
    """Deaktivierte ohne alten Abschluss rechnet der Abschluss nicht mit."""
    test_user.is_active = False
    _entry(db, test_user, DAY)
    assert adm.get("/api/admin/year-closing/2026/preview").json()["open_entry_count"] == 0


def test_closing_without_open_entries_has_no_hint(adm, db, test_user):
    _entry(db, test_user, DAY, end=time(16, 0))
    assert adm.post("/api/admin/year-closing/2026").json()["warning"] is None


def test_closing_hint_shortens_a_long_list(adm, db, test_user):
    for day in range(1, 8):
        _entry(db, test_user, date(2026, 12, day))
    w = adm.post("/api/admin/year-closing/2026").json()["warning"]
    assert "7 Zeiteinträge ohne Ende" in w and "und 2 weitere" in w
    assert "05.12.2026" in w and "06.12.2026" not in w


def test_auto_close_after_closing_is_reported_until_closed_again(adm, db, test_user):
    e = _entry(db, test_user, DAY)
    assert adm.post("/api/admin/year-closing/2026").status_code == 200
    te._close_stale_entry(db, e)
    db.commit()

    def findings():
        rows = adm.get("/api/admin/time-entries/auto-closed").json()
        assert [r["id"] for r in rows] == [str(e.id)]
        return rows[0]["findings"]

    assert any(WARN in f for f in findings())
    # Erneut abgeschlossen: der Übertrag enthält das automatische Ende → kein Hinweis.
    assert adm.post("/api/admin/year-closing/2026").status_code == 200
    assert not any(WARN in f for f in findings())


def test_auto_close_before_closing_is_not_reported(adm, db, test_user):
    e = _entry(db, test_user, DAY)
    te._close_stale_entry(db, e)
    db.commit()
    rows = adm.get("/api/admin/time-entries/auto-closed").json()
    assert not any("Jahresabschluss" in f for f in rows[0]["findings"])
    assert adm.post("/api/admin/year-closing/2026").status_code == 200
    rows = adm.get("/api/admin/time-entries/auto-closed").json()
    assert not any("Jahresabschluss" in f for f in rows[0]["findings"])


# ── Genehmigungen ────────────────────────────────────────────────────────────

def _absence_cr(db, user, kind, typ="vacation", day=DAY, new_day=None):
    kw = {}
    if kind != "create":
        a = Absence(tenant_id=DEFAULT_TENANT_ID, user_id=user.id, date=day, hours=8,
                    type=AbsenceType.VACATION)
        db.add(a)
        db.commit()
        kw = dict(absence_id=a.id, original_date=day, original_absence_type="vacation",
                  original_absence_hours=8)
    if kind != "delete":
        kw.update(proposed_date=new_day or day, proposed_absence_type=typ, proposed_absence_hours=8)
    cr = ChangeRequest(tenant_id=DEFAULT_TENANT_ID, user_id=user.id, entry_kind="absence",
                       request_type=ChangeRequestType(kind), status=ChangeRequestStatus.PENDING,
                       reason="Nachtrag", **kw)
    db.add(cr)
    db.commit()
    return cr


@pytest.fixture
def emp(db, test_user, adm):
    test_user.first_work_day = date(2026, 1, 1)
    db.commit()
    return test_user


CASES = [("create", "vacation"), ("create", "sick"), ("update", "sick"), ("delete", None)]


@pytest.mark.parametrize("kind,typ", CASES)
def test_absence_cr_in_closed_year_warns(adm, db, emp, kind, typ):
    _closed(db, emp)
    cr = _absence_cr(db, emp, kind, typ)
    r = adm.post(f"/api/admin/change-requests/{cr.id}/review", json={"action": "approve"})
    assert r.status_code == 200, r.text
    assert sum(WARN in w for w in r.json()["warnings"]) == 1


@pytest.mark.parametrize("kind,typ", CASES)
def test_absence_cr_bulk_in_closed_year_warns(adm, db, emp, kind, typ):
    _closed(db, emp)
    cr = _absence_cr(db, emp, kind, typ)
    r = adm.post("/api/admin/change-requests/bulk-review",
                 json={"action": "approve", "request_ids": [str(cr.id)]})
    assert r.json()["succeeded"] == 1, r.text
    assert any(WARN in w for w in r.json()["items"][0]["warnings"])


def test_absence_cr_moved_out_of_closed_year_warns(adm, db, emp):
    _closed(db, emp)
    cr = _absence_cr(db, emp, "update", "vacation", new_day=date(2027, 1, 12))
    r = adm.post(f"/api/admin/change-requests/{cr.id}/review", json={"action": "approve"})
    assert r.status_code == 200, r.text
    assert any(WARN in w for w in r.json()["warnings"])


def test_absence_cr_without_closing_or_rejected_does_not_warn(adm, db, emp):
    cr = _absence_cr(db, emp, "create")
    r = adm.post(f"/api/admin/change-requests/{cr.id}/review", json={"action": "approve"})
    assert r.status_code == 200 and not any("Jahresabschluss" in w for w in r.json()["warnings"])
    _closed(db, emp)
    cr = _absence_cr(db, emp, "create", day=date(2026, 12, 29))
    r = adm.post(f"/api/admin/change-requests/{cr.id}/review",
                 json={"action": "reject", "rejection_reason": "nein"})
    assert r.status_code == 200 and r.json()["warnings"] == []


@pytest.mark.parametrize("closed", [True, False])
def test_vacation_request_approval_in_closed_year_warns(adm, db, emp, closed):
    if closed:
        _closed(db, emp)
    vr = VacationRequest(tenant_id=DEFAULT_TENANT_ID, user_id=emp.id, date=DAY,
                         end_date=date(2027, 1, 5), hours=8, absence_type="vacation",
                         status=VacationRequestStatus.PENDING.value)
    db.add(vr)
    db.commit()
    r = adm.post(f"/api/admin/vacation-requests/{vr.id}/review", json={"action": "approve"})
    assert r.status_code == 200, r.text
    assert (WARN in (r.json()["warning"] or "")) is closed


# ── Ein-/Austritt ohne Betriebsferien ────────────────────────────────────────

@pytest.mark.parametrize("change", [{"first_work_day": "2026-10-01"}, {"last_work_day": "2026-11-30"}])
def test_window_change_without_closures_warns(adm, db, emp, change):
    emp.first_work_day = None
    _closed(db, emp)
    r = adm.put(f"/api/admin/users/{emp.id}", json=change)
    assert r.status_code == 200, r.text
    assert WARN in (r.json()["warning"] or "")


def test_window_change_outside_closed_year_does_not_warn(adm, db, emp):
    _closed(db, emp)
    r = adm.put(f"/api/admin/users/{emp.id}", json={"last_work_day": "2027-03-31"})
    assert r.status_code == 200, r.text
    assert r.json()["warning"] is None


def test_window_change_skips_closed_years_before_the_person(adm, db, emp, test_admin):
    """Eintritt nachgetragen: 2025 wurde ohne diese Person abgeschlossen und ändert sich nicht."""
    emp.first_work_day = None
    _closed(db, test_admin, year=2025)
    _closed(db, emp, test_admin)
    r = adm.put(f"/api/admin/users/{emp.id}", json={"first_work_day": "2026-10-01"})
    assert r.status_code == 200, r.text
    assert WARN in r.json()["warning"] and "2025" not in r.json()["warning"]


def test_window_extended_into_closed_year_without_carryover_warns(adm, db, emp, test_admin):
    """Nach dem Abschluss angelegt, Eintritt ins abgeschlossene Jahr vorverlegt: die Person fehlt dort."""
    emp.first_work_day = date(2027, 1, 1)
    _closed(db, test_admin)
    r = adm.put(f"/api/admin/users/{emp.id}", json={"first_work_day": "2026-10-01"})
    assert r.status_code == 200, r.text
    assert WARN in (r.json()["warning"] or "")
