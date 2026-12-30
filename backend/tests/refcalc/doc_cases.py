"""Feste Fälle: die Rechenbeispiele aus docs/BERECHNUNGEN.md §3, §4, §4.2, §8–§15 und
frontend/src/handbuch/content/rechenbeispiele.json als Prüfungen des Referenzrechners.

Die Fälle prüfen den Referenzrechner gegen die DOKU (nicht gegen die App); aufgerufen über
tests/test_reference_calc.py::test_doc_examples.
"""
import json
import os
import sys
from datetime import date, timedelta
from fractions import Fraction as F

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import refcalc as R  # noqa: E402
from refcalc import (Contract, DayBlocks, Entry, Person, RotWeek, Tenant, hm, q,  # noqa: E402
                     VACATION, SICK, TRAINING, OVERTIME, PAID_LEAVE, OTHER)

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_RB = os.path.join(HERE, "..", "..", "..", "frontend", "src", "handbuch", "content", "rechenbeispiele.json")
COPY_RB = os.path.join(HERE, "rechenbeispiele.json")


def _rb_path():
    """Repo-Datei, sonst die Kopie daneben (Backend-Container ohne frontend/; Gleichheit prüft
    tests/test_handbuch_rechenbeispiele.py::test_refcalc_copy_matches_handbook)."""
    for p in (REPO_RB, COPY_RB):
        if p and os.path.exists(p):
            return p
    raise FileNotFoundError("rechenbeispiele.json")


RB_PATH = _rb_path()


def rb():
    with open(RB_PATH, encoding="utf-8") as f:
        return {c["id"]: c for c in json.load(f)["cases"]}


def v(case_id, key):
    return rb()[case_id]["values"][key]["v"]


def close(a, b, tol=F(1, 100)):
    return abs(F(a) - F(str(b))) <= tol


def person(t: Tenant, c: Contract, first=None, last=None, key="p"):
    p = Person(key, c, first=first, last=last)
    t.persons.append(p)
    return p


def entry(p, d, s, e, brk=0):
    en = Entry(None, d, hm(s), hm(e), brk)
    return en


def add_entry(t, p, d, s, e, brk=0, override=False):
    en = entry(p, d, s, e, brk)
    en.override = override
    t.apply_clamp(p, en)
    p.entries.append(en)
    return en


# Beispielmonat BER §13: 22 Werktage, 1 Feiertag -> Juni 2026 in Bayern (Fronleichnam 04.06.)
JUNE = [date(2026, 6, d) for d in range(1, 31) if date(2026, 6, d).weekday() < 5]


def month_13(contract=None):
    t = Tenant("Bayern", today=date(2026, 12, 24))
    p = person(t, contract or Contract.even(40))
    assert len(JUNE) == 22 and sum(1 for d in JUNE if t.is_holiday(d)) == 1
    return t, p


# ---------------- §3 Tagessoll -------------------------------------------------
def test_tagessoll_gleichmaessig():
    d = date(2026, 6, 1)
    assert Contract.even(40).day_hours(d) == v("tagessoll-vollzeit", "daily_target")
    assert Contract.even(25).day_hours(d) == v("tagessoll-teilzeit", "daily_target")
    assert Contract.even(24, 3).day_hours(d) == v("tagessoll-3-tage", "daily_target")
    assert Contract.even(20, 2).day_hours(d) == 10          # BER §3.1 Tabelle
    assert Contract.even(20).day_hours(d) == 4


def test_tagessoll_tagesplan():
    c = Contract.daily([8, 8, 8, 0, 0])
    mo, mi, do, fr = date(2026, 6, 1), date(2026, 6, 3), date(2026, 6, 4), date(2026, 6, 5)
    assert c.day_hours(mo) == v("tagessoll-tagesplan", "mo")
    assert c.day_hours(mi) == v("tagessoll-tagesplan", "mi")
    assert c.day_hours(do) == 0 and c.day_hours(fr) == 0
    assert c.day_hours(date(2026, 6, 6)) == 0               # Wochenende


def test_tagessoll_bloecke():
    b = Contract.derive_block_hours([DayBlocks([(hm("08:00"), hm("12:00")), (hm("15:00"), hm("18:00"))], 30)])
    assert b[0] == F("6.5") == v("tagessoll-bloecke", "daily_target")
    b = Contract.derive_block_hours([DayBlocks([(hm("08:00"), hm("12:05"))], 0)])
    assert b[0] == F("4.083333") and close(b[0], v("tagessoll-bloecke-4-08", "daily_target"), F(1, 10**6))
    b = Contract.derive_block_hours([DayBlocks([(hm("07:30"), hm("12:00")), (hm("13:00"), hm("16:25"))], 0)])
    assert b[0] == F("7.916667")
    assert Contract.derive_block_hours([DayBlocks([], 0)])[0] == 0


def test_tagessoll_wechsel_und_kundenbeispiel():
    w1 = RotWeek([F(5)] * 5, [DayBlocks([(hm("07:30"), hm("12:30"))], 0) for _ in range(5)])
    w2 = RotWeek([F(0)] * 5, [DayBlocks([(hm("07:30"), hm("18:00"))], 45) for _ in range(5)])
    anchor = date(2026, 9, 7)
    c = Contract.rotation(anchor, [w1, w2])
    assert c.weekly == F("36.875")                            # BER §3.3a Mittel
    assert c.day_hours(date(2026, 9, 9)) == v("tagessoll-wechsel", "woche1")
    assert c.day_hours(date(2026, 9, 16)) == F("9.75") == F(str(v("tagessoll-wechsel", "woche2")))
    assert c.day_hours(date(2026, 8, 31)) == F("9.75")      # vor dem Stichtag: Woche 2
    # Krank Mi Woche 1 -> 5 h, Mi Woche 2 -> 9,75 h; planmäßige Arbeit -> Saldo 0 je Woche
    t = Tenant("Bayern")
    p = person(t, c)
    t.book_absence(p, date(2026, 9, 9), None, SICK)
    t.book_absence(p, date(2026, 9, 16), None, SICK)
    assert t.day_credit(p, date(2026, 9, 9)) == 5
    assert t.day_credit(p, date(2026, 9, 16)) == F("9.75")
    for d in [date(2026, 9, 21) + timedelta(k) for k in range(5)]:     # Woche 1
        add_entry(t, p, d, "07:30", "12:30")
    s, i, _ = t.week_values(p, date(2026, 9, 21), None)
    assert s == i == 25
    for d in [date(2026, 9, 28) + timedelta(k) for k in range(5)]:     # Woche 2
        add_entry(t, p, d, "07:30", "18:00", 45)
    s, i, _ = t.week_values(p, date(2026, 9, 28), None)
    assert s == i == F("48.75")


def test_tagessoll_wochenende_und_ohne_stundenzaehlung():
    c = Contract.even(40, track=False)
    assert c.day_hours(date(2026, 6, 1)) == 0


# ---------------- §4 Ist --------------------------------------------------------
def test_ist_pausen():
    assert Entry(None, date(2026, 6, 1), hm("08:00"), hm("16:30"), 30, hm("08:00"), hm("16:30")).net() \
        == v("ist-pause-30", "net_hours")
    n = Entry(None, date(2026, 6, 1), hm("08:00"), hm("12:05"), 0, hm("08:00"), hm("12:05")).net()
    assert close(n, v("ist-ohne-pause", "net_hours"), F(1, 10**6))
    assert Entry(None, date(2026, 6, 1), hm("08:00"), hm("08:20"), 30, hm("08:00"), hm("08:20")).net() == 0


