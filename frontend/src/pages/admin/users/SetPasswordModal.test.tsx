import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';

const postMock = vi.fn();
const toastError = vi.fn();
vi.mock('../../../api/client', () => ({ default: { post: (...a: unknown[]) => postMock(...a) } }));
vi.mock('../../../contexts/ToastContext', () => ({
  useToast: () => ({ success: vi.fn(), error: toastError, warning: vi.fn(), info: vi.fn() }),
}));

import SetPasswordModal from './SetPasswordModal';

describe('SetPasswordModal', () => {
  it('user-09: Klick auf den Hintergrund schließt nicht (getipptes Passwort bleibt)', () => {
    const onClose = vi.fn();
    render(<SetPasswordModal userId="u1" userName="Jane Doe" onClose={onClose} />);
    fireEvent.click(screen.getByTestId('password-backdrop'));
    expect(onClose).not.toHaveBeenCalled();
  });

  // EXT-01 (Audit 2026-11-28): fremdes Passwort setzen nur mit dem eigenen.
  it('EXT-01: verlangt das eigene Passwort und schickt es getrennt vom neuen mit', async () => {
    postMock.mockReset().mockResolvedValue({ data: {} });
    const onClose = vi.fn();
    render(<SetPasswordModal userId="u1" userName="Petra Schulz" onClose={onClose} />);
    fireEvent.change(screen.getByLabelText('Neues Passwort'), { target: { value: 'NeuesKennwort1' } });
    const submit = screen.getByRole('button', { name: 'Passwort setzen' });
    expect(submit).toBeDisabled();
    fireEvent.change(screen.getByLabelText('Ihr Passwort'), { target: { value: 'MeinAdminPw1' } });
    expect(submit).toBeEnabled();
    fireEvent.click(submit);
    await waitFor(() => expect(postMock).toHaveBeenCalledWith(
      '/admin/users/u1/set-password',
      { password: 'NeuesKennwort1', current_password: 'MeinAdminPw1' },
    ));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
  });

  it('EXT-01: falsches eigenes Passwort zeigt die Servermeldung, Dialog bleibt offen', async () => {
    postMock.mockReset().mockRejectedValue({ response: { status: 400, data: { detail: 'Passwort ist falsch' } } });
    toastError.mockReset();
    const onClose = vi.fn();
    render(<SetPasswordModal userId="u1" userName="Petra Schulz" onClose={onClose} />);
    fireEvent.change(screen.getByLabelText('Neues Passwort'), { target: { value: 'NeuesKennwort1' } });
    fireEvent.change(screen.getByLabelText('Ihr Passwort'), { target: { value: 'falsch' } });
    fireEvent.click(screen.getByRole('button', { name: 'Passwort setzen' }));
    await waitFor(() => expect(toastError).toHaveBeenCalledWith('Passwort ist falsch'));
    expect(onClose).not.toHaveBeenCalled();
  });
});
