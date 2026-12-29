import apiClient from './client';

/**
 * #628: Vorschau vor dem Absenden eines Antrags. Der Server rechnet, das
 * Frontend zeigt nur an. Was schon das Stellen ablehnt, kommt mit demselben
 * Status und Text; was erst die Genehmigung ablehnen würde, steht in
 * `approval_blocker`.
 */
export interface VacationPreviewYear {
  year: number;
  /** Urlaubskonto (Rest nach Buchungen). */
  remaining: number;
  /** Prüfgrenze des Servers, noch ohne andere offene Anträge. */
  available: number;
  /** Voraussichtlicher Übertrag aus dem offenen Vorjahr, auch negativ. */
  provisional_carryover: number;
  reserved_for_next_year: number;
  pending_other: number;
  cost: number;
  from_previous_year: number;
  plannable_after: number;
}

/** Stunden mit Vorzeichen: negativ = senkt das Konto. */
export interface OvertimePreview {
  balance: number;
  planned: number;
  pending: number;
  this_request: number;
  balance_after: number;
}

export interface VacationRequestPreview {
  days: number;
  counted_dates: string[];
  approval_blocker: string | null;
  warnings: string[];
  /** Leer, wenn der Antrag keinen Urlaub kostet. */
  years: VacationPreviewYear[];
  /** #314: Betriebsferien-Tage, die durch den Antrag zu Überstundenausgleich werden. */
  closure_conversion: { date: string; hours: number }[];
  overtime: OvertimePreview | null;
}

export interface ChangeRequestPreview {
  days: {
    date: string;
    actual_before: number;
    actual_after: number;
    absence_before: string | null;
    absence_after: string | null;
  }[];
  overtime: { before: number; after: number } | null;
  vacation: { year: number; before: number; after: number }[];
  removed_time_entries: { date: string; start_time: string; end_time: string | null }[];
  approval_blocker: string | null;
  warnings: string[];
}

export type RequestImpact =
  | { kind: 'vacation'; preview: VacationRequestPreview }
  | { kind: 'change'; preview: ChangeRequestPreview };

// #382: Eine 200-Antwort ohne die erwarteten Listen (z. B. HTML aus einem
// Zwischenspeicher) gilt als „Vorschau nicht verfügbar“, nie als leeres Ergebnis.
function assertLists(data: unknown, keys: string[]): void {
  const record = data as Record<string, unknown> | null;
  if (!record || typeof record !== 'object' || keys.some((k) => !Array.isArray(record[k]))) {
    throw new Error('Unerwartete Antwort der Vorschau');
  }
}

export async function previewVacationRequest(body: Record<string, unknown>): Promise<RequestImpact> {
  const { data } = await apiClient.post<VacationRequestPreview>('/vacation-requests/preview', body);
  assertLists(data, ['counted_dates', 'warnings', 'years', 'closure_conversion']);
  return { kind: 'vacation', preview: data };
}

export async function previewChangeRequest(body: Record<string, unknown>): Promise<RequestImpact> {
  const { data } = await apiClient.post<ChangeRequestPreview>('/change-requests/preview', body);
  assertLists(data, ['days', 'vacation', 'removed_time_entries', 'warnings']);
  return { kind: 'change', preview: data };
}
