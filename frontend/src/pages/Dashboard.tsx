import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { stripWarningCode } from '../utils/arbzgWarnings';
import { format, parseISO, startOfMonth, endOfMonth, eachDayOfInterval, getDay, addMonths } from 'date-fns';
import { de } from 'date-fns/locale';
import { Link } from 'react-router-dom';
import apiClient from '../api/client';
import { TrendingUp, TrendingDown, Calendar, Clock, Palmtree, ChevronDown, ChevronUp, AlertTriangle } from 'lucide-react';
import { useToast } from '../contexts/ToastContext';
import { useUIStore } from '../stores/uiStore';
import { formatHoursHM } from '../utils/errorMessage';
import { deHoursExact, formatDayCount } from '../utils/formatters';
import {
  carryoverPendingText, openVacationDeadlineText, openVacationHeading, previousYearOpenText,
} from '../utils/openVacationTexts';
import StampWidget from '../components/StampWidget';
import HandbookHint from '../components/HandbookHint';
import ShiftTodayCard from '../components/ShiftTodayCard';
import ScheduleChangeNotices, { type ScheduleChangeNotice } from '../components/ScheduleChangeNotices';
import LoadingSpinner from '../components/LoadingSpinner';
import EmptyState from '../components/EmptyState';
import { useAuthStore } from '../stores/authStore';
import { trackHoursToday } from '../utils/contractToday';
import { ABSENCE_TYPE_LABELS } from '../constants/absenceTypes';
import { useTypeColorsStore, pickTextColor } from '../stores/typeColorsStore';
import { isInBlockGap, runningCreditedMinutes } from '../utils/workBlocks';
import type { TimeBlock } from '../types/workBlocks';

interface DashboardData {
  year: number;
  month: number;
  target_hours: number;
  actual_hours: number;
  balance: number;
  schedule_change_notices?: ScheduleChangeNotice[];  // Spec 14/P20
}

interface VacationAccount {
  year: number;
  budget_hours: number;
  budget_days: number;
  used_hours: number;
  used_days: number;
  remaining_hours: number;
  remaining_days: number;
  carryover_deadline?: string | null; // null = keine Frist (#627)
  has_carryover_warning?: boolean;
  taken_before_days?: number | null; // vor dem Start von PraxisZeit genommen, in used_days enthalten
  carryover_pending?: boolean;
  previous_year_open_days?: number | null;
  previous_year_deadline?: string | null;
}

interface OvertimeHistory {
  year: number;
  month: number;
  target: number;
  actual: number;
  balance: number;
  cumulative: number;
  paid_out_hours?: number; // „Stunden auszahlen“: in cumulative abgezogen
}

interface OvertimeAccount {
  current_balance: number;
  history: OvertimeHistory[];
  milog_warnings?: string[]; // #377 §2 Abs.2 MiLoG (self-scoped)
  future_comp_hours?: number; // #402: bereits feststehender künftiger Freizeitausgleich
  projected_year_end?: number | null; // #402: projizierter Saldo am 31.12. (null = kein künftiger Ausgleich)
}

// #500: eine ISO-Woche aus GET /dashboard/weekly-overview (älteste zuerst).
interface WeeklyOverviewRow {
  week_start: string; // Montag, YYYY-MM-DD
  week_end: string;
  iso_year: number;
  iso_week: number;
  target: number;
  actual: number;
  balance: number;
  cumulative: number;
  paid_out_hours?: number; // „Stunden auszahlen“: in dieser Woche abgezogen
}

type OverviewMode = 'month' | 'week';

/**
 * #500: Datumsspanne einer Woche, kompakt — steht unter „KW nn", damit die
 * Tabelle auch auf dem Smartphone ohne Querscrollen auskommt. Im laufenden Jahr
 * ohne Jahreszahl („05.–11.10.", über die Monatsgrenze „28.09.–04.10."), sonst
 * mit („22.–28.12.2025", über den Jahreswechsel „28.12.2026–03.01.2027").
 */
function weekRange(w: WeeklyOverviewRow, currentYear: number): string {
  const start = parseISO(w.week_start);
  const end = parseISO(w.week_end);
  const sameMonth = start.getMonth() === end.getMonth();
  if (start.getFullYear() !== end.getFullYear()) {
    return `${format(start, 'dd.MM.yyyy')}–${format(end, 'dd.MM.yyyy')}`;
  }
  const startStr = format(start, sameMonth ? 'dd.' : 'dd.MM.');
  const endStr = format(end, end.getFullYear() === currentYear ? 'dd.MM.' : 'dd.MM.yyyy');
  return `${startStr}–${endStr}`;
}

interface OverviewRow {
  key: string;
  label: ReactNode;
  target: number;
  actual: number;
  balance: number;
  cumulative: number;
  paidOut?: number;
}

// #500: Monat/Woche-Auswahl pro Browser merken (wie `adminDashboardViewMode`).
// Reine Komfortfunktion — ohne Storage (privates Fenster) gilt „Monat".
const OVERVIEW_MODE_KEY = 'dashboardOverviewViewMode';

function readOverviewMode(): OverviewMode {
  try {
    return localStorage.getItem(OVERVIEW_MODE_KEY) === 'week' ? 'week' : 'month';
  } catch {
    return 'month';
  }
}

interface YearlyAbsenceSummary {
  vacation_days: number;
  paid_leave_days?: number | null;
  sick_days?: number | null; // null = unter Impersonation maskiert (Art. 9)
  training_days: number;
  overtime_days: number;
  other_days?: number | null;
  total_days: number;
}

interface YtdOvertime {
  year: number;
  target_hours: number;
  actual_hours: number;
  overtime: number;
  carryover_hours: number;
  paid_out_hours?: number;
}

interface NextVacation {
  date: string;
  end_date?: string;
  days_until: number;
  // #476: "closure" = naechste Praxisschliessung (auch als Ueberstundenausgleich
  // gebucht). Fehlt bei aelteren Backends → Urlaub.
  kind?: 'vacation' | 'closure';
  closure_name?: string | null;
  started?: boolean; // Beginn liegt vor heute: „läuft“ statt „beginnt heute“
}

interface TeamAbsence {
  date: string;
  end_date?: string;
  user_first_name: string;
  user_last_name: string;
  user_color: string;
  type: 'vacation' | 'sick' | 'training' | 'overtime' | 'other';
  hours: number;
  note?: string;
}

const MONTH_NAMES = [
  'Januar', 'Februar', 'März', 'April', 'Mai', 'Juni',
  'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember',
];

interface RecentEntry {
  id: string;
  date: string;
  start_time: string;
  end_time: string | null;
  net_hours: number;
}

/** #493: so viele Einträge zeigt die Karte „Letzte Einträge". */
const RECENT_ENTRIES_LIMIT = 5;

/**
 * #493 (Gesamtreview B6): die neuesten Einträge UNABHÄNGIG von der Monatsgrenze.
 * Vorher `?month=<laufender Monat>` — am Monatsersten vor dem ersten Stempeln war
 * die Karte leer, am 2. stand dort ein einziger Eintrag. Ohne `month` sortiert
 * der Endpunkt absteigend (Datum, Beginn) und schneidet danach mit `limit` ab.
 */
const RECENT_ENTRIES_URL = `/time-entries?limit=${RECENT_ENTRIES_LIMIT}`;

/**
 * #493: die `n` neuesten Einträge, neueste zuerst. Sortiert selbst statt sich auf
 * die Reihenfolge der API-Antwort zu verlassen — das frühere `slice(-5).reverse()`
 * setzte eine aufsteigende Antwort voraus und zeigte so die fünf ÄLTESTEN
 * Einträge. ISO-Datum und `HH:MM:SS` sortieren lexikografisch korrekt.
 */
