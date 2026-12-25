/**
 * R2-D-01: Mindesturlaub-Warnung an die Verwaltung. Die Regel und alle Zahlen
 * kommen vom Server (`calculation_service.statutory_vacation_shortfall`) — hier
 * wird nichts nachgerechnet, nur angezeigt.
 */
import { formatDayCount } from './formatters';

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

interface WarnToast {
  warning: (message: string) => void;
}

/**
 * Kurzer Hinweis für den Toast nach einem Schreibvorgang (R3-C-06): Der volle Servertext
 * (Grund, Zusatzurlaub, keine Rechtsberatung; 450–520 Zeichen) war in der Toast-Dauer nicht
 * lesbar. Er steht dauerhaft im Kasten der Benutzerverwaltung, der Toast verweist dorthin.
 */
export function vacationMinimumToastText(w: StatutoryVacationWarning): string {
  const missing = w.missing_days === 1 ? 'es fehlt 1 Tag' : `es fehlen ${formatDayCount(w.missing_days)}`;
  return (
    `Urlaub ${w.year} unter dem gesetzlichen Mindesturlaub – ${missing}. ` +
    'Hinweis und „Urlaub ergänzen“ stehen in der Benutzerverwaltung.'
  );
}

/** Warnungen aus einer Schreib-Antwort (`vacation_minimum_warnings`) als kurzen Hinweis zeigen. */
export function showVacationMinimumWarnings(toast: WarnToast, data: unknown): void {
  if (!data || typeof data !== 'object') return;
  const list = (data as { vacation_minimum_warnings?: unknown }).vacation_minimum_warnings;
  if (!Array.isArray(list)) return;
  for (const w of list as StatutoryVacationWarning[]) {
    if (w && typeof w.text === 'string' && w.text && Number.isFinite(w.year) && Number.isFinite(w.missing_days)) {
      toast.warning(vacationMinimumToastText(w));
    }
  }
}
