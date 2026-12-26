"""Teilnahme an Betriebsferien nachträglich umschalten (R-RF-02, Entscheidung 2026-12-26).

- **Aus** (``receives_company_closures`` True → False): künftige gebuchte
  Schließtage (Datum > heute) der Person fallen weg, heutige und vergangene
  bleiben. Nur echte Schließtags-Buchungen (``closure_id``), nie Privaturlaub.
  Sammelzeile im Protokoll der Person, Hinweis in der Antwort, #314-Neuaufteilung.
- **An** (False → True): alle Schließtage offener Jahre im Beschäftigungsfenster
  werden gebucht, auch vergangene — wie beim Anlegen einer Person mit
  vergangenem Eintritt. Abgeschlossene Jahre nur Hinweis. Vorhandene
  Abwesenheiten und Tage mit Arbeitszeit bleiben unangetastet.
"""
import uuid
from datetime import date, time

import pytest

from app.models import Absence, AbsenceType, TimeEntry, TimeEntryAuditLog, YearCarryover
from app.models.system_setting import SystemSetting
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze

PW = "Kiefernzapfen-73Q-w"
TODAY = date(2026, 12, 1)


@pytest.fixture
def c(db, default_tenant, test_admin, monkeypatch):
    freeze(monkeypatch, TODAY, time(9, 0))
    cl = admin_client(db, test_admin)
    yield cl
    test_app.dependency_overrides.clear()


def _toggle(db, on: bool):
    db.merge(SystemSetting(key="closure_overtime_after_vacation", tenant_id=DEFAULT_TENANT_ID,
                           value="true" if on else "false"))
    db.commit()


