import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { ToastProvider } from '../contexts/ToastContext';
import AbsenceReasonsManager from './AbsenceReasonsManager';
import * as api from '../api/absenceReasons';

// #376: keine Netz-Calls im Test — listReasons liefert leer, so dass alle
// Presets als "noch nicht aktiviert" gerendert werden.
beforeEach(() => {
  vi.spyOn(api, 'listReasons').mockResolvedValue([]);
});

describe('AbsenceReasonsManager (#376 presets)', () => {
  it('offers the Kind-krank preset button', async () => {
    render(
      <ToastProvider>
        <AbsenceReasonsManager />
      </ToastProvider>,
    );
    expect(await screen.findByText('+ Kind krank')).toBeInTheDocument();
  });
});

describe('AbsenceReasonsManager Eingabefelder (P4.1)', () => {
  it('zeigt Rahmen an Bezeichnung und Verhalten (border + border-gray-300)', async () => {
    render(
      <ToastProvider>
        <AbsenceReasonsManager />
      </ToastProvider>,
    );
    const name = await screen.findByPlaceholderText('z. B. Schule');
    const behavior = screen.getByRole('combobox');
    for (const el of [name, behavior]) {
      expect(el.classList.contains('border')).toBe(true);
      expect(el.classList.contains('border-gray-300')).toBe(true);
    }
  });
});

// Audit R1-C-04: Anlegen-Formular und Listenzeilen tragen zugängliche Namen.
describe('AbsenceReasonsManager Beschriftungen', () => {
  it('Formularfelder über ihr Label, Listenfelder mit Namen des Grundes', async () => {
    vi.spyOn(api, 'listReasons').mockResolvedValue([
      { id: 'r1', name: 'Schule', color: '#123456', base_behavior: 'worked', is_active: true, sort_order: 0, tracks_child_sick_limit: false },
    ] as never);
    render(
      <ToastProvider>
        <AbsenceReasonsManager />
      </ToastProvider>,
    );
    expect(screen.getByLabelText('Bezeichnung')).toHaveAttribute('placeholder', 'z. B. Schule');
    expect(screen.getByLabelText('Verhalten').tagName).toBe('SELECT');
    expect(screen.getByLabelText('Farbe')).toHaveAttribute('type', 'color');
    expect(await screen.findByLabelText('Name des Grundes „Schule“')).toHaveValue('Schule');
    expect(screen.getByLabelText('Farbe des Grundes „Schule“')).toHaveAttribute('type', 'color');
    expect(screen.getByRole('button', { name: '„Schule“ löschen' })).toBeInTheDocument();
  });
});
