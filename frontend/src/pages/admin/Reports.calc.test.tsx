import { describe, it, expect, vi, beforeEach } from 'vitest';
import { act, render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import Reports from './Reports';

// Code-Review 2026-11-11, calc-06/10/11.
const getMock = vi.fn();
const toastError = vi.fn();
const toastSuccess = vi.fn();
vi.mock('../../api/client', () => ({ default: { get: (...a: unknown[]) => getMock(...a) } }));
vi.mock('../../utils/downloadBlob', () => ({ downloadBlob: vi.fn() }));
const toastApi = { error: (...a: unknown[]) => toastError(...a), success: (...a: unknown[]) => toastSuccess(...a), info: vi.fn(), warning: vi.fn() };
vi.mock('../../contexts/ToastContext', () => ({ useToast: () => toastApi }));

beforeEach(() => {
  getMock.mockReset();
  toastError.mockReset();
  toastSuccess.mockReset();
});

const limitsReport = {
  year: 2025, month: null, hidden_with_data_count: 0, employees: [],
  total_days_over_10h: 3, total_weeks_over_48h: 0, total_break_exceptions: 0, total_break_shortfalls: 0,
};

describe('<Reports /> Fehlermeldung der Exporte (calc-11)', () => {
  it('zeigt den Detailtext aus der Blob-Fehlerantwort', async () => {
    const body = new Blob([JSON.stringify({ detail: 'Monat liegt in der Zukunft' })], { type: 'application/json' });
    getMock.mockRejectedValue({ response: { status: 400, data: body } });
    render(<Reports />);
    fireEvent.click(screen.getByRole('button', { name: 'Excel (.xlsx)' }));
    await waitFor(() => expect(toastError).toHaveBeenCalledWith('Monat liegt in der Zukunft'));
  });

  it('meldet das Rate-Limit (429) gesondert', async () => {
    getMock.mockRejectedValue({ response: { status: 429, data: new Blob(['{}']) } });
    render(<Reports />);
    fireEvent.click(screen.getByRole('button', { name: 'Excel (.xlsx)' }));
    await waitFor(() => expect(toastError).toHaveBeenCalledWith(expect.stringMatching(/^Zu viele Versuche/)));
  });
});

describe('<Reports /> Jahresfelder und Ergebnisstand der ArbZG-Auswertungen (calc-10)', () => {
  it('ein geleertes Jahresfeld sperrt „Prüfen“ statt year=NaN zu senden', () => {
    render(<Reports />);
    const input = document.getElementById('limits-year') as HTMLInputElement;
    fireEvent.change(input, { target: { value: '' } });
    expect(input.value).toBe('');
    expect(screen.getByRole('button', { name: 'Höchstarbeitszeit und Pausenausnahmen prüfen' })).toBeDisabled();
  });

  it('verwirft das Ergebnis, wenn das Jahr geändert wird', async () => {
    getMock.mockResolvedValue({ data: limitsReport });
    render(<Reports />);
    fireEvent.click(screen.getByRole('button', { name: 'Höchstarbeitszeit und Pausenausnahmen prüfen' }));
    expect(await screen.findByText(/Tage > 10 h/)).toBeInTheDocument();
    fireEvent.change(document.getElementById('limits-year') as HTMLInputElement, { target: { value: '2024' } });
    expect(screen.queryByText(/Tage > 10 h/)).not.toBeInTheDocument();
  });

  it('verwirft das Ergebnis beim Umschalten von „Ausgeblendete einbeziehen“', async () => {
    getMock.mockResolvedValue({ data: limitsReport });
    render(<Reports />);
    fireEvent.click(screen.getByRole('button', { name: 'Höchstarbeitszeit und Pausenausnahmen prüfen' }));
    expect(await screen.findByText(/Tage > 10 h/)).toBeInTheDocument();
    fireEvent.click(document.getElementById('report-hidden') as HTMLElement);
    expect(screen.queryByText(/Tage > 10 h/)).not.toBeInTheDocument();
  });

  it('Ruhezeit: leere oder unzulässige Mindestruhezeit sperrt „Prüfen“ (calc-06)', () => {
    render(<Reports />);
    const section = screen.getByRole('heading', { name: 'Ruhezeitprüfung' }).closest('div')!.parentElement!;
    const min = within(section).getByLabelText('Mindestruhezeit (h)') as HTMLInputElement;
    const btn = within(section).getByRole('button', { name: 'Prüfen' });
    expect(btn).not.toBeDisabled();
    fireEvent.change(min, { target: { value: '' } });
    expect(btn).toBeDisabled();
    fireEvent.change(min, { target: { value: '0' } });
    expect(btn).toBeDisabled();
    fireEvent.change(min, { target: { value: '12' } });
    expect(btn).not.toBeDisabled();
  });
});

describe('<Reports /> Sonntagsauswertung im Teiljahr (calc-05)', () => {
  it('kennzeichnet Teiljahre mit Beschäftigungszeitraum und anteiliger Pflicht', async () => {
    getMock.mockResolvedValue({
      data: {
        year: 2026, total_sundays_in_year: 52, min_free_sundays: 15, non_compliant_count: 1,
        hidden_with_data_count: 0,
        employees: [{
          user_id: 'u1', first_name: 'Neu', last_name: 'Eintritt', sundays_worked: 4, free_sundays: 0,
          total_sundays_in_year: 4, partial_year: true, min_free_sundays: 2, compliant: false,
        }],
      },
    });
    render(<Reports />);
    const section = screen.getByRole('heading', { name: /Sonntagsarbeit/ }).closest('div')!.parentElement!;
    fireEvent.click(within(section).getByRole('button', { name: 'Prüfen' }));
    expect(await screen.findByText(/Teiljahr: 4 Sonntage im Beschäftigungszeitraum, Pflicht ≥ 2 frei/)).toBeInTheDocument();
  });
});

// Prüfung zum Jahresende 2026: die Antwort für das alte Jahr kam nach dem Wechsel
// an und stand als Entwarnung neben dem neuen Jahr.
describe('<Reports /> verspätete Antworten der ArbZG-Karten', () => {
  const hidden = { hidden_with_data_count: 0 };
  const CARDS: {
    path: string; button: () => HTMLElement; field: string; value: string; data: unknown; result: RegExp;
  }[] = [
    {
      path: 'rest-time-violations', field: 'rest-year', value: '2024',
      button: () => buttonBeside('rest-year'),
      data: { ...hidden, violations: [], total_violations: 0 }, result: /Keine Ruhezeitverstöße gefunden/,
    },
    {
      path: 'sunday-summary', field: 'sunday-year', value: '2024',
      button: () => buttonBeside('sunday-year'),
      data: { ...hidden, year: 2025, total_sundays_in_year: 52, min_free_sundays: 15, employees: [], non_compliant_count: 0 },
      result: /Sonntage gesamt/,
    },
    {
      path: 'night-work-summary', field: 'night-year', value: '2024',
      button: () => buttonBeside('night-year'),
      data: { ...hidden, year: 2025, nachtarbeitnehmer_threshold: 48, employees: [], nachtarbeitnehmer_count: 0 },
      result: /Schwellwert Nachtarbeitnehmer/,
    },
    {
      path: 'compensatory-rest', field: 'comp-rest-year', value: '2024',
      button: () => buttonBeside('comp-rest-year'),
      data: { ...hidden, year: 2025, employees: [], total_violations: 0, non_compliant_count: 0 },
      result: /Verstöße gesamt/,
    },
    {
      path: '24-week-average', field: 'avg-end-date', value: '2024-12-31',
      button: () => buttonBeside('avg-end-date'),
      data: { ...hidden, window_start: '2025-01-01', window_end: '2025-06-18', employees: [], non_compliant_count: 0 },
      result: /18\.06\.2025/,
    },
    {
      path: 'arbzg-limits', field: 'limits-year', value: '2024',
      button: () => buttonBeside('limits-year'),
      data: limitsReport, result: /Tage > 10 h/,
    },
  ];

  function buttonBeside(fieldId: string): HTMLElement {
    return within(document.getElementById(fieldId)!.parentElement!.parentElement!).getByRole('button');
  }

  function openRequest() {
    let resolve!: (v: unknown) => void;
    let reject!: (e: unknown) => void;
    getMock.mockReturnValue(new Promise((res, rej) => { resolve = res; reject = rej; }));
    return { resolve: (data: unknown) => resolve({ data }), reject: () => reject(new Error('500')) };
  }

  it.each(CARDS)('$path: Wechsel der Auswahl während der Anfrage verwirft die Antwort', async (c) => {
    // Gegenprobe: ohne Wechsel erscheint das Ergebnis.
    const first = openRequest();
    const { unmount } = render(<Reports />);
    fireEvent.click(c.button());
    await act(async () => first.resolve(c.data));
    expect(screen.getAllByText(c.result).length).toBeGreaterThan(0);
    unmount();
    toastSuccess.mockReset();

    const late = openRequest();
    render(<Reports />);
    const before = screen.queryAllByText(c.result).length;
    fireEvent.click(c.button());
    fireEvent.change(document.getElementById(c.field)!, { target: { value: c.value } });
    expect(c.button()).toBeEnabled(); // die neue Auswahl lässt sich sofort prüfen
    await act(async () => late.resolve(c.data));
    expect(screen.queryAllByText(c.result)).toHaveLength(before);
    expect(toastSuccess).not.toHaveBeenCalled();
  });

  it('„Ausgeblendete einbeziehen“ während der Anfrage verwirft Antwort und Fehlermeldung', async () => {
    const late = openRequest();
    render(<Reports />);
    fireEvent.click(buttonBeside('rest-year'));
    fireEvent.click(document.getElementById('report-hidden')!);
    await act(async () => late.resolve({ ...hidden, violations: [], total_violations: 0 }));
    expect(screen.queryByText(/Keine Ruhezeitverstöße gefunden/)).toBeNull();

    const failing = openRequest();
    fireEvent.click(buttonBeside('limits-year'));
    fireEvent.click(document.getElementById('report-hidden')!);
    await act(async () => failing.reject());
    expect(toastError).not.toHaveBeenCalled();
  });
});

describe('<Reports /> Jahresfeld des Jahresreports', () => {
  it('geleert bleibt es leer und sperrt alle vier Exporte, danach geht das neue Jahr hinaus', async () => {
    getMock.mockResolvedValue({ data: new Blob(['x']) });
    render(<Reports />);
    const input = document.getElementById('yearly-export-year') as HTMLInputElement;
    const section = screen.getByRole('heading', { name: 'Jahresreport exportieren' }).closest('div')!.parentElement!;
    const buttons = within(section).getAllByRole('button');
    expect(buttons).toHaveLength(4);
    for (const value of ['', '202', '20272026']) {
      fireEvent.change(input, { target: { value } });
      expect(input.value).toBe(value);
      expect(input).toHaveAttribute('aria-invalid', 'true');
      buttons.forEach((b) => expect(b).toBeDisabled());
    }
    fireEvent.change(input, { target: { value: '2026' } });
    buttons.forEach((b) => expect(b).toBeEnabled());
    fireEvent.click(buttons[2]);
    await waitFor(() => expect(getMock).toHaveBeenCalledWith('/admin/reports/export-yearly?year=2026', { responseType: 'blob' }));
  });
});
