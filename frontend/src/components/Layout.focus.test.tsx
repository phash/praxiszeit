import { act, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import type { ReactNode } from 'react';
import Layout from './Layout';
import { useAuthStore } from '../stores/authStore';
import { useUIStore } from '../stores/uiStore';
import { ToastProvider } from '../contexts/ToastContext';

// Die echte Fokusfalle läuft in jsdom nicht (siehe test/setup.ts). Hier wird sie durch
// einen Rahmen ersetzt, der zeigt, ob und wie sie eingeschaltet ist.
vi.mock('./DialogFocusTrap', () => ({
  default: ({ children, active }: { children: ReactNode; active?: boolean }) => (
    <div data-testid="focus-trap" data-active={String(active ?? true)}>{children}</div>
  ),
}));

vi.mock('../api/client', () => ({
  default: {
    get: vi.fn((url: string) => Promise.resolve({ data: url.includes('clock-status') ? { is_clocked_in: false } : {} })),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
  },
  setAccessToken: vi.fn(),
  getAccessToken: vi.fn(),
  setImpersonating: vi.fn(),
  tryRefreshSession: vi.fn(),
  BACKGROUND_REQUEST: { background: true },
}));

beforeEach(() => {
  useUIStore.setState({ isStampSheetOpen: false });
});

function mount(role: 'admin' | 'employee' = 'employee') {
  useAuthStore.setState({
    user: { role, first_name: 'A', last_name: 'B', username: 'ab', track_hours: true } as never,
  });
  return render(
    <ToastProvider>
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<div />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </ToastProvider>,
  );
}

function openMenu() {
  fireEvent.click(screen.getByLabelText('Menü öffnen'));
  expect(screen.getByRole('dialog', { name: 'Hauptmenü' })).toBeInTheDocument();
}

// Audit R4-C-01 (WCAG 2.4.3/2.4.11): Hilfe, Cheat-Sheet und Schnellstart öffneten am Handy
// über dem weiter offenen Menü — dessen Fokusfalle hielt den Fokus unter dem Panel fest.
describe('Layout: Hilfe/Cheat-Sheet/Schnellstart aus dem Handy-Menü', () => {
  it('Hilfe schließt das Menü, Fokus geht ins Panel und beim Schließen auf „Menü öffnen“', async () => {
    vi.useFakeTimers();
    try {
      mount();
      openMenu();
      fireEvent.click(screen.getByLabelText('Hilfe öffnen'));
      expect(screen.queryByRole('dialog', { name: 'Hauptmenü' })).toBeNull();
      act(() => { vi.advanceTimersByTime(100); });
      expect(document.activeElement).toBe(screen.getByLabelText('Hilfe schließen'));
      fireEvent.click(screen.getByLabelText('Hilfe schließen'));
      expect(document.activeElement).toBe(screen.getByLabelText('Menü öffnen'));
    } finally {
      vi.useRealTimers();
    }
  });

  it('Cheat-Sheet schließt das Menü und öffnet die Schublade', () => {
    mount();
    openMenu();
    fireEvent.click(screen.getByText('Cheat-Sheet'));
    expect(screen.queryByRole('dialog', { name: 'Hauptmenü' })).toBeNull();
    expect(document.querySelector('[aria-label="Dokumentation"]')).toHaveAttribute('aria-hidden', 'false');
  });

  it('Schnellstart (Verwaltung) schließt das Menü und öffnet die Schublade', () => {
    mount('admin');
    openMenu();
    fireEvent.click(screen.getByText('Schnellstart'));
    expect(screen.queryByRole('dialog', { name: 'Hauptmenü' })).toBeNull();
    expect(document.querySelector('[aria-label="Dokumentation"]')).toHaveAttribute('aria-hidden', 'false');
  });
});

// Audit R4-C-03 (WCAG 2.4.3): das Stempeluhr-Overlay (Handy/Tablet) war aria-modal ohne
// Fokusfalle — nach drei Tab-Schritten lag der Fokus auf der abgedunkelten Seite.
describe('Layout: Stempeluhr-Overlay', () => {
  it('liegt in einer eingeschalteten Fokusfalle', async () => {
    mount();
    fireEvent.click(await screen.findByLabelText('Stempeluhr öffnen'));
    const sheet = screen.getByRole('dialog', { name: 'Stempeluhr' });
    const trap = sheet.closest('[data-testid="focus-trap"]');
    expect(trap).not.toBeNull();
    expect(trap).toHaveAttribute('data-active', 'true');
  });

  it('Esc schließt und gibt den Fokus an den Stempel-Knopf zurück', async () => {
    mount();
    const fab = await screen.findByLabelText('Stempeluhr öffnen');
    vi.useFakeTimers();
    try {
      fireEvent.click(fab);
      expect(screen.getByRole('dialog', { name: 'Stempeluhr' })).toBeInTheDocument();
      fireEvent.keyDown(document, { key: 'Escape' });
      // Falle schon während der Ausblendung aus, sonst zöge sie den Fokus vom Knopf zurück.
      expect(screen.getByRole('dialog', { name: 'Stempeluhr' }).closest('[data-testid="focus-trap"]'))
        .toHaveAttribute('data-active', 'false');
      act(() => { vi.advanceTimersByTime(300); });
      expect(screen.queryByRole('dialog', { name: 'Stempeluhr' })).toBeNull();
      expect(document.activeElement).toBe(screen.getByLabelText('Stempeluhr öffnen'));
    } finally {
      vi.useRealTimers();
    }
  });
});
