"""R1-D-01: § 5 ArbZG (11 h Ruhezeit) als weiche Warnung an ALLEN Schreibwegen.

Bis hierher warnten nur das Einstempeln und der XLS-Import; ein Nachtrag, eine
Verwaltungs-Korrektur oder ein Änderungsantrag mit zu kurzer Ruhezeit lief
ohne Hinweis durch und fiel erst im Bericht „Ruhezeit-Verstöße“ auf. Geprüft
werden beide Richtungen (zum Vortag und zum nächsten Arbeitstag); keine Sperre
(§ 5 Abs. 2 / § 7 erlauben Kürzungen, die Aufzeichnung muss wahr bleiben).
"""
from datetime import time, timedelta

from app.models import TimeEntry
from app.services.rest_time_service import rest_time_warnings
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_issue_499_break_chain import (  # noqa: F401 — Fixtures
    _entry, _freeze_now, admin, client_as, db, default_tenant, employee,
)


def _rest(warnings):
    return [w for w in warnings if w.startswith("REST_TIME_WARNING")]


def _new(d, s, e, **kw):
    return TimeEntry(tenant_id=DEFAULT_TENANT_ID, date=d, start_time=s, end_time=e, **kw)


# ── die eine Prüfung ─────────────────────────────────────────────────────────

def test_backward_rest_below_11h(db, employee, monkeypatch):
    today = _freeze_now(monkeypatch, 20, 0)
    d = today - timedelta(days=10)
    _entry(db, employee, d - timedelta(days=1), time(14), time(23))
    [w] = rest_time_warnings(db, employee, _new(d, time(4), time(8)))
    assert w == (f"REST_TIME_WARNING: Nur 5:00 h Ruhezeit seit dem Arbeitsende am "
                 f"{(d - timedelta(days=1)).strftime('%d.%m.%Y')} um 23:00 (Minimum: 11 h, §5 ArbZG)")


def test_exactly_11h_is_no_warning_10_59_is(db, employee, monkeypatch):
    today = _freeze_now(monkeypatch, 20, 0)
    d = today - timedelta(days=10)
    _entry(db, employee, d - timedelta(days=1), time(8), time(20))
    assert rest_time_warnings(db, employee, _new(d, time(7), time(12))) == []
    [w] = rest_time_warnings(db, employee, _new(d, time(6, 59), time(12)))
    assert "Nur 10:59 h" in w


def test_forward_direction_new_entry_before_existing_day(db, employee, monkeypatch):
    """Gegenrichtung: neuer Eintrag bis 23:00 vor einem Tag, der um 05:00 beginnt."""
    today = _freeze_now(monkeypatch, 20, 0)
    d = today - timedelta(days=10)
    _entry(db, employee, d + timedelta(days=1), time(5), time(12))
    [w] = rest_time_warnings(db, employee, _new(d, time(15), time(23)))
    assert w.startswith("REST_TIME_WARNING: Nur 6:00 h Ruhezeit bis zum Arbeitsbeginn am ")
    assert "um 05:00" in w


def test_split_shift_same_day_is_no_rest_time(db, employee, monkeypatch):
    """Ein Eintrag, der den Tag weder beginnt noch beendet, prüft nichts."""
    today = _freeze_now(monkeypatch, 20, 0)
    d = today - timedelta(days=10)
    _entry(db, employee, d - timedelta(days=1), time(14), time(23))
    _entry(db, employee, d, time(5), time(8))
    _entry(db, employee, d + timedelta(days=1), time(4), time(8))
    _entry(db, employee, d, time(18), time(22))
    assert rest_time_warnings(db, employee, _new(d, time(10), time(12))) == []


def test_raw_stamps_and_auto_closed_end(db, employee, monkeypatch):
    """Rohstempel zählen; das synthetische 23:59 eines automatisch geschlossenen
    Eintrags ist kein Ende (``presence_end``)."""
    today = _freeze_now(monkeypatch, 20, 0)
    d = today - timedelta(days=10)
    prev = _entry(db, employee, d - timedelta(days=1), time(8), time(18))
    prev.raw_end_time, prev.auto_closed = time(23, 59), True
    db.commit()
    assert rest_time_warnings(db, employee, _new(d, time(6), time(12))) == []
    prev.auto_closed = False
    db.commit()
    assert _rest(rest_time_warnings(db, employee, _new(d, time(8), time(12), raw_start_time=time(6))))


def test_exempt_person_gets_no_warning(db, employee, monkeypatch):
    today = _freeze_now(monkeypatch, 20, 0)
    d = today - timedelta(days=10)
    employee.exempt_from_arbzg = True
    db.commit()
    _entry(db, employee, d - timedelta(days=1), time(14), time(23))
    assert rest_time_warnings(db, employee, _new(d, time(4), time(8))) == []


