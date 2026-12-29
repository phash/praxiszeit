# Glossar — PraxisZeit

Verbindliche Begriffsdefinitionen für die **Zeit- und Urlaubsrechnung**. Ziel: eine
**konsistente Verwendung von Stunden vs. Tagen** in Code, Tests, UI und Doku.

> **Goldene Regel:** **Arbeitszeit rechnet in Stunden, Urlaub rechnet in Tagen.**
> Die Brücke zwischen beiden ist das **Tagessoll** (Stunden pro Arbeitstag).
> Niemals Urlaub als Stundensumme ÷ Durchschnitts-Tagessoll führen (driftet bei
> ungleichmäßigem Tagesplan / Halbtagen) — siehe **Tagesprinzip**.
>
> Seit #431 sind nicht nur die Wochenstunden, sondern der **gesamte Vertragszustand**
> (Wochenstunden, Modus gleichmäßig/Tagesplan, Tageswerte, Arbeitstage/Woche) pro
> Wirkungsdatum historisiert — dieselbe Regel „nie das Live-Feld lesen, immer die
> datumsaufgelöste Funktion" gilt jetzt für alle vier Größen gemeinsam.
>
> Seit 1.20.0 gehören auch die **Arbeitszeit-Blöcke** zu diesem Snapshot (§7), seit
> Migration 075 außerdem Urlaubsanspruch (`vacation_days`), Stundenzählung (`track_hours`,
> je Tag) und die Minijob-Felder (`milog_working_time_account`, `agreed_monthly_hours`,
> `use_fixed_monthly_target`, je Monat über `month_contract`).

---

## 1. Einheiten & ihre Bezugsgrößen

