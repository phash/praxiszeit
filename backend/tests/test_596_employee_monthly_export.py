"""#596: Personenfilter ``only_user`` der drei Monats-Exporter."""
import io
import uuid
from datetime import date, time

import openpyxl
import pytest

from app.models import TimeEntry, User, UserRole
from app.services import auth_service, export_service, ods_export_service
from tests.conftest import DEFAULT_TENANT_ID

YEAR, MONTH = 2026, 9


def _mk(db, first, last, username):
    u = User(username=username, email=f"{username}@example.com",
             password_hash=auth_service.hash_password("testpassword123"),
             first_name=first, last_name=last, role=UserRole.EMPLOYEE,
             weekly_hours=40.0, vacation_days=30, work_days_per_week=5,
             is_active=True, tenant_id=DEFAULT_TENANT_ID)
    db.add(u)
    db.commit()
    db.refresh(u)
    db.add(TimeEntry(user_id=u.id, tenant_id=DEFAULT_TENANT_ID, date=date(2026, 9, 3),
                     start_time=time(8, 0), end_time=time(16, 30), break_minutes=30))
    db.commit()
    return u


@pytest.fixture
def two(db, default_tenant):
    return _mk(db, "Petra", "Schulz", "pschulz"), _mk(db, "Jonas", "Brandt", "jbrandt")


def _cells(wb):
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.value is not None:
                    yield str(c.value)


def test_xlsx_only_user_has_single_sheet(db, two):
    petra, _ = two
    wb = openpyxl.load_workbook(export_service.generate_monthly_report(
        db, YEAR, MONTH, tenant_id=DEFAULT_TENANT_ID, only_user=petra))
    assert len(wb.worksheets) == 1
    assert not any("Brandt" in t for t in _cells(wb))
    assert any("Schulz" in t for t in _cells(wb))


def test_ods_only_user_has_single_table(db, two):
    from odf.opendocument import load
    from odf.table import Table
    from odf.teletype import extractText
    petra, _ = two
    bio = ods_export_service.generate_monthly_report(
        db, YEAR, MONTH, tenant_id=DEFAULT_TENANT_ID, only_user=petra)
    doc = load(io.BytesIO(bio.getvalue()))
    assert len(doc.spreadsheet.getElementsByType(Table)) == 1
    assert "Brandt" not in extractText(doc.spreadsheet)
    assert "Schulz" in extractText(doc.spreadsheet)


def test_pdf_only_user_contains_only_that_person(db, two, monkeypatch):
    import re
    import reportlab.platypus as rp
    petra, _ = two
    captured = []
    orig = rp.Table

    class _Spy(orig):
        def __init__(self, data, *a, **kw):
            captured.append(data)
            super().__init__(data, *a, **kw)

    monkeypatch.setattr(rp, "Table", _Spy)
    paras = []
    orig_p = rp.Paragraph

    class _PSpy(orig_p):
        def __init__(self, text, *a, **kw):
            paras.append(text)
            super().__init__(text, *a, **kw)

    monkeypatch.setattr(rp, "Paragraph", _PSpy)
    out = export_service.generate_monthly_report_pdf(
        db, YEAR, MONTH, tenant_id=DEFAULT_TENANT_ID, only_user=petra)
    assert out.getvalue()[:4] == b"%PDF"
    text = " ".join([str(c) for t in captured for row in t for c in row] + [str(p) for p in paras])
    flat = re.sub(r"\s+", " ", text)
    assert "Brandt" not in flat
    assert "Schulz" in flat


def _sum_rows(wb):
    return _sheet_sums(wb.worksheets[0])


def _sheet_sums(ws):
    out = {}
    for row in ws.iter_rows():
        for i, c in enumerate(row):
            if isinstance(c.value, str) and c.value in (
                    "Soll-Stunden Monat:", "Ist-Stunden Monat:", "Saldo Monat:"):
                out[c.value] = row[i + 1].value
    return out


def test_only_user_sums_equal_admin_export(db, two):
    petra, _ = two
    full = openpyxl.load_workbook(export_service.generate_monthly_report(
        db, YEAR, MONTH, tenant_id=DEFAULT_TENANT_ID))
    one = openpyxl.load_workbook(export_service.generate_monthly_report(
        db, YEAR, MONTH, tenant_id=DEFAULT_TENANT_ID, only_user=petra))
    sheet = next(w for w in full.worksheets if "Schulz" in w.title)
    a, b = _sheet_sums(sheet), _sum_rows(one)
    assert len(b) == 3 and a == b


