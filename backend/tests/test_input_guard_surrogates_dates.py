"""Audit 2026-12, Runde 2: Eingabeabwehr nachgeschärft.

- R2-E2-03 / R2-E1-03: Zeichenketten werden NACH dem Parsen geprüft — NUL und
  einzelne UTF-16-Surrogate in jedem Wert und Schlüssel (auch Passwortfelder,
  auch UTF-16/32-kodierte Rümpfe) → 422 statt 500.
- R2-F-02: die Datumsgrenze gilt nur für Felder/Parameter, deren Name auf ein
  Datum deutet; Freitext („0815-12“ als Notiz oder Suche) geht durch.
- R1-C-06: das Pydantic-Präfix „Value error, “ verschwindet aus den Meldungen.
- R2-E2-02: ``PUT /api/auth/profile`` mit einer E-Mail, die keine Zeichenkette
  ist → 422.
"""
import asyncio
import json

import pytest
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from pydantic import ValidationError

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


def _client(app, db, user):
    def od():
        yield db

    app.dependency_overrides[get_db] = od
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def admin(main_app, db, test_admin):
    return _client(main_app, db, test_admin)


@pytest.fixture
def employee(main_app, db, test_user):
    return _client(main_app, db, test_user)


def _raw(client, method, url, raw: bytes):
    return client.request(method, url, content=raw, headers={"Content-Type": "application/json"})


# ------------------------------------------------- Surrogate / NUL (R2-E2-03)

@pytest.mark.parametrize("body", [
    b'{"note":"\\ud800"}',
    b'{"a":{"b":["x\\udfff"]}}',
    b'{"\\ud800":1}',
    b'{"password":"\\ud800"}',
    b'{"new_password":"ab\\udc00cd"}',
])
def test_lone_surrogate_is_rejected(body):
    with pytest.raises(input_guard._Reject) as ei:
        input_guard.check_json_body(body)
    assert ei.value.kind == "unicode"


def test_paired_surrogate_emoji_is_fine():
    input_guard.check_json_body('{"note":"\\ud83d\\ude00 ok"}'.encode())


@pytest.mark.parametrize("encoding", ["utf-16", "utf-16-le", "utf-32"])
def test_nul_in_utf16_or_utf32_body_is_rejected(encoding):
    with pytest.raises(input_guard._Reject) as ei:
        input_guard.check_json_body('{"note":"a\\u0000b"}'.encode(encoding))
    assert ei.value.kind == "nul"


def test_nul_in_password_field_is_rejected():
    with pytest.raises(input_guard._Reject):
        input_guard.check_json_body('{"password":"a\\u0000b"}'.encode("utf-16"))


def test_deeply_nested_string_is_checked():
    body = ("[" * 400) + '"\\ud800"' + ("]" * 400)
    with pytest.raises(input_guard._Reject):
        input_guard.check_json_body(body.encode())


def test_surrogate_in_working_hours_change_note_is_422(admin, test_user):
    r = _raw(admin, "POST", f"/api/admin/users/{test_user.id}/working-hours-changes",
             b'{"effective_from":"2027-06-01","weekly_hours":40,"note":"\\ud800"}')
    assert r.status_code == 422, r.text
    assert r.json()["detail"][0]["type"] == "string_unicode"


def test_surrogate_in_setting_value_is_422(admin):
    r = _raw(admin, "PUT", "/api/admin/settings/holiday_state", b'{"value":"\\ud800"}')
    assert r.status_code == 422, r.text


def test_surrogate_handler_net_for_encode_errors():
    """Netz hinter der Middleware: ein UnicodeEncodeError wegen Surrogaten wird 422."""
    exc = UnicodeEncodeError("utf-8", "\ud800", 0, 1, "surrogates not allowed")
    resp = asyncio.run(input_guard.value_error_handler(_FakeRequest(), exc))
    assert resp.status_code == 422
    assert json.loads(resp.body)["detail"] == input_guard.UNICODE_DETAIL


def test_surrogate_bytes_in_query_and_path_never_500(admin):
    """Query/Pfad: als UTF-8 kodierte Surrogat-Bytes werden ersetzt, nie 500."""
    assert admin.get("/api/admin/users?search=%ED%A0%80").status_code < 500
    assert admin.get("/api/admin/users/%ED%A0%80").status_code < 500
    with pytest.raises(input_guard._Reject):
        input_guard.check_query_and_path("/api/x\ud800", b"")


class _FakeRequest:
    method = "POST"
    scope = {}

    class url:  # noqa: N801
        path = "/api/x"


# --------------------------------------------- Datumsgrenze nur an Datumsfeldern (R2-F-02)

@pytest.mark.parametrize("body", [
    b'{"note":"0815-12"}',
    b'{"reason":"1234-56"}',
    b'{"last_name":"0815-12"}',
    b'{"description":"0049-30"}',
    b'{"proposed_note":"12345-67"}',
    b'{"search":"0815-12"}',
    b'{"x":"9999-12-31"}',
    b'{"title":"0001-01-01"}',
])
def test_free_text_that_looks_like_a_month_passes(body):
    input_guard.check_json_body(body)


