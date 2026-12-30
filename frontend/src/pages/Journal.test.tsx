import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import Journal from './Journal';
import { useUIStore } from '../stores/uiStore';

// 1.30.2: Im eigenen Journal ändern Administratoren direkt, Mitarbeitende per Antrag.
// Die Ansicht bleibt die eigene: Daten aus /journal/me (kein protokollierter Zugriff
// auf Gesundheitsdaten) und der eigene Monatsexport.

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() }));
vi.mock('../api/client', () => ({ default: api }));
const toast = vi.hoisted(() => ({ error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() }));
vi.mock('../contexts/ToastContext', () => ({ useToast: () => toast }));
vi.mock('../api/absenceReasons', () => ({ myReasons: vi.fn().mockResolvedValue([]) }));
let role: 'admin' | 'employee' = 'admin';
vi.mock('../stores/authStore', () => ({
  useAuthStore: (sel: (s: unknown) => unknown) => sel({ user: { id: 'u1', role } }),
}));

const day = {
  date: '2026-06-01', weekday: 'Mo', type: 'work', is_holiday: false, holiday_name: null,
  time_entries: [{
    id: 'te1', start_time: '08:00', end_time: '12:00', break_minutes: 0, net_hours: 4,
    raw_start_time: '07:00', uncredited_minutes: 0, not_credited_minutes: 60, credit_override: false,
  }],
  absences: [] as unknown[], actual_hours: 4, target_hours: 8, balance: -4,
};
const sickDay = {
  ...day, type: 'sick', time_entries: [],
  absences: [{ id: 'ab1', type: 'sick', base_type: 'sick', reason_id: null, hours: 8, start_time: null, end_time: null }],
};
const PENDING = 'Pflicht-Pause-Ausnahme zur Genehmigung eingereicht. Die Änderung wird nach Admin-Freigabe wirksam.';

function show(d: unknown = day) {
  api.get.mockImplementation((url: string) => Promise.resolve({
    data: url.startsWith('/journal/me') ? {
      user: { id: 'u1', first_name: 'Petra', last_name: 'Schulz' }, year: 2026, month: 6, days: [d],
      monthly_summary: { actual_hours: 4, target_hours: 8, balance: -4 }, yearly_overtime: 0,
    } : [],
  }));
  return render(<Journal />);
}
const loads = () => api.get.mock.calls.filter((c) => String(c[0]).startsWith('/journal/me')).length;

beforeEach(() => {
  role = 'admin';
  [api, toast].forEach((m) => Object.values(m).forEach((fn) => fn.mockReset()));
  api.post.mockResolvedValue({ status: 201, data: {} });
  api.put.mockResolvedValue({ status: 200, data: {} });
  api.delete.mockResolvedValue({ status: 204, data: '' });
});

