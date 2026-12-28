// Spec 2026-10-08, 11.3: Antwortformen des Dialogs „Arbeitszeit & Wochenstunden".
// Zwilling von `schemas/working_hours_change.py` (`WorkingHoursChangeResponse`,
// `WorkingHoursChangePreview`). Die neuen Vorschau-Felder sind optional — eine
// ältere Antwort (oder ein Testdouble) muss sie nicht tragen.
import type { WeekBlocks } from '../../../types/workBlocks';
import type { Rotation } from '../../../types/rotation';

/** #431: eine Verlaufszeile ist ein vollständiger Vertrags-Snapshot ab `effective_from`. */
export interface WorkingHoursChange {
  id: string;
  user_id: string;
  effective_from: string;
  weekly_hours: number;
  use_daily_schedule?: boolean;
  hours_monday?: number | null;
  hours_tuesday?: number | null;
  hours_wednesday?: number | null;
  hours_thursday?: number | null;
  hours_friday?: number | null;
  work_days_per_week?: number | null;
  note?: string | null;
  created_at: string;
  /** Spec 11.1/11.5: locker gelesen — Altzeilen tragen 07:37/23:59 und Pause `null`. */
  blocks?: WeekBlocks | null;
  /** Plan 2026-11-21: automatisch erfasste Ausgangszeile vor der ersten Stundenänderung. */
  is_baseline?: boolean;
  /** #629: Stand der Zeile — geht beim Korrigieren mit (sonst 409 bei fremder Änderung). */
  revision?: string | null;
  // Teil A (075): die fünf Vertragsfelder der Zeile. Optional nur für ältere
  // Antworten/Testdoubles — der Server liefert sie immer.
  vacation_days?: number | null;
  track_hours?: boolean | null;
  milog_working_time_account?: boolean | null;
  agreed_monthly_hours?: number | null;
  use_fixed_monthly_target?: boolean | null;
  /** #613: Wechsel alle N Wochen (gespeicherte Form) — `weekly_hours`/`hours_*`
   * der Zeile sind dann das Mittel über den Zyklus, `blocks` ist `null`. */
  rotation?: Rotation | null;
}

/** Obergrenze des Urlaubsanspruchs (Tage/Jahr) — Zwilling der Schema-Grenze
 * `le=50` (`schemas/user.py`, `schemas/working_hours_change.py`). */
export const MAX_VACATION_DAYS = 50;
/** Rückfall-Anspruch, wenn kein Vertrag mitkommt (Schema-Default 30). */
export const DEFAULT_VACATION_DAYS = 30;

/** Teil A: Urlaubsanspruch, Stundenzählung und Minijob-Felder eines Vertrags-Snapshots. */
export interface ContractTerms {
  vacation_days: number;
  track_hours: boolean;
  milog_working_time_account: boolean;
  /** `null` = aus den Wochenstunden abgeleitet. */
  agreed_monthly_hours: number | null;
  use_fixed_monthly_target: boolean;
}

/** Erfüllte Verkürzungskriterien (Spec 9.5 (a)/(b)/(c)). */
export type ShorteningReason = 'entries' | 'saldo' | 'absence_credit' | 'vacation_entitlement';

/** Ein neu gekappter Eintrag vorher/nachher (`TimeEntryChangeOut`); Zeiten "HH:MM:SS". */
export interface TimeEntryChange {
  entry_id: string;
  date: string;
  old_start: string | null;
  old_end: string | null;
  old_uncredited: number;
  old_net: number;
  new_start: string | null;
  new_end: string | null;
  new_uncredited: number;
  new_net: number;
  not_extendable: 'start' | 'end' | 'both' | null;
  // Plan 2026-11-21 Task 3/6 (Anerkennen im Dialog), erhoben VOR dem Anerkennen:
  /** geschlossen, nicht automatisch geschlossen, vor dem Lauf nicht anerkannt. */
  recognizable?: boolean;
  /** in diesem Lauf anerkannt (die Werte oben bleiben die der Neukappung). */
  recognized?: boolean;
  /** Werktag ohne Arbeitszeit-Block — der Eintrag fällt auf 0 h. */
  blockless_workday?: boolean;
  /** der alte Vertrag kappte an diesem Tag nicht — die Kappung ist neu. */
  newly_clamped?: boolean;
  /** Rohstempel VOR der Änderung — `old_start`/`old_end` sind die damals angerechneten Zeiten. */
  raw_start?: string | null;
  raw_end?: string | null;
}

