import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import TimeTracking from './TimeTracking';
import { useSystemStore } from '../stores/systemStore';
import { httpError, MAX_HOURS_FIELD, MAX_HOURS_MISSING, REASON } from '../test/maxHours';

const getMock = vi.fn();
const putMock = vi.fn();
const postMock = vi.fn();
vi.mock('../api/client', () => ({
  default: {
    get: (...a: unknown[]) => getMock(...a), put: (...a: unknown[]) => putMock(...a),
    post: (...a: unknown[]) => postMock(...a), delete: vi.fn(),
  },
}));
const toast = { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() };
vi.mock('../contexts/ToastContext', () => ({ useToast: () => toast }));
let user = { id: 'u1', role: 'employee', weekly_hours: 40, work_days_per_week: 5, exempt_from_arbzg: false };
vi.mock('../stores/authStore', () => ({ useAuthStore: () => ({ user }) }));
vi.mock('../stores/uiStore', () => ({ useUIStore: () => ({ stampVersion: 0 }) }));

const TODAY = '2026-06-02';
const REQUEST_HINT = /Beim Speichern wird daraus ein Antrag/;
const stamped = {
  id: 'te1', date: TODAY, start_time: '08:00:00', end_time: '19:15:00', break_minutes: 45, net_hours: 10.5,
  note: '', is_editable: true, warnings: [], is_sunday_or_holiday: false, is_night_work: false,
};
const PENDING = {
  status: 202,
  data: {
    status: 'pending_approval', change_request_id: 'cr1',
    detail: 'Mehr als 10 Stunden am Tag muss die Verwaltung genehmigen. Der Antrag ist eingereicht; der Eintrag wird mit der Genehmigung wirksam.',
    warnings: ['MAX_HOURS_PENDING: Tagesarbeitszeit würde 10:30 h betragen und überschreitet die gesetzliche Höchstgrenze von 10 h (§3 ArbZG).'],
  },
};

function mockEntries(entries: object[], clock: object = {}) {
  getMock.mockImplementation((url: string) => {
    if (url.includes('/clock-status')) return Promise.resolve({ data: clock });
    if (url.startsWith('/time-entries?')) return Promise.resolve({ data: entries });
    return Promise.resolve({ data: url.includes('/settings') ? {} : [] });
  });
}
const set = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const save = () => fireEvent.submit(document.getElementById('time-entry-form') as HTMLFormElement);

async function newLongEntry() {
  render(<MemoryRouter><TimeTracking /></MemoryRouter>);
  await screen.findAllByText(/Keine Einträge|06:00|08:00/);
  fireEvent.click(screen.getByRole('button', { name: 'Neuer Eintrag' }));
  set('Von', '08:00'); set('Bis', '19:15'); set('Pause (Min.)', '45');
}

beforeEach(() => {
  [getMock, putMock, postMock, ...Object.values(toast)].forEach((m) => m.mockReset());
  user = { ...user, role: 'employee', exempt_from_arbzg: false };
  useSystemStore.setState({ info: { deployment_mode: 'onprem', version: '' }, isLoaded: true });
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date(2026, 5, 2, 20, 0));
});
afterEach(() => { vi.useRealTimers(); });

