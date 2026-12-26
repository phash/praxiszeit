import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { act, cleanup as unmountAll, render, screen, fireEvent, within, waitFor } from '@testing-library/react';
import type React from 'react';
import type { FeedbackPreview } from '../api/feedback';

const { post, previewReport, sendReport, saveReportFile } = vi.hoisted(() => ({
  post: vi.fn(),
  previewReport: vi.fn(),
  sendReport: vi.fn(),
  saveReportFile: vi.fn(),
}));

vi.mock('../api/client', () => ({ default: { post, get: vi.fn() } }));
vi.mock('../api/feedback', () => ({ previewReport, sendReport }));
vi.mock('../utils/reportFile', () => ({ saveReportFile }));
vi.mock('./DialogFocusTrap', () => ({
  default: ({ children }: { children: React.ReactNode }) => <div data-testid="focus-trap">{children}</div>,
}));

import YearGreetingModal from './YearGreetingModal';
import { resetYearGreetingSession } from '../utils/yearGreetingSession';
import { useAuthStore } from '../stores/authStore';
import { useSystemStore } from '../stores/systemStore';
import { YEAR_GREETING_NOTICE_KEY, DONATION_URL } from '../constants/notices';

const TITLE = 'Ein Jahr PraxisZeit – danke, dass Sie dabei sind!';
const DEC = new Date(2026, 11, 27, 10, 0, 0);
const JAN = new Date(2027, 0, 5, 10, 0, 0);

function setUser(extra: Record<string, unknown>, impersonation: { targetName: string } | null = null) {
  useAuthStore.setState({
    user: {
      id: 'a1', username: 'chef', role: 'admin', first_name: 'Clara', last_name: 'Vogt',
      onboarding_completed_at: '2026-01-10T09:00:00Z', ...extra,
    } as never,
    isAuthenticated: true,
    impersonation,
  });
}

function preview(overrides: Partial<FeedbackPreview> = {}): FeedbackPreview {
  return {
    transport: 'mrd-report-1',
    title: 'Feedback zum ersten Jahr',
    description: 'Läuft gut (bereinigt)\n\n---- Kontext (automatisch) ----\nProdukt: PraxisZeit 1.29.0 (beta)',
    fields: { product: 'praxiszeit', app_version: '1.29.0', os: 'linux', kind: 'feedback' },
    credential_note: 'mrk_praxiszeit_… (nicht angezeigt)',
    license_note: null,
    log_line_count: 0,
    truncated: false,
    board_url: 'https://praxiszeit.mr-development.de/app/bugs?product=praxiszeit',
    contact_email_dropped: false,
    ...overrides,
  };
}

const dialog = () => screen.queryByRole('dialog', { name: TITLE });
const feedbackField = () => screen.getByLabelText('Ihr Feedback');

