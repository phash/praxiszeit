import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import AdminChangeRequests from './ChangeRequests';
import { httpError, MAX_HOURS_FIELD, MAX_HOURS_MISSING, REASON } from '../../test/maxHours';

const getMock = vi.fn();
const postMock = vi.fn();
vi.mock('../../api/client', () => ({
  default: {
    get: (...args: unknown[]) => getMock(...args),
    post: (...args: unknown[]) => postMock(...args),
  },
}));
const toast = { error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() };
vi.mock('../../contexts/ToastContext', () => ({ useToast: () => toast }));

const pendingCr = {
  id: 'cr1',
  user_id: 'u1',
  user_first_name: 'Anna',
  user_last_name: 'Meier',
  request_type: 'create',
  status: 'pending',
  entry_kind: 'time_entry',
  proposed_date: '2026-06-07',
  proposed_start_time: '09:00:00',
  proposed_end_time: '13:00:00',
  proposed_break_minutes: 0,
  reason: 'Dienst nachgetragen',
  created_at: '2026-06-08T08:00:00Z',
};

function mockApi(requests: unknown[]) {
  getMock.mockImplementation((url: string) =>
    url.startsWith('/admin/change-requests')
      ? Promise.resolve({ data: requests })
      : Promise.resolve({ data: [] }),
  );
}

beforeEach(() => {
  getMock.mockReset();
  postMock.mockReset();
  Object.values(toast).forEach((f) => f.mockReset());
});

describe('<AdminChangeRequests /> §10-Ausnahmegrund (#485)', () => {
  it('zeigt den mitgebrachten Ausnahmegrund beim beantragten Eintrag', async () => {
    mockApi([{ ...pendingCr, proposed_sunday_exception_reason: 'KV-Notdienst' }]);
    render(<AdminChangeRequests />);
    expect(await screen.findByText('§10-Ausnahmegrund: KV-Notdienst')).toBeInTheDocument();
  });

  it('zeigt keine §10-Zeile ohne Grund', async () => {
    mockApi([pendingCr]);
    render(<AdminChangeRequests />);
    await screen.findByText('Dienst nachgetragen');
    expect(screen.queryByText(/§10-Ausnahmegrund/)).toBeNull();
  });
});

describe('<AdminChangeRequests /> Sammel-Genehmigung (#486)', () => {
  it('zeigt die Warnungen jedes genehmigten Antrags mit dem Namen der Person', async () => {
    mockApi([pendingCr]);
    postMock.mockResolvedValue({
      data: {
        succeeded: 1, failed: 0,
        items: [{
          request_id: 'cr1', status: 'approved',
          warnings: ['WORK_WINDOW_CLAMPED: Die eingetragene Zeit wurde gekappt (Beginn 07:00 → 07:45).'],
        }],
      },
    });
    render(<AdminChangeRequests />);
    fireEvent.click(await screen.findByLabelText('Antrag von Anna Meier auswählen'));
    fireEvent.click(screen.getByText(/1 genehmigen/));

    await waitFor(() => expect(toast.warning).toHaveBeenCalledWith(
      expect.stringMatching(/^Anna Meier: .*Beginn 07:00 → 07:45/),
      undefined,
    ));
    // Der alte Pauschalhinweis "zeigt keine ArbZG-Warnungen" stimmt nicht mehr.
    expect(toast.info).not.toHaveBeenCalled();
  });
});

describe('<AdminChangeRequests /> Sammel-Genehmigung im abgeschlossenen Jahr', () => {
  it('zeigt den gleichlautenden Hinweis auf den Übertrag einmal ohne Namen, andere Warnungen je Person', async () => {
    const closed = 'Jahresabschluss 2026 bereits erfolgt — Carryover 2027 ist nun veraltet, bitte Jahresabschluss erneut ausführen.';
    const childSick = 'Kind-krank-Jahresanspruch überschritten: 16 von 15 Tagen.';
    mockApi([
      pendingCr,
      { ...pendingCr, id: 'cr2', user_first_name: 'Petra', user_last_name: 'Schulz' },
      { ...pendingCr, id: 'cr3', user_first_name: 'Jonas', user_last_name: 'Weber' },
    ]);
    postMock.mockResolvedValue({
      data: {
        succeeded: 3, failed: 0,
        items: [
          { request_id: 'cr1', status: 'approved', warnings: [closed] },
          { request_id: 'cr2', status: 'approved', warnings: [closed, `CHILD_SICK_LIMIT: ${childSick}`] },
          { request_id: 'cr3', status: 'approved', warnings: [closed] },
        ],
      },
    });
    render(<AdminChangeRequests />);
    fireEvent.click(await screen.findByText('Alle 3 auswählen'));
    fireEvent.click(screen.getByRole('button', { name: '3 genehmigen' }));
    await waitFor(() => expect(toast.warning).toHaveBeenCalledTimes(2));
    expect(toast.warning.mock.calls.map((c) => c[0])).toEqual([`Petra Schulz: ${childSick}`, closed]);
  });
});

