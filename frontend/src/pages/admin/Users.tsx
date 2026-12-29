import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import apiClient from '../../api/client';
import { stripWarningCode } from '../../utils/arbzgWarnings';
import { Plus, Edit2, Key, UserX, UserCheck, X, Clock, Trash2, ArrowUp, ArrowDown, Search, Eye, EyeOff, UserMinus, BookOpen, ArrowLeftRight, LogIn, ShieldOff, Banknote } from 'lucide-react';
import { useAuthStore } from '../../stores/authStore';
import { useToast } from '../../contexts/ToastContext';
import { useConfirm } from '../../hooks/useConfirm';
import ConfirmDialog from '../../components/ConfirmDialog';
import LoadingSpinner from '../../components/LoadingSpinner';
import Badge from '../../components/Badge';
import { getErrorMessage } from '../../utils/errorMessage';
import { deHoursExact, formatHoursHM, formatFixedDe, formatDecimalDe, formatDayCount } from '../../utils/formatters';
import SetPasswordModal from './users/SetPasswordModal';
import PasswordConfirmDialog from '../../components/PasswordConfirmDialog';
import VacationStartNotice from '../../components/VacationStartNotice';
import CarryoverModal from './users/CarryoverModal';
import OvertimePayoutModal from './users/OvertimePayoutModal';
import WorkingHoursModal from './users/WorkingHoursModal';
import { contractToday } from './users/workingHoursTexts';
import { todayBerlin, graceRemainingDays } from '../../utils/absenceRules';
import UserForm from './users/UserForm';
import VacationSupplementModal from './users/VacationSupplementModal';
import type { SupplementCurrent } from './users/VacationSupplementModal';
import type { StatutoryVacationWarning } from '../../utils/vacationMinimum';

import type { ScheduleToday, User } from '../../types/user';

/**
 * Gesamtreview 1.20 (Fund 25): Wochenstunden, Modus, Tageswerte und Arbeitstage
 * für die Anzeige — der heute gültige Stand vom Server (`schedule_today`, derselbe
 * Resolver wie `work_blocks_today`). Die User-Zeile zieht eine zukunftsdatierte
 * Änderung erst beim nächsten Schreibvorgang nach (kein Scheduler, Spec 9.8);
 * Liste und Formular widersprachen sonst „Arbeitszeit heute". Ältere Antworten
 * ohne das Feld fallen auf die User-Zeile zurück.
 */
function scheduleToday(user: User): ScheduleToday {
  return user.schedule_today ?? {
    weekly_hours: user.weekly_hours,
    use_daily_schedule: user.use_daily_schedule,
    hours_monday: user.hours_monday,
    hours_tuesday: user.hours_tuesday,
    hours_wednesday: user.hours_wednesday,
    hours_thursday: user.hours_thursday,
    hours_friday: user.hours_friday,
    work_days_per_week: user.work_days_per_week,
  };
}

/** #613: im Wechsel das Mittel mit Vermerk statt einer Einzelwoche. */
function weeklyHoursLabel(schedule: ScheduleToday): string {
  const hours = deHoursExact(schedule.weekly_hours);
  return schedule.rotation ? `Ø ${hours} h (Wechsel ${schedule.rotation.weeks.length} Wochen)` : hours;
}

interface VacationInfo {
  budget_days: number;
  used_days: number;
  remaining_days: number;
  taken_before_days?: number | null; // vor dem Start von PraxisZeit genommen, in used_days enthalten
}

interface OvertimeInfo {
  overtime: number;       // JTD-Saldo in Stunden (kann negativ sein)
  track_hours: boolean;   // false = leitende MA ohne Stundenzählung
}