describe('YearGreetingModal', () => {
  beforeEach(() => {
    resetYearGreetingSession();
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(DEC);
    post.mockReset().mockImplementation(async () => ({ data: { last_seen_notice: YEAR_GREETING_NOTICE_KEY } }));
    previewReport.mockReset();
    sendReport.mockReset();
    saveReportFile.mockReset();
    useSystemStore.setState({ info: { onboarding_enabled: true } as never, isLoaded: true });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it('erscheint für Admins, deren Profil den Hinweis noch nicht kennt', () => {
    setUser({ last_seen_notice: null });
    render(<YearGreetingModal />);
    const d = within(screen.getByTestId('focus-trap')).getByRole('dialog', { name: TITLE });
    expect(d).toHaveAttribute('aria-modal', 'true');
    expect(d).toHaveTextContent('Hinter uns liegt ein tolles erstes Jahr mit PraxisZeit.');
    expect(screen.getByRole('link', { name: /Unterstützen Sie eine kostenfreie Entwicklung/ }))
      .toHaveAttribute('href', DONATION_URL);
    expect(d).toHaveTextContent('Herzliche Grüße vom Entwickler von PraxisZeit');
  });

  it('nicht vor geladenem Profil (Feld fehlt) und nicht vor System-Info', () => {
    setUser({});
    const { unmount } = render(<YearGreetingModal />);
    expect(dialog()).toBeNull();
    unmount();
    setUser({ last_seen_notice: null });
    useSystemStore.setState({ isLoaded: false });
    render(<YearGreetingModal />);
    expect(dialog()).toBeNull();
  });

  it('nicht für Mitarbeitende', () => {
    setUser({ role: 'employee', last_seen_notice: null });
    render(<YearGreetingModal />);
    expect(dialog()).toBeNull();
  });

  it('nicht unter „Login als“', () => {
    setUser({ last_seen_notice: null }, { targetName: 'Petra Schulz' });
    render(<YearGreetingModal />);
    expect(dialog()).toBeNull();
  });

  it('nicht, wenn schon gesehen', () => {
    setUser({ last_seen_notice: YEAR_GREETING_NOTICE_KEY });
    render(<YearGreetingModal />);
    expect(dialog()).toBeNull();
  });

  it('nicht zusammen mit der Willkommens-Tour — auch nicht nach deren Ende in derselben Sitzung', () => {
    setUser({ last_seen_notice: null, onboarding_completed_at: null });
    const { unmount } = render(<YearGreetingModal />);
    expect(dialog()).toBeNull();
    act(() => setUser({ last_seen_notice: null, onboarding_completed_at: '2026-12-27T10:00:00Z' }));
    expect(dialog()).toBeNull();
    // auch nicht nach einem Seitenwechsel (Layout neu eingehängt), erst beim nächsten Laden
    unmount();
    render(<YearGreetingModal />);
    expect(dialog()).toBeNull();
    resetYearGreetingSession();
    unmountAll();
    render(<YearGreetingModal />);
    expect(dialog()).not.toBeNull();
  });

  it('Dezember-Text bis 31.12., Januar-Text ab 01.01.', () => {
    setUser({ last_seen_notice: null });
    const { unmount } = render(<YearGreetingModal />);
    expect(dialog()).toHaveTextContent('Jetzt gehen wir auf das Jahresende zu.');
    expect(dialog()).not.toHaveTextContent('Jahreswechsel');
    unmount();
    vi.setSystemTime(JAN);
    render(<YearGreetingModal />);
    expect(dialog()).toHaveTextContent('Der Jahreswechsel ist geschafft.');
    expect(dialog()).toHaveTextContent('Ich hoffe, dass die Auswertungen so für Sie passen.');
  });

  it('am 28.02.2027 noch, ab 01.03.2027 nie', () => {
    setUser({ last_seen_notice: null });
    vi.setSystemTime(new Date(2027, 1, 28, 23, 0, 0));
    const { unmount } = render(<YearGreetingModal />);
    expect(dialog()).not.toBeNull();
    unmount();
    vi.setSystemTime(new Date(2027, 2, 1, 0, 5, 0));
    render(<YearGreetingModal />);
    expect(dialog()).toBeNull();
  });

  it('Schließen markiert serverseitig als gesehen', async () => {
    setUser({ last_seen_notice: null });
    render(<YearGreetingModal />);
    fireEvent.click(screen.getByRole('button', { name: 'Schließen' }));
    expect(dialog()).toBeNull();
    await waitFor(() => expect(post).toHaveBeenCalledWith('/auth/notice/seen', { key: YEAR_GREETING_NOTICE_KEY }));
    await waitFor(() => expect(useAuthStore.getState().user?.last_seen_notice).toBe(YEAR_GREETING_NOTICE_KEY));
  });

  it('Speicherfehler beim Markieren → nur für diese Sitzung ausgeblendet', async () => {
    post.mockRejectedValue(new Error('offline'));
    setUser({ last_seen_notice: null });
    const { unmount } = render(<YearGreetingModal />);
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(dialog()).toBeNull();
    await waitFor(() => expect(post).toHaveBeenCalled());
    expect(useAuthStore.getState().user?.last_seen_notice).toBeNull();
    expect(dialog()).toBeNull();
    // Seitenwechsel hängt das Layout neu ein — bis zum Neuladen bleibt der Gruß zu.
    unmount();
    render(<YearGreetingModal />);
    expect(dialog()).toBeNull();
  });

  it('Senden schickt genau die Vorschau, ohne Protokollauszug', async () => {
    const p = preview();
    previewReport.mockResolvedValue(p);
    sendReport.mockResolvedValue({ status: 'received', ref: 'PZ-42', id: 'x', board_url: p.board_url });
    setUser({ last_seen_notice: null });
    render(<YearGreetingModal />);
    fireEvent.change(feedbackField(), { target: { value: '  Läuft gut  ' } });
    fireEvent.change(screen.getByLabelText(/E-Mail für Rückfragen/), { target: { value: 'chef@praxis.local' } });
    fireEvent.click(screen.getByRole('button', { name: 'Feedback senden' }));
    await screen.findByText(/PZ-42/);
    const req = previewReport.mock.calls[0][0];
    expect(req).toMatchObject({ kind: 'feedback', text: 'Läuft gut', contact_email: 'chef@praxis.local' });
    expect(req.include_log).toBeUndefined();
    expect(sendReport).toHaveBeenCalledTimes(1);
    expect(sendReport.mock.calls[0][0]).toBe(p);
    expect(sendReport.mock.calls[0][1]).toEqual(req);
    expect(post).not.toHaveBeenCalled(); // markiert erst beim Schließen
  });

  it('ohne Vorgangsnummer ehrlich ohne Nummer', async () => {
    previewReport.mockResolvedValue(preview());
    sendReport.mockResolvedValue({ status: 'received', ref: null, id: null, board_url: '' });
    setUser({ last_seen_notice: null });
    render(<YearGreetingModal />);
    fireEvent.change(feedbackField(), { target: { value: 'Danke' } });
    fireEvent.click(screen.getByRole('button', { name: 'Feedback senden' }));
    await screen.findByText(/Ihr Feedback ist angekommen/);
    expect(dialog()).not.toHaveTextContent('Vorgangsnummer');
  });

  it('Doppelklick sendet nur einmal', async () => {
    let resolveSend: (v: unknown) => void = () => {};
    previewReport.mockResolvedValue(preview());
    sendReport.mockImplementation(() => new Promise((r) => { resolveSend = r; }));
    setUser({ last_seen_notice: null });
    render(<YearGreetingModal />);
    fireEvent.change(feedbackField(), { target: { value: 'Danke' } });
    const btn = screen.getByRole('button', { name: 'Feedback senden' });
    fireEvent.click(btn);
    fireEvent.click(btn);
    await waitFor(() => expect(sendReport).toHaveBeenCalledTimes(1));
    expect(screen.getByRole('button', { name: /Wird gesendet/ })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: /Wird gesendet/ }));
    await act(async () => resolveSend({ status: 'received', ref: 'PZ-1', id: null, board_url: '' }));
    expect(previewReport).toHaveBeenCalledTimes(1);
    expect(sendReport).toHaveBeenCalledTimes(1);
  });

  it('Fehlerfall: Text bleibt, „Erneut senden“ und „Als Datei speichern“', async () => {
    const p = preview();
    previewReport.mockResolvedValue(p);
    sendReport.mockRejectedValueOnce({ response: { status: 502, data: { detail: 'Meldeserver nicht erreichbar.' } } });
    setUser({ last_seen_notice: null });
    render(<YearGreetingModal />);
    fireEvent.change(feedbackField(), { target: { value: 'Läuft gut' } });
    fireEvent.click(screen.getByRole('button', { name: 'Feedback senden' }));
    await screen.findByText(/Meldeserver nicht erreichbar/);
    expect(feedbackField()).toHaveValue('Läuft gut');
    fireEvent.click(screen.getByRole('button', { name: 'Als Datei speichern' }));
    expect(saveReportFile).toHaveBeenCalledWith(p);
    sendReport.mockResolvedValueOnce({ status: 'received', ref: 'PZ-7', id: null, board_url: '' });
    fireEvent.click(screen.getByRole('button', { name: 'Erneut senden' }));
    await screen.findByText(/PZ-7/);
    expect(sendReport.mock.calls[1][0]).toBe(p);
    expect(previewReport).toHaveBeenCalledTimes(1); // gleiche Vorschau, kein Neuaufbau
  });

  it('Fehlerfall, Text danach geändert: kein Speichern der alten Vorschau (Prüferfund)', async () => {
    previewReport.mockResolvedValue(preview());
    sendReport.mockRejectedValueOnce({ response: { status: 502, data: { detail: 'Meldeserver nicht erreichbar.' } } });
    setUser({ last_seen_notice: null });
    render(<YearGreetingModal />);
    fireEvent.change(feedbackField(), { target: { value: 'Version eins' } });
    fireEvent.click(screen.getByRole('button', { name: 'Feedback senden' }));
    await screen.findByText(/Meldeserver nicht erreichbar/);
    expect(screen.getByRole('button', { name: 'Als Datei speichern' })).toBeInTheDocument();
    fireEvent.change(feedbackField(), { target: { value: 'Version zwei' } });
    expect(screen.queryByRole('button', { name: 'Als Datei speichern' })).toBeNull();
    expect(dialog()).not.toHaveTextContent('als Datei speichern');
  });

  it('Hinweis nennt ehrlich, wer die Meldung lesen kann', () => {
    setUser({ last_seen_notice: null });
    render(<YearGreetingModal />);
    expect(dialog()).toHaveTextContent('Kundenkonto Ihrer Praxis');
  });

  it('„Was wird gesendet?“ zeigt die Vorschau des eingetippten Texts', async () => {
    previewReport.mockResolvedValue(preview());
    setUser({ last_seen_notice: null });
    render(<YearGreetingModal />);
    fireEvent.change(feedbackField(), { target: { value: 'Läuft gut' } });
    fireEvent.click(screen.getByText('Was wird gesendet?'));
    expect(await screen.findByTestId('year-greeting-preview')).toHaveTextContent('Produkt: PraxisZeit 1.29.0');
    expect(previewReport).toHaveBeenCalledTimes(1);
    expect(sendReport).not.toHaveBeenCalled();
  });

  it('Hintergrundklick schließt nur ohne Text, Escape mit Text fragt nach', async () => {
    setUser({ last_seen_notice: null });
    render(<YearGreetingModal />);
    fireEvent.change(feedbackField(), { target: { value: 'Halb fertig' } });
    fireEvent.click(screen.getByTestId('year-greeting-backdrop'), { detail: 1 });
    expect(dialog()).not.toBeNull();
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(dialog()).not.toBeNull();
    expect(screen.getByRole('alert')).toHaveTextContent('Ihr Feedback ist noch nicht gesendet.');
    fireEvent.click(screen.getByRole('button', { name: 'Weiter schreiben' }));
    expect(feedbackField()).toHaveValue('Halb fertig');
    fireEvent.click(screen.getByRole('button', { name: 'Schließen' }));
    fireEvent.click(screen.getByRole('button', { name: 'Verwerfen und schließen' }));
    expect(dialog()).toBeNull();
    await waitFor(() => expect(post).toHaveBeenCalledTimes(1));
  });

  it('Hintergrundklick ohne Text schließt (nur einfacher Klick)', () => {
    setUser({ last_seen_notice: null });
    render(<YearGreetingModal />);
    fireEvent.click(screen.getByTestId('year-greeting-backdrop'), { detail: 2 });
    expect(dialog()).not.toBeNull();
    fireEvent.click(screen.getByTestId('year-greeting-backdrop'), { detail: 1 });
    expect(dialog()).toBeNull();
  });

  it('Links öffnen in neuem Tab ohne Opener', () => {
    setUser({ last_seen_notice: null });
    render(<YearGreetingModal />);
    for (const a of within(dialog()!).getAllByRole('link')) {
      expect(a).toHaveAttribute('target', '_blank');
      expect(a).toHaveAttribute('rel', 'noopener noreferrer');
    }
  });
});
