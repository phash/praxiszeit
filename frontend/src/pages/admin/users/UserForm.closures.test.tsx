import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ToastProvider } from '../../../contexts/ToastContext';
import UserForm from './UserForm';

const getMock = vi.fn();
vi.mock('../../../api/client', () => ({
  default: { get: (...a: unknown[]) => getMock(...a), put: vi.fn(), post: vi.fn() },
}));

beforeEach(() => { getMock.mockReset().mockResolvedValue({ data: [] }); });

const base = {
  id: 'u1', username: 'jd', first_name: 'Jane', last_name: 'Doe', role: 'employee',
  weekly_hours: 40, vacation_days: 30, work_days_per_week: 5, track_hours: true,
  is_active: true, use_daily_schedule: false,
};

function renderForm(editUser?: Record<string, unknown>) {
  return render(<ToastProvider><UserForm onSaved={() => {}} editUser={editUser as never} /></ToastProvider>);
}

describe('Teilnahme an Betriebsferien nachträglich umschalten (R-RF-02)', () => {
  it('einschalten: sagt vor dem Speichern, dass auch vergangene Betriebsferien gebucht werden', () => {
    renderForm({ ...base, first_work_day: '2026-01-01', receives_company_closures: false });
    expect(screen.queryByTestId('closure-participation-notice')).toBeNull();
    fireEvent.click(screen.getByLabelText(/Nimmt an Betriebsferien teil/));
    const n = screen.getByTestId('closure-participation-notice');
    expect(n).toHaveTextContent(/auch vergangene/);
    expect(n).toHaveTextContent(/kostet .*Urlaub/);
  });

  it('einschalten ohne Ersten Arbeitstag: nur laufende und künftige (wie beim Anlegen)', () => {
    renderForm({ ...base, receives_company_closures: false });
    fireEvent.click(screen.getByLabelText(/Nimmt an Betriebsferien teil/));
    const n = screen.getByTestId('closure-participation-notice');
    expect(n).toHaveTextContent(/laufenden und künftigen/);
    expect(n).not.toHaveTextContent(/auch vergangene/);
  });

  it('ausschalten: sagt, dass künftige Schließtage entfernt werden, vergangene bleiben', () => {
    renderForm({ ...base, receives_company_closures: true });
    fireEvent.click(screen.getByLabelText(/Nimmt an Betriebsferien teil/));
    const n = screen.getByTestId('closure-participation-notice');
    expect(n).toHaveTextContent(/ab morgen/);
    expect(n).toHaveTextContent(/bleiben/);
  });

  it('zurück auf den gespeicherten Stand: kein Hinweis', () => {
    renderForm({ ...base, receives_company_closures: true });
    const cb = screen.getByLabelText(/Nimmt an Betriebsferien teil/);
    fireEvent.click(cb);
    fireEvent.click(cb);
    expect(screen.queryByTestId('closure-participation-notice')).toBeNull();
  });

  it('beim Anlegen kein Hinweis', () => {
    renderForm();
    fireEvent.click(screen.getByLabelText(/Nimmt an Betriebsferien teil/));
    expect(screen.queryByTestId('closure-participation-notice')).toBeNull();
  });
});
