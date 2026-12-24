import { useCallback, useEffect, useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { useToast } from '../contexts/ToastContext';
import { getErrorMessage } from '../utils/errorMessage';
import { useConfirm } from '../hooks/useConfirm';
import ConfirmDialog from './ConfirmDialog';
import HandbookHint from './HandbookHint';
import * as api from '../api/absenceReasons';
import type { AbsenceReason, AbsenceReasonBehavior } from '../api/absenceReasons';

const BEHAVIORS: AbsenceReasonBehavior[] = ['worked', 'paid_free', 'overtime_comp', 'unpaid_free'];

/**
 * #312: Verwaltung eigener Abwesenheitsgründe (Einstellungen). Anlegen
 * (Freitext + Basis-Verhalten + Farbe), Umbenennen/Umfärben, (De-)Aktivieren,
 * Löschen (nur wenn unbenutzt). Das Basis-Verhalten ist nach dem Anlegen fix.
 */
export default function AbsenceReasonsManager() {
  const toast = useToast();
  const { confirmState, confirm, handleConfirm, handleCancel } = useConfirm();
  const [reasons, setReasons] = useState<AbsenceReason[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  // new reason form
  const [name, setName] = useState('');
  const [behavior, setBehavior] = useState<AbsenceReasonBehavior>('worked');
  const [color, setColor] = useState('#3366cc');
  const [tracksChildSick, setTracksChildSick] = useState(false); // #376

  const load = useCallback(async () => {
    try {
      setReasons(await api.listReasons(true));
    } catch (err) {
      toast.error(getErrorMessage(err, 'Fehler beim Laden der Abwesenheitsgründe'));
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || busy) return;
    setBusy(true);
    try {
      await api.createReason({
        name: name.trim(), base_behavior: behavior, color,
        tracks_child_sick_limit: behavior === 'unpaid_free' ? tracksChildSick : false, // #376
      });
      setName('');
      setTracksChildSick(false);
      toast.success('Abwesenheitsgrund angelegt');
      await load();
    } catch (err) {
      toast.error(getErrorMessage(err, 'Fehler beim Anlegen'));
    } finally {
      setBusy(false);
    }
  };

  // #376: kuratierte Vorlage per 1-Klick aktivieren (legt einen eigenen Grund an).
  const activatePreset = async (p: api.AbsenceReasonPreset) => {
    if (busy) return;
    setBusy(true);
    try {
      await api.createReason({
        name: p.name, color: p.color, base_behavior: p.base_behavior,
        tracks_child_sick_limit: p.tracks_child_sick_limit,
      });
      toast.success(`„${p.name}" aktiviert`);
      await load();
    } catch (err) {
      toast.error(getErrorMessage(err, 'Vorlage konnte nicht aktiviert werden'));
    } finally {
      setBusy(false);
    }
  };

  const saveRow = async (r: AbsenceReason, patch: Partial<AbsenceReason>) => {
    try {
      await api.updateReason(r.id, patch);
      await load();
    } catch (err) {
      toast.error(getErrorMessage(err, 'Fehler beim Speichern'));
    }
  };

  const remove = (r: AbsenceReason) => {
    confirm({
      title: 'Grund löschen?',
      message: `„${r.name}" wird gelöscht. Geht nur, wenn keine Abwesenheit ihn nutzt — sonst bitte deaktivieren.`,
      confirmLabel: 'Löschen',
      variant: 'danger',
      onConfirm: async () => {
        try {
          await api.deleteReason(r.id);
          toast.success('Grund gelöscht');
          await load();
        } catch (err) {
          toast.error(getErrorMessage(err, 'Konnte nicht gelöscht werden (evtl. in Benutzung — deaktivieren)'));
        }
      },
    });
  };

  return (
    <div className="bg-white rounded-xl shadow-sm p-6">
      <div className="flex items-center gap-2 mb-2">
        <h2 className="text-lg font-semibold text-gray-900">Eigene Abwesenheitsgründe</h2>
        <HandbookHint hintId="settings-absence-reasons" />
      </div>
      <p className="text-sm text-gray-500 mb-4">
        Legen Sie eigene Gründe an (z. B. „Schule" für Azubis). Das <strong>Basis-Verhalten</strong> bestimmt die
        Berechnung und ist nach dem Anlegen fix. Gründe lassen sich umbenennen, umfärben und deaktivieren.
      </p>

      <form onSubmit={add} className="flex flex-wrap items-end gap-2 mb-4">
        <div className="flex-1 min-w-[160px]">
          <label htmlFor="reason-new-name" className="block text-xs font-medium text-gray-600 mb-1">Bezeichnung</label>
          <input
            id="reason-new-name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={80}
            placeholder="z. B. Schule"
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-primary focus:border-primary"
          />
        </div>
        <div className="min-w-[180px]">
          <label htmlFor="reason-new-behavior" className="block text-xs font-medium text-gray-600 mb-1">Verhalten</label>
          <select
            id="reason-new-behavior"
            value={behavior}
            onChange={(e) => setBehavior(e.target.value as AbsenceReasonBehavior)}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-primary focus:border-primary"
          >
            {BEHAVIORS.map((b) => (
              <option key={b} value={b}>{api.BEHAVIOR_LABELS[b]}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="reason-new-color" className="block text-xs font-medium text-gray-600 mb-1">Farbe</label>
          <input id="reason-new-color" type="color" value={color} onChange={(e) => setColor(e.target.value)}
                 className="h-9 w-12 rounded border border-gray-300" />
        </div>
        <button type="submit" disabled={busy || !name.trim()}
                className="flex items-center gap-1 px-3 py-2 bg-primary text-white rounded-lg text-sm disabled:opacity-50">
          <Plus size={16} /> Hinzufügen
        </button>
      </form>
      {behavior === 'unpaid_free' && (
        <label className="flex items-center gap-2 text-xs text-gray-600 mb-2">
          <input type="checkbox" checked={tracksChildSick}
                 onChange={(e) => setTracksChildSick(e.target.checked)} />
          Gegen das Kind-krank-Jahreslimit zählen (§45 SGB V)
        </label>
      )}
      <p className="text-xs text-gray-400 mb-4">{api.BEHAVIOR_HINTS[behavior]}</p>

      {/* #376: Vorlagen zum 1-Klick-Aktivieren (bereits aktivierte per Name ausgeblendet) */}
      {api.ABSENCE_REASON_PRESETS.some((p) => !reasons.some((r) => r.name === p.name)) && (
        <div className="mb-4">
          {/* Inline neben dem Text: Das Handbuch-Bild (praxisleitung.ts, Marker „vorlagen“) sucht die
              Knopfzeile als erstes div-Geschwister dieses <p>. */}
          <p className="inline-block text-xs font-medium text-gray-600 mb-1">Vorlagen (1-Klick aktivieren)</p>{' '}
          <HandbookHint hintId="settings-reason-presets" />
          <div className="flex flex-wrap gap-2">
            {api.ABSENCE_REASON_PRESETS.filter((p) => !reasons.some((r) => r.name === p.name)).map((p) => (
              <button
                key={p.name}
                type="button"
                disabled={busy}
                onClick={() => activatePreset(p)}
                title={api.BEHAVIOR_HINTS[p.base_behavior]}
                className="inline-flex items-center gap-1 text-xs text-gray-800 px-2 py-1 rounded border disabled:opacity-50"
                // R1-C-02: Vorlagenfarbe nur als Rahmen + Punkt — als Schriftfarbe lag sie unter 4,5:1.
                style={{ borderColor: p.color }}
              >
                <span aria-hidden="true" className="inline-block h-2 w-2 rounded-full" style={{ backgroundColor: p.color }} />
                + {p.name}
              </button>
            ))}
          </div>
        </div>
      )}

      {loading ? (
        <p className="text-sm text-gray-500">Lädt…</p>
      ) : reasons.length === 0 ? (
        <p className="text-sm text-gray-500">Noch keine eigenen Gründe angelegt.</p>
      ) : (
        <ul className="divide-y divide-gray-100">
          {reasons.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
              <input
                type="color"
                value={r.color || '#888888'}
                onChange={(e) => saveRow(r, { color: e.target.value })}
                className="h-7 w-9 rounded border border-gray-300 shrink-0"
                title="Farbe ändern"
                aria-label={`Farbe des Grundes „${r.name}“`}
              />
              <input
                defaultValue={r.name}
                aria-label={`Name des Grundes „${r.name}“`}
                onBlur={(e) => { const v = e.target.value.trim(); if (v && v !== r.name) saveRow(r, { name: v }); }}
                className={`flex-1 min-w-[8rem] rounded border-gray-200 text-sm ${r.is_active ? '' : 'text-gray-400 line-through'}`}
              />
              <span className="text-xs text-gray-500 shrink-0 w-36">{api.BEHAVIOR_LABELS[r.base_behavior]}</span>
              <label className="flex items-center gap-1 text-xs text-gray-600 shrink-0" title="Aktiv">
                <input type="checkbox" checked={r.is_active}
                       onChange={(e) => saveRow(r, { is_active: e.target.checked })} />
                aktiv
              </label>
              <button onClick={() => remove(r)} className="text-gray-400 hover:text-red-600 shrink-0"
                      aria-label={`„${r.name}“ löschen`}>
                <Trash2 size={16} />
              </button>
            </li>
          ))}
        </ul>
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
    </div>
  );
}
