"""#377 § 2 Abs. 2 MiLoG: Arbeitszeitkonto-Prüfungen (50 % + 12-Monats-Ausgleich).

Reine LESE-Schicht über calculation_service — das auditierte Calc-Modell bleibt
eingefroren. Weiche Warnungen, nichts blockiert. Alle Funktionen liefern None,
wenn das Opt-in-Flag aus ist.

Modellentscheidungen (Spec § 7):
- Vereinbarte Monatszeit ohne Baustein 2 aus den Wochenstunden abgeleitet
  (× 13/3). BEIDE Seiten des 50-%-Vergleichs nutzen diese FLACHE Größe, nicht den
  werktags-/absenz-schwankenden Tages-Soll.
- FIFO-Aging über alle erfassten Monate; der Übertrag ist nur Kontrollsumme und
  verjüngt nichts (BERECHNUNGEN §10.3). Ein Konto-Defizit wird als laufender
  Überhang mitgeführt (ein net-negatives Konto hat keine gebankten Stunden). Nur
  Stunden, die kein erfasster Monat erklärt, gelten als "nicht vollständig prüfbar".

Perf: die Router-Hot-Loops (users-overview, dashboard) reichen bereits berechnete
Werte (`monthly_actual`, `detailed`) rein, damit pro MA nur EIN Overtime-Pass läuft.
"""
from calendar import monthrange
from datetime import date
from decimal import Decimal

from app.core.hours_format import format_hours_hm, format_hours_hm_over
from app.models import YearCarryover
from app.services import calculation_service

AGREED_MONTHLY_FACTOR = Decimal(13) / Decimal(3)  # 52 Wochen / 12 Monate = 4,333…

# Übertrag gegen Monatswerte: bis hier nur Rundung (12 Monate × 0,01 h).
_CARRYOVER_ROUNDING = Decimal("0.12")

# Der § 2 Abs. 2 MiLoG-Deckel bindet nur die MINDESTLOHNWIRKSAMEN Stunden; da
# PraxisZeit keine Lohndaten hält, ist die reine Stundenprüfung eine WEICHE
# Warnung. Dieser Zusatz macht das transparent (Spec § 7.2).
_WAGE_CAVEAT = ("sofern zur Mindestlohnhöhe vergütet; bei höherer Vergütung ggf. "
                "unkritisch — bitte prüfen")


def agreed_monthly_hours(db, user, ref_date: date, wh_changes=None) -> Decimal:
    """Vertraglich vereinbarte Monatszeit. #377 Baustein 2a: wenn für den Monat
    eine Monatszahl hinterlegt ist (`agreed_monthly_hours`), gilt diese exakt;
    sonst flach aus den Wochenstunden(zum Datum) abgeleitet (× 13/3).

    Teil A (Task 11): die Zahl kommt aus dem Monatsvertrag (Snapshot am
    Monatsersten von ``ref_date``), nie aus der User-Zeile."""
    explicit = calculation_service.month_contract(
        db, user, ref_date.year, ref_date.month, wh_changes).agreed_monthly_hours
    if explicit is not None:
        return Decimal(str(explicit))
    weekly = calculation_service.get_weekly_hours_for_date(db, user, ref_date, wh_changes)
    return Decimal(str(weekly)) * AGREED_MONTHLY_FACTOR


def _tracks_hours_in_month(db, user, year: int, month: int, wh_changes) -> bool:
    """F002: ``track_hours`` darf mitten im Monat wechseln (anders als die drei
    Minijob-Felder, die nur zum Monatsersten wirken). Der Monat hat ein
    Arbeitszeitkonto, sobald an IRGENDEINEM seiner Tage Stunden gezählt werden —
    das Konto (``get_overtime_history_detailed``) bucht genau diesen Anteil."""
    first = date(year, month, 1)
    last = date(year, month, monthrange(year, month)[1])
    return calculation_service.tracks_hours_in_range(db, user, first, last, wh_changes)


