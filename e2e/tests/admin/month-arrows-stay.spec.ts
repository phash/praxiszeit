import type { Page } from '@playwright/test';
import { test, expect } from '../../fixtures/base.fixture';
import { formatDate, weekdayFromNow } from '../../helpers/date.helper';

// Nachtrag zu Meldung 6: Beim Blättern bleiben die Pfeile stehen. Im Monatsjournal der
// Verwaltung schob die Anerkennen-Gruppe (nur in Monaten mit nicht angerechneter
// Zeit) die Monatsauswahl auf breiten Fenstern nach links; ein zweiter Klick an
// derselben Stelle traf dann „Alle nicht angerechneten auswählen“.
//
// jsdom misst kein Layout — deshalb hier im echten Browser. Bildlaufleiste
// sichtbar wie unter Windows: headless blendet sie sonst aus, und ihr Kommen und
// Gehen (Tabelle weg beim Laden) würde nicht mitgemessen.
test.use({ launchOptions: { ignoreDefaultArgs: ['--hide-scrollbars'] } });

const MORNING = { blocks: [{ start: '08:00', end: '12:00' }], pause_minutes: 0 };

function firstOfMonth(offset: number): Date {
  const d = new Date();
  return new Date(d.getFullYear(), d.getMonth() + offset, 1);
}

/** Buchbarer Werktag um die Mitte des Vormonats. */
function workdayInPreviousMonth(): string {
  const now = new Date();
  const target = new Date(now.getFullYear(), now.getMonth() - 1, 10, 12);
  const midday = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 12);
  return weekdayFromNow(Math.round((target.getTime() - midday.getTime()) / 86_400_000));
}

/** Zeichnet die Lage des Knopfs in JEDEM Bild auf, also auch während des Ladens. */
async function recordPosition(page: Page, label: string): Promise<void> {
  await page.evaluate((name) => {
    const w = window as unknown as { __arrow: Set<string> };
    w.__arrow = new Set();
    const tick = () => {
      const r = document.querySelector(`main [aria-label="${name}"]`)?.getBoundingClientRect();
      w.__arrow.add(r ? `${Math.round(r.left)}/${Math.round(r.top)}` : 'fehlt');
      requestAnimationFrame(tick);
    };
    tick();
  }, label);
}

const recordedPositions = (page: Page): Promise<string[]> =>
  page.evaluate(() => [...(window as unknown as { __arrow: Set<string> }).__arrow]);

