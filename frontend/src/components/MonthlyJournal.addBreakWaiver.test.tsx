import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import MonthlyJournal from './MonthlyJournal';
import { useSystemStore } from '../stores/systemStore';
import { BREAK_EXCEPTION_DISABLED_HINT } from '../utils/breakWaiverRetry';

// Audit R2-C-02: Verwaltung, Monatsjournal, „+“ Eintrag anlegen. Lehnt der
// Server wegen § 4 ArbZG ab, fragt das Anlegen wie das Bearbeiten derselben
// Tabelle (submitWithBreakWaiver) nach einer Begründung und sendet erneut.
// Ist die Ausnahme in der Praxis abgeschaltet, kommt nur der Hinweis.

const getMock = vi.fn();
const postMock = vi.fn();
vi.mock('../api/client', () => ({
  default: {
    get: (...a: unknown[]) => getMock(...a),
    post: (...a: unknown[]) => postMock(...a),
    put: vi.fn(),
    delete: vi.fn(),
  },
}));
const toastError = vi.fn();
vi.mock('../contexts/ToastContext', () => ({
  useToast: () => ({ error: toastError, success: vi.fn(), info: vi.fn(), warning: vi.fn() }),
}));
vi.mock('../api/absenceReasons', () => ({ myReasons: vi.fn().mockResolvedValue([]) }));

const day = {
  date: '2026-06-01', weekday: 'Mo', type: 'empty' as const, is_holiday: false, holiday_name: null,
  time_entries: [], absences: [], actual_hours: 0, target_hours: 8, balance: -8,
};
const journal = {
  user: { id: 'u1', first_name: 'Petra', last_name: 'Schulz' }, year: 2026, month: 6, days: [day],
  monthly_summary: { actual_hours: 0, target_hours: 8, balance: -8 }, yearly_overtime: 0,
};
const S4 = 'Nach spätestens 6 Stunden Arbeit am Stück ist eine Pause nötig (§4 ArbZG Satz 3).';
const reject = (detail: string) => Promise.reject({ response: { status: 400, data: { detail } } });

let promptSpy: ReturnType<typeof vi.spyOn>;
beforeEach(() => {
  getMock.mockReset(); postMock.mockReset(); toastError.mockReset();
  getMock.mockImplementation((url: string) =>
    Promise.resolve({ data: url.includes('/journal') ? journal : [] }));
  promptSpy = vi.spyOn(window, 'prompt');
});
afterEach(() => {
  promptSpy.mockRestore();
  useSystemStore.setState({ info: null, isLoaded: false });
});

async function addEntry(container: HTMLElement) {
  fireEvent.click(await screen.findByTitle('Weiteren Eintrag hinzufügen'));
  const [von, bis] = Array.from(container.querySelectorAll('input[type="time"]'));
  fireEvent.change(von, { target: { value: '07:00' } });
  fireEvent.change(bis, { target: { value: '15:00' } });
  fireEvent.click(screen.getByTitle('Hinzufügen'));
}

describe('<MonthlyJournal /> Anlegen mit § 4-Ausnahme (R2-C-02)', () => {
  it('fragt nach einer Begründung und sendet erneut mit break_waiver_reason', async () => {
    useSystemStore.setState({ info: { deployment_mode: 'onprem', version: '' }, isLoaded: true });
    postMock.mockImplementationOnce(() => reject(S4)).mockResolvedValueOnce({ data: { warnings: [] } });
    promptSpy.mockReturnValue('Notfall in der Praxis, keine Ablösung');
    const { container } = render(<MonthlyJournal userId="u1" isAdminView />);
    await addEntry(container);
    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(2));
    expect(promptSpy).toHaveBeenCalledTimes(1);
    expect(postMock.mock.calls[1][0]).toBe('/admin/users/u1/time-entries');
    expect(postMock.mock.calls[1][1]).toMatchObject({
      date: '2026-06-01', start_time: '07:00', end_time: '15:00',
      break_waiver_reason: 'Notfall in der Praxis, keine Ablösung',
    });
    expect(toastError).not.toHaveBeenCalled();
  });

  it('Ausnahme abgeschaltet: kein Dialog, Hinweis als Fehlermeldung', async () => {
    useSystemStore.setState({
      info: { deployment_mode: 'onprem', version: '', break_exception_allowed: false }, isLoaded: true,
    });
    postMock.mockImplementationOnce(() => reject(`${S4} ${BREAK_EXCEPTION_DISABLED_HINT}`));
    const { container } = render(<MonthlyJournal userId="u1" isAdminView />);
    await addEntry(container);
    await waitFor(() => expect(toastError).toHaveBeenCalled());
    expect(promptSpy).not.toHaveBeenCalled();
    expect(postMock).toHaveBeenCalledTimes(1);
    expect(toastError.mock.calls[0][0]).toContain(BREAK_EXCEPTION_DISABLED_HINT);
  });
});
