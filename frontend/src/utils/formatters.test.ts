import { describe, it, expect } from 'vitest';
import { formatHoursHM, formatHoursHMText, parseHours, formatClockTime, formatWeeklyHoursChanges, formatDayCount, formatDayNumber, formatDecimalDe, formatMonthYearDe, pluralDe, formatFixedDe, formatRotation, deHoursExact } from './formatters';

describe('formatHoursHM', () => {
  it('formats whole hours', () => {
    expect(formatHoursHM(8)).toBe('8:00');
    expect(formatHoursHM(0)).toBe('0:00');
  });

  it('formats fractional hours', () => {
    expect(formatHoursHM(6.5)).toBe('6:30');
    expect(formatHoursHM(1.25)).toBe('1:15');
    expect(formatHoursHM(0.1)).toBe('0:06');
  });

  it('formats negative hours (overtime deficit)', () => {
    expect(formatHoursHM(-1.5)).toBe('-1:30');
    expect(formatHoursHM(-0.5)).toBe('-0:30');
  });

  it('rolls 60 minutes up to the next hour (rounding edge)', () => {
    // 7.999… rounds minutes to 60 → should read as 8:00 not 7:60
    expect(formatHoursHM(7.9999)).toBe('8:00');
  });

  it('returns "0:00" for NaN / Infinity (F-048 guard)', () => {
    expect(formatHoursHM(NaN)).toBe('0:00');
    expect(formatHoursHM(Infinity)).toBe('0:00');
    expect(formatHoursHM(-Infinity)).toBe('0:00');
  });
});

describe('formatHoursHMText', () => {
  it('formats whole + fractional hours as "Xh Ymin"', () => {
    expect(formatHoursHMText(8)).toBe('8h');
    expect(formatHoursHMText(8.5)).toBe('8h 30min');
  });

  it('rolls 60 minutes up to the next hour (the "7h 60min" bug)', () => {
    expect(formatHoursHMText(7.9999)).toBe('8h');
  });

  it('signed: + for positive, - for negative (balance display)', () => {
    expect(formatHoursHMText(1.5, { signed: true })).toBe('+1h 30min');
    expect(formatHoursHMText(-1.5, { signed: true })).toBe('-1h 30min');
    expect(formatHoursHMText(2, { signed: true })).toBe('+2h');
  });

  it('unsigned: no + prefix for positive', () => {
    expect(formatHoursHMText(2)).toBe('2h');
    expect(formatHoursHMText(-2)).toBe('-2h');
  });

  it('dashForZero renders 0 and non-finite as "–"', () => {
    expect(formatHoursHMText(0, { dashForZero: true })).toBe('–');
    expect(formatHoursHMText(NaN, { dashForZero: true })).toBe('–');
    expect(formatHoursHMText(Infinity, { dashForZero: true })).toBe('–');
  });

  it('non-finite without dashForZero falls back to "0h" (no "NaNh NaNmin")', () => {
    expect(formatHoursHMText(NaN)).toBe('0h');
    expect(formatHoursHMText(Infinity)).toBe('0h');
  });
});

describe('parseHours', () => {
  it('parses valid numeric strings', () => {
    expect(parseHours('8')).toBe(8);
    expect(parseHours('6.5')).toBe(6.5);
  });

  it('returns 0 for empty/invalid input', () => {
    expect(parseHours('')).toBe(0);
    expect(parseHours('abc')).toBe(0);
  });
});

describe('formatClockTime', () => {
  it('truncates a "HH:MM:SS" backend time to "HH:MM"', () => {
    expect(formatClockTime('08:30:00')).toBe('08:30');
    expect(formatClockTime('17:05')).toBe('17:05');
  });

  it('#382: null/undefined end_time (open, running entry) does NOT throw and uses the fallback', () => {
    // A clocked-in entry has end_time=null; `null.substring()` used to crash the
    // Admin-Dashboard detail view (ErrorBoundary "Etwas ist schiefgelaufen").
    expect(formatClockTime(null)).toBe('–');
    expect(formatClockTime(undefined)).toBe('–');
    expect(formatClockTime(null, 'offen')).toBe('offen');
    expect(formatClockTime(undefined, '17:00')).toBe('17:00');
  });
});

