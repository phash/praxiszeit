import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

const put = vi.fn();
const toast = { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() };
vi.mock('../../../api/client', () => ({ default: { put: (...a: unknown[]) => put(...a) } }));
vi.mock('../../../contexts/ToastContext', () => ({ useToast: () => toast }));

import VacationSupplementModal from './VacationSupplementModal';
import type { StatutoryVacationWarning } from '../../../utils/vacationMinimum';

const WARNING: StatutoryVacationWarning = {
  year: 2026,
  entered_days: 13.3,
  statutory_days: 20,
  missing_days: 6.7,
  supplement_days: 1,
  reason_code: 'full_exit',
  reason: 'Austritt nach dem 30.06. nach erfüllter Wartezeit: voller gesetzlicher Jahresurlaub',
  text: 'Urlaub 2026: eingetragen 13,3 Tage, gesetzlicher Mindesturlaub 20 Tage – es fehlen 6,7 Tage. Hinweis ohne Rechtsberatung.',
};

function renderModal(onSaved = vi.fn(), onClose = vi.fn()) {
  render(<VacationSupplementModal userId="u1" userName="Petra Schulz" warning={WARNING}
    onClose={onClose} onSaved={onSaved} />);
  return { onSaved, onClose };
}

describe('VacationSupplementModal (R2-D-01)', () => {
  beforeEach(() => {
    put.mockReset();
    Object.values(toast).forEach((f) => f.mockReset());
  });

  it('zeigt Hinweis und Werte vom Server, Vorschlag = fehlende Tage', () => {
    renderModal();
    expect(screen.getByRole('dialog', { name: 'Urlaub ergänzen 2026: Petra Schulz' })).toHaveAttribute('aria-modal', 'true');
    expect(screen.getByText(WARNING.text)).toBeInTheDocument();
    expect((screen.getByLabelText('Zusätzliche Urlaubstage für 2026') as HTMLInputElement).value).toBe('6.7');
  });

  it('speichert erst nach Bestätigung, Gesamtwert = bisher ergänzt + Eingabe', async () => {
    put.mockResolvedValue({ data: { year: 2026, days: 7.7, warnings: [] } });
    const { onSaved, onClose } = renderModal();
    expect(put).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Urlaub ergänzen' }));
    expect(put).toHaveBeenCalledWith('/admin/users/u1/vacation-supplements/2026', {
      days: 7.7, note: 'Ergänzung auf den gesetzlichen Mindesturlaub',
    });
    expect(onSaved).toHaveBeenCalled();
    expect(onClose).toHaveBeenCalled();
    expect(toast.warning).not.toHaveBeenCalled();
  });

  it('Vorschlag ist änderbar; bleibt eine Unterschreitung, kommt der Hinweis erneut', async () => {
    put.mockResolvedValue({ data: { year: 2026, days: 3, warnings: [{ ...WARNING, missing_days: 4.7 }] } });
    renderModal();
    const input = screen.getByLabelText('Zusätzliche Urlaubstage für 2026');
    await userEvent.clear(input);
    await userEvent.type(input, '2');
    await userEvent.click(screen.getByRole('button', { name: 'Urlaub ergänzen' }));
    expect(put.mock.calls[0][1]).toMatchObject({ days: 3 });
    expect(toast.warning).toHaveBeenCalledTimes(1);
    // R4-C-05: kurzer Hinweis wie nach dem Anlegen, nicht der volle Rechtstext.
    const msg = toast.warning.mock.calls[0][0] as string;
    expect(msg).toContain('es fehlen 4,7 Tage');
    expect(msg).toContain('Benutzerverwaltung');
    expect(msg).not.toContain('Rechtsberatung');
  });

  it('Abbrechen speichert nichts; leeres Feld sperrt den Knopf', async () => {
    const { onClose } = renderModal();
    await userEvent.clear(screen.getByLabelText('Zusätzliche Urlaubstage für 2026'));
    expect(screen.getByRole('button', { name: 'Urlaub ergänzen' })).toBeDisabled();
    await userEvent.click(screen.getByRole('button', { name: 'Abbrechen' }));
    expect(onClose).toHaveBeenCalled();
    expect(put).not.toHaveBeenCalled();
  });
});

