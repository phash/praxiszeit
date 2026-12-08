import { useState } from 'react';
import apiClient from '../api/client';
import { useToast } from '../contexts/ToastContext';
import { getBlobErrorMessage } from '../utils/errorMessage';
import { downloadBlob } from '../utils/downloadBlob';

type ExportFormat = 'pdf' | 'xlsx' | 'ods';

const FORMATS: { format: ExportFormat; label: string }[] = [
  { format: 'pdf', label: 'PDF' },
  { format: 'xlsx', label: 'Excel' },
  { format: 'ods', label: 'ODS' },
];

const ERROR_FALLBACK = 'Die Monatsübersicht konnte nicht heruntergeladen werden';

function filenameFromHeader(header: unknown, fallback: string): string {
  if (typeof header !== 'string') return fallback;
  const star = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (star) {
    try {
      return decodeURIComponent(star[1].trim());
    } catch {
      /* weiter mit filename= */
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(header);
  return plain ? plain[1].trim() : fallback;
}

/** #596: eigene Monatsübersicht als PDF/Excel/ODS herunterladen. */
export default function MyMonthExportButtons({ month }: { month: string }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  const download = async (format: ExportFormat) => {
    setBusy(true);
    try {
      const response = await apiClient.get('/journal/me/export', {
        params: { month, format },
        responseType: 'blob',
      });
      const name = filenameFromHeader(
        response.headers?.['content-disposition'],
        `PraxisZeit_Monat_${month}.${format}`,
      );
      downloadBlob(response.data, name);
    } catch (err) {
      toast.error(await getBlobErrorMessage(err, ERROR_FALLBACK));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-xs text-gray-600">Herunterladen:</span>
      {FORMATS.map(({ format, label }) => (
        <button
          key={format}
          type="button"
          disabled={busy}
          onClick={() => void download(format)}
          aria-label={`Monatsübersicht als ${label} herunterladen`}
          className="text-xs px-2 py-1 rounded-sm border border-gray-300 text-gray-700 hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {label}
        </button>
      ))}
    </div>
  );
}
