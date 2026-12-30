#!/usr/bin/env bash
#
# F-062: Local CI pipeline — the full-stack gate before a PR.
#
# GitHub Actions IS active: .github/workflows/cross-tenant-ci.yml runs on every
# pull request and on every push to master (path filter `backend/**`) against
# PostgreSQL 18, covering the SQLite suite plus the Postgres integration tests
# (steps 1+2 below). This script exists because that workflow deliberately stops
# at the backend — everything else is only ever checked here:
#
#   * step 0  Doku-Abgleich (Handbücher, Hilfe-Spiegel, zitierte Wortlaute)
#   * step 3  native PostgreSQL lifecycle (praxiszeit-server.py, needs the repo
#             mounted — impossible in the backend-only workflow)
#   * steps 4-7  frontend: tsc, vitest, eslint, vite build
#   * step 4b E2E type check (tsc over e2e/ — Playwright only transpiles)
#   * step 8  E2E against a live docker compose stack
#
# So: a backend-only change is already gated by Actions (unless it rewords a
# message the docs quote: step 0 also checks backend/app); anything touching
# the frontend, the installer, the docs (handbooks, help mirror, CLAUDE.md,
# CHANGELOG, architecture docs) or the E2E surface needs this script.
#
# Steps:
#   0. Doku-Abgleich              (scripts/check-doc-sync.sh all — Spiegel,
#                                  Anker, Pflichtbegriffe, zitierte Wortlaute;
#                                  braucht kein Docker, nur bash + python3)
#   1. Backend pytest             (unit + integration, SQLite-backed)
#   2. Backend RLS integration    (test_tenant_rls.py against real Postgres)
#   3. Native PG lifecycle        (praxiszeit-server.py, needs the repo mounted)
#   4. Frontend tsc --noEmit      (via node:22-alpine container, avoids
#                                  node_modules permission issues)
#   4b. E2E tsc --noEmit          (specs, fixtures, helpers; runs even with
#                                  --skip-e2e, needs no compose stack)
#   5. Frontend vitest            (unit tests for utils / pure logic)
#   6. Frontend eslint
#   7. Frontend vite build
#   8. E2E tests                  (docker compose stack must be healthy)
#
# Usage:   ./scripts/local-ci.sh [--skip-e2e]
#
set -euo pipefail

cd "$(dirname "$0")/.."

SKIP_E2E=0
for arg in "$@"; do
    case "$arg" in
        --skip-e2e) SKIP_E2E=1 ;;
    esac
done

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

ok()   { echo -e "${GREEN}✓${NC} $*"; }
fail() { echo -e "${RED}✗${NC} $*"; exit 1; }
warn() { echo -e "${YELLOW}⚠${NC} $*"; }
step() { echo -e "\n${YELLOW}==>${NC} $*"; }

# -----------------------------------------------------------------------
# 0. Doku-Abgleich (fünf Sync-Flächen, Spiegel, Anker, zitierte Wortlaute)
# -----------------------------------------------------------------------
step "Doku-Abgleich (scripts/check-doc-sync.sh all)"
if bash scripts/check-doc-sync.sh all; then
    ok "Doku-Abgleich OK"
else
    fail "Doku-Abgleich: Abweichungen siehe oben"
fi

