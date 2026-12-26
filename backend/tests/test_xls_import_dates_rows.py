"""Audit 2026-12 Runde 3, XLS-Import:

- R3-E1-01/R3-E2-04: eine Datumszelle außerhalb 01.01.1900–31.12.2100 →
  deutsche Meldung mit Zeilennummer (400), nie die rohe Pydantic-Meldung.
- R3-E2-05: ``/confirm`` hat dieselbe Zeilenobergrenze wie die Vorschau.
"""
from datetime import datetime

import pytest

from app.services import xls_import_service as x
from app.services.xls_import_service import parse_xls
from tests.test_xls_import_time_cells import _HEADER, Dated, _row, _xls, admin_client  # noqa: F401

_OK_START = datetime(2026, 1, 12, 7, 15)
_OK_END = datetime(2026, 1, 12, 12, 45)


# Seriennummern: 1.25 = 31.12.1899, 401768 = Jahr 2999, 2958465 = 31.12.9999
@pytest.mark.parametrize("serial", [0.3, 1.25, 401768.3, 2958465.3])
def test_date_outside_range_is_german_value_error(db, test_user, serial):
    data = _xls([_HEADER, _row(_OK_START, _OK_END), _row(Dated(serial), Dated(serial + 0.1))])
    with pytest.raises(ValueError) as ei:
        parse_xls(data, test_user.id, db)
    msg = str(ei.value)
    assert "Zeile 3" in msg and "Datum" in msg, msg
    assert "validation error" not in msg and "pydantic" not in msg, msg


@pytest.mark.parametrize("serial", [1.25, 2958465.3])
def test_preview_with_date_outside_range_is_400_german(admin_client, test_user, serial):  # noqa: F811
    data = _xls([_HEADER, _row(Dated(serial), Dated(serial + 0.1))])
    r = admin_client.post("/api/admin/import/preview",
                          files={"file": ("t.xls", data, "application/vnd.ms-excel")},
                          data={"user_id": str(test_user.id)})
    assert r.status_code == 400, r.text
    detail = r.json()["detail"]
    assert "Zeile 2" in detail and "pydantic" not in detail and "validation error" not in detail, detail


def _entry(day):
    return {"date": f"2026-01-{day:02d}", "start_time": "08:00", "end_time": "12:00",
            "break_minutes": 0, "note": None, "has_conflict": False, "arbzg_warnings": []}


def test_confirm_rejects_more_rows_than_limit(admin_client, test_user):  # noqa: F811
    body = {"user_id": str(test_user.id), "overwrite": False, "filename": "t.xls",
            "entries": [_entry(12)] * (x.MAX_DATA_ROWS + 1)}
    r = admin_client.post("/api/admin/import/confirm", json=body)
    assert r.status_code == 422, r.text[:300]
    assert str(x.MAX_DATA_ROWS) in r.text and "höchstens" in r.text, r.text[:300]


def test_confirm_at_limit_is_not_rejected_by_size(admin_client, test_user, monkeypatch):  # noqa: F811
    body = {"user_id": str(test_user.id), "overwrite": False, "filename": "t.xls",
            "entries": [_entry(12), _entry(13)]}
    r = admin_client.post("/api/admin/import/confirm", json=body)
    assert r.status_code == 200, r.text[:300]
