import { useEffect, useRef, useState } from 'react';
import { Save } from 'lucide-react';
import apiClient from '../api/client';
import { useToast } from '../contexts/ToastContext';
import { getErrorMessage } from '../utils/errorMessage';

export const CARRYOVER_DEADLINE_KEY = 'vacation_carryover_deadline_default';
/** Sprungmarke für den Verweis aus dem Admin-Dashboard („Frist einstellen“). */
export const CARRYOVER_DEADLINE_ANCHOR = 'resturlaub-frist';

const MONTHS = [
  'März', 'April', 'Mai', 'Juni', 'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember',
].map((label, i) => ({ month: i + 3, label }));

/** Wählbare Tage: der Server lehnt Fristen vor dem 31.03. ab. */
function daysOf(month: number): number[] {
  if (month === 3) return [31];
  const count = [4, 6, 9, 11].includes(month) ? 30 : 31;
  return Array.from({ length: count }, (_, i) => i + 1);
}

/** 'MM-TT' → Auswahl; leer oder unlesbar = keine Frist. */
function parse(value: string): { month: number; day: number } | null {
  const m = /^(\d{2})-(\d{2})$/.exec(value);
  if (!m) return null;
  const [month, day] = [Number(m[1]), Number(m[2])];
  return month >= 3 && month <= 12 && daysOf(month).includes(day) ? { month, day } : null;
}

const pad = (n: number) => String(n).padStart(2, '0');

/**
 * #627: Frist der Praxis für Resturlaub aus dem Vorjahr. Nur ein Hinweis —
 * PraxisZeit streicht keinen Urlaub. Leer = keine Frist (Vorgabe).
 */
export default function CarryoverDeadlineCard({ initialValue }: { initialValue: string }) {
  const toast = useToast();
  const initial = parse(initialValue);
  const [enabled, setEnabled] = useState(initial !== null);
  const [month, setMonth] = useState(initial?.month ?? 3);
  const [day, setDay] = useState(initial?.day ?? 31);
  const [saved, setSaved] = useState(initialValue);
  const [saving, setSaving] = useState(false);
  const card = useRef<HTMLDivElement>(null);

  // Die Karte erscheint erst nach dem Laden der Einstellungen — der Browser
  // springt dann nicht mehr selbst zur Marke.
  useEffect(() => {
    if (window.location.hash === `#${CARRYOVER_DEADLINE_ANCHOR}`) card.current?.scrollIntoView?.();
  }, []);

  const value = enabled ? `${pad(month)}-${pad(day)}` : '';
  const days = daysOf(month);

  const changeMonth = (next: number) => {
    const allowed = daysOf(next);
    setMonth(next);
    setDay(allowed.includes(day) ? day : allowed[allowed.length - 1]);
  };

  const save = async () => {
    setSaving(true);
    try {
      await apiClient.put(`/admin/settings/${CARRYOVER_DEADLINE_KEY}`, { value });
      setSaved(value);
      toast.success('Frist für Resturlaub gespeichert.');
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const selectClass = 'px-3 py-2 border border-gray-300 rounded-lg bg-white focus:ring-2 focus:ring-primary';

  return (
    <div ref={card} id={CARRYOVER_DEADLINE_ANCHOR} className="bg-white rounded-xl shadow-sm p-6 scroll-mt-20">
      <h2 className="text-lg font-semibold text-gray-900 mb-4">Resturlaub aus dem Vorjahr</h2>
      <p className="text-sm text-gray-500 mb-4">
        Bis zu diesem Tag soll Urlaub aus dem Vorjahr genommen sein. PraxisZeit weist darauf hin,{' '}
        <strong>streicht aber keine Tage</strong>. Ohne Frist (Vorgabe) steht der Hinweis das ganze Jahr.
      </p>
      <p className="text-sm text-gray-500 mb-4">
        Bei langer Krankheit, Mutterschutz und Elternzeit gelten längere Fristen. Tragen Sie dort das Datum
        bei der Person ein: Benutzerverwaltung → Bearbeiten → „Resturlaub nehmen bis“.
      </p>
      <div className="flex items-center justify-between gap-4 max-w-sm">
        <label htmlFor="carryover-deadline-toggle" className="text-sm font-medium text-gray-700">
          Frist für Resturlaub aus dem Vorjahr
        </label>
        <button
          id="carryover-deadline-toggle"
          type="button"
          role="switch"
          aria-checked={enabled}
          onClick={() => setEnabled(!enabled)}
          className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors ${
            enabled ? 'bg-primary' : 'bg-gray-300'
          }`}
        >
          <span
            className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${
              enabled ? 'translate-x-6' : 'translate-x-1'
            }`}
          />
        </button>
      </div>
      {enabled && (
        <div className="mt-4 flex flex-wrap items-center gap-2 text-sm text-gray-700">
          <select
            aria-label="Tag der Frist"
            value={day}
            onChange={(e) => setDay(Number(e.target.value))}
            className={selectClass}
          >
            {days.map((d) => <option key={d} value={d}>{`${d}.`}</option>)}
          </select>
          <select
            aria-label="Monat der Frist"
            value={month}
            onChange={(e) => changeMonth(Number(e.target.value))}
            className={selectClass}
          >
            {MONTHS.map((m) => <option key={m.month} value={m.month}>{m.label}</option>)}
          </select>
          <span>des Folgejahres (frühestens 31. März)</span>
        </div>
      )}
      <div className="mt-4">
        <button
          type="button"
          onClick={save}
          disabled={saving || value === saved}
          className="flex items-center gap-2 px-4 py-2 bg-primary text-white rounded-lg hover:bg-primary-dark disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
        >
          <Save size={16} aria-hidden="true" />
          Speichern
        </button>
      </div>
    </div>
  );
}
