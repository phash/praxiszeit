"""PDF-Aushang für einen Schichtplan (#443).

Bewusst ein eigenes Modul und **nicht** Teil von ``export_service``: dort liegt
die §16-/berechnungsgekoppelte Exportfläche, während die Schichtplanung (#305)
von der Berechnung entkoppelt ist. Ein eigenes Modul hält die Trennung sichtbar.

``generate_plan_pdf`` ist eine **reine** Funktion: sie bekommt das fertige Dict
von ``_build_plan_detail`` und hat keinen Datenbankzugriff. Damit kann das PDF
nicht zu einem zweiten Abfragepfad auswachsen, der dem Bildschirm davonläuft —
im Berechnungsmodell dieses Projekts ist genau das mehrfach passiert.

Aus ``export_service`` wird nur ``escape_pdf_text`` geliehen: eine reine
Textfunktion, kein Berechnungspfad.
"""
from __future__ import annotations

import logging
from datetime import date
from io import BytesIO
from pathlib import Path
from typing import Optional

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.export_service import escape_pdf_text

WEEKDAY_LABELS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]

# Marker vor einem Slot-Hinweis (»  statt ↳  — siehe Kommentar bei der Verwendung
# in _cell_paragraph). Als Konstante, damit test_shift_plan_pdf.py gezielt gegen
# genau dieses Zeichen prüfen kann, statt den kompletten Zellentext zu parsen.
NOTE_MARKER = "»"

logger = logging.getLogger(__name__)

# ui-24: Die Standardschrift Helvetica (WinAnsi) kennt nur Westeuropa — „Małgorzata“,
# „Işıl“ oder kyrillische Namen erschienen als schwarze Kästchen. Enthält der Plan
# solche Zeichen, wird das ganze Dokument mit der eingebetteten DejaVu Sans gesetzt
# (Lizenz: app/assets/fonts/LICENSE-DejaVu.txt). Ohne solche Zeichen bleibt alles
# bei Helvetica (kleinere Datei, unverändertes Bild).
_FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
_UNI_REGULAR = "PZDejaVuSans"
_UNI_BOLD = "PZDejaVuSans-Bold"
_unicode_font_ok: Optional[bool] = None


def _register_unicode_font() -> bool:
    """Registriert DejaVu Sans einmal je Prozess. Fehlt die Datei, bleibt Helvetica."""
    global _unicode_font_ok
    if _unicode_font_ok is None:
        try:
            pdfmetrics.registerFont(TTFont(_UNI_REGULAR, str(_FONT_DIR / "DejaVuSans.ttf")))
            pdfmetrics.registerFont(TTFont(_UNI_BOLD, str(_FONT_DIR / "DejaVuSans-Bold.ttf")))
            pdfmetrics.registerFontFamily(
                _UNI_REGULAR, normal=_UNI_REGULAR, bold=_UNI_BOLD, italic=_UNI_REGULAR, boldItalic=_UNI_BOLD,
            )
            _unicode_font_ok = True
        except Exception:  # noqa: BLE001 — Schrift ist Komfort, der Ausdruck darf nie daran scheitern
            logger.warning("DejaVu Sans für den Schichtplan-PDF nicht ladbar, Helvetica bleibt", exc_info=True)
            _unicode_font_ok = False
    return _unicode_font_ok


def _needs_unicode(texts) -> bool:
    """True, wenn ein Text Zeichen enthält, die Helvetica/WinAnsi (cp1252) nicht darstellt."""
    for t in texts:
        if not t:
            continue
        try:
            str(t).encode("cp1252")
        except UnicodeEncodeError:
            return True
    return False


def _detail_texts(detail: dict, practice_name, workstation_order, workstation_locations):
    yield detail.get("name")
    yield detail.get("description")
    yield practice_name
    yield from (workstation_order or [])
    yield from (v for v in (workstation_locations or {}).values())
    for s in detail.get("slots") or []:
        yield s.get("workstation_name")
        yield s.get("note")
        for a in s.get("assignments") or []:
            yield a.get("user_name")


_TITLE = ParagraphStyle("PlanTitle", fontName="Helvetica-Bold", fontSize=14, leading=17)
_META = ParagraphStyle("PlanMeta", fontName="Helvetica", fontSize=8.5, leading=11, textColor=colors.HexColor("#4b5563"))
_HEAD = ParagraphStyle("PlanHead", fontName="Helvetica-Bold", fontSize=9, leading=11, alignment=TA_CENTER)
_CELL = ParagraphStyle("PlanCell", fontName="Helvetica", fontSize=8, leading=10)
_ROWHEAD = ParagraphStyle("PlanRowHead", fontName="Helvetica-Bold", fontSize=8.5, leading=10.5)


