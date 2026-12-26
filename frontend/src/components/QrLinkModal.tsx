import { QRCodeSVG } from 'qrcode.react';
import { X } from 'lucide-react';
import DialogFocusTrap from './DialogFocusTrap';

interface QrLinkModalProps {
  open: boolean;
  onClose: () => void;
  /** URL to encode. Defaults to the current origin (the app's own address). */
  url?: string;
}

/**
 * Zeigt einen QR-Code der App-Adresse, damit Mitarbeiter die Seite auf dem
 * Smartphone öffnen können, ohne die URL eintippen zu müssen (einfach mit der
 * Handy-Kamera scannen).
 */
export default function QrLinkModal({ open, onClose, url }: QrLinkModalProps) {
  const target = url ?? window.location.origin;

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Auf dem Smartphone öffnen"
    >
      {/* ui-21: Fokusfalle mit Escape (nur der oberste Dialog reagiert) statt window-Listener */}
      <DialogFocusTrap focusTrapOptions={{ allowOutsideClick: true, escapeDeactivates: true, onDeactivate: onClose }}>
      <div
        className="bg-white rounded-2xl shadow-2xl w-full max-w-xs p-6 text-center"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex justify-end -mt-2 -mr-2">
          <button
            onClick={onClose}
            aria-label="Schließen"
            className="p-1 text-gray-400 hover:text-gray-700 rounded-lg"
          >
            <X size={20} />
          </button>
        </div>
        <h2 className="text-lg font-bold text-gray-900 mb-1">Auf dem Smartphone öffnen</h2>
        <p className="text-sm text-gray-600 mb-4">
          Mit der Kamera des Smartphones scannen — die Adresse muss nicht eingetippt werden.
        </p>
        <div className="flex justify-center mb-4">
          <div className="p-3 bg-white border border-gray-200 rounded-xl">
            <QRCodeSVG value={target} size={200} title="QR-Code zum Öffnen auf dem Smartphone" />
          </div>
        </div>
        <a
          href={target}
          target="_blank"
          rel="noopener noreferrer"
          className="block text-xs text-primary break-all hover:underline"
        >
          {target}
        </a>
      </div>
      </DialogFocusTrap>
    </div>
  );
}
