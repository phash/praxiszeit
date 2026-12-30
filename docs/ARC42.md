# ARC42 Architekturdokumentation – PraxisZeit

> Erstellt nach dem arc42-Template (https://arc42.org/overview)
> **Version: 2.1 | Stand: Dezember 2026 | App-Version: 1.30.2 (Kennzahlen, Migrationen, Router, Scheduler, Querschnitt nachgezogen)**
>
> Die Fassung 2.0 wurde aus dem Code-Stand 1.8.2 hergeleitet; Fassung 2.1 zieht Zahlen und Querschnittskonzepte
> auf 1.30.2 nach. Fachliche Rechenregeln stehen in [BERECHNUNGEN.md](BERECHNUNGEN.md), Begriffe in [GLOSSAR.md](GLOSSAR.md).
> Sie ersetzt die ursprüngliche Fassung (v1.0, Februar 2026), die noch single-tenant war und
> weder RLS, Lizenzierung, Native Installer noch den SaaS-Umbau kannte.

---

## 1. Einführung und Ziele

### 1.1 Aufgabenstellung

PraxisZeit ist ein webbasiertes Zeiterfassungssystem für Arztpraxen und kleine Betriebe. Es deckt ab:

- **Zeiterfassung**: Ein-/Ausstempeln (Stempeluhr) und manuelle Tageseinträge (Start, Ende, Pausen)
- **Abwesenheitsverwaltung**: Urlaub, Krankmeldung, Fortbildung, bezahlte Freistellung, Überstundenausgleich
- **Antragsworkflows**: Änderungsanträge auf Zeit-/Abwesenheitseinträge, optionaler Urlaubsgenehmigungs-Workflow (4-Augen-Prinzip für eigene Anträge von Admins, abschaltbar über `admin_self_approval_allowed`)
- **Auswertungen**: Soll/Ist-Vergleich, Überstundenkonto (monatlich/JTD), Urlaubskonto (tagebasiert), Monats-/Jahresberichte
- **Export**: Excel (XLSX), OpenDocument (ODS) und PDF für die Lohnbuchhaltung
- **Compliance (ArbZG)**: Echtzeit-Ruhezeitwarnung (§5), Pausenpflicht (§4), Nachtarbeit (§6), Sonntagsarbeit (§9), Ausgleichsruhe (§11), manipulationserkennendes Änderungsprotokoll (§16; Prüfsumme je Zeile, versiegelte Kette, App-Konto nur anfügend — kein revisionssicheres Archiv im Sinne einer WORM-Ablage)
- **Compliance (DSGVO)**: Auskunft/Export (Art. 15/20), Berichtigung (Art. 16), Löschung/Anonymisierung (Art. 17), Verarbeitungsverzeichnis, AVV
- **Betrieb**: Benutzerverwaltung, Betriebsferien, Feiertage je Bundesland, Jahresabschluss/Carryover, Fehler-Monitoring, In-App-Updates
- **Mehrmandantenfähigkeit**: Multi-Tenant-Betrieb (SaaS) mit echter Datenisolation per PostgreSQL Row-Level-Security; alternativ Single-Tenant-On-Premise

### 1.2 Qualitätsziele

| Priorität | Qualitätsmerkmal | Motivation |
|-----------|------------------|------------|
| 1 | **Korrektheit** | Gehalts-, Überstunden- und Urlaubsberechnungen müssen exakt und gesetzeskonform sein |
| 2 | **Datenschutz & Mandantentrennung** | Personaldaten (DSGVO Art. 9 Gesundheitsdaten) erfordern Zugriffsschutz; im SaaS dürfen Mandanten einander nie sehen (RLS) |
| 3 | **Compliance** | Nachweisbare ArbZG- und DSGVO-Konformität (Audit-Trail, §16-Aufbewahrung, Betroffenenrechte) |
| 4 | **Benutzerfreundlichkeit** | Praxispersonal ohne IT-Kenntnisse muss es bedienen können |
| 5 | **Verfügbarkeit & Robustheit** | Tägliche Nutzung; Lizenz-/Update-Fehler dürfen den Dienst nie abschießen (Read-Only statt Crash) |
| 6 | **Wartbarkeit & Portabilität** | Ein Code-Stand für Docker, SaaS und Native-Installer (Linux/Windows; macOS seit 1.29.0 nicht mehr angeboten) |

### 1.3 Stakeholder

| Rolle | Interesse |
|-------|-----------|
| Praxisinhaber / Admin | Übersicht über Arbeitszeiten, Genehmigung von Anträgen, Compliance, Berichte |
| Mitarbeiter:innen | Einfache Zeiterfassung, Urlaubs-/Abwesenheitsverwaltung, Transparenz über das eigene Konto |
| Lohnbuchhaltung | Excel-/ODS-/PDF-Exporte für die Gehaltsabrechnung |
| IT-Betreiber | Einfaches Deployment (Docker/Native), Wartung, Updates |
| Superadmin (SaaS) | Mandantenverwaltung, ArbZG-Notfall-Export, Plattform-Metriken |
| Datenschutzbeauftragte:r | Betroffenenrechte, Verarbeitungsverzeichnis, AVV |
| MR Development (Hersteller) | Lizenzausstellung, Update-Auslieferung, Bug-Tracking über pzweb |

### 1.4 Anwendungsfälle (Use-Case-Übersicht)

Es gibt drei Akteure: **Mitarbeiter** (Rolle `EMPLOYEE`), **Admin** (Rolle `ADMIN`, sieht zusätzlich alle Mitarbeiter-UCs des eigenen Mandanten) und **Superadmin** (kein `tenant_id`, mandantenübergreifend). Die folgenden Diagramme zeigen die fachlichen Anwendungsfälle; der vollständige Katalog mit technischer Realisierung steht in [Abschnitt 1.5](#15-use-case-katalog).

#### 1.4.1 Use Cases – Mitarbeiter

```mermaid
flowchart LR
    MA(["👤 Mitarbeiter"])

    MA --> AUTH["Authentifizierung & Profil"]
    MA --> ZEIT[Zeiterfassung]
    MA --> ABW[Abwesenheiten]
    MA --> ANTR[Anträge]
    MA --> AUSW[Auswertung]
    MA --> INFO[Informationen]
    MA --> DSGVO[Eigene Daten / DSGVO]

    AUTH --> A1(["An-/Abmelden"])
    AUTH --> A2(["Passwort ändern"])
    AUTH --> A3(["2FA (TOTP) einrichten / deaktivieren"])
    AUTH --> A4(["Profil & E-Mail bearbeiten"])
    AUTH --> A5(["Profilbild / Kalenderfarbe setzen"])
    AUTH --> A6(["Onboarding-Tour abschließen"])

    ZEIT --> Z1(["Ein- / Ausstempeln"])
    ZEIT --> Z2(["Stempelstatus abfragen"])
    ZEIT --> Z3(["Zeiteintrag heute anlegen / ändern / löschen"])
    ZEIT --> Z4(["Eigene Zeiteinträge ansehen"])

    ABW --> B1(["Urlaub / Krank / Fortbildung buchen"])
    ABW --> B2(["Abwesenheit löschen"])
    ABW --> B3(["Abwesenheitskalender (Team) ansehen"])
    ABW --> B4(["Tagessoll & nächster Urlaub abfragen"])

    ANTR --> R1(["Änderungsantrag stellen / zurückziehen"])
    ANTR --> R2(["Urlaubsantrag stellen / bearbeiten / zurückziehen"])
    ANTR --> R3(["Status eigener Anträge verfolgen"])

    AUSW --> S1(["Dashboard: Soll/Ist/Saldo"])
    AUSW --> S2(["Überstundenkonto (Monat / JTD)"])
    AUSW --> S3(["Urlaubskonto ansehen"])
    AUSW --> S4(["Monatsjournal ansehen"])
    AUSW --> S5(["Fehlende Buchungen sehen"])

    INFO --> I1(["Feiertage / Bundesländer ansehen"])
    INFO --> I2(["Betriebsferien ansehen"])
    INFO --> I3(["Hilfe / Handbuch öffnen"])
    INFO --> I4(["Bug / Feedback melden"])

    DSGVO --> D1(["Daten exportieren (Art. 15 / 20)"])
```

#### 1.4.2 Use Cases – Admin

> Der Admin ist gleichzeitig Mitarbeiter und nutzt **alle** Mitarbeiter-Use-Cases (Generalisierung). Zusätzlich:

```mermaid
flowchart LR
    AD(["👤 Admin"])
    AD -.->|erbt alle| MA(["👤 Mitarbeiter-UCs"])

    AD --> USR[Benutzerverwaltung]
    AD --> TIM[Zeit-/Abwesenheit für MA]
    AD --> APR[Anträge prüfen]
    AD --> ORG["Stammdaten & Organisation"]
    AD --> REP["Auswertungen & Export"]
    AD --> ARB[ArbZG-Compliance-Reports]
    AD --> JAHR[Jahresabschluss]
    AD --> OPS["Betrieb & System"]
    AD --> SAAS[SaaS-Verwaltung / Billing]

    USR --> U1(["MA anlegen / bearbeiten / deaktivieren"])
    USR --> U2(["Passwort für MA setzen"])
    USR --> U3(["Arbeitszeit-Änderung (historisch) pflegen"])
    USR --> U4(["Arbeitszeit-Blöcke je Wochentag pflegen (mit Rückwirkung)"])
    USR --> U5(["Benutzerübersicht (Urlaub + Überstunden)"])
    USR --> U6(["Löschkandidaten anonymisieren (Art. 17)"])

    TIM --> T1(["Zeiteintrag für MA anlegen / ändern / löschen"])
    TIM --> T2(["Abwesenheit für MA buchen"])
    TIM --> T3(["Audit-Log eines Eintrags einsehen"])

    APR --> P1(["Änderungsanträge prüfen (einzeln / Bulk)"])
    APR --> P2(["Urlaubsanträge genehmigen / ablehnen / ändern"])
    APR --> P3(["Offene-Anträge-Zähler sehen"])

    ORG --> O1(["Betriebsferien anlegen / ändern / löschen"])
    ORG --> O2(["Eigene Feiertage pflegen, Bundesland setzen"])
    ORG --> O3(["Sondertage (24./31.12.) konfigurieren"])
    ORG --> O4(["System-Settings & Typ-Farben pflegen"])
    ORG --> O5(["Urlaubsfreigabe-Pflicht ein/aus"])

    REP --> E1(["Monatsbericht aller MA"])
    REP --> E2(["Jahres-Abwesenheiten"])
    REP --> E3(["Export XLSX / ODS / PDF (Monat & Jahr)"])
    REP --> E4(["XLS-Import (Vorschau & Bestätigung)"])

    ARB --> C1(["Ruhezeit-Verstöße §5"])
    ARB --> C2(["Sonntagsarbeit §9"])
    ARB --> C3(["Nachtarbeit §6"])
    ARB --> C4(["Ausgleichsruhe §11"])
    ARB --> C5(["24-Wochen-Durchschnitt §6"])

    JAHR --> J1(["Carryover (Überstunden/Urlaub) pflegen"])
    JAHR --> J2(["Jahresabschluss durchführen / zurücknehmen"])

    OPS --> M1(["Fehler-Monitoring verwalten"])
    OPS --> M2(["Update-Status prüfen / Update suchen"])

    SAAS --> G1(["Seat-Nutzung & Plan ansehen"])
    SAAS --> G2(["Rechnungsadresse / Billing pflegen"])
    SAAS --> G3(["Checkout / Stripe-Portal öffnen"])
    SAAS --> G4(["Mandant aussetzen / löschen / übertragen"])
    SAAS --> G5(["Mandanten-Export & AVV-PDF"])
```

#### 1.4.3 Use Cases – Superadmin (nur SaaS)

```mermaid
flowchart LR
    SA(["👑 Superadmin"])
    SA --> Q1(["Alle Mandanten auflisten / Übersicht"])
    SA --> Q2(["ArbZG §16-Notfall-Export eines Mandanten"])
    SA --> Q3(["MRR-/Plattform-Metriken ansehen"])
    SA --> Q4(["Metrics-Refresh / Trial-Check anstoßen (Cron)"])
```

### 1.5 Use-Case-Katalog

Verdichteter Katalog (UC-Granularität, nicht jeder der rund 227 Endpoints einzeln). Rolle: 🟢 Mitarbeiter · 🔵 Admin · 🟣 Superadmin · ⚪ Public.

| Bereich | Use Case | Rolle | Realisierung (Router/Endpoint, Auszug) |
|---------|----------|-------|----------------------------------------|
| Auth | An-/Abmelden, Token-Refresh | ⚪/🟢 | `POST /api/auth/login`, `/refresh`, `/logout` |
| Auth | Passwort ändern | 🟢 | `POST /api/auth/change-password` |
| Auth | 2FA (TOTP) einrichten/prüfen/deaktivieren | 🟢 | `POST /api/auth/totp/setup`,`/verify`, `DELETE /totp/disable` |
| Auth | Profil/E-Mail bearbeiten (Art. 16) | 🟢 | `PUT /api/auth/profile`, `/calendar-color`, `/profile-picture` |
| Auth | Onboarding abschließen | 🟢 | `POST /api/auth/onboarding/complete` |
| Zeit | Ein-/Ausstempeln + Status | 🟢 | `POST /api/time-entries/clock-in`,`/clock-out`, `GET /clock-status` |
| Zeit | Zeiteintrag CRUD (MA: nur heute) | 🟢 | `POST/PUT/DELETE/GET /api/time-entries/...` |
| Zeit | Zeiteintrag für MA CRUD (beliebiger Tag) | 🔵 | `…/api/admin/users/{id}/time-entries/...` (+ Audit-Log) |
| Zeit | Nicht angerechnete Zeit anerkennen | 🔵 | `POST …/api/admin/time-entries/{id}/credit-override` |
| Zeit | Eigene Arbeitszeit (Blöcke + Verlauf) | 🟢 | `GET /api/auth/me/work-schedule` |
| Abwesenheit | Abwesenheit buchen/löschen | 🟢 | `POST/DELETE /api/absences/...` |
| Abwesenheit | Kalender / Team / Tagessoll / nächster Urlaub | 🟢 | `GET /api/absences/calendar`,`/team/upcoming`,`/daily-target`,`/next-vacation` |
| Anträge | Änderungsantrag stellen/zurückziehen/verfolgen | 🟢 | `POST/GET/DELETE /api/change-requests/...` |
| Anträge | Urlaubsantrag stellen/bearbeiten/zurückziehen | 🟢 | `POST/GET/PATCH/DELETE /api/vacation-requests/...` |
| Anträge | Auswirkung vor dem Absenden prüfen (#628) | 🟢 | `POST /api/vacation-requests/preview`, `POST /api/change-requests/preview` |
| Anträge | Änderungsanträge prüfen (einzeln/Bulk) | 🔵 | `…/api/admin/change-requests/{id}/review`, `/bulk-review`, `/pending-count` |
| Anträge | Urlaubsanträge genehmigen/ablehnen/ändern | 🔵 | `…/api/admin/vacation-requests/{id}/review`, `PATCH …`, `/pending-count` |
| Auswertung | Dashboard, Überstunden (Monat/Woche/JTD), Urlaubskonto | 🟢 | `GET /api/dashboard/`,`/overtime`,`/weekly-overview`,`/ytd-overtime`,`/vacation` |
| Auswertung | Monatsjournal | 🟢/🔵 | `GET /api/journal/me`, `…/api/admin/users/{id}/journal` |
| Auswertung | Fehlende Buchungen (eigen / Team) | 🟢/🔵 | `GET /api/dashboard/missing-bookings`, `…/team` |
| Benutzer | MA CRUD + Passwort + Übersicht + Löschkandidaten | 🔵 | `…/api/admin/users`, `/users-overview`, `/deletion-candidates`, `/set-password` |
| Benutzer | Arbeitszeit-Änderung (historisch, Arbeitszeit-Blöcke, Wechsel alle N Wochen, mit Vorschau/Löschen) | 🔵 | `…/api/admin/users/{id}/working-hours-changes`, `/preview`, `/{change_id}/delete-preview`, `DELETE …/{change_id}` |
| Benutzer | Stunden auszahlen (senkt nur das Überstundenkonto) | 🔵 | `GET …/api/admin/users/{id}/overtime-payouts`, `PUT`/`DELETE …/overtime-payouts/{year}/{month}`, `GET …/limit` |
| Benutzer | Urlaub ergänzen (nach Hinweis „Mindesturlaub“) | 🔵 | `GET …/api/admin/users/{id}/vacation-supplements`, `PUT …/vacation-supplements/{year}`; Hinweise in `/users-overview` (`vacation_minimum_warnings`) |
| Benutzer | Teamübersicht der Arbeitszeiten (lesend) | 🔵 | `GET /api/admin/team-schedule?date=` |
| Organisation | Betriebsferien CRUD | 🔵 | `POST/PUT/DELETE /api/company-closures/...` (Ansicht 🟢) |
| Organisation | Feiertage (custom) + Bundesländer | 🔵/🟢 | `POST/PUT/DELETE /api/holidays/...`, `GET /api/holidays/states` |
| Organisation | Settings, Typ-Farben, Sondertage | 🔵 | `…/api/admin/settings`, `/settings/special-days`, `/settings/type-colors` |
| Export | Monats-/Jahresbericht | 🔵 | `GET /api/admin/reports/monthly`, `/yearly-absences` |
| Export | Datei-Export XLSX/ODS/PDF | 🔵 | `…/reports/export`, `/export-ods`, `/export-pdf`, `/export-yearly*` |
| Export | XLS-Import | 🔵 | `POST /api/admin/import/preview`, `/confirm` |
| ArbZG | Ruhezeit §5 / Sonntag §9 / Nacht §6 / Ausgleich §11 / 24-Wochen | 🔵 | `…/reports/rest-time-violations`,`/sunday-summary`,`/night-work-summary`,`/compensatory-rest`,`/24-week-average` |
| Jahresabschluss | Carryover + Year-Closing | 🔵 | `…/api/admin/users/{id}/carryovers/{year}`, `…/api/admin/year-closing/{year}` |
| Betrieb | Fehler-Monitoring | 🔵 | `GET/PATCH/DELETE /api/admin/errors/...` |
| Betrieb | Update-Status / Update-Check | 🔵 | `GET /api/admin/updates/status`, `POST /api/admin/updates/check` |
| DSGVO | Eigener Datenexport (Art. 15/20) | 🟢 | `GET /api/auth/me/export`, `GET /api/me/data-export` |
| Feedback | „Problem melden“: Fehler/Feedback/Absturz an die Entwickler (Protokoll mrd-report-1, bereinigt; Vorschau = gesendeter Text) | 🟢 | `POST /api/feedback/preview`, `POST /api/feedback/send` |
| SaaS-Billing | Usage/Billing/Rechnungen/Checkout/Portal | 🔵 | `…/api/tenant/usage`,`/billing`,`/invoices`, `POST /api/billing/checkout`,`/portal` |
| SaaS-Lifecycle | Aussetzen/Löschen/Übertragen + Export + AVV | 🔵 | `…/api/tenant/suspend`,`/request-deletion`,`/transfer-ownership`,`/export`,`/avv` |
| SaaS-Signup | Selbstregistrierung + E-Mail-Verifikation | ⚪ | `POST /api/public/signup`, `GET /api/public/verify-email`, `…/resend-verification` |
| SaaS-Webhook | Stripe-Abo-Events | ⚪ | `POST /api/webhooks/stripe` (signiert) |
| Superadmin | Mandanten-Liste/Übersicht/Export | 🟣 | `GET /api/superadmin/tenants`, `/tenants-overview`, `/tenants/{id}/arbzg-export` |
| Superadmin | MRR-Metriken / Cron-Jobs | 🟣 | `GET /api/superadmin/metrics/mrr`, `POST /cron/metrics-refresh`,`/cron/trial-check` |

> Insgesamt rund **227 API-Endpoints** (Stand 1.30.2: 223 Routen-Dekoratoren) über 33 Router-Module + Public-Endpoints in `main.py` (`/api/health`, `/api/status`, `/api/system/info`, `/api/settings`, SPA-Fallback).

---

## 2. Randbedingungen

### 2.1 Technische Randbedingungen

| Randbedingung | Begründung |
|---------------|------------|
| Frontend: **React 19 + TypeScript 6 + Tailwind 4 + Vite 8** (zustand 5) | Responsive SPA, PWA-fähig |
| Backend: **FastAPI 0.168 (Python 3.12) + SQLAlchemy 2.1 + Alembic** | Async, automatische OpenAPI-Doku, Pydantic-Validierung |
| Datenbank: **PostgreSQL 18** | Row-Level-Security (Mandantentrennung), Transaktions-Locks, bewährt |
| Auth: **JWT (HS256) + HttpOnly-Refresh-Cookie + optional TOTP-2FA** | Stateless Access-Token, sichere Sitzungserneuerung |
| Zwei Deployment-Modelle: **Docker Compose** und **Native Installer** | Praxen ohne Docker (Windows-Server) bedienbar |
| Zwei Betriebsmodi: **`onprem` (Single-Tenant)** und **`saas` (Multi-Tenant)** | Ein Code-Stand für beide Welten |
| Updates/Lizenz/Feedback über **pzweb** (Ed25519-signiert) | Zentrale Auslieferung über `updates.mr-development.de` / `praxiszeit.mr-development.de` |

### 2.2 Organisatorische Randbedingungen

- Repository: https://github.com/phash/praxiszeit
- On-Premise-Deployment typischerweise lokal in der Praxis (kein Cloud-Zwang); SaaS-Variante zentral gehostet
- Datenhaltung lokal möglich; §16 ArbZG verlangt 2 Jahre Aufbewahrung (DB-Volume nicht löschen)
- **Beta-Phase (Stand 1.8.x):** Lizenzprüfung per `BETA_MODE=True` deaktiviert; vor erstem kostenpflichtigem Release auf `False` (Build-Script warnt)

---

## 3. Kontextabgrenzung

### 3.1 Fachlicher Kontext

```mermaid
flowchart TB
    MA["👤 Mitarbeiter"] --> SPA
    AD["👤 Admin"] --> SPA
    SA["👑 Superadmin (SaaS)"] --> SPA
    LB["📊 Lohnbuchhaltung"] -. nutzt Exporte .-> SPA

    SPA["Browser / PWA — React SPA"] -->|REST/JSON über HTTPS| API
    API["FastAPI Backend<br/>JWT · RLS · Business Logic"] --> DB[("PostgreSQL 18<br/>Row-Level-Security")]

    API -. Feiertage .-> WK["holidays (lokal)"]
    API -. Update/Lizenz/Feedback .-> PZ["pzweb<br/>updates.mr-development.de"]
    API -. Billing (nur SaaS) .-> ST["Stripe"]
    API -. Verifizierungsmails .-> SMTP["SMTP (optional)"]
```

### 3.2 Technischer Kontext

| Schnittstelle | Protokoll | Beschreibung |
|---------------|-----------|--------------|
| Browser → Backend | REST/JSON über HTTPS | API-Aufrufe, JWT-Bearer + CSRF-Double-Submit |
| Backend → DB | psycopg2 / SQLAlchemy | ORM-basiert; RLS-Kontext per Session-Variable |
| Backend → holidays (python-holidays) | Python-Bibliothek | Feiertagsberechnung (lokal, offline) |
| Backend → pzweb | HTTPS (Ed25519-signiert) | Update-Manifest, Lizenz-Public-Key, Bug-Reports |
| Backend → Stripe | HTTPS + Webhook | Abo-Verwaltung (nur SaaS, optional) |
| Backend → SMTP | SMTP | Verifizierungsmails (optional, Fallback: Log) |
| Admin → Datei | StreamingResponse | XLSX-/ODS-/PDF-Export |

---

## 4. Lösungsstrategie

### Kernentscheidungen

1. **Layered Architecture**: Router → Service → Model. Keine direkten DB-Zugriffe in Routern; Geschäftslogik in `services/`.
2. **Schema-Trennung**: Pydantic-Schemas (Request/Response, `float` statt `Decimal`) getrennt von SQLAlchemy-Modellen.
3. **Ein Code-Stand, zwei Welten**: `DEPLOYMENT_MODE=onprem|saas` (`app/core/deployment.py`) steuert Bootstrap, Lizenz, Signup, Billing.
4. **Echte Mandantentrennung per RLS**: Jede mandantengebundene Tabelle hat eine PostgreSQL-Policy gegen `app.tenant_id`; zusätzlich „belt-and-suspenders" Tenant-Filter in der App (F-026).
5. **Historische Berechnungen**: Stundenänderungen tagesgenau über `working_hours_changes`; Soll/Ist respektiert Eintritt/Austritt-Fenster.
6. **Tagebasierter Urlaub** (Tagesprinzip §3 BUrlG): 1 freier Arbeitstag = 1 Urlaubstag.
7. **ArbZG eingebaut**: Echtzeit-Prüfung an allen Schreibpfaden (Ruhezeit, Pause, Nachtarbeit, Sonntag, Arbeitszeit-Blöcke mit Kappung vor, nach und zwischen den Blöcken) + dedizierte Compliance-Reports.
8. **Robuste Lizenz/Update-Kette**: Ed25519-signiert, mehrere akzeptierte Public-Keys (keine harte Rotation); Fehler → Read-Only statt Crash.
9. **Autonomer Scheduler**: APScheduler für tägliche Lifecycle-Jobs (kein externes Cron nötig).
10. **PWA**: Offline-fähige, installierbare Web-App.

---

## 5. Bausteinsicht

### 5.1 Ebene 1 – Gesamtsystem

```
praxiszeit/
├── frontend/          # React SPA (TypeScript + Tailwind + Vite)
├── backend/           # FastAPI Python-Backend (+ alembic/)
├── installer/         # Native Installer (linux/ windows/ macos/ + setup/ Avalonia-GUI)
├── e2e/               # Playwright End-to-End-Tests
├── prometheus/ grafana/  # Monitoring-Stack (Docker)
├── tools/             # build-release.sh, validate-release.sh, ...
├── docs/              # Architektur, Handbücher, Specs
├── praxiszeit-server.py  # Prozess-Orchestrator für Native-Betrieb (PG + uvicorn)
└── docker-compose.yml # Orchestrierung aller Services
```

### 5.2 Ebene 2 – Backend (`backend/app/`)

```
main.py        # App-Einstieg, Lifespan (Bootstrap, Holiday-Sync, Lizenz, Scheduler), Middleware-Stack, Router-Registrierung
config.py      # pydantic-settings (TOML + ENV), DEPLOYMENT_MODE, BETA_MODE, SERVE_FRONTEND
database.py    # Engine/SessionLocal + RLS-Kontext (Event-Listener re-applied nach commit)

core/          # deployment.py · license.py (Ed25519, Multi-Key) · updater.py (Manifest-Signatur, Host-Allowlist)
               # limiter.py (slowapi) · tenant_context.py

middleware/    # auth.py (get_current_user / require_admin / require_superadmin, RLS-Kontext)
               # csrf.py · license.py (LicenseReadOnlyMiddleware) · static_serving.py (SecurityHeaders, SPA-Fallback, RequestSizeLimit)

models/        # User · TimeEntry · Absence · ChangeRequest · VacationRequest · CompanyClosure
               # WorkingHoursChange (Vertrags-Snapshot inkl. Blöcke + Wechsel) · YearCarryover · VacationSupplement · OvertimePayout
               # PublicHoliday · ReducedDay · AbsenceReason · TimeEntryAuditLog · SecurityEvent · ImpersonationSession
               # Location · Workstation · ShiftPlan · ShiftSlot · ShiftAssignment · WorkstationQualification
               # Tenant (+Billing/Lifecycle) · SystemSetting · ErrorLog · SignupToken · SignupAuditLog · StripeEvent · TenantInvoice

schemas/       # Pydantic Request/Response

routers/  (33 Module, rund 227 Endpoints)
  auth · me · time_entries · absences · dashboard · holidays · change_requests · vacation_requests
  company_closures · journal · feedback · reports · import_xls · absence_reasons · reduced_days
  admin (Koordinator) → admin_users · admin_time_entries · admin_vacations · admin_change_requests
                        · admin_carryovers · admin_vacation_start · admin_settings · admin_updates · team_schedule
  admin_backups (nur on-prem, direkt in main.py)
  impersonation · shift_planning · error_logs · superadmin · billing · tenant_billing · public_signup

services/  (50 Domain-Services, Auszug)
  calculation_service       # Soll/Ist/Überstunden/Urlaubskonto — zentrale Autorität (get_weekly_hours_for_date)
  work_window_service       # Arbeitszeit-Blöcke: Kappung (Hülle + Lücken), Neukappung, Rohstempel-Erhalt
  work_blocks_service       # JSON-Form der Blöcke, derive_targets (Tagessoll aus Blöcken)
  reclamp_audit             # Sammelzeile der Arbeitszeit-Änderung, Grundtypen
  wh_change_service         # Rückwirkung einer Arbeitszeit-Änderung (Neukappung, Klassifikation, Schutzpaket)
  credit_override_service   # „Anerkennen" nicht angerechneter Zeit · presence_service # weiche Anwesenheits-Warnungen
  work_schedule_service     # eigene Arbeitszeit (Blöcke + Verlauf) für Mitarbeitende
  rest_time_service         # §5 Ruhezeit (11h, Warnung an allen Schreibwegen) · break_validation_service # §4 Pausen inkl. Satz 3 · arbzg_utils # §6 Nachtarbeit
  entry_guard_service       # Überschneidungen, Ende in der Zukunft · mixed_day_service # Misch-Tag neu klemmen
  closure_split_service     # Betriebsferien: #314-Neuaufteilung, Nachbuchen (Fenster, Arbeitszeit-Änderung)
  holiday_gap_service · rotation_service (Wechsel alle N Wochen) · milog_service · audit_chain_service · admin_change_audit
  export_service / ods_export_service / avv_generator   # XLSX/ODS/PDF
  holiday_service · special_days_service · type_colors_service · journal_service · timezone_service
  auth_service              # bcrypt (v=2), JWT, TOTP, Token-Revocation
  error_log_service · scheduler_service · lifecycle_service
  signup_service · stripe_service · plan_enforcement · tenant_metrics · metrics_refresh · mail_service · alerting · xls_import_service
```

### 5.3 Ebene 2 – Frontend (`frontend/src/`)

```
App.tsx        # BrowserRouter, ProtectedRoute (requiredRole), RouterAwareErrorBoundary (F-057)
main.tsx       # React-Einstieg

pages/
  Login · Signup · Verify · Privacy            # public
  Dashboard · TimeTracking · AbsenceCalendarPage · Profile · Help   # employee
  admin/  AdminDashboard · Users · UserJournal · ChangeRequests · Reports · AuditLog
          AdminAbsences · ErrorMonitoring · VacationApprovals · ImportXls · Settings · Billing

components/    # Layout · StampWidget · MonthlyJournal · ChangeRequestForm · DocViewer/DocDrawer/DocModal
               # BetaBadge · TrialBanner · OnboardingModal · FeedbackDialog · QrLinkModal · ConfirmDialog · ...
stores/        # authStore · systemStore (isBeta, deployment_mode) · typeColorsStore · uiStore (notifyStampChange)
contexts/      # ToastContext (severity-basierte Default-Dauer)
api/           # client.ts (Axios, /api, Auth-Interceptor, CSRF)
utils/         # arbzgWarnings · breakValidation · errorMessage (formatHoursHM) · specialDays · ...
```

> **Doku-Drift-Warnung:** Das In-App-Handbuch ist in `components/DocViewer.tsx` hartkodiert (nicht aus `docs/handbuch/*.md` geladen). Bei nutzersichtbaren Doku-Änderungen **beides** pflegen.

---

## 6. Laufzeitsicht

### 6.1 Login + RLS-Kontext

```
Browser → POST /api/auth/login (user, pw, optional TOTP)
  Backend: hash_verify (bcrypt v=2) → JWT(access, tid-Claim) + Set-Cookie(refresh, HttpOnly)
Browser → GET /api/dashboard (Bearer access)
  get_current_user(): JWT prüfen → token_version (Revocation) → set_tenant_context(db, tid)
  → SELECT läuft unter RLS-Policy (nur eigener Mandant sichtbar)
```

### 6.2 Zeiterfassung (Clock-out mit Lock + ArbZG)

```
POST /api/time-entries/clock-out
  lock_user_row()                    # Ankersperre auf die Person, vor jeder Zeilensperre
  _get_open_entry(with_for_update)   # Lock gegen Doppelklick-Race
  work_window_service.clamp()        # Puffer des Eintrags (grace_for_entry); Hülle + Lücken → uncredited_minutes,
                                     # Rohstempel erhalten, net_hours aus angerechneter Zeit
  rest_time_service / break_validation  # §5/§4-Warnungen in response.warnings
  → 200 + Warnungen  → Frontend: showArbzgWarnings(toast, warnings)
```

### 6.3 Urlaubsantrag → Genehmigung (4-Augen, optional)

```
MA: POST /api/vacation-requests/preview (Auswirkung anzeigen, schreibt nichts, #628)
MA: POST /api/vacation-requests (wenn vacation_approval_required)
Admin: POST /api/admin/vacation-requests/{id}/review (approve, optional edit)
  → bucht Tagessoll je Arbeitstag (Feiertage/WE ausgeschlossen, Tagesprinzip), Audit-Log-Eintrag
```

### 6.4 Lizenz-/Read-Only-Pfad (on-prem, BETA_MODE=False)

```
Lifespan: license.key lesen → Ed25519 gegen Public-Key-Liste prüfen
  gültig → normal · abgelaufen/ungültig → READ-ONLY (kein sys.exit!)
LicenseReadOnlyMiddleware: blockt POST/PUT/PATCH/DELETE (Login + Export bleiben offen)
```

---

## 7. Verteilungssicht

### 7.1 Docker Compose (5 Services)

```
┌───────────────────────── Docker Host ──────────────────────────┐
│  frontend (nginx, :80)   backend (uvicorn, :8000)   db (PG18)   │
│  prometheus (:9090, lokal)   grafana (via nginx /grafana/, IP-restr.) │
│  Volumes: postgres_data (persistent, §16!), grafana_data        │
│  Netz: praxiszeit-network (bridge)                              │
└─────────────────────────────────────────────────────────────────┘
        │ :80/:443  (optional docker-compose.ssl.yml-Overlay)
   Internet/LAN
```
- nginx: Reverse-Proxy `/api/`, SPA-Fallback, statische Assets (immutable), `/grafana/` IP-Allowlist, `/api/metrics` geblockt.
- DB-User: App = `praxiszeit_app` (RLS enforced), Migrationen = `praxiszeit` (Superuser).

### 7.2 Native Installer (ohne Docker)

- **`praxiszeit-server.py`** orchestriert PostgreSQL + uvicorn (start/stop/status/init/backup).
- **Linux**: `installer/linux/install.sh` → systemd-Service (non-root, Hardening), gebündeltes theseus-PG, Runtime-Libs via apt/dnf/zypper/pacman, Backup per systemd-Timer.
- **Windows**: `installer/windows/setup.bat` → NSSM-Dienst + separater PG-NetworkService-Dienst (EDB-PG, VC++-Runtime).
- **macOS**: analog Linux (`installer/macos/`); seit 1.29.0 nicht mehr gebaut und angeboten, der Code bleibt im Repo.
- **GUI-Installer**: `installer/setup/` (Avalonia / .NET 10), Wizard-basiert.
- **`SERVE_FRONTEND=True`**: FastAPI liefert das Frontend selbst (nginx entfällt); `/metrics` und Proxy-Header-Vertrauen deaktiviert.

### 7.3 Konfiguration (Auszug)

| Variable | Beschreibung | Default |
|----------|--------------|---------|
| `DATABASE_URL` | Postgres-Connection | – |
| `SECRET_KEY` | JWT-Signing (≥32 Zeichen, Validator) | – |
| `DEPLOYMENT_MODE` | `onprem` / `saas` | `onprem` |
| `BETA_MODE` | Lizenzprüfung aus | `True` (vor Paid-Release auf `False`!) |
| `SERVE_FRONTEND` | Native: Backend liefert SPA | `False` |
| `COOKIE_SECURE` | Refresh-Cookie nur HTTPS | `True` (ohne SSL `False`) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Laufzeit des Access-Tokens | `30` |
| `REFRESH_TOKEN_IDLE_HOURS` | Refresh-Cookie läuft nach so vielen Stunden ohne Nutzung ab (seit 1.29.0) | `12` |
| `REFRESH_TOKEN_EXPIRE_DAYS` | absolute Grenze ab der Anmeldung | `7` |
| `LOGIN_RATE_LIMIT` / `REFRESH_RATE_LIMIT` | slowapi-Grenzen (E2E erhöht sie) | `5/minute` / `10/minute` |
| `CORS_ORIGINS` | Erlaubte Origins | (gesetzt, nicht `*` in Prod) |
| `HOLIDAY_STATE` | Bundesland (holidays) | `Bayern` |
| `LICENSE_KEY_PATH` / `LICENSE_DEMO_EXPIRES_AT` | Lizenz (on-prem) | – |
| `ADMIN_USERNAME/EMAIL/PASSWORD` | Initial-Admin-Bootstrap | – |
| `STRIPE_*` / `MAIL_*` / `SLACK_WEBHOOK_URL` | SaaS/optional | – |

---

## 8. Querschnittskonzepte

### 8.1 Authentifizierung & Autorisierung
- JWT-Bearer (HS256, kurzlebig) + HttpOnly-Refresh-Cookie; optional **TOTP-2FA** (`pyotp`).
- **bcrypt** (v=2, passlib-wire-kompatibel; passlib wegen VULN-014 entfernt).
- RBAC: `get_current_user` / `require_admin` / `require_superadmin` als FastAPI-Dependencies.
- **Token-Revocation** über `user.token_version`.
- **Sitzung (seit 1.29.0):** `/auth/refresh` stellt jedes Mal ein neues Refresh-Cookie aus; es läuft nach `REFRESH_TOKEN_IDLE_HOURS` (12 h) ohne Nutzung ab, spätestens `REFRESH_TOKEN_EXPIRE_DAYS` (7 Tage) nach der Anmeldung (Claim `at`). Hintergrundabfragen (Polling, Tab-Rückkehr) verlängern die Sitzung nicht. Einschalten der 2FA meldet andere Sitzungen ab.
- **Passwortregel** (`core/password_policy.py`, eine Regel für Anlegen, Setzen, Wechsel und `reset-admin-password`): 10–128 Zeichen, Groß/klein/Ziffer, nicht in einer Liste gängiger Passwörter, keine naheliegenden Wörter (Praxis, Name, Benutzername, E-Mail, Praxisname). Nur beim Setzen geprüft.
- **Passwort-Rückfrage in offener Sitzung** nur über `auth.confirm_current_password` (eigenes Budget je Konto).
- **E-Mail-Adresse** (`core/email_rules.email_format_error`, eine lockere Regel für `UserCreate`, `PUT /admin/users/{id}`, `PUT /auth/profile` und das Start-Konto): Form name@domain inkl. Umlaute und interner Domains (`.local`, `.lan`), keine DNS-Prüfung. Geprüft wird nur eine geänderte Adresse, der Bestand sperrt nie. SaaS-Signup bleibt `EmailStr`.

### 8.2 Mehrmandantenfähigkeit & RLS
- `set_tenant_context(db, tid)` setzt `app.tenant_id` per `SET LOCAL`; `set_superadmin_context(db)` bypassed RLS. Event-Listener re-applied den Kontext nach `commit()` (SET LOCAL ist transaktionsgebunden).
- **Pflicht bei neuen Tabellen**: `tenant_id`-FK + RLS-Policy + Migration-Eintrag. **Pflicht bei neuen Endpoints/Sessions**: Kontext setzen, sonst 0 Rows.
- F-026: zusätzlich expliziter `Model.tenant_id == current_user.tenant_id`-Filter (list/lookup/delete).
- Default-Tenant-UUID (on-prem): `00000000-0000-0000-0000-000000000001`.

### 8.3 Lizenzierung & Beta
- `core/license.py`: **Liste** akzeptierter Ed25519-Public-Keys (`_PUBLIC_KEYS_PEM`) — neue Keys vorne ergänzen, alte nie entfernen. 3 Sync-Stellen (Python, GUI-Installer C#, Manifest-Trust-Root-Alias).
- `BETA_MODE=True` (Default) gated den kompletten Lizenz-Block; Frontend zeigt BETA-Badge. Fehler → Read-Only, nie Crash.

### 8.4 Datenbankmigrationen
- **Alembic**, aktuell **85 Migrationen** (`001`…`085`, `version_num varchar(32)`-Limit beachten).
- Wichtig: `…027` RLS-Umbau · `044` Audit-Logs · `042` paid_leave/Betriebsferien · `046` Halbtage · `047` receives_closures · `048` Arbeitszeit-Fenster · `067` Vertrags-Snapshot (#431) · `073` Arbeitszeit-Blöcke (Fenster-Spalten entfallen) · `074` verkürzte Tage · `075` Vertragsfelder im Snapshot · `076` Änderungsprotokoll nur anfügbar, Kette, Rohstempel (#537) · `077` Altbestand Halbtage · `078` Soll und Abwesenheitsstunden minutengenau · `079` Schichtpläne im Wechsel (#607) · `080` Arbeitszeit im Wechsel (`working_hours_changes.rotation`, #613) · `081` ergänzter Urlaub (`vacation_supplements`, RLS; Downgrade bricht ab, solange Zeilen existieren) · `082` einmalige Hinweise (`users.last_seen_notice`) · `083` ausgezahlte Stunden (`overtime_payouts`; Downgrade bricht bei Einträgen ab) · `084` Urlaub vor dem Start (`vacation_supplements.taken_before_days`; Downgrade bricht ab, solange Tage eingetragen sind)
- Migrationen auf Host erstellen + committen **vor** Container-Rebuild; gegen Prod-DB-Kopie testen.

### 8.5 ArbZG-Compliance
- **§3 über 10 h:** angerechnete Tagessumme, an allen Eingabewegen nur mit Begründung (`arbzg_utils.enforce_max_hours`, sonst 422), Mitarbeitende per Antrag; Ausstempeln und Anerkennen sperren nie, der XLS-Import überspringt den Tag. Die Begründung dokumentiert, sie macht nicht zulässig (§14).
- **§5 Ruhezeit** (11h, weiche Warnung an allen Schreibwegen in beide Richtungen), **§4 Pausen** (>6h → ≥30 min, >9h → ≥45 min, nie > 6 h am Stück ohne Pause — Satz 3, an allen Schreibwegen), **§6 Nachtarbeit**, **§9 Sonntag** (`sunday_exception_reason`), **Arbeitszeit-Blöcke** (Kappung vor, nach und zwischen den Blöcken; Rohstempel `raw_start/end_time` erhalten; weiche Anwesenheits-Hinweise `PRESENCE_*`).
- Dedizierte Admin-Reports: Ruhezeit-Verstöße, Sonntags-Summary, Nachtarbeit, Ausgleichsruhe, 24-Wochen-Durchschnitt.
- **§16 Änderungsprotokoll** `time_entry_audit_logs` (`source`/`action` je `varchar(40)`), Stand #537 (Migration 076). Was gilt — und was nicht:
  - **Inhalt:** je Zeile HMAC `row_hash` (Schlüssel aus `SECRET_KEY`, liegt nicht in der DB) über Inhalt, `created_at`, Rohstempel (`raw_start/end`, Anwesenheitsende, nicht angerechnete Minuten) und feste Kopien der Fremdschlüssel (`entry_ref`, `changed_by_ref`, `change_request_ref`). Eine Änderung ohne Schlüssel fällt bei der Prüfung auf.
  - **Löschung:** die Zeilen eines Mandanten werden täglich zu einer Kette versiegelt (`chain_seq`/`chain_hash`; das Kettenglied bindet auch die Hash-Version, eine versiegelte Zeile lässt sich also nicht zum „Altbestand“ herabstufen). Das gesiegelte Kettenende steht in `system_settings`. Eine entfernte versiegelte Zeile hinterlässt eine Lücke; legitime Löschungen (Art. 17, Aufbewahrungsfrist) schreiben einen gehashten Vermerk mit den entfernten Gliedern. Fehlt das Kettenende oder stimmt es nicht, wird es nie still neu angelegt: Versiegeln und Löschen sind gesperrt (Endlöschung → 409 mit Hinweis), bis die Verwaltung es nach Klärung bewusst neu setzt (Karte „Prüfung des Änderungsprotokolls“, mit Grund; gehashter Vermerk + `security_events` `audit_chain_reanchored`). Vermerke (`audit_rows_purged`, `dsgvo_purge`, `audit_chain_reanchored`) löscht `audit_chain_service.delete_rows` nie (`ProtectedAuditRows`); nur der Vermerk des Aufbewahrungs-Purges (`source='retention'`, betrifft allein die Person selbst) geht mit ihr, seine Glieder übernimmt der neue Vermerk. Die Endlöschung einer Verwaltungsperson lehnt `purge_blocker` mit 409 ab, solange sie solche Vermerke trägt (dauerhaft) oder Verwaltungsvorgänge/Art.-9-Nachweise mit eigener `user_id` jünger als 730 Tage sind (auch ab `deactivated_at`) — Hinweis: anonymisieren (Sicherheitsaudit 2026-11-28, B-1).
  - **Rechte:** das App-Konto `praxiszeit_app` darf die Tabelle nur lesen und anfügen (Trigger `pz_audit_guard` + entzogene Rechte); Scrub, Versiegeln und Löschen versiegelter Zeilen laufen über SECURITY-DEFINER-Funktionen (EXECUTE nur für das App-Konto). `pz_audit_seal` versiegelt nur lückenlos ab dem Kettenende, `pz_audit_delete` löscht nur versiegelte Zeilen bis zum Kettenende. Das Kettenende kann das App-Konto nicht direkt schreiben, löschen oder umbenennen (Trigger `pz_audit_head_guard`); es bewegt nur `pz_audit_set_head` — auf das höchste versiegelte Glied (Position und Hash), nie zurück, außer beim Neusetzen mit noch loser Vermerk-Zeile `audit_chain_reanchored` aus derselben Transaktion. Jede über `pz_audit_delete` entfernte Zeilen-id steht in `audit_log_tombstones`, jede je eingefügte in `audit_log_ids` (beide: nur die Eigentümerin hat Rechte; die id vergibt ein SECURITY-DEFINER-Trigger, keine aufrufbare Funktion); eine gelöschte Zeile lässt sich nie wieder einfügen — der Primärschlüssel von `audit_log_ids` erzwingt das auch gegen ein gleichzeitig laufendes Löschen, und neue Zeilen des App-Kontos müssen einen gegenwärtigen `created_at` tragen — ein alter Vermerk oder eine nach Art. 17 entfernte Zeile kehrt so nicht mit gültiger Prüfsumme zurück. `pz_audit_set_notes` lässt nur Leeren oder Anonymisieren zu (alte Notiz mit Teilen durch `[anonymisiert]` bzw. `deleted_<id8>` ersetzt) und entfernt nie eine Prüfsumme. Die Grenze für Altbestand ohne Prüfsumme (`system_settings.audit_legacy_cutoff`, älteste gehashte Zeile bzw. Zeitpunkt von Migration 076) hält die Migration je Mandant fest; ohne sie gilt jede ungehashte Zeile als verändert.
  - **Prüfung:** täglich 03:15 und per Knopf (Änderungsprotokoll → „Prüfung des Änderungsprotokolls"); Abweichung → `security_events` (`audit_integrity_failed`) + `error_logs`.
  - **Grenzen:** wer Datenbank-Eigentümer oder -Superuser ist, kann Trigger umgehen und Zeilen ändern oder löschen. Bei versiegelten Zeilen wird das erkannt, nicht verhindert; noch nicht versiegelte Zeilen (bis zu einem Tag) kann dieses Konto spurlos entfernen oder zurückdatieren — für das App-Konto sind sie durch die Rechte geschützt. Wer das App-Konto übernimmt, kann über die Protokollfunktionen versiegelte Zeilen löschen und selbst einen Vermerk dazu schreiben (der Schlüssel der Prüfsumme liegt bei der Anwendung); eine Löschung ohne Vermerk bleibt als Lücke erkennbar. Altbestand vor 076 ohne Prüfsumme bzw. mit vor 076 gelöschtem Eintrag oder Änderungsantrag ist nicht prüfbar und wird getrennt gemeldet. `time_entries` selbst trägt keine Prüfsumme; eine direkte Änderung am Eintrag ohne Protokollzeile erkennt die Prüfung nicht. Ein Wechsel von `SECRET_KEY` macht alle Prüfsummen unprüfbar.

### 8.6 DSGVO
- Betroffenenrechte: Auskunft/Export (Art. 15/20), Berichtigung (Art. 16), Löschung/Anonymisierung (Art. 17, Löschkandidaten), Verarbeitungs-/Consent-Audit (`signup_audit_logs`, überlebt Tenant-Löschung), AVV-PDF.
- **Art. 9**: Kalender-Endpoints maskieren `sick` → `absent` für Nicht-Admins.
- Strukturiertes Error-Logging mit PII-Scrubbing + 90-Tage-Purge.

### 8.7 Scheduler (autonom)
- APScheduler startet im Lifespan (deaktiviert unter pytest). On-Prem: Vacation-Audit-Purge, Error-Log-Cleanup (03:00), Feiertage nachziehen für das laufende/nächste Jahr und jedes Jahr mit Daten ohne gesetzliche Feiertage (03:05, nur on-prem, auch beim Start), Prüfung des Änderungsprotokolls (03:15, #537), geplantes Backup (stündlich :30); nur SaaS zusätzlich Tenant-Suspend/-Deletion und Billing-Suspends (seit 1.20.3). Jobs nutzen `set_superadmin_context`.

### 8.8 Sicherheits-Querschnitt
- Middleware-Stack (von außen nach innen, `main.py`): CORS → ClientIpContext → TrustedHost → SecurityHeaders (CSP, X-Frame-Options, HSTS, `Cache-Control: no-store` für `/api/*`) → RequestSizeLimit (2 MB; XLS-Import und Feedback-Versand 6 MB je Anfrage, die XLS-Datei selbst höchstens 5 MB) → GZip → Impersonation-Read-Only → License-Read-Only → CSRF (Double-Submit) → InputGuard.
- **Eingabeprüfung** (`core/input_guard.py`, nur `/api`): Steuerzeichen, einzelne UTF-16-Surrogate, `NaN`/`Infinity`/Überlauf und Datumswerte außerhalb 01.01.1900–31.12.2100 (nur unter Datumsnamen) → 422 statt 500; Validierungsfehler geben den Eingabewert nicht zurück.
- Rate-Limiting (slowapi): Login 5/min, Refresh 10/min; Feedback 10/h; Signup 5/h.
- Update-Kette: HTTPS-only, Host-Allowlist, Manifest-Ed25519-Signatur, Anti-Rollback, SHA256-Verify.

### 8.9 Fehlerbehandlung & UI-Konventionen
- Backend: `HTTPException` mit deutschsprachigen Meldungen; 5xx werden in `error_logs` erfasst (Fingerprint-Dedup).
- Frontend: Toasts (severity-basierte Dauer), `showArbzgWarnings(...)`, `formatHoursHM()`, ConfirmDialog statt `alert()`.

### 8.10 Feiertage
- Bibliothek `holidays` (16 Bundesländer; ersetzt workalendar, #270; die Quelle heißt in der Datenbank weiter `workalendar`). Beim Start und täglich 03:05 (on-prem) entstehen die gesetzlichen Feiertage für das laufende und das nächste Jahr sowie für jedes Jahr mit Daten, das noch keine hat (abgeschlossene Jahre nur Protokollhinweis); der Bundesland-Wechsel erzeugt alle Jahre mit Daten neu. Eigene Feiertage anlegen/verschieben/löschen und der Bundesland-Wechsel buchen betroffene Betriebsferien neu und teilen sie bei #314 neu auf; der Nachtrag beim Start und um 03:05 stößt nur die Neuaufteilung an. Custom-Holidays mandanten-scoped.

---

## 9. Architekturentscheidungen (ADR)

| ADR | Entscheidung | Begründung / Konsequenz |
|-----|--------------|--------------------------|
| 001 | **FastAPI** statt Django/Flask | Auto-OpenAPI, async, Pydantic |
| 002 | **Zustand** statt Redux | Minimaler Boilerplate, Server-State per-Page gefetcht |
| 003 | **Username-Login**, E-Mail optional | Praxisinterne Systeme ohne echte Mailadressen |
| 004 | **Ein DB-Eintrag pro Abwesenheitstag** | Feiertage/WE automatisch ausgeschlossen, tagesgenaue Stundenhistorie |
| 005 | **Mandantentrennung per PostgreSQL-RLS** (+ App-Filter F-026) | Echte Isolation; „belt-and-suspenders" gegen Kontext-Fehler |
| 006 | **Ed25519-Lizenz mit Key-Liste** (keine harte Rotation) | Bestandslizenzen + neue Shop-Lizenzen bleiben gültig; reale Produktiv-Ausfälle vermieden |
| 007 | **Lizenz-/Update-Fehler → Read-Only statt `sys.exit`** | Login-Totalausfall verhindern (1.5.x-Postmortem) |
| 008 | **`BETA_MODE` Schalter** | Beta ohne Lizenzzwang, reversibel; Build-Script erzwingt Bewusstsein |
| 009 | **`DEPLOYMENT_MODE` onprem/saas** | Ein Code-Stand, getrennter Bootstrap/Billing/Signup |
| 010 | **Native Installer mit gebündeltem PostgreSQL** (theseus/EDB) | Kundeninstallation ohne Docker/Internet-Zwang |
| 011 | **Tagebasierter Urlaub** (Tagesprinzip §3 BUrlG) | Rechtskonform; 1 Arbeitstag = 1 Urlaubstag, Halbtag = 0,5 |
| 012 | **Arbeitszeit-Fenster mit Rohstempel-Erhalt** (#201) | Salden mit gekappter Zeit, §16-konforme Rohdaten bleiben erhalten |
| 013 | **Arbeitszeit-Blöcke im Vertrags-Snapshot**, Soll beim Schreiben materialisiert, Neukappung mit Schutzpaket (1.20.0) | Eine Pflegestelle für Soll und Kappung; `calculation_service` bleibt unverändert; rückwirkende Verkürzung nur mit Grund (§ 106 GewO), nicht angerechnete Zeit sichtbar und anerkennbar |

---

## 10. Qualitätsszenarien

### 10.1 Korrektheit
| Szenario | Stimulus | Reaktion |
|----------|----------|----------|
| Rückwirkende Stundenänderung | Admin ändert Teilzeit ab 01.03. | Soll ab März mit neuen Stunden, ältere Monate unverändert |
| Feiertag im Urlaub | Urlaub über Ostern | Karfreitag/Ostermontag nicht als Urlaubstag gezählt |
| Eintritt/Austritt | MA tritt zum 15. ein | Kein Soll vor `first_work_day`, keine Phantom-Überstunden |

### 10.2 Sicherheit
| Szenario | Stimulus | Reaktion |
|----------|----------|----------|
| Kein Token | API-Call ohne JWT | 401 |
| Rolle | Employee ruft Admin-Endpoint | 403 |
| Mandant | Tenant A fragt Daten von Tenant B | 0 Rows (RLS) + 404 (App-Filter) |
| Lizenz abgelaufen | Schreib-Request (on-prem) | 403 Read-Only; Login/Export bleiben |

### 10.3 Performance / Robustheit
| Szenario | Last/Stimulus | Ziel |
|----------|---------------|------|
| Admin-Übersicht | N Mitarbeiter | 1 Call (`users-overview`, kein N+1) |
| Doppel-Klick Stempeln | gleichzeitige Requests | Serialisiert (`with_for_update`) |
| Ungültige Lizenz | Key-Rotation defekt | Read-Only statt Crash |

---

## 11. Risiken und technische Schulden

| Punkt | Schwere | Status / Maßnahme |
|-------|---------|-------------------|
| **`BETA_MODE=True`** im Auslieferungsstand | Hoch | Vor erstem Paid-Release auf `False` (Build-Script warnt) |
| Native: Fremd-PostgreSQL auf `:5432` (#174) | Niedrig | Unix: socket-only. Windows: erkannt (`pg_cluster_state`, Exit 78, keine Neustart-Schleife) und der Port über `[database] port` einstellbar |
| Native: Rolling-Distros libxml2 ≥2.14 (#177) | Mittel | theseus-PG braucht `libxml2.so.2`; Fail-Fast vorhanden, Bundle-Fix offen |
| Carryover für `track_hours=False` (#191) | Niedrig | Jahresabschluss-Übertrag für Mitarbeitende ohne Stundenzählung offen |
| Employment-Window-Filter an 6 Stellen | Niedrig | Tech-Debt: gemeinsamer Per-Tag-Helper statt 6 Filterstellen |
| Doku-Drift `DocViewer.tsx` ↔ `docs/handbuch/*` | Niedrig | Bei Doku-Änderungen beides pflegen |
| SaaS-Roadmap (#100) | – | 8-Phasen-Umbau; Phase 0–4/6 umgesetzt, Rest offen |
| ~~`workalendar` unmaintained (VULN-014)~~ | erledigt | durch `holidays` ersetzt (#270) |
| `SERVE_FRONTEND` + Self-Signed → SW-Registrierung (#84) | Niedrig | Chrome-PWA-Limitierung dokumentiert |

> Veraltete Einträge der v1.0-Fassung („keine E2E-Tests", „CORS auf `*`", „kein Rate-Limiting") sind erledigt: Stand 1.30.2 **über 8000 Backend-Tests** (`pytest --collect-only`: 8201 in 448 Testdateien; SQLite-Suite plus 23 PostgreSQL-Dateien für RLS, Nebenläufigkeit, Migrationen, Art.-17-Purge) **/ rund 2050 Frontend-Vitest-Fälle / rund 160 E2E-Tests**, CORS gesetzt, slowapi aktiv.
>
> **CI:** `.github/workflows/cross-tenant-ci.yml` läuft bei jedem Pull Request und bei jedem Push auf `master` (Pfadfilter `backend/**`) gegen **PostgreSQL 18** und fährt die SQLite-Suite plus die PostgreSQL-Integrationstests. `.github/workflows/validate-macos.yml` prüft einen bewusst gebauten macOS-Tarball, nur noch von Hand (macOS wird seit 1.29.0 nicht mehr ausgeliefert). Nicht von den Actions abgedeckt sind **Frontend** (tsc, ESLint, Vitest, Vite-Build), **E2E**, der **Doku-Abgleich** (`scripts/check-doc-sync.sh`) und die **nativen PostgreSQL-Lifecycle-Tests** — diese fährt `scripts/local-ci.sh` lokal.

---

## 12. Glossar

| Begriff | Definition |
|---------|------------|
| **Soll-/Ist-/Überstunden** | Vertragsstunden/Tag · erfasste Zeit · Differenz (Saldo) |
| **Urlaubskonto** | Anspruch (anteilig `30 × Arbeitstage/5`) minus genutzter Urlaub, tagebasiert |
| **Carryover** | Jahresübertrag (Überstunden + Resturlaub) |
| **Ergänzter Urlaub** | Zusätzliche Urlaubstage für genau ein Jahr („Urlaub ergänzen“, Tabelle `vacation_supplements`), meist nach dem Hinweis „Mindesturlaub“; der Hinweis selbst ändert keine Zahl |
| **Urlaub vor dem Start** | Vor der Einführung von PraxisZeit genommene Tage, eine Zahl je Person und Jahr (`taken_before_days`); zählt als Verbrauch (#627) |
| **Voraussichtlicher Übertrag** | Rest des offenen Vorjahres, der in Buchungsprüfung, Karte „Urlaub“ und Antragsvorschau schon mitzählt; der gespeicherte Übertrag entsteht erst mit dem Jahresabschluss |
| **Wechsel alle N Wochen** | Arbeitszeit mit festem Rhythmus über 2–12 Wochen in einer Verlaufszeile (`working_hours_changes.rotation`) |
| **Betriebsferien** | Admin-definierte Schließzeit; bucht Urlaub/bezahlte Freistellung für teilnehmende MA |
| **Arbeitszeit-Fenster** | Soll-Start/-Ende je Wochentag; kappt Stempel auf `[Soll−Puffer, Soll+Puffer]` (#201, bis 1.19.x; ab 1.20.0 als Einblock-Altbestand „Arbeitszeit-Fenster (Altbestand, nur Kappung)") |
| **Arbeitszeit-Block** | Vertraglicher Zeitraum „von–bis" je Wochentag (bis zu 3, ab 1.20.0); Tagessoll = Σ Blöcke − Pause; Zeit vor, nach und zwischen den Blöcken wird bis auf den Puffer nicht angerechnet (Hülle: Rohstempel in `raw_*`, Lücke: `uncredited_minutes`) |
| **Ruhezeit** | §5 ArbZG: 11h zwischen zwei Schichten |
| **RLS** | Row-Level-Security (PostgreSQL): mandantengebundene Zeilenfilterung |
| **Tenant / Mandant** | Isolierter Kunde; `tenant_id` an allen mandantengebundenen Tabellen |
| **Superadmin** | Benutzer ohne `tenant_id`; mandantenübergreifend (SaaS) |
| **BETA_MODE** | Schalter, der die Lizenzprüfung vollständig deaktiviert |
| **DEPLOYMENT_MODE** | `onprem` (Single-Tenant) vs. `saas` (Multi-Tenant) |
| **pzweb** | Hersteller-Plattform für Lizenz, Updates, Bug-Tracking |
| **PWA / JWT / ADR** | Progressive Web App · JSON Web Token · Architecture Decision Record |

---

*Dieses Dokument folgt dem arc42-Template v8.2 (https://arc42.org). Mermaid-Diagramme rendern direkt auf GitHub.*