# -----------------------------------------------------------------------
# 1. Backend pytest (SQLite-backed unit + integration tests)
# -----------------------------------------------------------------------
# Excludes Postgres-only tests (RLS, concurrency) — run separately in step 2.
# TZ=Europe/Berlin: the container runs UTC, but the app computes "today" via
# now_local() (Europe/Berlin). Between ~22:00 and 24:00 UTC the two differ by a
# day and ~15 clock/create/break_waiver tests fail for that reason alone. Pinning
# the suite to the app's timezone removes that nightly false-red window.
step "Backend tests (pytest)"
if docker compose exec -T -e TZ=Europe/Berlin backend pytest tests/ -q --tb=short \
       --ignore=tests/test_tenant_rls.py \
       --ignore=tests/test_073_migration_pg.py \
       --ignore=tests/test_074_reduced_days_pg.py \
       --ignore=tests/test_075_contract_history_pg.py \
       --ignore=tests/test_076_audit_chain_pg.py \
       --ignore=tests/test_077_legacy_half_day_pg.py \
       --ignore=tests/test_078_exact_soll_pg.py \
       --ignore=tests/test_shift_rotation_pg.py --ignore=tests/test_080_rotation_pg.py --ignore=tests/test_081_vacation_supplements_pg.py --ignore=tests/test_082_last_seen_notice_pg.py --ignore=tests/test_083_overtime_payouts_pg.py --ignore=tests/test_084_vacation_taken_before_pg.py --ignore=tests/test_085_max_hours_reason_pg.py \
       --ignore=tests/test_holiday_sync_data_years_pg.py \
       --ignore=tests/test_net_hours_parity_pg.py \
       --ignore=tests/test_reclamp_concurrency.py \
       --ignore=tests/test_handbuch_seed_pg.py \
       --ignore=tests/test_year_closing_lock_pg.py \
       --ignore=tests/test_pg_log_privacy_pg.py \
       --ignore=tests/test_generator_overtime_savepoint_pg.py \
       --ignore=tests/test_credit_override_bulk_pg.py \
       --ignore=tests/test_concurrency.py </dev/null 2>&1 | tail -5; then
    ok "Backend tests passed"
else
    fail "Backend tests failed"
fi

# -----------------------------------------------------------------------
# 2. Postgres-only integration (RLS + concurrency / row-lock races + Art.17 purge)
# -----------------------------------------------------------------------
# These tests hit the real Postgres instance so RLS policies, SELECT …
# FOR UPDATE and FOREIGN KEY rules actually enforce — SQLite unit tests cannot
# catch any of those regressions.
#
# test_purge_user_postgres.py is the Art.-17 erasure (DSGVO). It MUST run here:
# the SQLite suite has foreign keys switched OFF, so a missing cleanup in
# purge_user (precedent: shift_plans.created_by, #305) only ever shows up
# against real Postgres — as a 500 that BLOCKS the erasure request.
#
# test_cross_tenant_api.py is the third tenant-isolation suite named in
# CLAUDE.md. It is SQLite-backed (it exercises the explicit F-026
# `tenant_id == current_user.tenant_id` filters, not RLS) and therefore already
# runs inside step 1 — it is listed here only so the trio stays visible.
# Reference counts: step 2 runs 90 tests (measured 2026-11-04) against real Postgres
# (20 RLS + 24 concurrency + 12 Art.-17 purge + 3 invalid-UUID #483 + 2 migration-073
# — round trip, backfill as non-superuser owner under FORCE RLS — + 1 net_hours
# parity + 14 reclamp concurrency — Arbeitszeit-Änderung gegen die Schreibpfade,
# Anerkennen und Löschen, Spec 17.5/P5, dazu 4 Beginn-Kollisionen gegen den
# Unique-Index — + 7 Handbuch-Seed unter RLS, Gesamtreview 1.20 B9 — + 1
# year-closing advisory lock, 1.21.1 — + 1 migration-074 round trip + 2 RLS
# reduced_days + 1 purge, Teil B — + 2 migration-075, Teil A: round trip with
# backfill, backfill as non-superuser owner under FORCE RLS — + 7 migration-076, #537:
# audit log append-only for the app role, trigger, definer functions, round
# trip — + 1 migration-078 round trip, #592 — + 9 shift rotation, #607: migration-079 round trip, 7 CHECK rules, SQL parity — + 2 migration-080, #613: round trip, downgrade refuses rotation rows — + 3 migration-081, R2-D-01: round trip, RLS/cascade/downgrade guard, restore checks — + 3 migration-082: round trip, ORM write + length 40, restore checks — + 2 migration-084, #627: round trip with downgrade guard, question/save/account on PG — + 2 migration-085: round trip with downgrade guard, request over 10 h with approval on PG — + 1 holiday sync for data years, R1-B1-01 — + 3 PG log privacy, audit 2026-11-07 S2-1 — + 3 bulk credit override,
# plan 2026-11-21 Task 9: parallel calls without deadlock, rollback, start collision); the 18
# cross-tenant tests run inside step 1. Same files as the Actions step
# "Cross-tenant RLS + Art.17 purge + Race-Tests (real Postgres)".
step "Backend Postgres integration (RLS + concurrency + Art.17 purge)"
if docker compose exec -T -e TZ=Europe/Berlin backend pytest \
       tests/test_tenant_rls.py tests/test_concurrency.py \
       tests/test_purge_user_postgres.py tests/test_invalid_uuid_postgres.py \
       tests/test_073_migration_pg.py tests/test_net_hours_parity_pg.py \
       tests/test_reclamp_concurrency.py tests/test_handbuch_seed_pg.py \
       tests/test_year_closing_lock_pg.py tests/test_074_reduced_days_pg.py \
       tests/test_075_contract_history_pg.py tests/test_076_audit_chain_pg.py \
       tests/test_077_legacy_half_day_pg.py tests/test_078_exact_soll_pg.py tests/test_pg_log_privacy_pg.py \
       tests/test_generator_overtime_savepoint_pg.py tests/test_credit_override_bulk_pg.py \
       tests/test_shift_rotation_pg.py tests/test_080_rotation_pg.py tests/test_081_vacation_supplements_pg.py tests/test_082_last_seen_notice_pg.py tests/test_083_overtime_payouts_pg.py tests/test_084_vacation_taken_before_pg.py tests/test_085_max_hours_reason_pg.py tests/test_holiday_sync_data_years_pg.py \
       -q --tb=short </dev/null 2>&1 | tail -5; then
    ok "Postgres integration verified"
