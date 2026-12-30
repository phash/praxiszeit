import re
from io import BytesIO
from datetime import date, datetime, timedelta
from calendar import monthrange
from decimal import Decimal, ROUND_HALF_UP
from typing import List, NamedTuple, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.comments import Comment
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from app.models import User, TimeEntry, Absence, PublicHoliday, AbsenceType, AbsenceReason, WorkingHoursChange, Tenant, YearCarryover
from app.services import (
    calculation_service, practice_name_service, special_days_service, timezone_service, work_blocks_service,
    work_window_service,
)
from app.services.arbzg_utils import is_night_work
from app.services.date_filters import date_in_year, date_in_month, date_in_year_up_to_month
from app.config import settings


# M-SEC1: spreadsheet formula / CSV injection guard. Employee free-text (note,
# sunday_exception_reason, break_waiver_reason) and user names flow into the
# §16 export which an admin then opens — a note like ``=HYPERLINK(...)`` or a
# DDE payload must never execute on their workstation.
#
# S2-7 (Audit 2026-11-07): the guard is the TYPED text cell, not a visible
# apostrophe. Bis dahin stand vor jeder Notiz, die mit „-" begann („- Termin"),
# und vor jedem solchen Namen ein sichtbares ``'`` im Rechtsbeleg. Jetzt:
# XLSX — ``harden_text_cells`` (über ``save_workbook``, DIE Speicherstelle aller
# drei Excel-Exporte) schreibt jede Zelle, deren Text mit einem dieser Zeichen
# beginnt, als Textzelle (``data_type='s'``) mit ``quotePrefix`` — Excel und
# LibreOffice zeigen den Text ohne Apostroph und werten ihn auch nach dem
# Bearbeiten nicht als Formel. ODS — ``ods_export_service._str_cell`` schreibt
# ``office:value-type="string"``; eine Formel wäre dort ein eigenes Attribut
# ``table:formula``, das kein Export setzt.
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _group_by_date(rows) -> dict:
    """#219: group TimeEntry/Absence rows into {date: [rows…]} (Reihenfolge erhalten).
    Pro Tag eine LISTE — ein Tag kann mehrere Einträge/Abwesenheiten tragen
    (I-1: z. B. halber Tag Urlaub + halber Tag Sonstiges)."""
    by_date: dict = {}
    for r in rows:
        by_date.setdefault(r.date, []).append(r)
    return by_date


def _secs(t) -> int:
    return t.hour * 3600 + t.minute * 60 + t.second


def day_work_blocks(day_entries):
    """#498: Arbeitsbloecke eines Tages und die Unterbrechung dazwischen.

    Die Tageszeile der §16-Exporte zeigt in „Von"/„Bis" den RAHMEN des Tages
    (erster Beginn, spaetestes Ende) und in „Pause" die Summe der erklaerten
    Pausen. Bei einem geteilten Dienst (07:42–12:02 + 14:15–16:30) stand der Tag
    damit als 07:42–16:30, Pause 0, Netto 6,58 da — rechnerisch nicht
    nachvollziehbar (Bis − Von − Pause = 8:48) und optisch ein §4-ArbZG-Verstoss
    (ueber 6 h ohne Pause), obwohl zwei Bloecke mit 2:13 h Unterbrechung
    vorlagen. Die Bloecke selbst waren aus dem Dokument nicht rekonstruierbar.

    Liefert ``(bloecke, unterbrechung_min)``:

    * ``bloecke`` — ``"07:42–12:02, 14:15–16:30"`` bei MEHREREN Eintraegen, sonst
      ``""`` (bei einem Eintrag sagen „Von"/„Bis" bereits alles). Ein offener
      Eintrag erscheint als ``"14:15–offen"``.
    * ``unterbrechung_min`` — Minuten zwischen den Bloecken, an denen KEIN
      Eintrag lief (Vereinigung der Intervalle: ueberlappende Eintraege, Review
      2026-06-23, ergeben weder eine negative noch eine erfundene Luecke).
      ``0`` bei einem Block, ``None`` an Tagen ohne Eintrag. Damit geht die
      Zeile auf: Bis − Von − Pause − Unterbrechung = Netto — ausser bei
      ueberlappenden Eintraegen (Netto summiert ``net_hours`` und zaehlt die
      Ueberlappung doppelt; eine Ueberschneidungspruefung gibt es nicht), bei
      einem noch laufenden Eintrag (0 h, „Bis" = spaetestes geschlossenes
      Ende) und ausserhalb des Beschaeftigungsfensters (Netto 0). Die nicht
      angerechnete Luecke eines Eintrags (Arbeitszeit-Bloecke) rechnet
      ``day_credit_minutes`` — die vollstaendige Zeilenregel steht dort.

    Bewusst die Luecke OHNE 15-Minuten-Schwelle: die Spalte soll die Zeile
    rechnerisch schliessen. Ob ein Abschnitt als Ruhepause nach §4 Satz 2 zaehlt
    (≥ 15 Min), entscheidet ``break_validation_service`` — nicht der Export.
    """
    if not day_entries:
        return "", None
    ordered = sorted(day_entries, key=lambda e: e.start_time)
    gap_seconds = 0
    reach = None  # spaetestes Ende aller bisherigen Bloecke (Sekunden)
    for e in ordered:
        start = _secs(e.start_time)
        end = _secs(e.end_time) if e.end_time is not None else start
        end = max(end, start)  # defensiv: kein negativer Block
        if reach is not None and start > reach:
            gap_seconds += start - reach
        reach = end if reach is None else max(reach, end)
    gap_minutes = int(round(gap_seconds / 60))
    if len(ordered) < 2:
        return "", gap_minutes
    blocks = ", ".join(
        f"{e.start_time.strftime('%H:%M')}–"
        f"{e.end_time.strftime('%H:%M') if e.end_time is not None else 'offen'}"
        for e in ordered
    )
    return blocks, gap_minutes


# Spec 2026-10-08, 15.1: angehängte Spalte (XLSX/ODS 13, PDF 12) — Name bleibt.
NOT_CREDITED_HEADER = "Nicht angerechnet (Min)"
PDF_NOT_CREDITED_HEADER = "Nicht angerechnet\n(Min)"


class DayCredit(NamedTuple):
    not_credited: Optional[int]   # Σ not_credited_minutes (Lücke + Hülle, P19); None ohne Eintrag
    gap_uncredited: int           # Σ uncredited_minutes (nur die Lücke zwischen den Blöcken)


def day_credit_minutes(day_entries) -> DayCredit:
    """Spec 15.1: nicht angerechnete Anwesenheit eines Tages.

    ``not_credited`` speist die Spalte „Nicht angerechnet (Min)" — Lücke UND
    von der Hülle gekappte Anwesenheit, ohne die synthetische Auto-Close-Endseite
    (``work_window_service.not_credited_minutes``, DIE eine Quelle).

    Zeilenregel der Tageszeile (#498 + E13):
    ``Bis − Von − Pause − Unterbrechung − gap_uncredited = Netto``.
    NICHT „− Nicht angerechnet": die Spalte enthält zusätzlich die Hüllenminuten,
    und die liegen AUSSERHALB der (gekappten) Von/Bis, die die Datei zeigt
    (K7: 240 in der Spalte, 150 in der Zeilenregel)."""
    if not day_entries:
        return DayCredit(None, 0)
    return DayCredit(
        sum(work_window_service.not_credited_minutes(e) for e in day_entries),
        sum(int(e.uncredited_minutes or 0) for e in day_entries),
    )


# A2-4 (Audit 2026-11-07): angehängte Spalten 14–16 der Tageszeilen (XLSX/ODS,
# Monat + Jahres-Mitarbeiterblatt). Neue Spalten nur HINTER der letzten.
STAMPED_HEADER = "Gestempelt (Von–Bis)"
PRESENCE_HEADER = "Anwesenheit laut Stempel (Std)"
BREAK_WAIVER_HEADER = "Pausenausnahme (§4 ArbZG)"
PDF_STAMPED_HEADER = "Gestempelt\n(Anwesenheit)"
EXPORT_LAST_COLUMN = 16  # Füllungen/Zellverbindungen der Tageszeilen reichen bis hier (Spalte P)
EXPORT_LAST_COLUMN_LETTER = "P"
PRESENCE_LIMIT_MINUTES = 600  # § 3 ArbZG: mehr als 10 h Anwesenheit am Tag wird markiert
AUTO_CLOSED_MARK = "automatisch geschlossen"


class DayStamps(NamedTuple):
    spans: str                        # „06:00–18:00, 19:00–20:00"; "" ohne Eintrag
    presence_minutes: Optional[int]   # Σ presence_minutes; None ohne Eintrag
    over_limit: bool                  # Anwesenheit > 10 h (§ 3 ArbZG)
    break_waiver: str                 # Begründung(en) der Pausenausnahme, " | "-verbunden


def max_hours_remarks(day_entries) -> List[str]:
    """„Bemerkung“ der Tageszeile (XLSX, ODS, PDF): Begründungen für mehr als 10
    Stunden (§ 3, § 14 ArbZG). Steht auch neben der Notiz einer Abwesenheit am
    selben Tag. Nutzertext → Aufrufer neutralisiert."""
    reasons = [(e.max_hours_exception_reason or "").strip() for e in day_entries]
    return [f"Mehr als 10 Stunden: {r}" for r in dict.fromkeys(reasons) if r]


def _stamp_span(entry) -> str:
    """Tatsächliche Stempelzeit eines Eintrags: Rohbeginn bis Anwesenheitsende
    (``work_window_service.presence_end`` — DIE Regel, auch für § 5). Beim
    automatisch geschlossenen Eintrag ist das Rohende kein Stempel (P18); dort
    steht das wirksame Ende mit dem Vermerk „automatisch geschlossen"."""
    start = entry.raw_start_time or entry.start_time
    end = work_window_service.presence_end(entry)
    text = f"{start.strftime('%H:%M')}–{end.strftime('%H:%M') if end is not None else 'offen'}"
    if getattr(entry, "auto_closed", False) and end is not None:
        text += f" ({AUTO_CLOSED_MARK})"
    return text


def day_stamps(day_entries) -> DayStamps:
    """A2-4: was die Person tatsächlich gestempelt hat — für die §16-Dateien.

    „Von"/„Bis" der Tageszeile sind die ANGERECHNETEN Zeiten (nach der Kappung
    an den Arbeitszeit-Blöcken); ohne diese Spalten stand in keiner Datei, wann
    jemand wirklich kam und ging, und ein Tag mit 11:30 h Anwesenheit sah aus
    wie ein 8-h-Tag (§ 16 Abs. 2 ArbZG, EuGH C-55/18). Spalte 14 listet JEDEN
    Eintrag mit Rohstempel (auch bei nur einem Eintrag), Spalte 15 die
    Anwesenheit laut Stempel (``work_window_service.presence_minutes``, wie im
    24-Wochen-Bericht; Markierung über 10 h), Spalte 16 die Begründung einer
    § 4-Pausenausnahme (``break_waiver_reason``, Nutzertext → Aufrufer
    neutralisiert)."""
    if not day_entries:
        return DayStamps("", None, False, "")
    ordered = sorted(day_entries, key=lambda e: (e.raw_start_time or e.start_time))
    minutes = sum(work_window_service.presence_minutes(e) for e in ordered)
    waivers = []
    for e in ordered:
        reason = (getattr(e, "break_waiver_reason", None) or "").strip()
        if reason and reason not in waivers:
            waivers.append(reason)
    return DayStamps(
        ", ".join(_stamp_span(e) for e in ordered),
        minutes,
        minutes > PRESENCE_LIMIT_MINUTES,
        " | ".join(waivers),
    )


def _write_stamp_columns(sheet, row: int, stamps: "DayStamps") -> None:
    """A2-4: XLSX-Spalten 14–16 einer Tageszeile (Monat + Jahres-Mitarbeiterblatt)."""
    if stamps.spans:
        sheet.cell(row=row, column=14).value = stamps.spans
    presence = presence_hours_value(stamps.presence_minutes)
    if presence is not None:
        cell = sheet.cell(row=row, column=15)
        cell.value = presence
        cell.number_format = '0.00'
        if stamps.over_limit:
            cell.font = Font(bold=True, color="8B0000")
    if stamps.break_waiver:
        sheet.cell(row=row, column=16).value = neutralize_spreadsheet_formula(stamps.break_waiver)


def _hm_minutes(minutes: Optional[int]) -> str:
    """Minuten als H:MM (PDF-Spalte „Gestempelt (Anwesenheit)")."""
    minutes = int(minutes or 0)
    return f"{minutes // 60}:{minutes % 60:02d}"


def presence_hours_value(minutes: Optional[int]) -> Optional[float]:
    """Anwesenheit in Stunden für die Zelle (2 Nachkommastellen); None ohne Eintrag."""
    return None if minutes is None else round(minutes / 60.0, 2)


def neutralize_spreadsheet_formula(value):
    """Return ``value`` safe for a TYPED spreadsheet text cell.

    Steuerzeichen, die XML 1.0 nicht erlaubt (\\x00-\\x08, \\x0b, \\x0c,
    \\x0e-\\x1f), werden entfernt — openpyxl bricht sonst mit
    ``IllegalCharacterError`` ab, und ein einziges solches Zeichen in einer
    Notiz oder im eigenen Namen legt den Export der ganzen Praxis lahm
    (HTTP 500); im ODS wäre es ungültiges XML (Sicherheits-Review 2026-10).

    Den Formelschutz leistet seit S2-7 der Zelltyp (``harden_text_cells`` bzw.
    ``ods_export_service._str_cell``), nicht mehr ein vorangestelltes ``'`` —
    der Text bleibt wortgleich. Wer diesen Text in eine UNTYPISIERTE Senke
    schreibt (CSV), braucht ``formula_prefixed``.

    Non-strings are returned unchanged."""
    if not isinstance(value, str):
        return value
    return ILLEGAL_CHARACTERS_RE.sub("", value)


def looks_like_formula(value) -> bool:
    """True, wenn eine Tabellenkalkulation den Text als Formel lesen könnte."""
    return isinstance(value, str) and value[:1] in _FORMULA_PREFIXES


def formula_prefixed(value):
    """Für untypisierte Text-Senken (CSV): Steuerzeichen raus und — nur wenn der
    Text wirklich mit ``= + - @``, Tab oder CR beginnt — ein führendes ``'``."""
    value = neutralize_spreadsheet_formula(value)
    if looks_like_formula(value):
        return "'" + value
    return value


def harden_text_cells(wb: Workbook) -> None:
    """S2-7: DIE Formelsperre der XLSX-Exporte. Jede Zelle, die openpyxl als
    Formel speichern würde (``data_type == 'f'``, also Text ab ``=``) oder deren
    Text mit einem Formelzeichen beginnt, wird Textzelle mit ``quotePrefix``.
    Kein Export schreibt absichtlich Formeln — deshalb gilt das für JEDE Zelle,
    auch für eine, an der ``neutralize_spreadsheet_formula`` vergessen wurde."""
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if cell.data_type == 'f' or looks_like_formula(cell.value):
                    cell.data_type = 's'
                    cell.quotePrefix = True


def save_workbook(wb: Workbook) -> BytesIO:
    """Speichert einen Export-Workbook — immer über ``harden_text_cells``."""
    harden_text_cells(wb)
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output


# Excel/openpyxl: Blattnamen max. 31 Zeichen, ohne ``\ / * ? : [ ]``, nicht mit
# Apostroph beginnend/endend, eindeutig ohne Rücksicht auf Groß-/Kleinschreibung.
# LibreOffice (ODS ``table:name``) verbietet dieselben Zeichen.
_SHEET_TITLE_FORBIDDEN = re.compile(r"[\\/*?:\[\]]")
_SHEET_TITLE_MAX = 31
_SHEET_TITLE_FALLBACK = "Mitarbeiter"


def safe_sheet_title(raw, existing=()) -> str:
    """Blattname aus Nutzer-Text (Nachname/Vorname), gültig in XLSX und ODS.

    Sicherheits-Review 2026-10: ein Doppelname wie „Müller/Schmidt" ließ openpyxl
    mit ``ValueError`` abbrechen → jeder XLSX-Export 500. Verbotene Zeichen → ``_``,
    Steuerzeichen raus, auf 31 Zeichen gekürzt, leer → „Mitarbeiter"; kollidiert
    der Name (Groß-/Kleinschreibung egal) mit einem aus ``existing``, wird
    `` (2)``, `` (3)`` … angehängt — innerhalb der 31 Zeichen (openpyxl hängt
    selbst nur eine Ziffer an und überschreitet dabei die Länge, ODS gar nichts)."""
    title = ILLEGAL_CHARACTERS_RE.sub("", str(raw or ""))
    title = _SHEET_TITLE_FORBIDDEN.sub("_", title)
    title = title.strip().strip("'").strip()[:_SHEET_TITLE_MAX].strip().strip("'")
    if not title:
        title = _SHEET_TITLE_FALLBACK
    taken = {str(t).lower() for t in existing}
    if title.lower() not in taken:
        return title
    n = 2
    while True:
        suffix = f" ({n})"
        candidate = title[:_SHEET_TITLE_MAX - len(suffix)].rstrip() + suffix
        if candidate.lower() not in taken:
            return candidate
        n += 1


def _users_with_data_subqueries(db, tenant_id, period_start: date, period_end: date):
    """(Zeiteintrags-, Abwesenheits-)Subqueries der Personen mit Daten im Zeitraum (F-026)."""
    te = db.query(TimeEntry.user_id).filter(
        TimeEntry.date >= period_start, TimeEntry.date <= period_end
    )
    ab = db.query(Absence.user_id).filter(
        Absence.date >= period_start, Absence.date <= period_end
    )
    if tenant_id is not None:
        te = te.filter(TimeEntry.tenant_id == tenant_id)
        ab = ab.filter(Absence.tenant_id == tenant_id)
    return te.scalar_subquery(), ab.scalar_subquery()


def export_users(db, tenant_id, period_start: date, period_end: date,
                 include_hidden: bool = False) -> List[User]:
    """Mitarbeiter, die in einen §16-Beleg für ``[period_start, period_end]`` gehören.

    Release-Review 1.16.0: die Exporte filterten hart auf ``is_active == True``.
    Das Handbuch weist Admins aber ausdrücklich an, ausgeschiedene Mitarbeiter auf
    „Inaktiv" zu setzen statt zu löschen (§16 ArbZG: 2 Jahre Aufbewahrung) — genau
    diese Personen fielen danach ersatzlos aus jedem Monats- und Jahresbericht,
    auch für Zeiträume, in denen sie noch gearbeitet hatten. Bei einer Prüfung
    fehlten damit die Nachweise, ohne dass irgendwo ein Hinweis erschien.

    Deshalb: aktive Mitarbeiter wie bisher, PLUS inaktive, die im Zeitraum
    tatsächlich Daten haben (Zeiteintrag oder Abwesenheit). Ein Zeitraum ohne
    Daten des Ausgeschiedenen erzeugt weiterhin kein leeres Blatt.

    Ausgeblendete (``is_hidden``) bleiben standardmäßig draußen — eine bewusste
    Sichtbarkeitsentscheidung des Admins wie in der Benutzerliste
    („Ausgeblendete anzeigen"). A2-6 (Audit 2026-11-07): stempelt eine
    ausgeblendete Person (z. B. die Praxisinhaberin), fehlte ihr §16-Beleg ohne
    jeden Ausweg — ``include_hidden=True`` nimmt sie auf (Export-Checkbox
    „Ausgeblendete Mitarbeitende einbeziehen", ArbZG-Berichte); dieselbe Regel
    aktiv/ausgeschieden gilt dann auch für sie. Wie viele Ausgeblendete mit
    Daten fehlen, sagt ``hidden_users_with_data_count``.

    Auch die ArbZG-Berichte (§§ 3–6, 11, ``routers/reports.py``) wählen ihre
    Personen über diese Funktion.
    """
    base = db.query(User)
    if not include_hidden:
        base = base.filter(User.is_hidden == False)  # noqa: E712
    if tenant_id is not None:
        base = base.filter(User.tenant_id == tenant_id)

    te, ab = _users_with_data_subqueries(db, tenant_id, period_start, period_end)

    users = base.filter(User.is_active == True).all()  # noqa: E712
    users += base.filter(
        User.is_active == False,  # noqa: E712
        or_(User.id.in_(te), User.id.in_(ab)),
    ).all()
    return sorted(users, key=lambda u: ((u.last_name or "").lower(), (u.first_name or "").lower()))


