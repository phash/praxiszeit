import type { WeekBlocks } from '../types/workBlocks';
import type { Rotation } from '../types/rotation';
import { formatBlocksText, isLegacyWeek } from './workBlocks';
import { weekMonday } from './shiftRotation';

/**
 * Format decimal hours as H:MM (e.g. 6.5 → "6:30", 0.1 → "0:06", -1.5 → "-1:30").
 *
 * F-048: NaN / non-finite guard. Several form handlers call
 * `parseFloat(e.target.value)` without defaulting empty inputs to 0, which
 * produces NaN that then leaks into setState and finally renders as
 * "NaN:NaN" on dashboard tiles. Any non-finite input is clamped to "0:00".
 */
export function formatHoursHM(hours: number): string {
  if (!Number.isFinite(hours)) {
    return '0:00';
  }
  const sign = hours < 0 ? '-' : '';
  const abs = Math.abs(hours);
  let h = Math.floor(abs);
  let m = Math.round((abs - h) * 60);
  if (m === 60) { h++; m = 0; }
  return `${sign}${h}:${String(m).padStart(2, '0')}`;
}

/**
 * Format decimal hours as "Xh Ymin" text (e.g. 8.5 → "8h 30min", 8 → "8h").
 * Same 60-minute rollover + non-finite guard as formatHoursHM. The monthly
 * journal historically duplicated this and reintroduced both bugs ("7h 60min"
 * at near-whole values; "NaNh NaNmin" on a null/NaN field).
 *
 * @param signed       prefix positive values with '+' (balance display);
 *                     negatives always get '-'. When false, positives have none.
 * @param dashForZero  render exactly 0 (and non-finite) as '–' (journal style).
 */
export function formatHoursHMText(
  hours: number,
  { signed = false, dashForZero = false }: { signed?: boolean; dashForZero?: boolean } = {},
): string {
  if (!Number.isFinite(hours)) return dashForZero ? '–' : '0h';
  if (dashForZero && hours === 0) return '–';
  const sign = hours < 0 ? '-' : signed ? '+' : '';
  const abs = Math.abs(hours);
  let h = Math.floor(abs);
  let m = Math.round((abs - h) * 60);
  if (m === 60) { h++; m = 0; }
  return m > 0 ? `${sign}${h}h ${m}min` : `${sign}${h}h`;
}

/**
 * F-048: Parse a user-entered hours string safely.
 *
 * Drop-in replacement for `parseFloat(v)` in form handlers — returns 0
 * for empty / invalid input instead of NaN.
 */
export function parseHours(value: string): number {
  const n = parseFloat(value);
  return Number.isFinite(n) ? n : 0;
}

/**
 * 'YYYY-MM-DD' → 'DD.MM.YYYY', ohne Zeitzonen-Überraschung (kein `Date`).
 * Ungültige Eingaben kommen unverändert zurück. (F091: eine Stelle für
 * Einstellungen und verkürzte Tage.)
 */
export function formatIsoDateDe(iso: string): string {
  const [y, m, d] = iso.split('-');
  if (!y || !m || !d) return iso;
  return `${d}.${m}.${y}`;
}

/** Zeitstempel (ISO, UTC) → Datum in Ortszeit 'DD.MM.YYYY'; leer/ungültig → ''. */
export function formatStampDe(iso: string | null | undefined): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });
}

const MONTHS_DE = [
  'Januar', 'Februar', 'März', 'April', 'Mai', 'Juni',
  'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember',
];

/**
 * P1.3: 'YYYY-MM' → 'Oktober 2026'. Deutsch unabhängig von der Browsersprache
 * (date-fns `format` ohne `locale: de` schrieb „October 2026"). Ungültige
 * Eingaben kommen unverändert zurück.
 */
export function formatMonthYearDe(yyyyMm: string): string {
  const match = /^(\d{4})-(\d{2})$/.exec(yyyyMm);
  if (!match) return yyyyMm;
  const month = MONTHS_DE[Number(match[2]) - 1];
  return month ? `${month} ${match[1]}` : yyyyMm;
}

