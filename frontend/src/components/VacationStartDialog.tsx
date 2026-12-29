import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { flushSync } from 'react-dom';
import { Save, X } from 'lucide-react';
import apiClient from '../api/client';
import { useToast } from '../contexts/ToastContext';
import { useMediaQuery } from '../hooks/useMediaQuery';
import { showResponseWarning } from '../utils/arbzgWarnings';
import { getErrorMessage } from '../utils/errorMessage';
import { formatDayCount, formatIsoDateDe, pluralDe } from '../utils/formatters';
import {
  DAYS_INPUT_HINT, closedYearText, formatDaysInput, parseDaysInput, restAfter,
  type VacationStartData, type VacationStartRow,
} from '../utils/vacationStart';
import ConfirmDialog from './ConfirmDialog';
import DialogFocusTrap from './DialogFocusTrap';

interface Props {
  year: number;
  onClose: () => void;
  onSaved: () => void;
}

const nameOf = (r: VacationStartRow) => `${r.first_name} ${r.last_name}`;

/**
 * „Urlaub vor dem Start {Jahr}“: eine Liste für alle Personen, ein Speichern.
 * Leeres Feld = noch offen, 0 = geprüft und nichts genommen. Gespeichert werden
 * nur geänderte Personen, alles oder nichts (Server).
 */
