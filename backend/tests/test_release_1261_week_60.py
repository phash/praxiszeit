"""Release-Review 1.26.1 (C1/M1/A1/A2): Blockwoche mit genau 60:00 h.

Seit #592 gilt die 60-h-Grenze den Netto-Minuten; die Σ der 6-stelligen
Tageswerte ergibt bei krummen Tagen 60,000001 h und wird so gespeichert
(``test_work_blocks_validation.py::EXACT_60_UNEVEN``). Die Leseschemas
(``UserResponse``, ``WorkingHoursChangeResponse``) erbten aber ``le=60`` aus den
Eingabeschemas → HTTP 500 nach dem Commit und dauerhaft für die Person. Das
Anlegeformular schickt ``weekly_hours`` aus ``deriveTargets`` (60.000001) mit →
die Feldgrenze von ``UserCreate`` lehnte vor der Ableitung mit 422 ab.
"""
from app.services.timezone_service import today_local
from tests.test_endpoints import (  # noqa: F401 — Fixtures
    _db_session, admin_client, admin_user, employee_user, endpoints_app, tenant,
)
from tests.test_work_blocks_validation import EXACT_60_UNEVEN

NEW_USER = {
    "username": "sechzig", "first_name": "Sechzig", "last_name": "Stunden",
    "vacation_days": 30, "password": "Kiesel-Laterne-47Abend",
}


def test_create_user_with_exact_60h_block_week_and_read_back(admin_client):
    # weekly_hours wie das Formular (deriveTargets, Millionstel) — der Server leitet neu ab.
    resp = admin_client.post("/api/admin/users", json={
        **NEW_USER, "weekly_hours": 60.000001, "work_blocks": EXACT_60_UNEVEN})
    assert resp.status_code == 201, resp.text
    uid = resp.json()["user"]["id"]
    assert abs(resp.json()["user"]["weekly_hours"] - 60) < 1e-5

    got = admin_client.get(f"/api/admin/users/{uid}")
    assert got.status_code == 200, got.text
    assert abs(got.json()["weekly_hours"] - 60) < 1e-5
    listed = admin_client.get("/api/admin/users")
    assert listed.status_code == 200, listed.text
    hist = admin_client.get(f"/api/admin/users/{uid}/working-hours-changes")
    assert hist.status_code == 200, hist.text


def test_working_hours_change_with_exact_60h_block_week_and_read_back(admin_client, employee_user):
    body = {"effective_from": today_local().isoformat(), "blocks": EXACT_60_UNEVEN}
    resp = admin_client.post(f"/api/admin/users/{employee_user.id}/working-hours-changes", json=body)
    assert resp.status_code == 201, resp.text
    assert abs(resp.json()["weekly_hours"] - 60) < 1e-5

    hist = admin_client.get(f"/api/admin/users/{employee_user.id}/working-hours-changes")
    assert hist.status_code == 200, hist.text
    got = admin_client.get(f"/api/admin/users/{employee_user.id}")
    assert got.status_code == 200, got.text
    assert abs(got.json()["weekly_hours"] - 60) < 1e-5


def test_user_create_still_rejects_more_than_60h():
    import pytest
    from pydantic import ValidationError

    from app.schemas.user import UserCreate

    with pytest.raises(ValidationError):
        UserCreate(**NEW_USER, weekly_hours=60.5)
