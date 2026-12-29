import type { ChangeRequestPreview, RequestImpact, VacationRequestPreview } from '../api/requestPreview';
import { formatDayCount, formatHoursHM, formatIsoDateDe } from './formatters';

/** Stunden mit Vorzeichen für Konten: „+4:00 h“, „−4:00 h“, „0:00 h“ (echtes Minuszeichen). */
export function formatSignedHours(hours: number): string {
  const text = formatHoursHM(Math.abs(hours));
  if (text === '0:00') return `${text} h`;
  return `${hours < 0 ? '−' : '+'}${text} h`;
}

/** Tage mit echtem Minuszeichen: „−1 Tag“. */
export function formatSignedDays(days: number): string {
  return days < 0 ? `−${formatDayCount(-days)}` : formatDayCount(days);
}

function yearSentence(year: number, days: number): string {
  if (days < 0) return `Danach ${days === -1 ? 'fehlt' : 'fehlen'} ${year} ${formatDayCount(-days)} Urlaub.`;
  if (days === 0) return `Danach ist ${year} kein Urlaubstag mehr verplanbar.`;
  return `Danach ${days === 1 ? 'ist' : 'sind'} ${year} noch ${formatDayCount(days)} verplanbar.`;
}

function accountSentence(hours: number, when = 'Danach'): string {
  const text = formatSignedHours(hours);
  return text.startsWith('−')
    ? `${when} ist Ihr Überstundenkonto mit ${text.slice(1)} im Minus.`
    : `${when} steht Ihr Überstundenkonto bei ${text}.`;
}

function vacationHeadline(p: VacationRequestPreview): string {
  const parts = p.years.map((y) => yearSentence(y.year, y.plannable_after));
  if (p.overtime) {
    // Der Endstand enthält auch schon geplante und andere beantragte Tage.
    const others = p.overtime.planned !== 0 || p.overtime.pending !== 0;
    parts.push(accountSentence(p.overtime.balance_after, others ? 'Nach allen geplanten und beantragten Tagen' : 'Danach'));
  }
  if (parts.length === 0) parts.push(`Der Antrag umfasst ${formatDayCount(p.days)} und kostet keinen Urlaub.`);
  return parts.join(' ');
}

function changeHeadline(p: ChangeRequestPreview): string {
  const parts = p.vacation
    .filter((v) => v.before !== v.after)
    .map((v) => v.after < 0
      ? `Danach ist Ihr Urlaubskonto ${v.year} mit ${formatDayCount(-v.after)} im Minus.`
      : `Danach haben Sie ${v.year} noch ${formatDayCount(v.after)} Urlaub.`);
  if (p.overtime) {
    const before = formatSignedHours(p.overtime.before);
    parts.push(before === formatSignedHours(p.overtime.after)
      ? `Ihr Überstundenkonto bleibt bei ${before}.`
      : accountSentence(p.overtime.after));
  }
  if (parts.length > 0) return parts.join(' ');
  const changed = p.days.filter((d) => formatHoursHM(d.actual_before) !== formatHoursHM(d.actual_after));
  if (changed.length === 0) return 'Ihre angerechneten Stunden ändern sich nicht.';
  return changed
    .map((d) => `Am ${formatIsoDateDe(d.date)} zählen danach ${formatHoursHM(d.actual_after)} h statt ${formatHoursHM(d.actual_before)} h.`)
    .join(' ');
}

/** Ein Satz mit dem Ergebnis, vor allen Zahlen. */
export function impactHeadline(impact: RequestImpact): string {
  return impact.kind === 'vacation' ? vacationHeadline(impact.preview) : changeHeadline(impact.preview);
}

/** Die gezählten Tage; lange Listen als Spanne. */
export function countedDatesText(dates: string[]): string {
  if (dates.length > 10) return `${formatIsoDateDe(dates[0])} bis ${formatIsoDateDe(dates[dates.length - 1])}`;
  return dates.map(formatIsoDateDe).join(', ');
}

/** „Urlaub, 28.12.2026 bis 29.12.2026“ — woran man den Antrag im Prüfschritt wiedererkennt. */
export function spanText(date: string, endDate?: string | null): string {
  return endDate && endDate !== date
    ? `${formatIsoDateDe(date)} bis ${formatIsoDateDe(endDate)}`
    : formatIsoDateDe(date);
}
