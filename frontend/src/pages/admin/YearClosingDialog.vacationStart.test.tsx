import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import YearClosingDialog from './YearClosingDialog';

const getMock = vi.fn();
const putMock = vi.fn();
vi.mock('../../api/client', () => ({
  default: { get: (...a: unknown[]) => getMock(...a), put: (...a: unknown[]) => putMock(...a), post: vi.fn() },
}));
const toast = { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() };
vi.mock('../../contexts/ToastContext', () => ({ useToast: () => toast }));

const YEAR = new Date().getFullYear() - 1;
let openCount: number | undefined;

beforeEach(() => {
  getMock.mockReset();
  putMock.mockReset();
  getMock.mockImplementation((url: string) => Promise.resolve({
    data: url.startsWith('/admin/vacation-start/')
      ? {
        year: YEAR, closed: false, open_count: 1,
        rows: [{
          user_id: 'u1', first_name: 'Petra', last_name: 'Schulz', created_on: `${YEAR}-05-12`,
          entitlement_days: 30, carryover_days: 0, booked_days: 10, taken_before_days: null,
          remaining_days: 20, needs_check: true,
        }],
      }
      : {
        year: YEAR, next_year: YEAR + 1, is_open_year: false, manual_carryover_count: 0,
        closing_carryover_count: 0, vacation_start_open_count: openCount,
      },
  }));
});

async function choose(onVacationStartSaved = vi.fn()) {
  render(
    <MemoryRouter>
      <YearClosingDialog onClose={vi.fn()} onCreated={vi.fn()} onVacationStartSaved={onVacationStartSaved} />
    </MemoryRouter>,
  );
  fireEvent.change(screen.getByLabelText('Welches Jahr abschließen?'), { target: { value: String(YEAR) } });
  return screen.findByRole('button', { name: `Jahresabschluss ${YEAR} erstellen` });
}

describe('<YearClosingDialog /> Urlaub vor dem Start', () => {
  it('warnt mit Zahl, sperrt nicht und öffnet denselben Dialog; danach ist die Warnung weg', async () => {
    openCount = 1;
    const saved = vi.fn();
    const create = await choose(saved);
    expect(screen.getByText(`Bei 1 Person fehlt der Urlaub vor dem Start ${YEAR}`)).toBeInTheDocument();
    expect(create).toBeEnabled();
    fireEvent.click(screen.getByRole('button', { name: 'Zuerst Urlaub nachtragen' }));
    const input = await screen.findByLabelText('Vor dem Start genommen (Tage): Petra Schulz');
    fireEvent.change(input, { target: { value: '12' } });
    putMock.mockResolvedValue({ data: { open_count: 0, rows: [] } });
    openCount = 0;
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }));
    await waitFor(() => expect(saved).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.queryByText(/fehlt der Urlaub vor dem Start/)).toBeNull());
    expect(screen.queryByRole('dialog', { name: `Urlaub vor dem Start ${YEAR}` })).toBeNull();
    expect(await screen.findByRole('button', { name: `Jahresabschluss ${YEAR} erstellen` })).toBeEnabled();
  });

  it('schweigt ohne offene Personen und bei älterem Server', async () => {
    openCount = undefined;
    await choose();
    expect(screen.queryByText(/Urlaub vor dem Start/)).toBeNull();
  });
});
