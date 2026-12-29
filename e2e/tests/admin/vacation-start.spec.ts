import { test, expect } from '../../fixtures/base.fixture';

/**
 * Urlaub vor dem Start von PraxisZeit (1.30.1): Wer mitten im Jahr angelegt
 * wird, erscheint im Hinweis der Verwaltung, bis die Tage eingetragen sind.
 *
 * Andere Specs legen gleichzeitig Personen an — geprüft wird nur die eigene
 * Zeile, gespeichert wird nur die geänderte.
 */
test.describe('Urlaub vor dem Start', () => {
  test('Verwaltung trägt die Tage im Dialog nach, der Resturlaub sinkt', async ({ adminPage, adminApi, createUser }) => {
    // Gefragt wird erst, wer mehr als 31 Tage nach dem Jahresbeginn angelegt
    // wurde: im Januar und Februar nimmt der Test deshalb das Vorjahr.
    const now = new Date();
    const year = now.getMonth() >= 2 ? now.getFullYear() : now.getFullYear() - 1;
    const unique = `${Date.now()}${Math.floor(Math.random() * 1000)}`;
    const lastName = `Startjahr${unique}`;
    const user = await createUser({
      username: `e2e_start_${unique}`,
      password: 'Probelauf2026!',
      first_name: 'Petra',
      last_name: lastName,
      role: 'employee',
      weekly_hours: 40,
      work_days_per_week: 5,
      vacation_days: 30,
      track_hours: true,
      first_work_day: `${year}-01-01`,
    });
    const row = async () =>
      ((await adminApi.get(`/admin/vacation-start/${year}`)).rows as
        { user_id: string; needs_check: boolean; taken_before_days: number | null; remaining_days: number }[])
        .find((r) => r.user_id === user.id);
    expect(await row()).toMatchObject({ needs_check: true, taken_before_days: null });

    await adminPage.goto('/admin');
    const notice = adminPage.getByRole('region', { name: 'PraxisZeit kennt den Urlaub vor dem Start nicht' });
    // Bei zwei offenen Jahren trägt jeder Knopf sein Jahr.
    await notice.getByRole('button', { name: new RegExp(`^Urlaub (${year} )?nachtragen$`) }).click({ timeout: 10000 });

    const dialog = adminPage.getByRole('dialog', { name: `Urlaub vor dem Start ${year}` });
    await dialog.getByLabel(new RegExp(`^Vor dem Start genommen \\(Tage\\): .*${lastName}`)).fill('12,5');
    await expect(dialog.getByTestId(`vacation-start-rest-${user.id}`)).toHaveText('17,5 Tage');
    await dialog.getByRole('button', { name: 'Speichern' }).click();
    await expect(dialog).toBeHidden({ timeout: 10000 });

    expect(await row()).toMatchObject({ needs_check: false, taken_before_days: 12.5, remaining_days: 17.5 });
  });
});
