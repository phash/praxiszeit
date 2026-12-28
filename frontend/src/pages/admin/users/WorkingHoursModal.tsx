import { Fragment, useState, useEffect, useMemo, useRef } from 'react';
import DialogFocusTrap from '../../../components/DialogFocusTrap';
import apiClient from '../../../api/client';
import { Save, X, Trash2, Info } from 'lucide-react';
import { useToast } from '../../../contexts/ToastContext';
import WorkBlocksEditor from '../../../components/WorkBlocksEditor';
import HandbookHint from '../../../components/HandbookHint';
import { getErrorMessage } from '../../../utils/errorMessage';
import { parseHours, deHoursExact, formatDayNumber, formatDayPlan, formatDecimalDe } from '../../../utils/formatters';
import { showResponseWarning } from '../../../utils/arbzgWarnings';
import { showVacationMinimumWarnings } from '../../../utils/vacationMinimum';
import { blocksOf, deriveTargets, emptyWeek, formatBlocksText, validateWeekBlocks } from '../../../utils/workBlocks';
import type { WeekBlocks } from '../../../types/workBlocks';
import { DEFAULT_VACATION_DAYS, MAX_VACATION_DAYS } from './workingHoursTypes';
import type {
  AbsenceCreditReduction, ContractTerms, RecognizeEntriesBody, TimeEntryChange, WorkingHoursChange, WorkingHoursChangePreview,
} from './workingHoursTypes';
import ContractTermsFields from './ContractTermsFields';
import WhImpactBox from './WhImpactBox';
import RecognizeEntriesList from './RecognizeEntriesList';
import { defaultSelection, losingEntries, pruneSelection } from './recognizeSelection';
import ShorteningChoice from './ShorteningChoice';
import WhDeletePanel from './WhDeletePanel';
import RotationEditor from './RotationEditor';
import RotationWeeksList from '../../../components/RotationWeeksList';
import type { Rotation } from '../../../types/rotation';
import { rotationDayMeans, rotationEntitlementSuggestion, rotationMean, rotationWorkDays } from '../../../utils/rotation';
import { rotationWeekOf } from '../../../utils/shiftRotation';
import {
  DAY_FIELDS, comparableSnapshot, formFromSnapshot, hasLegacyBlocks, hasNewBlocks, normaliseDayHours, round2,
  cloneRotationWeek, rotationAnchor, rotationFormError, rotationFromForm, rotationInputFromForm,
  scheduleAt, scheduleFromChange, type DayFieldKey, type FormState, type Mode, type ScheduleSnapshot,
} from './workingHoursSnapshot';
import { firstWorkDayHint } from '../../../utils/firstWorkDayHint';
import {
  BLOCKS_WITHOUT_EFFECT, EMPTY_REASON, JARBSCHG_HINT, LEGACY_BOX_TITLE, LEGACY_WITHOUT_EFFECT, LEGAL_HINT,
  NOTE_MAX_LENGTH, NOTE_TOO_LONG, closedYearMessage, composedNoteTooLong, stripReasonPrefix, dayBefore, entitlementHint, firstWorkDayHintButton,
  firstWorkDayHintText, formatDate, losslessLabel,
  modeSwitchHint, predecessorOf, ROTATION_ANCHOR_INVALID, ROTATION_LEGACY_WINDOW_DETAIL, ROTATION_TOGGLE_LABEL, reasonComplete, reasonPayload, retroLabel, saveButtonLabel, savedMessage, suggestEntitlement,
  type ReasonState,
  type ShorteningOption,
} from './workingHoursTexts';

interface WorkingHoursModalProps {
  userId: string;
  userName: string;
  currentWeeklyHours: number;
  // #431: der Rest des aktuell gültigen Snapshots. Optional mit Defaults, weil
  // sie nur der RÜCKFALL für den (seltenen) Fall „noch keine Historie" sind —
  // sobald der Verlauf geladen ist, gewinnt er (siehe `scheduleAt`).
  currentUseDailySchedule?: boolean;
  currentDayHours?: (number | null)[];
  currentWorkDays?: number;
  // Spec 2026-10-08 (12.1): heute gültige Blöcke (`work_blocks_today`) — ebenfalls
  // nur Rückfall — und die Stundenzählung (ohne sie kein Block-Modus, P24).
  currentBlocks?: WeekBlocks | null;
  trackHours?: boolean;
  // Teil A (Task 13): die fünf Vertragsfelder des heute gültigen Snapshots
  // (`schedule_today`) — Rückfall wie die Stunden-Props. Ohne sie gelten
  // `trackHours`/`fixedMonthlyTarget` und 30 Tage.
  currentContract?: ContractTerms;
  // Gesamtreview 1.20 (Fund 14): feste Monatsarbeitszeit (#377 2b) — nur noch
  // RÜCKFALL für `currentContract.use_fixed_monthly_target` (ältere Aufrufer).
  // Die Beschriftung „geplante Anwesenheit" folgt dem Vertrag des Formulars
  // bzw. der Zeile, die nach dem Löschen gilt (F051/F092), nie dieser Prop.
  fixedMonthlyTarget?: boolean;
  // 1.21 Teamübersicht: in der Übersicht gezogene Blöcke als Entwurf (Block-Modus)
  // und das dort gewählte Datum als Vorgabe für „Gültig ab". Gespeichert wird
  // wie jede Änderung hier — mit Vorschau und Verkürzungsschutz.
  initialBlocks?: WeekBlocks | null;
  initialEffectiveFrom?: string;
  // #613: heute gültiger Wechsel (`schedule_today.rotation`) — Rückfall wie die
  // übrigen current*-Props; damit öffnet der Dialog mit dem Wechsel.
  currentRotation?: Rotation | null;
  // Plan 2026-11-21 (Task 5): erster Arbeitstag der Person — für den Hinweis
  // „Ab {erster Arbeitstag} übernehmen", wenn der Vertrag zu spät beginnt.
  firstWorkDay?: string | null;
  onClose: () => void;
  onChanged: () => void;
}

const NO_DAY_HOURS: (number | null)[] = [null, null, null, null, null];

/** Teil A: ein Urlaubsanspruch, den der Server annimmt (0–50 Tage). */
function entitlementValid(days: number): boolean {
  return Number.isFinite(days) && days >= 0 && days <= MAX_VACATION_DAYS;
}

const ENTITLEMENT_INVALID = `Bitte einen Urlaubsanspruch von 0 bis ${MAX_VACATION_DAYS} Tagen eintragen.`;

/**
 * #431: Der Snapshot als Klartext — für die Kopfzeile und jede Verlaufszeile,
 * formuliert wie der Datei-Export (`export_service.format_weekly_hours_history`
 * / `utils/formatters.ts::formatWeeklyHoursChanges`). Eine Zeile mit neuen
 * Blöcken (mit Stundenzählung) trägt den Berichtssatz aus Spec 15.2/12.1
 * („Mo 08:00–12:00 + 15:00–18:00 / Di 08:00–12:00 = 11,0 h/Woche") statt des
 * dezimalen Tagesplans — die Tagesstunden sind daraus abgeleitet (4.1), und der
 * Editor zeigt dieselben Tage minutengenau (Gesamtreview PR3).
 */
function describeSchedule(s: ScheduleSnapshot): string {
  // #613: im Wechsel das Mittel; die Wochen stehen darunter (`RotationWeeksList`).
  if (s.rotation) {
    return `Ø ${deHoursExact(s.weekly_hours)} Std/Woche im Wechsel über ${s.rotation.weeks.length} Wochen`;
  }
  if (s.contract.track_hours && hasNewBlocks(s.blocks)) {
    const spans = formatBlocksText(s.blocks);
    if (spans) return `${spans} = ${deHoursExact(s.weekly_hours)} h/Woche`;
  }
  const days = `${s.work_days_per_week} Tage/Woche`;
  if (s.use_daily_schedule) {
    const plan = formatDayPlan(s.day_hours);
    // Kein einziger Tageswert → gleichmäßige Formulierung statt leerem Satz.
    if (plan) return `${plan} = ${deHoursExact(s.weekly_hours)} Std/Woche · ${days}`;
  }
  return `${deHoursExact(s.weekly_hours)} Std/Woche · ${days}`;
}

/** Zusatzzeile für Kopf und Verlauf (Spec 12.1/4.4): Altfenster und Blöcke
 * ohne Stundenzählung. Neue Blöcke mit Stundenzählung stehen schon im Satz von
 * ``describeSchedule`` — keine zweite Zeile. */
function blocksLine(week: WeekBlocks | null, trackHours: boolean): string | null {
  const text = formatBlocksText(week);
  if (!text) return null;
  // Ein Altfenster bleibt auch ohne Stundenzählung ein Fenster, nie „Blöcke"
  // (Spec 4.4) — sonst trüge derselbe Datensatz im Dialog zwei Namen.
  const legacy = hasLegacyBlocks(week);
  if (!trackHours) return `${legacy ? LEGACY_WITHOUT_EFFECT : BLOCKS_WITHOUT_EFFECT}: ${text}`;
  return legacy ? `${LEGACY_BOX_TITLE}: ${text}` : null;
}

/** Teil A: Vertragszeile einer Verlaufskarte — nur, was die Zeile selbst trägt. */
function contractParts(change: WorkingHoursChange): string[] {
  const parts: string[] = [];
  if (change.vacation_days != null) parts.push(`Urlaub ${formatDayNumber(change.vacation_days)} Tage/Jahr`);
  if (change.track_hours === false) parts.push('ohne Stundenzählung');
  if (change.milog_working_time_account) {
    parts.push('MiLoG-Arbeitszeitkonto');
    if (change.agreed_monthly_hours != null) {
      parts.push(`${formatDecimalDe(change.agreed_monthly_hours)} h/Monat vereinbart`);
    }
    if (change.use_fixed_monthly_target) parts.push('festes Monats-Soll');
  }
  return parts;
}

/** Spec 4.4: Altfenster vorbefüllt in den Block-Modus — Werte unverändert
 * (07:37, 23:59), Pause leer und Pflicht an Tagen mit Blöcken (Review Focus 4:
 * der Editor meldet Raster und Pause, statt still zu korrigieren). */
