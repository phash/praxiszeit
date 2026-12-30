import { useEffect, useRef, useState } from 'react';
import { format } from 'date-fns';
import apiClient from '../../api/client';
import { AlertCircle, Check, X, Trash2, Pencil } from 'lucide-react';
import { useToast } from '../../contexts/ToastContext';
import { useConfirm } from '../../hooks/useConfirm';
import ConfirmDialog from '../../components/ConfirmDialog';
import LoadingSpinner from '../../components/LoadingSpinner';
import { getErrorMessage } from '../../utils/errorMessage';
import { showArbzgWarnings, showResponseWarning } from '../../utils/arbzgWarnings';
import { formatDayCount } from '../../utils/formatters';
import { todayBerlin } from '../../utils/absenceRules';
import { AbsenceType, ABSENCE_TYPE_LABELS, ABSENCE_TYPE_COLORS } from '../../constants/absenceTypes';
import VacationRequestEditModal from '../../components/VacationRequestEditModal';

interface VacationRequest {
  id: string;
  user_id: string;
  user_first_name?: string;
  user_last_name?: string;
  date: string;
  end_date?: string;
  hours: number;
  days?: number;
  half_day?: boolean;
  absence_type?: string;
  note?: string;
  status: string;
  rejection_reason?: string;
  reviewer_first_name?: string;
  reviewer_last_name?: string;
  reviewed_at?: string;
  created_at: string;
}

import { STATUS_CONFIG as statusConfig } from '../../constants/statusConfig';

