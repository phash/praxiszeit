import { useEffect } from 'react';
import { X } from 'lucide-react';
import type { RequestImpactController } from '../hooks/useRequestImpact';
import DialogFocusTrap from './DialogFocusTrap';
import RequestImpactStep, { IMPACT_HEADING_ID } from './RequestImpactStep';

/**
 * #628: Prüfschritt für Antragsformulare ohne eigenen Dialog (Abwesenheiten,
 * Monatsjournal). Schließen und Escape führen zurück ins Formular; die Eingaben
 * bleiben stehen.
 */
export default function RequestImpactDialog({ impact, recap }: { impact: RequestImpactController; recap: string }) {
  const { active, back } = impact;
  useEffect(() => {
    if (!active) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') back();
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [active, back]);

  if (!active) return null;
  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
      <DialogFocusTrap
        focusTrapOptions={{ allowOutsideClick: true, escapeDeactivates: false, initialFocus: `#${IMPACT_HEADING_ID}` }}
      >
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="request-impact-title"
          className="bg-white rounded-xl shadow-2xl max-w-lg w-full max-h-[90vh] overflow-y-auto"
        >
          <div className="px-6 py-4 flex items-center justify-between bg-amber-500 text-gray-900 rounded-t-xl">
            <h2 id="request-impact-title" className="text-lg font-bold">Prüfen und absenden</h2>
            <button type="button" onClick={back} aria-label="Schließen" className="hover:bg-black/10 rounded-lg p-1 transition">
              <X size={20} aria-hidden="true" />
            </button>
          </div>
          <div className="p-6">
            <RequestImpactStep impact={impact} recap={recap} />
          </div>
        </div>
      </DialogFocusTrap>
    </div>
  );
}
