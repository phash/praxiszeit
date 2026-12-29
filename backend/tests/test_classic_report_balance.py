"""Jahresreport „Classic“ (Excel): StundenSaldo = Saldo des Monatsberichts.

Bis 1.30.0 rechnete das Blatt mit einem eigenen Modell {Arbeit, Krank, Urlaub}
und wich deshalb ab:

* Krank/Urlaub am halben oder verkürzten 24./31.12. wurden mit dem vollen
  Tagessoll abgezogen, obwohl das Soll des Tages nur halb ist (+4 h je Tag),
* Personen ohne Stundenzählung bekamen Ist und ein Plus,
* Fortbildung, Sonstiges, bezahlte Freistellung und das feste Monats-Soll
  fehlten ganz (−8 h je Tag gegenüber dem Konto im selben Blatt).

Geprüft wird jede Person über alle zwölf Monate gegen ``get_monthly_balance``,
mit und ohne Gesundheitsdaten; dazu das Beschäftigungsfenster der Zählungen.
"""
from datetime import date
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from app.models import Absence, AbsenceType, PublicHoliday
from app.services import calculation_service as cs, export_service, ods_export_service
from tests.conftest import DEFAULT_TENANT_ID
from tests.reduced_days_helpers import make_user_3h, reduce_day
from tests.setting_helpers import set_setting
from tests.test_497_498_export_day_rows import _ods_rows, _ods_table
from tests.test_endpoints import test_app
from tests.wh_change_helpers import absence, add_row, admin_client, entry, freeze, t

YEAR = 2026
D24, D31 = date(2026, 12, 24), date(2026, 12, 31)  # beide Donnerstag
V, S = AbsenceType.VACATION, AbsenceType.SICK
ROWS = {"soll": 7, "krank": 8, "urlaub": 9, "aktuell": 10, "ist": 11, "saldo": 12, "konto": 14, "rest": 15}


@pytest.fixture(autouse=True)
def _clock(monkeypatch):
    freeze(monkeypatch, date(2026, 12, 29))


def _classic(db, user, health):
    """{Zeile: [Januar … Dezember]} des Classic-Blatts."""
    wb = load_workbook(export_service.generate_yearly_report_classic(
        db, YEAR, include_health_data=health, tenant_id=DEFAULT_TENANT_ID))
    ws = next(s for s in wb if s.cell(row=2, column=2).value == f"{user.first_name} {user.last_name}")
    return {k: [ws.cell(row=r, column=m + 2).value for m in range(1, 13)] for k, r in ROWS.items()}


def _assert_matches_report(db, user, health):
    rows = _classic(db, user, health)
    for i in range(12):
        expected = float(cs.get_monthly_balance(db, user, YEAR, i + 1))
        v = {k: rows[k][i] for k in rows}
        assert v["saldo"] == pytest.approx(expected, abs=0.001), (i + 1, expected, v)
        krank = v["krank"] if health else 0
        assert v["krank"] == "–" or health
        assert v["soll"] - krank - v["urlaub"] == pytest.approx(v["aktuell"], abs=0.001), (i + 1, v)
        assert v["ist"] - v["aktuell"] == pytest.approx(v["saldo"], abs=0.001), (i + 1, v)
        assert v["urlaub"] >= 0 and v["soll"] >= 0
    return rows


def _mode(db, d, mode):
    if mode == "max_hours":
        reduce_day(db, d, 4)
    else:
        set_setting(db, f"special_day_dec{d.day}_mode", mode)


# ---------------------------------------------------------------------------
# Alle Personentypen, zwölf Monate
# ---------------------------------------------------------------------------

