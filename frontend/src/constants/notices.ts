/**
 * Einmalige Hinweise für Verwaltungskonten (Migration 082, `users.last_seen_notice`).
 *
 * Der Schlüssel muss in `backend/app/core/notices.py::KNOWN_NOTICE_KEYS` stehen
 * (sonst 422 bei `POST /api/auth/notice/seen`). Ob ein Hinweis gesehen wurde,
 * entscheidet allein der Server (`/auth/me`), nie localStorage.
 */
export const YEAR_GREETING_NOTICE_KEY = 'jahresgruss-2026';

/** Letzter Tag (Ortszeit, einschließlich), an dem der Jahresgruß noch erscheint. */
export const YEAR_GREETING_LAST_DAY = '2027-02-28';

/** Ab diesem Tag (Ortszeit) lautet der Text „Der Jahreswechsel ist geschafft“. */
export const YEAR_GREETING_NEW_YEAR_FROM = '2027-01-01';

/** Spendenlink — einzige Quelle (Seitenleiste und Jahresgruß). */
export const DONATION_URL = 'https://paypal.me/mroedig';

/** Öffentliche Kontaktseite der Homepage (Wünsche, Fragen). */
export const HOMEPAGE_CONTACT_URL = 'https://praxiszeit.mr-development.de/kontakt';
export const HOMEPAGE_LABEL = 'praxiszeit.mr-development.de';

function localIsoDate(now: Date): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${p(now.getMonth() + 1)}-${p(now.getDate())}`;
}

/** Erscheint der Jahresgruß an diesem Tag überhaupt noch? */
export function isYearGreetingActive(now: Date = new Date()): boolean {
  return localIsoDate(now) <= YEAR_GREETING_LAST_DAY;
}

/** Schon im neuen Jahr (Text „Der Jahreswechsel ist geschafft“)? */
export function isYearGreetingNewYear(now: Date = new Date()): boolean {
  return localIsoDate(now) >= YEAR_GREETING_NEW_YEAR_FROM;
}
