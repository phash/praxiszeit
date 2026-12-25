import { useId, useState } from 'react';
import { Save, X } from 'lucide-react';
import DialogFocusTrap from '../../../components/DialogFocusTrap';
import DecimalInput from '../../../components/DecimalInput';
import apiClient from '../../../api/client';
import { useToast } from '../../../contexts/ToastContext';
import { getErrorMessage } from '../../../utils/errorMessage';
import { formatFixedDe } from '../../../utils/formatters';
import type { StatutoryVacationWarning } from '../../../utils/vacationMinimum';

interface Props {
  userId: string;
  userName: string;
  warning: StatutoryVacationWarning;
  onClose: () => void;
  onSaved: () => void;
}

/**
 * R2-D-01 „Urlaub ergänzen“: die fehlenden Tage als änderbarer Vorschlag.
 * Gespeichert wird erst nach Bestätigung (PUT setzt den GESAMTWERT der Ergänzung
 * des Jahres = bisher ergänzt + Eingabe); der Server schreibt die Protokollzeile.
 */
export default function VacationSupplementModal({ userId, userName, warning, onClose, onSaved }: Props) {
  const titleId = useId();
  const toast = useToast();
  const [days, setDays] = useState<number | null>(warning.missing_days);
  const [note, setNote] = useState('Ergänzung auf den gesetzlichen Mindesturlaub');
  const [submitting, setSubmitting] = useState(false);
  const valid = days !== null && days > 0 && days <= 100;

  const handleSubmit = async () => {
    if (submitting || !valid) return;
    setSubmitting(true);
    try {
      const total = Math.round((warning.supplement_days + (days ?? 0)) * 100) / 100;
      const res = await apiClient.put(`/admin/users/${userId}/vacation-supplements/${warning.year}`, {
        days: total,
        note: note.trim() || null,
      });
      toast.success(`Urlaub ${warning.year} um ${formatFixedDe(days ?? 0, 1)} Tage ergänzt`);
      const rest = (res.data?.warnings as StatutoryVacationWarning[] | undefined)?.find(
        (w) => w.year === warning.year,
      );
      if (rest) toast.warning(rest.text);
      onSaved();
      onClose();
    } catch (error: unknown) {
      toast.error(getErrorMessage(error, 'Urlaub konnte nicht ergänzt werden'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <DialogFocusTrap focusTrapOptions={{ allowOutsideClick: true, onDeactivate: onClose, initialFocus: false }}>
        <div role="dialog" aria-modal="true" aria-labelledby={titleId}
          className="bg-white rounded-xl shadow-lg max-w-lg w-full p-6 max-h-[90vh] overflow-y-auto">
          <div className="flex items-center justify-between mb-4">
            <h3 id={titleId} className="text-lg font-semibold text-gray-900">
              Urlaub ergänzen {warning.year}: {userName}
            </h3>
            <button onClick={onClose} aria-label="Dialog schließen" className="text-gray-400 hover:text-gray-600">
              <X size={20} />
            </button>
          </div>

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

          <div className="mb-4">
            <label htmlFor="vs-days" className="block text-sm font-medium text-gray-700 mb-1">
              Zusätzliche Urlaubstage für {warning.year}
            </label>
            <DecimalInput
              id="vs-days"
              step="0.1"
              min="0"
              value={days}
              onValue={setDays}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
            />
            <p className="text-xs text-gray-500 mt-1">
              Vorschlag: die fehlenden Tage. Sie gelten nur für {warning.year}, werden nicht anteilig gekürzt und
              zählen wie Jahresurlaub (Resturlaub, Planung, Berichte, Jahresabschluss).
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
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
            />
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
              <span>Urlaub ergänzen</span>
            </button>
          </div>
        </div>
      </DialogFocusTrap>
    </div>
  );
}
