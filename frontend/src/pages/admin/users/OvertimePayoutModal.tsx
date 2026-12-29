import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { Save, X } from 'lucide-react';
import DialogFocusTrap from '../../../components/DialogFocusTrap';
import apiClient from '../../../api/client';
import { useToast } from '../../../contexts/ToastContext';
import { getErrorMessage } from '../../../utils/errorMessage';
import { showResponseWarning } from '../../../utils/arbzgWarnings';
import { formatHoursHM, formatMonthYearDe, formatStampDe } from '../../../utils/formatters';

export type PayoutReason = 'minijob_exceedance' | 'overtime';

/** Wortgleich zu `admin_change_audit.PAYOUT_REASON_LABELS` (Protokollzeile). */
export const PAYOUT_REASON_LABELS: Record<PayoutReason, string> = {
  overtime: 'Überstunden',
  minijob_exceedance: 'Verdienstgrenze überschritten (Minijob)',
};

/** `GET /api/admin/users/{id}/overtime-payouts` */
interface PayoutRow {
  year: number;
  month: number;
  minutes: number;
  reason: PayoutReason;
  note: string | null;
  updated_at: string | null;
  updated_by_name: string | null;
  closed: boolean;
  /** Späterer Übertrag vorhanden: das heutige Konto beginnt dort neu. */
  carried_over?: boolean;
}

interface PayoutLimit {
  month_surplus_minutes: number;
  max_minutes: number;
}

interface Props {
  userId: string;
  userName: string;
  /** Vorauswahl des Grundes (Minijob mit Arbeitszeitkonto). */
  minijob?: boolean;
  /** Ausgeschiedene: der Austrittsmonat ist vorgewählt (danach lehnt der Server ab). */
  lastWorkDay?: string | null;
  onClose: () => void;
  onSaved: () => void;
}

const pad = (n: number) => String(n).padStart(2, '0');
const keyOf = (r: { year: number; month: number }) => `${r.year}-${pad(r.month)}`;
const hm = (minutes: number) => `${formatHoursHM(minutes / 60)} h`;
const INPUT = 'px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary';

