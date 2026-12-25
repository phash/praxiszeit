import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { ToastProvider } from '../../contexts/ToastContext';
import Users from './Users';
import { useAuthStore } from '../../stores/authStore';
import type { User } from '../../types/user';
import type { WeekBlocks } from '../../types/workBlocks';

const getMock = vi.fn();
const postMock = vi.fn();
const putMock = vi.fn();
const deleteMock = vi.fn();
vi.mock('../../api/client', () => ({
  default: {
    get: (...a: unknown[]) => getMock(...a),
    post: (...a: unknown[]) => postMock(...a),
    put: (...a: unknown[]) => putMock(...a),
    delete: (...a: unknown[]) => deleteMock(...a),
  },
  // authStore.ts (imported transitively via useAuthStore) pulls these named
  // exports in — never invoked in this test, but the mock module must expose
  // them so the import itself doesn't blow up.
  setAccessToken: vi.fn(),
  getAccessToken: vi.fn(),
  setImpersonating: vi.fn(),
  tryRefreshSession: vi.fn(),
}));

// Release-Review 1.17.0 (Fund 2, MEDIUM): this test targets Users.tsx's OWN
// orchestration (fetchUsers / editingUser state) — NOT UserForm's or
// WorkingHoursModal's internals, which have their own dedicated test files.
// The fake UserForm reproduces the ONE behavior that actually caused the
// regression: the real UserForm resets its formData wholesale in
// `useEffect(..., [editUser])` (UserForm.tsx:82-126) whenever it receives a
// NEW `editUser` OBJECT REFERENCE — even for the very same user id. A PR #423
// effect in Users.tsx (removed by this fix) replaced `editingUser` with a
// fresh object from `users` after every fetchUsers(), which fires WHILE the
// form is still open (e.g. the Wochenstunden-/Carryover-Dialogs' onChanged).
// If Users.tsx ever again hands UserForm a new reference after such a
// background refetch, this fake fails exactly like the real component did.
// Named (capitalized) function components, not anonymous arrows assigned to
// `default` — react-hooks/rules-of-hooks identifies hook-eligible functions by
// name (PascalCase or `use*`); an anonymous `default: (props) => {...}` that
// calls useState/useEffect trips the lint rule despite being valid React.
function FakeUserForm(props: {
  editUser: User | null;
  displayWeeklyHours?: number;
  // Task-11-Review Fix-Runde 1 (Important): analog zu displayWeeklyHours —
  // die Fake exponiert den Prop, damit dieser Test (Users.tsx' EIGENE
  // Orchestration, nicht UserForm's Rendering) nachweist, dass Users.tsx
  // auch die frischen Tageswerte nach jedem fetchUsers() nachzieht, während
  // das Formular offen bleibt.
  displayDayHours?: (number | null)[];
  // Abschluss-Review #431, Fund 3: dieselbe Bauart für die beiden übrigen
  // soll-treibenden Felder, die der Dialog schreibt.
  displayWorkDays?: number;
  displayUseDailySchedule?: boolean;
  // Spec 2026-10-08 (E62/12.2): heute gültige Blöcke, gleiche Bauart.
  displayBlocks?: WeekBlocks | null;
  displayRotation?: unknown;
  // F010: die fünf Vertragsfelder von heute, gleiche Bauart.
  displayContract?: { vacation_days: number; track_hours: boolean };
  onOpenHoursHistory?: (u: User) => void;
}) {
  const [unsavedDept, setUnsavedDept] = useState('');
  useEffect(() => {
    setUnsavedDept('');
  }, [props.editUser]);
  return (
    <div data-testid="fake-user-form">
      <input
        aria-label="Abteilung (unsaved)"
        value={unsavedDept}
        onChange={(e) => setUnsavedDept(e.target.value)}
      />
      <span data-testid="display-weekly-hours">{props.displayWeeklyHours ?? ''}</span>
      <span data-testid="display-day-hours">{(props.displayDayHours ?? []).join(',')}</span>
      <span data-testid="display-work-days">{props.displayWorkDays ?? ''}</span>
      <span data-testid="display-blocks">
        {props.displayBlocks === undefined ? 'undefined' : JSON.stringify(props.displayBlocks)}
      </span>
      <span data-testid="display-rotation">
        {props.displayRotation === undefined ? 'undefined' : JSON.stringify(props.displayRotation)}
      </span>
      <span data-testid="display-contract">
        {props.displayContract ? `${props.displayContract.vacation_days}/${props.displayContract.track_hours}` : ''}
      </span>
      <span data-testid="display-use-daily-schedule">
        {props.displayUseDailySchedule === undefined ? '' : String(props.displayUseDailySchedule)}
      </span>
      <button
        type="button"
        onClick={() => props.editUser && props.onOpenHoursHistory?.(props.editUser)}
      >
        Arbeitszeit anpassen…
      </button>
    </div>
  );
}

