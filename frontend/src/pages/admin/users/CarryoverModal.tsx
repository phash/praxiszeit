import { useState, useEffect, useId, useRef } from 'react';
import DialogFocusTrap from '../../../components/DialogFocusTrap';
import apiClient from '../../../api/client';
import { Save, Trash2, X } from 'lucide-react';
import ConfirmDialog from '../../../components/ConfirmDialog';
import { useToast } from '../../../contexts/ToastContext';
import { getErrorMessage } from '../../../utils/errorMessage';
import { showResponseWarning } from '../../../utils/arbzgWarnings';
import { formatDayCount, formatDecimalDe, formatFixedDe } from '../../../utils/formatters';
import DecimalInput from '../../../components/DecimalInput';
import VacationSupplementList from './VacationSupplementList';
import VacationStartField from './VacationStartField';
import type { SupplementCurrent } from './VacationSupplementModal';
import type { StatutoryVacationWarning } from '../../../utils/vacationMinimum';

interface YearCarryover {
  id: string;
  user_id: string;
  year: number;
  overtime_hours: number;
  vacation_days: number;
  created_at: string;
  updated_at: string;
  /** R-RF-04: 'manual' = von Hand (löschbar), 'year_closing' = aus dem Jahresabschluss. */
  source?: string | null;
}

/** #627: berechneter Stand zum 31.12. des Vorjahres. Ohne Resturlaub (null) fehlt die
 *  Angabe zum Urlaub vor dem Start: der Wert wäre zu hoch. */
interface CarryoverSuggestion {
  year: number;
  overtime_hours: number | null;
  vacation_days: number | null;
}

interface CarryoverModalProps {
  userId: string;
  userName: string;
  onClose: () => void;
  onSaved: () => void;
  /** R3-F-02: Abschnitt „Ergänzter Urlaub“ — Dialog zum Ändern/Ergänzen öffnen. */
  onEditSupplement?: (current: SupplementCurrent) => void;
  /** R3-F-02: nach dem Entfernen einer Ergänzung (Warnungen laut Server). */
  onSupplementChanged?: (warnings: StatutoryVacationWarning[]) => void;
}