export default function Users() {
  const navigate = useNavigate();
  const toast = useToast();
  const startImpersonation = useAuthStore((s) => s.startImpersonation);
  const currentUserId = useAuthStore((s) => s.user?.id);
  // Audit 2026-11-07 (S1-09): Zwei-Faktor einer anderen Person zurücksetzen
  // (verlorenes Handy) — nur nach Passwort-Rückfrage.
  const [totpResetUser, setTotpResetUser] = useState<User | null>(null);
  // EXT-01 (Review-Nachzug): ein deaktiviertes Admin-Konto wieder zu
  // aktivieren verschafft Verwaltungszugang → Passwort-Rückfrage wie beim
  // Befördern; Mitarbeitende reaktivieren bleibt ein einfaches Bestätigen.
  const [reactivateAdminUser, setReactivateAdminUser] = useState<User | null>(null);
  const [impersonatingId, setImpersonatingId] = useState<string | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [vacationInfo, setVacationInfo] = useState<Record<string, VacationInfo>>({});
  const [overtimeInfo, setOvertimeInfo] = useState<Record<string, OvertimeInfo>>({}); // #194
  const [milogInfo, setMilogInfo] = useState<Record<string, string[]>>({}); // #377 §2 Abs.2 MiLoG
  // „Gleichmäßig“ mit < 5 Arbeitstagen: Soll liegt über dem Vertrag
  const [evenScheduleInfo, setEvenScheduleInfo] = useState<Record<string, string>>({});
  const [childSickInfo, setChildSickInfo] = useState<Record<string, { used: number; cap: number }>>({}); // #376 Kind krank §45 SGB V
  // R2-D-01: Jahresanspruch unter dem gesetzlichen Mindesturlaub (Regel im Backend)
  const [vacationMinimumInfo, setVacationMinimumInfo] = useState<Record<string, StatutoryVacationWarning[]>>({});
  // R2-D-01 aus dem Warnkasten (``warning``), R3-F-02 aus der Liste „Ergänzter Urlaub“ (``current``).
  const [supplementTarget, setSupplementTarget] = useState<
    { user: User; warning?: StatutoryVacationWarning; current?: SupplementCurrent } | null
  >(null);
  const [loading, setLoading] = useState(true);
  // user-06: Zustand des Sammelabrufs /admin/users-overview
  const [overviewStatus, setOverviewStatus] = useState<'loading' | 'ok' | 'error'>('loading');
  // user-13: nur die jüngste Antwort darf die Liste setzen
  const fetchSeq = useRef(0);
  const formRef = useRef<HTMLDivElement>(null);
  const [showForm, setShowForm] = useState(false);
  const [editingUser, setEditingUser] = useState<User | null>(null);

  const [setPasswordModal, setSetPasswordModal] = useState<{ userId: string; userName: string } | null>(null);
  const [carryoverUser, setCarryoverUser] = useState<User | null>(null);
  const [payoutUser, setPayoutUser] = useState<User | null>(null);
  const [hoursModalUser, setHoursModalUser] = useState<User | null>(null);

  const { confirmState, confirm, handleConfirm, handleCancel } = useConfirm();

  // Sorting & Filtering
  const [sortField, setSortField] = useState<keyof User | ''>('');
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('asc');
  const [filterText, setFilterText] = useState('');
  const [showInactive, setShowInactive] = useState(false);
  const [showHidden, setShowHidden] = useState(false);

  const firstFetch = useRef(true);
  useEffect(() => {
    // Filterwechsel zeigt den Ladezustand, damit die alte Liste nicht als
    // Ergebnis des neuen Filters steht (user-13).
    if (!firstFetch.current) setLoading(true);
    firstFetch.current = false;
    fetchUsers();
  }, [showInactive, showHidden]);

  // R3-C-05: nach „Urlaub ergänzen“ die Warnung der Person sofort aus der
  // Serverantwort übernehmen (die Übersicht lädt bei vielen Personen spürbar),
  // dann im Hintergrund alles neu laden.
  const applySupplementWarnings = (userId: string, warnings: StatutoryVacationWarning[]) => {
    setVacationMinimumInfo((prev) => {
      const next = { ...prev };
      if (warnings.length) next[userId] = warnings;
      else delete next[userId];
      return next;
    });
    fetchUsers();
  };

  const fetchUsers = async () => {
    const seq = ++fetchSeq.current;
    const isStale = () => seq !== fetchSeq.current;
    try {
      // user-07: Serverobergrenze mitsenden — Default wäre 100 (stilles Kürzen)
      const params: Record<string, boolean | number> = { limit: 500 };
      if (showInactive) params.include_inactive = true;
      if (showHidden) params.include_hidden = true;
      const response = await apiClient.get('/admin/users', { params });
      if (isStale()) return;
      setUsers(response.data);
      setOverviewStatus('loading');

      // #194: single bulk call for vacation + YTD overtime per user (replaces
      // the former per-user N+1 vacation fetch). Same filter params as the list.
      const currentYear = Number(todayBerlin().slice(0, 4));
      try {
        const overview = await apiClient.get('/admin/users-overview', {
          params: { ...params, year: currentYear },
        });
        if (isStale()) return;
        const vMap: Record<string, VacationInfo> = {};
        const oMap: Record<string, OvertimeInfo> = {};
        const mMap: Record<string, string[]> = {};
        const esMap: Record<string, string> = {};
        const csMap: Record<string, { used: number; cap: number }> = {};
        const vmMap: Record<string, StatutoryVacationWarning[]> = {};
        overview.data.forEach((row: {
          user_id: string; track_hours: boolean;
          vacation: VacationInfo; overtime: { overtime: number };
          milog_warnings?: string[]; // #377
          even_schedule_warning?: string | null;
          vacation_minimum_warnings?: StatutoryVacationWarning[]; // R2-D-01
          child_sick_used?: number; child_sick_cap?: number; // #376
        }) => {
          vMap[row.user_id] = row.vacation;
          // Review R3: defensive — a missing overtime object must not throw
          // here and wedge the whole overview into "Lädt…" forever.
          oMap[row.user_id] = { overtime: row.overtime?.overtime ?? 0, track_hours: row.track_hours };
          mMap[row.user_id] = row.milog_warnings ?? []; // #377
          if (row.even_schedule_warning) esMap[row.user_id] = row.even_schedule_warning;
          if (row.vacation_minimum_warnings?.length) vmMap[row.user_id] = row.vacation_minimum_warnings;
          csMap[row.user_id] = { used: row.child_sick_used ?? 0, cap: row.child_sick_cap ?? 0 }; // #376
        });
        setVacationInfo(vMap);
        setOvertimeInfo(oMap);
        setMilogInfo(mMap);
        setEvenScheduleInfo(esMap);
        setVacationMinimumInfo(vmMap);
        setChildSickInfo(csMap);
        setOverviewStatus('ok');
      } catch {
        // overview optional — the user list still renders without it, aber der
        // Fehler ist sichtbar (user-06): Toast + „Erneut laden" in den Zellen.
        if (isStale()) return;
        setOverviewStatus('error');
        toast.error('Urlaubs- und Überstundenübersicht konnte nicht geladen werden');
      }
    } catch (error) {
      if (isStale()) return;
      toast.error('Fehler beim Laden der Benutzer');
    } finally {
      if (!isStale()) setLoading(false);
    }
  };

  // user-06: Platzhalter einer Übersichtszelle ohne Daten.
  const overviewPlaceholder = () => {
    if (overviewStatus === 'loading') return <span className="text-gray-400">Lädt...</span>;
    if (overviewStatus === 'error') {
      return (
        <button type="button" onClick={() => fetchUsers()} className="text-xs text-primary underline">
          — Erneut laden
        </button>
      );
    }
    return <span className="text-gray-400">—</span>;
  };

  const handleEdit = (user: User) => {
    // user-14: bei geändertem, ungespeichertem Formular erst nachfragen
    const open = () => {
      setEditingUser(user);
      setShowForm(true);
      // Formular liegt oberhalb der Tabelle: in den Blick holen und fokussieren
      setTimeout(() => {
        const el = formRef.current;
        if (!el) return;
        el.scrollIntoView?.({ behavior: 'smooth', block: 'start' });
        el.querySelector<HTMLElement>('input, select, textarea')?.focus({ preventScroll: true });
      }, 0);
    };
    if (showForm && editingUser && editingUser.id !== user.id) {
      confirm({
        title: 'Anderes Konto bearbeiten',
        message: 'Ungespeicherte Eingaben im geöffneten Formular gehen verloren. Trotzdem wechseln?',
        confirmLabel: 'Wechseln',
        variant: 'warning',
        onConfirm: open,
      });
      return;
    }
    open();
  };

  const handleFormSaved = () => {
    fetchUsers();
    setShowForm(false);
    setEditingUser(null);
  };

  const handleFormCancel = () => {
    setShowForm(false);
    setEditingUser(null);
  };

  // Task 6 (#Wochenstunden-anpassen): UserForm's "Arbeitszeit anpassen…"
  // button opens the SAME modal instance as the clock icon in the table below
  // — one Wochenstunden-UI, reachable from two places.
  const handleOpenHoursHistory = (user: User) => {
    setHoursModalUser(user);
  };

  // Release-Review 1.17.0 (Fund 2, MEDIUM): a PREVIOUS version of this file
  // replaced `editingUser` wholesale with the fresh object from `users` after
  // every fetchUsers() (incl. the Wochenstunden-/Carryover-Dialogs' onChanged,
  // which fire WHILE the form is still open). Since axios returns new object
  // references on every refetch, that swap fired on EVERY refetch and, via
  // UserForm's `useEffect(..., [editUser])`, rebuilt `formData` from scratch —
  // silently discarding whatever the admin had typed but not yet saved
  // (incl. resetting overtime_carryover/vacation_carryover to 0). Fixed by NOT
  // replacing `editingUser` at all while the form is open (its reference now
  // stays stable, exactly like before the Wochenstunden-Dialog existed) and
  // instead feeding UserForm's read-only weekly-hours display the fresh value
  // through the narrow `displayWeeklyHours` prop below — that value alone can
  // go stale without wiping the rest of the form.
  const freshEditingUser = editingUser ? users.find((u) => u.id === editingUser.id) : undefined;
  // Gesamtreview 1.20 (Fund 25): alle display*-Werte aus dem heute gültigen Stand.
  const freshToday = freshEditingUser ? scheduleToday(freshEditingUser) : undefined;
  const displayWeeklyHours = freshToday?.weekly_hours;

  // Task-11-Review Fix-Runde 1 (Important): dasselbe Muster für die fünf
  // Tageswerte des Tagesplans — UserForm's read-only Wochenstunden-Box (#431)
  // zeigt bei individuellem Tagesplan Tagesbreakdown + Summe zusammen; ohne
  // einen ebenso frischen Breakdown widersprach sich die Box nach „Dialog
  // öffnen → Tagesplan ändern → speichern" bei weiterhin offenem Formular
  // (Summe frisch über displayWeeklyHours, Aufschlüsselung eingefroren aus
  // dem beim Öffnen gesetzten formData). `editingUser` bleibt weiterhin
  // unangetastet — nur diese schmalen Werte werden nachgeführt.
  const displayDayHours = freshToday
    ? [
      freshToday.hours_monday,
      freshToday.hours_tuesday,
      freshToday.hours_wednesday,
      freshToday.hours_thursday,
      freshToday.hours_friday,
    ]
    : undefined;

  // Abschluss-Review #431, Fund 3 (Important): dasselbe Muster für die beiden
  // übrigen soll-treibenden Felder, die der Dialog schreibt. `_sync_user_from_change`
  // spiegelt sie bei einem Wirkungsdatum ≤ heute auf die User-Zeile zurück —
  // ohne Nachführung stand „20,0 h/Woche" neben „Arbeitstage pro Woche: 5",
  // während der Server längst 4 gespeichert hatte (und im Moduswechsel-Fall
  // „Einheitliche Tagesstunden" über einem frischen Tagesplan). Wieder
  // ausschließlich als schmale Anzeige-Props: `editingUser`/`formData` bleiben
  // unangetastet, sonst verwirft der Sync ungespeicherte Eingaben.
  const displayWorkDays = freshToday?.work_days_per_week;
  const displayUseDailySchedule = freshToday?.use_daily_schedule;
  // Spec 2026-10-08 (E62/12.2): dieselbe Bauart für die heute gültigen Blöcke.
  const displayBlocks = freshEditingUser ? (freshEditingUser.work_blocks_today ?? null) : undefined;
  // #613 (Review M5): ebenso der heute gültige Wechsel.
  const displayRotation = freshEditingUser ? (freshEditingUser.schedule_today?.rotation ?? null) : undefined;
  // F010: dieselbe Bauart für die fünf Vertragsfelder (Teil A).
  const displayContract = freshEditingUser ? contractToday(freshEditingUser) : undefined;

  const handleTotpReset = async (password: string): Promise<boolean> => {
    if (!totpResetUser) return false;
    try {
      await apiClient.post(`/admin/users/${totpResetUser.id}/totp-reset`, { password });
      toast.success(`Zwei-Faktor für ${totpResetUser.first_name} ${totpResetUser.last_name} zurückgesetzt`);
      setTotpResetUser(null);
      fetchUsers();
      return true;
    } catch (err) {
      toast.error(getErrorMessage(err, 'Zurücksetzen fehlgeschlagen'));
      return false;
    }
  };

  const handleSetPassword = (userId: string, name: string) => {
    setSetPasswordModal({ userId, userName: name });
  };

  // #370: read-only "Login als …" — view the app from the employee's perspective.
  const handleImpersonate = async (user: User) => {
    setImpersonatingId(user.id);
    try {
      await startImpersonation(user.id, `${user.first_name} ${user.last_name}`);
      navigate('/');
    } catch (err) {
      toast.error(getErrorMessage(err, 'Ansicht als Mitarbeiter:in fehlgeschlagen'));
    } finally {
      setImpersonatingId(null);
    }
  };

  const handleDeactivate = (userId: string, name: string) => {
    confirm({
      title: 'Benutzer deaktivieren',
      message: `${name} wirklich deaktivieren? Der Benutzer kann sich danach nicht mehr anmelden.`,
      confirmLabel: 'Deaktivieren',
      variant: 'danger',
      onConfirm: async () => {
        try {
          await apiClient.delete(`/admin/users/${userId}`);
          toast.success(`${name} deaktiviert`);
          fetchUsers();
        } catch (error: any) {
          toast.error(getErrorMessage(error, 'Fehler beim Deaktivieren'));
        }
      },
    });
  };

  const handleReactivateAdmin = async (password: string): Promise<boolean> => {
    if (!reactivateAdminUser) return false;
    const name = `${reactivateAdminUser.first_name} ${reactivateAdminUser.last_name}`;
    try {
      await apiClient.post(`/admin/users/${reactivateAdminUser.id}/reactivate`, { current_password: password });
      toast.success(`${name} reaktiviert`);
      setReactivateAdminUser(null);
      fetchUsers();
      return true;
    } catch (err) {
      toast.error(getErrorMessage(err, 'Fehler beim Reaktivieren'));
      return false;
    }
  };

  const handleReactivate = (user: User) => {
    if (user.role === 'admin') {
      setReactivateAdminUser(user);
      return;
    }
    const userId = user.id;
    const name = `${user.first_name} ${user.last_name}`;
    confirm({
      title: 'Benutzer reaktivieren',
      message: `${name} wieder aktivieren? Der Benutzer kann sich danach erneut anmelden.`,
      confirmLabel: 'Reaktivieren',
      variant: 'warning',
      onConfirm: async () => {
        try {
          await apiClient.post(`/admin/users/${userId}/reactivate`);
          toast.success(`${name} reaktiviert`);
          fetchUsers();
        } catch (error: any) {
          toast.error(getErrorMessage(error, 'Fehler beim Reaktivieren'));
        }
      },
    });
  };

  const handleToggleHidden = (userId: string, name: string, currentlyHidden: boolean) => {
    confirm({
      title: currentlyHidden ? 'Benutzer sichtbar schalten' : 'Benutzer ausblenden',
      message: currentlyHidden
        ? `${name} wieder in Berichten und Übersichten anzeigen?`
        : `${name} aus Berichten und Übersichten ausblenden? Der Benutzer kann sich weiterhin anmelden.`,
      confirmLabel: currentlyHidden ? 'Sichtbar schalten' : 'Ausblenden',
      variant: currentlyHidden ? 'warning' : 'danger',
      onConfirm: async () => {
        try {
          await apiClient.post(`/admin/users/${userId}/toggle-hidden`, null, { params: { hidden: !currentlyHidden } });
          toast.success(currentlyHidden ? `${name} ist jetzt sichtbar` : `${name} ausgeblendet`);
          fetchUsers();
        } catch (error: any) {
          toast.error(getErrorMessage(error, 'Fehler beim Ändern der Sichtbarkeit'));
        }
      },
    });
  };

  const handleAnonymize = (userId: string, name: string) => {
    confirm({
      title: 'Benutzer anonymisieren (DSGVO Art. 17)',
      message: `Soll ${name} gemäß DSGVO Art. 17 anonymisiert werden?\n\nDabei werden:\n• Name, Benutzername und E-Mail-Adresse unwiderruflich gelöscht\n• Notizen zu Abwesenheiten und Anträgen geleert\n• Zeiteinträge und Abwesenheiten bleiben für ArbZG §16 (2 Jahre) erhalten\n\nDieser Vorgang kann nicht rückgängig gemacht werden.`,
      confirmLabel: 'Jetzt anonymisieren',
      variant: 'warning',
      onConfirm: async () => {
        try {
          await apiClient.post(`/admin/users/${userId}/anonymize`);
          toast.success(`${name} wurde anonymisiert (Art. 17 DSGVO)`);
          fetchUsers();
        } catch (error: any) {
          toast.error(getErrorMessage(error, 'Fehler bei der Anonymisierung'));
        }
      },
    });
  };

  const handlePurge = (userId: string, name: string) => {
    confirm({
      title: 'Benutzer endgültig löschen (DSGVO Art. 17)',
      message: `Soll ${name} endgültig und unwiderruflich gelöscht werden?\n\nAlle verbleibenden Daten (Zeiteinträge, Abwesenheiten, Benutzerkonto) werden dauerhaft entfernt.\n\nDieser Vorgang kann NICHT rückgängig gemacht werden.`,
      confirmLabel: 'Endgültig löschen',
      variant: 'danger',
      onConfirm: async () => {
        try {
          await apiClient.delete(`/admin/users/${userId}/purge`);
          toast.success(`${name} wurde endgültig gelöscht (Art. 17 DSGVO)`);
          fetchUsers();
        } catch (error: any) {
          toast.error(getErrorMessage(error, 'Fehler beim Löschen'));
        }
      },
    });
  };

  // Sorting function
  const handleSort = (field: keyof User) => {
    if (sortField === field) {
      setSortDirection(sortDirection === 'asc' ? 'desc' : 'asc');
    } else {
      setSortField(field);
      setSortDirection('asc');
    }
  };

  // Filter and sort users
  const filteredAndSortedUsers = users
    .filter(user => {
      if (!filterText) return true;
      const searchLower = filterText.toLowerCase();
      return (
        user.first_name.toLowerCase().includes(searchLower) ||
        user.last_name.toLowerCase().includes(searchLower) ||
        user.username.toLowerCase().includes(searchLower) ||
        (user.email || '').toLowerCase().includes(searchLower)
      );
    })
    .sort((a, b) => {
      if (!sortField) return 0;

      // Fund 25: „Wochenstd." sortiert nach dem angezeigten (heute gültigen) Wert.
      // F011: „Stundenzählung" ebenso nach dem heute gültigen Snapshot.
      const shownValue = (u: User) => (
        sortField === 'weekly_hours' ? scheduleToday(u).weekly_hours
          : sortField === 'track_hours' ? contractToday(u).track_hours
            : u[sortField]);
      const aValue = shownValue(a);
      const bValue = shownValue(b);

      if (aValue === undefined || bValue === undefined) return 0;

      let comparison = 0;
      if (typeof aValue === 'string' && typeof bValue === 'string') {
        comparison = aValue.localeCompare(bValue);
      } else if (typeof aValue === 'number' && typeof bValue === 'number') {
        comparison = aValue - bValue;
      } else if (typeof aValue === 'boolean' && typeof bValue === 'boolean') {
        comparison = (aValue === bValue) ? 0 : aValue ? 1 : -1;
      }

      return sortDirection === 'asc' ? comparison : -comparison;
    });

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
      {/* R1-C-01: auf dem Handy stapeln und umbrechen statt rechts abschneiden */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-8">
        <div>
          <h1 className="text-3xl font-bold text-gray-900">Benutzerverwaltung</h1>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-2 text-sm text-gray-600 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={showInactive}
              onChange={(e) => setShowInactive(e.target.checked)}
              className="w-4 h-4 text-primary border-gray-300 rounded-sm focus:ring-primary"
            />
            Inaktive anzeigen
          </label>
          <label className="flex items-center gap-2 text-sm text-gray-600 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={showHidden}
              onChange={(e) => setShowHidden(e.target.checked)}
              className="w-4 h-4 text-primary border-gray-300 rounded-sm focus:ring-primary"
            />
            Ausgeblendete anzeigen
          </label>
          <button
            onClick={() => {
              if (showForm) {
                handleFormCancel();
              } else {
                setEditingUser(null);
                setShowForm(true);
              }
            }}
            className="bg-primary hover:bg-primary-dark text-white px-4 py-2 rounded-lg flex items-center space-x-2 transition"
          >
            {showForm ? <X size={20} /> : <Plus size={20} />}
            <span>{showForm ? 'Abbrechen' : 'Neue:r Mitarbeiter:in'}</span>
          </button>
        </div>
      </div>

      {/* Jede neu geladene Liste fragt neu: angelegte, geänderte und entfernte Personen zählen mit. */}
      {users.length > 0 && <VacationStartNotice refreshKey={users} onSaved={fetchUsers} />}

      {(() => {
        const affected = users.filter((u) => evenScheduleInfo[u.id]);
        if (affected.length === 0) return null;
        return (
          <div role="status" className="mb-6 p-4 bg-amber-50 border border-amber-200 rounded-lg text-sm text-amber-900">
            <p className="font-medium">
              Tagessoll prüfen: {affected.map((u) => `${u.first_name} ${u.last_name}`).join(', ')}
            </p>
            <p className="mt-1">
              Der Vertrag steht auf „Gleichmäßig“ mit weniger als 5 Arbeitstagen. Das Tagessoll gilt dann an allen
              fünf Werktagen, das Soll ist höher als die Wochenstunden. Stellen Sie über „Bearbeiten“ und
              „Arbeitszeit anpassen…“ auf „Nach Tagen“ oder „Nach Arbeitsblöcken“ um.
            </p>
            <ul className="mt-2 list-disc pl-5">
              {affected.map((u) => (
                <li key={u.id}>{`${u.first_name} ${u.last_name}: ${evenScheduleInfo[u.id]}`}</li>
              ))}
            </ul>
          </div>
        );
      })()}

      {(() => {
        // R2-D-01: Hinweis je Person und Jahr, solange die Unterschreitung besteht.
        const affected = users.filter((u) => vacationMinimumInfo[u.id]?.length);
        if (affected.length === 0) return null;
        return (
          <div role="status" data-testid="vacation-minimum-banner"
            className="mb-6 p-4 bg-amber-50 border border-amber-200 rounded-lg text-sm text-amber-900">
            <p className="font-medium">Urlaubsanspruch unter dem gesetzlichen Mindesturlaub</p>
            <p className="mt-1">
              PraxisZeit rechnet den eingetragenen Urlaub unverändert weiter. Prüfen Sie den Anspruch und ergänzen Sie
              fehlende Tage bei Bedarf für das betroffene Jahr.
            </p>
            <ul className="mt-2 space-y-2">
              {affected.flatMap((u) => vacationMinimumInfo[u.id].map((w) => (
                <li key={`${u.id}-${w.year}`} className="flex flex-col sm:flex-row sm:items-start gap-2">
                  <span className="flex-1">
                    <span className="font-medium">{`${u.first_name} ${u.last_name}`}</span>: {w.text}
                  </span>
                  <button
                    type="button"
                    onClick={() => setSupplementTarget({ user: u, warning: w })}
                    className="shrink-0 px-3 py-1.5 bg-white border border-amber-300 rounded-lg text-amber-900 hover:bg-amber-100 transition"
                    aria-label={`Urlaub ergänzen ${w.year}: ${u.first_name} ${u.last_name}`}
                  >
                    Urlaub ergänzen
                  </button>
                </li>
              )))}
            </ul>
          </div>
        );
      })()}

      {/* User Form */}
      {showForm && (
        <div ref={formRef}>
        <UserForm
          editUser={editingUser}
          onSaved={handleFormSaved}
          onCancel={handleFormCancel}
          onOpenHoursHistory={handleOpenHoursHistory}
          displayWeeklyHours={displayWeeklyHours}
          displayDayHours={displayDayHours}
          displayWorkDays={displayWorkDays}
          displayUseDailySchedule={displayUseDailySchedule}
          displayBlocks={displayBlocks}
          displayRotation={displayRotation}
          displayContract={displayContract}
        />
        </div>
      )}

      {/* Filter Input */}
      <div className="bg-white rounded-xl shadow-xs border border-gray-200 p-4 mb-4">
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" size={20} />
          <input
            aria-label="Mitarbeitende suchen"
            type="text"
            placeholder="Suche nach Name oder Benutzername..."
            value={filterText}
            onChange={(e) => setFilterText(e.target.value)}
            className="w-full pl-10 pr-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary focus:border-transparent"
          />
        </div>
      </div>

      {/* Users Table/Cards */}
      <div className="bg-white rounded-xl shadow-xs border border-gray-200 overflow-hidden">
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
                  onClick={() => handleSort('username')}
                >
                  <div className="flex items-center space-x-1">
                    <span>Benutzername</span>
                    {sortField === 'username' && (
                      sortDirection === 'asc' ? <ArrowUp size={14} /> : <ArrowDown size={14} />
                    )}
                  </div>
                </th>
                <th
                  className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase cursor-pointer hover:bg-gray-100 transition"
                  onClick={() => handleSort('role')}
                >
                  <div className="flex items-center space-x-1">
                    <span>Rolle</span>
                    {sortField === 'role' && (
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
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Arbeitstage</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Urlaubskonto</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Überstunden (JTD)</th>
                <th
                  className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase cursor-pointer hover:bg-gray-100 transition"
                  onClick={() => handleSort('track_hours')}
                >
                  <div className="flex items-center space-x-1">
                    <span>Stundenzählung</span>
                    {sortField === 'track_hours' && (
                      sortDirection === 'asc' ? <ArrowUp size={14} /> : <ArrowDown size={14} />
                    )}
                  </div>
                </th>
                <th
                  className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase cursor-pointer hover:bg-gray-100 transition"
                  onClick={() => handleSort('is_active')}
                >
                  <div className="flex items-center space-x-1">
                    <span>Status</span>
                    {sortField === 'is_active' && (
                      sortDirection === 'asc' ? <ArrowUp size={14} /> : <ArrowDown size={14} />
                    )}
                  </div>
                </th>
                <th className="px-6 py-3 text-right text-xs font-medium text-gray-500 uppercase">Aktionen</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200">
              {loading ? (
                <tr>
                  <td colSpan={10} className="px-6 py-4 text-center text-gray-500">
                    Lade Benutzer...
                  </td>
                </tr>
              ) : filteredAndSortedUsers.length === 0 ? (
                <tr>
                  <td colSpan={10} className="px-6 py-4 text-center text-gray-500">
                    {filterText ? 'Keine Benutzer gefunden' : 'Keine Benutzer vorhanden'}
                  </td>
                </tr>
              ) : (
                filteredAndSortedUsers.map((user) => (
                  <tr key={user.id} className={`hover:bg-gray-50 ${!user.is_active ? 'opacity-50' : ''} ${user.is_hidden ? 'bg-gray-50/70' : ''}`}>
                    <td className="px-6 py-4">
                      <div className="text-sm font-medium text-gray-900">{user.last_name}, {user.first_name}</div>
                      {(user.first_work_day || user.last_work_day) && (
                        <div className="text-xs text-gray-400 mt-0.5">
                          {user.first_work_day && <span>ab {new Date(user.first_work_day + 'T00:00:00').toLocaleDateString('de-DE')}</span>}
                          {user.first_work_day && user.last_work_day && <span> — </span>}
                          {user.last_work_day && <span>bis {new Date(user.last_work_day + 'T00:00:00').toLocaleDateString('de-DE')}</span>}
                        </div>
                      )}
                    </td>
                    <td className="px-6 py-4 text-sm text-gray-600">{user.username}</td>
                    <td className="px-6 py-4 text-sm text-gray-900">
                      {user.role === 'admin' ? 'Admin' : 'Mitarbeiter:in'}
                    </td>
                    <td className="px-6 py-4 text-sm text-gray-900">{weeklyHoursLabel(scheduleToday(user))}</td>
                    <td className="px-6 py-4 text-sm text-gray-900">{scheduleToday(user).work_days_per_week} Tage/Wo</td>
                    <td className="px-6 py-4 text-sm">
                      {vacationInfo[user.id] ? (
                        <div className="space-y-1">
                          <div className="flex items-center space-x-2">
                            <span className="text-gray-600">Budget:</span>
                            <span className="font-medium text-gray-900">
                              {formatDecimalDe(vacationInfo[user.id].budget_days)} Tage
                            </span>
                          </div>
                          <div className="flex items-center space-x-2">
                            <span className="text-gray-600">Genommen:</span>
                            <span className="font-medium text-orange-700">
                              {formatFixedDe(vacationInfo[user.id].used_days ?? 0, 1)} Tage
                            </span>
                          </div>
                          {(vacationInfo[user.id].taken_before_days ?? 0) > 0 && (
                            <div className="text-xs text-gray-600">
                              {`davon vor dem Start: ${formatDayCount(vacationInfo[user.id].taken_before_days!)}`}
                            </div>
                          )}
                          <div className="flex items-center space-x-2">
                            <span className="text-gray-600">Übrig:</span>
                            <span className={`font-semibold ${
                              vacationInfo[user.id].remaining_days > 5
                                ? 'text-green-700'
                                : vacationInfo[user.id].remaining_days > 0
                                ? 'text-yellow-700'
                                : 'text-red-600'
                            }`}>
                              {formatFixedDe(vacationInfo[user.id].remaining_days ?? 0, 1)} Tage
                            </span>
                          </div>
                          {/* Progress bar */}
                          <div className="w-full bg-gray-200 rounded-full h-2 mt-2">
                            <div
                              className={`h-2 rounded-full ${
                                vacationInfo[user.id].remaining_days > 5
                                  ? 'bg-green-500'
                                  : vacationInfo[user.id].remaining_days > 0
                                  ? 'bg-yellow-500'
                                  : 'bg-red-500'
                              }`}
                              style={{
                                // Review R3: guard budget_days===0 (new MA / no
                                // prorated entitlement yet) — the bare division
                                // yields NaN%, which browsers drop, leaving the
                                // bar at full width (looks like 100% remaining).
                                // Clamp to [0,100] (carryover can exceed budget).
                                width: `${vacationInfo[user.id].budget_days > 0
                                  ? Math.min(100, Math.max(0, (vacationInfo[user.id].remaining_days / vacationInfo[user.id].budget_days) * 100))
                                  : 0}%`
                              }}
                            ></div>
                          </div>
                        </div>
                      ) : (
                        overviewPlaceholder()
                      )}
                    </td>
                    <td className="px-6 py-4 text-sm">
                      {/* #194: JTD-Überstundensaldo */}
                      {overtimeInfo[user.id] ? (
                        overtimeInfo[user.id].track_hours ? (
                          <span className={`font-semibold ${
                            overtimeInfo[user.id].overtime > 0
                              ? 'text-green-700'
                              : overtimeInfo[user.id].overtime < 0
                              ? 'text-red-600'
                              : 'text-gray-600'
                          }`}>
                            {overtimeInfo[user.id].overtime > 0 ? '+' : ''}{formatHoursHM(overtimeInfo[user.id].overtime)}
                          </span>
                        ) : (
                          <span className="text-gray-400" title="Keine Stundenzählung">—</span>
                        )
                      ) : (
                        overviewPlaceholder()
                      )}
                      {/* #377 §2 Abs.2 MiLoG: weiche Arbeitszeitkonto-Warnung */}
                      {milogInfo[user.id]?.length > 0 && (
                        <span
                          className="ml-2 inline-block"
                          title={milogInfo[user.id].map(stripWarningCode).join('\n')}
                        >
                          <Badge variant="warning">MiLoG</Badge>
                        </span>
                      )}
                      {evenScheduleInfo[user.id] && (
                        <span className="ml-2 inline-block" title={evenScheduleInfo[user.id]}>
                          <Badge variant="warning">Tagessoll prüfen</Badge>
                        </span>
                      )}
                      {vacationMinimumInfo[user.id]?.length > 0 && (
                        <span className="ml-2 inline-block"
                          title={vacationMinimumInfo[user.id].map((w) => w.text).join('\n')}>
                          <Badge variant="warning">Mindesturlaub</Badge>
                        </span>
                      )}
                      {/* #376 Kind krank §45 SGB V: Jahresverbrauch je MA */}
                      {childSickInfo[user.id]?.used > 0 && (
                        <div
                          className={`mt-1 text-xs ${
                            childSickInfo[user.id].used > childSickInfo[user.id].cap
                              ? 'text-red-600 font-medium'
                              : 'text-gray-500'
                          }`}
                          title={`Kind krank (§45 SGB V): ${formatFixedDe(childSickInfo[user.id].used, 1)} von ${childSickInfo[user.id].cap} Tagen ${todayBerlin().slice(0, 4)} verbraucht`}
                        >
                          Kind krank: {formatFixedDe(childSickInfo[user.id].used, 1)}/{childSickInfo[user.id].cap}
                        </div>
                      )}
                    </td>
                    <td className="px-6 py-4 text-sm">
                      {contractToday(user).track_hours ? (
                        <span className="text-green-700">✓ Aktiv</span>
                      ) : (
                        <span className="text-gray-500">✗ Deaktiviert</span>
                      )}
                    </td>
                    <td className="px-6 py-4 text-sm">
                      <div className="flex flex-col gap-1">
                        {user.is_active ? (
                          <span className="text-green-700">Aktiv</span>
                        ) : (
                          <span className="text-red-600">Inaktiv</span>
                        )}
                        {user.is_hidden && (
                          <span className="text-gray-400 text-xs flex items-center gap-1">
                            <EyeOff size={11} /> Ausgeblendet
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-6 py-4 text-right text-sm space-x-1">
                      {/* Journal button */}
                      <button
                        onClick={() => navigate(`/admin/users/${user.id}/journal`)}
                        className="text-blue-600 hover:text-blue-800 inline-flex items-center justify-center min-w-6 min-h-6 align-middle"
                        title="Monatsjournal anzeigen"
                      >
                        <BookOpen size={16} />
                      </button>
                      {/* #370: read-only "Login als …" — nur aktive Mitarbeiter:innen */}
                      {user.role !== 'admin' && user.is_active && (
                        <button
                          onClick={() => handleImpersonate(user)}
                          disabled={impersonatingId === user.id}
                          className="text-indigo-600 hover:text-indigo-800 disabled:opacity-40 inline-flex items-center justify-center min-w-6 min-h-6 align-middle"
                          title="Als diese:n Mitarbeiter:in ansehen (nur Lesen)"
                        >
                          <LogIn size={16} />
                        </button>
                      )}
                      <button
                        onClick={() => handleEdit(user)}
                        className="text-primary hover:text-primary-dark inline-flex items-center justify-center min-w-6 min-h-6 align-middle"
                        title="Bearbeiten"
                      >
                        <Edit2 size={16} />
                      </button>
                      <button
                        onClick={() => setHoursModalUser(user)}
                        className="text-blue-600 hover:text-blue-800 inline-flex items-center justify-center min-w-6 min-h-6 align-middle"
                        title="Arbeitszeit & Wochenstunden"
                        aria-label={`Arbeitszeit & Wochenstunden für ${user.first_name} ${user.last_name}`}
                      >
                        <Clock size={16} />
                      </button>
                      <button
                        onClick={() => setCarryoverUser(user)}
                        className="text-teal-700 hover:text-teal-800 inline-flex items-center justify-center min-w-6 min-h-6 align-middle"
                        title="Vorjahresübernahme"
                      >
                        <ArrowLeftRight size={16} />
                      </button>
                      <button
                        onClick={() => setPayoutUser(user)}
                        className="text-green-700 hover:text-green-800 inline-flex items-center justify-center min-w-6 min-h-6 align-middle"
                        title="Stunden auszahlen"
                        aria-label={`Stunden auszahlen für ${user.first_name} ${user.last_name}`}
                      >
                        <Banknote size={16} />
                      </button>
{user.id !== currentUserId && (
                      <button
                        onClick={() => handleSetPassword(user.id, `${user.first_name} ${user.last_name}`)}
                        className="text-orange-700 hover:text-orange-800 inline-flex items-center justify-center min-w-6 min-h-6 align-middle"
                        title="Passwort setzen"
                      >
                        <Key size={16} />
                      </button>
)}
                      {user.totp_enabled && user.id !== currentUserId && (
                        <button
                          onClick={() => setTotpResetUser(user)}
                          className="text-orange-700 hover:text-orange-800 inline-flex items-center justify-center min-w-6 min-h-6 align-middle"
                          title="Zwei-Faktor zurücksetzen"
                          aria-label={`Zwei-Faktor für ${user.first_name} ${user.last_name} zurücksetzen`}
                        >
                          <ShieldOff size={16} />
                        </button>
                      )}
                      {user.is_active ? (
user.id !== currentUserId ? (
                        <button
                          onClick={() => handleDeactivate(user.id, `${user.first_name} ${user.last_name}`)}
                          className="text-red-600 hover:text-red-800 inline-flex items-center justify-center min-w-6 min-h-6 align-middle"
                          title="Deaktivieren"
                        >
                          <UserX size={16} />
                        </button>
) : null
                      ) : (
                        <button
                          onClick={() => handleReactivate(user)}
                          className="text-green-700 hover:text-green-800 inline-flex items-center justify-center min-w-6 min-h-6 align-middle"
                          title="Reaktivieren"
                        >
                          <UserCheck size={16} />
                        </button>
                      )}
                      <button
                        onClick={() => handleToggleHidden(user.id, `${user.first_name} ${user.last_name}`, user.is_hidden)}
                        className={`${user.is_hidden ? 'text-gray-400 hover:text-gray-600' : 'text-gray-500 hover:text-gray-700'} inline-flex items-center justify-center min-w-6 min-h-6 align-middle`}
                        title={user.is_hidden ? 'Sichtbar schalten' : 'Ausblenden'}
                      >
                        {user.is_hidden ? <Eye size={16} /> : <EyeOff size={16} />}
                      </button>
                      {!user.is_active && !user.username.startsWith('deleted_') && (() => {
                        const remaining = graceRemainingDays(user.deactivated_at);
                        return remaining > 0 ? (
                          <span
                            className="inline-flex items-center gap-1 text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-sm px-1.5 py-0.5 cursor-default"
                            title={`Sperrfrist: Anonymisierung erst in ${remaining} Tag(en) möglich`}
                          >
                            🔒 {remaining}d
                          </span>
                        ) : (
                          <button
                            onClick={() => handleAnonymize(user.id, `${user.first_name} ${user.last_name}`)}
                            className="text-amber-700 hover:text-amber-800 inline-flex items-center justify-center min-w-6 min-h-6 align-middle"
                            title="Anonymisieren (DSGVO Art. 17)"
                          >
                            <UserMinus size={16} />
                          </button>
                        );
                      })()}
                      {!user.is_active && user.username.startsWith('deleted_') && (
                        <button
                          onClick={() => handlePurge(user.id, `${user.first_name} ${user.last_name}`)}
                          className="text-red-700 hover:text-red-900 inline-flex items-center justify-center min-w-6 min-h-6 align-middle"
                          title="Endgültig löschen (DSGVO Art. 17)"
                        >
                          <Trash2 size={16} />
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Mobile Cards */}
        <div className="lg:hidden">
          {loading ? (
            <div className="p-6">
              <LoadingSpinner text="Lade Benutzer..." />
            </div>
          ) : filteredAndSortedUsers.length === 0 ? (
            <div className="p-6 text-center text-gray-500">
              {filterText ? 'Keine Benutzer gefunden' : 'Keine Benutzer vorhanden'}
            </div>
          ) : (
            <div className="divide-y divide-gray-200">
              {filteredAndSortedUsers.map((user) => (
                <div key={user.id} className={`p-4 ${!user.is_active ? 'opacity-50' : ''} ${user.is_hidden ? 'bg-gray-50/70' : ''}`}>
                  <div className="flex justify-between items-start mb-3">
                    <div className="flex-1">
                      <p className="font-medium text-gray-900">
                        {user.last_name}, {user.first_name}
                      </p>
                      <p className="text-sm text-gray-600">{user.username}</p>
                      <div className="flex items-center space-x-2 mt-2 flex-wrap gap-1">
                        <Badge variant={user.role === 'admin' ? 'info' : 'default'} size="sm">
                          {user.role === 'admin' ? 'Admin' : 'Mitarbeiter'}
                        </Badge>
                        <Badge variant={user.is_active ? 'success' : 'error'} size="sm">
                          {user.is_active ? 'Aktiv' : 'Inaktiv'}
                        </Badge>
                        {user.is_hidden && (
                          <Badge variant="default" size="sm">
                            <span className="flex items-center gap-1"><EyeOff size={10} /> Ausgeblendet</span>
                          </Badge>
                        )}
                        {evenScheduleInfo[user.id] && (
                          <Badge variant="warning" size="sm">Tagessoll prüfen</Badge>
                        )}
                        {vacationMinimumInfo[user.id]?.length > 0 && (
                          <Badge variant="warning" size="sm">Mindesturlaub</Badge>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2 text-sm mb-3">
                    <div>
                      <span className="text-gray-500 block">Wochenstunden</span>
                      <p className="font-medium">{weeklyHoursLabel(scheduleToday(user))}</p>
                    </div>
                    <div>
                      <span className="text-gray-500 block">Arbeitstage</span>
                      <p className="font-medium">{scheduleToday(user).work_days_per_week}/Wo</p>
                    </div>
                    {user.first_work_day && (
                      <div>
                        <span className="text-gray-500 block">Erster Arbeitstag</span>
                        <p className="font-medium">{new Date(user.first_work_day + 'T00:00:00').toLocaleDateString('de-DE')}</p>
                      </div>
                    )}
                    {user.last_work_day && (
                      <div>
                        <span className="text-gray-500 block">Letzter Arbeitstag</span>
                        <p className="font-medium">{new Date(user.last_work_day + 'T00:00:00').toLocaleDateString('de-DE')}</p>
                      </div>
                    )}
                  </div>

                  {vacationInfo[user.id] && (
                    <div className="bg-gray-50 rounded-lg p-3 mb-3 text-sm">
                      <p className="font-medium text-gray-700 mb-2">Urlaubskonto</p>
                      <div className="space-y-1">
                        <div className="flex justify-between">
                          <span className="text-gray-600">Budget:</span>
                          <span className="font-medium">{formatDecimalDe(vacationInfo[user.id].budget_days)} Tage</span>
                        </div>
                        {(vacationInfo[user.id].taken_before_days ?? 0) > 0 && (
                          <div className="flex justify-between">
                            <span className="text-gray-600">Vor dem Start genommen:</span>
                            <span className="font-medium">{formatDayCount(vacationInfo[user.id].taken_before_days!)}</span>
                          </div>
                        )}
                        <div className="flex justify-between">
                          <span className="text-gray-600">Übrig:</span>
                          <span className={`font-semibold ${
                            vacationInfo[user.id].remaining_days > 5
                              ? 'text-green-700'
                              : vacationInfo[user.id].remaining_days > 0
                              ? 'text-yellow-700'
                              : 'text-red-600'
                          }`}>
                            {formatFixedDe(vacationInfo[user.id].remaining_days ?? 0, 1)} Tage
                          </span>
                        </div>
                      </div>
                    </div>
                  )}

                  <div className="flex flex-wrap gap-2">
                    <button
                      onClick={() => navigate(`/admin/users/${user.id}/journal`)}
                      className="p-2 bg-blue-50 text-blue-600 rounded-lg hover:bg-blue-100 transition"
                      aria-label="Monatsjournal anzeigen"
                      title="Monatsjournal anzeigen"
                    >
                      <BookOpen size={16} />
                    </button>
                    <button
                      onClick={() => handleEdit(user)}
                      className="flex-1 flex items-center justify-center space-x-2 px-3 py-2 bg-primary text-white rounded-lg hover:bg-primary-dark transition"
                      aria-label={`${user.first_name} ${user.last_name} bearbeiten`}
                    >
                      <Edit2 size={16} />
                      <span>Bearbeiten</span>
                    </button>
                    <button
                      onClick={() => setHoursModalUser(user)}
                      className="p-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 transition"
                      aria-label="Arbeitszeit & Wochenstunden anzeigen"
                      title="Arbeitszeit & Wochenstunden"
                    >
                      <Clock size={16} />
                    </button>
                    <button
                      onClick={() => setCarryoverUser(user)}
                      className="p-2 bg-teal-50 text-teal-700 rounded-lg hover:bg-teal-100 transition"
                      aria-label="Vorjahresübernahme"
                      title="Vorjahresübernahme"
                    >
                      <ArrowLeftRight size={16} />
                    </button>
                    <button
                      onClick={() => setPayoutUser(user)}
                      className="p-2 bg-green-50 text-green-700 rounded-lg hover:bg-green-100 transition"
                      aria-label="Stunden auszahlen"
                      title="Stunden auszahlen"
                    >
                      <Banknote size={16} />
                    </button>
{user.id !== currentUserId && (
                    <button
                      onClick={() => handleSetPassword(user.id, `${user.first_name} ${user.last_name}`)}
                      className="p-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 transition"
                      aria-label="Passwort setzen"
                      title="Passwort setzen"
                    >
                      <Key size={16} />
                    </button>
)}
                    {user.totp_enabled && user.id !== currentUserId && (
                      <button
                        onClick={() => setTotpResetUser(user)}
                        className="p-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 transition"
                        aria-label={`Zwei-Faktor für ${user.first_name} ${user.last_name} zurücksetzen`}
                        title="Zwei-Faktor zurücksetzen"
                      >
                        <ShieldOff size={16} />
                      </button>
                    )}
                    {user.is_active ? (
user.id !== currentUserId ? (
                      <button
                        onClick={() => handleDeactivate(user.id, `${user.first_name} ${user.last_name}`)}
                        className="p-2 bg-red-50 text-red-600 rounded-lg hover:bg-red-100 transition"
                        aria-label="Benutzer deaktivieren"
                        title="Deaktivieren"
                      >
                        <UserX size={16} />
                      </button>
) : null
                    ) : (
                      <button
                        onClick={() => handleReactivate(user)}
                        className="p-2 bg-green-50 text-green-700 rounded-lg hover:bg-green-100 transition"
                        aria-label="Benutzer reaktivieren"
                        title="Reaktivieren"
                      >
                        <UserCheck size={16} />
                      </button>
                    )}
                    <button
                      onClick={() => handleToggleHidden(user.id, `${user.first_name} ${user.last_name}`, user.is_hidden)}
                      className="p-2 bg-gray-100 text-gray-600 rounded-lg hover:bg-gray-200 transition"
                      aria-label={user.is_hidden ? 'Sichtbar schalten' : 'Ausblenden'}
                      title={user.is_hidden ? 'Sichtbar schalten' : 'Ausblenden'}
                    >
                      {user.is_hidden ? <Eye size={16} /> : <EyeOff size={16} />}
                    </button>
                    {!user.is_active && !user.username.startsWith('deleted_') && (() => {
                      const remaining = graceRemainingDays(user.deactivated_at);
                      return remaining > 0 ? (
                        <div
                          className="flex items-center gap-1 px-2 py-1.5 bg-amber-50 border border-amber-200 rounded-lg text-xs text-amber-700 cursor-default"
                          title={`Sperrfrist: Anonymisierung erst in ${remaining} Tag(en) möglich`}
                        >
                          🔒 Sperrfrist: {remaining}d
                        </div>
                      ) : (
                        <button
                          onClick={() => handleAnonymize(user.id, `${user.first_name} ${user.last_name}`)}
                          className="p-2 bg-amber-50 text-amber-700 rounded-lg hover:bg-amber-100 transition"
                          aria-label="Anonymisieren (DSGVO Art. 17)"
                          title="Anonymisieren"
                        >
                          <UserMinus size={16} />
                        </button>
                      );
                    })()}
                    {!user.is_active && user.username.startsWith('deleted_') && (
                      <button
                        onClick={() => handlePurge(user.id, `${user.first_name} ${user.last_name}`)}
                        className="p-2 bg-red-100 text-red-700 rounded-lg hover:bg-red-200 hover:text-red-800 transition"
                        aria-label="Endgültig löschen (DSGVO Art. 17)"
                        title="Endgültig löschen"
                      >
                        <Trash2 size={16} />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Working Hours History Modal */}
      {hoursModalUser && (
        <WorkingHoursModal
          userId={hoursModalUser.id}
          userName={`${hoursModalUser.first_name} ${hoursModalUser.last_name}`}
          currentWeeklyHours={hoursModalUser.weekly_hours}
          // #431: der Dialog ändert den VOLLSTÄNDIGEN Vertrags-Snapshot
          // (Modus, Tageswerte, Arbeitstage) — er braucht ihn deshalb auch als
          // Ausgangsstand, solange es noch keine Historie gibt.
          currentUseDailySchedule={hoursModalUser.use_daily_schedule}
          currentDayHours={[
            hoursModalUser.hours_monday,
            hoursModalUser.hours_tuesday,
            hoursModalUser.hours_wednesday,
            hoursModalUser.hours_thursday,
            hoursModalUser.hours_friday,
          ]}
          currentWorkDays={hoursModalUser.work_days_per_week}
          // Spec 2026-10-08 (12.1): heute gültige Blöcke und Stundenzählung —
          // ohne Stundenzählung kein Block-Modus (P24).
          currentBlocks={hoursModalUser.work_blocks_today ?? null}
          // #613: Wechsel alle N Wochen — der Dialog öffnet dann mit dem Wechsel.
          currentRotation={hoursModalUser.schedule_today?.rotation ?? null}
          trackHours={contractToday(hoursModalUser).track_hours}
          // Teil A (Task 13): Anspruch, Stundenzählung und Minijob-Felder des
          // heute gültigen Snapshots — Rückfall wie die Stunden oben. Daraus
          // liest der Dialog auch „geplante Anwesenheit" (Fund 14, F051).
          currentContract={contractToday(hoursModalUser)}
          // Plan 2026-11-21 (Task 5): Hinweis „Ab erstem Arbeitstag übernehmen".
          firstWorkDay={hoursModalUser.first_work_day}
          onClose={() => setHoursModalUser(null)}
          onChanged={fetchUsers}
        />
      )}

      <PasswordConfirmDialog
        isOpen={totpResetUser !== null}
        title="Zwei-Faktor zurücksetzen"
        message={totpResetUser ? `Die Zwei-Faktor-Anmeldung von ${totpResetUser.first_name} ${totpResetUser.last_name} wird abgeschaltet (z. B. Handy verloren). Die Person wird abgemeldet, meldet sich danach nur mit dem Passwort an und richtet Zwei-Faktor im Profil neu ein. Der Vorgang wird unter „Konto-Vorgänge“ protokolliert.` : ''}
        confirmLabel="Zurücksetzen"
        onSubmit={handleTotpReset}
        onCancel={() => setTotpResetUser(null)}
      />

      <PasswordConfirmDialog
        isOpen={reactivateAdminUser !== null}
        title="Verwaltungskonto reaktivieren"
        message={reactivateAdminUser ? `${reactivateAdminUser.first_name} ${reactivateAdminUser.last_name} ist ein Administrator-Konto und erhält damit wieder Zugriff auf alle Daten der Praxis. Zur Bestätigung bitte Ihr eigenes Passwort eingeben (nicht das Passwort des Kontos). Der Vorgang wird unter „Konto-Vorgänge“ protokolliert.` : ''}
        confirmLabel="Reaktivieren"
        onSubmit={handleReactivateAdmin}
        onCancel={() => setReactivateAdminUser(null)}
      />

      {/* Set Password Modal */}
      {setPasswordModal && (
        <SetPasswordModal
          userId={setPasswordModal.userId}
          userName={setPasswordModal.userName}
          onClose={() => setSetPasswordModal(null)}
        />
      )}

      {/* R2-D-01: Urlaub ergänzen */}
      {supplementTarget && (
        <VacationSupplementModal
          userId={supplementTarget.user.id}
          userName={`${supplementTarget.user.first_name} ${supplementTarget.user.last_name}`}
          warning={supplementTarget.warning}
          current={supplementTarget.current}
          onClose={() => setSupplementTarget(null)}
          onSaved={(ws) => applySupplementWarnings(supplementTarget.user.id, ws)}
        />
      )}

      {/* Carryover Modal */}
      {carryoverUser && (
        <CarryoverModal
          userId={carryoverUser.id}
          userName={`${carryoverUser.first_name} ${carryoverUser.last_name}`}
          onClose={() => setCarryoverUser(null)}
          onSaved={fetchUsers}
          onEditSupplement={(current) => {
            setSupplementTarget({ user: carryoverUser, current });
            setCarryoverUser(null);
          }}
          onSupplementChanged={(ws) => applySupplementWarnings(carryoverUser.id, ws)}
        />
      )}

      {payoutUser && (
        <OvertimePayoutModal
          userId={payoutUser.id}
          userName={`${payoutUser.first_name} ${payoutUser.last_name}`}
          minijob={!!payoutUser.milog_working_time_account}
          lastWorkDay={payoutUser.last_work_day}
          onClose={() => setPayoutUser(null)}
          onSaved={fetchUsers}
        />
      )}
    </div>
  );
}
