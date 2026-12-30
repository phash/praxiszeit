import { useState, useEffect } from 'react';
import { X, ArrowRight } from 'lucide-react';
import DialogFocusTrap from './DialogFocusTrap';
import HandbookHint from './HandbookHint';
import { format, subDays } from 'date-fns';
import apiClient from '../api/client';
import { getErrorMessage } from '../utils/errorMessage';
import { formatClockTime } from '../utils/formatters';
import { useSundayOrHoliday } from '../hooks/useSundayOrHoliday';
import { breakWaiverReasonError, isWaivableBreakMessage } from '../utils/breakWaiverRetry';
import {
  isMaxHoursReasonError, MAX_DAILY_MINUTES, maxHoursReasonError, optionalMaxHoursReasonError,
} from '../utils/maxHoursReason';
import { useSystemStore } from '../stores/systemStore';
import { todayBerlin } from '../utils/absenceRules';
import { editableEnd, hhmmToMinutes } from '../utils/workBlocks';
import { previewChangeRequest } from '../api/requestPreview';
import { useFormFocus, useRequestImpact } from '../hooks/useRequestImpact';
import RequestImpactStep from './RequestImpactStep';
import MaxHoursReasonField from './MaxHoursReasonField';

interface TimeEntry {
  id: string;
  date: string;
  start_time: string;
  end_time: string | null;
  break_minutes: number;
  note?: string;
  is_sunday_or_holiday?: boolean;
  sunday_exception_reason?: string | null;
  // Spec 2026-10-08 P21: „Anrechnung beantragen" belegt die Rohstempel vor.
  raw_start_time?: string | null;
  raw_end_time?: string | null;
  auto_closed?: boolean | null;
}

// #491 F4: Wortgleich zum Monatsjournal, damit beide Antragswege dasselbe fragen.
const SUNDAY_REASON_LABEL = 'Ausnahmegrund (§10 ArbZG)';

// Gesamtreview 1.20 (Fund 18): Datum wie überall sonst in der App (TT.MM.JJJJ),
// wie `formatDateDE` in der Admin-Prüfung desselben Antrags. Mittag statt
// Mitternacht, damit die Zeitzone den Tag nicht verschiebt.
function formatEntryDate(iso: string): string {
  return format(new Date(`${iso}T12:00:00`), 'dd.MM.yyyy');
}

interface Props {
  entry: TimeEntry | null; // null for CREATE
  requestType: 'create' | 'update' | 'delete';
  /** Spec P21: „Anrechnung beantragen" — Zeiten = Rohstempel; die Verwaltung genehmigt mit oder ohne Anerkennen. */
  requestCredit?: boolean;
  /**
   * #540 (A2-7): Antrag aus der Stempeluhr für einen automatisch geschlossenen
   * Eintrag — das tatsächliche Ende ist Pflicht (Feld leer vorbelegt), die
   * Begründung vorbelegt.
   */
  actualEndRequired?: boolean;
  onClose: () => void;
  /** R1-D-01: `warnings` der Antwort (z. B. §5-Ruhezeit) — der Aufrufer zeigt sie über `showArbzgWarnings`. */
  onSuccess: (warnings?: string[]) => void;
}

/**
 * P18/P21: Bringt ein Antrag zu einem automatisch geschlossenen Eintrag KEIN
 * tatsächliches Ende mit? Dieselbe Regel wie der Server
 * (`credit_override_service.lacks_actual_end`): leer oder das gespeicherte
 * (gekappte) Ende zählen nicht — die Genehmigung machte daraus wieder 23:59
 * (bis zu 16 h angerechnet). Minutengenau.
 *
 * Entschieden 2026-10-11 (Produktinhaber): ein eingetragenes 23:59 ist ein
 * tatsächliches Ende — das Formular belegt nie das Rohende vor, 23:59 kommt
 * nur aus echter Eingabe. Hat der Auto-Close nicht gekappt (Tag ohne Blöcke,
 * ohne Stundenzählung, halboffenes Altfenster, Hülle bis 23:59), ist das
 * gespeicherte Ende selbst 23:59 und bleibt vom unveränderten Ende nicht zu
 * unterscheiden.
 */
