"""Sicherheitsaudit 2026-11-28 (EXT-01): Admin-Konto-Uebernahme ohne
Passwort-Rueckfrage.

Wer ein unbeaufsichtigtes Admin-Fenster (oder ein gestohlenes Access-Token)
hat, konnte bisher ohne jeden Nachweis

* das Passwort einer anderen Person neu setzen (``set-password``) — auch das
  einer zweiten Verwaltungsperson, deren Konto damit dauerhaft uebernommen ist,
* ein neues Admin-Konto anlegen (``POST /admin/users`` mit ``role=admin``),
* ein vorhandenes Konto zur Verwaltung befoerdern (``PUT`` mit Rollenwechsel).

Seitdem verlangen diese drei Wege wie das 2FA-Ruecksetzen (S1-09) und der
Sicherungs-Download (S1-02) die Passwort-Rueckfrage
``auth.confirm_current_password`` (S1-06) — Feld ``current_password`` der
HANDELNDEN Person, getrennt vom neuen Passwort des Ziels (``password``).
Falsches Passwort → 400 (nie 401: der Client-Interceptor hielte das fuer eine
abgelaufene Sitzung), Fehlversuche zaehlen ins Step-up-Budget, nach dem Limit
429 und die Sitzung endet.
"""
import uuid

import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.middleware.auth import get_current_user, require_admin
from app.models import User, UserRole
from app.models import security_event as se
from app.models.security_event import SecurityEvent
from app.routers import auth as auth_router
from app.services import auth_service
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app

ADMIN_PW = "adminpassword123"  # noqa: S105 — conftest-Fixture test_admin
NEW_PW = "Neues" + "Kennwort1"
WRONG_PW = "falsch" + "es-Passwort"


@pytest.fixture(autouse=True)
def _clean():
    auth_router._failed_logins.clear()
    yield
    test_app.dependency_overrides.clear()
    auth_router._failed_logins.clear()


def _client_as(db, user):
    def _override_db():
        yield db
    test_app.dependency_overrides[get_db] = _override_db
    test_app.dependency_overrides[get_current_user] = lambda: user
    test_app.dependency_overrides[require_admin] = lambda: user
    return TestClient(test_app)


