"""Audit 2026-12 Runde 3 (R3-E2-02): ``PUT /api/admin/users/{id}`` lehnt
``null`` in Feldern ab, die in der Datenbank nie leer sein dürfen — 422 mit
deutscher Meldung statt Serverfehler. Nullbare Felder (E-Mail, Austritt,
Verfallsdatum, Abteilung …) bleiben mit ``null`` zurücksetzbar.
"""
import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.middleware.auth import get_current_user
from tests.test_endpoints import test_app

NOT_NULL_FIELDS = (
    "username", "role", "first_name", "last_name", "calendar_color",
    "is_hidden", "exempt_from_arbzg", "is_night_worker", "receives_company_closures",
)


@pytest.fixture
def admin_client(db, test_admin):
    from app.core.limiter import limiter

    was = limiter.enabled
    limiter.enabled = False

    def _db():
        yield db

    test_app.dependency_overrides[get_db] = _db
    test_app.dependency_overrides[get_current_user] = lambda: test_admin
    yield TestClient(test_app, raise_server_exceptions=False)
    limiter.enabled = was
    test_app.dependency_overrides.clear()


@pytest.mark.parametrize("field", NOT_NULL_FIELDS)
def test_null_in_required_field_is_422(admin_client, test_user, field):
    r = admin_client.put(f"/api/admin/users/{test_user.id}", json={field: None})
    assert r.status_code == 422, (field, r.status_code, r.text[:300])
    assert "darf nicht leer sein" in r.text


@pytest.mark.parametrize("field", ("email", "last_work_day", "vacation_carryover_deadline", "department"))
def test_nullable_fields_still_accept_null(admin_client, test_user, field):
    r = admin_client.put(f"/api/admin/users/{test_user.id}", json={field: None})
    assert r.status_code == 200, (field, r.status_code, r.text[:300])
