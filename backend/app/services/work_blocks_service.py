"""Arbeitszeit-Blöcke (Spec 2026-10-08, Abschnitt 3): kanonische JSON-Form.

Kanonisch für ``working_hours_changes.blocks`` und ``users.work_blocks``: eine
Liste aus genau fünf Einträgen (Index 0 = Montag … 4 = Freitag), je
``{"blocks": [{"start": "HH:MM", "end": "HH:MM"}, …], "pause_minutes": int | None}``.

Reine Funktionen ohne Datenbank. Gelesen werden auch Altzeilen aus Migration 073
(``07:37``, Platzhalter ``00:00``/``23:59``, ``pause_minutes`` None) — die
STRENGE Prüfung (5-Minuten-Raster, höchstens drei Blöcke, Pause < Σ) gehört in
die Schreibschemas (PR3), nie hierher: ein Lesepfad, der Altwerte ablehnt,
machte den Login einer Person mit Altfenster zu HTTP 500 (E29).
"""
from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN
from typing import Any, NamedTuple, Optional

WEEKDAY_LABELS = ("Mo", "Di", "Mi", "Do", "Fr")
# Spec 3.4, Regel „genau 5 Einträge" — eine Quelle für Lese-/Schreibprüfung und die
# 422/``blocked_reason`` bei falscher Form an der Wurzel (``admin_users._block_root_error``).
# Frontend-Zwilling: ``utils/workBlocks.ts::validateWeekBlocks`` (wortgleich).
WEEK_SHAPE_TEXT = "Arbeitszeit-Blöcke: genau fünf Wochentage (Mo–Fr) erwartet."
_LAST_MINUTE = 23 * 60 + 59


class ParsedWeek(NamedTuple):
    blocks: tuple   # 5 × tuple[(start_min, end_min), …], je Tag sortiert
    pauses: tuple   # 5 × Optional[int]; None = Altzeile (Soll nicht aus Blöcken)


def hhmm_to_minutes(value: str) -> int:
    """``"HH:MM"`` → Minuten seit Mitternacht (00:00–23:59).

    Nur ASCII-Ziffern: ``str.isdigit()`` ist auch für Vollbreiten- und
    arabisch-indische Ziffern wahr (``"０８:００"`` → 480), der Frontend-Zwilling
    lehnt sie ab — ein so gespeicherter Wert wäre im Editor nicht lesbar."""
    if not isinstance(value, str) or not value.isascii() or len(value) != 5 or value[2] != ":":
        raise ValueError(f"Uhrzeit {value!r} nicht im Format HH:MM")
    hh, mm = value[:2], value[3:]
    if not (hh.isdigit() and mm.isdigit()):
        raise ValueError(f"Uhrzeit {value!r} nicht im Format HH:MM")
    hours, minutes = int(hh), int(mm)
    if hours > 23 or minutes > 59:
        raise ValueError(f"Uhrzeit {value!r} außerhalb 00:00–23:59")
    return hours * 60 + minutes


def minutes_to_hhmm(minutes: int) -> str:
    if not 0 <= minutes <= _LAST_MINUTE:
        raise ValueError(f"Minutenwert {minutes} außerhalb des Tages")
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def parse_week_blocks(raw: Any) -> Optional[ParsedWeek]:
    """Kanonische JSON-Woche → :class:`ParsedWeek`.

    ``None`` und eine Woche mit fünf leeren Tagen ergeben ``None`` (Spec 3.3:
    beides heißt „keine Blöcke" — sonst entstünden Scheinänderungen)."""
    if raw is None:
        return None
    if not isinstance(raw, list) or len(raw) != 5:
        raise ValueError(WEEK_SHAPE_TEXT)
    all_blocks, pauses = [], []
    for idx, day in enumerate(raw):
        label = WEEKDAY_LABELS[idx]
        if not isinstance(day, dict) or not isinstance(day.get("blocks", []), list):
            raise ValueError(f"{label}: Tag nicht in der Form {{blocks, pause_minutes}}.")
        day_blocks = []
        for block in day.get("blocks") or []:
            try:
                start = hhmm_to_minutes(block["start"])
                end = hhmm_to_minutes(block["end"])
            except (KeyError, TypeError) as exc:
                raise ValueError(f"{label}: Block ohne start/end.") from exc
            if start >= end:
                raise ValueError(f"{label}: Beginn muss vor dem Ende liegen.")
            day_blocks.append((start, end))
        day_blocks.sort()
        for (_, end_a), (start_b, _) in zip(day_blocks, day_blocks[1:]):
            if start_b < end_a:
                raise ValueError(f"{label}: Blöcke überlappen.")
        pause = day.get("pause_minutes")
        if pause is not None and (isinstance(pause, bool) or not isinstance(pause, int) or pause < 0):
            raise ValueError(f"{label}: Pause muss eine ganze Zahl ≥ 0 sein.")
        all_blocks.append(tuple(day_blocks))
        pauses.append(pause)
    if not any(all_blocks):
        return None
    return ParsedWeek(tuple(all_blocks), tuple(pauses))