// Release-Review 1.17.0 (Fund 2, MEDIUM): this test targets Users.tsx's OWN
// orchestration (fetchUsers / editingUser state) — NOT UserForm's or
// WorkingHoursModal's internals, which have their own dedicated test files.
// The fake UserForm reproduces the ONE behavior that actually caused the
// regression: the real UserForm resets its formData wholesale in
// `useEffect(..., [editUser])` (UserForm.tsx:82-126) whenever it receives a
// NEW `editUser` OBJECT REFERENCE — even for the very same user id. A PR #423
// effect in Users.tsx (removed by this fix) replaced `editingUser` with a
// fresh object from `users` after every fetchUsers(), which fires WHILE the
// form is still open (e.g. the Wochenstunden-/Carryover-Dialogs' onChanged).
// If Users.tsx ever again hands UserForm a new reference after such a
// background refetch, this fake fails exactly like the real component did.
vi.mock('./users/UserForm', () => ({
  default: FakeUserForm,
}));

// The dialog's OWN correctness (preview, sequence guard, stale display …) is
// covered exhaustively in WorkingHoursModal.test.tsx — faked here to a single
// button so this test stays focused on how Users.tsx reacts to `onChanged`.
function FakeWorkingHoursModal(props: {
  onChanged: () => void; currentBlocks?: unknown; trackHours?: boolean;
  currentContract?: { track_hours: boolean; use_fixed_monthly_target: boolean };
}) {
  return (
    <div>
      <span data-testid="modal-track-hours">{String(props.trackHours)}</span>
      <span data-testid="modal-fixed-monthly">{String(props.currentContract?.use_fixed_monthly_target)}</span>
      <span data-testid="modal-blocks">{JSON.stringify(props.currentBlocks ?? null)}</span>
      <button type="button" onClick={props.onChanged}>
        Stundenänderung speichern (simuliert)
      </button>
    </div>
  );
}
vi.mock('./users/WorkingHoursModal', () => ({
  default: FakeWorkingHoursModal,
}));

function makeUser(overrides: Partial<User> = {}): User {
  return {
    id: 'u1',
    username: 'jd',
    email: null,
    first_name: 'Jane',
    last_name: 'Doe',
    role: 'employee',
    weekly_hours: 40,
    vacation_days: 30,
    work_days_per_week: 5,
    track_hours: true,
    exempt_from_arbzg: false,
    is_night_worker: false,
    receives_company_closures: true,
    is_active: true,
    is_hidden: false,
    calendar_color: '#fecaca',
    totp_enabled: false,
    use_daily_schedule: false,
    hours_monday: null,
    hours_tuesday: null,
    hours_wednesday: null,
    hours_thursday: null,
    hours_friday: null,
    first_work_day: null,
    last_work_day: null,
    deactivated_at: null,
    created_at: '2026-01-01T00:00:00Z',
    ...overrides,
  };
}

function renderPage() {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <Users />
      </ToastProvider>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  getMock.mockReset();
  postMock.mockReset().mockResolvedValue({ data: {} });
  putMock.mockReset().mockResolvedValue({ data: {} });
  deleteMock.mockReset().mockResolvedValue({ data: {} });
});

