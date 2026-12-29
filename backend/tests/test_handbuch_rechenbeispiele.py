"""Handbuch „So rechnet PraxisZeit": jede Zahl der Rechenbeispiele wird nachgerechnet.

``frontend/src/handbuch/content/rechenbeispiele.json`` ist die gemeinsame Quelle
der Beispielzahlen. Die Tabellen in ``so-rechnet.ts`` und die Diagramm-Konstanten
in ``diagrams/values.ts`` werden vom vitest-Fall ``rechenbeispiele.test.ts`` gegen
dieselbe Datei geprüft; hier rechnet der echte Berechnungscode jeden Eintrag nach
(``calculation_service``, ``work_window_service.clamp``, ``work_blocks_service``,
``milog_service``, Betriebsferien über die API). Abschnittsnummern der Fälle:
``docs/BERECHNUNGEN.md``.

Die Datei liegt im Repo-Teil ``frontend/`` — wie ``test_frontend_dockerignore.py``
überspringt sich der Test im reinen Backend-Container (nur ``backend/`` gemountet)
und läuft in GitHub-CI und ``scripts/local-ci.sh`` (Repo gemountet).
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import date, time, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import get_db
from app.middleware.auth import get_current_user, require_admin
from app.models import Absence, AbsenceType, PublicHoliday, TimeEntry, User, UserRole
from app.models.system_setting import SystemSetting
from app.models.year_carryover import YearCarryover
from app.services import auth_service, calculation_service, milog_service, special_days_service
from app.services import work_blocks_service
from app.services import work_window_service as wws
from app.services.holiday_service import invalidate_holiday_cache
from app.core.minimum_wage import minimum_wage_for
from tests.conftest import DEFAULT_TENANT_ID
from tests.setting_helpers import set_setting
from tests.wh_change_helpers import add_row
from tests.work_blocks_fixtures import K_BLOCKS, block_week

JSON_PATH = Path(__file__).resolve().parents[2] / "frontend" / "src" / "handbuch" / "content" / "rechenbeispiele.json"

pytestmark = pytest.mark.skipif(
    not JSON_PATH.is_file(),
    reason=f"{JSON_PATH} nicht erreichbar (Backend-Container ohne Repo; läuft in CI und local-ci.sh)",
)

DATA = json.loads(JSON_PATH.read_text(encoding="utf-8")) if JSON_PATH.is_file() else {"cases": []}
CASES = {c["id"]: c for c in DATA["cases"]}
_NUM = re.compile(r"[−+-]?\d+(?:[.,]\d+)?")
_HM = re.compile(r"^(\d+):(\d{2})\b")


def _text_number(text: str) -> float:
    """Erste Zahl eines Anzeigetexts: „5,00 h" → 5,0; „−8,00 h" → −8,0; „4:25 h" → 4,4167."""
    t = text.replace("±", "").strip()
    m = _HM.match(t)
    if m:
        return int(m.group(1)) + int(m.group(2)) / 60
    m = _NUM.search(t)
    assert m, f"keine Zahl in {text!r}"
    return float(m.group(0).replace("−", "-").replace(",", "."))


def check(case_id: str, **actual):
    """Vergleicht die nachgerechneten Werte mit dem JSON-Eintrag (Zahl UND Anzeigetext)."""
    case = CASES[case_id]
    spec = case["values"]
    assert set(spec) == set(actual), f"{case_id}: Schlüssel {sorted(spec)} != {sorted(actual)}"
    for key, got in actual.items():
        exp = spec[key]
        if isinstance(got, (int, float, Decimal)):
            assert float(got) == pytest.approx(exp["v"], abs=0.005), f"{case_id}.{key}: {got} != {exp['v']}"
            # Anzeigetext und Zahl müssen zusammenpassen (z. B. 4,08 für 4,0833).
            assert _text_number(exp["text"]) == pytest.approx(exp["v"], abs=0.0051), f"{case_id}.{key} Text/Zahl"
        else:
            assert got == exp["v"], f"{case_id}.{key}: {got!r} != {exp['v']!r}"
        if case.get("row"):
            cell = case["row"][exp["col"]]  # spaltengenau: der Text steht in SEINER Spalte
            assert exp["text"] in cell, f"{case_id}.{key}: {exp['text']!r} fehlt in Spalte {exp['col']} ({cell!r})"


# ---------------------------------------------------------------------------
# Bausteine
# ---------------------------------------------------------------------------

def _user(db, name="hb", weekly=40.0, days=5, vacation=30, **kw):
    u = User(
        username=name, email=f"{name}@x.de", password_hash=auth_service.hash_password("test123"),
        first_name=name, last_name="T", role=kw.pop("role", UserRole.EMPLOYEE), weekly_hours=weekly,
        vacation_days=vacation, work_days_per_week=days, is_active=True, track_hours=True,
        tenant_id=DEFAULT_TENANT_ID, **kw,
    )
    db.add(u); db.commit(); db.refresh(u)
    return u


def _entry(db, user, d, start, end, pause=0):
    e = TimeEntry(user_id=user.id, tenant_id=DEFAULT_TENANT_ID, date=d, start_time=start, end_time=end,
                  break_minutes=pause)
    db.add(e); db.commit()
    return e


def _absence(db, user, d, typ, hours=8.0):
    a = Absence(user_id=user.id, tenant_id=DEFAULT_TENANT_ID, date=d, type=typ, hours=hours, half_day=False)
    db.add(a); db.commit()
    return a


def _weekdays(year, month):
    d, out = date(year, month, 1), []
    while d.month == month:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _hh(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


@pytest.fixture
def holidays_clean(db, default_tenant):
    invalidate_holiday_cache()
    yield
    invalidate_holiday_cache()


def _schedule(db, user, d):
    return calculation_service.get_schedule_for_date(db, user, d)


# ---------------------------------------------------------------------------
# 2. Tagessoll (BERECHNUNGEN 3.1–3.3)
# ---------------------------------------------------------------------------

MON = date(2026, 6, 1)  # Montag


@pytest.mark.parametrize("case_id, weekly, days", [
    ("tagessoll-vollzeit", 40.0, 5),
    ("tagessoll-teilzeit", 25.0, 5),
    ("tagessoll-3-tage", 24.0, 3),
])
def test_tagessoll_gleichmaessig(db, default_tenant, case_id, weekly, days):
    u = _user(db, weekly=weekly, days=days)
    got = calculation_service.get_daily_target_for_date(u, MON, _schedule(db, u, MON))
    check(case_id, daily_target=got)


def test_tagessoll_tagesplan(db, default_tenant):
    u = _user(db, weekly=24.0, days=3, use_daily_schedule=True,
              hours_monday=8.0, hours_tuesday=8.0, hours_wednesday=8.0, hours_thursday=0.0, hours_friday=0.0)
    day = lambda n: calculation_service.get_daily_target_for_date(u, MON + timedelta(days=n), _schedule(db, u, MON + timedelta(days=n)))  # noqa: E731
    check("tagessoll-tagesplan", mo=day(0), mi=day(2), do=day(3), fr=day(4))


@pytest.mark.parametrize("case_id, blocks, pause", [
    ("tagessoll-bloecke", [("08:00", "12:00"), ("15:00", "18:00")], 30),
    ("tagessoll-bloecke-4-08", [("08:00", "12:05")], 0),
])
def test_tagessoll_aus_bloecken(case_id, blocks, pause):
    week = block_week(pause=pause, mon=blocks)
    check(case_id, daily_target=work_blocks_service.derive_targets(week)["hours_monday"])


def test_tagessoll_im_wechsel(db, default_tenant):
    """#613 (BERECHNUNGEN 3.3a): Woche 1 Mo–Fr je 5 h, Woche 2 je 9,75 h."""
    from tests.rotation_fixtures import rotation_row
    u = _user(db, weekly=40.0, days=5)
    rotation_row(db, u, MON, [[5] * 5, [9.75] * 5], anchor=MON)
    week2 = MON + timedelta(weeks=1, days=2)
    check("tagessoll-wechsel",
          woche1=calculation_service.get_daily_target_for_date(u, MON, _schedule(db, u, MON)),
          woche2=calculation_service.get_daily_target_for_date(u, week2, _schedule(db, u, week2)))


# ---------------------------------------------------------------------------
# 3. Ist und Pausen (BERECHNUNGEN 4)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("case_id, start, end, pause", [
    ("ist-pause-30", time(8), time(16, 30), 30),
    ("ist-ohne-pause", time(8), time(12, 5), 0),
    ("ist-boden-null", time(8), time(8, 20), 30),
])
def test_ist_net_hours(case_id, start, end, pause):
    e = TimeEntry(date=MON, start_time=start, end_time=end, break_minutes=pause, uncredited_minutes=0)
    check(case_id, net_hours=e.net_hours)