def _user(c, name, **kw):
    body = dict(username=name, first_name="Wanda", last_name=name.capitalize(), weekly_hours=40,
                vacation_days=30, work_days_per_week=5, password=PW, role="employee",
                first_work_day="2026-01-01")
    body.update(kw)
    r = c.post("/api/admin/users", json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()["user"]["id"]


def _closure(c, a, b, name="Pause"):
    r = c.post("/api/company-closures/", json={"name": name, "start_date": a, "end_date": b,
                                               "counts_as_vacation": True})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _rows(db, uid, lo=date(2025, 1, 1), hi=date(2027, 12, 31)):
    db.expire_all()
    return [(a.date, a.type.value, a.closure_id is not None) for a in db.query(Absence).filter(
        Absence.user_id == uuid.UUID(uid), Absence.date >= lo, Absence.date <= hi,
    ).order_by(Absence.date)]


def _closure_audit(db, uid, action):
    db.expire_all()
    return db.query(TimeEntryAuditLog).filter(
        TimeEntryAuditLog.user_id == uuid.UUID(uid),
        TimeEntryAuditLog.source == "company_closure",
        TimeEntryAuditLog.action == action,
    ).all()


# --- Teilnahme aus -------------------------------------------------------------

@pytest.mark.parametrize("on", [False, True])
def test_participation_off_drops_future_closure_days_only(db, c, on):
    _toggle(db, on)
    uid = _user(c, "toff")
    _closure(c, "2026-11-23", "2026-12-04", name="Herbstpause")   # vergangen + heute + künftig
    _closure(c, "2027-01-04", "2027-01-08", name="Winterpause")
    # Privaturlaub an einem künftigen Tag bleibt
    r = c.post("/api/absences/", json={"user_id": uid, "date": "2027-01-12", "type": "vacation",
                                       "hours": 8})
    assert r.status_code == 201, r.text
    assert len([x for x in _rows(db, uid) if x[2]]) == 15

    r = c.put(f"/api/admin/users/{uid}", json={"receives_company_closures": False})
    assert r.status_code == 200, r.text

    rows = _rows(db, uid)
    closure_days = [d for d, _, is_cl in rows if is_cl]
    # bis einschließlich heute (01.12.) bleibt alles stehen, danach nichts
    assert closure_days == [date(2026, 11, d) for d in (23, 24, 25, 26, 27, 30)] + [date(2026, 12, 1)]
    assert (date(2027, 1, 12), AbsenceType.VACATION.value, False) in rows
    warning = r.json().get("warning") or ""
    assert "8 Schließtage" in warning and "entfernt" in warning
    # Sammelzeile je Schließung im Protokoll der Person
    notes = sorted(a.old_note for a in _closure_audit(db, uid, "delete"))
    assert len(notes) == 2
    assert any("Herbstpause" in n and "3 generierte" in n for n in notes)
    assert any("Winterpause" in n and "5 generierte" in n for n in notes)


def test_participation_off_then_on_restores_bookings(db, c):
    uid = _user(c, "toffon")
    _closure(c, "2027-01-04", "2027-01-08")
    before = _rows(db, uid)
    assert c.put(f"/api/admin/users/{uid}", json={"receives_company_closures": False}).status_code == 200
    assert [x for x in _rows(db, uid) if x[2]] == []
    r = c.put(f"/api/admin/users/{uid}", json={"receives_company_closures": True})
    assert r.status_code == 200, r.text
    assert _rows(db, uid) == before


def test_participation_unchanged_touches_nothing(db, c):
    uid = _user(c, "tsame")
    _closure(c, "2027-01-04", "2027-01-08")
    before = _rows(db, uid)
    r = c.put(f"/api/admin/users/{uid}", json={"receives_company_closures": True, "first_name": "Wilma"})
    assert r.status_code == 200, r.text
    assert _rows(db, uid) == before
    assert not r.json().get("warning")


# --- Teilnahme an --------------------------------------------------------------

@pytest.mark.parametrize("on", [False, True])
def test_participation_on_books_past_days_of_open_years(db, c, on):
    _toggle(db, on)
    uid = _user(c, "ton", receives_company_closures=False)
    _closure(c, "2026-08-03", "2026-08-07", name="Sommerpause")      # vergangen, offenes Jahr
    _closure(c, "2027-01-04", "2027-01-08", name="Winterpause")      # künftig
    # gearbeiteter Tag und vorhandene Abwesenheit werden nicht überschrieben
    db.add(TimeEntry(user_id=uuid.UUID(uid), tenant_id=DEFAULT_TENANT_ID, date=date(2026, 8, 5),
                     start_time=time(8, 0), end_time=time(12, 0), break_minutes=0))
    db.commit()
    r = c.post("/api/absences/", json={"user_id": uid, "date": "2026-08-06", "type": "sick", "hours": 8})
    assert r.status_code == 201, r.text
    assert [x for x in _rows(db, uid) if x[2]] == []

    r = c.put(f"/api/admin/users/{uid}", json={"receives_company_closures": True})
    assert r.status_code == 200, r.text

    aug = _rows(db, uid, date(2026, 8, 1), date(2026, 8, 31))
    assert [(d.day, t, cl) for d, t, cl in aug] == [
        (3, "vacation", True), (4, "vacation", True), (6, "sick", False), (7, "vacation", True)]
    assert len(_rows(db, uid, date(2027, 1, 1), date(2027, 1, 31))) == 5
    warning = r.json().get("warning") or ""
    assert "8 Schließtage" in warning and "nachgebucht" in warning
    notes = [a.new_note for a in _closure_audit(db, uid, "create")]
    assert any("Sommerpause" in n and "3 Abwesenheit" in n for n in notes)
    assert any("Winterpause" in n and "5 Abwesenheit" in n for n in notes)


def test_participation_on_matches_creating_the_person_with_participation(db, c):
    """Reihenfolge egal: Teilnahme nachträglich an = Person gleich mit Teilnahme angelegt."""
    _closure(c, "2026-08-03", "2026-08-07")
    _closure(c, "2026-12-21", "2027-01-08")
    late = _user(c, "tlate", receives_company_closures=False)
    r = c.put(f"/api/admin/users/{late}", json={"receives_company_closures": True})
    assert r.status_code == 200, r.text
    ref = _user(c, "tref")
    assert _rows(db, late) == _rows(db, ref)


def test_participation_on_respects_employment_window(db, c):
    _closure(c, "2026-08-03", "2026-08-07")
    _closure(c, "2027-01-04", "2027-01-08")
    uid = _user(c, "twin", receives_company_closures=False, first_work_day="2026-09-01",
                last_work_day="2026-12-31")
    r = c.put(f"/api/admin/users/{uid}", json={"receives_company_closures": True})
    assert r.status_code == 200, r.text
    assert _rows(db, uid) == []


def test_participation_on_closed_year_is_only_reported(db, c):
    uid = _user(c, "tclosed", receives_company_closures=False, first_work_day="2025-01-01")
    _closure(c, "2025-08-04", "2025-08-08", name="Sommerpause 2025")
    db.add(YearCarryover(user_id=uuid.UUID(uid), tenant_id=DEFAULT_TENANT_ID, year=2026,
                         overtime_hours=0, vacation_days=0, source="year_closing"))
    db.commit()
    r = c.put(f"/api/admin/users/{uid}", json={"receives_company_closures": True})
    assert r.status_code == 200, r.text
    assert _rows(db, uid, date(2025, 1, 1), date(2025, 12, 31)) == []
    assert "2025" in (r.json().get("warning") or "")


def test_participation_on_inactive_person_books_nothing(db, c):
    uid = _user(c, "tinact", receives_company_closures=False)
    _closure(c, "2027-01-04", "2027-01-08")
    assert c.delete(f"/api/admin/users/{uid}").status_code in (200, 204)
    r = c.put(f"/api/admin/users/{uid}", json={"receives_company_closures": True})
    assert r.status_code == 200, r.text
    assert _rows(db, uid) == []


def test_participation_on_without_first_work_day_books_like_creating(db, c):
    """Prüferfund M1: ohne ersten Arbeitstag bucht das Anlegen nur laufende und künftige
    Schließungen (#290) — das nachträgliche Einschalten muss dasselbe tun, sonst hängt das
    Ergebnis von der Reihenfolge ab (vergangene Jahre ohne bekannten Eintritt)."""
    _closure(c, "2025-08-04", "2025-08-08", name="Sommer 2025")
    _closure(c, "2026-08-03", "2026-08-07", name="Sommer 2026")
    _closure(c, "2027-01-04", "2027-01-08", name="Winter")
    late = _user(c, "tnofirst", receives_company_closures=False, first_work_day=None)
    r = c.put(f"/api/admin/users/{late}", json={"receives_company_closures": True})
    assert r.status_code == 200, r.text
    ref = _user(c, "tnofirstref", first_work_day=None)
    assert _rows(db, late) == _rows(db, ref)
    assert [d.year for d, *_ in _rows(db, late)] == [2027] * 5
