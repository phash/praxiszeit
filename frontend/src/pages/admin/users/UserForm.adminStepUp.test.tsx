import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ToastProvider } from '../../../contexts/ToastContext';
import { useSystemStore } from '../../../stores/systemStore';
import UserForm from './UserForm';

// EXT-01 (Audit 2026-11-28): Admin anlegen und zur Verwaltung befördern nur
// mit der Passwort-Rückfrage der handelnden Person (`current_password`).

const getMock = vi.fn();
const putMock = vi.fn();
const postMock = vi.fn();
vi.mock('../../../api/client', () => ({
  default: {
    get: (...a: unknown[]) => getMock(...a),
    put: (...a: unknown[]) => putMock(...a),
    post: (...a: unknown[]) => postMock(...a),
  },
}));

beforeEach(() => {
  getMock.mockReset().mockResolvedValue({ data: [] });
  putMock.mockReset().mockResolvedValue({ data: {} });
  postMock.mockReset().mockResolvedValue({ data: { user: { id: 'new-user-1' } } });
  useSystemStore.setState({
    info: { deployment_mode: 'onprem', version: '', minimum_wage: { current: 13.9, since: '2026-01-01', next: null } },
    isLoaded: true,
  } as never);
});

const onSaved = vi.fn();

function renderForm(props: Record<string, unknown> = {}) {
  onSaved.mockReset();
  return render(
    <ToastProvider>
      <UserForm onSaved={onSaved} {...props} />
    </ToastProvider>,
  );
}

function formSaveButton() {
  return within(document.getElementById('user-form') as HTMLElement)
    .getByRole('button', { name: /Speichern/i });
}

function fillCreate(role: 'admin' | 'employee') {
  fireEvent.change(screen.getByLabelText(/Benutzername/i), { target: { value: 'pschulz' } });
  fireEvent.change(screen.getByLabelText('Passwort *'), { target: { value: 'NeuesKonto123!' } });
  fireEvent.change(screen.getByLabelText('Vorname'), { target: { value: 'Petra' } });
  fireEvent.change(screen.getByLabelText('Nachname'), { target: { value: 'Schulz' } });
  fireEvent.change(screen.getByLabelText('Rolle'), { target: { value: role } });
}

const editEmployee = {
  id: 'u1', username: 'pschulz', first_name: 'Petra', last_name: 'Schulz', role: 'employee',
  weekly_hours: 40, vacation_days: 30, work_days_per_week: 5, track_hours: true, is_active: true,
} as never;
const editAdmin = { ...(editEmployee as object), role: 'admin' } as never;

// PR-590-Review F18: Pflichttext des Servers (422 ohne `current_password`),
// direkt aus dem Router gelesen — weicht der Text im Formular ab, wird der Test rot.
function serverStepUpDetail(): string {
  const src = readFileSync(resolve(__dirname, '../../../../../backend/app/routers/admin_users.py'), 'utf-8');
  const m = src.match(/ADMIN_STEPUP_REQUIRED_DETAIL = \(\s*"([^"]+)"\s*\)/);
  if (!m) throw new Error('ADMIN_STEPUP_REQUIRED_DETAIL nicht gefunden');
  return m[1];
}

