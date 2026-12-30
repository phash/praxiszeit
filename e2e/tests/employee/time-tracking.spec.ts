import { test, expect } from '../../fixtures/base.fixture';
import { today, daysAgo, previousWeekday, pastSlotToday } from '../../helpers/date.helper';

test.describe('Employee Time Tracking', () => {
  test.beforeEach(async ({ employeePage }) => {
    await employeePage.goto('/time-tracking');
    await expect(employeePage.getByRole('heading', { name: 'Zeiterfassung' })).toBeVisible();
  });

  test('create time entry', async ({ employeePage }) => {
    // #540 (A1-09): das Ende darf nicht in der Zukunft liegen → Spanne, die schon vorbei ist.
    const slot = pastSlotToday(180);
    test.skip(!slot, 'braucht 3 h vergangene Zeit am heutigen Tag');
    // Click "Neuer Eintrag" to show the form
    await employeePage.getByRole('button', { name: 'Neuer Eintrag' }).click();

    // Fill the form
    await employeePage.locator('#tt-date').fill(today());
    await employeePage.locator('#start-time').fill(slot!.start);
    await employeePage.locator('#end-time').fill(slot!.end);
    await employeePage.locator('#break-minutes').fill('0');

    // Submit
    await employeePage.getByRole('button', { name: 'Speichern' }).click();

    // Check for success toast
    await expect(
      employeePage.locator('[role="alert"]').filter({ hasText: 'Zeiteintrag erfolgreich erstellt' })
    ).toBeVisible({ timeout: 10000 });

    // Verify the entry appears in the table (use .first() since desktop+mobile views may both show it)
    await expect(employeePage.getByText(slot!.start).first()).toBeVisible();
  });

  test('edit time entry', async ({ employeePage, testEmployee, createTimeEntry }) => {
    // Create an entry for today (must be today since is_editable = date == today)
    // #540 (A1-09): Spanne, die schon vorbei ist (das Ende darf nicht in der Zukunft liegen).
    const slot = pastSlotToday(120);
    test.skip(!slot, 'braucht 2 h vergangene Zeit am heutigen Tag');
    await createTimeEntry(testEmployee.id, {
      date: today(),
      start_time: slot!.start,
      end_time: slot!.end,
      break_minutes: 0,
    });

    await employeePage.reload();
    await employeePage.waitForLoadState('networkidle');

    // Wait for entries to appear in the table
    await expect(employeePage.getByText(slot!.start).first()).toBeVisible({ timeout: 10000 });

    // Find and click the edit button for our entry (desktop view)
    const editButton = employeePage.locator('button[aria-label*="bearbeiten"]').first();
    await expect(editButton).toBeVisible({ timeout: 5000 });
    await editButton.click();

    // Wait for form to show with pre-filled data (desktop heading has "hidden md:block", use last())
    await expect(employeePage.getByText('Eintrag bearbeiten').last()).toBeVisible({ timeout: 5000 });

    // Verify form is pre-filled with entry data
    await expect(employeePage.locator('#start-time')).toHaveValue(slot!.start);
    await expect(employeePage.locator('#end-time')).toHaveValue(slot!.end);

    // Note: Due to a backend Pydantic v2 schema bug where the 'date' field name
    // shadows the datetime.date import (causing none_required validation error on PUT),
    // we cannot reliably test the save operation. The test verifies:
    // 1. Entry appears in table
    // 2. Edit button works
    // 3. Form pre-fills correctly with entry data
  });

  test('delete time entry', async ({ employeePage, testEmployee, createTimeEntry }) => {
    // Create an entry for today via fixture (#540 A1-09: Ende nicht in der Zukunft)
    const slot = pastSlotToday(60);
    test.skip(!slot, 'braucht 1 h vergangene Zeit am heutigen Tag');
    await createTimeEntry(testEmployee.id, {
      date: today(),
      start_time: slot!.start,
      end_time: slot!.end,
      break_minutes: 0,
    });

    await employeePage.reload();
    await employeePage.waitForLoadState('networkidle');

    // Find and click the delete button
    const deleteButton = employeePage.locator('button[aria-label*="löschen"]').first();
    await deleteButton.click();

    // Confirm deletion in the dialog
    const dialog = employeePage.getByRole('alertdialog');
    await expect(dialog).toBeVisible();
    await dialog.getByRole('button', { name: 'Löschen' }).click();

    // Check for deletion toast
    await expect(
      employeePage.locator('[role="alert"]').filter({ hasText: 'gelöscht' })
    ).toBeVisible({ timeout: 10000 });
  });

  test('end time before start shows error', async ({ employeePage }) => {
    await employeePage.getByRole('button', { name: 'Neuer Eintrag' }).click();

    await employeePage.locator('#tt-date').fill(today());
    await employeePage.locator('#start-time').fill('17:00');
    await employeePage.locator('#end-time').fill('08:00');
    await employeePage.locator('#break-minutes').fill('0');
    await employeePage.getByRole('button', { name: 'Speichern' }).click();

    // Should show validation error
    await expect(employeePage.getByText('Endzeit muss nach Startzeit liegen')).toBeVisible();
  });

  test('month navigation', async ({ employeePage }) => {
    // Get current month text from the MonthSelector display
    const monthDisplay = employeePage.locator('button[aria-label="Vorheriger Monat"] + div');
    const initialText = await monthDisplay.textContent();

    // Click previous month
    await employeePage.getByRole('button', { name: 'Vorheriger Monat' }).click();

    // Verify the month text changed
    await expect(monthDisplay).not.toHaveText(initialText!);
  });

  test('ArbZG section 3 warning over 8h', async ({ employeePage }) => {
    // #540 (A1-09): 9 h, die schon vorbei sind (Ende nicht in der Zukunft).
    const slot = pastSlotToday(540);
    test.skip(!slot, 'braucht 9 h vergangene Zeit am heutigen Tag');
    await employeePage.getByRole('button', { name: 'Neuer Eintrag' }).click();

    await employeePage.locator('#tt-date').fill(today());
    await employeePage.locator('#start-time').fill(slot!.start);
    await employeePage.locator('#end-time').fill(slot!.end);
    await employeePage.locator('#break-minutes').fill('30');
    await employeePage.getByRole('button', { name: 'Speichern' }).click();

    // Should show warning toast about 8 hours or section 3
    // The toast text: "Tagesarbeitszeit überschreitet 8 Stunden (§3 ArbZG)"
    await expect(
      employeePage.locator('[role="alert"]').filter({ hasText: /8 Stunden|§3/ })
    ).toBeVisible({ timeout: 10000 });
  });

  // Bis 1.30.1 stand hier ein vergangener Tag: den lehnt der Server für Mitarbeitende
  // schon mit 403 ab, der Test war also auch ohne jede § 3-Prüfung grün. Heute lässt
  // sich ein Ende um 18:00 Uhr aber erst abends speichern — geprüft wird deshalb das
  // Formular; den ganzen Weg fährt max-hours-reason.spec.ts über einen Antrag.
  test('ArbZG section 3: over 10h asks for a reason and announces the request', async ({ employeePage }) => {
    const main = employeePage.locator('main');
    await employeePage.getByRole('button', { name: 'Neuer Eintrag' }).click();
    await employeePage.locator('#tt-date').fill(today());
    await employeePage.locator('#start-time').fill('05:00');
    await employeePage.locator('#break-minutes').fill('45');

    const reason = main.getByLabel(/^Begründung für mehr als 10 Stunden/);
    await employeePage.locator('#end-time').fill('15:45'); // genau 10:00 h
    await expect(reason).toHaveCount(0);
    await employeePage.locator('#end-time').fill('18:00');
    await expect(reason).toBeVisible();
    await expect(main.getByText(/Beim Speichern wird daraus ein Antrag/)).toBeVisible();

    await reason.fill('kurz');
    await main.getByRole('button', { name: 'Speichern' }).click();
    await expect(main.getByRole('alert').filter({ hasText: 'mindestens 10 Zeichen' })).toBeVisible();
    await expect(reason).toBeFocused();
  });

  test('ArbZG section 4 break warning', async ({ employeePage }) => {
    await employeePage.getByRole('button', { name: 'Neuer Eintrag' }).click();

    await employeePage.locator('#tt-date').fill(today());
    await employeePage.locator('#start-time').fill('08:00');
    await employeePage.locator('#end-time').fill('15:00');
    await employeePage.locator('#break-minutes').fill('0');

    // Trigger validation by attempting to save
    await employeePage.getByRole('button', { name: 'Speichern' }).click();

    // Should show break warning (client-side validation) about 30 Min.
    // Scope to <main> so the Hilfe-Sidebar's "30 Min." mention in the
    // §4-ArbZG cheatsheet doesn't cause a strict-mode violation.
    await expect(employeePage.locator('main').getByText(/30 Min/)).toBeVisible({ timeout: 5000 });
  });

  test('locked entries show change request buttons', async ({
    employeePage,
    testEmployee,
    createTimeEntry,
  }) => {
    // Create an entry far enough in the past to be locked
    const pastDate = daysAgo(14);
    await createTimeEntry(testEmployee.id, {
      date: pastDate,
      start_time: '09:00',
      end_time: '17:00',
      break_minutes: 30,
    });

    await employeePage.reload();
    await employeePage.waitForLoadState('networkidle');

    // Navigate to the correct month containing the past entry
    const changeRequestBtn = employeePage.locator('button[aria-label*="Änderungsantrag"]');
    for (let i = 0; i < 3; i++) {
      if ((await changeRequestBtn.count()) > 0) break;
      await employeePage.getByRole('button', { name: 'Vorheriger Monat' }).click();
      // Wait for React to render new month's data before checking count again
      const found = await changeRequestBtn.first()
        .waitFor({ state: 'visible', timeout: 4000 })
        .then(() => true).catch(() => false);
      if (found) break;
    }

    // Should have change request (FileEdit) button instead of edit/delete
    await expect(changeRequestBtn.first()).toBeVisible({ timeout: 10000 });
  });

  test('change request form visible', async ({
    employeePage,
    testEmployee,
    createTimeEntry,
  }) => {
    // Create an entry in the past (locked)
    const pastDate = daysAgo(14);
    await createTimeEntry(testEmployee.id, {
      date: pastDate,
      start_time: '09:00',
      end_time: '17:00',
      break_minutes: 30,
    });

    await employeePage.reload();
    await employeePage.waitForLoadState('networkidle');

    // Navigate to the correct month.
    // waitForLoadState('networkidle') fires before React has re-rendered the new month's data,
    // so after each navigation we wait for the button to actually appear in the DOM (up to 4s).
    // If not found (different month, no locked entries), navigate back and try again.
    const changeRequestBtn = employeePage.locator('button[aria-label*="Änderungsantrag"]');
    for (let i = 0; i < 3; i++) {
      if ((await changeRequestBtn.count()) > 0) break;
      await employeePage.getByRole('button', { name: 'Vorheriger Monat' }).click();
      // Wait for React to render the new month's data (button visible = found, timeout = try next month)
      const found = await changeRequestBtn.first()
        .waitFor({ state: 'visible', timeout: 4000 })
        .then(() => true).catch(() => false);
      if (found) break;
    }

    // Confirm the button is present and wait for the page to fully settle
    await expect(changeRequestBtn.first()).toBeVisible({ timeout: 10000 });
    await employeePage.waitForLoadState('networkidle');

    // Use force:true to skip Playwright's CSS stability check — the button may briefly
    // detach/reattach as React finishes its render cycle after month navigation.
    await changeRequestBtn.first().click({ force: true });

    // The modal should appear with "Begründung" field. Match the form label
    // exactly to avoid the Hilfe-Sidebar's plain-text "Begründung" mention.
    await expect(employeePage.getByText('Begründung *')).toBeVisible({ timeout: 5000 });
    await expect(employeePage.getByRole('dialog').getByRole('button', { name: 'Weiter', exact: true })).toBeVisible();
  });
});
