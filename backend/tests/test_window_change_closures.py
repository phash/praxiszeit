"""Beschäftigungsfenster verschoben, nachdem Betriebsferien eingetragen sind.

Erweitert die Verwaltung Ein- oder Austritt (Eintritt vorverlegt, Austritt nach
hinten), bucht PraxisZeit die Schließtage im neu abgedeckten Zeitraum in
derselben Transaktion nach — mit derselben Buchungslogik wie beim Anlegen der
Schließung (gearbeitete Tage, Tage ohne Soll, ``free``-Sondertage bleiben frei).
Das Ergebnis hängt nicht mehr von der Reihenfolge der Eingaben ab. Abgeschlossene
Jahre werden nur gemeldet. Wird das Fenster verkürzt, fallen Schließtag-Zeilen
außerhalb weg (private Abwesenheiten bleiben)."""
import uuid
from datetime import date, time

import pytest

from app.models import Absence, AbsenceType, TimeEntry, User, YearCarryover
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


def _closure(c, a, b, name="Winterpause"):
    r = c.post("/api/company-closures/", json={"name": name, "start_date": a, "end_date": b,
                                               "counts_as_vacation": True})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _rows(db, uid, lo, hi):
    db.expire_all()
    return [(a.date, a.type.value) for a in db.query(Absence).filter(
        Absence.user_id == uuid.UUID(uid), Absence.date >= lo, Absence.date <= hi,
    ).order_by(Absence.date)]


JAN = (date(2027, 1, 1), date(2027, 1, 31))


@pytest.mark.parametrize("on", [False, True])
def test_later_exit_books_future_closure_days(db, c, on):
    _toggle(db, on)
    uid = _user(c, "wausv", last_work_day="2026-12-31")
    _closure(c, "2027-01-04", "2027-01-08")
    assert _rows(db, uid, *JAN) == []
    ref = _user(c, "wausr", last_work_day="2027-03-31")  # umgekehrte Reihenfolge

    r = c.put(f"/api/admin/users/{uid}", json={"last_work_day": "2027-03-31"})
    assert r.status_code == 200, r.text
    assert _rows(db, uid, *JAN) == _rows(db, ref, *JAN)
    assert len(_rows(db, uid, *JAN)) == 5
    assert "5 Schließtage" in (r.json().get("warning") or "")
    u = db.get(User, uuid.UUID(uid))
    assert float(cs.get_monthly_target(db, u, 2027, 1)) == float(
        cs.get_monthly_target(db, db.get(User, uuid.UUID(ref)), 2027, 1))


def test_earlier_entry_books_future_closure_days(db, c):
    _closure(c, "2027-01-04", "2027-01-08")
    uid = _user(c, "weinv", first_work_day="2027-02-01")
    assert _rows(db, uid, *JAN) == []
    r = c.put(f"/api/admin/users/{uid}", json={"first_work_day": "2026-12-01"})
    assert r.status_code == 200, r.text
    assert [t for _, t in _rows(db, uid, *JAN)] == ["vacation"] * 5


def test_earlier_entry_books_past_closure_in_open_year_except_worked_days(db, c):
    """Vergangene Schließung im offenen Jahr: gebucht, außer an Tagen mit Arbeitszeit."""
    uid = _user(c, "wpast", first_work_day="2026-09-01")
    _closure(c, "2026-08-03", "2026-08-07", name="Sommerpause")
    aug = (date(2026, 8, 1), date(2026, 8, 31))
    assert _rows(db, uid, *aug) == []
    db.add(TimeEntry(user_id=uuid.UUID(uid), tenant_id=DEFAULT_TENANT_ID, date=date(2026, 8, 5),
                     start_time=time(8, 0), end_time=time(12, 0), break_minutes=0))
    db.commit()

    r = c.put(f"/api/admin/users/{uid}", json={"first_work_day": "2026-07-01"})
    assert r.status_code == 200, r.text
    assert [d.day for d, _ in _rows(db, uid, *aug)] == [3, 4, 6, 7]
    assert "4 Schließtage" in r.json()["warning"]


def test_closed_year_is_only_reported(db, c):
    uid = _user(c, "wclosed", first_work_day="2026-01-01")
    _closure(c, "2025-08-04", "2025-08-08", name="Sommerpause 2025")
    db.add(YearCarryover(user_id=uuid.UUID(uid), tenant_id=DEFAULT_TENANT_ID, year=2026,
                         overtime_hours=0, vacation_days=0, source="year_closing"))
    db.commit()

    r = c.put(f"/api/admin/users/{uid}", json={"first_work_day": "2025-01-01"})
    assert r.status_code == 200, r.text
    assert _rows(db, uid, date(2025, 8, 1), date(2025, 8, 31)) == []
    assert "2025" in r.json()["warning"]


@pytest.mark.parametrize("on", [False, True])
def test_shorter_window_drops_closure_rows_outside_keeps_private(db, c, on):
    _toggle(db, on)
    uid = _user(c, "wshort", last_work_day="2027-03-31")
    _closure(c, "2027-01-04", "2027-01-08")
    r = c.post("/api/absences/", json={"user_id": uid, "date": "2027-01-12", "type": "sick", "hours": 8})
    assert r.status_code == 201, r.text
    assert len(_rows(db, uid, *JAN)) == 6

    r = c.put(f"/api/admin/users/{uid}", json={"last_work_day": "2026-12-31"})
    assert r.status_code == 200, r.text
    assert _rows(db, uid, *JAN) == [(date(2027, 1, 12), AbsenceType.SICK.value)]
    assert "neu aufgeteilt" not in (r.json().get("warning") or "")