# ---------------------------------------------------------------------------
# 4. Blöcke und Kappung (BERECHNUNGEN 4.1; Tabelle Mo 08–12 + 15–18, Puffer 15)
# ---------------------------------------------------------------------------

def _clamp_user(blocks):
    return User(username="k", email="k@x.de", password_hash="h", first_name="K", last_name="K",
                role=UserRole.EMPLOYEE, weekly_hours=40.0, work_days_per_week=5, vacation_days=30,
                track_hours=True, tenant_id=DEFAULT_TENANT_ID, work_blocks=blocks)


def _clamped(db, blocks, day, start, end, pause=0, grace=15):
    r = wws.clamp(db, _clamp_user(blocks), day, start, end, grace, credit_override=False)
    e = TimeEntry(date=day, start_time=r.eff_start, end_time=r.eff_end, raw_start_time=r.raw_start,
                  raw_end_time=r.raw_end, break_minutes=pause, uncredited_minutes=r.uncredited_minutes)
    return r, e


@pytest.mark.parametrize("case_id, start, end, pause", [
    ("kappung-durchgestempelt", time(8), time(18), 0),
    ("kappung-ausstempeln-12-05", time(8), time(12, 5), 0),
    ("kappung-in-luecke", time(12, 30), time(14, 30), 0),
    ("kappung-huelle-und-luecke", time(7), time(19), 0),
    ("kappung-vor-huelle", time(5), time(7), 0),
    ("kappung-pause-30", time(8), time(18), 30),
])
def test_kappung_tabelle(db, default_tenant, holidays_clean, case_id, start, end, pause):
    r, e = _clamped(db, K_BLOCKS, MON, start, end, pause)
    check(case_id, stored=f"{r.eff_start:%H:%M}–{r.eff_end:%H:%M}", uncredited=r.uncredited_minutes,
          net_hours=e.net_hours, not_credited=wws.not_credited_minutes(e))


def test_kappung_werktag_ohne_block(db, default_tenant, holidays_clean):
    tue = MON + timedelta(days=1)
    r, e = _clamped(db, block_week(mon=[("08:00", "12:00"), ("15:00", "18:00")]), tue, time(9), time(12))
    assert r.eff_start == r.eff_end  # auf 0 h zusammengezogen
    check("kappung-werktag-ohne-block", net_hours=e.net_hours, not_credited=wws.not_credited_minutes(e))


def test_kappung_puffer_beispiel_07_30(db, default_tenant, holidays_clean):
    """Brief: 07:30 → 07:45 bei Block 08:00 und Puffer 15 min (Hülle = erster Block − Puffer)."""
    blocks = block_week(mon=[("08:00", "12:00"), ("15:00", "16:00")])
    r = wws.clamp(db, _clamp_user(blocks), MON, time(7, 30), time(12), 15, credit_override=False)
    check("kappung-puffer-07-30", eff_start=f"{r.eff_start:%H:%M}", raw_start=f"{r.raw_start:%H:%M}")


DIAGRAM_BLOCKS = block_week(mon=[("08:00", "12:00"), ("15:00", "16:00")])


@pytest.mark.parametrize("case_id, start, end", [
    ("diagram-eintrag-a", time(7, 30), time(12, 10)),
    ("diagram-eintrag-b", time(13), time(16, 30)),
])
def test_diagram_zeitstrahl(db, default_tenant, holidays_clean, case_id, start, end):
    r, e = _clamped(db, DIAGRAM_BLOCKS, MON, start, end)
    check(case_id, eff_start=f"{r.eff_start:%H:%M}", eff_end=f"{r.eff_end:%H:%M}",
          uncredited=r.uncredited_minutes, net_hours=e.net_hours, not_credited=wws.not_credited_minutes(e))


def test_diagram_huelle_und_luecke(db, default_tenant, holidays_clean):
    """Hülle 07:45–16:15; die Lücke 12:00–15:00 schrumpft um 15 min je Rand auf 12:15–14:45 (150 min)."""
    blocks = DIAGRAM_BLOCKS
    r = wws.clamp(db, _clamp_user(blocks), MON, time(7), time(17), 15, credit_override=False)
    segs = wws.gap_segments(db, _clamp_user(blocks), MON, time(7), time(17), 15, credit_override=False)
    check("diagram-huelle-luecke", hull_start=f"{r.eff_start:%H:%M}", hull_end=f"{r.eff_end:%H:%M}",
          gap_min=sum(segs))
    # Eine Lücke ≤ 2 × Puffer verschwindet (2g = 30 min, 2g + 1 = 31 min bleibt 1 min).
    short = block_week(mon=[("08:00", "12:00"), ("12:30", "16:00")])
    none = wws.gap_segments(db, _clamp_user(short), MON, time(8), time(16), 15, credit_override=False)
    assert sum(none) == 0
    one_over = block_week(mon=[("08:00", "12:00"), ("12:31", "16:00")])
    assert sum(wws.gap_segments(db, _clamp_user(one_over), MON, time(8), time(16), 15, credit_override=False)) == 1


# ---------------------------------------------------------------------------
# 5. Monatssoll, Saldo, Stichtag (BERECHNUNGEN 5, 7, 13.1, 13.3)
# ---------------------------------------------------------------------------

@pytest.fixture
def jan_feb(db, default_tenant, holidays_clean):
    """Jan 2026: 22 Werktage, 1 Feiertag, 4 Urlaubstage, 14 × 8,00 h + 3 × 8,50 h gearbeitet (13.1).
    Feb 2026: 20 Werktage, 19 × 8,00 h gearbeitet + 1 Tag Überstundenausgleich (13.3)."""
    u = _user(db)
    holiday = date(2026, 1, 6)
    db.add(PublicHoliday(date=holiday, name="Feiertag", year=2026, tenant_id=DEFAULT_TENANT_ID)); db.commit()
    invalidate_holiday_cache()
    jan = _weekdays(2026, 1)
    assert len(jan) == 22
    vacation = [date(2026, 1, 12), date(2026, 1, 13), date(2026, 1, 14), date(2026, 1, 15)]
    for d in vacation:
        _absence(db, u, d, AbsenceType.VACATION)
    working = [d for d in jan if d != holiday and d not in vacation]
    assert len(working) == 17
    for i, d in enumerate(working):
        _entry(db, u, d, time(8), time(16, 30) if i >= 14 else time(16))
    feb = _weekdays(2026, 2)
    assert len(feb) == 20
    off = date(2026, 2, 10)
    _absence(db, u, off, AbsenceType.OVERTIME)
    for d in feb:
        if d != off:
            _entry(db, u, d, time(8), time(16))
    return u


