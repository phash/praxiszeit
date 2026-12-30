# CLAUDE.md – PraxisZeit

**Repo:** https://github.com/phash/praxiszeit
**Stack:** React 19 + TypeScript + Tailwind 4 / FastAPI (Python 3.12) + PostgreSQL 18
**Deployment:** Docker Compose (Entwicklung/Prod) ODER Native Installer (Kundenserver)
**Aktuelle Version:** 1.30.2 (Stand 2026-12-30)
**Lizenz/Updates:** ausgeliefert über [pzweb](https://github.com/phash/pzweb) — `praxiszeit.mr-development.de` (Shop) + `updates.mr-development.de` (Update-Server)

> Regeln in Kurzform (Regel · Helfer/Datei · Test · Grund). Hintergrund, Fallgeschichten und ausführlicher Wortlaut: [docs/CLAUDE-HISTORIE.md](docs/CLAUDE-HISTORIE.md).

---

## Schnellreferenz

### Dev-Start
```bash
docker compose up -d          # Frontend :80 (Backend ohne Host-Port; /docs nur im Container-Netz und nur mit ENVIRONMENT=development)
docker compose down
```

### Struktur
- `backend/app/`: `routers/` (HTTP, Sperren, Tenant-Filter) · `services/` (Fachlogik; Soll/Ist `calculation_service`, Kappung `work_window_service`, Arbeitszeit-Änderung `wh_change_service`, Exporte `export_service`/`ods_export_service`, `journal_service`) · `models/` · `schemas/` (Pydantic, `response_model` filtert) · `core/` (Lizenz, Updater, DB-Fehler, Deployment-Modus) · `config.py` (Einstellungen) · `../alembic/versions/` (Migrationen, Rev-ID ≤ 32 Zeichen)
- `frontend/src/`: `pages/` (+ `pages/admin/`) · `components/` (u. a. `DocViewer.tsx` = Kurzanleitungen + `SchnellstartAdmin`) · `handbuch/` (grafisches Handbuch: Inhalt `content/`, Komponenten, Generator-Bausteine; Seite `pages/Help.tsx`) · `utils/` (Frontend-Zwillinge der Backend-Regeln, z. B. `workBlocks.ts`) · `stores/` (auth/system/ui) · `api/client.ts`
- `e2e/` (Playwright, `tests/tenant-settings/` = mandantenweite Schalter) · `scripts/` (`local-ci.sh`, `check-doc-sync.sh`) · `tools/` (`build-release.sh`, `validate-release.sh`, `win-test/`, `migration-073/`) · `installer/` (linux/windows/setup .NET) · `praxiszeit-server.py` (nativer Prozessmanager)

### Prod-Deployment (Docker)
**Nur Manuel deployt – Claude führt diesen Befehl nicht aus.**
```bash
ssh manuel@192.168.178.44 "cd /opt/praxiszeit/praxiszeit && sudo ./deploy.sh"
```
→ Details: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)

### Native Installer · Build · Release

Build der Release-Pakete (`tools/build-release.sh` — Native-Tarbälle/Windows/Docker), der Cross-Platform-GUI-Installer und die pzweb-Auslieferung sind ausgelagert → **[docs/BUILD-RELEASE.md](docs/BUILD-RELEASE.md)**.
Native-Laufzeit, PostgreSQL, Windows-Installer, SSL, systemd → **[docs/NATIVE-BETRIEB.md](docs/NATIVE-BETRIEB.md)**.
- **Win-Emulator nach Host-Ruhezustand:** Docker startet `praxiszeit-windows` neu, der Lauf beginnt von vorn (ISO-Download). Fehlendes Ergebnis ≠ hängt → `docker inspect … StartedAt` prüfen.

