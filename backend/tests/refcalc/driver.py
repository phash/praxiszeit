#!/usr/bin/env python3
"""Treiber des Referenzrechner-Tests: legt zufällige Szenarien (fester Seed) über die API der App an, wendet dieselben
Ereignisse auf den Referenzrechner (refcalc.py) an und vergleicht alle Flächen (gespeicherte Werte, Monats-/Wochenbericht,
Benutzerübersicht, Dashboard, Monatsjournal, Urlaubskonto). Abweichungen mit bekannter Variante (Zählerschlüssel mit „~“)
werden gezählt, aber nicht als Fehler gewertet. Aufruf nur aus tests/test_reference_calc.py.
"""
import json
import os
import random
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from fractions import Fraction as F
from typing import Optional

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import refcalc as R  # noqa: E402
from refcalc import (Absence, Closure, Contract, DayBlocks, Entry, Person, RotWeek, Tenant,  # noqa: E402
                     VACATION, SICK, TRAINING, OVERTIME, PAID_LEAVE, OTHER, hm, fmt_hm, daterange)
from testclient_api import ApiError  # noqa: E402

NOW = datetime(2026, 12, 24, 15, 0)   # feste Uhr: der Test stellt die App auf denselben Zeitpunkt
TODAY = NOW.date()
PW = "Kiefernzapfen-73Q-Rb"     # neue Passwortregel
RETRO = {"retroactive_reason_type": "sonstiges", "retroactive_reason_text": "Referenzpruefung Szenario",
         "wage_risk_confirmed": True, "other_reason_risk_confirmed": True}
WD = ["monday", "tuesday", "wednesday", "thursday", "friday"]
TOL_H = F(6, 1000)      # Stunden: Anzeige 2 Stellen
TOL_D = F(1, 1000)      # Tage


def fl(x):
    return float(x) if isinstance(x, F) else x


def F_(x):
    return F(str(x)) if x is not None else None


