import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';

// #491 F4: das Antragsformular der Zeiterfassung fragt an Sonn- und Feiertagen
// nach dem §10-Ausnahmegrund — wie das Monatsjournal.
const { post, get } = vi.hoisted(() => ({ post: vi.fn(), get: vi.fn() }));

vi.mock('../api/client', () => ({
  default: { get, post: (...a: unknown[]) => postWithPreview(post)(...a) },
}));

import ChangeRequestForm from './ChangeRequestForm';
import { confirmRequest, postWithPreview } from '../test/requestPreview';

const SUNDAY = '2026-06-07';
const MONDAY = '2026-06-08';
const ASCENSION = '2026-05-14'; // Donnerstag, Christi Himmelfahrt
const LABEL = /Ausnahmegrund \(§10 ArbZG\)/;

beforeEach(() => {
  post.mockReset();
  get.mockReset();
  post.mockResolvedValue({ data: {} });
  get.mockResolvedValue({ data: [{ date: ASCENSION, name: 'Christi Himmelfahrt' }] });
});

function renderCreate() {
  const onSuccess = vi.fn();
  render(<ChangeRequestForm entry={null} requestType="create" onClose={vi.fn()} onSuccess={onSuccess} />);
  return { onSuccess };
}

function setDate(value: string) {
  fireEvent.change(screen.getByLabelText('Datum'), { target: { value } });
}

