"""Festes Monats-Soll (#377 2b): ein auf „Frei“ gestellter 24./31.12. zählt wie ein
gesetzlicher Feiertag (BERECHNUNGEN §10.5) — auf jeder Rechen- und Berichtsfläche."""
from datetime import date, time
from decimal import Decimal

import pytest

from app.models import Absence, AbsenceType, PublicHoliday, TimeEntry, UserRole
from app.models.system_setting import SystemSetting
from app.services import calculation_service as cs, export_service, journal_service, milog_service, ods_export_service
from tests.conftest import DEFAULT_TENANT_ID
from tests.reduced_days_helpers import make_user_3h
from tests.wh_change_helpers import freeze

D24, D31 = date(2026, 12, 24), date(2026, 12, 31)  # beide Donnerstag
LAST = date(2026, 12, 31)


@pytest.fixture
def petra(db, default_tenant, monkeypatch):
    """Minijob: 40 h fest, donnerstags 4 h geplant; Kontobeginn 10.12.2026."""
    freeze(monkeypatch, date(2027, 1, 8))
    u = make_user_3h(
        db, username="petra", email="petra@t.l", first_name="Petra", last_name="Schulz", role=UserRole.EMPLOYEE,
        weekly_hours=Decimal("4"), work_days_per_week=1, use_daily_schedule=True, hours_thursday=Decimal("4"),
        milog_working_time_account=True, use_fixed_monthly_target=True, agreed_monthly_hours=Decimal("40"))
    _entry(db, u, date(2026, 12, 10), 4)
    db.commit()
    return u


def _entry(db, user, d, hours):
    db.add(TimeEntry(user_id=user.id, tenant_id=DEFAULT_TENANT_ID, date=d,
                     start_time=time(8), end_time=time(8 + hours), break_minutes=0))


def _absence(db, user, d, kind, hours=4, half=False):
    db.add(Absence(user_id=user.id, tenant_id=DEFAULT_TENANT_ID, date=d, type=kind,
                   hours=Decimal(hours), half_day=half))


def _free(db, counts_as_vacation):
    for day in ("dec24", "dec31"):
        for key, value in ((f"special_day_{day}_mode", "free"),
                           (f"special_day_{day}_counts_as_vacation", counts_as_vacation)):
            db.add(SystemSetting(key=key, value=value, description=key, tenant_id=DEFAULT_TENANT_ID))
    db.commit()


def _as_holidays(db):
    db.query(SystemSetting).filter(SystemSetting.key.like("special_day_dec%")).delete(synchronize_session=False)
    for d in (D24, D31):
        db.add(PublicHoliday(tenant_id=DEFAULT_TENANT_ID, date=d, name="Frei", year=2026,
                             is_custom=True, source="admin"))
    db.commit()


def _summary_lines(book, ods=False):
    """Zeilen „Beschriftung: Zahl“ (Summen) aller Blätter; Tageszeilen beginnen mit dem Datum."""
    if ods:
        from odf.opendocument import load
        from odf.table import TableCell, TableRow
        from odf.teletype import extractText
        rows = [[extractText(c) for c in r.getElementsByType(TableCell)]
                for r in load(book).spreadsheet.getElementsByType(TableRow)]
    else:
        from openpyxl import load_workbook
        rows = [list(r) for ws in load_workbook(book) for r in ws.iter_rows(values_only=True)]
    found = [r for r in rows if r and isinstance(r[0], str) and r[0].endswith(":") and "tunden" in r[0]
             or r and isinstance(r[0], str) and r[0].startswith("Saldo")]
    assert found
    return found


def _classic_cells(book):
    """Alle Zeilen außer dem Resturlaub: ob der freie Tag Urlaub kostet, entscheidet die Einstellung."""
    from openpyxl import load_workbook
    return [r for ws in load_workbook(book) for r in ws.iter_rows(values_only=True)
            if not str(r[0]).startswith("Resturlaub")]


