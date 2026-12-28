---
paths:
  - "backend/app/routers/**"
  - "backend/app/services/**"
  - "backend/app/models/**"
  - "backend/app/schemas/**"
  - "backend/alembic/**"
  - "backend/tests/**"
  - "frontend/src/pages/**"
  - "frontend/src/components/**"
  - "frontend/src/hooks/**"
  - "frontend/src/utils/**"
  - "docs/{BERECHNUNGEN,GLOSSAR}.md"
---

# Exporte, Journal, Berichte

- **Abwesenheits-TAGE tagebasiert zählen, NIE `Σh ÷ Tagessoll` (F-Review):** `export_service`/`ods_export_service` über `calculation_service.absence_days(db, user, <absences>)` bzw. `get_vacation_account(...)["used_days"]` wie `reports.py` (sonst falsche §16-Belege bei Tagesplan/Halbtag/`track_hours=False`).
- **Detailsheets: Abwesenheiten je Tag als LISTE, drei Exporter parieren:** `_group_by_date` → `{date: [Absence,…]}` in allen Grids (XLSX + `ods_export_service._monthly_sheet`/`_yearly_employee_sheet`), nie `{date: a}` (Misch-Tag-Verlust). Tagesende = `max(e.end_time …)`, nicht `entries[-1].end_time`. `journal_service._ABSENCE_TYPE_MAP` + Frontend `MonthlyJournal.tsx` (Label/Farbe/`JournalDay.type`-Union) führen ALLE `AbsenceType` inkl. `PAID_LEAVE`. User-Freitext (Note, Custom-Reason-Label) IMMER durch `neutralize_spreadsheet_formula` (entfernt Steuerzeichen; den Formelschutz macht seit S2-7 der Zelltyp: XLSX speichern NUR über `export_service.save_workbook` → `harden_text_cells` = Textzelle + `quotePrefix`, ODS `_str_cell` = value-type string; kein sichtbares Apostroph, `formula_prefixed` nur für untypisierte Senken). Neuer Absence-Typ/Spalte → alle drei Exporter + Frontend-Journal.
- **Summenzeilen ziehen Soll/Ist aus dem `calculation_service` (1.18.0):** „Soll-/Ist-Stunden Monat|Jahr" + „Saldo" in XLSX-Monats-/Jahres-Mitarbeiterblatt, PDF-Monat, ODS-Monatsblatt immer aus `get_monthly_target`/`get_monthly_actual` (Jahr: Σ 12 Monate); `total_net`/`total_target` **nicht wieder anschließen**. Tagesspalte „Netto (Std)" bleibt Stempelzeit. Der klassische Jahresbericht (`generate_yearly_report_classic`, `/export-yearly-classic`, Brutto-Modell, auch nicht #377-modus-angepasst) wird NICHT angeglichen. `test_audit_20260731_export_ist.py`. (→ docs/CLAUDE-HISTORIE.md#exporte)
- **Tagesspalte „Differenz“ = Saldo-Aussage (#497):** je Tag `Netto + calculation_service.credited_absence_hours(day_absences, d, holiday_dates, special_cfg) − Soll` (XLSX/PDF/ODS, Monat + Jahres-Mitarbeiterblatt; auch Monatsjournal). „Netto (Std)“ = `net_hours`; Rohstempel nur in der angehängten Spalte „Gestempelt (Von–Bis)“ (PDF „Gestempelt (Anwesenheit)“, A2-4). Σ Tages-Differenz = Saldo, außer Fix-Modus (#377 2b), Überlappung, laufender Eintrag, Tage außerhalb des Fensters. `test_497_498_export_day_rows.py`.
- **Spalten der §16-Exporte (#498):** Von/Bis = RAHMEN des Tages; angehängt 11 „Unterbrechung (Min)“ + 12 „Zeiteinträge“ aus `export_service.day_work_blocks` (Intervall-Vereinigung); Spalte 13 „Nicht angerechnet (Min)“, dahinter 14 „Gestempelt (Von–Bis)“, 15 „Anwesenheit laut Stempel (Std)“ (> 10 h markiert), 16 „Pausenausnahme (§4 ArbZG)“ aus `export_service.day_stamps` (A2-4; Monat + Jahres-Mitarbeiterblatt, XLSX = ODS), Spalte 16 ist die letzte; PDF: 12. „Nicht angerechnet“, 13. „Gestempelt (Anwesenheit)“, §4-Grund in „Bemerkung“. Neue Spalten nur HINTER der letzten anhängen (Kundenauswertungen); Füllungen/Zellverbindungen reichen bis `EXPORT_LAST_COLUMN` (Spalte P). PDF-Zellinhalte testen mit `monkeypatch.setattr(reportlab.platypus, 'Table', Spy)`.
- **PDF-Layout (B7):** `splitInRow` der Monatstabelle NUR für Zeilen höher als eine Seite (sonst LayoutError → 500), diese Zeile `VALIGN TOP`; Fußzeile Name · Monat · Seite je Person (`_MonthlyReportDoc`), Zusammenfassung `KeepTogether`. Aushang: U+00A0 in Namen nur, wenn sie in die Spalte passen (`_name_markup`).
- **Praxisname/Anschrift auf Ausdrucken (#495):** `practice_name_service.practice_display_name(tenant)` / `practice_display_address(tenant)` — nie `Tenant.name` (on-prem Platzhalter `Default`, slug `default`), nie `settings.PRACTICE_NAME`/`settings.PRACTICE_ADDRESS` direkt (SaaS = Betreiberwert). Platzhalter → `PRACTICE_NAME`/`PRACTICE_ADDRESS` (conf `[practice] name` bzw. `.env`), sonst Mandantenwerte/`billing_address_parts`; keine Migration (#435). Tabellen zusätzlich `neutralize_spreadsheet_formula`. Ändern = conf + Dienstneustart (kein Menü „Einstellungen → Praxis“).
- **Eigene Monatsübersicht (#596):** `GET /api/journal/me/export?month=&format=pdf|xlsx|ods` ruft dieselben Monats-Exporter mit `only_user=current_user` (+ `tenant_id`) — nie ein Parameter für fremde Personen; voller Monat ohne Stichtag, Datei auch ohne Einträge/außerhalb des Fensters. Eigene Krank-Tage Klartext, unter „Login als“ (`request.state.is_impersonating`) maskiert; bewusst kein `_audit_health_export` (eigene Daten). Frontend `MyMonthExportButtons.tsx` (Journal, nur MA-Ansicht).
- **`JournalTimeEntry` ist ein `response_model`** — fehlende Felder filtert FastAPI still weg; neues Journal-Feld braucht `journal_service` UND `schemas/journal.py` (Beispiel `raw_start_time`/`raw_end_time`).
- **Monatsjournal an Wochenend-/Feiertagen (#479):** graue Zeilen haben die Aktionsspalte; der Admin-Direktweg `POST /absences` bucht dort NIE (`create_absence` filtert `weekday() < 5` + Feiertage) → Typ-Select nur „Arbeit", `handleAdminSave`/`handleAdminAdd` brechen ab, BEVOR etwas gelöscht wird. Jede vom Server abgelehnte Konstellation braucht den Guard VOR dem DELETE. `switchingToWork` nur ohne `editingEntryId`.
- **Export Multi-Entry:** mehrere Einträge pro Tag werden korrekt exportiert.