def test_monatssaldo_januar(db, jan_feb):
    soll = calculation_service.get_monthly_target(db, jan_feb, 2026, 1)
    ist = calculation_service.get_monthly_actual(db, jan_feb, 2026, 1)
    assert soll == Decimal("136.00") and 17 * Decimal(8) == soll
    soll_days = len([d for d in _weekdays(2026, 1) if calculation_service.get_range_target(db, jan_feb, d, d) > 0])
    check("monat-soll", soll_days=soll_days, soll=soll)
    check("monat-ist", ist=ist)
    check("monat-saldo", saldo=ist - soll)


def test_monatssaldo_februar_und_konto(db, jan_feb):
    saldo = calculation_service.get_monthly_balance(db, jan_feb, 2026, 2)
    check("monat-ueberstundenausgleich", saldo=saldo)
    konto_jan = calculation_service.get_overtime_account(db, jan_feb, 2026, 1)
    konto_feb = calculation_service.get_overtime_account(db, jan_feb, 2026, 2)
    check("monat-konto", jan=konto_jan, feb=konto_feb)


def test_beispielmonate_maerz_april_sind_summen():
    """Mär/Apr sind erfundene Beispielwerte (im Handbuch als „Beispiel" benannt); das Konto ist Σ Monatssalden."""
    months = DATA["diagram_months"]
    konto = 0.0
    for m in months:
        konto += m["saldo"]
        assert konto == pytest.approx(m["konto"])
    assert [m["name"] for m in months] == ["Jan.", "Feb.", "Mär.", "Apr."]
    assert months[0]["saldo"] == pytest.approx(float(CASES["monat-saldo"]["values"]["saldo"]["v"]))
    assert months[1]["saldo"] == pytest.approx(float(CASES["monat-ueberstundenausgleich"]["values"]["saldo"]["v"]))


def test_stichtag_bis_heute(db, default_tenant):
    u = _user(db)
    today = date(2026, 3, 11)
    without = calculation_service.get_soll_cutoff_date(db, u, today=today)
    _entry(db, u, today, time(8), time(16))
    with_entry = calculation_service.get_soll_cutoff_date(db, u, today=today)
    check("monat-stichtag-ausgestempelt", cutoff=f"{with_entry:%d.%m.}")
    check("monat-stichtag-nicht", cutoff=f"{without:%d.%m.}")


# ---------------------------------------------------------------------------
# 6. Abwesenheiten-Matrix (BERECHNUNGEN 6; 8-h-Tag, Mo 12.01.2026)
# ---------------------------------------------------------------------------

_LABELS = {AbsenceType.VACATION: "abw-urlaub", AbsenceType.SICK: "abw-krank", AbsenceType.TRAINING: "abw-fortbildung",
           AbsenceType.PAID_LEAVE: "abw-freistellung", AbsenceType.OTHER: "abw-sonstige",
           AbsenceType.OVERTIME: "abw-ueberstundenausgleich"}


@pytest.mark.parametrize("typ", list(_LABELS))
def test_abwesenheiten_matrix(db, default_tenant, holidays_clean, typ):
    u = _user(db)
    d = date(2026, 1, 12)
    _absence(db, u, d, typ)
    soll = calculation_service.get_range_target(db, u, d, d)
    ist = calculation_service.get_range_actual(db, u, d, d)
    used = calculation_service.get_vacation_account(db, u, 2026)["used_days"]
    check(_LABELS[typ], soll=soll, ist=ist, saldo=ist - soll, vacation_days=used)


# ---------------------------------------------------------------------------
# 7. Urlaubskonto (BERECHNUNGEN 8, 13.4)
# ---------------------------------------------------------------------------

def _four_vacation_days(db, u):
    for d in (date(2026, 3, 9), date(2026, 3, 10), date(2026, 3, 11), date(2026, 3, 12)):
        _absence(db, u, d, AbsenceType.VACATION)


def test_urlaubskonto_ohne_uebertrag(db, default_tenant, holidays_clean):
    u = _user(db)
    _four_vacation_days(db, u)
    acct = calculation_service.get_vacation_account(db, u, 2026)
    check("urlaub-ohne-uebertrag", budget=acct["budget_days"], used=acct["used_days"], rest=acct["remaining_days"])


def test_urlaubskonto_mit_uebertrag_diagramm(db, default_tenant, holidays_clean):
    u = _user(db)
    db.add(YearCarryover(user_id=u.id, tenant_id=DEFAULT_TENANT_ID, year=2026, overtime_hours=0,
                         vacation_days=2, source="manual")); db.commit()
    _four_vacation_days(db, u)
    acct = calculation_service.get_vacation_account(db, u, 2026)
    check("urlaub-mit-uebertrag", entitlement=acct["entitlement_days"], carryover=2, budget=acct["budget_days"],
          used=acct["used_days"], rest=acct["remaining_days"])


def test_urlaub_anspruch_nach_arbeitstagen(db, default_tenant):
    """Der Vorschlag beim Anlegen (User.suggested_vacation_days, 30 × Arbeitstage ÷ 5) ist überschreibbar;
    das Konto rechnet danach mit dem eingetragenen Anspruch."""
    u = _user(db, weekly=24.0, days=3, vacation=0)
    u.vacation_days = u.suggested_vacation_days
    db.commit()
    acct = calculation_service.get_vacation_account(db, u, 2026)
    check("urlaub-anspruch-3-tage", entitlement=u.suggested_vacation_days, budget=acct["budget_days"])


def test_urlaub_halbtags_sondertag(db, default_tenant, holidays_clean):
    u = _user(db)
    set_setting(db, "special_day_dec24_mode", "half_day")
    a = _absence(db, u, date(2025, 12, 24), AbsenceType.VACATION)
    check("urlaub-halber-feiertag", used=calculation_service.get_vacation_account(db, u, 2025)["used_days"],
          report=calculation_service.absence_days(db, u, [a]))


def test_urlaub_anteilig_bei_eintritt(db, default_tenant, holidays_clean):
    u = _user(db, first_work_day=date(2026, 4, 15))
    acct = calculation_service.get_vacation_account(db, u, 2026)
    check("urlaub-eintritt-15-04", budget=round(float(acct["budget_days"]), 1))


def test_urlaub_anspruch_wechsel_im_jahr(db, default_tenant, holidays_clean):
    """Anspruch je Vertragsabschnitt (Migration 075): 24 Tage bis Oktober, 30 Tage ab 01.11."""
    u = _user(db, vacation=24, first_work_day=date(2020, 1, 1))
    add_row(db, u, date(2020, 1, 1), weekly_hours=40, vacation_days=24)
    add_row(db, u, date(2026, 11, 1), weekly_hours=40, vacation_days=30)
    check("urlaub-anspruch-wechsel", entitlement=calculation_service.get_vacation_account(db, u, 2026)["entitlement_days"])


