"""Referenzfälle zu den Runde-4-Regeln (R5-B1), für tests/test_reference_calc.py (Teil 4–6).

W  Beschäftigungsfenster über eingetragene Betriebsferien verschieben (BER §9.1, R4-B2-01/R4-B1-03): Schließtage
   nachbuchen bzw. entfernen, abgeschlossenes Jahr unverändert; je Fall ein Zwilling mit dem End-Fenster schon vor
   den Betriebsferien (Ergebnis unabhängig von der Reihenfolge).
C  Arbeitszeit-Änderung nach eingetragenen Betriebsferien (BER TZ-E, R-RF-01): neu soll-tragende Schließtage
   nachbuchen, beim Anlegen (mit Zwilling) und beim Löschen.
B  Eintritt vor die älteste Verlaufszeile (BER TZ-E, R4-B1-01): Zeile ab neuem Beginn mit dem Vertrag des bisher
   frühesten gedeckten Tages.
X  XLS-Import: Automatikpause = kleinste zulässige Pause (BER §4, R4-D-02), Spannen 5:55–11:00 je Minute, Vorschau +
   confirm, Client-Pause wird nie übernommen.
Aufruf nur aus tests/test_reference_calc.py.
"""
import io
import json
from datetime import date, datetime, timedelta
from fractions import Fraction as F

import refcalc as R
from refcalc import Closure, Contract, Entry, Person, VACATION, fmt_hm, hm
import budget_orders as B

RESULTS = B.RESULTS
rec = B.rec
NSC = [0]


def compare(run, ps, months, weeks=()):
    """Gespeicherte Werte + Monats-/Wochenberichte + Benutzerübersicht (ohne Dashboard: das meldet jede Person an)."""
    run.compare_stored(ps)
    run.compare_reports(ps, months, sorted({w - timedelta(w.weekday()) for w in weeks}))


def mk(run, name, c, first=None, last=None, closures=True, rotation=None):
    NSC[0] += 1
    p = Person(f"rw-{name}-{NSC[0]}", c, first=first, last=last, receives_closures=closures)
    p.__dict__["kind"] = name
    p.__dict__["batch"] = run.batch
    run.create_person(p, initial_rotation=rotation)
    return p


def ref_types(p, cls):
    return {a.d.isoformat(): a.type for a in p.absences if a.closure_id and any(cl.start <= a.d <= cl.end for cl in cls)}


# ---------------------------------------------------------------------------------------------------------------
W_CASES = [
    ("first_earlier_past", "even", (date(2026, 9, 1), None), (date(2026, 6, 1), None)),
    ("first_earlier_2y", "even", (date(2026, 9, 1), None), (date(2025, 3, 3), None)),
    ("first_later_past", "even", (date(2025, 1, 1), None), (date(2026, 8, 10), None)),
    ("last_earlier", "even", (date(2025, 1, 1), None), (date(2025, 1, 1), date(2026, 8, 6))),
    ("last_later", "even", (date(2025, 1, 1), date(2026, 7, 31)), (date(2025, 1, 1), date(2027, 3, 31))),
    ("last_remove", "even", (date(2025, 1, 1), date(2026, 7, 31)), (date(2025, 1, 1), None)),
    ("first_none_to_date", "even", (None, None), (date(2026, 8, 12), None)),
    ("daily_mwf_earlier", "mwf", (date(2026, 9, 1), None), (date(2026, 6, 1), None)),
    ("notrack_earlier", "notrack", (date(2026, 9, 1), None), (date(2026, 6, 1), None)),
    ("nonpart_earlier", "nonpart", (date(2026, 9, 1), None), (date(2026, 6, 1), None)),
]


def w_contract(kind):
    if kind in ("even", "nonpart"):
        return Contract.even(40, vacation_days=F(30))
    if kind == "mwf":
        return Contract.daily([F(8), F(0), F(8), F(0), F(8)], vacation_days=F(18))
    if kind == "notrack":
        return Contract.even(40, vacation_days=F(30), track=False)
    raise ValueError(kind)


