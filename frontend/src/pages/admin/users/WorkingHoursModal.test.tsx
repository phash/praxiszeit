import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { ToastProvider } from '../../../contexts/ToastContext';
import WorkingHoursModal from './WorkingHoursModal';
import type { WorkingHoursChangePreview } from './workingHoursTypes';
import type { WeekBlocks } from '../../../types/workBlocks';
import { JARBSCHG_HINT, LEGACY_BOX_TITLE, LEGAL_HINT, suggestEntitlement, entitlementHint, stripReasonPrefix } from './workingHoursTexts';

// Same pattern as UserForm.test.tsx: mock the API client, expose the mocks so
// each test can configure GET (list vs. preview), POST and DELETE responses.
const getMock = vi.fn();
const postMock = vi.fn();
const deleteMock = vi.fn();
const deletePreviewMock = vi.fn();
// Spec 11.1: die Vorschau ist seit PR3 ein POST mit JSON-Body. Die Bestandstests
// prüfen weiterhin `getMock`-Aufrufe mit `params` — der Body wird dafür als
// `params` durchgereicht; `transport` hält fest, was WIRKLICH gesendet wurde.
const transport: { method: string; url: string; body?: unknown }[] = [];
vi.mock('../../../api/client', () => ({
  default: {
    get: (url: string, config?: unknown) => {
      transport.push({ method: 'get', url });
      return getMock(url, config);
    },
    post: (url: string, body?: unknown) => {
      transport.push({ method: 'post', url, body });
      if (String(url).includes('/delete-preview')) return deletePreviewMock(url, body);
      if (String(url).includes('/preview')) return getMock(url, { params: body });
      return postMock(url, body);
    },
    delete: (...a: unknown[]) => deleteMock(...a),
  },
}));

// #431: eine Verlaufszeile ist ein vollständiger Vertrags-Snapshot (Modus,
// Tageswerte, Arbeitstage, Wochenstunden) — die Defaults hier bilden den
// gleichmäßigen Normalfall ab, die Tests überschreiben gezielt.
type HistoryRow = {
  id: string;
  effective_from: string;
  weekly_hours: number;
  note?: string;
  use_daily_schedule?: boolean;
  hours_monday?: number | null;
  hours_tuesday?: number | null;
  hours_wednesday?: number | null;
  hours_thursday?: number | null;
  hours_friday?: number | null;
  work_days_per_week?: number | null;
  blocks?: WeekBlocks | null;
  vacation_days?: number;
  track_hours?: boolean;
  milog_working_time_account?: boolean;
  agreed_monthly_hours?: number | null;
  use_fixed_monthly_target?: boolean;
  is_baseline?: boolean;
};

function historyResponse(rows: Array<HistoryRow>) {
  return {
    data: rows.map((r) => ({
      user_id: 'u1',
      created_at: '2026-01-01T10:00:00Z',
      use_daily_schedule: false,
      hours_monday: null,
      hours_tuesday: null,
      hours_wednesday: null,
      hours_thursday: null,
      hours_friday: null,
      work_days_per_week: 5,
      ...r,
    })),
  };
}

type PreviewOverrides = Partial<WorkingHoursChangePreview>;

function previewResponse(overrides: PreviewOverrides = {}) {
  return {
    data: {
      is_retroactive: true,
      period_start: '2026-06-01',
      period_end: '2026-07-26',
      current_daily_target: 8,
      new_daily_target: 6,
      day_targets_current: [8, 8, 8, 8, 8],
      day_targets_new: [6, 6, 6, 6, 6],
      overtime_before: 12.5,
      overtime_after: 12.5,
      vacation_days_before: 10,
      vacation_days_after: 10,
      affected_absences: 2,
      blocked_reason: null,
      closed_years: [],
      closed_year_warning: null,
      ...overrides,
    },
  };
}

// Vorschau-Antwort konfigurieren, Verlauf bleibt leer — das Muster, das die
// meisten Tests hier brauchen.
function mockPreview(overrides: PreviewOverrides = {}) {
  getMock.mockImplementation((url: string) => {
    if (String(url).includes('/preview')) return Promise.resolve(previewResponse(overrides));
    return Promise.resolve(historyResponse([]));
  });
}

function renderModal(props: Record<string, unknown> = {}) {
  return render(
    <ToastProvider>
      <WorkingHoursModal
        userId="u1"
        userName="Jane Doe"
        currentWeeklyHours={40}
        onClose={() => {}}
        onChanged={() => {}}
        {...props}
      />
    </ToastProvider>,
  );
}

beforeEach(() => {
  // Only Date is mocked (for a deterministic "today" in the is-retroactive
  // check) — setTimeout/setInterval stay REAL, so the component's own
  // debounce timer and Testing Library's async queries (findBy/waitFor) keep
  // working without needing to fake-advance them.
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-07-26T12:00:00Z'));
  getMock.mockReset().mockImplementation((url: string) => {
    if (String(url).includes('/preview')) return Promise.resolve(previewResponse());
    return Promise.resolve(historyResponse([]));
  });
  postMock.mockReset().mockResolvedValue({ data: { id: 'c-new', adjusted_absences: 0, warning: null } });
  deleteMock.mockReset().mockResolvedValue({});
  transport.length = 0;
  deletePreviewMock.mockReset().mockResolvedValue(previewResponse({
    is_retroactive: false, affected_absences: 0, is_shortening: false, reset_body: null,
  }));
});

afterEach(() => {
  vi.useRealTimers();
});

// Real-time wait past the component's PREVIEW_DEBOUNCE_MS (400ms) — setTimeout
// is NOT mocked (only Date is, see beforeEach), so this is an actual pause.
async function flushDebounce(ms = 500) {
  await new Promise((resolve) => setTimeout(resolve, ms));
}

describe('Task 7: Stundenverlauf mit ab/bis + rückwirkende Vorschau', () => {
  it('Verlauf zeigt "ab … bis …", der jüngste Eintrag "bis heute"', async () => {
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) return Promise.resolve(previewResponse());
      return Promise.resolve(historyResponse([
        { id: 'c1', effective_from: '2026-01-01', weekly_hours: 30 },
        { id: 'c2', effective_from: '2026-03-01', weekly_hours: 40 },
      ]));
    });
    renderModal();
    await screen.findByText(/Ab 01\.01\.2026 bis 28\.02\.2026: 30,0 Std\/Woche/);
    expect(screen.getByText(/Ab 01\.03\.2026 bis heute: 40,0 Std\/Woche/)).toBeInTheDocument();
  });

  it('user-09: Klick auf den Hintergrund schließt den Dialog nicht (Eingaben bleiben)', async () => {
    const onClose = vi.fn();
    renderModal({ onClose });
    const backdrop = await screen.findByTestId('wh-backdrop');
    fireEvent.click(backdrop);
    expect(onClose).not.toHaveBeenCalled();
  });

  it('zukünftiges Datum OHNE betroffene Abwesenheiten zeigt keinen Hinweis', async () => {
    // Release-Review 1.17.0: hieß früher „zukünftiges Datum zeigt keinen
    // rückwirkenden Hinweis" und prüfte zusätzlich, dass für ein Datum ab heute
    // GAR KEINE Vorschau abgerufen wird. Genau das war der Fehler: auch ein
    // zukünftiges Wirkungsdatum schreibt bereits gebuchte Abwesenheiten um
    // (genehmigter Urlaub, Betriebsferien, geplante Fortbildung). Die Vorschau
    // läuft jetzt immer; ohne Befund bleibt der Dialog aber unverändert still.
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) {
        return Promise.resolve(previewResponse({
          is_retroactive: false,
          period_start: '2026-12-31',
          period_end: '2026-12-31',
          affected_absences: 0,
        }));
      }
      return Promise.resolve(historyResponse([]));
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-12-31' } });
    // #431: ohne echte Änderung am Snapshot gibt es nichts zu speichern — der
    // Button wäre dann schon deshalb gesperrt und die Aussage dieses Tests
    // („kein Hinweis, Speichern möglich") ginge verloren.
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Speichern/i })).not.toBeDisabled();
  });

  it('zukünftiges Datum MIT bereits gebuchten Abwesenheiten warnt und verlangt eine Bestätigung', async () => {
    // Der Regelfall des Dialogs („ab dem 1.9. arbeitet sie 20 Stunden") schrieb
    // bereits genehmigte Urlaubs-/Fortbildungstage still auf das neue Tagessoll
    // um — ohne dass der Dialog das je angekündigt hätte.
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) {
        return Promise.resolve(previewResponse({
          is_retroactive: false,
          period_start: '2026-09-01',
          period_end: '2026-09-18',
          affected_absences: 3,
        }));
      }
      return Promise.resolve(historyResponse([]));
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-09-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();

    expect(await screen.findByText(/3 Abwesenheit\(en\) betroffen/)).toBeInTheDocument();
    expect(screen.getByText(/01\.09\.2026.*18\.09\.2026/)).toBeInTheDocument();
    // Kein „Rückwirkende Änderung" — das Datum liegt in der Zukunft.
    expect(screen.queryByText(/Rückwirkende Änderung/)).not.toBeInTheDocument();

    const submit = screen.getByRole('button', { name: /Speichern/i });
    expect(submit).toBeDisabled();
    fireEvent.click(screen.getByRole('checkbox', { name: /Auswirkungen geprüft/ }));
    expect(submit).not.toBeDisabled();
  });

  it('rückwirkendes Datum löst die Vorschau aus und zeigt Zeitraum, Tagessoll und Anzahl', async () => {
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-06-01' } });
    await flushDebounce();

    await waitFor(() => {
      const call = getMock.mock.calls.find((c) => String(c[0]).includes('/preview'));
      expect(call).toBeTruthy();
      expect(call![1]?.params).toMatchObject({ effective_from: '2026-06-01', weekly_hours: 40 });
    });

    expect(await screen.findByText(/01\.06\.2026.*26\.07\.2026/)).toBeInTheDocument();
    // #431: statt eines Skalars („8.0h → 6.0h") das Tagessoll je Wochentag —
    // ein Wert bildet einen individuellen Tagesplan nicht ab.
    expect(screen.getByText(/Mo 8:00 h → 6:00 h/)).toBeInTheDocument();
    expect(screen.getByText(/2 Abwesenheit\(en\) betroffen/)).toBeInTheDocument();
  });

  it('zeigt den Hinweis auf ein abgeschlossenes Jahr, wenn die Vorschau ihn liefert', async () => {
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) {
        return Promise.resolve(previewResponse({
          closed_years: [2025],
          closed_year_warning: 'Das Jahr 2025 ist bereits abgeschlossen — der Carryover 2026 könnte veraltet sein.',
        }));
      }
      return Promise.resolve(historyResponse([]));
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2025-12-01' } });
    await flushDebounce();
    expect(await screen.findByText(/2025 ist bereits abgeschlossen/)).toBeInTheDocument();
  });

  it('Speichern ist erst nach ausdrücklicher Bestätigung der rückwirkenden Vorschau möglich', async () => {
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-06-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();
    await screen.findByText(/Abwesenheit\(en\) betroffen/);

    const submit = screen.getByRole('button', { name: /Speichern/i });
    expect(submit).toBeDisabled();

    fireEvent.click(screen.getByRole('checkbox', { name: /Auswirkungen geprüft/ }));
    expect(submit).not.toBeDisabled();

    // Changing the date again must revoke the earlier confirmation.
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-06-02' } });
    expect(submit).toBeDisabled();
  });

  it('blocked_reason sperrt den Speichern-Button und zeigt den Grund', async () => {
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) {
        return Promise.resolve(previewResponse({
          blocked_reason: 'Für Mitarbeitende mit individuellem Tagesplan wird die Stunden-Historie nicht unterstützt.',
        }));
      }
      return Promise.resolve(historyResponse([]));
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-06-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();
    await screen.findByText(/individuellem Tagesplan/);

    expect(screen.getByRole('button', { name: /Speichern/i })).toBeDisabled();
    // No confirmation checkbox is offered for a blocked change — there is
    // nothing to confirm your way past.
    expect(screen.queryByRole('checkbox', { name: /Auswirkungen geprüft/ })).not.toBeInTheDocument();
  });

  it('blocked_reason greift auch bei einem Datum in der ZUKUNFT', async () => {
    // Regression (Release-Review 1.17.0, Nachtrag): `blockedReason` war auf
    // `isRetroactive` gegattert — ein Rest aus der Zeit, als die Vorschau nur
    // für rückwirkende Daten geladen wurde. Der POST weist aber unabhängig vom
    // Datum mit 400 ab (individueller Tagesplan, bereits belegtes
    // Wirkungsdatum). Ohne den Fix zeigte der Dialog bei einem Zukunftsdatum
    // weder den Grund noch sperrte er — der Admin lief sehenden Auges in den
    // Fehler, den `blocked_reason` gerade verhindern soll.
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) {
        return Promise.resolve(previewResponse({
          is_retroactive: false,
          affected_absences: 0,
          blocked_reason: 'Für dieses Datum existiert bereits eine Änderung.',
        }));
      }
      return Promise.resolve(historyResponse([]));
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-09-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();

    await screen.findByText(/existiert bereits eine Änderung/);
    expect(screen.getByRole('button', { name: /Speichern/i })).toBeDisabled();
    expect(screen.queryByRole('checkbox', { name: /Auswirkungen geprüft/ })).not.toBeInTheDocument();
  });

  it('Fund A: die Kasten-Überschrift nennt bei blocked_reason weder "Rückwirkende Änderung" noch "Betrifft bereits gebuchte Abwesenheiten"', async () => {
    // Abschluss-Review #431, Fund A: die Überschrift wurde bisher allein über
    // `isRetroactive`/`affectsBookedAbsences` gewählt — beide sind hier FALSE
    // (Zukunftsdatum, `affected_absences` vom Backend im blockierten Fall
    // garantiert 0), der Kasten erscheint aber ausschließlich wegen
    // `blocked_reason`. Ohne den Fix fiel die Überschrift auf "Ändert
    // Überstunden oder Urlaubsverbrauch" — falsch, weil nichts gespeichert
    // wird (der POST würde ohnehin 400 zurückgeben).
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) {
        return Promise.resolve(previewResponse({
          is_retroactive: false,
          affected_absences: 0,
          overtime_before: 12.5, overtime_after: 12.5,
          vacation_days_before: 10, vacation_days_after: 10,
          blocked_reason: 'Für dieses Datum existiert bereits eine Änderung.',
        }));
      }
      return Promise.resolve(historyResponse([]));
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-09-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();

    const box = await screen.findByRole('status');
    expect(within(box).getByText(/Änderung nicht möglich/)).toBeInTheDocument();
    expect(within(box).queryByText(/Rückwirkende Änderung/)).not.toBeInTheDocument();
    expect(within(box).queryByText(/Betrifft bereits gebuchte Abwesenheiten/)).not.toBeInTheDocument();
    expect(within(box).queryByText(/Ändert Überstunden oder Urlaubsverbrauch/)).not.toBeInTheDocument();
    expect(within(box).getByText(/existiert bereits eine Änderung/)).toBeInTheDocument();
  });

  it('Fund A: blocked_reason gewinnt die Überschrift auch dann, wenn das Datum zusätzlich rückwirkend ist', async () => {
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) {
        return Promise.resolve(previewResponse({
          is_retroactive: true,
          affected_absences: 0,
          overtime_before: 12.5, overtime_after: 12.5,
          vacation_days_before: 10, vacation_days_after: 10,
          blocked_reason: 'Für dieses Datum existiert bereits eine Änderung.',
        }));
      }
      return Promise.resolve(historyResponse([]));
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-06-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();

    const box = await screen.findByRole('status');
    expect(within(box).getByText(/Änderung nicht möglich/)).toBeInTheDocument();
    expect(within(box).queryByText(/Rückwirkende Änderung/)).not.toBeInTheDocument();
  });

  it('meldet adjusted_absences und warning nach dem Speichern per Toast', async () => {
    postMock.mockResolvedValue({
      data: { id: 'c-x', adjusted_absences: 3, warning: 'Das Jahr 2026 ist bereits abgeschlossen.' },
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-06-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();
    await screen.findByText(/Abwesenheit\(en\) betroffen/);
    fireEvent.click(screen.getByRole('checkbox', { name: /Auswirkungen geprüft/ }));

    fireEvent.click(screen.getByRole('button', { name: /Speichern/i }));

    await waitFor(() => expect(postMock).toHaveBeenCalled());
    expect(await screen.findByText(/Gespeichert\. 3 Abwesenheiten angepasst\./)).toBeInTheDocument();
    expect(await screen.findByText(/Das Jahr 2026 ist bereits abgeschlossen\./)).toBeInTheDocument();
  });
});

describe('M1: "heute" ist das LOKALE Datum, nicht das UTC-Datum', () => {
  // Zwischen 00:00 und 02:00 Berliner Zeit lag das UTC-Datum einen Tag zurück:
  // der Dialog hielt das gestrige Datum für "heute" → keine Vorschau, keine
  // Bestätigungspflicht, während das Backend (today_local()) es als
  // rückwirkend behandelte und retargetete.
  //
  // `process.env.TZ` lässt sich im vitest-Worker-Thread nicht mehr umstellen
  // (die V8-Zeitzone steht dort fest), deshalb wird die lokale Sicht direkt
  // über die Date-Getter simuliert: Systemzeit 26.07. 22:30 UTC, lokal
  // 27.07. — genau die Konstellation, in der die beiden Datumsformen
  // auseinanderfallen.
  const AROUND_MIDNIGHT_BERLIN = new Date('2026-07-26T22:30:00Z');

  function mockLocalDate(y: number, m: number, d: number) {
    vi.spyOn(Date.prototype, 'getFullYear').mockReturnValue(y);
    vi.spyOn(Date.prototype, 'getMonth').mockReturnValue(m - 1);
    vi.spyOn(Date.prototype, 'getDate').mockReturnValue(d);
  }

  beforeEach(() => {
    vi.setSystemTime(AROUND_MIDNIGHT_BERLIN);
    mockLocalDate(2026, 7, 27);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('setzt das Vorgabe-Datum auf den lokalen Tag', async () => {
    expect(new Date().toISOString().split('T')[0]).toBe('2026-07-26'); // UTC-Sicht
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    expect((screen.getByLabelText('Gültig ab') as HTMLInputElement).value).toBe('2026-07-27');
  });

  it('behandelt den lokalen Vortag als rückwirkend (Bestätigung wird erzwungen)', async () => {
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    // 26.07. ist lokal GESTERN — vorher hielt der Dialog es für "heute" und
    // liess ohne Vorschau und ohne Bestätigung speichern.
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-07-26' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();
    await screen.findByText(/Abwesenheit\(en\) betroffen/);
    expect(screen.getByRole('button', { name: /Speichern/i })).toBeDisabled();
  });
});

describe('Fund 1 (Release-Review 1.17.0): Sequenz-Guard gegen veraltete Vorschau-Antworten', () => {
  // Vorher fehlte jeder Cancel-Mechanismus (weder `cancelled`-Flag noch
  // AbortController) — eine spät eintreffende Antwort auf ein DATUM, das der
  // Admin längst verlassen hat, überschrieb unbedingt `preview`. Das ist genau
  // die Vorschau, unter der die Pflicht-Bestätigungs-Checkbox für eine
  // rückwirkende Änderung hängt.
  it('verwirft eine verspätete Antwort auf ein bereits verlassenes Datum, statt sie anzuzeigen', async () => {
    let resolveStale: (value: unknown) => void = () => {};
    const stale = new Promise((resolve) => {
      resolveStale = resolve;
    });
    let previewCallCount = 0;
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) {
        previewCallCount += 1;
        // Request A (older date, issued first) hangs until resolved manually.
        if (previewCallCount === 1) return stale;
        // Request B (the date the admin actually settles on) resolves fast.
        return Promise.resolve(previewResponse({ affected_absences: 9 }));
      }
      return Promise.resolve(historyResponse([]));
    });

    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');

    // Admin picks an older retroactive date first — request A goes out …
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2025-06-01' } });
    await flushDebounce();

    // … but before it resolves, the admin moves to a DIFFERENT retroactive
    // date. Request B fires and resolves immediately.
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-06-01' } });
    await flushDebounce();
    await screen.findByText(/9 Abwesenheit\(en\) betroffen/);

    // A finally resolves LATE, for a period/Tagessoll that belongs to the
    // date the admin left minutes ago. It must be discarded, not displayed.
    resolveStale(previewResponse({ affected_absences: 2 }));
    await flushDebounce(50);

    expect(screen.getByText(/9 Abwesenheit\(en\) betroffen/)).toBeInTheDocument();
    expect(screen.queryByText(/2 Abwesenheit\(en\) betroffen/)).not.toBeInTheDocument();
  });
});

