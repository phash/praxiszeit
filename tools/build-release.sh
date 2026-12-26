#!/bin/bash
# PraxisZeit Release Builder
# Baut Installer-Pakete fuer Linux und Windows mit gebuendelten Binaries,
# dazu das Docker-Bundle. macOS wird seit 1.29.0 nicht mehr angeboten
# (Entscheidung 2026-12-25): der Standardlauf baut keine macOS-Pakete mehr.
#
# Usage:
#   bash tools/build-release.sh                    # Build aller ausgelieferten Plattformen (Linux, Windows, Docker)
#   bash tools/build-release.sh --linux-only       # Nur Linux
#   bash tools/build-release.sh --windows-only     # Nur Windows
#   bash tools/build-release.sh --macos-only       # Nur macOS (nicht ausgeliefert, nur bewusster Aufruf)
#   bash tools/build-release.sh --skip-download    # Binaries nicht neu laden (cache)
#   bash tools/build-release.sh --version 1.3.0    # Versionsnummer setzen
set -euo pipefail

# =============================================================================
# Konfiguration — Versionen der gebuendelten Binaries
# =============================================================================

APP_VERSION="1.28.2"
PYTHON_VERSION="3.13.18"
# python-build-standalone Release-Tag (Format: YYYYMMDD)
# 20261110 buendelt weiter CPython 3.13.18 und OpenSSL 3.5.9, aber expat 2.10.0
# (CVE-2026-113351, -115506 Billion Laughs, -117610, -118370) und zlib 1.4
# (Dependency-Check 1.25.0; glibc-Bedarf unveraendert 2.17, macOS-Pakete ohne
# Funde in tools/macho_deps.py). Davor 20261026 buendelte CPython 3.13.18
# (Security-Punktrelease: tarfile, tempfile,
# http.cookiejar, eMudhra-Denylist, expat 2.9.0; Release 1.20.2), glibc-Bedarf
# unveraendert 2.17. Davor 20261021 = 3.13.17 (Security-Review 2026-10-26).
# Davor 20261001 buendelte CPython 3.13.16 (u. a. SSLContext-Use-after-free behoben)
# mit OpenSSL 3.5.9, expat 2.8.5 und xz 5.8.4 (Dependency-Review 1.19.2).
# Davor 20260825 = 3.13.15 / OpenSSL 3.5.8; davor 20260510 = OpenSSL 3.5.6.
# Der Interpreter gehoert zu ALLEN vier nativen Kundenpaketen, das ist also
# ausgelieferte Angriffsflaeche, nicht nur Bauwerkzeug (Release-Review 1.19.0).
# Beim Anheben: die vier Assets vorher auf HTTP 200 pruefen (nicht jede
# CPython-Punktversion hat ein python-build-standalone-Release) und danach am
# gebauten Artefakt gegenmessen:
#   build/release-<ver>/linux/bin/python/bin/python3 -c "import ssl; print(ssl.OPENSSL_VERSION)"
PYTHON_STANDALONE_TAG="20261110"
# Audit 2026-11-07 S3-05: SHA256 jedes der vier Interpreter-Archive, gegen die
# SHA256SUMS des python-build-standalone-Releases abgeglichen. Beim Anheben von
# PYTHON_VERSION/PYTHON_STANDALONE_TAG mitziehen:
#   curl -fsSL https://github.com/astral-sh/python-build-standalone/releases/download/<tag>/SHA256SUMS \
#     | grep -E 'cpython-<ver>\+<tag>-.*-install_only.tar.gz'
# Der Build prueft jedes Archiv - auch einen Cache-Treffer - und bricht bei
# Abweichung ab; ohne Pin kaeme ein veraenderter Interpreter in alle vier
# nativen Kundenpakete.
PYTHON_LINUX_SHA256="50c774f6674740739f791c05a9177ed03e2fe02abebda9bca3512eb7309b37cc"
PYTHON_WINDOWS_SHA256="7e93813bd362c6413f30788b248590e2f169df2d17dcac81aafbcc7a6eeb542c"
PYTHON_MACOS_X64_SHA256="a46bcdeecd28ba253522b321dcb3806da1b0ff581479fc1d27e9613e3ac44764"
PYTHON_MACOS_ARM64_SHA256="1afd3983237c2a10277345f235be730e9cb49a123e0574ed252dbf3a841a24e4"
# theseus-rs/postgresql-binaries — manylinux-Build, portable bis glibc 2.34
# (Ubuntu 22.04, Debian 12, RHEL 9 und neuer). Releases:
#   https://github.com/theseus-rs/postgresql-binaries/releases
POSTGRESQL_VERSION="18.6.0"
# ⚠️ theseus 18.7.0 (2026-11-12) ist KEIN Drop-in: neue Build-Basis Debian 12 ->
# gebuendelte libstdc++/libcrypt/libexpat verlangen GLIBC_2.36 (postgres startet
# auf Ubuntu 22.04 und Rocky/RHEL 9 nicht: "GLIBC_2.36 not found"), die
# macOS-Pakete bringen ein PL/Python mit Homebrew-rpaths mit (79 Funde in
# tools/macho_deps.py). Bis das geloest ist, bleibt Linux/macOS auf 18.6.0
# (Dependency-Check 1.25.0); Windows (EDB) ist unabhaengig, siehe unten.
# SHA256 der theseus-Archive, hier fest eingetragen (S3-05): die .sha256-Datei
# neben dem Archiv stammt vom selben Server und schuetzt nur gegen kaputte
# Downloads, nicht gegen ein ausgetauschtes Release. Beim PG-Bump mitziehen
# (Wert aus der .sha256 des neuen Releases, einmal gegengeprueft).
PG_LINUX_SHA256="bb3d09f876b2383e25a8c9ce09e32d185a03656a23d074f5195542b1b1b3ca61"
PG_MACOS_X64_SHA256="f8918fbe747e0d79bda58ad8f8afcf23ac384b847ff3af18856f0825ba54b031"
PG_MACOS_ARM64_SHA256="a257bcdb8aa3301a13d6a5bcec48f8c9517045b7cbae71e50788b2615539e95b"
# EDB-Format (für Legacy-Fallback, falls jemals wieder verfügbar)
POSTGRESQL_EDB_SUFFIX="1"
# Windows-PG: der EDB-Installer (.exe) wird per direktem Link geladen UND
# SHA256-verifiziert — KEIN ungeprüfter ~/Downloads-Griff mehr. Real passiert:
# verschiedene Build-Maschinen bundelten still UNTERSCHIEDLICHE PG-Versionen
# (lokal 16.13 vs. Büro-Build-Maschine abweichend, beide ungeprüft) -> 1.10.0-
# Windows war PG 16.13 statt 18. Beim PG-Bump diese SHA mitziehen (zur
# POSTGRESQL_WINDOWS_VERSION passende postgresql-<maj.min>-<suffix>-windows-x64.exe).
PG_WINDOWS_SHA256="90bf244854a6c7f6d204b26934a32bd571b9953963b6137bb46d2fcd3f1a313e"  # postgresql-18.7-1-windows-x64.exe
# Windows-PG-Version (Major.Minor) des EDB-Installers. Seit 1.25.0 getrennt von
# POSTGRESQL_VERSION (theseus, Linux/macOS): EDB 18.7-1 behebt die
# PostgreSQL-Sicherheitsluecken vom 2026-11-12 (u. a. CVE-2026-120154 RLS-Umgehung
# per INSERT ... ON CONFLICT), theseus 18.7.0 ist dagegen nicht portabel (s. o.).
# Gleicher Major Pflicht (Build prueft). Beim Bump PG_WINDOWS_SHA256 mitziehen.
POSTGRESQL_WINDOWS_VERSION="18.7"
NSSM_VERSION="2.24"

# =============================================================================
# CLI-Argumente
# =============================================================================

BUILD_LINUX=true
BUILD_WINDOWS=true
# macOS wird nicht mehr ausgeliefert (seit 1.29.0): nur ueber --macos-only.
# backend/tests/test_requirements_lock.py haelt den Standard auf false.
BUILD_MACOS=false
BUILD_DOCKER=true
SKIP_DOWNLOAD=false
SKIP_FRONTEND=false
# #81: GUI-Installer (Avalonia setup.exe) steuern.
SKIP_SETUP=false     # Payload bauen, aber KEINE setup.exe (dotnet fehlt/kaputt)
SETUP_ONLY=false     # nur die Windows-setup.exe iterieren (kein separates payload-ZIP)

while [[ $# -gt 0 ]]; do
    case "$1" in
        --linux-only)    BUILD_WINDOWS=false; BUILD_MACOS=false; BUILD_DOCKER=false; shift ;;
        --windows-only)  BUILD_LINUX=false; BUILD_MACOS=false; BUILD_DOCKER=false; shift ;;
        --macos-only)    BUILD_MACOS=true; BUILD_LINUX=false; BUILD_WINDOWS=false; BUILD_DOCKER=false; shift ;;
        --docker-only)   BUILD_LINUX=false; BUILD_WINDOWS=false; BUILD_MACOS=false; shift ;;
        # #81: nur die Windows-setup.exe (fuer schnelle Installer-Iteration) —
        # baut den Windows-Payload-Tree + setup.exe, ueberspringt Linux/macOS/Docker
        # UND das separate windows-x64.zip (Payload steckt bereits in der setup.exe).
        --setup-only)    SETUP_ONLY=true; BUILD_LINUX=false; BUILD_MACOS=false; BUILD_DOCKER=false; BUILD_WINDOWS=true; shift ;;
        --skip-setup)    SKIP_SETUP=true; shift ;;
        --skip-download) SKIP_DOWNLOAD=true; shift ;;
        --skip-frontend) SKIP_FRONTEND=true; shift ;;
        --version)       APP_VERSION="$2"; shift 2 ;;
        -h|--help)
            cat <<'USAGE'
Usage: build-release.sh [options] [VERSION]

Options:
  --linux-only       Build nur die Linux-Plattform
  --windows-only     Build nur die Windows-Plattform
  --macos-only       Build nur die macOS-Plattform (nicht ausgeliefert; ohne
                     Wheel-Pruefung fuer macOS, Standardlauf baut sie nicht)
  --docker-only      Build nur das Docker-Bundle (compose + Build-Kontext)
  --setup-only       Nur die Windows-GUI-setup.exe iterieren (Windows-Payload +
                     setup.exe; ohne Linux/macOS/Docker UND ohne windows-x64.zip)
  --skip-setup       Payload bauen, aber KEINE setup.exe (z. B. wenn .NET fehlt
                     oder der Installer-Build kaputt ist; .bat-Fallback bleibt)
  --skip-download    Cache nutzen (PG/Python-Downloads nicht wiederholen)
  --skip-frontend    Frontend-Build überspringen (Dist muss schon existieren)
  --version VERSION  Explizit Versionsnummer setzen
  -h, --help         Diese Hilfe anzeigen

Wird VERSION ohne --version übergeben, wird sie als APP_VERSION genutzt.
Default ist die im Script-Header gesetzte APP_VERSION.

