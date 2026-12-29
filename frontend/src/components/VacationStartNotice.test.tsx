import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import VacationStartNotice from './VacationStartNotice';

const getMock = vi.fn();
vi.mock('../api/client', () => ({ default: { get: (...a: unknown[]) => getMock(...a) } }));
vi.mock('./VacationStartDialog', () => ({
  default: ({ year, onSaved, onClose }: { year: number; onSaved: () => void; onClose: () => void }) => (
    <button type="button" onClick={() => { onSaved(); onClose(); }}>{`Dialog ${year}`}</button>
  ),
}));

const status = (years: object[]) => ({ data: { years } });

beforeEach(() => getMock.mockReset());

describe('<VacationStartNotice />', () => {
  it('nennt Zahl und Jahr und lässt sich nicht wegklicken', async () => {
    getMock.mockResolvedValue(status([{ year: 2026, open_count: 7, closed: false }]));
    render(<VacationStartNotice />);
    expect(await screen.findByText('PraxisZeit kennt den Urlaub vor dem Start nicht')).toBeInTheDocument();
    expect(getMock).toHaveBeenCalledWith('/admin/vacation-start/status');
    expect(screen.getByText(/Bei 7 Personen fehlt die Angabe, wie viele Urlaubstage sie 2026/)).toBeInTheDocument();
    expect(screen.getAllByRole('button')).toHaveLength(1);
  });

  it('öffnet den Dialog, meldet das Speichern weiter und verschwindet, wenn alle beantwortet sind', async () => {
    getMock.mockResolvedValueOnce(status([{ year: 2026, open_count: 1, closed: false }]));
    getMock.mockResolvedValue(status([]));
    const onSaved = vi.fn();
    render(<VacationStartNotice onSaved={onSaved} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Urlaub nachtragen' }));
    fireEvent.click(screen.getByRole('button', { name: 'Dialog 2026' }));
    expect(onSaved).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(screen.queryByText(/kennt den Urlaub vor dem Start nicht/)).toBeNull());
  });

  it('zeigt zwei offene Jahre getrennt, das abgeschlossene mit Hinweis', async () => {
    getMock.mockResolvedValue(status([
      { year: 2026, open_count: 3, closed: true }, { year: 2027, open_count: 1, closed: false },
    ]));
    render(<VacationStartNotice />);
    fireEvent.click(await screen.findByRole('button', { name: 'Urlaub 2027 nachtragen' }));
    expect(screen.getByRole('button', { name: 'Dialog 2027' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Urlaub 2026 nachtragen' })).toBeInTheDocument();
    expect(screen.getByText(/2026 ist bereits abgeschlossen/)).toBeInTheDocument();
  });

  it('bleibt weg ohne offene Personen, bei Fehlern und bei unerwarteter Antwort', async () => {
    getMock.mockResolvedValueOnce(status([]));
    const { container, rerender } = render(<VacationStartNotice refreshKey={1} />);
    await waitFor(() => expect(getMock).toHaveBeenCalledTimes(1));
    getMock.mockRejectedValueOnce(new Error('weg'));
    rerender(<VacationStartNotice refreshKey={2} />);
    await waitFor(() => expect(getMock).toHaveBeenCalledTimes(2));
    getMock.mockResolvedValueOnce({ data: [] });
    rerender(<VacationStartNotice refreshKey={3} />);
    await waitFor(() => expect(getMock).toHaveBeenCalledTimes(3));
    expect(container).toBeEmptyDOMElement();
  });
});
