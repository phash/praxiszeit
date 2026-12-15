import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import YearTimeline from './YearTimeline';
import { weekMonday } from '../../utils/shiftRotation';

describe('YearTimeline — im Wechsel (#607)', () => {
  const year = new Date().getFullYear();
  const plan = (over: Record<string, unknown>) => ({
    id: 'p1', name: 'Do-Nachmittag A', description: null, is_active: true, active_from_date: null,
    active_until_date: null, active_today: true, visible_to_employees: false, slot_count: 1, is_valid: true,
    rotation_weeks: 2, rotation_position: 0, rotation_anchor_date: weekMonday(`${year}-01-01`), ...over,
  });

  it('zeigt nur jede zweite Woche statt eines durchgehenden Balkens', () => {
    render(<YearTimeline plans={[plan({}) as never]} />);
    fireEvent.click(screen.getByRole('button', { name: /Jahresübersicht/ }));
    const segs = screen.getAllByTestId('rotation-segment');
    expect(segs.length).toBeGreaterThanOrEqual(26);
    expect(segs.length).toBeLessThanOrEqual(27);
    expect(screen.getByText(/dauerhaft aktiv, im Wechsel: Woche 1 von 2/)).toBeInTheDocument();
  });

  it('Datumsfenster begrenzt die Wochen', () => {
    render(
      <YearTimeline
        plans={[plan({ is_active: false, active_from_date: `${year}-03-02`, active_until_date: `${year}-03-31` }) as never]}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: /Jahresübersicht/ }));
    const segs = screen.getAllByTestId('rotation-segment');
    expect(segs.length).toBeGreaterThanOrEqual(2);
    expect(segs.length).toBeLessThanOrEqual(3);
  });
});
