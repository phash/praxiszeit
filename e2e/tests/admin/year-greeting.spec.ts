import { test, expect } from '../../fixtures/base.fixture';
import { purgeUser } from '../../fixtures/test-data.fixture';
import { ADMIN_PASS } from '../../fixtures/auth.fixture';
import { ApiHelper } from '../../helpers/api.helper';
import type { Browser, Page, Route } from '@playwright/test';

/**
 * Jahresgruß (Migration 082, `POST /api/auth/notice/seen`): einmal je
 * Verwaltungskonto, serverseitig gemerkt.
 *
 * Die Browser-Uhr steht fest (`page.clock.setFixedTime`) — so bleibt die Spec auch
 * nach dem letzten Anzeigetag (28.02.2027) aussagekräftig. Gesendet wird nie
 * wirklich: `/api/feedback/*` ist per `page.route` ersetzt.
 */
const TITLE = /Ein Jahr PraxisZeit – danke, dass Sie dabei sind!/;
const DECEMBER = new Date('2026-12-28T10:00:00+01:00');
const JANUARY = new Date('2027-01-07T10:00:00+01:00');
const MARCH = new Date('2027-03-01T09:00:00+01:00');

const PREVIEW = {
  transport: 'mrd-report-1',
  title: 'Feedback zum ersten Jahr',
  description: 'E2E Rückmeldung\n\n---- Kontext (automatisch) ----\nProdukt: PraxisZeit (e2e)',
  fields: { product: 'praxiszeit', kind: 'feedback', app_version: 'e2e', os: 'linux' },
  credential_note: 'mrk_praxiszeit_… (nicht angezeigt)',
  license_note: null,
  log_line_count: 0,
  truncated: false,
  board_url: 'https://praxiszeit.mr-development.de/app/bugs?product=praxiszeit',
  contact_email_dropped: false,
};

type NewAdmin = { id: string; username: string; password: string };

async function createAdmin(adminApi: ApiHelper, created: string[]): Promise<NewAdmin> {
  const unique = `${Date.now()}${Math.floor(Math.random() * 1000)}`;
  const password = 'Probelauf2026!';
  const res = await adminApi.post('/admin/users', {
    username: `e2e_gruss_${unique}`, password, first_name: 'Clara', last_name: `Gruss${unique}`,
    role: 'admin', weekly_hours: 20, work_days_per_week: 5, vacation_days: 30, track_hours: false,
    current_password: ADMIN_PASS,
  });
  const user = res.user ?? res;
  created.push(user.id);
  return { id: user.id, username: user.username, password };
}

/** Anmelden wie die Fixtures, aber OHNE den Jahresgruß zu quittieren. */
async function openAs(browser: Browser, who: NewAdmin, at: Date) {
  const api = new ApiHelper();
  const login = await api.login(who.username, who.password);
  await api.post('/auth/onboarding/complete').catch(() => {});
  const context = await browser.newContext();
  await context.addCookies([{
    name: 'refresh_token', value: api.refreshCookie, url: 'http://localhost/api/auth/refresh',
    httpOnly: true, sameSite: 'Lax',
  }]);
  const page = await context.newPage();
  await page.clock.setFixedTime(at);
  await page.addInitScript((u) => {
    localStorage.setItem('auth-storage', JSON.stringify({ state: { user: u, isAuthenticated: true }, version: 0 }));
  }, { ...login.user, onboarding_completed_at: new Date().toISOString() });
  await page.goto('/');
  await page.waitForURL('/');
  return { page, context, api };
}

async function serverNotice(api: ApiHelper): Promise<string | null> {
  return (await api.get('/auth/me')).last_seen_notice;
}

/** Hauptinhalt geladen, dann noch einen Moment warten: das Fenster darf auch verspätet nicht kommen. */
async function expectNoGreeting(page: Page) {
  await expect(page.locator('main')).toBeVisible();
  await page.waitForLoadState('networkidle');
  await expect(page.getByRole('dialog', { name: TITLE })).toHaveCount(0);
}