function newestEntries(entries: RecentEntry[], n = RECENT_ENTRIES_LIMIT): RecentEntry[] {
  return [...entries]
    .sort((a, b) => b.date.localeCompare(a.date) || (b.start_time ?? '').localeCompare(a.start_time ?? ''))
    .slice(0, n);
}

export default function Dashboard() {
  const toast = useToast();
  const { user } = useAuthStore();
  // #370: during read-only impersonation, hide the primary stamp CTA (the
  // backend middleware blocks the write anyway; this avoids a confusing 403).
  const isImpersonating = useAuthStore((s) => s.isImpersonating());
  // #157: Team-Kalender färbt nach Abwesenheits-TYP (konfigurierbar), nicht
  // mehr nach Mitarbeiter-Farbe.
  const absColors = useTypeColorsStore((s) => s.colors);
  const { openStampSheet, stampVersion, notifyStampChange } = useUIStore();
  // F011: Stundenzählung laut heute gültigem Vertrag (schedule_today).
  const trackHours = trackHoursToday(user) !== false;
  const [dashboardData, setDashboardData] = useState<DashboardData | null>(null);
  const [clockStatus, setClockStatusRaw] = useState<{
    is_clocked_in: boolean;
    elapsed_minutes?: number | null;
    current_entry?: { start_time: string; break_minutes?: number | null; credit_override?: boolean | null };
    today_net_minutes?: number; // #494: Tages-Ist inkl. abgeschlossener Einträge
    today_special_day_label?: string | null; // Teil B: z. B. „verkürzter Tag (max. 4 h)"
    today_target_hours?: number; // #494 F1: heute zu stempelnde Stunden (get_day_presence_target, 0 an freien Tagen)
    blocks_today?: TimeBlock[]; // Spec 2026-10-08 (14, E69)
    blockless_workday?: boolean; // Werktag ohne Blöcke → laufender Eintrag zählt 0
    grace_minutes?: number; // Puffer, mit dem clock_out kappen wird (E80)
  } | null>(null);
  // #494 (Gesamtreview B6): „x von y h heute" zählt bei laufendem Eintrag live
  // mit. Gemessen wird die Wanduhr seit dem Laden des Status (nicht die Zahl der
  // Intervall-Ticks — ein Hintergrund-Tab drosselt Intervalle); der Takt löst
  // nur ein Neuzeichnen aus, keine Abfrage.
  const [clockLoadedAt, setClockLoadedAt] = useState(() => Date.now());
  const [nowMs, setNowMs] = useState(() => Date.now());
  const setClockStatus = useCallback((data: typeof clockStatus) => {
    const loadedAt = Date.now();
    setClockStatusRaw(data);
    setClockLoadedAt(loadedAt);
    setNowMs(loadedAt);
  }, []);
  const [recentEntries, setRecentEntries] = useState<RecentEntry[]>([]);
  const [overtimeAccount, setOvertimeAccount] = useState<OvertimeAccount | null>(null);
  const [vacationAccount, setVacationAccount] = useState<VacationAccount | null>(null);
  const [yearlyAbsences, setYearlyAbsences] = useState<YearlyAbsenceSummary | null>(null);
  const [ytdOvertime, setYtdOvertime] = useState<YtdOvertime | null>(null);
  const [teamAbsences, setTeamAbsences] = useState<TeamAbsence[]>([]);
  const [nextVacation, setNextVacation] = useState<NextVacation | null>(null);
  const [missingBookings, setMissingBookings] = useState<Array<{ date: string; type: string; start_time?: string }>>([]);
  const [teamMissingBookings, setTeamMissingBookings] = useState<Array<{ user_id: string; first_name: string; last_name: string; entries: Array<{ date: string; type: string; start_time?: string }> }>>([]);
  const [loading, setLoading] = useState(true);
  // calc-04: Totalausfall → Fehlerblock mit „Erneut laden“; Teilausfall → Hinweis.
  const [loadFailed, setLoadFailed] = useState(false);
  const [partialFailure, setPartialFailure] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  // Jahr, zu dem die Jahreszahlen geladen wurden (über Mitternacht offene Seite).
  const [loadedYear, setLoadedYear] = useState(() => new Date().getFullYear());
  const [showDetails, setShowDetails] = useState(false);
  // #500: Übersicht Monat ↔ Woche (wie im Admin-Dashboard, #329).
  const [overviewMode, setOverviewMode] = useState<OverviewMode>(readOverviewMode);
  const [weeklyOverview, setWeeklyOverview] = useState<WeeklyOverviewRow[] | null>(null);
  const [weeklyError, setWeeklyError] = useState(false);

  const changeOverviewMode = (mode: OverviewMode) => {
    setOverviewMode(mode);
    try {
      localStorage.setItem(OVERVIEW_MODE_KEY, mode);
    } catch {
      /* Storage nicht verfügbar — Auswahl gilt nur für diese Ansicht */
    }
  };

  // #500: Wochen erst laden, wenn die Wochenansicht gewählt ist; nach dem
  // Stempeln (stampVersion) neu laden wie die übrigen Salden.
  useEffect(() => {
    if (!trackHours || overviewMode !== 'week') return;
    let cancelled = false;
    apiClient.get('/dashboard/weekly-overview')
      .then((res) => {
        if (cancelled) return;
        setWeeklyOverview(Array.isArray(res.data) ? res.data : []);
        setWeeklyError(false);
      })
      .catch((err) => {
        if (cancelled) return;
        console.warn('weekly-overview fetch failed', err);
        setWeeklyError(true);
      });
    return () => {
      cancelled = true;
    };
  }, [overviewMode, stampVersion, trackHours, user?.id]);

  useEffect(() => {
    // F-047: cancellation flag prevents setState-after-unmount React
    // warnings when the user navigates away before the 8-parallel fetch
    // resolves. Also avoids stale toast spam on failed async paths.
    let cancelled = false;

    const fetchData = async () => {
      setLoading(true);
      setLoadFailed(false);
      try {
        const currentYear = new Date().getFullYear();
        setLoadedYear(currentYear);
        // calc-04: allSettled — ein ausgefallener Nebenendpunkt (Team-Abwesenheiten,
        // nächster Urlaub …) darf Soll/Ist/Saldo nicht mit abräumen.
        const [dashboardRes, overtimeRes, vacationRes, teamAbsencesRes, absenceSummaryRes, nextVacationRes, ytdRes] =
          await Promise.allSettled([
            apiClient.get('/dashboard'),
            apiClient.get('/dashboard/overtime'),
            apiClient.get('/dashboard/vacation'),
            apiClient.get('/absences/team/upcoming'),
            // calc-03: tagebasiert serverseitig (Tagessoll des Tages, Halbtag, paid_leave).
            apiClient.get('/dashboard/absence-summary', { params: { year: currentYear } }),
            apiClient.get('/absences/next-vacation'),
            apiClient.get('/dashboard/ytd-overtime'),
          ]);

        if (cancelled) return;

        const all = [dashboardRes, overtimeRes, vacationRes, teamAbsencesRes, absenceSummaryRes, nextVacationRes, ytdRes];
        const failedCount = all.filter((r) => r.status === 'rejected').length;
        if (failedCount === all.length) {
          setLoadFailed(true);
          toast.error('Fehler beim Laden des Dashboards');
          return;
        }
        if (failedCount > 0) {
          console.warn('Dashboard partially loaded', all.filter((r) => r.status === 'rejected'));
          toast.warning('Ein Teil des Dashboards konnte nicht geladen werden. Mit „Neu laden“ erneut versuchen.');
          setPartialFailure(true);
        } else {
          setPartialFailure(false);
        }

        if (dashboardRes.status === 'fulfilled') setDashboardData(dashboardRes.value.data);
        if (overtimeRes.status === 'fulfilled') setOvertimeAccount(overtimeRes.value.data);
        if (vacationRes.status === 'fulfilled') setVacationAccount(vacationRes.value.data);
        if (teamAbsencesRes.status === 'fulfilled') setTeamAbsences(teamAbsencesRes.value.data);
        if (nextVacationRes.status === 'fulfilled') setNextVacation(nextVacationRes.value.data);
        if (ytdRes.status === 'fulfilled') setYtdOvertime(ytdRes.value.data);
        if (absenceSummaryRes.status === 'fulfilled' && absenceSummaryRes.value.data) {
          setYearlyAbsences(absenceSummaryRes.value.data);
        }

        // Fetch missing bookings
        try {
          const missingRes = await apiClient.get('/dashboard/missing-bookings');
          if (cancelled) return;
          setMissingBookings(missingRes.data.entries || []);
          if (user?.role === 'admin') {
            const teamMissingRes = await apiClient.get('/dashboard/missing-bookings/team');
            if (cancelled) return;
            setTeamMissingBookings(teamMissingRes.data || []);
          }
        } catch (err) {
          if (!cancelled) console.warn('missing-bookings fetch failed', err);
        }

        // Fetch recent entries + clock status for mobile
        try {
          const [entriesRes, clockRes] = await Promise.all([
            apiClient.get(RECENT_ENTRIES_URL),
            trackHours ? apiClient.get('/time-entries/clock-status') : Promise.resolve({ data: null }),
          ]);
          if (cancelled) return;
          setRecentEntries(newestEntries(entriesRes.data));
          if (clockRes.data) setClockStatus(clockRes.data);
        } catch (err) {
          if (!cancelled) console.warn('recent entries fetch failed', err);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };

    fetchData();

    return () => {
      cancelled = true;
    };
    // F-047: re-run when the user identity changes (e.g. after a profile
    // update). toast and trackHours are stable refs / derived values so
    // they don't need to be in the deps list.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.id, reloadKey]);

  // #494 (Gesamtreview B6): solange ein Eintrag läuft, einmal pro Minute neu
  // zeichnen. Hängt nur am Eingestempelt-Zustand — kein Abruf, keine Schleife.
  // Gesamtreview B6 (Nachzug): auch ohne laufenden Eintrag, sobald heute zwei
  // oder mehr Arbeitszeit-Blöcke gelten — der Status („Pause zwischen den
  // Arbeitsblöcken" bzw. „Noch nicht eingestempelt") hängt dann an der Uhrzeit
  // und muss beim Beginn und Ende der Lücke wechseln, ohne Neuladen.
  const isClockedInNow = clockStatus?.is_clocked_in ?? false;
  const hasBlockGapToday = (clockStatus?.blocks_today?.length ?? 0) > 1;
  const needsMinuteTick = isClockedInNow || hasBlockGapToday;
  useEffect(() => {
    if (!needsMinuteTick) return;
    const id = setInterval(() => setNowMs(Date.now()), 60_000);
    return () => clearInterval(id);
  }, [needsMinuteTick]);

  // Refresh balances and clock status after stamp actions (clock-in/out)
  useEffect(() => {
    if (stampVersion === 0 || !trackHours) return;

    // Erster Stempel im neuen Jahr: Urlaub, Krank und Jahresübersicht stammen noch
    // aus dem alten Jahr → alles neu laden statt nur die Salden.
    if (new Date().getFullYear() !== loadedYear) {
      setYearlyAbsences(null);
      setReloadKey((k) => k + 1);
      return;
    }

    let cancelled = false;
    // calc-04: allSettled — jede Quelle einzeln übernehmen, ein Ausfall hält
    // die übrigen Karten nicht auf dem alten Stand.
    Promise.allSettled([
      apiClient.get('/time-entries/clock-status'),
      apiClient.get('/dashboard'),
      apiClient.get('/dashboard/overtime'),
      apiClient.get('/dashboard/ytd-overtime'),
      apiClient.get(RECENT_ENTRIES_URL),
    ]).then(([clockRes, dashRes, overtimeRes, ytdRes, entriesRes]) => {
      if (cancelled) return;
      if (clockRes.status === 'fulfilled') setClockStatus(clockRes.value.data);
      if (dashRes.status === 'fulfilled') setDashboardData(dashRes.value.data);
      if (overtimeRes.status === 'fulfilled') setOvertimeAccount(overtimeRes.value.data);
      if (ytdRes.status === 'fulfilled') setYtdOvertime(ytdRes.value.data);
      if (entriesRes.status === 'fulfilled') setRecentEntries(newestEntries(entriesRes.value.data));
      const failed = [clockRes, dashRes, overtimeRes, ytdRes, entriesRes].filter((r) => r.status === 'rejected');
      if (failed.length > 0) console.warn('stamp-refresh partially failed', failed);
    });

    return () => {
      cancelled = true;
    };
    // loadedYear ist bewusst keine Abhängigkeit: das Neuladen setzt es selbst.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stampVersion, trackHours, setClockStatus]);

  if (loading) {
    return (
      <>
        {/* Mobile skeleton */}
        <div className="md:hidden space-y-4 page-enter">
          <div className="skeleton h-7 w-3/5 mb-1" />
          <div className="skeleton h-4 w-2/5 mb-6" />
          <div className="skeleton h-24 rounded-2xl mb-6" />
          <div className="grid grid-cols-3 gap-3 mb-6">
            <div className="skeleton h-20 rounded-2xl" />
            <div className="skeleton h-20 rounded-2xl" />
            <div className="skeleton h-20 rounded-2xl" />
          </div>
          <div className="skeleton h-12 rounded-2xl mb-2" />
          <div className="skeleton h-12 rounded-2xl mb-2" />
          <div className="skeleton h-12 rounded-2xl" />
        </div>
        {/* Desktop spinner */}
        <div className="hidden md:flex items-center justify-center h-64">
          <LoadingSpinner text="Lade Dashboard..." />
        </div>
      </>
    );
  }


  if (loadFailed) {
    return (
      <div role="alert" className="flex flex-col items-center justify-center h-64 gap-4 text-center">
        <p className="text-text-primary">Das Dashboard konnte nicht geladen werden.</p>
        <button
          onClick={() => setReloadKey((k) => k + 1)}
          className="bg-primary hover:bg-primary-dark text-white px-4 py-2 rounded-lg transition"
        >
          Erneut laden
        </button>
      </div>
    );
  }

  const pendingText = vacationAccount && carryoverPendingText(vacationAccount);
  const previousYearText = vacationAccount && previousYearOpenText(vacationAccount);

  return (
    <div className="page-enter">
      {partialFailure && (
        <div role="status" className="mb-4 flex items-center justify-between gap-3 rounded-lg border border-amber-300 bg-amber-50 px-4 py-2 text-sm text-amber-900">
          <span>Ein Teil des Dashboards konnte nicht geladen werden.</span>
          <button onClick={() => setReloadKey((k) => k + 1)} className="font-medium underline">Neu laden</button>
        </div>
      )}
      {/* Greeting - Mobile */}
      <div className="md:hidden mb-6">
        <h1 className="text-2xl font-semibold text-text-primary">
          Hallo, {user?.first_name || 'Willkommen'}
        </h1>
        <p className="text-sm text-text-secondary">
          {format(new Date(), 'EEEE, d. MMMM yyyy', { locale: de })}
        </p>
      </div>

      {/* Greeting - Desktop */}
      <h1 className="hidden md:block text-3xl font-bold text-text-primary mb-8">Dashboard</h1>

      {/* Spec 14/P20: Hinweise zu Arbeitszeit-Änderungen der letzten 30 Tage */}
      <ScheduleChangeNotices notices={dashboardData?.schedule_change_notices} />

      {/* Missing Bookings Warning - Own */}
      {missingBookings.length > 0 && (
        <div className="bg-red-50 border border-red-200 rounded-2xl p-4 mb-6">
          <div className="flex items-start gap-3">
            <AlertTriangle className="text-danger shrink-0 mt-0.5" size={20} />
            <div className="flex-1 min-w-0">
              <h3 className="text-sm font-semibold text-red-800">Buchung fehlt</h3>
              <ul className="mt-1 space-y-0.5">
                {missingBookings.map((entry) => (
                  <li key={entry.date + entry.type} className="text-sm text-red-700">
                    {format(new Date(entry.date + 'T00:00:00'), 'EE dd.MM.', { locale: de })}
                    {entry.type === 'open'
                      ? ` – offen seit ${entry.start_time}`
                      : ' – kein Eintrag'}
                  </li>
                ))}
              </ul>
              <Link to="/time-tracking" className="inline-block mt-2 text-sm font-medium text-red-800 hover:text-red-900 underline">
                Zur Zeiterfassung →
              </Link>
            </div>
          </div>
        </div>
      )}

      {/* Missing Bookings Warning - Team (Admin) */}
      {teamMissingBookings.length > 0 && (
        <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4 mb-6">
          <div className="flex items-start gap-3">
            <AlertTriangle className="text-amber-700 shrink-0 mt-0.5" size={20} />
            <div className="flex-1 min-w-0">
              <h3 className="text-sm font-semibold text-amber-800">Fehlende Buchungen im Team</h3>
              <div className="mt-1 space-y-2">
                {teamMissingBookings.map((member) => (
                  <div key={member.user_id}>
                    <span className="text-sm font-medium text-amber-800">{member.first_name} {member.last_name}:</span>
                    <span className="text-sm text-amber-700 ml-1">
                      {member.entries.map(e =>
                        format(new Date(e.date + 'T00:00:00'), 'dd.MM.', { locale: de }) +
                        (e.type === 'open' ? ` (offen)` : '')
                      ).join(', ')}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Status Card - Mobile Hero */}
      {trackHours && (() => {
        // #494: Tagessoll und Tages-Ist kommen vom Server. Das Soll sind die
        // Stunden, die heute zu stempeln sind (get_day_presence_target; Basis:
        // der datumsaufgelöste Vertrags-Snapshot #431): 0 an Feiertagen, bei
        // ganztägiger Abwesenheit jeden Typs und außerhalb des
        // Beschäftigungsfensters — kein Vertrags-Tagessoll, nie für den Saldo.
        // Das Ist enthält auch die heute bereits ABGESCHLOSSENEN Einträge
        // (geteilter Dienst), nicht nur die Laufzeit des offenen Eintrags.
        const todayTarget = clockStatus?.today_target_hours ?? 0;
        const isWorkday = todayTarget > 0;
        const isClockedIn = clockStatus?.is_clocked_in ?? false;
        // Gesamtreview B6: der laufende Eintrag zählt seit dem Laden weiter —
        // nach derselben Regel wie der Server (Ultrareview: angerechnet wie beim
        // Ausstempeln — Hülle und Lücke zwischen den Arbeitszeit-Blöcken zählen
        // nicht, die schon erfasste Pause wird abgezogen; `runningCreditedMinutes`
        // ist der Zwilling von `_running_credited_minutes`). Wachstum =
        // angerechnet bis jetzt − angerechnet bis zum Laden.
        const sinceLoad = isClockedIn ? Math.max(0, Math.floor((nowMs - clockLoadedAt) / 60_000)) : 0;
        const loadedAt = new Date(clockLoadedAt);
        const loadMinutes = loadedAt.getHours() * 60 + loadedAt.getMinutes();
        const running = clockStatus?.current_entry;
        const creditedUntil = (minutes: number) => (running?.start_time
          ? runningCreditedMinutes(
            clockStatus?.blocks_today, clockStatus?.grace_minutes ?? 0,
            (running.start_time.includes('T') ? running.start_time.split('T')[1] : running.start_time),
            minutes, running.break_minutes ?? 0, running.credit_override ?? false,
            clockStatus?.blockless_workday ?? false,
          )
          : 0);
        const runningGrowth = isClockedIn && sinceLoad > 0
          ? Math.max(0, creditedUntil(loadMinutes + sinceLoad) - creditedUntil(loadMinutes))
          : 0;
        const todayActual = ((clockStatus?.today_net_minutes ?? 0) + runningGrowth) / 60;
        // Wer heute schon gestempelt hat (z. B. Mittagspause, Feierabend), ist
        // nicht „noch nicht eingestempelt" — kein roter Hinweis.
        const workedToday = todayActual > 0;
        // Spec 14 / E69: in einer UNGESCHRUMPFTEN Lücke (Blockende bis nächster
        // Blockbeginn) ist eine Pause geplant — neutral statt rot. Nur an einem
        // Tag mit Soll: `blocks_today` ist auch bei ganztägiger Abwesenheit und
        // außerhalb des Beschäftigungsfensters gefüllt (der StampWidget kappt
        // damit), dort gibt es aber keine Arbeitsblöcke, zwischen denen man
        // pausieren könnte.
        // Uhrzeit aus dem Minutentakt (nicht `new Date()` beim Rendern), damit
        // der Takt den Status beim Übergang der Lücke tatsächlich umschaltet.
        const nowDate = new Date(nowMs);
        const inGap = isWorkday && !isClockedIn
          && isInBlockGap(clockStatus?.blocks_today, nowDate.getHours() * 60 + nowDate.getMinutes());
        const shouldBeClockedIn = isWorkday && !isClockedIn && !workedToday && !inGap;
        const cardBg = isClockedIn
          ? 'bg-success/5 border border-success/25'
          : shouldBeClockedIn
          ? 'bg-danger/5 border border-danger/25'
          : 'bg-surface border border-transparent';
        const dotColor = isClockedIn ? 'bg-success' : shouldBeClockedIn ? 'bg-danger' : 'bg-gray-300';
        const barColor = isClockedIn ? 'from-success to-[#4AA87A]' : 'from-primary to-primary-dark';
        const startTime = clockStatus?.current_entry?.start_time;
        const startDisplay = startTime
          ? (startTime.includes('T') ? startTime.split('T')[1] : startTime).substring(0, 5)
          : null;

        const progressPct = todayTarget > 0 ? Math.round((todayActual / todayTarget) * 100) : 0;

        return (
          <button
            type="button"
            className={`md:hidden w-full text-left rounded-2xl shadow-card p-5 mb-6 active:shadow-soft transition-all ${cardBg}`}
            onClick={openStampSheet}
            aria-label={isClockedIn ? 'Stempeluhr öffnen – eingestempelt' : 'Stempeluhr öffnen'}
          >
            <div className="flex items-center gap-2 mb-3">
              <div className={`w-2 h-2 rounded-full ${dotColor}`} aria-hidden="true" />
              <span className="text-sm font-medium text-text-primary">
                {isClockedIn && startDisplay
                  ? `Eingestempelt seit ${startDisplay}`
                  : inGap
                  ? 'Pause zwischen den Arbeitsblöcken'
                  : shouldBeClockedIn
                  ? 'Noch nicht eingestempelt'
                  : !isClockedIn && workedToday
                  ? 'Ausgestempelt'
                  : 'Nicht eingestempelt'}
              </span>
            </div>
            {todayTarget > 0 && (
              <>
                <div
                  className="h-1.5 bg-muted rounded-full overflow-hidden mb-2"
                  role="progressbar"
                  aria-valuenow={progressPct}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label={`Heutige Arbeitszeit: ${progressPct}%`}
                >
                  <div
                    className={`h-full bg-linear-to-r ${barColor} rounded-full transition-all duration-1000`}
                    style={{ width: `${Math.min(progressPct, 100)}%` }}
                  />
                </div>
                <p className="text-xs text-text-secondary">
                  {formatHoursHM(todayActual)} von {formatHoursHM(todayTarget)} h heute
                </p>
                {clockStatus?.today_special_day_label && (
                  <p className="text-xs text-text-secondary mt-0.5">{clockStatus.today_special_day_label}</p>
                )}
              </>
            )}
          </button>
        );
      })()}

      {/* Stat Pills - Mobile */}
      <div className={`grid ${trackHours ? 'grid-cols-3' : 'grid-cols-2'} gap-3 mb-6 md:hidden`}>
        {trackHours && (
          <div className="bg-surface rounded-2xl shadow-soft p-4 text-center">
            <div className={`text-xl font-bold tabular-nums ${(overtimeAccount?.current_balance ?? 0) >= 0 ? 'text-success' : 'text-danger'}`}>
              {(overtimeAccount?.current_balance ?? 0) >= 0 ? '+' : ''}{formatHoursHM(overtimeAccount?.current_balance ?? 0)}
            </div>
            <div className="text-xs text-text-secondary mt-1">Überstd.</div>
          </div>
        )}
        <div className="bg-surface rounded-2xl shadow-soft p-4 text-center">
          <div className="text-xl font-bold tabular-nums text-text-primary">
            {vacationAccount?.remaining_days != null ? deHoursExact(vacationAccount.remaining_days) : '—'}
          </div>
          <div className="text-xs text-text-secondary mt-1">Urlaub</div>
        </div>
        <div className="bg-surface rounded-2xl shadow-soft p-4 text-center">
          <div className="text-xl font-bold tabular-nums text-text-primary">
            {yearlyAbsences?.sick_days != null ? deHoursExact(yearlyAbsences.sick_days) : (yearlyAbsences ? '—' : '0')}
          </div>
          <div className="text-xs text-text-secondary mt-1">Krank</div>
        </div>
      </div>

      {/* Recent Entries - Mobile */}
      {recentEntries.length > 0 && (
        <div className="md:hidden bg-surface rounded-2xl shadow-soft mb-6">
          <div className="px-4 py-3 border-b border-muted">
            <h3 className="text-sm font-semibold text-text-primary">Letzte Einträge</h3>
          </div>
          <div className="divide-y divide-muted">
            {recentEntries.map(entry => (
              <div key={entry.id} className="px-4 py-3 flex items-center justify-between">
                <span className="text-sm text-text-secondary">
                  {format(new Date(entry.date + 'T00:00:00'), 'EE d.MM', { locale: de })}
                </span>
                <span className="text-sm text-text-secondary tabular-nums">
                  {entry.start_time?.slice(0, 5)}–{entry.end_time?.slice(0, 5) || '…'}
                </span>
                <span className="text-sm font-medium tabular-nums text-text-primary">
                  {formatHoursHM(entry.net_hours)}h
                </span>
              </div>
            ))}
          </div>
          <Link to="/time-tracking" className="block px-4 py-3 text-sm text-primary font-medium text-center border-t border-muted">
            Alle anzeigen →
          </Link>
        </div>
      )}

      {/* Stamp Widget - Desktop only (hidden while impersonating, #370) */}
      {!isImpersonating && (
        <div className="hidden md:block">
          <StampWidget onSuccess={notifyStampChange} />
        </div>
      )}

      {/* #305 Schichtplanung: heutige Einteilung (nur wenn Feature aktiv + Einteilung vorhanden) */}
      <ShiftTodayCard />

      {/* Stats Grid */}
      <div className={`grid grid-cols-1 md:grid-cols-2 ${trackHours ? 'lg:grid-cols-4' : ''} gap-6 mb-8`}>
        {trackHours && (<>
        {/* Monthly Balance */}
        <div className="bg-surface rounded-2xl shadow-card border border-border p-6">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-1">
              <h3 className="text-sm font-medium text-text-secondary">Monatssaldo</h3>
              <HandbookHint hintId="dashboard-month-balance" />
            </div>
            <Calendar className="text-primary" size={24} />
          </div>
          {dashboardData && (
            <>
              <p className="text-xs text-gray-500 mb-2">
                {MONTH_NAMES[dashboardData.month - 1]} {dashboardData.year}
              </p>
              <p
                className={`text-3xl font-bold ${
                  dashboardData.balance >= 0 ? 'text-success' : 'text-danger'
                }`}
              >
                {dashboardData.balance >= 0 ? '+' : ''}{formatHoursHM(dashboardData.balance)} h
              </p>
              <div className="mt-4 space-y-1 text-sm">
                <div className="flex justify-between">
                  <span className="text-gray-600">Soll:</span>
                  <span className="font-medium">{formatHoursHM(dashboardData.target_hours)} h</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-600">Ist:</span>
                  <span className="font-medium">{formatHoursHM(dashboardData.actual_hours)} h</span>
                </div>
              </div>
            </>
          )}
        </div>

        {/* Overtime Account */}
        <div className="bg-surface rounded-2xl shadow-card border border-border p-6">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-1">
              <h3 className="text-sm font-medium text-text-secondary">Überstundenkonto</h3>
              <HandbookHint hintId="dashboard-overtime" />
            </div>
            {overtimeAccount && overtimeAccount.current_balance >= 0 ? (
              <TrendingUp className="text-success" size={24} />
            ) : (
              <TrendingDown className="text-danger" size={24} />
            )}
          </div>
          {overtimeAccount && (
            <>
              <p className="text-xs text-gray-500 mb-2">Kumulierter Saldo</p>
              <p
                className={`text-3xl font-bold ${
                  overtimeAccount.current_balance >= 0 ? 'text-success' : 'text-danger'
                }`}
              >
                {overtimeAccount.current_balance >= 0 ? '+' : ''}{formatHoursHM(overtimeAccount.current_balance)} h
              </p>
              {/* #402: projizierter Saldo zum Jahresende (aktueller Saldo − bereits
                  feststehender künftiger Freizeitausgleich). Nur wenn künftiger
                  Ausgleich existiert. Bewusst grau (auch bei Minus, Motivations-
                  gründe – Kundenwunsch). */}
              {overtimeAccount.projected_year_end != null && (
                <div className="mt-3">
                  <p className="text-xs text-gray-500">Voraussichtl. Überstunden zum Jahresende</p>
                  <p className="text-lg font-semibold tabular-nums text-gray-500">
                    {overtimeAccount.projected_year_end >= 0 ? '+' : ''}{formatHoursHM(overtimeAccount.projected_year_end)} h
                  </p>
                  <p className="text-[11px] text-gray-400">nach bereits geplantem Freizeitausgleich</p>
                </div>
              )}
              {/* #377 §2 Abs.2 MiLoG: weiche Arbeitszeitkonto-Hinweise (Minijob) */}
              {(overtimeAccount.milog_warnings ?? []).length > 0 && (
                <div className="mt-3 rounded-lg bg-amber-50 border border-amber-200 p-2">
                  {overtimeAccount.milog_warnings!.map((w, i) => (
                    <p key={i} className="text-xs text-amber-800">
                      {stripWarningCode(w)}
                    </p>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
        </>)}

        {/* Vacation Account */}
        <div className="bg-surface rounded-2xl shadow-card border border-border p-6">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-1">
              <h3 className="text-sm font-medium text-text-secondary">Urlaubskonto</h3>
              <HandbookHint hintId="dashboard-vacation" />
            </div>
            <Clock className="text-primary" size={24} />
          </div>
          {vacationAccount && (
            <>
              <p className="text-xs text-gray-500 mb-2">Resturlaub {vacationAccount.year}</p>
              <p className="text-3xl font-bold text-primary">
                {`${deHoursExact(vacationAccount.remaining_days ?? 0)} Tage`}
              </p>
              <div className="mt-4 space-y-1 text-sm">
                <div className="flex justify-between">
                  <span className="text-gray-600">Budget:</span>
                  <span className="font-medium">{`${deHoursExact(vacationAccount.budget_days ?? 0)} Tage`}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-600">Genommen:</span>
                  <span className="font-medium">{`${deHoursExact(vacationAccount.used_days ?? 0)} Tage`}</span>
                </div>
                {(vacationAccount.taken_before_days ?? 0) > 0 && (
                  <div className="flex justify-between text-xs">
                    <span className="text-gray-600">davon vor dem Start genommen:</span>
                    <span>{formatDayCount(vacationAccount.taken_before_days!)}</span>
                  </div>
                )}
              </div>
              <p className="mt-2 text-xs text-gray-400">
                Ein freier Arbeitstag = 1 Urlaubstag (unabhängig von den Tagesstunden).
              </p>
              {pendingText && <p className="mt-2 text-xs text-gray-600">{pendingText}</p>}
              {/* #627: kein Verfall — Frist nur, wenn eine eingestellt ist (null = keine). */}
              {vacationAccount.has_carryover_warning && vacationAccount.carryover_deadline !== undefined && (
                <div className="mt-3 p-2 bg-amber-50 border border-amber-200 rounded-lg">
                  <p className="text-xs text-amber-800 font-medium">
                    {openVacationHeading(vacationAccount.remaining_days ?? 0)}
                  </p>
                  <p className="text-xs text-amber-700 mt-0.5">
                    {openVacationDeadlineText(vacationAccount.carryover_deadline, vacationAccount.remaining_days ?? 0)}
                  </p>
                </div>
              )}
              {previousYearText && (
                <p
                  className={vacationAccount.previous_year_deadline
                    ? 'mt-3 p-2 bg-amber-50 border border-amber-200 rounded-lg text-xs text-amber-800'
                    : 'mt-2 text-xs text-gray-600'}
                >
                  {previousYearText}
                </p>
              )}
            </>
          )}
        </div>

        {/* Vacation Countdown */}
        <div className="bg-surface rounded-2xl shadow-card border border-border p-6">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-medium text-text-secondary">Urlaubscountdown</h3>
            <Palmtree className="text-success" size={24} />
          </div>
          {nextVacation ? (
            <>
              <p className="text-xs text-gray-500 mb-2">
                {nextVacation.kind === 'closure'
                  ? nextVacation.days_until === 0
                    ? 'Die Praxisschließung hat begonnen!'
                    : `Noch ${nextVacation.days_until === 1 ? '1 Tag' : `${nextVacation.days_until} Tage`} bis zur Praxisschließung`
                  : nextVacation.started
                  ? 'Dein Urlaub läuft!'
                  : nextVacation.days_until === 0
                  ? 'Heute beginnt dein Urlaub!'
                  : `Noch ${nextVacation.days_until === 1 ? '1 Tag' : `${nextVacation.days_until} Tage`}`}
              </p>
              <p className="text-3xl font-bold text-success">
                {nextVacation.days_until === 0 ? '🏖️' : nextVacation.days_until}
                {nextVacation.days_until > 0 && <span className="text-lg ml-1">Tage</span>}
              </p>
              <div className="mt-4 space-y-1 text-sm">
                {nextVacation.kind === 'closure' && nextVacation.closure_name && (
                  <p className="font-medium text-text-primary">{nextVacation.closure_name}</p>
                )}
                {/* Läuft er schon, meldet der Server als Datum heute, nicht den Beginn. */}
                {!nextVacation.started && (
                  <div className="flex justify-between">
                    <span className="text-gray-600">Ab:</span>
                    <span className="font-medium">
                      {format(new Date(nextVacation.date + 'T00:00:00'), 'dd.MM.yyyy', { locale: de })}
                    </span>
                  </div>
                )}
                {nextVacation.end_date && (
                  <div className="flex justify-between">
                    <span className="text-gray-600">Bis:</span>
                    <span className="font-medium">
                      {format(new Date(nextVacation.end_date + 'T00:00:00'), 'dd.MM.yyyy', { locale: de })}
                    </span>
                  </div>
                )}
              </div>
            </>
          ) : (
            <>
              <p className="text-xs text-gray-500 mb-2">Kein Urlaub geplant</p>
              <p className="text-3xl font-bold text-gray-400">--</p>
              <p className="mt-4 text-sm text-gray-500">
                Trage Urlaub im Kalender ein
              </p>
            </>
          )}
        </div>
      </div>

      {/* Übersicht Monat/Woche (#500) — neueste Zeile zuerst */}
      {trackHours && overtimeAccount && overtimeAccount.history.length > 0 && (() => {
        const isWeek = overviewMode === 'week';
        const rows: OverviewRow[] = isWeek
          ? (weeklyOverview ?? []).slice().reverse().map((w) => ({
              key: w.week_start,
              label: (
                <>
                  <span className="font-medium">KW {w.iso_week}</span>
                  <span className="block text-xs text-gray-500">{weekRange(w, new Date().getFullYear())}</span>
                </>
              ),
              target: w.target,
              actual: w.actual,
              balance: w.balance,
              cumulative: w.cumulative,
              paidOut: w.paid_out_hours,
            }))
          : overtimeAccount.history.slice().reverse().map((m) => ({
              key: `${m.year}-${m.month}`,
              label: format(new Date(m.year, m.month - 1), 'MMMM yyyy', { locale: de }),
              target: m.target,
              actual: m.actual,
              balance: m.balance,
              cumulative: m.cumulative,
              paidOut: m.paid_out_hours,
            }));
        const weekPending = isWeek && weeklyOverview === null && !weeklyError;
        return (
          <section
            aria-labelledby="dashboard-overview-heading"
            className="bg-surface rounded-2xl shadow-card border border-border overflow-hidden mb-8"
          >
            <div className="px-4 sm:px-6 py-4 border-b border-gray-200 flex items-center justify-between gap-3 flex-wrap">
              <div>
                <h2 id="dashboard-overview-heading" className="text-xl font-bold text-gray-900">{isWeek ? 'Wochenübersicht' : 'Monatsübersicht'}</h2>
                {isWeek && (
                  <p className="text-xs text-gray-500 mt-0.5">Letzte 8 Wochen · laufende Woche bis heute</p>
                )}
              </div>
              <div
                className="inline-flex rounded-xl border border-gray-300 overflow-hidden"
                role="group"
                aria-label="Zeitraum-Ansicht"
              >
                <button
                  type="button"
                  onClick={() => changeOverviewMode('month')}
                  aria-pressed={!isWeek}
                  className={`px-4 py-2 text-sm font-medium transition ${
                    !isWeek ? 'bg-primary text-white' : 'bg-white text-gray-700 hover:bg-muted'
                  }`}
                >
                  Monat
                </button>
                <button
                  type="button"
                  onClick={() => changeOverviewMode('week')}
                  aria-pressed={isWeek}
                  className={`px-4 py-2 text-sm font-medium transition ${
                    isWeek ? 'bg-primary text-white' : 'bg-white text-gray-700 hover:bg-muted'
                  }`}
                >
                  Woche
                </button>
              </div>
            </div>
            {weekPending ? (
              <p className="px-6 py-6 text-sm text-gray-500">Lade Wochenübersicht…</p>
            ) : isWeek && weeklyError ? (
              <p className="px-6 py-6 text-sm text-danger">Wochenübersicht konnte nicht geladen werden.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead className="bg-gray-50 border-b border-gray-200">
                    <tr>
                      <th className="px-2 sm:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">{isWeek ? 'Woche' : 'Monat'}</th>
                      <th className="px-2 sm:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Soll</th>
                      <th className="px-2 sm:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Ist</th>
                      <th className="px-2 sm:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Saldo</th>
                      <th className="px-2 sm:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">
                        {/* Smartphone: kurz wie die Kachel „Überstd." — die volle
                            Überschrift schöbe die Spalte aus dem Bild. */}
                        <span className="sm:hidden">Überstd.</span>
                        <span className="hidden sm:inline">Überstunden kum.</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-200">
                    {rows.map((row) => (
                      <tr key={row.key} className="hover:bg-gray-50">
                        <td className="px-2 sm:px-6 py-3 sm:py-4 text-sm text-gray-900">{row.label}</td>
                        <td className="px-2 sm:px-6 py-3 sm:py-4 text-sm text-gray-600 whitespace-nowrap">{formatHoursHM(row.target)}h</td>
                        <td className="px-2 sm:px-6 py-3 sm:py-4 text-sm text-gray-600 whitespace-nowrap">{formatHoursHM(row.actual)}h</td>
                        <td className="px-2 sm:px-6 py-3 sm:py-4 text-sm whitespace-nowrap">
                          <span className={`font-medium ${
                            row.balance >= 0 ? 'text-success' : 'text-danger'
                          }`}>
                            {row.balance >= 0 ? '+' : ''}{formatHoursHM(row.balance)}h
                          </span>
                        </td>
                        <td className="px-2 sm:px-6 py-3 sm:py-4 text-sm whitespace-nowrap">
                          <span className={`font-semibold ${
                            row.cumulative >= 0 ? 'text-success' : 'text-danger'
                          }`}>
                            {row.cumulative >= 0 ? '+' : ''}{formatHoursHM(row.cumulative)}h
                          </span>
                          {!!row.paidOut && (
                            <span className="block text-xs text-gray-500">{formatHoursHM(row.paidOut)}h ausgezahlt</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        );
      })()}

      {/* Details Toggle */}
      <div className="mb-4 flex justify-center">
        <button
          onClick={() => setShowDetails(!showDetails)}
          className="flex items-center gap-2 px-4 py-2 text-sm font-medium text-text-secondary hover:text-gray-900 hover:bg-gray-100 rounded-lg transition"
        >
          {showDetails ? (
            <>
              <ChevronUp size={16} />
              <span>Details ausblenden</span>
            </>
          ) : (
            <>
              <ChevronDown size={16} />
              <span>Details anzeigen ({trackHours ? 'Jahresübersicht & Team-Kalender' : 'Team-Kalender'})</span>
            </>
          )}
        </button>
      </div>

      {showDetails && (
        <>
          {/* Yearly Overview */}
          {(yearlyAbsences || (trackHours && ytdOvertime)) && (
            <div className="bg-surface rounded-2xl shadow-card border border-border p-6 mb-8">
              <h2 className="text-xl font-bold text-gray-900 mb-6">Jahresübersicht {loadedYear}</h2>

              {/* YTD Overtime Summary */}
              {trackHours && ytdOvertime && (
                <div className="mb-6 p-4 bg-gray-50 rounded-lg">
                  <h3 className="text-sm font-medium text-text-secondary mb-3">Stunden 01.01. bis heute</h3>
                  <div className={`grid ${ytdOvertime.carryover_hours !== 0 ? 'grid-cols-2 md:grid-cols-4' : 'grid-cols-3'} gap-4`}>
                    <div className="text-center">
                      <div className="text-2xl font-bold text-gray-700">{formatHoursHM(ytdOvertime.target_hours)}h</div>
                      <div className="text-sm text-gray-500 mt-1">Soll</div>
                    </div>
                    <div className="text-center">
                      <div className="text-2xl font-bold text-gray-700">{formatHoursHM(ytdOvertime.actual_hours)}h</div>
                      <div className="text-sm text-gray-500 mt-1">Ist</div>
                    </div>
                    {ytdOvertime.carryover_hours !== 0 && (
                      <div className="text-center">
                        <div className={`text-2xl font-bold ${ytdOvertime.carryover_hours >= 0 ? 'text-blue-600' : 'text-orange-700'}`}>
                          {ytdOvertime.carryover_hours >= 0 ? '+' : ''}{formatHoursHM(ytdOvertime.carryover_hours)}h
                        </div>
                        <div className="text-sm text-gray-500 mt-1">Übertrag Vorjahr</div>
                      </div>
                    )}
                    <div className="text-center">
                      <div className={`text-2xl font-bold ${ytdOvertime.overtime >= 0 ? 'text-success' : 'text-danger'}`}>
                        {ytdOvertime.overtime >= 0 ? '+' : ''}{formatHoursHM(ytdOvertime.overtime)}h
                      </div>
                      <div className="text-sm text-gray-500 mt-1">Überstunden</div>
                      {!!ytdOvertime.paid_out_hours && (
                        <div className="text-xs text-gray-500">
                          nach Auszahlung von {formatHoursHM(ytdOvertime.paid_out_hours)}h
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {/* Absence Summary */}
              {yearlyAbsences && (
                <div>
                  <h3 className="text-sm font-medium text-text-secondary mb-3">Abwesenheiten</h3>
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                    <div className="text-center">
                      <div className="text-3xl font-bold text-blue-600">{deHoursExact(yearlyAbsences.vacation_days)}</div>
                      <div className="text-sm text-gray-600 mt-1">Urlaub</div>
                    </div>
                    <div className="text-center">
                      <div className="text-3xl font-bold text-danger">{yearlyAbsences.sick_days != null ? deHoursExact(yearlyAbsences.sick_days) : '—'}</div>
                      <div className="text-sm text-gray-600 mt-1">Krank</div>
                    </div>
                    <div className="text-center">
                      <div className="text-3xl font-bold text-orange-700">{deHoursExact(yearlyAbsences.training_days)}</div>
                      <div className="text-sm text-gray-600 mt-1">Fortbildung</div>
                    </div>
                    <div className="text-center">
                      <div className="text-3xl font-bold text-purple-600">{deHoursExact(yearlyAbsences.overtime_days)}</div>
                      <div className="text-sm text-gray-600 mt-1">Überstunden&shy;ausgleich</div>
                    </div>
                    <div className="text-center">
                      <div className="text-3xl font-bold text-gray-600">{yearlyAbsences.other_days != null ? deHoursExact(yearlyAbsences.other_days) : '—'}</div>
                      <div className="text-sm text-gray-600 mt-1">Sonstiges</div>
                    </div>
                    <div className="text-center">
                      <div className="text-3xl font-bold text-gray-600">{yearlyAbsences.paid_leave_days != null ? deHoursExact(yearlyAbsences.paid_leave_days) : '—'}</div>
                      <div className="text-sm text-gray-600 mt-1">Bez. Freistellung</div>
                    </div>
                    <div className="text-center">
                      <div className="text-3xl font-bold text-gray-900">{deHoursExact(yearlyAbsences.total_days)}</div>
                      <div className="text-sm text-gray-600 mt-1">Gesamt</div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Team Absences Calendar */}
          <div className="bg-surface rounded-2xl shadow-card border border-border overflow-hidden mb-8">
        <div className="px-6 py-4 border-b border-gray-200">
          <h3 className="font-semibold text-gray-900">Geplante Abwesenheiten im Team</h3>
          <p className="text-sm text-gray-500 mt-1">Kalenderübersicht der nächsten 3 Monate</p>
        </div>
        <div className="p-6">
          {teamAbsences.length === 0 ? (
            <EmptyState title="Keine geplanten Abwesenheiten" />
          ) : (
            <div className="space-y-8">
              {(() => {
                const typeLabels = ABSENCE_TYPE_LABELS;


                // Organize absences by date (backend already created entries for each day)
                const absencesByDate: Record<string, TeamAbsence[]> = {};
                teamAbsences.forEach((absence) => {
                  // Only use the date field - backend already split date ranges into individual days
                  const dateKey = absence.date;
                  if (!absencesByDate[dateKey]) {
                    absencesByDate[dateKey] = [];
                  }
                  absencesByDate[dateKey].push(absence);
                });

                // Generate next 3 months
                const today = new Date();
                const months = [today, addMonths(today, 1), addMonths(today, 2)];

                return months.map((monthDate, monthIdx) => {
                  const monthStart = startOfMonth(monthDate);
                  const monthEnd = endOfMonth(monthDate);
                  const days = eachDayOfInterval({ start: monthStart, end: monthEnd });

                  // Add padding days for calendar grid
                  const firstDayOfWeek = getDay(monthStart);
                  const paddingDays = firstDayOfWeek === 0 ? 6 : firstDayOfWeek - 1; // Monday = 0

                  return (
                    <div key={monthIdx}>
                      <h4 className="font-semibold text-lg mb-3">
                        {format(monthDate, 'MMMM yyyy', { locale: de })}
                      </h4>

                      {/* Desktop: Calendar Grid */}
                      <div className="hidden sm:block border border-gray-200 rounded-lg overflow-hidden">
                        {/* Weekday Headers */}
                        <div className="grid grid-cols-7 bg-gray-50 border-b border-gray-200">
                          {['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'].map((day) => (
                            <div key={day} className="text-center text-xs font-semibold text-gray-600 py-2 border-r border-gray-200 last:border-r-0">
                              {day}
                            </div>
                          ))}
                        </div>

                        {/* Calendar Days */}
                        <div className="grid grid-cols-7">
                          {/* Padding days */}
                          {Array.from({ length: paddingDays }).map((_, idx) => (
                            <div key={`pad-${idx}`} className="min-h-20 bg-gray-50 border-r border-b border-gray-200"></div>
                          ))}

                          {/* Actual days */}
                          {days.map((day) => {
                            const dateKey = format(day, 'yyyy-MM-dd');
                            const dayAbsences = absencesByDate[dateKey] || [];
                            const isWeekend = getDay(day) === 0 || getDay(day) === 6;
                            const isToday = format(day, 'yyyy-MM-dd') === format(new Date(), 'yyyy-MM-dd');

                            return (
                              <div
                                key={dateKey}
                                className={`min-h-20 border-r border-b border-gray-200 p-1 ${
                                  isWeekend ? 'bg-gray-50' : 'bg-white'
                                } ${isToday ? 'ring-2 ring-primary ring-inset' : ''}`}
                              >
                                <div className={`text-xs font-medium mb-1 ${isToday ? 'text-primary font-bold' : 'text-gray-600'}`}>
                                  {format(day, 'd')}
                                </div>
                                <div className="space-y-0.5">
                                  {dayAbsences.map((absence, idx) => (
                                    <div
                                      key={`${absence.user_first_name ?? ''}-${absence.user_last_name ?? ''}-${absence.type}-${idx}`}
                                      className="text-xs px-1 py-0.5 rounded-sm"
                                      style={{
                                        backgroundColor: absColors[absence.type] ?? '#6B7280',
                                        color: pickTextColor(absColors[absence.type] ?? '#6B7280'),
                                      }}
                                      title={`${absence.user_first_name} ${absence.user_last_name} - ${typeLabels[absence.type] ?? 'Abwesend'}${absence.note ? ': ' + absence.note : ''}`}
                                    >
                                      {absence.user_first_name?.[0]}. {absence.user_last_name}
                                    </div>
                                  ))}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>

                      {/* Mobile: List View */}
                      <div className="sm:hidden space-y-2">
                        {days
                          .filter((day) => {
                            const dateKey = format(day, 'yyyy-MM-dd');
                            const dayAbsences = absencesByDate[dateKey] || [];
                            return dayAbsences.length > 0;
                          })
                          .map((day) => {
                            const dateKey = format(day, 'yyyy-MM-dd');
                            const dayAbsences = absencesByDate[dateKey] || [];
                            const isToday = format(day, 'yyyy-MM-dd') === format(new Date(), 'yyyy-MM-dd');

                            return (
                              <div
                                key={dateKey}
                                className={`border rounded-lg p-3 ${
                                  isToday ? 'border-primary bg-blue-50' : 'border-gray-200 bg-white'
                                }`}
                              >
                                <p className={`font-semibold text-sm mb-2 ${isToday ? 'text-primary' : 'text-gray-900'}`}>
                                  {format(day, 'EEEE, dd. MMMM', { locale: de })}
                                </p>
                                <div className="space-y-1">
                                  {dayAbsences.map((absence, idx) => (
                                    <div
                                      key={`${absence.user_first_name ?? ''}-${absence.user_last_name ?? ''}-${absence.type}-${idx}`}
                                      className="flex items-center text-sm"
                                    >
                                      <span
                                        className="w-3 h-3 rounded-full mr-2 shrink-0"
                                        style={{ backgroundColor: absColors[absence.type] ?? '#6B7280' }}
                                      ></span>
                                      <span className="font-medium text-gray-900">
                                        {absence.user_first_name} {absence.user_last_name}
                                      </span>
                                      <span className="text-gray-500 mx-1">-</span>
                                      <span className="text-gray-600">{typeLabels[absence.type] ?? 'Abwesend'}</span>
                                      {absence.note && (
                                        <span className="text-gray-500 text-xs ml-1">({absence.note})</span>
                                      )}
                                    </div>
                                  ))}
                                </div>
                              </div>
                            );
                          })}
                        {days.filter((day) => {
                          const dateKey = format(day, 'yyyy-MM-dd');
                          return (absencesByDate[dateKey] || []).length > 0;
                        }).length === 0 && (
                          <EmptyState title="Keine Abwesenheiten in diesem Zeitraum" />
                        )}
                      </div>
                    </div>
                  );
                });
              })()}
            </div>
          )}
        </div>
        </div>
        </>
      )}

    </div>
  );
}
