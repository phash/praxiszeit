import { useEffect, useState } from 'react';
import { format } from 'date-fns';
import { de } from 'date-fns/locale';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import apiClient from '../api/client';
import Journal from './Journal';
import ChangeRequests from './ChangeRequests';
import { Plus, Edit2, Trash2, Save, X, Lock, FileEdit } from 'lucide-react';
import { useToast } from '../contexts/ToastContext';
import { useConfirm } from '../hooks/useConfirm';
import { useMediaQuery } from '../hooks/useMediaQuery';
import DialogFocusTrap from '../components/DialogFocusTrap';
import { useSundayOrHoliday } from '../hooks/useSundayOrHoliday';
import { useAuthStore } from '../stores/authStore';
import ConfirmDialog from '../components/ConfirmDialog';
import ChangeRequestForm from '../components/ChangeRequestForm';
import LoadingSpinner from '../components/LoadingSpinner';
import MonthSelector from '../components/MonthSelector';
import Button from '../components/Button';
import EmptyState from '../components/EmptyState';
import { getErrorMessage, formatHoursHM } from '../utils/errorMessage';
import { showArbzgWarnings } from '../utils/arbzgWarnings';
import { computeBreakError } from '../utils/breakValidation';
import { isMaxHoursReasonError, MAX_DAILY_MINUTES, optionalMaxHoursReasonError } from '../utils/maxHoursReason';
import MaxHoursReasonField from '../components/MaxHoursReasonField';
import { BREAK_EXCEPTION_DISABLED_HINT, breakWaiverReasonError } from '../utils/breakWaiverRetry';
import { entryInterval, findOverlap, interval as presenceInterval, overlapMessage } from '../utils/entryOverlap';
import { useSystemStore } from '../stores/systemStore';
import { useUIStore } from '../stores/uiStore';
import { RawStampNote } from '../components/RawStampNote';
import CreditOverrideButton from '../components/CreditOverrideButton';
import { blocksSpan, editableEnd, gapSegments, hhmmToMinutes, hullClamp, stampNoteProps, type StampEntry } from '../utils/workBlocks';
import type { TimeBlock } from '../types/workBlocks';

interface TimeEntry extends StampEntry {
  id: string;
  date: string;
  start_time: string;
  end_time: string | null;
  break_minutes: number;
  net_hours: number;
  note?: string;
  is_editable: boolean;
  warnings: string[];
  is_sunday_or_holiday: boolean;
  is_night_work: boolean;
  sunday_exception_reason?: string | null;
  break_waiver_reason?: string | null;
  max_hours_exception_reason?: string | null;
  raw_start_time?: string | null;
  raw_end_time?: string | null;
  // Spec 2026-10-08 (7.1, P19): nur lesend, vom Server abgeleitet.
  uncredited_minutes?: number;
  not_credited_minutes?: number;
  credit_override?: boolean;
  auto_closed?: boolean;
  clamp_grace_minutes?: number | null;
}

/** P3: heutiger anerkannter Eintrag — weder direkt noch per Antrag änderbar. */
const CREDITED_TODAY_HINT = 'Anerkannter Eintrag – Änderung per Änderungsantrag oder über die Verwaltung';

interface DailyScheduleUser {
  use_daily_schedule: boolean;
  hours_monday: number | null;
  hours_tuesday: number | null;
  hours_wednesday: number | null;
  hours_thursday: number | null;
  hours_friday: number | null;
  weekly_hours: number;
  work_days_per_week: number;
}

/** Returns the user's daily target hours for a given date string "YYYY-MM-DD". */
function getDailyTargetHours(user: DailyScheduleUser | null, dateStr: string): number {
  if (!user) return 8;
  if (user.use_daily_schedule) {
    const weekday = new Date(dateStr + 'T00:00:00').getDay(); // 0=Sun,1=Mon,...
    const map: Record<number, number | null | undefined> = {
      1: user.hours_monday,
      2: user.hours_tuesday,
      3: user.hours_wednesday,
      4: user.hours_thursday,
      5: user.hours_friday,
    };
    return map[weekday] ?? 0;
  }
  // No daily schedule: distribute weekly_hours over work_days
  const weekday = new Date(dateStr + 'T00:00:00').getDay();
  if (weekday === 0 || weekday === 6) return 0; // weekend
  return user.work_days_per_week > 0 ? user.weekly_hours / user.work_days_per_week : 8;
}

/** Adds `hours` to a "HH:mm" start time and returns the result as "HH:mm". */
function addHoursToTime(startTime: string, hours: number): string {
  const [h, m] = startTime.split(':').map(Number);
  const totalMins = h * 60 + m + Math.round(hours * 60);
  const endH = Math.floor(totalMins / 60) % 24;
  const endM = totalMins % 60;
  return `${String(endH).padStart(2, '0')}:${String(endM).padStart(2, '0')}`;
}

function TimeBar({ startTime, endTime }: { startTime: string; endTime: string | null }) {
  if (!endTime) return null;
  const dayStart = 6 * 60;
  const dayEnd = 20 * 60;
  const range = dayEnd - dayStart;
  const [sh, sm] = startTime.split(':').map(Number);
  const [eh, em] = endTime.split(':').map(Number);
  const startMin = sh * 60 + sm;
  const endMin = eh * 60 + em;
  const left = Math.max(0, ((startMin - dayStart) / range) * 100);
  const width = Math.min(100 - left, Math.max(0, ((endMin - startMin) / range) * 100));
  return (
    <div className="my-3">
      <div className="relative h-2 bg-muted rounded-full">
        <div
          className="absolute h-full bg-linear-to-r from-primary to-primary-dark rounded-full"
          style={{ left: `${left}%`, width: `${width}%` }}
        />
      </div>
      <div className="flex justify-between mt-1">
        <span className="text-[10px] text-text-secondary tabular-nums">{startTime.substring(0, 5)}</span>
        <span className="text-[10px] text-text-secondary tabular-nums">{endTime.substring(0, 5)}</span>
      </div>
    </div>
  );
}

function WeekDots({
  entries,
  weekOffset,
  onWeekChange,
  onDotClick,
}: {
  entries: { date: string }[];
  weekOffset: number;
  onWeekChange: (dir: -1 | 1) => void;
  onDotClick: (date: string) => void;
}) {
  const now = new Date();
  const day = now.getDay();
  const mondayOffset = day === 0 ? -6 : 1 - day;
  const monday = new Date(now);
  monday.setDate(monday.getDate() + mondayOffset + weekOffset * 7);
  const days = Array.from({ length: 7 }, (_, i) => {
    const d = new Date(monday);
    d.setDate(d.getDate() + i);
    return format(d, 'yyyy-MM-dd');
  });
  const today = format(new Date(), 'yyyy-MM-dd');
  const entryDates = new Set(entries.map(e => e.date));
  return (
    <div className="flex items-center gap-1 px-1 py-3 md:hidden">
      <button onClick={() => onWeekChange(-1)} className="p-1 rounded-lg hover:bg-muted transition" aria-label="Vorherige Woche">
        <ChevronLeft size={16} className="text-text-secondary" />
      </button>
      <div className="flex-1 flex items-center justify-between">
        {days.map(dateStr => {
          const hasEntry = entryDates.has(dateStr);
          const isToday = dateStr === today;
          return (
            <button
              key={dateStr}
              onClick={() => onDotClick(dateStr)}
              className="flex flex-col items-center gap-1 min-w-[44px] min-h-[44px] justify-center"
              aria-label={`${format(new Date(dateStr + 'T00:00:00'), 'EEEE, d. MMMM', { locale: de })}${hasEntry ? ', Eintrag vorhanden' : ''}${isToday ? ', heute' : ''}`}
              aria-pressed={isToday}
            >
              <span className="text-[10px] text-text-secondary uppercase" aria-hidden="true">
                {format(new Date(dateStr + 'T00:00:00'), 'EEEEEE', { locale: de })}
              </span>
              <span className="text-xs tabular-nums text-text-secondary" aria-hidden="true">
                {new Date(dateStr + 'T00:00:00').getDate()}
              </span>
              <div aria-hidden="true" className={`w-2 h-2 rounded-full transition-colors ${hasEntry ? 'bg-primary' : 'bg-muted'} ${isToday ? 'ring-2 ring-primary ring-offset-1' : ''}`} />
            </button>
          );
        })}
      </div>
      <button onClick={() => onWeekChange(1)} className="p-1 rounded-lg hover:bg-muted transition" aria-label="Nächste Woche">
        <ChevronRight size={16} className="text-text-secondary" />
      </button>
    </div>
  );
}

