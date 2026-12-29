import { describe, it, expect } from 'vitest';
import { formatDaysInput, parseDaysInput, restAfter, vacationStartHintText } from './vacationStart';

describe('Urlaub vor dem Start: Eingabe', () => {
  it('nimmt Komma und Punkt, eine Nachkommastelle, 0 bis 100', () => {
    expect(parseDaysInput('12')).toBe(12);
    expect(parseDaysInput(' 7,5 ')).toBe(7.5);
    expect(parseDaysInput('7.5')).toBe(7.5);
    expect(parseDaysInput('0')).toBe(0);
    expect(parseDaysInput('100')).toBe(100);
    expect(parseDaysInput('12,')).toBe(12); // noch beim Tippen
  });

  it('leer heißt „noch offen“ (null), nicht 0', () => {
    expect(parseDaysInput('')).toBeNull();
    expect(parseDaysInput('  ')).toBeNull();
  });

  it('meldet Unlesbares als Fehler statt es still zu verwerfen', () => {
    for (const text of ['-1', '100,1', '7,25', 'zwölf', '1.000', '1e1']) {
      expect(parseDaysInput(text)).toBeUndefined();
    }
  });

  it('zeigt gespeicherte Werte mit Komma, NULL leer und 0 als 0', () => {
    expect(formatDaysInput(7.5)).toBe('7,5');
    expect(formatDaysInput(0)).toBe('0');
    expect(formatDaysInput(null)).toBe('');
  });
});

describe('Urlaub vor dem Start: Rest', () => {
  it('ersetzt die gespeicherte Angabe durch die eingegebene', () => {
    // remaining_days enthält die gespeicherten 2 Tage schon
    expect(restAfter({ remaining_days: 20, taken_before_days: 2 }, 12)).toBe(10);
    expect(restAfter({ remaining_days: 20, taken_before_days: null }, 12)).toBe(8);
    expect(restAfter({ remaining_days: 20, taken_before_days: 2 }, null)).toBe(22);
    expect(restAfter({ remaining_days: 0.3, taken_before_days: null }, 0.1)).toBe(0.2);
  });
});

describe('Urlaub vor dem Start: Hinweistext', () => {
  it('nennt Zahl und Jahr, Einzahl bei einer Person', () => {
    expect(vacationStartHintText(2026, 7)).toBe(
      'Bei 7 Personen fehlt die Angabe, wie viele Urlaubstage sie 2026 schon vor dem Start genommen haben. Ihr Resturlaub ist sonst zu hoch.',
    );
    expect(vacationStartHintText(2026, 1)).toBe(
      'Bei 1 Person fehlt die Angabe, wie viele Urlaubstage sie 2026 schon vor dem Start genommen hat. Ihr Resturlaub ist sonst zu hoch.',
    );
  });
});