describe('formatWeeklyHoursChanges (#415)', () => {
  it('renders nothing when the weekly hours did not change in the period', () => {
    // Unveränderte Berichte müssen exakt so aussehen wie vor #415.
    expect(formatWeeklyHoursChanges([])).toBe('');
    expect(formatWeeklyHoursChanges(undefined)).toBe('');
    expect(formatWeeklyHoursChanges(null)).toBe('');
  });

  it('names date and new value in German format', () => {
    expect(
      formatWeeklyHoursChanges([{ effective_from: '2026-03-15', weekly_hours: 20 }]),
    ).toBe('ab 15.03.2026: 20,0 Std/Woche');
  });

  it('joins multiple changes in order', () => {
    expect(
      formatWeeklyHoursChanges([
        { effective_from: '2026-03-10', weekly_hours: 30 },
        { effective_from: '2026-09-01', weekly_hours: 20.5 },
      ]),
    ).toBe('ab 10.03.2026: 30,0 Std/Woche; ab 01.09.2026: 20,5 Std/Woche');
  });

  it('matches the wording the file exports use, so screen and export agree', () => {
    // Muss byte-identisch zu export_service.format_weekly_hours_history sein.
    expect(
      formatWeeklyHoursChanges([{ effective_from: '2026-03-15', weekly_hours: 30 }]),
    ).toBe('ab 15.03.2026: 30,0 Std/Woche');
  });

  it('keeps quarter hours in the uniform wording, too', () => {
    // Zwilling: TestDeHoursExactIsAByteIdenticalUpgrade::test_uniform_history_keeps_the_full_value.
    // `working_hours_changes.weekly_hours` ist seit #431 Numeric(4,2), 38,25 h
    // also speicherbar. Mit dem früheren toFixed(1) stünde hier "38,3",
    // während der Datei-Export "38,2" schrieb (Python rundet half-even).
    expect(
      formatWeeklyHoursChanges([{ effective_from: '2026-03-01', weekly_hours: 38.25 }]),
    ).toBe('ab 01.03.2026: 38,25 Std/Woche');
  });

  it('renders every value the old column could hold exactly as before', () => {
    // Zwilling: TestDeHoursExactIsAByteIdenticalUpgrade::test_identical_for_every_value_the_old_column_could_hold.
    // Vor #431 war die Spalte Numeric(4,1) → 0,0 bis 60,0 in Zehntelschritten.
    // Für jeden dieser Werte muss die neue Formatierung zeichengleich zur
    // früheren toFixed(1)-Fassung sein.
    for (let i = 0; i <= 600; i++) {
      const value = i / 10;
      expect(
        formatWeeklyHoursChanges([{ effective_from: '2026-03-01', weekly_hours: value }]),
      ).toBe(`ab 01.03.2026: ${value.toFixed(1).replace('.', ',')} Std/Woche`);
    }
  });

  // ── #431: Tagesplan ────────────────────────────────────────────────
  //
  // Jede Erwartung hier hat ihren wortgleichen Zwilling in
  // backend/tests/test_415_working_hours_history_reports.py
  // (TestFormatDayPlanHistory) — Bildschirm und Datei müssen denselben Satz
  // sagen.

  it('names the weekdays when the employee has an individual day plan', () => {
    // Zwilling: TestFormatDayPlanHistory::test_format_names_the_weekdays
    expect(
      formatWeeklyHoursChanges([
        {
          effective_from: '2026-03-01',
          weekly_hours: 17,
          use_daily_schedule: true,
          day_hours: [8, 5, 4, null, null],
          work_days_per_week: 3,
        },
      ]),
    ).toBe('ab 01.03.2026: Mo 8,0 / Di 5,0 / Mi 4,0 = 17,0 h/Woche');
  });

  it('leaves out weekdays without hours', () => {
    // Zwilling: TestFormatDayPlanHistory::test_weekdays_without_hours_are_left_out
    expect(
      formatWeeklyHoursChanges([
        {
          effective_from: '2026-03-01',
          weekly_hours: 13,
          use_daily_schedule: true,
          day_hours: [8, 0, 5, null, 0],
          work_days_per_week: 2,
        },
      ]),
    ).toBe('ab 01.03.2026: Mo 8,0 / Mi 5,0 = 13,0 h/Woche');
  });

  it('shows quarter hours exactly, like the file export does', () => {
    // Zwilling: TestFormatDayPlanHistory::test_quarter_hours_are_shown_exactly.
    // Mit toFixed(1) stünde hier "8,3", im Backend dagegen "8,2" — Bildschirm
    // und Datei würden sich widersprechen.
    expect(
      formatWeeklyHoursChanges([
        {
          effective_from: '2026-03-01',
          weekly_hours: 17.75,
          use_daily_schedule: true,
          day_hours: [8.25, 5.5, 4, null, null],
          work_days_per_week: 3,
        },
      ]),
    ).toBe('ab 01.03.2026: Mo 8,25 / Di 5,5 / Mi 4,0 = 17,75 h/Woche');
  });

  it('joins both wordings in one history', () => {
    // Zwilling: TestFormatDayPlanHistory::test_mixed_history_joins_both_wordings
    expect(
      formatWeeklyHoursChanges([
        { effective_from: '2026-03-01', weekly_hours: 20 },
        {
          effective_from: '2026-07-01',
          weekly_hours: 17,
          use_daily_schedule: true,
          day_hours: [8, 5, 4, null, null],
          work_days_per_week: 3,
        },
      ]),
    ).toBe(
      'ab 01.03.2026: 20,0 Std/Woche; ab 01.07.2026: Mo 8,0 / Di 5,0 / Mi 4,0 = 17,0 h/Woche',
    );
  });

  it('falls back to the uniform wording when no weekday carries hours', () => {
    // Zwilling: TestFormatDayPlanHistory::test_day_plan_without_any_hours_falls_back_to_the_weekly_sum
    expect(
      formatWeeklyHoursChanges([
        {
          effective_from: '2026-03-01',
          weekly_hours: 0,
          use_daily_schedule: true,
          day_hours: [null, null, null, null, null],
          work_days_per_week: 3,
        },
      ]),
    ).toBe('ab 01.03.2026: 0,0 Std/Woche');
  });

  // ── Abschluss-Review #431, Fund 1: Arbeitstage-Wechsel ──────────────
  //
  // Zwilling: backend/tests/test_415_working_hours_history_reports.py
  // (TestWorkDaysChangeIsNamed). Der Befund „Arbeitstage geändert" kommt vom
  // Server (`work_days_changed`), weil die Antwort nur die Änderungen trägt —
  // das Basissegment davor sieht der Bildschirm nie.

  it('names the work days when they changed at unchanged weekly hours', () => {
    // Zwilling: test_work_days_change_at_equal_weekly_hours_is_named.
    // Vorher stand hier „ab 16.03.2026: 40,0 Std/Woche" neben einer Kopfzeile
    // „40,0" — zweimal dieselbe Zahl, während das Tagessoll von 8,00 auf 10,00
    // sprang.
    expect(
      formatWeeklyHoursChanges([
        {
          effective_from: '2026-03-16',
          weekly_hours: 40,
          work_days_per_week: 4,
          work_days_changed: true,
        },
      ]),
    ).toBe('ab 16.03.2026: 40,0 Std/Woche auf 4 Arbeitstage');
  });

  it('uses the singular for a single work day', () => {
    // Zwilling: test_single_work_day_is_singular
    expect(
      formatWeeklyHoursChanges([
        {
          effective_from: '2026-03-16',
          weekly_hours: 8,
          work_days_per_week: 1,
          work_days_changed: true,
        },
      ]),
    ).toBe('ab 16.03.2026: 8,0 Std/Woche auf 1 Arbeitstag');
  });

  it('keeps the frozen #415 wording when the work days did not change', () => {
    // Zwilling: test_unchanged_work_days_keep_the_frozen_415_wording.
    // Vor #431 waren die Arbeitstage nicht historisiert — alle Segmente trugen
    // denselben Wert, der Zusatz kann dort nie erscheinen.
    for (const workDays of [1, 2, 3, 4, 5, 6, 7]) {
      expect(
        formatWeeklyHoursChanges([
          {
            effective_from: '2026-03-15',
            weekly_hours: 30,
            work_days_per_week: workDays,
            work_days_changed: false,
          },
        ]),
      ).toBe('ab 15.03.2026: 30,0 Std/Woche');
    }
    // Eine Antwort ganz ohne das Feld (Altbestand/Testdouble) behauptet nichts.
    expect(
      formatWeeklyHoursChanges([
        { effective_from: '2026-03-15', weekly_hours: 30, work_days_per_week: 4 },
      ]),
    ).toBe('ab 15.03.2026: 30,0 Std/Woche');
  });

  it('names the work days only on the segment that changes them', () => {
    // Zwilling: test_only_the_changing_segment_names_the_days
    expect(
      formatWeeklyHoursChanges([
        {
          effective_from: '2026-03-10',
          weekly_hours: 40,
          work_days_per_week: 4,
          work_days_changed: true,
        },
        {
          effective_from: '2026-09-01',
          weekly_hours: 30,
          work_days_per_week: 4,
          work_days_changed: false,
        },
      ]),
    ).toBe('ab 10.03.2026: 40,0 Std/Woche auf 4 Arbeitstage; ab 01.09.2026: 30,0 Std/Woche');
  });

  it('leaves the day-plan wording untouched', () => {
    // Zwilling: test_day_plan_wording_is_untouched — im Tagesplan stehen die
    // Arbeitstage bereits als benannte Wochentage da.
    expect(
      formatWeeklyHoursChanges([
        {
          effective_from: '2026-03-01',
          weekly_hours: 17,
          use_daily_schedule: true,
          day_hours: [8, 5, 4, null, null],
          work_days_per_week: 3,
          work_days_changed: true,
        },
      ]),
    ).toBe('ab 01.03.2026: Mo 8,0 / Di 5,0 / Mi 4,0 = 17,0 h/Woche');
  });

  it('stays silent when the flag is set but the count is missing', () => {
    // Defensiv, Zwilling: `_work_days_suffix` steigt bei `None` aus.
    expect(
      formatWeeklyHoursChanges([
        { effective_from: '2026-03-16', weekly_hours: 40, work_days_changed: true },
      ]),
    ).toBe('ab 16.03.2026: 40,0 Std/Woche');
  });
});