def month_has_account(db, user, year: int, month: int, wh_changes=None) -> bool:
    """Hat der Monat ein MiLoG-Arbeitszeitkonto? Konto-Flag laut Monatsvertrag
    (Snapshot am 1.) UND Stundenzählung an irgendeinem Tag des Monats (F002) —
    DAS Gate aller MiLoG-Warnflächen."""
    if wh_changes is None:
        wh_changes = calculation_service.user_wh_changes(db, user)
    mc = calculation_service.month_contract(db, user, year, month, wh_changes)
    return mc.milog_working_time_account and _tracks_hours_in_month(db, user, year, month, wh_changes)


def account_hours_in_month(db, user, year: int, month: int, up_to_date: date = None,
                           monthly_actual=None, wh_changes=None) -> Decimal:
    """Auf das Konto eingestellte Plusstunden des Monats = max(0, Ist − vereinbarte
    Monatszeit). FLACHE Basis (Spec § 7.1). `monthly_actual` (falls vorberechnet)
    spart den zusätzlichen get_monthly_actual-Pass in den Hot-Loops; ``wh_changes``
    (Preload der Verlaufszeilen, Teil A) die Vertrags-Queries."""
    if monthly_actual is None:
        monthly_actual = calculation_service.get_monthly_actual(db, user, year, month, up_to_date=up_to_date,
                                                                wh_changes=wh_changes)
    agreed = agreed_monthly_hours(db, user, date(year, month, 1), wh_changes)
    surplus = Decimal(str(monthly_actual)) - agreed
    if surplus > 0:  # direkt ausgezahlte Stunden werden nicht auf das Konto eingestellt
        surplus -= calculation_service.payout_hours(db, user, year, month)
    return surplus if surplus > 0 else Decimal("0")


def milog_50_check(db, user, year: int, month: int, up_to_date: date = None,
                   monthly_actual=None, wh_changes=None):
    """None, wenn Flag aus / kein Stundentracking / keine sinnvolle Vertragszeit /
    Konto-Plusstunden ≤ 50 % der vereinbarten Monatszeit. Sonst
    {account_hours, cap, agreed_monthly, caveat}."""
    # Teil A (Task 11): beide Flags aus DEMSELBEN Monatsvertrag.
    if wh_changes is None:  # Teil A (Task 12): einmal laden, an alle Helfer reichen
        wh_changes = calculation_service.user_wh_changes(db, user)
    if not month_has_account(db, user, year, month, wh_changes):
        return None
    agreed = agreed_monthly_hours(db, user, date(year, month, 1), wh_changes)
    if agreed <= 0:
        # Ein Arbeitszeitkonto mit 0 vereinbarten Monatsstunden hat keine
        # sinnvolle 50-%-Grenze — sonst würde jede Plusstunde warnen.
        return None
    cap = agreed / 2
    account = account_hours_in_month(db, user, year, month, up_to_date=up_to_date,
                                     monthly_actual=monthly_actual, wh_changes=wh_changes)
    if account > cap:
        return {"account_hours": float(account), "cap": float(cap),
                "agreed_monthly": float(agreed), "caveat": _WAGE_CAVEAT}
    return None


def milog_50_warning_text(chk: dict) -> str:
    """Stabiler Warncode + Detailtext für das `warnings`-Muster (wie ArbZG)."""
    return (
        f"MILOG_ACCOUNT_50: Konto-Plusstunden dieses Monats ({format_hours_hm_over(chk['account_hours'], chk['cap'])} h) "
        f"über 50 % der vereinbarten Monatszeit (Grenze {format_hours_hm(chk['cap'])} h, § 2 Abs. 2 MiLoG; "
        f"{chk['caveat']})."
    )


