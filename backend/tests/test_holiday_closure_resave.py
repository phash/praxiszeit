"""R2-B2-01/-02: Feiertags-Schreibwege und Betriebsferien.

Ein Feiertag ändert Soll und Urlaubsverbrauch eines Tages. Jeder Schreibweg
(eigenen Feiertag anlegen/ändern/löschen, Bundesland-Wechsel, Nachtrag beim
Start/nachts) muss deshalb wie ein Sondertag-Wechsel die Betriebsferien an
diesen Daten neu buchen und den #314-Re-Split der offenen Jahre auslösen —
das Ergebnis darf nicht von der Reihenfolge der Eingaben abhängen. Ebenso ein
freier 24.12. auf Privaturlaub ohne Schließung an diesem Tag.
"""
import itertools
import uuid
from datetime import date, time
from decimal import Decimal

import pytest

from app.models import Absence, PublicHoliday, TimeEntry, User
from app.models.system_setting import SystemSetting
from app.models.year_carryover import YearCarryover
from app.services import calculation_service as cs
from app.services import holiday_service
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze

PW = "Kiefernzapfen-73Q"


def _set(db, key, value):
    db.merge(SystemSetting(key=key, tenant_id=DEFAULT_TENANT_ID, value=value))
    db.commit()


def _statutory(db, *days):
    for d in days:
        db.add(PublicHoliday(date=d, name="Feiertag", year=d.year,
                             tenant_id=DEFAULT_TENANT_ID, source="workalendar"))
    db.commit()
    holiday_service.invalidate_holiday_cache()


def _user(c, db, uname, vacation_days):
    r = c.post("/api/admin/users", json=dict(
        username=uname, first_name="Erika", last_name="Probe", weekly_hours=40,
        vacation_days=vacation_days, work_days_per_week=5, password=PW,
        role="employee", first_work_day="2026-01-01"))
    assert r.status_code in (200, 201), r.text
    uid = uuid.UUID(r.json()["user"]["id"])
    db.add(TimeEntry(tenant_id=DEFAULT_TENANT_ID, user_id=uid, date=date(2026, 1, 5),
                     start_time=time(8, 0), end_time=time(16, 30), break_minutes=30))
    db.commit()
    return uid


def _u(db, uid):
    db.expire_all()
    return db.query(User).filter(User.id == uid).one()


def _closure_rows(db, uid):
    db.expire_all()
    return sorted(
        (a.date.isoformat(), a.type.value, str(Decimal(str(a.hours)).quantize(Decimal("0.01"))))
        for a in db.query(Absence).filter(Absence.user_id == uid, Absence.closure_id.isnot(None))
    )


def _figures(db, uid):
    u = _u(db, uid)
    va = cs.get_vacation_account(db, u, 2026)
    return {
        "used": va["used_days"], "remaining": va["remaining_days"],
        "ot_dec": str(cs.get_overtime_account(db, u, 2026, 12)),
        "soll_dec": str(cs.get_monthly_target(db, u, 2026, 12)),
        "closure_rows": _closure_rows(db, uid),
    }


@pytest.fixture
def c(db, default_tenant, test_admin, monkeypatch):
    freeze(monkeypatch, date(2027, 1, 15), time(9, 0))
    holiday_service.invalidate_holiday_cache()
    yield admin_client(db, test_admin)
    test_app.dependency_overrides.clear()
    holiday_service.invalidate_holiday_cache()


def _closure(c, start="2026-12-21", end="2026-12-31", name="Jahresende"):
    r = c.post("/api/company-closures/", json={"name": name, "start_date": start,
                                               "end_date": end, "counts_as_vacation": True})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _vacation(c, uid, start, end):
    r = c.post("/api/absences/", json={"user_id": str(uid), "date": start, "end_date": end,
                                       "type": "vacation", "hours": 8})
    assert r.status_code == 201, r.text


# ── Reihenfolge ───────────────────────────────────────────────────────────