describe('Release-Review 1.17.0 Fund 2: editingUser-Sync darf offene Eingaben nicht verwerfen', () => {
  it('verwirft NICHT die unsaved Eingabe im offenen Formular, wenn der Wochenstunden-Dialog speichert — zieht aber die Anzeige (Summe UND Tagesbreakdown) nach', async () => {
    let currentWeeklyHours = 40;
    // Task-11-Review Fix-Runde 1: die Tageswerte müssen GENAUSO frisch
    // nachgezogen werden wie die Summe — sonst zeigt UserForm's read-only
    // Box (#431) einen frischen Total neben einem eingefrorenen Breakdown.
    let currentDayHours: (number | null)[] = [8, 8, 8, 8, 8];
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/admin/users-overview')) return Promise.resolve({ data: [] });
      if (String(url) === '/admin/users') {
        return Promise.resolve({
          data: [makeUser({
            weekly_hours: currentWeeklyHours,
            use_daily_schedule: true,
            hours_monday: currentDayHours[0],
            hours_tuesday: currentDayHours[1],
            hours_wednesday: currentDayHours[2],
            hours_thursday: currentDayHours[3],
            hours_friday: currentDayHours[4],
          })],
        });
      }
      return Promise.resolve({ data: [] });
    });

    renderPage();
    await screen.findAllByText('Doe, Jane');

    fireEvent.click(screen.getAllByTitle('Bearbeiten')[0]);
    await screen.findByTestId('fake-user-form');
    expect(screen.getByTestId('display-weekly-hours')).toHaveTextContent('40');
    expect(screen.getByTestId('display-day-hours')).toHaveTextContent('8,8,8,8,8');

    // Admin types something unsaved, THEN opens the Wochenstunden-Dialog from
    // within the still-open form (exactly the path UserForm.tsx:385 offers).
    fireEvent.change(screen.getByLabelText('Abteilung (unsaved)'), { target: { value: 'Labor' } });
    expect(screen.getByLabelText('Abteilung (unsaved)')).toHaveValue('Labor');

    fireEvent.click(screen.getByText('Arbeitszeit anpassen…'));

    // Simulate the dialog having saved a change — Di 8→5, server now reports
    // 37h total (20h in the pre-existing weekly_hours-only assertion below).
    currentWeeklyHours = 20;
    currentDayHours = [8, 5, 0, 0, 0];
    fireEvent.click(screen.getByText('Stundenänderung speichern (simuliert)'));

    // The refetch must update the LIVE weekly-hours display …
    await waitFor(() => expect(screen.getByTestId('display-weekly-hours')).toHaveTextContent('20'));
    // … AND the live day-hours breakdown, in the SAME refetch …
    expect(screen.getByTestId('display-day-hours')).toHaveTextContent('8,5,0,0,0');
    // … WITHOUT wiping what the admin had typed into the still-open form.
    expect(screen.getByLabelText('Abteilung (unsaved)')).toHaveValue('Labor');
  });

  it('setzt formData zurück, wenn ein ANDERER Nutzer zum Bearbeiten geöffnet wird', async () => {
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/admin/users-overview')) return Promise.resolve({ data: [] });
      if (String(url) === '/admin/users') {
        return Promise.resolve({
          data: [
            makeUser({ id: 'u1', first_name: 'Jane', last_name: 'Doe', weekly_hours: 40 }),
            makeUser({ id: 'u2', first_name: 'Max', last_name: 'Muster', weekly_hours: 30 }),
          ],
        });
      }
      return Promise.resolve({ data: [] });
    });

    renderPage();
    await screen.findAllByText('Doe, Jane');

    fireEvent.click(screen.getAllByTitle('Bearbeiten')[0]);
    await screen.findByTestId('fake-user-form');
    fireEvent.change(screen.getByLabelText('Abteilung (unsaved)'), { target: { value: 'Labor' } });
    expect(screen.getByLabelText('Abteilung (unsaved)')).toHaveValue('Labor');

    // Switching to a DIFFERENT user is a real edit-session change — the
    // fake's reset-on-new-reference is expected to fire here (unlike the
    // same-user background refetch above).
    fireEvent.click(screen.getAllByTitle('Bearbeiten')[1]);
    // user-14: Wechsel bei offenem Formular fragt vorher nach
    fireEvent.click(await screen.findByRole('button', { name: 'Wechseln' }));
    await waitFor(() => expect(screen.getByTestId('display-weekly-hours')).toHaveTextContent('30'));
    // Der Reset läuft im useEffect NACH dem Commit. In der Vollsuite unter
    // React 19 war er beim direkten Prüfen einmal noch nicht gelaufen → warten.
    await waitFor(() => expect(screen.getByLabelText('Abteilung (unsaved)')).toHaveValue(''));
  });
});

describe('Abschluss-Review #431 Fund 3: Arbeitstage und Modus werden mit nachgezogen', () => {
  it('zieht work_days_per_week und use_daily_schedule in derselben Refetch-Runde nach', async () => {
    // Der gemeldete Fall: MA gleichmäßig 40 h auf 5 Tage; der Admin öffnet
    // „Bearbeiten", dann im offenen Formular den Dialog, trägt „20 h auf 4
    // Tage, gültig ab heute" ein und speichert. Danach zeigte das Formular
    // „20,0 h/Woche" NEBEN „Arbeitstage pro Woche: 5" — der Server hatte 4.
    let weekly = 40;
    let workDays = 5;
    let daily = false;
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/admin/users-overview')) return Promise.resolve({ data: [] });
      if (String(url) === '/admin/users') {
        return Promise.resolve({
          data: [makeUser({
            weekly_hours: weekly, work_days_per_week: workDays, use_daily_schedule: daily,
          })],
        });
      }
      return Promise.resolve({ data: [] });
    });

    renderPage();
    await screen.findAllByText('Doe, Jane');

    fireEvent.click(screen.getAllByTitle('Bearbeiten')[0]);
    await screen.findByTestId('fake-user-form');
    expect(screen.getByTestId('display-work-days')).toHaveTextContent('5');
    expect(screen.getByTestId('display-use-daily-schedule')).toHaveTextContent('false');

    fireEvent.change(screen.getByLabelText('Abteilung (unsaved)'), { target: { value: 'Labor' } });
    fireEvent.click(screen.getByText('Arbeitszeit anpassen…'));

    weekly = 20;
    workDays = 4;
    daily = true;
    fireEvent.click(screen.getByText('Stundenänderung speichern (simuliert)'));

    await waitFor(() => expect(screen.getByTestId('display-weekly-hours')).toHaveTextContent('20'));
    expect(screen.getByTestId('display-work-days')).toHaveTextContent('4');
    expect(screen.getByTestId('display-use-daily-schedule')).toHaveTextContent('true');
    // Und weiterhin ohne die offene Eingabe zu verwerfen — der Grund, warum
    // hier schmale Props stehen und nicht ein neues `editingUser`.
    expect(screen.getByLabelText('Abteilung (unsaved)')).toHaveValue('Labor');
  });
});