describe('Fund 3 (Release-Review 1.17.0): Kopfzeile + Formular ziehen nach dem Speichern nach', () => {
  // `currentWeeklyHours` ist ein Snapshot von VOR dem Öffnen des Dialogs und
  // wird vom Elternteil nicht nachgezogen (der Dialog bleibt nach dem
  // Speichern offen) — die Kopfzeile und das Eingabefeld müssen daher aus dem
  // frisch geladenen Verlauf abgeleitet werden, nicht aus der Prop.
  it('zeigt nach dem Speichern das NEUE Wochenstunden im Kopf und im Eingabefeld, nicht die stale Prop', async () => {
    let historyRows: Array<{ id: string; effective_from: string; weekly_hours: number }> = [];
    // Ab heute ohne Befund — kein Haken nötig, der Test bleibt beim Nachziehen
    // nach dem Speichern.
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) {
        return Promise.resolve(previewResponse({ is_retroactive: false, affected_absences: 0 }));
      }
      return Promise.resolve(historyResponse(historyRows));
    });
    postMock.mockImplementation(async () => {
      // Simulates the backend having created the row the GET below now returns.
      historyRows = [{ id: 'c-new', effective_from: '2026-07-26', weekly_hours: 20 }];
      return { data: { id: 'c-new', adjusted_absences: 0, warning: null } };
    });

    renderModal({ currentWeeklyHours: 40 });
    await screen.findByText('Keine Änderungen vorhanden');
    expect(screen.getByText(/Aktuell: 40,0 Std\/Woche/)).toBeInTheDocument();

    // Today's date (not retroactive) and a preview without findings — no
    // confirmation needed, keeps this test focused on the post-save refresh.
    // Review Task 18b: Speichern wartet auf die Vorschau zur neuen Eingabe.
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();
    fireEvent.click(screen.getByRole('button', { name: /Speichern/i }));

    await waitFor(() => expect(postMock).toHaveBeenCalled());
    await screen.findByText(/Gespeichert/);

    // Header must reflect the NEW value — not the stale `currentWeeklyHours` prop.
    await waitFor(() => expect(screen.getByText(/Aktuell: 20,0 Std\/Woche/)).toBeInTheDocument());
    // The input must also be prefilled with the new value, not reset to 40.
    expect((screen.getByLabelText('Wochenstunden') as HTMLInputElement).value).toBe('20');
  });
});

describe('Fund 4 (Release-Review 1.17.0): Vorschau-Fehler wird sichtbar gemacht', () => {
  // Vorher: `.catch(() => setPreview(null))` ohne jede Rückmeldung → ein
  // sichtbar leerer amber Kasten neben einem gesperrten „Speichern"-Button.
  it('zeigt eine Fehlermeldung statt eines leeren Kastens und erlaubt erneutes Prüfen', async () => {
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) {
        return Promise.reject({ response: { data: { detail: 'Netzwerkfehler' } } });
      }
      return Promise.resolve(historyResponse([]));
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-06-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();

    expect(await screen.findByText('Netzwerkfehler')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Speichern/i })).toBeDisabled();
    // No silently empty box — an explicit retry affordance is offered instead.
    const retry = screen.getByRole('button', { name: /Erneut prüfen/i });

    // The retry succeeds without the admin having to touch date/hours again.
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) return Promise.resolve(previewResponse());
      return Promise.resolve(historyResponse([]));
    });
    fireEvent.click(retry);
    await flushDebounce();

    await screen.findByText(/Abwesenheit\(en\) betroffen/);
    expect(screen.queryByText('Netzwerkfehler')).not.toBeInTheDocument();
  });
});

describe('#431: Modus-Umschalter, Tagesplan und erweiterte Vorschau', () => {
  it('zeigt fünf Tagesfelder, wenn der Tagesplan-Modus gewählt ist', async () => {
    renderModal({ currentUseDailySchedule: true });
    expect(await screen.findByLabelText('Montag')).toBeInTheDocument();
    expect(screen.getByLabelText('Freitag')).toBeInTheDocument();
    // Im Tagesplan-Modus gibt es kein eigenes Wochenstunden-Feld: der Wert ist
    // die Summe der Tageswerte und wird serverseitig gesetzt.
    expect(screen.queryByLabelText('Wochenstunden')).not.toBeInTheDocument();
  });

  it('Fund C: erlaubt Viertelstunden (step 0,25) bei den Tagesfeldern UND dem Wochenstunden-Feld', async () => {
    // Abschluss-Review #431: dieser Dialog ist seit diesem Branch der EINZIGE
    // Weg, die Tagesstunden eines bestehenden Mitarbeiters zu ändern.
    // step="0.5" ließ die native HTML-Validierung 8,25 als Schrittfehler
    // abweisen — das Anlege-Formular (`f-hours-*`) erlaubt 0,25 längst,
    // Numeric(4,2) trägt es, und Handbuch/In-App-Hilfe versprechen es.
    renderModal({ currentUseDailySchedule: true });
    expect(await screen.findByLabelText('Montag')).toHaveAttribute('step', '0.25');
    expect(screen.getByLabelText('Freitag')).toHaveAttribute('step', '0.25');

    fireEvent.click(screen.getByRole('radio', { name: /Gleichmäßig/ }));
    expect(screen.getByLabelText('Wochenstunden')).toHaveAttribute('step', '0.25');
  });

  it('berechnet die Wochenstunden als Summe der Tageswerte', async () => {
    renderModal({ currentUseDailySchedule: true });
    fireEvent.change(await screen.findByLabelText('Montag'), { target: { value: '8' } });
    fireEvent.change(screen.getByLabelText('Mittwoch'), { target: { value: '4' } });
    expect(screen.getByText(/12,0 h\/Woche/)).toBeInTheDocument();
    // Die Arbeitstage ergeben sich aus den Tagen MIT Stunden.
    expect(screen.getByText(/2 Arbeitstage/)).toBeInTheDocument();
  });

  it('wechselt über die Modus-Auswahl von gleichmäßig auf Tagesplan', async () => {
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    expect(screen.getByLabelText('Wochenstunden')).toBeInTheDocument();
    expect(screen.queryByLabelText('Montag')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('radio', { name: /Nach Tagen/ }));

    expect(screen.queryByLabelText('Wochenstunden')).not.toBeInTheDocument();
    expect(screen.getByLabelText('Montag')).toBeInTheDocument();
  });

  it('schickt den Tagesplan an den Endpoint', async () => {
    mockPreview({ affected_absences: 0 });
    renderModal({ currentUseDailySchedule: true });
    fireEvent.change(await screen.findByLabelText('Montag'), { target: { value: '8' } });
    await flushDebounce(); // Review Task 18b: Speichern wartet auf die Vorschau
    fireEvent.click(screen.getByRole('button', { name: /Speichern/ }));
    await waitFor(() => {
      const call = postMock.mock.calls.at(-1);
      expect(call![1]).toMatchObject({ use_daily_schedule: true, hours_monday: 8 });
      // Die Wochensumme setzt der Server (check_mode) — ein eigener Wert des
      // Clients könnte ihr widersprechen.
      expect(call![1]).not.toHaveProperty('weekly_hours');
    });
  });

  it('schickt im gleichmäßigen Modus keine Tageswerte', async () => {
    // Das Backend lehnt Tageswerte im gleichmäßigen Modus mit 400 ab
    // ("Tagesstunden gehören zum Tagesplan-Modus") — inerte Reste im Payload
    // wären also kein Schönheitsfehler, sondern ein harter Fehler.
    mockPreview({ affected_absences: 0 });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce(); // Review Task 18b: Speichern wartet auf die Vorschau
    fireEvent.click(screen.getByRole('button', { name: /Speichern/ }));
    await waitFor(() => {
      const call = postMock.mock.calls.at(-1);
      expect(call![1]).toMatchObject({ use_daily_schedule: false, weekly_hours: 20 });
      for (const f of ['hours_monday', 'hours_tuesday', 'hours_wednesday', 'hours_thursday', 'hours_friday']) {
        expect(call![1]).not.toHaveProperty(f);
      }
    });
  });

  it('schickt den Tagesplan auch an die Vorschau', async () => {
    mockPreview({ affected_absences: 0 });
    renderModal({ currentUseDailySchedule: true });
    fireEvent.change(await screen.findByLabelText('Montag'), { target: { value: '8' } });
    fireEvent.change(screen.getByLabelText('Dienstag'), { target: { value: '5' } });
    await flushDebounce();

    await waitFor(() => {
      const call = getMock.mock.calls.filter((c) => String(c[0]).includes('/preview')).at(-1);
      expect(call![1]?.params).toMatchObject({
        use_daily_schedule: true,
        hours_monday: 8,
        hours_tuesday: 5,
        work_days_per_week: 2,
      });
      expect(call![1]?.params).not.toHaveProperty('weekly_hours');
    });
  });

  it('zeigt Saldo und Urlaub vorher/nachher aus der Vorschau', async () => {
    mockPreview({
      overtime_before: 89, overtime_after: 41.5,
      vacation_days_before: 18, vacation_days_after: 18,
      day_targets_current: [8, 5, 4, 0, 0], day_targets_new: [6, 5, 4, 0, 0],
      affected_absences: 12, is_retroactive: true,
    });
    renderModal({ currentUseDailySchedule: true });
    expect(await screen.findByText(/Überstunden/)).toBeInTheDocument();
    expect(screen.getByText(/−47:30/)).toBeInTheDocument();
    // Tagessoll je Wochentag statt eines Skalars; Tage ohne Soll auf beiden
    // Seiten bleiben weg.
    expect(screen.getByText(/Mo 8:00 h → 6:00 h/)).toBeInTheDocument();
    expect(screen.getByText(/Di 5:00 h → 5:00 h/)).toBeInTheDocument();
    expect(screen.queryByText(/Do /)).not.toBeInTheDocument();
  });

  it('nennt beim Urlaub das Jahr des Wirkungszeitraums', async () => {
    // Die Urlaubszahlen der Vorschau beziehen sich auf das Jahr von
    // period_start — ohne Jahreszahl liest der Admin sie als "dieses Jahr".
    mockPreview({ period_start: '2025-11-01', period_end: '2025-12-31', vacation_days_before: 18, vacation_days_after: 19 });
    renderModal();
    expect(await screen.findByText(/Urlaub verbraucht 2025/)).toBeInTheDocument();
  });

  it('erklärt einen unveränderten Saldo bei einem Wirkungsdatum in der Zukunft', async () => {
    // "Saldo 12,5 → 12,5" heißt NICHT "keine Auswirkung": der Saldo-Stichtag
    // (#313) liegt vor dem Wirkungsfenster. Ohne diesen Satz liest der Admin
    // die gleiche Zahl als Entwarnung — obwohl 3 Abwesenheiten umgeschrieben
    // werden.
    mockPreview({
      is_retroactive: false, period_start: '2026-09-01', period_end: '2026-09-30',
      overtime_before: 12.5, overtime_after: 12.5,
      vacation_days_before: 10, vacation_days_after: 10,
      affected_absences: 3,
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-09-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();

    expect(await screen.findByText(/wirkt erst ab dem 01\.09\.2026/)).toBeInTheDocument();
  });

  it('sperrt Speichern, solange der eingegebene Stand dem gültigen entspricht', async () => {
    mockPreview({ is_retroactive: false, affected_absences: 0 });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    const submit = screen.getByRole('button', { name: /Speichern/i });
    expect(submit).toBeDisabled();
    // Ein gesperrter Button ohne Begründung ist genau der Fund-4-Fehler.
    expect(screen.getByText(/Noch nichts zu speichern/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    expect(screen.queryByText(/Noch nichts zu speichern/)).not.toBeInTheDocument();
    // Review Task 18b: frei erst, wenn die Vorschau zur neuen Eingabe da ist.
    await flushDebounce();
    await waitFor(() => expect(submit).not.toBeDisabled());
  });

  it('vergleicht gegen den Stand AM Wirkungsdatum, nicht gegen den von heute', async () => {
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) return Promise.resolve(previewResponse());
      return Promise.resolve(historyResponse([
        { id: 'c1', effective_from: '2026-01-01', weekly_hours: 40 },
        { id: 'c2', effective_from: '2026-06-01', weekly_hours: 20 },
      ]));
    });
    renderModal({ currentWeeklyHours: 20 });
    await screen.findByText(/Ab 01\.01\.2026/);
    // Heute gelten 20 h — für den 01.03.2026 galten aber 40 h. Eine Zeile
    // "ab 01.03.: 20 h" ist dort also sehr wohl eine Änderung.
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-03-01' } });
    expect(screen.queryByText(/Noch nichts zu speichern/)).not.toBeInTheDocument();

    // Zurück auf heute: derselbe Wert ist dort nichts Neues.
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-07-26' } });
    expect(screen.getByText(/Noch nichts zu speichern/)).toBeInTheDocument();
  });

  it('Verlauf und Kopfzeile zeigen den Tagesplan der Zeile', async () => {
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) return Promise.resolve(previewResponse());
      return Promise.resolve(historyResponse([
        {
          id: 'c1', effective_from: '2026-03-01', weekly_hours: 17,
          use_daily_schedule: true, hours_monday: 8, hours_tuesday: 5, hours_wednesday: 4,
          work_days_per_week: 3,
        },
      ]));
    });
    renderModal({
      currentWeeklyHours: 17, currentUseDailySchedule: true,
      currentDayHours: [8, 5, 4, null, null], currentWorkDays: 3,
    });
    expect(
      await screen.findByText(/Ab 01\.03\.2026 bis heute: Mo 8,0 \/ Di 5,0 \/ Mi 4,0 = 17,0 Std\/Woche/),
    ).toBeInTheDocument();
    expect(screen.getByText(/Aktuell: Mo 8,0 \/ Di 5,0 \/ Mi 4,0 = 17,0 Std\/Woche/)).toBeInTheDocument();
  });

  it('löst trotz fünf zusätzlicher Felder nur EINE Vorschau je Eingabepause aus', async () => {
    // Der Dialog hängt jetzt an acht Formularwerten. Ohne den (bestehenden)
    // Debounce plus Cleanup liefe pro Tastendruck ein eigener Request — und
    // die späteste Antwort gewänne, nicht die neueste Eingabe.
    renderModal({ currentUseDailySchedule: true });
    await screen.findByLabelText('Montag');
    await flushDebounce();
    const previewCalls = () => getMock.mock.calls.filter((c) => String(c[0]).includes('/preview')).length;
    const afterMount = previewCalls();
    expect(afterMount).toBe(1);

    fireEvent.change(screen.getByLabelText('Montag'), { target: { value: '8' } });
    fireEvent.change(screen.getByLabelText('Dienstag'), { target: { value: '5' } });
    fireEvent.change(screen.getByLabelText('Mittwoch'), { target: { value: '4' } });
    await flushDebounce();
    expect(previewCalls()).toBe(afterMount + 1);

    // Die Notiz geht die Vorschau nichts an.
    fireEvent.change(screen.getByLabelText('Notiz (optional)'), { target: { value: 'Teilzeit' } });
    await flushDebounce();
    expect(previewCalls()).toBe(afterMount + 1);
  });
});

describe('Abschluss-Review #431, Fund 2: Vorschau erscheint auch bei reiner Saldo-/Urlaubswirkung', () => {
  // Der Kasten hing an „rückwirkend ODER Abwesenheits-Stunden werden
  // umgeschrieben ODER blockiert". Eine ZUKUNFTSdatierte Änderung, die einen
  // Wochentag wegfallen lässt, ändert aber den Urlaubsverbrauch, ohne eine
  // einzige Abwesenheits-Stunde umzuschreiben: `retarget_absence_hours`
  // überspringt Tage, deren neues Tagessoll 0 ist. `affected_absences = 0`,
  // `is_retroactive = false` → der ganze Kasten blieb aus, obwohl
  // `vacation_days_after` um 1 niedriger war. Handbuch und In-App-Hilfe fordern
  // ausdrücklich auf, genau diese Zeile zu prüfen.

  it('zeigt den Kasten, wenn nur die Urlaubstage sich ändern (Mittwoch fällt weg)', async () => {
    mockPreview({
      is_retroactive: false,
      period_start: '2026-09-01',
      period_end: '2026-09-30',
      overtime_before: 12.5, overtime_after: 12.5,
      vacation_days_before: 12, vacation_days_after: 11,
      affected_absences: 0,
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-09-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '24' } });
    await flushDebounce();

    const box = await screen.findByRole('status');
    expect(within(box).getByText(/Urlaub verbraucht 2026/)).toBeInTheDocument();
    expect(within(box).getByText('12 Tage')).toBeInTheDocument();
    expect(within(box).getByText('11 Tage')).toBeInTheDocument();
    // Nicht als „betrifft gebuchte Abwesenheiten" überschreiben — es sind null.
    expect(within(box).queryByText(/Betrifft bereits gebuchte Abwesenheiten/)).not.toBeInTheDocument();
    expect(within(box).queryByText(/Rückwirkende Änderung/)).not.toBeInTheDocument();
  });

  // Review Focus 3: eine reine Anspruchsänderung (Saldo und verbrauchter Urlaub gleich) zeigt die Box.
  it('shows the impact box for a pure entitlement change', async () => {
    mockPreview({
      is_retroactive: false,
      period_start: '2026-09-01',
      period_end: '2026-09-30',
      overtime_before: 12.5, overtime_after: 12.5,
      vacation_days_before: 12, vacation_days_after: 12,
      affected_absences: 0,
      vacation_entitlement: [{ year: 2026, before: 24, after: 25 }, { year: 2027, before: 24, after: 25 }],
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-09-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '24' } });
    await flushDebounce();
    await screen.findByRole('status');
    expect(screen.getByRole('row', { name: /Urlaubsanspruch 2026/ })).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: /Auswirkungen geprüft/ })).toBeInTheDocument();
  });

  it('verlangt für diese Auswirkung dieselbe ausdrückliche Bestätigung', async () => {
    mockPreview({
      is_retroactive: false,
      period_start: '2026-09-01',
      period_end: '2026-09-30',
      overtime_before: 12.5, overtime_after: 12.5,
      vacation_days_before: 12, vacation_days_after: 11,
      affected_absences: 0,
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-09-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '24' } });
    await flushDebounce();
    await screen.findByRole('status');

    const submit = screen.getByRole('button', { name: /Speichern/i });
    expect(submit).toBeDisabled();
    fireEvent.click(screen.getByRole('checkbox', { name: /Auswirkungen geprüft/ }));
    expect(submit).not.toBeDisabled();
  });

  it('zeigt den Kasten auch, wenn nur der Überstundensaldo sich ändert', async () => {
    mockPreview({
      is_retroactive: false,
      period_start: '2026-09-01',
      period_end: '2026-09-30',
      overtime_before: 12.5, overtime_after: 8.5,
      vacation_days_before: 12, vacation_days_after: 12,
      affected_absences: 0,
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-09-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '24' } });
    await flushDebounce();

    const box = await screen.findByRole('status');
    expect(within(box).getByText('−4:00 h')).toBeInTheDocument();
  });

  it('bleibt still, wenn sich Saldo und Urlaub nicht unterscheiden', async () => {
    // Die Gegenprobe: bei unverändertem Snapshot steigt die Vorschau
    // serverseitig VOR der Simulation aus und liefert „nachher == vorher".
    // Dieser Fall darf nicht plötzlich einen Warnkasten erzeugen.
    mockPreview({
      is_retroactive: false,
      period_start: '2026-09-01',
      period_end: '2026-09-30',
      overtime_before: 12.5, overtime_after: 12.5,
      vacation_days_before: 12, vacation_days_after: 12,
      affected_absences: 0,
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-09-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '24' } });
    await flushDebounce();

    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Speichern/i })).not.toBeDisabled();
  });

  it('bleibt still bei Rundungsrauschen unterhalb der angezeigten Genauigkeit', async () => {
    // Kein exakter Float-Vergleich: 12,500000000000002 h ist derselbe Saldo.
    mockPreview({
      is_retroactive: false,
      period_start: '2026-09-01',
      period_end: '2026-09-30',
      overtime_before: 12.5, overtime_after: 12.500000000000002,
      vacation_days_before: 12, vacation_days_after: 11.999999999999998,
      affected_absences: 0,
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-09-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '24' } });
    await flushDebounce();

    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });
});