def hidden_users_with_data_count(db, tenant_id, period_start: date, period_end: date) -> int:
    """A2-6: ausgeblendete Personen mit Zeiteintrag oder Abwesenheit im Zeitraum —
    die Berichte nennen die Zahl, damit niemand still aus der Auswertung fällt."""
    te, ab = _users_with_data_subqueries(db, tenant_id, period_start, period_end)
    q = db.query(User.id).filter(
        User.is_hidden == True,  # noqa: E712
        or_(User.id.in_(te), User.id.in_(ab)),
    )
    if tenant_id is not None:
        q = q.filter(User.tenant_id == tenant_id)
    return q.count()


def absence_day_target(db, user, d, day_absences, holiday_dates, special_cfg,
                       wh_changes=None, worked_hours=None):
    """Release-Review 1.16.0: Tages-Soll an einem Tag MIT Abwesenheit.

    Alle Datei-Exporte setzten hier pauschal ``Decimal('0.00')`` — „irgendeine
    Abwesenheit ⇒ kein Soll". Das ist an drei Stellen falsch und ließ die
    Summenzeilen desselben §16-Belegs seinem eigenen „Überstunden kumuliert"
    widersprechen:

    * **Halbtag** (``half_day=True``): nur 0,5 × Tagessoll fällt weg. Ein halber
      Urlaubstag plus vier gestempelte Stunden ergab im Export Soll 0 / Ist 4 →
      +4 h Überstunden statt 0.
    * **SICK/TRAINING**: nicht soll-reduzierend — das Soll bleibt stehen (die
      Gutschrift läuft über ``credited_absences``).
    * **OVERTIME**: Soll bleibt, Ist = 0 (docs/BERECHNUNGEN.md §6). Der Export
      zeigte 0/0 und verschluckte damit den Konto-Abbau.

    Delegiert an ``calculation_service._day_soll_contribution`` — dieselbe Quelle,
    die ``get_monthly_target`` und ``get_overtime_account`` nutzen. Damit können
    Bildschirm und Datei nicht mehr auseinanderlaufen. Wochenende, Beschäftigungs-
    fenster und Stichtag bleiben Sache des Aufrufers (wie beim Helper selbst);
    Feiertage behandeln die Exporte in einem eigenen Zweig davor.
    """
    # ``_soll_reducing_absence_half_map`` filtert NICHT selbst nach Typ — im
    # calculation_service übernimmt das die Query (``type.notin_([TRAINING, SICK,
    # OVERTIME])``). Hier kommen die Absencen aus dem Export-Grouping, also muss der
    # Filter an dieser Stelle stehen: TRAINING/SICK/OVERTIME lassen das Soll stehen.
    soll_reducing = [
        a for a in day_absences
        if a.type not in (
            calculation_service.AbsenceType.TRAINING,
            calculation_service.AbsenceType.SICK,
            calculation_service.AbsenceType.OVERTIME,
        )
    ]
    half_map = calculation_service._soll_reducing_absence_half_map(soll_reducing)
    # F1 (1.18.0): an einem Tag mit behaltenem Zeiteintrag streicht eine
    # GANZTÄGIGE soll-reduzierende Abwesenheit nur den nicht gearbeiteten Teil —
    # sonst zeigt der §16-Beleg Soll 0 neben Ist 4 (+4 h), während „Überstunden
    # kumuliert" darunter (get_overtime_account) korrekt rechnet. Die Aufrufer
    # kennen die Netto-Stunden des Tages bereits, also keine zusätzliche Query.
    worked_map = None
    if worked_hours is not None:
        worked_map = {d: Decimal(str(worked_hours))}
    return calculation_service._day_soll_contribution(
        db, user, d,
        holiday_dates=holiday_dates,
        absence_half_map=half_map,
        wh_changes=wh_changes,
        special_cfg=special_cfg,
        worked_map=worked_map,
    )


def _de_hours(value) -> str:
    """'30,0' — deutsche Dezimaldarstellung fuer eine Stundenzahl.

    NICHT mehr fuer die #415-Historie verwendet (dort steht :func:`_de_hours_exact`),
    aber weiterhin fuer andere Stundenausgaben. Achtung beim Wiederverwenden: eine
    Nachkommastelle rundet, und Python rundet ``%.1f`` half-even, waehrend
    JavaScript ``toFixed(1)`` kaufmaennisch rundet — jeder Wert auf ``.25`` faellt
    zwischen Backend und Frontend auseinander (38,25 → „38,2" hier, „38,3" dort).
    """
    return f"{float(value):.1f}".replace(".", ",")


def _de_hours_exact(value) -> str:
    """'8,0' / '8,5' / '8,25' — Stundenwert in DE-Schreibweise, verlustfrei.

    DIE Zahlformatierung der #415/#431-Vertragshistorie, in BEIDEN Modi.

    Die Tagesstunden und die daraus gebildete Wochensumme sind ``Numeric(4,2)``
    (#431 hat den Spaltentyp genau dafuer verbreitert, und
    ``WorkingHoursChangeCreate`` begrenzt nur ``0..60`` ohne Nachkommastellen-
    Limit): 8,25 h ist ein realer Vertragswert. Mit einer Nachkommastelle
    (:func:`_de_hours`) schriebe die Datei „8,2", der Frontend-Zwilling
    ``toFixed(1)`` dagegen „8,3" — Bildschirm und Datei wuerden sich
    widersprechen. Bei zwei Nachkommastellen rundet fuer diesen Spaltentyp gar
    nichts mehr, die beiden Seiten koennen also nicht auseinanderlaufen.
    Eine belanglose zweite Null faellt weg ('8,00' → '8,0').

    Byte-Identitaet zu #415: fuer JEDEN Wert mit hoechstens einer Nachkommastelle
    — also jeden, den ``Numeric(4,1)`` vor diesem Branch ueberhaupt speichern
    konnte — liefert diese Funktion exakt dieselbe Zeichenkette wie
    :func:`_de_hours`. Der Wechsel aendert nur die Werte, die vorher falsch
    (bzw. zwischen den beiden Seiten uneinig) waren. Nachgewiesen in
    ``test_415_working_hours_history_reports.py::TestDeHoursExactIsAByteIdenticalUpgrade``.
    """
    # #613: kaufmännisch auf der kürzesten Dezimaldarstellung (``str(float)``),
    # wortgleich zu ``utils/formatters.ts::deHoursExact`` — ``f"{x:.2f}"`` rundete
    # exakte Halbe (30,125) zur geraden Ziffer, ``toFixed`` aufwärts. Seit dem Mittel
    # eines Wechsels sind solche Werte häufig; vorher praktisch unerreichbar.
    shortest = str(float(value) + 0.0)  # + 0.0: −0,0 wird 0,0 (wie JS `String(-0)`)
    if "e" in shortest or "E" in shortest:
        text = f"{float(value):.2f}"
    else:
        text = str(Decimal(shortest).quantize(Decimal("0.01"), ROUND_HALF_UP))
    if text.endswith("0"):
        text = text[:-1]
    return text.replace(".", ",")


def _de_hours_compact(value) -> str:
    """Wie :func:`_de_hours_exact`, ohne die belanglose Nachkommastelle:
    '8' statt '8,0' ('8,25' bleibt '8,25')."""
    text = _de_hours_exact(value)
    return text[:-2] if text.endswith(",0") else text


def format_hours_de(value) -> str:
    """Oeffentlicher Name von :func:`_de_hours_exact` — dieselbe Regel, nicht
    eine zweite.

    Gibt es, damit Flaechen AUSSERHALB der Dateiexporte (Task 15: die
    Klartext-Stunden im Aenderungsprotokoll) dieselbe verlustfreie deutsche
    Schreibweise benutzen, ohne einen privaten Namen quer durch die Module zu
    importieren oder — schlimmer — ein zweites ``f"{x:.2f}".replace(...)``
    aufzumachen, das dann irgendwann anders rundet.
    """
    return _de_hours_exact(value)


# Deutsche Klartext-Labels der eingebauten Abwesenheitstypen. EINE Definition
# fuer dieses Modul (vorher stand derselbe Dict dreimal woertlich in den
# Detail-Grids) — plus Task 15: das Aenderungsprotokoll benennt die
# nachgezogene Abwesenheit im selben Vokabular wie der §16-Export.
# ``ods_export_service.ABSENCE_LABELS`` ist die eigenstaendige, inhaltsgleiche
# Konstante des ODS-Zwillings.
ABSENCE_TYPE_LABELS_DE = {
    "vacation": "Urlaub",
    "sick": "Krank",
    "training": "Fortbildung",
    "overtime": "Überstundenausgleich",
    "other": "Sonstiges",
    "paid_leave": "Bez. Freistellung",
}


_WEEKDAY_LABELS = ("Mo", "Di", "Mi", "Do", "Fr")


def format_day_plan(day_hours, compact: bool = False) -> str:
    """#431: der Tagesplan als Klartext — ``'Mo 8,0 / Di 5,0 / Mi 4,0'``.

    Wochentage ohne Stunden stehen NICHT drin, weder ``None`` noch ``0``: ein Tag
    ohne Soll ist kein Arbeitstag (er zaehlt auch nicht in die Arbeitstage), und
    ein angehaengtes „Do 0,0 / Fr 0,0" blaeht jede Kopfzeile auf, ohne etwas zu
    sagen. Leerstring, wenn kein einziger Tag Stunden traegt (per Schema
    unmoeglich, aber Bestandszeilen sind nicht garantiert).

    ``compact`` ist die Kurzform fuer die PDF-Meta (Inline-Absatz, Schriftgroesse
    8, Querformat).
    """
    fmt = _de_hours_compact if compact else _de_hours_exact
    return " / ".join(
        f"{label} {fmt(hours)}"
        for label, hours in zip(_WEEKDAY_LABELS, day_hours or ())
        if hours is not None and float(hours) > 0
    )


def format_weekly_hours_history(segments, compact: bool = False) -> str:
    """#415: die Vertragsaenderungen eines Zeitraums als Klartext.

    ``segments`` ist die Ausgabe von
    :func:`calculation_service.weekly_hours_segments`. Das ERSTE Segment ist der
    zum Zeitraumsbeginn gueltige Zustand und steht bereits als Zahl in der
    Kopfzeile/Spalte — hier interessieren nur die Aenderungen danach.

    Leerstring, wenn sich im Zeitraum nichts geaendert hat: die Aufrufer
    schreiben die Zelle dann gar nicht erst, sodass unveraenderte Berichte
    exakt so aussehen wie vorher.

    Der Grundsatz richtet sich nach dem Modus des Segments:

    * gleichmaessig — ``ab 15.03.2026: 30,0 Std/Woche`` (woertlich wie seit #415)
    * Tagesplan (#431) — ``ab 01.03.2026: Mo 8,0 / Di 5,0 / Mi 4,0 = 17,0 h/Woche``

    Aendern sich im gleichmaessigen Modus die ARBEITSTAGE, werden sie zusaetzlich
    genannt (``ab 16.03.2026: 40,0 Std/Woche auf 4 Arbeitstage``) — siehe
    :func:`_work_days_suffix`.

    Arbeitszeit-Bloecke (Spec 15.2) kommen NUR hinzu, wenn
    ``calculation_service.blocks_changed`` fuer das Segment gegenueber seinem
    Vorgaenger anschlaegt (Bloecke oder Pausen geaendert); sonst bleibt der Satz
    byte-identisch zum Grundsatz oben — auch wenn nach Migration 073 jede
    Verlaufszeile dasselbe Altfenster traegt (E20). Drei Faelle, siehe
    :func:`_format_segment_change`:

    * neue Bloecke ERSETZEN den Grundsatz (samt Arbeitstage-Zusatz — die
      Bloecke nennen die Tage selbst):
      ``ab 01.09.2026: Mo 08:00–12:00 + 15:00–18:00 (Pause 30 Min) / Di 08:00–13:00 = 11,5 h/Woche``;
      in der PDF-Kurzform (``compact``)
      ``ab 01.09.2026: Mo 08:00–12:00+15:00–18:00 P30 / Di 08:00–13:00 = 11,5 h/Woche``
    * ein Altfenster (Bloecke ohne Pausenangabe wie aus Migration 073 — kappt
      nur, treibt kein Soll) wird an den Grundsatz angehaengt:
      ``ab 01.09.2026: 40,0 Std/Woche · Mo 07:30–16:30 (nur Kappung)``
    * entfernte Bloecke werden an den Grundsatz angehaengt:
      ``ab 01.10.2026: Mo 6,5 / Di 5,0 = 11,5 h/Woche · ohne Arbeitszeit-Blöcke``

    Der Frontend-Zwilling ``utils/formatters.ts::formatWeeklyHoursChanges`` muss
    WORTGLEICH bleiben — Bildschirm und Datei duerfen nicht verschiedene Saetze
    sagen. Der Bildschirm zeigt immer die Langform; die Kurzformen
    (``compact``: „P30", „4 Tage") stehen nur in der PDF-Meta.
    """
    # #613: gilt schon zu Beginn ein Wechsel, nennt der Satz ihn zuerst — die
    # Kopfzahl ist dann nur das Mittel. Ohne Wechsel unverändert (Leerstring bei
    # einem Segment).
    parts = []
    if segments and getattr(segments[0], "rotation", None) is not None:
        parts.append(format_rotation(segments[0].rotation, segments[0].weekly_hours, segments[0].start,
                                     compact=compact))
    # Der Vorgaenger ist Teil der Aussage: „auf 4 Arbeitstage" steht nur da,
    # wo sich die Arbeitstage tatsaechlich geaendert haben.
    parts += [_format_segment_change(seg, previous=segments[i], compact=compact)
              for i, seg in enumerate(segments[1:])]
    return "; ".join(parts)


def _attach_overflow_comment(cell, text: str) -> None:
    """Fund D (Abschluss-Review #431): ein Excel-Kommentar statt eine breitere
    Spalte oder Zeilenumbruch.

    Die #415-Aenderungszeile (``format_weekly_hours_history``) steht in einer
    Metadaten-Zelle mit einer NICHT-leeren Nachbarzelle rechts (``G1`` traegt
    „Monat:") — Excel/LibreOffice ueberlaufen langen Zellinhalt nur in LEERE
    Nachbarzellen, alles darueber hinaus wird beim Anzeigen abgeschnitten. Bei
    mehreren Aenderungen im Zeitraum (``"; "``-verkettet) oder einer
    Tagesplan-Zeile („ab 15.03.2026: Mo 8,0 / Di 5,0 / Mi 4,0 = 17,0 h/Woche",
    53 Zeichen) ist der Satz in der zwoelf Zeichen breiten Spalte F praktisch
    unsichtbar, OHNE dass ein Abschneide-Hinweis (z. B. „…") das anzeigt — die
    Zelle wirkt vollstaendig, ist es aber nicht.

    Eine breitere Spalte F wuerde den Wert JEDER Zeile der „Netto (Std)"-Spalte
    darunter mitziehen (dieselbe Spalte traegt ab Zeile 4 die taegliche
    Netto-Stunden-Zahl) — ein 50+ Zeichen breiter Spaltenkopf fuer eine
    zweistellige Zahl. Ein Zeilenumbruch (``wrap_text``) haette dieselbe
    Nebenwirkung ueber die Zeilenhoehe von Zeile 1 (dort stehen „Mitarbeiter:"
    und der Name, die keinen Umbruch brauchen). Ein Kommentar aendert weder
    Spaltenbreite noch Zeilenhoehe noch die Position einer einzigen bestehenden
    Spalte — Kundenauswertungen, die auf festen Spalten dieser Dateien laufen,
    sind unberuehrt. Excel/LibreOffice markieren die Zelle mit einem kleinen
    Eck-Indikator; der volle Satz steht beim Hovern/Oeffnen des Kommentars,
    unabhaengig von der Spaltenbreite.
    """
    cell.comment = Comment(text, "PraxisZeit")


def _work_days_suffix(segment, previous, compact: bool = False) -> str:
    """„ auf 4 Arbeitstage" — aber NUR, wenn dieses Segment die Arbeitstage
    gegenueber ``previous`` tatsaechlich aendert (Leerstring sonst).

    Grund (Abschluss-Review #431, Fund 1): ``weekly_hours_segments`` splittet auf
    dem VOLLSTAENDIGEN Snapshot, die #415-Formulierung nannte aber nur die
    Wochenstunden. „40 h auf 5 Tage" → „40 h auf 4 Tage" erzeugte damit eine
    Aenderungszeile, die zeichengleich zur Kopfzeile war (zweimal „40,0"),
    waehrend ``get_daily_target_for_date`` (= Wochenstunden ÷ Arbeitstage) das
    Tagessoll derselben Tageszeilen von 8,00 h auf 10,00 h hob — genau der
    selbstwidersprüchliche §16-Beleg, gegen den #415 angetreten ist. Und seit
    #431 ist der Dialog der EINZIGE Weg, die Arbeitstage zu aendern.

    Die Bedingung „nur bei tatsaechlicher Aenderung" haelt den eingefrorenen
    #415-Wortlaut fuer JEDEN Fall byte-identisch, der vor diesem Branch moeglich
    war: die Arbeitstage waren nicht historisiert, alle Segmente eines
    Mitarbeitenden trugen denselben Wert — der Zusatz kann dort nie erscheinen
    (Test ``TestWorkDaysChangeIsNamed::test_unchanged_work_days_keep_the_frozen_415_wording``).

    ``compact`` (PDF-Meta, Schriftgroesse 8 im Querformat) kuerzt „Arbeitstage"
    zu „Tage" — wie die Kurzform der Stundenwerte auch.
    """
    if not calculation_service.work_days_changed(previous, segment):
        return ""
    days = segment.work_days_per_week
    if days is None:
        return ""
    days = int(days)
    if compact:
        return f" auf {days} {'Tag' if days == 1 else 'Tage'}"
    return f" auf {days} {'Arbeitstag' if days == 1 else 'Arbeitstage'}"


