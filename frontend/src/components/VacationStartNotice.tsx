import { useCallback, useEffect, useRef, useState } from 'react';
import { CalendarClock } from 'lucide-react';
import apiClient from '../api/client';
import { closedYearText, vacationStartHintText, type VacationStartYear } from '../utils/vacationStart';
import VacationStartDialog from './VacationStartDialog';

interface Props {
  /** Nur Auslöser: jede Änderung lädt den Stand neu. */
  refreshKey?: unknown;
  /** Nach dem Speichern im Dialog (Resturlaub der Seite neu laden). */
  onSaved?: () => void;
  /** Vorjahr mit Daten, das noch nicht abgeschlossen ist (null = keines). */
  onPreviousYearOpen?: (year: number | null) => void;
}

/**
 * Hinweis für Praxen, die mitten im Jahr mit PraxisZeit begonnen haben: Bei wem
 * fehlt noch, wie viel Urlaub vor dem Start genommen wurde? Bleibt ohne
 * Schließen-Knopf stehen, bis alle beantwortet sind; ohne offene Personen
 * erscheint nichts.
 */
export default function VacationStartNotice({ refreshKey, onSaved, onPreviousYearOpen }: Props) {
  const [years, setYears] = useState<VacationStartYear[]>([]);
  const [dialogYear, setDialogYear] = useState<number | null>(null);
  const seq = useRef(0);

  const load = useCallback(async (): Promise<VacationStartYear[] | null> => {
    const mine = ++seq.current;
    try {
      const res = await apiClient.get('/admin/vacation-start/status');
      if (mine !== seq.current) return null;
      const next: VacationStartYear[] = Array.isArray(res?.data?.years) ? res.data.years : [];
      const open = next.filter((y) => y.open_count > 0);
      setYears(open);
      onPreviousYearOpen?.(res?.data?.previous_year_open ?? null);
      return open;
    } catch {
      return null; // Hinweis ist Beiwerk: die Seite meldet ihre eigenen Ladefehler
    }
  }, [onPreviousYearOpen]);

  useEffect(() => { void load(); }, [load, refreshKey]);
  useEffect(() => () => { seq.current = -1; }, []);

  const handleSaved = async () => {
    onSaved?.();
    const open = await load();
    // Mit dem Hinweis verschwindet der Knopf, auf den der Fokus zurückging.
    if (open?.length === 0) document.getElementById('main-content')?.focus({ preventScroll: true });
  };

  return (
    <>
      {years.length > 0 && (
        <section
          aria-labelledby="vacation-start-title"
          className="mb-8 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"
        >
          <h2 id="vacation-start-title" className="flex items-center gap-2 text-base font-semibold">
            <CalendarClock size={18} className="shrink-0" aria-hidden="true" />
            PraxisZeit kennt den Urlaub vor dem Start nicht
          </h2>
          {years.map((y) => (
            <div key={y.year} className="mt-2 flex flex-col gap-2 sm:flex-row sm:items-start sm:gap-4">
              <div className="flex-1">
                <p>{vacationStartHintText(y.year, y.open_count)}</p>
                {y.closed && <p className="mt-1">{closedYearText(y.year)}</p>}
              </div>
              <button
                type="button"
                onClick={() => setDialogYear(y.year)}
                className="shrink-0 rounded-lg bg-amber-700 px-4 py-2 font-medium text-white transition hover:bg-amber-800"
              >
                {years.length > 1 ? `Urlaub ${y.year} nachtragen` : 'Urlaub nachtragen'}
              </button>
            </div>
          ))}
        </section>
      )}
      {dialogYear !== null && (
        <VacationStartDialog
          year={dialogYear}
          onClose={() => setDialogYear(null)}
          onSaved={() => { void handleSaved(); }}
        />
      )}
    </>
  );
}
