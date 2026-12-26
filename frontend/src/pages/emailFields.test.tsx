import { render, fireEvent, screen } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { ToastProvider } from '../contexts/ToastContext';
import UserForm from './admin/users/UserForm';
import Profile from './Profile';

// Audit R4-F-01: Der Server nimmt Adressen mit Umlaut (lokal oder IDN-Domain) an. `type="email"`
// ließ der Browser-Formularprüfung aber das ganze Formular sperren — eine Person mit
// `info@praxis-müller.de` war nicht mehr bearbeitbar. Die Formatprüfung macht allein der Server.

vi.mock('../api/client', () => ({
  default: {
    get: vi.fn().mockResolvedValue({ data: [] }),
    post: vi.fn().mockResolvedValue({ data: {} }),
    put: vi.fn().mockResolvedValue({ data: {} }),
    delete: vi.fn(),
  },
}));
vi.mock('../components/MyWorkScheduleCard', () => ({ default: () => null }));
vi.mock('../components/MyQualificationsCard', () => ({ default: () => null }));
vi.mock('../stores/authStore', () => ({
  useAuthStore: () => ({
    user: {
      id: 'u1', username: 'pschulz', email: 'info@praxis-müller.de', first_name: 'Petra', last_name: 'Schulz',
      role: 'employee', weekly_hours: 40, vacation_days: 30, is_active: true, track_hours: true,
      totp_enabled: false, calendar_color: null,
    },
    setUser: vi.fn(),
    setTokens: vi.fn(),
  }),
}));

const ADDRESS = 'info@praxis-müller.de';

function expectAcceptsUmlautAddress(input: HTMLInputElement) {
  fireEvent.change(input, { target: { value: ADDRESS } });
  expect(input.value).toBe(ADDRESS);
  expect(input.checkValidity()).toBe(true);
  expect(input.form?.checkValidity() ?? true).toBe(true);
  expect(input.type).toBe('text');
  expect(input.getAttribute('inputmode')).toBe('email');
  expect(input.getAttribute('autocomplete')).toBe('email');
}

describe('E-Mail-Felder nehmen Adressen mit Umlaut an', () => {
  it('Benutzerformular (Verwaltung)', () => {
    const { container } = render(
      <ToastProvider>
        <UserForm onSaved={() => {}} />
      </ToastProvider>,
    );
    const input = container.querySelector<HTMLInputElement>('#f-email')!;
    // Pflichtfelder füllen, damit nur die E-Mail über die Formularprüfung entscheidet.
    for (const el of Array.from(input.form!.querySelectorAll<HTMLInputElement>('input[required]'))) {
      if (!el.value) fireEvent.change(el, { target: { value: el.type === 'number' ? '1' : 'Testwert2025!x' } });
    }
    expectAcceptsUmlautAddress(input);
  });

  it('Profil', () => {
    const { container } = render(
      <ToastProvider>
        <Profile />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole('button', { name: /Bearbeiten/ }));
    const input = container.querySelector<HTMLInputElement>('#profile-email')!;
    expectAcceptsUmlautAddress(input);
  });
});
