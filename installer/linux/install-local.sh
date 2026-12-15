#!/bin/bash
# PraxisZeit Local Installer (System-Pakete)
# Nutzt systemweit installiertes Python + PostgreSQL statt gebündelter Binaries.
# Für lokale Tests und Entwicklung.
set -euo pipefail

VERSION="1.2.0"
INSTALL_DIR="${1:-/opt/praxiszeit}"
REPO_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
SERVICE_USER="praxiszeit"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

info()  { echo -e "${GREEN}>>>${NC} $*"; }
warn()  { echo -e "${YELLOW}>>>${NC} $*"; }
error() { echo -e "${RED}>>>${NC} $*" >&2; }

# SR-01 (Security-Audit 2026-11-28), wie installer/linux/install.sh: root
# schreibt nie unterhalb von data/logs/config (gehoeren dem Dienstkonto) und
# fuehrt nichts aus, was das Dienstkonto veraendern konnte. Frueher gehoerte
# per `chown -R` alles dem Dienst — ein zweiter Lauf startete dann dessen
# venv/bin/pip als root.
as_service() {
    # SR-01-Review: im Update-Fall laufen hierueber auch Programme, die das
    # Dienstkonto bis 1.26.0 veraendern konnte (alte PG-Binaries). Am Terminal
    # von root koennten sie per TIOCSTI Befehle in root's Shell tippen oder
    # Eingaben mitlesen — auch als zurueckgelassener Hintergrundprozess. Darum
    # eigene Sitzung ohne steuerndes Terminal (setsid) und keine
    # Terminal-Deskriptoren: stdin /dev/null, stdout/stderr ueber eine Pipe
    # (cat laeuft als root). Pipes/Dateien bleiben unveraendert.
    (
        [ -t 0 ] && exec </dev/null
        [ -t 1 ] && exec > >(cat)
        [ -t 2 ] && exec 2> >(cat >&2)
        if command -v runuser >/dev/null 2>&1; then
            exec runuser -u "${SERVICE_USER}" -- setsid --wait "$@"
        else
            exec sudo -u "${SERVICE_USER}" -- setsid --wait "$@"
        fi
    )
}

# Abbruch bei Symlinks, die nicht root gehoeren (kann das Dienstkonto gelegt haben).
refuse_service_symlinks() {
    local p owner
    for p in "$@"; do
        if [ -L "$p" ]; then
            owner=$(stat -c %u "$p")
            if [ "$owner" != "0" ]; then
                error "Sicherheitsabbruch: ${p} ist ein symbolischer Link, der nicht root gehoert (UID ${owner})."
                error "Selbst angelegt? Dann: chown -h root:root ${p} — und erneut starten."
                exit 1
            fi
        fi
    done
}

# PR #590 Review (F02): eine in diesem Lauf angelegte Quarantaene am Ende
# deutlich nennen (EXIT-Trap: auch bei Abbruch).
QUARANTINE_DIR=""
report_quarantine() {
    [ -n "${QUARANTINE_DIR:-}" ] || return 0
    echo ""
    echo "=============================================="
    echo -e "  ${YELLOW}Beiseitegelegte Dateien${NC}"
    echo "=============================================="
    echo "  Der Installer hat Eintraege, die nicht zu PraxisZeit gehoeren oder"
    echo "  root gehoerten, beiseitegelegt (diese Eintraege wurden nicht geloescht):"
    echo "    ${QUARANTINE_DIR}"
    echo "  Bitte pruefen; nicht mehr benoetigte Dateien dort von Hand entfernen."
    echo ""
}
trap report_quarantine EXIT

# PR #590 Review (F06): liegt der Repo-Checkout im Installationsverzeichnis,
# wuerde er gleich in die Quarantaene verschoben (oder root kopierte aus einem
# Baum, den das Dienstkonto veraendern kann) -> vor jeder Aenderung abbrechen.
refuse_package_inside_install_dir() {
    local pkg inst
    pkg="$(readlink -f "${REPO_DIR}")"
    inst="$(readlink -m "${INSTALL_DIR}")"
    case "${pkg}/" in
        "${inst}/"*)
            error "Der Repo-Checkout liegt im Installationsverzeichnis (${pkg})."
            error "Bitte das Repo ausserhalb des Installationsverzeichnisses ablegen oder ein anderes Installationsverzeichnis angeben."
            exit 1 ;;
    esac
    # Die Quarantaene unten verschiebt alles, was nicht zu PraxisZeit gehoert —
    # ein versehentlich genanntes fremdes Verzeichnis (z. B. /opt) waere sonst
    # ausgeraeumt. Nicht leer und ohne jedes Kennzeichen einer Installation ->
    # Abbruch.
    if [ -d "${INSTALL_DIR}" ] && [ -n "$(ls -A "${INSTALL_DIR}")" ] \
            && [ ! -e "${INSTALL_DIR}/praxiszeit-server.py" ] && [ ! -e "${INSTALL_DIR}/config/praxiszeit.conf" ] \
            && [ ! -e "${INSTALL_DIR}/venv" ]; then
        error "${INSTALL_DIR} ist nicht leer und keine PraxisZeit-Installation — Abbruch."
        exit 1
    fi
}

