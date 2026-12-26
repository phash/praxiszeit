"""Misch-Tag (Abwesenheit + Zeiteintrag am selben Tag): jede Änderung der
Arbeits-Seite klemmt die Gutschrift der Abwesenheit neu (R1-B2-E2,
BERECHNUNGEN „Misch-Tage": hours = min(Tagessoll, Tagessoll − Σ Netto)).

Bis 1.28.2 taten das nur das Buchen der Abwesenheit, die Arbeitszeit-Änderung
und das Anerkennen. Beispiel aus der Prüfung: Tagessoll 8 h, Eintrag 08–14 Uhr,
Krankmeldung mit ``keep_time_entries`` (Gutschrift 2 h), danach das Ende auf
09:00 korrigiert → Krank blieb 2 h, Tagessaldo −5 h.
"""
from datetime import date, datetime, time

import pytest

import app.routers.time_entries as te
from app.models import Absence, AbsenceType, ChangeRequest, TimeEntry, TimeEntryAuditLog
from app.models.change_request import ChangeRequestStatus, ChangeRequestType
from app.services import calculation_service as cs, mixed_day_service
from app.services.timezone_service import LOCAL_TZ
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import (  # noqa: F401 — Fixtures
    _db_session, admin_client, admin_user, employee_client, employee_user, tenant,
)
from tests.wh_change_helpers import freeze

DAY = date(2026, 12, 1)      # Dienstag, Tagessoll 8 h (40 h / 5 Tage)
TODAY = date(2026, 12, 3)    # Donnerstag


@pytest.fixture(autouse=True)
def _clock(monkeypatch):
    freeze(monkeypatch, TODAY, time(20, 0))
    monkeypatch.setattr(te, "_today_local", lambda: TODAY)
    monkeypatch.setattr(te, "_now_local", lambda: datetime.combine(TODAY, time(20, 0), tzinfo=LOCAL_TZ))


def _entry(db, user, d, start, end):
    e = TimeEntry(tenant_id=DEFAULT_TENANT_ID, user_id=user.id, date=d, start_time=start,
                  end_time=end, break_minutes=0)
    db.add(e)
    db.commit()
    return e


def _sick(client, user, d, keep=True):
    r = client.post("/api/absences/", json={"user_id": str(user.id), "date": d.isoformat(),
                                            "type": "sick", "hours": 8, "keep_time_entries": keep})
    assert r.status_code == 201, r.text
    return r.json()[0]["hours"]


def _sick_row(db, user, d, hours):
    """Wie ``_sick`` mit ``keep_time_entries`` gebucht (Gutschrift = Rest), direkt
    in der Datenbank — in den Tests mit ``employee_client`` ist die App auf die
    beschäftigte Person eingestellt."""
    db.add(Absence(tenant_id=DEFAULT_TENANT_ID, user_id=user.id, date=d, type=AbsenceType.SICK,
                   hours=hours, half_day=False))
    db.commit()


def _sick_hours(db, user, d):
    db.expire_all()
    return float(db.query(Absence).filter(Absence.user_id == user.id, Absence.date == d).one().hours)


def _day_saldo(db, user, d):
    db.expire_all()
    return cs.get_range_actual(db, user, d, d) - cs.get_range_target(db, user, d, d)


def _mixed_rows(db):
    return db.query(TimeEntryAuditLog).filter(
        TimeEntryAuditLog.new_note.like(f"%{mixed_day_service.MIXED_DAY_EDIT_TRIGGER}%")).all()


def test_admin_shortening_raises_the_credit(_db_session, employee_user, admin_client):
    db, u = _db_session, employee_user
    e = _entry(db, u, DAY, time(8), time(14))
    assert _sick(admin_client, u, DAY) == 2.0
    r = admin_client.put(f"/api/admin/time-entries/{e.id}", json={
        "date": DAY.isoformat(), "start_time": "08:00", "end_time": "09:00", "break_minutes": 0,
        "change_reason": "Ende korrigiert"})
    assert r.status_code == 200, r.text
    assert _sick_hours(db, u, DAY) == 7.0
    assert _day_saldo(db, u, DAY) == 0
    [row] = _mixed_rows(db)
    assert (row.source, row.old_note) == ("manual", "Krank 2,0 h")
    assert row.new_note.startswith("Krank 7,0 h — ")
    assert (row.old_date, row.new_date, row.time_entry_id) == (DAY, DAY, None)