describe('formatDayCount (#496)', () => {
  it('uses the singular only for exactly one day', () => {
    expect(formatDayCount(1)).toBe('1 Tag');
    expect(formatDayCount(4)).toBe('4 Tage');
    expect(formatDayCount(0)).toBe('0 Tage');
  });

  it('writes fractions with a German decimal comma', () => {
    // Halbtag = 0,5; halber Feiertag (24./31.12.) = 0,5; beides zusammen = 0,25.
    expect(formatDayCount(0.5)).toBe('0,5 Tage');
    expect(formatDayCount(3.5)).toBe('3,5 Tage');
    expect(formatDayCount(0.25)).toBe('0,25 Tage');
  });

  it('does not leak float noise', () => {
    expect(formatDayCount(0.1 + 0.2)).toBe('0,3 Tage');
  });
});

describe('formatWeeklyHoursChanges mit Arbeitszeit-Blöcken (Spec 15.2, wortgleich zum Backend)', () => {
  const B = [
    { blocks: [{ start: '08:00', end: '12:00' }, { start: '15:00', end: '18:00' }], pause_minutes: 30 },
    { blocks: [{ start: '08:00', end: '13:00' }], pause_minutes: 0 },
    { blocks: [], pause_minutes: 0 }, { blocks: [], pause_minutes: 0 }, { blocks: [], pause_minutes: 0 },
  ];
  const legacyEmpty = { blocks: [], pause_minutes: null };

  it('neue Blöcke', () => {
    expect(formatWeeklyHoursChanges([{
      effective_from: '2026-09-01', weekly_hours: 11.5, use_daily_schedule: true,
      day_hours: [6.5, 5, null, null, null], work_days_per_week: 2, blocks: B, blocks_changed: true,
    }])).toBe('ab 01.09.2026: Mo 08:00–12:00 + 15:00–18:00 (Pause 30 Min) / Di 08:00–13:00 = 11,5 h/Woche');
  });

  it('Blöcke entfernt', () => {
    expect(formatWeeklyHoursChanges([{
      effective_from: '2026-10-01', weekly_hours: 11.5, use_daily_schedule: true,
      day_hours: [6.5, 5, null, null, null], work_days_per_week: 2, blocks: null, blocks_changed: true,
    }])).toBe('ab 01.10.2026: Mo 6,5 / Di 5,0 = 11,5 h/Woche · ohne Arbeitszeit-Blöcke');
  });

  it('Altfenster', () => {
    expect(formatWeeklyHoursChanges([{
      effective_from: '2026-09-01', weekly_hours: 40, use_daily_schedule: false, work_days_per_week: 5,
      blocks: [{ blocks: [{ start: '07:30', end: '16:30' }], pause_minutes: null }, legacyEmpty, legacyEmpty,
        legacyEmpty, legacyEmpty],
      blocks_changed: true,
    }])).toBe('ab 01.09.2026: 40,0 Std/Woche · Mo 07:30–16:30 (nur Kappung)');
  });

  it('ohne Blockänderung byte-identisch', () => {
    expect(formatWeeklyHoursChanges([{ effective_from: '2026-09-01', weekly_hours: 30, blocks: B }]))
      .toBe('ab 01.09.2026: 30,0 Std/Woche');
  });
});

