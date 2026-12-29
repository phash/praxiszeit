import { todayBerlin } from './absenceRules';
import { formatDecimalDe, formatIsoDateDe } from './formatters';

/**
 * #627: Texte zu offenem Urlaub und Übertrag — eine Stelle für „Mein Dashboard“
 * und die Karte „Urlaub“. PraxisZeit streicht keinen Urlaub; eine Frist ist nur
 * ein Hinweis. Die Zahlen rechnet der Server.
 */
export interface OpenVacationFields {
  year: number;
  /** Vorjahr offen, Rest wird aber nicht angerechnet (Angabe zum Urlaub vor dem Start fehlt). */
  carryover_pending?: boolean;
  /** Noch offener Urlaub aus dem Vorjahr. */
  previous_year_open_days?: number | null;
  /** ISO-Datum; null = keine Frist. */
  previous_year_deadline?: string | null;
}

const vacationDays = (n: number) => `${formatDecimalDe(n)} ${n === 1 ? 'Urlaubstag' : 'Urlaubstage'}`;

/** „Noch 3 Urlaubstage offen“ bzw. mit Jahr „Noch 3 Urlaubstage aus 2026 offen“. */
export function openVacationHeading(days: number, year?: number): string {
  return `Noch ${vacationDays(days)}${year === undefined ? '' : ` aus ${year}`} offen`;
}

/** Zweiter Satz: Frist (falls es eine gibt) und dass nichts gestrichen wird. */
export function openVacationDeadlineText(deadline: string | null | undefined, days: number): string {
  const kept = `PraxisZeit streicht ${days === 1 ? 'ihn' : 'sie'} nicht automatisch.`;
  return deadline ? `Bitte bis ${formatIsoDateDe(deadline)} nehmen. ${kept}` : kept;
}

/** Offener Urlaub aus dem Vorjahr: nur im laufenden Jahr und nur bis zur Frist. */
export function previousYearOpenText(account: OpenVacationFields, today: string = todayBerlin()): string | null {
  const days = account.previous_year_open_days ?? 0;
  const deadline = account.previous_year_deadline;
  if (days <= 0 || String(account.year) !== today.slice(0, 4) || (deadline && deadline < today)) return null;
  return `${openVacationHeading(days, account.year - 1)}. ${openVacationDeadlineText(deadline, days)}`;
}

export function carryoverPendingText(account: OpenVacationFields): string | null {
  return account.carryover_pending ? `Der Rest aus ${account.year - 1} kommt mit dem Jahresabschluss dazu.` : null;
}
