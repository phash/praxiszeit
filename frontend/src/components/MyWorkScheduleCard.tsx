import { useEffect, useState } from 'react';
import { Clock } from 'lucide-react';
import apiClient from '../api/client';
import { deHoursExact, formatHoursHM } from '../utils/formatters';
import { WEEKDAY_LABELS, formatWeekBlocks, isLegacyWeek } from '../utils/workBlocks';
import type { WeekBlocks } from '../types/workBlocks';
import type { RotationDisplay } from '../types/rotation';
import RotationWeeksList from './RotationWeeksList';

/**
 * Spec 2026-10-08, Abschnitt 14 / E67: „Meine Arbeitszeit" — die heute gültigen
 * Arbeitszeit-Blöcke je Wochentag mit Tagessoll und der Verlauf mit
 * Wirkungsdaten. Datumsaufgelöst vom Server (`GET /auth/me/work-schedule`);
 * der Verwaltungsfreitext steht bewusst nicht hier (P12, Art.-15-Export).
 *
 * Modus (Review Task 10): Im #377-Fix-Modus sind die Tageswerte nur geplante
 * Anwesenheit — „geplant" statt „Tagessoll", das Soll ist die feste
 * Monatsarbeitszeit (wie die Spalte „Geplant" im Monatsjournal, #463). Ohne
 * Stundenzählung (#191) gibt es weder Tagessoll noch Kappung (E35/E63).
 */
interface Snapshot {
  blocks: WeekBlocks | null;
  day_targets: number[];
  weekly_hours: number;
  /** #613: Wechsel alle N Wochen — `blocks`/`day_targets` sind dann die der
   * laufenden Zykluswoche, `weekly_hours` das Mittel. */
  rotation?: RotationDisplay | null;
}

function historyPrefix(h: { effective_from: string; effective_until: string | null }): string {
  return `ab ${deDate(h.effective_from)}${h.effective_until ? ` bis ${deDate(h.effective_until)}` : ''}: `;
}

/** #613: Verlaufszeile im Wechsel — „im Wechsel über 2 Wochen (Woche 1 34,0 h, Woche 2 26,0 h)". */
function rotationSummary(rot: RotationDisplay): string {
  const weeks = rot.weeks.map((w, k) => `Woche ${k + 1} ${deHoursExact(w.weekly_hours)} h`).join(', ');
  return `im Wechsel über ${rot.weeks.length} Wochen (${weeks})`;
}

interface WorkSchedule {
  today: Snapshot & { date: string };
  history: (Snapshot & { effective_from: string; effective_until: string | null })[];
  track_hours: boolean;
  fixed_monthly_hours: number | null;
}

function deDate(iso: string): string {
  const [y, m, d] = iso.split('-');
  return `${d}.${m}.${y}`;
}

