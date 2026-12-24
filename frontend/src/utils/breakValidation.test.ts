import { describe, it, expect } from 'vitest';
import { computeBreakError, continuousWorkViolations, formatRun, type BreakBlock } from './breakValidation';
import { C_CASES } from './continuousWorkCases';

describe('computeBreakError', () => {
  // 07:00–17:00 = 10h gross, 30 min break → 9.5h net, well over the 9h limit.
  const longDayStart = '07:00';
  const longDayEnd = '17:00';
  const insufficientBreak = 30; // < 45 min required for >9h

  it('flags a non-exempt user working >9h with <45 min break (§4)', () => {
    const error = computeBreakError([], longDayStart, longDayEnd, insufficientBreak, false);
    expect(error).toMatch(/45 Min/);
    expect(error).toMatch(/§4/);
  });

  it('returns no error for an exempt user (§18) with the same >9h input', () => {
    const error = computeBreakError([], longDayStart, longDayEnd, insufficientBreak, true);
    expect(error).toBeNull();
  });

  it('flags >6h with <30 min break for a non-exempt user', () => {
    // 08:00–15:00 = 7h gross, 0 break → 7h net (>6h), no break at all.
    const error = computeBreakError([], '08:00', '15:00', 0, false);
    expect(error).toMatch(/30 Min/);
  });

  it('accepts a non-exempt user with a sufficient 45 min break for a >9h day', () => {
    const error = computeBreakError([], longDayStart, longDayEnd, 45, false);
    expect(error).toBeNull();
  });

  it('does not check days of 6h net or less', () => {
    // 08:00–14:00 = 6h gross, 0 break → 6h net, exactly at the threshold.
    const error = computeBreakError([], '08:00', '14:00', 0, false);
    expect(error).toBeNull();
  });

  it('counts a >=15 min gap between same-day entries as break time (§4 Satz 2)', () => {
    // Existing block 08:00–10:00 (0 break, 2h), new block 10:30–16:30 (6h).
    // 30 min gap counts as break. Total net 8h, effective break 30 min: >6h
    // needs >=30 (satisfied), no stretch over 6h (§4 Satz 3) → no error.
    const existing = [{ start: 8 * 60, end: 10 * 60, brk: 0 }];
    const okError = computeBreakError(existing, '10:30', '16:30', 0, false);
    expect(okError).toBeNull();

    // Shrink the gap below 15 min so it no longer counts: 08:00–10:00 +
    // 10:10–17:30 → 10 min gap (ignored), total net 9h20m > 9h, effective
    // break 0 → >9h with <45 min → error.
    const tooShort = [{ start: 8 * 60, end: 10 * 60, brk: 0 }];
    const error = computeBreakError(tooShort, '10:10', '17:30', 0, false);
    expect(error).toMatch(/45 Min/);
  });

  it('exempts a user even when same-day gaps would otherwise trigger an error', () => {
    const existing = [{ start: 8 * 60, end: 10 * 60, brk: 0 }];
    const error = computeBreakError(existing, '10:10', '17:30', 0, true);
    expect(error).toBeNull();
  });

  // NF-1: a declared break < 15 min must NOT count toward the mandatory break
  // (§4 Satz 2), mirroring the backend A-M2 fix. Single-entry net using the raw
  // break would be 358 ≤ 360 and slip through; aggregate net (ignoring the
  // sub-15 break) is 372 > 360 → 30-min error.
  it('ignores a sub-15-min declared break when computing net time (§4 Satz 2)', () => {
    // 08:00–14:12 = 372 min gross, 14 min "break" → backend net 372 > 6h.
    const error = computeBreakError([], '08:00', '14:12', 14, false);
    expect(error).toMatch(/30 Min/);
  });

  // NF-2: the over-threshold decision must be made on the AGGREGATE of all
  // same-day blocks, not just the single new entry. Each block here is <6h net
  // but the day in aggregate is >6h with a <15-min (ignored) gap.
  it('checks the aggregate day even when the new entry alone is under 6h', () => {
    // existing 08:00–12:00 (4h) + new 12:05–15:10 (3h05) → gross 7h05, 5-min
    // gap ignored, net 7h05 > 6h, no break → 30-min error.
    const existing = [{ start: 8 * 60, end: 12 * 60, brk: 0 }];
    const error = computeBreakError(existing, '12:05', '15:10', 0, false);
    expect(error).toMatch(/30 Min/);
  });

  // The new entry's own declared break, if 0 < x < 15, is itself a §4 Satz 2
  // violation regardless of net time — the backend returns a (waiver-able)
  // error here, so the client must surface it too (consistency with the
  // break-waiver UI gate).
  it('flags a sub-15-min break segment on a short day (§4 Satz 2)', () => {
    // 08:00–10:00 = 2h, 10-min break → under 6h, but the 10-min segment is
    // itself invalid.
    const error = computeBreakError([], '08:00', '10:00', 10, false);
    expect(error).toMatch(/15 Min/);
  });

  // #540 (A1-16, ersetzt Review R3): Ende ≤ Beginn ist kein Folgetag — der
  // Server weist es an jedem Schreibweg ab und rechnet 0 Minuten (keine
  // Dienste über Mitternacht). Das Formular zeigt dafür „Endzeit muss nach
  // Startzeit liegen", nicht eine §4-Meldung für eine erfundene Nachtschicht.
  it('treats end before start as zero minutes, not as the next day', () => {
    expect(computeBreakError([], '22:00', '06:00', 0, false)).toBeNull();
    expect(computeBreakError([], '20:00', '06:00', 30, false)).toBeNull();
  });

  it('still counts the other entries of the day when the new one is inverted', () => {
    // Bestand 08:00–15:00 (7 h, keine Pause) + verdrehter Eintrag direkt danach
    // (0 Minuten, keine Lücke) → §4 aus dem Bestand.
    expect(computeBreakError([{ start: 480, end: 900, brk: 0 }], '15:00', '14:00', 0, false)).toMatch(/30 Min/);
  });
});

