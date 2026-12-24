"""#613 Pflichtfälle: verkürzter Tag, 24./31.12., Betriebsferien, Halbtag,
festes Monats-Soll und MiLoG im Wechsel. Woche 1 Mo–Fr 4 h, Woche 2 Mo–Fr 8 h
(Stichtag 14.12.2026: 21.12. = Woche 2, 28.12. = Woche 1)."""
from datetime import date
from decimal import Decimal

import pytest

from app.models import Absence, AbsenceType, ReducedDay
from app.models.system_setting import SystemSetting
from app.services import calculation_service as cs, milog_service
from tests.conftest import DEFAULT_TENANT_ID
from tests.rotation_fixtures import rotation_row
from tests.wh_change_helpers import admin_client, freeze
from tests.test_endpoints import test_app

W4, W8 = [4, 4, 4, 4, 4], [8, 8, 8, 8, 8]


@pytest.fixture
def rot_user(db, test_user):
    rotation_row(db, test_user, date(2026, 12, 1), [W4, W8])
    return test_user


def _target(db, user, d):
    return cs.get_range_target(db, user, d, d)


def test_plain_days_follow_cycle_week(db, rot_user):
    assert _target(db, rot_user, date(2026, 12, 21)) == Decimal("8")
    assert _target(db, rot_user, date(2026, 12, 28)) == Decimal("4")


def test_dec24_half_day_halves_the_cycle_week_target(db, rot_user):
    db.add(SystemSetting(key="special_day_dec24_mode", value="half_day", tenant_id=DEFAULT_TENANT_ID))
    db.commit()
    assert _target(db, rot_user, date(2026, 12, 24)) == Decimal("4")      # Woche 2: 8 h × 0,5


def test_dec31_max_hours_caps_the_cycle_week_target(db, rot_user):
    db.add(SystemSetting(key="special_day_dec31_mode", value="max_hours", tenant_id=DEFAULT_TENANT_ID))
    db.add(SystemSetting(key="special_day_dec31_max_hours", value="6", tenant_id=DEFAULT_TENANT_ID))
    db.commit()
    assert _target(db, rot_user, date(2026, 12, 31)) == Decimal("4")      # Woche 1: min(4, 6)


def test_reduced_day_caps_cycle_week_target(db, rot_user):
    db.add(ReducedDay(tenant_id=DEFAULT_TENANT_ID, date=date(2026, 12, 22), label="Feier", max_hours=5))
    db.commit()
    assert _target(db, rot_user, date(2026, 12, 22)) == Decimal("5")      # Woche 2: min(8, 5)


def test_half_day_absence_halves_cycle_week_target(db, rot_user):
    db.add(Absence(user_id=rot_user.id, tenant_id=DEFAULT_TENANT_ID, date=date(2026, 12, 21),
                   type=AbsenceType.VACATION, hours=4, half_day=True))
    db.commit()
    assert _target(db, rot_user, date(2026, 12, 21)) == Decimal("4")
    assert cs.get_vacation_account(db, rot_user, 2026)["used_days"] == Decimal("0.5")


def test_company_closure_books_cycle_week_target(db, rot_user, test_admin, monkeypatch):
    freeze(monkeypatch, date(2026, 12, 1))
    client = admin_client(db, test_admin)
    try:
        r = client.post("/api/company-closures/", json={
            "name": "Praxis zu", "start_date": "2026-12-21", "end_date": "2026-12-30", "counts_as_vacation": True})
        assert r.status_code == 201, r.text
    finally:
        test_app.dependency_overrides.clear()
    hours = {a.date: Decimal(str(a.hours)) for a in db.query(Absence).filter(Absence.user_id == rot_user.id)}
    assert hours[date(2026, 12, 21)] == Decimal("8")
    assert hours[date(2026, 12, 28)] == Decimal("4")


def test_milog_agreed_hours_from_mean(db, rot_user):
    # Mittel (20 h + 40 h) ÷ 2 = 30 h/Woche × 13/3 = 130 h
    assert milog_service.agreed_monthly_hours(db, rot_user, date(2027, 1, 15)) == Decimal("130")


def test_fixed_monthly_target_holiday_credit_uses_cycle_week(db, test_user):
    from app.models import PublicHoliday
    row = rotation_row(db, test_user, date(2026, 12, 1), [W4, W8], commit=False)
    row.track_hours = True
    row.milog_working_time_account = True
    row.agreed_monthly_hours = 40
    row.use_fixed_monthly_target = True
    db.add(PublicHoliday(date=date(2027, 1, 6), name="Heilige Drei Könige", year=2027, tenant_id=DEFAULT_TENANT_ID))
    db.commit()
    assert cs.get_monthly_target(db, test_user, 2027, 1) == Decimal("40")
    # 06.01.2027 liegt in Woche 1 (28.12. W1, 04.01. W2? → 04.01. = Woche 2)
    week = cs.get_schedule_for_date(db, test_user, date(2027, 1, 6)).rotation.week
    expected = Decimal("8") if week == 1 else Decimal("4")
    assert cs.fixed_month_credit(db, test_user, 2027, 1) == expected
