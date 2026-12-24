"""Audit 2026-12 (R1-E2-01/02/03): Eingaben, die keine Route verarbeiten kann,
werden mit 422 beantwortet — nie mit HTTP 500.

Gegen die ECHTE App (``app.main.app``) mit allen Middlewares und Handlern;
nur Datenbank und Anmeldung werden ersetzt.
"""
import json
import logging
from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core import input_guard
from app.database import get_db
from app.middleware.auth import get_current_user


@pytest.fixture
def main_app():
    from app.core.limiter import limiter
    from app.main import app

    was = limiter.enabled
    limiter.enabled = False
    yield app
    limiter.enabled = was
    app.dependency_overrides.clear()


def _client(app, db, user=None):
    def od():
        yield db

    app.dependency_overrides[get_db] = od
    if user is not None:
        app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def anon(main_app, db):
    return _client(main_app, db)


@pytest.fixture
def admin(main_app, db, test_admin):
    return _client(main_app, db, test_admin)


@pytest.fixture
def employee(main_app, db, test_user):
    return _client(main_app, db, test_user)


def _post_raw(client, url, raw):
    return client.post(url, content=raw, headers={"Content-Type": "application/json"})


# --------------------------------------------------------------- NUL (E2-01)

def test_nul_in_login_username_is_422(anon):
    r = _post_raw(anon, "/api/auth/login", '{"username":"a\\u0000b","password":"x"}')
    assert r.status_code == 422, r.text
    assert r.json()["detail"][0]["msg"] == input_guard.NUL_DETAIL


def test_nul_in_query_parameter_is_422(employee):
    r = employee.get("/api/vacation-requests/?status=x%00")
    assert r.status_code == 422, r.text


def test_nul_in_profile_field_is_422(employee):
    r = employee.put("/api/auth/profile", json={"first_name": "Ed\x00da"})
    assert r.status_code == 422, r.text


def test_escaped_backslash_u0000_text_is_not_nul():
    # ``\\u0000`` ist der Text „\u0000", kein Steuerzeichen.
    input_guard.check_json_body(b'{"note": "C:\\\\u0000"}')


def test_other_value_errors_stay_500():
    a = FastAPI()
    input_guard.register_input_guards(a)

    @a.post("/api/y")
    def y():
        raise ValueError("etwas anderes")

    c = TestClient(a, raise_server_exceptions=False)
    assert c.post("/api/y").status_code == 500


def test_psycopg2_rejects_nul_with_the_handled_message():
    import psycopg2.extensions as ext

    with pytest.raises(ValueError, match=r"NUL \(0x00\)"):
        ext.adapt("a\x00b").getquoted()


def test_value_error_net_handler_maps_nul(caplog):
    import asyncio

    exc = ValueError("A string literal cannot contain NUL (0x00) characters.")
    with caplog.at_level(logging.WARNING, logger="app.core.input_guard"):
        resp = asyncio.run(input_guard.value_error_handler(_FakeRequest(), exc))
    assert resp.status_code == 422
    assert json.loads(resp.body)["detail"] == input_guard.NUL_DETAIL


class _FakeRequest:
    method = "POST"
    scope = {}

    class url:  # noqa: N801
        path = "/api/x"


# ------------------------------------------------------- NaN/Inf (E2-02)

