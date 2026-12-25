# PraxisZeit Native Installation (ohne Docker)

Anleitung zur Installation von PraxisZeit als Einzelinstanz auf einem Server ohne Docker.
Alle Pakete enthalten Python und PostgreSQL — keine Voraussetzungen noetig.

> **Docker bevorzugt?** Wer lieber mit Docker Compose deployt, nutzt nicht diese
> Native-Pakete, sondern das Docker-Bundle bzw. den Quellcode — siehe
> [INSTALL-DOCKER.md](INSTALL-DOCKER.md).

## Unterstuetzte Plattformen

| Plattform | Architektur | Paket | Groesse |
|-----------|-------------|-------|---------|
| Linux | x86_64 | `praxiszeit-X.Y.Z-linux-x64.tar.gz` | ~200 MB |
| Windows | x86_64 | `praxiszeit-X.Y.Z-windows-x64.zip` | ~400 MB |
| macOS | Intel x86_64 | `praxiszeit-X.Y.Z-macos-x64.tar.gz` | ~360 MB |
| macOS | Apple Silicon (M1-M4) | `praxiszeit-X.Y.Z-macos-arm64.tar.gz` | ~360 MB |

> **macOS Intel (x86_64):** Die Bibliotheken `cryptography` und `bcrypt` liefern
> für Intel-Macs keine fertigen Pakete mehr (cryptography seit 49.0, bcrypt seit
> 5.1). Das Intel-Paket installiert deshalb die letzten passenden Versionen
> (cryptography 48.0.1, bcrypt 5.0.0); alle anderen Plattformen nutzen die
> laufende Linie. Für diese ältere cryptography-Linie erscheinen **keine künftigen
> Korrekturen** mehr (auch nicht für das darin enthaltene OpenSSL). Die drei
> bekannten Meldungen zu 48.0.1 betreffen Funktionen, die PraxisZeit nicht nutzt
> (PKCS#7-Entschlüsselung, X.509-Zertifikatsprüfung). Für neue Installationen
> Apple Silicon, Linux oder Windows bevorzugen. Die Pakete 1.23.0 bis 1.28.2 ließen
> sich auf Intel-Macs nicht installieren (Abbruch beim Schritt
> „Python-Abhängigkeiten“); ab der nächsten Version geht es wieder.

---

## Linux-Installation

```bash
# 1. Herunterladen + entpacken
#    Das Tarball entpackt FLACH (kein Top-Level-Ordner) — daher zuerst einen
#    Zielordner anlegen und mit -C dorthin entpacken:
mkdir -p praxiszeit-X.Y.Z
tar xzf praxiszeit-X.Y.Z-linux-x64.tar.gz -C praxiszeit-X.Y.Z
cd praxiszeit-X.Y.Z

# 2. Installer starten (als root)
sudo ./install.sh
```

> **Hinweis Port 443 / privilegierte Ports:** Der Dienst laeuft als
> non-root-Benutzer. Der Installer vergibt fuer Ports < 1024 automatisch
> `CAP_NET_BIND_SERVICE` in der systemd-Unit — ein Bind auf 443 funktioniert
> damit ohne root. (Aeltere Versionen scheiterten hier mit `permission denied`.)

Der Installer fragt interaktiv nach Praxis-Name, Admin-Zugangsdaten und Port.

Nach der Installation:
```bash
sudo systemctl start praxiszeit      # Starten
sudo systemctl stop praxiszeit       # Stoppen
sudo systemctl status praxiszeit     # Status
journalctl -u praxiszeit -f          # Live-Logs
```

**Standardpfad:** `/opt/praxiszeit/`

---

## Windows-Installation

```
1. praxiszeit-X.Y.Z-windows-x64.zip entpacken nach C:\PraxisZeit\
   - Ziel muss ein neuer oder leerer Ordner sein

2. setup.bat als Administrator ausfuehren
   - Schraenkt die Zugriffsrechte des Ordners ein und gleicht ihn mit dem
     Paketinhalt ab (fremde Dateien sperren das Setup, siehe Fehlerbehebung)
   - Installiert PostgreSQL (silent, kein GUI)
   - Prueft die mitgelieferten Python-Abhaengigkeiten (kein Internet noetig)

3. config\praxiszeit.conf anpassen (setup.bat hat sie aus der Vorlage angelegt)
   - Praxis-Name, Bundesland, Admin-Email, Admin-Passwort

4. install-service.bat als Administrator ausfuehren
   - Registriert Windows-Dienst "PraxisZeit"
   - Oeffnet Port 443 in der Firewall (anderer Port: Regel selbst anlegen)

5. net start PraxisZeit
```

Service-Verwaltung (Eingabeaufforderung **als Administrator** — `data\` und
`logs\` sind nur für SYSTEM, Administratoren und den Dienst lesbar):
```cmd
net start PraxisZeit          &:: Starten
net stop PraxisZeit           &:: Stoppen
sc query PraxisZeit           &:: Status

type C:\PraxisZeit\logs\praxiszeit.log       &:: Logs (als Administrator)
type C:\PraxisZeit\logs\service-stdout.log   &:: Service-Logs (als Administrator)
```

Deinstallation: `uninstall-service.bat` ausfuehren (Datenbank wird beibehalten).

---

## macOS-Installation

```bash
# Tarball entpackt flach — in einen eigenen Ordner entpacken:
mkdir -p praxiszeit-X.Y.Z && cd praxiszeit-X.Y.Z

# Intel Mac:
tar xzf ../praxiszeit-X.Y.Z-macos-x64.tar.gz

# Apple Silicon (M1/M2/M3/M4):
tar xzf ../praxiszeit-X.Y.Z-macos-arm64.tar.gz

# Installer starten (als root)
sudo ./install.sh
```

Der Installer fragt interaktiv nach Praxis-Name, Admin-E-Mail, Admin-Passwort und
Port (Vorgabe 8443, ohne HTTPS). Der Admin-Benutzername ist `admin`. Das Bundesland
fragt er nicht ab (Vorgabe Bayern) — nach der ersten Anmeldung unter „Einstellungen“
umstellen. Waehrend der Installation ist Internetzugang noetig (Python-Abhaengigkeiten).
PostgreSQL ist im Paket **gebuendelt** (theseus-rs 18) und wird beim ersten Start
automatisch initialisiert — eine separate PostgreSQL-Installation (Homebrew /
Postgres.app) ist **nicht** noetig.

Service-Verwaltung (launchd):
```bash
# Starten
sudo launchctl load /Library/LaunchDaemons/de.praxiszeit.server.plist

# Stoppen
sudo launchctl unload /Library/LaunchDaemons/de.praxiszeit.server.plist

# Logs (launchd-Ausgaben stdout.log/stderr.log/backup.log liegen root-eigen unter /Library/Logs/PraxisZeit)
cat /Library/Logs/PraxisZeit/stdout.log
tail -f /usr/local/praxiszeit/logs/praxiszeit.log
```

**Standardpfad:** `/usr/local/praxiszeit/`

Seit dem Sicherheitsaudit 2026-11-28 gehören das Installationsverzeichnis selbst, `bin/`, `app/` und `praxiszeit-server.py` `root:wheel`; nur `data/`, `logs/` und `config/` gehören dem Dienstkonto `_praxiszeit`. Der Installer spiegelt `bin/` und `app/` bei jedem Update frisch aus dem Paket. Fremde Einträge im Installationsverzeichnis (und root-eigene Dateien in `logs/`, z. B. von einem `sudo`-Aufruf rotiert) legt er in einen Ordner `.quarantaene-XXXXXX` daneben (nur root lesbar) — nichts wird gelöscht; nach Durchsicht kann der Ordner weg.

Deinstallation (beide launchd-Jobs entladen — Server **und** Backup-Timer):
```bash
sudo launchctl unload /Library/LaunchDaemons/de.praxiszeit.server.plist
sudo launchctl unload /Library/LaunchDaemons/de.praxiszeit.backup.plist
sudo rm /Library/LaunchDaemons/de.praxiszeit.server.plist
sudo rm /Library/LaunchDaemons/de.praxiszeit.backup.plist
sudo rm -rf /usr/local/praxiszeit   # Optional: Daten loeschen
```

---

## Erster Start (alle Plattformen)

Beim ersten Start passiert automatisch:
1. PostgreSQL-Datenbank wird initialisiert
2. Datenbank-Benutzer werden erstellt (mit Row-Level-Security)
3. Alle Migrationen werden ausgefuehrt
4. Admin-Account wird aus der Konfiguration angelegt
5. Feiertage werden synchronisiert

Danach im Browser oeffnen: `http://localhost:<port>` (oder `https://` mit SSL).

---

## Verzeichnisstruktur

```
/opt/praxiszeit/                  (Linux)
C:\PraxisZeit\                    (Windows)
/usr/local/praxiszeit/            (macOS)
│
├── bin/
│   ├── python/                   # Python 3.13 (gebuendelt)
│   └── postgresql/               # PostgreSQL (gebuendelt oder installiert)
├── app/
│   ├── backend/                  # FastAPI + Alembic-Migrationen
│   └── frontend/                 # React-Frontend (gebautes dist/)
├── data/
│   ├── db/                       # PostgreSQL-Datenverzeichnis
│   ├── backups/                  # Automatische taegliche Backups (+ .last-result.json)
│   └── uvicorn-log.json          # Logformat von uvicorn (wird beim Start geschrieben)
├── config/
│   ├── praxiszeit.conf           # Hauptkonfiguration (TOML)
│   ├── license.key               # Lizenzschluessel (optional)
│   └── ssl/                      # SSL-Zertifikate (optional)
├── logs/
│   ├── praxiszeit.log            # Anwendungslog (rotiert, max 50 MB)
│   ├── postgresql-Mon.log …      # PostgreSQL-Log je Wochentag (Mon … Sun), ca. 1 Woche
│   ├── service-stderr.log        # Windows: Dienstprotokoll (NSSM, rotiert ab 10 MB)
│   └── setup-*.log               # Windows: Protokolle von Setup/Update-Wizard
└── praxiszeit-server.py          # Process Manager
```

---

## Konfiguration

Die Datei `config/praxiszeit.conf` im TOML-Format:

```toml
[server]
port = 443
ssl_cert = "config/ssl/cert.pem"    # Leer = kein SSL
ssl_key = "config/ssl/key.pem"
# Optional: Hostnamen/IP-Adressen, unter denen die Praxis-PCs PraxisZeit aufrufen
# (Host-Header-Schutz). Exakter Vergleich, klein geschrieben, ohne Port;
# localhost und 127.0.0.1 ergaenzt PraxisZeit selbst. Ohne Eintrag gilt "*".
# allowed_hosts = "praxis-pc,praxis-pc.praxis.local,192.168.1.10"

[database]
# Nur Windows: Port des PraxisZeit-PostgreSQL (Standard 5432, erlaubt 1024-65535).
# Nur eintragen, wenn auf dem Rechner schon ein anderer PostgreSQL auf 5432 laeuft.
# Aenderung wirkt nach Neustart des Dienstes.
# port = 5433

[practice]
name = "Praxis Dr. Mueller"
address = "Musterstr. 1, 80000 Muenchen"
holiday_state = "Bayern"

[admin]
username = "admin"
email = "admin@praxis.local"
# Passwort nur beim Erststart verwendet, danach in DB

[security]
login_rate_limit = "5/minute"
cookie_secure = true                # false fuer HTTP-only

[license]
# Beta: Lizenzpruefung deaktiviert — kein license.key noetig (derzeit ungenutzt).
key_file = "config/license.key"     # Optional

[updates]
check_enabled = true
server_url = "https://updates.mr-development.de"

[backup]
# Hinweis: `enabled` und `schedule` werden derzeit NICHT ausgewertet.
# Der Zeitplan steckt im systemd-Timer (Linux, 02:00), im launchd-Job (macOS)
# bzw. in der Aufgabenplanung (Windows) — dort aendern. Ausgewertet wird nur
# `retention_days`.
enabled = true
schedule = "02:00"
retention_days = 31
# Optional: jede Sicherung zusaetzlich hierhin kopieren (zweite Platte,
# Netzlaufwerk). Relativ = ab Installationsordner; nur der letzte Ordner wird
# angelegt. Siehe docs/BACKUP.md "Zweites Sicherungsziel".
# mirror_dir = "D:\\PraxisZeit-Sicherung"

[logs]
# Rotierte Dienstlogs (Windows: logs\service-stdout-*.log, service-stderr-*.log)
# und das alte logs\postgresql.log werden beim Dienststart geloescht, wenn sie
# aelter sind (enthalten IP-Adressen und Benutzernamen, DSGVO). 0 = nie loeschen.
retention_days = 30
```

Vollstaendiges Beispiel: `config/praxiszeit.conf.example`

**Problem melden (optional):**
```toml
[feedback]
# Meldeschluessel fuer "Problem melden" (Protokoll mrd-report-1). Leer oder
# nicht gesetzt = bisheriger Meldeweg. Der Schluessel erscheint nie in
# Protokollen, Vorschau oder gespeicherten Meldungen.
# report_key = "mrk_praxiszeit_..."
# Nur report.mr-development.de oder praxiszeit.mr-development.de erlaubt.
# report_base_url = "https://report.mr-development.de"
```
Aenderung wirkt nach Neustart des Dienstes.

**Firewall ausgehend:** HTTPS zu
`report.mr-development.de:443` (Meldungen), ersatzweise
`praxiszeit.mr-development.de:443`; fuer Updates `updates.mr-development.de:443`. Ohne diese Freigabe laesst sich eine Meldung
in PraxisZeit nur „Als Datei speichern".

---

## SSL/HTTPS

Der Installer erzeugt beim ersten Start automatisch ein gueltiges,
selbstsigniertes **Server**-Zertifikat (RSA-2048, mit Hostname/IP im SAN) —
Browser akzeptieren es nach einmaliger Ausnahme-Bestaetigung. Nur falls Sie
manuell eines erzeugen oder ein abgelehntes ersetzen wollen:

```bash
# WICHTIG: RSA-2048 + End-Entity-SERVER-Zertifikat. NICHT ed25519 und KEIN
# CA-Cert: Browser (Chrome, Firefox/NSS) lehnen ed25519-TLS-Server-Zertifikate
# und CA-Certs ohne extendedKeyUsage=serverAuth ohne "Erweitert"-Option ab.
SERVER_IP=$(hostname -I | awk '{print $1}')
SAN="DNS:localhost,IP:127.0.0.1"
[ -n "$SERVER_IP" ] && SAN="$SAN,IP:$SERVER_IP"

openssl req -x509 -nodes -days 3650 -newkey rsa:2048 \
  -keyout config/ssl/key.pem -out config/ssl/cert.pem \
  -subj "/O=PraxisZeit/CN=praxiszeit" \
  -addext "subjectAltName=$SAN" \
  -addext "basicConstraints=critical,CA:FALSE" \
  -addext "keyUsage=critical,digitalSignature,keyEncipherment" \
  -addext "extendedKeyUsage=serverAuth"

# In praxiszeit.conf eintragen:
# [server]
# ssl_cert = "config/ssl/cert.pem"
# ssl_key = "config/ssl/key.pem"
# + cookie_secure = true in [security]
```

> **Hinweis:** Aeltere Anleitungen zeigten `openssl … -newkey ed25519` — solche
> Zertifikate lehnen Browser hart ab (kein „Erweitert"). In dem Fall mit obigem
> RSA-Befehl neu erzeugen und den Dienst neu starten. Im Docker-Deployment
> uebernimmt `ssl/generate-cert.sh` dasselbe.

---

## Backup & Restore

Automatische Backups laufen taeglich um 02:00. Unter Linux geschieht das ueber
einen **systemd-Timer** (`praxiszeit-backup.timer`) — kein `cron` noetig (das
fehlt auf Minimal-/Cloud-Images wie dem Debian-13-Cloudimage).

```bash
# Timer-Status / naechster Lauf (Linux)
systemctl status praxiszeit-backup.timer
systemctl list-timers praxiszeit-backup.timer

# Backup sofort ausloesen (Linux)
sudo systemctl start praxiszeit-backup.service

# Manuelles Backup (Linux, direkt)
sudo -u praxiszeit /opt/praxiszeit/bin/python/bin/python3 \
    /opt/praxiszeit/praxiszeit-server.py backup
# macOS: Dienstkonto _praxiszeit, Ordner /usr/local/praxiszeit
sudo -u _praxiszeit /usr/local/praxiszeit/bin/python/bin/python3 \
    /usr/local/praxiszeit/praxiszeit-server.py backup

# Backups anzeigen (data/ ist chmod 750, nur fürs Dienstkonto lesbar)
sudo ls -la /opt/praxiszeit/data/backups/
```

Aufbewahrung: 31 Tage. ArbZG §16 verlangt 2 Jahre — passen Sie `retention_days` entsprechend an.
Die drei jüngsten Sicherungen vor einem Update (`…_preupdate-<alt>-<neu>.sql.gz`)
bleiben unabhängig davon erhalten. `backup` endet mit Exitcode 0 (erstellt und
geprüft), 1 (PostgreSQL läuft nicht / Zustand nicht feststellbar / keine
Leserechte) oder 2 (Sicherung gescheitert); das Ergebnis steht zusätzlich in
`data/backups/.last-result.json` und als Hinweisband in der Oberfläche. Details,
Kennzeichen (`--label`) und zweites Sicherungsziel (`mirror_dir`):
[BACKUP.md](BACKUP.md#ergebnis-des-letzten-laufs-und-hinweisband).

**Backup einspielen** (ab 1.20.0) — Dienst anhalten, einspielen, Dienst starten:

```bash
# Linux
sudo systemctl stop praxiszeit
sudo -u praxiszeit /opt/praxiszeit/bin/python/bin/python3 /opt/praxiszeit/praxiszeit-server.py restore /opt/praxiszeit/data/backups/<datei>.sql.gz
sudo systemctl start praxiszeit

# macOS
sudo launchctl unload /Library/LaunchDaemons/de.praxiszeit.server.plist
sudo -u _praxiszeit /usr/local/praxiszeit/bin/python/bin/python3 /usr/local/praxiszeit/praxiszeit-server.py restore /usr/local/praxiszeit/data/backups/<datei>.sql.gz
sudo launchctl load /Library/LaunchDaemons/de.praxiszeit.server.plist
```

`restore` spielt das Backup erst in eine Zwischendatenbank ein und ersetzt die
bisherige Datenbank nur, wenn das gelungen ist; der anschließende Dienststart
migriert ein Backup einer älteren Version. Windows: `restore-backup.bat <datei>`
im Installationsordner (als Administrator). Einzelheiten:
[BACKUP.md → Restore](BACKUP.md#restore-wiederherstellung).

Ab 1.23.0 spielen `restore` und `restore-backup.bat` nur Sicherungen mit passender
Signatur ein. Eine Sicherung von vor 1.23.0 oder von einem anderen Rechner (anderer
`SECRET_KEY`) weisen sie ab, ohne etwas zu verändern; stammt die Datei sicher aus der
eigenen Installation, mit `--force-unverified` wiederholen
([BACKUP.md → Signatur](BACKUP.md#signatur-der-sicherungen)):

```bash
sudo -u praxiszeit /opt/praxiszeit/bin/python/bin/python3 /opt/praxiszeit/praxiszeit-server.py restore /opt/praxiszeit/data/backups/<datei>.sql.gz --force-unverified
```

```bat
restore-backup.bat data\backups\<datei>.sql.gz --force-unverified
```

---

## Lizenzierung

> **Beta:** Die Lizenzpruefung ist derzeit **deaktiviert**. PraxisZeit laeuft
> waehrend der oeffentlichen Beta **ohne** `license.key` mit vollem
> Funktionsumfang — es ist **kein** Lizenzierungs-Schritt noetig. Ein
> Lizenzmodell wird zu einem spaeteren Zeitpunkt eingefuehrt; Nutzer werden
> rechtzeitig informiert.

---

## Release-Pakete selber bauen

Voraussetzungen zum Bauen: Linux mit Python 3.12+, Node.js 20+, curl, rsync, zip.
PostgreSQL fuer **Linux und macOS** wird beim Build automatisch als
`theseus-rs/postgresql-binaries` 18 geladen (SHA256-verifiziert) — kein manueller
Download noetig. Nur fuer **Windows** wird der EDB-Installer (.exe) gebuendelt
(direkter Link `https://get.enterprisedb.com/postgresql/…-windows-x64.exe`, kein
Webformular); mit `--skip-download` wird der Cache aus `~/Downloads/` genutzt.

```bash
# Alle Plattformen bauen
bash tools/build-release.sh

# Einzelne Plattformen
bash tools/build-release.sh --linux-only
bash tools/build-release.sh --windows-only
bash tools/build-release.sh --macos-only

# Versionsnummer setzen
bash tools/build-release.sh --version 1.3.0

# Cache nutzen (Downloads nicht wiederholen)
bash tools/build-release.sh --skip-download
```

Gebuendelte Komponenten:

| Komponente | Linux | Windows | macOS |
|------------|-------|---------|-------|
| Python 3.13 | python-build-standalone | python-build-standalone | python-build-standalone |
| PostgreSQL | theseus-rs 18 (gebuendelt) | EDB Installer (.exe, silent) | theseus-rs 18 (gebuendelt) |
| Service Manager | systemd | nssm | launchd |

Ergebnis in `dist/`:
```
praxiszeit-X.Y.Z-linux-x64.tar.gz      ~200 MB
praxiszeit-X.Y.Z-windows-x64.zip       ~400 MB
praxiszeit-X.Y.Z-macos-x64.tar.gz      ~360 MB
praxiszeit-X.Y.Z-macos-arm64.tar.gz    ~360 MB
praxiszeit-X.Y.Z-SHA256SUMS.txt
```

---

## Fehlerbehebung

| Problem | Loesung |
|---------|---------|
| PostgreSQL startet nicht | Logs pruefen: `logs/postgresql-startup.log` und das PostgreSQL-Log des Tages (`logs/postgresql-<Wochentag>.log`, z. B. `postgresql-Mon.log`). **Windows:** Bei einem gescheiterten Start schreibt PraxisZeit Rückgabe und Ausgabe von `net start`, den Dienstzustand (`sc queryex PraxisZeit-PostgreSQL`) und die PostgreSQL-Einträge der letzten 10 Minuten aus dem Windows-Ereignisprotokoll (Anwendung) nach `logs\service-stderr.log`. Selbst abfragen: `wevtutil qe Application /q:"*[System[Provider[@Name='PostgreSQL']]]" /c:20 /rd:true /f:text`. Ein `postgresql-startup.log.old` ist ein veraltetes Startlog, das PraxisZeit einmalig beiseitegelegt hat |
| Windows: Dienst startet in einer Schleife neu, im Log HTTP 400 bei der Startprüfung | `[server] allowed_hosts` prüfen: Namen exakt so eintragen, wie die Praxis-PCs PraxisZeit aufrufen (klein, ohne Port). `localhost` und `127.0.0.1` ergänzt PraxisZeit selbst |
| Windows: `backup.bat` meldet „Keine Leserechte … bitte als Administrator ausfuehren“ | Rechtsklick → „Als Administrator ausführen“ bzw. eine Eingabeaufforderung als Administrator öffnen |
| Backend startet nicht | Linux: `journalctl -u praxiszeit -n 50` / Windows: `logs\service-stderr.log` / macOS: `/Library/Logs/PraxisZeit/stderr.log` |
| Port belegt | Anderen Port in `praxiszeit.conf` setzen |
| Windows: „Port 5432 ist von einem anderen PostgreSQL belegt“ (Dienst bleibt gestoppt) | Ein fremder PostgreSQL belegt den Port. In `config\praxiszeit.conf` unter `[database]` einen freien Port eintragen (z. B. `port = 5433`) und den Dienst neu starten. Die Meldung steht in `logs\service-stderr.log` (Ausdruck: „Port {port} ist von einem anderen PostgreSQL belegt“) |
| „… ist nicht leer und enthaelt keine PraxisZeit-Installation“ (Linux/macOS-Installer) | Das angegebene Installationsverzeichnis ist ein schon belegter, fremder Ordner (z. B. `/usr/local`). Der Installer bricht vor jeder Änderung ab, weil er `bin/` und `app/` ersetzt und fremde Einträge beiseitelegt. Einen leeren oder neuen Ordner angeben (Standard Linux `/opt/praxiszeit`, macOS `/usr/local/praxiszeit`); für ein Update den Ordner der bestehenden Installation (enthält `praxiszeit-server.py` bzw. `config/praxiszeit.conf`). Nur absolute Pfade, nie `/` |
| Keine Berechtigung | Linux: zuerst den Installer des installierten Pakets erneut ausführen (`sudo ./install.sh`, Update-Modus) — er setzt die Eigentümer der Ordner `data/`, `logs/` und `config/` selbst richtig (nicht die der Dateien darin) und legt root-eigene Dateien direkt in `logs/` (z. B. `praxiszeit.log` nach einem root-Aufruf von `reset-admin-password` oder `restore`) in `.quarantaene-*/logs/` beiseite; der Dienst legt die Datei neu an (siehe [UPDATE.md](UPDATE.md)). Fehlen danach noch Rechte an Dateien darin: `sudo find /opt/praxiszeit/data /opt/praxiszeit/logs /opt/praxiszeit/config ! -type l \( -type d -o -links 1 \) -exec chown -h praxiszeit:praxiszeit {} +`. Kein `chown -R`: es übereignet auch symbolische Links (das nächste Update bricht dann ab, s. u.) und Dateien mit mehreren harten Links (womöglich eine Systemdatei); der `find`-Befehl lässt beides aus. Ist einer der drei Ordner selbst ein Link, denselben Befehl auf `"$(readlink -f /opt/praxiszeit/data)"` anwenden; der Link bleibt root. Dateien mit mehreren harten Links (`sudo find … -type f -links +1`) erst prüfen. Nur diese drei Ordner gehören dem Dienstkonto; das Installationsverzeichnis selbst, `bin/`, `app/` und `praxiszeit-server.py` gehören seit dem Sicherheitsaudit 2026-11-28 `root` (nicht zurückändern, der Installer setzt es bei jedem Update wieder). Meldet der Installer „Sicherheitsabbruch: … ist ein symbolischer Link, der nicht root gehoert“: den Link selbst angelegt → `sudo chown -h root:root <link>`, sonst entfernen und prüfen, wer ihn angelegt hat |
| Migration fehlgeschlagen | Process Manager manuell starten, Fehlerausgabe lesen |
| Windows: setup.bat schlaegt fehl | Als Administrator ausfuehren. Meldet es „Python-Abhaengigkeiten fehlen im Paket“, ist das Paket unvollstaendig – neu herunterladen und entpacken (eine Internetverbindung braucht das Setup nicht) |
| Windows: „Setup gesperrt – im Installationsordner liegen Dateien, die nicht zu PraxisZeit gehoeren“ | Die darueber aufgelisteten Eintraege entfernen und `setup.bat` erneut ausfuehren, oder PraxisZeit in einen neuen, leeren Ordner entpacken. Gesperrt wird bei Dateien unter `bin\` oder `app\`, die nicht zum Paket gehoeren, bei Verknuepfungen (Junction, symbolischer Link), Dateien mit mehreren harten Links, Namen, die mit Leerzeichen oder Punkt enden, und bei Dateien in `data\db` oder `config`, die weder einem Administrator, SYSTEM noch dem Datenbankdienst gehoeren |
| Windows: „Die Zugriffsrechte des Installationsordners liessen sich nicht einschraenken“ | Die Meldung darueber nennt den Ordner bzw. den `icacls`-Fehler. Als Administrator ausfuehren; liegt der Ordner auf einem Netzlaufwerk oder einem Laufwerk ohne NTFS-Rechte, auf ein lokales NTFS-Laufwerk (z. B. `C:\PraxisZeit`) installieren |
| macOS: PostgreSQL startet nicht | PG ist gebuendelt (theseus), keine Extra-Installation noetig — Logs pruefen: `logs/postgresql-startup.log` |
| `.db-credentials` fehlt, Dienst startet nicht | Siehe Abschnitt "Disaster Recovery" unten |

---

## Disaster Recovery: verlorene `.db-credentials`

**Problem.** Die Datei `config/.db-credentials` haelt die Passwoerter fuer die
Datenbank-Benutzer `praxiszeit` (Superuser) und `praxiszeit_app` (Anwendung).
Wenn sie geloescht, ueberschrieben oder beschaedigt wird, das Datenverzeichnis
`data/db/` aber noch existiert (mit dem Marker `.praxiszeit-cluster` darin),
kann der Process Manager den Cluster nicht mehr ansprechen — der Cluster ist
seit dem ersten Start scram-gehaertet, und ohne Passwort akzeptiert er weder
`psql` noch `ALTER ROLE`.

**Symptom.** Der Dienst startet nicht. Im Log (`logs/praxiszeit.log` bzw.
`logs/service-stderr.log` auf Windows) steht ab Version 1.5.x eine eindeutige
Fehlermeldung:

```
[ERROR] .db-credentials is missing, but the data directory is already
initialized (PraxisZeit cluster marker present). The cluster is scram-hardened
and cannot be re-bootstrapped without its existing credentials. Recovery
options are documented in docs/INSTALL-NATIVE.md (section 'Disaster Recovery:
verlorene .db-credentials').
```

Bei aelteren Versionen (vor dem Fail-Fast-Branch) hing der Dienststart still
an einem `psql`-Aufruf — auch dort ist die Diagnose dieselbe: Datenverzeichnis
gehoert uns, aber die Credentials fehlen.

**Wann tritt das auf?**

- Aufraeum-Aktion am Server (Backup-Skript loescht `config/` mit)
- Festplatten-Image-Restore, der `config/` aus einem Stand vor dem ersten
  Start zurueckspielt
- Falsch konfigurierter Robocopy-/rsync-Job, der `.dotfiles` nicht mitnimmt
- Manuelles "ich raeume mal auf" — die Datei sieht harmlos aus

### Recovery-Pfad A: Restore aus Backup (bevorzugt)

Wenn ein Backup von `config/.db-credentials` existiert (z.B. aus dem
naechtlichen `data/backups/`-Verzeichnis oder einem externen Backup):

```bash
# Linux — die Datei als Dienstkonto schreiben, nie per `sudo cp`/`chown` als
# root: config/ gehoert dem Dienstkonto, und root wuerde einem dort gelegten
# Link folgen (Sicherheitsaudit 2026-11-28, SR-01)
sudo cat /pfad/zum/backup/.db-credentials \
  | sudo -u praxiszeit sh -c 'umask 077; cat > /opt/praxiszeit/config/.db-credentials'
sudo systemctl start praxiszeit
```

```bash
# macOS (Dienstkonto _praxiszeit, Ordner /usr/local/praxiszeit, launchd statt systemd)
sudo cat /pfad/zum/backup/.db-credentials \
  | sudo -u _praxiszeit sh -c 'umask 077; cat > /usr/local/praxiszeit/config/.db-credentials'
sudo launchctl unload /Library/LaunchDaemons/de.praxiszeit.server.plist 2>/dev/null
sudo launchctl load /Library/LaunchDaemons/de.praxiszeit.server.plist
```

```cmd
:: Windows (als Administrator)
copy /Y \pfad\zum\backup\.db-credentials C:\PraxisZeit\config\.db-credentials
icacls C:\PraxisZeit\config\.db-credentials /inheritance:r /grant:r "SYSTEM:F" "Administrators:F"
net start PraxisZeit
```

Der Dienst startet, der vorhandene Cluster wird wiederverwendet, alle Daten
bleiben erhalten.

### Recovery-Pfad B: Cluster neu initialisieren (Daten retten via pg_dumpall)

Wenn KEIN Backup der `.db-credentials` existiert, aber die Datenbank inhaltlich
intakt ist und noch erreichbar (z.B. weil der alte Dienst noch laeuft oder
sich `psql` lokal noch peer-authentifizieren kann):

> **Hinweis (Linux/macOS):** Der native Cluster lauscht seit 1.8.5 **nur auf dem
> Unix-Socket** (`listen_addresses=''`), nicht auf TCP `localhost:5432`. Daher
> verbinden sich `pg_dumpall`/`psql` über das Socket-Verzeichnis `data/run`
> (`-h .../data/run`), **nicht** über `-h localhost` — sonst „connection refused"
> bzw., falls eine fremde System-PostgreSQL auf :5432 läuft, ein Treffer auf den
> **falschen** Cluster. `-w` verhindert ein Aufhängen an der Passwortabfrage.
> macOS-Pfad: `/usr/local/praxiszeit` statt `/opt/praxiszeit`.

```bash
# 1. Backup ziehen, solange der Cluster noch antwortet (Socket-Verbindung!)
cd /opt/praxiszeit
bin/postgresql/bin/pg_dumpall -w -U praxiszeit -h /opt/praxiszeit/data/run > /root/praxiszeit-rescue.sql

# 2. Dienst stoppen
sudo systemctl stop praxiszeit

# 3. Datenverzeichnis komplett entfernen (Marker geht damit auch weg)
sudo rm -rf data/db

# 4. Dienst starten — initdb laeuft neu, frischer Cluster mit neuen Credentials
sudo systemctl start praxiszeit

# 5. Daten zurueckspielen (nach erfolgreichem Start)
bin/postgresql/bin/psql -w -U praxiszeit -h /opt/praxiszeit/data/run -d praxiszeit -f /root/praxiszeit-rescue.sql
```

Windows-Aequivalent (Eingabeaufforderung als Administrator). Der Cluster lauscht
auf dem Port aus `config\praxiszeit.conf` (`[database] port`, nicht zwingend 5432) —
`print-db-port` gibt ihn aus. `-w` verhindert ein Aufhaengen an der Passwortabfrage;
das Passwort kommt aus `PGPASSWORD`: fuer den Dump das alte Superuser-Passwort (der
Cluster ist scram-gehaertet), fuer das Zurueckspielen der Wert `SUPERUSER_PASSWORD=`
aus der beim Neustart neu angelegten `config\.db-credentials`:
```cmd
cd C:\PraxisZeit
bin\python\python.exe praxiszeit-server.py print-db-port
:: ausgegebenen Port unten fuer <port> einsetzen
set "PGPASSWORD=<altes Superuser-Passwort>"
bin\postgresql\bin\pg_dumpall.exe -w -U praxiszeit -h localhost -p <port> > C:\praxiszeit-rescue.sql
net stop PraxisZeit
rd /s /q data\db
net start PraxisZeit
:: SUPERUSER_PASSWORD aus der neuen config\.db-credentials:
type config\.db-credentials
set "PGPASSWORD=<Wert von SUPERUSER_PASSWORD>"
bin\postgresql\bin\psql.exe -w -U praxiszeit -h localhost -p <port> -d praxiszeit -f C:\praxiszeit-rescue.sql
set PGPASSWORD=
```

### Recovery-Pfad C: Quarantaene (kein Dump moeglich)

Wenn `pg_dumpall` nicht mehr funktioniert (kein Passwort, keine peer-Auth),
das alte Datenverzeichnis aber zur spaeteren forensischen Wiederherstellung
erhalten bleiben soll:

```bash
# 1. Dienst stoppen
sudo systemctl stop praxiszeit

# 2. Marker entfernen — dann sieht der Process Manager das Verzeichnis als
#    "fremd" an und greift die bestehende Quarantaene-Logik
sudo rm /opt/praxiszeit/data/db/.praxiszeit-cluster

# 3. Dienst starten — das alte Datenverzeichnis wird automatisch nach
#    data/db.foreign-<timestamp> verschoben (NICHT geloescht), und ein
#    frischer Cluster mit neuen Credentials wird initialisiert
sudo systemctl start praxiszeit
```

Das alte Verzeichnis bleibt als `data/db.foreign-YYYYMMDD-HHMMSS/` erhalten
und kann spaeter manuell ausgewertet werden (z.B. mit einem gepatchten
`pg_hba.conf` auf `trust`, um Daten herauszuziehen).

Windows-Aequivalent:
```cmd
net stop PraxisZeit
del C:\PraxisZeit\data\db\.praxiszeit-cluster
net start PraxisZeit
```

### Wann ist ein voller Re-Install noetig?

Nur wenn **alle drei Pfade** scheitern: kein Backup der Credentials, kein
funktionierender `pg_dumpall`, und der Quarantaene-Pfad scheitert ebenfalls
(z.B. weil das Datenverzeichnis korrupt ist). In dem Fall:

1. `data/db/` und `config/.db-credentials` loeschen
2. `setup.bat` / `install.sh` erneut ausfuehren
3. Letztes verfuegbares Backup aus `data/backups/` in den frischen Cluster
   einspielen (siehe Abschnitt "Backup & Restore")

### Praevention

- Backup-Job einrichten, der `config/.db-credentials` **mit-sichert** (nicht
  nur `data/db/`)
- Datei-Permissions nicht aendern: `chmod 600` + Eigentuemer `praxiszeit`
- Vor Aufraeum-Aktionen am Server: `config/` ist nicht "Cache", sondern
  Single-Source-of-Truth fuer die DB-Anmeldedaten

---

## Schnellinstallation fuer Entwickler (Linux, System-Pakete)

Fuer lokale Tests ohne gebuendelte Binaries:

```bash
git clone https://github.com/phash/praxiszeit.git
cd praxiszeit
cd frontend && npm ci && npm run build && cd ..
sudo installer/linux/install-local.sh /opt/praxiszeit
```

Nutzt systemweit installiertes Python + PostgreSQL statt gebundelter Binaries.

---

## Build & Release: PostgreSQL-Quelle & macOS-Verifikation (Hintergrund)

*(Ausgelagert aus CLAUDE.md — 1.5.x-Postmortems, hier mit voller Historie.)*

**PostgreSQL-Quelle (ab 1.5.0):** Linux- und macOS-Tarbälle bündeln
`theseus-rs/postgresql-binaries` **18.6.0** (Manylinux-Build, forward-kompatibel
bis **glibc 2.34** → Ubuntu 22.04+, Debian 12+, RHEL/Rocky/Alma 9+, Fedora 35+).
Die früher genutzten **EDB-Tarbälle sind seit 2026-05 nicht mehr verfügbar**
(HTTP 403); der System-PG-Fallback wurde mit **#125** entfernt. `build-release.sh`
bricht hart ab, wenn die Quelle nicht erreichbar ist oder das `postgres`-Binary
glibc-Symbole > 2.34 verlangt (`check_glibc_compat`).

**Integritätsprüfung der PG-Downloads:**
- Linux UND macOS: SHA256-verifiziert (`download_with_sha`).
- macOS zusätzlich: nach `tar xzf` werden `postgres`/`initdb` per `file(1)` als
  **Mach-O** verifiziert. Das ist die **1.5.2-Härtung** und verhindert das
  **1.5.0-Pattern**, bei dem nur das EDB-**DMG** (ohne entpackbare Binaries) im
  Paket landete und der Build trotzdem „erfolgreich" meldete.
- macOS außerdem (#482): `tools/macho_deps.py` liest die Load-Commands **aller**
  Mach-O-Dateien unter `bin/postgresql` direkt aus den Dateiköpfen (kein `otool`
  nötig, läuft auf dem Linux-Build-Host) und bricht den Build ab, sobald eine
  Bibliothek nicht über `@loader_path`/`@rpath`/`@executable_path` oder aus
  `/usr/lib`/`/System/Library` aufzulösen ist — etwa ein Pfad auf dem
  theseus-Build-Runner (`/Users/runner/...`) oder in Homebrew. Vorher entfernt
  `--prune` die PGXS-Testtreiber `lib/pgxs/src/test/` (`pg_regress`,
  `isolationtester`, `pg_isolation_regress`): in theseus 18.6.0 die einzigen
  Dateien mit Runner-Pfad, nur zum Testen selbst gebauter Erweiterungen da.
  `dblink`, `postgres_fdw` und `libpqwalreceiver` laden in 18.6.0 sauber über
  `@loader_path` und bleiben im Paket. Meldet die Prüfung nach einem PG-Bump
  eine neue Datei: wird sie nie ausgeführt, in `PG_PRUNE` aufnehmen, sonst
  Upstream melden.
- macOS ebenso für das gebündelte Python (Gesamtreview B8): ein zweiter Aufruf
  prüft `bin/python` (python-build-standalone) nach derselben Regel, inkl.
  `LC_RPATH`, aber **ohne** `--prune`. Stand 20261001/CPython 3.13.16: je
  Architektur 10 Mach-O-Dateien, alle sauber (`/usr/lib`, `/System/Library`,
  `@rpath` über `@executable_path/../lib` bzw. `@loader_path/../..`). Die
  Pakete, die `install.sh` erst beim Kunden aus `requirements.lock` installiert
  (`--require-hashes`, nur Wheels), sind dabei noch nicht im Paket und werden
  nicht geprüft.
  Ob es sie für beide Architekturen überhaupt als Wheel gibt, prüft
  `backend/tests/test_requirements_lock.py` (Wheel-Abdeckung je Ziel, s.
  [BUILD-RELEASE.md](BUILD-RELEASE.md#python-abhängigkeiten-je-plattform)).

**⚠️ macOS-CI-Gap:** `validate-macos.yml` läuft auf dem **privaten** Repo **nicht**
(alle Runs hängen dauerhaft `queued` — keine macOS-Runner-Minuten). 1.8.1–1.8.7
wurden daher **nur** auf Basis der lokalen `file(1)`-Mach-O-Prüfung im Build
ausgeliefert. **Nicht** auf den GH-Workflow warten; echtes macOS-`initdb`-Smoke
ggf. manuell auf einem Mac. `tools/validate-release.sh` (Linux, Docker-Smoke
gegen 4 Distros) muss vor jedem Release grün sein.

**Windows-PG ≠ theseus:** Die `.exe`/`.zip`-Pakete bündeln den **EDB-Installer**
(`postgresql-installer.exe`, PG 18.x); die theseus-18-Binaries gelten nur für die
Linux/macOS-Tarbälle. PG-Windows-Installer direkt (kein Webformular):
`https://get.enterprisedb.com/postgresql/postgresql-X.Y-Z-windows-x64.exe`.
