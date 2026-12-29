"""„Stunden auszahlen“: senkt nur das Überstundenkonto, nie Ist, Soll oder Saldo.

Kundenfall: Minijob mit Arbeitszeitkonto, unvorhergesehener Mehrbedarf, die
Mehrstunden werden direkt bezahlt und dürfen nicht aufs Konto.
"""
import json
from datetime import date, time, timedelta
from decimal import Decimal

import pytest

from app.models import OvertimePayout, TimeEntry, TimeEntryAuditLog, YearCarryover
from app.services import calculation_service as cs, lifecycle_service, milog_service
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze

TODAY = date(2026, 12, 16)  # Mittwoch


@pytest.fixture
def client(db, test_admin, monkeypatch):
    freeze(monkeypatch, TODAY, time(18, 0))
    yield admin_client(db, test_admin)
    test_app.dependency_overrides.clear()


def _entry(db, user, d, start=time(8), end=time(12), pause=0):
    db.add(TimeEntry(tenant_id=DEFAULT_TENANT_ID, user_id=user.id, date=d, start_time=start, end_time=end,
                     break_minutes=pause))


@pytest.fixture
def minijob(db, test_user):
    """40 h festes Monats-Soll. Oktober 40 h, November 52:05 h, Dezember 20 h."""
    u = test_user
    u.first_work_day = date(2026, 10, 1)
    u.last_work_day = None
    u.weekly_hours = Decimal("10")
    u.use_daily_schedule = True
    u.hours_monday = Decimal("10")
    u.hours_tuesday = u.hours_wednesday = u.hours_thursday = u.hours_friday = Decimal("0")
    u.work_days_per_week = 1
    u.track_hours = True
    u.milog_working_time_account = True
    u.agreed_monthly_hours = Decimal("40")
    u.use_fixed_monthly_target = True
    for day in (5, 12, 19, 26):
        _entry(db, u, date(2026, 10, day), end=time(18))
    for day in (2, 9, 16, 23, 30):
        _entry(db, u, date(2026, 11, day), end=time(18))
    _entry(db, u, date(2026, 11, 24), end=time(10, 5))
    for day in (7, 14):
        _entry(db, u, date(2026, 12, day), end=time(18))
    db.commit()
    return u


def _url(user, year=2026, month=11, tail=""):
    return f"/api/admin/users/{user.id}/overtime-payouts/{year}/{month}{tail}"


def _put(client, user, minutes=725, month=11, year=2026, reason="minijob_exceedance", note=None):
    return client.put(_url(user, year, month), json={"minutes": minutes, "reason": reason, "note": note})


def test_customer_case_account_neutral_and_record_unchanged(db, minijob, client):
    before = cs.get_monthly_balance(db, minijob, 2026, 11), cs.get_monthly_actual(db, minijob, 2026, 11)
    assert before == (Decimal("12.08"), Decimal("52.08"))
    assert cs.get_overtime_account(db, minijob, 2026, 11) == Decimal("12.08")

    limit = client.get(_url(minijob, tail="/limit")).json()
    assert limit == {"year": 2026, "month": 11, "month_surplus_minutes": 725, "max_minutes": 725}
    r = _put(client, minijob, note="Vertretung")
    assert r.status_code == 200, r.text
    assert (r.json()["hours"], r.json()["minutes"]) == (12.08, 725)

    assert (cs.get_monthly_balance(db, minijob, 2026, 11), cs.get_monthly_actual(db, minijob, 2026, 11)) == before
    assert cs.get_overtime_account(db, minijob, 2026, 11) == Decimal("0.00")
    log = db.query(TimeEntryAuditLog).filter(TimeEntryAuditLog.source == "overtime_payout").one()
    assert (log.action, log.user_id) == ("overtime_payout_set", minijob.id)
    assert log.new_note == "Stunden ausgezahlt 11/2026: 12:05 h (Verdienstgrenze überschritten (Minijob)) – Vertretung"


