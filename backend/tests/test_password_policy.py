"""Audit 2026-12 (R1-E1-02): Passwortregel mit Liste gängiger Passwörter und
Kontextwörtern — eine Regel (``app.core.password_policy``) an allen Wegen, die
ein Passwort setzen. Bestehende Passwörter bleiben gültig (der Login prüft
nichts davon)."""
import pytest
from fastapi.testclient import TestClient

from app.core import password_policy as pp
from app.database import get_db
from app.middleware.auth import get_current_user, require_admin
from app.routers import auth as auth_router
from app.services import auth_service
from tests.test_endpoints import test_app

ADMIN_PW = "adminpassword123"  # noqa: S105 — conftest-Fixture test_admin
USER_PW = "testpassword123"  # noqa: S105 — conftest-Fixture test_user

# Erfüllen die alte Regel (Länge, Klassen), sind aber leicht zu erraten.
WEAK = ["Passwort123", "Praxis2026!", "Sommer2026!", "P@ssw0rt123", "Admin2025!",
        "Winter2025!!", "Praxis-Zeit2026", "Fussball1234", "Hallo123456", "Dezember2026"]
STRONG = ["KorrektPferdBatterie9", "Kartei-Wolke-73Abend", "Erstzugang2026!"]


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


# ------------------------------------------------------------------ Regel

def test_embedded_list_is_large_enough():
    # ASVS 6.2.4 verlangt mindestens die 3000 häufigsten Passwörter.
    assert pp.common_list_size() >= 3000


@pytest.mark.parametrize("pw", WEAK)
def test_common_passwords_are_rejected(pw):
    assert pp.password_rule_error(pw) == pp.COMMON_DETAIL


@pytest.mark.parametrize("pw", STRONG)
def test_uncommon_passwords_pass(pw):
    assert pp.password_rule_error(pw) is None


def test_check_is_case_insensitive_and_normalised():
    assert pp.password_rule_error("PASSWORT123a") == pp.COMMON_DETAIL
    assert pp.password_rule_error("$OMMER-2026!x") == pp.COMMON_DETAIL


def test_short_context_words_count():
    # Dreibuchstabige Namen und Monate („Mai“) sind ebenso naheliegend.
    assert pp.password_rule_error("Mai2026!!!") == pp.COMMON_DETAIL
    ctx = pp.context_for("ali.k", "Ali", "Kaya")
    assert pp.password_rule_error("Ali-2026!!!", ctx) == pp.COMMON_DETAIL


def test_overlong_password_is_rejected_before_normalising():
    import time

    long_pw = "Aa" + "1" * 200_000 + "a"
    t0 = time.monotonic()
    assert pp.password_rule_error(long_pw) == pp.MAX_LENGTH_DETAIL
    assert time.monotonic() - t0 < 1
    assert pp.password_rule_error("Kartei-Wolke-73Abend" + "x" * 100) is None


def test_existing_rule_still_applies_first():
    assert pp.password_rule_error("Kurz1A") == pp.LENGTH_DETAIL
    assert pp.password_rule_error("ohnegrossbuchstaben1") == pp.UPPER_DETAIL


@pytest.mark.parametrize("pw", ["Schulz2026!!", "Petra.Schulz1", "Pschulz-2026", "Lindenplatz2026"])
def test_context_words_are_rejected(pw):
    ctx = pp.context_for("pschulz", "Petra", "Schulz", "petra.schulz@praxis.invalid",
                         "Praxis am Lindenplatz")
    assert pp.password_rule_error(pw, ctx) == pp.COMMON_DETAIL
    assert pp.password_rule_error(pw) in (None, pp.COMMON_DETAIL)


# --------------------------------------------------------------- HTTP-Wege

def _new_user_body(username, password, **extra):
    body = {
        "username": username, "password": password, "first_name": "Petra",
        "last_name": "Schulz", "role": "employee", "weekly_hours": 40,
        "vacation_days": 30, "work_days_per_week": 5,
    }
    body.update(extra)
    return body


@pytest.mark.parametrize("pw", ["Passwort123", "Praxis2026!", "Schulz2026!!", "Petra-2026!"])
def test_create_user_rejects_weak_or_contextual_password(db, test_admin, pw):
    r = _client_as(db, test_admin).post("/api/admin/users", json=_new_user_body("pschulz", pw))
    assert r.status_code == 422, r.text
    assert pp.COMMON_DETAIL in r.text


def test_create_user_accepts_passphrase(db, test_admin):
    r = _client_as(db, test_admin).post(
        "/api/admin/users", json=_new_user_body("pschulz", "KorrektPferdBatterie9"))
    assert r.status_code in (200, 201), r.text


@pytest.mark.parametrize("pw", ["Passwort123", "Test-User2026"])
def test_set_password_rejects_weak_or_target_context(db, test_admin, test_user, pw):
    old_hash = test_user.password_hash
    r = _client_as(db, test_admin).post(
        f"/api/admin/users/{test_user.id}/set-password",
        json={"password": pw, "current_password": ADMIN_PW})
    assert r.status_code == 422, r.text
    assert pp.COMMON_DETAIL in r.text
    db.refresh(test_user)
    assert test_user.password_hash == old_hash


@pytest.mark.parametrize("pw", ["Sommer2026!", "Test-User2026"])
def test_change_password_rejects_weak_or_own_context(db, test_user, pw):
    old_hash = test_user.password_hash
    r = _client_as(db, test_user).post(
        "/api/auth/change-password",
        json={"current_password": USER_PW, "new_password": pw})
    assert r.status_code == 422, r.text
    assert pp.COMMON_DETAIL in r.text
    db.refresh(test_user)
    assert test_user.password_hash == old_hash


def test_existing_weak_password_still_logs_in(db, test_user):
    """Bestandskonten: die Regel greift nur beim Setzen."""
    test_user.password_hash = auth_service.hash_password("Passwort123")
    db.commit()

    def _override_db():
        yield db
    test_app.dependency_overrides[get_db] = _override_db
    from unittest.mock import patch

    with patch("app.routers.auth.set_superadmin_context"):  # SQLite kennt kein SET LOCAL
        r = TestClient(test_app).post(
            "/api/auth/login", json={"username": test_user.username, "password": "Passwort123"})
    assert r.status_code == 200, r.text


# ------------------------------------------------------------------- CLI

def test_cli_prompt_rejects_weak_then_accepts(monkeypatch, capsys):
    from app.cli import reset_admin_password as cli

    answers = iter(["Sommer2026!", "Sommer2026!", "Schulz-2026!", "Schulz-2026!",
                    "KorrektPferdBatterie9", "KorrektPferdBatterie9"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": next(answers))
    pw = cli._prompt_password(pp.context_for("pschulz", "Petra", "Schulz"))
    assert pw == "KorrektPferdBatterie9"
    err = capsys.readouterr().err
    assert err.count(pp.COMMON_DETAIL) == 2
