import { useId, useState } from 'react';
import { Save, X } from 'lucide-react';
import DialogFocusTrap from '../../../components/DialogFocusTrap';
import DecimalInput from '../../../components/DecimalInput';
import apiClient from '../../../api/client';
import { useToast } from '../../../contexts/ToastContext';
import { getErrorMessage } from '../../../utils/errorMessage';
import { formatFixedDe } from '../../../utils/formatters';
import { showResponseWarning } from '../../../utils/arbzgWarnings';
import { isTenthStep, SUPPLEMENT_STEP_HINT, vacationMinimumToastText } from '../../../utils/vacationMinimum';
import type { StatutoryVacationWarning } from '../../../utils/vacationMinimum';

/** R3-F-02: bestehende Ergänzung eines Jahres (Bearbeiten = Gesamtwert). */
export interface SupplementCurrent {
  year: number;
  days: number;
  note: string | null;
}

interface Props {
  userId: string;
  userName: string;
  /** Aufruf aus dem Warnkasten: Vorschlag = fehlende Tage, gespeichert wird bisher + Eingabe. */
  warning?: StatutoryVacationWarning;
  /** Aufruf aus der Liste „Ergänzter Urlaub“: Eingabe = neuer Gesamtwert des Jahres. */
  current?: SupplementCurrent;
  onClose: () => void;
  /** Warnungen der Person NACH dem Speichern (Server), damit die Liste sofort stimmt. */
  onSaved: (warnings: StatutoryVacationWarning[]) => void;
}

/**
 * R2-D-01 „Urlaub ergänzen“: die fehlenden Tage als änderbarer Vorschlag.
 * Gespeichert wird erst nach Bestätigung (PUT setzt den GESAMTWERT der Ergänzung
 * des Jahres = bisher ergänzt + Eingabe); der Server schreibt die Protokollzeile.
 * R3-F-02: mit ``current`` ändert der Dialog den Gesamtwert einer bestehenden
 * Ergänzung (Entfernen in der Liste). Nur Schritte von 0,1 Tagen (Server: 422).
 */
