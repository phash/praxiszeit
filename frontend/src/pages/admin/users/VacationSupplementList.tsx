import { useCallback, useEffect, useState } from 'react';
import apiClient from '../../../api/client';
import { useToast } from '../../../contexts/ToastContext';
import { getErrorMessage } from '../../../utils/errorMessage';
import { showResponseWarning } from '../../../utils/arbzgWarnings';
import { formatFixedDe } from '../../../utils/formatters';
import { vacationMinimumToastText, type StatutoryVacationWarning } from '../../../utils/vacationMinimum';
import type { SupplementCurrent } from './VacationSupplementModal';

/** ``GET /api/admin/users/{id}/vacation-supplements`` (R3-F-02). */
export interface VacationSupplementRow {
  year: number;
  days: number;
  note: string | null;
  updated_at: string | null;
  updated_by_name: string | null;
  closed: boolean;
}

interface Props {
  userId: string;
  /** Dialog „Ergänzten Urlaub ändern“ öffnen (bestehendes oder neues Jahr). */
  onEdit: (current: SupplementCurrent) => void;
  /** Nach dem Entfernen: Warnungen der Person laut Server. */
  onChanged: (warnings: StatutoryVacationWarning[]) => void;
}

function formatStamp(iso: string | null): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });
}

/**
 * R3-F-02: ergänzter Urlaub der Person dauerhaft sichtbar (Jahr, Tage, Notiz,
 * wer/wann) — Ändern (Gesamtwert) und Entfernen (mit Rückfrage), nur offene Jahre.
 * Der Server schreibt je Änderung eine Protokollzeile.
 */
export default function VacationSupplementList({ userId, onEdit, onChanged }: Props) {
  const toast = useToast();
  const [rows, setRows] = useState<VacationSupplementRow[] | null>(null);
  const [confirmYear, setConfirmYear] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await apiClient.get(`/admin/users/${userId}/vacation-supplements`);
      setRows(Array.isArray(res?.data) ? res.data : []);
    } catch {
      setRows([]);
    }
  }, [userId]);

  useEffect(() => { load(); }, [load]);

  const remove = async (year: number) => {
    if (busy) return;
    setBusy(true);
    try {
      const res = await apiClient.put(`/admin/users/${userId}/vacation-supplements/${year}`, { days: 0, note: null });
      toast.success(`Ergänzter Urlaub ${year} entfernt`);
      const after = (res?.data?.warnings as StatutoryVacationWarning[] | undefined) ?? [];
      const rest = after.find((w) => w.year === year);
      if (rest) toast.warning(vacationMinimumToastText(rest)); // R4-C-05: kurzer Hinweis wie nach dem Anlegen
      showResponseWarning(toast, res?.data);
      setConfirmYear(null);
      onChanged(after);
      await load();
    } catch (error: unknown) {
      toast.error(getErrorMessage(error, 'Ergänzter Urlaub konnte nicht entfernt werden'));
    } finally {
      setBusy(false);
    }
  };

  const thisYear = new Date().getFullYear();
  const newYears = [thisYear, thisYear + 1].filter((y) => !(rows ?? []).some((r) => r.year === y));

  return (
    <div className="mt-4 border-t border-gray-200 pt-4" data-testid="vacation-supplement-list">
      <h4 className="text-sm font-medium text-gray-700 mb-1">Ergänzter Urlaub</h4>
      <p className="text-xs text-gray-500 mb-2">
        Zusätzliche Urlaubstage genau eines Jahres („Urlaub ergänzen“), ungekürzt zum Jahresanspruch.
        Abgeschlossene Jahre lassen sich nicht mehr ändern (dann den Übertrag anpassen).
      </p>
      {rows === null ? (
        <p className="text-sm text-gray-500">Lädt …</p>
      ) : rows.length === 0 ? (
        <p className="text-sm text-gray-500">Kein ergänzter Urlaub eingetragen.</p>
      ) : (
        <ul className="space-y-2">
          {rows.map((r) => (
            <li key={r.year} className="text-sm border border-gray-100 rounded-lg p-2">
              <div className="flex flex-wrap items-baseline gap-x-2">
                <span className="font-medium">{r.year}</span>
                <span>{formatFixedDe(r.days, 1)} Tage</span>
                {r.closed && <span className="text-xs text-gray-500">(Jahr abgeschlossen)</span>}
              </div>
              {r.note && <p className="text-gray-600">{r.note}</p>}
              {(r.updated_by_name || r.updated_at) && (
                <p className="text-xs text-gray-500">
                  Zuletzt geändert{r.updated_at ? ` am ${formatStamp(r.updated_at)}` : ''}
                  {r.updated_by_name ? ` von ${r.updated_by_name}` : ''}
                </p>
              )}
              {!r.closed && confirmYear !== r.year && (
                <div className="flex gap-2 mt-1">
                  <button type="button" onClick={() => onEdit({ year: r.year, days: r.days, note: r.note })}
                    className="px-2 py-1 border border-gray-300 rounded text-gray-700 hover:bg-gray-50"
                    aria-label={`Ergänzten Urlaub ${r.year} ändern`}>
                    Ändern
                  </button>
                  <button type="button" onClick={() => setConfirmYear(r.year)}
                    className="px-2 py-1 border border-red-200 rounded text-red-700 hover:bg-red-50"
                    aria-label={`Ergänzten Urlaub ${r.year} entfernen`}>
                    Entfernen
                  </button>
                </div>
              )}
              {confirmYear === r.year && (
                <div role="group" aria-label={`Entfernen ${r.year} bestätigen`} className="mt-1 p-2 bg-red-50 rounded">
                  <p className="text-red-800">
                    {formatFixedDe(r.days, 1)} ergänzte Tage für {r.year} entfernen? Der Jahresanspruch sinkt
                    entsprechend; bereits genommener Urlaub bleibt gebucht.
                  </p>
                  <div className="flex gap-2 mt-1">
                    <button type="button" disabled={busy} onClick={() => remove(r.year)}
                      className="px-2 py-1 bg-red-600 text-white rounded hover:bg-red-700 disabled:opacity-50">
                      Ja, entfernen
                    </button>
                    <button type="button" onClick={() => setConfirmYear(null)}
                      className="px-2 py-1 border border-gray-300 rounded text-gray-700 hover:bg-gray-50">
                      Abbrechen
                    </button>
                  </div>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {rows !== null && newYears.length > 0 && (
        <div className="flex flex-wrap gap-2 mt-2">
          {newYears.map((y) => (
            <button key={y} type="button" onClick={() => onEdit({ year: y, days: 0, note: null })}
              className="px-2 py-1 border border-gray-300 rounded text-sm text-gray-700 hover:bg-gray-50">
              Urlaub {y} ergänzen…
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
