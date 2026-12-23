// #613: Dialog „Arbeitszeit anpassen…" mit Wechsel alle N Wochen.
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { ToastProvider } from '../../../contexts/ToastContext';
import WorkingHoursModal from './WorkingHoursModal';
import { LEGACY_BOX_TITLE, ROTATION_COPY_LABEL, ROTATION_TOGGLE_LABEL } from './workingHoursTexts';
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

let previewExtra: Record<string, unknown> = {};
function preview() {
  return {
    ...previewExtra,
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
  previewExtra = {};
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
    const lists = await screen.findAllByRole('list', { name: 'Wochen des Wechsels im Verlauf' });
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

  it('H1: leeres „Gültig ab" stürzt nicht ab — keine nächsten Wochen, keine Vorschau, Speichern gesperrt', async () => {
    renderModal();
    fireEvent.click(screen.getByLabelText(ROTATION_TOGGLE_LABEL));
    await waitFor(() => expect(lastPreview()?.rotation).toBeDefined(), { timeout: 3000 });
    const before = previewBodies.length;
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '' } });
    expect(screen.queryByRole('list', { name: 'Nächste Wochen im Wechsel' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Speichern' })).toBeDisabled();
    await new Promise((r) => setTimeout(r, 700));
    expect(previewBodies.length).toBe(before);
  });

  it('M4: „Woche 1 beginnt am" zeigt den getippten Wert, der Montag steht als Hinweis', async () => {
    renderModal();
    fireEvent.click(screen.getByLabelText(ROTATION_TOGGLE_LABEL));
    const anchor = screen.getByLabelText('Woche 1 beginnt am');
    fireEvent.change(anchor, { target: { value: '0002-12-16' } });
    expect(anchor).toHaveValue('0002-12-16');
    fireEvent.change(anchor, { target: { value: '2026-12-16' } });
    expect(anchor).toHaveValue('2026-12-16');
    expect(screen.getByText('Gezählt wird ab Mo 14.12.2026.')).toBeInTheDocument();
    await waitFor(() => expect((lastPreview()?.rotation as { anchor?: string })?.anchor).toBe('2026-12-14'), { timeout: 3000 });
  });

  it('M1: Tage → Blöcke → Tage behält die Stunden jeder Woche', async () => {
    renderModal();
    fireEvent.click(screen.getByLabelText(ROTATION_TOGGLE_LABEL));
    fireEvent.click(screen.getByRole('tab', { name: 'Woche 2' }));
    fireEvent.change(screen.getByLabelText('Montag'), { target: { value: '5' } });
    fireEvent.click(screen.getByLabelText('Nach Arbeitsblöcken'));
    fireEvent.click(screen.getByLabelText('Nach Tagen'));
    expect(screen.getByLabelText(ROTATION_TOGGLE_LABEL)).toBeChecked();
    fireEvent.click(screen.getByRole('tab', { name: 'Woche 2' }));
    expect(screen.getByLabelText('Montag')).toHaveValue(5);
    fireEvent.click(screen.getByRole('tab', { name: 'Woche 1' }));
    expect(screen.getByLabelText('Montag')).toHaveValue(8);
  });

  it('N2: „Gleichmäßig" übernimmt Woche 1 statt den Wechsel still zu verwerfen', async () => {
    renderModal();
    fireEvent.click(screen.getByLabelText(ROTATION_TOGGLE_LABEL));
    fireEvent.change(screen.getByLabelText('Freitag'), { target: { value: '3' } });
    fireEvent.click(screen.getByLabelText('Gleichmäßig'));
    expect(screen.getByLabelText('Wochenstunden')).toHaveValue(35);
    expect(screen.getByLabelText('Arbeitstage pro Woche')).toHaveValue(5);
  });

  it('M2: Altfenster im Wechsel nach Tagen — Behalten geht nicht, Umwandeln schreibt alle Wochen', async () => {
    const legacy: WeekBlocks = [0, 1, 2, 3, 4].map(() => ({ blocks: [{ start: '07:30', end: '16:30' }], pause_minutes: null }));
    getMock.mockResolvedValue(history([{ id: 'c1', effective_from: '2026-01-01', weekly_hours: 40, blocks: legacy }]));
    renderModal();
    await screen.findByRole('group', { name: LEGACY_BOX_TITLE });
    fireEvent.click(screen.getByLabelText(ROTATION_TOGGLE_LABEL));
    const box = screen.getByRole('group', { name: LEGACY_BOX_TITLE });
    expect(box).toHaveTextContent('gilt im Wechsel nicht weiter');
    expect(box).not.toHaveTextContent('Bleibt mit dieser Änderung bestehen');
    fireEvent.click(within(box).getByRole('button', { name: 'In Arbeitszeit-Blöcke umwandeln' }));
    expect(screen.getByLabelText('Nach Arbeitsblöcken')).toBeChecked();
    fireEvent.click(screen.getByRole('tab', { name: /^Woche 2/ }));
    expect(screen.getByLabelText('Mo Block 1 von')).toHaveValue('07:30');
  });

  it('M3: Blockwechsel ohne Stundenzählung öffnet unverändert im Blockmodus', async () => {
    const week: WeekBlocks = [0, 1, 2, 3, 4].map(() => ({ blocks: [{ start: '08:00', end: '12:00' }], pause_minutes: 0 }));
    const rotation = { anchor: '2026-07-13', weeks: [{ hours: [4, 4, 4, 4, 4], blocks: week }, { hours: [4, 4, 4, 4, 4], blocks: week.map((d, i) => (i === 4 ? { blocks: [], pause_minutes: 0 } : d)) }] };
    rotation.weeks[1].hours = [4, 4, 4, 4, 0];
    getMock.mockResolvedValue(history([{
      id: 'c1', effective_from: '2026-07-13', weekly_hours: 18, rotation, track_hours: false,
      hours_monday: 4, hours_tuesday: 4, hours_wednesday: 4, hours_thursday: 4, hours_friday: 2,
    }]));
    renderModal({ currentWeeklyHours: 18, trackHours: false, currentRotation: { ...rotation, current_week: 1, weeks: rotation.weeks.map((w) => ({ ...w, weekly_hours: 0 })) } });
    expect(screen.getByLabelText('Nach Arbeitsblöcken')).toBeChecked();
    expect(await screen.findByText(/Noch nichts zu speichern/)).toBeInTheDocument();
  });

  it('N3 + ArbZG: Blockfehler nur einmal, fehlerhafter Reiter markiert; Woche ohne Blöcke mit Hinweis', async () => {
    const week: WeekBlocks = [0, 1, 2, 3, 4].map(() => ({ blocks: [{ start: '08:00', end: '12:00' }], pause_minutes: 0 }));
    renderModal({ currentBlocks: week });
    fireEvent.click(screen.getByLabelText(ROTATION_TOGGLE_LABEL));
    expect(screen.getByText('Nur für einen festen Rhythmus: Die Gutschrift bei Krankheit folgt diesen Wochen, nicht dem Schichtplan.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: 'Woche 2' }));
    fireEvent.change(screen.getByLabelText('Mo Block 1 bis'), { target: { value: '07:00' } });
    expect(screen.getAllByRole('alert')).toHaveLength(1);
    expect(screen.getByRole('tab', { name: 'Woche 2 (Fehler)' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: 'Woche 1' }));
    const alerts = screen.getAllByRole('alert');
    expect(alerts).toHaveLength(1);
    expect(alerts[0].textContent).toMatch(/^Woche 2: /);
    fireEvent.click(screen.getByRole('tab', { name: 'Woche 2 (Fehler)' }));
    for (const d of ['Mo', 'Di', 'Mi', 'Do', 'Fr']) fireEvent.click(screen.getByLabelText(`${d} Block 1 entfernen`));
    expect(screen.getByText('Woche 2 hat keine Arbeitszeit-Blöcke: dort gestempelte Zeit wird mit 0 h angerechnet, bis sie anerkannt wird.')).toBeInTheDocument();
  });

  it('zeigt die Hinweise der Vorschau je Woche auch im Tagesmodus', async () => {
    previewExtra = { block_break_notices: ['Woche 2, Mo: über 10 Stunden (§ 3 ArbZG).'] };
    renderModal();
    fireEvent.click(screen.getByLabelText(ROTATION_TOGGLE_LABEL));
    const list = await screen.findByRole('list', { name: 'Hinweise zum Plan' }, { timeout: 3000 });
    expect(list).toHaveTextContent('Woche 2, Mo: über 10 Stunden (§ 3 ArbZG).');
  });
});