/**
 * #415/#431: eine Vertragsänderung innerhalb eines Berichtszeitraums, so wie
 * `/admin/reports/monthly|weekly` sie liefert (Backend-Zwilling:
 * `schemas/reports.py::WeeklyHoursChangeInPeriod`).
 */
export interface WeeklyHoursChangeInPeriod {
  effective_from: string;
  weekly_hours: number;
  /** #431: Tagesplan-Modus — dann treiben `day_hours` das Tagessoll, nicht `weekly_hours`. */
  use_daily_schedule?: boolean;
  /** Fünf Einträge, Index 0 = Montag; `null` = kein geplanter Arbeitstag. */
  day_hours?: (number | null)[] | null;
  work_days_per_week?: number | null;
  /**
   * Abschluss-Review #431, Fund 1: Ändert diese Zeile die ARBEITSTAGE gegenüber
   * dem unmittelbar davor gültigen Zustand? Kommt vom Server, weil die Antwort
   * nur die Änderungen trägt — das Basissegment davor sieht der Bildschirm nie
   * und könnte die Frage für die ERSTE Änderung eines Zeitraums gar nicht
   * beantworten. Fehlt das Feld (Altbestand), wird nichts behauptet.
   */
  work_days_changed?: boolean;
  /** Spec 15.2: Blöcke des Segments und ob sie sich gegenüber dem vorhergehenden
   * ändern (vom Server, `calculation_service.blocks_changed`). */
  blocks?: WeekBlocks | null;
  blocks_changed?: boolean;
  /** #613: Wechsel alle N Wochen (gespeicherte Form) — dann ist `weekly_hours`
   * das Mittel über den Zyklus. */
  rotation?: Rotation | null;
}

const WEEKDAY_LABELS = ['Mo', 'Di', 'Mi', 'Do', 'Fr'];

/**
 * #613 Review H2: auf zwei Stellen kaufmännisch (ROUND_HALF_UP, weg von 0) —
 * gerundet wird die KÜRZESTE Dezimaldarstellung (`String(value)`, Zwilling von
 * Pythons `str(float)`), nicht der Binärwert: 30.125 → '30.13', 0.285 → '0.29'
 * (`toFixed` schriebe '0.28'). Exponentenschreibweise (1e-7) → wie bisher
 * `toFixed(2)`. Zwilling von `export_service._de_hours_exact`.
 */
function roundDecimalHalfUp2(value: number): string {
  const text = String(value);
  const m = /^(-?)(\d+)(?:\.(\d+))?$/.exec(text);
  if (!m) return value.toFixed(2);
  const [, sign, int, frac = ''] = m;
  const padded = `${frac}000`;
  let digits = BigInt(`${int}${padded.slice(0, 2)}`);
  if (padded[2] >= '5') digits += 1n;
  const raw = digits.toString().padStart(3, '0');
  return `${sign}${raw.slice(0, -2)}.${raw.slice(-2)}`;
}

/**
 * #431: '8,0' / '8,5' / '8,25' — verlustfreie DE-Schreibweise eines
 * Stundenwerts. Zwilling von `export_service._de_hours_exact`, und die
 * Zahlformatierung der Vertragshistorie in BEIDEN Modi.
 *
 * Wochen- und Tagesstunden sind `Numeric(4,2)`: 8,25 h ist ein realer
 * Vertragswert. Auf eine Nachkommastelle gerundet stünde hier '8,3', im Backend
 * dagegen '8,2' (Python rundet `%.1f` half-even, `toFixed` kaufmännisch) —
 * Bildschirm und Datei sagten Verschiedenes. Bei zwei Nachkommastellen rundet
 * für diesen Spaltentyp gar nichts mehr.
 *
 * Für jeden Wert mit höchstens einer Nachkommastelle — also jeden, den die
 * Spalte vor #431 überhaupt speichern konnte — ist das Ergebnis zeichengleich
 * zur früheren `toFixed(1)`-Fassung.
 *
 * Exportiert, weil auch der Wochenstunden-&-Tagesplan-Dialog jede Stundenzahl
 * so schreiben muss: er zeigt die Wochensumme, die der Server aus denselben
 * Tageswerten berechnet — eine zweite Rundungsregel dort hiesse, dass
 * Bildschirm und gespeicherte Zeile verschiedene Zahlen nennen.
 */
