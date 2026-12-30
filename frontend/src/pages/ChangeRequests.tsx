import { useEffect, useRef, useState } from 'react';
import { format } from 'date-fns';
import apiClient from '../api/client';
import { Trash2, FileEdit } from 'lucide-react';
import { formatDateDE, formatAbsenceHoursHM } from '../utils/formatters';
import { useToast } from '../contexts/ToastContext';
import { useConfirm } from '../hooks/useConfirm';
import ConfirmDialog from '../components/ConfirmDialog';
import LoadingSpinner from '../components/LoadingSpinner';
import Button from '../components/Button';
import EmptyState from '../components/EmptyState';

interface ChangeRequest {
  id: string;
  time_entry_id?: string | null;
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
  break_waiver_reason?: string | null; // #144 §4 ArbZG
  proposed_max_hours_exception_reason?: string | null; // §3 ArbZG, mehr als 10 h
  proposed_reason_label?: string | null; // antrag-18: eigener Abwesenheitsgrund
  proposed_absence_type?: string;
  proposed_absence_hours?: number;
  original_date?: string;
  original_start_time?: string;
  original_end_time?: string;
  original_break_minutes?: number;
  original_note?: string;
  original_absence_type?: string;
  original_absence_hours?: number;
  // Spec 2026-10-08 P21 / Gesamtreview PR2 (Fund 5): Antrag „Anrechnung
  // beantragen" und AKTUELLER Zustand des Zieleintrags (anerkannt?).
  request_credit_override?: boolean;
  entry_credit_override?: boolean;
  reason: string;
  rejection_reason?: string;
  reviewer_first_name?: string;
  reviewer_last_name?: string;
  reviewed_at?: string;
  created_at: string;
}

import { STATUS_CONFIG as statusConfig } from '../constants/statusConfig';
import { CHANGE_REQUEST_TYPE_LABELS } from '../constants/changeRequestTypes';
import { absenceTypeLabel } from '../constants/absenceTypes';
import { MAX_HOURS_REASON_SHORT_LABEL } from '../utils/maxHoursReason';
const typeLabels = CHANGE_REQUEST_TYPE_LABELS;

