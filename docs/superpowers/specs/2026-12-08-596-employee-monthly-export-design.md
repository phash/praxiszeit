# #596 — Persönliche Monatsübersicht für Mitarbeitende herunterladen

Stand 2026-12-08 · freigegeben (Ansatz A) · Issue https://github.com/phash/praxiszeit/issues/596

## Warum

Kundenwunsch: Eine Mitarbeiterin möchte ihre eigene Monatsübersicht als Tabelle oder PDF für sich herunterladen. Heute gibt es nur den Gesamtexport der Praxisleitung (`/api/reports/export*`, `require_admin`, immer alle Personen) und den DSGVO-Datenexport (JSON).

## Ziele

- Mitarbeitende laden im Tab „Journal“ der Zeiterfassung (`TimeTracking.tsx` → `Journal`) den gewählten Monat als **PDF, Excel (XLSX) oder ODS** herunter.
- Inhalt = Mitarbeiterblatt des Monatsexports der Praxisleitung für genau diese Person: gleiche Spalten, gleiche Zahlen (Soll/Ist/Saldo aus `calculation_service`, voller Monat ohne Stichtag — Rechtsbeleg-Regel), Abwesenheiten tagebasiert.

## Nicht-Ziele

- Kein neuer Rechenpfad, kein neues Layout (kein PDF aus Journal-Daten).
- Kein Jahresexport (später möglich).
- Kein Mandanten-Schalter.
- Keine Gesamtübersicht-/Summenblätter anderer Personen in der Datei.

## Anti-Ziele

- Nie Daten anderer Personen in der Datei (Übersichtsblatt des Gesamtexports mit allen Namen weglassen oder auf die Person beschränken).
- Kein Weg für Mitarbeitende, über Parameter eine fremde `user_id` anzugeben.

## Ansätze (gewählt: A)

- **A — bestehende Exporter mit Personenfilter (gewählt).** `export_service.generate_monthly_report`, `generate_monthly_report_pdf` und das ODS-Pendant in `ods_export_service` bekommen einen optionalen Parameter (z. B. `only_user_id`), der die Personenmenge (`export_users`) auf eine Person beschränkt und Übersichtsblätter mit mehreren Personen weglässt. Neuer Endpunkt für die eigene Person.
- B — eigenes PDF aus `journal_service`: neues Layout, dritter Pfad. Verworfen.
- C — Browser-Druck: keine Tabelle. Verworfen.

## Entwurf

Backend:
- Endpunkt `GET /api/journal/me/export?month=YYYY-MM&format=pdf|xlsx|ods` (Router `journal.py` neben `/journal/me`; `get_current_user`, nicht admin). Person = `current_user`, Mandant = `current_user.tenant_id` (F-026). `month` validieren (422 bei Unsinn), Monat außerhalb des Beschäftigungsfensters → leere/kurze Datei oder 400 (Umsetzender entscheidet, Regel festhalten). Antwort wie die Admin-Exporte (Content-Disposition, Dateiname z. B. `PraxisZeit_Monat_2026-11_<Nachname>.pdf` — Dateiname mit sicherem Zeichensatz).
- Gesundheitsdaten: eigene Krankheitstage im Klartext (`include_health_data=True` für die eigene Person); **kein** `_audit_health_export`-Eintrag nötig, da eigene Daten (Entscheidung, im Code kommentieren). Kennzeichen Nachtarbeitnehmer ebenfalls im Klartext.
- Ausgeblendete Person (`hidden`) bzw. `track_hours=False`: funktioniert gleich wie im Admin-Export für diese Person.
- Impersonation („Login als“): Export erlaubt, wie andere MA-Flächen.
- Alle bestehenden Exporter-Regeln gelten weiter (Summenzeilen aus `get_monthly_target/actual`, Spalten 1–16, `save_workbook`/`harden_text_cells`, Formelschutz, `practice_display_name`, Fix-Modus #377 2b).

Frontend:
- Im Journal-Tab der Mitarbeitenden Knopf „Herunterladen“ mit Auswahl PDF / Excel / ODS für den angezeigten Monat (Muster wie Admin `Reports.tsx` bzw. `ShiftPlanning.tsx` Download; `api/client.ts` Blob-Download).
- Fehler über Toast (`getErrorMessage`).

Doku (Doku-Sync-Regeln aus CLAUDE.md): Handbuch Mitarbeitende `frontend/src/handbuch/content/mitarbeitende.ts` (Abschnitt Journal) + `npm run handbuch:md`, Kurzanleitung Mitarbeitende/`CHEATSHEET-MITARBEITER` (+ byte-identischer Mirror), Kontexthilfe `constants/helpContent.tsx`, Screenshot des Journal-Tabs neu aufnehmen (`bash e2e/handbuch/run.sh all`, Kontaktseite ansehen), `bash scripts/check-doc-sync.sh all` grün. pzweb-Handbuch-Kopie per `scripts/sync-handbuch-to-pzweb.sh` nur als eigener pzweb-PR vorbereiten, nicht mergen.

Tests:
- Backend: Endpunkt liefert für jedes Format eine Datei nur mit der eigenen Person (Namen anderer MA kommen nicht vor — Inhalt prüfen, XLSX per openpyxl, ODS per odf, PDF per Table-Spy); Summen gleich dem Admin-Export für diese Person; fremder Mandant nicht erreichbar; ungültiger Monat 422; ohne Login 401; Admin-Exporte unverändert (bestehende Tests grün).
- Frontend: vitest für den Knopf (Format-Auswahl ruft richtigen Pfad).
- E2E: eine Spec „Mitarbeitende laden Monatsübersicht“ (Download-Event, Dateiname).

## Dem Umsetzenden überlassen

Parametername des Filters, genaue Platzierung des Knopfs, Verhalten außerhalb des Beschäftigungsfensters (dokumentieren).
