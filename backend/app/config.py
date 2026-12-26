import os
import re
import warnings
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import urlparse
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def is_placeholder_secret(value: str) -> bool:
    """True for the template values shipped in ``.env.example`` and
    ``praxiszeit.conf.example`` (``<…>``, ``BITTE_AENDERN…``, ``CHANGE_ME…``).

    The repository is public: a placeholder left in place is a secret everyone
    knows (forged tokens with SECRET_KEY, admin login with ADMIN_PASSWORD).
    """
    v = (value or "").strip()
    upper = v.upper()
    return (v.startswith("<") and v.endswith(">")) or "BITTE_AENDERN" in upper or "CHANGE_ME" in upper


# --- TOML Config Loader (native installations) ---
# If a praxiszeit.conf TOML file exists, load its values as environment
# variables before Pydantic Settings initializes. Environment variables
# and .env take precedence (Pydantic's default priority).

_TOML_CONFIG_PATHS = [
    Path("config/praxiszeit.conf"),        # Relative (native install layout)
    Path("/opt/praxiszeit/config/praxiszeit.conf"),  # Linux absolute
]

# Mapping from TOML sections+keys to environment variable names
_TOML_KEY_MAP = {
    ("server", "port"): "SERVER_PORT",
    ("server", "ssl_cert"): "SSL_CERT_PATH",
    ("server", "ssl_key"): "SSL_KEY_PATH",
    ("database", "data_dir"): "PG_DATA_DIR",
    ("practice", "name"): "PRACTICE_NAME",
    ("practice", "address"): "PRACTICE_ADDRESS",
    ("practice", "holiday_state"): "HOLIDAY_STATE",
    ("admin", "username"): "ADMIN_USERNAME",
    ("admin", "email"): "ADMIN_EMAIL",
    ("admin", "password"): "ADMIN_PASSWORD",
    ("admin", "first_name"): "ADMIN_FIRST_NAME",
    ("admin", "last_name"): "ADMIN_LAST_NAME",
    ("security", "secret_key"): "SECRET_KEY",
    ("security", "login_rate_limit"): "LOGIN_RATE_LIMIT",
    ("security", "cookie_secure"): "COOKIE_SECURE",
    ("license", "key_file"): "LICENSE_KEY_PATH",
    ("license", "demo_expires_at"): "LICENSE_DEMO_EXPIRES_AT",
    ("server", "port"): "SERVER_PORT",
    ("server", "http_redirect_port"): "SERVER_HTTP_REDIRECT_PORT",
    ("updates", "check_enabled"): "UPDATE_CHECK_ENABLED",
    ("updates", "server_url"): "UPDATE_SERVER_URL",
    ("updates", "check_interval_hours"): "UPDATE_CHECK_INTERVAL_HOURS",
    ("backup", "enabled"): "BACKUP_ENABLED",
    ("backup", "schedule"): "BACKUP_SCHEDULE",
    ("backup", "retention_days"): "BACKUP_RETENTION_DAYS",
    ("feedback", "report_key"): "FEEDBACK_REPORT_KEY",
    ("feedback", "report_base_url"): "FEEDBACK_REPORT_BASE_URL",
}

# #557 mrd-report-1: erlaubte Ziele der In-App-Meldung (Basis + Ausweichhost).
# Eigene Liste, NICHT updater._ALLOWED_UPDATE_HOSTS (die schützt Update-Downloads).
REPORT_ALLOWED_HOSTS: frozenset[str] = frozenset(
    {"report.mr-development.de", "praxiszeit.mr-development.de"}
)

# Meldeschlüssel mrk_<slug>_<zufall> (pzweb docs/protocols/mrd-report-1, ≤ 128).
_REPORT_KEY_RE = re.compile(r"mrk_[a-z0-9-]{2,32}_\S+", re.ASCII)
_REPORT_KEY_MAX = 128


def _load_toml_config():
    """Load praxiszeit.conf (TOML) and set values as env vars if not already set."""
    try:
        import tomllib
    except ImportError:
        try:
            import tomli as tomllib  # Python < 3.11 fallback
        except ImportError:
            return

    for config_path in _TOML_CONFIG_PATHS:
        if config_path.is_file():
            with open(config_path, "rb") as f:
                toml_data = tomllib.load(f)

            for (section, key), env_name in _TOML_KEY_MAP.items():
                if env_name in os.environ:
                    continue  # Env vars take precedence
                if section in toml_data and key in toml_data[section]:
                    value = toml_data[section][key]
                    os.environ[env_name] = str(value).lower() if isinstance(value, bool) else str(value)

            # SERVE_FRONTEND is implicitly true when loaded from TOML config
            if "SERVE_FRONTEND" not in os.environ:
                os.environ["SERVE_FRONTEND"] = "true"

            break  # Only load the first config file found