def _figures(db, u):
    db.expire_all()
    ytd = cs.get_ytd_summary(db, u, 2026)
    journal = journal_service.get_journal(db, u, 2026, 12)
    weeks = [date(2026, 12, 21), date(2026, 12, 28)]
    tenant = {"tenant_id": DEFAULT_TENANT_ID}
    return {
        "month": (cs.get_monthly_target(db, u, 2026, 12), cs.get_monthly_actual(db, u, 2026, 12)),
        "month_cutoff": cs.get_monthly_balance(db, u, 2026, 12, up_to_date=date(2026, 12, 27)),
        "days": [cs.get_range_actual(db, u, d, d) for d in (D24, D31)],
        "weeks": [w[2:] for w in cs.get_week_summaries(db, u, weeks)],
        "account": cs.get_overtime_account(db, u, 2026, 12),
        "history": cs.get_overtime_history_detailed(db, u, 2026, 12)[(2026, 12)],
        "ytd": {k: ytd[k] for k in ("target_hours", "actual_hours", "overtime")},
        "future": cs.future_freizeitausgleich_impact(
            db, u, cutoff_date=date(2026, 12, 20), today=date(2026, 12, 21)),
        "classic": cs.classic_month_figures(db, u, 2026, 12),
        "milog": (milog_service.monthly_exceeded_check(db, u, 2026, 12),
                  milog_service.settlement_aging(db, u, LAST)),
        "journal": (journal["monthly_summary"], journal["yearly_overtime"],
                    [(d["target_hours"], d["actual_hours"]) for d in journal["days"]
                     if d["date"] in (D24.isoformat(), D31.isoformat())]),
        "xlsx": _summary_lines(export_service.generate_monthly_report(db, 2026, 12, **tenant)),
        "ods": _summary_lines(ods_export_service.generate_monthly_report(db, 2026, 12, **tenant), ods=True),
        "classic_xlsx": _classic_cells(export_service.generate_yearly_report_classic(db, 2026, **tenant)),
    }


SCENARIOS = {
    "ohne_eintrag": lambda db, u: None,
    "gearbeitet_kurz": lambda db, u: _entry(db, u, D24, 2),
    "gearbeitet_lang": lambda db, u: _entry(db, u, D24, 6),
    "urlaub": lambda db, u: _absence(db, u, D24, AbsenceType.VACATION),
    "urlaub_halb": lambda db, u: _absence(db, u, D24, AbsenceType.VACATION, 2, half=True),
    "freistellung": lambda db, u: _absence(db, u, D24, AbsenceType.PAID_LEAVE),
    "unbezahlt": lambda db, u: _absence(db, u, D24, AbsenceType.OTHER),
    "krank": lambda db, u: _absence(db, u, D24, AbsenceType.SICK),
    "ausgleich": lambda db, u: _absence(db, u, D31, AbsenceType.OVERTIME),
}


@pytest.mark.parametrize("counts_as_vacation", ["true", "false"])
@pytest.mark.parametrize("scenario", SCENARIOS)
def test_free_special_day_equals_public_holiday(db, petra, scenario, counts_as_vacation):
    SCENARIOS[scenario](db, petra)
    _free(db, counts_as_vacation)
    free = _figures(db, petra)
    _as_holidays(db)
    assert free == _figures(db, petra)


@pytest.mark.parametrize("counts_as_vacation, days", [("true", 2), ("false", 0)])
def test_free_special_day_numbers(db, petra, counts_as_vacation, days):
    """Beispiel §10.5: 40 h Soll, 4 h gearbeitet, 2 × 4 h Gutschrift; Urlaubstage unverändert gezählt."""
    _free(db, counts_as_vacation)
    figures = _figures(db, petra)
    assert figures["month"] == (Decimal("40.00"), Decimal("12.00"))
    assert figures["account"] == Decimal("-28.00")
    assert figures["journal"][2] == [(4.0, 4.0), (4.0, 4.0)]
    assert cs.get_vacation_account(db, petra, 2026)["used_days"] == days


def test_unplanned_weekday_and_leaver_get_no_credit(db, petra):
    _free(db, "false")
    petra.last_work_day = date(2026, 12, 30)
    db.commit()
    assert cs.get_range_actual(db, petra, D31, D31) == 0
    petra.last_work_day = None
    petra.hours_thursday, petra.hours_monday = Decimal("0"), Decimal("4")
    db.commit()
    assert cs.get_range_actual(db, petra, D24, D31) == 0


def test_day_based_target_is_unchanged(db, petra):
    """Ohne festes Monats-Soll senkt der freie Tag das Soll und schreibt nichts gut."""
    petra.use_fixed_monthly_target = False
    db.commit()
    before = cs.get_monthly_target(db, petra, 2026, 12)
    _free(db, "false")
    assert cs.get_monthly_target(db, petra, 2026, 12) == before - 8
    assert cs.get_range_actual(db, petra, D24, D31) == 0