PERMS = ["".join(p) for p in itertools.permutations("PCHS")]


def _run_order(c, db, perm, toggle):
    _set(db, "closure_overtime_after_vacation", "true" if toggle == "on" else "false")
    _set(db, "special_day_dec24_mode", "half_day")
    _set(db, "special_day_dec31_mode", "working_day")
    _statutory(db, date(2026, 12, 25), date(2026, 12, 26), date(2027, 1, 1))
    uid = _user(c, db, f"ord{perm.lower()}{toggle}", 10 if toggle == "on" else 30)
    for op in perm:
        if op == "P":
            _vacation(c, uid, "2026-12-14", "2026-12-18")
        elif op == "C":
            _closure(c)
        elif op == "H":
            for d, n in (("2026-12-16", "Ortsfest A"), ("2026-12-22", "Ortsfest B")):
                r = c.post("/api/holidays/", json={"date": d, "name": n})
                assert r.status_code == 201, r.text
        else:
            r = c.put("/api/admin/settings/special_day_dec24_mode", json={"value": "free"})
            assert r.status_code == 200, r.text
    return _figures(db, uid)


# Festgeschrieben aus der Reihenfolge HSPC (Feiertage und Sondertag zuerst).
# 24.12. „frei“ kostet laut Vorgabe einen Urlaubstag (keine Schließzeile).
_ROWS = [("2026-12-21", "vacation", "8.00"), ("2026-12-23", "vacation", "8.00"),
         ("2026-12-28", "vacation", "8.00"), ("2026-12-29", "vacation", "8.00"),
         ("2026-12-30", "vacation", "8.00")]
EXPECTED = {
    # Anspruch 10: 4 Privaturlaub (16.12. Feiertag) + 24.12. + 5 Schließtage,
    # der 31.12. wird Überstundenausgleich.
    "on": {"used": 10.0, "remaining": 0.0, "ot_dec": "-1976.00", "soll_dec": "80.00",
           "closure_rows": _ROWS + [("2026-12-31", "overtime", "8.00")]},
    # Anspruch 30, alles Urlaub.
    "off": {"used": 11.0, "remaining": 19.0, "ot_dec": "-1968.00", "soll_dec": "72.00",
            "closure_rows": _ROWS + [("2026-12-31", "vacation", "8.00")]},
}


@pytest.mark.parametrize("toggle", ["on", "off"])
@pytest.mark.parametrize("perm", PERMS)
def test_result_independent_of_order(c, db, perm, toggle):
    """Alle Reihenfolgen von Privaturlaub (P), Betriebsferien (C), eigenem
    Feiertag im Privaturlaub und in den Betriebsferien (H) und 24.12. → frei
    (S) ergeben dasselbe Urlaubskonto, Überstundenkonto und dieselben
    Schließtage — mit #314-Schalter an und aus."""
    got = _run_order(c, db, perm, toggle)
    print("ORDER", toggle, perm, got)
    assert got == EXPECTED[toggle], (perm, toggle)


# ── einzelne Schreibwege ──────────────────────────────────────────────────

def _setup_314(c, db, uname):
    _set(db, "closure_overtime_after_vacation", "true")
    _statutory(db, date(2026, 12, 25), date(2026, 12, 26), date(2027, 1, 1))
    uid = _user(c, db, uname, 10)
    _vacation(c, uid, "2026-12-07", "2026-12-11")
    _closure(c)
    return uid


def _types(db, uid):
    return [t for _d, t, _h in _closure_rows(db, uid)]


def test_custom_holiday_on_private_vacation_resplits(c, db):
    uid = _setup_314(c, db, "hcreate")
    n_ot = _types(db, uid).count("overtime")
    assert n_ot >= 1
    r = c.post("/api/holidays/", json={"date": "2026-12-09", "name": "Ortsfest"})
    assert r.status_code == 201, r.text
    assert _types(db, uid).count("overtime") == n_ot - 1
    assert cs.get_vacation_account(db, _u(db, uid), 2026)["remaining_days"] == 0.0