def is_readable_week(raw: Any) -> bool:
    """Liest der Resolver diese Woche? ``False`` nur bei strukturell kaputtem
    JSON (nur per Hand in der Datenbank erzeugbar); Altwerte aus Migration 073
    und ``None`` sind lesbar. Für Leseschemas, die den gespeicherten Wert
    ausgeben (Gesamtreview B3)."""
    try:
        parse_week_blocks(raw)
    except ValueError:
        return False
    return True


def week_blocks_to_json(blocks: Optional[tuple], pauses: Optional[tuple]) -> Optional[list]:
    """Umkehrung von :func:`parse_week_blocks` — ``None`` bleibt ``None``."""
    if blocks is None:
        return None
    return [
        {
            "blocks": [{"start": minutes_to_hhmm(s), "end": minutes_to_hhmm(e)} for s, e in day],
            "pause_minutes": pause,
        }
        for day, pause in zip(blocks, pauses)
    ]


def is_legacy_week(parsed: Optional[ParsedWeek]) -> bool:
    """Spec 3.3: eine Zeile mit mindestens einem ``pause_minutes`` None ist eine
    Altzeile (Fenster aus Migration 073 — kappt, treibt kein Soll)."""
    return parsed is not None and any(p is None for p in parsed.pauses)


HOURS_FIELDS = ("hours_monday", "hours_tuesday", "hours_wednesday", "hours_thursday", "hours_friday")


# #592 (Migration 078): Skala der Soll-Stunden aus Blöcken — dieselbe wie
# ``TimeEntry.net_hours``, damit ein genau nach Plan gestempelter Tag Saldo 0
# ergibt (08:00–12:05 → 4.083333 auf beiden Seiten).
SOLL_SCALE = Decimal("0.000001")


def minutes_to_soll_hours(minutes: int) -> Decimal:
    """Ganze Minuten → Stunden auf ``SOLL_SCALE`` (ROUND_HALF_EVEN). Auch von
    Migration 078 benutzt (dort als Kopie, Migrationen importieren keine App)."""
    return (Decimal(int(minutes)) / Decimal(60)).quantize(SOLL_SCALE, ROUND_HALF_EVEN)


def derive_targets(week_blocks: list) -> dict:
    """Spec 4.1 — DIE eine Soll-Ableitung aus NEUEN Blöcken (``pause_minutes`` int).

    Erwartet die bereits validierte kanonische JSON-Woche (``validate_week_blocks``).
    Tagessoll = (Σ Blockdauer − Pause) / 60, minutengenau auf
    ``SOLL_SCALE`` (0,000001, #592/Migration 078 — vorher 0,01);
    ``weekly_hours`` = Σ dieser Tageswerte. Genutzt von
    ``WorkingHoursChangeCreate`` und ``UserCreate``; Frontend-Zwilling
    ``utils/workBlocks.ts::deriveTargets`` (wortgleiche Testfälle)."""
    hours = []
    for day in week_blocks:
        blocks = day.get("blocks") or []
        total = sum(hhmm_to_minutes(b["end"]) - hhmm_to_minutes(b["start"]) for b in blocks)
        net = total - int(day.get("pause_minutes") or 0) if blocks else 0
        hours.append(minutes_to_soll_hours(net))
    derived = dict(zip(HOURS_FIELDS, hours))
    derived.update(
        weekly_hours=sum(hours, Decimal("0")),
        work_days_per_week=sum(1 for d in week_blocks if d.get("blocks")),
        use_daily_schedule=True,
    )
    return derived


