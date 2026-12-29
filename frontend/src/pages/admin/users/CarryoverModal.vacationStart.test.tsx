import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import CarryoverModal from './CarryoverModal';

const getMock = vi.fn();
const putMock = vi.fn();
vi.mock('../../../api/client', () => ({
  default: { get: (...a: unknown[]) => getMock(...a), put: (...a: unknown[]) => putMock(...a), delete: vi.fn() },
}));
vi.mock('../../../contexts/ToastContext', () => ({
  useToast: () => ({ success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() }),
}));

const YEAR = new Date().getFullYear();

describe('CarryoverModal: Urlaub vor dem Start', () => {
  it('folgt dem gewählten Jahr und speichert, ohne eine Übertragszeile anzulegen', async () => {
    getMock.mockImplementation((url: string) => {
      const m = /vacation-start\/(\d+)$/.exec(url);
      return Promise.resolve({
        data: m ? { rows: [{ user_id: 'u1', taken_before_days: Number(m[1]) === YEAR ? 12 : 4 }] } : [],
      });
    });
    putMock.mockResolvedValue({ data: { rows: [{ user_id: 'u1', taken_before_days: 5 }] } });
    const onSaved = vi.fn();
    render(<CarryoverModal userId="u1" userName="Petra Schulz" onClose={() => {}} onSaved={onSaved} />);
    expect(await screen.findByLabelText(`Vor dem Start ${YEAR} genommen (Tage)`)).toHaveValue('12');
    fireEvent.change(screen.getByLabelText('Jahr'), { target: { value: String(YEAR - 1) } });
    const input = await screen.findByLabelText(`Vor dem Start ${YEAR - 1} genommen (Tage)`);
    expect(input).toHaveValue('4');
    fireEvent.change(input, { target: { value: '5' } });
    fireEvent.click(screen.getByRole('button', { name: 'Angabe speichern' }));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    expect(putMock.mock.calls.map(([u]) => u)).toEqual([`/admin/vacation-start/${YEAR - 1}`]);
  });
});