function legacyToEditable(week: WeekBlocks): WeekBlocks {
  return week.map((d) => {
    const bs = blocksOf(d);
    return {
      blocks: bs.map((b) => ({ start: b.start.slice(0, 5), end: b.end.slice(0, 5) })),
      pause_minutes: bs.length ? null : 0,
    };
  });
}

/** #613: Woche 1 des Wechsels als feste Woche (Ausschalten, „Gleichmäßig"). */
function fixedWeekFromRotation(prev: FormState): Partial<FormState> {
  const first = prev.rotation?.weeks[0];
  if (!first) return {};
  const hours = prev.mode === 'blocks' ? deriveTargets(first.blocks).hours.map(round2) : normaliseDayHours(first.hours);
  const days = Object.fromEntries(DAY_FIELDS.map((f, i) => [f.key, hours[i]])) as Record<DayFieldKey, number>;
  return { ...days, blocks: first.blocks };
}

// M1 (Abschluss-Review): „heute" in der LOKALEN Zeitzone des Browsers, nicht
// `toISOString()` (UTC) — sonst hält der Dialog zwischen 00:00 und 02:00
// Berliner Zeit das gestrige Datum für „heute" und umgeht die
// Bestätigungspflicht, während das Backend (`today_local()`) dasselbe Datum
// als rückwirkend behandelt.
function todayIso(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

// Debounce (ms), bevor die rein lesende Vorschau abgerufen wird, während der
// Admin Datum/Stunden/Blöcke noch anpasst.
const PREVIEW_DEBOUNCE_MS = 400;

export default function WorkingHoursModal({
  userId,
  userName,
  currentWeeklyHours,
  currentUseDailySchedule = false,
  currentDayHours = NO_DAY_HOURS,
  currentWorkDays = 5,
  currentBlocks = null,
  trackHours = true,
  currentContract,
  fixedMonthlyTarget = false,
  initialBlocks = null,
  initialEffectiveFrom,
  currentRotation = null,
  firstWorkDay = null,
  onClose,
  onChanged,
}: WorkingHoursModalProps) {
  const toast = useToast();
  // Spec 12.1/9.7: Lösch-Panel der jüngsten Zeile.
  const [deleting, setDeleting] = useState<WorkingHoursChange | null>(null);
  // Review Task 20: Fokusziele beim Schließen des Panels — der frühere
  // ConfirmDialog gab den Fokus selbst zurück (returnFocusOnDeactivate).
  const trashRef = useRef<HTMLButtonElement>(null);
  const historyHeadingRef = useRef<HTMLHeadingElement>(null);
  const [hoursChanges, setHoursChanges] = useState<WorkingHoursChange[]>([]);
  // #629: Verlaufszeile, die „Korrigieren" ins Formular geladen hat — Speichern
  // ersetzt sie an Ort und Stelle (`replace_change_id`), das Datum steht fest.
  const [correcting, setCorrecting] = useState<WorkingHoursChange | null>(null);
  const formHeadingRef = useRef<HTMLHeadingElement>(null);
  // Task 5: der Hinweis „ab erstem Arbeitstag" erst, wenn der Verlauf geladen
  // ist — vorher sähe jede Person wie „noch nichts gespeichert" aus (Fall A).
  const [historyLoaded, setHistoryLoaded] = useState(false);
  // Schützt vor doppeltem Absenden (schneller Doppelklick legte zwei Zeilen an).
  const [submitting, setSubmitting] = useState(false);

  // Der Snapshot aus den Props — Rückfall, solange (oder falls) es keine Historie gibt.
  // Teil A: über die Einzelwerte memoisiert — Users.tsx baut das Objekt bei
  // jedem Rendern neu.
  const cVacation = currentContract?.vacation_days ?? DEFAULT_VACATION_DAYS;
  const cTrack = currentContract?.track_hours ?? trackHours;
  const cMilog = currentContract?.milog_working_time_account ?? false;
  const cAgreed = currentContract ? currentContract.agreed_monthly_hours : null;
  const cFixed = currentContract?.use_fixed_monthly_target ?? fixedMonthlyTarget;
  const propsSchedule = useMemo<ScheduleSnapshot>(() => ({
    weekly_hours: currentWeeklyHours,
    use_daily_schedule: currentUseDailySchedule,
    day_hours: normaliseDayHours(currentDayHours),
    work_days_per_week: currentWorkDays,
    blocks: currentRotation ? null : currentBlocks,
    rotation: currentRotation,
    contract: {
      vacation_days: cVacation,
      track_hours: cTrack,
      milog_working_time_account: cMilog,
      agreed_monthly_hours: cAgreed,
      use_fixed_monthly_target: cFixed,
    },
  }), [currentWeeklyHours, currentUseDailySchedule, currentDayHours, currentWorkDays, currentBlocks, currentRotation,
    cVacation, cTrack, cMilog, cAgreed, cFixed]);

  const [formData, setFormData] = useState<FormState>(() => {
    const base = formFromSnapshot(propsSchedule, initialEffectiveFrom ?? todayIso());
    return propsSchedule.contract.track_hours && initialBlocks && !propsSchedule.rotation ? { ...base, mode: 'blocks', blocks: initialBlocks } : base;
  });

  const [preview, setPreview] = useState<WorkingHoursChangePreview | null>(null);
  // Der Schlüssel, zu dem `preview` gehört: zwischen einer neuen Eingabe und
  // dem Start ihrer Vorschau steht noch die alte Antwort im Zustand.
  const [previewFor, setPreviewFor] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  // Fund 4 (Release-Review 1.17.0): scheitert die Vorschau (Netzwerk, 5xx, ein
  // gecachtes altes Frontend gegen den entfallenen GET → 405 …), wird der
  // Fehler angezeigt, mit „Erneut prüfen" — statt eines leeren Kastens neben
  // einem gesperrten Knopf ohne Begründung.
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewRetryToken, setPreviewRetryToken] = useState(0);
  // Eine Änderung mit Auswirkung darf erst nach ausdrücklicher Bestätigung der
  // Vorschau gespeichert werden (9.4/12.1).
  const [confirmedRetroactive, setConfirmedRetroactive] = useState(false);
  // Spec 12.1 (F24): Verkürzungs-Wahl. Das eingegebene Datum und seine Vorschau
  // bleiben stehen; Option 1 sendet `earliest_lossless_date` und zeigt dafür
  // eine zweite Vorschau.
  const [shorteningOption, setShorteningOption] = useState<ShorteningOption>('lossless');
  const [reason, setReason] = useState<ReasonState>(EMPTY_REASON);
  const [losslessPreview, setLosslessPreview] = useState<WorkingHoursChangePreview | null>(null);
  const [losslessLoading, setLosslessLoading] = useState(false);
  const [losslessError, setLosslessError] = useState<string | null>(null);
  // Plan 2026-11-21 Task 6: Anerkennen im Dialog. `recognizeCandidates` = die
  // neu gekappten Einträge der letzten Vorschau, samt dem Schlüssel der Eingabe
  // OHNE Auswahl, zu der sie gehören. Solange die Admin nichts angeklickt hat
  // (`recognizeTouched`), folgt die Auswahl der Vorauswahl jeder neuen Vorschau.
  // #580: `reductions` = Misch-Tage aus der Vorschau OHNE Auswahl (stabil beim Anhaken).
  const [recognizeCandidates, setRecognizeCandidates] = useState<{
    key: string; changes: TimeEntryChange[]; reductions: AbsenceCreditReduction[];
  } | null>(null);
  const [recognizeSelected, setRecognizeSelected] = useState<string[]>([]);
  const [recognizeTouched, setRecognizeTouched] = useState(false);

  const dayValues = DAY_FIELDS.map((f) => formData[f.key]);
  const daySum = round2(dayValues.reduce((sum, h) => sum + h, 0));
  const plannedDays = dayValues.filter((h) => h > 0).length;
  const derived = useMemo(() => deriveTargets(formData.blocks), [formData.blocks]);
  // Spec 3.4/12.1: Validierung im Client mit den Texten des Servers; Speichern
  // bleibt bei einem Fehler gesperrt (der Editor zeigt ihn als `role="alert"`).
  // #613: Wechsel nur bei „Nach Tagen"/„Nach Arbeitsblöcken"; Stunden einer
  // Blockwoche über dieselbe Ableitung wie der Server.
  const rotationForm = formData.mode !== 'even' ? formData.rotation : null;
  const inputRotation = rotationForm ? rotationFromForm(rotationForm, formData.mode, formData.effective_from) : null;
  // Review H1: ohne gültigen Stichtag (leeres/unfertiges Datum) weder Vorschau
  // noch Speichern — und nie ein RangeError.
  const rotationAnchorMissing = !!rotationForm && rotationAnchor(rotationForm, formData.effective_from) === null;
  const rotationError = !rotationForm ? null
    : rotationAnchorMissing ? ROTATION_ANCHOR_INVALID
      : rotationFormError(rotationForm, formData.mode);
  const blocksError = rotationForm
    ? rotationError
    : formData.mode === 'blocks' ? validateWeekBlocks(formData.blocks) : null;

  // Fund 3: die Kopfzeile hängt am Verlauf statt an der (nicht nachgezogenen) Prop.
  const displaySchedule = useMemo(
    () => scheduleAt(hoursChanges, todayIso(), propsSchedule),
    [hoursChanges, propsSchedule],
  );
  // #431: Verglichen wird gegen den Stand AM WIRKUNGSDATUM, nicht gegen den von
  // heute — „ab 01.03. gelten 20 h" kann eine echte Änderung sein, obwohl heute
  // längst 20 h gelten. Dieselbe Auflösung nutzt der Schreibpfad.
  const baselineSchedule = scheduleAt(hoursChanges, formData.effective_from, propsSchedule);
  const baselineLegacy = hasLegacyBlocks(baselineSchedule.blocks);
  const baselineNewBlocks = hasNewBlocks(baselineSchedule.blocks);
  // P2: ein Altfenster des Vorgänger-Snapshots wird in „Gleichmäßig"/„Nach
  // Tagen" übernommen, außer es wird ausdrücklich entfernt.
  const removeLegacy = baselineLegacy && formData.remove_legacy_window;
  const carriedBlocks = baselineLegacy && !formData.remove_legacy_window ? baselineSchedule.blocks : null;

  // Teil A (Spec „Dialog"): der Vertrag der neuen Zeile. Nicht angefasste
  // Felder folgen dem Stand am Wirkungsdatum; der Anspruch folgt dem Vorschlag
  // (alter Anspruch × neue ÷ alte Arbeitstage), bis die Admin ihn selbst ändert
  // — danach bleibt ihr Wert, und „Vorschlag übernehmen (N)" steht daneben.
  const newWorkDays = formData.mode === 'blocks'
    ? derived.workDays
    : formData.mode === 'days' ? plannedDays : formData.work_days_per_week;
  // #613: im Wechsel kein still übernommener Vorschlag — nur der Knopf
  // „Vorschlag übernehmen" (30 × mittlere Zyklustage ÷ 5).
  // #629: beim Korrigieren ist die Vergleichszeile die davor (der Stand am
  // Datum ist die Zeile selbst) — und nur als Knopf, nie still übernommen.
  const correctingPrev = correcting ? predecessorOf(hoursChanges, correcting) : null;
  const suggestionBase = correcting
    ? (correctingPrev ? scheduleFromChange(correctingPrev, propsSchedule) : null)
    : baselineSchedule;
  const entitlementSuggestion = inputRotation || !suggestionBase ? null : suggestEntitlement(
    suggestionBase.contract.vacation_days, suggestionBase.work_days_per_week, newWorkDays,
  );
  const shownSuggestion = inputRotation ? rotationEntitlementSuggestion(inputRotation) : entitlementSuggestion;
  const entitlementTouched = formData.contract_edits.vacation_days !== undefined;
  const contract: ContractTerms = {
    ...baselineSchedule.contract,
    ...(entitlementTouched || correcting || entitlementSuggestion === null ? {} : { vacation_days: entitlementSuggestion }),
    ...formData.contract_edits,
  };
  // Stundenzählung des FORMULARS (nicht mehr die Prop) steuert Block-Modus und Texte.
  const formTrackHours = contract.track_hours;
  // F051/F092: „geplante Anwesenheit" statt Tages-/Wochensoll, sobald die NEUE
  // Zeile ein festes Monats-Soll hat — der Vertrag im Formular, nicht die Prop.
  const plannedPresence = contract.use_fixed_monthly_target && contract.track_hours;
  const entitlementInvalid = !entitlementValid(contract.vacation_days);
  // Ein leerer oder unzulässiger Anspruch geht nie als `null` hinaus (422) —
  // er fehlt im Body, und Speichern bleibt mit Hinweis gesperrt.
  const contractBody: Partial<ContractTerms> = { ...contract };
  if (entitlementInvalid) delete contractBody.vacation_days;
  const setContract = (next: ContractTerms) => {
    setFormData((prev) => {
      const edits: Partial<ContractTerms> = { ...prev.contract_edits };
      (Object.keys(next) as (keyof ContractTerms)[]).forEach((k) => {
        if (!Object.is(next[k], contract[k])) (edits as Record<string, unknown>)[k] = next[k];
      });
      return { ...prev, contract_edits: edits };
    });
  };

  // #431 + Spec 11.1/11.2: Vorschau-Body UND Anlege-Body aus DERSELBEN Quelle —
  // zwei Formulierungen desselben Payloads laufen garantiert auseinander. Die
  // Modi schließen einander serverseitig hart aus: Block-Modus sendet nur
  // `blocks` (Stundenwerte daneben → 422, der Server leitet sie selbst ab, 4.2),
  // „Gleichmäßig" keine Tageswerte (→ 400).
  const scheduleBody: Record<string, unknown> = (() => {
    // #613: im Wechsel nur `rotation` — Wochen-/Tagesstunden oder Blöcke
    // daneben weist der Server ab (422); Mittel und Arbeitstage setzt er selbst.
    if (rotationForm) {
      const rotation = rotationInputFromForm(rotationForm, formData.mode, formData.effective_from);
      const legacy = formData.mode === 'days' && removeLegacy ? { remove_legacy_window: true } : {};
      return { rotation, ...legacy, ...contractBody };
    }
    // Teil A: die Vertragsfelder in JEDEM Modus, auch neben den Blöcken.
    if (formData.mode === 'blocks') return { blocks: formData.blocks, ...contractBody };
    const legacy = removeLegacy ? { remove_legacy_window: true } : {};
    if (formData.mode === 'days') {
      const body: Record<string, unknown> = { use_daily_schedule: true, ...legacy, ...contractBody };
      DAY_FIELDS.forEach((f, i) => { body[f.key] = dayValues[i]; });
      // Die Wochensumme setzt der Server (`check_mode`) — ein eigener Wert des
      // Clients könnte ihr widersprechen. Arbeitstage = Tage mit Stunden; ohne
      // einen einzigen bleibt der Rückfall (die Eingabe kommt dann ohnehin als
      // `blocked_reason` zurück).
      if (plannedDays > 0) body.work_days_per_week = plannedDays;
      return body;
    }
    return {
      use_daily_schedule: false,
      weekly_hours: formData.weekly_hours,
      work_days_per_week: formData.work_days_per_week,
      ...legacy,
      ...contractBody,
    };
  })();
  // Spec 12.1: der Effekt-Schlüssel ist der serialisierte Body — ein String,
  // also stabil über Renderläufe. Ein bei jedem Rendern neu erzeugtes Objekt im
  // Dependency-Array löste bei JEDEM Rendern eine Anfrage aus (Anfragesturm);
  // die Notiz gehört bewusst nicht dazu.
  //
  // Plan 2026-11-21 Task 6: die Auswahl zum Anerkennen gehört zum Schlüssel.
  // Gesendet werden nur IDs aus der Vorschau DIESER Eingabe (`baseKey`): nach
  // einer Änderung von Datum oder Vertrag läuft die Vorschau erst ohne
  // Auswahl, ihre Liste schränkt die Auswahl ein, dann folgt die mit Auswahl —
  // sonst wiese der Server eine nicht mehr betroffene ID mit 400 ab, und die
  // Liste zum Abwählen wäre weg.
  const replaceBody: { replace_change_id?: string; replace_revision?: string } = correcting
    ? { replace_change_id: correcting.id, ...(correcting.revision ? { replace_revision: correcting.revision } : {}) }
    : {};
  const baseKey = JSON.stringify({ effective_from: formData.effective_from, ...scheduleBody, ...replaceBody });
  const candidateChanges = recognizeCandidates?.key === baseKey ? recognizeCandidates.changes : null;
  const candidateReductions = recognizeCandidates?.key === baseKey ? recognizeCandidates.reductions : [];
  const recognizeIds = candidateChanges ? pruneSelection(recognizeSelected, candidateChanges) : [];
  const recognizeBody: RecognizeEntriesBody = recognizeIds.length ? { recognize_entry_ids: recognizeIds } : {};
  const previewKey = JSON.stringify({ effective_from: formData.effective_from, ...scheduleBody, ...replaceBody, ...recognizeBody });
  // #580: auch ohne verlierenden Eintrag, wenn ein Misch-Tag zu erklären ist.
  const showRecognizeList = !!candidateChanges
    && (losingEntries(candidateChanges).length > 0 || candidateReductions.length > 0);
  // Branch-Review: die Eingabe (`baseKey`), für die Option und Bestätigungen
  // zuletzt zurückgesetzt wurden — ein Häkchen in der Anerkennen-Liste ist
  // keine neue Eingabe und darf Option 2 nicht auf Option 1 zurückwerfen.
  const lastResetBaseKey = useRef<string | null>(null);

  useEffect(() => {
    fetchHoursChanges();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userId]);

  // Vorschau für JEDES Wirkungsdatum (Release-Review 1.17.0: auch ein
  // zukünftiges Datum schreibt gebuchte Abwesenheiten um), seit Spec 11.1 per
  // POST mit JSON-Body — unfertige Eingaben kommen als `blocked_reason` zurück,
  // nie als 422. Jede Änderung entwertet eine zuvor gegebene Bestätigung.
  //
  // Fund 1 (Release-Review 1.17.0): `cancelled` verwirft verspätete Antworten
  // — React räumt den vorigen Effekt bei JEDER Schlüsseländerung auf, also
  // gewinnt die letzte Anfrage, nicht die letzte Antwort.
  useEffect(() => {
    setConfirmedRetroactive(false);
    if (rotationAnchorMissing) {
      setPreview(null);
      setPreviewLoading(false);
      setPreviewError(null);
      return undefined;
    }
    setPreviewLoading(true);
    setPreviewError(null);
    // Neue Eingabe → neue Bewertung; Standard ist wieder Option 1 (12.1). Die
    // Bestätigungen des Schutzpakets gelten der bisherigen Änderung und fallen
    // wie der Haken der Auswirkungs-Box; Grund und Begründung bleiben stehen.
    // Branch-Review: nur bei neuem Datum/Vertrag (`baseKey`) — ändert sich
    // allein die Auswahl zum Anerkennen, bleibt die gewählte Option stehen
    // (sonst sperrte jedes Häkchen in Option 2 die Liste wieder).
    if (lastResetBaseKey.current !== baseKey) {
      lastResetBaseKey.current = baseKey;
      setShorteningOption('lossless');
      setReason((r) => (r.wageConfirmed || r.otherConfirmed ? { ...r, wageConfirmed: false, otherConfirmed: false } : r));
    }
    let cancelled = false;
    const handle = setTimeout(() => {
      apiClient
        .post(`/admin/users/${userId}/working-hours-changes/preview`, JSON.parse(previewKey))
        .then((res) => {
          if (cancelled) return;
          setPreview(res.data);
          setPreviewFor(previewKey);
          // Task 6: die Kandidaten sind in jeder Vorschau dieselben (erhoben
          // vor dem Anerkennen) — nur eine gültige Eingabe liefert sie.
          if (res.data && !res.data.blocked_reason) {
            // #580: die Misch-Tage nur aus einer Vorschau ohne Auswahl — mit
            // Auswahl fehlen die Tage, deren Eintrag schon angehakt ist.
            const withSelection = previewKey !== baseKey;
            const fresh: AbsenceCreditReduction[] = res.data.absence_credit_reductions ?? [];
            setRecognizeCandidates((prev) => ({
              key: baseKey,
              changes: res.data.time_entry_changes ?? [],
              reductions: !withSelection ? fresh : prev?.key === baseKey ? prev.reductions : [],
            }));
          }
        })
        .catch((error) => {
          if (cancelled) return;
          setPreview(null);
          setPreviewError(getErrorMessage(error, 'Auswirkungen konnten nicht geprüft werden'));
        })
        .finally(() => {
          if (!cancelled) setPreviewLoading(false);
        });
    }, PREVIEW_DEBOUNCE_MS);
    return () => {
      cancelled = true;
      clearTimeout(handle);
    };
  }, [userId, previewKey, baseKey, previewRetryToken, rotationAnchorMissing]);

  // Task 6: neue Kandidaten → Vorauswahl (unberührt) bzw. Auswahl einschränken.
  // Gleiche IDs behalten die alte Liste — der Schlüssel bleibt dann stehen.
  useEffect(() => {
    if (!recognizeCandidates) return;
    const { changes } = recognizeCandidates;
    setRecognizeSelected((prev) => {
      const next = recognizeTouched ? pruneSelection(prev, changes) : [...defaultSelection(changes)].sort();
      return next.join('\n') === prev.join('\n') ? prev : next;
    });
  }, [recognizeCandidates, recognizeTouched]);
  const changeRecognizeSelection = (next: Set<string>) => {
    setRecognizeTouched(true);
    setRecognizeSelected([...next].sort());
  };

  // Fund 3: gibt die frisch geladene Liste zurück (nicht nur über State), damit
  // der Formular-Reset nach dem Speichern SOFORT den neuen Stand nutzt.
  const fetchHoursChanges = async (): Promise<WorkingHoursChange[]> => {
    try {
      const response = await apiClient.get(`/admin/users/${userId}/working-hours-changes`);
      const list: WorkingHoursChange[] = Array.isArray(response.data) ? response.data : []; // #382
      setHoursChanges(list);
      setHistoryLoaded(true);
      return list;
    } catch {
      toast.error('Fehler beim Laden der Stundenhistorie');
      return hoursChanges;
    }
  };

  // Task 7: „ab … bis …" — das Ende ergibt sich aus dem jeweils nächsten
  // Eintrag (Vortag), der jüngste läuft „bis heute".
  const historyEndDates = useMemo(() => {
    const asc = [...hoursChanges].sort((a, b) => a.effective_from.localeCompare(b.effective_from));
    const map = new Map<string, string | null>();
    asc.forEach((c, idx) => {
      const next = asc[idx + 1];
      map.set(c.id, next ? dayBefore(next.effective_from) : null);
    });
    return map;
  }, [hoursChanges]);

  // Spec 12.1: [Löschen] nur an der JÜNGSTEN Zeile (die früheste bleibt damit
  // gesperrt, solange spätere existieren — I4; der Server prüft es weiter).
  const youngestId = useMemo(() => {
    let latest: WorkingHoursChange | null = null;
    for (const c of hoursChanges) {
      if (!latest || c.effective_from > latest.effective_from) latest = c;
    }
    return latest?.id ?? null;
  }, [hoursChanges]);

  // Spec 9.5/12.1 (F24): ob verkürzt wird und welche Optionen es gibt, steht
  // IMMER in der Vorschau des eingegebenen Datums — nie in der von Option 1,
  // sonst verschwände nach der Wahl von Option 1 der Rückweg zu Option 2. Nur
  // die Vorschau DIESER Eingabe zählt: die zweite Vorschau läuft ohne Debounce,
  // aus einer veralteten Antwort entstünde je Tastendruck eine Anfrage mit
  // altem Datum und neuer Eingabe.
  const isShortening = !previewLoading && previewFor === previewKey
    && !!preview && !preview.blocked_reason && !!preview.is_shortening;
  const losslessDate = isShortening ? (preview?.earliest_lossless_date ?? null) : null;
  const closedText = isShortening ? closedYearMessage(preview?.shortening_closed_years) : null;
  const useLossless = losslessDate !== null && shorteningOption === 'lossless';
  const needsReason = isShortening && !useLossless;
  // Task 6: Option 1 gilt erst ab einem Datum, an dem nichts verliert — ohne
  // Auswahl zum Anerkennen (die IDs gehören zum eingegebenen Datum).
  // #629: ab einem anderen Datum entsteht eine neue Zeile — dann wird die
  // korrigierte Zeile nicht ersetzt.
  const sentReplaceBody = useLossless && losslessDate !== correcting?.effective_from ? {} : replaceBody;
  // Die unverändert geladene Notiz gehört zur korrigierten Zeile: nie in eine neue
  // Zeile, und ein alter Grund weicht dem neuen (sonst stünden beide hintereinander).
  const noteUntouched = correcting !== null && formData.note === (correcting.note ?? '');
  const sentNote = noteUntouched && !sentReplaceBody.replace_change_id ? ''
    : noteUntouched && needsReason ? stripReasonPrefix(formData.note) : formData.note;
  const noteTooLong = needsReason && composedNoteTooLong(reason, sentNote);
  // Option 1 des Verkürzungs-Kastens beim Korrigieren: der Dialog darf dann nicht
  // „wird ersetzt“ behaupten.
  const correctionKeepsRow = correcting && !sentReplaceBody.replace_change_id && losslessDate
    ? `So bleibt die Zeile ab ${formatDate(correcting.effective_from)} stehen, und es entsteht eine neue Zeile ab ${
      formatDate(losslessDate)}. Um die Zeile selbst zu ersetzen, wählen Sie unten die rückwirkende Änderung.`
    : null;
  const losslessKey = useLossless
    ? JSON.stringify({ effective_from: losslessDate, ...scheduleBody, ...sentReplaceBody })
    : null;

  // Option 1: zweite Vorschau für `earliest_lossless_date` (ohne Debounce — der
  // Schlüssel ändert sich nur mit einer neuen Antwort oder einem Klick).
  useEffect(() => {
    if (!losslessKey) {
      setLosslessPreview(null);
      return;
    }
    setConfirmedRetroactive(false);
    setLosslessLoading(true);
    setLosslessError(null);
    let cancelled = false;
    apiClient
      .post(`/admin/users/${userId}/working-hours-changes/preview`, JSON.parse(losslessKey))
      .then((res) => {
        if (!cancelled) setLosslessPreview(res.data);
      })
      .catch((error) => {
        if (cancelled) return;
        setLosslessPreview(null);
        setLosslessError(getErrorMessage(error, 'Auswirkungen konnten nicht geprüft werden'));
      })
      .finally(() => {
        if (!cancelled) setLosslessLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [userId, losslessKey, previewRetryToken]);

  // Was gesendet wird und welche Vorschau die Auswirkungs-Box zeigt: bei
  // Option 1 das verlustfreie Datum und dessen Vorschau, sonst die Eingabe.
  const sentDate = useLossless && losslessDate ? losslessDate : formData.effective_from;
  const shown: WorkingHoursChangePreview | null = useLossless ? losslessPreview : preview;
  const shownLoading = useLossless ? losslessLoading : previewLoading;
  const shownError = useLossless ? losslessError : previewError;
  const isRetroactive = sentDate < todayIso();
  // Task 6: angerechnet wird die Auswahl nur mit dem eingegebenen Datum.
  const sentRecognizeBody: RecognizeEntriesBody = useLossless ? {} : recognizeBody;
  const sentRecognizeCount = sentRecognizeBody.recognize_entry_ids?.length ?? 0;

  // Release-Review 1.17.0: `blocked_reason` gilt für jedes Datum — der POST
  // weist unabhängig davon ab (Datum belegt, Blockfehler, …).
  const blockedReason = shown?.blocked_reason ?? null;
  const affectsBookedAbsences = !!shown && !blockedReason && shown.affected_absences > 0;
  // Spec 9.4/12.1: neu gekappte Einträge verlangen die Bestätigung — auch bei
  // Wirkungsdatum heute (Einträge von heute werden trotzdem neu gekappt).
  const affectsEntries = !!shown && !blockedReason && (shown.affected_time_entries ?? 0) > 0;
  // `round2` ist der Rundungs-, nicht der Gleichheitstest: 12,500000000000002 h
  // ist derselbe Saldo.
  const overtimeDelta = shown ? round2(shown.overtime_after - shown.overtime_before) : 0;
  const vacationDelta = shown ? round2(shown.vacation_days_after - shown.vacation_days_before) : 0;
  // Abschluss-Review #431, Fund 2: eine reine Saldo-/Urlaubswirkung (z. B. ein
  // wegfallender Wochentag ohne umgeschriebene Abwesenheits-Stunde) zählt mit.
  const entitlementChanged = !!shown && (shown.vacation_entitlement ?? []).some((e) => e.before !== e.after);
  const affectsBalance = !!shown && !blockedReason && (overtimeDelta !== 0 || vacationDelta !== 0 || entitlementChanged);
  // 9.4 ERGÄNZT die Auslöser aus 1.17.0/#431, nimmt keinen weg.
  const needsConfirmation = affectsEntries || affectsBookedAbsences || affectsBalance;
  // Review Task 19 (Fund 4): Option 1 sperrt „Speichern", bis ihre eigene
  // Vorschau da ist (`saveDisabled`). Ihr Datum ist mindestens heute, also hängt
  // die Box hier nicht an `isRetroactive` — ohne den letzten Ausdruck stünde der
  // gesperrte Knopf ohne „Prüfe Auswirkungen…" bzw. Fehler und „Erneut prüfen" da.
  const showImpactBox = isRetroactive || needsConfirmation || !!blockedReason
    || (useLossless && (shownLoading || !!shownError));

  // #431: Was der Admin eingegeben hat — als Snapshot. Im Block-Modus über
  // dieselbe Ableitung wie der Server (`deriveTargets`, 4.1).
  const inputSchedule: ScheduleSnapshot = inputRotation
    ? {
      weekly_hours: rotationMean(inputRotation),
      use_daily_schedule: true,
      day_hours: rotationDayMeans(inputRotation),
      work_days_per_week: rotationWorkDays(inputRotation),
      blocks: null,
      rotation: inputRotation,
      contract,
    }
    : formData.mode === 'blocks'
    ? {
      weekly_hours: derived.weeklyHours,
      use_daily_schedule: true,
      day_hours: derived.hours,
      work_days_per_week: derived.workDays || formData.work_days_per_week,
      blocks: formData.blocks,
      rotation: null,
      contract,
    }
    : {
      weekly_hours: formData.mode === 'days' ? daySum : formData.weekly_hours,
      use_daily_schedule: formData.mode === 'days',
      day_hours: dayValues,
      work_days_per_week: formData.mode === 'days'
        ? (plannedDays || formData.work_days_per_week)
        : formData.work_days_per_week,
      blocks: carriedBlocks,
      rotation: null,
      contract,
    };
  // Ohne Stundenzählung bleiben die Blöcke aus dem Vergleich (P24) — außer das
  // Altfenster wird ausdrücklich entfernt: das IST die Änderung (der Server
  // vergleicht Blöcke immer), sonst bliebe „Fenster entfernen" unspeicherbar.
  // Teil A (Review Focus 5): im Block-Modus ohne Stundenzählung bleiben die
  // Blöcke stehen und werden gesendet — dann zählen sie auch im Vergleich.
  const compareBlocks = formTrackHours || removeLegacy || formData.mode === 'blocks';
  const snapshotUnchanged =
    comparableSnapshot(inputSchedule, compareBlocks) === comparableSnapshot(baselineSchedule, compareBlocks);
  // Beim Korrigieren zählt auch eine geänderte Notiz (die Ausgangszeile lädt sie leer).
  const nothingToSave = snapshotUnchanged
    && (!correcting || formData.note === (correcting.is_baseline ? '' : correcting.note ?? ''));

  // Rückwirkend: Vorschau muss da und bestätigt sein. Ab heute sperrt ein
  // positiver Befund — und das Laden: bis die Vorschau zur NEUEN Eingabe da
  // ist, gilt noch die alte, und ein Enter direkt nach der Eingabe umginge
  // sonst den Pflicht-Haken (9.4/12.1, der Server prüft ihn nicht). Fällt die
  // Vorschau aus (Netzwerk, 5xx), endet das Laden und das Anlegen einer
  // normalen zukunftsdatierten Änderung bleibt möglich.
  const saveDisabled =
    submitting ||
    !!blockedReason ||
    !!blocksError ||
    entitlementInvalid ||
    nothingToSave ||
    // Option 1 erst mit ihrer eigenen Vorschau (auch wenn deren Datum heute ist).
    (useLossless && (shownLoading || !shown)) ||
    // P15/P26/11.4: Option 2 nur mit allen Pflichtangaben (abgeschlossene Jahre
    // sperren seit 2026-11-02 nicht mehr, s. `closedYearMessage`).
    (needsReason && !reasonComplete(reason)) ||
    noteTooLong ||
    (isRetroactive && (shownLoading || !shown || !confirmedRetroactive)) ||
    (!isRetroactive && (shownLoading || (needsConfirmation && !confirmedRetroactive)));

  // Plan 2026-11-21 (Task 5, Spec Teil 1): gilt die heutige Arbeitszeit erst
  // nach dem ersten Arbeitstag, ohne dass es dazwischen eine echte Änderung
  // gibt, bietet der Dialog an, sie ab dem ersten Arbeitstag gelten zu lassen.
  const rawStartHint = historyLoaded && !correcting
    ? firstWorkDayHint(firstWorkDay, hoursChanges, formData.effective_from, propsSchedule, todayIso())
    : null;
  // Fall B ersetzt das Formular durch den gespeicherten Vertrag. Steht im
  // Formular schon etwas anderes (eigene Eingaben, Entwurf aus der
  // Teamübersicht), bliebe das still verloren → dann kein Hinweis.
  const startHint = rawStartHint?.source
    && comparableSnapshot(inputSchedule, compareBlocks)
      !== comparableSnapshot(scheduleFromChange(rawStartHint.source, propsSchedule), compareBlocks)
    ? null
    : rawStartHint;
  const applyStartHint = () => {
    if (!startHint) return;
    const { applyFrom, source } = startHint;
    if (!source) {
      // Fall A: das Formular bleibt, nur das Wirkungsdatum rückt vor.
      setFormData((prev) => ({ ...prev, effective_from: applyFrom }));
      return;
    }
    // Fall B: der Vertrag der gespeicherten Zeile — samt ihren fünf
    // Vertragsfeldern, sonst folgten sie dem Stand am ersten Arbeitstag.
    const sourceSchedule = scheduleFromChange(source, propsSchedule);
    setFormData({ ...formFromSnapshot(sourceSchedule, applyFrom), contract_edits: { ...sourceSchedule.contract } });
  };

  const setDayHours = (key: DayFieldKey, value: string) => {
    setFormData((prev) => ({ ...prev, [key]: parseHours(value) }));
  };

  // Fund 3: Formular aus dem frisch geladenen Verlauf, nicht aus den Props —
  // sonst spränge es auf den ALTEN Stand zurück, obwohl der Verlauf darunter
  // schon den neuen zeigt. Nach dem Speichern UND nach dem Löschen.
  const loadForm = (form: FormState, row: WorkingHoursChange | null) => {
    setCorrecting(row);
    setFormData(form);
    setPreview(null);
    setConfirmedRetroactive(false);
    setReason(EMPTY_REASON);
    setShorteningOption('lossless');
    setRecognizeCandidates(null);
    setRecognizeSelected([]);
    setRecognizeTouched(false);
  };
  const resetFormTo = (freshChanges: WorkingHoursChange[]) => {
    loadForm(formFromSnapshot(scheduleAt(freshChanges, todayIso(), propsSchedule), todayIso()), null);
  };
  // #629: „Korrigieren" an einer Verlaufszeile — ihr Vertrag samt Notiz ins
  // Formular; der Fokus geht nach oben an dessen Überschrift.
  const startCorrection = (row: WorkingHoursChange) => {
    setDeleting(null);
    const snapshot = scheduleFromChange(row, propsSchedule);
    loadForm({
      ...formFromSnapshot(snapshot, row.effective_from),
      // Blöcke auch ohne Stundenzählung: das Speichern ersetzt die Zeile, im Modus
      // „Nach Tagen“ wären sie danach weg (im Wechsel regelt es formFromSnapshot).
      ...(!snapshot.rotation && snapshot.blocks && hasNewBlocks(snapshot.blocks)
        ? { mode: 'blocks' as const, blocks: snapshot.blocks } : {}),
      // Die Ausgangszeile wird durch die Korrektur eine echte Zeile.
      note: row.is_baseline ? '' : row.note ?? '',
    }, row);
    formHeadingRef.current?.focus();
  };
  const cancelCorrection = () => {
    resetFormTo(hoursChanges);
    formHeadingRef.current?.focus();
  };

  const handleAddHoursChange = async (e: React.FormEvent) => {
    e.preventDefault();
    if (saveDisabled) return;
    setSubmitting(true);
    try {
      const res = await apiClient.post(`/admin/users/${userId}/working-hours-changes`, {
        effective_from: sentDate,
        note: sentNote,
        ...scheduleBody,
        ...sentReplaceBody,
        ...sentRecognizeBody,
        ...(needsReason ? reasonPayload(reason) : {}),
      });
      // Review Task 20: ein offenes Lösch-Panel ist ab jetzt veraltet — seine
      // Zeile ist evtl. nicht mehr die jüngste (12.1), und sein `reset_body`
      // läge womöglich hinter der gerade gespeicherten Änderung und
      // überschriebe deren Vertrag (F07, P25). Neu öffnen lädt eine frische
      // `delete-preview`.
      setDeleting(null);
      const freshChanges = await fetchHoursChanges();
      onChanged();
      resetFormTo(freshChanges);
      const created: {
        adjusted_time_entries?: number; skipped_time_entries?: number; adjusted_absences?: number;
        warning?: string | null; vacation_minimum_warnings?: unknown;
      } = res.data ?? {};
      toast.success(savedMessage(created));
      showResponseWarning(toast, created);
      showVacationMinimumWarnings(toast, created); // R2-D-01
    } catch (error: unknown) {
      toast.error(getErrorMessage(error, 'Fehler beim Speichern'));
    } finally {
      setSubmitting(false);
    }
  };

  // Fund 3 wie nach dem Speichern: das Formular zieht auf den frisch
  // geladenen Stand nach — sonst stünde der gelöschte (bzw. zurückgesetzte)
  // Wert als neue Änderung gegen den wieder gültigen Stand im Formular. Die
  // Vorschau wird neu geholt: der Server-Stand hinter ihr hat sich geändert.
  //
  // Review Task 20: der Fokus geht an die Überschrift „Verlauf" — die Zeile ist
  // weg bzw. nicht mehr die jüngste, die Überschrift steht immer. Gesetzt wird
  // er VOR dem Abbau des Panels: fiele der fokussierte Knopf mit dem Panel aus
  // dem Dokument, landete der Fokus auf `body` (bzw. holte focus-trap ihn an
  // den Anfang des Dialogs).
  const finishDelete = async () => {
    historyHeadingRef.current?.focus();
    setDeleting(null);
    const freshChanges = await fetchHoursChanges();
    onChanged();
    resetFormTo(freshChanges);
    setPreviewRetryToken((t) => t + 1);
  };

  // Abbrechen (Knopf oder Escape): zurück an den Papierkorb, der das Panel
  // geöffnet hat — ebenfalls vor dem Abbau des Panels.
  const cancelDelete = () => {
    trashRef.current?.focus();
    setDeleting(null);
  };

  // Ein zukunftsdatierter Wechsel liefert oft „12:30 → 12:30" — korrekt (der
  // Saldo-Stichtag #313 liegt vor dem Wirkungsfenster), darf aber nicht als
  // „keine Auswirkung" gelesen werden, während Abwesenheiten umgeschrieben werden.
  // Nur dann: seit 9.4 öffnen auch neu gekappte Einträge (oder ein
  // `blocked_reason`) den Kasten — ohne umgeschriebene Abwesenheit widerspräche
  // der Satz der Zeile „0 Abwesenheit(en) betroffen." direkt darüber.
  const balanceUnchangedAhead =
    !!shown && !isRetroactive && affectsBookedAbsences && overtimeDelta === 0 && vacationDelta === 0;
  const displayBlocksLine = blocksLine(displaySchedule.blocks, displaySchedule.contract.track_hours);
  // Review Focus 5: Block-Modus bei abgewählter Stundenzählung — die Blöcke
  // bleiben, wirken aber nicht.
  const inertBlocksLine = formData.mode === 'blocks' && !formTrackHours
    ? blocksLine(formData.blocks, false)
    : null;
  const planNotices = preview?.block_break_notices ?? [];

  // #613: Einschalten übernimmt die bisherige Woche in alle Zykluswochen,
  // Ausschalten behält Woche 1 als feste Woche.
  const toggleRotation = (on: boolean) => {
    setFormData((prev) => {
      if (on) {
        const week = { hours: DAY_FIELDS.map((f) => prev[f.key]), blocks: prev.blocks };
        return {
          ...prev,
          rotation: { anchor: null, weeks: [week, cloneRotationWeek(week)] },
        };
      }
      return { ...prev, ...fixedWeekFromRotation(prev), rotation: null };
    });
  };
  // Moduswechsel: „Gleichmäßig" kennt keinen Wechsel und übernimmt Woche 1
  // (Review N2, wie Ausschalten); von Blöcken nach Tagen übernimmt eine Woche
  // die aus ihren Blöcken abgeleiteten Stunden NUR, wenn sie Blöcke trägt —
  // sonst behält sie ihre Stunden (Review M1).
  const changeMode = (value: Mode) => {
    setFormData((prev) => {
      if (!prev.rotation || value === prev.mode) return { ...prev, mode: value };
      if (value === 'even') {
        const fixed = fixedWeekFromRotation(prev);
        const hours = DAY_FIELDS.map((f) => (fixed[f.key] ?? 0) as number);
        const days = hours.filter((h) => h > 0).length;
        return {
          ...prev, ...fixed, mode: value, rotation: null,
          weekly_hours: round2(hours.reduce((a, b) => a + b, 0)),
          work_days_per_week: days || prev.work_days_per_week,
        };
      }
      const weeks = value === 'days' && prev.mode === 'blocks'
        ? prev.rotation.weeks.map((w) => (w.blocks.some((d) => blocksOf(d).length > 0)
          ? { ...w, hours: deriveTargets(w.blocks).hours.map(round2) }
          : w))
        : prev.rotation.weeks;
      return { ...prev, mode: value, rotation: { ...prev.rotation, weeks } };
    });
  };
  const today = todayIso();
  const displayRotationWeek = displaySchedule.rotation
    ? rotationWeekOf(displaySchedule.rotation.anchor, displaySchedule.rotation.weeks.length, today)
    : null;

  return (
    <>
      {/* user-09: kein Schließen per Klick auf den Hintergrund — ein Fehlklick
          verwarf Blockplan, Verkürzungsgrund und Notiz ohne Rückfrage. */}
      <div
        data-testid="wh-backdrop"
        className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
      >
        <DialogFocusTrap
          focusTrapOptions={{
            allowOutsideClick: true,
            escapeDeactivates: true,
            onDeactivate: onClose,
          }}
        >
          {/* P1.6/P2.1: DialogFocusTrap macht diesen Container fokussierbar
              (tabIndex=-1) — ein Klick auf den Text einer Option im Kasten
              „Verkürzung" lässt den Fokus im Dialog, statt auf <main> zu springen. */}
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="hours-modal-title"
            className="bg-white rounded-xl shadow-xl max-w-3xl w-full max-h-[90vh] overflow-y-auto"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="sticky top-0 z-10 bg-white border-b border-gray-200 px-4 sm:px-6 py-4 flex items-start justify-between gap-3">
              <div className="min-w-0 break-words">
                <h2 id="hours-modal-title" className="text-xl sm:text-2xl font-bold text-gray-900">
                  Arbeitszeit &amp; Wochenstunden
                </h2>
                <p className="text-sm text-gray-600 mt-1">
                  {userName} • Aktuell: {describeSchedule(displaySchedule)}
                </p>
                {displayBlocksLine && <p className="text-sm text-gray-600">{displayBlocksLine}</p>}
                {displaySchedule.rotation && (
                  <RotationWeeksList
                    rotation={displaySchedule.rotation}
                    currentWeek={displayRotationWeek}
                    label="Wochen des Wechsels (aktuell)"
                    unit={displaySchedule.contract.use_fixed_monthly_target && displaySchedule.contract.track_hours ? 'h geplant' : 'h'}
                    className="text-sm text-gray-600 mt-1"
                  />
                )}
              </div>
              <button
                onClick={onClose}
                className="shrink-0 text-gray-500 hover:text-gray-700"
                aria-label={`Arbeitszeit & Wochenstunden für ${userName} schließen`}
              >
                <X size={24} />
              </button>
            </div>

            <div className="p-4 sm:p-6">
              <div className="bg-blue-50 border border-blue-200 rounded-lg p-3 sm:p-4 mb-6">
                <h3
                  ref={formHeadingRef}
                  tabIndex={-1}
                  className="font-semibold text-blue-900 mb-3 focus:outline-none"
                >
                  {correcting ? `Änderung ab ${formatDate(correcting.effective_from)} korrigieren` : 'Neue Änderung'}
                </h3>
                {correcting && (
                  <div className="flex flex-col sm:flex-row sm:items-start gap-3 bg-white border border-amber-300 rounded-lg p-3 mb-3">
                    <p className="flex-1 text-sm text-gray-800">
                      Sie bearbeiten eine gespeicherte Zeile des Verlaufs.{' '}
                      {correctionKeepsRow ? (
                        <strong>{correctionKeepsRow}</strong>
                      ) : (
                        <>
                          Beim Speichern wird sie ersetzt; der bisherige Stand bleibt im Änderungsprotokoll. Soll die
                          Arbeitszeit ab einem anderen Datum gelten, legen Sie stattdessen eine neue Änderung an.
                        </>
                      )}
                    </p>
                    <button
                      type="button"
                      onClick={cancelCorrection}
                      className="shrink-0 px-3 py-2 text-sm font-medium border border-primary text-primary rounded-lg hover:bg-blue-50"
                    >
                      Korrektur abbrechen
                    </button>
                  </div>
                )}
                <form onSubmit={handleAddHoursChange} className="space-y-3">
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    <div>
                      <div className="flex items-center gap-1 mb-1">
                        <label htmlFor="wh-effective-from" className="block text-sm font-medium text-gray-700">
                          Gültig ab
                        </label>
                        <HandbookHint hintId="wh-effective-date" />
                      </div>
                      <input
                        id="wh-effective-from"
                        type="date"
                        value={formData.effective_from}
                        onChange={(e) => setFormData({ ...formData, effective_from: e.target.value })}
                        required
                        disabled={!!correcting}
                        className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary disabled:bg-gray-100"
                      />
                    </div>
                    <div className="md:col-span-2">
                      <label htmlFor="wh-note" className="block text-sm font-medium text-gray-700 mb-1">
                        Notiz (optional)
                      </label>
                      <input
                        id="wh-note"
                        type="text"
                        maxLength={NOTE_MAX_LENGTH}
                        value={formData.note}
                        onChange={(e) => setFormData({ ...formData, note: e.target.value })}
                        placeholder="z.B. Teilzeitänderung"
                        className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                      />
                    </div>
                  </div>

                  {startHint && (
                    <div className="flex flex-col sm:flex-row sm:items-start gap-3 bg-white border border-amber-300 rounded-lg p-3">
                      <Info size={18} className="shrink-0 text-amber-700 mt-0.5" aria-hidden="true" />
                      <div className="flex flex-1 items-start gap-1">
                        <p className="text-sm text-gray-800">
                          {firstWorkDayHintText(
                            startHint.applyFrom, startHint.until, describeSchedule(startHint.startSchedule),
                          )}
                        </p>
                        <HandbookHint hintId="wh-first-work-day" align="end" />
                      </div>
                      <button
                        type="button"
                        onClick={applyStartHint}
                        className="shrink-0 px-3 py-2 text-sm font-medium border border-primary text-primary rounded-lg hover:bg-blue-50"
                      >
                        {firstWorkDayHintButton(startHint.applyFrom)}
                      </button>
                    </div>
                  )}

                  {/* #431: Modus-Umschalter. Der Wechsel selbst ist eine
                      Vertragsänderung mit Wirkungsdatum. Spec 12.1/P24: den
                      Block-Modus gibt es nur mit Stundenzählung. */}
                  <fieldset className="border border-blue-200 rounded-lg p-3 bg-white min-w-0">
                    <legend className="px-1 text-sm font-medium text-gray-700">Ab diesem Datum gilt</legend>
                    <div className="flex flex-wrap gap-x-4 gap-y-2 mb-3">
                      {([
                        ['even', 'Gleichmäßig'],
                        ['days', 'Nach Tagen'],
                        // Review Focus 5: bleibt angeboten, solange der Block-Modus
                        // gewählt ist — das Abwählen der Stundenzählung wirft die
                        // Blöcke nicht weg.
                        ...(formTrackHours || formData.mode === 'blocks' ? [['blocks', 'Nach Arbeitsblöcken']] : []),
                      ] as [Mode, string][]).map(([value, label]) => (
                        <label key={value} className="flex items-center gap-2 text-sm text-gray-800 cursor-pointer">
                          <input
                            type="radio"
                            name="wh-mode"
                            checked={formData.mode === value}
                            onChange={() => changeMode(value)}
                            className="w-4 h-4 text-primary border-gray-300 focus:ring-primary"
                          />
                          {label}
                        </label>
                      ))}
                      {(formTrackHours || formData.mode === 'blocks') && <HandbookHint hintId="work-blocks" />}
                    </div>

                    {formData.mode !== 'even' && (
                      <label className="flex items-center gap-2 mb-3 text-sm font-medium text-gray-800 cursor-pointer">
                        <input
                          id="wh-rotation"
                          type="checkbox"
                          checked={!!rotationForm}
                          onChange={(e) => toggleRotation(e.target.checked)}
                          className="w-4 h-4 text-primary border-gray-300 rounded-sm focus:ring-primary"
                        />
                        {ROTATION_TOGGLE_LABEL}
                      </label>
                    )}

                    {rotationForm && formData.mode !== 'even' ? (
                      <RotationEditor
                        mode={formData.mode}
                        value={rotationForm}
                        onChange={(rotation) => setFormData((prev) => ({ ...prev, rotation }))}
                        effectiveFrom={formData.effective_from}
                        plannedPresence={plannedPresence}
                      />
                    ) : formData.mode === 'blocks' ? (
                      <WorkBlocksEditor
                        value={formData.blocks}
                        onChange={(blocks) => setFormData((prev) => ({ ...prev, blocks }))}
                        idPrefix="wh-blocks"
                        plannedPresence={plannedPresence}
                      />
                    ) : formData.mode === 'days' ? (
                      // Handy: zwei Spalten statt fünf gequetschter Felder.
                      <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                        {DAY_FIELDS.map((f) => (
                          <div key={f.key}>
                            <label htmlFor={`wh-${f.key}`} className="block text-xs font-medium text-gray-600 mb-1">
                              {f.label}
                            </label>
                            <input
                              id={`wh-${f.key}`}
                              type="number"
                              // Fund C (#431): Viertelstunden wie im Anlegeformular.
                              step="0.25"
                              min="0"
                              max="24"
                              value={formData[f.key]}
                              onChange={(e) => setDayHours(f.key, e.target.value)}
                              className="w-full px-2 py-1 text-center border border-gray-300 rounded-sm focus:ring-2 focus:ring-primary text-sm"
                            />
                          </div>
                        ))}
                        {/* Die Wochensumme rechnet der Server aus denselben
                            Werten (`check_mode`) — hier in derselben Schreibweise. */}
                        <p className="col-span-full text-sm text-gray-700 mt-1">
                          → {deHoursExact(daySum)} h/Woche · {plannedDays}{' '}
                          {plannedDays === 1 ? 'Arbeitstag' : 'Arbeitstage'}
                        </p>
                      </div>
                    ) : (
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                        <div>
                          <label htmlFor="wh-weekly-hours" className="block text-sm font-medium text-gray-700 mb-1">
                            Wochenstunden
                          </label>
                          <input
                            id="wh-weekly-hours"
                            type="number"
                            // Fund C: derselbe Schritt wie bei den Tagesfeldern.
                            step="0.25"
                            value={formData.weekly_hours}
                            onChange={(e) => setFormData({ ...formData, weekly_hours: parseHours(e.target.value) })}
                            required
                            min="0"
                            max="60"
                            className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                          />
                        </div>
                        <div>
                          <label htmlFor="wh-work-days" className="block text-sm font-medium text-gray-700 mb-1">
                            Arbeitstage pro Woche
                          </label>
                          <input
                            id="wh-work-days"
                            type="number"
                            step="1"
                            min="1"
                            max="7"
                            value={formData.work_days_per_week}
                            onChange={(e) => setFormData({
                              ...formData,
                              work_days_per_week: Math.round(parseHours(e.target.value)),
                            })}
                            required
                            className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                          />
                        </div>
                      </div>
                    )}
                    {inertBlocksLine && <p className="mt-2 text-sm text-gray-600 break-words">{inertBlocksLine}</p>}
                  </fieldset>

                  {/* Teil A (Task 13): Vertragsfelder mit demselben Wirkungsdatum. */}
                  <fieldset className="border border-blue-200 rounded-lg p-3 bg-white min-w-0">
                    <legend className="px-1 text-sm font-medium text-gray-700">Urlaub und Abrechnung</legend>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      <ContractTermsFields
                        value={contract}
                        onChange={setContract}
                        mode="change"
                        suggestion={shownSuggestion}
                        idPrefix="wh-"
                        weeklyHours={inputSchedule.weekly_hours}
                      />
                    </div>
                    {entitlementInvalid && (
                      <p role="alert" className="mt-2 text-sm font-medium text-red-700">{ENTITLEMENT_INVALID}</p>
                    )}
                  </fieldset>

                  {/* Spec 4.4: Altfenster — Aktionen „umwandeln" / „entfernen". */}
                  {baselineLegacy && formData.mode !== 'blocks' && (
                    <div
                      role="group"
                      aria-labelledby="wh-legacy-title"
                      className="rounded-lg border border-gray-300 bg-gray-50 p-3 text-sm break-words"
                    >
                      <p id="wh-legacy-title" className="font-medium text-gray-800">{LEGACY_BOX_TITLE}</p>
                      <p className="text-gray-700 mt-1">{formatBlocksText(baselineSchedule.blocks)}</p>
                      {/* Ohne Stundenzählung kappt das Fenster nichts
                          (`work_window_service`: track_hours_off) — wie die
                          Kopfzeile „ohne Wirkung", nie „kappt". */}
                      <p className="text-gray-600 mt-1">
                        {/* Review M2: im Wechsel nach Tagen gilt das Fenster nicht weiter (Server 422). */}
                        {rotationForm && !formData.remove_legacy_window
                          ? ROTATION_LEGACY_WINDOW_DETAIL
                          : formData.remove_legacy_window
                          ? formTrackHours
                            ? `Das Fenster wird ab ${formatDate(sentDate)} entfernt; danach wird nicht mehr gekappt.`
                            : `Das Fenster wird ab ${formatDate(sentDate)} entfernt.`
                          : formTrackHours
                            ? 'Bleibt mit dieser Änderung bestehen: kappt die erfasste Zeit, ändert das Tagessoll nicht.'
                            : 'Bleibt mit dieser Änderung bestehen, ohne Wirkung (keine Stundenzählung): kappt nichts, ändert das Tagessoll nicht.'}
                      </p>
                      <div className="mt-2 flex flex-wrap gap-2">
                        {formTrackHours && (
                          <button
                            type="button"
                            onClick={() => setFormData((prev) => {
                              const blocks = legacyToEditable(baselineSchedule.blocks ?? emptyWeek());
                              return {
                                ...prev,
                                mode: 'blocks',
                                blocks,
                                remove_legacy_window: false,
                                // Review M2: im Wechsel in ALLE Wochen.
                                rotation: prev.rotation
                                  ? { ...prev.rotation, weeks: prev.rotation.weeks.map((w) => ({ ...w, blocks: legacyToEditable(baselineSchedule.blocks ?? emptyWeek()) })) }
                                  : null,
                              };
                            })}
                            className="px-3 py-1 rounded-lg border border-gray-300 bg-white text-gray-800 hover:bg-gray-100"
                          >
                            In Arbeitszeit-Blöcke umwandeln
                          </button>
                        )}
                        <button
                          type="button"
                          aria-pressed={formData.remove_legacy_window}
                          onClick={() => setFormData((prev) => ({ ...prev, remove_legacy_window: !prev.remove_legacy_window }))}
                          className="px-3 py-1 rounded-lg border border-gray-300 bg-white text-gray-800 hover:bg-gray-100"
                        >
                          {formData.remove_legacy_window ? 'Fenster behalten' : 'Fenster entfernen'}
                        </button>
                      </div>
                    </div>
                  )}

                  {/* P24: Moduswechsel weg von Blöcken — vor dem Speichern nennen
                      (bei track_hours=false bei JEDER Änderung, der Block-Modus
                      wird dort nicht angeboten). */}
                  {baselineNewBlocks && formData.mode !== 'blocks' && !snapshotUnchanged && (
                    <p className="text-sm font-medium text-amber-800">
                      {/* Gesendetes Datum: bei Option 1 des Verkürzungs-Kastens das verlustfreie. */}
                      {modeSwitchHint(formatDate(sentDate))}
                    </p>
                  )}

                  {/* Spec 12.1: Rechtshinweise fest unter dem Editor. */}
                  <div className="space-y-1 text-xs text-gray-600">
                    <p className="flex gap-1"><Info size={14} className="shrink-0 mt-0.5" aria-hidden="true" />{LEGAL_HINT}</p>
                    <p className="flex gap-1"><Info size={14} className="shrink-0 mt-0.5" aria-hidden="true" />{JARBSCHG_HINT}</p>
                  </div>

                  {/* P9: Plan-Hinweise aus der Vorschau — nicht blockierend. */}
                  {planNotices.length > 0 && (
                    <ul aria-label="Hinweise zum Plan" className="list-disc pl-5 text-sm text-blue-900 space-y-0.5 break-words">
                      {planNotices.map((n) => <li key={n}>{n}</li>)}
                    </ul>
                  )}

                  {/* Plan 2026-11-21 Task 6: vor der Verkürzungswahl — sind alle
                      Verluste anerkannt, entfällt sie. Die Liste kommt aus der
                      Vorschau der EINGEGEBENEN Eingabe (auch bei Option 1). */}
                  {showRecognizeList && candidateChanges && (
                    <RecognizeEntriesList
                      changes={candidateChanges}
                      selected={new Set(recognizeIds)}
                      onChange={changeRecognizeSelection}
                      disabled={useLossless}
                      creditReductions={candidateReductions}
                    />
                  )}

                  {/* Spec 12.1: vor der Box, damit der Haken das letzte Element vor „Speichern" bleibt. */}
                  {isShortening && preview && (
                    <ShorteningChoice
                      preview={preview}
                      losslessText={losslessLabel(preview, todayIso())}
                      retroText={retroLabel(formData.effective_from)}
                      option={useLossless ? 'lossless' : 'retro'}
                      onOptionChange={(o) => {
                        setShorteningOption(o);
                        setConfirmedRetroactive(false);
                      }}
                      closedText={closedText}
                      reason={reason}
                      onReasonChange={setReason}
                      idPrefix="wh-short"
                    />
                  )}
                  {noteTooLong && (
                    <p role="alert" className="text-sm font-medium text-red-700">{NOTE_TOO_LONG}</p>
                  )}

                  {/* Auswirkungs-Box: VOR dem Speichern zeigen, was die Änderung
                      anfasst, plus Blockade-Grund bzw. Bestätigungspflicht. */}
                  {showImpactBox && (
                    <div
                      role="status"
                      className={`rounded-lg border p-3 text-sm min-w-0 ${
                        blockedReason || shownError ? 'bg-red-50 border-red-300' : 'bg-amber-50 border-amber-300'
                      }`}
                    >
                      {shownLoading ? (
                        <p className="text-gray-600">Prüfe Auswirkungen…</p>
                      ) : shown ? (
                        <>
                          {/* Fund A (#431): `blockedReason` entscheidet die
                              Überschrift vor allen anderen Gründen — gespeichert
                              wird dann ohnehin nichts. */}
                          <p className="font-semibold text-amber-900">
                            {blockedReason
                              ? 'Änderung nicht möglich'
                              : isRetroactive
                                ? 'Rückwirkende Änderung'
                                : affectsEntries
                                  ? 'Betrifft bereits erfasste Zeiteinträge'
                                  : affectsBookedAbsences
                                    ? 'Betrifft bereits gebuchte Abwesenheiten'
                                    : 'Ändert Überstunden oder Urlaubsverbrauch'}:{' '}
                            {formatDate(shown.period_start)} – {formatDate(shown.period_end)}
                          </p>
                          {!blockedReason && <WhImpactBox preview={shown} plannedPresence={plannedPresence} />}
                          {balanceUnchangedAhead && (
                            <p className="text-amber-800 mt-1">
                              Saldo und Urlaub stehen auf dem Stand von heute — die Änderung
                              wirkt erst ab dem {formatDate(sentDate)}. Die oben
                              genannten Abwesenheiten werden trotzdem umgeschrieben.
                            </p>
                          )}
                          {shown.closed_year_warning && (
                            <p className="text-amber-900 font-medium mt-1">{shown.closed_year_warning}</p>
                          )}
                          {blockedReason ? (
                            <p className="text-red-700 font-medium mt-2">{blockedReason}</p>
                          ) : (
                            <label className="flex items-center gap-2 mt-2 text-amber-900 cursor-pointer">
                              <input
                                type="checkbox"
                                checked={confirmedRetroactive}
                                onChange={(e) => setConfirmedRetroactive(e.target.checked)}
                                className="w-4 h-4 shrink-0 text-amber-700 border-gray-300 rounded-sm focus:ring-amber-500"
                              />
                              Ich habe die Auswirkungen geprüft und möchte speichern
                            </label>
                          )}
                        </>
                      ) : shownError ? (
                        <>
                          <p className="text-red-700 font-medium">{shownError}</p>
                          <button
                            type="button"
                            onClick={() => setPreviewRetryToken((t) => t + 1)}
                            className="mt-2 text-sm font-medium text-red-700 underline hover:no-underline"
                          >
                            Erneut prüfen
                          </button>
                        </>
                      ) : null}
                    </div>
                  )}

                  {/* Ein gesperrter Knopf ohne Begründung ist genau der Fund-4-Fehler —
                      der häufigste Grund ist der frisch geöffnete, vorbefüllte Dialog. */}
                  {nothingToSave && !blockedReason && (
                    <p className="text-sm text-gray-600">
                      Noch nichts zu speichern — die Eingabe entspricht dem Stand, der
                      am {formatDate(formData.effective_from)} ohnehin gilt.
                    </p>
                  )}

                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={onClose}
                      className="flex-1 px-4 py-2 rounded-lg border border-gray-300 text-gray-700 hover:bg-gray-50"
                    >
                      Abbrechen
                    </button>
                    <button
                      type="submit"
                      disabled={saveDisabled}
                      className="flex-1 bg-primary hover:bg-primary-dark text-white px-4 py-2 rounded-lg flex items-center justify-center space-x-2 transition disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      <Save size={18} />
                      <span>{saveButtonLabel(sentRecognizeCount)}</span>
                    </button>
                  </div>
                </form>
              </div>

              <div>
                <div className="flex items-center gap-1 mb-3">
                  <h3
                    ref={historyHeadingRef}
                    tabIndex={-1}
                    className="font-semibold text-gray-900 focus:outline-none"
                  >
                    Verlauf
                  </h3>
                  <HandbookHint hintId="wh-history" />
                </div>
                {/* Spec 12.1: das Panel gehört immer zur jüngsten Zeile. */}
                {deleting && deleting.id === youngestId && (
                  <WhDeletePanel
                    key={deleting.id}
                    userId={userId}
                    change={deleting}
                    onCancel={cancelDelete}
                    onDone={finishDelete}
                    // F051: nach dem Löschen gilt der Vertrag der Vorgängerzeile.
                    plannedPresence={(() => {
                      const after = scheduleAt(
                        hoursChanges.filter((c) => c.id !== deleting.id), deleting.effective_from, propsSchedule,
                      ).contract;
                      return after.use_fixed_monthly_target && after.track_hours;
                    })()}
                  />
                )}
                {hoursChanges.length === 0 ? (
                  <p className="text-gray-500 text-center py-8">Keine Änderungen vorhanden</p>
                ) : (
                  <div className="space-y-3">
                    {hoursChanges.map((change) => {
                      const end = historyEndDates.get(change.id);
                      const rowSchedule = scheduleFromChange(change, propsSchedule);
                      const rowBlocks = blocksLine(rowSchedule.blocks, rowSchedule.contract.track_hours);
                      const rowContract = contractParts(change);
                      const rowHint = entitlementHint(hoursChanges, change);
                      return (
                        <div
                          key={change.id}
                          className="bg-gray-50 border border-gray-200 rounded-lg p-3 sm:p-4 flex items-start justify-between gap-3"
                        >
                          <div className="min-w-0 break-words">
                            <p className="font-medium text-gray-900">
                              Ab {formatDate(change.effective_from)} bis {end ? formatDate(end) : 'heute'}:{' '}
                              {describeSchedule(rowSchedule)}
                            </p>
                            {rowBlocks && <p className="text-sm text-gray-700 mt-1">{rowBlocks}</p>}
                            {rowSchedule.rotation && (
                              <RotationWeeksList
                                rotation={rowSchedule.rotation}
                                // Markiert nur, wenn die Zeile heute gilt.
                                currentWeek={change.effective_from <= today && (!end || end >= today)
                                  ? rotationWeekOf(rowSchedule.rotation.anchor, rowSchedule.rotation.weeks.length, today)
                                  : null}
                                label="Wochen des Wechsels im Verlauf"
                                unit={rowSchedule.contract.use_fixed_monthly_target && rowSchedule.contract.track_hours ? 'h geplant' : 'h'}
                                className="text-sm text-gray-700 mt-1"
                              />
                            )}
                            {rowContract.length > 0 && (
                              <p className="text-sm text-gray-700 mt-1">
                                {rowContract.map((part, i) => (
                                  <Fragment key={part}>{i > 0 && ' · '}<span>{part}</span></Fragment>
                                ))}
                              </p>
                            )}
                            {rowHint && (
                              <p className="text-sm text-amber-800 bg-amber-50 border border-amber-300 rounded-sm px-2 py-1 mt-2">
                                {rowHint}
                              </p>
                            )}
                            {change.note && <p className="text-sm text-gray-600 mt-1">{change.note}</p>}
                            <p className="text-xs text-gray-500 mt-1">
                              Erstellt: {new Date(change.created_at).toLocaleDateString('de-DE', {
                                day: '2-digit',
                                month: '2-digit',
                                year: 'numeric',
                                hour: '2-digit',
                                minute: '2-digit',
                              })}
                            </p>
                          </div>
                          <div className="shrink-0 flex items-start gap-3">
                            <button
                              type="button"
                              onClick={() => startCorrection(change)}
                              aria-label={`Änderung ab ${formatDate(change.effective_from)} korrigieren`}
                              className="min-h-6 text-sm font-medium text-blue-700 underline hover:no-underline"
                            >
                              Korrigieren
                            </button>
                            {change.id === youngestId && (
                              <button
                                ref={trashRef}
                                type="button"
                                onClick={() => setDeleting(change)}
                                className="text-red-600 hover:text-red-800"
                                title="Löschen"
                              >
                                <Trash2 size={18} />
                              </button>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="mt-6 p-4 bg-yellow-50 border border-yellow-200 rounded-lg">
                <p className="text-sm text-yellow-800">
                  <strong>Hinweis:</strong> Die Berechnungen von Soll-Stunden berücksichtigen automatisch die
                  historischen Werte — bei „Gleichmäßig", „Nach Tagen" <strong>und</strong> „Nach
                  Arbeitsblöcken", auch über einen Moduswechsel hinweg. Bei „Nach Arbeitsblöcken" ist das
                  Tagessoll die Gesamtzeit der Blöcke minus der Pause innerhalb der Blöcke; erfasste Zeit
                  wird an den Blockrändern mit dem Puffer gekappt.
                  {plannedPresence && (
                    <>
                      {' '}Bei fester Monatsarbeitszeit sind diese Werte geplante Anwesenheit; das Monats-Soll
                      bleibt die vereinbarte Monatsarbeitszeit.
                    </>
                  )}
                </p>
              </div>
            </div>
          </div>
        </DialogFocusTrap>
      </div>
    </>
  );
}