def changed_weekdays(old_blocks: Optional[tuple], new_blocks: Optional[tuple],
                     old_pauses: Optional[tuple] = None, new_pauses: Optional[tuple] = None) -> list:
    """Spec 9.1: Wochentage (0 = Mo … 4 = Fr), deren Anrechnung sich zwischen dem
    alten und dem neuen Snapshot ändern kann — verglichen werden die Blocklisten
    OHNE Pause (eine reine Pausenänderung kappt nichts neu).

    Ein LEERER Tag hat seit 1.21 zwei Bedeutungen (``work_window_service.credit_blocks``):
    ohne Blöcke im Snapshot bzw. in einer Altzeile (ein ``pause_minutes`` None)
    wird er nicht gekappt, in einer Woche des Blockmodells zählt er 0 h. Wechselt
    ein leerer Tag zwischen beiden, ist er geändert (Release-Review 1.21, Fund 0)."""
    def days(blocks, pauses):
        if blocks is None:
            return (None,) * 5
        legacy = any(p is None for p in (pauses or ()))
        return tuple(None if (legacy and not day) else tuple(day) for day in blocks)

    old, new = days(old_blocks, old_pauses), days(new_blocks, new_pauses)
    return [i for i in range(5) if old[i] != new[i]]


def blocks_text(blocks: tuple, pauses: Optional[tuple], *, compact: bool) -> str:
    """Blöcke als Klartext, nur Tage mit Blöcken.

    lang (Dashboard-Hinweis, Berichtstext 15.2):
    ``Mo 08:00–12:00 + 15:00–18:00 (Pause 30 Min) / Di 08:00–13:00``;
    kurz (Sammelzeile „Vertrag:", PDF-Kurzform 15.2):
    ``Mo 08:00–12:00+15:00–18:00 P30 / Di 08:00–13:00``.
    „Pause" nur bei Pause > 0; Altzeilen (Pause ``None``) ohne Pausenangabe."""
    parts = []
    for idx, day in enumerate(blocks or ()):
        if not day:
            continue
        spans = [f"{minutes_to_hhmm(s)}–{minutes_to_hhmm(e)}" for s, e in day]
        pause = pauses[idx] if pauses else None
        if compact:
            text = "+".join(spans) + (f" P{pause}" if pause else "")
        else:
            text = " + ".join(spans) + (f" (Pause {pause} Min)" if pause else "")
        parts.append(f"{WEEKDAY_LABELS[idx]} {text}")
    return " / ".join(parts)


def _hm(minutes: int) -> str:
    """Stunden als ``H:MM`` wie ``work_window_service._hm`` und der Frontend-Zwilling
    ``formatHoursHM`` — hier eigenständig, weil dieses Modul die unterste Schicht ist
    (``calculation_service`` → ``work_window_service`` importieren es; ein Import in
    die Gegenrichtung wäre zirkulär)."""
    return f"{minutes // 60}:{minutes % 60:02d}"


def _stretches(spans: list) -> list:
    """Zusammenhängende Arbeitsstrecken: Blöcke mit einer Lücke unter 15 Minuten
    gelten als eine Strecke (§ 4 ArbZG: Pausenabschnitte ab 15 Minuten)."""
    merged = []
    for start, end in spans:
        if merged and start - merged[-1][1] < 15:
            merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
    return merged


