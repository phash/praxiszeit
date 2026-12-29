"""Neuaufteilung der Betriebsferien (#314, „Überzählige Betriebsferien als Überstundenabbau“) nach jeder
Änderung des Urlaubsbudgets, in mehreren Reihenfolgen (BERECHNUNGEN §9.4).

Je Budget-Schreibweg (Urlaub ergänzen/ändern/entfernen, Urlaubstage per Arbeitszeit-Änderung anlegen/löschen,
manueller Übertrag, Jahresabschluss anlegen/löschen, erster/letzter Arbeitstag) eine Person mit Budget 12,
Privaturlaub 01.–03.06.2026 und Betriebsferien 03.–14.08.2026; verglichen werden Typ je Schließtag, Rest und
Budget 2025–2027 sowie der Hinweis „Betriebsferien neu aufgeteilt“.
"""
import json
import types
from datetime import date, timedelta
from fractions import Fraction as F

from refcalc import Closure, Contract, Person, VACATION
import driver as D

RESULTS = []
TAG = "x"
NSC = [0]


def base_cfg(state="Bayern", **kw):
    cfg = {"state": state, "dec24": ("working_day", F(4), True), "dec31": ("working_day", F(4), True),
           "grace": 15, "flag314": False, "reduced": []}
    cfg.update(kw)
    return cfg


def rec(case, what, app, ref, note="", tol=F(6, 1000)):
    try:
        ok = abs(F(str(app)) - F(ref)) <= tol
    except Exception:
        ok = str(app) == str(ref)
    RESULTS.append({"case": case, "what": what, "app": app, "ref": float(ref) if isinstance(ref, F) else ref,
                    "ok": ok, "note": note})
    return ok


def overview(run, p, y):
    return [r for r in run.api.get("/admin/users-overview", year=y) if r["user_id"] == p.id][0]


def full_compare(run, ps, months, weeks=(), journal_months=()):
    """Alle Flächen wie im Zufallslauf, aber für feste Monate/Wochen."""
    run.compare_stored(ps)
    wk = sorted({w - timedelta(w.weekday()) for w in weeks})
    run.compare_reports(ps, months, wk)
    run.compare_dashboard(ps)
    t = run.t
    for p in ps:
        t.freeze(p)
        for (y, m) in journal_months:
            j = run.api.get(f"/admin/users/{p.id}/journal", year=y, month=m, include_health_data="true")
            fixed = t.month_fixed(p, y, m)
            for day in j["days"]:
                d = date.fromisoformat(day["date"])
                if not fixed:
                    run.cmp("journal.day.target", p, str(d), day["target_hours"], t.day_soll(p, d))
                    run.cmp("journal.day.actual", p, str(d), day["actual_hours"], t.day_ist(p, d))
            s, i, _ = t.month_values(p, y, m, None)
            run.cmp("journal.month.target", p, f"{y}-{m}", j["monthly_summary"]["target_hours"], s)
            run.cmp("journal.month.actual", p, f"{y}-{m}", j["monthly_summary"]["actual_hours"], i)
        t.thaw(p)


def finish(run, ps):
    for p in ps:
        try:
            run.api.delete(f"/admin/users/{p.id}")
            run.api.post(f"/admin/users/{p.id}/toggle-hidden")
        except Exception:
            pass
        p.active = False
    for cl in list(run.t.closures):
        try:
            run.api.delete(f"/company-closures/{cl.id}")
        except Exception:
            pass
        run.t.remove_closure(cl)
    for y in range(2022, 2030):
        for h in run.api.get("/holidays/", year=y):
            if h["is_custom"]:
                run.api.delete(f"/holidays/{h['id']}")
    run.flush_summary()
    unexpl = {k: v for k, v in run.mism.items() if "~" not in k}
    RESULTS.append({"case": f"Q{run.batch}", "what": "Treiber-Vergleich aller Flächen", "app": dict(run.mism),
                    "ref": run.stats["compared"], "ok": not unexpl, "note": "Rohabweichungen"})


def mk(run, name, c, first=None, last=None):
    NSC[0] += 1
    p = Person(f"rb-{name}-{TAG}{NSC[0]}", c, first=first, last=last)
    p.__dict__["kind"] = name
    p.__dict__["batch"] = run.batch
    run.create_person(p)
    return p


