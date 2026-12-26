/**
 * Client-side ArbZG §4 break validation for manual time entries.
 *
 * Mirrors the backend break-validation logic (`break_validation_service.py`):
 * for a working day, breaks of at least 30 min (>6h) resp. 45 min (>9h net)
 * are required. Gaps between separate entries on the same day count as break
 * time only if they are at least 15 min long (§4 Satz 2). No stretch of more
 * than 6 h without a break (§4 Satz 3, `continuousWorkViolations`).
 *
 * §18 ArbZG: leitende Angestellte (`exempt_from_arbzg`) are exempt from these
 * checks — the backend honours the exemption on every write path, so the
 * client must mirror that and skip the validation entirely for exempt users.
 */

/** A closed (start+end) working block on a single day, in minutes-since-midnight. */
export interface BreakBlock {
  start: number;
  end: number;
  /** Declared break minutes for this block. */
  brk: number;
  /** Spec 2026-10-08, 8.2: nicht angerechnete Lückenminuten — Abzug von der Bruttozeit. */
  deduct?: number;
  /** Spec 8.2: Lückensegmente; nur Segmente ≥ 15 Min zählen als Pausenabschnitt. */
  pauseSegments?: number[];
}

/** "HH:MM" → minutes since midnight. */
function toMinutes(hhmm: string): number {
  const [h, m] = hhmm.split(':').map(Number);
  return h * 60 + m;
}

/** R1-D-02: § 4 Satz 3 ArbZG — höchstens 6 Stunden am Stück ohne Pause. */
export const CONTINUOUS_WORK_LIMIT_MINUTES = 360;
const PAUSE_SEGMENT_MIN = 15;

export interface ContinuousRun {
  /** Beginn/Ende des zusammenhängenden Arbeitsblocks (Minuten seit Mitternacht). */
  start: number;
  end: number;
  /** Längste Strecke ohne Pause in Arbeitsminuten. */
  longest: number;
}

/**
 * Zwilling von `break_validation_service.continuous_work_violations` (gleiche
 * Regel, Falltabelle `continuousWorkCases.ts` = `tests/continuous_work_cases.py`):
 * Einträge mit Abstand unter 15 Min bilden einen Arbeitsblock; eine erfasste
 * Pause teilt ihren Eintrag in so viele Abschnitte, wie sie 15-Minuten-Stücke
 * hat, ein Lückensegment ≥ 15 Min in einen weiteren — jeweils so günstig wie
 * möglich gelegen. Verstoß, wenn eine Strecke über 6 Stunden bleibt.
 */
export function continuousWorkViolations(blocks: BreakBlock[]): ContinuousRun[] {
  const limit = CONTINUOUS_WORK_LIMIT_MINUTES;
  const sorted = [...blocks].sort((a, b) => a.start - b.start || a.end - b.end);
  const runs: { start: number; end: number; cur: number; worst: number }[] = [];
  let run: { start: number; end: number; cur: number; worst: number } | null = null;
  for (const b of sorted) {
    const declared = b.brk >= PAUSE_SEGMENT_MIN ? b.brk : 0;
    const work = Math.max(0, b.end - b.start - (b.deduct ?? 0) - declared);
    const splits = Math.floor(declared / PAUSE_SEGMENT_MIN)
      + (b.pauseSegments ?? []).filter((x) => x >= PAUSE_SEGMENT_MIN).length;
    if (run === null || b.start - run.end >= PAUSE_SEGMENT_MIN) {
      run = { start: b.start, end: b.end, cur: 0, worst: 0 };
      runs.push(run);
    }
    run.end = Math.max(run.end, b.end);
    if (splits === 0) {
      run.cur += work;
    } else {
      const first = Math.min(work, Math.max(0, limit - run.cur));
      run.worst = Math.max(run.worst, run.cur + first);
      run.cur = Math.max(0, work - first - (splits - 1) * limit);
    }
    run.worst = Math.max(run.worst, run.cur);
  }
  return runs
    .filter((r) => r.worst > limit)
    .map((r) => ({ start: r.start, end: r.end, longest: r.worst }));
}

function hhmm(minutes: number): string {
  return `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`;
}

/** Zeitraum eines Arbeitsblocks als „HH:MM–HH:MM“. */
export function formatRun(run: ContinuousRun): string {
  return `${hhmm(run.start)}–${hhmm(run.end)}`;
}

