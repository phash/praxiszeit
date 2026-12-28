import { describe, it, expect } from 'vitest';
import { yearClosingMessage, yearClosingYears } from './yearClosingTexts';

const facts = (over: Partial<Parameters<typeof yearClosingMessage>[0]> = {}) => ({
  year: 2025, is_open_year: false, manual_carryover_count: 0, closing_carryover_count: 0, ...over,
});

describe('yearClosingMessage', () => {
  it('abgeschlossenes Jahr ohne bisherige Übernahmen: keine Warnung', () => {
    const m = yearClosingMessage(facts());
    expect(m).toContain('als Übernahme in 2026 gespeichert');
    expect(m).not.toContain('noch nicht zu Ende');
    expect(m).not.toContain('von Hand');
    expect(m).not.toContain('ersetzt');
  });
  it('laufendes Jahr warnt vor dem Soll ohne Ist', () => {
    expect(yearClosingMessage(facts({ year: 2026, is_open_year: true }))).toContain('2026 ist noch nicht zu Ende');
  });
  it('sagt, dass ein vorhandener Abschluss vollständig ersetzt wird', () => {
    expect(yearClosingMessage(facts({ closing_carryover_count: 6 })))
      .toContain('Für 2025 gibt es schon einen Jahresabschluss (6 Übernahmen). Der neue ersetzt ihn vollständig.');
    expect(yearClosingMessage(facts({ closing_carryover_count: 1 }))).toContain('(1 Übernahme)');
  });
  it('nennt die Zahl der von Hand eingetragenen Übernahmen', () => {
    expect(yearClosingMessage(facts({ manual_carryover_count: 1 }))).toContain('1 Übernahme von Hand');
    expect(yearClosingMessage(facts({ manual_carryover_count: 3 }))).toContain('3 Übernahmen von Hand');
  });
});

describe('yearClosingYears', () => {
  it('laufendes Jahr (gekennzeichnet) und fünf davor, kein künftiges', () => {
    const years = yearClosingYears(2026);
    expect(years.map((y) => y.year)).toEqual([2026, 2025, 2024, 2023, 2022, 2021]);
    expect(years[0].label).toContain('noch nicht zu Ende');
    expect(years[1].label).toBe('2025');
  });
});
