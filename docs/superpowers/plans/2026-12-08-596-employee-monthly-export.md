# #596 Persönliche Monatsübersicht für Mitarbeitende — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mitarbeitende laden im Tab „Journal“ den angezeigten Monat als PDF, XLSX oder ODS herunter — das Mitarbeiterblatt des Monatsexports der Praxisleitung, nur für sich selbst.

**Architecture:** Die drei bestehenden Monats-Exporter (`export_service.generate_monthly_report`, `export_service.generate_monthly_report_pdf`, `ods_export_service.generate_monthly_report`) bekommen einen optionalen Personenfilter `only_user`. Ist er gesetzt, ist die Personenmenge genau `[only_user]` (kein `export_users`). Ein neuer Endpunkt `GET /api/journal/me/export` ruft sie für `current_user` auf. Frontend: Knopfgruppe in `MonthlyJournal` (nur `!isAdminView`).

**Tech Stack:** FastAPI, openpyxl, odfpy, reportlab; React 18 + TS, Vitest/RTL; Playwright.

**Spec:** `docs/superpowers/specs/2026-12-08-596-employee-monthly-export-design.md`

## Global Constraints

- Repo-Regeln aus `CLAUDE.md` (öffentliches Repo: erfundene Namen; F-026; Exporter-Regeln „Exporte, Journal, Berichte“: Summenzeilen aus `get_monthly_target/actual`, Spalten 1–16, `save_workbook`, Formelschutz, `practice_display_name`, Fix-Modus #377 2b; Rechtsbelege ohne cutoff = voller Monat).
- Kein neuer Rechenpfad, kein neues Layout. Nie Daten anderer Personen in der Datei. Kein Parameter für eine fremde `user_id`.
- Endpunkt: `GET /api/journal/me/export?month=YYYY-MM&format=pdf|xlsx|ods`, `get_current_user`. `month` ungültig → 422; `format` ungültig → 422.
- Gesundheitsdaten: `include_health_data = not request.state.is_impersonating` (wie `GET /journal/me`, Security-Review 2026-10-26); kein `_audit_health_export` (eigene Daten) — Entscheidung im Code kommentieren.
- Dateiname: `PraxisZeit_Monat_<YYYY>-<MM>_<Nachname>.<ext>`; Nachname auf `[A-Za-z0-9_-]` reduziert (Umlaute ä→ae, ö→oe, ü→ue, ß→ss; alles andere → `_`; leer → `Mitarbeiter`). Header wie Admin-Exporte (`attachment; filename="…"; filename*=UTF-8''…`).
- Monat außerhalb des Beschäftigungsfensters: Datei wird trotzdem erzeugt (Blatt mit Nullen) — gleiches Verhalten wie der Admin-Export für eine aktive Person; in Docstring + Handbuch festhalten.
- Rate-Limit wie Admin-Exporte: `@limiter.limit("20/minute")`.
- Code-Navigation mit PindeX (`mcp__pindex__*`). Backend-Tests im Container (`~/work/pz-scratch/pt.sh`).

## Review Focus

1. **Impersonation („Login als“)**: Krank-Tage maskiert („Abwesenheit“), Nachtarbeit „–“. Test in Task 2 (`test_export_masks_health_data_under_impersonation`).
2. **Ausgeblendete Person bzw. `track_hours=False`** lädt den eigenen Export: Datei mit eigenem Blatt, kein 500. Test in Task 2 (`test_hidden_user_gets_own_sheet`).
3. **Monat ohne Einträge / vor Eintritt**: 200 mit Datei. Test in Task 2 (`test_month_without_data_returns_file`).
4. **Nachname mit Umlaut/Leerzeichen/Anführungszeichen** im Header: kein Header-Bruch. Test in Task 2 (`test_filename_is_ascii_safe`).
5. **Doppelklick auf den Knopf**: kein Doppel-Download — Knöpfe während des Ladens gesperrt. Test in Task 3.

---

### Task 1: Personenfilter in den drei Monats-Exportern

**Files:**
- Modify: `backend/app/services/export_service.py` (`generate_monthly_report`, `generate_monthly_report_pdf`)
- Modify: `backend/app/services/ods_export_service.py` (`generate_monthly_report`)
- Test: `backend/tests/test_596_employee_monthly_export.py` (neu)

**Interfaces:**
- Produces: alle drei Funktionen erhalten das Schlüsselwort-Argument `only_user: User | None = None`. Gesetzt → `users = [only_user]` (statt `export_users`/`_get_active_users`); `tenant_id` muss dann `only_user.tenant_id` sein (sonst `ValueError`). Sonst unverändert.

- [ ] **Step 1: Failing tests.** Zwei MA im selben Mandanten (erfundene Namen „Petra Schulz“, „Jonas Brandt“) mit je einem Zeiteintrag im Monat; ein dritter in einem anderen Mandanten.
  - `test_xlsx_only_user_has_single_sheet`: `openpyxl.load_workbook(generate_monthly_report(db, y, m, tenant_id=t, only_user=petra))` → genau ein Blatt; „Brandt“ in keiner Zelle.
  - `test_ods_only_user_has_single_table`: per `odf.opendocument.load` → eine Tabelle, „Brandt“ nicht im Text.
  - `test_pdf_only_user_contains_only_that_person`: `monkeypatch.setattr(reportlab.platypus, 'Table', Spy)` (Muster aus `tests/test_498_pdf_layout.py`) → alle Zelltexte ohne „Brandt“, mit „Schulz“.
  - `test_only_user_sums_equal_admin_export`: Soll/Ist/Saldo-Summenzeilen im XLSX-Blatt von Petra mit `only_user` == im Gesamtexport.
  - `test_only_user_tenant_mismatch_raises`: `tenant_id` ≠ `only_user.tenant_id` → `ValueError`.
- [ ] **Step 2: Rot** — `~/work/pz-scratch/pt.sh tests/test_596_employee_monthly_export.py`.
- [ ] **Step 3: Implementieren** (je Funktion nur die Personenauswahl ändern; Docstring ergänzen).
- [ ] **Step 4: Grün** + bestehende Export-Tests: `tests/test_audit_1107_exports.py tests/test_498_pdf_layout.py tests/test_497_498_export_day_rows.py tests/test_export_employment_window.py tests/test_export_uncredited_column.py`.
- [ ] **Step 5: Commit** `feat(export): Monats-Exporter mit Personenfilter (#596)`.

### Task 2: Endpunkt `GET /api/journal/me/export`

**Files:**
- Modify: `backend/app/routers/journal.py`
- Test: `backend/tests/test_596_employee_monthly_export.py`

**Interfaces:**
- Consumes: Task 1 `only_user`.
- Produces: `GET /api/journal/me/export?month=YYYY-MM&format=pdf|xlsx|ods` → `StreamingResponse`; Media-Types wie `routers/reports.py` (`/export`, `/export-ods`, `/export-pdf`). Hilfsfunktion `_safe_filename_part(name: str) -> str` (Regel aus Global Constraints). `month` per `parse_year_month` (`app.services.date_filters`), `ValueError` → 422 „Ungültiges Monatsformat (YYYY-MM erwartet)“; `format: Literal["pdf", "xlsx", "ods"]`. Route vor einer evtl. kollidierenden Route registrieren (`/journal/me` ist exakt, kein Konflikt erwartet). `db.close()` vor dem Streamen (F-053).

- [ ] **Step 1: Failing tests** (Client mit `get_current_user` = Mitarbeiter, Muster `tests/test_security_review_2026_10_26.py` bzw. `tests/test_issue_514_impersonation_absence_mask.py` für Impersonation):
  - `test_export_each_format_contains_only_self` (parametrisiert pdf/xlsx/ods): 200, Content-Type passt, Dateiname `PraxisZeit_Monat_2026-11_Schulz.<ext>`, Inhalt ohne „Brandt“.
  - `test_export_shows_own_sick_day_in_clear`: Krank-Tag erscheint als „Krank“ (XLSX-Label laut `export_service._absence_export_label` mit `include_health_data=True`).
  - `test_export_masks_health_data_under_impersonation`: mit `request.state.is_impersonating=True` → „Abwesenheit“, kein „Krank“.
  - `test_invalid_month_is_422` (`2026-13`, `abc`) und `test_invalid_format_is_422` (`docx`).
  - `test_requires_login_401`: ohne Override → 401.
  - `test_other_tenant_data_never_included`: MA im fremden Mandanten mit gleichem Monat → Datei nur eigene Person (F-026).
  - `test_hidden_user_gets_own_sheet`: `is_hidden=True` → 200, eigenes Blatt.
  - `test_month_without_data_returns_file`: Monat vor Eintritt → 200.
  - `test_filename_is_ascii_safe`: Nachname `Müller-Lüdenscheidt "X"` → `filename="PraxisZeit_Monat_2026-11_Mueller-Luedenscheidt__X_.xlsx"` und `filename*=UTF-8''…` vorhanden.
  - `test_no_health_export_audit_row`: nach Export keine `TimeEntryAuditLog`-Zeile mit `action == "health_export"`.
- [ ] **Step 2: Rot.** **Step 3: Implementieren.** **Step 4: Grün** (+ `tests/test_security_review_2026_10_26.py tests/test_deployment_mode.py`).
- [ ] **Step 5: Commit** `feat(journal): eigene Monatsübersicht als PDF/Excel/ODS herunterladen (#596)`.

### Task 3: Download-Knöpfe im Journal (Frontend)

**Files:**
- Create: `frontend/src/components/MyMonthExportButtons.tsx`, `frontend/src/components/MyMonthExportButtons.test.tsx`
- Modify: `frontend/src/components/MonthlyJournal.tsx` (in der Sticky-Leiste neben `MonthSelector`: `{!isAdminView && <MyMonthExportButtons month={selectedMonth} />}`)

**Interfaces:**
- Consumes: Task 2 Endpunkt.
- Produces: `export default function MyMonthExportButtons({ month }: { month: string })` — Beschriftung „Herunterladen:“ + drei Knöpfe „PDF“, „Excel“, „ODS“ (`aria-label` „Monatsübersicht als PDF herunterladen“ usw.). Klick → `apiClient.get('/journal/me/export', { params: { month, format }, responseType: 'blob' })`, Dateiname aus `Content-Disposition` (Fallback `PraxisZeit_Monat_${month}.${ext}`), Download per Objekt-URL wie `pages/admin/Reports.tsx`. Während des Ladens alle drei gesperrt. Fehler → `toast.error(getErrorMessage(err, 'Die Monatsübersicht konnte nicht heruntergeladen werden'))` (Blob-Fehlerantworten: falls `getErrorMessage` Blobs nicht liest, Fallback-Text reicht).

- [ ] **Step 1: Failing vitest:** Klick „Excel“ ruft `apiClient.get` mit `('/journal/me/export', { params: { month: '2026-11', format: 'xlsx' }, responseType: 'blob' })`; „PDF“ → `format: 'pdf'`; „ODS“ → `'ods'`; während offenem Promise sind alle Knöpfe `disabled`; Fehler → `toast.error` aufgerufen. `MonthlyJournal` zeigt die Knöpfe nur bei `isAdminView={false}` (bestehende MonthlyJournal-Tests nicht brechen; ggf. ein Test dort).
- [ ] **Step 2: Rot** — `npx vitest run src/components/MyMonthExportButtons.test.tsx --pool=threads`.
- [ ] **Step 3: Implementieren** (Tailwind wie Nachbarknöpfe der Leiste: `text-xs px-2 py-1 rounded-sm border …`).
- [ ] **Step 4: Grün** + MonthlyJournal-Tests + `npx tsc --noEmit` + eslint der geänderten Dateien.
- [ ] **Step 5: Commit** `feat(journal): Knöpfe „Herunterladen“ im Journal der Mitarbeitenden (#596)`.

### Task 4: E2E-Spec

**Files:**
- Create: `e2e/tests/employee/journal-export.spec.ts`

- [ ] **Step 1:** Spec „Mitarbeitende laden Monatsübersicht“: als Mitarbeiter (bestehende Login-Fixtures/Helfer aus `e2e/tests/employee/journal.spec.ts`) Zeiterfassung → Tab „Journal“, `page.waitForEvent('download')` beim Klick auf „Excel“ → `download.suggestedFilename()` matcht `/^PraxisZeit_Monat_\d{4}-\d{2}_.+\.xlsx$/`; dasselbe für „PDF“ (`.pdf`). Locators in `<main>` scopen.
- [ ] **Step 2:** `cd e2e && npx tsc --noEmit` grün. Lauf gegen einen Docker-Stack erfolgt in der Gesamtprüfung (Controller).
- [ ] **Step 3: Commit** `test(e2e): Mitarbeitende laden Monatsübersicht (#596)`.

### Task 5: Doku-Sync + Screenshot

**Files:**
- Modify: `frontend/src/handbuch/content/mitarbeitende.ts` (Abschnitt `journal-monat`: Schritt zum Herunterladen — [[PDF]], [[Excel]], [[ODS]]; Inhalt = Monatsblatt wie bei der Praxisleitung, voller Monat; Krank-Tage im Klartext; auch für Monate ohne Einträge)
- Generate: `cd frontend && npm run handbuch:md`
- Modify: `docs/handbuch/CHEATSHEET-MITARBEITER.md` + byte-identisch `frontend/public/help/CHEATSHEET-MITARBEITER.md`; `frontend/src/components/DocViewer.tsx` (Kurzanleitung Mitarbeitende, eine Zeile); `frontend/src/constants/helpContent.tsx` (Kontexthilfe Journal, falls vorhanden; sonst Zeiterfassung)
- Modify: `CLAUDE.md` (Abschnitt „Exporte, Journal, Berichte“: eine Zeile zu `only_user` + `/journal/me/export`)
- Screenshot: `bash e2e/handbuch/run.sh all`, `cd e2e && npx tsx handbuch/capture.ts` (nur nötig: `ma-journal`), Kontaktseite `e2e/handbuch/contact-sheet.png` ansehen, `run.sh down`.

- [ ] **Step 1:** Texte, `npm run handbuch:md`, `npx vitest run src/handbuch src/components/DocViewer.test.tsx --pool=threads`.
- [ ] **Step 2:** `bash scripts/check-doc-sync.sh all` → nur `handbuch_pzweb` darf abweichen (eigener pzweb-PR).
- [ ] **Step 3:** Screenshot neu aufnehmen, prüfen, aufräumen.
- [ ] **Step 4: Commit** `docs: eigene Monatsübersicht herunterladen (#596)`.