export function deHoursExact(value: number): string {
  if (!Number.isFinite(value)) return '?';
  let text = roundDecimalHalfUp2(value);
  if (text.endsWith('0')) text = text.slice(0, -1);
  return text.replace('.', ',');
}

/**
 * #431: der Tagesplan als Klartext — 'Mo 8,0 / Di 5,0 / Mi 4,0'. Zwilling von
 * `export_service.format_day_plan`.
 *
 * Wochentage ohne Stunden stehen nicht drin (weder `null` noch 0): ein Tag ohne
 * Soll ist kein Arbeitstag.
 *
 * Exportiert für den Wochenstunden-&-Tagesplan-Dialog (Kopfzeile + Verlauf):
 * die Verlaufszeile im Dialog und die Vertragshistorie im Bericht müssen
 * denselben Satz schreiben.
 */
export function formatDayPlan(dayHours?: (number | null)[] | null): string {
  if (!dayHours) return '';
  return WEEKDAY_LABELS.map((label, i) => {
    const hours = dayHours[i];
    if (typeof hours !== 'number' || !Number.isFinite(hours) || hours <= 0) return null;
    return `${label} ${deHoursExact(hours)}`;
  })
    .filter((part): part is string => part !== null)
    .join(' / ');
}

/**
 * #496: Tage-Anzahl eines Abwesenheitsantrags — '1 Tag', '4 Tage', '0,5 Tage'.
 *
 * Seit #496 zählt der Server die Antrags-Tage nach der Buchungsregel (Tagesplan,
 * Halbtag 0,5, halber Feiertag 0,5 — zusammen auch 0,25). Vorher kamen nur ganze
 * Zahlen, und `${days} Tage` schrieb einen Bruch mit Dezimalpunkt. Höchstens
 * zwei Nachkommastellen, deutsches Komma, Singular nur für genau einen Tag.
 */
export function formatDayCount(days: number): string {
  if (!Number.isFinite(days)) return '? Tage';
  const rounded = Math.round(days * 100) / 100;
  const text = String(rounded).replace('.', ',');
  return `${text} ${rounded === 1 ? 'Tag' : 'Tage'}`;
}

/**
 * P4.2: Zähler mit Einzahl nur bei genau 1 — pluralDe(1, 'Eintrag', 'Einträge')
 * → '1 Eintrag', pluralDe(3, …) → '3 Einträge'.
 */
export function pluralDe(n: number, singular: string, plural: string): string {
  return `${n} ${n === 1 ? singular : plural}`;
}

/**
 * P4.3: feste Nachkommastellen mit deutschem Komma — formatFixedDe(13.9, 2)
 * → '13,90', formatFixedDe(2, 1) → '2,0'. Ersatz für `toFixed(n)` in
 * Anzeige-Strings (`toFixed` schreibt den englischen Dezimalpunkt).
 */
export function formatFixedDe(n: number, digits = 1): string {
  return n.toFixed(digits).replace('.', ',');
}

/**
 * F069/F089/F100: DIE eine Dezimalzahl-Formatierung ohne Einheit — höchstens
 * zwei Nachkommastellen, keine Nullen am Ende, deutsches Komma ('30', '13,1',
 * '4,25'). `formatDayNumber` (Tage) und `specialDays.formatMaxHoursDe`
 * (Höchststunden) sind benannte Verwendungen davon; für Stundenangaben ohne
 * eigenen Zwilling (z. B. vereinbarte Monatsarbeitszeit) direkt nutzen.
 */