def test_only_user_tenant_mismatch_raises(db, two):
    petra, _ = two
    other = uuid.uuid4()
    for fn in (export_service.generate_monthly_report,
               export_service.generate_monthly_report_pdf,
               ods_export_service.generate_monthly_report):
        with pytest.raises(ValueError):
            fn(db, YEAR, MONTH, tenant_id=other, only_user=petra)


# ---------------------------------------------------------------------------
# Task 2: GET /api/journal/me/export
# ---------------------------------------------------------------------------
from fastapi import Request  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import get_db  # noqa: E402
from app.middleware.auth import get_current_user  # noqa: E402
from app.models import Absence, AbsenceType, TimeEntryAuditLog  # noqa: E402
from app.models.tenant import Tenant  # noqa: E402
from tests.test_endpoints import (  # noqa: E402,F401 — Fixtures
    _db_session, tenant, endpoints_app,
)

EXP_MONTH = "2026-11"
MIME = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "ods": "application/vnd.oasis.opendocument.spreadsheet",
}


def _person(db, first, last, username, tenant_id=DEFAULT_TENANT_ID, **kw):
    u = User(username=username, email=f"{username}@example.com",
             password_hash=auth_service.hash_password("testpassword123"),
             first_name=first, last_name=last, role=UserRole.EMPLOYEE,
             weekly_hours=40.0, vacation_days=30, work_days_per_week=5,
             is_active=True, tenant_id=tenant_id, **kw)
    db.add(u)
    db.commit()
    db.refresh(u)
    db.add(TimeEntry(user_id=u.id, tenant_id=tenant_id, date=date(2026, 11, 3),
                     start_time=time(8, 0), end_time=time(16, 30), break_minutes=30))
    db.commit()
    return u


def _client_for(db, user, impersonating=False):
    def _override_db():
        yield db

    def _override_user(request: Request):
        if impersonating:
            request.state.is_impersonating = True
            request.state.impersonator_id = str(uuid.uuid4())
        return user

    endpoints_app.dependency_overrides[get_db] = _override_db
    endpoints_app.dependency_overrides[get_current_user] = _override_user
    return TestClient(endpoints_app)


@pytest.fixture
def petra(_db_session, tenant):
    p = _person(_db_session, "Petra", "Schulz", "pschulz")
    _person(_db_session, "Jonas", "Brandt", "jbrandt")
    yield p
    endpoints_app.dependency_overrides.clear()


def _text(fmt, content, monkey_text=None):
    if fmt == "xlsx":
        return " ".join(_cells(openpyxl.load_workbook(io.BytesIO(content))))
    if fmt == "ods":
        from odf.opendocument import load
        from odf.teletype import extractText
        return extractText(load(io.BytesIO(content)).spreadsheet)
    return monkey_text()


def _pdf_spy(monkeypatch):
    import reportlab.platypus as rp
    texts = []

    class _T(rp.Table):
        def __init__(self, data, *a, **kw):
            texts.extend(str(c) for row in data for c in row)
            super().__init__(data, *a, **kw)

    class _P(rp.Paragraph):
        def __init__(self, text, *a, **kw):
            texts.append(str(text))
            super().__init__(text, *a, **kw)

    monkeypatch.setattr(rp, "Table", _T)
    monkeypatch.setattr(rp, "Paragraph", _P)
    return lambda: " ".join(texts)


def _get(client, fmt="xlsx", month=EXP_MONTH):
    return client.get(f"/api/journal/me/export?month={month}&format={fmt}")


@pytest.mark.parametrize("fmt", ["pdf", "xlsx", "ods"])
def test_export_each_format_contains_only_self(_db_session, petra, fmt, monkeypatch):
    pdf_text = _pdf_spy(monkeypatch)
    r = _get(_client_for(_db_session, petra), fmt)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith(MIME[fmt])
    assert f'filename="PraxisZeit_Monat_2026-11_Schulz.{fmt}"' in r.headers["content-disposition"]
    text = _text(fmt, r.content, pdf_text)
    assert "Schulz" in text
    assert "Brandt" not in text


def _add_sick(db, user):
    db.add(Absence(user_id=user.id, tenant_id=DEFAULT_TENANT_ID, date=date(2026, 11, 5),
                   type=AbsenceType.SICK, hours=8.0))
    db.commit()


