"""R2-D-01 / R1-D-10: Warnung „Anspruch unter dem gesetzlichen Mindesturlaub“.

Entscheidung 2026-12-25: PraxisZeit WARNT nur (an die Verwaltung) und bietet
„Urlaub ergänzen“ an; Anspruch, Rest, Budget, Exporte und Jahresabschluss rechnen
unverändert. Die Prüffunktion ``statutory_vacation_minimum`` ist von Hand nach dem
Gesetz gerechnet (nicht aus dem Code abgeleitet):

- § 3 BUrlG: 24 Werktage = 4 Wochen × Arbeitstage je Woche (5-Tage-Woche 20).
- § 4: voller Anspruch erst NACH sechs Monaten Bestand. Eintritt 01.07. → Wartezeit
  endet 31.12. → im Eintrittsjahr kein Vollurlaub (BAG 17.11.2015, 9 AZR 179/15).
- § 5 Abs. 1: 1/12 je vollem Monat nur bei a) kein Vollurlaub im Eintrittsjahr,
  b) Ausscheiden vor erfüllter Wartezeit, c) danach bis einschließlich 30.06.
- § 5 Abs. 2: nur beim Teilurlaub Bruchteile ab 0,5 auf volle Tage.

Die Spalte „App“ ist der Anspruch, den PraxisZeit VOR dieser Änderung rechnete
(Gegenprüfung r2-G-B, ``logs/vacation_law.txt``) — er muss gleich bleiben.
"""
from datetime import date, time
from decimal import Decimal

import pytest

from app.models import User, UserRole, YearCarryover
from app.services import calculation_service as cs
from app.services import work_blocks_service
from tests.conftest import DEFAULT_TENANT_ID
from tests.wh_change_helpers import add_row, freeze


def _user(db, name, *, vacation_days, work_days=5, weekly_hours=None, first=None, last=None,
          track_hours=True, daily=None):
    u = User(
        username=name, email=f"{name}@example.invalid", password_hash="x", first_name="Petra",
        last_name="Schulz", role=UserRole.EMPLOYEE,
        weekly_hours=Decimal(str(weekly_hours if weekly_hours is not None else 8 * work_days)),
        work_days_per_week=work_days, vacation_days=Decimal(str(vacation_days)), track_hours=track_hours,
        is_active=True, tenant_id=DEFAULT_TENANT_ID, first_work_day=first, last_work_day=last,
    )
    if daily is not None:
        u.use_daily_schedule = True
        (u.hours_monday, u.hours_tuesday, u.hours_wednesday, u.hours_thursday,
         u.hours_friday) = [Decimal(str(h)) if h else None for h in daily]
        u.weekly_hours = sum((Decimal(str(h)) for h in daily if h), Decimal("0"))
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


