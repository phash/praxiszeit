import { describe, it, expect, vi } from 'vitest';
import { showArbzgWarnings, showResponseWarning, stripWarningCode } from './arbzgWarnings';

describe('#377 stripWarningCode', () => {
  it('strips codes that contain digits (regression: [A-Z_]+ missed the 50)', () => {
    expect(stripWarningCode('MILOG_ACCOUNT_50: Konto über Grenze')).toBe('Konto über Grenze');
  });
  it('strips codes without digits', () => {
    expect(stripWarningCode('MILOG_SETTLEMENT_DUE: bald fällig')).toBe('bald fällig');
  });
  it('leaves a string without a colon unchanged', () => {
    expect(stripWarningCode('kein Code hier')).toBe('kein Code hier');
  });
});

function mockToast() {
  return { warning: vi.fn() };
}

describe('showArbzgWarnings', () => {
  // #462: Die Kappung auf das Soll-Fenster lief stumm — der Melder hielt sie
  // für eine Viertelstunden-Rundung. Der Servertext nennt die konkreten Zeiten
  // und muss deshalb wörtlich durchgereicht werden.
  it('zeigt die Kappungs-Warnung mit den Zeiten aus dem Servertext', () => {
    const toast = mockToast();
    showArbzgWarnings(toast, [
      'WORK_WINDOW_CLAMPED: Die eingetragene Zeit wurde auf das hinterlegte Arbeitszeit-Fenster gekappt (Beginn 07:00 \u2192 07:45; Puffer 15 Minuten).',
    ]);
    expect(toast.warning).toHaveBeenCalledTimes(1);
    const text = (toast.warning as ReturnType<typeof vi.fn>).mock.calls[0][0] as string;
    expect(text).toContain('07:00');
    expect(text).toContain('07:45');
    expect(text).not.toContain('WORK_WINDOW_CLAMPED');
  });

  it('faellt auf einen eigenen Text zurueck, wenn der Server keinen mitschickt', () => {
    const toast = mockToast();
    showArbzgWarnings(toast, ['WORK_WINDOW_CLAMPED']);
    expect(toast.warning).toHaveBeenCalledWith(
      expect.stringContaining('Arbeitszeit-Fenster'),
    );
  });

  it('does nothing for empty/missing input', () => {
    const toast = mockToast();
    showArbzgWarnings(toast, undefined);
    showArbzgWarnings(toast, null);
    showArbzgWarnings(toast, []);
    expect(toast.warning).not.toHaveBeenCalled();
  });

  it('maps DAILY_HOURS_WARNING to a §3-flavoured message', () => {
    const toast = mockToast();
    showArbzgWarnings(toast, ['DAILY_HOURS_WARNING']);
    expect(toast.warning).toHaveBeenCalledOnce();
    expect(toast.warning.mock.calls[0][0]).toMatch(/§3/);
    expect(toast.warning.mock.calls[0][0]).toMatch(/8 Stunden/);
  });

  it('passes through the detail text for REST_TIME_WARNING', () => {
    const toast = mockToast();
    showArbzgWarnings(toast, [
      'REST_TIME_WARNING: Nur 9.5h Ruhezeit seit letztem Arbeitsende (Minimum: 11h, §5 ArbZG)',
    ]);
    expect(toast.warning.mock.calls[0][0]).toContain('9.5h');
    expect(toast.warning.mock.calls[0][0]).toContain('§5');
  });

  it('emits one toast per warning entry', () => {
    const toast = mockToast();
    showArbzgWarnings(toast, [
      'DAILY_HOURS_WARNING',
      'WEEKLY_HOURS_WARNING',
      'SUNDAY_WORK',
    ]);
    expect(toast.warning).toHaveBeenCalledTimes(3);
  });

  // R4-C-07: Die Ausnahme regelt § 10 ArbZG (§ 9 ist das Verbot). Mit eingetragenem Grund
  // fordert der Hinweis ihn nicht noch einmal an.
  it('Sonn-/Feiertag ohne Grund: Aufforderung nennt § 10', () => {
    const toast = mockToast();
    showArbzgWarnings(toast, ['SUNDAY_WORK', 'HOLIDAY_WORK']);
    for (const [msg] of toast.warning.mock.calls) {
      expect(msg).toContain('§10 ArbZG');
      expect(msg).toContain('bitte Ausnahmegrund');
    }
  });

  it('Sonn-/Feiertag mit eingetragenem Grund: keine Aufforderung', () => {
    const toast = mockToast();
    showArbzgWarnings(toast, ['SUNDAY_WORK', 'HOLIDAY_WORK'], { sunday_exception_reason: 'Notdienst laut Plan' });
    expect(toast.warning).toHaveBeenCalledTimes(2);
    for (const [msg] of toast.warning.mock.calls) {
      expect(msg).not.toContain('bitte');
      expect(msg).toContain('Ausnahmegrund (§10 ArbZG) eingetragen');
    }
  });

  it('Sonn-/Feiertag aus Verwaltungswegen: Servertext (mit oder ohne Aufforderung) gilt', () => {
    const toast = mockToast();
    showArbzgWarnings(toast, ['HOLIDAY_WORK: Feiertagsarbeit eingetragen (§9 ArbZG).']);
    expect(toast.warning.mock.calls[0][0]).toBe('Feiertagsarbeit eingetragen (§9 ArbZG).');
  });

  it('falls back to the raw entry for unknown codes', () => {
    const toast = mockToast();
    showArbzgWarnings(toast, ['§6 ArbZG: Nachtarbeitnehmer – Tageslimit 8h überschritten']);
    expect(toast.warning.mock.calls[0][0]).toMatch(/Nachtarbeitnehmer/);
  });

  it('#377 shows MILOG_ACCOUNT_50 detail without the code prefix', () => {
    const toast = mockToast();
    showArbzgWarnings(toast, [
      'MILOG_ACCOUNT_50: Konto-Plusstunden dieses Monats (20:00 h) über 50 % der vereinbarten Monatszeit (Grenze 16:30 h, § 2 Abs. 2 MiLoG; sofern zur Mindestlohnhöhe vergütet).',
    ]);
    const msg = toast.warning.mock.calls[0][0];
    expect(msg).toContain('§ 2 Abs. 2 MiLoG');
    expect(msg).not.toContain('MILOG_ACCOUNT_50');
  });

  it('#377 maps MILOG_SETTLEMENT_DUE', () => {
    const toast = mockToast();
    showArbzgWarnings(toast, ['MILOG_SETTLEMENT_DUE: Konto-Stunden aus 01/2025 (9:00 h) überfällig — Ausgleich binnen 12 Monaten (§ 2 Abs. 2 MiLoG).']);
    expect(toast.warning.mock.calls[0][0]).toContain('überfällig');
  });

  it('#377 Baustein 2b shows MILOG_MONTHLY_EXCEEDED detail without the code prefix', () => {
    const toast = mockToast();
    showArbzgWarnings(toast, [
      'MILOG_MONTHLY_EXCEEDED: Erfasste Stunden 60:00 h im 03/2026 übersteigen die vereinbarte Monatsarbeitszeit (55:00 h). Bitte prüfen (sofern zur Mindestlohnhöhe vergütet).',
    ]);
    const msg = toast.warning.mock.calls[0][0];
    expect(msg).toContain('60:00 h');
    expect(msg).not.toContain('MILOG_MONTHLY_EXCEEDED');
  });

  it('#376 strips the code prefix for CHILD_SICK_LIMIT and shows the detail', () => {
    const toast = mockToast();
    showArbzgWarnings(toast, [
      'CHILD_SICK_LIMIT: Kind-krank-Anspruch überschritten (2.0 von 1 Tagen 2026 verbraucht, §45 SGB V).',
    ]);
    expect(toast.warning).toHaveBeenCalledOnce();
    const msg = toast.warning.mock.calls[0][0];
    expect(msg).toContain('Kind-krank-Anspruch überschritten');
    // the raw default branch would keep the "CHILD_SICK_LIMIT:" code prefix — the
    // dedicated case must strip it (proves the case actually ran).
    expect(msg).not.toContain('CHILD_SICK_LIMIT');
  });
});