def _styles_for(regular: str, bold: str):
    """Die fünf Absatzformate in der gewählten Schrift (Helvetica = die Modulkonstanten)."""
    if regular == "Helvetica":
        return _TITLE, _META, _HEAD, _CELL, _ROWHEAD
    return (
        ParagraphStyle("PlanTitleU", parent=_TITLE, fontName=bold),
        ParagraphStyle("PlanMetaU", parent=_META, fontName=regular),
        ParagraphStyle("PlanHeadU", parent=_HEAD, fontName=bold),
        ParagraphStyle("PlanCellU", parent=_CELL, fontName=regular),
        ParagraphStyle("PlanRowHeadU", parent=_ROWHEAD, fontName=bold),
    )


def _numbered_canvas(label: str, font: str):
    """Canvas mit Fußzeile „<Planname> · Seite x von y“ auf jeder Seite (ui-24)."""

    class _Numbered(rl_canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._pz_saved: list = []

        def showPage(self):
            self._pz_saved.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._pz_saved)
            for state in self._pz_saved:
                self.__dict__.update(state)
                self.saveState()
                self.setFont(font, 7)
                self.setFillColor(colors.HexColor("#6b7280"))
                y = 6 * mm
                width = self._pagesize[0]
                self.drawString(12 * mm, y, label)
                self.drawRightString(width - 12 * mm, y, f"Seite {self._pageNumber} von {total}")
                self.restoreState()
                super().showPage()
            super().save()

    return _Numbered


def _fmt_date(iso: Optional[str]) -> str:
    """ISO-Datum → TT.MM.JJJJ. Unlesbare Eingaben werden unverändert
    durchgereicht statt eine Ausnahme zu werfen — ein Kopfzeilendetail darf
    keinen Ausdruck verhindern."""
    if not iso:
        return ""
    try:
        return date.fromisoformat(iso).strftime("%d.%m.%Y")
    except (ValueError, TypeError):
        return str(iso)


def _validity_text(detail: dict) -> str:
    frm, until = _fmt_date(detail.get("active_from_date")), _fmt_date(detail.get("active_until_date"))
    if frm and until:
        return f"Gültig {frm} – {until}"
    if frm:
        return f"Gültig ab {frm}"
    if until:
        return f"Gültig bis {until}"
    return ""


def _status_note(detail: dict, today: date) -> str:
    """#443 I-1 (Prüfrunde 2): der Ausdruck muss dieselbe Kennzeichnung tragen
    wie der Bildschirm — dort meldet ein blauer Kasten "Dieser Plan gilt noch
    nicht — er ist zur Ansicht freigegeben.", sobald ``active_today`` False
    ist. Der Ausdruck ist das Artefakt, das ans Schwarze Brett geht; ohne
    diesen Vermerk ist ein freigegebener Zukunftsplan dort nicht vom aktuell
    geltenden Plan zu unterscheiden.

    Bewusst NICHT an ``_validity_text``/das Datumsfenster gekoppelt: Freigabe-
    Schalter (``visible_to_employees``) und Datumsfelder sind unabhängige
    Einstellungen (siehe ``is_plan_visible_to``) — ein freigegebener Entwurf
    ganz ohne Datumsfenster ist ebenso ein "gilt derzeit nicht"-Fall.

    Zwei Fassungen: liegt ``active_until_date`` in der Vergangenheit, ist
    "Nicht mehr gültig" die ehrlichere Aussage als "Vorschau" (der Plan hat
    bereits gegolten, nicht "noch nicht") — sonst "Vorschau — gilt derzeit
    nicht" (Zukunftsplan oder freigegebener Entwurf ohne Fenster).
    """
    if detail.get("active_today"):
        return ""
    # #607: ein eingeschalteter Plan im Wechsel gilt diese Woche nur nicht —
    # der Aushang hängt über Wochen; den Rhythmus nennt ``rotation_label``.
    if detail.get("in_force_today") and detail.get("rotation_weeks"):
        return ""
    until = detail.get("active_until_date")
    if until:
        try:
            if date.fromisoformat(until) < today:
                return "Nicht mehr gültig"
        except (ValueError, TypeError):
            pass
    return "Vorschau — gilt derzeit nicht"


