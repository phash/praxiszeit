import type { ReactNode } from 'react';
import type {
  ChangeRequestPreview, OvertimePreview, RequestImpact, VacationPreviewYear, VacationRequestPreview,
} from '../api/requestPreview';
import { absenceTypeLabel } from '../constants/absenceTypes';
import { formatClockTime, formatDayCount, formatHoursHM, formatIsoDateDe } from '../utils/formatters';
import {
  countedDatesText, formatSignedDays, formatSignedHours, impactHeadline,
} from '../utils/requestImpactTexts';

/** Eine Zahlenliste: links die Bedeutung, rechts der Wert; die letzte Zeile ist das Ergebnis. */
function FigureList({ title, rows }: { title: string; rows: { label: string; value: string; negative?: boolean }[] }) {
  return (
    <section className="rounded-lg border border-gray-200 p-3">
      <h4 className="text-sm font-semibold text-gray-800 mb-1">{title}</h4>
      <dl className="text-sm">
        {rows.map((row, i) => {
          const last = i === rows.length - 1;
          return (
            <div
              key={row.label}
              className={`flex justify-between gap-3 py-0.5 ${last ? 'mt-1 border-t border-gray-200 pt-1 font-semibold' : ''}`}
            >
              <dt className="text-gray-600">{row.label}</dt>
              <dd className={`whitespace-nowrap ${row.negative ? 'text-red-600' : 'text-gray-900'}`}>{row.value}</dd>
            </div>
          );
        })}
      </dl>
    </section>
  );
}

const minusDays = (days: number) => formatSignedDays(days === 0 ? 0 : -days);

function VacationYear({ y }: { y: VacationPreviewYear }) {
  const rows = [{ label: 'Urlaubskonto jetzt', value: formatSignedDays(y.remaining) }];
  if (y.provisional_carryover !== 0) {
    rows.push({ label: `voraussichtlich aus ${y.year - 1}`, value: formatSignedDays(y.provisional_carryover) });
  }
  if (y.reserved_for_next_year > 0) {
    rows.push({ label: `schon für ${y.year + 1} verplant`, value: minusDays(y.reserved_for_next_year) });
  }
  // #314: `available` enthält Schließtage, die Überstundenausgleich werden können. Sie zählen
  // mindestens 0,5 Tage; was darunter liegt, ist die Rundung der vier Werte.
  const closureDays = y.available - y.remaining - y.provisional_carryover + y.reserved_for_next_year;
  if (Math.abs(closureDays) > 0.25) {
    rows.push({
      label: closureDays > 0 ? 'aus Betriebsferien frei' : 'für Betriebsferien nötig',
      value: formatSignedDays(Math.round(closureDays * 10) / 10),
    });
  }
  if (y.available !== y.remaining) {
    rows.push({ label: 'Verfügbar', value: formatSignedDays(y.available) });
  }
  if (y.pending_other !== 0) {
    rows.push({ label: 'andere offene Anträge', value: minusDays(y.pending_other) });
  }
  rows.push({
    label: y.from_previous_year > 0
      ? `dieser Antrag (davon ${formatDayCount(y.from_previous_year)} aus ${y.year - 1})`
      : 'dieser Antrag',
    value: minusDays(y.cost),
  });
  const result = { label: 'Danach verplanbar', value: formatSignedDays(y.plannable_after), negative: y.plannable_after < 0 };
  return <FigureList title={`Urlaub ${y.year}`} rows={[...rows, result]} />;
}

function OvertimeFigures({ o }: { o: OvertimePreview }) {
  const rows = [{ label: 'Konto jetzt', value: formatSignedHours(o.balance) }];
  if (o.planned !== 0) rows.push({ label: 'schon geplanter Ausgleich', value: formatSignedHours(o.planned) });
  if (o.pending !== 0) rows.push({ label: 'andere offene Anträge', value: formatSignedHours(o.pending) });
  rows.push({ label: 'dieser Antrag', value: formatSignedHours(o.this_request) });
  const result = { label: 'Danach', value: formatSignedHours(o.balance_after), negative: o.balance_after < 0 };
  return <FigureList title="Überstundenkonto" rows={[...rows, result]} />;
}

