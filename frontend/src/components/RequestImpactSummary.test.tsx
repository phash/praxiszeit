import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import RequestImpactSummary from './RequestImpactSummary';
import { changePreview, vacationPreview } from '../test/requestPreview';
import type { ChangeRequestPreview, VacationRequestPreview } from '../api/requestPreview';

const vacation = (over: Partial<VacationRequestPreview> = {}) =>
  render(<RequestImpactSummary impact={{ kind: 'vacation', preview: vacationPreview(over) }} />);
const change = (over: Partial<ChangeRequestPreview> = {}) =>
  render(<RequestImpactSummary impact={{ kind: 'change', preview: changePreview(over) }} />);
/** Wert neben einer Beschriftung der Zahlenliste. */
const figure = (label: string) => screen.getByText(label).nextElementSibling?.textContent;

const YEAR = vacationPreview().years[0];

describe('<RequestImpactSummary /> Urlaub (#628)', () => {
  it('nennt zuerst das Ergebnis, darunter die Zahlen', () => {
    const { container } = vacation();
    expect(container.querySelector('p')).toHaveTextContent('Danach ist 2026 noch 1 Tag verplanbar.');
    expect(screen.getByText('Gezählt: 2 Tage (28.12.2026, 29.12.2026)')).toBeInTheDocument();
    expect(figure('Urlaubskonto jetzt')).toBe('3 Tage');
    expect(figure('dieser Antrag')).toBe('−2 Tage');
    expect(figure('Danach verplanbar')).toBe('1 Tag');
    expect(screen.queryByText('Verfügbar')).toBeNull(); // gleich dem Konto
  });

  it('über den Jahreswechsel: ein Satz je Jahr, Übertrag und offene Anträge einzeln', () => {
    vacation({
      days: 5,
      years: [
        { ...YEAR, cost: 3, plannable_after: 0 },
        { ...YEAR, year: 2027, remaining: 30, available: 31, provisional_carryover: 1, pending_other: 1, cost: 2,
          from_previous_year: 1, plannable_after: 28 },
      ],
    });
    expect(screen.getByText('Danach ist 2026 kein Urlaubstag mehr verplanbar. Danach sind 2027 noch 28 Tage verplanbar.')).toBeInTheDocument();
    expect(figure('voraussichtlich aus 2026')).toBe('1 Tag');
    expect(figure('Verfügbar')).toBe('31 Tage');
    expect(figure('andere offene Anträge')).toBe('−1 Tag');
    expect(figure('dieser Antrag (davon 1 Tag aus 2026)')).toBe('−2 Tage');
  });

  // „Überzählige Betriebsferien als Überstundenabbau“ (#314): Ohne eigene Zeile ginge die Liste nicht auf.
  it.each([
    ['drei Schließtage werden frei', { available: 3, reserved_for_next_year: 0, plannable_after: 1 }, '3 Tage'],
    ['neben einem Antrag fürs Folgejahr', { available: 1, reserved_for_next_year: 1, plannable_after: -1 }, '2 Tage'],
  ])('nennt Tage, die aus Betriebsferien frei werden: %s', (_name, over, free) => {
    vacation({ years: [{ ...YEAR, remaining: 0, ...over }] });
    expect(figure('aus Betriebsferien frei')).toBe(free);
    expect(figure('Verfügbar')).toBe(over.available === 1 ? '1 Tag' : '3 Tage');
  });

  it('Rundung auf 0,1 Tage ist kein Betriebsferien-Tag', () => {
    vacation({ years: [{ ...YEAR, remaining: 2, provisional_carryover: 1, available: 3.1 }] });
    expect(screen.queryByText(/Betriebsferien/)).toBeNull();
  });

  it('Überstundenausgleich: Minus steht als Wort im Satz und mit Zeichen in der Liste', () => {
    vacation({
      days: 1, counted_dates: ['2026-12-28'], years: [],
      overtime: { balance: 12, planned: -8, pending: 0, this_request: -8, balance_after: -4 },
      warnings: ['Ihr Überstundenkonto geht ins Minus.'],
    });
    expect(screen.getByText('Nach allen geplanten und beantragten Tagen ist Ihr Überstundenkonto mit 4:00 h im Minus.')).toBeInTheDocument();
    expect(figure('Konto jetzt')).toBe('+12:00 h');
    expect(figure('schon geplanter Ausgleich')).toBe('−8:00 h');
    expect(figure('dieser Antrag')).toBe('−8:00 h');
    expect(figure('Danach')).toBe('−4:00 h');
    expect(screen.getByText('Ihr Überstundenkonto geht ins Minus.')).toBeInTheDocument();
  });

  it('Überstundenausgleich ohne andere Tage: „Danach“', () => {
    vacation({ days: 1, years: [], overtime: { balance: 12, planned: 0, pending: 0, this_request: -8, balance_after: 4 } });
    expect(screen.getByText('Danach steht Ihr Überstundenkonto bei +4:00 h.')).toBeInTheDocument();
    expect(screen.queryByText('schon geplanter Ausgleich')).toBeNull();
  });

  it('nennt Betriebsferien-Tage, die zu Überstundenausgleich werden (#314)', () => {
    vacation({ closure_conversion: [{ date: '2026-12-30', hours: 8 }] });
    expect(screen.getByText(/zu Überstundenausgleich: 30\.12\.2026 \(8:00 h\)\./)).toBeInTheDocument();
  });

  it('Fortbildung kostet keinen Urlaub', () => {
    vacation({ days: 1, counted_dates: ['2026-12-28'], years: [] });
    expect(screen.getByText('Der Antrag umfasst 1 Tag und kostet keinen Urlaub.')).toBeInTheDocument();
  });

  it('approval_blocker ersetzt den Ergebnissatz', () => {
    vacation({ approval_blocker: 'Im Zeitraum liegt kein Arbeitstag.', days: 0, counted_dates: [], years: [] });
    expect(screen.getByText('Kann so nicht genehmigt werden: Im Zeitraum liegt kein Arbeitstag.')).toBeInTheDocument();
    expect(screen.queryByText(/^Danach|^Der Antrag umfasst/)).toBeNull();
  });
});