export default function VacationApprovals() {
  const toast = useToast();
  const { confirmState, confirm, handleConfirm, handleCancel } = useConfirm();
  const [requests, setRequests] = useState<VacationRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState('pending');
  const [rejectingId, setRejectingId] = useState<string | null>(null);
  const [rejectionReason, setRejectionReason] = useState('');
  const [approvalRequired, setApprovalRequired] = useState<boolean | null>(null);
  const [settingLoading, setSettingLoading] = useState(false);
  // abw-13: sichtbarer Ladezustand je Karte (das Ref sperrt nur den Doppelklick)
  const [busyId, setBusyId] = useState<string | null>(null);
  const [editingRequest, setEditingRequest] = useState<VacationRequest | null>(null);

  useEffect(() => {
    fetchSettings();
  }, []);

  useEffect(() => {
    fetchRequests();
  }, [filter]);

  const fetchSettings = async () => {
    try {
      const res = await apiClient.get('/admin/settings');
      const setting = res.data.find((s: any) => s.key === 'vacation_approval_required');
      setApprovalRequired(setting?.value === 'true');
    } catch {
      // ignore
    }
  };

  // Out-of-order-Schutz: schneller Filter-Wechsel (Offen->Genehmigt->Offen) kann
  // sonst die langsamere alte Antwort zuletzt anzeigen. Last-Write-Wins über requestsSeq.
  const requestsSeq = useRef(0);
  const fetchRequests = async () => {
    const seq = ++requestsSeq.current;
    setLoading(true);
    try {
      const params = filter ? `?status=${filter}` : '';
      const res = await apiClient.get(`/admin/vacation-requests${params}`);
      if (seq !== requestsSeq.current) return;
      setRequests(res.data);
    } catch {
      if (seq === requestsSeq.current) toast.error('Fehler beim Laden der Anträge');
    } finally {
      if (seq === requestsSeq.current) setLoading(false);
    }
  };

  const toggleApprovalRequired = async () => {
    setSettingLoading(true);
    try {
      const newValue = !approvalRequired;
      await apiClient.put('/admin/settings/vacation_approval_required', { value: String(newValue) });
      setApprovalRequired(newValue);
      toast.success(newValue ? 'Genehmigungspflicht aktiviert' : 'Genehmigungspflicht deaktiviert');
    } catch {
      toast.error('Fehler beim Aktualisieren der Einstellung');
    } finally {
      setSettingLoading(false);
    }
  };

  // Review 2026-06-23: synchroner Doppelklick-Schutz — ein schneller Doppelklick
  // schickte sonst zwei Review-POSTs (der zweite wird serverseitig per Precondition
  // abgelehnt, erzeugt aber einen verwirrenden Fehler-Toast). Per-Antrag gesperrt,
  // damit eine langsame Aktion auf einer Karte nicht eine andere Karte blockiert.
  const pendingIds = useRef(new Set<string>());
  // Der Grund einer gescheiterten Genehmigung (Vier-Augen-Regel, Resturlaub …) bleibt am
  // Antrag stehen, nicht nur als Toast — wie bei den Änderungsanträgen.
  const [approveErrors, setApproveErrors] = useState<Record<string, string>>({});

  const handleApprove = async (id: string) => {
    if (pendingIds.current.has(id)) return;
    pendingIds.current.add(id);
    setBusyId(id);
    try {
      const res = await apiClient.post(`/admin/vacation-requests/${id}/review`, { action: 'approve' });
      toast.success('Antrag genehmigt');
      showResponseWarning(toast, res?.data); // Fix #5: Tage in einem abgeschlossenen Jahr
      showArbzgWarnings(toast, res?.data?.warnings); // #628: weitere Hinweise der Genehmigung
      setApproveErrors(({ [id]: _done, ...rest }) => rest);
      fetchRequests();
    } catch (error: any) {
      const msg = getErrorMessage(error, 'Fehler beim Genehmigen');
      if (error?.response) setApproveErrors((prev) => ({ ...prev, [id]: msg }));
      toast.error(msg);
    } finally {
      pendingIds.current.delete(id);
      setBusyId(null);
    }
  };

  const handleReject = async (id: string) => {
    if (pendingIds.current.has(id)) return;
    pendingIds.current.add(id);
    setBusyId(id);
    try {
      await apiClient.post(`/admin/vacation-requests/${id}/review`, {
        action: 'reject',
        rejection_reason: rejectionReason || undefined,
      });
      toast.success('Antrag abgelehnt');
      setRejectingId(null);
      setRejectionReason('');
      fetchRequests();
    } catch (error: any) {
      toast.error(getErrorMessage(error, 'Fehler beim Ablehnen'));
    } finally {
      pendingIds.current.delete(id);
      setBusyId(null);
    }
  };

  const handleCancelApproved = (vr: VacationRequest) => {
    confirm({
      title: 'Urlaub stornieren',
      message:
        'Genehmigten Urlaub wirklich stornieren? Die zugehörigen Abwesenheitstage werden für diesen Mitarbeiter gelöscht.',
      confirmLabel: 'Stornieren',
      variant: 'danger',
      onConfirm: async () => {
        try {
          const res = await apiClient.delete(`/admin/vacation-requests/${vr.id}`);
          toast.success('Urlaub storniert');
          // U3: Fix #5 — a stale-year-closing guard replies 200 + { warning }
          // instead of the usual 204 when the cancelled range touches an
          // already-closed year.
          showResponseWarning(toast, res.data);
          fetchRequests();
        } catch (error: any) {
          toast.error(getErrorMessage(error, 'Fehler beim Stornieren'));
        }
      },
    });
  };

  const pendingCount = requests.filter((r) => r.status === 'pending').length;
  const todayStr = todayBerlin();  // abw-13: wie der Server (today_local)

  return (
    <div>
      {editingRequest && (
        <VacationRequestEditModal
          request={editingRequest}
          mode="admin"
          onClose={() => setEditingRequest(null)}
          onSaved={() => {
            setEditingRequest(null);
            fetchRequests();
          }}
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
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-3xl font-bold text-gray-900">Abwesenheitsanträge</h1>
          {filter === 'pending' && pendingCount > 0 && (
            <p className="text-sm text-amber-700 mt-1">{pendingCount} offene Anträge</p>
          )}
        </div>
      </div>

      {/* Setting Toggle */}
      <div className="bg-white rounded-xl shadow-xs border border-gray-200 p-5 mb-6 flex items-center justify-between">
        <div>
          <p id="vacation-approval-required-label" className="font-medium text-gray-900">Abwesenheitsanträge genehmigungspflichtig</p>
          <p className="text-sm text-gray-500 mt-0.5">
            {approvalRequired
              ? 'Mitarbeiter müssen Abwesenheiten beantragen – Admin-Freigabe erforderlich (außer Krankmeldungen).'
              : 'Mitarbeiter buchen Abwesenheiten direkt ohne Admin-Freigabe.'}
          </p>
        </div>
        <button
          onClick={toggleApprovalRequired}
          disabled={settingLoading || approvalRequired === null}
          className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors focus:outline-hidden focus:ring-2 focus:ring-primary focus:ring-offset-2 ${
            approvalRequired ? 'bg-primary' : 'bg-gray-200'
          } disabled:opacity-50`}
          role="switch"
          aria-checked={approvalRequired ?? false}
          aria-labelledby="vacation-approval-required-label"
        >
          <span
            className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${
              approvalRequired ? 'translate-x-6' : 'translate-x-1'
            }`}
          />
        </button>
      </div>

      {/* Filter Tabs */}
      <div className="flex space-x-2 mb-6">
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

      {/* Request Cards */}
      <div className="space-y-4">
        {loading ? (
          <div className="bg-white rounded-xl shadow-xs border border-gray-200 p-8 flex justify-center">
            <LoadingSpinner text="Lade Anträge..." />
          </div>
        ) : requests.length === 0 ? (
          <div className="bg-white rounded-xl shadow-xs border border-gray-200 p-6 text-center text-gray-500">
            <AlertCircle className="mx-auto mb-2 text-gray-400" size={32} />
            <p>Keine Anträge vorhanden</p>
          </div>
        ) : (
          requests.map((vr) => {
            const config =
              statusConfig[vr.status as keyof typeof statusConfig] || statusConfig.pending;
            const StatusIcon = config.icon;

            return (
              <div key={vr.id} className="bg-white rounded-xl shadow-xs border border-gray-200 p-6">
                {/* Header */}
                <div className="flex items-start justify-between gap-3 mb-4">
                  <div className="min-w-0">
                    {/* R1-C-01: lange Namen brechen um, statt die Karte zu verbreitern */}
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mb-1 wrap-anywhere">
                      <span className="font-semibold text-gray-900">
                        {vr.user_last_name}, {vr.user_first_name}
                      </span>
                      {vr.absence_type && (
                        <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium ${ABSENCE_TYPE_COLORS[vr.absence_type as AbsenceType] || 'bg-gray-100 text-gray-800'}`}>
                          {ABSENCE_TYPE_LABELS[vr.absence_type as AbsenceType] || vr.absence_type}
                        </span>
                      )}
                      <span
                        className={`inline-flex items-center px-3 py-1 rounded-full text-xs font-medium ${config.color}`}
                      >
                        <StatusIcon size={14} className="mr-1" />
                        {config.label}
                      </span>
                    </div>
                    <span className="text-xs text-gray-500">
                      Erstellt: {format(new Date(vr.created_at), 'dd.MM.yyyy HH:mm')}
                    </span>
                  </div>
                </div>

                {/* Details */}
                <div className="bg-blue-50 rounded-lg p-3 mb-4">
                  <div className="text-sm space-y-1 wrap-anywhere">
                    <p>
                      Zeitraum:{' '}
                      <span className="font-medium">
                        {format(new Date(vr.date + 'T00:00:00'), 'dd.MM.yyyy')}
                        {vr.end_date &&
                          ` – ${format(new Date(vr.end_date + 'T00:00:00'), 'dd.MM.yyyy')}`}
                      </span>
                    </p>
                    <p>
                      Arbeitstage: <span className="font-medium">{vr.days != null ? formatDayCount(vr.days) : `${vr.hours} h`}</span>
                    </p>
                    {vr.note && (
                      <p>
                        Notiz: <span className="font-medium">{vr.note}</span>
                      </p>
                    )}
                  </div>
                </div>

                {approveErrors[vr.id] && vr.status === 'pending' && (
                  <div role="alert" className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-800">
                    {approveErrors[vr.id]}
                  </div>
                )}

                {/* Rejection reason */}
                {vr.status === 'rejected' && vr.rejection_reason && (
                  <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg text-sm">
                    <span className="font-medium text-red-800">Ablehnungsgrund: </span>
                    <span className="text-red-700">{vr.rejection_reason}</span>
                  </div>
                )}

                {/* Review info */}
                {vr.reviewed_at && vr.reviewer_first_name && (
                  <div className="text-xs text-gray-500 mb-4">
                    Bearbeitet von {vr.reviewer_first_name} {vr.reviewer_last_name} am{' '}
                    {format(new Date(vr.reviewed_at), 'dd.MM.yyyy HH:mm')}
                  </div>
                )}

                {/* Cancel approved-future request */}
                {vr.status === 'approved' && vr.date > todayStr && (
                  <div className="border-t border-gray-200 pt-4">
                    <button
                      onClick={() => handleCancelApproved(vr)}
                      className="flex items-center space-x-2 px-4 py-2 bg-red-100 hover:bg-red-200 text-red-700 hover:text-red-800 text-sm rounded-lg transition"
                    >
                      <Trash2 size={16} />
                      <span>Urlaub stornieren</span>
                    </button>
                  </div>
                )}

                {/* Admin Actions */}
                {vr.status === 'pending' && (
                  <div className="border-t border-gray-200 pt-4">
                    {rejectingId === vr.id ? (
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
                            onClick={() => handleReject(vr.id)}
                            disabled={busyId === vr.id}
                            className="px-4 py-2 bg-red-600 hover:bg-red-700 text-white text-sm rounded-lg transition disabled:opacity-50 disabled:cursor-not-allowed"
                          >
                            {busyId === vr.id ? 'Wird abgelehnt…' : 'Ablehnen'}
                          </button>
                          <button
                            onClick={() => {
                              setRejectingId(null);
                              setRejectionReason('');
                            }}
                            className="px-4 py-2 bg-gray-200 hover:bg-gray-300 text-gray-700 text-sm rounded-lg transition"
                          >
                            Abbrechen
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="flex flex-wrap gap-3">
                        <button
                          onClick={() => handleApprove(vr.id)}
                          disabled={busyId === vr.id}
                          className="flex items-center space-x-2 px-4 py-2 bg-green-700 hover:bg-green-800 text-white text-sm rounded-lg transition disabled:opacity-50 disabled:cursor-not-allowed"
                        >
                          <Check size={16} />
                          <span>{busyId === vr.id ? 'Wird gebucht…' : 'Genehmigen'}</span>
                        </button>
                        <button
                          onClick={() => setEditingRequest(vr)}
                          className="flex items-center space-x-2 px-4 py-2 bg-blue-100 hover:bg-blue-200 text-blue-700 text-sm rounded-lg transition"
                        >
                          <Pencil size={16} />
                          <span>Bearbeiten</span>
                        </button>
                        <button
                          onClick={() => setRejectingId(vr.id)}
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
    </div>
  );
}
