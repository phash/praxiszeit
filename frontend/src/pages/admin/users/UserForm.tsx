import { useState, useEffect } from 'react';
import apiClient from '../../../api/client';
import { Save, X } from 'lucide-react';
import { useToast } from '../../../contexts/ToastContext';
import { useAuthStore } from '../../../stores/authStore';
import PasswordInput from '../../../components/PasswordInput';
import PasswordConfirmDialog from '../../../components/PasswordConfirmDialog';
import { getErrorMessage } from '../../../utils/errorMessage';
import { parseHours, deHoursExact, formatDayPlan, formatDayNumber, formatDecimalDe, formatFixedDe } from '../../../utils/formatters';
import { PASTEL_COLORS, DEFAULT_CALENDAR_COLOR } from '../../../utils/calendarColors';
import {
  deriveTargets, emptyWeek, formatBlocksText, formatWeekBlocks, isLegacyWeek, validateWeekBlocks,
} from '../../../utils/workBlocks';
import WorkBlocksEditor from '../../../components/WorkBlocksEditor';
import HandbookHint from '../../../components/HandbookHint';
import ContractTermsFields from './ContractTermsFields';
import type { ContractTerms } from './workingHoursTypes';
import { BLOCKS_WITHOUT_EFFECT, LEGACY_WITHOUT_EFFECT } from './workingHoursTexts';

import { format } from 'date-fns';
import DecimalInput from '../../../components/DecimalInput';
import type { User } from '../../../types/user';
import type { RotationDisplay } from '../../../types/rotation';
import type { WeekBlocks } from '../../../types/workBlocks';
import { PASSWORD_RULE_HINT } from '../../../utils/passwordRule';
import { showVacationMinimumWarnings } from '../../../utils/vacationMinimum';
import { showResponseWarning } from '../../../utils/arbzgWarnings';

// Wortgleich mit `admin_users.ADMIN_STEPUP_REQUIRED_DETAIL` (422 ohne
// `current_password`); UserForm.adminStepUp.test.tsx liest den Servertext.
// Wortgleich mit EVEN_SCHEDULE_DAYS_DETAIL (backend/app/routers/admin_users.py).
export const EVEN_SCHEDULE_DAYS_HINT =
  '„Gleichmäßig“ verteilt die Wochenstunden auf alle fünf Werktage und geht nicht mit weniger als ' +
  '5 Arbeitstagen pro Woche. Bitte „Nach Tagen“ oder „Nach Arbeitsblöcken“ wählen.';

const ADMIN_STEPUP_REQUIRED_DETAIL = 'Bitte zur Bestätigung Ihr eigenes Passwort eingeben (Feld „Ihr Passwort“).';

interface UserFormProps {
  editUser: User | null;
  onSaved: () => void;
  // Task 6 (#Wochenstunden-anpassen): Wochenstunden sind beim Bearbeiten nur
  // noch Anzeige — die Änderung läuft über den Wochenstunden-Dialog, der in
  // Users.tsx lebt (dort auch über das Uhr-Symbol in der Liste erreichbar).
  // Optional, damit bestehende Render-Aufrufe/Tests ohne den Callback nicht
  // brechen; ohne ihn ist der Button praktisch ein No-op.
  onOpenHoursHistory?: (user: User) => void;
  // Release-Review 1.17.0 (Fund 2): der aktuelle Wochenstunden-Wert des
  // bearbeiteten Nutzers, unabhängig von `editUser` nachgeführt (Users.tsx
  // liest ihn live aus `users`). NUR für die read-only-Anzeige unten —
  // `formData.weekly_hours` (und damit alles, was der Admin sonst im
  // Formular eingegeben hat) bleibt davon unberührt. Fehlt der Wert (Anlegen,
  // kein Treffer mehr in `users`), fällt die Anzeige auf
  // `editUser.schedule_today`, danach auf `formData.weekly_hours` zurück
  // (Gesamtreview 1.20, Fund 25 — gilt für alle display*-Werte).
  displayWeeklyHours?: number;
  // Task-11-Review Fix-Runde 1 (Important): dasselbe Muster wie
  // `displayWeeklyHours`, aber für die fünf Tageswerte. Ohne das kombinierte
  // die read-only-Box (Task 11) einen frischen `displayWeeklyHours`-Total mit
  // einem beim Formular-Öffnen eingefrorenen `formData.hours_*`-Breakdown —
  // nach „Dialog öffnen → Tagesplan ändern → speichern" bei weiterhin
  // offenem Formular widersprachen sich Summe und Aufschlüsselung sichtbar
  // (genau die Klasse, gegen die #415 steht). NUR für die read-only-Anzeige;
  // `formData.hours_*` bleibt unberührt. Fehlt der Wert, fällt die Anzeige
  // auf `formData.hours_*` zurück.
  displayDayHours?: (number | null)[];
  // Abschluss-Review #431, Fund 3 (Important): dieselbe Bauart für die beiden
  // übrigen historisierten Felder, die der Dialog schreibt. Ohne sie zeigte das
  // Formular nach „Dialog öffnen → ändern → speichern" (Formular bleibt offen)
  // eine frische Wochensumme NEBEN eingefrorenen Arbeitstagen und einem
  // eingefrorenen Modus — genau die Widerspruchsklasse, gegen die
  // `displayDayHours` eingeführt wurde. NUR für die read-only-Anzeigen;
  // `formData` bleibt unberührt. Fehlt der Wert, gilt der Formularstand.
  displayWorkDays?: number;
  displayUseDailySchedule?: boolean;
  // Spec 2026-10-08 (E62/12.2): die heute gültigen Arbeitszeit-Blöcke des
  // bearbeiteten Nutzers (serverseitig datumsaufgelöst, `work_blocks_today`),
  // wie `displayDayHours` frisch aus Users.tsx nachgeführt. Nur Anzeige.
  displayBlocks?: WeekBlocks | null;
  // #613: der heute gültige Wechsel (`schedule_today.rotation`), gleiche Bauart.
  displayRotation?: RotationDisplay | null;
  // F010: dieselbe Bauart für die fünf Vertragsfelder (Teil A) — der heute
  // gültige Stand, frisch aus Users.tsx. Nur Anzeige und Anzeige-Weichen.
  displayContract?: ContractTerms;
  // Task 7 (Spec 2026-11-20): Abbrechen in der festen Leiste — dieselbe Aktion
  // wie der Abbrechen-Knopf über der Liste (Users.tsx). Fehlt der Callback,
  // zeigt die Leiste keinen Abbrechen-Knopf.
  onCancel?: () => void;
}

