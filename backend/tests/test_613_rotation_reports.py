"""#613: Berichte, Texte und der Kundenfall im Wechsel.

Kundenfall (erfundene Namen): Petra Schulz arbeitet Mo–Fr im Wechsel 07:30–12:30
(5 h) bzw. 07:30–18:00 mit 45 Min Pause (9,75 h); Jonas Becker genau umgekehrt
08:00–18:00 mit 45 Min (9,25 h) bzw. 08:00–12:15 (4,25 h). Januar 2027 mit
Feiertagen (01.01., 06.01.), Urlaub, Krankheit; sonst planmäßig gestempelt.
Erwartet: Saldo 0 in jeder Rechnung."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest

from app.models import Absence, AbsenceType, PublicHoliday, TimeEntry, User, UserRole, WorkingHoursChange
from app.services import (
    calculation_service as cs, export_service, journal_service, ods_export_service, timezone_service,
    work_blocks_service as wbs,
)
from app.services.auth_service import hash_password
from tests.conftest import DEFAULT_TENANT_ID
from tests.rotation_fixtures import rotation_row
from tests.work_blocks_fixtures import block_week

FIVE = ("mon", "tue", "wed", "thu", "fri")


def _week(blocks, pause):
    return block_week(pause=pause, **{d: blocks for d in FIVE})


PETRA = [_week([("07:30", "12:30")], 0), _week([("07:30", "18:00")], 45)]
JONAS = [_week([("08:00", "18:00")], 45), _week([("08:00", "12:15")], 0)]


def _hours(week):
    d = wbs.derive_targets(week)
    return [float(d[f]) for f in wbs.HOURS_FIELDS]


def _person(db, username, first, last):
    u = User(username=username, email=f"{username}@example.invalid", password_hash=hash_password("x" * 12),
             first_name=first, last_name=last, role=UserRole.EMPLOYEE, weekly_hours=40, vacation_days=30,
             work_days_per_week=5, is_active=True, tenant_id=DEFAULT_TENANT_ID, first_work_day=date(2026, 12, 1))
    db.add(u)
    db.commit()
    return u


@pytest.fixture
def customer_case(db, default_tenant, monkeypatch):
    monkeypatch.setattr(timezone_service, "now_local",
                        lambda: datetime(2027, 2, 15, 10, 0, tzinfo=timezone_service.LOCAL_TZ))
    for d, name in ((date(2027, 1, 1), "Neujahr"), (date(2027, 1, 6), "Heilige Drei Könige")):
        db.add(PublicHoliday(date=d, name=name, year=2027, tenant_id=DEFAULT_TENANT_ID))
    db.commit()
    petra = _person(db, "pschulz", "Petra", "Schulz")
    jonas = _person(db, "jbecker", "Jonas", "Becker")
    anchor = date(2027, 1, 4)
    rotation_row(db, petra, date(2026, 12, 1), [_hours(w) for w in PETRA], anchor=anchor, weeks_blocks=PETRA)
    rotation_row(db, jonas, date(2026, 12, 1), [_hours(w) for w in JONAS], anchor=anchor, weeks_blocks=JONAS)
    holidays = {date(2027, 1, 1), date(2027, 1, 6)}
    plan = {petra.id: {date(2027, 1, 11): AbsenceType.VACATION, date(2027, 1, 12): AbsenceType.VACATION,
                       date(2027, 1, 20): AbsenceType.SICK},
            jonas.id: {date(2027, 1, 13): AbsenceType.SICK, date(2027, 1, 25): AbsenceType.VACATION}}
    for user in (petra, jonas):
        d = date(2027, 1, 1)
        while d.month == 1:
            if d.weekday() < 5 and d not in holidays:
                s = cs.get_schedule_for_date(db, user, d)
                soll = cs.get_daily_target_for_date(user, d, s)
                typ = plan[user.id].get(d)
                if typ is not None:
                    db.add(Absence(user_id=user.id, tenant_id=DEFAULT_TENANT_ID, date=d, type=typ, hours=soll))
                else:
                    (b0, _), (_, b1) = s.blocks[d.weekday()][0], s.blocks[d.weekday()][-1]
                    db.add(TimeEntry(user_id=user.id, tenant_id=DEFAULT_TENANT_ID, date=d,
                                     start_time=time(b0 // 60, b0 % 60), end_time=time(b1 // 60, b1 % 60),
                                     break_minutes=s.block_pauses[d.weekday()]))
            d += timedelta(days=1)
    db.commit()
    return petra, jonas


def test_customer_case_balance_zero_everywhere(db, customer_case):
    for user in customer_case:
        target = cs.get_monthly_target(db, user, 2027, 1)
        actual = cs.get_monthly_actual(db, user, 2027, 1)
        assert target > 0
        assert actual - target == 0, (user.first_name, target, actual)
        assert cs.get_overtime_account(db, user, 2027, 1) == 0
        for monday in (date(2027, 1, 4), date(2027, 1, 11), date(2027, 1, 18), date(2027, 1, 25)):
            w = cs.get_week_summary(db, user, monday)
            assert w.balance == 0, (user.first_name, monday, w)
        ytd = cs.get_ytd_summary(db, user, 2027, cutoff_date=date(2027, 1, 31))
        assert ytd["overtime"] == 0
        journal = journal_service.get_journal(db, user, 2027, 1)
        assert journal["monthly_summary"]["balance"] == 0


def test_customer_case_week_targets_and_credits(db, customer_case):
    petra, jonas = customer_case
    # Woche 1 (04.01.) Petra 5 h je Tag, Woche 2 (11.01.) 9,75 h
    assert cs.get_week_summary(db, petra, date(2027, 1, 4)).target == Decimal("20")      # 06.01. Feiertag
    assert cs.get_week_summary(db, petra, date(2027, 1, 11)).target == Decimal("29.25")  # Mo+Di Urlaub
    # Krank am 20.01. (Woche 1): Gutschrift 5 h = Tagessoll der Zykluswoche
    sick = db.query(Absence).filter(Absence.user_id == petra.id, Absence.date == date(2027, 1, 20)).one()
    assert Decimal(str(sick.hours)) == Decimal("5")
    # Jonas krank am 13.01. (Woche 2): 4,25 h
    sick = db.query(Absence).filter(Absence.user_id == jonas.id, Absence.date == date(2027, 1, 13)).one()
    assert Decimal(str(sick.hours)) == Decimal("4.25")
    # Urlaub = 1 Tag je ganzer Urlaubstag, in jeder Zykluswoche
    assert cs.get_vacation_account(db, petra, 2027)["used_days"] == 2
    assert cs.get_vacation_account(db, jonas, 2027)["used_days"] == 1


def test_customer_case_file_exports_run(db, customer_case):
    for gen in (export_service.generate_monthly_report, ods_export_service.generate_monthly_report,
                export_service.generate_monthly_report_pdf):
        out = gen(db, 2027, 1, tenant_id=DEFAULT_TENANT_ID)
        assert out.getbuffer().nbytes > 1000
    for gen in (export_service.generate_yearly_report, export_service.generate_yearly_report_classic,
                ods_export_service.generate_yearly_report):
        assert gen(db, 2027, tenant_id=DEFAULT_TENANT_ID).getbuffer().nbytes > 1000


def test_xlsx_monthly_saldo_cell_is_zero(db, customer_case):
    from openpyxl import load_workbook
    wb = load_workbook(export_service.generate_monthly_report(db, 2027, 1, tenant_id=DEFAULT_TENANT_ID))
    found = 0
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.strip().startswith("Saldo"):
                    value = ws.cell(row=cell.row, column=cell.column + 1).value
                    if isinstance(value, (int, float)):
                        assert abs(value) < 0.005, (ws.title, cell.coordinate, value)
                        found += 1
    assert found >= 2


# --- Segmente und Texte -----------------------------------------------------

W34 = [8, 8, 8, 8, 2]
W26 = [8, 8, 8, 2, 0]


def test_segment_carries_mean_and_rotation_no_split_inside_cycle(db, test_user):
    from tests.wh_change_helpers import add_row
    add_row(db, test_user, date(2026, 1, 1), weekly_hours=40)
    rotation_row(db, test_user, date(2026, 12, 14), [W34, W26])
    segs = cs.weekly_hours_segments(db, test_user, date(2026, 12, 1), date(2027, 1, 31))
    assert len(segs) == 2
    assert segs[1].rotation is not None and segs[1].blocks is None
    assert segs[1].day_hours[4] == Decimal("1")
    assert segs[1].weekly_hours == Decimal("30")


def test_history_text_short_and_long(db, test_user):
    from tests.wh_change_helpers import add_row
    add_row(db, test_user, date(2026, 1, 1), weekly_hours=40)
    rotation_row(db, test_user, date(2026, 12, 14), [W34, W26])
    segs = cs.weekly_hours_segments(db, test_user, date(2026, 12, 1), date(2026, 12, 31))
    assert export_service.format_weekly_hours_history(segs, compact=True) == (
        "Ø 30,0 h im Wechsel über 2 Wochen ab 14.12.2026: Woche 1 34,0 h, Woche 2 26,0 h")
    assert export_service.format_weekly_hours_history(segs) == (
        "Ø 30,0 h im Wechsel über 2 Wochen ab 14.12.2026: "
        "Woche 1 Mo 8,0 / Di 8,0 / Mi 8,0 / Do 8,0 / Fr 2,0 = 34,0 h, "
        "Woche 2 Mo 8,0 / Di 8,0 / Mi 8,0 / Do 2,0 = 26,0 h")


def test_history_text_names_anchor_when_not_in_start_week(db, test_user):
    from tests.wh_change_helpers import add_row
    add_row(db, test_user, date(2026, 1, 1), weekly_hours=40)
    rotation_row(db, test_user, date(2026, 12, 23), [W34, [0, 0, 0, 0, 0]], anchor=date(2026, 12, 14))
    segs = cs.weekly_hours_segments(db, test_user, date(2026, 12, 1), date(2026, 12, 31))
    assert export_service.format_weekly_hours_history(segs) == (
        "Ø 17,0 h im Wechsel über 2 Wochen ab 23.12.2026 (Woche 1 ab 14.12.2026): "
        "Woche 1 Mo 8,0 / Di 8,0 / Mi 8,0 / Do 8,0 / Fr 2,0 = 34,0 h, Woche 2 frei")


def test_api_segment_carries_rotation(db, test_user):
    from app.schemas.reports import WeeklyHoursChangeInPeriod
    from tests.wh_change_helpers import add_row
    add_row(db, test_user, date(2026, 1, 1), weekly_hours=40)
    rotation_row(db, test_user, date(2026, 12, 14), [W34, W26])
    segs = cs.weekly_hours_segments(db, test_user, date(2026, 12, 1), date(2026, 12, 31))
    out = WeeklyHoursChangeInPeriod.from_segment(segs[1], segs[0])
    assert out.rotation["anchor"] == "2026-12-14"
    assert out.rotation["weeks"][1]["hours"] == [8.0, 8.0, 8.0, 2.0, 0.0]


def test_audit_contract_text_names_every_week(db, test_user):
    from app.services import reclamp_audit
    rotation_row(db, test_user, date(2026, 12, 14), [W34, W26])
    s = cs.get_schedule_for_date(db, test_user, date(2026, 12, 21))
    text = reclamp_audit.contract_text(s, compact=True)
    assert "Woche 1 Mo 8,0" in text and "Woche 2 Mo 8,0" in text and "(Woche 1 ab 14.12.2026)" in text


def test_raw_exports_carry_rotation(db, test_user):
    from app.services import lifecycle_service
    rotation_row(db, test_user, date(2026, 12, 14), [W34, W26])
    import inspect
    src = inspect.getsource(lifecycle_service)
    assert '"rotation": h.rotation' in src


def test_me_work_schedule_lists_all_cycle_weeks(db, test_user):
    from app.services.work_schedule_service import build_my_work_schedule
    rotation_row(db, test_user, date(2026, 12, 14), [W34, W26])
    out = build_my_work_schedule(db, test_user, date(2026, 12, 22))
    rot = out["today"]["rotation"]
    assert rot["current_week"] == 1
    assert [w["weekly_hours"] for w in rot["weeks"]] == [34.0, 26.0]
    assert out["today"]["day_targets"] == [8.0, 8.0, 8.0, 2.0, 0.0]
    assert out["today"]["weekly_hours"] == 30.0
