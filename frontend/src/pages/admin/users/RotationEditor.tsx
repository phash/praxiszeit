import { useRef, useState } from 'react';
import { Copy } from 'lucide-react';
import WorkBlocksEditor from '../../../components/WorkBlocksEditor';
import { deHoursExact, formatDayNumber, parseHours } from '../../../utils/formatters';
import { ROTATION_MAX_WEEKS, ROTATION_MIN_WEEKS, isPlausibleIsoDate, meanCycleDays, rotationEntitlementSuggestion,
  rotationMean, rotationWeekSums, upcomingRotationWeeks, ROTATION_BASE_VACATION_DAYS } from '../../../utils/rotation';
import { weekMonday } from '../../../utils/shiftRotation';
import { blocksOf } from '../../../utils/workBlocks';
import { DAY_FIELDS, ROTATION_EMPTY_DETAIL, cloneRotationWeek, normaliseDayHours, resizeRotation, rotationAnchor,
  rotationFromForm, rotationWeekErrors, type Mode, type RotationForm, type RotationFormWeek } from './workingHoursSnapshot';
import {
  ROTATION_ANCHOR_INVALID, ROTATION_COPY_LABEL, ROTATION_SICK_HINT, formatDate, rotationFreeBlockWeekHint,
} from './workingHoursTexts';

/** Wie viele Wochen ab „Gültig ab" die Vorschau „Nächste Wochen" zeigt. */
const UPCOMING_WEEKS = 6;

interface DayHoursFieldsProps {
  idPrefix: string;
  hours: number[];
  onChange: (hours: number[]) => void;
}

/** Tagesstunden Mo–Fr einer Zykluswoche (wie „Nach Tagen" im Dialog). */
function DayHoursFields({ idPrefix, hours, onChange }: DayHoursFieldsProps) {
  const values = normaliseDayHours(hours);
  const sum = values.reduce((a, b) => a + b, 0);
  const days = values.filter((h) => h > 0).length;
  return (
    <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
      {DAY_FIELDS.map((f, i) => (
        <div key={f.key}>
          <label htmlFor={`${idPrefix}-${f.key}`} className="block text-xs font-medium text-gray-600 mb-1">
            {f.label}
          </label>
          <input
            id={`${idPrefix}-${f.key}`}
            type="number"
            step="0.25"
            min="0"
            max="24"
            value={values[i]}
            onChange={(e) => onChange(values.map((v, k) => (k === i ? parseHours(e.target.value) : v)))}
            className="w-full px-2 py-1 text-center border border-gray-300 rounded-sm focus:ring-2 focus:ring-primary text-sm"
          />
        </div>
      ))}
      <p className="col-span-full text-sm text-gray-700 mt-1">
        → {deHoursExact(Math.round(sum * 100) / 100)} h/Woche · {days} {days === 1 ? 'Arbeitstag' : 'Arbeitstage'}
      </p>
    </div>
  );
}

interface RotationEditorProps {
  /** „Nach Tagen" oder „Nach Arbeitsblöcken" — der Editor je Woche. */
  mode: Exclude<Mode, 'even'>;
  value: RotationForm;
  onChange: (next: RotationForm) => void;
  effectiveFrom: string;
  /** Feste Monatsarbeitszeit: Werte sind geplante Anwesenheit (wie `WorkBlocksEditor`). */
  plannedPresence?: boolean;
}

/**
 * #613: Wechsel alle N Wochen im Dialog „Arbeitszeit anpassen…" — Zahl der
 * Wochen, „Woche 1 beginnt am", Reiter je Woche mit dem vorhandenen Editor,
 * „Woche 1 in alle Wochen kopieren" und darunter Mittel, Stunden je Woche und
 * die nächsten Wochen mit Datum und Zykluswoche.
 */