def monthly_exceeded_check(db, user, year: int, month: int, up_to_date: date = None,
                           wh_changes=None):
    """#377 Baustein 2b: weiche Plausibilitäts-Warnung, wenn das Monats-Ist
    (inkl. Gutschriften) die vereinbarte Monatsarbeitszeit eines Fix-Modus-MA
    übersteigt. None, wenn der Modus aus ist / kein Stundentracking / keine
    vereinbarte Monatszahl hinterlegt / Ist ≤ agreed. Prüft hier bewusst NUR
    `use_fixed_monthly_target` + `track_hours` (nicht `milog_working_time_
    account`) — reine Fix-Soll-Plausibilität, kein 50-%-/Aging-Bezug. Das ist
    trotzdem KONSISTENT mit den anderen #377-Warnungen: `use_fixed_monthly_
    target=True` setzt `milog_working_time_account=True` zwingend voraus
    (Invariante, erzwungen beim Anlegen — `UserBase.check_fixed_monthly_target_
    requirements` — und für jede Verlaufszeile auf deren Snapshot —
    `admin_users._contract_rule_error`), also ist in jedem Monat mit festem Soll
    das Konto-Flag ohnehin an. Alle 5 Call-Sites (dashboard.py, admin_users.py,
    time_entries.py) rufen diese Funktion folglich nur hinter dem Konto-Gate des
    Monatsvertrags auf — das ist KEINE zusätzliche Einschränkung, sondern deckt
    sich mit der Invariante."""
    # Teil A (Task 11): Modus und Zahl aus dem Monatsvertrag, Stundenzählung an
    # irgendeinem Tag des Monats (F002).
    if wh_changes is None:  # Teil A (Task 12): einmal laden, an alle Helfer reichen
        wh_changes = calculation_service.user_wh_changes(db, user)
    mc = calculation_service.month_contract(db, user, year, month, wh_changes)
    if not mc.use_fixed_monthly_target or not _tracks_hours_in_month(db, user, year, month, wh_changes):
        return None
    agreed = mc.agreed_monthly_hours
    if not agreed:
        return None
    agreed = Decimal(str(agreed))
    actual = calculation_service.get_monthly_actual(db, user, year, month, up_to_date=up_to_date,
                                                    wh_changes=wh_changes)
    if actual > agreed:
        # „Stunden auszahlen“: ausgezahlte Mehrstunden sind geklärt.
        paid_out = calculation_service.payout_hours(db, user, year, month)
        if actual - paid_out <= agreed + Decimal("0.005"):  # Ist ist auf 0,01 h gerundet
            return None
        return {"month_actual": float(actual), "agreed": float(agreed), "year": year, "month": month,
                "paid_out": float(paid_out)}
    return None


def monthly_exceeded_warning_text(chk: dict) -> str:
    """Stabiler Warncode + Detailtext (wie milog_50_warning_text)."""
    return (f"MILOG_MONTHLY_EXCEEDED: Erfasste Stunden {format_hours_hm_over(chk['month_actual'], chk['agreed'])} h im "
            f"{chk['month']:02d}/{chk['year']} übersteigen die vereinbarte Monatsarbeitszeit "
            f"({format_hours_hm(chk['agreed'])} h). "
            + (f"Davon ausgezahlt: {format_hours_hm(chk['paid_out'])} h. " if chk.get("paid_out") else "")
            + "Bitte prüfen (sofern zur Mindestlohnhöhe vergütet).")


class _AgingAccount:
    """Offene Kontostunden je Entstehungsmonat (FIFO, BERECHNUNGEN §10.3)."""

    def __init__(self):
        self.posts = []  # [Jahr, Monat, offene Stunden, Alter unbekannt], älteste zuerst
        self.deficit = Decimal("0")
        self.has_months = False

    def deposit(self, year: int, month: int, hours: Decimal):
        used = min(self.deficit, hours)  # erst ein mitgeführtes Defizit auffüllen
        self.deficit -= used
        if hours > used:
            self.posts.append([year, month, hours - used, False])

    def withdraw(self, hours: Decimal, newest_first: bool = False):
        index = -1 if newest_first else 0
        while hours > 0 and self.posts:
            post = self.posts[index]
            used = min(hours, post[2])
            post[2] -= used
            hours -= used
            if post[2] == 0:
                self.posts.pop(index)
        self.deficit += hours

    def apply_carryover(self, carryover, computed):
        """Übertrag als Kontrollsumme: Einlagen behalten ihren Entstehungsmonat, nur eine
        Differenz nach oben ist ungeklärt; nach unten jüngste zuerst (eine Warnung bleibt eher
        stehen als dass sie verschwindet). ``computed`` = errechnetes Konto zum 31.12. davor."""
        opening = Decimal(str(carryover.overtime_hours))
        if carryover.source != "year_closing" and (
                computed is None or abs(opening - computed) > _CARRYOVER_ROUNDING):
            # abweichender Handeintrag = Neuanfang
            self.posts, self.deficit, self.has_months = [], Decimal("0"), False
        diff = opening - (sum((p[2] for p in self.posts), Decimal("0")) - self.deficit)
        if diff < 0:
            self.withdraw(-diff, newest_first=True)
            return
        used = min(self.deficit, diff)
        self.deficit -= used
        diff -= used
        if self.has_months and diff <= _CARRYOVER_ROUNDING:
            if self.posts:
                self.posts[-1][2] += diff
        elif diff > 0:
            # Dezember = JÜNGSTER möglicher Entstehungsmonat, das wahre Alter ist unbekannt.
            self.posts.append([carryover.year - 1, 12, diff, True])