describe('Spec 2026-10-08 (PR1): heute gültige Blöcke werden mit nachgezogen', () => {
  it('reicht work_blocks_today als displayBlocks durch und zieht es nach einer Dialog-Speicherung nach', async () => {
    const before: WeekBlocks = [
      { blocks: [{ start: '08:00', end: '17:00' }], pause_minutes: null },
      { blocks: [], pause_minutes: null }, { blocks: [], pause_minutes: null },
      { blocks: [], pause_minutes: null }, { blocks: [], pause_minutes: null },
    ];
    let today: WeekBlocks | null = before;
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/admin/users-overview')) return Promise.resolve({ data: [] });
      if (String(url) === '/admin/users') {
        return Promise.resolve({ data: [makeUser({ work_blocks_today: today })] });
      }
      return Promise.resolve({ data: [] });
    });

    renderPage();
    await screen.findAllByText('Doe, Jane');
    fireEvent.click(screen.getAllByTitle('Bearbeiten')[0]);
    await screen.findByTestId('fake-user-form');
    expect(screen.getByTestId('display-blocks')).toHaveTextContent('"start":"08:00","end":"17:00"');

    fireEvent.click(screen.getByText('Arbeitszeit anpassen…'));
    today = null;
    fireEvent.click(screen.getByText('Stundenänderung speichern (simuliert)'));

    await waitFor(() => expect(screen.getByTestId('display-blocks')).toHaveTextContent('null'));
  });
});

describe('#613 Review M5: der heute gültige Wechsel wird nachgezogen', () => {
  it('reicht schedule_today.rotation als displayRotation durch und zieht es nach dem Speichern nach', async () => {
    const rotation = { anchor: '2026-12-14', current_week: 0, weeks: [
      { hours: [8, 8, 8, 8, 2], blocks: null, weekly_hours: 34 },
      { hours: [8, 8, 8, 2, 0], blocks: null, weekly_hours: 26 },
    ] };
    let todayRotation: typeof rotation | null = rotation;
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/admin/users-overview')) return Promise.resolve({ data: [] });
      if (String(url) === '/admin/users') {
        return Promise.resolve({ data: [makeUser({ schedule_today: {
          weekly_hours: 30, use_daily_schedule: true, work_days_per_week: 5, hours_monday: 8, hours_tuesday: 8,
          hours_wednesday: 8, hours_thursday: 8, hours_friday: 2, rotation: todayRotation,
        } })] });
      }
      return Promise.resolve({ data: [] });
    });
    renderPage();
    await screen.findAllByText('Doe, Jane');
    fireEvent.click(screen.getAllByTitle('Bearbeiten')[0]);
    await screen.findByTestId('fake-user-form');
    expect(screen.getByTestId('display-rotation')).toHaveTextContent('"current_week":0');
    fireEvent.click(screen.getByText('Arbeitszeit anpassen…'));
    todayRotation = null;
    fireEvent.click(screen.getByText('Stundenänderung speichern (simuliert)'));
    await waitFor(() => expect(screen.getByTestId('display-rotation')).toHaveTextContent('null'));
  });
});

describe('Spec 2026-10-08 (12.1): Dialog bekommt heute gültige Blöcke und Stundenzählung', () => {
  it('reicht work_blocks_today und track_hours an den Dialog weiter', async () => {
    const blocks = [{ blocks: [{ start: '08:00', end: '12:00' }], pause_minutes: 0 }];
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/admin/users-overview')) return Promise.resolve({ data: [] });
      if (String(url) === '/admin/users') {
        return Promise.resolve({ data: [makeUser({ track_hours: false, work_blocks_today: blocks as never })] });
      }
      return Promise.resolve({ data: [] });
    });
    renderPage();
    await screen.findAllByText('Doe, Jane');
    fireEvent.click(screen.getAllByRole('button', { name: 'Arbeitszeit & Wochenstunden für Jane Doe' })[0]);
    expect(await screen.findByTestId('modal-track-hours')).toHaveTextContent('false');
    expect(screen.getByTestId('modal-blocks')).toHaveTextContent('08:00');
  });
});

describe('Gesamtreview PR3: Wochenstunden der Liste im deutschen Zahlenformat', () => {
  it('Tabelle und Mobilkarte zeigen 39,58 statt der rohen JS-Zahl 39.58', async () => {
    // Blöcke leiten Wochenstunden mit zwei Nachkommastellen ab (Spec 4.1) —
    // Formular, Dialog und Exporte schreiben sie mit Komma (deHoursExact).
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/admin/users-overview')) return Promise.resolve({ data: [] });
      if (String(url) === '/admin/users') return Promise.resolve({ data: [makeUser({ weekly_hours: 39.58 })] });
      return Promise.resolve({ data: [] });
    });
    renderPage();
    await screen.findAllByText('Doe, Jane');
    expect(screen.getAllByText('39,58')).toHaveLength(2); // Tabelle + Mobilkarte
    expect(screen.queryByText('39.58')).not.toBeInTheDocument();
  });
});

