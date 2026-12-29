"""#627: „Urlaub vor dem Start“ — Praxen, die mitten im Jahr mit PraxisZeit begannen.

Wer gefragt wird (``vacation_start_gap``), wie die Tage zählen (Verbrauch, kein
Anspruch), der Sammel-Endpunkt, Jahresabschluss, #314, „Urlaub ergänzen“ auf
derselben Zeile, Berichte und Dateien, Protokoll und Datenauskunft."""
import io
import json
import uuid
from datetime import date, datetime, time, timezone
from decimal import Decimal

import pytest
from odf import teletype
from odf.opendocument import load as load_ods
from odf.table import TableRow
from openpyxl import load_workbook

from app.middleware.auth import get_current_user, require_admin
from app.models import (
    Absence, AbsenceType, Tenant, TimeEntryAuditLog, User, UserRole, VacationSupplement, YearCarryover,
)
from app.models.system_setting import SystemSetting
from app.services import calculation_service as cs
from app.services import export_service, lifecycle_service, ods_export_service
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze

TODAY = date(2026, 12, 20)
STATUS = "/api/admin/vacation-start/status"
URL = "/api/admin/vacation-start/2026"


@pytest.fixture
def client(db, test_admin, monkeypatch):
    freeze(monkeypatch, TODAY, time(9, 0))
    _created(test_admin, date(2026, 1, 2))  # die Verwaltung selbst ist nie „offen“
    db.commit()
    yield admin_client(db, test_admin)
    test_app.dependency_overrides.clear()


def _created(user, d: date, hour=10):
    user.created_at = datetime(d.year, d.month, d.day, hour, tzinfo=timezone.utc)


def _petra(db, user, created=date(2026, 6, 1), vacation=30, first=date(2020, 1, 1)):
    user.first_name, user.last_name = "Petra", "Schulz"
    user.first_work_day, user.vacation_days = first, Decimal(str(vacation))
    _created(user, created)
    db.commit()
    return user


def _person(db, name, created=date(2026, 6, 1), **fields):
    user = User(username=name.lower(), password_hash="h", first_name=name, last_name="Beispiel",
                role=UserRole.EMPLOYEE, weekly_hours=40, vacation_days=30, work_days_per_week=5,
                is_active=True, tenant_id=DEFAULT_TENANT_ID, first_work_day=date(2020, 1, 1))
    for key, value in fields.items():
        setattr(user, key, value)
    _created(user, created)
    db.add(user)
    db.commit()
    return user


def _absence(db, user, d, type_=AbsenceType.VACATION, **kw):
    db.add(Absence(user_id=user.id, tenant_id=user.tenant_id, date=d, type=type_, hours=8, half_day=False, **kw))
    db.commit()


def _row(db, user, year=2026, **kw):
    row = VacationSupplement(tenant_id=user.tenant_id, user_id=user.id, year=year, **{"days": 0, **kw})
    db.add(row)
    db.commit()
    return row


def _put(client, items, url=URL):
    return client.put(url, json={"items": [
        {"user_id": str(u.id), "taken_before_days": days} for u, days in items]})


# ---- Wer gefragt wird -------------------------------------------------------------


def test_gap_for_person_created_in_the_middle_of_the_year(db, test_user):
    _petra(db, test_user)
    assert cs.vacation_start_gap(db, test_user, 2026)


@pytest.mark.parametrize("created,hour,expected", [
    (date(2026, 2, 1), 10, False),   # 31 Tage nach dem 01.01.
    (date(2026, 2, 1), 23, True),    # 23:00 UTC = 02.02. Ortszeit
    (date(2026, 2, 2), 10, True),
])
def test_31_days_grace_in_local_time(db, test_user, created, hour, expected):
    _petra(db, test_user)
    _created(test_user, created, hour)
    db.commit()
    assert cs.vacation_start_gap(db, test_user, 2026) is expected


@pytest.mark.parametrize("first,expected", [
    (date(2026, 5, 15), False),  # 17 Tage nach dem Eintritt angelegt
    (date(2026, 4, 1), True),
    (date(2026, 9, 1), False),   # vor dem Eintritt angelegt
    (date(2027, 1, 1), False),   # im Jahr gar nicht beschäftigt
])
def test_entry_in_the_year_counts_from_the_first_work_day(db, test_user, first, expected):
    _petra(db, test_user, first=first)
    assert cs.vacation_start_gap(db, test_user, 2026) is expected


