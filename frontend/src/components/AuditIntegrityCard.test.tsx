import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import AuditIntegrityCard, { integritySummary, type IntegrityResult } from './AuditIntegrityCard';

const getMock = vi.fn();
const postMock = vi.fn();
vi.mock('../api/client', () => ({
  default: {
    get: (...args: unknown[]) => getMock(...args),
    post: (...args: unknown[]) => postMock(...args),
  },
}));
const toast = { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() };
vi.mock('../contexts/ToastContext', () => ({ useToast: () => toast }));

const ok: IntegrityResult = {
  checked: 12, tampered: 0, missing_links: 0, broken_links: 0, head_ok: true,
  legacy_unhashed: 0, legacy_entry_deleted: 0, intact: true,
};

beforeEach(() => {
  getMock.mockReset();
  postMock.mockReset();
  toast.error.mockReset();
});

describe('integritySummary (#537)', () => {
  it('meldet ein intaktes Protokoll', () => {
    expect(integritySummary(ok)).toBe('In Ordnung: 12 Zeilen geprüft, keine Veränderung.');
  });

  it('zählt Altbestand getrennt, ohne Alarm', () => {
    expect(integritySummary({ ...ok, legacy_unhashed: 2, legacy_entry_deleted: 1 }))
      .toContain('3 ältere Zeilen (Altbestand)');
  });

  it('nennt jede Art der Abweichung', () => {
    const text = integritySummary({ ...ok, intact: false, tampered: 1, missing_links: 2, head_ok: false });
    expect(text).toBe('Abweichung gefunden: 1 veränderte Zeile(n), 2 fehlende Zeile(n), Kettenende passt nicht — von 12 geprüften Zeilen.');
  });
});

