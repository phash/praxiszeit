import { useEffect, useRef, useState } from 'react';
import { AlertTriangle, BookCheck } from 'lucide-react';
import apiClient from '../../api/client';
import DialogFocusTrap from '../../components/DialogFocusTrap';
import HandbookHint from '../../components/HandbookHint';
import VacationStartDialog from '../../components/VacationStartDialog';
import { useToast } from '../../contexts/ToastContext';
import { showResponseWarning } from '../../utils/arbzgWarnings';
import { getErrorMessage } from '../../utils/errorMessage';
import { formatIsoDateDe, pluralDe } from '../../utils/formatters';
import { yearClosingMessage, yearClosingYears } from '../../utils/yearClosingTexts';

interface YearClosingDialogProps {
  onClose: () => void;
  /** Nach erfolgreichem Abschluss (Jahresübersicht neu laden). */
  onCreated: () => void;
  /** Urlaub vor dem Start aus diesem Dialog heraus nachgetragen. */
  onVacationStartSaved?: () => void;
}

interface YearClosingPreview {
  year: number;
  is_open_year: boolean;
  manual_carryover_count: number;
  closing_carryover_count: number;
  /** Personen ohne Angabe zum Urlaub vor dem Start — ihr Rest ist sonst zu hoch. */
  vacation_start_open_count?: number;
  /** Zeiteinträge ohne Ende im Jahr — sie zählen im Übertrag 0 h. */
  open_entries?: { user_name: string; date: string; start_time: string }[];
  /** #627: offenes Vorjahr mit Daten — sein Rest ginge sonst nicht mit. */
  previous_year_open?: number | null;
}

/**
 * „Jahresabschluss erstellen": das Jahr wird hier ausdrücklich gewählt — ohne
 * Vorauswahl. Vorher galt das Jahr der Jahresübersicht (= laufendes Jahr); so
 * wurde im Frühjahr leicht das falsche Jahr abgeschlossen.
 */
