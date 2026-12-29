import { useEffect, useId, useState } from 'react';
import apiClient from '../../../api/client';
import { useToast } from '../../../contexts/ToastContext';
import { showResponseWarning } from '../../../utils/arbzgWarnings';
import { getErrorMessage } from '../../../utils/errorMessage';
import {
  DAYS_INPUT_HINT, formatDaysInput, parseDaysInput, type VacationStartRow,
} from '../../../utils/vacationStart';

interface Props {
  userId: string;
  year: number;
  onSaved: () => void;
}

/**
 * Angabe „Vor dem Start genommen“ einer Person in der Vorjahresübernahme. Eigener
 * Knopf: „Speichern“ des Dialogs legt eine Übertragszeile an, und die ist ein
 * neuer Startpunkt des Überstundenkontos.
 */
export default function VacationStartField({ userId, year, onSaved }: Props) {
  const id = useId();
  const toast = useToast();
  const [row, setRow] = useState<VacationStartRow | null>(null);
  const [text, setText] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const apply = (data: unknown) => {
    const rows = (data as { rows?: unknown } | undefined)?.rows;
    const mine = Array.isArray(rows)
      ? (rows as VacationStartRow[]).find((r) => r.user_id === userId) ?? null
      : null;
    setRow(mine);
    setText(formatDaysInput(mine?.taken_before_days));
  };

  useEffect(() => {
    let current = true;
    setRow(null);
    if (year > new Date().getFullYear()) return;
    void (async () => {
      try {
        const res = await apiClient.get(`/admin/vacation-start/${year}`);
        if (current) apply(res?.data);
      } catch {
        if (current) setRow(null);
      }
    })();
    return () => { current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userId, year]);

  if (!row) return null;

  const value = parseDaysInput(text);

  const save = async () => {
    if (submitting || value === undefined) return;
    setSubmitting(true);
    try {
      const res = await apiClient.put(`/admin/vacation-start/${year}`, {
        items: [{ user_id: userId, taken_before_days: value }],
      });
      apply(res?.data);
      toast.success(value === null ? `Angabe für ${year} entfernt` : `Urlaub vor dem Start ${year} gespeichert`);
      showResponseWarning(toast, res?.data);
      onSaved();
    } catch (error: unknown) {
      toast.error(getErrorMessage(error, 'Der Urlaub vor dem Start konnte nicht gespeichert werden'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mt-4 border-t border-gray-200 pt-4">
      <label htmlFor={id} className="mb-1 block text-sm font-medium text-gray-700">
        Vor dem Start {year} genommen (Tage)
      </label>
      <div className="flex flex-wrap items-center gap-3">
        <input
          id={id}
          type="text"
          inputMode="decimal"
          autoComplete="off"
          value={text}
          aria-invalid={value === undefined}
          aria-describedby={`${id}-hint`}
          onChange={(e) => setText(e.target.value)}
          className={`w-24 rounded-lg border px-3 py-2 text-right focus:ring-2 focus:ring-primary ${
            value === undefined ? 'border-red-600' : 'border-gray-300'
          }`}
        />
        <button
          type="button"
          onClick={save}
          disabled={submitting || value === undefined || value === row.taken_before_days}
          className="rounded-lg border border-gray-300 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Angabe speichern
        </button>
      </div>
      <p id={`${id}-hint`} className={`mt-1 text-xs ${value === undefined ? 'text-red-700' : 'text-gray-500'}`}>
        {value === undefined
          ? DAYS_INPUT_HINT
          : `Urlaub, der ${year} genommen wurde und nicht in PraxisZeit steht. Er senkt den Resturlaub ${year}. Leer = noch nicht geprüft, 0 = nichts genommen.`}
      </p>
    </div>
  );
}