def test_all_account_views_agree(db, minijob, client):
    _put(client, minijob, minutes=300)
    for cutoff in (None, date(2026, 11, 15), date(2026, 11, 30), date(2026, 12, 15)):
        hist = cs.get_overtime_history_detailed(db, minijob, 2026, 12, cutoff_date=cutoff)
        for (y, m), row in hist.items():
            assert row.cumulative == cs.get_overtime_account(db, minijob, y, m, cutoff_date=cutoff), (y, m, cutoff)
    ytd = cs.get_ytd_summary(db, minijob, 2026, cutoff_date=date(2026, 12, 15))
    assert ytd["paid_out_hours"] == 5.0
    assert ytd["overtime"] == round(ytd["actual_hours"] - ytd["target_hours"] - 5, 2)


def test_payout_counts_from_month_end_in_week_views(db, minijob, client):
    before = cs.get_overtime_account(db, minijob, 2026, 11, cutoff_date=date(2026, 11, 15))
    _put(client, minijob)
    assert cs.get_overtime_account(db, minijob, 2026, 11, cutoff_date=date(2026, 11, 15)) == before


def test_running_month_is_visible_immediately(db, minijob, client):
    _entry(db, minijob, date(2026, 12, 15), end=time(18))
    _entry(db, minijob, date(2026, 12, 8), end=time(18))
    db.commit()
    cutoff = cs.get_soll_cutoff_date(db, minijob)
    before = cs.get_overtime_account(db, minijob, 2026, 12, cutoff_date=cutoff)
    r = _put(client, minijob, minutes=60, month=12)
    assert r.status_code == 200, r.text
    assert cs.get_overtime_account(db, minijob, 2026, 12, cutoff_date=cutoff) == before - 1


def test_limit_month_surplus_counts_even_with_negative_account(db, minijob, client):
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=minijob.id, year=2026,
                         overtime_hours=Decimal("-500"), vacation_days=0, source="manual"))
    db.commit()
    r = _put(client, minijob, minutes=726)
    assert r.status_code == 400 and "höchstens 12:05 h" in r.json()["detail"]
    ok = _put(client, minijob, minutes=725)
    assert ok.status_code == 200 and "Überstundenkonto steht jetzt bei -" in ok.json()["warning"]


def test_edit_does_not_count_the_existing_payout_twice(db, minijob, client):
    assert _put(client, minijob, minutes=600).status_code == 200
    assert client.get(_url(minijob, tail="/limit")).json()["max_minutes"] == 725
    assert _put(client, minijob, minutes=725).status_code == 200
    assert db.query(OvertimePayout).count() == 1


def test_delete_restores_the_account(db, minijob, client):
    _put(client, minijob)
    assert client.delete(_url(minijob)).status_code == 200
    assert cs.get_overtime_account(db, minijob, 2026, 11) == Decimal("12.08")
    assert client.delete(_url(minijob)).status_code == 404
    actions = sorted(x.action for x in db.query(TimeEntryAuditLog).filter(
        TimeEntryAuditLog.source == "overtime_payout"))
    assert actions == ["overtime_payout_delete", "overtime_payout_set"]


def test_refused_months(db, minijob, client):
    assert _put(client, minijob, year=2027, month=1).status_code == 400
    assert _put(client, minijob, month=13).status_code == 400
    assert _put(client, minijob, month=9).status_code == 400  # vor dem Eintritt
    minijob.track_hours = False
    db.commit()
    r = _put(client, minijob)
    assert r.status_code == 400 and "keine Stunden" in r.json()["detail"]


@pytest.mark.parametrize("body", [
    {"minutes": 0, "reason": "overtime"}, {"minutes": -5, "reason": "overtime"},
    {"minutes": 1.5, "reason": "overtime"}, {"minutes": True, "reason": "overtime"},
    {"minutes": 60, "reason": "x"}, {"minutes": 60}, {"minutes": 60, "reason": "overtime", "note": "x" * 401},
])
def test_invalid_body_is_422(minijob, client, body):
    assert client.put(_url(minijob), json=body).status_code == 422


