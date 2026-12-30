import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import MonthlyJournal from './MonthlyJournal';
import { useSystemStore } from '../stores/systemStore';
import { changePreview, confirmRequest } from '../test/requestPreview';
import { httpError, MAX_HOURS_FIELD, MAX_HOURS_MISSING, REASON } from '../test/maxHours';

const getMock = vi.fn();
const postMock = vi.fn();
const putMock = vi.fn();
vi.mock('../api/client', () => ({
  default: {
    get: (...a: unknown[]) => getMock(...a), post: (...a: unknown[]) => postMock(...a),
    put: (...a: unknown[]) => putMock(...a), delete: vi.fn(),
  },
}));
const toast = { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() };
vi.mock('../contexts/ToastContext', () => ({ useToast: () => toast }));
vi.mock('../api/absenceReasons', () => ({ myReasons: vi.fn().mockResolvedValue([]) }));

const entry = {
  id: 'te1', start_time: '08:00', end_time: '16:30', break_minutes: 30, net_hours: 8,
  max_hours_exception_reason: null as string | null,
};
const longEntry = { ...entry, end_time: '19:15', break_minutes: 45, net_hours: 10.5 };

function mockJournal(entries: object[]) {
  const data = {
    user: { id: 'u1', first_name: 'Petra', last_name: 'Schulz' }, year: 2026, month: 6,
    days: [{
      date: '2026-06-01', weekday: 'Mo', type: entries.length ? 'work' : 'empty', is_holiday: false, holiday_name: null,
      time_entries: entries, absences: [], actual_hours: 8, target_hours: 8, balance: 0,
    }],
    monthly_summary: { actual_hours: 8, target_hours: 8, balance: 0 }, yearly_overtime: 0,
  };
  getMock.mockImplementation((url: string) => Promise.resolve({ data: url.includes('/journal') ? data : [] }));
}

beforeEach(() => {
  [getMock, postMock, putMock, ...Object.values(toast)].forEach((m) => m.mockReset());
  useSystemStore.setState({ info: { deployment_mode: 'onprem', version: '' }, isLoaded: true });
});

const edit = async () => fireEvent.click(await screen.findByTitle(/bearbeiten$/));
const setEnd = (v: string) => fireEvent.change(screen.getByLabelText('Ende'), { target: { value: v } });

describe('<MonthlyJournal /> mehr als 10 Stunden', () => {
  it('zeigt die gespeicherte Begründung am Eintrag', async () => {
    mockJournal([{ ...longEntry, max_hours_exception_reason: REASON }]);
    render(<MonthlyJournal userId="u1" isAdminView={false} />);
    expect((await screen.findAllByText(`Mehr als 10 Stunden: ${REASON}`)).length).toBeGreaterThan(0);
  });

  it.each([
    ['Verwaltung', { isAdminView: true }, '/admin/time-entries/te1'],
    ['eigenes Journal eines Administrators', { isAdminView: false, canEditDirectly: true }, '/time-entries/te1'],
  ])('%s: fragt nach und speichert mit Begründung', async (_n, props, url) => {
    mockJournal([entry]);
    putMock.mockRejectedValueOnce(httpError(422, MAX_HOURS_MISSING)).mockResolvedValue({ status: 200, data: {} });
    render(<MonthlyJournal userId="u1" {...props} />);
    await edit();
    expect(screen.queryByLabelText(MAX_HOURS_FIELD)).not.toBeInTheDocument();
    setEnd('19:15');
    fireEvent.click(screen.getByTitle('Speichern'));
    fireEvent.change(await screen.findByLabelText(MAX_HOURS_FIELD), { target: { value: REASON } });
    fireEvent.click(screen.getByRole('button', { name: 'Mit Begründung speichern' }));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Gespeichert'));
    expect(putMock).toHaveBeenLastCalledWith(url,
      expect.objectContaining({ end_time: '19:15', max_hours_exception_reason: REASON }));
  });

  it('Tag liegt schon über 10 Stunden: Begründung lässt sich beim Bearbeiten nachtragen', async () => {
    mockJournal([longEntry]);
    putMock.mockResolvedValue({ status: 200, data: {} });
    render(<MonthlyJournal userId="u1" isAdminView />);
    await edit();
    const field = screen.getByLabelText(MAX_HOURS_FIELD);
    fireEvent.change(field, { target: { value: 'kurz' } });
    fireEvent.click(screen.getByTitle('Speichern'));
    expect(field).toHaveAccessibleDescription(/zu kurz/);
    expect(putMock).not.toHaveBeenCalled();
    fireEvent.change(field, { target: { value: REASON } });
    fireEvent.click(screen.getByTitle('Speichern'));
    await waitFor(() => expect(putMock).toHaveBeenCalledWith('/admin/time-entries/te1',
      expect.objectContaining({ max_hours_exception_reason: REASON })));
  });

  it('leer gelassen geht kein Feld mit; § 18-befreite Personen werden nicht gefragt', async () => {
    mockJournal([longEntry]);
    putMock.mockResolvedValue({ status: 200, data: {} });
    const { unmount } = render(<MonthlyJournal userId="u1" isAdminView />);
    await edit();
    fireEvent.click(screen.getByTitle('Speichern'));
    await waitFor(() => expect(putMock).toHaveBeenCalled());
    expect(putMock.mock.calls[0][1]).not.toHaveProperty('max_hours_exception_reason');
    unmount();
    render(<MonthlyJournal userId="u1" isAdminView exemptFromArbzg />);
    await edit();
    expect(screen.queryByLabelText(MAX_HOURS_FIELD)).not.toBeInTheDocument();
  });

  it('Mitarbeitende: der Antrag fragt nach und trägt die Begründung', async () => {
    mockJournal([entry]);
    postMock.mockImplementation((url: string, body: Record<string, unknown>) => {
      if (!body.proposed_max_hours_exception_reason) return Promise.reject(httpError(422, MAX_HOURS_MISSING));
      return Promise.resolve({ data: url.endsWith('/preview') ? changePreview() : { warnings: [] } });
    });
    render(<MonthlyJournal userId="u1" isAdminView={false} />);
    await edit();
    setEnd('19:15');
    fireEvent.click(screen.getByTitle('Speichern'));
    fireEvent.change(await screen.findByLabelText('Begründung'), { target: { value: 'vergessen' } });
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    const field = await screen.findByLabelText(MAX_HOURS_FIELD);
    await waitFor(() => expect(field).toHaveFocus());
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    expect(field).toHaveAccessibleDescription(/Bitte begründen/);
    expect(postMock).toHaveBeenCalledTimes(1);
    fireEvent.change(field, { target: { value: REASON } });
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await confirmRequest();
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Änderungsantrag eingereicht'));
    expect(postMock).toHaveBeenLastCalledWith('/change-requests/',
      expect.objectContaining({ proposed_max_hours_exception_reason: REASON }));
  });
});
