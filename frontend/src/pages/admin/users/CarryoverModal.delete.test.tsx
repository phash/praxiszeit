import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';

const get = vi.fn();
const del = vi.fn();
vi.mock('../../../api/client', () => ({
  default: { get: (...a: unknown[]) => get(...a), delete: (...a: unknown[]) => del(...a), put: vi.fn() },
}));
const toast = { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() };
vi.mock('../../../contexts/ToastContext', () => ({ useToast: () => toast }));

import CarryoverModal from './CarryoverModal';

const YEAR = new Date().getFullYear();
const row = (source: string) => ({
  id: 'c1', user_id: 'u1', year: YEAR, overtime_hours: 0, vacation_days: 2, source,
  created_at: '', updated_at: '',
});

describe('CarryoverModal: Übertrag löschen (R-RF-04)', () => {
  beforeEach(() => { get.mockReset(); del.mockReset(); Object.values(toast).forEach((f) => f.mockReset()); });

  it('löscht einen manuellen Übertrag erst nach Rückfrage', async () => {
    get.mockResolvedValueOnce({ data: [row('manual')] }).mockResolvedValue({ data: [] });
    del.mockResolvedValue({ data: { year: YEAR, deleted: true, warning: null } });
    const onSaved = vi.fn();
    render(<CarryoverModal userId="u1" userName="Maria Muster" onClose={() => {}} onSaved={onSaved} />);
    fireEvent.click(await screen.findByRole('button', { name: `Übertrag ${YEAR} löschen` }));
    expect(del).not.toHaveBeenCalled();
    const confirm = await screen.findByRole('alertdialog', { name: `Übertrag ${YEAR} löschen?` });
    expect(confirm).toHaveTextContent('Startpunkt');
    fireEvent.click(screen.getByRole('button', { name: 'Löschen' }));
    await waitFor(() => expect(del).toHaveBeenCalledWith(`/admin/users/u1/carryovers/${YEAR}`));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    expect(toast.success).toHaveBeenCalled();
  });

  it('Abbrechen löscht nichts', async () => {
    get.mockResolvedValue({ data: [row('manual')] });
    render(<CarryoverModal userId="u1" userName="Maria Muster" onClose={() => {}} onSaved={() => {}} />);
    fireEvent.click(await screen.findByRole('button', { name: `Übertrag ${YEAR} löschen` }));
    fireEvent.click(await screen.findByRole('button', { name: 'Abbrechen' }));
    expect(del).not.toHaveBeenCalled();
  });

  it('bietet bei einem Übertrag aus dem Jahresabschluss keinen Löschknopf, sondern den Weg', async () => {
    get.mockResolvedValue({ data: [row('year_closing')] });
    render(<CarryoverModal userId="u1" userName="Maria Muster" onClose={() => {}} onSaved={() => {}} />);
    expect(await screen.findByText(/Abschluss löschen/)).toBeInTheDocument();
    expect(screen.getByText(/vor Version 1.12.3/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: `Übertrag ${YEAR} löschen` })).toBeNull();
  });

  it('ohne gespeicherten Übertrag kein Löschknopf', async () => {
    get.mockResolvedValue({ data: [] });
    render(<CarryoverModal userId="u1" userName="Maria Muster" onClose={() => {}} onSaved={() => {}} />);
    await screen.findByRole('dialog');
    expect(screen.queryByRole('button', { name: /Übertrag \d+ löschen/ })).toBeNull();
  });
});
