import { useEffect, useState, useRef } from 'react';
import { endOfMonth, format, parseISO } from 'date-fns';
import { Link } from 'react-router-dom';
import DialogFocusTrap from '../../components/DialogFocusTrap';
import apiClient from '../../api/client';
import { trackHoursToday, vacationDaysToday } from '../../utils/contractToday';
import { Users, Clock, TrendingUp, X, Calendar, FileText, ChevronRight, Mail, Briefcase, ArrowUp, ArrowDown, Search, Plus, Trash2, Save, ScrollText, BookCheck } from 'lucide-react';
import { useToast } from '../../contexts/ToastContext';
import { useConfirm } from '../../hooks/useConfirm';
import YearClosingDialog from './YearClosingDialog';
import ConfirmDialog from '../../components/ConfirmDialog';
import HandbookHint from '../../components/HandbookHint';
import MonthSelector from '../../components/MonthSelector';
import WeekSelector, { isoWeekMonday, weekLabel } from '../../components/WeekSelector';
import { getErrorMessage } from '../../utils/errorMessage';
import { deHoursExact, formatHoursHM, parseHours, formatClockTime, formatWeeklyHoursChanges, formatDayCount, formatMonthYearDe, formatFixedDe, formatIsoDateDe } from '../../utils/formatters';
import type { WeeklyHoursChangeInPeriod } from '../../utils/formatters';
import { creditedMinutes, MAX_DAILY_MINUTES, optionalMaxHoursReasonError } from '../../utils/maxHoursReason';
import { useMaxHoursReason } from '../../hooks/useMaxHoursReason';
import MaxHoursReasonField from '../../components/MaxHoursReasonField';
import { showArbzgWarnings, showResponseWarning } from '../../utils/arbzgWarnings';
import LoadingSpinner from '../../components/LoadingSpinner';
import UpdateBanner from '../../components/UpdateBanner';
import AutoClosedEntriesCard from '../../components/AutoClosedEntriesCard';
import VacationStartNotice from '../../components/VacationStartNotice';
import { CARRYOVER_DEADLINE_ANCHOR } from '../../components/CarryoverDeadlineCard';
// Geteilt mit dem Änderungsprotokoll (`admin/AuditLog.tsx`) — dieselben
// Audit-Zeilen, dieselbe Darstellung.
import AuditValues from '../../components/AuditValues';
import { AUDIT_SOURCE_LABELS } from '../../constants/auditSources';
import EmployeeTimeEntryTable, { type EmployeeTimeEntry } from './EmployeeTimeEntryTable';
import { editableEnd } from '../../utils/workBlocks';
import { isValidYear, yearInput } from '../../utils/yearInput';
import { ABSENCE_TYPE_BADGE_COLORS, ABSENCE_TYPE_DOT_COLORS, absenceTypeLabel, type AbsenceType } from '../../constants/absenceTypes';

interface EmployeeReport {
  user_id: string;
  first_name: string;
  last_name: string;
  weekly_hours: number;
  target_hours: number;
  actual_hours: number;
  balance: number;
  overtime_cumulative: number;
  paid_out_hours?: number; // „Stunden auszahlen“: in overtime_cumulative abgezogen
  future_comp_hours?: number; // #402
  projected_year_end_overtime?: number | null; // #402: proj. Saldo 31.12. (null = kein künftiger Ausgleich)
  vacation_used_hours: number;
  vacation_used_days: number;
  sick_hours: number;
  sick_days: number;
  exempt_from_arbzg?: boolean;
  track_hours?: boolean;
  // #415: Stundenänderungen INNERHALB des Berichtszeitraums. `weekly_hours` ist
  // der zu Zeitraumsbeginn gültige Wert — ohne diese Liste sähe der Admin eine
  // Wochenstundenzahl, die für den halben Monat gar nicht galt.
  // #431: die Einträge tragen den vollständigen Vertrags-Snapshot, damit
  // formatWeeklyHoursChanges bei Tagesplan-Mitarbeitenden den Plan nennen kann.
  weekly_hours_changes?: WeeklyHoursChangeInPeriod[];
  weekly_hours_rotation?: WeeklyHoursChangeInPeriod | null; // #613: Wechsel zu Beginn des Zeitraums
}

// Spec 2026-10-08 (12.3): Felder inkl. nicht angerechneter Zeit — eine Quelle
// mit der herausgelösten Detailtabelle. #201/#462: raw_start_time/raw_end_time
// bleiben dort Teil des Typs; ohne die Anzeige sähe der Admin nur die gekappte Zeit.
type TimeEntry = EmployeeTimeEntry;

// #191 / Audit 2026-12 (R1-B3-01): ohne Stundenzählung im Zeitraum gibt es kein
// Soll, Ist und Saldo (BERECHNUNGEN §12.1) — „—" statt einer 0:00, die wie ein
// ausgeglichenes Konto aussähe. ``track_hours`` des Berichts gilt für den Zeitraum.
const NO_HOURS_TITLE = 'Ohne Stundenzählung – kein Soll, Ist oder Saldo';

function withoutHours(emp: { track_hours?: boolean }): boolean {
  return emp.track_hours === false;
}

function NoHours() {
  return <span className="text-gray-400" title={NO_HOURS_TITLE} aria-label={NO_HOURS_TITLE}>—</span>;
}

interface Absence {
  id: string;
  date: string;
  type: string;
  hours: number;
  note?: string;
}

interface YearlyAbsences {
  user_id: string;
  first_name: string;
  last_name: string;
  vacation_days: number;
  remaining_vacation_days: number;
  sick_days: number;
  training_days: number;
  other_days: number;
  paid_leave_days?: number;
  overtime_comp_days?: number;
  overtime_year: number;
  track_hours?: boolean; // im gewählten Jahr; fehlt bei älterem Server = gezählt
  total_days: number;
  has_year_end_warning?: boolean; // #501: serverseitige Jahresend-Warnung (ab 1,0 Tagen, Q4)
  // Gesamtreview B5/#627: Frist je Person (eigenes Datum, sonst Frist der Praxis),
  // null = keine Frist — dieselbe Regel wie im Mitarbeiter-Dashboard.
  carryover_deadline?: string | null;
  taken_before_days?: number | null; // Urlaub vor dem Start von PraxisZeit, im Rest schon abgezogen
}

interface UserDetails {
  id: string;
  username: string;
  email: string | null;
  role: 'admin' | 'employee';
  vacation_days: number;
  track_hours: boolean;
  // F011: der heute gültige Vertrag (Teil A) — gewinnt vor der User-Zeile.
  schedule_today?: { track_hours?: boolean | null; vacation_days?: number | null } | null;
}

// calc-09: gesperrter Speicher (privates Fenster, blockierte Site-Daten) darf nicht werfen.
function readViewMode(): 'month' | 'week' {
  try {
    return localStorage.getItem('adminDashboardViewMode') === 'week' ? 'week' : 'month';
  } catch {
    return 'month';
  }
}

/** Vorschlag für „Neuer Eintrag“: heute, in einem anderen Monat dessen letzter Tag. */
function proposedEntryDate(month: string): string {
  const today = format(new Date(), 'yyyy-MM-dd');
  return today.startsWith(month) ? today : format(endOfMonth(parseISO(`${month}-01`)), 'yyyy-MM-dd');
}

const YEAR_HINT = 'Bitte ein Jahr zwischen 2000 und 2100 eingeben.';

/** Hinweis statt alter Zahlen, wenn der Abruf für den gewählten Zeitraum scheitert. */
function LoadError({ text, onRetry }: { text: string; onRetry: () => void }) {
  return (
    <div className="flex flex-col items-center gap-3 text-center">
      <p className="text-sm text-red-600">{text}</p>
      <button
        type="button"
        onClick={onRetry}
        className="bg-primary hover:bg-primary-dark text-white px-4 py-2 rounded-lg text-sm transition"
      >
        Erneut laden
      </button>
    </div>
  );
}

// calc-13: Die Berichte liefern Listen; die Zahl ausgeblendeter Personen mit Daten
// im Zeitraum steht im Antwortkopf (wie `hidden_with_data_count` der ArbZG-Berichte).
function hiddenCountFromHeaders(headers: unknown): number {
  const raw = (headers as Record<string, unknown> | undefined)?.['x-hidden-with-data-count'];
  const n = Number(raw);
  return Number.isFinite(n) && n > 0 ? n : 0;
}

function HiddenStaffHint({ count }: { count: number }) {
  if (count <= 0) return null;
  return (
    <p className="mb-3 text-sm text-amber-700" data-testid="hidden-staff-hint">
      {count === 1 ? '1 ausgeblendete:r Mitarbeiter:in' : `${count} ausgeblendete Mitarbeitende`} mit Einträgen im
      Zeitraum {count === 1 ? 'ist' : 'sind'} nicht enthalten – in den Dateien unter „Berichte“ lassen sie sich
      über „Ausgeblendete Mitarbeitende einbeziehen“ aufnehmen.
    </p>
  );
}

