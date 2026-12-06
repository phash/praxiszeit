#!/bin/bash
# PraxisZeit Installer fuer macOS (Intel + Apple Silicon)
# PostgreSQL wird via EDB-Installer (DMG) silent installiert.
set -euo pipefail

VERSION="@@VERSION@@"
INSTALL_DIR="${1:-/usr/local/praxiszeit}"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

info()  { echo -e "${GREEN}>>>${NC} $*"; }
warn()  { echo -e "${YELLOW}>>>${NC} $*"; }
error() { echo -e "${RED}>>>${NC} $*" >&2; }

# #423 (Review 1.17.0, Paritaet zu installer/linux/install.sh): Wird der Dienst
# fuer ein Update gestoppt (s.u., vor dem Kopieren der gebuendelten Binaries) und
# bricht das Skript danach ab (cp/pip/plist-Schreiben schlaegt fehl), blieb
# PraxisZeit bisher dauerhaft unten. EXIT-Trap laedt den Daemon automatisch
# wieder, sobald er fuer dieses Update tatsaechlich entladen wurde. `exit "$rc"`
# erzwingt den urspruenglichen Exit-Code, egal was launchctl im Trap liefert.
SERVICE_WAS_RUNNING=0
BACKUP_WAS_LOADED=0
CONF_TMP=""
_restart_on_abort() {
    local rc=$?
    # SR-02: halb geschriebene Konfiguration (Admin-Passwort, secret_key) nicht liegen lassen
    if [ -n "${CONF_TMP:-}" ]; then rm -f "${CONF_TMP}"; fi
    if [ "$rc" -ne 0 ] && [ "${BACKUP_WAS_LOADED:-0}" = "1" ]; then
        launchctl load /Library/LaunchDaemons/de.praxiszeit.backup.plist 2>/dev/null || true
    fi
    if [ "$rc" -ne 0 ] && [ "${SERVICE_WAS_RUNNING:-0}" = "1" ]; then
        error "Installation abgebrochen — Dienst wird zur Sicherheit wieder geladen..."
        launchctl unload /Library/LaunchDaemons/de.praxiszeit.server.plist 2>/dev/null || true
        if launchctl load /Library/LaunchDaemons/de.praxiszeit.server.plist 2>/dev/null; then
            info "Dienst laeuft wieder."
        else
            error "Automatischer Neustart fehlgeschlagen — bitte manuell:"
            error "  sudo launchctl load /Library/LaunchDaemons/de.praxiszeit.server.plist"
        fi
    fi
    exit "$rc"
}
trap _restart_on_abort EXIT

echo ""
echo "=============================================="
echo "  PraxisZeit Installer v${VERSION} (macOS)"
echo "=============================================="
echo ""

if [ "$EUID" -ne 0 ]; then
    error "Bitte mit sudo ausfuehren: sudo $0 [install-dir]"
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# SR-02: bin/ und app/ werden unten entfernt und frisch kopiert. Deshalb nur ein
# absoluter Pfad, nie "/" und nie ein fremder, schon belegter Ordner (ein
# versehentliches "/usr/local" haette sonst /usr/local/bin geloescht).
case "${INSTALL_DIR}" in
    /*) ;;
    *) error "Installationsordner muss ein absoluter Pfad sein: ${INSTALL_DIR}"; exit 1 ;;
esac
while [ "${INSTALL_DIR%/}" != "${INSTALL_DIR}" ]; do INSTALL_DIR="${INSTALL_DIR%/}"; done
if [ -z "${INSTALL_DIR}" ]; then
    error "Installationsordner darf nicht / sein."
    exit 1
fi
# Release-Review 1.26.1 (wie Linux F06): das Paket darf weder der
# Installationsordner selbst sein noch DARUNTER liegen — die Quarantaene unten
# verschoebe sonst den Paketordner, nachdem bin/ und app/ geloescht sind, und
# unter data/ fuehrte root einen Interpreter aus, den das Dienstkonto aendern kann.
refuse_package_inside_install_dir() {
    local pkg inst
    [ -d "${INSTALL_DIR}" ] || return 0
    pkg="$(cd "${SCRIPT_DIR}" && pwd -P)"
    inst="$(cd "${INSTALL_DIR}" && pwd -P)"
    case "${pkg}/" in
        "${inst}/"*)
            error "Das Paket liegt im Installationsordner (${pkg})."
            error "  Bitte das Paket ausserhalb des Installationsordners entpacken (z. B. ~/Downloads) und von dort starten."
            exit 1 ;;
    esac
}
refuse_package_inside_install_dir
if [ -d "${INSTALL_DIR}" ] && [ -n "$(ls -A "${INSTALL_DIR}")" ] \
   && [ ! -e "${INSTALL_DIR}/praxiszeit-server.py" ] && [ ! -e "${INSTALL_DIR}/config/praxiszeit.conf" ]; then
    error "${INSTALL_DIR} ist nicht leer und enthaelt keine PraxisZeit-Installation."
    error "  Bitte einen leeren oder neuen Ordner angeben."
    exit 1
fi

# --- Konfiguration abfragen ---

# #421: Bei einem Update bleibt die bestehende praxiszeit.conf erhalten (siehe
# unten) — inklusive Admin-Konto, Passwort und Sicherheitsschluessel. Danach zu
# fragen ist irrefuehrend: der Betreiber tippt ein Passwort ein, das nirgends
# ankommt, und kann sich anschliessend nicht damit anmelden. Im Update-Fall
# also gar nicht erst fragen. Parität zum Linux-Installer.
UPDATE_MODE=0
if [ -f "${INSTALL_DIR}/config/praxiszeit.conf" ]; then
    UPDATE_MODE=1
fi

if [ "$UPDATE_MODE" = "1" ]; then
    info "Bestehende Installation in ${INSTALL_DIR} erkannt -> UPDATE."
    echo "  Konfiguration und Zugangsdaten bleiben unveraendert (Admin-Konto,"
    echo "  Passwort, Port, Sicherheitsschluessel). Ihr bisheriges Admin-Passwort"
    echo "  gilt weiter. Eingespielt werden nur Code und Datenbank-Migrationen."
    PORT=$(sed -n 's/^[[:space:]]*port[[:space:]]*=[[:space:]]*//p' "${INSTALL_DIR}/config/praxiszeit.conf" 2>/dev/null | head -1 | tr -d '"')
    PORT=${PORT:-8443}