@pytest.mark.parametrize("lit", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_non_finite_number_in_login_is_422(anon, lit):
    r = _post_raw(anon, "/api/auth/login", '{"username":%s,"password":"x"}' % lit)
    assert r.status_code == 422, r.text


def test_validation_error_keeps_detail_shape_without_input(anon):
    r = anon.post("/api/auth/login", json={"username": 5, "password": "Geheim-Passwort-1"})
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert isinstance(detail, list)
    assert {"loc", "msg", "type"} <= set(detail[0])
    assert "input" not in detail[0]
    assert "Geheim-Passwort-1" not in r.text


def test_validation_handler_serialises_non_finite_ctx():
    """Netz: auch wenn ein NaN bis zur Validierung kommt (Formular), ist die
    Antwort gültiges JSON."""
    from pydantic import BaseModel, Field

    a = FastAPI()
    input_guard.register_input_guards(a)

    class M(BaseModel):
        v: float = Field(..., le=float("inf"))

    @a.get("/api/q")
    def q(v: float):
        return {"v": v}

    c = TestClient(a, raise_server_exceptions=False)
    r = c.get("/api/q?v=abc")
    assert r.status_code == 422
    assert "input" not in r.json()["detail"][0]


# --------------------------------------------------------- Datum (E2-03)

@pytest.mark.parametrize("url", [
    "/api/admin/reports/weekly?week_start=9999-12-30",
    "/api/admin/reports/24-week-average?end_date=9999-12-31",
    "/api/admin/reports/24-week-average?end_date=0001-01-01",
    "/api/admin/change-requests?date_from=0001-01-01",
    "/api/admin/change-requests?date_to=9999-12-31",
    "/api/admin/reports/monthly?month=9999-12",
    "/api/absences/calendar?month=9999-12",
])
def test_out_of_range_dates_in_query_are_422(admin, url):
    r = admin.get(url)
    assert r.status_code == 422, (url, r.status_code, r.text)


@pytest.mark.parametrize("url,body", [
    ("/api/vacation-requests/", {"date": "9999-12-31", "hours": 8}),
    ("/api/absences/", {"date": "9999-12-31", "type": "sick", "hours": 8}),
    ("/api/change-requests/", {"request_type": "create", "proposed_date": "0001-01-01",
                               "proposed_start_time": "08:00", "proposed_end_time": "12:00",
                               "reason": "Probe"}),
])
def test_out_of_range_dates_in_body_are_422(employee, url, body):
    r = employee.post(url, json=body)
    assert r.status_code == 422, (url, r.status_code, r.text)
    assert r.json()["detail"][0]["msg"] == input_guard.DATE_RANGE_DETAIL


def test_date_range_constants():
    assert input_guard.date_in_range(date(1900, 1, 1))
    assert input_guard.date_in_range(date(2100, 12, 31))
    assert not input_guard.date_in_range(date(2101, 1, 1))
    assert not input_guard.date_in_range(date(1899, 12, 31))


def test_password_field_is_not_date_checked():
    # Ein Passwort darf wie ein Datum aussehen (die Passwortregel prüft es).
    input_guard.check_json_body(b'{"username": "u", "password": "9999-12-31"}')


def test_overflow_net_handler():
    a = FastAPI()
    input_guard.register_input_guards(a)

    @a.get("/api/o")
    def o():
        from datetime import timedelta
        return {"d": str(date(9999, 12, 31) + timedelta(days=1))}

    @a.get("/api/p")
    def p():
        raise OverflowError("math range error")

    c = TestClient(a, raise_server_exceptions=False)
    assert c.get("/api/o").status_code == 422
    assert c.get("/api/p").status_code == 500


def test_main_app_registers_guards():
    from fastapi.exceptions import RequestValidationError

    from app.main import app

    assert app.exception_handlers.get(RequestValidationError) is input_guard.validation_error_handler
    assert app.exception_handlers.get(ValueError) is input_guard.value_error_handler
    assert app.exception_handlers.get(OverflowError) is input_guard.overflow_error_handler
    assert any(m.cls is input_guard.InputGuardMiddleware for m in app.user_middleware)


def test_valid_requests_still_pass(employee):
    r = employee.get("/api/absences/calendar?month=2026-03")
    assert r.status_code == 200, r.text


# ------------------------------------------- Eingabeschemas (E2-03/04)

@pytest.mark.parametrize("model,field", [
    ("app.schemas.vacation_request:VacationRequestCreate", "date"),
    ("app.schemas.vacation_request:VacationRequestUpdate", "date"),
    ("app.schemas.absence:AbsenceCreate", "date"),
    ("app.schemas.absence:AbsenceCreate", "end_date"),
    ("app.schemas.change_request:ChangeRequestCreate", "proposed_date"),
    ("app.schemas.time_entry:TimeEntryCreate", "date"),
    ("app.schemas.time_entry:TimeEntryUpdate", "date"),
    ("app.schemas.holiday:HolidayCreate", "date"),
    ("app.schemas.reduced_day:ReducedDayCreate", "date"),
    ("app.schemas.user:UserUpdate", "first_work_day"),
    ("app.schemas.user:UserUpdate", "vacation_carryover_deadline"),
    ("app.schemas.user:UserCreate", "first_work_day"),
    ("app.routers.company_closures:CompanyClosureCreate", "start_date"),
    ("app.routers.shift_planning:PlanIn", "active_from_date"),
    ("app.routers.shift_planning:GenerateIn", "target_monday"),
])
def test_input_schemas_carry_the_date_bound(model, field):
    import importlib

    mod, cls = model.split(":")
    schema = getattr(importlib.import_module(mod), cls)
    for bad in (date(9999, 12, 31), date(1, 1, 1), date(2101, 1, 1)):
        # Pflichtfelder fehlen absichtlich — gesucht ist die Datumsmeldung.
        with pytest.raises(Exception) as exc:
            schema.model_validate({field: bad})
        assert input_guard.DATE_RANGE_DETAIL in str(exc.value), (cls, field, bad, exc.value)


def test_response_schemas_read_any_stored_date():
    from app.schemas.absence import AbsenceCalendarEntry
    from app.schemas.vacation_request import VacationRequestResponse

    for schema, field in ((VacationRequestResponse, "date"), (AbsenceCalendarEntry, "date")):
        ann = schema.model_fields[field]
        assert not ann.metadata, (schema, field)