export default function CarryoverModal({
  userId, userName, onClose, onSaved, onEditSupplement, onSupplementChanged,
}: CarryoverModalProps) {
  const titleId = useId();
  const toast = useToast();
  const [carryovers, setCarryovers] = useState<YearCarryover[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [formData, setFormData] = useState({
    year: new Date().getFullYear(),
    overtime_hours: 0,
    vacation_days: 0,
  });

  const [loaded, setLoaded] = useState(false);
  const [suggestion, setSuggestion] = useState<CarryoverSuggestion | null>(null);
  const suggestionSeq = useRef(0);

  useEffect(() => {
    fetchCarryovers();
  }, [userId]);

  // #627: Ohne gespeicherten Übertrag stehen hier 0 Stunden — als Startpunkt des
  // Überstundenkontos fast immer falsch. Der Server rechnet den Stand zum 31.12.
  // des Vorjahres aus; ohne Antwort (laufendes Vorjahr, älterer Server) kein Vorschlag.
  const hasSavedRow = carryovers.some((c) => c.year === formData.year);
  useEffect(() => {
    const mine = ++suggestionSeq.current;
    setSuggestion(null);
    if (!loaded || hasSavedRow) return;
    const { year } = formData;
    apiClient.get(`/admin/users/${userId}/carryovers/${year}/suggestion`)
      .then((res) => {
        if (mine !== suggestionSeq.current || !res.data?.available) return;
        setSuggestion({
          year,
          overtime_hours: res.data.overtime_hours ?? null,
          vacation_days: res.data.vacation_days ?? null,
        });
      })
      .catch(() => { /* nur ein Vorschlag */ });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userId, formData.year, loaded, hasSavedRow]);

  const suggestionParts = suggestion ? [
    suggestion.overtime_hours !== null && `${formatDecimalDe(suggestion.overtime_hours)} Überstunden`,
    suggestion.vacation_days !== null && `${formatDayCount(suggestion.vacation_days)} Resturlaub`,
  ].filter(Boolean) : [];

  const applySuggestion = () => {
    if (!suggestion) return;
    setFormData((f) => ({
      ...f,
      overtime_hours: suggestion.overtime_hours ?? f.overtime_hours,
      vacation_days: suggestion.vacation_days ?? f.vacation_days,
    }));
  };

  const fetchCarryovers = async () => {
    try {
      const res = await apiClient.get(`/admin/users/${userId}/carryovers`);
      setCarryovers(Array.isArray(res.data) ? res.data : []); // #382

      // Pre-fill form with current year's carryover if it exists
      const currentYear = new Date().getFullYear();
      const existing = res.data.find((c: YearCarryover) => c.year === currentYear);
      if (existing) {
        setFormData({
          year: currentYear,
          overtime_hours: existing.overtime_hours,
          vacation_days: existing.vacation_days,
        });
      }
    } catch {
      setCarryovers([]);
    } finally {
      setLoaded(true);
    }
  };

  const handleYearChange = (year: number) => {
    const existing = carryovers.find(c => c.year === year);
    setFormData({
      year,
      overtime_hours: existing?.overtime_hours ?? 0,
      vacation_days: existing?.vacation_days ?? 0,
    });
  };

  const handleSubmit = async () => {
    if (submitting) return;
    setSubmitting(true);
    try {
      const saved = await apiClient.put(
        `/admin/users/${userId}/carryovers/${formData.year}`,
        {
          overtime_hours: formData.overtime_hours,
          vacation_days: formData.vacation_days,
        }
      );
      toast.success(`Übernahme für ${formData.year} gespeichert`);
      showResponseWarning(toast, saved?.data); // R3-B2-01 / abgeschlossenes Jahr
      // Refresh list
      const res = await apiClient.get(`/admin/users/${userId}/carryovers`);
      setCarryovers(Array.isArray(res.data) ? res.data : []); // #382
      onSaved();
    } catch (error: any) {
      toast.error(getErrorMessage(error, 'Fehler beim Speichern'));
    } finally {
      setSubmitting(false);
    }
  };

  // R-RF-04: gespeicherter Übertrag des gewählten Jahres (für „Übertrag löschen“).
  const savedForYear = carryovers.find((c) => c.year === formData.year);

  const handleDelete = async () => {
    if (submitting) return;
    setConfirmDelete(false);
    setSubmitting(true);
    try {
      const res = await apiClient.delete(`/admin/users/${userId}/carryovers/${formData.year}`);
      toast.success(`Übertrag ${formData.year} gelöscht`);
      showResponseWarning(toast, res?.data);
      const list = await apiClient.get(`/admin/users/${userId}/carryovers`);
      setCarryovers(Array.isArray(list.data) ? list.data : []);
      setFormData({ year: formData.year, overtime_hours: 0, vacation_days: 0 });
      onSaved();
    } catch (error: unknown) {
      toast.error(getErrorMessage(error, 'Fehler beim Löschen'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <DialogFocusTrap focusTrapOptions={{ allowOutsideClick: true, onDeactivate: onClose }}>
        <div role="dialog" aria-modal="true" aria-labelledby={titleId} className="bg-white rounded-xl shadow-lg max-w-lg w-full p-6 max-h-[90vh] overflow-y-auto">
          <div className="flex items-center justify-between mb-4">
            <h3 id={titleId} className="text-lg font-semibold text-gray-900">
              Vorjahresübernahme: {userName}
            </h3>
            <button
              onClick={onClose}
              aria-label="Dialog schließen"
              className="text-gray-400 hover:text-gray-600"
            >
              <X size={20} />
            </button>
          </div>

          <p className="text-sm text-gray-600 mb-4">
            Überstunden und Resturlaub aus dem Vorjahr übernehmen. Die Werte werden auf das Stundenkonto bzw. den Jahresurlaub angerechnet.
          </p>

          {/* Year selector */}
          <div className="mb-4">
            <label htmlFor="co-year" className="block text-sm font-medium text-gray-700 mb-1">Jahr</label>
            <select
              id="co-year"
              value={formData.year}
              onChange={(e) => handleYearChange(parseInt(e.target.value))}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
            >
              {Array.from({ length: 5 }, (_, i) => new Date().getFullYear() - 2 + i).map(y => (
                <option key={y} value={y}>{y}</option>
              ))}
            </select>
            <p className="text-xs text-gray-500 mt-1">
              Werte gelten als Übernahme <strong>in</strong> das gewählte Jahr
            </p>
          </div>

          {/* #627: jede Zeile ist ein neuer Startpunkt des Überstundenkontos. */}
          <p className="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
            {`Achtung: Mit dem Speichern beginnt das Überstundenkonto am 01.01.${formData.year} neu mit den hier eingetragenen Stunden. Auch 0 setzt es auf 0. Tragen Sie deshalb immer beide Werte ein.`}
          </p>
          <div aria-live="polite">
            {suggestion && (
              <div className="mb-4 rounded-lg border border-gray-200 bg-gray-50 p-3 text-sm text-gray-700">
                {suggestionParts.length > 0 && (
                  <p>{`Berechneter Stand zum 31.12.${suggestion.year - 1}: ${suggestionParts.join(', ')}.`}</p>
                )}
                {suggestion.vacation_days === null && (
                  <p>
                    {`Resturlaub: Bitte zuerst den Urlaub vor dem Start ${suggestion.year - 1} nachtragen (oben das Jahr ${suggestion.year - 1} wählen, unten „Angabe speichern“). Sonst wäre er zu hoch.`}
                  </p>
                )}
                {suggestionParts.length > 0 && (
                  <button
                    type="button"
                    onClick={applySuggestion}
                    className="mt-2 px-3 py-1.5 border border-gray-300 rounded-lg bg-white font-medium text-gray-700 hover:bg-gray-50"
                  >
                    Berechnete Werte übernehmen
                  </button>
                )}
              </div>
            )}
          </div>

          {/* Overtime hours */}
          <div className="mb-4">
            <label htmlFor="co-overtime" className="block text-sm font-medium text-gray-700 mb-1">Überstunden aus Vorjahr (Stunden)</label>
            <DecimalInput
              id="co-overtime"
              step="0.5"
              value={formData.overtime_hours}
              emptyAs={0}
              onValue={(n) => setFormData({ ...formData, overtime_hours: n ?? 0 })}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
            />
            <p className="text-xs text-gray-500 mt-1">
              Positive Werte = Überstunden-Guthaben, negative = Minusstunden
            </p>
          </div>

          {/* Vacation days */}
          <div className="mb-6">
            <label htmlFor="co-vacation" className="block text-sm font-medium text-gray-700 mb-1">Resturlaub aus Vorjahr (Tage)</label>
            <DecimalInput
              id="co-vacation"
              step="0.5"
              value={formData.vacation_days}
              emptyAs={0}
              onValue={(n) => setFormData({ ...formData, vacation_days: n ?? 0 })}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
            />
            <p className="text-xs text-gray-500 mt-1">
              Wird zum Jahresurlaub {formData.year} addiert
            </p>
          </div>

          <button
            onClick={handleSubmit}
            disabled={submitting}
            className="w-full bg-primary hover:bg-primary-dark text-white px-4 py-3 rounded-lg flex items-center justify-center space-x-2 transition mb-3 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <Save size={18} />
            <span>Speichern</span>
          </button>

          {/* R-RF-04: eine eingetragene 0 ist ein Startpunkt des Überstundenkontos —
              „kein Übertrag" stellt nur das Löschen wieder her. */}
          {savedForYear && savedForYear.source === 'manual' && (
            <button
              type="button"
              onClick={() => setConfirmDelete(true)}
              disabled={submitting}
              className="w-full border border-red-300 text-red-700 hover:bg-red-50 px-4 py-2 rounded-lg flex items-center justify-center space-x-2 transition mb-3 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <Trash2 size={16} aria-hidden="true" />
              <span>Übertrag {formData.year} löschen</span>
            </button>
          )}
          {savedForYear && savedForYear.source === 'year_closing' && (
            <p className="text-xs text-gray-600 mb-3">
              Dieser Übertrag gilt als Übertrag aus dem Jahresabschluss {formData.year - 1}; entfernen lässt er sich
              nur über „Abschluss löschen“ im Admin-Dashboard. Haben Sie ihn vor Version 1.12.3 von Hand eingetragen,
              speichern Sie ihn einmal unverändert – danach erscheint hier „Übertrag {formData.year} löschen“ (nicht für Überträge aus einem Jahresabschluss).
            </p>
          )}

          {/* Existing carryovers table */}
          {carryovers.length > 0 && (
            <div className="mt-4 border-t border-gray-200 pt-4">
              <h4 className="text-sm font-medium text-gray-700 mb-2">Gespeicherte Übernahmen</h4>
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-gray-500 border-b">
                    <th className="py-1 pr-4">Jahr</th>
                    <th className="py-1 pr-4">Überstunden</th>
                    <th className="py-1">Resturlaub</th>
                  </tr>
                </thead>
                <tbody>
                  {carryovers.map(c => (
                    <tr
                      key={c.id}
                      className={`border-b border-gray-100 cursor-pointer hover:bg-gray-50 ${c.year === formData.year ? 'bg-blue-50' : ''}`}
                      onClick={() => handleYearChange(c.year)}
                    >
                      <td className="py-1.5 pr-4 font-medium">{c.year}</td>
                      <td className={`py-1.5 pr-4 ${c.overtime_hours >= 0 ? 'text-green-700' : 'text-red-600'}`}>
                        {c.overtime_hours >= 0 ? '+' : ''}{formatFixedDe(c.overtime_hours, 1)}h
                      </td>
                      <td className="py-1.5">{formatFixedDe(c.vacation_days, 1)} Tage</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {loaded && <VacationStartField userId={userId} year={formData.year} onSaved={onSaved} />}

          {onEditSupplement && (
            <VacationSupplementList
              userId={userId}
              onEdit={onEditSupplement}
              onChanged={(ws) => onSupplementChanged?.(ws)}
            />
          )}

          <button
            onClick={onClose}
            className="w-full bg-gray-100 hover:bg-gray-200 text-gray-700 px-4 py-2 rounded-lg transition mt-3"
          >
            Schließen
          </button>
        </div>
      </DialogFocusTrap>
      <ConfirmDialog
        isOpen={confirmDelete}
        title={`Übertrag ${formData.year} löschen?`}
        message={`Danach gilt ${formData.year} wie ohne Übertrag: Die übertragenen Urlaubstage fallen weg, und das Überstundenkonto beginnt nicht mehr am 01.01.${formData.year} mit diesem Wert. (Eine eingetragene 0 ist dagegen ein Startpunkt des Kontos.) Sind Betriebsferien als Überstundenabbau eingestellt, werden sie neu aufgeteilt.`}
        confirmLabel="Löschen"
        cancelLabel="Abbrechen"
        variant="danger"
        onConfirm={handleDelete}
        onCancel={() => setConfirmDelete(false)}
      />
    </div>
  );
}
