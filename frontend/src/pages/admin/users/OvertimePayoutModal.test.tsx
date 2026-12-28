import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';

const get = vi.fn();
const put = vi.fn();
const del = vi.fn();
const toast = { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() };
vi.mock('../../../api/client', () => ({
  default: {
    get: (...a: unknown[]) => get(...a), put: (...a: unknown[]) => put(...a), delete: (...a: unknown[]) => del(...a),
  },
}));
vi.mock('../../../contexts/ToastContext', () => ({ useToast: () => toast }));

import OvertimePayoutModal from './OvertimePayoutModal';

const NOV = {
  year: 2026, month: 11, minutes: 600, reason: 'minijob_exceedance', note: 'Vertretung',
  updated_at: '2026-12-01T10:00:00Z', updated_by_name: 'Karin Muster', closed: false,
};

let list: unknown[];
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 11, 16, 10) });
  [get, put, del, ...Object.values(toast)].forEach((f) => f.mockReset());
  list = [];
  get.mockImplementation((url: string) => Promise.resolve(
    url.endsWith('/limit') ? { data: { month_surplus_minutes: 725, max_minutes: 725 } } : { data: list }));
  put.mockResolvedValue({ data: { warning: null } });
  del.mockResolvedValue({ data: { warning: null } });
});
afterEach(() => { vi.useRealTimers(); });

function open(minijob = false, lastWorkDay?: string) {
  const onSaved = vi.fn();
  render(<OvertimePayoutModal userId="u1" userName="Petra Schulz" minijob={minijob} lastWorkDay={lastWorkDay} onClose={vi.fn()} onSaved={onSaved} />);
  return onSaved;
}
const type = (name: string, value: string) => fireEvent.change(screen.getByLabelText(name), { target: { value } });