export default function VacationSupplementModal({ userId, userName, warning, current, onClose, onSaved }: Props) {
  const titleId = useId();
  const hintId = useId();
  const toast = useToast();
  const editing = current !== undefined;
  const isNew = !editing || current.days === 0;
  const year = current?.year ?? warning?.year ?? new Date().getFullYear();
  // R4-F-03: ein neues Jahr (``current.days === 0``) startet leer — sonst meldet das
  // Feld schon vor der ersten Eingabe „nur in Schritten von 0,1 Tagen …“.
  const [days, setDays] = useState<number | null>(
    editing ? (current.days > 0 ? current.days : null) : (warning?.missing_days ?? null),
  );
  const [note, setNote] = useState(
    editing ? (current.note ?? '') : 'Ergänzung auf den gesetzlichen Mindesturlaub',
  );
  const [submitting, setSubmitting] = useState(false);
  const inRange = days !== null && days > 0 && days <= 100;
  const stepOk = days === null || isTenthStep(days);
  const valid = inRange && stepOk;
  const showError = days !== null && !valid;

  const handleSubmit = async () => {
    if (submitting || !valid) return;
    setSubmitting(true);
    try {
      const total = editing
        ? Math.round((days ?? 0) * 10) / 10
        : Math.round(((warning?.supplement_days ?? 0) + (days ?? 0)) * 10) / 10;
      const res = await apiClient.put(`/admin/users/${userId}/vacation-supplements/${year}`, {
        days: total,
        note: note.trim() || null,
      });
      toast.success(editing
        ? `Ergänzter Urlaub ${year}: ${formatFixedDe(total, 1)} Tage gespeichert`
        : `Urlaub ${year} um ${formatFixedDe(days ?? 0, 1)} Tage ergänzt`);
      const after = (res?.data?.warnings as StatutoryVacationWarning[] | undefined) ?? [];
      const rest = after.find((w) => w.year === year);
      if (rest) toast.warning(vacationMinimumToastText(rest)); // R4-C-05: kurzer Hinweis wie nach dem Anlegen
      showResponseWarning(toast, res?.data); // R3-B2-01: Betriebsferien neu aufgeteilt
      onSaved(after);
      onClose();
    } catch (error: unknown) {
      toast.error(getErrorMessage(error, 'Urlaub konnte nicht ergänzt werden'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <DialogFocusTrap focusTrapOptions={{ allowOutsideClick: true, onDeactivate: onClose }}>
        <div role="dialog" aria-modal="true" aria-labelledby={titleId}
          className="bg-white rounded-xl shadow-lg max-w-lg w-full p-6 max-h-[90vh] overflow-y-auto">
          <div className="flex items-center justify-between mb-4">
            <h3 id={titleId} className="text-lg font-semibold text-gray-900">
              {isNew ? 'Urlaub ergänzen' : 'Ergänzten Urlaub ändern'} {year}: {userName}
            </h3>
            <button onClick={onClose} aria-label="Dialog schließen" className="text-gray-400 hover:text-gray-600">
              <X size={20} />
            </button>
          </div>

          {warning && !editing && (
            <>
              <p className="text-sm text-amber-900 bg-amber-50 border border-amber-200 rounded-lg p-3 mb-4">
                {warning.text}
              </p>

              <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm mb-4">
                <dt className="text-gray-500">Eingetragen {warning.year}</dt>
                <dd className="font-medium">{formatFixedDe(warning.entered_days, 1)} Tage</dd>
                <dt className="text-gray-500">Gesetzlicher Mindesturlaub</dt>
                <dd className="font-medium">{formatFixedDe(warning.statutory_days, 1)} Tage</dd>
                {warning.supplement_days > 0 && (
                  <>
                    <dt className="text-gray-500">Bisher ergänzt</dt>
                    <dd className="font-medium">{formatFixedDe(warning.supplement_days, 1)} Tage</dd>
                  </>
                )}
              </dl>
            </>
          )}

          <div className="mb-4">
            <label htmlFor="vs-days" className="block text-sm font-medium text-gray-700 mb-1">
              {editing ? `Ergänzter Urlaub ${year} insgesamt (Tage)` : `Zusätzliche Urlaubstage für ${year}`}
            </label>
            <DecimalInput
              id="vs-days"
              step="0.1"
              min="0"
              value={days}
              onValue={setDays}
              aria-invalid={showError || undefined}
              aria-describedby={hintId}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
            />
            {showError && (
              <p className="text-xs text-red-700 mt-1" role="alert">{SUPPLEMENT_STEP_HINT}</p>
            )}
            <p id={hintId} className="text-xs text-gray-500 mt-1">
              {editing
                ? `Neuer Gesamtwert für ${year} (0,1 bis 100 Tage). Zum Entfernen „Entfernen“ in der Liste wählen.`
                : 'Vorschlag: die fehlenden Tage.'}{' '}
              Die Tage gelten nur für {year}, werden nicht anteilig gekürzt und zählen wie Jahresurlaub
              (Resturlaub, Planung, Berichte, Jahresabschluss).
            </p>
          </div>

          <div className="mb-6">
            <label htmlFor="vs-note" className="block text-sm font-medium text-gray-700 mb-1">Notiz (Protokoll)</label>
            <input
              id="vs-note"
              type="text"
              maxLength={400}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              aria-describedby={`${hintId}-note`}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
            />
            <p id={`${hintId}-note`} className="text-xs text-gray-500 mt-1">
              Die Notiz steht im Änderungsprotokoll. Bitte keine Gesundheitsangaben eintragen.
            </p>
          </div>

          <div className="flex gap-3">
            <button
              onClick={onClose}
              className="flex-1 px-4 py-3 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50 transition"
            >
              Abbrechen
            </button>
            <button
              onClick={handleSubmit}
              disabled={submitting || !valid}
              className="flex-1 bg-primary hover:bg-primary-dark text-white px-4 py-3 rounded-lg flex items-center justify-center gap-2 transition disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <Save size={18} />
              <span>{isNew ? 'Urlaub ergänzen' : 'Speichern'}</span>
            </button>
          </div>
        </div>
      </DialogFocusTrap>
    </div>
  );
}