else

read -rp "Praxis-Name [Testpraxis]: " PRACTICE_NAME
PRACTICE_NAME=${PRACTICE_NAME:-Testpraxis}

read -rp "Admin-E-Mail [admin@local.test]: " ADMIN_EMAIL
ADMIN_EMAIL=${ADMIN_EMAIL:-admin@local.test}

# Paritaet zum Linux-Installer (install.sh:238-252): -srp statt -rp (kein
# Klartext-Passwort auf Bildschirm/Scrollback) + Wiederholungsabfrage.
while true; do
    read -srp "Admin-Passwort (min. 12 Zeichen): " ADMIN_PASSWORD
    echo ""
    if [ ${#ADMIN_PASSWORD} -lt 12 ]; then
        warn "Passwort zu kurz."
        continue
    fi
    read -srp "Passwort wiederholen: " ADMIN_PASSWORD2
    echo ""
    if [ "$ADMIN_PASSWORD" != "$ADMIN_PASSWORD2" ]; then
        warn "Passwoerter stimmen nicht ueberein."
        continue
    fi
    break
done

read -rp "Port [8443]: " PORT
PORT=${PORT:-8443}

fi   # Ende des Erstinstallations-Zweigs (#421)

echo ""
info "Installiere nach ${INSTALL_DIR}..."

# SR-02 (Security-Audit 2026-11-28): Grundregel dieses Skripts — als root wird
# NICHTS ausgefuehrt, was unter INSTALL_DIR liegt, und in Ordnern, die dem
# Dienstkonto _praxiszeit gehoeren (data/, logs/, config/), schreibt root nur
# ueber Wege, die keinem Symlink/Hardlink folgen. Frueher gehoerte der ganze
# INSTALL_DIR dem Dienstkonto (chown -R), cp -R liess eingeschleuste Dateien
# liegen und anschliessend lief "${INSTALL_DIR}/bin/python/bin/python3" als
# root — eine .pth/sitecustomize.py des Dienstkontos lief so beim naechsten
# Update als root. Jetzt: INSTALL_DIR, bin/, app/ und praxiszeit-server.py
# gehoeren root:wheel und werden bei jedem Lauf frisch gespiegelt; Python
# laeuft als root nur aus dem entpackten Paket (SCRIPT_DIR) und mit -I.

# Bricht ab, wenn ein Pfad ein symbolischer Link ist. mkdir -p, cat > und chmod
# folgen Links; das Dienstkonto koennte in seinen Ordnern einen anlegen.
refuse_symlink() {
    if [ -L "$1" ]; then
        error "Sicherheitsabbruch: $1 ist ein symbolischer Link."
        error "  Erwartet wird ein echter Ordner bzw. eine echte Datei. Bitte pruefen"
        error "  und den Link entfernen, dann den Installer erneut starten."
        exit 1
    fi
}

# --- Paket pruefen ---

# PostgreSQL und Python bringt das Paket selbst mit (build-release.sh: theseus-
# Tarball unter bin/postgresql, python-build-standalone unter bin/python). Der
# fruehere Weg ueber einen EDB-Installer (DMG, als root mit Ziel in INSTALL_DIR)
# entfaellt — das Paket enthaelt kein DMG mehr, und bin/ wird ohnehin gespiegelt.
if [ ! -f "${SCRIPT_DIR}/bin/postgresql/bin/pg_ctl" ]; then
    error "PostgreSQL fehlt im Paket: ${SCRIPT_DIR}/bin/postgresql/bin/pg_ctl"
    error "  Bitte das vollstaendige macOS-Paket von PraxisZeit verwenden."
    exit 1
fi

PYTHON="${SCRIPT_DIR}/bin/python/bin/python3"
if [ ! -f "$PYTHON" ]; then
    error "Python nicht gefunden: $PYTHON"
    exit 1
fi

# --- Python pip-Dependencies ---

info "Installiere Python-Dependencies (gepruefte Pruefsummen)..."
# Audit 2026-11-07 S3-05: nur die exakt gepinnten Versionen aus
# requirements.lock, jede mit ihrer SHA256 (--require-hashes), nur fertige
# Wheels (kein Bauen aus Quellen). pip kommt mit dem gebuendelten Interpreter;
# das fruehere get-pip.py (ungepinnt, neueste Version von PyPI) entfaellt.
# Zuerst setuptools (gehasht): damit wird odfpy gebaut, das als einziges Paket
# kein Wheel hat - ohne Build-Isolation, die pip sonst ungeprueft fuellt.
# Installiert wird in das Paket (SCRIPT_DIR), nicht nach INSTALL_DIR; -I (SR-02):
# keine PYTHON*-Variablen, kein User-site-packages, kein cwd im sys.path.
"$PYTHON" -I -m pip install --quiet --no-input --require-hashes --only-binary :all: \
    -r "${SCRIPT_DIR}/app/backend/requirements-build.lock"
"$PYTHON" -I -m pip install --quiet --no-input --require-hashes --only-binary :all: \
    --no-binary odfpy --no-build-isolation \
    -r "${SCRIPT_DIR}/app/backend/requirements.lock"

# --- Service-User ---

# Audit 2026-11-07 S3-12: eigene Gruppe _praxiszeit statt staff (GID 20).
# Unter macOS ist jedes Standardkonto in staff - mit staff als Gruppe waeren
# logs/ und data/ (0750) fuer jedes Mac-Konto lesbar gewesen.
# (Vor dem Kopieren angelegt: die Dienst-Ordner bekommen unten sofort ihren
# Eigentuemer, ohne spaeteres chown -R.)
if ! dscl . -read /Groups/_praxiszeit &>/dev/null; then
    info "Erstelle Service-Gruppe _praxiszeit..."
    USED_GIDS=$(dscl . -list /Groups PrimaryGroupID | awk '{print $2}')
    PZ_GID=""
    # Freie System-GID (unter 500, nicht sichtbar im Anmeldefenster). Here-String
    # statt Pipe: `echo | grep -q` scheitert unter pipefail an SIGPIPE.
    for g in $(seq 400 499); do
        if ! grep -qx "$g" <<<"$USED_GIDS"; then PZ_GID="$g"; break; fi
    done
    if [ -z "$PZ_GID" ]; then
        error "Keine freie Gruppen-ID zwischen 400 und 499 gefunden."
        exit 1
    fi
    dscl . -create /Groups/_praxiszeit
    dscl . -create /Groups/_praxiszeit PrimaryGroupID "$PZ_GID"
    dscl . -create /Groups/_praxiszeit RealName "PraxisZeit"
fi
PZ_GID=$(dscl . -read /Groups/_praxiszeit PrimaryGroupID | awk '{print $2}')

if ! dscl . -read /Users/_praxiszeit &>/dev/null; then
    info "Erstelle Service-User _praxiszeit..."
    LAST_UID=$(dscl . -list /Users UniqueID | awk '{print $2}' | sort -n | tail -1)
    NEXT_UID=$((LAST_UID + 1))
    dscl . -create /Users/_praxiszeit
    dscl . -create /Users/_praxiszeit UniqueID "$NEXT_UID"
    dscl . -create /Users/_praxiszeit UserShell /usr/bin/false
    dscl . -create /Users/_praxiszeit NFSHomeDirectory "${INSTALL_DIR}"
fi
# Auch fuer bestehende Installationen (bisher PrimaryGroupID 20 = staff).
dscl . -create /Users/_praxiszeit PrimaryGroupID "$PZ_GID"

# --- Dienst stoppen ---

# Issue #217 (Paritaet Linux, install.sh:323-334): Bei einem Update ueber eine
# LAUFENDE Instanz sind die gebuendelten Binaries (python3, postgres) gemappt ->
# das Kopieren scheitert mit ETXTBSY. Selbst wenn es durchliefe, wuerde der
# laufende Python-Prozess ohne Neuladen weiter den ALTEN Code benutzen, obwohl
# der #421-Update-Hinweis oben verspricht, Code+Migrationen wuerden eingespielt.
# Daher den Daemon VOR dem Kopieren stoppen (unten neu geladen, s. launchctl load).
if launchctl list de.praxiszeit.server >/dev/null 2>&1; then
    info "Bestehender Dienst laeuft — wird fuer das Update gestoppt..."
    launchctl bootout system/de.praxiszeit.server 2>/dev/null \
        || launchctl unload /Library/LaunchDaemons/de.praxiszeit.server.plist 2>/dev/null || true
    SERVICE_WAS_RUNNING=1
    sleep 2
fi
# SR-02: auch der naechtliche Backup-Job laeuft als _praxiszeit und darf
# waehrend der Dateiarbeiten unten nicht dazwischenkommen.
if launchctl list de.praxiszeit.backup >/dev/null 2>&1; then
    launchctl bootout system/de.praxiszeit.backup 2>/dev/null \
        || launchctl unload /Library/LaunchDaemons/de.praxiszeit.backup.plist 2>/dev/null || true
    BACKUP_WAS_LOADED=1
fi
# SR-02: kein Prozess des Dienstkontos ueberlebt (pg_ctl loest postgres per
# setsid aus der Prozessgruppe; ein verbliebener Prozess koennte zwischen
# Pruefung und Schreiben unten Links umbiegen). Zuerst hoeflich (postgres:
# SIGTERM = geordnetes Herunterfahren), nach 10 s hart.
# PraxisZeit nutzt kein cron; eine crontab des Dienstkontos (vom Dienst selbst
# angelegt) koennte sonst waehrenddessen neue Prozesse starten.
# Review PR #590 (F05): ein Job, den das Dienstkonto selbst in seiner launchd-
# Domaene angelegt hat (launchctl submit / bootstrap user/<uid>, KeepAlive),
# gehoert launchd (PID 1), nicht dem Dienstkonto — pkill beendet nur seine
# Prozesse, launchd startet ihn ~10 s spaeter neu, mitten in den pfadbasierten
# Schritten unten. Daher beide Domaenen abbauen: vor dem Beenden und noch
# einmal, wenn kein Prozess mehr lebt (dazwischen koennte einer einen Job neu
# angelegt haben). Fehlt die Domaene (Normalfall: Konto ohne Anmeldung),
# meldet launchctl einen Fehler — das ist kein Abbruchgrund.
bootout_service_account_domains() {
    local uid
    uid="$(id -u _praxiszeit)" || return 0
    launchctl bootout "user/${uid}" >/dev/null 2>&1 || true
    launchctl bootout "gui/${uid}" >/dev/null 2>&1 || true
}
stop_service_account_processes() {
    bootout_service_account_domains
    crontab -u _praxiszeit -r 2>/dev/null || true
    pkill -TERM -u _praxiszeit 2>/dev/null || true
    for _ in 1 2 3 4 5 6 7 8 9 10; do
        pgrep -u _praxiszeit >/dev/null 2>&1 || break
        sleep 1
    done
    # pkill sieht nur eine Momentaufnahme: ein Kind, das ein Prozess danach
    # noch forkt, ueberlebte. Deshalb KILL wiederholen, bis nichts mehr laeuft,
    # und abbrechen, solange noch etwas laeuft (Review SR-02).
    for _ in 1 2 3 4 5 6 7 8 9 10; do
        pgrep -u _praxiszeit >/dev/null 2>&1 || break
        pkill -KILL -u _praxiszeit 2>/dev/null || true
        sleep 1
    done
    bootout_service_account_domains
    assert_no_service_account_processes "vor den Dateischritten"
}
# $1 = Zeitpunkt (fuer die Meldung). Bricht ab, solange ein Prozess des
# Dienstkontos laeuft.
assert_no_service_account_processes() {
    if pgrep -u _praxiszeit >/dev/null 2>&1; then
        error "Sicherheitsabbruch: Prozesse des Dienstkontos _praxiszeit laufen weiter ($1):"
        pgrep -l -u _praxiszeit >&2 || true
        error "  Bitte beenden (sudo pkill -KILL -u _praxiszeit), eigene launchd-Jobs des"
        error "  Kontos pruefen (sudo launchctl print user/\$(id -u _praxiszeit)) und den"
        error "  Installer erneut starten."
        exit 1
    fi
}
if id -u _praxiszeit >/dev/null 2>&1; then
    stop_service_account_processes
fi

# --- Dateien kopieren ---

info "Kopiere Anwendungsdateien..."

# Installationsordner selbst: root:wheel 0755. Gehoerte er (wie bis 1.26.0) dem
# Dienstkonto, haette es bin/ oder app/ jederzeit umbenennen und ersetzen
# koennen. Nicht rekursiv: unter data/ etc. liegen Dateien des Dienstkontos.
mkdir -p "${INSTALL_DIR}"
chown root:wheel "${INSTALL_DIR}"
chmod 755 "${INSTALL_DIR}"

# Review SR-02: was das Dienstkonto bis 1.26.0 in seinem damaligen INSTALL_DIR
# angelegt hat (z. B. json.py, shlex/), bliebe sonst liegen — und INSTALL_DIR
# steht bei einem root-Aufruf `sudo .../python3 .../praxiszeit-server.py ...`
# (reset-admin-password bei laufender DB, docs/NATIVE-BETRIEB.md) als
# sys.path[0] VOR der Standardbibliothek. Daher nur die Positivliste behalten;
# alles andere wird beiseitegelegt (rename, folgt keinem Link; nichts wird
# geloescht) in einen root-eigenen Ordner .quarantaene-XXXXXX (0700, der Name
# ist kein gueltiger Modulname). Laeuft, nachdem kein Prozess des Dienstkontos
# mehr lebt und INSTALL_DIR root gehoert -> kein Wettlauf.
QUARANTINE_DIR=""
quarantine() {  # $1 = Pfad, $2 = Unterordner je Herkunft (keine Namenskollision)
    if [ -z "${QUARANTINE_DIR:-}" ]; then
        QUARANTINE_DIR="$(mktemp -d "${INSTALL_DIR}/.quarantaene-XXXXXX")"
        chmod 700 "${QUARANTINE_DIR}"
    fi
    mkdir -p "${QUARANTINE_DIR}/$2"
    warn "Sicherheitspruefung: beiseitegelegt $1 -> ${QUARANTINE_DIR}/$2/"
    mv "$1" "${QUARANTINE_DIR}/$2/"
}
# Review PR #590 (F02): am Ende noch einmal nennen, damit ein beiseitegelegter
# Eintrag (z. B. eine eigene Sicherung config.bak-* in INSTALL_DIR) auffindbar
# bleibt. Nur ein in DIESEM Lauf angelegter Ordner (QUARANTINE_DIR startet leer).
report_quarantine() {
    if [ -n "${QUARANTINE_DIR:-}" ]; then
        echo ""
        warn "Beiseitegelegt (Sicherheitspruefung, nichts geloescht): ${QUARANTINE_DIR}"
        echo "            Nur root lesbar. Inhalt pruefen (sudo ls -la \"${QUARANTINE_DIR}\"),"
        echo "            Benoetigtes zurueckholen; danach kann der Ordner weg."
    fi
}
quarantine_foreign_top_level() {
    # Erst vollstaendig auflisten, dann verschieben (die Quarantaene entsteht
    # sonst mitten in der Auflistung). bash 3.2 (macOS): kein mapfile.
    local entries=() e name
    while IFS= read -r -d '' e; do entries+=("$e"); done \
        < <(find "${INSTALL_DIR}" -mindepth 1 -maxdepth 1 -print0)
    for e in ${entries[@]+"${entries[@]}"}; do
        name="${e##*/}"
        case "$name" in
            # bin/app/praxiszeit-server.py werden unten ohnehin ersetzt;
            # data/config/logs prueft die Ordner-Schleife unten (Link -> Abbruch)
            bin|app|praxiszeit-server.py|data|config|logs|.DS_Store) continue ;;
            .quarantaene-*)
                # nur eine echte, root-eigene Quarantaene eines frueheren Laufs
                if [ -n "$(find "$e" -prune -type d -user root)" ]; then continue; fi ;;
        esac
        quarantine "$e" installordner
    done
}