describe('EXT-01: Passwort-Rückfrage beim Vergeben von Verwaltungsrechten', () => {
  it('Anlegen mit Rolle Administrator fragt erst nach dem eigenen Passwort', async () => {
    renderForm();
    fillCreate('admin');
    fireEvent.click(formSaveButton());
    const dialog = await screen.findByRole('dialog');
    expect(postMock).not.toHaveBeenCalled();
    fireEvent.change(within(dialog).getByLabelText('Ihr Passwort'), { target: { value: 'MeinAdminPw1' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Bestätigen und speichern' }));
    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
    const payload = postMock.mock.calls[0][1];
    expect(payload).toMatchObject({ role: 'admin', password: 'NeuesKonto123!', current_password: 'MeinAdminPw1' });
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('Anlegen als Mitarbeiter:in braucht keine Rückfrage', async () => {
    renderForm();
    fillCreate('employee');
    fireEvent.click(formSaveButton());
    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
    expect(postMock.mock.calls[0][1]).not.toHaveProperty('current_password');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('Befördern zur Verwaltung fragt nach dem Passwort und schickt es mit', async () => {
    renderForm({ editUser: editEmployee });
    fireEvent.change(screen.getByLabelText('Rolle'), { target: { value: 'admin' } });
    fireEvent.click(formSaveButton());
    const dialog = await screen.findByRole('dialog');
    expect(putMock).not.toHaveBeenCalled();
    fireEvent.change(within(dialog).getByLabelText('Ihr Passwort'), { target: { value: 'MeinAdminPw1' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Bestätigen und speichern' }));
    await waitFor(() => expect(putMock).toHaveBeenCalled());
    const call = putMock.mock.calls.find((c) => /\/admin\/users\/u1$/.test(String(c[0])))!;
    expect(call[1]).toMatchObject({ role: 'admin', current_password: 'MeinAdminPw1' });
  });

  it('Bearbeiten einer bestehenden Verwaltung (Rolle unverändert) fragt nicht', async () => {
    renderForm({ editUser: editAdmin });
    fireEvent.click(formSaveButton());
    await waitFor(() => expect(putMock).toHaveBeenCalled());
    const call = putMock.mock.calls.find((c) => /\/admin\/users\/u1$/.test(String(c[0])))!;
    expect(call[1]).not.toHaveProperty('current_password');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('falsches Passwort: Dialog bleibt offen, Meldung des Servers erscheint, nichts gilt als gespeichert', async () => {
    postMock.mockReset().mockRejectedValue({
      isAxiosError: true,
      response: { status: 400, data: { detail: 'Passwort ist falsch' } },
    });
    renderForm();
    fillCreate('admin');
    fireEvent.click(formSaveButton());
    const dialog = await screen.findByRole('dialog');
    fireEvent.change(within(dialog).getByLabelText('Ihr Passwort'), { target: { value: 'falsch' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Bestätigen und speichern' }));
    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
    expect(await screen.findByText('Passwort ist falsch')).toBeInTheDocument();
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(onSaved).not.toHaveBeenCalled();
  });

  it('Abbrechen der Rückfrage speichert nichts', async () => {
    renderForm({ editUser: editEmployee });
    fireEvent.change(screen.getByLabelText('Rolle'), { target: { value: 'admin' } });
    fireEvent.click(formSaveButton());
    const dialog = await screen.findByRole('dialog');
    fireEvent.click(within(dialog).getByRole('button', { name: 'Abbrechen' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(putMock).not.toHaveBeenCalled();
  });

  it('Server verlangt die Rückfrage unerwartet (Rolle zwischenzeitlich geändert): Dialog öffnet sich, mit Passwort wird gespeichert', async () => {
    const detail = serverStepUpDetail();
    putMock.mockReset()
      .mockRejectedValueOnce({ isAxiosError: true, response: { status: 422, data: { detail } } })
      .mockResolvedValue({ data: {} });
    // Formular kennt die Person noch als Verwaltung → keine Rückfrage vorab
    renderForm({ editUser: editAdmin });
    fireEvent.click(formSaveButton());
    const dialog = await screen.findByRole('dialog');
    expect(putMock).toHaveBeenCalledTimes(1);
    expect(onSaved).not.toHaveBeenCalled();
    fireEvent.change(within(dialog).getByLabelText('Ihr Passwort'), { target: { value: 'MeinAdminPw1' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Bestätigen und speichern' }));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    const calls = putMock.mock.calls.filter((c) => /\/admin\/users\/u1$/.test(String(c[0])));
    expect(calls).toHaveLength(2);
    expect(calls[1][1]).toMatchObject({ role: 'admin', current_password: 'MeinAdminPw1' });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('andere 422 öffnet den Dialog nicht', async () => {
    putMock.mockReset().mockRejectedValue({
      isAxiosError: true, response: { status: 422, data: { detail: 'Ungültige Eingabe' } },
    });
    renderForm({ editUser: editAdmin });
    fireEvent.click(formSaveButton());
    expect(await screen.findByText('Ungültige Eingabe')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});
