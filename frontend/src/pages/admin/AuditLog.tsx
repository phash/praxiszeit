import { useEffect, useRef, useState } from 'react';
import { format } from 'date-fns';
import apiClient from '../../api/client';
import { ScrollText } from 'lucide-react';
import { useToast } from '../../contexts/ToastContext';
import MonthSelector from '../../components/MonthSelector';
import LoadingSpinner from '../../components/LoadingSpinner';
// Geteilt mit dem Detail-Modal des Admin-Dashboards — beide Ansichten rendern
// dieselben Audit-Zeilen und dürfen sich nicht auseinanderentwickeln.
import AuditValues from '../../components/AuditValues';
import SecurityEventsCard from '../../components/SecurityEventsCard';
import AuditIntegrityCard from '../../components/AuditIntegrityCard';
import { AUDIT_SOURCE_LABELS as sourceLabels } from '../../constants/auditSources';

interface AuditEntry {
  id: string;
  time_entry_id?: string;
  user_id: string;
  user_first_name?: string;
  user_last_name?: string;
  changed_by: string | null; // #537: null = Urheber endgültig gelöscht (Art. 17)
  changed_by_first_name?: string;
  changed_by_last_name?: string;
  action: string;
  old_date?: string;
  old_start_time?: string;
  old_end_time?: string;
  old_break_minutes?: number;
  old_note?: string;
  new_date?: string;
  new_start_time?: string;
  new_end_time?: string;
  new_break_minutes?: number;
  new_note?: string;
  // #537 (A2-3): tatsächliche Stempel
  old_raw_start_time?: string | null;
  old_presence_end_time?: string | null;
  new_raw_start_time?: string | null;
  new_presence_end_time?: string | null;
  source: string;
  created_at: string;
}

/** #537 (A2-8): ein endgültig gelöschter Urheber bleibt als solcher erkennbar. */
function changedByName(entry: AuditEntry, order: 'last-first' | 'first-last'): string {
  if (entry.changed_by === null && !entry.changed_by_first_name && !entry.changed_by_last_name) {
    return 'Gelöschte Person';
  }
  return order === 'last-first'
    ? `${entry.changed_by_last_name ?? ''}, ${entry.changed_by_first_name ?? ''}`
    : `${entry.changed_by_first_name ?? ''} ${entry.changed_by_last_name ?? ''}`;
}

interface UserOption {
  id: string;
  first_name: string;
  last_name: string;
  is_active?: boolean;
  is_hidden?: boolean;
}

const actionLabels: Record<string, string> = {
  // Änderungen an Zeiteinträgen/Abwesenheiten
  create: 'Erstellt',
  update: 'Geändert',
  delete: 'Gelöscht',
  import: 'Importiert',
  profile_update: 'Profil geändert',
  // Zugriffs-/Systemereignisse (keine Änderung — #284: NICHT als „Gelöscht" rendern)
  absence_list_read: 'Abwesenheiten gelesen',
  audit_log_read: 'Änderungsprotokoll gelesen',
  health_data_read: 'Gesundheitsdaten gelesen',
  health_export: 'Gesundheitsdaten exportiert',
  self_data_export: 'Eigene Daten exportiert',
  arbzg_superadmin_export: 'Notfall-Export (§16)',
  dsgvo_anonymize: 'Anonymisiert (Art. 17)',
  dsgvo_purge: 'Endgültig gelöscht (Art. 17)',
  license_readonly_mode_entered: 'Lizenz: Read-Only aktiviert',
  // #537 (A2-5): Verwaltungsänderungen mit Wirkung auf Ist, Saldo oder Urlaub
  carryover_set: 'Übertrag gesetzt',
  carryover_delete: 'Übertrag gelöscht',
  vacation_supplement_set: 'Urlaub ergänzt',
  vacation_supplement_delete: 'Ergänzter Urlaub entfernt',
  vacation_start_set: 'Urlaub vor dem Start',
  vacation_start_delete: 'Urlaub vor dem Start entfernt',
  overtime_payout_set: 'Stunden ausgezahlt',
  overtime_payout_delete: 'Auszahlung entfernt',
  setting_change: 'Einstellung geändert',
  holiday_change: 'Feiertag geändert',
  reduced_day_change: 'Verkürzter Tag geändert',
  user_field_change: 'Benutzerangabe geändert',
  audit_rows_purged: 'Protokollzeilen entfernt',
  audit_chain_reanchored: 'Kettenende neu gesetzt',
  audit_legacy_key_accepted: 'Altzeilen anerkannt (Schlüsselwechsel)',
};