def test_urlaub_frist(db, default_tenant):
    """Einstellung der Praxis „31.03.“ (#627; ohne Einstellung gibt es keine Frist)."""
    u = _user(db)
    check("urlaub-frist", deadline=f"{calculation_service.vacation_carryover_deadline(u, 2026, (3, 31)):%d.%m.%Y}")


def test_urlaub_teilzeit_woche_kostet_drei_tage(db, api):
    """Teilzeit Mo–Mi (Tagesplan): eine ganze Urlaubswoche über die Buchungsroute kostet 3 Tage."""
    u = _user(db, weekly=24.0, days=3, use_daily_schedule=True,
              hours_monday=8.0, hours_tuesday=8.0, hours_wednesday=8.0, hours_thursday=0.0, hours_friday=0.0)
    _book(api, u, "vacation", date(2026, 6, 1), date(2026, 6, 5))
    db.expire_all()
    check("urlaub-teilzeit-woche", days=calculation_service.get_vacation_account(db, u, 2026)["used_days"])


# ---------------------------------------------------------------------------
# 8. Betriebsferien (BERECHNUNGEN 9.4, #314) über die API
# ---------------------------------------------------------------------------

CMON, CFRI = date(2025, 3, 10), date(2025, 3, 14)   # Mo–Fr, keine Feiertage
_DE = {AbsenceType.VACATION: "Urlaub", AbsenceType.OVERTIME: "Überstundenausgleich"}


def _closure_app():
    from app.routers import company_closures
    from app.core.limiter import limiter
    app = FastAPI()
    limiter.enabled = False
    app.include_router(company_closures.router)
    return app


@pytest.fixture
def closure_client(db, default_tenant, holidays_clean):
    app = _closure_app()
    admin = _user(db, "admin1", role=UserRole.ADMIN, vacation=0)
    def override_db():
        yield db
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[require_admin] = lambda: admin
    yield TestClient(app)
    app.dependency_overrides.clear()


def _closure(client):
    r = client.post("/api/company-closures/", json={"name": "BF", "start_date": CMON.isoformat(),
                                                    "end_date": CFRI.isoformat(), "counts_as_vacation": True})
    assert r.status_code == 201, r.text
    return uuid.UUID(r.json()["id"])


def _types(db, user, cid):
    return [a.type for a in db.query(Absence).filter(Absence.user_id == user.id, Absence.closure_id == cid)
            .order_by(Absence.date).all()]


def _closure_rows(db, user, cid):
    return db.query(Absence).filter(Absence.user_id == user.id, Absence.closure_id == cid).order_by(Absence.date).all()


def _walk_budget(db, user, year, rows, labels, prefix):
    """Budget vorher/nachher je Schließtag aus der App: Budget aus ``get_vacation_account`` minus
    Verbrauch der Urlaubs-Schließtage bis zu diesem Tag (``absence_days``, Regel von ``used_days``)."""
    budget = Decimal(str(calculation_service.get_vacation_account(db, user, year)["budget_days"]))
    vac = [a for a in rows if a.type == AbsenceType.VACATION]
    for label, a in zip(labels, rows):
        before = budget - calculation_service.absence_days(db, user, [x for x in vac if x.date < a.date])
        after = budget - calculation_service.absence_days(db, user, [x for x in vac if x.date <= a.date])
        check(f"{prefix}-{label}", rest_before=before, buchung=_DE[a.type], rest_after=after)
    # Endstand = Urlaubskonto der App (keine anderen Urlaubstage im Jahr).
    assert budget - calculation_service.absence_days(db, user, vac) == \
        Decimal(str(calculation_service.get_vacation_account(db, user, year)["remaining_days"]))


def test_betriebsferien_split_mit_einstellung(db, closure_client):
    emp = _user(db, "emp", vacation=3)
    db.add(SystemSetting(key="closure_overtime_after_vacation", tenant_id=DEFAULT_TENANT_ID, value="true")); db.commit()
    cid = _closure(closure_client)
    _walk_budget(db, emp, 2025, _closure_rows(db, emp, cid), ("mo", "di", "mi", "do", "fr"), "betriebsferien")
    soll = calculation_service.get_range_target(db, emp, CMON, CFRI)
    ist = calculation_service.get_range_actual(db, emp, CMON, CFRI)
    check("betriebsferien-konto", konto=ist - soll)
    assert calculation_service.get_vacation_account(db, emp, 2025)["remaining_days"] == 0


def test_betriebsferien_ohne_einstellung_minus_urlaub(db, closure_client):
    emp = _user(db, "emp2", vacation=3)
    cid = _closure(closure_client)
    assert _types(db, emp, cid) == [AbsenceType.VACATION] * 5
    acct = calculation_service.get_vacation_account(db, emp, 2025)
    check("betriebsferien-aus", vacation_days=acct["used_days"], rest=acct["remaining_days"])


# ---------------------------------------------------------------------------
# 9. Sondertage und verkürzte Tage (BERECHNUNGEN 12.2); 24.12.2025 = Mittwoch
# ---------------------------------------------------------------------------

DEC24 = date(2025, 12, 24)


@pytest.mark.parametrize("case_id, mode, extra", [
    ("sondertag-arbeitstag", "working_day", {}),
    ("sondertag-halb", "half_day", {}),
    ("sondertag-frei", "free", {"special_day_dec24_counts_as_vacation": "true"}),
    ("sondertag-verkuerzt", "max_hours", {"special_day_dec24_max_hours": "4"}),
])
def test_sondertag_modi(db, default_tenant, holidays_clean, case_id, mode, extra):
    u = _user(db)
    set_setting(db, "special_day_dec24_mode", mode)
    for k, v in extra.items():
        set_setting(db, k, v)
    soll = calculation_service.get_range_target(db, u, DEC24, DEC24)
    if mode == "free":
        # frei: kein Urlaubstag nötig — mit „Zählt als Urlaub" bucht das Konto 1 Tag automatisch.
        cost = calculation_service.get_vacation_account(db, u, 2025)["used_days"]
    else:
        a = _absence(db, u, DEC24, AbsenceType.VACATION)
        cost = calculation_service.get_vacation_account(db, u, 2025)["used_days"]
        assert calculation_service.absence_days(db, u, [a]) == cost
    check(case_id, soll=soll, vacation_cost=cost)


def test_sondertag_frei_ohne_urlaubswertung(db, default_tenant, holidays_clean):
    u = _user(db)
    set_setting(db, "special_day_dec24_mode", "free")
    set_setting(db, "special_day_dec24_counts_as_vacation", "false")
    check("sondertag-frei-ohne-urlaub", soll=calculation_service.get_range_target(db, u, DEC24, DEC24),
          vacation_cost=calculation_service.get_vacation_account(db, u, 2025)["used_days"])


def test_sondertag_krank_am_verkuerzten_tag(db, default_tenant, holidays_clean):
    u = _user(db)
    set_setting(db, "special_day_dec24_mode", "max_hours")
    set_setting(db, "special_day_dec24_max_hours", "4")
    _absence(db, u, DEC24, AbsenceType.SICK)
    soll = calculation_service.get_range_target(db, u, DEC24, DEC24)
    ist = calculation_service.get_range_actual(db, u, DEC24, DEC24)
    check("sondertag-krank-verkuerzt", soll=soll, ist=ist, saldo=ist - soll)