def _closures():
    return [Closure(None, "RW Ostern25", date(2025, 4, 22), date(2025, 4, 25), True),
            Closure(None, "RW Sommer", date(2026, 8, 3), date(2026, 8, 14), True),
            Closure(None, "RW Herbst frei", date(2026, 10, 5), date(2026, 10, 9), False),
            Closure(None, "RW Feb27", date(2027, 2, 15), date(2027, 2, 19), True)]


def window_closures(run, flag):
    """Je Fall: Person + Zwilling, Betriebsferien anlegen, Fenster verschieben, vergleichen, aufräumen
    (wenige aktive Personen gleichzeitig: Sitzlimit der Testlizenz)."""
    t = run.t
    for name, kind, ini, fin in W_CASES:
        c = w_contract(kind)
        part = kind != "nonpart"
        po = mk(run, f"w{int(flag)}-{name[:12]}", c, first=ini[0], last=ini[1], closures=part)
        pt = mk(run, f"t{int(flag)}-{name[:12]}", c.copy(), first=fin[0], last=fin[1], closures=part)
        a0, b0 = date(2026, 5, 4), date(2026, 5, 8)
        if all(t.in_window(q, a0) and t.in_window(q, b0) for q in (po, pt)):
            for q in (po, pt):
                run.post_absence(q, a0, b0, VACATION)
        cls = _closures()
        for cl in cls:
            run.post_closure(cl)
        body = {}
        if fin[0] != po.first:
            body["first_work_day"] = fin[0].isoformat() if fin[0] else None
        if fin[1] != po.last:
            body["last_work_day"] = fin[1].isoformat() if fin[1] else None
        r = run.api.put(f"/admin/users/{po.id}", body)
        t.set_window(po, first=fin[0] if "first_work_day" in body else "keep",
                     last=fin[1] if "last_work_day" in body else "keep")
        added, _removed = t.last_window_rebook
        a_po, a_pt = B.app_closure_types(run, po, cls), B.app_closure_types(run, pt, cls)
        rec("W", f"{name} f={int(flag)}: Schließtage App = Referenz", json.dumps(a_po, sort_keys=True),
            json.dumps(ref_types(po, cls), sort_keys=True))
        rec("W", f"{name} f={int(flag)}: verschoben = Zwilling", json.dumps(a_po, sort_keys=True),
            json.dumps(a_pt, sort_keys=True))
        w = B.resp_warning(r) or ""
        rec("W", f"{name} f={int(flag)}: Hinweis „nachgebucht“", "ja" if "nachgebucht" in w else "nein",
            "ja" if added else "nein", note=w[:200])
        compare(run, [po, pt], [(2026, 5), (2026, 8), (2027, 2)], weeks=[date(2026, 8, 3)])
        B.finish(run, [po, pt])


def window_closed_year(run):
    """Schließung 2025 + Jahresabschluss 2025: Fenster in 2025 verschieben bucht dort nichts um, nur Hinweis."""
    t = run.t
    cls = [Closure(None, "RW C25", date(2025, 8, 4), date(2025, 8, 15), True)]
    pa = mk(run, "wc-first-earl", Contract.even(40, vacation_days=F(30)), first=date(2025, 9, 1))
    pb = mk(run, "wc-last-earl", Contract.even(40, vacation_days=F(30)), first=date(2025, 1, 1))
    for cl in cls:
        run.post_closure(cl)
    run.api.post("/admin/year-closing/2025")
    t.year_closing(2025)
    for p, body, kw in ((pa, {"first_work_day": "2025-06-02"}, dict(first=date(2025, 6, 2))),
                        (pb, {"last_work_day": "2025-08-08"}, dict(last=date(2025, 8, 8)))):
        r = run.api.put(f"/admin/users/{p.id}", body)
        t.set_window(p, **kw)
        rec("WC", f"{p.kind}: Schließtage 2025 unverändert", json.dumps(B.app_closure_types(run, p, cls), sort_keys=True),
            json.dumps(ref_types(p, cls), sort_keys=True))
        rec("WC", f"{p.kind}: Hinweis Jahresabschluss", "ja" if "Jahresabschluss" in (B.resp_warning(r) or "") else "nein", "ja")
    compare(run, [pa, pb], [(2025, 8)], weeks=[date(2025, 8, 4)])
    B.finish(run, [pa, pb])
    run.api.delete("/admin/year-closing/2025")