const day = (blocks: [string, string][], pause: number | null = 0) => ({
  blocks: blocks.map(([start, end]) => ({ start, end })), pause_minutes: pause,
});
const NONE = { blocks: [], pause_minutes: 0 };
// Spec 12.1: Anna Beispiel — Mo 08–12 + 15–18, Di 08–12, Do 08–12.
const ANNA_BLOCKS: WeekBlocks = [day([['08:00', '12:00'], ['15:00', '18:00']]), day([['08:00', '12:00']]), NONE,
  day([['08:00', '12:00']]), NONE];
const ANNA_ROW = {
  id: 'c-anna', effective_from: '2026-03-01', weekly_hours: 15, use_daily_schedule: true,
  hours_monday: 7, hours_tuesday: 4, hours_wednesday: 0, hours_thursday: 4, hours_friday: 0,
  work_days_per_week: 3, blocks: ANNA_BLOCKS,
};
const ANNA_PROPS = {
  currentWeeklyHours: 15, currentUseDailySchedule: true, currentDayHours: [7, 4, 0, 4, 0],
  currentWorkDays: 3, currentBlocks: ANNA_BLOCKS,
};
// Spec 4.4: Altzeile aus Migration 073 — Pausen NULL, Altwerte unverändert.
const LEGACY_DAY = (blocks: [string, string][]) => day(blocks, null);
const LEGACY_BLOCKS: WeekBlocks = [LEGACY_DAY([['07:37', '16:30']]), LEGACY_DAY([]), LEGACY_DAY([]), LEGACY_DAY([]),
  LEGACY_DAY([['07:30', '23:59']])];
const LEGACY_ROW = { id: 'c-legacy', effective_from: '2026-01-01', weekly_hours: 40, blocks: LEGACY_BLOCKS };

function mockHistory(rows: Array<HistoryRow>, overrides: PreviewOverrides = {}) {
  getMock.mockImplementation((url: string) => {
    if (String(url).includes('/preview')) return Promise.resolve(previewResponse(overrides));
    return Promise.resolve(historyResponse(rows));
  });
}
const QUIET: PreviewOverrides = { is_retroactive: false, affected_absences: 0, period_start: '2026-07-26', period_end: '2026-07-26' };
const previewPosts = () => transport.filter((t) => t.method === 'post' && t.url.endsWith('/working-hours-changes/preview'));

describe('Spec 2026-10-08 (PR3): Block-Modus und POST-Vorschau', () => {
  it('öffnet mit heute gültigen Blöcken im Block-Modus und meldet „nichts zu speichern"', async () => {
    mockHistory([ANNA_ROW], QUIET);
    renderModal(ANNA_PROPS);
    await screen.findByText(/Ab 01\.03\.2026 bis heute/);
    expect(screen.getByRole('heading', { name: 'Arbeitszeit & Wochenstunden' })).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: 'Nach Arbeitsblöcken' })).toBeChecked();
    expect(screen.getByLabelText('Mo Block 2 bis')).toHaveValue('18:00');
    expect(screen.getByText(/Noch nichts zu speichern/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Speichern/ })).toBeDisabled();
  });

  it('Review Focus 5: 7:55 h bleibt nach dem Speichern als 7,92 h ohne Scheinunterschied', async () => {
    const blocks: WeekBlocks = [day([['07:30', '12:00'], ['13:00', '16:25']]), NONE, NONE, NONE, NONE];
    mockHistory([{
      id: 'c1', effective_from: '2026-03-01', weekly_hours: 7.92, use_daily_schedule: true,
      hours_monday: 7.92, hours_tuesday: 0, hours_wednesday: 0, hours_thursday: 0, hours_friday: 0,
      work_days_per_week: 1, blocks,
    }], QUIET);
    renderModal({
      currentWeeklyHours: 7.92, currentUseDailySchedule: true, currentDayHours: [7.92, 0, 0, 0, 0],
      currentWorkDays: 1, currentBlocks: blocks,
    });
    await screen.findByText(/Ab 01\.03\.2026 bis heute/);
    expect(screen.getByTestId('wh-blocks-day-0')).toHaveTextContent('Tagessoll 7:55 h');
    expect(screen.getByText(/Noch nichts zu speichern/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Speichern/ })).toBeDisabled();
  });

  it('Vorschau und Speichern senden nur die Blöcke — per POST mit JSON-Body, nie als Query', async () => {
    mockHistory([ANNA_ROW], QUIET);
    renderModal(ANNA_PROPS);
    await screen.findByText(/Ab 01\.03\.2026 bis heute/);
    fireEvent.change(screen.getByLabelText('Mo Block 2 bis'), { target: { value: '17:00' } });
    await flushDebounce();

    await waitFor(() => {
      const body = previewPosts().at(-1)?.body as Record<string, unknown>;
      expect(body.effective_from).toBe('2026-07-26');
      expect((body.blocks as WeekBlocks)[0].blocks[1]).toEqual({ start: '15:00', end: '17:00' });
      for (const key of ['weekly_hours', 'use_daily_schedule', 'work_days_per_week', 'hours_monday']) {
        expect(body).not.toHaveProperty(key);
      }
    });
    expect(transport.some((t) => t.method === 'get' && t.url.includes('/preview'))).toBe(false);

    fireEvent.click(screen.getByRole('button', { name: /Speichern/ }));
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    const [url, body] = postMock.mock.calls.at(-1)!;
    expect(url).toBe('/admin/users/u1/working-hours-changes');
    expect(body).toMatchObject({ effective_from: '2026-07-26', note: '' });
    expect((body as { blocks: WeekBlocks }).blocks[0].blocks[1].end).toBe('17:00');
    expect(body).not.toHaveProperty('weekly_hours');
  });

  it('stabiler Effekt-Schlüssel: eine Vorschau je Eingabepause, Notiz und gleicher Wert lösen keine aus', async () => {
    mockHistory([ANNA_ROW], QUIET);
    renderModal(ANNA_PROPS);
    await screen.findByText(/Ab 01\.03\.2026 bis heute/);
    await flushDebounce();
    expect(previewPosts()).toHaveLength(1);

    fireEvent.change(screen.getByLabelText('Notiz (optional)'), { target: { value: 'Umstellung' } });
    fireEvent.change(screen.getByLabelText('Mo Block 2 bis'), { target: { value: '18:00' } });
    await flushDebounce();
    expect(previewPosts()).toHaveLength(1);

    fireEvent.change(screen.getByLabelText('Mo Block 2 von'), { target: { value: '14:30' } });
    fireEvent.change(screen.getByLabelText('Mo Block 2 bis'), { target: { value: '17:30' } });
    await flushDebounce();
    expect(previewPosts()).toHaveLength(2);
  });

  it('Review Focus 1: unfertige Eingabe → blocked_reason aus der Vorschau, Speichern gesperrt, kein Haken', async () => {
    mockHistory([ANNA_ROW], { ...QUIET, blocked_reason: 'Mo, Block 3: Uhrzeit im Format HH:MM angeben.' });
    renderModal(ANNA_PROPS);
    await screen.findByText(/Ab 01\.03\.2026 bis heute/);
    fireEvent.click(screen.getByRole('button', { name: 'Mo: Block hinzufügen' }));
    await flushDebounce();

    const box = await screen.findByRole('status');
    expect(within(box).getByText('Mo, Block 3: Uhrzeit im Format HH:MM angeben.')).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('Mo, Block 3: Uhrzeit im Format HH:MM angeben.');
    expect(screen.getByRole('button', { name: /Speichern/ })).toBeDisabled();
    expect(screen.queryByRole('checkbox', { name: /Auswirkungen geprüft/ })).not.toBeInTheDocument();
  });

  it('Bestätigung Pflicht bei affected_time_entries > 0 — Wirkungsdatum heute', async () => {
    mockPreview({ ...QUIET, affected_time_entries: 2 });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();

    const box = await screen.findByRole('status');
    expect(within(box).getByText(/Betrifft bereits erfasste Zeiteinträge/)).toBeInTheDocument();
    const submit = screen.getByRole('button', { name: /Speichern/ });
    expect(submit).toBeDisabled();
    fireEvent.click(screen.getByRole('checkbox', { name: /Auswirkungen geprüft/ }));
    expect(submit).not.toBeDisabled();
  });

  it('Bestätigung Pflicht bei affected_time_entries > 0 — Wirkungsdatum in der Vergangenheit', async () => {
    mockPreview({ affected_absences: 0, affected_time_entries: 3 });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-06-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '45' } });
    await flushDebounce();

    const box = await screen.findByRole('status');
    expect(within(box).getByText(/Rückwirkende Änderung/)).toBeInTheDocument();
    expect(within(box).getByText(/Zeiteinträge: 3 neu berechnet/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Speichern/ })).toBeDisabled();
    fireEvent.click(screen.getByRole('checkbox', { name: /Auswirkungen geprüft/ }));
    expect(screen.getByRole('button', { name: /Speichern/ })).not.toBeDisabled();
  });

  it('kein Haken, wenn Einträge und Abwesenheiten 0 sind und Saldo/Urlaub gleich bleiben (Datum heute)', async () => {
    mockPreview({ ...QUIET, affected_time_entries: 0 });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    expect(screen.queryByRole('checkbox', { name: /Auswirkungen geprüft/ })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Speichern/ })).not.toBeDisabled();
  });

  it('Rechtshinweise stehen fest unter dem Editor, Plan-Hinweise kommen aus der Vorschau', async () => {
    const notice = 'Mo: geplant 10:00 h Arbeit, eingeplante Pausen 0 Min – nach § 4 ArbZG sind mindestens 45 Minuten nötig.';
    mockHistory([ANNA_ROW], { ...QUIET, block_break_notices: [notice] });
    renderModal(ANNA_PROPS);
    expect(await screen.findByText(LEGAL_HINT)).toBeInTheDocument();
    expect(screen.getByText(JARBSCHG_HINT)).toBeInTheDocument();
    await flushDebounce();
    const list = await screen.findByRole('list', { name: 'Hinweise zum Plan' });
    expect(within(list).getByText(notice)).toBeInTheDocument();
  });

  it('Moduswechsel weg von Blöcken nennt das Ende der Blöcke (P24)', async () => {
    mockHistory([ANNA_ROW], QUIET);
    renderModal(ANNA_PROPS);
    await screen.findByText(/Ab 01\.03\.2026 bis heute/);
    expect(screen.queryByText(/Die Arbeitszeit-Blöcke enden/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('radio', { name: /Gleichmäßig/ }));
    expect(screen.getByText('Die Arbeitszeit-Blöcke enden mit dieser Änderung; ab 26.07.2026 wird nicht mehr gekappt.'))
      .toBeInTheDocument();
  });

  it('track_hours=false: kein Block-Modus, Blöcke „ohne Wirkung", jede Änderung beendet sie (P24)', async () => {
    mockHistory([ANNA_ROW], QUIET);
    renderModal({ ...ANNA_PROPS, trackHours: false });
    await screen.findByText(/Ab 01\.03\.2026 bis heute/);
    expect(screen.queryByRole('radio', { name: 'Nach Arbeitsblöcken' })).not.toBeInTheDocument();
    // Kopfzeile + Verlaufszeile
    expect(screen.getAllByText(/^Arbeitszeit-Blöcke gespeichert, ohne Wirkung \(keine Stundenzählung\): Mo 08:00/))
      .toHaveLength(2);
    expect(screen.getByText(/Noch nichts zu speichern/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Montag'), { target: { value: '8' } });
    expect(screen.getByText(/Die Arbeitszeit-Blöcke enden mit dieser Änderung/)).toBeInTheDocument();
    await flushDebounce();
    expect(previewPosts().at(-1)?.body).not.toHaveProperty('blocks');
  });

  it('Altfenster: Kasten mit Werten, „Fenster entfernen" sendet remove_legacy_window', async () => {
    mockHistory([LEGACY_ROW], QUIET);
    renderModal({ currentBlocks: LEGACY_BLOCKS });
    await screen.findByText(/Ab 01\.01\.2026 bis heute/);
    const box = screen.getByRole('group', { name: LEGACY_BOX_TITLE });
    expect(within(box).getByText('Mo 07:37–16:30 / Fr 07:30–23:59')).toBeInTheDocument();
    expect(screen.getByText(/Noch nichts zu speichern/)).toBeInTheDocument();

    fireEvent.click(within(box).getByRole('button', { name: 'Fenster entfernen' }));
    expect(within(box).getByRole('button', { name: 'Fenster behalten' })).toBeInTheDocument();
    expect(screen.queryByText(/Noch nichts zu speichern/)).not.toBeInTheDocument();
    await flushDebounce();
    expect(previewPosts().at(-1)?.body).toMatchObject({ remove_legacy_window: true, use_daily_schedule: false });
  });

  it('Review Focus 4: „In Arbeitszeit-Blöcke umwandeln" zeigt Altwerte unverändert, verlangt Raster und Pause', async () => {
    mockHistory([LEGACY_ROW], QUIET);
    renderModal({ currentBlocks: LEGACY_BLOCKS });
    await screen.findByText(/Ab 01\.01\.2026 bis heute/);
    fireEvent.click(screen.getByRole('button', { name: 'In Arbeitszeit-Blöcke umwandeln' }));

    expect(screen.getByRole('radio', { name: 'Nach Arbeitsblöcken' })).toBeChecked();
    expect(screen.getByLabelText('Mo Block 1 von')).toHaveValue('07:37');
    expect(screen.getByLabelText('Fr Block 1 bis')).toHaveValue('23:59');
    expect(screen.getByRole('alert')).toHaveTextContent('Mo, Block 1: Uhrzeiten im 5-Minuten-Raster (z. B. 08:05).');
    const submit = screen.getByRole('button', { name: /Speichern/ });
    expect(submit).toBeDisabled();

    fireEvent.change(screen.getByLabelText('Mo Block 1 von'), { target: { value: '07:35' } });
    fireEvent.change(screen.getByLabelText('Fr Block 1 bis'), { target: { value: '16:00' } });
    expect(screen.getByRole('alert')).toHaveTextContent('Mo: Pause angeben (0, wenn keine).');
    fireEvent.change(screen.getByLabelText('Mo Pause innerhalb der Blöcke (Min)'), { target: { value: '30' } });
    fireEvent.change(screen.getByLabelText('Fr Pause innerhalb der Blöcke (Min)'), { target: { value: '0' } });
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    await flushDebounce();
    await waitFor(() => expect(submit).not.toBeDisabled());
  });

  it('Verlauf zeigt die Blöcke jeder Zeile im Berichtstext (15.2), Altzeilen als Altbestand', async () => {
    mockHistory([LEGACY_ROW, ANNA_ROW], QUIET);
    renderModal(ANNA_PROPS);
    expect(await screen.findByText(`${LEGACY_BOX_TITLE}: Mo 07:37–16:30 / Fr 07:30–23:59`)).toBeInTheDocument();
    // Gesamtreview PR3: Kopf- und Verlaufszeile nennen eine Block-Zeile wie Spec
    // 12.1 und der Bericht (formatWeeklyHoursChanges) — nicht den dezimalen
    // Tagesplan „Mo 7,0 / Di 4,0 …" plus eine zweite Zeile mit den Blöcken.
    const sentence = 'Mo 08:00–12:00 + 15:00–18:00 / Di 08:00–12:00 / Do 08:00–12:00 = 15,0 h/Woche';
    const paragraph = (text: (t: string) => boolean) =>
      screen.getByText((_, el) => el?.tagName === 'P' && text(el.textContent ?? ''));
    expect(paragraph((t) => t.endsWith(`Aktuell: ${sentence}`))).toBeInTheDocument();
    expect(paragraph((t) => t === `Ab 01.03.2026 bis heute: ${sentence}`)).toBeInTheDocument();
    expect(screen.queryByText(/^Arbeitszeit-Blöcke: /)).not.toBeInTheDocument();
    expect(screen.queryByText(/Mo 7,0 \/ Di 4,0/)).not.toBeInTheDocument();
  });

  it('Toast nach dem Speichern nennt Einträge, Übersprungene und Abwesenheiten (12.1)', async () => {
    mockPreview(QUIET);
    postMock.mockResolvedValue({ data: {
      id: 'c-x', adjusted_time_entries: 3, skipped_time_entries: 1, adjusted_absences: 1, warning: null,
    } });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();
    fireEvent.click(screen.getByRole('button', { name: /Speichern/ }));
    expect(await screen.findByText('Gespeichert. 3 Zeiteinträge neu berechnet, 1 übersprungen, 1 Abwesenheit angepasst.'))
      .toBeInTheDocument();
  });
});

describe('Review Task 18b', () => {
  it('track_hours=false: „Fenster entfernen" lässt sich speichern und sendet remove_legacy_window', async () => {
    // Ohne Stundenzählung blendet der Vergleich Blöcke aus (P24) — das
    // ausdrücklich entfernte Altfenster IST aber eine Änderung (der Server
    // vergleicht Blöcke immer, `admin_users._comparable_snapshot`).
    mockHistory([LEGACY_ROW], QUIET);
    renderModal({ currentBlocks: LEGACY_BLOCKS, trackHours: false });
    await screen.findByText(/Ab 01\.01\.2026 bis heute/);
    const box = screen.getByRole('group', { name: LEGACY_BOX_TITLE });
    expect(screen.getByText(/Noch nichts zu speichern/)).toBeInTheDocument();

    fireEvent.click(within(box).getByRole('button', { name: 'Fenster entfernen' }));
    expect(screen.queryByText(/Noch nichts zu speichern/)).not.toBeInTheDocument();
    await flushDebounce();
    const submit = screen.getByRole('button', { name: /Speichern/ });
    await waitFor(() => expect(submit).not.toBeDisabled());
    expect(previewPosts().at(-1)?.body).toMatchObject({ remove_legacy_window: true });

    fireEvent.click(submit);
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    expect(postMock.mock.calls.at(-1)![1]).toMatchObject({ remove_legacy_window: true });
  });

  it('track_hours=false: der Altfenster-Kasten behauptet keine Kappung', async () => {
    // `work_window_service`: ohne Stundenzählung kappt nichts (track_hours_off).
    mockHistory([LEGACY_ROW], QUIET);
    renderModal({ currentBlocks: LEGACY_BLOCKS, trackHours: false });
    await screen.findByText(/Ab 01\.01\.2026 bis heute/);
    const box = screen.getByRole('group', { name: LEGACY_BOX_TITLE });
    expect(box).not.toHaveTextContent(/kappt die erfasste Zeit/);
    expect(box).toHaveTextContent('ohne Wirkung (keine Stundenzählung)');

    fireEvent.click(within(box).getByRole('button', { name: 'Fenster entfernen' }));
    expect(box).toHaveTextContent('Das Fenster wird ab 26.07.2026 entfernt.');
    expect(box).not.toHaveTextContent(/nicht mehr gekappt/);
  });

  it('track_hours=false: Kopf- und Verlaufszeile nennen das Altfenster nicht „Blöcke" (Spec 4.4)', async () => {
    // Derselbe Datensatz heißt im Kasten „Arbeitszeit-Fenster (Altbestand …)" —
    // Kopf und Verlauf dürfen ihn nicht zu „Arbeitszeit-Blöcken" machen
    // (Wortlaut wie UserForm, E63).
    mockHistory([LEGACY_ROW], QUIET);
    renderModal({ currentBlocks: LEGACY_BLOCKS, trackHours: false });
    await screen.findByText(/Ab 01\.01\.2026 bis heute/);
    expect(screen.getAllByText(
      /^Arbeitszeit-Fenster aus dem Altbestand gespeichert, ohne Wirkung \(keine Stundenzählung\): Mo 07:37/,
    )).toHaveLength(2); // Kopfzeile + Verlaufszeile
    expect(screen.queryByText(/^Arbeitszeit-Blöcke gespeichert/)).not.toBeInTheDocument();
  });

  it('mit Stundenzählung bleiben die Kappungs-Texte des Altfensters', async () => {
    mockHistory([LEGACY_ROW], QUIET);
    renderModal({ currentBlocks: LEGACY_BLOCKS });
    await screen.findByText(/Ab 01\.01\.2026 bis heute/);
    const box = screen.getByRole('group', { name: LEGACY_BOX_TITLE });
    expect(box).toHaveTextContent('Bleibt mit dieser Änderung bestehen: kappt die erfasste Zeit, ändert das Tagessoll nicht.');
    fireEvent.click(within(box).getByRole('button', { name: 'Fenster entfernen' }));
    expect(box).toHaveTextContent('Das Fenster wird ab 26.07.2026 entfernt; danach wird nicht mehr gekappt.');
  });

  it('Wirkungsdatum heute, nur Zeiteinträge betroffen: kein Satz über umgeschriebene Abwesenheiten', async () => {
    mockPreview({ ...QUIET, affected_time_entries: 2, affected_absences: 0 });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();

    const box = await screen.findByRole('status');
    expect(within(box).getByText(/Betrifft bereits erfasste Zeiteinträge/)).toBeInTheDocument();
    expect(screen.queryByText(/Abwesenheiten werden trotzdem umgeschrieben/)).not.toBeInTheDocument();
  });

  it('blocked_reason ab heute: kein Satz über umgeschriebene Abwesenheiten', async () => {
    mockPreview({ ...QUIET, blocked_reason: 'Eine Stundenänderung für den 26.07.2026 existiert bereits' });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();

    await screen.findByText('Eine Stundenänderung für den 26.07.2026 existiert bereits');
    expect(screen.queryByText(/Abwesenheiten werden trotzdem umgeschrieben/)).not.toBeInTheDocument();
  });

  it('Speichern ist gesperrt, solange die Vorschau zur neuen Eingabe noch lädt (Enter direkt nach der Eingabe)', async () => {
    // Spec 9.4/12.1: der Haken ist Pflicht, sobald `affected_time_entries > 0`
    // — auch bei Wirkungsdatum heute. Die alte Vorschau (ohne Befund) darf ihn
    // nicht umgehen, solange die neue noch unterwegs ist.
    getMock.mockImplementation((url: string, cfg?: { params?: Record<string, unknown> }) => {
      if (String(url).includes('/preview')) {
        const changed = cfg?.params?.weekly_hours === 20;
        return Promise.resolve(previewResponse({ ...QUIET, ...(changed ? { affected_time_entries: 2 } : {}) }));
      }
      return Promise.resolve(historyResponse([]));
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    await flushDebounce();

    const input = screen.getByLabelText('Wochenstunden');
    fireEvent.change(input, { target: { value: '20' } });
    expect(screen.getByRole('button', { name: /Speichern/ })).toBeDisabled();
    fireEvent.submit(input.closest('form')!);
    await flushDebounce(50);
    expect(postMock).not.toHaveBeenCalled();

    await flushDebounce();
    fireEvent.click(await screen.findByRole('checkbox', { name: /Auswirkungen geprüft/ }));
    fireEvent.submit(input.closest('form')!);
    await waitFor(() => expect(postMock).toHaveBeenCalled());
  });

  it('fällt die Vorschau aus, bleibt ein Speichern ab heute möglich', async () => {
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) return Promise.reject({ response: { data: { detail: 'Netzwerkfehler' } } });
      return Promise.resolve(historyResponse([]));
    });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();
    await waitFor(() => expect(screen.getByRole('button', { name: /Speichern/ })).not.toBeDisabled());
  });
});

