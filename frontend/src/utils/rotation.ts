// #613: Soll-Arbeitszeit im Wechsel alle N Wochen — reine Rechenhelfer für
// Dialog, Vertragsverlauf, „Meine Arbeitszeit" und Teamübersicht. Geschrieben
// wird nur über den Dialog „Arbeitszeit anpassen…" (Server leitet Mittel und
// Stunden selbst ab); diese Werte sind Anzeige und Vergleich.
import type { Rotation } from '../types/rotation';
import { addWeeks, rotationWeekOf, weekMonday } from './shiftRotation';
import { blocksOf } from './workBlocks';
import { sumHoursExact } from './formatters';

export { ROTATION_MAX_WEEKS, ROTATION_MIN_WEEKS } from './shiftRotation';

/** Grundanspruch, auf dem der Urlaubsvorschlag im Wechsel beruht (5-Tage-Woche). */
export const ROTATION_BASE_VACATION_DAYS = 30;
const MAX_VACATION_DAYS = 50;

/** Fester Bezugsmontag des Vergleichs nach Wirkung (= `work_blocks_service._ROTATION_REFERENCE_MONDAY`). */
const REFERENCE_MONDAY = '2000-01-03';

/** Stundensumme je Zykluswoche. */
export function rotationWeekSums(rot: Rotation): number[] {
  return rot.weeks.map((w) => sumHoursExact(w.hours ?? []));
}

/** Mittel der Wochenstunden über den Zyklus (6 Stellen wie der Server). */
export function rotationMean(rot: Rotation): number {
  if (rot.weeks.length === 0) return 0;
  return Math.round((sumHoursExact(rotationWeekSums(rot)) / rot.weeks.length) * 1_000_000) / 1_000_000;
}

/** Mittel je Wochentag (Mo–Fr) über den Zyklus. */
export function rotationDayMeans(rot: Rotation): number[] {
  const n = rot.weeks.length || 1;
  return [0, 1, 2, 3, 4].map((i) => Math.round(
    (sumHoursExact(rot.weeks.map((w) => w.hours?.[i] ?? 0)) / n) * 1_000_000,
  ) / 1_000_000);
}

/** Mittlere Zahl der Tage mit Stunden je Zykluswoche (z. B. 4,5). */
export function meanCycleDays(rot: Rotation): number {
  if (rot.weeks.length === 0) return 0;
  const days = rot.weeks.reduce((sum, w) => sum + (w.hours ?? []).filter((h) => h > 0).length, 0);
  return days / rot.weeks.length;
}

/** Arbeitstage der Zeile wie der Server: kaufmännisch gerundetes Mittel, mindestens 1. */
export function rotationWorkDays(rot: Rotation): number {
  return Math.max(1, Math.round(meanCycleDays(rot)));
}

/** Urlaubsvorschlag im Wechsel: 30 × mittlere Zyklustage ÷ 5, auf 0,1 Tage, höchstens 50. */
export function rotationEntitlementSuggestion(rot: Rotation): number {
  const raw = (ROTATION_BASE_VACATION_DAYS * meanCycleDays(rot)) / 5;
  return Math.min(MAX_VACATION_DAYS, Math.round(raw * 10) / 10);
}

/** #613 Review H1/M4: ein vollständiges, gültiges Datum `JJJJ-MM-TT` (1900–2999) —
 * unfertige Eingaben im Datumsfeld („0002-12-16", leer) zählen nicht. */
export function isPlausibleIsoDate(iso: string | null | undefined): iso is string {
  if (typeof iso !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return false;
  const [y, m, d] = iso.split('-').map(Number);
  if (y < 1900 || y > 2999) return false;
  const dt = new Date(Date.UTC(y, m - 1, d));
  return dt.getUTCFullYear() === y && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d;
}

/** Die nächsten `count` Wochen ab der Woche von `from`: Montag und Zykluswoche (0-basiert). */
export function upcomingRotationWeeks(
  anchor: string, n: number, from: string, count = 6,
): { monday: string; week: number }[] {
  const start = weekMonday(from);
  return Array.from({ length: count }, (_, i) => {
    const monday = addWeeks(start, i);
    return { monday, week: rotationWeekOf(anchor, n, monday) };
  });
}

/** Vergleich nach WIRKUNG wie `work_blocks_service.rotation_key`: kleinste
 * Periode, Wochen auf einen festen Bezugsmontag gedreht — ein um ganze Zyklen
 * verschobener Stichtag und `[A, B, A, B]` statt `[A, B]` sind gleich. Stunden
 * auf 0,01 h wie `comparableSnapshot`. */
export function rotationKey(rot: Rotation | null | undefined): string | null {
  if (!rot || rot.weeks.length === 0) return null;
  const weeks = rot.weeks.map((w) => JSON.stringify(
    Array.isArray(w.blocks)
      ? ['b', w.blocks.map((d) => [blocksOf(d).map((b) => [b.start, b.end]), d?.pause_minutes ?? null])]
      : ['h', (w.hours ?? []).map((h) => Math.round(h * 100) / 100)],
  ));
  const n = weeks.length;
  let period = n;
  for (let p = 1; p <= n; p += 1) {
    if (n % p === 0 && weeks.every((w, i) => w === weeks[i % p])) { period = p; break; }
  }
  // Unfertiger Stichtag (Eingabe läuft): kein Drehen, nie ein RangeError.
  const start = isPlausibleIsoDate(rot.anchor) ? rotationWeekOf(weekMonday(rot.anchor), period, REFERENCE_MONDAY) : 0;
  return JSON.stringify([period, Array.from({ length: period }, (_, i) => weeks[(start + i) % period])]);
}
