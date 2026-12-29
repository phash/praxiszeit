import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';

const get = vi.fn();
const put = vi.fn();
vi.mock('../../../api/client', () => ({
  default: { get: (...a: unknown[]) => get(...a), delete: vi.fn(), put: (...a: unknown[]) => put(...a) },
}));
const toast = { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() };
vi.mock('../../../contexts/ToastContext', () => ({ useToast: () => toast }));

import CarryoverModal from './CarryoverModal';

const YEAR = new Date().getFullYear();
const PREV = YEAR - 1;
const APPLY = 'Berechnete Werte übernehmen';

function mockApi(rows: unknown[], suggestion: (year: number) => Promise<unknown>) {
  get.mockImplementation((url: string) => {
    const m = /carryovers\/(\d+)\/suggestion$/.exec(url);
    return m ? suggestion(Number(m[1])) : Promise.resolve({ data: rows });
  });
}
const show = () =>
  render(<CarryoverModal userId="u1" userName="Petra Schulz" onClose={() => {}} onSaved={() => {}} />);

describe('CarryoverModal: berechneter Stand als Vorschlag (#627)', () => {
  beforeEach(() => { get.mockReset(); put.mockReset(); Object.values(toast).forEach((f) => f.mockReset()); });

  it('nennt den Startpunkt des Überstundenkontos als Warnung', async () => {
    mockApi([], () => Promise.resolve({ data: { available: false, overtime_hours: null, vacation_days: null } }));
    show();
    expect(await screen.findByText(new RegExp(`beginnt das Überstundenkonto am 01\\.01\\.${YEAR} neu`)))
      .toBeInTheDocument();
    expect(screen.queryByRole('button', { name: APPLY })).toBeNull();
  });

  it('bietet ohne Übertrag den berechneten Stand an und übernimmt ihn erst auf Knopfdruck', async () => {
    mockApi([], () => Promise.resolve({ data: { available: true, overtime_hours: 12.5, vacation_days: 3 } }));
    put.mockResolvedValue({ data: {} });
    show();
    const apply = await screen.findByRole('button', { name: APPLY });
    expect(screen.getByText(new RegExp(`Berechneter Stand zum 31\\.12\\.${PREV}: 12,5 Überstunden, 3 Tage Resturlaub`)))
      .toBeInTheDocument();
    expect(screen.getByLabelText(/Überstunden aus Vorjahr/)).toHaveValue(0);
    fireEvent.click(apply);
    expect(screen.getByLabelText(/Überstunden aus Vorjahr/)).toHaveValue(12.5);
    expect(screen.getByLabelText(/Resturlaub aus Vorjahr/)).toHaveValue(3);
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }));
    await waitFor(() => expect(put).toHaveBeenCalledWith(
      `/admin/users/u1/carryovers/${YEAR}`, { overtime_hours: 12.5, vacation_days: 3 }));
  });

  it('ohne Stundenzählung nur der Urlaub', async () => {
    mockApi([], () => Promise.resolve({ data: { available: true, overtime_hours: null, vacation_days: 3 } }));
    show();
    fireEvent.click(await screen.findByRole('button', { name: APPLY }));
    expect(screen.getByText(new RegExp(`zum 31\\.12\\.${PREV}: 3 Tage Resturlaub`))).toBeInTheDocument();
    expect(screen.getByLabelText(/Überstunden aus Vorjahr/)).toHaveValue(0);
    expect(screen.getByLabelText(/Resturlaub aus Vorjahr/)).toHaveValue(3);
  });

  it('nennt statt eines zu hohen Resturlaubs die fehlende Angabe zum Urlaub vor dem Start', async () => {
    mockApi([], () => Promise.resolve({ data: { available: true, overtime_hours: 12.5, vacation_days: null } }));
    show();
    expect(await screen.findByText(new RegExp(`Resturlaub: Bitte zuerst den Urlaub vor dem Start ${PREV} nachtragen`)))
      .toBeInTheDocument();
    expect(screen.getByText(new RegExp(`zum 31\\.12\\.${PREV}: 12,5 Überstunden\\.`))).toBeInTheDocument();
  });

  it('fragt bei gespeichertem Übertrag nicht', async () => {
    mockApi([{ id: 'c1', user_id: 'u1', year: YEAR, overtime_hours: 4, vacation_days: 2, source: 'manual' }],
      () => Promise.resolve({ data: { available: true, overtime_hours: 9, vacation_days: 9 } }));
    show();
    await screen.findByRole('button', { name: `Übertrag ${YEAR} löschen` });
    expect(get.mock.calls.some(([u]) => String(u).endsWith('/suggestion'))).toBe(false);
  });

  it('zeigt nie den Vorschlag eines anderen Jahres (späte Antwort) und bleibt bei Fehler still', async () => {
    let late: (v: unknown) => void = () => {};
    mockApi([], (y) => (y === YEAR ? new Promise((r) => { late = r; }) : Promise.reject(new Error('404'))));
    show();
    await waitFor(() => expect(get).toHaveBeenCalledWith(`/admin/users/u1/carryovers/${YEAR}/suggestion`));
    fireEvent.change(screen.getByLabelText('Jahr'), { target: { value: String(PREV) } });
    await waitFor(() => expect(get).toHaveBeenCalledWith(`/admin/users/u1/carryovers/${PREV}/suggestion`));
    late({ data: { available: true, overtime_hours: 12.5, vacation_days: 3 } });
    await Promise.resolve();
    expect(screen.queryByRole('button', { name: APPLY })).toBeNull();
    expect(toast.error).not.toHaveBeenCalled();
  });
});
