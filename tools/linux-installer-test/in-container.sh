#!/bin/bash
# Laeuft IM Wegwerf-Container (siehe run.sh). Nie auf einem echten Host starten:
# legt Stubs fuer systemctl/curl/apt-get nach /usr/local/bin und schreibt nach
# /opt/praxiszeit, /etc und /usr/local.
set -uo pipefail
[ -f /.dockerenv ] || { echo "nur im Container (run.sh) ausfuehren" >&2; exit 2; }

FAILS=0
pass() { echo "PASS: $*"; }
fail() { echo "FAIL: $*"; FAILS=$((FAILS + 1)); }
check() { local what="$1"; shift; if "$@"; then pass "$what"; else fail "$what"; fi; }
owner() { stat -c %U:%G "$1"; }
I=/opt/praxiszeit

# openssl (SECRET_KEY, Zertifikat) und sudo (Rueckfall des Installers, aeltere
# Fassungen) fehlen im Basis-Image.
DEBIAN_FRONTEND=noninteractive apt-get update -qq >/dev/null \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq openssl sudo >/dev/null \
    || { echo "apt-get install openssl sudo fehlgeschlagen" >&2; exit 2; }

# --- Stubs: kein systemd, kein Netz im Container ----------------------------
mkdir -p /usr/local/bin
cat > /usr/local/bin/systemctl <<'STUB'
#!/bin/sh
state=/tmp/svc-state
case "$1" in
    is-active) [ "$(cat "$state" 2>/dev/null)" = active ] ;;
    stop) echo inactive > "$state" ;;
    start) echo active > "$state" ;;
    *) exit 0 ;;
esac
STUB
printf '#!/bin/sh\necho "{\\"status\\":\\"healthy\\"}"\n' > /usr/local/bin/curl
printf '#!/bin/sh\nexit 0\n' > /usr/local/bin/apt-get
chmod 755 /usr/local/bin/systemctl /usr/local/bin/curl /usr/local/bin/apt-get

# --- Paket aus Attrappen ----------------------------------------------------
PKG=/tmp/pkg
mkdir -p "$PKG/bin/python/bin" "$PKG/bin/postgresql/bin" "$PKG/bin/postgresql/lib" "$PKG/app/backend/app"
sed 's/@@VERSION@@/0.0.0-test/' /test/install.sh > "$PKG/install.sh"
printf '#!/bin/sh\necho "postgres (PostgreSQL) 18.6"\n' > "$PKG/bin/postgresql/bin/postgres"
printf '#!/bin/sh\necho "neues Paket-Python"\n' > "$PKG/bin/python/bin/python3"
: > "$PKG/bin/postgresql/lib/libxml2.so.2"
# Symlinks im Paket (wie die echten PG-/Python-Libs) muessen Links bleiben (F04)
ln -s libxml2.so.2 "$PKG/bin/postgresql/lib/libxml2.so"
echo "# neu" > "$PKG/app/backend/app/main.py"
echo "# neu" > "$PKG/praxiszeit-server.py"
chmod 755 "$PKG/install.sh" "$PKG/bin/postgresql/bin/postgres" "$PKG/bin/python/bin/python3"

run_installer() {  # $1 = Antwortdatei, Ausgabe nach /tmp/out.txt
    timeout 180 bash "$PKG/install.sh" < "$1" > /tmp/out.txt 2>&1
    local rc=$?
    sed 's/^/    | /' /tmp/out.txt | tail -25
    return $rc
}

# Wie run_installer, aber stdout/stderr des Installers an einem Terminal (pty
# ueber script(1)) — wie ein Betreiber in der SSH-Sitzung.
run_installer_tty() {
    script -qec "timeout 180 bash $PKG/install.sh < $1" /dev/null > /tmp/out.txt 2>&1
    local rc=$?
    sed 's/^/    | /' /tmp/out.txt | tail -25
    return $rc
}

