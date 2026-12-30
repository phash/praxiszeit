import { getErrorMessage } from './errorMessage';

/**
 * § 3 ArbZG: mehr als 10 Stunden angerechnete Arbeitszeit am Tag nur mit Begründung.
 * Zwilling von `arbzg_utils.enforce_max_hours` (Mindestlänge und Zu-kurz-Text
 * wortgleich). Ob eine Begründung nötig ist, entscheidet immer der Server (422);
 * die Oberfläche blendet das Feld nur früher ein, wenn sie die Tagessumme kennt.
 */
export const MAX_DAILY_MINUTES = 600;
export const MAX_HOURS_REASON_MIN_LENGTH = 10;
export const MAX_HOURS_REASON_MAX_LENGTH = 2000;

export const MAX_HOURS_REASON_LABEL = 'Begründung für mehr als 10 Stunden (z. B. Notfall, § 14 ArbZG)';
export const MAX_HOURS_REASON_HINT =
  'Die Begründung dokumentiert die Überschreitung, sie macht sie nicht automatisch zulässig. '
  + 'Bitte keine Gesundheitsangaben eintragen.';
export const MAX_HOURS_REASON_TOO_SHORT =
  `Die Begründung für mehr als 10 Stunden ist zu kurz – bitte mindestens ${MAX_HOURS_REASON_MIN_LENGTH} Zeichen angeben.`;
/** Beschriftung einer gespeicherten Begründung, wie in den Exporten. */
export const MAX_HOURS_REASON_SHORT_LABEL = 'Mehr als 10 Stunden';

/** Fehlermeldung des Pflichtfelds oder `null`. */
export function maxHoursReasonError(reason: string): string | null {
  const text = reason.trim();
  if (!text) return 'Bitte begründen Sie, warum es mehr als 10 Stunden waren.';
  return text.length < MAX_HOURS_REASON_MIN_LENGTH ? MAX_HOURS_REASON_TOO_SHORT : null;
}

/** Freiwilliges Feld: leer ist in Ordnung, zu kurz nicht. */
export function optionalMaxHoursReasonError(reason: string): string | null {
  return reason.trim() ? maxHoursReasonError(reason) : null;
}

/** Verlangt der Server eine (längere) Begründung? Beide 422-Texte enthalten denselben Satzteil. */
export function isMaxHoursReasonError(err: unknown): boolean {
  const response = (err as { response?: { status?: number; data?: { detail?: unknown } } } | null)?.response;
  const detail = response?.data?.detail;
  return response?.status === 422 && typeof detail === 'string'
    && detail.includes('Begründung für mehr als 10 Stunden');
}

/** Angerechnete Minuten mehrerer Einträge — ganze Minuten je Eintrag wie der Server. */
export function creditedMinutes(entries: { net_hours?: number | null }[]): number {
  return entries.reduce((sum, e) => sum + Math.round((e.net_hours ?? 0) * 60), 0);
}

export interface MaxHoursExtra {
  max_hours_exception_reason?: string;
}

/**
 * Führt `submit` aus; verlangt der Server die Begründung, wird sie über `ask`
 * erfragt und der Aufruf einmal wiederholt. `memo` hält sie für weitere Aufrufe
 * derselben Speicherung fest (danach kann noch die § 4-Rückfrage kommen).
 */
export async function submitWithMaxHoursReason<T>(
  submit: (extra: MaxHoursExtra) => Promise<T>,
  ask: (message: string) => Promise<string | null>,
  memo: { reason?: string } = {},
): Promise<T> {
  const send = () => submit(memo.reason ? { max_hours_exception_reason: memo.reason } : {});
  try {
    return await send();
  } catch (err) {
    if (memo.reason || !isMaxHoursReasonError(err)) throw err;
    const reason = await ask(getErrorMessage(err));
    if (!reason) throw err;
    memo.reason = reason;
    return send();
  }
}