// Gesamtreview 1.20 (Fund 25): die User-Zeile zieht eine zukunftsdatierte
// Änderung erst beim nächsten Schreibvorgang nach (kein Scheduler, Spec 9.8).
// Liste und Formular zeigen deshalb den heute gültigen Stand (`schedule_today`,
// derselbe Resolver wie `work_blocks_today`) — sonst stand „40 h/Woche ·
// Einheitliche Tagesstunden" über „Arbeitszeit heute: Mo 08:00–12:00 …".
describe('Gesamtreview 1.20 Fund 25: heute gültiger Vertragsstand statt User-Zeile', () => {
  const today = {
    weekly_hours: 20, use_daily_schedule: true, work_days_per_week: 4,
    hours_monday: 5, hours_tuesday: 5, hours_wednesday: 5, hours_thursday: 5, hours_friday: 0,
  };

  function mockList(overrides: Partial<User> = {}) {
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/admin/users-overview')) return Promise.resolve({ data: [] });
      if (String(url) === '/admin/users') {
        return Promise.resolve({ data: [makeUser({
          weekly_hours: 40, work_days_per_week: 5, use_daily_schedule: false, ...overrides,
        })] });
      }
      return Promise.resolve({ data: [] });
    });
  }

  it('Tabelle und Mobilkarte zeigen Wochenstunden und Arbeitstage von heute', async () => {
    mockList({ schedule_today: today });
    renderPage();
    await screen.findAllByText('Doe, Jane');
    expect(screen.getAllByText('20,0')).toHaveLength(2); // Tabelle + Mobilkarte
    expect(screen.getByText('4 Tage/Wo')).toBeInTheDocument();
    expect(screen.getByText('4/Wo')).toBeInTheDocument();
    expect(screen.queryByText('40,0')).not.toBeInTheDocument();
  });

  it('das Formular bekommt dieselben Werte als Anzeige-Props', async () => {
    mockList({ schedule_today: today });
    renderPage();
    await screen.findAllByText('Doe, Jane');
    fireEvent.click(screen.getAllByTitle('Bearbeiten')[0]);
    await screen.findByTestId('fake-user-form');
    expect(screen.getByTestId('display-weekly-hours')).toHaveTextContent('20');
    expect(screen.getByTestId('display-work-days')).toHaveTextContent('4');
    expect(screen.getByTestId('display-use-daily-schedule')).toHaveTextContent('true');
    expect(screen.getByTestId('display-day-hours')).toHaveTextContent('5,5,5,5,0');
  });

  it('sortiert „Wochenstd." nach dem heute gültigen Wert', async () => {
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/admin/users-overview')) return Promise.resolve({ data: [] });
      if (String(url) === '/admin/users') {
        return Promise.resolve({ data: [
          // Zeile 40, heute 20 — muss VOR der Person mit 30 h stehen.
          makeUser({ id: 'u1', first_name: 'Jane', last_name: 'Doe', weekly_hours: 40, schedule_today: today }),
          makeUser({ id: 'u2', first_name: 'Max', last_name: 'Muster', weekly_hours: 30 }),
        ] });
      }
      return Promise.resolve({ data: [] });
    });
    renderPage();
    await screen.findAllByText('Doe, Jane');
    fireEvent.click(screen.getByText('Wochenstd.'));
    const names = screen.getAllByText(/^(Doe, Jane|Muster, Max)$/).map((el) => el.textContent);
    expect(names.slice(0, 2)).toEqual(['Doe, Jane', 'Muster, Max']);
  });

  it('#613: im Wechsel steht das Mittel mit Vermerk statt einer Einzelwoche', async () => {
    const rotation = { anchor: '2026-12-14', current_week: 0, weeks: [
      { hours: [8, 8, 8, 8, 2], blocks: null, weekly_hours: 34 },
      { hours: [8, 8, 8, 2, 0], blocks: null, weekly_hours: 26 },
    ] };
    mockList({ schedule_today: { ...today, weekly_hours: 30, rotation } });
    renderPage();
    await screen.findAllByText('Doe, Jane');
    expect(screen.getAllByText('Ø 30,0 h (Wechsel 2 Wochen)')).toHaveLength(2);
  });

  it('Kontrolle: ohne schedule_today (ältere Antwort) gilt weiter die User-Zeile', async () => {
    mockList();
    renderPage();
    await screen.findAllByText('Doe, Jane');
    expect(screen.getAllByText('40,0')).toHaveLength(2);
    expect(screen.getByText('5 Tage/Wo')).toBeInTheDocument();
  });
});

