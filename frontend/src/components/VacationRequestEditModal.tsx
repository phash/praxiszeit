import { useState, useEffect, useRef } from 'react';
import DialogFocusTrap from './DialogFocusTrap';
import apiClient from '../api/client';
import { useToast } from '../contexts/ToastContext';
import { getErrorMessage } from '../utils/errorMessage';
import { parseHours } from '../utils/formatters';
import { maxSpanEnd } from '../utils/absenceRules';
import { ABSENCE_TYPE_LABELS, absenceTypeLabel, type AbsenceType } from '../constants/absenceTypes';
import { previewVacationRequest } from '../api/requestPreview';
import { useFormFocus, useRequestImpact } from '../hooks/useRequestImpact';
import { spanText } from '../utils/requestImpactTexts';
import RequestImpactStep from './RequestImpactStep';

const EDITABLE_ABSENCE_TYPES: ReadonlyArray<Exclude<AbsenceType, 'sick'>> = [
  'vacation', 'training', 'overtime', 'other',
];

interface VacationRequest {
  id: string;
  date: string;
  end_date?: string;
  hours: number;
  absence_type?: string;
  note?: string;
  half_day?: boolean;
}

interface VacationRequestEditModalProps {
  request: VacationRequest;
  mode: 'self' | 'admin';
  onClose: () => void;
  onSaved: () => void;
}

