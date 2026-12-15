import { describe, expect, it } from 'vitest';
import {
  isPlanActiveOn,
  isoWeekNumber,
  nextActiveRotationWeeks,
  nextRotationWeeks,
  rotationLabel,
  rotationSegments,
  weekMonday,
} from './shiftRotation';
import { LABEL, NEXT_CASES, R_CASES } from './shiftRotationCases';

const plan = (anchor: string | null, weeks: number | null, position: number | null, over = {}) => ({
  is_active: true,
  active_from_date: null as string | null,
  active_until_date: null as string | null,
  rotation_weeks: weeks,
  rotation_position: position,
  rotation_anchor_date: anchor,
  ...over,
});

describe('shiftRotation (#607) — Falltabelle wie Backend', () => {
  it.each(R_CASES)('$id', (c) => {
    expect(isPlanActiveOn(plan(c.anchor, c.weeks, c.position), c.day)).toBe(c.applies);
  });

  it.each(NEXT_CASES)('%s nächste Wechselwochen', (_id, anchor, n, k, day, expected) => {
    expect(nextRotationWeeks(plan(anchor, n, k), day)).toEqual(expected);
  });

  it('Vermerk wortgleich mit dem Server', () => {
    expect(rotationLabel(plan('2026-12-14', 2, 0), '2026-12-15')).toBe(LABEL);
    expect(rotationLabel(plan(null, null, null), '2026-12-15')).toBeNull();
  });
});

describe('shiftRotation (#607) — Hilfen', () => {
  it('ohne Rhythmus jede Woche, ausgeschaltet nie', () => {
    expect(isPlanActiveOn(plan(null, null, null), '2026-12-21')).toBe(true);
    expect(isPlanActiveOn(plan('2026-12-14', 2, 0, { is_active: false }), '2026-12-14')).toBe(false);
  });

  it('zwei Pläne im Wechsel decken jeden Tag genau einmal ab, auch über KW 53', () => {
    const a = plan('2026-12-14', 2, 0);
    const b = plan('2026-12-14', 2, 1);
    for (let i = 0; i < 400; i++) {
      const d = new Date(Date.UTC(2026, 6, 1 + i)).toISOString().slice(0, 10);
      expect(isPlanActiveOn(a, d)).not.toBe(isPlanActiveOn(b, d));
    }
  });

  it('Montag und ISO-KW', () => {
    expect(weekMonday('2026-12-17')).toBe('2026-12-14');
    expect(weekMonday('2026-12-14')).toBe('2026-12-14');
    expect(weekMonday('2027-01-03')).toBe('2026-12-28');
    expect(isoWeekNumber('2026-12-14')).toBe(51);
    expect(isoWeekNumber('2026-12-28')).toBe(53);
    expect(isoWeekNumber('2027-01-04')).toBe(1);
    expect(isoWeekNumber('2027-01-01')).toBe(53);
  });

  it('Vorschau berücksichtigt das Datumsfenster', () => {
    const p = plan('2026-12-14', 2, 0, { is_active: false, active_until_date: '2027-01-05' });
    expect(nextActiveRotationWeeks(p, '2026-12-15')).toEqual(['2026-12-14', '2026-12-28']);
    expect(nextActiveRotationWeeks(p, '2026-12-15', 3, true)).toEqual([
      '2026-12-14',
      '2026-12-28',
      '2027-01-11',
    ]);
  });
});

describe('rotationSegments (Jahresübersicht)', () => {
  it('nur die eigenen Wochen, an den Rändern beschnitten', () => {
    const p = { rotation_weeks: 2, rotation_position: 0, rotation_anchor_date: '2026-12-14' };
    expect(rotationSegments(p, '2026-12-16', '2027-01-06')).toEqual([
      ['2026-12-16', '2026-12-21'],
      ['2026-12-28', '2027-01-04'],
    ]);
    expect(rotationSegments({ rotation_weeks: null }, '2026-01-01', '2027-01-01')).toEqual([]);
  });
});
