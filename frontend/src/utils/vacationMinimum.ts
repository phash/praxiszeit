/**
 * R2-D-01: Mindesturlaub-Warnung an die Verwaltung. Die Regel und alle Zahlen
 * kommen vom Server (`calculation_service.statutory_vacation_shortfall`) — hier
 * wird nichts nachgerechnet, nur angezeigt.
 */
export interface StatutoryVacationWarning {
  year: number;
  entered_days: number;
  statutory_days: number;
  missing_days: number;
  supplement_days: number;
  reason_code: string;
  reason: string;
  text: string;
}

/** Hinweis im Dialog; der Server lehnt dasselbe mit 422 ab (``SUPPLEMENT_STEP_DETAIL``). */
export const SUPPLEMENT_STEP_HINT =
  'Ergänzter Urlaub nur in Schritten von 0,1 Tagen (z. B. 2,5), höchstens 100 Tage.';

/** R3-B1-01: Urlaub rechnet auf 0,1 Tage — Hundertstel nimmt der Server nicht an. */
export function isTenthStep(n: number): boolean {
  return Number.isFinite(n) && Math.abs(Math.round(n * 10) - n * 10) < 1e-6;
}

export const VACATION_MINIMUM_TOAST_SUFFIX =
  ' Über „Urlaub ergänzen“ in der Benutzerverwaltung lassen sich die fehlenden Tage für dieses Jahr eintragen.';

interface WarnToast {
  warning: (message: string) => void;
}

/** Warnungen aus einer Schreib-Antwort (`vacation_minimum_warnings`) als Hinweis zeigen. */
export function showVacationMinimumWarnings(toast: WarnToast, data: unknown): void {
  if (!data || typeof data !== 'object') return;
  const list = (data as { vacation_minimum_warnings?: unknown }).vacation_minimum_warnings;
  if (!Array.isArray(list)) return;
  for (const w of list as StatutoryVacationWarning[]) {
    if (w && typeof w.text === 'string' && w.text) toast.warning(w.text + VACATION_MINIMUM_TOAST_SUFFIX);
  }
}
