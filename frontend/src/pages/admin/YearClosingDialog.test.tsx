import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import YearClosingDialog from './YearClosingDialog';

const getMock = vi.fn();
const postMock = vi.fn();
vi.mock('../../api/client', () => ({
  default: {
    get: (...args: unknown[]) => getMock(...args),
    post: (...args: unknown[]) => postMock(...args),
  },
}));
const toast = { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() };
vi.mock('../../contexts/ToastContext', () => ({ useToast: () => toast }));

const YEAR = new Date().getFullYear() - 1;

function open(extra: object) {
  getMock.mockResolvedValue({
    data: {
      year: YEAR, next_year: YEAR + 1, is_open_year: false,
      manual_carryover_count: 0, closing_carryover_count: 0, ...extra,
    },
  });
  render(<MemoryRouter><YearClosingDialog onClose={vi.fn()} onCreated={vi.fn()} /></MemoryRouter>);
  fireEvent.change(screen.getByLabelText('Welches Jahr abschließen?'), { target: { value: String(YEAR) } });
  return screen.findByRole('button', { name: `Jahresabschluss ${YEAR} erstellen` });
}

beforeEach(() => {
  getMock.mockReset();
  postMock.mockReset();
  Object.values(toast).forEach((f) => f.mockReset());
});

describe('<YearClosingDialog /> offene Zeiteinträge', () => {
  it('nennt Einträge ohne Ende mit Name und Datum und sperrt den Abschluss nicht', async () => {
    const save = await open({
      open_entry_count: 2,
      open_entries: [
        { user_name: 'Petra Schulz', date: `${YEAR}-12-30`, start_time: '08:00' },
        { user_name: 'Jonas Weber', date: `${YEAR}-12-31`, start_time: '07:45' },
      ],
    });
    expect(screen.getByText(`2 Zeiteinträge ohne Ende in ${YEAR}`)).toBeInTheDocument();
    expect(screen.getByText(/Bitte zuerst ausstempeln oder das Ende nachtragen/)).toBeInTheDocument();
    expect(screen.getByText(`Petra Schulz: 30.12.${YEAR} ab 08:00`)).toBeInTheDocument();
    expect(screen.getByText(`Jonas Weber: 31.12.${YEAR} ab 07:45`)).toBeInTheDocument();
    expect(save).toBeEnabled();
    postMock.mockResolvedValue({ data: { employees: [], warning: '2 Zeiteinträge ohne Ende' } });
    fireEvent.click(save);
    await waitFor(() => expect(toast.warning).toHaveBeenCalledWith('2 Zeiteinträge ohne Ende'));
  });

  it('zeigt ohne offene Einträge keine Warnung', async () => {
    await open({ open_entry_count: 0, open_entries: [] });
    expect(screen.queryByText(/ohne Ende/)).toBeNull();
  });
});

describe('<YearClosingDialog /> offenes Vorjahr (#627)', () => {
  it('bittet, zuerst das offene Vorjahr abzuschließen, und sperrt nicht', async () => {
    const save = await open({ previous_year_open: YEAR - 1 });
    expect(screen.getByText(`Bitte zuerst ${YEAR - 1} abschließen`)).toBeInTheDocument();
    expect(screen.getByText(new RegExp(`fehlt der Resturlaub aus ${YEAR - 1} im Übertrag nach ${YEAR + 1}`)))
      .toBeInTheDocument();
    expect(save).toBeEnabled();
  });

  it('schweigt ohne offenes Vorjahr und bei älterem Server', async () => {
    await open({ previous_year_open: null });
    expect(screen.queryByText(/Bitte zuerst/)).toBeNull();
  });
});
