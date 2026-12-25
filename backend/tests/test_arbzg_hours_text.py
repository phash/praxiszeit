"""Audit 2026-12 Runde 3 (R3-D-03, R2-D-02): Stunden in den ArbZG-Meldungen
(§ 3 Tag/Woche, § 6 Nachtarbeitnehmer, § 5 Ruhezeit im XLS-Import) stehen als
H:MM — nie „8.0h (>8.0h)“ bei 8:01 h oder „Ruhezeit 11.0h“ bei 10:59 h.
"""
import pathlib
import re
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app.core.hours_format import format_hours_hm, format_rest_hm
from app.database import get_db
from app.middleware.auth import get_current_user
from tests.test_endpoints import test_app


@pytest.mark.parametrize("hours,text", [
    (8 + 1 / 60, "8:01"), (10 + 1 / 60, "10:01"), (8.0, "8:00"), (0.999999, "1:00"),
    (48.25, "48:15"), (0.0, "0:00"),
])
def test_format_hours_hm(hours, text):
    assert format_hours_hm(hours) == text


@pytest.mark.parametrize("hours,text", [(10 + 59 / 60, "10:59"), (10.9999, "10:59"), (7 + 1 / 60, "7:01")])
def test_format_rest_hm_rounds_down(hours, text):
    assert format_rest_hm(hours) == text


_APP = pathlib.Path(__file__).resolve().parents[1] / "app"
_FILES = ("routers/time_entries.py", "routers/admin_time_entries.py", "routers/change_requests.py",
          "routers/admin_change_requests.py", "services/credit_override_service.py",
          "services/xls_import_service.py")
_DECIMAL_HOURS = re.compile(r"\{[a-z_]*(hours|rest)[a-z_]*:\.1f\}h|\{[a-z_]*(hours|rest)[a-z_]*:\.1f\} h")


@pytest.mark.parametrize("rel", _FILES)
def test_no_decimal_hours_in_arbzg_texts(rel):
    src = (_APP / rel).read_text(encoding="utf-8")
    hits = [ln.strip() for ln in src.splitlines() if _DECIMAL_HOURS.search(ln) and "ArbZG" in ln
            or _DECIMAL_HOURS.search(ln) and "HOURS" in ln]
    assert not hits, hits


@pytest.fixture
def admin_client(db, test_admin):
    from app.core.limiter import limiter

    was = limiter.enabled
    limiter.enabled = False

    def _db():
        yield db

    test_app.dependency_overrides[get_db] = _db
    test_app.dependency_overrides[get_current_user] = lambda: test_admin
    yield TestClient(test_app, raise_server_exceptions=False)
    limiter.enabled = was
    test_app.dependency_overrides.clear()


_DAY = date(2026, 3, 3)  # Dienstag


def test_daily_warning_reads_hm(admin_client, test_user):
    r = admin_client.post(f"/api/admin/users/{test_user.id}/time-entries", json={
        "date": _DAY.isoformat(), "start_time": "08:00", "end_time": "16:31", "break_minutes": 30,
    })
    assert r.status_code == 201, r.text[:300]
    warnings = r.json().get("warnings") or []
    assert any("Tagesarbeitszeit beträgt 8:01 h (> 8 h)" in w for w in warnings), warnings


def test_daily_hard_limit_reads_hm(admin_client, test_user):
    r = admin_client.post(f"/api/admin/users/{test_user.id}/time-entries", json={
        "date": _DAY.isoformat(), "start_time": "07:00", "end_time": "17:46", "break_minutes": 45,
    })
    assert r.status_code in (400, 422), r.text[:300]
    assert "würde 10:01 h betragen" in r.text and "Höchstgrenze von 10 h" in r.text, r.text[:300]


def test_xls_rest_warning_reads_hm(db, test_user):
    from tests.test_xls_import_time_cells import _HEADER, _row, _xls
    from app.services.xls_import_service import parse_xls

    # 02.03. 14:00–22:00, 03.03. 08:59–12:00 → 10:59 h Ruhezeit
    data = _xls([_HEADER,
                 _row(datetime(2026, 3, 2, 14, 0), datetime(2026, 3, 2, 22, 0)),
                 _row(datetime(2026, 3, 3, 8, 59), datetime(2026, 3, 3, 12, 0))])
    entries = parse_xls(data, test_user.id, db)
    texts = [w for e in entries for w in e.arbzg_warnings if "§5" in w]
    assert texts and all("Ruhezeit 10:59 h" in w for w in texts), texts


# ---- R4-D-04: MiLoG-Warntexte ebenfalls H:MM ------------------------------------

def test_milog_texts_use_hours_minutes():
    from app.services import milog_service as ms
    over = ms.monthly_exceeded_warning_text(
        {"month_actual": 43 + 0.2 / 60, "agreed": 43.0, "year": 2026, "month": 3})
    assert "Erfasste Stunden 43:01 h" in over and "(43:00 h)" in over
    acc = ms.milog_50_warning_text(
        {"account_hours": 21.5 + 0.1 / 60, "cap": 21.5, "caveat": "Hinweis"})
    assert "(21:31 h)" in acc and "Grenze 21:30 h" in acc
    due = ms.settlement_warning_text(
        {"oldest_month": 1, "oldest_year": 2026, "hours": 7.25, "overdue": True})
    assert "(7:15 h)" in due


def test_format_hours_hm_over_never_shows_limit_over_limit():
    """Wert über der Grenze: gerundet wie sonst, nur wenn er dabei auf die Grenze
    (oder darunter) fiele, eine Minute über der Grenze (R4-D-04)."""
    from app.core.hours_format import format_hours_hm_over
    assert format_hours_hm_over(43 + 0.2 / 60, 43) == "43:01"
    assert format_hours_hm_over(43.0, 43) == "43:00"
    assert format_hours_hm_over(8 + 1 / 60, 8) == "8:01"


def test_format_hours_hm_over_no_extra_minute_from_storage_scale():
    """R5-D-02: 1 Minute = 0,016667 h (6 Stellen gespeichert) — 35:01, nicht 35:02."""
    from app.core.hours_format import format_hours_hm_over
    assert format_hours_hm_over(35.016667, 21.5) == "35:01"
    assert format_hours_hm_over(78.016667, 78) == "78:01"
    from app.services.milog_service import milog_50_warning_text, monthly_exceeded_warning_text
    assert "(35:01 h)" in milog_50_warning_text({"account_hours": 35.016667, "cap": 21.5, "caveat": "x"})
    assert "45:21 h" in monthly_exceeded_warning_text(
        {"month_actual": 45.35, "agreed": 43.0, "year": 2026, "month": 12})


def test_no_decimal_hours_in_milog_texts():
    src = (_APP / "services/milog_service.py").read_text(encoding="utf-8")
    assert ":.1f}h" not in src and ":.1f} h" not in src