def test_answers_that_close_the_gap(db, test_user):
    _petra(db, test_user)
    row = _row(db, test_user, taken_before_days=0)
    assert not cs.vacation_start_gap(db, test_user, 2026)  # geprüft, nichts genommen
    row.days, row.taken_before_days = 2, None               # nur ergänzter Urlaub: keine Antwort
    db.commit()
    assert cs.vacation_start_gap(db, test_user, 2026)
    carryover = YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=test_user.id, year=2026,
                              overtime_hours=20, vacation_days=0, source="manual")
    db.add(carryover)
    db.commit()
    # Nur der Anfangsstand der Überstunden: über den Urlaub sagt er nichts.
    assert cs.vacation_start_gap(db, test_user, 2026)
    carryover.vacation_days = -3
    db.commit()
    assert not cs.vacation_start_gap(db, test_user, 2026)
    carryover.vacation_days, carryover.source = 0, "year_closing"
    db.commit()
    assert not cs.vacation_start_gap(db, test_user, 2026)


@pytest.mark.parametrize("day,type_,expected", [
    (date(2026, 3, 2), AbsenceType.VACATION, False),
    (date(2026, 3, 2), AbsenceType.SICK, True),
    (date(2026, 6, 1), AbsenceType.VACATION, True),   # Tag des Anlegens
    (date(2025, 12, 29), AbsenceType.VACATION, True),  # anderes Jahr
])
def test_vacation_booked_before_creation(db, test_user, day, type_, expected):
    _petra(db, test_user)
    _absence(db, test_user, day, type_)
    assert cs.vacation_start_gap(db, test_user, 2026) is expected


def test_no_entitlement_no_question(db, test_user):
    _petra(db, test_user, vacation=0)
    assert not cs.vacation_start_gap(db, test_user, 2026)


def test_inactive_left_and_anonymized(db, test_user):
    _petra(db, test_user)
    test_user.is_active = False
    db.commit()
    assert not cs.vacation_start_gap(db, test_user, 2026)
    test_user.last_work_day = date(2026, 9, 30)  # im Jahr ausgeschieden: Abgeltung hängt am Rest
    db.commit()
    assert cs.vacation_start_gap(db, test_user, 2026)
    test_user.username = "deleted_12345678"
    db.commit()
    assert not cs.vacation_start_gap(db, test_user, 2026)


# ---- Rechnung ---------------------------------------------------------------------


def test_counts_as_used_vacation_not_as_less_entitlement(db, test_user, client):
    _petra(db, test_user)
    _absence(db, test_user, date(2026, 7, 6))
    before = cs.get_vacation_account(db, test_user, 2026)
    _row(db, test_user, taken_before_days=Decimal("12.5"))
    after = cs.get_vacation_account(db, test_user, 2026)
    for key in ("budget_days", "entitlement_days", "budget_hours", "booked_days"):
        assert after[key] == before[key]
    assert (after["used_days"], after["booked_days"], after["taken_before_days"]) == (13.5, 1.0, 12.5)
    assert after["remaining_days"] == before["remaining_days"] - 12.5
    assert after["used_hours"] == before["used_hours"] + 100
    assert after["remaining_hours"] == after["budget_hours"] - after["used_hours"]
    assert cs.private_vacation_available_days(db, test_user, 2026) == after["remaining_days"]
    assert cs.statutory_vacation_shortfall(db, test_user, 2026) is None


def test_without_hour_tracking_and_outside_employment(db, test_user, client):
    _petra(db, test_user)
    test_user.track_hours = False
    _row(db, test_user, taken_before_days=3)
    _row(db, test_user, year=2019, taken_before_days=3)
    acc = cs.get_vacation_account(db, test_user, 2026)
    assert (acc["used_days"], acc["remaining_days"], acc["used_hours"]) == (3.0, 27.0, 0.0)
    acc = cs.get_vacation_account(db, test_user, 2019)
    assert (acc["used_days"], acc["remaining_days"], acc["taken_before_days"]) == (0.0, 0.0, 0.0)


def test_overtime_account_and_target_unchanged(db, test_user, client):
    _petra(db, test_user)
    before = (cs.get_overtime_account(db, test_user, 2026, 12), cs.get_monthly_target(db, test_user, 2026, 1))
    _row(db, test_user, taken_before_days=12)
    assert (cs.get_overtime_account(db, test_user, 2026, 12),
            cs.get_monthly_target(db, test_user, 2026, 1)) == before