quarantine_foreign_top_level

# Code spiegeln statt darueberkopieren: cp -R laesst eingeschleuste Dateien
# (z. B. eine .pth in site-packages) liegen. rm -rf folgt keinem Symlink, ein
# vom Dienstkonto angelegtes bin/ -> /irgendwo verschwindet als Link. Danach
# frisch aus dem Paket (cp -p: Zeitstempel bleiben, die von pip erzeugten .pyc
# passen weiter zu ihren Quellen). Kein rsync: openrsync (macOS 15+) kennt
# nicht alle Optionen von GNU rsync.
rm -rf "${INSTALL_DIR:?}/bin" "${INSTALL_DIR:?}/app" "${INSTALL_DIR:?}/praxiszeit-server.py"
cp -Rp "${SCRIPT_DIR}/bin" "${INSTALL_DIR}/bin"
cp -Rp "${SCRIPT_DIR}/app" "${INSTALL_DIR}/app"
cp -p "${SCRIPT_DIR}/praxiszeit-server.py" "${INSTALL_DIR}/"
chown -R root:wheel "${INSTALL_DIR}/bin" "${INSTALL_DIR}/app" "${INSTALL_DIR}/praxiszeit-server.py"
chmod -R go-w "${INSTALL_DIR}/bin" "${INSTALL_DIR}/app" "${INSTALL_DIR}/praxiszeit-server.py"

