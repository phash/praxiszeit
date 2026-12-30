"""§ 2 Abs. 2 Satz 1 MiLoG: Der Jahresabschluss darf das Alter der Kontostunden nicht ändern.

Der Übertrag ist für ``milog_service.settlement_aging`` nur Kontrollsumme (BERECHNUNGEN §10.3).
"""
import os
import random
import sys
from datetime import date, time, timedelta
from decimal import Decimal as D
from fractions import Fraction as F

import pytest
from sqlalchemy import event

from app.models import TimeEntry, YearCarryover
from app.services import calculation_service as cs
from app.services import milog_service as ms
from tests.conftest import DEFAULT_TENANT_ID as TENANT
from tests.conftest import engine
from tests.test_milog import _client_as, _user, admin, db, default_tenant  # noqa: F401
from tests.wh_change_helpers import freeze

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "refcalc"))
import refcalc as R  # noqa: E402


def _person(db, name, start, end, extra=None, fixed=False):
    """10 h/Woche, Ist = Soll (Mo–Fr je 2 h; festes Soll 40 h: 1.–10. je 4 h); ``extra`` = {Tag: Mehrstunden}."""
    u = _user(db, name, weekly=D("10"))
    u.milog_working_time_account = True
    u.track_hours = True
    u.first_work_day = start
    if fixed:
        u.agreed_monthly_hours = D("40")
        u.use_fixed_monthly_target = True
    d = start
    while d <= end:
        hours = (4 if d.day <= 10 else 0) if fixed else (2 if d.weekday() < 5 else 0)
        hours += (extra or {}).get(d, 0)
        if hours:
            db.add(TimeEntry(tenant_id=TENANT, user_id=u.id, date=d, start_time=time(8),
                             end_time=time(8 + hours), break_minutes=0))
        d += timedelta(days=1)
    db.commit()
    return u


def _carry(db, u, year, hours, source):
    row = YearCarryover(tenant_id=TENANT, user_id=u.id, year=year, overtime_hours=D(str(hours)),
                        vacation_days=0, source=source)
    db.add(row)
    db.commit()
    return row


def _state(db, u, day):
    r = ms.settlement_aging(db, u, day)
    if r is None:
        return None
    kind = "overdue" if r["overdue"] else "soon" if r["due_soon"] else "unknown" if r["incomplete"] else "ok"
    return (r["oldest_year"], r["oldest_month"]), r["hours"], kind, r["unknown_hours"]


@pytest.mark.parametrize("source", ["manual", "year_closing"])
def test_opening_balance_stays_overdue_after_closing(db, default_tenant, source):
    """Übertrag 2025 = 6 h aus unbekannter Zeit: nach dem Abschluss 2025 weiter überfällig."""
    u = _person(db, "a", date(2025, 1, 1), date(2026, 1, 15))
    _carry(db, u, 2025, 6, source)
    day = date(2026, 1, 15)
    before = _state(db, u, day)
    assert before == ((2024, 12), 6.0, "overdue", 0.0)
    cs.create_year_closing(db, 2025, [u])
    assert _state(db, u, day) == before
    # Kein falscher Monat: Dezember ist nur der jüngste mögliche Entstehungsmonat.
    text = ms.settlement_warning_text(ms.settlement_aging(db, u, day))
    assert "aus 12/2024 oder früher (6:00 h) überfällig" in text


def test_recorded_months_keep_their_age(db, default_tenant):
    u = _person(db, "b", date(2025, 1, 1), date(2026, 2, 15), {date(2025, 1, 8): 6})
    days = (date(2026, 1, 15), date(2026, 2, 15))
    before = [_state(db, u, d) for d in days]
    assert before == [((2025, 1), 6.0, "soon", 0.0), ((2025, 1), 6.0, "overdue", 0.0)]
    for _ in range(2):  # auch nach erneutem Abschluss
        cs.create_year_closing(db, 2025, [u])
        assert [_state(db, u, d) for d in days] == before
    text = ms.settlement_warning_text(ms.settlement_aging(db, u, days[1]))
    assert "aus 01/2025 (6:00 h) überfällig" in text and "früher" not in text and "prüfbar" not in text


def test_three_years_closed_every_january(db, default_tenant):
    """Auch zwischen 1. Januar und dem neuen Abschluss steht der richtige Monat da."""
    u = _person(db, "c", date(2023, 1, 1), date(2026, 12, 31), {date(2023, 1, 11): 6})
    for year in (2024, 2025, 2026):
        kind = "soon" if year == 2024 else "overdue"
        assert _state(db, u, date(year, 1, 5)) == ((2023, 1), 6.0, kind, 0.0)
        cs.create_year_closing(db, year - 1, [u])
        for month in range(1, 13):
            kind = "soon" if (year, month) == (2024, 1) else "overdue"
            assert _state(db, u, date(year, month, 28)) == ((2023, 1), 6.0, kind, 0.0)