def test_closure_split_loses_the_days(db, test_user, client):
    """#314: 4 Tage Budget, 4 Schließtage; 3 Tage vor dem Start → nur noch einer ist Urlaub."""
    _petra(db, test_user, vacation=4)
    db.merge(SystemSetting(key="closure_overtime_after_vacation", tenant_id=DEFAULT_TENANT_ID, value="true"))
    db.commit()
    r = client.post("/api/company-closures/", json={
        "name": "Sommerschließung", "start_date": "2026-08-03", "end_date": "2026-08-06",
        "counts_as_vacation": True})
    assert r.status_code == 201, r.text

    def types():
        db.expire_all()
        return "".join(a.type.value[0].upper() for a in db.query(Absence).filter(
            Absence.user_id == test_user.id).order_by(Absence.date))

    assert types() == "VVVV"
    assert cs.vacation_start_gap(db, test_user, 2026)  # Betriebsferien NACH dem Anlegen sind keine Antwort
    r = _put(client, [(test_user, 3)])
    assert r.status_code == 200, r.text
    assert types() == "VOOO"
    assert "3 Schließtage jetzt Überstundenausgleich" in r.json()["warning"]
    assert cs.get_vacation_account(db, test_user, 2026)["remaining_days"] == 0.0


# ---- Endpunkte --------------------------------------------------------------------


def test_status_list_save_and_hint_disappears(db, test_user, client):
    _petra(db, test_user)
    _absence(db, test_user, date(2026, 7, 6))
    hidden = _person(db, "Verborgen", is_hidden=True)
    assert client.get(STATUS).json()["years"] == [{"year": 2026, "open_count": 2, "closed": False}]

    body = client.get(URL).json()
    assert (body["year"], body["closed"], body["open_count"]) == (2026, False, 2)
    assert [r["last_name"] for r in body["rows"]] == ["Beispiel", "Schulz", "User"]
    assert [r["needs_check"] for r in body["rows"]] == [True, True, False]
    petra = body["rows"][1]
    assert petra == {
        "user_id": str(test_user.id), "first_name": "Petra", "last_name": "Schulz", "created_on": "2026-06-01",
        "entitlement_days": 30.0, "carryover_days": 0.0, "booked_days": 1.0, "taken_before_days": None,
        "remaining_days": 29.0, "needs_check": True,
    }

    r = _put(client, [(test_user, 12.5), (hidden, 0)])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["open_count"] == 0 and body["warning"] is None
    petra = next(x for x in body["rows"] if x["user_id"] == str(test_user.id))
    assert (petra["taken_before_days"], petra["remaining_days"], petra["booked_days"]) == (12.5, 16.5, 1.0)
    assert client.get(STATUS).json()["years"] == []

    logs = db.query(TimeEntryAuditLog).filter(TimeEntryAuditLog.source == "vacation_start").all()
    assert {(x.user_id, x.action, x.old_note, x.new_note) for x in logs} == {
        (test_user.id, "vacation_start_set", None, "Urlaub vor dem Start 2026: 12,5 Tage genommen"),
        (hidden.id, "vacation_start_set", None, "Urlaub vor dem Start 2026: 0,0 Tage genommen"),
    }
    # unverändert → keine neue Zeile; null entfernt die Angabe samt leerer Zeile
    _put(client, [(test_user, 12.5)])
    assert db.query(TimeEntryAuditLog).filter(TimeEntryAuditLog.source == "vacation_start").count() == 2
    assert _put(client, [(test_user, None)]).json()["open_count"] == 1
    assert db.query(VacationSupplement).filter(VacationSupplement.user_id == test_user.id).count() == 0


def test_all_or_nothing_and_foreign_ids(db, test_user, client):
    _petra(db, test_user)
    other = uuid.uuid4()
    db.add(Tenant(id=other, name="Andere Praxis", slug="andere"))
    db.commit()
    foreign = _person(db, "Fremd", tenant_id=other)
    r = _put(client, [(test_user, 3), (foreign, 3)])
    assert r.status_code == 404
    db.expire_all()
    assert db.query(VacationSupplement).count() == 0
    assert client.get(STATUS).json()["years"][0]["open_count"] == 1
    assert str(foreign.id) not in client.get(URL).text


