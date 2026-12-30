import { act, render, screen, within, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import AdminDashboard from './AdminDashboard';
import { httpError, MAX_HOURS_FIELD, MAX_HOURS_MISSING, REASON } from '../../test/maxHours';

const getMock = vi.fn();
const postMock = vi.fn();
const putMock = vi.fn();
const deleteMock = vi.fn();
const toastError = vi.fn();
vi.mock('../../api/client', () => ({
  default: {
    get: (...args: unknown[]) => getMock(...args),
    post: (...args: unknown[]) => postMock(...args),
    put: (...args: unknown[]) => putMock(...args),
    delete: (...args: unknown[]) => deleteMock(...args),
  },
  // authStore.ts pulls these named exports in transitively (pattern from Users.test.tsx).
  setAccessToken: vi.fn(),
  getAccessToken: vi.fn(),
  setImpersonating: vi.fn(),
  tryRefreshSession: vi.fn(),
}));

vi.mock('../../contexts/ToastContext', () => ({
  useToast: () => ({ error: (...a: unknown[]) => toastError(...a), success: vi.fn(), info: vi.fn(), warning: vi.fn() }),
}));

function yearlyRow(id: string, first: string, last: string, remaining: number, warn: boolean) {
  return {
    user_id: id, first_name: first, last_name: last,
    vacation_days: 10, remaining_vacation_days: remaining,
    sick_days: 0, training_days: 0, other_days: 0, overtime_comp_days: 0,
    overtime_year: 0, total_days: 10,
    has_year_end_warning: warn,
  };
}

function mockEndpoints(yearly: unknown[]) {
  getMock.mockImplementation((url: string) => {
    if (url.startsWith('/admin/reports/yearly-absences')) return Promise.resolve({ data: yearly });
    if (url.startsWith('/admin/reports/')) return Promise.resolve({ data: [] });
    return Promise.resolve({ data: null });
  });
}

beforeEach(() => {
  getMock.mockReset();
  toastError.mockReset();
  postMock.mockReset();
  postMock.mockResolvedValue({ data: {} });
  putMock.mockReset();
  putMock.mockResolvedValue({ data: { warnings: [] } });
  deleteMock.mockReset();
  deleteMock.mockResolvedValue({ data: {} });
  // Nur Date faken (Q4 des laufenden Jahres) — echte Timer für findBy/waitFor.
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-10-15T10:00:00'));
});

afterEach(() => {
  vi.useRealTimers();
});

// #501: Die plakative Jahresend-Warnung listete JEDEN Rest > 0 — Teilzeitkräfte
// mit 0,3 / 0,5 Tagen landeten im Banner, obwohl diese Bruchteile ins Folgejahr
// wandern und dort zu ganzen Tagen zusammengelegt werden. Die Entscheidung trifft
// jetzt der Server (has_year_end_warning, ab 1,0 Tagen — dieselbe Regel wie im
// Mitarbeiter-Dashboard), das Frontend filtert nicht mehr selbst.
describe('AdminDashboard Jahresend-Warnung (#501)', () => {
  it('nennt nur Mitarbeitende, für die der Server warnt (ab 1,0 Tagen)', async () => {
    mockEndpoints([
      yearlyRow('u1', 'Annika', 'Geier', 0.5, false),
      yearlyRow('u2', 'Aura', 'Haiser', 1.0, true),
      yearlyRow('u3', 'Nadja', 'Jacob', 3.5, true),
    ]);
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);

    const heading = await screen.findByText(/Jahresend-Warnung: Offene Urlaubstage/);
    const banner = heading.closest('div')!;
    expect(within(banner).getByText(/Aura Haiser/)).toBeInTheDocument();
    expect(within(banner).getByText(/Nadja Jacob/)).toBeInTheDocument();
    expect(within(banner).queryByText(/Annika Geier/)).not.toBeInTheDocument();
  });

  it('zeigt keinen Banner, wenn nur Bruchteile offen sind', async () => {
    mockEndpoints([
      yearlyRow('u1', 'Annika', 'Geier', 0.5, false),
      yearlyRow('u4', 'Larisa', 'Suciu', 0.3, false),
    ]);
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);

    // Jahresübersicht ist geladen (Name steht in der Tabelle) …
    expect((await screen.findAllByText(/Larisa/)).length).toBeGreaterThan(0);
    // … aber kein Banner.
    expect(screen.queryByText(/Jahresend-Warnung/)).not.toBeInTheDocument();
  });
});

// Gesamtreview 1.20 B5 (#501): Der Banner nannte hart „bis 31.03.{Jahr+1}" —
// eine individuelle Verfallsfrist (users.vacation_carryover_deadline) kam nie an,
// obwohl das Mitarbeiter-Dashboard sie zeigt. Das Datum liefert jetzt der Server
// je Person (carryover_deadline). Die Resttage standen mit Punkt da („3.5 Tage").
describe('AdminDashboard Jahresend-Warnung: Verfallsdatum und Zahlformat (Gesamtreview B5)', () => {
  const withDeadline = (row: ReturnType<typeof yearlyRow>, deadline: string | null) => ({
    ...row, carryover_deadline: deadline,
  });

  async function banner() {
    const heading = await screen.findByText(/Jahresend-Warnung: Offene Urlaubstage/);
    return heading.closest('div')!;
  }

  it('nennt das gemeinsame Verfallsdatum aus den Daten und die Resttage mit Komma', async () => {
    mockEndpoints([
      withDeadline(yearlyRow('u2', 'Aura', 'Haiser', 1.0, true), '2027-03-31'),
      withDeadline(yearlyRow('u3', 'Nadja', 'Jacob', 3.5, true), '2027-03-31'),
    ]);
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);

    const b = await banner();
    expect(within(b).getByText(/noch offene Urlaubstage\. Frist: 31\.03\.2027\. PraxisZeit streicht sie nicht automatisch\./)).toBeInTheDocument();
    expect(within(b).getByText('Aura Haiser: 1 Tag')).toBeInTheDocument();
    expect(within(b).getByText('Nadja Jacob: 3,5 Tage')).toBeInTheDocument();
    expect(within(b).queryByText(/3\.5/)).not.toBeInTheDocument();
  });

  it('nennt eine individuelle Frist statt des 31.03.', async () => {
    mockEndpoints([withDeadline(yearlyRow('u3', 'Nadja', 'Jacob', 3.5, true), '2027-06-30')]);
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);

    const b = await banner();
    expect(within(b).getByText(/Frist: 30\.06\.2027\./)).toBeInTheDocument();
    expect(within(b).queryByText(/31\.03\./)).not.toBeInTheDocument();
  });

  it('nennt bei unterschiedlichen Fristen das Datum je Person', async () => {
    mockEndpoints([
      withDeadline(yearlyRow('u2', 'Aura', 'Haiser', 1.0, true), '2027-03-31'),
      withDeadline(yearlyRow('u3', 'Nadja', 'Jacob', 3.5, true), '2027-06-30'),
    ]);
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);

    const b = await banner();
    expect(within(b).getByText(/Die Frist steht je Person dabei\./)).toBeInTheDocument();
    expect(within(b).getByText('Aura Haiser: 1 Tag (bis 31.03.2027)')).toBeInTheDocument();
    expect(within(b).getByText('Nadja Jacob: 3,5 Tage (bis 30.06.2027)')).toBeInTheDocument();
  });

  // #627: null = keine Frist; ein fehlendes Feld (älterer Server) bleibt der 31.03.
  it('sagt ohne Frist, dass keine eingestellt ist, und verlinkt die Einstellung', async () => {
    mockEndpoints([withDeadline(yearlyRow('u3', 'Nadja', 'Jacob', 3.5, true), null)]);
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);

    const b = await banner();
    expect(within(b).getByText(/Es ist keine Frist eingestellt\./)).toBeInTheDocument();
    expect(within(b).getByRole('link', { name: 'Frist einstellen' }))
      .toHaveAttribute('href', '/admin/settings#resturlaub-frist');
    expect(b).not.toHaveTextContent(/verfallen|31\.03\./);
  });

  it('nennt gemischt mit und ohne Frist die Angabe je Person', async () => {
    mockEndpoints([
      withDeadline(yearlyRow('u2', 'Aura', 'Haiser', 1.0, true), null),
      withDeadline(yearlyRow('u3', 'Nadja', 'Jacob', 3.5, true), '2027-06-30'),
    ]);
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);

    const b = await banner();
    expect(within(b).getByText('Aura Haiser: 1 Tag (ohne Frist)')).toBeInTheDocument();
    expect(within(b).getByText('Nadja Jacob: 3,5 Tage (bis 30.06.2027)')).toBeInTheDocument();
  });
});