echo ""
echo "=============================================="
echo "  PraxisZeit Local Installer v${VERSION}"
echo "  (System-Pakete, kein Docker)"
echo "=============================================="
echo ""

# --- Pre-flight ---

if [ "$EUID" -ne 0 ]; then
    error "Bitte mit sudo ausfuehren: sudo $0 [install-dir]"
    exit 1
fi

for cmd in python3 pg_isready initdb pg_ctl psql; do
    if ! command -v "$cmd" &>/dev/null; then
        error "'$cmd' nicht gefunden. Bitte installieren:"
        error "  Arch: sudo pacman -S postgresql python"
        error "  Ubuntu: sudo apt install postgresql python3 python3-venv"
        exit 1
    fi
done

info "Python: $(python3 --version)"
info "PostgreSQL: $(pg_isready --version 2>/dev/null || psql --version)"
info "Repo: ${REPO_DIR}"
info "Ziel: ${INSTALL_DIR}"
echo ""

# --- Konfiguration abfragen ---

read -rp "Praxis-Name [Testpraxis]: " PRACTICE_NAME
PRACTICE_NAME=${PRACTICE_NAME:-Testpraxis}

read -rp "Admin-E-Mail [admin@local.test]: " ADMIN_EMAIL
ADMIN_EMAIL=${ADMIN_EMAIL:-admin@local.test}

read -rp "Admin-Passwort [Admin2025!test]: " ADMIN_PASSWORD
ADMIN_PASSWORD=${ADMIN_PASSWORD:-Admin2025!test}

read -rp "HTTP-Port [8443]: " PORT
PORT=${PORT:-8443}

echo ""
read -rp "Installation starten? [J/n]: " CONFIRM
CONFIRM=${CONFIRM:-J}
if [ "${CONFIRM,,}" != "j" ]; then
    echo "Abgebrochen."
    exit 0
fi

# --- Verzeichnisstruktur ---

refuse_package_inside_install_dir

info "Erstelle System-Benutzer '${SERVICE_USER}'..."
if ! id "${SERVICE_USER}" &>/dev/null; then
    useradd --system --home-dir "${INSTALL_DIR}" --shell /usr/sbin/nologin "${SERVICE_USER}"
fi

info "Erstelle Verzeichnisse..."
refuse_service_symlinks "${INSTALL_DIR}"
mkdir -p "${INSTALL_DIR}"
chown -h root:root "${INSTALL_DIR}"
chmod 755 "${INSTALL_DIR}"

# PR #590 Review (F14), wie install.sh: bis 1.26.0 gehoerte die Wurzel dem
# Dienstkonto; was es dort anlegte (json.py, shlex/ …), stuende bei einem
# root-Aufruf von start.sh/praxiszeit-server.py als sys.path[0] vor der
# Standardbibliothek. Nur die Positivliste bleibt, der Rest wird beiseitegelegt
# (rename, folgt keinem Link, nichts wird geloescht) in einen root-eigenen
# Ordner .quarantaene-XXXXXX (0700). Die Wurzel gehoert ab hier root.
quarantine() {  # $1 = Pfad, $2 = Unterordner je Herkunft
    if [ -z "${QUARANTINE_DIR:-}" ]; then
        QUARANTINE_DIR="$(mktemp -d "${INSTALL_DIR}/.quarantaene-XXXXXX")"
        chmod 700 "${QUARANTINE_DIR}"
    fi
    mkdir -p "${QUARANTINE_DIR}/$2"
    warn "Sicherheitspruefung: beiseitegelegt $1 -> ${QUARANTINE_DIR}/$2/"
    mv "$1" "${QUARANTINE_DIR}/$2/"
}
quarantine_foreign_top_level() {
    local entries=() e name
    while IFS= read -r -d '' e; do entries+=("$e"); done \
        < <(find "${INSTALL_DIR}" -mindepth 1 -maxdepth 1 -print0)
    for e in ${entries[@]+"${entries[@]}"}; do
        name="${e##*/}"
        case "$name" in
            bin|app|venv|praxiszeit-server.py|start.sh|data|config|logs) continue ;;
            .quarantaene-*)
                if [ -n "$(find "$e" -prune -type d -user root)" ]; then continue; fi ;;
        esac
        quarantine "$e" installordner
    done
}
quarantine_foreign_top_level