# Bytecode vorab (als root, mit dem Paket-Python, das nur uebersetzt und nichts
# aus INSTALL_DIR ausfuehrt): der Dienst darf in bin/ und app/ nicht schreiben,
# __pycache__ entstuende sonst nie (PYTHONDONTWRITEBYTECODE in der Plist haelt
# ihn davon ab, es zu versuchen). Fehler einzelner Dateien sind nicht fatal.
"$PYTHON" -I -m compileall -q "${INSTALL_DIR}/app" >/dev/null 2>&1 \
    || warn "Vorab-Uebersetzung (compileall) meldete Fehler — der Dienst laeuft trotzdem."

# Ordner des Dienstkontos: nur anlegen, was fehlt, und nie durch einen Link.
# Eltern zuerst, damit kein Pfad unterhalb eines Links geprueft wird.
for p in data data/db data/backups config config/ssl logs; do
    refuse_symlink "${INSTALL_DIR}/${p}"
    if [ ! -d "${INSTALL_DIR}/${p}" ]; then
        if [ -e "${INSTALL_DIR}/${p}" ]; then
            error "Sicherheitsabbruch: ${INSTALL_DIR}/${p} ist kein Ordner."
            exit 1
        fi
        mkdir "${INSTALL_DIR}/${p}"
        chown -h _praxiszeit:_praxiszeit "${INSTALL_DIR}/${p}"
        case "$p" in
            data/db|data/backups) chmod 700 "${INSTALL_DIR}/${p}" ;;
            *)                    chmod 750 "${INSTALL_DIR}/${p}" ;;
        esac
    fi
