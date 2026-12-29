---
paths:
  - "backend/app/routers/shift_planning.py"
  - "backend/app/services/{shift_*,rotation_service}.py"
  - "backend/app/models/shift*"
  - "backend/tests/*shift*"
  - "backend/tests/*rotation*"
  - "frontend/src/components/shiftplanning/**"
  - "frontend/src/components/ShiftTodayCard*"
  - "frontend/src/pages/**/ShiftPlanning*"
  - "frontend/src/api/shiftPlanning*"
  - "frontend/src/utils/shiftRotation*"
  - "e2e/**/*shift*"
  - "docs/SCHICHTPLANUNG.md"
---

# Schichtplanung (#305)

- **Feature-Flag `shift_planning_enabled`, Default AUS, reines Planungs-Artefakt:** an DREI Stellen (`admin_settings.py` `_ALLOWED_SETTINGS`+`_BOOL_SETTINGS`, `main.py::system_info()` Default `false` nie 500, `frontend/src/stores/systemStore.ts` `isShiftPlanningEnabled()` `=== true`); Router `app/routers/shift_planning.py` hinter `require_shift_planning_enabled` → 404. **Entkoppelt** von TimeEntry/Absence/Berechnung — nie ins Calc-Modell einhängen. Tabellen (Migrationen `053`/`054`/`055`/`070`) mit RLS + F-026, Cascades OHNE `passive_deletes`. Doku `docs/SCHICHTPLANUNG.md` + `DocViewer.tsx`. (→ docs/CLAUDE-HISTORIE.md#schicht)
- **Pläne im Wechsel (#607, Migration 079):** `shift_plans.rotation_weeks/_position/_anchor_date` (alle oder keines, Stichtag Montag). „Gilt an d“ NUR über `shift_planning_service.is_plan_active_on` / `plan_active_filter` (SQL-Zwilling mit dialektgerechter Ganzzahl-Arithmetik — SQL-`/` und `%` runden Richtung null; Paritätstests `test_shift_rotation.py` + `test_shift_rotation_pg.py`), Frontend-Zwilling `utils/shiftRotation.ts` (Falltabelle `tests/shift_rotation_cases.py` = `shiftRotationCases.ts`); Sichtbarkeit über `is_plan_in_force_on` (freie Woche bleibt sichtbar). Nie gerade/ungerade KW.
- **Einweisungen (M2d):** `GET/PUT /qualifications`, `GET /me/qualifications`; nur weiche Warnung (`qualified`, `unqualified_slot_ids`). UI `QualificationMatrix.tsx`, `SlotDialog`, `MyQualificationsCard`.
- **KW-Planung + Auto-Generierung (M2):** „aktiv heute" = `shift_planning_service.is_plan_active_on(plan,d)` / `plan_active_filter(d)`. `app/services/shift_planning_generator.py` (`POST /plans/{id}/generate`) liest nur (Abwesenheiten, Feiertage/`free`-Tage → `skipped_slot_ids`, Einweisungen = hier harte Bedingung, Planungs-Wochentage, Einteilungen anderer am Zieltag geltender Pläne, `weekly_hours`, `get_overtime_account`, `_within_employment_window`), schreibt nur `shift_assignments`. Detail über `_build_plan_detail(db,tid,plan,is_admin)`.
- **Freigabe + PDF-Aushang (#443/#452):** Sichtbarkeit nur über `shift_planning_service.is_plan_visible_to(plan, d, is_admin)` (`shift_plans.visible_to_employees`; `duplicate_plan` erbt sie nicht); MA-Seite filtert NICHT clientseitig auf `active_today` (`shift-planning-visibility.spec.ts`). PDF `GET /plans/{id}/export.pdf` = `app/services/shift_plan_export_service.py` (nicht `export_service.py`), reine Funktion über `_build_plan_detail` ohne `db`, keine Einweisungs-Flags, `escape_pdf_text`, `practice_display_name`. Hinweis-Marker **`»`** (U+00BB, nicht `↳`) in `WeekGrid.tsx`, PDF, `ShiftTodayCard.tsx`.
- **`PUT /slots/{id}` (und Arbeitsplatz/Plan-Updates) sind Vollersatz:** Nutzlast immer vom geladenen Objekt ausgehend bauen, nur Geändertes überschreiben — nie Feld für Feld aufzählen (verlor `note`, `sort_order` in `WorkstationManager.tsx`; `api/shiftPlanning.ts::updatePlan`, #461).