def test_ist_minutengenau_summe():
    # BER §4: 5 × 4 h 10 + 4 h 20 = 25:10 (nicht 25:11)
    nets = [F(250, 60)] * 5 + [F(260, 60)]
    assert sum(nets) * 60 == 25 * 60 + 10


BLOCKS_MO = [(hm("08:00"), hm("12:00")), (hm("15:00"), hm("18:00"))]


def blocks_person(t, pause=0, extra_days=None):
    days = [DayBlocks(list(BLOCKS_MO), pause)] + [DayBlocks([], 0) for _ in range(4)]
    if extra_days:
        for i, b in extra_days.items():
            days[i] = b
    return person(t, Contract.with_blocks(days))


def test_kappung_tabelle_4_1():
    t = Tenant("Bayern")
    t.grace = 15
    p = blocks_person(t)
    mo = date(2026, 6, 1)
    cases = [  # (stamp, break, stored, uncredited, net, not_credited, rb-id)
        ("08:00", "18:00", 0, ("08:00", "18:00"), 150, F("7.5"), 150, "kappung-durchgestempelt"),
        ("08:00", "12:05", 0, ("08:00", "12:05"), 0, F("4.083333"), 0, "kappung-ausstempeln-12-05"),
        ("12:30", "14:30", 0, ("12:30", "14:30"), 120, F(0), 120, "kappung-in-luecke"),
        ("07:00", "19:00", 0, ("07:45", "18:15"), 150, F(8), 240, "kappung-huelle-und-luecke"),
        ("05:00", "07:00", 0, ("05:00", "05:00"), 0, F(0), 120, "kappung-vor-huelle"),
        ("08:00", "18:00", 30, ("08:00", "18:00"), 150, F(7), 150, "kappung-pause-30"),
    ]
    for s, e, brk, stored, unc, net, nc, cid in cases:
        en = Entry(None, mo, hm(s), hm(e), brk)
        t.apply_clamp(p, en)
        assert (R.fmt_hm(en.eff_s), R.fmt_hm(en.eff_e)) == stored, cid
        assert en.unc == unc == v(cid, "uncredited"), cid
        assert close(en.net(), net, F(1, 10**6)) and close(en.net(), v(cid, "net_hours"), F(1, 10**6)), cid
        assert en.not_credited() == nc == v(cid, "not_credited"), cid
    # 05:00–06:00 vor der Hülle: 60 nicht angerechnet (nicht 165)
    en = Entry(None, mo, hm("05:00"), hm("06:00"), 0)
    t.apply_clamp(p, en)
    assert en.not_credited() == 60
    # Werktag ohne Block (Dienstag) 09:00–12:00 -> 0 h, 180 nicht angerechnet
    en = Entry(None, date(2026, 6, 2), hm("09:00"), hm("12:00"), 0)
    t.apply_clamp(p, en)
    assert en.net() == v("kappung-werktag-ohne-block", "net_hours")
    assert en.not_credited() == v("kappung-werktag-ohne-block", "not_credited")
    # Puffer: Beginn 07:30 -> 07:45
    en = Entry(None, mo, hm("07:30"), hm("12:00"), 0)
    t.apply_clamp(p, en)
    assert R.fmt_hm(en.eff_s) == v("kappung-puffer-07-30", "eff_start")
    # Auto-Close 08:00–offen -> 08:00–18:15, 7,75 h, 150 nicht angerechnet
    en = Entry(None, mo, hm("08:00"), hm("23:59"), 0, auto_closed=True)
    t.apply_clamp(p, en)
    assert R.fmt_hm(en.eff_e) == "18:15" and en.net() == F("7.75") and en.not_credited() == 150
    # anerkannt, Pause 45 -> 9,25 h
    en = Entry(None, mo, hm("08:00"), hm("18:00"), 45, override=True)
    t.apply_clamp(p, en)
    assert en.net() == F("9.25") and en.unc == 0 and en.not_credited() == 0


def test_kappung_diagramm():
    # Diagramm „tag-zeitstrahl": Hülle 07:45–16:15, Lücke 150 -> Blöcke 08:00–12:00, 15:00–16:00
    t = Tenant("Bayern")
    p = blocks_person(t, extra_days={0: DayBlocks([(hm("08:00"), hm("12:00")), (hm("15:00"), hm("16:00"))], 0)})
    mo = date(2026, 6, 1)
    a = Entry(None, mo, hm("07:30"), hm("12:10"), 0)
    t.apply_clamp(p, a)
    assert R.fmt_hm(a.eff_s) == v("diagram-eintrag-a", "eff_start") and R.fmt_hm(a.eff_e) == "12:10"
    assert a.unc == 0 and a.net() == F(265, 60) and a.not_credited() == v("diagram-eintrag-a", "not_credited")
    b = Entry(None, mo, hm("13:00"), hm("16:30"), 0)
    t.apply_clamp(p, b)
    assert R.fmt_hm(b.eff_e) == v("diagram-eintrag-b", "eff_end")
    assert b.unc == v("diagram-eintrag-b", "uncredited") and b.net() == F("1.5")
    assert b.not_credited() == v("diagram-eintrag-b", "not_credited")


# ---------------- §4.2 Gutschrift ---------------------------------------------
def test_gutschrift_weihnachten_2026():
    t = Tenant("Bayern")
    t.special[(12, 24)] = ("half_day", F(4), True)
    p = person(t, Contract.even(40))
    rows = t.book_absence(p, date(2026, 12, 24), date(2026, 12, 28), SICK)
    assert [(a.d, a.hours) for a in rows] == [(date(2026, 12, 24), 8), (date(2026, 12, 28), 8)]
    s, i, _ = t.range_values(p, date(2026, 12, 24), date(2026, 12, 28))
    assert s == 12 and i == 12


def test_sondertag_verkuerzt_krank():
    t = Tenant("Bayern")
    t.special[(12, 24)] = ("max_hours", F(4), True)
    p = person(t, Contract.even(40))
    t.book_absence(p, date(2026, 12, 24), None, SICK)
    d = date(2026, 12, 24)
    assert t.day_soll(p, d) == v("sondertag-krank-verkuerzt", "soll")
    assert t.day_ist(p, d) == v("sondertag-krank-verkuerzt", "ist")
    p3 = person(t, Contract.even(15), key="p3")
    t.book_absence(p3, d, None, SICK)
    assert t.day_soll(p3, d) == 3 and t.credit_weight(p3, d) == 1 and t.day_ist(p3, d) == 3


# ---------------- §13 Vollzeit ------------------------------------------------
def _vz_month(t, p, sick=False):
    hol = [d for d in JUNE if t.is_holiday(d)]
    work = [d for d in JUNE if d not in hol]
    vac = work[:4]
    t.book_absence(p, vac[0], vac[-1], VACATION)
    rest = work[4:]
    assert len(rest) == 17
    if sick:
        t.book_absence(p, rest[0], None, SICK)
        rest = rest[1:]
    for k, d in enumerate(rest):
        add_entry(t, p, d, "08:00", "16:30" if k < len(rest) - 3 else "17:00", 30)
    return t.month_values(p, 2026, 6)


def test_13_1_monatssaldo():
    t, p = month_13()
    s, i, _ = _vz_month(t, p)
    assert s == v("monat-soll", "soll") == 136
    assert i == F(str(v("monat-ist", "ist"))) == F("137.5")
    assert i - s == F(str(v("monat-saldo", "saldo")))


def test_13_2_krankheit():
    t, p = month_13()
    s, i, _ = _vz_month(t, p, sick=True)
    assert s == 136                                   # Soll bleibt
    assert i == F("137.5")              # Kranktag gutgeschrieben (8 h)
    d = [x for x in JUNE if not t.is_holiday(x)][4]
    assert t.day_soll(p, d) == 8 and t.day_ist(p, d) == 8