refuse_service_symlinks "${INSTALL_DIR}/data" "${INSTALL_DIR}/logs" "${INSTALL_DIR}/config" \
    "${INSTALL_DIR}/config/praxiszeit.conf"
for d in data logs config; do
    target="${INSTALL_DIR}/${d}"
    if [ ! -e "${target}" ]; then
        mkdir "${target}"
    elif [ ! -d "${target}" ]; then
        error "${target} ist kein Verzeichnis — Abbruch."; exit 1
    fi
    [ -L "${target}" ] && target=$(readlink -f "${target}")
    chown -h "${SERVICE_USER}:${SERVICE_USER}" "${target}"
done
as_service mkdir -p "${INSTALL_DIR}/data/db" "${INSTALL_DIR}/data/backups" "${INSTALL_DIR}/config/ssl"

# PR #590 Review (F03), wie install.sh: root-eigene Eintraege direkt in logs/
# (z. B. eine von einem root-Aufruf angelegte praxiszeit.log) liessen den Dienst
# beim Import scheitern. Beiseitelegen, nie chown.
quarantine_root_owned_logs() {
    local entries=() e logs_dir
    logs_dir="$(readlink -f "${INSTALL_DIR}/logs")"
    while IFS= read -r -d '' e; do entries+=("$e"); done \
        < <(find "${logs_dir}" -mindepth 1 -maxdepth 1 -user root -print0)
    for e in ${entries[@]+"${entries[@]}"}; do
        quarantine "$e" logs
    done
}
quarantine_root_owned_logs
chmod 750 "${INSTALL_DIR}/data" "${INSTALL_DIR}/logs"

# --- Python venv statt gebündeltem Python ---

info "Erstelle Python Virtual Environment..."
# Immer frisch (rm -rf folgt keinen Links): pip laeuft gleich als root.
rm -rf "${INSTALL_DIR:?}/venv"
python3 -m venv "${INSTALL_DIR}/venv"
"${INSTALL_DIR}/venv/bin/pip" install -q --upgrade pip

info "Installiere Python-Abhaengigkeiten..."
"${INSTALL_DIR}/venv/bin/pip" install -q -r "${REPO_DIR}/backend/requirements.txt"

# --- Anwendungsdateien kopieren ---

info "Kopiere Backend..."
rm -rf "${INSTALL_DIR:?}/app"
mkdir -p "${INSTALL_DIR}/app/backend"
cp -r "${REPO_DIR}/backend/app" "${INSTALL_DIR}/app/backend/"
cp -r "${REPO_DIR}/backend/alembic" "${INSTALL_DIR}/app/backend/"
cp "${REPO_DIR}/backend/alembic.ini" "${INSTALL_DIR}/app/backend/"
cp "${REPO_DIR}/backend/init-db-user.sql" "${INSTALL_DIR}/app/backend/"

info "Baue Frontend..."
if [ -d "${REPO_DIR}/frontend/dist" ]; then
    info "Frontend-Build gefunden, kopiere..."
    mkdir -p "${INSTALL_DIR}/app/frontend"
    cp -r "${REPO_DIR}/frontend/dist/"* "${INSTALL_DIR}/app/frontend/"
else
    warn "Kein Frontend-Build gefunden (frontend/dist/)."
    warn "Bitte 'cd frontend && npm run build' ausfuehren und erneut installieren."
fi

# --- Process Manager (angepasst fuer System-Pakete) ---

info "Installiere Process Manager..."
rm -f "${INSTALL_DIR}/praxiszeit-server.py" "${INSTALL_DIR}/start.sh"
cp "${REPO_DIR}/praxiszeit-server.py" "${INSTALL_DIR}/praxiszeit-server.py"

# Wrapper-Script das System-PostgreSQL-Binaries und venv nutzt
cat > "${INSTALL_DIR}/start.sh" << 'STARTEOF'
#!/bin/bash
# PraxisZeit Start-Wrapper
DIR="$(cd "$(dirname "$0")" && pwd)"