describe('<RequestImpactSummary /> Änderungsantrag (#628)', () => {
  it('zeigt Ist und Konto vorher und danach', () => {
    change();
    expect(screen.getByText('Danach steht Ihr Überstundenkonto bei +13:00 h.')).toBeInTheDocument();
    expect(screen.getByRole('row', { name: 'Ist am 03.06.2026 8:00 h 9:00 h' })).toBeInTheDocument();
    expect(screen.getByRole('row', { name: 'Überstundenkonto +12:00 h +13:00 h' })).toBeInTheDocument();
  });

  it('nennt Abwesenheit, Urlaubsrest und gelöschte Zeiteinträge', () => {
    change({
      days: [{ date: '2026-06-03', actual_before: 4, actual_after: 8, absence_before: null, absence_after: 'vacation' }],
      overtime: { before: 12, after: 12 },
      vacation: [{ year: 2026, before: 3, after: 2 }],
      removed_time_entries: [{ date: '2026-06-03', start_time: '08:00:00', end_time: '12:00:00' }],
    });
    expect(screen.getByText('Danach haben Sie 2026 noch 2 Tage Urlaub. Ihr Überstundenkonto bleibt bei +12:00 h.')).toBeInTheDocument();
    expect(screen.getByRole('row', { name: 'Abwesenheit am 03.06.2026 keine Urlaub' })).toBeInTheDocument();
    expect(screen.getByRole('row', { name: 'Urlaub 2026 3 Tage 2 Tage' })).toBeInTheDocument();
    expect(screen.getByText('03.06.2026, 08:00–12:00')).toBeInTheDocument();
  });

  it('ohne Stundenkonto nennt der Satz die Stunden des Tages, Kürzel vor Hinweisen entfallen', () => {
    change({ overtime: null, warnings: ['REST_TIME_WARNING: Nur 9:00 h Ruhezeit: bitte prüfen'] });
    expect(screen.getByText('Am 03.06.2026 zählen danach 9:00 h statt 8:00 h.')).toBeInTheDocument();
    expect(screen.getByText('Nur 9:00 h Ruhezeit: bitte prüfen')).toBeInTheDocument();
  });
});