else
    fail "Postgres integration tests failed"
fi

# -----------------------------------------------------------------------
# 3. Native PostgreSQL lifecycle (praxiszeit-server.py)
# -----------------------------------------------------------------------
# These 49 tests guard the native installer's PG decision logic — most
# importantly the Windows reinit bug where a foreign PG data directory (EDB
# leftover, scram auth) made the trust-based psql bootstrap hang forever on a
# password prompt.
#
# They skip themselves whenever praxiszeit-server.py is unreachable, and the
# backend image only contains the backend/ build context — so under
# `docker compose exec backend pytest` (steps 1+2) all 49 skip silently. They
# had therefore never run anywhere. Mounting the repo puts the orchestrator at
# ../praxiszeit-server.py relative to backend/, exactly as in a native install.
#
# --user: the mount is host-owned; the image's default user cannot create the
# logs/ directory the orchestrator opens at import time.
#
# Same mount, same reason: test_491_deploy_pull.py drives the real ../deploy.sh
# against git/docker stubs (#491 DEP-4), test_482_macho_deps.py the macOS
# load-command check in ../tools (#482), test_frontend_dockerignore.py the
# build-context rules in ../frontend (Gesamtreview B8), test_docker_image_pins.py
# the version+digest pins of ../frontend/Dockerfile and the compose monitoring
# images (Audit 2026-12 R1-A-01..03), test_docker_restore.py
# the real ../tools/docker/restore.sh + update-pg-major.sh (Gesamtreview 1.20),
# test_native_restore.py the `restore` subcommand of ../praxiszeit-server.py
# (Gesamtreview 1.20), test_audit_1107_repo_config.py the PostgreSQL log
# settings (compose + native postgresql.conf) and the nginx /api/metrics rule
# (Audit 2026-11-07 S2-1/S2-9), test_backup_mac.py the backup signature parity
# between praxiszeit-server.py and the backend (S3-03), test_handbuch_rechenbeispiele.py
# the frontend/src/handbuch/content/rechenbeispiele.json numbers, test_report_repo_config.py
# the mrd-report-1 settings in compose, the example configs and _CONF_TO_ENV
# (#557), test_macos_installer_root_safety.py the root-safety rules of
# ../installer/macos/install.sh (SR-02, static: no macOS on CI),
# test_requirements_lock.py the --python-version of ../tools/lock-requirements.sh
# against the Docker base image (Audit 2026-12); all skip without the repo.
step "Native PG lifecycle (praxiszeit-server.py)"
if docker run --rm --user "$(id -u):$(id -g)" \
       -v "$(pwd)":/work -w /work/backend \
       -e PYTHONDONTWRITEBYTECODE=1 -e HOME=/tmp \
       -e SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')" \
       -e ADMIN_EMAIL=ci@example.invalid -e ADMIN_PASSWORD=LocalCiDummy2025X \
       -e APP_DB_USER=ci -e APP_DB_PASSWORD=ci \
       -e ENVIRONMENT=development -e CORS_ORIGINS=http://localhost \
       -e DATABASE_URL=sqlite:////tmp/native-lifecycle.db \
       praxiszeit-backend \
       python -m pytest tests/test_native_pg_lifecycle.py \
         tests/test_491_deploy_pull.py tests/test_482_macho_deps.py \
         tests/test_frontend_dockerignore.py tests/test_docker_image_pins.py \
         tests/test_docker_restore.py \
         tests/test_native_restore.py tests/test_native_pg_port.py \
         tests/test_native_security_hardening.py \
         tests/test_audit_1107_repo_config.py tests/test_report_repo_config.py \
         tests/test_backup_mac.py tests/test_handbuch_rechenbeispiele.py \
         tests/test_native_log_audit.py tests/test_native_backup.py \
         tests/test_windows_scripts.py tests/test_collection_routes_frontend.py \
         tests/test_linux_installer_root_ops.py \
         tests/test_macos_installer_root_safety.py tests/test_requirements_lock.py \
         -q --tb=short </dev/null 2>&1 | tail -5; then
    ok "Native PG lifecycle verified"
