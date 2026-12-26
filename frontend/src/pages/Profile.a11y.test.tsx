import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import Profile from './Profile';

// Audit R2-C-01 (WCAG 4.1.3): Fehlermeldungen beim Passwortwechsel und bei der
// 2FA müssen Bildschirmlesern angesagt werden (Live-Region), das Passwortfeld
// verweist auf die Meldung. R2-C-07: der QR-Code trägt einen zugänglichen Namen.

const h = vi.hoisted(() => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() },
  toast: { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() },
  store: { user: null as any, setUser: vi.fn(), setTokens: vi.fn(), impersonation: null as any },
}));

vi.mock('../api/client', () => ({ default: h.api }));
vi.mock('../contexts/ToastContext', () => ({ useToast: () => h.toast }));
vi.mock('../components/MyWorkScheduleCard', () => ({ default: () => null }));
vi.mock('../components/MyQualificationsCard', () => ({ default: () => null }));
vi.mock('../stores/authStore', () => ({ useAuthStore: () => h.store }));

const USER = {
  id: 'u1', username: 'employee', email: 'employee@test.de', first_name: 'Petra', last_name: 'Schulz',
  role: 'employee', vacation_days: 30, is_active: true, track_hours: true,
  totp_enabled: false, calendar_color: null,
};

beforeEach(() => {
  vi.clearAllMocks();
  h.store.user = { ...USER };
  h.store.impersonation = null;
});

describe('<Profile /> Fehlermeldungen als Live-Region', () => {
  it('Passwort ändern: Ablehnung erscheint als role=alert, Feld verweist darauf', async () => {
    h.api.post.mockRejectedValue({ response: { status: 422, data: { detail: 'Dieses Passwort ist zu leicht zu erraten.' } } });
    render(<Profile />);
    fireEvent.click(screen.getByText('Ändern'));
    fireEvent.change(screen.getByLabelText('Aktuelles Passwort'), { target: { value: 'AltesPasswort1' } });
    fireEvent.change(screen.getByLabelText('Neues Passwort'), { target: { value: 'NeuesPasswort2026' } });
    fireEvent.change(screen.getByLabelText('Passwort bestätigen'), { target: { value: 'NeuesPasswort2026' } });
    fireEvent.click(screen.getByRole('button', { name: /Speichern/ }));
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('zu leicht zu erraten');
    const describedBy = screen.getByLabelText('Neues Passwort').getAttribute('aria-describedby') ?? '';
    expect(describedBy.split(' ')).toContain(alert.id);
    expect(alert.id).not.toBe('');
  });

  it('2FA: falscher Code erscheint als role=alert', async () => {
    h.api.post.mockImplementation((url: string) => {
      if (url.includes('setup')) return Promise.resolve({ data: { otpauth_uri: 'otpauth://totp/x?secret=ABC', secret: 'ABC' } });
      return Promise.reject({ response: { status: 400, data: { detail: 'Ungültiger Code' } } });
    });
    render(<Profile />);
    fireEvent.click(screen.getByRole('button', { name: /2FA aktivieren/ }));
    fireEvent.change(screen.getByPlaceholderText('Ihr aktuelles Passwort'), { target: { value: 'pw' } });
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await screen.findByText(/Scannen Sie den QR-Code/);
    // R2-C-07: QR-Bild mit Namen
    expect(screen.getByRole('img', { name: /QR-Code für die Authenticator-App/ })).toBeInTheDocument();
    const codeInput = document.querySelector('input[inputmode="numeric"]') as HTMLInputElement;
    fireEvent.change(codeInput, { target: { value: '123456' } });
    fireEvent.submit(codeInput.closest('form')!);
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Ungültiger Code');
  });
});
