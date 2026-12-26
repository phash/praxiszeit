# PraxisZeit — Installation mit Docker

Empfohlene Methode für Server mit Docker. Es gibt zwei Wege, an die nötigen
Dateien (inkl. `docker-compose.yml`) zu kommen:

| Weg | Für wen | Quelle |
|-----|---------|--------|
| **A) Docker-Bundle** | Kunden ohne Git | `praxiszeit-X.Y.Z-docker.tar.gz` (GitHub-Release-Asset) |
| **B) Aus dem Quellcode** | Entwickler / Updates per `git pull` | `git clone https://github.com/phash/praxiszeit` |

> Die Native-Pakete (`praxiszeit-X.Y.Z-linux-x64.tar.gz` etc.) enthalten **kein**
> `docker-compose.yml` — sie sind für die Installation ohne Docker gedacht
> (siehe [INSTALL-NATIVE.md](INSTALL-NATIVE.md)). Für Docker eines der beiden
> oben genannten Bundles verwenden.

---

## Voraussetzungen

- Docker Engine 24+ und Docker Compose v2 (`docker compose version`)
- Ausgehender Internetzugang beim ersten `up` (Base-Images, pip/npm-Build)

---

## Weg A — Docker-Bundle

```bash
# 1. Bundle entpacken (enthält einen Top-Level-Ordner praxiszeit-<version>/)
tar xzf praxiszeit-<version>-docker.tar.gz
cd praxiszeit-<version>      # z. B. praxiszeit-1.10.3

# 2. Secrets erzeugen (.env mit Zufallswerten + komplexem Admin-Passwort)
bash generate-secrets.sh
#    -> gibt Benutzername (admin) und initiales Admin-Passwort aus. Notieren!
#    -> schreibt COMPOSE_PROJECT_NAME=praxiszeit in die .env: die Volumes heißen
#       damit unabhängig vom Ordnernamen praxiszeit_postgres_data usw.

# 3a. Schneller HTTP-Test (nur lokal/intern, KEINE externe Exposition):
#     in .env ENVIRONMENT=development und COOKIE_SECURE=false setzen, dann:
docker compose up -d --build
#     -> http://<server-ip>

# 3b. Produktiv mit HTTPS (empfohlen):
bash ssl/generate-cert.sh          # selbstsigniertes Zertifikat (oder eigenes ablegen)
docker compose -f docker-compose.yml -f docker-compose.ssl.yml up -d --build
#     -> https://<server-ip>
```

---

## Weg B — Aus dem Quellcode

```bash
git clone https://github.com/phash/praxiszeit.git
cd praxiszeit

bash tools/docker/generate-secrets.sh   # schreibt ./.env

# HTTPS (empfohlen)
bash ssl/generate-cert.sh
docker compose -f docker-compose.yml -f docker-compose.ssl.yml up -d --build
```

Updates: `git pull && docker compose pull db && docker compose build --pull && docker compose up -d`
(bei aktivem SSL-Overlay beide `-f`-Dateien angeben). `pull db` holt den neuesten
PostgreSQL-18-Patchstand — `up` allein nimmt das bereits vorhandene Image;
`build --pull` baut Backend und Frontend neu. Ihre Basis-Images (`python`, `node`, `nginx`) sind wie Prometheus und Grafana per Digest festgelegt (`backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`; Lieferkette): ihre Debian-/Alpine-Sicherheitsupdates kommen mit einer PraxisZeit-Version, die den Digest bewusst anhebt. Die Python-Pakete des Backends kommen nur aus `backend/requirements.lock` (Prüfsummen, `--require-hashes`).

---

## HTTP vs. HTTPS

- **HTTP** (`docker compose up -d`): Frontend auf Port **80**. Nur für interne
  Tests. Bei `ENVIRONMENT=production` muss `COOKIE_SECURE=false` gesetzt werden,
  sonst sendet der Browser das Refresh-Cookie über HTTP nicht und der Login
  schlägt nach 30 Minuten fehl.
- **HTTPS** (`-f docker-compose.ssl.yml`): Frontend zusätzlich auf Port **443**,
  `COOKIE_SECURE` bleibt auf `true` (Default). Empfohlen für jeden echten
  Einsatz. Bei eigener Domain `SERVER_DOMAIN` in `.env` setzen und
  `CORS_ORIGINS` anpassen.