// F010/F011: track_hours und die übrigen Vertragsfelder sind seit 075 je Datum
// historisiert — Liste, Dialog-Props und Formular-Anzeige lesen den heute
// gültigen Snapshot, nicht die (erst beim nächsten Schreiben nachgezogene) Zeile.
describe('F010/F011: Vertragsfelder aus schedule_today', () => {
  const today = {
    weekly_hours: 40, use_daily_schedule: false, work_days_per_week: 5,
    hours_monday: null, hours_tuesday: null, hours_wednesday: null, hours_thursday: null, hours_friday: null,
    vacation_days: 28, track_hours: false, milog_working_time_account: false,
    agreed_monthly_hours: null, use_fixed_monthly_target: false,
  };
  function mockOne() {
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/admin/users-overview')) return Promise.resolve({ data: [] });
      if (String(url) === '/admin/users') {
        return Promise.resolve({ data: [makeUser({ track_hours: true, vacation_days: 30, schedule_today: today })] });
      }
      return Promise.resolve({ data: [] });
    });
  }

  it('Spalte „Stundenzählung" zeigt den Stand von heute', async () => {
    mockOne();
    renderPage();
    await screen.findAllByText('Doe, Jane');
    expect(screen.getByText('✗ Deaktiviert')).toBeInTheDocument();
    expect(screen.queryByText('✓ Aktiv')).not.toBeInTheDocument();
  });

  it('Dialog bekommt trackHours aus schedule_today', async () => {
    mockOne();
    renderPage();
    await screen.findAllByText('Doe, Jane');
    fireEvent.click(screen.getAllByRole('button', { name: 'Arbeitszeit & Wochenstunden für Jane Doe' })[0]);
    expect(await screen.findByTestId('modal-track-hours')).toHaveTextContent('false');
  });

  it('Formular bekommt displayContract aus schedule_today', async () => {
    mockOne();
    renderPage();
    await screen.findAllByText('Doe, Jane');
    fireEvent.click(screen.getAllByTitle('Bearbeiten')[0]);
    await screen.findByTestId('fake-user-form');
    expect(screen.getByTestId('display-contract')).toHaveTextContent('28/false');
  });
});

// Gesamtreview 1.20 (Fund 14): der Dialog erfährt, dass die Person ein festes
// Monats-Soll hat — der Block-Editor beschriftet die Werte dann als „geplant".
describe('Gesamtreview 1.20 Fund 14: feste Monatsarbeitszeit an den Dialog', () => {
  it('reicht use_fixed_monthly_target im heutigen Vertrag (currentContract) weiter', async () => {
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/admin/users-overview')) return Promise.resolve({ data: [] });
      if (String(url) === '/admin/users') {
        return Promise.resolve({ data: [makeUser({
          milog_working_time_account: true, agreed_monthly_hours: 40, use_fixed_monthly_target: true,
        })] });
      }
      return Promise.resolve({ data: [] });
    });
    renderPage();
    await screen.findAllByText('Doe, Jane');
    fireEvent.click(screen.getAllByRole('button', { name: 'Arbeitszeit & Wochenstunden für Jane Doe' })[0]);
    expect(await screen.findByTestId('modal-fixed-monthly')).toHaveTextContent('true');
  });
});

// Review 2026-11-11 (Slice user): user-06/07/13/15
describe('Review 2026-11-11 Users-Liste', () => {
  it('user-07: fordert bis zu 500 Konten an (Server-Default wäre 100)', async () => {
    getMock.mockImplementation((url: string) => Promise.resolve({ data: String(url) === '/admin/users' ? [makeUser()] : [] }));
    renderPage();
    await screen.findAllByText('Doe, Jane');
    const call = getMock.mock.calls.find((c) => c[0] === '/admin/users');
    expect(call?.[1]?.params?.limit).toBe(500);
  });

  it('user-06: Ausfall von users-overview zeigt „Erneut laden" statt endlosem „Lädt..."', async () => {
    let overviewCalls = 0;
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/admin/users-overview')) {
        overviewCalls += 1;
        return overviewCalls === 1 ? Promise.reject(new Error('500')) : Promise.resolve({ data: [] });
      }
      return Promise.resolve({ data: String(url) === '/admin/users' ? [makeUser()] : [] });
    });
    renderPage();
    await screen.findAllByText('Doe, Jane');
    const retry = (await screen.findAllByRole('button', { name: /Erneut laden/ }))[0];
    expect(screen.queryByText('Lädt...')).not.toBeInTheDocument();
    fireEvent.click(retry);
    await waitFor(() => expect(overviewCalls).toBe(2));
  });

  it('user-13: eine späte Antwort des alten Filters überschreibt die neue Liste nicht', async () => {
    let resolveFirst: (v: unknown) => void = () => {};
    let usersCalls = 0;
    getMock.mockImplementation((url: string, cfg?: { params?: Record<string, unknown> }) => {
      if (String(url) === '/admin/users') {
        usersCalls += 1;
        if (usersCalls === 1) return new Promise((r) => { resolveFirst = r; });
        return Promise.resolve({ data: [makeUser({ id: 'u2', last_name: 'Neu' })] });
      }
      void cfg;
      return Promise.resolve({ data: [] });
    });
    renderPage();
    fireEvent.click(await screen.findByLabelText(/Inaktive anzeigen/));
    await screen.findAllByText('Neu, Jane');
    resolveFirst({ data: [makeUser({ id: 'u1', last_name: 'Alt' })] });
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.queryByText('Alt, Jane')).not.toBeInTheDocument();
    expect(screen.getAllByText('Neu, Jane').length).toBeGreaterThan(0);
  });

  it('user-15: eigene Zeile bietet weder „Passwort setzen" noch „Deaktivieren" an', async () => {
    useAuthStore.setState({ user: { id: 'u1' } as never });
    getMock.mockImplementation((url: string) => Promise.resolve({
      data: String(url) === '/admin/users' ? [makeUser({ id: 'u1' }), makeUser({ id: 'u2', last_name: 'Zwei' })] : [],
    }));
    renderPage();
    await screen.findAllByText('Doe, Jane');
    // je Person Tabelle + Mobilkarte: nur die fremde Person behält die Knöpfe
    expect(screen.getAllByTitle('Passwort setzen')).toHaveLength(2);
    expect(screen.getAllByTitle('Deaktivieren')).toHaveLength(2);
    useAuthStore.setState({ user: null });
  });
});

