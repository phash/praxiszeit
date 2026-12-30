import { useState } from 'react';
import DialogFocusTrap from './DialogFocusTrap';
import MaxHoursReasonField from './MaxHoursReasonField';
import { maxHoursReasonError } from '../utils/maxHoursReason';

interface MaxHoursReasonDialogProps {
  /** Meldung des Servers mit der Tagessumme. */
  message: string;
  confirmLabel: string;
  /** Fokus nach dem Schließen: der auslösende Knopf war während des Aufrufs gesperrt. */
  returnFocus: HTMLElement | null;
  onSubmit: (reason: string) => void;
  onCancel: () => void;
}

/** Rückfrage der Verwaltung, wenn der Server eine Begründung für mehr als 10 Stunden verlangt. */
export default function MaxHoursReasonDialog({
  message, confirmLabel, returnFocus, onSubmit, onCancel,
}: MaxHoursReasonDialogProps) {
  const [reason, setReason] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [focusKey, setFocusKey] = useState(0);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const invalid = maxHoursReasonError(reason);
    setError(invalid);
    if (invalid) setFocusKey((k) => k + 1);
    else onSubmit(reason.trim());
  };

  return (
    <div className="fixed inset-0 z-10000 flex items-center justify-center p-4 bg-black/50">
      <DialogFocusTrap
        focusTrapOptions={{
          escapeDeactivates: true,
          onDeactivate: onCancel,
          allowOutsideClick: true,
          setReturnFocus: (previous) => (returnFocus?.isConnected ? returnFocus : previous),
        }}
      >
        <form
          role="dialog"
          aria-modal="true"
          aria-labelledby="max-hours-title"
          aria-describedby="max-hours-message"
          onSubmit={submit}
          className="bg-white rounded-xl shadow-2xl max-w-lg w-full max-h-[90vh] overflow-y-auto p-6 space-y-4"
        >
          <h2 id="max-hours-title" className="text-lg font-semibold text-gray-900">Mehr als 10 Stunden am Tag</h2>
          <p id="max-hours-message" className="text-sm text-gray-700">{message}</p>
          <MaxHoursReasonField value={reason} onChange={setReason} error={error} focusKey={focusKey} />
          <div className="flex flex-wrap justify-end gap-3">
            <button
              type="button"
              onClick={onCancel}
              className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
            >
              Abbrechen
            </button>
            <button
              type="submit"
              className="px-4 py-2 text-sm font-medium text-white bg-primary hover:bg-primary-dark rounded-lg"
            >
              {confirmLabel}
            </button>
          </div>
        </form>
      </DialogFocusTrap>
    </div>
  );
}
