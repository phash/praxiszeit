"""Festes Monats-Soll (#377 2b): Wochenscheiben summieren sich genau zum Monat,
Konto/Jahressaldo summieren ungerundete Monatswerte.

- Unbezahlte Freistellung (OTHER) in einer Woche mindert mehr Planstunden, als
  die Wochenscheibe kalendertag-anteilig trägt. Bisher klemmte die Untergrenze 0
  je Scheibe: Σ Wochen-Soll lag über dem Monats-Soll (60 h vereinbart, eine
  Woche unbezahlt → Monat 40,00, Σ Wochen 46,46).
- Pro-rata je Scheibe wurde je Scheibe auf 0,01 gerundet (Σ 39,98 statt 40,00).
- Konto und Jahressaldo summierten je Monat gerundete Werte (Abweichung bis
  einige Hundertstel gegen die exakte Summe der Einträge).
"""
from calendar import monthrange
from datetime import date, time, timedelta
from decimal import Decimal

import pytest

from app.models import Absence, AbsenceType, TimeEntry, User, UserRole, WorkingHoursChange
from app.services import auth_service, calculation_service as cs
from tests.conftest import DEFAULT_TENANT_ID
from tests.wh_change_helpers import freeze

TODAY = date(2026, 12, 24)


def _fixed_user(db, name, agreed="60", planned="4"):
    u = User(username=name, email=f"{name}@example.invalid",
             password_hash=auth_service.hash_password("Fixmodus2026!x"),
             first_name="Petra", last_name="Schulz", role=UserRole.EMPLOYEE, weekly_hours=20,
             vacation_days=30, work_days_per_week=5, is_active=True, tenant_id=DEFAULT_TENANT_ID)
    db.add(u)
    db.commit()
    db.refresh(u)
    p = Decimal(planned)
    db.add(WorkingHoursChange(
        user_id=u.id, tenant_id=DEFAULT_TENANT_ID, effective_from=date(2026, 1, 1),
        weekly_hours=p * 5, use_daily_schedule=True, hours_monday=p, hours_tuesday=p,
        hours_wednesday=p, hours_thursday=p, hours_friday=p, work_days_per_week=5,
        track_hours=True, milog_working_time_account=True, agreed_monthly_hours=Decimal(agreed),
        use_fixed_monthly_target=True, vacation_days=30))
    db.commit()
    return u


def _week_slices(db, u, y, m, cutoff=None):
    first = date(y, m, 1)
    last = (date(y, m + 1, 1) if m < 12 else date(y + 1, 1, 1)) - timedelta(days=1)
    out = []
    d = first
    while d <= last:
        e = min(last, d + timedelta(days=6 - d.weekday()))
        out.append(cs.get_range_target(db, u, d, e, up_to_date=cutoff))
        d = e + timedelta(days=1)
    return out


def _unpaid_week(db, u, monday):
    for i in range(5):
        db.add(Absence(user_id=u.id, tenant_id=DEFAULT_TENANT_ID, date=monday + timedelta(days=i),
                       type=AbsenceType.OTHER, hours=4, half_day=False))
    db.commit()


@pytest.mark.parametrize("monday,y,m", [
    (date(2026, 11, 2), 2026, 11),   # Probe P9 (Prüfer B2)
    (date(2026, 7, 13), 2026, 7),    # Gegenprobe G-B
])
def test_unpaid_week_slices_sum_to_month(db, default_tenant, monkeypatch, monday, y, m):
    freeze(monkeypatch, TODAY)
    u = _fixed_user(db, f"fix{m}")
    _unpaid_week(db, u, monday)
    month = cs.get_monthly_target(db, u, y, m)
    assert month == Decimal("40.00")
    slices = _week_slices(db, u, y, m)
    assert sum(slices) == month
    assert min(slices) >= 0, slices   # nie ein negatives Wochen-Soll


