"""#592: Ist und Soll minutengenau.

Bis 1.26 rundete ``TimeEntry.net_hours`` jeden Eintrag auf 0,01 h und die
Summen addierten die gerundeten Werte (4 h 10 → 4,17; 4 h 20 → 4,33). Im
gemeldeten Fall (Februar 2026, eine Praxis) ergaben die Tageswerte zusammen
59 h 30, angezeigt wurden Ist 59 h 31 und Saldo +2 h 31.

Das Soll aus Arbeitszeit-Blöcken war ebenso je Tag auf 0,01 h gerundet
(08:00–12:05 → 4,08). Seit Migration 078 tragen ``hours_*``/``weekly_hours``
sechs Nachkommastellen, das Blocksoll ist minutengenau.
"""
from datetime import date, time
from decimal import Decimal

import pytest

from app.models import TimeEntry, WorkingHoursChange
from app.schemas.working_hours_change import WorkingHoursChangeCreate
from app.services import calculation_service, work_blocks_service as wbs
from tests.conftest import DEFAULT_TENANT_ID
from tests.work_blocks_fixtures import block_week


def _entry(user, d, start, end, brk=0):
    return TimeEntry(
        tenant_id=DEFAULT_TENANT_ID, user_id=user.id, date=d,
        start_time=start, end_time=end, break_minutes=brk,
    )


# Februar 2026: 20 Werktage (1.2. = Sonntag), keine Feiertage im Test-Mandanten.
_FEB_WORKDAYS = [d for d in (date(2026, 2, n) for n in range(1, 29)) if d.weekday() < 5]


def test_customer_case_february_sum_is_exact(db, test_user):
    """5 × 4 h 10 + 1 × 4 h 20 + 4 × 8 h + 1 × 2 h 20 = 59 h 30 (3570 min).

    Je Eintrag gerundet: 5 × 4,17 + 4,33 + 32 + 2,33 = 59,51 → 59 h 31."""
    test_user.weekly_hours = Decimal("14.25")  # 2,85 h × 20 Werktage = 57 h Soll
    db.commit()
    days = iter(_FEB_WORKDAYS)
    for _ in range(5):
        db.add(_entry(test_user, next(days), time(8, 0), time(12, 10)))
    db.add(_entry(test_user, next(days), time(8, 0), time(12, 20)))
    for _ in range(4):
        db.add(_entry(test_user, next(days), time(8, 0), time(16, 30), brk=30))
    db.add(_entry(test_user, next(days), time(8, 0), time(10, 20)))
    db.commit()

    actual = calculation_service.get_monthly_actual(db, test_user, 2026, 2)
    target = calculation_service.get_monthly_target(db, test_user, 2026, 2)
    assert target == Decimal("57.00")
    assert actual == Decimal("59.50")
    assert calculation_service.get_monthly_balance(db, test_user, 2026, 2) == Decimal("2.50")


def test_net_hours_is_minute_exact_and_deterministic():
    a = TimeEntry(start_time=time(8, 0), end_time=time(12, 10), break_minutes=0, uncredited_minutes=0)
    b = TimeEntry(start_time=time(7, 0), end_time=time(11, 40), break_minutes=20, uncredited_minutes=10)
    assert a.net_minutes == 250 == b.net_minutes
    assert a.net_hours == b.net_hours == Decimal("4.166667")
    assert isinstance(a.net_hours, Decimal)
    # Summe sechs gleicher Einträge = 25 h exakt bis auf die 6. Stelle
    assert sum([a.net_hours] * 6) == Decimal("25.000002")
    assert sum([a.net_minutes] * 6) == 1500


def test_net_minutes_floors_at_zero_and_handles_open_entry():
    assert TimeEntry(start_time=time(8, 0), end_time=None, break_minutes=0).net_minutes == 0
    assert TimeEntry(start_time=time(8, 0), end_time=time(8, 10), break_minutes=30,
                     uncredited_minutes=0).net_minutes == 0
    assert TimeEntry(start_time=time(8, 0), end_time=time(8, 10), break_minutes=30,
                     uncredited_minutes=0).net_hours == Decimal("0")