D = date
# Name, Vertrag, Arbeitstage, Eintritt, Austritt, App-Anspruch (vorher = nachher),
# Gesetz, Grund (None = keine Warnung, weil App ≥ Gesetz).
CASES = [
    ("E 01.02. V20", 20, 5, D(2026, 2, 1), None, "18.3", "20.0", "full_entry"),
    ("E 15.04. V30", 30, 5, D(2026, 4, 15), None, "21.3", "20.0", None),
    ("E 01.06. V30", 30, 5, D(2026, 6, 1), None, "17.5", "20.0", "full_entry"),
    ("E 30.06. V30", 30, 5, D(2026, 6, 30), None, "15.1", "20.0", "full_entry"),   # Wartezeit 29.12.
    ("E 01.07. V30", 30, 5, D(2026, 7, 1), None, "15.0", "10.0", None),            # BAG: Teil 6/12
    ("E 01.07. V20", 20, 5, D(2026, 7, 1), None, "10.0", "10.0", None),
    ("E 02.07. V30", 30, 5, D(2026, 7, 2), None, "14.9", "8.3", None),             # 5/12 = 8,33
    ("E 01.09. V20", 20, 5, D(2026, 9, 1), None, "6.7", "7.0", "partial_entry"),   # 6,67 → 7
    ("E 15.09. V20", 20, 5, D(2026, 9, 15), None, "5.9", "5.0", None),             # 3/12
    ("A 30.06. V20", 20, 5, D(2020, 1, 1), D(2026, 6, 30), "10.0", "10.0", None),  # c) 6/12
    ("A 01.07. V20", 20, 5, D(2020, 1, 1), D(2026, 7, 1), "10.1", "20.0", "full_exit"),
    ("A 31.07. V30", 30, 5, D(2020, 1, 1), D(2026, 7, 31), "17.5", "20.0", "full_exit"),
    ("A 31.08. V20", 20, 5, D(2020, 1, 1), D(2026, 8, 31), "13.3", "20.0", "full_exit"),
    ("A 31.03. V30", 30, 5, D(2020, 1, 1), D(2026, 3, 31), "7.5", "5.0", None),    # c) 3/12
    ("E01.02./A31.08. V20", 20, 5, D(2026, 2, 1), D(2026, 8, 31), "11.7", "20.0", "full_entry_exit"),
    # Austritt vor Ablauf von sechs Monaten (Wartezeit 31.08.) → b) 5/12 = 8,33
    # R3-D-01: 8,3 eingetragen gegen 8,33 gesetzlich ist reine 0,1-Rundung → keine Warnung.
    ("E01.03./A31.07. V20", 20, 5, D(2026, 3, 1), D(2026, 7, 31), "8.3", "8.3", None),
    # Gleiches Muster: Austritt 28.02. (2/12 × 20 = 3,33) bzw. 31.05. (5/12 = 8,33).
    ("A 28.02. V20", 20, 5, D(2020, 1, 1), D(2026, 2, 28), "3.3", "3.3", None),
    ("A 31.05. V20", 20, 5, D(2020, 1, 1), D(2026, 5, 31), "8.3", "8.3", None),
    # Echte Lücke bleibt: Vertrag 18 Tage, Austritt nach erfüllter Wartezeit am 31.07. → 20.
    ("A 31.07. V18", 18, 5, D(2020, 1, 1), D(2026, 7, 31), "10.5", "20.0", "full_exit"),
    # Austritt genau am Wartezeitende: Vollurlaub entstünde erst am Folgetag → b) 6/12
    ("E01.02./A31.07. V20", 20, 5, D(2026, 2, 1), D(2026, 7, 31), "10.0", "10.0", None),
    ("E 01.03. TZ4 V16", 16, 4, D(2026, 3, 1), None, "13.3", "16.0", "full_entry"),
    ("E 01.03. TZ3 V18", 18, 3, D(2026, 3, 1), None, "15.0", "12.0", None),
    ("E 01.08. TZ3 V12", 12, 3, D(2026, 8, 1), None, "5.0", "5.0", None),          # a) 5/12 × 12
    ("Jahr V15", 15, 5, None, None, "15", "20.0", "full_year"),
    ("Jahr V30", 30, 5, None, None, "30", "20.0", None),
    ("E 01.10.2025 V20", 20, 5, D(2025, 10, 1), None, "20", "20.0", None),         # 2026 voll
]


@pytest.mark.parametrize("name,vac,days,first,last,app,law,reason", CASES, ids=[c[0] for c in CASES])
def test_grenzfaelle(db, default_tenant, name, vac, days, first, last, app, law, reason):
    u = _user(db, "c" + str(abs(hash(name)) % 10**8), vacation_days=vac, work_days=days, first=first, last=last)
    # Zahlen unverändert: Anspruch = Vertragsanteil wie vor R2-D-01.
    assert cs.vacation_entitlement_days(db, u, 2026) == Decimal(app)
    assert cs.contract_entitlement_days(db, u, 2026) == Decimal(app)
    assert cs.statutory_minimum_vacation_days(db, u, 2026) == Decimal(law)
    shortfall = cs.statutory_vacation_shortfall(db, u, 2026)
    if reason is None:
        assert shortfall is None
    else:
        assert shortfall["reason_code"] == reason
        assert shortfall["entered_days"] == float(app)
        assert shortfall["statutory_days"] == float(law)
        assert Decimal(str(shortfall["missing_days"])) == Decimal(law) - Decimal(app)


def test_hint_text_names_values_reason_and_limits(db, default_tenant):
    u = _user(db, "aus0831", vacation_days=20, first=D(2020, 1, 1), last=D(2026, 8, 31))
    text = cs.statutory_vacation_shortfall(db, u, 2026)["text"]
    assert "eingetragen 13,3 Tage" in text and "Mindesturlaub 20 Tage" in text
    assert "es fehlen 6,7 Tage" in text
    assert "Austritt nach dem 30.06. nach erfüllter Wartezeit: voller gesetzlicher Jahresurlaub" in text
    assert "Schwerbehinderung" in text and "Jugendliche" in text and "Tarifvertrag" in text
    assert "ohne Rechtsberatung" in text