export function formatDecimalDe(n: number): string {
  return String(Math.round(n * 100) / 100).replace('.', ',');
}

/** #613: Summe von Stundenwerten in Millionstel (6 Stellen wie die Spalte),
 * damit 4,083333 + … nicht als Fließkomma-Rest die Anzeige verschiebt. */
export function sumHoursExact(hours: (number | null | undefined)[]): number {
  return hours.reduce<number>(
    (sum, h) => sum + (typeof h === 'number' && Number.isFinite(h) ? Math.round(h * 1_000_000) : 0), 0,
  ) / 1_000_000;
}

function isoToDe(iso: string): string {
  const [y, m, d] = iso.split('-');
  return `${d}.${m}.${y}`;
}

/** #613: eine Zykluswoche als Klartext — Blocktext, wenn die Woche mindestens
 * einen Block trägt, sonst der Tagesplan; Leerstring ohne Stunden. */
export function formatBlocksTextOrPlan(blocks: WeekBlocks | null | undefined, hours: (number | null)[] | null | undefined): string {
  return (Array.isArray(blocks) && formatBlocksText(blocks)) || formatDayPlan(hours);
}

/**
 * #613: ein Wechsel alle N Wochen als Klartext — Zwilling von
 * `export_service.format_rotation` (lange Form, WORTGLEICH):
 *
 * `Ø 30,0 h im Wechsel über 2 Wochen ab 14.12.2026: Woche 1 Mo 8,0 / … = 34,0 h, Woche 2 …`
 *
 * Je Woche der Blocktext (Woche mit mindestens einem Block) bzw. der Tagesplan;
 * eine Woche ohne Stunden heißt `Woche k frei`. Weicht der Montag der Woche 1
 * vom Montag der Woche von `start` ab (oder fehlt `start`), folgt
 * `(Woche 1 ab <Montag>)`.
 */
export function formatRotation(rotation: Rotation, weeklyHours: number, start?: string | null): string {
  let head = `Ø ${deHoursExact(weeklyHours)} h im Wechsel über ${rotation.weeks.length} Wochen`;
  if (start) head += ` ab ${isoToDe(start)}`;
  if (!start || rotation.anchor !== weekMonday(start)) head += ` (Woche 1 ab ${isoToDe(rotation.anchor)})`;
  const parts = rotation.weeks.map((week, i) => {
    const k = i + 1;
    const total = sumHoursExact(week.hours ?? []);
    const plan = formatBlocksTextOrPlan(week.blocks, week.hours);
    return plan ? `Woche ${k} ${plan} = ${deHoursExact(total)} h` : `Woche ${k} frei`;
  });
  return `${head}: ${parts.join(', ')}`;
}

/**
 * Teil A: eine Tageszahl ohne Einheit — '30', '13,1', '24,5'. Zwilling von
 * `reclamp_audit.format_days_de`. Für Texte, die die Einheit selbst nennen
 * („Urlaub 30 Tage/Jahr", „Vorschlag übernehmen (30)"); mit Einheit
 * `formatDayCount`.
 */
export function formatDayNumber(n: number): string {
  return formatDecimalDe(n);
}

/**
 * ' auf 4 Arbeitstage' — aber nur, wenn diese Änderung die Arbeitstage
 * tatsächlich verschiebt (Leerstring sonst). Zwilling von
 * `export_service._work_days_suffix`; die Kurzform („4 Tage") gibt es nur in
 * der PDF-Meta und deshalb nur dort.
 */
function workDaysSuffix(change: WeeklyHoursChangeInPeriod): string {
  if (!change.work_days_changed) return '';
  const days = change.work_days_per_week;
  if (typeof days !== 'number' || !Number.isFinite(days)) return '';
  return ` auf ${days} ${days === 1 ? 'Arbeitstag' : 'Arbeitstage'}`;
}