const LOSING = (id: string) => ({
  entry_id: id, date: '2026-06-08', old_start: '15:00:00', old_end: '18:00:00', old_uncredited: 0, old_net: 3,
  new_start: '15:00:00', new_end: '17:15:00', new_uncredited: 0, new_net: 2.25, not_extendable: null,
});
const MILOG_GENERAL = 'Bei Minijob oder Vergütung in Mindestlohnhöhe kann die Kürzung Mindestlohnansprüche (§§ 1, 3 MiLoG) und die Aufzeichnung nach § 17 MiLoG berühren.';
const MILOG_ACCOUNT = 'Diese Person führt ein Arbeitszeitkonto nach § 2 Abs. 2 MiLoG bzw. hat eine vereinbarte Monatsarbeitszeit. Eine rückwirkende Kürzung angerechneter Zeit verändert den Kontostand und kann Mindestlohnansprüche sowie die 12-Monats-Ausgleichsfrist berühren.';
const P25_NOTE = 'Die Änderung liegt vollständig vor der Änderung ab 01.07.2026; nur rückwirkend mit Begründung oder abbrechen.';
// Vorschau des EINGEGEBENEN Datums 01.06.2026: Verkürzung nach (a).
const SHORTENING: PreviewOverrides = {
  is_retroactive: true, period_start: '2026-06-01', period_end: '2026-07-26', affected_absences: 0,
  affected_time_entries: 3, is_shortening: true, shortening_reasons: ['entries'], shortening_closed_years: [],
  earliest_lossless_date: '2026-07-26', earliest_lossless_note: null, lost_credited_hours: 2.25,
  time_entry_changes: [LOSING('a'), LOSING('b'), LOSING('c')], milog_warning: [MILOG_GENERAL],
};

// Jede andere Vorschau (Option 1, Datum heute/morgen) ist verlustfrei und still.
function mockShortening(short: PreviewOverrides = {}) {
  getMock.mockImplementation((url: string, config?: { params?: { effective_from?: string } }) => {
    if (String(url).includes('/preview')) {
      return Promise.resolve(previewResponse(config?.params?.effective_from === '2026-06-01'
        ? { ...SHORTENING, ...short }
        : { ...QUIET, is_shortening: false, shortening_reasons: [] }));
    }
    return Promise.resolve(historyResponse([]));
  });
}

async function enterShortening() {
  renderModal();
  await screen.findByText('Keine Änderungen vorhanden');
  fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-06-01' } });
  fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
  await flushDebounce();
  return screen.findByRole('region', { name: 'Verkürzung' });
}

const lastPreviewParams = () =>
  getMock.mock.calls.filter((c) => String(c[0]).includes('/preview')).at(-1)?.[1]?.params as Record<string, unknown>;

describe('Spec 2026-10-08 (PR3): Verkürzungs-Kasten', () => {
  it('Standard Option 1 „Ab heute (…) wirksam": eigene Vorschau, sendet earliest_lossless_date ohne Grund', async () => {
    mockShortening();
    const region = await enterShortening();
    expect(within(region).getByText('3 Einträge verlieren angerechnete Zeit (zusammen 2:15 h)')).toBeInTheDocument();
    expect(within(region).getByRole('radio', {
      name: 'Ab heute (26.07.2026) wirksam – vergangene Einträge bleiben unverändert',
    })).toBeChecked();
    expect(within(region).queryByLabelText('Grund')).not.toBeInTheDocument();
    await waitFor(() => expect(lastPreviewParams()).toMatchObject({ effective_from: '2026-07-26', weekly_hours: 20 }));
    // Das eingegebene Datum bleibt im Feld stehen (F24).
    expect(screen.getByLabelText('Gültig ab')).toHaveValue('2026-06-01');

    const submit = screen.getByRole('button', { name: /Speichern/ });
    await waitFor(() => expect(submit).not.toBeDisabled());
    fireEvent.click(submit);
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    const body = postMock.mock.calls.at(-1)![1];
    expect(body).toMatchObject({ effective_from: '2026-07-26', weekly_hours: 20 });
    expect(body).not.toHaveProperty('retroactive_reason_type');
  });

  it('F24: Option 2 und zurück behält das eingegebene Datum; Grundtypen, Hilfetext, Haken, gesendete Schlüssel', async () => {
    mockShortening();
    const region = await enterShortening();
    fireEvent.click(within(region).getByRole('radio', { name: 'Rückwirkend ab 01.06.2026 mit Neuberechnung' }));
    expect(screen.getByLabelText('Gültig ab')).toHaveValue('2026-06-01');

    const select = within(region).getByLabelText('Grund');
    expect(within(select).getAllByRole('option').map((o) => o.textContent)).toEqual([
      'Bitte wählen…', 'Arbeitszeit war falsch hinterlegt (Fehlerkorrektur)', 'Mit der beschäftigten Person vereinbart',
      'Sonstiges',
    ]);
    expect(within(region).getByText('Falsche Stempelzeiten bitte am Zeiteintrag korrigieren, nicht über die Arbeitszeit.'))
      .toBeInTheDocument();
    expect(within(region).getByText(MILOG_GENERAL)).toBeInTheDocument();
    const submit = screen.getByRole('button', { name: /Speichern/ });
    expect(submit).toBeDisabled();

    fireEvent.click(within(region).getByRole('radio', { name: /^Ab heute \(26\.07\.2026\) wirksam/ }));
    expect(screen.getByLabelText('Gültig ab')).toHaveValue('2026-06-01');
    fireEvent.click(within(region).getByRole('radio', { name: /^Rückwirkend ab 01\.06\.2026/ }));

    fireEvent.change(within(region).getByLabelText('Grund'), { target: { value: 'erfassungsfehler' } });
    expect(within(region).getByText('Falsche Stempelzeiten bitte am Zeiteintrag korrigieren, nicht über die Arbeitszeit.'))
      .toBeInTheDocument();
    fireEvent.change(within(region).getByLabelText('Begründung'), { target: { value: 'Blöcke falsch erfasst' } });
    fireEvent.click(screen.getByRole('checkbox', { name: /Auswirkungen geprüft/ }));
    expect(submit).toBeDisabled();
    fireEvent.click(within(region).getByRole('checkbox', {
      name: /^Ich habe geprüft, dass die hinterlegte Arbeitszeit falsch war \(Fehlerkorrektur\)\. Tatsächlich geleistete Arbeit/,
    }));
    expect(submit).not.toBeDisabled();

    fireEvent.click(submit);
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    expect(postMock.mock.calls.at(-1)![1]).toMatchObject({
      effective_from: '2026-06-01', weekly_hours: 20, retroactive_reason_type: 'erfassungsfehler',
      retroactive_reason_text: 'Blöcke falsch erfasst', wage_risk_confirmed: true, other_reason_risk_confirmed: false,
    });
  });

  it('Begründung unter 10 Zeichen hält Speichern gesperrt (P15)', async () => {
    mockShortening({ earliest_lossless_date: null, earliest_lossless_note: P25_NOTE });
    const region = await enterShortening();
    fireEvent.change(within(region).getByLabelText('Grund'), { target: { value: 'einvernehmlich' } });
    fireEvent.change(within(region).getByLabelText('Begründung'), { target: { value: 'zu kurz' } });
    fireEvent.click(within(region).getByRole('checkbox', { name: /mit der beschäftigten Person vereinbart ist/ }));
    fireEvent.click(screen.getByRole('checkbox', { name: /Auswirkungen geprüft/ }));
    expect(screen.getByRole('button', { name: /Speichern/ })).toBeDisabled();
    fireEvent.change(within(region).getByLabelText('Begründung'), { target: { value: 'Mit Frau B. vereinbart' } });
    expect(screen.getByRole('button', { name: /Speichern/ })).not.toBeDisabled();
  });

  it('Notiz mit Grund und Begründung über 500 Zeichen sperrt Speichern mit dem Server-Text (9.5)', async () => {
    // Gesamtreview PR3: vorher kam erst beim Speichern die 422 als Toast.
    mockShortening({ earliest_lossless_date: null, earliest_lossless_note: P25_NOTE });
    const region = await enterShortening();
    const note = screen.getByLabelText('Notiz (optional)');
    expect(note).toHaveAttribute('maxlength', '500');
    fireEvent.change(within(region).getByLabelText('Grund'), { target: { value: 'einvernehmlich' } });
    fireEvent.change(within(region).getByLabelText('Begründung'), { target: { value: 'x'.repeat(400) } });
    fireEvent.click(within(region).getByRole('checkbox', { name: /mit der beschäftigten Person vereinbart ist/ }));
    fireEvent.click(screen.getByRole('checkbox', { name: /Auswirkungen geprüft/ }));
    const submit = screen.getByRole('button', { name: /Speichern/ });
    const TOO_LONG = 'Notiz und Begründung zusammen höchstens 500 Zeichen.';
    // „[Einvernehmlich vereinbart]" (27) + „ " + 400 + „ · " + 69 = genau 500.
    fireEvent.change(note, { target: { value: 'n'.repeat(69) } });
    expect(submit).not.toBeDisabled();
    expect(screen.queryByText(TOO_LONG)).not.toBeInTheDocument();
    fireEvent.change(note, { target: { value: 'n'.repeat(100) } });
    expect(submit).toBeDisabled();
    expect(screen.getByRole('alert')).toHaveTextContent(TOO_LONG);
    // Leerzeichen am Rand zählen wie beim Server nicht mit (compose_change_note).
    fireEvent.change(note, { target: { value: `  ${'n'.repeat(69)}  ` } });
    expect(submit).not.toBeDisabled();
  });

  it('Wechsel des Grundtyps setzt den Bestätigungshaken zurück (neuer Wortlaut)', async () => {
    mockShortening({ earliest_lossless_date: null, earliest_lossless_note: P25_NOTE });
    const region = await enterShortening();
    fireEvent.change(within(region).getByLabelText('Grund'), { target: { value: 'einvernehmlich' } });
    fireEvent.change(within(region).getByLabelText('Begründung'), { target: { value: 'Mit Frau B. vereinbart' } });
    fireEvent.click(within(region).getByRole('checkbox', { name: /mit der beschäftigten Person vereinbart ist/ }));
    fireEvent.click(screen.getByRole('checkbox', { name: /Auswirkungen geprüft/ }));
    expect(screen.getByRole('button', { name: /Speichern/ })).not.toBeDisabled();
    fireEvent.change(within(region).getByLabelText('Grund'), { target: { value: 'erfassungsfehler' } });
    expect(within(region).getByRole('checkbox', { name: /hinterlegte Arbeitszeit falsch war/ })).not.toBeChecked();
    expect(screen.getByRole('button', { name: /Speichern/ })).toBeDisabled();
  });

  it('„Ab ‹Datum› wirksam", wenn heute schon etwas verliert (P1)', async () => {
    mockShortening({ earliest_lossless_date: '2026-07-27' });
    const region = await enterShortening();
    expect(within(region).getByRole('radio', { name: 'Ab 27.07.2026 wirksam – vergangene Einträge bleiben unverändert' }))
      .toBeChecked();
    await waitFor(() => expect(lastPreviewParams()).toMatchObject({ effective_from: '2026-07-27' }));
  });

  it('P25: earliest_lossless_date = null → nur Option 2 mit Hinweistext', async () => {
    mockShortening({ earliest_lossless_date: null, earliest_lossless_note: P25_NOTE });
    const region = await enterShortening();
    expect(within(region).queryByRole('radio', { name: /^Ab / })).not.toBeInTheDocument();
    expect(within(region).getByText(P25_NOTE)).toBeInTheDocument();
    expect(within(region).getByRole('radio', { name: /^Rückwirkend ab 01\.06\.2026/ })).toBeChecked();
    expect(within(region).getByLabelText('Grund')).toBeInTheDocument();
  });

  it('„Sonstiges": rote Warnung und zweiter Haken sind Pflicht (P26)', async () => {
    mockShortening({ earliest_lossless_date: null, earliest_lossless_note: P25_NOTE });
    const region = await enterShortening();
    fireEvent.change(within(region).getByLabelText('Grund'), { target: { value: 'sonstiges' } });
    fireEvent.change(within(region).getByLabelText('Begründung'), { target: { value: 'Sonstiger Grund mit Text' } });
    fireEvent.click(within(region).getByRole('checkbox', { name: /^Ich habe die Gründe geprüft\./ }));
    fireEvent.click(screen.getByRole('checkbox', { name: /Auswirkungen geprüft/ }));
    expect(within(region).getByText(
      'Eine einseitige rückwirkende Kürzung deckt das Direktionsrecht nicht (§ 106 GewO wirkt nur für die Zukunft); geleistete Arbeit bleibt zu vergüten.',
    )).toBeInTheDocument();
    const submit = screen.getByRole('button', { name: /Speichern/ });
    expect(submit).toBeDisabled();
    fireEvent.click(within(region).getByRole('checkbox', {
      name: 'Mir ist bewusst, dass eine einseitige rückwirkende Kürzung vom Direktionsrecht nicht gedeckt ist.',
    }));
    expect(submit).not.toBeDisabled();
    fireEvent.click(submit);
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    expect(postMock.mock.calls.at(-1)![1]).toMatchObject({
      retroactive_reason_type: 'sonstiges', other_reason_risk_confirmed: true, wage_risk_confirmed: true,
    });
  });

  it('MiLoG-Konto: beide Sätze der Vorschau stehen unter der Bestätigung', async () => {
    mockShortening({
      earliest_lossless_date: null, earliest_lossless_note: P25_NOTE, milog_warning: [MILOG_ACCOUNT, MILOG_GENERAL],
    });
    const region = await enterShortening();
    expect(within(region).getByText(MILOG_ACCOUNT)).toBeInTheDocument();
    expect(within(region).getByText(MILOG_GENERAL)).toBeInTheDocument();
  });

  it('Soll-Erhöhung ohne verlierenden Eintrag: Saldo-Kopfzeile und „vergangene Tage" (dritter Zustand, 19.1 Nr. 1)', async () => {
    mockShortening({
      shortening_reasons: ['saldo'], affected_time_entries: 1, saldo_delta_hours: -3.75, target_delta_hours: 4,
      credited_delta_hours: 0.25, lost_credited_hours: 0, time_entry_changes: [],
    });
    const region = await enterShortening();
    expect(within(region).getByText(
      'Das Überstundenkonto sinkt im Wirkungsbereich um 3:45 h (höheres Soll), obwohl kein Eintrag angerechnete Zeit verliert',
    )).toBeInTheDocument();
    expect(within(region).getByRole('radio', { name: 'Ab heute (26.07.2026) wirksam – vergangene Tage bleiben unverändert' }))
      .toBeChecked();
    fireEvent.click(within(region).getByRole('radio', { name: /^Rückwirkend ab/ }));
    expect(screen.getByRole('button', { name: /Speichern/ })).toBeDisabled();
  });

  it('Gutschrift-Kriterium (c): Kopfzeile, Liste unter „Einzelheiten"', async () => {
    mockShortening({
      shortening_reasons: ['absence_credit'], affected_time_entries: 0, time_entry_changes: [],
      absence_credit_reductions: [{ absence_id: 'a1', date: '2026-06-15', old_hours: 8, new_hours: 4 }],
    });
    const region = await enterShortening();
    expect(within(region).getByText(
      '1 Abwesenheits-Gutschrift sinkt stärker als das Tagessoll (Arbeit und Gutschrift am selben Tag): Mo 15.06. 8:00 h → 4:00 h',
    )).toBeInTheDocument();
    fireEvent.click(within(region).getByRole('radio', { name: /^Rückwirkend ab/ }));
    const box = await screen.findByRole('status');
    fireEvent.click(within(box).getByRole('button', { name: 'Einzelheiten' }));
    expect(within(box).getByText('Gutschrift 15.06.2026: 8:00 h → 4:00 h')).toBeInTheDocument();
  });

  it('abgeschlossenes Jahr (2026-11-02): Option 2 wählbar, Hinweis statt Sperre, Option 1 bleibt Standard', async () => {
    mockShortening({ shortening_closed_years: [2025] });
    const region = await enterShortening();
    expect(within(region).getByRole('radio', { name: /^Rückwirkend ab/ })).toBeEnabled();
    expect(within(region).getByText(
      'Die Verkürzung reicht in das abgeschlossene Jahr 2025. Gespeichert wird mit Begründung; danach bitte den Jahresabschluss 2025 erneut ausführen.',
    )).toBeInTheDocument();
    expect(within(region).getByRole('radio', { name: /^Ab heute/ })).toBeChecked();
    fireEvent.click(within(region).getByRole('radio', { name: /^Rückwirkend ab/ }));
    expect(within(region).getByLabelText('Grund')).toBeInTheDocument();
  });

  it('abgeschlossenes Jahr ohne verlustfreies Datum (P25): rückwirkend mit Grund, ohne Grund nicht speicherbar', async () => {
    mockShortening({ shortening_closed_years: [2025], earliest_lossless_date: null, earliest_lossless_note: P25_NOTE });
    const region = await enterShortening();
    expect(within(region).getByRole('radio', { name: /^Rückwirkend ab/ })).toBeChecked();
    expect(within(region).getByLabelText('Grund')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('checkbox', { name: /Auswirkungen geprüft/ }));
    expect(screen.getByRole('button', { name: /Speichern/ })).toBeDisabled();
  });

  it('neue Eingabe stellt den Standard Option 1 wieder her (12.1)', async () => {
    mockShortening();
    const region = await enterShortening();
    fireEvent.click(within(region).getByRole('radio', { name: /^Rückwirkend ab/ }));
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '21' } });
    await flushDebounce();
    const again = await screen.findByRole('region', { name: 'Verkürzung' });
    await waitFor(() => expect(within(again).getByRole('radio', { name: /^Ab heute/ })).toBeChecked());
  });

  it('neue Eingabe nimmt die Bestätigungen des Schutzpakets zurück, Grund und Begründung bleiben', async () => {
    mockShortening();
    const region = await enterShortening();
    fireEvent.click(within(region).getByRole('radio', { name: /^Rückwirkend ab/ }));
    fireEvent.change(within(region).getByLabelText('Grund'), { target: { value: 'einvernehmlich' } });
    fireEvent.change(within(region).getByLabelText('Begründung'), { target: { value: 'Mit Frau B. vereinbart' } });
    fireEvent.click(within(region).getByRole('checkbox', { name: /mit der beschäftigten Person vereinbart ist/ }));
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '21' } });
    await flushDebounce();
    const again = await screen.findByRole('region', { name: 'Verkürzung' });
    fireEvent.click(within(again).getByRole('radio', { name: /^Rückwirkend ab/ }));
    expect(within(again).getByLabelText('Grund')).toHaveValue('einvernehmlich');
    expect(within(again).getByLabelText('Begründung')).toHaveValue('Mit Frau B. vereinbart');
    expect(within(again).getByRole('checkbox', { name: /mit der beschäftigten Person vereinbart ist/ })).not.toBeChecked();
  });

  it('Option 1 nennt beim Moduswechsel weg von Blöcken das gesendete Datum (P24)', async () => {
    getMock.mockImplementation((url: string, config?: { params?: { effective_from?: string } }) => {
      if (String(url).includes('/preview')) {
        return Promise.resolve(previewResponse(config?.params?.effective_from === '2026-06-01'
          ? SHORTENING
          : { ...QUIET, is_shortening: false, shortening_reasons: [] }));
      }
      return Promise.resolve(historyResponse([ANNA_ROW]));
    });
    renderModal(ANNA_PROPS);
    await screen.findByText(/Ab 01\.03\.2026 bis heute/);
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-06-01' } });
    fireEvent.click(screen.getByRole('radio', { name: 'Gleichmäßig' }));
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();
    const region = await screen.findByRole('region', { name: 'Verkürzung' });
    expect(screen.getByText('Die Arbeitszeit-Blöcke enden mit dieser Änderung; ab 26.07.2026 wird nicht mehr gekappt.'))
      .toBeInTheDocument();
    fireEvent.click(within(region).getByRole('radio', { name: /^Rückwirkend ab/ }));
    expect(screen.getByText('Die Arbeitszeit-Blöcke enden mit dieser Änderung; ab 01.06.2026 wird nicht mehr gekappt.'))
      .toBeInTheDocument();
  });

  it('Tippen bei angezeigtem Kasten löst keine sofortige Vorschau mit dem alten Datum aus (Anfragesturm)', async () => {
    // Die zweite Vorschau läuft ohne Debounce — sie darf nur aus der Vorschau
    // DER AKTUELLEN Eingabe entstehen, nie aus der vorigen.
    mockShortening();
    await enterShortening();
    await waitFor(() => expect(lastPreviewParams()).toMatchObject({ effective_from: '2026-07-26', weekly_hours: 20 }));
    const before = previewPosts().length;
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '21' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '22' } });
    expect(previewPosts()).toHaveLength(before);
    await flushDebounce();
    await screen.findByRole('region', { name: 'Verkürzung' });
    await waitFor(() => expect(lastPreviewParams()).toMatchObject({ effective_from: '2026-07-26', weekly_hours: 22 }));
    // Genau zwei neue Anfragen: die eingegebene (01.06.) und die verlustfreie.
    expect(previewPosts().slice(before).map((t) => (t.body as { effective_from: string }).effective_from))
      .toEqual(['2026-06-01', '2026-07-26']);
  });

  it('Verlängerung (zweiter Zustand) zeigt keinen Kasten', async () => {
    mockShortening({ is_shortening: false, shortening_reasons: [], affected_time_entries: 1 });
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-06-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();
    await screen.findByRole('status');
    expect(screen.queryByRole('region', { name: 'Verkürzung' })).not.toBeInTheDocument();
  });

  // Review Task 19 (Fund 4, Release-Review 1.17.0): Option 1 sperrt „Speichern",
  // bis IHRE Vorschau da ist. Ihr Datum ist mindestens heute — die Box darf
  // deshalb nicht an `isRetroactive` hängen, sonst steht der gesperrte Knopf
  // ohne Begründung da.
  it('Option 1: lädt ihre Vorschau, steht „Prüfe Auswirkungen…" in der Box', async () => {
    let releaseLossless: (value: unknown) => void = () => {};
    getMock.mockImplementation((url: string, config?: { params?: { effective_from?: string } }) => {
      if (String(url).includes('/preview')) {
        if (config?.params?.effective_from === '2026-06-01') return Promise.resolve(previewResponse(SHORTENING));
        return new Promise((resolve) => { releaseLossless = resolve; });
      }
      return Promise.resolve(historyResponse([]));
    });
    const region = await enterShortening();
    expect(within(region).getByRole('radio', { name: /^Ab heute \(26\.07\.2026\)/ })).toBeChecked();
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Prüfe Auswirkungen…'));
    expect(screen.getByRole('button', { name: /Speichern/ })).toBeDisabled();
    releaseLossless(previewResponse({ ...QUIET, is_shortening: false, shortening_reasons: [] }));
    await waitFor(() => expect(screen.getByRole('button', { name: /Speichern/ })).not.toBeDisabled());
  });

  it('Option 1: scheitert ihre Vorschau, erklären Fehler und „Erneut prüfen" die Sperre', async () => {
    let failLossless = true;
    getMock.mockImplementation((url: string, config?: { params?: { effective_from?: string } }) => {
      if (String(url).includes('/preview')) {
        const date = config?.params?.effective_from;
        if (date === '2026-06-01') return Promise.resolve(previewResponse(SHORTENING));
        if (date === '2026-07-26' && failLossless) {
          return Promise.reject({ response: { status: 500, data: { detail: 'Vorschau nicht erreichbar' } } });
        }
        return Promise.resolve(previewResponse({ ...QUIET, is_shortening: false, shortening_reasons: [] }));
      }
      return Promise.resolve(historyResponse([]));
    });
    const region = await enterShortening();
    expect(within(region).getByRole('radio', { name: /^Ab heute \(26\.07\.2026\)/ })).toBeChecked();
    const submit = screen.getByRole('button', { name: /Speichern/ });
    const status = await screen.findByRole('status');
    await waitFor(() => expect(status).toHaveTextContent('Vorschau nicht erreichbar'));
    expect(submit).toBeDisabled();

    failLossless = false;
    fireEvent.click(within(status).getByRole('button', { name: 'Erneut prüfen' }));
    await flushDebounce();
    await waitFor(() => expect(submit).not.toBeDisabled());
    expect(screen.queryByText('Vorschau nicht erreichbar')).not.toBeInTheDocument();
    fireEvent.click(submit);
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    expect(postMock.mock.calls.at(-1)![1]).toMatchObject({ effective_from: '2026-07-26', weekly_hours: 20 });
  });
});