describe('<AuditIntegrityCard />', () => {
  it('zeigt die letzte Prüfung und prüft auf Knopfdruck', async () => {
    getMock.mockResolvedValue({ data: { last_check: { checked_at: '2026-11-07T02:15:00Z', intact: true, checked: 12, tampered: 0, missing_links: 0 } } });
    postMock.mockResolvedValue({ data: { ...ok, intact: false, tampered: 1 } });
    render(<AuditIntegrityCard />);
    expect(await screen.findByText(/in Ordnung/)).toBeInTheDocument();
    expect(getMock).toHaveBeenCalledWith('/admin/audit/integrity-status');
    fireEvent.click(screen.getByRole('button', { name: 'Jetzt prüfen' }));
    expect(await screen.findByText(/Abweichung gefunden: 1 veränderte Zeile/)).toBeInTheDocument();
    expect(postMock).toHaveBeenCalledWith('/admin/audit/verify-integrity');
    expect(screen.getByText(/Datensicherung aufbewahren/)).toBeInTheDocument();
  });

  it('ohne bisherige Prüfung', async () => {
    getMock.mockResolvedValue({ data: { last_check: null } });
    render(<AuditIntegrityCard />);
    expect(await screen.findByText('Noch keine Prüfung gelaufen.')).toBeInTheDocument();
  });

  it('Kettenende kaputt: Neusetzen nur mit Grund (Review-Runde #537)', async () => {
    getMock.mockResolvedValue({ data: { last_check: { checked_at: '2026-11-07T02:15:00Z', intact: false, checked: 3, tampered: 0, missing_links: 0, head_ok: false } } });
    postMock.mockResolvedValue({ data: { ...ok, reanchored: 1 } });
    render(<AuditIntegrityCard />);
    fireEvent.click(await screen.findByRole('button', { name: 'Kettenende neu setzen…' }));
    const submit = screen.getByRole('button', { name: 'Kettenende neu setzen' });
    expect(submit).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/Grund/), { target: { value: 'Wiederherstellung geprüft' } });
    fireEvent.click(submit);
    expect(await screen.findByText(/schon einmal neu gesetzt/)).toBeInTheDocument();
    expect(postMock).toHaveBeenCalledWith('/admin/audit/reanchor', { reason: 'Wiederherstellung geprüft' });
    expect(screen.queryByRole('button', { name: 'Kettenende neu setzen…' })).not.toBeInTheDocument();
  });

  it('intaktes Kettenende: kein Knopf zum Neusetzen', async () => {
    getMock.mockResolvedValue({ data: { last_check: { checked_at: '2026-11-07T02:15:00Z', intact: true, checked: 3, tampered: 0, missing_links: 0, head_ok: true } } });
    render(<AuditIntegrityCard />);
    expect(await screen.findByText(/in Ordnung/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Kettenende neu setzen…' })).not.toBeInTheDocument();
  });

  it('Schlüsselwechsel: Hinweis, Anzahl, Anerkennen mit Grund und Passwort (#595)', async () => {
    getMock.mockImplementation((url: string) => Promise.resolve(
      url === '/admin/audit/legacy-key-candidates'
        ? { data: { count: 4, oldest: null, newest: null } }
        : { data: { last_check: { checked_at: '2026-11-07T02:15:00Z', intact: false, checked: 3, tampered: 4, missing_links: 0, head_ok: true, key_change_suspected: true } } },
    ));
    postMock.mockResolvedValue({ data: { ...ok, legacy_key_changed: 4 } });
    render(<AuditIntegrityCard />);
    expect(await screen.findByText(/config\/\.secret-key/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Altzeilen anerkennen…' }));
    expect(await screen.findByText(/4 Altzeilen betroffen/)).toBeInTheDocument();
    const submit = screen.getByRole('button', { name: 'Anerkennen' });
    expect(submit).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/Grund/), { target: { value: 'Serverumzug geklärt' } });
    expect(submit).toBeDisabled();
    fireEvent.change(screen.getByLabelText('Ihr Passwort'), { target: { value: 'geheim' } });
    fireEvent.click(submit);
    expect(await screen.findByText(/4 Altzeilen nach Schlüsselwechsel anerkannt/)).toBeInTheDocument();
    expect(postMock).toHaveBeenCalledWith('/admin/audit/accept-legacy-key', { reason: 'Serverumzug geklärt', current_password: 'geheim' });
  });

  it('ohne Schlüsselwechsel-Verdacht kein Anerkennen-Knopf', async () => {
    getMock.mockResolvedValue({ data: { last_check: { checked_at: '2026-11-07T02:15:00Z', intact: false, checked: 3, tampered: 1, missing_links: 0, head_ok: true } } });
    render(<AuditIntegrityCard />);
    await screen.findByText(/Abweichung gefunden/);
    expect(screen.queryByRole('button', { name: 'Altzeilen anerkennen…' })).not.toBeInTheDocument();
  });

  it('integritySummary nennt anerkannte Altzeilen', () => {
    expect(integritySummary({ ...ok, legacy_key_changed: 3 })).toContain('3 Altzeilen nach Schlüsselwechsel anerkannt');
  });

  it('integritySummary nennt anerkannte Altzeilen auch bei einer Abweichung', () => {
    expect(integritySummary({ ...ok, intact: false, tampered: 1, legacy_key_changed: 2 }))
      .toBe('Abweichung gefunden: 1 veränderte Zeile(n) — von 12 geprüften Zeilen. 2 Altzeilen nach Schlüsselwechsel anerkannt.');
  });

  const suspectedLast = { data: { last_check: { checked_at: '2026-11-07T02:15:00Z', intact: false, checked: 3, tampered: 2, missing_links: 0, head_ok: true, key_change_suspected: true } } };

  it('Anerkennen gesperrt, solange die Anzahl lädt oder 0 ist (#595)', async () => {
    let resolveCandidates: (v: unknown) => void = () => {};
    getMock.mockImplementation((url: string) => (url === '/admin/audit/legacy-key-candidates'
      ? new Promise((r) => { resolveCandidates = r; })
      : Promise.resolve(suspectedLast)));
    render(<AuditIntegrityCard />);
    fireEvent.click(await screen.findByRole('button', { name: 'Altzeilen anerkennen…' }));
    fireEvent.change(screen.getByLabelText(/Grund/), { target: { value: 'Serverumzug geklärt' } });
    fireEvent.change(screen.getByLabelText('Ihr Passwort'), { target: { value: 'geheim' } });
    const submit = screen.getByRole('button', { name: 'Anerkennen' });
    expect(submit).toBeDisabled();
    resolveCandidates({ data: { count: 0, oldest: null, newest: null } });
    expect(await screen.findByText('Keine Altzeilen anzuerkennen.')).toBeInTheDocument();
    expect(submit).toBeDisabled();
  });

  it('Dialog nennt den Zeitraum der Altzeilen (#595)', async () => {
    getMock.mockImplementation((url: string) => Promise.resolve(url === '/admin/audit/legacy-key-candidates'
      ? { data: { count: 2, oldest: '2025-03-04T08:00:00+00:00', newest: '2026-01-05T09:00:00+00:00' } }
      : suspectedLast));
    render(<AuditIntegrityCard />);
    fireEvent.click(await screen.findByRole('button', { name: 'Altzeilen anerkennen…' }));
    expect(await screen.findByText('2 Altzeilen betroffen, vom 04.03.2025 bis 05.01.2026.')).toBeInTheDocument();
  });
});
