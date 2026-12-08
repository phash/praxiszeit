import { useId } from 'react';
import HandbookHint from '../../../components/HandbookHint';
import { AUTO_CLOSED_HINT, OPEN_ENTRY_HINT } from '../../../utils/creditOverride';
import type { AbsenceCreditReduction, TimeEntryChange } from './workingHoursTypes';
import { losingEntries, mixedDays, recognizableLosingIds, recognizeRowText } from './recognizeSelection';
import {
  MIXED_DAY_BADGE, mixedDayText, RECOGNIZE_LOSSLESS_NOTE, RECOGNIZE_NOTE, RECOGNIZE_TITLE,
} from './workingHoursTexts';

interface RecognizeEntriesListProps {
  /** `time_entry_changes` der Vorschau (alle neu gekappten Einträge). */
  changes: TimeEntryChange[];
  selected: ReadonlySet<string>;
  onChange: (next: Set<string>) => void;
  /** Option 1 (verlustfreies Datum): die Auswahl wird nicht gesendet — Liste gesperrt mit Hinweis. */
  disabled?: boolean;
  /** #580: `absence_credit_reductions` der Vorschau OHNE Auswahl — Misch-Tage,
   * deren Gutschrift stärker sinkt als das Tagessoll. */
  creditReductions?: AbsenceCreditReduction[];
}

/**
 * Plan 2026-11-21 Task 6 (Spec 6.2): „Einträge, die Zeit verlieren" — je
 * verlierendem Eintrag ein Häkchen. Gewählte Einträge werden beim Speichern
 * der Arbeitszeit-Änderung anerkannt. Nicht anerkennbare (automatisch
 * geschlossene) Einträge haben ein deaktiviertes Häkchen mit dem Hinweis aus
 * `utils/creditOverride.ts` (offene Einträge: `OPEN_ENTRY_HINT`).
 */
export default function RecognizeEntriesList({
  changes, selected, onChange, disabled = false, creditReductions,
}: RecognizeEntriesListProps) {
  const baseId = useId();
  const losing = losingEntries(changes);
  const mixed = mixedDays(changes, creditReductions);
  const mixedDates = new Set(mixed.map((d) => d.date));
  const anyRecognizable = losing.some((c) => c.recognizable);
  const toggle = (id: string, checked: boolean) => {
    const next = new Set(selected);
    if (checked) next.add(id);
    else next.delete(id);
    onChange(next);
  };

  return (
    <section
      aria-labelledby={`${baseId}-title`}
      className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 min-w-0 break-words"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="flex items-center gap-1">
          <h4 id={`${baseId}-title`} className="font-semibold">{RECOGNIZE_TITLE}</h4>
          <HandbookHint hintId="wh-recognize" />
        </div>
        {anyRecognizable && !disabled && (
          <div className="flex gap-1 text-sm">
            <button
              type="button"
              onClick={() => onChange(new Set(recognizableLosingIds(changes)))}
              className="font-medium underline hover:no-underline"
            >
              Alle auswählen
            </button>
            <span aria-hidden="true">/</span>
            <button
              type="button"
              onClick={() => onChange(new Set())}
              className="font-medium underline hover:no-underline"
            >
              Keine
            </button>
          </div>
        )}
      </div>
      {disabled && <p className="mt-1 text-xs text-amber-800">{RECOGNIZE_LOSSLESS_NOTE}</p>}
      <ul className="mt-2 space-y-1">
        {losing.map((c) => {
          const hintId = `${baseId}-${c.entry_id}-hint`;
          const recognizable = !!c.recognizable;
          const enabled = recognizable && !disabled;
          return (
            <li key={c.entry_id}>
              <label className={`flex items-start gap-2 ${enabled ? 'cursor-pointer' : 'cursor-not-allowed text-amber-800'}`}>
                <input
                  type="checkbox"
                  checked={recognizable && selected.has(c.entry_id)}
                  disabled={!enabled}
                  aria-describedby={recognizable ? undefined : hintId}
                  onChange={(e) => toggle(c.entry_id, e.target.checked)}
                  className="w-4 h-4 mt-0.5 shrink-0 text-amber-600 border-gray-300 rounded-sm focus:ring-amber-500"
                />
                <span>
                  {recognizeRowText(c)}
                  {c.blockless_workday && (
                    <span className="ml-2 inline-block rounded bg-amber-200 px-1.5 text-xs font-medium text-amber-900">
                      Tag ohne Block
                    </span>
                  )}
                  {recognizable && mixedDates.has(c.date.slice(0, 10)) && (
                    <span className="ml-2 inline-block rounded bg-amber-200 px-1.5 text-xs font-medium text-amber-900">
                      {MIXED_DAY_BADGE}
                    </span>
                  )}
                </span>
              </label>
              {!recognizable && (
                <p id={hintId} className="ml-6 text-xs text-amber-800">
                  {c.old_end === null ? OPEN_ENTRY_HINT : AUTO_CLOSED_HINT}
                </p>
              )}
            </li>
          );
        })}
      </ul>
      {mixed.length > 0 && (
        <ul aria-label="Misch-Tage" className="mt-2 space-y-0.5 text-xs text-amber-800">
          {mixed.map((d) => {
            // Option 1 sendet keine Auswahl — dann gilt nichts als anerkannt.
            const fixed = !disabled && d.entryIds.some((id) => selected.has(id));
            const state = fixed ? 'fixed' : d.entryIds.length > 0 ? 'fixable' : 'not_fixable';
            return <li key={d.date}>{mixedDayText(d, state)}</li>;
          })}
        </ul>
      )}
      <p className="mt-2 text-xs text-amber-800">{RECOGNIZE_NOTE}</p>
    </section>
  );
}