describe('Löschen einer Arbeitszeit-Änderung (Spec 9.7/P13)', () => {
  const TWO_ROWS = [
    { id: 'c2', effective_from: '2026-06-01', weekly_hours: 30 },
    { id: 'c1', effective_from: '2026-01-01', weekly_hours: 40 },
  ];
  // Drei Zeilen: erst hier unterscheidet sich „die jüngste Zeile" von „alle
  // außer der frühesten" (bei zwei Zeilen ist es dieselbe Menge).
  const THREE_ROWS = [
    { id: 'c3', effective_from: '2026-07-01', weekly_hours: 35 },
    ...TWO_ROWS,
  ];
  // Die Verlaufszeile um einen ihrer Texte: Text → Inhaltsspalte → Zeile.
  const historyRow = (text: RegExp) => screen.getByText(text).parentElement!.parentElement!;
  const RESET_BODY = {
    effective_from: '2026-07-27', reset_of_change_id: 'c2', use_daily_schedule: false, weekly_hours: 40,
    work_days_per_week: 5,
  };
  const SHORT_DELETE: PreviewOverrides = {
    is_retroactive: true, period_start: '2026-06-01', period_end: '2026-07-26', affected_absences: 0,
    is_shortening: true, shortening_reasons: ['saldo'], saldo_delta_hours: -40, target_delta_hours: 40,
    shortening_closed_years: [], earliest_lossless_date: '2026-07-27', reset_body: RESET_BODY,
  };

  async function openDelete(rows: Array<HistoryRow> = TWO_ROWS) {
    mockHistory(rows, QUIET);
    return openDeleteKeepingMocks();
  }

  // Wie `openDelete`, aber mit dem `getMock` des Tests (z. B. ein Verlauf, der
  // sich nach dem Speichern ändert).
  async function openDeleteKeepingMocks() {
    renderModal({ currentWeeklyHours: 30 });
    await screen.findByText(/Ab 01\.06\.2026 bis heute/);
    fireEvent.click(screen.getByRole('button', { name: 'Löschen' }));
    return screen.findByRole('alertdialog', { name: 'Arbeitszeit-Änderung ab 01.06.2026 löschen' });
  }

  it('[Löschen] steht nur an der jüngsten Zeile', async () => {
    mockHistory(THREE_ROWS, QUIET);
    renderModal({ currentWeeklyHours: 35 });
    await screen.findByText(/Ab 01\.01\.2026 bis 31\.05\.2026/);
    const trash = screen.getAllByRole('button', { name: 'Löschen' });
    expect(trash).toHaveLength(1);
    expect(within(historyRow(/^Ab 01\.07\.2026 bis heute/)).getByRole('button', { name: 'Löschen' })).toBe(trash[0]);
    expect(within(historyRow(/^Ab 01\.06\.2026 bis 30\.06\.2026/)).queryByRole('button', { name: 'Löschen' })).not.toBeInTheDocument();
    expect(within(historyRow(/^Ab 01\.01\.2026 bis 31\.05\.2026/)).queryByRole('button', { name: 'Löschen' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Löschen nicht möglich/ })).not.toBeInTheDocument();
  });

  // I4/Spec 9.7: die einzige Zeile ist zugleich die jüngste und bleibt löschbar.
  it('bietet das Löschen der EINZIGEN Zeile weiterhin an', async () => {
    mockHistory([{ id: 'c1', effective_from: '2026-01-01', weekly_hours: 30 }], QUIET);
    renderModal({ currentWeeklyHours: 30 });
    await screen.findByText(/Ab 01\.01\.2026 bis heute/);
    const trash = screen.getByRole('button', { name: 'Löschen' });
    expect(trash).toBeEnabled();
    fireEvent.click(trash);
    expect(await screen.findByRole('alertdialog', { name: 'Arbeitszeit-Änderung ab 01.01.2026 löschen' })).toBeInTheDocument();
    expect(deletePreviewMock).toHaveBeenCalledWith('/admin/users/u1/working-hours-changes/c1/delete-preview', {});
  });

  // Review Task 20: nach dem Speichern einer neuen Änderung sind delete-preview
  // und reset_body eines offenen Panels veraltet. Bliebe es stehen, löschte
  // „Löschen" eine Zeile, die nicht mehr die jüngste ist (12.1), und
  // „Zurücksetzen" legte den alten Stand ab 27.07. HINTER die gerade
  // gespeicherte Änderung — deren Vertrag wäre ohne Hinweis überschrieben (F07,
  // P25; der Server prüft dabei nur den Vorgänger der zurückgesetzten Zeile).
  it('Speichern einer neuen Änderung schließt das offene Panel; der Papierkorb wandert zur neuen jüngsten Zeile', async () => {
    let rows: Array<HistoryRow> = TWO_ROWS;
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) return Promise.resolve(previewResponse(QUIET));
      return Promise.resolve(historyResponse(rows));
    });
    postMock.mockImplementation(async () => {
      rows = [{ id: 'c3', effective_from: '2026-07-26', weekly_hours: 35 }, ...TWO_ROWS];
      return { data: { id: 'c3', adjusted_absences: 0, warning: null } };
    });
    deletePreviewMock.mockResolvedValue(previewResponse(SHORT_DELETE));
    const dialog = await openDeleteKeepingMocks();
    await waitFor(() => expect(within(dialog).getByRole('button', { name: 'Zurücksetzen' })).not.toBeDisabled());

    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '35' } });
    const save = screen.getByRole('button', { name: /Speichern/ });
    await waitFor(() => expect(save).not.toBeDisabled(), { timeout: 3000 });
    fireEvent.click(save);
    await screen.findByText(/Ab 26\.07\.2026 bis heute/);

    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(postMock).toHaveBeenCalledTimes(1);
    expect(deleteMock).not.toHaveBeenCalled();
    fireEvent.click(within(historyRow(/^Ab 26\.07\.2026 bis heute/)).getByRole('button', { name: 'Löschen' }));
    expect(await screen.findByRole('alertdialog', { name: 'Arbeitszeit-Änderung ab 26.07.2026 löschen' })).toBeInTheDocument();
    expect(deletePreviewMock).toHaveBeenLastCalledWith('/admin/users/u1/working-hours-changes/c3/delete-preview', {});
  });

  // Bleibt die Zeile die jüngste (neue Änderung rückwirkend davor), ist ihre
  // delete-preview trotzdem veraltet: ihr Vorgänger ist jetzt ein anderer.
  it('auch eine Änderung VOR der jüngsten Zeile schließt das Panel; neu geöffnet lädt es eine frische delete-preview', async () => {
    let rows: Array<HistoryRow> = TWO_ROWS;
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) return Promise.resolve(previewResponse());
      return Promise.resolve(historyResponse(rows));
    });
    postMock.mockImplementation(async () => {
      rows = [TWO_ROWS[0], { id: 'c3', effective_from: '2026-03-01', weekly_hours: 35 }, TWO_ROWS[1]];
      return { data: { id: 'c3', adjusted_absences: 2, warning: null } };
    });
    await openDeleteKeepingMocks();

    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-03-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '35' } });
    await flushDebounce();
    await screen.findByText(/2 Abwesenheit\(en\) betroffen/);
    fireEvent.click(screen.getByRole('checkbox', { name: /Ich habe die Auswirkungen geprüft/ }));
    const save = screen.getByRole('button', { name: /Speichern/ });
    await waitFor(() => expect(save).not.toBeDisabled());
    fireEvent.click(save);
    await screen.findByText(/Ab 01\.03\.2026 bis 31\.05\.2026/);

    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(deleteMock).not.toHaveBeenCalled();
    fireEvent.click(within(historyRow(/^Ab 01\.06\.2026 bis heute/)).getByRole('button', { name: 'Löschen' }));
    await screen.findByRole('alertdialog', { name: 'Arbeitszeit-Änderung ab 01.06.2026 löschen' });
    expect(deletePreviewMock).toHaveBeenCalledTimes(2);
  });

  it('ohne Verkürzung: einfache Bestätigung mit Vorschau, Toast und Jahreswarnung aus der 200-Antwort', async () => {
    deleteMock.mockResolvedValue({
      status: 200,
      data: { adjusted_absences: 1, adjusted_time_entries: 0, skipped_time_entries: 0,
        warning: 'Das Jahr 2025 ist bereits abgeschlossen — der Carryover 2026 könnte veraltet sein.' },
    });
    const dialog = await openDelete();
    expect(deletePreviewMock).toHaveBeenCalledWith('/admin/users/u1/working-hours-changes/c2/delete-preview', {});
    const del = within(dialog).getByRole('button', { name: 'Löschen' });
    await waitFor(() => expect(del).not.toBeDisabled());
    expect(within(dialog).queryByRole('region', { name: 'Verkürzung' })).not.toBeInTheDocument();
    fireEvent.click(del);

    await waitFor(() => expect(deleteMock).toHaveBeenCalledWith('/admin/users/u1/working-hours-changes/c2'));
    expect(await screen.findByText('Gelöscht. 1 Abwesenheit angepasst.')).toBeInTheDocument();
    expect(await screen.findByText(/2025 ist bereits abgeschlossen/)).toBeInTheDocument();
  });

  it('leere 204-Antwort: „Gelöscht." ohne Warnung', async () => {
    deleteMock.mockResolvedValue({ status: 204, data: '' });
    const dialog = await openDelete();
    const del = within(dialog).getByRole('button', { name: 'Löschen' });
    await waitFor(() => expect(del).not.toBeDisabled());
    fireEvent.click(del);
    expect(await screen.findByText('Gelöscht.')).toBeInTheDocument();
    expect(screen.queryByText(/abgeschlossen/)).not.toBeInTheDocument();
  });

  it('zeigt die Backend-Begründung statt einer pauschalen Fehlermeldung', async () => {
    deleteMock.mockRejectedValue({
      response: { data: { detail: 'Dies ist die früheste erfasste Stundenänderung dieses Mitarbeiters.' } },
    });
    const dialog = await openDelete();
    const del = within(dialog).getByRole('button', { name: 'Löschen' });
    await waitFor(() => expect(del).not.toBeDisabled());
    fireEvent.click(del);
    expect(await screen.findByText(/früheste erfasste Stundenänderung/)).toBeInTheDocument();
  });

  it('blocked_reason der delete-preview sperrt das Löschen', async () => {
    deletePreviewMock.mockResolvedValue(previewResponse({
      ...QUIET, blocked_reason: 'Die früheste Änderung verankert den davor gültigen Wert.',
    }));
    const dialog = await openDelete();
    expect(await within(dialog).findByText('Die früheste Änderung verankert den davor gültigen Wert.')).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Löschen' })).toBeDisabled();
  });

  it('delete panel shows entitlement before → after', async () => {
    deletePreviewMock.mockResolvedValue(previewResponse({
      ...QUIET,
      vacation_entitlement: [{ year: 2026, before: 30, after: 24 }, { year: 2027, before: 30, after: 24 }],
    }));
    const dialog = await openDelete();
    const row = await within(dialog).findByRole('row', { name: /Urlaubsanspruch 2026/ });
    expect(within(row).getAllByRole('cell').map((c) => c.textContent)).toEqual(['30 Tage', '24 Tage', '−6 Tage']);
  });

  it('Verkürzung: Standard „auf vorherigen Stand zurücksetzen" sendet reset_body unverändert, Vorschau mit demselben Body', async () => {
    deletePreviewMock.mockResolvedValue(previewResponse(SHORT_DELETE));
    postMock.mockResolvedValue({ data: { id: 'c3', adjusted_time_entries: 0, adjusted_absences: 0, warning: null } });
    const dialog = await openDelete();
    const region = await within(dialog).findByRole('region', { name: 'Verkürzung' });
    expect(within(region).getByRole('radio', { name: 'Ab 27.07.2026 auf den vorherigen Stand zurücksetzen' })).toBeChecked();
    expect(within(region).getByText(
      'Die Änderung ab 01.06.2026 bleibt bis 26.07.2026 wirksam und im Verlauf stehen; ab 27.07.2026 gilt wieder der vorherige Stand.',
    )).toBeInTheDocument();
    // Die Vorschau des Hauptformulars kann nach dieser Anfrage noch eintreffen —
    // deshalb „irgendeine Vorschau mit genau diesem Body", nicht „die letzte".
    const previewBodies = () =>
      getMock.mock.calls.filter((c) => String(c[0]).includes('/preview')).map((c) => c[1]?.params);
    await waitFor(() => expect(previewBodies()).toContainEqual(RESET_BODY));

    const reset = within(dialog).getByRole('button', { name: 'Zurücksetzen' });
    await waitFor(() => expect(reset).not.toBeDisabled());
    reset.focus();
    fireEvent.click(reset);
    await waitFor(() => expect(postMock).toHaveBeenCalledWith('/admin/users/u1/working-hours-changes', RESET_BODY));
    expect(deleteMock).not.toHaveBeenCalled();
    expect(await screen.findByText('Gespeichert.')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Verlauf' })).toHaveFocus();
  });

  it('409 bei der Rücksetzung lädt die delete-preview neu', async () => {
    deletePreviewMock.mockResolvedValue(previewResponse(SHORT_DELETE));
    postMock.mockRejectedValue({ response: { status: 409, data: {
      detail: 'Der vorherige Stand hat sich inzwischen geändert – bitte die Vorschau neu laden.',
    } } });
    const dialog = await openDelete();
    const reset = await within(dialog).findByRole('button', { name: 'Zurücksetzen' });
    await waitFor(() => expect(reset).not.toBeDisabled());
    fireEvent.click(reset);
    expect(await screen.findByText(/bitte die Vorschau neu laden/)).toBeInTheDocument();
    await waitFor(() => expect(deletePreviewMock).toHaveBeenCalledTimes(2));
  });

  it('„Rückwirkend löschen mit Neuberechnung" sendet Grund und Haken als DELETE-Body', async () => {
    deletePreviewMock.mockResolvedValue(previewResponse(SHORT_DELETE));
    deleteMock.mockResolvedValue({ status: 200, data: { adjusted_absences: 0, adjusted_time_entries: 2, skipped_time_entries: 0, warning: null } });
    const dialog = await openDelete();
    const region = await within(dialog).findByRole('region', { name: 'Verkürzung' });
    fireEvent.click(within(region).getByRole('radio', { name: 'Rückwirkend löschen mit Neuberechnung' }));
    const del = within(dialog).getByRole('button', { name: 'Löschen' });
    expect(del).toBeDisabled();
    fireEvent.change(within(region).getByLabelText('Grund'), { target: { value: 'einvernehmlich' } });
    fireEvent.change(within(region).getByLabelText('Begründung'), { target: { value: 'Mit Frau B. vereinbart' } });
    fireEvent.click(within(region).getByRole('checkbox', { name: /mit der beschäftigten Person vereinbart ist/ }));
    expect(del).not.toBeDisabled();
    fireEvent.click(del);
    await waitFor(() => expect(deleteMock).toHaveBeenCalledWith('/admin/users/u1/working-hours-changes/c2', {
      data: {
        retroactive_reason_type: 'einvernehmlich', retroactive_reason_text: 'Mit Frau B. vereinbart',
        wage_risk_confirmed: true, other_reason_risk_confirmed: false,
      },
    }));
    expect(await screen.findByText('Gelöscht. 2 Zeiteinträge neu berechnet.')).toBeInTheDocument();
  });

  it('reset_body = null → nur „Rückwirkend löschen"', async () => {
    deletePreviewMock.mockResolvedValue(previewResponse({ ...SHORT_DELETE, reset_body: null }));
    const dialog = await openDelete();
    const region = await within(dialog).findByRole('region', { name: 'Verkürzung' });
    expect(within(region).queryByRole('radio', { name: /zurücksetzen/ })).not.toBeInTheDocument();
    expect(within(region).getByRole('radio', { name: 'Rückwirkend löschen mit Neuberechnung' })).toBeChecked();
    expect(within(dialog).queryByRole('button', { name: 'Zurücksetzen' })).not.toBeInTheDocument();
  });

  it('abgeschlossenes Jahr (2026-11-02): rückwirkendes Löschen wählbar, Hinweis statt Sperre', async () => {
    deletePreviewMock.mockResolvedValue(previewResponse({ ...SHORT_DELETE, shortening_closed_years: [2025] }));
    const dialog = await openDelete();
    const region = await within(dialog).findByRole('region', { name: 'Verkürzung' });
    expect(within(region).getByRole('radio', { name: 'Rückwirkend löschen mit Neuberechnung' })).toBeEnabled();
    expect(within(region).getByText(/Jahresabschluss 2025 erneut ausführen/)).toBeInTheDocument();
  });

  // Review Task 20 (Tastatur): der ConfirmDialog brachte den Fokus selbst an
  // den Papierkorb zurück (returnFocusOnDeactivate). Das Inline-Panel muss das
  // selbst tun — sonst fällt der Fokus beim Abbau des Panels aus dem Verlauf.
  it('„Abbrechen" schließt das Panel ohne Anfrage und gibt den Fokus an den Papierkorb zurück', async () => {
    const dialog = await openDelete();
    const cancel = within(dialog).getByRole('button', { name: 'Abbrechen' });
    cancel.focus();
    fireEvent.click(cancel);
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(deleteMock).not.toHaveBeenCalled();
    expect(within(historyRow(/^Ab 01\.06\.2026 bis heute/)).getByRole('button', { name: 'Löschen' })).toHaveFocus();
  });

  // Review Task 20 (Tastatur): Escape im Panel bricht nur das Panel ab. Der
  // äußere Dialog schließt bei Escape über focus-trap, und focus-trap 8 hört
  // dafür mit einem `keydown`-Listener am `document` (Bubble-Phase) — ohne
  // eigene Fokusfalle des Panels gingen sonst Formular und Grund verloren. Im
  // Test ist focus-trap-react weggemockt (src/test/setup.ts); der Listener am
  // `document` steht hier für die Falle.
  it('Escape im Panel schließt nur das Panel, nicht den Dialog; der Fokus geht an den Papierkorb', async () => {
    const onClose = vi.fn();
    const trapEscape = vi.fn((e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    });
    document.addEventListener('keydown', trapEscape);
    try {
      mockHistory(TWO_ROWS, QUIET);
      renderModal({ currentWeeklyHours: 30, onClose });
      await screen.findByText(/Ab 01\.06\.2026 bis heute/);
      fireEvent.change(screen.getByLabelText('Notiz (optional)'), { target: { value: 'halb ausgefüllt' } });
      const trash = within(historyRow(/^Ab 01\.06\.2026 bis heute/)).getByRole('button', { name: 'Löschen' });
      fireEvent.click(trash);
      const dialog = await screen.findByRole('alertdialog', { name: 'Arbeitszeit-Änderung ab 01.06.2026 löschen' });
      expect(dialog).toHaveFocus();

      fireEvent.keyDown(dialog, { key: 'Escape' });

      expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
      expect(trapEscape).not.toHaveBeenCalled();
      expect(onClose).not.toHaveBeenCalled();
      expect(screen.getByRole('dialog', { name: 'Arbeitszeit & Wochenstunden' })).toBeInTheDocument();
      expect(screen.getByLabelText('Notiz (optional)')).toHaveValue('halb ausgefüllt');
      expect(trash).toHaveFocus();
      expect(deleteMock).not.toHaveBeenCalled();
    } finally {
      document.removeEventListener('keydown', trapEscape);
    }
  });

  // Gegenprobe: außerhalb des Panels bleibt Escape das Schließen des Dialogs.
  it('Escape außerhalb des Panels erreicht weiterhin die Fokusfalle des Dialogs', async () => {
    const trapEscape = vi.fn();
    document.addEventListener('keydown', trapEscape);
    try {
      await openDelete();
      fireEvent.keyDown(screen.getByLabelText('Notiz (optional)'), { key: 'Escape' });
      expect(trapEscape).toHaveBeenCalledTimes(1);
    } finally {
      document.removeEventListener('keydown', trapEscape);
    }
  });

  // Nach dem Löschen ist die Zeile weg (bzw. nach der Rücksetzung nicht mehr
  // die jüngste) — der Fokus geht an die Überschrift „Verlauf", die immer
  // steht, statt mit dem Panel aus dem Dokument zu fallen.
  it('nach dem Löschen steht der Fokus auf der Überschrift „Verlauf"', async () => {
    deleteMock.mockResolvedValue({ status: 204, data: '' });
    const dialog = await openDelete();
    const del = within(dialog).getByRole('button', { name: 'Löschen' });
    await waitFor(() => expect(del).not.toBeDisabled());
    del.focus();
    fireEvent.click(del);
    expect(await screen.findByText('Gelöscht.')).toBeInTheDocument();
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Verlauf' })).toHaveFocus();
  });

  // Review Task 19 (Fund 4, Release-Review 1.17.0) gilt auch hier: ein
  // gesperrter Knopf braucht eine sichtbare Begründung — Laden, Fehler mit
  // „Erneut prüfen" oder die Sperre der Vorschau selbst.
  it('Rücksetzung: lädt ihre Vorschau, steht „Prüfe Auswirkungen…" im Panel', async () => {
    deletePreviewMock.mockResolvedValue(previewResponse(SHORT_DELETE));
    let releaseReset: (value: unknown) => void = () => {};
    getMock.mockImplementation((url: string, config?: { params?: Record<string, unknown> }) => {
      if (String(url).includes('/preview')) {
        if (config?.params?.reset_of_change_id) return new Promise((resolve) => { releaseReset = resolve; });
        return Promise.resolve(previewResponse(QUIET));
      }
      return Promise.resolve(historyResponse(TWO_ROWS));
    });
    renderModal({ currentWeeklyHours: 30 });
    await screen.findByText(/Ab 01\.06\.2026 bis heute/);
    fireEvent.click(screen.getByRole('button', { name: 'Löschen' }));
    const dialog = await screen.findByRole('alertdialog', { name: 'Arbeitszeit-Änderung ab 01.06.2026 löschen' });
    const reset = await within(dialog).findByRole('button', { name: 'Zurücksetzen' });
    await waitFor(() => expect(within(dialog).getByText('Prüfe Auswirkungen…')).toBeInTheDocument());
    expect(reset).toBeDisabled();
    releaseReset(previewResponse(QUIET));
    await waitFor(() => expect(reset).not.toBeDisabled());
    expect(within(dialog).getByText(/^Auswirkung der Rücksetzung: /)).toBeInTheDocument();
  });

  it('Rücksetzung: scheitert ihre Vorschau, erklären Fehler und „Erneut prüfen" die Sperre', async () => {
    deletePreviewMock.mockResolvedValue(previewResponse(SHORT_DELETE));
    let failReset = true;
    getMock.mockImplementation((url: string, config?: { params?: Record<string, unknown> }) => {
      if (String(url).includes('/preview')) {
        if (config?.params?.reset_of_change_id && failReset) {
          return Promise.reject({ response: { status: 500, data: { detail: 'Vorschau nicht erreichbar' } } });
        }
        return Promise.resolve(previewResponse(QUIET));
      }
      return Promise.resolve(historyResponse(TWO_ROWS));
    });
    renderModal({ currentWeeklyHours: 30 });
    await screen.findByText(/Ab 01\.06\.2026 bis heute/);
    fireEvent.click(screen.getByRole('button', { name: 'Löschen' }));
    const dialog = await screen.findByRole('alertdialog', { name: 'Arbeitszeit-Änderung ab 01.06.2026 löschen' });
    expect(await within(dialog).findByText('Vorschau nicht erreichbar')).toBeInTheDocument();
    const reset = within(dialog).getByRole('button', { name: 'Zurücksetzen' });
    expect(reset).toBeDisabled();

    failReset = false;
    fireEvent.click(within(dialog).getByRole('button', { name: 'Erneut prüfen' }));
    await waitFor(() => expect(reset).not.toBeDisabled());
    expect(within(dialog).queryByText('Vorschau nicht erreichbar')).not.toBeInTheDocument();
  });

  it('Rücksetzung: blocked_reason ihrer Vorschau (Verlauf geändert) sperrt und bietet „Erneut prüfen"', async () => {
    deletePreviewMock.mockResolvedValue(previewResponse(SHORT_DELETE));
    getMock.mockImplementation((url: string, config?: { params?: Record<string, unknown> }) => {
      if (String(url).includes('/preview')) {
        return Promise.resolve(previewResponse(config?.params?.reset_of_change_id
          ? { ...QUIET, blocked_reason: 'Der vorherige Stand hat sich inzwischen geändert – bitte die Vorschau neu laden.' }
          : QUIET));
      }
      return Promise.resolve(historyResponse(TWO_ROWS));
    });
    renderModal({ currentWeeklyHours: 30 });
    await screen.findByText(/Ab 01\.06\.2026 bis heute/);
    fireEvent.click(screen.getByRole('button', { name: 'Löschen' }));
    const dialog = await screen.findByRole('alertdialog', { name: 'Arbeitszeit-Änderung ab 01.06.2026 löschen' });
    expect(await within(dialog).findByText(/bitte die Vorschau neu laden/)).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Zurücksetzen' })).toBeDisabled();
    fireEvent.click(within(dialog).getByRole('button', { name: 'Erneut prüfen' }));
    await waitFor(() => expect(deletePreviewMock).toHaveBeenCalledTimes(2));
  });

  // Fund 3 (Release-Review 1.17.0) wie nach dem Speichern: das Formular zieht
  // auf den frisch geladenen Stand nach — sonst stünde der gelöschte Wert
  // (30 h) als neue Änderung gegen den wieder gültigen Stand (40 h) im Formular.
  it('nach dem Löschen zieht das Formular auf den neuen Stand nach', async () => {
    let rows: Array<HistoryRow> = TWO_ROWS;
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) return Promise.resolve(previewResponse(QUIET));
      return Promise.resolve(historyResponse(rows));
    });
    deleteMock.mockImplementation(async () => {
      rows = [TWO_ROWS[1]];
      return { status: 204, data: '' };
    });
    renderModal({ currentWeeklyHours: 30 });
    await screen.findByText(/Ab 01\.06\.2026 bis heute/);
    expect(screen.getByLabelText('Wochenstunden')).toHaveValue(30);
    fireEvent.click(screen.getByRole('button', { name: 'Löschen' }));
    const dialog = await screen.findByRole('alertdialog', { name: 'Arbeitszeit-Änderung ab 01.06.2026 löschen' });
    const del = within(dialog).getByRole('button', { name: 'Löschen' });
    await waitFor(() => expect(del).not.toBeDisabled());
    fireEvent.click(del);

    expect(await screen.findByText(/Ab 01\.01\.2026 bis heute/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText('Wochenstunden')).toHaveValue(40));
    expect(screen.getByText(/Noch nichts zu speichern/)).toBeInTheDocument();
  });
});

