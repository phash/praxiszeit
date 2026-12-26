"""Ohne Stundenzählung (#191, BERECHNUNGEN §12.1 „kein Soll/Ist"): auch eine
Person, die NIE Stunden zählt, hat auf keiner Fläche Ist oder Saldo.

Bis 1.28.2 zeigten Monatsbericht, Wochenbericht, Journal und die Datei-Exporte
für sie „Soll 0 · Ist 12 · Saldo +12" neben „Überstunden kumuliert 0" (Konto,
Jahressaldo), und die Verkürzungsmeldung beim Einschalten der Stundenzählung
nannte ein Überstunden-Δ mit dem ungefilterten Ist von vorher — eine andere Zahl
als die Vorschau. Die Stempelzeit selbst bleibt als Tageszeile sichtbar (§16).
"""
import io
from datetime import date

import pytest
from openpyxl import load_workbook

from app.models import TimeEntry
from app.services import calculation_service as cs, export_service, journal_service
from tests.test_endpoints import test_app
from tests.wh_change_helpers import add_row, admin_client, entry, freeze, t

TODAY = date(2026, 12, 24)
OCT_DAYS = (date(2026, 10, 6), date(2026, 10, 7))


@pytest.fixture
def client(db, test_admin, monkeypatch):
    freeze(monkeypatch, TODAY)
    c = admin_client(db, test_admin)
    yield c
    test_app.dependency_overrides.clear()


def _never_tracked(db, user):
    user.track_hours = False
    db.commit()
    add_row(db, user, date(2026, 1, 1), weekly_hours=40, track_hours=False)
    for d in OCT_DAYS:
        entry(db, user, d, t(8), t(14), grace=None)   # je 6 h netto


def test_calculation_has_no_ist(db, test_user, monkeypatch):
    freeze(monkeypatch, TODAY)
    _never_tracked(db, test_user)
    assert cs.get_monthly_actual(db, test_user, 2026, 10) == 0
    assert cs.get_range_actual(db, test_user, date(2026, 10, 5), date(2026, 10, 11)) == 0
    assert cs.get_week_summary(db, test_user, date(2026, 10, 5)).balance == 0
    assert cs.get_overtime_account(db, test_user, 2026, 10) == 0


def test_monthly_and_weekly_report(client, db, test_user):
    _never_tracked(db, test_user)
    rows = client.get("/api/admin/reports/monthly",
                      params={"month": "2026-10", "soll_basis": "monatsende"}).json()
    row = next(r for r in rows if r["user_id"] == str(test_user.id))
    assert (row["target_hours"], row["actual_hours"], row["balance"], row["overtime_cumulative"],
            row["track_hours"]) == (0.0, 0.0, 0.0, 0.0, False)
    weeks = client.get("/api/admin/reports/weekly", params={"week_start": "2026-10-06", "soll_basis": "monatsende"})
    assert weeks.status_code == 200, weeks.text
    for r in weeks.json():
        if r["user_id"] == str(test_user.id):
            assert (r["actual_hours"], r["balance"]) == (0.0, 0.0)


def test_journal_keeps_entries_but_no_balance(db, test_user, monkeypatch):
    freeze(monkeypatch, TODAY)
    _never_tracked(db, test_user)
    j = journal_service.get_journal(db, test_user, 2026, 10)
    assert j["monthly_summary"]["actual_hours"] == 0.0
    assert j["monthly_summary"]["balance"] == 0.0
    day = next(d for d in j["days"] if d["date"] == OCT_DAYS[0].isoformat())
    assert day["time_entries"], "die Stempelzeit bleibt als Tageszeile sichtbar (§16)"
    assert day["balance"] == 0.0


def test_xlsx_month_sheet_summary_rows(db, test_user, monkeypatch):
    freeze(monkeypatch, TODAY)
    _never_tracked(db, test_user)
    data = export_service.generate_monthly_report(db, 2026, 10, only_user=test_user)
    wb = load_workbook(io.BytesIO(data.getvalue()))
    sheet = next(ws for ws in wb.worksheets if test_user.last_name in ws.title)
    labels = {}
    for row in sheet.iter_rows(values_only=True):
        if row and isinstance(row[0], str) and row[0].endswith(":"):
            labels[row[0]] = row[1]
    ist = next(v for k, v in labels.items() if k.startswith("Ist-Stunden"))
    saldo = labels["Saldo Monat:"]
    assert (ist, saldo) == (0, 0)


def test_switch_on_tracking_message_matches_preview(client, db, test_user):
    """Verkürzungsmeldung beim Einschalten nennt das Δ der Vorschau."""
    _never_tracked(db, test_user)
    body = {"effective_from": "2026-10-01", "weekly_hours": 40, "use_daily_schedule": False,
            "work_days_per_week": 5, "track_hours": True}
    preview = client.post(f"/api/admin/users/{test_user.id}/working-hours-changes/preview", json=body)
    assert preview.status_code == 200, preview.text
    p = preview.json()
    assert p["overtime_before"] == 0.0
    assert p["overtime_after"] - p["overtime_before"] == pytest.approx(p["saldo_delta_hours"])
    resp = client.post(f"/api/admin/users/{test_user.id}/working-hours-changes", json=body)
    assert resp.status_code == 400, resp.text
    from app.services.wh_change_service import _signed
    assert f"Überstundenkonto {_signed(p['saldo_delta_hours'])} h" in resp.json()["detail"]
    assert db.query(TimeEntry).filter(TimeEntry.user_id == test_user.id).count() == 2


def test_ods_month_sheet(db, test_user, monkeypatch):
    """ODS-Monatsblatt: Tages-Differenz 0, Netto sichtbar, Summenzeile Saldo 0."""
    from app.services import ods_export_service
    from tests.test_497_498_export_day_rows import _ods_day_rows, _ods_rows, _ods_table
    freeze(monkeypatch, TODAY)
    _never_tracked(db, test_user)
    ods = ods_export_service.generate_monthly_report(db, 2026, 10, only_user=test_user)
    from odf.opendocument import load as odf_load
    from odf.table import Table
    ods.seek(0)
    doc = odf_load(ods)
    name = next(t.getAttribute("name") for t in doc.spreadsheet.getElementsByType(Table)
                if test_user.last_name in t.getAttribute("name"))
    table = _ods_table(doc, name)
    day = _ods_day_rows(table)[OCT_DAYS[0]]
    assert float(day[7][1]) == 0.0                     # Differenz
    assert any(c[1] and float(c[1]) == 6.0 for c in day)  # Netto bleibt sichtbar
    saldo = next(r for r in _ods_rows(table) if r and r[0][0] == "Saldo Monat:")
    assert float(saldo[1][1]) == 0.0