test.describe('Jahresgruß für Verwaltungskonten', () => {
  const created: string[] = [];
  test.afterEach(async ({ adminApi }) => {
    for (const id of created.splice(0)) {
      await purgeUser(adminApi, id);
    }
  });

  test('erscheint einmal: nach Schließen und Neuladen weg; ein zweiter Admin sieht ihn', async ({ adminApi, browser }) => {
    const first = await createAdmin(adminApi, created);
    const second = await createAdmin(adminApi, created);

    const a = await openAs(browser, first, DECEMBER);
    const dialog = a.page.getByRole('dialog', { name: TITLE });
    await expect(dialog).toBeVisible();
    await expect(dialog).toContainText('Jetzt gehen wir auf das Jahresende zu.');
    await expect(dialog.getByRole('link', { name: 'Unterstützen Sie eine kostenfreie Entwicklung.' }))
      .toHaveAttribute('href', 'https://paypal.me/mroedig');
    await Promise.all([
      a.page.waitForResponse((r) => r.url().includes('/auth/notice/seen') && r.status() === 200),
      dialog.getByRole('button', { name: 'Schließen', exact: true }).click(),
    ]);
    await expect(dialog).toHaveCount(0);
    expect(await serverNotice(a.api)).toBe('jahresgruss-2026');
    await a.page.reload();
    await expectNoGreeting(a.page);
    await a.context.close();

    const b = await openAs(browser, second, JANUARY);
    const d2 = b.page.getByRole('dialog', { name: TITLE });
    await expect(d2).toBeVisible();
    await expect(d2).toContainText('Der Jahreswechsel ist geschafft.');
    await b.page.keyboard.press('Escape');
    await expect(d2).toHaveCount(0);
    await expect.poll(() => serverNotice(b.api)).toBe('jahresgruss-2026');
    await b.context.close();
  });

  test('nach dem 28.02.2027 nie', async ({ adminApi, browser }) => {
    const who = await createAdmin(adminApi, created);
    const s = await openAs(browser, who, MARCH);
    await expectNoGreeting(s.page);
    expect(await serverNotice(s.api)).toBeNull();
    await s.context.close();
  });

  test('Mitarbeitende sehen ihn nie', async ({ employeePage }) => {
    await employeePage.clock.setFixedTime(DECEMBER);
    await employeePage.goto('/');
    await expectNoGreeting(employeePage);
  });

  test('„Login als“: kein Fenster, nichts gespeichert', async ({ adminApi, browser, testEmployee }) => {
    const who = await createAdmin(adminApi, created);
    const s = await openAs(browser, who, DECEMBER);
    // Markieren scheitert → nur für diese Sitzung zu (Server bleibt auf NULL).
    let seenCalls = 0;
    await s.page.route('**/api/auth/notice/seen', (route: Route) => {
      seenCalls += 1;
      return route.fulfill({ status: 503, json: { detail: 'e2e' } });
    });
    const dialog = s.page.getByRole('dialog', { name: TITLE });
    await expect(dialog).toBeVisible();
    await dialog.getByRole('button', { name: 'Schließen', exact: true }).click();
    await expect(dialog).toHaveCount(0);
    await expect.poll(() => seenCalls).toBe(1);

    // Ohne Neuladen weiter (ein Neuladen zeigte den Gruß wieder — der Server kennt ihn nicht).
    await s.page.evaluate(() => {
      window.history.pushState({}, '', '/admin/users');
      window.dispatchEvent(new PopStateEvent('popstate'));
    });
    await s.page.getByPlaceholder('Suche nach Name oder Benutzername...').fill(testEmployee.last_name);
    await s.page.getByTitle('Als diese:n Mitarbeiter:in ansehen (nur Lesen)').first().click();
    await expect(s.page.getByText(/Sie sehen PraxisZeit als/)).toBeVisible();
    await expectNoGreeting(s.page);
    expect(seenCalls).toBe(1);
    expect(await serverNotice(s.api)).toBeNull();
    await s.context.close();
  });

  test('Senden schickt die Vorschau; Fehlerfall behält den Text', async ({ adminApi, browser }) => {
    const who = await createAdmin(adminApi, created);
    const s = await openAs(browser, who, DECEMBER);
    const previews: unknown[] = [];
    const sends: string[] = [];
    let failNext = true;
    await s.page.route('**/api/feedback/preview', async (route) => {
      previews.push(route.request().postDataJSON());
      await route.fulfill({ json: PREVIEW });
    });
    await s.page.route('**/api/feedback/send', async (route) => {
      sends.push(route.request().postData() ?? '');
      if (failNext) {
        failNext = false;
        await route.fulfill({ status: 502, json: { detail: 'Meldeserver nicht erreichbar.', upstream_status: null } });
      } else {
        await route.fulfill({ json: { status: 'received', ref: 'PZ-E2E-1', id: null, board_url: PREVIEW.board_url } });
      }
    });
    const dialog = s.page.getByRole('dialog', { name: TITLE });
    await expect(dialog).toBeVisible();
    await dialog.getByLabel('Ihr Feedback').fill('E2E Rückmeldung');
    await dialog.getByRole('button', { name: 'Feedback senden' }).click();
    await expect(dialog.getByRole('alert')).toContainText('Meldeserver nicht erreichbar.');
    await expect(dialog.getByLabel('Ihr Feedback')).toHaveValue('E2E Rückmeldung');
    const download = s.page.waitForEvent('download');
    await dialog.getByRole('button', { name: 'Als Datei speichern' }).click();
    expect((await download).suggestedFilename()).toMatch(/^praxiszeit-meldung-\d{8}-\d{4}\.txt$/);

    await dialog.getByRole('button', { name: 'Erneut senden' }).click();
    await expect(dialog).toContainText('Vorgangsnummer: PZ-E2E-1');
    expect(previews).toHaveLength(1);
    expect(previews[0]).toMatchObject({ kind: 'feedback', text: 'E2E Rückmeldung' });
    expect((previews[0] as Record<string, unknown>).include_log).toBeUndefined();
    expect(sends).toHaveLength(2);
    for (const body of sends) {
      // „Vorschau = Gesendetes“: Titel und Beschreibung genau aus /preview
      expect(body).toContain(`"title":${JSON.stringify(PREVIEW.title)}`);
      expect(body).toContain(`"description":${JSON.stringify(PREVIEW.description)}`);
    }
    // Gesendet ≠ gesehen: erst Schließen markiert.
    expect(await serverNotice(s.api)).toBeNull();
    await dialog.getByRole('button', { name: 'Schließen', exact: true }).click();
    await expect.poll(() => serverNotice(s.api)).toBe('jahresgruss-2026');
    await s.context.close();
  });

  test('Klick neben das Fenster mit Text schließt nicht, Escape fragt nach', async ({ adminApi, browser }) => {
    const who = await createAdmin(adminApi, created);
    const s = await openAs(browser, who, DECEMBER);
    const dialog = s.page.getByRole('dialog', { name: TITLE });
    await expect(dialog).toBeVisible();
    await dialog.getByLabel('Ihr Feedback').fill('Halb fertig');
    await s.page.mouse.click(5, 5);
    await expect(dialog).toBeVisible();
    await s.page.keyboard.press('Escape');
    await expect(dialog.getByRole('alert')).toContainText('Ihr Feedback ist noch nicht gesendet.');
    await dialog.getByRole('button', { name: 'Verwerfen und schließen' }).click();
    await expect(dialog).toHaveCount(0);
    await expect.poll(() => serverNotice(s.api)).toBe('jahresgruss-2026');
    await s.context.close();
  });
});