export default function YearClosingDialog({ onClose, onCreated, onVacationStartSaved }: YearClosingDialogProps) {
  const toast = useToast();
  const [year, setYear] = useState<number | null>(null);
  const [preview, setPreview] = useState<YearClosingPreview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [vacationStartOpen, setVacationStartOpen] = useState(false);
  const yearSelect = useRef<HTMLSelectElement>(null);
  const busy = useRef(false);
  const seq = useRef(0);
  useEffect(() => () => { seq.current = -1; }, []);

  const loadPreview = async (next: number | null) => {
    setYear(next);
    setPreview(null);
    setError(null);
    const mine = ++seq.current;
    if (next === null) return;
    try {
      const res = await apiClient.get(`/admin/year-closing/${next}/preview`);
      if (mine === seq.current) setPreview(res.data);
    } catch (e: unknown) {
      if (mine === seq.current) setError(getErrorMessage(e, 'Jahresabschluss nicht möglich'));
    }
  };

  // Nur die Vorschau des gewählten Jahres zählt — nie eine verspätete Antwort.
  const ready = preview !== null && preview.year === year;
  const previousYearOpen = ready ? preview.previous_year_open ?? null : null;
  const openEntries = ready ? preview.open_entries ?? [] : [];
  const vacationStartCount = ready ? preview.vacation_start_open_count ?? 0 : 0;

  const vacationStartSaved = async () => {
    onVacationStartSaved?.();
    await loadPreview(year);
    yearSelect.current?.focus(); // der Knopf „Zuerst Urlaub nachtragen“ ist weg
  };

  const submit = async () => {
    if (!ready || busy.current) return;
    busy.current = true;
    setSubmitting(true);
    setError(null);
    try {
      const res = await apiClient.post(
        `/admin/year-closing/${preview.year}`,
        null,
        preview.is_open_year ? { params: { confirm_open_year: true } } : undefined,
      );
      const count = res.data?.employees?.length || 0;
      toast.success(`Jahresabschluss ${preview.year} erstellt: ${count} Mitarbeiter übernommen nach ${preview.year + 1}`);
      showResponseWarning(toast, res?.data); // Einträge ohne Ende, Betriebsferien neu aufgeteilt (R3-B2-01)
      onCreated();
      onClose();
    } catch (e: unknown) {
      // Dialog bleibt offen: z. B. offene Anträge für das Jahr (409).
      setError(getErrorMessage(e, 'Fehler beim Jahresabschluss'));
    } finally {
      busy.current = false;
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div
        className="absolute inset-0 bg-black/50"
        onClick={(e) => { if (e.detail <= 1 && !submitting) onClose(); }}
        aria-hidden="true"
      />
      <DialogFocusTrap
        focusTrapOptions={{ escapeDeactivates: () => !busy.current, onDeactivate: onClose, allowOutsideClick: true }}
      >
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="year-closing-title"
          className="relative bg-white rounded-xl shadow-2xl max-w-md w-full max-h-[90vh] overflow-y-auto p-6"
        >
          <h3 id="year-closing-title" className="text-lg font-semibold text-gray-900">
            Jahresabschluss erstellen
          </h3>
          <div className="mt-4">
            <div className="flex items-center gap-1 mb-1">
              <label htmlFor="year-closing-year" className="block text-sm font-medium text-gray-700">
                Welches Jahr abschließen?
              </label>
              <HandbookHint hintId="admin-year-closing" />
            </div>
            <select
              id="year-closing-year"
              ref={yearSelect}
              value={year ?? ''}
              disabled={submitting}
              onChange={(e) => loadPreview(e.target.value ? Number(e.target.value) : null)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg bg-white focus:ring-2 focus:ring-primary"
            >
              <option value="">Bitte Jahr wählen</option>
              {yearClosingYears(new Date().getFullYear()).map((y) => (
                <option key={y.year} value={y.year}>{y.label}</option>
              ))}
            </select>
          </div>
          <div id="year-closing-text" aria-live="polite" className="mt-4 text-sm text-gray-700 whitespace-pre-line">
            {ready && yearClosingMessage(preview)}
            {year !== null && !ready && !error && 'Prüfe das Jahr …'}
          </div>
          <div aria-live="polite">
            {previousYearOpen !== null && (
              <div className="mt-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
                <p className="flex items-start gap-2 font-semibold">
                  <AlertTriangle size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
                  {`Bitte zuerst ${previousYearOpen} abschließen`}
                </p>
                <p className="mt-1">
                  {`${previousYearOpen} ist noch offen. Ohne diesen Abschluss fehlt der Resturlaub aus ${previousYearOpen} im Übertrag nach ${previousYearOpen + 2}.`}
                </p>
              </div>
            )}
            {vacationStartCount > 0 && (
              <div className="mt-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
                <p className="flex items-start gap-2 font-semibold">
                  <AlertTriangle size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
                  {`Bei ${pluralDe(vacationStartCount, 'Person', 'Personen')} fehlt der Urlaub vor dem Start ${year}`}
                </p>
                <p className="mt-1">
                  Ihr Resturlaub ist sonst zu hoch und geht so ins Folgejahr über.
                </p>
                <button
                  type="button"
                  onClick={() => setVacationStartOpen(true)}
                  disabled={submitting}
                  className="mt-2 rounded-lg border border-amber-300 bg-white px-3 py-1.5 font-medium text-amber-900 hover:bg-amber-100 disabled:opacity-50"
                >
                  Zuerst Urlaub nachtragen
                </button>
              </div>
            )}
            {openEntries.length > 0 && (
              <div className="mt-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
                <p className="flex items-start gap-2 font-semibold">
                  <AlertTriangle size={18} className="mt-0.5 shrink-0" aria-hidden="true" />
                  {`${pluralDe(openEntries.length, 'Zeiteintrag', 'Zeiteinträge')} ohne Ende in ${year}`}
                </p>
                <p className="mt-1">
                  Bitte zuerst ausstempeln oder das Ende nachtragen. Ohne Ende zählen diese Einträge im Übertrag mit 0 Stunden.
                </p>
                <ul className="mt-2 list-disc pl-5">
                  {openEntries.map((e) => (
                    <li key={`${e.user_name}-${e.date}-${e.start_time}`}>
                      {`${e.user_name}: ${formatIsoDateDe(e.date)} ab ${e.start_time}`}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
          {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
          <div className="mt-6 flex flex-wrap justify-end gap-3">
            <button
              type="button"
              onClick={onClose}
              disabled={submitting}
              className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 disabled:opacity-50"
            >
              Abbrechen
            </button>
            <button
              type="button"
              onClick={submit}
              disabled={!ready || submitting}
              className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-white rounded-lg bg-amber-700 hover:bg-amber-800 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <BookCheck size={18} aria-hidden="true" />
              {ready ? `Jahresabschluss ${year} erstellen` : 'Jahresabschluss erstellen'}
            </button>
          </div>
        </div>
      </DialogFocusTrap>
      {vacationStartOpen && year !== null && (
        <VacationStartDialog
          year={year}
          onClose={() => setVacationStartOpen(false)}
          onSaved={() => { void vacationStartSaved(); }}
        />
      )}
    </div>
  );
}