describe('OvertimePayoutModal', () => {
  it('übernimmt das Plus des Monats und speichert ganze Minuten', async () => {
    put.mockResolvedValue({ data: { warning: 'Hinweis vom Server' } });
    const onSaved = open(true);
    expect(screen.getByRole('dialog', { name: 'Stunden auszahlen: Petra Schulz' })).toHaveAttribute('aria-modal', 'true');
    await screen.findByText('Keine Auszahlung eingetragen.');
    fireEvent.change(screen.getByLabelText('Monat'), { target: { value: '2026-11' } });
    fireEvent.click(await screen.findByRole('button', { name: 'Plus des Monats übernehmen (12:05 h)' }));
    expect(put).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Auszahlung eintragen' }));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    expect(put).toHaveBeenCalledWith('/admin/users/u1/overtime-payouts/2026/11',
      { minutes: 725, reason: 'minijob_exceedance', note: null });
    expect(toast.warning).toHaveBeenCalledWith('Hinweis vom Server');
  });

  it('nennt die Grenzen des Minijobs nur bei diesem Grund', async () => {
    open();
    await screen.findByText('Keine Auszahlung eingetragen.');
    expect(screen.queryByText(/§ 8 Abs. 1b SGB IV/)).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Grund'), { target: { value: 'minijob_exceedance' } });
    expect(screen.getByText(/§ 8 Abs. 1b SGB IV/)).toBeInTheDocument();
  });

  it.each([['13', '0', 'Höchstens 12:05 h auszahlbar.'], ['1', '60', /0 bis 59 Minuten/], ['1,5', '', /ganze Stunden/]])(
    'sperrt %s Std. %s Min.', async (h, m, message) => {
      open();
      await screen.findByText('Höchstens auszahlbar: 12:05 h.');
      type('Stunden', h);
      type('Minuten', m);
      expect(screen.getByRole('alert')).toHaveTextContent(message);
      expect(screen.getByRole('button', { name: 'Auszahlung eintragen' })).toBeDisabled();
    });

  it('Ändern lädt den Gesamtwert des Monats', async () => {
    list = [NOV];
    open();
    fireEvent.click(await screen.findByRole('button', { name: 'Auszahlung November 2026 ändern' }));
    expect(screen.getByLabelText('Stunden')).toHaveValue('10');
    expect(screen.getByLabelText('Notiz (Protokoll)')).toHaveValue('Vertretung');
    type('Minuten', '30');
    fireEvent.click(screen.getByRole('button', { name: 'Auszahlung ändern' }));
    await waitFor(() => expect(put).toHaveBeenCalledWith('/admin/users/u1/overtime-payouts/2026/11',
      { minutes: 630, reason: 'minijob_exceedance', note: 'Vertretung' }));
  });

  it('Ladefehler: kein „Keine Auszahlung“, Speichern gesperrt, erneutes Laden füllt das Formular', async () => {
    let fail = true;
    list = [{ ...NOV, month: 12 }];
    get.mockImplementation((url: string) => url.endsWith('/limit')
      ? Promise.resolve({ data: { month_surplus_minutes: 725, max_minutes: 725 } })
      : fail ? Promise.reject({ response: { status: 500 } }) : Promise.resolve({ data: list }));
    open();
    expect(await screen.findByRole('alert')).toHaveTextContent('Eintragen ist gesperrt');
    expect(screen.queryByText('Keine Auszahlung eingetragen.')).not.toBeInTheDocument();
    expect(screen.getByLabelText('Stunden')).toBeDisabled();
    fail = false;
    fireEvent.click(screen.getByRole('button', { name: 'Erneut laden' }));
    await waitFor(() => expect(screen.getByLabelText('Stunden')).toHaveValue('10'));
    expect(screen.getByRole('button', { name: 'Auszahlung ändern' })).toBeEnabled();
  });

  it('Entfernen eines anderen Monats lässt die laufende Eingabe stehen', async () => {
    list = [NOV];
    open();
    fireEvent.click(await screen.findByRole('button', { name: 'Auszahlung November 2026 entfernen' }));
    type('Stunden', '3');
    list = [];
    fireEvent.click(screen.getByRole('button', { name: 'Ja, entfernen' }));
    await screen.findByText('Keine Auszahlung eingetragen.');
    expect(screen.getByLabelText('Stunden')).toHaveValue('3');
  });

  it('Ausgeschiedene: Austrittsmonat vorgewählt; abgelehnter Monat nennt den Grund', async () => {
    get.mockImplementation((url: string) => url.endsWith('/2026/12/limit')
      ? Promise.reject({ response: { status: 400, data: { detail: 'Für 12/2026 zählt PraxisZeit bei dieser Person keine Stunden.' } } })
      : Promise.resolve({ data: url.endsWith('/limit') ? { month_surplus_minutes: 0, max_minutes: 1200 } : [] }));
    open(false, '2026-10-31');
    expect(screen.getByLabelText('Monat')).toHaveValue('2026-10');
    await screen.findByText('Höchstens auszahlbar: 20:00 h.');
    fireEvent.change(screen.getByLabelText('Monat'), { target: { value: '2026-12' } });
    expect(await screen.findByText(/zählt PraxisZeit bei dieser Person keine Stunden/)).toBeInTheDocument();
    type('Stunden', '1');
    expect(screen.getByRole('button', { name: 'Auszahlung eintragen' })).toBeDisabled();
  });

  it('mit späterem Übertrag sagt die Rückfrage, dass das heutige Konto gleich bleibt', async () => {
    list = [{ ...NOV, closed: true, carried_over: true, updated_at: '2026-06-30T22:30:00Z' }];
    open();
    fireEvent.click(await screen.findByRole('button', { name: 'Auszahlung November 2026 entfernen' }));
    expect(screen.getByText(/heutige Überstundenkonto ändert sich nicht/)).toBeInTheDocument();
    expect(screen.queryByText(/zählen dann wieder/)).not.toBeInTheDocument();
    // Ortszeit, nicht das UTC-Datum.
    expect(screen.getByText(/Zuletzt geändert am 01\.07\.2026/)).toBeInTheDocument();
  });

  it('entfernt erst nach Rückfrage', async () => {
    list = [NOV];
    const onSaved = open();
    fireEvent.click(await screen.findByRole('button', { name: 'Auszahlung November 2026 entfernen' }));
    expect(del).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Ja, entfernen' }));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    expect(del).toHaveBeenCalledWith('/admin/users/u1/overtime-payouts/2026/11');
  });
});