def _format_segment_change_base(segment, previous=None, compact: bool = False) -> str:
    """Ein Segment als „ab <Datum>: <Zustand>". ``previous`` ist das unmittelbar
    davor gueltige Segment (``None`` = keins) und entscheidet allein darueber, ob
    die Arbeitstage genannt werden. Ohne Arbeitszeit-Blöcke — die haengt
    :func:`_format_segment_change` an (Spec 15.2)."""
    prefix = f"ab {segment.start.strftime('%d.%m.%Y')}: "
    suffix = ""
    if segment.use_daily_schedule:
        plan = format_day_plan(segment.day_hours, compact=compact)
        if plan:
            total = _de_hours_compact if compact else _de_hours_exact
            return f"{prefix}{plan} = {total(segment.weekly_hours)} h/Woche"
        # Kein einziger Tageswert → auf die gleichmaessige Formulierung
        # zurueckfallen, statt einen leeren Satz zu schreiben. Ohne Zusatz: die
        # Arbeitstage einer (per Schema unmoeglichen) Zeile ohne einen einzigen
        # Tageswert sagen nichts, und der Satz bleibt so woertlich der bisherige.
    else:
        suffix = _work_days_suffix(segment, previous, compact=compact)
    # Auch der gleichmaessige Zweig formatiert verlustfrei (`_de_hours_exact`):
    # fuer jeden vor diesem Branch speicherbaren Wert ist das zeichengleich zu
    # #415, und nur so sagen Datei und Bildschirm bei 38,25 h dasselbe.
    # `compact` wirkt auf die STUNDENZAHL hier NICHT — die #415-Formulierung
    # bleibt in der PDF-Meta woertlich (`_de_hours_exact`, nicht
    # `_de_hours_compact`).
    return f"{prefix}{_de_hours_exact(segment.weekly_hours)} Std/Woche{suffix}"


def format_rotation(rot, weekly_hours, start=None, compact: bool = False) -> str:
    """#613: ein Wechsel alle N Wochen als Klartext — DIE eine Formulierung für
    Datei-Exporte, Bildschirm (Zwilling ``utils/formatters.ts::formatRotation``,
    wortgleich) und Änderungsprotokoll.

    Kurzform (``compact``, PDF-Meta): ``Ø 30,0 h im Wechsel über 2 Wochen ab
    14.12.2026: Woche 1 34,0 h, Woche 2 26,0 h``. Die lange Form nennt je Woche
    den Tagesplan bzw. die Blöcke: ``Woche 1 Mo 8,0 / Di 8,0 = 34,0 h``; eine
    Woche ohne Stunden heißt ``Woche 2 frei``. Weicht der Montag der Woche 1 vom
    Montag der Woche von ``start`` ab, folgt ``(Woche 1 ab <Montag>)``."""
    from app.services.rotation_service import week_monday
    head = f"Ø {_de_hours_exact(weekly_hours)} h im Wechsel über {len(rot.weeks)} Wochen"
    if start is not None:
        head += f" ab {start.strftime('%d.%m.%Y')}"
    if start is None or rot.anchor != week_monday(start):
        head += f" (Woche 1 ab {rot.anchor.strftime('%d.%m.%Y')})"
    parts = []
    for k, week in enumerate(rot.weeks, start=1):
        total = sum(week.day_hours, Decimal("0"))
        if compact:
            parts.append(f"Woche {k} {_de_hours_exact(total)} h")
            continue
        if week.blocks is not None and any(week.blocks):
            plan = work_blocks_service.blocks_text(week.blocks, week.pauses, compact=False)
        else:
            plan = format_day_plan(week.day_hours)
        parts.append(f"Woche {k} {plan} = {_de_hours_exact(total)} h" if plan else f"Woche {k} frei")
    return f"{head}: {', '.join(parts)}"


def _format_segment_change(segment, previous=None, compact: bool = False) -> str:
    """Spec 15.2: wie bisher (:func:`_format_segment_change_base`) — Blöcke nur,
    wenn sie sich gegenüber ``previous`` geändert haben
    (``calculation_service.blocks_changed``): neue Blöcke ersetzen den Satz, ein
    Altfenster und das Entfernen von Blöcken werden angehängt. Frontend-Zwilling
    ``utils/formatters.ts::formatWeeklyHoursChanges`` (wortgleich); ``compact``
    ist die PDF-Kurzform („Mo 08:00–12:00+15:00–18:00 P30")."""
    if getattr(segment, "rotation", None) is not None:  # #613
        return format_rotation(segment.rotation, segment.weekly_hours, segment.start, compact=compact)
    base = _format_segment_change_base(segment, previous, compact=compact)
    if not calculation_service.blocks_changed(previous, segment):
        return base
    if segment.blocks is None:
        return f"{base} · ohne Arbeitszeit-Blöcke"
    spans = work_blocks_service.blocks_text(segment.blocks, segment.block_pauses, compact=compact)
    if work_blocks_service.is_legacy_week(work_blocks_service.ParsedWeek(segment.blocks, segment.block_pauses)):
        return f"{base} · {spans} (nur Kappung)"
    total = _de_hours_compact if compact else _de_hours_exact
    return f"ab {segment.start.strftime('%d.%m.%Y')}: {spans} = {total(segment.weekly_hours)} h/Woche"


def escape_pdf_text(value):
    """Escape user-controlled text before it is placed into a reportlab
    ``Paragraph``.

    reportlab parses an intra-paragraph XML/HTML-like markup mini-language
    (``<b>``, ``<font>``, ``<a href>``, ``<img src>``, entities). Unescaped
    free text (notes, names, billing fields) is therefore an injection sink:
    content/link spoofing into the official §16 PDF, a server-side fetch of an
    attacker-chosen ``<img src>`` URL (SSRF), and — most reliably — a single
    unbalanced tag raises during ``doc.build`` and 500s the whole report.

    This is the PDF-side counterpart to :func:`neutralize_spreadsheet_formula`
    and must be applied at every ``Paragraph`` that carries user input.
    ``&`` ``<`` ``>`` are the only characters reportlab treats as markup."""
    if value is None:
        return ""
    from xml.sax.saxutils import escape as _xml_escape
    return _xml_escape(str(value))


def single_user_selection(only_user, tenant_id):
    """#596: Personenfilter der Monats-Exporter — ``[only_user]``.

    ``tenant_id`` muss (falls gesetzt) der Mandant der Person sein, sonst ``ValueError``.
    """
    if tenant_id is not None and str(tenant_id) != str(only_user.tenant_id):
        raise ValueError("only_user gehört nicht zum angegebenen Mandanten")
    return [only_user]


def generate_monthly_report(db: Session, year: int, month: int, include_health_data: bool = False, tenant_id=None, include_hidden: bool = False, *, only_user=None) -> BytesIO:
    """
    Generate Excel report for all employees for a given month.
    #596: ``only_user`` setzt die Auswahl auf genau diese Person (Mandant muss passen).
    Creates one sheet per employee.

    Args:
        db: Database session
        year: Year
        month: Month (1-12)
        include_health_data: If False (default), sick absences are shown as "Abwesenheit" (Art. 9 DSGVO protection)
        tenant_id: F-026 belt-and-suspenders explicit tenant filter (on top of RLS)

    Returns:
        BytesIO object containing Excel file
    """
    wb = Workbook()
    # Remove default sheet
    wb.remove(wb.active)

    # Get all active, non-hidden employees (F-026: explicit tenant filter on top of RLS)
    if only_user is not None:
        users = single_user_selection(only_user, tenant_id)
    else:
        users = export_users(db, tenant_id, date(year, month, 1),
                             date(year, month, monthrange(year, month)[1]),
                             include_hidden=include_hidden)  # A2-6

    for user in users:
        _create_employee_sheet(wb, db, user, year, month, include_health_data)

    return save_workbook(wb)  # S2-7: Formelsperre über den Zelltyp


def _load_reason_names(db: Session, tenant_id) -> dict:
    """#312: {str(reason_id): name} for the tenant — custom-reason export labels."""
    return {
        str(r.id): r.name for r in db.query(AbsenceReason.id, AbsenceReason.name)
        .filter(AbsenceReason.tenant_id == tenant_id).all()
    }


def _absence_export_label(absence, type_map: dict, reason_names: dict, include_health_data: bool):
    """#312: (label, show_note) for an absence in §16 exports.

    SICK *and* custom-reason absences are masked (label "Abwesenheit", note
    hidden) unless health data is explicitly included — a custom reason can be
    health-sensitive (e.g. "Reha"). Otherwise a custom reason shows its own
    name; built-in types use the German type label.

    A2-11/S2-12 (Audit 2026-11-07) — Produktentscheidung, bewusst so: die
    Datei-Exporte maskieren NUR Krank und eigene Gründe. ``OTHER`` („Sonstiges"/
    „unbezahlt frei") und ``PAID_LEAVE`` stehen im Klartext, anders als in den
    Kollegen-Feeds (``_MASKED_ABSENCE_TYPES`` = {SICK, OTHER, PAID_LEAVE}): die
    Exporte bekommt nur die Verwaltung, die die Art der Freistellung für Lohn
    und Saldo braucht, die Kollegen-Feeds sieht das ganze Team. Kind-krank
    (§ 45 SGB V) läuft über einen eigenen Grund (``reason_id``) und wird damit
    maskiert. EINE Stelle für alle drei Exporter (XLSX, ODS, PDF) und das
    Monatsjournal (``_absence_export_label``-Parität) — nicht je Datei abweichen.
    Doku: docs/BERECHNUNGEN.md („Maskierung in den Datei-Exporten").
    """
    if (absence.type.value == "sick" and not include_health_data) or \
       (absence.reason_id is not None and not include_health_data):
        return "Abwesenheit", False
    if absence.reason_id is not None:
        return reason_names.get(str(absence.reason_id)) or type_map.get(absence.type.value, absence.type.value), True
    return type_map.get(absence.type.value, absence.type.value), True


def absence_hours_text(absence) -> str:
    """Stunden hinter der Abwesenheitsart einer Tageszeile („8.25h") — eine
    Rundung für Excel, ODS und PDF."""
    return f"{round(float(absence.hours), 2)}h"


def night_worker_export_value(user, include_health_data: bool) -> str:
    """A2-11: DIE Regel für das Kennzeichen „Nachtarbeitnehmer (§ 6 Abs. 2)" in
    allen Datei-Exporten (XLSX Monat/Jahr/klassisch, ODS ebenso, PDF-Kopfzeile).

    DSGVO F-006 / DSFA: das Kennzeichen ist gesundheitsnah (es löst die
    arbeitsmedizinische Untersuchung nach § 6 Abs. 3 aus) und erscheint deshalb
    nur mit „Krankheitsdaten einschließen"; sonst „–". Bis zum Audit 2026-11-07
    zeigten der XLSX-Monatsreport und das PDF es immer, die übrigen Dateien
    maskierten es — dieselbe Auskunft hing vom Dateiformat ab. Die einzelnen
    Nachtarbeitstage („Nachtarbeit (§6 ArbZG)" in der Tageszeile, Summe
    „Nachtarbeitstage") bleiben immer sichtbar: sie sind Arbeitszeit, kein
    Status. Für die Aufsicht exportiert die Verwaltung mit Freigabe."""
    if not include_health_data:
        return "–"
    return "Ja" if user.is_night_worker else "Nein"