def test_13_3_ueberstundenausgleich():
    t, p = month_13()
    d = date(2026, 6, 8)
    t.book_absence(p, d, None, OVERTIME, hours_req=8)
    assert t.day_soll(p, d) == 8 and t.day_ist(p, d) == 0
    t2, p2 = month_13()
    t2.book_absence(p2, d, None, OVERTIME, hours_req=4)
    assert t2.day_soll(p2, d) - t2.day_ist(p2, d) == 8   # auch mit 4 h gebucht sinkt das Konto um 8 h


def test_13_4_urlaubskonto():
    t, p = month_13()
    t.book_absence(p, date(2026, 6, 8), date(2026, 6, 11), VACATION)
    acc = t.vacation(p, 2026)
    assert acc["budget_days"] == 30 == v("urlaub-ohne-uebertrag", "budget")
    assert acc["budget_hours"] == 240
    assert acc["used_days"] == 4 == v("urlaub-ohne-uebertrag", "used")
    assert acc["used_hours"] == 32
    assert acc["remaining_days"] == 26 == v("urlaub-ohne-uebertrag", "rest")
    assert acc["remaining_hours"] == 208


def test_monat_ueberstundenausgleich_und_konto():
    # RB monat-ueberstundenausgleich + monat-konto (Feb.): 19 Tage gearbeitet, 1 Tag Ausgleich, Soll 20 × 8
    t = Tenant("Bayern")
    p = person(t, Contract.even(40))
    feb = [date(2026, 2, d) for d in range(1, 29) if date(2026, 2, d).weekday() < 5]
    assert len(feb) == 20
    t.book_absence(p, feb[0], None, OVERTIME, hours_req=8)
    for d in feb[1:]:
        add_entry(t, p, d, "08:00", "16:30", 30)
    s, i, _ = t.month_values(p, 2026, 2)
    assert i - s == v("monat-ueberstundenausgleich", "saldo")
    jan_saldo = F(str(v("monat-konto", "jan")))
    assert jan_saldo + (i - s) == F(str(v("monat-konto", "feb")))
    dm = rb()
    # Diagrammwerte (Mär./Apr. erfundene Beispielwerte): Konto = Σ Saldo
    import itertools
    with open(RB_PATH, encoding="utf-8") as f:
        months = json.load(f)["diagram_months"]
    assert [F(str(m["konto"])) for m in months] == list(itertools.accumulate(F(str(m["saldo"])) for m in months))
    assert dm


def test_stichtag_beispiele():
    t = Tenant("Bayern", today=date(2027, 3, 11))
    p = person(t, Contract.even(40))
    assert t.cutoff(p).strftime("%d.%m.") == v("monat-stichtag-nicht", "cutoff")
    add_entry(t, p, date(2027, 3, 11), "07:00", "09:00")
    assert t.cutoff(p).strftime("%d.%m.") == v("monat-stichtag-ausgestempelt", "cutoff")


def test_abwesenheiten_matrix():
    for typ, rid in [(VACATION, "abw-urlaub"), (SICK, "abw-krank"), (TRAINING, "abw-fortbildung"),
                     (PAID_LEAVE, "abw-freistellung"), (OTHER, "abw-sonstige"), (OVERTIME, "abw-ueberstundenausgleich")]:
        t = Tenant("Bayern")
        p = person(t, Contract.even(40))
        d = date(2026, 6, 8)
        t.book_absence(p, d, None, typ, hours_req=8)
        assert t.day_soll(p, d) == v(rid, "soll"), rid
        assert t.day_ist(p, d) == v(rid, "ist"), rid
        assert t.day_ist(p, d) - t.day_soll(p, d) == v(rid, "saldo"), rid
        assert t.vacation(p, 2026)["used_days"] == v(rid, "vacation_days"), rid


def test_eigene_gruende_mapping():
    assert R.BEHAVIOR_TO_TYPE == {"worked": TRAINING, "paid_free": PAID_LEAVE,
                                  "overtime_comp": OVERTIME, "unpaid_free": OTHER}


# ---------------- §14 Teilzeit -------------------------------------------------
def test_tz_a():
    t, p = month_13(Contract.even(20))
    hol = [d for d in JUNE if t.is_holiday(d)]
    work = [d for d in JUNE if d not in hol]
    t.book_absence(p, work[0], work[3], VACATION)
    s, _, _ = t.month_values(p, 2026, 6)
    assert s == 68
    acc = t.vacation(p, 2026)
    assert acc["used_days"] == 4 and acc["budget_hours"] == 120 and acc["remaining_days"] == 26
    assert acc["remaining_hours"] == 104


def test_tz_b_tagesplan_und_bestand():
    t = Tenant("Bayern")
    p = person(t, Contract.daily([8, 8, 8, 0, 0], vacation_days=F(18)))
    rows = t.book_absence(p, date(2026, 6, 8), date(2026, 6, 12), VACATION)
    assert len(rows) == 3
    acc = t.vacation(p, 2026)
    assert acc["budget_days"] == 18 and acc["budget_hours"] == 144
    assert acc["used_days"] == 3 == v("urlaub-teilzeit-woche", "days") and acc["remaining_days"] == 15
    # Bestand „Gleichmäßig" 24/3: 8 h an jedem Werktag, 40 h/Woche, Urlaubswoche 5 Tage
    t2 = Tenant("Bayern")
    p2 = person(t2, Contract.even(24, 3, vacation_days=F(18)))
    assert sum(t2.day_soll(p2, date(2026, 6, 8) + timedelta(k)) for k in range(7)) == 40
    rows = t2.book_absence(p2, date(2026, 6, 8), date(2026, 6, 12), VACATION)
    assert len(rows) == 5 and t2.vacation(p2, 2026)["used_days"] == 5


def test_tz_c():
    t = Tenant("Bayern")
    p = person(t, Contract.daily([10, 10, 4, 0, 0], vacation_days=F(18)))
    t.book_absence(p, date(2026, 6, 8), None, VACATION)
    t.book_absence(p, date(2026, 6, 10), None, VACATION)
    acc = t.vacation(p, 2026)
    assert acc["used_days"] == 2 and acc["used_hours"] == 14 and acc["budget_hours"] == 144


def test_tz_d_und_eintritt():
    t = Tenant("Bayern")
    p = person(t, Contract.daily([8, 8, 8, 0, 0], vacation_days=F(18)), first=date(2026, 4, 15))
    assert t.vacation(p, 2026)["budget_days"] == F("12.8")
    p2 = person(t, Contract.even(40), first=date(2026, 4, 15), key="p2")
    assert t.vacation(p2, 2026)["budget_days"] == F(str(v("urlaub-eintritt-15-04", "budget")))


def test_anspruch_vorschlag_und_wechsel():
    assert R.suggested_vacation_days(3) == v("urlaub-anspruch-3-tage", "entitlement") == 18
    assert R.suggested_vacation_days(4) == 24 and R.suggested_vacation_days(5) == 30
    t = Tenant("Bayern")
    p = person(t, Contract.even(40, vacation_days=F(24)), first=date(2020, 1, 1))
    t.add_change(p, date(2026, 11, 1), Contract.even(40, vacation_days=F(30)))
    assert t.entitlement(p, 2026) == v("urlaub-anspruch-wechsel", "entitlement") == 25
    assert t.entitlement(p, 2027) == 30


