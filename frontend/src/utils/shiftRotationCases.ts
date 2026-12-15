/**
 * #607: Falltabelle der Wechselregel — Spiegel von
 * `backend/tests/shift_rotation_cases.py` (gleiche IDs, gleiche Werte).
 * Stichtag 2026-12-14 = Montag KW 51/2026; 2026-12-28 = KW 53, 2027-01-04 = KW 1/2027.
 */
export interface RCase {
  id: string;
  anchor: string;
  weeks: number;
  position: number;
  day: string;
  applies: boolean;
}

export const ANCHOR = '2026-12-14';

export const R_CASES: RCase[] = [
  { id: 'R1', anchor: ANCHOR, weeks: 2, position: 0, day: '2026-12-14', applies: true },
  { id: 'R2', anchor: ANCHOR, weeks: 2, position: 0, day: '2026-12-20', applies: true },
  { id: 'R3', anchor: ANCHOR, weeks: 2, position: 0, day: '2026-12-21', applies: false },
  { id: 'R4', anchor: ANCHOR, weeks: 2, position: 1, day: '2026-12-21', applies: true },
  { id: 'R5', anchor: ANCHOR, weeks: 2, position: 0, day: '2026-12-28', applies: true },
  { id: 'R6', anchor: ANCHOR, weeks: 2, position: 0, day: '2027-01-04', applies: false },
  { id: 'R7', anchor: ANCHOR, weeks: 2, position: 1, day: '2027-01-04', applies: true },
  { id: 'R8', anchor: ANCHOR, weeks: 2, position: 0, day: '2026-12-13', applies: false },
  { id: 'R9', anchor: ANCHOR, weeks: 2, position: 1, day: '2026-12-07', applies: true },
  { id: 'R10', anchor: ANCHOR, weeks: 2, position: 0, day: '2026-11-30', applies: true },
  { id: 'R11', anchor: ANCHOR, weeks: 3, position: 2, day: '2026-12-07', applies: true },
  { id: 'R12', anchor: ANCHOR, weeks: 3, position: 0, day: '2026-11-23', applies: true },
  { id: 'R13', anchor: ANCHOR, weeks: 3, position: 1, day: '2026-11-23', applies: false },
  { id: 'R14', anchor: ANCHOR, weeks: 12, position: 11, day: '2026-12-07', applies: true },
  { id: 'R15', anchor: ANCHOR, weeks: 3, position: 2, day: '2027-01-01', applies: true },
  { id: 'R16', anchor: ANCHOR, weeks: 3, position: 1, day: '2027-01-01', applies: false },
  { id: 'R17', anchor: ANCHOR, weeks: 4, position: 2, day: '2025-01-01', applies: true },
  { id: 'R18', anchor: ANCHOR, weeks: 4, position: 3, day: '2025-01-05', applies: false },
];

/** [id, Stichtag, N, k, Tag, erwartete Montage] */
export const NEXT_CASES: [string, string, number, number, string, string[]][] = [
  ['N1', ANCHOR, 2, 0, '2026-12-15', ['2026-12-14', '2026-12-28', '2027-01-11']],
  ['N2', ANCHOR, 2, 1, '2026-12-15', ['2026-12-21', '2027-01-04', '2027-01-18']],
  ['N3', ANCHOR, 3, 0, '2026-12-01', ['2026-12-14', '2027-01-04', '2027-01-25']],
  ['N4', ANCHOR, 2, 0, '2026-12-27', ['2026-12-28', '2027-01-11', '2027-01-25']],
];

export const LABEL = 'Im Wechsel: Woche 1 von 2 (Wochen ab 14.12.2026, 28.12.2026, 11.01.2027)';