def block_break_notices(week: Optional[list], grace: int, *, exempt: bool) -> list:
    """Spec P9 — nicht blockierende Plan-Hinweise aus dem GANZEN Tagesplan.

    (a) § 4: geplante Arbeit = Σ Blöcke − Pause, Bedarf 30 bzw. 45 Min; geplante
        Pausen = Pause (nur ab 15 Min, § 4 Satz 2) + Σ ROHE Lücken ≥ 15 Min; bei
        Pause unter 15 Min zusätzlich eine Strecke ohne Lücke ≥ 15 Min über 6 h.
    (b) Eine Lücke ≤ 2 × aktueller Puffer verschwindet in der Anrechnung.
    (c) § 3: Tagessoll > 10 h (geplanter Verstoß), > 8 h (24-Wochen-Schnitt),
        Wochensoll > 48 h.
    ``exempt`` (§ 18 ArbZG) unterdrückt (a) und (c). Erwartet eine gültige neue
    Woche (``validate_week_blocks``); ``None`` und Altzeilen (eine Pause ``None``,
    Spec 3.3/4.4 — kappen nur, treiben kein Soll) → keine Hinweise. Nie ein 422:
    die Prüfung beim Erfassen bleibt abschließend."""
    notices: list = []
    if not week or any(day.get("pause_minutes") is None for day in week):
        return notices
    weekly_net = 0
    for idx, day in enumerate(week):
        spans = sorted(
            (hhmm_to_minutes(b["start"]), hhmm_to_minutes(b["end"])) for b in day.get("blocks") or []
        )
        if not spans:
            continue
        label = WEEKDAY_LABELS[idx]
        pause = int(day.get("pause_minutes") or 0)
        net = sum(end - start for start, end in spans) - pause
        weekly_net += net
        gaps = [(spans[i][1], spans[i + 1][0]) for i in range(len(spans) - 1)]
        if not exempt:
            need = 45 if net > 9 * 60 else 30 if net > 6 * 60 else 0
            # § 4 Satz 2 / A-M2, wie ``break_validation_service.daily_break_figures``:
            # eine Pause unter 15 Minuten ist kein Pausenabschnitt — die harte Prüfung
            # beim Erfassen zählt sie nicht (bzw. lehnt sie ab). Das Tagessoll ``net``
            # bleibt Σ Blöcke − Pause (4.1); nur der § 4-Vergleich lässt sie weg.
            counted_pause = pause if pause >= 15 else 0
            planned = counted_pause + sum(ge - gs for gs, ge in gaps if ge - gs >= 15)
            if need and planned < need:
                notices.append(
                    f"{label}: geplant {_hm(net)} h Arbeit, eingeplante Pausen {planned} Min – "
                    f"nach § 4 ArbZG sind mindestens {need} Minuten nötig."
                )
            elif counted_pause == 0:
                for start, end in _stretches(spans):
                    if end - start > 6 * 60:
                        notices.append(
                            f"{label}: geplant mehr als 6 Stunden am Stück ohne Lücke von mindestens "
                            f"15 Minuten ({minutes_to_hhmm(start)}–{minutes_to_hhmm(end)}) – nach § 4 ArbZG "
                            f"ist spätestens nach 6 Stunden eine Pause nötig."
                        )
                        break
        for gs, ge in gaps:
            if ge - gs <= 2 * grace:
                notices.append(
                    # Wortlaut zusammenhängend halten — das Doku-Gate (PR4) sucht ihn per grep.
                    f"{label}: Die Lücke {minutes_to_hhmm(gs)}–{minutes_to_hhmm(ge)} "
                    f"ist nicht länger als der doppelte Puffer ({grace} Min) und wird vollständig angerechnet. "
                    f"Eine geplante Pause bitte als „Pause innerhalb der Blöcke“ erfassen."
                )
        if not exempt:
            if net > 10 * 60:
                # Erfassen von Hand (MA, Admin, Antrag) verlangt über 10 h eine Begründung (422);
                # das Ausstempeln schließt den Eintrag und meldet nur DAILY_HOURS_HARD
                # (Review R2-b in time_entries.clock_out) — der Text verspricht keine
                # Sperre, die es dort nicht gibt.
                notices.append(
                    f"{label}: Tagessoll {_hm(net)} h – geplanter Verstoß gegen § 3 ArbZG; ein Eintrag "
                    f"nach diesem Plan braucht beim Erfassen von Hand eine Begründung und wird beim Ausstempeln als Verstoß gemeldet."
                )
            elif net > 8 * 60:
                notices.append(
                    f"{label}: Tagessoll {_hm(net)} h – mehr als 8 Stunden sind nur zulässig, wenn im "
                    f"Durchschnitt von 24 Wochen 8 Stunden je Werktag nicht überschritten werden (§ 3 ArbZG)."
                )
    if not exempt and weekly_net > 48 * 60:
        notices.append(f"Wochensoll {_hm(weekly_net)} h – mehr als 48 Stunden je Woche (§ 3 ArbZG).")
    return notices


