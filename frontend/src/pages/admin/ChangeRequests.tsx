import { useEffect, useRef, useState } from 'react';
import { format, subMonths, startOfMonth, endOfMonth, startOfYear, endOfYear, subYears } from 'date-fns';
import apiClient from '../../api/client';
import { AlertCircle, Check, X } from 'lucide-react';
import { useToast } from '../../contexts/ToastContext';
import LoadingSpinner from '../../components/LoadingSpinner';
import { getErrorMessage } from '../../utils/errorMessage';
import { showArbzgWarnings } from '../../utils/arbzgWarnings';
import { formatHoursHM, formatDateDE, formatAbsenceHoursHM } from '../../utils/formatters';
import { useUIStore } from '../../stores/uiStore';
import { useConfirm } from '../../hooks/useConfirm';
import { useMaxHoursReason } from '../../hooks/useMaxHoursReason';
import { MAX_HOURS_REASON_SHORT_LABEL } from '../../utils/maxHoursReason';
import ConfirmDialog from '../../components/ConfirmDialog';

interface ChangeRequest {
  id: string;
  user_id: string;
  user_first_name?: string;
  user_last_name?: string;
  request_type: string;
  status: string;
  entry_kind?: string;
  absence_id?: string;
  proposed_date?: string;
  proposed_start_time?: string;
  proposed_end_time?: string;
  proposed_break_minutes?: number;
  proposed_note?: string;
  proposed_sunday_exception_reason?: string | null; // #485 §10 ArbZG
  break_waiver_reason?: string | null; // #144 §4 ArbZG — antrag-01: Verwaltung muss den Grund vor dem Genehmigen sehen
  proposed_max_hours_exception_reason?: string | null; // §3 ArbZG, mehr als 10 h
  proposed_reason_label?: string | null; // antrag-18: eigener Abwesenheitsgrund (z. B. Kind krank)
  proposed_absence_type?: string;
  proposed_absence_hours?: number;
  original_date?: string;
  original_start_time?: string;
  original_end_time?: string;
  original_break_minutes?: number;
  original_note?: string;
  original_absence_type?: string;
  original_absence_hours?: number;
  // Spec 2026-10-08 P21/P28/P3/P18: Antrag „Anrechnung beantragen", Vorher-
  // Snapshot der Lückenminuten, aktueller Zustand des Zieleintrags.
  request_credit_override?: boolean;
  original_uncredited_minutes?: number | null;
  entry_credit_override?: boolean;
  entry_not_credited_minutes?: number;
  entry_auto_closed?: boolean;
  // Gesamtreview PR2 (Fund 2): Stempel des Zieleintrags (raw_* or start/end);
  // Ende `null` bei einem automatisch geschlossenen Eintrag (P18).
  entry_raw_start_time?: string | null;
  entry_raw_end_time?: string | null;
  // Gesamtreview 1.20 (B2): AKTUELLES wirksames Ende und AKTUELLER
  // angerechneter Beginn des Zieleintrags (Echo-Regel der Genehmigung).
  entry_end_time?: string | null;
  entry_start_time?: string | null;
  reason: string;
  rejection_reason?: string;
  reviewer_first_name?: string;
  reviewer_last_name?: string;
  reviewed_at?: string;
  created_at: string;
}

interface UserOption {
  id: string;
  first_name: string;
  last_name: string;
}

import { STATUS_CONFIG as statusConfig } from '../../constants/statusConfig';

import { CHANGE_REQUEST_TYPE_LABELS } from '../../constants/changeRequestTypes';
import { ABSENCE_TYPE_LABELS } from '../../constants/absenceTypes';
const typeLabels = CHANGE_REQUEST_TYPE_LABELS;

type TimeRange = '1m' | '3m' | 'year' | 'prev_year' | 'custom';

function getDateRange(range: TimeRange): { from: string; to: string } {
  const now = new Date();
  switch (range) {
    case '1m': {
      const d = subMonths(now, 1);
      return { from: format(startOfMonth(d), 'yyyy-MM-dd'), to: format(endOfMonth(now), 'yyyy-MM-dd') };
    }
    case '3m': {
      const d = subMonths(now, 2);
      return { from: format(startOfMonth(d), 'yyyy-MM-dd'), to: format(endOfMonth(now), 'yyyy-MM-dd') };
    }
    case 'year':
      return { from: format(startOfYear(now), 'yyyy-MM-dd'), to: format(endOfYear(now), 'yyyy-MM-dd') };
    case 'prev_year': {
      const prev = subYears(now, 1);
      return { from: format(startOfYear(prev), 'yyyy-MM-dd'), to: format(endOfYear(prev), 'yyyy-MM-dd') };
    }
    case 'custom':
      return { from: '', to: '' };
  }
}