def test_admin_lengthening_lowers_the_credit(_db_session, employee_user, admin_client):
    db, u = _db_session, employee_user
    e = _entry(db, u, DAY, time(8), time(10))
    assert _sick(admin_client, u, DAY) == 6.0
    r = admin_client.put(f"/api/admin/time-entries/{e.id}", json={
        "date": DAY.isoformat(), "start_time": "08:00", "end_time": "13:00", "break_minutes": 0,
        "change_reason": "Ende korrigiert"})
    assert r.status_code == 200, r.text
    assert _sick_hours(db, u, DAY) == 3.0
    assert _day_saldo(db, u, DAY) == 0


def test_admin_date_move_reclamps_both_days(_db_session, employee_user, admin_client):
    db, u = _db_session, employee_user
    e = _entry(db, u, DAY, time(8), time(12))
    assert _sick(admin_client, u, DAY) == 4.0
    target = date(2026, 12, 2)
    assert _sick(admin_client, u, target, keep=True) == 8.0
    r = admin_client.put(f"/api/admin/time-entries/{e.id}", json={
        "date": target.isoformat(), "start_time": "08:00", "end_time": "12:00", "break_minutes": 0,
        "change_reason": "falscher Tag"})
    assert r.status_code == 200, r.text
    assert (_sick_hours(db, u, DAY), _sick_hours(db, u, target)) == (8.0, 4.0)


def test_admin_create_on_sick_day_lowers_the_credit(_db_session, employee_user, admin_client):
    db, u = _db_session, employee_user
    assert _sick(admin_client, u, DAY, keep=False) == 8.0
    r = admin_client.post(f"/api/admin/users/{u.id}/time-entries", json={
        "date": DAY.isoformat(), "start_time": "08:00", "end_time": "10:00", "break_minutes": 0})
    assert r.status_code in (200, 201), r.text
    assert _sick_hours(db, u, DAY) == 6.0
    assert _day_saldo(db, u, DAY) == 0


def test_admin_delete_restores_the_full_credit(_db_session, employee_user, admin_client):
    db, u = _db_session, employee_user
    e = _entry(db, u, DAY, time(8), time(14))
    assert _sick(admin_client, u, DAY) == 2.0
    r = admin_client.delete(f"/api/admin/time-entries/{e.id}")
    assert r.status_code == 204, r.text
    assert _sick_hours(db, u, DAY) == 8.0
    assert _day_saldo(db, u, DAY) == 0


def test_employee_edit_and_delete_today(_db_session, employee_user, employee_client):
    db, u = _db_session, employee_user
    e = _entry(db, u, TODAY, time(8), time(14))
    _sick_row(db, u, TODAY, 2)
    r = employee_client.put(f"/api/time-entries/{e.id}", json={
        "date": TODAY.isoformat(), "start_time": "08:00", "end_time": "11:00", "break_minutes": 0})
    assert r.status_code == 200, r.text
    assert _sick_hours(db, u, TODAY) == 5.0
    r = employee_client.delete(f"/api/time-entries/{e.id}")
    assert r.status_code == 204, r.text
    assert _sick_hours(db, u, TODAY) == 8.0


def test_clock_out_clamps_the_credit(_db_session, employee_user, employee_client, monkeypatch):
    db, u = _db_session, employee_user
    _entry(db, u, TODAY, time(8), None)   # eingestempelt, noch kein Ende
    _sick_row(db, u, TODAY, 8)            # offener Eintrag zählt beim Buchen noch nicht
    # Ausstempeln um 11:00 (3 h Arbeit).
    monkeypatch.setattr(te, "_now_local", lambda: datetime.combine(TODAY, time(11, 0), tzinfo=LOCAL_TZ))
    r = employee_client.post("/api/time-entries/clock-out", json={"break_minutes": 0})
    assert r.status_code == 200, r.text
    assert _sick_hours(db, u, TODAY) == 5.0
    assert _mixed_rows(db)[0].source == "clock_out"