def _create_employee_sheet(wb: Workbook, db: Session, user: User, year: int, month: int, include_health_data: bool = False):
    """
    Create a worksheet for a single employee.

    Columns:
    - Datum
    - Wochentag
    - Von
    - Bis
    - Pause (Min)
    - Netto (Std)
    - Soll (Std)
    - Differenz
    - Abwesenheit
    - Bemerkung
    - Unterbrechung (Min)   (#498, angehängt)
    - Zeiteinträge          (#498, angehängt)
    - Nicht angerechnet (Min) (Spec 2026-10-08, angehängt)
    - Gestempelt (Von–Bis), Anwesenheit laut Stempel (Std),
      Pausenausnahme (§4 ArbZG)   (A2-4, angehängt)
    """
    sheet = wb.create_sheet(title=safe_sheet_title(f"{user.last_name} {user.first_name}", wb.sheetnames))

    reason_names = _load_reason_names(db, user.tenant_id)  # #312

    # #449: EIN Preload je Mitarbeitendem statt einer WorkingHoursChange-Query
    # pro Tag (get_schedule_for_date/get_daily_target_for_date lösen den
    # Vertrags-Snapshot sonst 28-31× einzeln auf, plus die #415-Kopfzeile
    # unten). F-026: tenant-gefiltert.
    wh_changes = calculation_service.user_wh_changes(db, user)
    # F901: Tag ohne Stundenzählung einer Person, die sonst Stunden zählt →
    # „Differenz" 0 (dieselbe Regel wie get_monthly_actual); Netto bleibt sichtbar.
    ist_counted = calculation_service.ist_counted_predicate(db, user, wh_changes)

    # Row 1–2: ArbZG-relevante Mitarbeiter-Metadaten (§16 ArbZG Aufzeichnungspflicht)
    sheet.cell(row=1, column=1).value = "Mitarbeiter:"
    sheet.cell(row=1, column=1).font = Font(bold=True)
    sheet.cell(row=1, column=2).value = neutralize_spreadsheet_formula(f"{user.first_name} {user.last_name}")
    # #415: der zum MONATSBEGINN gueltige Vertragswert — nicht der aktuelle.
    # Sonst widerspricht die Kopfzeile den historisch gerechneten Tageszeilen.
    _last_day = monthrange(year, month)[1]
    _wh_segments = calculation_service.weekly_hours_segments(
        db, user, date(year, month, 1), date(year, month, _last_day), wh_changes=wh_changes
    )
    sheet.cell(row=1, column=4).value = "Wochenstunden:"
    sheet.cell(row=1, column=4).font = Font(bold=True)
    sheet.cell(row=1, column=5).value = round(float(_wh_segments[0].weekly_hours if _wh_segments else user.weekly_hours), 2)  # #592
    _wh_history = format_weekly_hours_history(_wh_segments)
    if _wh_history:
        sheet.cell(row=1, column=6).value = _wh_history
        # Fund D: F1 hat mit G1 ("Monat:") eine nicht-leere Nachbarzelle — der
        # Satz laeuft nicht ueber, siehe _attach_overflow_comment.
        _attach_overflow_comment(sheet.cell(row=1, column=6), _wh_history)
    sheet.cell(row=1, column=7).value = "Monat:"
    sheet.cell(row=1, column=7).font = Font(bold=True)
    sheet.cell(row=1, column=8).value = f"{month:02d}/{year}"
    sheet.cell(row=2, column=1).value = "§18 ArbZG-befreit:"
    sheet.cell(row=2, column=1).font = Font(bold=True)
    sheet.cell(row=2, column=2).value = "Ja" if user.exempt_from_arbzg else "Nein"
    sheet.cell(row=2, column=4).value = "Nachtarbeitnehmer (§6 Abs. 2 ArbZG):"
    sheet.cell(row=2, column=4).font = Font(bold=True)
    sheet.cell(row=2, column=5).value = night_worker_export_value(user, include_health_data)  # A2-11
    # Row 3: blank separator

    # Row 4: Column headers
    # #498: Spalten 11/12 ANGEHÄNGT, nie eingeschoben — Kundenauswertungen lesen
    # die Spalten 1–10 positionsweise. Spec 2026-10-08, 15.1: Spalte 13 ebenso.
    headers = ["Datum", "Wochentag", "Von", "Bis", "Pause (Min)", "Netto (Std)", "Soll (Std)", "Differenz", "Abwesenheit", "Bemerkung",
               "Unterbrechung (Min)", "Zeiteinträge", NOT_CREDITED_HEADER,
               # A2-4: tatsächliche Stempel + § 4-Ausnahme, angehängt (Spalten 14–16).
               STAMPED_HEADER, PRESENCE_HEADER, BREAK_WAIVER_HEADER]
    for col_num, header in enumerate(headers, 1):
        cell = sheet.cell(row=4, column=col_num)
        cell.value = header
        cell.font = Font(bold=True)
        cell.fill = PatternFill(start_color="CCE5FF", end_color="CCE5FF", fill_type="solid")
        cell.alignment = Alignment(horizontal="center")

    # Get data
    _, last_day = monthrange(year, month)

    # Get all time entries for the month (list-based: multiple entries per day)
    # F-026: explicit tenant filter (belt-and-suspenders on top of RLS)
    time_entries = db.query(TimeEntry).filter(
        TimeEntry.user_id == user.id,
        TimeEntry.tenant_id == user.tenant_id,
        date_in_month(TimeEntry.date, year, month)
    ).order_by(TimeEntry.start_time).all()
    entries_by_date = _group_by_date(time_entries)  # #219: shared

    # Get all absences for the month.
    # I-1: ein Tag kann MEHRERE Absences tragen (Unique-Constraint ist je
    # (date, type) — z. B. ein halber Tag Urlaub + ein halber Tag Sonstiges).
    # Daher pro Tag eine LISTE statt einer einzelnen Absence, sonst verschluckt
    # die Anzeige die zweite stillschweigend.
    # F-026: explicit tenant filter (belt-and-suspenders on top of RLS)
    absences = db.query(Absence).filter(
        Absence.user_id == user.id,
        Absence.tenant_id == user.tenant_id,
        date_in_month(Absence.date, year, month)
    ).all()
    absences_by_date = _group_by_date(absences)  # #219: shared

    # Get public holidays (tenant-scoped: each tenant may run a different
    # state-holiday set, so a global query would leak or miss holidays).
    holidays = db.query(PublicHoliday).filter(
        PublicHoliday.tenant_id == user.tenant_id,
        date_in_month(PublicHoliday.date, year, month),
    ).all()
    holidays_by_date = {holiday.date: holiday for holiday in holidays}

    # #146: configurable 24./31.12. handling — load once, apply per working day
    # so the exported Soll column matches get_monthly_target() (half_day → ×0.5,
    # free → ×0). N-1: previously the export showed the full daily target on a
    # configured half/free day, diverging from the calculated monthly Soll.
    special_day_config = special_days_service.get_special_day_config(db, user.tenant_id, year)

    # German weekday names
    weekday_names = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]

    row = 5  # Data starts after 3-row header + blank
    # Audit 2026-07-31: diese beiden Summen speisen die Summenzeilen NICHT mehr
    # (die holt sich get_monthly_target/get_monthly_actual, siehe unten). Sie
    # bleiben als Summe der PER-TAG-Zeilen stehen — nicht wieder anschliessen.
    total_net = Decimal('0.00')
    total_target = Decimal('0.00')
    night_work_count = 0
    month_not_credited = 0  # Spec 15.1: Summenzeile

    # Iterate through all days of the month
    for day in range(1, last_day + 1):
        current_date = date(year, month, day)
        weekday = current_date.weekday()
        weekday_name = weekday_names[weekday]
        is_sunday = weekday == 6

        # Check if it's a weekend, holiday, or absence
        is_weekend = weekday >= 5
        is_holiday = current_date in holidays_by_date
        day_absences = absences_by_date.get(current_date, [])  # I-1: alle Absences des Tages

        # Date column
        sheet.cell(row=row, column=1).value = current_date
        sheet.cell(row=row, column=1).number_format = 'DD.MM.YYYY'

        # Weekday column
        sheet.cell(row=row, column=2).value = weekday_name

        # Get time entries if exist (may be multiple per day)
        day_entries = entries_by_date.get(current_date, [])
        # F2 (1.18.0): Tage außerhalb des Beschäftigungsfensters (vor
        # first_work_day / nach last_work_day) tragen weder Soll noch Ist —
        # get_daily_target_for_date kennt das Fenster NICHT und lieferte hier das
        # volle Tagessoll, während "Überstunden kumuliert" (get_overtime_account)
        # im selben Blatt und die Jahresübersicht im selben Workbook bereits
        # gefenstert rechnen (#193/#195). Die Stempel (Von/Bis) bleiben sichtbar,
        # zählen aber 0 — Detailzeilen und Summenzeile sind damit beide gefenstert.
        in_window = calculation_service._within_employment_window(user, current_date)

        # Night work check (§6 / §2 Abs. 4 ArbZG)
        is_night_wrk = any(
            e.end_time is not None and is_night_work(e.start_time, e.end_time)
            for e in day_entries
        )
        if is_night_wrk:
            night_work_count += 1

        if day_entries:
            first_start = day_entries[0].start_time
            # spätestes Ende des Tages, nicht der zuletzt START-ende Eintrag — bei
            # überlappenden Mehrfach-Einträgen (A 08–17, B 12–14) war "Bis" sonst
            # 14:00 statt 17:00 (Review 2026-06-23, §16-Korrektheit).
            last_end = max((e.end_time for e in day_entries if e.end_time), default=None)
            total_break = sum(e.break_minutes or 0 for e in day_entries)
            total_day_net = sum(e.net_hours for e in day_entries)
            if not in_window:
                total_day_net = Decimal('0.00')  # F2: Von/Bis sichtbar, Ist 0
            sheet.cell(row=row, column=3).value = first_start.strftime('%H:%M')
            sheet.cell(row=row, column=4).value = last_end.strftime('%H:%M') if last_end else 'offen'
            sheet.cell(row=row, column=5).value = total_break
            sheet.cell(row=row, column=6).value = round(float(total_day_net), 2)  # #592: Zelle 2 Stellen wie ODS
            sheet.cell(row=row, column=6).number_format = '0.00'
            # #498: geteilter Dienst — Von/Bis bleiben der Rahmen des Tages
            # (kompatibel), die Bloecke und die Unterbrechung dazwischen stehen
            # in den angehaengten Spalten 11/12.
            _blocks, _gap = day_work_blocks(day_entries)
            sheet.cell(row=row, column=11).value = _gap
            if _blocks:
                sheet.cell(row=row, column=12).value = _blocks
            # Spec 15.1: Spalte 13 — Lücke + Hülle (P19), angehängt.
            _credit = day_credit_minutes(day_entries)
            sheet.cell(row=row, column=13).value = _credit.not_credited
            month_not_credited += _credit.not_credited
            # A2-4: Spalten 14–16 — Rohstempel, Anwesenheit (> 10 h rot), § 4-Ausnahme.
            _write_stamp_columns(sheet, row, day_stamps(day_entries))
            # Bemerkung (col 10): Begründung für mehr als 10 h, §10-Ausnahmegrund, entry.note
            bemerkung_parts = max_hours_remarks(day_entries)
            for e in day_entries:
                if e.sunday_exception_reason and (is_sunday or is_holiday):
                    bemerkung_parts.append(f"§10-Ausnahmegrund: {e.sunday_exception_reason}")
                if e.note:
                    bemerkung_parts.append(e.note)
            if bemerkung_parts:
                sheet.cell(row=row, column=10).value = neutralize_spreadsheet_formula(" | ".join(bemerkung_parts))
            net = total_day_net
            total_net += net
        else:
            net = Decimal('0.00')
            sheet.cell(row=row, column=6).value = 0.00
            sheet.cell(row=row, column=6).number_format = '0.00'

        # Per-day target using the historical contract snapshot (#431)
        schedule = calculation_service.get_schedule_for_date(db, user, current_date, wh_changes=wh_changes)
        daily_target = calculation_service.get_daily_target_for_date(user, current_date, schedule)
        # #146: Sondertag-/Verkürzungsregel ``special_day_target`` (only the working-day branch below
        # consumes daily_target; the weekend/holiday/absence branches hardcode 0).
        raw_daily_target = daily_target  # unweighted snapshot target (credit weight)
        daily_target = special_days_service.special_day_target(current_date, raw_daily_target, special_day_config)

        # Target hours + Abwesenheit (col 9) – korrekte Labels für §9/§10/§6
        if not in_window:
            target = Decimal('0.00')  # F2: kein Soll außerhalb der Beschäftigung
            sheet.cell(row=row, column=9).value = "Außerhalb des Beschäftigungszeitraums"
        elif is_weekend:
            target = Decimal('0.00')
            if is_sunday and day_entries:
                abw = "Sonntagsarbeit (§9/§10 ArbZG)"
            elif is_sunday:
                abw = "Sonntag"
            else:
                abw = "Samstag"
            if is_night_wrk:
                abw += " | Nachtarbeit (§6 ArbZG)"
            sheet.cell(row=row, column=9).value = neutralize_spreadsheet_formula(abw)
            for col in range(1, EXPORT_LAST_COLUMN + 1):
                sheet.cell(row=row, column=col).fill = PatternFill(start_color="E8E8E8", end_color="E8E8E8", fill_type="solid")
        elif is_holiday:
            target = Decimal('0.00')
            holiday = holidays_by_date[current_date]
            if day_entries:
                abw = f"Feiertagsarbeit: {holiday.name} (§9/§10 ArbZG)"
            else:
                abw = f"Feiertag: {holiday.name}"
            if is_night_wrk:
                abw += " | Nachtarbeit (§6 ArbZG)"
            sheet.cell(row=row, column=9).value = neutralize_spreadsheet_formula(abw)
            # col 10 (Bemerkung) bereits oben gesetzt – NICHT mit holiday.name überschreiben
            for col in range(1, EXPORT_LAST_COLUMN + 1):
                sheet.cell(row=row, column=col).fill = PatternFill(start_color="FFFFCC", end_color="FFFFCC", fill_type="solid")
        elif day_absences:
            # Release-Review 1.16.0: zentrale Soll-Quelle statt pauschal 0.
            target = absence_day_target(db, user, current_date, day_absences, set(holidays_by_date), special_day_config, wh_changes=wh_changes, worked_hours=net)
            absence_type_map = ABSENCE_TYPE_LABELS_DE
            # I-1: ALLE Absences des Tages anzeigen (Label in Spalte 9 verbinden,
            # Notizen in Spalte 10). DSGVO F-003: Krank ohne Health-Flag maskieren
            # (Label "Abwesenheit", Notiz unterdrückt — kann Diagnose enthalten).
            abw_parts = []
            note_parts = []
            for absence in day_absences:
                type_name, show_note = _absence_export_label(
                    absence, absence_type_map, reason_names, include_health_data)
                if show_note and absence.note:
                    note_parts.append(absence.note)
                abw_parts.append(f"{type_name} ({absence_hours_text(absence)})")
            sheet.cell(row=row, column=9).value = neutralize_spreadsheet_formula(" | ".join(abw_parts))  # custom-reason label = user text → neutralisieren
            if note_parts:
                sheet.cell(row=row, column=10).value = neutralize_spreadsheet_formula(
                    " | ".join(max_hours_remarks(day_entries) + note_parts))
        else:
            # Regulärer Arbeitstag
            target = daily_target
            if is_night_wrk:
                sheet.cell(row=row, column=9).value = "Nachtarbeit (§6 ArbZG)"

        sheet.cell(row=row, column=7).value = round(float(target), 2)  # #592: Soll minutengenau, Zelle 2 Stellen
        sheet.cell(row=row, column=7).number_format = '0.00'
        total_target += target

        # #497: „Differenz" ist eine Saldo-Aussage je Tag — sie zieht die
        # Ist-Gutschrift fuer Krank/Fortbildung mit (Soll bleibt dort stehen,
        # §3 EntgFG), sonst stand ein Kranktag als −Tagessoll in der Datei und
        # Σ Differenz widersprach dem „Saldo Monat" darunter. Dieselbe Quelle
        # wie get_monthly_actual (credit_day_weight: Wochenende/Feiertag 0,
        # Halbtags-Sondertag 0,5). „Netto (Std)" bleibt die angerechnete Zeit
        # der Zeiteintraege OHNE Gutschrift (bei #201-Fenster die gekappte Zeit,
        # nicht der Rohstempel); die nicht angerechnete Zeit steht in der
        # letzten Spalte (Spec 2026-10-08, 15.1).
        credit = (calculation_service.credited_absence_hours(
            day_absences, current_date, set(holidays_by_date), special_day_config,
            daily_target=raw_daily_target)
            if in_window else Decimal('0.00'))

        # Difference (F901: 0 an einem Tag, dessen Ist nicht zählt)
        diff = net + credit - target if ist_counted(current_date) else Decimal('0.00')
        # #592: Zellwert auf 2 Stellen (wie ODS ``_float_cell``), Farbe nach dem
        # angezeigten Wert — ein exaktes −0,000001 ist „0,00" und bleibt schwarz.
        diff_shown = round(float(diff), 2) + 0.0
        sheet.cell(row=row, column=8).value = diff_shown
        sheet.cell(row=row, column=8).number_format = '0.00'

        if diff_shown > 0:
            sheet.cell(row=row, column=8).font = Font(color="006400")
        elif diff_shown < 0:
            sheet.cell(row=row, column=8).font = Font(color="8B0000")

        row += 1

    # Summary section
    row += 1
    sheet.cell(row=row, column=1).value = "Zusammenfassung"
    sheet.cell(row=row, column=1).font = Font(bold=True, size=12)

    # #377 Baustein 2b (Finding 1, Whole-Branch-Review): für Fix-Modus-MA
    # (use_fixed_monthly_target) MUSS die Monats-Summary mit dem modus-
    # bewussten get_monthly_target/get_monthly_actual übereinstimmen — sonst
    # widerspricht sich das §16-Dokument selbst gegen "Überstunden kumuliert"
    # weiter unten (get_overtime_account, bereits modus-bewusst).
    #
    # Audit 2026-07-31 (Nachzug zu Fund K): der Fall galt NICHT nur im Fixmodus.
    # Der Nicht-Modus-Zweig summierte ``total_net`` = ausschliesslich erfasste
    # Zeiteintraege und liess die IST-GUTSCHRIFT fuer Krank/Fortbildung weg,
    # waehrend ``get_monthly_actual`` sie zaehlt (§3 EntgFG: SICK/TRAINING
    # reduzieren das Soll nicht, sie werden dem Ist gutgeschrieben). Ein Monat
    # mit einem Kranktag stand damit als Soll 176 / Ist 160 / Saldo −16 in der
    # Datei, waehrend "Ueberstunden kumuliert" DARUNTER im selben Blatt 0 zeigte
    # und die Anwendung 0 anzeigte. Verschaerft durch den 1.16.0-Fix der
    # SOLL-Seite: davor stand an einem Kranktag 0 gegen 0 (der Export setzte das
    # Soll pauschal auf 0) und hob sich zufaellig auf — seit das Soll korrekt
    # stehen bleibt, wird die fehlende Gutschrift als Minus sichtbar.
    #
    # Deshalb jetzt fuer JEDEN MA dieselbe Quelle wie die Anwendung, ohne Zweig.
    # Bewusst KEINE Nachbildung der Gutschrift auf der Export-Seite: die Regel
    # (``calculation_service.credit_day_weight`` — Wochenende/Feiertag 0,
    # Halbtags-Sondertag 0,5) lebt an genau einer Stelle, und ein vierter
    # Nachbau waere die naechste Divergenz. Der Soll-Zweig ist dabei
    # byte-identisch: ``total_target`` delegiert seit 1.16.0 per Tag ohnehin an
    # ``_day_soll_contribution``, dieselbe Quelle wie ``get_monthly_target``
    # (gepinnt in test_export_service.TestFixedModeMonthlySummary).
    #
    # Die Per-Tag-Spalte "Netto (Std)" (zwischen "Pause (Min)" und "Soll (Std)")
    # zeigt die angerechnete Zeit der Zeiteintraege OHNE Gutschrift — bei
    # Soll-Arbeitszeit-Fenster (#201) die gekappte Zeit, die Rohstempel stehen
    # nicht in der Datei. Die nicht angerechnete Zeit (Luecke zwischen den
    # Arbeitsbloecken + von der Huelle gekappte Anwesenheit) steht in der
    # letzten Spalte "Nicht angerechnet (Min)" (Spec 2026-10-08, 15.1;
    # Zeilenregel siehe day_credit_minutes). An einem Kranktag bleibt "Netto"
    # 0; woher die Gutschrift kommt, sagt Spalte "Abwesenheit"
    # ("Krank (8.0h)"). Die Tagesspalte
    # "Differenz" zieht die Gutschrift seit #497 mit (credited_absence_hours),
    # damit Σ Differenz = Saldo Monat. Die Summenzeile ist die verbindliche
    # Kennzahl.
    summary_target = calculation_service.get_monthly_target(db, user, year, month)
    summary_actual = calculation_service.get_monthly_actual(db, user, year, month)

    row += 1
    sheet.cell(row=row, column=1).value = "Soll-Stunden Monat:"
    sheet.cell(row=row, column=2).value = float(summary_target)
    sheet.cell(row=row, column=2).number_format = '0.00'
    sheet.cell(row=row, column=1).font = Font(bold=True)

    row += 1
    sheet.cell(row=row, column=1).value = "Ist-Stunden Monat:"
    sheet.cell(row=row, column=2).value = float(summary_actual)
    sheet.cell(row=row, column=2).number_format = '0.00'
    sheet.cell(row=row, column=1).font = Font(bold=True)

    row += 1
    monthly_balance = summary_actual - summary_target
    sheet.cell(row=row, column=1).value = "Saldo Monat:"
    sheet.cell(row=row, column=2).value = float(monthly_balance)
    sheet.cell(row=row, column=2).number_format = '0.00'
    sheet.cell(row=row, column=1).font = Font(bold=True)
    if monthly_balance > 0:
        sheet.cell(row=row, column=2).font = Font(bold=True, color="006400")
    elif monthly_balance < 0:
        sheet.cell(row=row, column=2).font = Font(bold=True, color="8B0000")

    # „Stunden auszahlen“: Zeile nur, wenn etwas ausgezahlt wurde — sie erklärt,
    # warum das Konto nicht um den Saldo steigt.
    paid_out = calculation_service.payout_hours(db, user, year, month)
    if paid_out:
        row += 1
        sheet.cell(row=row, column=1).value = "Ausgezahlte Stunden Monat:"
        sheet.cell(row=row, column=2).value = round(float(paid_out), 2)
        sheet.cell(row=row, column=2).number_format = '0.00'
        sheet.cell(row=row, column=1).font = Font(bold=True)

    row += 1
    overtime_account = calculation_service.get_overtime_account(db, user, year, month)
    sheet.cell(row=row, column=1).value = "Überstunden kumuliert:"
    sheet.cell(row=row, column=2).value = float(overtime_account)
    sheet.cell(row=row, column=2).number_format = '0.00'
    sheet.cell(row=row, column=1).font = Font(bold=True)
    if overtime_account > 0:
        sheet.cell(row=row, column=2).font = Font(bold=True, color="006400")
    elif overtime_account < 0:
        sheet.cell(row=row, column=2).font = Font(bold=True, color="8B0000")

    row += 1
    vacation_account = calculation_service.get_vacation_account(db, user, year, wh_changes=wh_changes)
    sheet.cell(row=row, column=1).value = "Urlaub genommen (Std):"
    sheet.cell(row=row, column=2).value = float(vacation_account['used_hours'])
    sheet.cell(row=row, column=2).number_format = '0.00'
    row = _write_vacation_before_start(sheet, row, vacation_account)

    row += 1
    sheet.cell(row=row, column=1).value = "Urlaub Rest (Std):"
    sheet.cell(row=row, column=2).value = float(vacation_account['remaining_hours'])
    sheet.cell(row=row, column=2).number_format = '0.00'

    row += 1
    sheet.cell(row=row, column=1).value = "Nachtarbeitstage (§6 ArbZG):"
    sheet.cell(row=row, column=2).value = night_work_count
    sheet.cell(row=row, column=1).font = Font(bold=True)

    row += 1
    sheet.cell(row=row, column=1).value = "Nicht angerechnet (Min) Monat:"
    sheet.cell(row=row, column=2).value = month_not_credited
    sheet.cell(row=row, column=1).font = Font(bold=True)

    # Adjust column widths
    sheet.column_dimensions['A'].width = 12
    sheet.column_dimensions['B'].width = 10
    sheet.column_dimensions['C'].width = 8
    sheet.column_dimensions['D'].width = 8
    sheet.column_dimensions['E'].width = 12
    sheet.column_dimensions['F'].width = 12
    sheet.column_dimensions['G'].width = 12
    sheet.column_dimensions['H'].width = 10
    sheet.column_dimensions['I'].width = 28
    sheet.column_dimensions['J'].width = 35
    sheet.column_dimensions['K'].width = 14
    sheet.column_dimensions['L'].width = 26
    sheet.column_dimensions['M'].width = 16
    sheet.column_dimensions['N'].width = 26  # A2-4
    sheet.column_dimensions['O'].width = 16
    sheet.column_dimensions['P'].width = 35


def generate_yearly_report(db: Session, year: int, include_health_data: bool = False, tenant_id=None, include_hidden: bool = False) -> BytesIO:
    """
    Generate Excel report for all employees for a given year.
    Creates:
    - Overview sheet with summary for all employees
    - One sheet per employee with monthly breakdown
    - Absences overview

    Args:
        db: Database session
        year: Year
        tenant_id: F-026 belt-and-suspenders explicit tenant filter (on top of RLS)

    Returns:
        BytesIO object containing Excel file
    """
    wb = Workbook()
    # Remove default sheet
    wb.remove(wb.active)

    # Get all active, non-hidden employees (F-026: explicit tenant filter on top of RLS)
    users = export_users(db, tenant_id, date(year, 1, 1), date(year, 12, 31),
                         include_hidden=include_hidden)  # A2-6

    # Create overview sheet
    _create_yearly_overview_sheet(wb, db, users, year, include_health_data)

    # Create absences overview sheet
    _create_absences_overview_sheet(wb, db, users, year, include_health_data)

    # Create employee detail sheets
    for user in users:
        _create_employee_yearly_sheet(wb, db, user, year, include_health_data)

    return save_workbook(wb)  # S2-7: Formelsperre über den Zelltyp


def _write_vacation_before_start(sheet, row: int, vacation_account: dict) -> int:
    """#627: Zeile „davon vor dem Start“ unter „Urlaub genommen“, nur mit Tagen.
    Gibt die zuletzt beschriebene Zeile zurück."""
    if not vacation_account["taken_before_days"]:
        return row
    sheet.cell(row=row + 1, column=1).value = "davon vor dem Start (Tage):"
    sheet.cell(row=row + 1, column=2).value = vacation_account["taken_before_days"]
    sheet.cell(row=row + 1, column=2).number_format = '0.0'
    return row + 1


def vacation_before_start_note(rows) -> Optional[str]:
    """#627: Hinweiszeile unter einer Personenliste; ``rows`` = (User, Tage)."""
    named = [
        f"{u.last_name}, {u.first_name} " + f"{days:.1f}".replace(".", ",") for u, days in rows if days
    ]
    if not named:
        return None
    return neutralize_spreadsheet_formula(
        "Urlaub vor dem Start von PraxisZeit (Tage, im Resturlaub abgezogen): " + "; ".join(named))