def test_sondertag_verkuerzt_bei_kleinem_soll(db, default_tenant, holidays_clean):
    u = _user(db, weekly=15.0, days=5)  # 3 h pro Tag
    set_setting(db, "special_day_dec24_mode", "max_hours")
    set_setting(db, "special_day_dec24_max_hours", "4")
    soll = calculation_service.get_range_target(db, u, DEC24, DEC24)
    # Urlaub kostet am verkürzten Tag 0,5 Tage für alle, auch wenn das Soll nicht sinkt.
    _absence(db, u, DEC24, AbsenceType.VACATION, hours=3.0)
    cost = calculation_service.get_vacation_account(db, u, 2025)["used_days"]
    check("sondertag-verkuerzt-3h", soll=soll, vacation_cost=cost)


# ---------------------------------------------------------------------------
# 10. Minijob / MiLoG (BERECHNUNGEN 10)
# ---------------------------------------------------------------------------

def test_minijob_50_prozent(db, default_tenant, holidays_clean):
    u = _user(db, weekly=10.0, days=5, milog_working_time_account=True)
    agreed = milog_service.agreed_monthly_hours(db, u, date(2026, 3, 1))
    chk = milog_service.milog_50_check(db, u, 2026, 3, monthly_actual=Decimal("66"))
    assert chk is not None  # Warnung MILOG_ACCOUNT_50
    check("minijob-50", agreed=agreed, cap=chk["cap"], account=chk["account_hours"], warning="ja")
    below = milog_service.milog_50_check(db, u, 2026, 3, monthly_actual=Decimal("60"))
    assert below is None


def test_minijob_festes_monats_soll_bei_eintritt(db, default_tenant, holidays_clean):
    """Festes Monats-Soll (#377 2b): bei Eintritt im Monat anteilig nach Kalendertagen."""
    u = _user(db, weekly=10.0, days=5, milog_working_time_account=True, agreed_monthly_hours=40,
              use_fixed_monthly_target=True, first_work_day=date(2026, 4, 16))
    check("minijob-fix-eintritt", soll=calculation_service.get_monthly_target(db, u, 2026, 4))


def test_minijob_mindestlohn():
    check("minijob-mindestlohn-2026", wage=minimum_wage_for(date(2026, 1, 1)))
    check("minijob-mindestlohn-2027", wage=minimum_wage_for(date(2027, 1, 1)))


# ---------------------------------------------------------------------------
# 11. Jahresabschluss (BERECHNUNGEN 11)
# ---------------------------------------------------------------------------

def test_jahresabschluss(db, default_tenant, holidays_clean):
    u = _user(db)
    for d in (date(2025, 12, 25), date(2025, 12, 26)):
        db.add(PublicHoliday(date=d, name="Feiertag", year=2025, tenant_id=DEFAULT_TENANT_ID))
    db.commit()
    invalidate_holiday_cache()
    dec = _weekdays(2025, 12)
    vac = dec[:4]
    for d in vac:
        _absence(db, u, d, AbsenceType.VACATION)
    working = [d for d in dec if d not in vac and d not in (date(2025, 12, 25), date(2025, 12, 26))]
    assert len(working) == 17
    entries = [_entry(db, u, d, time(8), time(17) if i == 0 else time(16)) for i, d in enumerate(working)]
    calculation_service.create_year_closing(db, 2025, [u], changed_by=u.id)
    co = db.query(YearCarryover).filter(YearCarryover.user_id == u.id, YearCarryover.year == 2026).one()
    # Danach ändert sich das Jahr (+1 h an einem Tag); der Übertrag bleibt eingefroren …
    entries[1].end_time = time(17); db.commit()
    db.refresh(co)
    frozen = float(co.overtime_hours)
    check("abschluss-erster-lauf", overtime=frozen, vacation=float(co.vacation_days))
    # … bis der Jahresabschluss erneut läuft und ihn überschreibt.
    calculation_service.create_year_closing(db, 2025, [u], changed_by=u.id)
    rows = db.query(YearCarryover).filter(YearCarryover.user_id == u.id, YearCarryover.year == 2026).all()
    assert len(rows) == 1
    db.refresh(rows[0])
    check("abschluss-zweiter-lauf", overtime=float(rows[0].overtime_hours), vacation=float(rows[0].vacation_days))


# ---------------------------------------------------------------------------
# 1.29: Wechsel alle N Wochen (BERECHNUNGEN 3.3a, #613)
# Woche 1 Mo–Fr je 6 h, Woche 2 Mo–Do je 9 h; Stichtag Montag 08.06.2026
# ---------------------------------------------------------------------------

@pytest.fixture
def api(db, default_tenant, test_admin, holidays_clean, monkeypatch):
    """Admin-Client gegen die echten Routen (Abwesenheiten, Zeiteinträge), Uhr fest auf
    03.12.2026 20:00 — die Beispieltage liegen davor."""
    import app.routers.time_entries as te
    from tests.test_endpoints import test_app
    from tests.wh_change_helpers import admin_client, freeze
    from app.services.timezone_service import LOCAL_TZ
    from datetime import datetime
    today = date(2026, 12, 3)
    freeze(monkeypatch, today, time(20))
    monkeypatch.setattr(te, "_today_local", lambda: today)
    monkeypatch.setattr(te, "_now_local", lambda: datetime.combine(today, time(20), tzinfo=LOCAL_TZ))
    yield admin_client(db, test_admin)
    test_app.dependency_overrides.clear()


