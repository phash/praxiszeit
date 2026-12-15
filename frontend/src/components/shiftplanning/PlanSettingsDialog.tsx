import { useEffect, useId, useState } from 'react';
import DialogFocusTrap from '../DialogFocusTrap';
import { X } from 'lucide-react';
import Button from '../Button';
import FormInput from '../FormInput';
import FormTextarea from '../FormTextarea';
import FormSelect from '../FormSelect';
import { useToast } from '../../contexts/ToastContext';
import { getErrorMessage } from '../../utils/errorMessage';
import * as api from '../../api/shiftPlanning';
import type { PlanDetail } from '../../api/shiftPlanning';
import { formatIsoDateDe } from '../../utils/formatters';
import {
  ROTATION_MAX_WEEKS,
  ROTATION_MIN_WEEKS,
  isoWeekNumber,
  nextActiveRotationWeeks,
  weekMonday,
} from '../../utils/shiftRotation';

function todayIso(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

const WEEK_COUNTS = Array.from(
  { length: ROTATION_MAX_WEEKS - ROTATION_MIN_WEEKS + 1 },
  (_, i) => ROTATION_MIN_WEEKS + i,
);

interface Props {
  isOpen: boolean;
  plan: PlanDetail;
  onSaved: () => void;
  onClose: () => void;
}

/**
 * Plan-Einstellungen (#305 M2): Name, Beschreibung und das optionale
 * Aktiv-Datums-Fenster (KW-Planung) eines Schichtplans bearbeiten.
 * #607: Wiederholung „jede Woche“ oder „im Wechsel alle N Wochen“ (Woche k,
 * Stichtag = Montag). PUT ist Vollersatz — die Nutzlast trägt immer alle Felder.
 */
export default function PlanSettingsDialog({ isOpen, plan, onSaved, onClose }: Props) {
  const titleId = useId();
  const toast = useToast();
  const [name, setName] = useState(plan.name);
  const [description, setDescription] = useState(plan.description ?? '');
  const [from, setFrom] = useState(plan.active_from_date ?? '');
  const [until, setUntil] = useState(plan.active_until_date ?? '');
  const [visible, setVisible] = useState(plan.visible_to_employees);
  const [rotating, setRotating] = useState(plan.rotation_weeks != null);
  const [weeks, setWeeks] = useState(plan.rotation_weeks ?? 2);
  const [position, setPosition] = useState((plan.rotation_position ?? 0) + 1); // Anzeige 1-basiert
  const [anchor, setAnchor] = useState(plan.rotation_anchor_date ?? weekMonday(todayIso()));
  const [submitting, setSubmitting] = useState(false);

  const resetRotation = () => {
    setRotating(plan.rotation_weeks != null);
    setWeeks(plan.rotation_weeks ?? 2);
    setPosition((plan.rotation_position ?? 0) + 1);
    setAnchor(plan.rotation_anchor_date ?? weekMonday(todayIso()));
  };

  useEffect(() => {
    if (isOpen) {
      setName(plan.name);
      setDescription(plan.description ?? '');
      setFrom(plan.active_from_date ?? '');
      setUntil(plan.active_until_date ?? '');
      setVisible(plan.visible_to_employees);
      resetRotation();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen]);

  if (!isOpen) return null;

  const windowInvalid = !!from && !!until && from > until;
  const rotationInvalid = rotating && (!anchor || position < 1 || position > weeks);
  const anchorMonday = anchor ? weekMonday(anchor) : '';
  const previewWeeks =
    rotating && anchorMonday && !rotationInvalid
      ? nextActiveRotationWeeks(
          {
            is_active: plan.is_active,
            active_from_date: from || null,
            active_until_date: until || null,
            rotation_weeks: weeks,
            rotation_position: position - 1,
            rotation_anchor_date: anchorMonday,
          },
          todayIso(),
          3,
          // Ein noch nicht eingeschalteter Entwurf ohne Fenster: reinen Rhythmus zeigen.
          !plan.is_active && !from && !until,
        )
      : [];

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || windowInvalid || rotationInvalid || submitting) return;
    setSubmitting(true);
    try {
      await api.updatePlan(plan.id, {
        name: name.trim(),
        description: description.trim() || null,
        active_from_date: from || null,
        active_until_date: until || null,
        visible_to_employees: visible,
        rotation_weeks: rotating ? weeks : null,
        rotation_position: rotating ? position - 1 : null,
        rotation_anchor_date: rotating ? anchorMonday : null,
      });
      toast.success('Plan gespeichert');
      onSaved();
      onClose();
    } catch (err) {
      toast.error(getErrorMessage(err, 'Fehler beim Speichern'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <DialogFocusTrap focusTrapOptions={{ allowOutsideClick: true, escapeDeactivates: true, onDeactivate: onClose }}>
        <div role="dialog" aria-modal="true" aria-labelledby={titleId} className="bg-white rounded-xl shadow-lg w-full max-w-lg max-h-[90vh] overflow-y-auto">
          <div className="flex items-center justify-between border-b border-gray-200 p-4">
            <h3 id={titleId} className="text-lg font-semibold text-gray-900">Plan-Einstellungen</h3>
            <button onClick={onClose} aria-label="Schließen" className="text-gray-400 hover:text-gray-600">
              <X size={20} />
            </button>
          </div>
          <form onSubmit={save} className="p-4 space-y-4">
            {/* #461 K-9: 255 wie die Server-Grenze (#450). Ohne sie meldet das
                Hinweisfenster die englische Pydantic-Rohmeldung. */}
            <FormInput label="Name" value={name} onChange={(e) => setName(e.target.value)} required maxLength={255} />
            <FormTextarea
              label="Beschreibung (optional)"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={2}
            />
            <div>
              <span className="block text-sm font-medium text-gray-700 mb-1">
                Automatisch aktiv im Zeitraum (optional)
              </span>
              <div className="grid grid-cols-2 gap-4">
                <FormInput label="von" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
                <FormInput
                  label="bis"
                  type="date"
                  value={until}
                  onChange={(e) => setUntil(e.target.value)}
                  error={windowInvalid ? '„bis" darf nicht vor „von" liegen' : undefined}
                />
              </div>
              <p className="mt-1 text-xs text-gray-400">
                Leer lassen für „keine automatische Aktivierung". Eine offene Grenze ist erlaubt (nur „von" oder nur „bis").
                Unabhängig davon kann der Plan jederzeit manuell aktiv geschaltet werden.
              </p>
            </div>
            <fieldset className="rounded-lg border border-gray-200 p-3 space-y-3">
              <legend className="px-1 text-sm font-medium text-gray-700">Wiederholung</legend>
              <div className="flex flex-wrap gap-4 text-sm text-gray-700">
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="radio"
                    name="rotation-mode"
                    checked={!rotating}
                    onChange={() => setRotating(false)}
                  />
                  jede Woche
                </label>
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="radio"
                    name="rotation-mode"
                    checked={rotating}
                    onChange={() => setRotating(true)}
                  />
                  im Wechsel
                </label>
              </div>
              {rotating && (
                <>
                  <div className="grid grid-cols-2 gap-4">
                    <FormSelect
                      label="alle … Wochen"
                      value={weeks}
                      onChange={(e) => {
                        const n = Number(e.target.value);
                        setWeeks(n);
                        if (position > n) setPosition(n);
                      }}
                    >
                      {WEEK_COUNTS.map((n) => (
                        <option key={n} value={n}>
                          alle {n} Wochen
                        </option>
                      ))}
                    </FormSelect>
                    <FormSelect
                      label="dieser Plan ist"
                      value={position}
                      onChange={(e) => setPosition(Number(e.target.value))}
                    >
                      {Array.from({ length: weeks }, (_, i) => i + 1).map((k) => (
                        <option key={k} value={k}>
                          Woche {k} von {weeks}
                        </option>
                      ))}
                    </FormSelect>
                  </div>
                  <FormInput
                    label="Stichtag (Woche beginnt am Montag)"
                    type="date"
                    value={anchor}
                    onChange={(e) => setAnchor(e.target.value)}
                    required
                    error={!anchor ? 'Bitte einen Stichtag wählen' : undefined}
                    helperText={
                      anchorMonday
                        ? `Woche 1 ist die Woche ab Montag, ${formatIsoDateDe(anchorMonday)} (KW ${isoWeekNumber(anchorMonday)}).`
                        : undefined
                    }
                  />
                  <p className="text-xs text-gray-600" data-testid="rotation-preview">
                    {previewWeeks.length > 0
                      ? `Nächste Wochen, in denen dieser Plan gilt: ${previewWeeks
                          .map((m) => `KW ${isoWeekNumber(m)} (ab ${formatIsoDateDe(m)})`)
                          .join(', ')}`
                      : 'In den nächsten Wochen gilt dieser Plan nicht — prüfen Sie Zeitraum und Stichtag.'}
                  </p>
                  <p className="text-xs text-gray-400">
                    Für einen Wechsel legen Sie je Woche einen eigenen Plan an (z. B. „Woche 1 von 2“ und
                    „Woche 2 von 2“, gleicher Stichtag) und schalten beide aktiv. Gezählt wird ab dem Stichtag,
                    nicht nach gerader/ungerader Kalenderwoche — so bleibt der Wechsel auch über ein Jahr mit
                    KW 53 gleichmäßig.
                  </p>
                </>
              )}
            </fieldset>
            <div className="rounded-lg border border-gray-200 p-3">
              <label className="flex items-start gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={visible}
                  onChange={(e) => setVisible(e.target.checked)}
                  className="mt-0.5 rounded border-gray-300"
                />
                <span className="text-sm text-gray-700">
                  Für Mitarbeitende sichtbar
                  <span className="mt-1 block text-xs text-gray-400">
                    Der Plan erscheint dann in der Mitarbeiteransicht, auch wenn er heute noch nicht gilt —
                    etwa um einen ab September geltenden Plan vorab bekannt zu machen. Ein heute aktiver Plan
                    ist ohnehin sichtbar.
                  </span>
                </span>
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="secondary" type="button" onClick={onClose}>
                Abbrechen
              </Button>
              <Button variant="primary" type="submit" loading={submitting} disabled={submitting || windowInvalid || rotationInvalid || !name.trim()}>
                Speichern
              </Button>
            </div>
          </form>
        </div>
      </DialogFocusTrap>
    </div>
  );
}