def _person(db, kind):
    if kind == "vollzeit":
        return make_user_3h(db, weekly_hours=Decimal("40"))
    if kind == "tagesplan":
        return make_user_3h(db, weekly_hours=Decimal("23.5"), use_daily_schedule=True, work_days_per_week=4,
                            hours_monday=Decimal("8.25"), hours_tuesday=Decimal("5"),
                            hours_wednesday=Decimal("4"), hours_thursday=Decimal("6.25"))
    if kind == "minijob":
        flags = dict(milog_working_time_account=True, use_fixed_monthly_target=True,
                     agreed_monthly_hours=Decimal("40"))
        u = make_user_3h(db, weekly_hours=Decimal("10"), use_daily_schedule=True, work_days_per_week=2,
                         hours_monday=Decimal("5"), hours_thursday=Decimal("5"), **flags)
        add_row(db, u, date(2020, 1, 1), day_hours=[5, None, None, 5, None],
                vacation_days=Decimal("30"), track_hours=True, **flags)
        return u
    if kind == "ohne_zaehlung":
        u = make_user_3h(db, weekly_hours=Decimal("40"), track_hours=False)
        add_row(db, u, date(2020, 1, 1), weekly_hours=40, track_hours=False)
        return u
    if kind == "zaehlung_ab_juli":
        u = make_user_3h(db, weekly_hours=Decimal("40"))
        add_row(db, u, date(2020, 1, 1), weekly_hours=40, track_hours=False)
        add_row(db, u, date(2026, 7, 1), weekly_hours=40, track_hours=True)
        return u
    assert kind == "eintritt_austritt"
    return make_user_3h(db, weekly_hours=Decimal("40"), first_work_day=date(2026, 2, 11),
                        last_work_day=date(2026, 11, 18))


KINDS = ("vollzeit", "tagesplan", "minijob", "ohne_zaehlung", "zaehlung_ab_juli", "eintritt_austritt")


def _seed_year(db, user):
    """Jeder Monat trägt jede Abwesenheitsart, Halbtage und Tage mit
    Abwesenheit und Zeiteintrag; Dezember zusätzlich 24./31.12."""
    db.add(PublicHoliday(tenant_id=DEFAULT_TENANT_ID, date=date(2026, 5, 14), name="Himmelfahrt", year=YEAR))
    db.add(PublicHoliday(tenant_id=DEFAULT_TENANT_ID, date=date(2026, 12, 25), name="Weihnachten", year=YEAR))
    reduce_day(db, date(2026, 2, 16), 4)

    def soll(d):
        return float(cs.get_daily_target_for_date(user, d, cs.get_schedule_for_date(db, user, d)))

    for m in range(1, 13):
        monday = next(date(YEAR, m, d) for d in range(1, 8) if date(YEAR, m, d).weekday() == 0)

        def day(offset):
            return date.fromordinal(monday.toordinal() + offset)

        for off, typ, half in (
            (0, V, False), (1, S, False), (2, AbsenceType.TRAINING, False), (3, AbsenceType.OTHER, False),
            (4, AbsenceType.PAID_LEAVE, False), (7, AbsenceType.OVERTIME, False), (8, V, True), (9, S, True),
            (10, V, False), (14, AbsenceType.PAID_LEAVE, True),
        ):
            absence(db, user, day(off), typ, hours=soll(day(off)) * (0.5 if half else 1), half_day=half)
        entry(db, user, day(10), t(8), t(10), grace=None)    # Urlaubstag, an dem gearbeitet wurde
        entry(db, user, day(9), t(8), t(12), grace=None)     # Arbeitshälfte neben halbem Kranktag
        entry(db, user, day(15), t(8), t(17), brk=30, grace=None)
        entry(db, user, day(16), t(8), t(11, 10), grace=None)
    absence(db, user, date(2026, 2, 16), S, hours=soll(date(2026, 2, 16)))
    absence(db, user, D24, V, hours=soll(D24))
    absence(db, user, D31, S, hours=soll(D31))