/**
 * #415: Vertragsänderungen eines Berichtszeitraums als Klartext.
 *
 * Der Bericht zeigt als Zahl den zu Zeitraumsbeginn gültigen Wert; wechselt die
 * Stundenzahl mitten im Monat, gilt diese Zahl nur für die erste Hälfte. Diese
 * Funktion rendert den Rest — Wortlaut und Format identisch zu
 * `export_service.format_weekly_hours_history`, damit Bildschirm und
 * Datei-Export dasselbe sagen. Der Grundsatz richtet sich nach dem Modus:
 *
 * - gleichmäßig: `ab 15.03.2026: 20,0 Std/Woche`
 * - Tagesplan (#431): `ab 01.03.2026: Mo 8,0 / Di 5,0 / Mi 4,0 = 17,0 h/Woche`
 *
 * Ändern sich im gleichmäßigen Modus die ARBEITSTAGE, werden sie zusätzlich
 * genannt: `ab 16.03.2026: 40,0 Std/Woche auf 4 Arbeitstage`. Ohne das meldete
 * die Zeile eine Änderung und nannte zweimal dieselbe Zahl — während das
 * Tagessoll (Wochenstunden ÷ Arbeitstage) in denselben Tageszeilen von 8,00 auf
 * 10,00 sprang (Abschluss-Review #431, Fund 1). Nur bei tatsächlicher Änderung,
 * damit der eingefrorene #415-Wortlaut für jeden vor #431 möglichen Fall
 * zeichengleich bleibt.
 *
 * Arbeitszeit-Blöcke (Spec 15.2) kommen NUR hinzu, wenn der Server
 * `blocks_changed` meldet (`calculation_service.blocks_changed`: Blöcke oder
 * Pausen gegenüber der vorherigen Zeile geändert); sonst bleibt der Satz
 * byte-identisch zum Grundsatz — auch wenn nach Migration 073 jede
 * Verlaufszeile dasselbe Altfenster trägt (E20). Drei Fälle:
 *
 * - neue Blöcke ERSETZEN den Grundsatz (samt Arbeitstage-Zusatz — die Blöcke
 *   nennen die Tage selbst):
 *   `ab 01.09.2026: Mo 08:00–12:00 + 15:00–18:00 (Pause 30 Min) / Di 08:00–13:00 = 11,5 h/Woche`
 * - ein Altfenster (Blöcke ohne Pausenangabe wie aus Migration 073 — kappt
 *   nur, treibt kein Soll) wird an den Grundsatz angehängt:
 *   `ab 01.09.2026: 40,0 Std/Woche · Mo 07:30–16:30 (nur Kappung)`
 * - entfernte Blöcke werden an den Grundsatz angehängt:
 *   `ab 01.10.2026: Mo 6,5 / Di 5,0 = 11,5 h/Woche · ohne Arbeitszeit-Blöcke`
 *
 * Der Bildschirm zeigt immer die Langform; die Kurzformen des Datei-Exports
 * („P30", „4 Tage") stehen nur in der PDF-Meta und deshalb nicht hier.
 *
 * Leerstring, wenn es im Zeitraum keine Änderung gab → die Aufrufer rendern
 * dann gar nichts und unveränderte Berichte sehen aus wie vorher.
 */
