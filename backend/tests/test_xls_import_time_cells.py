"""Audit 2026-12, Runde 2: XLS-Import bei ungültigen Zeitzellen.

- R2-E2-04: Beginn- oder Ende-Zelle mit einer Zahl außerhalb des Kalenders,
  unendlich/NaN, leer oder Text (z. B. noch offener Eintrag) → klare deutsche
  Meldung mit Zeilennummer (400), nie 500 und nie eine rohe Python-Meldung.
- R2-E1-02: ``/confirm`` nimmt nur plausible Datumswerte an (``PlausibleDate``),
  auch als Zahl geschickt.
- R2-E2-07: die Vorschau begrenzt die Zahl der Datenzeilen.
"""
import io
from datetime import datetime

import pytest
import xlwt
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.services import xls_import_service as x
from app.services.xls_import_service import ImportedEntryIn, parse_xls

_STYLE = xlwt.easyxf(num_format_str="DD.MM.YYYY HH:MM")
_HEADER = ["Datum", "Tag", "Total", "Ein", "Aus", "Tagesnotiz"]


class Dated(float):
    """Zahl mit Datumsformat — xlrd liest sie als Datumszelle (ctype 3)."""


def _xls(rows) -> bytes:
    wb = xlwt.Workbook()
    ws = wb.add_sheet("Zeiterfassung")
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            if isinstance(val, (datetime, Dated)):
                ws.write(r, c, float(val) if isinstance(val, Dated) else val, _STYLE)
            elif val is not None:
                ws.write(r, c, val)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _row(ein, aus):
    return ["12.01", "Mo", "05:30", ein, aus, ""]


_OK_START = datetime(2026, 1, 12, 7, 15)
_OK_END = datetime(2026, 1, 12, 12, 45)


@pytest.mark.parametrize("bad", [1e308, float("inf"), float("-inf"), float("nan"), -1e308, -5.0, 3e6])
def test_bad_start_cell_is_german_value_error(db, test_user, bad):
    data = _xls([_HEADER, _row(_OK_START, _OK_END), _row(Dated(bad), _OK_END)])
    with pytest.raises(ValueError) as ei:
        parse_xls(data, test_user.id, db)
    msg = str(ei.value)
    assert "Zeile 3" in msg and "Beginn" in msg, msg


@pytest.mark.parametrize("bad", [1e308, float("inf"), float("nan"), "offen", None, True])
def test_bad_end_cell_is_german_value_error(db, test_user, bad):
    data = _xls([_HEADER, _row(_OK_START, bad)])
    with pytest.raises(ValueError) as ei:
        parse_xls(data, test_user.id, db)
    msg = str(ei.value)
    assert "Zeile 2" in msg and "Ende" in msg, msg
    assert "NaN" not in msg and "convert" not in msg


def test_valid_file_still_parses(db, test_user):
    entries = parse_xls(_xls([_HEADER, _row(_OK_START, _OK_END)]), test_user.id, db)
    assert len(entries) == 1


@pytest.mark.parametrize("value", [-62135596800000, 253402214400000, "0001-01-01", "9999-12-31"])
def test_confirm_entry_date_must_be_plausible(value):
    with pytest.raises(ValidationError):
        ImportedEntryIn(date=value, start_time="08:00", end_time="12:00", break_minutes=0,
                        note=None, has_conflict=False, arbzg_warnings=[])


def test_confirm_entry_normal_date_ok():
    e = ImportedEntryIn(date="2026-01-12", start_time="08:00", end_time="12:00", break_minutes=0,
                        note=None, has_conflict=False, arbzg_warnings=[])
    assert e.date.year == 2026


def test_too_many_data_rows_is_rejected_before_parsing_rows(db, test_user, monkeypatch):
    monkeypatch.setattr(x, "MAX_DATA_ROWS", 3)
    rows = [_HEADER] + [_row(_OK_START, _OK_END)] * 4
    called = []
    monkeypatch.setattr(x, "_read_rows", lambda *a, **k: called.append(1) or [])
    with pytest.raises(ValueError) as ei:
        parse_xls(_xls(rows), test_user.id, db)
    assert "3" in str(ei.value) and not called


def test_row_limit_allows_a_full_year():
    """Ein Jahr mit geteilten Diensten (2 Einträge × ~250 Tage) passt."""
    assert x.MAX_DATA_ROWS >= 600


# ------------------------------------------------- über die Route: nie 500

@pytest.fixture
def admin_client(db, test_admin):
    from app.core.limiter import limiter
    from app.database import get_db
    from app.main import app
    from app.middleware.auth import get_current_user

    def od():
        yield db

    was = limiter.enabled
    limiter.enabled = False
    app.dependency_overrides[get_db] = od
    app.dependency_overrides[get_current_user] = lambda: test_admin
    yield TestClient(app, raise_server_exceptions=False)
    limiter.enabled = was
    app.dependency_overrides.clear()


@pytest.mark.parametrize("bad_end", [1e308, float("nan"), None, "offen"])
def test_preview_with_bad_time_cell_is_400(admin_client, test_user, bad_end):
    data = _xls([_HEADER, _row(_OK_START, bad_end)])
    r = admin_client.post("/api/admin/import/preview",
                          files={"file": ("t.xls", data, "application/vnd.ms-excel")},
                          data={"user_id": str(test_user.id)})
    assert r.status_code == 400, r.text
    assert "Zeile 2" in r.json()["detail"]


def test_confirm_with_numeric_year_one_is_422(admin_client, test_user):
    body = {"user_id": str(test_user.id), "overwrite": False, "filename": "t.xls",
            "entries": [{"date": -62135596800000, "start_time": "08:00", "end_time": "12:00",
                         "break_minutes": 0, "note": None, "has_conflict": False,
                         "arbzg_warnings": []}]}
    r = admin_client.post("/api/admin/import/confirm", json=body)
    assert r.status_code == 422, r.text
