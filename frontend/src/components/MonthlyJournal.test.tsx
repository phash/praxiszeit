import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, within } from '@testing-library/react';
import { format } from 'date-fns';
import MonthlyJournal, { isJournalData } from './MonthlyJournal';
import { AUTO_CLOSED_HINT } from '../utils/creditOverride';
import { confirmRequest, postWithPreview } from '../test/requestPreview';

// #382: clicking a user opens the journal. A non-journal 200 body (e.g. an HTML
// login page returned in the auth-edge after a token_version-invalidated
// 401→refresh churn) used to reach `data.days.map` and throw → ErrorBoundary
// white-screen ("Etwas ist schiefgelaufen"). These tests pin the shape guard.

const getMock = vi.fn();
const postMock = vi.fn();
const putMock = vi.fn();
const deleteMock = vi.fn();
vi.mock('../api/client', () => ({
  default: {
    get: (...args: unknown[]) => getMock(...args),
    post: (...args: unknown[]) => postWithPreview(postMock)(...args),
    put: (...args: unknown[]) => putMock(...args),
    delete: (...args: unknown[]) => deleteMock(...args),
  },
}));
const toastError = vi.fn();
const toastSuccess = vi.fn();
const toastWarning = vi.fn();
vi.mock('../contexts/ToastContext', () => ({
  useToast: () => ({ error: toastError, success: toastSuccess, info: vi.fn(), warning: toastWarning }),
}));
vi.mock('../api/absenceReasons', () => ({ myReasons: vi.fn().mockResolvedValue([]) }));

const validDay = {
  date: '2026-06-01',
  weekday: 'Mo',
  type: 'work' as const,
  is_holiday: false,
  holiday_name: null,
  time_entries: [],
  absences: [],
  actual_hours: 8,
  target_hours: 8,
  balance: 0,
};

const validJournal = {
  user: { id: 'u1', first_name: 'Test', last_name: 'User' },
  year: 2026,
  month: 6,
  days: [validDay],
  monthly_summary: { actual_hours: 8, target_hours: 8, balance: 0 },
  yearly_overtime: 0,
};

beforeEach(() => {
  getMock.mockReset();
  postMock.mockReset();
  putMock.mockReset();
  deleteMock.mockReset();
  toastError.mockReset();
  toastSuccess.mockReset();
});

describe('isJournalData', () => {
  it('accepts a well-formed journal payload', () => {
    expect(isJournalData(validJournal)).toBe(true);
  });

  it.each([
    ['null', null],
    ['undefined', undefined],
    ['a string (HTML login page)', '<!doctype html><html>login</html>'],
    ['a number', 42],
    ['an empty object', {}],
    ['days not an array', { days: 'nope', monthly_summary: {}, yearly_overtime: 0 }],
    ['missing monthly_summary', { days: [], yearly_overtime: 0 }],
    ['missing yearly_overtime', { days: [], monthly_summary: {} }],
  ])('rejects %s', (_label, payload) => {
    expect(isJournalData(payload)).toBe(false);
  });
});

describe('<MonthlyJournal /> malformed-response hardening (#382)', () => {
  it('shows an error instead of crashing when the body is a non-journal object', async () => {
    getMock.mockResolvedValue({ data: {} }); // truthy but no .days
    render(<MonthlyJournal userId="u1" isAdminView />);
    await waitFor(() =>
      expect(screen.getByText(/Journal konnte nicht geladen werden/i)).toBeInTheDocument(),
    );
  });

  it('shows an error instead of crashing when the body is a string', async () => {
    getMock.mockResolvedValue({ data: '<!doctype html><html>login</html>' });
    render(<MonthlyJournal userId="u1" isAdminView />);
    await waitFor(() =>
      expect(screen.getByText(/Journal konnte nicht geladen werden/i)).toBeInTheDocument(),
    );
  });

  it('renders the table for a valid journal payload', async () => {
    getMock.mockImplementation((url: string) =>
      url.includes('/journal')
        ? Promise.resolve({ data: validJournal })
        : Promise.resolve({ data: [] }),
    );
    render(<MonthlyJournal userId="u1" isAdminView />);
    await waitFor(() => expect(screen.getByText('01.06.')).toBeInTheDocument());
  });

  it('does not crash when a day has a malformed date inside a valid payload', async () => {
    const journal = { ...validJournal, days: [{ ...validDay, date: 'not-a-date' }] };
    getMock.mockImplementation((url: string) =>
      url.includes('/journal')
        ? Promise.resolve({ data: journal })
        : Promise.resolve({ data: [] }),
    );
    render(<MonthlyJournal userId="u1" isAdminView />);
    // Renders the raw date fallback rather than throwing RangeError from format().
    await waitFor(() => expect(screen.getByText('not-a-date')).toBeInTheDocument());
  });

  it('#375: admin can add an entry/absence for TODAY (not only past days), future stays excluded', async () => {
    // Local calendar date (match the component's startOfDay(new Date()) notion of
    // "today"); toISOString() would be UTC and flake in the Berlin post-midnight window.
    const localToday = format(new Date(), 'yyyy-MM-dd');
    const past = { ...validDay, date: '2020-01-06', type: 'empty' as const };
    const today = { ...validDay, date: localToday, type: 'empty' as const };
    const future = { ...validDay, date: '2099-01-06', type: 'empty' as const };
    const journal = { ...validJournal, days: [past, today, future] };
    getMock.mockImplementation((url: string) =>
      url.includes('/journal')
        ? Promise.resolve({ data: journal })
        : Promise.resolve({ data: [] }),
    );
    const { unmount } = render(<MonthlyJournal userId="u1" isAdminView />);
    await waitFor(() =>
      expect(screen.getAllByTitle('Weiteren Eintrag hinzufügen').length).toBe(2),
    );
    // past + today offer the add "+", the future day does not.
    unmount();

    // Employee self-view stays past-only (today not editable — they use clock-in/out).
    render(<MonthlyJournal userId="u1" />);
    await waitFor(() =>
      expect(screen.getAllByTitle('Eintrag anlegen').length).toBe(1),
    );
  });

  it('does not crash when a day.date is null (date-fns v3 parseISO throws on non-string)', async () => {
    const journal = { ...validJournal, days: [{ ...validDay, date: null as unknown as string }] };
    getMock.mockImplementation((url: string) =>
      url.includes('/journal')
        ? Promise.resolve({ data: journal })
        : Promise.resolve({ data: [] }),
    );
    render(<MonthlyJournal userId="u1" isAdminView />);
    // Table still renders (aggregates present) instead of white-screening.
    await waitFor(() => expect(screen.getByText('Ist (Monat)')).toBeInTheDocument());
  });
});

// ---------------------------------------------------------------------------
// Audit 2026-07-31 / U1: ein Typwechsel im Journal darf den Eintrag nicht
// vernichten. Der Wechsel lief als ZWEI getrennt committende Aufrufe (erst
// DELETE, dann POST) — scheiterte der zweite Schritt, war der Datensatz weg,
// und der `catch`-Zweig lud weder neu noch verliess er den Bearbeitungsmodus.
// ---------------------------------------------------------------------------

const workDay = {
  ...validDay,
  date: '2026-06-09',
  type: 'work' as const,
  time_entries: [
    { id: 'te1', start_time: '09:00', end_time: '17:00', break_minutes: 30, net_hours: 7.5 },
  ],
  absences: [],
};

function mockJournal(days: unknown[]) {
  getMock.mockImplementation((url: string) =>
    url.includes('/journal')
      ? Promise.resolve({ data: { ...validJournal, days } })
      : Promise.resolve({ data: [] }),
  );
}

async function openTypeSwitch(entryTitle = '09:00–17:00 bearbeiten', to = 'sick') {
  await waitFor(() => expect(screen.getByTitle(entryTitle)).toBeInTheDocument());
  fireEvent.click(screen.getByTitle(entryTitle));
  const select = await screen.findByDisplayValue('Arbeit');
  fireEvent.change(select, { target: { value: to } });
  fireEvent.click(screen.getByTitle('Speichern'));
}

describe('<MonthlyJournal /> Typwechsel (U1, Audit 2026-07-31)', () => {
  it('verliert den Zeiteintrag nicht, wenn das Anlegen der Abwesenheit scheitert', async () => {
    mockJournal([workDay]);
    postMock.mockRejectedValue({
      response: { status: 400, data: { detail: 'Datum liegt vor dem ersten Arbeitstag' } },
    });

    render(<MonthlyJournal userId="u1" isAdminView />);
    await openTypeSwitch();

    await waitFor(() => expect(toastError).toHaveBeenCalled());
    // Der Zeiteintrag darf NICHT vorab geloescht worden sein.
    expect(deleteMock).not.toHaveBeenCalledWith('/admin/time-entries/te1');
    expect(toastSuccess).not.toHaveBeenCalled();
  });

  it('laedt nach einem Fehlschlag neu und verlaesst den Bearbeitungsmodus', async () => {
    mockJournal([workDay]);
    postMock.mockRejectedValue({ response: { status: 409, data: { detail: 'Konflikt' } } });

    render(<MonthlyJournal userId="u1" isAdminView />);
    const journalCalls = () =>
      getMock.mock.calls.filter(c => String(c[0]).includes('/journal')).length;
    await waitFor(() => expect(journalCalls()).toBe(1));

    await openTypeSwitch();

    await waitFor(() => expect(journalCalls()).toBe(2)); // Wahrheitsstand nachgeladen
    // Bearbeitungsmodus beendet -> der Typ-Auswahlkasten ist wieder weg.
    await waitFor(() => expect(screen.queryByTitle('Speichern')).not.toBeInTheDocument());
  });

  it('nutzt den atomaren Weg: kein clientseitiges DELETE, Server raeumt selbst auf', async () => {
    mockJournal([workDay]);
    postMock.mockResolvedValue({ data: [{ id: 'ab1', type: 'sick', hours: 8 }] });

    render(<MonthlyJournal userId="u1" isAdminView />);
    await openTypeSwitch();

    await waitFor(() => expect(postMock).toHaveBeenCalled());
    expect(deleteMock).not.toHaveBeenCalled();
    const [url, body] = postMock.mock.calls[0];
    expect(url).toBe('/absences');
    expect(body).toMatchObject({ type: 'sick', keep_time_entries: false });
  });

  it('wertet eine leere Antwort als Fehler, nicht als Erfolg', async () => {
    mockJournal([workDay]);
    postMock.mockResolvedValue({ data: [] }); // 200/201 ohne angelegte Zeile

    render(<MonthlyJournal userId="u1" isAdminView />);
    await openTypeSwitch();

    await waitFor(() => expect(toastError).toHaveBeenCalled());
    expect(toastSuccess).not.toHaveBeenCalled();
  });

  it('prueft Pflichtfelder VOR dem Loeschen (Abwesenheit -> Arbeit ohne Zeiten)', async () => {
    const absenceDay = {
      ...validDay,
      date: '2026-06-10',
      type: 'sick' as const,
      time_entries: [],
      absences: [{ id: 'ab9', type: 'sick', hours: 8, start_time: null, end_time: null }],
    };
    mockJournal([absenceDay]);

    render(<MonthlyJournal userId="u1" isAdminView />);
    await waitFor(() => expect(screen.getByTitle('Krank bearbeiten')).toBeInTheDocument());
    fireEvent.click(screen.getByTitle('Krank bearbeiten'));
    // startEdit setzt entryType auf den Abwesenheitstyp; auf "Arbeit" wechseln,
    // ohne Von/Bis zu fuellen.
    const select = await screen.findByDisplayValue('Krank');
    fireEvent.change(select, { target: { value: 'work' } });
    fireEvent.click(screen.getByTitle('Speichern'));

    await waitFor(() => expect(toastError).toHaveBeenCalled());
    expect(deleteMock).not.toHaveBeenCalled();
    expect(postMock).not.toHaveBeenCalled();
  });
});

