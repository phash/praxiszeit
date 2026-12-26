import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

const get = vi.fn();
const put = vi.fn();
const toast = { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() };
vi.mock('../../../api/client', () => ({
  default: { get: (...a: unknown[]) => get(...a), put: (...a: unknown[]) => put(...a) },
}));
vi.mock('../../../contexts/ToastContext', () => ({ useToast: () => toast }));

import VacationSupplementList from './VacationSupplementList';

const THIS_YEAR = new Date().getFullYear();
const ROWS = [
  { year: THIS_YEAR, days: 6.7, note: 'Mindesturlaub', updated_at: `${THIS_YEAR}-03-02T10:00:00+01:00`,
    updated_by_name: 'Petra Schulz', closed: false },
  { year: THIS_YEAR - 1, days: 2, note: null, updated_at: null, updated_by_name: null, closed: true },
];

describe('VacationSupplementList (R3-F-02)', () => {
  beforeEach(() => {
    get.mockReset(); put.mockReset();
    Object.values(toast).forEach((f) => f.mockReset());
    get.mockResolvedValue({ data: ROWS });
  });

  it('zeigt Jahr, Tage, Notiz, wer/wann; abgeschlossene Jahre ohne Knöpfe', async () => {
    render(<VacationSupplementList userId="u1" onEdit={vi.fn()} onChanged={vi.fn()} />);
    expect(await screen.findByText('Mindesturlaub')).toBeInTheDocument();
    expect(screen.getByText(/von Petra Schulz/)).toBeInTheDocument();
    expect(screen.getByText('(Jahr abgeschlossen)')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: `Ergänzten Urlaub ${THIS_YEAR} ändern` })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: `Ergänzten Urlaub ${THIS_YEAR - 1} ändern` })).toBeNull();
    // Neues Jahr nur, wo noch keine Zeile steht.
    expect(screen.getByRole('button', { name: `Urlaub ${THIS_YEAR + 1} ergänzen…` })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: `Urlaub ${THIS_YEAR} ergänzen…` })).toBeNull();
  });

  it('Ändern öffnet den Dialog mit dem Gesamtwert', async () => {
    const onEdit = vi.fn();
    render(<VacationSupplementList userId="u1" onEdit={onEdit} onChanged={vi.fn()} />);
    await userEvent.click(await screen.findByRole('button', { name: `Ergänzten Urlaub ${THIS_YEAR} ändern` }));
    expect(onEdit).toHaveBeenCalledWith({ year: THIS_YEAR, days: 6.7, note: 'Mindesturlaub' });
  });

  it('Entfernen erst nach Rückfrage, dann PUT 0 und neu laden', async () => {
    put.mockResolvedValue({ data: { year: THIS_YEAR, days: 0, warnings: [] } });
    const onChanged = vi.fn();
    render(<VacationSupplementList userId="u1" onEdit={vi.fn()} onChanged={onChanged} />);
    await userEvent.click(await screen.findByRole('button', { name: `Ergänzten Urlaub ${THIS_YEAR} entfernen` }));
    expect(put).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Ja, entfernen' }));
    expect(put).toHaveBeenCalledWith(`/admin/users/u1/vacation-supplements/${THIS_YEAR}`, { days: 0, note: null });
    await waitFor(() => expect(get).toHaveBeenCalledTimes(2));
    expect(onChanged).toHaveBeenCalledWith([]);
  });

  // R4-C-05: bleibt nach dem Entfernen eine Unterschreitung, kommt der kurze Hinweis, nicht der volle Rechtstext.
  it('Entfernen mit verbleibender Unterschreitung zeigt den kurzen Hinweis', async () => {
    const warning = {
      year: THIS_YEAR, entered_days: 13.3, statutory_days: 20, missing_days: 6.7, supplement_days: 0,
      reason_code: 'full_exit', reason: 'Austritt nach dem 30.06.',
      text: `Urlaub ${THIS_YEAR}: eingetragen 13,3 Tage … Hinweis ohne Rechtsberatung.`,
    };
    put.mockResolvedValue({ data: { year: THIS_YEAR, days: 0, warnings: [warning] } });
    render(<VacationSupplementList userId="u1" onEdit={vi.fn()} onChanged={vi.fn()} />);
    await userEvent.click(await screen.findByRole('button', { name: `Ergänzten Urlaub ${THIS_YEAR} entfernen` }));
    await userEvent.click(screen.getByRole('button', { name: 'Ja, entfernen' }));
    await waitFor(() => expect(toast.warning).toHaveBeenCalledTimes(1));
    const msg = toast.warning.mock.calls[0][0] as string;
    expect(msg).toContain('es fehlen 6,7 Tage');
    expect(msg).not.toContain('Rechtsberatung');
  });
});