/** Der laufende und die 23 Monate davor, jüngster zuerst. */
function recentMonths(now: Date): string[] {
  return Array.from({ length: 24 }, (_, i) => {
    const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}`;
  });
}

/**
 * „Stunden auszahlen“: Gesamtwert der ausgezahlten Stunden EINES Monats. Senkt nur
 * das Überstundenkonto; Ist, Soll und Monatssaldo bleiben. Vorschlag und Obergrenze
 * kommen vom Server.
 */
export default function OvertimePayoutModal({ userId, userName, minijob = false, lastWorkDay, onClose, onSaved }: Props) {
  const id = useId();
  const toast = useToast();
  const [months] = useState(() => recentMonths(new Date()));
  const [rows, setRows] = useState<PayoutRow[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const lastMonth = lastWorkDay?.slice(0, 7);
  const [month, setMonth] = useState(() => (lastMonth && lastMonth < months[0] ? lastMonth : months[0]));
  const [limit, setLimit] = useState<PayoutLimit | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  const [hours, setHours] = useState('');
  const [minutes, setMinutes] = useState('');
  const [reason, setReason] = useState<PayoutReason>(minijob ? 'minijob_exceedance' : 'overtime');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [confirmKey, setConfirmKey] = useState<string | null>(null);

  const url = `/admin/users/${userId}/overtime-payouts`;
  const existing = rows?.find((r) => keyOf(r) === month);

  // Formular auf einen Monat stellen (vorhandene Auszahlung = Gesamtwert). Nur beim
  // ersten Laden, beim Monatswechsel und nach dem Speichern/Entfernen dieses Monats —
  // sonst ginge eine laufende Eingabe verloren.
  const fill = useCallback((list: PayoutRow[], key: string) => {
    const row = list.find((r) => keyOf(r) === key);
    setMonth(key);
    setHours(row ? String(Math.floor(row.minutes / 60)) : '');
    setMinutes(row ? String(row.minutes % 60) : '');
    setReason(row?.reason ?? (minijob ? 'minijob_exceedance' : 'overtime'));
    setNote(row?.note ?? '');
  }, [minijob]);

  // Ladefehler ist NICHT „keine Auszahlung": Speichern ersetzt den Gesamtwert, ohne
  // den vorhandenen zu kennen. Bis zum nächsten erfolgreichen Laden bleibt es gesperrt.
  const load = useCallback(async (): Promise<PayoutRow[] | null> => {
    try {
      const res = await apiClient.get(url);
      const list: PayoutRow[] = Array.isArray(res?.data) ? res.data : [];
      setRows(list);
      setLoadError(null);
      return list;
    } catch (error: unknown) {
      setLoadError(getErrorMessage(error, 'Auszahlungen konnten nicht geladen werden'));
      return null;
    }
  }, [url]);
  const filled = useRef(false);
  const hoursRef = useRef<HTMLInputElement>(null);
  const initialLoad = useCallback(async () => {
    const list = await load();
    if (!list || filled.current) return;
    filled.current = true;
    fill(list, month);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `month` ist hier die Vorauswahl
  }, [load, fill]);
  useEffect(() => { initialLoad(); }, [initialLoad]);

  useEffect(() => {
    let stale = false;
    setLimit(null);
    setRefusal(null);
    const [y, m] = month.split('-').map(Number);
    apiClient.get(`${url}/${y}/${m}/limit`)
      .then((res) => { if (!stale && typeof res?.data?.max_minutes === 'number') setLimit(res.data); })
      .catch((error: unknown) => {
        // 400 = dieser Monat ist nicht auszahlbar (nach dem Austritt, ohne Stundenzählung).
        // Alles andere: ohne Vorschlag weiter, der Server prüft beim Speichern.
        if (!stale && (error as { response?: { status?: number } })?.response?.status === 400) {
          setRefusal(getErrorMessage(error, 'Für diesen Monat ist keine Auszahlung möglich.'));
        }
      });
    return () => { stale = true; };
  }, [url, month, rows]);

  const isInt = (t: string) => t.trim() === '' || /^\d+$/.test(t.trim());
  const total = Number(hours || 0) * 60 + Number(minutes || 0);
  const wellFormed = isInt(hours) && isInt(minutes) && Number(minutes || 0) < 60;
  const overLimit = limit !== null && wellFormed && total > limit.max_minutes;
  const problem = !wellFormed
    ? 'Bitte ganze Stunden und 0 bis 59 Minuten eintragen.'
    : overLimit ? `Höchstens ${hm(limit.max_minutes)} auszahlbar.` : null;
  const locked = rows === null || loadError !== null || busy;
  const valid = problem === null && total > 0 && refusal === null && !locked;

  const applySuggestion = () => {
    if (!limit) return;
    setHours(String(Math.floor(limit.month_surplus_minutes / 60)));
    setMinutes(String(limit.month_surplus_minutes % 60));
  };

  const save = async () => {
    if (!valid) return;
    setBusy(true);
    const [y, m] = month.split('-').map(Number);
    try {
      const res = await apiClient.put(`${url}/${y}/${m}`, { minutes: total, reason, note: note.trim() || null });
      toast.success(`${formatMonthYearDe(month)}: ${hm(total)} als ausgezahlt eingetragen`);
      showResponseWarning(toast, res?.data);
      onSaved();
      const fresh = await load();
      if (fresh) fill(fresh, month);
    } catch (error: unknown) {
      toast.error(getErrorMessage(error, 'Auszahlung konnte nicht gespeichert werden'));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (row: PayoutRow) => {
    if (busy) return;
    setBusy(true);
    try {
      const res = await apiClient.delete(`${url}/${row.year}/${row.month}`);
      toast.success(`Auszahlung ${formatMonthYearDe(keyOf(row))} entfernt`);
      showResponseWarning(toast, res?.data);
      setConfirmKey(null);
      onSaved();
      const fresh = await load();
      if (fresh && keyOf(row) === month) fill(fresh, month);
    } catch (error: unknown) {
      toast.error(getErrorMessage(error, 'Auszahlung konnte nicht entfernt werden'));
    } finally {
      setBusy(false);
    }
  };

  const monthOptions = [...new Set([...months, month, ...(rows ?? []).map(keyOf)])].sort().reverse();

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <DialogFocusTrap focusTrapOptions={{ allowOutsideClick: true, onDeactivate: onClose }}>
        <div role="dialog" aria-modal="true" aria-labelledby={`${id}-title`}
          className="bg-white rounded-xl shadow-lg max-w-lg w-full p-6 max-h-[90vh] overflow-y-auto">
          <div className="flex items-center justify-between mb-4">
            <h3 id={`${id}-title`} className="text-lg font-semibold text-gray-900">
              Stunden auszahlen: {userName}
            </h3>
            <button type="button" onClick={onClose} aria-label="Dialog schließen"
              className="text-gray-500 hover:text-gray-700 inline-flex items-center justify-center min-w-6 min-h-6">
              <X size={20} />
            </button>
          </div>

          <p className="text-sm text-gray-600 mb-4">
            Ausgezahlte Stunden werden vom Überstundenkonto abgezogen. Ist, Soll und Monatssaldo bleiben
            unverändert, weil die Stunden gearbeitet wurden. Liegt der Monat vor einem Übertrag (z. B. aus dem
            Jahresabschluss), ändert sich das heutige Konto erst, wenn der Übertrag erneuert wird.
          </p>

          <div className="mb-4">
            <label htmlFor={`${id}-month`} className="block text-sm font-medium text-gray-700 mb-1">Monat</label>
            <select id={`${id}-month`} value={month} disabled={locked}
              onChange={(e) => fill(rows ?? [], e.target.value)}
              className={`w-full ${INPUT}`}>
              {monthOptions.map((k) => <option key={k} value={k}>{formatMonthYearDe(k)}</option>)}
            </select>
          </div>

          <fieldset className="mb-4">
            <legend className="block text-sm font-medium text-gray-700 mb-1">
              Ausgezahlte Stunden des Monats insgesamt
            </legend>
            <div className="flex flex-wrap items-center gap-2">
              <input type="text" inputMode="numeric" aria-label="Stunden" ref={hoursRef} value={hours} disabled={locked}
                onChange={(e) => setHours(e.target.value)} aria-invalid={problem !== null || undefined}
                aria-describedby={`${id}-hint`} className={`w-20 ${INPUT}`} />
              <span className="text-sm text-gray-600">Std.</span>
              <input type="text" inputMode="numeric" aria-label="Minuten" value={minutes} disabled={locked}
                onChange={(e) => setMinutes(e.target.value)} aria-invalid={problem !== null || undefined}
                aria-describedby={`${id}-hint`} className={`w-20 ${INPUT}`} />
              <span className="text-sm text-gray-600">Min.</span>
              {limit !== null && limit.month_surplus_minutes > 0 && (
                <button type="button" onClick={applySuggestion} disabled={locked}
                  className="px-2 py-1 border border-gray-300 rounded text-sm text-gray-700 hover:bg-gray-50">
                  Plus des Monats übernehmen ({hm(limit.month_surplus_minutes)})
                </button>
              )}
            </div>
            {problem && <p className="text-xs text-red-700 mt-1" role="alert">{problem}</p>}
            <p id={`${id}-hint`} className="text-xs text-gray-500 mt-1">
              {refusal ?? (limit === null ? 'Der Höchstwert wird beim Speichern geprüft.' : `Höchstens auszahlbar: ${hm(limit.max_minutes)}.`)}
            </p>
          </fieldset>

          <div className="mb-4">
            <label htmlFor={`${id}-reason`} className="block text-sm font-medium text-gray-700 mb-1">Grund</label>
            <select id={`${id}-reason`} value={reason} disabled={locked} onChange={(e) => setReason(e.target.value as PayoutReason)}
              className={`w-full ${INPUT}`}>
              {(Object.keys(PAYOUT_REASON_LABELS) as PayoutReason[]).map((r) => (
                <option key={r} value={r}>{PAYOUT_REASON_LABELS[r]}</option>
              ))}
            </select>
            {reason === 'minijob_exceedance' && (
              <p className="text-xs text-gray-600 mt-1">
                Zulässig nur gelegentlich und unvorhersehbar: höchstens zwei Kalendermonate innerhalb eines
                Zeitjahres und höchstens das Doppelte der monatlichen Verdienstgrenze (§ 8 Abs. 1b SGB IV).
                PraxisZeit kennt keine Lohndaten und prüft nur die Zahl der Monate. Bitte mit der
                Lohnabrechnung abstimmen.
              </p>
            )}
          </div>

          <div className="mb-6">
            <label htmlFor={`${id}-note`} className="block text-sm font-medium text-gray-700 mb-1">Notiz (Protokoll)</label>
            <input id={`${id}-note`} type="text" maxLength={400} value={note} disabled={locked} onChange={(e) => setNote(e.target.value)}
              aria-describedby={`${id}-note-hint`} className={`w-full ${INPUT}`} />
            <p id={`${id}-note-hint`} className="text-xs text-gray-500 mt-1">
              Die Notiz steht im Änderungsprotokoll. Bitte keine Gesundheitsangaben eintragen.
            </p>
          </div>

          <button type="button" onClick={save} disabled={!valid}
            className="w-full bg-primary hover:bg-primary-dark text-white px-4 py-3 rounded-lg flex items-center justify-center gap-2 transition disabled:opacity-50 disabled:cursor-not-allowed">
            <Save size={18} />
            <span>{existing ? 'Auszahlung ändern' : 'Auszahlung eintragen'}</span>
          </button>

          <div className="mt-4 border-t border-gray-200 pt-4">
            <h4 className="text-sm font-medium text-gray-700 mb-2">Eingetragene Auszahlungen</h4>
            {loadError !== null && (
              <div role="alert" className="mb-2 p-2 bg-red-50 rounded text-sm text-red-800">
                <p>{loadError} Eintragen ist gesperrt, bis die Liste geladen ist.</p>
                <button type="button" onClick={initialLoad}
                  className="mt-1 px-2 py-1 border border-gray-300 rounded text-gray-700 bg-white hover:bg-gray-50">
                  Erneut laden
                </button>
              </div>
            )}
            {rows === null ? (loadError === null && (
              <p className="text-sm text-gray-500">Lädt …</p>
            )) : rows.length === 0 ? (
              <p className="text-sm text-gray-500">Keine Auszahlung eingetragen.</p>
            ) : (
              <ul className="space-y-2">
                {rows.map((r) => {
                  const key = keyOf(r);
                  const label = formatMonthYearDe(key);
                  return (
                    <li key={key} className="text-sm border border-gray-100 rounded-lg p-2">
                      <div className="flex flex-wrap items-baseline gap-x-2">
                        <span className="font-medium">{label}</span>
                        <span>{hm(r.minutes)}</span>
                        <span className="text-gray-600">{PAYOUT_REASON_LABELS[r.reason] ?? r.reason}</span>
                        {r.closed && <span className="text-xs text-gray-500">(Jahr abgeschlossen)</span>}
                      </div>
                      {r.note && <p className="text-gray-600">{r.note}</p>}
                      {r.updated_at && (
                        <p className="text-xs text-gray-500">
                          Zuletzt geändert am {formatStampDe(r.updated_at)}
                          {r.updated_by_name ? ` von ${r.updated_by_name}` : ''}
                        </p>
                      )}
                      {confirmKey === key ? (
                        <div role="group" aria-label={`Entfernen ${label} bestätigen`} className="mt-1 p-2 bg-red-50 rounded">
                          <p className="text-red-800">
                            {r.carried_over
                              ? `Auszahlung entfernen? Das heutige Überstundenkonto ändert sich nicht: Ein späterer Übertrag (für ${r.year + 1} oder danach) steht schon fest. Bitte danach den Jahresabschluss erneut ausführen bzw. den Übertrag anpassen.`
                              : `Auszahlung entfernen? Die ${hm(r.minutes)} zählen dann wieder zum Überstundenkonto.`}
                          </p>
                          <div className="flex gap-2 mt-1">
                            <button type="button" disabled={busy} onClick={() => remove(r)}
                              className="px-2 py-1 bg-red-600 text-white rounded hover:bg-red-700 disabled:opacity-50">
                              Ja, entfernen
                            </button>
                            <button type="button" onClick={() => setConfirmKey(null)}
                              className="px-2 py-1 border border-gray-300 rounded text-gray-700 hover:bg-gray-50">
                              Abbrechen
                            </button>
                          </div>
                        </div>
                      ) : (
                        <div className="flex gap-2 mt-1">
                          <button type="button" disabled={locked} onClick={() => {
                              fill(rows, key);
                              hoursRef.current?.focus(); // Formular steht über der Liste, auf dem Handy außer Sicht
                            }} aria-label={`Auszahlung ${label} ändern`}
                            className="px-2 py-1 border border-gray-300 rounded text-gray-700 hover:bg-gray-50">
                            Ändern
                          </button>
                          <button type="button" onClick={() => setConfirmKey(key)} aria-label={`Auszahlung ${label} entfernen`}
                            className="px-2 py-1 border border-red-200 rounded text-red-700 hover:bg-red-50">
                            Entfernen
                          </button>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <button type="button" onClick={onClose}
            className="w-full bg-gray-100 hover:bg-gray-200 text-gray-700 px-4 py-2 rounded-lg transition mt-4">
            Schließen
          </button>
        </div>
      </DialogFocusTrap>
    </div>
  );
}