Ergebnis liegt in dist/.
USAGE
            exit 0
            ;;
        --*)
            echo "Unbekannte Option: $1" >&2
            echo "Hilfe: $0 --help" >&2
            exit 1
            ;;
        *)               APP_VERSION="$1"; shift ;;
    esac
done

# =============================================================================
# Pfade
# =============================================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
BUILD_DIR="${REPO_DIR}/build/release-${APP_VERSION}"
DIST_DIR="${REPO_DIR}/dist"
# Cache-Dateinamen tragen die Version (PG, Python+PBS-Tag): ein alter Blob darf
# nach einem Versionssprung nicht per --skip-download still mitgepackt werden
# (Release-Review 1.19.2: 18.4-Tarballs + OpenSSL-3.5.8-Python lagen noch im Cache).
CACHE_DIR="${REPO_DIR}/build/cache"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

info()  { echo -e "${GREEN}[BUILD]${NC} $*"; }
step()  { echo -e "${CYAN}[STEP]${NC}  $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
error() { echo -e "${RED}[ERROR]${NC} $*" >&2; }

# Plattform-Liste fuer Zusammenfassung
PLATFORMS=""
$BUILD_LINUX   && PLATFORMS="${PLATFORMS} Linux"
$BUILD_WINDOWS && PLATFORMS="${PLATFORMS} Windows"
$BUILD_MACOS   && PLATFORMS="${PLATFORMS} macOS"

echo ""
echo "=============================================="
echo "  PraxisZeit Release Builder"
echo "  App: v${APP_VERSION}"
echo "  Python: ${PYTHON_VERSION}"
echo "  PostgreSQL: ${POSTGRESQL_VERSION} (Windows/EDB: ${POSTGRESQL_WINDOWS_VERSION})"
echo "  Plattformen:${PLATFORMS}"
echo "=============================================="
echo ""

# =============================================================================
# Version-Konsistenz-Check (F-055-Followup, 1.3.6)
# =============================================================================
# Backend-APP_VERSION (updater.py) ist Single Source of Truth. frontend/
# package.json hat eine eigene "version"-Eigenschaft die ins Bundle als
# __APP_VERSION__ eingebettet wird (Layout.tsx Footer). Wenn die beiden
# drueberlaufen, zeigt der Footer eine andere Version als /api/health —
# exakt was in 1.3.0..1.3.5 passiert ist. Build haerten: vor dem Frontend-
# Build abbrechen wenn frontend/package.json != APP_VERSION.

SCRIPT_DIR_PRE="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR_PRE="$(cd "${SCRIPT_DIR_PRE}/.." && pwd)"
_fe_ver=$(sed -n 's/^  "version": *"\([^"]*\)".*/\1/p' "${REPO_DIR_PRE}/frontend/package.json" | head -1)
if [ -z "$_fe_ver" ]; then
    echo -e "${RED}[ERROR]${NC} Konnte frontend/package.json version nicht lesen" >&2
    exit 1
fi
if [ "$_fe_ver" != "$APP_VERSION" ]; then
    echo -e "${RED}[ERROR]${NC} Version-Drift erkannt:" >&2
    echo -e "${RED}[ERROR]${NC}   APP_VERSION (build-release.sh) = ${APP_VERSION}" >&2
    echo -e "${RED}[ERROR]${NC}   frontend/package.json version  = ${_fe_ver}" >&2
    echo -e "${RED}[ERROR]${NC} Fix: frontend/package.json + package-lock.json auf ${APP_VERSION} bumpen" >&2
    echo -e "${RED}[ERROR]${NC}      (cd frontend && npm version ${APP_VERSION} --no-git-tag-version)" >&2
    exit 1
fi

# updater.py ist die dokumentierte SoT (CLAUDE.md) — ebenfalls gegen APP_VERSION
# pruefen, sonst koennte die App eine andere Version melden als der Paketname (Review 2026-06-23).
_be_ver=$(sed -n 's/^APP_VERSION = "\([^"]*\)".*/\1/p' "${REPO_DIR_PRE}/backend/app/core/updater.py" | head -1)
if [ "$_be_ver" != "$APP_VERSION" ]; then
    echo -e "${RED}[ERROR]${NC} Version-Drift erkannt:" >&2
    echo -e "${RED}[ERROR]${NC}   APP_VERSION (build-release.sh)        = ${APP_VERSION}" >&2
    echo -e "${RED}[ERROR]${NC}   backend/app/core/updater.py APP_VERSION = ${_be_ver}" >&2
    echo -e "${RED}[ERROR]${NC} Fix: APP_VERSION in updater.py auf ${APP_VERSION} setzen (SoT)." >&2
    exit 1
fi

# package-lock.json mitprüfen (4. Stelle, CLAUDE.md): npm ci scheitert sonst erst
# spät beim Frontend-Build auf einer 2. Maschine — hier früh + mit klarer Meldung.
_lock_ver=$(sed -n 's/^  "version": *"\([^"]*\)".*/\1/p' "${REPO_DIR_PRE}/frontend/package-lock.json" | head -1)
if [ -n "$_lock_ver" ] && [ "$_lock_ver" != "$APP_VERSION" ]; then
    echo -e "${RED}[ERROR]${NC} Version-Drift: frontend/package-lock.json = ${_lock_ver} (erwartet ${APP_VERSION})" >&2
    echo -e "${RED}[ERROR]${NC} Fix: cd frontend && npm install --package-lock-only" >&2
    exit 1
fi

# POSTGRESQL_VERSION muss 3-komponentig sein (z.B. 18.4.0): die
# (Legacy-)EDB-Linux-URL leitet sich via ${POSTGRESQL_VERSION%.*} ab -> bei "18.4"
# käme die falsche URL. Windows nutzt POSTGRESQL_WINDOWS_VERSION (s. u.).
if ! [[ "$POSTGRESQL_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo -e "${RED}[ERROR]${NC} POSTGRESQL_VERSION='${POSTGRESQL_VERSION}' muss drei Komponenten haben (z.B. 18.4.0)" >&2
    exit 1
fi
# POSTGRESQL_WINDOWS_VERSION = Major.Minor (EDB-Dateiname) und gleicher Major
# wie POSTGRESQL_VERSION — sonst bekaemen Windows-Kunden still eine andere
# Major-Version als Linux/macOS (Sicherungen waeren nicht mehr austauschbar).
if ! [[ "$POSTGRESQL_WINDOWS_VERSION" =~ ^[0-9]+\.[0-9]+$ ]] \
   || [ "${POSTGRESQL_WINDOWS_VERSION%%.*}" != "${POSTGRESQL_VERSION%%.*}" ]; then
    echo -e "${RED}[ERROR]${NC} POSTGRESQL_WINDOWS_VERSION='${POSTGRESQL_WINDOWS_VERSION}' muss Major.Minor mit Major ${POSTGRESQL_VERSION%%.*} sein (z.B. 18.7)" >&2
    exit 1
fi

# BETA_MODE-Hinweis: solange Default True, ist die Lizenzpruefung in JEDEM
# gebauten Paket deaktiviert (keine Lizenz noetig). Das ist in der Beta gewollt,
# aber vor dem ersten KOSTENPFLICHTIGEN Release MUSS BETA_MODE auf False —
# sonst laeuft jede Installation dauerhaft ohne Lizenzdurchsetzung. Laut warnen,
# damit es beim GA-Build nicht uebersehen wird (nicht abbrechen — Beta-Builds
# sind legitim).
if grep -qE '^\s*BETA_MODE:\s*bool\s*=\s*True' "${REPO_DIR_PRE}/backend/app/config.py" 2>/dev/null; then
    echo -e "${YELLOW}[WARN]${NC} BETA_MODE=True -> Lizenzpruefung in diesem Build DEAKTIVIERT (keine Lizenz noetig)." >&2
    echo -e "${YELLOW}[WARN]${NC} Fuer ein kostenpflichtiges Release vorher backend/app/config.py BETA_MODE=False setzen." >&2
fi

# =============================================================================
# Download-URLs
# =============================================================================

# python-build-standalone (indygreg/astral-sh)
# Releases: https://github.com/indygreg/python-build-standalone/releases
_PBS="https://github.com/indygreg/python-build-standalone/releases/download/${PYTHON_STANDALONE_TAG}"
_CPY="cpython-${PYTHON_VERSION}+${PYTHON_STANDALONE_TAG}"

PYTHON_LINUX_URL="${_PBS}/${_CPY}-x86_64-unknown-linux-gnu-install_only.tar.gz"
PYTHON_WINDOWS_URL="${_PBS}/${_CPY}-x86_64-pc-windows-msvc-install_only.tar.gz"
PYTHON_MACOS_X64_URL="${_PBS}/${_CPY}-x86_64-apple-darwin-install_only.tar.gz"
PYTHON_MACOS_ARM64_URL="${_PBS}/${_CPY}-aarch64-apple-darwin-install_only.tar.gz"

# PostgreSQL Binaries — theseus-rs/postgresql-binaries (manylinux-Builds)
# Primärquelle. Forward-kompatibel bis glibc 2.34 (Ubuntu 22.04+, Debian 12+, RHEL 9+).
# Tarball-Layout: postgresql-<ver>-<triple>/{bin,lib,share,include}/
# SHA256 wird vom Repo mit .sha256-Suffix bereitgestellt.
_THESEUS="https://github.com/theseus-rs/postgresql-binaries/releases/download/${POSTGRESQL_VERSION}"

PG_LINUX_URL="${_THESEUS}/postgresql-${POSTGRESQL_VERSION}-x86_64-unknown-linux-gnu.tar.gz"
PG_LINUX_SHA_URL="${_THESEUS}/postgresql-${POSTGRESQL_VERSION}-x86_64-unknown-linux-gnu.tar.gz.sha256"
PG_LINUX_ARM64_URL="${_THESEUS}/postgresql-${POSTGRESQL_VERSION}-aarch64-unknown-linux-gnu.tar.gz"
PG_LINUX_ARM64_SHA_URL="${_THESEUS}/postgresql-${POSTGRESQL_VERSION}-aarch64-unknown-linux-gnu.tar.gz.sha256"
PG_MACOS_X64_URL="${_THESEUS}/postgresql-${POSTGRESQL_VERSION}-x86_64-apple-darwin.tar.gz"
PG_MACOS_X64_SHA_URL="${_THESEUS}/postgresql-${POSTGRESQL_VERSION}-x86_64-apple-darwin.tar.gz.sha256"
PG_MACOS_ARM64_URL="${_THESEUS}/postgresql-${POSTGRESQL_VERSION}-aarch64-apple-darwin.tar.gz"
PG_MACOS_ARM64_SHA_URL="${_THESEUS}/postgresql-${POSTGRESQL_VERSION}-aarch64-apple-darwin.tar.gz.sha256"
# EDB-Legacy URL (nur noch als Last-Resort-Fallback dokumentiert; aktuell HTTP 403)
_EDB="https://get.enterprisedb.com/postgresql"
_PGV_EDB="postgresql-${POSTGRESQL_VERSION%.*}-${POSTGRESQL_EDB_SUFFIX}"
PG_LINUX_EDB_URL="${_EDB}/${_PGV_EDB}-linux-x64-binaries.tar.gz"
# Windows: EDB Installer (.exe) — wird vom Build per direktem Link geladen +
# SHA256-verifiziert (PG_WINDOWS_SHA256 oben). Fallback bei EDB-403: manuell laden.
PG_WINDOWS_INSTALLER="postgresql-windows-x64.exe"
PG_WINDOWS_URL="${_EDB}/postgresql-${POSTGRESQL_WINDOWS_VERSION}-${POSTGRESQL_EDB_SUFFIX}-windows-x64.exe"
# macOS: EDB Installer (.dmg) — muss manuell heruntergeladen werden
# Download: https://www.enterprisedb.com/downloads/postgres-postgresql-downloads
# Datei in build/cache/postgresql-macos.dmg ablegen
PG_MACOS_INSTALLER="postgresql-macos.dmg"

# nssm (Windows Service Manager) — web archive fallback, nssm.cc is unreliable
NSSM_URL="https://web.archive.org/web/2024/https://nssm.cc/release/nssm-${NSSM_VERSION}.zip"
# SHA256 der offiziellen nssm-2.24.zip. web.archive.org ist KEINE content-
# addressierte Quelle (gleiche URL kann ueber die Zeit anderen Inhalt liefern)
# und nssm.exe landet 1:1 als Windows-Dienstmanager beim Kunden — daher den
# Hash pinnen und nach dem Download (auch bei Cache-Hit) verifizieren.
NSSM_SHA256="727d1e42275c605e0f04aba98095c38a8e1e46def453cdffce42869428aa6743"

# KEIN get-pip.py mehr (S3-05): python-build-standalone bringt pip bereits mit
# (bin/python/.../site-packages/pip), und beim Kunden wird nichts mehr per pip
# installiert. get-pip.py war ungepinnt und lud beim Windows-Update die jeweils
# neueste pip-Version als Administrator von PyPI.

# Microsoft Visual C++ Redistributable (x64). Die EDB-PG-18-Binaries sind
# MSVC-gebaut und linken vcruntime140*.dll. Wird ins Windows-Paket gebuendelt,
# damit der Update-Pfad (update-wizard.ps1 -> Step-VcRedist) die Runtime
# idempotent sicherstellen kann — der EDB-Installer (--install_runtimes 1) deckt
# nur die Erstinstallation ab, nicht das In-Place-Update (1.5.4, Pitfall #11).
# Versionierte Download-URL (das aka.ms-Kuerzel leitet hierhin weiter und
# zeigt nach jedem MSVC-Update auf eine andere Datei) + gepinnte SHA256 (S3-05):
# vc_redist laeuft beim Kunden als Administrator (update-wizard Step-VcRedist).
# Neue Version: `curl -sIL https://aka.ms/vs/17/release/vc_redist.x64.exe`
# nennt die URL, ihr vorletztes Segment ist die SHA256 (Grossbuchstaben).
VC_REDIST_URL="https://download.visualstudio.microsoft.com/download/pr/990c720a-46ce-4dc7-87b9-c2eb615d34b9/CC0FF0EB1DC3F5188AE6300FAEF32BF5BEEBA4BDD6E8E445A9184072096B713B/VC_redist.x64.exe"
VC_REDIST_SHA256="cc0ff0eb1dc3f5188ae6300faef32bf5beeba4bdd6e8e445a9184072096b713b"

# rockylinux:9 liefert libxml2.so.2 fuer das Linux-Paket (#177) - per Digest
# gepinnt (S3-05), damit ein neu getaggtes Image nicht still eine andere
# Bibliothek ins Kundenpaket bringt. Anheben:
#   docker buildx imagetools inspect rockylinux:9 | sed -n 's/^Digest: *//p'
ROCKYLINUX_IMAGE="rockylinux:9@sha256:d7be1c094cc5845ee815d4632fe377514ee6ebcf8efaed6892889657e5ddaaa6"

# =============================================================================
# Hilfsfunktionen
# =============================================================================

download() {
    local url="$1"
    local target="$2"
    local name="$(basename "$target")"

    if [ -f "$target" ] && [ "$SKIP_DOWNLOAD" = true ]; then
        info "Cache: ${name} (bereits vorhanden)"
        return 0
    fi

    info "Download: ${name}..."
    mkdir -p "$(dirname "$target")"
    if ! curl -fSL --progress-bar -o "$target" "$url"; then
        error "Download fehlgeschlagen: $url"
        rm -f "$target"
        return 1
    fi
    info "OK: ${name} ($(du -h "$target" | cut -f1))"
}

# Download mit FEST EINGETRAGENER SHA256 (S3-05). Prueft auch einen Cache-
# Treffer; bei Abweichung wird die Datei geloescht und der Build bricht ab.
download_pinned() {
    local url="$1"
    local target="$2"
    local expected="$3"
    local name="$(basename "$target")"

    if [ -z "$expected" ]; then
        error "Keine SHA256 fuer ${name} eingetragen — Abbruch."
        return 1
    fi
    download "$url" "$target" || return 1
    local actual
    actual=$(sha256sum "$target" | awk '{print $1}')
    if [ "$actual" != "$expected" ]; then
        error "SHA256 stimmt nicht fuer ${name}:"
        error "  erwartet: ${expected}"
        error "  erhalten: ${actual}"
        rm -f "$target"
        return 1
    fi
    info "SHA256 verifiziert (Pin): ${name}"
}

# Glibc-Symbol-Check: verifiziert dass kein Binary Symbole verlangt, die
# über GLIBC_MAX_VERSION hinausgehen. Vorhanden in objdump-Output als
# Versioned Symbols (z.B. GLIBC_2.43).
GLIBC_MAX_VERSION="2.34"
check_glibc_compat() {
    local binary="$1"
    if ! command -v objdump &>/dev/null; then
        warn "objdump nicht gefunden — glibc-Compat-Check uebersprungen"
        return 0
    fi
    local max_needed
    max_needed=$(objdump -T "$binary" 2>/dev/null \
        | grep -oE 'GLIBC_[0-9]+\.[0-9]+' \
        | sort -V -u \
        | tail -1)
    if [ -z "$max_needed" ]; then
        return 0
    fi
    local needed_ver="${max_needed#GLIBC_}"
    # Vergleich per sort -V
    local higher
    higher=$(printf '%s\n%s\n' "$needed_ver" "$GLIBC_MAX_VERSION" | sort -V | tail -1)
    if [ "$higher" != "$GLIBC_MAX_VERSION" ]; then
        error "Glibc-Forward-Compat verletzt:"
        error "  Binary: $binary"
        error "  Verlangt: GLIBC_${needed_ver}"
        error "  Erlaubt:  GLIBC_${GLIBC_MAX_VERSION}"
        error "  Auswirkung: Binary laeuft nicht auf Ubuntu 22.04 / RHEL 9 / Debian 12."
        error "  Aktion: PostgreSQL aus einer manylinux-portablen Quelle beziehen"
        error "          (theseus-rs/postgresql-binaries) statt System-Build."
        return 1
    fi
    return 0
}

# macOS-Binary-Sanity-Check: stellt sicher dass das entpackte postgres-Binary
# tatsaechlich ein Mach-O ist (nicht z.B. ein Shell-Skript oder leeres File aus
# einem kaputten Tarball — Hintergrund: 1.5.0-Bug, wo nur das EDB-DMG mit kam
# und Binary-Files unter bin/ fehlten). otool-Check ist optional: er laeuft nur
# wenn wir auf macOS bauen; auf Linux-Build-Hosts wird er als Skip behandelt.
check_macos_binary_sanity() {
    local binary="$1"
    if [ ! -e "$binary" ]; then
        error "macOS-Binary fehlt: $binary"
        return 1
    fi
    if ! command -v file &>/dev/null; then
        warn "file(1) nicht gefunden — macOS-Binary-Sanity-Check uebersprungen"
        return 0
    fi
    local ftype
    ftype=$(file -b "$binary")
    case "$ftype" in
        *Mach-O*executable*|*Mach-O*universal*)
            info "Binary OK ($(basename "$binary")): ${ftype%%,*}"
            ;;
        *)
            error "macOS-Binary ist kein Mach-O:"
            error "  Pfad:  $binary"
            error "  Typ:   $ftype"
            error "  Auswirkung: Tarball ist kaputt oder unvollstaendig entpackt."
            return 1
            ;;
    esac
    # otool nur auf macOS-Build-Hosts verfuegbar — auf Linux nicht-fatal skippen
    if command -v otool &>/dev/null; then
        local missing
        missing=$(otool -L "$binary" 2>/dev/null | awk '/not found/ {print}')
        if [ -n "$missing" ]; then
            error "otool zeigt fehlende Dylibs fuer $binary:"
            error "$missing"
            return 1
        fi
    fi
    return 0
}

# Gemeinsame Funktion: Plattform-Verzeichnis mit App-Dateien + leeren Runtime-Dirs vorbereiten
prepare_platform_dir() {
    local dir="$1"
    mkdir -p "$dir"
    cp -r "${BUILD_DIR}/common/"* "$dir/"
    mkdir -p "$dir/data/db" "$dir/data/backups" "$dir/config/ssl" "$dir/logs"
}

# =============================================================================
# Phase 1: Cleanup + Frontend
# =============================================================================

step "1 — Cleanup + Frontend bauen"

rm -rf "${BUILD_DIR}"
mkdir -p "${BUILD_DIR}" "${DIST_DIR}" "${CACHE_DIR}"

# F-055 (1.3.4): Frontend IMMER neu bauen. Die alte "skip if dist/ exists"-
# Logik hat in der Session 2026-04-11 alle 1.3.x-ZIPs mit einem pre-1.3.0-
# Frontend ausgeliefert (ohne CSRF-Interceptor), weil eine alte dist/ im
# Repo lag. Ergebnis: Backend 1.3.x + Frontend pre-1.3.0 -> jede mutating
# Operation vom Browser haengt am CSRF-Check. Kosten: 5-10 Sek fuer einen
# vite build. Wer's wirklich ueberspringen will: --skip-frontend.
if [ "${SKIP_FRONTEND:-false}" = true ]; then
    info "Frontend-Build uebersprungen (SKIP_FRONTEND=true)"
    if [ ! -d "${REPO_DIR}/frontend/dist" ]; then
        error "SKIP_FRONTEND gesetzt, aber keine frontend/dist/ vorhanden"
        exit 1
    fi
else
    info "Baue Frontend (vite build)..."
    (cd "${REPO_DIR}/frontend" && npm ci --silent && npm run build)
fi
# 1.25.0: leerer Service-Worker-Precache darf nie ausgeliefert werden.
bash "${REPO_DIR}/scripts/check-sw-precache.sh" "${REPO_DIR}/frontend/dist" || { error "Service Worker ohne Precache"; exit 1; }

# =============================================================================
# Phase 2: Gemeinsame App-Dateien vorbereiten
# =============================================================================

step "2 — App-Dateien vorbereiten"

mkdir -p "${BUILD_DIR}/common/app/backend"
# Portable tar-based copy (replaces rsync for Git Bash/Windows compatibility)
if command -v rsync &>/dev/null; then
    rsync -a --exclude='__pycache__' --exclude='*.pyc' --exclude='tests/' \
        "${REPO_DIR}/backend/app" "${BUILD_DIR}/common/app/backend/"
    rsync -a --exclude='__pycache__' --exclude='*.pyc' \
        "${REPO_DIR}/backend/alembic" "${BUILD_DIR}/common/app/backend/"
else
    (cd "${REPO_DIR}/backend" && \
        tar cf - --exclude='__pycache__' --exclude='*.pyc' --exclude='app/tests' app) | \
        tar xf - -C "${BUILD_DIR}/common/app/backend/"
    (cd "${REPO_DIR}/backend" && \
        tar cf - --exclude='__pycache__' --exclude='*.pyc' alembic) | \
        tar xf - -C "${BUILD_DIR}/common/app/backend/"
fi
cp "${REPO_DIR}/backend/alembic.ini" "${BUILD_DIR}/common/app/backend/"
cp "${REPO_DIR}/backend/init-db-user.sql" "${BUILD_DIR}/common/app/backend/"
cp "${REPO_DIR}/backend/requirements.txt" "${BUILD_DIR}/common/app/backend/"
# S3-05: installiert wird ausschliesslich aus der Lock-Datei mit Pruefsummen
# (pip --require-hashes). Erzeugt mit tools/lock-requirements.sh.
cp "${REPO_DIR}/backend/requirements.lock" "${BUILD_DIR}/common/app/backend/"
cp "${REPO_DIR}/backend/requirements-build.lock" "${BUILD_DIR}/common/app/backend/"

mkdir -p "${BUILD_DIR}/common/app/frontend"
cp -r "${REPO_DIR}/frontend/dist/"* "${BUILD_DIR}/common/app/frontend/"

cp "${REPO_DIR}/praxiszeit-server.py" "${BUILD_DIR}/common/"
mkdir -p "${BUILD_DIR}/common/config"
cp "${REPO_DIR}/installer/praxiszeit.conf.example" "${BUILD_DIR}/common/config/"

info "App-Dateien: $(du -sh "${BUILD_DIR}/common" | cut -f1)"

# =============================================================================
# Phase 3: Binaries herunterladen
# =============================================================================

step "3 — Binaries herunterladen"

if [ "$BUILD_LINUX" = true ]; then
    download_pinned "$PYTHON_LINUX_URL" "${CACHE_DIR}/python-${PYTHON_VERSION}+${PYTHON_STANDALONE_TAG}-linux-x64.tar.gz" \
        "$PYTHON_LINUX_SHA256" || exit 1
    if ! download_pinned "$PG_LINUX_URL" "${CACHE_DIR}/postgresql-${POSTGRESQL_VERSION}-linux-x64.tar.gz" \
                         "$PG_LINUX_SHA256"; then
        error "PostgreSQL-Tarball konnte nicht heruntergeladen werden."
        error "Primärquelle (theseus-rs): $PG_LINUX_URL"
        error ""
        error "Optionen:"
        error "  1) Internet-Verbindung pruefen"
        error "  2) Cache wiederverwenden: --skip-download"
        error "     (wenn vorheriger Build erfolgreich war)"
        error "  3) Andere PG-Version setzen via POSTGRESQL_VERSION im Script"
        error ""
        error "Kein System-PG-Fallback mehr — die produzieren ABI-incompatible"
        error "Binaries (Issue #125). Build bricht ab."
        exit 1
    fi
fi

if [ "$BUILD_WINDOWS" = true ]; then
    download_pinned "$PYTHON_WINDOWS_URL" "${CACHE_DIR}/python-${PYTHON_VERSION}+${PYTHON_STANDALONE_TAG}-windows-x64.tar.gz" \
        "$PYTHON_WINDOWS_SHA256" || exit 1
    # nssm.zip gegen den gepinnten Hash pruefen — auch bei --skip-download/Cache-
    # Hit, da das eingebettete nssm.exe direkt aus dieser Datei stammt
    # (web.archive.org ist keine inhaltsadressierte Quelle).
    download_pinned "$NSSM_URL" "${CACHE_DIR}/nssm.zip" "$NSSM_SHA256" || exit 1
    download_pinned "$VC_REDIST_URL" "${CACHE_DIR}/vc_redist.x64.exe" "$VC_REDIST_SHA256" || exit 1

    # PostgreSQL Windows: EDB-Installer per direktem Link laden + SHA256-pinnen.
    # KEIN ungeprüfter ~/Downloads-Griff mehr — der bundelte je nach Maschine
    # still eine andere PG-Version (real: lokal 16.13 vs. Büro-Build abweichend).
    # Jetzt zentral gepinnt -> alle Build-Maschinen bundeln identisch PG
    # ${POSTGRESQL_WINDOWS_VERSION}, sonst harter Abbruch.
    _winpg="${CACHE_DIR}/${PG_WINDOWS_INSTALLER}"
    if [ -f "$_winpg" ] && [ "$(sha256sum "$_winpg" | cut -d' ' -f1)" = "$PG_WINDOWS_SHA256" ]; then
        info "PostgreSQL Windows-Installer im Cache (SHA256 ok, PG ${POSTGRESQL_WINDOWS_VERSION})."
    else
        [ -f "$_winpg" ] && warn "Gecachter Windows-PG-Installer hat FALSCHE SHA256 (alte/fremde Version) — wird neu geladen."
        info "Lade EDB-PostgreSQL-Windows-Installer: ${PG_WINDOWS_URL}"
        if ! curl -fSL --retry 3 -o "$_winpg" "$PG_WINDOWS_URL"; then
            rm -f "$_winpg"
            error "PostgreSQL Windows-Installer-Download fehlgeschlagen (EDB evtl. 403/Netz)."
            error "  Manuell laden:    ${PG_WINDOWS_URL}"
            error "  Erwartete SHA256: ${PG_WINDOWS_SHA256}"
            error "  Datei nach ${_winpg} legen und Build wiederholen."
            exit 1
        fi
        _got="$(sha256sum "$_winpg" | cut -d' ' -f1)"
        if [ "$_got" != "$PG_WINDOWS_SHA256" ]; then
            rm -f "$_winpg"
            error "PostgreSQL Windows-Installer SHA256-MISMATCH (falsche Version geladen?)!"
            error "  erwartet: ${PG_WINDOWS_SHA256}"
            error "  erhalten: ${_got}"
            exit 1
        fi
        info "PostgreSQL Windows-Installer geladen + SHA256 verifiziert (PG ${POSTGRESQL_WINDOWS_VERSION})."
    fi
fi

if [ "$BUILD_MACOS" = true ]; then
    download_pinned "$PYTHON_MACOS_X64_URL" "${CACHE_DIR}/python-${PYTHON_VERSION}+${PYTHON_STANDALONE_TAG}-macos-x64.tar.gz" \
        "$PYTHON_MACOS_X64_SHA256" || exit 1
    download_pinned "$PYTHON_MACOS_ARM64_URL" "${CACHE_DIR}/python-${PYTHON_VERSION}+${PYTHON_STANDALONE_TAG}-macos-arm64.tar.gz" \
        "$PYTHON_MACOS_ARM64_SHA256" || exit 1

    # PG Tarballs (theseus-rs) — analog zum Linux-Pfad mit SHA256-Verify.
    # Frueher: einfaches download(), Hash wurde nicht geprueft → ein gescheiterter
    # Download oder ein MITM haetten kommentarlos ein kaputtes Archiv in den
    # Build geschoben (1.5.0-Bug-Kontext). Jetzt: SHA256 enforced.
    if ! download_pinned "$PG_MACOS_X64_URL" "${CACHE_DIR}/postgresql-${POSTGRESQL_VERSION}-macos-x64.tar.gz" \
                         "$PG_MACOS_X64_SHA256"; then
        error "PostgreSQL-Tarball (macOS x64) konnte nicht heruntergeladen werden."
        error "Quelle (theseus-rs): $PG_MACOS_X64_URL"
        exit 1
    fi
    if ! download_pinned "$PG_MACOS_ARM64_URL" "${CACHE_DIR}/postgresql-${POSTGRESQL_VERSION}-macos-arm64.tar.gz" \
                         "$PG_MACOS_ARM64_SHA256"; then
        error "PostgreSQL-Tarball (macOS arm64) konnte nicht heruntergeladen werden."
        error "Quelle (theseus-rs): $PG_MACOS_ARM64_URL"
        exit 1
    fi

    # Legacy EDB-DMG: nur noch Cache-Lookup, KEIN Fallback in den Build —
    # die DMG wird in Phase 6 nicht mehr ins Paket kopiert (1.5.0-Bug).
    # Wenn jemand sie trotzdem im Cache hat, ignorieren wir das stillschweigend.
    if [ ! -f "${CACHE_DIR}/${PG_MACOS_INSTALLER}" ]; then
        info "(EDB macOS-DMG nicht benoetigt — Build nutzt theseus-rs Tarballs)"
    fi
fi

# =============================================================================
# Phase 4: Linux-Paket
# =============================================================================

if [ "$BUILD_LINUX" = true ]; then
    step "4 — Linux-Paket (x64)"

    LINUX_DIR="${BUILD_DIR}/linux"
    prepare_platform_dir "${LINUX_DIR}"

    cp "${REPO_DIR}/installer/linux/install.sh" "${LINUX_DIR}/"
    sed -i "s/@@VERSION@@/${APP_VERSION}/g" "${LINUX_DIR}/install.sh" 2>/dev/null || \
    sed -i'' "s/@@VERSION@@/${APP_VERSION}/g" "${LINUX_DIR}/install.sh"
    chmod +x "${LINUX_DIR}/install.sh"

    info "Entpacke Python ${PYTHON_VERSION} (Linux x64)..."
    mkdir -p "${LINUX_DIR}/bin/python"
    tar xzf "${CACHE_DIR}/python-${PYTHON_VERSION}+${PYTHON_STANDALONE_TAG}-linux-x64.tar.gz" \
        -C "${LINUX_DIR}/bin/python" --strip-components=1

    info "Installiere pip-Dependencies (requirements.lock, --require-hashes)..."
    # S3-05: nur exakt gepinnte Versionen mit gepruefter Pruefsumme; pipefail
    # sorgt dafuer, dass ein Hash-Fehler den Build abbricht (frueher schluckte
    # `| tail -3` jeden pip-Fehler).
    # Schritt 1: setuptools (gehasht) - baut gleich odfpy, das als einzige
    # Abhaengigkeit kein Wheel hat. --no-build-isolation in Schritt 2, weil pip
    # die Build-Umgebung sonst ungeprueft von PyPI fuellt.
    "${LINUX_DIR}/bin/python/bin/python3" -m pip install -q --no-input \
        --require-hashes --only-binary :all: \
        --target="${LINUX_DIR}/bin/python/lib/python${PYTHON_VERSION%.*}/site-packages" \
        -r "${LINUX_DIR}/app/backend/requirements-build.lock" 2>&1 | tail -3
    "${LINUX_DIR}/bin/python/bin/python3" -m pip install -q --no-input \
        --require-hashes --only-binary :all: --no-binary odfpy --no-build-isolation \
        --target="${LINUX_DIR}/bin/python/lib/python${PYTHON_VERSION%.*}/site-packages" \
        -r "${LINUX_DIR}/app/backend/requirements.lock" 2>&1 | tail -3
    if ! "${LINUX_DIR}/bin/python/bin/python3" -s -c \
        "import alembic, uvicorn, fastapi, sqlalchemy, psycopg2, cryptography" 2>/dev/null; then
        error "Linux-Bundle: pip-Dependencies fehlen nach der Installation (Import-Check fehlgeschlagen)"
        exit 1
    fi

    info "PostgreSQL (Linux x64) — theseus-rs ${POSTGRESQL_VERSION}..."
    mkdir -p "${LINUX_DIR}/bin/postgresql"
    # theseus-Tarball-Layout: top-level postgresql-<ver>-<triple>/{bin,lib,share,include}
    tar xzf "${CACHE_DIR}/postgresql-${POSTGRESQL_VERSION}-linux-x64.tar.gz" \
        -C "${LINUX_DIR}/bin/postgresql" --strip-components=1
    # Sanity: erwartete Pfade existieren. pg_dump/pg_ctl/pg_isready ergaenzt
    # (Review 2026-06-23): pg_dump braucht das #213-Backup, pg_ctl der Start/Stop,
    # pg_isready die pg_is_running-Probe — ein truncated Tarball ohne sie wuerde
    # sonst durchrutschen und nativ erst zur Laufzeit scheitern.
    for f in bin/postgres bin/initdb bin/psql bin/pg_dump bin/pg_ctl bin/pg_isready lib/libpq.so.5 share/postgres.bki; do
        if [ ! -e "${LINUX_DIR}/bin/postgresql/${f}" ]; then
            error "Theseus-Tarball unvollstaendig: ${f} fehlt"
            exit 1
        fi
    done
    # Glibc-Compat-Check auf das postgres-Binary
    if ! check_glibc_compat "${LINUX_DIR}/bin/postgresql/bin/postgres"; then
        exit 1
    fi
    info "PostgreSQL ${POSTGRESQL_VERSION} entpackt (glibc-2.34-portabel)"

    # #177: theseus-PG linkt libxml2.so.2; Rolling-Distros (Arch/CachyOS) liefern
    # nur noch libxml2.so.16 -> PG laedt nicht (Crash-Loop). libxml2.so.2 aus
    # rockylinux:9 buendeln (glibc-2.34, gebaut OHNE ICU -> nur base libs
    # libz/liblzma/libm/libc), abgelegt in bin/postgresql/lib/, das pg_env() per
    # LD_LIBRARY_PATH-Prepend findet -> Native-Install wird distro-unabhaengig.
    if command -v docker &>/dev/null; then
        info "Buendle libxml2.so.2 (Rolling-Distro-Support, #177)..."
        if docker run --rm "${ROCKYLINUX_IMAGE}" sh -c \
                'dnf install -y -q libxml2 >/dev/null 2>&1 && cat "$(readlink -f /usr/lib64/libxml2.so.2)"' \
                > "${LINUX_DIR}/bin/postgresql/lib/libxml2.so.2" 2>/dev/null \
           && [ -s "${LINUX_DIR}/bin/postgresql/lib/libxml2.so.2" ]; then
            # Sanity: glibc <= Baseline (sonst wuerde es die unterstuetzten Distros
            # brechen) — derselbe Check wie fuer das postgres-Binary.
            if ! check_glibc_compat "${LINUX_DIR}/bin/postgresql/lib/libxml2.so.2"; then
                error "Gebuendeltes libxml2.so.2 ueberschreitet die glibc-Baseline — Abbruch."
                exit 1
            fi
            # Defensive: keine ICU-Abhaengigkeit (sonst kaskadiert das Soname-Problem)
            if command -v objdump &>/dev/null && objdump -p "${LINUX_DIR}/bin/postgresql/lib/libxml2.so.2" 2>/dev/null | grep -qi 'libicu'; then
                error "Gebuendeltes libxml2.so.2 haengt an ICU — falsche Quelle, Abbruch."
                exit 1
            fi
            info "libxml2.so.2 gebuendelt ($(du -h "${LINUX_DIR}/bin/postgresql/lib/libxml2.so.2" | cut -f1), glibc-2.34, ohne ICU)"
        else
            rm -f "${LINUX_DIR}/bin/postgresql/lib/libxml2.so.2"
            warn "libxml2.so.2 konnte nicht gebuendelt werden — Rolling-Distros bleiben unsupported (install.sh-Fail-Fast greift)."
        fi
    else
        warn "docker fehlt -> libxml2.so.2 NICHT gebuendelt (#177); Rolling-Distros bleiben unsupported."
    fi

    info "Erstelle Tarball..."
    tar -czf "${DIST_DIR}/praxiszeit-${APP_VERSION}-linux-x64.tar.gz" \
        -C "${LINUX_DIR}" .
    info "Linux-Paket: $(du -h "${DIST_DIR}/praxiszeit-${APP_VERSION}-linux-x64.tar.gz" | cut -f1)"
else
    step "4 — Linux: uebersprungen"
fi

# =============================================================================
# Phase 5: Windows-Paket
# =============================================================================

if [ "$BUILD_WINDOWS" = true ]; then
    step "5 — Windows-Paket (x64)"

    WIN_DIR="${BUILD_DIR}/windows"
    prepare_platform_dir "${WIN_DIR}"

    cp "${REPO_DIR}/installer/windows/install-service.bat" "${WIN_DIR}/"
    cp "${REPO_DIR}/installer/windows/uninstall-service.bat" "${WIN_DIR}/"
    cp "${REPO_DIR}/installer/windows/uninstall.bat" "${WIN_DIR}/"
    cp "${REPO_DIR}/installer/windows/backup.bat" "${WIN_DIR}/"
    cp "${REPO_DIR}/installer/windows/update-wizard.bat" "${WIN_DIR}/"
    cp "${REPO_DIR}/installer/windows/update-wizard.ps1" "${WIN_DIR}/"
    # S3-01: sichert den Installationsordner VOR dem ersten python.exe-Aufruf
    # (setup.bat Schritt 0, update-wizard.ps1) und gleicht ihn mit
    # bin/payload-manifest.txt ab (unten erzeugt).
    cp "${REPO_DIR}/installer/windows/secure-install.ps1" "${WIN_DIR}/"
    # restore-backup.bat aus dem Template ausliefern (BACKUP.md/UPDATE.md verweisen
    # darauf). Das Template defaultet INSTALL_DIR auf C:\praxiszeit -> direkt nutzbar.
    cp "${REPO_DIR}/installer/windows/restore-backup.template.bat" "${WIN_DIR}/restore-backup.bat"

    info "Entpacke Python ${PYTHON_VERSION} (Windows x64)..."
    mkdir -p "${WIN_DIR}/bin/python"
    tar xzf "${CACHE_DIR}/python-${PYTHON_VERSION}+${PYTHON_STANDALONE_TAG}-windows-x64.tar.gz" \
        -C "${WIN_DIR}/bin/python" --strip-components=1

    # pip-Dependencies VORAB ins Windows-Bundle installieren (wie beim Linux-Paket).
    # Frueher wurden sie erst beim Kunden-Install via setup.bat nachgeladen — das
    # ist netz-/timing-abhaengig und schlug fehl (Dienst fand alembic/uvicorn nicht
    # -> ERR_CONNECTION_REFUSED). Jetzt sind die cp313-win_amd64-Wheels bereits im
    # Paket -> der Install braucht KEINEN PyPI-Download mehr.
    # PYTHONNOUSERSITE: das gebuendelte Python nicht das User-Site eines evtl. auf
    # der Build-Maschine installierten System-Python 3.13 sehen lassen.
    info "Installiere pip-Dependencies ins Windows-Bundle (requirements.lock, --require-hashes)..."
    PYTHONNOUSERSITE=1 PYTHONUTF8=1 "${WIN_DIR}/bin/python/python.exe" -m pip install -q --no-input \
        --no-warn-script-location --require-hashes --only-binary :all: \
        -r "${WIN_DIR}/app/backend/requirements-build.lock" 2>&1 | tail -3
    PYTHONNOUSERSITE=1 PYTHONUTF8=1 "${WIN_DIR}/bin/python/python.exe" -m pip install -q --no-input \
        --no-warn-script-location --require-hashes --only-binary :all: --no-binary odfpy \
        --no-build-isolation \
        -r "${WIN_DIR}/app/backend/requirements.lock" 2>&1 | tail -3
    if ! PYTHONNOUSERSITE=1 "${WIN_DIR}/bin/python/python.exe" -s -c \
        "import alembic, uvicorn, fastapi, sqlalchemy, psycopg2, cryptography" 2>/dev/null; then
        error "Windows-Bundle: pip-Dependencies fehlen nach der Installation (Import-Check fehlgeschlagen)"
        exit 1
    fi
    info "Windows pip-Dependencies ins Bundle installiert + verifiziert"

    # ._pth Fix-Script
    cat > "${WIN_DIR}/bin/python/fix-pth.py" << 'PTHEOF'
"""Fix Python embeddable ._pth file to enable pip/site-packages."""
import glob, os, sys
pth_files = glob.glob(os.path.join(os.path.dirname(sys.executable), "python*._pth"))
for pth in pth_files:
    content = open(pth).read()
    if "#import site" in content:
        content = content.replace("#import site", "import site")
        open(pth, "w").write(content)
        print(f"Fixed: {pth}")
PTHEOF

    # PostgreSQL: EDB Installer (.exe) mitliefern — wird von setup.bat silent installiert
    if [ -f "${CACHE_DIR}/${PG_WINDOWS_INSTALLER}" ]; then
        info "Kopiere PostgreSQL-Installer ($(du -h "${CACHE_DIR}/${PG_WINDOWS_INSTALLER}" | cut -f1))..."
        cp "${CACHE_DIR}/${PG_WINDOWS_INSTALLER}" "${WIN_DIR}/bin/postgresql-installer.exe"
    else
        warn "Kein PostgreSQL-Installer im Paket — Kunde muss PostgreSQL manuell installieren"
    fi

    # VC++ Redistributable buendeln — update-wizard.ps1 (Step-VcRedist) fuehrt es
    # idempotent aus, damit auch ein In-Place-Update die Runtime sicherstellt.
    if [ -f "${CACHE_DIR}/vc_redist.x64.exe" ]; then
        info "Kopiere VC++ Redistributable ($(du -h "${CACHE_DIR}/vc_redist.x64.exe" | cut -f1))..."
        cp "${CACHE_DIR}/vc_redist.x64.exe" "${WIN_DIR}/bin/vc_redist.x64.exe"
    else
        warn "Kein vc_redist.x64.exe im Cache — Update-Pfad kann die VC++-Runtime nicht sicherstellen"
    fi

    info "Entpacke nssm..."
    if command -v unzip &>/dev/null; then
        unzip -qo "${CACHE_DIR}/nssm.zip" -d "${BUILD_DIR}/tmp-nssm"
        # nssm ZIP kann verschiedene Verzeichnisnamen haben
        _nssm_exe=$(find "${BUILD_DIR}/tmp-nssm" -name "nssm.exe" -path "*/win64/*" 2>/dev/null | head -1)
        if [ -n "$_nssm_exe" ]; then
            cp "$_nssm_exe" "${WIN_DIR}/"
            info "nssm.exe kopiert"
        else
            warn "nssm.exe nicht im ZIP gefunden"
        fi
        rm -rf "${BUILD_DIR}/tmp-nssm"
    fi

    # Setup + Service Scripts aus dem Repo kopieren
    cp "${REPO_DIR}/installer/windows/setup.bat" "${WIN_DIR}/"

    # #286: Windows-Skripte ZWINGEND mit CRLF ausliefern. Bei LF-Zeilenenden findet
    # cmd.exe keine Labels (call/goto :label -> "cannot find batch label specified")
    # und mehrzeilige ()-Bloecke brechen -> setup.bat meldete faelschlich
    # "PostgreSQL-Installation fehlgeschlagen!" obwohl PG 18.4 korrekt installierte.
    # .gitattributes (*.bat eol=crlf) griff nicht auf jeder Build-Maschine (stale
    # working tree) -> hier hart erzwingen, damit jede Build-Maschine identisch liefert.
    find "${WIN_DIR}" -type f \( -name '*.bat' -o -name '*.cmd' -o -name '*.ps1' \) \
        -exec perl -0777 -i -pe 's/\r?\n/\r\n/g' {} +
    if ! grep -q $'\r' "${WIN_DIR}/setup.bat"; then
        echo -e "${RED}[ERROR]${NC} setup.bat ohne CRLF — Windows-cmd bricht an Labels ab (#286)." >&2
        exit 1
    fi

    # S3-01: Liste aller Dateien unter bin/ und app/, wie sie das Paket liefert.
    # secure-install.ps1 sperrt die Installation, wenn dort beim Kunden eine
    # Datei liegt, die nicht in dieser Liste steht (z. B. eine vorab platzierte
    # .pth-Datei oder DLL). Als LETZTER Schritt vor dem Packen erzeugt;
    # bin/postgresql installiert setup.bat erst beim Kunden.
    (cd "${WIN_DIR}" && find bin app -type f ! -path 'bin/postgresql/*' | LC_ALL=C sort) \
        > "${WIN_DIR}/bin/payload-manifest.txt"
    echo "bin/payload-manifest.txt" >> "${WIN_DIR}/bin/payload-manifest.txt"
    perl -0777 -i -pe 's/\r?\n/\r\n/g' "${WIN_DIR}/bin/payload-manifest.txt"
    info "payload-manifest.txt: $(wc -l < "${WIN_DIR}/bin/payload-manifest.txt") Dateien"

    # ========================================================================
    # Phase 5b: Avalonia GUI-Installer (setup.exe) mit eingebettetem Payload
    # ------------------------------------------------------------------------
    # Reihenfolge ist wichtig: erst das komplette Windows-Tree zusammenbauen,
    # dann als payload.zip packen, dann dotnet publish mit -p:PayloadZipPath
    # aufrufen — die EmbeddedResource im csproj zieht das ZIP rein, raus
    # kommt eine ~400 MB single-file setup.exe die zur Laufzeit nach %TEMP%
    # entpackt und setup.bat / update-wizard.ps1 -Headless aufruft.
    # ========================================================================
    _setup_exe_dist=""
    if [ "$SKIP_SETUP" = true ]; then
        info "setup.exe-Build uebersprungen (--skip-setup) — .bat-Fallback bleibt funktional."
    elif command -v dotnet &>/dev/null; then
        # #81: Pre-Build-Gate — die Installer-Unit-Tests muessen gruen sein, sonst
        # wird KEINE setup.exe gebaut (verhindert die Auslieferung eines kaputten
        # GUI-Installers). Failt das, bricht der Build hart ab.
        info "Installer-Tests (dotnet test)..."
        if ! dotnet test "${REPO_DIR}/installer/setup/PraxisZeit.Setup.slnx" \
                -c Release --nologo -v quiet \
                > "${BUILD_DIR}/setup-tests.log" 2>&1; then
            error "Installer-Tests FEHLGESCHLAGEN — setup.exe wird NICHT gebaut."
            error "Log: ${BUILD_DIR}/setup-tests.log"
            exit 1
        fi
        info "Installer-Tests gruen."
        info "Erzeuge Payload-ZIP fuer Embedding..."
        _payload_zip="${BUILD_DIR}/payload-${APP_VERSION}-windows-x64.zip"
        rm -f "${_payload_zip}"
        if command -v zip &>/dev/null; then
            (cd "${WIN_DIR}" && zip -qr "$_payload_zip" .)
        elif command -v powershell.exe &>/dev/null; then
            _payload_src_win="$(cygpath -w "${WIN_DIR}" 2>/dev/null || echo "${WIN_DIR}")"
            _payload_zip_win="$(cygpath -w "${_payload_zip}" 2>/dev/null || echo "${_payload_zip}")"
            powershell.exe -NoProfile -ExecutionPolicy Bypass -Command \
                "Compress-Archive -Path '${_payload_src_win}\\*' -DestinationPath '${_payload_zip_win}' -Force -CompressionLevel Optimal"
        fi

        if [ -f "${_payload_zip}" ]; then
            info "Payload-ZIP: $(du -h "${_payload_zip}" | cut -f1) — baue setup.exe..."
            _setup_proj="${REPO_DIR}/installer/setup/src/PraxisZeit.Setup/PraxisZeit.Setup.csproj"
            _setup_publish="${BUILD_DIR}/tmp-setup-publish"
            rm -rf "${_setup_publish}"
            # Windows-Pfad fuer MSBuild-Property (sonst missparst Git-Bash den Pfad)
            _payload_zip_win="$(cygpath -w "${_payload_zip}" 2>/dev/null || echo "${_payload_zip}")"
            if [ -n "${MRD_REPORT_KEY:-}" ]; then
                info "Meldeschluessel (MRD_REPORT_KEY) wird in setup.exe eingebaut."
            else
                info "Kein MRD_REPORT_KEY — setup.exe bietet nur 'Als Datei speichern'."
            fi
            if dotnet publish "${_setup_proj}" \
                -c Release -r win-x64 \
                -p:MrdReportKey="${MRD_REPORT_KEY:-}" \
                -p:PublishSingleFile=true \
                --self-contained true \
                -p:Version="${APP_VERSION}" \
                -p:PayloadZipPath="${_payload_zip_win}" \
                -o "${_setup_publish}" \
                > "${BUILD_DIR}/tmp-setup-publish.log" 2>&1; then
                # Naming-Pattern: praxiszeit-${VERSION}-* damit der sha256sum-Glob
                # in Phase 7 die EXE mit aufnimmt.
                _setup_exe_dist="${DIST_DIR}/praxiszeit-${APP_VERSION}-setup-windows-x64.exe"
                cp "${_setup_publish}/PraxisZeit.Setup.exe" "${_setup_exe_dist}"
                # setup.exe wird NICHT in WIN_DIR kopiert: sonst landet die ~500 MB
                # single-file-EXE (die denselben Payload bereits eingebettet hat) auch
                # noch in der windows-x64.zip -> Payload doppelt, ZIP ~1 GB statt ~490 MB.
                # Die setup.exe wird ausschliesslich als eigenes Artefakt
                # praxiszeit-*-setup-windows-x64.exe ausgeliefert (oben nach DIST kopiert).
                info "setup.exe: $(du -h "${_setup_exe_dist}" | cut -f1)"
                rm -rf "${_setup_publish}" "${BUILD_DIR}/tmp-setup-publish.log" "${_payload_zip}"
            else
                warn "dotnet publish setup.exe FEHLGESCHLAGEN — Log: ${BUILD_DIR}/tmp-setup-publish.log"
                warn "Paket wird ohne setup.exe gebaut (.bat-Fallback bleibt funktional)"
                rm -f "${_payload_zip}"
            fi
        else
            warn "Payload-ZIP konnte nicht erzeugt werden — setup.exe wird nicht gebaut"
        fi
    else
        warn "dotnet SDK nicht gefunden — setup.exe wird nicht gebaut (.bat-Fallback bleibt funktional)"
    fi

    if [ "$SETUP_ONLY" = true ]; then
        info "windows-x64.zip uebersprungen (--setup-only) — Payload steckt bereits in der setup.exe."
    else
    info "Erstelle ZIP..."
    _win_zip="${DIST_DIR}/praxiszeit-${APP_VERSION}-windows-x64.zip"
    # 1.24.1: zip -r ERGAENZT ein vorhandenes Archiv. Beim zweiten Bau derselben
    # Version blieben Frontend-Assets des ersten Baus im ZIP, die nicht im
    # payload-manifest stehen -> secure-install.ps1 sperrte das Update (Emulator).
    rm -f "${_win_zip}"
    if command -v zip &>/dev/null; then
        (cd "${WIN_DIR}" && zip -qr "$_win_zip" .)
        # ZIP-Inhalt unter bin/ und app/ muss exakt dem Manifest entsprechen.
        if command -v unzip &>/dev/null; then
            _zip_extra="$(LC_ALL=C comm -23 \
                <(unzip -Z1 "$_win_zip" | grep -v '/$' | grep -E '^(bin|app)/' | grep -v '^bin/postgresql/' | LC_ALL=C sort) \
                <(tr -d '\r' < "${WIN_DIR}/bin/payload-manifest.txt" | LC_ALL=C sort))"
            if [ -n "$_zip_extra" ]; then
                error "windows-x64.zip enthaelt Dateien ausserhalb von payload-manifest.txt:"
                echo "$_zip_extra" | head -20 >&2
                exit 1
            fi
        fi
    elif command -v powershell.exe &>/dev/null; then
        # Git Bash on Windows: use PowerShell Compress-Archive as fallback
        info "zip nicht verfuegbar — nutze PowerShell Compress-Archive"
        _win_src_win="$(cygpath -w "${WIN_DIR}" 2>/dev/null || echo "${WIN_DIR}")"
        _win_zip_win="$(cygpath -w "${_win_zip}" 2>/dev/null || echo "${_win_zip}")"
        powershell.exe -NoProfile -ExecutionPolicy Bypass -Command \
            "Compress-Archive -Path '${_win_src_win}\\*' -DestinationPath '${_win_zip_win}' -Force -CompressionLevel Optimal"
    else
        tar -czf "${DIST_DIR}/praxiszeit-${APP_VERSION}-windows-x64.tar.gz" -C "${WIN_DIR}" .
        warn "zip nicht verfuegbar — Windows-Paket als .tar.gz erstellt"
        _win_zip="${DIST_DIR}/praxiszeit-${APP_VERSION}-windows-x64.tar.gz"
    fi
    info "Windows-Paket: $(du -h "$_win_zip" | cut -f1)"
    # Regression-Guard: die portable/Updater-ZIP darf KEINE setup.exe enthalten
    # (sonst ist der Payload doppelt drin — siehe Phase 5b). setup.exe wird separat
    # als praxiszeit-*-setup-windows-x64.exe ausgeliefert.
    if command -v unzip &>/dev/null && [[ "$_win_zip" == *.zip ]]; then
        if unzip -Z1 "$_win_zip" 2>/dev/null | grep -qiE '(^|[/\\])setup\.exe$'; then
            error "windows-x64.zip enthaelt setup.exe — Payload doppelt (~1 GB statt ~490 MB). Build abgebrochen."
            exit 1
        fi
    fi
    fi  # Ende --setup-only-Guard um die windows-x64.zip-Emission
    if [ -n "${_setup_exe_dist}" ] && [ -f "${_setup_exe_dist}" ]; then
        info "setup.exe (Standalone): $(du -h "${_setup_exe_dist}" | cut -f1)"
    fi
else
    step "5 — Windows: uebersprungen"
fi

# =============================================================================
# Phase 6: macOS-Pakete (Intel x64 + Apple Silicon arm64) — nicht ausgeliefert
# seit 1.29.0, nur mit --macos-only
# =============================================================================

if [ "$BUILD_MACOS" = true ]; then
    step "6 — macOS-Pakete (Intel + Apple Silicon)"

    # Gemeinsamer macOS-Installer (install.sh) — wird in beide Pakete kopiert
    _write_macos_installer() {
        local target_dir="$1"
        cp "${REPO_DIR}/installer/macos/install.sh" "${target_dir}/install.sh"
        sed -i "s/@@VERSION@@/${APP_VERSION}/g" "${target_dir}/install.sh" 2>/dev/null || \
        sed -i'' "s/@@VERSION@@/${APP_VERSION}/g" "${target_dir}/install.sh"
        chmod +x "${target_dir}/install.sh"
    }

    # Funktion: Ein macOS-Paket bauen
    _build_macos_arch() {
        local arch="$1"       # x64 oder arm64
        local python_tar="$2" # Pfad zum Python-Tarball
        local pg_tar="$3"     # Pfad zum theseus PG-Tarball

        info "Baue macOS ${arch}..."
        local mac_dir="${BUILD_DIR}/macos-${arch}"
        prepare_platform_dir "${mac_dir}"

        # Python entpacken
        info "Entpacke Python ${PYTHON_VERSION} (macOS ${arch})..."
        mkdir -p "${mac_dir}/bin/python"
        tar xzf "${python_tar}" -C "${mac_dir}/bin/python" --strip-components=1

        # pip install passiert beim Kunden (Cross-Platform von Linux nicht
        # moeglich) - mit dem pip des Interpreters, ausschliesslich aus
        # app/backend/requirements.lock mit --require-hashes (S3-05).

        info "PostgreSQL (macOS ${arch}) — theseus-rs ${POSTGRESQL_VERSION}..."
        mkdir -p "${mac_dir}/bin/postgresql"
        tar xzf "${pg_tar}" -C "${mac_dir}/bin/postgresql" --strip-components=1
        # pg_dump/pg_ctl/pg_isready ergaenzt (Review 2026-06-23): #213-Backup,
        # Start/Stop bzw. pg_is_running-Probe brauchen sie auch auf macOS.
        for f in bin/postgres bin/initdb bin/psql bin/pg_dump bin/pg_ctl bin/pg_isready; do
            if [ ! -e "${mac_dir}/bin/postgresql/${f}" ]; then
                error "Theseus macOS-${arch}-Tarball unvollstaendig: ${f} fehlt"
                exit 1
            fi
        done

        # Mach-O-Sanity (file-basiert, ohne otool-Pflicht — laeuft auch auf Linux-
        # Build-Hosts). Schuetzt vor dem 1.5.0-Pattern, wo nur ein DMG ohne
        # Binaries im Paket landete und der Build trotzdem "erfolgreich" war.
        if ! check_macos_binary_sanity "${mac_dir}/bin/postgresql/bin/postgres"; then
            exit 1
        fi
        if ! check_macos_binary_sanity "${mac_dir}/bin/postgresql/bin/initdb"; then
            exit 1
        fi

        # #482: Load-Commands ALLER Mach-O-Dateien pruefen — ohne otool, direkt aus
        # den Mach-O-Koepfen (laeuft auf dem Linux-Build-Host). Jede Bibliothek muss
        # ueber @loader_path/@rpath/@executable_path oder aus /usr/lib bzw.
        # /System/Library aufloesbar sein; ein Pfad auf dem theseus-Build-Runner
        # (/Users/runner/...) oder in Homebrew bricht den Build ab, bevor ein auf
        # dem Kunden-Mac nicht ladbares Paket entsteht (das #183-Muster).
        # --prune entfernt vorher die PGXS-Testtreiber (lib/pgxs/src/test:
        # pg_regress, isolationtester, pg_isolation_regress) — in theseus 18.6.0
        # die einzigen Dateien mit Runner-Pfad, und nur zum Testen selbst gebauter
        # Erweiterungen da. dblink/postgres_fdw/libpqwalreceiver laden in 18.6.0
        # sauber und bleiben im Paket.
        if ! command -v python3 &>/dev/null; then
            error "python3 fehlt — Mach-O-Pruefung (#482) nicht moeglich, Abbruch."
            exit 1
        fi
        if ! python3 "${REPO_DIR}/tools/macho_deps.py" --prune "${mac_dir}/bin/postgresql"; then
            error "macOS-${arch}: nicht portable Mach-O-Abhaengigkeiten (Liste oben)."
            error "  Auswirkung: diese Dateien laden auf keinem Kunden-Mac."
            error "  Neue theseus-Version? Datei pruefen; wird sie nie ausgefuehrt,"
            error "  in PG_PRUNE (tools/macho_deps.py) aufnehmen, sonst Upstream melden."
            exit 1
        fi
        # Gesamtreview B8: dieselbe Pruefung fuer das gebuendelte Python
        # (python-build-standalone). Der Interpreter laedt seine Erweiterungs-
        # module beim Kunden genauso wie postgres seine Bibliotheken; ein Modul
        # gegen Homebrew-OpenSSL oder ein rpath auf den Build-Runner faellt erst
        # dort auf. Bewusst OHNE --prune (PG_PRUNE betrifft nur PostgreSQL).
        # Stand 20261001/CPython 3.13.16: je Architektur 10 Mach-O-Dateien, alle
        # ueber /usr/lib, /System/Library, @rpath bzw. @executable_path/@loader_path.
        # Die per pip beim Kunden installierten Pakete liegen hier noch nicht vor.
        if ! python3 "${REPO_DIR}/tools/macho_deps.py" "${mac_dir}/bin/python"; then
            error "macOS-${arch}: nicht portable Mach-O-Abhaengigkeiten im gebuendelten Python (Liste oben)."
            error "  Auswirkung: Interpreter bzw. Module laden auf keinem Kunden-Mac."
            error "  Neuer PYTHON_STANDALONE_TAG? Datei pruefen, sonst Upstream melden."
            exit 1
        fi

        _write_macos_installer "${mac_dir}"

        tar -czf "${DIST_DIR}/praxiszeit-${APP_VERSION}-macos-${arch}.tar.gz" -C "${mac_dir}" .
        info "macOS ${arch}: $(du -h "${DIST_DIR}/praxiszeit-${APP_VERSION}-macos-${arch}.tar.gz" | cut -f1)"
    }

    _build_macos_arch "x64"   "${CACHE_DIR}/python-${PYTHON_VERSION}+${PYTHON_STANDALONE_TAG}-macos-x64.tar.gz"   "${CACHE_DIR}/postgresql-${POSTGRESQL_VERSION}-macos-x64.tar.gz"
    _build_macos_arch "arm64" "${CACHE_DIR}/python-${PYTHON_VERSION}+${PYTHON_STANDALONE_TAG}-macos-arm64.tar.gz" "${CACHE_DIR}/postgresql-${POSTGRESQL_VERSION}-macos-arm64.tar.gz"
else
    step "6 — macOS: uebersprungen (nicht ausgeliefert)"
fi

# =============================================================================
# Phase 6b: Docker-Bundle (self-contained: compose + Quellcode-Build-Kontext)
# -----------------------------------------------------------------------------
# Feedback Braumann (2026-05): Wer Docker bevorzugt, fand kein docker-compose.yml
# im Download. Dieses Bundle enthaelt compose-Dateien, .env.example, einen
# Secrets-Generator und den kompletten Build-Kontext (backend/ + frontend/ +
# ssl/ + prometheus/ + grafana/), sodass `docker compose up -d --build` direkt
# laeuft. Top-Level-Ordner praxiszeit-<version>/ -> `tar xzf … && cd …` klappt.
# =============================================================================

if [ "$BUILD_DOCKER" = true ]; then
    step "6b — Docker-Bundle"

    DOCKER_STAGE="${BUILD_DIR}/docker/praxiszeit-${APP_VERSION}"
    rm -rf "${BUILD_DIR}/docker"
    mkdir -p "${DOCKER_STAGE}"

    cp "${REPO_DIR}/docker-compose.yml"               "${DOCKER_STAGE}/"
    cp "${REPO_DIR}/docker-compose.ssl.yml"           "${DOCKER_STAGE}/"
    cp "${REPO_DIR}/.env.example"                     "${DOCKER_STAGE}/"
    cp "${REPO_DIR}/tools/docker/generate-secrets.sh" "${DOCKER_STAGE}/generate-secrets.sh"
    cp "${REPO_DIR}/tools/docker/backup.sh"           "${DOCKER_STAGE}/backup.sh"
    cp "${REPO_DIR}/tools/docker/restore.sh"          "${DOCKER_STAGE}/restore.sh"
    cp "${REPO_DIR}/tools/docker/update-pg-major.sh"  "${DOCKER_STAGE}/update-pg-major.sh"
    chmod +x "${DOCKER_STAGE}/generate-secrets.sh" "${DOCKER_STAGE}/backup.sh" "${DOCKER_STAGE}/restore.sh" "${DOCKER_STAGE}/update-pg-major.sh"

    # Build-Kontext kopieren (ohne Ballast / ohne evtl. lokale Secrets+Certs).
    # cd ins REPO_DIR -> Pfade in den tar-Excludes sind relativ ("backend/...").
    _copy_tree() {  # $1 = Unterverzeichnis, $2.. = zusaetzliche tar-Excludes
        local sub="$1"; shift
        (cd "${REPO_DIR}" && tar cf - "$@" "${sub}") | tar xf - -C "${DOCKER_STAGE}/"
    }
    # Belt-and-suspenders: nie lokale Secrets/Keys ins Bundle, auch wenn jemand
    # mal welche unter backend/ oder frontend/ ablegt.
    # Gesamtreview B8: backend/ deckt mindestens alles ab, was backend/.dockerignore
    # aus dem Image haelt — die .dockerignore wirkt beim Kunden nur auf das Image,
    # nicht auf diese Datei. Test-DB samt WAL/SHM/Journal, Bytecode-Verzeichnisse
    # (sonst landen sie leer im Bundle), Werkzeug-Caches, Agenten-Notizen
    # (.claude) und Datenbanksicherungen (backups/, personenbezogen).
    # tests/test_491_deploy_pull.py faehrt diesen Block gegen die Beispielpfade
    # aus test_backend_dockerignore.py bzw. test_frontend_dockerignore.py.
    _copy_tree backend \
        --exclude='__pycache__' --exclude='*.pyc' --exclude='*.pyo' \
        --exclude='backend/tests' \
        --exclude='backend/.pytest_cache' --exclude='backend/.mypy_cache' \
        --exclude='backend/.ruff_cache' --exclude='backend/.coverage' \
        --exclude='backend/htmlcov' \
        --exclude='backend/test.db*' --exclude='backend/.venv' --exclude='backend/venv' \
        --exclude='backend/.claude' --exclude='backend/backups' \
        --exclude='backend/create_handbuch_testdata.py' \
        --exclude='*.pem' --exclude='*.key' --exclude='.env' --exclude='.env.*'
    # frontend/ ebenso gegen frontend/.dockerignore: node_modules, dist,
    # Agenten-Notizen, der leere root-eigene Rest eines Docker-Mounts
    # (frontend/backend), .env-Varianten und Testausgaben.
    _copy_tree frontend \
        --exclude='frontend/node_modules' --exclude='frontend/dist' \
        --exclude='frontend/.claude' --exclude='frontend/backend' \
        --exclude='frontend/coverage' --exclude='frontend/test-results' \
        --exclude='*.pem' --exclude='*.key' --exclude='.env' --exclude='.env.*'
    # ssl/: Skript + nginx-Config, aber NIE einen evtl. lokal erzeugten Key/Cert
    _copy_tree ssl --exclude='ssl/cert.pem' --exclude='ssl/key.pem'
    _copy_tree prometheus
    _copy_tree grafana

    cat > "${DOCKER_STAGE}/DOCKER-README.md" << DOCKEREOF
# PraxisZeit ${APP_VERSION} — Docker

1. Secrets erzeugen:        bash generate-secrets.sh
2. (HTTPS) Zertifikat:      bash ssl/generate-cert.sh
3. Starten (HTTPS):         docker compose -f docker-compose.yml -f docker-compose.ssl.yml up -d --build
   ODER (nur intern, HTTP): in .env ENVIRONMENT=development + COOKIE_SECURE=false setzen, dann
                            docker compose up -d --build

## Datensicherung / Update

Das Paket entpackt in einen NEUEN Ordner praxiszeit-<version>/. Docker Compose
leitet den Projektnamen (und damit die Volumes <projekt>_postgres_data und
<projekt>_praxiszeit_backups) aus dem Ordnernamen ab, solange in der .env kein
COMPOSE_PROJECT_NAME steht — ein neuer Ordner ergaebe eine NEUE, LEERE Datenbank.
Deshalb den Projektnamen der alten Installation in die .env uebernehmen:

    # im ALTEN Ordner: Projektnamen merken, sichern, anhalten (OHNE -v!)
    docker compose config | sed -n 's/^name: //p'   # z. B. praxiszeit-1200
    bash backup.sh                                  # -> backups/praxiszeit_<ts>.sql.gz
    docker compose down
    # im NEUEN Ordner: .env + backups/ + ggf. ssl/cert.pem, ssl/key.pem und eigene
    #     Aenderungen an docker-compose.yml (z. B. Port) uebernehmen, dann den
    #     alten Projektnamen festschreiben (falls die .env ihn noch nicht hat):
    grep -q '^COMPOSE_PROJECT_NAME=' .env || echo "COMPOSE_PROJECT_NAME=<alter-projektname>" >> .env
    docker compose config | grep -E '^name:|_postgres_data'   # muss den alten Namen zeigen
    docker compose pull db                          # PostgreSQL-18-Patchstand (Sicherheitsupdates)
    docker compose build --pull                     # Backend + Frontend neu (Basis-Images per Digest fest, kommen mit dem Update)
    docker compose -f docker-compose.yml -f docker-compose.ssl.yml up -d   # nur HTTP: docker compose up -d
    docker compose exec -T db psql -U praxiszeit -d praxiszeit -tAc 'SELECT count(*) FROM users'
    # NUR falls die Daten trotz richtigem Projektnamen fehlen (count = 1):
    bash restore.sh backups/praxiszeit_<ts>.sql.gz  # DB frisch anlegen + einspielen, Backend neu starten

Den alten Ordner danach nicht mehr starten (gleiche Volumes, alte Version).

restore.sh haelt das Backend an, legt die Datenbank frisch an, spielt das Backup
ein und startet das Backend wieder — erst dieser Start hebt das Schema per
Migration auf die neue Version (ein \`docker compose up -d backend\` bei schon
laufendem Backend tut nichts). Es meldet sich erst, wenn das Backend wieder
gesund ist, und zeigt dann die Hinweise der Migrationen an (vollstaendige
Ausgabe: \`docker compose logs backend\`). Danach die Seite im Browser neu
laden (Strg+F5).

Update auf 1.20.0 oder spaeter von einer aelteren Version: Migration 073 ersetzt
die Arbeitszeit-Fenster durch Arbeitszeit-Bloecke und entfernt die alten
Spalten. Zurueck auf 1.19.x geht es nur ueber das Backup von vor dem Update.
Den Abschnitt zwischen \`*** HINWEIS (Migration 073) ***\` und
\`*** ENDE HINWEIS ***\` lesen: er nennt die uebernommenen Konten und Personen,
deren Arbeitszeit im Dialog „Arbeitszeit anpassen…“ zu pruefen ist.
Alle Versionshinweise: https://github.com/phash/praxiszeit/blob/master/docs/UPDATE.md

## ⚠️ PostgreSQL-Major-Upgrade (ab dieser Version PostgreSQL 18)

Ein PostgreSQL-Major-Upgrade (z. B. 16 -> 18) ist NICHT in-place: postgres:18 kann
ein von postgres:16 angelegtes Daten-Volume nicht starten. Kommst du von einer
Version mit PostgreSQL 16 (PraxisZeit <= 1.9.x), nutze den gefuehrten Helfer
STATT eines einfachen \`up\` — er sichert, ersetzt nur das DB-Volume (deine
#213-Backups bleiben) und spielt die Daten in den frischen PG18-Cluster ein:

    bash update-pg-major.sh

(Der ALTE Stack muss beim Aufruf noch laufen.) Manuell entspricht das: backup.sh
-> docker compose down -> Volume \`*_postgres_data\` entfernen -> neuen Stack
hochziehen -> restore.sh.

Die Backups sind gzip-komprimierte Plain-SQL-Dumps. Von Hand
(\`gunzip -c <datei>.sql.gz | docker compose exec -T db psql -v ON_ERROR_STOP=1 -U praxiszeit -d praxiszeit\`)
nur in eine Datenbank derselben Version und mit angehaltenem Backend
(vorher \`docker compose stop backend\`, danach \`docker compose start backend\`) —
restore.sh nimmt beides ab und kommt auch mit einem Backup einer aelteren Version zurecht.

Volle Anleitung: https://github.com/phash/praxiszeit/blob/master/docs/INSTALL-DOCKER.md
DOCKEREOF

    tar -czf "${DIST_DIR}/praxiszeit-${APP_VERSION}-docker.tar.gz" \
        -C "${BUILD_DIR}/docker" "praxiszeit-${APP_VERSION}"
    info "Docker-Bundle: $(du -h "${DIST_DIR}/praxiszeit-${APP_VERSION}-docker.tar.gz" | cut -f1)"
    info "Docker-Bundle: gehoert in den pzweb-Shop (os=docker) — alle 4 Artefakte (pzweb #35);"
    info "setup.exe + docker werden zusaetzlich ans GitHub-Release gehaengt."
else
    step "6b — Docker: uebersprungen"
fi

# =============================================================================
# Phase 7: Checksums + Zusammenfassung
# =============================================================================

step "7 — Pruefsummen + Zusammenfassung"

# Remove any SHA file from a PRIOR build of this version FIRST — otherwise the
# praxiszeit-<ver>-* glob matches it and sha256sum lists the SHA file itself (a
# self-reference whose hash can never match → spurious `sha256sum -c` FAILED on the
# SHA file). Then write the sums to a temp name (which does NOT match the glob) and
# rename, so the listing contains only the real artifacts.
(cd "${DIST_DIR}" && rm -f "praxiszeit-${APP_VERSION}-SHA256SUMS.txt" ".sha256sums.tmp"; \
    sha256sum praxiszeit-${APP_VERSION}-* > ".sha256sums.tmp" 2>/dev/null; \
    mv -f ".sha256sums.tmp" "praxiszeit-${APP_VERSION}-SHA256SUMS.txt") || true
if [ -f "${DIST_DIR}/praxiszeit-${APP_VERSION}-SHA256SUMS.txt" ]; then
    cat "${DIST_DIR}/praxiszeit-${APP_VERSION}-SHA256SUMS.txt"
fi

echo ""
echo "=============================================="
echo -e "  ${GREEN}Release v${APP_VERSION} gebaut!${NC}"
echo "=============================================="
echo ""
echo "  Pakete:"
ls -lh "${DIST_DIR}/praxiszeit-${APP_VERSION}-"* 2>/dev/null | while read line; do
    echo "    $line"
done
echo ""
echo "  Cache (wiederverwendbar mit --skip-download):"
echo "    ${CACHE_DIR}/ ($(du -sh "${CACHE_DIR}" | cut -f1))"
echo ""

$BUILD_LINUX && cat << EOF
  Linux-Installation (Tarball entpackt FLACH -> in Zielordner entpacken):
    mkdir -p praxiszeit-${APP_VERSION} && tar xzf praxiszeit-${APP_VERSION}-linux-x64.tar.gz -C praxiszeit-${APP_VERSION}
    sudo praxiszeit-${APP_VERSION}/install.sh

EOF

$BUILD_WINDOWS && cat << EOF
  Windows-Installation/Update (empfohlen, ab 1.4.0):
    1. praxiszeit-${APP_VERSION}-setup-windows-x64.exe herunterladen
       (eigenes Artefakt — NICHT in der ZIP enthalten)
    2. setup.exe (als Administrator) doppelklicken
       -> erkennt automatisch Erstinstallation, Update oder Reparatur

  Windows-Erstinstallation (.bat-Fallback):
    1. ZIP entpacken nach C:\\PraxisZeit\\
    2. setup.bat (als Administrator) ausfuehren
    3. install-service.bat ausfuehren (Dienst + Firewall + Backup-Task)
    4. net start PraxisZeit

  Windows-Update einer bestehenden Installation (.bat-Fallback):
    1. ZIP in einen TEMP-Ordner entpacken (NICHT ueber die Installation!)
    2. update-wizard.bat (als Administrator) ausfuehren
       -> GUI-Wizard: ACL-Fix, Backup, Stop, Copy, Start, Backup-Task

EOF

$BUILD_MACOS && cat << EOF
  macOS-Installation (Intel ODER Apple Silicon; Tarball entpackt FLACH):
    mkdir -p praxiszeit-${APP_VERSION} && tar xzf praxiszeit-${APP_VERSION}-macos-{x64|arm64}.tar.gz -C praxiszeit-${APP_VERSION}
    sudo praxiszeit-${APP_VERSION}/install.sh

EOF

$BUILD_DOCKER && cat << EOF
  Docker-Installation (Bundle: pzweb-Shop + GitHub-Release):
    tar xzf praxiszeit-${APP_VERSION}-docker.tar.gz
    cd praxiszeit-${APP_VERSION}
    bash generate-secrets.sh && bash ssl/generate-cert.sh
    docker compose -f docker-compose.yml -f docker-compose.ssl.yml up -d --build

EOF