export default function TimeTracking() {
  const toast = useToast();
  const { user } = useAuthStore();
  const { stampVersion } = useUIStore();
  const [entries, setEntries] = useState<TimeEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [currentMonth, setCurrentMonth] = useState(format(new Date(), 'yyyy-MM'));

  // Form state
  const [showForm, setShowForm] = useState(false);
  // ui-17: ab md steht das Formular als normaler Seitenblock, nur darunter ist es ein modales Bottom-Sheet.
  const isDesktop = useMediaQuery('(min-width: 768px)');
  const [editingId, setEditingId] = useState<string | null>(null);
  // U2 (Audit 2026-07-31): der bearbeitete Eintrag laeuft noch (kein Ende).
  // „Bis" bleibt dann leer und optional, und der PUT laesst das Feld weg.
  const [editingOpenEntry, setEditingOpenEntry] = useState(false);
  const [formData, setFormData] = useState({
    date: format(new Date(), 'yyyy-MM-dd'),
    start_time: '08:00',
    end_time: '17:00',
    break_minutes: 0,
    note: '',
    sunday_exception_reason: '',
  });
  const [errors, setErrors] = useState<{
    start_time?: string;
    end_time?: string;
    overlap?: string;
    break_time?: string;
    break_waiver_reason?: string;
    max_hours_reason?: string;
  }>({});
  // #540 (A1-12): Pausen-Vorschlag statt stiller Automatik — die Person
  // entscheidet (30 Min. eintragen oder bewusst ohne Pause speichern).
  const [breakSuggestion, setBreakSuggestion] = useState(false);
  const [noBreakConfirmed, setNoBreakConfirmed] = useState(false);
  const { confirmState, confirm, handleConfirm, handleCancel } = useConfirm();
  const [weekOffset, setWeekOffset] = useState(0);

  // #144 §4 ArbZG: "Pflicht-Pause war nicht möglich" exception.
  const [breakWaiverChecked, setBreakWaiverChecked] = useState(false);
  const [breakWaiverReason, setBreakWaiverReason] = useState('');
  // Mehr als 10 Stunden am Tag (§3 ArbZG): nur mit Begründung. `maxHoursFor` = Zeiten,
  // für die der Server sie verlangt hat (die Vorprüfung im Browser kannte den Tag nicht ganz).
  const [maxHoursReason, setMaxHoursReason] = useState('');
  const [maxHoursFor, setMaxHoursFor] = useState<string | null>(null);
  const [maxHoursFocus, setMaxHoursFocus] = useState(0);
  // Guards against double-submit (esp. the approval path, which would otherwise
  // create two pending change requests on a fast double-click).
  const [submitting, setSubmitting] = useState(false);
  // Whether the practice requires admin approval for such exceptions (public setting).
  const [breakApprovalRequired, setBreakApprovalRequired] = useState(false);
  // #499: die Praxis kann die Ausnahme ganz abschalten — dann keine Checkbox,
  // der §4-Hinweis bleibt eine harte Sperre (der Server lehnt sonst mit 400 ab).
  const breakExceptionAllowed = useSystemStore((s) => s.isBreakExceptionAllowed());

  // Spec 2026-10-08 (8.4, 14): Blöcke von heute und Puffer aus /clock-status —
  // für die §4-Vorprüfung (Lückensegmente) und die Vorbelegung neuer Einträge.
  // Ohne Antwort (oder fremde Form) bleibt alles wie bisher; der Server prüft ohnehin.
  // Gesamtreview 1.20 (Fund 24): Puffer = der AKTUELLE Mandanten-Puffer
  // (`tenant_grace_minutes`), mit dem der Server eine Neuanlage und einen
  // Eintrag ohne gespeicherten Puffer kappt (E80) — nicht `grace_minutes`: das
  // ist eingestempelt der Puffer des offenen Eintrags (fürs Ausstempeln im
  // StampWidget) und weicht ab, sobald die Verwaltung den Puffer danach ändert.
  const [clockInfo, setClockInfo] = useState<{ blocks: TimeBlock[]; grace: number; blockless: boolean }>(
    { blocks: [], grace: 15, blockless: false });
  useEffect(() => {
    let cancelled = false;
    apiClient
      .get('/time-entries/clock-status')
      .then((res) => {
        if (cancelled) return;
        const d = res.data;
        const grace = typeof d?.tenant_grace_minutes === 'number'
          ? d.tenant_grace_minutes
          : (typeof d?.grace_minutes === 'number' ? d.grace_minutes : 15);
        setClockInfo({
          blocks: Array.isArray(d?.blocks_today) ? d.blocks_today : [],
          grace,
          blockless: d?.blockless_workday === true,
        });
      })
      .catch(() => { /* Vorprüfung ohne Blöcke */ });
    return () => { cancelled = true; };
  }, [stampVersion]);

  // Spec 14: Von/Bis neuer Einträge aus den heutigen Blöcken vorbelegen.
  // Abhängig vom INHALT der Blöcke, nicht von der Array-Referenz: ein
  // Neuladen nach dem Stempeln (stampVersion) mit denselben Blöcken darf
  // schon getippte Zeiten eines offenen Formulars nicht überschreiben.
  const blocksKey = JSON.stringify(clockInfo.blocks);
  useEffect(() => {
    const span = blocksSpan(clockInfo.blocks);
    if (!span || editingId) return;
    setFormData((f) => (f.date === format(new Date(), 'yyyy-MM-dd')
      ? { ...f, start_time: span.start, end_time: span.end }
      : f));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [blocksKey]);

  // Gesamtreview 1.20 B6 (PR2 Task 17): Blöcke und Puffer des FORMULAR-Datums.
  // Heute aus /clock-status (oben); an jedem anderen Tag aus /day-blocks — sonst
  // rechneten §4-Vorprüfung und Pausen-Automatik dort ohne Blöcke und sperrten
  // einen geteilten Dienst fälschlich (die Lücke deckt §4) bzw. zogen eine Pause
  // zusätzlich zur Lücke ab. Nur Admins erfassen eigene Einträge vergangener Tage
  // direkt bzw. ändern das Datum (Mitarbeitende: nur heute, #502).
  const todayIso = format(new Date(), 'yyyy-MM-dd');
  const [otherDayInfo, setOtherDayInfo] = useState<
    { date: string; blocks: TimeBlock[] | null; grace: number | null; blockless: boolean } | null
  >(null);
  const needsOtherDay = showForm && /^\d{4}-\d{2}-\d{2}$/.test(formData.date) && formData.date !== todayIso;
  useEffect(() => {
    if (!needsOtherDay) return;
    const date = formData.date;
    let cancelled = false;
    apiClient
      .get(`/time-entries/day-blocks?date=${date}`)
      .then((res) => {
        if (cancelled) return;
        const d = res.data;
        setOtherDayInfo({
          date,
          blocks: Array.isArray(d?.blocks) ? d.blocks : [],
          grace: typeof d?.grace_minutes === 'number' ? d.grace_minutes : null,
          blockless: d?.blockless_workday === true,
        });
      })
      .catch(() => {
        // Unbekannt → keine Vorprüfung, keine Pausen-Automatik; der Server entscheidet.
        if (!cancelled) setOtherDayInfo({ date, blocks: null, grace: null, blockless: false });
      });
    return () => { cancelled = true; };
  }, [needsOtherDay, formData.date]);

  /** Blöcke + Puffer des Formular-Datums; `null` = (noch) nicht bekannt. */
  const formDayBlocks = (): { blocks: TimeBlock[]; grace: number; blockless: boolean } | null => {
    if (formData.date === todayIso) return clockInfo;
    if (otherDayInfo?.date !== formData.date || otherDayInfo.blocks === null) return null;
    return {
      blocks: otherDayInfo.blocks, grace: otherDayInfo.grace ?? clockInfo.grace, blockless: otherDayInfo.blockless,
    };
  };

  // #491 F4: §10-Ausnahmegrund an Sonn- UND Feiertagen (vorher nur Sonntag) —
  // dieselbe Regel wie im Antragsformular. Feiertage erst laden, wenn das
  // Formular offen ist.
  const showSundayReason = useSundayOrHoliday(
    formData.date,
    editingId ? entries.find((e) => e.id === editingId) : null,
    showForm,
  );

  // Change request modal
  const [crModalOpen, setCrModalOpen] = useState(false);
  const [crEntry, setCrEntry] = useState<TimeEntry | null>(null);
  const [crType, setCrType] = useState<'create' | 'update' | 'delete'>('update');
  const [crRequestCredit, setCrRequestCredit] = useState(false);  // Spec P21

  // Tab navigation
  const [searchParams, setSearchParams] = useSearchParams();
  const activeTab = searchParams.get('tab') ?? 'eintraege';

  const setTab = (tab: string) => {
    setSearchParams(tab === 'eintraege' ? {} : { tab });
  };

  // F-047: refactored to take a cancellation flag so both useEffects
  // can share the same loader without racing against unmount.
  const fetchEntriesWithCancel = async (cancelRef: { cancelled: boolean }) => {
    try {
      const response = await apiClient.get(`/time-entries?month=${currentMonth}&limit=500`);
      if (cancelRef.cancelled) return;
      setEntries(response.data);
    } catch (error) {
      if (!cancelRef.cancelled) {
        console.error('fetchEntries failed', error);
        toast.error('Fehler beim Laden der Zeiteinträge');
      }
    } finally {
      if (!cancelRef.cancelled) setLoading(false);
    }
  };

  useEffect(() => {
    const cancelRef = { cancelled: false };
    fetchEntriesWithCancel(cancelRef);
    return () => { cancelRef.cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentMonth]);

  // #144: read the public setting to decide whether to hint at the approval flow.
  useEffect(() => {
    let cancelled = false;
    apiClient
      .get('/settings')
      .then((res) => {
        if (!cancelled) setBreakApprovalRequired(!!res.data?.break_exception_requires_approval);
      })
      .catch(() => { /* non-fatal: hint just won't show */ });
    return () => { cancelled = true; };
  }, []);

  // Refresh entries after FAB clock-in/out
  useEffect(() => {
    if (stampVersion === 0) return;
    const cancelRef = { cancelled: false };
    fetchEntriesWithCancel(cancelRef);
    return () => { cancelRef.cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stampVersion]);

  const fetchEntries = async () => {
    // Legacy sync wrapper retained for existing callers (form submit, etc.)
    await fetchEntriesWithCancel({ cancelled: false });
  };

  /** Rechengrundlage des Formular-Tages: die übrigen Einträge und die Eingabe, wie der
   *  Server sie anrechnet (Hülle, Lücken, Puffer) — für §4 und die 10-Stunden-Grenze. */
  const dayComputation = () => {
    // Same-day closed entries (offene Einträge zählen nicht).
    const sameDay = entries.filter(
      (entry) => entry.date === formData.date && entry.id !== editingId && entry.end_time
    );
    const known = formDayBlocks();
    const dayBlocks = known?.blocks ?? [];
    const dayGrace = known?.grace ?? clockInfo.grace;
    const existingBlocks = sameDay.map((e) => {
      const stored = e.uncredited_minutes ?? 0;
      const segs = e.credit_override
        ? []
        : gapSegments(dayBlocks, e.clamp_grace_minutes ?? dayGrace, e.start_time, e.end_time!);
      const matches = segs.reduce((a, b) => a + b, 0) === stored;
      return {
        start: hhmmToMinutes(e.start_time),
        end: hhmmToMinutes(e.end_time!),
        brk: e.break_minutes,
        deduct: stored,
        pauseSegments: matches ? segs : [],
      };
    });
    const editing = editingId ? entries.find((x) => x.id === editingId) : undefined;
    // Gesamtreview PR2 (Fund 13): §4 rechnet der Server auf der GEKAPPTEN Zeit
    // (E43) — auch die Hülle, nicht nur die Lücke. Bestehende Einträge tragen
    // ihre wirksamen Zeiten schon; die Eingabe wird hier wie beim Speichern
    // gekappt. Ein anerkannter Eintrag wird nicht gekappt (P3).
    const newGrace = editing?.clamp_grace_minutes ?? dayGrace;
    const newSpan = editing?.credit_override
      ? { start: formData.start_time, end: formData.end_time }
      : hullClamp(dayBlocks, newGrace, formData.start_time, formData.end_time, known?.blockless ?? false);
    const newSegs = editing?.credit_override
      ? []
      : gapSegments(dayBlocks, newGrace, newSpan.start, newSpan.end);
    // Gesamtreview 1.20 (B1): ändert die Bearbeitung weder Datum, Beginn, Ende
    // noch Pause, prüft der Server §4 nicht hart (sein Ergebnis wäre das des
    // gespeicherten Stands) — die Vorprüfung auch nicht. Sonst sperrte schon eine
    // reine Notiz an einem Eintrag ohne Pflicht-Pause, bei abgeschalteter
    // Ausnahme (#499) sogar ohne Ausweg. Eine schon dokumentierte Ausnahme bleibt
    // am Eintrag stehen.
    const timesUnchanged = !!editing
      && formData.date === editing.date
      && formData.start_time === editing.start_time.substring(0, 5)
      && formData.end_time === (editing.end_time ?? '').substring(0, 5)
      && formData.break_minutes === editing.break_minutes;
    return { known, existingBlocks, editing, newSpan, newSegs, timesUnchanged };
  };

  /** Mehr als 10 Stunden angerechnet (Vorprüfung; Zwilling von `arbzg_utils.enforce_max_hours`):
   *  `over` blendet die Begründung ein, `request` sagt voraus, ob daraus ein Antrag wird. */
  const maxHoursCheck = (): { over: boolean; request: boolean } => {
    const none = { over: false, request: false };
    if (!showForm || user?.exempt_from_arbzg || !formData.end_time) return none;
    const { known, existingBlocks, editing, newSpan, newSegs, timesUnchanged } = dayComputation();
    const sum = (xs: number[]) => xs.reduce((s, x) => s + x, 0);
    const others = sum(existingBlocks.map((x) => Math.max(0, x.end - x.start - x.brk - x.deduct)));
    const previous = editing?.end_time && editing.date === formData.date
      ? others + Math.round(editing.net_hours * 60) : null;
    if (timesUnchanged) return { over: (previous ?? 0) > MAX_DAILY_MINUTES, request: false };
    if (!known) return none;
    const next = others + Math.max(0, hhmmToMinutes(newSpan.end) - hhmmToMinutes(newSpan.start)
      - sum(newSegs) - formData.break_minutes);
    if (!(next > MAX_DAILY_MINUTES)) return none;
    // Die Korrektur nach unten an einem echten Stempel braucht keine Genehmigung.
    const shortens = previous !== null && !editing?.auto_closed && previous > MAX_DAILY_MINUTES && next < previous;
    return { over: true, request: user?.role !== 'admin' && !shortens };
  };
  const maxHours = maxHoursCheck();
  const timesKey = [formData.date, formData.start_time, formData.end_time, formData.break_minutes].join('|');
  const maxHoursDemanded = maxHoursFor === timesKey;
  const showMaxHours = maxHours.over || maxHoursDemanded;
  // Einen anderen Text für eine schon gespeicherte Begründung muss die Verwaltung genehmigen.
  const storedMaxHoursReason = (editingId && entries.find((x) => x.id === editingId)?.max_hours_exception_reason) || '';
  const replacesMaxHoursReason = !!storedMaxHoursReason && !!maxHoursReason.trim()
    && maxHoursReason.trim() !== storedMaxHoursReason;
  const maxHoursBecomesRequest = maxHours.request
    || ((maxHoursDemanded || replacesMaxHoursReason) && user?.role !== 'admin');

  const validateTimeEntry = (): boolean => {
    const newErrors: typeof errors = {};

    // U2: ein laufender Eintrag hat (noch) kein Ende — Endzeit>Startzeit,
    // Ueberschneidung und die §4-Pausenpruefung sind darauf nicht anwendbar
    // (sie rechnen alle mit einer Endzeit). Gespeichert wird nur Datum/Beginn/
    // Pause/Notiz; das Ende setzt das Ausstempeln.
    if (editingOpenEntry && !formData.end_time) {
      setErrors({});
      return true;
    }

    if (formData.start_time >= formData.end_time) {
      newErrors.end_time = 'Endzeit muss nach Startzeit liegen';
    }

    // #538 (A1-02): Überschneidung wie der Server (`entry_guard_service`) —
    // Anwesenheit laut Stempel, laufende Einträge bis jetzt, Anstoßen erlaubt.
    // Beim Bearbeiten nur, wenn sich die Anwesenheit ändert (Bestand bleibt
    // bearbeitbar); die zurückgeschickte angerechnete Zeit gilt als der Rohstempel.
    {
      const nowD = new Date();
      const nowHHMM = `${String(nowD.getHours()).padStart(2, '0')}:${String(nowD.getMinutes()).padStart(2, '0')}`;
      const todayStr = format(nowD, 'yyyy-MM-dd');
      const editingEntry = editingId ? entries.find((x) => x.id === editingId) : undefined;
      const echoStart = editingEntry && formData.start_time === editingEntry.start_time.substring(0, 5)
        ? (editingEntry.raw_start_time || editingEntry.start_time) : formData.start_time;
      const echoEnd = editingEntry?.end_time && formData.end_time === editingEntry.end_time.substring(0, 5)
        ? (editingEntry.auto_closed ? editingEntry.end_time : (editingEntry.raw_end_time || editingEntry.end_time))
        : formData.end_time;
      const cand = presenceInterval(echoStart, echoEnd || null, { onDate: formData.date, today: todayStr, now: nowHHMM });
      const before = editingEntry ? entryInterval(editingEntry, { today: todayStr, now: nowHHMM }) : null;
      const unchanged = !!editingEntry && editingEntry.date === formData.date && !!before
        && before.start === cand.start && (before.end === cand.end || (before.running && cand.running));
      if (!unchanged) {
        const other = findOverlap(entries, cand, { date: formData.date, today: todayStr, now: nowHHMM, excludeId: editingId });
        if (other) newErrors.overlap = overlapMessage(other, formData.date);
      }
    }

    // Client-side break validation (ArbZG §4). §18 ArbZG: leitende Angestellte
    // (exempt_from_arbzg) are skipped — the backend honours the exemption on
    // every write path, so the client must mirror that.
    // Also count gaps between other entries on same day (skip open entries)
    // §4 Satz 2: only gaps >= 15 min count as valid break segments.
    // Spec 8.2/8.4: an heutigen Einträgen zählen Lückensegmente ≥ 15 Min als Pause
    // und nicht angerechnete Minuten nicht als Arbeitszeit — wie der Server.
    // Bestehende Einträge mit IHREM Puffer (E80); weicht Σ Segmente vom
    // gespeicherten Wert ab, zählt der gespeicherte als Abzug, nicht als Pause.
    // Gesamtreview B6: die Blöcke des FORMULAR-Datums (nicht nur heute); sind sie
    // noch nicht bekannt, entfällt die Vorprüfung — der Server entscheidet.
    const { known, existingBlocks, newSpan, newSegs, timesUnchanged } = dayComputation();
    const breakError = timesUnchanged || !known ? null : computeBreakError(
      existingBlocks,
      newSpan.start,
      newSpan.end,
      formData.break_minutes,
      !!user?.exempt_from_arbzg,
      newSegs,
    );
    if (breakError) {
      if (!breakExceptionAllowed) {
        // #499: Ausnahme abgeschaltet → nur die Pause selbst hilft.
        newErrors.break_time = `${breakError}. ${BREAK_EXCEPTION_DISABLED_HINT}`;
      } else if (breakWaiverChecked) {
        // #144: the user opted to document an exception → the §4 block is
        // lifted, but the reason is mandatory (backend enforces this too).
        // #540 (A1-05): Pflicht und Mindestlänge wie der Server.
        const reasonError = breakWaiverReasonError(breakWaiverReason);
        if (reasonError) newErrors.break_waiver_reason = reasonError;
      } else {
        // Still show the §4 hint, but don't treat it as a hard block on its
        // own — surface it so the user sees the "Pause nicht möglich" option.
        newErrors.break_time = breakError;
      }
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!validateTimeEntry()) {
      return;
    }
    // Nur „zu kurz“ hält der Browser auf; ob eine Begründung nötig ist, sagt der Server.
    const maxHoursText = showMaxHours ? maxHoursReason.trim() : '';
    const maxHoursError = optionalMaxHoursReasonError(maxHoursText);
    if (maxHoursError) {
      setErrors({ max_hours_reason: maxHoursError });
      setMaxHoursFocus((k) => k + 1);
      return;
    }

    if (submitting) return;
    setSubmitting(true);

    // #540 (A1-12): bis dahin setzte das Formular bei einem neuen Eintrag über
    // 6 h ohne Pause still 30 Min. ein — im §16-Beleg stand dann eine Pause, die
    // niemand angegeben hat (und die einen §4-Verstoß verdecken konnte). Jetzt
    // ein sichtbarer Vorschlag: „30 Min. eintragen" oder bewusst „ohne Pause
    // speichern". Nicht, wenn eine Lücke zwischen den Arbeitsblöcken §4 schon
    // deckt (Spec 8.4, E45), und nicht mit dokumentierter Ausnahme.
    let submitData: typeof formData & { break_waiver_reason?: string } = { ...formData };
    // Gesamtreview B6: mit den Blöcken des Formular-Datums; unbekannt → kein
    // Vorschlag (der Server entscheidet).
    const autoDay = formDayBlocks();
    const waiverActive = breakExceptionAllowed && breakWaiverChecked;
    if (!editingId && submitData.break_minutes === 0 && autoDay && !waiverActive && !noBreakConfirmed) {
      // Gesamtreview PR2 (Fund 13): angerechnet = gekappt (Hülle) minus Lücke.
      const span = hullClamp(
        autoDay.blocks, autoDay.grace, submitData.start_time, submitData.end_time, autoDay.blockless);
      const gross = hhmmToMinutes(span.end) - hhmmToMinutes(span.start);
      const segs = gapSegments(autoDay.blocks, autoDay.grace, span.start, span.end);
      const credited = gross - segs.reduce((a, b) => a + b, 0);
      const covered = segs.filter((s) => s >= 15).reduce((a, b) => a + b, 0);
      if (credited > 360 && covered < 30) {
        setBreakSuggestion(true);
        setSubmitting(false);
        return;
      }
    }

    // #144: attach the documented break-exception reason when the user opted in.
    // #499: nie, wenn die Praxis die Ausnahme abgeschaltet hat (auch nicht die
    // aus einem Alt-Eintrag vorbelegte Begründung).
    if (breakExceptionAllowed && breakWaiverChecked && breakWaiverReason.trim()) {
      submitData = { ...submitData, break_waiver_reason: breakWaiverReason.trim() };
    }

    try {
      // U2: den laufenden Eintrag als TEILWEISEN PUT speichern — ohne
      // `end_time`, damit er offen bleibt. Der Server lehnt ein Ende in der
      // Zukunft zusaetzlich mit 400 ab (zweite Verteidigungslinie).
      const payload: Record<string, unknown> = { ...submitData };
      if (editingId && editingOpenEntry && !formData.end_time) {
        delete payload.end_time;
      }
      // #491 (Gesamtreview B6): den §10-Grund nur mitschicken, wenn das Feld
      // sichtbar ist (Sonn- oder Feiertag). Sonst ginge ein am Sonntag getippter
      // Grund nach dem Wechsel auf einen Werktag mit, und das Bearbeiten eines
      // Werktags-Eintrags schickte immer '' — wie im Monatsjournal fehlt das Feld
      // dann, ein gespeicherter Grund bleibt beim PUT unverändert.
      if (!showSundayReason) {
        delete payload.sunday_exception_reason;
      }
      if (maxHoursText) payload.max_hours_exception_reason = maxHoursText;
      let response;
      if (editingId) {
        response = await apiClient.put(`/time-entries/${editingId}`, payload);
      } else {
        response = await apiClient.post('/time-entries', payload);
      }

      // 202 = als Antrag eingereicht (Pausenausnahme #144, mehr als 10 Stunden), noch nicht gespeichert.
      if (response.status === 202) {
        showArbzgWarnings(toast, response.data?.warnings);
        toast.info(
          response.data?.detail ??
            'Pflicht-Pause-Ausnahme zur Genehmigung eingereicht.',
        );
        fetchEntries();
        resetForm();
        return;
      }

      toast.success(editingId ? 'Zeiteintrag erfolgreich aktualisiert' : 'Zeiteintrag erfolgreich erstellt');
      const saved: TimeEntry = response.data;
      showArbzgWarnings(toast, saved.warnings, saved);
      fetchEntries();
      resetForm();
    } catch (error: any) {
      const msg = getErrorMessage(error, 'Fehler beim Speichern');
      if (error?.response?.status === 409 && msg.startsWith('Überschneidung')) {
        // #538 (A1-02): Sperre mit Hinweis am Formular (nicht nur als Toast).
        setErrors((prev) => ({ ...prev, overlap: msg }));
      } else if (isMaxHoursReasonError(error)) {
        setMaxHoursFor(timesKey);
        setErrors((prev) => ({ ...prev, max_hours_reason: msg }));
        setMaxHoursFocus((k) => k + 1);
      } else {
        toast.error(msg);
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleEdit = (entry: TimeEntry) => {
    setEditingId(entry.id);
    // U2 (Audit 2026-07-31): ein noch LAUFENDER Eintrag (ohne Ende) wurde mit dem
    // festen Wert '17:00' vorbelegt, und `end_time` ging immer mit — wer mittags
    // nur eine Notiz nachtrug, schloss ihn damit unbemerkt auf 17:00. Beim
    // naechsten Einstempeln entstand eine zweite, ueberlappende Zeile (es gibt
    // keine Ueberschneidungspruefung), und §4 meldete eine Pausenverletzung fuer
    // nie gearbeitete Zeit — Spaetdienste und §18-befreite MA merkten davon gar
    // nichts. Jetzt bleibt das Feld leer und wird beim Speichern weggelassen
    // (teilweiser PUT); der Eintrag bleibt offen.
    setEditingOpenEntry(!entry.end_time);
    setFormData({
      date: entry.date,
      start_time: entry.start_time.substring(0, 5),
      end_time: editableEnd(entry) ?? '',
      break_minutes: entry.break_minutes,
      note: entry.note || '',
      sunday_exception_reason: entry.sunday_exception_reason || '',
    });
    setErrors({});
    // #144: pre-fill the waiver from an existing entry so re-saving keeps it.
    setBreakWaiverChecked(!!entry.break_waiver_reason);
    setBreakWaiverReason(entry.break_waiver_reason || '');
    setMaxHoursReason(entry.max_hours_exception_reason || '');
    setMaxHoursFor(null);
    setShowForm(true);
  };

  const handleDelete = (id: string) => {
    confirm({
      title: 'Eintrag löschen',
      message: 'Möchten Sie diesen Zeiteintrag wirklich löschen?',
      confirmLabel: 'Löschen',
      variant: 'danger',
      onConfirm: async () => {
        try {
          await apiClient.delete(`/time-entries/${id}`);
          toast.success('Zeiteintrag erfolgreich gelöscht');
          fetchEntries();
        } catch (error: any) {
          // zeit-08: Serverbegründung zeigen (409 anerkannt → Änderungsantrag, 404 …).
          toast.error(getErrorMessage(error, 'Fehler beim Löschen'));
          if (error?.response?.status === 404) fetchEntries();
        }
      },
    });
  };

  // zeit-01: „Neuer Eintrag“ startet immer mit sauberem Zustand — ein früheres
  // Bearbeiten darf nicht als editingId überleben (sonst PUT auf den alten Eintrag).
  const openNewEntryForm = () => {
    resetForm();
    setShowForm(true);
  };

  const openChangeRequest = (entry: TimeEntry, type: 'update' | 'delete', requestCredit = false) => {
    setCrEntry(entry);
    setCrType(type);
    setCrRequestCredit(requestCredit);
    setCrModalOpen(true);
  };

  const openCreateChangeRequest = () => {
    setCrEntry(null);
    setCrType('create');
    setCrRequestCredit(false);
    setCrModalOpen(true);
  };

  const resetForm = () => {
    setShowForm(false);
    setEditingId(null);
    setEditingOpenEntry(false);  // U2
    const today = format(new Date(), 'yyyy-MM-dd');
    const targetHours = getDailyTargetHours(user, today);
    const defaultEnd = targetHours > 0 ? addHoursToTime('08:00', targetHours) : '17:00';
    const span = blocksSpan(clockInfo.blocks);  // Spec 14
    setFormData({
      date: today,
      start_time: span?.start ?? '08:00',
      end_time: span?.end ?? defaultEnd,
      break_minutes: 0,
      note: '',
      sunday_exception_reason: '',
    });
    setErrors({});
    setBreakWaiverChecked(false);
    setBreakWaiverReason('');
    setMaxHoursReason('');
    setMaxHoursFor(null);
    setBreakSuggestion(false);
    setNoBreakConfirmed(false);
  };

  // #592: in ganzen Minuten summieren — die Summe ist exakt die der
  // angezeigten Zeilen (H:MM), unabhängig von den Nachkommastellen der API.
  const totalNet = entries.reduce((sum, entry) => sum + Math.round(entry.net_hours * 60), 0) / 60;
  const weekdayNames = ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa'];
  const isAdmin = user?.role === 'admin';
  // Spec P21: die Anrechnung wird an eigenen, geschlossenen, nicht anerkannten
  // Einträgen beantragt — auch am heutigen (Gesamtreview PR2, Fund 1: der
  // Lückentext an clock_out/create/update betrifft für Mitarbeitende immer den
  // heutigen Eintrag; der Server nimmt den Antrag dafür an, solange das Datum
  // bleibt). Ob nicht angerechnete Zeit vorliegt, entscheidet RawStampNote.
  // Admins erkennen eigene Zeit direkt an (renderStampNote), wie im Journal.
  const creditRequestFor = (entry: TimeEntry) => (
    !isAdmin && !!entry.end_time && !entry.credit_override
      && entry.date <= format(new Date(), 'yyyy-MM-dd')
      ? () => openChangeRequest(entry, 'update', true)
      : undefined
  );
  // Eine Quelle für Tabelle und Mobilkarte.
  const renderStampNote = (entry: TimeEntry, className?: string) => (
    <>
      <RawStampNote {...stampNoteProps(entry)} className={className} onRequestCredit={creditRequestFor(entry)} />
      {isAdmin && (
        <div className="mt-1 mb-2 empty:hidden">
          <CreditOverrideButton entry={entry} onDone={() => { void fetchEntries(); }} />
        </div>
      )}
    </>
  );
  // P3: ein anerkannter Eintrag ist für Mitarbeitende nur per Antrag änderbar
  // (der Server antwortet auf PUT/DELETE mit 409). Ist er von heute (für
  // Mitarbeitende heißt `is_editable` genau das), nimmt der Server Änderungs-
  // und Löschantrag seit Ultrareview 1.20 (Fund 1) auch heute an — vorher eine
  // Sackgasse bis morgen. Angeboten werden die Antragsknöpfe plus Hinweis.
  const lockedAsCredited = (entry: TimeEntry) => entry.is_editable && !!entry.credit_override && !isAdmin;
  const directlyEditable = (entry: TimeEntry) => entry.is_editable && !lockedAsCredited(entry);
  // #502: Mitarbeitende verschieben einen Eintrag beim Bearbeiten nicht auf
  // einen anderen Tag — der Server lehnt jedes andere Datum als heute mit 403
  // ab (Einträge vergangener Tage nur per Änderungsantrag). Gespeichert wird
  // weiter mit dem Datum des Eintrags (= heute).
  const dateLocked = !!editingId && !isAdmin;

  return (
    <div>
      <ConfirmDialog
        isOpen={confirmState.isOpen}
        title={confirmState.title}
        message={confirmState.message}
        confirmLabel={confirmState.confirmLabel}
        variant={confirmState.variant}
        onConfirm={handleConfirm}
        onCancel={handleCancel}
      />

      {crModalOpen && (
        <ChangeRequestForm
          entry={crEntry}
          requestType={crType}
          requestCredit={crRequestCredit}
          onClose={() => setCrModalOpen(false)}
          onSuccess={(warnings) => {
            setCrModalOpen(false);
            toast.success(crRequestCredit ? 'Antrag auf Anrechnung eingereicht' : 'Änderungsantrag erfolgreich erstellt');
            showArbzgWarnings(toast, warnings);
          }}
        />
      )}

      <div className="flex items-center justify-between gap-2 mb-6 min-w-0">
        <h1 className="text-2xl sm:text-3xl font-bold text-text-primary truncate">Zeiterfassung</h1>
        {activeTab === 'eintraege' && (
          <div className="flex items-center gap-2 shrink-0">
            {!isAdmin && (
              <Button
                variant="warning"
                size="md"
                onClick={openCreateChangeRequest}
                title="Antrag für vergangenen Tag stellen"
              >
                {/* #502-Review: der Datums-Hinweis im Formular verweist auf
                    diesen Knopf über seine Beschriftung — sie steht deshalb auf
                    jeder Breite. Unter sm entfällt dafür das Symbol, sonst
                    kürzt die Kopfzeile „Zeiterfassung" schon auf 360-px-Handys. */}
                <FileEdit size={20} className="hidden sm:inline mr-2" aria-hidden="true" />
                Antrag
              </Button>
            )}
            <Button
              variant={showForm ? 'ghost' : 'primary'}
              size="md"
              icon={showForm ? X : Plus}
              onClick={() => (showForm ? resetForm() : openNewEntryForm())}
              // P1.2: unter sm ist die Beschriftung ausgeblendet — der Name muss
              // trotzdem am Knopf stehen (Bildschirmleser, Sprachsteuerung).
              aria-label={showForm ? 'Abbrechen' : 'Neuer Eintrag'}
              title={showForm ? 'Abbrechen' : 'Neuer Eintrag'}
            >
              <span className="hidden sm:inline">{showForm ? 'Abbrechen' : 'Neuer Eintrag'}</span>
            </Button>
          </div>
        )}
      </div>

      {/* Tab Bar */}
      <div className="flex gap-1 bg-muted rounded-xl p-1 mb-6">
        {[
          { id: 'eintraege', label: 'Einträge' },
          { id: 'journal', label: 'Journal' },
          { id: 'requests', label: 'Anträge' },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setTab(tab.id)}
            className={`flex-1 px-4 py-2 text-sm font-medium rounded-xl transition-all ${
              activeTab === tab.id
                ? 'bg-primary text-white shadow-soft'
                : 'text-text-secondary hover:text-text-primary'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      {activeTab === 'journal' && <Journal />}
      {activeTab === 'requests' && <ChangeRequests />}
      {activeTab === 'eintraege' && <>

      {/* Entry Form */}
      <style>{`
        @keyframes slideUpSheet {
          from { transform: translateY(100%); opacity: 0; }
          to { transform: translateY(0); opacity: 1; }
        }
      `}</style>
      {showForm && (
        <>
          {/* Mobile backdrop */}
          <div
            className="md:hidden fixed inset-0 bg-black/40 z-40"
            onClick={resetForm}
            aria-hidden="true"
          />
          <DialogFocusTrap
            active={!isDesktop}
            focusTrapOptions={{ allowOutsideClick: true, escapeDeactivates: false, returnFocusOnDeactivate: true, fallbackFocus: '#main-content' }}
          >
          <div
            role={isDesktop ? 'region' : 'dialog'}
            aria-modal={isDesktop ? undefined : 'true'}
            aria-label={editingId ? 'Eintrag bearbeiten' : 'Neuer Zeiteintrag'}
            onKeyDown={(e) => {
              if (!isDesktop && e.key === 'Escape') {
                e.stopPropagation();
                resetForm();
              }
            }}
            className="bg-white fixed bottom-0 left-0 right-0 z-50 rounded-t-2xl shadow-2xl border-t border-gray-200 md:static md:rounded-xl md:shadow-xs md:border md:p-6 md:mb-6"
            style={{ animation: 'slideUpSheet 0.25s ease-out' }}
          >
            {/* Mobile handle bar */}
            <div className="md:hidden flex justify-center pt-3 pb-1">
              <div className="w-10 h-1 bg-gray-300 rounded-full" />
            </div>
            {/* Mobile header with close button */}
            <div className="md:hidden flex items-center justify-between px-4 pb-3 border-b border-gray-100">
              <h3 className="text-base font-semibold text-gray-900">
                {editingId ? 'Eintrag bearbeiten' : 'Neuer Zeiteintrag'}
              </h3>
              <button onClick={resetForm} className="p-2 text-gray-500 hover:text-gray-700" aria-label="Formular schließen">
                <X size={20} aria-hidden="true" />
              </button>
            </div>
            {/* Desktop title */}
            <h3 className="hidden md:block text-lg font-semibold mb-4">
              {editingId ? 'Eintrag bearbeiten' : 'Neuer Zeiteintrag'}
            </h3>
          {errors.overlap && (
            <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg" role="alert">
              <p className="text-sm text-red-800 font-medium">{errors.overlap}</p>
            </div>
          )}
          {errors.break_time && (
            <div className="mb-4 p-3 bg-amber-50 border border-amber-200 rounded-lg" role="alert">
              <p className="text-sm text-amber-800 font-medium">{errors.break_time}</p>
            </div>
          )}
          {breakSuggestion && (
            <div className="mb-4 p-3 bg-amber-50 border border-amber-200 rounded-lg" role="alert">
              <p className="text-sm text-amber-900 font-medium">
                Dieser Eintrag ist länger als 6 Stunden und hat keine Pause. Bei mehr als 6 Stunden
                Arbeitszeit sind mindestens 30 Minuten Pause vorgeschrieben (§ 4 ArbZG). Bitte tragen
                Sie die tatsächliche Pause ein.
              </p>
              <div className="flex flex-wrap gap-2 mt-2">
                <button
                  type="button"
                  onClick={() => {
                    setFormData((f) => ({ ...f, break_minutes: 30 }));
                    setBreakSuggestion(false);
                  }}
                  className="px-3 py-1.5 text-sm rounded-lg bg-amber-500 text-gray-900 hover:bg-amber-400"
                >
                  30 Min. Pause eintragen
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setNoBreakConfirmed(true);
                    setBreakSuggestion(false);
                  }}
                  className="px-3 py-1.5 text-sm rounded-lg border border-amber-400 text-amber-900 hover:bg-amber-100"
                >
                  Keine Pause gemacht – ohne Pause speichern
                </button>
              </div>
            </div>
          )}

          {/* #144 §4 ArbZG: documented exception when the mandatory break was
              not possible. Only offered to non-exempt users (exempt skip §4). */}
          {!user?.exempt_from_arbzg && breakExceptionAllowed && (errors.break_time || breakWaiverChecked) && (
            <div className="mb-4 p-3 bg-amber-50 border border-amber-200 rounded-lg">
              <label className="flex items-start gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={breakWaiverChecked}
                  onChange={(e) => {
                    setBreakWaiverChecked(e.target.checked);
                    setErrors((prev) => ({ ...prev, break_time: undefined, break_waiver_reason: undefined }));
                  }}
                  className="mt-0.5 h-4 w-4 rounded border-amber-400 text-amber-700 focus:ring-amber-400"
                />
                <span className="text-sm text-amber-900 font-medium">
                  Pflicht-Pause war nicht möglich
                </span>
              </label>
              <p className="text-xs text-amber-700 mt-1">
                Hinweis: Die Pausenpflicht nach §4 ArbZG bleibt bestehen — diese Angabe dokumentiert
                die Ausnahme nachvollziehbar, sie hebt die Pflicht nicht auf.
              </p>
              {breakWaiverChecked && (
                <div className="mt-3">
                  <label htmlFor="break-waiver-reason" className="block text-sm font-medium text-amber-900 mb-1">
                    Begründung <span className="text-amber-700">(erforderlich)</span>
                  </label>
                  <textarea
                    id="break-waiver-reason"
                    value={breakWaiverReason}
                    onChange={(e) => {
                      setBreakWaiverReason(e.target.value);
                      if (e.target.value.trim()) {
                        setErrors((prev) => ({ ...prev, break_waiver_reason: undefined }));
                      }
                    }}
                    rows={2}
                    placeholder="z. B. akuter Notfall, durchgehende Patientenversorgung ohne Vertretung"
                    aria-invalid={errors.break_waiver_reason ? 'true' : 'false'}
                    className={`w-full px-3 py-2 border rounded-lg focus:ring-2 focus:ring-amber-400 bg-white ${
                      errors.break_waiver_reason ? 'border-red-500' : 'border-amber-300'
                    }`}
                  />
                  {errors.break_waiver_reason && (
                    <p className="text-sm text-red-600 mt-1" role="alert">{errors.break_waiver_reason}</p>
                  )}
                  {breakApprovalRequired && (
                    <p className="text-xs text-amber-700 mt-1">
                      Hinweis: Dieser Eintrag wird zur Genehmigung durch einen Admin eingereicht und
                      erst nach Freigabe wirksam.
                    </p>
                  )}
                </div>
              )}
            </div>
          )}

          <form id="time-entry-form" onSubmit={handleSubmit} className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-4 p-4 md:p-0 pb-4 md:pb-0 overflow-y-auto max-h-[65vh] md:max-h-none md:overflow-visible">
            <div>
              <label htmlFor="tt-date" className="block text-sm font-medium text-gray-700 mb-1">Datum</label>
              <input
                id="tt-date"
                type="date"
                value={formData.date}
                onChange={(e) => {
                  // zeit-02: das Ende bleibt beim Datumswechsel UNVERÄNDERT — vorher
                  // überschrieb es die gestempelte Zeit (Bearbeiten) bzw. die
                  // Blockvorbelegung, gerechnet aus dem Live-Soll der User-Zeile.
                  setFormData({ ...formData, date: e.target.value });
                  setErrors({});
                }}
                required
                disabled={dateLocked}
                aria-describedby={dateLocked ? 'tt-date-locked-hint' : undefined}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary disabled:bg-gray-100 disabled:text-gray-500 disabled:cursor-not-allowed"
              />
              {dateLocked && (
                // #502-Review: gesperrt ist das Feld nur bei heutigen Einträgen,
                // deren Zeile keinen „Änderungsantrag"-Knopf hat — der Hinweis
                // nennt deshalb den Weg, den es für diesen Eintrag gibt.
                <p id="tt-date-locked-hint" className="text-sm text-gray-500 mt-1">
                  Das Datum bleibt beim Bearbeiten fest. Gehört die Zeit zu einem anderen Tag:
                  Eintrag löschen und oben über „Antrag“ einen Änderungsantrag für diesen Tag stellen.
                </p>
              )}
            </div>
            <div>
              <label htmlFor="start-time" className="block text-sm font-medium text-gray-700 mb-1">Von</label>
              <input
                id="start-time"
                type="time"
                value={formData.start_time}
                onChange={(e) => {
                  setFormData({ ...formData, start_time: e.target.value });
                  setErrors({});
                }}
                required
                aria-invalid={errors.start_time ? 'true' : 'false'}
                aria-describedby={errors.start_time ? 'start-time-error' : undefined}
                className={`w-full px-3 py-2 border rounded-lg focus:ring-2 focus:ring-primary ${
                  errors.start_time ? 'border-red-500' : 'border-gray-300'
                }`}
              />
              {errors.start_time && (
                <p id="start-time-error" className="text-sm text-red-600 mt-1" role="alert">
                  {errors.start_time}
                </p>
              )}
            </div>
            <div>
              <label htmlFor="end-time" className="block text-sm font-medium text-gray-700 mb-1">Bis</label>
              <input
                id="end-time"
                type="time"
                value={formData.end_time}
                onChange={(e) => {
                  setFormData({ ...formData, end_time: e.target.value });
                  setErrors({});
                }}
                // U2: beim laufenden Eintrag darf „Bis" leer bleiben — sonst
                // erzwaenge die Browser-Pflichtprüfung wieder eine erfundene
                // Endzeit.
                required={!editingOpenEntry}
                aria-invalid={errors.end_time ? 'true' : 'false'}
                aria-describedby={
                  errors.end_time ? 'end-time-error' : editingOpenEntry ? 'end-time-open-hint' : undefined
                }
                className={`w-full px-3 py-2 border rounded-lg focus:ring-2 focus:ring-primary ${
                  errors.end_time ? 'border-red-500' : 'border-gray-300'
                }`}
              />
              {editingOpenEntry && !errors.end_time && (
                <p id="end-time-open-hint" className="text-sm text-gray-500 mt-1">
                  Läuft noch – leer lassen, um den Eintrag offen zu halten.
                </p>
              )}
              {errors.end_time && (
                <p id="end-time-error" className="text-sm text-red-600 mt-1" role="alert">
                  {errors.end_time}
                </p>
              )}
            </div>
            <div>
              <label htmlFor="break-minutes" className="block text-sm font-medium text-gray-700 mb-1">Pause (Min.)</label>
              <input
                id="break-minutes"
                type="number"
                inputMode="numeric"
                min="0"
                max="480"
                value={formData.break_minutes}
                onChange={(e) => {
                  setFormData({ ...formData, break_minutes: parseInt(e.target.value) || 0 });
                  setErrors({});
                }}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
              />
            </div>
            <div className="hidden md:block">
              <span aria-hidden="true" className="block text-sm font-medium text-gray-700 mb-1">&nbsp;</span>
              <Button type="submit" variant="primary" size="md" icon={Save} fullWidth disabled={submitting}>
                Speichern
              </Button>
            </div>
            <div className="md:col-span-2 lg:col-span-5">
              <label htmlFor="tt-note" className="block text-sm font-medium text-gray-700 mb-1">Notiz</label>
              <input
                id="tt-note"
                type="text"
                value={formData.note}
                onChange={(e) => setFormData({ ...formData, note: e.target.value })}
                placeholder="Optional"
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
              />
              <p className="text-xs text-gray-400 mt-1">Bitte keine Gesundheitsangaben oder sensiblen Daten eintragen.</p>
            </div>
            {showSundayReason && (
              <div className="md:col-span-2 lg:col-span-5">
                <label htmlFor="sunday-exception-reason" className="block text-sm font-medium text-gray-700 mb-1">
                  Ausnahmegrund <span className="text-gray-400 font-normal">– Sonn-/Feiertagsarbeit</span>
                </label>
                <input
                  id="sunday-exception-reason"
                  type="text"
                  value={formData.sunday_exception_reason}
                  onChange={(e) => setFormData({ ...formData, sunday_exception_reason: e.target.value })}
                  placeholder="z. B. Notdienst, Patientenversorgung"
                  maxLength={2000}
                  className="w-full px-3 py-2 border border-amber-300 rounded-lg focus:ring-2 focus:ring-amber-400 bg-amber-50"
                />
              </div>
            )}
            {showMaxHours && (
              <div className="md:col-span-2 lg:col-span-5">
                <MaxHoursReasonField
                  value={maxHoursReason}
                  onChange={setMaxHoursReason}
                  error={errors.max_hours_reason}
                  focusKey={maxHoursFocus}
                >
                  {maxHoursBecomesRequest && (
                    <p className="font-medium">
                      Mehr als 10 Stunden am Tag muss die Verwaltung genehmigen: Beim Speichern wird daraus ein Antrag.
                      {editingId ? ' Die Änderung' : ' Der Eintrag'} wird erst mit der Genehmigung wirksam.
                    </p>
                  )}
                </MaxHoursReasonField>
              </div>
            )}
          </form>
            {/* Sticky save button for mobile */}
            <div className="md:hidden px-4 py-3 border-t border-gray-100 bg-white">
              <Button
                type="button"
                variant="primary"
                size="md"
                fullWidth
                onClick={() => {
                  const formEl = document.querySelector<HTMLFormElement>('#time-entry-form');
                  formEl?.requestSubmit();
                }}
              >
                Speichern
              </Button>
            </div>
          </div>
          </DialogFocusTrap>
        </>
      )}

      {/* Month Selector */}
      <MonthSelector
        value={currentMonth}
        onChange={setCurrentMonth}
        className="mb-6"
      />

      {/* Entries Table/Cards */}
      <div className="bg-white rounded-xl shadow-xs border border-gray-200 overflow-hidden">
        {/* Desktop Table */}
        <div className="hidden md:block overflow-x-auto">
          <table className="w-full">
            <thead className="bg-gray-50 border-b border-gray-200">
              <tr>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Datum</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Tag</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Von</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Bis</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Pause</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Netto</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Notiz</th>
                <th className="px-6 py-3 text-right text-xs font-medium text-gray-500 uppercase">Aktionen</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-6 py-8 text-center">
                    <LoadingSpinner text="Lade Einträge..." />
                  </td>
                </tr>
              ) : entries.length === 0 ? (
                <tr>
                  <td colSpan={8}>
                    <EmptyState title="Keine Einträge für diesen Monat" />
                  </td>
                </tr>
              ) : (
                entries.map((entry) => {
                  const entryDate = new Date(entry.date + 'T00:00:00');
                  const weekday = weekdayNames[entryDate.getDay()];
                  return (
                    <tr key={entry.id} className={`hover:bg-gray-50 ${!entry.end_time && new Date(entry.date + 'T00:00:00') < new Date(new Date().toDateString()) ? 'bg-red-50 border-l-4 border-l-danger' : !directlyEditable(entry) ? 'bg-gray-50/50' : ''} ${entry.is_sunday_or_holiday ? 'bg-orange-50/40' : ''}`}>
                      <td className="px-6 py-4 text-sm text-gray-900">
                        <div className="flex flex-col gap-1">
                          <span>{format(entryDate, 'dd.MM.yyyy')}</span>
                          <div className="flex gap-1 flex-wrap">
                            {entry.is_sunday_or_holiday && (
                              <span className="inline-flex items-center px-1.5 py-0.5 rounded-sm text-xs font-medium bg-orange-100 text-orange-800" title="Sonn- oder Feiertagsarbeit">
                                So/FT
                              </span>
                            )}
                            {entry.is_night_work && (
                              <span className="inline-flex items-center px-1.5 py-0.5 rounded-sm text-xs font-medium bg-indigo-100 text-indigo-800" title="Nachtarbeit (23–6 Uhr)">
                                Nacht
                              </span>
                            )}
                          </div>
                        </div>
                      </td>
                      <td className="px-6 py-4 text-sm text-gray-500">{weekday}</td>
                      <td className="px-6 py-4 text-sm text-gray-900">
                        {entry.start_time.substring(0, 5)}
                        {renderStampNote(entry)}
                      </td>
                      <td className="px-6 py-4 text-sm text-gray-900">
                        {entry.end_time ? (
                          entry.end_time.substring(0, 5)
                        ) : (
                          <span className={`font-medium ${new Date(entry.date + 'T00:00:00') < new Date(new Date().toDateString()) ? 'text-danger' : 'text-green-700'}`}>offen</span>
                        )}
                      </td>
                      <td className="px-6 py-4 text-sm text-gray-500">{entry.break_minutes} min</td>
                      <td className="px-6 py-4 text-sm font-medium text-gray-900">
                        {formatHoursHM(entry.net_hours)} h
                      </td>
                      <td className="px-6 py-4 text-sm text-gray-500">{entry.note || '-'}</td>
                      <td className="px-6 py-4 text-right text-sm space-x-1">
                        {directlyEditable(entry) ? (
                          <>
                            <button
                              onClick={() => handleEdit(entry)}
                              className="text-primary hover:text-primary-dark inline-flex items-center justify-center min-w-6 min-h-6 align-middle"
                              aria-label={`Eintrag vom ${format(entryDate, 'dd.MM.yyyy')} bearbeiten`}
                            >
                              <Edit2 size={16} />
                            </button>
                            <button
                              onClick={() => handleDelete(entry.id)}
                              className="text-red-600 hover:text-red-800 inline-flex items-center justify-center min-w-6 min-h-6 align-middle"
                              aria-label={`Eintrag vom ${format(entryDate, 'dd.MM.yyyy')} löschen`}
                            >
                              <Trash2 size={16} />
                            </button>
                          </>
                        ) : (
                          <>
                            {lockedAsCredited(entry) ? (
                              <span title={CREDITED_TODAY_HINT}>
                                <Lock size={14} className="inline text-gray-400 mr-1" aria-hidden="true" />
                                <span className="sr-only">{CREDITED_TODAY_HINT}</span>
                              </span>
                            ) : (
                              <span title="Gesperrt"><Lock size={14} className="inline text-gray-400 mr-1" /></span>
                            )}
                            <button
                              onClick={() => openChangeRequest(entry, 'update')}
                              className="text-amber-700 hover:text-amber-800 inline-flex items-center justify-center min-w-6 min-h-6 align-middle"
                              aria-label={`Änderungsantrag für ${format(entryDate, 'dd.MM.yyyy')}`}
                              title="Änderungsantrag stellen"
                            >
                              <FileEdit size={16} />
                            </button>
                            <button
                              onClick={() => openChangeRequest(entry, 'delete')}
                              className="text-red-600 hover:text-red-800 inline-flex items-center justify-center min-w-6 min-h-6 align-middle"
                              aria-label={`Löschantrag für ${format(entryDate, 'dd.MM.yyyy')}`}
                              title="Löschantrag stellen"
                            >
                              <Trash2 size={16} />
                            </button>
                          </>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
              {entries.length > 0 && (
                <tr className="bg-gray-50 font-semibold">
                  <td colSpan={5} className="px-6 py-4 text-sm text-gray-900">Summe</td>
                  <td className="px-6 py-4 text-sm text-gray-900">{formatHoursHM(totalNet)} h</td>
                  <td colSpan={2}></td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {/* Mobile Cards */}
        <div className="md:hidden">
          {loading ? (
            <div className="space-y-3">
              {[1, 2, 3].map(i => <div key={i} className="skeleton h-32 rounded-2xl" />)}
            </div>
          ) : entries.length === 0 ? (
            <EmptyState title="Keine Einträge für diesen Monat" />
          ) : (
            <>
              <WeekDots
                entries={entries}
                weekOffset={weekOffset}
                onWeekChange={(dir) => setWeekOffset(prev => prev + dir)}
                onDotClick={(date) => {
                  document.getElementById(`entry-${date}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
                }}
              />
              <div className="space-y-3">
                {entries.map((entry, i) => {
                  const entryDate = new Date(entry.date + 'T00:00:00');
                  return (
                    <div
                      key={entry.id}
                      id={`entry-${entry.date}`}
                      className={`rounded-2xl shadow-soft p-4 ${!entry.end_time && new Date(entry.date + 'T00:00:00') < new Date(new Date().toDateString()) ? 'bg-red-50 border-l-4 border-l-danger' : 'bg-surface'}`}
                      style={{ animation: `fadeSlideIn 200ms ease-out ${i * 50}ms both` }}
                    >
                      <div className="flex justify-between items-start">
                        <div className="font-semibold text-text-primary">
                          {format(entryDate, 'EEEE, d. MMMM', { locale: de })}
                          {!directlyEditable(entry) && <Lock size={12} className="inline ml-1 text-text-secondary" />}
                        </div>
                        <span className="text-lg font-bold tabular-nums text-primary">{formatHoursHM(entry.net_hours)}h</span>
                      </div>
                      <TimeBar startTime={entry.start_time} endTime={entry.end_time} />
                      {renderStampNote(entry, 'text-xs text-gray-500 mb-2 space-y-0.5')}
                      <div className="grid grid-cols-2 gap-2 text-sm mb-3">
                        <div className="flex justify-between">
                          <span className="text-text-secondary">Arbeitszeit</span>
                          <span className="font-medium tabular-nums">{formatHoursHM(entry.net_hours)}h</span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-text-secondary">Pause</span>
                          <span className="font-medium tabular-nums">{entry.break_minutes} min</span>
                        </div>
                      </div>
                      {entry.note && <p className="text-sm text-text-secondary mb-3">{entry.note}</p>}
                      {directlyEditable(entry) ? (
                        <div className="flex gap-2">
                          <button
                            onClick={() => handleEdit(entry)}
                            className="flex-1 flex items-center justify-center gap-1 py-2 rounded-xl text-sm text-text-secondary hover:bg-muted transition"
                          >
                            <Edit2 size={14} /> Bearbeiten
                          </button>
                          <button
                            onClick={() => handleDelete(entry.id)}
                            className="flex-1 flex items-center justify-center gap-1 py-2 rounded-xl text-sm text-danger hover:bg-red-50 transition"
                          >
                            <Trash2 size={14} /> Löschen
                          </button>
                        </div>
                      ) : (
                        <>
                        {lockedAsCredited(entry) && (
                          <p className="text-xs text-text-secondary mb-2">{CREDITED_TODAY_HINT}</p>
                        )}
                        <div className="flex gap-2">
                          <button
                            onClick={() => openChangeRequest(entry, 'update')}
                            className="flex-1 flex items-center justify-center gap-1 py-2 rounded-xl text-sm text-amber-700 hover:bg-amber-50 transition"
                          >
                            <FileEdit size={14} /> Ändern
                          </button>
                          <button
                            onClick={() => openChangeRequest(entry, 'delete')}
                            className="flex-1 flex items-center justify-center gap-1 py-2 rounded-xl text-sm text-danger hover:bg-red-50 transition"
                          >
                            <Trash2 size={14} /> Löschen
                          </button>
                        </div>
                        </>
                      )}
                    </div>
                  );
                })}
              </div>
              {entries.length > 0 && (
                <div className="p-4 bg-muted rounded-2xl mt-3">
                  <div className="flex justify-between items-center">
                    <span className="font-semibold text-text-primary">Summe</span>
                    <span className="text-lg font-bold tabular-nums text-primary">{formatHoursHM(totalNet)} h</span>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
      </>}
    </div>
  );
}