def test_delete_custom_holiday_on_private_vacation_resplits_back(c, db):
    uid = _setup_314(c, db, "hdelpriv")
    n_ot = _types(db, uid).count("overtime")
    hid = c.post("/api/holidays/", json={"date": "2026-12-09", "name": "Ortsfest"}).json()["id"]
    assert _types(db, uid).count("overtime") == n_ot - 1
    assert c.delete(f"/api/holidays/{hid}").status_code == 204
    assert _types(db, uid).count("overtime") == n_ot


def test_move_custom_holiday_rebooks_both_dates(c, db):
    _statutory(db, date(2026, 12, 25), date(2026, 12, 26), date(2027, 1, 1))
    uid = _user(c, db, "hmove", 30)
    hid = c.post("/api/holidays/", json={"date": "2026-12-22", "name": "Ortsfest"}).json()["id"]
    _closure(c)
    dates = [d for d, _t, _h in _closure_rows(db, uid)]
    assert "2026-12-22" not in dates and "2026-12-23" in dates
    r = c.put(f"/api/holidays/{hid}", json={"date": "2026-12-23"})
    assert r.status_code == 200, r.text
    dates = [d for d, _t, _h in _closure_rows(db, uid)]
    assert "2026-12-22" in dates and "2026-12-23" not in dates


def test_delete_custom_holiday_in_closure_books_the_day(c, db):
    _statutory(db, date(2026, 12, 25), date(2026, 12, 26), date(2027, 1, 1))
    uid = _user(c, db, "hdel", 30)
    hid = c.post("/api/holidays/", json={"date": "2026-12-22", "name": "Ortsfest"}).json()["id"]
    _closure(c)
    before = cs.get_vacation_account(db, _u(db, uid), 2026)["used_days"]
    assert c.delete(f"/api/holidays/{hid}").status_code == 204
    assert "2026-12-22" in [d for d, _t, _h in _closure_rows(db, uid)]
    assert cs.get_vacation_account(db, _u(db, uid), 2026)["used_days"] == before + 1


def test_new_custom_holiday_in_closure_removes_the_row(c, db):
    _statutory(db, date(2026, 12, 25), date(2026, 12, 26), date(2027, 1, 1))
    uid = _user(c, db, "hnew", 30)
    _closure(c)
    assert "2026-12-22" in [d for d, _t, _h in _closure_rows(db, uid)]
    assert c.post("/api/holidays/", json={"date": "2026-12-22", "name": "Ortsfest"}).status_code == 201
    assert "2026-12-22" not in [d for d, _t, _h in _closure_rows(db, uid)]
    # Änderungsprotokoll: Sammelzeile mit dem Grund des Neubuchens.
    from app.models.time_entry_audit_log import TimeEntryAuditLog
    notes = [a.old_note or "" for a in db.query(TimeEntryAuditLog).filter(
        TimeEntryAuditLog.source == "company_closure", TimeEntryAuditLog.action == "delete")]
    assert any("Feiertag geändert, wird neu gebucht" in n for n in notes), notes


def test_state_change_removing_holiday_in_closure_books_the_day(c, db):
    """Bayern → Hamburg: der 06.01.2027 fällt in einer Schließung über den
    Jahreswechsel weg — der Tag wird gebucht."""
    _set(db, "holiday_state", "Bayern")
    for y in (2026, 2027):
        holiday_service.sync_holidays(db, y, "Bayern", tenant_id=DEFAULT_TENANT_ID)
    db.commit()
    uid = _user(c, db, "hstate", 30)
    _closure(c, "2026-12-28", "2027-01-08", "Jahreswechsel")
    assert "2027-01-06" not in [d for d, _t, _h in _closure_rows(db, uid)]
    r = c.put("/api/admin/settings/holiday_state", json={"value": "Hamburg"})
    assert r.status_code == 200, r.text
    assert "2027-01-06" in [d for d, _t, _h in _closure_rows(db, uid)]