export default function MyWorkScheduleCard() {
  const [data, setData] = useState<WorkSchedule | null>(null);

  useEffect(() => {
    let cancelled = false;
    apiClient
      .get('/auth/me/work-schedule')
      .then((res) => {
        if (!cancelled) setData(res.data);
      })
      .catch(() => { /* Karte entfällt — nicht kritisch */ });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!data) return null;
  const today = data.today;
  const untracked = data.track_hours === false;
  const fixedMonthlyHours = untracked ? null : (data.fixed_monthly_hours ?? null);
  const dayLabel = fixedMonthlyHours != null ? 'geplant' : 'Tagessoll';
  const rotation = today.rotation ?? null;
  const rotationWeeks = rotation?.weeks.length ?? 0;

  return (
    <div className="bg-white rounded-xl shadow-sm p-6">
      <div className="flex items-center gap-2 mb-3">
        <Clock size={18} className="text-primary" />
        <h2 className="text-lg font-semibold text-gray-900">Meine Arbeitszeit</h2>
      </div>
      {rotation && (
        <p className="text-sm font-medium text-gray-800 mb-1">
          {`Im Wechsel über ${rotationWeeks} Wochen – diese Woche: Woche ${rotation.current_week + 1} von ${rotationWeeks}`}
        </p>
      )}
      <ul className="text-sm text-gray-700 space-y-1" aria-label="Arbeitszeit heute">
        {WEEKDAY_LABELS.map((label, i) => {
          const day = today.blocks?.[i];
          const spans = day && day.blocks.length > 0
            ? day.blocks.map((b) => `${b.start}–${b.end}`).join(' + ')
            : '–';
          const pause = day?.pause_minutes ? ` (Pause ${day.pause_minutes} Min)` : '';
          const target = untracked ? '' : ` · ${dayLabel} ${formatHoursHM(today.day_targets[i] ?? 0)} h`;
          return (
            <li key={label}>
              {`${label} ${spans}${pause}${target}`}
            </li>
          );
        })}
      </ul>
      {fixedMonthlyHours != null ? (
        <>
          <p className="text-sm text-gray-500 mt-2">{`Feste Monatsarbeitszeit: ${formatHoursHM(fixedMonthlyHours)} h`}</p>
          <p className="text-xs text-gray-500 mt-1">
            Die Tageswerte sind geplante Anwesenheit, kein Tagessoll; Ihr Soll ist die feste Monatsarbeitszeit.
          </p>
        </>
      ) : (
        // Gesamtreview PR2 (Fund 7): Wochenstunden mit Dezimalkomma wie überall
        // (#415-Text „20,0 Std/Woche", WorkingHoursModal, Dashboard-Hinweis, der
        // hierher verlinkt); die Tageswerte bleiben H:MM.
        <p className="text-sm text-gray-500 mt-2">
          {rotation
            ? `Wochenstunden: Ø ${deHoursExact(today.weekly_hours)} (diese Woche ${
              deHoursExact(rotation.weeks[rotation.current_week]?.weekly_hours ?? 0)})`
            : `Wochenstunden: ${deHoursExact(today.weekly_hours)}`}
        </p>
      )}
      {rotation && (
        <div className="mt-3">
          <h3 className="text-sm font-semibold text-gray-700 mb-1">Wochen im Wechsel</h3>
          <RotationWeeksList
            rotation={rotation}
            currentWeek={rotation.current_week}
            unit={fixedMonthlyHours != null ? 'h geplant' : 'h'}
            className="text-sm text-gray-600"
          />
        </div>
      )}
      {untracked ? (
        <p className="text-xs text-gray-500 mt-1">
          {/* E35/E63: ohne Stundenzählung weder Soll noch Kappung — auch nicht durch Blöcke. */}
          Ohne Stundenzählung: kein Tagessoll; die Arbeitszeit-Blöcke begrenzen die Anrechnung nicht.
        </p>
      ) : isLegacyWeek(today.blocks) && (
        <p className="text-xs text-gray-500 mt-1">
          {/* E10/E18: ein Altfenster kappt nur; das Tagessoll kommt — je nach Modus —
              aus den Wochenstunden oder den Tageswerten, nie aus diesen Zeiten. */}
          Diese Zeiten begrenzen nur die Anrechnung der erfassten Zeit; das Tagessoll wird nicht aus ihnen berechnet.
        </p>
      )}
      {data.history.length > 0 && (
        <div className="mt-4">
          <h3 className="text-sm font-semibold text-gray-700 mb-1">Verlauf</h3>
          <ul className="text-sm text-gray-600 space-y-1" aria-label="Verlauf der Arbeitszeit">
            {data.history.map((h) => (
              <li key={h.effective_from}>
                {h.rotation
                  ? `${historyPrefix(h)}${rotationSummary(h.rotation)} · Ø ${deHoursExact(h.weekly_hours)} Std/Woche`
                  : `ab ${deDate(h.effective_from)}${h.effective_until ? ` bis ${deDate(h.effective_until)}` : ''}: `
                  + `${formatWeekBlocks(h.blocks) ?? 'keine Arbeitszeit-Blöcke'} · ${deHoursExact(h.weekly_hours)} Std/Woche`}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
