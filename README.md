# PraxisZeit - Zeiterfassungssystem

Webbasierte Arbeitszeiterfassung für Arzt-, Zahnarzt- und Therapiepraxen – nach Arbeitszeitgesetz, DSGVO-freundlich auf dem eigenen Praxis-Rechner (Windows, Linux, Docker).
Installierbar als **Progressive Web App (PWA)** auf Smartphone und Desktop.

**Website, Download und Anleitungen:** [praxiszeit.mr-development.de](https://praxiszeit.mr-development.de) · [Download](https://praxiszeit.mr-development.de/download) · [Handbuch für die Praxisverwaltung](https://praxiszeit.mr-development.de/anleitung/handbuch-admin) · [So rechnet PraxisZeit](https://praxiszeit.mr-development.de/anleitung/berechnungen) · [Ratgeber Arbeitszeiterfassung](https://praxiszeit.mr-development.de/ratgeber)

## Features

### Für Mitarbeiter
- ✅ **Stempeluhr** - Ein-/Ausstempeln direkt auf dem Dashboard
- ✅ **Zeiterfassung** (von–bis mit Pausen)
- ✅ **Dashboard** mit Soll/Ist-Vergleich und Überstundenkonto
- ✅ **Urlaubsverwaltung** (tagebasiert nach Tagesprinzip §3 BUrlG, mit Restanzeige)
- ✅ **Abwesenheiten** (Urlaub, Krankheit, Fortbildung, Überstundenausgleich, Sonstiges)
- ✅ **Abwesenheiten mit Zeiten** (Start-/Endzeit oder "ganzer Tag")
- ✅ **Zeitraum-Erfassung** (mehrere Tage auf einmal)
- ✅ **Profilseite** (Passwort ändern, persönliche Daten)
- ✅ **Änderungsanträge** für vergangene Tage (Arbeitszeit + Abwesenheiten)
- ✅ **Saldo „bis heute"** – Dashboard-Salden bis zum letzten abgeschlossenen Arbeitstag (#313)

### Für Admins
- ✅ **Benutzerverwaltung** mit Rollenverwaltung
- ✅ **Arbeitszeiten-Historie** (Stundenänderungen nachverfolgen)
- ✅ **Individuelle Tagesplanung** (Stunden je Wochentag konfigurierbar)
- ✅ **Arbeitszeit im Wechsel alle N Wochen** (2–12 Wochen, eigene Stunden bzw. Blöcke je Woche; #613)
- ✅ **Hinweis Mindesturlaub** (Ein-/Austrittsjahr, §§ 3–5 BUrlG) mit „Urlaub ergänzen“ — PraxisZeit warnt nur, der Anspruch ändert sich erst durch eingetragene Tage
- ✅ **Minijob / MiLoG-Arbeitszeitkonto** (§2 Abs.2): vereinbarte Monatsarbeitszeit, weiche 50-%-Plausibilität + 12-Monats-Ausgleichsfrist; optionaler Modus **„feste Monatsarbeitszeit"** — festes Monats-Soll statt schwankender Wochenstunden-Summe, mit Feiertags-/Fehltags-Gutschrift (#377)
- ✅ **Urlaubsübersicht** (Budget, Verbrauch, Resturlaub pro MA)
- ✅ **Eigene Abwesenheitsgründe** (Name, Farbe, Grundverhalten als Label-Overlay; #312)
- ✅ **Betriebsferien** – verordnete Schließtage, optional als Urlaub und/oder Überstundenausgleich (#314)
- ✅ **Kalenderfarben** für Abwesenheitskalender (auch je Mitarbeiter setzbar)
- ✅ **Admin-Dashboard** mit Team-Übersicht (umschaltbar Monat ↔ Woche)
- ✅ **Berichte & Export**:
  - Monatsreport (detailliert mit täglichen Einträgen)
  - Jahresreport Classic (kompakte 12-Monats-Übersicht)
  - Jahresreport Detailliert (365 Tage pro MA)
- ✅ **Abwesenheitskalender** für das ganze Team
- ✅ **Änderungsanträge** genehmigen/ablehnen
- ✅ **Fehler-Monitoring** (Backend-Fehler mit Status und GitHub-Integration)
- ✅ **Änderungsprotokoll** (Audit-Log aller Systemaktionen)
- ✅ **ArbZG-Compliance-Reports**: Ruhezeitverstöße (§5), Sonntagsarbeit (§11), Nachtarbeit (§6), Ersatzruhetag-Tracking (§11)

### Schichtplanung (optional, Feature-Flag)
- 🗂️ **Standorte & Arbeitsplätze** sowie wochentagbasierte **Schichtpläne** mit Slots und Mitarbeiter-Zuweisungen
- 📆 **Wochen- und Tagesansicht**, **Schicht auf Wochentage kopieren**, Schichtplan duplizieren
- 🗓️ **KW-/Ganzjahres-Planung** mit Datums-Fenster und **Auto-Generierung** (Greedy-Vorschlag)
- 🎓 **Einweisungs-/Skill-Matrix** (Mitarbeiter ↔ Arbeitsplatz) als weiche Qualifikations-Warnung
- ⚙️ Hinter dem Tenant-Setting `shift_planning_enabled` (Default **aus**), vollständig von ArbZG/Soll-Ist entkoppelt (#305)

### ArbZG-Compliance (§3–§18)
- ⚖️ **§3**: 8h-Warnung überall; über 10 h nur mit Begründung (Eintragen, Bearbeiten, Antrag, Genehmigen; Mitarbeitende per Antrag; der Import überspringt den Tag) — Live-Ausstempeln erzeugt nur eine Warnung (die Zeit ist bereits geleistet und §16-aufzeichnungspflichtig)
- ⚖️ **§4**: Pflichtpause je Tag (>6h→30min, >9h→45min), nie mehr als 6 h am Stück ohne Pause (Satz 3), Mindestdauer-Warnung (<15min, §4 Satz 2)
- ⚖️ **§5**: 11h-Mindestruhezeit — Warnung an allen Erfassungswegen (Stempeln, Eintragen, Bearbeiten, Antrag, Import) + Admin-Report
- ⚖️ **§6**: Nachtarbeit-Erkennung (23–6 Uhr), Badge im Frontend, Admin-Report mit Nachtarbeitnehmer-Schwellwert (≥48 Tage/Jahr)
- ⚖️ **§9/10**: Sonn-/Feiertagserkennung, Warnungen, optionales Ausnahmegrund-Feld (`sunday_exception_reason`)
- ⚖️ **§11**: 15-freie-Sonntage-Report + Ersatzruhetag-Tracking (2/8 Wochen)
- ⚖️ **§3**: 48h-Wochenarbeitszeit-Warnung (Durchschnitt aus 6 Werktagen × 8 h)
- ⚖️ **§16**: Excel-Export, 2-Jahres-Retention-Dokumentation, Link zum Gesetzestext
- ⚖️ **§18**: `exempt_from_arbzg`-Flag für leitende Angestellte i. S. § 5 Abs. 3 BetrVG und Chefärzte (selbständige Praxisinhaber sind keine Arbeitnehmer, für sie gilt das ArbZG nicht)

### Weitere Features
- 📱 **PWA** - Installierbar als App auf Smartphone und Desktop
- 🗓️ **Bayerischer Feiertagskalender** (automatisch berücksichtigt)
- 📅 **Wochenenden** automatisch ausschließen bei Zeiträumen
- 📊 **Historische Stundenänderungen** werden korrekt berechnet
- 🎨 **Responsive Design** – Hamburger-Menü, Card-Layouts auf Mobile für alle Tabellen
- ♿ **Barrierefreiheit (A11y)** – ARIA-Rollen, FocusTrap, Keyboard-Navigation, screenreader-optimiert
- 🔔 **Toast-Notifications** – Styled Benachrichtigungen statt browser-native alert/confirm
- ❤️ **Health Check** (`/api/health`) mit DB-Connectivity-Test

## Technologie-Stack

- **Backend:** Python 3.12 + FastAPI + SQLAlchemy + PostgreSQL
- **Frontend:** React + TypeScript + Vite + Tailwind CSS
- **PWA:** vite-plugin-pwa + Workbox (Service Worker)
- **Deployment:** Docker Compose

## Installation

PraxisZeit lässt sich auf zwei Wegen betreiben:

- **Docker Compose** (empfohlen, dieser Abschnitt) — ausführlich: [docs/INSTALL-DOCKER.md](docs/INSTALL-DOCKER.md)
- **Nativ ohne Docker** (Kundenserver, gebündeltes Python + PostgreSQL, systemd/Windows-Dienst) — [docs/INSTALL-NATIVE.md](docs/INSTALL-NATIVE.md)

### Voraussetzungen

- Docker & Docker Compose
- (optional) Node.js 20+ für lokale Frontend-Entwicklung
- (optional) Python 3.12+ für lokale Backend-Entwicklung

### Setup

1. **Repository klonen:**
```bash
git clone https://github.com/phash/praxiszeit.git
cd praxiszeit
```

2. **Environment-Variablen konfigurieren:**
```bash
cp .env.example .env
```

Bearbeite `.env` und setze:
- `POSTGRES_PASSWORD` - Datenbank-Passwort
- `SECRET_KEY` - JWT Secret (generiere mit `openssl rand -hex 32`)
- `ADMIN_EMAIL` - Admin E-Mail (z.B. admin@praxis.de)
- `ADMIN_PASSWORD` - Admin Passwort: mindestens 12 Zeichen und kein schwacher Standardwert (z. B. `Admin2025!`, `admin123`, `password`) — sonst verweigert das Backend mit `ENVIRONMENT=production` den Start

`.env.example` setzt `ENVIRONMENT=production` (empfohlen für jeden Betrieb). Für lokale Entwicklung `ENVIRONMENT=development` setzen — erst dann gibt es die API-Dokumentation unter `/docs` und `/redoc`.

3. **Docker Container starten:**
```bash
docker compose up -d
```

Die Datenbank wird automatisch initialisiert und Migrationen ausgeführt.

4. **Anwendung öffnen:**
```
Frontend: http://localhost
Backend API: http://localhost/api   (über den Frontend-Container, Port 8000 ist nicht veröffentlicht)
```

### PWA-Installation

PraxisZeit kann als App auf dem Smartphone oder Desktop installiert werden:

- **Chrome/Edge (Desktop):** Adressleiste → "App installieren"
- **Chrome (Android):** Menü → "App installieren" oder "Zum Startbildschirm"
- **Safari (iOS):** Teilen → "Zum Home-Bildschirm"
- **Im WLAN:** `http://<SERVER-IP>` im Browser öffnen
- **QR-Code:** Auf der Login-Seite öffnet "Auf dem Smartphone öffnen (QR-Code)" einen QR-Code mit der Server-Adresse — mit der Handy-Kamera scannen, dann am Handy normal anmelden (gleiches Netzwerk nötig; meldet nicht automatisch an)

### Initiales Admin-Login

Die Zugangsdaten für den Admin-Account sind in der `.env`-Datei definiert:
- **Email:** Siehe `ADMIN_EMAIL`
- **Password:** Siehe `ADMIN_PASSWORD`

### Test-Daten generieren (optional)

Um das System mit realistischen Test-Daten für 2026 zu befüllen:

```bash
docker compose exec backend python create_test_data.py
```

Dies erstellt:
- 4 Mitarbeiterinnen (2 Vollzeit, 2 Teilzeit)
- Vollständige Zeiteinträge für 2026
- Realistische Abwesenheiten (Urlaub, Krankheit, Fortbildung)
- Arbeitszeiten-Änderung (Sophie Schmidt: 30h → 20h ab März)

## Stempeluhr

Die Stempeluhr erscheint oben auf dem Dashboard und ermöglicht schnelles Ein-/Ausstempeln:

- **Einstempeln:** Grüner Button → erstellt Zeiteintrag mit Startzeit = jetzt
- **Ausstempeln:** Roter Button → fragt Pausenminuten ab, setzt Endzeit = jetzt
- **Live-Anzeige:** Zeigt laufende Arbeitszeit seit Einstempeln
- **Vergessenes Ausstempeln:** Wird beim nächsten Einstempeln automatisch um 23:59 geschlossen
- **Mehrere Einträge/Tag:** Nach Ausstempeln kann erneut eingestempelt werden

## Datenbank

### Struktur

- **users** - Benutzer mit Rollen, Wochenstunden, Urlaubsanspruch, Kalenderfarbe, Tagesplanung
- **working_hours_changes** - Historie von Stundenänderungen
- **time_entries** - Zeiteinträge (Start, Ende nullable für Stempeluhr, Pausen, `sunday_exception_reason` §10 ArbZG)
- **absences** - Abwesenheiten mit Typ, optional Zeitraum und Start-/Endzeit
- **public_holidays** - Bayerische Feiertage
- **change_requests** - Änderungsanträge für Zeiteinträge und Abwesenheiten
- **time_entry_audit_logs** - Audit-Logs für Zeiteinträge
- **error_logs** - Backend-Fehler mit Deduplizierung, Status und GitHub-Verlinkung

### Migrationen

Die Datenbank wird beim Start automatisch migriert. Manuelle Migration:

```bash
docker compose exec backend alembic upgrade head
```

Neue Migration erstellen:

```bash
docker compose exec backend alembic revision --autogenerate -m "description"
```

**Aktuelle Migrationen (001–073):**
- `001` - Initial Schema (User, TimeEntry, Absence, PublicHoliday)
- `002` - Add track_hours field
- `003` - Add end_date to absences (Zeiträume)
- `004` - Add calendar_color to users
- `005` - Add working_hours_changes table
- `006` - Add work_days_per_week
- `007` - Add change_requests
- `008` - Add time_entry_audit_logs
- `009` - Make end_time nullable (Stempeluhr)
- `010` - Add username field, make email optional
- `011–013` - Vacation carryover deadline, company closures, daily schedule
- `014` - Add error_logs table
- `015` - Add hidden flag to users
- `016` - Add token_version to users (JWT revocation)
- `017` - Add sunday_exception_reason + exempt_from_arbzg (§10/§18 ArbZG)
- `018` - Add is_night_worker to users (§6 ArbZG)
- `019` - Add TOTP 2FA (totp_secret, totp_enabled)
- `020` - Add deactivated_at to users (14-Tage-Grace-Period DSGVO)
- `021–026` - Multi-Tenant RLS, Tenant-Modell, RLS-Policies
- `027` - RLS-Policies für alle Tabellen
- `028` - Review-Findings (ConfigDict, Type Escapes)
- `029` - VacationRequest absence_type Erweiterung
- `030` - Absence Start-/Endzeit + Change Request Absence-Felder
- `031` - Composite-Indizes (tenant_id, user_id, date) für Report-Queries
- `032` - last_totp_counter (TOTP-Replay-Schutz)
- `033` - Tenant-Billing-Felder + tenant_invoices (SaaS Phase 2)
- `034` - Self-Service-Signup-Tokens + DSGVO-Consent-Audit (Phase 3)
- `035` - Stripe-Webhook-Idempotenz-Cache (Phase 4)
- `036` - Tenant-Lifecycle (Suspend-/Löschungs-Zeitstempel, Phase 6)
- `037` - time_entry_audit_logs.source auf VARCHAR(40) verbreitert
- `038` - VacationRequest last_modified_by
- `039` - users.onboarding_completed_at (First-Login-Tour)
- `040` - public_holidays.is_custom + source (admin-gepflegte Feiertage)
- `041` - absences.closure_id FK → company_closures
- `042` - PAID_LEAVE-Typ + company_closures.counts_as_vacation (#145)
- `043` - break_waiver_reason (time_entries + change_requests, §4-Ausnahme)
- `044` - time_entry_audit_logs.action auf VARCHAR(40) verbreitert
- `045` - users.department (#162)
- `046` - vacation_requests.half_day (halbe Urlaubstage, #167)
- `047` - users.receives_company_closures (#189)
- `048` - Arbeitszeit-Fenster: scheduled_start/end_<wochentag> + raw_start/end_time (#201)
- `049` - RLS (ENABLE+FORCE) auf stripe_events + signup_audit_log
- `050` - totp_secret verbreitert (verschlüsseltes 2FA-Secret)
- `051` - time_entry_audit_logs.row_hash (Audit-Integritätskette, #121)
- `052` - absences.half_day (halbe Abwesenheitstage)
- `053–055` - Schichtplanung (#305): Standorte, Arbeitsplätze, Schichtpläne/Slots/Zuweisungen + Einweisungs-Matrix + KW-/Jahresplanung
- `056` - absence_reasons (eigene Abwesenheitsgründe, #312)
- `057` - change_requests.proposed_reason_id (eigener Grund im Änderungsantrag, #312)
- `058` - year_carryovers.source (`manual` vs. `year_closing`, #314)
- `059` - change_requests.absence_id → ON DELETE SET NULL (entsperrt Antrags-Genehmigung & DSGVO-Löschung, #359)
- `060` - impersonation_sessions (read-only „Login als …", #370)
- `061` - Kind-krank-Limit + child_sick_days_per_year (§45 SGB V, #376)
- `062` - milog_working_time_account (§2 Abs.2 MiLoG-Arbeitszeitkonto, #377)
- `063` - agreed_monthly_hours (vereinbarte Monatsarbeitszeit, #377 Baustein 2a)
- `064` - year_carryovers.vacation_days Numeric(4,1) → Numeric(5,2) (#383)
- `065` - use_fixed_monthly_target (fester Monats-Soll für Minijobs, #377 Baustein 2b)
- `066` - users.vacation_days dezimal (Numeric(4,1), #408)
- `067` - working_hours_changes als vollständiger Vertrags-Snapshot (#431)
- `068` - absences.raw_hours (beim Buchen festgeschriebener Stundenwert)
- `069` - users.weekly_hours Numeric(4,2) (#431)
- `070` - Schichtplan-Freigabe für Mitarbeitende + Hinweis je Einteilung (#443)
- `071` - security_events (Konto-Vorgänge, #425)
- `072` - change_requests.proposed_sunday_exception_reason (§10-Grund im Antrag, #485)
- `073` - Arbeitszeit-Blöcke: users.work_blocks + working_hours_changes.blocks, time_entries.uncredited_minutes/credit_override/auto_closed/clamp_grace_minutes, change_requests.request_credit_override/original_uncredited_minutes; users.scheduled_start/end_<wochentag> entfallen
- `074` - reduced_days (verkürzte Tage, Tagessoll höchstens X Stunden)
- `075` - Vertragsverlauf: Urlaubstage, Stundenzählung und MiLoG-Felder im Snapshot `working_hours_changes`
- `076` - Änderungsprotokoll nur anfügbar (Prüfsummen-Kette, Trigger, #537)
- `077` - Altzeilen ohne `absences.half_day` nachgetragen
- `078` - Soll aus Arbeitszeit-Blöcken minutengenau (6 Nachkommastellen, #592)
- `079` - Schichtpläne im Wechsel alle N Wochen (#607)
- `080` - working_hours_changes.rotation: Arbeitszeit im Wechsel alle N Wochen (#613; Downgrade bricht ab, solange ein Wechsel eingetragen ist)
- `081` - vacation_supplements („Urlaub ergänzen“; Downgrade bricht ab, solange ergänzter Urlaub eingetragen ist)
- `082` - users.last_seen_notice (einmaliger Hinweis für die Verwaltung)
- `083` - overtime_payouts („Stunden auszahlen“; Downgrade bricht ab, solange Auszahlungen eingetragen sind)
- `084` - vacation_supplements.taken_before_days („Urlaub vor dem Start“, #627; Downgrade bricht ab, solange Tage eingetragen sind)
- `085` - Begründung für mehr als 10 Stunden: time_entries.max_hours_exception_reason, change_requests.proposed_max_hours_exception_reason (Downgrade bricht ab, solange Begründungen erfasst sind)

## Entwicklung

### Backend lokal ausführen

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

### Frontend lokal ausführen

```bash
cd frontend
npm install
npm run dev
```

### Logs anzeigen

```bash
docker compose logs -f backend
docker compose logs -f frontend
```

## API Dokumentation

Die vollständige API-Dokumentation ist verfügbar unter (nur mit `ENVIRONMENT=development` — mit `ENVIRONMENT=production`, der Vorgabe aus `.env.example`, sind `/docs` und `/redoc` abgeschaltet):
- **Swagger UI:** `/docs` am Backend (nur mit `ENVIRONMENT=development`; `docker compose` veröffentlicht den Port 8000 nicht)
- **ReDoc:** `/redoc`, ebenso

### Wichtige Endpoints

**Authentifizierung:**
- `POST /api/auth/login` - Login
- `GET /api/auth/me` - Aktueller User
- `PUT /api/auth/password` - Passwort ändern

**Stempeluhr:**
- `GET /api/time-entries/clock-status` - Aktueller Stempel-Status
- `POST /api/time-entries/clock-in` - Einstempeln
- `POST /api/time-entries/clock-out` - Ausstempeln (mit Pauseneingabe)

**Zeiterfassung:**
- `GET /api/time-entries` - Liste der Einträge
- `POST /api/time-entries` - Neuer Eintrag
- `PUT /api/time-entries/{id}` - Bearbeiten
- `DELETE /api/time-entries/{id}` - Löschen

**Abwesenheiten:**
- `GET /api/absences` - Liste
- `POST /api/absences` - Neue Abwesenheit (auch Zeiträume)
- `DELETE /api/absences/{id}` - Löschen
- `GET /api/absences/calendar` - Kalender-Ansicht

**Admin:**
- `GET /api/admin/users` - Alle Benutzer
- `POST /api/admin/users` - User anlegen
- `PUT /api/admin/users/{id}` - User bearbeiten
- `GET /api/admin/users/{id}/working-hours-changes` - Stundenhistorie
- `POST /api/admin/users/{id}/working-hours-changes` - Stundenänderung erfassen
- `GET /api/admin/reports/monthly` - Monatsberichte
- `GET /api/admin/reports/export?month=YYYY-MM` - Monatsexport Excel
- `GET /api/admin/reports/export-yearly?year=YYYY` - Jahresexport detailliert
- `GET /api/admin/reports/export-yearly-classic?year=YYYY` - Jahresexport classic
- `GET /api/admin/reports/rest-time-violations?year=YYYY` - Ruhezeitverstöße §5 ArbZG
- `GET /api/admin/reports/sunday-summary?year=YYYY` - Sonntagsarbeit §11 ArbZG
- `GET /api/admin/reports/night-work-summary?year=YYYY` - Nachtarbeit §6 ArbZG
- `GET /api/admin/reports/compensatory-rest?year=YYYY` - Ersatzruhetag-Tracking §11 ArbZG

**Dashboard:**
- `GET /api/dashboard` - Dashboard-Daten
- `GET /api/dashboard/overtime` - Überstundenkonto mit Historie
- `GET /api/dashboard/vacation` - Urlaubskonto

## Deployment

### Produktions-Deployment

1. Server mit Docker & Docker Compose vorbereiten
2. Repository klonen
3. `.env` mit Produktions-Credentials erstellen
4. SSL-Zertifikate unter `ssl/` ablegen (`cert.pem`, `key.pem`, `nginx-ssl.conf`)
5. Container mit SSL starten:

```bash
docker compose -f docker-compose.yml -f docker-compose.ssl.yml up -d --build
```

**Updates einspielen:**

> Vorher ein Backup ziehen (siehe [Backup](#backup)). Vor dem Update auf **1.20.0**
> ist das Pflicht: Die Migration `073_work_blocks` entfernt die alten
> Arbeitszeit-Fenster-Spalten, zurück auf 1.19.x geht es nur über dieses Backup.
> Alle Wege und Hinweise: [docs/UPDATE.md](docs/UPDATE.md).

```bash
git pull
docker compose pull db                 # PostgreSQL-18-Patchstand (`up` zieht ihn nie neu)
docker compose build --pull            # Backend + Frontend neu (Basis-Images per Digest fest)
docker compose -f docker-compose.yml -f docker-compose.ssl.yml up -d
```

Datenbank-Migrationen werden automatisch beim Start ausgeführt.

### Backup

Am einfachsten über die Admin-Oberfläche: **Admin → Datensicherung** (Native und
Docker) — manuell auslösen, täglichen Zeitplan + Aufbewahrung konfigurieren,
Sicherungen herunterladen. Auf der Kommandozeile (Docker):

**Backup** (gzip, damit der Restore zusammenpasst):
```bash
docker compose exec -T db pg_dump -U praxiszeit --clean --if-exists praxiszeit | gzip > backup.sql.gz
```

**Restore** mit dem mitgelieferten Script (im Docker-Paket neben der
`docker-compose.yml`: `bash restore.sh backups/praxiszeit_<ts>.sql.gz`):
```bash
bash tools/docker/restore.sh backup.sql.gz
```

Das Script hält das Backend an, legt die Datenbank frisch an, spielt das Backup
ein und startet das Backend wieder. Erst dieser Start hebt ein Backup einer
älteren Version per Migration auf den Stand der installierten Version —
`docker compose up -d backend` startet ein schon laufendes Backend nicht neu.
Nativ (Linux): Dienst anhalten, `praxiszeit-server.py restore <datei>`,
Dienst starten; Windows: `restore-backup.bat <datei>`.

Vollständige Anleitung (Native + Docker, geplante Sicherung, §16-Aufbewahrung):
[docs/BACKUP.md](docs/BACKUP.md).

## Compliance & Audits

PraxisZeit wird regelmäßig auf Sicherheit, Datenschutz und Arbeitszeitrecht geprüft. Alle Audit-Berichte und Prozessdokumentationen liegen in `docs/specs/`:

| Bereich | Ordner | Status |
|---------|--------|--------|
| Security (OWASP) | `docs/specs/security/` | ✓ 23 Findings behoben |
| DSGVO | `docs/specs/dsgvo/` | ✓ Konform (Art. 5/6/9/15/17/20/25/32) |
| ArbZG §3–§18 | `docs/specs/arbzg/` | ✓ Konform (§2–§18 geprüft, 4 Reviews) |

Jeder Ordner enthält eine `HOWTO.md` mit dem Audit-Prozess, dem Claude-Prompt zur Erstellung und der Regel: **nach jedem Audit → aktualisierten Report erzeugen**.

## Support & Dokumentation

- **CLAUDE.md** - Umfangreiche Projekt-Dokumentation für Entwickler
- **docs/handbuch/** - Markdown-Handbücher für Mitarbeiter und Admins
- **docs/generated/** - Generierte PDF/HTML-Handbücher (lokal, nicht im Repo)
- **docs/ARC42.md** - Architekturdokumentation (ARC42-Format)
- **docs/INSTALLATION.md** - Detaillierte Installationsanleitung
- **docs/DOCKER-START.md** - PraxisZeit mit Docker starten (aus dem Docker-Paket, ohne git)
- **docs/UPDATE.md** - Bestehende Docker-/Native-Installation aktualisieren
- **docs/BACKUP.md** - Datensicherung: Auto-Backup je Variante, manuelles Backup, Restore
- **docs/specs/** - Audit-Berichte (Security, DSGVO, ArbZG)
- **API Docs** - `/docs` am Backend (nur mit `ENVIRONMENT=development`, Port 8000 ist nicht veröffentlicht)
- **GitHub Issues** - https://github.com/phash/praxiszeit/issues

## Lizenz

GNU Affero General Public License v3.0 – siehe [LICENSE](LICENSE).