def _name_markup(name: Optional[str], text_width: float, cell_style: ParagraphStyle = _CELL) -> tuple[str, bool]:
    """Ein Name für die Zelle — Gesamtreview 1.20 (B7). Liefert das Markup und
    ob der Name samt folgendem Komma in eine Zeile der Spalte passt.

    Vorher brach reportlab mitten im Namen um („… Dana Stein, Ella" /
    „Fischer-Wagner …"); am Schwarzen Brett las sich das wie zwei Personen.
    Passt der Name, werden seine Leerzeichen geschützt (U+00A0, in
    Helvetica/WinAnsi vorhanden) — umbrochen wird dann nur zwischen zwei
    Namen. Ein breiterer Name behält normale Leerzeichen und bricht dort um;
    geschützt würde reportlab ihn mitten im Wort trennen (splitLongWords).
    Damit er dabei nicht an einen Nachbarn gerät, setzt ``_names_markup`` ihn
    auf eigene Zeilen. Gemessen wird der Rohtext, ausgegeben die escapte
    Fassung.
    """
    raw = name or ""
    text = escape_pdf_text(raw)
    if pdfmetrics.stringWidth(f"{raw},", cell_style.fontName, cell_style.fontSize) <= text_width:
        return text.replace(" ", "\u00a0"), True
    return text, False


def _names_markup(names: list[tuple[str, bool]]) -> str:
    """Die Namen einer Einteilung, durch Komma getrennt.

    Ein zu breiter Name (``fits`` False) beginnt und endet auf einer eigenen
    Zeile — hinge er mit „, " am Vorgänger oder Nachfolger, stünde wieder
    „Greta Hoffmann, Hanna" / „Zimmermann-Schmidt, Jo Li" im Aushang, also
    genau das Bild zweier falsch zusammengesetzter Personen (Gesamtreview 1.20,
    B7-Nachprüfung; bei sechs Tagen Mo–Sa in jeder Spalte sichtbar).
    """
    parts: list[str] = []
    for i, (markup, fits) in enumerate(names):
        if i:
            parts.append(", " if fits and names[i - 1][1] else ",<br/>")
        parts.append(markup)
    return "".join(parts)


def _cell_paragraph(slots_of_cell: list[dict], *, text_width: float, cell_style: ParagraphStyle = _CELL) -> Paragraph:
    """Eine Tabellenzelle: alle Einteilungen dieses Arbeitsplatzes an diesem Tag.

    Mehrere Einteilungen (z. B. Vormittag und Nachmittag) stapeln untereinander,
    getrennt durch eine Leerzeile. ``text_width`` ist die nutzbare Breite der
    Spalte (ohne Innenabstand) — sie entscheidet, ob ein Name zusammenbleibt
    (``_name_markup``).
    """
    if not slots_of_cell:
        return Paragraph("—", cell_style)
    blocks = []
    for s in sorted(slots_of_cell, key=lambda x: x.get("start_time") or ""):
        lines = [f"<b>{escape_pdf_text(s.get('start_time'))}–{escape_pdf_text(s.get('end_time'))}</b>"]
        names = [_name_markup(a.get("user_name"), text_width, cell_style) for a in (s.get("assignments") or [])]
        min_staff = s.get("min_staff") or 0
        if names:
            lines.append(_names_markup(names))
            # M-3: die Unterbesetzung selbst sichtbar machen, nicht nur wer
            # eingeteilt ist. Das Bildschirmraster zeigt sie über ein
            # Warndreieck (WeekGrid.tsx `slot.understaffed`) — der Ausdruck
            # druckte sie bislang kommentarlos mit, obwohl Docstring UND
            # docs/SCHICHTPLANUNG.md behaupteten, er würde sie übernehmen.
            if s.get("understaffed"):
                lines.append(f"<i>Unterbesetzt ({len(names)}/{min_staff})</i>")
        elif min_staff:
            lines.append(f"<i>nicht besetzt (0/{min_staff})</i>")
        else:
            lines.append("<i>nicht besetzt</i>")
        note = s.get("note")
        if note:
            # NOTE_MARKER (») statt Pfeil (↳): reportlab rendert mit der
            # Standardschrift Helvetica/WinAnsiEncoding — U+21B3 (↳) liegt dort
            # nicht, reportlab weicht dafür still auf ZapfDingbats mit einem
            # .notdef-artigen Ersatzglyph aus; im Ausdruck erscheint also ein
            # schwarzes Kästchen statt eines Pfeils. »  (U+00BB) liegt direkt in
            # WinAnsiEncoding und wird ohne Font-Wechsel korrekt dargestellt.
            # NICHT auf einen Pfeil zurückstellen — siehe test_shift_plan_pdf.py.
            lines.append(f"{NOTE_MARKER} {escape_pdf_text(note)}")
        blocks.append("<br/>".join(lines))
    return Paragraph("<br/><br/>".join(blocks), cell_style)