export default function UserForm({
  editUser, onSaved, onOpenHoursHistory, displayWeeklyHours, displayDayHours,
  displayWorkDays, displayUseDailySchedule, displayBlocks, displayRotation, displayContract, onCancel,
}: UserFormProps) {
  const toast = useToast();
  const { user: currentUser, setUser: setCurrentUser } = useAuthStore();
  // Guards against double-submit (fast double-click would create duplicate users).
  const [submitting, setSubmitting] = useState(false);
  // EXT-01 (Audit 2026-11-28): Verwaltungsrechte vergeben (Admin anlegen oder
  // zur Verwaltung befördern) nur mit dem eigenen Passwort — der Server prüft
  // `current_password` mit derselben Sperre wie die Anmeldung.
  const [adminStepUpOpen, setAdminStepUpOpen] = useState(false);
  // Spec 2026-10-08 (12.2/E28): Startvertrag mit Arbeitszeit-Blöcken — nur
  // beim Anlegen; danach ändern sich Blöcke ausschließlich über den Dialog.
  const [blocksMode, setBlocksMode] = useState(false);
  const [createBlocks, setCreateBlocks] = useState<WeekBlocks>(() => emptyWeek());
  const [formData, setFormData] = useState({
    username: '',
    email: '',
    password: '',
    first_name: '',
    last_name: '',
    role: 'employee' as 'admin' | 'employee',
    weekly_hours: 40,
    vacation_days: 30,
    work_days_per_week: 5,
    track_hours: true,
    exempt_from_arbzg: false,
    is_night_worker: false,
    milog_working_time_account: false, // #377
    agreed_monthly_hours: null as number | null, // #377 Baustein 2a: null = aus weekly_hours
    use_fixed_monthly_target: false, // #377 Baustein 2b: festes Monats-Soll = agreed_monthly_hours
    receives_company_closures: true,
    calendar_color: DEFAULT_CALENDAR_COLOR,
    first_work_day: '',
    last_work_day: '',
    department: '',
    child_sick_days_per_year: null as number | null, // #376 §45 SGB V; null = Tenant-Default
    vacation_carryover_deadline: '', // P4.4: individuelle Frist Resturlaub (ISO-Datum), leer = Frist der Praxis (#627)
    use_daily_schedule: false,
    hours_monday: 8,
    hours_tuesday: 8,
    hours_wednesday: 8,
    hours_thursday: 8,
    hours_friday: 8,
    overtime_carryover: 0, // #158: Anfangssaldo Überstunden (kein User-Feld, separater Carryover-Call)
    vacation_carryover: 0, // #383: Übertrag Urlaubstage (kein User-Feld, YearCarryover.vacation_days des Startjahres)
  });
  // #158: zuletzt geladener Vortrag zum Startjahr. Review 2026-11-11 (user-02):
  // geschrieben wird nur bei einer Abweichung — jedes Speichern des Formulars
  // stellte sonst einen Jahresabschluss-Übertrag auf `manual` um und
  // protokollierte eine Zeile.
  const [loadedCarryover, setLoadedCarryover] = useState<{ overtime: number; vacation: number }>({ overtime: 0, vacation: 0 });
  // #383: das Jahr, für das die Carryover-Felder erfolgreich geladen wurden.
  // Nur wenn es == carryoverYear ist, dürfen die Feldwerte beim Speichern (Edit)
  // in dieses Jahr geschrieben werden — sonst (Ladefehler oder noch laufender
  // Re-Fetch nach first_work_day-Wechsel) NICHT schreiben, um kein fremdes/
  // altes Jahr zu clobbern.
  const [loadedCarryoverYear, setLoadedCarryoverYear] = useState<number | null>(null);

  useEffect(() => {
    if (editUser) {
      setFormData({
        username: editUser.username,
        email: editUser.email || '',
        password: '',
        first_name: editUser.first_name,
        last_name: editUser.last_name,
        role: editUser.role,
        weekly_hours: editUser.weekly_hours,
        vacation_days: editUser.vacation_days,
        work_days_per_week: editUser.work_days_per_week || 5,
        track_hours: editUser.track_hours ?? true,
        exempt_from_arbzg: editUser.exempt_from_arbzg ?? false,
        is_night_worker: editUser.is_night_worker ?? false,
        milog_working_time_account: editUser.milog_working_time_account ?? false, // #377
        agreed_monthly_hours: editUser.agreed_monthly_hours ?? null, // #377 Baustein 2a
        use_fixed_monthly_target: editUser.use_fixed_monthly_target ?? false, // #377 Baustein 2b
        receives_company_closures: editUser.receives_company_closures ?? true,
        calendar_color: editUser.calendar_color || DEFAULT_CALENDAR_COLOR,
        first_work_day: editUser.first_work_day || '',
        last_work_day: editUser.last_work_day || '',
        department: editUser.department || '',
        child_sick_days_per_year: editUser.child_sick_days_per_year ?? null, // #376
        vacation_carryover_deadline: editUser.vacation_carryover_deadline || '', // P4.4
        use_daily_schedule: editUser.use_daily_schedule ?? false,
        hours_monday: editUser.hours_monday ?? 8,
        hours_tuesday: editUser.hours_tuesday ?? 8,
        hours_wednesday: editUser.hours_wednesday ?? 8,
        hours_thursday: editUser.hours_thursday ?? 8,
        hours_friday: editUser.hours_friday ?? 8,
        overtime_carryover: 0,
        vacation_carryover: 0,
      });
    }
  }, [editUser]);

  // #158/#383: das Carryover-Startjahr leitet sich aus dem LIVE-Formular ab
  // (nicht aus editUser), damit ein Ändern von „Erster Arbeitstag" das Jahr
  // mitzieht und die Felder für das neue Jahr neu geladen werden.
  // String-Slice statt new Date(...).getFullYear() — ein 'YYYY-MM-DD' würde als
  // UTC-Mitternacht geparst und in Zeitzonen hinter UTC aufs Vorjahr rutschen.
  const carryoverYear = formData.first_work_day
    ? parseInt(formData.first_work_day.slice(0, 4), 10)
    : new Date().getFullYear();

  // #158/#383: beim Bearbeiten den Anfangssaldo (Überstunden + Urlaub) des
  // Startjahres laden. Kein Row → Felder auf 0 zurücksetzen (M-C1: ein Wechsel
  // von first_work_day über eine Jahresgrenze darf NIE die Werte des alten
  // Jahres ins neue Jahr kopieren/clobbern — die Felder spiegeln immer das
  // aktuelle carryoverYear).
  useEffect(() => {
    if (!editUser) {
      setLoadedCarryover({ overtime: 0, vacation: 0 });
      setLoadedCarryoverYear(null);
      return;
    }
    let cancelled = false;
    // #383: solange (neu) geladen wird, gilt das Jahr als NICHT geladen — ein
    // Save in diesem Fenster darf die Feldwerte nicht in carryoverYear schreiben.
    setLoadedCarryoverYear(null);
    (async () => {
      try {
        const res = await apiClient.get<Array<{ year: number; overtime_hours: number; vacation_days: number }>>(
          `/admin/users/${editUser.id}/carryovers`,
        );
        if (cancelled) return;
        const row = res.data.find((c) => c.year === carryoverYear);
        setFormData((prev) => ({
          ...prev,
          overtime_carryover: row ? row.overtime_hours : 0,
          vacation_carryover: row ? row.vacation_days : 0, // #383
        }));
        setLoadedCarryover({ overtime: row ? row.overtime_hours : 0, vacation: row ? row.vacation_days : 0 });
        setLoadedCarryoverYear(carryoverYear); // Felder repräsentieren jetzt carryoverYear
      } catch {
        /* Carryover optional — Fehler hier nicht blockierend */
        if (!cancelled) {
          setLoadedCarryover({ overtime: 0, vacation: 0 });
          setLoadedCarryoverYear(null); // unbekannter Stand → beim Speichern nicht schreiben
        }
      }
    })();
    return () => { cancelled = true; };
  }, [editUser, carryoverYear]);

  // Ohne Stundenzählung kein Block-Modus (12.2): der Abschnitt ist dann
  // ausgeblendet und der Payload trägt keine Blöcke.
  const createBlocksActive = !editUser && blocksMode && formData.track_hours;
  const createDerived = deriveTargets(createBlocks);
  // Zwilling von calculation_service.even_schedule_overcounts (Server: 400).
  const createEvenDaysError = !editUser && !createBlocksActive && !formData.use_daily_schedule
    && formData.track_hours
    && formData.weekly_hours > 0 && formData.work_days_per_week < 5;
  const createBlocksError = createBlocksActive ? validateWeekBlocks(createBlocks) : null;

  // Gesamtreview 1.20 (Fund 25, Nachzug): beim Bearbeiten gilt für ALLE
  // Anzeigen und Ableitungen der heute gültige Vertragsstand — vorrangig frisch
  // aus Users.tsx (`display*`), sonst `editUser.schedule_today` (derselbe
  // Resolver wie `work_blocks_today`, wie `shownBlocks` unten), erst danach der
  // Formularstand. `formData` stammt aus der User-Zeile, die eine
  // zukunftsdatierte Änderung erst beim nächsten Schreibvorgang nachzieht.
  // Beim Anlegen gibt es weder Props noch Snapshot → Formularstand.
  const todaySchedule = editUser?.schedule_today ?? null;
  const shownWeeklyHours = displayWeeklyHours ?? todaySchedule?.weekly_hours ?? formData.weekly_hours;
  const shownWorkDays = displayWorkDays ?? todaySchedule?.work_days_per_week ?? formData.work_days_per_week;
  const shownUseDailySchedule = displayUseDailySchedule ?? todaySchedule?.use_daily_schedule ?? formData.use_daily_schedule;
  const shownDayHours = displayDayHours ?? (todaySchedule
    ? [
      todaySchedule.hours_monday,
      todaySchedule.hours_tuesday,
      todaySchedule.hours_wednesday,
      todaySchedule.hours_thursday,
      todaySchedule.hours_friday,
    ]
    : [
      formData.hours_monday,
      formData.hours_tuesday,
      formData.hours_wednesday,
      formData.hours_thursday,
      formData.hours_friday,
    ]);

  // Was beim Anlegen tatsächlich gespeichert wird: im Block-Modus die aus den
  // Blöcken abgeleiteten Werte, sonst die Eingabe. Urlaubsempfehlung und
  // MiLoG-Schätzung rechnen damit — sonst stünde „1 Arbeitstag" im Feld und
  // daneben eine Empfehlung „basierend auf 5 Arbeitstagen/Woche". Beim
  // Bearbeiten der heute gültige Stand (Fund 25, Nachzug) — dieselben Werte wie
  // die Anzeigen „Wochenstunden" und „Arbeitstage pro Woche"; so rechnet auch
  // `milog_service.agreed_monthly_hours` (Wochenstunden zum Datum).
  const effectiveWeeklyHours = createBlocksActive
    ? createDerived.weeklyHours
    : (editUser ? shownWeeklyHours : formData.weekly_hours);
  const effectiveWorkDays = createBlocksActive
    ? createDerived.workDays
    : (editUser ? shownWorkDays : formData.work_days_per_week);
  // Teil A (Task 15): Vertragsfelder beim Bearbeiten = Snapshot von heute,
  // Rückfall auf die User-Zeile (identischer Stand ohne Verlaufszeilen).
  // F010: wie die übrigen display*-Werte frisch aus Users.tsx nachgeführt
  // (`displayContract`), damit die Box nach einer Dialog-Änderung bei offenem
  // Formular nicht den Stand vom Öffnen zeigt.
  const shownVacationDays = displayContract?.vacation_days ?? todaySchedule?.vacation_days ?? editUser?.vacation_days ?? formData.vacation_days;
  const shownTrackHours = displayContract?.track_hours ?? todaySchedule?.track_hours ?? editUser?.track_hours ?? true;
  const shownMilog = displayContract?.milog_working_time_account ?? todaySchedule?.milog_working_time_account ?? editUser?.milog_working_time_account ?? false;
  const shownAgreedMonthly = displayContract !== undefined
    ? displayContract.agreed_monthly_hours
    : (todaySchedule?.agreed_monthly_hours ?? editUser?.agreed_monthly_hours ?? null);
  const shownFixedTarget = displayContract?.use_fixed_monthly_target ?? todaySchedule?.use_fixed_monthly_target ?? editUser?.use_fixed_monthly_target ?? false;
  // F010/F121: alle Anzeige-Weichen (Blöcke-Satz, Überstunden-Vortrag,
  // Tagesplan-Abschnitt, „geplante Anwesenheit") folgen beim Bearbeiten
  // demselben heute gültigen Stand wie die Box — nie der User-Zeile vom Öffnen.
  const effTrackHours = editUser ? shownTrackHours : formData.track_hours;
  const effFixedTarget = editUser ? shownFixedTarget : formData.use_fixed_monthly_target;
  const suggestedVacation = effectiveWorkDays > 0 ? Math.round(30 * effectiveWorkDays / 5) : null;

  // EXT-01: gilt für ein neues Admin-Konto und den Wechsel ZU „Administrator".
  // Eine bestehende Verwaltung bearbeiten (Rolle unverändert) fragt nicht; ob
  // die Rolle wirklich wechselt, entscheidet zusätzlich der Server.
  const needsAdminStepUp = formData.role === 'admin' && (!editUser || editUser.role !== 'admin');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    if (createBlocksError || createEvenDaysError) return;
    if (needsAdminStepUp) {
      setAdminStepUpOpen(true);
      return;
    }
    await save();
  };

  const handleAdminStepUp = async (currentPassword: string): Promise<boolean> => {
    const ok = await save(currentPassword);
    if (ok) setAdminStepUpOpen(false);
    return ok;
  };

  // Liefert true, wenn gespeichert wurde. `currentPassword` (Rückfrage) geht
  // nur als eigenes Feld mit, nie in `formData` (dort steht das NEUE Passwort).
  const save = async (currentPassword?: string): Promise<boolean> => {
    if (submitting) return false;
    const stepUp = currentPassword ? { current_password: currentPassword } : {};
    setSubmitting(true);
    try {
      // #158/#383: overtime_carryover + vacation_carryover are NOT user fields —
      // they go to the carryover endpoint separately. Keep them out of the payload.
      const { overtime_carryover, vacation_carryover, vacation_carryover_deadline, ...userFields } = formData;
      const payload = {
        ...userFields,
        first_work_day: formData.first_work_day || null,
        last_work_day: formData.last_work_day || null,
        department: formData.department.trim() || null,
      };
      // #383: write overtime_hours AND vacation_days straight from the (prefilled)
      // form. The write TARGET year is passed in — for the edit path it is the
      // year the fields were actually loaded for (loadedCarryoverYear), NOT the
      // live-form carryoverYear, so an in-flight re-fetch or a first_work_day
      // change can never write stale values into a DIFFERENT year's row.
      const writeCarryover = async (userId: string, year: number) => {
        try {
          const res = await apiClient.put(`/admin/users/${userId}/carryovers/${year}`, {
            overtime_hours: overtime_carryover,
            vacation_days: vacation_carryover,
          });
          showResponseWarning(toast, res?.data); // R3-B2-01 / abgeschlossenes Jahr
        } catch (e: any) {
          // Primary save succeeded — surface a softer warning, don't abort.
          toast.error(getErrorMessage(e, 'Benutzer gespeichert, aber Anfangssaldo konnte nicht gesetzt werden'));
        }
      };

      if (editUser) {
        // When editing, send only the fields that can be updated (exclude password).
        // Task 5+7 (#431): ALL Soll-driving fields — weekly_hours, the daily-
        // schedule mode/values and work_days_per_week — are edit-only via the
        // Wochenstunden-Dialog now (with an effective date). The backend PUT
        // rejects every one of them outright (400): a direct edit here would
        // silently rewrite the historical fallback for the whole past, which
        // is exactly the bug this redesign fixes. NEVER add them back into
        // updateData.
        //
        // Task 7: the former I2 exception ("weekly_hours allowed via PUT when
        // use_daily_schedule") is gone. It only existed because the change
        // endpoint refused daily-schedule users until Task 6 gave them a
        // proper write path — that write path now covers them like everyone
        // else, so the direct field is excluded unconditionally.
        //
        // Spec 2026-10-08 (12.2): `work_blocks`/`work_blocks_today` gehören
        // ebenfalls nie in den PUT (400). `payload` entsteht aus `formData`, das
        // keines der beiden Felder kennt — kommt eins dazu, hier ausschließen.
        const {
          password, weekly_hours, use_daily_schedule, work_days_per_week,
          hours_monday, hours_tuesday, hours_wednesday, hours_thursday, hours_friday,
          // Teil A (Task 15): die fünf Vertragsfelder gehören ebenfalls nie in den
          // PUT (400, Schreibweg = „Arbeitszeit anpassen…" mit Wirkungsdatum).
          vacation_days, track_hours, milog_working_time_account,
          agreed_monthly_hours, use_fixed_monthly_target,
          ...rest
        } = payload;
        // P4.4: nur beim Bearbeiten (UserCreate kennt das Feld nicht); leer → null = Standard.
        const updateData = { ...rest, vacation_carryover_deadline: vacation_carryover_deadline || null, ...stepUp };
        const updated = await apiClient.put(`/admin/users/${editUser.id}`, updateData);
        showResponseWarning(toast, updated?.data); // R3-B2-01: Betriebsferien neu aufgeteilt
        // #158/#383: nur schreiben, wenn (a) die Felder erfolgreich für EIN Jahr
        // geladen sind (loadedCarryoverYear !== null) — sonst würde ein Ladefehler
        // die Felder auf 0 clobbern — UND (b) ein Saldo gesetzt ist oder bereits
        // einer existierte. Ziel ist loadedCarryoverYear (das Jahr, das die Felder
        // repräsentieren), nie das ggf. voreilige live carryoverYear.
        if (
          loadedCarryoverYear !== null &&
          (overtime_carryover !== loadedCarryover.overtime || vacation_carryover !== loadedCarryover.vacation)
        ) {
          await writeCarryover(editUser.id, loadedCarryoverYear);
        } else if (
          loadedCarryoverYear === null &&
          (overtime_carryover !== 0 || vacation_carryover !== 0)
        ) {
          // #383: der Save-Skip (loadedCarryoverYear===null) ist die richtige
          // Clobber-Schutz-Wahl — aber nicht schweigend: sonst glaubt der Admin,
          // der eingegebene Übertrag sei gespeichert (stiller Datenverlust genau
          // im Onboarding-Fall). Klar melden.
          toast.error('Benutzer gespeichert, aber der Übertrag/Anfangssaldo konnte nicht geladen werden und wurde NICHT gesetzt — bitte den Benutzer erneut öffnen und erneut speichern.');
        }
        // If the admin edited themselves, refresh the auth store so Dashboard/Layout update
        if (currentUser && editUser.id === currentUser.id) {
          const meRes = await apiClient.get('/auth/me');
          setCurrentUser(meRes.data);
        }
        toast.success('Benutzer erfolgreich aktualisiert');
        showVacationMinimumWarnings(toast, updated?.data); // R2-D-01
      } else {
        // Spec 4.2: der Server leitet aus `work_blocks` erneut ab und
        // überschreibt; die mitgeschickten Werte halten den Payload in sich stimmig.
        const createPayload = createBlocksActive
          ? {
            ...payload,
            use_daily_schedule: true,
            weekly_hours: createDerived.weeklyHours,
            work_days_per_week: createDerived.workDays,
            hours_monday: createDerived.hours[0],
            hours_tuesday: createDerived.hours[1],
            hours_wednesday: createDerived.hours[2],
            hours_thursday: createDerived.hours[3],
            hours_friday: createDerived.hours[4],
            work_blocks: createBlocks,
          }
          : payload;
        const res = await apiClient.post('/admin/users', { ...createPayload, ...stepUp });
        const newId: string | undefined = res.data?.user?.id;
        // Create: kein bestehender Row zu clobbern → live carryoverYear ist korrekt.
        if (newId && (overtime_carryover !== 0 || vacation_carryover !== 0)) {
          await writeCarryover(newId, carryoverYear);
        }
        toast.success('Benutzer erfolgreich erstellt');
        showResponseWarning(toast, res?.data); // R5-B2-02: vergangene Betriebsferien nachgebucht
        showVacationMinimumWarnings(toast, res?.data); // R2-D-01
      }
      onSaved();
      return true;
    } catch (error: any) {
      // PR-590-Review F18: Der Server entscheidet nach der Sperre, ob die Rolle
      // wirklich ZU „Administrator“ wechselt (z. B. hat eine zweite Verwaltung
      // die Person inzwischen herabgestuft). Verlangt er die Rückfrage, die das
      // Formular nicht erwartet hat, den Dialog öffnen statt eines Toasts, der
      // auf ein unsichtbares Feld verweist.
      if (!currentPassword && error?.response?.status === 422
          && error?.response?.data?.detail === ADMIN_STEPUP_REQUIRED_DETAIL) {
        setAdminStepUpOpen(true);
        return false;
      }
      toast.error(getErrorMessage(error, 'Fehler beim Speichern'));
      return false;
    } finally {
      setSubmitting(false);
    }
  };

  // Task 11 (#431): Anzeigetext der read-only Wochenstunden-Box beim
  // Bearbeiten. Bei individuellem Tagesplan der Tagesbreakdown + Summe
  // (`formatDayPlan`/`deHoursExact`, dieselben Helfer wie Dialog-Verlauf und
  // Berichte — Bildschirm sagt hier dasselbe wie Datei-Export/#415), sonst
  // nur die Summe. Fix-Runde 1 (Task-11-Review, Important): Summe UND
  // Breakdown kommen beide vorrangig aus den `display*`-Props (Users.tsx
  // hält sie nach jedem `fetchUsers()` frisch, auch während das Formular
  // offen bleibt) — sonst könnte die frische Summe einem eingefrorenen
  // `formData.hours_*`-Breakdown widersprechen (Regression, die dieser
  // Task erst eingeführt hätte: vorher zeigte die Box nur eine nackte,
  // ggf. veraltete Summe, nie eine in sich widersprüchliche Kombination).
  // Gesamtreview 1.20 (Fund 25, Nachzug): ohne die Props gilt
  // `editUser.schedule_today` vor dem Formularstand (`shown*` oben).
  const weeklyHoursTotal = deHoursExact(shownWeeklyHours);
  const dayPlanText = formatDayPlan(shownDayHours);
  // Fund 3 (Abschluss-Review #431): Modus und Arbeitstage kommen — wie Summe
  // und Breakdown — vorrangig aus den `display*`-Props. Sie sind seit #431
  // historisiert und werden ausschließlich über den Dialog geschrieben; der
  // liefert nach dem Speichern eine Refetch-Runde, die das Formular offen
  // lässt. Ohne diese beiden Werte behauptete die Anzeige weiter den Stand von
  // vor dem Dialog (Arbeitstage 5, obwohl 4 gespeichert wurde).
  const displayedUseDailySchedule = shownUseDailySchedule;
  const displayedWorkDays = shownWorkDays;
  // Spec 2026-10-08 (E62/12.2): heute gültige Blöcke — frisch aus Users.tsx
  // (`displayBlocks`), sonst aus dem beim Öffnen übergebenen Nutzer.
  const shownBlocks = displayBlocks !== undefined ? displayBlocks : (editUser?.work_blocks_today ?? null);
  const workBlocksText = formatWeekBlocks(shownBlocks);
  // Gesamtreview 1.20 (Fund 6): Block-Modus beim Bearbeiten — dieselbe Regel wie
  // der Dialog (`formFromSnapshot`/`describeSchedule`): neue Blöcke (kein
  // Altfenster) mit Stundenzählung. Dann nennen Wochenstunden-Box, Modus und
  // Arbeitstage-Hinweis die Blöcke statt des daraus abgeleiteten dezimalen
  // Tagesplans („Mo 7,92") — derselbe Satz wie im Dialog-Kopf und in den Berichten.
  const blocksSentence = editUser && effTrackHours && !isLegacyWeek(shownBlocks)
    ? formatBlocksText(shownBlocks)
    : null;
  const editBlocksMode = blocksSentence !== null;
  // #613: im Wechsel sind Tageswerte/Blöcke die der laufenden Zykluswoche —
  // die Anzeige nennt das Mittel statt einer irreführenden Einzelwoche.
  const shownRotation = displayRotation !== undefined ? displayRotation : (todaySchedule?.rotation ?? null);
  const weeklyHoursDisplay = shownRotation
    ? `Ø ${weeklyHoursTotal} h/Woche im Wechsel über ${shownRotation.weeks.length} Wochen`
      + ` (diese Woche: Woche ${shownRotation.current_week + 1})`
    : blocksSentence
    ? `${blocksSentence} = ${weeklyHoursTotal} h/Woche`
    : displayedUseDailySchedule && dayPlanText
      ? `${dayPlanText} = ${weeklyHoursTotal} h/Woche`
      : `${weeklyHoursTotal} h/Woche`;

  return (
    <div className="bg-white rounded-xl shadow-xs border border-gray-200 px-6 pb-6 mb-6">
      {/* Task 7: feste Leiste „wen bearbeite ich“ — bleibt beim Scrollen im
          Scroll-Container <main> oben stehen (sticky innerhalb dieser Karte),
          mit Speichern und Abbrechen. Der untere Speichern-Knopf am Formularende
          bleibt (Spec §8); beide lösen dieselbe Aktion aus. Tests und E2E
          greifen deshalb gezielt auf Leiste bzw. `#user-form` zu. */}
      <div className="sticky top-0 z-20 bg-white border-b border-gray-200 -mx-6 px-6 py-3 mb-4 rounded-t-xl flex items-center gap-3">
        <h3 className="text-lg font-semibold min-w-0 flex-1 truncate">
          {editUser
            ? `Bearbeiten: ${editUser.first_name} ${editUser.last_name} (${editUser.username})`
            : 'Neue:n Benutzer:in anlegen'}
        </h3>
        <button
          type="submit"
          form="user-form"
          aria-label="Speichern"
          disabled={submitting || !!createBlocksError || createEvenDaysError}
          className="shrink-0 bg-primary hover:bg-primary-dark text-white px-3 py-2 sm:px-4 rounded-lg flex items-center gap-2 transition disabled:opacity-50 disabled:cursor-not-allowed"
        >
          <Save size={18} aria-hidden="true" />
          <span className="hidden sm:inline">Speichern</span>
        </button>
        {onCancel && (
          <button
            type="button"
            onClick={onCancel}
            aria-label="Abbrechen"
            className="shrink-0 border border-gray-300 text-gray-700 hover:bg-gray-50 px-3 py-2 sm:px-4 rounded-lg flex items-center gap-2 transition"
          >
            <X size={18} aria-hidden="true" />
            <span className="hidden sm:inline">Abbrechen</span>
          </button>
        )}
      </div>

      <form id="user-form" onSubmit={handleSubmit} className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label htmlFor="f-username" className="block text-sm font-medium text-gray-700 mb-1">Benutzername *</label>
            <input
              id="f-username"
              type="text"
              value={formData.username}
              onChange={(e) => setFormData({ ...formData, username: e.target.value })}
              required
              autoFocus
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
              placeholder="benutzername"
            />
          </div>
          <div>
            <label htmlFor="f-email" className="block text-sm font-medium text-gray-700 mb-1">E-Mail (optional)</label>
            <input
              id="f-email"
              // R4-F-01: kein type="email" — die Browser-Prüfung lehnt Umlaute ab, die der Server
              // annimmt, und sperrt das ganze Formular. Die Formatprüfung macht der Server.
              type="text"
              inputMode="email"
              autoComplete="email"
              spellCheck={false}
              value={formData.email}
              onChange={(e) => setFormData({ ...formData, email: e.target.value })}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
              placeholder="name@praxis.example"
            />
          </div>
          {!editUser && (
            <div>
              <label htmlFor="f-password" className="block text-sm font-medium text-gray-700 mb-1">Passwort *</label>
              <PasswordInput
                id="f-password"
                value={formData.password}
                onChange={(e) => setFormData({ ...formData, password: e.target.value })}
                required
                minLength={10}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                placeholder="Mind. 10 Zeichen"
              />
              <p className="text-xs text-gray-500 mt-1">
                {PASSWORD_RULE_HINT}
              </p>
            </div>
          )}
          <div>
            <label htmlFor="f-role" className="block text-sm font-medium text-gray-700 mb-1">Rolle</label>
            <select
              id="f-role"
              value={formData.role}
              onChange={(e) => setFormData({ ...formData, role: e.target.value as 'admin' | 'employee' })}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
            >
              <option value="employee">Mitarbeiter:in</option>
              <option value="admin">Administrator</option>
            </select>
          </div>
          <div>
            <label htmlFor="f-firstname" className="block text-sm font-medium text-gray-700 mb-1">Vorname</label>
            <input
              id="f-firstname"
              type="text"
              value={formData.first_name}
              onChange={(e) => setFormData({ ...formData, first_name: e.target.value })}
              required
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
            />
          </div>
          <div>
            <label htmlFor="f-lastname" className="block text-sm font-medium text-gray-700 mb-1">Nachname</label>
            <input
              id="f-lastname"
              type="text"
              value={formData.last_name}
              onChange={(e) => setFormData({ ...formData, last_name: e.target.value })}
              required
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
            />
          </div>
          <div>
            {/* Fund B (Abschluss-Review #431): `<label for>` assoziiert nur mit
                „labelable" Elementen (input/select/textarea/...) — im
                Bearbeiten-Zweig steht dahinter ein `<div>`, das bekommt also
                NIE einen Accessible Name über `htmlFor`. Einheitliche Lösung
                für alle read-only-Anzeigeboxen dieses Formulars: die Anzeige
                trägt `aria-labelledby` auf eine feste Label-Id, das Label
                selbst verliert im Anzeige-Zweig sein wirkungsloses `htmlFor`
                (sonst zeigt es fälschlich eine Assoziation an, die es nicht
                gibt) — im Eingabe-Zweig bleibt `htmlFor` wie gehabt, da dort
                ein echtes `<input>` steht. */}
            <label
              htmlFor={editUser ? undefined : 'f-weekly-hours'}
              id={editUser ? 'f-weekly-hours-label' : undefined}
              className="block text-sm font-medium text-gray-700 mb-1"
            >
              Wochenstunden
            </label>
            {editUser ? (
              // Task 6+11 (#431/#Wochenstunden-anpassen): reine Anzeige beim
              // Bearbeiten — für ALLE Mitarbeitenden, auch mit individuellem
              // Tagesplan (Task 6 gab ihnen einen vollwertigen Schreibweg über
              // denselben Dialog; ein direktes Feld hier würde still verworfen,
              // siehe Task 7). Bei Tagesplan zeigt die Box den Tagesbreakdown
              // (`weeklyHoursDisplay`), sonst nur die Summe.
              <div className="flex items-center gap-2">
                <div
                  id="f-weekly-hours"
                  aria-labelledby="f-weekly-hours-label"
                  className="flex-1 px-3 py-2 border border-gray-200 rounded-lg bg-gray-50 text-gray-900"
                >
                  {weeklyHoursDisplay}
                </div>
                <button
                  type="button"
                  onClick={() => onOpenHoursHistory?.(editUser)}
                  className="shrink-0 px-3 py-2 border border-gray-300 rounded-lg text-sm font-medium text-primary hover:bg-primary/5 transition"
                >
                  Arbeitszeit anpassen…
                </button>
              </div>
            ) : (
              // Beim Anlegen: normales Eingabefeld — es gibt noch keine Historie,
              // der Startwert muss direkt gesetzt werden können.
              <input
                id="f-weekly-hours"
                type="number"
                // Bug-Tracker #4 (Nachzug zu #431-Fund C): derselbe Viertelstunden-
                // Schritt wie im WorkingHoursModal und bei den Tagesfeldern —
                // sonst nimmt das Anlegen 20,25 h nicht an, das spätere Ändern
                // derselben Zahl aber schon.
                step="0.25"
                // #592: abgeleitet minutengenau (20,416665), angezeigt mit 2 Stellen.
                value={createBlocksActive ? Math.round(createDerived.weeklyHours * 100) / 100 : formData.weekly_hours}
                onChange={(e) => setFormData({ ...formData, weekly_hours: parseHours(e.target.value) })}
                // Spec 12.2: im Block-Modus aus den Blöcken abgeleitet. `readOnly`
                // nimmt das Feld zugleich aus der nativen Formularprüfung — ein
                // abgeleitetes 7,92 h fiele sonst durch step="0.25".
                readOnly={createBlocksActive}
                aria-describedby={createBlocksActive ? 'f-weekly-hours-hint' : undefined}
                required
                min="0"
                max="60"
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary read-only:bg-gray-50 read-only:text-gray-700"
              />
            )}
            {/* Fund 6: das schreibgeschützte Feld sagt selbst, woher sein Wert kommt. */}
            {createBlocksActive && (
              <p id="f-weekly-hours-hint" className="text-xs text-gray-500 mt-1">
                Aus den Arbeitszeit-Blöcken abgeleitet.
              </p>
            )}
            {effFixedTarget && (
              <p className="mt-1 text-xs text-gray-500">
                ℹ️ Feste Monatsarbeitszeit aktiv: Nur noch Basisangabe — das Monats-Soll
                kommt aus der vereinbarten Monatsarbeitszeit (siehe Arbeitszeitkonto unten),
                nicht mehr aus den Wochenstunden.
              </p>
            )}
          </div>
          <div>
            {/* Fund B: gleiche aria-labelledby-Lösung wie bei f-weekly-hours. */}
            <label
              htmlFor={editUser ? undefined : 'f-work-days'}
              id={editUser ? 'f-work-days-label' : undefined}
              className="block text-sm font-medium text-gray-700 mb-1"
            >
              Arbeitstage pro Woche
            </label>
            {editUser ? (
              // Task 11 (#431): historisiertes Feld — der Update-PUT lehnt es
              // wie weekly_hours ab (Task 7). Änderung nur noch über den
              // Wochenstunden-Dialog; bei Tagesplan leitet der Dialog den Wert
              // aus der Zahl der belegten Wochentage ab, das verschweigt der
              // Hinweis hier nicht.
              <div
                id="f-work-days"
                aria-labelledby="f-work-days-label"
                aria-describedby="f-work-days-hint"
                className="w-full px-3 py-2 border border-gray-200 rounded-lg bg-gray-50 text-gray-900"
              >
                {/* Fund 3: der frisch nachgezogene Wert, nicht der beim Öffnen
                    des Formulars eingefrorene. */}
                {displayedWorkDays}
              </div>
            ) : (
              <input
                id="f-work-days"
                type="number"
                value={createBlocksActive ? createDerived.workDays : formData.work_days_per_week}
                onChange={(e) => setFormData({ ...formData, work_days_per_week: parseInt(e.target.value) || 5 })}
                readOnly={createBlocksActive}
                aria-describedby="f-work-days-hint"
                required
                min="1"
                max="7"
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary read-only:bg-gray-50 read-only:text-gray-700"
              />
            )}
            <p id="f-work-days-hint" className="text-xs text-gray-500 mt-1">
              {editUser
                ? (editBlocksMode
                  ? 'Wird aus den Arbeitszeit-Blöcken abgeleitet (Tage mit Blöcken). Änderung über „Arbeitszeit anpassen…" mit Wirkungsdatum.'
                  : displayedUseDailySchedule
                    ? 'Wird aus der Zahl der belegten Wochentage im Tagesplan abgeleitet. Änderung über „Arbeitszeit anpassen…" mit Wirkungsdatum.'
                    : 'Änderung über „Arbeitszeit anpassen…" mit Wirkungsdatum.')
                : createBlocksActive
                  // Fund 6: schreibgeschützt — keine Eingabeanleitung „(1-7)".
                  ? 'Aus den Arbeitszeit-Blöcken abgeleitet (Tage mit Blöcken).'
                  : 'Anzahl der Arbeitstage pro Woche (1-7)'}
            </p>
          </div>
          {/* Teil A (Task 13): Urlaubsanspruch, Stundenzählung und Minijob-Felder
              teilt sich das Formular mit dem Dialog „Arbeitszeit ändern". */}
          {editUser ? (
            // Teil A (Task 15): beim Bearbeiten nur Anzeige des heute gültigen
            // Vertragsstands (`schedule_today`); Schreibweg ist der Dialog.
            <div id="f-contract-terms" data-testid="contract-terms-readonly" className="md:col-span-2">
              <span className="block text-sm font-medium text-gray-700 mb-1">Urlaub und Abrechnung</span>
              <div className="px-3 py-2 border border-gray-200 rounded-lg bg-gray-50 text-gray-900 space-y-1">
                <p>{`${formatDayNumber(shownVacationDays)} Tage/Jahr`}</p>
                <p>{shownTrackHours ? 'Stundenzählung aktiv' : 'ohne Stundenzählung'}</p>
                {shownMilog && (
                  <p>
                    MiLoG-Arbeitszeitkonto aktiv
                    {shownAgreedMonthly != null && `. Vereinbarte Monatsarbeitszeit: ${formatDecimalDe(shownAgreedMonthly)} h`}
                    {shownFixedTarget && '. Festes Monats-Soll'}
                  </p>
                )}
              </div>
              <p className="mt-1 text-xs text-gray-400">Ändern über „Arbeitszeit anpassen…“</p>
            </div>
          ) : (
            <ContractTermsFields
              value={{
                vacation_days: formData.vacation_days,
                track_hours: formData.track_hours,
                milog_working_time_account: formData.milog_working_time_account,
                agreed_monthly_hours: formData.agreed_monthly_hours,
                use_fixed_monthly_target: formData.use_fixed_monthly_target,
              }}
              onChange={(terms) => setFormData((prev) => ({ ...prev, ...terms }))}
              mode="create"
              suggestion={suggestedVacation}
              idPrefix=""
              weeklyHours={effectiveWeeklyHours}
              workDays={effectiveWorkDays}
            />
          )}
          <div>
            <div className="flex items-center gap-1 mb-1">
              <label htmlFor="f-child-sick" className="block text-sm font-medium text-gray-700">
                Kind-krank-Tage/Jahr (§45 SGB V)
              </label>
              <HandbookHint hintId="user-child-sick-days" />
            </div>
            <input
              id="f-child-sick"
              type="number"
              min="0"
              max="70"
              value={formData.child_sick_days_per_year ?? ''}
              placeholder="Standard (Einstellungen)"
              onChange={(e) =>
                setFormData({
                  ...formData,
                  child_sick_days_per_year: e.target.value === '' ? null : parseInt(e.target.value),
                })
              }
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
            />
            <p className="mt-1 text-xs text-gray-400">Leer = Standardwert aus den Einstellungen.</p>
          </div>
          {editUser && (
            <div>
              <div className="flex items-center gap-1 mb-1">
                <label htmlFor="f-carryover-deadline" className="block text-sm font-medium text-gray-700">
                  Resturlaub nehmen bis
                </label>
                <HandbookHint hintId="user-carryover-deadline" />
              </div>
              <input
                id="f-carryover-deadline"
                type="date"
                value={formData.vacation_carryover_deadline}
                onChange={(e) => setFormData({ ...formData, vacation_carryover_deadline: e.target.value })}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
              />
              <p className="mt-1 text-xs text-gray-400">
                Leer = Frist der Praxis aus den Einstellungen. Ein eigenes Datum geht vor, bis es vorbei ist.
                PraxisZeit streicht keine Tage.
              </p>
              {formData.vacation_carryover_deadline &&
                formData.vacation_carryover_deadline < format(new Date(), 'yyyy-MM-dd') && (
                  <p role="status" className="mt-1 text-xs text-amber-700">
                    Dieses Datum liegt in der Vergangenheit. Für neuen Resturlaub gilt wieder die Frist der Praxis. Bitte anpassen oder leeren.
                  </p>
                )}
            </div>
          )}
          {effTrackHours && (
            <div>
              <div className="flex items-center gap-1 mb-1">
                <label htmlFor="f-overtime-carryover" className="block text-sm font-medium text-gray-700">
                  Anfangssaldo Überstunden (h)
                </label>
                <HandbookHint hintId="user-carryover" />
              </div>
              <DecimalInput
                id="f-overtime-carryover"
                step="0.25"
                value={formData.overtime_carryover}
                emptyAs={0}
                onValue={(n) => setFormData({ ...formData, overtime_carryover: n ?? 0 })}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
              />
              <p className="text-xs text-gray-500 mt-1">
                Übernommener Überstundensaldo zum Startjahr
                ({carryoverYear}).
                Negativ = Minusstunden.
              </p>
            </div>
          )}

          {/* #383: Übertrag Urlaubstage — gilt für ALLE MA (auch track_hours=false),
              daher NICHT hinter der Überstunden-track_hours-Gate. */}
          <div>
            <div className="flex items-center gap-1 mb-1">
              <label htmlFor="f-vacation-carryover" className="block text-sm font-medium text-gray-700">
                Übertrag Urlaubstage
              </label>
              <HandbookHint hintId="user-carryover" />
            </div>
            <DecimalInput
              id="f-vacation-carryover"
              step="0.01"
              min="-50"
              max="50"
              value={formData.vacation_carryover}
              emptyAs={0}
              onValue={(n) => setFormData({ ...formData, vacation_carryover: n ?? 0 })}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
            />
            <p className="text-xs text-gray-500 mt-1">
              Alt-/Vorjahres-Resturlaub, der dem Urlaubsbudget des Startjahres
              ({carryoverYear})
              zugerechnet wird. Minus und Kommastellen möglich.
            </p>
          </div>

          <div className="md:col-span-2 flex items-center space-x-2 p-3 bg-amber-50 rounded-lg border border-amber-200">
            <input
              type="checkbox"
              id="exempt_from_arbzg"
              checked={formData.exempt_from_arbzg}
              onChange={(e) => setFormData({ ...formData, exempt_from_arbzg: e.target.checked })}
              className="w-4 h-4 text-amber-700 border-gray-300 rounded-sm focus:ring-amber-500"
            />
            <label htmlFor="exempt_from_arbzg" className="text-sm font-medium text-gray-700 cursor-pointer">
              ArbZG-Prüfungen aussetzen (§18 ArbZG – leitende Angestellte)
            </label>
            <HandbookHint hintId="user-arbzg-exempt" />
          </div>

          <div className="md:col-span-2 flex items-center space-x-2 p-3 bg-blue-50 rounded-lg border border-blue-200">
            <input
              type="checkbox"
              id="is_night_worker"
              checked={formData.is_night_worker ?? false}
              onChange={(e) => setFormData({ ...formData, is_night_worker: e.target.checked })}
              className="w-4 h-4 text-blue-600 border-gray-300 rounded-sm focus:ring-blue-500"
            />
            <label htmlFor="is_night_worker" className="text-sm font-medium text-gray-700 cursor-pointer">
              Nachtarbeitnehmer (§6 ArbZG – 8h-Tageslimit bei Nachtarbeit)
            </label>
            <HandbookHint hintId="user-night-worker" />
          </div>

          <div className="md:col-span-2 flex items-center space-x-2 p-3 bg-emerald-50 rounded-lg border border-emerald-200">
            <input
              type="checkbox"
              id="receives_company_closures"
              checked={formData.receives_company_closures ?? true}
              onChange={(e) => setFormData({ ...formData, receives_company_closures: e.target.checked })}
              className="w-4 h-4 text-emerald-600 border-gray-300 rounded-sm focus:ring-emerald-500"
            />
            <label htmlFor="receives_company_closures" className="text-sm font-medium text-gray-700 cursor-pointer">
              Nimmt an Betriebsferien teil (Betriebsferien werden automatisch eingetragen)
            </label>
            <HandbookHint hintId="user-company-closures" />
          </div>
          {/* R-RF-02: nachträgliches Umschalten bucht bzw. entfernt Schließtage beim
              Speichern — vorher klar sagen (die Zahl nennt die Antwort danach). */}
          {editUser && (formData.receives_company_closures ?? true) !== (editUser.receives_company_closures ?? true) && (
            <div
              data-testid="closure-participation-notice"
              role="note"
              className="md:col-span-2 -mt-2 p-3 text-sm rounded-lg border border-amber-300 bg-amber-50 text-gray-800"
            >
              {(formData.receives_company_closures ?? true)
                ? (formData.first_work_day
                  ? 'Beim Speichern trägt PraxisZeit alle Betriebsferien offener Jahre im Beschäftigungszeitraum für diese Person ein – auch vergangene. '
                  : 'Beim Speichern trägt PraxisZeit die laufenden und künftigen Betriebsferien für diese Person ein (ohne Ersten Arbeitstag keine vergangenen). ') + 'Das kostet rückwirkend Urlaub (ist der Überstundenabbau für Betriebsferien eingeschaltet, über den Resturlaub hinaus Überstunden). Tage mit erfasster Arbeitszeit und vorhandene Abwesenheiten bleiben, Jahre mit Jahresabschluss werden nicht geändert.'
                : 'Beim Speichern werden die eingetragenen Betriebsferien dieser Person ab morgen entfernt. Heutige und vergangene Betriebsferien bleiben stehen, ebenso Jahre mit Jahresabschluss; privater Urlaub wird nicht angefasst.'}
            </div>
          )}

          {/* #297: Kalenderfarbe — vom Admin für jede:n Mitarbeiter:in setzbar
              (ergänzt die Selbst-Auswahl im Profil). */}
          <div className="md:col-span-2" role="group" aria-labelledby="f-calendar-color-label">
            <div id="f-calendar-color-label" className="block text-sm font-medium text-gray-700 mb-2">
              Kalenderfarbe
              <span
                className="ml-2 inline-block w-4 h-4 rounded-full align-middle border border-gray-300"
                style={{ backgroundColor: formData.calendar_color }}
              />
            </div>
            {/* Bug-Tracker #3: feste Kachelgröße statt `w-full aspect-square` im
                Raster. Die Kachelhöhe hing vorher an der Spaltenbreite — in einem
                breiten Formular (oder bei Browser-Zoom, wo `sm:` nicht mehr greift)
                wurden die Felder mehrere hundert Pixel hoch und überdeckten Label
                und Hilfetext. `py-2` hält zusätzlich Platz für Ring + `scale-110`
                der ausgewählten Kachel, die sonst über die Zeile hinauswächst. */}
            <div className="flex flex-wrap gap-3 py-2">
              {PASTEL_COLORS.map((color) => (
                <button
                  key={color.hex}
                  type="button"
                  onClick={() => setFormData({ ...formData, calendar_color: color.hex })}
                  aria-label={`Farbe ${color.name}`}
                  aria-pressed={formData.calendar_color === color.hex}
                  title={color.name}
                  className={`relative h-10 w-10 shrink-0 rounded-lg transition-all hover:scale-110 ${
                    formData.calendar_color === color.hex
                      ? 'ring-4 ring-primary ring-offset-2 scale-110'
                      : 'hover:ring-2 hover:ring-gray-300'
                  }`}
                  style={{ backgroundColor: color.hex }}
                >
                  {formData.calendar_color === color.hex && (
                    <div className="absolute inset-0 flex items-center justify-center">
                      <div className="w-3 h-3 bg-white rounded-full flex items-center justify-center">
                        <div className="w-1.5 h-1.5 bg-primary rounded-full" />
                      </div>
                    </div>
                  )}
                </button>
              ))}
            </div>
            <p className="text-xs text-gray-500 mt-2">
              Farbe des Badge-Rings im Kalender. Mitarbeitende können sie auch selbst im Profil ändern.
            </p>
          </div>

          {/* First / Last Work Day */}
          <div>
            {/* Label und Feld bleiben Geschwister: das Handbuch-Bild (Marker „erster-tag“) sucht das Feld
                als following-sibling des Labels. */}
            <label htmlFor="f-first-work-day" className="inline-block text-sm font-medium text-gray-700">Erster Arbeitstag</label>{' '}
            <HandbookHint hintId="user-work-period" />
            <input
              id="f-first-work-day"
              type="date"
              value={formData.first_work_day}
              onChange={(e) => setFormData({ ...formData, first_work_day: e.target.value })}
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2 focus:ring-2 focus:ring-primary focus:border-transparent"
            />
          </div>
          <div>
            <label htmlFor="f-last-work-day" className="block text-sm font-medium text-gray-700">Letzter Arbeitstag</label>
            <input
              id="f-last-work-day"
              type="date"
              value={formData.last_work_day}
              onChange={(e) => setFormData({ ...formData, last_work_day: e.target.value })}
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2 focus:ring-2 focus:ring-primary focus:border-transparent"
            />
          </div>
          <div>
            <label htmlFor="f-department" className="block text-sm font-medium text-gray-700 mb-1">Abteilung/Bereich (optional)</label>
            <input
              id="f-department"
              type="text"
              maxLength={100}
              value={formData.department}
              onChange={(e) => setFormData({ ...formData, department: e.target.value })}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
              placeholder="z. B. Praxis, Verwaltung, Reinigung"
            />
          </div>

          {/* Daily Schedule Toggle */}
          {effTrackHours && (
            <div className="md:col-span-2 border border-gray-200 rounded-lg p-4">
              {editUser ? (
                // Task 11 (#431): Haken UND Tagesstunden sind historisierte
                // Felder wie weekly_hours/work_days_per_week — der Update-PUT
                // verwirft sie ohnehin (Task 7), ein editierbarer Haken hier
                // hätte dem Admin also eine Wirkung vorgetäuscht, die nie
                // eintritt. Reine Anzeige, Änderung nur über den Dialog; der
                // Tagesbreakdown selbst steht schon oben in der
                // Wochenstunden-Box (`weeklyHoursDisplay`), hier nur der
                // Modus-Status, um ihn nicht zu duplizieren.
                <>
                  <p className="text-sm font-medium text-gray-700">
                    {/* Fund 3: der Modus wird ebenfalls nachgezogen — sonst
                        stand „Einheitliche Tagesstunden" über einer
                        Wochenstunden-Box, die längst einen Tagesplan zeigt. */}
                    {/* Fund 6: mit Blöcken heißt der Modus wie im Dialog. */}
                    {editBlocksMode
                      ? (effFixedTarget ? 'Nach Arbeitsblöcken (geplante Anwesenheit)' : 'Nach Arbeitsblöcken')
                      : displayedUseDailySchedule
                        ? (effFixedTarget ? 'Geplante Anwesenheit aktiv' : 'Individuelle Tagesstunden aktiv')
                        : (effFixedTarget ? 'Geplante Anwesenheit nicht hinterlegt' : 'Einheitliche Tagesstunden (kein individueller Tagesplan)')}
                  </p>
                  <p className="text-xs text-gray-500 mt-1">
                    Änderung über „Arbeitszeit anpassen…" mit Wirkungsdatum.
                  </p>
                </>
              ) : (
                <>
                  <fieldset className="mb-3">
                    <legend className="text-sm font-medium text-gray-700 mb-1">Arbeitszeit</legend>
                    <div className="flex flex-wrap gap-4">
                      <label className="flex items-center gap-2 text-sm text-gray-800 cursor-pointer">
                        <input
                          type="radio"
                          name="f-schedule-mode"
                          checked={!createBlocksActive && !formData.use_daily_schedule}
                          onChange={() => {
                            setBlocksMode(false);
                            setFormData({ ...formData, use_daily_schedule: false });
                          }}
                          className="w-4 h-4 text-primary border-gray-300 focus:ring-primary"
                        />
                        Gleichmäßig
                      </label>
                      <label className="flex items-center gap-2 text-sm text-gray-800 cursor-pointer">
                        <input
                          type="radio"
                          id="use_daily_schedule"
                          name="f-schedule-mode"
                          checked={!createBlocksActive && formData.use_daily_schedule}
                          onChange={() => {
                            setBlocksMode(false);
                            setFormData({ ...formData, use_daily_schedule: true });
                          }}
                          className="w-4 h-4 text-primary border-gray-300 focus:ring-primary"
                        />
                        {effFixedTarget ? 'Nach Tagen (geplante Anwesenheit)' : 'Nach Tagen'}
                      </label>
                      <label className="flex items-center gap-2 text-sm text-gray-800 cursor-pointer">
                        <input
                          type="radio"
                          name="f-schedule-mode"
                          checked={createBlocksActive}
                          onChange={() => setBlocksMode(true)}
                          className="w-4 h-4 text-primary border-gray-300 focus:ring-primary"
                        />
                        Nach Arbeitsblöcken
                      </label>
                      <HandbookHint hintId="work-blocks" />
                    </div>
                  </fieldset>
                  {effFixedTarget && !createBlocksActive && !formData.use_daily_schedule && (
                    <p className="text-xs text-amber-700 mb-2">
                      Empfehlung bei fester Monatsarbeitszeit: hier die geplante Anwesenheit hinterlegen, damit
                      Feiertage/Fehltage korrekt gutgeschrieben werden (das Monats-Soll selbst bleibt fest).
                    </p>
                  )}
                  {createEvenDaysError && (
                    <p role="alert" className="text-sm text-amber-700 mb-2">{EVEN_SCHEDULE_DAYS_HINT}</p>
                  )}
                  {!createBlocksActive && formData.use_daily_schedule && (
                    <div className="grid grid-cols-5 gap-2">
                      {(['Mo', 'Di', 'Mi', 'Do', 'Fr'] as const).map((day, idx) => {
                        const keys = ['hours_monday', 'hours_tuesday', 'hours_wednesday', 'hours_thursday', 'hours_friday'] as const;
                        const key = keys[idx];
                        return (
                          <div key={day} className="text-center">
                            <label htmlFor={`f-hours-${key}`} className="block text-xs font-medium text-gray-600 mb-1">{day}</label>
                            <DecimalInput
                              id={`f-hours-${key}`}
                              step="0.25"
                              min="0"
                              max="24"
                              value={formData[key]}
                              emptyAs={0}
                              onValue={(n) => setFormData({ ...formData, [key]: n ?? 0 })}
                              aria-label={`Stunden ${day}`}
                              className="w-full px-2 py-1 text-center border border-gray-300 rounded-sm focus:ring-2 focus:ring-primary text-sm"
                            />
                          </div>
                        );
                      })}
                      <div className="col-span-5 text-xs text-gray-500 mt-1">
                        Summe: {formatFixedDe((formData.hours_monday + formData.hours_tuesday + formData.hours_wednesday + formData.hours_thursday + formData.hours_friday), 1)}h/Woche
                        {formData.weekly_hours > 0 && (formData.hours_monday + formData.hours_tuesday + formData.hours_wednesday + formData.hours_thursday + formData.hours_friday) !== formData.weekly_hours && (
                          <span className="text-amber-700 ml-2">
                            (Gesamtwochenstunden: {formData.weekly_hours}h – bitte anpassen!)
                          </span>
                        )}
                      </div>
                    </div>
                  )}
                  {createBlocksActive && (
                    <>
                      <WorkBlocksEditor
                        value={createBlocks}
                        onChange={setCreateBlocks}
                        idPrefix="f-blocks"
                        plannedPresence={effFixedTarget}
                      />
                      <p className="text-xs text-gray-500 mt-2">
                        {/* Gesamtreview 1.20 (Fund 14): bei fester Monatsarbeitszeit kein Tagessoll. */}
                        {effFixedTarget
                          ? 'Wochenstunden, geplante Anwesenheit und Arbeitstage werden aus den Blöcken abgeleitet; das Monats-Soll bleibt die vereinbarte Monatsarbeitszeit.'
                          : 'Wochenstunden, Tagessoll und Arbeitstage werden aus den Blöcken abgeleitet.'}
                      </p>
                    </>
                  )}
                </>
              )}
            </div>
          )}

          {/* Spec 2026-10-08 (E62): heute gültige Arbeitszeit-Blöcke — nur Anzeige.
              Geändert werden sie ausschließlich über den Verlauf mit Wirkungsdatum. */}
          {editUser && (
            <div className="md:col-span-2 border border-gray-200 rounded-lg p-4">
              <p id="f-work-blocks-label" className="text-sm font-medium text-gray-700 mb-1">
                Arbeitszeit heute
              </p>
              <div aria-labelledby="f-work-blocks-label" className="text-sm text-gray-800">
                {workBlocksText ?? 'Keine Arbeitszeit-Blöcke hinterlegt'}
              </div>
              {/* E63: ohne Stundenzählung wirken weder Soll noch Kappung — das
                  Backend kappt dann nie (`clamp_applies`/`_clamp_core`), 073
                  übernimmt Altfenster aber unabhängig von track_hours (P2).
                  Wortlaut aus workingHoursTexts, wie im Dialog (Spec 12.1/4.4). */}
              {workBlocksText && !effTrackHours && (
                <p className="text-xs text-gray-500 mt-1">
                  {`${isLegacyWeek(shownBlocks) ? LEGACY_WITHOUT_EFFECT : BLOCKS_WITHOUT_EFFECT}.`}
                </p>
              )}
              {workBlocksText && effTrackHours && isLegacyWeek(shownBlocks) && (
                <p className="text-xs text-gray-500 mt-1">
                  Arbeitszeit-Fenster aus dem Altbestand: kappt die erfasste Zeit, ändert das Tagessoll nicht.
                </p>
              )}
            </div>
          )}

          <div className="md:col-span-2">
            <button
              type="submit"
              disabled={submitting || !!createBlocksError || createEvenDaysError}
              className="w-full bg-primary hover:bg-primary-dark text-white px-4 py-2 rounded-lg flex items-center justify-center space-x-2 transition disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <Save size={18} />
              <span>Speichern</span>
            </button>
          </div>
        </form>
        <PasswordConfirmDialog
          isOpen={adminStepUpOpen}
          title="Verwaltungsrechte vergeben"
          message={`${editUser ? `${editUser.first_name} ${editUser.last_name} erhält` : 'Das neue Konto erhält'} Administrator-Rechte und damit Zugriff auf alle Daten der Praxis. Zur Bestätigung bitte Ihr eigenes Passwort eingeben (nicht das Passwort des Kontos). Der Vorgang wird unter „Konto-Vorgänge“ protokolliert.`}
          confirmLabel="Bestätigen und speichern"
          onSubmit={handleAdminStepUp}
          onCancel={() => setAdminStepUpOpen(false)}
        />
    </div>
  );
}
