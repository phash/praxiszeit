"""#596: Personenfilter ``only_user`` der drei Monats-Exporter."""
import io
import uuid
from datetime import date, time

import openpyxl
import pytest

from app.models import TimeEntry, User, UserRole
from app.models.tenant import Tenant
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
    from odf.element import Element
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
    ws = wb.worksheets[0]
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
    full1 = openpyxl.Workbook()
    full1.remove(full1.active)
    full1._sheets.append(sheet)
    a, b = _sum_rows(full1), _sum_rows(one)
    assert len(b) == 3 and a == b


def test_only_user_tenant_mismatch_raises(db, two):
    petra, _ = two
    other = uuid.uuid4()
    for fn in (export_service.generate_monthly_report,
               export_service.generate_monthly_report_pdf,
               ods_export_service.generate_monthly_report):
        with pytest.raises(ValueError):
            fn(db, YEAR, MONTH, tenant_id=other, only_user=petra)
