from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles
from prometheus_fastapi_instrumentator import Instrumentator
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from app.core import password_policy
from app.core.email_rules import email_format_error, normalize_email
from app.core.limiter import limiter
from app.middleware.static_serving import (
    SecurityHeadersMiddleware,
    RequestSizeLimitMiddleware,
    SPAFallbackMiddleware,
)
from app.middleware.csrf import CSRFMiddleware
from app.middleware.license import LicenseReadOnlyMiddleware
from app.middleware.impersonation import ImpersonationReadOnlyMiddleware
from contextlib import asynccontextmanager
import os
import sys
import logging
import uuid
from typing import Optional
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from app.database import engine, SessionLocal, set_tenant_context
from app.config import settings, is_placeholder_secret
from app.models import User, UserRole
from app.services import auth_service, holiday_service
from app.services.error_log_service import DBErrorHandler, cleanup_old_errors
from app.routers import auth, admin, time_entries, absences, dashboard, holidays, reports, change_requests, company_closures, error_logs, vacation_requests, journal, import_xls, superadmin, tenant_billing, public_signup, billing, me, feedback, admin_backups, shift_planning, absence_reasons, impersonation, reduced_days

# Used by the startup bootstrap to warn/abort when the initial admin still
# uses a throwaway password. Kept at module level so git diffs that re-indent
# the bootstrap block (e.g. adding a deployment-mode guard) don't re-flag
# these strings as "newly introduced secrets" in GitGuardian.
_WEAK_ADMIN_PASSWORDS = frozenset({"Admin2025!", "admin123", "password", "admin"})  # noqa: S105 (not a real secret; used to DETECT weak ones)


# M6: License-Read-Only-Audit-Marker. 16 Zeichen, klar unter dem 40-Char-Limit
# aus Migration 037 (time_entry_audit_logs.source = varchar(40)).
LICENSE_AUDIT_SOURCE = "license_startup"
assert len(LICENSE_AUDIT_SOURCE) < 40, (
    f"LICENSE_AUDIT_SOURCE '{LICENSE_AUDIT_SOURCE}' "
    f"({len(LICENSE_AUDIT_SOURCE)} chars) sprengt das 40-Char-Limit "
    "von time_entry_audit_logs.source (Migration 037)."
)


def audit_license_readonly_event(
    reason: str,
    default_tenant_id=None,
):
    """Persist einen strukturierten Audit-Log-Eintrag, wenn der License-Check
    beim Startup in den Read-Only-Modus geht.

    Hintergrund (M6 / DSGVO Art. 32 / ArbZG §16):
    Bisher wurde nur ``print("LIZENZ-PROBLEM: ...")`` aufgerufen. Ohne
    strukturierte Persistenz gibt es kein durchsuchbares Event fuer
    Compliance-Audits. Diese Funktion schreibt analog zu Health-Data-Reads
    + vacation_request_edit eine Zeile in ``time_entry_audit_logs``.

    Verhalten:
    - On-Prem ohne Default-Tenant oder ohne Admin-User: Skip mit Print-Hinweis
      (kein Crash).
    - SaaS-Modus (default_tenant_id=None): Skip — der License-Check ist im
      SaaS-Kontext global und nicht tenant-gebunden, ein Audit-Eintrag in
      einem beliebigen Tenant waere irrefuehrend.
    - DB-Fehler (z.B. Migration nicht durch, RLS-Glitch): try/except, der
      Startup darf NICHT durch einen Audit-Write blockiert werden.

    Idempotenz: bewusst Option A — jeder Restart erzeugt einen Eintrag.
    Audit-Logs sollen vollstaendig sein, Restart-Haeufigkeit ist informativ.

    Args:
        reason: Kurze, persistierbare Begruendung
            (z.B. "Lizenz abgelaufen", "Ungueltige Signatur",
            "Demo-Frist ueberschritten").
        default_tenant_id: tenant_id fuer den Eintrag. None -> Skip
            (SaaS-Modus oder Default-Tenant existiert noch nicht).
    """
    if default_tenant_id is None:
        print("AUDIT: License-Read-Only-Event ohne default_tenant_id "
              "uebersprungen (SaaS-Modus oder Default-Tenant fehlt).")
        return

    from app.database import set_superadmin_context as _set_sa
    from app.models import User, UserRole, TimeEntryAuditLog

    db = SessionLocal()
    try:
        # Audit braucht Superadmin-Context: RLS-Policy auf time_entry_audit_logs
        # blockt sonst INSERTs ohne aktiven Tenant.
        _set_sa(db)

        # NOT-NULL-Constraint auf user_id + changed_by -> wir muessen einen
        # bestehenden User referenzieren. Den (Bootstrap-)Admin nehmen, der
        # in Schritt 4 garantiert angelegt wurde (License-Check ist nach
        # Schritt 6 → Admin existiert).
        admin = (
            db.query(User)
            .filter(
                User.tenant_id == default_tenant_id,
                User.role == UserRole.ADMIN,
                User.is_active.is_(True),
            )
            .order_by(User.created_at.asc())
            .first()
        )
        if admin is None:
            # Kein Admin -> Audit-Write nicht moeglich (FK-Violation).
            # Print-Hinweis statt Crash: License-State ist bereits korrekt
            # gesetzt, der Audit-Log ist „nur" zusaetzliche Compliance-Spur.
            print(f"AUDIT: License-Read-Only-Event ('{reason}') konnte nicht "
                  "persistiert werden — kein aktiver Admin im Default-Tenant.")
            return

        # Hinweis-Note unter 255-Char-Limit (Text-Spalte hat technisch kein
        # Limit, aber die Note ist UI-sichtbar und soll lesbar bleiben).
        note = f"READ-ONLY: {reason}"

        db.add(
            TimeEntryAuditLog(
                tenant_id=default_tenant_id,
                user_id=admin.id,
                changed_by=admin.id,
                action="license_readonly_mode_entered",
                source=LICENSE_AUDIT_SOURCE,
                new_note=note,
            )
        )
        db.commit()
        print(f"AUDIT: License-Read-Only-Event persistiert "
              f"(source={LICENSE_AUDIT_SOURCE}, reason='{reason}').")
    except Exception as exc:  # noqa: BLE001
        # Startup darf NICHT scheitern, wenn der Audit-Write hakt
        # (z.B. Migration noch nicht durch, DB-Lock). Read-Only-State
        # ist bereits gesetzt, sysadmin sieht den Print-Hinweis.
        print(f"AUDIT WARN: License-Read-Only-Event ('{reason}') konnte "
              f"nicht in time_entry_audit_logs geschrieben werden: {exc}")
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass
    finally:
        db.close()