describe('EXT-01 (Review-Nachzug): Reaktivieren eines Admin-Kontos fragt das eigene Passwort ab', () => {
  function mockInactive(role: 'admin' | 'employee') {
    getMock.mockImplementation((url: string) => Promise.resolve({
      data: String(url) === '/admin/users'
        ? [makeUser({ id: 'u9', last_name: 'Schulz', first_name: 'Petra', role, is_active: false })]
        : [],
    }));
  }

  it('Admin-Konto: Passwort-Dialog, Passwort geht als current_password an /reactivate', async () => {
    mockInactive('admin');
    renderPage();
    fireEvent.click(await screen.findByLabelText(/Inaktive anzeigen/));
    await screen.findAllByText('Schulz, Petra');
    fireEvent.click(screen.getAllByTitle('Reaktivieren')[0]);
    const dialog = await screen.findByRole('dialog', { name: 'Verwaltungskonto reaktivieren' });
    fireEvent.change(screen.getByLabelText('Ihr Passwort'), { target: { value: 'meinPasswort' } });
    fireEvent.submit(dialog);
    await waitFor(() => expect(postMock).toHaveBeenCalledWith(
      '/admin/users/u9/reactivate', { current_password: 'meinPasswort' },
    ));
  });

  it('Admin-Konto: Fehler des Servers lässt den Dialog offen', async () => {
    mockInactive('admin');
    postMock.mockRejectedValueOnce({ response: { status: 400, data: { detail: 'Passwort ist falsch' } } });
    renderPage();
    fireEvent.click(await screen.findByLabelText(/Inaktive anzeigen/));
    await screen.findAllByText('Schulz, Petra');
    fireEvent.click(screen.getAllByTitle('Reaktivieren')[0]);
    const dialog = await screen.findByRole('dialog', { name: 'Verwaltungskonto reaktivieren' });
    fireEvent.change(screen.getByLabelText('Ihr Passwort'), { target: { value: 'falsch' } });
    fireEvent.submit(dialog);
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    expect(await screen.findByText('Passwort ist falsch')).toBeInTheDocument();
    expect(screen.getByRole('dialog', { name: 'Verwaltungskonto reaktivieren' })).toBeInTheDocument();
  });

  it('Mitarbeitende: einfaches Bestätigen ohne Passwort', async () => {
    mockInactive('employee');
    renderPage();
    fireEvent.click(await screen.findByLabelText(/Inaktive anzeigen/));
    await screen.findAllByText('Schulz, Petra');
    fireEvent.click(screen.getAllByTitle('Reaktivieren')[0]);
    expect(screen.queryByRole('dialog', { name: 'Verwaltungskonto reaktivieren' })).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Ihr Passwort')).not.toBeInTheDocument();
    const confirmDialog = await screen.findByRole('alertdialog');
    fireEvent.click(within(confirmDialog).getByRole('button', { name: 'Reaktivieren' }));
    await waitFor(() => expect(postMock).toHaveBeenCalledWith('/admin/users/u9/reactivate'));
  });
});