describe('VacationSupplementModal: Bearbeiten und Schrittweite (R3-F-02, R3-B1-01)', () => {
  beforeEach(() => {
    put.mockReset();
    Object.values(toast).forEach((f) => f.mockReset());
  });

  it('Bearbeiten setzt den GESAMTWERT, nicht bisher + Eingabe', async () => {
    put.mockResolvedValue({ data: { year: 2026, days: 4, warnings: [], warning: null } });
    const onSaved = vi.fn();
    render(<VacationSupplementModal userId="u1" userName="Petra Schulz"
      current={{ year: 2026, days: 6.7, note: 'Tarif' }} onClose={vi.fn()} onSaved={onSaved} />);
    expect(screen.getByRole('dialog', { name: 'Ergänzten Urlaub ändern 2026: Petra Schulz' })).toBeInTheDocument();
    const input = screen.getByLabelText('Ergänzter Urlaub 2026 insgesamt (Tage)') as HTMLInputElement;
    expect(input.value).toBe('6.7');
    await userEvent.clear(input);
    await userEvent.type(input, '4');
    await userEvent.click(screen.getByRole('button', { name: 'Speichern' }));
    expect(put).toHaveBeenCalledWith('/admin/users/u1/vacation-supplements/2026', { days: 4, note: 'Tarif' });
    expect(onSaved).toHaveBeenCalledWith([]);
  });

  it('neues Jahr („Urlaub 2027 ergänzen…“): leeres Feld, keine Fehlermeldung vor der Eingabe (R4-F-03)', async () => {
    put.mockResolvedValue({ data: { year: 2027, days: 2, warnings: [], warning: null } });
    render(<VacationSupplementModal userId="u1" userName="Petra Schulz"
      current={{ year: 2027, days: 0, note: null }} onClose={vi.fn()} onSaved={vi.fn()} />);
    expect(screen.getByRole('dialog', { name: 'Urlaub ergänzen 2027: Petra Schulz' })).toBeInTheDocument();
    const input = screen.getByLabelText('Ergänzter Urlaub 2027 insgesamt (Tage)') as HTMLInputElement;
    expect(input.value).toBe('');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(input).not.toHaveAttribute('aria-invalid');
    expect(screen.getByRole('button', { name: 'Urlaub ergänzen' })).toBeDisabled();
    await userEvent.type(input, '2');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Urlaub ergänzen' }));
    expect(put).toHaveBeenCalledWith('/admin/users/u1/vacation-supplements/2027', { days: 2, note: null });
  });

  it('Hundertstel: Meldung, aria-invalid, kein Speichern', async () => {
    renderModal();
    const input = screen.getByLabelText('Zusätzliche Urlaubstage für 2026');
    await userEvent.clear(input);
    await userEvent.type(input, '0.25');
    expect(input).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByRole('alert')).toHaveTextContent('Schritten von 0,1 Tagen');
    expect(screen.getByRole('button', { name: 'Urlaub ergänzen' })).toBeDisabled();
  });

  it('zeigt den Hinweis zur Neuaufteilung der Betriebsferien', async () => {
    put.mockResolvedValue({ data: { year: 2026, days: 7.7, warnings: [],
      warning: 'Betriebsferien neu aufgeteilt: 2 Schließtage jetzt Urlaub statt Überstundenausgleich.' } });
    renderModal();
    await userEvent.click(screen.getByRole('button', { name: 'Urlaub ergänzen' }));
    expect(toast.warning).toHaveBeenCalledWith(expect.stringContaining('Betriebsferien neu aufgeteilt'));
  });
});

// showVacationMinimumWarnings: src/utils/vacationMinimum.test.ts