def test_waiting_period_across_year_boundary(db, default_tenant):
    """Eintritt 01.10.2026: Wartezeit endet 31.03.2027 → 2026 Teil 3/12 = 5, 2027 voll."""
    u = _user(db, "okt", vacation_days=20, first=D(2026, 10, 1))
    assert cs.statutory_minimum_vacation_days(db, u, 2026) == Decimal("5.0")
    assert cs.statutory_minimum_vacation_days(db, u, 2027) == Decimal("20.0")
    assert cs.statutory_vacation_shortfall(db, u, 2026) is None  # App 5,0


def test_full_months_counted_from_entry_day(db, default_tenant):
    """Eintritt 31.08.: volle Monate enden 30.09., 30.10., 30.11., 30.12. → 4/12 × 20."""
    u = _user(db, "e3108", vacation_days=20, first=D(2026, 8, 31))
    assert cs.statutory_minimum_vacation_days(db, u, 2026) == Decimal("7.0")


def test_untracked_person_uses_contract_work_days(db, default_tenant):
    u = _user(db, "ohne", vacation_days=10, work_days=3, track_hours=False)
    assert cs.statutory_vacation_shortfall(db, u, 2026)["statutory_days"] == 12.0


def test_two_day_plan(db, default_tenant):
    """Tagesplan Mo + Mi: 4 × 2 = 8, Eintritt 01.04. (Wartezeit 30.09.) → voll 8."""
    u = _user(db, "mini", vacation_days=8, work_days=2, daily=[3, None, 3, None, None], first=D(2026, 4, 1))
    assert cs.statutory_minimum_vacation_days(db, u, 2026) == Decimal("8.0")
    assert cs.statutory_vacation_shortfall(db, u, 2026)["missing_days"] == 2.0  # App 6,0


@pytest.mark.parametrize("kw", [dict(weekly_hours=0), dict(daily=[None] * 5)])
def test_no_work_days_no_warning(db, default_tenant, kw):
    """0-Stunden-Vertrag / Elternzeit ohne Arbeitstag: keine Fehlwarnung."""
    u = _user(db, "null" + str(len(kw)), vacation_days=0, **kw)
    assert cs.statutory_vacation_minimum(db, u, 2026) is None
    assert cs.statutory_vacation_shortfall(db, u, 2026) is None


def test_year_outside_window(db, default_tenant):
    u = _user(db, "weg", vacation_days=10, first=D(2020, 1, 1), last=D(2025, 8, 31))
    assert cs.vacation_entitlement_days(db, u, 2026) == Decimal("0")
    assert cs.statutory_vacation_shortfall(db, u, 2026) is None


def test_contract_change_mid_year(db, default_tenant):
    """5 Tage/10 Urlaubstage, ab 01.07. 4 Tage/8: Vertragsanteil 9,0 (unverändert);
    Gesetz 4 × (5 × 181 + 4 × 184) ÷ 365 = 17,98 → 18,0 (Raster 0,1)."""
    u = _user(db, "wechsel", vacation_days=10, first=D(2020, 1, 1))
    add_row(db, u, D(2020, 1, 1), weekly_hours=40, vacation_days=Decimal("10"), track_hours=True)
    add_row(db, u, D(2026, 7, 1), day_hours=[8, 8, 8, 8, None], vacation_days=Decimal("8"), track_hours=True)
    assert cs.vacation_entitlement_days(db, u, 2026) == Decimal("9.0")
    assert cs.statutory_minimum_vacation_days(db, u, 2026) == Decimal("18.0")
    assert cs.statutory_vacation_shortfall(db, u, 2026)["missing_days"] == 9.0


def test_parental_leave_segment_lowers_the_minimum(db, default_tenant):
    """Ab 01.07. 0 Stunden (Elternzeit): nur die Hälfte mit Arbeitstagen zählt —
    4 × 5 × 181 ÷ 365 = 9,92 → 9,9 (R3-D-01: kaufmännisch); Vertrag 20 → keine Warnung."""
    u = _user(db, "eltern", vacation_days=20, first=D(2020, 1, 1))
    add_row(db, u, D(2020, 1, 1), weekly_hours=40, vacation_days=Decimal("20"), track_hours=True)
    add_row(db, u, D(2026, 7, 1), weekly_hours=0, vacation_days=Decimal("20"), track_hours=True)
    assert cs.statutory_minimum_vacation_days(db, u, 2026) == Decimal("9.9")
    assert cs.statutory_vacation_shortfall(db, u, 2026) is None


def _sched(**kw):
    base = dict(weekly_hours=Decimal("40"), use_daily_schedule=False, day_hours=(None,) * 5,
                work_days_per_week=5, blocks=None, block_pauses=None, vacation_days=Decimal("20"),
                track_hours=True, milog_working_time_account=False, agreed_monthly_hours=None,
                use_fixed_monthly_target=False, rotation=None)
    base.update(kw)
    return cs.Schedule(**base)