done
# Bestehende Ordner (die Ebene selbst) gehoeren dem Dienstkonto — nicht
# rekursiv, chown -h, und die Typpruefung (echter Ordner, kein Link/keine
# Datei) unmittelbar im selben find-Schritt.
for p in data data/db data/backups config config/ssl logs; do
    find "${INSTALL_DIR}/${p}" -prune -type d -exec chown -h _praxiszeit:_praxiszeit {} +
done

# S3-12-Nachzug fuer Bestandsinstallationen (Gruppe staff -> _praxiszeit), ohne
# chown -R: das folgte als root Hardlinks, die das Dienstkonto auf fremde
# Dateien setzt (macOS hat kein fs.protected_hardlinks) — ein Hardlink auf
# /etc/sudoers haette so dem Dienstkonto gehoert. Angefasst wird nur, was dem
# Dienstkonto ohnehin gehoert (eine Gruppenaenderung an der eigenen Datei
# verschafft ihm nichts), nie ein Symlink (-h), nie ueber Dateisystemgrenzen.
for d in "${INSTALL_DIR}/data" "${INSTALL_DIR}/logs" "${INSTALL_DIR}/config"; do
    find "$d" -xdev ! -type l -user _praxiszeit ! -group _praxiszeit \( -type d -o -links 1 \) -exec chgrp -h _praxiszeit {} +