const actionColors: Record<string, string> = {
  create: 'bg-green-100 text-green-800',
  update: 'bg-blue-100 text-blue-800',
  delete: 'bg-red-100 text-red-800',
  import: 'bg-blue-100 text-blue-800',
  profile_update: 'bg-blue-100 text-blue-800',
  // destruktive DSGVO-Aktionen rot, Zugriffe/Exporte/Systemereignisse neutral
  dsgvo_anonymize: 'bg-red-100 text-red-800',
  dsgvo_purge: 'bg-red-100 text-red-800',
  absence_list_read: 'bg-gray-100 text-gray-700',
  audit_log_read: 'bg-gray-100 text-gray-700',
  health_data_read: 'bg-amber-100 text-amber-800',
  health_export: 'bg-amber-100 text-amber-800',
  self_data_export: 'bg-gray-100 text-gray-700',
  arbzg_superadmin_export: 'bg-amber-100 text-amber-800',
  license_readonly_mode_entered: 'bg-amber-100 text-amber-800',
  carryover_set: 'bg-blue-100 text-blue-800',
  carryover_delete: 'bg-red-100 text-red-800',
  vacation_supplement_set: 'bg-blue-100 text-blue-800',
  vacation_supplement_delete: 'bg-red-100 text-red-800',
  vacation_start_set: 'bg-blue-100 text-blue-800',
  vacation_start_delete: 'bg-red-100 text-red-800',
  overtime_payout_set: 'bg-blue-100 text-blue-800',
  overtime_payout_delete: 'bg-red-100 text-red-800',
  setting_change: 'bg-blue-100 text-blue-800',
  holiday_change: 'bg-blue-100 text-blue-800',
  reduced_day_change: 'bg-blue-100 text-blue-800',
  user_field_change: 'bg-blue-100 text-blue-800',
  audit_rows_purged: 'bg-red-100 text-red-800',
  audit_chain_reanchored: 'bg-red-100 text-red-800',
  audit_legacy_key_accepted: 'bg-red-100 text-red-800',
};