def test_third_exceedance_month_warns(db, minijob, client):
    for y, m in ((2025, 11), (2026, 1), (2026, 10)):  # 11/2025 liegt außerhalb der zwölf Monate
        db.add(OvertimePayout(tenant_id=DEFAULT_TENANT_ID, user_id=minijob.id, year=y, month=m, minutes=1,
                              booked_on=cs.month_end(y, m), reason="minijob_exceedance"))
    db.commit()
    assert "3 Monate innerhalb von zwölf Monaten" in _put(client, minijob).json()["warning"]
    assert not _put(client, minijob, reason="overtime").json()["warning"]


def test_closed_year_warns_and_keeps_the_carryover(db, minijob, client):
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=minijob.id, year=2027,
                         overtime_hours=Decimal("5"), vacation_days=0, source="year_closing"))
    db.commit()
    assert "2026" in _put(client, minijob).json()["warning"]
    assert db.query(YearCarryover).filter(YearCarryover.year == 2027).one().overtime_hours == 5
    assert client.get(f"/api/admin/users/{minijob.id}/overtime-payouts").json()[0]["closed"] is True


def test_year_closing_carries_the_reduced_account(db, minijob, client):
    before = cs.get_overtime_account(db, minijob, 2026, 12)
    _put(client, minijob, minutes=600)
    (row,) = cs.create_year_closing(db, 2026, [minijob])
    assert row["overtime_hours"] == float(before - 10)


def test_milog_checks_take_paid_out_hours_off_the_account(db, minijob, client):
    _entry(db, minijob, date(2026, 11, 25), end=time(18))
    db.commit()  # November 62:05 h: 22:05 h über 40 h, Grenze 20 h
    assert milog_service.milog_50_check(db, minijob, 2026, 11)
    assert milog_service.monthly_exceeded_check(db, minijob, 2026, 11)
    _put(client, minijob, minutes=300)
    assert milog_service.milog_50_check(db, minijob, 2026, 11) is None
    text = milog_service.monthly_exceeded_warning_text(milog_service.monthly_exceeded_check(db, minijob, 2026, 11))
    assert "Davon ausgezahlt: 5:00 h" in text
    _put(client, minijob, minutes=1325)
    assert milog_service.monthly_exceeded_check(db, minijob, 2026, 11) is None


def test_settlement_aging_ignores_directly_paid_hours(db, minijob, client):
    as_of = date(2027, 10, 31)
    detailed = {k: v for k, v in cs.get_overtime_history_detailed(db, minijob, 2026, 11).items()}
    assert milog_service.settlement_aging(db, minijob, as_of, detailed=detailed)["hours"] == 12.08
    _put(client, minijob)
    detailed = cs.get_overtime_history_detailed(db, minijob, 2026, 11)
    assert milog_service.settlement_aging(db, minijob, as_of, detailed=detailed) is None


def test_foreign_tenant_and_unknown_user_are_404(db, minijob, client):
    url = "/api/admin/users/00000000-0000-4000-8000-00000000dead/overtime-payouts"
    assert client.get(url).status_code == 404
    assert client.get(f"{url}/2026/11/limit").status_code == 404
    assert client.put(f"{url}/2026/11", json={"minutes": 1, "reason": "overtime"}).status_code == 404
    assert client.delete(f"{url}/2026/11").status_code == 404


def test_exports_journal_and_data_export_name_the_payout(db, minijob, client):
    from openpyxl import load_workbook
    from app.services import export_service, journal_service

    def labels():
        out = {}
        for book in (export_service.generate_monthly_report(db, 2026, 11, tenant_id=DEFAULT_TENANT_ID),
                     export_service.generate_yearly_report(db, 2026, tenant_id=DEFAULT_TENANT_ID),
                     export_service.generate_yearly_report_classic(db, 2026, tenant_id=DEFAULT_TENANT_ID)):
            for ws in load_workbook(book):
                for row in ws.iter_rows(values_only=True):
                    if isinstance(row[0], str) and row[0].startswith("Ausgezahlte Stunden"):
                        out[row[0]] = row
        return out

    assert labels() == {}  # ohne Auszahlung bleiben die Dateien wie bisher
    _put(client, minijob, note="Vertretung")
    found = labels()
    assert found["Ausgezahlte Stunden Monat:"][1] == 12.08
    assert found["Ausgezahlte Stunden Jahr:"][1] == 12.08
    assert found["Ausgezahlte Stunden"][12] == 12.08  # klassischer Jahresbericht, Spalte November

    journal = journal_service.get_journal(db, minijob, 2026, 11)
    assert journal["monthly_summary"]["paid_out_hours"] == 12.08
    assert journal["monthly_summary"]["balance"] == 12.08 and journal["yearly_overtime"] == 0.0
    rows = lifecycle_service.overtime_payout_export_rows(db, minijob)
    assert json.loads(json.dumps(rows))[0]["note"] == "Vertretung"