@pytest.mark.parametrize("body", [
    b'{"date":"0815-12-01"}',
    b'{"month":"0815-12"}',
    b'{"start_date":"9999-12-31"}',
    b'{"effective_from":"0001-01-01"}',
    b'{"week_start":"9999-12-27"}',
    b'{"proposed_date":"9999-12-31"}',
    b'{"dates":["2026-01-01","9999-12-31"]}',
    b'{"entries":[{"date":"0001-01-01","note":"x"}]}',
    b'["9999-12-31"]',
    b'"9999-12-31"',
    b'{"by_day":{"9999-12-31":1}}',
])
def test_date_fields_are_still_bounded(body):
    with pytest.raises(input_guard._Reject) as ei:
        input_guard.check_json_body(body)
    assert ei.value.kind == "date_range"


def test_free_text_query_passes_date_query_rejected():
    input_guard.check_query_and_path("/api/admin/users", b"search=0815-12")
    input_guard.check_query_and_path("/api/admin/audit-log", b"search=1234-56&page=1")
    for qs in (b"month=0815-12", b"date_from=0001-01-01", b"end_date=9999-12-31",
               b"week_start=9999-12-27", b"before=9999-12-31T00:00:00"):
        with pytest.raises(input_guard._Reject):
            input_guard.check_query_and_path("/api/x", qs)


def test_user_search_for_number_like_month_is_200(admin):
    r = admin.get("/api/admin/users?search=0815-12")
    assert r.status_code == 200, r.text


def test_every_date_input_name_counts_as_date_key():
    """Wächter: jeder Name eines Datumsfelds im Rumpf und jedes Datums- bzw.
    Monats-Parameters der echten App fällt unter die Datumsprüfung — eine neue
    Route mit ungewohntem Namen fällt hier auf. Untypisierte Rümpfe
    (Arbeitszeit-Änderung: ``effective_from``) sind ausdrücklich aufgeführt."""
    from app.main import app

    spec = app.openapi()
    comp = spec["components"]["schemas"]
    names: set[str] = {"effective_from"}

    def walk(s, name=None, seen=()):
        if "$ref" in s:
            ref = s["$ref"].rsplit("/", 1)[-1]
            if ref not in seen:
                walk(comp[ref], name, seen + (ref,))
            return
        for key in ("allOf", "anyOf", "oneOf"):
            for part in s.get(key, []):
                walk(part, name, seen)
        if s.get("format") in ("date", "date-time") and name:
            names.add(name)
        for pn, ps in s.get("properties", {}).items():
            walk(ps, pn, seen)
        if "items" in s:
            walk(s["items"], name, seen)

    for methods in spec["paths"].values():
        for op in methods.values():
            for p in op.get("parameters", []):
                sch = p.get("schema", {})
                formats = {sch.get("format")} | {x.get("format") for x in sch.get("anyOf", [])}
                if formats & {"date", "date-time"} or p["name"] in ("month", "week_start", "before"):
                    names.add(p["name"])
            for ct, c in op.get("requestBody", {}).get("content", {}).items():
                if "json" in ct:
                    walk(c["schema"])
    missing = sorted(n for n in names if not input_guard.is_date_key(n))
    assert missing == []
    assert len(names) >= 12


@pytest.mark.parametrize("key", ["note", "reason", "search", "q", "name", "first_name", "last_name",
                                 "description", "label", "title", "department", "rejection_reason",
                                 "break_waiver_reason", "sunday_exception_reason", "proposed_note"])
def test_free_text_keys_are_never_date_keys(key):
    assert not input_guard.is_date_key(key)


# ------------------------------------------------- Präfix „Value error, “ (R1-C-06)

def test_value_error_prefix_is_removed():
    exc = RequestValidationError([{"type": "value_error", "loc": ("body", "password"),
                                   "msg": "Value error, Passwort zu leicht", "input": "x",
                                   "ctx": {"error": "e"}}])
    resp = asyncio.run(input_guard.validation_error_handler(None, exc))
    assert json.loads(resp.body)["detail"][0]["msg"] == "Passwort zu leicht"


def test_profile_email_message_has_no_prefix(employee):
    r = employee.put("/api/auth/profile", json={"email": "keine-mail"})
    assert r.status_code == 422
    # R3-E2-03: das Format prüft jetzt die Route (nur bei geänderter Adresse)
    # mit fester deutscher Meldung (``app.core.email_rules``).
    detail = r.json()["detail"]
    msg = detail if isinstance(detail, str) else detail[0]["msg"]
    assert not msg.startswith("Value error"), msg
    assert msg.startswith("Ungültiges E-Mail-Format"), msg


# ------------------------------------------------- Profil-E-Mail ohne Zeichenkette (R2-E2-02)

@pytest.mark.parametrize("value", [123, {"a": 1}, True, [1], 1.5])
def test_profile_email_non_string_is_validation_error(value):
    from app.routers.auth import UpdateProfileRequest

    with pytest.raises(ValidationError):
        UpdateProfileRequest(email=value)


@pytest.mark.parametrize("value", [123, {"a": 1}, True, ["a@example.invalid"]])
def test_profile_email_non_string_is_422(employee, value):
    r = employee.put("/api/auth/profile", json={"email": value})
    assert r.status_code == 422, r.text