def test_young_balance_does_not_warn_after_closing(db, default_tenant):
    u = _person(db, "d", date(2025, 1, 1), date(2026, 12, 31), {date(2025, 11, 5): 3})
    cs.create_year_closing(db, 2025, [u])
    kinds = {m: _state(db, u, date(2026, m, 28))[2] for m in (1, 6, 9, 10, 11, 12)}
    assert kinds == {1: "ok", 6: "ok", 9: "ok", 10: "soon", 11: "soon", 12: "overdue"}


def test_manual_carryover_equal_to_computed_account_keeps_age(db, default_tenant):
    u = _person(db, "e", date(2025, 1, 1), date(2026, 2, 15), {date(2025, 1, 8): 6})
    day = date(2026, 2, 15)
    row = _carry(db, u, 2026, "6.10", "manual")  # innerhalb der Rundungsgrenze
    assert _state(db, u, day)[0::2] == ((2025, 1), "overdue")
    for hours in ("6.13", "5.87", "9"):  # abweichend → Neuanfang, Alter unbekannt
        row.overtime_hours = D(hours)
        db.commit()
        assert _state(db, u, day) == ((2025, 12), float(hours), "unknown", float(hours))
    row.overtime_hours = D("0")
    db.commit()
    assert _state(db, u, day) is None


def test_difference_to_carryover(db, default_tenant):
    """Höher → nur die Differenz ist ungeklärt; niedriger → jüngste Einlagen zuerst kürzen."""
    u = _person(db, "f", date(2025, 1, 1), date(2026, 2, 15), {date(2025, 1, 8): 6, date(2025, 11, 5): 3})
    day = date(2026, 2, 15)
    row = _carry(db, u, 2026, "13.50", "year_closing")
    assert _state(db, u, day) == ((2025, 1), 6.0, "overdue", 4.5)
    text = ms.settlement_warning_text(ms.settlement_aging(db, u, day))
    assert "aus 01/2025 (6:00 h) überfällig" in text  # bekannter Posten geht vor
    assert "Dazu 4:30 h aus dem Übertrag mit unbekanntem Entstehungsmonat" in text
    row.overtime_hours = D("5")
    db.commit()
    assert _state(db, u, day) == ((2025, 1), 5.0, "overdue", 0.0)
    row.overtime_hours = D("-2")
    db.commit()
    assert _state(db, u, day) is None


def test_unknown_hours_are_summed_and_known_due_post_comes_first(db, default_tenant):
    """Ungeklärt 4 h (Handeintrag 2026) + 3 h aus 01/2026: im Dezember 2026 ist nur 01/2026 datierbar."""
    u = _person(db, "g", date(2025, 1, 1), date(2026, 12, 31), {date(2026, 1, 7): 3})
    _carry(db, u, 2026, 4, "manual")
    assert _state(db, u, date(2026, 6, 30)) == ((2025, 12), 4.0, "unknown", 4.0)
    text = ms.settlement_warning_text(ms.settlement_aging(db, u, date(2026, 6, 30)))
    assert "(4:00 h)" in text and "nicht vollständig" in text and "früher" not in text
    assert _state(db, u, date(2026, 12, 31)) == ((2026, 1), 3.0, "soon", 4.0)


def test_only_the_unexplained_part_of_a_carryover_is_unknown(db, default_tenant, monkeypatch):
    monkeypatch.setattr(ms, "month_has_account", lambda *a, **k: True)
    u = _user(db, "g2")
    _carry(db, u, 2026, 4, "year_closing")
    detailed = {(2025, 12): _month(180), (2026, 1): _month(0)}  # 3 h bekannt, 1 h ungeklärt
    assert ms.settlement_aging(db, u, date(2026, 2, 1), detailed=detailed)["unknown_hours"] == 1.0


def test_rounding_rest_without_deposit_stays_silent(db, default_tenant):
    u = _person(db, "h", date(2025, 1, 1), date(2026, 2, 15))
    row = _carry(db, u, 2026, "0.05", "year_closing")
    assert _state(db, u, date(2026, 2, 15)) is None
    row.overtime_hours = D("-0.05")
    db.commit()
    assert _state(db, u, date(2026, 2, 15)) is None


def test_payout_after_closing_counts_with_repeated_closing(db, admin, monkeypatch):
    u = _person(db, "i", date(2025, 1, 1), date(2026, 2, 15), {date(2025, 1, 8): 6})
    day = date(2026, 2, 16)
    freeze(monkeypatch, day)
    client = _client_as(db, admin, admin)
    assert client.post("/api/admin/year-closing/2025").status_code == 200
    url = f"/api/admin/users/{u.id}/overtime-payouts"
    assert client.put(f"{url}/2025/12", json={"minutes": 240, "reason": "overtime"}).status_code == 200
    # Wie im Überstundenkonto gilt der Übertrag, bis der Abschluss erneut läuft.
    r = ms.settlement_aging(db, u, day)
    assert r["hours"] + r["unknown_hours"] == 6.0 and r["overdue"]
    assert client.post("/api/admin/year-closing/2025").status_code == 200
    assert _state(db, u, day) == ((2025, 1), 2.0, "overdue", 0.0)
    # Auszahlung im laufenden Jahr zählt sofort.
    assert client.put(f"{url}/2026/1", json={"minutes": 120, "reason": "overtime"}).status_code == 200
    assert _state(db, u, day) is None