def test_ods_and_pdf_name_the_payout(db, minijob, client):
    import zipfile
    from app.services import export_service, ods_export_service

    def ods(book):
        return zipfile.ZipFile(book).read("content.xml").decode("utf-8")

    def pdf_size():
        return len(export_service.generate_monthly_report_pdf(db, 2026, 11, tenant_id=DEFAULT_TENANT_ID).getvalue())

    before = pdf_size()
    assert "Ausgezahlte Stunden" not in ods(
        ods_export_service.generate_monthly_report(db, 2026, 11, tenant_id=DEFAULT_TENANT_ID))
    _put(client, minijob)
    assert "Ausgezahlte Stunden Monat:" in ods(
        ods_export_service.generate_monthly_report(db, 2026, 11, tenant_id=DEFAULT_TENANT_ID))
    assert "Ausgezahlte Stunden Jahr:" in ods(
        ods_export_service.generate_yearly_report_classic(db, 2026, tenant_id=DEFAULT_TENANT_ID))
    assert pdf_size() > before


def test_manual_carryover_after_the_month_is_reported(db, minijob, client):
    """Gegenprüfung BE-1: ohne Jahresabschluss, aber mit Übertrag von Hand, startet das
    Konto 2027 neu — die Auszahlung 11/2026 wirkt dort nicht und muss das sagen."""
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=minijob.id, year=2027,
                         overtime_hours=Decimal("12.08"), vacation_days=0, source="manual"))
    db.commit()
    assert "Für 2027 ist ein Übertrag von Hand eingetragen" in _put(client, minijob).json()["warning"]
    (row,) = client.get(f"/api/admin/users/{minijob.id}/overtime-payouts").json()
    assert (row["closed"], row["carried_over"]) == (False, True)
    assert "von Hand" in client.delete(_url(minijob)).json()["warning"]


def test_limit_refuses_the_same_months_as_saving(db, minijob, client):
    minijob.last_work_day = date(2026, 11, 30)
    db.commit()
    assert client.get(_url(minijob, month=11, tail="/limit")).status_code == 200
    r = client.get(_url(minijob, month=12, tail="/limit"))
    assert r.status_code == 400 and "keine Stunden" in r.json()["detail"]


def test_week_views_name_the_payout_in_the_week_the_account_drops(db, minijob, client):
    _put(client, minijob)  # booked_on = Mo 30.11.2026
    days = [date(2026, 11, 23) + timedelta(weeks=k) for k in range(3)]
    weeks = cs.get_week_summaries(db, minijob, days)
    assert [w.paid_out.quantize(Decimal("0.01")) for w in weeks] == [Decimal("0.00"), Decimal("12.08"), Decimal("0.00")]
    for prev, week in zip(weeks, weeks[1:]):
        # Kontosprung ohne Auszahlung = Kontosprung laut Konto + ausgezahlt.
        with_payout = week.cumulative - prev.cumulative + week.paid_out
        plain = _account_without_payouts(db, minijob, week) - _account_without_payouts(db, minijob, prev)
        assert abs(with_payout - plain) <= Decimal("0.02")
    report = client.get("/api/admin/reports/weekly", params={"week_start": "2026-12-01", "soll_basis": "monatsende"})
    assert report.status_code == 200, report.text
    mine = next(x for x in report.json() if x["user_id"] == str(minijob.id))
    assert mine["paid_out_hours"] == 12.08


def _account_without_payouts(db, user, week):
    account = cs.get_overtime_account(db, user, week.week_end.year, week.week_end.month, cutoff_date=week.ot_cutoff)
    return account + sum((h for (y, m), h in cs.payout_hours_by_month(db, user, week.ot_cutoff).items()
                          if (y, m) <= (week.week_end.year, week.week_end.month)), start=Decimal("0"))