@pytest.mark.parametrize("value", [-1, 100.1, 7.25, True, "nan", "x"])
def test_invalid_values_are_422(db, test_user, client, value):
    _petra(db, test_user)
    assert client.put(URL, json={"items": [
        {"user_id": str(test_user.id), "taken_before_days": value}]}).status_code == 422


def test_duplicate_person_missing_value_and_bad_year(db, test_user, client):
    _petra(db, test_user)
    assert _put(client, [(test_user, 1), (test_user, 2)]).status_code == 422
    assert client.put(URL, json={"items": [{"user_id": str(test_user.id)}]}).status_code == 422
    assert client.put(URL, json={"items": [{"user_id": "x", "taken_before_days": 1}]}).status_code == 422
    for year in (1999, 2101, 2027):
        assert client.get(f"/api/admin/vacation-start/{year}").status_code == 400
        assert _put(client, [(test_user, 1)], f"/api/admin/vacation-start/{year}").status_code == 400
    assert _put(client, [(test_user, 1)], "/api/admin/vacation-start/2019").status_code == 400  # vor dem Eintritt


def test_employees_are_refused(db, test_user, client):
    _petra(db, test_user)
    test_app.dependency_overrides.pop(require_admin)
    test_app.dependency_overrides[get_current_user] = lambda: test_user
    assert client.get(STATUS).status_code == 403
    assert client.get(URL).status_code == 403
    assert _put(client, [(test_user, 1)]).status_code == 403


def test_locks_year_closing_before_the_person(db, test_user, client, monkeypatch):
    from app.routers import admin_vacation_start as mod
    _petra(db, test_user)
    calls = []
    monkeypatch.setattr(mod, "lock_year_closing", lambda *a: calls.append("year"))
    real = mod.lock_user_rows
    monkeypatch.setattr(mod, "lock_user_rows", lambda *a: calls.append("users") or real(*a))
    assert _put(client, [(test_user, 1)]).status_code == 200
    assert calls == ["year", "users"]


# ---- Vorjahr und Jahresabschluss --------------------------------------------------


def test_previous_year_only_while_it_affects_the_carryover(db, test_user, client, monkeypatch):
    freeze(monkeypatch, date(2027, 1, 10), time(9, 0))
    _petra(db, test_user)
    assert client.get(STATUS).json()["years"] == [{"year": 2026, "open_count": 1, "closed": False}]
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=test_user.id, year=2027,
                         overtime_hours=0, vacation_days=3, source="manual"))
    db.commit()
    assert client.get(STATUS).json()["years"] == []  # Übertrag von Hand: Rest 2026 zählt nicht mehr


def test_person_created_after_the_year_is_no_question_for_it(db, test_user, client, monkeypatch):
    """Start im neuen Jahr: 2026 ist nicht vollständig erfasst (kein vorläufiger
    Übertrag), der Hinweis fragt aber nur nach dem laufenden Jahr. Hat ein
    Abschluss 2026 doch einen Übertrag erzeugt, wird gefragt."""
    freeze(monkeypatch, date(2027, 6, 1), time(9, 0))
    _petra(db, test_user, created=date(2027, 5, 3))
    assert cs.vacation_start_gap(db, test_user, 2026)
    # und die Karte verspricht keinen Rest aus einem Jahr vor PraxisZeit
    assert cs.provisional_carryover(db, test_user, 2027) == (0, False)
    assert client.get(STATUS).json()["years"] == [{"year": 2027, "open_count": 1, "closed": False}]
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=test_user.id, year=2027,
                         overtime_hours=0, vacation_days=30, source="year_closing"))
    db.commit()
    assert client.get(STATUS).json()["years"] == [{"year": 2026, "open_count": 1, "closed": True}]


def _counts(client, year=2026):
    """(Hinweis, Liste, Abschluss-Vorschau): dieselbe Zahl offener Personen."""
    status = {y["year"]: y["open_count"] for y in client.get(STATUS).json()["years"]}
    body = client.get(f"/api/admin/vacation-start/{year}").json()
    assert sum(r["needs_check"] for r in body["rows"]) == body["open_count"]
    preview = client.get(f"/api/admin/year-closing/{year}/preview").json()["vacation_start_open_count"]
    return status.get(year, 0), body["open_count"], preview