/** `valid = false`: das Formular meldet selbst einen Fehler, es gibt keinen Prüfschritt. */
async function submitWithReason(valid = true) {
  fireEvent.change(screen.getByPlaceholderText('Warum ist diese Änderung notwendig?'), {
    target: { value: 'Vergessen zu stempeln' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
  if (valid) await confirmRequest();
}

describe('ChangeRequestForm — §10-Ausnahmegrund (#491 F4)', () => {
  it('fragt an einem Sonntag nach dem Grund und sendet ihn mit', async () => {
    const { onSuccess } = renderCreate();
    setDate(SUNDAY);
    const field = await screen.findByLabelText(LABEL);
    fireEvent.change(field, { target: { value: '  KV-Notdienst  ' } });
    await submitWithReason();
    await waitFor(() => expect(onSuccess).toHaveBeenCalled());
    expect(post).toHaveBeenCalledWith('/change-requests', expect.objectContaining({
      request_type: 'create',
      proposed_date: SUNDAY,
      proposed_sunday_exception_reason: 'KV-Notdienst',
    }));
  });

  it('fragt an einem gesetzlichen Feiertag unter der Woche ebenfalls', async () => {
    renderCreate();
    setDate(ASCENSION);
    expect(await screen.findByLabelText(LABEL)).toBeInTheDocument();
    expect(get).toHaveBeenCalledWith('/holidays?year=2026');
  });

  it('zeigt das Feld an einem normalen Werktag nicht und sendet keinen Grund', async () => {
    const { onSuccess } = renderCreate();
    setDate(MONDAY);
    await waitFor(() => expect(get).toHaveBeenCalled());
    expect(screen.queryByLabelText(LABEL)).not.toBeInTheDocument();
    await submitWithReason();
    await waitFor(() => expect(onSuccess).toHaveBeenCalled());
    const payload = post.mock.calls[0][1];
    expect(payload.proposed_sunday_exception_reason ?? null).toBeNull();
  });

  it('sendet keinen Grund, wenn das Datum nachträglich auf einen Werktag wechselt', async () => {
    const { onSuccess } = renderCreate();
    setDate(SUNDAY);
    fireEvent.change(await screen.findByLabelText(LABEL), { target: { value: 'Notdienst' } });
    setDate(MONDAY);
    await waitFor(() => expect(screen.queryByLabelText(LABEL)).not.toBeInTheDocument());
    await submitWithReason();
    await waitFor(() => expect(onSuccess).toHaveBeenCalled());
    expect(post.mock.calls[0][1].proposed_sunday_exception_reason ?? null).toBeNull();
  });

  it('übernimmt beim Ändern den gespeicherten Grund des Eintrags', async () => {
    const entry = {
      id: 'e1', date: SUNDAY, start_time: '09:00:00', end_time: '13:00:00', break_minutes: 0,
      is_sunday_or_holiday: true, sunday_exception_reason: 'Notdienst',
    };
    render(<ChangeRequestForm entry={entry} requestType="update" onClose={vi.fn()} onSuccess={vi.fn()} />);
    expect(await screen.findByLabelText(LABEL)).toHaveValue('Notdienst');
  });

  it('bleibt bei fehlgeschlagenem Feiertagsabruf auf die Sonntagsregel zurück', async () => {
    get.mockRejectedValue(new Error('offline'));
    renderCreate();
    setDate(SUNDAY);
    expect(await screen.findByLabelText(LABEL)).toBeInTheDocument();
  });

  it('fragt beim Lösch-Antrag nicht', async () => {
    const entry = {
      id: 'e1', date: SUNDAY, start_time: '09:00:00', end_time: '13:00:00', break_minutes: 0,
      is_sunday_or_holiday: true,
    };
    render(<ChangeRequestForm entry={entry} requestType="delete" onClose={vi.fn()} onSuccess={vi.fn()} />);
    expect(screen.queryByLabelText(LABEL)).not.toBeInTheDocument();
  });
});

describe('ChangeRequestForm — Anrechnung beantragen (Spec P21)', () => {
  const K7 = {
    id: 'te1', date: '2026-06-01', start_time: '07:45:00', end_time: '18:15:00',
    raw_start_time: '07:00:00', raw_end_time: '19:00:00', break_minutes: 0,
  };
  const AUTO_CLOSED_MSG = 'Der Eintrag wurde automatisch geschlossen – bitte das tatsächliche Ende angeben.';
  const autoClosedK15 = { ...K7, start_time: '08:00:00', raw_start_time: null, raw_end_time: '23:59:00', auto_closed: true };

  it('belegt die Rohstempel vor und sendet das Kennzeichen', async () => {
    const onSuccess = vi.fn();
    render(<ChangeRequestForm entry={K7} requestType="update" requestCredit onClose={vi.fn()} onSuccess={onSuccess} />);
    expect(screen.getByRole('heading', { name: 'Änderungsantrag: Anrechnung beantragen' })).toBeInTheDocument();
    expect((screen.getByLabelText('Von') as HTMLInputElement).value).toBe('07:00');
    expect((screen.getByLabelText('Bis') as HTMLInputElement).value).toBe('19:00');
    await submitWithReason();
    await waitFor(() => expect(onSuccess).toHaveBeenCalled());
    expect(post).toHaveBeenCalledWith('/change-requests', expect.objectContaining({
      request_type: 'update', time_entry_id: 'te1', proposed_start_time: '07:00',
      proposed_end_time: '19:00', request_credit_override: true,
    }));
  });

  // Gesamtreview PR2 (Fund 3): die Anrechnung bezieht sich auf den Tag des
  // Eintrags — das Datum ist fest (der Server lehnt ein anderes mit 400 ab).
  it('sperrt das Datum im Modus „Anrechnung beantragen" und sendet das des Eintrags', async () => {
    const onSuccess = vi.fn();
    render(<ChangeRequestForm entry={K7} requestType="update" requestCredit onClose={vi.fn()} onSuccess={onSuccess} />);
    const dateInput = screen.getByLabelText('Datum') as HTMLInputElement;
    expect(dateInput.readOnly).toBe(true);
    expect(dateInput.value).toBe('2026-06-01');
    await submitWithReason();
    await waitFor(() => expect(onSuccess).toHaveBeenCalled());
    expect(post.mock.calls[0][1]).toMatchObject({ proposed_date: '2026-06-01' });
  });

  it('Kontrolltest: ein gewöhnlicher Änderungsantrag lässt das Datum offen', () => {
    render(<ChangeRequestForm entry={K7} requestType="update" onClose={vi.fn()} onSuccess={vi.fn()} />);
    expect((screen.getByLabelText('Datum') as HTMLInputElement).readOnly).toBe(false);
  });

  it('verlangt bei einem automatisch geschlossenen Eintrag das tatsächliche Ende (P18)', async () => {
    render(<ChangeRequestForm
      entry={autoClosedK15}
      requestType="update" requestCredit onClose={vi.fn()} onSuccess={vi.fn()} />);
    expect((screen.getByLabelText('Bis') as HTMLInputElement).value).toBe('');
    await submitWithReason(false);
    expect(await screen.findByText(AUTO_CLOSED_MSG)).toBeInTheDocument();
    expect(post).not.toHaveBeenCalled();
  });

  // Dieselbe Regel wie der Server (credit_override_service.lacks_actual_end):
  // das gespeicherte (gekappte) Ende ist kein tatsächliches Ende.
  it('lehnt das gekappte Ende 18:15 eines automatisch geschlossenen Eintrags ab, ein echtes Ende geht durch', async () => {
    const onSuccess = vi.fn();
    render(<ChangeRequestForm
      entry={autoClosedK15}
      requestType="update" requestCredit onClose={vi.fn()} onSuccess={onSuccess} />);
    fireEvent.change(screen.getByLabelText('Bis'), { target: { value: '18:15' } });
    await submitWithReason(false);
    expect(await screen.findByText(AUTO_CLOSED_MSG)).toBeInTheDocument();
    expect(post).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText('Bis'), { target: { value: '17:30' } });
    fireEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await confirmRequest();
    await waitFor(() => expect(onSuccess).toHaveBeenCalled());
    expect(post).toHaveBeenCalledWith('/change-requests', expect.objectContaining({
      proposed_start_time: '08:00', proposed_end_time: '17:30', request_credit_override: true,
    }));
  });

  // Entschieden 2026-10-11 (Produktinhaber, P18): ein echtes Ende 23:59 ist
  // eintragbar. Bis dahin lehnte das Formular 23:59 wie das gekappte Ende ab.
  it('nimmt ein eingetragenes 23:59 als tatsächliches Ende (Entschieden 2026-10-11)', async () => {
    const onSuccess = vi.fn();
    render(<ChangeRequestForm
      entry={autoClosedK15}
      requestType="update" requestCredit onClose={vi.fn()} onSuccess={onSuccess} />);
    fireEvent.change(screen.getByLabelText('Bis'), { target: { value: '23:59' } });
    await submitWithReason();
    await waitFor(() => expect(onSuccess).toHaveBeenCalled());
    expect(screen.queryByText(AUTO_CLOSED_MSG)).not.toBeInTheDocument();
    expect(post).toHaveBeenCalledWith('/change-requests', expect.objectContaining({
      proposed_start_time: '08:00', proposed_end_time: '23:59', request_credit_override: true,
    }));
  });

  // Grenzfall: ungekapptes Auto-Close-Ende (z. B. ohne Blöcke, ohne
  // Stundenzählung) — das wirksame Ende ist selbst 23:59, vom unveränderten Ende
  // nicht zu unterscheiden, also kein tatsächliches Ende.
  it('ohne Blöcke (wirksames Ende 23:59) bleibt ein 23:59 kein tatsächliches Ende', async () => {
    render(<ChangeRequestForm
      entry={{ ...autoClosedK15, end_time: '23:59:00', raw_end_time: null }}
      requestType="update" requestCredit onClose={vi.fn()} onSuccess={vi.fn()} />);
    fireEvent.change(screen.getByLabelText('Bis'), { target: { value: '23:59' } });
    await submitWithReason(false);
    expect(await screen.findByText(AUTO_CLOSED_MSG)).toBeInTheDocument();
    expect(post).not.toHaveBeenCalled();
  });

  // Der gewöhnliche Antrag belegt das WIRKSAME Ende vor, nie das Rohende 23:59 —
  // sonst hielte die Genehmigung das unveränderte Formular für ein eingetragenes
  // 23:59 (Entschieden 2026-10-11).
  it('gewöhnlicher Antrag zu einem automatisch geschlossenen Eintrag: wirksames Ende vorbelegt und gesendet', async () => {
    const onSuccess = vi.fn();
    render(<ChangeRequestForm entry={autoClosedK15} requestType="update" onClose={vi.fn()} onSuccess={onSuccess} />);
    expect((screen.getByLabelText('Bis') as HTMLInputElement).value).toBe('18:15');
    await submitWithReason();
    await waitFor(() => expect(onSuccess).toHaveBeenCalled());
    expect(post.mock.calls[0][1]).toMatchObject({ proposed_end_time: '18:15' });
  });

  it('ein gewöhnlicher Änderungsantrag sendet kein Kennzeichen', async () => {
    const onSuccess = vi.fn();
    render(<ChangeRequestForm entry={K7} requestType="update" onClose={vi.fn()} onSuccess={onSuccess} />);
    expect((screen.getByLabelText('Von') as HTMLInputElement).value).toBe('07:45');
    await submitWithReason();
    await waitFor(() => expect(onSuccess).toHaveBeenCalled());
    expect(post.mock.calls[0][1]).not.toHaveProperty('request_credit_override');
  });

  // Das Monatsjournal kennt die Notiz eines Eintrags nicht (JournalTimeEntry
  // führt sie nicht). Ein leeres Feld darf die gespeicherte Notiz dann nicht
  // überschreiben — die Genehmigung übernimmt jede nicht-null proposed_note.
  it('sendet keine Notiz, wenn der Aufrufer sie nicht kennt und das Feld leer bleibt', async () => {
    const onSuccess = vi.fn();
    render(<ChangeRequestForm entry={K7} requestType="update" requestCredit onClose={vi.fn()} onSuccess={onSuccess} />);
    await submitWithReason();
    await waitFor(() => expect(onSuccess).toHaveBeenCalled());
    expect(post.mock.calls[0][1].proposed_note).toBeNull();
  });

  it('Kontrolltest: eine bekannte, geleerte Notiz wird weiter als leer gesendet', async () => {
    const onSuccess = vi.fn();
    render(<ChangeRequestForm entry={{ ...K7, note: 'alt' }} requestType="update" onClose={vi.fn()} onSuccess={onSuccess} />);
    fireEvent.change(screen.getByLabelText('Notiz'), { target: { value: '' } });
    await submitWithReason();
    await waitFor(() => expect(onSuccess).toHaveBeenCalled());
    expect(post.mock.calls[0][1].proposed_note).toBe('');
  });
});

// Gesamtreview 1.20 (Fund 16): „Anrechnung beantragen" läuft über diesen
// Dialog — sein einziges Pflichtfeld, der Schließen-Knopf und der Dialog selbst
// brauchen einen zugänglichen Namen.
describe('ChangeRequestForm — Zugänglichkeit (Gesamtreview Fund 16)', () => {
  const ENTRY = {
    id: 'te1', date: '2026-06-01', start_time: '07:45:00', end_time: '18:15:00', break_minutes: 0,
  };

  it('kündigt sich als modaler Dialog mit der Überschrift als Namen an', () => {
    render(<ChangeRequestForm entry={ENTRY} requestType="update" requestCredit onClose={vi.fn()} onSuccess={vi.fn()} />);
    const dialog = screen.getByRole('dialog', { name: 'Änderungsantrag: Anrechnung beantragen' });
    expect(dialog).toHaveAttribute('aria-modal', 'true');
  });

  it('der X-Knopf heißt „Schließen" und schließt den Dialog', () => {
    const onClose = vi.fn();
    render(<ChangeRequestForm entry={ENTRY} requestType="update" onClose={onClose} onSuccess={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: 'Schließen' }));
    expect(onClose).toHaveBeenCalled();
  });

  it('das Pflichtfeld „Begründung" ist mit seinem Label verknüpft', () => {
    render(<ChangeRequestForm entry={ENTRY} requestType="update" requestCredit onClose={vi.fn()} onSuccess={vi.fn()} />);
    const field = screen.getByLabelText(/^Begründung \*/);
    expect(field.tagName).toBe('TEXTAREA');
    expect(field).toBeRequired();
  });
});

// Gesamtreview 1.20 (Fund 18): „Aktuelle Werte" und „Eintrag zum Löschen"
// nennen das Datum wie der Rest der App (TT.MM.JJJJ), nicht im ISO-Format.
describe('ChangeRequestForm — Datum der aktuellen Werte (Gesamtreview Fund 18)', () => {
  const ENTRY = {
    id: 'te1', date: '2026-10-05', start_time: '07:45:00', end_time: '18:15:00', break_minutes: 0,
  };

  it('zeigt im Kasten „Aktuelle Werte" das Datum als TT.MM.JJJJ', () => {
    render(<ChangeRequestForm entry={ENTRY} requestType="update" requestCredit onClose={vi.fn()} onSuccess={vi.fn()} />);
    expect(screen.getByText('05.10.2026')).toBeInTheDocument();
    expect(screen.queryByText('2026-10-05')).not.toBeInTheDocument();
  });

  it('zeigt beim Löschantrag das Datum als TT.MM.JJJJ', () => {
    render(<ChangeRequestForm entry={ENTRY} requestType="delete" onClose={vi.fn()} onSuccess={vi.fn()} />);
    expect(screen.getByText('05.10.2026')).toBeInTheDocument();
    expect(screen.queryByText('2026-10-05')).not.toBeInTheDocument();
  });
});

describe('ChangeRequestForm — Datumsobergrenze nach Berliner Tag (Review F3)', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('nimmt „gestern“ vom Berliner Kalendertag, nicht vom Browserdatum', () => {
    // 22:30 UTC am 10.06. = 00:30 Berlin am 11.06. → gestern = 10.06.
    // Rot nur bei fremder Prozess-Zeitzone (z. B. `TZ=America/Los_Angeles npx vitest …`:
    // lokal noch der 10.06. → altes Verhalten 09.06.); unter Berlin-Zeit grün wie zuvor.
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2026-06-10T22:30:00Z'));
    renderCreate();
    expect(screen.getByLabelText('Datum')).toHaveAttribute('max', '2026-06-10');
  });
});

describe('ChangeRequestForm — Warnungen der Antwort (R1-D-01)', () => {
  it('reicht die Warnungen (z. B. §5-Ruhezeit) an den Aufrufer weiter', async () => {
    const warning = 'REST_TIME_WARNING: Nur 4:15 h Ruhezeit seit dem Arbeitsende am 07.06.2026 um 23:45 (Minimum: 11 h, §5 ArbZG)';
    post.mockResolvedValue({ data: { warnings: [warning] } });
    const { onSuccess } = renderCreate();
    setDate(MONDAY);
    await submitWithReason();
    await waitFor(() => expect(onSuccess).toHaveBeenCalledWith([warning]));
  });
});