| Größe | Einheit | Bedeutung | Maßgebliche Quelle |
|-------|---------|-----------|--------------------|
| **Wochenarbeitszeit** (`weekly_hours`) | Stunden/Woche | Vertraglich vereinbarte Stunden pro Woche (z. B. 40,0). Historisch korrekt über `WorkingHoursChange`. Bei Tagesplan die **Summe** der Tageswerte — serverseitig erzwungen in der `WorkingHoursChange`-Zeile (`check_mode`) und seit #431 auch beim Anlegen (`UserCreate`-Validator). Ein Tagesplan-Mitarbeiter **ohne** eine einzige `WorkingHoursChange`-Zeile fällt dagegen im Fallback-Zweig von `get_schedule_for_date` auf den direkten `user.weekly_hours`-Wert zurück — der kann bei einem vor dieser Regel angelegten Konto weiterhin von der Tagessumme abweichen. | `get_weekly_hours_for_date()` (NIE `user.weekly_hours` direkt lesen) |
| **work_days_per_week** | Tage/Woche | Anzahl Arbeitstage pro Woche (z. B. 5). Seit #431 ebenfalls historisiert. Bei Tagesplan berechnet es ausschließlich der **Dialog** (Frontend) als Zahl der Wochentage mit Stunden > 0 und schickt es mit — Schema und Router übernehmen unverändert, was der Client sendet, ohne eigene Ableitung oder Prüfung. Im Modus „Nach Arbeitsblöcken" (§7) leitet dagegen der Server es ab (`derive_targets`: Zahl der Tage mit Blöcken; ein mitgeschickter Wert wird überschrieben). | `get_schedule_for_date().work_days_per_week` (NIE `User.work_days_per_week` direkt für ein Datum lesen) |
| **Tagessoll** | Stunden/Tag | Soll-Stunden **eines konkreten Tages**. Standard: `weekly_hours ÷ work_days_per_week` an **jedem** Werktag Mo–Fr (deshalb bei weniger als 5 Arbeitstagen nicht neu wählbar; Bestand mit weniger Tagen hat ein zu hohes Soll). Bei `use_daily_schedule=True`: die pro-Wochentag hinterlegten Stunden (`hours_monday`…`hours_friday`), historisch aus demselben Snapshot. **Wochenende = 0; nicht geplante Wochentage = 0 nur bei Tagesplan oder Blöcken.** Im Wechsel alle N Wochen gilt der Wert der Zykluswoche des Tages (§7). | `get_daily_target_for_date(user, date, schedule)` mit `schedule = get_schedule_for_date(db, user, date)` |
| **Verkürzter Tag** | Stunden/Tag | Tag, an dem das Tagessoll höchstens **X Stunden** beträgt: `min(Tagessoll laut Snapshot, X)`. Entsteht durch einen Eintrag unter *Einstellungen → „Verkürzte Tage“* (z. B. Rosenmontag) oder durch den Modus „Verkürzt auf X Stunden“ für den 24./31.12. Feiertag schlägt ihn, am Wochenende wirkt er nicht; Urlaub kostet **0,5 Tage**; die Gutschrift für Krank/Fortbildung wiegt `min(t, X) ÷ t`. Kalender und Stempelkarte zeigen „verkürzter Tag (max. 4 h)“. | `special_days_service.special_day_target()` |
| **Arbeitstag** | — (Kalendertag) | Tag mit **Tagessoll > 0** für diesen MA (kein Wochenende, kein Feiertag, kein 0-Stunden-Wochentag). | abgeleitet aus Tagessoll |
| **Soll** | Stunden | Summe der Tagessolls über einen Zeitraum, **minus** soll-mindernder Abwesenheiten. | `get_range_target()` / `get_monthly_target()` |
| **Ist** | Stunden | Summe `net_hours` der Zeiteinträge **plus** angerechnete Abwesenheiten (TRAINING/SICK), gewichtet mit `credit_day_weight` (Wochenende/Feiertag/`free`-Sondertag 0, Halbtags-Sondertag 0,5, verkürzter Tag `min(t, X) ÷ t`). Zählt nur an Tagen **mit Stundenzählung**; ohne Stundenzählung ist das Ist auf jeder Fläche 0, die Zeiteinträge bleiben als Tageszeilen sichtbar (`ist_counted_predicate`). | `get_range_actual()` / `get_monthly_actual()` |
| **net_hours** | Stunden | (Ende − Beginn) − Pause − `uncredited_minutes` (nicht angerechnete Lückenzeit, §7); `max(0, …)`. | `TimeEntry.net_hours` |
| **Saldo** | Stunden | `Ist − Soll` über einen Zeitraum. | `(actual - target)` |
| **Überstundenkonto** | Stunden | **Kumulativer** laufender Saldo: Überstunden-Übertrag des jüngsten `YearCarryover` (Jahr ≤ Berechnungsjahr) + Monatssalden ab Januar **des Jahres dieses Übertrags** bis zum Zielmonat, abzüglich der ausgezahlten Stunden dieser Monate (liegt er Jahre zurück, zählen alle Monate dazwischen) (ohne Übertrag ab dem Monat des ersten Zeiteintrags, auch wenn ein Erster Arbeitstag eingetragen ist; ohne Übertrag und ohne Zeiteintrag 0). Darf negativ sein. Wer nie Stunden zählt, hat Konto 0, auch mit Übertrag. | `get_overtime_account()` |
| **Ausgezahlte Stunden („Stunden auszahlen“)** | Stunden | Stunden, die die Verwaltung für einen Monat als ausgezahlt einträgt (z. B. Mehrstunden im Minijob bei überschrittener Verdienstgrenze). Senken nur das Überstundenkonto; Ist, Soll und Monatssaldo bleiben unverändert. | `calculation_service.payout_hours_by_month()` |
| **Urlaubsanspruch / Budget** | **Tage** | Jahresanspruch in Tagen (z. B. 30), anteilig bei Ein-/Austritt + ergänzter Urlaub des Jahres + Carryover. | `get_vacation_account()["budget_days"]` |
| **Urlaubsanspruch (anteilig nach Vertragsabschnitten)** | **Tage** | Der Jahresanspruch steht in jeder Arbeitszeit-Änderung und gilt ab deren Datum. Wechselt er im Jahr, wird jeder Abschnitt nach Monaten anteilig gerechnet und summiert, gerundet auf 0,1 (Beispiel 24 × 10/12 + 30 × 2/12 = 25,0); bei genau einem Abschnitt bleibt es bei der bisherigen Pro-rata-Rechnung, im Ein-/Austrittsjahr auf 0,1 gerundet. Ändern nur im Dialog „Arbeitszeit anpassen…“, Feld „Urlaubsanspruch pro Jahr ab diesem Datum“; eine falsche Zeile ändert dort „Korrigieren“ im Verlauf (#629). | `calculation_service.vacation_entitlement_days()` |
| **Ergänzter Urlaub („Urlaub ergänzen“)** | **Tage** | Zusätzliche Urlaubstage, die die Verwaltung für genau ein Jahr einträgt (Anlass meist der Hinweis „Mindesturlaub“). Ungekürzt zum Jahresanspruch addiert, wirkt wie Jahresurlaub (Konto, Planung, Berichte, Jahresabschluss: nicht genommene Tage gehen wie jeder Resturlaub in den Übertrag), wirkt sonst nicht ins Folgejahr; selbst kein Übertrag. Schritte von 0,1 Tagen; ansehen, ändern, entfernen unter „Vorjahresübernahme“ → „Ergänzter Urlaub“. | `calculation_service.vacation_supplement_days()` |
| **Urlaub vor dem Start** | **Tage** | Urlaub, den eine Person im Jahr schon genommen hat, bevor sie in PraxisZeit angelegt wurde. Eine Zahl je Person und Jahr (Schritte von 0,1), die die Verwaltung nachträgt; zählt als **Verbrauch**, nicht als Anspruch, und erzeugt keine Kalendereinträge. Leer = noch nicht geprüft, 0 = nichts genommen. In Berichten „davon vor dem Start“. | `VacationSupplement.taken_before_days`, `vacation_start_open_user_ids()` |
| **Voraussichtlicher Übertrag** | **Tage** | Resturlaub (auch Minus) des noch nicht abgeschlossenen Vorjahres, der schon mitzählt: in der Buchungsprüfung, der Karte „Urlaub“ und der Antragsvorschau, nicht in `budget_days`/`remaining_days` und nicht in Berichten. Entfällt, sobald es für das Jahr einen gespeicherten Übertrag gibt oder solange die Angabe „Urlaub vor dem Start“ fehlt. Tage, die das Folgejahr daraus verbraucht, sind im alten Jahr nicht mehr verplanbar (`reserved_for_next_year`). | `calculation_service.vacation_limits()` |
| **Frist für Resturlaub aus dem Vorjahr** | Datum | Nur ein Hinweis: PraxisZeit streicht keinen Urlaub. Eigenes Datum der Person („Resturlaub nehmen bis“), sonst die Einstellung der Praxis (frühestens 31.03. des Folgejahres), sonst keine Frist. | `calculation_service.vacation_carryover_deadline()` |
| **Gesetzlicher Mindesturlaub** | **Tage** | Prüfwert nach BUrlG: 4 × Arbeitstage je Woche, im Ein-/Austrittsjahr nur in den Fällen des § 5 Abs. 1 anteilig (1/12 je vollem Monat, ab 0,5 aufgerundet). PraxisZeit rechnet damit NICHT, sondern warnt die Verwaltung, wenn der Jahresanspruch darunter liegt (laufendes und nächstes Jahr). Keine Rechtsberatung; Zusatzurlaub kennt die Software nicht. | `calculation_service.statutory_vacation_shortfall()` |
| **Urlaubsverbrauch (used)** | **Tage** | Σ Urlaubstage (voller Tag = 1,0; Halbtag = 0,5) + Urlaub vor dem Start (`used_days` = `booked_days` + `taken_before_days`). **Tagebasiert, nicht stundenbasiert.** | `get_vacation_account()["used_days"]` |
| **Resturlaub (remaining)** | **Tage** | `budget_days − used_days`. | `get_vacation_account()["remaining_days"]` |
| **Misch-Tag** | Stunden | Tag mit Abwesenheit **und** stehen gebliebenem Zeiteintrag. Soll-mindernde ganztägige Abwesenheit: Rest-Soll `min(Tagessoll, gearbeitet)`; Krank/Fortbildung: Gutschrift nur für den nicht gearbeiteten Rest des Tagessolls (F1). Jede spätere Änderung des Zeiteintrags gleicht die Gutschrift neu an (mit Protokollzeile). | `calculation_service.f1_clamp_hours`, `mixed_day_service.reclamp_days` |
| **Ohne Stundenzählung** | — | Häkchen „Stundenzählung aktiv“ aus (`track_hours=False`, je Vertragsabschnitt): kein Soll, kein Ist, kein Saldo, keine Kappung; Urlaub und Krank zählen in Tagen. Nicht dasselbe wie § 18 ArbZG (`exempt_from_arbzg`). In Doku/UI „Mitarbeitende ohne Stundenzählung“. | `tracks_hours_on()`, `counts_vacation_by_day_only()` |
| **Festes Monats-Soll** | Stunden/Monat | Minijob-Modus (`use_fixed_monthly_target`): Monats-Soll = vereinbarte Monatszeit (anteilig bei Ein-/Austritt), bezahlte Fehltage, Feiertage und ein freier 24./31.12. auf geplanten Tagen schreiben die geplanten Stunden dem Ist gut, unbezahlte mindern das Soll. Wochen = Differenz der aufgelaufenen Monatswerte (Σ Wochen = Monat). | `fixed_monthly_target()`, `_fixed_month_cumulative_series()` |

> **Achtung — `Absence.hours`:** Jede Abwesenheit speichert in `hours` das **Tagessoll
> des Tages** (für die Soll/Ist-Rechnung). Das ist eine **Stunden**-Größe und **nicht**
> das Maß für den Urlaubsverbrauch. Urlaub wird **tagebasiert** gezählt (s. Tagesprinzip),
> nicht durch Summieren von `hours`.

---

## 2. Tagesprinzip (§3 BUrlG)

- **1 freier Arbeitstag = 1 Urlaubstag**, unabhängig vom Tagessoll des Tages.
  **Halbtag = 0,5** Urlaubstage (`Absence.half_day=True`).
- Urlaub an einem **Nicht-Arbeitstag** des MA (Tagessoll = 0, z. B. Donnerstag bei
  einer Mo/Mi/Fr-Kraft) verbraucht **0 Urlaubstage** — das Überspringen ist gewollt,
  **kein** Buchungsverlust. Ein solcher Tag sollte gar nicht erst als „Urlaub"
  erscheinen (irreführend), weil dort nicht gearbeitet wird. Ausnahme: ohne
  Stundenzählung (`track_hours=False`) zählt jeder gebuchte Urlaubstag 1,0 (Halbtag 0,5).
- Ein **Feiertag** oder ein als `free` eingestellter 24./31.12. ist kein Urlaubstag — auch
  nicht, wenn er erst **nach** der Buchung dazu wird (eigener Feiertag, Bundesland-Wechsel,
  Sondertag umgestellt): die Zeile bleibt stehen, zählt aber 0 (`vacation_day_weight`,
  R1-B2-01). Bei `free` + „zählt als Urlaub" kostet der Tag genau einen Urlaubstag.
- **Anspruch anteilig:** `30 × Arbeitstage ÷ 5` (überschreibbar beim Anlegen),
  pro-rata bei unterjährigem Ein-/Austritt (`first_work_day`/`last_work_day`).
- Die intern gespeicherten `hours` einer Urlaubs-Abwesenheit dienen **nur** der
  Soll-/Ist-Rechnung, nicht dem Urlaubskonto.

---

## 3. Abwesenheitstypen — Wirkung auf Soll/Ist/Urlaub

| Typ | Soll | Ist | Urlaubskonto (Tage) | Überstundenkonto (Std) |
|-----|------|-----|---------------------|------------------------|
| `VACATION` (Urlaub) | reduziert (Tag zählt nicht als Soll) | — | **−1 Tag** (Halbtag −0,5) | — |
| `SICK` (Krank, §3 EntgFG) | bleibt | **+Tagessoll** (als gearbeitet angerechnet, × `credit_day_weight`) | — | — |
| `TRAINING` (Fortbildung) | bleibt | **+Tagessoll** (als gearbeitet, × `credit_day_weight`) | — | — |
| `OVERTIME` (Überstundenausgleich) | **bleibt**, Ist = 0 | 0 | — | **−Tagessoll** (Konto sinkt, darf ins Minus) |
| `PAID_LEAVE` (bezahlte Freistellung, #145) | reduziert | — | — (**kein** Abzug) | — |
| `OTHER` (unbezahlt) | reduziert | 0 | — | — |

> **Überstundenausgleich ≠ Urlaub:** Ein OVERTIME-Tag reduziert das **Überstundenkonto
> um das Tagessoll (Stunden)**, das **Soll bleibt** (NICHT Soll reduzieren). Ein
> VACATION-Tag reduziert das **Urlaubskonto um 1 Tag** und **reduziert das Soll**.

Eigene Abwesenheitsgründe (#312) sind nur ein Etikett über einem dieser eingebauten
Typen (`base_behavior` → `worked`/`paid_free`/`overtime_comp`/`unpaid_free`, letzteres = `OTHER`,
z. B. „Kind krank“); die **Berechnung
folgt immer `Absence.type`**.

---

## 4. Schlüssel-Beziehung Stunden ↔ Tage (häufige Fehlerquelle)

```
Tagessoll [Std/Tag]  =  weekly_hours [Std/Woche] ÷ work_days_per_week [Tage/Woche]
                        (oder per-Wochentag bei use_daily_schedule)

Soll [Std]           =  Σ Tagessoll über Arbeitstage des Zeitraums (− soll-mindernde Abw.)
Urlaubsverbrauch [Tage] = Σ (1,0 | 0,5) je VACATION-Arbeitstag        ← NICHT Σ hours ÷ ⌀Tagessoll
OVERTIME-Tag           ⇒ Überstundenkonto −Tagessoll [Std]            ← Stunden, kein Tag
VACATION-Tag           ⇒ Urlaubskonto −1 [Tag] + Soll −Tagessoll [Std]
```

**Konsequenzen, auf die zu achten ist:**
- **Budget-Vergleiche in Tagen führen.** Ein „Rest-Budget ≥ 1 Tag"-Check vergleicht
  **Tage** mit **Tagen** (`remaining_days >= 1.0`), nie Stunden mit Tagen.
- **Zeitbezug von `remaining_days`:** `get_vacation_account(year)` zählt **alle**
  VACATION-Tage des Jahres (auch **zukünftig** gebuchte). Wer den Resturlaub
  **zu einem Stichtag** braucht (z. B. „welcher Urlaub ist bis zu den Betriebsferien
  schon verbraucht?"), darf nicht den Jahres-Rest nehmen — sonst reserviert er
  künftigen Urlaub und verschiebt Tage fälschlich in den Überstundenausgleich
  (Ursache des #314-Folgefehlers).
- **0-Tagessoll-Tage** dürfen weder Urlaub (0 Tage) noch Überstundenausgleich
  (0 Std) erzeugen — an einem Nicht-Arbeitstag gibt es nichts auszugleichen.

---

## 5. Stichtag „bis heute" (#313)

`get_soll_cutoff_date(db, user)` = **heute**, wenn heute ein ausgestempelter
TimeEntry existiert, sonst **gestern**. Live-Anzeigen kappen Soll/Ist an diesem
Stichtag (kein Monats-/Wochen­anfangs-Minus); **Datei-Exporte / §16-Belege rechnen
immer den vollen Zeitraum** (kein Stichtag).

---

## 6. Maßgebliche Funktionen (Single Source of Truth)

| Frage | Funktion |
|-------|----------|
| Vollständiger Vertrags-Snapshot an Datum X (Modus, Tageswerte, Wochenstunden, Arbeitstage)? | `calculation_service.get_schedule_for_date()` |
| Wochenstunden an Datum X? | `calculation_service.get_weekly_hours_for_date()` |
| Tagessoll an Datum X? | `calculation_service.get_daily_target_for_date()` (braucht den Snapshot aus `get_schedule_for_date()` als Pflichtparameter) |
| Soll/Ist über Zeitraum? | `get_range_target()` / `get_range_actual()` (Monat = Wrapper) |
| Überstundenkonto (kumuliert)? | `get_overtime_account()` |
| Urlaubskonto (Budget/Verbrauch/Rest, **Tage**)? | `get_vacation_account()` |
| Urlaubsverbrauch einer Abwesenheitsliste (**Tage**)? | `absence_days()` |
| Stichtag „bis heute"? | `get_soll_cutoff_date()` |
| Jahresanspruch (Vertrag + ergänzt)? | `calculation_service.vacation_entitlement_days()` |
| Unterschreitung des gesetzlichen Mindesturlaubs (nur Hinweis)? | `calculation_service.statutory_vacation_shortfall()` |
| Kostet dieser Urlaubstag etwas (Feiertag/`free` = 0)? | `calculation_service.vacation_day_weight()` |
| Zählt an diesem Tag Ist (Stundenzählung)? | `calculation_service.ist_counted_predicate()` |
| Arbeitszeit-Blöcke an Datum X? | `work_window_service.get_scheduled_blocks()` (über `get_schedule_for_date()`, nie `users.work_blocks` direkt) |
| Wird an Datum X gekappt? | `work_window_service.clamp_applies()` |
| Nicht angerechnete Minuten eines Eintrags? | `work_window_service.not_credited_minutes()` |

Anzeige in der UI: Stunden immer über `formatHoursHM()` (H:MM), Urlaub in **Tagen**.

---

## 7. Arbeitszeit-Blöcke und Anrechnung (ab 1.20.0)

| Begriff | Bedeutung | Maßgebliche Quelle |
|---------|-----------|--------------------|
| **Arbeitszeit-Block** | Vertraglich hinterlegter Zeitraum „von–bis" an einem Wochentag (Mo–Fr, höchstens 3 je Tag, Raster 5 Min). Teil des Vertrags-Snapshots `working_hours_changes.blocks`; `users.work_blocks` nur Rückfall vor der ersten Verlaufszeile. **Nicht** verwechseln mit einem **Zeiteintrag** (gestempelte Zeit; die Exportspalte „Zeiteinträge" listet diese). | `get_schedule_for_date().blocks` → `get_scheduled_blocks()` |
| **Pause innerhalb der Blöcke** | Geplante Pause (`pause_minutes`); Tagessoll = Σ Blöcke − Pause. NULL = Altfenster aus Migration 073 (nur Kappung, kein Soll). | `work_blocks_service.derive_targets()` |
| **Hülle** | Erster Block − Puffer bis letzter Block + Puffer; Beginn/Ende außerhalb werden verschoben, der Rohstempel bleibt. | `clamp()` |
| **Lücke** | Zeit zwischen zwei Blöcken, an beiden Rändern um den Puffer geschrumpft; eine Lücke ≤ 2 × Puffer verschwindet. Gestempelte Zeit darin ist `uncredited_minutes`. Nicht verwechseln mit der „Unterbrechung" der Datei-Exporte (Zeit ohne Eintrag zwischen zwei Einträgen). | `credit_gaps()` |
| **Puffer** | Toleranz an jedem Blockrand (Mandanten-Setting `work_window_grace_minutes`, Default 15); je Eintrag gespeichert (`clamp_grace_minutes`). | `get_grace_minutes()`, `grace_for_entry()` |
| **angerechnet** | Zeit, die ins Ist eingeht = `net_hours` (nach Pause und Lücke). | `TimeEntry.net_hours` |
| **nicht angerechnet** | Lücke **plus** an der Hülle abgeschnittene Zeit; ohne die synthetische 23:59 des Auto-Close. | `not_credited_minutes()` |
| **Anwesenheit laut Stempel** | `(raw_end or end) − (raw_start or start) − Pause`, beim Auto-Close bis zum wirksamen Ende; Basis der weichen Hinweise `PRESENCE_*` und der Spalte „Anwesenheit laut Stempel" der 24-Wochen-Auswertung. | `presence_minutes()` |
| **Anerkennen** | Verwaltung rechnet einen Eintrag ungekappt an (`credit_override`), dauerhaft, protokolliert (`source = "credit_override"`). | `POST /admin/time-entries/{id}/credit-override` |
| **Neukappung** | Neuberechnung erfasster Einträge nach einer rückwirkenden Arbeitszeit-Änderung – ab Rohstempel, nur geänderte Wochentage, aktueller Puffer; protokolliert als `wh_reclamp`. | `reclamp_time_entries()` |
| **Wechsel (alle N Wochen)** | Fester Rhythmus über 2–12 Wochen mit je eigenen Tagesstunden bzw. Blöcken; Woche 1 beginnt am Stichtag (Montag). Die Zykluswoche eines Tages zählt nach Tagen ab dem Stichtag, nie nach gerader/ungerader KW. „Ø h/Woche" ist das Mittel über den Zyklus. | `get_schedule_for_date().rotation`, `rotation_service.rotation_week_of()` |
| **Zykluswoche** | Die Woche 1 … N des Wechsels, in die ein Tag fällt: `((Tag − Stichtag).Tage // 7) mod N` + 1, auch vor dem Stichtag. Ihre Tagesstunden bzw. Blöcke bestimmen an diesem Tag Soll, Krank-Gutschrift und Kappung. In der Oberfläche „Woche k von N" (Teamübersicht, „Meine Arbeitszeit"). | `rotation_service.rotation_week_of()` (0-basiert), `get_schedule_for_date().rotation` |
| **Verkürzung** | Arbeitszeit-Änderung, bei der ein Eintrag angerechnete Zeit verliert, das Überstundenkonto sinkt oder eine Misch-Tag-Gutschrift stärker als das Tagessoll sinkt; rückwirkend nur mit Grund (Schutzpaket). | Vorschau `is_shortening` |

> **Stunden, nicht Tage:** Blöcke, Lücke und „nicht angerechnet" sind Stunden- bzw.
> Minutengrößen. Am Urlaub ändert sich dadurch nichts – er bleibt tagebasiert (§2); ein Wochentag
> ohne Block hat Tagessoll 0 und kostet keinen Urlaubstag.
