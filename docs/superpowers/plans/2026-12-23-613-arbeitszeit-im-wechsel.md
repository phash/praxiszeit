# #613 Soll-Arbeitszeit im Wechsel — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Eine Verlaufszeile kann einen Wechsel über N Wochen (2–12) tragen; jede Rechnung nutzt an jedem Tag die Zykluswoche dieses Tages.

**Architecture:** Neue JSON-Spalte `working_hours_changes.rotation` (Migration 080). `get_schedule_for_date` löst die Zykluswoche auf und liefert eine gewöhnliche `Schedule` (Tageswerte/Blöcke der Woche) plus `Schedule.rotation` (Wechsel samt Wochenindex). Die übrigen Spalten der Zeile tragen das Mittel. Der Schreibweg nimmt `rotation` an; `run_change` vergleicht bei Wechsel je Datum statt je Wochentag.

**Tech Stack:** FastAPI/SQLAlchemy/Pydantic v2, Alembic, React 18 + TS, Vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-23-613-arbeitszeit-im-wechsel-design.md`

## Global Constraints

- N = 2–12 (`shift_planning_service.ROTATION_MIN_WEEKS/MAX_WEEKS`), Zykluswoche = `((d − anchor).days // 7) % N` über `shift_planning_service.rotation_week_of` (Frontend `rotationWeekOf`), nie gerade/ungerade KW.
- `anchor` wird serverseitig auf den Montag normiert (`week_monday`).
- `hours` je Woche immer gefüllt (Mo–Fr, 6 Nachkommastellen); Blockmodus leitet sie mit `derive_targets` ab. Alle Wochen im selben Modus.
- Mittel: `weekly_hours` = Zyklussumme ÷ N, `hours_*` = Mittel je Wochentag, `use_daily_schedule = true`, `blocks = NULL`, `work_days_per_week` = gerundetes Mittel der Tage mit Soll, mindestens 1.
- Neben `rotation` gesendete `weekly_hours`, `hours_*`, `blocks` → 422.
- Ohne Wechsel bleiben alle Zahlen, Texte und Protokolle byte-gleich; ohne Wechsel auf beiden Seiten läuft `run_change` exakt den bisherigen Pfad.
- Kein zweiter Auflösungsweg neben `get_schedule_for_date`. Abgeschlossene Jahre nie neu rechnen.
- Berichtstext (kurz, PDF): `Ø 30,0 h im Wechsel über 2 Wochen ab 14.12.2026: Woche 1 34,0 h, Woche 2 26,0 h`; lange Form nennt je Woche Tagesplan bzw. Blöcke. Datei = Bildschirm (wortgleich).
- Repo öffentlich: nur erfundene Namen (Petra Schulz, Jonas Becker).

## Review Focus

- Datum vor dem Stichtag / Wirkungsdatum mitten in der Woche: Zykluswoche läuft rückwärts lückenlos weiter (Test in Task 2).
- Jahreswechsel 2026/27 (KW 53): Woche zählt nach Tagen, nicht nach KW (Task 2).
- Kaputtes `rotation`-JSON in der DB: Rückfall aufs Mittel, Log-Warnung, kein 500 (Task 2).
- Zurück vom Wechsel auf feste Woche + Löschen einer Wechselzeile: Neukappung nur der Daten, deren Blöcke sich ändern; Anlegen+Löschen hebt sich byte-gleich auf (Task 5).
- Gleicher Wechsel mit um ganze Zyklen verschobenem Stichtag gilt als „keine Änderung“ (Task 4).

---

### Task 1: Migration 080 + Modell

**Files:** Create `backend/alembic/versions/2026_12_23_1200-080_wh_change_rotation.py`; Modify `backend/app/models/working_hours_change.py`; Test `backend/tests/test_080_rotation_migration.py`

- [ ] Test: Modell hat Spalte `rotation` (JSON, `none_as_null`), Migrationsdatei hat `revision="080_wh_change_rotation"`, `down_revision="079_shift_plan_rotation"`, Downgrade enthält eine Prüfung, die bei `rotation IS NOT NULL` mit `RuntimeError` abbricht.
- [ ] Implement: `rotation = Column(JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql"), nullable=True)`; upgrade `op.add_column`, downgrade zählt Zeilen und wirft vor `drop_column`.
- [ ] Commit.

### Task 2: Auflösung (`calculation_service`)

**Files:** Modify `backend/app/services/calculation_service.py`, `backend/app/services/work_blocks_service.py`; Test `backend/tests/test_613_rotation_resolve.py`

**Interfaces (Produces):**
- `work_blocks_service.RotationWeek(NamedTuple)`: `day_hours: tuple[Decimal×5]`, `blocks: Optional[tuple]`, `pauses: Optional[tuple]`.
- `work_blocks_service.Rotation(NamedTuple)`: `anchor: date`, `weeks: tuple[RotationWeek]`.
- `work_blocks_service.parse_rotation(raw) -> Optional[Rotation]` (ValueError bei kaputtem JSON), `rotation_to_json(rot) -> dict`, `rotation_key(rot) -> tuple` (Wirkungsvergleich: kleinste Periode, Wochen auf festen Bezugsmontag 2000-01-03 rotiert).
- `calculation_service.ScheduleRotation(NamedTuple)`: `rotation: Rotation`, `week: int`, `mean_day_hours: tuple`.
- `Schedule.rotation: Optional[ScheduleRotation]` — Pflichtfeld ohne Vorgabe (alle Konstruktoren nachziehen, auch Tests).
- `calculation_service.schedule_from_row(user, row, target_date) -> Schedule` (von `get_schedule_for_date` genutzt; Vorschau baut damit aus einer transienten Zeile).
- `calculation_service.rotation_cycle_day_mean(rot) -> Decimal` (Zyklusstunden ÷ Zyklustage mit Soll) für `_vacation_reference_daily_target`.

- [ ] Tests: N=2/3/12, Stichtag 14.12.2026; 31.12.2026 (KW 53) und 04.01.2027 in den richtigen Wochen; Datum vor dem Stichtag (07.12.2026 → Woche N); `get_daily_target_for_date` liefert je Woche die Wochenwerte; `weekly_hours` = Mittel; Blöcke je Woche; kaputtes JSON → `rotation None`, Tageswerte = Mittelspalten, Warnung geloggt; Urlaubs-Referenz-Tagessoll im Wechsel; ohne Wechsel `rotation is None` und Werte unverändert.
- [ ] Implement; `_parsed_rotation` als Cache am ORM-Objekt wie `_parsed_blocks`.
- [ ] Commit.

### Task 3: Schema + Normalisierung (Schreibweg-Eingabe)

**Files:** Modify `backend/app/schemas/working_hours_change.py`; Test `backend/tests/test_613_rotation_schema.py`

**Interfaces:** `RotationWeekIn{hours: Optional[List[float]], blocks: Optional[List[DayBlocksIn]]}`, `RotationIn{anchor: date, weeks: List[RotationWeekIn]}`; `WorkingHoursChangeCreate.rotation: Optional[RotationIn]`, `.rotation_json() -> Optional[dict]` (kanonisch, Montag, 6 Stellen); `WorkingHoursChangeResponse.rotation: Optional[Any]`.

- [ ] Tests: gültiger Wechsel setzt Mittel (`weekly_hours`, `hours_*`, `use_daily_schedule`, `work_days_per_week`); Kundenfall A (Mo 5,0 / Mo 9,75 → weekly 7,375); `weekly_hours`/`hours_monday`/`blocks` daneben → ValueError `ROTATION_WITH_HOURS_DETAIL`; N=1 und N=13 abgelehnt; gemischte Modi abgelehnt; Woche > 60 h abgelehnt; alle Wochen 0 h abgelehnt, eine Woche 0 h erlaubt; Blockwochen über `validate_week_blocks`; Stichtag Mittwoch → Montag.
- [ ] Implement `derive_from_rotation` (vor `derive_from_blocks`; `check_mode` überspringt bei Wechsel).
- [ ] Commit.

### Task 4: Router Anlegen/Vorschau/Löschen/Rücksetzen

**Files:** Modify `backend/app/routers/admin_users.py`, `backend/app/services/wh_change_service.py` (`reset_body`); Test `backend/tests/test_613_rotation_api.py`

- [ ] `_NormalisedSchedule.rotation` (dict|None), `_comparable_snapshot(..., rotation=None)` vergleicht `rotation_key`, `_frozen_row` friert Wechsel samt Mittelspalten ein, `_insert_change_rows` schreibt `rotation` (auch `replace`), `_target_blocks` → `(None, None)` bei Wechsel, `_reset_matches` + `reset_body` tragen `rotation`, `_sync_user_from_change` spiegelt das Mittel (`work_blocks = None`), Vorschau baut `new_schedule` über `schedule_from_row`.
- [ ] Tests: POST legt Zeile mit Wechsel an, `GET …/working-hours-changes` liefert `rotation`; um 2 Wochen verschobener Stichtag bei N=2 → „keine Änderung“ in der Vorschau; Rücksetzen einer Zeile, deren Vorgänger ein Wechsel ist, liefert `reset_body.rotation` und wird angenommen; 422 bei `rotation` + `weekly_hours`.
- [ ] Commit.

### Task 5: Neukappung je Datum

**Files:** Modify `backend/app/services/wh_change_service.py`, `backend/app/services/work_window_service.py`; Test `backend/tests/test_613_rotation_reclamp.py`

**Interfaces:** `reclamp_time_entries(..., dates: Optional[set] = None, prev_blocks_by_date: Optional[dict] = None)` — mit `dates` filtert es nach Datum und nimmt die alten Blöcke je Datum; sonst unverändert. `run_change` hält vor `apply()` `old_by_date` (Schedule je Datum, Fenster bis 924 Tage + alle Eintragsdaten) fest; ist alter oder neuer Stand ein Wechsel, sind die geänderten Daten jene, an denen `changed_weekdays(old[d], new[d])` den Wochentag von d enthält; `changed_weekdays` der Vorschau = deren Wochentage; `_old_day_unclamped` und P1 (`today`) je Datum.

- [ ] Tests: Blockwechsel, nur Woche 2 ändert sich → Einträge der Woche 1 byte-gleich, Woche 2 neu gekappt; Anlegen und Löschen heben sich auf; fester Stand → Wechsel kappt nur abweichende Daten; ohne Wechsel bleibt der Weekday-Pfad (bestehende Suite).
- [ ] Commit.

### Task 6: Berichte, Texte, Rohexporte, Anzeige-API

**Files:** Modify `calculation_service.py` (`ScheduleSegment.rotation`, `weekly_hours_segments`, `schedule_display_json`), `export_service.py` (`_format_segment_change`), `reclamp_audit.py` (`contract_text`), `schemas/reports.py` (`WeeklyHoursChangeInPeriod.rotation`), `work_schedule_service.py` (`rotation` mit Wochen, `day_targets`, `weekly_hours`, `current_week`), `team_schedule.py` + Schema (`rotation_week`, `rotation_weeks`), `lifecycle_service.py`, `routers/auth.py` (`/me/export`), `routers/superadmin.py`; klassischer Jahresbericht prüfen. Tests `backend/tests/test_613_rotation_reports.py`.

- [ ] Segment: Mittel + Wechsel, Wochenwechsel im Zyklus erzeugt kein Segment.
- [ ] Text kurz/lang exakt wie Global Constraints; Altfälle byte-gleich (bestehende Tests).
- [ ] Kundenfall: zwei Personen, Monat Jan 2027 mit Arbeit/Urlaub/Krank/Feiertag: Saldo 0 in `get_monthly_*`, `get_overtime_account`, `get_week_summary`, `get_ytd_summary`, Journal, XLSX, ODS, PDF ohne Fehler.
- [ ] Commit.

### Task 7: Frontend

**Files:** `frontend/src/pages/admin/users/WorkingHoursModal.tsx` (+ neue `RotationEditor.tsx`), `components/MyWorkScheduleCard.tsx`, `pages/admin/TeamSchedule.tsx`, `utils/formatters.ts` (`formatWeeklyHoursChanges`), Vertragsverlauf, Typen; Tests Vitest.

- [ ] Schalter „Im Wechsel alle N Wochen“ (Tage/Blöcke), N, „Woche 1 beginnt am“ (Vorgabe Montag von „Gültig ab“), Reiter Woche 1…N, „Woche 1 in alle Wochen kopieren“, Mittel + Stunden je Woche + nächste Wochen mit Datum; Einschalten kopiert die bisherige Woche; Urlaubsvorschlag `30 × mittlere Zyklustage ÷ 5`.
- [ ] `formatWeeklyHoursChanges` wortgleich zum Backend (gemeinsame Testfälle).
- [ ] MyWorkScheduleCard/Verlauf zeigen alle Wochen, laufende markiert; Teamübersicht „Woche k von N“, Ziehen gesperrt.
- [ ] Commit.

### Task 8: E2E + Doku + CLAUDE.md

- [ ] E2E `e2e/tests/working-hours-rotation.spec.ts`: Wechsel per API anlegen, „Meine Arbeitszeiten“ zeigt Woche 1/2, Stempelkarte zeigt Soll der laufenden Woche.
- [ ] Handbuch (`frontend/src/handbuch/content/*`, `npm run handbuch:md`), `docs/BERECHNUNGEN.md`, `docs/GLOSSAR.md`, `helpContent.tsx`, CHANGELOG (Unreleased), CLAUDE.md-Regel; Hinweis Krankheit bei frei verteiltem Plan (5 × 8 h, Plan Mo 10 h → −2 h).
- [ ] Screenshots der geänderten Flächen neu aufnehmen.
- [ ] Commit.