describe('<AdminChangeRequests /> Sammel-Genehmigung mit Anrechnungsanträgen (Gesamtreview PR2, Fund 4)', () => {
  const creditPending = {
    ...pendingCr, id: 'cr9', request_type: 'update', time_entry_id: 'te9',
    request_credit_override: true, entry_not_credited_minutes: 240,
  };

  it('nennt die Anträge, die anerkannt würden, und fragt vorher nach', async () => {
    mockApi([pendingCr, creditPending]);
    postMock.mockResolvedValue({ data: { succeeded: 2, failed: 0, items: [] } });
    render(<AdminChangeRequests />);
    fireEvent.click(await screen.findByText('Alle 2 auswählen'));
    fireEvent.click(screen.getByRole('button', { name: '2 genehmigen, davon 1 mit Anerkennen' }));
    expect(await screen.findByText(/dauerhaft an/)).toBeInTheDocument();
    expect(postMock).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Alle genehmigen' }));
    await waitFor(() => expect(postMock).toHaveBeenCalledWith('/admin/change-requests/bulk-review', {
      request_ids: ['cr1', 'cr9'], action: 'approve', rejection_reason: undefined,
    }));
  });

  it('Kontrolltest: ohne Anrechnungsantrag ohne Rückfrage', async () => {
    mockApi([pendingCr]);
    postMock.mockResolvedValue({ data: { succeeded: 1, failed: 0, items: [] } });
    render(<AdminChangeRequests />);
    fireEvent.click(await screen.findByLabelText('Antrag von Anna Meier auswählen'));
    fireEvent.click(screen.getByRole('button', { name: '1 genehmigen' }));
    await waitFor(() => expect(postMock).toHaveBeenCalled());
  });
});