def test_uebertrag_und_frist():
    t = Tenant("Bayern")
    p = person(t, Contract.even(40))
    p.carry[2026] = (F(0), F(2), "manual")
    t.book_absence(p, date(2026, 6, 8), date(2026, 6, 11), VACATION)
    acc = t.vacation(p, 2026)
    assert acc["budget_days"] == v("urlaub-mit-uebertrag", "budget") and acc["remaining_days"] == 28
    assert R.carryover_deadline(2026).strftime("%d.%m.%Y") == v("urlaub-frist", "deadline")


def test_tz_e_rueckwirkend():
    t = Tenant("Bayern")
    p = person(t, Contract.even(40), first=date(2026, 1, 1))
    t.book_absence(p, date(2026, 3, 10), None, SICK)
    assert p.absences[0].hours == 8
    t.add_change(p, date(2026, 3, 1), Contract.even(20))
    assert t.t_eff(p, date(2026, 2, 10)) == 8 and t.t_eff(p, date(2026, 3, 10)) == 4
    assert p.absences[0].hours == 4


def test_tz_f_tagesplan():
    t = Tenant("Bayern")
    p = person(t, Contract.daily([8, 8, 8, 0, 0], vacation_days=F(18)), first=date(2026, 1, 1))
    t.book_absence(p, date(2026, 3, 4), None, SICK)
    t.book_absence(p, date(2026, 3, 18), None, SICK)
    t.book_absence(p, date(2026, 3, 16), None, SICK)       # Montag im Fenster
    t.add_change(p, date(2026, 3, 15), Contract.daily([8, 8, 4, 0, 0], vacation_days=F(18)))
    h = {a.d: a.hours for a in p.absences}
    assert h[date(2026, 3, 4)] == 8 and h[date(2026, 3, 18)] == 4 and h[date(2026, 3, 16)] == 8


def test_tz_f_fallstrick_verschiebung():
    t = Tenant("Bayern")
    p = person(t, Contract.daily([8, 8, 8, 0, 0], vacation_days=F(18)), first=date(2026, 1, 1))
    t.book_absence(p, date(2026, 3, 25), None, VACATION)    # Mittwoch
    t.book_absence(p, date(2026, 4, 1), None, SICK)         # Mittwoch
    before = t.vacation(p, 2026)["used_days"]
    t.add_change(p, date(2026, 3, 15), Contract.daily([8, 8, 0, 8, 0], vacation_days=F(18)))
    assert before == 1 and t.vacation(p, 2026)["used_days"] == 0
    h = {a.d: a.hours for a in p.absences}
    # BER TZ-E „Tage ohne Soll" (R-RF-03, seit 1.29.0): die Urlaubszeile bleibt als Beleg stehen, ihre hours gehen
    # auf 0 (bis 1.28 blieben sie stehen; Fallstrick-Kasten TZ-F ist angepasst).
    assert h[date(2026, 3, 25)] == 0 and h[date(2026, 4, 1)] == 0
    assert {a.d: a.type for a in p.absences}[date(2026, 3, 25)] == VACATION


def test_tz_g_fall1_und_fall3():
    def setup(late_2109=False):
        t = Tenant("Bayern", today=date(2026, 10, 8))
        t.grace = 15
        days = [DayBlocks(list(BLOCKS_MO), 0), DayBlocks([(hm("08:00"), hm("12:00"))], 0), DayBlocks([], 0),
                DayBlocks([(hm("08:00"), hm("12:00"))], 0), DayBlocks([], 0)]
        p = person(t, Contract.with_blocks(days), first=date(2026, 3, 1))
        assert p.initial.weekly == 15
        mondays = [date(2026, 9, 7), date(2026, 9, 14), date(2026, 9, 21), date(2026, 9, 28), date(2026, 10, 5)]
        t.book_absence(p, mondays[0], None, VACATION)
        for d in mondays[1:]:
            add_entry(t, p, d, "08:00", "12:00")
            add_entry(t, p, d, "15:00", "18:30" if (late_2109 and d == mondays[2]) else "18:00",
                      override=(d == mondays[3]))
        return t, p, days

    t, p, days = setup()
    s0, i0, _ = t.range_values(p, date(2026, 9, 1), date(2026, 10, 7))
    new = list(days)
    new[0] = DayBlocks([(hm("08:00"), hm("12:00")), (hm("15:00"), hm("17:00"))], 0)
    t.add_change(p, date(2026, 9, 1), Contract.with_blocks(new))
    s1, i1, _ = t.range_values(p, date(2026, 9, 1), date(2026, 10, 7))
    assert s1 - s0 == -4 and i1 - i0 == F(-9, 4) and (i1 - s1) - (i0 - s0) == F(7, 4)   # +1:45 h
    assert [a.hours for a in p.absences] == [6]           # Urlaub 7,0 h -> 6,0 h
    # Fall 3 (Ausgangslage Fall 2: 21.09. bis 18:30 gestempelt): Mo 15:00–19:00, Pause 0
    t, p, days = setup(late_2109=True)
    s0, i0, _ = t.range_values(p, date(2026, 9, 1), date(2026, 10, 7))
    new = list(days)
    new[0] = DayBlocks([(hm("08:00"), hm("12:00")), (hm("15:00"), hm("19:00"))], 0)
    t.add_change(p, date(2026, 9, 1), Contract.with_blocks(new))
    s1, i1, _ = t.range_values(p, date(2026, 9, 1), date(2026, 10, 7))
    assert i1 - i0 == F(1, 4) and s1 - s0 == 4 and (i1 - s1) - (i0 - s0) == F(-15, 4)


# ---------------- §8 Urlaub Sondertage, §12.2 --------------------------------------
def test_sondertage_tabelle():
    for mode, rid, cav in [("working_day", "sondertag-arbeitstag", True), ("half_day", "sondertag-halb", True),
                           ("free", "sondertag-frei", True), ("free", "sondertag-frei-ohne-urlaub", False),
                           ("max_hours", "sondertag-verkuerzt", True)]:
        t = Tenant("Bayern")
        t.special[(12, 24)] = (mode, F(4), cav)
        p = person(t, Contract.even(40))
        d = date(2026, 12, 24)
        if "soll" in rb()[rid]["values"]:
            assert t.t_eff(p, d) == v(rid, "soll"), rid
        if mode == "free":
            assert t.vacation(p, 2026)["used_days"] == v(rid, "vacation_cost"), rid
            assert t.booking_days(p, d, d, VACATION) == []
        else:
            t.book_absence(p, d, None, VACATION)
            assert t.vacation(p, 2026)["used_days"] == v(rid, "vacation_cost"), rid
    t = Tenant("Bayern")
    t.special[(12, 24)] = ("max_hours", F(4), True)
    p = person(t, Contract.even(15))
    t.book_absence(p, date(2026, 12, 24), None, VACATION)
    assert t.t_eff(p, date(2026, 12, 24)) == v("sondertag-verkuerzt-3h", "soll")
    assert t.vacation(p, 2026)["used_days"] == v("sondertag-verkuerzt-3h", "vacation_cost")
    # RB urlaub-halber-feiertag
    t = Tenant("Bayern")
    t.special[(12, 24)] = ("half_day", F(4), True)
    p = person(t, Contract.even(40))
    t.book_absence(p, date(2026, 12, 24), None, VACATION)
    assert t.vacation(p, 2026)["used_days"] == v("urlaub-halber-feiertag", "used")


def test_8_4_vollzeitwoche_mit_halbtag():
    t = Tenant("Bayern")
    t.special[(12, 24)] = ("half_day", F(4), True)
    p = person(t, Contract.even(40))
    t.book_absence(p, date(2026, 12, 22), date(2026, 12, 24), VACATION)
    assert t.vacation(p, 2026)["used_days"] == F("2.5")


