// #613: Dialog „Arbeitszeit anpassen…" mit Wechsel alle N Wochen.
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { ToastProvider } from '../../../contexts/ToastContext';
import WorkingHoursModal from './WorkingHoursModal';
import { ROTATION_COPY_LABEL, ROTATION_TOGGLE_LABEL } from './workingHoursTexts';
import type { WeekBlocks } from '../../../types/workBlocks';

const getMock = vi.fn();
const postMock = vi.fn();
const previewBodies: Record<string, unknown>[] = [];
vi.mock('../../../api/client', () => ({
  default: {
    get: (url: string, config?: unknown) => getMock(url, config),
    post: (url: string, body?: Record<string, unknown>) => {
      if (String(url).includes('/preview')) {
        previewBodies.push(body ?? {});
        return Promise.resolve({ data: preview() });
      }
      return postMock(url, body);
    },
    delete: vi.fn(),
  },
}));

function preview() {
  return {
    is_retroactive: false,
    period_start: '2026-07-26',
    period_end: '2026-07-26',
    current_daily_target: 8,
    new_daily_target: 8,
    day_targets_current: [8, 8, 8, 8, 8],
    day_targets_new: [8, 8, 8, 8, 8],
    overtime_before: 0,
    overtime_after: 0,
    vacation_days_before: 0,
    vacation_days_after: 0,
    affected_absences: 0,
    affected_time_entries: 0,
    blocked_reason: null,
    closed_years: [],
    closed_year_warning: null,
    is_shortening: false,
  };
}

function history(rows: Record<string, unknown>[] = []) {
  return {
    data: rows.map((r) => ({
      user_id: 'u1',
      created_at: '2026-01-01T10:00:00Z',
      use_daily_schedule: true,
      hours_monday: 8,
      hours_tuesday: 8,
      hours_wednesday: 8,
      hours_thursday: 8,
      hours_friday: 8,
      work_days_per_week: 5,
      vacation_days: 30,
      track_hours: true,
      milog_working_time_account: false,
      agreed_monthly_hours: null,
      use_fixed_monthly_target: false,
      ...r,
    })),
  };
}

function renderModal(props: Record<string, unknown> = {}) {
  return render(
    <ToastProvider>
      <WorkingHoursModal
        userId="u1"
        userName="Petra Schulz"
        currentWeeklyHours={40}
        currentUseDailySchedule
        currentDayHours={[8, 8, 8, 8, 8]}
        currentWorkDays={5}
        onClose={() => {}}
        onChanged={() => {}}
        {...props}
      />
    </ToastProvider>,
  );
}

const lastPreview = () => previewBodies[previewBodies.length - 1];

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  // Sonntag 26.07.2026 → Montag der Woche 20.07.2026
  vi.setSystemTime(new Date('2026-07-26T12:00:00Z'));
  previewBodies.length = 0;
  getMock.mockReset().mockResolvedValue(history());
  postMock.mockReset().mockResolvedValue({ data: { id: 'c-new', adjusted_absences: 0, warning: null } });
});

afterEach(() => {
  vi.useRealTimers();
});

