import { test, expect } from '../../fixtures/base.fixture';
import type { Locator, Page } from '@playwright/test';
import { currentMonth, weekdayFromNow } from '../../helpers/date.helper';

// § 3 ArbZG: mehr als 10 Stunden am Tag lassen sich mit Begründung erfassen.
// Mitarbeitende stellen dafür einen Antrag, die Verwaltung speichert direkt.
const FIELD = /^Begründung für mehr als 10 Stunden/;
const marker = () => `E2E Notfall ${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;

async function openRequestCard(page: Page, text: string): Promise<Locator> {
  await page.goto('/admin/change-requests');
  await page.getByRole('button', { name: 'Offen' }).click();
  const card = page.locator('div.bg-white').filter({ hasText: text }).last();
  await expect(card).toBeVisible({ timeout: 10000 });
  return card;
}

test.describe('Mehr als 10 Stunden am Tag', () => {
  test('Antrag: die Begründung wird verlangt, angezeigt und mit der Genehmigung gespeichert', async ({
    employeePage, adminPage, adminApi, testEmployee,
  }) => {
    const day = weekdayFromNow(-14);
    const reason = marker();

    await employeePage.goto('/time-tracking');
    await employeePage.getByTitle('Antrag für vergangenen Tag stellen').click();
    const dialog = employeePage.getByRole('dialog');
    await dialog.locator('#cr-date').fill(day);
    await dialog.locator('#cr-start').fill('07:00');
    await dialog.locator('#cr-end').fill('19:00');
    await dialog.locator('#cr-break').fill('45');
    await dialog.locator('#cr-reason').fill('Eintrag vergessen');
    const field = dialog.getByLabel(FIELD);
    await expect(field).toHaveCount(0);

    // Erst der Server verlangt sie: Meldung am Feld, Fokus im Feld.
    await dialog.getByRole('button', { name: 'Weiter', exact: true }).click();
    await expect(field).toBeFocused();
    await expect(dialog.getByRole('alert').filter({ hasText: 'würde 11:15 h betragen' })).toBeVisible();

    await field.fill(reason);
    await dialog.getByRole('button', { name: 'Weiter', exact: true }).click();
    await dialog.getByRole('button', { name: 'Antrag absenden' }).click();
    await expect(dialog).toHaveCount(0);

    await employeePage.goto('/time-tracking?tab=requests');
    await expect(employeePage.locator('main').getByText(`Mehr als 10 Stunden: ${reason}`)).toBeVisible();

    const card = await openRequestCard(adminPage, reason);
    await expect(card.getByText('Mehr als 10 Stunden (§ 3 ArbZG):')).toBeVisible();
    await card.getByRole('button', { name: 'Genehmigen' }).click();
    await expect(adminPage.getByRole('alert').filter({ hasText: 'Antrag genehmigt' })).toBeVisible();

    const entries = await adminApi.get(`/time-entries/?user_id=${testEmployee.id}&limit=500`);
    expect(entries).toHaveLength(1);
    expect(entries[0]).toMatchObject({ date: day, max_hours_exception_reason: reason });
  });

  test('Genehmigung: fehlt die Begründung im Antrag, gibt die Verwaltung sie ein', async ({
    adminPage, adminApi, testEmployee, createTimeEntry, createChangeRequest,
  }) => {
    const day = weekdayFromNow(-14);
    const requestReason = marker();
    const reason = marker();
    const entry = await createTimeEntry(testEmployee.id, {
      date: day, start_time: '08:00', end_time: '12:00', break_minutes: 0,
    });
    // Für sich 8:45 h; erst der spätere zweite Eintrag hebt den Tag auf 10:45 h.
    await createChangeRequest({
      request_type: 'update', time_entry_id: entry.id, reason: requestReason, proposed_date: day,
      proposed_start_time: '08:00', proposed_end_time: '17:30', proposed_break_minutes: 45,
    });
    await createTimeEntry(testEmployee.id, {
      date: day, start_time: '18:00', end_time: '20:00', break_minutes: 0,
    });

    const card = await openRequestCard(adminPage, requestReason);
    await card.getByRole('button', { name: 'Genehmigen' }).click();
    const dialog = adminPage.getByRole('dialog', { name: 'Mehr als 10 Stunden am Tag' });
    await expect(dialog.getByLabel(FIELD)).toBeFocused();
    await dialog.getByLabel(FIELD).fill(reason);
    await dialog.getByRole('button', { name: 'Mit Begründung genehmigen' }).click();
    await expect(adminPage.getByRole('alert').filter({ hasText: 'Antrag genehmigt' })).toBeVisible();

    const entries = await adminApi.get(`/time-entries/?user_id=${testEmployee.id}&limit=500`);
    const saved = entries.find((e: { id: string }) => e.id === entry.id);
    expect(saved).toMatchObject({ end_time: expect.stringMatching(/^17:30/), max_hours_exception_reason: reason });
  });

  test('Journal der Verwaltung: Rückfrage beim Speichern, Begründung am Eintrag', async ({
    adminPage, testEmployee, createTimeEntry,
  }) => {
    const day = weekdayFromNow(-14);
    const reason = marker();
    await createTimeEntry(testEmployee.id, {
      date: day, start_time: '08:00', end_time: '16:30', break_minutes: 30,
    });

    await adminPage.goto(`/admin/users/${testEmployee.id}/journal`);
    if (day.slice(0, 7) !== currentMonth()) {
      await adminPage.getByRole('button', { name: 'Vorheriger Monat' }).click();
    }
    const main = adminPage.locator('main');
    await main.getByTitle('08:00–16:30 bearbeiten').click();
    await main.getByLabel('Ende', { exact: true }).fill('19:15');
    await main.getByLabel('Pause (Minuten)').fill('45');
    await main.getByTitle('Speichern', { exact: true }).click();

    const dialog = adminPage.getByRole('dialog', { name: 'Mehr als 10 Stunden am Tag' });
    await expect(dialog.getByLabel(FIELD)).toBeFocused();
    await dialog.getByLabel(FIELD).fill('kurz');
    await dialog.getByRole('button', { name: 'Mit Begründung speichern' }).click();
    await expect(dialog.getByRole('alert')).toContainText('mindestens 10 Zeichen');
    await expect(dialog.getByLabel(FIELD)).toBeFocused();
    await dialog.getByLabel(FIELD).fill(reason);
    await dialog.getByRole('button', { name: 'Mit Begründung speichern' }).click();

    await expect(dialog).toHaveCount(0);
    // Von–Bis-Spalte und Mobilzeile tragen den Text; sichtbar ist je nach Breite eine.
    await expect(main.getByText(`Mehr als 10 Stunden: ${reason}`).first()).toBeVisible();
  });

  test('Journal am Handy: Zeiten und Begründung lassen sich eingeben', async ({
    adminPage, adminApi, testEmployee, createTimeEntry,
  }) => {
    const day = weekdayFromNow(-14);
    const reason = marker();
    await createTimeEntry(testEmployee.id, {
      date: day, start_time: '08:00', end_time: '16:30', break_minutes: 30,
    });
    await adminPage.setViewportSize({ width: 390, height: 844 });
    await adminPage.goto(`/admin/users/${testEmployee.id}/journal`);
    if (day.slice(0, 7) !== currentMonth()) {
      await adminPage.getByRole('button', { name: 'Vorheriger Monat' }).click();
    }
    const main = adminPage.locator('main');
    await main.getByTitle('08:00–16:30 bearbeiten').click();
    await main.getByLabel('Ende', { exact: true }).fill('19:15');
    await main.getByLabel('Pause (Minuten)').fill('45');
    await main.getByTitle('Speichern', { exact: true }).click();
    const dialog = adminPage.getByRole('dialog', { name: 'Mehr als 10 Stunden am Tag' });
    await dialog.getByLabel(FIELD).fill(reason);
    await dialog.getByRole('button', { name: 'Mit Begründung speichern' }).click();
    // Gespeichert ist erst, was das neu geladene Journal zeigt (Mobilzeile sichtbar, Spalte ausgeblendet).
    await expect(main.getByText(`Mehr als 10 Stunden: ${reason}`).filter({ visible: true })).toHaveCount(1);

    const entries = await adminApi.get(`/time-entries/?user_id=${testEmployee.id}&limit=500`);
    expect(entries[0]).toMatchObject({ end_time: expect.stringMatching(/^19:15/), max_hours_exception_reason: reason });
  });
});