def test_9_3_betriebsferien_halbtag_und_verkuerzt():
    for mode, hours in [("half_day", 4), ("max_hours", 3)]:
        t = Tenant("Bayern")
        t.special[(12, 24)] = (mode, F(3), True)
        p = person(t, Contract.even(40))
        cl = R.Closure("c1", "Weihnachten", date(2026, 12, 24), date(2026, 12, 24), True)
        t.closures.append(cl)
        t.book_closure(cl)
        a = p.absences[0]
        assert a.hours == hours and a.half is False and t.vacation(p, 2026)["used_days"] == F("0.5")
        assert t.day_soll(p, a.d) == 0


def test_9_4_betriebsferien_aufteilung():
    for flag, types, rest in [(True, [VACATION] * 3 + [OVERTIME] * 2, 0), (False, [VACATION] * 5, -2)]:
        t = Tenant("Bayern")
        t.flag314 = flag
        p = person(t, Contract.even(40, vacation_days=F(3)))
        cl = R.Closure("c1", "Sommer", date(2026, 8, 3), date(2026, 8, 7), True)
        t.closures.append(cl)
        t.book_closure(cl)
        assert [a.type for a in sorted(p.absences, key=lambda a: a.d)] == types
        assert t.vacation(p, 2026)["remaining_days"] == rest
        s, i, _ = t.range_values(p, date(2026, 8, 3), date(2026, 8, 7))
        if flag:
            assert i - s == v("betriebsferien-konto", "konto")
        else:
            assert rest == v("betriebsferien-aus", "rest")
    labels = [v(f"betriebsferien-{k}", "buchung") for k in ("mo", "di", "mi", "do", "fr")]
    assert labels == ["Urlaub"] * 3 + ["Überstundenausgleich"] * 2


# ---------------- §10 Minijob ------------------------------------------------
def test_10_1_mindestlohn():
    assert R.minimum_wage(date(2026, 1, 1)) == F(str(v("minijob-mindestlohn-2026", "wage")))
    assert R.minimum_wage(date(2027, 1, 1)) == F(str(v("minijob-mindestlohn-2027", "wage")))
    assert R.minimum_wage(date(2025, 6, 1)) == F("12.82")


def test_10_2_fuenfzig_prozent():
    agreed = R.milog_agreed(F(10))
    plus, cap, warn = R.milog_account_50(F(66), agreed)
    assert q(agreed) == q(F(str(v("minijob-50", "agreed"))))
    assert q(cap) == q(F(str(v("minijob-50", "cap")))) and q(plus) == q(F(str(v("minijob-50", "account"))))
    assert warn and v("minijob-50", "warning") == "ja"


def test_10_3_fifo():
    _, age, st, _ = R.settlement_aging([((2025, 10), F(5)), ((2025, 11), F(-2))], now=(2026, 12))
    assert age == 14 and st == "overdue"
    _, age, st, _ = R.settlement_aging([((2025, 10), F(5)), ((2025, 11), F(-5)), ((2026, 1), F(1))], now=(2026, 12))
    assert age == 11 and st == "soon"


def test_10_3_uebertrag():
    six = [((2025, 1), F(6))]
    # Beispiel +6 h aus 01/2025: mit und ohne Abschluss gleich
    for co in (None, {2026: (F(6), "year_closing")}):
        assert R.settlement_aging(six, now=(2026, 1), carryovers=co) == ((2025, 1), 12, "soon", 0)
        assert R.settlement_aging(six, now=(2026, 2), carryovers=co) == ((2025, 1), 13, "overdue", 0)
    ten = {2026: (F(10), "year_closing")}
    assert R.settlement_aging(six, now=(2026, 2), carryovers=ten) == ((2025, 1), 13, "overdue", 4)
    # niedriger: jüngste zuerst kürzen
    two = [((2025, 1), F(6)), ((2025, 11), F(3))]
    assert R.settlement_aging(two, now=(2026, 2), carryovers={2026: (F(6), "year_closing")}) == ((2025, 1), 13, "overdue", 0)
    # Handeintrag: gleich dem errechneten Konto → Alter aus den Monaten, abweichend → Neuanfang
    assert R.settlement_aging(six, now=(2026, 2), carryovers={2026: (F(6), "manual")}, year_end={2025: F(6)})[2] == "overdue"
    assert R.settlement_aging(six, now=(2026, 2), carryovers={2026: (F(5), "manual")}, year_end={2025: F(6)}) == ((2025, 12), 2, "unknown", 5)
    # Alter unbekannt: ab dem 13. Monat nach dem jüngsten möglichen Entstehungsmonat sicher überfällig
    alt = {2025: (F(6), "manual")}
    assert R.settlement_aging([], now=(2025, 12), carryovers=alt) == ((2024, 12), 12, "unknown", 6)
    assert R.settlement_aging([], now=(2026, 1), carryovers=alt) == ((2024, 12), 13, "overdue", 0)


def minijob(t, first=None):
    c = Contract.daily([5, 0, 0, 0, 0], milog=True, agreed=F(40), fixed=True, vacation_days=F(6))
    return person(t, c, first=first)


def test_minijob_fix_eintritt():
    t = Tenant("Bayern")
    p = minijob(t, first=date(2026, 4, 16))
    s, i = t.fixed_month(p, 2026, 4)
    assert s == v("minijob-fix-eintritt", "soll")


def test_15_1_feiertag():
    t = Tenant("Bayern")
    t.fixed_fill = False
    p = minijob(t)
    mondays = [date(2026, 4, d) for d in (6, 13, 20, 27)]
    assert t.is_holiday(mondays[0])
    for d, (s, e, b) in zip(mondays[1:], [("08:00", "19:30", 30), ("08:00", "19:30", 30), ("08:00", "19:30", 30)]):
        add_entry(t, p, d, s, e, b)
    s, i = t.fixed_month(p, 2026, 4)
    assert s == 40 and i == 38 and i - s == -2


def test_ber_10_5_freier_sondertag_wie_feiertag():
    """BER §10.5: 40 h fest, donnerstags 4 h, 24./31.12.2026 „Frei“ → Soll 40, Gutschrift 8."""
    for cav in (True, False):
        t = Tenant("Bayern")
        t.special[(12, 24)] = t.special[(12, 31)] = ("free", F(4), cav)
        p = person(t, Contract.daily([0, 0, 0, 4, 0], milog=True, agreed=F(40), fixed=True))
        assert t.fixed_month(p, 2026, 12) == (F(40), F(8))


def test_15_2_unbezahlt():
    t = Tenant("Bayern")
    p = minijob(t)
    mondays = [date(2026, 6, d) for d in (1, 8, 15, 22, 29)]
    t.book_absence(p, mondays[0], None, OTHER)
    for d, e in zip(mondays[1:], ["16:45", "16:45", "16:45", "16:45"]):
        add_entry(t, p, d, "08:00", e, 0)
    s, i = t.fixed_month(p, 2026, 6)
    assert s == 35 and i == 35


