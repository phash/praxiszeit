import { expect } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import type { ChangeRequestPreview, VacationRequestPreview } from '../api/requestPreview';

/** #628: Beispiele der beiden Vorschau-Antworten (Petra Schulz, 3 Resttage 2026). */
export const vacationPreview = (over: Partial<VacationRequestPreview> = {}): VacationRequestPreview => ({
  days: 2,
  counted_dates: ['2026-12-28', '2026-12-29'],
  approval_blocker: null,
  warnings: [],
  years: [{
    year: 2026, remaining: 3, available: 3, provisional_carryover: 0, reserved_for_next_year: 0,
    pending_other: 0, cost: 2, from_previous_year: 0, plannable_after: 1,
  }],
  closure_conversion: [],
  overtime: null,
  ...over,
});

export const changePreview = (over: Partial<ChangeRequestPreview> = {}): ChangeRequestPreview => ({
  days: [{ date: '2026-06-03', actual_before: 8, actual_after: 9, absence_before: null, absence_after: null }],
  overtime: { before: 12, after: 13 },
  vacation: [],
  removed_time_entries: [],
  approval_blocker: null,
  warnings: [],
  ...over,
});

/** `post` für den API-Mock: Vorschau-Aufrufe bekommen das Beispiel, alles andere geht an `post`. */
export function postWithPreview(post: (...args: unknown[]) => unknown) {
  return (...args: unknown[]) => {
    if (args[0] === '/vacation-requests/preview') return Promise.resolve({ data: vacationPreview() });
    if (args[0] === '/change-requests/preview') return Promise.resolve({ data: changePreview() });
    return post(...args);
  };
}

/** Im Prüfschritt auf „Antrag absenden“ klicken, sobald die Vorschau da ist. */
export async function confirmRequest() {
  const button = await screen.findByRole('button', { name: 'Antrag absenden' });
  await waitFor(() => expect(button).toBeEnabled());
  fireEvent.click(button);
}