else
    fail "Native PG lifecycle tests failed"
fi

# -----------------------------------------------------------------------
# 4. Frontend TypeScript
# -----------------------------------------------------------------------
step "Frontend TypeScript (tsc --noEmit)"
if docker run --rm -v "$(pwd)/frontend":/app -w /app node:22-alpine \
       sh -c "npx tsc --noEmit" 2>&1 | tail -5; then
    ok "TypeScript clean"
else
    fail "TypeScript errors"
fi

# -----------------------------------------------------------------------
# 4b. E2E TypeScript (#503) — Playwright transpiles the specs without checking
#     types, so stale fixture/API types only surface here. As the host user:
#     e2e/node_modules is user-owned and npm install must not leave root files.
#     The whole repo is mounted: e2e/handbuch/capture.ts imports the handbook
#     types and content from frontend/src/handbuch.
# -----------------------------------------------------------------------
step "E2E TypeScript (tsc --noEmit)"
if docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp \
       -v "$(pwd)":/repo -w /repo/e2e node:22-alpine \
       sh -c "npm install --no-audit --no-fund --silent && npx tsc --noEmit" 2>&1 | tail -5; then
    ok "E2E TypeScript clean"
else
    fail "E2E TypeScript errors"
fi

# -----------------------------------------------------------------------
# 5. Frontend unit tests (vitest)
# -----------------------------------------------------------------------
step "Frontend unit tests (vitest)"
# Repo-Wurzel einbinden (CLAUDE.md): Tests lesen auch backend/ und docs/
# (z. B. UserForm.adminStepUp liest den Router-Text, Handbuch-Tests BERECHNUNGEN.md).
if docker run --rm -e TZ=Europe/Berlin -v "$(pwd)":/repo -w /repo/frontend node:22-alpine \
       sh -c "npm install --no-audit --no-fund --silent && npm test -- --run" 2>&1 | tail -20; then
    ok "Vitest passed"
else
    fail "Vitest failed"
fi

# -----------------------------------------------------------------------
# 6. Frontend ESLint
# -----------------------------------------------------------------------
step "Frontend ESLint"
if docker run --rm -v "$(pwd)/frontend":/app -w /app node:22-alpine \
       sh -c "npm run lint" 2>&1 | tail -5; then
    ok "ESLint: 0 errors"
else
    fail "ESLint errors"
fi

# -----------------------------------------------------------------------
# 7. Frontend production build
# -----------------------------------------------------------------------
step "Frontend production build (vite)"
if docker run --rm -v "$(pwd)/frontend":/app -w /app node:22-alpine \
       sh -c "npm run build" 2>&1 | tail -10 && bash scripts/check-sw-precache.sh frontend/dist; then
    ok "Frontend build successful"
else
    fail "Frontend build failed"
fi

