import { describe, expect, it, vi } from 'vitest';
import { showVacationMinimumWarnings } from './vacationMinimum';
import type { StatutoryVacationWarning } from './vacationMinimum';

const WARNING: StatutoryVacationWarning = {
  year: 2026,
  entered_days: 13.3,
  statutory_days: 20,
  missing_days: 6.7,
  supplement_days: 0,
  reason_code: 'full_exit',
  reason: 'Austritt nach dem 30.06. nach erfüllter Wartezeit: voller gesetzlicher Jahresurlaub',
  text:
    'Urlaub 2026: eingetragen 13,3 Tage, gesetzlicher Mindesturlaub 20 Tage – es fehlen 6,7 Tage. ' +
    'Grund: Austritt nach dem 30.06. nach erfüllter Wartezeit: voller gesetzlicher Jahresurlaub. ' +
    'Zusatzurlaub (z. B. Schwerbehinderung, Jugendliche, Tarif) kennt PraxisZeit nicht. Hinweis ohne Rechtsberatung.',
};

// R3-C-06: Der Hinweis-Toast wiederholte den ganzen Servertext (450–520 Zeichen) und
// verschwand nach 6 s — zu kurz zum Lesen. Der vollständige Hinweis steht dauerhaft im
// Kasten der Benutzerverwaltung; der Toast nennt nur Jahr, fehlende Tage und den Weg dorthin.
describe('showVacationMinimumWarnings', () => {
  it('zeigt je Warnung einen kurzen Hinweis mit Jahr, fehlenden Tagen und Verweis auf die Benutzerverwaltung', () => {
    const t = { warning: vi.fn() };
    showVacationMinimumWarnings(t, { vacation_minimum_warnings: [WARNING, { ...WARNING, year: 2027, missing_days: 1 }] });
    expect(t.warning).toHaveBeenCalledTimes(2);
    const [first] = t.warning.mock.calls[0];
    expect(first).toContain('Urlaub 2026');
    expect(first).toContain('6,7 Tage');
    expect(first).toContain('Mindesturlaub');
    expect(first).toContain('Benutzerverwaltung');
    expect(first).toContain('„Urlaub ergänzen“');
    expect(first.length).toBeLessThan(200);
    expect(t.warning.mock.calls[1][0]).toContain('es fehlt 1 Tag');
  });

  it('übergeht leere oder fremde Antworten', () => {
    const t = { warning: vi.fn() };
    showVacationMinimumWarnings(t, { vacation_minimum_warnings: [] });
    showVacationMinimumWarnings(t, '');
    showVacationMinimumWarnings(t, undefined);
    showVacationMinimumWarnings(t, { vacation_minimum_warnings: [{ year: 2026 }] });
    expect(t.warning).not.toHaveBeenCalled();
  });
});