# ── alle Schreibwege ─────────────────────────────────────────────────────────

def test_employee_create_today_warns(db, employee, client_as, monkeypatch):
    today = _freeze_now(monkeypatch, 20, 0)
    _entry(db, employee, today - timedelta(days=1), time(14), time(23, 30))
    r = client_as(employee).post("/api/time-entries/", json={
        "date": today.isoformat(), "start_time": "03:00", "end_time": "08:00", "break_minutes": 0})
    assert r.status_code == 201, r.text
    assert [w[:40] for w in _rest(r.json()["warnings"])] == ["REST_TIME_WARNING: Nur 3:30 h Ruhezeit s"]


def test_employee_update_warns_only_when_presence_changes(db, employee, client_as, monkeypatch):
    today = _freeze_now(monkeypatch, 20, 0)
    _entry(db, employee, today - timedelta(days=1), time(14), time(23, 30))
    e = _entry(db, employee, today, time(9), time(12))
    c = client_as(employee)
    r = c.put(f"/api/time-entries/{e.id}", json={"start_time": "02:30", "end_time": "07:00"})
    assert r.status_code == 200, r.text
    assert len(_rest(r.json()["warnings"])) == 1
    r = c.put(f"/api/time-entries/{e.id}", json={"note": "nur Notiz"})
    assert r.status_code == 200, r.text
    assert _rest(r.json()["warnings"]) == []


def test_admin_create_and_update_warn_both_directions(db, employee, admin, client_as, monkeypatch):
    today = _freeze_now(monkeypatch, 20, 0)
    d = today - timedelta(days=10)
    _entry(db, employee, d, time(14), time(23))
    c = client_as(admin)
    r = c.post(f"/api/admin/users/{employee.id}/time-entries", json={
        "date": (d + timedelta(days=1)).isoformat(), "start_time": "04:00", "end_time": "09:00",
        "break_minutes": 0})
    assert r.status_code == 201, r.text
    assert len(_rest(r.json()["warnings"])) == 1
    # Gegenrichtung beim Bearbeiten: Datumswechsel vor einen Tag mit Beginn 05:00.
    _entry(db, employee, d + timedelta(days=3), time(5), time(12))
    late = _entry(db, employee, d - timedelta(days=3), time(18), time(23, 30))
    r = c.put(f"/api/admin/time-entries/{late.id}", json={"note": "nur Notiz"})
    assert r.status_code == 200, r.text
    assert _rest(r.json()["warnings"]) == []
    r = c.put(f"/api/admin/time-entries/{late.id}", json={"date": (d + timedelta(days=2)).isoformat()})
    assert r.status_code == 200, r.text
    [w] = _rest(r.json()["warnings"])
    assert "Nur 5:30 h Ruhezeit bis zum Arbeitsbeginn" in w and "um 05:00" in w


def test_change_request_submission_and_approval_warn(db, employee, admin, client_as, monkeypatch):
    today = _freeze_now(monkeypatch, 20, 0)
    d = today - timedelta(days=7)
    _entry(db, employee, d - timedelta(days=1), time(14), time(23, 45))
    r = client_as(employee).post("/api/change-requests/", json={
        "request_type": "create", "proposed_date": d.isoformat(),
        "proposed_start_time": "04:00", "proposed_end_time": "09:00",
        "proposed_break_minutes": 0, "reason": "vergessen"})
    assert r.status_code in (200, 201), r.text
    assert [w[:41] for w in _rest(r.json()["warnings"])] == ["REST_TIME_WARNING: Nur 4:15 h Ruhezeit se"]
    r = client_as(admin).post(f"/api/admin/change-requests/{r.json()['id']}/review",
                              json={"action": "approve"})
    assert r.status_code == 200, r.text
    assert len(_rest(r.json()["warnings"])) == 1


def test_change_request_update_warns(db, employee, admin, client_as, monkeypatch):
    today = _freeze_now(monkeypatch, 20, 0)
    d = today - timedelta(days=7)
    _entry(db, employee, d - timedelta(days=1), time(14), time(23, 45))
    e = _entry(db, employee, d, time(9), time(12))
    r = client_as(employee).post("/api/change-requests/", json={
        "request_type": "update", "time_entry_id": str(e.id), "proposed_date": d.isoformat(),
        "proposed_start_time": "05:00", "proposed_end_time": "09:00",
        "proposed_break_minutes": 0, "reason": "falsch erfasst"})
    assert r.status_code in (200, 201), r.text
    assert len(_rest(r.json()["warnings"])) == 1
    r = client_as(admin).post(f"/api/admin/change-requests/{r.json()['id']}/review",
                              json={"action": "approve"})
    assert r.status_code == 200, r.text
    assert len(_rest(r.json()["warnings"])) == 1