def contract_change_after_closures(run, flag):
    """BER TZ-E „Betriebsferien an Tagen mit neuem Soll" (R-RF-01): eine Arbeitszeit-Änderung (Anlegen und
    Löschen) nach den Betriebsferien bucht Schließtage, die neu ein Soll bekommen — gleich wie bei einem Zwilling,
    der die Änderung schon vor den Betriebsferien hatte; vergangene Tage offener Jahre eingeschlossen."""
    t = run.t
    mo_do = Contract.daily([F(8), F(8), F(8), F(8), F(0)], vacation_days=F(24))
    mo_fr = Contract.daily([F(8), F(8), F(8), F(8), F(8)], vacation_days=F(30))
    eff = date(2026, 7, 6)
    cls = _closures()
    # Anlegen: po erst Betriebsferien, dann Änderung (Freitag bekommt Soll); pt umgekehrt
    po = mk(run, f"c{int(flag)}-anlegen", mo_do.copy(), first=date(2025, 1, 1))
    pt = mk(run, f"ct{int(flag)}-anlegen", mo_do.copy(), first=date(2025, 1, 1))
    run.wh_change(pt, eff, mo_fr.copy())
    for cl in cls:
        run.post_closure(cl)
    ok = run.wh_change(po, eff, mo_fr.copy())
    rec("C", f"anlegen f={int(flag)}: Änderung angenommen", "ja" if ok else "nein", "ja")
    a_po, a_pt = B.app_closure_types(run, po, cls), B.app_closure_types(run, pt, cls)
    rec("C", f"anlegen f={int(flag)}: Schließtage App = Referenz", json.dumps(a_po, sort_keys=True),
        json.dumps(ref_types(po, cls), sort_keys=True))
    rec("C", f"anlegen f={int(flag)}: nachher = Zwilling", json.dumps(a_po, sort_keys=True),
        json.dumps(a_pt, sort_keys=True))
    compare(run, [po, pt], [(2026, 8), (2027, 2)], weeks=[date(2026, 8, 3)])
    B.finish(run, [po, pt])   # entfernt auch die Betriebsferien (App und Referenz)
    # Löschen: Änderung setzt den Freitag auf 0, danach Betriebsferien, dann Änderung löschen
    pd = mk(run, f"c{int(flag)}-loeschen", mo_fr.copy(), first=date(2025, 1, 1))
    run.wh_change(pd, eff, mo_do.copy())
    cls = _closures()
    for cl in cls:
        run.post_closure(cl)
    run.wh_delete(pd)
    rec("C", f"loeschen f={int(flag)}: Schließtage App = Referenz",
        json.dumps(B.app_closure_types(run, pd, cls), sort_keys=True), json.dumps(ref_types(pd, cls), sort_keys=True))
    rec("C", f"loeschen f={int(flag)}: Freitage gebucht",
        "ja" if any(date.fromisoformat(d).weekday() == 4 for d in B.app_closure_types(run, pd, cls)) else "nein", "ja")
    compare(run, [pd], [(2026, 8), (2027, 2)], weeks=[date(2026, 8, 3)])
    B.finish(run, [pd])


# ---------------------------------------------------------------------------------------------------------------
def app_rows(run, p):
    return sorted((x["effective_from"], round(float(x["weekly_hours"]), 4))
                  for x in run.api.get(f"/admin/users/{p.id}/working-hours-changes"))