describe('formatDecimalDe (F069)', () => {
  it('formats without trailing zeros, two decimals at most', () => {
    expect(formatDecimalDe(43.3)).toBe('43,3');
    expect(formatDecimalDe(4.25)).toBe('4,25');
    expect(formatDecimalDe(40)).toBe('40');
    expect(formatDecimalDe(1.005 + 0.001)).toBe('1,01');
  });
});

describe('formatDayNumber (Teil A)', () => {
  it('formatDayNumber', () => {
    expect(formatDayNumber(30)).toBe('30');
    expect(formatDayNumber(13.1)).toBe('13,1');
    expect(formatDayNumber(24.5)).toBe('24,5');
  });
});

describe('formatMonthYearDe (P1.3)', () => {
  it('nennt den Monat deutsch, unabhängig von der Browsersprache', () => {
    expect(formatMonthYearDe('2026-10')).toBe('Oktober 2026');
    expect(formatMonthYearDe('2026-03')).toBe('März 2026');
    expect(formatMonthYearDe('2027-01')).toBe('Januar 2027');
  });

  it('gibt ungültige Eingaben unverändert zurück', () => {
    expect(formatMonthYearDe('kaputt')).toBe('kaputt');
    expect(formatMonthYearDe('2026-13')).toBe('2026-13');
  });
});