def test_change_request_update_reclamps(_db_session, employee_user, admin_client):
    db, u = _db_session, employee_user
    e = _entry(db, u, DAY, time(8), time(14))
    assert _sick(admin_client, u, DAY) == 2.0
    cr = ChangeRequest(
        tenant_id=DEFAULT_TENANT_ID, user_id=u.id, entry_kind="time_entry",
        request_type=ChangeRequestType.UPDATE, status=ChangeRequestStatus.PENDING,
        time_entry_id=e.id, proposed_date=DAY, proposed_start_time=time(8),
        proposed_end_time=time(9), proposed_break_minutes=0,
        original_date=DAY, original_start_time=time(8), original_end_time=time(14),
        reason="Ende war falsch eingetragen")
    db.add(cr)
    db.commit()
    r = admin_client.post(f"/api/admin/change-requests/{cr.id}/review", json={"action": "approve"})
    assert r.status_code == 200, r.text
    assert _sick_hours(db, u, DAY) == 7.0
    [row] = _mixed_rows(db)
    assert (row.source, row.change_request_id) == ("change_request", cr.id)


def test_day_without_absence_writes_nothing(_db_session, employee_user, admin_client):
    db, u = _db_session, employee_user
    e = _entry(db, u, DAY, time(8), time(14))
    r = admin_client.put(f"/api/admin/time-entries/{e.id}", json={
        "date": DAY.isoformat(), "start_time": "08:00", "end_time": "09:00", "break_minutes": 0,
        "change_reason": "Ende korrigiert"})
    assert r.status_code == 200, r.text
    assert _mixed_rows(db) == []


def test_half_day_vacation_with_afternoon_work_stays(_db_session, employee_user, admin_client):
    """Gewollter Halbtag: ½ Urlaub + 4 h Arbeit — das Kürzen der Arbeit hebt den
    Halbtag nie über die Hälfte des Tagessolls."""
    db, u = _db_session, employee_user
    e = _entry(db, u, DAY, time(13), time(17))
    r = admin_client.post("/api/absences/", json={"user_id": str(u.id), "date": DAY.isoformat(),
                                                  "type": "vacation", "hours": 4, "half_day": True,
                                                  "keep_time_entries": True})
    assert r.status_code == 201, r.text
    r = admin_client.put(f"/api/admin/time-entries/{e.id}", json={
        "date": DAY.isoformat(), "start_time": "13:00", "end_time": "15:00", "break_minutes": 0,
        "change_reason": "früher gegangen"})
    assert r.status_code == 200, r.text
    assert _sick_hours(db, u, DAY) == 4.0


def test_auto_close_reclamps(_db_session, employee_user, employee_client):
    """Automatisch geschlossener Eintrag eines Vortags (``_close_stale_entry``):
    die Arbeit des Tages verdrängt die Gutschrift wie jeder geschlossene Eintrag."""
    db, u = _db_session, employee_user
    _entry(db, u, DAY, time(13), None)   # vergessen auszustempeln
    _sick_row(db, u, DAY, 4)             # Krank vormittags, Rest des Tages
    r = employee_client.get("/api/time-entries/clock-status")
    assert r.status_code == 200, r.text
    db.expire_all()
    closed = db.query(TimeEntry).filter(TimeEntry.user_id == u.id, TimeEntry.date == DAY).one()
    assert closed.auto_closed is True
    assert _sick_hours(db, u, DAY) == 0.0      # 13:00–23:59 ohne Blöcke: mehr als das Tagessoll
    assert _mixed_rows(db)[0].source == "auto_close"


def test_xls_import_reclamps(_db_session, employee_user, admin_user):
    from app.services.xls_import_service import ImportedEntry, execute_import
    db, u = _db_session, employee_user
    _sick_row(db, u, DAY, 8)
    row = ImportedEntry(date=DAY, start_time=time(8), end_time=time(11), break_minutes=0, note=None,
                        has_conflict=False, arbzg_warnings=[])
    execute_import(u.id, [row], overwrite=False, db=db, changed_by_id=admin_user.id,
                   filename="t.xls", tenant_id=DEFAULT_TENANT_ID)
    assert _sick_hours(db, u, DAY) == 5.0
    assert _mixed_rows(db)[0].source == "import"