export default function VacationRequestEditModal({
  request,
  mode,
  onClose,
  onSaved,
}: VacationRequestEditModalProps) {
  const toast = useToast();
  const [isDateRange, setIsDateRange] = useState<boolean>(!!request.end_date);
  const [date, setDate] = useState<string>(request.date);
  const [endDate, setEndDate] = useState<string>(request.end_date ?? '');
  const [type, setType] = useState<string>(request.absence_type ?? 'vacation');
  const [hours, setHours] = useState<number>(Number(request.hours) || 8);
  const [note, setNote] = useState<string>(request.note ?? '');
  const [halfDay, setHalfDay] = useState<boolean>(!!request.half_day);
  const [submitting, setSubmitting] = useState(false);
  // #628: eigene Anträge gehen über den Prüfschritt, die Verwaltung speichert direkt.
  const impact = useRequestImpact();
  const { active, back } = impact;
  // Ref, weil focus-trap seine Optionen beim Aktivieren übernimmt.
  const activeRef = useRef(active);
  activeRef.current = active;
  const { nextRef } = useFormFocus(active);
  useEffect(() => {
    if (!active) return;
    // Escape geht einen Schritt zurück, die Eingaben bleiben.
    const handleKeyDown = (e: KeyboardEvent) => { if (e.key === 'Escape') back(); };
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [active, back]);

  useEffect(() => {
    setDate(request.date);
    setEndDate(request.end_date ?? '');
    setIsDateRange(!!request.end_date);
    setType(request.absence_type ?? 'vacation');
    setHours(Number(request.hours) || 8);
    setNote(request.note ?? '');
    setHalfDay(!!request.half_day);
  }, [request.id]);

  // abw-06: Halbtag nur für Einzeltage (Server: „Halbe Tage sind nur für Einzeltage
  // möglich“); Stunden zählen nur bei Überstundenausgleich — sonst bucht der Server
  // das Tagessoll des Tages.
  const isSingleDay = !(isDateRange && endDate && endDate !== date);
  const showHalfDay = isSingleDay && type !== 'overtime';
  const effectiveHalfDay = showHalfDay && halfDay;
  const hoursApply = type === 'overtime';

  const endpoint =
    mode === 'admin'
      ? `/admin/vacation-requests/${request.id}`
      : `/vacation-requests/${request.id}`;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    try {
      // Send only fields that actually changed. The backend's
      // model_fields_set distinguishes "absent" from "null", so a PATCH
      // that omits unchanged fields keeps the audit-row diff clean and
      // avoids spurious updates when the user clears+retypes the same
      // value.
      const body: Record<string, unknown> = {};
      if (date !== request.date) body.date = date;
      const newEndDate = isDateRange && endDate ? endDate : null;
      if (newEndDate !== (request.end_date ?? null)) body.end_date = newEndDate;
      if (hoursApply && hours !== Number(request.hours)) body.hours = hours;
      if (type !== (request.absence_type ?? 'vacation')) body.absence_type = type;
      if (effectiveHalfDay !== !!request.half_day) body.half_day = effectiveHalfDay;
      const newNote = note || null;
      if (newNote !== (request.note ?? null)) body.note = newNote;

      if (Object.keys(body).length === 0) {
        // Nothing changed — just close the modal with a neutral message.
        toast.success('Keine Änderungen');
        onSaved();
        return;
      }

      if (mode === 'self') {
        void impact.start({
          loadPreview: () => previewVacationRequest({
            request_id: request.id,
            date,
            end_date: newEndDate,
            hours,
            absence_type: type,
            note: newNote,
            half_day: effectiveHalfDay,
          }),
          send: async () => {
            await apiClient.patch(endpoint, body);
            toast.success('Antrag aktualisiert');
            onSaved();
          },
          onRejected: (err) => toast.error(getErrorMessage(err, 'Fehler beim Speichern')),
        });
        return;
      }

      await apiClient.patch(endpoint, body);
      toast.success('Antrag aktualisiert');
      onSaved();
    } catch (err) {
      toast.error(getErrorMessage(err, 'Fehler beim Speichern'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-10000 flex items-center justify-center">
      <div
        className="absolute inset-0 bg-black/50"
        onClick={() => { if (!active) onClose(); }}
        aria-hidden="true"
      />
      <DialogFocusTrap
        focusTrapOptions={{
          escapeDeactivates: () => !activeRef.current,
          onDeactivate: onClose,
          allowOutsideClick: true,
          // Beim Senden sind alle Knöpfe gesperrt; ohne Ausweichziel wirft focus-trap bei Tab.
          fallbackFocus: '[aria-labelledby="edit-vr-title"]',
        }}
      >
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="edit-vr-title"
          className="relative bg-white rounded-xl shadow-2xl max-w-lg w-full mx-4 p-6 max-h-[90vh] overflow-y-auto"
        >
          <h3 id="edit-vr-title" className="text-lg font-semibold text-gray-900 mb-4">
            Antrag bearbeiten
          </h3>
          {active ? (
            <RequestImpactStep
              impact={impact}
              recap={`${absenceTypeLabel(type)}, ${spanText(date, isDateRange ? endDate : null)}${effectiveHalfDay ? ' (halber Tag)' : ''}`}
            />
          ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="flex items-center space-x-2 p-3 bg-gray-50 rounded-lg">
              <input
                id="edit-vr-isrange"
                type="checkbox"
                checked={isDateRange}
                onChange={(e) => {
                  setIsDateRange(e.target.checked);
                  if (!e.target.checked) setEndDate('');
                }}
                className="w-4 h-4 text-primary border-gray-300 rounded-sm focus:ring-primary"
              />
              <label htmlFor="edit-vr-isrange" className="text-sm font-medium text-gray-700 cursor-pointer">
                Zeitraum (mehrere Tage)
              </label>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label htmlFor="edit-vr-date" className="block text-sm font-medium text-gray-700 mb-1">
                  {isDateRange ? 'Von' : 'Datum'}
                </label>
                <input
                  id="edit-vr-date"
                  type="date"
                  value={date}
                  onChange={(e) => setDate(e.target.value)}
                  required
                  autoFocus
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                />
              </div>
              {isDateRange && (
                <div>
                  <label htmlFor="edit-vr-end-date" className="block text-sm font-medium text-gray-700 mb-1">Bis</label>
                  <input
                    id="edit-vr-end-date"
                    type="date"
                    value={endDate}
                    onChange={(e) => setEndDate(e.target.value)}
                    min={date}
                    max={maxSpanEnd(date)}
                    required={isDateRange}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                  />
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label htmlFor="edit-vr-type" className="block text-sm font-medium text-gray-700 mb-1">Typ</label>
                <select
                  id="edit-vr-type"
                  value={type}
                  onChange={(e) => setType(e.target.value)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                >
                  {EDITABLE_ABSENCE_TYPES.map((t) => (
                    <option key={t} value={t}>{ABSENCE_TYPE_LABELS[t]}</option>
                  ))}
                </select>
              </div>
              {hoursApply ? (
                <div>
                  <label htmlFor="edit-vr-hours" className="block text-sm font-medium text-gray-700 mb-1">
                    Stunden {isDateRange && '(pro Tag)'}
                  </label>
                  <input
                    id="edit-vr-hours"
                    type="number"
                    inputMode="numeric"
                    step="0.5"
                    min="0.5"
                    value={hours}
                    onChange={(e) => setHours(parseHours(e.target.value))}
                    required
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                  />
                </div>
              ) : (
                <p className="text-xs text-gray-500 self-end">
                  Gebucht wird das Tagessoll des jeweiligen Tages laut Arbeitszeit-Vertrag.
                </p>
              )}
            </div>

            {showHalfDay && (
              <div className="flex items-center space-x-2 p-3 bg-gray-50 rounded-lg">
                <input
                  id="edit-vr-halfday"
                  type="checkbox"
                  checked={halfDay}
                  onChange={(e) => setHalfDay(e.target.checked)}
                  className="w-4 h-4 text-primary border-gray-300 rounded-sm focus:ring-primary"
                />
                <label htmlFor="edit-vr-halfday" className="text-sm font-medium text-gray-700 cursor-pointer">
                  Halber Tag (zählt als 0,5 Tag)
                </label>
              </div>
            )}

            <div>
              <label htmlFor="edit-vr-note" className="block text-sm font-medium text-gray-700 mb-1">Notiz</label>
              <input
                id="edit-vr-note"
                type="text"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Optional"
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
              />
              <p className="text-xs text-gray-400 mt-1">
                Bitte keine Gesundheitsangaben oder sensiblen Daten eintragen.
              </p>
            </div>

            <div className="mt-6 flex justify-end space-x-3">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition"
              >
                Abbrechen
              </button>
              <button
                type="submit"
                ref={nextRef}
                disabled={submitting}
                className="px-4 py-2 text-sm font-medium text-white bg-primary hover:bg-primary-dark rounded-lg transition disabled:opacity-50"
              >
                {mode === 'self' ? 'Weiter' : submitting ? 'Speichern…' : 'Speichern'}
              </button>
            </div>
          </form>
          )}
        </div>
      </DialogFocusTrap>
    </div>
  );
}