# -----------------------------------------------------------------------
# 8. E2E tests (optional)
# -----------------------------------------------------------------------
if [ "$SKIP_E2E" -eq 1 ]; then
    warn "E2E tests skipped (--skip-e2e)"
else
    # -------------------------------------------------------------------
    # 8a. Preflight: auth rate limits must be raised for the E2E suite.
    #
    # Playwright logs in from several parallel workers. With the production
    # defaults (LOGIN_RATE_LIMIT=5/minute, REFRESH_RATE_LIMIT=10/minute) the
    # suite runs into an HTTP-429 storm and reports a large, confusing mix of
    # failed/flaky tests that has nothing to do with the code under test
    # (measured: 19 failed / 40 flaky / 208x 429). Fail fast with an
    # actionable message instead of burning a full E2E run.
    # -------------------------------------------------------------------
    # DATA_EXPORT_RATE_LIMIT defaults to 5/day and is per IP, so the whole
    # suite counts as one client: profile.spec.ts "DSGVO data export" burns one
    # unit per run and the sixth run of the day fails on a 429 the code did not
    # cause. Same treatment as the two auth limits.
    step "E2E preflight (auth rate limits)"
    limits_ok=1
    for var in LOGIN_RATE_LIMIT REFRESH_RATE_LIMIT DATA_EXPORT_RATE_LIMIT; do
        # Unset in the container => FastAPI falls back to the low prod default.
        value="$(docker compose exec -T backend printenv "$var" </dev/null 2>/dev/null | tr -d '\r')" || value=""
        number="${value%%/*}"
        if [ -z "$number" ] || ! [ "$number" -ge 100 ] 2>/dev/null; then
            warn "$var=${value:-<unset>} is too low for the E2E suite (need >= 100)"
            limits_ok=0
        fi
    done
    if [ "$limits_ok" -eq 0 ]; then
        fail "Raise the rate limits before running E2E, e.g. add to .env:
    LOGIN_RATE_LIMIT=10000/minute
    REFRESH_RATE_LIMIT=10000/minute
    DATA_EXPORT_RATE_LIMIT=10000/day
  then: docker compose up -d backend"
    fi
    ok "Rate limits raised for E2E"

    # -------------------------------------------------------------------
    # 8b. The frontend is served from a BUILT nginx image, not a host volume.
    # Without this rebuild the E2E suite silently exercises the previously
    # built bundle, so UI changes made in this working tree are not covered
    # and the run can be green for the wrong reason.
    # -------------------------------------------------------------------
    step "Rebuild frontend image (so E2E tests the current bundle)"
    if docker compose build frontend >/dev/null 2>&1 && docker compose up -d frontend >/dev/null 2>&1; then
        ok "Frontend image up to date"
    else
        fail "Frontend image rebuild failed"
    fi

    # -------------------------------------------------------------------
    # 8c. TZ=Europe/Berlin: the specs compute "today" in the Playwright
    # container (UTC by default), the app computes it in Europe/Berlin. In the
    # window after Berlin midnight (~22-24 h UTC) both disagree by one day and
    # time-tracking.spec.ts failed 4 tests for reasons that have nothing to do
    # with the code under test. Same fix as the backend suite (-e TZ=...).
    # -------------------------------------------------------------------
    step "E2E tests (playwright)"
    # The browser image must match @playwright/test in e2e/package-lock.json,
    # otherwise every test dies at browserType.launch ("Executable doesn't
    # exist"). A hard pin (v1.58.2) went stale with the #513 bump to 1.64.1.
    pw_version="$(grep -A1 '"node_modules/@playwright/test"' e2e/package-lock.json \
        | sed -n 's/.*"version": "\([0-9.]*\)".*/\1/p')"
    [ -n "$pw_version" ] || fail "Cannot read the @playwright/test version from e2e/package-lock.json"
    if docker run --rm \
           -v "$(pwd)/e2e":/app -w /app \
           -e TZ=Europe/Berlin \
           --network host \
           "mcr.microsoft.com/playwright:v${pw_version}-jammy" \
           sh -c "npm install --silent && npx playwright test --reporter=line" 2>&1 | tail -15; then
        ok "E2E tests passed"
    else
        warn "E2E tests failed — check test output above"
        exit 1
    fi
fi

echo
ok "Local CI complete"