def _create_yearly_overview_sheet(wb: Workbook, db: Session, users: List[User], year: int, include_health_data: bool = False):
    """Create overview sheet with all employees."""
    sheet = wb.create_sheet(title="Jahresübersicht", index=0)

    # Title
    sheet.cell(row=1, column=1).value = f"Jahresübersicht {year}"
    sheet.cell(row=1, column=1).font = Font(bold=True, size=14)
    sheet.merge_cells('A1:L1')  # inkl. der angehängten Spalten

    # Headers
    headers = [
        "Name", "Wochenstunden", "Soll (Jahr)", "Ist (Jahr)",
        "Saldo (Jahr)", "Überstunden kum.",
        "Urlaub Budget", "Urlaub genommen", "Urlaub Rest",
        "Krankheitstage",
        # #415: ANGEHAENGT, nicht eingeschoben — bestehende Spaltenpositionen
        # (und damit Kundenauswertungen auf dieser Datei) bleiben unveraendert.
        "Stundenänderungen",
        # „Stunden auszahlen“: erklärt, warum das Konto nicht um den Saldo steigt.
        "Ausgezahlte Stunden",
    ]
    for col_num, header in enumerate(headers, 1):
        cell = sheet.cell(row=3, column=col_num)
        cell.value = header
        cell.font = Font(bold=True)
        cell.fill = PatternFill(start_color="CCE5FF", end_color="CCE5FF", fill_type="solid")
        cell.alignment = Alignment(horizontal="center", wrap_text=True)

    # Data rows
    before_start = []  # #627
    row = 4
    for user in users:
        # Calculate yearly totals
        yearly_target = Decimal('0')
        yearly_actual = Decimal('0')

        for month in range(1, 13):
            target = calculation_service.get_monthly_target(db, user, year, month)
            actual = calculation_service.get_monthly_actual(db, user, year, month)
            yearly_target += target
            yearly_actual += actual

        yearly_balance = yearly_actual - yearly_target
        overtime = calculation_service.get_overtime_account(db, user, year, 12)

        # Vacation account
        # #449: kein Preload hier — Übersichtsblatt iteriert über ALLE
        # Mitarbeitenden (kein Tages-, sondern ein Personen-Loop, andere
        # Größenordnung); außerhalb des Tickets, siehe Bericht.
        vacation_account = calculation_service.get_vacation_account(db, user, year)

        # Krankheitstage TAGEBASIERT (GLOSSAR-Tagesprinzip) — identisch zum
        # Abwesenheiten-Sheet; NICHT die frühere naive Σh÷Tagessoll-Methode
        # (falsch bei Tagesplan/Halbtagen/track_hours=False). F-026: tenant-Filter.
        sick_absences = db.query(Absence).filter(
            Absence.user_id == user.id,
            Absence.tenant_id == user.tenant_id,
            Absence.type == AbsenceType.SICK,
            date_in_year(Absence.date, year)
        ).all()
        sick_days = float(calculation_service.absence_days(db, user, sick_absences).quantize(Decimal('0.1')))

        # #415: Wochenstunden zum JAHRESBEGINN + die Änderungen als eigene
        # (angehängte) Spalte — die Jahres-Soll/Ist-Werte daneben rechnen
        # historisch, die Spalte muss dazu passen.
        wh_segments = calculation_service.weekly_hours_segments(
            db, user, date(year, 1, 1), date(year, 12, 31)
        )

        # Write data
        sheet.cell(row=row, column=1).value = neutralize_spreadsheet_formula(f"{user.last_name}, {user.first_name}")
        sheet.cell(row=row, column=2).value = round(float(wh_segments[0].weekly_hours if wh_segments else user.weekly_hours), 2)  # #592
        sheet.cell(row=row, column=11).value = format_weekly_hours_history(wh_segments) or None
        paid_out = calculation_service.payout_hours(db, user, year)
        sheet.cell(row=row, column=12).value = round(float(paid_out), 2) or None
        sheet.cell(row=row, column=12).number_format = '0.00'
        sheet.cell(row=row, column=3).value = float(yearly_target)
        sheet.cell(row=row, column=3).number_format = '0.00'
        sheet.cell(row=row, column=4).value = float(yearly_actual)
        sheet.cell(row=row, column=4).number_format = '0.00'
        sheet.cell(row=row, column=5).value = float(yearly_balance)
        sheet.cell(row=row, column=5).number_format = '0.00'

        # Color code balance
        if yearly_balance > 0:
            sheet.cell(row=row, column=5).font = Font(color="006400")
        elif yearly_balance < 0:
            sheet.cell(row=row, column=5).font = Font(color="8B0000")

        sheet.cell(row=row, column=6).value = float(overtime)
        sheet.cell(row=row, column=6).number_format = '0.00'

        if overtime > 0:
            sheet.cell(row=row, column=6).font = Font(color="006400")
        elif overtime < 0:
            sheet.cell(row=row, column=6).font = Font(color="8B0000")

        sheet.cell(row=row, column=7).value = vacation_account['budget_days']
        sheet.cell(row=row, column=8).value = float(vacation_account['used_days'])
        sheet.cell(row=row, column=8).number_format = '0.0'
        sheet.cell(row=row, column=9).value = float(vacation_account['remaining_days'])
        sheet.cell(row=row, column=9).number_format = '0.0'
        before_start.append((user, vacation_account['taken_before_days']))
        if include_health_data:
            sheet.cell(row=row, column=10).value = sick_days
            sheet.cell(row=row, column=10).number_format = '0.0'
        else:
            sheet.cell(row=row, column=10).value = "–"

        row += 1

    note = vacation_before_start_note(before_start)
    if note:  # „Urlaub genommen“ enthält diese Tage
        sheet.cell(row=row + 1, column=1).value = note
        sheet.cell(row=row + 1, column=1).font = Font(size=9, italic=True)

    if not include_health_data:
        # Mark the column header to indicate data is protected
        sheet.cell(row=3, column=10).value = "Krankheitstage (geschützt)"

    # Adjust column widths (#415: Spalte 11 = Stundenänderungen, breiter Freitext)
    for col in range(1, 11):
        sheet.column_dimensions[get_column_letter(col)].width = 14
    # #431: ein Tagesplan-Satz („ab 15.03.2026: Mo 8,0 / Di 5,0 / Mi 4,0 =
    # 17,0 h/Woche") ist rund 53 Zeichen lang und passte in die auf den
    # #415-Satz zugeschnittenen 34 nicht mehr. Nur die Breite, keine neue
    # oder verschobene Spalte.
    sheet.column_dimensions[get_column_letter(11)].width = 54


def _create_absences_overview_sheet(wb: Workbook, db: Session, users: List[User], year: int, include_health_data: bool = False):
    """Create absences overview sheet."""
    sheet = wb.create_sheet(title="Abwesenheiten")

    # Title
    sheet.cell(row=1, column=1).value = f"Abwesenheiten {year}"
    sheet.cell(row=1, column=1).font = Font(bold=True, size=14)
    sheet.merge_cells('A1:H1')

    # Headers
    headers = ["Name", "Urlaub (Tage)", "Krank (Tage)", "Fortbildung (Tage)", "ÜStd.-Ausgleich (Tage)", "Sonstiges (Tage)", "Bez. Freistellung (Tage)", "Gesamt (Tage)"]
    for col_num, header in enumerate(headers, 1):
        cell = sheet.cell(row=3, column=col_num)
        cell.value = header
        cell.font = Font(bold=True)
        cell.fill = PatternFill(start_color="CCE5FF", end_color="CCE5FF", fill_type="solid")
        cell.alignment = Alignment(horizontal="center", wrap_text=True)

    # Data rows
    row = 4
    for user in users:
        # Tagesprinzip (§3 BUrlG, #156/#205): die TAGE tagebasiert zählen — exakt
        # wie die Live-Reports (reports.py) und get_vacation_account, NICHT als
        # Σ(Absence.hours) ÷ ⌀-Tagessoll. Die naive Stundenrechnung driftet bei
        # ungleichmäßigem Tagesplan / Halbtagen und liefert für track_hours=False
        # 0 Tage trotz gebuchten Urlaubs.
        def _days(atype, _user=user):
            absences = db.query(Absence).filter(
                Absence.user_id == _user.id,
                Absence.tenant_id == _user.tenant_id,  # F-026
                Absence.type == atype,
                date_in_year(Absence.date, year),
            ).all()
            return float(calculation_service.absence_days(db, _user, absences).quantize(Decimal('0.1')))

        # VACATION über get_vacation_account → schließt die #146 free+counts_as_
        # vacation-Sondertage (24./31.12.) ein, konsistent mit der Urlaubs-Rechnung.
        vacation_days = round(float(calculation_service.get_vacation_account(db, user, year)["booked_days"]), 1)
        sick_days = _days(AbsenceType.SICK)
        training_days = _days(AbsenceType.TRAINING)
        overtime_comp_days = _days(AbsenceType.OVERTIME)
        other_days = _days(AbsenceType.OTHER)
        paid_leave_days = _days(AbsenceType.PAID_LEAVE)

        total_days = vacation_days + (sick_days if include_health_data else 0) + training_days + overtime_comp_days + other_days + paid_leave_days

        # Write data
        sheet.cell(row=row, column=1).value = neutralize_spreadsheet_formula(f"{user.last_name}, {user.first_name}")
        sheet.cell(row=row, column=2).value = vacation_days
        sheet.cell(row=row, column=2).number_format = '0.0'
        if include_health_data:
            sheet.cell(row=row, column=3).value = sick_days
            sheet.cell(row=row, column=3).number_format = '0.0'
        else:
            sheet.cell(row=row, column=3).value = "–"
        sheet.cell(row=row, column=4).value = training_days
        sheet.cell(row=row, column=4).number_format = '0.0'
        sheet.cell(row=row, column=5).value = overtime_comp_days
        sheet.cell(row=row, column=5).number_format = '0.0'
        sheet.cell(row=row, column=6).value = other_days
        sheet.cell(row=row, column=6).number_format = '0.0'
        sheet.cell(row=row, column=7).value = paid_leave_days
        sheet.cell(row=row, column=7).number_format = '0.0'
        sheet.cell(row=row, column=8).value = total_days
        sheet.cell(row=row, column=8).number_format = '0.0'
        sheet.cell(row=row, column=8).font = Font(bold=True)

        row += 1

    if not include_health_data:
        sheet.cell(row=3, column=3).value = "Krank (Tage) (geschützt)"

    # Adjust column widths
    for col in range(1, 9):
        sheet.column_dimensions[get_column_letter(col)].width = 16


