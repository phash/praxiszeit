// Plan 2026-11-21 Task 6: Auswahl der Einträge, die beim Speichern einer
// Arbeitszeit-Änderung anerkannt werden. Reine Funktionen — der Dialog hält
// nur den Zustand. Grundlage ist die Vorschau OHNE Anerkennen: `old_net`/
// `new_net` und die Kennzeichen beschreiben die Neukappung, nicht das Ergebnis
// nach dem Anerkennen. So bleibt die Liste stehen, während Häkchen gesetzt werden.
import { formatHoursHM } from '../../../utils/formatters';
import type { AbsenceCreditReduction, TimeEntryChange } from './workingHoursTypes';
import { weekdayShortDate } from './workingHoursTexts';

/** Einträge, die durch die Änderung angerechnete Zeit verlieren. */
export function losingEntries(changes: TimeEntryChange[]): TimeEntryChange[] {
  return changes.filter((c) => c.new_net < c.old_net);
}

/** Vorauswahl (Spec 6.2): verlierende, anerkennbare Einträge an einem Werktag
 * ohne Block oder an einem Tag, den der alte Vertrag gar nicht kappte. Ein
 * Randschnitt an einem schon bestehenden Block bleibt abgewählt — das ist eine
 * echte Verkürzung. */
export function defaultSelection(changes: TimeEntryChange[]): Set<string> {
  return new Set(
    losingEntries(changes)
      .filter((c) => c.recognizable && (c.blockless_workday || c.newly_clamped))
      .map((c) => c.entry_id),
  );
}

/** „Alle auswählen": alle verlierenden, anerkennbaren Einträge (sortiert). */
export function recognizableLosingIds(changes: TimeEntryChange[]): string[] {
  return losingEntries(changes).filter((c) => c.recognizable).map((c) => c.entry_id).sort();
}

/** Auswahl auf die Einträge der (neuen) Vorschau einschränken — fehlende oder
 * nicht anerkennbare IDs fallen heraus. Sortiert, damit der Vorschau-Schlüssel
 * nicht von der Klickreihenfolge abhängt. */
export function pruneSelection(selected: Iterable<string>, changes: TimeEntryChange[]): string[] {
  const allowed = new Set(recognizableLosingIds(changes));
  return [...new Set(selected)].filter((id) => allowed.has(id)).sort();
}

/** #580: ein Misch-Tag (Abwesenheit + Eintrag), dessen Gutschrift stärker sinkt
 * als das Tagessoll — Summe je Tag und die anerkennbaren verlierenden Einträge
 * dieses Tages (deren Anerkennen hebt die Verkürzung auf, `old_kept_net_by_date`). */
export interface MixedDay {
  date: string;
  old_hours: number;
  new_hours: number;
  entryIds: string[];
}

/** #580: Misch-Tage aus `absence_credit_reductions`, nach Datum sortiert. */
export function mixedDays(
  changes: TimeEntryChange[], reductions: AbsenceCreditReduction[] | undefined,
): MixedDay[] {
  const byDate = new Map<string, MixedDay>();
  for (const r of reductions ?? []) {
    const date = r.date.slice(0, 10);
    const day = byDate.get(date) ?? { date, old_hours: 0, new_hours: 0, entryIds: [] };
    day.old_hours += r.old_hours;
    day.new_hours += r.new_hours;
    byDate.set(date, day);
  }
  for (const c of losingEntries(changes)) {
    const day = byDate.get(c.date.slice(0, 10));
    if (day && c.recognizable) day.entryIds.push(c.entry_id);
  }
  return [...byDate.values()].sort((a, b) => a.date.localeCompare(b.date));
}

const clock = (t: string | null) => (t ? t.slice(0, 5) : '–');

/** „Mi 07.10. · gestempelt 07:50–12:05 · bisher 4:15 h → neu 0:00 h" —
 * „gestempelt" = Rohstempel vor der Änderung (`raw_*`), sonst die angerechnete Zeit. */
export function recognizeRowText(c: TimeEntryChange): string {
  const start = c.raw_start ?? c.old_start;
  const end = c.raw_end ?? c.old_end;
  return `${weekdayShortDate(c.date)} · gestempelt ${clock(start)}–${clock(end)}`
    + ` · bisher ${formatHoursHM(c.old_net)} h → neu ${formatHoursHM(c.new_net)} h`;
}
