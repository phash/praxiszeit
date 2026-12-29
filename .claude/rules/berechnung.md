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

# Berechnung Soll/Ist/Saldo

- `get_weekly_hours_for_date()` **immer** pro Tag – nie `user.weekly_hours` direkt.
- **Überstundenausgleich:** Soll bleibt, Ist=0h (NICHT Soll reduzieren!).
- **net_hours Floor:** kann nicht negativ werden (max(0, ...)).
- **Saldo-Stichtag „bis heute" (#313):** `calculation_service.get_soll_cutoff_date(db, user)` = heute, wenn heute ein ausgestempelter `TimeEntry` existiert, sonst gestern. `get_monthly_target/actual/balance(up_to_date=…)`, `get_overtime_account/history(cutoff_date=…)`, `get_ytd_summary(cutoff_date=…)`: `None` = voller Monat; Ausnahme `get_ytd_summary`: `None` = bis heute, in anderen Jahren immer bis 31.12. (der Stichtag wirkt nur im laufenden Jahr). Live-Anzeigen nutzen den Stichtag (`/admin/reports/monthly?soll_basis=bis_heute|monatsende`); **Rechtsbelege ohne cutoff:** `journal_service`, alle Datei-Exporte, Jahresabschluss/`YearCarryover`. `get_overtime_history` bleibt bitgleich zu `get_overtime_account` (`test_history_matches_account_with_cutoff`).
- **`half_day` halbiert auch das Soll nur (Tiefen-Review #1):** ganztägiger Abwesenheitstyp mit `half_day=True` zieht 0,5 × Tagessoll ab — in allen 4 Soll-Schleifen über `calculation_service._day_soll_contribution(...)` (Sondertagsfaktor danach multipliziert). Neue Soll-Schleifen nutzen den Helper.
- **Beschäftigungsfenster (#193/#195):** `calculation_service._within_employment_window(user, d)` filtert das Soll (`get_monthly_target`, `get_overtime_account` innere Schleife, `get_ytd_summary`), das Ist (`get_monthly_actual`/`get_overtime_account`/`get_ytd_summary`) und die Betriebsferien-Buchung — neue Per-Tag-/Buchungsregeln (vgl. #146) an allen Stellen. `get_daily_target_for_date` kennt das Fenster bewusst NICHT (Aufrufer-Sache, ~20 Stellen). Budget- UND Verbrauchsseite fenstern (`get_vacation_account`, Re-Split `closure_split_service.py`; `test_resplit_employment_window.py`). Zeiteintrags-Schreibpfade → 400 außerhalb (`time_entries._assert_within_employment_window`); der XLS-Import überspringt sichtbar (`xls_import_service.employment_window_skip_reason`, „Wird übersprungen — …“; `test_gesamtreview_xls_employment_window.py`). (→ docs/CLAUDE-HISTORIE.md#berechnung)
- **Ist-Gutschrift folgt der Soll-Struktur (`credit_day_weight`, „Fund K", 1.18.0):** SICK/TRAINING senken das Soll nicht, ihre `hours` gehen ins Ist — immer gewichtet mit `calculation_service.credit_day_weight(d, holiday_dates, special_cfg)` (Wochenende/Feiertag 0, Sondertag laut `special_day_mode` — half_day 0,5 / free 0 —, verkürzter Tag `min(t, X) ÷ t`, sonst 1,0; `credit_day_weight(d, holiday_dates, special_cfg, daily_target=t)` mit dem UNGEWICHTETEN Snapshot-Soll t, t = 0 → 0). An allen fünf Gutschrift-Flächen: `get_range_actual` (→ `get_monthly_actual`), `get_overtime_account`, `get_overtime_history_detailed` (speist MiLoG-Fälligkeit), `get_ytd_summary`, Tagesschleife `journal_service`. Kein Deckel aufs Tagessoll („kein Soll, keine Gutschrift"). Neue Fläche → Helper, nie inline `if feiertag`; Datei-Exporte bauen das nicht nach (Summenzeilen s. Exporte). Rechtsgrund § 4 Abs. 2 EntgFG. (→ docs/CLAUDE-HISTORIE.md#berechnung)
- **Bundesland-Wechsel = `holiday_service.resync_state` (B9):** erzeugt die Feiertage ALLER Jahre neu, für die der Mandant welche hatte oder Daten hat (`data_years`, + laufendes/nächstes), in einer Transaktion; geänderte Jahre → `stale_year_closing_warning` → `warning` der Antwort. Nie `delete_all_holidays(source="workalendar")` + `sync_current_and_next_year` allein (leerte Vorjahre still).
- **Feiertage für jedes Jahr mit Daten (R1-B1-01):** `sync_current_and_next_year` (Start + Scheduler 03:05, on-prem) füllt jedes Jahr ganz ohne gesetzliche Feiertage zwischen frühestem und spätestem Datenbestand (Eintrag, Abwesenheit, `first_work_day`); Jahre mit Feiertagen bleiben unverändert, abgeschlossene nur Log-Warnung (`skipped_closed_years`), füllen erst über erneutes Speichern des Bundeslands. autoflush ist aus → vor der Lückenprüfung `flush` (sonst doppelte Zeilen, PG `uq_tenant_holiday_date`). Tests `test_holiday_sync_data_years.py`, `test_holiday_sync_data_years_pg.py`.
- **Stempelkarte „x von y h heute“ (#494):** `/time-entries/clock-status`: `today_net_minutes` (abgeschlossene Einträge über `presence_service.credited_minutes` + laufender angerechnet wie beim Ausstempeln, `_running_credited_minutes` = `utils/workBlocks.ts::runningCreditedMinutes`), `today_target_hours` aus **`calculation_service.get_day_presence_target`** (ganztägige Abwesenheit/Feiertag/Fenster → 0, Halbtag ×0,5, verkürzter Tag `min(t, X)` über `special_day_target`; dazu `today_special_day_label`, nur bei Tagessoll > 0) — **nie in Saldo, Exporte oder Journal einspeisen.** `elapsed_minutes` ist nur der Timer des offenen Eintrags.
- **Wochenrechnung = `calculation_service.get_week_summary(db, user, any_day, cutoff)` (#500)** für `/admin/reports/weekly` UND `/dashboard/weekly-overview` (gleiche Zahlen). Mehrere Wochen: `get_week_summaries` (eine Kontoberechnung über `get_overtime_accounts`) — nie `get_week_summary` in einer Schleife.
- **Admin-Benutzerübersicht `GET /api/admin/users-overview` (#194):** Urlaub + JTD-Überstunden je MA in EINEM Call, `require_admin` + F-026, Filter `include_inactive/include_hidden` wie `list_users`.