_load_toml_config()


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Environment
    ENVIRONMENT: str = "development"  # "development" or "production"

    # Deployment mode — steers which features are enabled at runtime:
    # - onprem (default, safe for existing installations): Single-tenant,
    #   license middleware active, self-service signup disabled, no billing UI.
    # - saas: Multi-tenant, public signup, Stripe billing, license middleware
    #   repurposed for per-tenant suspend.
    # Default = onprem so existing Docker + native installs upgrade without
    # any env changes.
    DEPLOYMENT_MODE: Literal["saas", "onprem"] = "onprem"

    # Database
    DATABASE_URL: str

    # Security
    SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    # Audit 2026-12 (R1-E1-03, ASVS 7.3.1): Leerlaufgrenze. Jedes /auth/refresh
    # stellt ein neues Refresh-Cookie aus, das nach so vielen Stunden ohne
    # weiteren Refresh abläuft — nie später als REFRESH_TOKEN_EXPIRE_DAYS nach
    # der Anmeldung (absolute Grenze).
    REFRESH_TOKEN_IDLE_HOURS: int = 12

    # CORS
    CORS_ORIGINS: str = "http://localhost,http://localhost:5173"

    # Host header allowlist (TrustedHostMiddleware). Comma-separated hostnames.
    # Default "*" = accept any Host (no behaviour change for on-prem / LAN-by-IP
    # installs and tests). Internet-facing deployments SHOULD set this to the
    # served domain(s) — e.g. ALLOWED_HOSTS=praxis.example.com — to reject
    # spoofed/malformed Host headers (defence-in-depth vs Starlette CVE-2026-48710
    # "BadHost", which can desync request.url.path from the routed path).
    ALLOWED_HOSTS: str = "*"

    # Cookie security (set COOKIE_SECURE=false only for local HTTP development)
    COOKIE_SECURE: bool = True
    COOKIE_SAMESITE: str = "lax"

    # TOTP 2FA issuer name shown in authenticator apps
    TOTP_ISSUER: str = "PraxisZeit"

    # Rate limiting (increase for E2E test environments)
    LOGIN_RATE_LIMIT: str = "5/minute"
    # F-063: refresh rate limit — also needs to be raised for E2E where
    # every test mount triggers one /auth/refresh call via hydrate().
    REFRESH_RATE_LIMIT: str = "10/minute"
    # GDPR Art. 15 self-service export (/api/me/data-export). The limit is
    # per IP, so a whole E2E suite counts as one client: at 5/day the suite is
    # only cleanly runnable five times per day per machine, and the sixth run
    # fails on a 429 that has nothing to do with the code under test. Same
    # opt-out as the two above — raise it in the E2E .env, leave the
    # production default alone.
    DATA_EXPORT_RATE_LIMIT: str = "5/day"

    # Native mode: serve frontend static files directly from FastAPI (no nginx)
    SERVE_FRONTEND: bool = False
    FRONTEND_DIR: str = "../frontend/dist"
    # Native mode: directory of praxiszeit.log / service-stderr.log (problem-report log extract, #557)
    REPORT_LOG_DIR: str = "logs"

    # H2: whether to trust client-supplied X-Real-IP / X-Forwarded-For for
    # rate-limiting. Only safe when a reverse proxy WE control (nginx/Caddy)
    # sets these from the real socket. When the app is directly exposed
    # (native mode) a client can spoof them to rotate rate-limit buckets and
    # defeat the login limit. None = auto: trust only when NOT serving the
    # frontend ourselves (i.e. behind a proxy). Override explicitly if needed.
    TRUST_PROXY_HEADERS: Optional[bool] = None

    # Beta-Phase: solange True ist die Lizenzpruefung KOMPLETT deaktiviert —
    # keine Lizenz noetig, kein Read-Only, kein Mitarbeiter-Limit. Das Frontend
    # zeigt ein "BETA"-Badge (Flag kommt aus /api/health). Vor dem ersten
    # kostenpflichtigen Release auf False setzen (dann greift die Lizenzlogik).
    BETA_MODE: bool = True

    # License key file path (native installations only)
    LICENSE_KEY_PATH: Optional[str] = None

    # Demo-Mode (Native): wenn keine LICENSE_KEY_PATH und LICENSE_DEMO_EXPIRES_AT
    # gesetzt ist, laeuft die App bis zum genannten Datum mit voller
    # Funktionalitaet, danach Read-Only. Format ISO-Date YYYY-MM-DD.
    # Wird vom Setup-Wizard auf Install-Datum + 30 Tage gesetzt; im
    # Production-Install bleibt es leer und der Lizenz-Pfad ist gesetzt.
    LICENSE_DEMO_EXPIRES_AT: Optional[str] = None

    # Native-mode: HTTP / HTTPS-Listener-Ports (vom Wizard konfigurierbar).
    # Default 443 / 80 — Backend rendert sie auch in keinen externen
    # URLs ausser im Update-Banner; primaer fuer den Service-Wrapper, der
    # uvicorn mit --port startet.
    SERVER_PORT: int = 443
    SERVER_HTTP_REDIRECT_PORT: int = 80

    # Update server URL (native installations only)
    UPDATE_SERVER_URL: Optional[str] = None
    UPDATE_CHECK_INTERVAL_HOURS: int = 12
    # Menschlich aufrufbare Downloadseite (Shop), auf die das Admin-Update-Banner
    # verlinkt, wenn eine neue Version verfügbar ist. (Die Direkt-Artefakt-URL
    # kommt separat aus dem signierten Update-Manifest.)
    DOWNLOAD_PAGE_URL: str = "https://praxiszeit.mr-development.de"

    # Feedback / Bug-Reporting: base URL of the pzweb bug-tracker the in-app
    # report endpoint proxies to (POST {url}/v1/bugs). Host must be in
    # updater._ALLOWED_UPDATE_HOSTS. See routers/feedback.py.
    FEEDBACK_SERVER_URL: str = "https://praxiszeit.mr-development.de"
    # #557 mrd-report-1: Meldeschlüssel (leer → Altweg /v1/bugs) und Basis-URL
    # (POST {url}/v1/reports, Host in REPORT_ALLOWED_HOSTS). Der Schlüssel wird
    # nie protokolliert. Siehe services/report_client.py.
    FEEDBACK_REPORT_KEY: str = ""
    FEEDBACK_REPORT_BASE_URL: str = "https://report.mr-development.de"

    # SMTP — used by the self-service signup flow (Phase 3). If MAIL_HOST is
    # unset, mail_service.send() logs the email body and returns True; in
    # production (DEPLOYMENT_MODE=saas) these MUST be configured.
    MAIL_HOST: Optional[str] = None
    MAIL_PORT: int = 587
    MAIL_USER: Optional[str] = None
    MAIL_PASS: Optional[str] = None
    MAIL_FROM: Optional[str] = None
    MAIL_STARTTLS: bool = True

    # Stripe — used by /api/billing/* and /api/webhooks/stripe (Phase 4).
    # All optional; when STRIPE_SECRET_KEY is unset the billing router
    # returns 503 ("Zahlungsabwicklung nicht konfiguriert") so an admin
    # can still see their plan via /api/tenant/billing while Stripe setup
    # is pending.
    STRIPE_SECRET_KEY: Optional[str] = None
    STRIPE_WEBHOOK_SECRET: Optional[str] = None
    STRIPE_PRICE_STARTER_MONTHLY: Optional[str] = None
    STRIPE_PRICE_STARTER_YEARLY: Optional[str] = None
    STRIPE_PRICE_PRO_MONTHLY: Optional[str] = None
    STRIPE_PRICE_PRO_YEARLY: Optional[str] = None
    # Grace period before a canceled subscription flips to 'suspended'.
    STRIPE_CANCEL_GRACE_DAYS: int = 30

    # Optional — operator alerts (Phase 7). Unset → alerts are logged only.
    SLACK_WEBHOOK_URL: Optional[str] = None

    # S-M01: canonical public base URL of the SaaS app, used to build
    # signup verification / resend links. Building these from the request
    # Origin header lets an attacker inject an arbitrary host into the
    # verification email. Default to the known prod app URL; an empty value
    # falls back to the path-only link form.
    SAAS_APP_URL: str = "https://praxiszeit.mr-development.de"

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, v: str) -> str:
        weak_indicators = ["change", "secret", "default", "example", "12345", "password"]
        if is_placeholder_secret(v):
            raise ValueError(
                "SECRET_KEY is still the placeholder from the example file. "
                "Generate one with: python -c \"import secrets; print(secrets.token_hex(64))\""
            )
        if len(v) < 32:
            raise ValueError(
                "SECRET_KEY must be at least 32 characters. "
                "Generate one with: python -c \"import secrets; print(secrets.token_hex(64))\""
            )
        if any(word in v.lower() for word in weak_indicators):
            raise ValueError(
                "SECRET_KEY appears to be a default/weak value. "
                "Generate a secure one with: python -c \"import secrets; print(secrets.token_hex(64))\""
            )
        return v

    @field_validator("CORS_ORIGINS")
    @classmethod
    def validate_cors_origins(cls, v: str) -> str:
        if v.strip() == "*":
            warnings.warn(
                "CORS_ORIGINS is set to '*' (all origins). "
                "This is insecure for production! Set specific origins in .env, e.g.: "
                "CORS_ORIGINS=https://praxis.example.com",
                stacklevel=2,
            )
        return v

    @field_validator("FEEDBACK_SERVER_URL")
    @classmethod
    def _validate_feedback_server_url(cls, v: str) -> str:
        """#136 hardening: the feedback target must be a bare https origin (no
        path/query/fragment) so routers/feedback.py can safely append
        '/v1/bugs' — prevents path-injection on misconfiguration."""
        parsed = urlparse(v)
        if parsed.scheme != "https":
            raise ValueError("FEEDBACK_SERVER_URL must use https://")
        if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
            raise ValueError(
                "FEEDBACK_SERVER_URL must be a bare host (no path/query/fragment)"
            )
        return v.rstrip("/")

    @field_validator("FEEDBACK_REPORT_BASE_URL")
    @classmethod
    def _validate_feedback_report_base_url(cls, v: str) -> str:
        """#557: bare https origin, host in REPORT_ALLOWED_HOSTS (no port,
        userinfo, path, query or fragment) — report_client appends '/v1/reports'."""
        parsed = urlparse(v.strip())
        if parsed.scheme != "https":
            raise ValueError("FEEDBACK_REPORT_BASE_URL must use https://")
        if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
            raise ValueError(
                "FEEDBACK_REPORT_BASE_URL must be a bare host (no path/query/fragment)"
            )
        host = parsed.hostname or ""
        if parsed.netloc.lower() != host or host not in REPORT_ALLOWED_HOSTS:
            raise ValueError(
                "FEEDBACK_REPORT_BASE_URL host not allowed (allowed: "
                + ", ".join(sorted(REPORT_ALLOWED_HOSTS)) + ")"
            )
        return f"https://{host}"

    @field_validator("FEEDBACK_REPORT_KEY")
    @classmethod
    def _validate_feedback_report_key(cls, v: str) -> str:
        """#557: ein Tippfehler im Meldeschlüssel darf den Start nie verhindern —
        ungültig → Warnung (ohne den Wert) und Altweg (leer)."""
        v = (v or "").strip()
        if not v:
            return ""
        if len(v) > _REPORT_KEY_MAX or not _REPORT_KEY_RE.fullmatch(v):
            warnings.warn(
                "FEEDBACK_REPORT_KEY is not a valid reporting key (mrk_<product>_<token>, "
                "max. 128 characters) and is ignored; in-app reports use the legacy path.",
                stacklevel=2,
            )
            return ""
        return v

    # Organisation / DSGVO F-016: configurable practice info for Excel exports
    PRACTICE_NAME: str = "Praxis"
    PRACTICE_ADDRESS: str = ""

    # Holidays
    HOLIDAY_STATE: str = "Bayern"  # German state for public holidays

    # Initial Admin
    ADMIN_USERNAME: str = "admin"
    ADMIN_EMAIL: str
    ADMIN_PASSWORD: str
    ADMIN_FIRST_NAME: str = "Admin"
    ADMIN_LAST_NAME: str = "Praxis"

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
        extra="ignore"
    )

    @property
    def trust_proxy_headers(self) -> bool:
        """H2: resolve whether client X-Real-IP / X-Forwarded-For may be trusted
        for rate-limiting. Auto-default: trust only when a reverse proxy fronts
        the app (i.e. we are NOT serving the frontend ourselves). Native mode
        (SERVE_FRONTEND=True) is directly exposed → never trust client headers."""
        if self.TRUST_PROXY_HEADERS is not None:
            return self.TRUST_PROXY_HEADERS
        return not self.SERVE_FRONTEND


settings = Settings()