def test_fixed_monthly_target(db, default_tenant):
    u = _person(db, "j", date(2025, 1, 1), date(2026, 1, 31), {date(2025, 1, 8): 3}, fixed=True)
    day = date(2026, 2, 1)
    before = _state(db, u, day)
    assert before == ((2025, 1), 3.0, "overdue", 0.0)
    cs.create_year_closing(db, 2025, [u])
    assert _state(db, u, day) == before


def test_both_surfaces_show_the_same_text_before_and_after_closing(db, admin, monkeypatch):
    u = _person(db, "k", date(2025, 1, 1), date(2026, 2, 15), {date(2025, 1, 8): 6})
    freeze(monkeypatch, date(2026, 2, 16))

    def texts():
        rows = _client_as(db, admin, admin).get("/api/admin/users-overview").json()
        own = _client_as(db, u, admin).get("/api/dashboard/overtime").json()
        return next(r["milog_warnings"] for r in rows if r["user_id"] == str(u.id)), own["milog_warnings"]

    before = texts()
    assert before[0] == before[1] and "aus 01/2025 (6:00 h) überfällig" in before[0][0]
    assert _client_as(db, admin, admin).post("/api/admin/year-closing/2025").status_code == 200
    assert texts() == before


def test_no_additional_queries_with_preload(db, default_tenant):
    """Benutzerliste: mit Preload genau EINE Abfrage (Überträge), egal wie lang der Verlauf ist."""
    u = _person(db, "l", date(2023, 1, 1), date(2026, 2, 15), {date(2023, 1, 11): 6})
    for year in (2023, 2024, 2025):
        cs.create_year_closing(db, year, [u])
    day = date(2026, 2, 15)
    changes = cs.user_wh_changes(db, u)
    detailed = cs.get_overtime_history_detailed(db, u, 2026, 2, cutoff_date=day, wh_changes=changes)
    db.refresh(u)  # nach dem Commit laden, bevor gezählt wird
    statements = []

    def count(*args):
        statements.append(args[2])

    event.listen(engine, "before_cursor_execute", count)
    try:
        assert ms.settlement_aging(db, u, day, detailed=detailed, wh_changes=changes)["overdue"]
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert len(statements) == 1, statements


def _month(minutes, cumulative=0):
    exact = D(minutes) / 60
    return cs.MonthlyOvertime(D(40), (D(40) + exact).quantize(D("0.01")),
                              (D(cumulative) / 60).quantize(D("0.01")), exact_balance=exact)


def test_random_accounts_with_and_without_closing(db, default_tenant, monkeypatch):
    """Zufallskonten über drei Jahre: Abschluss ändert Monat und Zustand nie, Stunden höchstens um
    Rundung — und App = Referenzrechner, auch mit abweichenden Überträgen und Handeinträgen."""
    monkeypatch.setattr(ms, "month_has_account", lambda *a, **k: True)
    u = _user(db, "fuzz")
    rnd = random.Random(1302)

    def app(detailed, day, rows):
        objs = [YearCarryover(tenant_id=TENANT, user_id=u.id, year=y, overtime_hours=h, vacation_days=0, source=s)
                for y, (h, s) in rows.items()]
        db.add_all(objs)
        db.flush()
        result = ms.settlement_aging(db, u, day, detailed=detailed, wh_changes=[])
        for o in objs:
            db.delete(o)
        db.flush()
        if result is None:
            return None, 0.0, "none", 0.0
        kind = ("overdue" if result["overdue"] else "soon" if result["due_soon"]
                else "unknown" if result["incomplete"] else "ok")
        return (result["oldest_year"], result["oldest_month"]), result["hours"], kind, result["unknown_hours"]

    for _ in range(400):
        detailed, total, closings = {}, 0, {}
        for year in (2024, 2025, 2026):
            for month in range(1, 13):
                # volle Viertelstunden: kein Rundungsrest, der Vergleich ist exakt
                minutes = 15 * rnd.choice([0, 0, rnd.randint(-20, 20), rnd.randint(-3, 3)])
                total += minutes
                detailed[(year, month)] = _month(minutes, total)
            closings[year + 1] = ((D(total) / 60).quantize(D("0.01")), "year_closing")
        day = date(2027, rnd.randint(1, 12), 20)
        assert app(detailed, day, closings) == app(detailed, day, {})

        rows = {}
        for year, (hours, _source) in closings.items():
            if rnd.random() < 0.7:
                rows[year] = (hours + rnd.choice([D(0), D(0), D("0.10"), D("-0.10"), D(rnd.randint(-20, 20)) / 4]),
                              rnd.choice(["manual", "year_closing"]))
        got = app(detailed, day, rows)
        ym, _age, kind, unknown = R.settlement_aging(
            [(k, F(str(v.actual)) - F(str(v.target))) for k, v in detailed.items()], now=(day.year, day.month),
            carryovers={y: (F(str(h)), s) for y, (h, s) in rows.items()},
            year_end={y: F(str(detailed[(y, 12)].cumulative)) for y in (2024, 2025, 2026)})
        assert (got[0], got[2], got[3]) == (ym, kind, float(unknown)), (rows, detailed)