def types_of(p, years=(2025, 2026, 2027)):
    return {a.d.isoformat(): a.type for a in p.absences if a.closure_id and a.d.year in years}


def app_closure_types(run, p, cls):
    out = {}
    for y in sorted({y for cl in cls for y in range(cl.start.year, cl.end.year + 1)}):
        for x in run.api.get("/absences/", user_id=p.id, year=y, limit=500):
            if any(cl.start.isoformat() <= x["date"] <= cl.end.isoformat() for cl in cls):
                out[x["date"]] = x["type"]
    return out


def resp_warning(r):
    if isinstance(r, dict):
        w = r.get("warning")
        if w:
            return w
        for k in ("warnings",):
            if isinstance(r.get(k), list):
                return " | ".join(str(x.get("text", x)) if isinstance(x, dict) else str(x) for x in r[k])
    if isinstance(r, list):
        return " | ".join(str(x.get("warning") or "") for x in r if isinstance(x, dict))
    return ""


def scenario(run, op, order, flag, full=True):
    """Eine Person, Budget 12, Privaturlaub 01.–03.06.2026 (3 Tage), Betriebsferien 03.–14.08.2026 (10 Arbeitstage)."""
    t = run.t
    case = f"S {op} flag={int(flag)} {'>'.join(o[:3] for o in order)}"
    first, last = date(2025, 1, 1), None
    if op == "first_earlier":
        first = date(2026, 5, 1)
    if op in ("last_cross", "last_remove"):
        last = date(2027, 3, 31) if op == "last_cross" else date(2026, 9, 30)
    p = mk(run, op[:10], Contract.even(40, vacation_days=F(12)), first=first, last=last)
    ps = [p]
    cls = [Closure(None, f"Sommer {NSC[0]}", date(2026, 8, 3), date(2026, 8, 14), True)]
    if op == "closed_contract":
        cls.insert(0, Closure(None, f"Sommer 2025 {NSC[0]}", date(2025, 8, 4), date(2025, 8, 15), True))
    warn_ok = []
    did_closing = [False]

    def api_closing(y):
        r = run.api.post(f"/admin/year-closing/{y}")
        t.year_closing(y)
        did_closing[0] = True
        return r

    # Vorbereitung je Weg (vor allen Reihenfolge-Schritten)
    if op in ("supp_change", "supp_remove"):
        run.api.put(f"/admin/users/{p.id}/vacation-supplements/2026", {"days": 4, "note": "Nachtrag"})
        t.set_supplement(p, 2026, F(4))
    if op == "taken_remove":
        run.api.put("/admin/vacation-start/2026", {"items": [{"user_id": p.id, "taken_before_days": 4}]})
        t.set_taken_before(p, 2026, F(4))
    if op == "carry_down":
        run.api.put(f"/admin/users/{p.id}/carryovers/2026", {"overtime_hours": 0, "vacation_days": 5})
        t.set_carry(p, 2026, F(0), F(5))
    if op == "vac_days_delete":
        run.wh_change(p, date(2026, 4, 1), Contract.even(40, vacation_days=F(6)))
    if op in ("closing", "closing_delete", "closed_contract"):
        run.post_absence(p, date(2025, 3, 3), date(2025, 3, 7), VACATION)        # Rest 2025 = 7
    if op == "closed_contract":
        run.post_closure(cls[0])
    if op in ("closing_delete", "closed_contract"):
        api_closing(2025)

    def budget():
        before = types_of(p)
        if op == "supp_add":
            r = run.api.put(f"/admin/users/{p.id}/vacation-supplements/2026", {"days": 2.5, "note": "Nachtrag"})
            t.set_supplement(p, 2026, F(5, 2))
        elif op == "supp_change":
            r = run.api.put(f"/admin/users/{p.id}/vacation-supplements/2026", {"days": 0.5, "note": "Nachtrag"})
            t.set_supplement(p, 2026, F(1, 2))
        elif op == "supp_remove":
            r = run.api.put(f"/admin/users/{p.id}/vacation-supplements/2026", {"days": 0})
            t.set_supplement(p, 2026, F(0))
        elif op in ("taken", "taken_remove"):      # Urlaub vor dem Start (BER §8.2.1)
            days = F(5, 2) if op == "taken" else None
            r = run.api.put("/admin/vacation-start/2026", {"items": [
                {"user_id": p.id, "taken_before_days": None if days is None else float(days)}]})
            t.set_taken_before(p, 2026, days)
        elif op in ("vac_days", "vac_days_up", "vac_days_prev", "closed_contract"):
            eff = {"vac_days": date(2026, 4, 1), "vac_days_up": date(2026, 4, 1), "vac_days_prev": date(2025, 10, 1),
                   "closed_contract": date(2025, 6, 1)}[op]
            vd = F(30) if op in ("vac_days_up", "closed_contract") else F(6)
            body = {"effective_from": eff.isoformat(), **run.contract_body(Contract.even(40, vacation_days=vd)), **D.RETRO}
            r = run.api.post(f"/admin/users/{p.id}/working-hours-changes", body)
            t.add_change(p, eff, Contract.even(40, vacation_days=vd), r["id"])
        elif op == "vac_days_delete":
            row = [x for x in p.rows if x.kind == "change"][-1]
            r = run.api.delete(f"/admin/users/{p.id}/working-hours-changes/{row.id}", D.RETRO)
            t.delete_change(p, row)
        elif op == "carry":
            r = run.api.put(f"/admin/users/{p.id}/carryovers/2026", {"overtime_hours": 0, "vacation_days": 3})
            t.set_carry(p, 2026, F(0), F(3))
        elif op == "carry_down":
            r = run.api.put(f"/admin/users/{p.id}/carryovers/2026", {"overtime_hours": 0, "vacation_days": 0})
            t.set_carry(p, 2026, F(0), F(0))
        elif op == "closing":
            r = api_closing(2025)
        elif op == "closing_delete":
            r = run.api.delete("/admin/year-closing/2025")
            t.delete_year_closing(2025)
        elif op in ("first_later", "first_earlier"):
            nf = date(2026, 5, 1) if op == "first_later" else date(2025, 1, 1)
            r = run.api.put(f"/admin/users/{p.id}", {"first_work_day": nf.isoformat()})
            t.set_window(p, first=nf)
        elif op == "last_set":
            r = run.api.put(f"/admin/users/{p.id}", {"last_work_day": "2026-09-30"})
            t.set_window(p, last=date(2026, 9, 30))
        elif op == "last_cross":
            r = run.api.put(f"/admin/users/{p.id}", {"last_work_day": "2026-10-31"})
            t.set_window(p, last=date(2026, 10, 31))
        elif op == "last_before":
            r = run.api.put(f"/admin/users/{p.id}", {"last_work_day": "2026-07-31"})
            t.set_window(p, last=date(2026, 7, 31))
        elif op == "last_remove":
            r = run.api.put(f"/admin/users/{p.id}", {"last_work_day": None})
            t.set_window(p, last=None)
        after = types_of(p)
        changed = before != after and bool(before)
        w = resp_warning(r)
        has = "neu aufgeteilt" in (w or "")
        warn_ok.append(rec(case, "Hinweis „neu aufgeteilt“", "ja" if has else "nein", "ja" if changed else "nein",
                           note=(w or "")[:200]))
        RESULTS[-1]["resp"] = r if not isinstance(r, list) else r[:3]

    for st in order:
        if st == "closure":
            run.post_closure(cls[-1])
        elif st == "private":
            run.post_absence(p, date(2026, 6, 1), date(2026, 6, 3), VACATION)
        else:
            budget()
    app = app_closure_types(run, p, cls)
    ref = {k: v for k, v in types_of(p).items()}
    rec(case, "Buchungen in Betriebsferien", json.dumps(app, sort_keys=True), json.dumps(ref, sort_keys=True))
    for y in (2025, 2026, 2027):
        ov = overview(run, p, y)
        acc = t.vacation(p, y)
        rec(case, f"Rest {y}", ov["vacation"]["remaining_days"], acc["remaining_days"], tol=F(1, 1000))
        rec(case, f"Budget {y}", ov["vacation"]["budget_days"], acc["budget_days"], tol=F(1, 1000))
    if full:
        full_compare(run, ps, [(2025, 8), (2026, 6), (2026, 8), (2026, 12)], weeks=[date(2026, 8, 3), date(2026, 8, 10)])
    # aufräumen: Abschluss löschen, Person deaktivieren, Betriebsferien löschen
    if did_closing[0] and any(v[2] == "year_closing" for q in t.persons for v in q.carry.values()):
        run.api.delete("/admin/year-closing/2025")
        t.delete_year_closing(2025)
    finish(run, ps)
    return app == ref