describe('<Journal /> als Administrator', () => {
  it('lädt die eigene Ansicht samt Monatsexport, nie den Verwaltungsweg', async () => {
    show();
    await screen.findByTitle('08:00–12:00 bearbeiten');
    expect(screen.getByRole('button', { name: /PDF/ })).toBeInTheDocument();
    expect(api.get.mock.calls.some((c) => /include_health_data|\/admin\//.test(String(c[0])))).toBe(false);
  });

  it('speichert einen vergangenen Tag direkt über die eigene Route und meldet die Änderung weiter', async () => {
    const stamp = useUIStore.getState().stampVersion;
    show();
    fireEvent.click(await screen.findByTitle('08:00–12:00 bearbeiten'));
    fireEvent.change(screen.getByLabelText('Ende'), { target: { value: '12:30' } });
    const before = loads();
    fireEvent.click(screen.getByTitle('Speichern'));
    await waitFor(() => expect(api.put).toHaveBeenCalledWith(
      '/time-entries/te1', { start_time: '08:00', end_time: '12:30', break_minutes: 0 }));
    await waitFor(() => expect(loads()).toBeGreaterThan(before));
    expect(toast.success).toHaveBeenCalledWith('Gespeichert');
    expect(api.post).not.toHaveBeenCalled();
    expect(useUIStore.getState().stampVersion).toBe(stamp + 1); // Reiter „Einträge“ lädt neu
  });

  it('fügt hinzu, löscht und erkennt an, ohne einen Antrag zu stellen', async () => {
    show();
    fireEvent.click(await screen.findByTitle('Weiteren Eintrag hinzufügen'));
    fireEvent.change(screen.getByLabelText('Beginn'), { target: { value: '14:00' } });
    fireEvent.change(screen.getByLabelText('Ende'), { target: { value: '16:00' } });
    fireEvent.click(screen.getByTitle('Hinzufügen'));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith('/time-entries', {
      date: '2026-06-01', start_time: '14:00', end_time: '16:00', break_minutes: 0 }));

    fireEvent.click(await screen.findByTitle('08:00–12:00 bearbeiten'));
    fireEvent.click(screen.getByTitle('Löschen'));
    fireEvent.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Löschen' }));
    await waitFor(() => expect(api.delete).toHaveBeenCalledWith('/admin/time-entries/te1'));

    expect(screen.queryByRole('button', { name: 'Anrechnung beantragen' })).not.toBeInTheDocument();
    fireEvent.click((await screen.findAllByRole('button', { name: 'Anerkennen' }))[0]);
    fireEvent.click(await screen.findByRole('button', { name: 'Zeit anerkennen' }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith('/admin/time-entries/te1/credit-override'));
    expect(api.post.mock.calls.some((c) => String(c[0]).startsWith('/change-requests'))).toBe(false);
  });

  it('zeigt eine genehmigungspflichtige Pausenausnahme als Antrag, nicht als gespeichert', async () => {
    api.put.mockResolvedValue({ status: 202, data: { status: 'pending_approval', detail: PENDING, warnings: [] } });
    show();
    fireEvent.click(await screen.findByTitle('08:00–12:00 bearbeiten'));
    fireEvent.click(screen.getByTitle('Speichern'));
    await waitFor(() => expect(toast.info).toHaveBeenCalledWith(PENDING));
    expect(toast.success).not.toHaveBeenCalled();
    expect(screen.queryByTitle('Speichern')).not.toBeInTheDocument();
  });

  it('löscht die Abwesenheit nicht, wenn die Arbeitszeit dafür erst beantragt ist', async () => {
    api.post.mockResolvedValue({ status: 202, data: { detail: PENDING } });
    show(sickDay);
    fireEvent.click(await screen.findByTitle('Krank bearbeiten'));
    fireEvent.change(screen.getByLabelText('Art des Eintrags'), { target: { value: 'work' } });
    fireEvent.change(screen.getByLabelText('Beginn'), { target: { value: '08:00' } });
    fireEvent.change(screen.getByLabelText('Ende'), { target: { value: '15:00' } });
    fireEvent.click(screen.getByTitle('Speichern'));
    await waitFor(() => expect(toast.info).toHaveBeenCalledWith(PENDING));
    expect(toast.info).toHaveBeenCalledWith(expect.stringContaining('bleibt eingetragen'));
    expect(api.delete).not.toHaveBeenCalled();
  });
});

describe('<Journal /> für Mitarbeitende', () => {
  it('bleibt beim Antrag', async () => {
    role = 'employee';
    show();
    fireEvent.click(await screen.findByTitle('08:00–12:00 bearbeiten'));
    fireEvent.click(screen.getByTitle('Speichern'));
    expect(await screen.findByPlaceholderText('Begründung eingeben (Pflicht)')).toBeInTheDocument();
    expect(api.put).not.toHaveBeenCalled();
    expect(screen.queryByTitle('Weiteren Eintrag hinzufügen')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Anerkennen' })).not.toBeInTheDocument();
  });
});