def _book(api, user, typ, start, end=None, **extra):
    """Abwesenheit über ``POST /api/absences/`` buchen (Stunden setzt die App selbst)."""
    body = {"user_id": str(user.id), "date": start.isoformat(), "type": typ, "hours": 8, **extra}
    if end is not None:
        body["end_date"] = end.isoformat()
    r = api.post("/api/absences/", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _used_days(db, user, year, dates):
    """Urlaubsverbrauch der gebuchten Tage laut App (``absence_days`` = Regel von ``used_days``)."""
    db.expire_all()
    rows = db.query(Absence).filter(Absence.user_id == user.id, Absence.type == AbsenceType.VACATION,
                                    Absence.date.in_(dates)).all()
    return calculation_service.absence_days(db, user, rows)


ROT_ANCHOR = date(2026, 6, 8)
ROT_WEEKS = [[6, 6, 6, 6, 6], [9, 9, 9, 9, 0]]


def _rotation_user(db, name="hb"):
    from tests.rotation_fixtures import rotation_row
    u = _user(db, name, weekly=40.0, days=5)
    rotation_row(db, u, date(2026, 1, 1), ROT_WEEKS, anchor=ROT_ANCHOR)
    db.expire_all()
    return u


def test_wechsel_mittel_aus_dem_dialog():
    """Das Mittel setzt das Eingabeschema (``derive_from_rotation``), wie beim Speichern im Dialog."""
    from app.schemas.working_hours_change import WorkingHoursChangeCreate
    body = WorkingHoursChangeCreate(effective_from=ROT_ANCHOR, vacation_days=27,
                                    rotation={"anchor": ROT_ANCHOR.isoformat(),
                                              "weeks": [{"hours": w} for w in ROT_WEEKS]})
    check("wechsel-mittel", mittel=body.weekly_hours)


def test_wechsel_krank_und_urlaub(db, api):
    """Krank und Urlaub über die Buchungsroute; die App setzt die Stunden je Zykluswoche."""
    u = _rotation_user(db)
    wed2 = ROT_ANCHOR + timedelta(days=9)
    [row] = _book(api, u, "sick", wed2)
    assert row["hours"] == 9.0  # gebucht = Tagessoll der Woche 2
    db.expire_all()
    check("wechsel-krank", gutschrift=calculation_service.get_range_actual(db, u, wed2, wed2))
    u = _rotation_user(db, "hburlaub")  # eigene Person: der Krank-Tag liegt in Woche 2
    week1 = [ROT_ANCHOR + timedelta(days=i) for i in range(5)]
    week2 = [ROT_ANCHOR + timedelta(days=7 + i) for i in range(5)]
    _book(api, u, "vacation", week1[0], week1[-1])
    _book(api, u, "vacation", week2[0], week2[-1])
    check("wechsel-urlaub-woche1", days=_used_days(db, u, 2026, week1))
    check("wechsel-urlaub-woche2", days=_used_days(db, u, 2026, week2))
    assert calculation_service.get_vacation_account(db, u, 2026)["used_days"] == 9


def test_wechsel_zykluswoche(db, default_tenant, holidays_clean):
    u = _rotation_user(db)
    later = ROT_ANCHOR + timedelta(weeks=3)
    earlier = ROT_ANCHOR - timedelta(weeks=1)
    check("wechsel-drei-wochen-spaeter", woche=f"Woche {_schedule(db, u, later).rotation.week + 1}")
    check("wechsel-eine-woche-vorher", woche=f"Woche {_schedule(db, u, earlier).rotation.week + 1}")


def test_wechsel_saldo_nach_plan(db, default_tenant, holidays_clean):
    u = _rotation_user(db)
    for i in range(5):
        _entry(db, u, ROT_ANCHOR + timedelta(days=i), time(8), time(14))
    for i in range(4):
        _entry(db, u, ROT_ANCHOR + timedelta(days=7 + i), time(8), time(17, 30), pause=30)
    end = ROT_ANCHOR + timedelta(days=13)
    soll = calculation_service.get_range_target(db, u, ROT_ANCHOR, end)
    ist = calculation_service.get_range_actual(db, u, ROT_ANCHOR, end)
    assert soll == Decimal("66")
    check("wechsel-saldo", saldo=ist - soll)


# ---------------------------------------------------------------------------
# 1.29: § 4 ArbZG am Tag (Satz 1 + Satz 3) und Automatikpause im XLS-Import
# ---------------------------------------------------------------------------

def _pause_verdict(entries):
    from app.services import break_validation_service as bvs
    blocks = [bvs.break_block_for_new(s, e, p, []) for s, e, p in entries]
    error = bvs.day_break_error(blocks)
    if error is None:
        return "in Ordnung"
    return "Pause fehlt (6 h am Stück)" if "Satz 3" in error else "Pause fehlt (Tagespause)"


@pytest.mark.parametrize("case_id, entries", [
    ("pause-sieben-stunden-am-stueck", [(time(7), time(14), 0), (time(14, 30), time(15), 0)]),
    ("pause-sechs-stunden-am-stueck", [(time(7), time(13), 0), (time(13, 30), time(15), 0)]),
    ("pause-im-eintrag", [(time(7), time(14), 30)]),
    ("pause-abstand-unter-15", [(time(8), time(12), 0), (time(12, 10), time(15), 0)]),
])
def test_pause_am_tag(case_id, entries):
    check(case_id, ergebnis=_pause_verdict(entries))


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


@pytest.mark.parametrize("case_id, rows", [
    ("xls-pause-6-00", [(time(8), time(14))]),
    ("xls-pause-6-10", [(time(8), time(14, 10))]),
    ("xls-pause-6-20", [(time(8), time(14, 20))]),
    ("xls-pause-9-15", [(time(8), time(17, 15))]),
    ("xls-pause-9-40", [(time(8), time(17, 40))]),
    ("xls-pause-10-00", [(time(8), time(18))]),
    ("xls-pause-zwei-zeilen", [(time(6, 30), time(12, 45)), (time(13, 15), time(16))]),
])
def test_xls_automatikpause(case_id, rows):
    from app.services import xls_import_service
    breaks = xls_import_service._day_break_minutes([(s, e, []) for s, e in rows])
    if len(rows) == 1:
        pause = "keine" if breaks[0] == 0 else f"{breaks[0]} min"
    else:
        assert breaks[1:] == [0] * (len(rows) - 1)
        pause = f"{breaks[0]} min in der ersten Zeile"
    net = sum(_minutes(e) - _minutes(s) for s, e in rows) - sum(breaks)
    check(case_id, pause=pause, angerechnet=net / 60)


# ---------------------------------------------------------------------------
# 1.29: Beginn des Überstundenkontos (BERECHNUNGEN 7.2, 12.3)
# Eintritt 01.09.2026, erste Zeiteinträge im Oktober (jeder Werktag 8 h)
# ---------------------------------------------------------------------------

@pytest.fixture
def eintritt_september(db, default_tenant, holidays_clean, monkeypatch):
    from tests.wh_change_helpers import freeze
    freeze(monkeypatch, date(2026, 10, 31), time(12))
    u = _user(db, first_work_day=date(2026, 9, 1))
    for d in _weekdays(2026, 10):
        _entry(db, u, d, time(8), time(16, 30), pause=30)
    assert len(_weekdays(2026, 9)) == 22
    return u


def test_kontobeginn_ohne_uebertrag(db, eintritt_september):
    u = eintritt_september
    check("konto-september", saldo=calculation_service.get_monthly_balance(db, u, 2026, 9))
    check("konto-ohne-uebertrag", konto=calculation_service.get_overtime_account(db, u, 2026, 10))
    ytd = calculation_service.get_ytd_summary(db, u, 2026)
    check("konto-jtd", jtd=ytd["overtime"])


def test_kontobeginn_mit_uebertrag(db, eintritt_september):
    u = eintritt_september
    db.add(YearCarryover(user_id=u.id, tenant_id=DEFAULT_TENANT_ID, year=2026, overtime_hours=10,
                         vacation_days=0, source="manual")); db.commit()
    check("konto-mit-uebertrag", konto=calculation_service.get_overtime_account(db, u, 2026, 10))


# ---------------------------------------------------------------------------
# 1.29: Abwesenheit und Arbeit am selben Tag (Misch-Tag, F1; BERECHNUNGEN 4.2)
# ---------------------------------------------------------------------------

def _misch_numbers(db, u, d):
    db.expire_all()
    sick = db.query(Absence).filter(Absence.user_id == u.id, Absence.date == d).one()
    soll = calculation_service.get_range_target(db, u, d, d)
    ist = calculation_service.get_range_actual(db, u, d, d)
    return Decimal(str(sick.hours)), ist - soll


def test_misch_tag_folgt_dem_eintrag(db, api):
    """Wie im Monatsjournal: Krank mit ``keep_time_entries`` neben dem Eintrag buchen, dann Ende über
    die Verwaltungsroute korrigieren und den Eintrag löschen — die Gutschrift folgt jedes Mal
    (Schreibwege einzeln: ``test_mixed_day_reclamp.py``)."""
    u = _user(db)
    d = MON
    e = _entry(db, u, d, time(8), time(14))
    _book(api, u, "sick", d, keep_time_entries=True)
    gut, saldo = _misch_numbers(db, u, d)
    check("misch-krank-nach-arbeit", gutschrift=gut, saldo=saldo)
    r = api.put(f"/api/admin/time-entries/{e.id}", json={
        "date": d.isoformat(), "start_time": "08:00", "end_time": "09:00", "break_minutes": 0,
        "change_reason": "Ende korrigiert"})
    assert r.status_code == 200, r.text
    gut, saldo = _misch_numbers(db, u, d)
    check("misch-ende-korrigiert", gutschrift=gut, saldo=saldo)
    r = api.delete(f"/api/admin/time-entries/{e.id}")
    assert r.status_code == 204, r.text
    gut, saldo = _misch_numbers(db, u, d)
    check("misch-eintrag-geloescht", gutschrift=gut, saldo=saldo)


def test_misch_tag_mehr_als_tagessoll(db, api):
    u = _user(db)
    d = MON
    _entry(db, u, d, time(8), time(17), pause=30)
    _book(api, u, "sick", d, keep_time_entries=True)
    gut, saldo = _misch_numbers(db, u, d)
    check("misch-mehr-als-soll", gutschrift=gut, saldo=saldo)


# ---------------------------------------------------------------------------
# 1.29: Ein-/Austrittsjahr, Mindesturlaub (nur Hinweis), „Urlaub ergänzen“ (BERECHNUNGEN 8.1.1)
# ---------------------------------------------------------------------------

def test_mindesturlaub_eintritt_juni(db, default_tenant, holidays_clean):
    from app.models.vacation_supplement import VacationSupplement
    u = _user(db, first_work_day=date(2026, 6, 1))
    check("mindest-eintritt-06", anspruch=calculation_service.vacation_entitlement_days(db, u, 2026))
    check("mindest-gesetz-06", gesetz=calculation_service.statutory_vacation_minimum(db, u, 2026).days)
    short = calculation_service.statutory_vacation_shortfall(db, u, 2026)
    assert short is not None and short["missing_days"] == 2.5
    db.add(VacationSupplement(tenant_id=DEFAULT_TENANT_ID, user_id=u.id, year=2026, days=Decimal("2.5")))
    db.commit()
    check("mindest-ergaenzt-06", anspruch=calculation_service.vacation_entitlement_days(db, u, 2026))
    assert calculation_service.statutory_vacation_shortfall(db, u, 2026) is None
    # Die Ergänzung gilt nur für dieses Jahr.
    assert calculation_service.vacation_entitlement_days(db, u, 2027) == Decimal("30")


def test_mindesturlaub_eintritt_september(db, default_tenant, holidays_clean):
    u = _user(db, first_work_day=date(2026, 9, 1))
    check("mindest-eintritt-09", anspruch=calculation_service.vacation_entitlement_days(db, u, 2026))
    check("mindest-gesetz-09", gesetz=calculation_service.statutory_vacation_minimum(db, u, 2026).days)
    assert calculation_service.statutory_vacation_shortfall(db, u, 2026) is None  # kein Hinweis


def test_mindesturlaub_austritt_august(db, default_tenant, holidays_clean):
    u = _user(db, vacation=24, first_work_day=date(2020, 1, 1), last_work_day=date(2026, 8, 31))
    check("mindest-austritt-08", anspruch=calculation_service.vacation_entitlement_days(db, u, 2026))
    check("mindest-gesetz-austritt", gesetz=calculation_service.statutory_vacation_minimum(db, u, 2026).days)
    assert calculation_service.statutory_vacation_shortfall(db, u, 2026)["missing_days"] == 4


# ---------------------------------------------------------------------------
# 1.29: Feiertage (Nachtrag für Jahre mit Daten; Feiertag im Urlaub; BERECHNUNGEN 11, 8.2)
# ---------------------------------------------------------------------------

def test_feiertage_nachtrag_dezember(db, default_tenant, holidays_clean, monkeypatch):
    from app.services import holiday_service
    from tests.wh_change_helpers import freeze
    freeze(monkeypatch, date(2026, 1, 12))
    u = _user(db, first_work_day=date(2025, 12, 1))
    _entry(db, u, date(2025, 12, 1), time(8), time(16, 30), pause=30)
    check("feiertage-ohne", soll=calculation_service.get_monthly_target(db, u, 2025, 12))
    res = holiday_service.sync_current_and_next_year(db, state="Hessen", tenant_id=DEFAULT_TENANT_ID)
    db.commit()
    invalidate_holiday_cache()
    assert 2025 in res["filled_years"]
    db.expire_all()
    u = db.query(User).filter(User.id == u.id).one()
    check("feiertage-nachgetragen", soll=calculation_service.get_monthly_target(db, u, 2025, 12))


def test_feiertag_im_urlaub(db, default_tenant, holidays_clean):
    u = _user(db)
    week = [date(2026, 6, 8) + timedelta(days=i) for i in range(5)]
    for d in week:
        _absence(db, u, d, AbsenceType.VACATION)
    db.add(PublicHoliday(date=week[2], name="Stadtfest", year=2026, tenant_id=DEFAULT_TENANT_ID,
                         is_custom=True, source="admin")); db.commit()
    invalidate_holiday_cache()
    check("feiertag-im-urlaub", days=calculation_service.get_vacation_account(db, u, 2026)["used_days"])


def test_krank_am_feiertag(db, default_tenant, holidays_clean):
    u = _user(db)
    d = date(2026, 6, 10)
    db.add(PublicHoliday(date=d, name="Feiertag", year=2026, tenant_id=DEFAULT_TENANT_ID)); db.commit()
    invalidate_holiday_cache()
    _absence(db, u, d, AbsenceType.SICK)
    soll = calculation_service.get_range_target(db, u, d, d)
    ist = calculation_service.get_range_actual(db, u, d, d)
    assert soll == 0 and ist == 0
    check("feiertag-krank", saldo=ist - soll)


# ---------------------------------------------------------------------------
# 1.29: 24.12. nachträglich „Frei, als Urlaub gewertet“ (BERECHNUNGEN 8.2)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("case_id, half, counts", [
    ("sondertag-umgestellt-ganz", False, "true"),
    ("sondertag-umgestellt-halb", True, "true"),
    ("sondertag-umgestellt-freistellung", False, "false"),
])
def test_sondertag_nachtraeglich_frei(db, default_tenant, holidays_clean, case_id, half, counts):
    u = _user(db)
    a = Absence(user_id=u.id, tenant_id=DEFAULT_TENANT_ID, date=DEC24, type=AbsenceType.VACATION,
                hours=4.0 if half else 8.0, half_day=half)
    db.add(a); db.commit()
    set_setting(db, "special_day_dec24_mode", "free")
    set_setting(db, "special_day_dec24_counts_as_vacation", counts)
    check(case_id, kosten=calculation_service.get_vacation_account(db, u, 2025)["used_days"])