def _create_employee_yearly_sheet(wb: Workbook, db: Session, user: User, year: int, include_health_data: bool = False):
    """
    Create detailed yearly sheet for a single employee with all days.
    Similar to monthly report but for the entire year.
    """
    sheet = wb.create_sheet(title=safe_sheet_title(user.last_name[:20], wb.sheetnames))
    reason_names = _load_reason_names(db, user.tenant_id)  # #312

    # #449: EIN Preload je Mitarbeitendem statt einer WorkingHoursChange-Query
    # pro Tag (365× get_schedule_for_date im Jahresblatt, plus die #415-
    # Kopfzeile unten). F-026: tenant-gefiltert.
    wh_changes = calculation_service.user_wh_changes(db, user)
    # F901: Tag ohne Stundenzählung einer Person, die sonst Stunden zählt →
    # „Differenz" 0 (dieselbe Regel wie get_monthly_actual); Netto bleibt sichtbar.
    ist_counted = calculation_service.ist_counted_predicate(db, user, wh_changes)

    # Title
    sheet.cell(row=1, column=1).value = neutralize_spreadsheet_formula(f"{user.first_name} {user.last_name} - Jahresreport {year}")
    sheet.cell(row=1, column=1).font = Font(bold=True, size=14)
    sheet.merge_cells(f'A1:{EXPORT_LAST_COLUMN_LETTER}1')  # #498, Spec 2026-10-08, A2-4: inkl. der angehängten Spalten 11–16

    # Row 2: ArbZG-relevante Mitarbeiter-Flags (§16 ArbZG Aufzeichnungspflicht)
    sheet.cell(row=2, column=1).value = "§18 ArbZG-befreit:"
    sheet.cell(row=2, column=1).font = Font(bold=True)
    sheet.cell(row=2, column=2).value = "Ja" if user.exempt_from_arbzg else "Nein"
    sheet.cell(row=2, column=4).value = "Nachtarbeitnehmer (§6 Abs. 2 ArbZG):"
    sheet.cell(row=2, column=4).font = Font(bold=True)
    sheet.cell(row=2, column=5).value = night_worker_export_value(user, include_health_data)  # A2-11

    # #415: Wochenstunden zum Jahresbeginn + Änderungen im Jahr
    _wh_segments = calculation_service.weekly_hours_segments(
        db, user, date(year, 1, 1), date(year, 12, 31), wh_changes=wh_changes
    )
    sheet.cell(row=2, column=7).value = "Wochenstunden:"
    sheet.cell(row=2, column=7).font = Font(bold=True)
    sheet.cell(row=2, column=8).value = round(float(_wh_segments[0].weekly_hours if _wh_segments else user.weekly_hours), 2)  # #592
    _wh_history = format_weekly_hours_history(_wh_segments)
    if _wh_history:
        sheet.cell(row=2, column=9).value = _wh_history

    # Row 3: Column headers
    # #498: Spalten 11/12 ANGEHÄNGT, nie eingeschoben — Kundenauswertungen lesen
    # die Spalten 1–10 positionsweise. Spec 2026-10-08, 15.1: Spalte 13 ebenso.
    headers = ["Datum", "Wochentag", "Von", "Bis", "Pause (Min)", "Netto (Std)", "Soll (Std)", "Differenz", "Abwesenheit", "Bemerkung",
               "Unterbrechung (Min)", "Zeiteinträge", NOT_CREDITED_HEADER,
               # A2-4: tatsächliche Stempel + § 4-Ausnahme, angehängt (Spalten 14–16).
               STAMPED_HEADER, PRESENCE_HEADER, BREAK_WAIVER_HEADER]
    for col_num, header in enumerate(headers, 1):
        cell = sheet.cell(row=3, column=col_num)
        cell.value = header
        cell.font = Font(bold=True)
        cell.fill = PatternFill(start_color="CCE5FF", end_color="CCE5FF", fill_type="solid")
        cell.alignment = Alignment(horizontal="center")

    # Get all time entries for the year (list-based: multiple entries per day)
    # F-026: explicit tenant filter (belt-and-suspenders on top of RLS)
    time_entries = db.query(TimeEntry).filter(
        TimeEntry.user_id == user.id,
        TimeEntry.tenant_id == user.tenant_id,
        date_in_year(TimeEntry.date, year)
    ).order_by(TimeEntry.start_time).all()
    entries_by_date = _group_by_date(time_entries)  # #219: shared

    # Get all absences for the year.
    # I-1: pro Tag eine LISTE (mehrere Absences je Tag möglich, s. _create_employee_sheet).
    # F-026: explicit tenant filter (belt-and-suspenders on top of RLS)
    absences = db.query(Absence).filter(
        Absence.user_id == user.id,
        Absence.tenant_id == user.tenant_id,
        date_in_year(Absence.date, year)
    ).all()
    absences_by_date = _group_by_date(absences)  # #219: shared

    # Get public holidays for the year (tenant-scoped; see generate_monthly_report).
    holidays = db.query(PublicHoliday).filter(
        PublicHoliday.tenant_id == user.tenant_id,
        PublicHoliday.year == year,
    ).all()
    holidays_by_date = {holiday.date: holiday for holiday in holidays}

    # #146: configurable 24./31.12. handling (see _create_employee_sheet). N-1.
    special_day_config = special_days_service.get_special_day_config(db, user.tenant_id, year)

    # German weekday names
    weekday_names = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]

    row = 4
    # Audit 2026-07-31: speisen die Jahres-Summenzeilen NICHT mehr (siehe unten)
    # — Summe der PER-TAG-Zeilen, nicht wieder anschliessen.
    total_net = Decimal('0.00')
    total_target = Decimal('0.00')
    night_work_count = 0
    year_not_credited = 0  # Spec 15.1: Summenzeile
    current_month = 0

    # Iterate through all days of the year
    start_date = date(year, 1, 1)
    end_date = date(year, 12, 31)
    current_date = start_date

    while current_date <= end_date:
        # Add month separator
        if current_date.month != current_month:
            if current_month > 0:
                row += 1  # Empty row between months

            current_month = current_date.month
            month_names = [
                "Januar", "Februar", "März", "April", "Mai", "Juni",
                "Juli", "August", "September", "Oktober", "November", "Dezember"
            ]

            sheet.cell(row=row, column=1).value = month_names[current_month - 1]
            sheet.cell(row=row, column=1).font = Font(bold=True, size=12)
            sheet.cell(row=row, column=1).fill = PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")
            sheet.merge_cells(f'A{row}:{EXPORT_LAST_COLUMN_LETTER}{row}')  # inkl. Spalten 13–16 (Spec 2026-10-08, A2-4)
            row += 1

        weekday = current_date.weekday()
        weekday_name = weekday_names[weekday]
        is_sunday = weekday == 6

        is_weekend = weekday >= 5
        is_holiday = current_date in holidays_by_date
        day_absences = absences_by_date.get(current_date, [])  # I-1: alle Absences des Tages

        sheet.cell(row=row, column=1).value = current_date
        sheet.cell(row=row, column=1).number_format = 'DD.MM.YYYY'
        sheet.cell(row=row, column=2).value = weekday_name

        day_entries = entries_by_date.get(current_date, [])
        # F2 (1.18.0): Tage außerhalb des Beschäftigungsfensters (vor
        # first_work_day / nach last_work_day) tragen weder Soll noch Ist —
        # get_daily_target_for_date kennt das Fenster NICHT und lieferte hier das
        # volle Tagessoll, während "Überstunden kumuliert" (get_overtime_account)
        # im selben Blatt und die Jahresübersicht im selben Workbook bereits
        # gefenstert rechnen (#193/#195). Die Stempel (Von/Bis) bleiben sichtbar,
        # zählen aber 0 — Detailzeilen und Summenzeile sind damit beide gefenstert.
        in_window = calculation_service._within_employment_window(user, current_date)

        # Night work check (§6 / §2 Abs. 4 ArbZG)
        is_night_wrk = any(
            e.end_time is not None and is_night_work(e.start_time, e.end_time)
            for e in day_entries
        )
        if is_night_wrk:
            night_work_count += 1

        if day_entries:
            first_start = day_entries[0].start_time
            # spätestes Ende des Tages, nicht der zuletzt START-ende Eintrag — bei
            # überlappenden Mehrfach-Einträgen (A 08–17, B 12–14) war "Bis" sonst
            # 14:00 statt 17:00 (Review 2026-06-23, §16-Korrektheit).
            last_end = max((e.end_time for e in day_entries if e.end_time), default=None)
            total_break = sum(e.break_minutes or 0 for e in day_entries)
            total_day_net = sum(e.net_hours for e in day_entries)
            if not in_window:
                total_day_net = Decimal('0.00')  # F2: Von/Bis sichtbar, Ist 0
            sheet.cell(row=row, column=3).value = first_start.strftime('%H:%M')
            sheet.cell(row=row, column=4).value = last_end.strftime('%H:%M') if last_end else 'offen'
            sheet.cell(row=row, column=5).value = total_break
            sheet.cell(row=row, column=6).value = round(float(total_day_net), 2)  # #592: Zelle 2 Stellen wie ODS
            sheet.cell(row=row, column=6).number_format = '0.00'
            # #498: geteilter Dienst — Von/Bis bleiben der Rahmen des Tages
            # (kompatibel), die Bloecke und die Unterbrechung dazwischen stehen
            # in den angehaengten Spalten 11/12.
            _blocks, _gap = day_work_blocks(day_entries)
            sheet.cell(row=row, column=11).value = _gap
            if _blocks:
                sheet.cell(row=row, column=12).value = _blocks
            # Spec 15.1: Spalte 13 — Lücke + Hülle (P19), angehängt.
            _credit = day_credit_minutes(day_entries)
            sheet.cell(row=row, column=13).value = _credit.not_credited
            year_not_credited += _credit.not_credited
            # A2-4: Spalten 14–16 — Rohstempel, Anwesenheit (> 10 h rot), § 4-Ausnahme.
            _write_stamp_columns(sheet, row, day_stamps(day_entries))
            # Bemerkung (col 10): Begründung für mehr als 10 h, §10-Ausnahmegrund, entry.note
            bemerkung_parts = max_hours_remarks(day_entries)
            for e in day_entries:
                if e.sunday_exception_reason and (is_sunday or is_holiday):
                    bemerkung_parts.append(f"§10-Ausnahmegrund: {e.sunday_exception_reason}")
                if e.note:
                    bemerkung_parts.append(e.note)
            if bemerkung_parts:
                sheet.cell(row=row, column=10).value = neutralize_spreadsheet_formula(" | ".join(bemerkung_parts))
            net = total_day_net
            total_net += net
        else:
            net = Decimal('0.00')
            sheet.cell(row=row, column=6).value = 0.00
            sheet.cell(row=row, column=6).number_format = '0.00'

        schedule = calculation_service.get_schedule_for_date(db, user, current_date, wh_changes=wh_changes)
        daily_target = calculation_service.get_daily_target_for_date(user, current_date, schedule)
        raw_daily_target = daily_target  # unweighted snapshot target (credit weight)
        daily_target = special_days_service.special_day_target(current_date, raw_daily_target, special_day_config)

        # Target hours + Abwesenheit (col 9) – korrekte Labels für §9/§10/§6
        if not in_window:
            target = Decimal('0.00')  # F2: kein Soll außerhalb der Beschäftigung
            sheet.cell(row=row, column=9).value = "Außerhalb des Beschäftigungszeitraums"
        elif is_weekend:
            target = Decimal('0.00')
            if is_sunday and day_entries:
                abw = "Sonntagsarbeit (§9/§10 ArbZG)"
            elif is_sunday:
                abw = "Sonntag"
            else:
                abw = "Samstag"
            if is_night_wrk:
                abw += " | Nachtarbeit (§6 ArbZG)"
            sheet.cell(row=row, column=9).value = neutralize_spreadsheet_formula(abw)
            for col in range(1, EXPORT_LAST_COLUMN + 1):
                sheet.cell(row=row, column=col).fill = PatternFill(start_color="E8E8E8", end_color="E8E8E8", fill_type="solid")
        elif is_holiday:
            target = Decimal('0.00')
            holiday = holidays_by_date[current_date]
            if day_entries:
                abw = f"Feiertagsarbeit: {holiday.name} (§9/§10 ArbZG)"
            else:
                abw = f"Feiertag: {holiday.name}"
            if is_night_wrk:
                abw += " | Nachtarbeit (§6 ArbZG)"
            sheet.cell(row=row, column=9).value = neutralize_spreadsheet_formula(abw)
            for col in range(1, EXPORT_LAST_COLUMN + 1):
                sheet.cell(row=row, column=col).fill = PatternFill(start_color="FFFFCC", end_color="FFFFCC", fill_type="solid")
        elif day_absences:
            # Release-Review 1.16.0: zentrale Soll-Quelle statt pauschal 0.
            target = absence_day_target(db, user, current_date, day_absences, set(holidays_by_date), special_day_config, wh_changes=wh_changes, worked_hours=net)
            absence_type_map = ABSENCE_TYPE_LABELS_DE
            # I-1: ALLE Absences des Tages anzeigen; DSGVO F-003: Krank ohne
            # Health-Flag maskieren (Label "Abwesenheit", Notiz unterdrückt).
            abw_parts = []
            note_parts = []
            for absence in day_absences:
                type_name, show_note = _absence_export_label(
                    absence, absence_type_map, reason_names, include_health_data)
                if show_note and absence.note:
                    note_parts.append(absence.note)
                abw_parts.append(f"{type_name} ({absence_hours_text(absence)})")
            sheet.cell(row=row, column=9).value = neutralize_spreadsheet_formula(" | ".join(abw_parts))  # custom-reason label = user text → neutralisieren
            if note_parts:
                sheet.cell(row=row, column=10).value = neutralize_spreadsheet_formula(
                    " | ".join(max_hours_remarks(day_entries) + note_parts))
        else:
            target = daily_target
            if is_night_wrk:
                sheet.cell(row=row, column=9).value = "Nachtarbeit (§6 ArbZG)"

        sheet.cell(row=row, column=7).value = round(float(target), 2)  # #592: Soll minutengenau, Zelle 2 Stellen
        sheet.cell(row=row, column=7).number_format = '0.00'
        total_target += target

        # #497: „Differenz" ist eine Saldo-Aussage je Tag — sie zieht die
        # Ist-Gutschrift fuer Krank/Fortbildung mit (Soll bleibt dort stehen,
        # §3 EntgFG), sonst stand ein Kranktag als −Tagessoll in der Datei und
        # Σ Differenz widersprach dem „Saldo Jahr" darunter. Dieselbe Quelle
        # wie get_monthly_actual (credit_day_weight: Wochenende/Feiertag 0,
        # Halbtags-Sondertag 0,5). „Netto (Std)" bleibt die angerechnete Zeit
        # der Zeiteintraege OHNE Gutschrift (bei #201-Fenster die gekappte Zeit,
        # nicht der Rohstempel); die nicht angerechnete Zeit steht in der
        # letzten Spalte (Spec 2026-10-08, 15.1).
        credit = (calculation_service.credited_absence_hours(
            day_absences, current_date, set(holidays_by_date), special_day_config,
            daily_target=raw_daily_target)
            if in_window else Decimal('0.00'))

        diff = net + credit - target if ist_counted(current_date) else Decimal('0.00')  # F901
        # #592: Zellwert auf 2 Stellen (wie ODS ``_float_cell``), Farbe nach dem
        # angezeigten Wert — ein exaktes −0,000001 ist „0,00" und bleibt schwarz.
        diff_shown = round(float(diff), 2) + 0.0
        sheet.cell(row=row, column=8).value = diff_shown
        sheet.cell(row=row, column=8).number_format = '0.00'

        if diff_shown > 0:
            sheet.cell(row=row, column=8).font = Font(color="006400")
        elif diff_shown < 0:
            sheet.cell(row=row, column=8).font = Font(color="8B0000")

        row += 1
        current_date += timedelta(days=1)

    # Summary section
    row += 2
    sheet.cell(row=row, column=1).value = "Jahressumme"
    sheet.cell(row=row, column=1).font = Font(bold=True, size=12)

    # #377 Baustein 2b (Follow-up zu Finding 1, Whole-Branch-Review): für
    # Fix-Modus-MA (use_fixed_monthly_target) MUSS die Jahres-Summary mit dem
    # modus-bewussten Σ get_monthly_target/get_monthly_actual übereinstimmen —
    # exakt derselbe Fix wie im Monatsexport (2ae1c6e0), sonst widerspricht
    # sich das §16-Jahresdokument selbst gegen die bereits modus-bewusste
    # Jahresübersicht (_create_yearly_overview_sheet) und "Überstunden
    # kumuliert" darunter (get_overtime_account, bereits modus-bewusst).
    #
    # Audit 2026-07-31 (Nachzug zu Fund K): wie im Monatsblatt galt der Fall
    # NICHT nur im Fixmodus — ``total_net`` liess die Ist-Gutschrift fuer
    # Krank/Fortbildung weg. Hier fiel das doppelt auf: die Jahresuebersicht im
    # SELBEN Workbook delegiert laengst an Σ get_monthly_actual, das
    # Mitarbeiterblatt daneben nicht → ein Kranktag ohne Zeiteintraege ergab
    # "Ist (Jahr) = 8" in der Uebersicht und "Ist-Stunden Jahr: 0" im Detail.
    # Begruendung + bewusste Grenzen siehe _create_employee_sheet.
    summary_target = sum(
        (calculation_service.get_monthly_target(db, user, year, m) for m in range(1, 13)),
        start=Decimal('0'),
    )
    summary_actual = sum(
        (calculation_service.get_monthly_actual(db, user, year, m) for m in range(1, 13)),
        start=Decimal('0'),
    )

    row += 1
    sheet.cell(row=row, column=1).value = "Soll-Stunden Jahr:"
    sheet.cell(row=row, column=2).value = float(summary_target)
    sheet.cell(row=row, column=2).number_format = '0.00'
    sheet.cell(row=row, column=1).font = Font(bold=True)

    row += 1
    sheet.cell(row=row, column=1).value = "Ist-Stunden Jahr:"
    sheet.cell(row=row, column=2).value = float(summary_actual)
    sheet.cell(row=row, column=2).number_format = '0.00'
    sheet.cell(row=row, column=1).font = Font(bold=True)

    row += 1
    yearly_balance = summary_actual - summary_target
    sheet.cell(row=row, column=1).value = "Saldo Jahr:"
    sheet.cell(row=row, column=2).value = float(yearly_balance)
    sheet.cell(row=row, column=2).number_format = '0.00'
    sheet.cell(row=row, column=1).font = Font(bold=True)
    if yearly_balance > 0:
        sheet.cell(row=row, column=2).font = Font(bold=True, color="006400")
    elif yearly_balance < 0:
        sheet.cell(row=row, column=2).font = Font(bold=True, color="8B0000")

    # „Stunden auszahlen“: Zeile nur, wenn etwas ausgezahlt wurde — sie erklärt,
    # warum das Konto nicht um den Saldo steigt.
    paid_out = calculation_service.payout_hours(db, user, year)
    if paid_out:
        row += 1
        sheet.cell(row=row, column=1).value = "Ausgezahlte Stunden Jahr:"
        sheet.cell(row=row, column=2).value = round(float(paid_out), 2)
        sheet.cell(row=row, column=2).number_format = '0.00'
        sheet.cell(row=row, column=1).font = Font(bold=True)

    row += 1
    overtime_account = calculation_service.get_overtime_account(db, user, year, 12)
    sheet.cell(row=row, column=1).value = "Überstunden kumuliert:"
    sheet.cell(row=row, column=2).value = float(overtime_account)
    sheet.cell(row=row, column=2).number_format = '0.00'
    sheet.cell(row=row, column=1).font = Font(bold=True)
    if overtime_account > 0:
        sheet.cell(row=row, column=2).font = Font(bold=True, color="006400")
    elif overtime_account < 0:
        sheet.cell(row=row, column=2).font = Font(bold=True, color="8B0000")

    row += 1
    vacation_account = calculation_service.get_vacation_account(db, user, year, wh_changes=wh_changes)
    sheet.cell(row=row, column=1).value = "Urlaub genommen (Tage):"
    sheet.cell(row=row, column=2).value = float(vacation_account['used_days'])
    sheet.cell(row=row, column=2).number_format = '0.0'
    row = _write_vacation_before_start(sheet, row, vacation_account)

    row += 1
    sheet.cell(row=row, column=1).value = "Urlaub Rest (Tage):"
    sheet.cell(row=row, column=2).value = float(vacation_account['remaining_days'])
    sheet.cell(row=row, column=2).number_format = '0.0'

    row += 1
    sheet.cell(row=row, column=1).value = "Nachtarbeitstage (§6 ArbZG):"
    sheet.cell(row=row, column=2).value = night_work_count
    sheet.cell(row=row, column=1).font = Font(bold=True)

    row += 1
    sheet.cell(row=row, column=1).value = "Nicht angerechnet (Min) Jahr:"
    sheet.cell(row=row, column=2).value = year_not_credited
    sheet.cell(row=row, column=1).font = Font(bold=True)

    # Adjust column widths
    sheet.column_dimensions['A'].width = 12
    sheet.column_dimensions['B'].width = 10
    sheet.column_dimensions['C'].width = 8
    sheet.column_dimensions['D'].width = 8
    sheet.column_dimensions['E'].width = 12
    sheet.column_dimensions['F'].width = 12
    sheet.column_dimensions['G'].width = 12
    sheet.column_dimensions['H'].width = 10
    sheet.column_dimensions['I'].width = 28
    sheet.column_dimensions['J'].width = 35
    sheet.column_dimensions['K'].width = 14
    sheet.column_dimensions['L'].width = 26
    sheet.column_dimensions['M'].width = 16
    sheet.column_dimensions['N'].width = 26  # A2-4
    sheet.column_dimensions['O'].width = 16
    sheet.column_dimensions['P'].width = 35


def generate_yearly_report_classic(db: Session, year: int, include_health_data: bool = False, tenant_id=None, include_hidden: bool = False) -> BytesIO:
    """
    Generate classic yearly report (compact format with months as columns).
    Creates one sheet per employee.

    Args:
        db: Database session
        year: Year
        tenant_id: F-026 belt-and-suspenders explicit tenant filter (on top of RLS)

    Returns:
        BytesIO object containing Excel file
    """
    wb = Workbook()
    # Remove default sheet
    wb.remove(wb.active)

    # Get all active, non-hidden employees (F-026: explicit tenant filter on top of RLS)
    users = export_users(db, tenant_id, date(year, 1, 1), date(year, 12, 31),
                         include_hidden=include_hidden)  # A2-6

    for user in users:
        _create_employee_classic_sheet(wb, db, user, year, include_health_data)

    return save_workbook(wb)  # S2-7: Formelsperre über den Zelltyp