@pytest.mark.parametrize("first", [date(2020, 1, 1), None])
def test_status_list_and_preview_ask_the_same_people(db, test_user, client, monkeypatch, first):
    """Im November und im Januar angelegt: Für 2026 wird nur nach der ersten Person
    gefragt; eine gespeicherte 0 macht 2026 für die zweite nicht zu einem erfassten Jahr."""
    freeze(monkeypatch, date(2027, 1, 12), time(9, 0))
    _petra(db, test_user, created=date(2026, 11, 2))
    late = _person(db, "Neu", created=date(2027, 1, 11), first_work_day=first)
    assert _counts(client) == (1, 1, 1)
    assert _put(client, [(test_user, 12), (late, 0)]).status_code == 200
    assert _counts(client) == (0, 0, 0)
    assert cs.provisional_carryover(db, late, 2027) == (0, False)
    assert cs.private_vacation_available_days(db, late, 2027) == 30
    assert cs.private_vacation_available_days(db, test_user, 2027) == 48


def test_new_colleague_from_december_keeps_the_rest(db, test_user, client, monkeypatch):
    """Eintritt 15.12., am 05.01. angelegt: innerhalb der Schonfrist, der Rest 2026 zählt."""
    freeze(monkeypatch, date(2027, 1, 12), time(9, 0))
    _petra(db, test_user, created=date(2027, 1, 5), first=date(2026, 12, 15))
    rest = cs.get_vacation_account(db, test_user, 2026)["remaining_days"]
    assert rest > 0
    assert float(cs.provisional_carryover(db, test_user, 2027)[0]) == rest


def test_manual_carryover_and_leavers_are_out_for_the_previous_year(db, test_user, client, monkeypatch):
    freeze(monkeypatch, date(2027, 1, 12), time(9, 0))
    _petra(db, test_user, created=date(2026, 4, 1))
    left = _person(db, "Fort", created=date(2026, 4, 1), last_work_day=date(2026, 9, 30), is_active=False)
    still_active = _person(db, "Weg", created=date(2026, 4, 1), last_work_day=date(2026, 9, 30))
    assert _counts(client) == (1, 1, 1)  # die beiden bekommen aus 2026 keinen Übertrag mehr
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=test_user.id, year=2027,
                         overtime_hours=0, vacation_days=3, source="manual"))
    db.commit()
    assert _counts(client) == (0, 0, 0)
    # Der Abschluss ersetzt den Übertrag von Hand: Jetzt fehlt die Angabe wieder.
    warning = client.post("/api/admin/year-closing/2026").json()["warning"]
    assert "Bei 1 Person fehlt die Angabe" in warning
    assert _counts(client) == (1, 1, 1)
    freeze(monkeypatch, TODAY, time(9, 0))  # im laufenden Jahr zählt der Rest für die Abgeltung
    assert {left.id, still_active.id} <= cs.vacation_start_open_user_ids(db, DEFAULT_TENANT_ID, 2026)


def test_open_year_preview_counts_only_who_gets_a_carryover(db, test_user, client):
    _petra(db, test_user)
    _person(db, "Fort", last_work_day=date(2026, 9, 30), is_active=False)
    preview = client.get("/api/admin/year-closing/2026/preview").json()
    assert preview["vacation_start_open_count"] == 1
    assert client.get(STATUS).json()["years"][0]["open_count"] == 2


def test_status_names_the_open_previous_year(db, test_user, client, monkeypatch):
    freeze(monkeypatch, date(2027, 1, 12), time(9, 0))
    _petra(db, test_user, created=date(2026, 1, 2))
    assert client.get(STATUS).json()["previous_year_open"] is None  # 2026 ohne Daten
    _absence(db, test_user, date(2026, 7, 6))
    assert client.get(STATUS).json()["previous_year_open"] == 2026
    client.post("/api/admin/year-closing/2026")
    assert client.get(STATUS).json()["previous_year_open"] is None