// Review F3 (#501): Seit der Banner allein am Server-Flag hängt, darf er beim
// Umschalten des Jahres nicht mit der Liste des VORHERIGEN Jahres stehen bleiben —
// weder solange die neue Anfrage läuft noch wenn sie scheitert. Sonst stünden die
// Namen aus 2026 unter „Frist: 31.03.2026" für das gewählte Jahr 2025.
describe('AdminDashboard Jahresend-Warnung beim Jahreswechsel (#501, Review F3)', () => {
  function mockWithYear(onOtherYear: () => Promise<unknown>) {
    getMock.mockImplementation((url: string) => {
      if (url.startsWith('/admin/reports/yearly-absences')) {
        if (url.includes('year=2026')) {
          return Promise.resolve({ data: [yearlyRow('u2', 'Aura', 'Haiser', 3.0, true)] });
        }
        return onOtherYear();
      }
      if (url.startsWith('/admin/reports/')) return Promise.resolve({ data: [] });
      return Promise.resolve({ data: null });
    });
  }

  it('blendet den Banner aus, solange die Anfrage für das neue Jahr läuft', async () => {
    mockWithYear(() => new Promise(() => {})); // hängt
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    await screen.findByText(/Jahresend-Warnung: Offene Urlaubstage/);

    fireEvent.change(screen.getByLabelText('Jahr'), { target: { value: '2025' } });

    await waitFor(() =>
      expect(getMock).toHaveBeenCalledWith(expect.stringContaining('yearly-absences?year=2025')),
    );
    expect(screen.queryByText(/Jahresend-Warnung/)).not.toBeInTheDocument();
  });

  it('blendet den Banner aus, wenn die Anfrage für das neue Jahr scheitert', async () => {
    mockWithYear(() => Promise.reject(new Error('500')));
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    await screen.findByText(/Jahresend-Warnung: Offene Urlaubstage/);

    fireEvent.change(screen.getByLabelText('Jahr'), { target: { value: '2025' } });

    await waitFor(() =>
      expect(getMock).toHaveBeenCalledWith(expect.stringMatching(/yearly-absences\?year=2025$/)),
    );
    await waitFor(() => expect(screen.queryByText(/Jahresend-Warnung/)).not.toBeInTheDocument());
  });
});

