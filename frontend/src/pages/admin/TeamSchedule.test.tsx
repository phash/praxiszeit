import { act, render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { ToastProvider } from '../../contexts/ToastContext';
import TeamSchedule from './TeamSchedule';
import { todayBerlin } from '../../utils/absenceRules';
import type { WeekBlocks } from '../../types/workBlocks';

const getMock = vi.fn();
vi.mock('../../api/client', () => ({
  default: { get: (url: string, config?: unknown) => getMock(url, config) },
}));

// Der Dialog „Arbeitszeit anpassen…" ist eigens getestet — hier zählt nur,
// womit die Übersicht ihn öffnet.
const modalProps: Record<string, unknown>[] = [];
vi.mock('./users/WorkingHoursModal', () => ({
  default: (props: Record<string, unknown>) => {
    modalProps.push(props);
    return <div data-testid="wh-modal">Dialog {String(props.userName)}</div>;
  },
}));

const day = (blocks: [string, string][] = []) => ({
  blocks: blocks.map(([start, end]) => ({ start, end })), pause_minutes: 0,
});
const ANNA: WeekBlocks = [day([['07:30', '13:00'], ['15:00', '18:00']]), day(), day(), day(), day()];
const BERT: WeekBlocks = [day(), day([['08:00', '12:00']]), day(), day([['08:00', '12:00']]), day()];

const schedule = { weekly_hours: 8.5, use_daily_schedule: true, hours_monday: 8.5, hours_tuesday: 0,
  hours_wednesday: 0, hours_thursday: 0, hours_friday: 0, work_days_per_week: 1 };

function rows() {
  return [
    { user_id: 'a', first_name: 'Anna', last_name: 'Arzt', department: 'Ärzte', calendar_color: '#93C5FD',
      track_hours: true, use_fixed_monthly_target: false, blocks: ANNA, legacy: false, schedule,
      next_change: { effective_from: '2026-11-02', blocks: BERT } },
    { user_id: 'b', first_name: 'Bert', last_name: 'Berg', department: 'MFA', calendar_color: '#FCA5A5',
      track_hours: true, use_fixed_monthly_target: false, blocks: BERT, legacy: false, schedule, next_change: null },
    { user_id: 'c', first_name: 'Clara', last_name: 'Clausen', department: 'MFA', calendar_color: '#86EFAC',
      track_hours: true, use_fixed_monthly_target: false, blocks: null, legacy: false, schedule, next_change: null },
  ];
}

function renderPage() {
  return render(<ToastProvider><TeamSchedule /></ToastProvider>);
}

beforeEach(() => {
  modalProps.length = 0;
  getMock.mockReset().mockResolvedValue({ data: rows() });
});

describe('Teamübersicht: gemessene Breite', () => {
  afterEach(() => { vi.unstubAllGlobals(); });

  it('füllt die Beschriftung nach der gemessenen Rasterbreite (ResizeObserver)', async () => {
    let cb: ResizeObserverCallback = () => {};
    vi.stubGlobal('ResizeObserver', class {
      constructor(c: ResizeObserverCallback) { cb = c; }
      observe() {}
      disconnect() {}
      unobserve() {}
    });
    renderPage();
    await screen.findByText('Arzt, Anna');
    // Ohne Messung (Mindestbreite): Anna Mo 07:30–13:00 nur „7:30–“
    const el = screen.getByTitle('Arzt, Anna · Mo 07:30–13:00');
    expect(el).toHaveTextContent(/^7:30–$/);
    act(() => { cb([{ contentRect: { width: 1424 } } as ResizeObserverEntry], {} as ResizeObserver); });
    expect(screen.getByTitle('Arzt, Anna · Mo 07:30–13:00')).toHaveTextContent(/^7:30–13$/);
    expect(screen.getByTitle('Arzt, Anna · Mo 15:00–18:00')).toHaveTextContent(/^15–18$/);
  });

  it('ohne ResizeObserver (Rückfall) bleibt die Mindestbreite', async () => {
    vi.stubGlobal('ResizeObserver', undefined);
    renderPage();
    await screen.findByText('Arzt, Anna');
    expect(screen.getByTitle('Arzt, Anna · Mo 07:30–13:00')).toHaveTextContent(/^7:30–$/);
  });
});

describe('Teamübersicht der Arbeitszeiten', () => {
  it('schneidet keine Beschriftung ab: nach Breite voll, nur Beginn oder leer; die volle Zeit steht in Titel und aria-label', async () => {
    renderPage();
    await screen.findByText('Arzt, Anna');
    const full = screen.getByTitle('Berg, Bert · Di 08:00–12:00');
    expect(full).toHaveTextContent(/^8–12$/);
    const startOnly = screen.getByTitle('Arzt, Anna · Mo 07:30–13:00');
    expect(startOnly).toHaveTextContent(/^7:30–$/);
    const none = screen.getByTitle('Arzt, Anna · Mo 15:00–18:00');
    expect(none).toHaveTextContent(/^$/);
    for (const [el, t] of [[full, 'Berg, Bert · Di 08:00–12:00'], [startOnly, 'Arzt, Anna · Mo 07:30–13:00'], [none, 'Arzt, Anna · Mo 15:00–18:00']] as const) {
      expect(el).toHaveAttribute('role', 'img');
      expect(el).toHaveAttribute('aria-label', t);
    }
  });

  it('zeigt alle Personen mit ihren Blöcken und die nächste Änderung', async () => {
    renderPage();
    expect(await screen.findByText('Arzt, Anna')).toBeInTheDocument();
    expect(screen.getByText('Berg, Bert')).toBeInTheDocument();
    expect(screen.getByTitle('Arzt, Anna · Mo 07:30–13:00')).toBeInTheDocument();
    expect(screen.getByText('ab 02.11.2026 neu')).toBeInTheDocument();
    expect(screen.getByText('keine Arbeitszeit-Blöcke')).toBeInTheDocument();
  });

  it('filtert nach Abteilung: Alle / Ärzte / MFA', async () => {
    renderPage();
    await screen.findByText('Arzt, Anna');
    fireEvent.click(screen.getByRole('button', { name: 'MFA' }));
    expect(screen.queryByText('Arzt, Anna')).toBeNull();
    expect(screen.getByText('Berg, Bert')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Alle' }));
    expect(screen.getByText('Arzt, Anna')).toBeInTheDocument();
  });

  it('fällt auf „Alle" zurück, wenn die gewählte Abteilung nach dem Neuladen fehlt', async () => {
    renderPage();
    await screen.findByText('Arzt, Anna');
    fireEvent.click(screen.getByRole('button', { name: 'MFA' }));
    getMock.mockResolvedValue({ data: rows().filter((r) => r.department !== 'MFA') });
    fireEvent.change(screen.getByLabelText('Stand am'), { target: { value: '2026-10-05' } });
    expect(await screen.findByText('Arzt, Anna')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Alle' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('lädt den Stand zum gewählten Datum', async () => {
    renderPage();
    await screen.findByText('Arzt, Anna');
    fireEvent.change(screen.getByLabelText('Stand am'), { target: { value: '2026-10-05' } });
    await waitFor(() => expect(getMock).toHaveBeenLastCalledWith(
      '/admin/team-schedule', { params: { date: '2026-10-05' } }));
  });

  it('ohne Bearbeiten-Schieber lässt sich nichts verschieben', async () => {
    renderPage();
    await screen.findByText('Arzt, Anna');
    expect(screen.getByRole('switch', { name: 'Bearbeiten' })).toHaveAttribute('aria-checked', 'false');
    const block = screen.getByTitle('Arzt, Anna · Mo 07:30–13:00');
    fireEvent.keyDown(block, { key: 'ArrowRight' });
    expect(screen.getByTitle('Arzt, Anna · Mo 07:30–13:00')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Änderung speichern/ })).toBeNull();
  });

  it('mit Bearbeiten: Block verschieben und den Entwurf im Dialog mit Stichtag öffnen', async () => {
    renderPage();
    await screen.findByText('Arzt, Anna');
    fireEvent.click(screen.getByRole('switch', { name: 'Bearbeiten' }));
    const block = screen.getByRole('button', { name: /Arzt, Anna · Mo 15:00–18:00/ });
    fireEvent.keyDown(block, { key: 'ArrowRight' });        // +15 Min
    fireEvent.keyDown(screen.getByRole('button', { name: /Mo 15:15–18:15/ }), { key: 'ArrowRight', shiftKey: true }); // Ende +15
    expect(screen.getByRole('button', { name: /Arzt, Anna · Mo 15:15–18:30/ })).toBeInTheDocument();

    const row = screen.getByTestId('team-row-a');
    fireEvent.click(within(row).getByRole('button', { name: 'Änderung speichern…' }));
    expect(screen.getByTestId('wh-modal')).toHaveTextContent('Anna Arzt');
    const props = modalProps[modalProps.length - 1];
    expect((props.initialBlocks as WeekBlocks)[0].blocks).toEqual([
      { start: '07:30', end: '13:00' }, { start: '15:15', end: '18:30' }]);
    expect(props.userId).toBe('a');
    expect(typeof props.initialEffectiveFrom).toBe('string');
  });

  it('nach einer Tastatur-Verschiebung holt die Seite den Fokus nicht ständig zurück', async () => {
    renderPage();
    await screen.findByText('Arzt, Anna');
    fireEvent.click(screen.getByRole('switch', { name: 'Bearbeiten' }));
    fireEvent.keyDown(screen.getByRole('button', { name: /Arzt, Anna · Mo 07:30–13:00/ }), { key: 'ArrowRight' });
    const chip = screen.getByRole('button', { name: 'Ärzte' });
    chip.focus();
    fireEvent.click(chip);   // neues Rendern
    expect(document.activeElement).toBe(chip);
  });

  it('user-03: bei vergangenem „Stand am" schlägt der Dialog „Gültig ab" frühestens heute vor', async () => {
    renderPage();
    await screen.findByText('Arzt, Anna');
    fireEvent.change(screen.getByLabelText('Stand am'), { target: { value: '2026-01-05' } });
    await waitFor(() => expect(getMock).toHaveBeenLastCalledWith('/admin/team-schedule', { params: { date: '2026-01-05' } }));
    await screen.findByText('Arzt, Anna');
    fireEvent.click(screen.getByRole('switch', { name: 'Bearbeiten' }));
    fireEvent.keyDown(screen.getByRole('button', { name: /Arzt, Anna · Mo 15:00–18:00/ }), { key: 'ArrowRight' });
    fireEvent.click(within(screen.getByTestId('team-row-a')).getByRole('button', { name: 'Änderung speichern…' }));
    const props = modalProps[modalProps.length - 1];
    expect(props.initialEffectiveFrom).toBe(todayBerlin());
  });

  it('user-04: Tab (keine Pfeiltaste) merkt sich keinen Fokus und holt ihn später nicht zurück', async () => {
    renderPage();
    await screen.findByText('Arzt, Anna');
    fireEvent.click(screen.getByRole('switch', { name: 'Bearbeiten' }));
    fireEvent.keyDown(screen.getByRole('button', { name: /Arzt, Anna · Mo 07:30–13:00/ }), { key: 'Tab' });
    const chip = screen.getByRole('button', { name: 'Ärzte' });
    chip.focus();
    fireEvent.click(chip);
    expect(document.activeElement).toBe(chip);
  });

  it('user-18: Personen ohne Stundenzählung verbreitern die Zeitachse nicht', async () => {
    const early = [day([['05:00', '23:00']]), day(), day(), day(), day()];
    getMock.mockResolvedValue({ data: [
      ...rows().slice(0, 2),
      { ...rows()[1], user_id: 'z', first_name: 'Zora', last_name: 'Zett', track_hours: false, blocks: early },
    ] });
    renderPage();
    await screen.findByText('Zett, Zora');
    expect(screen.queryAllByText('5')).toHaveLength(0);
    expect(screen.queryAllByText('22')).toHaveLength(0);
  });

  it('Verwerfen setzt den Entwurf zurück', async () => {
    renderPage();
    await screen.findByText('Arzt, Anna');
    fireEvent.click(screen.getByRole('switch', { name: 'Bearbeiten' }));
    fireEvent.keyDown(screen.getByRole('button', { name: /Arzt, Anna · Mo 07:30–13:00/ }), { key: 'ArrowLeft' });
    expect(screen.getByRole('button', { name: /Arzt, Anna · Mo 07:15–12:45/ })).toBeInTheDocument();
    fireEvent.click(within(screen.getByTestId('team-row-a')).getByRole('button', { name: 'Verwerfen' }));
    expect(screen.getByRole('button', { name: /Arzt, Anna · Mo 07:30–13:00/ })).toBeInTheDocument();
  });

  it('Personen ohne Blöcke öffnen im Bearbeiten-Modus den Dialog ohne Entwurf', async () => {
    renderPage();
    await screen.findByText('Clausen, Clara');
    fireEvent.click(screen.getByRole('switch', { name: 'Bearbeiten' }));
    fireEvent.click(within(screen.getByTestId('team-row-c')).getByRole('button', { name: 'Ändern…' }));
    expect(modalProps[modalProps.length - 1].initialBlocks).toBeNull();
  });

  it('Altfenster (nur Kappung) zählen weder für die Achse noch für die Besetzung', async () => {
    const legacyWeek: WeekBlocks = [{ blocks: [{ start: '00:00', end: '23:59' }], pause_minutes: null },
      day(), day(), day(), day()];
    getMock.mockResolvedValue({ data: [...rows(), {
      user_id: 'l', first_name: 'Leo', last_name: 'Legacy', department: 'MFA', calendar_color: '#000000',
      track_hours: true, use_fixed_monthly_target: false, blocks: legacyWeek, legacy: true, schedule,
      next_change: null }] });
    renderPage();
    await screen.findByText('Legacy, Leo');
    // Achse bleibt 7–19 Uhr: kein Besetzungsfeld um Mitternacht, Mo 07:00 nur Anna
    expect(screen.queryByTitle('Mo 00:00–00:30: 1 Person')).toBeNull();
    expect(screen.getByTitle('Mo 07:30–08:00: 1 Person')).toBeInTheDocument();
  });

  it('zeigt eine Besetzungszeile je Tag', async () => {
    renderPage();
    await screen.findByText('Arzt, Anna');
    // Di 08:00–08:30: nur Bert
    expect(screen.getByTitle('Di 08:00–08:30: 1 Person')).toBeInTheDocument();
  });
});

describe('Teamübersicht: Person im Wechsel (#613)', () => {
  const rotation = {
    anchor: '2026-12-14', current_week: 1,
    weeks: [
      { hours: [8.5, 0, 0, 0, 0], blocks: ANNA, weekly_hours: 8.5 },
      { hours: [0, 4, 0, 4, 0], blocks: BERT, weekly_hours: 8 },
    ],
  };
  function rotationRows() {
    const [anna, ...rest] = rows();
    return [{ ...anna, blocks: BERT, next_change: null, schedule: { ...schedule, weekly_hours: 8.25, rotation } }, ...rest];
  }

  it('zeigt „Woche k von N", sperrt das Ziehen und öffnet den Dialog mit dem Wechsel', async () => {
    getMock.mockResolvedValue({ data: rotationRows() });
    renderPage();
    const row = await screen.findByTestId('team-row-a');
    expect(within(row).getByText('Woche 2 von 2')).toBeInTheDocument();
    expect(within(row).getByText('Ø 8,25 h/Woche')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('switch', { name: 'Bearbeiten' }));
    expect(within(row).getByText('Im Wechsel – Blöcke nur im Dialog ändern.')).toBeInTheDocument();
    // Blöcke der Person im Wechsel sind nicht ziehbar, die der anderen schon.
    expect(screen.queryByRole('button', { name: /Arzt, Anna · Di 08:00–12:00/ })).not.toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Arzt, Anna · Di 08:00–12:00' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Berg, Bert · Di 08:00–12:00/ })).toBeInTheDocument();
    fireEvent.click(within(row).getByRole('button', { name: 'Ändern…' }));
    expect(await screen.findByTestId('wh-modal')).toBeInTheDocument();
    const props = modalProps[modalProps.length - 1];
    expect(props.currentRotation).toEqual(rotation);
    expect(props.initialBlocks).toBeNull();
    // N1: der Rückfall trägt das Mittel über den Zyklus, nicht die Woche des Tages.
    expect(props.currentDayHours).toEqual([4.25, 2, 0, 2, 0]);
  });
});