# ---------------------------------------------------------------------------
# #613: Wechsel alle N Wochen (``working_hours_changes.rotation``, Migration 080)
# ---------------------------------------------------------------------------

ROTATION_TEXT = "Wechsel: Form {anchor, weeks} mit 2–12 Wochen erwartet."
# Bezugsmontag des Wirkungsvergleichs (``rotation_key``): ein um ganze Zyklen
# verschobener Stichtag ergibt denselben Schlüssel.
_ROTATION_REFERENCE_MONDAY = date(2000, 1, 3)


class RotationWeek(NamedTuple):
    day_hours: tuple          # 5 × Decimal (Mo–Fr), auch im Blockmodus gefüllt
    blocks: Optional[tuple]   # Schedule-Format oder None (Tagesmodus)
    pauses: Optional[tuple]


class Rotation(NamedTuple):
    anchor: date              # Montag der Woche 1
    weeks: tuple              # N × RotationWeek


def _rotation_hours(raw: Any) -> tuple:
    if not isinstance(raw, list) or len(raw) != 5:
        raise ValueError(ROTATION_TEXT)
    out = []
    for value in raw:
        # Nicht endlich (NaN/∞) oder außerhalb des Tages: per Hand in der DB erzeugt
        # — ``quantize`` würfe sonst ``InvalidOperation`` (kein ValueError → 500).
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 24:
            raise ValueError(ROTATION_TEXT)
        out.append(Decimal(str(value)).quantize(SOLL_SCALE, ROUND_HALF_EVEN))
    return tuple(out)


def parse_rotation(raw: Any) -> Optional[Rotation]:
    """JSON → :class:`Rotation` (``None`` bleibt ``None``). Lesend nur strukturell
    geprüft (Muster ``parse_week_blocks``); die strengen Regeln (gleicher Modus,
    ≤ 60 h, Blockraster) prüft das Schreibschema. ``ValueError`` bei kaputtem JSON.

    Eine Blockwoche ganz ohne Blöcke bleibt eine Blockwoche (fünf leere Tage,
    0 h angerechnet) — anders als ``parse_week_blocks``, wo fünf leere Tage
    „keine Blöcke" heißen: im Wechsel ist die freie Woche Teil des Vertrags."""
    if raw is None:
        return None
    if not isinstance(raw, dict) or not isinstance(raw.get("weeks"), list):
        raise ValueError(ROTATION_TEXT)
    try:
        anchor = date.fromisoformat(raw.get("anchor"))
    except (TypeError, ValueError) as exc:
        raise ValueError(ROTATION_TEXT) from exc
    if anchor.weekday() != 0:
        raise ValueError(ROTATION_TEXT)
    weeks_raw = raw["weeks"]
    if not 2 <= len(weeks_raw) <= 12:
        raise ValueError(ROTATION_TEXT)
    weeks = []
    for week in weeks_raw:
        if not isinstance(week, dict):
            raise ValueError(ROTATION_TEXT)
        hours = _rotation_hours(week.get("hours"))
        blocks_raw = week.get("blocks")
        if blocks_raw is None:
            weeks.append(RotationWeek(hours, None, None))
            continue
        parsed = parse_week_blocks(blocks_raw)
        if parsed is None:  # fünf leere Tage: freie Blockwoche
            pauses = tuple(d.get("pause_minutes") if isinstance(d, dict) else 0 for d in blocks_raw)
            parsed = ParsedWeek(((),) * 5, tuple(0 if p is None else p for p in pauses))
        weeks.append(RotationWeek(hours, parsed.blocks, parsed.pauses))
    return Rotation(anchor, tuple(weeks))


