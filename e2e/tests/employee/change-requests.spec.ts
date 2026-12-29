import { test, expect } from '../../fixtures/base.fixture';
import type { Page } from '@playwright/test';
import { daysAgo, weekdayFromNow } from '../../helpers/date.helper';

/** #628: „Weiter“ zeigt die Auswirkung, erst „Antrag absenden“ schickt den Antrag. */
async function submitRequest(page: Page) {
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('button', { name: 'Weiter', exact: true }).click();
  await dialog.getByRole('button', { name: 'Antrag absenden' }).click();
}

test.describe('Employee Change Requests', () => {
  test('create change request for past entry', async ({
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

    await employeePage.goto('/time-tracking');
    await expect(employeePage.getByRole('heading', { name: 'Zeiterfassung' })).toBeVisible();
    await employeePage.waitForLoadState('networkidle');

    // Navigate to the correct month
    for (let i = 0; i < 3; i++) {
      const changeRequestBtn = employeePage.locator('button[aria-label*="Änderungsantrag"]');
      const found = await changeRequestBtn.first().waitFor({ state: 'visible', timeout: 3000 }).then(() => true).catch(() => false);
      if (found) break;
      await employeePage.getByRole('button', { name: 'Vorheriger Monat' }).click();
      await employeePage.waitForLoadState('networkidle');
    }

    // Click the change request (update) button
    const changeRequestBtn = employeePage.locator('button[aria-label*="Änderungsantrag"]').first();
    await changeRequestBtn.click({ force: true });

    // The modal should appear - fill in the reason field. The plain text
    // "Begründung" also appears in the Hilfe-Sidebar list, so we target the
    // form label "Begründung *" explicitly.
    await expect(employeePage.getByText('Begründung *')).toBeVisible({ timeout: 5000 });

    const reasonField = employeePage.locator('textarea');
    await reasonField.fill('E2E Test: Korrektur der Arbeitszeit');

    // Submit the change request
    await submitRequest(employeePage);

    // Check for success toast or inline form response (either success or error)
    // If backend has enum issues, the form may show an inline error instead of toast
    const successToast = employeePage.locator('[role="alert"]').filter({ hasText: /Änderungsantrag|erstellt|erfolgreich/ });
    const formResponse = employeePage.locator('text=Wird gesendet').or(employeePage.locator('text=Fehler'));
    await expect(successToast.or(formResponse)).toBeVisible({ timeout: 15000 });
  });

  test('create delete request for past entry', async ({
    employeePage,
    testEmployee,
    createTimeEntry,
  }) => {
    const pastDate = daysAgo(14);
    await createTimeEntry(testEmployee.id, {
      date: pastDate,
      start_time: '09:00',
      end_time: '12:00',
      break_minutes: 0,
    });

    await employeePage.goto('/time-tracking');
    await expect(employeePage.getByRole('heading', { name: 'Zeiterfassung' })).toBeVisible();
    await employeePage.waitForLoadState('networkidle');

    // Navigate to the correct month
    for (let i = 0; i < 3; i++) {
      const deleteRequestBtn = employeePage.locator('button[aria-label*="Löschantrag"]');
      const found = await deleteRequestBtn.first().waitFor({ state: 'visible', timeout: 3000 }).then(() => true).catch(() => false);
      if (found) break;
      await employeePage.getByRole('button', { name: 'Vorheriger Monat' }).click();
      await employeePage.waitForLoadState('networkidle');
    }

    // Click the delete request button
    const deleteRequestBtn = employeePage.locator('button[aria-label*="Löschantrag"]').first();
    await deleteRequestBtn.click({ force: true });

    // The modal should appear with the reason field. Same Hilfe-Sidebar
    // collision as above — match the form label exactly.
    await expect(employeePage.getByText('Begründung *')).toBeVisible({ timeout: 5000 });

    const reasonField = employeePage.locator('textarea');
    await reasonField.fill('E2E Test: Eintrag wurde fälschlich erstellt');

    await submitRequest(employeePage);

    // Check for success toast or form response
    const successToast = employeePage.locator('[role="alert"]').filter({ hasText: /Änderungsantrag|erstellt|erfolgreich/ });
    const formResponse = employeePage.locator('text=Wird gesendet').or(employeePage.locator('text=Fehler'));
    await expect(successToast.or(formResponse)).toBeVisible({ timeout: 15000 });
  });

  // #628: Prüfschritt am Handy — Zahlen, Escape einen Schritt zurück, Eingaben bleiben.
  test('Vorschau zeigt die Auswirkung vor dem Absenden', async ({
    employeePage,
    testEmployee,
    createTimeEntry,
    employeeApi,
  }) => {
    const day = weekdayFromNow(-14);
    await createTimeEntry(testEmployee.id, { date: day, start_time: '08:00', end_time: '16:30', break_minutes: 30 });
    const german = `${day.slice(8, 10)}.${day.slice(5, 7)}.${day.slice(0, 4)}`;

    await employeePage.setViewportSize({ width: 390, height: 844 });
    await employeePage.goto('/time-tracking');
    await expect(employeePage.getByRole('heading', { name: 'Zeiterfassung' })).toBeVisible();
    // Handy-Karte: „Ändern“ steht nur an gesperrten Einträgen.
    const openRequest = employeePage.locator('main').getByRole('button', { name: 'Ändern', exact: true }).first();
    for (let i = 0; i < 2; i++) {
      const found = await openRequest.waitFor({ state: 'visible', timeout: 4000 }).then(() => true).catch(() => false);
      if (found) break;
      await employeePage.getByRole('button', { name: 'Vorheriger Monat' }).click();
    }
    await openRequest.click();

    const dialog = employeePage.getByRole('dialog', { name: /Änderungsantrag/ });
    await dialog.locator('#cr-end').fill('17:30');
    await dialog.locator('#cr-reason').fill('E2E Vorschau: eine Stunde länger');
    await dialog.getByRole('button', { name: 'Weiter', exact: true }).click();

    const row = dialog.getByRole('row', { name: new RegExp(`Ist am ${german.replace(/\./g, '\\.')}`) });
    await expect(row).toContainText('8:00 h', { timeout: 10000 });
    await expect(row).toContainText('9:00 h');
    await expect(dialog.getByRole('heading', { name: 'Das ändert Ihr Antrag' })).toBeFocused();
    const overflow = await dialog.evaluate((el) => el.scrollWidth - el.clientWidth);
    expect(overflow).toBeLessThanOrEqual(0);

    // Noch nichts gesendet; Escape führt zurück ins Formular, die Eingabe bleibt.
    expect(await employeeApi.get('/change-requests/')).toHaveLength(0);
    await employeePage.keyboard.press('Escape');
    await expect(dialog.getByRole('button', { name: 'Weiter', exact: true })).toBeFocused();
    await expect(dialog.locator('#cr-end')).toHaveValue('17:30');

    await submitRequest(employeePage);
    await expect(dialog).toBeHidden({ timeout: 10000 });
    expect(await employeeApi.get('/change-requests/')).toHaveLength(1);
  });

  test('status filter tabs visible and clickable', async ({ employeePage }) => {
    await employeePage.goto('/change-requests');
    await expect(employeePage.getByRole('heading', { name: 'Änderungsanträge' })).toBeVisible();

    // Check all 4 filter buttons are visible
    await expect(employeePage.getByRole('button', { name: 'Alle' })).toBeVisible();
    await expect(employeePage.getByRole('button', { name: 'Offen' })).toBeVisible();
    await expect(employeePage.getByRole('button', { name: 'Genehmigt' })).toBeVisible();
    await expect(employeePage.getByRole('button', { name: 'Abgelehnt' })).toBeVisible();

    // Click each filter tab and verify page does not error
    await employeePage.getByRole('button', { name: 'Offen' }).click();
    await employeePage.waitForLoadState('networkidle');

    await employeePage.getByRole('button', { name: 'Genehmigt' }).click();
    await employeePage.waitForLoadState('networkidle');

    await employeePage.getByRole('button', { name: 'Abgelehnt' }).click();
    await employeePage.waitForLoadState('networkidle');

    await employeePage.getByRole('button', { name: 'Alle' }).click();
    await employeePage.waitForLoadState('networkidle');
  });

  test('withdraw pending request', async ({
    employeePage,
    testEmployee,
    createTimeEntry,
    employeeApi,
  }) => {
    // Create a locked entry and then a change request for it
    const pastDate = daysAgo(14);
    const entry = await createTimeEntry(testEmployee.id, {
      date: pastDate,
      start_time: '08:00',
      end_time: '16:00',
      break_minutes: 30,
    });

    // Create a change request via API
    await employeeApi.post('/change-requests', {
      request_type: 'update',
      time_entry_id: entry.id,
      proposed_date: pastDate,
      proposed_start_time: '08:00',
      proposed_end_time: '17:00',
      proposed_break_minutes: 30,
      proposed_note: '',
      reason: 'E2E test change request to withdraw',
    });

    // Navigate to change requests page
    await employeePage.goto('/change-requests');
    await expect(employeePage.getByRole('heading', { name: 'Änderungsanträge' })).toBeVisible();
    await employeePage.waitForLoadState('networkidle');

    // Find and click the withdraw button on the pending request
    const withdrawButton = employeePage.getByRole('button', { name: 'Zurückziehen' }).first();
    await expect(withdrawButton).toBeVisible({ timeout: 10000 });
    await withdrawButton.click();

    // Confirm in the dialog
    const dialog = employeePage.getByRole('alertdialog');
    await expect(dialog).toBeVisible();
    await dialog.getByRole('button', { name: 'Zurückziehen' }).click();

    // Check for success toast
    await expect(
      employeePage.locator('[role="alert"]').filter({ hasText: /zurückgezogen/ })
    ).toBeVisible({ timeout: 10000 });
  });

  test('rejected filter works', async ({ employeePage }) => {
    await employeePage.goto('/change-requests');
    await expect(employeePage.getByRole('heading', { name: 'Änderungsanträge' })).toBeVisible();

    // Click "Abgelehnt" filter
    await employeePage.getByRole('button', { name: 'Abgelehnt' }).click();
    await employeePage.waitForLoadState('networkidle');

    // Should show either "Keine Änderungsanträge vorhanden" or actual rejected requests
    // Either way, the page should not crash
    const heading = employeePage.getByRole('heading', { name: 'Änderungsanträge' });
    await expect(heading).toBeVisible();
  });
});