# ---------------- §11 Jahresabschluss -------------------------------------------
def test_11_jahresabschluss():
    t = Tenant("Bayern", today=date(2026, 3, 1))
    p = person(t, Contract.even(40), first=date(2025, 1, 1))
    t.book_absence(p, date(2025, 6, 2), date(2025, 6, 5), VACATION)   # 4 Tage
    # Saldo 2025 = +1 h: ein Tag mit 1 h Mehrarbeit, sonst Soll durch Einträge gedeckt
    for d in R.daterange(date(2025, 1, 1), date(2025, 12, 31)):
        if t.day_soll(p, d) > 0:
            add_entry(t, p, d, "08:00", "16:30", 30)
    add_entry(t, p, date(2025, 3, 1), "08:00", "09:00")        # Samstag +1 h
    t.year_closing(2025)
    assert p.carry[2026][0] == v("abschluss-erster-lauf", "overtime")
    assert p.carry[2026][1] == v("abschluss-erster-lauf", "vacation")
    add_entry(t, p, date(2025, 3, 8), "08:00", "09:00")        # nachträgliche Änderung +1 h
    t.year_closing(2025)
    assert p.carry[2026][0] == v("abschluss-zweiter-lauf", "overtime")
    assert p.carry[2026][1] == v("abschluss-zweiter-lauf", "vacation")


# ---------------- Feiertage (Kalender) ---------------------------------------------
def test_ostern_und_feiertage():
    assert R.easter(2024) == date(2024, 3, 31) and R.easter(2025) == date(2025, 4, 20)
    assert R.easter(2026) == date(2026, 4, 5) and R.easter(2027) == date(2027, 3, 28)
    assert date(2025, 11, 19) in R.holidays_for("Sachsen", 2025)       # Buß- und Bettag
    assert date(2024, 11, 20) in R.holidays_for("Sachsen", 2024)
    assert date(2026, 9, 20) in R.holidays_for("Thüringen", 2026)
    assert date(2026, 3, 8) in R.holidays_for("Mecklenburg-Vorpommern", 2026)
    assert date(2026, 10, 31) in R.holidays_for("Niedersachsen", 2026)
    assert date(2026, 10, 31) not in R.holidays_for("Hessen", 2026)
    assert date(2026, 6, 4) in R.holidays_for("Saarland", 2026)


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-q"]))


# ---------------- weitere Doku-Beispiele ----------------
def test_ber_8_2_stadtfest_nachtraeglicher_feiertag():
    """BER §8.2: Urlaub Mo–Fr 07.–11.06.2027, danach eigener Feiertag Mi 09.06. -> 4 statt 5 Tage."""
    t = Tenant("Bayern")
    p = person(t, Contract.even(40), first=date(2026, 1, 1))
    t.book_absence(p, date(2027, 6, 7), date(2027, 6, 11), VACATION)
    assert t.vacation(p, 2027)["used_days"] == 5
    t.set_custom_holidays({date(2027, 6, 9): "Stadtfest"})
    assert t.vacation(p, 2027)["used_days"] == 4
    assert t.day_soll(p, date(2027, 6, 9)) == 0


def test_ber_8_2_free_cav_mit_urlaubszeile():
    """BER §8.2 „Zusätzlich“: free + Urlaub kostet genau 1 Tag, auch mit (halber) Urlaubszeile."""
    t = Tenant("Bayern")
    p = person(t, Contract.even(40), first=date(2026, 1, 1))
    t.book_absence(p, date(2026, 12, 24), None, VACATION, half=True)
    t.special[(12, 24)] = ("free", F(4), True)
    assert t.vacation(p, 2026)["used_days"] == 1


def test_ber_9_4_privaturlaub_nach_betriebsferien():
    """BER §9.4: Anspruch 12, Sommerpause 02.–13.08.2027, danach Privaturlaub 08.–12.03. -> angenommen,
    7 × Urlaub + 3 × Überstundenausgleich, Rest 0."""
    for order in ("closure_first", "private_first"):
        t = Tenant("Bayern")
        t.flag314 = True
        p = person(t, Contract.even(40, vacation_days=F(12)), first=date(2026, 1, 1))
        cl = R.Closure("c1", "Sommerpause", date(2027, 8, 2), date(2027, 8, 13), True)
        if order == "private_first":
            t.book_absence(p, date(2027, 3, 8), date(2027, 3, 12), VACATION)
        t.closures.append(cl)
        t.book_closure(cl)
        if order == "closure_first":
            assert t.vacation(p, 2027)["remaining_days"] == 2
            t.book_absence(p, date(2027, 3, 8), date(2027, 3, 12), VACATION)
        ct = [a.type for a in sorted(p.absences, key=lambda a: a.d) if a.closure_id]
        assert ct == [VACATION] * 7 + [OVERTIME] * 3, (order, ct)
        assert t.vacation(p, 2027)["remaining_days"] == 0
        try:
            t.book_absence(p, date(2027, 4, 5), date(2027, 4, 14), VACATION)   # 8 Tage: 5 + 8 > 12
            assert False, "über Jahresanspruch muss sperren"
        except R.Booking400:
            pass


def test_ber_10_5_wochen_festes_soll():
    """BER §10.5: 60 h vereinbart, Mo–Fr je 4 h, Mo–Fr 13.–17.07.2026 unbezahlt -> Wochen
    9,68 / 3,22 / 3,87 / 13,55 / 9,68 = 40,00 h."""
    t = Tenant("Bayern")
    c = Contract.daily([4, 4, 4, 4, 4], milog=True, agreed=F(60), fixed=True, vacation_days=F(30))
    p = person(t, c, first=date(2026, 1, 1))
    t.book_absence(p, date(2026, 7, 13), date(2026, 7, 17), OTHER)
    s, i = t.fixed_month(p, 2026, 7)
    assert s == 40
    weeks = []
    for mo in (date(2026, 6, 29), date(2026, 7, 6), date(2026, 7, 13), date(2026, 7, 20), date(2026, 7, 27)):
        a, b = max(mo, date(2026, 7, 1)), min(mo + timedelta(6), date(2026, 7, 31))
        s, i, pf = t.range_values(p, a, b)
        weeks.append(s)
    assert [str(q(w)) for w in weeks] == ["9.68", "3.23", "3.87", "13.55", "9.68"] or \
        [str(q(w)) for w in weeks] == ["9.68", "3.22", "3.87", "13.55", "9.68"], [str(q(w)) for w in weeks]
    assert sum(weeks) == 40


def test_mischtag_eintrag_gekuerzt():
    """BER TZ-E „Jede andere Änderung …“: Tagessoll 8 h, Eintrag 08–14, Krank mit Gutschrift 2 h,
    Ende auf 09:00 korrigiert -> Krank 7 h; Eintrag gelöscht -> 8 h; wieder 08–14 -> 2 h."""
    t = Tenant("Bayern")
    p = person(t, Contract.even(40), first=date(2026, 1, 1))
    d = date(2026, 6, 10)
    e = t.add_entry(p, Entry(None, d, hm("08:00"), hm("14:00"), 0))
    (a,) = t.book_absence(p, d, None, SICK, keep=True)
    assert a.hours == 2
    t.edit_entry(p, e, raw_e=hm("09:00"))
    assert a.hours == 7 and t.day_ist(p, d) - t.day_soll(p, d) == 0
    t.delete_entry(p, e)
    assert a.hours == 8
    t.add_entry(p, Entry(None, d, hm("08:00"), hm("14:00"), 0))
    assert a.hours == 2


def test_ber_12_1_ohne_stundenzaehlung_kein_ist():
    """BER §12.1: kein Ist und kein Saldo, auch wer nie Stundenzählung hatte."""
    t = Tenant("Bayern")
    c = Contract.even(40)
    c.track = False
    p = person(t, c, first=date(2026, 1, 1))
    add_entry(t, p, date(2026, 6, 8), "08:00", "12:00")
    s, i, _ = t.month_values(p, 2026, 6)
    assert s == 0 and i == 0


# ---------------- Mindesturlaub-Hinweis und „Urlaub ergänzen“ (BER §8.1/§8.1.1) ----------------
def _mw(first=None, last=None, vac=20, c=None, year=2026):
    t = Tenant("Bayern", today=date(2026, 12, 25))
    p = person(t, c or Contract.even(40, vacation_days=F(vac)), first=first, last=last)
    return t, p, t.statutory_warning(p, year), t.entitlement(p, year)


