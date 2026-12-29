"""Jahresübersicht im Admin-Dashboard (``/admin/reports/yearly-absences``):

* Abwesenheiten außerhalb der Beschäftigung zählen nicht (#193) — dieselbe Auswahl
  wie der Monatsbericht (``reports._period_absences``).
* ``track_hours`` sagt der Oberfläche, ob sie Überstunden oder „—" zeigt.
"""
from datetime import date, timedelta

import pytest

from app.models import Absence, AbsenceType, WorkingHoursChange
from app.routers import reports
from tests.conftest import DEFAULT_TENANT_ID
from tests.wh_change_helpers import freeze


@pytest.fixture(autouse=True)
def _frozen_today(monkeypatch):
    freeze(monkeypatch, date(2026, 12, 29))


def _absences(db, user, type_, start, end):
    d = start
    while d <= end:
        if d.weekday() < 5:
            db.add(Absence(user_id=user.id, tenant_id=DEFAULT_TENANT_ID, date=d, type=type_, hours=8, half_day=False))
        d += timedelta(days=1)
    db.commit()


def _year(db, admin, user):
    rows = reports.get_yearly_absences(year=2026, include_health_data=True, db=db, current_user=admin)
    return next(r for r in rows if r.user_id == str(user.id))


def _month_sick_days(db, admin, user, month):
    rows = reports.get_monthly_report(
        month=month, include_health_data=True, soll_basis="monatsende", db=db, current_user=admin)
    return next((r.sick_days for r in rows if r.user_id == str(user.id)), 0.0)


def test_sick_days_after_last_work_day_do_not_count(db, test_user, test_admin):
    """Krank Mo 23.11.–Fr 04.12.2026, letzter Arbeitstag 30.11.: 6 Tage wie in den
    Monatsberichten, nicht 10."""
    _absences(db, test_user, AbsenceType.SICK, date(2026, 11, 23), date(2026, 12, 4))
    test_user.last_work_day = date(2026, 11, 30)
    db.commit()
    row = _year(db, test_admin, test_user)
    months = [_month_sick_days(db, test_admin, test_user, m) for m in ("2026-11", "2026-12")]
    assert months == [6.0, 0.0]
    assert row.sick_days == 6.0
    assert row.total_days == 6.0


@pytest.mark.parametrize("type_, field", [
    (AbsenceType.TRAINING, "training_days"),
    (AbsenceType.OVERTIME, "overtime_comp_days"),
    (AbsenceType.OTHER, "other_days"),
    (AbsenceType.PAID_LEAVE, "paid_leave_days"),
])
def test_other_absences_outside_employment_do_not_count(db, test_user, test_admin, type_, field):
    """Beschäftigt vom 06.10. bis 08.10.2026, eingetragen ist die ganze Woche."""
    _absences(db, test_user, type_, date(2026, 10, 5), date(2026, 10, 9))
    test_user.first_work_day = date(2026, 10, 6)
    test_user.last_work_day = date(2026, 10, 8)
    db.commit()
    row = _year(db, test_admin, test_user)
    assert getattr(row, field) == 3.0
    assert row.total_days == 3.0


def _wh_row(db, user, effective_from, track_hours):
    db.add(WorkingHoursChange(user_id=user.id, tenant_id=DEFAULT_TENANT_ID, effective_from=effective_from,
                              weekly_hours=40, work_days_per_week=5, use_daily_schedule=False,
                              track_hours=track_hours))


def test_track_hours_reports_whether_the_year_counts_hours(db, test_user, test_admin):
    assert _year(db, test_admin, test_user).track_hours is True

    _wh_row(db, test_user, date(2026, 1, 1), False)
    test_user.track_hours = False
    db.commit()
    assert _year(db, test_admin, test_user).track_hours is False

    # Stundenzählung erst ab 01.07.: das Jahr hat ein Konto, die Zahl bleibt stehen.
    _wh_row(db, test_user, date(2026, 7, 1), True)
    test_user.track_hours = True
    db.commit()
    assert _year(db, test_admin, test_user).track_hours is True
