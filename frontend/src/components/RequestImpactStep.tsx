import { useEffect, useRef } from 'react';
import type { RequestImpactController } from '../hooks/useRequestImpact';
import RequestImpactSummary from './RequestImpactSummary';

/** Anfangsfokus des Prüfschritts (`RequestImpactDialog`: `initialFocus`). */
export const IMPACT_HEADING_ID = 'request-impact-heading';

interface Props {
  impact: RequestImpactController;
  /** Woran man den Antrag wiedererkennt, z. B. „Urlaub, 28.12.2026 bis 29.12.2026“. */
  recap: string;
}

const secondaryButton =
  'px-4 py-2 bg-gray-200 hover:bg-gray-300 text-gray-700 rounded-lg transition disabled:opacity-50';
const submitButton =
  'px-4 py-2 bg-amber-500 hover:bg-amber-400 text-gray-900 rounded-lg transition disabled:opacity-50';

/**
 * #628: zweiter Schritt „Prüfen und absenden“ — derselbe Inhalt in allen
 * Antragsdialogen und im `RequestImpactDialog`. Das Formular ist solange
 * ausgeblendet, damit Vorschau und gesendete Daten zusammengehören.
 */
export default function RequestImpactStep({ impact, recap }: Props) {
  const { phase, error } = impact;
  const headingRef = useRef<HTMLHeadingElement>(null);
  // Der Knopf „Weiter“ ist weg: Fokus auf die Überschrift, nicht auf „Antrag
  // absenden“ (ein gehaltenes Enter schickte den Antrag sonst ungelesen ab).
  useEffect(() => { headingRef.current?.focus(); }, [error]);

  const busy = phase === 'sending';
  const unavailable = phase === 'unavailable' || (busy && !impact.impact);

  return (
    <div className="space-y-4">
      <div>
        <h3 id={IMPACT_HEADING_ID} ref={headingRef} tabIndex={-1} className="font-semibold text-gray-900 focus:outline-hidden">
          Das ändert Ihr Antrag
        </h3>
        <p className="text-sm text-gray-600 break-words">{recap}</p>
      </div>

      {error && (
        <div role="alert" className="p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-800">{error}</div>
      )}

      <div role="status">
        {phase === 'checking' && <p className="text-sm text-gray-600">Auswirkung wird berechnet …</p>}
        {unavailable && (
          <p className="p-3 bg-amber-50 border border-amber-200 rounded-lg text-sm text-amber-900">
            Die Auswirkung lässt sich gerade nicht berechnen. Sie können es erneut versuchen oder den
            Antrag ohne Vorschau absenden. Die Verwaltung prüft ihn auf jeden Fall.
          </p>
        )}
        {impact.impact && <RequestImpactSummary impact={impact.impact} />}
      </div>

      {impact.impact && (
        <p className="text-xs text-gray-600">Stand jetzt, die Verwaltung prüft erneut.</p>
      )}

      <div className="flex flex-wrap justify-end gap-2 pt-4 border-t border-gray-200">
        <button type="button" onClick={impact.back} disabled={busy} className={secondaryButton}>
          Zurück
        </button>
        {unavailable && (
          <button type="button" onClick={impact.retry} disabled={busy} className={secondaryButton}>
            Erneut prüfen
          </button>
        )}
        <button
          type="button"
          // Der zweite Klick eines Doppelklicks auf „Weiter“ landet hier (detail > 1).
          onClick={(e) => { if (e.detail <= 1) void impact.submit(); }}
          disabled={busy || phase === 'checking'}
          className={submitButton}
        >
          {busy ? 'Wird gesendet …' : unavailable ? 'Trotzdem absenden' : 'Antrag absenden'}
        </button>
      </div>
    </div>
  );
}
