"""Einmaliger Hinweis für Verwaltungskonten („Jahresgruß“, Migration 082).

``POST /api/auth/notice/seen`` mit ``{key}`` merkt sich den zuletzt gesehenen
Hinweis in ``users.last_seen_notice`` — serverseitig, also geräteübergreifend.

* nur Rolle Admin (Mitarbeitende → 403), nur die eigene Person,
* nicht unter „Login als“ (403, nichts geschrieben),
* Schlüssel nur aus ``app.core.notices.KNOWN_NOTICE_KEYS`` (sonst 422),
* idempotent, Feld steht in ``/api/auth/me`` und im Art.-15/20-Auszug.
"""
import uuid

from fastapi import Request
from fastapi.testclient import TestClient

from app.core.notices import KNOWN_NOTICE_KEYS, YEAR_GREETING_NOTICE_KEY
from app.middleware.auth import get_current_user
from app.models import User, UserRole
from app.services import auth_service, lifecycle_service
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import (  # noqa: F401 — Fixtures
    _db_session, admin_client, admin_user, employee_client, employee_user, tenant,
    endpoints_app, unauthenticated_client,
)

URL = "/api/auth/notice/seen"
KEY = YEAR_GREETING_NOTICE_KEY


def test_key_is_known_and_fits_the_column():
    assert KEY == "jahresgruss-2026"
    assert KEY in KNOWN_NOTICE_KEYS
    assert all(0 < len(k) <= 40 for k in KNOWN_NOTICE_KEYS)


def test_admin_marks_notice_as_seen_and_me_shows_it(admin_client, admin_user, _db_session):
    assert admin_client.get("/api/auth/me").json()["last_seen_notice"] is None
    r = admin_client.post(URL, json={"key": KEY})
    assert r.status_code == 200, r.text
    assert r.json()["last_seen_notice"] == KEY
    _db_session.refresh(admin_user)
    assert admin_user.last_seen_notice == KEY
    assert admin_client.get("/api/auth/me").json()["last_seen_notice"] == KEY


def test_marking_is_idempotent(admin_client):
    first = admin_client.post(URL, json={"key": KEY})
    second = admin_client.post(URL, json={"key": KEY})
    assert first.status_code == second.status_code == 200
    assert second.json()["last_seen_notice"] == KEY


def test_only_own_account_is_marked(admin_client, admin_user, _db_session):
    other = User(
        username="zweite", email="zweite@test.de",
        password_hash=auth_service.hash_password("ZweiteAdmin2025!"),
        first_name="Clara", last_name="Vogt", role=UserRole.ADMIN, weekly_hours=40.0,
        vacation_days=30, work_days_per_week=5, is_active=True, tenant_id=DEFAULT_TENANT_ID,
    )
    _db_session.add(other)
    _db_session.commit()
    # Ein mitgeschicktes Fremdfeld ändert nichts an der Zielperson.
    r = admin_client.post(URL, json={"key": KEY, "user_id": str(other.id)})
    assert r.status_code == 200, r.text
    _db_session.refresh(other)
    _db_session.refresh(admin_user)
    assert other.last_seen_notice is None
    assert admin_user.last_seen_notice == KEY


def test_employee_gets_403(employee_client, employee_user, _db_session):
    r = employee_client.post(URL, json={"key": KEY})
    assert r.status_code == 403, r.text
    _db_session.refresh(employee_user)
    assert employee_user.last_seen_notice is None


def test_unknown_key_is_422(admin_client, admin_user, _db_session):
    for body in ({"key": "jahresgruss-2025"}, {"key": ""}, {"key": "x" * 41}, {}):
        r = admin_client.post(URL, json=body)
        assert r.status_code == 422, (body, r.text)
    _db_session.refresh(admin_user)
    assert admin_user.last_seen_notice is None


def test_requires_auth(unauthenticated_client):
    assert unauthenticated_client.post(URL, json={"key": KEY}).status_code in (401, 403)


def test_impersonation_never_marks(admin_client, admin_user, _db_session):
    """„Login als“ gehört der echten Person — auch wenn die angesehene Person
    selbst Admin ist, wird nichts gesetzt."""
    def _override(request: Request):
        request.state.is_impersonating = True
        request.state.impersonator_id = str(uuid.uuid4())
        return admin_user
    endpoints_app.dependency_overrides[get_current_user] = _override
    r = TestClient(endpoints_app).post(URL, json={"key": KEY})
    assert r.status_code == 403, r.text
    _db_session.refresh(admin_user)
    assert admin_user.last_seen_notice is None


def test_field_not_in_user_list_response():
    from app.schemas.user import UserListResponse, UserResponse
    assert "last_seen_notice" in UserResponse.model_fields
    assert "last_seen_notice" not in UserListResponse.model_fields


def test_art15_export_contains_field(admin_user, _db_session):
    admin_user.last_seen_notice = KEY
    _db_session.commit()
    assert lifecycle_service._user_dict(_db_session, admin_user)["last_seen_notice"] == KEY


def test_art20_export_contains_field(admin_client, admin_user, _db_session):
    admin_user.last_seen_notice = KEY
    _db_session.commit()
    r = admin_client.get("/api/auth/me/export")
    assert r.status_code == 200, r.text
    assert r.json()["stammdaten"]["last_seen_notice"] == KEY