def test_payout_entered_on_the_first_belongs_to_the_week_of_the_month(db, minijob, client, monkeypatch):
    """Am 01.12. eingetragen liegt der Buchungstag im November; das Konto sinkt erst mit Dezember."""
    freeze(monkeypatch, date(2026, 12, 1), time(18, 0))
    _entry(db, minijob, date(2026, 12, 1), end=time(18))
    db.commit()
    db.add(OvertimePayout(tenant_id=DEFAULT_TENANT_ID, user_id=minijob.id, year=2026, month=12, minutes=60,
                          booked_on=date(2026, 11, 30), reason="overtime"))
    db.commit()
    weeks = cs.get_week_summaries(db, minijob, [date(2026, 11, 23), date(2026, 11, 30), date(2026, 12, 7)])
    assert [w.paid_out for w in weeks] == [Decimal("0"), Decimal("1"), Decimal("0")]


def test_full_payout_leaves_no_ageing_rest(db, test_user):
    """Gegenprüfung BE-3: Drittelstunden (Soll 43:20, Ist 53:40, ausgezahlt 10:20)."""
    exact = Decimal(620) / 60
    month = cs.MonthlyOvertime(target=Decimal("43.33"), actual=Decimal("53.67"), cumulative=Decimal("0.00"),
                               paid_out=exact, exact_balance=exact)
    test_user.milog_working_time_account = True
    db.commit()
    assert milog_service.settlement_aging(db, test_user, date(2027, 10, 31), detailed={(2026, 11): month}) is None


@pytest.mark.parametrize("sources, expected", [
    ({2028: "year_closing"}, ["2027"]),                              # 2026 selbst nie abgeschlossen
    ({2027: "year_closing", 2028: "year_closing"}, ["2026, 2027"]),  # ganze Kette
    ({2027: "year_closing", 2028: "manual"}, ["Jahresabschluss 2026"]),
])
def test_warning_names_every_closing_that_must_be_repeated(db, minijob, client, sources, expected):
    for year, source in sources.items():
        db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=minijob.id, year=year,
                             overtime_hours=Decimal("5"), vacation_days=0, source=source))
    db.commit()
    for warning in (_put(client, minijob).json()["warning"], client.delete(_url(minijob)).json()["warning"]):
        assert all(text in warning for text in expected)
        assert ("2028" in warning) == (sources.get(2028) == "year_closing")


@pytest.mark.parametrize("source, hours", [("manual", "0"), ("year_closing", "-3.5")])
def test_week_across_the_year_keeps_the_december_account(db, minijob, client, monkeypatch, source, hours):
    """Release-Review 1.30: Mo 28.12., Übertrag 2027 schon da → Konto = Stand Dezember."""
    freeze(monkeypatch, date(2026, 12, 28), time(9, 0))
    cutoff = cs.get_soll_cutoff_date(db, minijob)
    before = cs.get_week_summary(db, minijob, date(2026, 12, 28), cutoff).cumulative
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=minijob.id, year=2027,
                         overtime_hours=Decimal(hours), vacation_days=3, source=source))
    db.commit()
    assert before != Decimal(hours)
    assert cs.get_week_summary(db, minijob, date(2026, 12, 28), cutoff).cumulative == before
    assert before == cs.get_overtime_account(db, minijob, 2026, 12, cutoff_date=cutoff)