def test_year_closing_warns_and_closed_year_can_still_be_answered(db, test_user, client, monkeypatch):
    freeze(monkeypatch, date(2027, 1, 10), time(9, 0))
    _petra(db, test_user)
    assert client.get("/api/admin/year-closing/2026/preview").json()["vacation_start_open_count"] == 1
    r = client.post("/api/admin/year-closing/2026")
    assert r.status_code == 200, r.text
    assert "Bei 1 Person fehlt die Angabe" in r.json()["warning"]
    assert client.get(STATUS).json()["years"] == [{"year": 2026, "open_count": 1, "closed": True}]

    r = _put(client, [(test_user, 12)])
    assert r.status_code == 200, r.text
    assert r.json()["closed"] is True
    assert "Jahresabschluss 2026 bereits erfolgt" in r.json()["warning"]
    assert client.get("/api/admin/year-closing/2026/preview").json()["vacation_start_open_count"] == 0

    r = client.post("/api/admin/year-closing/2026")
    assert "fehlt die Angabe" not in (r.json()["warning"] or "")
    carried = db.query(YearCarryover).filter(YearCarryover.user_id == test_user.id,
                                             YearCarryover.year == 2027).one()
    db.refresh(carried)
    assert carried.vacation_days == 18
    # unveränderte Angabe veraltet nichts
    assert _put(client, [(test_user, 12)]).json()["warning"] is None


# ---- „Urlaub ergänzen“ auf derselben Zeile ----------------------------------------


def test_supplement_and_start_value_do_not_disturb_each_other(db, test_user, client):
    _petra(db, test_user)
    url = f"/api/admin/users/{test_user.id}/vacation-supplements"
    _put(client, [(test_user, 12)])
    assert client.get(url).json() == []  # keine Ergänzung
    assert client.put(f"{url}/2026", json={"days": 0}).status_code == 200
    assert db.query(TimeEntryAuditLog).filter(TimeEntryAuditLog.source == "vacation_supplement").count() == 0

    client.put(f"{url}/2026", json={"days": 2, "note": "Mindesturlaub"})
    assert [x["days"] for x in client.get(url).json()] == [2.0]
    r = client.put(f"{url}/2026", json={"days": 0})
    assert (r.json()["days"], r.json()["note"], r.json()["updated_at"]) == (0.0, None, None)
    assert client.get(url).json() == []
    actions = [x.action for x in db.query(TimeEntryAuditLog).filter(
        TimeEntryAuditLog.source == "vacation_supplement").order_by(TimeEntryAuditLog.created_at)]
    assert actions == ["vacation_supplement_set", "vacation_supplement_delete"]
    db.expire_all()
    row = db.query(VacationSupplement).one()
    assert (row.days, row.taken_before_days, row.note) == (0, 12, None)

    client.put(f"{url}/2026", json={"days": 2})
    _put(client, [(test_user, None)])  # nur die Startangabe geht
    db.expire_all()
    row = db.query(VacationSupplement).one()
    assert (row.days, row.taken_before_days) == (2, None)


# ---- Anzeige, Dateien, Auskunft ---------------------------------------------------


def test_live_reports_show_booked_days_and_the_start_value(db, test_user, client):
    _petra(db, test_user)
    _absence(db, test_user, date(2026, 7, 6))
    _put(client, [(test_user, 12)])
    vac = client.get("/api/dashboard/vacation", params={"year": 2026, "user_id": str(test_user.id)}).json()
    assert (vac["used_days"], vac["taken_before_days"], vac["remaining_days"]) == (13.0, 12.0, 17.0)
    assert vac["plannable_days"] == 17.0
    row = next(x for x in client.get("/api/admin/users-overview").json() if x["user_id"] == str(test_user.id))
    assert (row["vacation"]["used_days"], row["vacation"]["taken_before_days"]) == (13.0, 12.0)
    row = next(x for x in client.get("/api/admin/reports/yearly-absences", params={"year": 2026}).json()
               if x["user_id"] == str(test_user.id))
    assert (row["vacation_days"], row["taken_before_days"], row["remaining_vacation_days"],
            row["total_days"]) == (1.0, 12.0, 17.0, 1.0)


def _xlsx_text(stream):
    return {ws.title: [[c for c in row] for row in ws.iter_rows(values_only=True)]
            for ws in load_workbook(io.BytesIO(stream.getvalue())).worksheets}


def _ods_text(stream):
    doc = load_ods(io.BytesIO(stream.getvalue()))
    return "\n".join(teletype.extractText(r) for r in doc.spreadsheet.getElementsByType(TableRow))


HINT = "Urlaub vor dem Start von PraxisZeit"


