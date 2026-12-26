"""R1-B2-01: ein Urlaubstag auf einem Tag, der NACHTRÄGLICH soll-frei wird, kostet
keinen Urlaubstag mehr (§ 3 Abs. 2 BUrlG, „Tag ohne Soll zählt nicht als
Urlaubsverbrauch").

Wege dorthin: eigener Feiertag auf ein gebuchtes Datum, Bundesland-Wechsel,
Feiertage eines Jahres erst nach der Buchung angelegt (R1-B1-01), 24./31.12. auf
`free` umgestellt. Vorher zählte die stehende VACATION-Zeile weiter als ganzer
Tag — der Resturlaub hing von der Reihenfolge ab. Regel beim Lesen:
`calculation_service.vacation_day_weight` (Feiertag/`free` = 0) in
`get_vacation_account`, `absence_days`, dem #314-Re-Split und den Vorprüfungen.
"""
import uuid
from datetime import date, time
from decimal import Decimal

import pytest

from app.models import Absence, AbsenceType, PublicHoliday, User
from app.models.system_setting import SystemSetting
from app.services import calculation_service as cs
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze

PW = "Urlaubsplan2026!x"


@pytest.fixture
def mk(db, default_tenant, test_admin, monkeypatch):
    def _make(today):
        freeze(monkeypatch, today, time(18, 0))
        return admin_client(db, test_admin)
    yield _make
    test_app.dependency_overrides.clear()