@pytest.mark.parametrize("mode", ["working_day", "half_day", "max_hours", "free"])
@pytest.mark.parametrize("kind", KINDS)
def test_saldo_equals_monthly_report_all_year(db, default_tenant, kind, mode):
    _mode(db, D24, mode)
    _mode(db, D31, mode)
    user = _person(db, kind)
    _seed_year(db, user)
    shown = _assert_matches_report(db, user, True)
    masked = _assert_matches_report(db, user, False)
    assert masked["saldo"] == pytest.approx(shown["saldo"])
    assert masked["soll"] == shown["soll"] and masked["urlaub"] == shown["urlaub"]
    if kind == "ohne_zaehlung":
        for key in ("soll", "krank", "urlaub", "aktuell", "ist", "saldo", "konto"):
            assert shown[key] == [0] * 12, key
    elif kind != "eintritt_austritt":
        assert any(shown["krank"]) and any(shown["urlaub"])  # nicht leer geprüft


# ---------------------------------------------------------------------------
# Einzelfälle mit nachgerechneten Zahlen (Dezember 2026, 40 h, 25.12. Feiertag)
# ---------------------------------------------------------------------------

@pytest.fixture
def december(db, test_user):
    db.add(PublicHoliday(tenant_id=DEFAULT_TENANT_ID, date=date(2026, 12, 25), name="Weihnachten", year=YEAR))
    db.commit()
    return test_user


@pytest.mark.parametrize("health", [True, False])
@pytest.mark.parametrize("typ", [V, S])
@pytest.mark.parametrize("mode, tag, soll", [("half_day", 4, 172), ("max_hours", 4, 172), ("free", 0, 168)])
def test_full_day_on_reduced_christmas_eve(db, december, mode, tag, soll, typ, health):
    """Gebucht sind 8 h, das Soll des Tages ist 4 h bzw. 0: abgezogen wird das Soll."""
    _mode(db, D24, mode)
    absence(db, december, D24, typ, hours=8)
    r = _classic(db, december, health)
    assert r["soll"][11] == soll
    if typ == V:
        assert r["urlaub"][11] == tag
    elif health:
        assert r["krank"][11] == tag
    assert r["saldo"][11] == -(soll - tag)


def test_closure_vacation_is_not_weighted_twice(db, december):
    """Betriebsferien speichern am halben Tag schon das gewichtete Soll (4 h)."""
    set_setting(db, "special_day_dec24_mode", "half_day")
    absence(db, december, D24, V, hours=4)
    r = _classic(db, december, True)
    assert (r["soll"][11], r["urlaub"][11], r["saldo"][11]) == (172, 4, -168)


@pytest.mark.parametrize("typ, soll, ist", [
    (AbsenceType.PAID_LEAVE, 168, 0), (AbsenceType.OTHER, 168, 0), (AbsenceType.TRAINING, 176, 8),
    (AbsenceType.OVERTIME, 176, 0),
])
def test_other_absence_types(db, december, typ, soll, ist):
    absence(db, december, date(2026, 12, 28), typ, hours=8)
    r = _classic(db, december, True)
    assert (r["soll"][11], r["ist"][11], r["saldo"][11]) == (soll, ist, ist - soll)


def test_masked_sheet_does_not_reveal_sickness(db, default_tenant):
    """Art. 9: ohne Gesundheitsdaten sieht das Blatt einer kranken Person genauso
    aus wie das einer, die an dem Tag gearbeitet hat bzw. auf Fortbildung war."""
    people = [make_user_3h(db, username=f"p{i}", email=f"p{i}@t.l", last_name=n, weekly_hours=Decimal("40"))
              for i, n in enumerate(("Krankmann", "Arbeitmann", "Lernmann"))]
    d = date(2026, 6, 10)
    for p in people:  # das Konto (Zeile 14) beginnt mit dem ersten Eintrag
        entry(db, p, date(2026, 1, 5), t(8), t(16), grace=None)
    absence(db, people[0], d, S, hours=8)
    entry(db, people[1], d, t(8), t(16), grace=None)
    absence(db, people[2], d, AbsenceType.TRAINING, hours=8)
    wb = load_workbook(export_service.generate_yearly_report_classic(db, YEAR, tenant_id=DEFAULT_TENANT_ID))

    def cells(user):
        ws = next(s for s in wb if s.cell(row=2, column=2).value == f"{user.first_name} {user.last_name}")
        return {c.coordinate: c.value for row in ws.iter_rows() for c in row if c.coordinate != "B2"}

    sick, worked, trained = map(cells, people)
    assert sick == worked == trained
    assert sick["H11"] == 8


