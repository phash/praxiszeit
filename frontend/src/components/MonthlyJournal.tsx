import React, { useState, useEffect, useMemo } from 'react';
import { format, parseISO, isBefore, isAfter, startOfDay } from 'date-fns';
import { de } from 'date-fns/locale';
import { Pencil, Plus, Trash2, Check, X } from 'lucide-react';
import apiClient from '../api/client';
import { getErrorMessage } from '../utils/errorMessage';
import { formatHoursHM, formatHoursHMText, formatIsoDateDe, parseHours } from '../utils/formatters';
import { isWaivableBreakMessage, breakWaiverReasonError } from '../utils/breakWaiverRetry';
import {
  creditedMinutes, isMaxHoursReasonError, MAX_DAILY_MINUTES, MAX_HOURS_REASON_SHORT_LABEL,
  maxHoursReasonError, optionalMaxHoursReasonError,
} from '../utils/maxHoursReason';
import { useMaxHoursReason } from '../hooks/useMaxHoursReason';
import MaxHoursReasonField from './MaxHoursReasonField';
import { useSystemStore } from '../stores/systemStore';
import { useUIStore } from '../stores/uiStore';
import { showArbzgWarnings, showResponseWarning, collectAbsenceWarnings } from '../utils/arbzgWarnings';
import { useToast } from '../contexts/ToastContext';
import { useConfirm } from '../hooks/useConfirm';
import ConfirmDialog from './ConfirmDialog';
import MonthSelector from './MonthSelector';
import MyMonthExportButtons from './MyMonthExportButtons';
import LoadingSpinner from './LoadingSpinner';
import { RawStampNote } from './RawStampNote';
import CreditOverrideButton from './CreditOverrideButton';
import HandbookHint from './HandbookHint';
import { bulkConfirmText, canRecognizeNow, entryNotCreditedMinutes } from '../utils/creditOverride';
import ChangeRequestForm from './ChangeRequestForm';
import AbsenceDeleteRequestDialog from './AbsenceDeleteRequestDialog';
import type { AbsenceToDelete } from './AbsenceDeleteRequestDialog';
import RequestImpactDialog from './RequestImpactDialog';
import { previewChangeRequest } from '../api/requestPreview';
import { useRequestImpact } from '../hooks/useRequestImpact';
import { editableEnd, stampNoteProps } from '../utils/workBlocks';
import { mayBookAbsenceDirectly, mayDeleteAbsenceByDate, todayBerlin } from '../utils/absenceRules';
import { myReasons } from '../api/absenceReasons';
import type { AbsenceReason } from '../api/absenceReasons';

// ---- Types ----------------------------------------------------------------

interface TimeEntryItem {
  id: string;
  start_time: string | null;
  end_time: string | null;
  break_minutes: number;
  net_hours: number;
  raw_start_time?: string | null;
  raw_end_time?: string | null;
  sunday_exception_reason?: string | null; // #485 §10 ArbZG
  max_hours_exception_reason?: string | null; // §3 ArbZG, mehr als 10 h
  // Spec 2026-10-08 (13.2): nicht angerechnete Zeit, Anerkennung, Auto-Close.
  uncredited_minutes?: number;
  not_credited_minutes?: number;
  credit_override?: boolean;
  auto_closed?: boolean;
}

interface AbsenceItem {
  id: string;
  type: string;
  hours: number;
  start_time: string | null;
  end_time: string | null;
  /** P1.1: Betriebsferien-Tag — Mitarbeitende beantragen keine Löschung. */
  closure_day?: boolean;
  /** FE-1 (1.24.0): `type` ist bei eigenem Grund dessen NAME. Grundtyp und
   *  Grund-ID fürs Bearbeiten; `null`, wenn der Server maskiert (Art. 9). */
  base_type?: string | null;
  reason_id?: string | null;
}

interface JournalDay {
  date: string;
  weekday: string;
  type: 'work' | 'vacation' | 'sick' | 'overtime' | 'training' | 'other' | 'paid_leave' | 'absent' | 'holiday' | 'weekend' | 'empty' | 'mixed';
  is_holiday: boolean;
  holiday_name: string | null;
  time_entries: TimeEntryItem[];
  absences: AbsenceItem[];
  actual_hours: number;
  target_hours: number;
  balance: number;
}

interface JournalData {
  user: { id: string; first_name: string; last_name: string };
  year: number;
  month: number;
  days: JournalDay[];
  // Spec 2026-10-08 (13.2): Σ not_credited_minutes des Monats (Lücke UND Hülle,
  // P19). Optional, weil ältere Antworten das Feld nicht führen.
  monthly_summary: { actual_hours: number; target_hours: number; balance: number; not_credited_minutes_total?: number; paid_out_hours?: number };
  yearly_overtime: number;
  // #463: Im festen Monats-Soll (#377 Baustein 2b) gibt es kein Tages-Soll.
  // `target_hours` der Tageszeilen trägt dort die GEPLANTE Anwesenheit, und ein
  // Tages-Saldo hat keine definierte Bedeutung. Optional, weil ältere Antworten
  // das Feld nicht führen — fehlt es, gilt das bisherige Verhalten.
  use_fixed_monthly_target?: boolean;
}

// #382: the journal fetch can, in an auth/proxy edge, resolve HTTP 200 with a
// body that is NOT a journal (e.g. an HTML login page served after a
// token_version-invalidated 401 → silent-refresh → retry churn). Feeding that
// straight into `setData` used to reach `data.days.map(...)` and throw during
// render → caught by ErrorBoundary → full-screen "Etwas ist schiefgelaufen".
// Validate the shape at the fetch boundary so a malformed body degrades to the
// normal inline error instead of white-screening the whole app.
export function isJournalData(x: unknown): x is JournalData {
  if (!x || typeof x !== 'object') return false;
  const d = x as Partial<JournalData>;
  return (
    Array.isArray(d.days) &&
    !!d.monthly_summary &&
    typeof d.monthly_summary === 'object' &&
    typeof d.yearly_overtime === 'number'
  );
}

// date-fns format() throws RangeError on an Invalid Date. And in date-fns v3
// parseISO() itself THROWS on a non-string (it calls dateString.split(...)
// unconditionally) — so guard the input type BEFORE parseISO, then the isNaN
// check catches malformed strings ('', 'not-a-date'). One bad day.date must not
// crash the table.
function safeParseISO(dateStr: unknown): Date | null {
  if (typeof dateStr !== 'string') return null;
  const d = parseISO(dateStr);
  return isNaN(d.getTime()) ? null : d;
}

interface EditState {
  startTime: string;    // "HH:mm"
  endTime: string;      // "HH:mm"
  breakMinutes: string; // string for <input> binding
  entryType: 'work' | 'sick' | 'training' | 'overtime' | 'other';
  absenceHours: string;
  reasonId?: string | null; // #312: selected custom absence reason
  sundayReason: string; // #485: §10-ArbZG-Ausnahmegrund (nur Sonn-/Feiertag)
  maxHoursReason: string; // §3 ArbZG: Begründung für mehr als 10 Stunden am Tag
}

// ---- Helper functions -----------------------------------------------------

/** Werte, die `POST /absences` als `type` annimmt (backend AbsenceType). */
const BOOKABLE_ABSENCE_TYPES = new Set(['vacation', 'sick', 'overtime', 'training', 'other', 'paid_leave']);

/**
 * FE-1 (1.24.0): Bearbeiten = DELETE + POST. Ein Wert, den der POST ablehnen
 * würde, muss VOR dem DELETE auffallen — sonst ist die Abwesenheit weg
 * (CLAUDE.md „Guard VOR dem DELETE“). Liefert die Fehlermeldung oder `null`.
 */
export function adminAbsenceSaveError(
  entryType: string,
  reasonId: string | null | undefined,
  activeReasonIds: string[],
): string | null {
  if (!BOOKABLE_ABSENCE_TYPES.has(entryType)) {
    return 'Diese Abwesenheit lässt sich hier nicht bearbeiten. Bitte unter „Abwesenheiten“ ändern.';
  }
  if (reasonId && !activeReasonIds.includes(reasonId)) {
    return 'Der Abwesenheitsgrund ist nicht mehr aktiv. Bitte einen anderen Grund wählen.';
  }
  return null;
}

const TYPE_LABELS: Record<string, string> = {
  work: 'Arbeitszeit',
  vacation: 'Urlaub',
  sick: 'Krank',
  overtime: 'Überstundenausgleich',
  training: 'Fortbildung',
  other: 'Sonstiges',
  paid_leave: 'Bezahlte Freistellung',
  absent: 'Abwesend',
  holiday: 'Feiertag',
  weekend: '',
  empty: '–',
  mixed: 'Arbeitszeit',
};

// #485: An Sonn- und Feiertagen verlangt §10 ArbZG einen Ausnahmegrund. Samstag
// ist ein Werktag — dort wird nicht gefragt. Ein Feiertag auf einem Samstag
// kommt vom Server als type 'weekend', traegt aber is_holiday.
function needsSundayReason(day: { date: string; is_holiday: boolean }): boolean {
  return safeParseISO(day.date)?.getDay() === 0 || day.is_holiday === true;
}

const SUNDAY_REASON_LABEL = 'Ausnahmegrund (§10 ArbZG)';

const NON_WORK_DAY_ABSENCE_MSG =
  'An Wochenend- und Feiertagen lässt sich hier nur Arbeitszeit eintragen. '
  + 'Eine Abwesenheit an diesem Tag kann nur gelöscht werden.';

const TYPE_COLORS: Record<string, string> = {
  work: 'text-gray-900',
  vacation: 'text-blue-600',
  sick: 'text-orange-700',
  overtime: 'text-purple-600',
  training: 'text-green-700',
  other: 'text-gray-600',
  paid_leave: 'text-teal-700',
  absent: 'text-gray-500',
  holiday: 'text-red-600',
  weekend: 'text-gray-400',
  empty: 'text-gray-400',
  mixed: 'text-gray-900',
};