# ---------------------------------------------------------------------------
# 1.29: Betriebsferien — Rest ≥ Tageskosten (halber Feiertag), BERECHNUNGEN 9.4
# ---------------------------------------------------------------------------

def test_betriebsferien_halber_feiertag(db, closure_client):
    emp = _user(db, "emp3", vacation=1)
    db.add(YearCarryover(user_id=emp.id, tenant_id=DEFAULT_TENANT_ID, year=2026, overtime_hours=0,
                         vacation_days=Decimal("0.5"), source="manual"))
    db.add(SystemSetting(key="closure_overtime_after_vacation", tenant_id=DEFAULT_TENANT_ID, value="true"))
    db.commit()
    set_setting(db, "special_day_dec24_mode", "half_day")
    r = closure_client.post("/api/company-closures/", json={
        "name": "Winter", "start_date": "2026-12-21", "end_date": "2026-12-24", "counts_as_vacation": True})
    assert r.status_code == 201, r.text
    rows = _closure_rows(db, emp, uuid.UUID(r.json()["id"]))
    assert [a.date.day for a in rows] == [21, 22, 23, 24]
    _walk_budget(db, emp, 2026, rows, ("mo", "di", "mi", "do"), "betriebsferien-halb")
    assert calculation_service.get_vacation_account(db, emp, 2026)["remaining_days"] == 0