describe('U3 showResponseWarning (Audit 2026-07-31)', () => {
  it('shows the warning text of a Fix #5 stale-year-closing 200 response', () => {
    const toast = mockToast();
    showResponseWarning(toast, {
      warning: 'Der Jahresabschluss für Jahr 2025 ist bereits erfolgt, der Übertrag für 2026 ist damit veraltet.',
    });
    expect(toast.warning).toHaveBeenCalledOnce();
    expect(toast.warning.mock.calls[0][0]).toContain('Jahresabschluss für Jahr 2025');
  });

  it('does nothing for a normal 204 response (axios sets data to an empty string)', () => {
    const toast = mockToast();
    showResponseWarning(toast, '');
    expect(toast.warning).not.toHaveBeenCalled();
  });

  it('does nothing when there is no warning field, undefined, or null', () => {
    const toast = mockToast();
    showResponseWarning(toast, { some_other_field: 'x' });
    showResponseWarning(toast, undefined);
    showResponseWarning(toast, null);
    showResponseWarning(toast, { warning: '' });
    expect(toast.warning).not.toHaveBeenCalled();
  });

  it('ignores a non-string warning field instead of throwing', () => {
    const toast = mockToast();
    expect(() => showResponseWarning(toast, { warning: 42 })).not.toThrow();
    expect(toast.warning).not.toHaveBeenCalled();
  });
});