@pytest.mark.parametrize("health", [True, False])
def test_labels_say_what_is_counted(db, test_user, health):
    wb = load_workbook(export_service.generate_yearly_report_classic(
        db, YEAR, include_health_data=health, tenant_id=DEFAULT_TENANT_ID))
    ws = wb.worksheets[0]
    assert ws["A11"].value == "erbrachte Stunden + Gutschrift"
    notes = " ".join(ws.cell(row=r, column=1).value or "" for r in range(18, 23))
    assert "Fortbildung" in notes and "bezahlte Freistellung" in notes
    assert ("Krankheit" in notes) is (not health)
    # Zeile 9 zählt am halben 24.12. 4 h, Zeile 15 die gebuchten 8 h — das Blatt sagt es.
    assert "Resturlaub in Stunden zieht die gebuchten Stunden ab" in notes
    assert ("Krank und Urlaub:" in notes) is health


# ---------------------------------------------------------------------------
# Beschäftigungsfenster: Tage nach dem Austritt zählen in keiner Jahresübersicht
# ---------------------------------------------------------------------------

LAST_DAY = date(2026, 11, 30)
COUNTED = (S, AbsenceType.TRAINING, AbsenceType.OVERTIME, AbsenceType.OTHER, AbsenceType.PAID_LEAVE)


@pytest.fixture
def leaver(db, test_user):
    """Je Art ein Tag im November (zählt) und zwei im Dezember nach dem Austritt."""
    test_user.first_work_day = date(2020, 1, 1)
    test_user.last_work_day = LAST_DAY
    db.commit()
    for i, typ in enumerate(COUNTED + (V,)):
        absence(db, test_user, date(2026, 11, 2 + i + (2 if i > 4 else 0)), typ)
    for i, typ in enumerate(COUNTED + (V,)):
        for d in (date(2026, 12, 1), date(2026, 12, 2)):
            absence(db, test_user, date.fromordinal(d.toordinal() + (i % 3) * 7 + (2 if i > 2 else 0)), typ)
    return test_user


def test_absence_overview_sheets_respect_employment_window(db, leaver):
    xlsx = load_workbook(export_service.generate_yearly_report(
        db, YEAR, include_health_data=True, tenant_id=DEFAULT_TENANT_ID))
    name = f"{leaver.last_name}, {leaver.first_name}"

    def row(sheet):
        return next(r for r in xlsx[sheet].iter_rows(min_row=4, values_only=True) if r[0] == name)

    assert row("Jahresübersicht")[9] == 1
    assert row("Abwesenheiten")[1:8] == (1, 1, 1, 1, 1, 1, 6)

    ods = ods_export_service.generate_yearly_report(
        db, YEAR, include_health_data=True, tenant_id=DEFAULT_TENANT_ID)

    def ods_row(sheet):
        return next(r for r in _ods_rows(_ods_table(ods, sheet)) if r and r[0][0] == name)

    assert float(ods_row("Jahresübersicht")[7][1]) == 1
    assert [float(c[1]) for c in ods_row("Abwesenheiten")[1:8]] == [1, 1, 1, 1, 1, 1, 6]