---

## .env — wichtige Werte

`generate-secrets.sh` setzt zufällig: `SECRET_KEY`, `POSTGRES_PASSWORD`,
`APP_DB_PASSWORD`, `GRAFANA_ADMIN_PASSWORD`, ein komplexes `ADMIN_PASSWORD` und
`ENVIRONMENT=production`. Manuell anpassen:

| Variable | Bedeutung |
|----------|-----------|
| `CORS_ORIGINS` | Erlaubte Origins (eigene Domain statt `localhost`) |
| `ADMIN_USERNAME` / `ADMIN_EMAIL` | Initialer Admin (wird angelegt, solange es kein Admin-Konto gibt; eine E-Mail-Adresse ohne gültiges Format wird nicht übernommen und kann im Profil nachgetragen werden, interne Adressen wie `admin@praxis.local` sind erlaubt) |
| `REFRESH_TOKEN_IDLE_HOURS` | Automatische Abmeldung nach so vielen Stunden ohne Nutzung (Vorgabe 12); spätestens nach `REFRESH_TOKEN_EXPIRE_DAYS` (Vorgabe 7) ab Anmeldung |
| `PRACTICE_NAME` / `PRACTICE_ADDRESS` | Erscheint u.a. in Excel-Exporten (DSGVO); `PRACTICE_NAME` auch in der Kopfzeile des Schichtplan-Aushangs (PDF) |
| `HOLIDAY_STATE` | Bundesland für Feiertage (z.B. `Bayern`) |
| `FEEDBACK_REPORT_KEY` | Optional: Meldeschlüssel für „Problem melden“ (Protokoll mrd-report-1); leer = bisheriger Meldeweg. Erscheint nie in Logs, Vorschau oder gespeicherten Meldungen |
| `FEEDBACK_REPORT_BASE_URL` | Optional, Standard `https://report.mr-development.de`; erlaubt ist nur dieser Host oder `https://praxiszeit.mr-development.de` |

Das initiale Admin-Passwort **nach dem ersten Login** in der Benutzerverwaltung
ändern.

---

## Dienste & Ports

| Dienst | Port | Zweck |
|--------|------|-------|
| frontend (nginx) | 80 (+443 mit SSL) | Web-UI + Reverse-Proxy auf das Backend |
| backend (FastAPI) | intern 8000 | API |
| db (PostgreSQL 18) | intern 5432 | Datenbank (Volume `postgres_data`) |
| prometheus | `127.0.0.1:9090` | Metriken (nur lokal) |
| grafana | unter `/grafana/` | Dashboards (Passwort = `GRAFANA_ADMIN_PASSWORD`) |

**Ausgehend** (optional, nur für „Problem melden“ und Updates): HTTPS zu
`report.mr-development.de:443` (Meldungen), ersatzweise
`praxiszeit.mr-development.de:443`; für Updates `updates.mr-development.de:443`. Ohne diese Freigabe lässt sich eine Meldung
nur „Als Datei speichern“. Nach einer Änderung an `.env`:
`docker compose up -d backend`.

Monitoring (Prometheus/Grafana) läuft mit — wer es nicht braucht, kann
`docker compose stop prometheus grafana` ausführen.

**Hinter einem eigenen Reverse-Proxy auf dem Host** (Caddy, Traefik, nginx):
Der Container sieht dann alle Anfragen von der Gateway-Adresse des
Docker-Netzes. Alle Rechner teilen sich eine Adresse, und die Anmelde-Sperre
„5 Fehlversuche je Rechner“ trifft alle Rechner zugleich. Damit sie je Rechner
greift, muss der Proxy die echte Adresse weiterreichen (`X-Forwarded-For`) und
`frontend/nginx.conf` sie übernehmen: die vorbereiteten Zeilen
`set_real_ip_from <proxy-netz>;` und `real_ip_header X-Forwarded-For;`
einkommentieren (nur das Netz des Proxys eintragen, nie `0.0.0.0/0`, sonst kann
jeder seine Adresse fälschen) und das Frontend neu bauen. Browser, in denen sich
ein Konto schon einmal angemeldet hat, sperrt die Anmelde-Sperre seit 1.23.0
ohnehin nicht mehr aus.

