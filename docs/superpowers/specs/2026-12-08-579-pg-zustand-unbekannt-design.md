# #579 Warnung „PostgreSQL-Port …: Zustand nicht feststellbar“ — Ursache und Änderung

## Befund

- Die Meldung kommt allein aus dem Wachhund (`_watchdog_check_pg` in `praxiszeit-server.py`),
  nicht aus dem Start: Start (`_pg_cluster_state_confirmed`) und `pg_start` wiederholen ein
  „unknown“ still.
- Im Emulator-Lauf 1.25.0 (frische Installation, Neubau) war es **ein** Ereignis: 18:19:42 im
  `praxiszeit.log`, dieselbe Zeile ohne Zeitstempel in `service-stderr.log` — daher „zweimal“.
  Es lag ~67 s nach „PraxisZeit is running“, PostgreSQL lief da schon über eine Minute.
- Zu dieser Zeit lief im Harness die Härtungs-Sonde (`hardening-probe.ps1`): `secure-install.ps1`
  rund zwanzigmal mit Rechte-Reset und Paket-Abgleich in `C:\hp`, also viel Platten- und CPU-Last
  in der VM. „unknown“ entsteht, wenn `pg_isready` nicht binnen 5 s antwortet oder ablehnt
  (Exit 1), oder `pg_ctl status` binnen 10 s nicht fertig wird, nicht lesen kann (Exit 4) bzw.
  `postmaster.pid` gesperrt ist. Unter dieser Last reicht eine einzelne verspätete Antwort.
- Im ersten 1.25.0-Lauf traf keine Prüfung des Wachhunds in so ein Lastfenster.

## Folgen bei Kunden

Keine Fehlentscheidung: „unknown“ setzt die Fremd-Serie zurück, startet nichts neu und beendet
nichts (nie Exit 78, S3-08). Es entsteht nur eine Warnzeile, die bei Virenscan, Sicherung oder
Updates genauso einmalig auftreten kann und Admins beunruhigt bzw. im „Problem melden“-Auszug landet.

## Änderung

- Der Wachhund zählt „unknown“ in Folge (`_watchdog_unknown_streak`). Erst ab
  `WATCHDOG_UNKNOWN_LIMIT = 3` Prüfungen in Folge (~15 s) gibt es die Warnung, mit Zählerstand;
  davor nur eine INFO-Zeile. Endet eine gemeldete Serie, folgt eine INFO-Zeile „wieder feststellbar“.
- Jeder andere Zustand setzt die Serie zurück. Fremd- und Down-Logik bleiben unverändert;
  Exit 78 wird dadurch nicht schneller oder häufiger ausgelöst.
- Startverhalten unter Windows unverändert → kein Emulator-Lauf für dieses Issue nötig (der
  Release-Lauf deckt es ab).