def test_derive_targets_is_minute_exact():
    derived = wbs.derive_targets(block_week(mon=[("08:00", "12:05")], tue=[("08:00", "12:05")]))
    assert derived["hours_monday"] == Decimal("4.083333")
    assert derived["weekly_hours"] == Decimal("8.166666")


def test_schema_keeps_minute_exact_block_soll():
    body = WorkingHoursChangeCreate(
        effective_from=date(2026, 6, 1),
        blocks=block_week(**{k: [("08:00", "12:05")] for k in ("mon", "tue", "wed", "thu", "fri")}),
    )
    assert Decimal(str(body.hours_monday)) == Decimal("4.083333")
    assert Decimal(str(body.weekly_hours)) == Decimal("20.416665")


def test_schema_still_accepts_two_decimal_manual_hours():
    body = WorkingHoursChangeCreate(
        effective_from=date(2026, 6, 1), use_daily_schedule=True,
        hours_monday=8.25, hours_tuesday=4.5, weekly_hours=12.75,
    )
    assert body.weekly_hours == pytest.approx(12.75)


def test_block_soll_stamped_exactly_gives_zero_saldo(db, test_user):
    """08:00–12:05 Mo–Fr, jeden Werktag genau so gestempelt → Tages- und
    Monatssaldo 0 (vorher Soll 4,08 gegen Ist 4,08 — erst mit exaktem Ist
    UND exaktem Soll bleibt es 0)."""
    week = block_week(**{k: [("08:00", "12:05")] for k in ("mon", "tue", "wed", "thu", "fri")})
    d = wbs.derive_targets(week)
    db.add(WorkingHoursChange(
        user_id=test_user.id, tenant_id=DEFAULT_TENANT_ID, effective_from=date(2026, 1, 1),
        blocks=week, weekly_hours=d["weekly_hours"], use_daily_schedule=True,
        hours_monday=d["hours_monday"], hours_tuesday=d["hours_tuesday"],
        hours_wednesday=d["hours_wednesday"], hours_thursday=d["hours_thursday"],
        hours_friday=d["hours_friday"], work_days_per_week=d["work_days_per_week"],
    ))
    db.commit()
    june = [date(2026, 6, n) for n in range(1, 31) if date(2026, 6, n).weekday() < 5]
    for day in june:
        db.add(_entry(test_user, day, time(8, 0), time(12, 5)))
    db.commit()
    db.expire_all()

    mon = date(2026, 6, 1)
    sched = calculation_service.get_schedule_for_date(db, test_user, mon)
    assert calculation_service.get_daily_target_for_date(test_user, mon, sched) == Decimal("4.083333")
    assert calculation_service.get_range_actual(db, test_user, mon, mon) - \
        calculation_service.get_range_target(db, test_user, mon, mon) == Decimal("0")
    assert calculation_service.get_monthly_balance(db, test_user, 2026, 6) == Decimal("0")
    assert calculation_service.get_monthly_actual(db, test_user, 2026, 6) == Decimal("89.83")  # 22 × 245 min


# --- F1/Rückrechnung: kein Schein-Nachziehen bei unverändertem Vertrag -------

from tests.wh_change_helpers import absence as _absence, add_row as _add_row, entry as _wh_entry, t as _t  # noqa: E402
from app.models import AbsenceType  # noqa: E402

_MON = date(2026, 9, 14)
_WEEK_0805 = block_week(**{k: [("08:00", "12:05")] for k in ("mon", "tue", "wed", "thu", "fri")})


@pytest.mark.parametrize("hours, kept_end", [
    (4.08, None),          # Altbestand vor 078: Krank 4,08 h, keine Arbeit
    (4.083333, None),      # neu gebucht: minutengenau
    (2.08, _t(10)),        # Misch-Tag vor 078: 4,08 − 2:00 gearbeitet
    (2.083333, _t(10)),    # Misch-Tag minutengenau
    (1.916667, _t(10, 10)),  # minutengenau: 4,083333 − 2:10 (2,166667)
])
def test_unchanged_contract_triggers_no_retarget(db, test_user, hours, kept_end):
    """Vorher und nachher dasselbe Tagessoll (08:00–12:05): die Rückrechnung
    vergleicht auf 0,01 h und zieht keine Zeile nach — weder Altbestand (4,08)
    noch minutengenau gebuchte Zeilen, auch nicht am Misch-Tag (F1)."""
    _add_row(db, test_user, date(2026, 1, 1), week=_WEEK_0805)
    _absence(db, test_user, _MON, AbsenceType.SICK, hours)
    if kept_end is not None:
        _wh_entry(db, test_user, _MON, _t(8), kept_end, grace=None)
    target = calculation_service.get_daily_target_for_date(
        test_user, _MON, calculation_service.get_schedule_for_date(db, test_user, _MON))
    assert target == Decimal("4.083333")
    changed = calculation_service.retarget_absence_hours(
        db, test_user, date(2026, 9, 1), date(2026, 9, 30), old_full_target_by_date={_MON: target})
    assert changed == []


