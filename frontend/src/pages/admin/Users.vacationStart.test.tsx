import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Users from './Users';

const getMock = vi.fn();
vi.mock('../../api/client', () => ({
  default: { get: (...a: unknown[]) => getMock(...a), post: vi.fn(), put: vi.fn(), delete: vi.fn() },
  setAccessToken: vi.fn(),
  getAccessToken: vi.fn(),
  setImpersonating: vi.fn(),
  tryRefreshSession: vi.fn(),
}));
vi.mock('../../contexts/ToastContext', () => ({
  useToast: () => ({ error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() }),
}));
vi.mock('../../components/VacationStartDialog', () => ({
  default: ({ year, onSaved }: { year: number; onSaved: () => void }) => (
    <button type="button" onClick={onSaved}>{`Dialog ${year}`}</button>
  ),
}));

const PETRA = {
  id: 'u1', username: 'petra', first_name: 'Petra', last_name: 'Schulz', email: null, role: 'employee',
  weekly_hours: 40, vacation_days: 30, work_days_per_week: 5, track_hours: true, is_active: true, is_hidden: false,
};

beforeEach(() => {
  getMock.mockReset();
  getMock.mockImplementation((url: string) => Promise.resolve({
    data: url === '/admin/vacation-start/status'
      ? { years: [{ year: 2026, open_count: 1, closed: false }] }
      : url === '/admin/users' ? [PETRA] : [],
  }));
});
const calls = (url: string) => getMock.mock.calls.filter(([u]) => u === url).length;

describe('Benutzerverwaltung: Hinweis „Urlaub vor dem Start“', () => {
  it('zeigt denselben Hinweis und lädt die Liste nach dem Speichern neu', async () => {
    render(<MemoryRouter><Users /></MemoryRouter>);
    fireEvent.click(await screen.findByRole('button', { name: 'Urlaub nachtragen' }));
    const before = calls('/admin/users');
    fireEvent.click(screen.getByRole('button', { name: 'Dialog 2026' }));
    await waitFor(() => expect(calls('/admin/users')).toBe(before + 1));
  });

  it('nennt im Urlaubskonto die Tage vor dem Start', async () => {
    getMock.mockImplementation((url: string) => Promise.resolve({
      data: url === '/admin/users' ? [PETRA] : url === '/admin/users-overview' ? [{
        user_id: 'u1', overtime: 0, track_hours: true,
        vacation: { budget_days: 30, used_days: 17.5, remaining_days: 12.5, taken_before_days: 12.5 },
      }] : [],
    }));
    render(<MemoryRouter><Users /></MemoryRouter>);
    expect(await screen.findByText('davon vor dem Start: 12,5 Tage')).toBeInTheDocument(); // Tabelle
    expect(screen.getByText('Vor dem Start genommen:')).toBeInTheDocument(); // Handy-Karte
  });

  it('fragt nach jedem Neuladen der Liste erneut (neu angelegte Person)', async () => {
    render(<MemoryRouter><Users /></MemoryRouter>);
    await screen.findByRole('button', { name: 'Urlaub nachtragen' });
    const before = calls('/admin/vacation-start/status');
    fireEvent.click(screen.getByLabelText('Inaktive anzeigen'));
    await waitFor(() => expect(calls('/admin/vacation-start/status')).toBe(before + 1));
  });
});
