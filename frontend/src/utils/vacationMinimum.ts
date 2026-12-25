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
