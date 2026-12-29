/**
 * Urlaub vor dem Start von PraxisZeit (#627): Typen der Schnittstelle
 * `/admin/vacation-start/…` und die Regeln der Eingabefelder. Wer gefragt wird
 * und was zählt, entscheidet allein der Server.
 */
export interface VacationStartYear {
  year: number;
  open_count: number;
  closed: boolean;
}

export interface VacationStartRow {
  user_id: string;
  first_name: string;
  last_name: string;
  created_on: string | null;
  entitlement_days: number;
  carryover_days: number;
  booked_days: number;
  /** null = noch nicht beantwortet, 0 = geprüft und nichts genommen. */
  taken_before_days: number | null;
  /** Rest einschließlich der gespeicherten Angabe. */
  remaining_days: number;
  needs_check: boolean;
}

export interface VacationStartData {
  year: number;
  closed: boolean;
  open_count: number;
  rows: VacationStartRow[];
}

export const DAYS_INPUT_HINT = '0 bis 100, z. B. 7,5';

/**
 * Leer → null (noch offen), Zahl 0–100 mit höchstens einer Nachkommastelle → Zahl,
 * sonst undefined (Fehler am Feld). Eigenes Textfeld statt `DecimalInput`: ein
 * `type="number"`-Feld meldet ein nicht verstandenes Komma als leer — hier hieße
 * das „noch offen“, und die Eingabe wäre still verloren.
 */
export function parseDaysInput(text: string): number | null | undefined {
  const t = text.trim();
  if (t === '') return null;
  if (!/^\d{1,3}([.,]\d?)?$/.test(t)) return undefined;
  const n = Number(t.replace(',', '.'));
  return n <= 100 ? n : undefined;
}

export function formatDaysInput(days: number | null | undefined): string {
  return days === null || days === undefined ? '' : String(days).replace('.', ',');
}

/** Rest mit der eingegebenen statt der gespeicherten Angabe. */
export function restAfter(
  row: Pick<VacationStartRow, 'remaining_days' | 'taken_before_days'>,
  entered: number | null,
): number {
  return Math.round((row.remaining_days + (row.taken_before_days ?? 0) - (entered ?? 0)) * 100) / 100;
}

export function vacationStartHintText(year: number, count: number): string {
  return count === 1
    ? `Bei 1 Person fehlt die Angabe, wie viele Urlaubstage sie ${year} schon vor dem Start genommen hat. Ihr Resturlaub ist sonst zu hoch.`
    : `Bei ${count} Personen fehlt die Angabe, wie viele Urlaubstage sie ${year} schon vor dem Start genommen haben. Ihr Resturlaub ist sonst zu hoch.`;
}

/** Der Übertrag eines abgeschlossenen Jahres ändert sich erst mit dem erneuten Abschluss. */
export function closedYearText(year: number): string {
  return `${year} ist bereits abgeschlossen. Den Jahresabschluss ${year} bitte erneut erstellen, wenn alle Tage nachgetragen sind – erst dann stimmt der Resturlaub ${year + 1}.`;
}