describe('pluralDe (P4.2)', () => {
  it('Einzahl nur bei genau 1', () => {
    expect(pluralDe(1, 'Eintrag', 'Einträge')).toBe('1 Eintrag');
    expect(pluralDe(0, 'Eintrag', 'Einträge')).toBe('0 Einträge');
    expect(pluralDe(2, 'Konflikt', 'Konflikte')).toBe('2 Konflikte');
  });
});

describe('formatFixedDe (P4.3)', () => {
  it('feste Nachkommastellen mit deutschem Komma', () => {
    expect(formatFixedDe(13.9, 2)).toBe('13,90');
    expect(formatFixedDe(2, 1)).toBe('2,0');
    expect(formatFixedDe(25, 1)).toBe('25,0');
    expect(formatFixedDe(-0.5, 1)).toBe('-0,5');
  });
});

describe('formatDateDE / formatAbsenceHoursHM (antrag-10)', async () => {
  const { formatDateDE, formatAbsenceHoursHM } = await import('./formatters');
  it('formatiert und fängt fehlende Daten ab', () => {
    expect(formatDateDE('2026-06-01')).toBe('01.06.2026');
    expect(formatDateDE(undefined)).toBe('–');
    expect(formatDateDE('undefined')).toBe('–');
    // Review F5: kein Datums-Rollover, Format wie formatIsoDateDe
    expect(formatDateDE('2026-02-30')).toBe('–');
    expect(formatDateDE('2026-06-01T10:00:00')).toBe('–');
  });
  it('liefert H:MM oder null', () => {
    expect(formatAbsenceHoursHM(7.6)).toBe('7:36 h');
    expect(formatAbsenceHoursHM(null)).toBeNull();
    expect(formatAbsenceHoursHM(undefined)).toBeNull();
  });
});