// #463: Bei fester Monatsarbeitszeit (#377 Baustein 2b) gibt es kein Tages-Soll.
// Die Tabelle zeigte trotzdem "Soll" und einen Tages-Saldo — Zahlen ohne
// definierte Bedeutung, aus denen der Melder auf einen Rechenfehler schloss.
// Zelltext einer Tageszeile unter der gegebenen Spaltenueberschrift.
function cellText(row: HTMLElement, header: string): string {
  const headers = screen.getAllByRole('columnheader').map((h) => h.textContent);
  const idx = headers.indexOf(header);
  if (idx < 0) throw new Error(`Spalte ${header} fehlt`);
  return (row.querySelectorAll('td')[idx]?.textContent ?? '').trim();
}

describe('<MonthlyJournal /> Stunden an Wochenend-/Feiertagen', () => {
  it('zeigt Ist und Saldo, wenn am Samstag gearbeitet wurde', async () => {
    const saturday = {
      ...validDay, date: '2026-06-06', weekday: 'Sa', type: 'weekend' as const,
      actual_hours: 3, target_hours: 0, balance: 3,
    };
    getMock.mockResolvedValue({ data: { ...validJournal, days: [saturday] } });
    render(<MonthlyJournal />);

    await screen.findByRole('columnheader', { name: 'Saldo' });
    const row = screen.getAllByRole('row')[1];
    expect(cellText(row, 'Ist')).toMatch(/^3/);
    expect(cellText(row, 'Saldo')).toMatch(/^\+3/);
    expect(cellText(row, 'Soll')).toBe('–');
  });

  it('zeigt Von–Bis und Pause des Samstagseintrags (Release-Review 1.19.2)', async () => {
    const saturday = {
      ...validDay, date: '2026-06-06', weekday: 'Sa', type: 'weekend' as const,
      time_entries: [{ id: 'e1', start_time: '08:00', end_time: '11:30', break_minutes: 30, net_hours: 3 }],
      actual_hours: 3, target_hours: 0, balance: 3,
    };
    getMock.mockResolvedValue({ data: { ...validJournal, days: [saturday] } });
    render(<MonthlyJournal />);

    await screen.findByRole('columnheader', { name: 'Saldo' });
    const row = screen.getAllByRole('row')[1];
    expect(cellText(row, 'Von–Bis')).toBe('08:00–11:30');
    expect(cellText(row, 'Pause')).toBe('30 min');
  });

  it('beschriftet den Samstagseintrag als "Arbeitszeit" (#479)', async () => {
    const saturday = {
      ...validDay, date: '2026-06-06', weekday: 'Sa', type: 'weekend' as const,
      time_entries: [{ id: 'e1', start_time: '08:00', end_time: '11:30', break_minutes: 30, net_hours: 3 }],
      actual_hours: 3, target_hours: 0, balance: 3,
    };
    getMock.mockResolvedValue({ data: { ...validJournal, days: [saturday] } });
    render(<MonthlyJournal />);

    await screen.findByRole('columnheader', { name: 'Saldo' });
    expect(cellText(screen.getAllByRole('row')[1], 'Typ')).toBe('Arbeitszeit');
  });
});

