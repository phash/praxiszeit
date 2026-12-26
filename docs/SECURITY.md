# Security Policy

## Unterstützte Versionen

Sicherheitsupdates erscheinen ausschließlich für die jeweils aktuelle
Minor-Linie. Ältere Linien erhalten keine Backports — bitte auf die neueste
Version aktualisieren.

| Version | Unterstützt        |
| ------- | ------------------ |
| 1.29.x  | :white_check_mark: |
| < 1.29  | :x:                |

## Sicherheitslücke melden

Bitte Schwachstellen **nicht** über öffentliche GitHub-Issues melden, sondern
einen der folgenden vertraulichen Wege nutzen:

- **GitHub Security Advisories:** „Report a vulnerability" unter
  <https://github.com/phash/praxiszeit/security/advisories/new>
- **E-Mail:** m.roedig@gmail.com (gerne mit „PraxisZeit Security" im Betreff)

Bitte beschreibe die Lücke, betroffene Version/Komponente und – wenn möglich –
einen Reproduktionsweg. Eine erste Rückmeldung erfolgt in der Regel innerhalb
weniger Werktage; nach Bestätigung wird zeitnah ein Fix bereitgestellt und die
gemeldete Person (auf Wunsch) in der Release-Notiz genannt.

## API-Konvention: 404 statt 403 bei fremden Ressourcen (#120)

Greift ein Nutzer auf eine Ressource zu, die zwar in seinem Tenant existiert,
aber **einem anderen Nutzer gehört** (Owner-Check schlägt fehl), antwortet die
API mit **404 „nicht gefunden"** — nicht mit 403 — und mit **derselben Meldung**
wie bei einer unbekannten ID. So verrät der Response-Code nicht die Existenz
einer fremden Ressourcen-ID im eigenen Tenant (kein Enumeration-Oracle, RFC-7235-
konform; konsistent mit den Admin-Endpoints, die foreign-Tenant ebenfalls 404
geben). Betrifft die Owner-Checks in `vacation_requests.py`, `absences.py` und
`change_requests.py`.

**Weiterhin 403** (kein Existenz-Leak) bei reinen **Rollen-/Rechte-Checks**, die
keine konkrete fremde Ressource referenzieren — z. B. ein Nicht-Admin, der über
einen Query-Parameter fremde Daten filtern oder eine Ressource für einen anderen
Nutzer anlegen will (`require_admin`, `absences.py`-`user_id`-Filter/-Anlage).

## Sitzungen (Audit 2026-12)

- Access-Token 30 Minuten (`ACCESS_TOKEN_EXPIRE_MINUTES`), danach holt das
  Frontend über `POST /api/auth/refresh` ein neues.
- Das Refresh-Cookie (`HttpOnly`, Pfad `/api/auth/refresh`, `SameSite=lax`,
  `Secure` bei `COOKIE_SECURE=true`) wird **bei jedem Refresh neu ausgestellt**. Es läuft nach
  `REFRESH_TOKEN_IDLE_HOURS` (Vorgabe 12) ohne Refresh ab — Leerlaufgrenze, etwa
  wenn am gemeinsam genutzten Praxis-PC niemand abmeldet — und nie später als
  `REFRESH_TOKEN_EXPIRE_DAYS` (Vorgabe 7) nach der Anmeldung (absolute Grenze,
  im Token als Anmeldezeitpunkt mitgeführt).
- Leerlauf heißt: keine Nutzeraktion. Abfragen des Frontends ohne Nutzeraktion
  (Zähler und Stempelstatus im Minutentakt, Neuladen bei Rückkehr in den Tab
  oder bei Fensterfokus) laufen als Hintergrundabfrage (`BACKGROUND_REQUEST` in
  `frontend/src/api/client.ts`): ein 401 darauf löst keinen Refresh aus, die
  Abfragen pausieren bis zur nächsten Aktion. Eine offen stehende Seite
  verlängert die Sitzung damit nicht mehr; nach Ablauf der Leerlaufgrenze führt
  der nächste Klick zur Anmeldung. Ein vollständiges Neuladen der Seite (F5,
  Kiosk-Neuladen) holt wie eine Aktion ein neues Token.
- Bewusst ohne Serverzustand: ein älteres, noch nicht abgelaufenes Cookie
  derselben Anmeldung bleibt bis zu seinem eigenen Ablauf nutzbar (mehrere
  Browser-Tabs). Eine Wiederverwendungserkennung gibt es nicht; Abmelden,
  Passwortwechsel, 2FA-Ein- und -Ausschalten und Deaktivieren entwerten alle
  Sitzungen (`token_version`).

## Passwortregel (Audit 2026-12)

Eine Regel für alle Wege, die ein Passwort setzen (`app/core/password_policy.py`):
mindestens 10 Zeichen, Groß- und Kleinbuchstabe, Ziffer, höchstens 128
Zeichen, kein gängiges Passwort (eingebettete Liste aus SecLists, MIT-Lizenz)
und kein naheliegendes Wort (Praxis, Monate, Jahreszeiten, Wochentage, Name,
Benutzername, E-Mail, Praxisname). Name, Benutzername, E-Mail und Praxisname
zählen ab vier Zeichen auch als Teil des Passworts („Petra-Schulz-77“).
Verglichen wird in Unicode-Normalform (NFKC); gehasht wird das Passwort wie
eingegeben. Geprüft wird nur beim Setzen; bestehende Passwörter bleiben gültig.
Für das Start-Konto aus der Konfiguration (`[admin] password` bzw.
`ADMIN_PASSWORD`) gibt es beim ersten Anlegen nur einen Hinweis im Protokoll.

## Eingabeprüfung (Audit 2026-12)

`app/core/input_guard.py` beantwortet NUL-Zeichen, nicht-endliche Zahlen
(`NaN`, `Infinity`) und Datumswerte außerhalb 01.01.1900–31.12.2100 an allen
API-Routen mit 422, ebenso einzelne UTF-16-Surrogate (in jeder Zeichenkette des
Rumpfs, gleich in welcher Kodierung). Die Datumsgrenze gilt für Felder und
Parameter mit Datumsnamen; Freitext und Suche („0815-12“) bleiben frei.
Validierungsfehler (422) spiegeln die Eingabe nicht zurück und tragen kein
„Value error, “-Präfix. Der XLS-Import meldet ungültige Zeitzellen mit
Zeilennummer (400) und nimmt höchstens 1000 Zeiteinträge je Datei.

## Browser-Cache (Audit 2026-12)

Antworten unter `/api/` tragen `Cache-Control: no-store` (gesetzt im Backend,
Docker und nativ; nginx reicht den Kopf durch). Personendaten und Exporte
bleiben so nicht im Browser-Cache eines gemeinsam genutzten Praxis-PCs. Eine
Route mit eigenem `Cache-Control` behält ihren Wert.