describe('Wechsel alle N Wochen im Dialog (#613)', () => {
  it('Einschalten übernimmt die bisherige Woche in alle Zykluswochen', async () => {
    renderModal();
    fireEvent.change(screen.getByLabelText('Freitag'), { target: { value: '4' } });
    fireEvent.click(screen.getByLabelText(ROTATION_TOGGLE_LABEL));
    const tabs = within(screen.getByRole('tablist', { name: 'Wochen im Wechsel' })).getAllByRole('tab');
    expect(tabs.map((t) => t.textContent)).toEqual(['Woche 1', 'Woche 2']);
    expect(tabs[0]).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByLabelText('Wechsel alle … Wochen')).toHaveValue('2');
    expect(screen.getByLabelText('Woche 1 beginnt am')).toHaveValue('2026-07-20');
    fireEvent.click(tabs[1]);
    expect(tabs[1]).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByLabelText('Freitag')).toHaveValue(4);
    expect(screen.getByLabelText('Montag')).toHaveValue(8);
    expect(screen.getByRole('group', { name: 'Übersicht des Wechsels' })).toHaveTextContent(
      'Ø 36,0 h/Woche im Wechsel über 2 Wochen · Woche 1: 36,0 h · Woche 2: 36,0 h',
    );
  });

  it('sendet nur `rotation` — ohne Wochen-/Tagesstunden und Blöcke — in Vorschau und Speichern', async () => {
    renderModal();
    fireEvent.click(screen.getByLabelText(ROTATION_TOGGLE_LABEL));
    fireEvent.click(screen.getByRole('tab', { name: 'Woche 2' }));
    fireEvent.change(screen.getByLabelText('Freitag'), { target: { value: '0' } });
    fireEvent.change(screen.getByLabelText('Donnerstag'), { target: { value: '2' } });
    await waitFor(() => expect(lastPreview()?.rotation).toBeDefined(), { timeout: 3000 });
    await waitFor(() => expect((lastPreview().rotation as { weeks: unknown[] }).weeks[1]).toEqual({ hours: [8, 8, 8, 2, 0] }), { timeout: 3000 });
    const body = lastPreview();
    expect(body.rotation).toEqual({ anchor: '2026-07-20', weeks: [{ hours: [8, 8, 8, 8, 8] }, { hours: [8, 8, 8, 2, 0] }] });
    for (const key of ['weekly_hours', 'blocks', 'hours_monday', 'hours_friday', 'use_daily_schedule', 'work_days_per_week']) {
      expect(body).not.toHaveProperty(key);
    }
    const save = screen.getByRole('button', { name: 'Speichern' });
    await waitFor(() => expect(save).not.toBeDisabled(), { timeout: 3000 });
    fireEvent.click(save);
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    const sent = postMock.mock.calls[0][1] as Record<string, unknown>;
    expect(sent.rotation).toEqual(body.rotation);
    expect(sent).not.toHaveProperty('weekly_hours');
    expect(sent).not.toHaveProperty('blocks');
    expect(sent).not.toHaveProperty('hours_monday');
  });

  it('mehr Wochen kopieren Woche 1 in die neuen Reiter; „Woche 1 in alle Wochen kopieren" gleicht an', async () => {
    renderModal();
    fireEvent.click(screen.getByLabelText(ROTATION_TOGGLE_LABEL));
    fireEvent.click(screen.getByRole('tab', { name: 'Woche 2' }));
    fireEvent.change(screen.getByLabelText('Montag'), { target: { value: '5' } });
    fireEvent.change(screen.getByLabelText('Wechsel alle … Wochen'), { target: { value: '3' } });
    expect(screen.getAllByRole('tab')).toHaveLength(3);
    fireEvent.click(screen.getByRole('tab', { name: 'Woche 3' }));
    expect(screen.getByLabelText('Montag')).toHaveValue(8);
    fireEvent.click(screen.getByRole('tab', { name: 'Woche 2' }));
    expect(screen.getByLabelText('Montag')).toHaveValue(5);
    fireEvent.click(screen.getByRole('button', { name: ROTATION_COPY_LABEL }));
    expect(screen.getByLabelText('Montag')).toHaveValue(8);
    fireEvent.change(screen.getByLabelText('Wechsel alle … Wochen'), { target: { value: '2' } });
    expect(screen.getAllByRole('tab')).toHaveLength(2);
  });

  it('zeigt die nächsten Wochen mit Datum und Zykluswoche und den Urlaubsvorschlag als Knopf', async () => {
    renderModal();
    fireEvent.click(screen.getByLabelText(ROTATION_TOGGLE_LABEL));
    fireEvent.click(screen.getByRole('tab', { name: 'Woche 2' }));
    for (const day of ['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag']) {
      fireEvent.change(screen.getByLabelText(day), { target: { value: '0' } });
    }
    fireEvent.change(screen.getByLabelText('Woche 1 beginnt am'), { target: { value: '2026-07-15' } });
    const next = within(screen.getByRole('list', { name: 'Nächste Wochen im Wechsel' })).getAllByRole('listitem');
    expect(next[0]).toHaveTextContent('ab Mo 20.07.2026: Woche 2 (0,0 h)');
    expect(next[1]).toHaveTextContent('ab Mo 27.07.2026: Woche 1 (40,0 h)');
    // Ø 2,5 Tage → 30 × 2,5 ÷ 5 = 15; nicht still übernommen
    expect(screen.getByLabelText('Urlaubsanspruch pro Jahr ab diesem Datum')).toHaveValue(30);
    fireEvent.click(screen.getByRole('button', { name: 'Vorschlag übernehmen (15)' }));
    expect(screen.getByLabelText('Urlaubsanspruch pro Jahr ab diesem Datum')).toHaveValue(15);
  });

  it('meldet eine Woche über 60 h mit dem Text des Servers und sperrt das Speichern', async () => {
    renderModal();
    fireEvent.click(screen.getByLabelText(ROTATION_TOGGLE_LABEL));
    fireEvent.click(screen.getByRole('tab', { name: 'Woche 2' }));
    fireEvent.change(screen.getByLabelText('Montag'), { target: { value: '24' } });
    fireEvent.change(screen.getByLabelText('Dienstag'), { target: { value: '24' } });
    expect(screen.getByRole('alert')).toHaveTextContent('Woche 2: Die Summe der Tagesstunden darf 60 nicht überschreiten.');
    expect(screen.getByRole('button', { name: 'Speichern' })).toBeDisabled();
  });

  it('Blockwochen senden je Woche nur `blocks`', async () => {
    const week: WeekBlocks = [0, 1, 2, 3, 4].map(() => ({ blocks: [{ start: '08:00', end: '12:00' }], pause_minutes: 0 }));
    renderModal({ currentBlocks: week });
    expect(screen.getByLabelText('Nach Arbeitsblöcken')).toBeChecked();
    fireEvent.click(screen.getByLabelText(ROTATION_TOGGLE_LABEL));
    await waitFor(() => expect(lastPreview()?.rotation).toBeDefined(), { timeout: 3000 });
    const rot = lastPreview().rotation as { weeks: Record<string, unknown>[] };
    expect(rot.weeks).toHaveLength(2);
    expect(rot.weeks[0]).toEqual({ blocks: week });
    expect(rot.weeks[1]).not.toHaveProperty('hours');
    expect(lastPreview()).not.toHaveProperty('blocks');
  });

  it('öffnet mit eingeschaltetem Wechsel, wenn die Person im Wechsel arbeitet; der Verlauf markiert die laufende Woche', async () => {
    const rotation = {
      anchor: '2026-07-13',
      weeks: [{ hours: [8, 8, 8, 8, 2], blocks: null }, { hours: [8, 8, 8, 2, 0], blocks: null }],
    };
    getMock.mockResolvedValue(history([{
      id: 'c1', effective_from: '2026-07-13', weekly_hours: 30, rotation,
      hours_monday: 8, hours_tuesday: 8, hours_wednesday: 8, hours_thursday: 5, hours_friday: 1,
    }]));
    renderModal({
      currentWeeklyHours: 30,
      currentDayHours: [8, 8, 8, 2, 0],
      currentRotation: { ...rotation, current_week: 1, weeks: rotation.weeks.map((w) => ({ ...w, weekly_hours: 0 })) },
    });
    expect(screen.getByLabelText(ROTATION_TOGGLE_LABEL)).toBeChecked();
    expect(screen.getByLabelText('Woche 1 beginnt am')).toHaveValue('2026-07-13');
    expect(screen.getByLabelText('Freitag')).toHaveValue(2);
    fireEvent.click(screen.getByRole('tab', { name: 'Woche 2' }));
    expect(screen.getByLabelText('Freitag')).toHaveValue(0);
    // Verlauf: alle Wochen, die laufende (20.07. = Woche 2) markiert
    const lists = await screen.findAllByRole('list', { name: 'Wochen im Wechsel' });
    const rows = within(lists[lists.length - 1]).getAllByRole('listitem');
    expect(rows[0]).toHaveTextContent('Woche 1: Mo 8,0 / Di 8,0 / Mi 8,0 / Do 8,0 / Fr 2,0 = 34,0 h');
    expect(rows[1]).toHaveTextContent('Woche 2 von 2 – diese Woche: Mo 8,0 / Di 8,0 / Mi 8,0 / Do 2,0 = 26,0 h');
    expect(rows[1]).toHaveAttribute('aria-current', 'true');
    expect(screen.getAllByText(/Ø 30,0 Std\/Woche im Wechsel über 2 Wochen/).length).toBeGreaterThan(0);
    // unverändert geöffnet → nichts zu speichern
    expect(await screen.findByText(/Noch nichts zu speichern/)).toBeInTheDocument();
  });

  it('Ausschalten behält Woche 1 als feste Woche', async () => {
    renderModal();
    fireEvent.click(screen.getByLabelText(ROTATION_TOGGLE_LABEL));
    fireEvent.change(screen.getByLabelText('Freitag'), { target: { value: '3' } });
    fireEvent.click(screen.getByLabelText(ROTATION_TOGGLE_LABEL));
    expect(screen.queryByRole('tablist')).not.toBeInTheDocument();
    expect(screen.getByLabelText('Freitag')).toHaveValue(3);
  });
});