def test_ber_8_1_1_tabelle_mindesturlaub():
    """BER §8.1.1 Tabelle (5-Tage-Woche)."""
    cases = [  # first, last, Vertrag, PraxisZeit, Gesetz, fehlen (None = kein Hinweis)
        (date(2026, 2, 1), None, 20, "18.3", "20", "1.7"),
        (date(2026, 6, 30), None, 30, "15.1", "20", "4.9"),
        (date(2026, 7, 1), None, 30, "15.0", "10", None),
        (date(2026, 9, 1), None, 20, "6.7", "7", "0.3"),
        (date(2020, 1, 1), date(2026, 6, 30), 20, "10.0", "10", None),
        (date(2020, 1, 1), date(2026, 7, 1), 20, "10.1", "20", "9.9"),
        (date(2020, 1, 1), date(2026, 8, 31), 20, "13.3", "20", "6.7"),
        (date(2026, 3, 1), date(2026, 7, 31), 20, "8.3", "8.3", None),       # Rundung, kein Hinweis
        (date(2020, 1, 1), date(2026, 2, 28), 20, "3.3", "3.3", None),       # neue Tabellenzeile
        (None, None, 15, "15", "20", "5"),
    ]
    for first, last, vac, pz, law, miss in cases:
        t, p, w, ent = _mw(first, last, vac)
        assert ent == F(pz), (first, last, ent)
        v, _ = t.statutory_minimum(p, 2026)
        assert F(R.q(v, 1)) == F(law), (first, last, v)      # kaufmännisch
        if miss is None:
            assert w is None, (first, last, w)
        else:
            assert w and w["missing_days"] == F(miss), (first, last, w)


def math_ceil10(v):
    import math
    return F(math.ceil(v * 10), 10)


def test_mindesturlaub_eigene_grenzfaelle():
    """Eigene Rechnung nach BUrlG/BAG (nicht aus BER): 02.07. Teilurlaub 5/12; Fristen ab Eintrittstag (§ 188 BGB);
    3-/4-Tage-Woche; 0 Stunden kein Hinweis; ergänzter Urlaub hebt den Hinweis auf."""
    t, p, w, _ = _mw(date(2026, 7, 2), None, 30)
    assert t.statutory_minimum(p, 2026) == (F(25, 3), "a")           # 5 volle Monate (02.07.–01.12.)
    t, p, w, _ = _mw(date(2026, 3, 15), date(2026, 8, 14), 20)        # W = 14.09. > Austritt → b, 5 volle Monate
    assert t.statutory_minimum(p, 2026) == (F(25, 3), "b")
    t, p, w, _ = _mw(date(2026, 3, 15), date(2026, 8, 13), 20)        # 4 volle Monate → 6,67 → 7
    assert t.statutory_minimum(p, 2026) == (F(7), "b")
    t, p, w, _ = _mw(None, None, 10, c=Contract.even(24, wdpw=3, vacation_days=F(10)))
    assert w["statutory_days"] == 12 and w["missing_days"] == 2
    t, p, w, _ = _mw(None, None, 16, c=Contract.daily([8, 8, 0, 8, 8], vacation_days=F(16)))
    assert w is None and t.statutory_minimum(p, 2026)[0] == 16
    t, p, w, _ = _mw(None, None, 0, c=Contract.even(0, vacation_days=F(0)))
    assert w is None
    t, p, w, ent = _mw(date(2026, 2, 1), None, 20)
    p.supp[2026] = F(17, 10)
    assert t.entitlement(p, 2026) == 20 and t.statutory_warning(p, 2026) is None
    assert t.vacation(p, 2026)["budget_days"] == 20 and t.vacation(p, 2027)["budget_days"] == 20


# ---------------- #314-Neuaufteilung nach Budgetänderungen (BER §9.4 „Budget-Änderungen“) ----
import itertools  # noqa: E402

R4_OPS = ("taken", "supp_add", "supp_remove", "vac_days", "carry", "closing", "closing_delete", "window")


def _r4_state(op, order, flag=True):
    t = Tenant("Bayern", today=date(2026, 12, 25))
    t.flag314 = flag
    first = date(2025, 1, 1)
    p = person(t, Contract.even(40, vacation_days=F(12)), first=first)
    cl = R.Closure("c1", "Sommer", date(2026, 8, 3), date(2026, 8, 14), True)
    if op == "supp_remove":
        t.set_supplement(p, 2026, F(4))
    if op == "closing_delete":
        t.book_absence(p, date(2025, 3, 3), date(2025, 3, 7), VACATION)       # Rest 2025 = 7
        t.year_closing(2025)

    def do(step):
        if step == "closure":
            t.closures.append(cl)
            t.book_closure(cl)
        elif step == "private":
            t.book_absence(p, date(2026, 6, 1), date(2026, 6, 3), VACATION, skip_budget=True)
        elif op == "supp_add":
            t.set_supplement(p, 2026, F(5, 2))
        elif op == "taken":
            t.set_taken_before(p, 2026, F(5, 2))
        elif op == "supp_remove":
            t.set_supplement(p, 2026, F(0))
        elif op == "vac_days":
            t.add_change(p, date(2026, 4, 1), Contract.even(40, vacation_days=F(6)))
        elif op == "carry":
            t.set_carry(p, 2026, F(0), F(3))
        elif op == "closing":
            t.year_closing(2025)
        elif op == "closing_delete":
            t.delete_year_closing(2025)
        elif op == "window":
            t.set_window(p, first=date(2026, 5, 1))
    for st in order:
        do(st)
    return ([(a.d, a.type) for a in sorted(p.absences, key=lambda a: a.d)], t.vacation(p, 2026)["remaining_days"])


def test_budget_resplit_reihenfolge():
    """Jeder Budget-Schreibweg: alle 6 Reihenfolgen (Schließung, Privaturlaub, Budgetänderung) ergeben
    dieselben Buchungen und denselben Rest; mit #314 nie Urlaub ins Minus durch die Schließung."""
    for op in R4_OPS:
        res = {o: _r4_state(op, o) for o in itertools.permutations(("closure", "private", "budget"))}
        assert len(set(map(repr, res.values()))) == 1, (op, res)
        rows, rest = next(iter(res.values()))
        assert rest >= 0 or op == "window" and rest >= -3, (op, rest)


def test_ber_8_4_urlaub_ueber_den_jahreswechsel():
    """BER §8.4 (#627): Rest 2026 = 3 zählt 2027 vorläufig mit und lässt sich nicht zweimal verplanen;
    vor und nach dem Jahresabschluss gelten dieselben Grenzen."""
    t = Tenant("Bayern", today=date(2026, 12, 16))
    p = person(t, Contract.even(40, vacation_days=F(30)), first=date(2020, 1, 1))
    t.set_carry(p, 2026, F(0), F(-27))
    limits = lambda: (t.vacation_limit(p, 2026), t.vacation_limit(p, 2027))
    assert limits() == (3, 33)
    try:
        t.book_absence(p, date(2026, 12, 28), date(2027, 1, 5), VACATION)      # 4 Tage in 2026
        assert False, "2026 reicht nicht"
    except R.Booking400:
        pass
    t.book_absence(p, date(2026, 12, 28), date(2026, 12, 29), VACATION)
    t.book_absence(p, date(2027, 1, 5), None, VACATION)
    assert limits() == (1, 30)
    t.book_absence(p, date(2027, 2, 1), date(2027, 3, 12), VACATION)           # 30 Tage
    assert limits() == (0, 0)
    t.year_closing(2026)
    assert limits() == (0, 0) and t.vacation(p, 2027)["remaining_days"] == 0