def test_pro_rata_slices_sum_to_month_without_rounding_rest(db, default_tenant, monkeypatch):
    """40 h im November (30 Tage): Scheiben 1/7/7/7/7/1 Tage — je Scheibe gerundet
    ergaben sie 39,98."""
    freeze(monkeypatch, TODAY)
    u = _fixed_user(db, "fixround", agreed="40")
    slices = _week_slices(db, u, 2026, 11)
    assert sum(slices) == cs.get_monthly_target(db, u, 2026, 11) == Decimal("40.00")


def test_week_slices_with_cutoff_sum_to_month_to_date(db, default_tenant, monkeypatch):
    """Stichtag „bis heute" mitten im Monat: Σ Scheiben bis zum Stichtag = Monat bis Stichtag."""
    freeze(monkeypatch, TODAY)
    u = _fixed_user(db, "fixcut")
    _unpaid_week(db, u, date(2026, 12, 7))
    cutoff = date(2026, 12, 23)
    assert sum(_week_slices(db, u, 2026, 12, cutoff)) == cs.get_monthly_target(
        db, u, 2026, 12, up_to_date=cutoff)


def test_week_summary_matches_slices(db, default_tenant, monkeypatch):
    """Wochenbericht/-übersicht (``get_week_summary``) zeigt die Scheibe der Woche."""
    freeze(monkeypatch, TODAY)
    u = _fixed_user(db, "fixws")
    _unpaid_week(db, u, date(2026, 7, 13))
    total = Decimal("0")
    for monday in (date(2026, 6, 29), date(2026, 7, 6), date(2026, 7, 13), date(2026, 7, 20),
                   date(2026, 7, 27)):
        total += cs.get_week_summary(db, u, monday).target
    # Die Wochen 29.06.–05.07. und 27.07.–02.08. reichen in Nachbarmonate.
    june_part = cs.get_range_target(db, u, date(2026, 6, 29), date(2026, 6, 30))
    aug_part = cs.get_range_target(db, u, date(2026, 8, 1), date(2026, 8, 2))
    assert total - june_part - aug_part == cs.get_monthly_target(db, u, 2026, 7)


def test_account_and_ytd_sum_unrounded_months(db, default_tenant, monkeypatch):
    """Konto/Jahressaldo im Fix-Modus: Summe der UNgerundeten Monatswerte (wie im
    Normalmodus), erst das Ergebnis auf 0,01. 11 Monate mit je 3:07 h (3,116667 h):
    exakt 34,283337 h, Σ gerundeter Monate 34,32."""
    freeze(monkeypatch, TODAY)
    u = _fixed_user(db, "fixacc", agreed="40")
    for m in range(1, 12):
        db.add(TimeEntry(user_id=u.id, tenant_id=DEFAULT_TENANT_ID, date=date(2026, m, 10),
                         start_time=time(8, 0), end_time=time(11, 7), break_minutes=0))
    db.commit()
    exact_actual = sum((cs._range_actual(db, u, date(2026, m, 1), date(2026, m, monthrange(2026, m)[1]),
                                         exact=True)
                        for m in range(1, 12)), Decimal("0"))
    assert exact_actual.quantize(Decimal("0.01")) == Decimal("34.28")
    account = cs.get_overtime_account(db, u, 2026, 11)
    assert account == (exact_actual - Decimal("440")).quantize(Decimal("0.01")) == Decimal("-405.72")
    history = cs.get_overtime_history_detailed(db, u, 2026, 11)
    assert history[(2026, 11)].cumulative == account
    # Monatswerte bleiben die angezeigten (gerundeten) Werte.
    assert history[(2026, 3)].actual == cs.get_monthly_actual(db, u, 2026, 3) == Decimal("3.12")
    ytd = cs.get_ytd_summary(db, u, 2026, cutoff_date=date(2026, 11, 30))
    assert ytd["actual_hours"] == 34.28


def test_example_from_berechnungen(db, default_tenant, monkeypatch):
    """Beispiel in BERECHNUNGEN §10.5 (Wochen und Teilzeiträume)."""
    freeze(monkeypatch, TODAY)
    u = _fixed_user(db, "fixdoc")
    _unpaid_week(db, u, date(2026, 7, 13))
    assert _week_slices(db, u, 2026, 7) == [Decimal(v) for v in ("9.68", "3.22", "3.87", "13.55", "9.68")]