describe('formatRotation (#613, wortgleich zu export_service.format_rotation)', () => {
  const w1 = { hours: [8, 8, 8, 8, 2], blocks: null };
  it('Wechsel ab dem Montag der Woche 1 — ohne Klammerzusatz', () => {
    const rot = { anchor: '2026-12-14', weeks: [w1, { hours: [8, 8, 8, 2, 0], blocks: null }] };
    expect(formatRotation(rot, 30, '2026-12-14')).toBe(
      'Ø 30,0 h im Wechsel über 2 Wochen ab 14.12.2026: Woche 1 Mo 8,0 / Di 8,0 / Mi 8,0 / Do 8,0 / Fr 2,0 = 34,0 h, '
      + 'Woche 2 Mo 8,0 / Di 8,0 / Mi 8,0 / Do 2,0 = 26,0 h',
    );
  });
  it('Gültig ab mitten im Zyklus — Klammerzusatz und freie Woche', () => {
    const rot = { anchor: '2026-12-14', weeks: [w1, { hours: [0, 0, 0, 0, 0], blocks: null }] };
    expect(formatRotation(rot, 17, '2026-12-23')).toBe(
      'Ø 17,0 h im Wechsel über 2 Wochen ab 23.12.2026 (Woche 1 ab 14.12.2026): '
      + 'Woche 1 Mo 8,0 / Di 8,0 / Mi 8,0 / Do 8,0 / Fr 2,0 = 34,0 h, Woche 2 frei',
    );
  });
  it('Blockwochen nennen die Blöcke; eine Blockwoche ohne Block ist frei', () => {
    const empty = [0, 1, 2, 3, 4].map(() => ({ blocks: [], pause_minutes: 0 }));
    const blocks = empty.map((d, i) => (i === 0
      ? { blocks: [{ start: '08:00', end: '12:00' }, { start: '15:00', end: '18:05' }], pause_minutes: 30 }
      : d));
    const rot = {
      anchor: '2026-12-14',
      weeks: [{ hours: [6.583333, 0, 0, 0, 0], blocks }, { hours: [0, 0, 0, 0, 0], blocks: empty }],
    };
    expect(formatRotation(rot, 3.291667, '2026-12-14')).toBe(
      'Ø 3,29 h im Wechsel über 2 Wochen ab 14.12.2026: '
      + 'Woche 1 Mo 08:00–12:00 + 15:00–18:05 (Pause 30 Min) = 6,58 h, Woche 2 frei',
    );
  });
  it('formatWeeklyHoursChanges ersetzt den Satz eines Segments im Wechsel', () => {
    const rot = { anchor: '2026-12-14', weeks: [w1, { hours: [8, 8, 8, 2, 0], blocks: null }] };
    expect(formatWeeklyHoursChanges([
      { effective_from: '2026-12-14', weekly_hours: 30, use_daily_schedule: true, rotation: rot },
    ])).toBe(formatRotation(rot, 30, '2026-12-14'));
  });
});

describe('deHoursExact rundet die Dezimaldarstellung kaufmännisch (#613 Review H2, Zwilling _de_hours_exact)', () => {
  it.each([
    [30.125, '30,13'], [7.625, '7,63'], [7.375, '7,38'], [0.285, '0,29'], [4.083333, '4,08'],
    [8, '8,0'], [8.25, '8,25'], [1e-7, '0,0'], [-7.125, '-7,13'], [-0, '0,0'], [38.25, '38,25'], [60, '60,0'], [0, '0,0'],
  ])('%s → %s', (value, text) => {
    expect(deHoursExact(value)).toBe(text);
  });
});

describe('formatWeeklyHoursChanges mit Wechsel zu Beginn (#613)', () => {
  const base = {
    effective_from: '2026-12-01', weekly_hours: 30, use_daily_schedule: true,
    day_hours: [8, 8, 8, 5, 1], work_days_per_week: 5,
    rotation: { anchor: '2026-12-14', weeks: [
      { hours: [8, 8, 8, 8, 2], blocks: null }, { hours: [8, 8, 8, 2, 0], blocks: null }] },
  } as any;

  it('nennt den Wechsel allein (Zwilling format_weekly_hours_history, Langform)', () => {
    expect(formatWeeklyHoursChanges([], base)).toBe(
      'Ø 30,0 h im Wechsel über 2 Wochen ab 01.12.2026 (Woche 1 ab 14.12.2026): '
      + 'Woche 1 Mo 8,0 / Di 8,0 / Mi 8,0 / Do 8,0 / Fr 2,0 = 34,0 h, '
      + 'Woche 2 Mo 8,0 / Di 8,0 / Mi 8,0 / Do 2,0 = 26,0 h');
  });

  it('ohne Basis-Wechsel unverändert', () => {
    expect(formatWeeklyHoursChanges([], null)).toBe('');
    expect(formatWeeklyHoursChanges(undefined)).toBe('');
  });
});