def test_dashboard_and_yearly_report_respect_employment_window(db, leaver, test_admin):
    try:
        own = admin_client(db, leaver).get(f"/api/dashboard/absence-summary?year={YEAR}").json()
        rows = admin_client(db, test_admin).get(
            f"/api/admin/reports/yearly-absences?year={YEAR}&include_health_data=true").json()
    finally:
        test_app.dependency_overrides.clear()
    row = next(r for r in rows if r["user_id"] == str(leaver.id))
    for data, comp in ((own, "overtime_days"), (row, "overtime_comp_days")):
        assert [data[k] for k in ("vacation_days", "sick_days", "training_days", comp, "other_days",
                                  "paid_leave_days", "total_days")] == [1, 1, 1, 1, 1, 1, 6]


def _ods_classic(db, user, health=True):
    ods = ods_export_service.generate_yearly_report_classic(
        db, YEAR, include_health_data=health, tenant_id=DEFAULT_TENANT_ID)
    return {r[0][0]: r for r in _ods_rows(_ods_table(ods, f"{user.last_name} {user.first_name}")) if r}


def test_classic_ods_respects_employment_window(db, leaver):
    rows = _ods_classic(db, leaver)
    assert [float(c[1]) for c in rows["Dezember"][1:10]] == [0] * 9
    assert [float(c[1]) for c in rows["November"][4:10]] == [8] * 6
    assert [float(c[1]) for c in rows["Gesamt"][4:10]] == [8] * 6
    assert float(rows["Urlaub genommen (Std):"][1][1]) == 8


def test_classic_vacation_rest_row_respects_employment_window(db, test_user):
    """Austritt 15.06., Urlaub im Juli bleibt als Zeile stehen: der Rest sinkt nicht."""
    test_user.first_work_day = date(2020, 1, 1)
    test_user.last_work_day = date(2026, 6, 15)
    db.commit()
    for d in range(6, 11):
        absence(db, test_user, date(2026, 7, d), V)
    rest = _classic(db, test_user, True)["rest"]
    assert rest[6:] == [rest[11]] * 6


# ---------------------------------------------------------------------------
# Abwesenheitsstunden der Tageszeile: eine Rundung für Excel, ODS und PDF
# ---------------------------------------------------------------------------

def test_absence_hours_text_is_the_same_in_all_formats(db, test_user, monkeypatch):
    from tests.test_497_498_export_day_rows import (
        _ods_day_rows, _pdf_main_table, _xlsx_day_rows, _xlsx_employee_sheet)
    days = {date(2026, 9, 1): (8.25, "Urlaub (8.25h)"), date(2026, 9, 2): (7.75, "Urlaub (7.75h)"),
            date(2026, 9, 3): (8, "Urlaub (8.0h)")}
    for d, (hours, _text) in days.items():
        db.add(Absence(user_id=test_user.id, tenant_id=DEFAULT_TENANT_ID, date=d, type=V, hours=hours))
    db.commit()
    kw = dict(tenant_id=DEFAULT_TENANT_ID)
    sheet = f"{test_user.last_name} {test_user.first_name}"
    texts = {
        "xlsx": _xlsx_day_rows(_xlsx_employee_sheet(
            export_service.generate_monthly_report(db, YEAR, 9, **kw), test_user)),
        "xlsx-jahr": _xlsx_day_rows(_xlsx_employee_sheet(
            export_service.generate_yearly_report(db, YEAR, **kw), test_user, yearly=True)),
        "ods": _ods_day_rows(_ods_table(ods_export_service.generate_monthly_report(db, YEAR, 9, **kw), sheet)),
        "ods-jahr": _ods_day_rows(_ods_table(ods_export_service.generate_yearly_report(db, YEAR, **kw), sheet)),
        "pdf": _pdf_main_table(db, monkeypatch, YEAR, 9)[1],
    }
    for fmt, rows in texts.items():
        for d, (_hours, text) in days.items():
            cells = [c[0] if isinstance(c, tuple) else c for c in rows[d]]
            assert text in cells, (fmt, d, cells)