export default function AuditLog() {
  const toast = useToast();
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [hasMore, setHasMore] = useState(false); // ADM-12: weitere Seiten vorhanden
  const [loadingMore, setLoadingMore] = useState(false);
  const [currentMonth, setCurrentMonth] = useState(format(new Date(), 'yyyy-MM'));
  const [filterUserId, setFilterUserId] = useState('');
  const [users, setUsers] = useState<UserOption[]>([]);
  // ops-08: nur die jüngste Anfrage darf die Liste setzen; der Cursor für „Ältere laden"
  // kommt aus einem Ref statt aus der Closure.
  const requestId = useRef(0);
  const entriesRef = useRef<AuditEntry[]>([]);

  useEffect(() => {
    fetchUsers();
  }, []);

  useEffect(() => {
    // Filterwechsel: alte Seite verwerfen, bevor die neue da ist.
    entriesRef.current = [];
    setHasMore(false);
    setLoadingMore(false);
    fetchAuditLog();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentMonth, filterUserId]);

  const fetchUsers = async () => {
    try {
      // ops-09: auch ausgeschiedene und ausgeblendete Personen — ihr Protokoll ist
      // gerade bei Prüfungen gefragt.
      const response = await apiClient.get('/admin/users?include_inactive=true&include_hidden=true&limit=500');
      setUsers(response.data);
    } catch (error) {
      toast.error('Fehler beim Laden der Benutzerliste');
    }
  };

  // ADM-12: Keyset-Pagination — das Backend liefert max. AUDIT_PAGE_SIZE Zeilen
  // (created_at DESC). Ohne "Mehr laden" wurden in Monaten mit >100 Änderungen die
  // ältesten Einträge stillschweigend abgeschnitten.
  const AUDIT_PAGE_SIZE = 100;
  const fetchAuditLog = async (append = false) => {
    const myId = ++requestId.current;
    if (append) setLoadingMore(true);
    else setLoading(true);
    try {
      const params = new URLSearchParams();
      params.set('month', currentMonth);
      if (filterUserId) params.set('user_id', filterUserId);
      params.set('limit', String(AUDIT_PAGE_SIZE));
      const current = entriesRef.current;
      if (append && current.length > 0) {
        // ADM-12: Komposit-Cursor (created_at, id) — id als Tiebreaker, da created_at
        // bei Bulk-Inserts mehrfach identisch sein kann (sonst werden Zeilen übersprungen).
        const last = current[current.length - 1];
        params.set('before', last.created_at);
        params.set('before_id', last.id);
      }
      const response = await apiClient.get(`/admin/audit-log?${params.toString()}`);
      if (myId !== requestId.current) return; // veraltete Antwort verwerfen
      const data: AuditEntry[] = response.data;
      entriesRef.current = append ? [...current, ...data] : data;
      setEntries(entriesRef.current);
      setHasMore(data.length === AUDIT_PAGE_SIZE);
    } catch (error) {
      if (myId !== requestId.current) return;
      toast.error('Fehler beim Laden des Audit-Logs');
    } finally {
      if (myId === requestId.current) {
        if (append) setLoadingMore(false);
        else setLoading(false);
      }
    }
  };

  return (
    <div>
      <div className="flex items-center space-x-3 mb-8">
        <ScrollText size={28} className="text-primary" />
        <h1 className="text-3xl font-bold text-gray-900">Änderungsprotokoll</h1>
      </div>

      {/* Filters */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center gap-4 mb-6">
        <MonthSelector value={currentMonth} onChange={setCurrentMonth} />
        <select
          aria-label="Mitarbeitende filtern"
          value={filterUserId}
          onChange={(e) => setFilterUserId(e.target.value)}
          className="min-w-0 max-w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary text-sm"
        >
          <option value="">Alle Mitarbeitende</option>
          <optgroup label="Aktive Mitarbeitende">
            {users.filter((u) => u.is_active !== false).map((u) => (
              <option key={u.id} value={u.id}>
                {u.last_name}, {u.first_name}{u.is_hidden ? ' (ausgeblendet)' : ''}
              </option>
            ))}
          </optgroup>
          {users.some((u) => u.is_active === false) && (
            <optgroup label="Ausgeschiedene Mitarbeitende">
              {users.filter((u) => u.is_active === false).map((u) => (
                <option key={u.id} value={u.id}>
                  {u.last_name}, {u.first_name} (ausgeschieden)
                </option>
              ))}
            </optgroup>
          )}
        </select>
      </div>

      {/* Audit Log */}
      <div className="bg-white rounded-xl shadow-xs border border-gray-200 overflow-hidden">
        {/* Desktop Table */}
        <div className="hidden lg:block overflow-x-auto">
          <table className="w-full">
            <thead className="bg-gray-50 border-b border-gray-200">
              <tr>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Zeitpunkt</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Mitarbeiter</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Geändert von</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Aktion</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Quelle</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Alte Werte</th>
                <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Neue Werte</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center">
                    <LoadingSpinner text="Lade Protokoll..." />
                  </td>
                </tr>
              ) : entries.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-4 text-center text-gray-500">Keine Einträge vorhanden</td>
                </tr>
              ) : (
                entries.map((entry) => (
                  <tr key={entry.id} className="hover:bg-gray-50">
                    <td className="px-4 py-3 text-sm text-gray-900">
                      {format(new Date(entry.created_at), 'dd.MM.yyyy HH:mm')}
                    </td>
                    <td className="px-4 py-3 text-sm text-gray-900">
                      {entry.user_last_name}, {entry.user_first_name}
                    </td>
                    <td className="px-4 py-3 text-sm text-gray-900">
                      {changedByName(entry, 'last-first')}
                    </td>
                    <td className="px-4 py-3 text-sm">
                      <span className={`px-2 py-1 rounded-sm text-xs font-medium ${actionColors[entry.action] || ''}`}>
                        {actionLabels[entry.action] || entry.action}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-sm text-gray-500">
                      {sourceLabels[entry.source] || entry.source}
                    </td>
                    <td className="px-4 py-3 text-xs text-gray-600">
                      <AuditValues
                        date={entry.old_date}
                        start={entry.old_start_time}
                        end={entry.old_end_time}
                        rawStart={entry.old_raw_start_time}
                        presenceEnd={entry.old_presence_end_time}
                        breakMinutes={entry.old_break_minutes}
                        note={entry.old_note}
                      />
                    </td>
                    <td className="px-4 py-3 text-xs text-gray-600">
                      <AuditValues
                        date={entry.new_date}
                        start={entry.new_start_time}
                        end={entry.new_end_time}
                        rawStart={entry.new_raw_start_time}
                        presenceEnd={entry.new_presence_end_time}
                        breakMinutes={entry.new_break_minutes}
                        note={entry.new_note}
                      />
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
            <div className="p-6 flex justify-center">
              <LoadingSpinner text="Lade Protokoll..." />
            </div>
          ) : entries.length === 0 ? (
            <div className="p-6 text-center text-gray-500">Keine Einträge vorhanden</div>
          ) : (
            <div className="divide-y divide-gray-200">
              {entries.map((entry) => (
                <div key={entry.id} className="p-4 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-medium text-gray-900">
                      {entry.user_last_name}, {entry.user_first_name}
                    </span>
                    <span className={`px-2 py-1 rounded-sm text-xs font-medium ${actionColors[entry.action] || ''}`}>
                      {actionLabels[entry.action] || entry.action}
                    </span>
                  </div>
                  <div className="text-xs text-gray-500">
                    {format(new Date(entry.created_at), 'dd.MM.yyyy HH:mm')} | von {changedByName(entry, 'first-last')} | {sourceLabels[entry.source] || entry.source}
                  </div>
                  {/* ops-10: dieselben Werte wie die Desktop-Tabelle (Pause, tatsächliche
                      Stempel, Anwesenheitsende, Freitext) — AuditValues ist die eine Quelle. */}
                  <div className="space-y-2 text-xs text-gray-600">
                    <div>
                      <p className="text-[11px] font-semibold uppercase text-gray-400">Alte Werte</p>
                      <AuditValues
                        date={entry.old_date}
                        start={entry.old_start_time}
                        end={entry.old_end_time}
                        rawStart={entry.old_raw_start_time}
                        presenceEnd={entry.old_presence_end_time}
                        breakMinutes={entry.old_break_minutes}
                        note={entry.old_note}
                      />
                    </div>
                    <div>
                      <p className="text-[11px] font-semibold uppercase text-gray-400">Neue Werte</p>
                      <AuditValues
                        date={entry.new_date}
                        start={entry.new_start_time}
                        end={entry.new_end_time}
                        rawStart={entry.new_raw_start_time}
                        presenceEnd={entry.new_presence_end_time}
                        breakMinutes={entry.new_break_minutes}
                        note={entry.new_note}
                      />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* ADM-12: weitere (ältere) Einträge nachladen */}
        {hasMore && !loading && (
          <div className="p-4 text-center border-t border-gray-200">
            <button
              onClick={() => fetchAuditLog(true)}
              disabled={loadingMore}
              className="px-4 py-2 text-sm font-medium text-primary hover:bg-primary/5 rounded-lg disabled:opacity-50"
            >
              {loadingMore ? 'Lädt…' : 'Ältere Einträge laden'}
            </button>
          </div>
        )}
      </div>

      {/* #537 (A2-12): Prüfsummen und Kette des Protokolls */}
      <AuditIntegrityCard />

      {/* #489: Kontovorgänge (security_events) */}
      <SecurityEventsCard />
    </div>
  );
}
