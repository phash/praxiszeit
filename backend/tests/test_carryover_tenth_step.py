"""R4-B3-01: Resturlaub im manuellen Übertrag nur in 0,1-Schritten — wie
„Urlaub ergänzen“. Urlaub rechnet auf 0,1 Tage; Hundertstel wurden still gerundet."""
import pytest
from pydantic import ValidationError

from app.schemas.year_carryover import CARRYOVER_STEP_DETAIL, YearCarryoverCreate


@pytest.mark.parametrize("days", [0, 0.5, 3.7, -2.5, 12.3, 50])
def test_tenth_steps_accepted(days):
    assert YearCarryoverCreate(vacation_days=days).vacation_days == days


@pytest.mark.parametrize("days", [0.25, 3.75, -0.05, 1.01])
def test_hundredths_rejected(days):
    with pytest.raises(ValidationError) as exc:
        YearCarryoverCreate(vacation_days=days)
    assert CARRYOVER_STEP_DETAIL in str(exc.value)


def test_overtime_hours_unchanged():
    assert YearCarryoverCreate(overtime_hours=7.25).overtime_hours == 7.25


def test_api_rejects_with_422(db, test_user, test_admin, monkeypatch):
    from tests.test_endpoints import test_app
    from tests.wh_change_helpers import admin_client
    c = admin_client(db, test_admin)
    try:
        r = c.put(f"/api/admin/users/{test_user.id}/carryovers/2026", json={"vacation_days": 3.75})
        assert r.status_code == 422, r.text
        assert CARRYOVER_STEP_DETAIL in r.text
    finally:
        test_app.dependency_overrides.clear()