done

# Review SR-02: ein root-Aufruf von praxiszeit-server.py legt logs/praxiszeit.log
# beim Rotieren (oder wenn sie fehlt) als root an; der Dienst stirbt dann schon
# beim Import am RotatingFileHandler (PermissionError, launchd-Neustartschleife).
# Frueher reparierte das `chown -R` jedes Updates das. Jetzt beiseitelegen
# statt chown: eine root-eigene Datei im Ordner des Dienstkontos kann ein
# Hardlink auf eine Systemdatei sein, rename veraendert deren Inode nicht.
quarantine_root_owned_logs() {
    local entries=() e
    while IFS= read -r -d '' e; do entries+=("$e"); done \
        < <(find "${INSTALL_DIR}/logs" -mindepth 1 -maxdepth 1 -user root -print0)
    for e in ${entries[@]+"${entries[@]}"}; do
        quarantine "$e" logs
    done
}

quarantine_root_owned_logs

# --- Konfiguration schreiben ---

# TOML-Werte escapen: Praxis-Name, E-Mail und Passwort sind freie Nutzereingaben.
# Ein " oder \ darin wuerde die praxiszeit.conf syntaktisch zerstoeren
# (load_config()->tomllib->TOMLDecodeError -> launchd startet dank KeepAlive=true
# in eine Restart-Schleife) oder zusaetzliche TOML-Keys injizieren. tomllib
# entschluesselt \" / \\ beim Lesen zurueck -> Passwort/Name round-trippen
# korrekt. Paritaet zum Linux-Installer (install.sh:419).
toml_escape() { local s="$1"; s="${s//\\/\\\\}"; s="${s//\"/\\\"}"; printf '%s' "$s"; }

if [ -f "${INSTALL_DIR}/config/praxiszeit.conf" ] && [ ! -L "${INSTALL_DIR}/config/praxiszeit.conf" ]; then
    # Reinstall/Update: bestehende Konfiguration NICHT ueberschreiben. Ein neu
    # generierter secret_key wuerde sonst alle Sessions ungueltig machen UND alle
    # verschluesselten TOTP-Secrets (Migration 050) unentschluesselbar -> jeder
    # 2FA-Nutzer ausgesperrt. port/retention/Admin-Passwort bleiben so erhalten.
    info "Bestehende config/praxiszeit.conf erkannt -> wird beibehalten (Reinstall/Update)."
    # chmod folgt Symlinks und trifft Hardlinks: nur eine regulaere Datei mit
    # genau einem Link einschraenken (SR-02).
    find "${INSTALL_DIR}/config/praxiszeit.conf" -prune -type f -links 1 -exec chmod -h 600 {} +
