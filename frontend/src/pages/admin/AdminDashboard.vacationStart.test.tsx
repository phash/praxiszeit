import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import AdminDashboard from './AdminDashboard';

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

beforeEach(() => {
  getMock.mockReset();
  getMock.mockImplementation((url: string) => Promise.resolve({
    data: url === '/admin/vacation-start/status'
      ? { years: [{ year: 2026, open_count: 7, closed: false }] }
      : url.startsWith('/admin/reports/') ? [] : null,
  }));
});

describe('AdminDashboard: Hinweis „Urlaub vor dem Start“', () => {
  it('steht über der Jahresübersicht und lädt sie nach dem Speichern neu', async () => {
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    const button = await screen.findByRole('button', { name: 'Urlaub nachtragen' });
    const heading = screen.getByRole('heading', { name: 'Jahresübersicht' });
    expect(button.compareDocumentPosition(heading) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    const yearly = () => getMock.mock.calls.filter(([u]) => String(u).includes('yearly-absences')).length;
    const before = yearly();
    fireEvent.click(button);
    fireEvent.click(screen.getByRole('button', { name: 'Dialog 2026' }));
    await waitFor(() => expect(yearly()).toBe(before + 1));
  });

  it('nennt das offene Vorjahr, dessen Resturlaub nur vorläufig zählt', async () => {
    getMock.mockImplementation((url: string) => Promise.resolve({
      data: url === '/admin/vacation-start/status'
        ? { years: [], previous_year_open: 2026 }
        : url.startsWith('/admin/reports/') ? [] : null,
    }));
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    expect(await screen.findByText('Bitte zuerst 2026 abschließen')).toBeInTheDocument();
    expect(screen.getByText(/Resturlaub aus 2026 zählt bis dahin nur vorläufig/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Urlaub nachtragen' })).toBeNull();
  });

  it('erklärt den Resturlaub mit den Tagen vor dem Start', async () => {
    const person = (over: object) => ({
      user_id: 'u1', first_name: 'Petra', last_name: 'Schulz', vacation_days: 5, remaining_vacation_days: 12.5,
      sick_days: 0, training_days: 0, other_days: 0, overtime_year: 0, total_days: 5, taken_before_days: 12.5, ...over,
    });
    getMock.mockImplementation((url: string) => Promise.resolve({
      data: String(url).includes('yearly-absences')
        ? [person({}), person({ user_id: 'u2', first_name: 'Jana', last_name: 'Beispiel', taken_before_days: 0 })]
        : url.startsWith('/admin/reports/') ? [] : null,
    }));
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    expect(await screen.findByText(
      'Im Resturlaub schon abgezogen: Urlaub vor dem Start von PraxisZeit (Schulz, Petra: 12,5 Tage).'))
      .toBeInTheDocument();
    expect(screen.queryByText('Bitte zuerst 2026 abschließen')).toBeNull();
  });
});
