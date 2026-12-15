import { test, expect } from '../../fixtures/base.fixture';
import { nextWeekday, daysFromNow, weekdayFromNow } from '../../helpers/date.helper';

test.describe('Employee Absences', () => {
  test.beforeEach(async ({ employeePage }) => {
    await employeePage.goto('/absences');
    await expect(employeePage.getByRole('heading', { name: 'Abwesenheiten', exact: true })).toBeVisible();
  });

  test('create single vacation day', async ({ employeePage }) => {
    // Click "Abwesenheit eintragen"
    await employeePage.getByRole('button', { name: 'Abwesenheit eintragen' }).click();

    // Fill date with next weekday
    const dateInput = employeePage.locator('input[type="date"]').first();
    await dateInput.fill(nextWeekday());

    // Select type "vacation" (should already be selected by default, but ensure)
    const typeSelect = employeePage.locator('select').first();
    await typeSelect.selectOption('vacation');

    // Submit
    await employeePage.getByRole('button', { name: 'Speichern' }).click();

    // Check for success toast (direct entry or vacation-request depending on global setting)
    await expect(
      employeePage.locator('[role="alert"]').filter({ hasText: /eingetragen|erfolgreich|gestellt/ })
    ).toBeVisible({ timeout: 10000 });
  });

  // Raeumt die ueber die Oberflaeche angelegten Zeilen wieder ab: `(user_id,
  // date)` ist eindeutig, und ohne Aufraeumen belegt jeder Lauf die Tage fuer
  // den naechsten — der Test war dann nur noch auf einem frischen Bestand
  // gruen.
  test('create multi-day absence', async ({ employeePage, employeeApi }) => {
    await employeePage.getByRole('button', { name: 'Abwesenheit eintragen' }).click();

    // Check the "Zeitraum (mehrere Tage)" checkbox
    await employeePage.locator('#isDateRange').check();

    // Fill Von (start date) - weekdayFromNow ensures the range starts on a
    // weekday so the server's "Keine gültigen Arbeitstage" guard doesn't
    // reject it when "today + 10" lands on Sat/Sun.
    const startDate = weekdayFromNow(10);
    const endDate = weekdayFromNow(12);

    const dateInputs = employeePage.locator('input[type="date"]');
    await dateInputs.first().fill(startDate);
    // The second date input (Bis) should now be visible
    await dateInputs.nth(1).fill(endDate);

    // Select "training" type
    const typeSelect = employeePage.locator('select').first();
    await typeSelect.selectOption('training');

    // Submit
    await employeePage.getByRole('button', { name: 'Speichern' }).click();

    // Check for success toast
    await expect(
      employeePage.locator('[role="alert"]').filter({ hasText: /eingetragen|erfolgreich/ })
    ).toBeVisible({ timeout: 10000 });

    // Aufraeumen — sonst blockieren die belegten Tage den naechsten Lauf.
    const eigene = await employeeApi.get('/absences/');
    for (const a of eigene) {
      if (a.date >= startDate && a.date <= endDate) {
        await employeeApi.delete(`/absences/${a.id}`).catch(() => {});
      }
    }
  });

  test('delete absence', async ({ employeePage, createAbsence }) => {
    // Create an absence via fixture
    await createAbsence({
      date: nextWeekday(),
      type: 'other',
      hours: 8,
      note: 'E2E test absence to delete',
    });

    await employeePage.reload();
    await employeePage.waitForLoadState('networkidle');

    // Find and click the "Löschen" button
    const deleteButton = employeePage.getByRole('button', { name: 'Löschen' }).first();
    await deleteButton.click();

    // Confirm in the alertdialog
    const dialog = employeePage.getByRole('alertdialog');
    await expect(dialog).toBeVisible();
    await dialog.getByRole('button', { name: 'Löschen' }).click();

    // Check for deletion toast
    await expect(
      employeePage.locator('[role="alert"]').filter({ hasText: 'gelöscht' })
    ).toBeVisible({ timeout: 10000 });
  });

  test('calendar shows absences after creating one', async ({ employeePage, createAbsence }) => {
    // Create an absence in the current month
    const futureDate = nextWeekday();
    await createAbsence({
      date: futureDate,
      type: 'vacation',
      hours: 8,
      note: 'Calendar test absence',
    });

    await employeePage.reload();
    await employeePage.waitForLoadState('networkidle');

    // The absence should appear in "Meine Abwesenheiten" table
    // Use the table cell locator to avoid hidden mobile elements
    const absenceTable = employeePage.locator('table');
    await expect(absenceTable.getByText('Calendar test absence')).toBeVisible({ timeout: 10000 });
  });

  test('toggle month/year view', async ({ employeePage }) => {
    // Check that "Jahr" button is visible (switch to year view)
    await expect(employeePage.getByRole('button', { name: 'Jahr' })).toBeVisible();

    // Click to switch to year view
    await employeePage.getByRole('button', { name: 'Jahr' }).click();

    // Now "Monat" button should be visible (year view is active, can switch back)
    await expect(employeePage.getByRole('button', { name: 'Monat' })).toBeVisible();
  });

  test('absence type options are all present', async ({ employeePage }) => {
    // Open the form
    await employeePage.getByRole('button', { name: 'Abwesenheit eintragen' }).click();

    // Check all 5 options in the type select
    const typeSelect = employeePage.locator('select').first();
    await expect(typeSelect.locator('option[value="vacation"]')).toHaveText('Urlaub');
    await expect(typeSelect.locator('option[value="sick"]')).toHaveText('Krank');
    await expect(typeSelect.locator('option[value="training"]')).toHaveText('Fortbildung (außer Haus)');
    await expect(typeSelect.locator('option[value="overtime"]')).toHaveText('Überstundenausgleich');
    await expect(typeSelect.locator('option[value="other"]')).toHaveText('Sonstiges');
  });

  test('sick leave type available for creating during vacation', async ({ employeePage }) => {
    // This is a soft test - just verify sick leave type is available in the select
    await employeePage.getByRole('button', { name: 'Abwesenheit eintragen' }).click();

    const typeSelect = employeePage.locator('select').first();
    await typeSelect.selectOption('sick');

    // Verify it was selected
    await expect(typeSelect).toHaveValue('sick');
  });

  test('erstellt Überstundenausgleich-Abwesenheit', async ({ employeePage, adminApi, testEmployee }) => {
    // Form öffnen
    await employeePage.getByRole('button', { name: 'Abwesenheit eintragen' }).click();

    // Typ auf Überstundenausgleich setzen
    const typeSelect = employeePage.locator('select').first();
    await typeSelect.selectOption('overtime');
    await expect(typeSelect).toHaveValue('overtime');

    // Datum setzen (zukünftiger Werktag). weekdayFromNow handles the weekday
    // shift in the same timezone as Date.now() so toISOString-style off-by-one
    // bugs (UTC vs Europe/Berlin midnight rollover) can't affect us.
    const dateStr = weekdayFromNow(14);

    const dateInput = employeePage.locator('input[type="date"]').first();
    await dateInput.fill(dateStr);

    // Speichern
    await employeePage.getByRole('button', { name: 'Speichern' }).click();

    // Erfolgstoast
    await expect(
      employeePage.locator('[role="alert"]').filter({ hasText: /eingetragen|erfolgreich/ })
    ).toBeVisible({ timeout: 10000 });

    // Cleanup via API
    try {
      // Jahr/Monat aus dateStr ableiten. Vorher stand hier `future.getFullYear()` —
      // eine NIRGENDS deklarierte Variable. Der ReferenceError schlug in der ersten
      // Zeile des try zu und wurde vom catch verschluckt: das Cleanup lief nie.
      const [year, month] = dateStr.split('-');
      const absences = await adminApi.get(`/admin/users/${testEmployee.id}/absences?year=${year}&month=${month}`);
      const toDelete = Array.isArray(absences)
        ? absences.filter((a: any) => a.type === 'overtime' && a.date === dateStr)
        : [];
      for (const a of toDelete) {
        await adminApi.delete(`/absences/${a.id}`);
      }
    } catch { /* best effort cleanup */ }
  });

  test('Überstundenausgleich erscheint in der Abwesenheitsliste', async ({ employeePage, createAbsence }) => {
    // Abwesenheit per API erstellen. weekdayFromNow vermeidet UTC-Rollover-
    // Probleme bei Date.toISOString().
    const dateStr = weekdayFromNow(21);

    await createAbsence({
      date: dateStr,
      type: 'overtime',
      hours: 8,
    });

    // Seite neu laden
    await employeePage.reload();
    await employeePage.waitForLoadState('networkidle');

    // „Meine Abwesenheiten“ listet nur das angezeigte Jahr. Ab Mitte Dezember
    // liegt das Datum (+21 Werktage) schon im Folgejahr → dorthin blättern.
    if (Number(dateStr.slice(0, 4)) > new Date().getFullYear()) {
      await employeePage.locator('main').getByRole('button', { name: 'Jahr', exact: true }).click();
      await employeePage.getByRole('button', { name: 'Nächstes Jahr' }).click();
      await expect(employeePage.getByRole('heading', { name: `Meine Abwesenheiten (${dateStr.slice(0, 4)})` }))
        .toBeVisible({ timeout: 10000 });
    }

    // "Überstundenausgleich" in der Tabelle sehen
    const table = employeePage.locator('table');
    await expect(table.getByText('Überstundenausgleich')).toBeVisible({ timeout: 10000 });
  });

  // Die beiden Tests zum Bearbeiten eigener Urlaubsanträge schalten die
  // mandantenweite Genehmigungspflicht ein und liegen deshalb in
  // tests/tenant-settings/employee-vacation-requests.spec.ts (Gesamtreview 1.20
  // B9) — hier gilt durchgehend `false` aus global-setup.ts.
});
