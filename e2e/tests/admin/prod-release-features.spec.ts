import { test, expect } from '../../fixtures/base.fixture';
import { purgeUser } from '../../fixtures/test-data.fixture';

/**
 * UI coverage for the 1.8.0-beta prod-release features that previously had no
 * e2e spec (#189 Betriebsferien-Flag, #191 Stundenzählung-Toggle,
 * #194 Überstunden-Übersicht, #201 → Arbeitszeit-Blöcke (Spec 2026-10-08)).
 *
 * Each test drives the real admin UI and verifies persistence through the API,
 * then cleans up after itself.
 *
 * Der Test zum mandantenweiten Puffer `work_window_grace_minutes` (#201) lebt in
 * tests/tenant-settings/grace-setting.spec.ts (Playwright-Projekt
 * "tenant-settings", erst nach "chromium"): er schaltet den Wert kurzzeitig um,
 * und work-blocks.spec.ts rechnet mit dem Puffer 15 (Review Task 22, Muster
 * #451, Gesamtreview 1.20 B9).
 */
test.describe('Prod-Release-Features (Admin UI)', () => {
  async function openNewUserForm(adminPage: any) {
    await adminPage.goto('/admin/users');
    await expect(adminPage.getByRole('heading', { name: 'Benutzerverwaltung' })).toBeVisible();
    await adminPage.getByRole('button', { name: 'Neue:r Mitarbeiter:in' }).click();
  }

  async function fillRequired(adminPage: any, username: string) {
    await adminPage.locator('#f-username').fill(username);
    await adminPage.locator('#f-firstname').fill('E2E');
    await adminPage.locator('#f-lastname').fill('Feature');
    await adminPage.locator('#f-password').fill('Probelauf2026!');
    await adminPage.locator('#f-weekly-hours').fill('40');
    await adminPage.locator('#f-vacation').fill('30');
  }

  // Genau die Erfolgsmeldung des Anlegens (UserForm) — ein loses „erstellt"
  // träfe jede Meldung, die das Wort zufällig enthält (Gesamtreview 1.20 B9).
  // Die Zeile selbst prüft jeder Test danach über die API.
  async function expectCreatedToast(adminPage: any) {
    await expect(
      adminPage.getByRole('alert').getByText('Benutzer erfolgreich erstellt', { exact: true })
    ).toBeVisible({ timeout: 10000 });
  }

  // Über die Oberfläche angelegte Konten endgültig löschen. `DELETE
  // /admin/users/{id}` deaktiviert nur — die Zeile bliebe samt ihrer
  // automatisch eingebuchten Betriebsferien-Abwesenheiten dauerhaft im
  // Jahresexport stehen (die Quelle der 735 Karteileichen).
  async function cleanup(adminApi: any, username: string) {
    try {
      const users = await adminApi.get('/admin/users?include_inactive=true&include_hidden=true&limit=500');
      const u = users.find((x: any) => x.username === username);
      if (u) await purgeUser(adminApi, u.id);
    } catch { /* best effort */ }
  }

  test('#201 → Blöcke + #189: kein Soll-Fenster im Formular, Altfelder per API abgelehnt, Betriebsferien-Flag gespeichert', async ({ adminPage, adminApi }) => {
    const username = `e2e_ww_${Date.now()}`;
    try {
      await openNewUserForm(adminPage);
      await fillRequired(adminPage, username);

      // Spec 2026-10-08 (E62/12.2): die #201-Fenster sind mit Migration 073 in
      // Arbeitszeit-Blöcke übergegangen — das Formular hat keine Fensterfelder mehr.
      await expect(adminPage.getByLabel('Soll-Beginn Mo')).toHaveCount(0);
      await expect(adminPage.getByLabel('Soll-Ende Mo')).toHaveCount(0);

      // #189: Teilnahme an Betriebsferien abwählen
      await adminPage.locator('#receives_company_closures').uncheck();

      await adminPage.locator('#user-form').getByRole('button', { name: 'Speichern' }).click();
      await expectCreatedToast(adminPage);

      // Persistenz über die API verifizieren
      const users = await adminApi.get('/admin/users?include_inactive=true');
      const created = users.find((u: any) => u.username === username);
      expect(created, 'created user should exist').toBeTruthy();
      expect(Object.keys(created).filter((k) => k.startsWith('scheduled_'))).toEqual([]);
      expect(created.work_blocks ?? null).toBeNull();
      expect(created.work_blocks_today ?? null).toBeNull();
      expect(created.receives_company_closures).toBe(false);

      // E26: ein gecachtes altes Frontend schickt die Altfelder mit → 400, nichts gespeichert.
      await expect(
        adminApi.put(`/admin/users/${created.id}`, { first_name: 'Alt', scheduled_start_monday: '09:00' })
      ).rejects.toThrow(/failed: 400 .*Bitte Seite neu laden/);
      const again = (await adminApi.get('/admin/users?include_inactive=true'))
        .find((u: any) => u.id === created.id);
      expect(again.first_name).toBe('E2E');
    } finally {
      await cleanup(adminApi, username);
    }
  });

  test('#191 + #194: MA ohne Stundenzählung erscheint mit „—" in der Überstunden-Übersicht', async ({ adminPage, adminApi }) => {
    const username = `e2e_untracked_${Date.now()}`;
    try {
      await openNewUserForm(adminPage);
      await fillRequired(adminPage, username);

      // #191: Stundenzählung deaktivieren
      await adminPage.locator('#track_hours').uncheck();

      await adminPage.locator('#user-form').getByRole('button', { name: 'Speichern' }).click();
      await expectCreatedToast(adminPage);

      // track_hours=false persistiert?
      const users = await adminApi.get('/admin/users?include_inactive=true');
      const created = users.find((u: any) => u.username === username);
      expect(created, 'created user should exist').toBeTruthy();
      expect(created.track_hours).toBe(false);

      // #194: Übersicht zeigt die Überstunden-Spalte; untracked MA → „—"
      await adminPage.goto('/admin/users');
      await expect(adminPage.getByRole('columnheader', { name: 'Überstunden (JTD)' })).toBeVisible();
      const row = adminPage.locator('tr', { hasText: username });
      await expect(row).toBeVisible({ timeout: 10000 });
      await expect(row.getByTitle('Keine Stundenzählung')).toBeVisible();
    } finally {
      await cleanup(adminApi, username);
    }
  });
});
