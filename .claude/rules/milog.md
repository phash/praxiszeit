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

# Minijob/MiLoG (#377)

- **Baustein 1+3:** Opt-in `milog_working_time_account` (Migration `062`, seit `075` im Vertrags-Snapshot, je Monat über `calculation_service.month_contract`). `app/core/minimum_wage.py` = datumsabhängiger Mindestlohn (13,90 ab 2026, 14,60 ab 2027; neue Stufe chronologisch, nie raten) → `/api/system/info` (Leak-Guard `test_deployment_mode.py`). `app/services/milog_service.py` (reine Lese-Schicht): `agreed_monthly_hours(db, user, ref_date, wh_changes)` = vereinbarte Monatszeit des Monats laut Snapshot (2a, Migration `063`/`075`, 0/leer → NULL) sonst flach `weekly_hours × 13/3`; `milog_50_check` (Ist über agreed > agreed/2 → `MILOG_ACCOUNT_50`); `settlement_aging` (FIFO über `get_overtime_history_detailed` `actual−target`, seedet letzten `YearCarryover`, `overdue = age>12`). Alle Warnungen weich.
- **`settlement_aging` bekommt IMMER den Saldo-Stichtag** (`cutoff_date=cutoff`, #313) — an beiden Pull-Flächen `dashboard.get_overtime_account` und `admin_users.users_overview` (sonst Phantom-Defizit, `MILOG_SETTLEMENT_DUE` unterdrückt).
- **`agreed_monthly_hours` steuert NUR die 50-%-Prüfung, NIE das `settlement_aging`** — Aging bleibt SOLL-basiert (`actual − target`); NICHT auf agreed umbauen (Urlaub/Feiertage würden sonst vom Konto abgebucht). (→ docs/CLAUDE-HISTORIE.md#milog)
- **Baustein 2b festes Monats-Soll (Migration `065`):** `use_fixed_monthly_target` (seit `075` im Snapshot) nur mit `agreed_monthly_hours > 0` + `track_hours=True` + `milog_working_time_account=True` — geprüft am Snapshot der NEUEN Zeile (`admin_users._contract_rule_error`, 400); `PUT /admin/users/{id}` lehnt alle fünf Vertragsfelder mit 400 ab. Helper in `calculation_service.py`: `fixed_monthly_target(db,user,y,m,wh_changes)` (pro-rata bei Ein-/Austritt), `fixed_month_credit(db,user,y,m,...)` (Feiertag + VACATION/PAID_LEAVE auf geplantem Tag `hours_<wd>` → Ist; SICK/TRAINING laufen über `credited_absences`), `fixed_month_unpaid_reduction(...)` (OTHER mindert das Soll). Parallelpfade verzweigen je Monat über `month_contract(...).fixed_mode` (`MonthContract`): `get_range_target`/`get_range_actual`, `get_overtime_account`, `get_ytd_summary`, `get_overtime_history_detailed` (delegieren an `get_monthly_target`/`get_monthly_actual`), Datei-Exporte, `journal_service`-Summary. **Neue Soll/Ist-Fläche → Modus-Branch mitziehen.** Teilzeiträume (Wochen) = Differenz aufgelaufener, nicht fallender Monatswerte (`_fixed_month_cumulative_series`; Σ Wochen = Monat, nie negativ, gerundet werden die aufgelaufenen Werte — `test_fixed_mode_week_slices.py`); Konto/Verlauf/YTD summieren ungerundet (`_monthly_exact`), nie `get_monthly_*` aufsummieren. Bekannte Grenze: ein ganzer Ausfallmonat deckt nur den geplanten Anteil.
- **Warnflächen (alle mitpflegen):** Push `clock_out` + `create_time_entry` + `update_time_entry`; Pull `dashboard.get_overtime_account` (`OvertimeAccount.milog_warnings`) + `users-overview` (`AdminUserOverview.milog_warnings`, `is_current_year`). `MILOG_MONTHLY_EXCEEDED` (`milog_service.monthly_exceeded_check`) an denselben 5 Call-Sites, gegatet über den Monatsvertrag (`milog_service.month_has_account` = `calculation_service.month_contract(...).milog_working_time_account` UND Stundenzählung im Monat; Push-Flächen über `time_entries._milog_account_in_month(db, user, entry.date)`, Pull-Flächen dieselbe Regel), nie über `user.milog_working_time_account`. Frontend: `showArbzgWarnings`, `systemStore.getMinimumWage`, `UserForm`, `Settings`, `Users.tsx`/`Dashboard.tsx`-Badges. Warntext „sofern zur Mindestlohnhöhe vergütet". **`UserListResponse` trägt `milog_working_time_account`, `child_sick_days_per_year`, `agreed_monthly_hours`, `use_fixed_monthly_target`** (sonst Edit-Reset).
