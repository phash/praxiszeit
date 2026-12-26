/**
 * R1-D-02: Falltabelle zu § 4 Satz 3 ArbZG — Zwilling von
 * `backend/tests/continuous_work_cases.py` (gleiche IDs, gleiche Werte).
 * `blocks`: [Beginn, Ende, erfasste Pause, Lückensegmente]; `run`: Arbeitsblock
 * über 6 h ohne Pause („HH:MM–HH:MM“) oder `null`.
 */
export interface CCase {
  id: string;
  blocks: [string, string, number, number[]][];
  run: string | null;
}

export const C_CASES: CCase[] = [
  { id: 'S1', blocks: [['07:30', '14:30', 0, []]], run: '07:30–14:30' },
  { id: 'S2', blocks: [['15:00', '15:05', 0, []], ['07:30', '14:30', 0, []]], run: '07:30–14:30' },
  { id: 'S3', blocks: [['17:15', '17:20', 0, []], ['07:00', '16:30', 0, []]], run: '07:00–16:30' },
  { id: 'S4', blocks: [['15:00', '16:00', 0, []], ['08:00', '14:30', 0, []]], run: '08:00–14:30' },
  { id: 'S5', blocks: [['08:00', '12:00', 0, []], ['12:30', '17:00', 0, []]], run: null },
  { id: 'S6', blocks: [['14:30', '16:00', 0, []], ['08:00', '14:00', 0, []]], run: null },
  { id: 'S7', blocks: [['07:30', '15:00', 30, []]], run: null },
  { id: 'S8', blocks: [['08:00', '11:00', 0, []], ['11:10', '14:30', 0, []]], run: '08:00–14:30' },
  { id: 'S9', blocks: [['08:00', '11:00', 0, []], ['11:15', '14:30', 0, []]], run: null },
  { id: 'S10', blocks: [['07:30', '14:30', 0, []], ['14:35', '15:00', 15, []]], run: '07:30–15:00' },
  { id: 'S11', blocks: [['08:00', '12:00', 0, []], ['12:05', '15:00', 30, []]], run: null },
  { id: 'S12', blocks: [['08:00', '17:00', 0, [60]]], run: null },
  { id: 'S13', blocks: [['06:00', '19:00', 45, []]], run: null },
  { id: 'S14', blocks: [['08:00', '14:01', 0, [10]]], run: null },
];
