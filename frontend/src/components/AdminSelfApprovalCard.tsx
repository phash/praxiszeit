import { useState } from 'react';
import { Save } from 'lucide-react';
import apiClient from '../api/client';
import { useToast } from '../contexts/ToastContext';
import { getErrorMessage } from '../utils/errorMessage';

/**
 * Vier-Augen-Regel für eigene Anträge von Administratoren (Standard: gilt). Eigene
 * Pausenausnahmen (§ 4 ArbZG) sperrt der Server unabhängig von dieser Einstellung.
 */
export default function AdminSelfApprovalCard({ initialValue }: { initialValue: boolean }) {
  const toast = useToast();
  const [allowed, setAllowed] = useState(initialValue);
  const [saved, setSaved] = useState(initialValue);
  const [saving, setSaving] = useState(false);

  const save = async () => {
    setSaving(true);
    try {
      await apiClient.put('/admin/settings/admin_self_approval_allowed', { value: String(allowed) });
      setSaved(allowed);
      toast.success('Einstellung für eigene Anträge gespeichert.');
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="bg-white rounded-xl shadow-sm p-6">
      <h2 className="text-lg font-semibold text-gray-900 mb-4">Eigene Anträge von Administratoren</h2>
      <p className="text-sm text-gray-500 mb-4">
        Gibt es mehrere Administratoren, genehmigt eigene Änderungs- und Urlaubsanträge eine andere Person
        (4-Augen-Prinzip). Wenn aktiviert, dürfen Administratoren auch ihre eigenen Anträge genehmigen.
        Eigene Pflicht-Pause-Ausnahmen (§4 ArbZG) bleiben davon ausgenommen.{' '}
        <strong>Standardmäßig deaktiviert.</strong>
      </p>
      <p className="text-sm text-gray-500 mb-4">
        Ihre eigenen Zeiten ändern Sie als Administrator auch ohne Antrag: Zeiterfassung → „Journal“.
      </p>
      <div className="flex items-center justify-between gap-4 max-w-sm">
        <label htmlFor="admin-self-approval-toggle" className="text-sm font-medium text-gray-700">
          Administratoren dürfen eigene Anträge selbst genehmigen
        </label>
        <button
          id="admin-self-approval-toggle"
          type="button"
          role="switch"
          aria-checked={allowed}
          onClick={() => setAllowed(!allowed)}
          className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors ${
            allowed ? 'bg-primary' : 'bg-gray-300'
          }`}
        >
          <span
            className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${
              allowed ? 'translate-x-6' : 'translate-x-1'
            }`}
          />
        </button>
      </div>
      <div className="mt-4">
        <button
          type="button"
          onClick={save}
          disabled={saving || allowed === saved}
          className="flex items-center gap-2 px-4 py-2 bg-primary text-white rounded-lg hover:bg-primary-dark disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
        >
          <Save size={16} />
          Speichern
        </button>
      </div>
    </div>
  );
}
