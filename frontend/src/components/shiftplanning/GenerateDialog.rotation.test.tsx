import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../../api/shiftPlanning', () => ({ generatePlan: vi.fn() }));
vi.mock('../../contexts/ToastContext', () => ({
  useToast: () => ({ success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() }),
}));

import GenerateDialog from './GenerateDialog';

describe('GenerateDialog — Plan im Wechsel (#607)', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date(2026, 11, 15, 10, 0, 0)); // Di, 15.12.2026 (Woche ab 14.12.)
  });
  afterEach(() => vi.useRealTimers());

  const rotation = { rotation_weeks: 2, rotation_position: 1, rotation_anchor_date: '2026-12-14' };

  it('belegt die Zielwoche mit der nächsten eigenen Woche vor', () => {
    render(<GenerateDialog planId="p1" rotation={rotation} onGenerated={() => {}} onClose={() => {}} />);
    expect(screen.getByLabelText(/Zielwoche/)).toHaveValue('2026-12-21');
    expect(screen.queryByRole('note')).not.toBeInTheDocument();
  });

  it('weist auf eine fremde Woche hin', () => {
    render(<GenerateDialog planId="p1" rotation={rotation} onGenerated={() => {}} onClose={() => {}} />);
    fireEvent.change(screen.getByLabelText(/Zielwoche/), { target: { value: '2026-12-29' } });
    expect(screen.getByRole('note')).toHaveTextContent('nächste Woche beginnt am 04.01.2027');
  });

  it('ohne Rhythmus: aktuelle Woche, kein Hinweis', () => {
    render(<GenerateDialog planId="p1" onGenerated={() => {}} onClose={() => {}} />);
    expect(screen.getByLabelText(/Zielwoche/)).toHaveValue('2026-12-14');
    expect(screen.queryByRole('note')).not.toBeInTheDocument();
  });
});
