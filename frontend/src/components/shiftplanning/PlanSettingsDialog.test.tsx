import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../../api/shiftPlanning', () => ({ updatePlan: vi.fn() }));
vi.mock('../../contexts/ToastContext', () => ({
  useToast: () => ({ success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() }),
}));

import * as api from '../../api/shiftPlanning';
import PlanSettingsDialog from './PlanSettingsDialog';
import type { PlanDetail } from '../../api/shiftPlanning';

const plan: PlanDetail = {
  id: 'p1',
  name: 'Herbstplan',
  description: null,
  is_active: false,
  active_from_date: '2026-09-01',
  active_until_date: null,
  active_today: false,
  visible_to_employees: false,
  slots: [],
  validation: { is_valid: true, understaffed_slot_ids: [] },
};

describe('PlanSettingsDialog', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (api.updatePlan as ReturnType<typeof vi.fn>).mockResolvedValue({});
  });

  it('spiegelt den aktuellen Freigabe-Zustand', () => {
    render(
      <PlanSettingsDialog isOpen plan={{ ...plan, visible_to_employees: true }} onSaved={() => {}} onClose={() => {}} />,
    );
    expect(screen.getByLabelText(/Für Mitarbeitende sichtbar/i)).toBeChecked();
  });

  it('sendet die eingeschaltete Freigabe mit', async () => {
    render(<PlanSettingsDialog isOpen plan={plan} onSaved={() => {}} onClose={() => {}} />);

    fireEvent.click(screen.getByLabelText(/Für Mitarbeitende sichtbar/i));
    fireEvent.click(screen.getByRole('button', { name: /Speichern/i }));

    await waitFor(() => expect(api.updatePlan).toHaveBeenCalled());
    expect((api.updatePlan as ReturnType<typeof vi.fn>).mock.calls[0][1]).toMatchObject({
      visible_to_employees: true,
    });
  });

  it('sendet die Freigabe auch dann mit, wenn sie unverändert aus bleibt', async () => {
    render(<PlanSettingsDialog isOpen plan={plan} onSaved={() => {}} onClose={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: /Speichern/i }));

    await waitFor(() => expect(api.updatePlan).toHaveBeenCalled());
    expect((api.updatePlan as ReturnType<typeof vi.fn>).mock.calls[0][1]).toMatchObject({
      visible_to_employees: false,
    });
  });
});

describe('PlanSettingsDialog — im Wechsel (#607)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (api.updatePlan as ReturnType<typeof vi.fn>).mockResolvedValue({});
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date(2026, 11, 15, 10, 0, 0)); // Di, 15.12.2026
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it('sendet ohne Wechsel alle drei Felder als null (Vollersatz)', async () => {
    render(<PlanSettingsDialog isOpen plan={plan} onSaved={() => {}} onClose={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: /Speichern/i }));
    await waitFor(() => expect(api.updatePlan).toHaveBeenCalled());
    expect((api.updatePlan as ReturnType<typeof vi.fn>).mock.calls[0][1]).toMatchObject({
      rotation_weeks: null,
      rotation_position: null,
      rotation_anchor_date: null,
    });
  });

  it('Wechsel einschalten: Woche 2 von 2, Stichtag auf Montag normiert, Vorschau mit KW', async () => {
    render(
      <PlanSettingsDialog isOpen plan={{ ...plan, is_active: true, active_from_date: null }} onSaved={() => {}} onClose={() => {}} />,
    );
    fireEvent.click(screen.getByLabelText('im Wechsel'));
    fireEvent.change(screen.getByLabelText('dieser Plan ist'), { target: { value: '2' } });
    fireEvent.change(screen.getByLabelText(/Stichtag/), { target: { value: '2026-12-17' } });
    expect(screen.getByText(/Woche ab Montag, 14\.12\.2026 \(KW 51\)/)).toBeInTheDocument();
    expect(screen.getByTestId('rotation-preview')).toHaveTextContent(
      'Nächste Wochen, in denen dieser Plan gilt: KW 52 (ab 21.12.2026), KW 1 (ab 04.01.2027), KW 3 (ab 18.01.2027)',
    );
    fireEvent.click(screen.getByRole('button', { name: /Speichern/i }));
    await waitFor(() => expect(api.updatePlan).toHaveBeenCalled());
    expect((api.updatePlan as ReturnType<typeof vi.fn>).mock.calls[0][1]).toMatchObject({
      rotation_weeks: 2,
      rotation_position: 1,
      rotation_anchor_date: '2026-12-14',
    });
  });

  it('übernimmt einen bestehenden Rhythmus und hält ihn beim Speichern', async () => {
    render(
      <PlanSettingsDialog
        isOpen
        plan={{ ...plan, rotation_weeks: 3, rotation_position: 2, rotation_anchor_date: '2026-11-30' }}
        onSaved={() => {}}
        onClose={() => {}}
      />,
    );
    expect(screen.getByLabelText('im Wechsel')).toBeChecked();
    expect(screen.getByLabelText('alle … Wochen')).toHaveValue('3');
    fireEvent.click(screen.getByRole('button', { name: /Speichern/i }));
    await waitFor(() => expect(api.updatePlan).toHaveBeenCalled());
    expect((api.updatePlan as ReturnType<typeof vi.fn>).mock.calls[0][1]).toMatchObject({
      rotation_weeks: 3,
      rotation_position: 2,
      rotation_anchor_date: '2026-11-30',
    });
  });

  it('kleinere Wochenzahl zieht die Position mit', () => {
    render(
      <PlanSettingsDialog
        isOpen
        plan={{ ...plan, rotation_weeks: 4, rotation_position: 3, rotation_anchor_date: '2026-12-14' }}
        onSaved={() => {}}
        onClose={() => {}}
      />,
    );
    fireEvent.change(screen.getByLabelText('alle … Wochen'), { target: { value: '2' } });
    expect(screen.getByLabelText('dieser Plan ist')).toHaveValue('2');
  });
});