/**
 * P18: Bringt ein Antrag zu einem automatisch geschlossenen Eintrag ein
 * tatsächliches Ende mit? Sonst lehnt der Server das Anerkennen mit 400 ab
 * (`credit_override_service.lacks_actual_end`) — das gespeicherte (wirksame)
 * Ende zählt nicht; der Antrag kennt es als `original_end_time`. Entschieden
 * 2026-10-11 (Produktinhaber): ein beantragtes 23:59 ist ein tatsächliches
 * Ende (außer wo das wirksame Ende selbst 23:59 ist, weil der Auto-Close nicht
 * gekappt hat — Tag ohne Blöcke, ohne Stundenzählung, halboffenes Altfenster,
 * Hülle bis 23:59). Echo ist das wirksame Ende zum Zeitpunkt des Antrags
 * (`original_end_time`) — genau so liest es auch der Server
 * (`work_window_service.request_end_for_approval`, Review V1), auch wenn eine
 * Neukappung das wirksame Ende seither geändert hat — und ebenso das AKTUELLE
 * wirksame Ende (`entry_end_time`, `end_is_correction`; Gesamtreview 1.20 B2):
 * fällt ein beantragtes Ende genau darauf, lehnt der Server das Anerkennen mit
 * 400 ab.
 */
function bringsActualEnd(cr: ChangeRequest): boolean {
  if (!cr.entry_auto_closed) return true;
  const end = cr.proposed_end_time?.substring(0, 5);
  return !!end
    && end !== cr.original_end_time?.substring(0, 5)
    && end !== cr.entry_end_time?.substring(0, 5);
}

const hhmm = (t?: string | null) => (t ? t.substring(0, 5) : '');

/**
 * Gesamtreview PR2 (Fund 2): „Genehmigen und anerkennen" rechnet die
 * vorgeschlagenen Zeiten dauerhaft und ungekappt an (P11) — die Prüfung zeigt
 * deshalb die Stempel des Eintrags daneben. Nur an offenen Änderungsanträgen
 * zu Einträgen mit nicht angerechneter Zeit (bzw. mit Anrechnungsantrag): die
 * Werte sind der AKTUELLE Zustand des Eintrags, an erledigten Anträgen wären
 * sie nicht mehr die, über die entschieden wurde.
 */
function stampedLine(cr: ChangeRequest): string | null {
  if (cr.status !== 'pending' || cr.entry_kind === 'absence' || cr.request_type !== 'update') return null;
  const notCredited = cr.entry_not_credited_minutes ?? 0;
  if (!cr.request_credit_override && notCredited <= 0) return null;
  const start = hhmm(cr.entry_raw_start_time);
  if (!start) return null;
  const span = cr.entry_auto_closed
    ? `ab ${start}, nicht ausgestempelt (automatisch geschlossen)`
    : cr.entry_raw_end_time ? `${start}–${hhmm(cr.entry_raw_end_time)}` : null;
  if (!span) return null;
  return `gestempelt ${span} · nicht angerechnet aktuell ${formatHoursHM(notCredited / 60)} h`;
}

/**
 * Gesamtreview 1.20 (B2, Folgefund): gilt ein beantragter Wert als Stempel?
 * Ja, wenn er der Stempel ist — oder das Echo der angerechneten Zeit, die das
 * Antragsformular vorbelegt: zum Zeitpunkt des Antrags (`original_*`) oder
 * aktuell (`entry_start_time`/`entry_end_time`, nach einer Neukappung). Das
 * Echo ersetzt die Genehmigung durch den Stempel (`request_*_for_approval` +
 * `unclamp_input`) — auch „Genehmigen und anerkennen" erkennt dann die
 * Stempel an, nicht die angezeigten beantragten Zeiten. Minutengenau wie der
 * Server (`same_minute`).
 */
function isStampInput(
  proposed: string | undefined, stamp: string,
  original: string | undefined, current: string | null | undefined,
): boolean {
  const p = hhmm(proposed);
  return p === stamp || (!!p && (p === hhmm(original) || p === hhmm(current)));
}

/** Fund 2: weichen die vorgeschlagenen Zeiten von den Stempeln ab? Beim
 * automatisch geschlossenen Eintrag gibt es kein Stempel-Ende (P18) — dort
 * zählt nur der Beginn. Ein Echo der angerechneten Zeit ist keine Abweichung
 * (`isStampInput`). */
function stampDeviation(cr: ChangeRequest): string | null {
  if (!stampedLine(cr)) return null;
  const start = hhmm(cr.entry_raw_start_time);
  const startIsStamp = isStampInput(
    cr.proposed_start_time, start, cr.original_start_time, cr.entry_start_time,
  );
  if (cr.entry_auto_closed) {
    return startIsStamp ? null : `Beginn weicht vom Stempel ab (gestempelt ab ${start})`;
  }
  const end = hhmm(cr.entry_raw_end_time);
  const endIsStamp = isStampInput(
    cr.proposed_end_time, end, cr.original_end_time, cr.entry_end_time,
  );
  return startIsStamp && endIsStamp
    ? null
    : `Zeiten weichen von den Stempeln ab (gestempelt ${start}–${end})`;
}

// antrag-08: Seitengröße der Antragsliste (Server-Standard = 100).
const PAGE_SIZE = 100;

