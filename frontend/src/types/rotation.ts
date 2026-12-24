// #613: Soll-Arbeitszeit im Wechsel alle N Wochen — Formen der API
// (`working_hours_changes.rotation`, `calculation_service.rotation_display_json`,
// `WorkingHoursChangeCreate.rotation`).
import type { WeekBlocks } from './workBlocks';

/** Gespeicherte Woche: `hours` immer gefüllt (Mo–Fr), `blocks` nur im Block-Modus. */
export interface RotationWeek {
  hours: number[];
  blocks: WeekBlocks | null;
}

/** Gespeicherte Form (Verlaufszeile, Berichtssegment): `anchor` = Montag der Woche 1. */
export interface Rotation {
  anchor: string;
  weeks: RotationWeek[];
}

/** Anzeigeform (`schedule_today`, Teamübersicht, „Meine Arbeitszeit"):
 * zusätzlich die Zykluswoche des aufgelösten Datums (0-basiert) und je Woche
 * die Summe. */
export interface RotationDisplay extends Rotation {
  current_week: number;
  weeks: (RotationWeek & { weekly_hours: number })[];
}

/** Eingabeform (Anlegen, Vorschau, `reset_body`): alle Wochen gleicher Art. */
export type RotationWeekInput = { hours: number[] } | { blocks: WeekBlocks };

export interface RotationInput {
  anchor: string;
  weeks: RotationWeekInput[];
}