def test_export_shows_own_sick_day_in_clear(_db_session, petra):
    _add_sick(_db_session, petra)
    r = _get(_client_for(_db_session, petra))
    text = _text("xlsx", r.content)
    assert "Krank" in text


def test_export_masks_health_data_under_impersonation(_db_session, petra):
    _add_sick(_db_session, petra)
    r = _get(_client_for(_db_session, petra, impersonating=True))
    assert r.status_code == 200
    text = _text("xlsx", r.content)
    assert "Abwesenheit" in text
    assert "Krank" not in text


@pytest.mark.parametrize("month", ["2026-13", "abc", "9999-12", "0-01", "10000-01", "1999-12"])
def test_invalid_month_is_422(_db_session, petra, month):
    r = _get(_client_for(_db_session, petra), month=month)
    assert r.status_code == 422
    assert r.json()["detail"] == "Ungültiges Monatsformat (YYYY-MM erwartet)"


def test_invalid_format_is_422(_db_session, petra):
    assert _get(_client_for(_db_session, petra), "docx").status_code == 422


def test_requires_login_401(_db_session, petra):
    def _override_db():
        yield _db_session
    endpoints_app.dependency_overrides[get_db] = _override_db
    r = _get(TestClient(endpoints_app))
    assert r.status_code == 401


def test_other_tenant_data_never_included(_db_session, petra):
    other_tid = uuid.uuid4()
    _db_session.add(Tenant(id=other_tid, name="Andere Praxis", slug="andere",
                           is_active=True, mode="single"))
    _db_session.commit()
    _person(_db_session, "Karl", "Fremdmann", "kfremd", tenant_id=other_tid)
    r = _get(_client_for(_db_session, petra))
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert len(wb.worksheets) == 1
    text = " ".join(_cells(wb))
    assert "Fremdmann" not in text and "Brandt" not in text
    assert "Schulz" in text


def test_hidden_user_gets_own_sheet(_db_session, tenant):
    hidden = _person(_db_session, "Hanna", "Verborgen", "hverb", is_hidden=True)
    try:
        r = _get(_client_for(_db_session, hidden))
        assert r.status_code == 200
        wb = openpyxl.load_workbook(io.BytesIO(r.content))
        assert len(wb.worksheets) == 1
        assert "Verborgen" in " ".join(_cells(wb))
    finally:
        endpoints_app.dependency_overrides.clear()


def test_month_without_data_returns_file(_db_session, tenant):
    late = _person(_db_session, "Lena", "Spaet", "lspaet", first_work_day=date(2027, 1, 1))
    try:
        r = _get(_client_for(_db_session, late), month="2026-06")
        assert r.status_code == 200
        assert len(openpyxl.load_workbook(io.BytesIO(r.content)).worksheets) == 1
    finally:
        endpoints_app.dependency_overrides.clear()


def test_filename_is_ascii_safe(_db_session, tenant):
    u = _person(_db_session, "Maria", 'Müller-Lüdenscheidt "X"', "mmueller")
    try:
        r = _get(_client_for(_db_session, u))
        cd = r.headers["content-disposition"]
        assert 'filename="PraxisZeit_Monat_2026-11_Mueller-Luedenscheidt__X_.xlsx"' in cd
        assert "filename*=UTF-8''PraxisZeit_Monat_2026-11_Mueller-Luedenscheidt__X_.xlsx" in cd
    finally:
        endpoints_app.dependency_overrides.clear()


def test_safe_filename_part_rules():
    from app.routers.journal import _safe_filename_part
    assert _safe_filename_part("Groß") == "Gross"
    assert _safe_filename_part("Öztürk") == "Oeztuerk"
    assert _safe_filename_part("") == "Mitarbeiter"
    assert _safe_filename_part("   ") == "___"


def test_no_health_export_audit_row(_db_session, petra):
    _add_sick(_db_session, petra)
    assert _get(_client_for(_db_session, petra)).status_code == 200
    assert _db_session.query(TimeEntryAuditLog).filter(
        TimeEntryAuditLog.action == "health_export").count() == 0


def test_lower_year_bound_2000_is_ok(_db_session, petra):
    r = _get(_client_for(_db_session, petra), month="2000-01")
    assert r.status_code == 200, r.text