function VacationFigures({ p }: { p: VacationRequestPreview }) {
  return (
    <>
      {p.counted_dates.length > 0 && (
        <p className="text-sm text-gray-700">
          {`Gezählt: ${formatDayCount(p.days)} (${countedDatesText(p.counted_dates)})`}
        </p>
      )}
      {p.years.map((y) => <VacationYear key={y.year} y={y} />)}
      {p.closure_conversion.length > 0 && (
        <p className="text-sm text-gray-700">
          Damit der Urlaub reicht, werden diese Betriebsferien-Tage zu Überstundenausgleich:{' '}
          {p.closure_conversion.map((c) => `${formatIsoDateDe(c.date)} (${formatHoursHM(c.hours)} h)`).join(', ')}.
        </p>
      )}
      {p.overtime && <OvertimeFigures o={p.overtime} />}
    </>
  );
}

const absenceName = (type: string | null) => (type ? absenceTypeLabel(type) : 'keine');

function ChangeFigures({ p }: { p: ChangeRequestPreview }) {
  const rows: { key: string; label: string; before: string; after: string }[] = [];
  for (const d of p.days) {
    const date = formatIsoDateDe(d.date);
    rows.push({ key: `${d.date}-ist`, label: `Ist am ${date}`, before: `${formatHoursHM(d.actual_before)} h`, after: `${formatHoursHM(d.actual_after)} h` });
    if (d.absence_before !== d.absence_after) {
      rows.push({ key: `${d.date}-abw`, label: `Abwesenheit am ${date}`, before: absenceName(d.absence_before), after: absenceName(d.absence_after) });
    }
  }
  if (p.overtime) {
    rows.push({ key: 'konto', label: 'Überstundenkonto', before: formatSignedHours(p.overtime.before), after: formatSignedHours(p.overtime.after) });
  }
  for (const v of p.vacation) {
    rows.push({ key: `urlaub-${v.year}`, label: `Urlaub ${v.year}`, before: formatSignedDays(v.before), after: formatSignedDays(v.after) });
  }
  return (
    <>
      {rows.length > 0 && (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-gray-600">
              <td></td>
              <th scope="col" className="py-1 pl-2 font-medium text-right">Vorher</th>
              <th scope="col" className="py-1 pl-2 font-medium text-right">Danach</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.key} className="border-t border-gray-200 text-gray-900">
                <th scope="row" className="py-1 text-left font-normal text-gray-600">{r.label}</th>
                <td className="py-1 pl-2 text-right">{r.before}</td>
                <td className="py-1 pl-2 text-right font-semibold">{r.after}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {p.removed_time_entries.length > 0 && (
        <div className="text-sm text-gray-700">
          <p>Diese Zeiteinträge werden dabei gelöscht:</p>
          <ul className="list-disc pl-5">
            {p.removed_time_entries.map((e) => (
              <li key={`${e.date}-${e.start_time}`}>
                {`${formatIsoDateDe(e.date)}, ${formatClockTime(e.start_time)}–${formatClockTime(e.end_time, 'offen')}`}
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

function Notice({ tone, children }: { tone: 'red' | 'amber'; children: ReactNode }) {
  const colors = tone === 'red'
    ? 'bg-red-50 border-red-200 text-red-800'
    : 'bg-amber-50 border-amber-200 text-amber-900';
  return <div className={`rounded-lg border p-3 text-sm ${colors}`}>{children}</div>;
}

/**
 * #628: Auswirkung eines Antrags — zuerst ein Satz mit dem Ergebnis, darunter
 * die Zahlen. Alle Werte rechnet der Server (`…/preview`).
 */
export default function RequestImpactSummary({ impact }: { impact: RequestImpact }) {
  const { approval_blocker: blocker, warnings } = impact.preview;
  return (
    <div className="space-y-3">
      {blocker
        ? <Notice tone="red"><p className="font-semibold">Kann so nicht genehmigt werden: {blocker}</p></Notice>
        : <p className="text-base font-semibold text-gray-900">{impactHeadline(impact)}</p>}
      {impact.kind === 'vacation'
        ? <VacationFigures p={impact.preview} />
        : <ChangeFigures p={impact.preview} />}
      {warnings.length > 0 && (
        <Notice tone="amber">
          <ul className="space-y-1">
            {/* Ein vorangestelltes Kürzel (`REST_TIME_WARNING: …`) ist nichts für die Anzeige. */}
            {warnings.map((w) => <li key={w}>{w.replace(/^[A-Z][A-Z0-9_]+:\s*/, '')}</li>)}
          </ul>
        </Notice>
      )}
    </div>
  );
}
