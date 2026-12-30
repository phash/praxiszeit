/** Antworten des Servers zu mehr als 10 Stunden am Tag (`arbzg_utils.enforce_max_hours`), wortgleich. */
export const MAX_HOURS_MISSING =
  'Tagesarbeitszeit würde 10:30 h betragen und überschreitet die gesetzliche Höchstgrenze von 10 h (§3 ArbZG). '
  + 'Mit einer Begründung für mehr als 10 Stunden lässt sich die geleistete Zeit trotzdem speichern.';

export const MAX_HOURS_FIELD = /Begründung für mehr als 10 Stunden \(z\. B\. Notfall, § 14 ArbZG\)/;

export const REASON = 'Notfall in der Praxis';

export const httpError = (status: number, detail: string) =>
  Object.assign(new Error(detail), { response: { status, data: { detail } } });
