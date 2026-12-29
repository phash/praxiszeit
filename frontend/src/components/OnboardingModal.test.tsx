import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, fireEvent, within } from '@testing-library/react';
import type React from 'react';

vi.mock('../api/client', () => ({ default: { post: vi.fn().mockResolvedValue({ data: {} }), get: vi.fn() } }));
// Audit R1-C-03: der Dialog steckt in der gemeinsamen Fokusfalle (focus-trap-react ist
// in jsdom ohnehin ein Platzhalter — hier wird nur die Verdrahtung geprüft).
vi.mock('./DialogFocusTrap', () => ({
  default: ({ children }: { children: React.ReactNode }) => <div data-testid="focus-trap">{children}</div>,
}));

import OnboardingModal from './OnboardingModal';
import { useAuthStore } from '../stores/authStore';
import { useSystemStore } from '../stores/systemStore';

function setUser(extra: Record<string, unknown>) {
  useAuthStore.setState({
    user: { id: 'u1', username: 'maria', role: 'employee', first_name: 'Maria', last_name: 'H', ...extra } as never,
    isAuthenticated: true,
    impersonation: null,
  });
}

describe('OnboardingModal', () => {
  beforeEach(() => {
    useSystemStore.setState({ info: { onboarding_enabled: true } as never, isLoaded: true });
  });

  it('stays hidden while the profile is not loaded yet (login response has no onboarding field)', () => {
    // Die Login-Antwort trägt onboarding_completed_at nicht; erst /auth/me liefert es.
    // Bis dahin darf das Fenster nicht aufblitzen (Rückschritt durch die sofortige
    // Weiterleitung der Anmeldeseite, auth-06).
    setUser({});
    render(<OnboardingModal />);
    expect(screen.queryByRole('button', { name: "Los geht's" })).toBeNull();
  });

  it('stays hidden once onboarding is completed', () => {
    setUser({ onboarding_completed_at: '2026-10-28T09:30:00Z' });
    render(<OnboardingModal />);
    expect(screen.queryByRole('button', { name: "Los geht's" })).toBeNull();
  });

  it('shows when the server reports onboarding as not completed', () => {
    setUser({ onboarding_completed_at: null });
    render(<OnboardingModal />);
    expect(screen.getByRole('button', { name: "Los geht's" })).toBeInTheDocument();
  });

  it('sagt der Verwaltung, wo schon genommener Urlaub hingehört — Mitarbeitenden nicht', () => {
    setUser({ onboarding_completed_at: null, role: 'admin' });
    const { unmount } = render(<OnboardingModal />);
    expect(screen.getByText('Start mitten im Jahr?')).toBeInTheDocument();
    expect(screen.getByText(/„Urlaub nachtragen“/)).toBeInTheDocument();
    unmount();
    setUser({ onboarding_completed_at: null });
    render(<OnboardingModal />);
    expect(screen.queryByText('Start mitten im Jahr?')).toBeNull();
  });

  it('R1-C-03: Dialog liegt in der Fokusfalle, Esc schließt ihn', () => {
    setUser({ onboarding_completed_at: null });
    render(<OnboardingModal />);
    const dialog = within(screen.getByTestId('focus-trap')).getByRole('dialog', { name: 'Willkommen bei PraxisZeit' });
    expect(dialog).toBeInTheDocument();
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).toBeNull();
  });
});