def test_statutory_work_days_per_week():
    assert cs.statutory_work_days_per_week(_sched()) == Decimal("5")
    assert cs.statutory_work_days_per_week(_sched(weekly_hours=Decimal("0"))) == Decimal("0")
    assert cs.statutory_work_days_per_week(_sched(track_hours=False, work_days_per_week=3)) == Decimal("3")
    daily = _sched(use_daily_schedule=True, day_hours=(Decimal("4"), None, Decimal("4"), Decimal("0"), None),
                   work_days_per_week=2)
    assert cs.statutory_work_days_per_week(daily) == Decimal("2")
    W = work_blocks_service.RotationWeek
    rot = work_blocks_service.Rotation(anchor=D(2026, 1, 5), weeks=(
        W(day_hours=(Decimal("8"),) * 5, blocks=None, pauses=None),
        W(day_hours=(Decimal("8"),) * 4 + (Decimal("0"),), blocks=None, pauses=None),
    ))
    rotating = _sched(rotation=cs.ScheduleRotation(rotation=rot, week=0, mean_day_hours=(None,) * 5))
    # Wechsel alle 2 Wochen (#613): 9 Arbeitstage ÷ 2 = 4,5 → voller Anspruch 18, nicht gerundet.
    assert cs.statutory_work_days_per_week(rotating) == Decimal("4.5")


def test_months_later_minus_one_day():
    f = cs._months_later_minus_one_day
    assert f(D(2026, 7, 1), 6) == D(2026, 12, 31)
    assert f(D(2026, 1, 1), 6) == D(2026, 6, 30)
    assert f(D(2026, 8, 31), 1) == D(2026, 9, 30)
    assert f(D(2026, 1, 30), 1) == D(2026, 2, 28)
    assert f(D(2026, 3, 15), 6) == D(2026, 9, 14)


# ---- Ergänzter Urlaub (``VacationSupplement``) --------------------------------

def _supplement(db, user, year, days):
    from app.models import VacationSupplement
    db.add(VacationSupplement(tenant_id=DEFAULT_TENANT_ID, user_id=user.id, year=year, days=Decimal(str(days))))
    db.commit()


def test_supplement_counts_once_unreduced_and_only_in_its_year(db, default_tenant, monkeypatch):
    freeze(monkeypatch, D(2026, 12, 20), time(9, 0))
    u = _user(db, "erg", vacation_days=20, first=D(2020, 1, 1), last=D(2026, 8, 31))
    assert cs.statutory_vacation_shortfall(db, u, 2026)["missing_days"] == 6.7
    _supplement(db, u, 2026, "6.7")
    assert cs.vacation_entitlement_days(db, u, 2026) == Decimal("20.0")
    acc = cs.get_vacation_account(db, u, 2026)
    assert acc["entitlement_days"] == 20.0 and acc["budget_days"] == 20.0
    assert cs.statutory_vacation_shortfall(db, u, 2026) is None
    assert cs.vacation_entitlement_days(db, u, 2025) == Decimal("20")  # Vorjahr unberührt


def test_supplement_outside_window_has_no_effect(db, default_tenant):
    u = _user(db, "erg2", vacation_days=20, first=D(2020, 1, 1), last=D(2025, 8, 31))
    _supplement(db, u, 2026, 5)
    assert cs.vacation_entitlement_days(db, u, 2026) == Decimal("0")


def test_warnings_only_current_and_next_open_year(db, default_tenant):
    u = _user(db, "jahre", vacation_days=15)
    today = D(2026, 12, 20)
    assert [w["year"] for w in cs.statutory_vacation_warnings(db, u, today)] == [2026, 2027]
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=u.id, year=2027, overtime_hours=0,
                         vacation_days=0, source="year_closing"))
    db.commit()
    assert [w["year"] for w in cs.statutory_vacation_warnings(db, u, today)] == [2027]


def test_manual_carryover_does_not_close_a_year(db, default_tenant):
    u = _user(db, "jahre2", vacation_days=15)
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=u.id, year=2027, overtime_hours=0,
                         vacation_days=0, source="manual"))
    db.commit()
    assert [w["year"] for w in cs.statutory_vacation_warnings(db, u, D(2026, 12, 20))] == [2026, 2027]


# ---- Zahlen vor/nach gleich -----------------------------------------------------