def generate_plan_pdf(
    detail: dict,
    *,
    weekdays: list,
    workstation_order: list,
    practice_name: Optional[str],
    generated_on: date,
    workstation_locations: Optional[dict] = None,
) -> BytesIO:
    """Rendert einen Schichtplan als PDF-Aushang im Querformat A4.

    ``detail``               Das Dict von ``_build_plan_detail``.
    ``weekdays``             Freigeschaltete Planungstage (0=Mo … 6=So), #371 —
                             ein abgeschalteter Tag bekommt keine Spalte.
    ``workstation_order``    Arbeitsplatznamen in der gewünschten Zeilenreihenfolge.
                             Ein Name, der hier fehlt, wird hinten angehängt statt
                             verworfen.
    ``practice_name``        Praxisname für die Kopfzeile, optional.
    ``generated_on``         Das „Stand"-Datum. Wird hereingereicht statt intern
                             ermittelt, damit die Funktion rein und prüfbar bleibt.
    ``workstation_locations`` #452: Arbeitsplatzname → Standortname (oder
                             ``None``), analog zu ``workstation_order`` vom
                             Endpunkt hereingereicht statt hier nachgeschlagen —
                             der Renderer bleibt dadurch ohne Datenbankzugriff
                             (#443). Fehlt der Parameter (z. B. ältere Aufrufer),
                             verhält sich die Funktion wie zuvor: kein Standort
                             irgendwo im Ausdruck.

                             Darstellung (Entscheidung #452): haben ALLE
                             Arbeitsplätze, die in diesem Plan tatsächlich
                             vorkommen, denselben (nicht-leeren) Standort, steht
                             er EINMAL in der Kopfzeile — der häufigste Fall
                             (eine Praxis, ein Standort, oder ein Plan je
                             Standort) bleibt billig und die schmale erste
                             Spalte unangetastet. Sonst (unterschiedliche
                             Standorte, oder ein Teil ganz ohne) steht er je
                             Zeile hinter dem Arbeitsplatznamen, z. B.
                             „Tresen (Hauptstelle)"; ein Arbeitsplatz ganz ohne
                             Standort bekommt in diesem Fall KEINEN Zusatz. Kein
                             Standort gesetzt (alle ``None``) zeigt an keiner
                             Stelle etwas.
    """
    days = sorted(d for d in weekdays if 0 <= d <= 6)
    if not days:
        days = [0, 1, 2, 3, 4]

    # ui-24: Schrift je nach Inhalt (Unicode nur wenn nötig und verfügbar)
    use_unicode = _needs_unicode(
        _detail_texts(detail, practice_name, workstation_order, workstation_locations)
    ) and _register_unicode_font()
    font_regular, font_bold = (_UNI_REGULAR, _UNI_BOLD) if use_unicode else ("Helvetica", "Helvetica-Bold")
    style_title, style_meta, style_head, style_cell, style_rowhead = _styles_for(font_regular, font_bold)

    slots = [s for s in (detail.get("slots") or []) if s.get("weekday") in days]

    # Zeilen: erst die vorgegebene Reihenfolge, dann alles, was nur in den Slots
    # vorkommt (umbenannt, gelöscht, zwischenzeitlich verschoben).
    present = []
    for s in slots:
        nm = s.get("workstation_name") or "(ohne Arbeitsplatz)"
        if nm not in present:
            present.append(nm)
    rows_order = [n for n in workstation_order if n in present]
    rows_order += [n for n in present if n not in rows_order]

    # #452: Standort auflösen — NUR über die tatsächlich in diesem Plan
    # vorkommenden Arbeitsplätze (rows_order), nicht über den ganzen
    # Mandanten-Bestand. Ein Arbeitsplatz ohne Eintrag in
    # ``workstation_locations`` (z. B. inzwischen gelöscht, siehe
    # "present"-Fallback oben) zählt als "kein Standort".
    loc_map = workstation_locations or {}
    row_locations = {n: loc_map.get(n) for n in rows_order}
    distinct_locations = set(row_locations.values())
    header_location = next(iter(distinct_locations)) if len(distinct_locations) == 1 else None

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=12 * mm, rightMargin=12 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm,
        title=f"Schichtplan {detail.get('name') or ''}".strip(),
    )

    story = [Paragraph(escape_pdf_text(detail.get("name") or "Schichtplan"), style_title)]
    # I-1 (Prüfrunde 2): fett + an erster Stelle, damit der Vermerk am
    # Schwarzen Brett sofort auffällt — kein escape_pdf_text hier, der Text
    # kommt aus _status_note() (fest verdrahtete Systemtexte), nicht von
    # Nutzereingaben.
    status_note = _status_note(detail, generated_on)
    meta_bits = [b for b in (
        f"<b>{status_note}</b>" if status_note else "",
        escape_pdf_text(practice_name) if practice_name else "",
        # #452: nur wenn ALLE Arbeitsplätze des Plans denselben (nicht-leeren)
        # Standort tragen — sonst steht er stattdessen je Zeile, siehe unten.
        f"Standort: {escape_pdf_text(header_location)}" if header_location else "",
        escape_pdf_text(detail.get("description") or ""),
        escape_pdf_text(_validity_text(detail)),
        # #607: „Im Wechsel: Woche 1 von 2 (Wochen ab …)“ — Text aus
        # shift_planning_service.rotation_label (über _build_plan_detail).
        f"<b>{escape_pdf_text(detail.get('rotation_label'))}</b>" if detail.get("rotation_label") else "",
        f"Stand: {generated_on.strftime('%d.%m.%Y')}",
    ) if b]
    story.append(Paragraph(" · ".join(meta_bits), style_meta))
    story.append(Spacer(1, 5 * mm))

    usable = landscape(A4)[0] - 24 * mm
    first = 38 * mm
    day_width = (usable - first) / len(days)
    col_widths = [first] + [day_width] * len(days)
    cell_pad = 4  # LEFTPADDING/RIGHTPADDING unten — die Zelle hat Breite − 2 × cell_pad
    text_width = day_width - 2 * cell_pad

    header = [Paragraph("Arbeitsplatz", style_head)] + [Paragraph(WEEKDAY_LABELS[d], style_head) for d in days]
    table_data = [header]
    for ws_name in rows_order:
        row_label = escape_pdf_text(ws_name)
        # #452: Standort nur in die Zeile, wenn er NICHT schon einheitlich in
        # der Kopfzeile steht — sonst würde er doppelt erscheinen. Ein
        # Arbeitsplatz ohne Standort bleibt auch im gemischten Fall ohne Zusatz.
        if header_location is None:
            row_loc = row_locations.get(ws_name)
            if row_loc:
                row_label = f"{row_label} ({escape_pdf_text(row_loc)})"
        row = [Paragraph(row_label, style_rowhead)]
        for d in days:
            row.append(_cell_paragraph([
                s for s in slots
                if (s.get("workstation_name") or "(ohne Arbeitsplatz)") == ws_name and s.get("weekday") == d
            ], text_width=text_width, cell_style=style_cell))
        table_data.append(row)

    if len(table_data) == 1:
        # Kein einziger Slot auf einem freigeschalteten Tag — table_data enthält
        # dann nur die Kopfzeile. reportlab würde daraus anstandslos eine Tabelle
        # mit einer einzigen (Kopf-)Zeile bauen (es wirft nur bei GAR keiner Zeile,
        # Table([])); eine Tabelle ohne jede Dateninformation ist aber schlicht
        # unschön zu lesen — deshalb hier bewusst ein Fließtext statt der Tabelle.
        story.append(Paragraph("Für diesen Plan sind keine Einteilungen hinterlegt.", style_cell))
    else:
        # C-1 (Prüfrunde 2): reportlab kann eine Tabellenzeile nicht über einen
        # Seitenumbruch teilen. Wird eine Zeile höher als der Rahmen (Querformat
        # A4 ≈ 515 pt) — z. B. drei Einteilungen mit je 500-Zeichen-Hinweis am
        # selben Arbeitsplatz/Tag, oder ~50 Personen in einer Einteilung —, wirft
        # ``doc.build`` sonst eine ``LayoutError`` und der Export bleibt
        # dauerhaft HTTP 500 (der Plan lässt sich nie wieder drucken). Mit
        # ``splitInRow=1`` darf reportlab EINE hohe Zeile selbst über mehrere
        # Seiten aufteilen. Siehe test_shift_plan_pdf.py::test_wide_slot_notes_do_not_crash_the_layout
        # und ::test_many_assignments_in_one_cell_do_not_crash_the_layout.
        table = Table(table_data, colWidths=col_widths, repeatRows=1, splitInRow=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3f4f6")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d1d5db")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("LEFTPADDING", (0, 0), (-1, -1), cell_pad),
            ("RIGHTPADDING", (0, 0), (-1, -1), cell_pad),
        ]))
        story.append(table)

    footer_label = (detail.get("name") or "Schichtplan")
    if len(footer_label) > 90:
        footer_label = footer_label[:89] + "…"
    doc.build(story, canvasmaker=_numbered_canvas(footer_label, font_regular))
    buf.seek(0)
    return buf
