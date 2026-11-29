#!/bin/bash
# SR-01 (Security-Audit 2026-11-28): faehrt installer/linux/install.sh in einem
# Wegwerf-Container (debian:bookworm, kein systemd) mit Stubs fuer systemctl,
# curl und apt-get und einem Paket aus Attrappen (bin/, app/, Python-/PG-Stubs).
#
#   bash tools/linux-installer-test/run.sh [<install.sh>]
#
# Szenarien (in-container.sh):
#   1 Erstinstallation: Wurzel/bin/app root, data/logs/config Dienstkonto.
#   2 Update einer Alt-Installation (alles praxiszeit, PG-Major-Upgrade steht an),
#     Dienstkonto hat data/backups -> /etc/pz-canary-dir gelegt:
#     Abbruch mit Meldung, Zielverzeichnis bleibt root.
#   3 Update ohne Link in data/, aber mit bin/python -> /usr/local/pz-canary:
#     PG-Upgrade-Zweig laeuft durch (alles als Dienstkonto), bin/ wird ersetzt,
#     das Linkziel bleibt unangetastet.
#     Der Lauf haengt an einem Terminal (script); die alten PG-Binaries laufen
#     ohne steuerndes Terminal und ohne Terminal-FDs (TIOCSTI, SR-01-Review).
#   4 Update mit root-eigener logs/praxiszeit.log (frueherer root-Aufruf) und
#     root-eigenem Stage-Rest .bin.new.*: das Log landet in der Quarantaene (nie
#     chown), der Stage-Rest wird geloescht, der Abschluss nennt den
#     Quarantaene-Ordner; mit SELinux-Stubs laeuft restorecon auf bin/app/
#     praxiszeit-server.py (PR #590 Review F02/F03/F04/F15).
#   5 Paket unter /opt/praxiszeit entpackt: Abbruch vor Quarantaene und
#     Dienststopp (F06).
# Ohne Argument wird das Skript aus dem Repo geprueft; mit dem Pfad einer
# aelteren Fassung (z. B. `git show v1.26.0:installer/linux/install.sh > /tmp/old.sh`)
# zeigt Szenario 2 den alten Fehler (Exit != 0 des Testlaufs).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "${HERE}/../.." && pwd)"
INSTALLER="$(readlink -f "${1:-${REPO}/installer/linux/install.sh}")"
exec docker run --rm \
    -v "${HERE}/in-container.sh":/test/in-container.sh:ro \
    -v "${INSTALLER}":/test/install.sh:ro \
    debian:bookworm bash /test/in-container.sh