# ---------------------------------------------------------------------------
class Run:
    def __init__(self, args, api, user_api, out):
        self.args = args
        self.out = out
        os.makedirs(self.out, exist_ok=True)
        self.apilog = open(os.path.join(self.out, "api.log"), "a")
        self.evlog = open(os.path.join(self.out, "events.jsonl"), "a", buffering=1)
        self.mmlog = open(os.path.join(self.out, "mismatches.jsonl"), "a", buffering=1)
        self.api = api
        self.user_api = user_api
        self.t = Tenant("Bayern", today=TODAY)
        self.rng = random.Random(args.seed)
        self.stats = Counter()
        self.mism = Counter()
        self.mism_examples = defaultdict(list)
        now = NOW
        self.now_min = now.hour * 60 + now.minute - 10
        self.reasons = {}
        self.custom_ids = {}
        self.batch = None

    # ---- Protokoll ----------------------------------------------------------
    def ev(self, evkind, **kw):
        kw["ev"] = evkind
        kw["batch"] = self.batch
        self.evlog.write(json.dumps(kw, default=str, ensure_ascii=False) + "\n")

    def cmp(self, surface, p, key, app, ref, tol=TOL_H, note=None, alt=None):
        """alt: [(Bezeichnung, Wert)] — bekannte/beobachtete Abweichungsvarianten; trifft eine, wird
        die Abweichung unter <surface>~<Bezeichnung> gezählt (statt als ungeklärt)."""
        if alt:
            if not self.cmp_quiet(app, ref, tol):
                for lab, val in alt:
                    if self.cmp_quiet(app, val, tol):
                        self.stats["compared"] += 1
                        self.stats["cmp:" + surface] += 1
                        self.mism[surface + "~" + lab] += 1
                        self.mmlog.write(json.dumps({"batch": self.batch, "surface": surface + "~" + lab,
                                                     "person": p.key if p else None, "kind": getattr(p, "kind", None) if p else None,
                                                     "key": key, "app": app, "ref": fl(ref) if not isinstance(ref, str) else ref,
                                                     "alt": fl(val)}, default=str, ensure_ascii=False) + "\n")
                        if len(self.mism_examples[surface + "~" + lab]) < 4:
                            self.mism_examples[surface + "~" + lab].append(
                                {"person": p.key if p else None, "key": key, "app": app, "ref": fl(ref), "alt": fl(val)})
                        return True
        self.stats["compared"] += 1
        self.stats["cmp:" + surface] += 1
        if app is None and ref is None:
            return True
        ok = False
        try:
            if isinstance(ref, str) or isinstance(app, str):
                ok = str(app) == str(ref)
            else:
                ok = abs(F_(app) - F(ref)) <= tol
        except Exception:
            ok = False
        if not ok:
            rec = {"batch": self.batch, "surface": surface, "person": p.key if p else None,
                   "uid": p.id if p else None, "kind": getattr(p, "kind", None) if p else None,
                   "key": key, "app": app, "ref": fl(ref) if not isinstance(ref, str) else ref, "note": note}
            self.mmlog.write(json.dumps(rec, default=str, ensure_ascii=False) + "\n")
            self.mism[surface] += 1
            if len(self.mism_examples[surface]) < 8:
                self.mism_examples[surface].append(rec)
        return ok

    def fillalt(self, p, fn, label="fix_doku_ohne_auffuellen"):
        """Wortlaut BER §10.5 („ohne konkurrierenden TimeEntry“) als Variante; Standard der Referenz ist
        das Auffüllen wie die App (Doku veraltet)."""
        if not self.t.fill_case(p):
            return []
        self.t.fixed_fill = False
        try:
            v = fn()
        finally:
            self.t.fixed_fill = True
        return [(label, v)]

    def evenalt(self, fn, label="halbgerade_0_1"):
        """Variante: Urlaubsanspruch halb-gerade auf 0,1 gerundet."""
        self.t.round_mode = R.ROUND_HALF_EVEN
        try:
            v = fn()
        finally:
            self.t.round_mode = R.ROUND_HALF_UP
        return [(label, v)]

    def roundalt(self, p, fn):
        """Wochenwert als Differenz gerundeter kumulierter Monatswerte (BER §10.5, nur Fixmonate)."""
        self.t.round_cum = True
        try:
            v = fn()
        finally:
            self.t.round_cum = False
        return [("kumuliert_gerundet", v)]

    @staticmethod
    def cmp_quiet(app, ref, tol):
        try:
            return abs(F_(app) - F(ref)) <= tol
        except Exception:
            return False

    # ---- Mandant ------------------------------------------------------------
    def setup_tenant(self, cfg):
        a, t = self.api, self.t
        t.thaw()
        # Batch isolieren — Jahresabschlüsse früherer Batches löschen (sonst „abgeschlossen“
        # mandantenweit, die Referenz eines neuen Prozesses wüsste davon nichts), eigene Feiertage löschen.
        for y in (2023, 2024, 2025, 2026):
            try:
                a.delete(f"/admin/year-closing/{y}")
            except ApiError:
                pass
        for p in t.persons:                     # dasselbe in der Referenz (frühere Batches dieses Prozesses)
            p.carry = {y: v for y, v in p.carry.items() if v[2] != "year_closing"}
        for y in range(2022, 2030):
            for h in a.get("/holidays/", year=y):
                if h["is_custom"]:
                    a.delete(f"/holidays/{h['id']}")
        # der Bundesland-Wechsel legt die gesetzlichen Feiertage aller Jahre mit
        # Datenbestand an — KEINE eigenen Vorjahres-Feiertage mehr; die Referenz rechnet ihre eigenen.
        r = a.put("/admin/settings/holiday_state", {"value": cfg["state"]})
        t.custom = {}
        self.custom_ids = {}
        t.set_state(cfg["state"])
        self.compare_holidays(cfg["state"], (2024, 2025, 2026, 2027), r)
        for key, md in (("dec24", (12, 24)), ("dec31", (12, 31))):
            mode, x, cav = cfg[key]
            a.put(f"/admin/settings/special_day_{key}_max_hours", {"value": str(float(x))})
            a.put(f"/admin/settings/special_day_{key}_counts_as_vacation", {"value": "true" if cav else "false"})
            a.put(f"/admin/settings/special_day_{key}_mode", {"value": mode})
            t.special[md] = (mode, F(x), cav)
        a.put("/admin/settings/work_window_grace_minutes", {"value": str(cfg["grace"])})
        t.grace = cfg["grace"]
        a.put("/admin/settings/closure_overtime_after_vacation", {"value": "true" if cfg["flag314"] else "false"})
        t.flag314 = cfg["flag314"]
        for rd in a.get("/admin/reduced-days/"):
            a.delete(f"/admin/reduced-days/{rd['id']}")
        t.reduced = {}
        for d, x in cfg["reduced"]:
            a.post("/admin/reduced-days/", {"date": d.isoformat(), "label": "Ref verkürzt", "max_hours": float(x)})
            t.reduced[d] = F(x)
        for cl in a.get("/company-closures/"):
            a.delete(f"/company-closures/{cl['id']}")
        t.closures = []
        if not self.reasons:
            for beh in ("worked", "paid_free", "overtime_comp", "unpaid_free"):
                existing = [r for r in a.get("/admin/absence-reasons") if r["name"] == f"Ref-{beh}"]
                r = existing[0] if existing else a.post("/admin/absence-reasons", {
                    "name": f"Ref-{beh}", "base_behavior": beh, "tracks_child_sick_limit": beh == "unpaid_free"})
                self.reasons[beh] = r["id"]
        self.ev("tenant", **{k: (v if not isinstance(v, list) else [(str(d), str(x)) for d, x in v])
                             for k, v in cfg.items()})

    def compare_holidays(self, state, years, resp=None):
        """Feiertagsliste der App je Jahr gegen die eigene Rechnung (gesetzlich + eigene)."""
        for y in years:
            app = {date.fromisoformat(h["date"]): h["name"] for h in self.api.get("/holidays/", year=y)}
            mine = {d: n for d, n in self.t.hol.items() if d.year == y}
            for d in sorted(set(mine) ^ set(app)):
                self.cmp("holidays", None, f"{state} {d}", app.get(d, "-"), mine.get(d, "-"))
            self.stats["holiday_years_compared"] += 1
        self.ev("holidays_compared", state=state, years=list(years),
                warning=(resp or {}).get("warning") if isinstance(resp, dict) else None)

    def gen_tenant_cfg(self, rng, state):
        modes = ["working_day", "half_day", "free", "max_hours"]
        cfg = {"state": state,
               "dec24": (rng.choice(modes), rng.choice([F(2), F("3.5"), F(4), F("5.25")]), rng.random() < 0.7),
               "dec31": (rng.choice(modes), rng.choice([F(2), F(3), F(4), F("6.5")]), rng.random() < 0.7),
               "grace": rng.choice([0, 5, 10, 15, 15, 20, 30]),
               "flag314": rng.random() < (0.9 if getattr(self.args, "focus", None) == "rare" else 0.5),
               "reduced": []}
        hol = set()
        for y in (2024, 2025, 2026, 2027):
            hol |= set(R.holidays_for(state, y))
        n = rng.choice([0, 1, 2, 3])
        while len(cfg["reduced"]) < n:
            d = date(2024, 1, 1) + timedelta(rng.randrange(0, 4 * 365))
            if (d.month, d.day) in ((12, 24), (12, 31)) or any(d == x for x, _ in cfg["reduced"]):
                continue
            if d.weekday() >= 5 and rng.random() < 0.8:
                continue
            cfg["reduced"].append((d, rng.choice([F(2), F(3), F("4.5"), F(6)])))
        # Rosenmontag 2026 als typischer Fall
        if rng.random() < 0.4:
            cfg["reduced"].append((date(2026, 2, 16), F(4)))
        cfg["reduced"] = sorted({d: x for d, x in cfg["reduced"]}.items())   # ein Wert je Datum (409 sonst)
        return cfg

    # ---- Vertrag erzeugen -----------------------------------------------------
    def rand_blocks(self, rng, nonempty_days=None):
        days = []
        want = nonempty_days if nonempty_days is not None else [rng.random() < 0.75 for _ in range(5)]
        if not any(want):
            want[rng.randrange(5)] = True
        for i in range(5):
            if not want[i]:
                days.append(DayBlocks([], 0))
                continue
            n = rng.choice([1, 1, 2, 2, 3])
            cur = rng.choice(range(6 * 60, 9 * 60 + 1, 5))
            bl = []
            for k in range(n):
                ln = rng.choice(range(55, 4 * 60 + 1, 5))
                bl.append((cur, cur + ln))
                cur = cur + ln + rng.choice(range(10, 3 * 60 + 1, 5))
            tot = sum(e - s for s, e in bl)
            while tot > 10 * 60:
                bl.pop()
                tot = sum(e - s for s, e in bl)
            if tot > 9 * 60:
                pause = 45
            elif tot > 6 * 60:
                pause = rng.choice([30, 45])
            else:
                pause = rng.choice([0, 0, 15])
            days.append(DayBlocks(bl, pause))
        return days

    def rand_contract(self, rng, kind, vac=None):
        vac = F(vac) if vac is not None else rng.choice([F(30), F(30), F(28), F("26.5"), F(24), F(20), F(12), F(8)])
        if kind == "even":
            return Contract.even(rng.choice([F(40), F("38.5"), F(30), F(25), F(20), F("19.75"), F("37.77")]),
                                 vacation_days=vac)
        if kind == "zero":
            return Contract.even(F(0), vacation_days=vac)
        if kind == "daily":
            hs = [rng.choice([F(0), F(4), F("5.5"), F("6.25"), F("7.5"), F(8), F("8.75")]) for _ in range(5)]
            if rng.random() < 0.15:
                hs = [F(0)] * 5
                hs[rng.randrange(5)] = rng.choice([F("6.5"), F(8)])
            if not any(hs):
                hs[0] = F(8)
            return Contract.daily(hs, vacation_days=vac)
        if kind == "blocks":
            return Contract.with_blocks(self.rand_blocks(rng), vacation_days=vac)
        if kind in ("rot_hours", "rot_blocks"):
            n = rng.choice([2, 2, 3, 4])
            anchor = date(2023, 12, 25) + timedelta(7 * rng.randrange(0, 150))
            weeks = []
            for k in range(n):
                if kind == "rot_hours":
                    hs = [rng.choice([F(0), F(5), F("6.5"), F(8), F("9.75")]) for _ in range(5)]
                    if k == 0 and not any(hs):
                        hs[0] = F(5)
                    weeks.append(RotWeek(hs))
                else:
                    if k == n - 1 and n > 2 and rng.random() < 0.4:
                        weeks.append(RotWeek([F(0)] * 5, [DayBlocks([], 0) for _ in range(5)]))   # freie Woche
                    else:
                        weeks.append(RotWeek([], self.rand_blocks(rng)))
            if all(not any(w.hours) for w in weeks if w.blocks is None) and kind == "rot_hours":
                weeks[0].hours[0] = F(5)
            return Contract.rotation(anchor, weeks, vacation_days=vac)
        if kind == "untracked":
            c = Contract.even(F(40), vacation_days=vac) if rng.random() < 0.6 else \
                Contract.daily([8, 8, 8, 0, 0], vacation_days=vac)
            c.track = False
            return c
        if kind == "minijob":
            hs = [F(0)] * 5
            for i in rng.sample(range(5), rng.choice([1, 1, 2])):
                hs[i] = rng.choice([F(3), F(4), F(5), F("2.5")])
            c = Contract.daily(hs, vacation_days=rng.choice([F(6), F(12), F(30)]))
            c.milog, c.fixed = True, True
            c.agreed = rng.choice([F(20), F(30), F(40), F("43.3")])
            return c
        if kind == "milog":
            c = Contract.even(rng.choice([F(10), F(12)]), vacation_days=vac)
            c.milog = True
            c.agreed = rng.choice([None, F(40)])
            return c
        raise ValueError(kind)

    @staticmethod
    def contract_body(c: Contract):
        """Felder der Arbeitszeit-Änderung (bzw. Anlage) für einen Vertrag."""
        def bl(days):
            return [{"blocks": [{"start": fmt_hm(s), "end": fmt_hm(e)} for s, e in d.blocks],
                     "pause_minutes": d.pause} for d in days]
        b = {"vacation_days": float(c.vacation_days), "track_hours": c.track,
             "milog_working_time_account": c.milog, "use_fixed_monthly_target": c.fixed,
             "agreed_monthly_hours": float(c.agreed) if c.agreed else None}
        if c.mode == "even":
            b.update({"weekly_hours": float(c.weekly), "work_days_per_week": c.wdpw, "use_daily_schedule": False})
        elif c.mode == "daily":
            b.update({"use_daily_schedule": True, "work_days_per_week": c.wdpw,
                      **{f"hours_{w}": float(h) for w, h in zip(WD, c.hours)}})
        elif c.mode == "blocks":
            b.update({"blocks": bl(c.blocks)})
        elif c.mode == "rotation":
            weeks = []
            for w in c.rot_weeks:
                weeks.append({"blocks": bl(w.blocks)} if w.blocks is not None else
                             {"hours": [float(h) for h in w.hours]})
            b.update({"rotation": {"anchor": c.rot_anchor.isoformat(), "weeks": weeks}})
        return b

    # ---- Person anlegen ------------------------------------------------------
    def create_person(self, p: Person, initial_rotation=None):
        c = p.initial
        body = {"username": p.key, "first_name": "Probe", "last_name": p.key.replace("-", " ").title()[:90],
                "password": PW, "role": "employee",
                "first_work_day": p.first.isoformat() if p.first else None,
                "last_work_day": p.last.isoformat() if p.last else None,
                "receives_company_closures": p.receives_closures,
                "vacation_days": float(c.vacation_days), "track_hours": c.track,
                "milog_working_time_account": c.milog, "use_fixed_monthly_target": c.fixed,
                "agreed_monthly_hours": float(c.agreed) if c.agreed else None}
        if c.mode == "even":
            body.update(weekly_hours=float(c.weekly), work_days_per_week=c.wdpw, use_daily_schedule=False)
        elif c.mode == "daily":
            body.update(weekly_hours=float(c.weekly), work_days_per_week=c.wdpw, use_daily_schedule=True,
                        **{f"hours_{w}": float(h) for w, h in zip(WD, c.hours)})
        elif c.mode == "blocks":
            body.update(weekly_hours=0, work_blocks=self.contract_body(c)["blocks"])
        r = self.api.post("/admin/users", body)
        p.id = r["user"]["id"]
        self.t.persons.append(p)
        if initial_rotation is None:
            self.cmp_warnings("minwarn.create", p, r.get("vacation_minimum_warnings"))
        self.ev("create_person", key=p.key, id=p.id, pkind=p.kind, body=body)
        if initial_rotation is not None:
            eff = p.first or date(2024, 1, 1)
            self.wh_change(p, eff, initial_rotation)

    def wh_change(self, p: Person, eff: date, c: Contract):
        body = {"effective_from": eff.isoformat(), **self.contract_body(c)}
        if eff <= TODAY:
            body.update(RETRO)
        try:
            r = self.api.post(f"/admin/users/{p.id}/working-hours-changes", body)
        except ApiError as e:
            self.ev("wh_change_rejected", key=p.key, status=e.status, body=body, resp=e.body)
            self.stats["wh_change_rejected"] += 1
            return None
        self.t.add_change(p, eff, c, r["id"])
        self.ev("wh_change", key=p.key, eff=eff, id=r["id"], body=body, resp_warning=r.get("warning"),
                adjusted_absences=r.get("adjusted_absences"), adjusted_entries=r.get("adjusted_time_entries"))
        self.stats["wh_changes"] += 1
        return r["id"]

    def wh_delete(self, p: Person):
        rows = [r for r in p.rows if r.kind == "change" and r.id]
        if len(p.rows) < 2 or not rows:
            return
        row = max(rows, key=lambda r: r.eff)
        if row.eff == min(r.eff for r in p.rows):
            return
        try:
            self.api.delete(f"/admin/users/{p.id}/working-hours-changes/{row.id}", RETRO)
        except ApiError as e:
            self.ev("wh_delete_rejected", key=p.key, status=e.status, resp=e.body, eff=row.eff)
            self.stats["wh_delete_rejected"] += 1
            return
        self.t.delete_change(p, row)
        self.ev("wh_delete", key=p.key, eff=row.eff, id=row.id)
        self.stats["wh_deletes"] += 1

    # ---- Teilnahme an Betriebsferien, Übertrag löschen ---------------------------
    def set_participation(self, p: Person, on: bool):
        """BER §9.1 (R-RF-02): Teilnahme nachträglich umschalten (``PUT /admin/users/{id}``)."""
        r = self.api.put(f"/admin/users/{p.id}", {"receives_company_closures": on})
        self.t.set_participation(p, on)
        self.ev("participation", key=p.key, on=on, resp_warning=(r or {}).get("warning"))
        return r

    def delete_carry(self, p: Person, year: int):
        """BER §11 (R-RF-04): manuellen Übertrag löschen."""
        r = self.api.delete(f"/admin/users/{p.id}/carryovers/{year}")
        self.t.delete_carry(p, year)
        self.ev("carryover_delete", key=p.key, year=year, resp_warning=(r or {}).get("warning"))
        return r

    # ---- Zeiteinträge ---------------------------------------------------------
    def post_entry(self, p: Person, d: date, s: int, e: int, brk: int):
        if d > TODAY or (d == TODAY and e > self.now_min) or e <= s:
            return None
        body = {"date": d.isoformat(), "start_time": fmt_hm(s), "end_time": fmt_hm(e), "break_minutes": brk}
        if d.weekday() == 6 or self.t.is_holiday(d):
            body["sunday_exception_reason"] = "Notdienst laut Dienstplan"
        try:
            r = self.api.post(f"/admin/users/{p.id}/time-entries", body)
        except ApiError as ex:
            if ex.status == 400 and ("Pause" in str(ex.body) or "§ 4" in str(ex.body) or "§4" in str(ex.body)):
                body["break_waiver_reason"] = "Notfallpatient, Pause nicht moeglich"
                try:
                    r = self.api.post(f"/admin/users/{p.id}/time-entries", body)
                    self.stats["entry_waiver"] += 1
                except ApiError as ex2:
                    self.ev("entry_rejected", key=p.key, body=body, status=ex2.status, resp=ex2.body)
                    self.stats["entry_rejected"] += 1
                    return None
            else:
                self.ev("entry_rejected", key=p.key, body=body, status=ex.status, resp=ex.body)
                self.stats["entry_rejected"] += 1
                return None
        en = Entry(r["id"], d, s, e, brk)
        self.t.add_entry(p, en)
        self.stats["entries"] += 1
        # sofortiger Abgleich der Kappung
        self.cmp_entry(p, en, r)
        return en

    def put_entry(self, p: Person, en: Entry, raw_e: Optional[int] = None, raw_s: Optional[int] = None, own: bool = False):
        """Ende (oder nur Beginn) eines Eintrags ändern — Teil-PUT; beide Seiten
        werden aus den Rohstempeln neu gekappt. own=True: Mitarbeitenden-Weg PUT /time-entries/{id}."""
        body = {"end_time": fmt_hm(raw_e)} if raw_e is not None else {"start_time": fmt_hm(raw_s)}
        try:
            api = self.user_api(p.key, PW) if own else self.api
            path = f"/time-entries/{en.id}" if own else f"/admin/time-entries/{en.id}"
            r = api.put(path, body)
        except ApiError as ex:
            if ex.status == 400 and ("Pause" in str(ex.body) or "§ 4" in str(ex.body) or "§4" in str(ex.body)):
                body["break_waiver_reason"] = "Notfallpatient, Pause nicht moeglich"
                try:
                    r = api.put(path, body)
                except ApiError as ex2:
                    self.ev("entry_put_rejected", key=p.key, body=body, status=ex2.status, resp=ex2.body)
                    return None
            else:
                self.ev("entry_put_rejected", key=p.key, body=body, status=ex.status, resp=ex.body)
                return None
        collapsed = en.eff_s == en.eff_e
        self.t.edit_entry(p, en, raw_e=raw_e, raw_s=raw_s)
        ok = self.cmp_entry(p, en, r)
        self.stats["entry_put_" + ("end" if raw_e is not None else "start") + ("_collapsed" if collapsed else "")] += 1
        if not ok and getattr(self.args, "adopt", False):
            self.t.thaw(p)
            en.eff_s, en.eff_e = hm(r["start_time"]), hm(r["end_time"])
            en.unc = r.get("uncredited_minutes", 0) or 0
            en.raw_s = hm(r["raw_start_time"]) if r.get("raw_start_time") else en.eff_s
            en.raw_e = hm(r["raw_end_time"]) if r.get("raw_end_time") else en.eff_e
            self.t.reapply_f1_for_day(p, en.d)
            self.stats["entry_put_adopted"] += 1
            self.ev("entry_put_adopted", key=p.key, entry=en.id, d=en.d, resp=r)
        self.stats["entry_edits"] += 1
        return r

    def del_entry(self, p: Person, en: Entry):
        try:
            self.api.delete(f"/admin/time-entries/{en.id}")
        except ApiError as ex:
            self.ev("entry_delete_rejected", key=p.key, status=ex.status, resp=ex.body)
            return False
        self.t.delete_entry(p, en)
        self.stats["entry_deletes"] += 1
        return True

    def cmp_day_absences(self, p: Person, d: date, tag: str):
        """gespeicherte Abwesenheitsstunden des Tages sofort nach einer Eintragsänderung vergleichen."""
        app = [x for x in self.api.get("/absences/", user_id=p.id, year=d.year, limit=500) if x["date"] == d.isoformat()]
        ref = [a for a in p.absences if a.d == d]
        for x in app:
            m = [a for a in ref if a.type == x["type"]]
            if m:
                self.cmp("mixday.absence.hours", p, f"{d} {x['type']} {tag}", x["hours"], m[0].hours, tol=F(1, 100000))

    def partial_edits(self, rng, p: Person):
        """PUT mit nur einer Uhrzeit; Ref: Rohstempel der anderen Seite bleibt, beide Seiten neu gekappt."""
        t = self.t
        ents = [e for e in p.entries if e.d <= TODAY]
        pri = [e for e in ents if e.clamped or e.eff_s == e.eff_e or e.unc > 0]
        pool = pri if pri and rng.random() < 0.8 else ents
        for e in rng.sample(pool, min(len(pool), rng.choice([1, 2, 3]))):
            others = [o for o in t.day_entries(p, e.d) if o is not e]
            lo = max([o.raw_e for o in others if o.raw_e <= e.raw_s] + [0])
            hi = min([o.raw_s for o in others if o.raw_s >= e.raw_e] + [23 * 60 + 59])
            if e.d == TODAY:
                hi = min(hi, self.now_min)
            own = e.d == TODAY and rng.random() < 0.5 and not e.override
            if rng.random() < 0.5:
                ne = e.raw_e + rng.choice([-95, -40, -13, 17, 45, 130])
                ne = min(max(ne, e.raw_s + e.brk + 10), hi)
                if ne <= e.raw_s or ne == e.raw_e:
                    continue
                r = self.put_entry(p, e, raw_e=ne, own=own)
            else:
                ns = e.raw_s + rng.choice([-120, -50, -12, 9, 33, 70])
                ns = max(min(ns, e.raw_e - e.brk - 10), lo)
                if ns >= e.raw_e or ns == e.raw_s:
                    continue
                r = self.put_entry(p, e, raw_s=ns, own=own)
            if r is not None:
                self.stats["partial_edits"] += 1
                if t.day_absences(p, e.d):
                    self.cmp_day_absences(p, e.d, "partial")

    def mixed_day_ops(self, rng, p: Person):
        """an Abwesenheitstagen Eintrag kürzen/verlängern/löschen bzw. neu anlegen."""
        t = self.t
        cands = [a for a in p.absences if a.type in (SICK, TRAINING, VACATION, PAID_LEAVE, OTHER) and not a.closure_id
                 and a.d < TODAY and a.d.weekday() < 5 and not t.is_holiday(a.d) and t.in_window(p, a.d)]
        for a in rng.sample(cands, min(len(cands), rng.choice([1, 2, 3]))):
            d = a.d
            ents = sorted(t.day_entries(p, d), key=lambda e: e.raw_s)
            if ents:
                e = ents[-1]
                op = rng.choice(["shorten", "shorten", "lengthen", "delete"])
                if op == "delete":
                    if self.del_entry(p, e):
                        self.cmp_day_absences(p, d, "delete")
                        self.stats["mixday_delete"] += 1
                    continue
                if op == "shorten":
                    ne = e.raw_e - rng.choice([30, 47, 60, 95, 120])
                    if ne <= e.raw_s + 15:
                        ne = e.raw_s + 20
                else:
                    ne = min(e.raw_e + rng.choice([30, 52, 90]), 21 * 60)
                if ne == e.eff_e or ne == e.raw_e:
                    ne += 3
                if self.put_entry(p, e, ne) is not None:
                    self.cmp_day_absences(p, d, op)
                    self.stats["mixday_" + op] += 1
            else:
                s0 = rng.choice([7 * 60, 8 * 60 + 13, 9 * 60])
                en = self.post_entry(p, d, s0, s0 + rng.choice([60, 125, 180, 247]), 0)
                if en is not None:
                    self.cmp_day_absences(p, d, "add")
                    self.stats["mixday_add"] += 1

    def cmp_entry(self, p, en, r):
        k = f"{en.d} {fmt_hm(en.raw_s)}"
        oks = [self.cmp("entry.start", p, k, (r["start_time"] or "")[:5], fmt_hm(en.eff_s)),
               self.cmp("entry.end", p, k, (r["end_time"] or "")[:5], fmt_hm(en.eff_e)),
               self.cmp("entry.net", p, k, r["net_hours"], en.net(), tol=F(1, 100000)),
               self.cmp("entry.uncredited", p, k, r.get("uncredited_minutes", 0), en.unc, tol=0),
               self.cmp("entry.not_credited", p, k, r.get("not_credited_minutes", 0), en.not_credited(), tol=0)]
        return all(oks)

    def gen_entry_times(self, rng, p: Person, d: date):
        """Liste (s, e, brk) für einen Tag: Blockpersonen um ihre Blöcke herum, sonst frei."""
        c = self.t.contract(p, d)
        blocks = c.day_blocks(d)
        out = []
        if blocks:
            v = rng.random()
            if v < 0.35:      # je Block ein Eintrag, leicht verschoben
                for s, e in blocks:
                    out.append((s + rng.choice([-20, -10, -5, 0, 0, 3, 7]), e + rng.choice([-7, 0, 0, 5, 12, 25])))
            elif v < 0.6:     # durchgestempelt
                out.append((blocks[0][0] + rng.choice([-40, -15, -2, 0, 4]), blocks[-1][1] + rng.choice([-9, 0, 11, 35])))
            elif v < 0.7:     # ganz in einer Lücke oder außerhalb der Hülle
                if len(blocks) > 1:
                    gs, ge = blocks[0][1], blocks[1][0]
                    if ge - gs > 20:
                        out.append((gs + 5, ge - 5))
                if not out:
                    out.append((max(5 * 60, blocks[0][0] - 120), blocks[0][0] - 40))
            else:             # krumme Minuten um den ersten Block
                s = blocks[0][0] + rng.randrange(-37, 30)
                out.append((s, s + rng.randrange(120, 9 * 60)))
        else:
            if rng.random() < 0.2:
                s = rng.randrange(6 * 60, 9 * 60)
                e1 = s + rng.randrange(120, 300)
                s2 = e1 + rng.randrange(30, 120)
                out = [(s, e1), (s2, s2 + rng.randrange(60, 240))]
            else:
                s = rng.randrange(6 * 60, 10 * 60)
                out = [(s, s + rng.randrange(150, 10 * 60))]
        res = []
        tot = 0
        prev_end = -1
        for s, e in sorted(out):
            s = max(s, 5 * 60, prev_end + 30)
            e = min(e, 21 * 60)
            if e - s < 10:
                continue
            pres = e - s
            if tot + pres > 10 * 60:
                e = s + max(0, 10 * 60 - tot)
                pres = e - s
                if pres < 10:
                    break
            tot += pres
            brk = 0
            if pres > 9 * 60:
                brk = rng.choice([45, 50, 60])
            elif pres > 6 * 60:
                brk = rng.choice([30, 30, 40, 45])
            elif rng.random() < 0.15:
                brk = rng.choice([5, 10, 15])
            res.append((s, e, brk))
            prev_end = e
        if len(res) > 1 and tot > 6 * 60:
            res = [(s, e, max(b, 30)) for s, e, b in res]
        return res

    # ---- Abwesenheiten ---------------------------------------------------------
    def post_absence(self, p: Person, a: date, b: date, typ: str, hours=8, half=False, keep=False, reason=None):
        t = self.t
        body = {"user_id": p.id, "date": a.isoformat(), "end_date": b.isoformat() if b and b != a else None,
                "type": typ, "hours": float(hours), "half_day": half, "keep_time_entries": keep}
        if reason:
            body["reason_id"] = self.reasons[reason]
        t.thaw()
        snapshot = ([Absence(x.id, x.d, x.type, x.hours, x.half, x.closure_id, x.reason) for x in p.absences],
                    list(p.entries), {e.id: (e.eff_s, e.eff_e, e.unc) for e in p.entries})
        try:
            pred = t.book_absence(p, a, b, typ, hours, half, keep, reason)
            pred_err = None
        except R.Booking400 as ex:
            pred, pred_err = None, str(ex)
        try:
            r = self.api.post("/absences/", body)
            app_err = None
        except ApiError as ex:
            r, app_err = None, ex
        self.stats["absence_posts"] += 1
        if (pred_err is None) != (app_err is None):
            self.cmp("absence.accept", p, f"{a}..{b} {typ}{' half' if half else ''}",
                     f"{app_err.status} {str(app_err.body)[:160]}" if app_err else "201",
                     f"400 {pred_err}" if pred_err else "201")
        if app_err is not None:
            # App hat abgelehnt -> Referenz zurücksetzen
            p.absences, p.entries = snapshot[0], snapshot[1]
            for e in p.entries:
                e.eff_s, e.eff_e, e.unc = snapshot[2][e.id]
            self.ev("absence_rejected", key=p.key, body=body, status=app_err.status, resp=app_err.body,
                    pred=pred_err)
            return None
        if pred_err is not None:
            # Referenz hätte abgelehnt, App bucht: Referenz ohne Budgetprüfung nachziehen (Folgefehler vermeiden)
            self.ev("absence_unexpected_accept", key=p.key, body=body, pred=pred_err)
            try:
                pred = t.book_absence(p, a, b, typ, hours, half, keep, reason, skip_budget=True)
            except R.Booking400:
                return None
        app_rows = sorted(r, key=lambda x: x["date"])
        pr = sorted(pred, key=lambda x: x.d)
        self.cmp("absence.days", p, f"{a}..{b} {typ}", ",".join(x["date"] for x in app_rows),
                 ",".join(x.d.isoformat() for x in pr))
        by_date = {x["date"]: x for x in app_rows}
        for x in pr:
            ar = by_date.get(x.d.isoformat())
            if ar:
                x.id = ar["id"]
                self.cmp("absence.hours", p, f"{x.d} {typ}", ar["hours"], x.hours, tol=F(1, 100000))
        self.ev("absence", key=p.key, body=body, days=[x.d for x in pr])
        return pr

    # ---- Szenario einer Person ---------------------------------------------------
    def gen_person(self, rng, b, i):
        kinds = ["even"] * 5 + ["daily"] * 4 + ["blocks"] * 5 + ["rot_hours"] * 2 + ["rot_blocks"] * 2 + \
                ["untracked", "minijob", "minijob", "milog", "zero"]
        if getattr(self.args, "focus", None) == "rare":
            kinds = ["even"] * 3 + ["daily"] * 2 + ["blocks"] * 2 + ["rot_hours", "rot_blocks"] + \
                    ["untracked"] * 3 + ["minijob"] * 3 + ["milog"] * 2 + ["zero"] * 2
        kind = rng.choice(kinds)
        first = date(2024, 1, 1) + timedelta(rng.randrange(0, 1000)) if rng.random() < 0.9 else None
        if first and rng.random() < 0.3:
            first = date(first.year, first.month, 1)
        last = None
        if rng.random() < 0.15:
            base = first or date(2024, 6, 1)
            last = base + timedelta(rng.randrange(60, 900))
        # Grenzfälle Mindesturlaub (laufendes/nächstes Jahr)
        if rng.random() < getattr(self.args, "edge_share", 0.3):
            edge = [date(2026, 6, 30), date(2026, 7, 1), date(2026, 7, 2), date(2026, 2, 1), date(2026, 9, 1),
                    date(2026, 3, 15), date(2027, 6, 30), date(2027, 7, 1), date(2027, 7, 2), date(2025, 7, 1),
                    date(2025, 12, 31), date(2026, 1, 1)]
            v = rng.random()
            if v < 0.45:
                first, last = rng.choice(edge), None
            elif v < 0.8:
                first = rng.choice([None, date(2024, 3, 1), date(2025, 10, 1), date(2026, 1, 15)])
                last = rng.choice([date(2026, 6, 30), date(2026, 7, 1), date(2026, 7, 2), date(2026, 8, 31),
                                   date(2027, 6, 30), date(2027, 7, 1), date(2027, 3, 31), date(2026, 5, 15)])
                if first and last <= first:
                    first = None
            else:
                first = rng.choice([date(2026, 3, 1), date(2026, 3, 15), date(2026, 1, 1), date(2027, 2, 1)])
                last = self.t.add_months(first, rng.choice([4, 5, 6])) - timedelta(rng.choice([0, 1, 2]))
        if kind in ("minijob",) and first:
            first = date(first.year, first.month, rng.choice([1, 1, 16]))
        key = f"rb-{self.args.seed}{self.args.tag}-{b:02d}-{i:02d}"
        rot = None
        if kind.startswith("rot"):
            rot = self.rand_contract(rng, kind)
            initial = self.rand_contract(rng, "even", vac=rot.vacation_days)
        else:
            initial = self.rand_contract(rng, kind)
        if kind == "minijob" and first is None:
            first = date(2025, 1, 1)
        p = Person(key, initial, first=first, last=last, receives_closures=rng.random() < 0.9)
        p.__dict__["kind"] = kind
        return p, rot

    def scenario(self, rng, p: Person, rot, closure_dates):
        t = self.t
        self.create_person(p, rot)
        kind = p.kind
        start = max(p.first or date(2024, 1, 1), date(2024, 1, 1))
        end = min(p.last or TODAY, TODAY)
        if end < start:
            return
        span = (end - start).days + 1
        # Einträge: einige dichte Monate + Streuung
        days = set()
        for _ in range(rng.choice([1, 2, 3])):
            m0 = start + timedelta(rng.randrange(0, span))
            for k in range(0, 31):
                d = m0 + timedelta(k)
                if d <= end and rng.random() < 0.75:
                    days.add(d)
        for _ in range(rng.randrange(5, 25)):
            days.add(start + timedelta(rng.randrange(0, span)))
        if rng.random() < 0.5 and (p.last is None or p.last >= TODAY) and start <= TODAY:
            days.add(TODAY)
        # Sommerzeit-Sonntage und Jahreswechsel
        for d in (date(2024, 3, 31), date(2025, 10, 26), date(2026, 3, 29), date(2025, 12, 31), date(2026, 1, 2)):
            if start <= d <= end and rng.random() < 0.15:
                days.add(d)
        days = sorted(d for d in days if d not in closure_dates and (d.weekday() < 5 or rng.random() < 0.25))
        cut = int(len(days) * 0.6)
        phase1, phase2 = days[:cut], days[cut:]

        def do_entries(ds):
            for d in ds:
                if any(a.d == d for a in p.absences):
                    continue
                if d == TODAY:
                    s = 6 * 60 + rng.randrange(0, 30)
                    self.post_entry(p, d, s, min(self.now_min, s + 150), 0)
                    continue
                if d.weekday() == 6 and d in (date(2024, 3, 31), date(2026, 3, 29), date(2025, 10, 26)):
                    self.post_entry(p, d, 60, 5 * 60, 0)    # über die Umstellung
                    continue
                for s, e, brk in self.gen_entry_times(rng, p, d):
                    self.post_entry(p, d, s, e, brk)

        def do_absences(n):
            for _ in range(n):
                typ = rng.choices([VACATION, SICK, TRAINING, OVERTIME, PAID_LEAVE, OTHER, "reason"],
                                  [35, 25, 8, 10, 7, 7, 8])[0]
                reason = None
                if typ == "reason":
                    reason = rng.choice(list(self.reasons))
                    typ = R.BEHAVIOR_TO_TYPE[reason]
                a0 = start + timedelta(rng.randrange(0, (min(p.last or date(2027, 6, 30), date(2027, 6, 30)) - start).days + 1))
                ln = rng.choice([1, 1, 1, 2, 3, 5, 7, 10])
                b0 = a0 + timedelta(ln - 1)
                if p.last and b0 > p.last:
                    b0 = p.last
                if any(a0 <= x.d <= b0 for x in p.absences) or any(a0 <= d <= b0 for d in closure_dates):
                    continue
                half = ln == 1 and rng.random() < 0.25
                ents = [e for e in p.entries if a0 <= e.d <= b0]
                keep = bool(ents) and rng.random() < 0.6
                self.post_absence(p, a0, b0, typ, hours=rng.choice([2, 4, 6, 8]), half=half, keep=keep,
                                  reason=reason)

        do_entries(phase1)
        do_absences(rng.randrange(1, 5))
        # Buchungen an 24./31.12. (danach ändert der Batch oft die Sondertag-Einstellung)
        if rng.random() < 0.3:
            d0 = date(rng.choice([2025, 2026]), 12, rng.choice([24, 31]))
            if d0.weekday() < 5 and t.in_window(p, d0) and d0 not in closure_dates and not any(x.d == d0 for x in p.absences):
                self.post_absence(p, d0, d0, rng.choice([VACATION, VACATION, SICK]), half=rng.random() < 0.3,
                                  keep=bool(t.day_entries(p, d0)) and rng.random() < 0.5)
        # Festes Monats-Soll mit unbezahlten Fehltagen (Wochenwerte)
        if kind == "minijob":
            for _ in range(rng.choice([1, 2, 3])):
                a0 = start + timedelta(rng.randrange(0, max(1, (min(p.last or date(2027, 6, 30), date(2027, 6, 30)) - start).days)))
                ln = rng.choice([1, 1, 5, 7, 12])
                b0 = a0 + timedelta(ln - 1)
                if p.last and b0 > p.last:
                    b0 = p.last
                if any(a0 <= x.d <= b0 for x in p.absences) or any(a0 <= dd <= b0 for dd in closure_dates):
                    continue
                self.post_absence(p, a0, b0, OTHER, half=ln == 1 and rng.random() < 0.3)
        # Arbeitszeit-Änderungen (rückwirkend/künftig)
        nchg = rng.choice([0, 1, 1, 2, 2, 3]) if kind != "untracked" else rng.choice([0, 1])
        for _ in range(nchg):
            lo = (p.first or date(2024, 1, 1)) + timedelta(20)
            hi = date(2027, 6, 1)
            if lo >= hi:
                break
            eff = lo + timedelta(rng.randrange(0, (hi - lo).days))
            if kind in ("minijob", "milog") or rng.random() < 0.3:
                eff = date(eff.year, eff.month, 1) if eff.day == 1 or eff.month == 12 else \
                    date(eff.year + (eff.month // 12), eff.month % 12 + 1, 1)
            if any(r.eff == eff for r in p.rows):
                continue
            nk = kind
            if kind in ("even", "daily", "blocks") and rng.random() < 0.3:
                nk = rng.choice(["even", "daily", "blocks", "rot_hours", "zero"])
            if kind == "zero":
                nk = rng.choice(["even", "daily"])
            cur = self.t.contract(p, eff)
            nc = self.rand_contract(rng, nk, vac=cur.vacation_days if rng.random() < 0.7 else None)
            if kind == "minijob" and rng.random() < 0.3:
                nc = self.rand_contract(rng, "minijob")
            if kind == "untracked":
                nc = cur.copy(track=True) if rng.random() < 0.5 else cur.copy(vacation_days=F(25))
            elif kind in ("even", "daily") and cur.mode in ("even", "daily") and not cur.milog and rng.random() < 0.15:
                nc = cur.copy(track=not cur.track)           # Wechsel zu/von Stundenzählung
            if kind != "minijob":
                nc.milog, nc.fixed, nc.agreed = cur.milog and nc.mode in ("even", "daily"), False, cur.agreed if cur.milog else None
            self.wh_change(p, eff, nc)
        do_entries(phase2)
        do_absences(rng.randrange(1, 5))
        # Teil-Bearbeitung (nur Beginn oder nur Ende) — bevorzugt gekappte/zusammengezogene Einträge
        if rng.random() < getattr(self.args, "partial_share", 0.6):
            self.partial_edits(rng, p)
        # Misch-Tage nachträglich ändern
        if rng.random() < getattr(self.args, "mix_share", 0.5):
            self.mixed_day_ops(rng, p)
            self.mixed_day_ops(rng, p)      # zweiter Durchgang: eben angelegte Misch-Tage kürzen/verlängern/löschen
        if getattr(self.args, "focus", None) == "rare":
            specials = [date(y, 12, dd) for y in (2024, 2025, 2026, 2027) for dd in (24, 31)] + list(self.t.reduced)
            for d0 in rng.sample(specials, min(4, len(specials))):
                if not t.in_window(p, d0) or any(x.d == d0 for x in p.absences) or d0 in closure_dates:
                    continue
                typ = rng.choice([VACATION, SICK, TRAINING, OVERTIME, PAID_LEAVE, OTHER])
                self.post_absence(p, d0, d0, typ, hours=rng.choice([2, 4, 8]), half=rng.random() < 0.3,
                                  keep=bool(t.day_entries(p, d0)) and rng.random() < 0.7)
        # Anerkennen (Blockpersonen)
        cands = [e for e in p.entries if e.unc > 0 or (e.eff_s, e.eff_e) != (e.raw_s, e.raw_e)]
        for e in rng.sample(cands, min(len(cands), rng.choice([0, 1, 2]))):
            try:
                r = self.api.post(f"/admin/time-entries/{e.id}/credit-override", {})
                self.t.credit_override(p, e)
                self.cmp_entry(p, e, r)
                self.stats["overrides"] += 1
                self.ev("credit_override", key=p.key, entry=e.id, d=e.d)
            except ApiError as ex:
                self.ev("override_rejected", key=p.key, entry=e.id, status=ex.status, resp=ex.body)
                self.stats["override_rejected"] += 1
        # Löschen der jüngsten Änderung
        if p.rows and rng.random() < 0.3:
            self.wh_delete(p)
        # Austritt nachträglich setzen
        if p.last is None and rng.random() < 0.08 and p.first:
            nl = TODAY - timedelta(rng.randrange(20, 200))
            if nl > p.first + timedelta(10):
                try:
                    self.api.put(f"/admin/users/{p.id}", {"last_work_day": nl.isoformat()})
                    self.t.set_window(p, last=nl)          # Re-Split der betroffenen Jahre
                    self.ev("set_last", key=p.key, last=nl)
                except ApiError as ex:
                    self.ev("set_last_rejected", key=p.key, status=ex.status, resp=ex.body)
        # Urlaub ergänzen
        if rng.random() < getattr(self.args, "supp_share", 0.5):
            self.supplement(rng, p)
            if rng.random() < 0.3:
                self.supplement(rng, p)
        # Übertrag von Hand
        if rng.random() < 0.15:
            y = rng.choice([2025, 2026])
            ot, vd = F(rng.randrange(-2000, 4000), 100), F(rng.randrange(0, 80), 10)
            self.api.put(f"/admin/users/{p.id}/carryovers/{y}", {"overtime_hours": float(ot), "vacation_days": float(vd)})
            self.t.set_carry(p, y, ot, vd)          # Re-Split des Jahres
            self.ev("carryover", key=p.key, year=y, ot=ot, vd=vd)


    # ---- Budgetänderungen nach angelegten Betriebsferien ----------------------------------------
    def closure_types(self, p):
        return {a.d: a.type for a in p.absences if a.closure_id}

    def cmp_resplit_hint(self, what, p, before, r):
        after = self.closure_types(p)
        changed = any(before[d] != after[d] for d in before if d in after)
        w = ""
        if isinstance(r, dict):
            w = r.get("warning") or ""
        has = "neu aufgeteilt" in w
        if changed or has:
            self.stats["resplit_" + what + ("_changed" if changed else "_hint_only")] += 1
        self.cmp("resplit_hint." + what, p, "", "ja" if has else "nein", "ja" if changed else "nein")

    def budget_ops(self, rng, ps, share=0.6):
        t = self.t
        for p in ps:
            if not p.active or rng.random() >= share:
                continue
            for _ in range(rng.choice([1, 1, 2, 3])):
                op = rng.choice(["supp", "supp", "vac_days", "vac_days", "wh_delete", "carry", "carry", "first", "last"])
                before = self.closure_types(p)
                self.stats["budget_op_" + op] += 1
                try:
                    if op == "supp":
                        self.supplement(rng, p)
                        continue
                    if op == "vac_days":
                        lo = max(p.first or date(2025, 1, 1), date(2025, 1, 1))
                        hi = min(p.last or date(2027, 9, 1), date(2027, 9, 1))
                        if hi <= lo:
                            continue
                        eff = lo + timedelta(rng.randrange(0, (hi - lo).days + 1))
                        eff = date(eff.year, eff.month, 1) if rng.random() < 0.6 else eff
                        if eff < lo or any(r.eff == eff for r in p.rows):
                            continue
                        cur = t.contract(p, eff)
                        if cur.mode == "rotation" or cur.fixed:
                            continue
                        nc = cur.copy(vacation_days=F(rng.choice([0, 6, 10, 15, 20, 24, 28, 30])))
                        body = {"effective_from": eff.isoformat(), **self.contract_body(nc)}
                        if eff <= TODAY:
                            body.update(RETRO)
                        r = self.api.post(f"/admin/users/{p.id}/working-hours-changes", body)
                        t.add_change(p, eff, nc, r["id"])
                        self.ev("wh_change", key=p.key, eff=eff, id=r["id"], body=body, resp_warning=r.get("warning"),
                                budget_op=True)
                        self.stats["wh_changes"] += 1
                    elif op == "wh_delete":
                        rows = [x for x in p.rows if x.kind == "change" and x.id]
                        if len(p.rows) < 2 or not rows:
                            continue
                        row = max(rows, key=lambda x: x.eff)
                        if row.eff == min(x.eff for x in p.rows):
                            continue
                        r = self.api.delete(f"/admin/users/{p.id}/working-hours-changes/{row.id}", RETRO)
                        t.delete_change(p, row)
                        self.ev("wh_delete", key=p.key, eff=row.eff, id=row.id, budget_op=True)
                        self.stats["wh_deletes"] += 1
                    elif op == "carry":
                        y = rng.choice([2025, 2026, 2027])
                        if t.year_closed(y):
                            continue
                        ot, vd = F(rng.randrange(-2000, 4000), 100), F(rng.randrange(0, 120), 10)
                        r = self.api.put(f"/admin/users/{p.id}/carryovers/{y}", {"overtime_hours": float(ot),
                                                                                  "vacation_days": float(vd)})
                        t.set_carry(p, y, ot, vd)
                        self.ev("carryover", key=p.key, year=y, ot=ot, vd=vd, budget_op=True)
                    elif op == "first":
                        books = [e.d for e in p.entries] + [a.d for a in p.absences]
                        if p.first is None:
                            continue
                        lim = min(books) if books else date(2027, 6, 1)
                        if rng.random() < 0.5:
                            nf = p.first - timedelta(rng.randrange(10, 200))
                        else:
                            nf = p.first + timedelta(rng.randrange(10, 200))
                            if nf > lim:
                                nf = lim
                        if rng.random() < 0.4:
                            nf = date(nf.year, nf.month, 1)
                        if nf == p.first or (books and nf > min(books)) or (p.last and nf >= p.last):
                            continue
                        r = self.api.put(f"/admin/users/{p.id}", {"first_work_day": nf.isoformat()})
                        self.ev("set_first", key=p.key, old=p.first, new=nf)
                        t.set_window(p, first=nf)
                        self.cmp_warnings("minwarn.put_user", p, r.get("vacation_minimum_warnings"))
                    elif op == "last":
                        books = [e.d for e in p.entries] + [a.d for a in p.absences if not a.closure_id]
                        lim = max(books) if books else (p.first or date(2025, 1, 1))
                        v = rng.random()
                        if v < 0.2 and p.last is not None:
                            nl = None
                        else:
                            base = p.last or date(2027, 12, 31)
                            nl = base - timedelta(rng.randrange(-120, 400))
                            if nl < lim:
                                nl = lim + timedelta(rng.randrange(0, 60))
                        if nl == p.last or (p.first and nl is not None and nl <= p.first):
                            continue
                        lo_ = min(x for x in (nl, p.last) if x is not None) if (nl or p.last) else None
                        hi_ = date(2099, 1, 1) if (nl is None or p.last is None) else max(nl, p.last)
                        r = self.api.put(f"/admin/users/{p.id}", {"last_work_day": nl.isoformat() if nl else None})
                        self.ev("set_last", key=p.key, old=p.last, new=nl, budget_op=True)
                        t.set_window(p, last=nl)
                        self.cmp_warnings("minwarn.put_user", p, r.get("vacation_minimum_warnings"))
                except ApiError as ex:
                    self.ev("budget_op_rejected", key=p.key, op=op, status=ex.status, resp=ex.body)
                    self.stats["budget_op_rejected_" + op] += 1
                    continue
                self.cmp_resplit_hint(op, p, before, r)

    # ---- Betriebsferien ----------------------------------------------------------
    def gen_closures(self, rng):
        out = []
        for _ in range(rng.choice([1, 2, 3])):
            v = rng.random()
            if v < (0.6 if getattr(self.args, "focus", None) == "rare" else 0.35):
                y = rng.choice([2024, 2025, 2026])
                a, b = date(y, 12, 23), date(y, 12, 31)
            elif v < 0.7:
                y = rng.choice([2025, 2026, 2027])
                a = date(y, rng.choice([7, 8]), 1) + timedelta(rng.randrange(0, 25))
                b = a + timedelta(rng.choice([4, 6, 11, 13]))
            else:
                a = date(2024, 3, 1) + timedelta(rng.randrange(0, 1100))
                b = a + timedelta(rng.choice([0, 2, 4]))
            if any(not (b < x.start or a > x.end) for x in out):
                continue
            out.append(Closure(None, f"Ref-Ferien-{a}", a, b, rng.random() < 0.75))
        return out

    def post_closure(self, cl: Closure):
        r = self.api.post("/company-closures/", {"name": cl.name, "start_date": cl.start.isoformat(),
                                                  "end_date": cl.end.isoformat(),
                                                  "counts_as_vacation": cl.cav})
        cl.id = r["id"]
        self.t.closures.append(cl)
        self.t.book_closure(cl)
        self.ev("closure", id=cl.id, start=cl.start, end=cl.end, cav=cl.cav, affected=r.get("affected_employees"))
        self.stats["closures"] += 1

    # ---- Vergleich ---------------------------------------------------------------
    def batch_persons(self):
        return [p for p in self.t.persons if p.active and p.__dict__.get("batch") == self.batch]

    def compare_stored(self, ps):
        for p in ps:
            app_abs = []
            for y in (2023, 2024, 2025, 2026, 2027, 2028):
                app_abs += self.api.get("/absences/", user_id=p.id, year=y, limit=500)
            amap = defaultdict(list)
            for x in app_abs:
                amap[x["date"]].append(x)
            rmap = defaultdict(list)
            for x in p.absences:
                rmap[x.d.isoformat()].append(x)
            for d in sorted(set(amap) | set(rmap)):
                aa = sorted(amap.get(d, []), key=lambda z: z["type"])
                rr = sorted(rmap.get(d, []), key=lambda z: z.type)
                self.cmp("stored.absence.type", p, d, ",".join(z["type"] for z in aa), ",".join(z.type for z in rr))
                if len(aa) == len(rr):
                    for z, w in zip(aa, rr):
                        self.cmp("stored.absence.hours", p, f"{d} {w.type}", z["hours"], w.hours, tol=F(1, 100000))
            app_e = self.api.get("/time-entries/", user_id=p.id, limit=500)
            emap = {x["id"]: x for x in app_e}
            for e in p.entries:
                x = emap.pop(e.id, None)
                if x is None:
                    self.cmp("stored.entry.exists", p, f"{e.d} {fmt_hm(e.raw_s)}", "fehlt", "vorhanden")
                    continue
                self.cmp_entry(p, e, x)
            for x in emap.values():
                self.cmp("stored.entry.exists", p, f"{x['date']} {x['start_time']}", "vorhanden", "fehlt")

    def compare_reports(self, ps, months, weeks):
        t = self.t
        ids = {p.id: p for p in ps}
        for p in ps:
            t.freeze(p)
        for (y, m) in months:
            for basis in ("bis_heute", "monatsende"):
                rows = self.api.get("/admin/reports/monthly", month=f"{y:04d}-{m:02d}", soll_basis=basis,
                                    include_health_data="true")
                seen = set()
                for row in rows:
                    p = ids.get(row["user_id"])
                    if p is None:
                        continue
                    seen.add(p.id)
                    cut = t.cutoff(p) if basis == "bis_heute" else None
                    s, i, pf = t.month_values(p, y, m, cut)
                    note = "fixmonat-angeschnitten" if pf else None
                    k = f"{y}-{m:02d} {basis}"
                    self.cmp("monthly.target", p, k, row["target_hours"], s, note=note)
                    self.cmp("monthly.actual", p, k, row["actual_hours"], i, note=note,
                             alt=self.fillalt(p, lambda: t.month_values(p, y, m, cut)[1]))
                    self.cmp("monthly.balance", p, k, row["balance"], i - s, note=note,
                             alt=[("gerundete_teile", F(R.q(i)) - F(R.q(s))), ("gerundete_teile_halbgerade", F(R.q(i, 2, R.ROUND_HALF_EVEN)) - F(R.q(s, 2, R.ROUND_HALF_EVEN)))] +
                             self.fillalt(p, lambda: (lambda v: v[1] - v[0])(t.month_values(p, y, m, cut))))
                    me = date(y, m, R.month_days(y, m))
                    acc, pf2 = t.account(p, me, cut)
                    self.cmp("monthly.overtime_cumulative", p, k, row["overtime_cumulative"], acc,
                             note="fixmonat-angeschnitten" if pf2 else None,
                             alt=self.fillalt(p, lambda: t.account(p, me, cut)[0]))
                    vd, vh, vha = t.vacation_used_in(p, date(y, m, 1), me)
                    self.cmp("monthly.vacation_used_days", p, k, row["vacation_used_days"], vd, tol=TOL_D,
                             alt=[("anzeige_halbgerade_0_1", F(R.q(vd, 1, R.ROUND_HALF_EVEN)))])
                    self.cmp("monthly.vacation_used_hours", p, k, row["vacation_used_hours"], vh,
                             alt=[("alle_zeilen", vha)])
                    sick = [a for a in p.absences if a.type == SICK and date(y, m, 1) <= a.d <= min(me, cut or me)
                            and t.in_window(p, a.d)]
                    self.cmp("monthly.sick_hours", p, k, row["sick_hours"],
                             sum((a.hours for a in sick), F(0)))
                for p in ps:
                    if p.id not in seen:
                        self.cmp("monthly.row_missing", p, f"{y}-{m:02d} {basis}", "fehlt", "erwartet")
        for monday in weeks:
            for basis in ("bis_heute", "monatsende"):
                rows = self.api.get("/admin/reports/weekly", week_start=monday.isoformat(), soll_basis=basis,
                                    include_health_data="true")
                for row in rows:
                    p = ids.get(row["user_id"])
                    if p is None:
                        continue
                    cut = t.cutoff(p) if basis == "bis_heute" else None
                    s, i, pf = t.week_values(p, monday, cut)
                    k = f"W{monday} {basis}"
                    note = "fixmonat-angeschnitten" if pf or t.month_fixed(p, monday.year, monday.month) else None
                    rs = self.roundalt(p, lambda: t.week_values(p, monday, cut)[0]) if note else []
                    self.cmp("weekly.target", p, k, row["target_hours"], s, note=note, alt=rs or None)
                    self.cmp("weekly.actual", p, k, row["actual_hours"], i, note=note)
                    self.cmp("weekly.balance", p, k, row["balance"], i - s, note=note,
                             alt=[("gerundete_teile", F(R.q(i)) - F(R.q(s))),
                                  ("gerundete_teile_halbgerade", F(R.q(i, 2, R.ROUND_HALF_EVEN)) - F(R.q(s, 2, R.ROUND_HALF_EVEN)))] +
                             ([("kumuliert_gerundet", F(R.q(i)) - rs[0][1])] if rs else []))
                    acc, pf2 = t.account(p, monday + timedelta(6), cut)
                    self.cmp("weekly.overtime_cumulative", p, k, row["overtime_cumulative"], acc,
                             note="fixmonat-angeschnitten" if pf2 else note,
                             alt=self.fillalt(p, lambda: t.account(p, monday + timedelta(6), cut)[0]) +
                             ([("fix_konto_ohne_vorgriff", t.account(p, monday + timedelta(6), cut, lookahead=False)[0])]
                              if note else []) +
                             [(l_ + "+ohne_vorgriff", v_) for l_, v_ in
                              self.fillalt(p, lambda: t.account(p, monday + timedelta(6), cut, lookahead=False)[0])])
        for y in (2024, 2025, 2026, 2027):
            rows = self.api.get("/admin/users-overview", year=y, include_inactive="true")
            for row in rows:
                p = ids.get(row["user_id"])
                if p is None:
                    continue
                k = str(y)
                acc = t.vacation(p, y)
                vac = row["vacation"]
                for fld in ("budget_days", "used_days", "remaining_days"):
                    self.cmp("overview.vac." + fld, p, k, vac[fld], acc[fld], tol=TOL_D,
                             alt=self.evenalt(lambda: t.vacation(p, y)[fld]) +
                             [("anzeige_halbgerade_0_1", F(R.q(acc[fld], 1, R.ROUND_HALF_EVEN)))])
                acc_e = self.evenalt(lambda: t.vacation(p, y))[0][1]
                for fld in ("budget_hours", "used_hours", "remaining_hours"):
                    alt = [("alle_zeilen", acc[fld + "_all"])] if fld + "_all" in acc else None
                    alt = (alt or []) + [("folge_halbgerade_0_1", acc_e[fld])]
                    if fld + "_nohw" in acc:
                        alt = (alt or []) + [("alle_zeilen_ohne_feiertag", acc[fld + "_nohw"])]
                    if fld + "_disp" in acc:
                        alt = alt + [("stunden_aus_angezeigten_tagen", acc[fld + "_disp"])]
                    self.cmp("overview.vac." + fld, p, k, vac[fld], acc[fld], tol=F(2, 100), alt=alt)
                s, i, ot, pf = t.ytd(p, y, t.cutoff(p))
                o = row["overtime"]
                note = "fixmonat-angeschnitten" if pf else None
                self.cmp("overview.ytd.target", p, k, o["target_hours"], s, note=note)
                self.cmp("overview.ytd.actual", p, k, o["actual_hours"], i, note=note,
                         alt=self.fillalt(p, lambda: t.ytd(p, y, t.cutoff(p))[1]))
                self.cmp("overview.ytd.overtime", p, k, o["overtime"], ot, note=note,
                         alt=self.fillalt(p, lambda: t.ytd(p, y, t.cutoff(p))[2]))
                self.cmp("overview.ytd.carryover", p, k, o.get("carryover_hours", 0),
                         F(0) if t.never_tracked(p) else p.carry.get(y, (F(0), F(0), ""))[0])
        for p in ps:
            t.thaw(p)

    def compare_dashboard(self, ps):
        t = self.t
        for p in ps:
            try:
                ua = self.user_api(p.key, PW)
            except ApiError as ex:
                self.ev("login_failed", key=p.key, err=str(ex))
                continue
            t.freeze(p)
            cut = t.cutoff(p)
            ov = ua.get("/dashboard/overtime")
            hist = t.history(p, cut)
            ah = {(h["year"], h["month"]): h for h in ov["history"]}
            rh = {(h["year"], h["month"]): h for h in hist}
            self.cmp("dash.history.months", p, "keys", ",".join(f"{a}-{b}" for a, b in sorted(ah)),
                     ",".join(f"{a}-{b}" for a, b in sorted(rh)))
            for k in sorted(set(ah) & set(rh)):
                for fld in ("target", "actual", "balance", "cumulative"):
                    note = "fixmonat-angeschnitten" if rh[k]["partial_fixed"] else None
                    alt = None
                    if fld == "balance":
                        alt = [("gerundete_teile", F(R.q(rh[k]["actual"])) - F(R.q(rh[k]["target"]))), ("gerundete_teile_halbgerade", F(R.q(rh[k]["actual"], 2, R.ROUND_HALF_EVEN)) - F(R.q(rh[k]["target"], 2, R.ROUND_HALF_EVEN)))]
                    if fld in ("actual", "balance", "cumulative") and t.fill_case(p):
                        hk = {(h["year"], h["month"]): h for h in self.fillalt(p, lambda: t.history(p, cut))[0][1]}
                        alt = (alt or []) + [("fix_doku_ohne_auffuellen", hk[k][fld])]
                    self.cmp("dash.history." + fld, p, f"{k[0]}-{k[1]:02d}", ah[k][fld], rh[k][fld], note=note, alt=alt)
            if p.kind in ("minijob", "milog"):
                self.ev("milog_warnings", key=p.key, warnings=ov.get("milog_warnings"))
            acc, pf = t.account(p, TODAY, cut)
            self.cmp("dash.current_balance", p, "now", ov["current_balance"], acc,
                     note="fixmonat-angeschnitten" if pf else None,
                     alt=self.fillalt(p, lambda: t.account(p, TODAY, cut)[0]))
            for y in (2024, 2025, 2026, 2027):
                va = ua.get("/dashboard/vacation", year=y)
                acc = t.vacation(p, y)
                for fld in ("budget_days", "used_days", "remaining_days", "entitlement_days", "carryover_days",
                            "closure_days"):
                    if va.get(fld) is not None:
                        self.cmp("dash.vac." + fld, p, str(y), va[fld], acc[fld], tol=TOL_D,
                                 alt=self.evenalt(lambda: t.vacation(p, y)[fld]) +
                                 [("anzeige_halbgerade_0_1", F(R.q(acc[fld], 1, R.ROUND_HALF_EVEN)))])
                if va.get("plannable_days") is not None:      # Planung (BER §8.5: Rest − offene Anträge; hier keine)
                    self.cmp("dash.vac.plannable_days", p, str(y), va["plannable_days"], acc["remaining_days"], tol=TOL_D,
                             alt=self.evenalt(lambda: t.vacation(p, y)["remaining_days"]) +
                             [("anzeige_halbgerade_0_1", F(R.q(acc["remaining_days"], 1, R.ROUND_HALF_EVEN)))])
            wk = ua.get("/dashboard/weekly-overview", weeks=53)
            for row in wk:
                mo = date.fromisoformat(row["week_start"])
                s, i, pf = t.week_values(p, mo, cut)
                acc, pf2 = t.account(p, mo + timedelta(6), cut)
                note = "fixmonat-angeschnitten" if (pf or pf2 or t.month_fixed(p, mo.year, mo.month)) else None
                self.cmp("dash.week.target", p, str(mo), row["target"], s, note=note,
                         alt=self.roundalt(p, lambda: t.week_values(p, mo, cut)[0]) if note else None)
                self.cmp("dash.week.actual", p, str(mo), row["actual"], i, note=note)
                self.cmp("dash.week.cumulative", p, str(mo), row["cumulative"], acc, note=note,
                         alt=self.fillalt(p, lambda: t.account(p, mo + timedelta(6), cut)[0]) +
                         ([("fix_konto_ohne_vorgriff", t.account(p, mo + timedelta(6), cut, lookahead=False)[0])]
                          if note else []) +
                         [(l_ + "+ohne_vorgriff", v_) for l_, v_ in
                          self.fillalt(p, lambda: t.account(p, mo + timedelta(6), cut, lookahead=False)[0])])
            for y in (2025, 2026):
                yt = ua.get("/dashboard/ytd-overtime", year=y)
                s, i, ot, pf = t.ytd(p, y, cut)
                note = "fixmonat-angeschnitten" if pf else None
                self.cmp("dash.ytd.target", p, str(y), yt["target_hours"], s, note=note)
                self.cmp("dash.ytd.overtime", p, str(y), yt["overtime"], ot, note=note,
                         alt=self.fillalt(p, lambda: t.ytd(p, y, cut)[2]))
            for (y, m) in ((2026, 12), (2026, 11)):
                db = ua.get("/dashboard/", year=y, month=m)
                s, i, pf = t.month_values(p, y, m, cut)
                note = "fixmonat-angeschnitten" if pf else None
                self.cmp("dash.month.target", p, f"{y}-{m}", db["target_hours"], s, note=note)
                self.cmp("dash.month.actual", p, f"{y}-{m}", db["actual_hours"], i, note=note)
            t.thaw(p)
            self.stats["dashboards"] += 1

    def compare_journal(self, ps, rng):
        t = self.t
        for p in ps:
            t.freeze(p)
            months = sorted({(e.d.year, e.d.month) for e in p.entries} | {(a.d.year, a.d.month) for a in p.absences})
            if not months:
                t.thaw(p)
                continue
            for (y, m) in rng.sample(months, min(2, len(months))) + [(2026, 12)]:
                j = self.api.get(f"/admin/users/{p.id}/journal", year=y, month=m, include_health_data="true")
                fixed = t.month_fixed(p, y, m)
                for day in j["days"]:
                    d = date.fromisoformat(day["date"])
                    if fixed:
                        continue
                    self.cmp("journal.day.target", p, str(d), day["target_hours"], t.day_soll(p, d))
                    self.cmp("journal.day.actual", p, str(d), day["actual_hours"], t.day_ist(p, d))
                s, i, pf = t.month_values(p, y, m, None)
                ms = j["monthly_summary"]
                self.cmp("journal.month.target", p, f"{y}-{m}", ms["target_hours"], s)
                self.cmp("journal.month.actual", p, f"{y}-{m}", ms["actual_hours"], i,
                         alt=self.fillalt(p, lambda: t.month_values(p, y, m, None)[1]))
                ent_nc = sum(e.not_credited() for e in p.entries if e.d.year == y and e.d.month == m
                             and not e.auto_closed)
                self.cmp("journal.month.not_credited", p, f"{y}-{m}", ms.get("not_credited_minutes_total", 0),
                         ent_nc, tol=0)
                acc, _ = t.account(p, date(y, m, R.month_days(y, m)), None)
                s2, i2, ot2, _ = t.ytd(p, y, date(y, m, R.month_days(y, m)))
                self.ev("journal_yearly", key=p.key, y=y, m=m, app=j.get("yearly_overtime"), account=fl(acc),
                        ytd=fl(ot2))
                self.stats["journals"] += 1
            t.thaw(p)

    def compare_bookings_closure(self, ps):
        pass

    # ---- Batch ---------------------------------------------------------------------
    def run_batch(self, b, state):
        self.batch = b
        rng = random.Random(f"{self.args.seed}-{b}")
        cfg = self.gen_tenant_cfg(rng, state)
        self.setup_tenant(cfg)
        closures = self.gen_closures(rng)
        cdates = set()
        for cl in closures:
            cdates |= set(daterange(cl.start, cl.end))
        persons = []
        for i in range(self.args.persons):
            p, rot = self.gen_person(rng, b, i)
            p.__dict__["batch"] = b
            try:
                self.scenario(rng, p, rot, cdates)
            except ApiError as ex:
                self.ev("scenario_error", key=p.key, err=str(ex))
                self.stats["scenario_errors"] += 1
                if p not in self.t.persons:
                    continue
            persons.append(p)
        for cl in closures:
            try:
                self.post_closure(cl)
            except ApiError as ex:
                self.ev("closure_rejected", start=cl.start, err=str(ex))
        # Urlaub nach den Betriebsferien (löst den Re-Split aus)
        # deutlich häufiger und länger (Privaturlaub nach angelegten Betriebsferien, #314)
        for p in persons:
            if rng.random() < 0.6:
                a0 = date(2025, 2, 3) + timedelta(rng.randrange(0, 820))
                ln = rng.choice([0, 1, 2, 4, 7, 9])
                if (p.first and a0 < p.first) or (p.last and a0 + timedelta(ln) > p.last):
                    continue
                if any(a0 <= x.d <= a0 + timedelta(ln) for x in p.absences) or any(a0 <= d <= a0 + timedelta(ln) for d in cdates):
                    continue
                self.post_absence(p, a0, a0 + timedelta(ln), VACATION)
        ps = self.batch_persons()
        # eigener Feiertag NACH der Buchung auf gebuchte Urlaubs-/Krank-/Arbeitstage
        if rng.random() < getattr(self.args, "custom_holiday_share", 0.6):
            cands = sorted({a.d for p in ps for a in p.absences if not a.closure_id and a.d.weekday() < 5
                            and not self.t.is_holiday(a.d) and (a.d.month, a.d.day) not in ((12, 24), (12, 31))
                            and a.d not in cdates and date(2024, 1, 1) <= a.d <= date(2027, 12, 31)})
            for d0 in rng.sample(cands, min(len(cands), rng.choice([1, 2, 3]))):
                self.holiday_add(d0, ps)
        # Feiertag in Betriebsferien anlegen, verschieben, löschen, gesetzlichen löschen
        if self.t.closures and rng.random() < getattr(self.args, "hol_closure_share", 0.7):
            self.holiday_closure_ops(rng, ps, cdates)
        # Sondertag-Einstellung nachträglich ändern (bucht Betriebsferien neu)
        if rng.random() < (0.9 if getattr(self.args, "focus", None) == "rare" else 0.7):
            key, md = rng.choice([("dec24", (12, 24)), ("dec31", (12, 31))])
            mode = rng.choice(["working_day", "half_day", "free", "max_hours"])
            x, cav = rng.choice([F(2), F(3), F(5)]), rng.random() < 0.7
            self.api.put(f"/admin/settings/special_day_{key}_max_hours", {"value": str(float(x))})
            self.api.put(f"/admin/settings/special_day_{key}_counts_as_vacation", {"value": "true" if cav else "false"})
            self.api.put(f"/admin/settings/special_day_{key}_mode", {"value": mode})
            self.t.set_special(md, mode, x, cav)
            self.ev("special_change", key=key, mode=mode, x=x, cav=cav)
            self.stats["special_changes"] += 1
        # Schalter #314 umlegen und Betriebsferien neu speichern (Re-Split)
        if self.t.closures and rng.random() < (0.8 if getattr(self.args, "focus", None) == "rare" else 0.3):
            nf = not self.t.flag314
            self.api.put("/admin/settings/closure_overtime_after_vacation", {"value": "true" if nf else "false"})
            self.t.thaw()
            self.t.flag314 = nf
            cl = rng.choice(self.t.closures)
            try:
                self.api.put(f"/company-closures/{cl.id}", {"name": cl.name + " neu", "start_date": cl.start.isoformat(),
                                                             "end_date": cl.end.isoformat(), "counts_as_vacation": cl.cav})
                cl.name += " neu"
                self.t.thaw()
                # beobachtet: Schalter aus + Neuspeichern lässt Überstundenausgleich-Zeilen
                # stehen (kein Rückweg; früher setzte die Referenz sie auf Urlaub zurück) — Doku-Lücke
                for p in self.t.persons:
                    self.t.resplit_all(p, set(range(cl.start.year, cl.end.year + 1)))   # nur Jahre der Schließung
                self.ev("flag_toggle_resave", flag=nf, closure=cl.id)
                self.stats["flag_toggle_resave"] += 1
            except ApiError as ex:
                self.ev("closure_update_rejected", err=str(ex))
        # Budgetänderungen NACH den Betriebsferien (#314-Neuaufteilung)
        self.budget_ops(rng, ps, share=getattr(self.args, "budget_share", 0.6))
        self.compare_all(ps, rng, phase="A")
        if rng.random() < self.args.closing_share:
            for y in (2024, 2025):
                try:
                    r = self.api.post(f"/admin/year-closing/{y}")
                    res = self.t.year_closing(y)
                    self.ev("year_closing", year=y, resp=str(r)[:2000])
                    self.stats["year_closings"] += 1
                    # gespeicherte Überträge vergleichen
                    for p in ps:
                        co = {c["year"]: c for c in self.api.get(f"/admin/users/{p.id}/carryovers")}
                        if y + 1 in co and p.key in res:
                            self.cmp("closing.overtime", p, str(y), co[y + 1]["overtime_hours"], res[p.key][0], tol=F(1, 100))
                            self.cmp("closing.vacation", p, str(y), co[y + 1]["vacation_days"], res[p.key][1], tol=F(1, 100),
                                     alt=self.evenalt(lambda: F(R.q(self.t.vacation(p, y)["remaining_days"], 1, R.ROUND_HALF_EVEN))))
                except ApiError as ex:
                    self.ev("year_closing_rejected", year=y, err=str(ex))
            # Abschluss 2025 löschen (Folgejahr neu aufteilen), vergleichen, Budget ändern, wieder anlegen
            if rng.random() < getattr(self.args, "closing_delete_share", 0.4) and self.t.year_closed(2025):
                self.api.delete("/admin/year-closing/2025")
                self.t.delete_year_closing(2025)
                self.ev("year_closing_delete", year=2025)
                self.stats["year_closing_deletes"] += 1
                self.compare_all(ps, rng, phase="B0")
                self.budget_ops(rng, ps, share=0.3)
                r = self.api.post("/admin/year-closing/2025")
                self.t.year_closing(2025)
                self.stats["year_closings"] += 1
                self.ev("year_closing", year=2025, resp=str(r)[:2000])
            # nach dem Abschluss: Budgetänderungen (2025 abgeschlossen → nur Folgejahre)
            self.budget_ops(rng, ps, share=0.3)
            self.compare_all(ps, rng, phase="B")
        if rng.random() < self.args.state_change_share:
            new_state = rng.choice([s for s in R.STATES if s != state])
            r = self.api.put("/admin/settings/holiday_state", {"value": new_state})
            self.t.thaw()
            self.t.set_state(new_state)          # alle Jahre mit Daten neu, eigene bleiben, Kappung bleibt
            self.compare_holidays(new_state, (2024, 2025, 2026, 2027), r)
            self.ev("state_change", old=state, new=new_state, warning=(r or {}).get("warning") if isinstance(r, dict) else None)
            self.stats["state_changes"] += 1
            self.compare_all(ps, rng, phase="C")
        # Batch isolieren: Personen deaktivieren, Betriebsferien löschen
        for p in ps:
            try:
                self.api.delete(f"/admin/users/{p.id}")
                self.api.post(f"/admin/users/{p.id}/toggle-hidden")   # aus Berichten heraus (Laufzeit)
            except ApiError as ex:
                self.ev("deactivate_failed", key=p.key, err=str(ex))
            p.active = False
        for cl in list(self.t.closures):
            try:
                self.api.delete(f"/company-closures/{cl.id}")
            except ApiError:
                pass
            self.t.remove_closure(cl)
        self.flush_summary()

    def holiday_add(self, d0, ps, name="Ref Stadtfest"):
        try:
            r = self.api.post("/holidays/", {"name": name, "date": d0.isoformat()})
        except ApiError as ex:
            self.ev("custom_holiday_rejected", d=d0, status=ex.status, resp=ex.body)
            return None
        hit = [(p.key, [a.type for a in p.absences if a.d == d0]) for p in ps if any(a.d == d0 for a in p.absences)]
        self.t.add_custom_holiday(d0, name)              # bucht Betriebsferien neu + Re-Split
        self.custom_ids[d0] = r["id"]
        self.ev("custom_holiday", d=d0, resp=str(r)[:300], hit=hit)
        self.stats["custom_holidays"] += 1
        return r

    def holiday_closure_ops(self, rng, ps, cdates):
        """Feiertagsänderungen in/um Betriebsferien in zufälliger Reihenfolge (Privaturlaub lag schon davor)."""
        t, a = self.t, self.api
        cl_days = sorted(d for d in cdates if d.weekday() < 5 and not t.is_holiday(d)
                         and (d.month, d.day) not in ((12, 24), (12, 31)) and not t.year_closed(d.year))
        priv = sorted({x.d for p in ps for x in p.absences if x.type == VACATION and not x.closure_id
                       and x.d.weekday() < 5 and not t.is_holiday(x.d) and (x.d.month, x.d.day) not in ((12, 24), (12, 31))})
        ops = []
        for d0 in rng.sample(cl_days, min(len(cl_days), rng.choice([1, 2]))):
            ops.append(("add", d0))
        for d0 in rng.sample(priv, min(len(priv), rng.choice([0, 1, 2]))):
            ops.append(("add", d0))
        rng.shuffle(ops)
        for op, d0 in ops:
            self.holiday_add(d0, ps, name="Ref Feiertag BF")
            self.stats["hol_closure_add"] += 1
        mine = [d for d in self.custom_ids if d in t.custom]
        for d0 in rng.sample(mine, min(len(mine), rng.choice([0, 1, 1, 2]))):
            if rng.random() < 0.5:
                try:
                    a.delete(f"/holidays/{self.custom_ids[d0]}")
                except ApiError as ex:
                    self.ev("holiday_delete_rejected", d=d0, status=ex.status, resp=ex.body)
                    continue
                t.remove_custom_holiday(d0)
                self.custom_ids.pop(d0)
                self.ev("holiday_delete", d=d0)
                self.stats["hol_delete"] += 1
            else:
                nd = d0 + timedelta(rng.choice([1, 2, 7, -1]))
                if nd.weekday() >= 5 or t.is_holiday(nd) or (nd.month, nd.day) in ((12, 24), (12, 31)):
                    continue
                try:
                    a.put(f"/holidays/{self.custom_ids[d0]}", {"name": t.custom[d0], "date": nd.isoformat()})
                except ApiError as ex:
                    self.ev("holiday_move_rejected", d=d0, nd=nd, status=ex.status, resp=ex.body)
                    continue
                m = dict(t.custom); nm = m.pop(d0); m[nd] = nm
                t.set_custom_holidays(m)
                self.custom_ids[nd] = self.custom_ids.pop(d0)
                self.ev("holiday_move", d=d0, nd=nd)
                self.stats["hol_move"] += 1
        self.compare_holidays(t.state, sorted({d.year for d in cdates} | {2026}))

    def compare_all(self, ps, rng, phase):
        self.stats["compare_phase_" + phase] += 1
        self.compare_stored(ps)
        years = getattr(self.args, "years", None) or (2024, 2025, 2026, 2027)
        months = [(y, m) for y in years for m in range(1, 13)]
        weeks = set({date(2026, 12, 21), date(2026, 12, 28), date(2026, 12, 14), date(2027, 1, 4),
                        date(2025, 12, 29), date(2024, 12, 30), date(2026, 3, 23), date(2026, 10, 19),
                        date(2024, 2, 26)} |
                       {date(2024, 1, 1) + timedelta(7 * rng.randrange(0, 156)) for _ in range(6)})
        # Wochen mit unbezahlten Fehltagen von Fixmodus-Personen; Wechsel über Jahreswechsel/KW 53
        oth = sorted({a.d for p in ps for a in p.absences if a.type == OTHER and p.__dict__.get("kind") == "minijob"})
        weeks |= set(rng.sample(oth, min(8, len(oth))))
        weeks |= {date(2025, 12, 22), date(2026, 1, 5), date(2027, 12, 27)}
        weeks = sorted({w - timedelta(w.weekday()) for w in weeks})
        self.compare_reports(ps, months, weeks)
        self.compare_min_warnings(ps)
        dash = [p for p in ps if rng.random() < self.args.dash_share]
        self.compare_dashboard(dash)
        jr = [p for p in ps if rng.random() < self.args.journal_share]
        self.compare_journal(jr, rng)

    # ---- Mindesturlaub-Hinweis und „Urlaub ergänzen“ ---------------------------------------------
    def cmp_warnings(self, surface, p, app_list, years=None):
        t = self.t
        years = years or (TODAY.year, TODAY.year + 1)
        app = {w["year"]: w for w in (app_list or [])}
        for y in years:
            ref = t.statutory_warning(p, y)
            k = str(y)
            self.cmp(surface + ".present", p, k, "ja" if y in app else "nein", "ja" if ref else "nein")
            if ref and y in app:
                w = app[y]
                self.cmp(surface + ".entered", p, k, w["entered_days"], ref["entered_days"], tol=TOL_D)
                self.cmp(surface + ".statutory", p, k, w["statutory_days"], ref["statutory_days"], tol=TOL_D)
                self.cmp(surface + ".missing", p, k, w["missing_days"], ref["missing_days"], tol=TOL_D)
                self.cmp(surface + ".supplement", p, k, w["supplement_days"], p.supp.get(y, F(0)), tol=TOL_D)
                self.ev("minwarn", key=p.key, year=y, app=w["reason_code"], ref=ref["case"])
        for y in app:
            if y not in years:
                self.cmp(surface + ".extra_year", p, str(y), "ja", "nein")

    def compare_min_warnings(self, ps):
        ids = {p.id: p for p in ps}
        for row in self.api.get("/admin/users-overview", year=TODAY.year, include_inactive="true"):
            p = ids.get(row["user_id"])
            if p is not None:
                self.cmp_warnings("minwarn.overview", p, row.get("vacation_minimum_warnings"))

    def supplement(self, rng, p: Person):
        t = self.t
        y = rng.choice([TODAY.year, TODAY.year, TODAY.year + 1, TODAY.year - 1])
        w = t.statutory_warning(p, y)
        if w and rng.random() < 0.7:
            days = w["missing_days"]
        else:
            days = rng.choice([F(0), F(1, 2), F(1), F(17, 10), F(5), F(25, 100), F(3, 100), F(123, 10)])
        try:
            r = self.api.put(f"/admin/users/{p.id}/vacation-supplements/{y}", {"days": float(days), "note": "Ref ergänzt"})
            if t.year_outside(p, y) or t.year_closed(y) or (days * 10).denominator != 1:
                self.cmp("supplement.rejected", p, str(y), "angenommen", "abgelehnt")
        except ApiError as ex:
            # Hundertstel → 422, außerhalb → 400, abgeschlossen → 409
            # Schema-Prüfung (422) vor Fenster (400) und Abschluss (409) — beobachtete Reihenfolge, fachlich gleichwertig
            exp = "422" if (days * 10).denominator != 1 else "409" if t.year_closed(y) else "400" if t.year_outside(p, y) else "angenommen"
            self.ev("supplement_rejected", key=p.key, year=y, status=ex.status, resp=ex.body,
                    ref_outside=t.year_outside(p, y), ref_closed=t.year_closed(y), days=days)
            self.stats["supplement_rejected"] += 1
            self.cmp("supplement.rejected", p, str(y), str(ex.status), exp)
            return
        before = self.closure_types(p)
        t.set_supplement(p, y, days)              # Re-Split des Jahres
        if days > 0 and y in (TODAY.year, TODAY.year + 1):
            self.stats["supplement_" + ("fills" if w and days == w["missing_days"] else "other")] += 1
        self.stats["supplements"] += 1
        self.ev("supplement", key=p.key, year=y, days=days, had_warning=bool(w))
        self.cmp_warnings("minwarn.put", p, r.get("warnings"))
        self.cmp_resplit_hint("supplement", p, before, r)
        # Vacation-Konto sofort (Anspruch/Rest steigen um genau den Zusatz)
        row = [x for x in self.api.get("/admin/users-overview", year=y, include_inactive="true") if x["user_id"] == p.id]
        if row:
            acc = t.vacation(p, y)
            self.cmp("supplement.budget_days", p, str(y), row[0]["vacation"]["budget_days"], acc["budget_days"], tol=TOL_D,
                     alt=self.evenalt(lambda: t.vacation(p, y)["budget_days"]) +
                     [("anzeige_halbgerade_0_1", F(R.q(acc["budget_days"], 1, R.ROUND_HALF_EVEN)))])
            self.cmp("supplement.remaining_days", p, str(y), row[0]["vacation"]["remaining_days"], acc["remaining_days"], tol=TOL_D,
                     alt=self.evenalt(lambda: t.vacation(p, y)["remaining_days"]) +
                     [("anzeige_halbgerade_0_1", F(R.q(acc["remaining_days"], 1, R.ROUND_HALF_EVEN)))])

    def flush_summary(self):
        summ = {"seed": self.args.seed, "batches_done": self.batch + 1 if self.batch is not None else 0,
                "persons": len(self.t.persons), "api_calls": self.api.calls,
                "stats": dict(self.stats), "mismatches": dict(self.mism),
                "examples": {k: v for k, v in self.mism_examples.items()}}
        with open(os.path.join(self.out, "summary.json"), "w") as f:
            json.dump(summ, f, indent=1, default=str, ensure_ascii=False)
        # je Prozess eine eigene Zusammenfassung (summary.json gilt nur für den letzten Prozess)
        with open(os.path.join(self.out, f"summary-p{os.getpid()}.json"), "w") as f:
            json.dump(summ, f, indent=1, default=str, ensure_ascii=False)