// Spec 13.3 / Review Task 15: „Anerkennen" ändert Ist und Saldo des Monats und über
// get_ytd_summary auch „Überstunden Jahr" der Jahresübersicht. Nach dem Anerkennen
// müssen deshalb dieselben Flächen nachladen wie nach Speichern/Löschen (C-2) —
// und die Kacheln im Detail-Modal, die sonst auf der angeklickten Zeile stehen
// bleiben (detailSummary), dürfen nicht den Wert von vor dem Anerkennen zeigen.
describe('AdminDashboard Anerkennen im Detail-Modal (Spec 13.3)', () => {
  const K7 = {
    id: 'e1', date: '2026-10-05', start_time: '07:45:00', end_time: '18:15:00',
    raw_start_time: '07:00:00', raw_end_time: '19:00:00', break_minutes: 0, note: '',
    uncredited_minutes: 150, not_credited_minutes: 240, auto_closed: false,
  };

  function monthlyRow(actual: number) {
    return {
      user_id: 'u1', first_name: 'Anna', last_name: 'Kern', weekly_hours: 40,
      target_hours: 160, actual_hours: actual, balance: actual - 160, overtime_cumulative: actual - 160,
      vacation_used_hours: 0, vacation_used_days: 0, sick_hours: 0, sick_days: 0,
    };
  }

  function mockCreditFlow() {
    let state: 'offen' | 'anerkannt' | 'geloescht' = 'offen';
    postMock.mockImplementation((url: string) => {
      if (url === '/admin/time-entries/e1/credit-override') state = 'anerkannt';
      return Promise.resolve({ data: { warnings: [] } });
    });
    deleteMock.mockImplementation((url: string) => {
      if (url === '/admin/time-entries/e1') state = 'geloescht';
      return Promise.resolve({ data: {} });
    });
    const monthActual = () => ({ offen: 160, anerkannt: 164, geloescht: 152 })[state];
    getMock.mockImplementation((url: string) => {
      if (url.startsWith('/admin/reports/yearly-absences')) {
        return Promise.resolve({ data: [{ ...yearlyRow('u1', 'Anna', 'Kern', 5, false), overtime_year: monthActual() - 160 }] });
      }
      if (url.startsWith('/admin/reports/monthly')) {
        return Promise.resolve({ data: [monthlyRow(monthActual())] });
      }
      if (url.startsWith('/admin/reports/weekly')) {
        // Wochenzahlen — das Modal zeigt trotzdem die Monatszeile (#329).
        const actual = monthActual() - 120;
        return Promise.resolve({ data: [{ ...monthlyRow(actual), target_hours: 40, balance: actual - 40 }] });
      }
      if (url.startsWith('/admin/users/')) {
        return Promise.resolve({ data: { id: 'u1', username: 'akern', email: null, role: 'employee', vacation_days: 30, track_hours: true } });
      }
      if (url === '/time-entries') {
        if (state === 'geloescht') return Promise.resolve({ data: [] });
        return Promise.resolve({ data: [{ ...K7, net_hours: state === 'anerkannt' ? 12 : 8, credit_override: state === 'anerkannt' }] });
      }
      if (url === '/absences') {
        // Misch-Tag (F1): Anerkennen gleicht die Krank-Gutschrift am selben Tag an.
        return Promise.resolve({ data: [{ id: 'a1', date: '2026-10-05', type: 'sick', hours: state === 'anerkannt' ? 4 : 5.25, note: '' }] });
      }
      return Promise.resolve({ data: [] });
    });
  }

  async function openDetail() {
    mockCreditFlow();
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    fireEvent.click((await screen.findAllByRole('button', { name: 'Details für Kern, Anna anzeigen' }))[0]);
    const dialog = await screen.findByRole('dialog');
    await within(dialog).findByRole('button', { name: 'Anerkennen' });
    return dialog;
  }

  async function credit(dialog: HTMLElement) {
    fireEvent.click(within(dialog).getByRole('button', { name: 'Anerkennen' }));
    fireEvent.click(screen.getByRole('button', { name: 'Zeit anerkennen' }));
    await waitFor(() => expect(postMock).toHaveBeenCalledWith('/admin/time-entries/e1/credit-override'));
    // Der Bestätigungsdialog liegt im Portal; der Klick darf das Detail-Modal
    // nicht über dessen Overlay (onClick=closeDetail) schließen.
    expect(dialog).toBeInTheDocument();
  }

  const card = (dialog: HTMLElement, label: string) =>
    within(dialog).getByText(label, { selector: 'p' }).nextElementSibling?.textContent;

  afterEach(() => {
    try { localStorage.removeItem('adminDashboardViewMode'); } catch { /* jsdom */ }
  });

  it('lädt die Jahresübersicht nach („Überstunden Jahr")', async () => {
    const yearlyCalls = () => getMock.mock.calls.filter((c) => String(c[0]).includes('yearly-absences')).length;
    const dialog = await openDetail();
    const before = yearlyCalls();
    await credit(dialog);
    await waitFor(() => expect(yearlyCalls()).toBeGreaterThan(before));
  });

  // Gesamtreview 1.20 (Nachzug Fund 1): Anerkennen ändert auch die Stunden einer
  // Abwesenheit am selben Tag — die Liste im Modal muss nachladen, sonst steht dort
  // weiter „Krank 5:15 h", während das Protokoll daneben schon 4,0 h nennt.
  it('lädt die Abwesenheitsliste nach (angeglichene Gutschrift am Misch-Tag)', async () => {
    const dialog = await openDetail();
    await within(dialog).findByText('5:15 h');
    await credit(dialog);
    await within(dialog).findByText('4:00 h');
    expect(within(dialog).queryByText('5:15 h')).not.toBeInTheDocument();
  });

  it('zeigt Ist und Saldo der Detail-Kacheln nach dem Anerkennen neu (Monatsansicht)', async () => {
    const dialog = await openDetail();
    expect(card(dialog, 'Ist')).toBe('160:00');
    await credit(dialog);
    await waitFor(() => expect(card(dialog, 'Ist')).toBe('164:00'));
    expect(card(dialog, 'Saldo')).toBe('+4:00');
  });

  it('zeigt Ist und Saldo der Detail-Kacheln nach dem Anerkennen neu (Wochenansicht)', async () => {
    localStorage.setItem('adminDashboardViewMode', 'week');
    const dialog = await openDetail();
    await waitFor(() => expect(card(dialog, 'Ist')).toBe('160:00'));
    await credit(dialog);
    await waitFor(() => expect(card(dialog, 'Ist')).toBe('164:00'));
    expect(card(dialog, 'Saldo')).toBe('+4:00');
  });

  // P18, Entschieden 2026-10-11 (Produktinhaber): ein echtes Ende 23:59 ist bei
  // einem automatisch geschlossenen Eintrag eintragbar — der Server wertet jedes
  // Ende außer dem gespeicherten wirksamen als Korrektur. Voraussetzung: das
  // Bearbeiten-Formular legt das WIRKSAME Ende ins Feld, nie das Rohende 23:59
  // (auch über die §4-Rückfrage submitWithBreakWaiver geht derselbe Wert).
  it('Bearbeiten eines automatisch geschlossenen Eintrags: „Bis" = wirksames Ende, PUT schickt 18:15', async () => {
    mockCreditFlow();
    const autoClosed = {
      ...K7, start_time: '08:00:00', raw_start_time: null, raw_end_time: '23:59:00',
      not_credited_minutes: 150, auto_closed: true, net_hours: 7.75, credit_override: false,
    };
    const base = getMock.getMockImplementation()!;
    getMock.mockImplementation((url: string) => (
      url === '/time-entries' ? Promise.resolve({ data: [autoClosed] }) : base(url)
    ));
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    fireEvent.click((await screen.findAllByRole('button', { name: 'Details für Kern, Anna anzeigen' }))[0]);
    const dialog = await screen.findByRole('dialog');
    fireEvent.click(await within(dialog).findByRole('button', { name: 'Eintrag vom 05.10.2026 bearbeiten' }));
    expect((within(dialog).getByLabelText('Bis (Uhrzeit)') as HTMLInputElement).value).toBe('18:15');
    fireEvent.click(within(dialog).getByRole('button', { name: 'Speichern' }));
    await waitFor(() => expect(putMock).toHaveBeenCalledWith(
      '/admin/time-entries/e1', expect.objectContaining({ start_time: '08:00', end_time: '18:15' }),
    ));
  });

  it('mehr als 10 Stunden: fragt nach und speichert mit Begründung', async () => {
    const dialog = await openDetail();
    putMock.mockReset();
    putMock.mockRejectedValueOnce(httpError(422, MAX_HOURS_MISSING)).mockResolvedValue({ data: { warnings: [] } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Eintrag vom 05.10.2026 bearbeiten' }));
    expect(screen.queryByLabelText(MAX_HOURS_FIELD)).not.toBeInTheDocument(); // Tag: 8 h angerechnet
    fireEvent.click(within(dialog).getByRole('button', { name: 'Speichern' }));
    fireEvent.change(await screen.findByLabelText(MAX_HOURS_FIELD), { target: { value: REASON } });
    fireEvent.click(screen.getByRole('button', { name: 'Mit Begründung speichern' }));
    await waitFor(() => expect(putMock).toHaveBeenLastCalledWith('/admin/time-entries/e1',
      expect.objectContaining({ max_hours_exception_reason: REASON })));
    expect(dialog).toBeInTheDocument();
  });

  it('Tag über 10 Stunden: Begründung im Bearbeiten-Formular nachtragen', async () => {
    const dialog = await openDetail();
    await credit(dialog); // 12 h angerechnet
    await waitFor(() => expect(card(dialog, 'Ist')).toBe('164:00'));
    putMock.mockReset();
    putMock.mockResolvedValue({ data: { warnings: [] } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Eintrag vom 05.10.2026 bearbeiten' }));
    const field = await within(dialog).findByLabelText(MAX_HOURS_FIELD);
    fireEvent.change(field, { target: { value: 'kurz' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Speichern' }));
    expect(field).toHaveAccessibleDescription(/zu kurz/);
    expect(putMock).not.toHaveBeenCalled();
    fireEvent.change(field, { target: { value: REASON } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Speichern' }));
    await waitFor(() => expect(putMock).toHaveBeenCalledWith('/admin/time-entries/e1',
      expect.objectContaining({ max_hours_exception_reason: REASON })));
  });

  it('Löschen aktualisiert die Detail-Kacheln ebenfalls (gleicher Pfad wie Anerkennen)', async () => {
    const dialog = await openDetail();
    fireEvent.click(within(dialog).getByRole('button', { name: 'Eintrag vom 05.10.2026 löschen' }));
    fireEvent.click(screen.getByRole('button', { name: 'Löschen' }));
    await waitFor(() => expect(deleteMock).toHaveBeenCalledWith('/admin/time-entries/e1'));
    await waitFor(() => expect(card(dialog, 'Ist')).toBe('152:00'));
    expect(card(dialog, 'Saldo')).toBe('-8:00');
  });
});

// Gesamtreview PR2 (Fund 6): das Änderungsprotokoll im Detail-Modal zeigt
// dieselben Zeilen wie admin/AuditLog.tsx — mit denselben Quellen-Labels
// (constants/auditSources.ts), nicht nur „(Antrag)".
// Gesamtreview 1.20 (Fund 21): das Label steht wie in AuditLog.tsx hinter
// „ | " statt in Klammern — „Neukappung (Arbeitszeit-Änderung)" trägt selbst
// eine Klammer, sonst stünde „(Neukappung (Arbeitszeit-Änderung))" da.
describe('AdminDashboard Änderungsprotokoll im Detail-Modal: Quellen-Labels', () => {
  function log(id: string, source: string) {
    return {
      id, action: 'update', source, created_at: '2026-10-05T10:00:00',
      changed_by_first_name: 'Ada', changed_by_last_name: 'Admin',
      old_date: '2026-10-05', new_date: '2026-10-05',
      old_start_time: '07:45:00', old_end_time: '18:15:00',
      new_start_time: '07:00:00', new_end_time: '19:00:00',
      old_break_minutes: 0, new_break_minutes: 0, old_note: null, new_note: null,
    };
  }

  it('nennt „Anrechnung anerkannt", „Antrag" und lässt „manual" ohne Zusatz', async () => {
    getMock.mockImplementation((url: string) => {
      if (url.startsWith('/admin/reports/yearly-absences')) {
        return Promise.resolve({ data: [yearlyRow('u1', 'Anna', 'Kern', 5, false)] });
      }
      if (url.startsWith('/admin/reports/monthly')) {
        return Promise.resolve({ data: [{
          user_id: 'u1', first_name: 'Anna', last_name: 'Kern', weekly_hours: 40,
          target_hours: 160, actual_hours: 160, balance: 0, overtime_cumulative: 0,
          vacation_used_hours: 0, vacation_used_days: 0, sick_hours: 0, sick_days: 0,
        }] });
      }
      if (url.startsWith('/admin/audit-log')) {
        return Promise.resolve({ data: [
          log('l1', 'credit_override'), log('l2', 'change_request'), log('l3', 'manual'),
          log('l4', 'wh_reclamp'),
        ] });
      }
      if (url.startsWith('/admin/users/')) {
        return Promise.resolve({ data: { id: 'u1', username: 'akern', role: 'employee', vacation_days: 30, track_hours: true } });
      }
      return Promise.resolve({ data: [] });
    });
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    fireEvent.click((await screen.findAllByRole('button', { name: 'Details für Kern, Anna anzeigen' }))[0]);
    const dialog = await screen.findByRole('dialog');
    await within(dialog).findByText('Änderungsprotokoll (4)');
    const lines = within(dialog).getAllByText(/\| Ada Admin/).map((el) => el.textContent);
    expect(lines).toEqual([
      '05.10. 10:00 | Ada Admin | Anrechnung anerkannt',
      '05.10. 10:00 | Ada Admin | Antrag',
      '05.10. 10:00 | Ada Admin',
      '05.10. 10:00 | Ada Admin | Neukappung (Arbeitszeit-Änderung)',
    ]);
  });
});

describe('Gesamtreview PR3: Wochenstunden im deutschen Zahlenformat', () => {
  it('Tabelle, Mobilkarte und Detail-Modal zeigen 39,58 statt der rohen JS-Zahl 39.58', async () => {
    // Blöcke leiten Wochenstunden mit zwei Nachkommastellen ab (Spec 4.1) —
    // Benutzerliste, Formular, Dialog und Exporte schreiben sie mit Komma.
    getMock.mockImplementation((url: string) => {
      if (url.startsWith('/admin/reports/monthly')) {
        return Promise.resolve({ data: [{
          user_id: 'u1', first_name: 'Anna', last_name: 'Kern', weekly_hours: 39.58,
          target_hours: 160, actual_hours: 160, balance: 0, overtime_cumulative: 0,
          vacation_used_hours: 0, vacation_used_days: 0, sick_hours: 0, sick_days: 0,
        }] });
      }
      if (url.startsWith('/admin/reports/')) return Promise.resolve({ data: [] });
      if (url.startsWith('/admin/users/')) {
        return Promise.resolve({ data: { id: 'u1', username: 'akern', email: null, role: 'employee', vacation_days: 30, track_hours: true } });
      }
      return Promise.resolve({ data: [] });
    });
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    const rows = await screen.findAllByRole('button', { name: 'Details für Kern, Anna anzeigen' });
    expect(screen.getByText('39,58')).toBeInTheDocument(); // Tabelle
    expect(screen.getByText('39,58 Std./Woche')).toBeInTheDocument(); // Mobilkarte
    fireEvent.click(rows[0]);
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('39,58 Std.')).toBeInTheDocument();
    expect(screen.queryByText(/39\.58/)).not.toBeInTheDocument();
  });
});

describe('AdminDashboard Jahresabschluss löschen: Wortlaut (Teil A)', () => {
  it('sagt, dass von Hand eingetragene Übernahmen erhalten bleiben', async () => {
    mockEndpoints([]);
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    fireEvent.click(await screen.findByTitle(/Jahresabschluss 2026 löschen/));
    expect(await screen.findByText(/Von Hand eingetragene Übernahmen für 2027 bleiben erhalten\./)).toBeInTheDocument();
    expect(screen.queryByText(/gehen ebenfalls verloren/)).not.toBeInTheDocument();
  });
});

describe('AdminDashboard Monatsname (P1.3)', () => {
  it('Kachel „Monat" und Detail-Kopf nennen den Monat deutsch', async () => {
    getMock.mockImplementation((url: string) => {
      if (url.startsWith('/admin/reports/monthly')) {
        return Promise.resolve({ data: [{
          user_id: 'u1', first_name: 'Anna', last_name: 'Kern', weekly_hours: 40,
          target_hours: 160, actual_hours: 160, balance: 0, overtime_cumulative: 0,
          vacation_used_hours: 0, vacation_used_days: 0, sick_hours: 0, sick_days: 0,
        }] });
      }
      if (url.startsWith('/admin/reports/')) return Promise.resolve({ data: [] });
      return Promise.resolve({ data: [] });
    });
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    expect(await screen.findByText('Oktober 2026', { selector: 'p' })).toBeInTheDocument();
    expect(screen.queryByText(/October/)).toBeNull();
    fireEvent.click((await screen.findAllByRole('button', { name: 'Details für Kern, Anna anzeigen' }))[0]);
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Oktober 2026 - Details')).toBeInTheDocument();
  });
});

// P4.3: Jahresübersicht — Tage mit deutschem Komma, nie „10.0 Tage".
describe('AdminDashboard Jahresübersicht: Tage mit Komma (P4.3)', () => {
  it('zeigt Tageszahlen mit Komma', async () => {
    mockEndpoints([yearlyRow('u2', 'Aura', 'Haiser', 3.5, false)]);
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    await screen.findAllByText(/Haiser/);
    expect((await screen.findAllByText('10,0 Tage')).length).toBeGreaterThan(0);
    expect(screen.queryAllByText(/\d\.\d Tage/)).toHaveLength(0);
  });
});

// Jahresabschluss: das Jahr wird im Dialog gewählt, nie aus der Jahresübersicht übernommen.
describe('AdminDashboard Jahresabschluss-Dialog', () => {
  const preview = (year: number, over = {}) => ({
    data: { year, next_year: year + 1, is_open_year: false, manual_carryover_count: 0, closing_carryover_count: 0, ...over },
  });
  const openDialog = async (previews: (url: string) => Promise<unknown> | undefined) => {
    getMock.mockImplementation((url: string) => previews(url)
      ?? Promise.resolve({ data: url.startsWith('/admin/reports/') ? [] : null }));
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    fireEvent.click(await screen.findByTitle('Jahresabschluss erstellen'));
    return screen.findByRole('dialog', { name: 'Jahresabschluss erstellen' });
  };
  const choose = (dialog: HTMLElement, year: string) =>
    fireEvent.change(within(dialog).getByLabelText('Welches Jahr abschließen?'), { target: { value: year } });

  it('ohne gewähltes Jahr geht nichts; keine Vorauswahl', async () => {
    const dialog = await openDialog(() => undefined);
    expect(within(dialog).getByLabelText('Welches Jahr abschließen?')).toHaveValue('');
    expect(within(dialog).getByRole('button', { name: 'Jahresabschluss erstellen' })).toBeDisabled();
    expect(getMock.mock.calls.some(([url]) => String(url).includes('year-closing'))).toBe(false);
  });

  it('warnt beim laufenden Jahr, nennt den alten Abschluss und bestätigt mit confirm_open_year', async () => {
    const dialog = await openDialog((url) => url.startsWith('/admin/year-closing/2026/preview')
      ? Promise.resolve(preview(2026, { is_open_year: true, manual_carryover_count: 2, closing_carryover_count: 6 })) : undefined);
    choose(dialog, '2026');
    await within(dialog).findByText(/2026 ist noch nicht zu Ende/);
    expect(dialog.textContent).toMatch(/6 Übernahmen\)\. Der neue ersetzt ihn vollständig/);
    expect(dialog.textContent).toMatch(/2 Übernahmen von Hand/);
    const reports = () => getMock.mock.calls.filter(([url]) => String(url).startsWith('/admin/reports/monthly')).length;
    const before = reports();
    fireEvent.click(within(dialog).getByRole('button', { name: 'Jahresabschluss 2026 erstellen' }));
    await waitFor(() => expect(postMock).toHaveBeenCalledWith(
      '/admin/year-closing/2026', null, { params: { confirm_open_year: true } },
    ));
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Jahresabschluss erstellen' })).not.toBeInTheDocument());
    // Der Übertrag ist Startwert des Kontos → auch die Monatsübersicht neu laden.
    expect(reports()).toBe(before + 1);
  });

  it('schließt das gewählte Vorjahr ab, auch wenn die Vorschau des zuerst gewählten Jahres später kommt', async () => {
    let late: (v: unknown) => void = () => {};
    const dialog = await openDialog((url) => {
      if (url.startsWith('/admin/year-closing/2026/')) return new Promise((r) => { late = r; });
      if (url.startsWith('/admin/year-closing/2025/')) return Promise.resolve(preview(2025));
      return undefined;
    });
    choose(dialog, '2026');
    choose(dialog, '2025');
    const save = await within(dialog).findByRole('button', { name: 'Jahresabschluss 2025 erstellen' });
    late(preview(2026, { is_open_year: true }));
    await Promise.resolve();
    expect(dialog.textContent).not.toMatch(/noch nicht zu Ende\. Das Soll/);
    fireEvent.click(save);
    await waitFor(() => expect(postMock).toHaveBeenCalledWith('/admin/year-closing/2025', null, undefined));
  });

  it('bleibt bei einer Ablehnung offen und zeigt den Grund', async () => {
    // Nach Adresse, nicht „once“: das Dashboard selbst schickt beim Laden /admin/updates/check.
    postMock.mockImplementation((url: string) => url.startsWith('/admin/year-closing/')
      ? Promise.reject({ response: { status: 409, data: { detail: 'Jahresabschluss 2025 abgelehnt: offene Anträge.' } } })
      : Promise.resolve({ data: {} }));
    const dialog = await openDialog((url) => url.startsWith('/admin/year-closing/2025/') ? Promise.resolve(preview(2025)) : undefined);
    choose(dialog, '2025');
    fireEvent.click(await within(dialog).findByRole('button', { name: 'Jahresabschluss 2025 erstellen' }));
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('offene Anträge');
  });
});

// calc-09: localStorage darf das erste Rendern nicht kippen.
describe('AdminDashboard ohne Speicherzugriff (calc-09)', () => {
  it('rendert trotz werfendem localStorage', async () => {
    mockEndpoints([]);
    const spy = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('blocked'); });
    try {
      render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
      expect(await screen.findByText('Jahresübersicht')).toBeInTheDocument();
    } finally {
      spy.mockRestore();
    }
  });
});

// calc-13: Zahl ausgeblendeter Personen mit Daten kommt im Antwortkopf.
describe('AdminDashboard Hinweis auf ausgeblendete Personen (calc-13)', () => {
  it('zeigt den Hinweis bei Header > 0 und sonst keinen', async () => {
    getMock.mockImplementation((url: string) => {
      if (url.startsWith('/admin/reports/yearly-absences')) return Promise.resolve({ data: [], headers: { 'x-hidden-with-data-count': '2' } });
      if (url.startsWith('/admin/reports/')) return Promise.resolve({ data: [], headers: { 'x-hidden-with-data-count': '0' } });
      return Promise.resolve({ data: null });
    });
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    const hint = await screen.findByTestId('hidden-staff-hint');
    expect(hint).toHaveTextContent('2 ausgeblendete Mitarbeitende');
    expect(screen.getAllByTestId('hidden-staff-hint')).toHaveLength(1);
  });
});

// #191 / Audit 2026-12 (R1-B3-01): ohne Stundenzählung zeigt die Übersicht kein
// Soll, Ist, Saldo oder Konto (BERECHNUNGEN §12.1) — „—" statt 0:00.
describe('AdminDashboard ohne Stundenzählung (R1-B3-01)', () => {
  function row(id: string, last: string, trackHours: boolean) {
    return {
      user_id: id, first_name: 'Petra', last_name: last, weekly_hours: 40,
      target_hours: trackHours ? 160 : 0, actual_hours: trackHours ? 150 : 0,
      balance: trackHours ? -10 : 0, overtime_cumulative: trackHours ? -10 : 0,
      vacation_used_hours: 0, vacation_used_days: 0, sick_hours: 0, sick_days: 0,
      track_hours: trackHours,
    };
  }

  it('zeigt „—" statt Stunden nur in der Zeile ohne Stundenzählung', async () => {
    getMock.mockImplementation((url: string) => {
      if (url.startsWith('/admin/reports/monthly')) {
        return Promise.resolve({ data: [row('u1', 'Schulz', false), row('u2', 'Berg', true)] });
      }
      if (url.startsWith('/admin/reports/')) return Promise.resolve({ data: [] });
      return Promise.resolve({ data: null });
    });
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    const [untracked] = await screen.findAllByRole('button', { name: 'Details für Schulz, Petra anzeigen' });
    const [tracked] = screen.getAllByRole('button', { name: 'Details für Berg, Petra anzeigen' });
    expect(within(untracked).getAllByLabelText(/Ohne Stundenzählung/).length).toBe(4);
    expect(within(untracked).queryByText('0:00')).toBeNull();
    expect(within(tracked).queryAllByLabelText(/Ohne Stundenzählung/)).toHaveLength(0);
    expect(within(tracked).getByText('160:00')).toBeInTheDocument();
  });
});

// R3-C-03 (WCAG 2.4.7): Die Zeilen (role="button", Tastaturweg zur Detailansicht)
// zeigten den Fokus nur als Hintergrund blue-50 (1,09:1 gegen Weiß). Jetzt mit
// Umriss in der Primärfarbe (#36719a, 5:1). jsdom rechnet kein CSS; den Browser
// belegt die Playwright-Probe.
describe('AdminDashboard Fokus sichtbar (R3-C-03)', () => {
  it('Tabellenzeile und Handy-Karte tragen einen sichtbaren Fokusumriss', async () => {
    getMock.mockImplementation((url: string) => {
      if (url.startsWith('/admin/reports/monthly')) {
        return Promise.resolve({ data: [{
          user_id: 'u1', first_name: 'Anna', last_name: 'Kern', weekly_hours: 40,
          target_hours: 160, actual_hours: 160, balance: 0, overtime_cumulative: 0,
          vacation_used_hours: 0, vacation_used_days: 0, sick_hours: 0, sick_days: 0,
        }] });
      }
      if (url.startsWith('/admin/reports/')) return Promise.resolve({ data: [] });
      return Promise.resolve({ data: null });
    });
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    const rows = await screen.findAllByRole('button', { name: 'Details für Kern, Anna anzeigen' });
    expect(rows).toHaveLength(2);
    rows.forEach((row) => {
      expect(row).toHaveAttribute('tabindex', '0');
      expect(row).toHaveClass('focus-visible:outline-2', 'focus-visible:outline-solid', 'focus-visible:outline-primary');
    });
  });
});

// Prüfung zum Jahresende 2026: nach dem Wechsel von Jahr, Monat oder Woche dürfen
// nie die Zahlen des alten Zeitraums unter der neuen Überschrift stehen.
describe('AdminDashboard Zeitraumwechsel ohne alte Zahlen (Jahresende 2026)', () => {
  type Deferred = { resolve: (rows: unknown[]) => void; reject: () => void };

  function monthRow(target: number, actual: number) {
    return {
      user_id: 'u1', first_name: 'Petra', last_name: 'Schulz', weekly_hours: 40,
      target_hours: target, actual_hours: actual, balance: actual - target, overtime_cumulative: actual - target,
      vacation_used_hours: 0, vacation_used_days: 0, sick_hours: 0, sick_days: 0,
    };
  }

  /** `open`: URL-Teile, deren Antwort der Test selbst auslöst. */
  function mockPeriods(rows: Record<string, unknown[]>, open: string[] = []) {
    const deferred: Record<string, Deferred> = {};
    getMock.mockImplementation((url: string) => {
      const pending = open.find((part) => url.includes(part));
      if (pending) {
        return new Promise((resolve, reject) => {
          deferred[pending] = { resolve: (data) => resolve({ data }), reject: () => reject(new Error('500')) };
        });
      }
      const hit = Object.keys(rows).find((part) => url.includes(part));
      if (hit) return Promise.resolve({ data: rows[hit] });
      if (url.startsWith('/admin/users/')) {
        return Promise.resolve({ data: { id: 'u1', username: 'pschulz', email: null, role: 'employee', vacation_days: 30, track_hours: true } });
      }
      return Promise.resolve({ data: [] });
    });
    return deferred;
  }

  const rowName = 'Details für Schulz, Petra anzeigen';
  const card = (dialog: HTMLElement, label: string) =>
    within(dialog).getByText(label, { selector: 'p' }).nextElementSibling?.textContent;
  const urls = (part: string) => getMock.mock.calls.filter((c) => String(c[0]).includes(part));
  const yearField = () => screen.getByLabelText('Jahr') as HTMLInputElement;

  beforeEach(() => vi.setSystemTime(new Date('2027-01-04T18:00:00')));
  afterEach(() => localStorage.removeItem('adminDashboardViewMode'));

  it('Monatswechsel: Ladeanzeige statt der Januarzeile, danach die Dezemberwerte auch im Detailfenster', async () => {
    const deferred = mockPeriods({ 'monthly?month=2027-01': [monthRow(8, 9)] }, ['monthly?month=2026-12']);
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    await screen.findAllByRole('button', { name: rowName });
    expect(screen.getAllByText('+1:00').length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole('button', { name: 'Vorheriger Monat' }));
    await waitFor(() => expect(deferred['monthly?month=2026-12']).toBeDefined());
    expect(screen.queryByRole('button', { name: rowName })).toBeNull();
    expect(screen.queryByText('+1:00')).toBeNull(); // auch nicht in der Kachel „Ø Saldo“
    expect(screen.getAllByText('Lade Daten...').length).toBeGreaterThan(0);

    deferred['monthly?month=2026-12'].resolve([monthRow(176, 170)]);
    fireEvent.click((await screen.findAllByRole('button', { name: rowName }))[0]);
    const dialog = await screen.findByRole('dialog');
    await within(dialog).findByText('Dezember 2026 - Details');
    await waitFor(() => expect(card(dialog, 'Soll')).toBe('176:00'));
    expect(card(dialog, 'Ist')).toBe('170:00');
  });

  it('Monatswechsel scheitert: Fehlerhinweis statt alter Zeilen, „Erneut laden“ holt sie nach', async () => {
    const deferred = mockPeriods({ 'monthly?month=2027-01': [monthRow(8, 9)] }, ['monthly?month=2026-12']);
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    await screen.findAllByRole('button', { name: rowName });
    fireEvent.click(screen.getByRole('button', { name: 'Vorheriger Monat' }));
    await waitFor(() => expect(deferred['monthly?month=2026-12']).toBeDefined());
    deferred['monthly?month=2026-12'].reject();

    expect((await screen.findAllByText(/Der Bericht konnte nicht geladen werden/)).length).toBeGreaterThan(0);
    expect(screen.queryByRole('button', { name: rowName })).toBeNull();
    expect(screen.queryByText('+1:00')).toBeNull();

    mockPeriods({ 'monthly?month=2026-12': [monthRow(176, 170)] });
    fireEvent.click(screen.getAllByRole('button', { name: 'Erneut laden' })[0]);
    expect((await screen.findAllByRole('button', { name: rowName })).length).toBe(2);
    expect(screen.queryByText(/Der Bericht konnte nicht geladen werden/)).toBeNull();
  });

  it('Umschalten Woche → Monat: keine Wochenzeile als Monatswert', async () => {
    localStorage.setItem('adminDashboardViewMode', 'week');
    const deferred = mockPeriods({ '/weekly?': [monthRow(40, 41)] }, ['monthly?month=2027-01']);
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    await screen.findAllByRole('button', { name: rowName });
    fireEvent.click(screen.getByRole('button', { name: 'Monat' }));
    await waitFor(() => expect(deferred['monthly?month=2027-01']).toBeDefined());
    expect(screen.queryByRole('button', { name: rowName })).toBeNull();
    expect(screen.queryByText('40:00')).toBeNull();
  });

  it('Wochenansicht: scheitert die Monatszeile, zeigt das Detailfenster einen Fehler statt der Wochenwerte', async () => {
    localStorage.setItem('adminDashboardViewMode', 'week');
    const deferred = mockPeriods({ '/weekly?': [monthRow(40, 41)] }, ['/monthly?']);
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    fireEvent.click((await screen.findAllByRole('button', { name: rowName }))[0]);
    const dialog = await screen.findByRole('dialog');
    await waitFor(() => expect(deferred['/monthly?']).toBeDefined());
    deferred['/monthly?'].reject();
    expect(await within(dialog).findByText(/Die Details konnten nicht geladen werden/)).toBeInTheDocument();
    expect(within(dialog).queryByText('40:00')).toBeNull();
    expect(within(dialog).queryByText('Keine Zeiteinträge vorhanden')).toBeNull();
  });

  it('Wochenansicht: fehlt die Person im Monat, stehen dort keine Wochenwerte', async () => {
    localStorage.setItem('adminDashboardViewMode', 'week');
    mockPeriods({ '/weekly?': [monthRow(40, 41)], '/monthly?': [] });
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    fireEvent.click((await screen.findAllByRole('button', { name: rowName }))[0]);
    const dialog = await screen.findByRole('dialog');
    expect(await within(dialog).findByText(/keine Soll- und Ist-Werte/)).toBeInTheDocument();
    expect(within(dialog).queryByText('40:00')).toBeNull();
  });

  it('KW 53 am 01.01.2027: das Detailfenster zeigt den Monat der gezeigten Woche', async () => {
    vi.setSystemTime(new Date('2027-01-01T10:00:00'));
    localStorage.setItem('adminDashboardViewMode', 'week');
    mockPeriods({ '/weekly?': [monthRow(40, 32)], 'monthly?month=2026-12': [monthRow(176, 170)] });
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    expect((await screen.findAllByText(/KW 53/)).length).toBeGreaterThan(0);
    fireEvent.click((await screen.findAllByRole('button', { name: rowName }))[0]);
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('Dezember 2026 - Details')).toBeInTheDocument();
    await waitFor(() => expect(card(dialog, 'Soll')).toBe('176:00'));
    expect(getMock).toHaveBeenCalledWith('/time-entries', { params: { user_id: 'u1', month: '2026-12' } });
    expect(urls('monthly?month=2027-01')).toHaveLength(0);
  });

  it('Jahreswechsel: Ladeanzeige bzw. Fehlerhinweis statt der Zahlen des alten Jahres', async () => {
    const deferred = mockPeriods(
      { 'yearly-absences?year=2027': [yearlyRow('u1', 'Petra', 'Schulz', 30, false)] },
      ['yearly-absences?year=2026'],
    );
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    expect((await screen.findAllByText('30,0 Tage')).length).toBe(2);
    fireEvent.change(yearField(), { target: { value: '2026' } });
    await waitFor(() => expect(deferred['yearly-absences?year=2026']).toBeDefined());
    expect(screen.queryByText('30,0 Tage')).toBeNull();
    expect(screen.getAllByText('Lade Daten...').length).toBeGreaterThan(0);

    deferred['yearly-absences?year=2026'].reject();
    expect((await screen.findAllByText(/Die Jahresübersicht 2026 konnte nicht geladen werden/)).length).toBeGreaterThan(0);
    expect(screen.queryByText('30,0 Tage')).toBeNull();
  });

  it('Jahr eintippen: genau ein Abruf, keine Fehlermeldung, Löschknopf bis dahin gesperrt', async () => {
    getMock.mockImplementation((url: string) => {
      const year = Number(/yearly-absences\?year=([^&]*)/.exec(url)?.[1]);
      if (url.includes('yearly-absences') && !(year >= 2000 && year <= 2100)) return Promise.reject(new Error('422'));
      return Promise.resolve({ data: [] });
    });
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    await waitFor(() => expect(urls('yearly-absences')).toHaveLength(1));

    for (const value of ['', '2', '20', '202']) {
      fireEvent.change(yearField(), { target: { value } });
      await act(async () => {});
      expect(yearField().value).toBe(value);
      expect(yearField()).toHaveAttribute('aria-invalid', 'true');
      expect(screen.getByRole('button', { name: 'Jahresabschluss löschen' })).toBeDisabled();
      expect(screen.getAllByText(/Jahr zwischen 2000 und 2100/).length).toBeGreaterThan(0);
    }
    expect(screen.queryByText(/NaN/)).toBeNull();
    fireEvent.change(yearField(), { target: { value: '2026' } });
    expect(screen.getByRole('button', { name: 'Jahresabschluss 2026 löschen' })).toBeEnabled();
    await waitFor(() => expect(urls('yearly-absences')).toHaveLength(2));
    expect(urls('yearly-absences?year=2026')).toHaveLength(1);
    expect(toastError).not.toHaveBeenCalled();
  });

  it('nennt bezahlte Freistellung im Detailfenster beim Namen, nicht „Sonstiges“', async () => {
    const orig = { 'monthly?': [monthRow(176, 170)] };
    mockPeriods(orig);
    const base = getMock.getMockImplementation()!;
    getMock.mockImplementation((url: string) => (url === '/absences'
      ? Promise.resolve({ data: [
          { id: 'a1', date: '2026-12-28', type: 'paid_leave', hours: 8 },
          { id: 'a2', date: '2026-12-21', type: 'other', hours: 8 },
        ] })
      : base(url)));
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    fireEvent.click((await screen.findAllByRole('button', { name: rowName }))[0]);
    const dialog = await screen.findByRole('dialog');
    expect(await within(dialog).findByText('Bez. Freistellung')).toBeInTheDocument();
    expect(within(dialog).getAllByText('Sonstiges')).toHaveLength(1);
  });

  it('„Neuer Eintrag“ schlägt ein Datum im gezeigten Monat vor', async () => {
    mockPeriods({ 'monthly?': [monthRow(176, 170)] });
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    const proposedDate = async () => {
      fireEvent.click((await screen.findAllByRole('button', { name: rowName }))[0]);
      const dialog = await screen.findByRole('dialog');
      fireEvent.click(await within(dialog).findByRole('button', { name: 'Neuer Eintrag' }));
      const value = (within(dialog).getByLabelText('Datum') as HTMLInputElement).value;
      fireEvent.click(within(dialog).getByRole('button', { name: 'Schließen' }));
      return value;
    };
    expect(await proposedDate()).toBe('2027-01-04');
    fireEvent.click(screen.getByRole('button', { name: 'Vorheriger Monat' }));
    expect(await proposedDate()).toBe('2026-12-31');
  });
});

describe('AdminDashboard Jahresübersicht: Aufschlüsselung und Stundenzählung (Jahresende 2026)', () => {
  const row = {
    ...yearlyRow('u1', 'Petra', 'Schulz', 2, false),
    vacation_days: 28, training_days: 2, other_days: 1, paid_leave_days: 3, total_days: 34,
  };

  it('zeigt Sonstiges und Bez. Freistellung in Tabelle und Handy-Karte, damit Gesamt aufgeht', async () => {
    mockEndpoints([row]);
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    // je einmal in Tabelle und Karte
    expect(await screen.findAllByText('34,0 Tage')).toHaveLength(2);
    expect(screen.getAllByText('3,0 Tage')).toHaveLength(2);
    expect(screen.getAllByText('1,0 Tage')).toHaveLength(2);
    expect(screen.getAllByText('Bez. Freistellung')).toHaveLength(2);
    expect(screen.getAllByText('Sonstiges')).toHaveLength(2);
  });

  it('sagt bei ausgeblendeten Krankheitstagen, dass Gesamt sie nicht enthält', async () => {
    mockEndpoints([row]);
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    await screen.findAllByText('34,0 Tage');
    expect(screen.getAllByText('ohne Krankheitstage')).toHaveLength(2);
    fireEvent.click(screen.getByLabelText(/Krankheitstage anzeigen/));
    await screen.findAllByText('34,0 Tage');
    expect(screen.queryByText('ohne Krankheitstage')).toBeNull();
  });

  it('Personen ohne Stundenzählung: „—“ statt grünem +0:00; fehlendes Feld gilt als gezählt', async () => {
    mockEndpoints([
      { ...yearlyRow('u1', 'Petra', 'Schulz', 2, false), track_hours: false },
      yearlyRow('u2', 'Jana', 'Berg', 2, false),
    ]);
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    expect(await screen.findAllByText('+0:00')).toHaveLength(2); // nur Jana Berg: Tabelle und Karte
    expect(screen.getAllByLabelText(/Ohne Stundenzählung/)).toHaveLength(2);
  });
});

describe('AdminDashboard Nachladen nach Speichern, Löschen, Anerkennen: Fenster gewechselt', () => {
  const row = (id: string, first: string, last: string) => ({
    user_id: id, first_name: first, last_name: last, weekly_hours: 40,
    target_hours: 160, actual_hours: id === 'u1' ? 150 : 170, balance: 0, overtime_cumulative: 0,
    vacation_used_hours: 0, vacation_used_days: 0, sick_hours: 0, sick_days: 0,
  });
  const entry = (id: string, start: string, note: string) => ({
    id, date: '2026-10-05', start_time: start, end_time: '19:00:00', raw_start_time: '07:00:00', raw_end_time: '19:00:00',
    break_minutes: 0, note, uncredited_minutes: 0, not_credited_minutes: 60, auto_closed: false, net_hours: 8, credit_override: false,
  });
  /** Antwort, die der Test selbst auslöst. */
  let release: (() => void) | null = null;
  let holdEntries = false;
  const held = <T,>(value: T) => new Promise<T>((resolve) => { release = () => resolve(value); });

  function mockTwoPeople() {
    release = null;
    holdEntries = false;
    getMock.mockImplementation((url: string, config?: { params?: { user_id?: string } }) => {
      const user = config?.params?.user_id;
      if (url.startsWith('/admin/reports/monthly')) {
        return Promise.resolve({ data: [row('u1', 'Petra', 'Schulz'), row('u2', 'Jonas', 'Weber')] });
      }
      if (url.startsWith('/admin/users/')) {
        return Promise.resolve({ data: { id: url.slice(-2), username: 'x', email: null, role: 'employee', vacation_days: 30, track_hours: true } });
      }
      if (url === '/time-entries') {
        const data = [user === 'u1' ? entry('e1', '08:00:00', 'Eintrag Petra') : entry('e2', '09:00:00', 'Eintrag Jonas')];
        return user === 'u1' && holdEntries ? held({ data }) : Promise.resolve({ data });
      }
      if (url === '/absences') {
        return Promise.resolve({ data: [{ id: `a-${user}`, date: '2026-10-06', type: 'sick', hours: 8, note: user === 'u1' ? 'Notiz Petra' : 'Notiz Jonas' }] });
      }
      if (url.startsWith('/admin/audit-log')) {
        return Promise.resolve({ data: [{
          id: `l-${url}`, action: 'update', created_at: '2026-10-07T08:00:00Z', changed_by: 'x', changed_by_first_name: 'Vera', changed_by_last_name: 'Verwaltung',
          source: 'manual', new_note: url.includes('user_id=u1') ? 'Protokoll Petra' : 'Protokoll Jonas',
        }] });
      }
      return Promise.resolve({ data: [] });
    });
  }

  async function open(name: string, note: string) {
    fireEvent.click((await screen.findAllByRole('button', { name: `Details für ${name} anzeigen` }))[0]);
    const dialog = await screen.findByRole('dialog');
    await within(dialog).findByText(note);
    return dialog;
  }

  async function switchToJonas(dialog: HTMLElement) {
    await waitFor(() => expect(release).not.toBeNull());
    fireEvent.click(within(dialog).getAllByRole('button', { name: /schließen/i })[0]);
    const jonas = await open('Weber, Jonas', 'Eintrag Jonas');
    await within(jonas).findByText(/Protokoll Jonas/);
    return jonas;
  }

  async function expectOnlyJonas(dialog: HTMLElement) {
    const reports = () => getMock.mock.calls.filter((c) => String(c[0]).includes('/reports/monthly')).length;
    const before = reports();
    await act(async () => { release!(); });
    // Bericht und Jahresübersicht laden trotzdem neu.
    await waitFor(() => expect(reports()).toBeGreaterThan(before));
    await act(async () => { await new Promise((r) => setTimeout(r, 20)); });
    expect(within(dialog).queryByText(/Petra/)).toBeNull();
    expect(within(dialog).getByText('Eintrag Jonas')).toBeInTheDocument();
    expect(within(dialog).getByText('Notiz Jonas')).toBeInTheDocument();
    expect(within(dialog).getByText(/Protokoll Jonas/)).toBeInTheDocument();
    expect(within(dialog).getByText('Ist', { selector: 'p' }).nextElementSibling?.textContent).toBe('170:00');
  }

  async function openPetra() {
    mockTwoPeople();
    render(<MemoryRouter><AdminDashboard /></MemoryRouter>);
    return open('Schulz, Petra', 'Eintrag Petra');
  }

  it('Speichern: späte PUT-Antwort schreibt nichts in das Fenster der anderen Person', async () => {
    const petra = await openPetra();
    putMock.mockImplementation(() => held({ data: { warnings: [] } }));
    fireEvent.click(within(petra).getByRole('button', { name: 'Eintrag vom 05.10.2026 bearbeiten' }));
    fireEvent.click(within(petra).getByRole('button', { name: 'Speichern' }));
    const jonas = await switchToJonas(petra);
    // Ein dort geöffnetes Formular bleibt stehen.
    fireEvent.click(within(jonas).getByRole('button', { name: 'Eintrag vom 05.10.2026 bearbeiten' }));
    await act(async () => { release!(); });
    await act(async () => { await new Promise((r) => setTimeout(r, 20)); });
    expect(within(jonas).getByRole('button', { name: 'Speichern' })).toBeInTheDocument();
    fireEvent.click(within(jonas).getByRole('button', { name: 'Abbrechen' }));
    expect(within(jonas).queryByText(/Petra/)).toBeNull();
    expect(within(jonas).getByText('Eintrag Jonas')).toBeInTheDocument();
    expect(within(jonas).getByText(/Protokoll Jonas/)).toBeInTheDocument();
    expect(within(jonas).getByText('Ist', { selector: 'p' }).nextElementSibling?.textContent).toBe('170:00');
  });

  it('Löschen: späte Einträge der ersten Person werden verworfen', async () => {
    const petra = await openPetra();
    holdEntries = true;
    fireEvent.click(within(petra).getByRole('button', { name: 'Eintrag vom 05.10.2026 löschen' }));
    fireEvent.click(screen.getByRole('button', { name: 'Löschen' }));
    await expectOnlyJonas(await switchToJonas(petra));
  });

  it('Anerkennen: späte Einträge der ersten Person werden verworfen', async () => {
    const petra = await openPetra();
    holdEntries = true;
    fireEvent.click(within(petra).getByRole('button', { name: 'Anerkennen' }));
    fireEvent.click(screen.getByRole('button', { name: 'Zeit anerkennen' }));
    await expectOnlyJonas(await switchToJonas(petra));
  });
});
