/**
 * #607: Schichtpläne im Wechsel (alle N Wochen) — Frontend-Zwilling von
 * `backend/app/services/shift_planning_service.py` (`is_plan_active_on`,
 * `rotation_next_weeks`, `rotation_label`). Gleiche Falltabelle:
 * `shiftRotationCases.ts` = `backend/tests/shift_rotation_cases.py`.
 *
 * Regel: ein Plan gilt am Tag d, wenn er eingeschaltet ist (manuell oder
 * Datumsfenster) UND — mit Rhythmus — `floor((d − Stichtag) / 7 Tage) mod N == k`
 * (mod nie negativ, auch vor dem Stichtag). Bewusst NICHT gerade/ungerade KW:
 * 2026 hat 53 ISO-Wochen.
 *
 * Alle Daten sind ISO-Strings `YYYY-MM-DD` (lokales Datum, ohne Zeitzone).
 */

export const ROTATION_MIN_WEEKS = 2;
export const ROTATION_MAX_WEEKS = 12;

export interface RotationFields {
  rotation_weeks?: number | null;
  rotation_position?: number | null;
  rotation_anchor_date?: string | null;
}

export interface ActivationFields extends RotationFields {
  is_active: boolean;
  active_from_date: string | null;
  active_until_date: string | null;
}

const DAY_MS = 86_400_000;

function toDayNumber(iso: string): number {
  const [y, m, d] = iso.split('-').map(Number);
  return Math.round(Date.UTC(y, m - 1, d) / DAY_MS);
}

function fromDayNumber(n: number): string {
  return new Date(n * DAY_MS).toISOString().slice(0, 10);
}

/** Montag der Woche von `iso` (der Server normiert den Stichtag darauf). */
export function weekMonday(iso: string): string {
  const n = toDayNumber(iso);
  // 1970-01-01 war ein Donnerstag → (n + 3) mod 7 = 0 am Montag
  const weekday = (((n + 3) % 7) + 7) % 7;
  return fromDayNumber(n - weekday);
}

export function addWeeks(iso: string, weeks: number): string {
  return fromDayNumber(toDayNumber(iso) + weeks * 7);
}

/** Position (0 … n−1) der Woche von `day` im Zyklus ab `anchor`. */
export function rotationWeekOf(anchor: string, n: number, day: string): number {
  const weeks = Math.floor((toDayNumber(day) - toDayNumber(anchor)) / 7);
  return ((weeks % n) + n) % n;
}

export function isInRotationWeek(plan: RotationFields, day: string): boolean {
  const n = plan.rotation_weeks;
  if (n == null) return true;
  if (plan.rotation_anchor_date == null || plan.rotation_position == null) return false;
  return rotationWeekOf(plan.rotation_anchor_date, n, day) === plan.rotation_position;
}

/** Eingeschaltet (manuell oder Fenster), ohne Rhythmus — `is_plan_in_force_on`. */
export function isPlanInForceOn(plan: ActivationFields, day: string): boolean {
  if (plan.is_active) return true;
  const { active_from_date: from, active_until_date: until } = plan;
  if (from == null && until == null) return false;
  return (from == null || from <= day) && (until == null || until >= day);
}

/** Gilt der Plan am Tag `day`? — `is_plan_active_on`. */
export function isPlanActiveOn(plan: ActivationFields, day: string): boolean {
  return isPlanInForceOn(plan, day) && isInRotationWeek(plan, day);
}

/** Die nächsten `count` Wechselwochen (Montage) ab der Woche von `day`, reiner Rhythmus. */
export function nextRotationWeeks(plan: RotationFields, day: string, count = 3): string[] {
  const n = plan.rotation_weeks;
  if (n == null || plan.rotation_anchor_date == null || plan.rotation_position == null) return [];
  const monday = weekMonday(day);
  const offset = (((plan.rotation_position - rotationWeekOf(plan.rotation_anchor_date, n, monday)) % n) + n) % n;
  const first = addWeeks(monday, offset);
  return Array.from({ length: count }, (_, i) => addWeeks(first, n * i));
}

function deDate(iso: string): string {
  const [y, m, d] = iso.split('-');
  return `${d}.${m}.${y}`;
}

/**
 * Vermerk „Im Wechsel: Woche 1 von 2 (Wochen ab 14.12.2026, 28.12.2026, 11.01.2027)“ —
 * wortgleich mit `shift_planning_service.rotation_label` (Server liefert ihn als
 * `rotation_label`; dieser Zwilling dient Tests und der Dialog-Vorschau).
 */
export function rotationLabel(plan: RotationFields, day: string): string | null {
  if (plan.rotation_weeks == null || plan.rotation_position == null) return null;
  const weeks = nextRotationWeeks(plan, day).map(deDate).join(', ');
  return `Im Wechsel: Woche ${plan.rotation_position + 1} von ${plan.rotation_weeks} (Wochen ab ${weeks})`;
}

/** ISO-Kalenderwoche (1–53) des Tages. */
export function isoWeekNumber(iso: string): number {
  const n = toDayNumber(iso);
  const weekday = (((n + 3) % 7) + 7) % 7; // 0 = Montag
  const thursday = n - weekday + 3;
  const year = new Date(thursday * DAY_MS).getUTCFullYear();
  const jan1 = Math.round(Date.UTC(year, 0, 1) / DAY_MS);
  return Math.floor((thursday - jan1) / 7) + 1;
}

/**
 * Für die Dialog-Vorschau: die nächsten `count` Wechselwochen ab der Woche von
 * `day`, in denen der Plan an mindestens einem Tag eingeschaltet ist (manuell
 * oder Fenster). Ein noch nicht eingeschalteter Entwurf zeigt den reinen
 * Rhythmus (`ignoreActivation`).
 */
export function nextActiveRotationWeeks(
  plan: ActivationFields,
  day: string,
  count = 3,
  ignoreActivation = false,
): string[] {
  const n = plan.rotation_weeks;
  if (n == null) return [];
  const result: string[] = [];
  const candidates = nextRotationWeeks(plan, day, 60);
  for (const monday of candidates) {
    if (result.length >= count) break;
    const inForce =
      ignoreActivation ||
      Array.from({ length: 7 }, (_, i) => fromDayNumber(toDayNumber(monday) + i)).some((d) =>
        isPlanInForceOn(plan, d),
      );
    if (inForce) result.push(monday);
  }
  return result;
}

/** #607: Wochenabschnitte [Beginn, Ende) eines Plans im Wechsel innerhalb von [from, untilExcl). */
export function rotationSegments(
  plan: RotationFields,
  from: string,
  untilExcl: string,
): [string, string][] {
  const segs: [string, string][] = [];
  if (plan.rotation_weeks == null) return segs;
  for (let m = weekMonday(from); m < untilExcl; m = addWeeks(m, 1)) {
    if (!isInRotationWeek(plan, m)) continue;
    const start = m < from ? from : m;
    const next = addWeeks(m, 1);
    const end = next > untilExcl ? untilExcl : next;
    if (start < end) segs.push([start, end]);
  }
  return segs;
}
