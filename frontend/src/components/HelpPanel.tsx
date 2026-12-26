import { useEffect, useRef, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { X, HelpCircle, ExternalLink, Bug, BookOpen } from 'lucide-react';
import { getHelpForPath } from '../constants/helpContent';
import FeedbackDialog from './FeedbackDialog';

interface HelpPanelProps {
  isOpen: boolean;
  onClose: () => void;
  /** Fokusziel beim Schließen statt des Auslösers (R4-C-01: Auslöser im geschlossenen Handy-Menü ist unsichtbar). */
  returnFocus?: () => HTMLElement | null;
}

export default function HelpPanel({ isOpen, onClose, returnFocus }: HelpPanelProps) {
  const location = useLocation();
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const [showFeedback, setShowFeedback] = useState(false);

  const entry = getHelpForPath(location.pathname);

  // Focus close button when panel opens; auth-10: Fokus beim Schließen an den Auslöser zurückgeben
  useEffect(() => {
    if (!isOpen) return;
    const trigger = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const timer = setTimeout(() => closeButtonRef.current?.focus(), 50);
    return () => {
      clearTimeout(timer);
      (returnFocus?.() ?? trigger)?.focus?.();
    };
    // returnFocus wird beim Schließen gelesen (Ref im Aufrufer), kein Neustart des Effekts nötig.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen]);

  // Escape key closes panel — auth-10: nicht, solange der Feedback-Dialog offen ist
  // (dessen Escape schließt nur ihn; sonst ginge ein halb getippter Bericht verloren).
  useEffect(() => {
    if (!isOpen || showFeedback) return;
    const handleKey = (e: KeyboardEvent) => {
      // defaultPrevented: die Fokusfalle des Dialogs hat Escape bereits für sich genommen.
      if (e.key === 'Escape' && !e.defaultPrevented) onClose();
    };
    document.addEventListener('keydown', handleKey);
    return () => document.removeEventListener('keydown', handleKey);
  }, [isOpen, showFeedback, onClose]);

  // Focus trap
  useEffect(() => {
    if (!isOpen || !panelRef.current) return;
    const focusable = panelRef.current.querySelectorAll<HTMLElement>(
      'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
    );
    const first = focusable[0];
    const last = focusable[focusable.length - 1];

    const handleTab = (e: KeyboardEvent) => {
      if (e.key !== 'Tab') return;
      if (e.shiftKey) {
        if (document.activeElement === first) {
          e.preventDefault();
          last?.focus();
        }
      } else {
        if (document.activeElement === last) {
          e.preventDefault();
          first?.focus();
        }
      }
    };

    document.addEventListener('keydown', handleTab);
    return () => document.removeEventListener('keydown', handleTab);
  }, [isOpen]);

  if (!isOpen) return null;

  return (
    <>
      {/* Overlay */}
      <div
        className="fixed inset-0 bg-black/40 z-40"
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Panel */}
      <aside
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-label={`Hilfe: ${entry.title}`}
        className="fixed right-0 top-0 h-full w-full max-w-sm bg-white shadow-xl z-50 flex flex-col"
        style={{ animation: 'slideInRight 0.2s ease-out' }}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-200 shrink-0">
          <div className="flex items-center space-x-2">
            <HelpCircle size={18} className="text-primary" />
            <h2 className="font-semibold text-gray-900">{entry.title}</h2>
          </div>
          <button
            ref={closeButtonRef}
            onClick={onClose}
            className="p-1.5 rounded-lg text-gray-500 hover:bg-gray-100 hover:text-gray-700 transition-colors"
            aria-label="Hilfe schließen"
          >
            <X size={18} />
          </button>
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto px-5 py-4">
          {entry.content}
        </div>

        {/* Footer */}
        <div className="px-5 py-4 border-t border-gray-200 shrink-0 space-y-3">
          <button
            onClick={() => setShowFeedback(true)}
            className="flex items-center space-x-2 text-sm text-gray-700 hover:text-primary font-medium transition-colors"
          >
            <Bug size={14} />
            <span>Fehler melden / Feedback</span>
          </button>
          {entry.handbook && (
            <Link
              to={`/help/${entry.handbook.book}#${entry.handbook.anchor}`}
              onClick={onClose}
              className="flex items-center space-x-2 text-sm text-primary hover:text-primary-dark font-medium transition-colors"
            >
              <BookOpen size={14} />
              <span>Im Handbuch ansehen →</span>
            </Link>
          )}
          <Link
            to="/help"
            onClick={onClose}
            className="flex items-center space-x-2 text-sm text-primary hover:text-primary-dark font-medium transition-colors"
          >
            <ExternalLink size={14} />
            <span>Vollständige Hilfe &amp; Handbuch</span>
          </Link>
        </div>
      </aside>

      {showFeedback && <FeedbackDialog onClose={() => setShowFeedback(false)} />}

      <style>{`
        @keyframes slideInRight {
          from { transform: translateX(100%); }
          to { transform: translateX(0); }
        }
      `}</style>
    </>
  );
}
