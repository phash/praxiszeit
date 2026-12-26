import { AlertTriangle } from 'lucide-react';
import DialogFocusTrap from './DialogFocusTrap';

interface ConfirmDialogProps {
  isOpen: boolean;
  title: string;
  message: string;
  confirmLabel?: string;
  cancelLabel?: string;
  variant?: 'danger' | 'warning' | 'info';
  onConfirm: () => void;
  onCancel: () => void;
}

export default function ConfirmDialog({
  isOpen,
  title,
  message,
  confirmLabel = 'Bestätigen',
  cancelLabel = 'Abbrechen',
  variant = 'danger',
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  if (!isOpen) return null;

  const variantStyles = {
    danger: {
      icon: 'bg-red-100 text-red-600',
      button: 'bg-red-600 hover:bg-red-700 focus:ring-red-500',
    },
    warning: {
      icon: 'bg-yellow-100 text-yellow-700',
      button: 'bg-amber-700 hover:bg-amber-800 focus:ring-amber-500',
    },
    info: {
      icon: 'bg-blue-100 text-blue-600',
      button: 'bg-blue-600 hover:bg-blue-700 focus:ring-blue-500',
    },
  };

  const styles = variantStyles[variant];

  return (
    <div className="fixed inset-0 z-10000 flex items-center justify-center">
      {/* Backdrop. Audit R2-C-09: der zweite Klick eines Doppelklicks auf den
          auslösenden Knopf landet hier (detail > 1) und brach den eben
          geöffneten Dialog still ab — nur einzelne Klicks schließen. */}
      <div
        className="absolute inset-0 bg-black/50 transition-opacity"
        onClick={(e) => { if (e.detail <= 1) onCancel(); }}
        aria-hidden="true"
      />

      {/* Dialog */}
      <DialogFocusTrap
        focusTrapOptions={{
          escapeDeactivates: true,
          onDeactivate: onCancel,
          allowOutsideClick: true,
        }}
      >
        <div
          role="alertdialog"
          aria-modal="true"
          aria-labelledby="confirm-dialog-title"
          aria-describedby="confirm-dialog-desc"
          className="relative bg-white rounded-xl shadow-2xl max-w-md w-full mx-4 p-6"
        >
          <div className="flex items-start space-x-4">
            <div
              className={`shrink-0 w-10 h-10 rounded-full flex items-center justify-center ${styles.icon}`}
              aria-hidden="true"
            >
              <AlertTriangle size={20} />
            </div>
            <div className="flex-1">
              <h3 id="confirm-dialog-title" className="text-lg font-semibold text-gray-900">
                {title}
              </h3>
              {/* U5 (Audit 2026-07-31): several callers build multi-line
                  messages with \n / \n\n + bullet points (Users.tsx anonymize/
                  purge, AdminDashboard.tsx year-closing, ErrorMonitoring.tsx).
                  Without whitespace-pre-line the browser collapses all of that
                  into one run-on sentence — "kann nicht rückgängig gemacht
                  werden" ends up glued to the preceding bullet list. */}
              <p id="confirm-dialog-desc" className="mt-2 text-sm text-gray-600 whitespace-pre-line">
                {message}
              </p>
            </div>
          </div>

          <div className="mt-6 flex justify-end space-x-3">
            <button
              onClick={onCancel}
              autoFocus
              className="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 focus:outline-hidden focus:ring-2 focus:ring-gray-300 transition"
            >
              {cancelLabel}
            </button>
            <button
              onClick={onConfirm}
              className={`px-4 py-2 text-sm font-medium text-white rounded-lg focus:outline-hidden focus:ring-2 focus:ring-offset-2 transition ${styles.button}`}
            >
              {confirmLabel}
            </button>
          </div>
        </div>
      </DialogFocusTrap>
    </div>
  );
}