def test_state_change_new_holiday_on_private_vacation_resplits(c, db):
    """Hamburg → Bayern: Fronleichnam (04.06.2026) im Privaturlaub kostet
    nichts mehr — ein Schließtag wird wieder Urlaub."""
    _set(db, "holiday_state", "Hamburg")
    _set(db, "closure_overtime_after_vacation", "true")
    for y in (2026, 2027):
        holiday_service.sync_holidays(db, y, "Hamburg", tenant_id=DEFAULT_TENANT_ID)
    db.commit()
    uid = _user(c, db, "hstate2", 10)
    _vacation(c, uid, "2026-06-01", "2026-06-05")
    _closure(c)
    n_ot = _types(db, uid).count("overtime")
    r = c.put("/api/admin/settings/holiday_state", json={"value": "Bayern"})
    assert r.status_code == 200, r.text
    assert _types(db, uid).count("overtime") == n_ot - 1


def test_free_special_day_on_private_vacation_without_closure_resplits(c, db):
    """Parallelpfad: 24.12. → frei (ohne Urlaubsabzug) auf Privaturlaub, die
    Schließung liegt im August — der Re-Split läuft trotzdem."""
    _set(db, "closure_overtime_after_vacation", "true")
    _set(db, "special_day_dec24_mode", "working_day")
    _set(db, "special_day_dec24_counts_as_vacation", "false")
    _statutory(db, date(2026, 12, 25), date(2026, 12, 26), date(2027, 1, 1))
    uid = _user(c, db, "hspecial", 9)
    _vacation(c, uid, "2026-12-21", "2026-12-24")
    _closure(c, "2026-08-03", "2026-08-10", "Sommer")
    assert _types(db, uid).count("overtime") == 1
    r = c.put("/api/admin/settings/special_day_dec24_mode", json={"value": "free"})
    assert r.status_code == 200, r.text
    assert _types(db, uid).count("overtime") == 0


def test_nightly_gap_fill_resplits_open_year(c, db, monkeypatch):
    """Nachtrag eines Jahres ganz ohne gesetzliche Feiertage (Start/03:05):
    die #314-Aufteilung dieses offenen Jahres wird neu geprüft."""
    _set(db, "holiday_state", "Bayern")
    _set(db, "closure_overtime_after_vacation", "true")
    freeze(monkeypatch, date(2027, 3, 1), time(9, 0))
    for y in (2027, 2028):
        holiday_service.sync_holidays(db, y, "Bayern", tenant_id=DEFAULT_TENANT_ID)
    db.commit()
    holiday_service.invalidate_holiday_cache()
    uid = _user(c, db, "hnight", 10)
    _vacation(c, uid, "2026-06-01", "2026-06-05")  # Fronleichnam 04.06. noch kein Feiertag
    _closure(c, "2026-12-21", "2026-12-31")
    n_ot = _types(db, uid).count("overtime")
    assert n_ot >= 1
    result = holiday_service.sync_current_and_next_year(db, state="Bayern", tenant_id=DEFAULT_TENANT_ID)
    assert 2026 in result["filled_years"]
    assert 2026 in result["resplit_years"]
    holiday_service.invalidate_holiday_cache()
    assert _types(db, uid).count("overtime") < n_ot


def test_closed_year_holiday_only_warns(c, db):
    """Abgeschlossenes Jahr: Feiertag anlegen ändert keine Schließtage, nur Warnung."""
    _statutory(db, date(2026, 12, 25), date(2026, 12, 26), date(2027, 1, 1))
    uid = _user(c, db, "hclosed", 30)
    _closure(c)
    rows_before = _closure_rows(db, uid)
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=uid, year=2027,
                         overtime_hours=0, vacation_days=0, source="year_closing"))
    db.commit()
    r = c.post("/api/holidays/", json={"date": "2026-12-22", "name": "Ortsfest"})
    assert r.status_code == 201, r.text
    assert r.json().get("warning")
    assert _closure_rows(db, uid) == rows_before