// Thin wrappers over the shared formatter (utils/formatters.ts) — the previous
// local implementations reintroduced the "7h 60min" rollover bug and lacked the
// non-finite guard (rendered "NaNh NaNmin"). formatHours = signed (balance);
// formatHoursSimple = unsigned (actual/target). Both show '–' for 0.
function formatHours(h: number): string {
  return formatHoursHMText(h, { signed: true, dashForZero: true });
}

function formatHoursSimple(h: number): string {
  return formatHoursHMText(h, { dashForZero: true });
}

function isPastDay(dateStr: unknown): boolean {
  if (typeof dateStr !== 'string') return false; // #382: parseISO v3 throws on non-string
  const d = parseISO(dateStr);
  if (isNaN(d.getTime())) return false; // #382: malformed date → not "past"
  return isBefore(startOfDay(d), startOfDay(new Date()));
}

// #375: a future day is NOT editable in the journal (planned future absences go
// through the vacation/absence request flow). Admins may edit past AND today
// (an employee calling in sick today must be bookable immediately); the employee
// self-view stays past-only (they use clock-in/out for the current day).
function isFutureDay(dateStr: unknown): boolean {
  if (typeof dateStr !== 'string') return false; // #382: parseISO v3 throws on non-string
  const d = parseISO(dateStr);
  if (isNaN(d.getTime())) return false; // #382: malformed date → treat as not future
  return isAfter(startOfDay(d), startOfDay(new Date()));
}

// ---- Main component -------------------------------------------------------

interface MonthlyJournalProps {
  userId: string;
  isAdminView: boolean;
  /** Eigenes Journal eines Administrators: Speichern, Löschen, Hinzufügen und
   *  Anerkennen wirken direkt statt per Antrag. Alles andere bleibt die eigene
   *  Ansicht (Daten aus /journal/me, eigener Monatsexport). */
  canEditDirectly?: boolean;
  /** § 18 ArbZG: keine Begründung für mehr als 10 Stunden am Tag. */
  exemptFromArbzg?: boolean;
  // Task 7: Inhalt links neben der Monatsnavigation in der festen Leiste
  // (Admin-Journal: Zurück-Knopf und Name der Person).
  headerSlot?: React.ReactNode;
}