export default function AdminChangeRequests() {
  const toast = useToast();
  const [requests, setRequests] = useState<ChangeRequest[]>([]);
  const [loading, setLoading] = useState(true);
  // antrag-11: Ladefehler statt leerer Liste; späte Antworten verwerfen.
  const [loadError, setLoadError] = useState(false);
  const requestSeq = useRef(0);
  // antrag-08: nachladen statt still bei 100 Zeilen abschneiden; die Zahl der
  // offenen Anträge kommt vom Server (wie das Menü-Badge).
  const [hasMore, setHasMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [pendingTotal, setPendingTotal] = useState<number | null>(null);
  // antrag-16: sichtbarer Ladezustand der Einzel-Aktion.
  const [busyId, setBusyId] = useState<string | null>(null);
  const notifyRequestChange = useUIStore((st) => st.notifyRequestChange);
  const [filter, setFilter] = useState('pending');
  const [rejectingId, setRejectingId] = useState<string | null>(null);
  const [rejectionReason, setRejectionReason] = useState('');
  const [users, setUsers] = useState<UserOption[]>([]);
  const [selectedUser, setSelectedUser] = useState('');
  const [timeRange, setTimeRange] = useState<TimeRange>('3m');
  const [customFrom, setCustomFrom] = useState('');
  const [customTo, setCustomTo] = useState('');
  // Bulk-Approval: Set of selected pending request IDs
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [bulkRejectMode, setBulkRejectMode] = useState(false);
  const [bulkRejectionReason, setBulkRejectionReason] = useState('');
  const [bulkProcessing, setBulkProcessing] = useState(false);
  const { confirmState, confirm, handleConfirm, handleCancel } = useConfirm();

  useEffect(() => {
    apiClient.get('/admin/users').then(res => {
      const sorted = (res.data as UserOption[])
        .filter((u) => !(u as any).hidden)
        .sort((a, b) => a.last_name.localeCompare(b.last_name));
      setUsers(sorted);
    }).catch(() => {});
  }, []);

  useEffect(() => {
    fetchRequests();
    // clear bulk selection when the listing changes (filter/user/time)
    setSelectedIds(new Set());
    setBulkRejectMode(false);
  }, [filter, selectedUser, timeRange, customFrom, customTo]);

  const fetchPendingTotal = async () => {
    try {
      const res = await apiClient.get('/admin/change-requests/pending-count');
      setPendingTotal(res.data.count);
    } catch { /* Anzeige fällt auf die geladene Zahl zurück */ }
  };

  const fetchRequests = async (append = false) => {
    const seq = ++requestSeq.current;
    if (append) setLoadingMore(true); else setLoading(true);
    setLoadError(false);
    try {
      const params = new URLSearchParams();
      if (filter) params.set('status', filter);
      if (selectedUser) params.set('user_id', selectedUser);
      if (filter !== 'pending') {
        if (timeRange === 'custom') {
          if (customFrom) params.set('date_from', customFrom);
          if (customTo) params.set('date_to', customTo);
        } else {
          const { from, to } = getDateRange(timeRange);
          params.set('date_from', from);
          params.set('date_to', to);
        }
      }
      params.set('limit', String(PAGE_SIZE));
      if (append) params.set('skip', String(requests.length));
      const response = await apiClient.get(`/admin/change-requests?${params.toString()}`);
      if (seq !== requestSeq.current) return; // Filter inzwischen gewechselt
      const rows = response.data as ChangeRequest[];
      setRequests((prev) => (append ? [...prev, ...rows.filter((r) => !prev.some((p) => p.id === r.id))] : rows));
      setHasMore(rows.length >= PAGE_SIZE);
      void fetchPendingTotal();
    } catch (error) {
      if (seq !== requestSeq.current) return;
      // Fehler beim Nachladen: bereits geladene Liste behalten (Knopf bleibt zum Wiederholen).
      if (!append) setLoadError(true);
      toast.error('Fehler beim Laden der Änderungsanträge');
    } finally {
      if (seq === requestSeq.current) {
        setLoading(false);
        setLoadingMore(false);
      }
    }
  };

  // Review 2026-06-23: synchroner Doppelklick-Schutz (Einzel-Approve/Reject; der
  // Bulk-Pfad ist via bulkProcessing bereits geschützt).
  const actionLock = useRef(false);
  // #538 (A1-02): eine Sperre der Genehmigung (z. B. Überschneidung mit einem
  // inzwischen angelegten Eintrag, Vier-Augen-Regel) bleibt am Antrag stehen,
  // nicht nur als Toast; nach der Sammelgenehmigung ebenso.
  const [approveErrors, setApproveErrors] = useState<Record<string, string>>({});
  // Mehr als 10 Stunden ohne Begründung im Antrag (z. B. kam inzwischen ein Eintrag am
  // selben Tag dazu): die genehmigende Person gibt sie ein.
  const { submitWithReason, maxHoursDialog } = useMaxHoursReason('Mit Begründung genehmigen');

  const handleApprove = async (id: string, grant?: boolean) => {
    if (actionLock.current) return;
    actionLock.current = true;
    try {
      const response = await submitWithReason(async (extra) => {
        // Gesperrt nur während des Aufrufs: nach der Rückfrage bekommt der Knopf den Fokus zurück.
        setBusyId(id);
        try {
          // Spec P21: ohne `grant` gilt der Antragswert (request_credit_override).
          return await apiClient.post(`/admin/change-requests/${id}/review`, {
            action: 'approve',
            ...(grant === undefined ? {} : { grant_credit_override: grant }),
            ...extra,
          });
        } finally {
          setBusyId(null);
        }
      });
      toast.success('Antrag genehmigt');
      // ArbZG-Warnungen der Genehmigung anzeigen (§3 >48h/Woche, §6 Nacht) —
      // analog zu den MA-Pfaden (StampWidget/TimeTracking); bisher verworfen.
      showArbzgWarnings(toast, response.data?.warnings);
      setApproveErrors(({ [id]: _done, ...rest }) => rest);
      notifyRequestChange();
      fetchRequests();
    } catch (error: any) {
      const msg = getErrorMessage(error, 'Fehler beim Genehmigen');
      if (error?.response) setApproveErrors((prev) => ({ ...prev, [id]: msg }));
      toast.error(msg);
    } finally {
      actionLock.current = false;
    }
  };

  const handleReject = async (id: string) => {
    if (actionLock.current) return;
    actionLock.current = true;
    setBusyId(id);
    try {
      await apiClient.post(`/admin/change-requests/${id}/review`, {
        action: 'reject',
        rejection_reason: rejectionReason || undefined,
      });
      toast.success('Antrag abgelehnt');
      setRejectingId(null);
      setRejectionReason('');
      notifyRequestChange();
      fetchRequests();
    } catch (error: any) {
      toast.error(getErrorMessage(error, 'Fehler beim Ablehnen'));
    } finally {
      actionLock.current = false;
      setBusyId(null);
    }
  };

  const pendingCount = requests.filter(r => r.status === 'pending').length;
  const pendingIds = requests.filter(r => r.status === 'pending').map(r => r.id);
  const allPendingSelected = pendingIds.length > 0 && pendingIds.every(id => selectedIds.has(id));

  // Gesamtreview PR2 (Fund 4): die Sammel-Genehmigung übernimmt den
  // Antragswert (P21) — ausgewählte „Anrechnung beantragt"-Anträge werden damit
  // dauerhaft anerkannt (P11). Der Knopf nennt sie, und vorher wird gefragt.
  const creditSelectedCount = requests.filter(
    (r) => r.status === 'pending' && selectedIds.has(r.id) && r.request_credit_override,
  ).length;

  // antrag-01: ausgewählte Anträge mit dokumentierter §4-Pausenausnahme — die
  // Sammel-Genehmigung schreibt sie an die Einträge fest.
  const waiverSelectedCount = requests.filter(
    (r) => r.status === 'pending' && selectedIds.has(r.id) && !!r.break_waiver_reason,
  ).length;

  const maxHoursSelectedCount = requests.filter(
    (r) => r.status === 'pending' && selectedIds.has(r.id) && !!r.proposed_max_hours_exception_reason,
  ).length;

  const startBulkApprove = () => {
    if (creditSelectedCount === 0) {
      void runBulkReview('approve');
      return;
    }
    confirm({
      title: 'Genehmigen mit Anerkennen',
      message:
        `${creditSelectedCount} der ${selectedIds.size} ausgewählten Anträge beantragen die Anrechnung. `
        + 'Genehmigen erkennt dort die gesamte beantragte Zeit dauerhaft an – auch bei späteren '
        + 'Neuberechnungen; eine Rücknahme gibt es nicht. Soll ein Antrag ohne Anerkennen genehmigt '
        + 'werden, ihn abwählen und einzeln mit „Ohne Anerkennen genehmigen" bearbeiten.',
      confirmLabel: 'Alle genehmigen',
      variant: 'warning',
      onConfirm: () => { void runBulkReview('approve'); },
    });
  };

  const toggleOne = (id: string) => {
    setSelectedIds(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  };

  const toggleAllPending = () => {
    if (allPendingSelected) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(pendingIds));
    }
  };

  const runBulkReview = async (action: 'approve' | 'reject', reason?: string) => {
    if (selectedIds.size === 0) return;
    setBulkProcessing(true);
    try {
      const response = await apiClient.post('/admin/change-requests/bulk-review', {
        request_ids: Array.from(selectedIds),
        action,
        rejection_reason: reason || undefined,
      });
      const { succeeded, failed, items } = response.data as {
        succeeded: number;
        failed: number;
        items?: { request_id: string; status: string; error?: string | null; warnings?: string[] }[];
      };
      if (failed === 0) {
        toast.success(`${succeeded} Anträge ${action === 'approve' ? 'genehmigt' : 'abgelehnt'}`);
      } else if (succeeded === 0) {
        toast.error(`Alle ${failed} Anträge konnten nicht bearbeitet werden`);
      } else {
        toast.warning(`${succeeded} bearbeitet, ${failed} fehlgeschlagen`);
      }
      if (action === 'approve') {
        const errors = (items ?? []).filter((i) => i.error).map((i) => [i.request_id, i.error as string]);
        setApproveErrors((prev) => ({ ...prev, ...Object.fromEntries(errors) }));
      }
      // #486: Die Sammel-Route liefert je Antrag dieselben Warnungen wie die
      // Einzel-Genehmigung (Kappung, §3/§6, Kind krank). Mit dem Namen davor,
      // damit bei zehn Anträgen klar ist, welcher gemeint ist.
      // Der Hinweis auf den veralteten Übertrag gilt der ganzen Praxis und ist je
      // Antrag gleich: einmal ohne Namen am Ende statt eines Stapels.
      const isClosedYearHint = (w: string) => /^Jahresabschl(uss|üsse) .* bereits erfolgt/.test(w);
      const closedYearHints = new Set<string>();
      for (const item of items ?? []) {
        if (!item.warnings?.length) continue;
        item.warnings.filter(isClosedYearHint).forEach((w) => closedYearHints.add(w));
        const cr = requests.find(r => r.id === item.request_id);
        const name = cr ? `${cr.user_first_name ?? ''} ${cr.user_last_name ?? ''}`.trim() : '';
        showArbzgWarnings(
          { warning: (message, duration) => toast.warning(name ? `${name}: ${message}` : message, duration) },
          item.warnings.filter((w) => !isClosedYearHint(w)),
        );
      }
      closedYearHints.forEach((hint) => toast.warning(hint));
      setSelectedIds(new Set());
      setBulkRejectMode(false);
      setBulkRejectionReason('');
      notifyRequestChange();
      fetchRequests();
    } catch (error: any) {
      toast.error(getErrorMessage(error, 'Fehler bei der Sammelbearbeitung'));
    } finally {
      setBulkProcessing(false);
    }
  };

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
      {maxHoursDialog}
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-3xl font-bold text-gray-900">Änderungsanträge</h1>
          {filter === 'pending' && pendingCount > 0 && (
            <p className="text-sm text-amber-700 mt-1">{pendingTotal ?? pendingCount} offene Anträge</p>
          )}
          {filter === '' && (
            <p className="text-sm text-gray-500 mt-1">
              Gezeigt werden Anträge des gewählten Zeitraums. Ältere offene Anträge finden Sie unter „Offen“.
            </p>
          )}
        </div>
      </div>

      {/* Status-Filter */}
      <div className="flex space-x-2 mb-4">
        {[
          { value: 'pending', label: 'Offen' },
          { value: 'approved', label: 'Genehmigt' },
          { value: 'rejected', label: 'Abgelehnt' },
          { value: '', label: 'Alle' },
        ].map((f) => (
          <button
            key={f.value}
            onClick={() => setFilter(f.value)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition ${
              filter === f.value
                ? 'bg-primary text-white'
                : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
            }`}
          >
            {f.label}
          </button>
        ))}
      </div>

      {/* User + Zeitraum Filter */}
      <div className="flex flex-wrap items-center gap-3 mb-6">
        <select
          aria-label="Mitarbeitende filtern"
          value={selectedUser}
          onChange={(e) => setSelectedUser(e.target.value)}
          className="min-w-0 max-w-full px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
        >
          <option value="">Alle Mitarbeiter</option>
          {users.map((u) => (
            <option key={u.id} value={u.id}>{u.last_name}, {u.first_name}</option>
          ))}
        </select>

        {filter !== 'pending' && (
          <>
            <div className="flex space-x-1">
              {([
                { value: '1m', label: '1 Monat' },
                { value: '3m', label: '3 Monate' },
                { value: 'year', label: 'Jahr' },
                { value: 'prev_year', label: 'Vorjahr' },
                { value: 'custom', label: 'Zeitraum' },
              ] as { value: TimeRange; label: string }[]).map((r) => (
                <button
                  key={r.value}
                  onClick={() => setTimeRange(r.value)}
                  className={`px-3 py-1.5 rounded text-xs font-medium transition ${
                    timeRange === r.value
                      ? 'bg-gray-700 text-white'
                      : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                  }`}
                >
                  {r.label}
                </button>
              ))}
            </div>
            {timeRange === 'custom' && (
              <div className="flex items-center gap-2">
                <input
                  aria-label="Zeitraum von"
                  type="date"
                  value={customFrom}
                  onChange={(e) => setCustomFrom(e.target.value)}
                  className="px-2 py-1.5 border border-gray-300 rounded-sm text-sm"
                />
                <span className="text-gray-400">–</span>
                <input
                  aria-label="Zeitraum bis"
                  type="date"
                  value={customTo}
                  onChange={(e) => setCustomTo(e.target.value)}
                  className="px-2 py-1.5 border border-gray-300 rounded-sm text-sm"
                />
              </div>
            )}
          </>
        )}
      </div>

      {/* Bulk-Action bar: only when pending filter active */}
      {filter === 'pending' && pendingIds.length > 0 && (
        <div className="mb-4 bg-white rounded-xl shadow-xs border border-gray-200 p-3">
          <div className="flex items-center justify-between flex-wrap gap-3">
            <label className="flex items-center gap-2 text-sm text-gray-700 cursor-pointer">
              <input
                type="checkbox"
                checked={allPendingSelected}
                onChange={toggleAllPending}
                className="w-4 h-4 text-primary rounded-sm"
              />
              <span>
                {selectedIds.size > 0
                  ? `${selectedIds.size} ausgewählt`
                  : `Alle ${pendingIds.length}${hasMore ? ' geladenen' : ''} auswählen`}
              </span>
            </label>

            {selectedIds.size > 0 && !bulkRejectMode && (
              <div className="flex gap-2">
                <button
                  onClick={startBulkApprove}
                  disabled={bulkProcessing}
                  className="flex items-center gap-2 px-4 py-2 bg-green-700 hover:bg-green-800 disabled:opacity-50 text-white text-sm rounded-lg transition"
                >
                  <Check size={16} />
                  {creditSelectedCount > 0
                    ? `${selectedIds.size} genehmigen, davon ${creditSelectedCount} mit Anerkennen`
                    : `${selectedIds.size} genehmigen`}
                </button>
                <button
                  onClick={() => setBulkRejectMode(true)}
                  disabled={bulkProcessing}
                  className="flex items-center gap-2 px-4 py-2 bg-red-100 hover:bg-red-200 disabled:opacity-50 text-red-700 hover:text-red-800 text-sm rounded-lg transition"
                >
                  <X size={16} /> {selectedIds.size} ablehnen
                </button>
              </div>
            )}
          </div>
          {waiverSelectedCount > 0 && !bulkRejectMode && (
            <p role="status" className="mt-3 text-sm text-amber-800">
              {waiverSelectedCount} der ausgewählten Anträge tragen eine Pausenausnahme (§ 4 ArbZG) – Grund in der Antragskarte prüfen.
            </p>
          )}
          {maxHoursSelectedCount > 0 && !bulkRejectMode && (
            <p role="status" className="mt-3 text-sm text-amber-800">
              {maxHoursSelectedCount} der ausgewählten Anträge liegen über 10 Stunden am Tag (§ 3 ArbZG) – Begründung in der Antragskarte prüfen.
            </p>
          )}
          {bulkRejectMode && (
            <div className="mt-3 space-y-2">
              <textarea
                aria-label="Ablehnungsgrund für alle ausgewählten Anträge"
                value={bulkRejectionReason}
                onChange={(e) => setBulkRejectionReason(e.target.value)}
                placeholder="Ablehnungsgrund (für alle ausgewählten Anträge, optional)"
                rows={2}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-red-500"
              />
              <div className="flex gap-2">
                <button
                  onClick={() => runBulkReview('reject', bulkRejectionReason)}
                  disabled={bulkProcessing}
                  className="px-4 py-2 bg-red-600 hover:bg-red-700 disabled:opacity-50 text-white text-sm rounded-lg transition"
                >
                  {selectedIds.size} ablehnen
                </button>
                <button
                  onClick={() => { setBulkRejectMode(false); setBulkRejectionReason(''); }}
                  disabled={bulkProcessing}
                  className="px-4 py-2 bg-gray-200 hover:bg-gray-300 text-gray-700 text-sm rounded-lg transition"
                >
                  Abbrechen
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Requests */}
      <div className="space-y-4">
        {loading ? (
          <div className="bg-white rounded-xl shadow-xs border border-gray-200 p-8 flex justify-center">
            <LoadingSpinner text="Lade Anträge..." />
          </div>
        ) : loadError ? (
          <div role="alert" className="bg-white rounded-xl shadow-xs border border-red-200 p-6 text-center">
            <p className="text-red-800 mb-3">Die Änderungsanträge konnten nicht geladen werden.</p>
            <button
              onClick={() => { void fetchRequests(); }}
              className="px-4 py-2 bg-gray-100 hover:bg-gray-200 text-gray-700 text-sm rounded-lg transition"
            >
              Erneut versuchen
            </button>
          </div>
        ) : requests.length === 0 ? (
          <div className="bg-white rounded-xl shadow-xs border border-gray-200 p-6 text-center text-gray-500">
            <AlertCircle className="mx-auto mb-2 text-gray-400" size={32} />
            <p>Keine Anträge vorhanden</p>
          </div>
        ) : (
          requests.map((cr) => {
            const config = statusConfig[cr.status as keyof typeof statusConfig] || statusConfig.pending;
            const StatusIcon = config.icon;

            return (
              <div key={cr.id} className="bg-white rounded-xl shadow-xs border border-gray-200 p-6">
                {/* Header */}
                <div className="flex items-start justify-between gap-3 mb-4">
                  <div className="min-w-0">
                    {/* R1-C-01: lange Namen brechen um, statt die Karte zu verbreitern */}
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mb-1 wrap-anywhere">
                      {cr.status === 'pending' && (
                        <input
                          type="checkbox"
                          checked={selectedIds.has(cr.id)}
                          onChange={() => toggleOne(cr.id)}
                          className="w-4 h-4 text-primary rounded-sm"
                          aria-label={`Antrag von ${cr.user_first_name} ${cr.user_last_name} auswählen`}
                        />
                      )}
                      <span className="font-semibold text-gray-900">
                        {cr.user_last_name}, {cr.user_first_name}
                      </span>
                      <span className={`inline-flex items-center px-3 py-1 rounded-full text-xs font-medium ${config.color}`}>
                        <StatusIcon size={14} className="mr-1" />
                        {config.label}
                      </span>
                      <span className="text-sm text-gray-600">{typeLabels[cr.request_type]}</span>
                      {cr.request_credit_override && (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-sm text-xs font-medium bg-amber-100 text-amber-800">
                          Anrechnung beantragt
                        </span>
                      )}
                    </div>
                    <span className="text-xs text-gray-500">
                      Erstellt: {format(new Date(cr.created_at), 'dd.MM.yyyy HH:mm')}
                    </span>
                  </div>
                </div>

                {/* Values comparison */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                  {cr.entry_kind === 'absence' ? (
                    <>
                      {(cr.request_type === 'update' || cr.request_type === 'delete') && cr.original_absence_type && (
                        <div className="bg-gray-50 rounded-lg p-3">
                          <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">Aktuell</h4>
                          <div className="text-sm space-y-1">
                            <p>Typ: <span className="font-medium">{ABSENCE_TYPE_LABELS[cr.original_absence_type as keyof typeof ABSENCE_TYPE_LABELS] || cr.original_absence_type}</span></p>
                            <p>Datum: {formatDateDE(cr.original_date)}</p>
                            {formatAbsenceHoursHM(cr.original_absence_hours) && <p>Stunden: <span className="font-medium">{formatAbsenceHoursHM(cr.original_absence_hours)}</span></p>}
                          </div>
                        </div>
                      )}
                      {cr.request_type !== 'delete' && cr.proposed_absence_type && (
                        <div className="bg-amber-50 rounded-lg p-3">
                          <h4 className="text-xs font-semibold text-amber-700 uppercase mb-2">
                            {cr.request_type === 'create' ? 'Neue Abwesenheit' : 'Gewünscht'}
                          </h4>
                          <div className="text-sm space-y-1">
                            <p>Typ: <span className="font-medium">{ABSENCE_TYPE_LABELS[cr.proposed_absence_type as keyof typeof ABSENCE_TYPE_LABELS] || cr.proposed_absence_type}</span></p>
                            <p>Datum: {formatDateDE(cr.proposed_date)}</p>
                            {formatAbsenceHoursHM(cr.proposed_absence_hours) && <p>Stunden: <span className="font-medium">{formatAbsenceHoursHM(cr.proposed_absence_hours)}</span></p>}
                            {cr.proposed_reason_label && <p>Grund: <span className="font-medium">{cr.proposed_reason_label}</span></p>}
                            {cr.proposed_start_time && cr.proposed_end_time && (
                              <p>Zeit: <span className="font-medium">{cr.proposed_start_time?.substring(0, 5)} – {cr.proposed_end_time?.substring(0, 5)}</span></p>
                            )}
                          </div>
                        </div>
                      )}
                    </>
                  ) : (
                    <>
                      {(cr.request_type === 'update' || cr.request_type === 'delete') && cr.original_date && (
                        <div className="bg-gray-50 rounded-lg p-3">
                          <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">Aktuell</h4>
                          <div className="text-sm space-y-1">
                            <p>Datum: <span className="font-medium">{formatDateDE(cr.original_date)}</span></p>
                            <p>Zeit: <span className="font-medium">{cr.original_start_time?.substring(0, 5)} – {cr.original_end_time?.substring(0, 5)}</span></p>
                            <p>Pause: <span className="font-medium">{cr.original_break_minutes} min</span></p>
                            {(cr.original_uncredited_minutes ?? 0) > 0 && (
                              <p>{`Nicht angerechnet (Lücke): ${formatHoursHM((cr.original_uncredited_minutes ?? 0) / 60)} h`}</p>
                            )}
                            {stampedLine(cr) && <p className="text-gray-600">{stampedLine(cr)}</p>}
                            {cr.original_note && <p>Notiz: {cr.original_note}</p>}
                          </div>
                        </div>
                      )}
                      {cr.request_type !== 'delete' && cr.proposed_date && (
                        <div className="bg-amber-50 rounded-lg p-3">
                          <h4 className="text-xs font-semibold text-amber-700 uppercase mb-2">
                            {cr.request_type === 'create' ? 'Neuer Eintrag' : 'Gewünscht'}
                          </h4>
                          <div className="text-sm space-y-1">
                            <p>Datum: <span className="font-medium">{formatDateDE(cr.proposed_date)}</span></p>
                            <p>Zeit: <span className="font-medium">{cr.proposed_start_time?.substring(0, 5)} – {cr.proposed_end_time?.substring(0, 5)}</span></p>
                            <p>Pause: <span className="font-medium">{cr.proposed_break_minutes} min</span></p>
                            {cr.proposed_note && <p>Notiz: {cr.proposed_note}</p>}
                            {cr.proposed_sunday_exception_reason && <p>§10-Ausnahmegrund: {cr.proposed_sunday_exception_reason}</p>}
                            {stampDeviation(cr) && <p className="text-red-700 font-medium">{stampDeviation(cr)}</p>}
                          </div>
                        </div>
                      )}
                    </>
                  )}
                </div>

                {/* P3: Hinweis für die Antragsprüfung. Er hängt am AKTUELLEN Zustand des
                    Eintrags — an erledigten Anträgen wäre er eine Zusage für Zeiten, die
                    längst übernommen bzw. nie übernommen wurden. */}
                {cr.status === 'pending' && cr.entry_kind !== 'absence' && cr.request_type === 'update'
                  && cr.entry_credit_override && (
                  <div className="mb-4 p-3 bg-gray-50 border border-gray-200 rounded-lg text-sm text-gray-700">
                    Eintrag ist anerkannt – die neuen Zeiten werden ungekappt angerechnet.
                  </div>
                )}

                {/* antrag-01: dokumentierte §4-Pausenausnahme hervorgehoben — die
                    Genehmigung schreibt sie am Eintrag fest. */}
                {cr.break_waiver_reason && (
                  <div className="mb-4 p-3 bg-amber-50 border border-amber-300 rounded-lg text-sm text-amber-900">
                    <span className="font-semibold">Pausenausnahme (§ 4 ArbZG): </span>
                    {cr.break_waiver_reason}
                  </div>
                )}
                {cr.proposed_max_hours_exception_reason && (
                  <div className="mb-4 p-3 bg-amber-50 border border-amber-300 rounded-lg text-sm text-amber-900 wrap-anywhere">
                    <span className="font-semibold">{`${MAX_HOURS_REASON_SHORT_LABEL} (§ 3 ArbZG): `}</span>
                    <span>{cr.proposed_max_hours_exception_reason}</span>
                  </div>
                )}
                {cr.entry_kind === 'absence' && cr.proposed_sunday_exception_reason && (
                  <div className="mb-4 text-sm text-gray-700">
                    <span className="font-medium">§10-Ausnahmegrund: </span>{cr.proposed_sunday_exception_reason}
                  </div>
                )}

                {/* Reason */}
                <div className="text-sm mb-4">
                  <span className="font-medium text-gray-700">Begründung: </span>
                  <span className="text-gray-600">{cr.reason}</span>
                </div>

                {approveErrors[cr.id] && cr.status === 'pending' && (
                  <div role="alert" className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-800">
                    {approveErrors[cr.id]}
                  </div>
                )}

                {/* Rejection reason */}
                {cr.status === 'rejected' && cr.rejection_reason && (
                  <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg text-sm">
                    <span className="font-medium text-red-800">Ablehnungsgrund: </span>
                    <span className="text-red-700">{cr.rejection_reason}</span>
                  </div>
                )}

                {/* Review info */}
                {cr.reviewed_at && cr.reviewer_first_name && (
                  <div className="text-xs text-gray-500 mb-4">
                    Bearbeitet von {cr.reviewer_first_name} {cr.reviewer_last_name} am{' '}
                    {format(new Date(cr.reviewed_at), 'dd.MM.yyyy HH:mm')}
                  </div>
                )}

                {/* Admin Actions */}
                {cr.status === 'pending' && (
                  <div className="border-t border-gray-200 pt-4">
                    {rejectingId === cr.id ? (
                      <div className="space-y-3">
                        <textarea
                          aria-label="Ablehnungsgrund"
                          value={rejectionReason}
                          onChange={(e) => setRejectionReason(e.target.value)}
                          placeholder="Ablehnungsgrund (optional)"
                          rows={2}
                          className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-red-500"
                        />
                        <div className="flex space-x-2">
                          <button
                            onClick={() => handleReject(cr.id)}
                            disabled={busyId !== null}
                            className="px-4 py-2 bg-red-600 hover:bg-red-700 text-white text-sm rounded-lg transition"
                          >
                            Ablehnen
                          </button>
                          <button
                            onClick={() => { setRejectingId(null); setRejectionReason(''); }}
                            className="px-4 py-2 bg-gray-200 hover:bg-gray-300 text-gray-700 text-sm rounded-lg transition"
                          >
                            Abbrechen
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="flex flex-wrap gap-3">
                        {cr.request_credit_override ? (
                          <>
                            <button
                              onClick={() => handleApprove(cr.id)}
                              disabled={busyId !== null}
                              className="flex items-center space-x-2 px-4 py-2 bg-green-700 hover:bg-green-800 disabled:opacity-50 text-white text-sm rounded-lg transition"
                            >
                              <Check size={16} />
                              <span>{busyId === cr.id ? 'Wird verarbeitet…' : 'Genehmigen und anerkennen'}</span>
                            </button>
                            <button
                              onClick={() => handleApprove(cr.id, false)}
                              disabled={busyId !== null}
                              className="px-4 py-2 bg-gray-100 hover:bg-gray-200 text-gray-700 text-sm rounded-lg transition"
                            >
                              Ohne Anerkennen genehmigen
                            </button>
                          </>
                        ) : (
                          <>
                            <button
                              onClick={() => handleApprove(cr.id)}
                              disabled={busyId !== null}
                              className="flex items-center space-x-2 px-4 py-2 bg-green-700 hover:bg-green-800 text-white text-sm rounded-lg transition"
                            >
                              <Check size={16} />
                              <span>{busyId === cr.id ? 'Wird verarbeitet…' : 'Genehmigen'}</span>
                            </button>
                            {/* P21: jeder UPDATE-Antrag auf einen Eintrag mit nicht angerechneter Zeit */}
                            {cr.entry_kind !== 'absence' && cr.request_type === 'update'
                              && !cr.entry_credit_override && (cr.entry_not_credited_minutes ?? 0) > 0
                              && bringsActualEnd(cr) && (
                              <button
                                onClick={() => handleApprove(cr.id, true)}
                              disabled={busyId !== null}
                                className="px-4 py-2 bg-amber-100 hover:bg-amber-200 text-amber-800 text-sm rounded-lg transition"
                              >
                                Genehmigen und anerkennen
                              </button>
                            )}
                          </>
                        )}
                        <button
                          onClick={() => setRejectingId(cr.id)}
                              disabled={busyId !== null}
                          className="flex items-center space-x-2 px-4 py-2 bg-red-100 hover:bg-red-200 text-red-700 hover:text-red-800 text-sm rounded-lg transition"
                        >
                          <X size={16} />
                          <span>Ablehnen</span>
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
      {!loading && !loadError && hasMore && (
        <div className="mt-4 text-center">
          <button
            onClick={() => { void fetchRequests(true); }}
            disabled={loadingMore}
            className="px-4 py-2 bg-gray-100 hover:bg-gray-200 disabled:opacity-50 text-gray-700 text-sm rounded-lg transition"
          >
            {loadingMore ? 'Lade…' : 'Weitere Anträge laden'}
          </button>
        </div>
      )}
    </div>
  );
}
