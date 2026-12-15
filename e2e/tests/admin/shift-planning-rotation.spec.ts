import { test, expect } from '../../fixtures/base.fixture';

/**
 * #607 — Plan im Wechsel (alle N Wochen) über den Dialog „Plan-Einstellungen“.
 * Die Regel selbst (Python ↔ SQL ↔ TS) prüfen Backend- und Vitest-Tests; hier
 * nur die Verdrahtung: Dialog → PUT (Vollersatz) → Vermerk im Editor-Kopf.
 */
test.describe('Schichtplanung im Wechsel (#607)', () => {
  const planName = `E2E-Wechsel-${Date.now()}`;

  test.afterEach(async ({ adminApi }) => {
    const plans = await adminApi.get('/shift-planning/plans');
    for (const p of plans) if (p.name === planName) await adminApi.delete(`/shift-planning/plans/${p.id}`);
  });

  test('Wechsel einstellen, speichern, Vermerk im Kopf', async ({ adminPage, adminApi }) => {
    const plan = await adminApi.post('/shift-planning/plans', { name: planName });

    await adminPage.goto('/admin/shift-planning');
    await adminPage.getByRole('button', { name: new RegExp(planName) }).click();
    await expect(adminPage.getByRole('heading', { name: planName })).toBeVisible({ timeout: 10000 });

    await adminPage.getByRole('button', { name: 'Bearbeiten' }).click();
    const dialog = adminPage.getByRole('dialog', { name: 'Plan-Einstellungen' });
    await expect(dialog).toBeVisible({ timeout: 10000 });
    await dialog.getByLabel('im Wechsel').check();
    await dialog.getByLabel('dieser Plan ist').selectOption('2');
    await dialog.getByLabel(/Stichtag/).fill('2026-12-17'); // Donnerstag → Montag 14.12.
    await expect(dialog.getByText(/Woche ab Montag, 14\.12\.2026 \(KW 51\)/)).toBeVisible();
    await expect(dialog.getByTestId('rotation-preview')).toContainText('KW');

    const putResp = adminPage.waitForResponse(
      (r) => r.url().includes(`/api/shift-planning/plans/${plan.id}`) && r.request().method() === 'PUT',
    );
    await dialog.getByRole('button', { name: 'Speichern' }).click();
    const resp = await putResp;
    expect(resp.ok()).toBeTruthy();
    const body = await resp.json();
    expect(body.rotation_weeks).toBe(2);
    expect(body.rotation_position).toBe(1);
    expect(body.rotation_anchor_date).toBe('2026-12-14');

    await expect(adminPage.getByTestId('rotation-label')).toContainText('Im Wechsel: Woche 2 von 2', {
      timeout: 10000,
    });

    // Zurück auf „jede Woche“: der Vollersatz-PUT nimmt den Rhythmus zurück.
    await adminPage.getByRole('button', { name: 'Bearbeiten' }).click();
    await dialog.getByLabel('jede Woche').check();
    await dialog.getByRole('button', { name: 'Speichern' }).click();
    await expect(adminPage.getByTestId('rotation-label')).toHaveCount(0, { timeout: 10000 });
  });
});