// Gesamtreview B3 (Nachprüfung): ein Tag OHNE „blocks"-Schlüssel ist für den
// Server lesbar (`day.get("blocks", [])` = „keine Blöcke", is_readable_week) —
// die Verlaufszeile kommt also unverändert an. Nur per Hand in der Datenbank
// erzeugbar (Migration 073 und jeder Schreibweg schreiben „blocks" immer).
// Der Dialog liest sie über `blocksOf` (DIE Regel „fehlend = keine Blöcke")
// und stürzt weder beim Öffnen (Vergleich) noch beim Umwandeln ab.
describe('Gesamtreview B3: Tag ohne „blocks"-Schlüssel in einer Verlaufszeile', () => {
  const noKey = (pause: number | null) => ({ pause_minutes: pause }) as unknown as WeekBlocks[number];

  it('neue Blöcke: Dialog öffnet im Block-Modus und vergleicht ohne Scheinänderung', async () => {
    const blocks: WeekBlocks = [day([['08:00', '12:00']]), noKey(0), noKey(0), noKey(0), noKey(0)];
    mockHistory([{
      id: 'c-nokey', effective_from: '2026-03-01', weekly_hours: 4, use_daily_schedule: true,
      hours_monday: 4, hours_tuesday: 0, hours_wednesday: 0, hours_thursday: 0, hours_friday: 0,
      work_days_per_week: 1, blocks,
    }], QUIET);
    renderModal({
      currentWeeklyHours: 4, currentUseDailySchedule: true, currentDayHours: [4, 0, 0, 0, 0],
      currentWorkDays: 1, currentBlocks: [day([['08:00', '12:00']]), NONE, NONE, NONE, NONE],
    });
    await screen.findByText(/Ab 01\.03\.2026 bis heute/);
    expect(screen.getByRole('radio', { name: 'Nach Arbeitsblöcken' })).toBeChecked();
    expect(screen.getByLabelText('Mo Block 1 von')).toHaveValue('08:00');
    expect(screen.queryByLabelText('Di Block 1 von')).not.toBeInTheDocument();
    expect(screen.getByText(/Noch nichts zu speichern/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Speichern/ })).toBeDisabled();
  });

  it('Altfenster: Kasten zeigt die Werte, „In Arbeitszeit-Blöcke umwandeln" übernimmt sie', async () => {
    const blocks: WeekBlocks = [LEGACY_DAY([['07:37', '16:30']]), noKey(null), noKey(null), noKey(null), noKey(null)];
    mockHistory([{ id: 'c-legacy-nokey', effective_from: '2026-01-01', weekly_hours: 40, blocks }], QUIET);
    renderModal({ currentBlocks: blocks });
    await screen.findByText(/Ab 01\.01\.2026 bis heute/);
    const box = screen.getByRole('group', { name: LEGACY_BOX_TITLE });
    expect(within(box).getByText('Mo 07:37–16:30')).toBeInTheDocument();
    expect(screen.getByText(/Noch nichts zu speichern/)).toBeInTheDocument();

    fireEvent.click(within(box).getByRole('button', { name: 'In Arbeitszeit-Blöcke umwandeln' }));
    expect(screen.getByRole('radio', { name: 'Nach Arbeitsblöcken' })).toBeChecked();
    expect(screen.getByLabelText('Mo Block 1 von')).toHaveValue('07:37');
    expect(screen.queryByLabelText('Di Block 1 von')).not.toBeInTheDocument();
  });

  it('Altfenster ohne jeden „blocks"-Schlüssel und ohne Stundenzählung: Dialog öffnet, „Fenster entfernen" vergleicht', async () => {
    const blocks: WeekBlocks = [noKey(null), noKey(null), noKey(null), noKey(null), noKey(null)];
    mockHistory([{ id: 'c-legacy-empty', effective_from: '2026-01-01', weekly_hours: 40, blocks }], QUIET);
    renderModal({ currentBlocks: blocks, trackHours: false });
    await screen.findByText(/Ab 01\.01\.2026 bis heute/);
    const box = screen.getByRole('group', { name: LEGACY_BOX_TITLE });
    fireEvent.click(within(box).getByRole('button', { name: 'Fenster entfernen' }));
    expect(within(box).getByRole('button', { name: 'Fenster behalten' })).toBeInTheDocument();
  });
});