export default function AdminDashboard() {
  const [report, setReport] = useState<EmployeeReport[]>([]);
  // calc-13: ausgeblendete Personen mit Daten im Zeitraum (Antwortkopf der Berichte)
  const [hiddenReport, setHiddenReport] = useState(0);
  const [hiddenYearly, setHiddenYearly] = useState(0);
  // #159: leitende MA (§18) verzerren den Schnitt — standardmäßig aus dem Ø ausschließen.
  const [includeExemptInAvg, setIncludeExemptInAvg] = useState(false);
  const [yearlyAbsences, setYearlyAbsences] = useState<YearlyAbsences[]>([]);
  // #501/Review F3: Abruf-Adresse, zu der `report` bzw. `yearlyAbsences` gehört.
  // Beim Umschalten bleibt die alte Liste im Zustand stehen, bis die neue Antwort
  // da ist (oder für immer, wenn die Anfrage scheitert) — gezeigt wird sie nur,
  // solange sie zur gewählten Ansicht passt, sonst Ladeanzeige bzw. Fehlerhinweis.
  const [loadedReportUrl, setLoadedReportUrl] = useState<string | null>(null);
  const [failedReportUrl, setFailedReportUrl] = useState<string | null>(null);
  const [loadedYearlyUrl, setLoadedYearlyUrl] = useState<string | null>(null);
  const [failedYearlyUrl, setFailedYearlyUrl] = useState<string | null>(null);
  const [currentMonth, setCurrentMonth] = useState(format(new Date(), 'yyyy-MM'));
  const [currentYear, setCurrentYear] = useState<number | ''>(new Date().getFullYear());
  const [selectedEmployee, setSelectedEmployee] = useState<EmployeeReport | null>(null);
  // #329: the detail modal is always MONTH-scoped (entries/audit/absences by month).
  // In week view the clicked row holds WEEK figures, so the summary cards read this
  // month-scoped row instead → header, cards and entry list stay on one scope.
  const [detailSummary, setDetailSummary] = useState<EmployeeReport | null>(null);
  const [selectedUserDetails, setSelectedUserDetails] = useState<UserDetails | null>(null);
  const [employeeTimeEntries, setEmployeeTimeEntries] = useState<TimeEntry[]>([]);
  const [employeeAbsences, setEmployeeAbsences] = useState<Absence[]>([]);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailFailed, setDetailFailed] = useState(false);
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const toast = useToast();
  const { confirmState, confirm, handleConfirm, handleCancel } = useConfirm();

  // Admin edit state
  const [editingEntryId, setEditingEntryId] = useState<string | null>(null);
  const [showNewEntryForm, setShowNewEntryForm] = useState(false);
  const [entryForm, setEntryForm] = useState({
    date: format(new Date(), 'yyyy-MM-dd'),
    start_time: '08:00',
    end_time: '17:00',
    break_minutes: 0,
    note: '',
    entry_type: 'work' as 'work' | 'sick' | 'training' | 'overtime' | 'other',
    absence_hours: 8,
    max_hours_reason: '',
  });
  const [maxHoursError, setMaxHoursError] = useState<string | null>(null);
  const [maxHoursFocus, setMaxHoursFocus] = useState(0);
  const { submitWithReasons, maxHoursDialog } = useMaxHoursReason();
  // Liegt der angezeigte Tag schon über 10 h (z. B. gestempelt), lässt sich die Begründung
  // im Formular nachtragen; bringt erst die Eingabe ihn darüber, fragt ein Dialog danach.
  const showMaxHoursReason = !!selectedEmployee && !selectedEmployee.exempt_from_arbzg
    && (!!editingEntryId || entryForm.entry_type === 'work')
    && creditedMinutes(employeeTimeEntries.filter((e) => e.date === entryForm.date)) > MAX_DAILY_MINUTES;
  const [auditLog, setAuditLog] = useState<any[]>([]);
  const [auditLoading, setAuditLoading] = useState(false);

  // Sorting & Filtering for monthly report
  const [sortField, setSortField] = useState<keyof EmployeeReport | ''>('');
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('asc');
  const [filterText, setFilterText] = useState('');
  // DSGVO Art. 9: Krankheitstage nur auf ausdrücklichen Opt-in zeigen — das löst
  // serverseitig ein Audit-Log aus (analog zum Reports-Export). Ohne Opt-in
  // liefert das Backend für Krank 0 / wird hier maskiert dargestellt.
  const [showHealthData, setShowHealthData] = useState(false);
  // #313: Soll-Basis — 'bis_heute' (bis zum letzten abgeschlossenen Arbeitstag,
  // kein Monatsanfangs-Minus) oder 'monatsende' (voller Monat).
  const [sollBasis, setSollBasis] = useState<'bis_heute' | 'monatsende'>('bis_heute');
  // #329: Monat ↔ Woche umschalten. Auswahl persistiert pro Browser-User.
  const [viewMode, setViewMode] = useState<'month' | 'week'>(readViewMode);
  const [currentWeek, setCurrentWeek] = useState<string>(() => isoWeekMonday());

  const changeViewMode = (mode: 'month' | 'week') => {
    setViewMode(mode);
    try { localStorage.setItem('adminDashboardViewMode', mode); } catch { /* Speicher gesperrt: nur Komfort */ }
  };

  // Monat der Mitarbeiter-Detailansicht (monatsbasiert): in der Wochenansicht der
  // des Montags. Abgeleitet statt nur beim Blättern mitgeführt — sonst zeigte das
  // Fenster beim ersten Öffnen am 01.01. (KW 53) den leeren Januar.
  const detailMonth = viewMode === 'week' ? currentWeek.slice(0, 7) : currentMonth;

  // Bei Wochenwechsel auch den Monat mitführen, damit ein Wechsel zur Monatsansicht
  // beim betrachteten Zeitraum bleibt.
  const handleWeekChange = (mondayIso: string) => {
    setCurrentWeek(mondayIso);
    setCurrentMonth(mondayIso.slice(0, 7));
  };

  const healthParam = showHealthData ? '&include_health_data=true' : '';
  const reportUrl = viewMode === 'week'
    ? `/admin/reports/weekly?week_start=${currentWeek}${healthParam}&soll_basis=${sollBasis}`
    : `/admin/reports/monthly?month=${currentMonth}${healthParam}&soll_basis=${sollBasis}`;
  const reportReady = loadedReportUrl === reportUrl;
  const reportFailed = !reportReady && failedReportUrl === reportUrl;
  const reportLoading = !reportReady && !reportFailed;

  // Erst ein vollständig eingetipptes Jahr löst einen Abruf aus (calc-10).
  const selectedYear = isValidYear(currentYear) ? currentYear : null;
  const yearlyUrl = selectedYear === null
    ? null
    : `/admin/reports/yearly-absences?year=${selectedYear}${healthParam}`;
  const yearlyReady = yearlyUrl !== null && loadedYearlyUrl === yearlyUrl;
  const yearlyFailed = yearlyUrl !== null && !yearlyReady && failedYearlyUrl === yearlyUrl;

  // Refs: ein Nachladen aus einem älteren Ablauf (Speichern, Löschen) holt immer
  // den gerade gezeigten Zeitraum, nicht den vom Beginn des Ablaufs.
  const reportUrlRef = useRef(reportUrl);
  useEffect(() => {
    reportUrlRef.current = reportUrl;
    fetchReport();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reportUrl]);

  useEffect(() => {
    // Re-fetch des offenen Mitarbeiters bei Monatswechsel. selectedEmployee ist
    // bewusst KEINE Dependency: die Auswahl löst ihren eigenen Fetch aus, hier als
    // Dep ergänzt würde es doppelt fetchen. Der Effect erfasst das aktuelle
    // selectedEmployee (läuft nur bei Änderung des Detailmonats).
    if (selectedEmployee) {
      fetchEmployeeDetails(selectedEmployee);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [detailMonth]);

  const yearlyUrlRef = useRef(yearlyUrl);
  useEffect(() => {
    yearlyUrlRef.current = yearlyUrl;
    fetchYearlyAbsences();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [yearlyUrl]);

  // C-2: Out-of-order-Schutz bei schnellem Monatswechsel (Last-Write-Wins).
  const reportSeq = useRef(0);
  // Liefert die gesetzten Zeilen zurück (null, wenn überholt oder gescheitert) —
  // refreshReportAndDetailSummary liest daraus im Monatsmodus die Modal-Kacheln.
  const fetchReport = async (): Promise<EmployeeReport[] | null> => {
    const seq = ++reportSeq.current;
    const url = reportUrlRef.current;
    setFailedReportUrl(null);
    try {
      const response = await apiClient.get(url);
      if (seq !== reportSeq.current) return null;
      // #382: guard against a non-array 200 body (auth/proxy edge) — the render
      // calls report.filter/.map unconditionally and would white-screen.
      const rows: EmployeeReport[] = Array.isArray(response.data) ? response.data : [];
      setReport(rows);
      setHiddenReport(hiddenCountFromHeaders(response.headers));
      setLoadedReportUrl(url);
      return rows;
    } catch (error) {
      if (seq === reportSeq.current) {
        setFailedReportUrl(url);
        toast.error('Fehler beim Laden des Berichts');
      }
      return null;
    }
  };

  // C-2: Out-of-order-Schutz bei schnellem Jahreswechsel (Last-Write-Wins).
  const yearlySeq = useRef(0);
  const fetchYearlyAbsences = async () => {
    const seq = ++yearlySeq.current;
    const url = yearlyUrlRef.current;
    setFailedYearlyUrl(null);
    if (url === null) return; // Jahr noch nicht vollständig eingetippt
    try {
      const response = await apiClient.get(url);
      if (seq !== yearlySeq.current) return;
      // #382: same guard — yearlyAbsences.filter/.map run unconditionally in render.
      setYearlyAbsences(Array.isArray(response.data) ? response.data : []);
      setHiddenYearly(hiddenCountFromHeaders(response.headers));
      setLoadedYearlyUrl(url);
    } catch (error) {
      if (seq === yearlySeq.current) {
        setFailedYearlyUrl(url);
        toast.error('Fehler beim Laden der Jahresübersicht');
      }
    }
  };

  const [yearClosingOpen, setYearClosingOpen] = useState(false);
  // Abschluss und Nachtrag im Abschluss-Dialog ändern, für wen die Angabe noch fehlt.
  const [vacationStartKey, setVacationStartKey] = useState(0);
  // #627: Vorjahr mit Daten ohne Jahresabschluss (kommt mit dem Stand des Hinweises oben).
  const [previousYearOpen, setPreviousYearOpen] = useState<number | null>(null);

  // Der Übertrag ist Startwert des Überstundenkontos: auch die Monats-/Wochen-
  // übersicht auf derselben Seite zeigt danach andere Werte.
  const refreshAfterYearClosing = () => {
    setVacationStartKey((k) => k + 1);
    fetchYearlyAbsences();
    fetchReport();
  };

  const handleDeleteYearClosing = (year: number) => {
    confirm({
      title: `Jahresabschluss ${year} löschen`,
      message: `Alle Übernahmen (Überstunden + Resturlaub) für ${year + 1}, die durch den Jahresabschluss ${year} erzeugt wurden, werden unwiderruflich gelöscht.\n\nDies betrifft alle Mitarbeiter. Von Hand eingetragene Übernahmen für ${year + 1} bleiben erhalten.\n\nWirklich löschen?`,
      confirmLabel: 'Jahresabschluss löschen',
      variant: 'danger',
      onConfirm: async () => {
        try {
          const res = await apiClient.delete(`/admin/year-closing/${year}`);
          const count = res.data.deleted_count || 0;
          toast.success(`Jahresabschluss ${year} gelöscht: ${count} Übernahmen für ${year + 1} entfernt`);
          showResponseWarning(toast, res?.data); // R3-B2-01
          refreshAfterYearClosing();
        } catch (error: any) {
          toast.error(getErrorMessage(error, 'Fehler beim Löschen des Jahresabschlusses'));
        }
      },
    });
  };

  // C-2: Out-of-order-Schutz. Wechselt der Admin bei offenem Detail-Modal schnell
  // den Monat, läuft fetchEmployeeDetails erneut, während der alte Lauf noch
  // pendet — die langsamere Antwort würde sonst die Detaildaten des falschen
  // Monats setzen. Last-Write-Wins über detailSeq.
  const detailSeq = useRef(0);
  // Person und Monat des offenen Fensters. Speichern, Löschen und Anerkennen merken
  // sich beim Klick ihren eigenen Schlüssel und schreiben nach einem Wechsel nichts
  // mehr in das Fenster der anderen Person.
  const shownDetail = useRef<string | null>(null);
  const detailKey = (userId: string) => `${userId}|${detailMonth}`;
  const fetchEmployeeDetails = async (employee: EmployeeReport) => {
    const seq = ++detailSeq.current;
    shownDetail.current = detailKey(employee.user_id);
    setSelectedEmployee(employee);
    // Month mode: the clicked row IS the monthly row. Week mode: fetch the month
    // row so the modal's Soll/Ist/Saldo cards match its monthly header + entry list.
    setDetailSummary(viewMode === 'week' ? null : employee);
    setDetailFailed(false);
    setDetailLoading(true);
    try {
      const [year] = detailMonth.split('-');

      if (viewMode === 'week') {
        const monthly = await apiClient.get(
          `/admin/reports/monthly?month=${detailMonth}${healthParam}&soll_basis=${sollBasis}`,
        );
        if (seq !== detailSeq.current) return;
        // Fehlt die Person im Monat (z. B. Eintritt am 01.01. in KW 53), bleiben die
        // Kacheln leer — die Wochenwerte gehören nicht unter die Monatsüberschrift.
        const monthlyRows: EmployeeReport[] = Array.isArray(monthly.data) ? monthly.data : []; // #382
        setDetailSummary(monthlyRows.find((r) => r.user_id === employee.user_id) ?? null);
      }

      // Fetch user details
      const userResponse = await apiClient.get(`/admin/users/${employee.user_id}`);
      if (seq !== detailSeq.current) return;
      setSelectedUserDetails(userResponse.data);

      // Fetch time entries
      const entriesResponse = await apiClient.get('/time-entries', {
        params: {
          user_id: employee.user_id,
          month: detailMonth
        }
      });
      if (seq !== detailSeq.current) return;
      setEmployeeTimeEntries(Array.isArray(entriesResponse.data) ? entriesResponse.data : []); // #382

      // Fetch absences
      const absencesResponse = await apiClient.get('/absences', {
        params: {
          user_id: employee.user_id,
          year: parseInt(year)
        }
      });
      if (seq !== detailSeq.current) return;
      setEmployeeAbsences(Array.isArray(absencesResponse.data) ? absencesResponse.data : []); // #382

      // Fetch audit log
      fetchAuditForUser(employee.user_id);
    } catch (error) {
      if (seq === detailSeq.current) {
        setDetailFailed(true);
        toast.error('Fehler beim Laden der Mitarbeiterdaten');
      }
    } finally {
      if (seq === detailSeq.current) setDetailLoading(false);
    }
  };

  // Review Task 15: nach einer Änderung an den Einträgen (Speichern, Löschen,
  // Anerkennen) den Bericht UND die Kacheln Soll/Ist/Saldo/Überstunden kum. des
  // Detail-Modals neu laden. Die Kacheln lesen detailSummary — im Monatsmodus die
  // beim Öffnen angeklickte Zeile, im Wochenmodus die nachgeladene Monatszeile
  // (#329). fetchReport() ersetzt nur `report`; ohne diesen Schritt stünden Ist
  // und Saldo im Modal auf dem alten Wert, direkt über der schon geänderten
  // Eintragszeile. Im Monatsmodus ist der Bericht bereits die Monatszeile — kein
  // zweiter Abruf.
  const refreshReportAndDetailSummary = async () => {
    const employee = selectedEmployee;
    const seq = detailSeq.current;
    const reportRows = fetchReport();
    if (!employee || shownDetail.current !== detailKey(employee.user_id)) return;
    let monthlyRows: EmployeeReport[] | null;
    if (viewMode === 'week') {
      try {
        const monthly = await apiClient.get(
          `/admin/reports/monthly?month=${detailMonth}${healthParam}&soll_basis=${sollBasis}`,
        );
        monthlyRows = Array.isArray(monthly.data) ? monthly.data : null; // #382
      } catch {
        return; // Kacheln bleiben stehen; der Wochenbericht meldet Ladefehler selbst.
      }
    } else {
      monthlyRows = await reportRows;
    }
    // C-2: inzwischen ein anderer Mitarbeiter/Monat geöffnet → nichts überschreiben.
    if (seq !== detailSeq.current || !monthlyRows) return;
    const row = monthlyRows.find((r) => r.user_id === employee.user_id);
    if (row) setDetailSummary(row);
  };

  const closeDetail = () => {
    shownDetail.current = null;
    detailSeq.current++; // laufende Antworten gehören zum geschlossenen Fenster
    setSelectedEmployee(null);
    setDetailSummary(null);
    setSelectedUserDetails(null);
    setEmployeeTimeEntries([]);
    setEmployeeAbsences([]);
    setEditingEntryId(null);
    setShowNewEntryForm(false);
    setAuditLog([]);
  };

  const fetchAuditForUser = async (userId: string) => {
    const seq = detailSeq.current;
    setAuditLoading(true);
    try {
      // #284: only real changes (create/update/delete) belong in the per-employee
      // change log — access/system events (e.g. DSGVO read-access markers written
      // on every open) otherwise piled up here, rendered as phantom "Gelöscht".
      const response = await apiClient.get(`/admin/audit-log?user_id=${userId}&month=${detailMonth}&changes_only=true`);
      if (seq !== detailSeq.current) return;
      setAuditLog(Array.isArray(response.data) ? response.data : []); // #382
    } catch (error) {
      if (seq === detailSeq.current) toast.error('Fehler beim Laden des Audit-Logs');
    } finally {
      if (seq === detailSeq.current) setAuditLoading(false);
    }
  };

  // Nach Speichern, Löschen, Anerkennen: Einträge, Abwesenheiten und Protokoll des
  // Fensters (nur, wenn es noch dieselbe Person zeigt), dazu Monatsbericht samt
  // Kacheln (Ist, Saldo, Urlaub/Krank) und Jahresübersicht (C-2).
  const reloadAfterEntryChange = async (employee: EmployeeReport) => {
    const isShown = () => shownDetail.current === detailKey(employee.user_id);
    if (isShown()) {
      const entriesResponse = await apiClient.get('/time-entries', {
        params: { user_id: employee.user_id, month: detailMonth },
      });
      if (isShown()) setEmployeeTimeEntries(Array.isArray(entriesResponse.data) ? entriesResponse.data : []); // #382
    }
    if (isShown()) {
      const absencesResponse = await apiClient.get('/absences', {
        params: { user_id: employee.user_id, year: detailMonth.split('-')[0] },
      });
      if (isShown()) setEmployeeAbsences(Array.isArray(absencesResponse.data) ? absencesResponse.data : []); // #382
    }
    if (isShown()) fetchAuditForUser(employee.user_id);
    void refreshReportAndDetailSummary();
    fetchYearlyAbsences();
  };

  const handleAdminEditEntry = (entry: TimeEntry) => {
    setEditingEntryId(entry.id);
    setShowNewEntryForm(false);
    setEntryForm({
      date: entry.date,
      start_time: formatClockTime(entry.start_time, '08:00'),
      end_time: editableEnd(entry) ?? '17:00',
      break_minutes: entry.break_minutes,
      note: entry.note || '',
      entry_type: 'work',
      absence_hours: 8,
      max_hours_reason: entry.max_hours_exception_reason ?? '',
    });
    setMaxHoursError(null);
  };

  const handleAdminSaveEntry = async () => {
    if (!selectedEmployee) return;
    const maxHoursReason = showMaxHoursReason ? entryForm.max_hours_reason.trim() : '';
    const reasonError = optionalMaxHoursReasonError(maxHoursReason);
    setMaxHoursError(reasonError);
    if (reasonError) {
      setMaxHoursFocus((k) => k + 1);
      return;
    }
    try {
      if (entryForm.entry_type === 'work') {
        // Normal time entry — #200: §4-Pausen-Ausnahme per Retry mit Begründung.
        const base = {
          date: entryForm.date,
          start_time: entryForm.start_time,
          end_time: entryForm.end_time,
          break_minutes: entryForm.break_minutes,
          note: entryForm.note,
          ...(maxHoursReason ? { max_hours_exception_reason: maxHoursReason } : {}),
        };
        // Release-Review 1.19.1: die Antwort BINDEN. Der Callback gab bisher
        // nichts zurück, und der äußere Aufruf wertete nichts aus — die weichen
        // Warnungen dieser beiden Endpunkte (§3-Tagesgrenze, §6-Nachtarbeit,
        // dokumentierte §4-Ausnahme und seit #462 die Fenster-Kappung) wurden
        // erzeugt, ausgeliefert und im Browser weggeworfen. Genau auf dieser
        // Fläche hatte der Melder die stille Änderung bemerkt.
        const res = await submitWithReasons(async (extra) => {
          if (editingEntryId) {
            return apiClient.put(`/admin/time-entries/${editingEntryId}`, { ...base, ...extra });
          }
          return apiClient.post(`/admin/users/${selectedEmployee.user_id}/time-entries`, { ...base, ...extra });
        });
        toast.success(editingEntryId ? 'Eintrag aktualisiert' : 'Eintrag erstellt');
        showArbzgWarnings(toast, res?.data?.warnings);
      } else {
        // Absence entry (sick, training, overtime comp, other)
        await apiClient.post('/absences', {
          user_id: selectedEmployee.user_id,
          date: entryForm.date,
          type: entryForm.entry_type,
          hours: entryForm.absence_hours,
          note: entryForm.note || null,
        });
        toast.success('Abwesenheit erstellt');
      }
      if (shownDetail.current === detailKey(selectedEmployee.user_id)) {
        setEditingEntryId(null);
        setShowNewEntryForm(false);
      }
      await reloadAfterEntryChange(selectedEmployee);
    } catch (error: any) {
      toast.error(getErrorMessage(error, 'Fehler beim Speichern'));
    }
  };

  // Spec 13.3: nach „Anerkennen" Einträge, Abwesenheiten, Protokoll, Monatsbericht
  // (samt Modal-Kacheln) und Jahresübersicht neu laden — wie nach Speichern/Löschen
  // (C-2): Anerkennen erhöht das Ist und damit „Überstunden Jahr" (get_ytd_summary)
  // und gleicht eine Abwesenheit am selben Tag an (F1, Gesamtreview 1.20 Fund 1).
  const reloadEmployeeEntries = async () => {
    if (!selectedEmployee) return;
    try {
      await reloadAfterEntryChange(selectedEmployee);
    } catch {
      toast.error('Fehler beim Laden der Mitarbeiterdaten');
    }
  };

  const handleAdminDeleteEntry = (entryId: string) => {
    confirm({
      title: 'Eintrag löschen',
      message: 'Möchten Sie diesen Zeiteintrag löschen? Die Änderung wird im Audit-Log protokolliert.',
      confirmLabel: 'Löschen',
      variant: 'danger',
      onConfirm: async () => {
        try {
          const delRes = await apiClient.delete(`/admin/time-entries/${entryId}`);
          toast.success('Eintrag gelöscht');
          showResponseWarning(toast, delRes?.data); // abgeschlossenes Jahr (R2-F-04)
          if (selectedEmployee) await reloadAfterEntryChange(selectedEmployee);
        } catch (error) {
          toast.error('Fehler beim Löschen');
        }
      },
    });
  };

  // Sorting function
  const handleSort = (field: keyof EmployeeReport) => {
    if (sortField === field) {
      setSortDirection(sortDirection === 'asc' ? 'desc' : 'asc');
    } else {
      setSortField(field);
      setSortDirection('asc');
    }
  };

  // Filter and sort report
  const periodRows = reportReady ? report : [];
  const filteredAndSortedReport = periodRows
    .filter(emp => {
      if (!filterText) return true;
      const searchLower = filterText.toLowerCase();
      return (
        emp.first_name.toLowerCase().includes(searchLower) ||
        emp.last_name.toLowerCase().includes(searchLower)
      );
    })
    .sort((a, b) => {
      if (!sortField) return 0;

      const aValue = a[sortField];
      const bValue = b[sortField];

      if (aValue === undefined || bValue === undefined) return 0;

      let comparison = 0;
      if (typeof aValue === 'string' && typeof bValue === 'string') {
        comparison = aValue.localeCompare(bValue);
      } else if (typeof aValue === 'number' && typeof bValue === 'number') {
        comparison = aValue - bValue;
      }

      return sortDirection === 'asc' ? comparison : -comparison;
    });

  // #402: Spalte „Überstd. Jahresende" nur zeigen, wenn mind. ein MA künftigen
  // Freizeitausgleich hat (Kundenwunsch: optional, sonst kein zusätzliches Rauschen).
  const showYearEndCol = filteredAndSortedReport.some(
    (e) => e.projected_year_end_overtime != null,
  );

  const totalEmployees = periodRows.length;
  // #159: Ø Saldo wahlweise ohne leitende Angestellte (Default) — verhindert
  // dass wenige MA mit vielen Stunden den Schnitt verzerren.
  // Finding 14 (Review 2026-07-14): track_hours=false-MA (#191, kein Soll/Ist)
  // haben immer Saldo 0 → IMMER aus dem Schnitt ausschließen (unabhängig vom
  // "Leitende MA einrechnen"-Toggle, der nur exempt_from_arbzg steuert), sonst
  // verwässern sie den Durchschnitt Richtung 0.
  const exemptCount = periodRows.filter((emp) => emp.exempt_from_arbzg).length;
  const avgRows = periodRows.filter(
    (emp) => emp.track_hours !== false && (includeExemptInAvg || !emp.exempt_from_arbzg)
  );
  const avgBalance = avgRows.length > 0
    ? avgRows.reduce((sum, emp) => sum + emp.balance, 0) / avgRows.length
    : 0;

  // Vertragsangaben im Detailfenster aus der Monatszeile, wenn es sie gibt (#329).
  const monthRow = detailSummary ?? selectedEmployee;
  const yearlyErrorText = `Die Jahresübersicht ${selectedYear} konnte nicht geladen werden.`;
  const reportErrorText = `Der Bericht konnte nicht geladen werden (${
    viewMode === 'week' ? weekLabel(currentWeek) : formatMonthYearDe(currentMonth)
  }).`;
  // Kacheln ohne Werte des gewählten Zeitraums: Zustand statt einer Zahl.
  const tilePlaceholder = reportReady ? null : (
    <p className={`text-base ${reportFailed ? 'text-red-600' : 'text-gray-500'}`}>
      {reportFailed ? 'Nicht geladen' : 'Wird geladen…'}
    </p>
  );

  const takenBefore = yearlyReady ? yearlyAbsences.filter((e) => (e.taken_before_days ?? 0) > 0) : [];

  return (
    <div>
      {yearClosingOpen && (
        <YearClosingDialog
          onClose={() => setYearClosingOpen(false)}
          onCreated={refreshAfterYearClosing}
          onVacationStartSaved={refreshAfterYearClosing}
        />
      )}
      <ConfirmDialog
        isOpen={confirmState.isOpen}
        title={confirmState.title}
        message={confirmState.message}
        confirmLabel={confirmState.confirmLabel}
        variant={confirmState.variant}
        onConfirm={handleConfirm}
        onCancel={handleCancel}
      />
      {maxHoursDialog}
      <h1 className="text-3xl font-bold text-gray-900 mb-8">Admin-Dashboard</h1>

      <UpdateBanner />

      {/* #540 (A1-04): automatisch geschlossene Einträge ohne tatsächliches Ende */}
      <AutoClosedEntriesCard />

      {/* Start mitten im Jahr: fehlender Urlaub vor dem Start, oben, damit ihn niemand übersieht */}
      <VacationStartNotice
        refreshKey={vacationStartKey}
        onSaved={() => { void fetchYearlyAbsences(); }}
        onPreviousYearOpen={setPreviousYearOpen}
      />

      {/* Stats */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
        <div className="bg-white rounded-xl shadow-xs border border-gray-200 p-6">
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-sm font-medium text-gray-600">Mitarbeitende</h3>
            <Users className="text-primary" size={24} />
          </div>
          {tilePlaceholder ?? <p className="text-3xl font-bold text-gray-900">{totalEmployees}</p>}
        </div>

        <div className="bg-white rounded-xl shadow-xs border border-gray-200 p-6">
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-sm font-medium text-gray-600">Ø Saldo ({viewMode === 'week' ? 'Woche' : 'Monat'})</h3>
            <TrendingUp
              className={!reportReady ? 'text-gray-400' : avgBalance >= 0 ? 'text-green-700' : 'text-red-600'}
              size={24}
            />
          </div>
          {tilePlaceholder ?? (avgRows.length === 0 ? (
            <p className="text-3xl font-bold text-gray-400" title="Keine Mitarbeitenden in der Berechnung">—</p>
          ) : (
            <p className={`text-3xl font-bold ${avgBalance >= 0 ? 'text-green-700' : 'text-red-600'}`}>
              {avgBalance >= 0 ? '+' : ''}
              {formatHoursHM(avgBalance)}
            </p>
          ))}
          {exemptCount > 0 && (
            <>
              <p className="text-xs text-gray-400 mt-0.5">
                {includeExemptInAvg ? 'inkl. leitende MA' : 'ohne leitende MA'}
              </p>
              <label className="mt-2 flex items-center gap-2 text-xs text-gray-500 cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeExemptInAvg}
                  onChange={(e) => setIncludeExemptInAvg(e.target.checked)}
                  className="w-3.5 h-3.5 rounded-sm border-gray-300 text-primary focus:ring-primary"
                />
                Leitende MA einrechnen ({exemptCount})
              </label>
            </>
          )}
        </div>

        <div className="bg-white rounded-xl shadow-xs border border-gray-200 p-6">
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-sm font-medium text-gray-600">{viewMode === 'week' ? 'Woche' : 'Monat'}</h3>
            <Clock className="text-primary" size={24} />
          </div>
          <p className="text-xl font-bold text-gray-900">
            {viewMode === 'week'
              ? weekLabel(currentWeek)
              : formatMonthYearDe(currentMonth)}
          </p>
        </div>
      </div>

      {/* Period selector: Monat ↔ Woche umschalten (#329) */}
      <div className="flex items-center gap-3 mb-6 flex-wrap">
        <div
          className="inline-flex rounded-xl border border-gray-300 overflow-hidden"
          role="group"
          aria-label="Zeitraum-Ansicht"
        >
          <button
            onClick={() => changeViewMode('month')}
            aria-pressed={viewMode === 'month'}
            className={`px-4 py-2 text-sm font-medium transition ${
              viewMode === 'month' ? 'bg-primary text-white' : 'bg-white text-gray-700 hover:bg-muted'
            }`}
          >
            Monat
          </button>
          <button
            onClick={() => changeViewMode('week')}
            aria-pressed={viewMode === 'week'}
            className={`px-4 py-2 text-sm font-medium transition ${
              viewMode === 'week' ? 'bg-primary text-white' : 'bg-white text-gray-700 hover:bg-muted'
            }`}
          >
            Woche
          </button>
        </div>
        {viewMode === 'week' ? (
          <WeekSelector value={currentWeek} onChange={handleWeekChange} />
        ) : (
          <MonthSelector value={currentMonth} onChange={setCurrentMonth} />
        )}
      </div>

      {/* Filter Input */}
      <div className="bg-white rounded-xl shadow-xs border border-gray-200 p-4 mb-4">
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" size={20} aria-hidden="true" />
          <label htmlFor="employee-search" className="sr-only">Mitarbeitende suchen</label>
          <input
            id="employee-search"
            type="text"
            placeholder="Suche nach Name..."
            value={filterText}
            onChange={(e) => setFilterText(e.target.value)}
            className="w-full pl-10 pr-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary focus:border-transparent"
          />
        </div>
      </div>

      <HiddenStaffHint count={reportReady ? hiddenReport : 0} />

      {/* Employee Table */}
      <div className="bg-white rounded-xl shadow-xs border border-gray-200 overflow-hidden">
        <div className="px-6 py-4 border-b border-gray-200 flex items-center justify-between gap-4 flex-wrap">
          <h2 className="text-lg font-semibold">{viewMode === 'week' ? 'Wochenübersicht' : 'Monatsübersicht'}</h2>
          {/* #313: Soll-Basis umschalten — bis heute (kein Anfangs-Minus) oder voller Zeitraum. */}
          <div className="flex items-center gap-1">
            <label className="flex items-center gap-2 text-sm text-gray-600">
              Soll:
              <select
                value={sollBasis}
                onChange={(e) => setSollBasis(e.target.value as 'bis_heute' | 'monatsende')}
                className="rounded border border-gray-300 text-sm py-1"
                title="Soll nur bis zum letzten abgeschlossenen Arbeitstag oder für den vollen Zeitraum"
              >
                <option value="bis_heute">bis heute</option>
                <option value="monatsende">{viewMode === 'week' ? 'volle Woche' : 'Monatsende'}</option>
              </select>
            </label>
            <HandbookHint hintId="admin-target-basis" />
          </div>
          {/* DSGVO Art. 9: Krankheitstage nur auf ausdrücklichen Opt-in zeigen
              (löst serverseitig einen Audit-Log-Eintrag aus). */}
          <label className="flex items-center gap-2 text-sm text-gray-600 cursor-pointer">
            <input
              type="checkbox"
              checked={showHealthData}
              onChange={(e) => setShowHealthData(e.target.checked)}
              className="rounded border-gray-300"
            />
            Krankheitstage anzeigen <span className="text-gray-400">(Art. 9 DSGVO – wird protokolliert)</span>
          </label>
        </div>
        
        {/* Desktop Table */}
        <div className="hidden lg:block overflow-x-auto">
          <table className="w-full">
            <thead className="bg-gray-50 border-b border-gray-200">
              <tr>
                <th
                  className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase cursor-pointer hover:bg-gray-100 transition"
                  onClick={() => handleSort('last_name')}
                >
                  <div className="flex items-center space-x-1">
                    <span>Name</span>
                    {sortField === 'last_name' && (
                      sortDirection === 'asc' ? <ArrowUp size={14} /> : <ArrowDown size={14} />
                    )}
                  </div>
                </th>
                <th
                  className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase cursor-pointer hover:bg-gray-100 transition"
                  onClick={() => handleSort('weekly_hours')}
                >
                  <div className="flex items-center space-x-1">
                    <span>Wochenstd.</span>
                    {sortField === 'weekly_hours' && (
                      sortDirection === 'asc' ? <ArrowUp size={14} /> : <ArrowDown size={14} />
                    )}
                  </div>
                </th>
                <th
                  className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase cursor-pointer hover:bg-gray-100 transition"
                  onClick={() => handleSort('target_hours')}
                >
                  <div className="flex items-center space-x-1">
                    <span>Soll</span>
                    {sortField === 'target_hours' && (
                      sortDirection === 'asc' ? <ArrowUp size={14} /> : <ArrowDown size={14} />
                    )}
                  </div>
                </th>
                <th
                  className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase cursor-pointer hover:bg-gray-100 transition"
                  onClick={() => handleSort('actual_hours')}
                >
                  <div className="flex items-center space-x-1">
                    <span>Ist</span>
                    {sortField === 'actual_hours' && (
                      sortDirection === 'asc' ? <ArrowUp size={14} /> : <ArrowDown size={14} />
                    )}
                  </div>
                </th>
                <th
                  className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase cursor-pointer hover:bg-gray-100 transition"
                  onClick={() => handleSort('balance')}
                >
                  <div className="flex items-center space-x-1">
                    <span>Saldo</span>
                    {sortField === 'balance' && (
                      sortDirection === 'asc' ? <ArrowUp size={14} /> : <ArrowDown size={14} />
                    )}
                  </div>
                </th>
                <th
                  className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase cursor-pointer hover:bg-gray-100 transition"
                  onClick={() => handleSort('overtime_cumulative')}
                >
                  <div className="flex items-center space-x-1">
                    <span>Überstd. kum.</span>
                    {sortField === 'overtime_cumulative' && (
                      sortDirection === 'asc' ? <ArrowUp size={14} /> : <ArrowDown size={14} />
                    )}
                  </div>
                </th>
                {/* #402: projizierter Saldo zum Jahresende (nur wenn künftiger Freizeitausgleich existiert) */}
                {showYearEndCol && (
                  <th
                    className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase"
                    title="Voraussichtlicher Überstundensaldo am 31.12. = Überstd. kum. abzüglich bereits feststehenden künftigen Freizeitausgleichs"
                  >
                    Überstd. Jahresende
                  </th>
                )}
                <th
                  className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase cursor-pointer hover:bg-gray-100 transition"
                  onClick={() => handleSort('vacation_used_days')}
                >
                  <div className="flex items-center space-x-1">
                    <span>Urlaub (Tage)</span>
                    {sortField === 'vacation_used_days' && (
                      sortDirection === 'asc' ? <ArrowUp size={14} /> : <ArrowDown size={14} />
                    )}
                  </div>
                </th>
                <th
                  className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase cursor-pointer hover:bg-gray-100 transition"
                  onClick={() => handleSort('sick_days')}
                >
                  <div className="flex items-center space-x-1">
                    <span>Krank (Tage)</span>
                    {sortField === 'sick_days' && (
                      sortDirection === 'asc' ? <ArrowUp size={14} /> : <ArrowDown size={14} />
                    )}
                  </div>
                </th>
                <th className="px-6 py-3"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200">
              {reportLoading ? (
                <tr>
                  <td colSpan={9} className="px-6 py-8 text-center">
                    <LoadingSpinner text="Lade Daten..." />
                  </td>
                </tr>
              ) : reportFailed ? (
                <tr>
                  <td colSpan={9} className="px-6 py-8">
                    <LoadError text={reportErrorText} onRetry={() => { void fetchReport(); }} />
                  </td>
                </tr>
              ) : filteredAndSortedReport.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-6 py-4 text-center text-gray-500">
                    {filterText ? 'Keine Mitarbeitenden gefunden' : 'Keine Daten verfügbar'}
                  </td>
                </tr>
              ) : (
                filteredAndSortedReport.map((emp) => (
                  <tr
                    key={emp.user_id}
                    className="hover:bg-gray-50 cursor-pointer focus:outline-hidden focus:bg-blue-50 focus-visible:outline-2 focus-visible:outline-solid focus-visible:-outline-offset-2 focus-visible:outline-primary"
                    onClick={() => fetchEmployeeDetails(emp)}
                    onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fetchEmployeeDetails(emp); } }}
                    tabIndex={0}
                    role="button"
                    aria-label={`Details für ${emp.last_name}, ${emp.first_name} anzeigen`}
                  >
                    <td className="px-6 py-4 text-sm font-medium text-gray-900">
                      {emp.last_name}, {emp.first_name}
                    </td>
                    <td className="px-6 py-4 text-sm text-gray-900">
                      {deHoursExact(emp.weekly_hours)}
                      {formatWeeklyHoursChanges(emp.weekly_hours_changes, emp.weekly_hours_rotation) && (
                        <span
                          className="block text-xs text-amber-700"
                          // #431: nicht mehr nur „die Wochenstunden" — bei einem
                          // individuellen Tagesplan kann sich das Tagessoll bei
                          // gleicher Wochensumme verschoben haben.
                          title="Die vereinbarte Arbeitszeit hat sich im Berichtszeitraum geändert"
                        >
                          {formatWeeklyHoursChanges(emp.weekly_hours_changes, emp.weekly_hours_rotation)}
                        </span>
                      )}
                    </td>
                    <td className="px-6 py-4 text-sm text-gray-900">{withoutHours(emp) ? <NoHours /> : formatHoursHM(emp.target_hours)}</td>
                    <td className="px-6 py-4 text-sm text-gray-900">{withoutHours(emp) ? <NoHours /> : formatHoursHM(emp.actual_hours)}</td>
                    <td className="px-6 py-4 text-sm">
                      {withoutHours(emp) ? <NoHours /> : (
                        <span className={emp.balance >= 0 ? 'text-green-700' : 'text-red-600'}>
                          {emp.balance >= 0 ? '+' : ''}
                          {formatHoursHM(emp.balance)}
                        </span>
                      )}
                    </td>
                    <td className="px-6 py-4 text-sm">
                      {withoutHours(emp) ? <NoHours /> : (
                        <span className={emp.overtime_cumulative >= 0 ? 'text-green-700' : 'text-red-600'}>
                          {emp.overtime_cumulative >= 0 ? '+' : ''}
                          {formatHoursHM(emp.overtime_cumulative)}
                          {!!emp.paid_out_hours && (
                            <span className="block text-xs text-gray-500">{formatHoursHM(emp.paid_out_hours)} ausgezahlt</span>
                          )}
                        </span>
                      )}
                    </td>
                    {/* #402: proj. Jahresende-Saldo, grau (auch bei Minus – Kundenwunsch); „—" wenn kein künftiger Ausgleich */}
                    {showYearEndCol && (
                      <td className="px-6 py-4 text-sm">
                        {emp.projected_year_end_overtime != null ? (
                          <span className="text-gray-500">
                            {emp.projected_year_end_overtime >= 0 ? '+' : ''}
                            {formatHoursHM(emp.projected_year_end_overtime)}
                          </span>
                        ) : (
                          <span className="text-gray-300">—</span>
                        )}
                      </td>
                    )}
                    <td className="px-6 py-4 text-sm text-gray-900">{formatFixedDe(emp.vacation_used_days, 1)}</td>
                    {/* data-testid: die Krank-Spalte wird per E2E auf die DSGVO-Maskierung
                        geprüft. Über die Spaltenposition war das zweimal brüchig — zuletzt,
                        als 1.16.0 die Spalte "Jahresende (proj.)" ergänzte, die für
                        Mitarbeitende ohne künftigen Freizeitausgleich ebenfalls "—" rendert. */}
                    <td data-testid="sick-days-cell" className="px-6 py-4 text-sm text-gray-900">{showHealthData ? formatFixedDe(emp.sick_days, 1) : '—'}</td>
                    <td className="px-6 py-4 text-right">
                      <ChevronRight size={20} className="text-gray-400 inline" />
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Mobile Cards */}
        <div className="lg:hidden">
          {reportLoading ? (
            <div className="p-6 flex justify-center">
              <LoadingSpinner text="Lade Daten..." />
            </div>
          ) : reportFailed ? (
            <div className="p-6">
              <LoadError text={reportErrorText} onRetry={() => { void fetchReport(); }} />
            </div>
          ) : filteredAndSortedReport.length === 0 ? (
            <div className="p-6 text-center text-gray-500">
              {filterText ? 'Keine Mitarbeitenden gefunden' : 'Keine Daten verfügbar'}
            </div>
          ) : (
            <div className="divide-y divide-gray-200">
              {filteredAndSortedReport.map((emp) => (
                <div
                  key={emp.user_id}
                  className="p-4 hover:bg-gray-50 cursor-pointer transition focus:outline-hidden focus:bg-blue-50 focus-visible:outline-2 focus-visible:outline-solid focus-visible:-outline-offset-2 focus-visible:outline-primary"
                  onClick={() => fetchEmployeeDetails(emp)}
                  onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fetchEmployeeDetails(emp); } }}
                  tabIndex={0}
                  role="button"
                  aria-label={`Details für ${emp.last_name}, ${emp.first_name} anzeigen`}
                >
                  <div className="flex justify-between items-start mb-3">
                    <div className="flex-1">
                      <p className="font-semibold text-gray-900">
                        {emp.last_name}, {emp.first_name}
                      </p>
                      <p className="text-sm text-gray-500">{deHoursExact(emp.weekly_hours)} Std./Woche</p>
                      {formatWeeklyHoursChanges(emp.weekly_hours_changes, emp.weekly_hours_rotation) && (
                        <p className="text-xs text-amber-700">
                          {formatWeeklyHoursChanges(emp.weekly_hours_changes, emp.weekly_hours_rotation)}
                        </p>
                      )}
                    </div>
                    <div className="flex items-center space-x-2">
                      {withoutHours(emp) ? <NoHours /> : (
                        <span className={`text-lg font-bold ${
                          emp.overtime_cumulative >= 0 ? 'text-green-700' : 'text-red-600'
                        }`}>
                          {emp.overtime_cumulative >= 0 ? '+' : ''}
                          {formatHoursHM(emp.overtime_cumulative)}
                          {!!emp.paid_out_hours && (
                            <span className="block text-xs font-normal text-gray-500">{formatHoursHM(emp.paid_out_hours)} ausgezahlt</span>
                          )}
                        </span>
                      )}
                      <ChevronRight size={20} className="text-gray-400" />
                    </div>
                  </div>

                  {/* Stats Grid */}
                  <div className="grid grid-cols-3 gap-3 text-sm mb-3">
                    <div>
                      <span className="text-gray-500 block">Soll</span>
                      <p className="font-medium">{withoutHours(emp) ? <NoHours /> : formatHoursHM(emp.target_hours)}</p>
                    </div>
                    <div>
                      <span className="text-gray-500 block">Ist</span>
                      <p className="font-medium">{withoutHours(emp) ? <NoHours /> : formatHoursHM(emp.actual_hours)}</p>
                    </div>
                    <div>
                      <span className="text-gray-500 block">Saldo</span>
                      <p className={`font-medium ${
                        withoutHours(emp) ? '' : emp.balance >= 0 ? 'text-green-700' : 'text-red-600'
                      }`}>
                        {withoutHours(emp) ? <NoHours /> : <>{emp.balance >= 0 ? '+' : ''}{formatHoursHM(emp.balance)}</>}
                      </p>
                    </div>
                  </div>

                  {/* Absences */}
                  <div className="flex items-center justify-between text-sm pt-3 border-t border-gray-200">
                    <div className="flex items-center space-x-4">
                      <div>
                        <span className="text-gray-500">Urlaub:</span>
                        <span className="font-medium ml-1">{formatFixedDe(emp.vacation_used_days, 1)} Tage</span>
                      </div>
                      <div>
                        <span className="text-gray-500">Krank:</span>
                        <span className="font-medium ml-1">{showHealthData ? `${formatFixedDe(emp.sick_days, 1)} Tage` : '—'}</span>
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Yearly Absences Overview */}
      <div className="mt-8">
        <HiddenStaffHint count={yearlyReady ? hiddenYearly : 0} />
        {/* R1-C-01: Kopfzeile bricht auf Handy/Tablet um statt abzuschneiden */}
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div className="flex items-center gap-2">
            <h2 className="text-2xl font-bold text-gray-900">Jahresübersicht</h2>
            <HandbookHint hintId="admin-year-closing" />
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <label htmlFor="year-select" className="sr-only">Jahr auswählen</label>
            <input
              id="year-select"
              type="number"
              value={currentYear}
              onChange={(e) => setCurrentYear(yearInput(e.target.value))}
              min="2000"
              max="2100"
              aria-label="Jahr"
              aria-invalid={selectedYear === null}
              className="px-4 py-2 border border-gray-300 rounded-lg"
            />
            <button
              onClick={() => setYearClosingOpen(true)}
              className="bg-amber-500 hover:bg-amber-400 text-gray-900 px-4 py-2 rounded-lg flex items-center space-x-2 transition"
              title="Jahresabschluss erstellen"
              aria-label="Jahresabschluss erstellen"
            >
              <BookCheck size={20} aria-hidden="true" />
              <span className="hidden sm:inline">Jahresabschluss</span>
            </button>
            <button
              onClick={() => { if (selectedYear !== null) handleDeleteYearClosing(selectedYear); }}
              disabled={selectedYear === null}
              className="bg-red-600 hover:bg-red-700 text-white px-4 py-2 rounded-lg flex items-center space-x-2 transition disabled:opacity-50"
              title={selectedYear === null ? 'Jahresabschluss löschen' : `Jahresabschluss ${selectedYear} löschen`}
              aria-label={selectedYear === null ? 'Jahresabschluss löschen' : `Jahresabschluss ${selectedYear} löschen`}
            >
              <Trash2 size={20} aria-hidden="true" />
              <span>
                <span className="hidden sm:inline">Abschluss </span>
                {selectedYear}
                <span className="hidden sm:inline"> löschen</span>
              </span>
            </button>
            <Link
              to="/admin/reports"
              className="bg-primary hover:bg-primary-dark text-white px-4 py-2 rounded-lg flex items-center space-x-2 transition"
              title="Zu Berichte & Export"
            >
              <FileText size={20} />
              <span>Berichte</span>
            </Link>
          </div>
        </div>

        {previousYearOpen !== null && (
          <div className="mb-4 rounded-xl border border-gray-200 bg-gray-50 p-4 text-sm text-gray-700">
            <p className="font-semibold text-gray-900">{`Bitte zuerst ${previousYearOpen} abschließen`}</p>
            <p className="mt-1">
              {`Für ${previousYearOpen} gibt es noch keinen Jahresabschluss. Der Resturlaub aus ${previousYearOpen} zählt bis dahin nur vorläufig.`}
            </p>
          </div>
        )}

        {/* Year-end vacation warning banner. #501: Ob gewarnt wird (Q4 des
            laufenden Jahres, erst ab 1,0 offenen Tagen — Teilzeit-Bruchteile
            wandern ins Folgejahr), entscheidet der Server über dieselbe Regel
            wie im Mitarbeiter-Dashboard; hier wird NICHT mehr selbst gefiltert.
            Review F3: nur mit Daten des GEWÄHLTEN Jahres (yearlyReady) — beim
            Umschalten stünden sonst die Namen des Vorjahres unter der Frist
            des neu gewählten Jahres.
            Gesamtreview B5/#627: die Frist kommt je Person vom Server (eigenes
            Datum, sonst Frist der Praxis); null = keine Frist, ein fehlendes Feld
            (älterer Server) = 31.03. des Folgejahres. PraxisZeit streicht nichts. */}
        {(() => {
          if (selectedYear === null) return null;
          const withRemaining = yearlyReady
            ? yearlyAbsences.filter(e => e.has_year_end_warning)
            : [];
          if (withRemaining.length === 0) return null;
          const deadlineOf = (e: YearlyAbsences): string | null => {
            const iso = e.carryover_deadline === undefined ? `${selectedYear + 1}-03-31` : e.carryover_deadline;
            return iso ? formatIsoDateDe(iso) : null;
          };
          const deadlines = new Set(withRemaining.map(deadlineOf));
          const mixed = deadlines.size > 1;
          const commonDeadline = mixed ? null : [...deadlines][0];
          return (
            <div className="mb-4 p-4 bg-amber-50 border border-amber-200 rounded-xl">
              <p className="font-semibold text-amber-800 mb-2">
                Jahresend-Warnung: Offene Urlaubstage
              </p>
              <p className="text-sm text-amber-700 mb-3">
                Folgende Mitarbeiter haben noch offene Urlaubstage.
                {mixed && ' Die Frist steht je Person dabei.'}
                {commonDeadline && ` Frist: ${commonDeadline}.`}
                {' '}PraxisZeit streicht sie nicht automatisch.
                {!mixed && !commonDeadline && (
                  <>
                    {' '}Es ist keine Frist eingestellt.{' '}
                    <Link to={`/admin/settings#${CARRYOVER_DEADLINE_ANCHOR}`} className="font-medium underline text-amber-800 hover:text-amber-900">
                      Frist einstellen
                    </Link>
                  </>
                )}
              </p>
              <div className="flex flex-wrap gap-2">
                {withRemaining.map(emp => (
                  <span key={emp.user_id} className="px-3 py-1 bg-amber-100 border border-amber-300 rounded-full text-sm font-medium text-amber-900">
                    {`${emp.first_name} ${emp.last_name}: ${formatDayCount(emp.remaining_vacation_days)}`
                      + (mixed ? ` (${deadlineOf(emp) ? `bis ${deadlineOf(emp)}` : 'ohne Frist'})` : '')}
                  </span>
                ))}
              </div>
            </div>
          );
        })()}

        <div className="bg-white rounded-xl shadow-xs border border-gray-200 overflow-hidden">
          {/* Desktop Table */}
          <div className="hidden lg:block overflow-x-auto">
            <table className="w-full">
              <thead className="bg-gray-50 border-b border-gray-200">
                <tr>
                  <th className="px-2 xl:px-3 py-3 text-left text-xs font-medium text-gray-500 uppercase">Name</th>
                  <th className="px-2 xl:px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">
                    <span className="flex items-center justify-end space-x-1">
                      <span>Urlaub</span>
                      <span className="inline-block shrink-0 w-3 h-3 rounded-full bg-blue-500"></span>
                    </span>
                  </th>
                  <th className="px-2 xl:px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">
                    <span className="flex items-center justify-end space-x-1">
                      <span>Resturlaub</span>
                      <span className="inline-block shrink-0 w-3 h-3 rounded-full bg-blue-400"></span>
                    </span>
                  </th>
                  <th className="px-2 xl:px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">
                    <span className="flex items-center justify-end space-x-1">
                      <span>Krank</span>
                      <span className="inline-block shrink-0 w-3 h-3 rounded-full bg-red-500"></span>
                    </span>
                  </th>
                  <th className="px-2 xl:px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">
                    <span className="flex items-center justify-end space-x-1">
                      <span>Fortbildung</span>
                      <span className="inline-block shrink-0 w-3 h-3 rounded-full bg-orange-500"></span>
                    </span>
                  </th>
                  <th className="px-2 xl:px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">
                    <span className="flex items-center justify-end space-x-1">
                      <span>ÜStd.-Ausgl.</span>
                      <span className="inline-block shrink-0 w-3 h-3 rounded-full bg-purple-500"></span>
                    </span>
                  </th>
                  <th className="px-2 xl:px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">
                    <span className="flex items-center justify-end space-x-1">
                      <span>Sonstiges</span>
                      <span className={`inline-block shrink-0 w-3 h-3 rounded-full ${ABSENCE_TYPE_DOT_COLORS.other}`}></span>
                    </span>
                  </th>
                  <th className="px-2 xl:px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">
                    <span className="flex items-center justify-end space-x-1">
                      <span>Bez. Freistellung</span>
                      <span className={`inline-block shrink-0 w-3 h-3 rounded-full ${ABSENCE_TYPE_DOT_COLORS.paid_leave}`}></span>
                    </span>
                  </th>
                  <th className="px-2 xl:px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">
                    <span className="flex items-center justify-end space-x-1">
                      <span>Überstunden</span>
                      <span className="inline-block shrink-0 w-3 h-3 rounded-full bg-green-500"></span>
                    </span>
                  </th>
                  <th className="px-2 xl:px-3 py-3 text-right text-xs font-medium text-gray-500 uppercase">
                    Gesamt
                    {!showHealthData && <span className="block normal-case font-normal">ohne Krankheitstage</span>}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200">
                {selectedYear === null ? (
                  <tr>
                    <td colSpan={10} className="px-6 py-8 text-center text-gray-600">{YEAR_HINT}</td>
                  </tr>
                ) : yearlyFailed ? (
                  <tr>
                    <td colSpan={10} className="px-6 py-8">
                      <LoadError text={yearlyErrorText} onRetry={() => { void fetchYearlyAbsences(); }} />
                    </td>
                  </tr>
                ) : !yearlyReady ? (
                  <tr>
                    <td colSpan={10} className="px-6 py-8 text-center">
                      <LoadingSpinner text="Lade Daten..." />
                    </td>
                  </tr>
                ) : yearlyAbsences.length === 0 ? (
                  <tr>
                    <td colSpan={10} className="px-6 py-4 text-center text-gray-500">
                      Keine Daten verfügbar
                    </td>
                  </tr>
                ) : (
                  yearlyAbsences.map((emp) => (
                    <tr key={emp.user_id} className="hover:bg-gray-50">
                      <td className="px-2 xl:px-3 py-4 text-sm font-medium text-gray-900">
                        {emp.last_name}, {emp.first_name}
                      </td>
                      <td className="px-2 xl:px-3 py-4 text-right text-sm">
                        <span className="inline-flex items-center whitespace-nowrap px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-100 text-blue-800">
                          {formatFixedDe(emp.vacation_days, 1)} Tage
                        </span>
                      </td>
                      <td className="px-2 xl:px-3 py-4 text-right text-sm">
                        <span className={`inline-flex items-center whitespace-nowrap px-2.5 py-0.5 rounded-full text-xs font-medium ${
                          emp.remaining_vacation_days > 5
                            ? 'bg-green-100 text-green-800'
                            : emp.remaining_vacation_days > 0
                            ? 'bg-yellow-100 text-yellow-800'
                            : 'bg-red-100 text-red-800'
                        }`}>
                          {formatFixedDe(emp.remaining_vacation_days, 1)} Tage
                        </span>
                      </td>
                      <td className="px-2 xl:px-3 py-4 text-right text-sm">
                        <span className="inline-flex items-center whitespace-nowrap px-2.5 py-0.5 rounded-full text-xs font-medium bg-red-100 text-red-800">
                          {showHealthData ? `${formatFixedDe(emp.sick_days, 1)} Tage` : '—'}
                        </span>
                      </td>
                      <td className="px-2 xl:px-3 py-4 text-right text-sm">
                        <span className="inline-flex items-center whitespace-nowrap px-2.5 py-0.5 rounded-full text-xs font-medium bg-orange-100 text-orange-800">
                          {formatFixedDe(emp.training_days, 1)} Tage
                        </span>
                      </td>
                      <td className="px-2 xl:px-3 py-4 text-right text-sm">
                        <span className="inline-flex items-center whitespace-nowrap px-2.5 py-0.5 rounded-full text-xs font-medium bg-purple-100 text-purple-800">
                          {formatFixedDe(emp.overtime_comp_days ?? 0, 1)} Tage
                        </span>
                      </td>
                      <td className="px-2 xl:px-3 py-4 text-right text-sm">
                        <span className={`inline-flex items-center whitespace-nowrap px-2.5 py-0.5 rounded-full text-xs font-medium ${ABSENCE_TYPE_BADGE_COLORS.other}`}>
                          {formatFixedDe(emp.other_days, 1)} Tage
                        </span>
                      </td>
                      <td className="px-2 xl:px-3 py-4 text-right text-sm">
                        <span className={`inline-flex items-center whitespace-nowrap px-2.5 py-0.5 rounded-full text-xs font-medium ${ABSENCE_TYPE_BADGE_COLORS.paid_leave}`}>
                          {formatFixedDe(emp.paid_leave_days ?? 0, 1)} Tage
                        </span>
                      </td>
                      <td className="px-2 xl:px-3 py-4 text-right text-sm">
                        {withoutHours(emp) ? <NoHours /> : (
                          <span className={`inline-flex items-center whitespace-nowrap px-2.5 py-0.5 rounded-full text-xs font-medium ${
                            emp.overtime_year >= 0 ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'
                          }`}>
                            {emp.overtime_year >= 0 ? '+' : ''}{formatHoursHM(emp.overtime_year)}
                          </span>
                        )}
                      </td>
                      <td className="px-2 xl:px-3 py-4 text-right text-sm font-bold whitespace-nowrap text-gray-900">
                        {formatFixedDe(emp.total_days, 1)} Tage
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {/* Mobile Cards */}
          <div className="lg:hidden">
            {selectedYear === null ? (
              <div className="p-6 text-center text-gray-600">{YEAR_HINT}</div>
            ) : yearlyFailed ? (
              <div className="p-6">
                <LoadError text={yearlyErrorText} onRetry={() => { void fetchYearlyAbsences(); }} />
              </div>
            ) : !yearlyReady ? (
              <div className="p-6 flex justify-center">
                <LoadingSpinner text="Lade Daten..." />
              </div>
            ) : yearlyAbsences.length === 0 ? (
              <div className="p-6 text-center text-gray-500">
                Keine Daten verfügbar
              </div>
            ) : (
              <div className="divide-y divide-gray-200">
                {yearlyAbsences.map((emp) => (
                  <div key={emp.user_id} className="p-4">
                    <div className="flex justify-between items-start mb-4">
                      <p className="font-semibold text-gray-900">
                        {emp.last_name}, {emp.first_name}
                      </p>
                      <div className="text-right">
                        <p className="text-sm font-bold text-gray-900">
                          <span className="font-normal text-gray-600">Gesamt</span>{' '}
                          <span>{formatFixedDe(emp.total_days, 1)} Tage</span>
                        </p>
                        {!showHealthData && <p className="text-xs text-gray-500">ohne Krankheitstage</p>}
                      </div>
                    </div>

                    {/* Absence Badges */}
                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center space-x-2">
                          <span className="inline-block w-3 h-3 rounded-full bg-blue-500"></span>
                          <span className="text-sm text-gray-600">Urlaub</span>
                        </div>
                        <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-100 text-blue-800">
                          {formatFixedDe(emp.vacation_days, 1)} Tage
                        </span>
                      </div>

                      <div className="flex items-center justify-between">
                        <div className="flex items-center space-x-2">
                          <span className="inline-block w-3 h-3 rounded-full bg-blue-400"></span>
                          <span className="text-sm text-gray-600">Resturlaub</span>
                        </div>
                        <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${
                          emp.remaining_vacation_days > 5
                            ? 'bg-green-100 text-green-800'
                            : emp.remaining_vacation_days > 0
                            ? 'bg-yellow-100 text-yellow-800'
                            : 'bg-red-100 text-red-800'
                        }`}>
                          {formatFixedDe(emp.remaining_vacation_days, 1)} Tage
                        </span>
                      </div>

                      <div className="flex items-center justify-between">
                        <div className="flex items-center space-x-2">
                          <span className="inline-block w-3 h-3 rounded-full bg-red-500"></span>
                          <span className="text-sm text-gray-600">Krank</span>
                        </div>
                        <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-red-100 text-red-800">
                          {showHealthData ? `${formatFixedDe(emp.sick_days, 1)} Tage` : '—'}
                        </span>
                      </div>

                      <div className="flex items-center justify-between">
                        <div className="flex items-center space-x-2">
                          <span className="inline-block w-3 h-3 rounded-full bg-orange-500"></span>
                          <span className="text-sm text-gray-600">Fortbildung</span>
                        </div>
                        <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-orange-100 text-orange-800">
                          {formatFixedDe(emp.training_days, 1)} Tage
                        </span>
                      </div>

                      <div className="flex items-center justify-between">
                        <div className="flex items-center space-x-2">
                          <span className="inline-block w-3 h-3 rounded-full bg-purple-500"></span>
                          <span className="text-sm text-gray-600">ÜStd.-Ausgleich</span>
                        </div>
                        <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-purple-100 text-purple-800">
                          {formatFixedDe(emp.overtime_comp_days ?? 0, 1)} Tage
                        </span>
                      </div>

                      <div className="flex items-center justify-between">
                        <div className="flex items-center space-x-2">
                          <span className={`inline-block w-3 h-3 rounded-full ${ABSENCE_TYPE_DOT_COLORS.other}`}></span>
                          <span className="text-sm text-gray-600">Sonstiges</span>
                        </div>
                        <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${ABSENCE_TYPE_BADGE_COLORS.other}`}>
                          {formatFixedDe(emp.other_days, 1)} Tage
                        </span>
                      </div>

                      <div className="flex items-center justify-between">
                        <div className="flex items-center space-x-2">
                          <span className={`inline-block w-3 h-3 rounded-full ${ABSENCE_TYPE_DOT_COLORS.paid_leave}`}></span>
                          <span className="text-sm text-gray-600">Bez. Freistellung</span>
                        </div>
                        <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${ABSENCE_TYPE_BADGE_COLORS.paid_leave}`}>
                          {formatFixedDe(emp.paid_leave_days ?? 0, 1)} Tage
                        </span>
                      </div>

                      <div className="flex items-center justify-between">
                        <div className="flex items-center space-x-2">
                          <span className={`inline-block w-3 h-3 rounded-full ${
                            withoutHours(emp) ? 'bg-gray-300' : emp.overtime_year >= 0 ? 'bg-green-500' : 'bg-red-500'
                          }`}></span>
                          <span className="text-sm text-gray-600">Überstunden</span>
                        </div>
                        {withoutHours(emp) ? <NoHours /> : (
                          <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${
                            emp.overtime_year >= 0 ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'
                          }`}>
                            {emp.overtime_year >= 0 ? '+' : ''}{formatHoursHM(emp.overtime_year)}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
        {takenBefore.length > 0 && (
          <p className="mt-2 text-xs text-gray-600">
            {`Im Resturlaub schon abgezogen: Urlaub vor dem Start von PraxisZeit (${takenBefore
              .map((e) => `${e.last_name}, ${e.first_name}: ${formatDayCount(e.taken_before_days!)}`).join('; ')}).`}
          </p>
        )}
      </div>

      {/* Employee Detail Modal */}
      {selectedEmployee && (
        <div 
          className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50"
          onClick={closeDetail}
        >
          <DialogFocusTrap
            focusTrapOptions={{
              allowOutsideClick: true,
              escapeDeactivates: true,
              onDeactivate: closeDetail,
            }}
          >
            <div 
              role="dialog"
              aria-modal="true"
              aria-labelledby="employee-modal-title"
              className="bg-white rounded-xl shadow-2xl max-w-5xl w-full max-h-[90vh] overflow-hidden flex flex-col"
              onClick={(e) => e.stopPropagation()}
            >
              {/* Header */}
              <div className="px-6 py-4 border-b border-gray-200 flex items-center justify-between bg-primary text-white">
                <div>
                  <h2 id="employee-modal-title" className="text-2xl font-bold">
                    {selectedEmployee.last_name}, {selectedEmployee.first_name}
                  </h2>
                  <p className="text-sm opacity-90">
                    {formatMonthYearDe(detailMonth)} - Details
                  </p>
                </div>
                <button
                  ref={closeButtonRef}
                  onClick={closeDetail}
                  className="hover:bg-white/20 rounded-lg p-2 transition"
                  aria-label={`Details für ${selectedEmployee.first_name} ${selectedEmployee.last_name} schließen`}
                >
                  <X size={24} />
                </button>
              </div>

            {/* Content */}
            <div className="flex-1 overflow-y-auto p-6">
              {detailLoading ? (
                <div className="py-8 flex justify-center">
                  <LoadingSpinner text="Lade Details..." />
                </div>
              ) : detailFailed ? (
                <LoadError
                  text="Die Details konnten nicht geladen werden."
                  onRetry={() => { void fetchEmployeeDetails(selectedEmployee); }}
                />
              ) : (
                <div className="space-y-6">
                  {/* User Info Section */}
                  {selectedUserDetails && monthRow && (
                    <div className="bg-gray-50 border border-gray-200 rounded-lg p-4">
                      <h3 className="font-semibold text-gray-900 mb-3 flex items-center space-x-2">
                        <Briefcase size={18} className="text-primary" />
                        <span>Benutzerinformationen</span>
                      </h3>
                      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 text-sm">
                        <div>
                          <p className="text-gray-500 mb-1">Benutzer-ID</p>
                          <p className="font-mono text-gray-900">{selectedUserDetails.id}</p>
                        </div>
                        <div>
                          <p className="text-gray-500 mb-1">Benutzername</p>
                          <p className="text-gray-900">{selectedUserDetails.username}</p>
                        </div>
                        {selectedUserDetails.email && (
                        <div>
                          <p className="text-gray-500 mb-1">E-Mail</p>
                          <p className="text-gray-900 flex items-center space-x-1">
                            <Mail size={14} className="text-gray-400" />
                            <span>{selectedUserDetails.email}</span>
                          </p>
                        </div>
                        )}
                        <div>
                          <p className="text-gray-500 mb-1">Rolle</p>
                          <p className="text-gray-900">
                            {selectedUserDetails.role === 'admin' ? 'Administrator' : 'Mitarbeiter:in'}
                          </p>
                        </div>
                        <div>
                          <p className="text-gray-500 mb-1">Wochenstunden</p>
                          <p className="text-gray-900">{deHoursExact(monthRow.weekly_hours)} Std.</p>
                          {formatWeeklyHoursChanges(monthRow.weekly_hours_changes, monthRow.weekly_hours_rotation) && (
                            <p className="text-xs text-amber-700 mt-0.5">
                              {formatWeeklyHoursChanges(monthRow.weekly_hours_changes, monthRow.weekly_hours_rotation)}
                            </p>
                          )}
                        </div>
                        <div>
                          <p className="text-gray-500 mb-1">Urlaubstage (Budget)</p>
                          <p className="text-gray-900">{vacationDaysToday(selectedUserDetails)} Tage</p>
                        </div>
                        <div>
                          <p className="text-gray-500 mb-1">Zeiterfassung</p>
                          <p className={`font-medium ${trackHoursToday(selectedUserDetails) ? 'text-green-700' : 'text-gray-400'}`}>
                            {trackHoursToday(selectedUserDetails) ? 'Aktiv' : 'Deaktiviert'}
                          </p>
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Summary Cards — month-scoped (matches the modal's monthly header
                      + entry list); #329: detailSummary holds the monthly row in week view. */}
                  {(() => {
                    const summary = detailSummary;
                    if (!summary) {
                      return (
                        <p className="text-sm text-gray-600">
                          Für {formatMonthYearDe(detailMonth)} gibt es keine Soll- und Ist-Werte dieser Person.
                        </p>
                      );
                    }
                    return (
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                    <div className="bg-gray-50 rounded-lg p-4">
                      <p className="text-xs text-gray-500 mb-1">Soll</p>
                      <p className="text-xl font-bold">{withoutHours(summary) ? <NoHours /> : formatHoursHM(summary.target_hours)}</p>
                    </div>
                    <div className="bg-gray-50 rounded-lg p-4">
                      <p className="text-xs text-gray-500 mb-1">Ist</p>
                      <p className="text-xl font-bold">{withoutHours(summary) ? <NoHours /> : formatHoursHM(summary.actual_hours)}</p>
                    </div>
                    <div className="bg-gray-50 rounded-lg p-4">
                      <p className="text-xs text-gray-500 mb-1">Saldo</p>
                      <p
                        className={`text-xl font-bold ${
                          withoutHours(summary) ? '' : summary.balance >= 0 ? 'text-green-700' : 'text-red-600'
                        }`}
                      >
                        {withoutHours(summary) ? <NoHours /> : <>{summary.balance >= 0 ? '+' : ''}{formatHoursHM(summary.balance)}</>}
                      </p>
                    </div>
                    <div className="bg-gray-50 rounded-lg p-4">
                      <p className="text-xs text-gray-500 mb-1">Überstunden kum.</p>
                      <p
                        className={`text-xl font-bold ${
                          withoutHours(summary) ? '' : summary.overtime_cumulative >= 0 ? 'text-green-700' : 'text-red-600'
                        }`}
                      >
                        {withoutHours(summary) ? <NoHours /> : <>{summary.overtime_cumulative >= 0 ? '+' : ''}{formatHoursHM(summary.overtime_cumulative)}</>}
                      </p>
                      {!withoutHours(summary) && !!summary.paid_out_hours && (
                        <p className="text-xs text-gray-500">{formatHoursHM(summary.paid_out_hours)} ausgezahlt</p>
                      )}
                    </div>
                  </div>
                    );
                  })()}

                  {/* Time Entries */}
                  <div className="bg-white border border-gray-200 rounded-lg">
                    <div className="px-4 py-3 border-b border-gray-200 flex items-center justify-between">
                      <div className="flex items-center space-x-2">
                        <Clock size={20} className="text-primary" />
                        <h3 className="font-semibold">Zeiteinträge ({employeeTimeEntries.length})</h3>
                      </div>
                      <button
                        onClick={() => {
                          setShowNewEntryForm(true);
                          setEditingEntryId(null);
                          setEntryForm({
                            date: proposedEntryDate(detailMonth),
                            start_time: '08:00',
                            end_time: '17:00',
                            break_minutes: 0,
                            note: '',
                            entry_type: 'work',
                            absence_hours: 8,
                            max_hours_reason: '',
                          });
                          setMaxHoursError(null);
                        }}
                        className="text-sm bg-primary hover:bg-primary-dark text-white px-3 py-1 rounded-lg flex items-center space-x-1 transition"
                      >
                        <Plus size={14} />
                        <span>Neuer Eintrag</span>
                      </button>
                    </div>

                    {/* Inline Edit/Create Form */}
                    {(editingEntryId || showNewEntryForm) && (
                      <div className="px-4 py-3 bg-blue-50 border-b border-blue-200">
                        <div className="grid grid-cols-2 md:grid-cols-5 gap-2 text-sm">
                          {!editingEntryId && (
                            <select
                              value={entryForm.entry_type}
                              onChange={(e) => setEntryForm({ ...entryForm, entry_type: e.target.value as any })}
                              aria-label="Eintragstyp"
                              className="px-2 py-1 border border-gray-300 rounded-sm text-sm col-span-2 md:col-span-1"
                            >
                              <option value="work">Arbeit</option>
                              <option value="sick">Krank</option>
                              <option value="training">Fortbildung</option>
                              <option value="overtime">Überstundenausgleich</option>
                              <option value="other">Sonstiges</option>
                            </select>
                          )}
                          <input
                            type="date"
                            value={entryForm.date}
                            onChange={(e) => setEntryForm({ ...entryForm, date: e.target.value })}
                            aria-label="Datum"
                            className="px-2 py-1 border border-gray-300 rounded-sm text-sm"
                          />
                          {(entryForm.entry_type === 'work' || editingEntryId) ? (
                            <>
                              <input
                                type="time"
                                value={entryForm.start_time}
                                onChange={(e) => setEntryForm({ ...entryForm, start_time: e.target.value })}
                                aria-label="Von (Uhrzeit)"
                                className="px-2 py-1 border border-gray-300 rounded-sm text-sm"
                              />
                              <input
                                type="time"
                                value={entryForm.end_time}
                                onChange={(e) => setEntryForm({ ...entryForm, end_time: e.target.value })}
                                aria-label="Bis (Uhrzeit)"
                                className="px-2 py-1 border border-gray-300 rounded-sm text-sm"
                              />
                              <input
                                type="number"
                                min="0"
                                value={entryForm.break_minutes}
                                onChange={(e) => setEntryForm({ ...entryForm, break_minutes: parseInt(e.target.value) || 0 })}
                                placeholder="Pause (Min.)"
                                aria-label="Pause in Minuten"
                                className="px-2 py-1 border border-gray-300 rounded-sm text-sm"
                              />
                            </>
                          ) : (
                            <input
                              type="number"
                              step="0.5"
                              min="0"
                              max="24"
                              value={entryForm.absence_hours}
                              onChange={(e) => setEntryForm({ ...entryForm, absence_hours: parseHours(e.target.value) })}
                              placeholder="Stunden"
                              aria-label="Stunden"
                              className="px-2 py-1 border border-gray-300 rounded-sm text-sm"
                            />
                          )}
                          <input
                            type="text"
                            value={entryForm.note}
                            onChange={(e) => setEntryForm({ ...entryForm, note: e.target.value })}
                            placeholder="Notiz"
                            aria-label="Notiz"
                            className="px-2 py-1 border border-gray-300 rounded-sm text-sm"
                          />
                        </div>
                        {showMaxHoursReason && (
                          <div className="mt-2">
                            <MaxHoursReasonField
                              value={entryForm.max_hours_reason}
                              onChange={(v) => setEntryForm({ ...entryForm, max_hours_reason: v })}
                              error={maxHoursError}
                              focusKey={maxHoursFocus}
                            />
                          </div>
                        )}
                        <div className="flex space-x-2 mt-2">
                          <button
                            onClick={handleAdminSaveEntry}
                            className="text-sm bg-primary hover:bg-primary-dark text-white px-3 py-1 rounded-sm flex items-center space-x-1"
                          >
                            <Save size={14} />
                            <span>Speichern</span>
                          </button>
                          <button
                            onClick={() => { setEditingEntryId(null); setShowNewEntryForm(false); }}
                            className="text-sm bg-gray-200 hover:bg-gray-300 text-gray-700 px-3 py-1 rounded-sm"
                          >
                            Abbrechen
                          </button>
                        </div>
                      </div>
                    )}

                    <div className="max-h-60 overflow-y-auto">
                      {employeeTimeEntries.length === 0 ? (
                        <p className="px-4 py-3 text-sm text-gray-500">Keine Zeiteinträge vorhanden</p>
                      ) : (
                        <EmployeeTimeEntryTable
                          entries={employeeTimeEntries}
                          onEdit={handleAdminEditEntry}
                          onDelete={handleAdminDeleteEntry}
                          onCredited={() => { void reloadEmployeeEntries(); }}
                        />
                      )}
                    </div>
                  </div>

                  {/* Absences */}
                  <div className="bg-white border border-gray-200 rounded-lg">
                    <div className="px-4 py-3 border-b border-gray-200 flex items-center space-x-2">
                      <Calendar size={20} className="text-primary" />
                      <h3 className="font-semibold">Abwesenheiten ({employeeAbsences.length})</h3>
                    </div>
                    <div className="max-h-60 overflow-y-auto">
                      {employeeAbsences.length === 0 ? (
                        <p className="px-4 py-3 text-sm text-gray-500">Keine Abwesenheiten vorhanden</p>
                      ) : (
                        <table className="w-full">
                          <thead className="bg-gray-50 sticky top-0">
                            <tr>
                              <th className="px-4 py-2 text-left text-xs font-medium text-gray-500">Datum</th>
                              <th className="px-4 py-2 text-left text-xs font-medium text-gray-500">Typ</th>
                              <th className="px-4 py-2 text-left text-xs font-medium text-gray-500">Stunden</th>
                              <th className="px-4 py-2 text-left text-xs font-medium text-gray-500">Notiz</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-gray-200">
                            {employeeAbsences.map((absence) => (
                              <tr key={absence.id}>
                                <td className="px-4 py-2 text-sm">{format(new Date(absence.date), 'dd.MM.yyyy')}</td>
                                <td className="px-4 py-2 text-sm">
                                  <span
                                    className={`px-2 py-1 rounded text-xs font-medium ${
                                      ABSENCE_TYPE_BADGE_COLORS[absence.type as AbsenceType] ?? 'bg-gray-100 text-gray-800'
                                    }`}
                                  >
                                    {absence.type === 'paid_leave' ? 'Bez. Freistellung' : absenceTypeLabel(absence.type)}
                                  </span>
                                </td>
                                <td className="px-4 py-2 text-sm">{formatHoursHM(absence.hours)} h</td>
                                <td className="px-4 py-2 text-sm text-gray-500">{absence.note || '-'}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      )}
                    </div>
                  </div>

                  {/* Audit Log for this employee */}
                  <div className="bg-white border border-gray-200 rounded-lg">
                    <div className="px-4 py-3 border-b border-gray-200 flex items-center space-x-2">
                      <ScrollText size={20} className="text-primary" />
                      <h3 className="font-semibold">Änderungsprotokoll ({auditLog.length})</h3>
                    </div>
                    <div className="max-h-48 overflow-y-auto">
                      {auditLoading ? (
                        <p className="px-4 py-3 text-sm text-gray-500">Lade...</p>
                      ) : auditLog.length === 0 ? (
                        <p className="px-4 py-3 text-sm text-gray-500">Keine Änderungen protokolliert</p>
                      ) : (
                        <div className="divide-y divide-gray-200">
                          {auditLog.map((log: any) => (
                            <div key={log.id} className="px-4 py-2 text-xs">
                              <div className="flex items-center justify-between">
                                <span className={`px-2 py-0.5 rounded font-medium ${
                                  log.action === 'create' ? 'bg-green-100 text-green-800' :
                                  log.action === 'update' ? 'bg-blue-100 text-blue-800' :
                                  log.action === 'delete' ? 'bg-red-100 text-red-800' :
                                  'bg-gray-100 text-gray-700'
                                }`}>
                                  {log.action === 'create' ? 'Erstellt' : log.action === 'update' ? 'Geändert' : log.action === 'delete' ? 'Gelöscht' : log.action}
                                </span>
                                <span className="text-gray-500">
                                  {format(new Date(log.created_at), 'dd.MM. HH:mm')} | {log.changed_by === null && !log.changed_by_first_name && !log.changed_by_last_name ? 'Gelöschte Person' : `${log.changed_by_first_name ?? ''} ${log.changed_by_last_name ?? ''}`}
                                  {/* Gesamtreview PR2 (Fund 6): dieselben Quellen-Labels wie
                                      `admin/AuditLog.tsx`; „manual" (von Hand angelegt oder
                                      geändert — wer, steht direkt davor) bleibt ohne Zusatz,
                                      unbekannte Quellen ebenso. Gesamtreview 1.20 (Fund 21):
                                      hinter „ | " wie in AuditLog.tsx, nicht in Klammern —
                                      „Neukappung (Arbeitszeit-Änderung)" trägt selbst eine. */}
                                  {log.source && log.source !== 'manual' && AUDIT_SOURCE_LABELS[log.source]
                                    && ` | ${AUDIT_SOURCE_LABELS[log.source]}`}
                                </span>
                              </div>
                              {/* Dieselbe Darstellung wie im Änderungsprotokoll
                                  (`admin/AuditLog.tsx`) — beide Ansichten zeigen
                                  dieselben Zeilen. Ohne den gemeinsamen Baustein
                                  standen hier Zeit- und Pausenangaben auch dann,
                                  wenn es keine gibt („- P:min"), und der Freitext
                                  — bei den Zeilen der Stundenrückrechnung der
                                  GANZE Inhalt — fehlte ganz. */}
                              <AuditValues
                                prefix="Alt" className="text-gray-400 mt-1"
                                date={log.old_date} start={log.old_start_time} end={log.old_end_time}
                                rawStart={log.old_raw_start_time} presenceEnd={log.old_presence_end_time}
                                breakMinutes={log.old_break_minutes} note={log.old_note}
                              />
                              <AuditValues
                                prefix="Neu" className="text-gray-600"
                                date={log.new_date} start={log.new_start_time} end={log.new_end_time}
                                rawStart={log.new_raw_start_time} presenceEnd={log.new_presence_end_time}
                                breakMinutes={log.new_break_minutes} note={log.new_note}
                              />
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Footer */}
            <div className="px-6 py-4 border-t border-gray-200 bg-gray-50 flex justify-end">
              <button
                onClick={closeDetail}
                className="px-4 py-2 bg-gray-200 hover:bg-gray-300 text-gray-700 rounded-lg transition"
              >
                Schließen
              </button>
            </div>
          </div>
          </DialogFocusTrap>
        </div>
      )}
    </div>
  );
}
