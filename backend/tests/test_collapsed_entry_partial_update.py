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


# ── weitere Wege und Regeln (R2-B1-01, Gegenprüfung) ─────────────────────

def _collapsed(db, user, **kw):
    """Zusammengezogener Eintrag 07:00–08:00 vor der Hülle (gespeichert 07:00–07:00)."""
    e = TimeEntry(tenant_id=user.tenant_id, user_id=user.id, date=DAY,
                  start_time=time(7, 0), end_time=time(7, 0), raw_start_time=time(7, 0),
                  raw_end_time=time(8, 0), break_minutes=0, uncredited_minutes=0,
                  clamp_grace_minutes=kw.pop("clamp_grace_minutes", 15), **kw)
    db.add(e)
    db.commit()
    return e


def test_admin_end_only_collapsed_entry_colliding_start_is_409(adm, db, test_user):
    """Admin-Route: der neu gekappte Beginn (08:45) trifft einen anderen Eintrag → 409."""
    other = TimeEntry(tenant_id=test_user.tenant_id, user_id=test_user.id, date=DAY,
                      start_time=time(8, 45), end_time=time(8, 50), break_minutes=0)
    db.add(other)
    db.commit()
    e = _collapsed(db, test_user)
    r = adm.put(f"/api/admin/time-entries/{e.id}", json={"end_time": "10:00"})
    assert r.status_code == 409, r.text
    db.expire_all()
    e = db.get(TimeEntry, e.id)
    assert (e.start_time, e.end_time) == (time(7, 0), time(7, 0))


def test_employee_partial_update_uses_the_entry_grace(emp, db, test_user):
    """E80: die Neukappung nimmt den gespeicherten Puffer des Eintrags (30),
    nicht den aktuellen des Mandanten (15) — auch für die nicht geschickte Seite."""
    e = _collapsed(db, test_user, clamp_grace_minutes=30)
    _check(emp.put(f"/api/time-entries/{e.id}", json={"end_time": "10:00"}),
           ("08:30", "10:00", 1.5), ("07:00", ""))


def test_admin_grace_of_entry(adm, db, test_user):
    e = _collapsed(db, test_user, clamp_grace_minutes=30)
    _check(adm.put(f"/api/admin/time-entries/{e.id}", json={"end_time": "10:00"}),
           ("08:30", "10:00", 1.5), ("07:00", ""))


def test_employee_end_only_audit_row_names_both_written_sides(emp, db, test_user):
    """Die Protokollzeile nennt das tatsächlich geschriebene Paar."""
    from app.models.time_entry_audit_log import TimeEntryAuditLog
    e = _collapsed(db, test_user)
    _check(emp.put(f"/api/time-entries/{e.id}", json={"end_time": "10:00"}),
           ("08:45", "10:00", 1.25), ("07:00", ""))
    db.expire_all()
    row = (db.query(TimeEntryAuditLog)
           .filter(TimeEntryAuditLog.time_entry_id == e.id, TimeEntryAuditLog.action == "update")
           .order_by(TimeEntryAuditLog.chain_seq.desc()).first())
    assert row is not None
    assert (row.old_start_time, row.old_end_time) == (time(7, 0), time(7, 0))
    assert (row.new_start_time, row.new_end_time) == (time(8, 45), time(10, 0))


def test_admin_start_only_on_auto_closed_entry_keeps_flag_and_raw_end(adm, db, test_user):
    """auto_closed: ein Teil-PUT nur mit Beginn ist keine Ende-Korrektur —
    Kennzeichen und synthetisches Rohende 23:59 bleiben, das wirksame Ende auch."""
    e = TimeEntry(tenant_id=test_user.tenant_id, user_id=test_user.id, date=DAY,
                  start_time=time(10, 0), end_time=time(12, 15), raw_start_time=None,
                  raw_end_time=time(23, 59), break_minutes=0, uncredited_minutes=0,
                  clamp_grace_minutes=15, auto_closed=True)
    db.add(e)
    db.commit()
    r = adm.put(f"/api/admin/time-entries/{e.id}", json={"start_time": "09:30"})
    assert r.status_code == 200, r.text
    db.expire_all()
    e = db.get(TimeEntry, e.id)
    assert (e.start_time, e.end_time, e.raw_end_time, e.auto_closed) == (
        time(9, 30), time(12, 15), time(23, 59), True)


def test_cr_update_approval_of_collapsed_entry_clamps_like_a_new_entry(adm, db, test_user):
    """Antragsgenehmigung (UPDATE) schreibt beide Seiten aus einem Lauf."""
    from app.models import ChangeRequest
    from app.models.change_request import ChangeRequestStatus, ChangeRequestType
    e = _collapsed(db, test_user)
    cr = ChangeRequest(
        tenant_id=test_user.tenant_id, user_id=test_user.id, entry_kind="time_entry",
        request_type=ChangeRequestType.UPDATE, status=ChangeRequestStatus.PENDING,
        time_entry_id=e.id, proposed_date=DAY, proposed_start_time=time(7, 0),
        proposed_end_time=time(10, 0), proposed_break_minutes=0, original_date=DAY,
        original_start_time=time(7, 0), original_end_time=time(7, 0),
        original_break_minutes=0, reason="Ende vergessen")
    db.add(cr)
    db.commit()
    r = adm.post(f"/api/admin/change-requests/{cr.id}/review", json={"action": "approve"})
    assert r.status_code == 200, r.text
    db.expire_all()
    e = db.get(TimeEntry, e.id)
    assert (e.start_time, e.end_time, e.raw_start_time, e.raw_end_time) == (
        time(8, 45), time(10, 0), time(7, 0), None)


def test_xls_overwrite_of_collapsed_entry_clamps_like_a_new_entry(db, test_user, test_admin, monkeypatch):
    """XLS-Überschreiben schreibt beide Seiten aus den Zeiten der Datei."""
    from app.services.xls_import_service import ImportedEntry, execute_import
    add_row(db, test_user, date(2026, 1, 1), week=WEEK)
    _at(monkeypatch, DAY)
    e = _collapsed(db, test_user)
    row = ImportedEntry(date=DAY, start_time=time(7, 0), end_time=time(10, 0), break_minutes=0,
                        note=None, has_conflict=True, arbzg_warnings=[])
    result = execute_import(test_user.id, [row], overwrite=True, db=db, changed_by_id=test_admin.id,
                            filename="t.xls", tenant_id=test_user.tenant_id)
    assert (result.imported, result.overwritten) == (0, 1), result
    db.expire_all()
    e = db.get(TimeEntry, e.id)
    assert (e.start_time, e.end_time, e.raw_start_time) == (time(8, 45), time(10, 0), time(7, 0))