else
    # Ein Link (auch tot oder auf einen Ordner) oder ein Ordner an dieser Stelle
    # stammt nicht vom Installer: mv wuerde in einen Ordner HINEIN verschieben.
    refuse_symlink "${INSTALL_DIR}/config/praxiszeit.conf"
    if [ -e "${INSTALL_DIR}/config/praxiszeit.conf" ]; then
        error "Sicherheitsabbruch: ${INSTALL_DIR}/config/praxiszeit.conf ist keine regulaere Datei."
        exit 1
    fi
    info "Schreibe Konfiguration..."
    # SR-02: 128 Hex-Zeichen wie frueher secrets.token_hex(64), aber ohne einen
    # Python-Interpreter als root (frueher der aus INSTALL_DIR).
    SECRET_KEY="$(openssl rand -hex 64)"
    PRACTICE_NAME_ESC=$(toml_escape "$PRACTICE_NAME")
    ADMIN_EMAIL_ESC=$(toml_escape "$ADMIN_EMAIL")
    ADMIN_PASSWORD_ESC=$(toml_escape "$ADMIN_PASSWORD")
    # S1 (Audit 2026-07-31, DSGVO Art. 32; Paritaet zu install.sh): die Datei
    # enthaelt das Admin-Passwort und den secret_key; umask 077 erzwingt 0600
    # schon beim Anlegen. SR-02: geschrieben wird in eine Temp-Datei im
    # root-eigenen INSTALL_DIR und per rename (mv, gleiches Dateisystem) an ihren
    # Platz gebracht — rename ersetzt einen (auch toten) Symlink des
    # Dienstkontos, statt ihm wie `cat >` zu folgen.
    CONF_TMP="$(mktemp "${INSTALL_DIR}/.praxiszeit.conf.XXXXXX")"  # mktemp: 0600
    (
    umask 077
    cat > "${CONF_TMP}" << CONFEOF
[server]
port = ${PORT}
ssl_cert = ""
ssl_key = ""

[database]
data_dir = "data/db"
superuser = "praxiszeit"
app_user = "praxiszeit_app"

[practice]
name = "${PRACTICE_NAME_ESC}"
holiday_state = "Bayern"

[admin]
username = "admin"
email = "${ADMIN_EMAIL_ESC}"
password = "${ADMIN_PASSWORD_ESC}"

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
    )
    chmod 600 "${CONF_TMP}"
    # Der Dienst schreibt in die conf (reset-admin-password, secret_key) -> gehoert ihm.
    chown -h _praxiszeit:_praxiszeit "${CONF_TMP}"
    mv -f "${CONF_TMP}" "${INSTALL_DIR}/config/praxiszeit.conf"
    CONF_TMP=""
    unset SECRET_KEY
fi

# Passwort nicht laenger als noetig im Shell-Environment des Installers halten
# (Paritaet zu install.sh:476-479 — auf macOS gibt es kein /proc/self/environ,
# aber dieselbe Hygiene: kein Klartext-Passwort mehr in der Prozessumgebung,
# nachdem es escaped in der 0600-conf steht).
unset ADMIN_PASSWORD ADMIN_PASSWORD2 ADMIN_PASSWORD_ESC

# --- launchd-Protokolle ---

# SR-02: launchd oeffnet StandardOutPath/StandardErrorPath bei jedem (Neu-)Start
# selbst. Lagen die Dateien in logs/ (dem Dienstkonto beschreibbar), haette es
# sie durch einen Symlink ersetzen koennen. Daher ein root-eigener Ordner; die
# Dateien darin legt der Installer an und gibt sie dem Dienstkonto (0600).
LAUNCHD_LOG_DIR="/Library/Logs/PraxisZeit"
refuse_symlink "${LAUNCHD_LOG_DIR}"
mkdir -p "${LAUNCHD_LOG_DIR}"
chown root:wheel "${LAUNCHD_LOG_DIR}"
chmod 755 "${LAUNCHD_LOG_DIR}"
for f in stdout.log stderr.log backup.log; do
    refuse_symlink "${LAUNCHD_LOG_DIR}/${f}"
    if [ ! -f "${LAUNCHD_LOG_DIR}/${f}" ]; then
        ( umask 077; : > "${LAUNCHD_LOG_DIR}/${f}" )
    fi
    chown -h _praxiszeit:_praxiszeit "${LAUNCHD_LOG_DIR}/${f}"
    chmod 600 "${LAUNCHD_LOG_DIR}/${f}"
done

# Review PR #590 (F05): die pfadbasierten root-Schritte (Gruppen-Migration,
# chmod der conf, Quarantaene, launchd-Protokolle) sind nur sicher, solange
# kein Prozess des Dienstkontos Eintraege austauschen kann. Lief zwischendurch
# doch wieder einer (z. B. ein neu gestarteter launchd-Job), hier abbrechen —
# bevor der Dienst neu startet und Nachweise verwischt.
assert_no_service_account_processes 'nach den Dateischritten'