/** Plan 2026-11-21 Task 6: Zusatz zum Vorschau- UND Anlege-Body — die beim
 * Speichern anzuerkennenden Einträge (fehlt = keine). */
export interface RecognizeEntriesBody {
  recognize_entry_ids?: string[];
}

/** P22: geänderte ArbZG-Befunde im Wirkungsbereich (`ArbzgFindingsOut`). */
export interface ArbzgFindings {
  days_over_10_credited_before: number;
  days_over_10_credited_after: number;
  days_over_10_presence: number;
  weeks_over_48_credited_before: number;
  weeks_over_48_credited_after: number;
  weeks_over_48_presence: number;
}

export interface WorkingHoursChangePreview {
  is_retroactive: boolean;
  period_start: string;
  period_end: string;
  current_daily_target: number;
  new_daily_target: number;
  // #431: Tagessoll je Wochentag (Mo…Fr, immer fünf Einträge) vor und nach der Änderung.
  day_targets_current: number[];
  day_targets_new: number[];
  // #431: Überstundensaldo (Stichtag #313) und verbrauchte Urlaubstage des Jahres
  // von `period_start` — vorher und im simulierten Zustand nach dem Speichern.
  overtime_before: number;
  overtime_after: number;
  vacation_days_before: number;
  vacation_days_after: number;
  affected_absences: number;
  blocked_reason: string | null;
  closed_years: number[];
  closed_year_warning: string | null;
  // Spec 11.3 (neu)
  grace_minutes?: number;
  blocks_current?: WeekBlocks | null;
  blocks_new?: WeekBlocks | null;
  changed_weekdays?: number[];
  affected_time_entries?: number;
  time_entry_months?: { month: string; entries: number; net_before: number; net_after: number }[];
  time_entry_changes?: TimeEntryChange[];
  skipped_time_entries?: { entry_id: string; date: string; reason: string }[];
  not_extendable_count?: number;
  not_extendable_entries?: TimeEntryChange[];
  is_shortening?: boolean;
  shortening_reasons?: ShorteningReason[];
  // Teil A (075): Urlaubsanspruch je Jahr (Wirkungsjahr und Folgejahr) vor/nach der Änderung.
  vacation_entitlement?: { year: number; before: number; after: number }[];
  shortening_closed_years?: number[];
  earliest_lossless_date?: string | null;
  earliest_lossless_note?: string | null;
  /** Der heute offene Eintrag verliert nach P1 — zählt zu (a), steht aber nicht in `time_entry_changes`. */
  open_entry_loses?: boolean;
  lost_credited_hours?: number;
  target_delta_hours?: number;
  credited_delta_hours?: number;
  saldo_delta_hours?: number;
  open_day_saldo_delta_hours?: number;
  absence_f1_adjustments?: number;
  absence_credit_reductions?: AbsenceCreditReduction[];
  /** Nur `delete-preview`: fertiger Anlege-Body „auf vorherigen Stand zurücksetzen" (9.7). */
  reset_body?: Record<string, unknown> | null;
  stale_entries_closed?: number;
  arbzg_findings?: ArbzgFindings;
  milog_warning?: string[];
  block_break_notices?: string[];
}

/** Spec 9.5 (c): eine Abwesenheits-Gutschrift, die STÄRKER sinkt als das Tagessoll (Misch-Tag, #580). */
export interface AbsenceCreditReduction {
  absence_id: string;
  date: string;
  old_hours: number;
  new_hours: number;
}
