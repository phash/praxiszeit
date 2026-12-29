import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import VacationStartField from './VacationStartField';

const getMock = vi.fn();
const putMock = vi.fn();
vi.mock('../../../api/client', () => ({
  default: { get: (...a: unknown[]) => getMock(...a), put: (...a: unknown[]) => putMock(...a) },
}));
const toast = { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() };
vi.mock('../../../contexts/ToastContext', () => ({ useToast: () => toast }));

const YEAR = new Date().getFullYear();
const answer = (taken: number | null, extra: object = {}) => ({
  data: {
    year: YEAR, closed: false, open_count: 0, ...extra,
    rows: [
      { user_id: 'u9', first_name: 'Jonas', last_name: 'Weber', taken_before_days: 5, remaining_days: 3 },
      { user_id: 'u1', first_name: 'Petra', last_name: 'Schulz', taken_before_days: taken, remaining_days: 18 },
    ],
  },
});

beforeEach(() => {
  getMock.mockReset();
  putMock.mockReset();
  Object.values(toast).forEach((f) => f.mockReset());
});

describe('<VacationStartField /> in der Vorjahresübernahme', () => {
  it('zeigt die Angabe der Person und speichert eine Änderung nur für sie', async () => {
    getMock.mockResolvedValue(answer(12));
    const onSaved = vi.fn();
    render(<VacationStartField userId="u1" year={YEAR} onSaved={onSaved} />);
    const input = await screen.findByLabelText(`Vor dem Start ${YEAR} genommen (Tage)`);
    expect(input).toHaveValue('12');
    const save = screen.getByRole('button', { name: 'Angabe speichern' });
    expect(save).toBeDisabled();
    fireEvent.change(input, { target: { value: '9,5' } });
    putMock.mockResolvedValue(answer(9.5, { warning: 'Jahresabschluss bereits erfolgt' }));
    fireEvent.click(save);
    await waitFor(() => expect(putMock).toHaveBeenCalledWith(`/admin/vacation-start/${YEAR}`, {
      items: [{ user_id: 'u1', taken_before_days: 9.5 }],
    }));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    expect(toast.warning).toHaveBeenCalledWith('Jahresabschluss bereits erfolgt');
    await waitFor(() => expect(save).toBeDisabled());
    expect(input).toHaveValue('9,5');
  });

  it('leert die Angabe mit null, nicht mit 0', async () => {
    getMock.mockResolvedValue(answer(12));
    render(<VacationStartField userId="u1" year={YEAR} onSaved={vi.fn()} />);
    fireEvent.change(await screen.findByLabelText(/Vor dem Start/), { target: { value: '' } });
    putMock.mockResolvedValue(answer(null));
    fireEvent.click(screen.getByRole('button', { name: 'Angabe speichern' }));
    await waitFor(() => expect(putMock).toHaveBeenCalledWith(`/admin/vacation-start/${YEAR}`, {
      items: [{ user_id: 'u1', taken_before_days: null }],
    }));
  });

  it('fragt ein künftiges Jahr nicht ab und zeigt ohne Zeile nichts', async () => {
    getMock.mockResolvedValue(answer(12));
    const { container, rerender } = render(<VacationStartField userId="u1" year={YEAR + 1} onSaved={vi.fn()} />);
    expect(getMock).not.toHaveBeenCalled();
    rerender(<VacationStartField userId="fremd" year={YEAR} onSaved={vi.fn()} />);
    await waitFor(() => expect(getMock).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });
});
