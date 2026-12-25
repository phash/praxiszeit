"""R2-B1-01: Teil-Bearbeitung eines auf 0 h zusammengezogenen Eintrags.

Ein Eintrag ganz vor bzw. hinter der Hülle der Arbeitszeit-Blöcke wird auf 0 h
zusammengezogen (Beginn = Ende = Rohbeginn, Rohstempel bleiben). Schickt eine
Bearbeitung nur Beginn ODER nur Ende, muss das Ergebnis dasselbe sein wie bei
einer Bearbeitung mit beiden Zeiten (und wie die Neuanlage mit denselben
Rohzeiten): beide Seiten aus EINEM Kappungslauf über die Rohstempel. Gilt für
die Bearbeiten-Route der Beschäftigten und die der Verwaltung.

Blöcke Mo–Fr 09:00–12:00, Puffer 15 Minuten → Hülle 08:45–12:15.
"""
from datetime import date, datetime, time

import pytest

import app.routers.time_entries as te
from app.middleware.auth import require_admin
from app.models import TimeEntry
from app.services import timezone_service
from tests.test_endpoints import test_app
from tests.wh_change_helpers import add_row, admin_client, freeze
from tests.work_blocks_fixtures import block_week

_B = [("09:00", "12:00")]
WEEK = block_week(mon=_B, tue=_B, wed=_B, thu=_B, fri=_B)
DAY = date(2026, 10, 20)  # Dienstag


def _at(monkeypatch, d, at=time(18, 0)):
    freeze(monkeypatch, d, at)
    monkeypatch.setattr(te, "_now_local",
                        lambda: datetime.combine(d, at, tzinfo=timezone_service.LOCAL_TZ))


@pytest.fixture
def emp(db, test_user, monkeypatch):
    add_row(db, test_user, date(2026, 1, 1), week=WEEK)
    _at(monkeypatch, DAY)
    c = admin_client(db, test_user)
    del test_app.dependency_overrides[require_admin]
    yield c
    test_app.dependency_overrides.clear()


@pytest.fixture
def adm(db, test_user, test_admin, monkeypatch):
    add_row(db, test_user, date(2026, 1, 1), week=WEEK)
    _at(monkeypatch, DAY)
    c = admin_client(db, test_admin)
    yield c
    test_app.dependency_overrides.clear()


def _s(b):
    return (b["start_time"][:5], b["end_time"][:5], round(float(b["net_hours"]), 2))


def _raw(b):
    return ((b.get("raw_start_time") or "")[:5], (b.get("raw_end_time") or "")[:5])


# (Name, angelegt Beginn/Ende, Bearbeitung, erwartet Beginn/Ende/Netto, erwartet Rohstempel)
CASES = [
    ("vor_nur_ende", ("07:00", "08:00"), {"end_time": "10:00"},
     ("08:45", "10:00", 1.25), ("07:00", "")),
    ("vor_nur_beginn", ("07:00", "08:00"), {"start_time": "06:00"},
     ("06:00", "06:00", 0.0), ("06:00", "08:00")),
    ("nach_nur_beginn", ("13:00", "14:00"), {"start_time": "11:00"},
     ("11:00", "12:15", 1.25), ("", "14:00")),
    ("nach_nur_ende", ("13:00", "14:00"), {"end_time": "15:00"},
     ("13:00", "13:00", 0.0), ("13:00", "15:00")),
    ("vor_beides", ("07:00", "08:00"), {"start_time": "07:00", "end_time": "10:00"},
     ("08:45", "10:00", 1.25), ("07:00", "")),
]


def _check(r2, want, want_raw):
    assert r2.status_code == 200, r2.text
    assert _s(r2.json()) == want
    assert _raw(r2.json()) == want_raw


@pytest.mark.parametrize("name,create,body,want,want_raw", CASES, ids=[c[0] for c in CASES])
def test_employee_partial_update_of_collapsed_entry(emp, name, create, body, want, want_raw):
    r = emp.post("/api/time-entries", json={"date": DAY.isoformat(), "start_time": create[0],
                                            "end_time": create[1], "break_minutes": 0})
    assert r.status_code in (200, 201), r.text
    assert float(r.json()["net_hours"]) == 0.0
    _check(emp.put(f"/api/time-entries/{r.json()['id']}", json=body), want, want_raw)


@pytest.mark.parametrize("name,create,body,want,want_raw", CASES, ids=[c[0] for c in CASES])
def test_admin_partial_update_of_collapsed_entry(adm, test_user, name, create, body, want, want_raw):
    r = adm.post(f"/api/admin/users/{test_user.id}/time-entries",
                 json={"date": DAY.isoformat(), "start_time": create[0],
                       "end_time": create[1], "break_minutes": 0})
    assert r.status_code in (200, 201), r.text
    assert float(r.json()["net_hours"]) == 0.0
    _check(adm.put(f"/api/admin/time-entries/{r.json()['id']}", json=body), want, want_raw)


def test_employee_end_only_on_clamped_entry_keeps_start(emp):
    """Gegenprobe: ein am Beginn gekappter (nicht zusammengezogener) Eintrag
    behält bei „nur Ende“ Beginn und Rohbeginn bitgleich."""
    r = emp.post("/api/time-entries", json={"date": DAY.isoformat(), "start_time": "07:00",
                                            "end_time": "10:00", "break_minutes": 0})
    assert _s(r.json()) == ("08:45", "10:00", 1.25)
    _check(emp.put(f"/api/time-entries/{r.json()['id']}", json={"end_time": "11:00"}),
           ("08:45", "11:00", 2.25), ("07:00", ""))


def test_employee_end_only_collapsed_entry_colliding_start_is_409(emp, db, test_user):
    """Fällt der neu gekappte Beginn auf einen anderen Eintrag des Tages, ist
    das ein 409 (kein Indexfehler), und nichts wird geschrieben."""
    r1 = emp.post("/api/time-entries", json={"date": DAY.isoformat(), "start_time": "08:45",
                                             "end_time": "08:50", "break_minutes": 0})
    assert r1.status_code in (200, 201), r1.text
    r = emp.post("/api/time-entries", json={"date": DAY.isoformat(), "start_time": "07:00",
                                            "end_time": "08:00", "break_minutes": 0})
    assert r.status_code in (200, 201), r.text
    r2 = emp.put(f"/api/time-entries/{r.json()['id']}", json={"end_time": "10:00"})
    assert r2.status_code == 409, r2.text
    db.expire_all()
    e = db.query(TimeEntry).filter(TimeEntry.id == r.json()["id"]).one()
    assert (e.start_time, e.end_time) == (time(7, 0), time(7, 0))