def ref_rows(p):
    return sorted((r.eff.isoformat(), round(float(r.c.weekly), 4)) for r in p.rows)


ROT = lambda: Contract.rotation(date(2026, 7, 6), [R.RotWeek([F(8)] * 5), R.RotWeek([F(4)] * 5)],  # noqa: E731
                               vacation_days=F(30))


def _b_one(run):
    p = mk(run, "b-one", Contract.even(30, vacation_days=F(30)), first=date(2026, 3, 2))
    run.wh_change(p, date(2026, 9, 1), Contract.even(40, vacation_days=F(30)))
    return p, [date(2025, 10, 1)]


def _b_multi_rot(run):
    p = mk(run, "b-multi-rot", Contract.even(20, vacation_days=F(30)), first=date(2026, 2, 2))
    run.wh_change(p, date(2026, 4, 1), Contract.daily([F(8), F(8), F(0), F(8), F(0)], vacation_days=F(18)))
    run.wh_change(p, date(2026, 7, 6), ROT())
    return p, [date(2025, 11, 3)]


def _b_future(run):
    p = mk(run, "b-future", Contract.even(32, vacation_days=F(30)), first=date(2027, 3, 1))
    run.wh_change(p, date(2027, 6, 1), Contract.even(16, vacation_days=F(30)))
    return p, [date(2027, 1, 4)]


def _b_twice(run):
    p = mk(run, "b-twice", Contract.even(30, vacation_days=F(30)), first=date(2026, 6, 1))
    run.wh_change(p, date(2026, 9, 1), Contract.even(40, vacation_days=F(30)))
    return p, [date(2026, 3, 2), date(2025, 9, 1)]


def _b_rot_first(run):
    # R5-B1-01: Wechsel ab Eintrittstag über „Arbeitszeit anpassen“ (Basiszeile am Vortag des Eintritts)
    p = mk(run, "b-rot-first", Contract.even(30, vacation_days=F(30)), first=date(2026, 7, 6), rotation=ROT())
    return p, [date(2026, 1, 5)]


def _b_later_then(run):
    # R5-B1-01: Eintritt zuerst hinter die zweite Zeile, dann vor die älteste
    p = mk(run, "b-later-then", Contract.even(30, vacation_days=F(30)), first=date(2026, 3, 2))
    run.wh_change(p, date(2026, 4, 1), Contract.even(35, vacation_days=F(30)))
    run.api.put(f"/admin/users/{p.id}", {"first_work_day": "2026-05-04"})
    run.t.set_window(p, first=date(2026, 5, 4))
    return p, [date(2025, 12, 1)]


def first_before_oldest_row(run, regression=False):
    t = run.t
    for build in ((_b_rot_first, _b_later_then) if regression else (_b_one, _b_multi_rot, _b_future, _b_twice)):
        p, moves = build(run)
        for nf in moves:
            run.api.put(f"/admin/users/{p.id}", {"first_work_day": nf.isoformat()})
            t.set_window(p, first=nf)
            rec("B", f"{p.kind} → {nf}: Verlaufszeilen", json.dumps(app_rows(run, p)), json.dumps(ref_rows(p)))
            y, m = nf.year, nf.month
            for _ in range(3):
                mr = [r for r in run.api.get("/admin/reports/monthly", month=f"{y:04d}-{m:02d}", soll_basis="monatsende")
                      if r["user_id"] == p.id][0]
                rec("B", f"{p.kind} Soll {y}-{m:02d}", mr["target_hours"], t.month_values(p, y, m, None)[0])
                y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        B.finish(run, [p])


# ---------------------------------------------------------------------------------------------------------------
def ref_auto_pause(span):
    """BER §4 (R4-D-02): kleinste Pause, mit der § 4 besteht — eine Zeile allein am Tag, ohne Kappung."""
    if span <= 360:
        return 0
    if span <= 375:
        return 15
    if span < 390:
        return span - 360
    if span <= 570:
        return 30
    if span < 585:
        return span - 540
    return 45


