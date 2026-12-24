# #613 — Soll-Arbeitszeit im Wechsel alle N Wochen

Stand 2026-12-23 · Ansatz A (Richtung freigegeben) · Issue https://github.com/phash/praxiszeit/issues/613

## Warum

Zwei Mitarbeitende einer Praxis arbeiten im festen Zwei-Wochen-Wechsel (Person A: 7:30–12:30 bzw. 7:30–18:00, Person B: 8:00–18:00 bzw. 8:00–12:15). Der Vertrags-Snapshot kennt nur eine Woche, die sich wiederholt. Der Saldo pendelt deshalb, Krankheit wird mit dem Durchschnitt gutgeschrieben, und Arbeitszeit-Blöcke passen in einer der Wochen nicht.

## Ziele

- „Arbeitszeit anpassen…“ bietet „im Wechsel alle N Wochen“ (2–12) mit Stichtag, je Zykluswoche eigene Tagesstunden oder Blöcke.
- Jede Rechnung nutzt an jedem Tag die Werte der Zykluswoche dieses Tages.
- Urlaub: ganzer Urlaubstag = Soll 0, Ist 0, 1 Urlaubstag, in jeder Zykluswoche (heutiges Verhalten).
- Krankheit: Soll bleibt, Ist-Gutschrift = Tagessoll der jeweiligen Zykluswoche (heutiges Verhalten).

## Nicht-Ziele

