import { useEffect, useId, useRef, type ReactNode } from 'react';
import {
  MAX_HOURS_REASON_HINT, MAX_HOURS_REASON_LABEL, MAX_HOURS_REASON_MAX_LENGTH,
} from '../utils/maxHoursReason';

interface MaxHoursReasonFieldProps {
  value: string;
  onChange: (value: string) => void;
  error?: string | null;
  /** Bei jedem neuen Fehler hochzählen: das Feld bekommt dann den Fokus. */
  focusKey?: number;
  optional?: boolean;
  /** Zusatz unter dem Feld, z. B. dass aus dem Eintrag ein Antrag wird. */
  children?: ReactNode;
}

/** Begründung für mehr als 10 Stunden am Tag (§ 3/§ 14 ArbZG) — ein Feld für alle Eingabewege. */
export default function MaxHoursReasonField({
  value, onChange, error, focusKey = 0, optional = false, children,
}: MaxHoursReasonFieldProps) {
  const id = useId();
  const ref = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    if (!focusKey) return;
    // Nach der Fokus-Rückgabe eines gerade geschlossenen Dialogs (Prüfschritt des Antrags).
    const timer = setTimeout(() => ref.current?.focus(), 0);
    return () => clearTimeout(timer);
  }, [focusKey]);

  return (
    <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg text-left whitespace-normal">
      <label htmlFor={id} className="block text-sm font-medium text-amber-900 mb-1">
        {MAX_HOURS_REASON_LABEL}{optional && ' – freiwillig'}
      </label>
      <textarea
        id={id}
        ref={ref}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        rows={2}
        maxLength={MAX_HOURS_REASON_MAX_LENGTH}
        aria-invalid={!!error}
        aria-describedby={`${error ? `${id}-error ` : ''}${id}-hint`}
        className={`w-full px-3 py-2 text-sm text-gray-900 border rounded-lg bg-white focus:ring-2 focus:ring-amber-500 ${
          error ? 'border-red-500' : 'border-amber-300'
        }`}
      />
      {error && <p id={`${id}-error`} role="alert" className="text-sm text-red-700 mt-1">{error}</p>}
      <div id={`${id}-hint`} className="text-xs text-amber-800 mt-1 space-y-1">
        {children}
        <p>{MAX_HOURS_REASON_HINT}</p>
      </div>
    </div>
  );
}
