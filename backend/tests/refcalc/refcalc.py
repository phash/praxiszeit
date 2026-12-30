"""Unabhängiger Referenzrechner für PraxisZeit (ohne Blick in den App-Code geschrieben).

Quelle ausschließlich die Fachbeschreibung: docs/BERECHNUNGEN.md (zitiert als „BER §x"),
docs/GLOSSAR.md („GLO §x"), CLAUDE.md (Regelkurzfassung, „CMD") und das Handbuch
(frontend/src/handbuch/content/rechenbeispiele.json, „RB <id>"). Kein App-Code gelesen,
keine App-Importe. Rechnet in ganzen Minuten bzw. fractions.Fraction, nie float.

Aufbau: ein Ereignis-Modell (Tenant + Person). Der Treiber wendet jedes Ereignis
gleichzeitig auf die App (API) und auf dieses Modell an; das Modell sagt die
Nebenwirkungen (gebuchte Abwesenheitstage, Kappung, Rückrechnung, Betriebsferien-
Aufteilung) voraus und berechnet danach alle Flächen von Grund auf.

Unklare Regeln stehen als OFFEN-<n> im Kommentar und in OPEN_QUESTIONS.
"""
from __future__ import annotations
import math

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
from fractions import Fraction as F
from typing import Dict, List, Optional, Tuple

ZERO = F(0)
HALF = F(1, 2)
ONE = F(1)

VACATION, SICK, TRAINING, OVERTIME, PAID_LEAVE, OTHER = (
    "vacation", "sick", "training", "overtime", "paid_leave", "other")
# BER §6: welche Typen das Soll senken, welche gutgeschrieben werden
SOLL_REDUCING = {VACATION, OTHER, PAID_LEAVE}
CREDITED = {SICK, TRAINING}
# BER §6.1: base_behavior -> Typ (unveränderlich)
BEHAVIOR_TO_TYPE = {"worked": TRAINING, "paid_free": PAID_LEAVE,
                    "overtime_comp": OVERTIME, "unpaid_free": OTHER}

OPEN_QUESTIONS = {
    "OFFEN-1": "BER §5: F1-Soll 'min(Tagessoll, gearbeitet)' nur bei GANZTÄGIGER soll-senkender "
               "Abwesenheit; Halbtag + Arbeit rechnet hier Soll = 0,5 × Tagessoll (unabhängig von der Arbeit).",
    "OFFEN-2": "BER §8.1 vs CMD: vor der ersten Verlaufszeile gelten laut §8.1 die Werte der ERSTEN Zeile, "
               "laut CMD/BER TZ-E die Benutzerzeile (= heutiger Stand). Referenz: Benutzerzeile; Szenarien meiden den Bereich.",
    "OFFEN-3": "BER §8.1: Monatsanteil eines Vertragsabschnitts, der mitten im Monat beginnt — Referenz rechnet tagesgenau "
               "(Tage/Monatstage), wie beim Ein-/Austritt.",
    "OFFEN-4": "BER §10.5: festes Monats-Soll mit Saldo-Stichtag im laufenden Monat (anteilig? voll?) nicht beschrieben.",
    "OFFEN-6": "BER §9.4 vs CMD: Aufteilung Urlaub/Überstundenausgleich 'Rest ≥ Tageskosten' (BER) bzw. "
               "'Rest ≥ 1 ganzer Tag' (CMD). Unterschied nur bei 0,5-Tagen.",
    "OFFEN-7": "BER §7.2: Konto ohne Übertrag beginnt im Monat des ersten Zeiteintrags; Wert ohne Zeiteintrag "
               "(nur Abwesenheiten) nicht beschrieben (Referenz: 0, kein Verlauf).",
    "OFFEN-8": "AC-11 (CMD): 'free'-Sondertag wird bei allen Abwesenheitstypen (nicht nur Urlaub) übersprungen? "
               "Referenz: alle Typen.",
    "OFFEN-9": "Stichtag für künftige Monate/Jahre (bis_heute) nicht beschrieben (Referenz: alles nach dem Stichtag zählt 0).",
    "OFFEN-10": "Netto über die Sommerzeitumstellung: Referenz rechnet Wanduhr-Differenz (BER §4 Formel mit Uhrzeiten).",
    "OFFEN-11": "BER §8.1 Stundenfelder des Urlaubskontos bei free+counts_as_vacation-Sondertagen (used_hours) nicht beschrieben.",
}