def _make_user(db, username, role=UserRole.EMPLOYEE):
    u = User(
        id=uuid.uuid4(), username=username, email=f"{username}@praxis.invalid",
        password_hash=auth_service.hash_password("Altes" + "Kennwort1"),
        first_name="Petra", last_name="Schulz", role=role, weekly_hours=40.0,
        vacation_days=30, work_days_per_week=5, is_active=True,
        tenant_id=DEFAULT_TENANT_ID,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _events(db, event):
    return db.query(SecurityEvent).filter(SecurityEvent.event == event).all()


def _new_user_body(username, role, **extra):
    body = {
        "username": username, "password": NEW_PW, "first_name": "Petra",
        "last_name": "Schulz", "role": role, "weekly_hours": 40,
        "vacation_days": 30, "work_days_per_week": 5,
    }
    body.update(extra)
    return body


# ── set-password ─────────────────────────────────────────────────────


class TestSetPasswordStepUp:
    def test_without_current_password_is_422(self, db, test_admin, test_user):
        old_hash = test_user.password_hash
        r = _client_as(db, test_admin).post(
            f"/api/admin/users/{test_user.id}/set-password", json={"password": NEW_PW})
        assert r.status_code == 422, r.text
        db.refresh(test_user)
        assert test_user.password_hash == old_hash

    def test_wrong_current_password_is_400_and_changes_nothing(self, db, test_admin, test_user):
        old_hash, old_tv = test_user.password_hash, test_user.token_version
        r = _client_as(db, test_admin).post(
            f"/api/admin/users/{test_user.id}/set-password",
            json={"password": NEW_PW, "current_password": WRONG_PW})
        assert r.status_code == 400, r.text
        assert r.json()["detail"] == "Passwort ist falsch"
        db.refresh(test_user)
        assert test_user.password_hash == old_hash
        assert test_user.token_version == old_tv
        assert _events(db, se.EVENT_ADMIN_SET_PASSWORD) == []

    def test_correct_current_password_sets_it(self, db, test_admin, test_user):
        r = _client_as(db, test_admin).post(
            f"/api/admin/users/{test_user.id}/set-password",
            json={"password": NEW_PW, "current_password": ADMIN_PW})
        assert r.status_code == 200, r.text
        db.refresh(test_user)
        assert auth_service.verify_password(NEW_PW, test_user.password_hash)
        # Rueckfrage landet nirgends: weder Antwort noch Protokoll.
        assert ADMIN_PW not in r.text
        rows = _events(db, se.EVENT_ADMIN_SET_PASSWORD)
        assert len(rows) == 1 and ADMIN_PW not in (rows[0].detail or "")

    def test_also_for_another_admin(self, db, test_admin):
        other = _make_user(db, "zweitverwaltung", role=UserRole.ADMIN)
        c = _client_as(db, test_admin)
        r = c.post(f"/api/admin/users/{other.id}/set-password", json={"password": NEW_PW})
        assert r.status_code == 422
        r = c.post(f"/api/admin/users/{other.id}/set-password",
                   json={"password": NEW_PW, "current_password": ADMIN_PW})
        assert r.status_code == 200, r.text

    def test_failures_count_into_stepup_budget_429(self, db, test_admin, test_user):
        c = _client_as(db, test_admin)
        tv_before = test_admin.token_version or 0
        codes = [
            c.post(f"/api/admin/users/{test_user.id}/set-password",
                   json={"password": NEW_PW, "current_password": WRONG_PW}).status_code
            for _ in range(auth_router._LOCKOUT_ATTEMPTS)
        ]
        assert codes == [400] * (auth_router._LOCKOUT_ATTEMPTS - 1) + [429], codes
        # gesperrt: auch das richtige Passwort hilft jetzt nicht mehr
        r = c.post(f"/api/admin/users/{test_user.id}/set-password",
                   json={"password": NEW_PW, "current_password": ADMIN_PW})
        assert r.status_code == 429
        db.refresh(test_admin)
        assert (test_admin.token_version or 0) == tv_before + 1, "Sitzung beendet"
        rows = _events(db, se.EVENT_PASSWORD_CHECK_LOCKOUT)
        assert len(rows) == 1 and rows[0].subject_user_id == test_admin.id


# ── Anlegen mit Rolle Admin ──────────────────────────────────────────


class TestCreateAdminStepUp:
    def test_create_admin_without_current_password_is_422(self, db, test_admin):
        r = _client_as(db, test_admin).post(
            "/api/admin/users", json=_new_user_body("neueverwaltung", "admin"))
        assert r.status_code == 422, r.text
        assert db.query(User).filter(User.username == "neueverwaltung").first() is None

    def test_create_admin_wrong_current_password_is_400(self, db, test_admin):
        r = _client_as(db, test_admin).post(
            "/api/admin/users",
            json=_new_user_body("neueverwaltung", "admin", current_password=WRONG_PW))
        assert r.status_code == 400, r.text
        assert db.query(User).filter(User.username == "neueverwaltung").first() is None
        assert _events(db, se.EVENT_USER_CREATED) == []

    def test_create_admin_with_current_password(self, db, test_admin):
        r = _client_as(db, test_admin).post(
            "/api/admin/users",
            json=_new_user_body("neueverwaltung", "admin", current_password=ADMIN_PW))
        assert r.status_code == 201, r.text
        assert "current_password" not in r.text and ADMIN_PW not in r.text
        created = db.query(User).filter(User.username == "neueverwaltung").first()
        assert created.role == UserRole.ADMIN
        # die Rueckfrage ist NICHT das Passwort des neuen Kontos
        assert auth_service.verify_password(NEW_PW, created.password_hash)

    def test_create_admin_failures_count_into_stepup_budget(self, db, test_admin):
        c = _client_as(db, test_admin)
        codes = [
            c.post("/api/admin/users", json=_new_user_body(
                f"neu{i}", "admin", current_password=WRONG_PW)).status_code
            for i in range(auth_router._LOCKOUT_ATTEMPTS)
        ]
        assert codes[-1] == 429, codes

    def test_create_employee_needs_no_current_password(self, db, test_admin):
        r = _client_as(db, test_admin).post(
            "/api/admin/users", json=_new_user_body("neuemitarbeiterin", "employee"))
        assert r.status_code == 201, r.text


# ── Rollenwechsel ────────────────────────────────────────────────────


class TestPromoteStepUp:
    def test_promote_without_current_password_is_422(self, db, test_admin, test_user):
        old_tv = test_user.token_version
        r = _client_as(db, test_admin).put(
            f"/api/admin/users/{test_user.id}", json={"role": "admin"})
        assert r.status_code == 422, r.text
        db.refresh(test_user)
        assert test_user.role == UserRole.EMPLOYEE
        assert test_user.token_version == old_tv
        assert _events(db, se.EVENT_USER_ROLE_CHANGED) == []

    def test_promote_wrong_current_password_is_400(self, db, test_admin, test_user):
        r = _client_as(db, test_admin).put(
            f"/api/admin/users/{test_user.id}",
            json={"role": "admin", "first_name": "Geaendert", "current_password": WRONG_PW})
        assert r.status_code == 400, r.text
        db.refresh(test_user)
        assert test_user.role == UserRole.EMPLOYEE
        assert test_user.first_name == "Test", "nichts teilweise geschrieben"

    def test_promote_with_current_password(self, db, test_admin, test_user):
        r = _client_as(db, test_admin).put(
            f"/api/admin/users/{test_user.id}",
            json={"role": "admin", "current_password": ADMIN_PW})
        assert r.status_code == 200, r.text
        assert "current_password" not in r.text and ADMIN_PW not in r.text
        db.refresh(test_user)
        assert test_user.role == UserRole.ADMIN
        assert len(_events(db, se.EVENT_USER_ROLE_CHANGED)) == 1

    def test_promote_failures_count_into_stepup_budget(self, db, test_admin, test_user):
        c = _client_as(db, test_admin)
        codes = [
            c.put(f"/api/admin/users/{test_user.id}",
                  json={"role": "admin", "current_password": WRONG_PW}).status_code
            for _ in range(auth_router._LOCKOUT_ATTEMPTS)
        ]
        assert codes[-1] == 429, codes

    def test_other_fields_need_no_current_password(self, db, test_admin, test_user):
        r = _client_as(db, test_admin).put(
            f"/api/admin/users/{test_user.id}",
            json={"first_name": "Geaendert", "role": "employee"})
        assert r.status_code == 200, r.text

    def test_editing_existing_admin_needs_no_current_password(self, db, test_admin):
        """Das Formular schickt die Rolle immer mit — ein unveraendertes
        ``admin`` ist keine Befoerderung."""
        other = _make_user(db, "zweitverwaltung", role=UserRole.ADMIN)
        r = _client_as(db, test_admin).put(
            f"/api/admin/users/{other.id}", json={"first_name": "Geaendert", "role": "admin"})
        assert r.status_code == 200, r.text

    def test_demote_needs_no_current_password(self, db, test_admin):
        """Herabstufen nimmt Rechte weg, verschafft keinen Zugang; die
        Letzter-Admin-Sperre (#489) bleibt die Schutzregel dort."""
        other = _make_user(db, "zweitverwaltung", role=UserRole.ADMIN)
        r = _client_as(db, test_admin).put(
            f"/api/admin/users/{other.id}", json={"role": "employee"})
        assert r.status_code == 200, r.text
        db.refresh(other)
        assert other.role == UserRole.EMPLOYEE

    def test_current_password_is_never_stored_on_the_user(self, db, test_admin, test_user):
        """``update_user`` schreibt ``update_data`` per setattr — das Feld der
        Rueckfrage darf dort nie ankommen."""
        r = _client_as(db, test_admin).put(
            f"/api/admin/users/{test_user.id}",
            json={"first_name": "Geaendert", "current_password": ADMIN_PW})
        assert r.status_code == 200, r.text
        assert not hasattr(test_user, "current_password") or \
            getattr(test_user, "current_password", None) != ADMIN_PW


# ── Reaktivieren eines Verwaltungskontos (Review-Nachzug) ────────────


def _deactivated(db, username, role):
    u = _make_user(db, username, role=role)
    u.is_active = False
    db.commit()
    db.refresh(u)
    return u


class TestReactivateAdminStepUp:
    """Ein deaktiviertes Admin-Konto wieder zu aktivieren verschafft denselben
    Verwaltungszugang wie eine Befoerderung (das alte Passwort gilt weiter) —
    also dieselbe Rueckfrage. Mitarbeitende reaktivieren bleibt ohne."""

    def test_reactivate_admin_without_current_password_is_422(self, db, test_admin):
        gone = _deactivated(db, "ehemaligeverwaltung", UserRole.ADMIN)
        r = _client_as(db, test_admin).post(f"/api/admin/users/{gone.id}/reactivate")
        assert r.status_code == 422, r.text
        db.refresh(gone)
        assert gone.is_active is False
        assert _events(db, se.EVENT_USER_REACTIVATED) == []

    def test_reactivate_admin_wrong_current_password_is_400(self, db, test_admin):
        gone = _deactivated(db, "ehemaligeverwaltung", UserRole.ADMIN)
        r = _client_as(db, test_admin).post(
            f"/api/admin/users/{gone.id}/reactivate", json={"current_password": WRONG_PW})
        assert r.status_code == 400, r.text
        db.refresh(gone)
        assert gone.is_active is False
        assert _events(db, se.EVENT_USER_REACTIVATED) == []

    def test_reactivate_admin_with_current_password(self, db, test_admin):
        gone = _deactivated(db, "ehemaligeverwaltung", UserRole.ADMIN)
        r = _client_as(db, test_admin).post(
            f"/api/admin/users/{gone.id}/reactivate", json={"current_password": ADMIN_PW})
        assert r.status_code == 200, r.text
        assert "current_password" not in r.text and ADMIN_PW not in r.text
        db.refresh(gone)
        assert gone.is_active is True
        rows = _events(db, se.EVENT_USER_REACTIVATED)
        assert len(rows) == 1 and ADMIN_PW not in (rows[0].detail or "")

    def test_reactivate_admin_failures_count_into_stepup_budget(self, db, test_admin):
        gone = _deactivated(db, "ehemaligeverwaltung", UserRole.ADMIN)
        c = _client_as(db, test_admin)
        codes = [
            c.post(f"/api/admin/users/{gone.id}/reactivate",
                   json={"current_password": WRONG_PW}).status_code
            for _ in range(auth_router._LOCKOUT_ATTEMPTS)
        ]
        assert codes == [400] * (auth_router._LOCKOUT_ATTEMPTS - 1) + [429], codes
        db.refresh(gone)
        assert gone.is_active is False

    def test_reactivate_employee_needs_no_current_password(self, db, test_admin):
        gone = _deactivated(db, "ehemaligemitarbeiterin", UserRole.EMPLOYEE)
        r = _client_as(db, test_admin).post(f"/api/admin/users/{gone.id}/reactivate")
        assert r.status_code == 200, r.text
        db.refresh(gone)
        assert gone.is_active is True

    def test_already_active_admin_needs_no_current_password(self, db, test_admin):
        """Kein Zustandswechsel, kein neuer Zugang — wie bisher 200."""
        other = _make_user(db, "zweitverwaltung", role=UserRole.ADMIN)
        r = _client_as(db, test_admin).post(f"/api/admin/users/{other.id}/reactivate")
        assert r.status_code == 200, r.text

    def test_direct_call_without_body_rejects_admin_reactivation_cleanly(self, db, test_admin):
        """Direktaufruf (wie test_concurrency) ohne Body: der Body(None)-
        Platzhalter darf nicht als Body gelesen werden — saubere 422."""
        from fastapi import HTTPException
        from app.routers import admin_users as admin_users_router
        gone = _deactivated(db, "ehemaligeverwaltung", UserRole.ADMIN)
        with pytest.raises(HTTPException) as exc:
            admin_users_router.reactivate_user(
                user_id=str(gone.id), db=db, current_user=test_admin)
        assert exc.value.status_code == 422