def _user(client, uname, **kw):
    body = dict(username=uname, first_name="Marta", last_name="Sommer", weekly_hours=40,
                vacation_days=30, work_days_per_week=5, password=PW, role="employee")
    body.update(kw)
    r = client.post("/api/admin/users", json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()["user"]["id"]


def _u(db, uid):
    db.expire_all()
    return db.query(User).filter(User.id == uuid.UUID(str(uid))).one()


def _set(db, key, value):
    db.merge(SystemSetting(key=key, tenant_id=DEFAULT_TENANT_ID, value=value))
    db.commit()


def _vacation(client, uid, start, end=None, **kw):
    body = {"user_id": uid, "date": start, "type": "vacation", "hours": 8, **kw}
    if end:
        body["end_date"] = end
    r = client.post("/api/absences/", json=body)
    assert r.status_code == 201, r.text


def test_custom_holiday_after_booking_frees_the_day(db, mk):
    client = mk(date(2026, 12, 24))
    uid = _user(client, "msommer")
    _vacation(client, uid, "2027-06-07", "2027-06-11")
    assert cs.get_vacation_account(db, _u(db, uid), 2027)["used_days"] == 5.0

    r = client.post("/api/holidays/", json={"date": "2027-06-09", "name": "Stadtfest"})
    assert r.status_code == 201, r.text

    u = _u(db, uid)
    acc = cs.get_vacation_account(db, u, 2027)
    assert acc["used_days"] == 4.0
    assert acc["remaining_days"] == 26.0
    assert acc["used_hours"] == 32.0  # die Zeile am Feiertag zählt auch keine Stunden
    rows = db.query(Absence).filter(Absence.user_id == u.id).all()
    assert len(rows) == 5  # die Zeile bleibt stehen (§16-Beleg)
    assert cs.absence_days(db, u, rows) == Decimal("4")

    # gleiche Woche NACH dem Feiertag gebucht: gleiches Ergebnis (Reihenfolge egal)
    uid2 = _user(client, "mherbst")
    _vacation(client, uid2, "2027-06-07", "2027-06-11")
    assert cs.get_vacation_account(db, _u(db, uid2), 2027)["used_days"] == 4.0


def test_dec31_switched_to_free_frees_the_day(db, mk):
    client = mk(date(2026, 11, 20))
    uid = _user(client, "mwinter")
    _vacation(client, uid, "2026-12-28", "2026-12-31")
    assert cs.get_vacation_account(db, _u(db, uid), 2026)["used_days"] == 4.0
    for key, value in (("special_day_dec31_mode", "free"), ("special_day_dec31_counts_as_vacation", "false")):
        r = client.put(f"/api/admin/settings/{key}", json={"value": value})
        assert r.status_code == 200, r.text
    assert cs.get_vacation_account(db, _u(db, uid), 2026)["used_days"] == 3.0

    uid2 = _user(client, "mfruehling")
    _vacation(client, uid2, "2026-12-28", "2026-12-31")
    assert cs.get_vacation_account(db, _u(db, uid2), 2026)["used_days"] == 3.0


def test_free_counts_as_vacation_costs_the_day_exactly_once(db, mk):
    """`free` + „zählt als Urlaub": ein Urlaubstag — mit gebuchter Zeile wie ohne."""
    client = mk(date(2026, 11, 20))
    uid = _user(client, "mklee")
    _vacation(client, uid, "2026-12-28", "2026-12-31")
    for key, value in (("special_day_dec31_mode", "free"), ("special_day_dec31_counts_as_vacation", "true")):
        r = client.put(f"/api/admin/settings/{key}", json={"value": value})
        assert r.status_code == 200, r.text
    assert cs.get_vacation_account(db, _u(db, uid), 2026)["used_days"] == 4.0
    uid2 = _user(client, "mrose")
    _vacation(client, uid2, "2026-12-28", "2026-12-30")
    assert cs.get_vacation_account(db, _u(db, uid2), 2026)["used_days"] == 4.0


def test_without_hour_tracking_later_holiday_is_free(db, mk):
    client = mk(date(2026, 12, 24))
    uid = _user(client, "mohne", track_hours=False)
    _vacation(client, uid, "2027-06-07", "2027-06-11")
    db.add(PublicHoliday(tenant_id=DEFAULT_TENANT_ID, date=date(2027, 6, 10), name="Ortsfeiertag",
                         year=2027, is_custom=True, source="admin"))
    db.commit()
    from app.services import holiday_service
    holiday_service.invalidate_holiday_cache()
    u = _u(db, uid)
    assert cs.get_vacation_account(db, u, 2027)["used_days"] == 4.0
    rows = db.query(Absence).filter(Absence.user_id == u.id).all()
    assert cs.absence_days(db, u, rows) == Decimal("4")


def test_half_day_vacation_on_later_holiday_is_free(db, mk):
    client = mk(date(2026, 12, 24))
    uid = _user(client, "mhalb")
    _vacation(client, uid, "2027-06-09", half_day=True)
    assert cs.get_vacation_account(db, _u(db, uid), 2027)["used_days"] == 0.5
    r = client.post("/api/holidays/", json={"date": "2027-06-09", "name": "Stadtfest"})
    assert r.status_code == 201, r.text
    assert cs.get_vacation_account(db, _u(db, uid), 2027)["used_days"] == 0.0


def test_contribution_of_row_on_holiday_is_zero(db, mk):
    """Änderungsantrag/Planung: eine bestehende Zeile auf einem Feiertag gibt nichts frei
    und kostet nichts — gleiche Regel wie das Konto."""
    client = mk(date(2026, 12, 24))
    uid = _user(client, "mantrag")
    u = _u(db, uid)
    assert cs.vacation_day_contribution(db, u, date(2027, 6, 9), False) == 1.0
    r = client.post("/api/holidays/", json={"date": "2027-06-09", "name": "Stadtfest"})
    assert r.status_code == 201, r.text
    assert cs.vacation_day_contribution(db, u, date(2027, 6, 9), False) == 0.0


def test_resplit_treats_later_holiday_closure_day_as_free(db, mk):
    """#314: ein Schließtag, der nachträglich Feiertag wird, verbraucht kein Budget —
    der Re-Split schiebt deshalb keinen späteren Tag in den Überstundenausgleich."""
    client = mk(date(2026, 12, 24))
    _set(db, "closure_overtime_after_vacation", "true")
    uid = _user(client, "mferien", vacation_days=12, first_work_day="2026-01-01")
    u = _u(db, uid)
    # Privaturlaub 10 Tage → Rest 2
    _vacation(client, uid, "2027-03-01", "2027-03-12")
    r = client.post("/api/company-closures/", json={"name": "Sommerpause", "start_date": "2027-08-02",
                                                    "end_date": "2027-08-04", "counts_as_vacation": True})
    assert r.status_code == 201, r.text
    by_date = lambda: {a.date: a.type for a in db.query(Absence).filter(  # noqa: E731
        Absence.user_id == u.id, Absence.closure_id.isnot(None))}
    db.expire_all()
    assert by_date() == {date(2027, 8, 2): AbsenceType.VACATION, date(2027, 8, 3): AbsenceType.VACATION,
                         date(2027, 8, 4): AbsenceType.OVERTIME}

    # Re-Split ohne Neubuchung (wie nach einer Privaturlaubs-Änderung oder dem
    # nächtlichen Feiertags-Nachtrag): die Zeile am neuen Feiertag bleibt stehen,
    # kostet aber nichts mehr.
    from app.models import PublicHoliday
    from app.services import closure_split_service, holiday_service
    db.add(PublicHoliday(date=date(2027, 8, 2), name="Stadtfest", year=2027,
                         tenant_id=DEFAULT_TENANT_ID, is_custom=True, source="admin"))
    db.commit()
    holiday_service.invalidate_holiday_cache()
    closure_split_service.resplit_year_closures(db, DEFAULT_TENANT_ID, 2027)
    db.commit()
    db.expire_all()
    assert by_date() == {date(2027, 8, 2): AbsenceType.VACATION, date(2027, 8, 3): AbsenceType.VACATION,
                         date(2027, 8, 4): AbsenceType.VACATION}
    assert cs.get_vacation_account(db, _u(db, uid), 2027)["remaining_days"] == 0.0

    # R2-B2-01/-02: über die Feiertags-Route bucht PraxisZeit die Schließtage an
    # dem Datum neu — die Zeile am Feiertag entfällt, die Aufteilung bleibt.
    hid = client.get("/api/holidays/?year=2027").json()
    hid = next(h["id"] for h in hid if h["date"] == "2027-08-02")
    assert client.delete(f"/api/holidays/{hid}").status_code in (200, 204)
    db.expire_all()
    assert by_date() == {date(2027, 8, 2): AbsenceType.VACATION, date(2027, 8, 3): AbsenceType.VACATION,
                         date(2027, 8, 4): AbsenceType.OVERTIME}
    r = client.post("/api/holidays/", json={"date": "2027-08-02", "name": "Stadtfest"})
    assert r.status_code == 201, r.text
    db.expire_all()
    assert by_date() == {date(2027, 8, 3): AbsenceType.VACATION, date(2027, 8, 4): AbsenceType.VACATION}
    assert cs.get_vacation_account(db, _u(db, uid), 2027)["remaining_days"] == 0.0