describe('computeBreakError mit Lückensegmenten (Spec 8.2/8.4)', () => {
  it('eine Lücke ≥ 15 Min zählt als Pause (K1: 08–18 ohne Pause)', () => {
    expect(computeBreakError([], '08:00', '18:00', 0, false, [150])).toBeNull();
    expect(computeBreakError([], '08:00', '18:00', 0, false)).toMatch(/45 Min/);
  });

  // Die beiden Eigenschaften eines Segments < 15 Min getrennt prüfen — ein
  // gemeinsamer Fall (08:00–17:00 mit [10]) ergab mit und ohne Abzug, mit und
  // ohne Pausen-Anrechnung dasselbe „30 Min" und sicherte damit nichts ab.
  it('ein Segment < 15 Min wird von der Bruttozeit abgezogen', () => {
    // 08:00–17:05 = 545 Min; mit Abzug 535 → nur 30 Min nötig (ohne Abzug: >9 h → 45 Min)
    expect(computeBreakError([], '08:00', '17:05', 0, false, [10])).toMatch(/30 Min/);
  });

  it('ein Segment < 15 Min zählt nicht als Pausenabschnitt', () => {
    // 20 Min erfasst + 10 Min Segment wären 30 — das Segment zählt aber nicht
    expect(computeBreakError([], '08:00', '15:30', 20, false, [10])).toMatch(/30 Min/);
  });

  it('Abzug und Pausenabschnitte bestehender Einträge zählen mit', () => {
    const existing = [{ start: 8 * 60, end: 18 * 60, brk: 0, deduct: 150, pauseSegments: [150] }];
    expect(computeBreakError(existing, '18:00', '18:30', 0, false)).toBeNull();
    const strict = [{ start: 8 * 60, end: 18 * 60, brk: 0, deduct: 100, pauseSegments: [] }];
    expect(computeBreakError(strict, '18:00', '18:30', 0, false)).toMatch(/30 Min/);
  });
});

describe('continuousWorkViolations (§4 Satz 3, R1-D-02)', () => {
  const toMin = (s: string) => Number(s.slice(0, 2)) * 60 + Number(s.slice(3, 5));
  it.each(C_CASES.map((c) => [c.id, c] as const))('Fall %s', (_id, c) => {
    const blocks: BreakBlock[] = c.blocks.map(([s, e, brk, segs]) => ({
      start: toMin(s), end: toMin(e), brk,
      deduct: segs.reduce((a, x) => a + x, 0), pauseSegments: segs,
    }));
    const runs = continuousWorkViolations(blocks);
    expect(runs.length ? formatRun(runs[0]) : null).toBe(c.run);
  });

  it('computeBreakError meldet 7 h am Stück trotz späterem 5-Minuten-Eintrag', () => {
    const later: BreakBlock[] = [{ start: toMin('15:00'), end: toMin('15:05'), brk: 0 }];
    const err = computeBreakError(later, '07:30', '14:30', 0, false);
    expect(err).toMatch(/§4 Satz 3/);
    expect(err).toMatch(/07:30–14:30/);
    expect(err).toMatch(/Pause/);
  });

  it('§18-Befreite: keine Satz-3-Prüfung', () => {
    const later: BreakBlock[] = [{ start: toMin('15:00'), end: toMin('15:05'), brk: 0 }];
    expect(computeBreakError(later, '07:30', '14:30', 0, true)).toBeNull();
  });
});