@pytest.mark.parametrize("cutoff", [None, date(2027, 1, 7)])
def test_week_across_the_year_names_a_payout_only_with_a_renewed_carryover(db, minijob, client, monkeypatch, cutoff):
    """BER §7.6: KW 53 beginnt beim Übertrag 2027 — die Dezember-Auszahlung senkt ihn erst nach neuem Abschluss."""
    for day in (21, 28):
        _entry(db, minijob, date(2026, 12, day), end=time(18))
    _entry(db, minijob, date(2026, 12, 22), end=time(18))
    db.commit()
    freeze(monkeypatch, date(2027, 1, 8), time(9, 0))
    assert client.post("/api/admin/year-closing/2026").status_code == 200
    assert _put(client, minijob, minutes=305, month=12).status_code == 200
    weeks = [date(2026, 12, 21), date(2026, 12, 28), date(2027, 1, 4)]
    stale = cs.get_week_summaries(db, minijob, weeks, cutoff)
    assert [w.paid_out for w in stale] == [0, 0, 0]

    assert client.post("/api/admin/year-closing/2026").status_code == 200
    db.expire_all()
    fresh = cs.get_week_summaries(db, minijob, weeks, cutoff)
    assert [w.paid_out.quantize(Decimal("0.01")) for w in fresh] == [Decimal("0.00"), Decimal("5.08"), Decimal("0.00")]
    assert stale[1].cumulative - fresh[1].cumulative == Decimal("5.08")


def test_january_payout_booked_in_december_stays_in_the_week_across_the_year(db, minijob, monkeypatch):
    """Am 01.01. für Januar eingetragen (Buchungstag 31.12.) senkt das Konto trotz Übertrag."""
    freeze(monkeypatch, date(2027, 1, 8), time(9, 0))
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=minijob.id, year=2027,
                         overtime_hours=Decimal("20"), vacation_days=0, source="year_closing"))
    db.add(OvertimePayout(tenant_id=DEFAULT_TENANT_ID, user_id=minijob.id, year=2027, month=1, minutes=60,
                          booked_on=date(2026, 12, 31), reason="overtime"))
    db.commit()
    assert cs.get_week_summary(db, minijob, date(2026, 12, 28)).paid_out == 1


def test_january_first_shows_the_carryover(db, minijob, monkeypatch):
    freeze(monkeypatch, date(2027, 1, 1), time(9, 0))
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=minijob.id, year=2027,
                         overtime_hours=Decimal("35"), vacation_days=0, source="manual"))
    db.commit()
    ytd = cs.get_ytd_summary(db, minijob, 2027, cutoff_date=cs.get_soll_cutoff_date(db, minijob))
    assert (ytd["overtime"], ytd["carryover_hours"], ytd["paid_out_hours"]) == (35.0, 35.0, 0.0)


def test_yearly_overview_sheets_name_the_payout(db, minijob, client):
    from openpyxl import load_workbook
    from odf.opendocument import load as load_ods
    from odf.table import Table, TableCell, TableRow
    from odf.teletype import extractText
    from app.services import export_service, ods_export_service
    _put(client, minijob)
    sheet = load_workbook(export_service.generate_yearly_report(db, 2026, tenant_id=DEFAULT_TENANT_ID))["Jahresübersicht"]
    row = next(r for r in sheet.iter_rows(min_row=4, values_only=True) if r[0] == f"{minijob.last_name}, {minijob.first_name}")
    assert (sheet["L3"].value, row[11]) == ("Ausgezahlte Stunden", 12.08)
    ods = load_ods(ods_export_service.generate_yearly_report(db, 2026, tenant_id=DEFAULT_TENANT_ID))
    overview = next(t for t in ods.spreadsheet.getElementsByType(Table) if t.getAttribute("name") == "Jahresübersicht")
    header, *rows = [[extractText(c) for c in r.getElementsByType(TableCell)] for r in overview.getElementsByType(TableRow)]
    mine = next(r for r in rows if r[0] == f"{minijob.last_name}, {minijob.first_name}")
    assert (header[9], mine[9]) == ("Ausgezahlte Stunden", "12.08")


def test_classic_report_starts_with_the_stored_carryover(db, minijob, client):
    from openpyxl import load_workbook
    from app.services import export_service
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=minijob.id, year=2026,
                         overtime_hours=Decimal("20"), vacation_days=0, source="manual"))
    db.commit()
    wb = load_workbook(export_service.generate_yearly_report_classic(db, 2026, tenant_id=DEFAULT_TENANT_ID))
    # Nur diese Person hat einen Übertrag; Blattnamen sind bei gleichem Nachnamen nummeriert.
    assert [ws.cell(row=5, column=3).value for ws in wb if ws.cell(row=5, column=3).value] == [20]
