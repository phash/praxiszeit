import { describe, it, expect } from 'vitest';
import { creditedMinutes, isMaxHoursReasonError, maxHoursReasonError } from './maxHoursReason';
import { httpError, MAX_HOURS_MISSING } from '../test/maxHours';

describe('maxHoursReason', () => {
  it('erkennt beide 422-Texte des Servers, sonst nichts', () => {
    const tooShort = 'Die Begründung für mehr als 10 Stunden ist zu kurz – bitte mindestens 10 Zeichen angeben.';
    expect(isMaxHoursReasonError(httpError(422, MAX_HOURS_MISSING))).toBe(true);
    expect(isMaxHoursReasonError(httpError(422, tooShort))).toBe(true);
    expect(isMaxHoursReasonError(httpError(400, MAX_HOURS_MISSING))).toBe(false);
    expect(isMaxHoursReasonError(httpError(422, 'Ungültiges Datum'))).toBe(false);
    // Pydantic-Fehler: `detail` ist eine Liste
    expect(isMaxHoursReasonError({ response: { status: 422, data: { detail: [{ msg: MAX_HOURS_MISSING }] } } })).toBe(false);
    expect(isMaxHoursReasonError(new Error('Netz'))).toBe(false);
  });

  it('verlangt mindestens 10 Zeichen nach dem Trimmen', () => {
    expect(maxHoursReasonError('   ')).toMatch(/Bitte begründen/);
    expect(maxHoursReasonError(' Notfall  ')).toBe(
      'Die Begründung für mehr als 10 Stunden ist zu kurz – bitte mindestens 10 Zeichen angeben.');
    expect(maxHoursReasonError('Notfall OP')).toBeNull();
  });

  it('summiert ganze Minuten: genau 10:00 h liegt nicht darüber', () => {
    // 2:00 + 6:10 + 1:50 h ergeben als Gleitkommasumme 10.000000000000002
    expect(creditedMinutes([{ net_hours: 2 }, { net_hours: 6 + 10 / 60 }, { net_hours: 1 + 50 / 60 }])).toBe(600);
  });
});