# PostgreSQL-Binaries aus System-PATH nutzen
export PATH="/usr/bin:$PATH"

# Python aus venv
exec "${DIR}/venv/bin/python3" "${DIR}/praxiszeit-server.py" "$@"
STARTEOF
chmod +x "${INSTALL_DIR}/start.sh"

# Patch: Process Manager soll System-PG-Binaries finden
# Symlink bin/postgresql/bin -> /usr/bin (wo pg_ctl etc. liegen)
rm -rf "${INSTALL_DIR:?}/bin"
mkdir -p "${INSTALL_DIR}/bin/postgresql"
ln -sfn "/usr/bin" "${INSTALL_DIR}/bin/postgresql/bin"

# --- Secret Key generieren ---

SECRET_KEY=$("${INSTALL_DIR}/venv/bin/python3" -c "import secrets; print(secrets.token_hex(64))")

# --- Konfiguration schreiben ---

info "Schreibe Konfiguration..."
# Als Dienstkonto (config/ gehoert ihm), von Anfang an 0600.
as_service sh -c 'umask 077; cat > "$1"' sh "${INSTALL_DIR}/config/praxiszeit.conf" << CONFEOF
[server]
port = ${PORT}
# Kein SSL fuer lokalen Test
ssl_cert = ""
ssl_key = ""

[database]
data_dir = "data/db"
superuser = "praxiszeit"
app_user = "praxiszeit_app"

[practice]
name = "${PRACTICE_NAME}"
holiday_state = "Bayern"

[admin]
username = "admin"
email = "${ADMIN_EMAIL}"
password = "${ADMIN_PASSWORD}"

[security]
secret_key = "${SECRET_KEY}"
login_rate_limit = "10/minute"
cookie_secure = false

[license]
# key_file = "config/license.key"

[updates]
check_enabled = false

[backup]
enabled = true
schedule = "02:00"
retention_days = 31
CONFEOF

as_service chmod 600 "${INSTALL_DIR}/config/praxiszeit.conf"

# --- Berechtigungen ---
# Programmteile gehoeren root (der Dienst schreibt dort nicht), data/logs/config
# dem Dienstkonto (oben angelegt). -P: keinem Link folgen.
chown -R -P root:root "${INSTALL_DIR}/venv" "${INSTALL_DIR}/app" "${INSTALL_DIR}/bin" \
    "${INSTALL_DIR}/praxiszeit-server.py" "${INSTALL_DIR}/start.sh"

# --- systemd Service ---

info "Installiere systemd Service..."
cat > /etc/systemd/system/praxiszeit.service << SVCEOF
[Unit]
Description=PraxisZeit Zeiterfassung
After=network.target
# #427: Ohne Obergrenze startet systemd endlos neu und der Dienst wechselt
# staendig zwischen "activating" und "auto-restart" — er endet nie in "failed".
# Fuenf Fehlversuche in fuenf Minuten (bei RestartSec=10 also ein anhaltender
# Fehler, kein einmaliger Ausrutscher) fuehren jetzt zu einem ehrlichen
# "failed", das `systemctl status` auch anzeigt. Beide Schluessel gehoeren seit
# systemd 230 in [Unit]; in [Service] werden sie kommentarlos ignoriert.
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
Type=simple
User=praxiszeit
Group=praxiszeit
WorkingDirectory=${INSTALL_DIR}
ExecStart=${INSTALL_DIR}/start.sh start
ExecStop=${INSTALL_DIR}/start.sh stop
Restart=on-failure
RestartSec=10
Environment=PYTHONUNBUFFERED=1
# Neue Dateien (Sicherungen, Logs, Schluessel) nur fuer den Dienstbenutzer.
UMask=0077

[Install]
WantedBy=multi-user.target
SVCEOF

systemctl daemon-reload
systemctl enable praxiszeit

# --- Fertig ---

echo ""
echo "=============================================="
echo -e "  ${GREEN}PraxisZeit installiert!${NC}"
echo "=============================================="
echo ""
echo "  Verzeichnis:  ${INSTALL_DIR}"
echo "  Starten:      sudo systemctl start praxiszeit"
echo "  Status:       sudo systemctl status praxiszeit"
echo "  Logs:         ${INSTALL_DIR}/logs/praxiszeit.log"
echo "  Manuell:      sudo -u praxiszeit ${INSTALL_DIR}/start.sh start"
echo ""
echo "  Nach dem Start erreichbar unter:"
echo "    http://localhost:${PORT}"
echo ""
echo "  Login: admin / ${ADMIN_PASSWORD}"
echo ""