---

## Verwaltung

```bash
docker compose ps                 # Status
docker compose logs -f backend    # Backend-Logs
docker compose down               # Stoppen (Daten bleiben im Volume)
docker compose pull && docker compose build --pull && docker compose up -d   # Update im selben Ordner (Weg B: nach git pull)
```

**Update mit neuem Bundle (Weg A):** Das neue Paket entpackt in einen **neuen**
Ordner. Ohne `COMPOSE_PROJECT_NAME` in der `.env` leitet Docker Compose den
Projektnamen — und damit das Volume `<projekt>_postgres_data` — aus dem
Ordnernamen ab: Der neue Ordner liefe gegen eine **neue, leere Datenbank**, der
alte Stack hielte weiter Port 80. Deshalb: im alten Ordner den Projektnamen
ermitteln (`docker compose config | sed -n 's/^name: //p'`) und mit
`docker compose down` (**ohne** `-v`) anhalten, im neuen Ordner die `.env`
übernehmen, `COMPOSE_PROJECT_NAME=<alter Projektname>` eintragen (falls noch
nicht vorhanden), dann `pull db`, `build --pull`, `up -d`. Kopierfertiger Ablauf
mit Prüfung und Rückweg: [UPDATE.md, Abschnitt 2a](UPDATE.md#2a-mit-docker-paket-tarballzip-ohne-git).

---

## Backup (gesetzliche Aufbewahrung, §16 ArbZG)

Die Zeitdaten liegen im Docker-Volume `postgres_data`. **Vor jedem `docker
compose down -v` und vor Updates** sichern.

**Am einfachsten:** in der App unter **Admin → Datensicherung** — manuell auslösen
oder einen täglichen Zeitplan + Aufbewahrung konfigurieren. Die Sicherungen landen
im Volume `praxiszeit_backups` und lassen sich dort herunterladen.

**Kommandozeile:** das geprüfte Script neben der `docker-compose.yml` (im
git-Checkout `bash tools/docker/backup.sh`):

```bash
bash backup.sh                    # -> ./backups/praxiszeit_<ts>.sql.gz (signiert)
bash restore.sh backups/praxiszeit_<ts>.sql.gz
```

Ab 1.23.0 tragen die Sicherungen eine Signatur, und `restore.sh` spielt nur
signierte Sicherungen ohne Weiteres ein. Ein von Hand gezogenes
`pg_dump | gzip` oder eine Sicherung von 1.22.0 oder älter ist unsigniert und geht
nur mit `--force-unverified` (dann ungeprüft als Datenbank-Superuser — nur Dateien
der eigenen Installation). Restore + Details: [BACKUP.md](BACKUP.md#signatur-der-sicherungen).

§16 ArbZG verlangt eine Aufbewahrung von mindestens 2 Jahren. Die Volumes
`postgres_data` + `praxiszeit_backups` daher **niemals ungesichert löschen**.

---

## Fehlerbehebung

| Problem | Lösung |
|---------|--------|
| Login bricht nach 30 Min ab (HTTP) | `COOKIE_SECURE=false` setzen **oder** auf HTTPS umstellen |
| `APP_DB_PASSWORD is missing` | `generate-secrets.sh` ausführen / `.env` prüfen |
| Backend startet nicht (production) | Schwaches `ADMIN_PASSWORD` → von `generate-secrets.sh` setzen lassen |
| Backend startet nicht: „SECRET_KEY is still the placeholder“ | `SECRET_KEY` steht noch auf dem Vorlagenwert `<…>` → `python3 -c "import secrets; print(secrets.token_hex(64))"` eintragen (alle Sitzungen werden abgemeldet) |
| Backend startet nicht: „ADMIN_PASSWORD is still the placeholder“ | Erststart ohne Admin-Konto mit Vorlagenwert → echtes Passwort eintragen (gilt in jeder Umgebung, seit 1.20.3) |
| 502 auf `/grafana/` | Grafana-Container läuft nicht (`docker compose up -d grafana`) |
| Port 80/443 belegt | Anderen Host-Port mappen oder Konflikt auflösen |
