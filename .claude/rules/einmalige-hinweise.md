---
paths:
  - "backend/app/core/notices.py"
  - "backend/app/routers/auth.py"
  - "frontend/src/constants/notices.ts"
  - "frontend/src/utils/yearGreetingSession.ts"
  - "frontend/src/components/{YearGreeting,Layout}*"
  - "e2e/**"
---

# Einmalige Hinweise für die Verwaltung (Jahresgruß, Migration 082)

- **`users.last_seen_notice` (`varchar(40)`, NULL) = zuletzt gesehener Hinweis-Schlüssel**, gesetzt nur über `POST /api/auth/notice/seen` `{key}` (nur Admin, eigene Person, nie unter „Login als“ → 403; Schlüssel aus `app/core/notices.py::KNOWN_NOTICE_KEYS`, sonst 422). Feld in `UserResponse`/Datenauszügen, nie in `UserListResponse`/Kollegen-Feeds, nie im Browser gespeichert (`authStore` nimmt es aus). Frontend-Zwilling `constants/notices.ts` (Schlüssel `jahresgruss-2026`, letzter Tag 28.02.2027, Neujahrstext ab 01.01.2027, `DONATION_URL` an EINER Stelle). `YearGreetingModal` erscheint nur für Admins, nach geladenem `/auth/me` + `/system/info`, nie in derselben Ladung wie die Willkommens-Tour; Sitzungsstand modulweit (`utils/yearGreetingSession.ts`, Layout wird je Route neu eingehängt). Senden nur über `previewReport`/`sendReport` (`kind: 'feedback'`, ohne Protokoll; gesendet wird genau die Vorschau). **E2E/Handbuch:** jede Admin-Anmeldung quittiert über `ApiHelper.dismissOneTimeNotices()`, der Handbuch-Seed setzt das Feld — neue Specs mit eigenem Admin-Login ziehen das mit, sonst blockiert das Fenster. Neuer Hinweis = neuer Schlüssel in beiden Listen, Text mit Ablaufdatum.