def _bootstrap_admin(db, default_tenant_id) -> None:
    """Startup step 4 (onprem): create the initial admin from the config."""
    admin = db.query(User).filter(User.username == settings.ADMIN_USERNAME).first()
    created = False
    # Security review 2026-10-28: only bootstrap into an EMPTY admin
    # set. A renamed admin used to come back on the next start as a
    # second "admin" with the install password from the config.
    other_admin = None if admin else db.query(User.id).filter(
        User.tenant_id == default_tenant_id, User.role == UserRole.ADMIN,
    ).first()
    if not admin and other_admin:
        print(f"✅ Admin account exists under another name — {settings.ADMIN_USERNAME} not created")
    elif not admin:
        if is_placeholder_secret(settings.ADMIN_PASSWORD):
            # The example value is public (repository) — never an admin password.
            raise RuntimeError(
                "ADMIN_PASSWORD is still the placeholder from the example file. "
                "Set your own password ([admin] password in praxiszeit.conf or .env)."
            )
        print(f"👤 Creating admin user: {settings.ADMIN_USERNAME}")
        # Audit 2026-12 (R3-E2-03): dieselbe Regel wie Anlegen/Profil; eine
        # ungültige Angabe bricht den Start nie ab (Installer-Zwillinge fehlen),
        # sondern bleibt leer und kann im Profil nachgetragen werden.
        admin_email = normalize_email(settings.ADMIN_EMAIL)
        if admin_email is not None and email_format_error(admin_email):
            print(f"⚠️  Die E-Mail-Adresse aus der Konfiguration ({admin_email!r}) hat kein gültiges "
                  f"Format und wurde nicht übernommen — bitte nach der ersten Anmeldung im Profil eintragen.")
            admin_email = None
        admin = User(
            username=settings.ADMIN_USERNAME,
            email=admin_email,
            password_hash=auth_service.hash_password(settings.ADMIN_PASSWORD),
            first_name=settings.ADMIN_FIRST_NAME,
            last_name=settings.ADMIN_LAST_NAME,
            role=UserRole.ADMIN,
            weekly_hours=40.0,
            vacation_days=30,
            is_active=True,
            # Bootstrap-Admin ist ein technisches Konto, kein zeiterfasster
            # Mitarbeiter -> aus der Zeitzaehlung nehmen (keine "Buchung
            # fehlt"-Warnungen, nicht im Team-Fehlbuchungs-Widget).
            # Per Benutzerverwaltung jederzeit umstellbar.
            track_hours=False,
            tenant_id=default_tenant_id,
        )
        db.add(admin)
        db.commit()
        created = True
        print(f"✅ Admin user created")
    else:
        print(f"✅ Admin user already exists: {settings.ADMIN_USERNAME}")

    # Security warning: check if admin still uses default credentials
    if admin and settings.ADMIN_USERNAME == "admin" and auth_service.verify_password(
        settings.ADMIN_PASSWORD, admin.password_hash
    ):
        if (settings.ADMIN_PASSWORD in _WEAK_ADMIN_PASSWORDS or len(settings.ADMIN_PASSWORD) < 12
                or is_placeholder_secret(settings.ADMIN_PASSWORD)):
            msg = "SECURITY: Admin account uses a weak/default password! Set a strong ADMIN_PASSWORD in .env."
            if settings.ENVIRONMENT == "production":
                raise RuntimeError(msg)
            print(f"⚠️  {msg}")

    # Audit 2026-12 (R1-E1-02): beim ANLEGEN des Start-Kontos zusätzlich die
    # Passwortregel samt Liste gängiger Passwörter — nur als Warnung. Ein harter
    # Abbruch bräuchte denselben Zwilling in praxiszeit-server.py
    # (native_environment) und in den Installern, sonst ginge eine frische
    # Installation in eine Absturzschleife; der harte Abbruch oben bleibt wie er ist.
    if created and (rule_error := password_policy.password_rule_error(
        settings.ADMIN_PASSWORD,
        password_policy.context_for(settings.ADMIN_USERNAME, settings.ADMIN_FIRST_NAME,
                                    settings.ADMIN_LAST_NAME, settings.ADMIN_EMAIL),
    )):
        print(f"⚠️  SECURITY: Das Start-Passwort des Kontos {settings.ADMIN_USERNAME!r} erfüllt die "
              f"Passwortregel nicht ({rule_error}) — bitte nach der ersten Anmeldung ändern.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup and shutdown events for the application.
    """
    # Startup
    print("🚀 Starting PraxisZeit backend...")

    # 0. Kundenfall 2026-11-15 (Log-Audit 3, LC-7): nur unter Windows — ein
    #    toter Listener ("Accept failed on a socket") beendet den Prozess, damit
    #    der Wachhund neu startet; WinError 10054 beim Verbindungsende → DEBUG.
    from app.core.loop_guard import install_loop_guard
    install_loop_guard()

    # 1. Check database connection
    try:
        with engine.connect() as conn:
            print("✅ Database connection established")
    except OperationalError as e:
        print(f"❌ Database connection failed: {e}")
        print("⏳ Waiting for database to be ready...")
        sys.exit(1)

    # 2. Migrations are handled by Dockerfile CMD (alembic upgrade head)

    # 3. Ensure default tenant exists (onprem only — SaaS provisions per signup)
    from app.models.tenant import Tenant
    from app.database import set_tenant_context, set_superadmin_context
    from app.core.deployment import is_saas, is_onprem
    import uuid as _uuid
    default_tenant_id = None
    if is_onprem():
        db = SessionLocal()
        try:
            # Startup runs as non-superuser — need superadmin context to bypass RLS
            set_superadmin_context(db)
            default_tenant = db.query(Tenant).filter(Tenant.slug == "default").first()
            if not default_tenant:
                print("🏢 Creating default tenant...")
                # #495: der Name ist ein Platzhalter (wie in Migration 027) —
                # Ausdrucke zeigen on-prem stattdessen PRACTICE_NAME aus der
                # Konfiguration (practice_name_service.practice_display_name).
                # Bewusst NICHT PRACTICE_NAME hier hineinkopieren: das fröre
                # den Wert des ersten Starts ein (Docker startet oft mit dem
                # Vorgabewert „Praxis"), eine spätere Korrektur in der
                # Konfiguration käme nie mehr an.
                from app.services import practice_name_service
                default_tenant = Tenant(
                    id=_uuid.UUID("00000000-0000-0000-0000-000000000001"),
                    name=practice_name_service.DEFAULT_TENANT_NAME,
                    slug="default",
                    is_active=True,
                    mode="single",
                )
                db.add(default_tenant)
                db.commit()
                print("✅ Default tenant created")
            default_tenant_id = default_tenant.id
        finally:
            db.close()
    else:
        print("☁️  SaaS mode: skipping default-tenant bootstrap")

    # 4. Create admin user if it doesn't exist (onprem only)
    if is_onprem() and default_tenant_id is not None:
        db = SessionLocal()
        try:
            set_tenant_context(db, str(default_tenant_id))
            _bootstrap_admin(db, default_tenant_id)
        finally:
            db.close()

    # 5. DSGVO F-007: Clean up old error logs (>90 days resolved/ignored)
    db = SessionLocal()
    try:
        set_superadmin_context(db)
        deleted = cleanup_old_errors(db, max_age_days=90)
        if deleted:
            print(f"🗑️  Cleaned up {deleted} old error log entries (>90 days)")
    finally:
        db.close()

    # 6. Sync public holidays for current and next year (onprem default tenant)
    #    + R1-B1-01: every year with data that has none yet (not closed years)
    if is_onprem() and default_tenant_id is not None:
        print("📅 Syncing public holidays...")
        db = SessionLocal()
        try:
            set_tenant_context(db, '00000000-0000-0000-0000-000000000001')
            state = holiday_service.get_holiday_state(db, tenant_id=default_tenant_id)
            result = holiday_service.sync_current_and_next_year(db, state=state, tenant_id=default_tenant_id)
            print(f"✅ Holidays synced for {result['state']}: {result['current_year']}({result['current_count']}), "
                  f"{result['next_year']}({result['next_count']})"
                  + (f", filled years {result['filled_years']}" if result['filled_years'] else "")
                  + (f", closed years without holidays (not filled) {result['skipped_closed_years']}"
                     if result['skipped_closed_years'] else ""))
        finally:
            db.close()

    # 7. License validation (native installations only). Vier Modi:
    #    0) BETA_MODE → Lizenzpruefung komplett aus (keine Lizenz noetig, kein
    #       Read-Only, kein Limit) — die gesamte App ist waehrend der Beta frei.
    #    a) LICENSE_KEY_PATH gesetzt + Datei existiert → echte Lizenz validieren
    #    b) LICENSE_DEMO_EXPIRES_AT gesetzt (vom Setup-Wizard) → Demo-Mode bis dahin
    #    c) keins von beiden → klassisch ohne Lizenz (Docker-Dev / SaaS)
    if settings.BETA_MODE:
        from app.core.license import set_license_state
        set_license_state(None, read_only=False)
        print("License: BETA-Modus aktiv — Lizenzpruefung deaktiviert, "
              "volle Funktion ohne Lizenz.")
    elif settings.LICENSE_KEY_PATH and Path(settings.LICENSE_KEY_PATH).is_file():
        from app.core.license import (
            validate_license, validate_license_quiet,
            set_license_state, LicenseError, LicenseExpiredError,
        )
        license_path = Path(settings.LICENSE_KEY_PATH)
        try:
            license_info = validate_license(license_path)
            set_license_state(license_info, read_only=False)
            days_left = license_info.days_until_expiry
            print(f"License: {license_info.customer_name} "
                  f"(max {license_info.max_employees} MA, "
                  f"{days_left} days remaining)")
        except LicenseExpiredError as e:
            # Expired: read-only mode (ArbZG-compliant — data still accessible)
            license_info = validate_license_quiet(license_path)
            set_license_state(license_info, read_only=True)
            print(f"WARNING: {e}")
            print("App running in READ-ONLY mode.")
            # M6: structured audit-log fuer DSGVO Art. 32 / ArbZG §16
            audit_license_readonly_event(
                reason="Lizenz abgelaufen",
                default_tenant_id=default_tenant_id,
            )
        except LicenseError as e:
            # Eine ungueltige/nicht verifizierbare Lizenz darf den Dienst NICHT
            # abschiessen (frueher: sys.exit(1) -> Totalausfall, niemand kommt
            # rein). Stattdessen Read-Only-Modus: Login, Ansicht und Export
            # bleiben moeglich; nur Schreibvorgaenge (Stempeln, Antraege stellen/
            # genehmigen) sind gesperrt (LicenseReadOnlyMiddleware).
            print(f"LIZENZ-PROBLEM: {e}")
            print("-> PraxisZeit läuft im READ-ONLY-Modus: Anmeldung und "
                  "Daten-Export funktionieren, Stempeln und Anträge sind "
                  "gesperrt. Bitte eine gültige Lizenz im Shop "
                  "(praxiszeit.mr-development.de) holen und unter "
                  "config/license.key ablegen.")
            set_license_state(None, read_only=True)
            # M6: structured audit-log fuer DSGVO Art. 32 / ArbZG §16
            audit_license_readonly_event(
                reason="Ungültige Signatur",
                default_tenant_id=default_tenant_id,
            )
    elif settings.LICENSE_DEMO_EXPIRES_AT:
        # Demo-Mode (vom Setup-Wizard gesetzt). Volle Funktion bis zum Datum,
        # danach Read-Only. Wir exportieren KEINE LicenseInfo (es gibt
        # keine Kundenangaben), aber die License-Middleware respektiert
        # den read_only-Flag.
        from app.core.license import set_license_state
        from datetime import date
        try:
            demo_until = date.fromisoformat(settings.LICENSE_DEMO_EXPIRES_AT.strip())
        except ValueError:
            # Ein kaputtes/unparsebares Datum darf den Dienst NICHT abschiessen
            # (dasselbe Prinzip wie bei LicenseError oben: read-only statt
            # sys.exit(1) -> Crash-Loop/Totalausfall, niemand kommt rein).
            # Konservativ wie eine abgelaufene Demo behandeln.
            print(f"LICENSE ERROR: ungueltiges LICENSE_DEMO_EXPIRES_AT "
                  f"'{settings.LICENSE_DEMO_EXPIRES_AT}' (erwartet YYYY-MM-DD).")
            print("App running in READ-ONLY mode.")
            set_license_state(None, read_only=True)
            # M6: structured audit-log fuer DSGVO Art. 32 / ArbZG §16
            audit_license_readonly_event(
                reason="Ungültiges LICENSE_DEMO_EXPIRES_AT",
                default_tenant_id=default_tenant_id,
            )
        else:
            today = date.today()
            if today > demo_until:
                print(f"WARNING: Demo-Lizenz abgelaufen am {demo_until.isoformat()}.")
                print("App running in READ-ONLY mode.")
                set_license_state(None, read_only=True)
                # M6: structured audit-log fuer DSGVO Art. 32 / ArbZG §16
                audit_license_readonly_event(
                    reason="Demo-Frist überschritten",
                    default_tenant_id=default_tenant_id,
                )
            else:
                days_left = (demo_until - today).days
                print(f"License: 30-Tage-Demo (laeuft am {demo_until.isoformat()} "
                      f"ab, noch {days_left} Tage)")
                set_license_state(None, read_only=False)

    # Configuration sanity checks
    if settings.COOKIE_SECURE and settings.ENVIRONMENT != "production":
        print("COOKIE_SECURE=True but ENVIRONMENT is not 'production'. "
              "The refresh-token cookie will NOT be sent over HTTP — set COOKIE_SECURE=false in .env for local development.")

    # 8. Issue #126: Start in-process scheduler for autonomous daily jobs
    #    (vacation-audit purge + tenant lifecycle). No-op in pytest mode.
    from app.services.scheduler_service import start_scheduler, stop_scheduler
    start_scheduler(app)

    print("PraxisZeit backend ready!")

    yield

    # Shutdown
    print("👋 Shutting down PraxisZeit backend...")
    stop_scheduler()
    # Kundenfall 2026-11-15 (Log-Audit D, PG-8): Verbindungen des Pools sauber
    # schliessen — sonst meldet PostgreSQL bei jedem Dienststopp "unexpected
    # EOF" bzw. unter Windows WinError 10054.
    try:
        engine.dispose()
    except Exception as exc:  # noqa: BLE001 — Herunterfahren nie daran scheitern lassen
        print(f"Datenbankverbindungen nicht geschlossen: {type(exc).__name__}")


# Create FastAPI app (disable docs in production)
from app.core.updater import APP_VERSION
_is_production = settings.ENVIRONMENT == "production"
app = FastAPI(
    title="PraxisZeit API",
    description="Zeiterfassungssystem für Arztpraxen",
    version=APP_VERSION,
    lifespan=lifespan,
    docs_url=None if _is_production else "/docs",
    redoc_url=None if _is_production else "/redoc",
    openapi_url=None if _is_production else "/openapi.json",
)

# Rate limiter (shared instance from app.core.limiter)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# #483: ungueltige ID (PostgreSQL 22P02) -> 422 statt 500 + error_logs-Eintrag.
from app.core.db_errors import register_db_error_handlers
register_db_error_handlers(app)

# Audit 2026-12 (R1-E2-01/02/03): NUL-Zeichen, NaN/Infinity und Datumswerte am
# Kalenderrand -> 422 statt 500. Die Middleware sitzt innen (vor CSRF
# registriert), die Rumpfgroesse begrenzt RequestSizeLimitMiddleware weiter aussen.
from app.core.input_guard import register_input_guards
register_input_guards(app)

# Prometheus metrics – DSGVO F-014: group_paths=True prevents UUIDs in metric labels
# In native mode (SERVE_FRONTEND=True), don't expose metrics endpoint (no nginx to block it)
_instrumentator = Instrumentator(
    should_instrument_requests_inprogress=True,
    inprogress_name="http_requests_inprogress",
    inprogress_labels=True,
    should_group_untemplated=True,
)
_instrumentator.instrument(app)
if not settings.SERVE_FRONTEND:
    _instrumentator.expose(app)

# F-024: CSRF double-submit cookie enforcement on unsafe methods.
# NOTE: CORSMiddleware is registered further down (after TrustedHostMiddleware),
# not here — see the comment at its registration site for why (Finding 11,
# CORS must be the OUTERMOST middleware).
app.add_middleware(CSRFMiddleware)

# License read-only enforcement for native installs (no-op when no license
# is loaded). Auth endpoints stay writable so admins can still sign in and
# export §16-required records from an expired-license install.
app.add_middleware(LicenseReadOnlyMiddleware)

# #370: read-only enforcement for impersonation sessions ("Login als …"). When a
# request carries an impersonation token, every write is rejected — an admin
# viewing the app as an employee can never perform an attributable action.
app.add_middleware(ImpersonationReadOnlyMiddleware)

# GZip compression (replaces nginx gzip in native mode, harmless behind nginx)
app.add_middleware(GZipMiddleware, minimum_size=1024)

# Native mode middleware (replaces nginx features). Request-size guard is
# attached unconditionally — defence-in-depth against a missing/misconfigured
# nginx `client_max_body_size` when running behind a reverse proxy.
# Release-Review 1.20.1: der XLS-Import verspricht 5 MB (import_xls.py) — nur
# dieser Pfad bekommt 6 MB (Multipart-Overhead), alles andere bleibt bei 2 MB.
# Gegenstueck: `location ^~ /api/admin/import/` in frontend/nginx.conf und
# ssl/nginx-ssl.conf.
# #557 (Review F1): „Problem melden“ nimmt ein Bildschirmfoto bis 5 MB an
# (feedback.ATTACHMENT_MAX_BYTES) — /api/feedback/send ebenso 6 MB, Gegenstueck
# `location ^~ /api/feedback/send` in beiden nginx-Konfigurationen.
app.add_middleware(
    RequestSizeLimitMiddleware,
    max_size=2 * 1024 * 1024,  # 2MB
    path_limits={
        "/api/admin/import/": 6 * 1024 * 1024,
        "/api/feedback/send": 6 * 1024 * 1024,
    },
)
# M-SEC2: attach unconditionally (was gated on SERVE_FRONTEND). It only *sets*
# response headers, so it is harmless behind nginx (which sets the identical
# CSP) and provides a baseline CSP / anti-clickjacking guarantee if the reverse
# proxy is ever misconfigured, replaced (e.g. Caddy), or bypassed. HSTS inside
# the middleware is still gated on HTTPS.
app.add_middleware(SecurityHeadersMiddleware)


def _allowed_hosts() -> list[str]:
    """Parse settings.ALLOWED_HOSTS into a TrustedHostMiddleware allowlist.

    Default ``"*"`` → ``["*"]`` which TrustedHostMiddleware treats as allow-any
    (no behaviour change for on-prem / LAN-by-IP installs and the test suite).
    Read at call time so tests can monkeypatch the setting."""
    hosts = [h.strip() for h in settings.ALLOWED_HOSTS.split(",") if h.strip()] or ["*"]
    # Security-Audit M-01: ALLOWED_HOSTS='*' macht TrustedHostMiddleware zum No-Op.
    # Für internet-facing Production laut, aber NICHT-fatal warnen (LAN-by-IP/on-prem
    # bleiben absichtlich offen → kein Verhaltenswechsel, nur ein Log-Hinweis).
    _prod = getattr(settings, "ENVIRONMENT", "development").lower() == "production"
    _saas = getattr(settings, "DEPLOYMENT_MODE", "onprem").lower() == "saas"
    # SaaS (multi-tenant, internet-facing) MIT Wildcard = harter Fehler: ein
    # No-Op-TrustedHost ist dort nicht tolerierbar (Host-Header-Desync,
    # Cache-Poisoning ueber Tenants). On-Prem-Production bleibt eine WARNUNG —
    # LAN-by-IP-Zugriff ist dort eine bewusste, legitime Betriebsart (Review 2026-06-23).
    if hosts == ["*"] and _saas:
        raise RuntimeError(
            "ALLOWED_HOSTS='*' ist im SaaS-Modus nicht erlaubt — TrustedHost waere ein "
            "No-Op (Host-Header-Schutz aus). ALLOWED_HOSTS auf die echte(n) Domain(s) setzen."
        )
    if hosts == ["*"] and _prod:
        logging.getLogger("uvicorn.error").warning(
            "ALLOWED_HOSTS='*' (Production): Host-Header-Schutz (TrustedHost) ist deaktiviert. "
            "Für internet-facing Deployments ALLOWED_HOSTS auf die echte(n) Domain(s) setzen.",
        )
    return hosts


# Vuln-3 / CVE-2026-48710 "BadHost": validate the Host header against an
# operator-configured allowlist. Runs before the path-based middlewares
# (CSRF exemption, license, SPA routing) that a Host desync on an unpatched
# Starlette could otherwise confuse. No-op while ALLOWED_HOSTS="*" (the
# default). CORSMiddleware (below) wraps it too, but CORS never routes on
# the Host header, so TrustedHost still gets to reject a bad Host before any
# app logic runs.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=_allowed_hosts())

# Kundenfall 2026-11-15 (Log-Audit 8, NET-1): Client-IP je Anfrage fuer die
# AUTH-Zeilen von ``praxiszeit.security`` (``ip=`` im Dienstprotokoll).
from app.core.log_setup import (  # noqa: E402
    ClientIpContextMiddleware, install_access_log_filter, install_security_log_handler,
)
app.add_middleware(ClientIpContextMiddleware)
install_security_log_handler()
# Log-Audit 17 (NET-3): 2xx-Zeilen der Polling-Endpunkte nicht ins Access-Log.
install_access_log_filter()

# Configure CORS. Registered LAST (Finding 11) so Starlette makes it the
# OUTERMOST middleware — in Starlette, ``add_middleware`` builds the stack
# such that the most-recently-added middleware wraps everything added
# before it. CORS was previously added FIRST (innermost), so any
# short-circuited response from a middleware added after it — the CSRF/
# License/Impersonation 403s, the RequestSizeLimit 413, the TrustedHost 400
# — never passed back through CORSMiddleware and reached the browser with
# NO Access-Control-Allow-Origin header. The browser then reports a generic
# CORS/network error, hiding the real 403/413 from the frontend. Outermost
# CORS guarantees every response, including short-circuits, gets the
# correct CORS headers.
cors_origins = [origin.strip() for origin in settings.CORS_ORIGINS.split(",")]
_cors_is_wildcard = cors_origins == ["*"]
# F-024 audit: ``Cookie`` is a forbidden header name in browsers (JS cannot
# set it), so listing it in allow_headers is both pointless and misleading.
# ``X-CSRF-Token`` is the double-submit header the frontend mirrors the
# csrf_token cookie into — it must be allowlisted for cross-origin use.
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=not _cors_is_wildcard,  # Disable credentials with wildcard origins
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
    expose_headers=["X-Requires-TOTP", "X-Hidden-With-Data-Count"],
)

# Attach DB error logging handler (captures WARNING+ logs to error_logs table)
# DSGVO F-007: sqlalchemy.engine intentionally NOT attached (SQL queries can contain PII)
_db_error_handler = DBErrorHandler(SessionLocal)
_db_error_handler.setFormatter(logging.Formatter('%(message)s'))
logging.getLogger('uvicorn.error').addHandler(_db_error_handler)
logging.getLogger('fastapi').addHandler(_db_error_handler)
# Audit 2026-11-07 (S2-1) Fix-Runde: Datenbankfehler ohne Werte auch im
# Container-Log / logs/praxiszeit.log (uvicorn-Handler stehen beim Import schon).
from app.services.error_log_service import install_db_error_redaction  # noqa: E402
install_db_error_redaction()

# Register routers
app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(time_entries.router)
app.include_router(absences.router)
app.include_router(dashboard.router)
app.include_router(holidays.router)
app.include_router(reports.router)
app.include_router(change_requests.router)
app.include_router(company_closures.router)
app.include_router(error_logs.router)
app.include_router(vacation_requests.router)
app.include_router(journal.router)
app.include_router(import_xls.router)
app.include_router(superadmin.router)
app.include_router(tenant_billing.router)
app.include_router(me.router)
app.include_router(feedback.router)
app.include_router(public_signup.router)
app.include_router(billing.router)
app.include_router(billing.webhook_router)
# #305 Schichtplanung — global feature, gated per-tenant by the
# `shift_planning_enabled` setting (router returns 404 when off).
app.include_router(shift_planning.router)
# #312 Eigene Abwesenheitsgründe — Admin-CRUD + Mitarbeiter-Read (für den Picker).
app.include_router(absence_reasons.admin_router)
app.include_router(absence_reasons.read_router)
app.include_router(impersonation.router)
# Teil B: verkürzte Tage (Admin-CRUD, bucht Betriebsferien neu).
app.include_router(reduced_days.router)
app.include_router(reduced_days.read_router)
# #213 DB-Backup-Verwaltung — NUR On-Prem einbinden. Im SaaS-Modus darf ein
# Mandant nicht per API den (nicht tenant-scoped) DB-Server sichern/herunterladen
# (Daten-Exfiltration über Tenant-Grenzen). Hart gaten statt nur per Doku-Kommentar.
from app.core.deployment import is_onprem as _is_onprem
if _is_onprem():
    app.include_router(admin_backups.router)


@app.middleware("http")
async def tenant_metrics_middleware(request: Request, call_next):
    """Increment per-tenant HTTP counter before handing off to the route.
    Only adds a label lookup per request — cheap enough for the hot path."""
    tid = None
    from app.services.auth_service import bearer_token
    token = bearer_token(request.headers.get("authorization"))
    if token:
        try:
            from app.services.auth_service import decode_token
            payload = decode_token(token) or {}
            tid = payload.get("tid")
        except Exception:  # noqa: BLE001
            tid = None
    from app.services.tenant_metrics import record_request
    record_request(tid, request.method)
    return await call_next(request)


def _tenant_from_request(request: Request) -> Optional[str]:
    """Best-effort extraction of the caller's tenant_id for error attribution.

    Priority:
      1. ``request.state.tenant_id`` — set by ``get_current_user`` after a
         successful auth dependency. Always preferred (DB-truth).
      2. JWT ``tid`` claim from the bearer token — used as a fallback when
         the auth dependency itself raised (e.g. revoked token producing a
         500 in some downstream hook) so we still record a tenant.
      3. ``None`` — anonymous endpoints, missing/malformed bearer token, or
         infrastructure failures unrelated to a tenant. See
         ``error_log_service._scope_to_tenant`` for how NULL rows surface.
    """
    tid = getattr(request.state, "tenant_id", None)
    if tid:
        return tid
    from app.services.auth_service import bearer_token
    token = bearer_token(request.headers.get("authorization"))
    if token:
        try:
            from app.services.auth_service import decode_token
            payload = decode_token(token) or {}
            return payload.get("tid")
        except Exception:  # noqa: BLE001
            return None
    return None


def _capture_error_row(request: Request, *, level: str, message: str, status_code: int,
                       traceback_str: Optional[str] = None) -> None:
    """auth-11: schreibt eine ``error_logs``-Zeile und wirft NIE — fällt die
    Protokollierung aus (z. B. DB nicht erreichbar), darf daraus weder eine
    fertige 5xx-Antwort (``/api/health`` 503) noch der Originalfehler verdrängt
    werden; es bleibt bei einer Warnung im Log."""
    try:
        db = SessionLocal()
        try:
            from app.services.error_log_service import log_error
            from app.database import set_superadmin_context as _set_sa
            _set_sa(db)  # Error logging needs to bypass RLS
            kwargs = {"traceback_str": traceback_str} if traceback_str is not None else {}
            log_error(
                db=db,
                level=level,
                logger_name='http',
                message=message,
                path=request.url.path,
                method=request.method,
                status_code=status_code,
                tenant_id=_tenant_from_request(request),
                **kwargs,
            )
        finally:
            db.close()
    except Exception as log_exc:  # noqa: BLE001 — Protokollierung darf nie durchschlagen
        logging.getLogger(__name__).warning(
            "error_log write failed (%s) for %s %s", type(log_exc).__name__,
            request.method, request.url.path,
        )


@app.middleware("http")
async def capture_errors_middleware(request: Request, call_next):
    """Capture 5xx errors and log them to the error_logs table."""
    try:
        response = await call_next(request)
    except Exception as exc:
        from app.services.error_log_service import exception_frames, exception_summary
        # Audit 2026-11-07 (S2-1): nur Typ + SQLSTATE/Bedingung und der Stapel
        # ohne Meldung — ``str(exc)`` trug Statement-Werte und PG-DETAIL.
        _capture_error_row(
            request, level='critical', message=exception_summary(exc),
            traceback_str=exception_frames(exc), status_code=500,
        )
        raise
    internal = getattr(request.state, "report_internal_error", None)
    if internal is not None and response.status_code >= 500:
        # #557 D7: Programmfehler, den /api/feedback/send in eine 502 übersetzt hat
        # (der Nutzer bekommt „als Datei speichern“) — trotzdem protokollieren,
        # wie eine unbehandelte Ausnahme nur Typ und Stapel ohne Meldung.
        from app.services.error_log_service import exception_frames, exception_summary
        _capture_error_row(
            request, level='error', message=exception_summary(internal),
            traceback_str=exception_frames(internal), status_code=response.status_code,
        )
        return response
    if (
        response.status_code >= 500
        and not getattr(request.state, "db_unavailable", False)
        and not getattr(request.state, "report_upstream_failure", False)
    ):
        # Kundenfall 2026-11-15 (Log-Audit 10): eine 503 wegen kurz fehlender
        # Datenbank (db_errors.db_unavailable_handler) ist kein Programmfehler.
        # #557 (Review F3): ebenso wenig die 502 von /api/feedback/send, wenn
        # der Meldeserver nicht erreichbar ist oder ablehnt (Betriebszustand).
        _capture_error_row(
            request, level='error', status_code=response.status_code,
            message=f"HTTP {response.status_code} {request.method} {request.url.path}",
        )
    return response


# Root endpoint: only register when NOT serving frontend (Docker mode)
# In native mode (SERVE_FRONTEND=True), the SPA fallback serves index.html at /
if not settings.SERVE_FRONTEND:
    @app.get("/")
    def root():
        """Root endpoint."""
        # DSGVO F-015: don't expose /docs URL in production
        response = {"message": "PraxisZeit API", "version": APP_VERSION}
        if not _is_production:
            response["docs"] = "/docs"
        return response


def _public_license_state() -> Optional[dict]:
    """Security-Audit 2026-07-25 (F3): der Lizenz-Block fuer den PUBLIC,
    nicht authentifizierten ``/api/settings``-Endpoint.

    Bewusst OHNE jede Identitaet: ``customer_name`` (= der Praxisname),
    ``max_employees``, ``days_until_expiry`` und ``is_expired`` haben dort
    frueher jedem Unauthentifizierten verraten, WER die Instanz betreibt, wie
    gross die Praxis ist und wann sie im Ablauf-/Read-Only-Fenster steht —
    brauchbar fuer gezieltes Social Engineering und Angriffs-Timing.

    Uebrig bleibt nur ``read_only``: nicht identifizierend, aber noetig, damit
    die UI vor dem Login erklaeren kann, warum Schreibvorgaenge scheitern.
    Die vollstaendigen Lizenzdaten liefert die Admin-Sicht (authentifiziert).

    Release-Review 1.18.1: der Zustand haengt am READ-ONLY-Flag, nicht am
    Vorhandensein einer ``LicenseInfo``. Von den vier Lifespan-Zweigen, die
    Read-Only setzen, traegt nur einer (abgelaufene, aber lesbare Lizenz) ein
    ``LicenseInfo``; die drei anderen — ungueltige Signatur (der real
    passierte 1.5.x-Fall nach der Schluesselrotation), abgelaufene Demo und
    unparsebares Demo-Datum — rufen ``set_license_state(None, read_only=True)``.
    Dort fehlte der Schluessel ``license`` frueher komplett: die Middleware
    blockte jedes Schreiben mit 403, die Oberflaeche konnte es aber nicht
    erklaeren.

    Returns None nur, wenn weder eine Lizenz geladen ist NOCH Read-Only gilt
    (Beta / Docker / SaaS — der Normalfall).
    """
    from app.core import license as _license
    read_only = _license.is_read_only()
    if _license.get_current_license() is None and not read_only:
        return None
    return {"read_only": read_only}


@app.get("/api/settings")
def get_public_settings():
    """Public endpoint returning runtime-configurable UI settings (no auth required)."""
    from app.models.system_setting import SystemSetting
    from app.database import set_superadmin_context as _set_sa
    from app.services import special_days_service
    _default_tid = uuid.UUID("00000000-0000-0000-0000-000000000001")
    db = SessionLocal()
    try:
        _set_sa(db)  # Public endpoint needs to read global settings
        def _get(key, default="false"):
            s = db.query(SystemSetting).filter(
                SystemSetting.key == key,
                SystemSetting.tenant_id == _default_tid
            ).first()
            return s.value if s else default

        result = {
            "vacation_approval_required": _get("vacation_approval_required", "false").lower() == "true",
            # #144 §4 ArbZG: whether a documented break-exception needs admin approval.
            "break_exception_requires_approval": _get("break_exception_requires_approval", "false").lower() == "true",
            # #188: Sondertage 24./31.12. — der Kalender (auch für MA) markiert
            # `free`/`half_day` damit sichtbar. Single-Tenant/on-prem: Default-Tenant.
            "special_days": special_days_service.get_special_day_settings(db, _default_tid),
        }

        # License state (native installations). Nur das nicht-identifizierende
        # read_only-Flag — siehe _public_license_state (Security-Audit F3).
        license_state = _public_license_state()
        if license_state is not None:
            result["license"] = license_state

        return result
    finally:
        db.close()


@app.get("/api/status")
def public_status():
    """Public service-status aggregator used by the external status-page
    (Phase 8, Issue #99). Minimal surface — only reveals boolean health
    of each dependency so we don't leak operational details."""
    db_ok = False
    try:
        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
            db_ok = True
        finally:
            db.close()
    except Exception:  # noqa: BLE001
        db_ok = False

    try:
        from app.services.stripe_service import is_configured as stripe_ok_configured
        stripe_ok = stripe_ok_configured()
    except Exception:  # noqa: BLE001
        stripe_ok = False

    try:
        from app.services.mail_service import is_configured as mail_ok_configured
        mail_ok = mail_ok_configured()
    except Exception:  # noqa: BLE001
        mail_ok = False

    components = {
        "api": True,  # we're answering, so the API is up
        "database": db_ok,
        "stripe_configured": stripe_ok,
        "mail_configured": mail_ok,
    }
    healthy = all(v for k, v in components.items() if k in {"api", "database"})
    return {"status": "ok" if healthy else "degraded", "components": components}


@app.get("/api/system/info")
def system_info():
    """Public system info — lets the frontend branch on deployment mode
    without a login. Intentionally minimal: exposes only deployment_mode +
    version so we don't leak operational details to unauthenticated users."""
    # onboarding_enabled (Default-Tenant): Admin-Toggle für die Willkommens-Tour.
    # Default an; ein Lesefehler darf system/info NIE brechen → True.
    onboarding_enabled = True
    # shift_planning_enabled (#305): Feature-Flag, Default AUS. Nur ein Admin
    # kann es aktivieren; ein Lesefehler darf system/info NIE brechen → False.
    shift_planning_enabled = False
    # shift_planning_weekdays (#371): configurable planner weekdays (0=Mo…6=So),
    # Default Mo–Fr; a read error must never break system/info → default.
    shift_planning_weekdays = [0, 1, 2, 3, 4]
    # break_exception_allowed (#499): darf „Pflicht-Pause war nicht möglich"
    # angeboten werden? Default AN (bisheriges Verhalten); ein Lesefehler darf
    # system/info NIE brechen → True. Der Server setzt den Schalter an jedem
    # Schreibpfad selbst durch — die Oberfläche blendet nur die Checkbox aus.
    break_exception_allowed = True
    try:
        from app.models.system_setting import SystemSetting
        from app.database import set_superadmin_context as _set_sa
        from app.services import shift_planning_service as _sps
        _default_tid = uuid.UUID("00000000-0000-0000-0000-000000000001")
        _db = SessionLocal()
        try:
            _set_sa(_db)
            _s = _db.query(SystemSetting).filter(
                SystemSetting.key == "onboarding_enabled",
                SystemSetting.tenant_id == _default_tid,
            ).first()
            if _s is not None:
                onboarding_enabled = _s.value.strip().lower() == "true"
            _sp = _db.query(SystemSetting).filter(
                SystemSetting.key == "shift_planning_enabled",
                SystemSetting.tenant_id == _default_tid,
            ).first()
            if _sp is not None:
                shift_planning_enabled = _sp.value.strip().lower() == "true"
            shift_planning_weekdays = _sps.get_planning_weekdays(_db, _default_tid)
            _be = _db.query(SystemSetting).filter(
                SystemSetting.key == "break_exception_allowed",
                SystemSetting.tenant_id == _default_tid,
            ).first()
            if _be is not None:
                break_exception_allowed = _be.value.strip().lower() != "false"
        finally:
            _db.close()
    except Exception:  # noqa: BLE001
        onboarding_enabled = True
        shift_planning_enabled = False
        shift_planning_weekdays = [0, 1, 2, 3, 4]
        break_exception_allowed = True
    # #377: gesetzlicher Mindestlohn (rein statisch, kein DB-Zugriff → nie 500).
    from app.core import minimum_wage as _mw
    from app.services.timezone_service import today_local as _today_local
    minimum_wage = _mw.minimum_wage_info(_today_local())
    return {
        "deployment_mode": settings.DEPLOYMENT_MODE,
        "version": APP_VERSION,
        # beta: Lizenzpruefung deaktiviert; Frontend zeigt das "BETA"-Badge.
        "beta": settings.BETA_MODE,
        # onboarding_enabled: Admin kann die Erst-Login-Tour deaktivieren (Default an).
        "onboarding_enabled": onboarding_enabled,
        # shift_planning_enabled: Admin aktiviert die Schichtplanung (Default aus).
        "shift_planning_enabled": shift_planning_enabled,
        # shift_planning_weekdays: konfigurierte Planer-Wochentage (Default Mo–Fr).
        "shift_planning_weekdays": shift_planning_weekdays,
        # break_exception_allowed (#499): Checkbox „Pflicht-Pause war nicht
        # möglich" anbieten (Default an).
        "break_exception_allowed": break_exception_allowed,
        # minimum_wage (#377): {current, since, next} — für die Compliance-Anzeige.
        "minimum_wage": minimum_wage,
    }


@app.get("/api/health")
def health_check():
    """Health check endpoint with database connectivity test."""
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        return {"status": "healthy", "database": "connected"}
    except Exception:
        from fastapi.responses import JSONResponse
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "database": "disconnected"}
        )
    finally:
        db.close()