def test_unchanged_window_changes_nothing(db, c):
    uid = _user(c, "wsame", last_work_day="2027-03-31")
    _closure(c, "2027-01-04", "2027-01-08")
    before = _rows(db, uid, *JAN)
    r = c.put(f"/api/admin/users/{uid}", json={"last_work_day": "2027-03-31", "first_name": "Wilma"})
    assert r.status_code == 200, r.text
    assert _rows(db, uid, *JAN) == before
    assert r.json().get("warning") is None


def test_non_participant_gets_nothing(db, c):
    uid = _user(c, "wnone", last_work_day="2026-12-31", receives_company_closures=False)
    _closure(c, "2027-01-04", "2027-01-08")
    r = c.put(f"/api/admin/users/{uid}", json={"last_work_day": "2027-03-31"})
    assert r.status_code == 200, r.text
    assert _rows(db, uid, *JAN) == []


# ── R5-B2-02: Anlegen mit vergangenem Eintritt = Vorverlegen ─────────────────
AUG = (date(2026, 8, 1), date(2026, 8, 31))


@pytest.mark.parametrize("on", [False, True])
def test_create_with_past_entry_books_like_moving_the_entry(db, c, on):
    """Gleicher Endzustand unabhängig von der Reihenfolge: Person nach einer
    vergangenen Schließung (offenes Jahr) anlegen = Eintritt später vorverlegen."""
    _toggle(db, on)
    _closure(c, "2026-08-03", "2026-08-07", name="Sommerpause")
    moved = _user(c, "wcrmv", first_work_day="2026-09-01")
    r = c.put(f"/api/admin/users/{moved}", json={"first_work_day": "2026-07-01"})
    assert r.status_code == 200, r.text

    body = dict(username="wcrdi", first_name="Wanda", last_name="Direkt", weekly_hours=40,
                vacation_days=30, work_days_per_week=5, password=PW, role="employee",
                first_work_day="2026-07-01")
    r = c.post("/api/admin/users", json=body)
    assert r.status_code in (200, 201), r.text
    direct = r.json()["user"]["id"]
    assert "5 Schließtage" in (r.json().get("warning") or "")
    assert _rows(db, direct, *AUG) == _rows(db, moved, *AUG)
    assert [t for _, t in _rows(db, direct, *AUG)] == ["vacation"] * 5
    for uid in (direct, moved):
        assert float(cs.get_monthly_target(db, db.get(User, uuid.UUID(uid)), 2026, 8)) == float(
            cs.get_monthly_target(db, db.get(User, uuid.UUID(moved)), 2026, 8))


def test_create_with_past_entry_closed_year_only_reported(db, c):
    _closure(c, "2025-08-04", "2025-08-08", name="Sommerpause 2025")
    ref = _user(c, "wcrclref", first_work_day="2025-01-01")
    db.add(YearCarryover(user_id=uuid.UUID(ref), tenant_id=DEFAULT_TENANT_ID, year=2026,
                         overtime_hours=0, vacation_days=0, source="year_closing"))
    db.commit()
    db.query(Absence).filter(Absence.user_id == uuid.UUID(ref)).delete()
    db.commit()
    body = dict(username="wcrcl", first_name="Wanda", last_name="Zu", weekly_hours=40,
                vacation_days=30, work_days_per_week=5, password=PW, role="employee",
                first_work_day="2025-01-01")
    r = c.post("/api/admin/users", json=body)
    assert r.status_code in (200, 201), r.text
    uid = r.json()["user"]["id"]
    assert _rows(db, uid, date(2025, 8, 1), date(2025, 8, 31)) == []
    assert "2025" in (r.json().get("warning") or "")


def test_create_with_future_entry_unchanged(db, c):
    """Eintritt heute oder später: nur die bisherige Aufnahme in laufende und
    künftige Betriebsferien (#290), kein Hinweis."""
    _closure(c, "2026-08-03", "2026-08-07", name="Sommerpause")
    _closure(c, "2027-01-04", "2027-01-08")
    body = dict(username="wcrfu", first_name="Wanda", last_name="Bald", weekly_hours=40,
                vacation_days=30, work_days_per_week=5, password=PW, role="employee",
                first_work_day="2026-12-01")
    r = c.post("/api/admin/users", json=body)
    assert r.status_code in (200, 201), r.text
    uid = r.json()["user"]["id"]
    assert _rows(db, uid, *AUG) == []
    assert len(_rows(db, uid, *JAN)) == 5
    assert r.json().get("warning") is None


# ── R5-C-03/R5-B3: Hinweis auf entfernte Schließtage; R5-E1-02 Protokoll ─────
def _closure_audit(db, uid):
    from app.models import TimeEntryAuditLog
    db.expire_all()
    return [(r.action, r.changed_by is not None) for r in db.query(TimeEntryAuditLog).filter(
        TimeEntryAuditLog.user_id == uuid.UUID(uid),
        TimeEntryAuditLog.source == "company_closure",
    ).order_by(TimeEntryAuditLog.created_at)]


def test_shorter_window_reports_removed_days_and_logs_at_person(db, c, test_admin):
    uid = _user(c, "wshrep", last_work_day="2027-03-31")
    _closure(c, "2027-01-04", "2027-01-08")
    r = c.put(f"/api/admin/users/{uid}", json={"last_work_day": "2026-12-31"})
    assert r.status_code == 200, r.text
    assert "entfernt: 5 Schließtage" in (r.json().get("warning") or "")
    assert ("delete", True) in _closure_audit(db, uid)


def test_rebooking_logs_at_person(db, c):
    uid = _user(c, "wrblog", first_work_day="2026-09-01")
    _closure(c, "2026-08-03", "2026-08-07", name="Sommerpause")
    r = c.put(f"/api/admin/users/{uid}", json={"first_work_day": "2026-07-01"})
    assert r.status_code == 200, r.text
    assert ("create", True) in _closure_audit(db, uid)