test.describe('Monats- und Wochenauswahl: Pfeile bleiben beim Blättern stehen', () => {
  for (const viewport of [{ width: 1536, height: 730 }, { width: 390, height: 844 }]) {
    test(`Monatsjournal der Verwaltung, ${viewport.width} px: mit und ohne Anerkennen-Gruppe`, async ({
      adminPage, createUser, createTimeEntry,
    }) => {
      const unique = `${Date.now()}${Math.floor(Math.random() * 1000)}`;
      const user = await createUser({
        username: `e2e_pfeile_${unique}`,
        password: 'Probelauf2026!',
        first_name: 'Pfeile',
        last_name: `Stehen${unique}`,
        role: 'employee',
        weekly_hours: 20,
        work_days_per_week: 5,
        vacation_days: 30,
        track_hours: true,
        first_work_day: formatDate(firstOfMonth(-3)),
        work_blocks: [MORNING, MORNING, MORNING, MORNING, MORNING],
      });
      // Nur der Vormonat hat nicht angerechnete Zeit (07–08 und 12–13 Uhr).
      await createTimeEntry(user.id, {
        date: workdayInPreviousMonth(), start_time: '07:00', end_time: '13:00', break_minutes: 0,
      });

      await adminPage.setViewportSize(viewport);
      // Antwort verzögern, damit der Ladezustand sicher gezeichnet und mitgemessen wird.
      await adminPage.route(/\/api\/admin\/users\/[^/]+\/journal\?/, async (route) => {
        await new Promise((resolve) => setTimeout(resolve, 300));
        await route.continue();
      });
      const loaded = (offset: number) => {
        const d = firstOfMonth(offset);
        return adminPage.waitForResponse((r) =>
          r.url().includes(`/journal?year=${d.getFullYear()}&month=${d.getMonth() + 1}&`) && r.ok());
      };

      const current = loaded(0);
      await adminPage.goto(`/admin/users/${user.id}/journal`);
      await current;
      const main = adminPage.locator('main');
      // Name geladen: vorher ändert er noch die Aufteilung der Leiste.
      await expect(main.getByRole('heading', { name: `Stehen${unique}` })).toBeVisible({ timeout: 10_000 });
      await expect(main.locator('tbody tr').first()).toBeVisible({ timeout: 10_000 });

      const group = main.getByRole('button', { name: 'Alle nicht angerechneten auswählen' });
      await expect(group).toHaveCount(0);
      const box = await main.getByRole('button', { name: 'Vorheriger Monat' }).boundingBox();
      if (!box) throw new Error('Pfeil „Vorheriger Monat“ ist nicht sichtbar');
      const start = `${Math.round(box.x)}/${Math.round(box.y)}`;
      await recordPosition(adminPage, 'Vorheriger Monat');

      // Mauszeiger bleibt liegen: erster Klick → Vormonat, dort erscheint die Gruppe.
      await adminPage.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
      const previous = loaded(-1);
      await adminPage.mouse.down();
      await adminPage.mouse.up();
      await previous;
      await expect(group).toBeVisible({ timeout: 10_000 });
      expect(await recordedPositions(adminPage)).toEqual([start]);

      // Zweiter Klick an derselben Stelle blättert weiter, statt Einträge auszuwählen.
      const beforePrevious = loaded(-2);
      await adminPage.mouse.down();
      await adminPage.mouse.up();
      await beforePrevious;
      await expect(main.locator('tbody tr').first()).toBeVisible({ timeout: 10_000 });
      await expect(group).toHaveCount(0);

      expect(await recordedPositions(adminPage)).toEqual([start]);
    });
  }

  test('Admin-Dashboard, Wochenansicht am Handy: Auswahl passt in die Breite, Pfeile halten die Spalte', async ({ adminPage }) => {
    await adminPage.setViewportSize({ width: 390, height: 844 });
    await adminPage.goto('/admin');
    const main = adminPage.locator('main');
    await main.getByRole('group', { name: 'Zeitraum-Ansicht' }).getByRole('button', { name: 'Woche', exact: true }).click();

    const previous = main.getByRole('button', { name: 'Vorherige Woche' });
    const columns = new Set<string>();
    // Sechs Wochen: darunter ist immer eine mit langer Beschriftung (Monatswechsel).
    for (let week = 0; week < 6; week += 1) {
      // Beide Pfeile im selben Bild messen: Die Kacheln darüber ändern beim Laden ihre Höhe.
      const [left, right] = await previous.evaluate((button, name) => {
        const other = document.querySelector(`main [aria-label="${name}"]`);
        if (!other) throw new Error('Wochenauswahl ist nicht sichtbar');
        return [button, other].map((el) => el.getBoundingClientRect().toJSON() as DOMRect);
      }, 'Nächste Woche');
      expect(right.x + right.width).toBeLessThanOrEqual(390);
      expect(Math.round(left.y)).toBe(Math.round(right.y));
      columns.add(`${Math.round(left.x)}/${Math.round(right.x)}/${Math.round(left.height)}`);
      await previous.click();
      const heute = main.getByRole('button', { name: 'Heute' });
      await expect(heute).toBeVisible();
      const today = await heute.boundingBox();
      expect((today?.x ?? 0) + (today?.width ?? 0)).toBeLessThanOrEqual(390);
    }
    expect([...columns]).toHaveLength(1);
  });
});