def _create_employee_classic_sheet(wb: Workbook, db: Session, user: User, year: int, include_health_data: bool = False):
    """
    Create classic yearly overview sheet for one employee.
    Format: Months as columns, compact overview with running balances.

    Zeilen 7–12 kommen aus ``calculation_service.classic_month_figures``: das
    Schema „Soll − Krank − Urlaub“ bleibt, der StundenSaldo ist für jede Person
    der Saldo des Monatsberichts (auch bei Fortbildung, Freistellung, festem
    Monats-Soll und ohne Stundenzählung).
    """
    sheet = wb.create_sheet(title=safe_sheet_title(user.last_name, wb.sheetnames))

    # Styles
    header_font = Font(bold=True, size=11)
    bold_font = Font(bold=True, size=10)
    normal_font = Font(size=10)
    center_align = Alignment(horizontal='center', vertical='center')
    right_align = Alignment(horizontal='right', vertical='center')

    # Month names
    month_names = ['Januar', 'Februar', 'März', 'April', 'Mai', 'Juni',
                   'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember']

    # Row 1: Practice header (DSGVO F-016: use configurable env vars)
    # #495: der Praxisname kommt — wie auf Aushang und AVV — aus
    # practice_display_name: on-prem ist das unverändert PRACTICE_NAME, in SaaS
    # der Signup-Name des Mandanten statt der Betreiber-Einstellung. Dort ist
    # er Nutzereingabe, deshalb neutralize_spreadsheet_formula. Die Abfrage
    # filtert auf die Mandanten-Zeile des Mitarbeiters (F-026: die Tenant-PK
    # IST die Mandanten-ID).
    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
    practice_name = practice_name_service.practice_display_name(tenant) or settings.PRACTICE_NAME
    sheet.cell(row=1, column=1).value = neutralize_spreadsheet_formula(practice_name)
    sheet.cell(row=1, column=1).font = header_font
    # Anschrift (B1): dieselbe Regel über practice_display_address — direkt
    # gelesen war PRACTICE_ADDRESS in SaaS die Anschrift des Betreibers, gedruckt
    # unter dem Namen jeder Praxis. Dort Abrechnungsanschrift des Mandanten
    # (Nutzereingabe, daher neutralisiert), ohne sie bleibt die Zelle leer.
    practice_address = practice_name_service.practice_display_address(tenant)
    if practice_address:
        sheet.cell(row=1, column=2).value = neutralize_spreadsheet_formula(practice_address)

    # Row 2: Employee name
    sheet.cell(row=2, column=1).value = "Mitarbeiterin"
    sheet.cell(row=2, column=1).font = bold_font
    sheet.cell(row=2, column=2).value = neutralize_spreadsheet_formula(f"{user.first_name} {user.last_name}")

    # Row 3: Year title + ArbZG-Flags
    sheet.cell(row=3, column=1).value = "Jahresarbeitszeiten"
    sheet.cell(row=3, column=1).font = bold_font
    sheet.cell(row=3, column=2).value = year
    sheet.cell(row=3, column=15).value = "§18 ArbZG-befreit:"
    sheet.cell(row=3, column=15).font = bold_font
    sheet.cell(row=3, column=16).value = "Ja" if user.exempt_from_arbzg else "Nein"
    # DSGVO F-006: protect health-adjacent is_night_worker
    sheet.cell(row=2, column=15).value = "Nachtarbeitnehmer (§6 Abs. 2):"
    sheet.cell(row=2, column=15).font = bold_font
    sheet.cell(row=2, column=16).value = night_worker_export_value(user, include_health_data)  # A2-11

    # Row 4: Month headers (columns 3-14 for Jan-Dec)
    sheet.cell(row=4, column=2).value = "Übertrag"
    sheet.cell(row=4, column=2).font = bold_font
    sheet.cell(row=4, column=2).alignment = center_align
    for i, month_name in enumerate(month_names, start=3):
        sheet.cell(row=4, column=i).value = month_name
        sheet.cell(row=4, column=i).font = bold_font
        sheet.cell(row=4, column=i).alignment = center_align

    # Row 5: Previous year carry-over
    sheet.cell(row=5, column=2).value = "Vorjahr"
    sheet.cell(row=5, column=2).font = normal_font

    # Übertrag des Jahres, wenn es einen gibt — mit ihm beginnt auch die Kontozeile
    # (Zeile 14) im Januar. Neu gerechnet widerspräche ihr nach einer Änderung im
    # abgeschlossenen Vorjahr oder bei einem Übertrag von Hand.
    carryover = db.query(YearCarryover).filter(
        YearCarryover.tenant_id == user.tenant_id,  # F-026
        YearCarryover.user_id == user.id,
        YearCarryover.year == year,
    ).first()
    prev_year_overtime = calculation_service.get_overtime_account(db, user, year - 1, 12)
    if carryover is not None and calculation_service.tracks_hours_in_range(
            db, user, date(year, 1, 1), date(year, 12, 31)):
        prev_year_overtime = carryover.overtime_hours
    sheet.cell(row=5, column=3).value = float(prev_year_overtime)
    sheet.cell(row=5, column=3).number_format = '0.0'

    # Row labels
    sheet.cell(row=6, column=1).value = "Zahl Arbeitstage im Monat"
    sheet.cell(row=7, column=1).value = "Sollstunden im Monat"
    sheet.cell(row=8, column=1).value = "minus Krank  Std."
    sheet.cell(row=9, column=1).value = "minus Urlaub  Std."
    sheet.cell(row=10, column=1).value = "aktuelle Sollstundenzahl"
    sheet.cell(row=11, column=1).value = "erbrachte Stunden + Gutschrift"
    sheet.cell(row=12, column=1).value = "StundenSaldo"
    sheet.cell(row=13, column=1).value = "Jan.- Monatsende"
    sheet.cell(row=14, column=1).value = "Überstunden / Minusstunden"
    sheet.cell(row=15, column=1).value = "Resturlaub + Urlaub in Std."
    sheet.cell(row=16, column=1).value = "Nachtarbeitstage (§6 ArbZG)"

    for row in range(6, 17):
        sheet.cell(row=row, column=1).font = normal_font

    # Was in den Zeilen 7, 8/9 und 11 steckt. Der Text hängt nur vom Haken
    # „Gesundheitsdaten“ ab, nie von der Person (Art. 9: Krank nicht ableitbar).
    credited = "Fortbildung" if include_health_data else "Fortbildung und Krankheit (hier nicht getrennt ausgewiesen)"
    for row, text in enumerate((
        "Sollstunden im Monat: Sonstiges und bezahlte Freistellung sind schon abgezogen. "
        "Bei festem Monats-Soll steht hier das feste Monats-Soll.",
        f"Erbrachte Stunden + Gutschrift: gearbeitete Stunden plus {credited}; "
        "bei festem Monats-Soll auch Feiertage und bezahlte Freistellung.",
        "StundenSaldo = Saldo im Monatsbericht für den ganzen Monat.",
        f"{'Krank und Urlaub' if include_health_data else 'Urlaub'}: so viele Stunden, wie der Tag Soll hat "
        "(am halben 24.12. die Hälfte). Der Resturlaub in Stunden zieht die gebuchten Stunden ab.",
    ), start=19):
        sheet.cell(row=row, column=1).value = text
        sheet.cell(row=row, column=1).font = Font(size=9, italic=True)

    # #150/Fix #4: das kumulative Überstundenkonto je Monat (Row 14) EINMAL als
    # Single-Pass holen, statt get_overtime_account pro Monat zu rufen (jede
    # Einzelrufung iteriert ab Carryover-Start neu -> O(Monate²)).
    # history[(year, m)] entspricht bitgenau get_overtime_account(year, m)
    # (gepinnt: test_overtime_history_matches_account); Monate vor dem
    # History-Bereich liefert get_overtime_account 0.00 -> Default.
    overtime_history = calculation_service.get_overtime_history(db, user, year, 12)

    # Fix #7: das Urlaubskonto hängt nur an (user, year) und ist über alle 12
    # Monate identisch — EINMAL vor der Schleife berechnen statt pro Monat.
    wh_changes = calculation_service.user_wh_changes(db, user)
    vacation_account = calculation_service.get_vacation_account(db, user, year, wh_changes=wh_changes)

    note = vacation_before_start_note([(user, vacation_account["taken_before_days"])])
    if note:  # erklärt Zeile 15
        sheet.cell(row=23, column=1).value = note
        sheet.cell(row=23, column=1).font = Font(size=9, italic=True)

    # „Stunden auszahlen“: erklärt Zeile 14 (Konto); nur, wenn etwas ausgezahlt wurde.
    payouts = calculation_service.payout_hours_by_month(db, user)
    if any(y == year for (y, _m) in payouts):
        sheet.cell(row=17, column=1).value = "Ausgezahlte Stunden"
        sheet.cell(row=17, column=1).font = normal_font
        for m in range(1, 13):
            cell = sheet.cell(row=17, column=m + 2)
            cell.value = round(float(payouts.get((year, m), 0)), 2)
            cell.number_format = '0.0'
            cell.alignment = right_align

    # Calculate data for each month
    for month in range(1, 13):
        col = month + 2  # Column 3 = January, ..., Column 14 = December

        # Row 6: Working days in month
        working_days = calculation_service.get_working_days_in_month(db, year, month)
        sheet.cell(row=6, column=col).value = working_days
        sheet.cell(row=6, column=col).alignment = center_align

        # Zeilen 7–12: Soll und Ist des Monatsberichts im Schema „Soll − Krank −
        # Urlaub“. Ohne Gesundheitsdaten bleibt Krank im Soll UND als Gutschrift im
        # Ist stehen: Saldo gleich, Krank aus keiner Zelle ableitbar (Art. 9).
        figures = calculation_service.classic_month_figures(db, user, year, month, wh_changes=wh_changes)
        sick_hours = figures.sick_hours if include_health_data else Decimal('0')
        adjusted_target = figures.gross_target - sick_hours - figures.vacation_hours
        actual_hours = figures.worked + figures.sick_hours - sick_hours
        monthly_balance = actual_hours - adjusted_target
        for row, value in (
            (7, figures.gross_target),
            (8, sick_hours if include_health_data else None),
            (9, figures.vacation_hours),
            (10, adjusted_target),
            (11, actual_hours),
            (12, monthly_balance),
        ):
            cell = sheet.cell(row=row, column=col)
            cell.alignment = right_align
            if value is None:
                cell.value = "–"
            else:
                cell.value = float(value)
                cell.number_format = '0.0'

        # Apply color coding to balance
        if monthly_balance > 0:
            sheet.cell(row=12, column=col).fill = PatternFill(start_color='C6EFCE', end_color='C6EFCE', fill_type='solid')
        elif monthly_balance < 0:
            sheet.cell(row=12, column=col).fill = PatternFill(start_color='FFC7CE', end_color='FFC7CE', fill_type='solid')

        # Row 14: Cumulative overtime (Fix #4: aus dem Single-Pass-History)
        cumulative_overtime = overtime_history.get((year, month), Decimal('0.00'))
        sheet.cell(row=14, column=col).value = float(cumulative_overtime)
        sheet.cell(row=14, column=col).number_format = '0.0'
        sheet.cell(row=14, column=col).alignment = right_align
        sheet.cell(row=14, column=col).font = bold_font

        # Apply color coding to cumulative
        if cumulative_overtime > 0:
            sheet.cell(row=14, column=col).fill = PatternFill(start_color='C6EFCE', end_color='C6EFCE', fill_type='solid')
        elif cumulative_overtime < 0:
            sheet.cell(row=14, column=col).fill = PatternFill(start_color='FFC7CE', end_color='FFC7CE', fill_type='solid')

        # Row 15: Remaining vacation in hours (vacation_account: s. o., 1× berechnet)
        # Calculate remaining vacation up to this month.
        # F-026 (Review 2026-06-23): explizit auf den Tenant scopen.
        vacation_used_ytd = sum(
            float(a.hours) for a in db.query(Absence).filter(
                Absence.user_id == user.id,
                Absence.tenant_id == user.tenant_id,
                Absence.type == AbsenceType.VACATION,
                date_in_year_up_to_month(Absence.date, year, month),
            ).all()
            # gefenstert wie remaining_hours im Dezember
            if calculation_service._within_employment_window(user, a.date)
        )
        vacation_used_ytd += vacation_account['taken_before_hours']  # #627: zählt ab Jahresanfang
        # Jahresend-Spalte: den autoritativen remaining_hours-Wert aus
        # get_vacation_account nehmen — er beruecksichtigt die Sondertags-Abzuege
        # (24./31.12 als Urlaub, #188), die als Absence-Rows nicht existieren und
        # die naive budget − ytd-Rechnung sonst um einen Tagessoll ueberzeichnet.
        # Frühere Monate: Sondertage (Jahresende) sind noch nicht eingetreten.
        if month == 12:
            vacation_remaining = float(vacation_account['remaining_hours'])
        else:
            vacation_remaining = float(vacation_account['budget_hours']) - vacation_used_ytd
        sheet.cell(row=15, column=col).value = vacation_remaining
        sheet.cell(row=15, column=col).number_format = '0.0'
        sheet.cell(row=15, column=col).alignment = right_align

        # Row 16: Night work days per month (§6 ArbZG)
        # F-026: explicit tenant filter (belt-and-suspenders on top of RLS)
        month_entries = db.query(TimeEntry).filter(
            TimeEntry.user_id == user.id,
            TimeEntry.tenant_id == user.tenant_id,
            date_in_month(TimeEntry.date, year, month),
            TimeEntry.end_time.isnot(None),
        ).all()
        night_days = len({e.date for e in month_entries if is_night_work(e.start_time, e.end_time)})
        sheet.cell(row=16, column=col).value = night_days
        sheet.cell(row=16, column=col).alignment = center_align

    # Add daily hours info in corner (current value — informational)
    #
    # Fund G (Abschluss-Review #431): ``get_daily_target(user)`` war die letzte
    # verbliebene Bypass-Stelle der Export-Schicht — sie liest
    # ``user.weekly_hours``/``work_days_per_week`` direkt und kennt laut
    # eigenem Docstring weder Historie noch Tagesplan.
    #
    # Beurteilung (wie vom Fund gefordert), ob dieser klassische Jahresbericht
    # die Zahl ueberhaupt sinnvoll ausweisen KANN: für eine gleichmässige
    # Woche ja — die Division bleibt ein einzelner, in sich stimmiger
    # "aktueller" Tageswert (byte-identisch zu vorher).
    # Für einen TAGESPLAN-MA dagegen nicht: die Division (Summe ÷ Anzahl Tage)
    # wäre ein arithmetisches Mittel, das mit KEINEM einzelnen Wochentag
    # übereinstimmt (Mo 8 / Di 5 / Mi 4 → 5,67 h — kein Tag hat 5,67 h) und
    # der historisch aufgelösten Tagesplan-Zeile widerspräche, die derselbe
    # Bericht weiter oben (Zeile 7, ``get_gross_monthly_target``) für denselben
    # Mitarbeitenden zeigt. Ein einzelner Jahres-Skalar kann einen Tagesplan
    # grundsätzlich nicht abbilden — deshalb hier der Tagesplan-Text
    # (``format_day_plan``, dieselbe Klartext-Funktion wie in den #415/#431-
    # Kopfzeilen der übrigen Exporte) statt eines falschen Mittelwerts. Keine
    # Spalte verschoben — nur der Inhalt dieser einen informativen Ecke.
    #
    # Fix-Welle 4 #6 (nur dokumentiert, KEINE Verhaltensänderung): ``user.
    # use_daily_schedule``/``user.hours_monday…friday`` werden hier bewusst
    # LIVE von der Mitarbeiter-Zeile gelesen — eine benannte Ausnahme von der
    # BACKEND-ARCHITEKTUR.md-Regel "nie live lesen, immer get_schedule_for_date"
    # (#431). Diese Ecke gehört zum klassischen Kompaktbericht und zeigt den
    # HEUTIGEN Vertragszustand, nicht den für das Berichtsjahr historisch
    # aufgelösten. Bei einem Moduswechsel im
    # Berichtsjahr zeigt die Ecke also den aktuellen Tagesplan über einem
    # vergangenen Jahr — akzeptierte Einschränkung eines Legacy-Blatts, kein
    # Bug. Für den historisch korrekten Wert: ``generate_yearly_report``/
    # ``_yearly_employee_sheet`` (die #415-Wochenstunden-Historie-Spalte).
    # #613: im Wechsel trägt die User-Zeile nur das Mittel (kein Tag hat
    # 7,375 h) — die Ecke nennt dann den Wechsel selbst (Kurzform).
    _today_schedule = calculation_service.get_schedule_for_date(db, user, timezone_service.today_local())
    sheet.cell(row=6, column=17).value = (
        "Wechsel:" if _today_schedule.rotation is not None
        else "Tagesplan:" if user.use_daily_schedule else "tägl. Std:")
    sheet.cell(row=6, column=17).font = normal_font
    if _today_schedule.rotation is not None:
        sheet.cell(row=6, column=18).value = format_rotation(
            _today_schedule.rotation.rotation, _today_schedule.weekly_hours, compact=True)
    elif user.use_daily_schedule:
        day_hours = [user.hours_monday, user.hours_tuesday, user.hours_wednesday,
                     user.hours_thursday, user.hours_friday]
        sheet.cell(row=6, column=18).value = format_day_plan(day_hours) or "–"
    else:
        daily_hours = calculation_service.get_daily_target(user)
        sheet.cell(row=6, column=18).value = float(daily_hours)
        sheet.cell(row=6, column=18).number_format = '0.0'

    # Set column widths
    sheet.column_dimensions['A'].width = 32
    sheet.column_dimensions['B'].width = 12
    for col in range(3, 15):
        sheet.column_dimensions[get_column_letter(col)].width = 11
    sheet.column_dimensions['Q'].width = 10
    sheet.column_dimensions['R'].width = 8

    # Add borders to data area
    thin_border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    for row in range(4, 17):
        for col in range(2, 15):
            sheet.cell(row=row, column=col).border = thin_border


# ---------------------------------------------------------------------------
# PDF Export (reportlab)
# ---------------------------------------------------------------------------