describe('Bestehende „Gleichmäßig"-Verträge mit weniger als 5 Arbeitstagen', () => {
  const overviewRow = (warning: string | null) => ({
    user_id: 'u1', track_hours: true, vacation: { remaining_days: 10, budget_days: 24 },
    overtime: { overtime: 0 }, even_schedule_warning: warning,
  });
  const load = (warning: string | null) => getMock.mockImplementation((url: string) =>
    Promise.resolve({ data: String(url).includes('users-overview') ? [overviewRow(warning)] : [makeUser()] }));

  it('nennt die Person und kennzeichnet die Zeile', async () => {
    load('20 h auf 4 Arbeitstage');
    renderPage();
    expect(await screen.findByText('Tagessoll prüfen: Jane Doe')).toBeInTheDocument();
    expect(screen.getByTitle('20 h auf 4 Arbeitstage')).toHaveTextContent('Tagessoll prüfen');
    expect(screen.getByText('Jane Doe: 20 h auf 4 Arbeitstage')).toBeInTheDocument();
    expect(screen.getAllByText('Tagessoll prüfen')).toHaveLength(2); // Tabelle + mobile Karte
  });

  it('zeigt ohne betroffene Person nichts', async () => {
    load(null);
    renderPage();
    await screen.findAllByText(/Doe/);
    expect(screen.queryByText(/Tagessoll prüfen/)).toBeNull();
  });
});

describe('R2-D-01: Mindesturlaub-Hinweis mit „Urlaub ergänzen“', () => {
  const warning = {
    year: 2026, entered_days: 13.3, statutory_days: 20, missing_days: 6.7, supplement_days: 0,
    reason_code: 'full_exit', reason: 'Austritt nach dem 30.06.',
    text: 'Urlaub 2026: eingetragen 13,3 Tage, gesetzlicher Mindesturlaub 20 Tage – es fehlen 6,7 Tage.',
  };
  let warnings: (typeof warning)[] = [];
  beforeEach(() => {
    warnings = [warning];
    getMock.mockImplementation((url: string) => Promise.resolve({
      data: String(url).includes('users-overview')
        ? [{ user_id: 'u1', track_hours: true, vacation: { remaining_days: 13.3, budget_days: 13.3 },
          overtime: { overtime: 0 }, vacation_minimum_warnings: warnings }]
        : [makeUser()],
    }));
  });

  it('zeigt Hinweis + Kennzeichen; Ergänzen speichert erst nach Bestätigung, danach ist der Hinweis weg', async () => {
    putMock.mockImplementation(() => {
      warnings = [];
      return Promise.resolve({ data: { year: 2026, days: 6.7, warnings: [] } });
    });
    renderPage();
    const banner = await screen.findByTestId('vacation-minimum-banner');
    expect(within(banner).getByText(/es fehlen 6,7 Tage/)).toBeInTheDocument();
    expect(screen.getAllByText('Mindesturlaub')).toHaveLength(2); // Tabelle + mobile Karte
    fireEvent.click(within(banner).getByRole('button', { name: 'Urlaub ergänzen 2026: Jane Doe' }));
    const dialog = await screen.findByRole('dialog', { name: 'Urlaub ergänzen 2026: Jane Doe' });
    expect(putMock).not.toHaveBeenCalled();
    fireEvent.click(within(dialog).getByRole('button', { name: 'Urlaub ergänzen' }));
    await waitFor(() => expect(putMock).toHaveBeenCalledWith(
      '/admin/users/u1/vacation-supplements/2026', expect.objectContaining({ days: 6.7 })));
    await waitFor(() => expect(screen.queryByTestId('vacation-minimum-banner')).toBeNull());
    expect(screen.queryByText('Mindesturlaub')).toBeNull();
  });
});

// Audit R2-C-04 (WCAG 2.5.8): die Symbolknöpfe der Aktionsspalte waren 16×16 px.
// Jeder Knopf braucht ein Klickziel von mindestens 24×24 px (min-w-6 min-h-6).
describe('Audit R2-C-04: Klickziele der Benutzertabelle', () => {
  it.each([
    ['aktiv mit 2FA', { totp_enabled: true }],
    ['deaktiviert', { is_active: false, deactivated_at: '2020-01-01T00:00:00Z' }],
    ['anonymisiert', { is_active: false, username: 'deleted_abc', deactivated_at: '2020-01-01T00:00:00Z' }],
  ])('%s: alle Aktionsknöpfe mindestens 24×24', async (_label, overrides) => {
    getMock.mockImplementation((url: string) => {
      if (String(url) === '/admin/users') return Promise.resolve({ data: [makeUser(overrides as Partial<User>)] });
      return Promise.resolve({ data: [] });
    });
    renderPage();
    const cell = (await screen.findAllByText('Doe, Jane'))
      .map((el) => el.closest('tr'))
      .find((tr): tr is HTMLTableRowElement => !!tr)!
      .querySelector('td:last-child')!;
    const buttons = Array.from(cell.querySelectorAll('button'));
    expect(buttons.length).toBeGreaterThanOrEqual(5);
    for (const b of buttons) {
      expect(b.className.split(/\s+/), b.title).toEqual(expect.arrayContaining(['min-w-6', 'min-h-6']));
    }
  });
});