def settlement_aging(db, user, as_of: date, detailed=None, wh_changes=None):
    """12-Monats-Ausgleichsfrist (§ 2 Abs. 2 Satz 1 MiLoG). FIFO über die Monats-
    Deltas (Ist − Soll) des Kontos: Plus = Einzahlung (monatsstamped), Minus =
    Ausgleich (verbraucht älteste zuerst; ein Über-Defizit wird als laufender
    Überhang mitgeführt, damit ein net-negatives Konto keine gebankten Stunden
    zeigt). Überträge sind Kontrollsumme (``_AgingAccount.apply_carryover``).

    Ergebnis = älteste Einlage mit feststehender Frist, wenn sie fällig/überfällig
    ist, sonst die älteste. ``incomplete``/``unknown_hours``: Stunden unbekannten
    Alters, deren Frist noch offen ist. ``or_earlier``: der Monat ist nur der
    jüngste mögliche Entstehungsmonat (dann nach 12 Monaten sicher überfällig).

    None, wenn Flag aus / kein Stundentracking / kein offener Posten. `detailed`
    (falls vorberechnet) spart den get_overtime_history_detailed-Pass.

    Teil A (Task 11): Konto-Flag je MONAT laut Monatsvertrag, Stundenzählung an
    irgendeinem Tag des Monats (F002, ``_tracks_hours_in_month``) — None,
    wenn der Monat von ``as_of`` kein Arbeitszeitkonto hat; das FIFO nimmt nur
    Monate mit Konto auf (Monate ohne Konto zahlen weder ein noch aus).
    ``wh_changes`` = optionaler Preload der Verlaufszeilen (Task 12)."""
    if wh_changes is None:
        wh_changes = calculation_service.user_wh_changes(db, user)

    def _account_month(y: int, m: int) -> bool:
        return month_has_account(db, user, y, m, wh_changes)

    if not _account_month(as_of.year, as_of.month):
        return None
    if detailed is None:
        # Finding 8 (review 2026-07-14): a direct call (no pre-computed
        # ``detailed``) MUST apply the #313 Saldo-Stichtag itself — mirrors the
        # push-callers (dashboard.py / admin_users.py), which always compute
        # this cutoff before calling get_overtime_history_detailed. Without it
        # the running, unfinished month is compared against a FULL month-Soll
        # while only month-to-date Ist exists, fabricating a phantom deficit
        # that eats the FIFO seed and silently drops MILOG_SETTLEMENT_DUE.
        cutoff = calculation_service.get_soll_cutoff_date(db, user, today=as_of)
        detailed = calculation_service.get_overtime_history_detailed(
            db, user, as_of.year, as_of.month, cutoff_date=cutoff, wh_changes=wh_changes
        )
    if not detailed:
        return None

    account = _AgingAccount()
    # F-026: tenant-scoped Query.
    carryovers = sorted((c for c in db.query(YearCarryover).filter(
        YearCarryover.user_id == user.id,
        YearCarryover.tenant_id == user.tenant_id,
    ).all() if c.year <= as_of.year), key=lambda c: c.year)

    def _apply_carryovers(until: tuple):
        while carryovers and (carryovers[0].year, 1) <= until:
            carryover = carryovers.pop(0)
            december = detailed.get((carryover.year - 1, 12))
            account.apply_carryover(carryover, december.cumulative if december is not None else None)

    # #377 Baustein 2a bewusst SOLL-basiert (Review-Entscheid): das 12-Monats-
    # Aging akkumuliert die pro Monat gebankten Plusstunden = Ist − das TATSÄCHLICHE
    # Monats-Soll dieses Monats. Das Soll neutralisiert Feiertage, Soll-reduzierende
    # Abwesenheiten (Urlaub/bezahlte Freistellung), Beschäftigungs-Teilmonate und
    # den Saldo-Stichtag korrekt (Urlaub ist KEIN Freizeitausgleich und darf das
    # Arbeitszeitkonto nicht belasten). Die vereinbarte Monatszahl (agreed_monthly_
    # hours) ist die vertragliche Bezugsgröße für die 50-%-PRÜFUNG, nicht die
    # Monats-Duty für die Akkumulation — daher fließt sie hier bewusst NICHT ein.
    for (y, m) in sorted(detailed.keys()):
        _apply_carryovers((y, m))
        account.has_months = True
        if not _account_month(y, m):  # Teil A: Monat ohne Arbeitszeitkonto
            continue
        mo = detailed[(y, m)]
        # #592: Ist/Soll sind minutengenau; das Monats-Delta auf 0,01 h, damit
        # keine Rest-Töpfe im 10⁻⁶-Bereich als „fällig" altern (die Historie
        # liefert heute schon 2 Stellen — hier ausdrücklich, falls sich das ändert).
        # Ausgezahlte Stunden: im selben Monat gar nicht erst eingestellt, darüber
        # hinaus Ausgleich der ältesten Posten.
        balance = Decimal(str(mo.actual)) - Decimal(str(mo.target))
        if mo.paid_out:
            # Die Auszahlung ist minutengenau → gegen die ungerundete Differenz rechnen;
            # unter einer Minute Rest gilt der Monat als ausgeglichen.
            balance = (balance if mo.exact_balance is None else mo.exact_balance) - mo.paid_out
            if abs(balance) < Decimal(1) / 60:
                balance = Decimal("0")
        delta = balance.quantize(Decimal("0.01"))
        if delta > 0:
            account.deposit(y, m, delta)
        elif delta < 0:
            account.withdraw(-delta)
    _apply_carryovers((as_of.year, as_of.month))

    if not account.posts:
        return None

    def _age(post) -> int:
        return (as_of.year - post[0]) * 12 + (as_of.month - post[1])

    # "binnen zwölf Kalendermonaten" → überfällig erst ab M+13
    unresolved = [p for p in account.posts if p[3] and _age(p) <= 12]
    due = next((p for p in account.posts if p not in unresolved and _age(p) >= 11), None)
    oy, om, rem, unknown = due or account.posts[0]
    age = (as_of.year - oy) * 12 + (as_of.month - om)
    return {"oldest_year": oy, "oldest_month": om, "age_months": age,
            "hours": float(rem), "overdue": age > 12, "due_soon": due is not None and age <= 12,
            "or_earlier": unknown, "incomplete": bool(unresolved),
            "unknown_hours": float(sum((p[2] for p in unresolved), Decimal("0")))}


def settlement_warning_text(aging: dict) -> str:
    unknown = format_hours_hm(aging.get("unknown_hours", 0))
    if not (aging["overdue"] or aging["due_soon"]):
        return (
            f"MILOG_SETTLEMENT_DUE: Konto-Stunden aus dem Übertrag ({unknown} h) mit unbekanntem "
            f"Entstehungsmonat — Konto kann nicht vollständig auf die 12-Monats-Ausgleichsfrist geprüft "
            f"werden (§ 2 Abs. 2 MiLoG), bitte manuell prüfen."
        )
    when = "überfällig" if aging["overdue"] else "bald fällig"
    earlier = " oder früher" if aging.get("or_earlier") else ""
    rest = (f" Dazu {unknown} h aus dem Übertrag mit unbekanntem Entstehungsmonat, bitte manuell prüfen."
            if aging.get("incomplete") else "")
    return (
        f"MILOG_SETTLEMENT_DUE: Konto-Stunden aus {aging['oldest_month']:02d}/{aging['oldest_year']}{earlier} "
        f"({format_hours_hm(aging['hours'])} h) {when} — Ausgleich binnen 12 Monaten (§ 2 Abs. 2 MiLoG).{rest}"
    )
