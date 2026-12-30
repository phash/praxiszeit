import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import MonthSelector from './MonthSelector';
import WeekSelector from './WeekSelector';

// Kundenmeldung: Beim Wechsel vom aktuellen in einen anderen Zeitraum erschien
// „Heute“ und schob die Pfeile unter dem Mauszeiger weg. Der Knopf muss deshalb
// immer im Layout stehen und darf nur unsichtbar werden.
describe('Zeitraum-Auswahl: „Heute“ verschiebt die Pfeile nicht', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-12-28T12:00:00'));
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it('Monat: Platz bleibt reserviert, sichtbar nur außerhalb des aktuellen Monats', () => {
    const onChange = vi.fn();
    const { rerender } = render(<MonthSelector value="2026-12" onChange={onChange} />);
    expect(screen.getByText('Heute')).toHaveClass('hidden', 'sm:block', 'sm:invisible');

    rerender(<MonthSelector value="2026-11" onChange={onChange} />);
    expect(screen.getByText('Heute')).not.toHaveClass('sm:invisible');
    fireEvent.click(screen.getByText('Heute'));
    expect(onChange).toHaveBeenCalledWith('2026-12');
  });

  it('Woche: Platz bleibt reserviert, sichtbar nur außerhalb der aktuellen Woche', () => {
    const onChange = vi.fn();
    const { rerender } = render(<WeekSelector value="2026-12-28" onChange={onChange} />);
    expect(screen.getByText('Heute')).toHaveClass('hidden', 'sm:block', 'sm:invisible');

    rerender(<WeekSelector value="2026-12-21" onChange={onChange} />);
    expect(screen.getByText('Heute')).not.toHaveClass('sm:invisible');
    fireEvent.click(screen.getByText('Heute'));
    expect(onChange).toHaveBeenCalledWith('2026-12-28');
  });

  // Nachtrag zu Meldung 6: „November 2026“ brach am Handy um (12 px Höhe), „September
  // 2026“ war breiter als das Feld. Mehr als 188 px passen bei 1024 px nicht mehr in
  // die Kopfzeile des Journals.
  it('Monat: das Monatsfeld hat feste Breite und bricht nicht um', () => {
    render(<MonthSelector value="2026-09" onChange={vi.fn()} />);
    const field = screen.getByText('September 2026').parentElement;
    expect(field).toHaveClass('whitespace-nowrap', 'min-w-[150px]', 'sm:min-w-[188px]');
  });

  it('Woche: am Handy füllen Pfeile und Feld eine Zeile, „Heute“ steht darunter', () => {
    render(<WeekSelector value="2026-12-21" onChange={vi.fn()} />);
    const row = screen.getByRole('button', { name: 'Vorherige Woche' }).parentElement as HTMLElement;
    expect(row).toHaveClass('w-full', 'sm:w-auto');
    expect(row).toContainElement(screen.getByRole('button', { name: 'Nächste Woche' }));
    expect(row).not.toContainElement(screen.getByText('Heute'));
  });
});
