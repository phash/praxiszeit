import { useEffect, useRef, useState } from 'react';
import { format } from 'date-fns';
import { de } from 'date-fns/locale';
import { Plus, X, Trash2, Pencil, ChevronDown, ChevronUp, Building2 } from 'lucide-react';
import apiClient from '../../api/client';
import { useToast } from '../../contexts/ToastContext';
import { showArbzgWarnings, collectAbsenceWarnings, showResponseWarning } from '../../utils/arbzgWarnings';
import { useConfirm } from '../../hooks/useConfirm';
import ConfirmDialog from '../../components/ConfirmDialog';
import { ABSENCE_TYPE_LABELS, ABSENCE_TYPE_COLORS } from '../../constants/absenceTypes';
import MonthSelector from '../../components/MonthSelector';
import { getErrorMessage } from '../../utils/errorMessage';
import { parseHours, formatHoursHM } from '../../utils/formatters';
import { myReasons } from '../../api/absenceReasons';
import { maxSpanEnd } from '../../utils/absenceRules';
import type { AbsenceReason } from '../../api/absenceReasons';

interface CompanyClosure {
  id: string;
  name: string;
  start_date: string;
  end_date: string;
  counts_as_vacation: boolean;
  affected_employees: number;
  // Nur in der Antwort auf Anlegen/Ändern gesetzt (Jahresabschluss veraltet).
  warning?: string | null;
}

interface Employee {
  id: string;
  first_name: string;
  last_name: string;
  is_active: boolean;
  department?: string | null;
}

interface Absence {
  id: string;
  date: string;
  end_date?: string;
  type: 'vacation' | 'sick' | 'training' | 'overtime' | 'other' | 'paid_leave';
  hours: number;
  note?: string;
  reason_id?: string | null;  // #312: eigener Abwesenheitsgrund (nur Bezeichnung/Farbe)
}

