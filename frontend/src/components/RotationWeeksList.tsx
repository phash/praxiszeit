import type { Rotation } from '../types/rotation';
import { deHoursExact, formatBlocksTextOrPlan, sumHoursExact } from '../utils/formatters';

interface RotationWeeksListProps {
  rotation: Rotation;
  /** Zykluswoche, die gerade läuft (0-basiert) — `null`, wenn die Zeile nicht heute gilt. */
  currentWeek: number | null;
  /** „geplant" bei fester Monatsarbeitszeit (#377 2b). */
  unit?: string;
  /** Name der Liste (je Fläche eigener Name; nie „Wochen im Wechsel" — so heißt die Reiterliste). */
  label?: string;
  className?: string;
}

/**
 * #613: alle Zykluswochen eines Wechsels — Tagesstunden bzw. Blöcke und die
 * Wochensumme; die laufende Woche ist markiert („Woche 2 von 2 – diese Woche").
 * Für den Vertragsverlauf im Dialog und „Meine Arbeitszeit".
 */
export default function RotationWeeksList({
  rotation, currentWeek, unit = 'h', label = 'Wochen des Wechsels', className = '',
}: RotationWeeksListProps) {
  const n = rotation.weeks.length;
  return (
    <ul className={`space-y-0.5 ${className}`} aria-label={label}>
      {rotation.weeks.map((week, k) => {
        const isCurrent = currentWeek === k;
        const plan = formatBlocksTextOrPlan(week.blocks, week.hours);
        const label = isCurrent ? `Woche ${k + 1} von ${n} – diese Woche` : `Woche ${k + 1}`;
        return (
          <li key={k} aria-current={isCurrent ? 'true' : undefined} className={isCurrent ? 'font-semibold text-gray-900' : undefined}>
            {plan ? `${label}: ${plan} = ${deHoursExact(sumHoursExact(week.hours ?? []))} ${unit}` : `${label}: frei`}
          </li>
        );
      })}
    </ul>
  );
}
