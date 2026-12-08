import { test, expect } from '../../fixtures/base.fixture';

test.describe('Employee Journal Export (#596)', () => {
  for (const { label, ext } of [
    { label: 'Excel', ext: 'xlsx' },
    { label: 'PDF', ext: 'pdf' },
    { label: 'ODS', ext: 'ods' },
  ]) {
    test(`Mitarbeitende laden Monatsübersicht als ${label}`, async ({ employeePage }) => {
      await employeePage.goto('/time-tracking');
      await employeePage.locator('main').getByRole('button', { name: 'Journal', exact: true }).click();
      const main = employeePage.locator('main');
      await expect(main.getByRole('heading', { name: 'Mein Journal' })).toBeVisible({ timeout: 10000 });

      const downloadPromise = employeePage.waitForEvent('download', { timeout: 30000 });
      await main.getByRole('button', { name: `Monatsübersicht als ${label} herunterladen` }).click();
      const download = await downloadPromise;

      expect(download.suggestedFilename()).toMatch(
        new RegExp(`^PraxisZeit_Monat_\\d{4}-\\d{2}_.+\\.${ext}$`),
      );
    });
  }
});