# --- Native mode: serve frontend static files directly from FastAPI ---
if settings.SERVE_FRONTEND:
    _frontend_dir = Path(settings.FRONTEND_DIR)
    if not _frontend_dir.is_absolute():
        _frontend_dir = Path(__file__).resolve().parent.parent / settings.FRONTEND_DIR
    _frontend_dir = _frontend_dir.resolve()

    @app.get("/sw.js")
    async def service_worker():
        """Service worker must not be cached."""
        sw_path = _frontend_dir / "sw.js"
        if sw_path.is_file():
            return FileResponse(
                str(sw_path),
                media_type="application/javascript",
                headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
            )
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=404, content={"detail": "Not found"})

    @app.get("/manifest.webmanifest")
    async def manifest():
        """PWA manifest."""
        manifest_path = _frontend_dir / "manifest.webmanifest"
        if manifest_path.is_file():
            return FileResponse(
                str(manifest_path),
                media_type="application/manifest+json",
                headers={"Cache-Control": "no-cache"},
            )
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=404, content={"detail": "Not found"})

    # SPA fallback middleware: serves frontend for non-API GET requests that
    # don't match a static file. Replaces nginx try_files $uri $uri/ /index.html.
    # Using middleware instead of a catch-all route avoids 405 errors for
    # POST/PUT/DELETE to API paths.
    _index_path = _frontend_dir / "index.html"
    _index_html = _index_path.read_bytes() if _index_path.is_file() else b""
    app.add_middleware(
        SPAFallbackMiddleware,
        frontend_dir=_frontend_dir,
        index_html=_index_html,
    )

    # Mount hashed assets with long cache (before middleware, so they're served directly)
    _assets_dir = _frontend_dir / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="static_assets")