export default function VacationStartDialog({ year, onClose, onSaved }: Props) {
  const toast = useToast();
  const isTable = useMediaQuery('(min-width: 640px)', true);
  const [data, setData] = useState<VacationStartData | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [texts, setTexts] = useState<Record<string, string>>({});
  const [showOthers, setShowOthers] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [confirmDiscard, setConfirmDiscard] = useState(false);
  const busy = useRef(false);
  const alive = useRef(true);
  const inputs = useRef<Record<string, HTMLInputElement | null>>({});
  const fillButton = useRef<HTMLButtonElement>(null);
  const saveButton = useRef<HTMLButtonElement>(null);

  const load = useCallback(async () => {
    setLoadFailed(false);
    try {
      const res = await apiClient.get(`/admin/vacation-start/${year}`);
      if (!alive.current) return;
      if (!Array.isArray(res?.data?.rows)) throw new Error('unerwartete Antwort');
      setData(res.data);
    } catch {
      if (alive.current) setLoadFailed(true);
    }
  }, [year]);

  useEffect(() => {
    alive.current = true;
    void load();
    return () => { alive.current = false; };
  }, [load]);

  const rows = data?.rows ?? [];
  const asked = rows.filter((r) => r.needs_check);
  const others = rows.filter((r) => !r.needs_check);
  const othersVisible = showOthers || asked.length === 0;
  const visible = othersVisible ? [...asked, ...others] : asked;

  const textOf = (r: VacationStartRow) => texts[r.user_id] ?? formatDaysInput(r.taken_before_days);
  const valueOf = (r: VacationStartRow) => parseDaysInput(textOf(r));
  const changed = rows.filter((r) => valueOf(r) !== r.taken_before_days);
  const stillOpen = asked.filter((r) => valueOf(r) === null);
  const dirty = changed.length > 0;

  // Nach dem Laden gleich ins erste Feld — am Handy nicht, dort schöbe sich die
  // Tastatur vor die Erklärung.
  const loaded = data !== null;
  useEffect(() => {
    if (loaded && isTable && visible.length > 0) inputs.current[visible[0].user_id]?.focus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loaded]);

  const requestClose = () => {
    if (busy.current) return;
    if (dirty) setConfirmDiscard(true);
    else onClose();
  };
  // focus-trap liest seine Optionen nur beim Einhängen — Escape sieht sonst nie Eingaben.
  const dirtyRef = useRef(false);
  dirtyRef.current = dirty;
  const escapeCloses = () => {
    if (busy.current) return false;
    if (dirtyRef.current) setConfirmDiscard(true);
    return !dirtyRef.current;
  };

  const fillRest = () => {
    // Sofort zeichnen: dieser Knopf verschwindet, und „Speichern“ nimmt den Fokus erst freigeschaltet an.
    flushSync(() => {
      setTexts((prev) => ({ ...prev, ...Object.fromEntries(stillOpen.map((r) => [r.user_id, '0'])) }));
    });
    saveButton.current?.focus();
  };

  const nextField = (e: KeyboardEvent<HTMLInputElement>, index: number) => {
    if (e.key !== 'Enter') return;
    e.preventDefault();
    if (e.repeat) return;
    const next = visible[index + 1];
    if (next) inputs.current[next.user_id]?.focus();
    else (fillButton.current ?? saveButton.current)?.focus();
  };

  const submit = async () => {
    if (busy.current) return;
    const invalid = changed.find((r) => valueOf(r) === undefined);
    if (invalid) {
      inputs.current[invalid.user_id]?.focus();
      return;
    }
    busy.current = true;
    setSubmitting(true);
    setError(null);
    try {
      const res = await apiClient.put(`/admin/vacation-start/${year}`, {
        items: changed.map((r) => ({ user_id: r.user_id, taken_before_days: valueOf(r) })),
      });
      const open = Number(res?.data?.open_count ?? 0);
      toast.success(
        `Urlaub vor dem Start ${year} gespeichert${open > 0 ? `. Noch offen: ${pluralDe(open, 'Person', 'Personen')}.` : ''}`,
      );
      showResponseWarning(toast, res?.data);
      onSaved();
      onClose();
    } catch (e: unknown) {
      setError(getErrorMessage(e, 'Der Urlaub konnte nicht gespeichert werden'));
    } finally {
      busy.current = false;
      setSubmitting(false);
    }
  };

  const daysField = (r: VacationStartRow, index: number) => {
    const invalid = valueOf(r) === undefined;
    return (
      <>
        <input
          ref={(el) => { inputs.current[r.user_id] = el; }}
          type="text"
          inputMode="decimal"
          autoComplete="off"
          enterKeyHint="next"
          aria-label={`Vor dem Start genommen (Tage): ${nameOf(r)}`}
          aria-invalid={invalid}
          aria-describedby={`vacation-start-rest-${r.user_id}${invalid ? ` vacation-start-error-${r.user_id}` : ''}`}
          value={textOf(r)}
          disabled={submitting}
          onChange={(e) => setTexts((prev) => ({ ...prev, [r.user_id]: e.target.value }))}
          onKeyDown={(e) => nextField(e, index)}
          className={`w-24 rounded-lg border px-3 py-2 text-right focus:ring-2 focus:ring-primary ${
            invalid ? 'border-red-600' : 'border-gray-300'
          }`}
        />
        {invalid && (
          <p id={`vacation-start-error-${r.user_id}`} className="mt-1 text-xs text-red-700">{DAYS_INPUT_HINT}</p>
        )}
      </>
    );
  };

  const restCell = (r: VacationStartRow) => {
    const value = valueOf(r);
    const rest = value === undefined ? null : restAfter(r, value);
    return (
      <span
        id={`vacation-start-rest-${r.user_id}`}
        data-testid={`vacation-start-rest-${r.user_id}`}
        className={rest !== null && rest < 0 ? 'font-medium text-red-700' : 'font-medium text-gray-900'}
      >
        {rest === null ? '–' : `${rest < 0 ? '−' : ''}${formatDayCount(Math.abs(rest))}`}
        {rest !== null && rest < 0 && <span className="block text-xs font-normal">mehr als vorhanden</span>}
      </span>
    );
  };

  const person = (r: VacationStartRow) => (
    <>
      <span className="font-medium text-gray-900">{nameOf(r)}</span>
      {r.created_on && (
        <span className="block text-xs text-gray-500">angelegt am {formatIsoDateDe(r.created_on)}</span>
      )}
    </>
  );

  const entitlement = (r: VacationStartRow) => (
    <>
      {formatDayCount(r.entitlement_days)}
      {!!r.carryover_days && (
        <span className="block text-xs text-gray-500">
          {r.carryover_days > 0 ? '+' : '−'} {formatDayCount(Math.abs(r.carryover_days))} Übertrag
        </span>
      )}
    </>
  );

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-4">
      <div
        className="absolute inset-0 bg-black/50"
        onClick={(e) => { if (e.detail <= 1) requestClose(); }}
        aria-hidden="true"
      />
      <DialogFocusTrap
        focusTrapOptions={{ escapeDeactivates: escapeCloses, onDeactivate: onClose, allowOutsideClick: true }}
      >
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="vacation-start-dialog-title"
          className="relative flex max-h-[90vh] w-full max-w-3xl flex-col rounded-xl bg-white shadow-2xl"
        >
          <div className="flex items-start justify-between gap-3 px-4 pt-4 sm:px-6 sm:pt-6">
            <h3 id="vacation-start-dialog-title" className="text-lg font-semibold text-gray-900">
              Urlaub vor dem Start {year}
            </h3>
            <button
              type="button"
              onClick={requestClose}
              aria-label="Dialog schließen"
              className="inline-flex min-h-6 min-w-6 items-center justify-center text-gray-500 hover:text-gray-700"
            >
              <X size={20} aria-hidden="true" />
            </button>
          </div>

          <div className="flex-1 overflow-y-auto px-4 py-3 text-sm sm:px-6">
            <p className="text-gray-700">
              Wie viele Urlaubstage hat jede Person {year} genommen, die nicht in PraxisZeit stehen? Dort schon
              gebuchte Tage bitte nicht noch einmal zählen. Ein leeres Feld bleibt offen.
            </p>
            {data?.closed && (
              <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-amber-900">
                {closedYearText(year)}
              </p>
            )}

            {!data && !loadFailed && <p className="mt-4 text-gray-500">Lädt …</p>}
            {loadFailed && (
              <div role="alert" className="mt-4 text-red-700">
                Die Personen konnten nicht geladen werden.{' '}
                <button type="button" onClick={() => { void load(); }} className="underline">Erneut laden</button>
              </div>
            )}
            {data && rows.length === 0 && <p className="mt-4 text-gray-500">Keine Personen in {year}.</p>}

            {visible.length > 0 && (isTable ? (
              <table className="mt-4 w-full">
                <thead>
                  <tr className="border-b border-gray-200 text-left align-bottom text-gray-600">
                    <th scope="col" className="py-2 pr-3 font-medium">Person</th>
                    <th scope="col" className="py-2 pr-3 font-medium">Anspruch</th>
                    <th scope="col" className="py-2 pr-3 font-medium">In PraxisZeit gebucht</th>
                    <th scope="col" className="py-2 pr-3 font-medium">Vor dem Start genommen (Tage)</th>
                    <th scope="col" className="py-2 font-medium">Rest danach</th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map((r, i) => (
                    <tr key={r.user_id} className="border-b border-gray-100 align-top">
                      <td className="py-2 pr-3">{person(r)}</td>
                      <td className="py-2 pr-3">{entitlement(r)}</td>
                      <td className="py-2 pr-3">{formatDayCount(r.booked_days)}</td>
                      <td className="py-2 pr-3">{daysField(r, i)}</td>
                      <td className="py-2">{restCell(r)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <ul className="mt-4 space-y-3">
                {visible.map((r, i) => (
                  <li key={r.user_id} className="rounded-lg border border-gray-200 p-3">
                    <p>{person(r)}</p>
                    <div className="mt-1 flex flex-wrap gap-x-4 text-gray-600">
                      <p>Anspruch: {entitlement(r)}</p>
                      <p>Gebucht: {formatDayCount(r.booked_days)}</p>
                    </div>
                    <div className="mt-2 flex items-center justify-between gap-3">
                      <span aria-hidden="true" className="text-gray-700">Vor dem Start genommen (Tage)</span>
                      <div className="shrink-0">{daysField(r, i)}</div>
                    </div>
                    <p className="mt-2 text-gray-600">Rest danach: {restCell(r)}</p>
                  </li>
                ))}
              </ul>
            ))}

            {!othersVisible && others.length > 0 && (
              <button
                type="button"
                onClick={() => setShowOthers(true)}
                className="mt-3 min-h-6 text-primary underline"
              >
                {pluralDe(others.length, 'weitere Person', 'weitere Personen')} anzeigen
              </button>
            )}
          </div>

          <div className="border-t border-gray-200 px-4 py-3 sm:px-6 sm:py-4">
            {error && <p role="alert" className="mb-3 text-sm text-red-700">{error}</p>}
            <div className="flex flex-wrap items-center gap-3">
              {stillOpen.length > 0 && (
                <button
                  ref={fillButton}
                  type="button"
                  onClick={fillRest}
                  disabled={submitting}
                  className="rounded-lg border border-gray-300 bg-white px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50"
                >
                  Übrige: nichts genommen (0)
                </button>
              )}
              <div className="ml-auto flex gap-3">
                <button
                  type="button"
                  onClick={requestClose}
                  disabled={submitting}
                  className="rounded-lg border border-gray-300 bg-white px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50"
                >
                  Abbrechen
                </button>
                <button
                  ref={saveButton}
                  type="button"
                  onClick={submit}
                  disabled={!dirty || submitting}
                  className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white hover:bg-primary-dark disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <Save size={18} aria-hidden="true" />
                  Speichern
                </button>
              </div>
            </div>
          </div>
        </div>
      </DialogFocusTrap>
      <ConfirmDialog
        isOpen={confirmDiscard}
        title="Eingaben verwerfen?"
        message="Die eingetragenen Urlaubstage sind noch nicht gespeichert."
        confirmLabel="Verwerfen"
        cancelLabel="Weiter bearbeiten"
        variant="warning"
        onConfirm={onClose}
        onCancel={() => setConfirmDiscard(false)}
      />
    </div>
  );
}