describe('<AdminChangeRequests /> Anrechnung beantragen (Spec P21, P3)', () => {
  const creditCr = {
    ...pendingCr, id: 'cr2', request_type: 'update', time_entry_id: 'te1',
    original_date: '2026-06-01', original_start_time: '07:45:00', original_end_time: '18:15:00',
    original_break_minutes: 0, proposed_date: '2026-06-01', proposed_start_time: '07:00:00',
    proposed_end_time: '19:00:00', request_credit_override: true, original_uncredited_minutes: 150,
    entry_credit_override: false, entry_not_credited_minutes: 240,
  };

  it('kennzeichnet den Antrag und genehmigt mit Anerkennen (Antragswert)', async () => {
    mockApi([creditCr]);
    postMock.mockResolvedValue({ data: { warnings: [] } });
    render(<AdminChangeRequests />);
    expect(await screen.findByText('Anrechnung beantragt')).toBeInTheDocument();
    expect(screen.getByText('Nicht angerechnet (Lücke): 2:30 h')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Genehmigen und anerkennen' }));
    await waitFor(() => expect(postMock).toHaveBeenCalledWith(
      '/admin/change-requests/cr2/review', { action: 'approve' }));
  });

  it('erlaubt, ohne Anerkennen zu genehmigen', async () => {
    mockApi([creditCr]);
    postMock.mockResolvedValue({ data: { warnings: [] } });
    render(<AdminChangeRequests />);
    fireEvent.click(await screen.findByRole('button', { name: 'Ohne Anerkennen genehmigen' }));
    await waitFor(() => expect(postMock).toHaveBeenCalledWith(
      '/admin/change-requests/cr2/review', { action: 'approve', grant_credit_override: false }));
  });

  it('bietet „Genehmigen und anerkennen" auch für gewöhnliche Änderungen mit nicht angerechneter Zeit', async () => {
    mockApi([{ ...creditCr, request_credit_override: false }]);
    postMock.mockResolvedValue({ data: { warnings: [] } });
    render(<AdminChangeRequests />);
    expect(await screen.findByRole('button', { name: 'Genehmigen' })).toBeInTheDocument();
    expect(screen.queryByText('Anrechnung beantragt')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Genehmigen und anerkennen' }));
    await waitFor(() => expect(postMock).toHaveBeenCalledWith(
      '/admin/change-requests/cr2/review', { action: 'approve', grant_credit_override: true }));
  });

  it('Kontrolltest: „Genehmigen" sendet bei gewöhnlichen Anträgen nur die Aktion', async () => {
    mockApi([{ ...creditCr, request_credit_override: false }]);
    postMock.mockResolvedValue({ data: { warnings: [] } });
    render(<AdminChangeRequests />);
    fireEvent.click(await screen.findByRole('button', { name: 'Genehmigen' }));
    await waitFor(() => expect(postMock).toHaveBeenCalledWith(
      '/admin/change-requests/cr2/review', { action: 'approve' }));
  });

  it('ohne nicht angerechnete Zeit gibt es kein „Genehmigen und anerkennen"', async () => {
    mockApi([{ ...creditCr, request_credit_override: false, entry_not_credited_minutes: 0, original_uncredited_minutes: 0 }]);
    render(<AdminChangeRequests />);
    await screen.findByRole('button', { name: 'Genehmigen' });
    expect(screen.queryByRole('button', { name: 'Genehmigen und anerkennen' })).not.toBeInTheDocument();
    expect(screen.queryByText(/Nicht angerechnet \(Lücke\)/)).not.toBeInTheDocument();
  });

  // P18: der Server lehnt Anerkennen ab, solange der Antrag zu einem
  // automatisch geschlossenen Eintrag kein tatsächliches Ende mitbringt
  // (credit_override_service.lacks_actual_end) — die Prüfung bietet es dann
  // nicht an, statt mit 400 zu scheitern.
  it('automatisch geschlossener Zieleintrag ohne tatsächliches Ende: kein „Genehmigen und anerkennen"', async () => {
    mockApi([{
      ...creditCr, request_credit_override: false, entry_auto_closed: true,
      original_start_time: '08:00:00', proposed_start_time: '08:00:00', proposed_end_time: '18:15:00',
    }]);
    render(<AdminChangeRequests />);
    await screen.findByRole('button', { name: 'Genehmigen' });
    expect(screen.queryByRole('button', { name: 'Genehmigen und anerkennen' })).not.toBeInTheDocument();
  });

  it('automatisch geschlossener Zieleintrag mit tatsächlichem Ende: „Genehmigen und anerkennen" bleibt', async () => {
    mockApi([{
      ...creditCr, request_credit_override: false, entry_auto_closed: true,
      original_start_time: '08:00:00', proposed_start_time: '08:00:00', proposed_end_time: '17:30:00',
    }]);
    render(<AdminChangeRequests />);
    expect(await screen.findByRole('button', { name: 'Genehmigen und anerkennen' })).toBeInTheDocument();
  });

  // Entschieden 2026-10-11 (Produktinhaber, P18): ein beantragtes 23:59 ist ein
  // tatsächliches Ende — bis dahin blendete die Prüfung den Knopf dafür aus.
  it('automatisch geschlossener Zieleintrag mit beantragtem 23:59: „Genehmigen und anerkennen" bleibt', async () => {
    mockApi([{
      ...creditCr, request_credit_override: false, entry_auto_closed: true,
      original_start_time: '08:00:00', proposed_start_time: '08:00:00', proposed_end_time: '23:59:00',
    }]);
    render(<AdminChangeRequests />);
    expect(await screen.findByRole('button', { name: 'Genehmigen und anerkennen' })).toBeInTheDocument();
  });

  // Gesamtreview 1.20 (B2): der Server wertet auch das AKTUELLE wirksame Ende
  // als Echo (end_is_correction). Nach einer Neukappung weicht es vom damaligen
  // (original_end_time) ab — fällt das beantragte Ende genau darauf, lehnt der
  // Server das Anerkennen mit 400 ab; die Prüfung bietet es dann nicht an.
  it('automatisch geschlossen, beantragtes Ende = aktuelles wirksames Ende: kein „Genehmigen und anerkennen"', async () => {
    mockApi([{
      ...creditCr, request_credit_override: false, entry_auto_closed: true,
      original_start_time: '08:00:00', original_end_time: '18:15:00', entry_end_time: '17:15:00',
      proposed_start_time: '08:00:00', proposed_end_time: '17:15:00',
    }]);
    render(<AdminChangeRequests />);
    await screen.findByRole('button', { name: 'Genehmigen' });
    expect(screen.queryByRole('button', { name: 'Genehmigen und anerkennen' })).not.toBeInTheDocument();
  });

  it('Kontrolltest: automatisch geschlossen, beantragtes Ende weder damals noch aktuell wirksam: Knopf bleibt', async () => {
    mockApi([{
      ...creditCr, request_credit_override: false, entry_auto_closed: true,
      original_start_time: '08:00:00', original_end_time: '18:15:00', entry_end_time: '17:15:00',
      proposed_start_time: '08:00:00', proposed_end_time: '17:30:00',
    }]);
    render(<AdminChangeRequests />);
    expect(await screen.findByRole('button', { name: 'Genehmigen und anerkennen' })).toBeInTheDocument();
  });

  it('Kontrolltest: ohne Kennzeichen zählt das aktuelle wirksame Ende nicht', async () => {
    mockApi([{
      ...creditCr, request_credit_override: false, entry_end_time: '19:00:00',
      proposed_end_time: '19:00:00',
    }]);
    render(<AdminChangeRequests />);
    expect(await screen.findByRole('button', { name: 'Genehmigen und anerkennen' })).toBeInTheDocument();
  });

  it('ohne Blöcke (wirksames Ende 23:59): ein beantragtes 23:59 bringt kein tatsächliches Ende', async () => {
    mockApi([{
      ...creditCr, request_credit_override: false, entry_auto_closed: true,
      original_start_time: '18:00:00', original_end_time: '23:59:00',
      proposed_start_time: '18:00:00', proposed_end_time: '23:59:00',
    }]);
    render(<AdminChangeRequests />);
    await screen.findByRole('button', { name: 'Genehmigen' });
    expect(screen.queryByRole('button', { name: 'Genehmigen und anerkennen' })).not.toBeInTheDocument();
  });

  // Gesamtreview PR2 (Fund 2): „Genehmigen und anerkennen" rechnet die
  // vorgeschlagenen Zeiten dauerhaft an (P11) — die Prüfung zeigt deshalb die
  // Stempel des Eintrags und hebt Abweichungen hervor.
  describe('Stempel des Eintrags (Fund 2)', () => {
    const stamped = { ...creditCr, entry_raw_start_time: '07:00:00', entry_raw_end_time: '19:00:00' };

    it('nennt gestempelte Spanne und die aktuell nicht angerechnete Zeit', async () => {
      mockApi([stamped]);
      render(<AdminChangeRequests />);
      expect(await screen.findByText('gestempelt 07:00–19:00 · nicht angerechnet aktuell 4:00 h')).toBeInTheDocument();
      expect(screen.queryByText(/weichen|weicht/)).not.toBeInTheDocument();
    });

    // Gesamtreview 1.20 (B2, Folgefund): ein gewöhnlicher Antrag schickt die
    // vorbelegten ANGERECHNETEN Zeiten zurück. Der Server wertet sie als Echo
    // (request_*_for_approval + unclamp_input) und rechnet mit den Stempeln
    // weiter — „Genehmigen und anerkennen" erkennt die Stempel an. Echo ist der
    // angerechnete Wert zum Zeitpunkt des Antrags (original_*) ODER der
    // aktuelle (entry_start_time/entry_end_time).
    it('Echo der damals angerechneten Zeiten: keine Abweichung von den Stempeln', async () => {
      mockApi([{
        ...stamped, request_credit_override: false,
        entry_start_time: '07:45:00', entry_end_time: '18:15:00',
        proposed_start_time: '07:45:00', proposed_end_time: '18:15:00',
      }]);
      render(<AdminChangeRequests />);
      expect(await screen.findByText('gestempelt 07:00–19:00 · nicht angerechnet aktuell 4:00 h')).toBeInTheDocument();
      expect(screen.queryByText(/weichen|weicht/)).not.toBeInTheDocument();
    });

    it('Echo der AKTUELL angerechneten Zeiten (nach einer Neukappung): keine Abweichung', async () => {
      mockApi([{
        ...stamped, request_credit_override: false,
        entry_start_time: '08:45:00', entry_end_time: '17:15:00',
        proposed_start_time: '08:45:00', proposed_end_time: '17:15:00',
      }]);
      render(<AdminChangeRequests />);
      await screen.findByText('gestempelt 07:00–19:00 · nicht angerechnet aktuell 4:00 h');
      expect(screen.queryByText(/weichen|weicht/)).not.toBeInTheDocument();
    });

    it('Kontrolltest: Echo am Beginn, eingetipptes Ende — der Hinweis bleibt', async () => {
      mockApi([{
        ...stamped, request_credit_override: false,
        entry_start_time: '07:45:00', entry_end_time: '18:15:00',
        proposed_start_time: '07:45:00', proposed_end_time: '20:00:00',
      }]);
      render(<AdminChangeRequests />);
      expect(await screen.findByText('Zeiten weichen von den Stempeln ab (gestempelt 07:00–19:00)')).toBeInTheDocument();
    });

    it('Kontrolltest: eingetippt 06:00–20:00 bei Echo-Werten im Antrag — der Hinweis bleibt', async () => {
      mockApi([{
        ...stamped, request_credit_override: false,
        entry_start_time: '07:45:00', entry_end_time: '18:15:00',
        proposed_start_time: '06:00:00', proposed_end_time: '20:00:00',
      }]);
      render(<AdminChangeRequests />);
      expect(await screen.findByText('Zeiten weichen von den Stempeln ab (gestempelt 07:00–19:00)')).toBeInTheDocument();
    });

    it('automatisch geschlossen: Echo des angerechneten Beginns ist keine Abweichung', async () => {
      mockApi([{
        ...stamped, request_credit_override: false, entry_auto_closed: true,
        entry_raw_start_time: '07:00:00', entry_raw_end_time: null,
        original_start_time: '07:45:00', entry_start_time: '08:45:00', entry_end_time: '18:15:00',
        entry_not_credited_minutes: 150, proposed_start_time: '08:45:00', proposed_end_time: '17:30:00',
      }]);
      render(<AdminChangeRequests />);
      await screen.findByText(
        'gestempelt ab 07:00, nicht ausgestempelt (automatisch geschlossen) · nicht angerechnet aktuell 2:30 h',
      );
      expect(screen.queryByText(/weicht|weichen/)).not.toBeInTheDocument();
    });

    it('Kontrolltest: automatisch geschlossen, eingetippter Beginn — der Hinweis bleibt', async () => {
      mockApi([{
        ...stamped, request_credit_override: false, entry_auto_closed: true,
        entry_raw_start_time: '07:00:00', entry_raw_end_time: null,
        original_start_time: '07:45:00', entry_start_time: '07:45:00', entry_end_time: '18:15:00',
        entry_not_credited_minutes: 150, proposed_start_time: '06:30:00', proposed_end_time: '17:30:00',
      }]);
      render(<AdminChangeRequests />);
      expect(await screen.findByText('Beginn weicht vom Stempel ab (gestempelt ab 07:00)')).toBeInTheDocument();
    });

    it('hebt vorgeschlagene Zeiten hervor, die nicht den Stempeln entsprechen', async () => {
      mockApi([{ ...stamped, proposed_start_time: '06:00:00', proposed_end_time: '20:00:00' }]);
      render(<AdminChangeRequests />);
      const hint = await screen.findByText('Zeiten weichen von den Stempeln ab (gestempelt 07:00–19:00)');
      expect(hint.className).toMatch(/text-red-700/);
    });

    it('nennt die nicht angerechnete Zeit auch, wenn nur die Hülle kappt (Lücke 0)', async () => {
      mockApi([{
        ...stamped, original_uncredited_minutes: 0, entry_not_credited_minutes: 45,
        original_start_time: '07:45:00', original_end_time: '16:00:00',
        entry_raw_end_time: '16:00:00', proposed_end_time: '16:00:00',
      }]);
      render(<AdminChangeRequests />);
      expect(await screen.findByText('gestempelt 07:00–16:00 · nicht angerechnet aktuell 0:45 h')).toBeInTheDocument();
      expect(screen.queryByText(/Nicht angerechnet \(Lücke\)/)).not.toBeInTheDocument();
    });

    it('automatisch geschlossen: kein Stempel-Ende, verglichen wird nur der Beginn (P18)', async () => {
      mockApi([{
        ...stamped, entry_auto_closed: true, entry_raw_start_time: '08:00:00', entry_raw_end_time: null,
        entry_not_credited_minutes: 150, proposed_start_time: '08:00:00', proposed_end_time: '17:30:00',
      }]);
      render(<AdminChangeRequests />);
      expect(await screen.findByText(
        'gestempelt ab 08:00, nicht ausgestempelt (automatisch geschlossen) · nicht angerechnet aktuell 2:30 h',
      )).toBeInTheDocument();
      expect(screen.queryByText(/weicht|weichen/)).not.toBeInTheDocument();
    });

    it('nicht an erledigten Anträgen (der Eintrag hat sich seither geändert)', async () => {
      mockApi([{ ...stamped, status: 'approved' }]);
      render(<AdminChangeRequests />);
      await screen.findByText('Anrechnung beantragt');
      expect(screen.queryByText(/^gestempelt /)).not.toBeInTheDocument();
    });
  });

  it('zeigt bei einem anerkannten Zieleintrag den Hinweis aus P3', async () => {
    mockApi([{ ...creditCr, request_credit_override: false, entry_credit_override: true, entry_not_credited_minutes: 0 }]);
    render(<AdminChangeRequests />);
    expect(await screen.findByText('Eintrag ist anerkannt – die neuen Zeiten werden ungekappt angerechnet.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Genehmigen und anerkennen' })).not.toBeInTheDocument();
  });

  // P3 meint die Antragsprüfung: der Hinweis hängt am AKTUELLEN Zustand des
  // Eintrags (entry_credit_override) und wäre an erledigten Anträgen eine
  // Zusage für Zeiten, die längst übernommen bzw. nie übernommen wurden.
  it.each(['approved', 'rejected'])('zeigt den Hinweis aus P3 nicht an erledigten Anträgen (%s)', async (status) => {
    mockApi([{ ...creditCr, status, entry_credit_override: true, entry_not_credited_minutes: 0 }]);
    render(<AdminChangeRequests />);
    expect(await screen.findByText('Anrechnung beantragt')).toBeInTheDocument();
    expect(screen.queryByText('Eintrag ist anerkannt – die neuen Zeiten werden ungekappt angerechnet.')).not.toBeInTheDocument();
  });
});

// #538 (A1-02): eine 409-Sperre der Genehmigung bleibt am Antrag stehen.
describe('<AdminChangeRequests /> Sperre der Genehmigung (Audit 2026-11-07)', () => {
  it('zeigt die Überschneidung am Antrag, nicht nur als Toast', async () => {
    mockApi([pendingCr]);
    const detail = 'Überschneidung mit dem Eintrag 10:00–12:00 am 07.06.2026: Zeiteinträge einer Person dürfen sich nicht überschneiden. Bitte die Zeiten anpassen oder den vorhandenen Eintrag bearbeiten.';
    postMock.mockRejectedValue({ response: { status: 409, data: { detail } } });
    render(<AdminChangeRequests />);
    fireEvent.click(await screen.findByRole('button', { name: 'Genehmigen' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(detail);
    expect(toast.error).toHaveBeenCalledWith(detail);
  });

  // 1.30.2: Vier-Augen-Regel — der Grund samt direktem Weg bleibt am Antrag stehen.
  const selfApproval = 'Eigene Änderungsanträge dürfen nicht selbst genehmigt werden, wenn ein weiterer Admin vorhanden ist (4-Augen-Prinzip).';

  it('zeigt auch eine Vorprüfung mit 400 am Antrag', async () => {
    mockApi([pendingCr]);
    postMock.mockRejectedValue({ response: { status: 400, data: { detail: 'Datum liegt vor dem ersten Arbeitstag' } } });
    render(<AdminChangeRequests />);
    fireEvent.click(await screen.findByRole('button', { name: 'Genehmigen' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Datum liegt vor dem ersten Arbeitstag');
  });

  it('zeigt die Vier-Augen-Sperre (403) am Antrag', async () => {
    mockApi([pendingCr]);
    postMock.mockRejectedValue({ response: { status: 403, data: { detail: selfApproval } } });
    render(<AdminChangeRequests />);
    fireEvent.click(await screen.findByRole('button', { name: 'Genehmigen' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(selfApproval);
  });

  it('nennt nach der Sammelgenehmigung den Grund am gescheiterten Antrag', async () => {
    mockApi([pendingCr, { ...pendingCr, id: 'cr2' }]);
    postMock.mockResolvedValue({ data: { succeeded: 1, failed: 1, items: [
      { request_id: 'cr1', status: 'failed', error: selfApproval },
      { request_id: 'cr2', status: 'approved', error: null },
    ] } });
    render(<AdminChangeRequests />);
    fireEvent.click(await screen.findByText('Alle 2 auswählen'));
    fireEvent.click(screen.getByRole('button', { name: '2 genehmigen' }));
    const alerts = await screen.findAllByRole('alert');
    expect(alerts).toHaveLength(1);
    expect(alerts[0]).toHaveTextContent(selfApproval);
  });
});

// Review 2026-11-11 (antrag-01/08/10/11/16/18)
describe('<AdminChangeRequests /> Review 2026-11-11', () => {
  it('zeigt die Begründung der §4-Pausenausnahme hervorgehoben (antrag-01)', async () => {
    mockApi([{ ...pendingCr, break_waiver_reason: 'Notfall, keine Vertretung' }]);
    render(<AdminChangeRequests />);
    expect(await screen.findByText(/Notfall, keine Vertretung/)).toBeInTheDocument();
    expect(screen.getByText(/Pausenausnahme \(§ 4 ArbZG\)/)).toBeInTheDocument();
  });

  it('weist in der Sammelauswahl auf Pausenausnahmen hin (antrag-01)', async () => {
    mockApi([{ ...pendingCr, break_waiver_reason: 'Notfall, keine Vertretung' }]);
    render(<AdminChangeRequests />);
    fireEvent.click(await screen.findByLabelText(/Antrag von Anna Meier auswählen/));
    expect(screen.getByRole('status')).toHaveTextContent('1 der ausgewählten Anträge tragen eine Pausenausnahme');
  });

  it('zeigt den beantragten Abwesenheitsgrund und keine leere Stundenzeile (antrag-18/10)', async () => {
    mockApi([{
      ...pendingCr, entry_kind: 'absence', proposed_absence_type: 'paid_leave',
      proposed_reason_label: 'Kind krank', proposed_start_time: '09:00:00', proposed_end_time: '12:00:00',
    }]);
    render(<AdminChangeRequests />);
    expect(await screen.findByText('Kind krank')).toBeInTheDocument();
    expect(screen.queryByText(/Stunden:/)).toBeNull();
  });

  it('zeigt bei einem Ladefehler Meldung und Wiederholen (antrag-11)', async () => {
    getMock.mockRejectedValue(new Error('offline'));
    render(<AdminChangeRequests />);
    expect(await screen.findByRole('alert')).toHaveTextContent('konnten nicht geladen werden');
    expect(screen.queryByText('Keine Anträge vorhanden')).toBeNull();
  });

  it('lädt bei voller Seite weitere Anträge nach und zählt offene vom Server (antrag-08)', async () => {
    const page1 = Array.from({ length: 100 }, (_, i) => ({ ...pendingCr, id: `p${i}`, user_last_name: `N${i}` }));
    const page2 = [{ ...pendingCr, id: 'p100', user_last_name: 'Spaet' }];
    getMock.mockImplementation((url: string) => {
      if (url.includes('pending-count')) return Promise.resolve({ data: { count: 101 } });
      if (url.includes('skip=100')) return Promise.resolve({ data: page2 });
      return Promise.resolve({ data: page1 });
    });
    render(<AdminChangeRequests />);
    expect(await screen.findByText('101 offene Anträge')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Weitere Anträge laden' }));
    expect(await screen.findByText(/Spaet, Anna/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Weitere Anträge laden' })).toBeNull();
  });

  it('behält die Liste, wenn „Weitere Anträge laden“ fehlschlägt (Review F1)', async () => {
    const page1 = Array.from({ length: 100 }, (_, i) => ({ ...pendingCr, id: `p${i}`, user_last_name: `N${i}` }));
    getMock.mockImplementation((url: string) => {
      if (url.includes('pending-count')) return Promise.resolve({ data: { count: 150 } });
      if (url.includes('skip=100')) return Promise.reject(new Error('offline'));
      return Promise.resolve({ data: page1 });
    });
    render(<AdminChangeRequests />);
    fireEvent.click(await screen.findByRole('button', { name: 'Weitere Anträge laden' }));
    await waitFor(() => expect(toast.error).toHaveBeenCalled());
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getByText(/N5, Anna/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Weitere Anträge laden' })).toBeEnabled();
  });

  it('sperrt die Knöpfe sichtbar, solange ein Antrag verarbeitet wird (antrag-16)', async () => {
    mockApi([pendingCr]);
    let release: (v: unknown) => void = () => {};
    postMock.mockImplementation(() => new Promise((res) => { release = res; }));
    render(<AdminChangeRequests />);
    fireEvent.click(await screen.findByRole('button', { name: /^Genehmigen$/ }));
    expect(await screen.findByText('Wird verarbeitet…')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Ablehnen/ })).toBeDisabled();
    release({ data: {} });
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Antrag genehmigt'));
  });
});

// Audit R1-C-04: Filter und Ablehnungsgrund tragen zugängliche Namen.
describe('<AdminChangeRequests /> Beschriftungen', () => {
  it('Personenfilter, Zeitraumfelder und Ablehnungsgrund sind benannt', async () => {
    mockApi([pendingCr]);
    render(<AdminChangeRequests />);
    expect(screen.getByRole('combobox', { name: 'Mitarbeitende filtern' })).toBeInTheDocument();
    fireEvent.click(await screen.findByRole('button', { name: /Ablehnen/ }));
    expect(screen.getByRole('textbox', { name: 'Ablehnungsgrund' })).toBeInTheDocument();
  });
});

describe('<AdminChangeRequests /> mehr als 10 Stunden', () => {
  it('zeigt die Begründung vor dem Genehmigen, auch als Hinweis der Sammelgenehmigung', async () => {
    mockApi([{ ...pendingCr, proposed_max_hours_exception_reason: REASON }]);
    render(<AdminChangeRequests />);
    expect(await screen.findByText('Mehr als 10 Stunden (§ 3 ArbZG):')).toBeInTheDocument();
    expect(screen.getByText(REASON)).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText('Antrag von Anna Meier auswählen'));
    expect(screen.getByText(/1 der ausgewählten Anträge liegen über 10 Stunden/)).toBeInTheDocument();
  });

  it('fehlt sie, gibt die genehmigende Person sie ein', async () => {
    mockApi([pendingCr]);
    postMock.mockRejectedValueOnce(httpError(422, MAX_HOURS_MISSING)).mockResolvedValue({ data: { warnings: [] } });
    render(<AdminChangeRequests />);
    fireEvent.click(await screen.findByRole('button', { name: 'Genehmigen' }));
    fireEvent.change(await screen.findByLabelText(MAX_HOURS_FIELD), { target: { value: REASON } });
    fireEvent.click(screen.getByRole('button', { name: 'Mit Begründung genehmigen' }));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Antrag genehmigt'));
    expect(postMock).toHaveBeenLastCalledWith('/admin/change-requests/cr1/review', {
      action: 'approve', max_hours_exception_reason: REASON,
    });
  });

  it('Abbrechen lässt den Antrag offen und den Grund am Antrag stehen', async () => {
    mockApi([pendingCr]);
    postMock.mockRejectedValue(httpError(422, MAX_HOURS_MISSING));
    render(<AdminChangeRequests />);
    fireEvent.click(await screen.findByRole('button', { name: 'Genehmigen' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Abbrechen' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(MAX_HOURS_MISSING);
    expect(postMock).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('button', { name: 'Genehmigen' })).toBeEnabled();
  });
});