# --- launchd Service ---

info "Installiere launchd Service..."
cat > /Library/LaunchDaemons/de.praxiszeit.server.plist << PLISTEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>de.praxiszeit.server</string>
    <key>ProgramArguments</key>
    <array>
        <string>${INSTALL_DIR}/bin/python/bin/python3</string>
        <string>${INSTALL_DIR}/praxiszeit-server.py</string>
        <string>start</string>
    </array>
    <key>WorkingDirectory</key>
    <string>${INSTALL_DIR}</string>
    <key>UserName</key>
    <string>_praxiszeit</string>
    <key>GroupName</key>
    <string>_praxiszeit</string>
    <!-- S3-12: umask 077 (dezimal 63) - launchd legt stdout.log/stderr.log sonst 0644 an -->
    <key>Umask</key>
    <integer>63</integer>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>${LAUNCHD_LOG_DIR}/stdout.log</string>
    <key>StandardErrorPath</key>
    <string>${LAUNCHD_LOG_DIR}/stderr.log</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PYTHONUNBUFFERED</key>
        <string>1</string>
        <!-- SR-02: bin/ und app/ gehoeren root; Bytecode legt der Installer an -->
        <key>PYTHONDONTWRITEBYTECODE</key>
        <string>1</string>
    </dict>
</dict>
</plist>
PLISTEOF

# #423: Unload-vor-Load macht den Aufruf idempotent — beim Update ist der
# Daemon durch den Stop oben bereits entladen (No-Op), bei einer Erstinstallation
# ist ohnehin nichts geladen (No-Op); ohne das wuerde ein Update auf ein bereits
# geladenes Plist mit "Load failed: 5" abbrechen, BEVOR die Erfolgsmeldung kommt
# UND ohne dass der neue Code je aktiv wird (Kernbefund der #422-Review).
launchctl unload /Library/LaunchDaemons/de.praxiszeit.server.plist 2>/dev/null || true
launchctl load /Library/LaunchDaemons/de.praxiszeit.server.plist
# Ab hier laeuft der Dienst wieder — der Trap oben muss bei einem spaeteren
# Fehler (Backup-Plist, Abschlussausgabe) nicht mehr eingreifen.
SERVICE_WAS_RUNNING=0

info "Richte taegliches Backup ein (launchd, 03:00)..."
cat > /Library/LaunchDaemons/de.praxiszeit.backup.plist << BKPLISTEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>de.praxiszeit.backup</string>
    <key>ProgramArguments</key>
    <array>
        <string>${INSTALL_DIR}/bin/python/bin/python3</string>
        <string>${INSTALL_DIR}/praxiszeit-server.py</string>
        <string>backup</string>
    </array>
    <key>WorkingDirectory</key>
    <string>${INSTALL_DIR}</string>
    <key>UserName</key>
    <string>_praxiszeit</string>
    <key>GroupName</key>
    <string>_praxiszeit</string>
    <key>Umask</key>
    <integer>63</integer>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key><integer>3</integer>
        <key>Minute</key><integer>0</integer>
    </dict>
    <key>StandardOutPath</key>
    <string>${LAUNCHD_LOG_DIR}/backup.log</string>
    <key>StandardErrorPath</key>
    <string>${LAUNCHD_LOG_DIR}/backup.log</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PYTHONDONTWRITEBYTECODE</key>
        <string>1</string>
    </dict>
</dict>
</plist>
BKPLISTEOF

launchctl unload /Library/LaunchDaemons/de.praxiszeit.backup.plist 2>/dev/null || true
launchctl load /Library/LaunchDaemons/de.praxiszeit.backup.plist
BACKUP_WAS_LOADED=0

# --- Fertig ---

echo ""
echo "=============================================="
if [ "$UPDATE_MODE" = "1" ]; then
    echo -e "  ${GREEN}PraxisZeit aktualisiert!${NC}"
else
    echo -e "  ${GREEN}PraxisZeit installiert!${NC}"
fi
echo "=============================================="
echo ""
echo "  URL:      http://localhost:${PORT}"
echo "  Login:    admin / (Ihr Passwort)"
if [ "$UPDATE_MODE" = "1" ]; then
    echo "            Konfiguration und Zugangsdaten sind unveraendert geblieben."
fi
echo ""
echo "  Starten:  sudo launchctl load /Library/LaunchDaemons/de.praxiszeit.server.plist"
echo "  Stoppen:  sudo launchctl unload /Library/LaunchDaemons/de.praxiszeit.server.plist"
echo "  Logs:     ${INSTALL_DIR}/logs/"
echo "            launchd-Ausgaben: ${LAUNCHD_LOG_DIR}/"
echo ""
report_quarantine