def rotation_to_json(rot: Optional[Rotation]) -> Optional[dict]:
    """Umkehrung von :func:`parse_rotation`; ``hours`` als Zahlen mit 6 Stellen."""
    if rot is None:
        return None
    return {
        "anchor": rot.anchor.isoformat(),
        "weeks": [
            {"hours": [float(h) for h in w.day_hours],
             "blocks": None if w.blocks is None else week_blocks_to_json(w.blocks, w.pauses)}
            for w in rot.weeks
        ],
    }


def rotation_week_index(rot: Rotation, d: date) -> int:
    from app.services.rotation_service import rotation_week_of
    return rotation_week_of(rot.anchor, len(rot.weeks), d)


def rotation_key(rot: Optional[Rotation]) -> Optional[tuple]:
    """Vergleich nach WIRKUNG (Spec „Schreibweg"): kleinste Periode, Wochen auf
    einen festen Bezugsmontag gedreht. Ein um ganze Zyklen verschobener Stichtag
    und ``[A, B, A, B]`` statt ``[A, B]`` sind damit gleich."""
    if rot is None:
        return None
    from app.services.rotation_service import rotation_week_of
    weeks = tuple((w.day_hours, w.blocks, w.pauses if w.blocks is not None else None) for w in rot.weeks)
    n = len(weeks)
    period = next(p for p in range(1, n + 1) if n % p == 0 and all(weeks[i] == weeks[i % p] for i in range(n)))
    start = rotation_week_of(rot.anchor, period, _ROTATION_REFERENCE_MONDAY)
    return (period, tuple(weeks[(start + i) % period] for i in range(period)))


def hours_week_notices(hours: list, *, exempt: bool) -> list:
    """#613: § 3-Plan-Hinweise einer Woche im Tagesmodus (Wechsel nach Tagen) —
    dieselben Grenzen und Wortlaute wie der § 3-Teil von :func:`block_break_notices`
    (Tagessoll > 10 h / > 8 h, Wochensoll > 48 h); Pausen kennt der Tagesmodus nicht."""
    notices: list = []
    if exempt:
        return notices
    weekly_net = 0
    for idx, value in enumerate(hours):
        net = int(round(float(value or 0) * 60))
        weekly_net += net
        label = WEEKDAY_LABELS[idx]
        if net > 10 * 60:
            notices.append(
                f"{label}: Tagessoll {_hm(net)} h – geplanter Verstoß gegen § 3 ArbZG; ein Eintrag "
                f"nach diesem Plan braucht beim Erfassen von Hand eine Begründung und wird beim Ausstempeln als Verstoß gemeldet."
            )
        elif net > 8 * 60:
            notices.append(
                f"{label}: Tagessoll {_hm(net)} h – mehr als 8 Stunden sind nur zulässig, wenn im "
                f"Durchschnitt von 24 Wochen 8 Stunden je Werktag nicht überschritten werden (§ 3 ArbZG)."
            )
    if weekly_net > 48 * 60:
        notices.append(f"Wochensoll {_hm(weekly_net)} h – mehr als 48 Stunden je Woche (§ 3 ArbZG).")
    return notices


def rotation_to_input(rot: Rotation) -> dict:
    """#613: der Wechsel als Anlege-Body (``reset_body``): Tageswochen mit
    ``hours``, Blockwochen nur mit ``blocks`` (die Stunden leitet der Server ab)."""
    return {
        "anchor": rot.anchor.isoformat(),
        "weeks": [
            {"hours": [float(h) for h in w.day_hours]} if w.blocks is None
            else {"blocks": week_blocks_to_json(w.blocks, w.pauses)}
            for w in rot.weeks
        ],
    }