# ---------------------------------------------------------------------------
# Kalender: Ostern (Meeus/Jones/Butcher, gregorianisch) und Feiertage je Land
# ---------------------------------------------------------------------------
def easter(y: int) -> date:
    a = y % 19
    b, c = divmod(y, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(y, month, day + 1)


STATES = ["Baden-Württemberg", "Bayern", "Berlin", "Brandenburg", "Bremen", "Hamburg", "Hessen",
          "Mecklenburg-Vorpommern", "Niedersachsen", "Nordrhein-Westfalen", "Rheinland-Pfalz",
          "Saarland", "Sachsen", "Sachsen-Anhalt", "Schleswig-Holstein", "Thüringen"]
_ABBR = dict(zip(STATES, ["BW", "BY", "BE", "BB", "HB", "HH", "HE", "MV", "NI", "NW", "RP",
                          "SL", "SN", "ST", "SH", "TH"]))


def holidays_for(state: str, y: int) -> Dict[date, str]:
    """Gesetzliche Feiertage nach Landesrecht (öffentliche Quellen, selbst berechnet).
    Augsburger Friedensfest (nur Stadt Augsburg) nicht enthalten; Mariä Himmelfahrt in BY
    (Gemeinden mit überwiegend katholischer Bevölkerung) wie die App landesweit."""
    s = _ABBR[state]
    e = easter(y)
    h = {date(y, 1, 1): "Neujahr", e - timedelta(2): "Karfreitag", e + timedelta(1): "Ostermontag",
         date(y, 5, 1): "Tag der Arbeit", e + timedelta(39): "Christi Himmelfahrt",
         e + timedelta(50): "Pfingstmontag", date(y, 10, 3): "Tag der Deutschen Einheit",
         date(y, 12, 25): "1. Weihnachtstag", date(y, 12, 26): "2. Weihnachtstag"}
    if s in ("BW", "BY", "ST"):
        h[date(y, 1, 6)] = "Heilige Drei Könige"
    if (s == "BE" and y >= 2019) or (s == "MV" and y >= 2023):
        h[date(y, 3, 8)] = "Internationaler Frauentag"
    if s == "BE" and y == 2025:
        h[date(2025, 5, 8)] = "80. Jahrestag der Befreiung"   # einmalig (Berliner FTG-Änderung)
    if s == "BB":
        h[e] = "Ostersonntag"
        h[e + timedelta(49)] = "Pfingstsonntag"
    if s in ("BW", "BY", "HE", "NW", "RP", "SL"):
        h[e + timedelta(60)] = "Fronleichnam"
    if s in ("BY", "SL"):
        h[date(y, 8, 15)] = "Mariä Himmelfahrt"
    if s == "TH" and y >= 2019:
        h[date(y, 9, 20)] = "Weltkindertag"
    if s in ("BB", "MV", "SN", "ST", "TH") or (s in ("HB", "HH", "NI", "SH") and y >= 2018):
        h[date(y, 10, 31)] = "Reformationstag"
    if s in ("BW", "BY", "NW", "RP", "SL"):
        h[date(y, 11, 1)] = "Allerheiligen"
    if s == "SN":
        d = date(y, 11, 22)
        while d.weekday() != 2:   # Mittwoch vor dem 23.11.
            d -= timedelta(1)
        h[d] = "Buß- und Bettag"
    return h


def daterange(a: date, b: date):
    d = a
    while d <= b:
        yield d
        d += timedelta(1)


def month_days(y, m):
    return calendar.monthrange(y, m)[1]


def q(x: F, places: int = 2, mode=ROUND_HALF_UP) -> Decimal:
    """Anzeige-Rundung (BER §4: gerundet erst für die Anzeige)."""
    return (Decimal(x.numerator) / Decimal(x.denominator)).quantize(Decimal(1).scaleb(-places), rounding=mode)


def q6(x: F) -> F:
    """BER §3.3: quantize(0,000001, ROUND_HALF_EVEN)."""
    d = (Decimal(x.numerator) / Decimal(x.denominator)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_EVEN)
    return F(d)


def hm(s: str) -> int:
    h, m = s.split(":")[:2]
    return int(h) * 60 + int(m)


def fmt_hm(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


# ---------------------------------------------------------------------------
# Vertrag (BER §2, §3)
# ---------------------------------------------------------------------------
@dataclass
class DayBlocks:
    blocks: List[Tuple[int, int]]   # Minuten
    pause: Optional[int] = 0        # None = Altfenster (nur Kappung) – hier nicht erzeugt


@dataclass
class RotWeek:
    hours: List[F]
    blocks: Optional[List[DayBlocks]] = None


@dataclass
class Contract:
    mode: str                       # even | daily | blocks | rotation
    weekly: F = ZERO
    wdpw: int = 5
    hours: List[F] = field(default_factory=lambda: [ZERO] * 5)
    blocks: Optional[List[DayBlocks]] = None
    rot_anchor: Optional[date] = None
    rot_weeks: Optional[List[RotWeek]] = None
    vacation_days: F = F(30)
    track: bool = True
    milog: bool = False
    agreed: Optional[F] = None
    fixed: bool = False

    def copy(self, **kw):
        d = dict(self.__dict__)
        d.update(kw)
        return Contract(**d)

    # BER §3.3: Ableitung aus Blöcken
    @staticmethod
    def derive_block_hours(blocks: List[DayBlocks]) -> List[F]:
        out = []
        for db in blocks:
            if not db.blocks:
                out.append(ZERO)
                continue
            mins = sum(e - s for s, e in db.blocks) - (db.pause or 0)
            out.append(q6(F(mins, 60)))
        return out

    @classmethod
    def even(cls, weekly, wdpw=5, **kw):
        return cls("even", weekly=F(weekly), wdpw=wdpw, **kw)

    @classmethod
    def daily(cls, hours, **kw):
        hs = [F(h) for h in hours]
        return cls("daily", weekly=sum(hs, ZERO), wdpw=max(1, sum(1 for h in hs if h > 0)), hours=hs, **kw)

    @classmethod
    def with_blocks(cls, blocks: List[DayBlocks], **kw):
        hs = cls.derive_block_hours(blocks)
        return cls("blocks", weekly=sum(hs, ZERO), wdpw=sum(1 for b in blocks if b.blocks), hours=hs,
                   blocks=blocks, **kw)

    @classmethod
    def rotation(cls, anchor: date, weeks: List[RotWeek], **kw):
        # BER §3.3a: Stichtag auf den Montag normiert; Spalten = Mittel über den Zyklus
        anchor = anchor - timedelta(anchor.weekday())
        for w in weeks:
            if w.blocks is not None:
                w.hours = cls.derive_block_hours(w.blocks)
        n = len(weeks)
        weekly = sum((sum(w.hours, ZERO) for w in weeks), ZERO) / n
        mean_days = F(sum(sum(1 for h in w.hours if h > 0) for w in weeks), n)
        md = Decimal(mean_days.numerator) / Decimal(mean_days.denominator)
        wdpw = max(1, int(md.quantize(Decimal(1), rounding=ROUND_HALF_UP)))   # kaufmännisch gerundet
        hours = [sum((w.hours[i] for w in weeks), ZERO) / n for i in range(5)]
        return cls("rotation", weekly=weekly, wdpw=wdpw, hours=hours, rot_anchor=anchor, rot_weeks=weeks, **kw)

    # BER §3.3a: Zykluswoche
    def rot_index(self, d: date) -> int:
        return ((d - self.rot_anchor).days // 7) % len(self.rot_weeks)

    def day_hours(self, d: date) -> F:
        """Tagessoll laut Snapshot ohne Feiertag/Sondertag (BER §3.1–3.3a)."""
        wd = d.weekday()
        if wd >= 5 or not self.track:          # BER §3.4
            return ZERO
        if self.mode == "even":
            return self.weekly / self.wdpw if self.wdpw else ZERO   # BER §3.1
        if self.mode == "rotation":
            return self.rot_weeks[self.rot_index(d)].hours[wd]     # BER §3.3a
        return self.hours[wd]                                       # BER §3.2/3.3

    def day_blocks(self, d: date) -> Optional[List[Tuple[int, int]]]:
        """None = kein Blockmodell; [] = Blockmodell, Tag ohne Blöcke (BER §4.1 Nr. 3)."""
        wd = d.weekday()
        if self.mode == "blocks":
            return list(self.blocks[wd].blocks) if wd < 5 else None
        if self.mode == "rotation" and self.rot_weeks[0].blocks is not None:
            if wd >= 5:
                return None
            return list(self.rot_weeks[self.rot_index(d)].blocks[wd].blocks)
        return None

    def avg_day(self) -> F:
        """BER §8.1/§3.3a: Tagessoll fürs Urlaubskonto in Stunden."""
        if self.mode == "rotation":
            tot = sum((sum(w.hours, ZERO) for w in self.rot_weeks), ZERO)
            days = sum(sum(1 for h in w.hours if h > 0) for w in self.rot_weeks)
            return tot / days if days else ZERO
        return self.weekly / self.wdpw if self.wdpw else ZERO


# ---------------------------------------------------------------------------
# Personen-Daten
# ---------------------------------------------------------------------------
@dataclass
class Row:
    eff: date
    c: Contract
    kind: str = "change"       # change | baseline | gap
    id: Optional[str] = None


@dataclass
class Entry:
    id: Optional[str]
    d: date
    raw_s: int
    raw_e: int
    brk: int
    eff_s: int = 0
    eff_e: int = 0
    unc: int = 0
    override: bool = False
    clamped: bool = False
    auto_closed: bool = False

    def net_min(self) -> int:
        # BER §4: max(0, Ende − Beginn − Pause − uncredited)
        return max(0, self.eff_e - self.eff_s - self.brk - self.unc)

    def net(self) -> F:
        return F(self.net_min(), 60)

    def not_credited(self) -> int:
        # BER §4.1 „Nicht angerechnet" = Lücke + an der Hülle abgeschnitten
        back = 0 if self.auto_closed else (self.raw_e - self.eff_e)   # Auto-Close: Endseite zählt nicht
        return self.unc + (self.eff_s - self.raw_s) + back


@dataclass
class Absence:
    id: Optional[str]
    d: date
    type: str
    hours: F
    half: bool = False
    closure_id: Optional[str] = None
    reason: Optional[str] = None


@dataclass
class Closure:
    id: Optional[str]
    name: str
    start: date
    end: date
    cav: bool = True


@dataclass
class Person:
    key: str
    initial: Contract
    first: Optional[date] = None
    last: Optional[date] = None
    receives_closures: bool = True
    active: bool = True
    id: Optional[str] = None
    rows: List[Row] = field(default_factory=list)
    entries: List[Entry] = field(default_factory=list)
    absences: List[Absence] = field(default_factory=list)
    carry: Dict[int, Tuple[F, F, str]] = field(default_factory=dict)  # year -> (ot, vac, source)
    supp: Dict[int, F] = field(default_factory=dict)   # „Urlaub ergänzen“ (BER §8.1, Migration 081) year -> Tage
    taken_before: Dict[int, F] = field(default_factory=dict)   # Urlaub vor dem Start (BER §8.2.1) year -> Tage, 0 = geprüft
    created: Optional[date] = None   # in PraxisZeit angelegt am (None = heute)


class Booking400(Exception):
    pass


# ---------------------------------------------------------------------------
# Mandant + Rechenregeln
# ---------------------------------------------------------------------------
class Tenant:
    def __init__(self, state="Bayern", today=date(2026, 12, 24), years=range(2023, 2029)):
        self.today = today
        self.years = list(years)
        self.state = state
        self.custom: Dict[date, str] = {}
        self.special = {(12, 24): ("working_day", F(4), True), (12, 31): ("working_day", F(4), True)}
        self.reduced: Dict[date, F] = {}
        self.grace = 15
        self.flag314 = False
        self.round_mode = ROUND_HALF_UP   # Anspruch auf 0,1 (Doku: „gerundet“); Variante: ROUND_HALF_EVEN
        self.round_cum = False    # Anzeige: Woche = gerundetes S'(Ende) − gerundetes S'(Vortag) (BER §10.5)
        # Standard = Verhalten der App („Code gewollt, Doku veraltet“): Feiertag bzw. bezahlter
        # Fehltag mit Eintrag auf geplantem Tag schreibt den nicht gearbeiteten Rest gut. False = Wortlaut BER §10.5.
        self.fixed_fill = True
        self.closures: List[Closure] = []
        self.persons: List[Person] = []
        self._recompute_holidays()

    # ---- Konfiguration -------------------------------------------------------
    def _recompute_holidays(self):
        self.hol = {}
        for y in self.years:
            self.hol.update(holidays_for(self.state, y))
        self.hol.update(self.custom)

    def set_state(self, state):
        old = dict(self.hol)
        self.state = state
        self._recompute_holidays()
        return self._holiday_changed(old)

    def set_custom_holidays(self, mapping: Dict[date, str]):
        old = dict(self.hol)
        self.custom = dict(mapping)
        self._recompute_holidays()
        return self._holiday_changed(old)

    def add_custom_holiday(self, d: date, name: str):
        m = dict(self.custom); m[d] = name
        return self.set_custom_holidays(m)

    def remove_custom_holiday(self, d: date):
        m = dict(self.custom); m.pop(d, None)
        return self.set_custom_holidays(m)

    def _holiday_changed(self, old: Dict[date, str]):
        """BER §9.3 („Dasselbe gilt für Feiertage“): jede
        Feiertagsänderung bucht die Schließtage an den betroffenen Daten neu (weggefallener Feiertag → Schließtag,
        neuer Feiertag → Buchung entfällt) und lässt den #314-Re-Split für jedes betroffene OFFENE Jahr laufen,
        auch ohne Schließung am Datum. Abgeschlossene Jahre: nichts. Kappungen bleiben stehen."""
        self.thaw()
        changed = {d for d in set(old) | set(self.hol) if (d in old) != (d in self.hol)}
        open_years = {d.year for d in changed if not self.year_closed(d.year)}
        for cl in self.closures:
            for d in sorted(changed):
                if not (cl.start <= d <= cl.end) or self.year_closed(d.year):
                    continue
                for p in self.persons:
                    if not p.active:
                        continue
                    p.absences = [a for a in p.absences if not (a.closure_id == cl.id and a.d == d)]
                    if d in self.closure_days_for(p, cl):
                        typ = VACATION if cl.cav else PAID_LEAVE
                        p.absences.append(Absence(None, d, typ, self.closure_hours(p, d), False, cl.id))
        for p in self.persons:
            if p.active:
                self.resplit_all(p, open_years)
        return changed

    # ---- Tagesmerkmale ------------------------------------------------------
    def is_holiday(self, d: date) -> bool:
        return d in self.hol

    def special_mode(self, d: date):
        return self.special.get((d.month, d.day))

    def is_free_special(self, d: date) -> bool:
        sm = self.special_mode(d)
        return bool(sm) and sm[0] == "free"

    # ---- Vertrag je Datum (BER §2 Historie, TZ-E Basis-/Lückenzeile) ----------
    @staticmethod
    def _row_at(p: Person, d: date) -> Optional[Row]:
        best = None
        for r in p.rows:
            if r.eff <= d and (best is None or r.eff > best.eff):
                best = r
        return best

    def user_row(self, p: Person) -> Contract:
        # CMD: users.* = aktueller Wert UND Rückfall vor der ersten Zeile (Spiegel des heutigen Stands)
        r = self._row_at(p, self.today)
        if r is not None:
            return r.c
        if p.rows:
            return min(p.rows, key=lambda r: r.eff).c
        return p.initial

    def contract(self, p: Person, d: date) -> Contract:
        r = self._row_at(p, d)
        if r is not None:
            return r.c
        if p.rows:                                          # OFFEN-2 geklärt (beobachtet): Werte der ersten Zeile
            return min(p.rows, key=lambda x: x.eff).c
        return p.initial

    def in_window(self, p: Person, d: date) -> bool:
        # BER §12.3
        return (p.first is None or d >= p.first) and (p.last is None or d <= p.last)

    def track(self, p: Person, d: date) -> bool:
        return self.contract(p, d).track       # BER §10.4a track_hours je Tag

    def t_raw(self, p: Person, d: date) -> F:
        """Tagessoll laut Snapshot (ungewichtet; ohne Feiertag/Sondertag)."""
        return self.contract(p, d).day_hours(d)

    def special_target(self, d: date, t: F) -> F:
        """BER §12.2 special_day_target: Sondertag 24./31.12. bzw. verkürzter Tag."""
        sm = self.special_mode(d)
        if sm:
            mode, x, _ = sm
            if mode == "half_day":
                return t * HALF
            if mode == "free":
                return ZERO
            if mode == "max_hours":
                return min(t, x)
            return t
        if d in self.reduced:
            return min(t, self.reduced[d])
        return t

    def t_eff(self, p: Person, d: date) -> F:
        """Tagessoll eines Tages fürs Soll: Wochenende/Feiertag 0, dann Sondertag (BER §3.4, §5, §12.2)."""
        if d.weekday() >= 5 or self.is_holiday(d):
            return ZERO
        return self.special_target(d, self.t_raw(p, d))

    def credit_weight(self, p: Person, d: date) -> F:
        """BER §4.2 Tabelle credit_day_weight."""
        if d.weekday() >= 5 or self.is_holiday(d):
            return ZERO
        sm = self.special_mode(d)
        t = self.t_raw(p, d)
        if sm:
            mode, x, _ = sm
            if mode == "half_day":
                return HALF
            if mode == "free":
                return ZERO
            if mode == "max_hours":
                return min(t, x) / t if t > 0 else ZERO
            return ONE
        if d in self.reduced:
            x = self.reduced[d]
            return min(t, x) / t if t > 0 else ZERO
        return ONE

    def hsw(self, d: date) -> F:
        """BER §8.2/§12.2 half_special_day_weight: 0,5 bei half_day/max_hours bzw. verkürztem Tag."""
        sm = self.special_mode(d)
        if sm:
            return HALF if sm[0] in ("half_day", "max_hours") else ONE
        if d in self.reduced:
            return HALF
        return ONE

    # ---- Kappung (BER §4.1) -------------------------------------------------
    def credit_blocks(self, p: Person, d: date):
        """None = nicht kappen; [] = nichts anrechnen; sonst Blockliste."""
        if not self.track(p, d) or d.weekday() >= 5 or self.is_holiday(d) or self.is_free_special(d):
            return None
        return self.contract(p, d).day_blocks(d)

    def clamp(self, raw_s: int, raw_e: int, blocks, g: int):
        if blocks is None:
            return raw_s, raw_e, 0, False
        if not blocks:                          # Werktag ohne Blöcke -> zusammenziehen
            return raw_s, raw_s, 0, True
        hs, he = blocks[0][0] - g, blocks[-1][1] + g
        if raw_e <= hs or raw_s >= he:          # ganz außerhalb der Hülle
            return raw_s, raw_s, 0, True
        es, ee = max(raw_s, hs), min(raw_e, he)
        unc = 0
        for (s1, e1), (s2, e2) in zip(blocks, blocks[1:]):
            gs, ge = e1 + g, s2 - g             # Lücke an beiden Rändern um g geschrumpft
            if ge > gs:
                unc += max(0, min(ee, ge) - max(es, gs))
        return es, ee, unc, (es != raw_s or ee != raw_e)

    def apply_clamp(self, p: Person, e: Entry):
        if e.override:                          # BER §4.1 Anerkennen
            e.eff_s, e.eff_e, e.unc = e.raw_s, e.raw_e, 0
            return
        e.eff_s, e.eff_e, e.unc, e.clamped = self.clamp(e.raw_s, e.raw_e, self.credit_blocks(p, e.d), self.grace)

    # ---- Tagesrechnung ------------------------------------------------------
    # Rechen-Cache: nur während einer Auswertung gültig (freeze/thaw durch den Treiber)
    def freeze(self, p: Person):
        ei, ai = {}, {}
        for e in p.entries:
            ei.setdefault(e.d, []).append(e)
        for a in p.absences:
            ai.setdefault(a.d, []).append(a)
        p.__dict__["_ix"] = (ei, ai, {})

    def thaw(self, p: Person = None):
        for x in ([p] if p else self.persons):
            x.__dict__.pop("_ix", None)

    def day_entries(self, p, d):
        ix = p.__dict__.get("_ix")
        if ix is not None:
            return ix[0].get(d, [])
        return [e for e in p.entries if e.d == d]

    def day_absences(self, p, d):
        ix = p.__dict__.get("_ix")
        if ix is not None:
            return ix[1].get(d, [])
        return [a for a in p.absences if a.d == d]

    def add_entry(self, p: Person, e: Entry):
        self.thaw(p)
        self.apply_clamp(p, e)
        p.entries.append(e)
        self.reapply_f1_for_day(p, e.d)
        return e

    def edit_entry(self, p: Person, e: Entry, raw_s: Optional[int] = None, raw_e: Optional[int] = None,
                   brk: Optional[int] = None):
        """Bearbeiten (Verwaltung) – Rohstempel neu, Kappung mit gespeichertem Puffer, danach Misch-Tag."""
        self.thaw(p)
        if raw_s is not None:
            e.raw_s = raw_s
        if raw_e is not None:
            e.raw_e = raw_e
        if brk is not None:
            e.brk = brk
        self.apply_clamp(p, e)
        self.reapply_f1_for_day(p, e.d)
        return e

    def delete_entry(self, p: Person, e: Entry):
        self.thaw(p)
        p.entries.remove(e)
        self.reapply_f1_for_day(p, e.d)

    def reapply_f1_for_day(self, p: Person, d: date):
        """BER §4.1 Anerkennen / TZ-E Misch-Tage: Abwesenheiten des Tages auf den nicht gearbeiteten
        Rest klemmen (in beide Richtungen; ohne Eintrag zurück auf das volle (½) Tagessoll)."""
        for a in self.day_absences(p, d):
            if a.type == OVERTIME:
                continue
            if not self.in_window(p, d) or not self.track(p, d):
                continue
            if d.weekday() >= 5 or self.is_holiday(d):
                continue
            t = self.t_raw(p, d)
            if t == 0:
                continue
            if a.closure_id:
                th = self.special_target(d, t)
                th = th * HALF if a.half else th
                if self.day_entries(p, d):
                    th = max(ZERO, th - self.day_net(p, d))
                a.hours = th
                continue
            th = t * HALF if a.half else t
            a.hours = self.f1_hours(p, d, th) if self.day_entries(p, d) else th

    def day_net(self, p, d) -> F:
        return sum((e.net() for e in self.day_entries(p, d)), ZERO)

    def day_soll(self, p: Person, d: date) -> F:
        ix = p.__dict__.get("_ix")
        if ix is not None:
            k = ("s", d)
            if k not in ix[2]:
                ix[2][k] = self._day_soll(p, d)
            return ix[2][k]
        return self._day_soll(p, d)

    def _day_soll(self, p: Person, d: date) -> F:
        """BER §5 (Schleife je Tag)."""
        if not self.in_window(p, d) or not self.track(p, d):
            return ZERO
        t = self.t_eff(p, d)
        if t == 0:
            return ZERO
        red = [a for a in self.day_absences(p, d) if a.type in SOLL_REDUCING]
        if red:
            a = red[0]
            if a.half:
                return t * HALF                # OFFEN-1
            ents = self.day_entries(p, d)
            if ents:                            # F1: Soll = min(Tagessoll, gearbeitet)
                return min(t, self.day_net(p, d))
            return ZERO
        return t

    def day_credit(self, p: Person, d: date) -> F:
        """BER §4.2: Gutschrift SICK/TRAINING × Tagesgewicht."""
        w = self.credit_weight(p, d)
        return sum((a.hours * w for a in self.day_absences(p, d) if a.type in CREDITED), ZERO)

    def day_ist(self, p: Person, d: date) -> F:
        ix = p.__dict__.get("_ix")
        if ix is not None:
            k = ("i", d)
            if k not in ix[2]:
                ix[2][k] = self._day_ist(p, d)
            return ix[2][k]
        return self._day_ist(p, d)

    def never_tracked(self, p: Person) -> bool:
        return not p.initial.track and all(not r.c.track for r in p.rows)

    def _day_ist(self, p: Person, d: date) -> F:
        if not self.in_window(p, d):
            return ZERO
        if not self.track(p, d):
            # BER §12.1/§10.4a: Tage ohne Stundenzählung zählen kein Ist (auch wer nie zählte;
            # früher mit der Ausnahme „nie gezählt“)
            return ZERO
        return self.day_net(p, d) + self.day_credit(p, d)

    # ---- Fixmodus (BER §10.5) ----------------------------------------------
    def month_fixed(self, p: Person, y: int, m: int) -> bool:
        c = self.contract(p, date(y, m, 1))   # BER §10.4a: je Monat ab Monatserstem
        return bool(c.fixed and c.agreed and c.track and c.milog)

    def planned(self, p: Person, d: date) -> F:
        c = self.contract(p, d)
        if d.weekday() >= 5:
            return ZERO
        h = c.day_hours(d) if c.mode != "even" else c.weekly / c.wdpw
        sm = self.special_mode(d)
        if sm and sm[0] == "max_hours":
            h = min(h, sm[1])
        elif sm and sm[0] == "half_day":
            h = h * HALF            # BER §10.5: halber Feiertag halbiert die Planung, „frei“ lässt sie stehen
        elif d in self.reduced and not sm:
            h = min(h, self.reduced[d])           # BER §12.2 Tabelle „Fix-Modus"
        return h

    def fixed_holiday(self, d: date) -> bool:
        """BER §10.5: beim festen Monats-Soll gilt der freie 24./31.12. wie ein gesetzlicher Feiertag."""
        return self.is_holiday(d) or self.is_free_special(d)

    def fixed_series(self, p: Person, y: int, m: int, bound: int) -> List[F]:
        """BER §10.5: S(k) = agreed × Fenstertage(1..k) ÷ Tage des Monats − Σ Minderung OTHER(1..k), ≥ 0;
        S'(k) = min(S(j), k ≤ j ≤ bound). Liefert S'(0..bound) (S'(0) = 0).
        Nenner: Kalendertage des Monats (sonst wäre Σ Wochen ≠ anteiliges Monats-Soll; Doku sagt
        „Fenstertage des Monats“)."""
        c = self.contract(p, date(y, m, 1))
        n = month_days(y, m)
        S = [ZERO]
        w = ZERO
        red = ZERO
        for k in range(1, bound + 1):
            d = date(y, m, k)
            if self.in_window(p, d):
                w += 1
                pl = self.planned(p, d)
                oth = [a for a in self.day_absences(p, d) if a.type == OTHER]
                if pl > 0 and oth and not self.fixed_holiday(d):   # beobachtet: Feiertag gewinnt (OTHER mindert dort nicht)
                    r_ = pl * (HALF if oth[0].half else ONE)
                    if self.day_entries(p, d):
                        # beobachtet (Doku-Lücke BER §10.5): am Misch-Tag mindert nur der nicht gearbeitete
                        # Rest (= F1-geklemmte Stunden der OTHER-Zeile), analog F1 im Normalmodus
                        r_ = min(r_, oth[0].hours)
                    red += r_
            S.append(max(ZERO, c.agreed * w / n - red))
        Sp = list(S)
        for k in range(bound - 1, -1, -1):
            Sp[k] = min(Sp[k], Sp[k + 1])
        return Sp

    def fixed_month(self, p: Person, y: int, m: int, upto: Optional[date] = None, frm: Optional[date] = None,
                    bound: Optional[date] = None) -> Tuple[F, F]:
        """upto: Ende des Teilzeitraums, frm: Beginn; bound: Monatsende bzw. Stichtag für S'."""
        n = month_days(y, m)
        days = [date(y, m, k) for k in range(1, n + 1)]
        win = [d for d in days if self.in_window(p, d) and (upto is None or d <= upto) and (frm is None or d >= frm)]
        e = (upto or date(y, m, n)).day
        bd = min(n, bound.day if (bound and bound.year == y and bound.month == m) else n)
        bd = max(bd, e)
        Sp = self.fixed_series(p, y, m, bd)
        a0 = (frm.day if frm else 1) - 1
        soll = Sp[e] - Sp[a0]
        if self.round_cum:
            soll = F(q(Sp[e])) - F(q(Sp[a0]))
        ist = ZERO
        for d in win:
            pl = self.planned(p, d)
            abs_ = self.day_absences(p, d)
            ents = self.day_entries(p, d)
            ist += self.day_net(p, d) + self.day_credit(p, d)
            paid = [a for a in abs_ if a.type in (VACATION, PAID_LEAVE)]
            if self.fixed_fill and pl > 0 and ents and self.fixed_holiday(d):
                ist += max(ZERO, pl - self.day_net(p, d))          # Variante (nicht Doku)
            elif self.fixed_fill and pl > 0 and ents and paid:
                # Variante (beobachtet, nicht Doku): bezahlter Fehltag am Misch-Tag schreibt den Rest gut
                ist += min(pl * (HALF if paid[0].half else ONE), paid[0].hours)
            if pl > 0 and not ents and (self.fixed_holiday(d) or paid):
                ist += pl * (HALF if (paid and paid[0].half and not self.fixed_holiday(d)) else ONE)   # Gutschrift
        return soll, ist

    # ---- Zeiträume ---------------------------------------------------------
    def fill_case(self, p: Person) -> bool:
        """Gibt es einen Fixmonat mit Feiertag auf geplantem Tag, an dem kürzer als geplant gearbeitet wurde?"""
        for e in p.entries:
            d = e.d
            if (self.fixed_holiday(d) or any(a.type in (VACATION, PAID_LEAVE) for a in self.day_absences(p, d))) \
                    and self.month_fixed(p, d.year, d.month) and self.planned(p, d) > 0:
                return True
        return False

    def cutoff(self, p: Person) -> date:
        """BER §7.4: heute, wenn heute ein ausgestempelter Eintrag existiert, sonst gestern."""
        if any(e.d == self.today for e in p.entries):
            return self.today
        return self.today - timedelta(1)

    def range_values(self, p: Person, a: date, b: date, bound: Optional[date] = None) -> Tuple[F, F, bool]:
        """Soll/Ist über [a, b]; Fixmonate als Ganzes. flag=True, wenn ein Fixmonat angeschnitten ist (OFFEN-4)."""
        ix = p.__dict__.get("_ix")
        if ix is not None:
            key = (a, b, bound, self.fixed_fill, self.round_cum)
            if key not in ix[2]:
                ix[2][key] = self._range_values(p, a, b, bound)
            return ix[2][key]
        return self._range_values(p, a, b, bound)

    def _range_values(self, p: Person, a: date, b: date, bound: Optional[date] = None) -> Tuple[F, F, bool]:
        soll = ist = ZERO
        partial_fixed = False
        d = a
        while d <= b:
            y, m = d.year, d.month
            if self.month_fixed(p, y, m):
                me = date(y, m, month_days(y, m))
                if d.day == 1 and me <= b:
                    s, i = self.fixed_month(p, y, m)
                    soll += s
                    ist += i
                else:
                    partial_fixed = True
                    s, i = self.fixed_month(p, y, m, upto=min(b, me), frm=d, bound=bound)
                    soll += s
                    ist += i
                d = me + timedelta(1)
                continue
            soll += self.day_soll(p, d)
            ist += self.day_ist(p, d)
            d += timedelta(1)
        return soll, ist, partial_fixed

    def month_values(self, p, y, m, cutoff: Optional[date] = None):
        a, b = date(y, m, 1), date(y, m, month_days(y, m))
        if cutoff is not None:
            b = min(b, cutoff)
        if b < a:
            return ZERO, ZERO, False
        return self.range_values(p, a, b, bound=cutoff)

    # ---- Überstundenkonto (BER §7.2) ---------------------------------------
    def account_start(self, p: Person, year: int):
        cys = [y for y in p.carry if y <= year]
        if cys:
            cy = max(cys)
            return date(cy, 1, 1), p.carry[cy][0]
        if p.entries:
            fe = min(e.d for e in p.entries)
            return date(fe.year, fe.month, 1), ZERO
        return None, ZERO                         # OFFEN-7

    def account(self, p: Person, upto: date, cutoff: Optional[date] = None, lookahead: bool = True) -> Tuple[F, bool]:
        """lookahead=False: Variante „Konto an einem Tag k im Fixmonat = S(k)“ (beobachtet)."""
        if self.never_tracked(p):
            return ZERO, False      # BER §12.1 „keine Überstundenrechnung“: auch ein Übertrag zählt nicht (beobachtet)
        start, val = self.account_start(p, upto.year)
        if start is None:
            return ZERO, False
        b = upto if cutoff is None else min(upto, cutoff)
        if b < start:
            return val, False
        s, i, pf = self.range_values(p, start, b, bound=cutoff if lookahead else b)
        return val + i - s, pf

    def week_account(self, p: Person, monday: date, cutoff: Optional[date] = None, lookahead: bool = True):
        """BER §7.2 „Wochen": Konto zum Sonntag; bis heute gerechnet und die Woche reicht über den
        Jahreswechsel, zählt im alten Jahr noch der Stand des Dezembers (nicht der neue Übertrag)."""
        upto = monday + timedelta(6)
        if cutoff is not None and monday.year <= self.today.year < upto.year:
            upto = date(self.today.year, 12, 31)
        return self.account(p, upto, cutoff, lookahead)

    def history(self, p: Person, cutoff: date):
        """Dashboard-Verlauf: je Monat bis zum laufenden Monat; Konto je Monat nach BER §7.2
        (Übertrag des Monatsjahres). Beginn der Liste: Monat des ersten Zeiteintrags (beobachtet)."""
        out = []
        if not p.entries:
            return out
        fe = min(e.d for e in p.entries)
        y, m = fe.year, fe.month
        while (y, m) <= (self.today.year, self.today.month):
            s, i, pf = self.month_values(p, y, m, cutoff)
            cum, pf2 = self.account(p, date(y, m, month_days(y, m)), cutoff)
            out.append({"year": y, "month": m, "target": s, "actual": i, "balance": i - s, "cumulative": cum,
                        "partial_fixed": pf or pf2})
            m += 1
            if m == 13:
                y, m = y + 1, 1
        return out

    def ytd(self, p: Person, year: int, cutoff: date):
        """BER §7.3. Künftiges Jahr: OFFEN-9 — App rechnet das volle Jahr (beobachtet)."""
        a = date(year, 1, 1)
        if year > self.today.year:
            cutoff = date(year, 12, 31)
        b = min(date(year, 12, 31), cutoff)
        co = ZERO if self.never_tracked(p) else p.carry.get(year, (ZERO, ZERO, ""))[0]
        if b < a:
            return ZERO, ZERO, co, False
        s, i, pf = self.range_values(p, a, b, bound=b)
        return s, i, i - s + co, pf

    # ---- Urlaub (BER §8) ---------------------------------------------------
    def entitlement(self, p: Person, year: int) -> F:
        """BER §8.1: Σ Abschnitt vacation_days × Monatsanteil ÷ 12, auf 0,1 gerundet (tagesgenau, OFFEN-3)."""
        tot = ZERO
        for d in daterange(date(year, 1, 1), date(year, 12, 31)):
            if self.in_window(p, d):
                tot += self.contract(p, d).vacation_days / (12 * month_days(d.year, d.month))
        # (BER §8.1 „Ergänzter Urlaub“): + ergänzte Tage des Jahres, ungekürzt
        return F(q(tot, 1, self.round_mode)) + p.supp.get(year, ZERO)

    def contract_entitlement(self, p: Person, year: int) -> F:
        return self.entitlement(p, year) - p.supp.get(year, ZERO)

    # ---- gesetzlicher Mindesturlaub (BUrlG §§ 3–5, BAG 17.11.2015 – 9 AZR 179/15) ----------------
    # EIGENE Rechnung aus dem Gesetz (nicht aus BER abgeschrieben); BER §8.1.1 nur für die Arbeitstage je
    # Woche (Mittel nach Kalendertagen des Fensters) und die Anzeige (auf 0,1 nach oben).
    def workdays_per_week(self, p: Person, d: date) -> F:
        c = self.contract(p, d)
        if not c.track:
            return F(c.wdpw)
        if c.mode == "even":
            return F(c.wdpw) if c.weekly > 0 else ZERO
        if c.mode == "rotation":
            return F(sum(sum(1 for h in w.hours if h > 0) for w in c.rot_weeks), len(c.rot_weeks))
        return F(sum(1 for h in c.hours if h > 0))

    @staticmethod
    def add_months(d: date, n: int) -> date:
        y, m = d.year + (d.month - 1 + n) // 12, (d.month - 1 + n) % 12 + 1
        return date(y, m, min(d.day, month_days(y, m)))

    def full_months(self, a: date, b: date) -> int:
        """Volle Beschäftigungsmonate von a bis b (einschließlich), Fristen nach §§ 187 Abs. 2, 188 Abs. 2 BGB:
        ein Monat ab a endet am Tag vor dem gleichen Kalendertag des Folgemonats."""
        n = 0
        while self.add_months(a, n + 1) - timedelta(1) <= b:
            n += 1
        return n

    def statutory_minimum(self, p: Person, year: int):
        """-> (gesetzlicher Mindesturlaub ungerundet als F, Fallkennung) oder None (kein Arbeitstag / außerhalb).
        § 3: 24 Werktage bei 6-Tage-Woche = 4 Wochen → 4 × Arbeitstage/Woche.
        § 4: voller Anspruch erst NACH sechsmonatigem Bestehen; Wartezeitende W = Eintritt + 6 Monate − 1 Tag;
             Beginn 01.07. → W = 31.12. → im Eintrittsjahr kein Vollurlaub (BAG 9 AZR 179/15).
        § 5 Abs. 1: a) Eintrittsjahr ohne Vollanspruch (W ≥ 31.12.), b) Austritt vor/mit Wartezeitende,
             c) Austritt nach erfüllter Wartezeit in der ersten Jahreshälfte (bis einschl. 30.06.)
             → 1/12 je vollem Monat des Bestehens im Jahr; § 5 Abs. 2: Bruchteil ≥ 0,5 Tag aufrunden."""
        ys, ye = date(year, 1, 1), date(year, 12, 31)
        a = max(ys, p.first) if p.first else ys
        b = min(ye, p.last) if p.last else ye
        if a > b:
            return None
        win = [d for d in daterange(a, b)]
        g = 4 * sum((self.workdays_per_week(p, d) for d in win), ZERO) / len(win)
        if g == 0:
            return None
        W = (self.add_months(p.first, 6) - timedelta(1)) if p.first else None
        case = None
        if p.first and p.first.year == year and W >= ye:
            case = "a"
        if p.last and p.last.year == year:
            if W is not None and p.last <= W:
                case = "b"
            elif p.last <= date(year, 6, 30):
                case = "c"
        if case is None:
            return g, "voll"
        months = self.full_months(a, b)
        v = g * months / 12
        whole = F(v.numerator // v.denominator)
        if v - whole >= HALF:
            v = whole + 1
        return v, case

    def statutory_warning(self, p: Person, year: int):
        """BER §8.1.1: Anzeige des gesetzlichen Werts kaufmännisch auf 0,1;
        Hinweis nur, wenn ungerundeter Mindesturlaub − Jahresanspruch (Vertrag + ergänzt, ohne Übertrag) ≥ 0,05;
        Vorschlag (missing_days) = diese Lücke auf 0,1 nach oben."""
        if self.year_outside(p, year) or self.year_closed(year):
            return None
        r = self.statutory_minimum(p, year)
        if r is None:
            return None
        v, case = r
        ent = self.entitlement(p, year)
        gap = v - ent
        if gap < F(1, 20):
            return None
        disp = F(q(v, 1, ROUND_HALF_UP))
        return {"year": year, "entered_days": ent, "statutory_days": disp,
                "missing_days": disp - ent, "case": case, "gap": gap}

    def year_outside(self, p: Person, year: int) -> bool:
        return (p.first is not None and p.first.year > year) or (p.last is not None and p.last.year < year)

    def vac_day_counts(self, p: Person, d: date) -> bool:
        """BER §8.2: nur Tage mit Tagessoll > 0 laut Snapshot; ohne Stundenzählung jeder Tag."""
        if not self.in_window(p, d):
            return False
        if not self.track(p, d):
            return True
        return self.t_raw(p, d) > 0

    def vac_weight(self, d: date) -> F:
        """BER §8.2 vacation_day_weight: 0 an Feiertag und free-Sondertag, sonst half_special_day_weight."""
        if self.is_holiday(d) or self.is_free_special(d):
            return ZERO
        return self.hsw(d)

    def vac_row_days(self, p: Person, a: Absence) -> F:
        if not self.vac_day_counts(p, a.d):
            return ZERO
        return (HALF if a.half else ONE) * self.vac_weight(a.d)

    def free_cav_days(self, p: Person, year: int) -> List[date]:
        """BER §8.2 'Zusätzlich': free + counts_as_vacation verbraucht 1 Tag."""
        out = []
        for (mm, dd), (mode, x, cav) in self.special.items():
            d = date(year, mm, dd)
            # auch mit dort gebuchter Urlaubszeile (die Zeile selbst zählt 0)
            if mode == "free" and cav and d.weekday() < 5 and self.vac_day_counts(p, d):
                out.append(d)
        return out

    def vacation(self, p: Person, year: int) -> dict:
        ent = ZERO if self.year_outside(p, year) else self.entitlement(p, year)
        co = ZERO if self.year_outside(p, year) else p.carry.get(year, (ZERO, ZERO, ""))[1]
        budget = ent + co
        rows = [a for a in p.absences if a.type == VACATION and a.d.year == year]
        used = sum((self.vac_row_days(p, a) for a in rows), ZERO)
        fcav = self.free_cav_days(p, year)
        used += len(fcav)
        booked = used
        before = ZERO if self.year_outside(p, year) else p.taken_before.get(year, ZERO)   # BER §8.2.1: Verbrauch
        used += before
        used_h = sum((a.hours for a in rows if self.vac_row_days(p, a) > 0), ZERO)
        # Stundenfelder: Tagessoll des Vertrags am Stichtag des Jahres (BER §8.2 letzter Absatz)
        if year == self.today.year:
            sd = self.today
        elif year < self.today.year:
            sd = date(year, 12, 31)
        else:
            sd = date(year, 1, 1)
        if p.first and sd < p.first:
            sd = p.first
        if p.last and sd > p.last:
            sd = p.last
        c = self.contract(p, sd)
        avg = c.avg_day() if c.track else ZERO
        if avg == 0:
            # BER §8.2 letzter Absatz: Tagessoll 0 -> Stundenfelder bleiben 0
            used_h = ZERO
        else:
            used_h += sum((self.t_raw(p, d) for d in fcav), ZERO)      # OFFEN-11 (beobachtet: +Tagessoll)
        before_h = before * F(q(avg, 2, ROUND_HALF_EVEN))   # BER §8.2.1: Tage × Tagessoll wie beim Budget
        used_h += before_h
        budget_h = budget * F(q(avg, 2, ROUND_HALF_EVEN))   # beobachtet (beobachtet): Tagessoll auf 0,01 gerundet
        closure_days = sum((self.vac_row_days(p, a) for a in rows if a.closure_id), ZERO)
        used_h_all = ZERO if avg == 0 else sum((a.hours for a in rows if self.in_window(p, a.d)), ZERO) + \
            sum((self.t_raw(p, d) for d in fcav), ZERO) + before_h
        # Variante (beobachtet): Stunden aller Zeilen im Fenster außer Feiertag/free (offen + umgesetzt)
        used_h_nohw = ZERO if avg == 0 else sum((a.hours for a in rows if self.in_window(p, a.d) and self.vac_weight(a.d) > 0), ZERO) + \
            sum((self.t_raw(p, d) for d in fcav), ZERO) + before_h
        # beobachtet: Stunden-Budget aus den ANGEZEIGTEN (0,1 halb-gerade) Tagen (sichtbar mit
        # ergänzten 0,25 Tagen)
        budget_h_disp = F(q(budget, 1, ROUND_HALF_EVEN)) * F(q(avg, 2, ROUND_HALF_EVEN))
        return {"budget_hours_disp": budget_h_disp, "remaining_hours_disp": budget_h_disp - used_h,
                "used_hours_nohw": used_h_nohw, "remaining_hours_nohw": budget_h - used_h_nohw,
                "taken_before_days": before, "booked_days": booked,
                "budget_days": budget, "used_days": used, "remaining_days": budget - used,
                "budget_hours": budget_h, "used_hours": used_h, "remaining_hours": budget_h - used_h,
                "entitlement_days": ent, "carryover_days": co, "closure_days": closure_days,
                "free_cav_days": len(fcav), "used_hours_all": used_h_all,
                "remaining_hours_all": budget_h - used_h_all}

    def vacation_used_in(self, p: Person, a: date, b: date, nohw: bool = False):
        rows = [x for x in p.absences if x.type == VACATION and a <= x.d <= b]
        days = sum((self.vac_row_days(p, x) for x in rows), ZERO)
        hours = sum((x.hours for x in rows if (self.vac_day_counts(p, x.d) if nohw else self.vac_row_days(p, x) > 0)), ZERO)
        hours_all = sum((x.hours for x in rows if self.in_window(p, x.d)), ZERO)
        return days, hours, hours_all

    # ---- Buchung einer Abwesenheit (BER §6, §8.4, CMD create_absence) --------
    def booking_days(self, p: Person, a: date, b: date, typ: str) -> List[date]:
        out = []
        for d in daterange(a, b):
            if d.weekday() >= 5 or self.is_holiday(d) or self.is_free_special(d):   # OFFEN-8
                continue
            c = self.contract(p, d)
            if not c.track or self.t_raw(p, d) > 0 or (typ == OVERTIME and c.mode == "even"):
                out.append(d)
        return out

    def f1_hours(self, p: Person, d: date, th: F, w: Optional[F] = None) -> F:
        """BER TZ-E Misch-Tage: hours = max(0, min(T(½), (T×w − Σnet) ÷ w)); w = 0 -> ungeklemmt."""
        if w is None:
            w = self.credit_weight(p, d)
        if w == 0:
            return th
        t = self.t_raw(p, d)
        return max(ZERO, min(th, (t * w - self.day_net(p, d)) / w))

    def book_absence(self, p: Person, a: date, b: Optional[date], typ: str, hours_req=8, half=False,
                     keep=False, reason=None, ids=None, skip_budget=False) -> List[Absence]:
        self.thaw()
        b = b or a
        if (p.first and a < p.first) or (p.last and b > p.last):
            raise Booking400("außerhalb des Beschäftigungsfensters")      # beobachtet: 400 der App
        days = self.booking_days(p, a, b, typ)
        if not days:
            raise Booking400("0 Stunden geplant")
        if typ == VACATION and not skip_budget:
            need: Dict[int, F] = {}
            for d in days:
                if self.vac_day_counts(p, d):
                    need[d.year] = need.get(d.year, ZERO) + (HALF if half else ONE) * self.hsw(d)
            for y, n in need.items():
                avail = self.vacation_limit(p, y, need)
                if n > 0 and n > avail:
                    raise Booking400(f"Urlaub {y}: benötigt {n}, verfügbar {avail}")
        made = []
        for d in days:
            c = self.contract(p, d)
            t = self.t_raw(p, d)
            if typ == OVERTIME and c.mode == "even":
                h = F(hours_req)                    # explizite Stunden, auch beim Halbtag (beobachtet)
            else:
                h = t * HALF if half else t
            if keep and self.day_entries(p, d):
                if not (typ == OVERTIME and c.mode == "even"):
                    h = self.f1_hours(p, d, h)      # auch Überstundenausgleich außer gleichmäßig (beobachtet)
            else:
                p.entries = [e for e in p.entries if e.d != d]     # BER §8.4: Einträge des Tages ersetzt
            ab = Absence(None, d, typ, h, half, None, reason)
            p.absences.append(ab)
            made.append(ab)
        if typ == VACATION:
            self.resplit_all(p, {x.d.year for x in made})       # nur betroffene Jahre (BER §9.4)
        return made

    # ---- Urlaub über den Jahreswechsel (BER §8.4, #627) -----------------------
    def recorded_from_start(self, p: Person, y: int) -> bool:
        """BER §8.4 „vollständig erfasst“: höchstens 31 Tage nach dem 01.01. bzw. dem Eintritt angelegt,
        Übertrag FÜR das Jahr (von Hand nur mit Urlaubstagen) oder Angabe „Urlaub vor dem Start“ (BER §8.2.1) vorhanden oder Urlaub/Schließtag vor dem Anlegen gebucht."""
        begin = max(date(y, 1, 1), p.first or date(y, 1, 1))
        created = p.created or self.today
        carried = y in p.carry and (p.carry[y][2] != "manual" or p.carry[y][1] != 0)
        if (created - begin).days <= 31 or carried or y in p.taken_before or self.entitlement(p, y) <= 0:
            return True
        if not p.active and not (p.last and p.last.year == y):
            return True
        return any((a.type == VACATION or (a.type == OVERTIME and a.closure_id)) and a.d.year == y
                   and (p.first is None or a.d >= p.first) and a.d < created for a in p.absences)

    def may_carry(self, y: int) -> bool:
        return self.today.year - 1 <= y <= self.today.year + 1

    def created_later(self, p: Person, y: int) -> bool:
        """BER §8.4: erst nach dem Jahr angelegt, mehr als 31 Tage nach Jahresbeginn bzw. Eintritt."""
        created = p.created or self.today
        return created.year > y and (created - max(date(y, 1, 1), p.first or date(y, 1, 1))).days > 31

    def provisional_carry(self, p: Person, y: int, booked_before: F = ZERO) -> F:
        """BER §8.4: Rest des offenen Vorjahres im laufenden, im nächsten und im gerade beendeten Jahr."""
        if not self.may_carry(y) or self.year_outside(p, y) or self.year_outside(p, y - 1) or y in p.carry \
                or self.year_closed(y - 1) or self.created_later(p, y - 1) or not self.recorded_from_start(p, y - 1):
            return ZERO
        rest = self.vacation(p, y - 1)["remaining_days"]
        rest = max(rest - booked_before, min(rest, ZERO))
        if rest < 0:       # selbst aus dem Vorvorjahr geliehen -> kein Minus
            rest += min(self.provisional_carry(p, y - 1), -rest)
        return rest

    def lent_to_next(self, p: Person, y: int, booked_next: F = ZERO, onward: bool = True) -> F:
        """BER §8.4: Privaturlaub des Folgejahres, den dessen Anspruch nicht deckt; was es selbst schon an das
        übernächste Jahr abgegeben hat, zählt dort wie Verbrauch."""
        if onward:
            booked_next += (further := self.lent_to_next(p, y + 1, onward=False))
        nxt = self.vacation(p, y + 1)
        short = nxt["used_days"] + booked_next - nxt["entitlement_days"]
        if self.flag314 and not (onward and further):
            short -= self.convertible_closure_days(p, y + 1)
        private = sum((self.vac_row_days(p, a) for a in p.absences
                       if a.type == VACATION and a.d.year == y + 1 and not a.closure_id), ZERO) + booked_next
        return max(ZERO, min(short, private))

    def vacation_limit(self, p: Person, y: int, need: Optional[Dict[int, F]] = None) -> F:
        """BER §8.4: was Privaturlaub im Jahr noch kosten darf (need = Kosten derselben Buchung je Jahr)."""
        need = need or {}
        lent = self.lent_to_next(p, y, need.get(y + 1, ZERO))
        limit = self.vacation(p, y)["remaining_days"] + self.provisional_carry(p, y, need.get(y - 1, ZERO)) - lent
        return limit + self.convertible_closure_days(p, y) if self.flag314 and not lent else limit

    def convertible_closure_days(self, p: Person, y: int) -> F:
        """BER §9.4 closure_days_convertible_to_overtime: VACATION-Zeilen von Schließungen im Jahr,
        im Fenster, mit Stundenzählung und Tagessoll > 0, je mit ihren Tageskosten."""
        cav_ids = {c.id for c in self.closures if c.cav}
        return sum((self.vac_row_days(p, a) for a in p.absences
                    if a.type == VACATION and a.closure_id in cav_ids and a.d.year == y and self.in_window(p, a.d)
                    and self.track(p, a.d) and self.t_raw(p, a.d) > 0), ZERO)

    def delete_absence(self, p: Person, ab: Absence):
        self.thaw()
        p.absences.remove(ab)
        if ab.type == VACATION or ab.closure_id:
            self.resplit_all(p, {ab.d.year})

    # ---- Betriebsferien (BER §9) --------------------------------------------
    def closure_days_for(self, p: Person, cl: Closure) -> List[date]:
        out = []
        if not (p.active and p.receives_closures):
            return out
        for d in daterange(cl.start, cl.end):
            if d.weekday() >= 5 or self.is_holiday(d) or self.is_free_special(d) or not self.in_window(p, d):
                continue
            if self.track(p, d) and self.t_raw(p, d) <= 0:
                continue
            if any(a.d == d and a.closure_id != cl.id for a in p.absences):
                continue
            out.append(d)
        return out

    def closure_hours(self, p: Person, d: date) -> F:
        # BER §9.3: half_day/max_hours/verkürzt -> special_day_target, half_day=False
        return self.special_target(d, self.t_raw(p, d))

    def book_closure(self, cl: Closure):
        self.thaw()
        for p in self.persons:
            for d in self.closure_days_for(p, cl):
                typ = VACATION if cl.cav else PAID_LEAVE
                p.absences.append(Absence(None, d, typ, self.closure_hours(p, d), False, cl.id))
            self.resplit_all(p, set(range(cl.start.year, cl.end.year + 1)))

    def set_special(self, md, mode, x, cav):
        """BER §9.3/§12.2: Änderung der 24./31.12.-Einstellung bucht betroffene Betriebsferien neu
        (abgeschlossene Jahre nur Warnung)."""
        self.thaw()
        self.special[md] = (mode, F(x), cav)
        yrs = set()
        for cl in self.closures:
            for y in range(cl.start.year, cl.end.year + 1):
                d = date(y, *md)
                if not (cl.start <= d <= cl.end):
                    continue
                if self.year_closed(y):
                    continue
                yrs.add(y)
                for p in self.persons:
                    p.absences = [a for a in p.absences if not (a.closure_id == cl.id and a.d == d)]
                    if d in self.closure_days_for(p, cl):
                        typ = VACATION if cl.cav else PAID_LEAVE
                        p.absences.append(Absence(None, d, typ, self.closure_hours(p, d), False, cl.id))
        # (BER §9.4, beobachtet): Re-Split für JEDES offene Jahr, nicht nur
        # für Jahre mit einer Schließung am 24./31.12. (frei + zählt als Urlaub kostet einen Tag im ganzen Jahr)
        yrs |= {y for y in self.years if not self.year_closed(y)}
        for p in self.persons:
            if p.active:
                self.resplit_all(p, yrs)

    def year_closed(self, y: int) -> bool:
        """BER §11/CMD: abgeschlossen = irgendein Übertrag source='year_closing' für y+1 im MANDANTEN
        (auch von inzwischen deaktivierten Personen)."""
        return any(src == "year_closing" and yc == y + 1 for p in self.persons for yc, (_, _, src) in p.carry.items())

    def remove_closure(self, cl: Closure):
        self.thaw()
        self.closures = [c for c in self.closures if c is not cl]
        for p in self.persons:
            p.absences = [a for a in p.absences if a.closure_id != cl.id]
            self.resplit_all(p, set(range(cl.start.year, cl.end.year + 1)))

    def resplit_all(self, p: Person, years=None):
        """BER §9.4 Re-Split: je Jahr chronologisch über alle cav-Schließungen.
        years: nur diese Jahre (der Re-Split läuft für die betroffenen Jahre, nicht für alle)."""
        if not self.flag314:
            # Schalter aus: alle cav-Schließtage Urlaub (Rückkehr nach Ausschalten erst beim Neuspeichern)
            return
        cav_ids = {c.id for c in self.closures if c.cav}
        rows = [a for a in p.absences if a.closure_id in cav_ids]
        todo = {a.d.year for a in rows if years is None or a.d.year in years}
        # #627: der Rest wirkt vorläufig ins offene Folgejahr weiter -> dort mit aufteilen
        for y in sorted(years or ()):
            n = y + 1
            while self.may_carry(n) and not self.year_closed(n - 1) and not self.year_closed(n):
                if n not in p.carry:
                    todo.add(n)
                n += 1
        for y in sorted(todo):
            yrows = sorted([a for a in rows if a.d.year == y], key=lambda a: a.d)
            if not any(self.track(p, a.d) for a in yrows):
                for a in yrows:
                    a.type = VACATION
                continue
            acct = self.vacation(p, y)
            private = sum((self.vac_row_days(p, a) for a in p.absences
                           if a.type == VACATION and a.d.year == y and not a.closure_id), ZERO)
            rest = acct["budget_days"] + self.provisional_carry(p, y) - acct["taken_before_days"] - private \
                - acct["free_cav_days"]
            for a in yrows:
                cost = self.vac_weight(a.d) if self.vac_day_counts(p, a.d) else ZERO
                if not self.track(p, a.d):
                    a.type = VACATION
                    rest -= cost
                elif rest >= cost:                                  # OFFEN-6 (BER-Variante)
                    a.type = VACATION
                    rest -= cost
                else:
                    a.type = OVERTIME

    # ---- Budget-Änderungen (BER §9.4 „Budget-Änderungen“) -----------------------------
    def resplit_open(self, p: Person, years):
        """Re-Split nur für OFFENE Jahre (abgeschlossene bleiben unangetastet)."""
        ys = {y for y in years if not self.year_closed(y)}
        if ys:
            self.resplit_all(p, ys)

    def set_supplement(self, p: Person, year: int, days: F):
        self.thaw()
        if days == 0:
            p.supp.pop(year, None)
        else:
            p.supp[year] = F(days)
        self.resplit_open(p, {year})

    def set_taken_before(self, p: Person, year: int, days: Optional[F]):
        """BER §8.2.1: Urlaub vor dem Start (None = Angabe entfernen); Re-Split des Jahres."""
        self.thaw()
        if days is None:
            p.taken_before.pop(year, None)
        else:
            p.taken_before[year] = F(days)
        self.resplit_open(p, {year})

    def set_carry(self, p: Person, year: int, ot: F, vd: F):
        """Manueller Übertrag (upsert_carryover → source 'manual'); Re-Split des Jahres."""
        self.thaw()
        p.carry[year] = (F(ot), F(vd), "manual")
        self.resplit_open(p, {year})

    def delete_carry(self, p: Person, year: int):
        """BER §11 „Übertrag löschen“ (R-RF-04): nur ein manueller Übertrag; danach gilt das Jahr wie ohne Übertrag —
        Urlaubsbudget ohne übertragene Tage, Überstundenkonto ohne diesen Startpunkt (§7.2); #314-Neuaufteilung."""
        self.thaw()
        v = p.carry.get(year)
        if v is None or v[2] != "manual":
            raise Booking400("kein manueller Übertrag")
        del p.carry[year]
        self.resplit_open(p, {year})

    def set_participation(self, p: Person, on: bool):
        """BER §9.1 „Teilnahme nachträglich umgeschaltet“ (R-RF-02).
        aus: gebuchte Schließtage mit Datum NACH heute entfallen (heutige/vergangene bleiben, Privaturlaub nie);
        an: alle Schließtage offener Jahre im Beschäftigungsfenster, auch vergangene, nach den Regeln von §9.1 (ein
        Zeiteintrag gewinnt, vorhandene Abwesenheit bleibt; ohne ersten Arbeitstag nur laufende/künftige
        Schließungen). Abgeschlossene Jahre unverändert. Danach #314."""
        self.thaw()
        was = p.receives_closures
        p.receives_closures = on
        added = removed = 0
        stale = False
        ys = set()
        if was == on:
            self.last_participation = (0, 0, False)
            return
        for cl in self.closures:
            # §9.1: ohne ersten Arbeitstag wie beim Anlegen nur laufende und künftige Schließungen
            if on and p.first is None and cl.end < self.today:
                continue
            for d in daterange(cl.start, cl.end):
                if self.year_closed(d.year):
                    if on and d.weekday() < 5 and self.in_window(p, d):
                        stale = True
                    continue
                if not on:
                    if d > self.today:
                        n0 = len(p.absences)
                        p.absences = [a for a in p.absences if not (a.closure_id == cl.id and a.d == d)]
                        if n0 != len(p.absences):
                            removed += n0 - len(p.absences)
                            ys.add(d.year)
                    continue
                if any(a.closure_id == cl.id and a.d == d for a in p.absences) or any(e.d == d for e in p.entries):
                    continue
                if d in self.closure_days_for(p, cl):
                    p.absences.append(Absence(None, d, VACATION if cl.cav else PAID_LEAVE,
                                              self.closure_hours(p, d), False, cl.id))
                    added += 1
                    ys.add(d.year)
        self.last_participation = (added, removed, stale)
        self.resplit_open(p, ys)

    def set_window(self, p: Person, first="keep", last="keep"):
        """Erster/letzter Arbeitstag verschoben: Re-Split der Jahre zwischen altem und neuem Datum
        (fehlendes Datum = offenes Ende: alle Jahre des Rechners in dieser Richtung)."""
        self.thaw()
        ys = set()
        lo, hi = min(self.years), max(self.years)
        old_first, old_last = p.first, p.last
        # BER TZ-E (R4-B1-01): Eintritt vor die älteste Verlaufszeile vorverlegt → Zeile ab dem neuen Beginn mit dem
        # Vertrag des bisher frühesten gedeckten Tages (älteste Zeile; lag der Beginn schon davor oder liegt sie in der
        # Zukunft: User-Zeile).
        self.last_window_baseline = None
        if first != "keep" and first is not None and p.rows:
            r0 = min(r.eff for r in p.rows)
            if first < r0 and (p.first is None or first < p.first):
                if p.first is None or p.first < r0 or r0 > self.today:
                    c = self.user_row(p)
                else:
                    c = self._row_at(p, p.first).c
                p.rows.append(Row(first, c, "baseline"))
                self.last_window_baseline = (first, c)
        if first != "keep":
            a, b = p.first, first
            da = a.year if a else lo
            db = b.year if b else lo
            ys |= set(range(min(da, db), max(da, db) + 1))
            p.first = first
        if last != "keep":
            a, b = p.last, last
            da = a.year if a else hi
            db = b.year if b else hi
            ys |= set(range(min(da, db), max(da, db) + 1))
            p.last = last
        # BER §9.1 (R4-B2-01): Betriebsferien folgen dem Fenster — neu abgedeckte Schließtage nachbuchen (Regeln der
        # Schließung, ein Zeiteintrag gewinnt), Schließtag-Zeilen außerhalb entfallen; abgeschlossene Jahre nie.
        self.last_window_rebook = (0, 0)
        added = removed = 0
        for cl in self.closures:
            for d in daterange(cl.start, cl.end):
                if self.year_closed(d.year):
                    continue
                if not self.in_window(p, d):
                    n0 = len(p.absences)
                    p.absences = [a for a in p.absences if not (a.closure_id == cl.id and a.d == d)]
                    if n0 != len(p.absences):
                        removed += n0 - len(p.absences)
                        ys.add(d.year)
                elif not ((old_first is None or d >= old_first) and (old_last is None or d <= old_last)):
                    if any(a.closure_id == cl.id and a.d == d for a in p.absences) or any(e.d == d for e in p.entries):
                        continue
                    if d in self.closure_days_for(p, cl):
                        typ = VACATION if cl.cav else PAID_LEAVE
                        p.absences.append(Absence(None, d, typ, self.closure_hours(p, d), False, cl.id))
                        added += 1
                        ys.add(d.year)
        self.last_window_rebook = (added, removed)
        self.resplit_open(p, ys)
        return ys

    def delete_year_closing(self, year: int):
        """Löscht nur source='year_closing' (Fix #7) für year+1; Re-Split des Folgejahres."""
        self.thaw()
        for p in self.persons:
            v = p.carry.get(year + 1)
            if v and v[2] == "year_closing":
                del p.carry[year + 1]
        for p in self.persons:
            if p.active:
                self.resplit_open(p, {year + 1})

    # ---- Arbeitszeit-Änderung (BER TZ-E/TZ-G) -------------------------------
    def baseline_begin(self, p: Person, eff: date) -> date:
        cands = [eff - timedelta(1)]
        books = [e.d for e in p.entries] + [a.d for a in p.absences]
        if p.first:
            cands.append(p.first)
        if books:
            cands.append(min(books))
        if not p.first:
            yrs = [x.year for x in books] + list(p.carry)
            if yrs:
                cands.append(date(min(yrs), 1, 1))
            cands.append(date(eff.year, eff.month, 1))
        return min(cands)

    def _snapshot_fn(self, p: Person):
        rows = list(p.rows)
        ur = self.user_row(p)

        def at(d):
            best = None
            for r in rows:
                if r.eff <= d and (best is None or r.eff > best.eff):
                    best = r
            return best.c if best else ur
        return at

    def add_change(self, p: Person, eff: date, c: Contract, cid=None):
        self.thaw()
        old_at = self._snapshot_fn(p)
        b = self.baseline_begin(p, eff)
        if not p.rows:
            if b < eff:
                p.rows.append(Row(b, self.user_row(p), "baseline"))
        else:
            earliest = min(r.eff for r in p.rows)
            if earliest > b and b < eff:
                p.rows.append(Row(b, old_at(b), "gap"))
        p.rows = [r for r in p.rows if r.eff != eff]
        p.rows.append(Row(eff, c, "change", cid))
        self._after_contract_change(p, eff, old_at)

    def delete_change(self, p: Person, row: Row):
        self.thaw()
        old_at = self._snapshot_fn(p)
        p.rows.remove(row)
        self._after_contract_change(p, row.eff, old_at)

    def _window_end(self, p: Person, eff: date) -> Optional[date]:
        later = [r.eff for r in p.rows if r.eff > eff]
        return min(later) - timedelta(1) if later else None

    def _after_contract_change(self, p: Person, eff: date, old_at):
        end = self._window_end(p, eff)

        def inwin(d):
            return d >= eff and (end is None or d <= end)

        # 1) Neukappung (BER §4.1 Nr. 4, TZ-G): nur Tage mit geänderter Anrechnung, ab Rohstempel
        for e in p.entries:
            if not inwin(e.d) or e.override or e.d > self.today:
                continue
            oc = old_at(e.d)
            old_cb = None if (not oc.track or e.d.weekday() >= 5 or self.is_holiday(e.d)
                              or self.is_free_special(e.d)) else oc.day_blocks(e.d)
            new_cb = self.credit_blocks(p, e.d)
            if old_cb != new_cb:
                self.apply_clamp(p, e)
        def billable(c, d):
            return (not c.track) or c.day_hours(d) > 0

        # 2a) BER TZ-E „Verliert ein Schließtag durch die Änderung sein Soll" (R-RF-03): Schließtag-Zeile entfällt —
        #     nur Tage, die vorher gebucht worden wären (Soll laut altem Snapshot), nur offene Jahre.
        p.absences = [a for a in p.absences
                      if not (a.closure_id and inwin(a.d) and not self.year_closed(a.d.year) and self.in_window(p, a.d)
                              and billable(old_at(a.d), a.d) and not billable(self.contract(p, a.d), a.d))]
        # 2) Rückrechnung gebuchter Abwesenheiten (BER TZ-E „Bewusst ausgenommen"): OVERTIME nicht — außer
        #    Schließtagen als Überstundenausgleich (§9.4), die das Tagessoll tragen (R-RF-03)
        for a in p.absences:
            if not inwin(a.d) or (a.type == OVERTIME and not a.closure_id):
                continue
            d = a.d
            if not self.in_window(p, d):
                continue
            if not self.track(p, d):
                if old_at(d).track:
                    a.hours = ZERO          # BER §10.4a: Stundenzählung kippt -> Abwesenheit nachrechnen (Tagessoll 0)
                continue
            if d.weekday() >= 5 or self.is_holiday(d):
                continue
            t = self.t_raw(p, d)
            if t == 0:
                # R-RF-03: Tag ohne Soll — Zeile bleibt als Beleg, hours = 0 (alle Typen; bei SICK/TRAINING saldowirksam)
                if not a.closure_id:
                    a.hours = ZERO
                continue
            if a.closure_id:
                th = self.special_target(d, t)
                th = th * HALF if a.half else th
                if self.day_entries(p, d):
                    th = max(ZERO, th - self.day_net(p, d))           # Gewicht 1, Faktor steckt im Wert
                a.hours = th
                continue
            th = t * HALF if a.half else t
            if self.day_entries(p, d):
                th = self.f1_hours(p, d, th)
            a.hours = th
        # 3) BER TZ-E „Betriebsferien an Tagen mit neuem Soll (R-RF-01)": Schließtage im
        #    Wirkungsbereich, die VORHER laut Snapshot kein Soll hatten und jetzt eines haben,
        #    nachbuchen (Regeln der Schließung, ein Zeiteintrag gewinnt); abgeschlossene Jahre nie.
        #    Ein Tag, der schon vorher Soll hatte und leer ist, bleibt leer (#511).
        for cl in self.closures:
            hi = cl.end if end is None else min(cl.end, end)
            for d in daterange(max(cl.start, eff), hi):
                if d.weekday() >= 5 or self.year_closed(d.year):
                    continue
                if billable(old_at(d), d) or not billable(self.contract(p, d), d):
                    continue
                if any(a.closure_id == cl.id and a.d == d for a in p.absences) or any(e.d == d for e in p.entries):
                    continue
                if d in self.closure_days_for(p, cl):
                    p.absences.append(Absence(None, d, VACATION if cl.cav else PAID_LEAVE,
                                              self.closure_hours(p, d), False, cl.id))
        # (BER §9.4): alle OFFENEN Jahre ab dem Wirkungsjahr (vorher: alle Jahre)
        self.resplit_open(p, {y for y in self.years if y >= eff.year} |
                          {a.d.year for a in p.absences if a.d.year >= eff.year})

    # ---- Anerkennen ---------------------------------------------------------
    def credit_override(self, p: Person, e: Entry):
        self.thaw()
        e.override = True
        self.apply_clamp(p, e)
        self.reapply_f1_for_day(p, e.d)            # BER §4.1 reapply_f1_for_day

    # ---- Jahresabschluss (BER §11) -----------------------------------------
    def year_closing(self, year: int):
        self.thaw()
        res = {}
        for p in self.persons:
            if not p.active:
                continue
            ot, _ = self.account(p, date(year, 12, 31), None)
            vac = self.vacation(p, year)["remaining_days"]
            # Übertrag halb-gerade auf 0,01 (beobachtet, offen; Doku nennt keinen Rundungsmodus)
            p.carry[year + 1] = (F(q(ot, 2, ROUND_HALF_EVEN)), F(q(vac, 2, ROUND_HALF_EVEN)), "year_closing")
            res[p.key] = p.carry[year + 1]
        # (BER §9.4): Jahresabschluss ändert das Budget des Folgejahres → Re-Split year+1
        for p in self.persons:
            if p.active:
                self.resplit_open(p, {year + 1})
        return res

    # ---- Flächen ------------------------------------------------------------
    def week_values(self, p: Person, monday: date, cutoff: Optional[date]):
        b = monday + timedelta(6)
        if cutoff is not None:
            b = min(b, cutoff)
        if b < monday:
            return ZERO, ZERO, False
        return self.range_values(p, monday, b, bound=cutoff)


# ---------------------------------------------------------------------------
# Kleine Regeln ohne Zustand
# ---------------------------------------------------------------------------
def suggested_vacation_days(wdpw: int) -> int:
    """BER §8.1 / GLO §2: 30 × Arbeitstage ÷ 5 (Vorschlag)."""
    return int(q(F(30 * wdpw, 5), 0))


def carryover_deadline(year: int) -> date:
    """RB urlaub-frist: Frist der Praxis „31.03.“ (Einstellung, #627; Vorgabe: keine Frist)."""
    return date(year + 1, 3, 31)


MINIMUM_WAGE = [(date(2025, 1, 1), F("12.82")), (date(2026, 1, 1), F("13.90")), (date(2027, 1, 1), F("14.60"))]


def minimum_wage(d: date) -> F:
    """BER §10.1."""
    v = None
    for since, w in MINIMUM_WAGE:
        if d >= since:
            v = w
    return v


def milog_agreed(weekly: F, agreed: Optional[F] = None) -> F:
    """BER §10.2: agreed_monthly_hours, sonst weekly × 13/3."""
    return agreed if agreed else weekly * F(13, 3)


def milog_account_50(month_ist: F, agreed: F) -> Tuple[F, F, bool]:
    """BER §10.2: Konto-Plus = max(0, Ist − agreed); Warnung, wenn > agreed/2."""
    plus = max(ZERO, month_ist - agreed)
    return plus, agreed / 2, plus > agreed / 2


AGING_ROUNDING = F(12, 100)  # BER §10.3: 12 Monate × 0,01 h


def settlement_aging(deltas: List[Tuple[Tuple[int, int], F]], now: Tuple[int, int] = (2026, 12),
                     carryovers: Optional[Dict[int, Tuple[F, str]]] = None,
                     year_end: Optional[Dict[int, F]] = None):
    """BER §10.3: FIFO über Monats-Deltas mit Übertrag als Kontrollsumme.

    ``carryovers`` = {Jahr: (Stunden, source)}, ``year_end`` = {Jahr: errechnetes Konto zum 31.12.}.
    Liefert (Entstehungsmonat, Alter, Zustand, Summe ungeklärter Stunden); Zustand: „overdue"/„soon"
    für die älteste Einlage mit feststehender Frist, sonst „unknown", „ok" oder „none"."""
    known: Dict[Tuple[int, int], F] = {}      # Entstehungsmonat → offene Stunden
    unknown: Dict[Tuple[int, int], F] = {}    # Dezember des Vorjahres → offene Stunden, Alter unbekannt
    debt = ZERO

    def posts(newest_first=False):
        # Gleicher Monat: die erfasste Einlage steht vor dem unbekannten Posten.
        rows = [(ym, 0, known) for ym in known] + [(ym, 1, unknown) for ym in unknown]
        return sorted(rows, key=lambda r: r[:2], reverse=newest_first)

    def take(hours: F, newest_first=False) -> F:
        for ym, _, pot in posts(newest_first):
            part = min(hours, pot[ym])
            pot[ym] -= part
            hours -= part
            if pot[ym] == 0:
                del pot[ym]
        return hours

    def carry(year: int, value: F, source: str):
        nonlocal debt
        computed = (year_end or {}).get(year - 1)
        if source == "manual" and (computed is None or abs(value - computed) > AGING_ROUNDING):
            known.clear()
            unknown.clear()
            debt = ZERO
            fresh = True
        else:
            fresh = not any(ym < (year, 1) for ym, _ in deltas)
        gap = value - (sum(known.values(), ZERO) + sum(unknown.values(), ZERO) - debt)
        if gap < 0:
            debt += take(-gap, newest_first=True)
            return
        filled = min(gap, debt)
        debt -= filled
        gap -= filled
        if gap > AGING_ROUNDING or (fresh and gap > 0):
            unknown[(year - 1, 12)] = gap
        elif gap > 0 and posts():
            ym, _, pot = posts(newest_first=True)[0]
            pot[ym] += gap

    open_carry = {y: c for y, c in sorted((carryovers or {}).items()) if y <= now[0]}
    for ym, dlt in sorted(deltas):
        for y in [y for y in open_carry if (y, 1) <= ym]:
            carry(y, *open_carry.pop(y))
        if dlt < 0:
            debt += take(-dlt)
        elif dlt > 0:
            filled = min(dlt, debt)
            debt -= filled
            if dlt > filled:
                known[ym] = dlt - filled
    for y, c in open_carry.items():
        carry(y, *c)

    def age(ym):
        return (now[0] - ym[0]) * 12 + (now[1] - ym[1])

    unresolved = sum((h for ym, h in unknown.items() if age(ym) <= 12), ZERO)
    if not posts():
        return None, None, "none", ZERO
    for ym, _, pot in posts():
        if age(ym) > 12:
            return ym, age(ym), "overdue", unresolved
        if age(ym) >= 11 and pot is known:
            return ym, age(ym), "soon", unresolved
    oldest = posts()[0][0]
    return oldest, age(oldest), ("unknown" if unresolved else "ok"), unresolved
