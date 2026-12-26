import { test, expect } from '../../fixtures/base.fixture';
import { today } from '../../helpers/date.helper';

// R2-D-01 (Entscheidung 2026-12-25): Urlaubsanspruch unter dem gesetzlichen
// Mindesturlaub → nur ein Hinweis an die Verwaltung mit „Urlaub ergänzen“.
// Person mit Austritt am 31.08. des laufenden Jahres nach erfüllter Wartezeit und
// 20 Tagen Vertrag: PraxisZeit rechnet 13,3 Tage (anteilig), das Gesetz verlangt
// den vollen Jahresurlaub (20). Das nächste Jahr liegt nach dem Austritt, also
// genau ein Hinweis. Eigene Person je Lauf, Aufräumen über `createUser`.
test.describe('Mindesturlaub-Hinweis (R2-D-01)', () => {
  test('Hinweis → Urlaub ergänzen → Hinweis weg, Urlaubskonto 20 Tage', async ({ adminPage, adminApi, createUser }) => {
    const year = today().slice(0, 4);
    const unique = `${Date.now()}${Math.floor(Math.random() * 1000)}`;
    const user = await createUser({
      username: `e2e_mindesturlaub_${unique}`,
      password: 'Probelauf2026!',
      first_name: 'Mindest',
      last_name: `Urlaub${unique}`,
      role: 'employee',
      weekly_hours: 40,
      work_days_per_week: 5,
      vacation_days: 20,
      track_hours: true,
      first_work_day: `${Number(year) - 3}-01-01`,
      last_work_day: `${year}-08-31`,
    });
    const name = `Mindest ${user.last_name}`;

    // Die Regel liegt im Backend: Werte kommen aus der Übersicht.
    const overview: any[] = await adminApi.get('/admin/users-overview');
    const row = overview.find((r) => r.user_id === user.id);
    expect(row.vacation_minimum_warnings).toHaveLength(1);
    expect(row.vacation_minimum_warnings[0]).toMatchObject({
      year: Number(year), entered_days: 13.3, statutory_days: 20, missing_days: 6.7,
    });

    await adminPage.goto('/admin/users');
    await expect(adminPage.getByRole('heading', { name: 'Benutzerverwaltung' })).toBeVisible();
    const banner = adminPage.getByTestId('vacation-minimum-banner');
    const item = banner.getByRole('listitem').filter({ hasText: user.last_name });
    await expect(item).toContainText('es fehlen 6,7 Tage', { timeout: 10000 });
    await expect(item).toContainText('Austritt nach dem 30.06. nach erfüllter Wartezeit');
    await expect(item).toContainText('ohne Rechtsberatung');

    await item.getByRole('button', { name: `Urlaub ergänzen ${year}: ${name}` }).click();
    const dialog = adminPage.getByRole('dialog', { name: `Urlaub ergänzen ${year}: ${name}` });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByLabel(`Zusätzliche Urlaubstage für ${year}`)).toHaveValue('6.7');
    await dialog.getByRole('button', { name: 'Urlaub ergänzen', exact: true }).click();
    await expect(dialog).toBeHidden({ timeout: 10000 });

    await expect(banner.getByRole('listitem').filter({ hasText: user.last_name })).toHaveCount(0, { timeout: 10000 });
    const after: any[] = await adminApi.get('/admin/users-overview');
    const rowAfter = after.find((r) => r.user_id === user.id);
    expect(rowAfter.vacation_minimum_warnings).toEqual([]);
    expect(rowAfter.vacation.budget_days).toBe(20);

    // Ergänzung genau für dieses Jahr gespeichert
    const supplements: any[] = await adminApi.get(`/admin/users/${user.id}/vacation-supplements`);
    expect(supplements).toEqual([expect.objectContaining({ year: Number(year), days: 6.7 })]);
  });
});