def test_changed_contract_writes_minute_exact_hours(db, test_user):
    """Echte Änderung (8 h → 4:05 h): geschrieben wird der minutengenaue Wert."""
    a = _absence(db, test_user, _MON, AbsenceType.SICK, 8.0)
    _add_row(db, test_user, date(2026, 9, 1), week=_WEEK_0805)
    [rec] = calculation_service.retarget_absence_hours(
        db, test_user, date(2026, 9, 1), date(2026, 9, 30), old_full_target_by_date={_MON: Decimal("8")})
    assert rec.new_hours == Decimal("4.08")       # Protokoll/Vergleich 0,01 h
    db.refresh(a)
    assert Decimal(str(a.hours)) == Decimal("4.083333")
    # Krank-Tag saldo-neutral: Gutschrift = Tagessoll
    assert calculation_service.get_range_actual(db, test_user, _MON, _MON) == \
        calculation_service.get_range_target(db, test_user, _MON, _MON)


def test_legacy_mixed_day_cent_is_corrected_upward_without_reduction(db, test_user):
    """Misch-Tag von vor 078: 4,08 − 2,17 = 1,91 h. Minutengenau ist der Rest
    4,083333 − 2,166667 = 1,916666 — die Rückrechnung zieht die Zeile (auf
    0,01 h 1,92) nach oben, das ist keine Verkürzung."""
    _add_row(db, test_user, date(2026, 1, 1), week=_WEEK_0805)
    a = _absence(db, test_user, _MON, AbsenceType.SICK, 1.91)
    _wh_entry(db, test_user, _MON, _t(8), _t(10, 10), grace=None)
    target = Decimal("4.083333")
    [rec] = calculation_service.retarget_absence_hours(
        db, test_user, date(2026, 9, 1), date(2026, 9, 30), old_full_target_by_date={_MON: target})
    assert (rec.old_hours, rec.new_hours, rec.credit_reduction) == (Decimal("1.91"), Decimal("1.92"), False)
    db.refresh(a)
    assert Decimal(str(a.hours)) == Decimal("1.916666")


@pytest.mark.parametrize("half", [False, True])
def test_one_minute_contract_change_is_retargeted(db, test_user, half):
    """Review #592: eine echte Änderung um eine Minute (08:00–12:07 → 12:08)
    zieht die Abwesenheit nach — auch am Halbtag (½ Minute = 0,008333 h)."""
    old_week = block_week(**{k: [("08:00", "12:07")] for k in ("mon", "tue", "wed", "thu", "fri")})
    new_week = block_week(**{k: [("08:00", "12:08")] for k in ("mon", "tue", "wed", "thu", "fri")})
    _add_row(db, test_user, date(2026, 1, 1), week=old_week)
    old_target = Decimal("4.116667")
    a = _absence(db, test_user, _MON, AbsenceType.SICK,
                 float((old_target / 2).quantize(Decimal("0.000001"))) if half else float(old_target),
                 half_day=half)
    _add_row(db, test_user, date(2026, 9, 1), week=new_week)
    [rec] = calculation_service.retarget_absence_hours(
        db, test_user, date(2026, 9, 1), date(2026, 9, 30), old_full_target_by_date={_MON: old_target})
    db.refresh(a)
    expected = Decimal("4.133333") / (2 if half else 1)
    assert abs(Decimal(str(a.hours)) - expected) <= Decimal("0.000001")
    assert rec.credit_reduction is False