// Gesamtreview 1.20 (Fund 14): bei fester Monatsarbeitszeit (#377 2b) beschriftet
// der Block-Editor die Werte als geplante Anwesenheit — kein Tages-/Wochensoll.
describe('Gesamtreview 1.20 Fund 14: Block-Editor bei fester Monatsarbeitszeit', () => {
  it('zeigt „geplant" statt Tagessoll/Wochensoll und nennt das feste Monats-Soll', async () => {
    mockHistory([ANNA_ROW], QUIET);
    renderModal({ ...ANNA_PROPS, fixedMonthlyTarget: true });
    await screen.findByText(/Ab 01\.03\.2026 bis heute/);
    expect(screen.getByTestId('wh-blocks-day-0')).toHaveTextContent('Gesamtzeit 7:00 h · Pause 0:00 h · geplant 7:00 h');
    expect(screen.getByTestId('wh-blocks-week')).toHaveTextContent('geplant 15:00 h');
    expect(screen.queryByText(/Tagessoll \d|Wochensoll/)).not.toBeInTheDocument();
    expect(screen.getByText(/Bei fester Monatsarbeitszeit sind diese Werte geplante Anwesenheit/)).toBeInTheDocument();
  });

  it('F051/F092: folgt dem Vertrag im Formular, nicht der Prop', async () => {
    mockHistory([ANNA_ROW], QUIET);
    renderModal({
      ...ANNA_PROPS, fixedMonthlyTarget: false,
      currentContract: {
        vacation_days: 18, track_hours: true, milog_working_time_account: true,
        agreed_monthly_hours: 60, use_fixed_monthly_target: false,
      },
    });
    await screen.findByText(/Ab 01\.03\.2026 bis heute/);
    expect(screen.getByTestId('wh-blocks-day-0')).toHaveTextContent('Tagessoll 7:00 h');
    fireEvent.click(document.getElementById('wh-use_fixed_monthly_target')!);
    expect(screen.getByTestId('wh-blocks-day-0')).toHaveTextContent('geplant 7:00 h');
    expect(screen.getByText(/Bei fester Monatsarbeitszeit sind diese Werte geplante Anwesenheit/)).toBeInTheDocument();
  });

  it('Kontrolle: ohne feste Monatsarbeitszeit „Tagessoll"', async () => {
    mockHistory([ANNA_ROW], QUIET);
    renderModal(ANNA_PROPS);
    await screen.findByText(/Ab 01\.03\.2026 bis heute/);
    expect(screen.getByTestId('wh-blocks-day-0')).toHaveTextContent('Tagessoll 7:00 h');
    expect(screen.queryByText(/Bei fester Monatsarbeitszeit/)).not.toBeInTheDocument();
  });
});

// Gesamtreview 1.20 (Fund 14, Nachzug): die Auswirkungs-Box direkt unter dem
// Editor (Anlegen) und im Lösch-Bereich nennt bei fester Monatsarbeitszeit die
// Tageswerte ebenfalls geplante Anwesenheit — sonst stand „geplant 6:30 h" im
// Editor über „Tagessoll je Wochentag: Mo 7:00 h → 6:30 h" in der Box.
describe('Gesamtreview 1.20 Fund 14: Auswirkungs-Box bei fester Monatsarbeitszeit', () => {
  it('Vorschau einer Änderung: „Geplante Anwesenheit je Wochentag"', async () => {
    mockPreview();
    renderModal({ fixedMonthlyTarget: true });
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-06-01' } });
    await flushDebounce();
    const box = await screen.findByRole('status');
    expect(within(box).getByText(/^Geplante Anwesenheit je Wochentag: Mo 8:00 h → 6:00 h/)).toBeInTheDocument();
    expect(within(box).queryByText(/Tagessoll je Wochentag/)).not.toBeInTheDocument();
  });

  it('Kontrolle: ohne feste Monatsarbeitszeit „Tagessoll je Wochentag"', async () => {
    mockPreview();
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-06-01' } });
    await flushDebounce();
    const box = await screen.findByRole('status');
    expect(within(box).getByText(/^Tagessoll je Wochentag: Mo 8:00 h → 6:00 h/)).toBeInTheDocument();
    expect(within(box).queryByText(/Geplante Anwesenheit/)).not.toBeInTheDocument();
  });

  it('Lösch-Vorschau: ebenfalls „Geplante Anwesenheit je Wochentag"', async () => {
    mockHistory([{ id: 'c1', effective_from: '2026-01-01', weekly_hours: 30 }], QUIET);
    renderModal({ currentWeeklyHours: 30, fixedMonthlyTarget: true });
    await screen.findByText(/Ab 01\.01\.2026 bis heute/);
    fireEvent.click(screen.getByRole('button', { name: 'Löschen' }));
    const panel = await screen.findByRole('alertdialog', { name: 'Arbeitszeit-Änderung ab 01.01.2026 löschen' });
    expect(await within(panel).findByText(/^Geplante Anwesenheit je Wochentag: Mo 8:00 h → 6:00 h/)).toBeInTheDocument();
    expect(within(panel).queryByText(/Tagessoll je Wochentag/)).not.toBeInTheDocument();
  });
});

describe('1.21 Teamübersicht: Entwurf vorbelegen (initialBlocks/initialEffectiveFrom)', () => {
  const draft: WeekBlocks = [
    { blocks: [], pause_minutes: 0 },
    { blocks: [{ start: '07:30', end: '13:00' }], pause_minutes: 0 },
    { blocks: [], pause_minutes: 0 },
    { blocks: [{ start: '15:00', end: '18:00' }], pause_minutes: 0 },
    { blocks: [], pause_minutes: 0 },
  ];

  it('öffnet im Block-Modus mit den gezogenen Blöcken und dem Stichtag', async () => {
    renderModal({ initialBlocks: draft, initialEffectiveFrom: '2026-08-03' });
    expect(await screen.findByLabelText('Di Block 1 von')).toHaveValue('07:30');
    expect(screen.getByLabelText('Do Block 1 bis')).toHaveValue('18:00');
    expect(screen.getByLabelText('Gültig ab')).toHaveValue('2026-08-03');
  });

  it('ohne Entwurf bleibt der heutige Stand die Vorgabe', async () => {
    renderModal();
    expect(await screen.findByLabelText('Gültig ab')).toHaveValue('2026-07-26');
    expect(screen.queryByLabelText('Di Block 1 von')).toBeNull();
  });
});

// Teil A, Task 13: Abschnitt „Urlaub und Abrechnung".
const CONTRACT_24_4 = {
  vacation_days: 24, track_hours: true, milog_working_time_account: false,
  agreed_monthly_hours: null, use_fixed_monthly_target: false,
};
const ROW_24_4 = {
  id: 'c-24', effective_from: '2026-01-01', weekly_hours: 32, work_days_per_week: 4, ...CONTRACT_24_4,
};
const PROPS_24_4 = { currentWeeklyHours: 32, currentWorkDays: 4, currentContract: CONTRACT_24_4 };
const entitlementField = () => screen.getByLabelText('Urlaubsanspruch pro Jahr ab diesem Datum');

describe('Teil A Task 13: Urlaub und Abrechnung', () => {
  it('suggests 30 for 24 days from 4 to 5 days', () => expect(suggestEntitlement(24, 4, 5)).toBe(30));
  it('suggests 13,1 for 17,5 days from 4 to 3 days', () => expect(suggestEntitlement(17.5, 4, 3)).toBe(13.1));
  it('no suggestion without work days', () => expect(suggestEntitlement(24, 4, 0)).toBeNull());
  it('no suggestion while the work days stay the same', () => expect(suggestEntitlement(24, 4, 4)).toBeNull());
  it('F129: no suggestion when the old snapshot has no work days', () => expect(suggestEntitlement(24, 0, 5)).toBeNull());
  it('F129: a suggestion above 50 is capped at 50 (never auto-fills an invalid value)', () => {
    expect(suggestEntitlement(24, 2, 5)).toBe(50);
    expect(suggestEntitlement(30, 2, 5)).toBe(50);
  });

  it('auto-follows the suggestion until edited, then offers „Vorschlag übernehmen (30)"', async () => {
    mockHistory([ROW_24_4], QUIET);
    renderModal(PROPS_24_4);
    await screen.findByText(/Ab 01\.01\.2026 bis heute/);
    expect(screen.getByRole('group', { name: 'Urlaub und Abrechnung' })).toBeInTheDocument();
    expect(entitlementField()).toHaveValue(24);
    fireEvent.change(screen.getByLabelText('Arbeitstage pro Woche'), { target: { value: '5' } });
    expect(entitlementField()).toHaveValue(30);
    expect(screen.queryByRole('button', { name: /Vorschlag übernehmen/ })).not.toBeInTheDocument();

    fireEvent.change(entitlementField(), { target: { value: '28' } });
    expect(entitlementField()).toHaveValue(28);
    const link = screen.getByRole('button', { name: 'Vorschlag übernehmen (30)' });
    // Bearbeitet bleibt bearbeitet: ein weiterer Arbeitstag ändert das Feld nicht mehr.
    fireEvent.change(screen.getByLabelText('Arbeitstage pro Woche'), { target: { value: '5' } });
    expect(entitlementField()).toHaveValue(28);
    fireEvent.click(link);
    expect(entitlementField()).toHaveValue(30);
  });

  it('sends the five contract fields in preview and create body', async () => {
    mockHistory([ROW_24_4], QUIET);
    renderModal(PROPS_24_4);
    await screen.findByText(/Ab 01\.01\.2026 bis heute/);
    fireEvent.change(screen.getByLabelText('Arbeitstage pro Woche'), { target: { value: '5' } });
    await flushDebounce();
    const expected = {
      vacation_days: 30, track_hours: true, milog_working_time_account: false,
      agreed_monthly_hours: null, use_fixed_monthly_target: false,
    };
    await waitFor(() => expect(previewPosts().at(-1)?.body).toMatchObject({ work_days_per_week: 5, ...expected }));
    await waitFor(() => expect(screen.getByRole('button', { name: /Speichern/ })).toBeEnabled());
    fireEvent.click(screen.getByRole('button', { name: /Speichern/ }));
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    expect(postMock.mock.calls.at(-1)![1]).toMatchObject(expected);
  });

  it('a pure entitlement change enables Speichern', async () => {
    mockHistory([ROW_24_4], QUIET);
    renderModal(PROPS_24_4);
    await screen.findByText(/Ab 01\.01\.2026 bis heute/);
    await flushDebounce();
    expect(screen.getByText(/Noch nichts zu speichern/)).toBeInTheDocument();
    fireEvent.change(entitlementField(), { target: { value: '25' } });
    expect(screen.queryByText(/Noch nichts zu speichern/)).not.toBeInTheDocument();
    await flushDebounce();
    await waitFor(() => expect(screen.getByRole('button', { name: /Speichern/ })).toBeEnabled());
    expect(previewPosts().at(-1)?.body).toMatchObject({ vacation_days: 25 });
  });

  it('an empty entitlement blocks Speichern with a message and is never sent as null', async () => {
    mockHistory([ROW_24_4], QUIET);
    renderModal(PROPS_24_4);
    await screen.findByText(/Ab 01\.01\.2026 bis heute/);
    fireEvent.change(entitlementField(), { target: { value: '' } });
    expect(screen.getByRole('alert')).toHaveTextContent('Bitte einen Urlaubsanspruch von 0 bis 50 Tagen eintragen.');
    await flushDebounce();
    expect(previewPosts().at(-1)?.body).not.toHaveProperty('vacation_days');
    expect(screen.getByRole('button', { name: /Speichern/ })).toBeDisabled();
  });

  it('history card shows „Urlaub 30 Tage/Jahr" and „ohne Stundenzählung"', async () => {
    mockHistory([
      { id: 'c1', effective_from: '2026-01-01', weekly_hours: 40, ...CONTRACT_24_4, vacation_days: 30, track_hours: false },
      {
        id: 'c2', effective_from: '2026-03-01', weekly_hours: 10, vacation_days: 13.1, track_hours: true,
        milog_working_time_account: true, agreed_monthly_hours: 43.5, use_fixed_monthly_target: true,
      },
    ], QUIET);
    renderModal();
    await screen.findByText(/Ab 01\.03\.2026 bis heute/);
    expect(screen.getByText('Urlaub 30 Tage/Jahr')).toBeInTheDocument();
    expect(screen.getByText('ohne Stundenzählung')).toBeInTheDocument();
    expect(screen.getByText('Urlaub 13,1 Tage/Jahr')).toBeInTheDocument();
    expect(screen.getByText('MiLoG-Arbeitszeitkonto')).toBeInTheDocument();
    expect(screen.getByText('43,5 h/Monat vereinbart')).toBeInTheDocument();
    expect(screen.getByText('festes Monats-Soll')).toBeInTheDocument();
  });

  it('scheduleAt before the first row uses the first row contract', async () => {
    mockHistory([{ ...ROW_24_4, effective_from: '2026-09-01' }], QUIET);
    // Die Props (Rückfall der Stunden) tragen einen anderen Vertrag als die Zeile.
    renderModal({ ...PROPS_24_4, currentContract: { ...CONTRACT_24_4, vacation_days: 30 } });
    await screen.findByText(/Ab 01\.09\.2026 bis heute/);
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-08-01' } });
    expect(entitlementField()).toHaveValue(24);
    expect(screen.getByText(/Noch nichts zu speichern/)).toBeInTheDocument();
  });

  it('unchecking Stundenzählung in block mode keeps the blocks in the body', async () => {
    mockHistory([{ ...ANNA_ROW, ...CONTRACT_24_4 }], QUIET);
    renderModal({ ...ANNA_PROPS, currentContract: CONTRACT_24_4 });
    await screen.findByText(/Ab 01\.03\.2026 bis heute/);
    expect(screen.getByRole('radio', { name: 'Nach Arbeitsblöcken' })).toBeChecked();
    fireEvent.click(screen.getByLabelText(/Stundenzählung aktiv/));
    expect(screen.getByRole('radio', { name: 'Nach Arbeitsblöcken' })).toBeChecked();
    expect(screen.getByLabelText('Mo Block 2 bis')).toHaveValue('18:00');
    expect(screen.getByText(/^Arbeitszeit-Blöcke gespeichert, ohne Wirkung \(keine Stundenzählung\): Mo 08:00/))
      .toBeInTheDocument();
    await flushDebounce();
    await waitFor(() => expect(screen.getByRole('button', { name: /Speichern/ })).toBeEnabled());
    fireEvent.click(screen.getByRole('button', { name: /Speichern/ }));
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    const body = postMock.mock.calls.at(-1)![1] as Record<string, unknown>;
    expect(body).toMatchObject({ track_hours: false });
    expect((body.blocks as WeekBlocks)[0].blocks[1]).toEqual({ start: '15:00', end: '18:00' });
  });
});

// P1.6: Ein Klick auf den TEXT „Rückwirkend ab …" wählte die Option im Browser
// nicht aus. Der Mausdruck auf den (nicht fokussierbaren) Text schob den Fokus
// auf <body>; die Fokusfalle holte ihn auf das zuletzt fokussierte Feld (z. B.
// „Mo Block 2 bis") zurück und scrollte den Dialog dorthin — der Klick landete
// neben dem Label. Mit tabIndex=-1 bleibt der Fokus im Dialog. jsdom hat keine
// Fokusfalle (setup.ts mockt sie), deshalb prüft der Test das Attribut und den
// Textklick; den Browser-Nachweis führt der Bericht (Playwright).
describe('P1.6: Klick auf den Optionstext im Kasten „Verkürzung"', () => {
  it('der Dialog ist selbst fokussierbar (tabIndex -1), damit die Fokusfalle nicht zurückspringt', async () => {
    renderModal();
    const dialog = await screen.findByRole('dialog', { name: /Arbeitszeit/ });
    expect(dialog).toHaveAttribute('tabindex', '-1');
  });

  it('Klick auf den Text wählt „Rückwirkend" und zurück „Ab heute"', async () => {
    mockShortening();
    const region = await enterShortening();
    fireEvent.click(within(region).getByText('Rückwirkend ab 01.06.2026 mit Neuberechnung'));
    expect(within(region).getByRole('radio', { name: /^Rückwirkend ab 01\.06\.2026/ })).toBeChecked();
    fireEvent.click(within(region).getByText(/^Ab heute \(26\.07\.2026\) wirksam/));
    expect(within(region).getByRole('radio', { name: /^Ab heute \(26\.07\.2026\) wirksam/ })).toBeChecked();
  });
});

describe('Plan 2026-11-21 Task 5: Hinweis „Ab erstem Arbeitstag übernehmen"', () => {
  const HINT = /^Vom 01\.10\.2026 \(erster Arbeitstag\) bis zum 19\.11\.2026 gilt noch der Vertrag vom Anlegen \(40,0 Std\/Woche · 5 Tage\/Woche\)\. Soll die heutige Arbeitszeit schon ab dem ersten Arbeitstag gelten\?$/;

  it('Fall A: Hinweis erscheint, Klick setzt das Datum auf den ersten Arbeitstag', async () => {
    vi.setSystemTime(new Date('2026-11-20T12:00:00Z'));
    renderModal({ firstWorkDay: '2026-10-01' });
    await screen.findByText('Keine Änderungen vorhanden');
    expect(await screen.findByText(HINT)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Ab 01.10.2026 übernehmen' }));
    expect((screen.getByLabelText('Gültig ab') as HTMLInputElement).value).toBe('2026-10-01');
    // Am ersten Arbeitstag ist nichts mehr vorzuziehen.
    expect(screen.queryByRole('button', { name: 'Ab 01.10.2026 übernehmen' })).not.toBeInTheDocument();
  });

  it('kein Hinweis ohne ersten Arbeitstag', async () => {
    vi.setSystemTime(new Date('2026-11-20T12:00:00Z'));
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    expect(screen.queryByText(/\(erster Arbeitstag\)/)).not.toBeInTheDocument();
  });

  it('Fall B: gespeicherte Zeile 20.11. (Mo + Di) wird mit ihrem Vertrag ab dem ersten Arbeitstag übernommen', async () => {
    vi.setSystemTime(new Date('2026-11-21T12:00:00Z'));
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) return Promise.resolve(previewResponse());
      return Promise.resolve(historyResponse([
        { id: 'base', effective_from: '2026-10-01', weekly_hours: 40, is_baseline: true, vacation_days: 30 },
        {
          id: 'modi', effective_from: '2026-11-20', weekly_hours: 16, use_daily_schedule: true,
          hours_monday: 8, hours_tuesday: 8, hours_wednesday: 0, hours_thursday: 0, hours_friday: 0,
          work_days_per_week: 2, vacation_days: 12,
        },
      ]));
    });
    renderModal({
      firstWorkDay: '2026-10-01', currentWeeklyHours: 16, currentUseDailySchedule: true,
      currentDayHours: [8, 8, 0, 0, 0], currentWorkDays: 2,
    });
    expect(await screen.findByText(HINT)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Ab 01.10.2026 übernehmen' }));
    expect((screen.getByLabelText('Gültig ab') as HTMLInputElement).value).toBe('2026-10-01');
    expect((screen.getByLabelText('Montag') as HTMLInputElement).value).toBe('8');
    expect((screen.getByLabelText('Mittwoch') as HTMLInputElement).value).toBe('0');
    // Die Vorschau läuft über den vorhandenen Debounce mit dem übernommenen Vertrag.
    await waitFor(() => {
      const last = transport.filter((t) => t.url.includes('/preview')).at(-1);
      expect(last?.body).toMatchObject({
        effective_from: '2026-10-01', use_daily_schedule: true, hours_monday: 8, hours_tuesday: 8,
        hours_wednesday: 0, work_days_per_week: 2, vacation_days: 12,
      });
    });
  });

  it('Fall B: kein Hinweis, solange das Formular schon andere Eingaben trägt (nichts still verwerfen)', async () => {
    vi.setSystemTime(new Date('2026-11-21T12:00:00Z'));
    getMock.mockImplementation((url: string) => {
      if (String(url).includes('/preview')) return Promise.resolve(previewResponse());
      return Promise.resolve(historyResponse([
        { id: 'base', effective_from: '2026-10-01', weekly_hours: 40, is_baseline: true, vacation_days: 30 },
        {
          id: 'modi', effective_from: '2026-11-20', weekly_hours: 16, use_daily_schedule: true,
          hours_monday: 8, hours_tuesday: 8, hours_wednesday: 0, hours_thursday: 0, hours_friday: 0,
          work_days_per_week: 2, vacation_days: 12,
        },
      ]));
    });
    renderModal({
      firstWorkDay: '2026-10-01', currentWeeklyHours: 16, currentUseDailySchedule: true,
      currentDayHours: [8, 8, 0, 0, 0], currentWorkDays: 2,
    });
    expect(await screen.findByText(HINT)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Montag'), { target: { value: '6' } });
    expect(screen.queryByText(HINT)).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Montag'), { target: { value: '8' } });
    expect(screen.getByText(HINT)).toBeInTheDocument();
  });
});