export function formatWeeklyHoursChanges(
  changes?: WeeklyHoursChangeInPeriod[] | null,
  base?: WeeklyHoursChangeInPeriod | null,
): string {
  // #613: gilt schon zu Beginn des Zeitraums ein Wechsel (`weekly_hours_rotation`),
  // steht er zuerst — Zwilling von `export_service.format_weekly_hours_history`.
  const head = base?.rotation ? [formatRotation(base.rotation, base.weekly_hours, base.effective_from)] : [];
  if (!changes || changes.length === 0) return head.join('; ');
  return head.concat(changes
    .map((c) => {
      // #613: ein Wechsel ersetzt den ganzen Satz (Zwilling `_format_segment_change`).
      if (c.rotation) return formatRotation(c.rotation, c.weekly_hours, c.effective_from);
      const [y, m, d] = c.effective_from.split('-');
      const prefix = `ab ${d}.${m}.${y}: `;
      let base: string | null = null;
      let suffix = '';
      if (c.use_daily_schedule) {
        const plan = formatDayPlan(c.day_hours);
        if (plan) base = `${prefix}${plan} = ${deHoursExact(c.weekly_hours)} h/Woche`;
        // Kein einziger Tageswert → gleichmäßige Formulierung statt leerem
        // Satz, und ohne Arbeitstage-Zusatz: die Arbeitstage einer Zeile ohne
        // einen einzigen Tageswert sagen nichts (Zwilling:
        // `export_service._format_segment_change_base`).
      } else {
        suffix = workDaysSuffix(c);
      }
      // Auch hier verlustfrei (nicht `toFixed(1)`): für jeden vor #431
      // speicherbaren Wert zeichengleich zu #415, und nur so sagt der
      // Bildschirm bei 38,25 h dasselbe wie der Datei-Export.
      if (base === null) base = `${prefix}${deHoursExact(c.weekly_hours)} Std/Woche${suffix}`;
      // Spec 15.2: Blöcke nur, wenn sie sich geändert haben (Befund vom
      // Server) — Zwilling von export_service._format_segment_change. Neue
      // Blöcke ersetzen den Satz, ein Altfenster und das Entfernen von Blöcken
      // werden angehängt; ohne Blockänderung bleibt der Satz byte-identisch.
      if (!c.blocks_changed) return base;
      const spans = formatBlocksText(c.blocks);
      if (!spans) return `${base} · ohne Arbeitszeit-Blöcke`;
      if (isLegacyWeek(c.blocks)) return `${base} · ${spans} (nur Kappung)`;
      return `${prefix}${spans} = ${deHoursExact(c.weekly_hours)} h/Woche`;
    })
    ).join('; ');
}

/**
 * #382: Null-safe "HH:MM" from a backend time string ("HH:MM:SS").
 *
 * A clocked-in (running) TimeEntry has `end_time === null` (the column is
 * nullable). Calling `entry.end_time.substring(0, 5)` on such a row threw
 * `Cannot read properties of null` in the Admin-Dashboard detail view →
 * ErrorBoundary white-screen ("Etwas ist schiefgelaufen") for any employee
 * currently clocked in. This returns `fallback` for null/undefined instead.
 */
export function formatClockTime(
  value: string | null | undefined,
  fallback = '–',
): string {
  return value ? value.substring(0, 5) : fallback;
}

/**
 * antrag-10: TT.MM.JJJJ aus einem ISO-Datum (Mittag statt Mitternacht, damit die
 * Zeitzone den Tag nicht verschiebt). Fehlt das Datum oder ist es ungültig,
 * kommt „–“ statt einer RangeError, die die ganze Seite leert.
 */
export function formatDateDE(iso?: string | null): string {
  if (!iso) return '–';
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) return '–';
  // Kalenderprüfung ohne Rollover (30.02. → ungültig statt 02.03.).
  const probe = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])));
  if (probe.getUTCFullYear() !== Number(m[1]) || probe.getUTCMonth() !== Number(m[2]) - 1 || probe.getUTCDate() !== Number(m[3])) return '–';
  return formatIsoDateDe(iso);
}

/**
 * antrag-10: Abwesenheitsstunden eines Antrags als „H:MM h“; `null` bei fehlendem
 * Wert (Antrag mit Start-/Endzeit statt Stunden) — dann keine Zeile anzeigen.
 */
export function formatAbsenceHoursHM(hours?: number | null): string | null {
  if (hours === null || hours === undefined || !Number.isFinite(hours)) return null;
  return `${formatHoursHM(hours)} h`;
}