describe('<TimeTracking /> mehr als 10 Stunden', () => {
  it('Mitarbeitende: Feld mit Hinweis auf den Antrag, 202 wird gemeldet', async () => {
    mockEntries([]);
    postMock.mockRejectedValueOnce(httpError(422, MAX_HOURS_MISSING)).mockResolvedValue(PENDING);
    await newLongEntry();
    const field = screen.getByLabelText(MAX_HOURS_FIELD);
    expect(screen.getByText(REQUEST_HINT)).toBeInTheDocument();
    expect(screen.getByText(/macht sie nicht automatisch zulässig/)).toBeInTheDocument();

    save(); // ohne Begründung: Meldung des Servers am Feld
    await waitFor(() => expect(field).toHaveAccessibleDescription(/würde 10:30 h betragen/));
    await waitFor(() => expect(field).toHaveFocus());
    expect(toast.error).not.toHaveBeenCalled();

    fireEvent.change(field, { target: { value: 'kurz' } });
    save();
    expect(field).toHaveAccessibleDescription(/mindestens 10 Zeichen/);
    expect(postMock).toHaveBeenCalledTimes(1);

    fireEvent.change(field, { target: { value: REASON } });
    save();
    await waitFor(() => expect(toast.info).toHaveBeenCalledWith(PENDING.data.detail));
    expect(postMock.mock.calls[1][1]).toMatchObject({ end_time: '19:15', max_hours_exception_reason: REASON });
    expect(toast.warning).toHaveBeenCalledWith(expect.stringMatching(/^Zur Genehmigung eingereicht: Tagesarbeitszeit/));
    expect(toast.success).not.toHaveBeenCalled();
  });

  it('genau 10:00 h: kein Feld; darüber und wieder zurück: die Begründung geht nicht mit', async () => {
    mockEntries([]);
    postMock.mockResolvedValue({ status: 201, data: { ...stamped, warnings: [] } });
    await newLongEntry();
    fireEvent.change(screen.getByLabelText(MAX_HOURS_FIELD), { target: { value: REASON } });
    set('Bis', '18:45');
    expect(screen.queryByLabelText(MAX_HOURS_FIELD)).not.toBeInTheDocument();
    save();
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    expect(postMock.mock.calls[0][1]).not.toHaveProperty('max_hours_exception_reason');
  });

  it('zählt die angerechnete Zeit: mit Arbeitsblöcken bis 17:00 kein Feld', async () => {
    mockEntries([], { blocks_today: [{ start: '08:00', end: '17:00' }], tenant_grace_minutes: 15 });
    await newLongEntry();
    await waitFor(() => expect(screen.queryByLabelText(MAX_HOURS_FIELD)).not.toBeInTheDocument());
  });

  it('zählt die Einträge des Tages zusammen', async () => {
    mockEntries([{ ...stamped, start_time: '06:00:00', end_time: '07:30:00', break_minutes: 0, net_hours: 1.5 }]);
    await newLongEntry();
    set('Bis', '17:15'); // 8:30 h + 1:30 h = genau 10 h
    expect(screen.queryByLabelText(MAX_HOURS_FIELD)).not.toBeInTheDocument();
    set('Bis', '17:16');
    expect(screen.getByLabelText(MAX_HOURS_FIELD)).toBeInTheDocument();
  });

  it('Verwaltung: Feld ohne Antragshinweis; § 18-befreit: kein Feld', async () => {
    user = { ...user, role: 'admin' };
    mockEntries([]);
    await newLongEntry();
    expect(screen.getByLabelText(MAX_HOURS_FIELD)).toBeInTheDocument();
    expect(screen.queryByText(REQUEST_HINT)).not.toBeInTheDocument();
  });

  it('§ 18-befreit: kein Feld', async () => {
    user = { ...user, exempt_from_arbzg: true };
    mockEntries([]);
    await newLongEntry();
    expect(screen.queryByLabelText(MAX_HOURS_FIELD)).not.toBeInTheDocument();
  });

  it('gestempelter Tag: nachtragen und verkürzen ohne Antragshinweis, verlängern mit', async () => {
    mockEntries([stamped]);
    putMock.mockResolvedValue({ status: 200, data: { ...stamped, warnings: [] } });
    render(<MemoryRouter><TimeTracking /></MemoryRouter>);
    fireEvent.click((await screen.findAllByLabelText(/bearbeiten$/))[0]);
    const field = screen.getByLabelText(MAX_HOURS_FIELD);
    expect(screen.queryByText(REQUEST_HINT)).not.toBeInTheDocument();
    set('Bis', '19:10');
    expect(screen.queryByText(REQUEST_HINT)).not.toBeInTheDocument();
    set('Bis', '19:30');
    expect(screen.getByText(REQUEST_HINT)).toBeInTheDocument();
    set('Bis', '19:15');
    fireEvent.change(field, { target: { value: REASON } });
    save();
    await waitFor(() => expect(putMock).toHaveBeenCalledWith('/time-entries/te1',
      expect.objectContaining({ max_hours_exception_reason: REASON })));
  });

  it('gespeicherte Begründung: ein anderer Text wird ein Antrag, bei der Verwaltung nicht', async () => {
    mockEntries([{ ...stamped, max_hours_exception_reason: REASON }]);
    const { unmount } = render(<MemoryRouter><TimeTracking /></MemoryRouter>);
    fireEvent.click((await screen.findAllByLabelText(/bearbeiten$/))[0]);
    expect(screen.queryByText(REQUEST_HINT)).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(MAX_HOURS_FIELD), { target: { value: `${REASON}, zweiter Fall` } });
    expect(screen.getByText(REQUEST_HINT)).toBeInTheDocument();
    unmount();

    user = { ...user, role: 'admin' };
    render(<MemoryRouter><TimeTracking /></MemoryRouter>);
    fireEvent.click((await screen.findAllByLabelText(/bearbeiten$/))[0]);
    fireEvent.change(screen.getByLabelText(MAX_HOURS_FIELD), { target: { value: `${REASON}, zweiter Fall` } });
    expect(screen.queryByText(REQUEST_HINT)).not.toBeInTheDocument();
  });

  it('automatisch geschlossen: auch das Verkürzen wird ein Antrag', async () => {
    mockEntries([{ ...stamped, end_time: '23:59:00', net_hours: 15.2333, auto_closed: true }]);
    render(<MemoryRouter><TimeTracking /></MemoryRouter>);
    fireEvent.click((await screen.findAllByLabelText(/bearbeiten$/))[0]);
    set('Bis', '19:15');
    expect(screen.getByText(REQUEST_HINT)).toBeInTheDocument();
  });
});