def _xls_bytes(rows):
    import xlwt
    wd = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
    wb = xlwt.Workbook()
    sh = wb.add_sheet("Zeiterfassung")
    tf = xlwt.easyxf(num_format_str="hh:mm")
    for i, h in enumerate(["Datum", "Tag", "Soll", "Beginn", "Ende", "Notiz"]):
        sh.write(0, i, h)
    for r, (d, s, e) in enumerate(rows, start=1):
        base = (datetime(d.year, d.month, d.day) - datetime(1899, 12, 30)).days
        sh.write(r, 0, d.strftime("%d.%m"))
        sh.write(r, 1, wd[d.weekday()])
        sh.write(r, 2, "08:00")
        sh.write(r, 3, base + s / 1440.0, tf)
        sh.write(r, 4, base + e / 1440.0, tf)
        sh.write(r, 5, "")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _workdays(start, n, t):
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5 and not t.is_holiday(d):
            out.append(d)
        d += timedelta(1)
    return out


def xls_auto_pause(run, client):
    """client: FastAPI-TestClient (Upload als multipart über dieselben Kopfzeilen wie run.api)."""
    t = run.t
    p = mk(run, "x-even", Contract.even(40, vacation_days=F(30)), first=date(2025, 1, 1))
    spans = list(range(355, 601)) + [645, 646, 660]
    plan = list(zip(_workdays(date(2025, 1, 2), len(spans), t), spans))
    by_month = {}
    for d, sp in plan:
        by_month.setdefault((d.year, d.month), []).append((d, hm("07:00"), hm("07:00") + sp))
    span_of = dict(plan)
    for k, (y, m) in enumerate(sorted(by_month)):
        fn = f"timerec_{y}{m:02d}01_{y}{m:02d}{R.month_days(y, m):02d}_rw.xls"
        r = client.post("/api/admin/import/preview", data={"user_id": p.id}, headers=run.api.h,
                        files={"file": (fn, _xls_bytes(by_month[(y, m)]), "application/vnd.ms-excel")})
        assert r.status_code == 200, r.text
        pv = r.json()
        for e in pv["entries"]:
            sp = span_of[date.fromisoformat(e["date"])]
            skip = sp - ref_auto_pause(sp) > 600
            rec("X", f"{e['date']} Spanne {fmt_hm(sp)}: übersprungen", "ja" if e.get("skip_reason") else "nein",
                "ja" if skip else "nein")
            if not skip:
                rec("X", f"{e['date']} Spanne {fmt_hm(sp)}: Pause Vorschau", e["break_minutes"], ref_auto_pause(sp), tol=0)
        sent = []
        for i, e in enumerate(pv["entries"]):
            x = {kk: e[kk] for kk in ("date", "start_time", "end_time", "break_minutes", "note", "has_conflict",
                                       "arbzg_warnings", "raw_start_time", "raw_end_time")}
            if k % 2 == 1:                       # jeder zweite Monat: Client schickt eine falsche Pause
                x["break_minutes"] = 0 if i % 2 == 0 else x["break_minutes"] + 60
            sent.append(x)
        run.api.post("/admin/import/confirm", {"user_id": p.id, "overwrite": False, "entries": sent, "filename": fn})
    for x in run.api.get("/time-entries/", user_id=p.id, limit=500):
        d = date.fromisoformat(x["date"])
        rec("X", f"{d}: gespeicherte Pause", x["break_minutes"], ref_auto_pause(span_of[d]), tol=0)
        en = Entry(x["id"], d, hm(x["start_time"][:5]), hm(x["end_time"][:5]), x["break_minutes"])
        t.add_entry(p, en)
        run.cmp_entry(p, en, x)
    compare(run, [p], sorted(by_month)[::2])
    B.finish(run, [p])