# ---------------------------------------------------------------------------
# 1.29: Arbeitszeit-Änderung nach eingetragenen Betriebsferien (R-RF-01, BERECHNUNGEN 9.1)
# ---------------------------------------------------------------------------

RF_PW = "Kiefernzapfen-73Q-w"


def _rf_plan(fri: float) -> dict:
    return dict(weekly_hours=32 + fri, use_daily_schedule=True, work_days_per_week=5 if fri else 4,
                hours_monday=8, hours_tuesday=8, hours_wednesday=8, hours_thursday=8, hours_friday=fri)


def test_betriebsferien_nach_arbeitszeit_aenderung(db, default_tenant, test_admin, monkeypatch):
    from tests.test_endpoints import test_app
    from tests.wh_change_helpers import admin_client, freeze
    freeze(monkeypatch, date(2027, 3, 1), time(9))
    c = admin_client(db, test_admin)
    try:
        r = c.post("/api/admin/users", json=dict(
            username="rfteil", first_name="Petra", last_name="Schulz", vacation_days=30, password=RF_PW,
            role="employee", first_work_day="2027-01-01", **_rf_plan(0)))
        assert r.status_code in (200, 201), r.text
        uid = uuid.UUID(r.json()["user"]["id"])
        r = c.post("/api/company-closures/", json={"name": "Osterpause", "start_date": "2027-04-12",
                                                   "end_date": "2027-04-16", "counts_as_vacation": True})
        assert r.status_code == 201, r.text

        def used():
            db.expire_all()
            return calculation_service.get_vacation_account(db, db.get(User, uid), 2027)["used_days"]

        check("betriebsferien-vor-aenderung", tage=used())
        r = c.post(f"/api/admin/users/{uid}/working-hours-changes",
                   json=dict(effective_from="2027-04-01", vacation_days=30, **_rf_plan(8)))
        assert r.status_code in (200, 201), r.text
        assert "Betriebsferien an Tagen mit neuem Soll nachgebucht: 1 Schließtag" in (r.json().get("warning") or "")
        check("betriebsferien-nach-aenderung", tage=used())
    finally:
        test_app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 1.29: festes Monats-Soll, Wochenwerte (BERECHNUNGEN 10.5); Februar 2027 = 4 volle Wochen
# ---------------------------------------------------------------------------

def test_festes_monats_soll_wochen(db, default_tenant, holidays_clean):
    u = _user(db, weekly=9.0, days=3, use_daily_schedule=True, hours_monday=3.0, hours_tuesday=0.0,
              hours_wednesday=3.0, hours_thursday=0.0, hours_friday=3.0, milog_working_time_account=True,
              agreed_monthly_hours=40, use_fixed_monthly_target=True)
    for day in (1, 3, 5):
        _absence(db, u, date(2027, 2, day), AbsenceType.OTHER, hours=3.0)
    weeks = calculation_service.get_week_summaries(db, u, [date(2027, 2, 1) + timedelta(weeks=k) for k in range(4)])
    for k, w in enumerate(weeks, start=1):
        check(f"fix-woche-{k}", soll=w.target)
    month = calculation_service.get_monthly_target(db, u, 2027, 2)
    assert sum(w.target for w in weeks) == month
    check("fix-monat", soll=month)


# ---------------------------------------------------------------------------
# 1.29: Mitarbeitende ohne Stundenzählung (BERECHNUNGEN 12.1)
# ---------------------------------------------------------------------------

def test_ohne_stundenzaehlung(db, default_tenant, holidays_clean):
    u = _user(db)
    u.track_hours = False; db.commit()
    for d in _weekdays(2026, 6):
        _entry(db, u, d, time(8), time(16, 30), pause=30)
    assert len(_weekdays(2026, 6)) == 22
    soll = calculation_service.get_monthly_target(db, u, 2026, 6)
    ist = calculation_service.get_monthly_actual(db, u, 2026, 6)
    check("ohne-soll", soll=soll)
    check("ohne-ist", ist=ist)
    check("ohne-saldo", saldo=ist - soll, konto=calculation_service.get_overtime_account(db, u, 2026, 6))
    for i in range(5):
        _absence(db, u, date(2026, 7, 6) + timedelta(days=i), AbsenceType.VACATION, hours=0.0)
    check("ohne-urlaub-woche", tage=calculation_service.get_vacation_account(db, u, 2026)["used_days"])


def test_ohne_stundenzaehlung_halber_feiertag(db, default_tenant, holidays_clean):
    u = _user(db)
    u.track_hours = False; db.commit()
    set_setting(db, "special_day_dec24_mode", "half_day")
    _absence(db, u, DEC24, AbsenceType.VACATION, hours=0.0)
    check("ohne-urlaub-24-12", tage=calculation_service.get_vacation_account(db, u, 2025)["used_days"])


# ---------------------------------------------------------------------------
# Wächter: jeder JSON-Fall wird irgendwo oben geprüft
# ---------------------------------------------------------------------------

def test_jeder_fall_hat_eine_nachrechnung():
    source = Path(__file__).read_text(encoding="utf-8")
    checked = set(re.findall(r'check\(\s*(?:f)?"([a-z0-9-{}_]+)"', source))
    # parametrisierte ids (case_id-Variablen) stehen in den Parametrisierungen:
    checked |= set(re.findall(r'\("([a-z0-9-]+)",', source))
    checked |= {f"betriebsferien-{t}" for t in ("mo", "di", "mi", "do", "fr")}
    checked |= {f"betriebsferien-halb-{t}" for t in ("mo", "di", "mi", "do")}
    checked |= {f"fix-woche-{k}" for k in range(1, 5)}
    checked |= set(_LABELS.values())
    case_ids = {c["id"] for c in DATA["cases"]}
    assert case_ids <= checked, f"ohne Nachrechnung: {sorted(case_ids - checked)}"
    assert len(case_ids) == len(DATA["cases"]), "doppelte ids im JSON"


def test_refcalc_copy_matches_handbook():
    """``tests/refcalc/rechenbeispiele.json`` ist eine Kopie für den Referenzrechner-Test im reinen
    Backend-Container (``test_reference_calc.py``). Nach jeder Änderung der Handbuch-Datei:
    ``cp frontend/src/handbuch/content/rechenbeispiele.json backend/tests/refcalc/``."""
    copy = Path(__file__).resolve().parent / "refcalc" / "rechenbeispiele.json"
    assert copy.read_bytes() == JSON_PATH.read_bytes(), (
        "Kopie veraltet: cp frontend/src/handbuch/content/rechenbeispiele.json backend/tests/refcalc/")