export default function ChangeRequests() {
  const toast = useToast();
  const [requests, setRequests] = useState<ChangeRequest[]>([]);
  const [loading, setLoading] = useState(true);
  // antrag-11: Ladefehler statt „Keine Änderungsanträge“, späte Antworten verwerfen,
  // Zurückziehen sperrt den Knopf während des Aufrufs.
  const [loadError, setLoadError] = useState(false);
  const [withdrawingId, setWithdrawingId] = useState<string | null>(null);
  const requestSeq = useRef(0);
  const [filter, setFilter] = useState('');
  const { confirmState, confirm, handleConfirm, handleCancel } = useConfirm();

  useEffect(() => {
    fetchRequests();
  }, [filter]);

  const fetchRequests = async () => {
    const seq = ++requestSeq.current;
    setLoadError(false);
    try {
      // Backend-Standard wäre 100 (stilles Abschneiden älterer Anträge); 500 ist die Obergrenze.
      const params = filter ? `?status=${filter}&limit=500` : '?limit=500';
      const response = await apiClient.get(`/change-requests${params}`);
      if (seq !== requestSeq.current) return; // Filter inzwischen gewechselt
      setRequests(response.data);
    } catch (error) {
      if (seq !== requestSeq.current) return;
      setLoadError(true);
      toast.error('Fehler beim Laden der Änderungsanträge');
    } finally {
      if (seq === requestSeq.current) setLoading(false);
    }
  };

  const handleWithdraw = (id: string) => {
    confirm({
      title: 'Antrag zurückziehen',
      message: 'Möchten Sie diesen Änderungsantrag wirklich zurückziehen?',
      confirmLabel: 'Zurückziehen',
      variant: 'danger',
      onConfirm: async () => {
        setWithdrawingId(id);
        try {
          await apiClient.delete(`/change-requests/${id}`);
          toast.success('Antrag zurückgezogen');
          fetchRequests();
        } catch (error) {
          toast.error('Fehler beim Zurückziehen');
        } finally {
          setWithdrawingId(null);
        }
      },
    });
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

      <div className="flex items-center justify-between mb-8">
        <h1 className="text-3xl font-bold text-gray-900">Änderungsanträge</h1>
      </div>

      {/* Filter */}
      <div className="flex space-x-2 mb-6">
        {[
          { value: '', label: 'Alle' },
          { value: 'pending', label: 'Offen' },
          { value: 'approved', label: 'Genehmigt' },
          { value: 'rejected', label: 'Abgelehnt' },
        ].map((f) => (
          <button
            key={f.value}
            onClick={() => { setFilter(f.value); setLoading(true); }}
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

      {/* Requests List */}
      <div className="space-y-4">
        {loading ? (
          <div className="bg-white rounded-xl shadow-xs border border-gray-200 p-8 flex justify-center">
            <LoadingSpinner text="Lade Anträge..." />
          </div>
        ) : loadError ? (
          <div role="alert" className="bg-white rounded-xl shadow-xs border border-red-200 p-6 text-center">
            <p className="text-red-800 mb-3">Die Änderungsanträge konnten nicht geladen werden.</p>
            <Button variant="secondary" size="sm" onClick={() => { setLoading(true); fetchRequests(); }}>
              Erneut versuchen
            </Button>
          </div>
        ) : requests.length === 0 ? (
          <div className="bg-white rounded-xl shadow-xs border border-gray-200">
            <EmptyState icon={FileEdit} title="Keine Änderungsanträge" description="Neue Anträge stellen Sie über den Button „Antrag“ in der Zeiterfassung." />
          </div>
        ) : (
          requests.map((cr) => {
            const config = statusConfig[cr.status as keyof typeof statusConfig] || statusConfig.pending;
            const StatusIcon = config.icon;

            return (
              <div key={cr.id} className="bg-white rounded-xl shadow-xs border border-gray-200 p-6">
                <div className="flex items-start justify-between mb-4">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <span className={`inline-flex items-center px-3 py-1 rounded-full text-xs font-medium ${config.color}`}>
                      <StatusIcon size={14} className="mr-1" />
                      {config.label}
                    </span>
                    <span className="text-sm font-medium text-gray-700">
                      {typeLabels[cr.request_type] || cr.request_type}
                    </span>
                    {/* Fund 5: dasselbe Kennzeichen wie in der Admin-Prüfung. Nach der
                        Genehmigung, ob die Anrechnung gewährt wurde — „Genehmigt" allein
                        verschwiege, dass die Zeit ohne Anerkennen gekappt bleibt. Kein Pfad
                        nimmt ein Anerkennen zurück (P3/P11): ist der Eintrag jetzt nicht
                        anerkannt, wurde ohne Anerkennen genehmigt. Ohne Zieleintrag
                        (inzwischen gelöscht) kein Urteil. */}
                    {cr.request_credit_override && (
                      <span className="inline-flex items-center px-2 py-0.5 rounded-sm text-xs font-medium bg-amber-100 text-amber-800">
                        Anrechnung beantragt
                      </span>
                    )}
                    {cr.request_credit_override && cr.status === 'approved' && cr.time_entry_id && (
                      cr.entry_credit_override ? (
                        <span className="inline-flex items-center px-1.5 py-0.5 rounded-sm text-xs font-medium bg-gray-100 text-gray-600">
                          anerkannt
                        </span>
                      ) : (
                        <span className="text-xs text-gray-600">ohne Anerkennen genehmigt</span>
                      )
                    )}
                    <span className="text-xs text-gray-500">
                      {format(new Date(cr.created_at), 'dd.MM.yyyy HH:mm')}
                    </span>
                  </div>
                  {cr.status === 'pending' && (
                    <Button variant="danger" size="sm" icon={Trash2} disabled={withdrawingId === cr.id} onClick={() => handleWithdraw(cr.id)}>
                      Zurückziehen
                    </Button>
                  )}
                </div>

                {/* Values comparison */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                  {cr.entry_kind === 'absence' ? (
                    <>
                      {(cr.request_type === 'update' || cr.request_type === 'delete') && cr.original_absence_type && (
                        <div className="bg-gray-50 rounded-lg p-3">
                          <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">Aktuell</h4>
                          <div className="text-sm space-y-1">
                            <p>Typ: <span className="font-medium">{absenceTypeLabel(cr.original_absence_type)}</span></p>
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
                            <p>Typ: <span className="font-medium">{absenceTypeLabel(cr.proposed_absence_type)}</span></p>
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
                            <p>Datum: {formatDateDE(cr.original_date)}</p>
                            <p>Von: {cr.original_start_time?.substring(0, 5)} - Bis: {cr.original_end_time?.substring(0, 5)}</p>
                            <p>Pause: {cr.original_break_minutes} min</p>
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
                            <p>Datum: {formatDateDE(cr.proposed_date)}</p>
                            <p>Von: {cr.proposed_start_time?.substring(0, 5)} - Bis: {cr.proposed_end_time?.substring(0, 5)}</p>
                            <p>Pause: {cr.proposed_break_minutes} min</p>
                            {cr.proposed_note && <p>Notiz: {cr.proposed_note}</p>}
                            {cr.proposed_sunday_exception_reason && <p>§10-Ausnahmegrund: {cr.proposed_sunday_exception_reason}</p>}
                            {cr.break_waiver_reason && <p>Pausenausnahme (§4 ArbZG): {cr.break_waiver_reason}</p>}
                            {cr.proposed_max_hours_exception_reason && (
                              <p className="wrap-anywhere">{MAX_HOURS_REASON_SHORT_LABEL}: {cr.proposed_max_hours_exception_reason}</p>
                            )}
                          </div>
                        </div>
                      )}
                    </>
                  )}
                </div>

                {/* Reason */}
                <div className="text-sm">
                  <span className="font-medium text-gray-700">Begründung: </span>
                  <span className="text-gray-600">{cr.reason}</span>
                </div>

                {/* Rejection reason */}
                {cr.status === 'rejected' && cr.rejection_reason && (
                  <div className="mt-3 p-3 bg-red-50 border border-red-200 rounded-lg text-sm">
                    <span className="font-medium text-red-800">Ablehnungsgrund: </span>
                    <span className="text-red-700">{cr.rejection_reason}</span>
                  </div>
                )}

                {/* Review info */}
                {cr.reviewed_at && cr.reviewer_first_name && (
                  <div className="mt-2 text-xs text-gray-500">
                    Bearbeitet von {cr.reviewer_first_name} {cr.reviewer_last_name} am{' '}
                    {format(new Date(cr.reviewed_at), 'dd.MM.yyyy HH:mm')}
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