describe('Spec 2026-10-08, 8.3/8.4: weiche Anwesenheits-Codes', () => {
  it.each([
    'PRESENCE_DAILY_HOURS: §3 ArbZG: Laut Stempel 12:00 h anwesend (abzüglich erfasster Pausen) – mehr als 10 Stunden.',
    'PRESENCE_BREAK: §4 ArbZG: Durchgehend über die Lücke zwischen den Arbeitsblöcken gestempelt – eine Ruhepause ist nicht erfasst (10:00 h Anwesenheit).',
    'PRESENCE_WEEKLY_HOURS: §3 ArbZG: Laut Stempel 50:00 h in dieser Woche anwesend (abzüglich erfasster Pausen) – mehr als 48 Stunden.',
    'BREAK_IN_GAP: Pause in der Lücke wird zusätzlich abgezogen: 30 Min Pause und 2:30 h nicht angerechnet zwischen den Arbeitsblöcken.',
  ])('reicht den Servertext durch: %s', (raw) => {
    const toast = mockToast();
    showArbzgWarnings(toast, [raw]);
    expect(toast.warning).toHaveBeenCalledWith(raw.slice(raw.indexOf(':') + 1).trim());
  });

  it.each(['PRESENCE_DAILY_HOURS', 'PRESENCE_BREAK', 'PRESENCE_WEEKLY_HOURS', 'BREAK_IN_GAP'])(
    'hat einen Rückfalltext ohne Servertext: %s', (code) => {
      const toast = mockToast();
      showArbzgWarnings(toast, [code]);
      const text = (toast.warning as ReturnType<typeof vi.fn>).mock.calls[0][0] as string;
      expect(text).not.toBe(code);
      expect(text.length).toBeGreaterThan(20);
    },
  );
});

describe('Gesamtreview 1.20 (B1): §4 nach „Anerkennen" (Spec 13.3 Schritt 6, P4)', () => {
  // An allen Schreibwegen ist §4 eine Sperre (#499) bzw. eine dokumentierte
  // Ausnahme (BREAK_WAIVER). Einzige Quelle der WEICHEN §4-Warnung ist
  // `credit_override_service.override_warnings` — Code BREAK_WARNING.
  it('zeigt den §4-Text des Servers ohne Code', () => {
    const toast = mockToast();
    const detail = 'Bei mehr als 9 Stunden Arbeitszeit ist eine Pause von mindestens 45 Minuten erforderlich (ArbZG §4). Aktuelle Netto-Arbeitszeit: 12h 0min, Gesamtpause: 0 Minuten.';
    showArbzgWarnings(toast, [`BREAK_WARNING: ${detail}`]);
    expect(toast.warning).toHaveBeenCalledWith(detail);
  });

  it('hat einen §4-Rückfalltext ohne Servertext', () => {
    const toast = mockToast();
    showArbzgWarnings(toast, ['BREAK_WARNING']);
    expect(toast.warning.mock.calls[0][0]).toMatch(/§4/);
    expect(toast.warning.mock.calls[0][0]).not.toBe('BREAK_WARNING');
  });
});

describe('#538/#540: AUTO_CLOSED und ENTRY_OVERLAP', () => {
  it('zeigt den Servertext ohne Code', () => {
    const toast = mockToast();
    const auto = 'Ihr offener Eintrag vom 05.11.2026 (ab 08:00) wurde automatisch geschlossen – angerechnet bis 23:59.';
    const overlap = 'Überschneidung mit dem Eintrag 10:00–11:00 am 05.11.2026: …';
    showArbzgWarnings(toast, [`AUTO_CLOSED: ${auto}`, `ENTRY_OVERLAP: ${overlap}`]);
    expect(toast.warning.mock.calls.map((c: unknown[]) => c[0])).toEqual([auto, overlap]);
  });
});

describe('showArbzgWarnings: mehr als 10 Stunden', () => {
  it('meldet den eingereichten Antrag mit dem Text des Servers', () => {
    const toast = mockToast();
    showArbzgWarnings(toast, ['MAX_HOURS_PENDING: Tagesarbeitszeit würde 10:30 h betragen.', 'MAX_HOURS_PENDING']);
    expect(toast.warning.mock.calls.map((c) => c[0])).toEqual([
      'Zur Genehmigung eingereicht: Tagesarbeitszeit würde 10:30 h betragen.',
      'Mehr als 10 Stunden zur Genehmigung eingereicht (§3 ArbZG).',
    ]);
  });
});