export default function RotationEditor({
  mode, value, onChange, effectiveFrom, plannedPresence = false,
}: RotationEditorProps) {
  const [active, setActive] = useState(0);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const n = value.weeks.length;
  const current = Math.min(active, n - 1);
  const anchor = rotationAnchor(value, effectiveFrom);
  const rotation = rotationFromForm(value, mode, effectiveFrom);
  const sums = rotationWeekSums(rotation);
  const mean = rotationMean(rotation);
  // Review H1: ohne gültiges Datum keine nächsten Wochen (nie ein RangeError).
  const upcoming = anchor && isPlausibleIsoDate(effectiveFrom)
    ? upcomingRotationWeeks(anchor, n, effectiveFrom, UPCOMING_WEEKS)
    : [];
  // Review M4: das Feld zeigt den getippten Wert; der Montag steht als Hinweis.
  const anchorField = value.anchor ?? (isPlausibleIsoDate(effectiveFrom) ? weekMonday(effectiveFrom) : '');
  const weekErrors = rotationWeekErrors(value, mode);
  // Review N3: den Fehler der angezeigten Blockwoche meldet schon der Editor.
  const otherError = weekErrors.findIndex((e, k) => e !== null && (mode !== 'blocks' || k !== current));
  const allEmpty = !rotation.weeks.some((w) => w.hours.some((h) => h > 0));
  const errorText = value.anchor && !anchor
    ? ROTATION_ANCHOR_INVALID
    : otherError >= 0 ? `Woche ${otherError + 1}: ${weekErrors[otherError]}`
      : weekErrors.some((e) => e) ? null : allEmpty ? ROTATION_EMPTY_DETAIL : null;
  const freeBlockWeeks = mode === 'blocks'
    ? value.weeks.flatMap((w, k) => (w.blocks.every((d) => blocksOf(d).length === 0) ? [k] : []))
    : [];
  const avgDays = meanCycleDays(rotation);
  const suggestion = rotationEntitlementSuggestion(rotation);
  const unit = plannedPresence ? 'h geplant' : 'h';

  const setWeek = (k: number, week: RotationFormWeek) =>
    onChange({ ...value, weeks: value.weeks.map((w, i) => (i === k ? week : w)) });
  const focusTab = (k: number) => {
    setActive(k);
    tabRefs.current[k]?.focus();
  };
  const onTabKey = (e: React.KeyboardEvent) => {
    const next = e.key === 'ArrowRight' ? (current + 1) % n
      : e.key === 'ArrowLeft' ? (current - 1 + n) % n
        : e.key === 'Home' ? 0 : e.key === 'End' ? n - 1 : null;
    if (next === null) return;
    e.preventDefault();
    focusTab(next);
  };
  const week = value.weeks[current];
  const panelId = 'wh-rot-panel';

  return (
    <div className="space-y-3" data-testid="rotation-editor">
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label htmlFor="wh-rot-weeks" className="block text-sm font-medium text-gray-700 mb-1">
            Wechsel alle … Wochen
          </label>
          <select
            id="wh-rot-weeks"
            value={n}
            onChange={(e) => onChange(resizeRotation(value, Number(e.target.value)))}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary bg-white"
          >
            {Array.from({ length: ROTATION_MAX_WEEKS - ROTATION_MIN_WEEKS + 1 }, (_, i) => i + ROTATION_MIN_WEEKS).map((k) => (
              <option key={k} value={k}>{k} Wochen</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="wh-rot-anchor" className="block text-sm font-medium text-gray-700 mb-1">
            Woche 1 beginnt am
          </label>
          <input
            id="wh-rot-anchor"
            type="date"
            value={anchorField}
            onChange={(e) => onChange({ ...value, anchor: e.target.value || null })}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
          />
          {anchor && <p className="text-xs text-gray-500 mt-1">{`Gezählt wird ab Mo ${formatDate(anchor)}.`}</p>}
        </div>
      </div>

      <div className="flex flex-wrap items-end justify-between gap-2">
        <div role="tablist" aria-label="Wochen im Wechsel" className="flex flex-wrap gap-1" onKeyDown={onTabKey}>
          {value.weeks.map((_, k) => (
            <button
              key={k}
              ref={(el) => { tabRefs.current[k] = el; }}
              type="button"
              role="tab"
              id={`wh-rot-tab-${k}`}
              aria-selected={k === current}
              aria-controls={panelId}
              tabIndex={k === current ? 0 : -1}
              aria-label={weekErrors[k] ? `Woche ${k + 1} (Fehler)` : undefined}
              onClick={() => setActive(k)}
              className={`px-3 py-1.5 rounded-t-lg border text-sm font-medium focus:outline-hidden focus:ring-2 focus:ring-primary ${
                k === current
                  ? 'bg-primary text-white border-primary'
                  : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-50'
              }`}
            >
              Woche {k + 1}
              {weekErrors[k] && <span aria-hidden="true" className="ml-0.5">*</span>}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={() => onChange({ ...value, weeks: value.weeks.map(() => cloneRotationWeek(value.weeks[0])) })}
          className="inline-flex items-center gap-1 px-3 py-1 text-sm rounded-lg border border-gray-300 bg-white text-gray-800 hover:bg-gray-100"
        >
          <Copy size={14} aria-hidden="true" />
          {ROTATION_COPY_LABEL}
        </button>
      </div>

      <div role="tabpanel" id={panelId} aria-labelledby={`wh-rot-tab-${current}`} className="border border-gray-200 rounded-lg p-3">
        {mode === 'blocks' ? (
          <WorkBlocksEditor
            key={current}
            value={week.blocks}
            onChange={(blocks) => setWeek(current, { ...week, blocks })}
            idPrefix={`wh-rot-${current}-blocks`}
            plannedPresence={plannedPresence}
            allowFreeWeek
          />
        ) : (
          <DayHoursFields
            key={current}
            idPrefix={`wh-rot-${current}`}
            hours={week.hours}
            onChange={(hours) => setWeek(current, { ...week, hours })}
          />
        )}
      </div>

      {errorText && <p role="alert" className="text-sm font-medium text-red-700">{errorText}</p>}
      {freeBlockWeeks.map((k) => (
        <p key={k} className="rounded-lg border border-amber-300 bg-amber-50 p-2 text-sm text-amber-900">
          {rotationFreeBlockWeekHint(k + 1)}
        </p>
      ))}

      <div className="rounded-lg bg-gray-50 border border-gray-200 p-3 text-sm text-gray-800 space-y-2" aria-label="Übersicht des Wechsels" role="group">
        <p>
          <strong>Ø {deHoursExact(mean)} {unit}/Woche</strong> im Wechsel über {n} Wochen
          {' · '}
          {sums.map((s, k) => `Woche ${k + 1}: ${deHoursExact(s)} ${unit}`).join(' · ')}
        </p>
        {upcoming.length > 0 && (
          <div>
            <p className="font-medium text-gray-700">Nächste Wochen</p>
            <ul className="mt-1 grid grid-cols-1 sm:grid-cols-2 gap-x-4" aria-label="Nächste Wochen im Wechsel">
              {upcoming.map((u) => (
                <li key={u.monday}>
                  {`ab Mo ${formatDate(u.monday)}: Woche ${u.week + 1} (${deHoursExact(sums[u.week] ?? 0)} ${unit})`}
                </li>
              ))}
            </ul>
          </div>
        )}
        <p className="text-xs text-gray-600">
          {`Urlaubsvorschlag im Wechsel: ${ROTATION_BASE_VACATION_DAYS} × Ø ${formatDayNumber(avgDays)} Arbeitstage ÷ 5 = `}
          {`${formatDayNumber(suggestion)} Tage — übernehmen unter „Urlaubsanspruch“.`}
        </p>
      </div>
      <p className="text-xs text-gray-600">{ROTATION_SICK_HINT}</p>
    </div>
  );
}