def _entitlement_before_r2d01(db, user, year):
    """Wörtliche Kopie von ``vacation_entitlement_days`` aus chore/audit-2026-12-24
    (2bda1835) — Referenz für „Anspruch rechnet unverändert“."""
    window_start = date(year, 1, 1)
    window_end = date(year, 12, 31)
    if user.first_work_day and user.first_work_day > window_start:
        window_start = user.first_work_day
    if user.last_work_day and user.last_work_day < window_end:
        window_end = user.last_work_day
    if window_start > window_end:
        return Decimal('0')
    wh_changes = cs.user_wh_changes(db, user)
    boundaries = sorted({c.effective_from for c in wh_changes
                         if window_start < c.effective_from <= window_end})
    runs = []
    for seg_start, next_start in zip([window_start] + boundaries, boundaries + [None]):
        seg_end = next_start - cs.timedelta(days=1) if next_start else window_end
        value = cs.get_schedule_for_date(db, user, seg_start, wh_changes=wh_changes).vacation_days
        if runs and runs[-1][2] == value:
            runs[-1][1] = seg_end
        else:
            runs.append([seg_start, seg_end, value])
    if len(runs) == 1:
        return cs._legacy_window_pro_rata(runs[0][2], year, user.first_work_day, user.last_work_day)
    total = sum((value * cs._month_share(start, end) / Decimal('12') for start, end, value in runs),
                Decimal('0'))
    return total.quantize(Decimal('0.1'))


_DATES = [None, D(2025, 11, 15), D(2026, 1, 1), D(2026, 2, 1), D(2026, 6, 30), D(2026, 7, 1),
          D(2026, 7, 2), D(2026, 9, 15), D(2026, 12, 31)]


def test_entitlement_and_account_unchanged_for_many_constellations(db, default_tenant, monkeypatch):
    freeze(monkeypatch, D(2026, 12, 20), time(9, 0))
    n = 0
    for first in _DATES:
        for last in [None, D(2026, 3, 31), D(2026, 6, 30), D(2026, 7, 1), D(2026, 8, 31), D(2027, 2, 15)]:
            if first and last and last < first:
                continue
            for vac, days in [(12, 3), (16, 4), (20, 5), (24, 5), (30, 5)]:
                n += 1
                u = _user(db, f"g{n}", vacation_days=vac, work_days=days, first=first, last=last)
                if n % 3 == 0:  # Vertragsverlauf mit Wechsel im Jahr
                    add_row(db, u, D(2020, 1, 1), weekly_hours=8 * days, vacation_days=Decimal(vac),
                            track_hours=True)
                    add_row(db, u, D(2026, 5, 1), day_hours=[8, 8, 8, 8, None], vacation_days=Decimal(vac - 2),
                            track_hours=True)
                for year in (2026, 2027):
                    before = _entitlement_before_r2d01(db, u, year)
                    assert cs.vacation_entitlement_days(db, u, year) == before, (first, last, vac, year)
                    acc = cs.get_vacation_account(db, u, year)
                    assert acc["entitlement_days"] == float(before)
    assert n >= 200


def test_missing_matches_displayed_values(db, default_tenant):
    """R4-D-03: „fehlt“ = angezeigter gesetzlicher Wert − eingetragen. Austritt
    28.02. nach erfüllter Wartezeit: gesetzlich 20 × 2/12 = 3,33 (Anzeige 3,3),
    Vertrag 19 Tage → 3,2. Bisher „es fehlen 0,2 Tage“ (3,33 − 3,2 aufgerundet)."""
    u = _user(db, "aus0228", vacation_days=19, first=D(2020, 1, 1), last=D(2026, 2, 28))
    s = cs.statutory_vacation_shortfall(db, u, 2026)
    assert (s["entered_days"], s["statutory_days"], s["missing_days"]) == (3.2, 3.3, 0.1)
    assert "es fehlen 0,1 Tage" in s["text"]
    # Der Vorschlag schließt die Lücke: danach keine Warnung mehr.
    from app.models import VacationSupplement
    db.add(VacationSupplement(tenant_id=DEFAULT_TENANT_ID, user_id=u.id, year=2026, days=Decimal("0.1")))
    db.commit()
    assert cs.statutory_vacation_shortfall(db, u, 2026) is None


def test_one_day_is_singular(db, default_tenant):
    """R4-D-03: „es fehlt 1 Tag“, nicht „es fehlen 1 Tage“."""
    u = _user(db, "voll19", vacation_days=19, first=D(2020, 1, 1))
    text = cs.statutory_vacation_shortfall(db, u, 2026)["text"]
    assert "eingetragen 19 Tage" in text and "Mindesturlaub 20 Tage" in text
    assert "es fehlt 1 Tag." in text