def test_files_name_the_start_value(db, test_user, client):
    _petra(db, test_user)
    _absence(db, test_user, date(2026, 7, 6))
    _put(client, [(test_user, 12)])
    kw = {"tenant_id": DEFAULT_TENANT_ID}

    sheets = _xlsx_text(export_service.generate_yearly_report(db, 2026, **kw))
    overview = next(r for r in sheets["Jahresübersicht"] if r[0] == "Schulz, Petra")
    assert overview[6:9] == [30, 13, 17]
    assert any(HINT in str(r[0]) and "Schulz, Petra 12" in str(r[0]) for r in sheets["Jahresübersicht"])
    absences = next(r for r in sheets["Abwesenheiten"] if r[0] == "Schulz, Petra")
    assert absences[1] == 1 and absences[7] == 1  # nur gebuchte Tage
    flat = [r for name, rows in sheets.items() if name.startswith("Schulz") for r in rows]
    assert [r[1] for r in flat if r[0] == "davon vor dem Start (Tage):"] == [12]

    month = _xlsx_text(export_service.generate_monthly_report(db, 2026, 7, **kw))
    flat = [r for name, rows in month.items() if name.startswith("Schulz") for r in rows]
    assert [r[1] for r in flat if r[0] == "Urlaub genommen (Std):"] == [104]
    assert [r[1] for r in flat if r[0] == "davon vor dem Start (Tage):"] == [12]

    assert "davon vor dem Start (Tage):12" in _ods_text(ods_export_service.generate_monthly_report(db, 2026, 7, **kw))
    assert HINT in _ods_text(ods_export_service.generate_yearly_report(db, 2026, **kw))


@pytest.mark.parametrize("days", [12.5, 0])
def test_monthly_pdf_names_the_start_value(db, test_user, client, monkeypatch, days):
    import reportlab.platypus as rp
    texts, original = [], rp.Paragraph

    class _Spy(original):
        def __init__(self, text, *a, **kw):
            texts.append(str(text))
            super().__init__(text, *a, **kw)

    monkeypatch.setattr(rp, "Paragraph", _Spy)
    _petra(db, test_user)
    _put(client, [(test_user, days)])
    out = export_service.generate_monthly_report_pdf(
        db, 2026, 7, tenant_id=DEFAULT_TENANT_ID, only_user=test_user)
    assert out.getvalue()[:4] == b"%PDF"
    assert texts[texts.index("Urlaub genommen:") + 1] == f"{days * 8:.2f} h"
    if days:
        assert texts[texts.index("davon vor dem Start:") + 1] == "12.5 Tage"
    else:
        assert "davon vor dem Start:" not in texts


def test_classic_reports_count_it_from_january_and_explain_it(db, test_user, client):
    _petra(db, test_user)
    _put(client, [(test_user, 12)])
    kw = {"tenant_id": DEFAULT_TENANT_ID}
    sheets = _xlsx_text(export_service.generate_yearly_report_classic(db, 2026, **kw))
    rows = next(rows for name, rows in sheets.items() if name.startswith("Schulz"))
    rest = next(r for r in rows if r[0] == "Resturlaub + Urlaub in Std.")
    assert set(rest[2:14]) == {(30 - 12) * 8}
    assert any(HINT in str(r[0]) for r in rows)
    assert "davon vor dem Start (Tage):12" in _ods_text(
        ods_export_service.generate_yearly_report_classic(db, 2026, **kw))


def test_files_without_start_value_are_unchanged(db, test_user, client):
    _petra(db, test_user)
    _row(db, test_user, taken_before_days=0)
    text = str(_xlsx_text(export_service.generate_yearly_report(db, 2026, tenant_id=DEFAULT_TENANT_ID)))
    assert "vor dem Start" not in text


def test_data_export_separates_supplement_and_start_value(db, test_user, client):
    _petra(db, test_user)
    _put(client, [(test_user, 12.5)])
    data = json.loads(json.dumps(lifecycle_service._user_dict(db, test_user), default=str))
    assert data["vacation_supplements"] == []
    assert [(x["year"], x["taken_before_days"]) for x in data["vacation_before_start"]] == [(2026, 12.5)]
    test_app.dependency_overrides[get_current_user] = lambda: test_user
    export = client.get("/api/auth/me/export").json()
    assert export["urlaub_ergaenzt"] == []
    assert [(x["year"], x["taken_before_days"]) for x in export["urlaub_vor_dem_start"]] == [(2026, 12.5)]
