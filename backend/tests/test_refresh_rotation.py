"""Audit 2026-12 (R1-E1-03/R1-E2-05, ASVS 7.3.1/7.3.2): Refresh-Cookie wird bei
jedem ``/api/auth/refresh`` neu ausgestellt, läuft nach
``REFRESH_TOKEN_IDLE_HOURS`` ohne Refresh ab (Leerlaufgrenze) und nie später als
``REFRESH_TOKEN_EXPIRE_DAYS`` nach der Anmeldung (absolute Grenze, Claim ``at``).

Ohne Serverzustand: ein älteres, noch nicht abgelaufenes Cookie bleibt bis zu
seinem eigenen Ablauf nutzbar (mehrere Browser-Tabs); die absolute Grenze gilt
für jedes Cookie derselben Anmeldung.
"""
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database import get_db
from app.routers import auth as auth_router
from app.services import auth_service
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app

TEST_USER_PASSWORD = "testpassword123"  # noqa: S105 — conftest fixture


@pytest.fixture
def raw_client(db):
    def _override_db():
        yield db
    test_app.dependency_overrides[get_db] = _override_db
    auth_router._failed_logins.clear()
    with patch("app.routers.auth.set_superadmin_context"), \
         patch("app.middleware.auth.set_superadmin_context"), \
         patch("app.middleware.auth.set_tenant_context"):
        with TestClient(test_app) as c:
            yield c
    test_app.dependency_overrides.clear()
    auth_router._failed_logins.clear()


def _claims(token):
    return jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])


def _refresh_cookie(response):
    for header in response.headers.get_list("set-cookie"):
        if header.startswith("refresh_token="):
            return header
    return None


def _cookie_value(header):
    return header.split(";", 1)[0].split("=", 1)[1]


def _max_age(header):
    for part in header.split(";"):
        part = part.strip()
        if part.lower().startswith("max-age="):
            return int(part.split("=", 1)[1])
    return None


def _token(user, *, at, exp, with_at=True):
    payload = {"sub": str(user.id), "type": "refresh", "tv": user.token_version,
               "exp": exp, "tid": str(DEFAULT_TENANT_ID)}
    if with_at:
        payload["at"] = int(at.timestamp())
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def _login(client, user):
    r = client.post("/api/auth/login", json={"username": user.username, "password": TEST_USER_PASSWORD})
    assert r.status_code == 200, r.text
    return r


def test_login_cookie_carries_auth_time_and_idle_expiry(raw_client, test_user):
    before = datetime.now(timezone.utc)
    header = _refresh_cookie(_login(raw_client, test_user))
    claims = _claims(_cookie_value(header))
    assert abs(claims["at"] - before.timestamp()) < 5
    idle = settings.REFRESH_TOKEN_IDLE_HOURS * 3600
    assert claims["exp"] - claims["at"] <= idle + 5
    assert _max_age(header) <= idle
    # Cookie-Attribute unverändert
    low = header.lower()
    assert "httponly" in low and "path=/api/auth/refresh" in low and "samesite=lax" in low


def test_refresh_issues_a_new_cookie_with_same_auth_time(raw_client, test_user):
    now = datetime.now(timezone.utc)
    at = now - timedelta(hours=3)
    old = _token(test_user, at=at, exp=now + timedelta(hours=1))
    raw_client.cookies.set("refresh_token", old, path="/api/auth/refresh")
    r = raw_client.post("/api/auth/refresh")
    assert r.status_code == 200, r.text
    header = _refresh_cookie(r)
    assert header, "kein neues Refresh-Cookie"
    new = _cookie_value(header)
    assert new != old
    claims = _claims(new)
    assert claims["at"] == int(at.timestamp())
    assert claims["exp"] > int((now + timedelta(hours=1)).timestamp())


def test_idle_cookie_is_rejected(raw_client, test_user):
    now = datetime.now(timezone.utc)
    idle = timedelta(hours=settings.REFRESH_TOKEN_IDLE_HOURS)
    stale = _token(test_user, at=now - idle - timedelta(hours=1), exp=now - timedelta(minutes=1))
    raw_client.cookies.set("refresh_token", stale, path="/api/auth/refresh")
    assert raw_client.post("/api/auth/refresh").status_code == 401


def test_absolute_limit_from_login_is_kept(raw_client, test_user):
    now = datetime.now(timezone.utc)
    absolute = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    # 1 Minute vor der absoluten Grenze: Refresh geht, neues Cookie endet dort.
    at = now - absolute + timedelta(minutes=1)
    raw_client.cookies.set("refresh_token", _token(test_user, at=at, exp=now + timedelta(hours=1)),
                           path="/api/auth/refresh")
    r = raw_client.post("/api/auth/refresh")
    assert r.status_code == 200, r.text
    claims = _claims(_cookie_value(_refresh_cookie(r)))
    assert claims["exp"] <= int((at + absolute).timestamp()) + 1
    assert _max_age(_refresh_cookie(r)) <= 61


def test_cookie_past_absolute_limit_is_rejected_even_if_exp_is_later(raw_client, test_user):
    now = datetime.now(timezone.utc)
    at = now - timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS) - timedelta(minutes=1)
    raw_client.cookies.set("refresh_token", _token(test_user, at=at, exp=now + timedelta(hours=1)),
                           path="/api/auth/refresh")
    assert raw_client.post("/api/auth/refresh").status_code == 401


def test_cookie_from_before_the_update_keeps_its_absolute_limit(raw_client, test_user):
    """Altes Format ohne ``at`` (7 Tage ab Anmeldung): einmal angenommen,
    die Anmeldezeit wird aus ``exp`` zurückgerechnet."""
    now = datetime.now(timezone.utc)
    exp = now + timedelta(days=2)
    legacy = _token(test_user, at=now, exp=exp, with_at=False)
    raw_client.cookies.set("refresh_token", legacy, path="/api/auth/refresh")
    r = raw_client.post("/api/auth/refresh")
    assert r.status_code == 200, r.text
    claims = _claims(_cookie_value(_refresh_cookie(r)))
    derived_at = int((exp - timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)).timestamp())
    assert abs(claims["at"] - derived_at) <= 1
    assert claims["exp"] <= int(exp.timestamp()) + 1


def test_revoked_session_still_fails_after_rotation(raw_client, db, test_user):
    header = _refresh_cookie(_login(raw_client, test_user))
    test_user.token_version += 1
    db.commit()
    raw_client.cookies.set("refresh_token", _cookie_value(header), path="/api/auth/refresh")
    assert raw_client.post("/api/auth/refresh").status_code == 401


def test_create_refresh_token_defaults():
    tok = auth_service.create_refresh_token("u", 0, None)
    c = _claims(tok)
    assert c["type"] == "refresh" and "at" in c
    assert c["exp"] - c["at"] <= settings.REFRESH_TOKEN_IDLE_HOURS * 3600 + 1