def test_ber_8_4_jahreswechsel_aendert_keine_grenze():
    """BER §8.4: 2025 (Rest 5) und 2026 (33 von 30) offen, 27 Tage 2027: am 31.12. wie am 01.01. dieselben Grenzen.
    Wer erst 2027 angelegt wurde, bekommt aus 2026 nichts, auch nicht mit der Angabe 0."""
    for today in (date(2026, 12, 31), date(2027, 1, 1)):
        t = Tenant("Bayern", today=today)
        p = person(t, Contract.even(40, vacation_days=F(30)), first=date(2025, 1, 1))
        p.created = date(2025, 1, 2)
        for start, days in ((date(2025, 3, 3), 25), (date(2026, 1, 12), 33), (date(2027, 1, 11), 27)):
            t.book_absence(p, start, start + timedelta(days=days // 5 * 7 + days % 5 - 1), VACATION, skip_budget=True)
        assert (t.vacation_limit(p, 2026), t.vacation_limit(p, 2027)) == (2, 3)
    p.created = date(2027, 1, 11)
    t.set_taken_before(p, 2026, F(0))
    assert t.provisional_carry(p, 2027) == 0


def test_ber_8_4_verplante_tage_und_schliesstage():
    """BER §8.4: umwandelbare Schließtage zählen nicht, sobald ein Tag für das Folgejahr verplant ist;
    zwei Jahre weiter verplante Tage zählen im Folgejahr wie Verbrauch."""
    t = Tenant("Bayern", today=date(2026, 12, 16))
    t.flag314 = True
    p = person(t, Contract.even(40, vacation_days=F(30)), first=date(2020, 1, 1))
    t.set_carry(p, 2026, F(0), F(-27))
    cl = R.Closure("c1", "Winter", date(2026, 12, 21), date(2026, 12, 22), True)
    t.closures.append(cl)
    t.book_closure(cl)
    assert t.vacation_limit(p, 2026) == 3
    t.book_absence(p, date(2027, 2, 1), date(2027, 3, 15), VACATION)           # 31 Tage, einer aus 2026
    assert (t.vacation_limit(p, 2026), t.vacation_limit(p, 2027)) == (0, 0)

    t = Tenant("Bayern", today=date(2027, 1, 4))
    p = person(t, Contract.even(40, vacation_days=F(30)), first=date(2020, 1, 1))
    p.created = date(2026, 1, 2)
    t.set_carry(p, 2026, F(0), F(-27))
    t.book_absence(p, date(2027, 2, 1), date(2027, 2, 26), VACATION)           # 20 Tage
    t.book_absence(p, date(2028, 1, 10), date(2028, 2, 25), VACATION, skip_budget=True)   # 35 Tage
    assert [t.vacation_limit(p, y) for y in (2026, 2027, 2028)] == [3, 8, 5]
    t.book_absence(p, date(2027, 6, 7), date(2027, 6, 16), VACATION)           # 8 Tage
    assert [t.vacation_limit(p, y) for y in (2026, 2027)] == [0, 0]


def test_urlaub_vor_dem_start():
    """BER §8.2.1: Anspruch 30, 12,5 Tage vor dem Start, 5 gebucht → Rest 12,5; Verbrauch, keine Kürzung.
    #314 (Budget 12): 2,5 Tage vor dem Start gehen vor den Schließtagen ab (9 → 6 Urlaub, 0,5 bleibt)."""
    t = Tenant("Bayern", today=date(2026, 12, 25))
    p = person(t, Contract.even(40, vacation_days=F(30)), first=date(2025, 1, 1))
    t.book_absence(p, date(2026, 6, 8), date(2026, 6, 12), VACATION, skip_budget=True)
    assert t.recorded_from_start(p, 2026)           # Urlaub vor dem Anlegen gebucht
    assert not t.recorded_from_start(p, 2025)       # nichts bekannt -> wird gefragt
    t.set_taken_before(p, 2025, F(0))
    assert t.recorded_from_start(p, 2025)           # geprüfte 0 genügt
    t.set_taken_before(p, 2026, F(25, 2))
    a = t.vacation(p, 2026)
    assert (a["entitlement_days"], a["booked_days"], a["used_days"], a["remaining_days"]) == (30, 5, F(35, 2), F(25, 2))
    assert a["used_hours"] == 140
    rows, rest = _r4_state("taken", ("private", "closure", "budget"))
    assert [ty for d, ty in rows if d.month == 8].count(OVERTIME) == 4 and rest == F(1, 2)


def test_budget_resplit_beispiel():
    """Budget 12, Privaturlaub 3 → 9 Schließtage Urlaub, 1 Überstundenausgleich; +2,5 ergänzt → 10 Urlaub;
    Jahresabschluss 2025 mit Rest 12 → alle 10 Urlaub; Übertrag von Hand 0 → wieder 9/1."""
    rows, rest = _r4_state("carry", ("private", "closure"))
    assert [ty for d, ty in rows if d.month == 8].count(OVERTIME) == 1 and rest == 0
    rows, rest = _r4_state("supp_add", ("private", "closure", "budget"))
    assert [ty for d, ty in rows if d.month == 8].count(OVERTIME) == 0 and rest == F(3, 2)
    rows, rest = _r4_state("closing", ("private", "closure", "budget"))
    assert [ty for d, ty in rows if d.month == 8].count(OVERTIME) == 0 and rest == 11


def test_abgeschlossenes_jahr_bleibt():
    """Budgetänderung in einem abgeschlossenen Jahr teilt nicht neu auf."""
    t = Tenant("Bayern", today=date(2026, 12, 25))
    t.flag314 = True
    p = person(t, Contract.even(40, vacation_days=F(3)), first=date(2024, 1, 1))
    cl = R.Closure("c1", "Sommer", date(2025, 8, 4), date(2025, 8, 8), True)
    t.closures.append(cl)
    t.book_closure(cl)
    assert [a.type for a in sorted(p.absences, key=lambda a: a.d)].count(OVERTIME) == 2
    t.year_closing(2025)
    t.add_change(p, date(2025, 1, 1), Contract.even(40, vacation_days=F(30)))
    assert [a.type for a in p.absences].count(OVERTIME) == 2


def test_mindesturlaub_rundung():
    """Lücke < 0,05 kein Hinweis; Vorschlag = angezeigter Mindesturlaub − Anspruch (R4-D-03); Anzeige kaufmännisch."""
    t, p, w, ent = _mw(date(2026, 3, 1), date(2026, 7, 31), 20)
    assert ent == F("8.3") and w is None
    t, p, w, ent = _mw(date(2026, 9, 1), None, 20)     # 6,7 gegen 7 → 0,3
    assert w["missing_days"] == F("0.3") and w["statutory_days"] == 7
    t, p, w, ent = _mw(date(2026, 3, 1), date(2026, 7, 31), 20, c=Contract.even(40, vacation_days=F(1)))
    assert w["statutory_days"] == F("8.3") and w["missing_days"] == F("7.9")   # angezeigt 8,3 − 0,4
    # BER §8.1.1 Tabelle: Austritt 28.02., Vertrag 19 → PraxisZeit 3,2, gesetzlich 3,3 → „ja, 0,1“ (bis 1.28.2: 0,2)
    t, p, w, ent = _mw(date(2026, 1, 1), date(2026, 2, 28), 19)
    assert ent == F("3.2") and w["statutory_days"] == F("3.3") and w["missing_days"] == F("0.1")