// #479: KV-Dienst am Sonntag. Die Aktionsspalte war an Wochenend- und
// Feiertagen gesperrt (`!isGray`) — weder die Admin noch die Mitarbeiterin
// konnten dort im Journal etwas eintragen, obwohl das Backend Wochenendarbeit
// annimmt (Admin direkt, MA per Aenderungsantrag).
describe('<MonthlyJournal /> Eintragen an Wochenend-/Feiertagen (#479)', () => {
  const sunday = {
    ...validDay, date: '2026-06-07', weekday: 'So', type: 'weekend' as const,
    actual_hours: 0, target_hours: 0, balance: 0,
  };
  const holiday = {
    ...validDay, date: '2026-06-04', weekday: 'Do', type: 'holiday' as const,
    is_holiday: true, holiday_name: 'Fronleichnam',
    actual_hours: 0, target_hours: 0, balance: 0,
  };

  it('Admin kann am vergangenen Sonntag einen Eintrag hinzufuegen', async () => {
    mockJournal([sunday]);
    render(<MonthlyJournal userId="u1" isAdminView />);
    expect(await screen.findByTitle('Weiteren Eintrag hinzufügen')).toBeInTheDocument();
  });

  it('Admin kann am vergangenen Feiertag einen Eintrag hinzufuegen', async () => {
    mockJournal([holiday]);
    render(<MonthlyJournal userId="u1" isAdminView />);
    expect(await screen.findByTitle('Weiteren Eintrag hinzufügen')).toBeInTheDocument();
  });

  it('Admin kann einen bestehenden Sonntagseintrag bearbeiten', async () => {
    mockJournal([{
      ...sunday,
      time_entries: [{ id: 'e1', start_time: '09:00', end_time: '16:00', break_minutes: 0, net_hours: 7 }],
      actual_hours: 7, balance: 7,
    }]);
    render(<MonthlyJournal userId="u1" isAdminView />);
    expect(await screen.findByTitle('09:00–16:00 bearbeiten')).toBeInTheDocument();
  });

  it('Mitarbeiterin kann fuer den vergangenen Sonntag einen Antrag anlegen', async () => {
    mockJournal([sunday]);
    render(<MonthlyJournal />);
    expect(await screen.findByTitle('Eintrag anlegen')).toBeInTheDocument();
  });

  // Audit R1-C-04: die Felder der Zeilenbearbeitung tragen zugängliche Namen.
  it('Zeilenbearbeitung: Beginn, Ende und Begründung sind benannt', async () => {
    mockJournal([sunday]);
    render(<MonthlyJournal />);
    fireEvent.click(await screen.findByTitle('Eintrag anlegen'));
    fireEvent.change(screen.getByLabelText('Beginn'), { target: { value: '09:00' } });
    fireEvent.change(screen.getByLabelText('Ende'), { target: { value: '16:00' } });
    fireEvent.click(screen.getByTitle('Speichern'));
    expect(screen.getByLabelText('Begründung')).toHaveAttribute('placeholder', 'Begründung eingeben (Pflicht)');
  });

  it('Mitarbeiterin reicht den Sonntagsdienst als Aenderungsantrag ein', async () => {
    mockJournal([sunday]);
    postMock.mockResolvedValue({ data: {} });
    const { container } = render(<MonthlyJournal />);
    fireEvent.click(await screen.findByTitle('Eintrag anlegen'));

    // Von/Bis muessen auch in einer grauen Zeile ohne Eintrag erscheinen.
    const [von, bis] = Array.from(container.querySelectorAll('input[type="time"]'));
    expect(von).toBeDefined();
    fireEvent.change(von, { target: { value: '09:00' } });
    fireEvent.change(bis, { target: { value: '16:00' } });
    fireEvent.click(screen.getByTitle('Speichern'));
    fireEvent.change(screen.getByPlaceholderText('Begründung eingeben (Pflicht)'), {
      target: { value: 'KV-Dienst' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await confirmRequest();

    await waitFor(() => expect(postMock).toHaveBeenCalledWith('/change-requests/', expect.objectContaining({
      request_type: 'create',
      entry_kind: 'time_entry',
      proposed_date: '2026-06-07',
      proposed_start_time: '09:00',
      proposed_end_time: '16:00',
    })));
  });

  it('ein kuenftiger Sonntag bleibt ohne Aktion', async () => {
    mockJournal([{ ...sunday, date: '2099-06-07' }]);
    render(<MonthlyJournal userId="u1" isAdminView />);
    await screen.findByRole('columnheader', { name: 'Saldo' });
    expect(screen.queryByTitle('Weiteren Eintrag hinzufügen')).toBeNull();
  });

  // Release-Review 1.19.2: der Admin-Direktweg bucht an Wochenend-/Feiertagen
  // keine Abwesenheit (create_absence filtert sie) — vorher loeschte das
  // Journal die alte Abwesenheit bzw. den Zeiteintrag VOR dem 400.
  it('Speichern einer Wochenend-Abwesenheit loescht sie nicht', async () => {
    mockJournal([{
      ...sunday,
      absences: [{ id: 'ab1', type: 'sick', hours: 8, start_time: null, end_time: null }],
    }]);
    render(<MonthlyJournal userId="u1" isAdminView />);
    fireEvent.click(await screen.findByTitle('Krank bearbeiten'));
    fireEvent.click(screen.getByTitle('Speichern'));

    await waitFor(() => expect(toastError).toHaveBeenCalled());
    expect(deleteMock).not.toHaveBeenCalled();
    expect(postMock).not.toHaveBeenCalled();
  });

  // Release-Review 1.20.3: Ersetzen = DELETE + POST. Ohne rebook_closure=false
  // belegte das Backend den frei gewordenen Betriebsferien-Tag sofort neu (#511)
  // und der POST des neuen Typs scheiterte mit 409.
  it('ersetzt eine Abwesenheit ohne Betriebsferien-Neubuchung', async () => {
    mockJournal([{
      ...validDay,
      date: '2026-06-09',
      type: 'sick' as const,
      absences: [{ id: 'ab1', type: 'sick', hours: 8, start_time: null, end_time: null }],
    }]);
    deleteMock.mockResolvedValue({});
    postMock.mockResolvedValue({ data: [{ id: 'ab2', type: 'training', hours: 8 }] });
    render(<MonthlyJournal userId="u1" isAdminView />);
    fireEvent.click(await screen.findByTitle('Krank bearbeiten'));
    fireEvent.change(await screen.findByDisplayValue('Krank'), { target: { value: 'training' } });
    fireEvent.click(screen.getByTitle('Speichern'));

    await waitFor(() => expect(postMock).toHaveBeenCalled());
    expect(deleteMock).toHaveBeenCalledWith('/absences/ab1?rebook_closure=false');
  });

  it('zeigt die Warnung des Löschens in einem abgeschlossenen Jahr (Review B6)', async () => {
    mockJournal([{
      ...validDay,
      date: '2026-06-09',
      type: 'sick' as const,
      absences: [{ id: 'ab1', type: 'sick', hours: 8, start_time: null, end_time: null }],
    }]);
    deleteMock.mockResolvedValue({ data: { warning: 'Jahr 2026 ist abgeschlossen.' } });
    render(<MonthlyJournal userId="u1" isAdminView />);
    fireEvent.click(await screen.findByTitle('Krank bearbeiten'));
    fireEvent.click(await screen.findByTitle('Löschen'));
    const confirmBtn = (await screen.findAllByRole('button', { name: 'Löschen' })).find((b) => !b.hasAttribute('title'));
    fireEvent.click(confirmBtn!);

    await waitFor(() => expect(toastSuccess).toHaveBeenCalledWith('Eintrag gelöscht'));
    expect(toastWarning).toHaveBeenCalledWith('Jahr 2026 ist abgeschlossen.');
  });

  it('bietet an Wochenend-/Feiertagen fuer einen Zeiteintrag keine Abwesenheitstypen an', async () => {
    mockJournal([{
      ...sunday,
      time_entries: [
        { id: 'e1', start_time: '08:00', end_time: '12:00', break_minutes: 0, net_hours: 4 },
        { id: 'e2', start_time: '18:00', end_time: '22:00', break_minutes: 0, net_hours: 4 },
      ],
      actual_hours: 8, balance: 8,
    }]);
    render(<MonthlyJournal userId="u1" isAdminView />);
    fireEvent.click(await screen.findByTitle('18:00–22:00 bearbeiten'));
    const select = await screen.findByDisplayValue('Arbeit');
    expect(Array.from((select as HTMLSelectElement).options).map(o => o.value)).toEqual(['work']);
  });

  it('Mitarbeiterin beantragt die Loeschung des bearbeiteten, nicht des ersten Eintrags', async () => {
    mockJournal([{
      ...sunday,
      time_entries: [
        { id: 'e1', start_time: '08:00', end_time: '12:00', break_minutes: 0, net_hours: 4 },
        { id: 'e2', start_time: '18:00', end_time: '22:00', break_minutes: 0, net_hours: 4 },
      ],
      actual_hours: 8, balance: 8,
    }]);
    postMock.mockResolvedValue({ data: {} });
    render(<MonthlyJournal />);
    fireEvent.click(await screen.findByTitle('18:00–22:00 bearbeiten'));
    fireEvent.click(screen.getByTitle('Löschen'));
    // antrag-06: das Antragsformular verlangt die Begründung der Person — kein
    // erfundener Standardtext mehr.
    fireEvent.change(await screen.findByLabelText(/Begründung/), { target: { value: 'doppelt gestempelt' } });
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await confirmRequest();

    await waitFor(() => expect(postMock).toHaveBeenCalledWith('/change-requests', expect.objectContaining({
      request_type: 'delete', time_entry_id: 'e2', reason: 'doppelt gestempelt',
    })));
    expect(postMock).not.toHaveBeenCalledWith(expect.anything(), expect.objectContaining({
      reason: 'Eintrag fehlerhaft erfasst',
    }));
  });
});

// Release-Review 1.19.2 (vorbestehend, seit #479 auch an Wochenenden): auf einem
// Misch-Tag hielt der Speicherpfad das Bearbeiten des Zeiteintrags fuer einen
// Wechsel Abwesenheit -> Arbeit — er legte einen ZWEITEN Eintrag an und loeschte
// die Abwesenheit.
describe('<MonthlyJournal /> Misch-Tag bearbeiten', () => {
  it('aendert den Zeiteintrag per PUT und laesst die Abwesenheit stehen', async () => {
    mockJournal([{
      ...validDay,
      date: '2026-06-10',
      type: 'mixed' as const,
      time_entries: [{ id: 'te1', start_time: '08:00', end_time: '12:00', break_minutes: 0, net_hours: 4 }],
      absences: [{ id: 'ab1', type: 'vacation', hours: 4, start_time: null, end_time: null }],
    }]);
    putMock.mockResolvedValue({ data: {} });
    const { container } = render(<MonthlyJournal userId="u1" isAdminView />);
    fireEvent.click(await screen.findByTitle('08:00–12:00 bearbeiten'));
    const [, bis] = Array.from(container.querySelectorAll('input[type="time"]'));
    fireEvent.change(bis, { target: { value: '12:30' } });
    fireEvent.click(screen.getByTitle('Speichern'));

    await waitFor(() => expect(putMock).toHaveBeenCalledWith(
      '/admin/time-entries/te1', expect.objectContaining({ end_time: '12:30' }),
    ));
    expect(postMock).not.toHaveBeenCalled();
    expect(deleteMock).not.toHaveBeenCalled();
  });
});

// P18, Entschieden 2026-10-11 (Produktinhaber): ein echtes Ende 23:59 ist bei
// einem automatisch geschlossenen Eintrag eintragbar — der Server wertet jedes
// Ende außer dem gespeicherten wirksamen als Korrektur. Voraussetzung: das
// Journal legt nie das Rohende 23:59 ins Feld, sondern das WIRKSAME Ende — in
// der Verwaltungsansicht (PUT, auch über die §4-Rückfrage submitWithBreakWaiver)
// wie im Antrag der Mitarbeitenden.
describe('<MonthlyJournal /> automatisch geschlossener Eintrag (P18)', () => {
  const autoClosedDay = {
    ...validDay,
    date: '2026-06-01',
    time_entries: [{
      id: 'te-auto', start_time: '08:00', end_time: '18:15', raw_start_time: null,
      raw_end_time: '23:59', break_minutes: 0, net_hours: 7.75,
      uncredited_minutes: 150, not_credited_minutes: 150, auto_closed: true,
    }],
  };

  it('Verwaltung: „Bis" = wirksames Ende, der PUT schickt 18:15', async () => {
    mockJournal([autoClosedDay]);
    putMock.mockResolvedValue({ data: {} });
    const { container } = render(<MonthlyJournal userId="u1" isAdminView />);
    fireEvent.click(await screen.findByTitle('08:00–18:15 bearbeiten'));
    const [, bis] = Array.from(container.querySelectorAll('input[type="time"]')) as HTMLInputElement[];
    expect(bis.value).toBe('18:15');
    fireEvent.click(screen.getByTitle('Speichern'));
    await waitFor(() => expect(putMock).toHaveBeenCalledWith(
      '/admin/time-entries/te-auto', expect.objectContaining({ end_time: '18:15' }),
    ));
  });

  it('Mitarbeitende: der Antrag schickt das wirksame Ende 18:15', async () => {
    mockJournal([autoClosedDay]);
    postMock.mockResolvedValue({ data: {} });
    const { container } = render(<MonthlyJournal />);
    fireEvent.click(await screen.findByTitle('08:00–18:15 bearbeiten'));
    const [, bis] = Array.from(container.querySelectorAll('input[type="time"]')) as HTMLInputElement[];
    expect(bis.value).toBe('18:15');
    fireEvent.click(screen.getByTitle('Speichern'));
    fireEvent.change(screen.getByPlaceholderText('Begründung eingeben (Pflicht)'), {
      target: { value: 'Pause nachgetragen' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await confirmRequest();
    await waitFor(() => expect(postMock).toHaveBeenCalledWith('/change-requests/', expect.objectContaining({
      request_type: 'update', time_entry_id: 'te-auto', proposed_end_time: '18:15',
    })));
  });
});

describe('<MonthlyJournal /> feste Monatsarbeitszeit (#463)', () => {
  const fixedJournal = { ...validJournal, use_fixed_monthly_target: true };

  it('beschriftet die Spalte als "Geplant" und laesst den Tages-Saldo weg', async () => {
    getMock.mockResolvedValue({ data: fixedJournal });
    render(<MonthlyJournal />);

    await waitFor(() => expect(screen.getByRole('columnheader', { name: 'Geplant' })).toBeInTheDocument());
    expect(screen.queryByRole('columnheader', { name: 'Soll' })).not.toBeInTheDocument();
    expect(screen.queryByRole('columnheader', { name: 'Saldo' })).not.toBeInTheDocument();
  });

  it('erklaert, dass die Monatsuebersicht verbindlich ist', async () => {
    getMock.mockResolvedValue({ data: fixedJournal });
    render(<MonthlyJournal />);

    await waitFor(() => expect(screen.getByText(/Feste Monatsarbeitszeit aktiv/)).toBeInTheDocument());
    expect(screen.getByText(/Monatsübersicht/)).toBeInTheDocument();
  });

  it('laesst die normale Ansicht unveraendert', async () => {
    getMock.mockResolvedValue({ data: validJournal });
    render(<MonthlyJournal />);

    await waitFor(() => expect(screen.getByRole('columnheader', { name: 'Soll' })).toBeInTheDocument());
    expect(screen.getByRole('columnheader', { name: 'Saldo' })).toBeInTheDocument();
    expect(screen.queryByText(/Feste Monatsarbeitszeit aktiv/)).not.toBeInTheDocument();
  });

  // Tracker-Nachtrag zu 2d75bbe4: das Backend schreibt einem Feiertag auf
  // einem geplanten Tag die Planstunden gut (Geplant + Ist), die Tageszeile
  // blendete an Wochenend-/Feiertagen aber jede Zahl pauschal aus.
  it('zeigt an einem Feiertag die gutgeschriebenen Planstunden', async () => {
    const holiday = {
      ...validDay, date: '2026-06-04', type: 'holiday' as const,
      is_holiday: true, holiday_name: 'Fronleichnam',
      actual_hours: 6, target_hours: 6, balance: 0,
    };
    getMock.mockResolvedValue({ data: { ...fixedJournal, days: [holiday] } });
    render(<MonthlyJournal />);

    const row = (await screen.findByText('Fronleichnam')).closest('tr')!;
    expect(cellText(row, 'Ist')).toMatch(/^6/);
    expect(cellText(row, 'Geplant')).toMatch(/^6/);
  });

  it('laesst einen Feiertag ohne Stunden leer', async () => {
    const holiday = {
      ...validDay, date: '2026-06-04', type: 'holiday' as const,
      is_holiday: true, holiday_name: 'Fronleichnam',
      actual_hours: 0, target_hours: 0, balance: 0,
    };
    getMock.mockResolvedValue({ data: { ...fixedJournal, days: [holiday] } });
    render(<MonthlyJournal />);

    const row = (await screen.findByText('Fronleichnam')).closest('tr')!;
    expect(cellText(row, 'Ist')).toBe('');
    expect(cellText(row, 'Geplant')).toBe('');
  });

  it('faellt ohne das Feld auf die normale Ansicht zurueck (aeltere Antwort)', async () => {
    getMock.mockResolvedValue({ data: { ...validJournal, use_fixed_monthly_target: undefined } });
    render(<MonthlyJournal />);

    await waitFor(() => expect(screen.getByRole('columnheader', { name: 'Soll' })).toBeInTheDocument());
  });
});

describe('<MonthlyJournal /> §10-Ausnahmegrund (#485)', () => {
  const sunday = {
    ...validDay, date: '2026-06-07', weekday: 'So', type: 'weekend' as const,
    actual_hours: 0, target_hours: 0, balance: 0,
  };
  const saturday = { ...sunday, date: '2026-06-06', weekday: 'Sa' };
  const holiday = {
    ...validDay, date: '2026-06-04', weekday: 'Do', type: 'holiday' as const,
    is_holiday: true, holiday_name: 'Fronleichnam',
    actual_hours: 0, target_hours: 0, balance: 0,
  };
  const label = 'Ausnahmegrund (§10 ArbZG)';

  it('Admin traegt am Sonntag einen Eintrag mit Ausnahmegrund ein', async () => {
    mockJournal([sunday]);
    postMock.mockResolvedValue({ data: { warnings: [] } });
    const { container } = render(<MonthlyJournal userId="u1" isAdminView />);
    fireEvent.click(await screen.findByTitle('Weiteren Eintrag hinzufügen'));
    const [von, bis] = Array.from(container.querySelectorAll('input[type="time"]'));
    fireEvent.change(von, { target: { value: '09:00' } });
    fireEvent.change(bis, { target: { value: '13:00' } });
    fireEvent.change(screen.getByLabelText(label), { target: { value: 'KV-Notdienst' } });
    fireEvent.click(screen.getByTitle('Hinzufügen'));

    await waitFor(() => expect(postMock).toHaveBeenCalledWith(
      '/admin/users/u1/time-entries',
      expect.objectContaining({ date: '2026-06-07', sunday_exception_reason: 'KV-Notdienst' }),
    ));
  });

  it('Bearbeiten belegt den gespeicherten Grund vor und schickt ihn mit', async () => {
    mockJournal([{
      ...sunday,
      time_entries: [{ id: 'e1', start_time: '09:00', end_time: '13:00', break_minutes: 0,
        net_hours: 4, sunday_exception_reason: 'Notdienst' }],
      actual_hours: 4, balance: 4,
    }]);
    putMock.mockResolvedValue({ data: { warnings: [] } });
    render(<MonthlyJournal userId="u1" isAdminView />);
    fireEvent.click(await screen.findByTitle('09:00–13:00 bearbeiten'));
    expect(screen.getByLabelText(label)).toHaveValue('Notdienst');
    fireEvent.click(screen.getByTitle('Speichern'));

    await waitFor(() => expect(putMock).toHaveBeenCalledWith(
      '/admin/time-entries/e1',
      expect.objectContaining({ sunday_exception_reason: 'Notdienst' }),
    ));
  });

  it('Mitarbeiterin beantragt Feiertagsarbeit mit Ausnahmegrund', async () => {
    mockJournal([holiday]);
    postMock.mockResolvedValue({ data: {} });
    const { container } = render(<MonthlyJournal />);
    fireEvent.click(await screen.findByTitle('Eintrag anlegen'));
    const [von, bis] = Array.from(container.querySelectorAll('input[type="time"]'));
    fireEvent.change(von, { target: { value: '09:00' } });
    fireEvent.change(bis, { target: { value: '13:00' } });
    fireEvent.change(screen.getByLabelText(label), { target: { value: 'Notdienst' } });
    fireEvent.click(screen.getByTitle('Speichern'));
    fireEvent.change(screen.getByPlaceholderText('Begründung eingeben (Pflicht)'), {
      target: { value: 'Dienst nachgetragen' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await confirmRequest();

    await waitFor(() => expect(postMock).toHaveBeenCalledWith('/change-requests/', expect.objectContaining({
      proposed_date: '2026-06-04',
      proposed_sunday_exception_reason: 'Notdienst',
    })));
  });

  // antrag-07: meldet der Server einen §4-Pausenfehler, bietet der Antrag im Journal
  // die dokumentierte Ausnahme an (wie das Antragsformular) und sendet sie mit.
  it('Mitarbeiterin: §4-Pausenfehler blendet das Ausnahme-Feld ein und sendet den Grund', async () => {
    mockJournal([holiday]);
    postMock.mockRejectedValueOnce({ response: { status: 400, data: { detail:
      'Bei mehr als 6 Stunden Arbeitszeit ist eine Pause von mindestens 30 Minuten erforderlich (ArbZG §4).' } } });
    postMock.mockResolvedValue({ data: {} });
    const { container } = render(<MonthlyJournal />);
    fireEvent.click(await screen.findByTitle('Eintrag anlegen'));
    const [von, bis] = Array.from(container.querySelectorAll('input[type="time"]'));
    fireEvent.change(von, { target: { value: '07:00' } });
    fireEvent.change(bis, { target: { value: '14:30' } });
    fireEvent.change(screen.getByLabelText(label), { target: { value: 'Notdienst' } });
    fireEvent.click(screen.getByTitle('Speichern'));
    fireEvent.change(screen.getByPlaceholderText('Begründung eingeben (Pflicht)'), {
      target: { value: 'Dienst nachgetragen' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await confirmRequest();
    const waiver = await screen.findByLabelText('Pflicht-Pause war nicht möglich – Begründung');
    fireEvent.change(waiver, { target: { value: 'Notfall, keine Vertretung da' } });
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await confirmRequest();

    await waitFor(() => expect(postMock).toHaveBeenLastCalledWith('/change-requests/', expect.objectContaining({
      break_waiver_reason: 'Notfall, keine Vertretung da',
    })));
  });

  it('fragt am Samstag (kein Feiertag) nicht nach einem Ausnahmegrund', async () => {
    mockJournal([saturday]);
    render(<MonthlyJournal userId="u1" isAdminView />);
    fireEvent.click(await screen.findByTitle('Weiteren Eintrag hinzufügen'));
    expect(screen.queryByLabelText(label)).toBeNull();
  });

  it('zeigt einen gespeicherten Grund und den Rohstempel in der Zeile', async () => {
    mockJournal([{
      ...sunday,
      time_entries: [{ id: 'e1', start_time: '09:00', end_time: '13:00', break_minutes: 0,
        net_hours: 4, sunday_exception_reason: 'KV-Notdienst', raw_start_time: '08:52' }],
      actual_hours: 4, balance: 4,
    }]);
    render(<MonthlyJournal userId="u1" isAdminView />);
    expect(await screen.findByText('§10: KV-Notdienst')).toBeInTheDocument();
    // Von–Bis-Spalte und Mobilzeile (Gesamtreview PR2, Fund 9)
    expect(screen.getAllByText(/gestempelt 08:52/)).toHaveLength(2);
  });
});

const k7Entry = {
  id: 'te1', start_time: '07:45', end_time: '18:15', break_minutes: 0, net_hours: 8,
  raw_start_time: '07:00', raw_end_time: '19:00', uncredited_minutes: 150,
  not_credited_minutes: 240, credit_override: false, auto_closed: false,
};
const creditJournal = { ...validJournal, days: [{ ...validDay, time_entries: [k7Entry] }] };

describe('<MonthlyJournal /> nicht angerechnete Zeit (Spec 13.1, PR2)', () => {
  it('zeigt die Zeile „nicht angerechnet" am Eintrag', async () => {
    getMock.mockResolvedValue({ data: creditJournal });
    render(<MonthlyJournal userId="u1" isAdminView={false} />);
    // Von–Bis-Spalte und Mobilzeile (Gesamtreview PR2, Fund 9)
    expect(await screen.findAllByText(
      'gestempelt 07:00–19:00 · angerechnet 8:00 h (07:45–18:15) · 4:00 h nicht angerechnet, davon 2:30 h zwischen den Blöcken',
    )).toHaveLength(2);
  });
});

describe('<MonthlyJournal /> Anerkennen und Monatssumme (Spec 13.2/13.3)', () => {
  const withTotal = (total: number) => ({
    ...creditJournal,
    monthly_summary: { ...creditJournal.monthly_summary, not_credited_minutes_total: total },
  });

  it('Admin-Ansicht: „Anerkennen" am Eintrag und die Summenzeile', async () => {
    getMock.mockResolvedValue({ data: withTotal(450) });
    render(<MonthlyJournal userId="u1" isAdminView />);
    expect(await screen.findAllByRole('button', { name: 'Anerkennen' })).toHaveLength(2); // + Mobilzeile
    expect(screen.getByText('Anwesenheit nicht angerechnet: 7:30 h')).toBeInTheDocument();
  });

  it('Admin-Ansicht: nach dem Anerkennen lädt das Journal neu', async () => {
    getMock.mockResolvedValue({ data: withTotal(450) });
    postMock.mockResolvedValue({ data: { warnings: [] } });
    render(<MonthlyJournal userId="u1" isAdminView />);
    fireEvent.click((await screen.findAllByRole('button', { name: 'Anerkennen' }))[0]);
    const journalCalls = () => getMock.mock.calls.filter(c => String(c[0]).includes('/journal')).length;
    const before = journalCalls();
    fireEvent.click(screen.getByRole('button', { name: 'Zeit anerkennen' }));
    await waitFor(() => expect(postMock).toHaveBeenCalledWith('/admin/time-entries/te1/credit-override'));
    await waitFor(() => expect(journalCalls()).toBeGreaterThan(before));
  });

  // Spec 17.7 / Review Task 15: nicht nur auf Komponentenebene — ein Journal-seitiger
  // Fehler (Mapping/Typ verliert `auto_closed`) fiele sonst nicht auf.
  it('Admin-Ansicht: „Anerkennen" ist bei automatisch geschlossenen Einträgen deaktiviert (P18)', async () => {
    // Endseite bei auto_closed ausgenommen (P19): 150 Lücke + 45 vorne = 195.
    const autoClosed = { ...k7Entry, auto_closed: true, not_credited_minutes: 195 };
    getMock.mockResolvedValue({
      data: { ...withTotal(195), days: [{ ...validDay, time_entries: [autoClosed] }] },
    });
    render(<MonthlyJournal userId="u1" isAdminView />);
    const buttons = await screen.findAllByRole('button', { name: 'Anerkennen' });
    expect(buttons).toHaveLength(2); // + Mobilzeile
    buttons.forEach((b) => expect(b).toBeDisabled());
    expect(screen.getAllByText(AUTO_CLOSED_HINT)).toHaveLength(2);
  });

  it('Mitarbeiter-Ansicht: kein „Anerkennen"; ohne nicht angerechnete Zeit keine Summenzeile', async () => {
    getMock.mockResolvedValue({ data: withTotal(0) });
    render(<MonthlyJournal userId="u1" isAdminView={false} />);
    await screen.findAllByText(/gestempelt 07:00–19:00/);
    expect(screen.queryByRole('button', { name: 'Anerkennen' })).not.toBeInTheDocument();
    expect(screen.queryByText(/Anwesenheit nicht angerechnet/)).not.toBeInTheDocument();
  });
});

describe('<MonthlyJournal /> Anrechnung beantragen (Spec P21)', () => {
  function mockMe(journal: unknown) {
    getMock.mockImplementation((url: string) =>
      String(url).startsWith('/journal/me')
        ? Promise.resolve({ data: journal })
        : Promise.resolve({ data: [] }));
  }

  it('Mitarbeiter-Ansicht: öffnet den Antrag mit den Rohstempeln', async () => {
    mockMe(creditJournal);
    render(<MonthlyJournal userId="u1" isAdminView={false} />);
    fireEvent.click((await screen.findAllByRole('button', { name: 'Anrechnung beantragen' }))[0]);
    expect(await screen.findByRole('heading', { name: 'Änderungsantrag: Anrechnung beantragen' })).toBeInTheDocument();
    expect((screen.getByLabelText('Von') as HTMLInputElement).value).toBe('07:00');
  });

  it('sendet den Antrag mit Kennzeichen, ohne die (unbekannte) Notiz zu überschreiben, und lädt neu', async () => {
    mockMe(creditJournal);
    postMock.mockResolvedValue({ data: {} });
    render(<MonthlyJournal userId="u1" isAdminView={false} />);
    fireEvent.click((await screen.findAllByRole('button', { name: 'Anrechnung beantragen' }))[0]);
    fireEvent.change(screen.getByPlaceholderText('Warum ist diese Änderung notwendig?'), {
      target: { value: 'Patientin in der Mittagspause versorgt' },
    });
    const journalCalls = () => getMock.mock.calls.filter(c => String(c[0]).includes('/journal')).length;
    const before = journalCalls();
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await confirmRequest();
    await waitFor(() => expect(postMock).toHaveBeenCalledWith('/change-requests', expect.objectContaining({
      request_type: 'update', time_entry_id: 'te1', proposed_date: '2026-06-01',
      proposed_start_time: '07:00', proposed_end_time: '19:00', request_credit_override: true,
      proposed_note: null,
    })));
    await waitFor(() => expect(toastSuccess).toHaveBeenCalledWith('Antrag auf Anrechnung eingereicht'));
    await waitFor(() => expect(journalCalls()).toBeGreaterThan(before));
  });

  // Gesamtreview PR2 (Fund 1): der Lückentext beim Ausstempeln verweist auf
  // die Aktion — sie gilt auch am heutigen, geschlossenen Eintrag.
  it('Mitarbeiter-Ansicht: auch am heutigen Tag', async () => {
    const today = format(new Date(), 'yyyy-MM-dd');
    mockMe({ ...creditJournal, days: [{ ...validDay, date: today, time_entries: [k7Entry] }] });
    render(<MonthlyJournal userId="u1" isAdminView={false} />);
    fireEvent.click((await screen.findAllByRole('button', { name: 'Anrechnung beantragen' }))[0]);
    expect((await screen.findByLabelText('Datum') as HTMLInputElement).value).toBe(today);
  });

  it('anerkannte Einträge und die Admin-Ansicht bieten die Aktion nicht an', async () => {
    mockMe({ ...creditJournal, days: [{ ...validDay, time_entries: [{ ...k7Entry, credit_override: true }] }] });
    const { unmount } = render(<MonthlyJournal userId="u1" isAdminView={false} />);
    await screen.findAllByText('anerkannt');
    expect(screen.queryByRole('button', { name: 'Anrechnung beantragen' })).not.toBeInTheDocument();
    unmount();

    getMock.mockResolvedValue({ data: creditJournal });
    render(<MonthlyJournal userId="u1" isAdminView />);
    await screen.findAllByRole('button', { name: 'Anerkennen' });
    expect(screen.queryByRole('button', { name: 'Anrechnung beantragen' })).not.toBeInTheDocument();
  });
});

// Gesamtreview PR2 (Fund 9): die Spalte „Von–Bis" ist unterhalb von md
// ausgeblendet, eine Mobil-Alternative gab es nicht — auf dem Telefon fehlten
// Eintragszeile, „Anrechnung beantragen" und „Anerkennen". Eine eigene Zeile
// (md:hidden) unter dem Tag trägt sie dort; am Desktop bleibt alles in der Spalte.
describe('<MonthlyJournal /> nicht angerechnete Zeit auf schmalen Bildschirmen (Fund 9)', () => {
  const inMobileRow = (el: HTMLElement) => !!el.closest('tr')?.className.split(/\s+/).includes('md:hidden');
  const inDesktopCell = (el: HTMLElement) => !!el.closest('td')?.className.includes('hidden md:table-cell');

  it('Mitarbeiter-Ansicht: Zeile und „Anrechnung beantragen" auch unterhalb von md', async () => {
    getMock.mockResolvedValue({ data: creditJournal });
    render(<MonthlyJournal userId="u1" isAdminView={false} />);
    const buttons = await screen.findAllByRole('button', { name: 'Anrechnung beantragen' });
    expect(buttons).toHaveLength(2);
    expect(buttons.filter(inMobileRow)).toHaveLength(1);
    expect(buttons.filter(inDesktopCell)).toHaveLength(1);
    const notes = screen.getAllByText(/^gestempelt 07:00–19:00/);
    expect(notes.filter(inMobileRow)).toHaveLength(1);
    // Mobil fehlt die Von–Bis-Spalte — die Zeile nennt die angerechnete Spanne mit.
    const mobileRow = buttons.find(inMobileRow)!.closest('tr')!;
    expect(mobileRow.textContent).toContain('07:45–18:15');
  });

  it('Admin-Ansicht: „Anerkennen" auch unterhalb von md', async () => {
    getMock.mockResolvedValue({ data: creditJournal });
    render(<MonthlyJournal userId="u1" isAdminView />);
    const buttons = await screen.findAllByRole('button', { name: 'Anerkennen' });
    expect(buttons.filter(inMobileRow)).toHaveLength(1);
    expect(buttons.filter(inDesktopCell)).toHaveLength(1);
  });

  it('ohne Kappung keine zusätzliche Mobilzeile', async () => {
    getMock.mockResolvedValue({ data: { ...validJournal, days: [{ ...validDay, time_entries: [{
      id: 'te2', start_time: '08:00', end_time: '16:30', break_minutes: 30, net_hours: 8,
    }] }] } });
    const { container } = render(<MonthlyJournal userId="u1" isAdminView={false} />);
    await screen.findByText('08:00–16:30');
    expect(container.querySelectorAll('tr.md\\:hidden')).toHaveLength(0);
  });
});

// Gesamtreview 1.20 (Fund 15): die Von–Bis-Spalte ist whitespace-nowrap (die
// Spanne „08:00–17:00" soll nicht umbrechen). Die langen Hinweiszeilen darin
// (RawStampNote, „Anerkennen" samt Auto-Close-Hinweis, §10-Grund) erbten das
// und machten die Tabelle mehrere hundert Pixel breiter — Saldo und Aktionen
// nur noch per Querscrollen. Sie brechen jetzt in einem eigenen Container um.
describe('<MonthlyJournal /> Hinweiszeilen in der Von–Bis-Spalte brechen um (Fund 15)', () => {
  const inDesktopCell = (el: HTMLElement) => !!el.closest('td')?.className.includes('hidden md:table-cell');
  /** Liegt zwischen `el` und seiner Tabellenzelle ein Container, der den Umbruch wieder erlaubt? */
  const wraps = (el: HTMLElement) => {
    for (let n: HTMLElement | null = el; n && n.tagName !== 'TD'; n = n.parentElement) {
      if (n.classList.contains('whitespace-normal')) return true;
    }
    return false;
  };

  it('Eintragszeile, „Anerkennen", Auto-Close-Hinweis und §10-Grund dürfen umbrechen', async () => {
    const autoClosed = {
      ...k7Entry, auto_closed: true, not_credited_minutes: 195,
      sunday_exception_reason: 'Notdienst wegen Ausfall der Vertretung',
    };
    getMock.mockResolvedValue({ data: { ...validJournal, days: [{ ...validDay, time_entries: [autoClosed] }] } });
    render(<MonthlyJournal userId="u1" isAdminView />);
    const button = (await screen.findAllByRole('button', { name: 'Anerkennen' })).find(inDesktopCell)!;
    expect(wraps(button)).toBe(true);
    const note = screen.getAllByText(/^eingestempelt 07:00, nicht ausgestempelt/).find(inDesktopCell)!;
    expect(wraps(note)).toBe(true);
    const hint = screen.getAllByText(AUTO_CLOSED_HINT).find(inDesktopCell)!;
    expect(wraps(hint)).toBe(true);
    const reason = screen.getByText('§10: Notdienst wegen Ausfall der Vertretung');
    expect(wraps(reason)).toBe(true);
  });

  it('Kontrolle: die Zeitspanne selbst bleibt einzeilig', async () => {
    getMock.mockResolvedValue({ data: { ...validJournal, days: [{ ...validDay, time_entries: [{
      id: 'te2', start_time: '08:00', end_time: '16:30', break_minutes: 30, net_hours: 8,
    }] }] } });
    render(<MonthlyJournal userId="u1" isAdminView={false} />);
    const span = await screen.findByText('08:00–16:30');
    expect(wraps(span)).toBe(false);
    expect(span.closest('td')!.className).toContain('whitespace-nowrap');
  });
});

// #538 (A1-02): die Überschneidungs-Sperre des Servers bleibt am Journal stehen.
describe('<MonthlyJournal /> Überschneidung (Audit 2026-11-07)', () => {
  it('zeigt die 409-Sperre als Hinweis im Journal, nicht nur als Toast', async () => {
    mockJournal([{ ...validDay, time_entries: [{ id: 'e1', start_time: '08:00', end_time: '12:00', break_minutes: 0, net_hours: 4 }] }]);
    const detail = 'Überschneidung mit dem Eintrag 08:00–12:00 am 01.06.2026: Zeiteinträge einer Person dürfen sich nicht überschneiden. Bitte die Zeiten anpassen oder den vorhandenen Eintrag bearbeiten.';
    postMock.mockRejectedValue({ response: { status: 409, data: { detail } } });
    const { container } = render(<MonthlyJournal userId="u1" isAdminView />);
    fireEvent.click(await screen.findByTitle('Weiteren Eintrag hinzufügen'));
    const [von, bis] = Array.from(container.querySelectorAll('input[type="time"]'));
    fireEvent.change(von, { target: { value: '11:00' } });
    fireEvent.change(bis, { target: { value: '13:00' } });
    fireEvent.click(screen.getByTitle('Hinzufügen'));
    expect(await screen.findByRole('alert')).toHaveTextContent(detail);
    expect(toastError).toHaveBeenCalledWith(detail);
  });
});

// P1.1: an einem vergangenen Tag mit Abwesenheit lief „Löschen" für
// Mitarbeitende ins Leere (handleEmployeeDelete kannte nur Zeiteinträge).
describe('<MonthlyJournal /> Löschung einer vergangenen Abwesenheit beantragen (P1.1)', () => {
  const sickDay = {
    ...validDay, date: '2026-06-03', weekday: 'Mi', type: 'sick' as const,
    absences: [{ id: 'a1', type: 'sick', hours: 8, start_time: null, end_time: null }],
  };

  it('bietet an der Abwesenheit „Löschung beantragen" an und sendet absence_id', async () => {
    mockJournal([sickDay]);
    postMock.mockResolvedValue({ data: {} });
    render(<MonthlyJournal />);
    fireEvent.click(await screen.findByTitle('Löschung beantragen: Krank'));
    const dialog = await screen.findByRole('dialog', { name: 'Änderungsantrag: Löschung beantragen' });
    fireEvent.change(within(dialog).getByLabelText(/Begründung/), { target: { value: 'War im Dienst' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Weiter' }));
    await confirmRequest();
    await waitFor(() => expect(postMock).toHaveBeenCalledWith('/change-requests/', {
      request_type: 'delete', entry_kind: 'absence', absence_id: 'a1', reason: 'War im Dienst',
    }));
  });

  it('„Löschen" im Bearbeitungsmodus öffnet denselben Antrag', async () => {
    mockJournal([sickDay]);
    render(<MonthlyJournal />);
    fireEvent.click(await screen.findByTitle('Krank bearbeiten'));
    fireEvent.click(screen.getByTitle('Löschen'));
    expect(await screen.findByRole('dialog', { name: 'Änderungsantrag: Löschung beantragen' })).toBeInTheDocument();
  });

  it('nicht an Betriebsferien-Tagen (ändert nur die Verwaltung)', async () => {
    mockJournal([{ ...sickDay, type: 'vacation' as const,
      absences: [{ id: 'c1', type: 'vacation', hours: 8, start_time: null, end_time: null, closure_day: true }] }]);
    render(<MonthlyJournal />);
    fireEvent.click(await screen.findByTitle('Urlaub bearbeiten'));
    expect(screen.queryByTitle('Löschung beantragen: Urlaub')).toBeNull();
    expect(screen.queryByTitle('Löschen')).toBeNull();
  });

  it('nicht für heute und künftige Tage (dort löscht die Person direkt im Kalender)', async () => {
    const today = format(new Date(), 'yyyy-MM-dd');
    const future = format(new Date(Date.now() + 3 * 86400000), 'yyyy-MM-dd');
    mockJournal([
      { ...sickDay, type: 'training' as const,
        absences: [{ id: 'a-past', type: 'training', hours: 8, start_time: null, end_time: null }] },
      { ...sickDay, date: today, absences: [{ id: 'a-today', type: 'sick', hours: 8, start_time: null, end_time: null }] },
      { ...sickDay, date: future, absences: [{ id: 'a-future', type: 'vacation', hours: 8, start_time: null, end_time: null }] },
    ]);
    render(<MonthlyJournal />);
    // Der vergangene Tag bietet den Antrag an, heute und der künftige Tag nicht.
    expect(await screen.findByTitle('Löschung beantragen: Fortbildung')).toBeInTheDocument();
    expect(screen.queryByTitle('Löschung beantragen: Krank')).toBeNull();
    expect(screen.queryByTitle('Löschung beantragen: Urlaub')).toBeNull();
  });

  it('mehrere Abwesenheiten am Tag: kein „Löschen" im Bearbeitungsmodus, Auswahl am Papierkorb je Abwesenheit', async () => {
    mockJournal([{ ...sickDay, absences: [
      { id: 'a1', type: 'sick', hours: 4, start_time: null, end_time: null },
      { id: 'a2', type: 'training', hours: 4, start_time: null, end_time: null },
    ] }]);
    postMock.mockResolvedValue({ data: {} });
    render(<MonthlyJournal />);
    fireEvent.click(await screen.findByTitle('Löschung beantragen: Fortbildung'));
    const dialog = await screen.findByRole('dialog', { name: 'Änderungsantrag: Löschung beantragen' });
    fireEvent.change(within(dialog).getByLabelText(/Begründung/), { target: { value: 'War im Dienst' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Weiter' }));
    await confirmRequest();
    await waitFor(() => expect(postMock).toHaveBeenCalledWith('/change-requests/', expect.objectContaining({
      absence_id: 'a2',
    })));
    fireEvent.click(screen.getByTitle('Krank bearbeiten'));
    expect(screen.queryByTitle('Löschen')).toBeNull();
  });

  it('Admins löschen weiter direkt (kein Antrag)', async () => {
    mockJournal([sickDay]);
    render(<MonthlyJournal userId="u1" isAdminView />);
    await screen.findByTitle('Krank bearbeiten');
    expect(screen.queryByTitle('Löschung beantragen: Krank')).toBeNull();
  });
});

describe('<MonthlyJournal /> vergessene Abwesenheit beantragen (Doku-Prüfung 2026-12-22)', () => {
  const emptyDay = {
    ...validDay, date: '2026-06-03', weekday: 'Mi', type: 'empty' as const,
    time_entries: [], absences: [], target_hours: 5,
  };

  it('leerer vergangener Tag: „Krank" wählbar, Antrag trägt das Tagessoll', async () => {
    mockJournal([emptyDay]);
    postMock.mockResolvedValue({ data: {} });
    render(<MonthlyJournal userId="u1" isAdminView={false} />);
    fireEvent.click(await screen.findByTitle('Eintrag anlegen'));
    const select = screen.getByLabelText('Art des Eintrags');
    expect(within(select).queryByText('Urlaub')).toBeNull();
    fireEvent.change(select, { target: { value: 'sick' } });
    expect(screen.queryByPlaceholderText('Stunden')).toBeNull();
    fireEvent.click(screen.getByTitle('Speichern'));
    fireEvent.change(screen.getByPlaceholderText('Begründung eingeben (Pflicht)'), { target: { value: 'War krank' } });
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await confirmRequest();
    await waitFor(() => expect(postMock).toHaveBeenCalledWith('/change-requests/', {
      request_type: 'create', entry_kind: 'absence', reason: 'War krank', proposed_date: '2026-06-03',
      proposed_absence_type: 'sick', proposed_absence_hours: 5, reason_id: null,
    }));
  });

  it('Tag ohne Soll: Antrag trägt 0 statt 8 Stunden', async () => {
    mockJournal([{ ...emptyDay, target_hours: 0 }]);
    postMock.mockResolvedValue({ data: {} });
    render(<MonthlyJournal userId="u1" isAdminView={false} />);
    fireEvent.click(await screen.findByTitle('Eintrag anlegen'));
    fireEvent.change(screen.getByLabelText('Art des Eintrags'), { target: { value: 'overtime' } });
    fireEvent.click(screen.getByTitle('Speichern'));
    fireEvent.change(screen.getByPlaceholderText('Begründung eingeben (Pflicht)'), { target: { value: 'Ausgleich' } });
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await confirmRequest();
    await waitFor(() => expect(postMock).toHaveBeenCalledWith('/change-requests/',
      expect.objectContaining({ proposed_absence_type: 'overtime', proposed_absence_hours: 0 })));
  });

  it('Wechsel von Arbeit auf Krank verwirft die §4-Rückfrage', async () => {
    mockJournal([emptyDay]);
    postMock.mockReset();
    postMock.mockRejectedValueOnce({ response: { status: 400, data: { detail:
      'Bei mehr als 6 Stunden Arbeitszeit ist eine Pause von mindestens 30 Minuten erforderlich (ArbZG §4).' } } });
    postMock.mockResolvedValue({ data: {} });
    const { container } = render(<MonthlyJournal userId="u1" isAdminView={false} />);
    fireEvent.click(await screen.findByTitle('Eintrag anlegen'));
    const [von, bis] = Array.from(container.querySelectorAll('input[type="time"]'));
    fireEvent.change(von, { target: { value: '08:00' } });
    fireEvent.change(bis, { target: { value: '15:00' } });
    fireEvent.click(screen.getByTitle('Speichern'));
    fireEvent.change(screen.getByPlaceholderText('Begründung eingeben (Pflicht)'), { target: { value: 'Vergessen' } });
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await confirmRequest();
    expect(await screen.findByText(/begründen Sie dies unten/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Art des Eintrags'), { target: { value: 'sick' } });
    expect(screen.queryByText(/begründen Sie dies unten/)).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await confirmRequest();
    await waitFor(() => expect(postMock).toHaveBeenLastCalledWith('/change-requests/',
      expect.objectContaining({ entry_kind: 'absence', proposed_absence_type: 'sick' })));
  });

  it('am Wochenende nur „Arbeit"', async () => {
    mockJournal([{ ...emptyDay, date: '2026-06-06', weekday: 'Sa', type: 'weekend' as const, target_hours: 0 }]);
    render(<MonthlyJournal userId="u1" isAdminView={false} />);
    fireEvent.click(await screen.findByTitle('Eintrag anlegen'));
    expect(within(screen.getByLabelText('Art des Eintrags')).queryByText('Krank')).toBeNull();
  });

  it('Tag mit Zeiteintrag: keine Auswahl der Art (kein kollidierender CREATE-Antrag)', async () => {
    mockJournal([{ ...validDay, date: '2026-06-03', weekday: 'Mi', type: 'work' as const,
      time_entries: [{ id: 'e1', start_time: '08:00', end_time: '12:00', break_minutes: 0, net_hours: 4 }] }]);
    render(<MonthlyJournal userId="u1" isAdminView={false} />);
    fireEvent.click(await screen.findByTitle('08:00–12:00 bearbeiten'));
    expect(screen.queryByLabelText('Art des Eintrags')).toBeNull();
  });
});

// FE-1 (Release-Review 1.24.0): Bearbeiten einer Abwesenheit mit eigenem Grund.
// `type` traegt dort den Grund-NAMEN — vorher ging der in den Re-POST
// (422), nachdem die Abwesenheit schon geloescht war.
describe('<MonthlyJournal /> eigener Abwesenheitsgrund bearbeiten (FE-1)', () => {
  const reasonDay = {
    ...validDay,
    date: '2026-06-09',
    type: 'other' as const,
    absences: [{
      id: 'ab1', type: 'Kind krank', base_type: 'other', reason_id: 'r1',
      hours: 8, start_time: null, end_time: null,
    }],
  };

  it('belegt Grund vor und schickt Grundtyp + reason_id', async () => {
    const { myReasons } = await import('../api/absenceReasons');
    vi.mocked(myReasons).mockResolvedValueOnce([
      { id: 'r1', name: 'Kind krank', color: null, base_behavior: 'unpaid_free', is_active: true, sort_order: 0, tracks_child_sick_limit: true },
    ]);
    mockJournal([reasonDay]);
    deleteMock.mockResolvedValue({});
    postMock.mockResolvedValue({ data: [{ id: 'ab2', type: 'other', hours: 4 }] });
    render(<MonthlyJournal userId="u1" isAdminView />);
    fireEvent.click(await screen.findByTitle('Kind krank bearbeiten'));
    const select = (await screen.findByDisplayValue('Kind krank')) as HTMLSelectElement;
    expect(select.value).toBe('reason:r1');
    fireEvent.change(screen.getByDisplayValue('8'), { target: { value: '4' } });
    fireEvent.click(screen.getByTitle('Speichern'));

    await waitFor(() => expect(postMock).toHaveBeenCalled());
    const body = postMock.mock.calls[0][1] as { type: string; reason_id: string | null };
    expect(body.type).toBe('other');
    expect(body.reason_id).toBe('r1');
  });

  it('loescht nichts, wenn der Grund nicht mehr aktiv ist', async () => {
    mockJournal([reasonDay]); // myReasons liefert [] — Grund inaktiv
    render(<MonthlyJournal userId="u1" isAdminView />);
    fireEvent.click(await screen.findByTitle('Kind krank bearbeiten'));
    fireEvent.click(screen.getByTitle('Speichern'));

    await waitFor(() => expect(toastError).toHaveBeenCalled());
    expect(deleteMock).not.toHaveBeenCalled();
    expect(postMock).not.toHaveBeenCalled();
  });

  it('loescht nichts bei einem maskierten Typ ohne Grundtyp', async () => {
    mockJournal([{
      ...reasonDay,
      absences: [{ id: 'ab1', type: 'absent', base_type: null, reason_id: null, hours: 8, start_time: null, end_time: null }],
    }]);
    render(<MonthlyJournal userId="u1" isAdminView />);
    fireEvent.click(await screen.findByTitle('Abwesend bearbeiten'));
    fireEvent.click(screen.getByTitle('Speichern'));

    await waitFor(() => expect(toastError).toHaveBeenCalled());
    expect(deleteMock).not.toHaveBeenCalled();
    expect(postMock).not.toHaveBeenCalled();
  });
});

describe('Task 7: headerSlot in der festen Monatsleiste', () => {
  it('rendert headerSlot im sticky-Container der Monatsnavigation', async () => {
    getMock.mockResolvedValue({ data: validJournal });
    render(<MonthlyJournal userId="u1" isAdminView headerSlot={<span>X</span>} />);
    const slot = screen.getByText('X');
    const bar = slot.closest('.sticky') as HTMLElement;
    expect(bar).not.toBeNull();
    expect(within(bar).getByRole('button', { name: 'Vorheriger Monat' })).toBeInTheDocument();
    await waitFor(() => expect(getMock).toHaveBeenCalled());
  });

  it('die Monatsnavigation ist auch ohne headerSlot sticky', async () => {
    getMock.mockResolvedValue({ data: validJournal });
    render(<MonthlyJournal userId="u1" isAdminView />);
    expect(screen.getByRole('button', { name: 'Vorheriger Monat' }).closest('.sticky')).not.toBeNull();
    await waitFor(() => expect(getMock).toHaveBeenCalled());
  });
});

describe('<MonthlyJournal /> Sammel-Anerkennen (Plan 2026-11-21 Task 10)', () => {
  const entry = (id: string, extra: Record<string, unknown> = {}) => ({
    id, start_time: '08:00', end_time: '12:00', raw_start_time: '07:00', raw_end_time: null,
    break_minutes: 0, net_hours: 4, uncredited_minutes: 0, not_credited_minutes: 60,
    credit_override: false, auto_closed: false, ...extra,
  });
  const days = [
    { ...validDay, date: '2026-06-01', time_entries: [entry('te-a')] },
    { ...validDay, date: '2026-06-02', time_entries: [entry('te-b', { not_credited_minutes: 452 })] },
    { ...validDay, date: '2026-06-03', time_entries: [entry('te-auto', { auto_closed: true, raw_end_time: '23:59' })] },
    { ...validDay, date: '2026-06-04', time_entries: [entry('te-done', { credit_override: true })] },
    { ...validDay, date: '2026-06-05', time_entries: [entry('te-full', { raw_start_time: null, not_credited_minutes: 0 })] },
  ];

  it('zeigt in der Mitarbeiteransicht keine Häkchen', async () => {
    mockJournal(days);
    render(<MonthlyJournal userId="u1" />);
    await screen.findByText('01.06.');
    expect(screen.queryAllByRole('checkbox')).toHaveLength(0);
    expect(screen.queryByRole('button', { name: /Alle nicht angerechneten auswählen/ })).toBeNull();
  });

  it('bietet Häkchen nur an anerkennbaren Einträgen an (nicht bei auto_closed)', async () => {
    mockJournal(days);
    render(<MonthlyJournal userId="u1" isAdminView />);
    await screen.findByText('01.06.');
    // Desktop-Spalte und Mobilzeile tragen je ein Häkchen desselben Eintrags.
    expect(screen.getAllByRole('checkbox', { name: /01\.06\./ }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole('checkbox', { name: /02\.06\./ }).length).toBeGreaterThan(0);
    expect(screen.queryAllByRole('checkbox', { name: /03\.06\./ })).toHaveLength(0);
    expect(screen.queryAllByRole('checkbox', { name: /04\.06\./ })).toHaveLength(0);
    expect(screen.queryAllByRole('checkbox', { name: /05\.06\./ })).toHaveLength(0);
  });

  // Nachtrag zu Meldung 6: neben der Monatsauswahl schob die Gruppe die Pfeile weg.
  // jsdom misst kein Layout — die Lage prüft e2e/tests/admin/month-arrows-stay.spec.ts.
  it('die Anerkennen-Gruppe steht in einer eigenen Zeile der festen Leiste', async () => {
    mockJournal(days);
    render(<MonthlyJournal userId="u1" isAdminView headerSlot={<span>X</span>} />);
    await screen.findByText('01.06.');
    const group = screen.getByRole('button', { name: 'Alle nicht angerechneten auswählen' }).parentElement as HTMLElement;
    expect(group).toHaveClass('basis-full');
    expect(group.parentElement).toHaveClass('sticky', 'flex-wrap');
    expect(within(group).queryByRole('button', { name: 'Vorheriger Monat' })).toBeNull();
  });

  it('„Alle … auswählen" zählt nur erlaubte; Bestätigen sendet die IDs', async () => {
    mockJournal(days);
    postMock.mockResolvedValue({ data: { recognized: 2, already: 0, warnings: ['W1'] } });
    render(<MonthlyJournal userId="u1" isAdminView />);
    await screen.findByText('01.06.');
    const bulk = screen.getByRole('button', { name: 'Ausgewählte anerkennen (0)' });
    expect(bulk).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Alle nicht angerechneten auswählen' }));
    const bulk2 = screen.getByRole('button', { name: 'Ausgewählte anerkennen (2)' });
    expect(bulk2).toBeEnabled();
    fireEvent.click(bulk2);
    expect(screen.getByText(
      '2 Einträge werden mit der ganzen gestempelten Zeit angerechnet (zusätzlich 8:32 h). '
      + 'Anerkennen lässt sich nicht zurücknehmen. Der Vorgang wird protokolliert.',
    )).toBeInTheDocument();
    const callsBefore = getMock.mock.calls.length;
    fireEvent.click(screen.getByRole('button', { name: 'Einträge anerkennen' }));
    await waitFor(() => expect(postMock).toHaveBeenCalledWith(
      '/admin/users/u1/time-entries/credit-override', { entry_ids: ['te-a', 'te-b'] },
    ));
    await waitFor(() => expect(getMock.mock.calls.length).toBeGreaterThan(callsBefore));
    expect(toastSuccess).toHaveBeenCalledWith('2 Einträge anerkannt');
    expect(toastWarning).toHaveBeenCalledWith('W1');
  });

  it('meldet „Bereits anerkannt", wenn ein paralleler Aufruf alles anerkannt hat', async () => {
    mockJournal(days);
    postMock.mockResolvedValue({ data: { recognized: 0, already: 2, warnings: [] } });
    render(<MonthlyJournal userId="u1" isAdminView />);
    await screen.findByText('01.06.');
    fireEvent.click(screen.getByRole('button', { name: 'Alle nicht angerechneten auswählen' }));
    fireEvent.click(screen.getByRole('button', { name: 'Ausgewählte anerkennen (2)' }));
    fireEvent.click(screen.getByRole('button', { name: 'Einträge anerkennen' }));
    await waitFor(() => expect(toastSuccess).toHaveBeenCalledWith('Bereits anerkannt'));
  });

  it('Fehler: zeigt die Serverzeile, behält die Auswahl und lädt neu', async () => {
    mockJournal(days);
    const detail = '03.06.2026: Automatisch geschlossener Eintrag: Bitte zuerst das tatsächliche Ende eintragen.';
    postMock.mockRejectedValue({ response: { status: 400, data: { detail } } });
    render(<MonthlyJournal userId="u1" isAdminView />);
    await screen.findByText('01.06.');
    fireEvent.click(screen.getByRole('button', { name: 'Alle nicht angerechneten auswählen' }));
    fireEvent.click(screen.getByRole('button', { name: 'Ausgewählte anerkennen (2)' }));
    const callsBefore = getMock.mock.calls.length;
    fireEvent.click(screen.getByRole('button', { name: 'Einträge anerkennen' }));
    await waitFor(() => expect(toastError).toHaveBeenCalledWith(detail));
    await waitFor(() => expect(getMock.mock.calls.length).toBeGreaterThan(callsBefore));
    expect(toastSuccess).not.toHaveBeenCalled();
    expect(await screen.findByRole('button', { name: 'Ausgewählte anerkennen (2)' })).toBeEnabled();
  });

  it('ein einzelnes Häkchen wählt einen Eintrag (1)', async () => {
    mockJournal(days);
    render(<MonthlyJournal userId="u1" isAdminView />);
    await screen.findByText('01.06.');
    fireEvent.click(screen.getAllByRole('checkbox', { name: /02\.06\./ })[0]);
    expect(screen.getByRole('button', { name: 'Ausgewählte anerkennen (1)' })).toBeEnabled();
    // Beide Häkchen desselben Eintrags zeigen denselben Zustand.
    for (const cb of screen.getAllByRole('checkbox', { name: /02\.06\./ })) {
      expect(cb).toBeChecked();
    }
    fireEvent.click(screen.getAllByRole('checkbox', { name: /02\.06\./ })[0]);
    expect(screen.getByRole('button', { name: 'Ausgewählte anerkennen (0)' })).toBeDisabled();
  });

  // Branch-Review: beim Monats-/Personenwechsel hält `data` bis zur Antwort
  // (bei einem Fehler dauerhaft) noch den alten Monat. Die Leiste darf dann
  // nicht auf dessen Einträgen arbeiten — Anerkennen ist nicht rücknehmbar.
  function mockFirstJournalThen(next: () => Promise<unknown>) {
    let journalCalls = 0;
    getMock.mockImplementation((url: string) => {
      if (!url.includes('/journal')) return Promise.resolve({ data: [] });
      journalCalls += 1;
      return journalCalls === 1 ? Promise.resolve({ data: { ...validJournal, days } }) : next();
    });
  }

  it('bietet während der Monat lädt kein Sammel-Anerkennen für den alten Monat an', async () => {
    mockFirstJournalThen(() => new Promise(() => { /* lädt noch */ }));
    render(<MonthlyJournal userId="u1" isAdminView />);
    await screen.findByText('01.06.');
    fireEvent.click(screen.getByRole('button', { name: 'Alle nicht angerechneten auswählen' }));
    expect(screen.getByRole('button', { name: 'Ausgewählte anerkennen (2)' })).toBeEnabled();
    fireEvent.click(screen.getByRole('button', { name: 'Nächster Monat' }));
    await waitFor(() => expect(getMock.mock.calls.filter(([u]) => String(u).includes('/journal'))).toHaveLength(2));
    expect(screen.queryByRole('button', { name: /Alle nicht angerechneten auswählen/ })).toBeNull();
    expect(screen.queryByRole('button', { name: /Ausgewählte anerkennen/ })).toBeNull();
    expect(screen.queryAllByRole('checkbox')).toHaveLength(0);
    expect(screen.queryByText('01.06.')).toBeNull();
    expect(postMock).not.toHaveBeenCalled();
  });

  it('bietet nach einem Ladefehler kein Sammel-Anerkennen für den alten Monat an', async () => {
    mockFirstJournalThen(() => Promise.reject({ response: { status: 500, data: { detail: 'Serverfehler' } } }));
    render(<MonthlyJournal userId="u1" isAdminView />);
    await screen.findByText('01.06.');
    fireEvent.click(screen.getByRole('button', { name: 'Alle nicht angerechneten auswählen' }));
    fireEvent.click(screen.getByRole('button', { name: 'Nächster Monat' }));
    expect(await screen.findByText('Serverfehler')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Alle nicht angerechneten auswählen/ })).toBeNull();
    expect(screen.queryByRole('button', { name: /Ausgewählte anerkennen/ })).toBeNull();
    expect(screen.queryAllByRole('checkbox')).toHaveLength(0);
    // Die Tabelle des alten Monats steht nicht unter der neuen Überschrift.
    expect(screen.queryByText('01.06.')).toBeNull();
  });

  it('bietet beim Personenwechsel kein Sammel-Anerkennen für die vorige Person an', async () => {
    mockFirstJournalThen(() => new Promise(() => { /* lädt noch */ }));
    const { rerender } = render(<MonthlyJournal userId="u1" isAdminView />);
    await screen.findByText('01.06.');
    rerender(<MonthlyJournal userId="u2" isAdminView />);
    expect(screen.queryByRole('button', { name: /Alle nicht angerechneten auswählen/ })).toBeNull();
    expect(screen.queryAllByRole('checkbox')).toHaveLength(0);
    await waitFor(() => expect(getMock.mock.calls.filter(([u]) => String(u).includes('/journal'))).toHaveLength(2));
    expect(screen.queryByRole('button', { name: /Alle nicht angerechneten auswählen/ })).toBeNull();
  });
});

describe('MonthlyJournal Download-Knöpfe (#596)', () => {
  it('zeigt sie nur in der Mitarbeitenden-Ansicht', async () => {
    getMock.mockResolvedValue({ data: validJournal });
    const { unmount } = render(<MonthlyJournal userId="u1" isAdminView={false} />);
    expect(await screen.findByRole('button', { name: 'Monatsübersicht als PDF herunterladen' })).toBeInTheDocument();
    unmount();
    render(<MonthlyJournal userId="u1" isAdminView={true} />);
    await waitFor(() => expect(getMock).toHaveBeenCalledTimes(2));
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByRole('button', { name: 'Monatsübersicht als PDF herunterladen' })).toBeNull();
  });
});

describe('<MonthlyJournal /> am Handy (unterhalb von md)', () => {
  const inHiddenCell = (el: HTMLElement) => !!el.closest('td')?.className.includes('hidden md:table-cell');
  const original = window.matchMedia;
  beforeEach(() => {
    (window as unknown as { matchMedia: unknown }).matchMedia = (query: string) => ({
      matches: query.includes('max-width'), addEventListener: vi.fn(), removeEventListener: vi.fn(),
    });
  });
  afterEach(() => { window.matchMedia = original; });

  it.each([
    ['Bearbeiten', /bearbeiten$/],
    ['Hinzufügen', 'Weiteren Eintrag hinzufügen'],
  ])('%s: Beginn, Ende und Pause stehen genau einmal da, nicht in einer ausgeblendeten Spalte', async (_n, title) => {
    mockJournal([{ ...validDay, type: 'work' as const, time_entries: [{ id: 'te1', start_time: '09:00', end_time: '17:00', break_minutes: 30, net_hours: 7.5 }] }]);
    render(<MonthlyJournal userId="u1" isAdminView={false} canEditDirectly />);
    fireEvent.click((await screen.findAllByTitle(title))[0]);
    for (const label of ['Beginn', 'Ende', 'Pause (Minuten)']) {
      expect(inHiddenCell(screen.getByLabelText(label))).toBe(false);
    }
  });
});
