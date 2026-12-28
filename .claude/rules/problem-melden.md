---
paths:
  - "backend/app/core/report_*"
  - "backend/app/core/report_rules/**"
  - "backend/app/services/report_*"
  - "backend/app/routers/feedback.py"
  - "backend/tests/**/*report*"
  - "backend/tests/*feedback*"
  - "frontend/src/**/*[rR]eport*"
  - "frontend/src/**/*[fF]eedback*"
  - "installer/setup/**"
  - "installer/windows/**"
---

# Problem melden (mrd-report-1, #557)

- **EINE Bereinigung `app/core/report_sanitize_pz.sanitize_praxiszeit_text`** für alles, was rausgeht (Titel und die fertig zusammengesetzte Beschreibung je einmal, nie stückweise; Protokollzeilen). `app/core/report_sanitize.py` ist eine **wörtliche** Kopie aus pzweb `1b2a639` (nur Text-Teil) — nie lokal ändern, alle Vektoren `backend/tests/data/mrd-report-1/sanitize-vectors.json` müssen grün bleiben; PZ-Regeln nur in `app/core/report_rules/praxiszeit-sanitize.json` (gemeinsam mit der C#-Kopie im Setup → Regel ändern = beide Testsuiten). **Vorschau = Gesendetes:** `/api/feedback/send` nimmt Titel/Beschreibung aus `/preview` zurück und bereinigt sie erneut (idempotent) — nie neu zusammensetzen. Protokollauszug nur aus `error_logs` + (nativ) `logs/praxiszeit.log`/`service-stderr.log`, nie Freitextfelder.
- **Meldeschlüssel** (`FEEDBACK_REPORT_KEY`, `[feedback] report_key`) nie loggen, anzeigen, in Fehlertexte oder gespeicherte Dateien schreiben; leer = Altweg `/v1/bugs`. Ziel nur `REPORT_ALLOWED_HOSTS` (eigene Liste, nicht `_ALLOWED_UPDATE_HOSTS` erweitern); Ersatzhost einmal und nur bei `ConnectError` aus DNS/TLS (`report_client`), nie bei HTTP-Status/Abbruch/Timeout. Die Lizenzkennung (`license_id`, Altweg-Zugangsdatum) geht wie der Schlüssel nie in Vorschau/Datei (`build_fields(include_license=False)`, nur `license_note`); `/send` ergänzt beides. 15 s = Wanduhr-Frist über beide Versuche (`anyio.fail_after`, httpx-Timeouts gelten nur je Socket-Operation); 201 mit unlesbarem Body = angenommen ohne `ref`. Upload-Grenze 6 MB für `/api/feedback/send` an drei Stellen (`main.py` `path_limits`, beide nginx-Konfigurationen). `/api/feedback/` ist von `LicenseReadOnlyMiddleware` ausgenommen (`middleware/license.py`). Wortlaute: Gruppe `report` in `scripts/check-doc-sync.sh`.
- **Versand über Praxis-Proxy:** `report_client._transport()` liefert in Produktion `None` — ein eigener httpx-Transport schaltet `HTTPS_PROXY`/`NO_PROXY` ab (nur Tests setzen einen `MockTransport`). Der Auffang in `send_report` markiert Programmfehler (`ReportResult.internal_error`) → 502 für den Nutzer, aber Zeile in `error_logs` (Typ + Stapel); nur Netz-/HTTP-Fehler gelten als Betriebszustand ohne Zeile. Kontonamen/SIDs (Windows-Protokolle) maskieren `pz_account_label`/`pz_windows_sid`; Skripte schreiben sie gar nicht erst ins Protokoll (`update-wizard.ps1` `Write-Environment`).
