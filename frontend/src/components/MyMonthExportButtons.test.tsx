import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import MyMonthExportButtons from './MyMonthExportButtons';

const getMock = vi.fn();
vi.mock('../api/client', () => ({ default: { get: (...a: unknown[]) => getMock(...a) } }));
const toastError = vi.fn();
vi.mock('../contexts/ToastContext', () => ({
  useToast: () => ({ error: toastError, success: vi.fn(), info: vi.fn(), warning: vi.fn() }),
}));
const downloadBlob = vi.fn();
vi.mock('../utils/downloadBlob', () => ({ downloadBlob: (...a: unknown[]) => downloadBlob(...a) }));

const btn = (n: string) => screen.getByRole('button', { name: `Monatsübersicht als ${n} herunterladen` });

describe('MyMonthExportButtons', () => {
  beforeEach(() => {
    getMock.mockReset();
    toastError.mockReset();
    downloadBlob.mockReset();
  });

  it.each([['PDF', 'pdf'], ['Excel', 'xlsx'], ['ODS', 'ods']])('%s ruft den Export', async (label, fmt) => {
    getMock.mockResolvedValue({ data: new Blob(['x']), headers: {} });
    render(<MyMonthExportButtons month="2026-11" />);
    fireEvent.click(btn(label));
    await waitFor(() => expect(downloadBlob).toHaveBeenCalled());
    expect(getMock).toHaveBeenCalledWith('/journal/me/export', {
      params: { month: '2026-11', format: fmt },
      responseType: 'blob',
    });
    expect(downloadBlob.mock.calls[0][1]).toBe(`PraxisZeit_Monat_2026-11.${fmt}`);
  });

  it('nimmt den Dateinamen aus Content-Disposition', async () => {
    getMock.mockResolvedValue({
      data: new Blob(['x']),
      headers: { 'content-disposition': `attachment; filename="a.xlsx"; filename*=UTF-8''PraxisZeit_Monat_2026-11_Sch%C3%A4fer.xlsx` },
    });
    render(<MyMonthExportButtons month="2026-11" />);
    fireEvent.click(btn('Excel'));
    await waitFor(() => expect(downloadBlob).toHaveBeenCalled());
    expect(downloadBlob.mock.calls[0][1]).toBe('PraxisZeit_Monat_2026-11_Schäfer.xlsx');
  });

  it('sperrt alle Knöpfe während des Ladens', async () => {
    let resolve: (v: unknown) => void = () => {};
    getMock.mockReturnValue(new Promise((r) => { resolve = r; }));
    render(<MyMonthExportButtons month="2026-11" />);
    fireEvent.click(btn('PDF'));
    expect(btn('PDF')).toBeDisabled();
    expect(btn('Excel')).toBeDisabled();
    expect(btn('ODS')).toBeDisabled();
    resolve({ data: new Blob(['x']), headers: {} });
    await waitFor(() => expect(btn('PDF')).not.toBeDisabled());
  });

  it('meldet Fehler per Toast', async () => {
    getMock.mockRejectedValue({ response: { status: 500 } });
    render(<MyMonthExportButtons month="2026-11" />);
    fireEvent.click(btn('PDF'));
    await waitFor(() => expect(toastError).toHaveBeenCalled());
    expect(toastError.mock.calls[0][0]).toBe('Die Monatsübersicht konnte nicht heruntergeladen werden');
  });
});
