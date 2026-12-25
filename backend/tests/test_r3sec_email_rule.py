"""Audit 2026-12 Runde 3 (R3-E2-03): EINE lockere E-Mail-Regel für Anlegen,
Verwaltung und Profil (``app.core.email_rules``).

On-prem ist die Adresse rein informativ (kein Versand) — interne Domains wie
``praxis.local`` (Vorgabe der Installer) oder ein einzelner Rechnername sind
gültig. Das Profil prüft nur eine GEÄNDERTE Adresse: eine Bestandsadresse
sperrt das Speichern von Vor-/Nachname nie. Meldungen sind deutsch.
"""
import pytest
from fastapi.testclient import TestClient

from app.core.email_rules import EMAIL_FORMAT_DETAIL, email_format_error
from app.database import get_db
from app.middleware.auth import get_current_user
from tests.test_endpoints import test_app

VALID = (
    "admin@praxis.local", "a@b", "empfang@intranet", "petra.schulz@praxis-schulz.de",
    "jürgen@müller-praxis.de", "x+tag@example.org", "o'brien@example.org",
    "a" * 64 + "@" + "b" * 63 + ".de",
)
INVALID = (
    "kein-email", "a@", "@b", "a@@b", "a@b@c", "a b@c.de", " @c.de", "<script>@x.de",
    "a@b..de", "a@.b.de", "a@b.de.", "a@-b.de", "a@b-.de", "a@b_c.de", "a\u0000@b.de",
    "a" * 65 + "@b.de", "a@" + "b" * 64 + ".de", "a@" + ("b" * 60 + ".") * 5 + "de",
)


@pytest.mark.parametrize("value", VALID)
def test_rule_accepts(value):
    assert email_format_error(value) is None


@pytest.mark.parametrize("value", INVALID)
def test_rule_rejects(value):
    assert email_format_error(value) == EMAIL_FORMAT_DETAIL


def test_rule_rejects_non_string():
    assert email_format_error(123) == EMAIL_FORMAT_DETAIL


def test_detail_is_german():
    assert "E-Mail" in EMAIL_FORMAT_DETAIL and "special-use" not in EMAIL_FORMAT_DETAIL


@pytest.fixture
def client_for(db):
    from app.core.limiter import limiter

    was = limiter.enabled
    limiter.enabled = False

    def _db():
        yield db

    test_app.dependency_overrides[get_db] = _db

    def make(user):
        test_app.dependency_overrides[get_current_user] = lambda: user
        return TestClient(test_app, raise_server_exceptions=False)

    yield make
    limiter.enabled = was
    test_app.dependency_overrides.clear()


def _create_body(username, email):
    return {
        "username": username, "email": email, "first_name": "Greta", "last_name": "Sommer",
        "password": "Kobalt" + "Fenster" + "Rabe" + "71q", "weekly_hours": 20, "vacation_days": 30,
        "work_days_per_week": 5, "role": "employee",
    }


def test_create_accepts_internal_domain(client_for, test_admin):
    r = client_for(test_admin).post("/api/admin/users", json=_create_body("greta", "greta@praxis.local"))
    assert r.status_code in (200, 201), r.text[:300]


@pytest.mark.parametrize("value", ("kein-email", "<script>@x.de"))
def test_create_rejects_invalid(client_for, test_admin, value):
    r = client_for(test_admin).post("/api/admin/users", json=_create_body("greta", value))
    assert r.status_code == 422, r.text[:300]
    assert EMAIL_FORMAT_DETAIL in r.text


def test_create_stores_trimmed(client_for, test_admin, db):
    from app.models import User

    r = client_for(test_admin).post("/api/admin/users", json=_create_body("greta", "  greta@praxis.de "))
    assert r.status_code in (200, 201), r.text[:300]
    assert db.query(User).filter(User.username == "greta").one().email == "greta@praxis.de"


def test_admin_put_accepts_internal_domain(client_for, test_admin, test_user):
    r = client_for(test_admin).put(f"/api/admin/users/{test_user.id}", json={"email": "r3@praxis.local"})
    assert r.status_code == 200, r.text[:300]


def test_admin_put_rejects_invalid_in_german(client_for, test_admin, test_user):
    r = client_for(test_admin).put(f"/api/admin/users/{test_user.id}", json={"email": "kein-email"})
    assert r.status_code == 422, r.text[:300]
    assert EMAIL_FORMAT_DETAIL in r.text


def test_profile_unchanged_legacy_address_does_not_block(client_for, test_user, db):
    test_user.email = "kein-email"  # Bestand aus der Zeit ohne Prüfung beim Anlegen
    db.commit()
    r = client_for(test_user).put("/api/auth/profile",
                                  json={"first_name": "Petra", "last_name": "Schulz", "email": "kein-email"})
    assert r.status_code == 200, r.text[:300]
    db.refresh(test_user)
    assert test_user.first_name == "Petra"


def test_profile_installer_default_address(client_for, test_user, db):
    test_user.email = "admin@praxis.local"
    db.commit()
    r = client_for(test_user).put("/api/auth/profile",
                                  json={"first_name": "Petra", "last_name": "Schulz", "email": "admin@praxis.local"})
    assert r.status_code == 200, r.text[:300]


def test_profile_change_to_internal_domain(client_for, test_user):
    r = client_for(test_user).put("/api/auth/profile", json={"email": "petra@praxis.lan"})
    assert r.status_code == 200, r.text[:300]


def test_profile_change_to_invalid_is_422_german(client_for, test_user):
    r = client_for(test_user).put("/api/auth/profile", json={"email": "kein-email"})
    assert r.status_code == 422, r.text[:300]
    assert EMAIL_FORMAT_DETAIL in r.text


def test_profile_non_string_is_422(client_for, test_user):
    r = client_for(test_user).put("/api/auth/profile", json={"email": {"a": 1}})
    assert r.status_code == 422, r.text[:300]


# Start-Konto aus der Konfiguration: dieselbe Regel, aber nie ein Startabbruch.
@pytest.fixture
def bootstrap_db():
    from app.database import Base
    from app.models.tenant import Tenant
    from tests.conftest import DEFAULT_TENANT_ID, TestingSessionLocal, engine

    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    session.add(Tenant(id=DEFAULT_TENANT_ID, name="Default", slug="default", is_active=True, mode="single"))
    session.commit()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.mark.parametrize("configured,stored", (
    ("admin@praxis.local", "admin@praxis.local"),
    ("  chefin@praxis.de ", "chefin@praxis.de"),
    ("kein-email", None),
))
def test_bootstrap_admin_email(bootstrap_db, monkeypatch, capsys, configured, stored):
    from app import main as app_main
    from app.models import User, UserRole
    from tests.conftest import DEFAULT_TENANT_ID

    monkeypatch.setattr(app_main.settings, "ADMIN_USERNAME", "admin")
    monkeypatch.setattr(app_main.settings, "ADMIN_PASSWORD", "Kobalt" + "Fenster" + "Rabe" + "71q")
    monkeypatch.setattr(app_main.settings, "ADMIN_EMAIL", configured)
    app_main._bootstrap_admin(bootstrap_db, DEFAULT_TENANT_ID)
    admin = bootstrap_db.query(User).filter(User.role == UserRole.ADMIN).one()
    assert admin.email == stored
    out = capsys.readouterr().out
    assert ("E-Mail" in out and "nicht übernommen" in out) == (stored is None)
