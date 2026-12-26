import { test, expect } from '../../fixtures/base.fixture';
import { purgeUser } from '../../fixtures/test-data.fixture';
import { ApiHelper } from '../../helpers/api.helper';
import { today } from '../../helpers/date.helper';
import type { Browser } from '@playwright/test';

// #613 — Arbeitszeit im Wechsel alle N Wochen, Ende zu Ende:
// Wechsel über den Dialog anlegen, „Meine Arbeitszeit" der Person zeigt beide
// Wochen und markiert die laufende, die Stempelkarte zeigt das Soll der
// laufenden Woche. Eigene Testperson je Test (Neukappung und Soll sind
// personenbezogen, `workers: 2`).
type Day = { blocks: { start: string; end: string }[]; pause_minutes: number };
const day = (start: string, end: string): Day => ({ blocks: [{ start, end }], pause_minutes: 0 });
const week = (d: Day): Day[] => [d, d, d, d, d];
const SHORT = week(day('08:00', '12:00'));   // 4:00 h je Werktag
const LONG = week(day('08:00', '14:00'));    // 6:00 h je Werktag

function isoMonday(iso: string): string {
  const d = new Date(`${iso}T12:00:00Z`);
  const wd = (d.getUTCDay() + 6) % 7;
  d.setUTCDate(d.getUTCDate() - wd);
  return d.toISOString().slice(0, 10);
}

function addDays(iso: string, n: number): string {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

async function loginAs(browser: Browser, username: string, password: string, mobile = false) {
  const api = new ApiHelper();
  const login = await api.login(username, password);
  await api.post('/auth/onboarding/complete').catch(() => {});
  await api.dismissOneTimeNotices(); // Migration 082: Jahresgruß (nur Admins)
  const user = { ...login.user, onboarding_completed_at: new Date().toISOString() };
  const context = await browser.newContext(mobile ? { viewport: { width: 390, height: 844 } } : {});
  await context.addCookies([{
    name: 'refresh_token', value: api.refreshCookie, url: 'http://localhost/api/auth/refresh',
    httpOnly: true, sameSite: 'Lax',
  }]);
  const page = await context.newPage();
  await page.addInitScript((u) => {
    localStorage.setItem('auth-storage', JSON.stringify({ state: { user: u, isAuthenticated: true }, version: 0 }));
  }, user);
  await page.goto('/');
  await page.waitForURL('/');
  return { page, context, api };
}

test.describe('Arbeitszeit im Wechsel (#613)', () => {
  test('Wechsel im Dialog anlegen, „Meine Arbeitszeit" und Stempelkarte zeigen die laufende Woche', async ({
    adminPage, adminApi, createUser, browser,
  }) => {
    const unique = `${Date.now()}${Math.floor(Math.random() * 1000)}`;
    const lastName = `Wechsel${unique}`;
    const password = 'Probelauf2026!';
    const user = await createUser({
      username: `e2e_rot_${unique}`, password, first_name: 'Petra', last_name: lastName,
      role: 'employee', weekly_hours: 20, work_days_per_week: 5, vacation_days: 30,
      track_hours: true, work_blocks: SHORT,
    });
    try {
      // Woche 1 begann letzte Woche → die laufende Woche ist Woche 2 (lang).
      const anchor = addDays(isoMonday(today()), -7);

      await adminPage.goto('/admin/users');
      await adminPage.getByPlaceholder('Suche nach Name oder Benutzername...').fill(lastName);
      await adminPage.getByRole('button', { name: `Arbeitszeit & Wochenstunden für Petra ${lastName}` }).first().click();
      const dialog = adminPage.getByRole('dialog', { name: /Wochenstunden/i });
      await expect(dialog).toBeVisible();
      await dialog.getByLabel('Im Wechsel alle N Wochen').check();
      await expect(dialog.getByRole('tab', { name: 'Woche 2', exact: true })).toBeVisible();
      await dialog.getByLabel('Woche 1 beginnt am').fill(anchor);
      await dialog.getByRole('tab', { name: 'Woche 2', exact: true }).click();
      // Woche 2: Ende jedes Werktags 12:00 → 14:00
      for (const wd of ['Mo', 'Di', 'Mi', 'Do', 'Fr']) {
        await dialog.getByRole('tabpanel').getByLabel(`${wd} Block 1 bis`).fill('14:00');
      }
      await expect(dialog.getByRole('group', { name: 'Übersicht des Wechsels' }))
        .toContainText('Woche 1: 20,0 h · Woche 2: 30,0 h');
      const save = dialog.getByRole('button', { name: /^Speichern/ });
      const confirm = dialog.getByLabel(/Ich habe die Auswirkungen geprüft/);
      if (await confirm.isVisible().catch(() => false)) await confirm.check();
      await expect(save).toBeEnabled({ timeout: 15000 });
      await save.click();
      // Kopf des Dialogs und Verlauf nennen das Mittel — der Verlauf zeigt die neue Zeile.
      await expect(dialog.getByText('Ø 25,0 Std/Woche im Wechsel über 2 Wochen').first()).toBeVisible({ timeout: 15000 });

      const rows = await adminApi.get(`/admin/users/${user.id}/working-hours-changes`);
      const rotRow = rows.find((r: any) => r.rotation);
      expect(rotRow.rotation.anchor).toBe(anchor);
      expect(rotRow.rotation.weeks[1].hours).toEqual([6, 6, 6, 6, 6]);
      expect(rotRow.weekly_hours).toBe(25);

      // Werktag ohne Feiertag? (25./26.12., Ostermontag … haben kein Soll —
      // die Stempelkarte zeigt dann kein „x von y h heute“.)
      let workday = false;
      // „Meine Arbeitszeit" der Person
      const { page, context, api } = await loginAs(browser, `e2e_rot_${unique}`, password);
      try {
        await page.goto('/profile');
        const card = page.locator('main').getByText('Im Wechsel über 2 Wochen – diese Woche: Woche 2 von 2');
        await expect(card).toBeVisible({ timeout: 10000 });
        await expect(page.locator('main').getByText('Wochenstunden: Ø 25,0 (diese Woche 30,0)')).toBeVisible();

        // Soll der laufenden Woche: 6 h an einem Werktag ohne Feiertag
        const status = await api.get('/time-entries/clock-status');
        const holidays = await api.get(`/holidays/?year=${today().slice(0, 4)}`).catch(() => []);
        const wd = new Date(`${today()}T12:00:00Z`).getUTCDay();
        workday = wd >= 1 && wd <= 5 && !holidays.some((h: any) => h.date === today());
        expect(status.today_target_hours).toBe(workday ? 6 : 0);
      } finally {
        await context.close();
      }

      // Stempelkarte (Smartphone-Ansicht): „0:00 von 6:00 h heute"
      const mobile = await loginAs(browser, `e2e_rot_${unique}`, password, true);
      try {
        if (workday) {
          await expect(mobile.page.getByText(/von 6:00 h heute/)).toBeVisible({ timeout: 10000 });
        } else {
          await expect(mobile.page.getByRole('button', { name: /Stempeluhr öffnen/ })).toBeVisible({ timeout: 10000 });
          await expect(mobile.page.getByText(/h heute/)).toHaveCount(0);
        }
      } finally {
        await mobile.context.close();
      }
    } finally {
      await purgeUser(adminApi, user.id).catch(() => {});
    }
  });
});