### Tests
```bash
cd e2e && npx playwright test                                    # E2E (rund 170 Tests)
# Backend Unit (7000+ Tests) — Wegwerf-Container gegen den aktuellen Code, SQLite, die PG-Dateien ausgeschlossen:
rm -f backend/test.db backend/test.db-wal backend/test.db-shm; docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD/backend":/app -w /app \
  -e SECRET_KEY=$(python3 -c 'import secrets;print(secrets.token_hex(32))') -e ADMIN_EMAIL=ci@example.invalid \
  -e ADMIN_PASSWORD=LocalCiDummy2025X -e APP_DB_USER=ci -e APP_DB_PASSWORD=ci -e ENVIRONMENT=development \
  -e CORS_ORIGINS=http://localhost -e DATABASE_URL=sqlite:////tmp/t.db -e TZ=Europe/Berlin praxiszeit-backend \
  python -m pytest tests/ -q -p no:cacheprovider --ignore=tests/test_tenant_rls.py --ignore=tests/test_073_migration_pg.py \
  --ignore=tests/test_net_hours_parity_pg.py --ignore=tests/test_reclamp_concurrency.py --ignore=tests/test_handbuch_seed_pg.py \
  --ignore=tests/test_year_closing_lock_pg.py --ignore=tests/test_credit_override_bulk_pg.py --ignore=tests/test_concurrency.py --ignore=tests/test_074_reduced_days_pg.py --ignore=tests/test_075_contract_history_pg.py \
  --ignore=tests/test_076_audit_chain_pg.py --ignore=tests/test_077_legacy_half_day_pg.py --ignore=tests/test_078_exact_soll_pg.py --ignore=tests/test_generator_overtime_savepoint_pg.py --ignore=tests/test_pg_log_privacy_pg.py --ignore=tests/test_shift_rotation_pg.py --ignore=tests/test_080_rotation_pg.py --ignore=tests/test_081_vacation_supplements_pg.py --ignore=tests/test_holiday_sync_data_years_pg.py --ignore=tests/test_082_last_seen_notice_pg.py --ignore=tests/test_083_overtime_payouts_pg.py --ignore=tests/test_084_vacation_taken_before_pg.py --ignore=tests/test_085_max_hours_reason_pg.py
docker compose exec backend pytest tests/test_tenant_rls.py -v   # RLS Integration (22 Tests, gegen Dev-PG)
docker compose exec backend pytest tests/test_cross_tenant_api.py -v  # App-Layer Tenant-Filter (F-026)
docker compose exec backend pytest tests/test_concurrency.py     # Postgres-only Race-Tests
cd frontend && npm test                                          # Vitest Utils-Tests
```
- **Referenzrechner `tests/test_reference_calc.py`** (+ `tests/refcalc/`, ca. 40 s, läuft im SQLite-Lauf mit; eigene App-Datenbank, Login-Grenze nur für die Moduldauer aus, **nie Spaltentypen der Metadaten tauschen** — SQLAlchemy merkt sich Bindeparameter beim ersten Gebrauch, danach finden Folgetests ihre Zeilen nicht, R5-F-01): `refcalc.py` ist allein aus BERECHNUNGEN/GLOSSAR geschrieben und wird mit der App verglichen (Doku-Fälle, Zufallslauf mit festem Seed, #314-Reihenfolgen; Uhr für App und Referenz fest `driver.NOW`). Rot nach einer bewussten Regeländerung → zuerst Doku, dann `refcalc.py` an die Doku anpassen, nie an die App. `tests/refcalc/rechenbeispiele.json` ist eine Kopie fürs Backend-Image (Abgleich `test_handbuch_rechenbeispiele.py::test_refcalc_copy_matches_handbook` im Repo-Lauf; nach Handbuch-Änderung neu kopieren).
- **Dependency-Audit** (Dependabot allein reicht NICHT): `docker run --rm -v "$(pwd)/backend/requirements.lock":/r.txt:ro python:3.12-slim sh -c "pip install -q pip-audit && pip-audit --require-hashes --disable-pip -r /r.txt"` (ausgeliefert wird das Lock; `requirements.txt` enthält nur Bereiche und nennt bekannte, noch nicht behobene Funde) + `npm audit` in `frontend/`, `tools/`, `e2e/`.
- All-in-one: `bash scripts/local-ci.sh` (Doku-Abgleich `scripts/check-doc-sync.sh all`, backend pytest split SQLite/Postgres, **native PG-Lifecycle**, vitest, tsc (Frontend + `e2e/`, #503), eslint, vite build, e2e).
- **CI = `tb-ci` auf testbox** (GitHub Actions seit 2026-11-17 abgeschaltet, `disabled_manually`): tb-ci (registriert mit `workflows=cross-tenant-ci.yml`) fährt `.github/workflows/cross-tenant-ci.yml` per `act` für jeden neuen Commit auf Branches/PRs und setzt den Commit-Status `tb-ci` — gegen **PostgreSQL 18** (App-Verbindung als `praxiszeit_app`, nie als Tabellen-Eigentümer — Eigentümer sind von RLS ausgenommen); `validate-macos.yml` ist wie alle Workflows abgeschaltet, nur nach Wiedereinschalten von Hand (`workflow_dispatch`) startbar (macOS wird nicht mehr ausgeliefert). `local-ci.sh` bleibt nötig: Frontend, E2E und den Doku-Abgleich fährt der Workflow NICHT (die nativen Tests laufen dort im SQLite-Schritt mit). (→ docs/CLAUDE-HISTORIE.md#tests)
- **⚠️ E2E braucht erhöhte Auth-Rate-Limits:** vor dem Lauf `LOGIN_RATE_LIMIT=10000/minute REFRESH_RATE_LIMIT=10000/minute DATA_EXPORT_RATE_LIMIT=10000/day` in `.env` + `docker compose up -d backend` (`docker-compose.yml` reicht `${LOGIN_RATE_LIMIT:-5/minute}` durch). Mit den Prod-Defaults (`5/minute`, `10/minute`, `5/day`) bricht `local-ci.sh` vor dem E2E-Schritt ab bzw. → HTTP-429-Sturm, Login-POST → `waitForURL`-60s-Timeout.
- **⚠️ E2E nur gegen einen Stack auf Port 80:** Fixtures und Specs setzen `http://localhost` fest (Refresh-Cookie, `import-xls.spec.ts`); `E2E_BASE_URL` allein reicht nicht → sonst ~145 Folgefehler. Auf testbox eigenen Stack an `127.0.0.1:80` binden; ist Port 80 belegt, Playwright im Container mit `--network container:<frontend-container>`.
- **⚠️ Vitest hängt mit Default-`forks`-Pool** (Node 24 + vitest 4: `Failed to start forks worker … Timeout waiting for worker to respond`, `Test Files no tests`) → `npx vitest run --pool=threads` (einzeln `npx vitest run <datei> --pool=threads`; hängt `scripts/local-ci.sh`, Pool dort gleich setzen). **Speicher knapp (Exit 137 = OOM-Killer, kein Testfehler):** Vollsuite mit `--pool=threads --maxWorkers=2`; vitest, pytest, Playwright und `docker build` nie gleichzeitig.
- **Vitest im Container: Repo-Wurzel einbinden** (`-v "$PWD":/repo -w /repo/frontend`), nicht nur `frontend/` — Handbuch-Tests lesen `docs/BERECHNUNGEN.md` (sonst ENOENT).
- **⚠️ Backend-Suite ~22–24 Uhr UTC = Mitternachts-Flakes** (`date.today()` Container-UTC vs. `now_local()` Europe/Berlin; clock/create/break_waiver-Tests) → Suite mit `-e TZ=Europe/Berlin` fahren.
- **⚠️ Tests mit Ende „heute“ scheitern vor dieser Uhrzeit** (A1-09-Sperre gegen ein Ende in der Zukunft) → Uhr festnageln (`tests/test_endpoints.py::_freeze_evening`); vor einem Release die Suite einmal vormittags fahren.
- **⚠️ Feste Daten gegen „heute“-abhängige Regeln laufen ab** (vergangene Tage 409 S1-01, Storno nur vor Beginn, offene Schließungen, YTD-Cutoff nur im laufenden Jahr #313; R1-X-01) → „heute“ per autouse-Fixture festnageln (`tests/wh_change_helpers.freeze`, Muster `test_reduced_days_booking.py::_frozen_today`) oder Daten relativ bilden; Vitest `vi.setSystemTime`/relativ zu `new Date()`, E2E über `e2e/helpers/date.helper.ts`. Gegenprobe: Backend-Image + apt `faketime libfaketime`, `-e LD_PRELOAD=/usr/lib/x86_64-linux-gnu/faketime/libfaketime.so.1 -e "FAKETIME=@2027-01-04 10:00:00" -e FAKETIME_DONT_FAKE_MONOTONIC=1` (Datei-mtime bleibt echt → Sicherungs-Aufräumtests scheitern bei großem Zeitsprung, kein Befund).
- **Windows-Release-Test:** Emulator `tools/win-test` in vier Läufen (update, fresh, portchange + `restore-backup.bat`, update mit finalem Paket), jeweils vorher `down -v`. Härtungs-Sonde: `HP_FAILS=0` = bestanden. FAIL-Zeilen in `*_AUFGEWEICHT` sind die gewollte Gegenprobe.
- Nach nginx.conf / Frontend-Änderungen: `docker compose build frontend && docker compose up -d frontend`
- **SQLite sieht abgebrochene PG-Transaktionen nie:** Schreibpfade mit rohem SQL (`text(...)`, `pg_*`-Funktionen) brauchen einen `_pg`-Test; der Release-Smoke führt jeden geänderten Schreibpfad einmal auf einer echten PG-Installation aus (alte Version mit Daten befüllen, updaten, Funktion ausführen).
- **Version-Smoke-Test:** `GET /api/system/info` → `version` (überall: Docker, nativ, Windows). `/api/health` liefert keine Version; `/openapi.json` nur ohne `ENVIRONMENT=production` (Docker: HTML bzw. 404).
- **⚠️ `validate-release.sh` smoke-testet NUR `postgres`/`initdb`, KEINEN echten Login/keine API** → nach JEDEM Dependency-Bump oder Installer-Change echten Login auf einem REALEN Host prüfen (nativ auf [[reference_test-box-131]] via `install.sh` + Browser/`curl POST /api/auth/login`, oder Docker-Bundle). Unit-Tests + validate-release reichen NICHT (1.8.5–1.8.10-Hotfix-Kette).

### E2E-Patterns (Playwright)
- **Mit `TZ=Europe/Berlin` fahren** (`scripts/local-ci.sh` setzt es; lokal `TZ=Europe/Berlin npx playwright test …`) — sonst rechnen die Specs „heute" in UTC (`time-tracking.spec.ts`).
- **`page.goto()` verliert den In-Memory-Access-Token** → Re-Auth per Refresh-Cookie; HTTP-Deployments brauchen `COOKIE_SECURE=false`. Remote: `test.use({ ignoreHTTPSErrors: true })`, `--output=/tmp/...`. Toasts nicht asserten → auf neue Tabellenzeile warten.
- **Locators in `<main>` scopen** (Hilfe-Sidebar dupliziert Texte): `page.locator('main').getByText(...)`.
- **Werktag-Datum:** `weekdayFromNow(n)` aus `helpers/date.helper.ts` statt `daysFromNow(n)` (überspringt Wochenende, Feiertage, 24./31.12.); keine eigene Datumslogik in Specs.
- **`<select>`-Optionen:** `toBeAttached({ timeout: 10000 })` statt `toBeVisible()`.
- **DB-State-Tests:** Unique-Note-Marker (`E2E-${Date.now()}-${random}`) + `filter({ hasText: uniqueNote })` statt `.first()`.
- **Cleanup-Fixtures:** `createTimeEntry`, `createAbsence`, `createChangeRequest`, `createVacationRequest` aus `e2e/fixtures/test-data.fixture.ts` (teardown-DELETE) statt `employeeApi.post(...)`.
- **XLS-Test-Fixtures:** `e2e/test-data/timerec_*.xls` liegen im Repo (regenerierbar via xlwt im Backend-Container).
- **Fehler-Monitoring-Spec braucht einen echten 5xx:** `POST /api/billing/portal` ohne Stripe → 503 „Zahlungsabwicklung nicht konfiguriert" (Betriebszustand). Nie einen Programmfehler als Testgrundlage nehmen. (→ docs/CLAUDE-HISTORIE.md#e2e)
- **Mandantenweite Einstellungen (#451, B9):** Specs, die eine umschalten (`grace-setting.spec.ts`, `vacation_approval_required`, `holiday_state`, `closure_overtime_after_vacation`), liegen in `e2e/tests/tenant-settings/`: Projekt `tenant-settings` mit `dependencies: ['chromium']` UND `workers: 1` (Dateien einzeln nacheinander, sonst Wettlauf); scheitert „chromium", stehen sie als „did not run". Flags vieler Dateien (`shift_planning_enabled`, `vacation_approval_required`) setzt `e2e/global-setup.ts`/`global-teardown.ts` (`OWNED_SETTINGS`) für den ganzen Lauf — umschalten dürfen sie nur Specs in `tests/tenant-settings/` und `shift-planning-flag-off.spec.ts`, die danach den Setup-Wert zurückschreiben. Negativtest „Feature aus → 404" in eigene Spec mit Projekt-`dependencies`. Wert im `finally`/`afterEach` zurückschreiben. Allein: `npx playwright test tests/tenant-settings/grace-setting.spec.ts --no-deps`. (→ docs/CLAUDE-HISTORIE.md#e2e)

### Frontend-Component-Tests (Vitest + RTL)
- `vite.config.ts` test-block: `environment: 'jsdom'` + `setupFiles: ['./src/test/setup.ts']`.
- `src/test/setup.ts`: jest-dom matchers, afterEach-cleanup, **focus-trap-react Mock** (jsdom liefert 0×0 aus `getBoundingClientRect()` → `tabbable` rejected alle Nodes).
- Fake-Timer-Tests + click: `fireEvent.click()` statt `userEvent.click()` (Pointer-Delays racen mit `vi.advanceTimersByTime`).
- Komponenten, die im `useEffect` laden, nicht von einer instabilen `useToast()`-Referenz abhängig machen (Re-fetch-Loop → Worker-Crash) — einmalig auf Mount (`[]`-Deps).
- **Fokusfalle im Test:** der globale Mock macht `FocusTrap` zum Fragment — ob ein Dialog in einer EINGESCHALTETEN Falle liegt, prüft ein lokaler Mock von `./DialogFocusTrap` mit `data-active` (`Layout.focus.test.tsx`, `DocDrawer.test.tsx`); das Verhalten selbst belegt nur der Browser.
- **Overlays (R4-C-01..03):** Panels aus dem Handy-Menü über `Layout.openFromMenu` öffnen (Menü zu, Fokus-Rückgabe auf „Menü öffnen“); jedes `aria-modal` braucht `DialogFocusTrap`; beim Öffnen nie `visibility` übergehen lassen (Anfangsfokus scheitert still, `DocDrawer`); Falle beim Ausblenden ausschalten, bevor der Fokus zurückgeht.
- **Tailwind v4 erzeugt unbekannte Klassen still nicht** (R4-C-04: `z-modal`, `animate-in`): z-Klassen nur Zahl/`[…]`, Animationen nur eingebaute oder eigene `@keyframes` in `index.css` — Wächter `src/test/tailwindClasses.test.ts`.

### Dev-Workflow Fallstricke
- **`.env`-Drift:** ohne `APP_DB_PASSWORD`, `ENVIRONMENT` oder `GRAFANA_ADMIN_PASSWORD` bricht Compose ab (`required variable … is missing`); `POSTGRES_*`, `SECRET_KEY` und `ADMIN_*` müssen ebenfalls gesetzt sein, dort bricht Compose aber nicht ab (siehe `.env.example`).
- **Backend-Container ist gebaut** (kein Host-Volume): nach Edits `docker compose cp <host-file> backend:/app/<path>` VOR `pytest`; Prod: `docker compose build backend && docker compose up -d backend`.
- **Frontend `node_modules` (und ggf. `dist/`) ist root-owned** → Host-`npm install` EACCES; `docker run --rm -v $(pwd)/frontend:/app -w /app node:22-alpine sh -c "npm install --silent && ..."`. `npx tsc --noEmit`, `npm run build`, `npm test -- --run` laufen ohne install. Gemischte Owner → als root installieren + im selben Lauf `chown -R <uid>:<gid> node_modules package.json package-lock.json` (auch `tools/`).
- **Test-Stratifizierung:** Unit-Tests laufen gegen SQLite (conftest.py). Immer die Postgres-Dateien per `--ignore=` ausschließen (Liste: Testbefehl oben = `scripts/local-ci.sh`; `cross-tenant-ci.yml` schließt zusätzlich `test_purge_user_postgres.py` und `test_invalid_uuid_postgres.py` aus; neue `_pg`-Datei an allen drei Stellen ergänzen) — sonst `OperationalError`-Kaskade in der geteilten SQLite-Engine. Native-/Deploy-Tests (`backend/tests/test_native_pg_lifecycle.py`, `test_native_restore.py` inkl. `restore-backup.bat`, `test_native_pg_port.py`, `test_native_security_hardening.py`, `test_backup_mac.py`, `test_native_log_audit.py`, `test_native_backup.py`, `test_windows_scripts.py`, `test_linux_installer_root_ops.py` (SR-01; echter Lauf: `bash tools/linux-installer-test/run.sh`), `test_macos_installer_root_safety.py` (SR-02, nur statisch + Funktionsauszüge) — sie laden `../praxiszeit-server.py` bzw. `installer/` —, `test_collection_routes_frontend.py` (liest `frontend/src`), dazu `test_audit_1107_repo_config.py`, `test_report_repo_config.py`, `test_491_deploy_pull.py`, `test_482_macho_deps.py`, `test_frontend_dockerignore.py`, `test_docker_restore.py`, `test_docker_image_pins.py`, `test_handbuch_rechenbeispiele.py`, Teile von `test_requirements_lock.py`) melden im Backend-Container nur „skipped"; sie laufen im Workflow (über tb-ci) und `local-ci.sh` Schritt 3 — neue Datei dieser Art dort aufnehmen und mit Skip-Guard versehen (`pytestmark = pytest.mark.skipif(not <pfad>.exists(), …)`; ohne ihn ~60× `FileNotFoundError` statt „skipped", so `test_windows_scripts.py` bis 1.24.3).
- **Tests, die `srv.uvicorn_start` aufrufen,** müssen `srv.DATA_DIR` auf `tmp_path` setzen oder `write_uvicorn_log_config` patchen. Sonst entsteht `data/uvicorn-log.json` im Repo (`data/` ist nicht gitignoriert); vor dem Commit `git status` auf `data/` prüfen.

### Kritische Regeln

#### Allgemein: Backend, Migrationen, Frontend-Konventionen
- **Repo ist öffentlich:** keine Klarnamen aus Kundenmails/-Screenshots in Specs, Plänen, Tests, Commits — erfundene Namen (z. B. Petra Schulz).
- Migrationen auf Host erstellen + committen **vor** Container-Rebuild. **Nicht via `python -m alembic`** (cwd-Shadowing durch `alembic/` → `No module named alembic.__main__`) → `python -c "from alembic.config import main; main([...])"` + Retry. Alembic Revision-IDs max. 32 Zeichen (`version_num varchar(32)`).
- Pydantic Response-Schemas: `float` statt `Decimal`.
- **Integer→`Numeric`-Umstellung leakt `Decimal` in ROHE `json.dumps`/`JSONResponse`-Exporte → HTTP 500 für jeden (#383/#408):** alle Rohexport-Flächen des Felds auf `float(x)` prüfen (`grep '"<feld>"' app/services app/routers`; u. a. `lifecycle_service._user_dict`, `auth.py /me/export`). `response_model`/`jsonable_encoder` und Calc (`Decimal(str(...))`) sind safe. SQLite versteckt Numeric-Precision → Round-Trip auf Wegwerf-PG18 + VOLLE `pytest tests/`. (→ docs/CLAUDE-HISTORIE.md#allgemein)
- **Ungültige ID → 422, nicht 500 (#483):** `app/core/db_errors.py` übersetzt von den `DataError` NUR SQLSTATE `22P02` (`22001`/`22003` bleiben 500); Verbindungsverlust (`is_connection_loss`) → 503 + `Retry-After` ohne `error_logs`-Zeile, dauerhafte Verbindungsfehler (falsches Passwort, fehlende Datenbank) bleiben 500; Beleg nur auf PG (`test_invalid_uuid_postgres.py`). Logging als WARNING über Logger `app.core.db_errors` mit eingeebneten Steuerzeichen (`message_primary` zitiert Eingaben roh), NICHT nach `error_logs`, nie an den `DBErrorHandler` hängen.
- **Unverarbeitbare Eingaben → 422 (Audit 2026-12, R1-E2-01/02/03):** `app/core/input_guard.py` (`register_input_guards` in `main.py`): `InputGuardMiddleware` (nur `/api`) lehnt NUL-Zeichen und einzelne UTF-16-Surrogate (nach dem Parsen in jedem Wert/Schlüssel, auch Passwortfelder, R2-E2-03), `NaN`/`Infinity`/`1e999` im JSON und jede Zeichenkette in Datums-/Monatsform außerhalb `DATE_MIN`–`DATE_MAX` (01.01.1900–31.12.2100) ab — die Datumsgrenze nur unter einem Datumsnamen (`is_date_key`; Freitext/Suche/Passwort nie, „0815-12“, R2-F-02) oder ohne Namen; neuer Datumsname → Wächter `test_input_guard_surrogates_dates.py::test_every_date_input_name_counts_as_date_key`; der 422-Handler entfernt „Value error, “ (R1-C-06); eigener `RequestValidationError`-Handler (Format `detail[]` mit `type/loc/msg`, OHNE `input`, immer gültiges JSON); Netz-Handler nur für psycopg2-NUL-`ValueError`, `UnicodeEncodeError` „surrogates not allowed“, `year … is out of range` und `date value out of range` — alles andere bleibt 500. Neue Datums-Eingabe: `validators.PlausibleDate` (nur Eingabeschemas/Query, nie Antwortschemas), `YYYY-MM` über `date_filters.parse_year_month`. Wächter `tests/test_input_guard_all_routes.py` (jede Route aus der OpenAPI mit Randwerten, nie 500) — Route mit Außenwirkung dort in `_SKIP_PREFIXES`.
- **Keine Statement-Werte in Logs (S2-1, #544):** Engines mit `hide_parameters=True`; `error_logs` nur `error_log_service.exception_summary`/`exception_frames`, nie `str(exc)`; `install_db_error_redaction()` (Import von `app.main`) hängt `DBErrorRedactionFilter` an die uvicorn-/Root-Handler (Container-Log, `logs/praxiszeit.log`). PG-Server: `log_min_error_statement=panic` + `log_error_verbosity=terse` — Docker im `db`-Kommando, neue native Cluster in `pg_init`, Bestand über `alembic/env.py` → `app/core/pg_log_privacy.apply_log_privacy_settings` (`ALTER DATABASE … SET`, nur als Superuser, jeder Migrationslauf; `test_pg_log_privacy_pg.py`). Rest akzeptiert: Primärmeldung von 22P02/22007 zitiert die Eingabe.
- **SPA-Fallback:** Middleware statt catch-all Route (`@app.get("/{full_path:path}")` → 405 für POST/PUT/DELETE).
- **Daily-Scheduler:** Jobs in `services/scheduler_service.py` (Start in `main.py`); immer: Vacation-Audit-Purge 730 Tage + Error-Log-Cleanup (03:00), Prüfung des Änderungsprotokolls (03:15, #537), geplantes Backup (stündlich :30, prüft die Soll-Stunde; nativ übersprungen → systemd-Timer/Windows-Aufgabe); nur on-prem: Feiertage nachziehen (03:05, R1-B1-01); nur SaaS: Tenant-Suspend/-Deletion + Billing (1.20.3); im pytest-Mode aus via `PYTEST_CURRENT_TEST`.
- **CR-Approval:** Precondition-Checks VOR Status-Änderung (Race-Condition).
- **clock_out `with_for_update`:** `_get_open_entry()` in `clock_out` MUSS mit Lock laufen (Doppelklick).
- Stunden-Anzeige: `formatHoursHM()` aus `utils/errorMessage.ts` (H:MM, Overflow-safe).
- **ArbZG-Warnungen aus API-Responses:** immer `showArbzgWarnings(toast, response.warnings)` aus `utils/arbzgWarnings.ts`, keine einzelnen `if includes(...)`-Blöcke.
- **Kontrast AA (R1-C-02, Audit 2026-12):** Palette zentral in `frontend/src/index.css` (`@theme`: primary/success/danger/text-secondary ≥ 4,5:1 als Text und unter weißer Schrift; `--color-gray-400`/`-500` überschrieben, weil gray-400 hier Textfarbe ist). Weiße Schrift nie auf Tailwind-Stufen < 700 von amber/orange/yellow/green (Bernstein-Knöpfe: `bg-amber-500 text-gray-900`, `Button variant="warning"`), Textfarben dieser Töne ab `-700`, Rot ab `text-red-600`; Tönungen hinter Text höchstens `/5`. Mandanten-/Vorlagenfarben nie als Schriftfarbe (nur Rahmen/Punkt; Badges über `pickTextColor`). Nachweis nach Farbänderungen: Playwright + `@axe-core/playwright` (Regel `color-contrast`) gegen einen Build, alle Seiten beider Rollen, 1440/768/390 px. Klickziele ≥ 24×24 (`min-w-6 min-h-6`). Kopfzeilen mit Knöpfen umbrechen (`flex-wrap`/`flex-col sm:flex-row`), `main` schneidet nie ab (`overflow-x-auto`).
- **Toast-Dauer:** nicht hardcoden — `ToastContext` setzt Defaults (success 3s, error 8s, warning 6s, info 5s).
- **Dialoge und Tastaturfokus (R3-C-01/-03):** nie `initialFocus: false` an `DialogFocusTrap` (Fokus bliebe auf dem Auslöser hinter `aria-modal`, Dialog unangesagt; Wächter `DialogFocusTrap.test.tsx`). Eigene Tastaturziele (`tabIndex={0}`, `role="button"`) mit `focus:outline-hidden`/`outline-none` brauchen einen sichtbaren Umriss ≥ 3:1 (`focus-visible:outline-2 focus-visible:outline-solid focus-visible:-outline-offset-2 focus-visible:outline-primary`; im Handbuch `outline-amber-700`), Hintergrundtönung allein reicht nicht.
- Cross-Page Refresh nach Stempeln: `uiStore.notifyStampChange()` → `stampVersion` Effect.
- **Barrierefreiheit (Audit R2-C):** Symbolknöpfe mindestens 24×24 (`inline-flex items-center justify-center min-w-6 min-h-6`); Rot/Blau für Symbole und Text ab `-600` (Hover `-800`), nie `text-red|blue-300/400` (Wächter `src/test/iconContrast.test.ts`, WCAG 1.4.11); `main` (`Layout.tsx`) trägt unter lg Scroll-Polster für Kopfleiste und Handy-Navigation (`scroll-pt-20`/`scroll-pb-[…]`, WCAG 2.4.11) — neue feste Leisten → Polster anpassen. Hintergrund von Dialogen schließt nur bei `event.detail <= 1` (Doppelklick, `ConfirmDialog`).
- **zustand-5-Selektoren liefern stabile Referenzen:** `useXStore((s) => …)` darf bei unverändertem Zustand nie ein neues Objekt/Array zurückgeben (kein `[...x].sort()`, `?? []`, `{…}` im Selektor oder in Getter-Funktionen wie `getShiftPlanningWeekdays`) — zustand 5 vergleicht per `Object.is` → „Maximum update depth exceeded“. Ergebnis im Store merken (Muster `systemStore.sortedWeekdays`) oder `useShallow`; Test `systemStore.test.ts` „stabile Referenzen“.
- **§10-Grund im Frontend:** Sonn-/Feiertagsregel in `hooks/useSundayOrHoliday.ts` (#491 F4), Zwilling `MonthlyJournal.tsx::needsSundayReason` (über `is_holiday` der Journalzeile) — bei Änderung beide; neue Erfassungsflächen nutzen den Hook statt `getDay() === 0`.

#### Fachregeln je Bereich (`.claude/rules/`)

Claude Code lädt eine Regeldatei erst, wenn eine passende Datei gelesen wird (`paths:` im Kopf). **Bei Planung, Review oder Auskunft ohne Dateizugriff die passende Datei zuerst selbst lesen; Subagents den Pfad in den Auftrag schreiben.** Neue Regel in die passende Datei, nicht hierher; neues Modul unter `backend/app/{routers,services,models,schemas}` → in `paths:` der neun Rechenregeln oder in `OHNE_RECHENREGELN` (`check-doc-sync.sh`) eintragen, Ausnahmen mit `!` wirken in `paths:` nicht; `scripts/check-doc-sync.sh claude` prüft beide Orte.

| Datei | Inhalt |
|---|---|
| `nginx-proxy.md` | nginx-Locations, `Host`-Header, 401-Refresh |
| `berechnung.md` | Soll/Ist/Saldo, Stichtag, Beschäftigungsfenster, Gutschriften, Feiertage |
| `vertrag.md` | Vertrags-Snapshot, Wechselwochen, Rückrechnung, Mindesturlaub |
| `urlaub-abwesenheiten.md` | Tagesprinzip, Buchungspfade, Sondertage, verkürzte Tage, Abwesenheitsgründe |
| `betriebsferien.md` | Teilnahme, Überstundenabbau #314, Re-Split, Jahresabschluss, Übertrag |
| `aenderungsantraege.md` | Genehmigung spiegelt alle Buchungsregeln |
| `zeiteintraege.md` | Kappung, Blöcke, Ankersperre, Auto-Close, Anerkennen, Änderungsprotokoll |
| `arbzg.md` | §§ 3–6, 9–11 an allen Schreibwegen, Überschneidungen, Berichte |
| `exporte-journal.md` | XLSX/ODS/PDF-Parität, Spalten, Summen, Journal |
| `milog.md` | Mindestlohn, 50-%-Grenze, festes Monats-Soll, Warnflächen; „Stunden auszahlen“ (`overtime_payouts`, alle Personen) |
| `sicherheit-dsgvo.md` | 2FA, Sitzung, Passwortregel, Sicherheitsprotokoll, Anonymisieren, Endlöschung |
| `einmalige-hinweise.md` | Jahresgruß, `last_seen_notice` |
| `problem-melden.md` | Bereinigung, Meldeschlüssel, Versand |
| `betrieb-installer.md` | Lizenz, Updater, Images, PostgreSQL, Sicherungen, Windows-Rechte, Lieferkette |
| `schichtplanung.md` | Feature-Flag, Wechselpläne, Sichtbarkeit, Aushang |
| `doku-sync.md` | Handbuch-Generator, Screenshots, Spiegel, pzweb-Kopie |

### Multi-Tenant
- **SaaS-Roadmap:** Meta-Issue [#100](https://github.com/phash/praxiszeit/issues/100) (8 Phasen; Phase 0 in PR #91). On-Prem bleibt single-tenant via `DEPLOYMENT_MODE` (Issue #92).
- **Jede neue Tabelle** braucht `tenant_id` FK + RLS-Policy + Eintrag in Migration.
- **F-026 Tenant-Filter (belt-and-suspenders):** ALLE `db.query(Model).filter(...)` auf tenant-scoped Tabellen tragen zusätzlich zu RLS `Model.tenant_id == current_user.tenant_id` — list, lookup-by-id UND `.delete()`; auch im `calculation_service`, wo `Model.user_id == user.id` eng aussieht. User-Lookup: `_get_user_in_tenant()` in `admin_users.py`. Tests `test_cross_tenant_api.py`, `test_audit_20260731_nachzuege.py`, `test_f026_agy_review.py`. (→ docs/CLAUDE-HISTORIE.md#multitenant)
- **PublicHoliday** wird oft standalone geladen → immer `PublicHoliday.tenant_id == <tid>`; `is_holiday()` immer mit `tenant_id=current_user.tenant_id`.
- Bulk-Deletes: `synchronize_session=False` + expliziter `tenant_id`-Filter.
- **Superadmin-Kontext hebelt RLS aus — dort MUSS jede Query den Tenant selbst filtern:** in jedem `set_superadmin_context`-Pfad (Fehler-Logging `error_log_service.log_error`, Scheduler, Webhooks, Login/Signup) ist der `tenant_id`-Filter Pflicht; `tenant_id IS NULL` (Infrastruktur/anonym) = eigener Topf → `.is_(None)`, nicht `== None`.
- **Neue Tabelle mit FK auf `users.id` → `purge_user()` (admin_users.py, Art. 17) mitpflegen:** passende `ondelete`-Regel, sonst `ForeignKeyViolation` auf PG (SQLite mit FK aus sieht es nie). NOT-NULL-`created_by` vor `db.delete(user)` auf den handelnden Admin umhängen, `user_id`-Daten löschen/`ondelete=CASCADE`. `time_entry_audit_logs.changed_by` ist seit #537 ON DELETE SET NULL und wird NIE umgehängt (Urheberschaft, A2-8; Anzeige „Gelöschte Person"); die eigenen Zeilen der Person gehen über `audit_chain_service.delete_rows`.
- **Neue Endpoints:** `set_tenant_context(db, tid)` oder `set_superadmin_context(db)`. **Neue Sessions** (`SessionLocal()`): RLS-Kontext setzen, sonst 0 Rows.
- **`backend/create_handbuch_testdata.py`** ruft `set_superadmin_context(db)` + setzt `tenant_id=TENANT_ID` an User/TimeEntry/Absence/ChangeRequest — Forks müssen beides mitnehmen.
- **DB-User:** App = `praxiszeit_app` (RLS enforced), Migrations = `praxiszeit` (Superuser). **JWT:** `tid` Claim = tenant_id, Middleware validiert gegen DB. Default-Tenant UUID: `00000000-0000-0000-0000-000000000001`.
- **SaaS vs. On-Prem:** `DEPLOYMENT_MODE=onprem|saas` (Default `onprem`), `app/core/deployment.py` → `is_saas()/is_onprem()`. Bootstrap (Default-Tenant, Admin, Holidays) nur `onprem`; `saas` erzeugt Tenants via Signup.
- **JSONB-Spalten:** `JSON().with_variant(JSONB(), "postgresql")` (z. B. `tenants.billing_address`), sonst `can't render element of type JSONB` in SQLite.
- **Billing-Felder:** `tenants` hat `plan | subscription_status | trial_ends_at | seat_limit | stripe_customer_id | stripe_subscription_id | billing_email | company_name | vat_id | country | billing_address`; PATCH `/api/tenant/billing` nur Adresse-Submenge, `plan`/`stripe_*`/`seat_limit` sind webhook/superadmin-owned.

### Standard-Benutzer (Dev)
- Admin: `admin` / `Admin2025!`
- Mitarbeiter: `manuel@example.de`

### Claude-Code-Bash-Gotchas
- **Sitzungsbeginn: `git fetch && git rev-list --count HEAD..origin/master`** – ist der Checkout zurück, lädt Claude eine veraltete `CLAUDE.md` → Regeln aus `git show origin/master:CLAUDE.md` lesen und Nachziehen anbieten.
- **`pkill -f <muster>` killt die eigene Shell** → `pgrep -f "[m]uster"` (Klammertrick) und PID gezielt killen.
- **`npm install --package-lock-only` in `node:22-alpine` streicht die `libc`-Felder** aus `package-lock.json` → beim Versions-Bump die Version im Lock von Hand setzen.
- **Gestapelte PRs:** `gh pr merge --delete-branch` auf den Basis-PR schließt den Folge-PR endgültig (nicht umhängbar) → vorher `gh pr edit <folge> --base master`.
- **Gestapelte PRs mit Squash:** danach im Folge-Branch `git merge -s ours origin/master`, aber nur, wenn der master-Baum gleich dem Baum des geprüften Vorgänger-PRs ist (`git rev-parse '<sha>^{tree}'`), sonst gehen fremde Änderungen verloren. Je Stufe ein neuer `tb-ci`-Lauf (~50 min, je Repo nur einer gleichzeitig) → unabhängige PRs nicht stapeln.
- **Docker-Paket-Update lokal testen:** `generate-secrets.sh` setzt `COMPOSE_PROJECT_NAME=praxiszeit` (= Dev-Volumes!) → in der Test-`.env` eigenen Namen setzen (z. B. `pzupd121`), Ports per Override freimachen.
- **Nativer Install/Update-Test ohne sudo:** Tarball in KURZEN Pfad (Unix-Socket ≤ 107 Zeichen, z. B. `~/.cache/pzn`); `config/praxiszeit.conf` aus `.example` (hoher `port`, ohne `ssl_*`, `cookie_secure = false`); `bin/python/bin/python3 praxiszeit-server.py start`. Update = `rsync -a --delete` von `app/` + `bin/` + `praxiszeit-server.py`. Stoppen per SIGINT.
- **Abgebrochenes `docker compose exec` läuft im Container weiter** → zwei pytest-Läufe teilen `/app/test.db`. Vorher `pgrep -af pytest`, Reste killen, `rm -f /app/test.db`; lange Läufe mit `setsid nohup … &` + Ausgabe in Datei.
- **`grep`-Muster mit führendem `=` frisst ugrep als Option** → `grep -qF -e "===== DONE ====="`.
- **Parallele Workflow-Agenten teilen das Scratchpad** → Hilfsskripte in lane-eigene Unterordner, vor dem Ausführen ansehen.
- **zsh:** `rm -f backend/test.db*` ohne Treffer bricht den ganzen Befehl ab → Dateien explizit nennen. Warten auf pytest: nicht `grep error`, sondern `grep -E "(passed|failed|error).* in [0-9.]+s"`.
- **zsh zerlegt `$VAR` nicht in Wörter** → Dateilisten als Array (`"${f[@]}"`) oder direkt nennen, sonst „collected 0 items“. Exitcode vor `| tee`/`| tail`: `${pipestatus[1]}` (bash: `${PIPESTATUS[0]}`).
- **`$` in Passwort-Hashes nie durch die Shell** (bcrypt-Hash wird zerlegt → Login 401): Hash in Datei, serverseitig `psql … pg_read_file('/pfad')`, im Container `$$…$$`-Quoting.
- `cd` in einem Bash-Aufruf **persistiert** → bei git `git -C <pfad>` oder cwd zurücksetzen.
- `docker compose cp <host-file> <svc>:<container-path>` löst Host-Pfade **relativ zum cwd** auf und braucht den **Service-Namen** (`backend:`, nicht `praxiszeit-backend-1:` — kopiert sonst still nichts). Aus fremdem cwd (z. B. `e2e/` → `lstat e2e/backend/...: no such file`): `docker cp <host-abs-path> praxiszeit-backend-1:/app/<path>`. Verzeichnis: `docker compose cp backend/app backend:/app/` (→ `/app/app`).
- **`build-release.sh` läuft auf testbox** über `tb-run` (dort `dotnet-sdk-10.0` + `wine-binfmt`). Auf CachyTop nur auf Manuels Wunsch, alles nacheinander: Skripte `~/claude/pzrelease-130/` (Version in `lib.sh`), setup.exe ohne sudo über `binfmt-ns.sh <befehl>`, Windows-Tests über `win-lokal.sh`.
- **`/buildrelease` als `claude -p` auf testbox:** Auftrag und Skripte nach Muster `testbox:~/claude/pzrelease-129/` (`auftrag.md`, `start.sh`, Ergebnis `ergebnis.md`); laufende Skripte nie ändern (bash liest stückweise); danach das Staging `~/claude/pzweb/releases/version_<v>/` nach CachyTop holen und auf testbox löschen.
- **Update-Tests:** das GH-Release trägt nur setup.exe/docker (bis 1.28.x auch macOS) — `linux-x64` und `windows-x64.zip` der Vorversion aus `../pzweb/releases/version_<v>/` (gegen deren SHA256SUMS prüfen).
- **`.bat`-Exitcodes:** `%errorlevel%` in einem `( … )`-Block ersetzt cmd schon beim Einlesen, und `if errorlevel N` heißt „≥ N“ → direkt nach dem Aufruf `set "RC=%errorlevel%"`, dann `if "%RC%"=="2" goto …`.
- **Fish-Shell:** mehrzeilige `while`/`for … end` scheitern → Einzeiler oder `Monitor`/`run_in_background`.
- **`gh pr merge --delete-branch` entfernt auch den Worktree dieses Branches** → nur mergen, wenn dort nichts Ungepushtes liegt.
- **Neuer Worktree:** `e2e/node_modules` fehlt → `npm ci` in `e2e/` vor `npx tsx handbuch/capture.ts`.
- **curl gegen Bare-Collection-Routen mit Schrägstrich** (`POST /api/absences/`): ohne → 307, curl folgt nicht, Antwort leer, kein Fehler.
- **Commit-/PR-/Issue-Texte mit Sonderzeichen** → `git commit -F -` / `gh … --body-file -` mit Heredoc (`<<'EOF'`).
- **`docker compose exec -T …` in einem SSH-`bash -s`-Heredoc frisst den restlichen stdin** → `</dev/null` an jedes `exec -T` oder Skript als Datei + `bash datei.sh`.
- **Pre-Commit-Secret-Scanner** lehnt DB-URL-Literale mit Inline-Passwort ab (auch Tests/Kommentare) → aus Teilen bauen (`s="postgres"+"ql://"; url=s+"u:p@host/db"`), nie `commit --no-verify`. GitGuardian (PR-Check) scannt jeden Commit des PR: `"test-secret-key-" + 32 hex` gilt als „Mailgun key“ → auch Testschlüssel aus Teilen bauen.
- **GitGuardian auf PRs ist kein Pflicht-Check** (Branch-Schutz ohne required checks); Funde zu `password`-Variablen/-Parametern (`_database_url(..., password, ...)`) und Test-Dummy-Passwörtern sind Fehlalarme → Manuel markiert sie im Dashboard.
- **`sudo` nicht via `nohup`/Hintergrund** → `echo "$PW" | sudo -S -v` in derselben SSH-Session, dann foreground. `installer/linux/install.sh` ist interaktiv → Antworten als stdin-Datei (`sudo bash install.sh < antworten.txt`): **Dir zuerst**, dann Praxis/Bundesland (**Nummer**)/Admin-User/Admin-Mail/Passwort ×2/Port/SSL/Confirm (#421/#422); im Update-Modus (`config/praxiszeit.conf` existiert) nur Dir + Confirm. Health-Check → **Exit 1** ohne `healthy` nach 30 s.
- **Backup-Inhaltsvergleich order-UNABHÄNGIG:** je Tabelle `count(*) + md5(string_agg(t::text ORDER BY t::text))`, nie `pg_dump`-Output md5en.
- **Natives Admin-PW für Tests setzen:** `hash_password()` via gebündeltem Python mit DUMMY-`SECRET_KEY` (64 hex), dann per Socket-`psql` `UPDATE users SET password_hash='…', token_version=token_version+1 WHERE username='admin'`.
- **Natives psql:** pg_hba ist auch am Socket scram → `PGPASSWORD` aus `config/.db-credentials` (`SUPERUSER_PASSWORD=`) + `psql -w` (sonst hängt die Abfrage).

## Weiterführende Docs

| Thema | Datei |
|-------|-------|
| **Hintergrund zu diesen Regeln (Fallgeschichten, Review-/Audit-Funde, Wortlaut vor der Verdichtung)** | [docs/CLAUDE-HISTORIE.md](docs/CLAUDE-HISTORIE.md) |
| **Glossar (Stunden vs. Tage, Soll/Ist/Urlaub/Überstunden — verbindliche Begriffe)** | [docs/GLOSSAR.md](docs/GLOSSAR.md) |
| **Use-Case-Verzeichnis (188 UCs, durchsuchbar, Doku-/Impl-Status)** | [docs/uc/index.html](docs/uc/index.html) ([README](docs/uc/README.md)) |
| Deployment & Prod | [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) |
| Infrastruktur (Docker, nginx, Caddy, Mail, Monitoring) | [docs/INFRASTRUCTURE.md](docs/INFRASTRUCTURE.md) |
| Backend-Architektur (Router, Services, Patterns) | [docs/BACKEND-ARCHITEKTUR.md](docs/BACKEND-ARCHITEKTUR.md) |
| Architektur-Überblick (ARC42) | [docs/ARC42.md](docs/ARC42.md) |
| Installation | [docs/INSTALLATION.md](docs/INSTALLATION.md) |
| Security | [docs/SECURITY.md](docs/SECURITY.md) |
| Admin-Handbuch | [docs/handbuch/HANDBUCH-ADMIN.md](docs/handbuch/HANDBUCH-ADMIN.md) |
| Admin-Cheat-Sheet | [docs/handbuch/CHEATSHEET-ADMIN.md](docs/handbuch/CHEATSHEET-ADMIN.md) |
| **Build & Release** (build-release.sh, Cross-Platform-Installer, pzweb-Auslieferung) | [docs/BUILD-RELEASE.md](docs/BUILD-RELEASE.md) |
| **Native-Betrieb** (PostgreSQL, Windows-/Linux-Installer, SSL, systemd) | [docs/NATIVE-BETRIEB.md](docs/NATIVE-BETRIEB.md) |
| **Windows-Test im Emulator** (dockur/windows, ACL-Nachweis, Ergebnis lesen) | [docs/WINDOWS-EMULATOR-TEST.md](docs/WINDOWS-EMULATOR-TEST.md) |
| Native Installation | [docs/INSTALL-NATIVE.md](docs/INSTALL-NATIVE.md) |
| Docker-Installation | [docs/INSTALL-DOCKER.md](docs/INSTALL-DOCKER.md) |
| Docker-Schnellstart (aus Tarball/ZIP, ohne git) | [docs/DOCKER-START.md](docs/DOCKER-START.md) |
| Update (Docker & Native) | [docs/UPDATE.md](docs/UPDATE.md) |
| Datensicherung (Backup & Restore) | [docs/BACKUP.md](docs/BACKUP.md) |
| Schichtplanung (#305) | [docs/SCHICHTPLANUNG.md](docs/SCHICHTPLANUNG.md) |
| Native Installer Design | [docs/superpowers/specs/2026-04-07-native-single-instance-installer-design.md](docs/superpowers/specs/2026-04-07-native-single-instance-installer-design.md) |
| Specs & Design-Docs | `docs/specs/` (arbzg, dsgvo, features, security) |

---
*Entwickelt mit Claude Sonnet 4.5, Sonnet 4.6 & Opus 4.6*