- Freie Planung je Woche; Soll aus dem Schichtplan. Die Schichtplanung bleibt entkoppelt (#305).
- „Aus Schichtplan übernehmen“ als Dialog-Vorschlag (später möglich).
- Wechsel schon beim Anlegen einer Person (`UserCreate`): Person anlegen, dann „Arbeitszeit anpassen…“.
- „Gleichmäßig“ innerhalb des Wechsels.

## Anti-Ziele

- Kein Ergebnis ohne Wechsel darf sich ändern: Zahlen, Berichtstexte und Protokolle bleiben identisch.
- Kein zweiter Auflösungsweg neben `get_schedule_for_date`.
- Abgeschlossene Jahre nie automatisch neu rechnen.

## Ansätze

- **A — Rhythmus im Snapshot (gewählt).** Eine Verlaufszeile trägt die Zykluswochen; die Auflösung liefert je Datum eine gewöhnliche `Schedule`. Die meisten Leser erben den Wechsel.
- B — je Woche eine eigene Verlaufszeile erzeugen. Keine Migration, aber 52 Zeilen im Jahr, unlesbarer Verlauf, endloses Nacherzeugen. Verworfen.
- C — Soll aus Schichtplan-Einteilungen. Pläne haben keinen Verlauf; Umplanung änderte den Vertrag rückwirkend. Verworfen.

## Entwurf

### Daten (Migration 080)

`working_hours_changes.rotation` JSONB, NULL = kein Wechsel, `none_as_null=True`, nur als ganzer Wert neu zuweisen:

```json
{"anchor": "2026-12-14",
 "weeks": [{"hours": [5.0, 0, 0, 0, 0], "blocks": null}, {"hours": [9.75, 0, 0, 0, 0], "blocks": null}]}
```

- `anchor` = Montag der Woche 1 (Server normiert). `len(weeks)` = N, 2–12.
- `hours` immer gefüllt (Mo–Fr, 6 Nachkommastellen); im Block-Modus von `derive_targets` abgeleitet. `blocks` = kanonische Wochenliste wie `working_hours_changes.blocks` oder `null`. Alle Wochen im selben Modus.
- Die übrigen Spalten der Zeile tragen das Mittel über den Zyklus: `weekly_hours` = Zyklussumme ÷ N, `hours_*` = Mittel je Wochentag, `use_daily_schedule = true`, `blocks = NULL`, `work_days_per_week` = gerundetes Mittel der Tage mit Soll (mindestens 1).
- Keine Spalte auf `users`: die User-Zeile spiegelt das Mittel. Vor der ersten Zeile gibt es keinen Wechsel; die vorhandene Ausgangszeilen-Logik hält den alten Stand fest.
- Downgrade: bricht ab, wenn Zeilen mit Wechsel existieren (sonst stiller Datenverlust).

### Auflösung

- Zykluswoche = `((d − anchor).days // 7) mod N`, nie negativ, nie gerade/ungerade KW. EINE Funktion, mit `shift_planning_service` geteilt; Frontend: `rotationWeekOf` aus `utils/shiftRotation.ts`.
- `get_schedule_for_date` setzt `day_hours`, `blocks`, `block_pauses` aus der Zykluswoche. `weekly_hours` und `work_days_per_week` bleiben das Mittel (MiLoG `× 13/3`, Anzeige).
- Neues Pflichtfeld `Schedule.rotation` (geparst oder None), ohne Vorgabewert.
- Unlesbares JSON: Log-Warnung, Rückfall auf das Mittel der Zeile, nie 500 (Muster `_parsed_blocks`).
- `_vacation_reference_daily_target` im Wechsel: Zyklusstunden ÷ Zyklustage mit Soll.

### Schreibweg

- Einziger Schreibweg bleibt `POST /admin/users/{id}/working-hours-changes` (und Vorschau). Neues Feld `rotation`; daneben gesendete `hours_*`, `weekly_hours`, `blocks` → 422.
- Prüfung je Woche wie heute (≤ 60 h, Blockregeln über `validate_week_blocks`). Eine Woche ganz ohne Stunden ist erlaubt, mindestens eine Woche braucht Stunden.
- Gleichheitsvergleich („keine Änderung“, Ausgangszeile, Rücksetzen) vergleicht den Wechsel nach WIRKUNG: ein um ganze Zyklen verschobener Stichtag ist gleich. Der Weg vom Wechsel zurück zu einer festen Woche ist eine normale neue Zeile.
- `reset_body`/`RESET_CONFLICT` tragen `rotation` mit.
- Der Urlaubsanspruch bleibt das ausdrückliche Feld `vacation_days`. Der Dialog schlägt `30 × mittlere Zyklustage ÷ 5` vor.

### Rückrechnung und Neukappung

- `run_change`: ist der alte oder der neue Stand ein Wechsel, wird je DATUM verglichen, nicht je Wochentag. Die alten Blöcke je Datum werden vor `apply()` festgehalten (Muster `absence_full_targets`), `reclamp_time_entries` bekommt die geänderten Daten und die alten Blöcke je Datum.
- `changed_weekdays` in der Vorschau = Wochentage, an denen sich mindestens ein Datum im Fenster bzw. eine Zykluswoche ändert.
- `retarget_absence_hours` löst schon je Datum auf; Verkürzungsregeln und `earliest_lossless_date` gelten unverändert.
- Ohne Wechsel auf beiden Seiten läuft exakt der bisherige Pfad.

### Berichte und Anzeige

- `weekly_hours_segments`: Segment trägt `rotation` und das Mittel, nie die Zykluswoche des Segmentbeginns. Ein Wochenwechsel innerhalb des Zyklus ist KEINE Vertragsänderung.
- Text, Datei und Bildschirm wortgleich (`format_weekly_hours_history` = `formatWeeklyHoursChanges`): `Ø 30,0 h im Wechsel über 2 Wochen ab 14.12.2026: Woche 1 34,0 h, Woche 2 26,0 h`; die lange Form nennt Tagesplan bzw. Blöcke je Woche.
- „Meine Arbeitszeiten“ (`MyWorkScheduleCard`), Vertragsverlauf und Dialog zeigen alle Zykluswochen, die laufende ist markiert.
- Teamübersicht: zeigt die Zykluswoche des gewählten Datums mit Vermerk „Woche 1 von 2“; Ziehen ist für Personen im Wechsel gesperrt, der Dialog öffnet mit dem Wechsel.
- Rohexporte (`/me/export`, `lifecycle_service`, Superadmin) geben `rotation` aus.
- Der klassische Jahresbericht liest teils die User-Zeile: prüfen, nicht mit dem Mittel als Tagessoll rechnen lassen.

### Dialog „Arbeitszeit anpassen…“

Schalter „Im Wechsel alle N Wochen“ bei „Nach Tagen“ und „Nach Arbeitsblöcken“. Danach N, „Woche 1 beginnt am“ (Vorgabe: Montag der Woche von „Gültig ab“) und Reiter Woche 1 … N mit dem vorhandenen Editor. „Woche 1 in alle Wochen kopieren“. Darunter Mittel, Stunden je Woche und die nächsten Wochen mit Datum. Einschalten übernimmt die bisherige Woche in alle Zykluswochen.

## Tests (Pflicht)

- Auflösung über Jahreswechsel 2026/27 (KW 53), Datum vor dem Stichtag, N = 2, 3, 12, „Gültig ab“ mitten in der Woche.
- Kundenfall: zwei Personen, zwei Wochen, je Tag Arbeit, Urlaub, Krank, Feiertag; Saldo 0 bei planmäßiger Arbeit in Monats-, Jahres-, Wochen- und Kontorechnung, Journal, XLSX, ODS, PDF.
- Neukappung: nur eine Zykluswoche ändert sich → Einträge der anderen bleiben byte-gleich. Anlegen und Löschen heben sich auf.
- Verkürzte Tage, 24./31.12., Betriebsferien, Halbtag, festes Monats-Soll, MiLoG im Wechsel.
- Gleichheit ohne Wechsel; Migration 080 up/down/up und Rundlauf auf PG 18; Sicherungs-Prüfung (`expected_db_*`, `pg_dump`-Fixture) nur bei neuen Tabellen, Funktionen, Triggern oder Policies nachziehen — eine reine Spalte an einer bestehenden Tabelle braucht nichts (Umsetzung: geprüft, wie 077–079).
- E2E: Wechsel anlegen, „Meine Arbeitszeiten“ sehen, Stempelkarte zeigt das Soll der laufenden Woche.

## Doku

Handbuch (`frontend/src/handbuch/`, danach `npm run handbuch:md`), `docs/BERECHNUNGEN.md`, Glossar, Kontexthilfe, CHANGELOG (Unreleased), CLAUDE.md-Regel. Ausdrücklich nennen: Wird Woche für Woche frei anders verteilt als im Vertrag, stimmt die Gutschrift bei Krankheit nicht (Vertrag 5 × 8 h, Plan Mo 10 h und Di–Fr 7,5 h, krank am Montag → −2 h). pzweb erst mit dem Release.

## Beim Umsetzenden

Aufteilung der Module, Namen, genaue Fehlertexte, Darstellung der Reiter. Kein Versionssprung; Minor-Release getrennt.