/**
 * Returns the ArbZG §4 break-time error message for the proposed entry, or
 * `null` if the break requirements are satisfied (or no check is required).
 *
 * @param existingBlocks closed entries already on the same day (excluding the
 *   one being edited and any open entries)
 * @param startTime    proposed entry start, "HH:MM"
 * @param endTime      proposed entry end, "HH:MM"
 * @param breakMinutes declared break minutes of the proposed entry
 * @param exempt       §18 ArbZG exemption — when true, no check is performed
 * @param uncreditedSegments  gapSegments(...) des vorgeschlagenen Eintrags (Spec 8.4)
 */
export function computeBreakError(
  existingBlocks: BreakBlock[],
  startTime: string,
  endTime: string,
  breakMinutes: number,
  exempt: boolean,
  uncreditedSegments: number[] = [],
): string | null {
  // §18 ArbZG: leitende Angestellte are exempt from break checks.
  if (exempt) return null;

  const start = toMinutes(startTime);
  // #540 (A1-16): Ende ≤ Beginn ist kein Folgetag — der Server lehnt es an
  // jedem Schreibweg ab (Dienste über Mitternacht gibt es nicht, Handbuch), und
  // `_net_minutes` rechnet dann 0. Bis dahin las das Formular 22:00 → 06:00 als
  // 8 h und meldete „OK" bzw. einen §4-Hinweis für etwas, das der Server mit
  // „Endzeit muss nach Startzeit liegen" zurückweist. Wie im Backend: 0 Minuten.
  const end = Math.max(toMinutes(endTime), start);

  // Combine the new entry with the other closed entries on the same day, then
  // decide everything on the AGGREGATE — never on the single new entry alone.
  // (NF-2: a single <6h entry can still push an already-worked day over 6h.)
  const allBlocks: BreakBlock[] = [
    ...existingBlocks,
    {
      start, end, brk: breakMinutes,
      deduct: uncreditedSegments.reduce((s, x) => s + x, 0),
      pauseSegments: uncreditedSegments,
    },
  ];
  allBlocks.sort((a, b) => a.start - b.start);

  // §4 Satz 2: only break SEGMENTS of at least 15 min count toward the
  // mandatory break — declared breaks, gaps between entries and (Spec 8.2)
  // gap segments between work blocks alike.
  const totalDeclared = allBlocks.reduce((s, b) => s + (b.brk >= 15 ? b.brk : 0), 0);
  let totalGap = 0;
  for (let i = 1; i < allBlocks.length; i++) {
    const gap = allBlocks[i].start - allBlocks[i - 1].end;
    if (gap >= 15) totalGap += gap;
  }
  const totalSegments = allBlocks.reduce(
    (s, b) => s + (b.pauseSegments ?? []).filter((x) => x >= 15).reduce((a, x) => a + x, 0), 0,
  );
  // Nicht angerechnete Lückenminuten sind keine Arbeitszeit (Spec 8.2).
  const totalGross = allBlocks.reduce((s, b) => s + (b.end - b.start) - (b.deduct ?? 0), 0);
  const totalNet = totalGross - totalDeclared;
  const totalEffBreak = totalDeclared + totalGap + totalSegments;

  if (totalNet > 540 && totalEffBreak < 45) {
    return 'Bei >9h Arbeitszeit sind mind. 45 Min. Pause erforderlich (ArbZG §4)';
  }
  if (totalNet > 360 && totalEffBreak < 30) {
    return 'Bei >6h Arbeitszeit sind mind. 30 Min. Pause erforderlich (ArbZG §4)';
  }
  // R1-D-02: § 4 Satz 3 — nie länger als 6 Stunden am Stück ohne Pause.
  const runs = continuousWorkViolations(allBlocks);
  if (runs.length > 0) {
    return `Nach spätestens 6 Std. Arbeit am Stück ist eine Pause von mind. 15 Min. erforderlich (ArbZG §4 Satz 3): ${formatRun(runs[0])}`;
  }
  // §4 Satz 2: a declared break of 1–14 min is itself an invalid segment. The
  // backend returns a (waiver-able) error here even on short days, so surface
  // it client-side too, so the break-waiver UI gate stays in sync.
  if (breakMinutes > 0 && breakMinutes < 15) {
    return 'Pausenabschnitte müssen mind. 15 Min. betragen (ArbZG §4 Satz 2)';
  }
  return null;
}