export default function MonthlyJournal({ userId, isAdminView, canEditDirectly = false, exemptFromArbzg = false, headerSlot }: MonthlyJournalProps) {
  const editsDirectly = isAdminView || canEditDirectly;
  const now = new Date();
  const [selectedMonth, setSelectedMonth] = useState(format(now, 'yyyy-MM'));
  const [data, setData] = useState<JournalData | null>(null);
  // Branch-Review: für welchen Monat welcher Person `data` geladen wurde. Beim
  // Monats-/Personenwechsel hält `data` bis zur Antwort (oder bei einem Fehler
  // dauerhaft) noch den alten Monat — Tabelle und Sammel-Anerkennen dürfen ihn
  // dann nicht mehr zeigen bzw. anbieten (Anerkennen ist nicht rücknehmbar).
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const requestKey = `${userId}|${selectedMonth}`;
  // #463: `=== true` statt truthy — fehlt das Feld (ältere Antwort), gilt das
  // bisherige Verhalten, nicht der Fix-Modus.
  const fixedMode = data?.use_fixed_monthly_target === true;
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  // #538 (A1-02): Überschneidungs-Sperre des Servers bleibt am Journal stehen
  // (nicht nur als Toast), bis zur nächsten Bearbeitung.
  const [saveError, setSaveError] = useState<string | null>(null);
  const toast = useToast();
  const { confirmState, confirm, handleConfirm, handleCancel } = useConfirm();
  const [editingDate, setEditingDate] = useState<string | null>(null);
  const [editingEntryId, setEditingEntryId] = useState<string | null>(null);
  const [addingDate, setAddingDate] = useState<string | null>(null); // separate state for adding new entry
  const [editState, setEditState] = useState<EditState>({ startTime: '', endTime: '', breakMinutes: '0', entryType: 'work', absenceHours: '8', reasonId: null, sundayReason: '', maxHoursReason: '' });
  const [reasons, setReasons] = useState<AbsenceReason[]>([]); // #312
  useEffect(() => { myReasons().then(setReasons).catch(() => { /* picker omits custom reasons */ }); }, []);
  const [saving, setSaving] = useState(false);
  const [submittingDate, setSubmittingDate] = useState<string | null>(null);
  const [submitReason, setSubmitReason] = useState('');
  // antrag-07: §4-Ausnahme im Antrag — das Feld erscheint, sobald der Server einen
  // §4-Pausenfehler meldet (wie im ChangeRequestForm); `breakWaiverMsg` = die Meldung.
  const [breakWaiverMsg, setBreakWaiverMsg] = useState<string | null>(null);
  const [breakWaiverReason, setBreakWaiverReason] = useState('');
  const breakExceptionAllowed = useSystemStore((st) => st.isBreakExceptionAllowed());
  // Mehr als 10 Stunden am Tag: im Antrag erscheint das Feld, sobald der Server die
  // Begründung verlangt; beim direkten Speichern fragt ein Dialog danach.
  // Gilt nur für die gemeldeten Zeiten: eine Änderung daran nimmt das Feld zurück.
  const [maxHoursFor, setMaxHoursFor] = useState<string | null>(null);
  const timesKey = [editState.startTime, editState.endTime, editState.breakMinutes].join('|');
  const maxHoursDemanded = maxHoursFor === timesKey;
  const [maxHoursError, setMaxHoursError] = useState<string | null>(null);
  const [maxHoursFocus, setMaxHoursFocus] = useState(0);
  const { submitWithReasons, maxHoursDialog } = useMaxHoursReason();
  // #628: „Weiter“ zeigt die Auswirkung, erst „Antrag absenden“ schickt den Antrag.
  const impact = useRequestImpact();
  const [impactRecap, setImpactRecap] = useState('');
  const [reloadKey, setReloadKey] = useState(0);
  const notifyStampChange = useUIStore((s) => s.notifyStampChange);
  /** Nach einer direkten Änderung neu laden; am eigenen Journal auch den Reiter
   *  „Einträge“ und die Stempelanzeige, die sonst den alten Stand zeigen. */
  function reloadAfterChange() {
    setReloadKey((k) => k + 1);
    if (!isAdminView) notifyStampChange();
  }
  // Spec P21: „Anrechnung beantragen" aus der Mitarbeiter-Ansicht.
  // antrag-06: Lösch-Antrag für einen Zeiteintrag — über das Antragsformular mit
  // Pflicht-Begründung (keine erfundene Begründung).
  const [deleteRequest, setDeleteRequest] = useState<{ day: JournalDay; entry: TimeEntryItem } | null>(null);
  const [creditRequest, setCreditRequest] = useState<{ day: JournalDay; entry: TimeEntryItem } | null>(null);
  // P1.1: Lösch-Antrag für eine eigene Abwesenheit eines vergangenen Tages.
  const [absenceDeleteRequest, setAbsenceDeleteRequest] = useState<AbsenceToDelete | null>(null);
  // Plan 2026-11-21 Task 10: Sammel-Anerkennen (nur Admin-Ansicht). Die Auswahl
  // gilt für den angezeigten Monat der angezeigten Person.
  const [selectedIds, setSelectedIds] = useState<Set<string>>(() => new Set());
  const [bulkBusy, setBulkBusy] = useState(false);
  useEffect(() => { setSelectedIds(new Set()); }, [selectedMonth, userId]);
  useEffect(() => {
    const controller = new AbortController();
    const [year, month] = selectedMonth.split('-').map(Number);
    const key = `${userId}|${selectedMonth}`;
    const url = isAdminView
      // Fix #6: admins legitimately review absences (incl. SICK) in the journal;
      // request the health data explicitly so the backend serves it AND logs the
      // Art. 9 access in the audit trail (otherwise SICK days are masked).
      ? `/admin/users/${userId}/journal?year=${year}&month=${month}&include_health_data=true`
      : `/journal/me?year=${year}&month=${month}`;

    setLoading(true);
    setError(null);

    apiClient
      .get(url, { signal: controller.signal })
      .then((res) => {
        if (!isJournalData(res.data)) {
          // #382: non-journal 200 body → show the inline error, never crash.
          setData(null);
          setLoadedKey(null);
          setError('Journal konnte nicht geladen werden.');
          return;
        }
        // Belt-and-suspenders: a valid `days` array whose per-day entry/absence
        // lists are null (serialization anomaly) would trip the many `.map` /
        // `.length` sites below. Normalize to empty arrays once, here.
        setData({
          ...res.data,
          days: res.data.days.map((d) => ({
            ...d,
            // Coerce to arrays AND drop null/non-object elements so the many
            // downstream e.start_time / a.type derefs can't throw on a bad element.
            time_entries: (Array.isArray(d.time_entries) ? d.time_entries : []).filter(
              (e): e is TimeEntryItem => !!e && typeof e === 'object',
            ),
            absences: (Array.isArray(d.absences) ? d.absences : []).filter(
              (a): a is AbsenceItem => !!a && typeof a === 'object',
            ),
          })),
        });
        setLoadedKey(key);
      })
      .catch((err) => {
        if (err?.code === 'ERR_CANCELED') return;
        setError(getErrorMessage(err, 'Journal konnte nicht geladen werden.'));
      })
      .finally(() => setLoading(false));

    return () => controller.abort();
  }, [selectedMonth, userId, isAdminView, reloadKey]);

  // Branch-Review: nur ein fertig geladener, fehlerfreier Stand des GEWÄHLTEN
  // Monats der GEWÄHLTEN Person zählt (der Vergleich deckt auch den ersten
  // Render nach dem Wechsel ab, bevor der Effekt `loading` setzt).
  const journalFresh = !!data && !loading && !error && loadedKey === requestKey;
  // Anerkennbare Einträge des Monats in Journal-Reihenfolge; die Auswahl zählt
  // nur, was nach dem letzten Laden noch anerkennbar ist.
  const recognizableEntries = useMemo(
    () => (editsDirectly && data && journalFresh
      ? data.days.flatMap((d) => d.time_entries.filter(canRecognizeNow))
      : []),
    [data, editsDirectly, journalFresh],
  );
  const selectedEntries = recognizableEntries.filter((e) => selectedIds.has(e.id));

  function toggleSelected(id: string) {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  }

  async function runBulkRecognize(ids: string[]) {
    if (bulkBusy) return;
    setBulkBusy(true);
    try {
      const res = await apiClient.post(`/admin/users/${userId}/time-entries/credit-override`, { entry_ids: ids });
      const recognized: number = res.data?.recognized ?? ids.length;
      const already: number = res.data?.already ?? 0;
      // Hat ein paralleler Aufruf schon alles anerkannt, kein „0 Einträge anerkannt“.
      if (recognized === 0 && already > 0) {
        toast.success('Bereits anerkannt');
      } else {
        toast.success(recognized === 1 ? '1 Eintrag anerkannt' : `${recognized} Einträge anerkannt`);
      }
      // P4: §3/§4/48 h und Anwesenheit kommen nur als weiche Warnung zurück.
      showArbzgWarnings(toast, res.data?.warnings);
      setSelectedIds(new Set());
    } catch (err) {
      // Alles oder nichts: der Server nennt den Tag, an dem es scheiterte.
      toast.error(getErrorMessage(err, 'Anerkennen fehlgeschlagen'));
    } finally {
      setBulkBusy(false);
      reloadAfterChange();
    }
  }

  function startBulkRecognize() {
    const ids = selectedEntries.map((e) => e.id);
    if (ids.length === 0) return;
    const extra = selectedEntries.reduce((sum, e) => sum + entryNotCreditedMinutes(e), 0);
    confirm({
      title: 'Ausgewählte Einträge anerkennen',
      message: bulkConfirmText(ids.length, extra),
      confirmLabel: 'Einträge anerkennen',
      variant: 'warning',
      onConfirm: () => runBulkRecognize(ids),
    });
  }

  const isNonWorkDay = (day: JournalDay) =>
    day.type === 'weekend' || day.type === 'holiday';

  function startEdit(day: JournalDay, entryToEdit?: TimeEntryItem) {
    const entry = entryToEdit ?? day.time_entries[0] ?? null;
    const absence = day.absences[0] ?? null;
    const hasTimeEntry = !!entry;
    const hasAbsence = !hasTimeEntry && !!absence;
    setEditingDate(day.date);
    setEditingEntryId(entry?.id ?? null);
    setEditState({
      startTime: entry?.start_time ?? '',
      endTime: (entry ? editableEnd(entry) : null) ?? '',
      breakMinutes: String(entry?.break_minutes ?? 0),
      // FE-1: `type` trägt bei eigenem Grund dessen Namen — Grundtyp nehmen.
      entryType: hasAbsence ? ((absence.base_type ?? absence.type) as EditState['entryType']) : 'work',
      // Antrag der Mitarbeitenden: Tagessoll statt fester 8 h, auch wenn es 0 ist.
      // Der Wert steht im Antrag; beim Überstundenausgleich mit gleichmäßigem
      // Vertrag bucht die Genehmigung genau ihn, sonst das Tagessoll.
      absenceHours: hasAbsence
        ? String(absence.hours)
        : editsDirectly ? '8' : String(day.target_hours),
      reasonId: hasAbsence ? absence.reason_id ?? null : null, // #312
      sundayReason: entry?.sunday_exception_reason ?? '', // #485
      maxHoursReason: entry?.max_hours_exception_reason ?? '',
    });
    setMaxHoursError(null);
  }

  function startAdd(day: JournalDay) {
    setAddingDate(day.date);
    setEditingDate(null);
    setEditState({
      startTime: '',
      endTime: '',
      breakMinutes: '0',
      entryType: 'work',
      absenceHours: '8',
      reasonId: null, // #312
      sundayReason: '', // #485
      maxHoursReason: '',
    });
    setMaxHoursError(null);
  }

  function noteSaveError(err: unknown) {
    const msg = getErrorMessage(err, 'Fehler beim Speichern');
    const status = (err as { response?: { status?: number } })?.response?.status;
    setSaveError(status === 409 && msg.startsWith('Überschneidung') ? msg : null);
    toast.error(msg);
  }

  function cancelEdit() {
    setEditingDate(null);
    setEditingEntryId(null);
    setAddingDate(null);
    setSubmittingDate(null);
    setBreakWaiverMsg(null);
    setBreakWaiverReason('');
    setMaxHoursFor(null);
    setMaxHoursError(null);
  }

  function failMaxHours(message: string) {
    setMaxHoursError(message);
    setMaxHoursFocus((k) => k + 1);
  }

  /** Direkte Bearbeitung an einem Tag, der schon über 10 h liegt (z. B. gestempelt):
   *  die Begründung lässt sich gleich nachtragen. Bringt erst die Eingabe den Tag
   *  darüber, verlangt sie der Server und der Dialog fragt danach. */
  function offersMaxHoursReason(day: JournalDay): boolean {
    return editsDirectly && !exemptFromArbzg && editState.entryType === 'work'
      && creditedMinutes(day.time_entries) > MAX_DAILY_MINUTES;
  }

  function maxHoursPayload(day: JournalDay | undefined) {
    const reason = editState.maxHoursReason.trim();
    return day && offersMaxHoursReason(day) && reason ? { max_hours_exception_reason: reason } : {};
  }

  /** Zu kurze Begründung: Fehler am Feld, bevor etwas gespeichert wird. */
  function maxHoursReasonInvalid(day: JournalDay | undefined): boolean {
    if (!day || !offersMaxHoursReason(day)) return false;
    const invalid = optionalMaxHoursReasonError(editState.maxHoursReason);
    if (invalid) failMaxHours(invalid);
    return !!invalid;
  }

  /** Zeiteintrag direkt schreiben. Am eigenen Journal über die eigene Route: dort
   *  gilt „Genehmigung erforderlich“ für Pausenausnahmen auch für die Verwaltung. */
  function writeEntry(entryId: string | null, payload: Record<string, unknown>) {
    return submitWithReasons(async (extra) => {
      const body = { ...payload, ...extra };
      if (entryId) return apiClient.put(`${isAdminView ? '/admin' : ''}/time-entries/${entryId}`, body);
      return apiClient.post(isAdminView ? `/admin/users/${userId}/time-entries` : '/time-entries', body);
    });
  }

  /** 202: Der Server hat einen Antrag angelegt und nichts gespeichert. */
  function handledAsRequest(res: { status?: number; data?: { detail?: string; warnings?: string[] } }): boolean {
    if (res.status !== 202) return false;
    showArbzgWarnings(toast, res.data?.warnings);
    toast.info(res.data?.detail ?? 'Der Antrag ist zur Genehmigung eingereicht.');
    setSaveError(null);
    cancelEdit();
    setReloadKey((k) => k + 1);
    return true;
  }

  async function handleAdminAdd(dateStr: string, day?: JournalDay) {
    if (day && isNonWorkDay(day) && editState.entryType !== 'work') {
      toast.error(NON_WORK_DAY_ABSENCE_MSG);
      return;
    }
    if (maxHoursReasonInvalid(day)) return;
    setSaving(true);
    try {
      if (editState.entryType === 'work') {
        if (!editState.startTime || !editState.endTime) {
          toast.error('Von und Bis sind Pflichtfelder');
          setSaving(false);
          return;
        }
        // Release-Review 1.19.1: Antwort auswerten wie im Bearbeiten-Pfad
        // (handleAdminSave). Vorher meldete dieselbe Kappung auf demselben
        // Bildschirm je nach Aktion mal etwas und mal nichts: ein NEUER Eintrag
        // wurde stumm gekappt, erst die spätere Korrektur sagte es.
        // R2-C-02: §4-Pausen-Ausnahme wie beim Bearbeiten (#200) — Begründung
        // erfragen und einmal erneut senden; abgeschaltet → nur der Hinweis.
        const payload = {
          date: dateStr,
          start_time: editState.startTime,
          end_time: editState.endTime,
          break_minutes: Math.min(parseInt(editState.breakMinutes, 10) || 0, 480),
          ...(day && needsSundayReason(day) ? { sunday_exception_reason: editState.sundayReason.trim() } : {}),
          ...maxHoursPayload(day),
        };
        const res = await writeEntry(null, payload);
        if (handledAsRequest(res)) return;
        showArbzgWarnings(toast, res.data?.warnings);
      } else {
        const hasExistingEntries = day && day.time_entries.length > 0;
        const res = await apiClient.post('/absences', {
          user_id: userId,
          date: dateStr,
          type: editState.entryType,
          hours: parseHours(editState.absenceHours),
          reason_id: editState.reasonId ?? null, // #312
          keep_time_entries: hasExistingEntries,
        });
        // #376: weiche Kind-krank-Limit-Warnung (§45 SGB V), non-blocking
        showArbzgWarnings(toast, collectAbsenceWarnings(res.data));
      }
      toast.success('Eintrag hinzugefügt');
      setSaveError(null);
      cancelEdit();
      reloadAfterChange();
    } catch (err) {
      noteSaveError(err);
    } finally {
      setSaving(false);
    }
  }

  /**
   * U1 (Audit 2026-07-31): ein Typwechsel lief als ZWEI getrennt committende
   * Aufrufe — erst DELETE, dann POST. Scheiterte der zweite Schritt (400
   * Beschäftigungsfenster, 400 freier Sondertag, 409 Misch-Tag) oder brach die
   * Pflichtfeld-Prüfung NACH dem DELETE ab, war der Datensatz weg; der
   * `catch`-Zweig zeigte nur eine Meldung und liess den gelöschten Eintrag
   * weiter auf dem Bildschirm stehen. Drei Änderungen:
   *
   * 1. Die Pflichtfeld-Prüfung läuft VOR jedem schreibenden Aufruf (und vor
   *    `setSaving`) — sie kann keinen Löschvorgang mehr hinterlassen. Der
   *    Bearbeitungsmodus bleibt hier bewusst offen: es wurde nichts verändert,
   *    und der/die Bearbeitende soll das fehlende Feld nachtragen können, ohne
   *    die Eingaben zu verlieren.
   * 2. Wo es trägt, wird der ATOMARE Serverweg genutzt: `POST /absences` löscht
   *    kollidierende Zeiteinträge in DERSELBEN Transaktion
   *    (`keep_time_entries: false`, mit Audit-Log `absence_creation`). Das
   *    greift, wenn am Tag kein weiterer Zeiteintrag stehen bleiben soll — der
   *    Regelfall. Bleiben andere Einträge stehen, kennt der Server nur
   *    „alle oder keinen"; dann muss der eine bearbeitete Eintrag weiterhin
   *    vorab gelöscht werden. Beim Wechsel Abwesenheit -> Arbeit ist die
   *    Reihenfolge umgedreht (erst schreiben, dann die Abwesenheit löschen):
   *    scheitert das Schreiben, ist nichts verloren; ein Tag mit beidem ist
   *    zulässig (Misch-Tag) und sofort sichtbar korrigierbar.
   * 3. Jeder Fehlschlag beendet den Bearbeitungsmodus und lädt neu, damit der
   *    Bildschirm den Wahrheitsstand zeigt. Eine LEERE Antwort auf
   *    `POST /absences` gilt als Fehler (die Serverseite antwortet dafür seit
   *    dem Audit mit 400 — die Prüfung hier deckt ältere Backends ab).
   */
  async function handleAdminSave(day: JournalDay) {
    const hadTimeEntry = day.time_entries.length > 0;
    const hadAbsence = day.absences.length > 0;
    const switchingToAbsence = hadTimeEntry && editState.entryType !== 'work';
    // Nur ein Bearbeiten, das bei der Abwesenheit begann, ist ein Wechsel
    // Abwesenheit -> Arbeit. Auf einem Misch-Tag wird sonst der bearbeitete
    // Zeiteintrag doppelt angelegt und die Abwesenheit geloescht (Release-Review 1.19.2).
    const switchingToWork = hadAbsence && editState.entryType === 'work' && !editingEntryId;
    const editedEntry = editingEntryId ? day.time_entries.find(e => e.id === editingEntryId) : day.time_entries[0];

    // Vor jedem Loeschen: an Wochenend-/Feiertagen bucht der Server keine
    // Abwesenheit (#479) — der Versuch haette den alten Eintrag vorab geloescht.
    if (isNonWorkDay(day) && editState.entryType !== 'work') {
      toast.error(NON_WORK_DAY_ABSENCE_MSG);
      return;
    }

    // (1) Pflichtfeld-Prüfung VOR jedem schreibenden Aufruf.
    if (editState.entryType === 'work' && (!editState.startTime || !editState.endTime)) {
      toast.error('Von und Bis sind Pflichtfelder');
      return;
    }
    if (editState.entryType !== 'work') {
      const invalid = adminAbsenceSaveError(editState.entryType, editState.reasonId, reasons.map(r => r.id));
      if (invalid) {
        toast.error(invalid);
        return;
      }
    }
    if (maxHoursReasonInvalid(day)) return;

    setSaving(true);
    try {
      if (editState.entryType === 'work') {
        const payload = {
          start_time: editState.startTime,
          end_time: editState.endTime,
          break_minutes: Math.min(parseInt(editState.breakMinutes, 10) || 0, 480),
          // #485: Leer gesendet loescht der Server den Grund — deshalb belegt
          // startEdit das Feld mit dem gespeicherten Wert vor.
          ...(needsSundayReason(day) ? { sunday_exception_reason: editState.sundayReason.trim() } : {}),
          ...maxHoursPayload(day),
        };
        const existing = !switchingToWork ? editedEntry : null;
        // #200: §4-Pausen-Ausnahme per Retry mit dokumentierter Begründung.
        const res = existing
          ? await writeEntry(existing.id, payload)
          : await writeEntry(null, { date: day.date, ...payload });
        // Als Antrag eingereicht: die ersetzte Abwesenheit bleibt stehen, sonst
        // stünde der Tag bis zur Genehmigung (oder nach einer Ablehnung) leer da.
        if (handledAsRequest(res)) {
          if (switchingToWork) toast.info('Die Abwesenheit an diesem Tag bleibt eingetragen. Löschen Sie sie, sobald der Antrag genehmigt ist.');
          return;
        }
        // (2) Die Abwesenheit ERST nach erfolgreichem Schreiben entfernen.
        if (switchingToWork && day.absences[0]) {
          const delRes = await apiClient.delete(`/absences/${day.absences[0].id}`);
          showResponseWarning(toast, delRes?.data); // abgeschlossenes Jahr (abw-05)
        }
        // ArbZG-Warnungen der Admin-Schreibpfade anzeigen (§3 >8h/Tag, >48h/Woche,
        // §6 Nacht, BREAK_WAIVER) — analog zu den MA-Pfaden (StampWidget/TimeTracking).
        showArbzgWarnings(toast, res.data?.warnings);
      } else {
        const remainingEntries = day.time_entries.filter(e => e.id !== editingEntryId);
        // (2) Atomarer Weg, wenn am Tag kein Zeiteintrag stehen bleiben soll.
        const serverDropsEntries = switchingToAbsence && remainingEntries.length === 0;
        if (switchingToAbsence && !serverDropsEntries && editedEntry) {
          const entryDelRes = await apiClient.delete(`/admin/time-entries/${editedEntry.id}`);
          showResponseWarning(toast, entryDelRes?.data); // abgeschlossenes Jahr (R2-F-04)
        }
        // Eine bestehende Abwesenheit ANDEREN Typs muss weichen — der POST würde
        // sonst mit 409 abgelehnt (ein Ersetzen kennt der Endpunkt nicht).
        // rebook_closure=false: der freie Tag darf nicht sofort wieder mit dem
        // Betriebsferien-Tag belegt werden (#511), sonst scheitert der POST.
        if (hadAbsence && day.absences[0]) {
          const delRes = await apiClient.delete(`/absences/${day.absences[0].id}?rebook_closure=false`);
          showResponseWarning(toast, delRes?.data);
        }
        const res = await apiClient.post('/absences', {
          user_id: userId,
          date: day.date,
          type: editState.entryType,
          hours: parseHours(editState.absenceHours),
          reason_id: editState.reasonId ?? null, // #312
          keep_time_entries: !serverDropsEntries && remainingEntries.length > 0,
        });
        // (3) „Erfolg" ohne angelegte Zeile ist keiner.
        if (!Array.isArray(res.data) || res.data.length === 0) {
          const empty = new Error(
            'Es wurde keine Abwesenheit angelegt — am Zieltag sind keine Arbeitsstunden geplant.',
          ) as Error & { response?: { data: { detail: string } } };
          // Form wie ein API-Fehler, damit getErrorMessage den Klartext zeigt.
          empty.response = { data: { detail: empty.message } };
          throw empty;
        }
        // #376: weiche Kind-krank-Limit-Warnung (§45 SGB V), non-blocking
        showArbzgWarnings(toast, collectAbsenceWarnings(res.data));
      }
      toast.success('Gespeichert');
      setSaveError(null);
      cancelEdit();
      reloadAfterChange();
    } catch (err) {
      noteSaveError(err);
      // (3) Wahrheitsstand herstellen: der Bildschirm darf nach einem
      // Fehlschlag keinen Stand mehr zeigen, den es so nicht (mehr) gibt.
      cancelEdit();
      reloadAfterChange();
    } finally {
      setSaving(false);
    }
  }

  function handleAdminDelete(day: JournalDay) {
    const timeEntry = editingEntryId ? day.time_entries.find(e => e.id === editingEntryId) : day.time_entries[0];
    const absence = !editingEntryId ? day.absences[0] : null; // nur löschen wenn kein spezifischer Eintrag editiert wird
    if (!timeEntry && !absence) return;
    confirm({
      title: 'Eintrag löschen',
      message: 'Soll dieser Eintrag wirklich gelöscht werden?',
      variant: 'danger',
      confirmLabel: 'Löschen',
      onConfirm: async () => {
        setSaving(true);
        try {
          if (timeEntry) {
            const entryDelRes = await apiClient.delete(`/admin/time-entries/${timeEntry.id}`);
            showResponseWarning(toast, entryDelRes?.data); // abgeschlossenes Jahr (R2-F-04)
          }
          if (absence) {
            const delRes = await apiClient.delete(`/absences/${absence.id}`);
            showResponseWarning(toast, delRes?.data);
          }
          toast.success('Eintrag gelöscht');
          cancelEdit();
          reloadAfterChange();
        } catch (err: unknown) {
          toast.error(getErrorMessage(err, 'Fehler beim Löschen'));
        } finally {
          setSaving(false);
        }
      },
    });
  }

  function startEmployeeSubmit(day: JournalDay) {
    if (editState.entryType === 'work') {
      if (!editState.startTime || !editState.endTime) {
        toast.error('Von und Bis sind Pflichtfelder');
        return;
      }
    }
    setSubmittingDate(day.date);
    setSubmitReason('');
    setBreakWaiverMsg(null);
    setBreakWaiverReason('');
    setMaxHoursFor(null);
    setMaxHoursError(null);
  }

  function confirmEmployeeSubmit(day: JournalDay) {
    if (!submitReason.trim()) {
      toast.error('Bitte eine Begründung angeben');
      return;
    }
    if (breakWaiverMsg) {
      const waiverError = breakWaiverReasonError(breakWaiverReason);
      if (waiverError) {
        toast.error(waiverError);
        return;
      }
    }
    if (maxHoursDemanded) {
      const invalid = maxHoursReasonError(editState.maxHoursReason);
      if (invalid) {
        failMaxHours(invalid);
        return;
      }
      setMaxHoursError(null);
    }
    let payload: Record<string, unknown>;

    if (editState.entryType === 'work') {
      // TimeEntry CR (existing logic)
      const existing = editingEntryId ? day.time_entries.find(e => e.id === editingEntryId) : day.time_entries[0];
      payload = {
        request_type: existing ? 'update' : 'create',
        entry_kind: 'time_entry',
        reason: submitReason.trim(),
        proposed_date: day.date,
        proposed_start_time: editState.startTime,
        proposed_end_time: editState.endTime,
        proposed_break_minutes: Math.min(parseInt(editState.breakMinutes, 10) || 0, 480),
      };
      if (needsSundayReason(day) && editState.sundayReason.trim()) {
        payload.proposed_sunday_exception_reason = editState.sundayReason.trim(); // #485
      }
      if (existing) payload.time_entry_id = existing.id;
      if (breakWaiverMsg && breakWaiverReason.trim()) {
        payload.break_waiver_reason = breakWaiverReason.trim();
      }
      if (maxHoursDemanded) payload.proposed_max_hours_exception_reason = editState.maxHoursReason.trim();
    } else {
      // Absence CR
      payload = {
        request_type: 'create',
        entry_kind: 'absence',
        reason: submitReason.trim(),
        proposed_date: day.date,
        proposed_absence_type: editState.entryType,
        proposed_absence_hours: parseHours(editState.absenceHours),
        reason_id: editState.reasonId ?? null, // #312
      };
    }

    const label = editState.entryType === 'work'
      ? `Arbeit, ${editState.startTime}–${editState.endTime} Uhr`
      : (editState.reasonId && reasons.find((r) => r.id === editState.reasonId)?.name)
        || (TYPE_LABELS[editState.entryType] ?? editState.entryType);
    setImpactRecap(`${formatIsoDateDe(day.date)}: ${label}`);
    void impact.start({
      loadPreview: () => previewChangeRequest(payload),
      send: async () => {
        const crRes = await apiClient.post('/change-requests/', payload);
        toast.success('Änderungsantrag eingereicht');
        // R1-D-01: z. B. §5-Ruhezeit schon beim Einreichen.
        showArbzgWarnings(toast, crRes?.data?.warnings);
        setSubmittingDate(null);
        cancelEdit();
        setReloadKey(k => k + 1);
      },
      onRejected: (err) => {
        const msg = getErrorMessage(err, 'Fehler beim Einreichen');
        if (isMaxHoursReasonError(err)) {
          setMaxHoursFor(timesKey);
          failMaxHours(msg);
        } else if (editState.entryType === 'work' && !breakWaiverMsg && breakExceptionAllowed && isWaivableBreakMessage(msg)) {
          setBreakWaiverMsg(msg);
        } else {
          toast.error(msg);
        }
      },
    });
  }

  function handleEmployeeDelete(day: JournalDay) {
    const entry = editingEntryId ? day.time_entries.find(e => e.id === editingEntryId) : day.time_entries[0];
    if (!entry) {
      // P1.1: reiner Abwesenheitstag — bisher kehrte die Funktion hier still
      // zurück. Die Löschung wird beantragt (Server 409 PAST_DAY_ABSENCE_DETAIL
      // für das direkte Löschen vergangener Tage).
      // Fix-Runde 1: nur bei GENAU einer löschbaren Abwesenheit — bei mehreren
      // wählt die Person über den Papierkorb an der jeweiligen Abwesenheit.
      const deletable = employeeDeletableAbsences(day);
      if (deletable.length === 1) requestAbsenceDeletion(day, deletable[0]);
      return;
    }
    setDeleteRequest({ day, entry });
  }


  // Antrag nur für vergangene Tage (heute und Zukunft löscht die Person direkt im
  // Abwesenheitskalender, wie AbsenceCalendarPage.canRequestAbsenceDeletion) und nie
  // für Betriebsferien-Tage.
  function mayRequestAbsenceDeletion(day: JournalDay, a: AbsenceItem): boolean {
    return !a.closure_day && !mayDeleteAbsenceByDate(false, day.date, todayBerlin());
  }

  // Eine vergessene Abwesenheit („gestern krank") melden Mitarbeitende an einem
  // vergangenen Tag OHNE Eintrag und Abwesenheit per Änderungsantrag (der
  // Direktweg antwortet dort 409 PAST_DAY_ABSENCE_DETAIL). Bestehende Tage
  // bearbeiten sie wie bisher — ein CREATE-Antrag liefe dort in einen Konflikt.
  function mayRequestAbsence(day: JournalDay): boolean {
    return !mayBookAbsenceDirectly(editsDirectly, day.date, todayBerlin())
      && day.time_entries.length === 0 && day.absences.length === 0;
  }

  function employeeDeletableAbsences(day: JournalDay): AbsenceItem[] {
    return day.absences.filter((a) => mayRequestAbsenceDeletion(day, a));
  }

  function requestAbsenceDeletion(day: JournalDay, absence: AbsenceItem) {
    setAbsenceDeleteRequest({ id: absence.id, date: day.date, type: absence.type, hours: absence.hours });
  }

  // #485: §10-Ausnahmegrund — eigene Zeile, damit das Feld auch auf schmalen
  // Bildschirmen Platz hat (die Zeitspalten sind dort ausgeblendet). Steht
  // unter der Zeile, in der gerade bearbeitet bzw. hinzugefuegt wird.
  // Spec 13.1/13.3/14: Eintragszeile (RawStampNote) samt „Anrechnung
  // beantragen" (Antragsweg) bzw. „Anerkennen" (direkte Bearbeitung) — EINE
  // Quelle für die Von–Bis-Spalte und die Mobilzeile darunter.
  function renderCreditNote(day: JournalDay, e: TimeEntryItem) {
    return (
      <>
        <RawStampNote
          {...stampNoteProps(e)}
          className="text-xs text-gray-500"
          onRequestCredit={
            // Vergangene Tage und heute (Gesamtreview PR2, Fund 1: der
            // Lückentext beim Ausstempeln verweist hierher); Admins
            // erkennen selbst an.
            !editsDirectly && !isFutureDay(day.date) && e.end_time && !e.credit_override
              ? () => setCreditRequest({ day, entry: e })
              : undefined
          }
        />
        {editsDirectly && canRecognizeNow(e) && (
          // Task 10: Häkchen fürs Sammel-Anerkennen; Desktop-Spalte und
          // Mobilzeile teilen denselben Auswahlzustand.
          <label className="mr-2 inline-flex items-center gap-1 text-xs text-gray-600">
            <input
              type="checkbox"
              checked={selectedIds.has(e.id)}
              onChange={() => toggleSelected(e.id)}
              disabled={!journalFresh || bulkBusy}
              aria-label={`${e.start_time?.substring(0, 5) ?? ''}–${e.end_time?.substring(0, 5) ?? ''} am ${day.date.slice(8, 10)}.${day.date.slice(5, 7)}. zum Anerkennen auswählen`}
              className="rounded-sm border-gray-300"
            />
            <span aria-hidden="true">Auswählen</span>
          </label>
        )}
        {editsDirectly && (
          <CreditOverrideButton entry={e} onDone={reloadAfterChange} />
        )}
      </>
    );
  }

  // Gesamtreview PR2 (Fund 9): „Von–Bis" ist unterhalb von md ausgeblendet —
  // ohne diese Zeile sähe man auf dem Telefon nur die Monatssumme „Anwesenheit
  // nicht angerechnet", nicht die Einträge dazu und keine der beiden Aktionen.
  // Nur Einträge, zu denen RawStampNote etwas sagt (gekappt, anerkannt,
  // automatisch geschlossen); die Spanne steht mit dabei, weil die Spalte fehlt.
  function renderMobileCreditRow(day: JournalDay, rowClass: string) {
    const shown = day.time_entries.filter((e) => {
      const p = stampNoteProps(e);
      return p.creditOverride || p.autoClosed || p.notCreditedMinutes > 0 || !!e.max_hours_exception_reason;
    });
    if (shown.length === 0) return null;
    return (
      <tr key={`${day.date}-credit-mobile`} className={`md:hidden ${rowClass}`}>
        <td colSpan={fixedMode ? 8 : 9} className="px-3 pb-2 pt-0">
          <div className="space-y-1">
            {shown.map((e) => (
              <div key={e.id} className="text-xs text-gray-600">
                <span className="font-medium">
                  {e.start_time && e.end_time ? `${e.start_time.substring(0, 5)}–${e.end_time.substring(0, 5)}` : e.start_time?.substring(0, 5)}
                </span>
                {renderCreditNote(day, e)}
                {renderMaxHoursNote(e)}
              </div>
            ))}
          </div>
        </td>
      </tr>
    );
  }

  function renderMaxHoursNote(e: TimeEntryItem) {
    if (!e.max_hours_exception_reason) return null;
    return (
      <div className="text-xs text-amber-700 whitespace-normal wrap-anywhere">
        {MAX_HOURS_REASON_SHORT_LABEL}: {e.max_hours_exception_reason}
      </div>
    );
  }

  const maxHoursField = (
    <MaxHoursReasonField
      value={editState.maxHoursReason}
      onChange={(v) => setEditState((s) => ({ ...s, maxHoursReason: v }))}
      error={maxHoursError}
      focusKey={maxHoursFocus}
    />
  );

  function renderMaxHoursRow(day: JournalDay) {
    if (!offersMaxHoursReason(day)) return null;
    return (
      <tr key={`${day.date}-max-hours`}>
        <td colSpan={fixedMode ? 8 : 9} className="px-3 py-2">{maxHoursField}</td>
      </tr>
    );
  }

  function renderSundayReasonRow(day: JournalDay) {
    if (editState.entryType !== 'work' || !needsSundayReason(day)) return null;
    return (
      <tr key={`${day.date}-sunday-reason`} className="bg-amber-50">
        <td colSpan={fixedMode ? 8 : 9} className="px-3 py-2">
          <label className="flex flex-wrap items-center gap-2 text-sm text-gray-700">
            <span>{SUNDAY_REASON_LABEL}</span>
            <input
              type="text"
              aria-label={SUNDAY_REASON_LABEL}
              value={editState.sundayReason}
              onChange={(e) => setEditState(s => ({ ...s, sundayReason: e.target.value }))}
              placeholder="z. B. Notdienst, Patientenversorgung"
              maxLength={2000}
              className="flex-1 min-w-0 px-2 py-1 text-sm border border-amber-300 rounded-lg bg-white focus:ring-2 focus:ring-amber-400"
            />
          </label>
        </td>
      </tr>
    );
  }

  return (
    <div className="space-y-4">
      <ConfirmDialog
        isOpen={confirmState.isOpen}
        title={confirmState.title}
        message={confirmState.message}
        confirmLabel={confirmState.confirmLabel}
        variant={confirmState.variant}
        onConfirm={handleConfirm}
        onCancel={handleCancel}
      />
      <RequestImpactDialog impact={impact} recap={impactRecap} />
      {maxHoursDialog}
      {deleteRequest && (
        <ChangeRequestForm
          entry={{
            id: deleteRequest.entry.id,
            date: deleteRequest.day.date,
            start_time: deleteRequest.entry.start_time ?? '',
            end_time: deleteRequest.entry.end_time,
            break_minutes: deleteRequest.entry.break_minutes,
          }}
          requestType="delete"
          onClose={() => setDeleteRequest(null)}
          onSuccess={() => {
            setDeleteRequest(null);
            cancelEdit();
            toast.success('Lösch-Antrag eingereicht');
            setReloadKey((k) => k + 1);
          }}
        />
      )}
      {creditRequest && (
        <ChangeRequestForm
          entry={{
            id: creditRequest.entry.id,
            date: creditRequest.day.date,
            start_time: creditRequest.entry.start_time ?? '',
            end_time: creditRequest.entry.end_time,
            break_minutes: creditRequest.entry.break_minutes,
            raw_start_time: creditRequest.entry.raw_start_time,
            raw_end_time: creditRequest.entry.raw_end_time,
            auto_closed: creditRequest.entry.auto_closed,
            sunday_exception_reason: creditRequest.entry.sunday_exception_reason,
            // `note` bewusst nicht gesetzt: das Journal kennt sie nicht, das
            // Formular sendet dann keine (die gespeicherte bleibt stehen).
          }}
          requestType="update"
          requestCredit
          onClose={() => setCreditRequest(null)}
          onSuccess={() => {
            setCreditRequest(null);
            toast.success('Antrag auf Anrechnung eingereicht');
            setReloadKey((k) => k + 1);
          }}
        />
      )}
      {absenceDeleteRequest && (
        <AbsenceDeleteRequestDialog
          absence={absenceDeleteRequest}
          onClose={() => setAbsenceDeleteRequest(null)}
          onSuccess={() => {
            setAbsenceDeleteRequest(null);
            toast.success('Lösch-Antrag eingereicht');
            cancelEdit();
            setReloadKey((k) => k + 1);
          }}
        />
      )}
      {/* Task 7: Monatsnavigation (und ggf. wen das Journal zeigt) bleibt beim
          Scrollen im Scroll-Container <main> oben stehen. Der headerSlot hat eine
          Grundbreite von 20rem: reicht die Zeile nicht, rutscht die Monatsauswahl in
          die nächste Zeile, statt den Namen auf null zu quetschen (mit `flex-1` blieb
          bei 375 px nur „M“ stehen). */}
      <div className="sticky top-0 z-20 bg-background py-2 flex flex-wrap items-center gap-x-3 gap-y-2">
        {headerSlot && <div className="min-w-0 flex-[1_1_20rem]">{headerSlot}</div>}
        <MonthSelector
          value={selectedMonth}
          onChange={(month) => {
            setSelectedMonth(month);
            cancelEdit();
          }}
        />
        {!isAdminView && <MyMonthExportButtons month={selectedMonth} />}
        {/* Task 10: Sammel-Anerkennen — nur, wenn der Monat anerkennbare Einträge hat.
            Immer in eigener Zeile (basis-full): neben der Monatsauswahl schöbe die
            Gruppe deren Pfeile beim Blättern unter dem Mauszeiger weg. Der Knopf steht
            bei (0) gesperrt da, damit sich die Gruppe beim Auswählen nicht verändert. */}
        {editsDirectly && recognizableEntries.length > 0 && (
          <div className="basis-full flex flex-wrap items-center gap-2 sm:justify-end">
            <button
              type="button"
              onClick={() => setSelectedIds(new Set(recognizableEntries.map((e) => e.id)))}
              className="text-xs px-2 py-1 rounded-sm border border-gray-300 text-gray-700 hover:bg-gray-50"
            >
              Alle nicht angerechneten auswählen
            </button>
            <button
              type="button"
              disabled={selectedEntries.length === 0 || bulkBusy}
              onClick={startBulkRecognize}
              className="text-xs px-2 py-1 rounded-sm border border-amber-300 text-amber-800 hover:bg-amber-50 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {`Ausgewählte anerkennen (${selectedEntries.length})`}
            </button>
            <HandbookHint hintId="journal-recognize" align="end" />
          </div>
        )}
      </div>

      {loading && <LoadingSpinner />}
      {error && <p role="alert" className="text-red-600">{error}</p>}
      {saveError && (
        <div role="alert" className="mb-3 p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-800">
          {saveError}
        </div>
      )}

      {data && journalFresh && (
        <>
          {/* #463: Feste Monatsarbeitszeit — die Tageszeilen sind hier keine
              Soll/Ist-Abrechnung, sondern eine Anwesenheitsübersicht. Ohne
              diesen Hinweis liest man die Spalten als verbindliche Zahlen und
              schließt aus einem Urlaubstag ohne Sollstunden auf einen
              Rechenfehler (genau die Meldung, die das Ticket ausgelöst hat). */}
          {fixedMode && (
            <p className="mb-3 rounded-lg bg-blue-50 border border-blue-100 px-3 py-2 text-xs text-blue-800">
              <strong>Feste Monatsarbeitszeit aktiv.</strong> Die Tageszeilen zeigen die{' '}
              <strong>geplante</strong> Anwesenheit und die tatsächlich erfassten Stunden —
              ein Tages-Soll gibt es in diesem Modus nicht, deshalb entfällt auch der
              Tages-Saldo. Verbindlich ist die <strong>Monatsübersicht</strong> unter der Tabelle.
            </p>
          )}

          {/* Table */}
          <div className="overflow-x-auto rounded-lg border border-gray-200">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 text-gray-600 text-xs uppercase tracking-wider">
                <tr>
                  <th className="px-3 py-2 text-left">Datum</th>
                  <th className="px-3 py-2 text-left hidden sm:table-cell">Tag</th>
                  <th className="px-3 py-2 text-left">Typ</th>
                  <th className="px-3 py-2 text-left hidden md:table-cell">Von–Bis</th>
                  <th className="px-3 py-2 text-right hidden md:table-cell">Pause</th>
                  <th className="px-3 py-2 text-right">Ist</th>
                  <th className="px-3 py-2 text-right">{fixedMode ? 'Geplant' : 'Soll'}</th>
                  {!fixedMode && <th className="px-3 py-2 text-right">Saldo</th>}
                  <th className="px-3 py-2 text-right w-16"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {data.days.map((day) => {
                  const dateObj = safeParseISO(day.date);
                  const isGray = isNonWorkDay(day);
                  // Grau heisst "kein regulaerer Arbeitstag", nicht "keine Stunden":
                  // Arbeit am Samstag/Feiertag und im Fix-Modus die Feiertags-
                  // Gutschrift der Planstunden gehoeren in die Zeile — sonst
                  // stehen sie in der Monatssumme, aber an keinem Tag
                  // (Tracker 2d75bbe4). Nur eine wirklich leere Zeile bleibt leer.
                  const hideHours = isGray && day.actual_hours === 0 && day.target_hours === 0;
                  // Dasselbe fuer Von–Bis/Pause: ein Eintrag am Samstag/Feiertag zeigt
                  // seine Uhrzeiten, sonst stuende die Stundenzahl ohne Beleg da.
                  // Beim Anlegen braucht auch die leere graue Zeile die Eingabefelder (#479).
                  const hideEntries = isGray && day.time_entries.length === 0 && editingDate !== day.date;
                  // Der Server liefert am Wochenende immer type 'weekend', auch wenn
                  // dort gearbeitet wurde — die Beschriftung richtet sich nach dem Inhalt (#479).
                  const labelType: string = day.type !== 'weekend'
                    ? day.type
                    : day.time_entries.length > 0 && day.absences.length > 0
                    ? 'mixed'
                    : day.time_entries.length > 0
                    ? 'work'
                    : day.absences[0]?.type ?? 'weekend';
                  // Abwesenheitstypen nur dort anbieten, wo der Admin-Direktweg sie
                  // buchen kann; eine bestehende Abwesenheit bleibt sichtbar (#479).
                  const absenceTypesOffered = !isGray || editState.entryType !== 'work';

                  const rowClass = isGray
                    ? 'bg-gray-50 text-gray-400'
                    : 'bg-white';

                  const balanceColor =
                    isGray || day.type === 'empty'
                      ? 'text-gray-400'
                      : day.balance > 0
                      ? 'text-green-700 font-medium'
                      : day.balance < 0
                      ? 'text-red-600 font-medium'
                      : 'text-gray-600';

                  return (
                    <React.Fragment key={day.date}>
                      <tr className={`${rowClass} hover:bg-gray-50 transition-colors`}>
                        <td className="px-3 py-2 font-medium whitespace-nowrap">
                          {dateObj ? format(dateObj, 'dd.MM.', { locale: de }) : day.date}
                        </td>
                        <td className="px-3 py-2 hidden sm:table-cell">
                          {dateObj ? format(dateObj, 'EEE', { locale: de }) : ''}
                        </td>
                        <td className={`px-3 py-2 ${TYPE_COLORS[day.type]}`}>
                          {editingDate === day.date && (editsDirectly || mayRequestAbsence(day)) ? (
                            <select
                              aria-label="Art des Eintrags"
                              value={editState.reasonId ? `reason:${editState.reasonId}` : editState.entryType}
                              onChange={(e) => {
                                const v = e.target.value;
                                // Eine §4-Rückfrage gilt nur der Arbeitszeit, nicht der neu gewählten Art.
                                setBreakWaiverMsg(null);
                                setBreakWaiverReason('');
                                setMaxHoursFor(null);
                                if (v.startsWith('reason:')) {
                                  // a custom reason is always an absence — force the absence path
                                  setEditState(s => ({ ...s, reasonId: v.slice('reason:'.length), entryType: s.entryType === 'work' ? 'other' : s.entryType }));
                                } else {
                                  setEditState(s => ({ ...s, entryType: v as EditState['entryType'], reasonId: null }));
                                }
                              }}
                              className="border border-gray-300 rounded-sm px-1 py-0.5 text-sm"
                            >
                              <option value="work">Arbeit</option>
                              {absenceTypesOffered && (<>
                              <option value="sick">Krank</option>
                              <option value="training">Fortbildung</option>
                              <option value="overtime">ÜSt-Ausgleich</option>
                              <option value="other">Sonstiges</option>
                              </>)}
                              {absenceTypesOffered && reasons.length > 0 && (
                                <optgroup label="Eigene Gründe">
                                  {reasons.map(r => (
                                    <option key={r.id} value={`reason:${r.id}`}>{r.name}</option>
                                  ))}
                                </optgroup>
                              )}
                            </select>
                          ) : (
                            <>
                              {day.is_holiday && day.holiday_name
                                ? day.holiday_name
                                : (day.time_entries.length > 1 || labelType === 'mixed') ? (
                                  <div className="space-y-0.5">
                                    {day.time_entries.map((_, i) => (
                                      <div key={`w${i}`} className="text-gray-900">Arbeitszeit</div>
                                    ))}
                                    {day.absences.map((a, i) => (
                                      <div key={`a${i}`} className={TYPE_COLORS[a.type] || 'text-gray-600'}>
                                        {TYPE_LABELS[a.type] || a.type}
                                      </div>
                                    ))}
                                  </div>
                                ) : TYPE_LABELS[labelType] ?? labelType}
                            </>
                          )}
                        </td>
                        <td className="px-3 py-2 hidden md:table-cell text-gray-600 whitespace-nowrap">
                          {hideEntries ? '–' : editingDate === day.date ? (
                            editState.entryType === 'work' ? (
                              <div className="flex items-center gap-1">
                                <input
                                  aria-label="Beginn"
                                  type="time"
                                  value={editState.startTime}
                                  onChange={(e) => setEditState(s => ({ ...s, startTime: e.target.value }))}
                                  className="w-22 border border-gray-300 rounded-sm px-1 py-0.5 text-sm"
                                />
                                <span className="text-gray-400">–</span>
                                <input
                                  aria-label="Ende"
                                  type="time"
                                  value={editState.endTime}
                                  onChange={(e) => setEditState(s => ({ ...s, endTime: e.target.value }))}
                                  className="w-22 border border-gray-300 rounded-sm px-1 py-0.5 text-sm"
                                />
                              </div>
                            ) : mayRequestAbsence(day) ? (
                              <span className="text-gray-500">ganzer Tag</span>
                            ) : (
                              <input
                                aria-label="Stunden"
                                type="number"
                                step="0.5"
                                min={0}
                                max={24}
                                value={editState.absenceHours}
                                onChange={(e) => setEditState(s => ({ ...s, absenceHours: e.target.value }))}
                                className="w-20 border border-gray-300 rounded-sm px-1 py-0.5 text-sm"
                                placeholder="Stunden"
                              />
                            )
                          ) : day.time_entries.length > 0 || (labelType === 'mixed' && day.absences.length > 0) ? (
                            <div className="space-y-0.5">
                              {day.time_entries.map((e, i) => (
                                <div key={`w${i}`}>
                                  {e.start_time && e.end_time ? `${e.start_time.substring(0, 5)}–${e.end_time.substring(0, 5)}` : '–'}
                                  {/* Gesamtreview 1.20 (Fund 15): die Zelle ist whitespace-nowrap
                                      (die Spanne bricht nicht um); die langen Hinweiszeilen
                                      darunter erbten das und machten die ganze Tabelle breit —
                                      Saldo und Aktionen nur noch per Querscrollen. */}
                                  <div className="whitespace-normal max-w-xs">
                                    {renderCreditNote(day, e)}
                                    {e.sunday_exception_reason && (
                                      <div className="text-xs text-amber-700">§10: {e.sunday_exception_reason}</div>
                                    )}
                                    {renderMaxHoursNote(e)}
                                  </div>
                                </div>
                              ))}
                              {labelType === 'mixed' && day.absences.map((a, i) => (
                                <div key={`a${i}`} className="text-gray-400">
                                  {a.start_time && a.end_time
                                    ? `${a.start_time}–${a.end_time}`
                                    : 'ganzer Tag'}
                                </div>
                              ))}
                            </div>
                          ) : day.absences.length > 0 ? (
                            <div className="space-y-0.5">
                              {day.absences.map((a, i) => (
                                <div key={`a${i}`} className="text-gray-400">
                                  {a.start_time && a.end_time
                                    ? `${a.start_time}–${a.end_time}`
                                    : 'ganzer Tag'}
                                </div>
                              ))}
                            </div>
                          ) : '–'}
                        </td>
                        <td className="px-3 py-2 hidden md:table-cell text-right text-gray-500">
                          {hideEntries ? '' : editingDate === day.date && editState.entryType === 'work' ? (
                            <input
                              aria-label="Pause (Minuten)"
                              type="number"
                              inputMode="numeric"
                              min={0}
                              max={480}
                              value={editState.breakMinutes}
                              onChange={(e) => setEditState(s => ({ ...s, breakMinutes: e.target.value }))}
                              className="w-16 border border-gray-300 rounded-sm px-1 py-0.5 text-sm text-right"
                            />
                          ) : editingDate === day.date ? '' : day.time_entries.length > 0 || (labelType === 'mixed' && day.absences.length > 0) ? (
                            <div className="space-y-0.5">
                              {day.time_entries.map((e, i) => (
                                <div key={`w${i}`}>
                                  {e.break_minutes > 0 ? `${e.break_minutes} min` : '–'}
                                </div>
                              ))}
                              {labelType === 'mixed' && day.absences.map((_, i) => (
                                <div key={`a${i}`}>–</div>
                              ))}
                            </div>
                          ) : '–'}
                        </td>
                        <td className="px-3 py-2 text-right text-gray-700">
                          {hideHours ? '' : formatHoursSimple(day.actual_hours)}
                        </td>
                        <td className="px-3 py-2 text-right text-gray-500">
                          {hideHours ? '' : formatHoursSimple(day.target_hours)}
                        </td>
                        {!fixedMode && (
                          <td className={`px-3 py-2 text-right ${balanceColor}`}>
                            {hideHours ? '' : formatHours(day.balance)}
                          </td>
                        )}
                        <td className="px-3 py-2 text-right whitespace-nowrap">
                          {editingDate === day.date ? (
                            <div className="flex items-center justify-end gap-1">
                              <button
                                onClick={() => editsDirectly ? void handleAdminSave(day) : startEmployeeSubmit(day)}
                                disabled={saving}
                                className="p-2.5 text-green-700 hover:text-green-800 disabled:opacity-50"
                                title="Speichern"
                              >
                                <Check size={15} />
                              </button>
                              <button
                                onClick={cancelEdit}
                                disabled={saving}
                                className="p-2.5 text-gray-400 hover:text-gray-600 disabled:opacity-50"
                                title="Abbrechen"
                              >
                                <X size={15} />
                              </button>
                              {(day.time_entries.length > 0
                                || (editsDirectly ? day.absences.length > 0 : employeeDeletableAbsences(day).length === 1)) && (
                                <button
                                  onClick={() => editsDirectly ? void handleAdminDelete(day) : handleEmployeeDelete(day)}
                                  disabled={saving}
                                  className="p-2.5 text-red-600 hover:text-red-800 disabled:opacity-50"
                                  title="Löschen"
                                >
                                  <Trash2 size={15} />
                                </button>
                              )}
                            </div>
                          ) : (editsDirectly ? !isFutureDay(day.date) : isPastDay(day.date)) ? (
                            // Auch an Wochenend-/Feiertagen: KV-Dienst, Samstagssprechstunde (#479).
                            <div className="flex flex-col items-end">
                              {(day.time_entries.length > 0 || day.absences.length > 0) ? (
                                <div className="space-y-0.5">
                                  {day.time_entries.map((e) => (
                                    <div key={e.id} className="flex items-center justify-end gap-0.5">
                                      <button
                                        onClick={() => startEdit(day, e)}
                                        className="p-1.5 text-gray-400 hover:text-gray-600"
                                        title={`${e.start_time}–${e.end_time} bearbeiten`}
                                      >
                                        <Pencil size={13} />
                                      </button>
                                    </div>
                                  ))}
                                  {day.absences.map((a) => (
                                    <div key={a.id} className="flex items-center justify-end gap-0.5">
                                      <button
                                        onClick={() => startEdit(day)}
                                        className="p-1.5 text-gray-400 hover:text-gray-600"
                                        title={`${TYPE_LABELS[a.type] || a.type} bearbeiten`}
                                      >
                                        <Pencil size={13} />
                                      </button>
                                      {/* P1.1: eigene Abwesenheit eines vergangenen Tages — Löschung per Antrag. */}
                                      {!editsDirectly && mayRequestAbsenceDeletion(day, a) && (
                                        <button
                                          onClick={() => requestAbsenceDeletion(day, a)}
                                          className="p-1.5 text-red-600 hover:text-red-800"
                                          title={`Löschung beantragen: ${TYPE_LABELS[a.type] || a.type}`}
                                          aria-label={`Löschung beantragen: ${TYPE_LABELS[a.type] || a.type}`}
                                        >
                                          <Trash2 size={13} aria-hidden="true" />
                                        </button>
                                      )}
                                    </div>
                                  ))}
                                </div>
                              ) : null}
                              {editsDirectly && (
                                <button
                                  onClick={() => startAdd(day)}
                                  className="p-1.5 text-blue-600 hover:text-blue-800"
                                  title="Weiteren Eintrag hinzufügen"
                                >
                                  <Plus size={13} />
                                </button>
                              )}
                              {!editsDirectly && day.time_entries.length === 0 && day.absences.length === 0 && (
                                <button
                                  onClick={() => startEdit(day)}
                                  className="p-2 text-blue-600 hover:text-blue-800"
                                  title="Eintrag anlegen"
                                >
                                  <Plus size={14} />
                                </button>
                              )}
                            </div>
                          ) : null}
                        </td>
                      </tr>
                      {!hideEntries && editingDate !== day.date && renderMobileCreditRow(day, rowClass)}
                      {editingDate === day.date && renderSundayReasonRow(day)}
                      {editingDate === day.date && renderMaxHoursRow(day)}
                      {/* Add-new-entry row */}
                      {addingDate === day.date && editsDirectly && (
                        <tr key={`${day.date}-add`} className="bg-green-50">
                          <td className="px-3 py-2"></td>
                          <td className="px-3 py-2 hidden sm:table-cell"></td>
                          <td className="px-3 py-2">
                            <select
                              aria-label="Art des Eintrags"
                              value={editState.reasonId ? `reason:${editState.reasonId}` : editState.entryType}
                              onChange={(e) => {
                                const v = e.target.value;
                                if (v.startsWith('reason:')) {
                                  // a custom reason is always an absence — force the absence path
                                  setEditState(s => ({ ...s, reasonId: v.slice('reason:'.length), entryType: s.entryType === 'work' ? 'other' : s.entryType }));
                                } else {
                                  setEditState(s => ({ ...s, entryType: v as EditState['entryType'], reasonId: null }));
                                }
                              }}
                              className="border border-gray-300 rounded-sm px-1 py-0.5 text-sm"
                            >
                              <option value="work">Arbeit</option>
                              {absenceTypesOffered && (<>
                              <option value="sick">Krank</option>
                              <option value="training">Fortbildung</option>
                              <option value="overtime">ÜSt-Ausgleich</option>
                              <option value="other">Sonstiges</option>
                              </>)}
                              {absenceTypesOffered && reasons.length > 0 && (
                                <optgroup label="Eigene Gründe">
                                  {reasons.map(r => (
                                    <option key={r.id} value={`reason:${r.id}`}>{r.name}</option>
                                  ))}
                                </optgroup>
                              )}
                            </select>
                          </td>
                          <td className="px-3 py-2 hidden md:table-cell">
                            {editState.entryType === 'work' ? (
                              <div className="flex items-center gap-1">
                                <input aria-label="Beginn" type="time" value={editState.startTime} onChange={(e) => setEditState(s => ({ ...s, startTime: e.target.value }))} className="w-22 border border-gray-300 rounded-sm px-1 py-0.5 text-sm" />
                                <span className="text-gray-400">–</span>
                                <input aria-label="Ende" type="time" value={editState.endTime} onChange={(e) => setEditState(s => ({ ...s, endTime: e.target.value }))} className="w-22 border border-gray-300 rounded-sm px-1 py-0.5 text-sm" />
                              </div>
                            ) : (
                              <input aria-label="Stunden" type="number" step="0.5" min={0} max={24} value={editState.absenceHours} onChange={(e) => setEditState(s => ({ ...s, absenceHours: e.target.value }))} className="w-20 border border-gray-300 rounded-sm px-1 py-0.5 text-sm" placeholder="Stunden" />
                            )}
                          </td>
                          <td className="px-3 py-2 hidden md:table-cell text-right">
                            {editState.entryType === 'work' && (
                              <input aria-label="Pause (Minuten)" type="number" min={0} max={480} value={editState.breakMinutes} onChange={(e) => setEditState(s => ({ ...s, breakMinutes: e.target.value }))} className="w-16 border border-gray-300 rounded-sm px-1 py-0.5 text-sm text-right" />
                            )}
                          </td>
                          {/* Release-Review 1.19.0: Ist + Soll + Saldo — im
                              Fix-Modus entfaellt der Saldo, sonst haette diese
                              Zeile eine Zelle mehr als der Tabellenkopf und die
                              Aktionsknoepfe rutschten aus der Spalte. */}
                          <td colSpan={fixedMode ? 2 : 3}></td>
                          <td className="px-3 py-2 text-right whitespace-nowrap">
                            <div className="flex items-center justify-end gap-1">
                              <button onClick={() => void handleAdminAdd(day.date, day)} disabled={saving} className="p-2.5 text-green-700 hover:text-green-800 disabled:opacity-50" title="Hinzufügen"><Check size={15} /></button>
                              <button onClick={cancelEdit} disabled={saving} className="p-2.5 text-gray-400 hover:text-gray-600 disabled:opacity-50" title="Abbrechen"><X size={15} /></button>
                            </div>
                          </td>
                        </tr>
                      )}
                      {addingDate === day.date && editsDirectly && renderSundayReasonRow(day)}
                      {addingDate === day.date && editsDirectly && renderMaxHoursRow(day)}
                      {submittingDate === day.date && !editsDirectly && (
                        <tr key={`${day.date}-reason`} className="bg-blue-50">
                          <td colSpan={fixedMode ? 8 : 9} className="px-3 py-2">
                            {breakWaiverMsg && (
                              <div role="alert" className="mb-2 p-2 bg-amber-50 border border-amber-200 rounded-lg text-sm text-amber-900 space-y-2">
                                <p>{breakWaiverMsg} Wenn die Pflicht-Pause nachweislich nicht möglich war, begründen Sie dies unten und klicken Sie erneut auf „Weiter“.</p>
                                <textarea
                                  value={breakWaiverReason}
                                  onChange={(e) => setBreakWaiverReason(e.target.value)}
                                  aria-label="Pflicht-Pause war nicht möglich – Begründung"
                                  rows={2}
                                  placeholder="Pflicht-Pause war nicht möglich – Begründung (Pflicht)"
                                  className="w-full px-2 py-1 border border-amber-300 rounded-lg focus:ring-2 focus:ring-amber-500"
                                />
                              </div>
                            )}
                            {maxHoursDemanded && <div className="mb-2">{maxHoursField}</div>}
                            <div className="flex flex-wrap gap-2 items-center">
                              <input
                                aria-label="Begründung"
                                type="text"
                                value={submitReason}
                                onChange={(e) => setSubmitReason(e.target.value)}
                                onKeyDown={(e) => { if (e.key === 'Enter') confirmEmployeeSubmit(day); }}
                                placeholder="Begründung eingeben (Pflicht)"
                                className="flex-1 min-w-0 px-2 py-1 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary focus:border-transparent"
                                autoFocus
                              />
                              <button
                                onClick={() => confirmEmployeeSubmit(day)}
                                disabled={!submitReason.trim()}
                                className="px-3 py-1 text-sm bg-primary text-white rounded-lg hover:bg-primary-dark disabled:opacity-50"
                              >
                                Weiter
                              </button>
                              <button
                                onClick={() => setSubmittingDate(null)}
                                className="px-3 py-1 text-sm text-gray-600 border border-gray-300 rounded-lg hover:bg-gray-50"
                              >
                                Abbrechen
                              </button>
                            </div>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Aggregates */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="bg-gray-50 rounded-lg p-3">
              <p className="text-xs text-gray-500 mb-1">Ist (Monat)</p>
              <p className="text-lg font-semibold text-gray-800">
                {formatHoursSimple(data.monthly_summary.actual_hours)}
              </p>
            </div>
            <div className="bg-gray-50 rounded-lg p-3">
              <p className="text-xs text-gray-500 mb-1">Soll (Monat)</p>
              <p className="text-lg font-semibold text-gray-800">
                {formatHoursSimple(data.monthly_summary.target_hours)}
              </p>
            </div>
            <div className={`rounded-lg p-3 ${data.monthly_summary.balance >= 0 ? 'bg-green-50' : 'bg-red-50'}`}>
              <div className="flex items-center gap-1 mb-1">
                <p className="text-xs text-gray-500">Saldo (Monat)</p>
                <HandbookHint hintId="journal-balance" />
              </div>
              <p className={`text-lg font-semibold ${data.monthly_summary.balance >= 0 ? 'text-green-700' : 'text-red-700'}`}>
                {formatHours(data.monthly_summary.balance)}
              </p>
            </div>
            <div className={`rounded-lg p-3 ${data.yearly_overtime >= 0 ? 'bg-blue-50' : 'bg-orange-50'}`}>
              <p className="text-xs text-gray-500 mb-1">Überstunden (kumuliert)</p>
              <p className={`text-lg font-semibold ${data.yearly_overtime >= 0 ? 'text-blue-700' : 'text-orange-700'}`}>
                {formatHours(data.yearly_overtime)}
              </p>
            </div>
          </div>
          {/* „Stunden auszahlen“: erklärt, warum das Konto nicht um den Monatssaldo steigt. */}
          {(data.monthly_summary.paid_out_hours ?? 0) > 0 && (
            <p className="text-sm text-gray-600 mt-3">
              {`Ausgezahlte Stunden: ${formatHoursHM(data.monthly_summary.paid_out_hours ?? 0)} h (vom Überstundenkonto abgezogen)`}
            </p>
          )}
          {/* Spec 13.2: gestempelte, aber nicht angerechnete Zeit des Monats — nur wenn > 0. */}
          {(data.monthly_summary.not_credited_minutes_total ?? 0) > 0 && (
            <div className="flex items-center gap-1 mt-3">
              <p className="text-sm text-gray-600">
                {`Anwesenheit nicht angerechnet: ${formatHoursHM((data.monthly_summary.not_credited_minutes_total ?? 0) / 60)} h`}
              </p>
              {!editsDirectly && <HandbookHint hintId="not-credited" />}
            </div>
          )}
        </>
      )}
    </div>
  );
}