describe('Plan 2026-11-21 Task 6: Anerkennen-Liste im Dialog', () => {
  const RECOG = (id: string, date: string) => ({
    entry_id: id, date, old_start: '07:50:00', old_end: '12:05:00', old_uncredited: 0, old_net: 4.25,
    new_start: '07:50:00', new_end: '07:50:00', new_uncredited: 0, new_net: 0, not_extendable: null,
    recognizable: true, recognized: false, blockless_workday: true, newly_clamped: false,
  });
  const CHANGES = [RECOG('e-wed', '2026-06-03'), RECOG('e-thu', '2026-06-04')];

  // Ohne Auswahl verkürzt die Änderung (beide Einträge fallen auf 0 h); sind
  // beide gewählt, verliert nichts mehr — keine Verkürzung, kein Schutzpaket.
  function mockRecognize() {
    getMock.mockImplementation((url: string, config?: { params?: Record<string, unknown> }) => {
      if (!String(url).includes('/preview')) return Promise.resolve(historyResponse([]));
      const params = config?.params ?? {};
      if (params.effective_from !== '2026-06-01') {
        return Promise.resolve(previewResponse({ ...QUIET, is_shortening: false, shortening_reasons: [] }));
      }
      const ids = (params.recognize_entry_ids as string[] | undefined) ?? [];
      const all = ids.length === 2;
      return Promise.resolve(previewResponse({
        ...SHORTENING,
        affected_time_entries: 2 - ids.length,
        is_shortening: !all,
        shortening_reasons: all ? [] : ['entries'],
        lost_credited_hours: all ? 0 : 8.5,
        time_entry_changes: CHANGES.map((c) => ({ ...c, recognized: ids.includes(c.entry_id) })),
      }));
    });
  }

  async function enterChange() {
    renderModal();
    await screen.findByText('Keine Änderungen vorhanden');
    fireEvent.change(screen.getByLabelText('Gültig ab'), { target: { value: '2026-06-01' } });
    fireEvent.change(screen.getByLabelText('Wochenstunden'), { target: { value: '20' } });
    await flushDebounce();
  }

  it('Vorauswahl beider Einträge: kein Schutzpaket, Knopf „Speichern und 2 Einträge anerkennen", Body mit beiden IDs', async () => {
    mockRecognize();
    await enterChange();
    const submit = await screen.findByRole(
      'button', { name: 'Speichern und 2 Einträge anerkennen' }, { timeout: 3000 },
    );
    await waitFor(() => expect(lastPreviewParams().recognize_entry_ids).toEqual(['e-thu', 'e-wed']));
    expect(screen.getByRole('checkbox', { name: /Mi 03\.06\./ })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: /Do 04\.06\./ })).toBeChecked();
    // Erst die Antwort der Vorschau MIT Auswahl abwarten (vorher steht noch die ohne).
    await waitFor(() => {
      expect(screen.queryByText('Prüfe Auswirkungen…')).not.toBeInTheDocument();
      expect(screen.queryByRole('region', { name: 'Verkürzung' })).not.toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('checkbox', { name: /Auswirkungen geprüft/ }));
    await waitFor(() => expect(submit).toBeEnabled());
    fireEvent.click(submit);
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    const body = postMock.mock.calls.at(-1)![1] as Record<string, unknown>;
    expect(body).toMatchObject({ effective_from: '2026-06-01', weekly_hours: 20 });
    expect(body.recognize_entry_ids).toEqual(['e-thu', 'e-wed']);
    expect(body).not.toHaveProperty('retroactive_reason_type');
  });

  it('Abwählen löst eine neue Vorschau mit leerer Liste aus; die Verkürzung kommt zurück', async () => {
    mockRecognize();
    await enterChange();
    await screen.findByRole('button', { name: 'Speichern und 2 Einträge anerkennen' }, { timeout: 3000 });
    fireEvent.click(screen.getByRole('checkbox', { name: /Mi 03\.06\./ }));
    fireEvent.click(screen.getByRole('checkbox', { name: /Do 04\.06\./ }));
    await flushDebounce();
    await waitFor(() => expect(lastPreviewParams()).toMatchObject({ effective_from: '2026-07-26' }));
    const entered = getMock.mock.calls
      .filter((c) => String(c[0]).includes('/preview') && c[1]?.params?.effective_from === '2026-06-01')
      .at(-1)![1].params as Record<string, unknown>;
    expect(entered.recognize_entry_ids ?? []).toEqual([]);
    expect(await screen.findByRole('region', { name: 'Verkürzung' })).toBeInTheDocument();
    // Die Liste bleibt stehen (sie kommt aus der Vorschau ohne Anerkennen), die Häkchen sind leer.
    expect(screen.getByRole('checkbox', { name: /Mi 03\.06\./ })).not.toBeChecked();
    expect(screen.getByRole('button', { name: 'Speichern' })).toBeInTheDocument();
  });

  it('Option 1 (verlustfrei) sendet keine IDs, der Knopf heißt nur „Speichern"', async () => {
    mockRecognize();
    await enterChange();
    await screen.findByRole('button', { name: 'Speichern und 2 Einträge anerkennen' }, { timeout: 3000 });
    // Einen abwählen → Verkürzung bleibt für den Rest, Standard ist Option 1.
    fireEvent.click(screen.getByRole('checkbox', { name: /Do 04\.06\./ }));
    await screen.findByRole('region', { name: 'Verkürzung' }, { timeout: 3000 });
    const submit = screen.getByRole('button', { name: 'Speichern' });
    await waitFor(() => expect(submit).toBeEnabled());
    fireEvent.click(submit);
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    const body = postMock.mock.calls.at(-1)![1] as Record<string, unknown>;
    expect(body).toMatchObject({ effective_from: '2026-07-26' });
    expect(body).not.toHaveProperty('recognize_entry_ids');
  });
  it('Branch-Review: ein Häkchen in Option 2 wirft die Wahl nicht auf Option 1 zurück', async () => {
    mockRecognize();
    await enterChange();
    await screen.findByRole('button', { name: 'Speichern und 2 Einträge anerkennen' }, { timeout: 3000 });
    fireEvent.click(screen.getByRole('checkbox', { name: /Mi 03\.06\./ }));
    fireEvent.click(screen.getByRole('checkbox', { name: /Do 04\.06\./ }));
    await flushDebounce();
    const region = await screen.findByRole('region', { name: 'Verkürzung' }, { timeout: 3000 });
    fireEvent.click(within(region).getByRole('radio', { name: 'Rückwirkend ab 01.06.2026 mit Neuberechnung' }));
    const wed = screen.getByRole('checkbox', { name: /Mi 03\.06\./ });
    await waitFor(() => expect(wed).toBeEnabled());
    // Ein Eintrag wieder gewählt: es verkürzt weiter, die Wahl bleibt Option 2.
    fireEvent.click(wed);
    await flushDebounce();
    await waitFor(() => expect(lastPreviewParams().recognize_entry_ids).toEqual(['e-wed']));
    await waitFor(() => expect(screen.queryByText('Prüfe Auswirkungen…')).not.toBeInTheDocument());
    const again = await screen.findByRole('region', { name: 'Verkürzung' });
    expect(within(again).getByRole('radio', { name: /^Rückwirkend ab 01\.06\.2026/ })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: /Do 04\.06\./ })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Speichern und 1 Eintrag anerkennen' })).toBeInTheDocument();
  });
  // #580: Misch-Tag am Montag — die Gutschrift der Abwesenheit sinkt nur, solange
  // der Eintrag dieses Tages nicht anerkannt ist. Die Zeile bleibt beim Anhaken stehen.
  it('#580: Misch-Tag steht in der Liste und bleibt beim Anerkennen stehen', async () => {
    const MON = { ...RECOG('e-mon', '2026-06-01'), blockless_workday: false, old_net: 4, new_net: 2 };
    getMock.mockImplementation((url: string, config?: { params?: Record<string, unknown> }) => {
      if (!String(url).includes('/preview')) return Promise.resolve(historyResponse([]));
      const params = config?.params ?? {};
      if (params.effective_from !== '2026-06-01') {
        return Promise.resolve(previewResponse({ ...QUIET, is_shortening: false, shortening_reasons: [] }));
      }
      const ids = (params.recognize_entry_ids as string[] | undefined) ?? [];
      const monFixed = ids.includes('e-mon');
      return Promise.resolve(previewResponse({
        ...SHORTENING,
        is_shortening: true,
        shortening_reasons: monFixed ? ['entries'] : ['entries', 'absence_credit'],
        time_entry_changes: [MON, ...CHANGES].map((c) => ({ ...c, recognized: ids.includes(c.entry_id) })),
        absence_credit_reductions: monFixed ? [] : [{ absence_id: 'a1', date: '2026-06-01', old_hours: 4, new_hours: 2 }],
      }));
    });
    await enterChange();
    const line = 'Mo 01.06.: Gutschrift der Abwesenheit 4:00 h → 2:00 h. '
      + 'Anerkennen Sie den Eintrag dieses Tages, ist die Senkung keine Verkürzung.';
    expect(await screen.findByText(line, {}, { timeout: 3000 })).toBeInTheDocument();
    // Option 1 (verlustfreies Datum) sperrt die Liste — Option 2 wählen.
    const region = await screen.findByRole('region', { name: 'Verkürzung' });
    expect(within(region).getByText(/Abwesenheits-Gutschrift sinkt .*: Mo 01\.06\. 4:00 h → 2:00 h$/)).toBeInTheDocument();
    fireEvent.click(within(region).getByRole('radio', { name: /^Rückwirkend ab/ }));
    const mon = screen.getByRole('checkbox', { name: /Mo 01\.06\..*Misch-Tag/ });
    await waitFor(() => expect(mon).toBeEnabled());
    expect(mon).not.toBeChecked();
    fireEvent.click(mon);
    await flushDebounce();
    await waitFor(() => expect(lastPreviewParams().recognize_entry_ids).toContain('e-mon'));
    await waitFor(() => expect(screen.queryByText('Prüfe Auswirkungen…')).not.toBeInTheDocument());
    // Zeile bleibt (Zahlen der Vorschau ohne Auswahl), jetzt als „wird anerkannt".
    expect(screen.getByText('Mo 01.06.: Gutschrift der Abwesenheit 4:00 h → 2:00 h. '
      + 'Der Eintrag dieses Tages wird anerkannt – die Senkung ist keine Verkürzung.')).toBeInTheDocument();
    expect(screen.queryByText(/Abwesenheits-Gutschrift sinkt/)).not.toBeInTheDocument();
  });

  it('#580: Misch-Tag ohne verlierenden Eintrag zeigt die Liste mit der Erklärung', async () => {
    getMock.mockImplementation((url: string, config?: { params?: Record<string, unknown> }) => {
      if (!String(url).includes('/preview')) return Promise.resolve(historyResponse([]));
      if ((config?.params ?? {}).effective_from !== '2026-06-01') {
        return Promise.resolve(previewResponse({ ...QUIET, is_shortening: false, shortening_reasons: [] }));
      }
      return Promise.resolve(previewResponse({
        ...SHORTENING, shortening_reasons: ['absence_credit'], time_entry_changes: [],
        absence_credit_reductions: [{ absence_id: 'a1', date: '2026-06-01', old_hours: 4, new_hours: 2 }],
      }));
    });
    await enterChange();
    expect(await screen.findByText('Mo 01.06.: Gutschrift der Abwesenheit 4:00 h → 2:00 h. '
      + 'Kein Eintrag dieses Tages lässt sich hier anerkennen – die Senkung zählt als Verkürzung.', {}, { timeout: 3000 }))
      .toBeInTheDocument();
  });
});

describe('#629: Verlaufszeile korrigieren und Hinweis auf unveränderten Urlaub', () => {
  // Kundenfall: 4 → 5 Arbeitstage, der Anspruch blieb bei 24 Tagen.
  const ROW_24_5 = {
    ...ROW_24_4, id: 'c-5', effective_from: '2026-06-01', work_days_per_week: 5, note: 'Aufstockung',
  };
  const open = async (rows: HistoryRow[] = [ROW_24_5, ROW_24_4], overrides: PreviewOverrides = {}) => {
    mockHistory(rows, { ...QUIET, is_retroactive: true, ...overrides });
    renderModal({ ...PROPS_24_4, currentWorkDays: 5 });
    await screen.findByText(/Ab 01\.06\.2026 bis heute/);
  };
  const correct = () => fireEvent.click(screen.getByRole('button', { name: 'Änderung ab 01.06.2026 korrigieren' }));

  it('zeigt den Hinweis nur an der Zeile mit geänderten Arbeitstagen und gleichem Anspruch', async () => {
    await open();
    const hint = screen.getByText(/von 4 auf 5 pro Woche/);
    expect(hint).toHaveTextContent('bleibt bei 24 Tagen');
    // Falsch kann auch die Zeile davor sein (Migration 075 schrieb überall denselben Wert).
    expect(hint).toHaveTextContent('wären es ab hier 30 Tage oder in der Zeile davor 19,2 Tage');
  });

  it('kein Hinweis, wenn der Anspruch mitgeändert wurde', async () => {
    await open([{ ...ROW_24_5, vacation_days: 30 }, ROW_24_4]);
    expect(screen.queryByText(/Bitte prüfen: Die Arbeitstage/)).not.toBeInTheDocument();
  });

  it('entitlementHint: ohne Vorgänger, ohne geänderte Tage und im Wechsel kein Hinweis', () => {
    const row = (work_days_per_week: number, vacation_days = 24, rotation?: unknown) => ({ work_days_per_week, vacation_days, rotation });
    // Hinweis an der jüngsten Zeile eines Verlaufs (ältere zuerst angegeben).
    const hint = (...rows: ReturnType<typeof row>[]) => {
      const dated = rows.map((r, i) => ({ ...r, effective_from: `2026-0${i + 1}-01` }));
      return entitlementHint(dated, dated[dated.length - 1]);
    };
    expect(hint(row(5))).toBeNull();
    expect(hint(row(4), row(4))).toBeNull();
    expect(hint(row(0), row(5))).toBeNull();
    expect(hint(row(4), row(5, 24, { weeks: [] }))).toBeNull();
    expect(hint(row(4), row(5))).toMatch(/30 Tage/);
    // Schon richtig angepasst (30 bei 5 Tagen): falsch ist die Zeile davor.
    expect(hint(row(4, 30), row(5, 30))).toMatch(/in der Zeile davor 24 Tage/);
    // Zeile davor berichtigt, die folgende trägt noch den alten Anspruch.
    expect(hint(row(4), row(5, 30), row(5, 24))).toMatch(/wechselt hier von 30 auf 24 Tage.*bei 4 Arbeitstagen/);
    // Bewusst geänderter Anspruch bei gleichen Arbeitstagen: kein Hinweis.
    expect(hint(row(4), row(5, 30), row(5, 28))).toBeNull();
    expect(hint(row(5, 28), row(5, 30))).toBeNull();
  });

  it('Blöcke einer Zeile ohne Stundenzählung bleiben beim Korrigieren erhalten', async () => {
    mockHistory([{ ...ANNA_ROW, ...CONTRACT_24_4, track_hours: false }], QUIET);
    renderModal({ ...ANNA_PROPS, currentContract: { ...CONTRACT_24_4, track_hours: false } });
    fireEvent.click(await screen.findByRole('button', { name: 'Änderung ab 01.03.2026 korrigieren' }));
    fireEvent.change(entitlementField(), { target: { value: '30' } });
    await flushDebounce();
    await waitFor(() => expect(previewPosts().at(-1)?.body).toMatchObject({ vacation_days: 30, track_hours: false }));
    const sent = previewPosts().at(-1)?.body as Record<string, unknown>;
    expect((sent.blocks as WeekBlocks)[0].blocks[1]).toEqual({ start: '15:00', end: '18:00' });
  });

  it('sendet den geladenen Stand mit und lässt die Notiz der Ausgangszeile leer', async () => {
    await open([{ ...ROW_24_5, revision: 'abc123', is_baseline: true, note: 'Automatisch erfasst' }, ROW_24_4]);
    correct();
    expect(screen.getByLabelText('Notiz (optional)')).toHaveValue('');
    await flushDebounce();
    await waitFor(() => expect(previewPosts().at(-1)?.body).toMatchObject({ replace_change_id: 'c-5', replace_revision: 'abc123' }));
  });

  it('stripReasonPrefix: alter Grund samt Begründung fällt weg, die Notiz bleibt', () => {
    expect(stripReasonPrefix('[Erfassungsfehler korrigiert] war falsch · Aufstockung')).toBe('Aufstockung');
    expect(stripReasonPrefix('[Sonstiges] war falsch')).toBe('');
    expect(stripReasonPrefix('Aufstockung · ab Mai')).toBe('Aufstockung · ab Mai');
  });

  it('lädt die Zeile, schlägt 30 vor und ersetzt sie beim Speichern', async () => {
    await open();
    correct();
    expect(screen.getByRole('heading', { name: 'Änderung ab 01.06.2026 korrigieren' })).toHaveFocus();
    expect(screen.getByLabelText('Gültig ab')).toHaveValue('2026-06-01');
    expect(screen.getByLabelText('Gültig ab')).toBeDisabled();
    expect(screen.getByLabelText('Notiz (optional)')).toHaveValue('Aufstockung');
    // Nie still übernommen: erst der Knopf setzt 30.
    expect(entitlementField()).toHaveValue(24);
    fireEvent.click(screen.getByRole('button', { name: 'Vorschlag übernehmen (30)' }));
    await flushDebounce();
    const expected = { effective_from: '2026-06-01', replace_change_id: 'c-5', vacation_days: 30, work_days_per_week: 5 };
    await waitFor(() => expect(previewPosts().at(-1)?.body).toMatchObject(expected));
    fireEvent.click(await screen.findByRole('checkbox', { name: /Auswirkung/ }));
    fireEvent.click(screen.getByRole('button', { name: /Speichern/ }));
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    expect(postMock.mock.calls.at(-1)![1]).toMatchObject({ ...expected, note: 'Aufstockung' });
    expect(await screen.findByRole('heading', { name: 'Neue Änderung' })).toBeInTheDocument();
  });

  it('Verkürzung ab heute legt eine neue Zeile an, statt die korrigierte zu ersetzen', async () => {
    await open(undefined, { is_shortening: true, earliest_lossless_date: '2026-07-26' });
    correct();
    expect(screen.getByText(/Beim Speichern wird sie ersetzt/)).toBeInTheDocument();
    fireEvent.change(entitlementField(), { target: { value: '20' } });
    await flushDebounce();
    // Der Kasten darf dann nicht mehr „wird ersetzt“ behaupten.
    expect(await screen.findByText(/Zeile ab 01\.06\.2026 stehen.*neue Zeile ab 26\.07\.2026/)).toBeInTheDocument();
    expect(screen.queryByText(/Beim Speichern wird sie ersetzt/)).not.toBeInTheDocument();
    await waitFor(() => expect(previewPosts().at(-1)?.body).toMatchObject({ effective_from: '2026-07-26', vacation_days: 20 }));
    expect(previewPosts().at(-1)?.body).not.toHaveProperty('replace_change_id');
  });

  it('auch eine reine Notizkorrektur lässt sich speichern', async () => {
    await open();
    correct();
    await flushDebounce();
    expect(screen.getByText(/Noch nichts zu speichern/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Notiz (optional)'), { target: { value: 'Aufstockung auf 5 Tage' } });
    expect(screen.queryByText(/Noch nichts zu speichern/)).not.toBeInTheDocument();
    fireEvent.click(await screen.findByRole('checkbox', { name: /Auswirkung/ }));
    fireEvent.click(screen.getByRole('button', { name: /Speichern/ }));
    await waitFor(() => expect(postMock).toHaveBeenCalled());
    expect(postMock.mock.calls.at(-1)![1]).toMatchObject({ replace_change_id: 'c-5', note: 'Aufstockung auf 5 Tage' });
  });

  it('„Korrektur abbrechen" stellt das leere Formular wieder her', async () => {
    await open();
    correct();
    fireEvent.click(screen.getByRole('button', { name: 'Korrektur abbrechen' }));
    expect(screen.getByRole('heading', { name: 'Neue Änderung' })).toHaveFocus();
    expect(screen.getByLabelText('Gültig ab')).toHaveValue('2026-07-26');
    expect(screen.getByLabelText('Gültig ab')).toBeEnabled();
    await flushDebounce();
    expect(previewPosts().at(-1)?.body).not.toHaveProperty('replace_change_id');
  });
});
