# Stunden- und Urlaubsberechnung – PraxisZeit

> **Stand: Dezember 2026 · App-Version 1.30.2** (Blockmodell seit App-Version 1.20.0)
> Diese Doku beschreibt **exakt**, wie PraxisZeit Soll-, Ist-, Überstunden- und
> Urlaubswerte berechnet. Alle Formeln sind aus
> [`backend/app/services/calculation_service.py`](../backend/app/services/calculation_service.py)
> hergeleitet. Bei Code-Änderungen an der Berechnung **diese Datei mitpflegen**.
>
> Verwandt: [ARC42.md](ARC42.md) · [BACKEND-ARCHITEKTUR.md](BACKEND-ARCHITEKTUR.md) → Berechnungsmodell · [GLOSSAR.md](GLOSSAR.md) → verbindliche Begriffe.

---

## 0. Inhalt

1. [Grundbegriffe](#1-grundbegriffe)
2. [Pro-Mitarbeiter-Konfiguration](#2-pro-mitarbeiter-konfiguration)
3. [Tagessoll](#3-tagessoll-daily-target)
4. [Ist-Stunden (net_hours)](#4-ist-stunden-net_hours)
5. [Monats-Soll](#5-monats-soll)
6. [Abwesenheits-Typen-Matrix](#6-abwesenheits-typen-matrix)
7. [Saldo & Überstundenkonto](#7-saldo--überstundenkonto)
8. [Urlaubskonto](#8-urlaubskonto)
9. [Betriebsferien (Company Closures)](#9-betriebsferien-company-closures)
10. [Minijob / MiLoG-Arbeitszeitkonto](#10-minijob--milog-arbeitszeitkonto)
11. [Jahresabschluss / Carryover](#11-jahresabschluss--carryover)
12. [Sonderfälle](#12-sonderfälle)
13. [Worked Examples – Vollzeit](#13-worked-examples--vollzeit)
14. [Worked Examples – Teilzeit](#14-worked-examples--teilzeit)
15. [Worked Example – Minijob (MiLoG-Fixmodus)](#15-worked-example--minijob-milog-fixmodus)
16. [Feiertage](#16-feiertage)
17. [Misch-Tage (Abwesenheit und Arbeit am selben Tag)](#17-misch-tage-abwesenheit-und-arbeit-am-selben-tag)
18. [Beginn des Überstundenkontos](#18-beginn-des-überstundenkontos)

---

## 1. Grundbegriffe

| Begriff | Bedeutung |
|---------|-----------|
| **Soll** | Stunden, die der MA an einem Tag/Monat arbeiten *müsste* (vertraglich) |
| **Ist** | Angerechnete Arbeitszeit (`net_hours`, nach Pause und Lücke zwischen Arbeitszeit-Blöcken, §4) + gutgeschriebene Abwesenheiten |
| **Saldo / Überstunden** | `Ist − Soll` (positiv = Mehrarbeit, negativ = Minusstunden) |
| **Tagessoll** | Soll-Stunden für einen einzelnen Arbeitstag |
| **Tagesprinzip** | Urlaub wird in **Tagen** gezählt (§3 BUrlG): 1 freier Arbeitstag = 1 Urlaubstag |
| **Carryover** | Jahresübertrag von Überstunden und Resturlaub ins Folgejahr |
| **Saldo-Stichtag „bis heute"** | Für **Live-Anzeigen**: letzter Tag mit abgeschlossenem (ausgestempeltem) Arbeitstag (§7.4, #313). Datei-Exporte/Journal/Jahresabschluss rechnen ohne Stichtag den vollen Zeitraum (§16-Rechtsbeleg). |

**Goldene Regel (CLAUDE.md):** Das Wochensoll wird **nie** direkt aus `user.weekly_hours`
gelesen, sondern immer über `get_weekly_hours_for_date(db, user, datum)` — nur so werden
rückwirkende Stundenänderungen (`working_hours_changes`) tagesgenau berücksichtigt.

---

## 2. Pro-Mitarbeiter-Konfiguration

Diese Felder am `User` steuern die gesamte Berechnung:

| Feld | Bedeutung | Beispiel VZ | Beispiel TZ |
|------|-----------|-------------|-------------|
| `weekly_hours` | Wochensoll in Stunden (historisiert, s. u.) | `40` | `20` |
| `work_days_per_week` | Arbeitstage/Woche (Divisor fürs Tagessoll bei gleichmäßiger Verteilung; historisiert, s. u.) | `5` | `3` |
| `use_daily_schedule` | individueller Tagesplan statt gleichmäßiger Verteilung (historisiert, s. u.) | `false` | `true` |
| `hours_monday … hours_friday` | Stunden je Wochentag (nur bei `use_daily_schedule`; historisiert, s. u.) | – | `8/8/8/0/0` |
| `vacation_days` | Jahres-Urlaubsanspruch in **Tagen** | `30` | `18` |
| `track_hours` | Soll/Ist-Zählung aktiv? (`false` = ohne Stundenzählung, §12.1; nicht dasselbe wie § 18 ArbZG) | `true` | `true` |
| `first_work_day` / `last_work_day` | Eintritt/Austritt (Soll/Urlaub anteilig) | optional | optional |
| `work_blocks` | Arbeitszeit-Blöcke Mo–Fr: je Tag bis zu 3 Blöcke `"HH:MM"` + `pause_minutes` (historisiert, s. u.; Rückfall nur vor der ersten Verlaufszeile, §3.3/§4.1) | – | `Mo 08:00–12:00 + 15:00–18:00, Pause 30` |
| `receives_company_closures` | Nimmt an Betriebsferien teil? (§9, Default `true`, unabhängig von der Rolle) | `true` | `true` |
| `milog_working_time_account` | Minijob-Arbeitszeitkonto § 2 Abs. 2 MiLoG aktiv (§10, Default `false`) | `false` | `false` |
| `agreed_monthly_hours` | Vereinbarte Monatszeit für die Minijob-Prüfung (§10.4, optional) | – | – |
| `use_fixed_monthly_target` | Festes Monats-Soll statt Tages-Summe (Minijob-Baustein 2b, §10.5, Default `false`) | `false` | `false` |
| `child_sick_days_per_year` | Persönlicher Kind-krank-Jahresanspruch (§45 SGB V, überschreibt den Tenant-Default) | – | – |

> **Historie (#415/#431):** Ändert sich der Vertragszustand mitten im Jahr — Wochenstunden,
> Arbeitstage/Woche, der Wechsel zwischen gleichmäßiger Verteilung und individuellem
> Tagesplan, oder die Tagesstunden selbst —, wird ein `WorkingHoursChange` mit
> `effective_from` angelegt. Seit #431 trägt diese eine Zeile den **vollständigen
> Vertrags-Snapshot** (alle vier Felder gemeinsam), nicht mehr nur `weekly_hours`.
> `get_schedule_for_date(db, user, datum)` liefert für jeden Tag den damals gültigen
> Snapshot — `get_weekly_hours_for_date` ist seither ein dünner Wrapper darüber. Alte
> Monate bleiben korrekt, neue rechnen mit dem neuen Vertragszustand — gleichermaßen für
> gleichmäßige Verteilung **und** individuellen Tagesplan.
> Seit 1.20.0 trägt dieselbe Zeile auch die **Arbeitszeit-Blöcke**
> (`working_hours_changes.blocks`); NULL heißt dort „keine Blöcke", **nie** Rückfall auf
> `users.work_blocks`. Seit Migration 075 stehen außerdem `vacation_days`, `track_hours`,
> `milog_working_time_account`, `agreed_monthly_hours` und `use_fixed_monthly_target` im
> Snapshot (§8.1, §10.4a). **Vor der ersten Verlaufszeile** gelten zwei Regeln
> (`get_schedule_for_date`): Stunden, Modus, Tageswerte, Arbeitstage und Blöcke kommen aus der
> Benutzerzeile; diese fünf Vertragsfelder dagegen aus der **ersten** Verlaufszeile (die
> Benutzerzeile spiegelt nur den heutigen Stand). Nur wer gar keine Verlaufszeile hat, rechnet
> ganz mit der Benutzerzeile. Wird `first_work_day` vor die älteste Zeile vorverlegt, legt das
> Speichern eine Zeile ab dem neuen Eintritt an (TZ-E, R4-B1-01), damit diese Tage nicht mit
> dem heutigen Stand rechnen.

---

## 3. Tagessoll (daily target)

### 3.1 Gleichmäßige Verteilung (`use_daily_schedule = false`)

```
Tagessoll = weekly_hours / work_days_per_week
```

| weekly_hours | work_days_per_week | Tagessoll |
|---|---|---|
| 40 | 5 | **8,00 h** |
| 20 | 5 | **4,00 h** |
| 20 | 2 | **10,00 h** |
| 24 | 3 | **8,00 h** |

> ⚠️ Der Divisor ist `work_days_per_week`, **nicht** fix 5 — das Ergebnis gilt aber an **jedem**
> Werktag Mo–Fr. Welche Tage frei sind, weiß dieser Modus nicht: 24 h auf 3 Tage ergeben 8 h an
> allen fünf Werktagen, also **40 h Wochen-Soll statt 24 h**. Neu speichern lässt sich
> „Gleichmäßig" deshalb nicht bei weniger als 5 Arbeitstagen (Ausnahmen: ohne Stundenzählung, 0 Wochenstunden;
> ein festes Monats-Soll ist keine Ausnahme, weil Feiertage, Urlaub und Fehltage dort über das Tagessoll
> jedes Werktags zählen, §10); bei weniger Tagen „Nach Tagen" (§3.2) oder „Nach Arbeitsblöcken" (§3.3).
> Bestandsverträge rechnen unverändert und werden der Verwaltung gekennzeichnet (TZ-B in §14).

### 3.2 Individueller Tagesplan (`use_daily_schedule = true`)

`get_daily_target_for_date(user, datum, schedule)` liest aus dem übergebenen
**Vertrags-Snapshot** (`schedule`, aufgelöst über `get_schedule_for_date(db, user, datum)`,
#431) die für diesen **Wochentag** konfigurierten Stunden (`hours_monday … hours_friday`).
Der Snapshot ist ein Pflichtparameter — er liefert für vergangene Daten den damals
gültigen Tagesplan, nicht den heute hinterlegten. Beispiel `8/8/8/0/0`:

| Wochentag | Mo | Di | Mi | Do | Fr | Sa/So |
|---|---|---|---|---|---|---|
| Tagessoll | 8 | 8 | 8 | 0 | 0 | 0 |

> Wie die gleichmäßige Verteilung (§3.1) lässt sich auch dieser Tagesplan über
> „Arbeitszeit anpassen…" mit Wirkungsdatum historisch ändern — inkl. Rückrechnung
> bereits gebuchter Abwesenheiten. Siehe TZ-F in §14.

### 3.3 Tagesplan aus Arbeitszeit-Blöcken (ab 1.20.0)

Im Modus „Nach Arbeitsblöcken" pflegt die Verwaltung je Wochentag bis zu drei Blöcke und eine
„Pause innerhalb der Blöcke". Beim Speichern leitet `work_blocks_service.derive_targets` daraus den
Tagesplan ab und schreibt ihn in die Verlaufszeile (materialisiert):

```
hours_<tag>        = (Σ Blockdauer − pause_minutes) / 60   → quantize(0,000001, ROUND_HALF_EVEN)
weekly_hours       = Σ hours_<tag>
work_days_per_week = Anzahl Tage mit Blöcken
use_daily_schedule = true
```

Danach rechnet alles wie §3.2 — `calculation_service` liest für das Soll **nie** Blöcke. Beispiele:

| Blöcke | Pause | Σ | Tagessoll |
|---|---|---|---|
| 08:00–12:00 + 15:00–18:00 | 30 | 7:00 h | **6,50 h** |
| 08:00–12:05 | 0 | 4:05 h | **4:05 h** (4,083333; Anzeige 4,08) |
| 07:30–12:00 + 13:00–16:25 | 0 | 7:55 h | **7:55 h** (7,916667; Anzeige 7,92) |
| — | 0 | 0 | **0,00 h** |

Minutengenau (seit #592, Migration 078; bis 1.26 auf 0,01 h gerundet): Tagessoll und `net_hours`
(§4) tragen dieselbe Skala von 6 Nachkommastellen, ein exakt nach Blöcken gestempelter Tag ergibt
Saldo **0** — auch über einen ganzen Monat (22 × 4:05 h Soll gegen 22 × 4:05 h Ist). Drei Blöcke zu
55 Min mit je einem Eintrag: 3 × 0:55 h = 2:45 h gegen 2:45 h Soll (bis 1.26: 3 × 0,92 = 2,76 h gegen
2,75 h). Gerundet wird erst für die Anzeige (H:MM bzw. 2 Stellen). Migration 078 hat das Soll jeder
Verlaufszeile mit Blöcken neu aus ihren Blöcken gerechnet (und die Stunden gebuchter Abwesenheiten,
die genau dem alten Tagessoll bzw. dessen Hälfte entsprachen, nachgezogen); von Hand eingetragene
Tagesstunden und Altfenster bleiben unverändert.

Ein mitgeschickter `weekly_hours`/`hours_*`-Wert neben `blocks` wird beim Stundenverlauf mit 422
abgelehnt („Tagesstunden werden aus den Arbeitszeit-Blöcken abgeleitet."); `use_daily_schedule`
und `work_days_per_week` werden still überschrieben. Beim Anlegen einer Person
(`POST /admin/users`) überschreibt die Ableitung die mitgeschickten Werte, statt abzulehnen.

**Altfenster** aus Migration 073 (`pause_minutes` = NULL; ein Block je Tag aus dem früheren
Soll-Fenster #201) kappen nur; ihr Soll kommt weiter aus `weekly_hours`/`hours_*` der Zeile.
Eine Liste mit fünf leeren Tagen gilt wie NULL (keine Blöcke).

### 3.3a Arbeitszeit im Wechsel alle N Wochen (#613, Migration 080)

Arbeitet eine Person in einem festen Rhythmus über 2–12 Wochen (z. B. Woche 1 kurz, Woche 2 lang),
trägt **eine** Verlaufszeile den ganzen Wechsel in `working_hours_changes.rotation`:

```
rotation = {"anchor": "<Montag der Woche 1>",
            "weeks": [{"hours": [Mo, Di, Mi, Do, Fr], "blocks": <Woche> | null}, …]}   (N Einträge)
Zykluswoche(d) = ((d − anchor).Tage // 7) mod N      → nie gerade/ungerade KW, auch vor dem Stichtag
```

- `get_schedule_for_date` setzt an jedem Tag Tagesstunden und Blöcke der **Zykluswoche dieses Tages**
  (`Schedule.rotation` = Wechsel + Wochenindex). Jede Soll-, Gutschrift-, Kappungs- und
  Urlaubsrechnung läuft je Datum und erbt den Wechsel ohne eigenen Zweig.
- Die übrigen Spalten der Zeile tragen das **Mittel** über den Zyklus: `weekly_hours` = Zyklussumme ÷ N,
  `hours_<tag>` = Mittel je Wochentag, `work_days_per_week` = kaufmännisch gerundetes Mittel der Tage
  mit Soll (mindestens 1), `blocks` = NULL. Das Mittel nutzen nur die MiLoG-Monatszeit
  (`weekly_hours × 13/3`, ohne hinterlegte Monatsstunden) und die Anzeige der Wochenstunden.
- Umrechnung der Urlaubstage in Stunden im Urlaubskonto: Zyklusstunden ÷ Zyklustage mit Soll.
- **Urlaub**: ganzer Urlaubstag = Soll 0, Ist 0, 1 Urlaubstag – in jeder Zykluswoche gleich.
  **Krankheit**: Soll bleibt, Gutschrift = Tagessoll der jeweiligen Zykluswoche.
- Blockwochen: je Woche eigene Blöcke und Pause, das Soll leitet `derive_targets` je Woche ab; eine
  Blockwoche ganz ohne Blöcke ist eine freie Woche (Arbeit dort wird mit 0 h angerechnet, bis zur
  Anerkennung).

Beispiel (Kundenfall, erfundene Namen): Petra Schulz Woche 1 Mo–Fr 07:30–12:30 (5 h), Woche 2 Mo–Fr
07:30–18:00 mit 45 Min Pause (9,75 h). Mittel 36,875 h/Woche. Krank am Mittwoch der Woche 1 → Gutschrift
5 h; krank am Mittwoch der Woche 2 → 9,75 h. Bei planmäßiger Arbeit ist der Saldo in jeder Woche 0.

> **Grenze:** Der Wechsel bildet einen **festen** Rhythmus ab. Wird Woche für Woche frei anders verteilt
> als im Vertrag, stimmt die Gutschrift bei Krankheit nicht: Vertrag 5 × 8 h, tatsächlicher Plan Mo 10 h
> und Di–Fr 7,5 h, krank am Montag → Gutschrift 8 h statt 10 h, das Konto zeigt −2 h. Die Schichtplanung
> bleibt davon entkoppelt (#305).

Schreibweg: allein „Arbeitszeit anpassen…“ (`POST …/working-hours-changes` mit `rotation`); daneben
gesendete `weekly_hours`/`hours_*`/`blocks` → 422. Ein um ganze Zyklen verschobener Stichtag ist keine
Änderung. Der Urlaubsanspruch bleibt das ausdrückliche Feld (Vorschlag im Dialog: 30 × mittlere
Zyklustage ÷ 5). Rückwirkende Änderungen kappen je **Datum** neu: Einträge einer unveränderten
Zykluswoche bleiben unberührt.

### 3.4 Allgemeine Regeln

- **Wochenende** (Sa/So): Tagessoll immer `0`.
- **`track_hours = false`**: Tagessoll immer `0` (keine Stundenzählung).
- **Sondertage 24./31.12.** (`half_day` / `free` / `max_hours`): `half_day` und `free` multiplizieren das Tagessoll mit `0,5` bzw. `0`; `max_hours` begrenzt es auf `min(Tagessoll, X)` (siehe §12.2).
- **Verkürzte Tage** (frei gewählte Tage wie Rosenmontag, Tabelle `reduced_days`): Tagessoll = `min(Tagessoll laut Snapshot, X)`, Feiertag schlägt den verkürzten Tag, am Wochenende wirkt er nicht (siehe §12.2).

---

## 4. Ist-Stunden (`net_hours`)

Pro Zeiteintrag (`TimeEntry`):

```
net_hours = max( 0 , (end_time − start_time) − break_minutes − uncredited_minutes )
```

- **Minutengenau** (seit #592): aus ganzen Sekunden als Dezimalzahl mit 6 Nachkommastellen
  (4 h 10 → 4,166667), ganze Minuten zusätzlich als `net_minutes`. Summen (Ist Monat/Jahr, Saldo,
  Überstundenkonto, Wochenübersicht, Journal-Summen, Datei-Exporte) entsprechen damit der Summe der
  angezeigten Tageswerte in Minuten; **gerundet wird erst für die Anzeige**. Bis 1.26 wurde je
  Eintrag auf 0,01 h gerundet und dann summiert (5 × 4 h 10 + 4 h 20 ergab 25,18 h = 25:11 statt 25:10).
  Abgeschlossene Jahre (Jahresabschluss) werden nie neu berechnet: ihr Übertrag kann um Minuten von
  einer heutigen Rechnung abweichen.
- **Floor bei 0**: kann nie negativ werden (offene Einträge ohne `end_time` → 0).
- **Pause** wird in Minuten geführt und abgezogen.
- **Uhrzeit, nicht Zeitzone:** `end_time − start_time` ist die Differenz der Uhrzeiten (Wanduhr).
  Ein Eintrag über die Zeitumstellung (Ende März/Oktober, 02:00–03:00) zählt nach der Uhr, nicht
  nach der tatsächlich vergangenen Zeit. Die Ruhezeit nach § 5 ArbZG rechnet dagegen echte
  Stunden (`timezone_service.hours_between`, UTC).
- **`uncredited_minutes`** = gestempelte Minuten in der Lücke zwischen zwei Arbeitszeit-Blöcken
  (§4.1); immer serverseitig berechnet, nie Eingabe. Ohne Blöcke 0.
- Der SQL-Ausdruck (Summen in der Datenbank) rechnet dasselbe ungerundet; Python- und SQL-Summe
  stimmen bis auf die sechste Nachkommastelle je Zeile überein.

### 4.1 Arbeitszeit-Blöcke und Kappung

Sind für den Tag Blöcke hinterlegt (`work_window_service.get_scheduled_blocks`, datumsaufgelöst über
`get_schedule_for_date`), kappt `work_window_service.clamp()` mit dem Puffer `g`
(`work_window_grace_minutes`, Default 15) und liefert `ClampResult(eff_start, eff_end, raw_start,
raw_end, uncredited_minutes, grace_minutes)`:

1. **Hülle:** Beginn vor `erster Block − g` wird auf diese Grenze verschoben, Ende nach
   `letzter Block + g` ebenso; die Rohstempel stehen in `raw_start_time`/`raw_end_time` (§16 ArbZG).
   Liegt der Eintrag ganz außerhalb der Hülle, wird er auf 0 h zusammengezogen (Beginn = Ende), die
   Rohstempel bleiben. Ein Altfenster mit dem Platzhalter-Ende 23:59 (vor 1.20.0 nur ein Soll-Beginn
   hinterlegt) kappt kein Ende.
2. **Lücken:** Jede Lücke zwischen zwei Blöcken schrumpft um `g` an beiden Rändern (`credit_gaps`);
   eine Lücke ≤ 2 × g verschwindet. Die Überlappung des (an der Hülle gekappten) Eintrags mit den
   geschrumpften Lücken ist `uncredited_minutes` (je Lücke einzeln: `gap_segments`). Ein Beginn in
   der Lücke wird **nicht** verschoben (UNIQUE auf Beginn je Tag).
3. **Werktag ohne Blöcke** (`credit_blocks` → `[]`): Hat die Woche des Snapshots Blöcke im
   Blockmodell, aber der Werktag (Mo–Fr, kein Feiertag, kein `free`-Sondertag) keinen, wird jeder
   geschlossene Eintrag auf 0 h zusammengezogen wie ganz außerhalb der Hülle (Beginn = Ende,
   Rohstempel bleiben); ein offener Eintrag behält seinen Beginn. Angerechnet wird erst nach
   `credit_override`. Altzeilen aus Migration 073 (ein `pause_minutes` = NULL) sind ausgenommen:
   dort bleibt ein Tag ohne Fenster ungekappt. Bis 1.20.3 zählte Arbeit an solchen Tagen voll.
   **Keine Kappung** (`uncredited_minutes` = 0, keine Rohstempel): keine Blöcke im Snapshot, Wochenende,
   Feiertag des Mandanten, Sondertag `free` (#484), `track_hours = false`, `credit_override`
   (anerkannt). Ein `half_day`-Sondertag hat ein Soll und behält seine Blöcke. Ein offener Eintrag
   (`end = None`) wird nur an der Hülle gekappt.
4. **Puffer je Eintrag:** Der angewandte Puffer steht in `clamp_grace_minutes`. Neuanlagen nehmen
   den aktuellen Mandanten-Puffer; jede Einzel-Neukappung eines gespeicherten Eintrags (Ausstempeln,
   Bearbeiten, Datumswechsel, Antragsgenehmigung, XLS-Überschreiben, Auto-Close) nimmt dessen
   gespeicherten Puffer (`grace_for_entry`; NULL – Bestand vor 1.20.0 oder nie gegen Blöcke gekappt,
   z. B. an einem Wochenende angelegt – → aktueller Puffer). Ein Speichern ohne Kappung (etwa
   Wochenende, Feiertag, anerkannt) lässt einen gespeicherten Puffer stehen. Nur die Massen-Neukappung einer
   Arbeitszeit-Änderung (TZ-G) nimmt den aktuellen Puffer und schreibt ihn neu.
   Schickt ein Formular die gekappte Zeit unverändert zurück, rechnet die Neukappung mit dem
   Rohstempel weiter (`unclamp_input`); die Massen-Neukappung geht immer vom Rohstempel aus, ohne
   Rohstempel von der gespeicherten Zeit. Bei der Genehmigung eines Änderungsantrags gilt auch die
   Zeit als zurückgeschickt, die beim Stellen des Antrags angerechnet war (Beginn und Ende,
   `request_start_for_approval`/`request_end_for_approval`) – eine Neukappung zwischen Antrag und
   Genehmigung macht sie nicht zur neuen Eingabe, der Rohstempel bleibt.
   Jede Bearbeitung mit einer Uhrzeit oder einem Datum (MA- und Admin-`PUT`) kappt **beide** Seiten neu
   aus den rekonstruierten Rohstempeln, auch wenn nur Beginn oder Ende mitkommt; `start/end_time` und
   `raw_*` entstehen aus demselben Kappungslauf (R2-B1-01). Bis 1.28.2 blieb bei einem Eintrag ganz vor
   oder hinter den Blöcken die nicht geschickte Seite ungekappt. Die Formulare schicken immer beide Zeiten.
5. **Auto-Close:** Ein offener Eintrag eines vergangenen Tages wird mit Ende 23:59 über `clamp`
   geschlossen (`auto_closed = true`); angerechnet wird bis `letzter Block + g`, 23:59 bleibt als
   `raw_end_time` stehen, gilt aber nicht als Stempel (keine Anwesenheit, kein „nicht angerechnet",
   Anerkennen → 400). Wird ein tatsächliches Ende eingetragen – auch ein echtes 23:59 nach einem
   Spät- oder Notdienst –, ist das eine Korrektur (`end_is_correction`): `auto_closed = false`, das
   Ende wird gegen die Hülle gekappt wie jedes andere. An einem Werktag ohne Blöcke (`credit_blocks` → `[]`)
   kollabiert auch der automatisch geschlossene Eintrag auf 0 h. Kappt der Auto-Close nicht (keine
   Blöcke im Snapshot, Wochenende/Feiertag, `track_hours = false`, halboffenes Altfenster, Hülle bis 23:59), ist das wirksame Ende selbst
   23:59; ein zurückgeschicktes 23:59 bleibt dort Echo, das Kennzeichen bleibt. Ebenso bleibt ein
   eingetragenes Ende minutengleich mit dem wirksamen Ende (z. B. 18:15) Echo: Anerkennen → 400,
   „Anrechnung beantragen" verlangt ein anderes Ende (`credit_override_service.lacks_actual_end`).

**Beispiele** (Blöcke Mo 08:00–12:00 + 15:00–18:00, Pause im Plan 0, g = 15 → Hülle 07:45–18:15,
Lücke 12:15–14:45):

| Fall | gestempelt | gespeichert | Rohstempel | `uncredited` | `net_hours` | nicht angerechnet |
|---|---|---|---|---|---|---|
| durchgestempelt | 08:00–18:00 | 08:00–18:00 | – | 150 | **7,50 h** | 150 |
| Ausstempeln 12:05 | 08:00–12:05 | 08:00–12:05 | – | 0 | 4:05 h (4,083333) | 0 |
| ganz in der Lücke | 12:30–14:30 | 12:30–14:30 | – | 120 | 0,00 h | 120 |
| Hülle und Lücke | 07:00–19:00 | 07:45–18:15 | 07:00 / 19:00 | 150 | 8,00 h | 240 |
| ganz vor der Hülle | 05:00–07:00 | 05:00–05:00 | 05:00 / 07:00 | 0 | 0,00 h | 120 |
| Pause 30 und Lücke | 08:00–18:00 | 08:00–18:00 | – | 150 | 7,00 h | 150 |
| vergessen auszustempeln (Auto-Close) | 08:00–offen | 08:00–18:15 | – / 23:59 | 150 | 7,75 h | 150 |
| anerkannt, Pause 45 | 08:00–18:00 | 08:00–18:00 | – | 0 | 9,25 h | 0 |

**„Nicht angerechnet"** (`work_window_service.not_credited_minutes`, Frontend-Zwilling
`utils/workBlocks.ts::notCreditedMinutes`) = `uncredited_minutes` + die an der Hülle abgeschnittenen
Minuten (`eff_start − raw_start`, `raw_end − eff_end`); beim Auto-Close zählt die Endseite nicht.
Jede Seite endet an der gestempelten Spanne: wer 05:00 ein- und 06:00 wieder ausstempelt (beides
vor der Hülle 07:45), hat 60 Minuten nicht angerechnet, nicht 165.
Diese Zahl steht unter dem Eintrag, im Monatsjournal („Anwesenheit nicht angerechnet") und in der
Exportspalte „Nicht angerechnet (Min)".

**Anerkennen** (`credit_override = true`, `POST /admin/time-entries/{id}/credit-override`): Der
Eintrag bekommt seine Rohstempel als wirksame Zeiten, `uncredited_minutes` = 0, und wird von keiner
späteren Kappung mehr erfasst. Steht am Tag eine Abwesenheit (Misch-Tag), klemmt
`calculation_service.reapply_f1_for_day` deren `hours` danach neu auf den nicht gearbeiteten Rest
(F1, TZ-E, „Misch-Tage") — die Rückrechnung für genau diesen Tag, `raw_hours` bleibt stehen; je
angeglichener Abwesenheit eine Protokollzeile unter der Quelle `credit_override`.

**ArbZG:** §3 und §4 rechnen hart auf der angerechneten Zeit; ein Lückensegment ≥ 15 Min zählt für
§4 als Pausenabschnitt (`validate_daily_break(…, uncredited_segments=…)`). Zur §4-Tagesprüfung gehört
Satz 3 (nie länger als 6 h am Stück ohne Pause, R1-D-02, `continuous_work_violations`): Einträge mit
weniger als 15 Min Abstand bilden einen Arbeitsblock; eine erfasste Pause teilt ihren Eintrag in so
viele Abschnitte, wie sie 15-Minuten-Stücke hat (ein Lückensegment ≥ 15 in einen weiteren), jeweils
so günstig gelegen wie möglich — ihre genaue Lage ist nicht erfasst. Beispiel: 07:30–14:30 ohne
Pause + 15:00–15:05 → Fehler, obwohl der Abstand von 30 Min die Tagespause deckt; 08:00–12:00 +
12:30–17:00 → in Ordnung. Der XLS-Import legt dafür zuerst je nötigem Abschnitt 15 Min in die Zeile
mit der meisten Arbeit, danach die Tagespause nach Satz 1 — die **kleinste** Pause, mit der dieselbe
Tagesprüfung wie bei der Erfassung von Hand besteht (`validate_daily_break`; die Pause senkt die
angerechnete Zeit und damit den Bedarf, R4-D-02). Eine Zeile ohne weitere Einträge am Tag: Spanne
≤ 6:00 h → 0, 6:01–6:15 → 15 (Satz-3-Abschnitt, danach ≤ 6 h Arbeit), 6:16–6:29 → Spanne − 6 h,
6:30–9:30 → 30, 9:31–9:44 → Spanne − 9 h, ab 9:45 → 45 (bis 1.28.2 aus der Spanne ohne Pause:
6:01 → 30, 9:01 → 45); kann er die Pause nicht unterbringen (sie
gehörte in einen stehenden Eintrag), übernimmt er den Tag nicht. Der Bericht „Höchstarbeitszeit und
Pausenausnahmen" führt solche Tage unter „Pause zu kurz" (Spalte „Am Stück > 6 h"). Zusätzlich weiche
Hinweise auf der Anwesenheit laut Stempel (`presence_minutes` = `(raw_end or end) −
(raw_start or start) − Pause`, beim Auto-Close bis zum wirksamen Ende): `PRESENCE_DAILY_HOURS`
(> 10 h), `PRESENCE_BREAK` (> 6 h ohne ausreichende erfasste Pause), `PRESENCE_WEEKLY_HOURS`
(> 48 h je Kalenderwoche) – jeweils nur, wenn die harte Prüfung auf angerechneter Zeit nicht schon
gegriffen hat (`presence_service`); `BREAK_IN_GAP`, wenn Pause **und** Lücke am selben Eintrag
abgezogen werden. §5 rechnet gegen die Rohstempel; beim automatisch geschlossenen Eintrag ab dem
wirksamen Ende (`work_window_service.presence_end`, 23:59 ist kein Stempel, P18). Die weiche Warnung
`REST_TIME_WARNING` (unter 11 h) kommt seit R1-D-01 an jedem Schreibweg aus derselben Prüfung
`rest_time_service.rest_time_warnings`: zum letzten Arbeitsende des letzten Tages mit Einträgen davor, wenn der
Eintrag den Tag beginnt, und zum ersten Beginn des nächsten Arbeitstags, wenn er ihn beendet (H:MM,
abgerundet; nicht für Personen nach § 18 ArbZG). Die
24-Wochen-Auswertung (§3 ArbZG, Admin → Berichte) zeigt neben dem Durchschnitt der angerechneten Zeit je Werktag zusätzlich die
„Anwesenheit laut Stempel" (Σ `presence_minutes`, `presence_hours`/`presence_average` und je
Kalenderwoche `presence_weeks`); diesen Wert ändert keine Neukappung – außer bei automatisch
geschlossenen Einträgen: ihre Anwesenheit zählt bis zum wirksamen Ende, und das verschiebt eine
Neukappung mit (Auto-Close 08:00–18:15, neue Hülle bis 17:15 → Ende 17:15, Rohende 18:15, 60 Min
weniger Anwesenheit). Das Fenster umfasst genau 168 Tage einschließlich Stichtag (Stichtag
29.12.2026 → ab 15.07.2026).

**Nenner der Durchschnitte (§ 3 Satz 2, § 6 Abs. 2 ArbZG, Audit 2026-11-07 A1-13):**
`reports.averaging_workdays` = Werktage Mo–Sa des Zeitraums, ohne Feiertage, nur im
Beschäftigungsfenster — unabhängig vom Vertrag. Abwesenheiten
(`VACATION`/`SICK`/`TRAINING`/`OTHER`/`PAID_LEAVE`) sind neutral, aber nur für die abwesende Zeit:

```
Werktag-Anteil = max(1 − abwesender Anteil, gearbeitete Minuten ÷ 480), mindestens 0, höchstens 1
```

Abwesender Anteil: ganzer Tag 1, halber Tag ½ (zwei Hälften = 1), mit Uhrzeit Dauer ÷ 8 h.
Beispiele Dezember 2026 (25 Werktage):

| Dienste und Urlaub | Rechnung | Ø je Werktag |
|---|---|---|
| 20 × 9 h, dazu 2 halbe Urlaubstage mit je 4 h Arbeit | 188 h ÷ 24 | 7,83 h, konform |
| 15 × 10 h, dazu 10 halbe Urlaubstage mit je 4 h Arbeit | 190 h ÷ 20 | 9,50 h, Verstoß |
| 13 × 10 h, dazu 12 ganze Urlaubstage mit je 0:30 h Arbeit | 136 h ÷ 13,75 | 9,89 h, Verstoß |

Fiele der ganze Tag heraus, stünde die Arbeit nur im Zähler und der Schnitt wäre zu hoch; zählte er
ganz, wirkte Urlaub wie ein Ausgleich. Urlaub und Krankheit bleiben nach Art. 16 lit. b RL 2003/88/EG neutral (als 0-h-Werktag
verdünnten sie den Schnitt); Fortbildung ebenso, weil sie nicht als Zeiteintrag im Zähler steht.
Nur der Freizeitausgleich (`OVERTIME`) bleibt ein 0-h-Werktag — er ist der Ausgleich selbst. Vorher Mo–Fr mit Tagessoll > 0, während
Samstagsarbeit im Zähler stand (45 h in 5 Tagen = Ø 9 h statt 7,5 h; Teilzeit 3 × 10 h = Ø 10 h
statt 5 h). Derselbe Nenner speist den Monatsdurchschnitt für Nachtarbeitnehmer im §6-Bericht
(Ø ≤ 8 h je Werktag im Kalendermonat; nur vergangene Monate mit Einträgen, ohne Werktag kein Urteil).

**§11 Sonntagsauswertung bei Teiljahren (Review 2026-11-11, calc-05):** `reports.get_sunday_summary`
zählt Sonntage und gearbeitete Sonntage nur im Beschäftigungsfenster der Person
(`first_work_day`/`last_work_day`). Für ein Teiljahr (`partial_year = true`) gilt die
Mindestzahl freier Sonntage anteilig: `min_free_sundays = aufrunden(15 × Sonntage im Fenster ÷
Sonntage im Jahr)`; Ganzjahrespersonen behalten 15. Das Gesetz (§ 11 Abs. 1 ArbZG) nennt die 15
nur je Kalenderjahr; die anteilige Regel ist eine Festlegung von PraxisZeit (Aufrunden = strengere
Seite), keine Gesetzesvorgabe. Die Auswertung zeigt den Hinweis „Teiljahr“.

**§11 Ersatzruhetag (A1-01):** Ein Tag zählt als Ersatzruhetag, wenn er Mo–Sa liegt, vorbei ist
(vor heute), kein Feiertag, im Beschäftigungsfenster, ohne Zeiteintrag, ohne Abwesenheit außer
`OTHER`/`OVERTIME`/`PAID_LEAVE` (so wird ein gewährter Ruhetag eingetragen) — und die Person sonst
gearbeitet hätte: Tagessoll > 0 laut Snapshot oder an diesem Wochentag in mindestens 2 der 4
Vorwochen gearbeitet. Jeder Ruhetag gleicht genau einen Sonn-/Feiertagseinsatz aus (Zuteilung je
Ruhetag an den offenen Einsatz mit der frühesten Frist). Zugeteilt wird fortlaufend ab dem ersten
erfassten Einsatz der Person bis 8 Wochen nach Jahresende, gemeldet werden nur die Einsätze des
Berichtsjahres. Ein Ruhetag steht damit in jedem Jahresbericht beim selben Einsatz: Dienst am
25.12.2026 und am So 03.01.2027, einziger Ruhetag am 11.01.2027 → er gehört zum 03.01., der 25.12.
ist nach Fristende ein Verstoß im Bericht 2026. Die Frist schließt den Einsatztag ein (§ 11 Abs. 3
ArbZG): Sonntag Einsatztag + 13 Tage, Feiertag Einsatztag + 55 Tage (25.12.2026 → 18.02.2027).
Frist noch nicht vorbei → „Frist läuft", sonst Verstoß.

### 4.2 Gutgeschriebene Abwesenheiten

Zusätzlich zu den Zeiteinträgen zählen **Fortbildung (TRAINING)** und **Krankheit (SICK)**
als geleistete Ist-Stunden (§3 EntgFG): ihre gebuchten `hours` werden zum Ist addiert.

```
Monats-Ist = Σ net_hours(Zeiteinträge im Beschäftigungsfenster)
           + Σ hours(TRAINING + SICK im Beschäftigungsfenster) × Tagesgewicht
```

> Im Minijob-Fixmodus (§10.5) kommt eine dritte, ebenfalls gutgeschriebene Quelle
> hinzu (Feiertag/VACATION/PAID_LEAVE auf einem geplanten Tag) — Details dort.

#### Die Gutschrift folgt der Soll-Struktur des Tages

Der **Zweck** der Gutschrift ist Saldo-Neutralität: Krankheit und Fortbildung reduzieren
das Soll *nicht* (§5), stattdessen gleicht die Gutschrift auf der Ist-Seite es aus — der
Saldo des Tages bewegt sich nicht. Das funktioniert nur, solange die Gutschrift **denselben
strukturellen Regeln folgt wie das Soll**. Deshalb wird jede gutgeschriebene Abwesenheit mit
dem Gewicht ihres Tages multipliziert (`calculation_service.credit_day_weight`):

| Tag | Tages-Soll | Gewicht der Gutschrift |
|-----|-----------|------------------------|
| Regulärer Arbeitstag | volles Tagessoll | **1,0** |
| Samstag / Sonntag | 0 (übersprungen) | **0** |
| Gesetzlicher Feiertag | 0 | **0** |
| Sondertag 24./31.12. als **„halber Feiertag"** | 0,5 × Tagessoll (#146) | **0,5** |
| Sondertag 24./31.12. als **„frei"** | 0 | **0** |
| **Verkürzter Tag** (24./31.12. als „Verkürzt auf X Stunden" oder Eintrag unter „Verkürzte Tage") | `min(t, X)` | **`min(t, X) ÷ t`** (t = ungewichtetes Snapshot-Soll; t = 0 → 0) |

> **Wochentag ohne Soll** (0 h im Tagesplan, Wochentag ohne Blöcke): Das Gewicht ist 1,0,
> die gespeicherten `hours` sind dort aber 0 — gebucht wird an einem solchen Tag nicht, und
> wird er erst durch eine Arbeitszeit-Änderung frei, setzt die Rückrechnung Krank und
> Fortbildung dort auf 0 (seit 1.20.0, §14 TZ-E). Die Gutschrift ist also auch hier 0 —
> ausgenommen Bestand aus früheren Versionen: Solche Zeilen tragen ihre alten Stunden, bis die
> nächste Arbeitszeit-Änderung, deren Wirkungsbereich den Tag umfasst, sie auf 0 setzt
> (§14 TZ-E „Bestand"). **Nie** auf 0 gesetzt werden Alt-Zeilen ohne Halbtags-Information
> (`half_day IS NULL` — gebucht vor dem Update auf 1.10.0, über einen genehmigten
> Änderungsantrag vor dem Update auf 1.16.0):
> Die Rückrechnung lässt sie immer stehen (§14 TZ-E). Ein Kranken- oder Fortbildungstag dieser
> Art behält an einem Wochentag ohne Soll seine Gutschrift, jetzt und bei jeder späteren
> Änderung; bei Bedarf korrigiert die Verwaltung ihn von Hand (Abwesenheit löschen).

**Grundsatz:** An einem Tag ohne Arbeitspflicht kann keine Arbeitspflicht ausfallen — es gibt
kein Soll, das auszugleichen wäre. Rechtlich ordnet **§ 4 Abs. 2 EntgFG** den Feiertag
ausdrücklich der Feiertagsvergütung nach § 2 EntgFG zu, nicht zusätzlich der
Entgeltfortzahlung wegen Krankheit nach § 3 EntgFG.

**Wichtig — die Regel lautet „kein Soll, keine Gutschrift", nicht „Gutschrift = Soll":**
An einem regulären Arbeitstag bleibt die Gutschrift **ungedeckelt**. Eine Fortbildung, die
länger dauerte als der Arbeitstag, ist echte Mehrarbeit und bleibt es.

##### Rechenbeispiel

Vollzeit, 8 h/Tag. Der Mitarbeiter ist vom **24.12. bis 28.12.2026** durchgehend
krankgeschrieben. Der 24.12. ist als **„halber Feiertag"** konfiguriert, der 25. und 26.12.
sind gesetzliche Feiertage, der 27.12. ist ein Sonntag, der 28.12. ein regulärer Montag.

Die Buchung legt dabei **nur zwei Zeilen** an — für den 24.12. und den 28.12., je mit dem
vollen Tagessoll `hours = 8`. Wochenenden und die zum Buchungszeitpunkt bekannten Feiertage
nimmt jeder Buchungspfad vorab aus dem Zeitraum heraus (`absences.create_absence`,
`review_vacation_request`, `_create_closure_absences`; der Änderungsantrags-Pfad lässt ein
Wochenenddatum zwar zu, leitet die Stunden aber aus dem Tagessoll ab, das samstags und
sonntags 0 ist).

| Datum | Art des Tages | Soll | `hours` | Gewicht | Ist-Gutschrift | Saldo-Effekt |
|-------|---------------|-----:|--------:|--------:|---------------:|-------------:|
| Do 24.12. | halber Feiertag | 4,00 h | 8,00 h | 0,5 | 4,00 h | **0,00 h** |
| Fr 25.12. | Feiertag | 0,00 h | — | — | 0,00 h | **0,00 h** |
| Sa 26.12. | Feiertag + Samstag | 0,00 h | — | — | 0,00 h | **0,00 h** |
| So 27.12. | Sonntag | 0,00 h | — | — | 0,00 h | **0,00 h** |
| Mo 28.12. | Arbeitstag | 8,00 h | 8,00 h | 1,0 | 8,00 h | **0,00 h** |
| **Summe** | | **12,00 h** | 16,00 h | | **12,00 h** | **0,00 h** |

Der Krankheitszeitraum ist damit vollständig saldo-neutral — genau wie beabsichtigt.

> **Warum es das Gewicht 0 für Feiertage trotzdem braucht.** Der Ausschluss beim Buchen ist
> eine Momentaufnahme gegen eine **veränderliche** Feiertagstabelle. Eine bereits gebuchte
> Abwesenheit kann nachträglich auf einem Feiertag liegen: wenn der Mandant das Bundesland
> wechselt (`holiday_state` löscht die workalendar-Feiertage und erzeugt sie für alle Jahre neu,
> ohne bestehende Abwesenheiten zu prüfen), wenn ein Admin einen eigenen Feiertag auf ein bereits
> gebuchtes Datum legt, oder wenn in ein Jahr gebucht wurde, für das noch keine Feiertage
> synchronisiert waren. Dieselbe Regel gilt seit R1-B2-01 für den **Urlaubsverbrauch** (§8.2,
> `vacation_day_weight`): eine solche Zeile kostet keinen Urlaubstag. Für **Wochenenden** gilt das nicht — dort entsteht über keinen
> Buchungspfad eine Zeile mit Stunden; das Gewicht 0 ist dort reine Absicherung.

> **Vorher (bis einschließlich 1.17.0) war das falsch:** die Gutschrift summierte `hours` roh.
> Derselbe Zeitraum ergab 12,00 h Soll gegen **16,00 h** Ist = **+4,00 h Überstunden** aus dem
> Nichts. Der Regelfall war also der Halbtags-Sondertag: ein Kranktag am 24.12. brachte 4 h
> Soll gegen 8 h Gutschrift = +4 h — erreichbar über die ganz normale Krankmeldung. Liegt eine
> Zeile zusätzlich auf einem nachträglich entstandenen Feiertag (siehe Kasten oben), kam je
> solchem Tag ein volles Tagessoll dazu.

Die Regel gilt an **allen** Flächen, die die Gutschrift kennen: `get_range_actual` (und damit
`get_monthly_actual`), `get_overtime_account`, `get_overtime_history_detailed` (speist die
MiLoG-Fälligkeit, §10.4), `get_ytd_summary` und die Tageszeilen des Monatsjournals. Die
Summenzeilen der Datei-Exporte ziehen ihre Ist-Zahl seit 1.18.0 direkt aus
`get_monthly_actual` und tragen die Gutschrift damit automatisch mit (§16-Beleg und Bildschirm
können nicht mehr auseinanderlaufen); die **Per-Tag-Spalte „Netto (Std)"** dieser Dateien
zeigt bewusst nur die **angerechnete Arbeitszeit der Zeiteinträge** (Σ `net_hours`, ohne
Gutschrift; außerhalb des Beschäftigungsfensters 0), die Abwesenheit steht in der Spalte
daneben. „Angerechnet" heißt: bei Arbeitszeit-Blöcken (§4.1) die gekappte Zeit nach Abzug
der Lücke — Von/Bis kommen aus `start_time`/`end_time`, Netto aus `net_hours` (mit
`uncredited_minutes`). „Stempelzeit" oder „tatsächlich erfasst" wäre deshalb die falsche
Beschreibung — die tatsächlichen Stempel (`raw_*`) stehen seit Audit 2026-11-07 (A2-4) in der
angehängten Spalte „Gestempelt (Von–Bis)" (PDF: „Gestempelt (Anwesenheit)").

Die **Per-Tag-Spalte „Differenz"/„Diff."** ist dagegen eine Saldo-Aussage und rechnet seit
#497 `Netto + Gutschrift − Soll`, mit der Gutschrift aus
`calculation_service.credited_absence_hours` (= Σ `hours` der TRAINING/SICK-Abwesenheiten des
Tages × `credit_day_weight`, dieselbe Regel wie `get_range_actual`; das Monatsjournal nutzt
denselben Helfer). Ein Krank-/Fortbildungstag steht damit bei ±0, und Σ „Differenz" =
„Saldo Monat" (XLSX/PDF/ODS, Monat und Jahres-Mitarbeiterblatt). Vorher stand dort
`Netto − Soll`: ein Kranktag erschien als −Tagessoll, im Widerspruch zur Summenzeile
desselben Blatts. **Ausnahme Fix-Modus** (#377 Baustein 2b): dort ist das Monats-Soll flach,
die Tageszeilen der Dateien summieren sich weiterhin nicht darauf — verbindlich ist die
Summenzeile.

Geteilte Dienste (#498): Von/Bis bleiben der Rahmen des Tages (erster Beginn, spätestes
Ende); XLSX/ODS hängen „Unterbrechung (Min)" (Zeit ohne Eintrag zwischen den Einträgen,
Vereinigung der Intervalle über `export_service.day_work_blocks`) und „Zeiteinträge" als
Spalten 11/12 an, das PDF zeigt „Unterbr. (Min)" als Spalte 6 neben der Pause. Damit gilt je Zeile
`Bis − Von − Pause − Unterbrechung − Σ uncredited_minutes = Netto` — **außer** bei überlappenden
Einträgen (eine Überschneidungsprüfung gibt es nicht; Netto summiert `net_hours` und zählt die
Überlappung doppelt), bei einem noch laufenden Eintrag (er zählt mit 0 h, „Bis" = spätestes Ende
der geschlossenen Einträge) und außerhalb des Beschäftigungsfensters (Netto 0, Stempel
sichtbar). Die Zeilenregel steht an `export_service.day_credit_minutes`. Spalte 12 listet die
**Zeiteinträge** des Tages („07:42–12:02, 14:15–16:30"), nicht die Arbeitszeit-Blöcke des
Vertrags.

Seit 1.20.0 hängt jede Datei die Spalte **„Nicht angerechnet (Min)"** an (XLSX/ODS Spalte 13,
PDF 12. Spalte, Kopf zweizeilig „Nicht angerechnet (Min)"): Σ `not_credited_minutes` der Einträge
des Tages in ganzen Minuten, Summenzeile = Σ Monat (XLSX/ODS „Nicht angerechnet (Min) Monat:", im
Jahres-Mitarbeiterblatt „… Jahr:"; PDF „Nicht angerechnet (Min):"). In der Zeilenregel steht
bewusst **nicht** „− Nicht angerechnet": die Spalte enthält zusätzlich die an der Hülle
abgeschnittenen Minuten, die in Von/Bis schon fehlen. Beispiel Hülle und Lücke (§4.1):
18:15 − 07:45 = 10:30 h; − 150 Min = 8:00 h = Netto; die Spalte zeigt 240.

**Tatsächliche Stempel (Audit 2026-11-07 A2-4, `export_service.day_stamps`):** XLSX/ODS hängen in
Monat und Jahres-Mitarbeiterblatt die Spalten 14 „Gestempelt (Von–Bis)" (je Eintrag
`raw_start_time or start_time` bis `work_window_service.presence_end`, beim Auto-Close das
wirksame Ende mit „(automatisch geschlossen)"), 15 „Anwesenheit laut Stempel (Std)"
(Σ `presence_minutes`, über 10 h markiert: XLSX rot, ODS fett) und 16 „Pausenausnahme (§4 ArbZG)"
(`break_waiver_reason`) an; das PDF die 13. Spalte „Gestempelt (Anwesenheit)" und
„§4-Ausnahme: …" in der Bemerkung. Eine Begründung für mehr als 10 Stunden (§ 3) steht in allen drei
Formaten in der Spalte „Bemerkung" als „Mehr als 10 Stunden: …" (`max_hours_remarks`). Von/Bis bleiben die angerechneten Zeiten.

**Maskierung in den Datei-Exporten (A2-11/S2-12):** ohne „Krankheitsdaten einschließen" zeigen alle
drei Exporter `SICK` und jede Abwesenheit mit eigenem Grund (`reason_id`) als „Abwesenheit"
(Notiz entfällt) und das Kennzeichen „Nachtarbeitnehmer (§6 Abs. 2)" als „–"
(`export_service._absence_export_label`, `night_worker_export_value`). `OTHER` und `PAID_LEAVE`
bleiben bewusst im Klartext (Produktentscheidung: die Dateien bekommt nur die Verwaltung, die die
Art der Freistellung für Lohn und Saldo braucht; die Kollegen-Feeds maskieren sie). Nachtarbeitstage
je Tag bleiben sichtbar (Arbeitszeit, kein Status).

---

## 5. Monats-Soll

`get_monthly_target(db, user, jahr, monat)` iteriert **jeden Kalendertag** des Monats:

```
für jeden Tag d im Monat:
    überspringe, wenn Wochenende (Sa/So)
    überspringe, wenn d außerhalb [first_work_day, last_work_day]   (#193)
    überspringe, wenn d Feiertag (tenant-scoped)
    überspringe, wenn d ein GANZTÄGIGER Abwesenheitstag ist, der das Soll reduziert
                (steht dort zusätzlich ein Zeiteintrag: F1, Soll = min(Tagessoll, gearbeitet))
    schedule = get_schedule_for_date(db, user, d)                   (#431)
    tagessoll = get_daily_target_for_date(user, d, schedule)
    tagessoll = special_day_target(d, tagessoll, cfg)               (#146, Teil B)
                (half_day ×0,5 · free ×0 · max_hours min(t, X) · verkürzter Tag min(t, X))
    tagessoll ×= 0,5, wenn die soll-reduzierende Abwesenheit ein Halbtag ist
                (unabhängig von einem Zeiteintrag am Tag — die F1-Regel min(Tagessoll, gearbeitet)
                 gilt nur bei GANZTÄGIGER Abwesenheit; `_day_soll_contribution`)
    Monats-Soll += tagessoll
```

**Welche Abwesenheiten reduzieren das Soll?** Alle **außer** `TRAINING`, `SICK`, `OVERTIME`
(siehe Matrix §6). D. h. **VACATION, OTHER, PAID_LEAVE** reduzieren das Soll (der MA muss an
diesen Tagen nicht arbeiten); TRAINING/SICK reduzieren es nicht (sie zählen stattdessen als Ist).

> **Optionaler Stichtag:** `get_monthly_target`/`get_monthly_actual` akzeptieren einen
> optionalen `up_to_date`-Parameter, der Soll und Ist zusätzlich an einem Datum kappt. Live-
> Anzeigen füttern hier den **Saldo-Stichtag** aus `get_soll_cutoff_date()` (§7.4); ohne
> diesen Parameter (Default `None`) gilt die volle Monatslogik oben unverändert — so rechnen
> Datei-Exporte/Journal/Jahresabschluss (§9–§15 Worked Examples).
>
> **Minijob-Fixmodus (`use_fixed_monthly_target`, §10.5):** verzweigt früh auf ein **festes**
> Monats-Soll (`agreed_monthly_hours`, pro-rata) statt der Per-Tag-Summe oben — Details §10.5.

---

## 6. Abwesenheits-Typen-Matrix

Wie jeder Abwesenheitstyp Soll, Ist und Urlaubskonto beeinflusst:

| Typ | reduziert Soll? | zählt als Ist? | bucht `hours` | belastet Urlaubsbudget? | Effekt aufs Konto |
|-----|:---:|:---:|---|:---:|---|
| **VACATION** (Urlaub) | ✅ ja | ❌ nein | Tagessoll des Tages | ✅ ja | saldo-neutral; zieht Urlaubstag |
| **SICK** (Krank) | ❌ nein | ✅ ja | Tagessoll des Tages | ❌ nein | saldo-neutral (Soll bleibt, Ist gutgeschrieben) |
| **TRAINING** (Fortbildung) | ❌ nein | ✅ ja | Tagessoll des Tages | ❌ nein | saldo-neutral (zählt als gearbeitet) |
| **PAID_LEAVE** (bezahlte Freistellung) | ✅ ja | ❌ nein | Tagessoll des Tages | ❌ **nein** | saldo-neutral wie OTHER, aber **kein** Urlaubsverbrauch |
| **OTHER** (sonstige, inkl. unbezahlt entschuldigt) | ✅ ja | ❌ nein | Tagessoll des Tages | ❌ nein | saldo-neutral, aber **unbezahlt** (Lohn gekürzt) |
| **OVERTIME** (Überstundenausgleich) | ❌ **nein** | ❌ nein (Ist = 0) | **explizite** Stunden (ohne Wirkung aufs Konto) | ❌ nein | **Soll bleibt, Ist = 0 h → Überstundenkonto sinkt** um das Tagessoll |

> **SICK/TRAINING — „zählt als Ist" gilt nur, soweit an diesem Tag auch ein Soll steht:**
> die Gutschrift wird mit dem Tagesgewicht multipliziert (Wochenende/Feiertag 0,
> „halber Feiertag" 24./31.12. 0,5, „frei" 0, verkürzter Tag `min(t, X) ÷ t`) — siehe §4.2. Sonst entstünden Überstunden für einen
> Tag, an dem gar nicht gearbeitet worden wäre.
>
> **OVERTIME-Sonderregel (CLAUDE.md):** Beim Überstundenausgleich bleibt das **Soll bestehen**
> und das **Ist ist 0 h** für den Tag — dadurch reduziert sich das Überstundenkonto. Soll wird
> **nicht** reduziert.
>
> **Buchung der `hours`:** Bei Voll-Tag-Typen wird `hours` = **Tagessoll des konkreten Tages**
> gebucht (nicht der 8-h-Client-Default). Nur OVERTIME behält die explizit eingegebenen Stunden
> (im Tagesplan-Modus auch dort das Tagessoll) — das Konto liest sie nicht, es sinkt um das Tagessoll.
> Halbtag (`half_day`): `hours` = 0,5 × Tagessoll.

### 6.1 Eigene Abwesenheitsgründe (`AbsenceReason`, #312) — Calc bleibt eingefroren

Admins können frei benannte Abwesenheitsgründe anlegen (Name, Farbe, `is_active`). Ein
solcher Grund ist **nur ein Label-/Farb-Overlay**: gespeichert wird er über `Absence.reason_id`,
aber **die Berechnung folgt ausschließlich `Absence.type`** — der eingebaute, oben tabellierte
Typ. Beim Anlegen mappt `base_behavior` den Grund fest auf einen dieser Typen
(`BEHAVIOR_TO_ABSENCE_TYPE`, `models/absence.py`; nach dem Anlegen unveränderlich):

| `base_behavior` | mappt auf `AbsenceType` | Bedeutung |
|---|---|---|
| `worked` | `TRAINING` | zählt als gearbeitet |
| `paid_free` | `PAID_LEAVE` | bezahlt frei, kein Urlaubsabzug |
| `overtime_comp` | `OVERTIME` | Überstundenabbau |
| `unpaid_free` | `OTHER` | **unbezahlt** entschuldigt (#376, z. B. „Kind krank") |

**`unpaid_free` (z. B. „Kind krank"):** entschuldigt **unbezahlt** — Soll↓ (wie jedes
`OTHER`), kein Ist, kein Urlaubsverbrauch, saldo-neutral, aber der Lohn wird gekürzt. Im
Calc-Modell ist `unpaid_free` **identisch** zu `paid_free`/`PAID_LEAVE` (beide reduzieren
Soll und lassen Ist/Saldo unberührt) — der einzige Unterschied ist das Reporting-Label
(unbezahlt vs. bezahlt). Es gibt **keinen** Soll- oder Ist-Delta zwischen `PAID_LEAVE` und
einem `unpaid_free`-`OTHER`-Tag.

Für „Kind krank" gilt zusätzlich ein weiches **§45-SGB-V-Limit**: `child_sick_cap()` liefert
den Jahresanspruch in Tagen (`User.child_sick_days_per_year`, sonst Tenant-Setting
`child_sick_days_default`, Default 15); `child_sick_days_used()` zählt **tagebasiert** (wie
§8.2) die Absenzen eines als `tracks_child_sick_limit` markierten Grundes. Wird das
Limit überschritten, erscheint die weiche Warnung `CHILD_SICK_LIMIT` — sie blockiert die
Buchung **nie**.

**DSGVO Art. 9:** Jede Abwesenheit mit `reason_id` wird in den Kollegen-Feeds
(`/absences/calendar`, `/absences/team/upcoming`) für **Nicht-Admins** als `"absent"`
maskiert — ein selbst benannter Grund kann sensibel sein (z. B. „Reha").

---

## 7. Saldo & Überstundenkonto

### 7.1 Monatssaldo

```
Monatssaldo = Monats-Ist − Monats-Soll
```

**Jahresreport „Classic“ (Excel)** stellt denselben Saldo anders dar
(`calculation_service.classic_month_figures`, immer der volle Monat):

```
aktuelle Sollstunden = Sollstunden im Monat − Krank − Urlaub
StundenSaldo         = (erbrachte Stunden + Gutschrift) − aktuelle Sollstunden = Monatssaldo
```

In „Sollstunden im Monat“ sind Sonstiges und bezahlte Freistellung schon abgezogen; im festen
Monats-Soll (§10.5) steht dort das feste Monats-Soll. Die Gutschrift umfasst Fortbildung, im festen
Monats-Soll auch Feiertage und bezahlte Freistellung. Ohne Krankheitsdaten bleibt Krank im Soll und
in der Gutschrift; der Saldo ist gleich. Krank und Urlaub zählen mit dem Soll des Tages, nicht mit den
gebuchten Stunden. Beispiel Dezember 2026, 40 h/Woche, 24.12. halber Tag mit Urlaub, 31.12. Arbeitstag,
Feiertag 25.12.: 172 − 0 − 4 = 168 h. Der Resturlaub in Stunden und die Stundenspalten der ODS-Datei
zeigen dagegen die gebuchten Stunden (8 h).

### 7.2 Kumuliertes Überstundenkonto

`get_overtime_account(db, user, jahr, monat, cutoff_date=None)` summiert die Monatssalden
**kumulativ**:

- **Mit Carryover:** Startwert = `YearCarryover.overtime_hours` des jüngsten Übertrags mit Jahr ≤ Berechnungsjahr,
  Iteration ab Januar **des Jahres dieses Übertrags** bis zum Zielmonat (liegt der jüngste Übertrag
  z. B. für 2025 vor und wird 2027 gerechnet, zählen alle Monate ab Januar 2025) → kein Doppelzählen.
- **Ohne Carryover:** Start am 1. des Monats des ersten Zeiteintrags, Startwert 0. Ohne
  Carryover **und** ohne jeden Zeiteintrag (z. B. nur Abwesenheiten) ist das Konto 0, es gibt
  keinen Verlauf.
- **Nie Stundenzählung** (in keiner Verlaufszeile `track_hours`): Konto und JTD sind 0 — auch ein
  eingetragener Überstunden-Übertrag zählt dann nicht (§12.1).

```
Konto = Startwert + Σ (Monats-Ist − Monats-Soll − ausgezahlte Stunden)   über alle Monate bis (jahr, monat)
```

Ausgezahlte Stunden („Stunden auszahlen“): §7.6.

Der optionale `cutoff_date`-Parameter ist der **Saldo-Stichtag** (§7.4, #313) — Live-Anzeigen
übergeben ihn, damit der laufende Monat nicht mit einem vollen Monats-Soll gegen ein
unvollständiges Ist rechnet. `get_overtime_history_detailed`/`get_overtime_history` liefern
dieselbe Kette **je Monat** (Soll/Ist/Konto in einem Pass) und sind bitgleich zu
`get_monthly_target`/`get_monthly_actual`/`get_overtime_account` bei gleichem Stichtag.

**Wochen** (`get_week_summaries`) nennen das Konto am Sonntag bzw. am Saldo-Stichtag. Reicht die Woche
über den Jahreswechsel und liegt heute noch im alten Jahr, gilt bei Anzeige „bis heute“ der Stand des
**Dezembers**: Ein schon vorhandener Übertrag fürs neue Jahr (früher Abschluss, Resturlaub von Hand)
zählt erst ab dem 1. Januar.

### 7.3 Year-to-Date (JTD)

`get_ytd_summary` summiert Tagessoll und Ist vom **1. Januar** bis **heute** — bzw. bis zum
**Saldo-Stichtag** (§7.4), wenn ein `cutoff_date` übergeben wird (alle Live-Aufrufer tun das)
— und addiert den Carryover des Jahres:

```
JTD-Überstunden = JTD-Ist − JTD-Soll + carryover_hours(Jahr) − ausgezahlte Stunden(Jahr)
```

Der Stichtag wirkt nur im **laufenden** Jahr. Für ein vergangenes **und** ein künftiges Jahr
rechnet `get_ytd_summary` bis zum 31.12. (ein künftiges Jahr enthält damit dessen ganzes Soll).
Liegt der Stichtag am 1. Januar noch im Vorjahr, ist das JTD-Konto der Übertrag des Jahres.

### 7.4 Saldo-Stichtag „bis heute" (#313)

Ohne Stichtag zeigte das laufende Monats-/JTD-Saldo am 1. eines Monats sofort ein volles
Monats-Soll gegen (noch) 0 Ist — ein irreführendes „Monatsanfangs-Minus". `get_soll_cutoff_date`
löst das:

```
get_soll_cutoff_date(db, user) =
    heute,    wenn heute bereits ein AUSGESTEMPELTER TimeEntry existiert
    gestern,  sonst
```

**Live-Anzeigen, die den Stichtag nutzen** (kappen Soll UND die per-Tag-Zählung von Ist
gleichermaßen an diesem Datum):

- MA-Dashboard (`/api/dashboard/*`)
- Admin-Team-Tabelle `GET /admin/reports/monthly` + `GET /admin/reports/weekly` — Umschalter
  `?soll_basis=bis_heute|monatsende` (Default `bis_heute`), UI-Dropdown „Soll: bis heute /
  Monatsende"
- Admin-Benutzerübersicht `GET /admin/users-overview`
- Überstundenkonto + -Verlauf (`get_overtime_account`, `get_overtime_history[_detailed]`) und
  dessen Chart
- Year-to-Date (`get_ytd_summary`)

Vergangene, bereits abgeschlossene Monate liegen komplett **vor** dem Stichtag — ein einziger
Stichtag trimmt daher effektiv nur den **laufenden** Monat; ältere Monate sehen mit oder ohne
Stichtag identisch aus.

> **Bewusste Ausnahme — §16-Rechtsbelege rechnen IMMER den vollen Zeitraum:** Alle
> Datei-Exporte (`export_service`, `ods_export_service`), das Monatsjournal
> (`journal_service`) und der Jahresabschluss/Carryover (`create_year_closing`, §11) rufen
> `get_monthly_target`/`get_monthly_actual`/`get_overtime_account` **ohne** `cutoff_date` —
> diese Dokumente bleiben unverändert nach der vollen Monatslogik, damit ein §16-Beleg nicht
> von einer Live-Anzeige abweicht.

### 7.5 Voraussichtlicher Saldo zum Jahresende (#402)

```
Prognose = Saldo bis heute − future_freizeitausgleich_impact(db, user)
```

`calculation_service.future_freizeitausgleich_impact` summiert das **Tages-Soll aller
bereits gebuchten künftigen `OVERTIME`-Abwesenheiten** ab dem Tag NACH dem Saldo-Stichtag
(§7.4) bis zum 31.12. des laufenden Jahres — genau der Betrag, um den ein Ausgleichstag das
Konto später senkt (bei `OVERTIME` bleibt das Soll stehen, das Ist ist 0 → Konto −=
Tages-Soll). Angezeigt im MA-Dashboard (`dashboard.get_overtime_account`) und im
Admin-Dashboard über den Monats-/Wochenbericht (`reports.get_monthly_report`/
`get_weekly_report`) — **nicht** in der Benutzerübersicht (`admin_users.users_overview`),
die die Projektion nicht führt.

* Bewusst **Soll-basiert** über dieselbe Quelle `_day_soll_contribution` wie
  `get_overtime_account`, **nicht** über das `hours`-Feld — so ist die Projektion im
  Dezember bitgleich zum dann tatsächlich gebuchten Saldo.
* `> cutoff_date` verhindert die Doppelzählung mit dem aktuellen (bis-heute-)Saldo.
* Wochenenden, Feiertage und der freie 24./31.12. (im Fix-Modus) und Tage außerhalb des Beschäftigungsfensters
  zählen nicht; ohne `track_hours` ist die Prognose 0.
* Im **festen Monats-Soll-Modus** (#377 Baustein 2b, §10) zählt statt des abgeleiteten
  Tages-Solls die geplante Tagesarbeitszeit (`_fixed_planned_hours`): dort mindert ein
  `OVERTIME`-Tag das flache Monats-Soll nicht und bringt kein Ist — der Saldo sinkt um die
  geplanten Stunden des Tages.
* **Beide Anzeigeflächen sind je Tenant abschaltbar (#430),** über
  `settings_service.SHOW_YEAR_END_OVERTIME_EMPLOYEE_DASHBOARD` /
  `SHOW_YEAR_END_OVERTIME_ADMIN_DASHBOARD` (beide `get_bool_setting(..., default=True)` —
  Standard also **an**, bisheriges Verhalten). Aus gesetzt liefert
  `dashboard.get_overtime_account` (MA-Eigenansicht) bzw.
  `reports.get_monthly_report`/`get_weekly_report` (Admin-Dashboard, Monats-/Wochenbericht)
  `projected_year_end`/`projected_year_end_overtime = None`, **ohne**
  `future_freizeitausgleich_impact` überhaupt aufzurufen. Der Admin-Gate greift zusätzlich
  nur für den laufenden Monat (`year == heute.year and month == heute.month`) und nur für
  `track_hours=True`-MA; die Spalte „Überstd. Jahresende" im Admin-Dashboard blendet sich
  außerdem komplett aus, sobald für keine/n MA ein Wert zurückkommt. Reine Anzeige-Gates —
  das Überstundenkonto selbst rechnet in beiden Fällen unverändert weiter.

### 7.6 Ausgezahlte Stunden („Stunden auszahlen“)

Die Verwaltung trägt je Person und Monat ein, wie viele Stunden ausgezahlt wurden (Tabelle
`overtime_payouts`, Migration 083, ganze Minuten, Gesamtwert des Monats). Die Auszahlung senkt **nur**
das Überstundenkonto (§7.2) und den Jahressaldo (§7.3). Monats-Ist, Monats-Soll und Monatssaldo
bleiben unverändert, weil die Stunden gearbeitet wurden. Einzige Regel für Auswahl und Umrechnung:
`calculation_service._payouts_by_month` (Aufruf meist über `payout_hours_by_month`).

**Beispiel (Minijob, festes Monats-Soll 40 h):** November-Ist 52:05 h, Monatssaldo +12:05 h. Die
12:05 h werden ausgezahlt → Monatssaldo weiter +12:05 h, Überstundenkonto unverändert gegenüber Oktober.

- **Zeitpunkt:** Die Auszahlung zählt ab dem Monatsende (`booked_on`), im laufenden Monat ab dem
  Vortag der Eingabe. Wochenstände mitten in einem vergangenen Monat bleiben dadurch unverändert.
- **Obergrenze:** das Plus des Monats oder der Kontostand nach dem Monat, je nachdem, was größer ist,
  jeweils ohne die schon eingetragene Auszahlung des Monats. Mehr lehnt PraxisZeit ab (400).
- **Nur** laufender oder vergangener Monat und nur, wenn im Monat Stundenzählung galt.
- **Abgeschlossenes Jahr oder Übertrag von Hand:** Eintragen geht, der Übertrag wird nicht neu
  gerechnet (Hinweis). Das Konto beginnt beim jüngsten Übertrag (§7.2); eine Auszahlung für einen Monat
  davor ändert es erst, wenn der Übertrag erneuert wird.
- **Wochenansichten** nennen die Auszahlung in der Woche, in der das Konto sinkt. In der Woche über
  den Jahreswechsel beginnt das Konto beim Übertrag des neuen Jahres: eine Auszahlung für einen Monat
  davor steht dort nur, wenn der Übertrag höchstens so hoch ist wie der Stand zum 31.12. **nach** der
  Auszahlung. **Beispiel:** Konto 31.12.2026 = 20 h, Übertrag 2027 = 20 h, danach 5 h für Dezember
  ausgezahlt → KW 53: Konto 20 h, keine Auszahlung genannt; nach erneutem Jahresabschluss (Übertrag
  15 h): Konto 15 h, 5 h ausgezahlt.
- **MiLoG (§10):** 50-%-Prüfung und „Monatszeit überschritten“ ziehen die Auszahlung des Monats vom
  Plus ab; im 12-Monats-FIFO ist das Delta `Ist − Soll − ausgezahlt` (aus ungerundeten Monatswerten;
  ein Rest unter einer Minute zählt als ausgeglichen).
- **Grund „Verdienstgrenze überschritten (Minijob)“:** weiche Warnung, sobald ein
  Zwölfmonatszeitraum mehr als zwei solche Monate enthält (§ 8 Abs. 1b SGB IV). Die Verdienstgrenze
  selbst prüft PraxisZeit nicht (keine Lohndaten).

---

## 8. Urlaubskonto

`get_vacation_account(db, user, jahr)` liefert Budget, Verbrauch und Rest — **in Tagen
(maßgeblich)** und in Stunden (informativ).

### 8.1 Budget

```
budget_days  = vacation_days  (anteilig bei Eintritt/Austritt)  + ergänzter Urlaub des Jahres  + carryover_days
budget_hours = budget_days × Tagessoll
```

- **Tagessoll fürs Budget** = Durchschnitt `weekly_hours / work_days_per_week` laut
  Vertrags-Snapshot am Stichtag (`get_schedule_for_date`), nicht der Live-Wert der Benutzerzeile.
- **Anspruch (vacation_days):** wird pro MA konfiguriert. Empfehlung/Standard nach Tagesprinzip:

  ```
  vacation_days = 30 × work_days_per_week / 5      (Vollzeit 5 Tage → 30; 3 Tage → 18; 4 Tage → 24)
  ```

- **Anspruch je Vertragsabschnitt (Migration 075):** `vacation_days` steht in jeder
  Arbeitszeit-Änderung (Vertrags-Snapshot) und gilt ab deren Datum. Wechselt der Anspruch
  im Jahr, rechnet `calculation_service.vacation_entitlement_days` jeden Abschnitt anteilig
  nach Monaten und summiert:

  ```
  Anspruch(Jahr) = Σ Abschnitt  vacation_days × Monatsanteil ÷ 12      (gerundet auf 0,1)
  Beispiel (Kundenfall 2026): 24 × 10/12 + 30 × 2/12 = 20,0 + 5,0 = 25,0 Tage;  2027: 30
  ```

  Monatsanteil eines Abschnitts (`_month_share`) = ganze Kalendermonate + angebrochene Monate
  **taggenau** (Tage im Abschnitt ÷ Tage des Monats), dieselbe Bruchrechnung wie beim
  Ein-/Austritt; beginnt ein Abschnitt am 16.04., zählt der April mit 15/30.

  Bei genau **einem** Abschnitt gilt die bisherige Rechnung: ganzes Jahr = Wert unverändert, Ein-/Austrittsjahr anteilig und auf 0,1 gerundet. Vor der
  ersten Zeile gelten die Werte der ersten Zeile; ohne Zeile die der Benutzerzeile. Der
  einzige Schreibweg ist der Dialog „Arbeitszeit anpassen…“ (Abschnitt „Urlaub und
  Abrechnung“, Feld „Urlaubsanspruch pro Jahr ab diesem Datum“); die Vorschau zeigt
  „Urlaubsanspruch {Jahr}“ vorher → nachher. Sinkt der Anspruch rückwirkend (auch durch
  Löschen oder Zurücksetzen einer früheren Erhöhung), ist das eine Verkürzung und braucht
  einen Grund.

  **Arbeitstage geändert, Anspruch nicht (#629):** Vor Migration 075 (1.22.0) trugen die Zeilen
  keinen eigenen Anspruch; das Update hat in alle Zeilen den damaligen Wert der Person geschrieben.
  Eine frühere Änderung von 4 auf 5 Arbeitstage blieb so bei 24 Tagen, und der Jahresanspruch
  rechnet 24 × 10/12 + 24 × 2/12 = 24,0 statt 25,0 Tage. Die Rechnung selbst ändert nichts
  daran; der Dialog weist an der Zeile darauf hin (`workingHoursTexts.entitlementHint`, Vergleich
  mit der Zeile davor), und „Korrigieren“ setzt den richtigen Wert an derselben Zeile. Falsch ist
  entweder diese Zeile (24 Tage bei 5 Arbeitstagen) oder die davor (30 Tage bei 4 Arbeitstagen, wenn
  der Anspruch schon vor dem Update angepasst war); der Hinweis nennt beide Werte. Jede Zeile trägt
  ihren eigenen Anspruch: Folgt auf die berichtigte Zeile eine weitere mit dem alten Wert, steht der
  Hinweis danach dort.

- **Pro-rata bei Eintritt/Austritt im Jahr** (`first_work_day` / `last_work_day`):

  ```
  budget_days = vacation_days × beschäftigte_Monate / 12
  ```
  Der angebrochene Eintritts-/Austrittsmonat wird taggenau anteilig gerechnet
  (z. B. Eintritt 15.04. → Restmonate = (12−4) + 16/30 = 8,53 → 30 × 8,53/12 ≈ **21,3 Tage**).

- **Ergänzter Urlaub („Urlaub ergänzen“, Migration 081):** zusätzliche Tage, die die Verwaltung für
  GENAU ein Jahr einträgt (`vacation_supplements`). `vacation_entitlement_days` = Vertragsanteil
  (`contract_entitlement_days`, Rechnung oben) + ergänzte Tage — **nicht anteilig gekürzt**, kein
  Übertrag mit Verfallsdatum. Sie wirken überall, wo der Jahresanspruch wirkt (Konto, Budget-Prüfungen,
  Planungskarte, Benutzerübersicht, Berichte, Exporte, Jahresabschluss → nicht genommene Tage gehen
  wie jeder Resturlaub in den Übertrag). Ins Folgejahr wirken sie sonst nicht. Jahre ganz außerhalb des
  Beschäftigungsfensters bleiben 0; abgeschlossene Jahre lassen sich nicht ergänzen (409).

#### 8.1.1 Hinweis „Urlaubsanspruch unter dem gesetzlichen Mindesturlaub“ (R2-D-01)

PraxisZeit **warnt nur** und rechnet den eingetragenen Anspruch unverändert weiter (Entscheidung
2026-12-25). Die eine Regel ist `calculation_service.statutory_vacation_shortfall(db, user, jahr)`
(Prüfwert `statutory_vacation_minimum`); sie fließt in keine Zahl ein.

```
G         = 4 × Arbeitstage je Woche                        (§ 3 BUrlG: 24 Werktage = 4 Wochen)
            Arbeitstage: Tagesplan = Wochentage mit Soll > 0, Wechsel alle N Wochen = Tage mit Soll ÷ N,
            gleichmäßig/ohne Stundenzählung = work_days_per_week, 0 Wochenstunden = 0;
            wechseln sie im Jahr: nach Kalendertagen des Fensters gemittelt
Wartezeit = Eintritt + 6 Monate − 1 Tag (§ 4; ohne Eintrittsdatum erfüllt) — der volle Anspruch entsteht
            erst DANACH: Eintritt 01.07. → Wartezeit endet 31.12. → im Eintrittsjahr kein Vollurlaub
            (BAG 17.11.2015 – 9 AZR 179/15)
Teilurlaub (§ 5 Abs. 1): a) Eintrittsjahr mit Wartezeitende ≥ 31.12.   b) Austritt ≤ Wartezeitende
            c) Austritt nach erfüllter Wartezeit bis einschließlich 30.06.
            → G × volle Monate des Bestehens im Jahr ÷ 12; Bruchteil ≥ 0,5 → aufrunden (§ 5 Abs. 2)
sonst     = G (voller Anspruch, auch bei Ein- und Austritt im selben Jahr; nicht gerundet)
Mindesturlaub = Anzeige auf 0,1 kaufmännisch gerundet (R3-D-01; der gesetzliche Bruchteil wird nicht
            künstlich aufgerundet, § 5 Abs. 2 rundet erst ab 0,5 auf volle Tage)
Hinweis   = wenn  ungerundeter Mindesturlaub − Jahresanspruch (Vertrag + ergänzt, ohne Übertrag) ≥ 0,05;
            eine kleinere Lücke ist reine 0,1-Rundung des Anspruchs (3,3 gegen 3,33)
Vorschlag = angezeigter Mindesturlaub − Jahresanspruch (R4-D-03: dieselben Zahlen wie im Text;
            schließt die Lücke, es bleibt höchstens die Rundung unter 0,05)
```

| Fall (5-Tage-Woche) | Vertrag | PraxisZeit | Gesetz | Hinweis |
|---|---|---|---|---|
| Eintritt 01.02. | 20 | 18,3 | 20 | ja, 1,7 fehlen |
| Eintritt 30.06. | 30 | 15,1 | 20 | ja, 4,9 |
| Eintritt 01.07. | 30 | 15,0 | 10 (6/12) | nein |
| Eintritt 01.09. | 20 | 6,7 | 7 (6,67 aufgerundet) | ja, 0,3 |
| Austritt 30.06. | 20 | 10,0 | 10 (c) | nein |
| Austritt 01.07. | 20 | 10,1 | 20 | ja, 9,9 |
| Austritt 31.08. | 20 | 13,3 | 20 | ja, 6,7 |
| Eintritt 01.03., Austritt 31.07. (vor Wartezeitende) | 20 | 8,3 | 8,3 (5/12 = 8,33) | nein (Rundung) |
| Austritt 28.02. | 20 | 3,3 | 3,3 (2/12 = 3,33) | nein (Rundung) |
| Austritt 28.02. | 19 | 3,2 | 3,3 (2/12 = 3,33) | ja, 0,1 (bis 1.28.2: 0,2) |
| ganzes Jahr | 15 | 15 | 20 | ja, 5 |

- **Wer sieht es:** nur die Verwaltung — Benutzerübersicht (`users-overview` →
  `vacation_minimum_warnings`, Kasten mit Knopf „Urlaub ergänzen“, Kennzeichen „Mindesturlaub“) und als
  Hinweis nach dem Anlegen einer Person, nach dem Ändern von erstem/letztem Arbeitstag, nach dem Speichern
  ergänzten Urlaubs und nach dem Anlegen einer Arbeitszeit-Änderung (nach dem Löschen einer Änderung nur in
  der Benutzerübersicht). Immer das laufende und das nächste Jahr, nie Jahre mit Jahresabschluss
  (`closed_years_in_range`). Mitarbeitende sehen nichts davon.
- **Grenzen:** Zusatzurlaub (Schwerbehinderung § 208 SGB IX, Jugendliche § 19 JArbSchG, Tarifvertrag),
  Urlaub eines früheren Arbeitgebers im selben Jahr (§ 6) und eine Kürzung nach § 17 BEEG kennt die
  Software nicht; ohne Arbeitstag (Elternzeit, 0-Stunden-Vertrag) gibt es keinen Hinweis. Der Hinweis ist
  keine Rechtsberatung.
- **Ergänzter Urlaub** (`vacation_supplements`, „Urlaub ergänzen“): je Person und Jahr ein Gesamtwert in
  Schritten von **0,1 Tagen** (0,1–100; Hundertstel, Werte unter 0,1 und `true` → 422; 0 = entfernen). Er
  steht dauerhaft in der Benutzerverwaltung unter „Vorjahresübernahme“ → Abschnitt „Ergänzter Urlaub“
  (Jahr, Tage, Notiz, zuletzt geändert am/von) und lässt sich dort für offene Jahre ändern (Gesamtwert)
  oder nach Rückfrage entfernen; jede Änderung schreibt eine Protokollzeile. Abgeschlossene Jahre:
  nur Anzeige (409 beim Speichern, dann den Übertrag anpassen). Er steht im eigenen Datenauszug
  (Profil „Meine Daten exportieren“, `/api/me/data-export` → `subject.vacation_supplements`, dazu
  `subject.year_carryovers`; ebenso `/api/auth/me/export` → `urlaub_ergaenzt`/`uebertraege`, eine
  Quelle `lifecycle_service.vacation_supplement_export_rows`/`year_carryover_export_rows`). Mehr oder weniger ergänztes Budget
  teilt bei eingeschaltetem #314-Schalter die Betriebsferien neu auf (§9.4).

### 8.2 Verbrauch (Tagesprinzip)

Nur **VACATION** belastet das Budget (PAID_LEAVE bewusst nicht). Pro Urlaubs-Abwesenheit:

```
nicht an Feiertagen und `free`-Sondertagen (vacation_day_weight(d) = 0, auch nachträglich):
nur Tage mit Tagessoll_DIESES_Tages > 0 (laut Snapshot; ohne Stundenzählung jeder Tag):
used_days  += (0,5 wenn half_day, sonst 1,0) × vacation_day_weight(d)
used_hours += hours                                (nur informativ)

dazu einmal je Jahr: Urlaub vor dem Start von PraxisZeit (§8.2.1)
```

**Nachträglich soll-freier Tag (R1-B2-01).** Die Buchungspfade lassen Feiertage und
`free`-Sondertage aus. Eine Urlaubszeile kann aber später dort liegen: ein eigener Feiertag auf
ein gebuchtes Datum, ein Bundesland-Wechsel, Feiertage eines Jahres, die erst nach der Buchung
angelegt wurden (§11, R1-B1-01), ein 24./31.12., der auf `free` umgestellt wird. Bis hier
zählte sie weiter als ganzer Urlaubstag, der Resturlaub hing von der Reihenfolge ab. Jetzt
zählt jeder Zähler sie mit 0 (§ 3 Abs. 2 BUrlG): `calculation_service.vacation_day_weight(d,
feiertage, cfg)` = 0 an Feiertag und `free`-Tag, sonst `half_special_day_weight(d)` — in
`get_vacation_account` (beide Modi, auch die Stundenfelder), `absence_days`, dem Re-Split
(§9.4), `vacation_day_contribution` und den Vorprüfungen (`vacation_day_cost_by_year`). Die
Zeile selbst bleibt stehen (§16-Beleg, Kalender). Beispiel: Urlaub Mo–Fr 07.–11.06.2027
gebucht, danach eigener Feiertag „Stadtfest“ am Mi 09.06. → 4 statt 5 Urlaubstage.

**Weggefallener Feiertag in einer Abwesenheit (R3-B2-02).** Umgekehrt: Urlaub, Krankheit,
Fortbildung oder eine andere Abwesenheit wurde über einen Feiertag gebucht (der Tag wurde
übersprungen), danach fällt der Feiertag weg (eigener Feiertag gelöscht oder verschoben,
Bundesland-Wechsel). Dann hat der Tag **keine Buchung** und das volle Tagessoll (Saldo
−Tagessoll). PraxisZeit bucht dort **nicht** automatisch nach — ob ein Urlaubstag nachträglich
abgezogen werden darf, ist eine Entscheidung der Praxis (er war so nicht beantragt und kann das
Budget überschreiten). Die drei Feiertagswege nennen stattdessen im Hinweis der Antwort jede
Person mit Datum („Ein weggefallener Feiertag liegt mitten in einer Abwesenheit …“,
`holiday_gap_service.absence_gap_hint`, ohne Art der Abwesenheit). Erkannt wird ein Tag mit
Tagessoll > 0 ohne Abwesenheit und ohne Zeiteintrag, an dessen vorherigem und nächstem Arbeitstag
**der Person** dieselbe Abwesenheitsart liegt — Arbeitstag = Tagessoll > 0 laut Vertrag zum Datum,
kein Feiertag, kein freier Sondertag, im Beschäftigungszeitraum (R4-B2-02: bei Tagesplan, Blöcken
oder Wechsel zählen die freien Werktage nicht als Nachbar; eine Mo/Mi/Fr-Kraft mit Urlaub Mo–Fr
wird beim weggefallenen Mittwoch genannt). Liegt der Tag am Anfang oder Ende der Abwesenheit, gibt
es keinen Hinweis. Betriebsferien bucht PraxisZeit selbst nach (§9.3).

Seit #205 zählt der Verbrauch tagebasiert über das Feld `half_day`, nicht mehr als
`hours ÷ Tagessoll` — eine spätere Änderung des Tagessolls verschiebt ihn nicht. Nur
Alt-Zeilen ohne Halbtags-Information (`half_day IS NULL`) rechnen weiter
`hours ÷ Tagessoll des Tages`.

> Dadurch kostet ein Urlaubstag immer **genau einen Tag seines eigenen Tagessolls** — ein
> 10-h-Montag kostet nicht mehr als ein 4-h-Mittwoch. Beide = 1,0 Urlaubstag.

**Beschäftigungsfenster (#193) — seit 1.18.1 auch auf der Verbrauchsseite.** Urlaubstage vor
`first_work_day` oder nach `last_work_day` zählen **nicht** als Verbrauch. Zuvor kürzte die
Funktion nur das Budget anteilig, zählte aber jede gebuchte Urlaubszeile mit. Erreichbar im
Regelbetrieb, weil das Setzen eines Austrittsdatums bestehende Abwesenheiten nicht aufräumt:
im März Urlaub für Juli genehmigt, im Mai Kündigung zum 30.06. → Budget korrekt auf 15 Tage
gekürzt, die fünf Juli-Tage aber weiter als verbraucht gezählt (Resturlaub 10 statt 15). Der
Resturlaub ist die Grundlage der Urlaubsabgeltung (**§ 7 Abs. 4 BUrlG**, also Geld) und geht
über den Jahresabschluss in den Übertrag. Ein Monat, für den kein Soll mehr entsteht, kann
keinen Urlaub verbrauchen. Dasselbe Fenster gilt für jede Tageszählung (`absence_days`), auch für
Krank, Fortbildung, Überstundenausgleich, Sonstiges und bezahlte Freistellung.

**Halbtags-Sondertag (24./31.12. als `half_day`, #394):** Fällt ein Urlaubstag auf einen
solchen Tag, kostet er nur **0,5** statt 1,0 Urlaubstag — die tagesbasierte Zählung wendet
dafür den Faktor aus `calculation_service.half_special_day_weight(d, special_cfg)` an
(**0,5 für `half_day` und für `max_hours`/verkürzte Tage**, §12.2). Das
ist **die eine** Quelle für diesen Faktor, geteilt von `get_vacation_account`, `absence_days`
(§12.2), der Betriebsferien-Buchung und dem #314-Re-Split (§9.4) sowie allen
Urlaubsbudget-Pre-Checks — so kann die Halbtags-Regel nie zwischen den Buchungspfaden
divergieren.

**Zusätzlich:** Ein Sondertag (24./31.12.), der als `free` **und** `counts_as_vacation`
konfiguriert ist, verbraucht ebenfalls **1 Urlaubstag** je MA (sofern im Beschäftigungsfenster
und mit Tagessoll laut Snapshot) — er ist als kompletter freier Tag konfiguriert,
nicht als Halbtag, und kostet daher den vollen Tag. Eine dort (vor der Umstellung) gebuchte
Urlaubszeile zählt selbst 0, der Tag kostet so genau einmal (seit R1-B2-01; vorher zählte die
Zeile und kostete ein halber Urlaubstag an diesem Tag 0,5). In den Stundenfeldern zählt ein solcher
Tag mit seinem Tagessoll laut Snapshot (`used_hours += Tagessoll`); ohne Stundenzählung nur 1 Tag,
ohne Stunden; ein Tag ohne Soll kostet nichts.

**Tag ohne Soll (z. B. Elternzeit mit 0 Wochenstunden):** Mit Stundenzählung zählen Urlaubszeilen
und `free`+`counts_as_vacation`-Sondertage nur an Tagen, an denen der **zum Datum aufgelöste**
Vertrags-Snapshot ein Tagessoll > 0 hat — auch wenn die Person heute auf 0 Stunden steht. Die
reine Tageszählung (§12.1) gilt allein bei `track_hours = false`
(`calculation_service.counts_vacation_by_day_only`, eine Regel für `get_vacation_account`,
`absence_days` und den Änderungsantrag). Bis Gesamtreview 1.20 (B11) entschied das **heutige**
Tagessoll: wer heute auf 0 h stand, dem zählte jede Urlaubszeile als ganzer Tag.
Die Stundenfelder des Kontos (Budget/genommen/Rest in Stunden, u. a. in den Datei-Exporten)
rechnen mit dem Tagessoll des Vertrags im **berechneten Jahr** (Wochenstunden ÷ Arbeitstage am
Stichtag: heute im laufenden Jahr, 31.12. eines vergangenen, 01.01. eines künftigen Jahres,
jeweils ins Beschäftigungsfenster geklemmt). Ist dieses Tagessoll 0, bleiben sie bei 0: Tage
lassen sich dann nicht in Stunden umrechnen, ein Rest von „−8,00 h“ neben offenen Tagen wäre ein
Widerspruch im Beleg. Das Konto eines Vorjahres zeigt so nach einem Wechsel in die Elternzeit
weiter die Stunden des damaligen Vertrags.

#### 8.2.1 Urlaub vor dem Start (`taken_before_days`, #627, Migration 084)

Wer PraxisZeit unter dem Jahr einführt (oder eine Person nachträglich anlegt), hat den bis dahin
genommenen Urlaub nicht als Buchung im Kalender. Ohne Angabe wäre der Resturlaub zu hoch. Die Verwaltung
trägt deshalb je Person und Jahr **eine Zahl** nach (`vacation_supplements.taken_before_days`,
0–100 Tage in Schritten von 0,1).

```
booked_days  = Verbrauch nach §8.2 (Buchungen in PraxisZeit, freie Sondertage mit Urlaubsabzug)
used_days    = booked_days + taken_before_days
used_hours   = Stunden der Buchungen + taken_before_days × Tagessoll     (Tagessoll wie beim Budget, §8.1)
```

- Es ist **Verbrauch, keine Kürzung des Anspruchs**: `entitlement_days`, `budget_days` und der Hinweis zum
  gesetzlichen Mindesturlaub (§8.1.1) bleiben gleich. Beispiel: Anspruch 30, vor dem Start 12,5 Tage
  genommen, danach 5 Tage gebucht → genommen 17,5, Rest **12,5**.
- Die Tage zählen, als lägen sie **ganz am Jahresanfang**: Sie verbrauchen zuerst den Übertrag des Vorjahres
  und gehen bei #314 (§9.4) vor allen Schließtagen vom Budget ab.
- Drei Zustände: *leer* = nicht geprüft, *0* = geprüft, nichts genommen, *> 0* = Tage vor dem Start.
- Es entsteht **kein Tag im Kalender**: keine Gutschrift, kein Soll/Ist, kein Eintrag im Journal. Spalten und
  Listen, die gebuchte Abwesenheitstage zeigen (Jahresübersicht, Blatt „Abwesenheiten“), rechnen mit
  `booked_days`; das Urlaubskonto rechnet mit `used_days` und nennt den Anteil „davon vor dem Start“.
- Jahre ganz außerhalb der Beschäftigung: 0. In abgeschlossenen Jahren ändert die Angabe den
  festgeschriebenen Übertrag erst, wenn der Jahresabschluss erneut ausgeführt wird; die App sagt das.

**Wer danach gefragt wird** (`calculation_service.vacation_start_gap`): Personen mit Urlaubsanspruch im
Jahr, aktiv oder in dem Jahr ausgeschieden, für die **alles** gilt:

1. in PraxisZeit mehr als 31 Tage nach dem 01.01. bzw. nach dem ersten Arbeitstag angelegt,
2. kein Übertrag **für** das Jahr aus einem Jahresabschluss und keiner von Hand mit Urlaubstagen (ein
   Übertrag von Hand mit 0 Tagen ist meist nur der Anfangsstand der Überstunden und keine Antwort),
3. keine Angabe gespeichert (auch 0 ist eine Angabe),
4. kein Urlaub und kein Schließtag an einem Tag vor dem Anlegen gebucht.

Solange die Angabe fehlt, gilt das Jahr als nicht vollständig erfasst: Es zählt kein vorläufiger Rest ins
Folgejahr (§8.4), die Vorjahresübernahme schlägt keinen Resturlaub vor, und der Jahresabschluss weist
darauf hin, führt sich aber aus.

**Vergangene Jahre und Jahresabschluss** (`vacation_start_open_user_ids`, eine Zahl für Hinweis, Liste und
Abschluss): Gefragt wird nur, solange der Rest noch auf den Übertrag wirkt. Nicht mehr gefragt wird, wer im
Folgejahr nicht beschäftigt ist, wer dort einen von Hand eingetragenen Übertrag hat und wer erst nach dem
Jahr angelegt wurde (außer ein Jahresabschluss hat ihm einen Rest übertragen).

### 8.3 Rest

```
remaining_days  = budget_days  − used_days      (maßgeblich, Tagesprinzip)
remaining_hours = budget_hours − used_hours     (informativ)
```

### 8.4 Budget-Check beim Antrag

Beim Anlegen eines Urlaubs/Antrags wird **tagebasiert** geprüft:

```
benötigte_Tage = Σ über buchbare Arbeitstage d von
                   [ (0,5 wenn Halbtag-Antrag, sonst 1,0) × half_special_day_weight(d) ]
```
„Buchbare Arbeitstage" = Werktage im Zeitraum ohne gesetzliche Feiertage und ohne als `free`
konfigurierte Sondertage (24./31.12., AC-11), an denen die Person laut dem **zum Datum
aufgelösten** Vertrags-Snapshot (#431) ein Tagessoll > 0 hat. Wochenenden, Feiertage, `free`-
Sondertage und Null-Soll-Tage zählen nicht — auch nicht ein Zeitraum, in dem die Wochenstunden
auf 0 gesetzt sind (z. B. Elternzeit). Ausnahme: ohne Stundenzählung (`track_hours=False`,
#191) zählt jeder dieser Werktage. Ein 3-Tage-Teilzeit-MA mit Tagesplan
oder Blöcken, der „eine ganze Woche" Urlaub nimmt, verbraucht so nur **3** Urlaubstage (im
Bestandsmodus „Gleichmäßig" dagegen 5, TZ-B in §14). Der Faktor
`half_special_day_weight(d)` ist **derselbe zentrale Helper** wie in §8.2/§12.2: ein Antragstag,
der auf einen als „Halbtag" konfigurierten 24./31.12. fällt, trägt nur **0,5** statt 1,0 zum
Bedarf bei (Vollzeit-Woche mit 24.12.-Halbtag → `1,0 + 1,0 + 0,5 = 2,5`).

Geprüft wird an allen fünf Buchungspfaden: Direktbuchung (`absences.create_absence`), Antrag
anlegen und bearbeiten (`vacation_requests` ×2), Antrags-Genehmigung
(`admin_vacations.review_vacation_request`) und Änderungsantrag (`admin_change_requests`). Die
drei Antragspfade (Anlegen, Bearbeiten, Genehmigen) teilen sich dafür die Helper
`request_workday_candidates` (Kandidaten-Tage — genau die Tage, die die Genehmigung danach
bucht) und `vacation_day_cost_by_year` (Kosten je Kalenderjahr, #496); die Direktbuchung
rechnet mit demselben `vacation_day_cost_by_year`. Ob ein Tag zählt, entscheidet dort
`is_vacation_billable_day` — Tagessoll > 0 in **beiden** Modi, also auch nicht in einem
Zeitraum mit 0 Wochenstunden. Der Änderungsantrag legt immer genau **eine** Zeile an (auch am
Wochenende oder an einem Tag ohne Soll) und verlangt deshalb genau, was das Urlaubskonto für
diese Zeile zählt (`vacation_day_contribution`, derselbe Helfer im Anlege- und im
Änderungszweig). Dieser Check ist **hart** (400 bei Überziehung) — anders als die
Betriebsferien-Buchung (§9.5), die bewusst nicht cappt. Ist `closure_overtime_after_vacation`
(§9.4) an, zählen die Schließtage, die der Re-Split in Überstundenausgleich verschieben kann,
nicht gegen den Privaturlaub (`private_vacation_available_days`, R1-B2-E1), solange nichts für das
Folgejahr verplant ist (s. u.). Verglichen wird je Kalenderjahr und
nur dort, wo die Buchung tatsächlich Urlaubstage kostet (`vacation_budget_shortfall`, gemeinsam
für Direktbuchung und die drei Antragspfade): ein Jahr mit Resturlaub im Minus (etwa nach
Betriebsferien über das Budget hinaus) sperrt keine Buchung, die dort nichts verbraucht — z. B.
Urlaub über den Jahreswechsel, dessen Dezember-Tage in einen Zeitraum mit 0 Wochenstunden
fallen.

**Grenze und Urlaub über den Jahreswechsel (#627, `calculation_service.vacation_limits`).** Verglichen wird mit

```
Grenze(Y) = remaining_days(Y)
          + umwandelbare Schließtage(Y)        (nur #314, §9.4; 0, wenn für Y+1 schon etwas verplant ist)
          + vorläufiger Übertrag(Y)
          − für Y+1 verplante Tage

vorläufiger Übertrag(Y)  = remaining_days(Y−1), auch negativ
für Y+1 verplante Tage   = min(Privaturlaub(Y+1), used_days(Y+1) − entitlement_days(Y+1) − umwandelbare
                           Schließtage(Y+1)), mindestens 0
```

- Der vorläufige Übertrag ist dieselbe Zahl, die der Jahresabschluss danach festschreibt. Er gilt, solange
  Y−1 nicht abgeschlossen ist und die Person keinen Übertrag für Y hat, nur bei Beschäftigung in beiden
  Jahren und nur, wenn für Y−1 keine Angabe zum Urlaub vor dem Start fehlt (§8.2.1). Aus einem Jahr, nach
  dessen Ende die Person erst angelegt wurde (mehr als 31 Tage nach Jahresbeginn bzw. Eintritt), kommt
  nichts, auch nicht mit der Angabe 0.
- Er zählt im laufenden und im nächsten Jahr. Im gerade beendeten Jahr bleibt er wie am 31.12., damit der
  Jahreswechsel allein keine Grenze und keine Aufteilung (§9.4) ändert.
- Ist remaining_days(Y−1) nur deshalb negativ, weil Y−1 selbst Tage aus dem offenen Y−2 nutzt, wird das
  ausgeglichen. Ein ungenutzter Rest aus Y−2 zählt in Y nicht.
- Für Y+1 verplante Tage lassen sich in Y nicht noch einmal verplanen, vor wie nach dem Jahresabschluss.
  Hat Y+1 selbst schon Tage an Y+2 abgegeben, zählen sie dort wie Verbrauch (umwandelbare Schließtage(Y+1)
  dann nicht). Umwandelbare Schließtage zählen in Y dann nicht, weil die Aufteilung jeden freien Tag
  zuerst den Schließtagen gibt.
- Tage, die derselbe Antrag im Nachbarjahr kostet oder frei macht, sind eingerechnet. Jedes Jahr wird für
  sich geprüft; reicht eines nicht, wird der ganze Antrag abgelehnt, und die Meldung nennt Jahr, verfügbare
  und benötigte Tage und die Daten.

Beispiel: Rest 2026 = 3, Anspruch 2027 = 30. Grenzen 3 und 33. Nach zwei Tagen im Dezember und einem Tag
im Januar: 1 und 30. Nach weiteren 30 Tagen im Februar und März: 0 und 0, vor wie nach dem Jahresabschluss.

Bewusst nicht verhindert: Betriebsferien im Dezember dürfen einen Rest verbrauchen, der schon für Januar
verplant ist (§9.5). Das Folgejahr zeigt dann ein Minus.

Welche Tage Direktbuchung und Antrags-Genehmigung tatsächlich buchen, legt
`absence_booking_dates` **vor dem ersten Schreibschritt** fest — für jeden Typ dieselbe Regel:
Tagessoll > 0 laut Snapshot, ohne Stundenzählung jeder Kandidaten-Tag, Überstundenausgleich im
gleichmäßigen Modus ebenfalls jeder Kandidaten-Tag (er bucht die beantragten Stunden). Nur an
diesen Tagen werden Zeiteinträge ersetzt, gibt „Krank während Urlaub" den Urlaub zurück und rechnet
die F1-Klemmung (TZ-E, „Misch-Tage"); ein Tag ohne Tagessoll bleibt unberührt. Vor Version 1.20.0
löschten beide Pfade die Zeiteinträge **aller** Kandidaten-Tage und übersprangen die Tage ohne
Tagessoll erst danach — eine am freien Wochentag gestempelte Vertretung verschwand mit einer
Urlaubswoche ersatzlos (die Betriebsferien prüfen dieselbe Bedingung vor dem Löschen, §9.1). Bleibt
kein Tag übrig, antworten **beide** Pfade mit 400 („Für ‹Tage› sind 0 Stunden geplant — …"), bevor
etwas geschrieben wird; die Antrags-Genehmigung genehmigte einen solchen Antrag vorher, ohne einen
Tag zu buchen.

Die Anzeige „Arbeitstage" am Antrag (Admin-Liste „Abwesenheitsanträge" und „Meine Anträge")
nutzt dieselbe Regel (`request_day_count`) und blendet zusätzlich Tage außerhalb des
Beschäftigungsfensters aus (#496) — ein offener Antrag kann älter sein als ein später gesetzter
Austritt. Genehmigen lässt sich ein solcher Antrag erst, wenn er auf den Beschäftigungszeitraum
gekürzt ist (die Genehmigung lehnt einen Zeitraum vor `first_work_day` oder über
`last_work_day` hinaus mit 400 ab).

### 8.5 Planungszahlen (Karte „Urlaub“, #585)

Die Karte „Urlaub“ auf der Seite „Abwesenheiten“ zeigt das Konto des angezeigten Jahres
(`GET /api/dashboard/vacation?year=`). Es gibt keine zweite Kontorechnung:
`vacation_planning_figures` nimmt das Ergebnis von `get_vacation_account` für dasselbe Jahr.

```
carryover_days = budget_days − entitlement_days        (Übertrag, kann negativ sein)
closure_days   = Verbrauch der VACATION-Zeilen mit closure_id im Jahr (Regel von used_days)
pending_days   = offene Urlaubsanträge (nur der Anteil im Jahr)
               + offene Änderungsanträge auf Abwesenheiten
provisional_carryover_days  = vorläufiger Übertrag (§8.4), um offene Anträge aus dem Vorjahr gemindert
reserved_for_next_year_days = für das Folgejahr verplante Tage (§8.4), offene Anträge eingerechnet
plannable_days = Grenze (§8.4) − pending_days          (rot, wenn < 0)
```

`carryover_pending` sagt, dass das Vorjahr offen ist, sein Rest aber nicht angerechnet wird, weil die Angabe
zum Urlaub vor dem Start fehlt.

**Frist für Urlaub aus dem Vorjahr (#627).** Es gilt das Datum der Person, wenn es nach dem 31.12. des
betrachteten Jahres liegt, sonst die Frist der Praxis (`vacation_carryover_deadline_default`, frühestens
31.03. des Folgejahres), sonst keine. PraxisZeit streicht nichts, die Frist steuert nur Hinweise:

```
previous_year_open_days = max(0, Übertrag bzw. vorläufiger Übertrag − Verbrauch im Jahr bis zur Frist)
```

Ohne Frist zählt das ganze Jahr. Alter Urlaub wird zuerst verbraucht; Betriebsferien und Urlaub vor dem
Start zählen mit. Nach der Frist ist der Wert 0, das Urlaubskonto bleibt gleich. Beispiel: Übertrag 3 Tage,
Frist 31.03.2027, Urlaub am 31.03. und 01.04.2027 → noch offen 2 Tage.

Offene Urlaubsanträge kosten, was die Antrags-Vorprüfung verlangt (`request_workday_candidates`,
Beschäftigungsfenster, `vacation_day_cost_by_year`, §8.4). Offene Änderungsanträge rechnen wie die
Budget-Prüfung ihrer Genehmigung: ein CREATE mit Typ Urlaub kostet den Tag
(`vacation_day_contribution`). Er kostet nichts an einem Feiertag, einem `free`-Sondertag,
außerhalb des Beschäftigungsfensters oder an einem Tag, an dem schon eine Abwesenheit steht. Bei
gleichem Typ verknüpft die Genehmigung dann nur, bei anderem Typ lehnt sie mit 409 ab. Ein UPDATE
kostet den Netto-Neuverbrauch (nach der Änderung − was die bestehende Zeile im Jahr schon zählt;
eine Zeile außerhalb des Beschäftigungsfensters zählt dabei 0, wie in `get_vacation_account`).
Ein DELETE kostet 0, denn ein Antrag gibt erst mit der Genehmigung Tage frei.

**Vorschau vor dem Absenden (#628).** „Prüfen und absenden“ rechnet mit denselben Funktionen und demselben
Stand wie die Karte: `Verfügbar − andere offene Anträge − dieser Antrag = Danach verplanbar`. `Verfügbar` ist
die Grenze aus §8.4: Urlaubskonto + voraussichtlicher Rest aus dem Vorjahr − fürs Folgejahr verplante Tage
+ „aus Betriebsferien frei“ (Schließtage, die nach §9.4 Überstundenausgleich werden können). Beispiel: Konto
0 Tage, 3 solche Schließtage → verfügbar 3 Tage. Tage aus dem
Vorjahr gehen zuerst weg, solange sie bis zur Frist genommen werden. Für das Überstundenkonto gilt
`Konto jetzt − schon geplanter Ausgleich − andere offene Anträge auf Ausgleich ± dieser Antrag = Danach`,
ohne Ende am 31.12. (anders als die Projektion zum Jahresende). Ein künftiger Ausgleichstag senkt das Konto um
sein Tagessoll. An einem Tag, der schon im Konto steht, ist es die Ist-Zeit, die die Genehmigung löscht
(4 h gearbeitet → −4:00 h). Ein Minus ist nur ein Hinweis.

---

## 9. Betriebsferien (Company Closures)

Ein Admin legt eine Betriebsferien-Periode (Von–Bis + Name + Verrechnung,
`POST /api/company-closures`) an. PraxisZeit bucht daraufhin **automatisch** für jeden
teilnehmenden MA eine Abwesenheit an jedem seiner Arbeitstage im Zeitraum. Teilnahme steuert
`User.receives_company_closures` (Bool, Default `true`, **unabhängig von der Rolle**, §2 —
ein Admin, der zugleich Stunden trackt, nimmt so teil; reine Verwaltungs-Accounts lassen sich
per Flag abwählen).

### 9.1 Wer/was wird gebucht

**Nicht** gebucht wird an:

- Wochenenden
- gesetzlichen Feiertagen
- Tagen ohne Tagessoll: individuell freien Wochentagen (Teilzeit-Tagesplan, Tagessoll an
  diesem Wochentag = 0) und Zeiträumen mit 0 Wochenstunden im gleichmäßigen Modus (z. B.
  Elternzeit) — beides zum Datum der Schließung historisch aufgelöst (#431). Ohne
  Stundenzählung (`track_hours=false`, #191) ist das Tagessoll immer 0; dort wird trotzdem
  jeder Tag gebucht. Bis 1.20.0 entstand im gleichmäßigen Modus an solchen Tagen eine
  0-h-Urlaubszeile; ein erneutes Speichern der Schließung (`PUT /api/company-closures/{id}`)
  entfernt diesen Bestand der Teilnehmenden in beiden Schalterstellungen von §9.4 (Summenzeile
  im Änderungsprotokoll „Tag ohne Tagessoll"; in einem abgeschlossenen Jahr mit der Warnung aus
  §11). Zeilen nicht (mehr) teilnehmender MA bleiben unverändert
- als `free` konfigurierten Sondertagen (24./31.12. — ein soll-freier Tag darf keinen
  Urlaubstag kosten)
- Tagen außerhalb `[first_work_day, last_work_day]` (#298 — künftige oder bereits
  ausgetretene MA werden übersprungen, kein „genommener Urlaub" vor dem Eintritt). Wird das
  Fenster später verschoben (`PUT /api/admin/users/{id}`, R4-B2-01), folgen die Betriebsferien
  in derselben Transaktion (`closure_split_service.rebook_closures_for_window_change`): neu
  abgedeckte Schließtage werden über `rebook_freed_closure_days` nachgebucht (gleiche Regeln
  wie hier, ein Zeiteintrag gewinnt), auch die vergangener Schließungen offener Jahre;
  Schließtag-Zeilen außerhalb des verkürzten Fensters entfallen. Beides steht als Summenzeile je
  Schließung im Änderungsprotokoll der Person, die Antwort nennt die Zahl („… nachgebucht: n
  Schließtage“ bzw. „… entfernt: n Schließtage“). Abgeschlossene Jahre bleiben unverändert, nur
  Warnung (§11). Danach die #314-Neuaufteilung (§9.4). So hängt das Ergebnis nicht von der
  Reihenfolge ab, in der Schließung und Fenster eingetragen wurden. Dasselbe gilt beim
  **Anlegen** einer Person mit erstem Arbeitstag in der Vergangenheit (`POST /api/admin/users`,
  R5-B2-02): gleicher Helfer mit leerem altem Fenster, gleicher Hinweis. Ohne ersten Arbeitstag
  bucht das Anlegen nur laufende und künftige Schließungen (#290)
- Tagen von Personen, die nicht (mehr) teilnehmen. Wird die **Teilnahme nachträglich
  umgeschaltet** (`PUT /api/admin/users/{id}` mit `receives_company_closures`, R-RF-02, seit
  1.29.0), folgen die Betriebsferien in derselben Transaktion
  (`closure_split_service.rebook_closures_for_participation_change`): **aus** entfernt die
  gebuchten Schließtage mit Datum **nach** heute (heutige und vergangene bleiben, Privaturlaub
  nie); **an** bucht alle Schließtage offener Jahre im Beschäftigungsfenster, auch vergangene,
  mit den Regeln dieses Abschnitts (ein Zeiteintrag gewinnt, eine vorhandene Abwesenheit wird
  nie überschrieben) — wie beim Anlegen einer Person mit vergangenem Eintritt; ohne ersten
  Arbeitstag wie beim Anlegen nur laufende und künftige Schließungen. Ein von der Verwaltung
  gelöschter Schließtag kommt dabei zurück, wenn die Teilnahme aus- und wieder eingeschaltet
  wird; bei einer inaktiven Person bucht das Einschalten nichts. Abgeschlossene
  Jahre bleiben unverändert (Hinweis „Betriebsferien in abgeschlossenen Jahren (…) nicht
  gebucht“). Summenzeile je Schließung im Änderungsprotokoll der Person, Hinweis in der Antwort
  („Künftige Betriebsferien entfernt (Teilnahme beendet): n Schließtage“ bzw. „Betriebsferien
  nachgebucht (Teilnahme eingeschaltet): n Schließtage“), danach die #314-Neuaufteilung (§9.4).
  Bis 1.28 blieben beim Ausschalten künftige Schließtage stehen, und das Einschalten buchte nur
  laufende und künftige Schließungen (#290) — das Ergebnis hing von der Reihenfolge ab
- Tagen, an denen der MA bereits **irgendeine** Abwesenheit hat (eine Fremd-Absence wird
  nie überschrieben). Fällt diese Abwesenheit später weg (Antrag zurückgezogen/storniert,
  Abwesenheit gelöscht, Änderungsantrag löscht oder verschiebt sie), bucht
  `closure_split_service.rebook_freed_closure_days` den Schließtag nach — mit denselben
  Regeln wie die Schließung selbst, ein Zeiteintrag am Tag gewinnt (#511). Ein gelöschter
  Schließtag wird nicht nachgebucht, ebenso nicht beim Ersetzen im Monatsjournal
  (`DELETE /absences/{id}?rebook_closure=false`, nur Admin).

Jede generierte Abwesenheit ist ein **Einzeltag** (`end_date = None`, #394) mit
`note = "Betriebsferien: <Name>"` und einer `closure_id`-Verknüpfung (nicht die ganze
Closure-Spanne — sonst würde die Abwesenheitsliste je Zeile „24.12–31.12." zeigen).

### 9.2 Verrechnung je Schließung (`counts_as_vacation`)

| Option | `Absence.type` | Urlaubsabzug? | Saldo-Effekt |
|---|:---:|:---:|---|
| **Als Urlaub werten** (Standard) | `VACATION` | ✅ 1 Urlaubstag je Arbeitstag | saldo-neutral (Soll↓, Urlaubskonto↓) |
| **Bezahlte Freistellung** | `PAID_LEAVE` | ❌ kein Abzug | saldo-neutral (wie ein Feiertag) |

### 9.3 Halbtags-Sondertag in Betriebsferien (#394)

Fällt ein Closure-Arbeitstag auf einen als `half_day` konfigurierten Sondertag (24./31.12.,
„halber Feiertag"), kostet er nur **0,5 Urlaubstage** statt 1:

```
gebuchte hours          = 0,5 × Tagessoll des Tages
half_day (Feld)          = False    (die generierte Absence selbst ist KEIN Halbtag)
Urlaubs-/Konto-Kosten     = 0,5 × Tagessoll  über half_special_day_weight(), NICHT über half_day
```

> ⚠️ Der naheliegende Weg (`half_day=True` an der generierten Absence setzen) wäre ein
> **Doppel-Halbieren** (Sondertag-Faktor 0,5 × Halbtags-Faktor 0,5 = 0,25) und würde ein
> Phantom-Defizit erzeugen. Richtig: `half_day=False` (das Tagessoll ist durch den
> Sondertag-Faktor bereits auf die Hälfte reduziert — kein Rest-Defizit), die 0,5-Kosten für
> die Urlaubs-/Konto-Zählung kommen zentral über den einen Helper
> `calculation_service.half_special_day_weight(d, cfg)` (§8.2).

**Verkürzter Tag in Betriebsferien (Teil B):** Auf einem verkürzten Tag (24./31.12. im Modus
„Verkürzt auf X Stunden" oder freier verkürzter Tag) bucht die Schließung dasselbe Muster:

```
gebuchte hours          = special_day_target = min(Tagessoll, X)
half_day (Feld)          = False
Urlaubs-/Konto-Kosten     = 0,5   über half_special_day_weight()
```

Ändert sich ein verkürzter Tag oder die 24./31.12.-Einstellung, **bucht PraxisZeit die
betroffenen Betriebsferien automatisch neu** (`company_closures.resave_closures_for_dates`,
Grund im Änderungsprotokoll: „Sondertag oder verkürzter Tag geändert, wird neu gebucht").
Dasselbe gilt seit R2-B2-01/-02 für **Feiertage**: einen eigenen Feiertag anlegen, verschieben
oder löschen und der Bundesland-Wechsel buchen die Schließtage an den betroffenen Daten neu
(Grund „Feiertag geändert, wird neu gebucht"). Protokolliert werden dabei nur die gelöschten
Schließtag-Zeilen, als Sammelzeile bei der handelnden Verwaltung (`_audit_closure_absence_deletion`,
nichts bei 0); neu angelegte Schließtage erzeugen keine Protokollzeile. Fällt ein Feiertag in Betriebsferien weg, wird
der Tag als Schließtag gebucht; auf einem neuen Feiertag entfällt die Buchung. Danach läuft der
#314-Re-Split (§9.4) für jedes betroffene offene Jahr — auch wenn keine Schließung das Datum
überdeckt (ein Privaturlaubstag auf einem neuen Feiertag, freien 24./31.12. oder verkürzten
Tag gibt Budget für eine Schließung an anderer Stelle des Jahres frei). Der Nachtrag fehlender
Feiertage beim Start und nachts (§11) bucht keine Schließtage neu (Zeilen auf einem neuen
Feiertag kosten weder Soll noch Urlaub), stößt aber den Re-Split der nachgetragenen offenen
Jahre an und vermerkt ihn im Serverprotokoll. Betroffene Tage in **abgeschlossenen Jahren**
werden nicht neu gebucht — dort erscheint nur der Hinweis auf den veralteten Übertrag (Fix #5,
nie automatisch neu berechnen).

### 9.4 Betriebsferien über Jahresurlaub hinaus → Überstundenausgleich (#314)

Ohne Einstellung bucht eine Betriebsferien-Schließung **immer** `VACATION` — reicht das
Jahresbudget nicht, entsteht **Minus-Urlaub** (bewusst zulässig, §9.5).

Globales Tenant-Setting **`closure_overtime_after_vacation`** (Bool, Default **aus**,
Admin-Einstellungen) ändert dieses Verhalten für Schließungen mit `counts_as_vacation = true`:

```
Closure-Arbeitstage CHRONOLOGISCH (nach Datum) sortiert, pro MA:
für jeden Tag:
    Tageskosten = 1,0  (oder 0,5 bei Halbtags-Sondertag, §9.3)
    wenn verbleibendes Jahres-Urlaubsbudget ≥ Tageskosten:
        type = VACATION;  Budget -= Tageskosten
    sonst:
        type = OVERTIME   (Überstundenausgleich: Soll bleibt, Ist = 0 → Konto sinkt, darf ins Minus)
```

Nur für **Stunden-getrackte** MA (`track_hours = True`) — untracked MA (kein
Überstundenkonto) bleiben immer `VACATION`. Das gilt auch beim Neu-Aufteilen (Re-Save):
Hat eine Person an keinem Schließtag Stundenzählung, werden ihre Zeilen auf `VACATION`
gesetzt (bereits `VACATION`-Zeilen bleiben); beim Neu-Buchen verbraucht ein solcher Tag
weiter Budget.

**Re-Save wirkt rückwirkend & idempotent:** Ein **nachträglich** aktivierter Schalter bucht
bereits gespeicherte Betriebsferien nicht automatisch um — dafür muss die Schließung erneut
gespeichert werden (`PUT /api/company-closures/{id}`, auch ein reines Umbenennen genügt).
Das löst `resplit_year_closures()` (`services/closure_split_service.py`) aus: **alle**
Closure-Tage des betroffenen Jahres werden **kalenderchronologisch über alle Schließungen
dieses Jahres hinweg** neu klassifiziert (nicht nur die gerade gespeicherte einzelne
Schließung) — der Budget-Snapshot zieht zuerst den Urlaub vor dem Start (§8.2.1), den privaten Urlaubsverbrauch + freie
Sondertage des Jahres vom Jahresbudget ab, danach werden die Closure-Tage der Reihe nach
verbraucht; der Überschuss landet auf der **letzten** Schließung des Jahres. Derselbe
Re-Split läuft außerdem bei jedem Anlegen/Ändern/Stornieren von Privaturlaub, beim
Löschen einer Schließung (das Budget wird dadurch wieder frei) und bei jeder Änderung, die einen
Tag nachträglich soll-frei macht oder wieder Soll gibt (Feiertag, 24./31.12.-Modus, verkürzter
Tag; §9.3).

**Budget-Änderungen (R3-B2-01).** Ebenso nach jeder Änderung des Urlaubs**budgets**, weil der
Re-Split das Jahresbudget liest: „Urlaub ergänzen“ und Entfernen (das Jahr), Urlaub vor dem Start
(§8.2.1, das Jahr), manueller Übertrag
(das Jahr), Jahresabschluss anlegen (das **Folgejahr**, z. B. Betriebsferien des Folgejahres sind
schon eingetragen; beim **erneuten** Abschluss vorher auch das Jahr selbst, damit dieselben Zahlen
entstehen wie bei „löschen und neu abschließen“) und löschen (das Folgejahr und das wieder offene
Jahr), Arbeitszeit-Änderung anlegen und löschen (`vacation_days`,
Arbeitstage; alle offenen Jahre ab dem Wirkungsjahr) und ein verschobener erster oder letzter
Arbeitstag (anteiliger Anspruch; die Jahre zwischen altem und neuem Datum). Helfer
`closure_split_service.resplit_after_budget_change`; abgeschlossene Jahre bleiben unangetastet.
Mehr Budget macht Schließtage wieder zu Urlaub, weniger Budget macht die letzten Schließtage zu
Überstundenausgleich (nie Urlaub ins Minus) — der Überstundensaldo ändert sich dann. Die Antwort
nennt das („Betriebsferien neu aufgeteilt: …“). Das Ergebnis hängt damit nicht von der Reihenfolge
der Eingaben ab (Reihenfolgetest `test_resplit_after_budget_change.py`).

**Urlaub über den Jahreswechsel (#627).** Das Budget der Aufteilung enthält den vorläufigen Übertrag (§8.4).
Ändert sich ein Jahr, werden offene Folgejahre ohne eingetragenen Übertrag mit aufgeteilt. Buchungen einer
Person teilen nur ihre eigenen Schließtage neu auf.

**Bestand:** Eine Aufteilung, die vor dieser Änderung nach einer Budgetänderung stehen blieb, wird
nicht beim Update neu gerechnet, sondern beim nächsten Auslöser (Privaturlaub, Schließung speichern,
Feiertag, eine der Budget-Änderungen oben). Wer den richtigen Stand sofort will, speichert die
Betriebsferien des Jahres einmal unverändert neu.

**Privaturlaub nach angelegten Betriebsferien (R1-B2-E1).** Weil der Re-Split den Privaturlaub
vorweg abzieht, prüfen die Vorprüfungen des Privaturlaubs (Direktbuchung, Antrag anlegen/
bearbeiten, Antrags-Genehmigung, Änderungsantrag, §8.4) bei eingeschaltetem Schalter gegen

```
verfügbar = remaining_days + umwandelbare Schließtage     (dazu der Jahreswechsel, §8.4)
umwandelbar = VACATION-Zeilen von Schließungen im Jahr, im Beschäftigungsfenster, an Tagen
              mit Stundenzählung und Tagessoll > 0, je mit ihren Tageskosten
              (calculation_service.closure_days_convertible_to_overtime)
```

Tage ohne Stundenzählung zählen weiter (kein Überstundenkonto, sie bleiben Urlaub). Nach der
Buchung verschiebt der Re-Split die letzten Schließtage in den Überstundenausgleich — dasselbe
Ergebnis wie in umgekehrter Reihenfolge. Beispiel: Anspruch 12 Tage, Sommerpause 02.–13.08.2027
(10 Schließtage) angelegt, Rest 2; danach Privaturlaub 08.–12.03. (5 Tage) → angenommen, die
Sommerpause wird 7 × Urlaub + 3 × Überstundenausgleich, Rest 0. Bis hier lehnte die Prüfung mit
„Nicht genügend Urlaubstage für 2027 (2.0 Tage verfügbar)“ ab, während dieselbe Buchung in
umgekehrter Reihenfolge angenommen wurde. Mehr als der Jahresanspruch bleibt hart gesperrt.

### 9.5 Bewusst KEIN Budget-Cap

Anders als der Direkt- oder Antragspfad für privaten Urlaub (Anlegen einer Abwesenheit,
Genehmigen eines Urlaubsantrags — beide lehnen eine das Budget überziehende Buchung **hart**
mit `400` ab, §8.4), prüft die Betriebsferien-Buchung das Resturlaubsbudget **nicht als
Blocker**: Der Arbeitgeber kann Pflichturlaub anordnen, auch wenn er das Budget übersteigt
(Schalter aus → Minus-Urlaub; Schalter an → Überstundenausgleich, §9.4). Ein MA kann
umgekehrt nicht freiwillig überziehen.

---

## 10. Minijob / MiLoG-Arbeitszeitkonto

Opt-in-Feature für geringfügig Beschäftigte mit Arbeitszeitkonto nach § 2 Abs. 2 MiLoG
(#377). Reine **LESE-Schicht** über `calculation_service` (`services/milog_service.py`) —
das auditierte Soll/Ist-Modell wird dafür nicht verändert. Alle Warnungen sind **weich**
(informativ) und blockieren nie das Stempeln oder Buchen.

### 10.1 Gesetzlicher Mindestlohn (Konstante)

`app/core/minimum_wage.py` hält eine datumsabhängige Stufentabelle (chronologisch erweitert,
Werte nie geraten):

| Gültig ab | €/h |
|---|---|
| 01.01.2025 | 12,82 |
| **01.01.2026** | **13,90** |
| 01.01.2027 | 14,60 |

Angezeigt über `/api/system/info`, rein informativ — PraxisZeit speichert **keine
Lohndaten** und prüft keinen 603-€-Grenzwert.

### 10.2 Baustein 1 — 50-%-Warnung (`MILOG_ACCOUNT_50`)

Opt-in je MA und Monat: `milog_working_time_account = true` im Vertrags-Snapshot am Monatsersten (`calculation_service.month_contract`, seit Migration 075, §10.4a) und Stundenzählung im Monat. Vergleichsgröße ist die
**vereinbarte Monatszeit** — flach, **nicht** das schwankende Tages-Soll:

```
agreed_monthly = agreed_monthly_hours des Monats laut Snapshot (Baustein 2a, §10.4, falls gesetzt)
                 sonst  get_weekly_hours_for_date(...) × 13/3   (52 Wochen / 12 Monate)

Konto-Plusstunden = max(0, Monats-Ist − agreed_monthly − ausgezahlte Stunden des Monats)   (§7.6)
Warnung MILOG_ACCOUNT_50, wenn Konto-Plusstunden > agreed_monthly / 2
```

**Beispiel:** 10 h/Woche vereinbart → `agreed_monthly` = 10 × 13/3 ≈ **43,33 h**, Grenze
(Cap) = **21,67 h**. Erfasstes Monats-Ist = 66 h → Konto-Plusstunden = 66 − 43,33 = 22,67 h
> 21,67 h → `MILOG_ACCOUNT_50`.

> Beide Seiten des 50-%-Vergleichs nutzen bewusst dieselbe **flache** Basis — würde eine
> Seite das (feiertags-/urlaubs-/teilmonats-getrimmte) Tages-Soll nutzen und die andere die
> flache `agreed_monthly`, kippt der Vergleich bei kurzen/langen Monaten fälschlich.

### 10.3 Baustein 1/3 — 12-Monats-Ausgleichsfrist (`MILOG_SETTLEMENT_DUE`)

§ 2 Abs. 2 Satz 1 MiLoG verlangt einen Ausgleich von Zeitguthaben binnen 12 Kalendermonaten nach
der monatlichen Erfassung, soweit der Mindestlohn nicht schon mit dem verstetigten Entgelt bezahlt
ist. Maßgeblich ist der **Entstehungsmonat**; ein Jahresabschluss ändert daran nichts.
`milog_service.settlement_aging()` führt dafür ein **FIFO** über die **Soll-basierten**
Monats-Deltas (`Ist − Soll`, aus `get_overtime_history_detailed`, mit dem #313-Saldo-Stichtag
gefüttert):

```
für jeden Monat (chronologisch):
    Delta = Monats-Ist − Monats-Soll − ausgezahlte Stunden des Monats   (§7.6)
    Delta > 0 → neue „Einlage" (Alterung ab diesem Monat)
    Delta < 0 → verbraucht die ÄLTESTEN offenen Einlagen zuerst (FIFO)

älteste offene Einlage > 12 Monate alt   → MILOG_SETTLEMENT_DUE (überfällig)
älteste offene Einlage 11–12 Monate alt  → „bald fällig"
```

**Übertrag (`YearCarryover`) im Januar:** Alle erfassten Monate laufen durch, auch die vor dem
letzten Übertrag. Der Übertrag ist nur **Kontrollsumme** und wird nie zusätzlich gebucht:

```
source = year_closing (Jahresabschluss):
    die Einlagen behalten ihren Entstehungsmonat
    Übertrag höher als die offenen Einlagen    → nur die Differenz als Posten „Alter unbekannt"
    Übertrag niedriger als die offenen Einlagen → JÜNGSTE Einlagen zuerst kürzen
    Unterschied bis 0,12 h (12 Monate × 0,01 h Rundung) → still ausgleichen

source = manual (von Hand eingetragen):
    Wert = errechnetes Konto zum 31.12. (Unterschied bis 0,12 h) → wie Jahresabschluss
    sonst (auch: Vorjahr nicht erfasst) → Neuanfang: alle Einlagen weg, der ganze Wert
                                          als Posten „Alter unbekannt"
```

„Alter unbekannt" entsteht also nur aus Zeiten vor PraxisZeit, Monaten ohne Arbeitszeitkonto,
abweichenden Handeinträgen oder einem Abschluss, der nach späteren Änderungen nicht erneut lief. Ein solcher Posten steht auf Dezember des Vorjahres, seinem **jüngsten**
möglichen Entstehungsmonat:

- bis dieser 12 Monate alt ist: „nicht vollständig prüfbar", mit der **Summe** aller Posten
  unbekannten Alters;
- danach ist er in jedem Fall überfällig: „Konto-Stunden aus 12/JJJJ oder früher … überfällig".

Ist eine Einlage mit feststehender Frist fällig oder überfällig, nennt der Hinweis die älteste davon
zuerst und hängt die Summe der ungeklärten Stunden an.

**Beispiel:** +6 h aus 01/2025, Jahresabschluss 2025 (Übertrag 2026 = 6 h): am 15.01.2026 „01/2025,
bald fällig" (12 Monate), am 15.02.2026 „01/2025, überfällig" (13 Monate), mit und ohne Abschluss gleich.
Stehen im Übertrag 10 h, kommen 4 h „Alter unbekannt" dazu.

Wird nach dem Abschluss noch eine Auszahlung für das abgeschlossene Jahr eingetragen, zählt sie wie im
Überstundenkonto erst, wenn der Abschluss erneut ausgeführt ist.

> ⚠️ **Bewusst Soll-basiert, NICHT gegen die flache `agreed_monthly` gerechnet:** Das
> tatsächliche Monats-Soll (`target`) ist bereits um Feiertage, soll-mindernde
> Abwesenheiten (Urlaub, bezahlte Freistellung), Beschäftigungs-Teilmonate und den
> Saldo-Stichtag bereinigt — Urlaub ist **kein** Freizeitausgleich und darf das Arbeitszeit­
> konto nicht belasten. Die flache `agreed_monthly` ist ausschließlich die vertragliche
> Bezugsgröße für die **50-%-Prüfung** (§10.2), nicht für dieses Aging.

Beide Warnungen (§10.2, §10.3) sind weich: Ohne gespeicherte Lohndaten kann PraxisZeit den
tatsächlichen Mindestlohnbezug nicht prüfen. Die 50-%-Warnung sagt das im Text („sofern zur
Mindestlohnhöhe vergütet").

### 10.4 Baustein 2a — Vereinbarte Monatszeit direkt hinterlegen

`agreed_monthly_hours` (optional, seit Migration 075 je Monat im Vertrags-Snapshot, `milog_service.agreed_monthly_hours`): überschreibt die aus `weekly_hours` abgeleitete
flache 13/3-Monatszeit für die 50-%-Prüfung (§10.2) exakt. Ohne gesetzten Wert bleibt die
Ableitung aus den Wochenstunden aktiv.

### 10.4a Stundenzählung und Minijob-Einstellungen ab Datum

Seit Migration 075 stehen `track_hours`, `milog_working_time_account`, `agreed_monthly_hours`
und `use_fixed_monthly_target` (zusammen mit `vacation_days`) im Vertrags-Snapshot der
Arbeitszeit-Änderung und gelten **ab deren Datum**:

- **`track_hours` je Tag** (`calculation_service.tracks_hours_on`): Soll, Ist und Kappung
  eines Tages richten sich nach dem Wert, der an diesem Tag galt. Ein rückwirkender Wechsel
  kappt bzw. entkappt Zeiteinträge neu und rechnet Abwesenheiten nur an Tagen nach, an denen
  der Wert tatsächlich kippt; automatisch geschlossene Einträge behalten ihr angerechnetes
  Ende (nie 23:59).
- **Minijob-Felder je Monat** (`month_contract`, `MonthContract.fixed_mode`): gelten immer
  ab dem Monatsersten. Eine Änderung mit anderem Datum wird mit 422 „Änderungen an
  Minijob-Einstellungen gelten immer ab dem Monatsersten.“ abgelehnt. Ob das feste Monats-Soll
  zulässig ist, prüft das System am Snapshot der neuen Zeile (400, Texte wie §10.5).
- Eine Korrektur an der frühesten Zeile ersetzt diese Zeile an Ort und Stelle. Die Tage
  davor (Lücke bis zur Zeile) behalten dabei ihre bisherigen Werte: die Lücke wird vorher
  mit dem alten Vertrag als eigene Zeile festgehalten, die Korrektur reicht nicht in frühere
  Tage zurück (Protokoll: „Korrektur der frühesten Verlaufszeile“).
- **Jede spätere Zeile** ersetzt der Knopf „Korrigieren“ im Verlauf ebenso (#629,
  `replace_change_id`; Protokoll: „Korrektur einer Verlaufszeile“). Hat sich die Zeile seit dem
  Öffnen des Dialogs geändert (`replace_revision`), wird das Speichern mit 409 abgelehnt. Ohne diese Angabe wird ein
  schon belegtes Datum abgelehnt. Gerechnet wird wie bei jeder Änderung ab dem Datum der Zeile
  bis zur nächsten, mit Vorschau und denselben Regeln für eine Verkürzung.
- **Minijob-Wechsel durch eine spätere Zeile mitten im Monat:** Würde das Anlegen oder
  Löschen einer Zeile bewirken, dass die nächste Zeile mitten im Monat andere
  Minijob-Werte erbt, wird das mit 422 abgelehnt; die spätere Zeile ist vorher
  anzugleichen. Beginnt die Zeile den Verlauf (ohne Lücke), gilt die Monatsersten-Regel nicht.
- **Mitarbeitende, die die Stundenzählung wechseln:** An Tagen ohne Stundenzählung zählt
  weder Ist (Stempelzeit, Krank-/Fortbildungs-Gutschrift) in Monatsbericht, Exporten und
  Journal, noch hat die Tagesspalte „Differenz“ einen Wert (0, Netto und Stempel bleiben
  sichtbar). Das gilt auch für Personen, die nie Stundenzählung hatten (§12.1;
  bis 1.28.2 zeigten Monats- und Wochenbericht, Journal und Exporte für sie Ist und
  „Saldo Monat +x“ neben einem Konto von 0). Das
  MiLoG-Arbeitszeitkonto gilt je Monat nur, wenn im Monat Stundenzählung galt
  (`milog_service.month_has_account`).
- Die Wochenübersicht (Dashboard und Admin) berücksichtigt nur Wochen mit Stundenzählung;
  fehlende Buchungen werden je Tag mit Stundenzählung gemeldet.
- Kein Ergebnis der Vergangenheit ändert sich durch die Migration (Rückfüllung aus der
  Benutzerzeile). Lesen nie über `user.<feld>` (Guard `test_no_live_contract_field_read.py`).

### 10.5 Baustein 2b — Festes Monats-Soll (`use_fixed_monthly_target`)

Opt-in je MA (`use_fixed_monthly_target = true` im Snapshot, je Monat über `month_contract`), setzt zwingend `agreed_monthly_hours
> 0` **und** `track_hours = true` **und** `milog_working_time_account = true` voraus
(geprüft am Snapshot der neuen Arbeitszeit-Änderung, `400`; `PUT /admin/users/{id}` lehnt die fünf Vertragsfelder mit `400` ab — ein isoliertes Deaktivieren des Konto-Flags bei aktivem Fixmodus wird ebenfalls blockiert). **Für alle anderen MA ändert sich nichts**
(byte-identisches Verhalten — der Modus ist rein opt-in).

**Monats-Soll wird FEST statt aus Tagen summiert:**

```
Monats-Soll = agreed_monthly_hours
              (bei Ein-/Austritt im Monat kalendertag-anteilig, pro-rata)
```

Die geplanten Tagesstunden (`hours_monday …`) treiben das Soll in diesem Modus **nicht
mehr** — sie sind nur noch das Anwesenheitsmuster und die Basis für die Gutschriften unten.

**Gutschrift bezahlter Fehltage (Monats-Ist):** Ein Feiertag, ein auf „Frei“ gestellter
24./31.12., ein VACATION- oder ein PAID_LEAVE-Tag auf einem **geplanten** Tag (`hours_<wd> > 0`) schreibt die geplanten
Tagesstunden dem Ist gut (das Konto bleibt neutral):

```
je Tag mit hours_<wd> > 0 im Beschäftigungsfenster (bis zum Stichtag):
    geplant   = hours_<wd> laut Snapshot, am Sondertag nach special_day_target
                (half_day ½ · verkürzter Tag/max_hours min(geplant, X); `free` lässt den
                 Plan stehen)
    Deckung   = 1 am Feiertag und am freien 24./31.12. (`free`); + 1 je ganztägiger VACATION/PAID_LEAVE, + 0,5 bei half_day;
                höchstens 1
    gedeckt   = geplant × Deckung
    gearbeitet (Netto der Zeiteinträge des Tages) füllt zuerst den NICHT gedeckten Teil;
    nur der Überhang mindert die Gutschrift:
    Gutschrift = max(0, gedeckt − max(0, gearbeitet − (geplant − gedeckt)))
Monats-Ist += Σ Gutschrift              (calculation_service.fixed_day_covered_hours)
```

Ein Zeiteintrag am Fehltag lässt die Gutschrift also **nicht** ganz entfallen, sondern füllt den
Tag bis zur Planung auf (Audit 2026-07-31, L1): geplant 5 h, Feiertag, 2 h gearbeitet → 2 h Ist
aus dem Eintrag + 3 h Gutschrift = 5 h; 6 h gearbeitet → 6 h + 0. Bei einem Halbtag (Deckung 0,5)
bleibt die Gutschrift der freien Hälfte, solange nur die Arbeitshälfte gestempelt ist. Ohne
Zeiteintrag ist die Gutschrift die geplante Stunde (bzw. die Hälfte). Das Monatsjournal zeigt je
Tag dieselbe Zahl (derselbe Helfer). Dieselbe Klemmung gilt für die Minderung unbezahlter Fehltage
unten; ein Feiertag mit OTHER zählt nur einmal (als Gutschrift).

**Freier 24./31.12. (`free`, §12.2) wie ein gesetzlicher Feiertag (ab 1.30.1):** Das flache
Monats-Soll sinkt an diesem Tag nicht, deshalb schreibt er die geplanten Stunden gut — unabhängig
davon, ob er als Urlaub oder als bezahlte Freistellung zählt (`counts_as_vacation`; die
Urlaubstage-Zählung §8.2 bleibt unverändert). Eine dort trotzdem vorhandene Abwesenheit (vor der
Umstellung gebucht, Änderungsantrag mit anderer Art) schreibt nichts zusätzlich gut und mindert das
Soll nicht; gearbeitete Zeit zählt wie am Feiertag; ein `OVERTIME`-Tag senkt das Konto dort nicht.
Einzige Regel: `calculation_service.is_fixed_mode_holiday`. **Beispiel:** 40 h fest, donnerstags
4 h geplant, 24. und 31.12.2026 (Donnerstage) „Frei“ → Soll 40 h, Gutschrift 8 h; bis 1.30.0 war die
Gutschrift 0 h, der Dezember stand 8 h zu niedrig.

> SICK/TRAINING sind **nicht** in dieser Gutschrift enthalten — sie schreiben ihre `hours`
> bereits über den normalen §3-EntgFG-Pfad (§4.2) dem Ist gut; ein zweites Mal addieren
> wäre eine Doppelgutschrift.

**Minderung unbezahlter Fehltage (Soll):** Ein unbezahlter Fehltag (`OTHER`, z. B. „Kind
krank" §6.1) auf einem geplanten Tag **mindert das feste Soll** statt das Ist gutzuschreiben
(unbezahlt entschuldigt — nichts zum Gutschreiben):

```
Monats-Soll -= Σ geplante Tagesstunden an OTHER-Tagen mit hours_<wd> > 0
               (nicht am Feiertag und nicht am freien 24./31.12.)
```

**Wochen und andere Teilzeiträume (Wochenbericht, Wochenübersicht im Dashboard):** Das
Soll einer Woche ist die Differenz der bis zum Wochenende und bis zum Vortag des
Wochenbeginns **aufgelaufenen** Monatswerte (`calculation_service._fixed_month_cumulative_series`):

```
S(k)  = Monats-Soll (anteilig) × Fenstertage(1..k) ÷ Fenstertage des Monats − Σ Minderung OTHER (1..k), mindestens 0
        (= agreed × Fenstertage(1..k) ÷ Kalendertage des Monats, sobald das Fenster im Monat beginnt
         oder endet; ab dem letzten Fenstertag das volle anteilige Monats-Soll)
S'(k) = min( S(j) für k ≤ j ≤ Monatsende bzw. Stichtag )
Soll der Woche = S'(Wochenende) − S'(Vortag des Wochenbeginns)
```

**Saldo-Stichtag im laufenden Monat (§7.4):** Mit Stichtag gilt als Monats-Soll `S(Stichtag)` —
das feste Soll läuft also kalendertag-anteilig bis zum Stichtag auf (z. B. 40 h, Stichtag 15.04.
→ 40 × 15/30 = 20 h, abzüglich der Minderungen bis dahin), Gutschriften und Minderungen zählen nur
bis zum Stichtag. Ohne Stichtag (Exporte, Journal, Jahresabschluss) das volle Monats-Soll.

Σ der Wochen eines Monats ist damit genau das Monats-Soll, auch mit Stichtag „bis heute“ und
in der Anzeige (gerundet werden die aufgelaufenen Werte, nicht die Woche). Keine Woche hat
ein negatives Soll: mindert eine Woche unbezahlter Freistellung mehr Planstunden, als sie
kalendertag-anteilig trägt, geht der Rest der Minderung zulasten anderer Wochen im selben Monat —
meist der Wochen davor (laufendes Minimum von hinten); übersteigt die Minderung alles, was seit
Monatsanfang aufgelaufen ist (z. B. in der ersten Woche oder nach einer kurzen ersten Woche), schneidet
der Boden 0 vorwärts ab und der Rest geht zulasten der **folgenden** Wochen (Februar 2027, 40 h,
Mo/Mi/Fr je 4 h geplant, 01.–05.02. unbezahlt = 12 h gegen 10 h Anteil: Wochen 0 / 8 / 10 / 10 = 28 h =
40 − 12). Beispiel für den Normalfall: 60 h vereinbart, Mo–Fr je 4 h geplant, Mo–Fr 13.–17.07.2026 unbezahlt: Wochen
9,68 / 3,22 / 3,87 / 13,55 / 9,68 = 40,00 h; die Woche der Freistellung trägt nur noch den
Anteil ihres Wochenendes. Ein ganzer Monat unbezahlt frei hat in jeder Woche Soll 0. Bis 1.28.2 wurde je Woche auf 0
begrenzt (Σ Wochen 46,46 h gegen 40,00 h Monat) und je Woche gerundet (Σ 39,98 gegen 40,00).
Konto, Verlauf und Jahressaldo summieren die **ungerundeten** Monatswerte (bis 1.28.2 die
gerundeten; Abweichung bis 0,005 h je Monat).

**Weiche Warnung `MILOG_MONTHLY_EXCEEDED`**, wenn das Monats-Ist die vereinbarte Monatszeit
übersteigt, abzüglich der ausgezahlten Stunden des Monats (§7.6; reine Fix-Soll-Plausibilität,
unabhängig von §10.2/§10.3).

**Bekannte Grenze:** Fällt ein **ganzer Monat** aus (z. B. Urlaub/Krankheit über den ganzen
Monat) und liegen die geplanten Tagesstunden deutlich unter der vereinbarten Monatszeit
(flexibler Rest), deckt die Gutschrift nur den geplanten Anteil ab — der verbleibende
flexible Rest bleibt ein Konto-Defizit, das der Arbeitgeber manuell korrigieren muss.
Einzelne Fehltage (der Regelfall) sind vollautomatisch korrekt.

> **§16-Datei-Exporte im Fixmodus:** Die Monats-/Jahres-Detailsheets
> (`export_service`/`ods_export_service`) tragen für Fixmodus-MA einen eigenen Branch, der
> die Summenzeilen „Soll/Ist/Saldo" aus `get_monthly_target`/`get_monthly_actual` zieht
> (statt das per-Tag-Soll selbst zu rekonstruieren) — sonst widerspräche sich das
> §16-Dokument selbst.

> **Monatsjournal im Fixmodus (#463):** Die Tageszeilen tragen hier die **geplante
> Anwesenheit** (`_fixed_planned_hours`), nicht ein Tages-Soll — ein solches gibt es im
> flachen Monats-Soll nicht, und der flexible Rest wird bewusst nicht über die Tage
> verschmiert. Bezahlte Fehltage (Feiertag, freier 24./31.12. + `_FIXED_PAID_CREDIT_TYPES`) schreiben die
> geplanten Stunden dem **Ist** der Tageszeile gut — dieselbe Menge wie
> `fixed_month_credit`, damit die Zeile dieselbe Geschichte erzählt wie die Summe darunter.
> SICK/TRAINING laufen unverändert über `credited_absences` (kein Doppelzählen: deren
> Gewicht ist an Feiertagen 0). Die Antwort trägt `use_fixed_monthly_target`, damit die
> Oberfläche die Spalte als „Geplant" beschriften und den bedeutungslosen Tages-Saldo
> ausblenden kann. **Die Tageszeilen summieren sich weiterhin bewusst NICHT auf das flache
> Monats-Soll** — verbindlich bleibt `monthly_summary`.

Ein vollständiges Zahlenbeispiel: §15.

---

## 11. Jahresabschluss / Carryover

`create_year_closing(db, jahr, users)` erzeugt für jedes Mitglied einen `YearCarryover` fürs
Folgejahr (`jahr + 1`):

```
carryover.overtime_hours = get_overtime_account(user, jahr, 12)      # Saldo am 31.12., OHNE Stichtag
carryover.vacation_days  = get_vacation_account(user, jahr).remaining_days   # Resturlaub
```

Diese Werte gehen als Startwerte ins Folgejahr ein (Überstundenkonto-Start bzw. zusätzliche
Budget-Tage). Bis dahin zählt der Resturlaub im Folgejahr vorläufig (§8.4), der Abschluss ersetzt ihn durch
den festen Übertrag. Wird danach noch Urlaub im abgeschlossenen Jahr gebucht, stimmt der feste Übertrag erst
nach erneutem Abschluss wieder. Der Abschluss geht nur ein Jahr zurück: Ist das Vorjahr noch offen, fehlt
dessen Resturlaub im Übertrag; Vorschau, Ergebnis und Admin-Dashboard weisen darauf hin
(`previous_year_open`). Der Vorschlag in der Vorjahresübernahme (`GET …/carryovers/{jahr}/suggestion`) nennt
dieselben Zahlen, die der Abschluss des Vorjahres schreiben würde; ohne Resturlaub, solange die Angabe zum
Urlaub vor dem Start fehlt, und gar nicht, wenn die Person erst nach dem Vorjahr angelegt wurde (§8.4).
Der Jahresabschluss gilt für alle **aktiven** Personen des Mandanten (beim erneuten
Abschluss s. u.) und schließt auch
Personen ohne Stundenzählung (`track_hours = false`) ein.

**Quelle des Übertrags (`YearCarryover.source`, Fix #7):** Der Jahresabschluss schreibt
`source = 'year_closing'`, ein von Hand gepflegter Übertrag (`PUT /api/admin/users/{id}/carryovers/{jahr}`)
`source = 'manual'`. Ein **erneuter** Jahresabschluss ersetzt den alten vollständig: Er überschreibt
den Übertrag jeder aktiven Person — auch einen von Hand gepflegten, der danach als `year_closing`
gilt — und rechnet zusätzlich jede inzwischen deaktivierte Person neu, die im alten Abschluss stand
(sonst bliebe deren alter Wert stehen). Das Jahr wird im Dialog ohne Vorauswahl gewählt; er nennt
vorher die Zahl der Überträge des alten Abschlusses (`closing_carryover_count`) und der von Hand
gepflegten (`manual_carryover_count`), dazu die Zeiteinträge ohne Ende im gewählten Jahr
(`open_entry_count`, `open_entries`). Sie zählen im Übertrag 0 h; der Abschluss wird deshalb nicht
gesperrt, seine Antwort wiederholt den Hinweis. Ersetzt wird nur derselbe Jahrgang: ein versehentlich
abgeschlossenes anderes Jahr bleibt, bis es gelöscht wird. Überträge von vor 1.12.3 tragen durch
Migration 058 immer `year_closing`, auch von Hand eingetragene; sie zählen als Teil des alten
Abschlusses und werden auch bei Deaktivierten ersetzt (alter Wert im Änderungsprotokoll). **Löschen**
eines Jahresabschlusses (`DELETE /api/admin/year-closing/{jahr}`) entfernt nur Zeilen mit
`source = 'year_closing'`; von Hand gepflegte bleiben. Die #314-Aufteilung wird danach für das
Folgejahr und das wieder offene Jahr selbst nachgezogen (§9.4). Sind **spätere** Jahre schon
abgeschlossen, rechnen sie auf dem geänderten Übertrag weiter: Löschen und ein erneuter Abschluss mit
geänderten Werten nennen sie („bitte … erneut ausführen“). Als „abgeschlossen" für die Warnung unten
gilt ein Jahr nur mit einem Übertrag `source = 'year_closing'` im Folgejahr.

**Übertrag löschen (R-RF-04, seit 1.29.0):** Ein eingetragener Übertrag ist immer ein
**Startpunkt** des Überstundenkontos am 01.01. seines Jahres — auch mit 0 Überstunden (§7.2);
ohne Übertrag beginnt das Konto am 1. des Monats des ersten Zeiteintrags. Deshalb stellt „0/0 eintragen“ den
Zustand ohne Übertrag nicht wieder her. `DELETE /api/admin/users/{id}/carryovers/{jahr}`
(Knopf „Übertrag löschen“ mit Rückfrage) löscht einen Übertrag mit `source = 'manual'`; einen aus
dem Jahresabschluss (`year_closing`) nur „Abschluss löschen“ (`DELETE /api/admin/year-closing/{jahr}`, sonst 409). Von Hand
eingetragene Überträge von vor 1.12.3 tragen durch Migration 058 `year_closing` (Server-Default); ein
unverändertes Speichern macht sie `manual` und damit löschbar. Danach gilt das
Jahr wie ohne Übertrag: Urlaubsanspruch ohne die übertragenen Tage, Überstundenkonto ohne diesen
Startpunkt. Protokollzeile `carryover_delete`, #314-Neuaufteilung des Jahres (§9.4), Warnung,
wenn das Jahr selbst schon abgeschlossen ist.

> **Was „abgeschlossen“ festhält:** nur den Übertrag. Er bleibt stehen, bis der Abschluss neu
> erstellt wird. Die Auswertungen des alten Jahres (Berichte, Exporte, Journal, Jahresübersicht)
> rechnen weiter mit den jeweils aktuellen Daten und können nach einer Änderung vom Übertrag abweichen.
>
> **Rückwirkende Änderungen an einem bereits abgeschlossenen Jahr** (z. B. Storno eines
> genehmigten Urlaubs, Löschen einer Betriebsferien-Schließung) machen dessen Carryover
> stale — PraxisZeit rechnet ihn **nicht automatisch neu** (das würde manuelle
> Carryover-Anpassungen überschreiben), sondern liefert eine Warnung
> (`stale_year_closing_warning`), die einen erneuten Jahresabschluss empfiehlt. Anlegen und
> Ändern einer Schließung (`create_closure`/`update_closure`, Feld `warning` der Antwort)
> warnen, sobald sich ihre Buchungen `(MA, Datum, Typ, Stunden)` in einem abgeschlossenen Jahr
> ändern — etwa wenn das Neuspeichern 0-h-Altbestand abräumt (§9.1); ein reines Umbenennen
> und eine wertgleiche #314-Neuaufteilung bleiben still. Seit 1.29.0 warnen auch die Schreibwege
> für Zeiteinträge (MA/Admin anlegen, bearbeiten, löschen, Änderungsantrag, XLS-Import, Einzel- und
> Sammel-Anerkennen) an einem Tag eines abgeschlossenen Jahres über
> `mixed_day_service.closed_year_warning` (`warnings`, Admin-DELETE `{"warning"}`); das gilt auch für
> die dabei neu geklemmte Misch-Tag-Gutschrift (R2-F-04). Ebenso warnen die Genehmigung von
> Änderungsanträgen für Abwesenheiten (`warnings`, einzeln und gesammelt), die Genehmigung von
> Urlaubsanträgen (`warning`) und ein geänderter erster oder letzter Arbeitstag, auch ohne
> Betriebsferien — hier nur Jahre, in denen die Person einen Übertrag aus dem Abschluss hat oder die
> das neue Beschäftigungsfenster berührt. Schließt PraxisZeit einen offenen Eintrag erst nach dem
> Abschluss automatisch, steht der Hinweis in der Karte „Automatisch geschlossene Einträge“
> (`findings`), solange der Übertrag vom Kontostand zum 31.12. abweicht. Neu gerechnet wird nichts. Ein **Bundesland-Wechsel**
> (`PUT /admin/settings/holiday_state` → `holiday_service.resync_state`) erzeugt die
> gesetzlichen Feiertage **aller** Jahre neu, für die der Mandant welche hatte (dazu laufendes
> und nächstes Jahr), und warnt über das Feld `warning`, sobald sich die Feiertagsdaten eines
> abgeschlossenen Jahres ändern. Bis zum Gesamtreview 1.20 legte er nur das laufende und das
> nächste Jahr neu an — frühere Jahre standen danach ohne Feiertage da.
>
> **Feiertage für alle Jahre mit Datenbestand (R1-B1-01).** Der Dienststart und ein täglicher
> Lauf um 03:05 (`holiday_service.sync_current_and_next_year`) legen die gesetzlichen Feiertage
> für das laufende und das nächste Jahr an **und** für jedes Jahr ohne gesetzliche Feiertage
> zwischen dem frühesten Datenbestand (Zeiteintrag, Abwesenheit, Eintrittsdatum) und dem
> spätesten (`holiday_service.data_years`). Vorher entstanden nur das laufende und das nächste
> Jahr: eine Neuinstallation im Januar mit nachgetragenem Dezember hatte im Vorjahr volles Soll
> an jedem Feiertag (Dezember 2025 in Hessen 184 h statt 168 h). Ein Jahr mit gesetzlichen
> Feiertagen bleibt, wie es ist; eigene Feiertage werden nie angefasst. **Abgeschlossene Jahre**
> füllt dieser stille Lauf nicht — er schreibt nur eine Warnung ins Protokoll. Der
> Bundesland-Wechsel (auch erneutes Speichern desselben Bundeslands) erzeugt dagegen die
> Feiertage aller Jahre mit Datenbestand, auch abgeschlossener, und meldet diese über `warning`.
> Bis zum nächsten Lauf gebuchte Abwesenheiten an einem dann nachgetragenen Feiertag zählen
> nichts (Gewicht 0, §4.2; Urlaub §8.2); Einträge mit Arbeitszeit-Blöcken bleiben, wie sie
> gekappt wurden (`stale_clamp_hint`).

---

## 12. Sonderfälle

### 12.1 Ohne Stundenzählung (`track_hours = false`)

Checkbox „Stundenzählung aktiv (Soll-Stunden werden berechnet)" aus. Nicht zu verwechseln mit
§ 18 ArbZG: dafür gibt es die eigene Checkbox „ArbZG-Prüfungen aussetzen (§18 ArbZG – leitende
Angestellte)" (`exempt_from_arbzg`), die an der Stundenzählung nichts ändert.

- **Gilt ab Datum**: das Häkchen steht im Vertrags-Snapshot und wirkt je Tag ab dem
  Wirkungsdatum der Arbeitszeit-Änderung (§10.4a); der Wechsel erfolgt nur dort.
- **Kein Soll/Ist**: Tagessoll = 0, keine Überstundenrechnung. Wer in **keinem** Vertragsabschnitt
  Stunden zählt, hat Konto und JTD 0 — ein eingetragener Überstunden-Übertrag wird nicht angezeigt
  (§7.2); wechselt die Stundenzählung, zählen nur die Tage mit Stundenzählung (§10.4a).
- **Urlaub trotzdem tagebasiert**: jeder VACATION-Tag = **1 Tag** (Halbtage `half_day=True`
  zählen 0,5, ein Halbtags-Sondertag zusätzlich × 0,5, ein verkürzter Tag (24./31.12. „Verkürzt auf X Stunden“ oder Eintrag unter „Verkürzte Tage“) × 0,5, siehe §8.2/§9.3), jeder
  `free`+`counts_as_vacation`-Sondertag = 1 Tag. Eine Zeile, die nachträglich auf einem Feiertag
  oder `free`-Sondertag liegt, zählt 0 (§8.2, R1-B2-01). Alle Stundenwerte bleiben 0; Budget folgt
  normaler Pro-rata- + Carryover-Logik. Maßgeblich ist allein das Häkchen, nicht ein Tagessoll
  von 0: mit Stundenzählung und 0 Wochenstunden (Elternzeit) zählen nur Tage mit Soll (§8.2).
- **Keine Kappung**: hinterlegte Arbeitszeit-Blöcke wirken nicht (§4.1); der Dialog bietet den
  Modus „Nach Arbeitsblöcken" nicht an.
- **Kein Ist und kein Saldo, auf keiner Fläche** (`calculation_service.ist_counted_predicate`):
  Monats- und Wochenbericht, Admin-Dashboard, Journal (Tageszeilen und Summe), Datei-Exporte
  (Spalte „Differenz“, Summenzeilen) und Konto rechnen Ist und Saldo mit 0. Die Zeiteinträge
  selbst (Netto, Gestempelt) bleiben als Tageszeilen sichtbar (§16 ArbZG verlangt die
  Aufzeichnung, nicht den Saldo). Bis 1.28.2 behielt eine Person, die **nie** Stunden zählte,
  das Ist der Stempelzeit (Saldo Monat +55,78 h neben „Überstunden kumuliert 0“).
- Response trägt `track_hours: false`; die Admin-Übersicht zeigt in dieser Zeile „—“ statt
  Soll, Ist, Saldo und Überstunden (ebenso die Kacheln im Detailfenster). In der Jahresübersicht
  steht „—“ bei Überstunden, wenn im ganzen Jahr keine Stundenzählung galt.

### 12.2 Sondertage 24.12. / 31.12. (#146)

Tenant-Setting je Tag: `working_day` (Faktor 1), `half_day` (Faktor **0,5**) oder `free`
(Faktor **0**). Bei `free` zusätzlich `counts_as_vacation` (zieht 1 Urlaubstag, §8.2). Der
Faktor wird **nach** Wochenende/Feiertag/Abwesenheit angewandt, damit kein Tag doppelt behandelt wird.
An einem `free`-Tag legen Direktbuchung, Urlaubsantrag und Betriebsferien keine Abwesenheit
an, egal welcher Art (`request_workday_candidates`, AC-11). Der Änderungsantrag (ein vom Menschen
benannter Tag) sperrt dort nur **Urlaub** (400 „Kein gültiger Arbeitstag (soll-freier Sondertag)
…“); andere Arten lassen sich so auf einen `free`-Tag legen (Gutschrift dort 0, `credit_day_weight`).

**Halbtags-Sondertag (`half_day`, #394):** kostet in **jeder** tagebasierten Urlaubs-/
Absenz-Zählung nur **0,5** statt 1,0 — egal ob privat gebuchter Urlaub (§8.2), eine
Betriebsferien-Buchung (§9.3) oder ein exportierter Bericht (`absence_days()`). Alle diese
Stellen fragen denselben zentralen Helper `calculation_service.half_special_day_weight(d,
cfg)` ab, damit der Faktor nie zwischen den Pfaden divergiert.

**Betriebsart „Verkürzt auf X Stunden" (`max_hours`, Teil B):** vierter Modus je Tag, mit den
Schlüsseln `special_day_dec24_max_hours` / `special_day_dec31_max_hours` (0,25–12 h, Schritt
0,25; fehlt ein gültiger Wert, gilt der Rückfall 4 h). Das Tagessoll ist
`min(Tagessoll laut Snapshot, X)`; wer an dem Tag ohnehin weniger Soll hat, behält es, ein
Tag mit Soll 0 bleibt 0.

**Verkürzte Tage (frei gewählt, Tabelle `reduced_days`, Migration 074):** Admins tragen unter
**Einstellungen → „Verkürzte Tage"** einzelne Tage (z. B. Rosenmontag) mit Bezeichnung und
„Höchstens (Stunden)" ein. Der 24. und 31.12. sind dort ausgeschlossen — sie laufen über die
Sondertage-Einstellung. Es gilt dieselbe Regel wie bei `max_hours`.

**Eine Quelle:** `special_days_service.special_day_target(d, tagessoll, cfg)` liefert das
Tagessoll jedes Sondertags (Faktor- und Höchststunden-Modi); Der frühere
`special_day_target_factor` ist entfernt (Guard `test_no_special_factor_inline.py` prüft, dass der Name nicht mehr vorkommt). Reihenfolge: Feiertag (0) →
Wochenende (keine Wirkung) → Sondertag/verkürzter Tag.

| Regel | Wert |
|-------|------|
| Tagessoll | `min(Tagessoll laut Snapshot, X)`; Feiertag gewinnt, Wochenende ohne Wirkung |
| Urlaub | kostet **0,5** Tage für alle (`half_special_day_weight`) |
| Krank/Fortbildung (Gutschrift) | Gewicht `credit_day_weight(d, …, daily_target=t)` = `min(t, X) ÷ t` |
| Betriebsferien | buchen `hours = min(Tagessoll, X)`, `half_day = False`, Verbrauch 0,5 (§9.3) |
| Fix-Modus (#377 2b) | Monats-Soll **unverändert**; nur `_fixed_planned_hours` nimmt `min(geplant, X)`. Am **freien** 24./31.12. zählen die Planstunden wie am Feiertag als Gutschrift (§10.5) |
| Angerechnete Zeit | **nicht** gekappt; Arbeitszeit-Blöcke und Kappung bleiben wie am Wochentag (wie `half_day`, #484) |

**Beispiel:** 8 h/Tag, 24.12. „Verkürzt auf 4 Stunden", krank gemeldet: Soll 4 h, Gutschrift
8 h × 4/8 = 4 h — Saldo bleibt 0. Bei 3 h/Tag ist das Soll `min(3, 4) = 3` und das Gewicht 1.

**Anzeige:** Der Kalender nennt „verkürzter Tag (max. 4 h)" (bei benanntem Tag:
„<Name>: verkürzter Tag (max. 4 h)"); die Stempelkarte zeigt nur „verkürzter Tag (max. 4 h)" ohne Namen und nur, wenn der Tag ein Soll hat; `/time-entries/clock-status` liefert dafür
`today_special_day_label`. Verkürzte Tage kommen aus dem angemeldeten Endpunkt
`GET /api/reduced-days?year=` (nicht aus dem öffentlichen `/api/settings`).

**Änderung wirkt rückwirkend, mit Hinweis:** jede Änderung eines verkürzten Tages oder der
24./31.12.-Einstellung bucht die betroffenen Betriebsferien neu (§9.3); in abgeschlossenen
Jahren wird nur gewarnt.

### 12.3 Eintritt/Austritt (#193/#195)

Tage **vor** `first_work_day` oder **nach** `last_work_day` tragen weder Soll noch Ist noch
Abwesenheitstage (`_within_employment_window`). Ein Austrittsdatum räumt gebuchte Abwesenheiten nicht
auf; Tage danach zählen in Monats-, Wochen- und Jahresübersicht und in den Jahresreports 0 (§8.2). Das gilt symmetrisch an allen Per-Tag-Schleifen (Monats-Soll,
Überstundenkonto, JTD und Ist-Seite) **und** an der Betriebsferien-Buchung (#298, §9.1) →
keine Phantom-Überstunden durch Einträge außerhalb des Fensters und keine Closure-Absence
vor dem Eintritt.

> ⚠️ **Kontostart ≠ Eintrittsdatum.** Ohne Carryover beginnt `get_overtime_account` am 1. des
> Monats des **ersten Zeiteintrags** (§7.2, GLOSSAR „Überstundenkonto") — auch wenn
> `first_work_day` gesetzt ist. Das ist gewollt: `first_work_day` ist oft das echte
> Einstellungsdatum lange vor der Einführung von PraxisZeit, ein Start ab Eintritt zöge jede
> Einführung im laufenden Jahr ins Minus. `get_ytd_summary` (JTD, Benutzerübersicht) rechnet
> dagegen ab dem 1. Januar bzw. ab `first_work_day`. Liegen zwischen Eintritt (oder 1. Januar)
> und dem ersten Zeiteintrag Monate mit Soll, **weichen Konto und JTD/Monatssaldo deshalb
> voneinander ab** — das Setzen von `first_work_day` behebt das NICHT. Es wirkt nur auf die
> Tage vor dem Eintritt: im Monat des ersten Eintrags und im JTD zählen sie nicht mehr (ohne
> `first_work_day` zählt der JTD das Soll ab 1. Januar → Phantom-Minusstunden bei unterjährigem
> Eintritt). Praxis-Empfehlung: bei jedem nicht-Januar-Eintritt `first_work_day` setzen; soll
> das Konto die Zeit vor dem ersten Zeiteintrag einbeziehen, einen Überstunden-Übertrag
> (Carryover) für das Jahr eintragen (siehe [HANDBUCH-ADMIN.md](handbuch/HANDBUCH-ADMIN.md)
> §4 Benutzerverwaltung).

---

## 13. Worked Examples – Vollzeit

> **Annahmen für alle Monatsbeispiele:** Beispielmonat mit **22 Werktagen (Mo–Fr)**, davon
> **1 gesetzlicher Feiertag**. Werte gerundet auf 2 Nachkommastellen. Wie in §7.4 beschrieben,
> gilt hier — wie in Datei-Exporten/Journal — der **volle Monat** (kein Saldo-Stichtag).

### VZ-Profil

| Feld | Wert |
|---|---|
| `weekly_hours` | 40 |
| `work_days_per_week` | 5 |
| `use_daily_schedule` | false |
| **Tagessoll** | 40 / 5 = **8,00 h** |
| `vacation_days` | 30 |

### Beispiel 13.1 – Monatssaldo mit Feiertag und 4 Urlaubstagen

```
Werktage im Monat              = 22
−  Feiertage                   = 1
−  Urlaubstage (VACATION)      = 4        (reduzieren Soll)
= Soll-relevante Arbeitstage   = 17

Monats-Soll  = 17 × 8,00 h     = 136,00 h
```

Der MA arbeitet an den 17 Tagen, an 3 Tagen jeweils 0,5 h länger:

```
Monats-Ist   = 14 × 8,00 + 3 × 8,50 = 112,00 + 25,50 = 137,50 h
Monatssaldo  = 137,50 − 136,00      = +1,50 h  (Mehrarbeit)
```

### Beispiel 13.2 – Krankheit statt Arbeit

Statt eines Arbeitstags ist der MA 1 Tag krank (SICK):

```
SICK reduziert das Soll NICHT  → Soll bleibt 136,00 h (bei 4 Urlaub + 1 Krank: 22−1FT−4U = 17 Soll-Tage,
   der Kranktag ist einer dieser 17 → Soll zählt ihn voll)
SICK zählt als Ist             → 8,00 h gutgeschrieben (Tagessoll)
Saldo-Effekt des Kranktags     = 0 h  (8 h Soll, 8 h gutgeschrieben)
```

### Beispiel 13.3 – Überstundenausgleich (OVERTIME)

MA nimmt 1 Tag Überstundenausgleich, gebucht mit 8,00 h:

```
Soll des Tages bleibt          = 8,00 h
Ist des Tages                  = 0,00 h   (OVERTIME zählt nicht als Ist)
→ Überstundenkonto sinkt       um 8,00 h
```

Maßgeblich ist das Tagessoll, nicht das gebuchte `hours`: auch mit 4,00 h gebucht sinkt das Konto
um 8,00 h.

### Beispiel 13.4 – Urlaubskonto Vollzeit

```
Tagessoll (Budget)  = 40 / 5            = 8,00 h
budget_days         = 30
budget_hours        = 30 × 8,00 h       = 240,00 h

Verbrauch: 4 volle Urlaubstage à 8,00 h
used_days   = 4 × (8,00 / 8,00)         = 4,0 Tage
used_hours  = 4 × 8,00                  = 32,00 h

remaining_days  = 30 − 4                = 26,0 Tage
remaining_hours = 240 − 32              = 208,00 h
```

---

## 14. Worked Examples – Teilzeit

### TZ-A: Gleichmäßig 20 h / 5 Tage

| Feld | Wert |
|---|---|
| `weekly_hours` | 20 |
| `work_days_per_week` | 5 |
| **Tagessoll** | 20 / 5 = **4,00 h** |
| `vacation_days` (Empfehlung 30×5/5) | 30 |

```
Monat (17 Soll-Tage wie 13.1):
Monats-Soll  = 17 × 4,00 h = 68,00 h

Urlaub: 4 volle Tage à 4,00 h
used_days   = 4 × (4 / 4) = 4,0 Tage
budget_days = 30 ,  budget_hours = 30 × 4 = 120 h
remaining   = 26,0 Tage / 104,00 h
```

> Lehre: Auch ein 5-Tage-Teilzeitler hat **30 Urlaubstage** Anspruch — Teilzeit über die
> Stundenzahl/Tag, nicht über weniger Tage.

### TZ-B: 24 h / 3 Tage (Mo–Mi)

**So wird es hinterlegt: Tagesplan 8/8/8/0/0** (`use_daily_schedule = true`)

| Feld | Wert |
|---|---|
| `weekly_hours` | 24 |
| `work_days_per_week` | 3 |
| **Tagessoll** | Mo–Mi **8,00 h**, Do/Fr **0 h** |
| `vacation_days` (30×3/5) | 18 |

```
Tagessoll (Budget) = 24 / 3 = 8,00 h
budget_days        = 18
budget_hours       = 18 × 8 = 144,00 h

„Ganze Woche" Urlaub: der MA arbeitet nur Mo/Di/Mi → nur 3 buchbare Arbeitstage
benötigte_Tage     = 3 × 1,0 = 3,0 Tage     (Do/Fr haben Tagessoll 0 → zählen nicht!)
used_days          = 3 × (8 / 8) = 3,0 Tage
remaining          = 18 − 3 = 15,0 Tage
```

> Lehre: Der Budget-Check ist **tagebasiert über buchbare Arbeitstage**. Eine Urlaubswoche
> kostet einen 3-Tage-MA nur 3 Tage, nicht 5.

**Bestandsvertrag: derselbe Vertrag „Gleichmäßig"** (`use_daily_schedule = false`, §3.1)

```
Tagessoll          = 24 / 3 = 8,00 h an JEDEM Werktag Mo–Fr
Wochen-Soll        = 5 × 8,00 = 40,00 h      (Vertrag: 24 h → 16 h je Woche zu viel)
Urlaubswoche Mo–Fr = 5 × 1,0 = 5,0 Tage      (statt 3)
```

> Neu speichern lässt sich diese Kombination nicht mehr. Bestand rechnet unverändert weiter und
> wird der Verwaltung gekennzeichnet; die Umstellung läuft über „Arbeitszeit anpassen…".

### TZ-C: Ungleichmäßiger Tagesplan (`use_daily_schedule = true`)

Tagesplan **Mo 10 h · Di 10 h · Mi 4 h · Do 0 · Fr 0** = 24 h auf 3 Tage,
`work_days_per_week = 3`, `vacation_days = 18`.

| Wochentag | Mo | Di | Mi | Do | Fr |
|---|---|---|---|---|---|
| Tagessoll | 10 | 10 | 4 | 0 | 0 |

**Tagesprinzip beim Urlaub** — jeder Urlaubstag kostet **1 Tag**, egal wie viele Stunden:

```
Urlaub Montag:    hours = 10,00 ;  used_days += 10 / 10 = 1,0 Tag
Urlaub Mittwoch:  hours =  4,00 ;  used_days +=  4 / 4  = 1,0 Tag
→ 2 Urlaubstage genommen = 2,0 Tage Verbrauch (NICHT 14h / Ø-Tagessoll!)

Budget (informativ in Stunden):
Tagessoll-Ø (Budget) = 24 / 3 = 8,00 h →  budget_hours = 18 × 8 = 144 h
used_hours (informativ) = 10 + 4 = 14,00 h
```

> Lehre: **Tage sind maßgeblich, Stunden nur informativ.** Bei ungleichmäßigem Tagesplan kann
> `used_hours` von `Tage × Ø-Tagessoll` abweichen — das ist gewollt (Tagesprinzip §3 BUrlG).

> Seit #431 lässt sich auch dieser Tagesplan datiert ändern (Wirkungsdatum, mit
> Rückrechnung gebuchter Abwesenheiten je Wochentag) — siehe TZ-F.

### TZ-D: Unterjähriger Eintritt (Pro-rata-Budget)

TZ-B-Profil (`vacation_days = 18`), Eintritt **15.04.**:

```
Tage im April            = 30
Resttage ab 15.04. (inkl)= 30 − 15 + 1 = 16
Restmonate               = (12 − 4) + 16/30 = 8 + 0,533 = 8,533
budget_days              = 18 × 8,533 / 12 ≈ 12,8 Tage   (gerundet auf 0,1)
```

### TZ-E: Rückwirkende Stundenänderung (Historie)

MA war bis 28.02. Vollzeit (40 h/5 = 8 h/Tag), ab 01.03. Teilzeit (20 h/5 = 4 h/Tag).
Ein `WorkingHoursChange(effective_from = 01.03., weekly_hours = 20)` wird angelegt.

```
Februar-Soll  → 8 h/Tag   (alter Wert, unverändert)
März-Soll     → 4 h/Tag   (neuer Wert)
```

`get_weekly_hours_for_date` liefert pro Tag automatisch den damals gültigen Wert — kein
manuelles Nachrechnen alter Monate nötig.

**Darstellung im Bericht (#415).** Wechselt die Stundenzahl *innerhalb* eines
Berichtszeitraums, gibt es keine einzelne richtige Wochenstundenzahl mehr. Berichte weisen
deshalb den **zu Zeitraumsbeginn** gültigen Wert aus und nennen die Änderung daneben:

```
Wochenstunden: 40,0      ab 01.03.2026: 20,0 Std/Woche
```

Die Segmente liefert `calculation_service.weekly_hours_segments(db, user, von, bis)` —
dieselbe Quelle für Bildschirm (Admin-Dashboard) und Datei-Export (Excel, ODS, PDF; in der
Jahresübersicht als angehängte Spalte „Stundenänderungen"). Eine Änderung *vor* dem
Zeitraum steckt bereits im Startwert, eine Änderung auf denselben Wert wird nicht
ausgewiesen.

Seit 1.20.0 nennt der Text bei Arbeitszeit-Blöcken die Blöcke, sobald sie sich geändert haben
(`calculation_service.blocks_changed` neben `work_days_changed`, Frontend-Zwilling
`formatWeeklyHoursChanges` wortgleich). Neue Blöcke ersetzen den Satz (nur Tage mit Blöcken;
„(Pause … Min)" nur bei Pause > 0):

```
ab 01.09.2026: Mo 08:00–12:00 + 15:00–18:00 (Pause 30 Min) / Di 08:00–13:00 = 11,5 h/Woche
ab 01.09.2026: Mo 08:00–12:00+15:00–18:00 P30 / Di 08:00–13:00 = 11,5 h/Woche     (PDF-Kurzform)
ab 01.09.2026: 40,0 Std/Woche · Mo 07:30–16:30 / … / Fr 07:30–23:59 (nur Kappung)  (Altfenster)
ab 01.10.2026: Mo 6,5 / Di 5,0 = 11,5 h/Woche · ohne Arbeitszeit-Blöcke           (entfernt)
```

Ein Altfenster und das Entfernen von Blöcken werden an den bisherigen Wortlaut angehängt. Ohne
Blockänderung bleibt der Text byte-identisch — auch dann, wenn nach Migration 073 jede
Verlaufszeile dasselbe Altfenster trägt.

> ⚠️ **Fallstrick — die Wochenstundenzahl bleibt bei einer reinen Arbeitstage-Änderung
> gleich, das Tagessoll nicht.** Seit #431 lässt sich im Dialog bei gleichmäßiger
> Verteilung auch **„Arbeitstage pro Woche"** mit Wirkungsdatum ändern, unabhängig von den
> Wochenstunden. Bleiben die Wochenstunden dabei gleich (z. B. 40 h auf 5 Tage → 40 h auf
> 4 Tage), hängt der Bericht seit dem Abschluss-Review #431 (Welle 2) den Zusatz **„auf 4
> Arbeitstage"** an — z. B. „ab 16.03.2026: 40,0 Std/Woche auf 4 Arbeitstage" (Singular
> „auf 1 Arbeitstag"; PDF-Kurzform „auf 4 Tage", `_work_days_suffix`). Die Änderung ist
> damit nicht mehr unsichtbar — der Fallstrick liegt jetzt darin, dass die genannte
> **Wochenstundenzahl selbst unverändert bleibt** (weiterhin „40,0"): Wer nur auf diese
> Zahl schaut und den angehängten Halbsatz überliest, übersieht, dass sich das
> **Tagessoll** dabei trotzdem still verschiebt (8 h/Tag → 10 h/Tag), weil
> `Tagessoll = weekly_hours ÷ work_days_per_week` (§3.1). Verlassen Sie sich beim Prüfen
> einer Änderung deshalb **nicht** auf die Wochenstundenzahl allein, sondern lesen Sie den
> vollständigen Änderungstext bzw. die Tagessoll-Vorschau im Dialog („Arbeitszeit
> anpassen…", Zeile „Tagessoll je Wochentag", Mo–Fr alt → neu). Neu speichern lässt sich
> „Gleichmäßig" mit weniger als 5 Arbeitstagen nur noch in den Ausnahmen aus §3.1; der Zusatz
> betrifft damit vor allem den Bestand.

**Rückrechnung bereits gebuchter Abwesenheiten.** `calculation_service.retarget_absence_hours(db, user, start, end)`
zieht die **gespeicherten `hours`** bereits gebuchter `Absence`-Zeilen im Wirkungsbereich
der Änderung auf das neue Tagessoll des jeweiligen Tages nach — sonst widerspräche das
alte `hours` (z. B. ein Krankentag mit 8 h) dem neuen Tagessoll (4 h) im selben
§16-Beleg. Beispiel: Ein Krankentag am 10.03. trug bislang `hours = 8` (altes Tagessoll).
Nach der Änderung auf 20 h/Woche (4 h/Tag) wird er auf `hours = 4` umgestellt.

⚠️ **Ausgelöst wird das nicht vom Datum, sondern von den Buchungen** (Release-Review
1.17.0; bis dahin klemmte jeder Aufrufer das Fenster selbst auf `[effective_from, heute]`
und feuerte nur bei rückwirkendem Datum). `create_absence` hat keinerlei Zukunftssperre:
genehmigte Urlaubsanträge, Betriebsferien und geplante Fortbildungen werden routinemäßig
im Voraus gebucht — mit `hours` = Tagessoll ZUM Buchungszeitpunkt. Das Soll dieser Tage
folgt einer späteren Wochenstunden-Änderung datumsbasiert automatisch, die gespeicherten
Stunden nicht. Bei `SICK`/`TRAINING` ist das ein direkter Saldo-Fehler (dort sind die
`hours` die Ist-Gutschrift), bei `VACATION`/`PAID_LEAVE`/`OTHER` ein in sich
widersprüchlicher §16-Beleg. Und der REGELFALL des Dialogs ist ein Wirkungsdatum in der
ZUKUNFT („ab dem 1.9. arbeitet sie 20 Stunden") — dort griffe ein „nur rückwirkend"-
Trigger nie.

**Der Wirkungsbereich** kommt aus `calculation_service.retarget_window(db, user, effective_from)`
— DIE eine Stelle dafür, die Anlegen, Löschen und Vorschau gemeinsam nutzen:

* **Start** = `effective_from`.
* **Ende** = Tag VOR der nächsten Änderung mit größerem `effective_from` (was danach
  liegt, gehört bereits einem anderen Vertragswert und darf nicht mit umgeschrieben
  werden).
* Gibt es keine spätere Änderung, ist der Bereich offen und wird praktisch auf die
  **späteste bereits gebuchte Abwesenheit** begrenzt, mindestens aber auf heute bzw. auf
  das Wirkungsdatum selbst (damit das Fenster auch ohne Abwesenheiten einen sinnvollen
  Anzeigewert hat).
* `RetargetWindow.has_absences` (= es existiert eine Abwesenheit ≠ `OVERTIME` im Bereich)
  ist der Auslöser. `OVERTIME` bleibt schon bei der Suche außen vor, damit der Trigger
  nicht für Zeilen feuert, die ohnehin nie angefasst würden.

**Betriebsferien an Tagen mit neuem Soll (R-RF-01).** Bekommt ein Schließtag durch die
Änderung (Anlegen oder Löschen) neu ein Soll — zusätzlicher Arbeitstag im Tagesplan, neuer
Block, andere Zykluswoche im Wechsel —, bucht `wh_change_service.run_change` ihn nach der
Rückrechnung nach (`closure_split_service.rebook_closure_days_with_new_target` →
`rebook_freed_closure_days`, gleiche Regeln wie das Anlegen der Schließung, §9.1: ein
Zeiteintrag am Tag gewinnt, keine Buchung über eine andere Abwesenheit, `free`-Sondertage
bleiben frei). Betrachtet wird der Zeitraum ab dem Wirkungsdatum bis zum Tag vor der nächsten
Änderung (bei offenem Ende ohne Begrenzung auf die letzte Abwesenheit), auch vergangene Tage
offener Jahre wie bei R4-B2-01; abgeschlossene Jahre bleiben unverändert (nur Warnung, §11).
Nur Tage, die VORHER nicht gebucht worden wären: ein Schließtag, der schon vorher Soll hatte
und leer ist, wurde bewusst entfernt und bleibt leer (#511). Danach folgt die
#314-Neuaufteilung (§9.4). Die Vorschauen laufen denselben Pfad (ohne Sperre, mit Rollback)
und zeigen so dieselben Zahlen wie das Speichern; die Antwort meldet „Betriebsferien an Tagen
mit neuem Soll nachgebucht: N Schließtage“, das Änderungsprotokoll der Person erhält je Schließung
eine Summenzeile wie beim verschobenen Beschäftigungszeitraum (§9.1; die Vorschauen protokollieren nicht). Das Ergebnis hängt damit nicht mehr davon ab, ob
die Schließung vor oder nach der Arbeitszeit-Änderung eingetragen wurde. **Verliert** ein
Schließtag durch die Änderung sein Soll (R-RF-03, seit 1.29.0), entfällt seine Zeile
(`closure_split_service.remove_closure_days_without_target`, dieselbe Regel wie das
Neuspeichern der Schließung, §9.1): nur bei aktiven Teilnehmenden (Zeilen von Personen, die
nicht mehr teilnehmen oder inaktiv sind, bleiben mit 0 h stehen und bekommen beim Löschen der
Änderung ihre Stunden zurück), nur Tage, die vorher gebucht worden wären, nur offene
Jahre, Summenzeile je Schließung im Änderungsprotokoll der Person, Hinweis „Betriebsferien an
Tagen ohne Soll entfernt: N Schließtage“, die Vorschauen rechnen gleich und schreiben nichts.
Saldo und Urlaub ändern sich dadurch nicht (der Tag kostete ohnehin nichts, §8.4). Schließtage,
die als Überstundenausgleich gebucht sind (§9.4), zieht die Rückrechnung wie Urlaubs-Schließtage
auf das neue Tagessoll (vorher behielten sie die alten Stunden).

Bewusst ausgenommen:

* `OVERTIME` — Freizeitausgleich trägt explizit beantragte Stunden, kein abgeleitetes
  Tagessoll. Ausnahme seit 1.29.0: Schließtage als Überstundenausgleich (`closure_id`, §9.4)
  tragen das Tagessoll und werden mitgezogen (auch `RetargetWindow` berücksichtigt sie).
* `track_hours = False` — dort zählt ausschließlich die Tageszählung.
* Wochenenden und Feiertage — sie werden übersprungen, nicht auf 0 gesetzt.
* Tage ohne Soll (freier Wochentag im Tagesplan, Wochentag ohne Blöcke) — Schließtage
  entfallen (siehe oben), alle übrigen Zeilen bleiben als Beleg stehen und ihre `hours` gehen
  auf 0 (`raw_hours` behält den Buchungswert). Bis 1.28 galt das nur für `SICK`/`TRAINING`;
  Urlaub, bezahlte und unbezahlte Freistellung behielten die Stunden des letzten Vertrags mit
  Soll, und der Wert hing von der Reihenfolge der Änderungen ab (R-RF-03). Saldo und
  Urlaubstage ändert das nicht (ein Tag ohne Soll kostet nichts), nur die Spalte „Urlaub
  (Std)“ der Berichte und den Kalender. Bei `SICK`/`TRAINING` sind die `hours` Ist-Gutschrift:
  dort ist das Nullsetzen saldo-wirksam (kein Soll, keine Gutschrift, §4.2). Bis 1.20.0 blieben sie auf dem alten
  Tagessoll stehen; weil `credit_day_weight` einen Wochentag mit 1,0 wertet, stand dann
  Soll 0 gegen die volle Gutschrift (Krankentag am künftig freien Dienstag, 7,5 h →
  +7:30 h Überstunden), ohne Zeile in der Vorschau und ohne Protokoll. Jetzt erscheint die
  Abwesenheit in der Vorschau und im Protokoll („Krank 7,5 h" → „Krank 0,0 h — …"); das
  Löschen der Änderung zieht sie wieder auf das Tagessoll hoch. Der Saldo des Tages bleibt
  0 (Soll und Gutschrift sinken gleich, keine Verkürzung nach Kriterium c).
  **Bestand:** Zeilen, die schon vor 1.20.0 so gespeichert wurden (Wochentag bereits ohne
  Soll, Krank/Fortbildung mit den alten Stunden), korrigiert das Update nicht von selbst —
  ihre Gutschrift steht bis dahin weiter im Saldo. Weil die Rückrechnung **jede** Zeile im
  Wirkungsbereich an das Tagessoll angleicht, nicht nur die an geänderten Wochentagen, setzt
  die nächste Änderung (Anlegen oder Löschen), deren Wirkungsbereich eine solche Zeile
  umfasst, sie auf 0 — auch wenn sie nur einen anderen Wochentag ändert. Dort sinkt nur die
  Gutschrift, das Soll war schon 0: Liegt der Tag vor dem Stichtag (#313), sinkt der Saldo um
  die alten Stunden, und die Änderung ist eine **Verkürzung** nach Kriterium b (mit
  Schutzpaket; in abgeschlossene Jahre nur mit Hinweis „Jahresabschluss erneut ausführen“). Beispiel: Dienstag frei ab 01.09. (ohne
  Rückrechnung, Krank 15.09. mit 7,5 h), danach ab 07.09. nur Mo 08:00–16:00 → 08:00–15:00 —
  Δ Soll −5:00 h, Δ angerechnet −7:30 h, Überstundenkonto −2:30 h statt +5:00 h. Der Standard
  „Ab heute" lässt eine vergangene Zeile stehen (der Wirkungsbereich beginnt danach). Eine
  einmalige Bereinigung des Bestands beim Update gibt es nicht. Weder das Nullsetzen noch die
  Bestandsregel erreicht Alt-Zeilen ohne Halbtags-Information (übernächster Punkt): Die
  Rückrechnung überspringt sie vorher.
* Tage außerhalb des Beschäftigungsfensters (#193).
* Alt-Zeilen ohne Halbtags-Information (`half_day IS NULL`, gebucht vor #205 = 1.10.0; über
  einen genehmigten Änderungsantrag entstanden sie noch bis 1.16.0) — für sie
  zählen `get_vacation_account`/`absence_days` die Tage stundenbasiert (`hours ÷ Tagessoll`),
  ein Umschreiben der Stunden würde also den Tage-Verbrauch verschieben und die einzige
  verbliebene Spur des Halbtags löschen. Sie werden **nie** angepasst, auch nicht auf 0 an
  einem Tag ohne Soll: Ein Kranken- oder Fortbildungstag dieser Art an einem frei gewordenen
  Wochentag behält seine Stunden und damit die Gutschrift (`credit_day_weight` 1,0 — Soll 0,
  Krank 7,5 h → +7:30 h), ohne Zeile in der Vorschau und ohne Protokoll, bei der Änderung,
  die den Wochentag frei macht, wie bei jeder späteren. Ein Nullsetzen allein für Krank und
  Fortbildung ließe sich beim Löschen der Änderung nicht umkehren — die Zeile bliebe auf 0
  stehen (Soll wieder voll, Gutschrift 0, Phantom-Defizit), und den alten Wert kennt nur
  `raw_hours`, das in keine Berechnung einfließt. Solche Zeilen stammen aus der Zeit vor dem
  Update auf 1.10.0 bzw. 1.16.0 — eine Änderung erreicht sie in aller Regel nur weit
  rückwirkend. Bei Bedarf korrigiert die Verwaltung die Zeile von Hand, indem sie die
  Abwesenheit löscht: An einem Tag ohne Soll zählt sie ohnehin nicht als Abwesenheitstag
  (`absence_days`), neu buchen lässt sie sich dort nicht.
  **Migration 077** setzt `half_day = false` für Alt-Zeilen, deren `hours` genau dem
  Tagessoll laut Snapshot des Datums entsprechen (Toleranz 0,005 h): ganztägige Typen ohne
  Uhrzeit (nicht Überstundenausgleich), Werktag mit Stundenzählung und Tagessoll > 0, je
  Mandant ohne 24./31.12. und ohne verkürzte Tage. Das ist streng ergebnis-neutral — NULL
  wirkt in Soll-Minderung, fester Monats-Deckung und Anwesenheits-Soll wie `false`, und die
  Legacy-Formel ergibt dort 1,0 —, der Verbrauch bleibt danach aber bei späteren
  Arbeitszeit-Änderungen stehen, und die Rückrechnung zieht die Stunden mit. **Halbe Tage
  werden nicht nachgetragen** (`true` halbierte das Soll des Tages, statt es ganz abzuziehen —
  rückwirkend auch Saldo und abgeschlossene Jahre; 1.8.0 buchte Halbtage ohne Kennzeichen, und
  ein voller Tag unter einem später verdoppelten Tagessoll sähe gleich aus). Sie und alle
  übrigen Alt-Zeilen bleiben NULL und folgen weiter dieser Regel.

`half_day` halbiert die Umrechnung. Der **#146/#394-Sondertagsfaktor (24./31.12.) wird hier
bewusst NICHT angewandt**: die Rückrechnung schreibt das **ungewichtete** Tagessoll des Tages
— genau wie die menschlichen Buchungspfade (`absences.create_absence`,
`admin_change_requests`). `Absence.hours` trägt in dieser Anwendung durchgängig das volle
Tagessoll; der Faktor lebt auf der **Leseseite**: `_day_soll_contribution` fürs Soll (§5),
`credit_day_weight` fürs Ist (§4.2) und `half_special_day_weight` für die Urlaubs*tage* (§8.2).

> **Korrigiert in 1.18.1.** Bis dahin multiplizierte die Rückrechnung den Faktor in den
> gespeicherten Wert hinein. Solange die Leseseite ihn nicht anwandte, war das zufällig
> richtig; seit `credit_day_weight` zählte er **doppelt**: ein als halber Feiertag
> konfigurierter 24.12. mit Krankmeldung stand nach jedem Rückrechnungslauf mit 2,00 h Soll
> gegen 1,00 h Gutschrift — ein stilles Defizit von 1,00 h an einem Tag, der nach § 3 EntgFG
> saldo-neutral sein muss. Verschärfend wich der gespeicherte Wert am Sondertag dadurch
> **immer** vom neu berechneten ab, sodass die Gleichheitsprüfung bei **jedem** Lauf ansprang
> — die Rückrechnung war an diesen Tagen nicht idempotent.

**Ausnahme Betriebsferien (seit 1.22.0).** Zeilen mit `closure_id` bucht
`company_closures._create_closure_absences` an einem `half_day`-Sondertag bzw. verkürzten Tag
mit `special_days_service.special_day_target(...)` (0,5 × Tagessoll bzw. `min(Tagessoll, X)`,
`half_day=False`, Verbrauch 0,5 Tag). Die Rückrechnung zieht diese Zeilen auf denselben Wert —
bis 1.21.1 setzte sie sie auf das ungewichtete Tagessoll (4 h → 8 h), was Urlaubstage und Saldo
nicht berührte, aber die Stundenangaben der Exporte und des klassischen Jahresberichts verfälschte
und beim Neuspeichern der Schließung wieder umkippte. Direktbuchungen bleiben beim ungewichteten
Tagessoll. Ist der Tag inzwischen `free`, ergibt das 0. Bleiben am Schließtag Zeiteinträge stehen,
klemmt die F1-Regel die Zeile auf den nicht gearbeiteten Rest des **verkürzten** Tagessolls
(Gewicht 1, der Faktor steckt schon im Wert): halber 24.12. mit 1 h Arbeit → 3 h.

**Misch-Tage (F1-Klemmung, seit 1.20.0).** Bleiben an einem Abwesenheitstag geschlossene
Zeiteinträge stehen, setzt die Rückrechnung `hours` nicht auf das volle Tagessoll, sondern auf den
nicht gearbeiteten Rest — dieselbe Regel wie beim Buchen (`calculation_service.f1_clamp_hours`, auch
von `absences.create_absence` genutzt), in Gutschrifts-Einheiten über `credit_day_weight` (w):

```
hours = max( 0 , min( Tagessoll (bzw. ½ bei half_day) , (Tagessoll × w − Σ net_hours des Tages) ÷ w ) )
```

Bei w = 0 (freier Sondertag) bleibt `hours` ungeklemmt. Σ `net_hours` ist der Stand **nach** der
Neukappung (TZ-G). Das gilt auch an unveränderten Wochentagen und bei reinen
Wochenstunden-Änderungen; Zeilen, die vor 1.18.0 ungeklemmt gebucht wurden, werden dabei mit
angeglichen (Tagessoll 8 h, Krank + 4 h Arbeit, gebucht mit 8 h → 4 h).
Senkt das eine Gutschrift (SICK/TRAINING) stärker als das Tagessoll des Tages, ist die Änderung
eine Verkürzung (TZ-G, Kriterium c); sinkt sie nur mit dem Soll, bleibt der Tag saldo-neutral.

Dieselbe Klemmung gilt an den beiden Einzel-Schreibpfaden, die eine Seite eines Misch-Tags
ändern: **Anerkennen** hebt das Netto auf die gestempelte Zeit (`reapply_f1_for_day`, die
Rückrechnung für genau diesen Tag), und die Genehmigung eines **Abwesenheits-Antrags UPDATE**, der
Tag und Typ behält, bucht wie die Direktbuchung nur den Rest (`f1_clamp_for_day`; die Einträge
des Tages bleiben dort stehen; solche Anträge entstehen nur über die API — die Oberfläche stellt
Abwesenheits-Anträge nur zum Anlegen). Vorher blieb beim Anerkennen die gegen das gekappte Netto
geklemmte Gutschrift stehen (Tagessoll 8 h, Krank ab 10:30 nach 06:30–10:30, gekappt 2,75 h →
Gutschrift 5,25 h; nach dem Anerkennen 4 h Arbeit + 5,25 h = +1,25 h, in umgekehrter Reihenfolge
±0), und die Antrags-Genehmigung setzte das volle Tagessoll — die nächste Arbeitszeit-Änderung
über den Tag hätte das als Verkürzung (c) zurückgenommen (Schutzpaket, im abgeschlossenen Jahr mit Hinweis).

**Jede andere Änderung der Arbeits-Seite eines Misch-Tags (nach 1.28.2):** Anlegen, Bearbeiten
(bei einem Datumswechsel alter und neuer Tag) und Löschen eines Zeiteintrags durch die Person oder
die Verwaltung, Ausstempeln, automatisches Schließen, die Genehmigung eines Änderungsantrags zu
einem Zeiteintrag und der XLS-Import klemmen die Abwesenheit des Tages danach neu
(`mixed_day_service.reclamp_days` → `reapply_f1_for_day`, dieselbe Regel in beide Richtungen):
wird der Eintrag kürzer oder gelöscht, steigt die Gutschrift wieder bis zum Tagessoll (bzw. ½ bei
`half_day`), wird er länger oder kommt einer hinzu, sinkt sie. Je angeglichener Abwesenheit eine
Protokollzeile unter der Quelle des Schreibwegs („… — an die geänderte Arbeitszeit des Tages
angeglichen“). Bis 1.28.2 blieb die alte Gutschrift stehen: Tagessoll 8 h, Eintrag 08–14 Uhr,
Krank mit Gutschrift 2 h, Ende auf 09:00 korrigiert → Tagessaldo −5 h. Bestehende Tage ändern
sich erst, wenn ein Eintrag des Tages erneut gespeichert wird.

**Die Abwesenheits-TAGE ändern sich durch die Rückrechnung nie** —
Urlaub (und jede tagebasierte Zählung) hängt an `absence_days`/`get_vacation_account`,
nicht an `hours` (§3 BUrlG, Tagesprinzip, s. o.).

Berührt das Fenster ein bereits abgeschlossenes Jahr (`YearCarryover` existiert für das
Folgejahr), wird **nicht** automatisch neu gerechnet — nur eine Warnung zurückgegeben
(`stale_year_closing_warning`, Fix #5). Löschen einer `WorkingHoursChange` rechnet
dasselbe Fenster mit dem dann gültigen Wert zurück (derselbe Helper, jetzt gegen den
vorherigen Wert) und **meldet denselben Jahresabschluss-Hinweis** — mit Warnung `200` +
`{"warning": …}`, ohne Warnung `204` (Muster von `delete_closure` /
`cancel_vacation_request_as_admin`). Mitarbeitende mit individuellem Tagesplan sind seit
#431 **nicht mehr** vom Zurückrechnen ausgenommen: ihr Tagessoll kommt jetzt ebenfalls aus
der Historien-Zeile (`get_schedule_for_date`), eine `WorkingHoursChange` setzt und
verschiebt es also genauso wie bei gleichmäßiger Verteilung. Ändert eine Änderung nur
einen einzelnen Wochentag (z. B. nur den Mittwochswert), überspringt die
Gleichheitsprüfung in `retarget_absence_hours` die übrigen Wochentage von selbst — es
braucht dafür keinen eigenen Wochentagsfilter, nur Mittwochs-Abwesenheiten im Fenster
werden umgerechnet. Die **früheste** Änderung eines Mitarbeiters lässt sich nicht löschen,
solange spätere existieren — sie ist die einzige Stelle, an der der davor gültige Wert
noch steht; ohne sie hätte `retarget_absence_hours` beim Löschen einer späteren Änderung
keinen validen Rückfallwert mehr zum Zurückrechnen.

⚠️ `user.weekly_hours` ist zugleich der aktuelle Vertragswert **und** der Rückfallwert für
alle Tage *vor* der ersten erfassten Änderung — das Feld ist beim Bearbeiten aber nicht
mehr direkt änderbar: `PUT /admin/users/{id}` lehnt `weekly_hours` im Payload mit 400 ab.
Der einzige Schreibweg ist `POST .../working-hours-changes` mit `effective_from` (s. o.);
`POST /admin/users` (Anlegen) darf `weekly_hours` weiterhin setzen — dort gibt es noch
keine Historie, der Startwert muss direkt gesetzt werden können.

Seit #431 gilt dieselbe Sperre für **alle acht** historisierten Felder, ohne Ausnahme:
`weekly_hours`, `use_daily_schedule`, `work_days_per_week` und `hours_monday … hours_friday`.
`PUT /admin/users/{id}` lehnt den Request mit 400 ab, sobald **eines** dieser Felder im
Payload steckt. Bis 1.17.0 lehnte der Stundenverlauf-Endpoint eine Zeile für Mitarbeitende
mit individuellem Tagesplan ab (`use_daily_schedule = true`) — für sie gab es also gar
keine Historie, und die PUT-Sperre machte deshalb eine Ausnahme: `weekly_hours` blieb bei
ihnen direkt editierbar, weil es keinen anderen Schreibweg gab. Seit #431 nimmt der
Stundenverlauf-Endpoint auch ihre Änderungen an (vollständiger Vertrags-Snapshot statt
Einzelfeld), also entfällt die Ausnahme ersatzlos — Tagesplan-Mitarbeitende ändern ihren
Modus, ihre Tageswerte, ihre Arbeitstage und ihre Wochenstunden jetzt genauso über
„Arbeitszeit anpassen…" mit Wirkungsdatum wie alle anderen. Seit 1.20.0 läuft vor dieser
Abwesenheits-Rückrechnung die Neukappung der Zeiteinträge (TZ-G), und eine rückwirkende Änderung,
die das Überstundenkonto senkt, braucht Grund und Bestätigung. Als neuntes Feld lehnt
`PUT /admin/users/{id}` seit 1.20.0 auch `work_blocks` ab; die zehn früheren Fenster-Felder
`scheduled_start_<tag>`/`scheduled_end_<tag>` gibt es nicht mehr (400 „Bitte Seite neu laden: …").

Die automatische **Basis-Zeile** vor der allerersten Änderung (sie friert den bis dahin
gültigen Wert ein) datiert auf das Früheste aus `first_work_day`, der ältesten vorhandenen
Buchung (`TimeEntry`/`Absence`) und dem Vortag der Änderung. `first_work_day` allein
genügt nicht — es ist nullable, und ohne die anderen Kandidaten deckte die Basis-Zeile nur
einen einzigen Tag ab. Ohne `first_work_day` reicht sie zusätzlich bis zum 01.01. des
frühesten Jahrs aus ältestem Eintrag, ältester Abwesenheit und frühestem Jahresübertrag
sowie bis zum Monatsersten des Wirkungsdatums: Dort beginnen das Überstundenkonto (01.01.
des Übertragsjahrs bzw. Monatserster des ältesten Eintrags), der Jahressaldo (01.01.) und
der erste Monat der Saldo-Prüfung einer Änderung.

Dieselbe Regel gilt, wenn schon Verlaufszeilen existieren: Liegt die älteste Zeile (bzw.
die neue, wenn sie früher liegt) nach diesem Beginn, legt das Speichern eine **Lückenzeile**
mit dem bisher aufgelösten Vertrag davor (gleicher Hinweistext wie die Basis-Zeile). Tage
ohne Verlaufszeile lösen über die User-Zeile auf; die spiegelt nach dem Speichern die
gültige Verlaufszeile — ohne Basis- bzw. Lückenzeile verschob sich ihr Soll (Konto,
Jahressaldo, Urlaubsverbrauch), ohne dass Vorschau, Schutzpaket oder Protokoll es sahen.
Basis- und Lückenzeile ändern keine Rechnung, sie halten sie nur fest. Dasselbe gilt, wenn
`first_work_day` vor die älteste Verlaufszeile vorverlegt wird (`PUT /api/admin/users/{id}`,
R4-B1-01): eine Zeile ab dem neuen Beginn hält den Vertrag am bisherigen Beginn fest
(`get_schedule_for_date(bisheriger Beginn)`, bisheriger Beginn = frühester von altem Eintritt,
ältestem Zeiteintrag und ältester Abwesenheit; samt Wechsel und Arbeitszeit-Blöcken) — sonst
rechneten die neuen Tage mit dem heutigen Vertrag. Nicht die älteste Zeile selbst: das ist oft
die automatisch angelegte Ausgangszeile am Vortag der ersten Änderung mit den Werten der
Anlage, die am bisherigen Beginn nie galten (R5-B1-01). Die User-Zeile
spiegelt die gültige Verlaufszeile erst nach Prüfung und Protokoll (Spec 9.3 Schritt 10),
damit Vorschau und Speichern denselben Zustand bewerten.

### TZ-F: Rückwirkende Tagesplan-Änderung (#431)

MA mit individuellem Tagesplan **Mo 8 h · Di 8 h · Mi 8 h · Do 0 · Fr 0** (24 h auf
3 Arbeitstage) hat am Mittwoch, den 04.03.2026, einen ganzen Krankheitstag gebucht
(`hours = 8,00`, Tagessoll an dem Tag zum Buchungszeitpunkt).

Am 15.03.2026 ändert die Praxis **nur den Mittwochswert** auf 4 h (Mo/Di bleiben 8 h,
Do/Fr bleiben 0):

```
Alter Tagesplan (bis 14.03.2026): Mo 8 / Di 8 / Mi 8 / Do 0 / Fr 0 = 24,0 h/Woche
Neuer Tagesplan (ab 15.03.2026):  Mo 8 / Di 8 / Mi 4 / Do 0 / Fr 0 = 20,0 h/Woche
```

Weil der Krankentag am 04.03.2026 **vor** dem Wirkungsdatum liegt, bleibt sein Tagessoll
bei 8 h — die Änderung wirkt hier nicht (das Fenster beginnt am 15.03.2026). Ein zweiter
Krankheitstag am **18.03.2026** (ebenfalls Mittwoch, im Wirkungsbereich) trug bislang
ebenfalls `hours = 8,00`. Nach der Änderung wird **nur er** auf `hours = 4,00`
umgerechnet — ein Montags- oder Dienstags-Krankheitstag im selben Fenster bliebe
unangetastet, weil sich deren Tagessoll (8 h) nicht geändert hat. `retarget_absence_hours`
prüft pro gebuchtem Tag, ob sich **sein** historisch aufgelöstes Tagessoll geändert hat —
ein eigener Wochentagsfilter ist dafür nicht nötig, die bestehende Gleichheitsprüfung
überspringt unveränderte Tage von selbst. Genau genommen vergleicht sie die gespeicherten
Stunden mit dem neuen Tagessoll; bei stimmigem Bestand ist das dasselbe. Weicht eine Zeile
schon vorher ab (Krank/Fortbildung mit alten Stunden an einem Wochentag ohne Soll, siehe
TZ-E „Bestand"), wird sie auch an einem unveränderten Wochentag angeglichen — außer einer
Alt-Zeile ohne Halbtags-Information (TZ-E), die bleibt immer stehen.

> ⚠️ **Fallstrick — eine Arbeitstage-Verschiebung ändert den Urlaubsverbrauch, nicht immer
> das Tagessoll.** Verschiebt eine Änderung Stunden von einem Wochentag auf einen anderen,
> ohne die Wochensumme zu ändern (z. B. Mo 8 / Di 8 / Mi 8 / Do 0 / Fr 0 → Mo 8 / Di 8 /
> Mi 0 / Do 8 / Fr 0, weiterhin 24 h auf 3 Arbeitstage), bleibt das Tagessoll von Montag
> und Dienstag unverändert. War am (jetzt wegfallenden) Mittwoch bereits ein ganzer
> Urlaubstag gebucht, zählt dieser Tag rückwirkend **nicht mehr als Urlaubsverbrauch** —
> sein Tagessoll ist ab dem Wirkungsdatum 0, und `absence_days`/`get_vacation_account`
> zählen nur Tage mit Tagessoll > 0 (§14 TZ-B/TZ-C). Die Urlaubszeile bleibt als Beleg
> stehen, ihre `hours` gehen auf 0 (seit 1.29.0, R-RF-03; `raw_hours` behält den
> Buchungswert; bis 1.28 blieb der alte Wert stehen). Genau das zeigt die
> „Urlaub {Jahr}: bisher/neu"-Zeile der Vorschau vor dem Speichern. Ein Kranken- oder
> Fortbildungstag am wegfallenden Mittwoch wird ebenso auf `hours = 0` gesetzt (seit
> 1.20.0, siehe „Bewusst ausgenommen" in TZ-E): seine Stunden sind Ist-Gutschrift, und ohne
> Soll gibt es nichts auszugleichen. Ein Schließtag am wegfallenden Mittwoch entfällt ganz
> (TZ-E, R-RF-03).

### TZ-G: Rückwirkende Änderung der Arbeitszeit-Blöcke (ab 1.20.0)

Heute ist Do 08.10.2026. Anna arbeitet seit 01.03.2026 mit Blöcken Mo 08:00–12:00 + 15:00–18:00,
Di 08:00–12:00, Do 08:00–12:00 (Pausen 0, Wochensoll 15,0 h); Puffer 15 Min. Im Wirkungsbereich ab
01.09. liegen fünf Montage: 07.09. (Urlaub), 14.09., 21.09., 28.09. (Nachmittag anerkannt), 05.10.;
gestempelt jeweils 08:00–12:00 und 15:00–18:00.

**Fall 1 — Verkürzung:** Mo 15:00–18:00 wird rückwirkend ab 01.09. auf 15:00–17:00 gekürzt
(Tagessoll Mo 7:00 → 6:00 h).

```
Nachmittag je Montag: 15:00–18:00 gegen Hülle bis 17:15 → 15:00–17:15, −0:45 h
3 Montage (14.09., 21.09., 05.10.)  → angerechnet −2:15 h   (28.09. anerkannt → übersprungen)
4 Montage × Tagessoll −1:00 h       → Soll −4:00 h          (07.09.: Urlaub zieht mit, saldo-neutral)
Überstunden +12:30 h → +14:15 h     → Δ +1:45 h
```

Drei Einträge verlieren angerechnete Zeit → **Verkürzung** (Kriterium a), obwohl der Saldo steigt.
`earliest_lossless_date` ist heute (letzter verlierender Eintrag 05.10., der heutige Donnerstag ist
kein geänderter Wochentag); Standard ist also „Ab heute (08.10.2026) wirksam – vergangene Einträge
bleiben unverändert", rückwirkend („Rückwirkend ab 01.09.2026 mit Neuberechnung") nur mit Grund,
Begründung und Bestätigung. Ohne Grund antwortet der Server mit 400: „Rückwirkende Verkürzung
(3 Einträge verlieren angerechnete Zeit): Bitte Grund, Begründung und die Bestätigung zum
Vergütungsrisiko angeben – oder die Änderung ab dem 08.10.2026 wirksam werden lassen."

**Fall 2 — Verlängerung:** Abwandlung der Ausgangslage: angenommen, am 21.09. wurde bis 18:30
gestempelt (gespeichert 18:15, Rohstempel 18:30) und der Nachmittag vom 14.09. trägt das Ende 18:15
ohne Rohstempel (etwa auf einer Installation vor 1.19.1 bearbeitet). Mo 15:00–18:00 → 15:00–19:00
**und** Pause Mo 0 → 60 Min (Tagessoll bleibt 7:00 h). Der 21.09. wird 18:15 → 18:30, +0:15 h;
der 14.09. ist „nicht erweiterbar" und bleibt bei 18:15 (Vorschau: „1 Eintrag ohne Rohstempel –
nicht erweiterbar (14.09.2026, Ende 18:15)"). Soll ±0, angerechnet +0:15 h, Überstunden +0:15 h →
keine Verkürzung, der Bestätigungshaken genügt.

**Fall 3 — rückwirkende Soll-Erhöhung:** wie Fall 2, aber Pause bleibt 0 (Tagessoll Mo 7:00 → 8:00 h):
angerechnet +0:15 h, Soll +4:00 h, Überstunden −3:45 h. Kein Eintrag verliert, aber das
Überstundenkonto sinkt → **Verkürzung** (Kriterium b); ohne Grund lehnt der Server die rückwirkende
Variante mit 400 ab („Rückwirkende Verkürzung (Überstundenkonto −3:45 h): …"). Ab heute gespeichert
ist dieselbe Änderung verlustfrei.

**Klassifikation** (`wh_change_service.run_change`, nach Neukappung **und** `retarget_absence_hours`):
- (a) ein Eintrag verliert angerechnete Zeit (beim heute offenen Eintrag: für irgendein mögliches Ende);
- (b) `saldo_delta_hours` < 0 — Σ (Ist − Soll) nachher minus vorher über die Monate des
  Wirkungsbereichs bis zum Saldo-Stichtag (#313, §7.4), ohne Jahresüberträge, über
  `get_monthly_target`/`get_monthly_actual`; zusätzlich `open_day_saldo_delta_hours` < 0 für den
  heute offenen Tag (z. B. das Tagessoll von heute steigt, während die Person eingestempelt ist);
- (c) die F1-Klemmung in `retarget_absence_hours` senkt eine Abwesenheits-Gutschrift stärker als
  das Tagessoll des Tages.

`earliest_lossless_date = max(heute, letzter verlierender Eintrag + 1, letzte gesenkte Gutschrift + 1, H)`
mit H = morgen, wenn der heutige Tag schon Saldo verliert; liegt es am oder nach der nächsten Änderung,
gibt es keinen verlustfreien Standard („… nur rückwirkend mit Begründung oder abbrechen."). Eine
rückwirkende Verkürzung in ein abgeschlossenes Jahr (`YearCarryover` für das Folgejahr mit
`source='year_closing'`; von Hand eingetragene Überträge zählen seit 1.21.1 nicht) ist seit 1.21.1
**nicht mehr gesperrt**: Sie braucht wie jede rückwirkende Verkürzung Grund und Haken, die Sammelzeile
protokolliert beides, und die Antwort trägt die Warnung „Jahresabschluss … bereits erfolgt — Carryover …
ist nun veraltet, bitte Jahresabschluss erneut ausführen." Neu berechnet wird der Übertrag nie
automatisch (bis 1.21.0: 400, auch mit Grund).

Dieselben Kriterien gelten beim **Löschen** einer Verlaufszeile (in der Oberfläche nur die jüngste);
es rechnet Einträge und Abwesenheiten symmetrisch zurück. Verkürzt es, ist neben „Rückwirkend
löschen mit Neuberechnung" (Schutzpaket) die verlustfreie Variante „Ab ‹Datum› auf den vorherigen
Stand zurücksetzen": statt des Löschens eine neue Zeile ab ‹Datum› mit dem Vertrag vor dieser
Änderung; die Änderung selbst bleibt im Verlauf stehen (Sammelzeile „… · Rücksetzung der
Änderung ab 01.09.2026 · …"). Liegt inzwischen eine weitere Zeile dazwischen, lehnt der Server die
Rücksetzung mit 409 ab („Der vorherige Stand hat sich inzwischen geändert – bitte die Vorschau neu
laden.").

**Protokoll** (`reclamp_audit.summary_note`, Fall 1 rückwirkend gespeichert):

```
Arbeitszeit-Änderung ab 01.09.2026: 3 Einträge neu berechnet, Δ -135 Min, Saldo Δ +105 Min, 1 übersprungen (1 anerkannt) · Puffer 15 Min · Verkürzung · Grund: [Erfassungsfehler korrigiert] Mo-Nachmittagsblock war seit 01.09. mit 18:00 statt 17:00 hinterlegt · Vertrag: Mo 08:00–12:00+15:00–18:00 / Di 08:00–12:00 / Do 08:00–12:00 → Mo 08:00–12:00+15:00–17:00 / Di 08:00–12:00 / Do 08:00–12:00
```

Dazu je neu gekapptem Eintrag eine Zeile `source = "wh_reclamp"` mit alten und neuen Zeiten
(`old_note` „angerechnet 3:00 h", `new_note` „angerechnet 2:15 h, nicht angerechnet 0:45 h —
Arbeitszeit-Änderung ab 01.09.2026 · Grund: …", Text aus `work_window_service.credit_summary_text`)
und für die nachgezogene Urlaubszeile vom 07.09. die `wh_change`-Zeilen: eine Sammelzeile ohne
Datum („Arbeitszeit-Änderung zum 2026-09-01: 1 Abwesenheit(en) im Zeitraum … auf neues Tagessoll
nachgezogen") und eine Zeile je Abwesenheit („Urlaub 7,0 h" → „Urlaub 6,0 h — Arbeitszeit-Änderung
ab 01.09.2026"). Das Grund-Präfix im Protokoll ist das Kürzel `[Erfassungsfehler korrigiert]`
bzw. `[Einvernehmlich vereinbart]`/`[Sonstiges]`; Oberfläche und Dashboard-Hinweis zeigen die
Beschriftung aus `reclamp_audit.REASON_TYPES`.

---

## 15. Worked Example – Minijob (MiLoG-Fixmodus)

MJ-Profil: `track_hours = true`, `use_daily_schedule = true` mit `hours_monday = 5` (alle
übrigen Wochentage `0`, der MA arbeitet nur montags), `milog_working_time_account = true`,
`agreed_monthly_hours = 40`, `use_fixed_monthly_target = true`. Das Monats-Soll ist damit
**immer 40,00 h**, unabhängig davon, wie viele Montage der Kalendermonat hat oder wie die
geplante Stunde tatsächlich genutzt wird.

### 15.1 Feiertag auf einem geplanten Tag → Gutschrift, Soll bleibt

Ein gesetzlicher Feiertag fällt in diesem Monat auf einen geplanten Montag (`hours_monday =
5`). Der MA hat an den übrigen Montagen 33,00 h real erfasst:

```
Monats-Soll (fest)        = 40,00 h                          (agreed_monthly_hours, unverändert)

Feiertag auf geplantem Montag (5,00 h)
  → Ist-Gutschrift        = +5,00 h                          (fixed_month_credit)

Monats-Ist  = Σ Zeiteinträge (33,00 h) + Feiertags-Gutschrift (5,00 h) = 38,00 h
Monatssaldo = 38,00 − 40,00 h                                 = −2,00 h
```

Das feste Soll (40,00 h) ändert sich durch den Feiertag **nicht** — nur das Ist bekommt die
geplanten Stunden gutgeschrieben, statt an diesem Tag 0 h zu zählen.

### 15.2 Unbezahlter Fehltag → Soll-Minderung

An einem anderen geplanten Montag (`hours_monday = 5`) bucht der MA einen unbezahlten
Fehltag (`OTHER`, z. B. „Kind krank", §6.1). An den restlichen geplanten Montagen erfasst er
35,00 h:

```
Monats-Soll (fest)        = 40,00 h
OTHER an geplantem Montag (5,00 h) mindert das Soll:
  Monats-Soll             = 40,00 − 5,00 h                    = 35,00 h    (fixed_month_unpaid_reduction)

Monats-Ist  = Σ Zeiteinträge (35,00 h)                        = 35,00 h    (kein Gutschriftstag, da unbezahlt)
Monatssaldo = 35,00 − 35,00 h                                 = 0,00 h     (saldo-neutral)
```

Der unbezahlte Fehltag verschwindet damit korrekt sowohl aus dem Soll als auch aus dem Ist —
das Konto bleibt neutral, aber der Lohn wird für diesen Tag gekürzt (Reporting, keine
Lohndaten in PraxisZeit).

---

## 16. Feiertage

Zusammenfassung mit Verweisen; die Regeln stehen an den genannten Stellen.

- **Wirkung:** Ein gesetzlicher oder eigener Feiertag (mandantenweit, `public_holidays`) hat
  Tagessoll 0 (§3.4, §5), Krank/Fortbildung schreiben dort nichts gut (`credit_day_weight` = 0,
  §4.2), Urlaub kostet dort keinen Tag (`vacation_day_weight` = 0, §8.2). Im festen Monats-Soll
  schreibt ein Feiertag auf einem geplanten Tag die Planstunden dem Ist gut (§10.5).
- **Nachtrag früherer Jahre (seit 1.29.0):** Beim Start und täglich um 03:05 (on-prem) legt
  PraxisZeit die gesetzlichen Feiertage für das laufende und das nächste Jahr und für jedes Jahr mit
  Daten an, das noch keine hat; abgeschlossene Jahre nur mit Protokollhinweis (§11). Danach die
  #314-Neuaufteilung der nachgetragenen offenen Jahre; Schließtage werden dabei nicht neu gebucht
  (§9.3).
- **Feiertag im Urlaub:** Liegt eine Urlaubszeile auf einem Tag, der erst nach der Buchung Feiertag
  wurde (eigener Feiertag, Bundesland-Wechsel, Nachtrag), bleibt sie stehen und kostet 0 Tage (§8.2).
  Fällt umgekehrt ein Feiertag mitten in einer Abwesenheit weg, bucht PraxisZeit dort nicht nach,
  sondern nennt Person und Datum im Hinweis der Antwort (§8.2, `holiday_gap_service`).
- **Feiertagsänderung und Betriebsferien:** Eigenen Feiertag anlegen, verschieben, löschen und der
  Bundesland-Wechsel buchen die Schließtage an den betroffenen Daten neu (Feiertag weggefallen →
  Schließtag gebucht, neuer Feiertag → Buchung entfällt) und lösen die #314-Neuaufteilung jedes
  betroffenen offenen Jahres aus (§9.3, §9.4). Abgeschlossene Jahre: nur Hinweis auf den veralteten
  Übertrag (§11).
- **Bundesland-Wechsel:** erzeugt die Feiertage aller Jahre mit Daten neu, auch abgeschlossener
  (mit Hinweis), eigene Feiertage bleiben (`holiday_service.resync_state`, §11).

## 17. Misch-Tage (Abwesenheit und Arbeit am selben Tag)

Ein **Misch-Tag** hat eine Abwesenheit und einen stehen gebliebenen Zeiteintrag (z. B. Abwesenheit
mit `keep_time_entries` gebucht, oder Arbeit vor einer Krankmeldung). Es gilt die **F1-Regel**:

- **Soll-mindernde ganztägige Abwesenheit** (Urlaub, bezahlt/unbezahlt frei): Rest-Soll
  `min(Tagessoll, gearbeitet)` — die Arbeit erzeugt keine Phantom-Überstunde (§5). Bei einem
  **Halbtag** bleibt das Soll ½ × Tagessoll, unabhängig von der Arbeit (§5).
- **Krank/Fortbildung:** die Gutschrift deckt nur den nicht gearbeiteten Rest des Tagessolls
  (bzw. ½ bei `half_day`), in Gutschrifts-Einheiten (`calculation_service.f1_clamp_hours`,
  Formel in TZ-E „Misch-Tage (F1-Klemmung)“).
- **Wer klemmt:** das Buchen (`create_absence`), die Rückrechnung einer Arbeitszeit-Änderung
  (`retarget_absence_hours`), Anerkennen und Antrags-Genehmigung (TZ-E), und seit 1.29.0 jeder
  Schreibweg eines Zeiteintrags danach (`mixed_day_service.reclamp_days`, mit Protokollzeile; TZ-E
  „Jede andere Änderung der Arbeits-Seite eines Misch-Tags“). Beispiel: Tagessoll 8 h, Eintrag
  08–14 Uhr, Krank 2 h; Ende auf 09:00 korrigiert → Krank 7 h.
- **Festes Monats-Soll:** dort füllt ein Zeiteintrag den nicht gedeckten Teil eines bezahlten
  Fehltags zuerst auf (§10.5).
- Die Abwesenheits-**Tage** (Urlaubsverbrauch) ändern sich durch die Klemmung nie (§8.2).

## 18. Beginn des Überstundenkontos

- **Mit Übertrag:** Das Konto beginnt mit dem Überstunden-Übertrag des jüngsten `YearCarryover`
  (Jahr ≤ Berechnungsjahr) und summiert die Monatssalden ab Januar **des Jahres dieses Übertrags** bis
  zum Zielmonat — nicht ab Januar des laufenden Jahres, wenn der Übertrag älter ist (§7.2, §11).
- **Ohne Übertrag:** Start am 1. des Monats des **ersten Zeiteintrags**, Startwert 0 — auch wenn
  ein Erster Arbeitstag gesetzt ist (§7.2, §12.3). Ohne Übertrag und ohne Zeiteintrag ist das Konto 0.
- **Abweichung zu JTD und Monatssaldo:** Diese rechnen ab 1. Januar bzw. ab `first_work_day`;
  liegen davor Monate mit Soll ohne Eintrag, unterscheiden sich Konto und JTD (§12.3). Soll das
  Konto diese Zeit enthalten, einen Überstunden-Übertrag für das Jahr eintragen.
- **Nie Stundenzählung:** Konto und JTD sind 0, auch mit Übertrag (§12.1).
- **Stichtag:** Live-Anzeigen rechnen bis zum Saldo-Stichtag (§7.4), Exporte und Jahresabschluss
  den vollen Zeitraum.

---

## Quellen im Code

| Funktion | Datei |
|---|---|
| `get_schedule_for_date` (Vertrags-Snapshot, #431), `get_weekly_hours_for_date`, `get_daily_target(_for_date)` | `services/calculation_service.py` |
| `retarget_window`, `retarget_absence_hours` (Rückrechnung gebuchter Abwesenheiten, #415/#431) | `services/calculation_service.py` |
| `get_range_target`/`_actual`, `get_monthly_target` / `_actual` / `_balance` | `services/calculation_service.py` |
| `get_soll_cutoff_date` (#313 Saldo-Stichtag) | `services/calculation_service.py` |
| `get_overtime_account`, `get_overtime_history[_detailed]`, `get_ytd_summary` | `services/calculation_service.py` |
| `get_vacation_account`, `absence_days`, `half_special_day_weight` (#394) | `services/calculation_service.py` |
| `child_sick_cap`, `child_sick_days_used` (#376) | `services/calculation_service.py` |
| `fixed_monthly_target`, `fixed_month_credit`, `fixed_month_unpaid_reduction` (#377 Baustein 2b) | `services/calculation_service.py` |
| `create_year_closing`, `stale_year_closing_warning` | `services/calculation_service.py` |
| `TimeEntry.net_hours` | `models/time_entry.py` |
| Sondertag-Soll (`special_day_target`, `special_day_mode`, `vacation_deduction_dates_for_year`) | `services/special_days_service.py` |
| Arbeitszeit-Blöcke: `clamp`/`ClampResult`, `clamp_applies`, `grace_for_entry`, `get_scheduled_blocks`, `credit_gaps`, `gap_segments`, `not_credited_minutes`, `presence_minutes`, `credit_summary_text`, Neukappung `reclamp_time_entries` | `services/work_window_service.py` |
| JSON-Form der Blöcke, `derive_targets`, `blocks_text` | `services/work_blocks_service.py` |
| Sammelzeile `summary_note`/`parse_summary_note`, Grundtypen `REASON_TYPES` | `services/reclamp_audit.py` |
| Arbeitszeit-Änderung: Ablauf, Klassifikation Verkürzung, `earliest_lossless_date`, Schutzpaket (`run_change`, `protection_error`) | `services/wh_change_service.py` |
| Anwesenheits-Hinweise `PRESENCE_*`, `BREAK_IN_GAP` | `services/presence_service.py` |
| Berichtstext der Vertragsänderungen: `weekly_hours_segments`, `work_days_changed`, `blocks_changed` | `services/calculation_service.py` |
| Exportspalte „Nicht angerechnet (Min)", Zeilenregel `day_credit_minutes`, `format_weekly_hours_history` | `services/export_service.py` |
| `hours`-Buchung (Tagessoll/Halbtag/OVERTIME) | `routers/absences.py`, `routers/admin_vacations.py` |
| Betriebsferien-CRUD + Buchung (`_create_closure_absences`) | `routers/company_closures.py` |
| Betriebsferien-Split VACATION↔OVERTIME (#314) | `services/closure_split_service.py` |
| Eigene Abwesenheitsgründe, `BEHAVIOR_TO_ABSENCE_TYPE` (#312/#376) | `models/absence.py` |
| Mindestlohn-Konstante (#377) | `core/minimum_wage.py` |
| Minijob-Warnungen `MILOG_ACCOUNT_50` / `MILOG_SETTLEMENT_DUE` / `MILOG_MONTHLY_EXCEEDED` | `services/milog_service.py` |
| `soll_basis`-Umschalter (Admin-Reports) | `routers/reports.py` |