def generate_monthly_report_pdf(db: Session, year: int, month: int, include_health_data: bool = False, tenant_id=None, include_hidden: bool = False, *, only_user=None) -> BytesIO:
    """
    Generate PDF monthly report for all employees (#596: ``only_user`` = nur diese Person).
    One page per employee, landscape A4.
    Same data as Excel monthly report.
    F-026: pass tenant_id for belt-and-suspenders explicit filter.
    """
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak, KeepTogether
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_CENTER

    month_names = ['Januar', 'Februar', 'Maerz', 'April', 'Mai', 'Juni',
                   'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember']

    class _MonthlyReportDoc(SimpleDocTemplate):
        """Gesamtreview 1.20 (B7): Fußzeile „Name · Monatsreport Monat Jahr ·
        Seite n" auf JEDER Seite. Geteilte Dienste (#498) machen die Tageszeilen
        mehrzeilig, die Tabelle läuft öfter auf eine Folgeseite — die trug bis
        dahin weder Namen noch Monat, ein loses Blatt des §16-Belegs war keiner
        Person zuzuordnen. Die Person setzt ihr Titel-Absatz (``pz_employee``),
        sobald er gezeichnet ist; ``afterPage`` läuft erst nach allen Flowables
        der Seite. Jede Person beginnt auf einer neuen Seite (PageBreak), die
        Zählung „Seite n" läuft deshalb je Person ab 1."""

        _pz_employee = ""
        _pz_first_page = 1

        def afterFlowable(self, flowable):
            name = getattr(flowable, "pz_employee", None)
            if name is not None:
                self._pz_employee = name
                self._pz_first_page = self.page

        def afterPage(self):
            canv = self.canv
            canv.saveState()
            canv.setFont('Helvetica', 7)
            canv.setFillColor(colors.HexColor('#6B7280'))
            y = self.bottomMargin / 2
            label = f"Monatsreport {month_names[month - 1]} {year}"
            if self._pz_employee:
                label = f"{self._pz_employee} \u00b7 {label}"
            canv.drawString(self.leftMargin, y, label)
            canv.drawRightString(self.pagesize[0] - self.rightMargin, y,
                                 f"Seite {self.page - self._pz_first_page + 1}")
            canv.restoreState()

    output = BytesIO()
    doc = _MonthlyReportDoc(
        output,
        pagesize=landscape(A4),
        rightMargin=15 * mm, leftMargin=15 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm,
        title=f"PraxisZeit Monatsreport {month:02d}/{year}",
    )

    # Styles
    s_normal = ParagraphStyle('n', fontName='Helvetica', fontSize=7, leading=9)
    s_bold = ParagraphStyle('b', fontName='Helvetica-Bold', fontSize=7, leading=9)
    s_center = ParagraphStyle('c', fontName='Helvetica', fontSize=7, leading=9, alignment=TA_CENTER)
    s_title = ParagraphStyle('t', fontName='Helvetica-Bold', fontSize=10, leading=13)
    s_sum_lbl = ParagraphStyle('sl', fontName='Helvetica-Bold', fontSize=7.5, leading=10)
    s_sum_val = ParagraphStyle('sv', fontName='Helvetica', fontSize=7.5, leading=10)

    def colored(text, hex_color, bold=False):
        # B7: zentriert wie ±0 (s_center) — vorher standen +/− linksbündig,
        # ±0 mittig in derselben Spalte.
        fn = 'Helvetica-Bold' if bold else 'Helvetica'
        return Paragraph(text, ParagraphStyle('col', fontName=fn, fontSize=7, leading=9,
                                              alignment=TA_CENTER,
                                              textColor=colors.HexColor(hex_color)))

    # F-026: explicit tenant filter (belt-and-suspenders on top of RLS)
    if only_user is not None:
        users = single_user_selection(only_user, tenant_id)
    else:
        users = export_users(db, tenant_id, date(year, month, 1),
                             date(year, month, monthrange(year, month)[1]),
                             include_hidden=include_hidden)  # A2-6

    # Landscape A4: 297mm − 30mm margins = 267mm usable
    # #498: + „Unterbr. (Min)" direkt neben „Pause" (15 mm, aus Abwesenheit/
    # Bemerkung genommen). Im PDF bewusst NEBEN der Pause statt hinten angehängt:
    # es wird gelesen, nicht maschinell ausgewertet — und für die §4-Prüfung
    # gehören erklärte Pause und Unterbrechung nebeneinander.
    # Spec 2026-10-08, 15.1: „Nicht angerechnet (Min)" als 12. und letzte Spalte
    # (24 mm, je 12 mm aus Abwesenheit/Bemerkung) — Spalte 6 bleibt die
    # Unterbrechung. 24 mm ist die kleinste Breite, bei der „Nicht angerechnet"
    # (Helvetica-Bold 7 pt + 2×3 pt Innenabstand) in EINE Zeile passt und der
    # Kopf zweizeilig bleibt; bei 18 mm brach reportlab ihn dreizeilig um.
    # A2-4 (Audit 2026-11-07): 13. Spalte „Gestempelt (Anwesenheit)" — Rohstempel
    # je Eintrag und die Anwesenheit laut Stempel (über 10 h rot), 22 mm, je 11 mm
    # aus Abwesenheit/Bemerkung. Die Begründung einer § 4-Pausenausnahme steht im
    # PDF in „Bemerkung" („§4-Ausnahme: …", wie der §10-Grund) — XLSX/ODS führen
    # sie als eigene Spalte 16.
    col_widths = [22*mm, 10*mm, 13*mm, 13*mm, 15*mm, 15*mm, 16*mm, 14*mm, 16*mm, 44*mm, 43*mm, 24*mm, 22*mm]
    weekday_names = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
    absence_type_map = ABSENCE_TYPE_LABELS_DE

    story = []

    for i, user in enumerate(users):
        if i > 0:
            story.append(PageBreak())
        reason_names = _load_reason_names(db, user.tenant_id)  # #312

        # ── Title ──
        title_par = Paragraph(
            f"PraxisZeit \u2013 Monatsreport {month_names[month - 1]} {year}",
            s_title
        )
        # B7: setzt die Person der Fußzeile (_MonthlyReportDoc.afterFlowable).
        # Rohtext — drawString parst keine Auszeichnung.
        title_par.pz_employee = f"{user.first_name} {user.last_name}"
        story.append(title_par)
        story.append(Spacer(1, 2 * mm))

        # #449: EIN Preload je Mitarbeitendem statt einer WorkingHoursChange-Query
        # pro Tag (28-31× get_schedule_for_date je PDF-Seite, plus die #415-
        # Kopfzeile unten). F-026: tenant-gefiltert.
        wh_changes = calculation_service.user_wh_changes(db, user)
        ist_counted = calculation_service.ist_counted_predicate(db, user, wh_changes)  # F901

        # ── Employee meta ──
        arbzg_flag = " | \u00a718-befreit" if user.exempt_from_arbzg else ""
        # A2-11: Status nur mit „Krankheitsdaten einschließen" — dieselbe Regel wie
        # XLSX/ODS (night_worker_export_value). Ohne Freigabe entfällt der Zusatz.
        night_flag = " | Nachtarbeitnehmer (\u00a76)" if (include_health_data and user.is_night_worker) else ""
        # #415: Wochenstunden zum Monatsbeginn + \u00c4nderungen im Monat.
        _wh_segments = calculation_service.weekly_hours_segments(
            db, user, date(year, month, 1), date(year, month, monthrange(year, month)[1]), wh_changes=wh_changes
        )
        _wh_start = _wh_segments[0].weekly_hours if _wh_segments else user.weekly_hours
        # #431: `compact` — die Meta ist ein Inline-Absatz in Schriftgroesse 8 auf
        # Querformat; ein ausgeschriebener Tagesplan („Mo 8,0 / Di 5,0 / …")
        # sprengt die Zeile. Der Schalter wirkt NUR im Tagesplan-Zweig, die
        # #415-Formulierung fuer alle uebrigen Mitarbeitenden bleibt woertlich.
        _wh_history = format_weekly_hours_history(_wh_segments, compact=True)
        _wh_flag = f" | Stunden\u00e4nderung: {_wh_history}" if _wh_history else ""
        # #431: der Startwert lief bis hierher ueber `f"{\u2026:.1f}"` \u2014 mit
        # Dezimal-PUNKT und gerundet. Bei einer Tagesplan-Summe von 17,75 stand
        # dann \u201e\u2026 17.8h/Woche | Stundenaenderung: \u2026 = 17,75 h/Woche" in EINEM
        # Satz: zwei Schreibweisen und zwei Werte fuer dieselbe Zahl. Jetzt
        # dieselbe verlustfreie deutsche Formatierung wie der Rest der Zeile.
        meta_label = f"{user.first_name} {user.last_name}  \u2013  {_de_hours_exact(_wh_start)}h/Woche{_wh_flag}{arbzg_flag}{night_flag}"
        story.append(Paragraph(escape_pdf_text(meta_label), ParagraphStyle('meta', fontName='Helvetica', fontSize=8, leading=10,
                                                           textColor=colors.HexColor('#374151'))))
        story.append(Spacer(1, 2 * mm))

        # ── Fetch data ──
        _, last_day = monthrange(year, month)

        # F-026: explicit tenant filter (belt-and-suspenders on top of RLS)
        time_entries = db.query(TimeEntry).filter(
            TimeEntry.user_id == user.id,
            TimeEntry.tenant_id == user.tenant_id,
            date_in_month(TimeEntry.date, year, month),
        ).order_by(TimeEntry.start_time).all()
        entries_by_date: dict = {}
        for te in time_entries:
            entries_by_date.setdefault(te.date, []).append(te)

        absences = db.query(Absence).filter(
            Absence.user_id == user.id,
            Absence.tenant_id == user.tenant_id,
            date_in_month(Absence.date, year, month),
        ).all()
        # I-1: pro Tag eine LISTE (mehrere Absences je Tag möglich, s. _create_employee_sheet).
        absences_by_date: dict = {}
        for a in absences:
            absences_by_date.setdefault(a.date, []).append(a)

        holidays = db.query(PublicHoliday).filter(
            PublicHoliday.tenant_id == user.tenant_id,
            date_in_month(PublicHoliday.date, year, month),
        ).all()
        holidays_by_date = {h.date: h for h in holidays}

        # #146: configurable 24./31.12. handling (see _create_employee_sheet). N-1.
        special_day_config = special_days_service.get_special_day_config(db, user.tenant_id, year)

        # ── Build table ──
        headers = ['Datum', 'WT', 'Von', 'Bis', 'Pause\n(Min)', 'Unterbr.\n(Min)', 'Netto\n(Std)', 'Soll\n(Std)', 'Diff.', 'Abwesenheit', 'Bemerkung', PDF_NOT_CREDITED_HEADER, PDF_STAMPED_HEADER]
        table_data = [[Paragraph(h, ParagraphStyle('hdr', fontName='Helvetica-Bold', fontSize=7,
                                                    leading=9, alignment=TA_CENTER))
                       for h in headers]]
        row_bgs = {}  # row_index -> HexColor

        # Audit 2026-07-31: speisen die Summenzeilen NICHT mehr (siehe unten) —
        # Summe der PER-TAG-Zeilen, nicht wieder anschliessen.
        total_net = Decimal('0.00')
        total_target = Decimal('0.00')
        night_work_count = 0
        month_not_credited = 0  # Spec 15.1: Summenzeile

        for day in range(1, last_day + 1):
            cur = date(year, month, day)
            wd = cur.weekday()
            is_weekend = wd >= 5
            is_sunday = wd == 6
            is_holiday = cur in holidays_by_date
            day_absences = absences_by_date.get(cur, [])  # I-1: alle Absences des Tages
            day_entries = entries_by_date.get(cur, [])
        # F2 (1.18.0): Tage außerhalb des Beschäftigungsfensters (vor
            # first_work_day / nach last_work_day) tragen weder Soll noch Ist —
            # get_daily_target_for_date kennt das Fenster NICHT und lieferte hier das
            # volle Tagessoll, während "Überstunden kumuliert" (get_overtime_account)
            # im selben Blatt und die Jahresübersicht im selben Workbook bereits
            # gefenstert rechnen (#193/#195). Die Stempel (Von/Bis) bleiben sichtbar,
            # zählen aber 0 — Detailzeilen und Summenzeile sind damit beide gefenstert.
            in_window = calculation_service._within_employment_window(user, cur)

            is_night = any(
                e.end_time is not None and is_night_work(e.start_time, e.end_time)
                for e in day_entries
            )
            if is_night:
                night_work_count += 1

            if day_entries:
                if len(day_entries) > 1:
                    # #498: geteilter Dienst — JEDER Block in eigener Zeile der
                    # Zelle („07:42 / 14:15" über „12:02 / 16:30"). Vorher stand
                    # nur der Rahmen 07:42–16:30 mit Pause 0 da: optisch ein
                    # §4-Verstoß, die Blöcke nicht rekonstruierbar.
                    von = '<br/>'.join(e.start_time.strftime('%H:%M') for e in day_entries)
                    bis = '<br/>'.join(e.end_time.strftime('%H:%M') if e.end_time else 'offen'
                                       for e in day_entries)
                else:
                    von = day_entries[0].start_time.strftime('%H:%M')
                    bis = day_entries[0].end_time.strftime('%H:%M') if day_entries[0].end_time else 'offen'
                _blocks, _gap = day_work_blocks(day_entries)
                gap_str = str(_gap)
                # Spec 15.1: letzte Spalte — Lücke + Hülle (P19).
                _credit = day_credit_minutes(day_entries)
                nc_str = str(_credit.not_credited)
                month_not_credited += _credit.not_credited
                pause_str = str(sum(e.break_minutes or 0 for e in day_entries))
                total_day_net = sum(e.net_hours for e in day_entries)
                if not in_window:
                    total_day_net = Decimal('0.00')  # F2: Von/Bis sichtbar, Ist 0
                netto_val = float(total_day_net)
                net = total_day_net
                total_net += net
                bem_parts = []
                for e in day_entries:
                    if e.sunday_exception_reason and (is_sunday or is_holiday):
                        bem_parts.append(f"\u00a710: {e.sunday_exception_reason}")
                    if e.note:
                        bem_parts.append(e.note)
                bem = " | ".join(bem_parts)
                # A2-4: Rohstempel + Anwesenheit (13. Spalte), § 4-Ausnahme in „Bemerkung".
                _stamps = day_stamps(day_entries)
                waiver_bem = " | ".join(
                    ([f"\u00a74-Ausnahme: {_stamps.break_waiver}"] if _stamps.break_waiver else [])
                    + max_hours_remarks(day_entries))
                bem = " | ".join(p for p in (waiver_bem, bem) if p)
                _presence = f"= {_hm_minutes(_stamps.presence_minutes)} h"
                if _stamps.over_limit:
                    _presence = f"<font color='#8B0000'><b>{_presence}</b></font>"
                stamped = '<br/>'.join(
                    [escape_pdf_text(sp) for sp in _stamps.spans.split(", ")] + [_presence])
            else:
                von = bis = pause_str = gap_str = bem = nc_str = stamped = waiver_bem = ''
                netto_val = 0.0
                net = Decimal('0.00')

            # Per-day target using the historical contract snapshot (#431)
            schedule = calculation_service.get_schedule_for_date(db, user, cur, wh_changes=wh_changes)
            daily_target = calculation_service.get_daily_target_for_date(user, cur, schedule)
            raw_daily_target = daily_target  # unweighted snapshot target (credit weight)
            daily_target = special_days_service.special_day_target(cur, raw_daily_target, special_day_config)

            if not in_window:
                target = Decimal('0.00')  # F2: kein Soll außerhalb der Beschäftigung
                abw = "Außerhalb des Beschäftigungszeitraums"
                bg = None
            elif is_weekend:
                target = Decimal('0.00')
                if is_sunday and day_entries:
                    abw = 'Sonntagsarbeit (\u00a79/\u00a710)'
                elif is_sunday:
                    abw = 'Sonntag'
                else:
                    abw = 'Samstag'
                if is_night:
                    abw += ' | Nachtarbeit'
                bg = colors.HexColor('#E8E8E8')
            elif is_holiday:
                target = Decimal('0.00')
                hname = holidays_by_date[cur].name
                abw = f"Feiertagsarbeit: {hname}" if day_entries else f"Feiertag: {hname}"
                if is_night:
                    abw += ' | Nachtarbeit'
                bg = colors.HexColor('#FFFFCC')
            elif day_absences:
                # Release-Review 1.16.0: zentrale Soll-Quelle statt pauschal 0.
                target = absence_day_target(db, user, cur, day_absences, set(holidays_by_date), special_day_config, wh_changes=wh_changes, worked_hours=net)
                # I-1: ALLE Absences des Tages zeigen; DSGVO F-003: Krank ohne
                # Health-Flag maskieren (Label 'Abwesenheit', Notiz unterdrückt).
                abw_parts = []
                note_parts = []
                for absence in day_absences:
                    type_name, show_note = _absence_export_label(
                        absence, absence_type_map, reason_names, include_health_data)
                    if show_note and absence.note:
                        note_parts.append(absence.note)
                    abw_parts.append(f"{type_name} ({absence_hours_text(absence)})")
                abw = " | ".join(abw_parts)
                # ersetzt evtl. Eintrags-Bemerkung wie zuvor — die § 4-Ausnahme bleibt (A2-4)
                bem = " | ".join(p for p in [waiver_bem] + note_parts if p)
                bg = None
            else:
                target = daily_target
                abw = 'Nachtarbeit (\u00a76 ArbZG)' if is_night else ''
                bg = None

            total_target += target
            # #497: Gutschrift Krank/Fortbildung in die Tages-Differenz — siehe
            # _create_employee_sheet (dieselbe Quelle wie get_monthly_actual).
            credit = (calculation_service.credited_absence_hours(
                day_absences, cur, set(holidays_by_date), special_day_config,
            daily_target=raw_daily_target)
                if in_window else Decimal('0.00'))
            diff = net + credit - target if ist_counted(cur) else Decimal('0.00')  # F901
            diff_shown = round(float(diff), 2) + 0.0  # #592: Farbe nach angezeigtem Wert
            diff_str = f"{diff_shown:+.2f}"
            if diff_shown > 0:
                diff_cell = colored(diff_str, '#006400', bold=True)
            elif diff_shown < 0:
                diff_cell = colored(diff_str, '#8B0000', bold=True)
            else:
                diff_cell = Paragraph(diff_str, s_center)

            row = [
                Paragraph(cur.strftime('%d.%m.%Y'), s_normal),
                Paragraph(weekday_names[wd], s_center),
                Paragraph(von, s_center),
                Paragraph(bis, s_center),
                Paragraph(pause_str, s_center),
                Paragraph(gap_str, s_center),
                Paragraph(f"{netto_val:.2f}", s_center),
                Paragraph(f"{float(target):.2f}", s_center),
                diff_cell,
                Paragraph(escape_pdf_text(abw), s_normal),
                Paragraph(escape_pdf_text(bem), s_normal),
                Paragraph(nc_str, s_center),
                Paragraph(stamped, s_center),  # A2-4: bereits escaped (Zeiten + Vermerk)
            ]
            table_data.append(row)
            if bg:
                row_bgs[len(table_data) - 1] = bg

        tbl_style = [
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 7),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#CCE5FF')),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#CCCCCC')),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 2),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
            ('LEFTPADDING', (0, 0), (-1, -1), 3),
            ('RIGHTPADDING', (0, 0), (-1, -1), 3),
        ]
        for row_idx, bg_color in row_bgs.items():
            tbl_style.append(('BACKGROUND', (0, row_idx), (-1, row_idx), bg_color))

        # B7: eine Tageszeile höher als eine ganze Seite (die Notizen aller
        # Einträge des Tages; ``note`` ist unbegrenzt, der §10-Grund bis 2000
        # Zeichen) warf in doc.build eine LayoutError — HTTP 500 für den
        # Bericht der ganzen Praxis (wie C-1 im Schichtplan-Aushang). NUR dann
        # darf reportlab in der Zeile umbrechen (splitInRow): global gesetzt
        # teilte es auch gewöhnliche mehrzeilige Zeilen (geteilte Dienste) am
        # Seitenende, mit einer wiederholten Kopfzeile mitten auf der Seite.
        # Die überlange Zeile steht oben ausgerichtet — mittig zerfiel ihr
        # Rest in eine Kaskade fast leerer Seiten aus Kopfzeilen.
        frame_height = doc.height - 12  # Frame-Innenabstand 6 pt oben/unten
        header_height = max(c.wrap(w - 6, frame_height)[1] for c, w in zip(table_data[0], col_widths)) + 4
        overlong_rows = [
            r for r, row in enumerate(table_data[1:], start=1)
            if max(c.wrap(w - 6, frame_height)[1] for c, w in zip(row, col_widths)) + 4
            > frame_height - header_height
        ]
        for r in overlong_rows:
            tbl_style.append(('VALIGN', (0, r), (-1, r), 'TOP'))
        main_tbl = Table(table_data, colWidths=col_widths, repeatRows=1,
                         splitInRow=1 if overlong_rows else 0)
        main_tbl.setStyle(TableStyle(tbl_style))
        story.append(main_tbl)

        # ── Summary ──
        story.append(Spacer(1, 4 * mm))
        # Release-Review 1.16.0: #377 Baustein 2b — der Fixmodus-Branch fehlte hier
        # als einziger der drei Monats-Exportflächen (XLSX Z.439, ODS-Monat), sodass
        # dieselbe §16-Auskunft je Dateiformat unterschiedliche Soll-Zahlen trug und
        # das PDF sich gegen sein eigenes „Überstunden kumuliert" (bereits
        # modus-bewusst) stellte.
        #
        # Audit 2026-07-31 (Nachzug zu Fund K): derselbe Fall galt fuer JEDEN MA
        # auf der IST-Seite — ``total_net`` liess die Gutschrift fuer
        # Krank/Fortbildung weg. Begruendung + bewusste Grenzen siehe
        # _create_employee_sheet.
        summary_target = calculation_service.get_monthly_target(db, user, year, month)
        summary_actual = calculation_service.get_monthly_actual(db, user, year, month)
        monthly_balance = summary_actual - summary_target
        overtime_account = calculation_service.get_overtime_account(db, user, year, month)
        paid_out = calculation_service.payout_hours(db, user, year, month)
        vacation_account = calculation_service.get_vacation_account(db, user, year, wh_changes=wh_changes)

        bal_color = '#006400' if monthly_balance > 0 else ('#8B0000' if monthly_balance < 0 else '#1e293b')
        ot_color = '#006400' if overtime_account > 0 else ('#8B0000' if overtime_account < 0 else '#1e293b')

        summary_rows = [
            [Paragraph('Zusammenfassung', ParagraphStyle('st', fontName='Helvetica-Bold', fontSize=8, leading=10)), ''],
            [Paragraph('Soll-Stunden:', s_sum_lbl), Paragraph(f"{float(summary_target):.2f} h", s_sum_val)],
            [Paragraph('Ist-Stunden:', s_sum_lbl), Paragraph(f"{float(summary_actual):.2f} h", s_sum_val)],
            # B7: leading wie s_sum_lbl/s_sum_val — ohne Angabe gilt 12, die
            # Zeile war höher und der Wert saß über seiner Beschriftung.
            [Paragraph('Saldo Monat:', s_sum_lbl),
             Paragraph(f"{float(monthly_balance):+.2f} h",
                       ParagraphStyle('sb', fontName='Helvetica-Bold', fontSize=7.5, leading=10,
                                      textColor=colors.HexColor(bal_color)))],
            *([[Paragraph('Ausgezahlte Stunden:', s_sum_lbl),
                Paragraph(f"{float(paid_out):.2f} h", s_sum_val)]] if paid_out else []),
            [Paragraph('\u00dcberstunden kumuliert:', s_sum_lbl),
             Paragraph(f"{float(overtime_account):+.2f} h",
                       ParagraphStyle('so', fontName='Helvetica-Bold', fontSize=7.5, leading=10,
                                      textColor=colors.HexColor(ot_color)))],
            [Paragraph('Urlaub genommen:', s_sum_lbl),
             Paragraph(f"{float(vacation_account['used_hours']):.2f} h", s_sum_val)],
            *([[Paragraph('davon vor dem Start:', s_sum_lbl),
                Paragraph(f"{vacation_account['taken_before_days']:.1f} Tage", s_sum_val)]]
              if vacation_account['taken_before_days'] else []),
            [Paragraph('Urlaub Rest:', s_sum_lbl),
             Paragraph(f"{float(vacation_account['remaining_hours']):.2f} h", s_sum_val)],
            [Paragraph('Nachtarbeitstage (\u00a76 ArbZG):', s_sum_lbl),
             Paragraph(str(night_work_count), s_sum_val)],
            [Paragraph('Nicht angerechnet (Min):', s_sum_lbl),
             Paragraph(str(month_not_credited), s_sum_val)],
        ]
        sum_tbl = Table(summary_rows, colWidths=[55 * mm, 35 * mm])
        sum_tbl.setStyle(TableStyle([
            ('FONTSIZE', (0, 0), (-1, -1), 7.5),
            ('TOPPADDING', (0, 0), (-1, -1), 2),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
            ('LEFTPADDING', (0, 0), (-1, -1), 4),
            ('RIGHTPADDING', (0, 0), (-1, -1), 4),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#CCE5FF')),
            ('SPAN', (0, 0), (1, 0)),
            ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#CCCCCC')),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#F8FAFC')),
        ]))
        # B7: als Block — sonst stand „Zusammenfassung" unten auf der einen
        # Seite und die Zahlen auf der nächsten (schon bei einem Monat ohne
        # jeden Eintrag: 31 Tageszeilen lassen nur Platz für den Kopf).
        story.append(KeepTogether([sum_tbl]))

    doc.build(story)
    output.seek(0)
    return output