function lacksActualEnd(entry: TimeEntry, proposedEnd: string): boolean {
  if (!entry.auto_closed) return false;
  const end = proposedEnd.substring(0, 5);
  return !end || (!!entry.end_time && entry.end_time.substring(0, 5) === end);
}

/** #540 (A2-7): vorbelegte Begründung des Antrags aus der Stempeluhr. */
export const AUTO_CLOSED_REQUEST_REASON = 'Ausstempeln vergessen – tatsächliches Arbeitsende nachgetragen.';

export default function ChangeRequestForm({ entry, requestType, requestCredit = false, actualEndRequired = false, onClose, onSuccess }: Props) {
  // P21: die gestempelten (Roh-)Zeiten vorbelegen. Ein automatisch geschlossener
  // Eintrag hat kein echtes Ende (P18) — das Feld bleibt leer und ist Pflicht.
  // Erkannt über `auto_closed`, nie über „Rohende leer": ein verschobener
  // Auto-Close-Eintrag trägt kein bzw. ein übernommenes Rohende. Nie das Rohende
  // (23:59) vorbelegen: ein 23:59 im Antrag gilt als eingetragenes Ende
  // (Entschieden 2026-10-11). Der gewöhnliche Antrag belegt das WIRKSAME Ende vor.
  const creditStart = entry?.raw_start_time ?? entry?.start_time ?? null;
  const creditEnd = entry?.auto_closed ? '' : (entry?.raw_end_time ?? entry?.end_time ?? '');
  const askActualEnd = actualEndRequired && !!entry?.auto_closed;
  const needsActualEnd = (requestCredit || actualEndRequired) && !!entry?.auto_closed;
  const [formData, setFormData] = useState({
    proposed_date: entry?.date || '',
    proposed_start_time: (requestCredit || askActualEnd ? creditStart : entry?.start_time)?.substring(0, 5) || '08:00',
    proposed_end_time: requestCredit || askActualEnd
      ? creditEnd.substring(0, 5)
      : (entry ? editableEnd(entry) : null) || '17:00',
    // antrag-15: als Text halten, damit sich das Feld leeren lässt; beim Senden geparst.
    proposed_break_minutes: String(entry?.break_minutes ?? 0),
    proposed_note: entry?.note || '',
    reason: askActualEnd ? AUTO_CLOSED_REQUEST_REASON : '',
  });
  // #628: „Weiter“ zeigt die Auswirkung, erst „Antrag absenden“ schickt den Antrag.
  const impact = useRequestImpact();
  const [error, setError] = useState('');
  // #200: §4-Pausen-Ausnahme. Wird eingeblendet, sobald das Backend einen
  // §4-Pausenfehler meldet (deckt auch Aggregat-Fälle „fast zeitgleicher
  // Eintrag" ab, die das Formular allein nicht vorab erkennen kann).
  const [showWaiver, setShowWaiver] = useState(false);
  const [breakWaiverReason, setBreakWaiverReason] = useState('');
  // Mehr als 10 Stunden (§3 ArbZG): das Feld erscheint, sobald der Server für DIESE
  // Zeiten eine Begründung verlangt, und verschwindet nach einer Änderung wieder.
  const [maxHoursReason, setMaxHoursReason] = useState('');
  const [maxHoursFor, setMaxHoursFor] = useState<string | null>(null);
  const [maxHoursError, setMaxHoursError] = useState<string | null>(null);
  const [maxHoursFocus, setMaxHoursFocus] = useState(0);
  const timesKey = [
    formData.proposed_date, formData.proposed_start_time, formData.proposed_end_time, formData.proposed_break_minutes,
  ].join('|');
  const maxHoursRequired = maxHoursFor === timesKey;
  // „Anrechnung beantragen“: erst das Anerkennen hebt den Tag über 10 h — der Server
  // verlangt nichts, eine Begründung lässt sich aber gleich mitgeben.
  const maxHoursOptional = requestCredit && !maxHoursRequired
    && hhmmToMinutes(formData.proposed_end_time) - hhmmToMinutes(formData.proposed_start_time)
      - (parseInt(formData.proposed_break_minutes, 10) || 0) > MAX_DAILY_MINUTES;
  const showMaxHours = maxHoursRequired || maxHoursOptional;
  const failMaxHours = (message: string) => {
    setMaxHoursError(message);
    setMaxHoursFocus((k) => k + 1);
  };
  // #491 F4: §10-ArbZG-Ausnahmegrund für Sonn- und Feiertage. Ohne dieses Feld
  // kamen Anträge über den Button „Antrag" ohne Grund an, während das
  // Monatsjournal danach fragt.
  const [sundayReason, setSundayReason] = useState(entry?.sunday_exception_reason || '');
  // Gemeinsame Regel mit der Direkteingabe (TimeTracking): Sonntag oder
  // Feiertag des Mandanten, Samstag nicht; ohne Feiertagsliste die Sonntagsregel.
  const showSundayReason = useSundayOrHoliday(formData.proposed_date, entry, requestType !== 'delete');
  // #499: abgeschaltete Ausnahme → kein Begründungsfeld, der §4-Fehler bleibt stehen.
  const breakExceptionAllowed = useSystemStore((s) => s.isBreakExceptionAllowed());

  // antrag-15: Obergrenze des Datumsfelds = gestern; Ausnahme ist ein Eintrag von
  // heute (Anrechnung bzw. Antrag auf anerkannten Eintrag, #502): dort bleibt
  // sein Tag wählbar.
  // Berliner Kalendertag wie der Server (today_local), nicht das Browserdatum.
  const yesterday = format(subDays(new Date(`${todayBerlin()}T12:00:00`), 1), 'yyyy-MM-dd');
  const maxDate = entry && entry.date > yesterday ? entry.date : yesterday;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!formData.reason.trim()) {
      setError('Bitte geben Sie eine Begründung an');
      return;
    }
    if (needsActualEnd && entry && lacksActualEnd(entry, formData.proposed_end_time)) {
      setError('Der Eintrag wurde automatisch geschlossen – bitte das tatsächliche Ende angeben.');
      return;
    }
    // #540 (A1-05): Pflicht und Mindestlänge wie der Server.
    const waiverError = showWaiver ? breakWaiverReasonError(breakWaiverReason) : null;
    if (waiverError) {
      setError(waiverError);
      return;
    }

    setError('');
    const reasonError = maxHoursRequired
      ? maxHoursReasonError(maxHoursReason)
      : maxHoursOptional ? optionalMaxHoursReasonError(maxHoursReason) : null;
    if (reasonError) {
      failMaxHours(reasonError);
      return;
    }
    setMaxHoursError(null);

    const body = {
      request_type: requestType,
      time_entry_id: entry?.id || null,
      proposed_date: requestType !== 'delete' ? formData.proposed_date : null,
      proposed_start_time: requestType !== 'delete' ? formData.proposed_start_time : null,
      proposed_end_time: requestType !== 'delete' ? formData.proposed_end_time : null,
      proposed_break_minutes: requestType !== 'delete' ? (parseInt(formData.proposed_break_minutes, 10) || 0) : null,
      // Kennt der Aufrufer die Notiz nicht (Monatsjournal: JournalTimeEntry
      // führt sie nicht) und bleibt das Feld leer, kein '' senden — die
      // Genehmigung übernimmt jede nicht-null Notiz und löschte die gespeicherte.
      proposed_note: requestType === 'delete' || (entry && entry.note === undefined && !formData.proposed_note)
        ? null
        : formData.proposed_note,
      reason: formData.reason,
      break_waiver_reason: showWaiver && breakWaiverReason.trim() ? breakWaiverReason.trim() : null,
      proposed_sunday_exception_reason: showSundayReason && sundayReason.trim() ? sundayReason.trim() : null,
      ...(showMaxHours && maxHoursReason.trim() ? { proposed_max_hours_exception_reason: maxHoursReason.trim() } : {}),
      ...(requestCredit ? { request_credit_override: true } : {}),
    };
    void impact.start({
      loadPreview: () => previewChangeRequest(body),
      send: async () => {
        const res = await apiClient.post('/change-requests', body);
        onSuccess(res?.data?.warnings);
      },
      onRejected: showRejection,
    });
  };

  const showRejection = (err: unknown) => {
    const msg = getErrorMessage(err, 'Fehler beim Erstellen des Antrags');
    if (isMaxHoursReasonError(err)) {
      setMaxHoursFor(timesKey);
      failMaxHours(msg);
      return;
    }
    // §4-Pausenfehler enthält stets „Pause" (§3-10h-Cap nicht) → Ausnahme anbieten,
    // sofern die Praxis sie erlaubt (#499).
    if (
      !showWaiver
      && breakExceptionAllowed
      && isWaivableBreakMessage(msg)
    ) {
      setShowWaiver(true);
      setError(`${msg} Wenn die Pflicht-Pause nachweislich nicht möglich war, begründen Sie dies unten und klicken Sie erneut auf „Weiter“.`);
    } else {
      setError(msg);
    }
  };

  const typeLabels = {
    create: 'Neuer Eintrag (vergangener Tag)',
    update: 'Eintrag ändern',
    delete: 'Eintrag löschen',
  };
  const recapTimes = requestType === 'delete'
    ? { date: entry?.date ?? '', start: entry?.start_time ?? '', end: entry?.end_time }
    : { date: formData.proposed_date, start: formData.proposed_start_time, end: formData.proposed_end_time };
  const recap = `${typeLabels[requestType]}: ${recapTimes.date ? formatEntryDate(recapTimes.date) : ''}, ${formatClockTime(recapTimes.start)}–${formatClockTime(recapTimes.end)} Uhr`;

  const { active, back } = impact;
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      if (active) back(); // ein Schritt zurück, die Eingaben bleiben
      else onClose();
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [onClose, active, back]);

  const { errorRef, nextRef } = useFormFocus(active);

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
      <DialogFocusTrap focusTrapOptions={{ allowOutsideClick: true, escapeDeactivates: false }}>
      {/* Gesamtreview 1.20 (Fund 16): als modaler Dialog angekündigt, Name = Überschrift. */}
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="cr-dialog-title"
        className="bg-white rounded-xl shadow-2xl max-w-2xl w-full max-h-[90vh] overflow-y-auto"
      >
        <div className="px-6 py-4 border-b border-gray-200 flex items-center justify-between bg-amber-500 text-gray-900 rounded-t-xl">
          <h2 id="cr-dialog-title" className="text-lg font-bold">Änderungsantrag: {requestCredit ? 'Anrechnung beantragen' : typeLabels[requestType]}</h2>
          <button type="button" onClick={onClose} aria-label="Schließen" className="hover:bg-black/10 rounded-lg p-1 transition">
            <X size={20} aria-hidden="true" />
          </button>
        </div>

        {active ? (
          <div className="p-6">
            <RequestImpactStep impact={impact} recap={recap} />
          </div>
        ) : (
        <form onSubmit={handleSubmit} className="p-6 space-y-6">
          {error && (
            <div role="alert" ref={errorRef} tabIndex={-1} className="focus:outline-hidden p-3 bg-red-50 border border-red-200 rounded-lg">
              <p className="text-sm text-red-800">{error}</p>
            </div>
          )}

          {/* For DELETE: show what will be deleted */}
          {requestType === 'delete' && entry && (
            <div className="bg-red-50 border border-red-200 rounded-lg p-4">
              <div className="flex items-center gap-1 mb-2">
                <h3 className="font-semibold text-red-800">Eintrag zum Löschen</h3>
                <HandbookHint hintId="cr-delete" />
              </div>
              <div className="grid grid-cols-2 gap-2 text-sm">
                <div><span className="text-gray-500">Datum:</span> {formatEntryDate(entry.date)}</div>
                <div><span className="text-gray-500">Von:</span> {entry.start_time?.substring(0, 5)}</div>
                <div><span className="text-gray-500">Bis:</span> {entry.end_time?.substring(0, 5)}</div>
                <div><span className="text-gray-500">Pause:</span> {entry.break_minutes} min</div>
              </div>
            </div>
          )}

          {/* For UPDATE: show old vs new side by side */}
          {requestType === 'update' && entry && (
            <div className="bg-gray-50 border border-gray-200 rounded-lg p-4">
              <div className="flex items-center gap-1 mb-3">
                <h3 className="font-semibold text-gray-700">Aktuelle Werte</h3>
                {!requestCredit && <HandbookHint hintId="cr-update" />}
              </div>
              <div className="grid grid-cols-2 gap-2 text-sm">
                <div><span className="text-gray-500">Datum:</span> {formatEntryDate(entry.date)}</div>
                <div><span className="text-gray-500">Von:</span> {entry.start_time?.substring(0, 5)}</div>
                <div><span className="text-gray-500">Bis:</span> {entry.end_time?.substring(0, 5)}</div>
                <div><span className="text-gray-500">Pause:</span> {entry.break_minutes} min</div>
                {entry.note && <div className="col-span-2"><span className="text-gray-500">Notiz:</span> {entry.note}</div>}
              </div>
              <div className="flex items-center justify-center my-3">
                <ArrowRight className="text-gray-400" size={20} />
                <span className="text-xs text-gray-400 ml-1">Neue Werte</span>
              </div>
            </div>
          )}

          {askActualEnd && !requestCredit && (
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 text-sm text-amber-900">
              Der Eintrag wurde automatisch geschlossen, weil das Ausstempeln fehlte. Bitte tragen Sie
              das tatsächliche Arbeitsende (und die Pause) ein – die Verwaltung prüft den Antrag.
            </div>
          )}

          {requestCredit && (
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 text-sm text-amber-900">
              Die gesamte gestempelte Zeit soll angerechnet werden. Bitte begründen Sie, warum Sie in dieser Zeit gearbeitet haben.
              {needsActualEnd && ' Der Eintrag wurde automatisch geschlossen – bitte das tatsächliche Ende angeben.'}
            </div>
          )}

          {/* Proposed values form (for CREATE and UPDATE) */}
          {requestType !== 'delete' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <div className="flex items-center gap-1 mb-1">
                  <label htmlFor="cr-date" className="block text-sm font-medium text-gray-700">Datum</label>
                  {requestType === 'create' && !requestCredit && <HandbookHint hintId="cr-create" />}
                </div>
                {/* Gesamtreview PR2 (Fund 3): die Anrechnung gilt dem Tag des
                    Eintrags — ein anderes Datum lehnt der Server mit 400 ab. */}
                <input
                  id="cr-date"
                  type="date"
                  value={formData.proposed_date}
                  onChange={(e) => setFormData({ ...formData, proposed_date: e.target.value })}
                  readOnly={requestCredit}
                  // antrag-15: der Server nimmt nur vergangene Tage — nur „Anrechnung
                  // beantragen" gilt dem (ggf. heutigen) Tag des Eintrags.
                  max={maxDate}
                  required
                  className={`w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-amber-500${requestCredit ? ' bg-gray-50 text-gray-600' : ''}`}
                />
              </div>
              <div>
                <label htmlFor="cr-start" className="block text-sm font-medium text-gray-700 mb-1">Von</label>
                <input
                  id="cr-start"
                  type="time"
                  value={formData.proposed_start_time}
                  onChange={(e) => setFormData({ ...formData, proposed_start_time: e.target.value })}
                  required
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-amber-500"
                />
              </div>
              <div>
                <label htmlFor="cr-end" className="block text-sm font-medium text-gray-700 mb-1">Bis</label>
                <input
                  id="cr-end"
                  type="time"
                  value={formData.proposed_end_time}
                  onChange={(e) => setFormData({ ...formData, proposed_end_time: e.target.value })}
                  // P18: bei fehlendem Ende prüft handleSubmit selbst und nennt den Grund
                  // (die Browser-Pflichtfeldmeldung sagte nicht, warum das Ende fehlt).
                  required={!needsActualEnd}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-amber-500"
                />
              </div>
              <div>
                <label htmlFor="cr-break" className="block text-sm font-medium text-gray-700 mb-1">Pause (Min.)</label>
                <input
                  id="cr-break"
                  type="number"
                  min="0"
                  value={formData.proposed_break_minutes}
                  onChange={(e) => setFormData({ ...formData, proposed_break_minutes: e.target.value })}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-amber-500"
                />
              </div>
              <div className="md:col-span-2">
                <label htmlFor="cr-note" className="block text-sm font-medium text-gray-700 mb-1">Notiz</label>
                <input
                  id="cr-note"
                  type="text"
                  value={formData.proposed_note}
                  onChange={(e) => setFormData({ ...formData, proposed_note: e.target.value })}
                  placeholder="Optional"
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-amber-500"
                />
              </div>
              {showSundayReason && (
                <div className="md:col-span-2">
                  <label htmlFor="cr-sunday-reason" className="block text-sm font-medium text-gray-700 mb-1">
                    {SUNDAY_REASON_LABEL} <span className="text-gray-400 font-normal">– Sonn-/Feiertagsarbeit</span>
                  </label>
                  <input
                    id="cr-sunday-reason"
                    type="text"
                    value={sundayReason}
                    onChange={(e) => setSundayReason(e.target.value)}
                    placeholder="z. B. Notdienst, Patientenversorgung"
                    maxLength={2000}
                    className="w-full px-3 py-2 border border-amber-300 rounded-lg focus:ring-2 focus:ring-amber-400 bg-amber-50"
                  />
                </div>
              )}
            </div>
          )}

          {/* Reason (always required) */}
          <div>
            <label htmlFor="cr-reason" className="block text-sm font-medium text-gray-700 mb-1">
              Begründung <span className="text-red-600">*</span>
            </label>
            <textarea
              id="cr-reason"
              value={formData.reason}
              onChange={(e) => setFormData({ ...formData, reason: e.target.value })}
              rows={3}
              required
              placeholder="Warum ist diese Änderung notwendig?"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-amber-500"
            />
          </div>

          {/* #200: Pflicht-Pause-Ausnahme (§4 ArbZG) — erscheint bei §4-Verstoß */}
          {showWaiver && (
            <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg space-y-2">
              <label htmlFor="cr-break-waiver-reason" className="block text-sm font-medium text-amber-800">
                Pflicht-Pause war nicht möglich – Begründung <span className="text-red-600">*</span>
              </label>
              <textarea
                id="cr-break-waiver-reason"
                value={breakWaiverReason}
                onChange={(e) => setBreakWaiverReason(e.target.value)}
                rows={2}
                placeholder="z. B. Notfall, keine Vertretung verfügbar"
                className="w-full px-3 py-2 border border-amber-300 rounded-lg focus:ring-2 focus:ring-amber-500"
              />
              <p className="text-xs text-amber-700">Die Abweichung von §4 ArbZG wird dokumentiert.</p>
            </div>
          )}

          {showMaxHours && (
            <MaxHoursReasonField
              value={maxHoursReason}
              onChange={setMaxHoursReason}
              error={maxHoursError}
              focusKey={maxHoursFocus}
              optional={maxHoursOptional}
            />
          )}

          {/* Actions */}
          <div className="flex justify-end space-x-3 pt-4 border-t border-gray-200">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 bg-gray-200 hover:bg-gray-300 text-gray-700 rounded-lg transition"
            >
              Abbrechen
            </button>
            <button
              type="submit"
              ref={nextRef}
              className="px-4 py-2 bg-amber-500 hover:bg-amber-400 text-gray-900 rounded-lg transition"
            >
              Weiter
            </button>
          </div>
        </form>
        )}
      </div>
      </DialogFocusTrap>
    </div>
  );
}