# Alt-Installation wie bis 1.26.0: alles gehoert dem Dienstkonto, PG16-Daten,
# alte PG-Binaries (Stubs) in bin/, Dienst laeuft.
make_legacy() {
    rm -rf "$I"
    id praxiszeit >/dev/null 2>&1 || useradd --system --home-dir "$I" --shell /usr/sbin/nologin praxiszeit
    mkdir -p "$I"/{bin/postgresql/bin,bin/postgresql/lib,bin/python/bin,app/backend,data/db,data/backups,config/ssl,logs}
    printf '[server]\nport = 8080\n# ssl_cert = ""\n\n[practice]\nname = "Praxis Petra Schulz"\n' > "$I/config/praxiszeit.conf"
    printf 'SUPERUSER_PASSWORD=pw:mit\\zeichen\n' > "$I/config/.db-credentials"
    echo 16 > "$I/data/db/PG_VERSION"
    cat > "$I/bin/postgresql/bin/pg_ctl" <<'STUB'
#!/bin/sh
echo "pg_ctl als $(id -un): $*" >> /tmp/pgcalls.txt
# SR-01-Review: steuerndes Terminal (Feld tty_nr in /proc/<pid>/stat, 0 = keins)
# und Terminal-Deskriptoren des Kindes festhalten (TIOCSTI-Weg).
read -r st < /proc/$$/stat
set -- ${st##*) }
echo "pg_ctl-tty tty_nr=$5 fd0=$([ -t 0 ] && echo tty || echo -) fd1=$([ -t 1 ] && echo tty || echo -) fd2=$([ -t 2 ] && echo tty || echo -)" >> /tmp/pgcalls.txt
STUB
    cat > "$I/bin/postgresql/bin/pg_dump" <<'STUB'
#!/bin/sh
echo "pg_dump als $(id -un), PGPASSFILE=$PGPASSFILE" >> /tmp/pgcalls.txt
cat "$PGPASSFILE" >> /tmp/pgcalls.txt
head -c 6000 /dev/urandom | base64
STUB
    chmod 755 "$I/bin/postgresql/bin/pg_ctl" "$I/bin/postgresql/bin/pg_dump"
    echo "# alt" > "$I/praxiszeit-server.py"
    chown -R praxiszeit:praxiszeit "$I"
    echo active > /tmp/svc-state
    rm -f /tmp/pgcalls.txt
}

printf '\nJ\n' > /tmp/answers-update.txt

# --- Szenario 1: Erstinstallation --------------------------------------------
echo "=== Szenario 1: Erstinstallation"
rm -rf "$I"; echo inactive > /tmp/svc-state
printf '\nPraxis Petra Schulz\n2\nadmin\nadmin@example.invalid\nTestPasswort2026!\nTestPasswort2026!\n8080\nn\nJ\n' > /tmp/answers-fresh.txt
run_installer /tmp/answers-fresh.txt; rc=$?
check "Erstinstallation endet mit 0 (rc=$rc)" [ "$rc" = 0 ]
check "Wurzel root:root 755" [ "$(owner $I) $(stat -c %a $I)" = "root:root 755" ]
for p in bin app bin/python/bin/python3 app/backend/app/main.py praxiszeit-server.py; do
    check "$p gehoert root" [ "$(owner "$I/$p")" = "root:root" ]
done
for p in data logs config data/db data/backups config/ssl config/praxiszeit.conf; do
    check "$p gehoert praxiszeit" [ "$(owner "$I/$p")" = "praxiszeit:praxiszeit" ]
done
check "praxiszeit.conf 600" [ "$(stat -c %a $I/config/praxiszeit.conf)" = 600 ]
check "data/logs 750" [ "$(stat -c %a $I/data) $(stat -c %a $I/logs)" = "750 750" ]
check "keine Staging-Reste" [ -z "$(ls -A $I | grep '^\.')" ]
check "Paket-Symlink bleibt Link" [ "$(readlink "$I/bin/postgresql/lib/libxml2.so")" = libxml2.so.2 ]
check "keine Quarantaene-Meldung ohne Quarantaene" sh -c '! grep -q "Beiseitegelegte Dateien" /tmp/out.txt'

# --- Szenario 2: Update, Dienstkonto hat data/backups -> /etc/... gelegt -------
echo "=== Szenario 2: Update mit Symlink data/backups -> /etc/pz-canary-dir"
make_legacy
rm -rf /etc/pz-canary-dir; mkdir -m 755 /etc/pz-canary-dir
rm -rf "$I/data/backups"
runuser -u praxiszeit -- ln -s /etc/pz-canary-dir "$I/data/backups"
run_installer /tmp/answers-update.txt; rc=$?
check "Installer bricht ab (rc=$rc)" [ "$rc" != 0 ]
check "Meldung nennt den Link" grep -q "Sicherheitsabbruch: $I/data/backups" /tmp/out.txt
check "/etc/pz-canary-dir gehoert weiter root" [ "$(owner /etc/pz-canary-dir)" = "root:root" ]
check "/etc/pz-canary-dir ist leer" [ -z "$(ls -A /etc/pz-canary-dir)" ]
check "kein Dump/Upgrade begonnen" [ ! -e /tmp/pgcalls.txt ]
check "Dienst laeuft weiter" [ "$(cat /tmp/svc-state)" = active ]

# --- Szenario 3: Update mit PG-Upgrade, bin/python -> /usr/local/pz-canary ----
echo "=== Szenario 3: Update (PG 16 -> 18) mit Symlink bin/python -> /usr/local/pz-canary"
make_legacy
rm -rf /usr/local/pz-canary; mkdir -m 755 /usr/local/pz-canary; echo original > /usr/local/pz-canary/datei
rm -rf "$I/bin/python"
runuser -u praxiszeit -- ln -s /usr/local/pz-canary "$I/bin/python"
# Altlast in der (bis 1.26.0 dienstkonto-eigenen) Wurzel: waere bei einem
# root-Aufruf sys.path[0] -> muss beiseitegelegt werden
runuser -u praxiszeit -- sh -c "echo 'raise SystemExit(99)' > '$I/json.py'"
# SSL aktiv, Zertifikat fehlt -> der Update-Lauf erzeugt es (als Dienstkonto)
sed -i 's|^# ssl_cert = ""|ssl_cert = "config/ssl/cert.pem"|' "$I/config/praxiszeit.conf"
run_installer_tty /tmp/answers-update.txt; rc=$?
check "Update endet mit 0 (rc=$rc)" [ "$rc" = 0 ]
check "Altlast json.py nicht mehr in der Wurzel" [ ! -e "$I/json.py" ]
check "Altlast in root-eigener Quarantaene 700" \
    [ "$(stat -c '%U %a' "$I"/.quarantaene-*)" = "root 700" ]
check "Altlast liegt unveraendert in der Quarantaene" \
    [ -f "$(echo "$I"/.quarantaene-*/installordner/json.py)" ]
check "Installer lief an einem Terminal" grep -q "^pg_ctl-tty" /tmp/pgcalls.txt
check "alte PG-Binaries ohne steuerndes Terminal und ohne Terminal-FDs" \
    sh -c '! grep "^pg_ctl-tty" /tmp/pgcalls.txt | grep -qv "tty_nr=0 fd0=- fd1=- fd2=-"'
grep "^pg_ctl-tty" /tmp/pgcalls.txt | sed 's/^/    | /' 
check "Linkziel unangetastet" [ "$(ls -A /usr/local/pz-canary)" = "datei" ]
check "Linkziel gehoert root" [ "$(owner /usr/local/pz-canary)" = "root:root" ]
check "bin/python ist jetzt ein echtes Verzeichnis" [ ! -L "$I/bin/python" ]
check "bin/python3 aus dem Paket" grep -q "neues Paket-Python" "$I/bin/python/bin/python3"
check "Wurzel, bin, app, praxiszeit-server.py gehoeren root" \
    [ "$(owner $I) $(owner $I/bin) $(owner $I/app) $(owner $I/praxiszeit-server.py)" = "root:root root:root root:root root:root" ]
check "alte PG-Binaries ersetzt (nicht gemischt)" [ ! -e "$I/bin/postgresql/bin/pg_ctl" ]
check "pg_ctl/pg_dump liefen als Dienstkonto" \
    sh -c '! grep -E "^pg_(ctl|dump) als " /tmp/pgcalls.txt | grep -qv " als praxiszeit"'
check "Passwortdatei mit maskiertem Passwort" grep -qF '*:*:*:praxiszeit:pw\:mit\\zeichen' /tmp/pgcalls.txt
check "Passwortdatei wieder entfernt" [ ! -e "$I/data/run/.pgpass-upgrade" ]
marker="$I/data/.pg-upgrade-restore"
check "Upgrade-Marker gehoert praxiszeit" [ "$(owner "$marker")" = "praxiszeit:praxiszeit" ]
dump=$(cat "$marker" 2>/dev/null)
check "Dump gehoert praxiszeit, 600" [ "$(owner "$dump") $(stat -c %a "$dump")" = "praxiszeit:praxiszeit 600" ]
check "alter Cluster beiseitegelegt" sh -c "ls -d $I/data/db.pg16-* >/dev/null"
check "SSL-Schluessel als Dienstkonto erzeugt, 600" \
    [ "$(owner $I/config/ssl/key.pem) $(stat -c %a $I/config/ssl/key.pem)" = "praxiszeit:praxiszeit 600" ]
check "Dienst wieder gestartet" [ "$(cat /tmp/svc-state)" = active ]

# --- Szenario 4: Update, root-eigene logs/praxiszeit.log + Stage-Rest ----------
echo "=== Szenario 4: Update mit root-eigener logs/praxiszeit.log, Stage-Rest, SELinux-Stubs"
make_legacy
echo "von root rotiert" > "$I/logs/praxiszeit.log"     # root:root 0644
runuser -u praxiszeit -- sh -c "echo dienst > '$I/logs/praxiszeit.log.1'"
mkdir -p "$I/.bin.new.AbC123/python"; echo rest > "$I/.bin.new.AbC123/python/x"   # root-eigen
# SELinux "aktiv": restorecon muss nach dem Tausch auf bin/app/praxiszeit-server.py laufen
printf '#!/bin/sh
exit 0
' > /usr/local/bin/selinuxenabled
printf '#!/bin/sh
echo "restorecon $*" >> /tmp/restorecon.txt
' > /usr/local/bin/restorecon
chmod 755 /usr/local/bin/selinuxenabled /usr/local/bin/restorecon; rm -f /tmp/restorecon.txt
run_installer /tmp/answers-update.txt; rc=$?
rm -f /usr/local/bin/selinuxenabled /usr/local/bin/restorecon
check "Update endet mit 0 (rc=$rc)" [ "$rc" = 0 ]
check "root-eigene praxiszeit.log nicht mehr in logs/" [ ! -e "$I/logs/praxiszeit.log" ]
check "Dienstkonto-Log bleibt in logs/" [ "$(owner "$I/logs/praxiszeit.log.1")" = "praxiszeit:praxiszeit" ]
check "logs/ selbst bleibt, gehoert praxiszeit" [ "$(owner "$I/logs")" = "praxiszeit:praxiszeit" ]
check "root-eigene praxiszeit.log liegt unveraendert in der Quarantaene" \
    grep -q "von root rotiert" "$(echo "$I"/.quarantaene-*/logs/praxiszeit.log)"
check "Stage-Rest geloescht, nicht in der Quarantaene" \
    sh -c "[ ! -e '$I/.bin.new.AbC123' ] && ! ls -d '$I'/.quarantaene-*/installordner/.bin.new.* >/dev/null 2>&1"
check "keine weiteren Punkt-Eintraege ausser der Quarantaene" \
    [ -z "$(ls -A $I | grep '^\.' | grep -v '^\.quarantaene-')" ]
check "Abschluss nennt den Quarantaene-Ordner" \
    sh -c "grep -A6 'Beiseitegelegte Dateien' /tmp/out.txt | grep -qF \"\$(echo $I/.quarantaene-*)\""
check "restorecon auf bin, app, praxiszeit-server.py" \
    grep -qx "restorecon -RF $I/bin $I/app $I/praxiszeit-server.py" /tmp/restorecon.txt
check "Paket-Symlink bleibt Link" [ -L "$I/bin/postgresql/lib/libxml2.so" ]
check "Dienst wieder gestartet" [ "$(cat /tmp/svc-state)" = active ]

# --- Szenario 5: Paket im Installationsverzeichnis entpackt ---------------------
echo "=== Szenario 5: Paket unter $I -> Abbruch vor Quarantaene und Dienststopp"
make_legacy
runuser -u praxiszeit -- sh -c "echo x > '$I/json.py'"
cp -a "$PKG" "$I/praxiszeit-neu"
timeout 180 bash "$I/praxiszeit-neu/install.sh" < /tmp/answers-update.txt > /tmp/out.txt 2>&1; rc=$?
sed 's/^/    | /' /tmp/out.txt | tail -8
check "Installer bricht ab (rc=$rc)" [ "$rc" != 0 ]
check "Meldung: ausserhalb entpacken" grep -q "ausserhalb des Installationsverzeichnisses" /tmp/out.txt
check "Dienst wurde nicht gestoppt" [ "$(cat /tmp/svc-state)" = active ]
check "Paket nicht in die Quarantaene verschoben" [ -f "$I/praxiszeit-neu/install.sh" ]
check "keine Quarantaene angelegt" sh -c "! ls -d $I/.quarantaene-* >/dev/null 2>&1"
check "Wurzel unveraendert (gehoert weiter praxiszeit)" [ "$(owner $I)" = "praxiszeit:praxiszeit" ]
check "kein Dump/Upgrade begonnen" [ ! -e /tmp/pgcalls.txt ]

echo ""
if [ "$FAILS" = 0 ]; then echo "ALLE PRUEFUNGEN BESTANDEN"; else echo "${FAILS} PRUEFUNG(EN) FEHLGESCHLAGEN"; fi
exit $([ "$FAILS" = 0 ] && echo 0 || echo 1)
