import { describe, it, expect } from 'vitest';
import {
  meanCycleDays, rotationDayMeans, rotationEntitlementSuggestion, rotationKey, rotationMean, rotationWorkDays,
  upcomingRotationWeeks,
} from './rotation';

const A = { hours: [8, 8, 8, 8, 2], blocks: null };
const B = { hours: [8, 8, 8, 2, 0], blocks: null };

describe('rotation helpers (#613)', () => {
  it('Mittel, Tagesmittel, Arbeitstage und Urlaubsvorschlag', () => {
    const rot = { anchor: '2026-12-14', weeks: [A, B] };
    expect(rotationMean(rot)).toBe(30);
    expect(rotationDayMeans(rot)).toEqual([8, 8, 8, 5, 1]);
    expect(meanCycleDays(rot)).toBe(4.5);
    expect(rotationWorkDays(rot)).toBe(5);
    expect(rotationEntitlementSuggestion(rot)).toBe(27);
  });

  it('Vergleich nach Wirkung: verschobener Stichtag um ganze Zyklen und doppelte Periode sind gleich', () => {
    const base = rotationKey({ anchor: '2026-12-14', weeks: [A, B] });
    expect(rotationKey({ anchor: '2026-12-28', weeks: [A, B] })).toBe(base);
    expect(rotationKey({ anchor: '2026-12-16', weeks: [A, B] })).toBe(base);
    expect(rotationKey({ anchor: '2026-12-14', weeks: [A, B, A, B] })).toBe(base);
    expect(rotationKey({ anchor: '2026-12-21', weeks: [A, B] })).not.toBe(base);
    expect(rotationKey({ anchor: '2026-12-21', weeks: [B, A] })).toBe(base);
    expect(rotationKey(null)).toBeNull();
  });

  it('nächste Wochen ab der Woche von „Gültig ab", über den Jahreswechsel (KW 53)', () => {
    expect(upcomingRotationWeeks('2026-12-14', 2, '2026-12-23', 4)).toEqual([
      { monday: '2026-12-21', week: 1 },
      { monday: '2026-12-28', week: 0 },
      { monday: '2027-01-04', week: 1 },
      { monday: '2027-01-11', week: 0 },
    ]);
  });
});