export default function AdminAbsences() {
  const toast = useToast();
  const { confirmState, confirm, handleConfirm, handleCancel } = useConfirm();

  const [activeTab, setActiveTab] = useState<'absences' | 'closures'>('absences');
  // Guards against double-submit on both the absence and the closure form.
  const [submitting, setSubmitting] = useState(false);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [selectedEmployee, setSelectedEmployee] = useState<string>('');
  const [departmentFilter, setDepartmentFilter] = useState<string>(''); // #162
  const [currentMonth, setCurrentMonth] = useState(format(new Date(), 'yyyy-MM'));
  const [absences, setAbsences] = useState<Absence[]>([]);
  const [showForm, setShowForm] = useState(false);
  const [isDateRange, setIsDateRange] = useState(false);
  const [expandedEmployees, setExpandedEmployees] = useState<Record<string, boolean>>({});
  const [allAbsences, setAllAbsences] = useState<Record<string, Absence[]>>({});
  const [formData, setFormData] = useState({
    date: format(new Date(), 'yyyy-MM-dd'),
    end_date: '',
    type: 'vacation' as 'vacation' | 'sick' | 'training' | 'overtime' | 'other' | 'paid_leave',
    hours: 0, // nur bei Überstundenausgleich eingegeben; sonst bucht der Server das Tagessoll
    note: '',
    half_day: false,
  });
  // #312: optional custom absence reason (sends reason_id → backend maps the type)
  const [selectedReasonId, setSelectedReasonId] = useState<string | null>(null);
  const [reasons, setReasons] = useState<AbsenceReason[]>([]);

  // Nur Überstundenausgleich behält die eingegebenen Stunden (Backend create_absence);
  // alle anderen Typen buchen das Tagessoll laut Vertrag, nie einen Client-Wert.
  const reasonBehavior = reasons.find(r => r.id === selectedReasonId)?.base_behavior;
  const hoursEditable = selectedReasonId ? reasonBehavior === 'overtime_comp' : formData.type === 'overtime';
  // Halber Tag: nur Einzeltag, nie bei Überstundenausgleich/Krank (wirksamer Typ, auch bei eigenem Grund)
  const showHalfDay = !isDateRange && !hoursEditable && (!!selectedReasonId || formData.type !== 'sick');

  useEffect(() => {
    myReasons().then(setReasons).catch(() => { /* picker just omits custom reasons */ });
  }, []);

  const typeLabels = ABSENCE_TYPE_LABELS;
  // abw-08: jede Zeile ist EIN Tag — immer das konkrete Datum (mit Wochentag),
  // nie die Gesamtspanne der Buchung; eigener Grund (#312) als Bezeichnung.
  const formatAbsenceDay = (d: string, withWeekday: boolean) =>
    format(new Date(d + 'T00:00:00'), withWeekday ? 'EEEE, dd.MM.yyyy' : 'dd.MM.yyyy', { locale: de });
  const absenceLabel = (a: Absence) =>
    (a.reason_id && reasons.find(r => r.id === a.reason_id)?.name) || typeLabels[a.type];
  const typeColors = ABSENCE_TYPE_COLORS;

  // Betriebsferien state
  const [closures, setClosures] = useState<CompanyClosure[]>([]);
  const [showClosureForm, setShowClosureForm] = useState(false);
  const [editingClosureId, setEditingClosureId] = useState<string | null>(null);
  const [closureForm, setClosureForm] = useState({ name: '', start_date: format(new Date(), 'yyyy-MM-dd'), end_date: '', counts_as_vacation: true });

  useEffect(() => {
    loadEmployees();
    loadClosures();
  }, []);

  // Single source of truth for the month/employee load. Guarding the
  // all-employees branch on employees.length avoids the empty first-mount
  // no-op AND the duplicate fetch that a second employees-keyed effect caused
  // on every month change (Review M5).
  useEffect(() => {
    if (selectedEmployee) {
      loadAbsences(selectedEmployee);
    } else if (employees.length > 0) {
      loadAllAbsences();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedEmployee, currentMonth, employees]);

  const loadEmployees = async () => {
    try {
      const res = await apiClient.get('/admin/users');
      setEmployees(res.data.filter((u: Employee) => u.is_active));
    } catch {
      toast.error('Fehler beim Laden der Mitarbeiter');
    }
  };

  const loadClosures = async () => {
    try {
      const res = await apiClient.get('/company-closures');
      setClosures(res.data);
    } catch {
      toast.error('Fehler beim Laden der Betriebsferien');
    }
  };

  const resetClosureForm = () => {
    setEditingClosureId(null);
    setClosureForm({ name: '', start_date: format(new Date(), 'yyyy-MM-dd'), end_date: '', counts_as_vacation: true });
  };

  const handleEditClosure = (closure: CompanyClosure) => {
    setEditingClosureId(closure.id);
    setClosureForm({
      name: closure.name,
      start_date: closure.start_date,
      end_date: closure.end_date,
      counts_as_vacation: closure.counts_as_vacation,
    });
    setShowClosureForm(true);
  };

  const handleSubmitClosure = (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    if (editingClosureId) {
      saveClosure();
      return;
    }
    // abw-04: Anlegen ersetzt gestempelte Zeiteinträge der Teilnehmenden an den
    // Arbeitstagen des Zeitraums (auch rückwirkend) — vorher ausdrücklich bestätigen.
    confirm({
      title: 'Betriebsferien anlegen',
      message: `Zeitraum ${format(new Date(closureForm.start_date + 'T00:00:00'), 'dd.MM.yyyy')} – `
        + `${closureForm.end_date ? format(new Date(closureForm.end_date + 'T00:00:00'), 'dd.MM.yyyy') : '?'}. `
        + 'An den Arbeitstagen dieses Zeitraums werden die bereits gestempelten Zeiteinträge aller teilnehmenden '
        + 'Mitarbeitenden gelöscht und durch Abwesenheitseinträge ersetzt (auch rückwirkend und anerkannte Einträge). '
        + 'Bitte prüfen Sie den Zeitraum.',
      confirmLabel: 'Anlegen',
      variant: 'danger',
      onConfirm: saveClosure,
    });
  };

  const saveClosure = async () => {
    if (submitting) return;
    setSubmitting(true);
    try {
      // Gesamtreview 1.20 B5 (Nachzug): ändern Anlegen oder Speichern Buchungen
      // in einem Jahr mit Jahresabschluss, trägt die Antwort `warning`
      // (veralteter Übertrag) — wie beim Löschen.
      if (editingClosureId) {
        const res = await apiClient.put(`/company-closures/${editingClosureId}`, closureForm);
        toast.success('Betriebsferien aktualisiert – betroffene Abwesenheiten wurden angepasst');
        showResponseWarning(toast, res.data);
      } else {
        const res = await apiClient.post('/company-closures', closureForm);
        toast.success('Betriebsferien eingetragen und Urlaub für alle Mitarbeiter erstellt');
        showResponseWarning(toast, res.data);
      }
      setShowClosureForm(false);
      resetClosureForm();
      loadClosures();
    } catch (error: any) {
      toast.error(getErrorMessage(error, 'Fehler beim Speichern'));
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteClosure = (closure: CompanyClosure) => {
    confirm({
      title: 'Betriebsferien löschen',
      message: `Möchten Sie "${closure.name}" wirklich löschen? Die zugehörigen Urlaubseinträge aller Mitarbeiter werden entfernt.`,
      confirmLabel: 'Löschen',
      variant: 'danger',
      onConfirm: async () => {
        try {
          const res = await apiClient.delete(`/company-closures/${closure.id}`);
          toast.success('Betriebsferien und zugehörige Urlaubseinträge gelöscht');
          // U3: Fix #5 — deleting a closure that touches an already-closed
          // year replies 200 + { warning } instead of the usual 204.
          showResponseWarning(toast, res.data);
          loadClosures();
        } catch (error: any) {
          // abw-09: konkrete Servergründe (409 …) statt generischer Meldung
          toast.error(getErrorMessage(error, 'Fehler beim Löschen'));
        }
      },
    });
  };

  const loadAbsences = async (userId: string) => {
    try {
      const year = currentMonth.split('-')[0];
      const res = await apiClient.get(`/absences?user_id=${userId}&year=${year}`);
      setAbsences(res.data);
    } catch {
      toast.error('Fehler beim Laden der Abwesenheiten');
    }
  };

  // Out-of-order-Schutz: bei schnellem Monatswechsel kann eine ältere (langsamere)
  // Antwort die neueren Daten überschreiben. Last-Write-Wins über allAbsencesSeq.
  const allAbsencesSeq = useRef(0);
  const loadAllAbsences = async () => {
    const seq = ++allAbsencesSeq.current;
    const year = currentMonth.split('-')[0];
    const result: Record<string, Absence[]> = {};
    await Promise.all(
      employees.map(async (emp) => {
        try {
          const res = await apiClient.get(`/absences?user_id=${emp.id}&year=${year}`);
          // abw-01: jede Zeile ist ein Einzeltag (end_date trägt nur die Gesamtspanne
          // der Buchung) — der Monat entscheidet allein über das Tagesdatum.
          result[emp.id] = res.data.filter((a: Absence) => a.date.startsWith(currentMonth));
        } catch {
          result[emp.id] = [];
        }
      })
    );
    if (seq !== allAbsencesSeq.current) return;
    setAllAbsences(result);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetId = selectedEmployee || '';
    if (!targetId) {
      toast.error('Bitte wählen Sie einen Mitarbeiter aus');
      return;
    }
    if (submitting) return;
    setSubmitting(true);
    try {
      const res = await apiClient.post('/absences', {
        user_id: targetId,
        date: formData.date,
        end_date: isDateRange && formData.end_date ? formData.end_date : null,
        type: formData.type,
        // Server ignoriert den Wert außer bei Überstundenausgleich; Schema verlangt > 0
        hours: hoursEditable ? formData.hours : 8,
        note: formData.note || null,
        half_day: showHalfDay && formData.half_day,
        reason_id: selectedReasonId,  // #312: backend maps the type from the reason
      });
      // #376: weiche Kind-krank-Limit-Warnung (§45 SGB V), non-blocking
      showArbzgWarnings(toast, collectAbsenceWarnings(res.data));
      toast.success('Abwesenheit erfolgreich eingetragen');  // abw-05: Jahresabschluss-Hinweis steckt in warnings
      setShowForm(false);
      setIsDateRange(false);
      setSelectedReasonId(null);
      setFormData({ date: format(new Date(), 'yyyy-MM-dd'), end_date: '', type: 'vacation', hours: 0, note: '', half_day: false });
      loadAbsences(targetId);
    } catch (error: any) {
      toast.error(getErrorMessage(error, 'Fehler beim Speichern'));
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = (id: string, userId: string) => {
    confirm({
      title: 'Abwesenheit löschen',
      // abw-09: Folgen für genehmigte Anträge und Betriebsferien vorab nennen
      message: 'Möchten Sie diese Abwesenheit wirklich löschen? Es wird nur dieser eine Tag gelöscht. '
        + 'Ein zugehöriger genehmigter Urlaubsantrag bleibt „Genehmigt“; ein gelöschter Betriebsferien-Tag wird nicht neu gebucht. Liegt eine andere Abwesenheit in den Betriebsferien, wird der Betriebsferien-Tag nach dem Löschen wieder gebucht.',
      confirmLabel: 'Löschen',
      variant: 'danger',
      onConfirm: async () => {
        try {
          const res = await apiClient.delete(`/absences/${id}`);
          toast.success('Abwesenheit gelöscht');
          // abw-05: abgeschlossenes Jahr → 200 + { warning } statt 204
          showResponseWarning(toast, res?.data);
          if (selectedEmployee) {
            loadAbsences(userId);
          } else {
            loadAllAbsences();
          }
        } catch (error: any) {
          // abw-09: konkrete Servergründe (409 …) statt generischer Meldung
          toast.error(getErrorMessage(error, 'Fehler beim Löschen'));
        }
      },
    });
  };

  const toggleEmployee = (empId: string) => {
    setExpandedEmployees(prev => ({ ...prev, [empId]: !prev[empId] }));
  };

  const filteredAbsences = selectedEmployee
    ? absences.filter(a => a.date.startsWith(currentMonth))  // abw-01: Einzeltage, s. loadAllAbsences
    : [];

  // #162 / Review M-C2+M-C3: department filter at component scope (so it also
  // narrows the all-employees overview), with fallback when the selected
  // department no longer exists.
  const departments = Array.from(
    new Set(employees.map(e => e.department).filter(Boolean)),
  ).sort() as string[];
  const effectiveDepartmentFilter = departments.includes(departmentFilter) ? departmentFilter : '';
  const visibleEmployees = effectiveDepartmentFilter
    ? employees.filter(e => e.department === effectiveDepartmentFilter)
    : employees;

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

      <div className="flex items-center justify-between mb-6">
        <h1 className="text-3xl font-bold text-gray-900">Abwesenheiten verwalten</h1>
        {activeTab === 'absences' && selectedEmployee && (
          <button
            onClick={() => setShowForm(!showForm)}
            className="bg-primary hover:bg-primary-dark text-white px-4 py-2 rounded-lg flex items-center space-x-2 transition"
          >
            {showForm ? <X size={20} /> : <Plus size={20} />}
            <span>{showForm ? 'Abbrechen' : 'Abwesenheit eintragen'}</span>
          </button>
        )}
        {activeTab === 'closures' && (
          <button
            onClick={() => {
              if (showClosureForm) {
                setShowClosureForm(false);
                resetClosureForm();
              } else {
                resetClosureForm();
                setShowClosureForm(true);
              }
            }}
            className="bg-primary hover:bg-primary-dark text-white px-4 py-2 rounded-lg flex items-center space-x-2 transition"
          >
            {showClosureForm ? <X size={20} /> : <Building2 size={20} />}
            <span>{showClosureForm ? 'Abbrechen' : 'Betriebsferien erstellen'}</span>
          </button>
        )}
      </div>

      {/* Tab Navigation */}
      <div className="flex space-x-1 mb-6 bg-gray-100 rounded-lg p-1 w-fit">
        <button
          onClick={() => setActiveTab('absences')}
          className={`px-4 py-2 rounded-md text-sm font-medium transition ${
            activeTab === 'absences' ? 'bg-white shadow-sm text-gray-900' : 'text-gray-600 hover:text-gray-900'
          }`}
        >
          Mitarbeiter-Abwesenheiten
        </button>
        <button
          onClick={() => setActiveTab('closures')}
          className={`px-4 py-2 rounded-md text-sm font-medium transition flex items-center space-x-1.5 ${
            activeTab === 'closures' ? 'bg-white shadow-sm text-gray-900' : 'text-gray-600 hover:text-gray-900'
          }`}
        >
          <Building2 size={14} />
          <span>Betriebsferien</span>
        </button>
      </div>

      {/* ===== Betriebsferien Tab ===== */}
      {activeTab === 'closures' && (
        <>
          {showClosureForm && (
            <div className="bg-white rounded-xl shadow-xs border border-gray-200 p-6 mb-6">
              <h3 className="text-lg font-semibold mb-4">
                {editingClosureId ? 'Betriebsferien bearbeiten' : 'Betriebsferien erstellen'}
              </h3>
              <p className="text-sm text-gray-500 mb-4">
                {editingClosureId
                  ? 'Bei Änderung des Zeitraums werden die betroffenen Abwesenheiten automatisch angepasst (neu hinzukommende Arbeitstage erhalten einen Eintrag, entfallene werden entfernt). Wird die Verrechnung umgestellt, ändert sich der Typ der zugehörigen Einträge. Abweichende Einträge einzelner Mitarbeiter bleiben unberührt.'
                  : 'Für alle aktiven Mitarbeiter werden automatisch Abwesenheitseinträge für die Arbeitstage im gewählten Zeitraum erstellt.'}
              </p>
              <form onSubmit={handleSubmitClosure} className="space-y-4">
                <div>
                  <label htmlFor="closure-name" className="block text-sm font-medium text-gray-700 mb-1">Bezeichnung</label>
                  <input
                    id="closure-name"
                    type="text"
                    value={closureForm.name}
                    maxLength={255}
                    onChange={e => setClosureForm(p => ({ ...p, name: e.target.value }))}
                    placeholder="z.B. Betriebsferien Sommer 2026"
                    required
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                  />
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div>
                    <label htmlFor="closure-start" className="block text-sm font-medium text-gray-700 mb-1">Von</label>
                    <input
                      id="closure-start"
                      type="date"
                      value={closureForm.start_date}
                      onChange={e => setClosureForm(p => ({ ...p, start_date: e.target.value }))}
                      required
                      className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                    />
                  </div>
                  <div>
                    <label htmlFor="closure-end" className="block text-sm font-medium text-gray-700 mb-1">Bis</label>
                    <input
                      id="closure-end"
                      type="date"
                      value={closureForm.end_date}
                      onChange={e => setClosureForm(p => ({ ...p, end_date: e.target.value }))}
                      required
                      min={closureForm.start_date}
                      max={maxSpanEnd(closureForm.start_date)}
                      className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                    />
                  </div>
                </div>
                {/* #145: Urlaub vs. bezahlte Freistellung */}
                <div>
                  <p id="closure-accounting-label" className="block text-sm font-medium text-gray-700 mb-2">Verrechnung</p>
                  <div role="radiogroup" aria-labelledby="closure-accounting-label" className="space-y-2">
                    <label className="flex items-start space-x-2 cursor-pointer">
                      <input
                        type="radio"
                        name="counts_as_vacation"
                        checked={closureForm.counts_as_vacation}
                        onChange={() => setClosureForm(p => ({ ...p, counts_as_vacation: true }))}
                        className="mt-1 w-4 h-4 text-primary border-gray-300 focus:ring-primary"
                      />
                      <span className="text-sm text-gray-700">
                        <span className="font-medium">Als Urlaub werten</span>
                        <span className="block text-gray-500">Die freien Tage werden vom Urlaubskonto der Mitarbeiter abgezogen.</span>
                      </span>
                    </label>
                    <label className="flex items-start space-x-2 cursor-pointer">
                      <input
                        type="radio"
                        name="counts_as_vacation"
                        checked={!closureForm.counts_as_vacation}
                        onChange={() => setClosureForm(p => ({ ...p, counts_as_vacation: false }))}
                        className="mt-1 w-4 h-4 text-primary border-gray-300 focus:ring-primary"
                      />
                      <span className="text-sm text-gray-700">
                        <span className="font-medium">Bezahlte Freistellung</span>
                        <span className="block text-gray-500">Wie ein Feiertag: kein Urlaubsabzug, keine Auswirkung aufs Überstundenkonto.</span>
                      </span>
                    </label>
                  </div>
                </div>
                <button type="submit" disabled={submitting} className="w-full bg-primary hover:bg-primary-dark text-white px-4 py-2 rounded-lg transition disabled:opacity-50 disabled:cursor-not-allowed">
                  {editingClosureId ? 'Änderungen speichern' : 'Betriebsferien erstellen & Urlaub eintragen'}
                </button>
              </form>
            </div>
          )}

          <div className="bg-white rounded-xl shadow-xs border border-gray-200 overflow-hidden">
            <div className="px-6 py-4 border-b border-gray-200">
              <h3 className="font-semibold">Betriebsferien</h3>
              <p className="text-sm text-gray-500 mt-0.5">Betriebsweite Schließungszeiten – wahlweise als Urlaub oder bezahlte Freistellung für alle Mitarbeiter</p>
            </div>
            {closures.length === 0 ? (
              <div className="p-6 text-center text-gray-500">
                <Building2 className="mx-auto mb-2 text-gray-300" size={32} />
                <p>Keine Betriebsferien eingetragen</p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[560px]">
                  <thead className="bg-gray-50 border-b border-gray-200">
                    <tr>
                      <th className="px-3 sm:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Bezeichnung</th>
                      <th className="px-3 sm:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Zeitraum</th>
                      <th className="px-3 sm:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Verrechnung</th>
                      <th className="px-3 sm:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Betroffene MA</th>
                      <th className="px-3 sm:px-6 py-3 text-right text-xs font-medium text-gray-500 uppercase">Aktion</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-200">
                    {closures.map(closure => (
                      <tr key={closure.id} className="hover:bg-gray-50">
                        <td className="px-3 sm:px-6 py-4 text-sm font-medium text-gray-900">{closure.name}</td>
                        <td className="px-3 sm:px-6 py-4 text-sm text-gray-600">
                          {format(new Date(closure.start_date + 'T00:00:00'), 'dd.MM.yyyy')} –{' '}
                          {format(new Date(closure.end_date + 'T00:00:00'), 'dd.MM.yyyy')}
                        </td>
                        <td className="px-3 sm:px-6 py-4 text-sm">
                          <span className={`px-2 py-1 rounded-sm text-xs ${closure.counts_as_vacation ? typeColors.vacation : typeColors.paid_leave}`}>
                            {closure.counts_as_vacation ? 'Urlaub' : 'Bezahlte Freistellung'}
                          </span>
                        </td>
                        <td className="px-3 sm:px-6 py-4 text-sm text-gray-600">{closure.affected_employees} Mitarbeiter</td>
                        <td className="px-3 sm:px-6 py-4 text-right">
                          <div className="flex items-center justify-end space-x-1">
                            <button
                              onClick={() => handleEditClosure(closure)}
                              className="p-1.5 text-gray-600 hover:bg-gray-100 rounded-sm transition"
                              aria-label="Betriebsferien bearbeiten"
                            >
                              <Pencil size={16} />
                            </button>
                            <button
                              onClick={() => handleDeleteClosure(closure)}
                              className="p-1.5 text-red-600 hover:bg-red-50 rounded-sm transition"
                              aria-label="Betriebsferien löschen"
                            >
                              <Trash2 size={16} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}

      {/* ===== Abwesenheiten Tab ===== */}
      {activeTab === 'absences' && <>

      {/* Filters */}
      <div className="bg-white rounded-xl shadow-xs border border-gray-200 p-4 mb-6">
        <div className="flex flex-wrap items-center gap-4">
          {departments.length > 0 && (
            <div className="min-w-40">
              <label htmlFor="absence-department-filter" className="block text-sm font-medium text-gray-700 mb-1">Abteilung</label>
              <select
                id="absence-department-filter"
                data-testid="absence-department-filter"
                value={effectiveDepartmentFilter}
                onChange={e => { setDepartmentFilter(e.target.value); setSelectedEmployee(''); setShowForm(false); }}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
              >
                <option value="">Alle Abteilungen</option>
                {departments.map(d => (
                  <option key={d} value={d}>{d}</option>
                ))}
              </select>
            </div>
          )}
          <div className="flex-1 min-w-48">
            <label htmlFor="absence-employee-filter" className="block text-sm font-medium text-gray-700 mb-1">Mitarbeiter</label>
            <select
              id="absence-employee-filter"
              data-testid="absence-employee-filter"
              value={selectedEmployee}
              onChange={e => { setSelectedEmployee(e.target.value); setShowForm(false); }}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
            >
              <option value="">Alle Mitarbeiter</option>
              {visibleEmployees.map(emp => (
                <option key={emp.id} value={emp.id}>
                  {emp.first_name} {emp.last_name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <span className="block text-sm font-medium text-gray-700 mb-1">Monat</span>
            <MonthSelector value={currentMonth} onChange={setCurrentMonth} />
          </div>
        </div>
      </div>

      {/* Form for selected employee */}
      {showForm && selectedEmployee && (
        <div className="bg-white rounded-xl shadow-xs border border-gray-200 p-6 mb-6">
          <h3 className="text-lg font-semibold mb-4">
            Abwesenheit eintragen für{' '}
            {employees.find(e => e.id === selectedEmployee)?.first_name}{' '}
            {employees.find(e => e.id === selectedEmployee)?.last_name}
          </h3>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="flex items-center space-x-2 p-3 bg-gray-50 rounded-lg">
              <input
                type="checkbox"
                id="isDateRange"
                checked={isDateRange}
                onChange={e => { setIsDateRange(e.target.checked); if (!e.target.checked) setFormData(p => ({ ...p, end_date: '' })); }}
                className="w-4 h-4 text-primary border-gray-300 rounded-sm focus:ring-primary"
              />
              <label htmlFor="isDateRange" className="text-sm font-medium text-gray-700 cursor-pointer">
                Zeitraum (mehrere Tage)
              </label>
            </div>

            {/* #167: halber Tag (nur Einzeltag, nicht für Überstunden/Krank) */}
            {showHalfDay && (
              <div className="flex items-center space-x-2 p-3 bg-gray-50 rounded-lg">
                <input
                  type="checkbox"
                  id="admin-halfDay"
                  checked={formData.half_day}
                  onChange={e => setFormData(p => ({ ...p, half_day: e.target.checked }))}
                  className="w-4 h-4 text-primary border-gray-300 rounded-sm focus:ring-primary"
                />
                <label htmlFor="admin-halfDay" className="text-sm font-medium text-gray-700 cursor-pointer">
                  Halber Tag (zählt als 0,5 Tag)
                </label>
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
              <div>
                <label htmlFor="admin-absence-date" className="block text-sm font-medium text-gray-700 mb-1">{isDateRange ? 'Von' : 'Datum'}</label>
                <input
                  id="admin-absence-date"
                  type="date"
                  value={formData.date}
                  onChange={e => setFormData(p => ({ ...p, date: e.target.value }))}
                  required
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                />
              </div>
              {isDateRange && (
                <div>
                  <label htmlFor="admin-absence-end-date" className="block text-sm font-medium text-gray-700 mb-1">Bis</label>
                  <input
                    id="admin-absence-end-date"
                    type="date"
                    value={formData.end_date}
                    onChange={e => setFormData(p => ({ ...p, end_date: e.target.value }))}
                    required
                    min={formData.date}
                    max={maxSpanEnd(formData.date)}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                  />
                </div>
              )}
              <div>
                <label htmlFor="admin-absence-type" className="block text-sm font-medium text-gray-700 mb-1">Typ</label>
                <select
                  id="admin-absence-type"
                  value={selectedReasonId ? `reason:${selectedReasonId}` : formData.type}
                  onChange={e => {
                    const v = e.target.value;
                    if (v.startsWith('reason:')) {
                      setSelectedReasonId(v.slice('reason:'.length));
                    } else {
                      setSelectedReasonId(null);
                      setFormData(p => ({ ...p, type: v as any }));
                    }
                  }}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
                >
                  <option value="vacation">Urlaub</option>
                  <option value="sick">Krank</option>
                  <option value="training">Fortbildung (außer Haus)</option>
                  <option value="overtime">Überstundenausgleich</option>
                  <option value="paid_leave">Bezahlte Freistellung (kein Urlaubsabzug)</option>
                  <option value="other">Sonstiges</option>
                  {reasons.length > 0 && (
                    <optgroup label="Eigene Gründe">
                      {reasons.map(r => (
                        <option key={r.id} value={`reason:${r.id}`}>{r.name}</option>
                      ))}
                    </optgroup>
                  )}
                </select>
                {formData.type === 'paid_leave' && (
                  <p className="text-xs text-gray-500 mt-1">
                    Bezahlte Freistellung reduziert das Tagessoll, wird aber <strong>nicht</strong> vom Urlaubskonto abgezogen
                    (z.&nbsp;B. KV-/ÄK-Termine).
                  </p>
                )}
              </div>
              <div>
                <label htmlFor="admin-absence-hours" className="block text-sm font-medium text-gray-700 mb-1">Stunden{isDateRange && ' (pro Tag)'}</label>
                <input
                  id="admin-absence-hours"
                  type="number"
                  step="0.5"
                  min="0.5"
                  value={hoursEditable && formData.hours > 0 ? formData.hours : ''}
                  onChange={e => setFormData(p => ({ ...p, hours: parseHours(e.target.value) }))}
                  required={hoursEditable}
                  disabled={!hoursEditable}
                  placeholder={hoursEditable ? '' : '–'}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary disabled:bg-gray-100 disabled:text-gray-400"
                />
                <p className="text-xs text-gray-500 mt-1">
                  {hoursEditable
                    ? 'Wird an der Abwesenheit gespeichert – bei Tagesplan das Tagessoll des Tages. Das Überstundenkonto sinkt immer um das Tagessoll.'
                    : showHalfDay && formData.half_day
                    ? 'Halber Tag: 0,5 × Tagessoll wird automatisch gebucht'
                    : 'Es wird das Tagessoll laut Vertrag gebucht'}
                </p>
              </div>
            </div>

            <div>
              <label htmlFor="admin-absence-note" className="block text-sm font-medium text-gray-700 mb-1">Notiz</label>
              <input
                id="admin-absence-note"
                type="text"
                value={formData.note}
                onChange={e => setFormData(p => ({ ...p, note: e.target.value }))}
                placeholder="Optional"
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full bg-primary hover:bg-primary-dark text-white px-4 py-2 rounded-lg transition disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Speichern
            </button>
          </form>
        </div>
      )}

      {/* Single employee view */}
      {selectedEmployee ? (
        <div className="bg-white rounded-xl shadow-xs border border-gray-200 overflow-hidden">
          <div className="px-6 py-4 border-b border-gray-200">
            <h3 className="font-semibold">
              Abwesenheiten von {employees.find(e => e.id === selectedEmployee)?.first_name}{' '}
              {employees.find(e => e.id === selectedEmployee)?.last_name} – {currentMonth}
            </h3>
          </div>
          {filteredAbsences.length === 0 ? (
            <div className="p-6 text-center text-gray-500">Keine Abwesenheiten in diesem Monat</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px]">
                <thead className="bg-gray-50 border-b border-gray-200">
                  <tr>
                    <th className="px-3 sm:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Datum</th>
                    <th className="px-3 sm:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Typ</th>
                    <th className="px-3 sm:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Stunden</th>
                    <th className="px-3 sm:px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Notiz</th>
                    <th className="px-3 sm:px-6 py-3 text-right text-xs font-medium text-gray-500 uppercase">Aktion</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-200">
                  {filteredAbsences.map(absence => (
                    <tr key={absence.id} className="hover:bg-gray-50">
                      <td className="px-3 sm:px-6 py-4 text-sm text-gray-900">
                        {formatAbsenceDay(absence.date, true)}
                      </td>
                      <td className="px-3 sm:px-6 py-4 text-sm">
                        <span className={`px-2 py-1 rounded-sm text-xs ${typeColors[absence.type]}`}>
                          {absenceLabel(absence)}
                        </span>
                      </td>
                      <td className="px-3 sm:px-6 py-4 text-sm text-gray-900">{formatHoursHM(absence.hours)} h</td>
                      <td className="px-3 sm:px-6 py-4 text-sm text-gray-500">{absence.note || '–'}</td>
                      <td className="px-3 sm:px-6 py-4 text-right">
                        <button
                          onClick={() => handleDelete(absence.id, selectedEmployee)}
                          className="p-1.5 text-red-600 hover:bg-red-50 rounded-sm transition"
                          aria-label="Löschen"
                        >
                          <Trash2 size={16} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : (
        /* All employees overview */
        <div className="space-y-3">
          {visibleEmployees.map(emp => {
            const empAbsences = allAbsences[emp.id] || [];
            const isExpanded = expandedEmployees[emp.id];
            return (
              <div key={emp.id} className="bg-white rounded-xl shadow-xs border border-gray-200 overflow-hidden">
                {/* R1-C-09/R1-C-01: Kopf als Zeile mit zwei getrennten Knöpfen (kein Knopf im
                    Knopf); lange Namen brechen um, „+ Eintragen“ bleibt sichtbar. */}
                <div className="flex items-center gap-2 pr-4 sm:pr-6 hover:bg-gray-50 transition">
                  <button
                    onClick={() => toggleEmployee(emp.id)}
                    aria-expanded={!!isExpanded}
                    className="flex-1 min-w-0 pl-4 sm:pl-6 py-4 flex items-center justify-between gap-2 text-left"
                  >
                    <span className="flex flex-wrap items-center gap-x-3 gap-y-1 min-w-0">
                      <span className="font-semibold text-gray-900 break-words min-w-0">
                        {emp.first_name} {emp.last_name}
                      </span>
                      {empAbsences.length > 0 && (
                        <span className="text-sm text-gray-500">
                          {empAbsences.length} {empAbsences.length === 1 ? 'Eintrag' : 'Einträge'}
                        </span>
                      )}
                      {empAbsences.length === 0 && (
                        <span className="text-sm text-gray-400">Keine Abwesenheiten</span>
                      )}
                    </span>
                    {isExpanded
                      ? <ChevronUp size={16} className="text-gray-400 shrink-0" aria-hidden="true" />
                      : <ChevronDown size={16} className="text-gray-400 shrink-0" aria-hidden="true" />}
                  </button>
                  <button
                    onClick={() => {
                      setSelectedEmployee(emp.id);
                      setShowForm(true);
                    }}
                    aria-label={`Abwesenheit für ${emp.first_name} ${emp.last_name} eintragen`}
                    className="shrink-0 text-xs bg-primary text-white px-2 py-1 min-h-6 rounded-sm hover:bg-primary-dark transition"
                  >
                    + Eintragen
                  </button>
                </div>

                {isExpanded && empAbsences.length > 0 && (
                  <div className="border-t border-gray-200">
                    <div className="overflow-x-auto">
                      <table className="w-full min-w-[560px]">
                        <thead className="bg-gray-50">
                          <tr>
                            <th className="px-3 sm:px-6 py-2 text-left text-xs font-medium text-gray-500 uppercase">Datum</th>
                            <th className="px-3 sm:px-6 py-2 text-left text-xs font-medium text-gray-500 uppercase">Typ</th>
                            <th className="px-3 sm:px-6 py-2 text-left text-xs font-medium text-gray-500 uppercase">Std.</th>
                            <th className="px-3 sm:px-6 py-2 text-right text-xs font-medium text-gray-500 uppercase">Aktion</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-gray-100">
                          {empAbsences.map(absence => (
                            <tr key={absence.id} className="hover:bg-gray-50">
                              <td className="px-3 sm:px-6 py-3 text-sm text-gray-900">
                                {formatAbsenceDay(absence.date, true)}
                              </td>
                              <td className="px-3 sm:px-6 py-3 text-sm">
                                <span className={`px-2 py-0.5 rounded-sm text-xs ${typeColors[absence.type]}`}>
                                  {absenceLabel(absence)}
                                </span>
                              </td>
                              <td className="px-3 sm:px-6 py-3 text-sm text-gray-900">{formatHoursHM(absence.hours)} h</td>
                              <td className="px-3 sm:px-6 py-3 text-right">
                                <button
                                  onClick={() => handleDelete(absence.id, emp.id)}
                                  className="p-1 text-red-600 hover:bg-red-50 rounded-sm transition"
                                  aria-label="Löschen"
                                >
                                  <Trash2 size={14} />
                                </button>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      </> /* end absences tab */}
    </div>
  );
}
