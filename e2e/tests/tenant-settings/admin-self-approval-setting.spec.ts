import { ADMIN_PASS } from '../../fixtures/auth.fixture';
import { test, expect } from '../../fixtures/base.fixture';
import { ApiHelper } from '../../helpers/api.helper';
import { previousWeekday } from '../../helpers/date.helper';

// Mandantenweite Einstellung `admin_self_approval_allowed` (Standard: aus) — liegt
// deshalb in tests/tenant-settings/ und stellt den Wert im `finally` zurück.
const SETTING = '/admin/settings/admin_self_approval_allowed';

test('Eigene Anträge von Administratoren: Schalter gibt die Selbstgenehmigung frei', async ({
  adminPage, adminApi, createUser,
}) => {
  await adminApi.put(SETTING, { value: 'false' });

  // Eigenes Admin-Konto als Antragsteller; `adminApi` ist der zweite Admin.
  const username = `e2e_selbst_${Date.now()}`;
  const password = 'Probelauf2026!';
  await createUser({
    username, password, first_name: 'Petra', last_name: 'Schulz', role: 'admin',
    weekly_hours: 40, work_days_per_week: 5, vacation_days: 30, track_hours: true,
    current_password: ADMIN_PASS,
  });
  const petra = new ApiHelper();
  await petra.login(username, password);

  try {
    const request = await petra.post('/change-requests', {
      request_type: 'create',
      proposed_date: previousWeekday(),
      proposed_start_time: '09:00',
      proposed_end_time: '12:00',
      proposed_break_minutes: 0,
      reason: 'E2E eigener Antrag',
    });
    const approve = () => petra.postRaw(`/admin/change-requests/${request.id}/review`, { action: 'approve' });

    const blocked = await approve();
    expect(blocked.status).toBe(403);
    expect((await blocked.json()).detail).toContain('Zeiterfassung → „Journal“');

    await adminPage.goto('/admin/settings');
    const toggle = adminPage.getByRole('switch', { name: 'Administratoren dürfen eigene Anträge selbst genehmigen' });
    await expect(toggle).toHaveAttribute('aria-checked', 'false', { timeout: 15_000 });
    await toggle.click();
    const saved = adminPage.waitForResponse((r) => r.url().includes(SETTING) && r.request().method() === 'PUT');
    await adminPage.locator('main div.bg-white', { has: toggle }).last()
      .getByRole('button', { name: 'Speichern' }).click();
    expect((await saved).status()).toBe(200);

    expect((await approve()).status).toBe(200);
  } finally {
    await adminApi.put(SETTING, { value: 'false' });
  }
});
