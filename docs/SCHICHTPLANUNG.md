# Schichtplanung (Issue #305)

Die **Schichtplanung** ist ein optionales Modul, mit dem Admins wöchentliche
Einsatzpläne erstellen: *wer steht wann an welchem Arbeitsplatz*. Sie ist ein
**reines Planungswerkzeug** und **vollständig entkoppelt** von der Zeiterfassung
– sie verändert **keine** Soll-/Ist-Stunden, löst **keine** ArbZG-Prüfungen aus
und berührt **weder Urlaub noch Überstundenkonten**.

> **Standardmäßig deaktiviert.** Das Modul ist nach der Installation **aus** und
> kann **nur von einem Administrator** unter **Einstellungen → Schichtplanung**
> aktiviert werden. Solange es aus ist, sehen weder Admins noch Mitarbeitende
> irgendetwas davon (die API-Endpoints antworten mit 404).

---

## Aktivieren / Deaktivieren

1. Als Administrator anmelden.
2. **Einstellungen → Schichtplanung** öffnen.
3. Schalter **„Schichtplanung aktivieren"** umlegen → **Speichern**.

Danach erscheinen die Menüpunkte **Schichtplanung** (Admin, bearbeiten) und
**Schichtplan** (alle, nur ansehen) sowie auf dem Dashboard die Karte
**„Deine Einteilung heute"**. Deaktivieren blendet alles wieder aus; die
angelegten Daten bleiben erhalten und erscheinen beim erneuten Aktivieren wieder.

Technisch steuert das tenant-weite Setting `shift_planning_enabled` (Default
`false`) das Modul.

### Geplante Wochentage (#371)

Unter **Einstellungen → Schichtplanung** (nur sichtbar, wenn die Schichtplanung
aktiv ist) legen Sie über die Wochentag-Auswahl fest, **welche Wochentage im
Schichtplaner angezeigt und geplant werden**. Standard ist **Montag–Freitag**;
Samstag/Sonntag (oder z. B. ein Schließtag Donnerstag) lassen sich einzeln zu-
oder abschalten. Mindestens ein Tag muss aktiv bleiben.

Ein deaktivierter Wochentag verschwindet aus der **Wochenansicht**, kann **keine
neuen Slots** aufnehmen (400) und wird von der **Auto-Generierung** übersprungen;
Plan-Validierung, „Unterbesetzt"-Badge und die MA-Karte „Deine Einteilung heute"
ignorieren ihn ebenfalls. Bereits auf einem Tag angelegte Slots bleiben in der
Datenbank erhalten und erscheinen wieder, sobald der Tag reaktiviert wird (kein
Datenverlust). Technisch: tenant-weites Setting `shift_planning_weekdays`
(CSV `0`=Mo … `6`=So, Default `0,1,2,3,4`).

---

## Konzepte

| Begriff | Bedeutung |
|---------|-----------|
| **Standort** | Optionale Gruppierung für Arbeitsplätze (z. B. Hauptstelle, Filiale). Arbeitsplätze können auch ohne Standort („global") existieren. |
| **Arbeitsplatz** | Ein zu besetzender Platz (Tresen, Backoffice, Labor, Springer …) mit Farbe für die Wochenansicht. |
| **Schichtplan** | Ein benannter **Wochenplan** (z. B. „Normalzustand", „Azubis Schulferien", „Gabi nicht da") mit optionaler Beschreibung. Beliebig viele möglich. |
| **Zeitslot** | Ein Arbeitsplatz, an einem Wochentag, in einem Zeitfenster (z. B. Tresen, Mo, 08:00–12:00), mit optionaler **Mindestbesetzung**. |
| **Zuweisung** | Ein oder mehrere Mitarbeitende, die einem Slot zugeordnet sind. |
| **Einweisung** | Für welche Arbeitsplätze ein:e Mitarbeiter:in qualifiziert/eingewiesen ist (z. B. Azubi: Empfang ja, Labor nein). |

---

## Bedienung (Admin)

**Stammdaten** (Reiter *Stammdaten*):
- **Standorte** anlegen/umbenennen/löschen (löschen nur, wenn kein Arbeitsplatz daran hängt).
- **Arbeitsplätze** anlegen mit optionalem Standort und Farbe (löschen nur, wenn in keinem Slot verwendet).

**Einweisungen** (Reiter *Einweisungen*):
- Matrix **Mitarbeiter × Arbeitsplätze** mit Häkchen: festlegen, für welche Arbeitsplätze jemand eingewiesen ist. Speichern erfolgt pro Zeile sofort.
- Zieht man im Editor eine:n nicht eingewiesene:n Mitarbeiter:in auf einen Slot, erscheint die **weiche Warnung „nicht eingewiesen"** (gelb); der Slot wird im Wochenraster dezent (gestrichelt) markiert. Es wird **nicht** blockiert — der Admin entscheidet bewusst (z. B. Einarbeitung unter Aufsicht).
- Mitarbeitende sehen ihre eigenen Einweisungen unter **Profil → „Meine Einweisungen"**.

**Schichtpläne** (Reiter *Schichtpläne*):
- Plan anlegen, auswählen, umbenennen, löschen (löscht zugehörige Slots + Zuweisungen).
- **Duplizieren:** Über **Duplizieren** im Plankopf wird ein Plan inklusive aller Slots und Zuweisungen kopiert. Die Kopie ist ein **inaktiver Entwurf ohne Aktiv-Datumsfenster und ohne Freigabe für Mitarbeitende** — ideal, um Varianten („Sommer", „Schulferien") aus einem Bestandsplan abzuleiten, statt alles neu anzulegen. Arbeitsplätze/Einweisungen sind nicht plan-gebunden und werden nicht mitkopiert.
- Im **Wochen-Editor** Slots anlegen/verschieben:
  - **Drag & Drop:** Slot-Block auf einen anderen Wochentag / eine andere Uhrzeit ziehen (15-Minuten-Raster). Mitarbeitende aus der Liste rechts auf einen Slot ziehen → zugewiesen.
  - **Klick-Pfad:** „+ Slot" bzw. Klick auf eine freie Rasterfläche öffnet einen Dialog (Arbeitsplatz, Wochentag, Von/Bis, Mindestbesetzung, Hinweis, Mitarbeitende). Klick auf einen vorhandenen Slot bearbeitet ihn.
- **Mindestbesetzung:** Pro Slot setzbar. Unterbesetzte Slots werden markiert (⚠), der Plan zeigt einen Hinweis. Es ist eine **weiche Warnung** – Speichern und Aktivieren bleiben möglich.
- **Hinweis je Einteilung (#443, seit #453 auch auf dem Dashboard):** Im Slot-Dialog gibt es das Feld **„Hinweis (optional)"** (höchstens 500 Zeichen), z. B. „Einarbeitung Azubi" oder „Vertretung für Frau Schmidt". Der Text erscheint mit vorangestelltem **»** im Wochenraster unter der Zuweisung, im PDF-Ausdruck **und** auf der Dashboard-Karte „Deine Einteilung heute" (#453) — genau dort, wo eine Mitarbeiterin morgens tatsächlich hinschaut. Rein informativ — er fließt in keine Berechnung, Validierung oder Warnung ein und übersteht auch das „Auf Wochentage kopieren" (#322). **Achtung:** sichtbar für alle Mitarbeitenden mit Plansicht und Teil des PDF-Aushangs — keine Gesundheitsangaben oder anderen sensiblen Daten hineinschreiben.

**Aktivschaltung:**
- „Aktiv schalten" macht den Plan für alle sichtbar (Read-only-Ansicht + Dashboard).
- **Mehrere Pläne können gleichzeitig aktiv** sein (z. B. je Standort). Das Dashboard zeigt jedem Mitarbeitenden die **Vereinigung** seiner Einteilungen über alle aktiven Pläne für den heutigen Wochentag.
- **Freigabe für Mitarbeitende (#443):** Über den Knopf „Bearbeiten" (Stift-Symbol) in der Werkzeugleiste des Plan-Editors öffnen Sie die Plan-Einstellungen; dort gibt es zusätzlich den Schalter **„Für Mitarbeitende sichtbar"**. Er blendet den Plan in der Mitarbeiteransicht ein, **auch wenn er heute noch gar nicht gilt** — gedacht, um z. B. einen ab September geltenden Plan schon jetzt bekannt zu machen. Ein heute aktiver bzw. im Datums-Fenster liegender Plan ist ohnehin sichtbar; der Schalter zeigt zusätzlich Pläne, die heute **nicht** gelten — und zwar in **beide** Richtungen: `is_plan_visible_to` kennt keine Zeitrichtung, ein **abgelaufener** Plan bleibt also ebenso sichtbar, solange die Freigabe steht (er trägt dann am Bildschirm und im Ausdruck den Vermerk „Nicht mehr gültig", siehe unten). Wer einen abgelaufenen Plan aus der Mitarbeiteransicht nehmen will, muss die Freigabe zurücknehmen. Pläne, die niemand ausdrücklich freigegeben hat, sind davon nicht betroffen.
- **PDF-Ausdruck (#443):** Der Knopf **„PDF"** in der Werkzeugleiste erzeugt einen Aushang im **Querformat** (A4) mit einer Tabelle **Arbeitsplatz × Wochentag** — zum Aushängen am Schwarzen Brett. Mitarbeitende haben denselben Knopf in ihrer Ansicht und können damit **nur den Plan drucken, den sie ohnehin sehen dürfen**. Der Hinweistext je Einteilung wird mitgedruckt — ein Schwarzes Brett ist oft auch für Patientinnen und Patienten einsehbar. Ein noch nicht geltender (freigegebener) oder bereits abgelaufener Plan trägt in der Kopfzeile des Ausdrucks denselben Vorschau-/Ablauf-Vermerk wie am Bildschirm (fett: „Vorschau — gilt derzeit nicht" bzw. „Nicht mehr gültig") — er ist also auch am Schwarzen Brett nicht mit dem aktuell geltenden Plan zu verwechseln (Prüfrunde 2, I-1). **Standort (#452):** Haben alle Arbeitsplätze des Plans denselben Standort, steht er einmal in der Kopfzeile („Standort: Hauptstelle"); haben sie unterschiedliche (oder ist er bei einem Teil gar nicht gesetzt), steht er stattdessen hinter jedem betroffenen Arbeitsplatznamen, z. B. „Tresen (Hauptstelle)" — so ist bei zwei Aushängen für zwei Filialen am Schwarzen Brett klar, welcher gemeint ist. **Schrift und Seitenzahl (Review 2026-11-11):** Enthält der Plan Zeichen außerhalb des Westeuropäischen (z. B. polnisches „ł", türkisches „ş", Kyrillisch), wird der Aushang mit der eingebetteten Schrift DejaVu Sans gesetzt (`app/assets/fonts`, Lizenz dort); sonst bleibt es bei Helvetica. Jede Seite trägt die Fußzeile „Planname · Seite x von y". **Bekannte Grenze:** Muss eine sehr hohe Tabellenzeile über einen Seitenumbruch geteilt werden (z. B. drei 500-Zeichen-Hinweise am selben Arbeitsplatz und Tag), wiederholt sich auf der Folgeseite nur die Wochentags-Kopfzeile — der Arbeitsplatzname der geteilten Zeile nicht. Sehr seltener Randfall, betrifft nicht den Normalbetrieb.

**KW-/Ganzjahres-Planung (Datums-Fenster):**
- Über **Bearbeiten** kann pro Plan ein optionales **Aktiv-Datums-Fenster** („aktiv von/bis") gesetzt werden. Der Plan gilt dann **automatisch** als aktiv, wenn das heutige Datum im Fenster liegt — zusätzlich zum manuellen „Aktiv schalten". Eine offene Grenze ist erlaubt (nur „von" oder nur „bis").
- Die ausklappbare **Jahresübersicht** zeigt als Zeitstrahl, welcher Plan in welchem Zeitraum des Jahres läuft (mit „heute"-Markierung). Pfeile schalten das Jahr um; je Plan steht der Zeitraum als Text daneben, manuell aktive Pläne gelten „dauerhaft aktiv" (auch mit Fenster).
- **Doppelbelegung und Deaktivierte (Review 2026-11-11):** Steht dieselbe Person in zeitlich überlappenden Slots desselben Tages, markiert der Editor beide Slots rot (nur Verwaltung; weiche Warnung, nichts wird blockiert). Deaktivierte Personen lassen sich nicht neu einteilen; bereits eingeteilte stehen weiter im Plan, gekennzeichnet mit „(inaktiv)".

### Im Wechsel planen (#607)

Ein Plan kann statt **jede Woche** auch **im Wechsel alle N Wochen** gelten (Plan-Einstellungen → „Wiederholung“). Einstellungen: **alle N Wochen** (2–12), **dieser Plan ist Woche k** (1…N) und ein **Stichtag**; die Woche des Stichtags ist Woche 1, der Server legt ihn auf den Montag dieser Woche.

Regel (eine Quelle: `shift_planning_service.is_plan_active_on`, SQL-Zwilling `plan_active_filter`, Frontend-Zwilling `utils/shiftRotation.ts`): ein Plan gilt am Tag *d*, wenn er eingeschaltet ist (manuell oder Datumsfenster) **und** `((d − Stichtag).days // 7) mod N == k−1`. Vor dem Stichtag läuft der Rhythmus rückwärts weiter (abgerundete Division, nie negativer Rest — in SQL über `((x % n) + n) % n`, Paritätstests `test_shift_rotation.py` und `test_shift_rotation_pg.py`).

**Beispiel:** Den Donnerstagnachmittag besetzen zwei MFA im wöchentlichen Wechsel, das ganze Jahr.

| Plan | Slot | Wiederholung | Stichtag | Aktiv |
|------|------|--------------|----------|-------|
| Do-Nachmittag A | Do 13:00–18:00, MFA A | alle 2 Wochen, Woche 1 von 2 | 14.12.2026 | dauerhaft |
| Do-Nachmittag B | Do 13:00–18:00, MFA B | alle 2 Wochen, Woche 2 von 2 | 14.12.2026 | dauerhaft |

KW 51/2026 gilt A, KW 52 B, KW 53 A, KW 1/2027 B usw. — jede Woche genau einer. Urlaub oder Feiertage verschieben den Wechsel nicht (er ist reine Planung; der Generator lässt Abwesende wie immer aus).

Pläne im Wechsel ändern das Soll nicht. Einen festen Rhythmus der Vertragsarbeitszeit hinterlegen Sie bei der Person über „Arbeitszeit anpassen…“ → „Im Wechsel alle N Wochen“ (#613).

**Warum Stichtag statt gerade/ungerade KW?** 2026 hat 53 ISO-Wochen. KW 53 und KW 1 wären beide ungerade — dieselbe MFA wäre zweimal hintereinander dran. Der Stichtag zählt lückenlos über jeden Jahreswechsel.

Wirkung:
- **Gilt heute / Dashboard „Deine Einteilung heute“ / Generator** laufen über die beiden Helfer: ein Plan in seiner freien Woche liefert keine heutige Einteilung und belegt beim „Automatisch füllen“ eines anderen Plans niemanden.
- **Sichtbarkeit:** Ein eingeschalteter Plan im Wechsel bleibt für Mitarbeitende auch in seiner freien Woche sichtbar (`is_plan_in_force_on`), mit dem Hinweis „Diese Woche gilt dieser Plan nicht …“ — die zweite MFA sieht ihren Plan und ihre nächsten Wochen.
- **Vermerk** „Im Wechsel: Woche 1 von 2 (Wochen ab 14.12.2026, 28.12.2026, 11.01.2027)“ (`shift_planning_service.rotation_label`, API-Feld `rotation_label`) im Editor-Kopf (mit „gilt diese Woche“/„diese Woche nicht“), in der Mitarbeiteransicht und fett in der Kopfzeile des PDF-Aushangs. In der freien Woche druckt der Aushang **keinen** „Vorschau“-Vermerk. Die Planliste zeigt „1/2“.
- **Jahresübersicht:** nur die Wochen des Plans (Wochenabschnitte statt durchgehendem Balken).
- **Automatisch füllen:** Zielwoche ist mit der nächsten Woche des Plans vorbelegt; eine fremde Woche bekommt einen Hinweis.
- **Duplizieren** übernimmt den Rhythmus unverändert (er gehört zur Vorlage; die Kopie ist ohnehin inaktiv).
- **API:** `POST`/`PUT /plans` nehmen `rotation_weeks`, `rotation_position` (0-basiert), `rotation_anchor_date` — alle drei oder keines; `PUT` ist Vollersatz (ohne die Felder ist der Rhythmus weg). Ungültig → 422 mit deutscher Meldung. Antworten tragen zusätzlich `in_force_today`, `rotation_label`, `rotation_next_weeks`.
- **Datenbank:** Migration 079, CHECK-Regeln (alle drei oder keines, 2 ≤ N ≤ 12, 0 ≤ k < N, Stichtag ist Montag).

**Auto-Generierung (automatisch füllen):**
- **Automatisch füllen** öffnet einen Dialog: Zielwoche (für Abwesenheiten/Stunden) + Modus (**nur Lücken auffüllen**, voreingestellt, oder **alle neu verteilen** – löscht die bestehenden Zuweisungen des Plans nach Rückfrage).
- Der Generator besetzt die Slots greedy mit **eingewiesenen, an dem Tag nicht abwesenden** Mitarbeitenden (innerhalb ihres Beschäftigungsfensters, keine Doppelbelegung überlappender Slots – auch nicht gegenüber Einteilungen in anderen Plänen, die am Zieltag gelten; zeitlich begrenzte Abwesenheiten sperren nur die überlappenden Slots), ausgewogen nach **Auslastung** und **Überstundenkonto**. Ergebnis ist ein **Entwurf** zum Review; der Plan wird **nicht** automatisch aktiv. Nicht besetzbare Slots bleiben offen (Rückmeldung im Toast + Unterbesetzungs-Markierung). Slots an **gesetzlichen Feiertagen** und **freien Sondertagen** der Zielwoche werden übersprungen (ebenfalls im Toast gemeldet).
- Liest Abwesenheiten/Stunden/Überstunden **nur lesend** — verändert nichts am Berechnungs-/ArbZG-Modell.

**Tagesansicht (#321):** Im Plan-Editor schaltet **Woche / Tag** die Ansicht um; im Tag-Modus wählt ein Dropdown den Wochentag und zeigt nur dessen Slots in voller Breite — übersichtlich beim Einrichten.

**Schicht kopieren (#322):** Beim **Bearbeiten** eines Slots gibt es **„Auf Wochentage kopieren"**: Wochentage anwählen → der Slot (Arbeitsplatz, Zeit, Mindestbesetzung, Zuweisungen **und** Hinweis) wird auf den gewählten Tagen zusätzlich angelegt — spart das wiederholte Eintippen wiederkehrender Schichten. Ein Hinweis wird also mitkopiert — bei einem personenbezogenen Hinweis (z. B. „Vertretung für Frau Schmidt") auf mehrere Wochentage bewusst mitbedenken (Prüfrunde 2, F-6).

**Auslastungsanzeige (#330):** In der Mitarbeiterliste des Editors steht unter jedem Namen die **Auslastung** — zugewiesene Schichtstunden (dieses Plans) zur Wochenarbeitszeit, z. B. **„15,25 / 17 h"**. Die Farbe signalisiert die Passung zur Vertragszeit: **grün** bei ±30 Minuten, **gelb** bei ±1 Stunde, sonst **rot** (ohne hinterlegte Wochenarbeitszeit bleibt die Anzeige neutral). Das erleichtert eine ausgewogene Einteilung.

## Bedienung (Mitarbeitende)

- **Schichtplan** (Menü): **sichtbare** Wochenpläne als Übersicht ansehen (nur
  lesen) — das sind die heute aktiven Pläne **und** die ausdrücklich für
  Mitarbeitende freigegebenen (#443, siehe „Freigabe für Mitarbeitende" oben).
  Sonstige Entwürfe sind reine Admin-Planungsartefakte und werden für
  Nicht-Admins **serverseitig** ausgeblendet — nicht nur im Frontend (s.
  „Sichtbarkeit").
- **Mehrere sichtbare Pläne (#443, seit Prüfrunde 2 F-2):** Gilt heute mehr als ein Plan gleichzeitig (z. B. je ein Plan pro Standort — ausdrücklich unterstützte Konfiguration, `get_my_today` bildet serverseitig die Vereinigung über alle aktiven Pläne), werden **alle** heute geltenden Pläne untereinander angezeigt, nicht nur einer. Eine **Plan-Auswahl** (Dropdown mit Namen + „Ab TT.MM.JJJJ"/„Vorschau"/„Nicht mehr gültig") erscheint nur noch für **zusätzlich freigegebene, heute nicht geltende** Pläne und lädt ihr Detail bei Bedarf; gibt es keine solchen, entfällt die Auswahl. Ein dort gewählter Plan trägt zusätzlich den Hinweis „Dieser Plan gilt noch nicht — er ist zur Ansicht freigegeben." bzw. „Dieser Plan gilt nicht mehr — er ist zur Ansicht freigegeben." (Zeitraum bereits abgelaufen) — er ist also klar als Vorschau erkennbar und wird nicht mit einem aktuell geltenden Plan verwechselt. Das gilt seit Prüfrunde 2 (I-1) auch für den **Ausdruck** (siehe nächster Punkt) — vorher endete die Kennzeichnung am Bildschirmrand.
- **PDF-Ausdruck (#443):** Der Knopf **„PDF"** druckt den gerade angezeigten Plan als Aushang (Querformat, Arbeitsplatz × Wochentag) — denselben, den Sie auch am Bildschirm sehen. Gilt der Plan heute noch nicht oder nicht mehr, steht das fett in der Kopfzeile des Ausdrucks („Vorschau — gilt derzeit nicht" bzw. „Nicht mehr gültig") — das Papier am Schwarzen Brett verrät also denselben Status wie der Bildschirm. Bei einheitlichem Standort steht der Standort in der Kopfzeile, bei unterschiedlichen Standorten je Arbeitsplatz hinter dessen Namen (#452).
- **Dashboard → „Deine Einteilung heute":** Arbeitsplatz, Zeit und Plan der heutigen Einsätze — inklusive Hinweis je Einteilung, falls einer gesetzt ist (#453). Pläne im Wechsel (#607) zählen nur in ihrer Woche.
- **Pläne im Wechsel (#607):** Eingeschaltete Pläne im Wechsel stehen auch in ihrer freien Woche in der Ansicht, mit dem Vermerk „Im Wechsel: Woche k von N (Wochen ab …)“ und in der freien Woche dem Hinweis „Diese Woche gilt dieser Plan nicht — er wechselt sich mit einem anderen Plan ab.“

---

## Abgrenzung / Datenschutz / Recht

- **Keine Kopplung an die Zeiterfassung:** Schichten sind Planung, keine erfassten
  Arbeitszeiten. Es findet **keine** ArbZG-Validierung auf Slots statt und es
  werden **keine** Soll-/Ist-/Urlaubs-/Überstundenwerte verändert.
- **Mandantentrennung:** Alle Daten sind tenant-scoped (RLS + explizite
  `tenant_id`-Filter, F-026).

---

## Architektur (Kurzüberblick)

- **Backend:** `app/routers/shift_planning.py` (Router, hinter der Flag-Dependency
  `require_shift_planning_enabled` → 404 wenn aus), `app/services/shift_planning_service.py`
  (Validierung + „my-today"), Modelle in `app/models/shift_planning.py`
  (`locations`, `workstations`, `shift_plans` inkl. `visible_to_employees`,
  `shift_slots` inkl. `note`, `shift_assignments`, `workstation_qualifications`),
  Migrationen `053`–`055` (Tabellen + RLS + `shift_plans.active_from_date/active_until_date`)
  und `070` (`visible_to_employees` + `shift_slots.note`, #443). Einweisungen: `GET/PUT
  /qualifications`, `GET /me/qualifications`; pro Slot-Assignment ein
  `qualified`-Flag, pro Plan `unqualified_slot_ids` (weich, admin-only).
- **KW-Planung:** `shift_planning_service.is_plan_active_on/plan_active_filter`
  (is_active ODER Datums-Fenster deckt heute ab, Europe/Berlin via `today_local()`);
  `active_today` in der Plan-Liste/-Detail.
- **Sichtbarkeit (serverseitiges Gating, Fix #7, erweitert #443):** Die Read-Endpoints
  filtern für Nicht-Admins **im Backend** — nicht nur das Frontend. Die Regel „darf
  dieser Nutzer den Plan sehen?" lebt **ausschließlich** in
  `shift_planning_service.is_plan_visible_to(plan, d, is_admin)`: Admins sehen jeden
  Plan ihres Mandanten, alle anderen sehen ihn, wenn er an `d` aktiv ist
  (`is_plan_active_on`) **oder** `visible_to_employees` gesetzt ist. `list_plans` und
  `get_plan` hatten bis #443 je eine eigene Inline-Kopie der alten (nur „aktiv heute")
  Regel — genau das Muster, das im Projekt schon mehrfach auseinandergelaufen ist —
  und rufen seither diesen einen Helfer:
  - `GET /plans` (`list_plans`): Nicht-Admins überspringen unsichtbare Pläne; Admins
    sehen alle (inkl. Entwürfe).
  - `GET /plans/{id}` (`get_plan`) und `GET /plans/{id}/export.pdf`: ein für den
    aufrufenden Nutzer unsichtbarer Plan liefert **404** („existiert nicht"), nie 403 —
    das verrät einem Nicht-Admin nicht, dass der Plan überhaupt existiert.
  - `get_my_today` vereinigt die eigenen Zuweisungen weiterhin über **alle** aktiven
    Pläne (`plan_active_filter(today)`) — die Dashboard-Karte zeigt nur, was heute
    tatsächlich gilt, eine Freigabe allein reicht dafür nicht.
  - ⚠️ **Die Mitarbeiter-Frontendseite (`pages/ShiftPlanning.tsx`) darf nicht
    clientseitig auf `active_today` filtern** — vor #443 tat sie genau das und hätte
    einen freigegebenen Zukunftsplan wieder unsichtbar gemacht, obwohl das Backend ihn
    längst liefert. Test: `e2e/tests/admin/shift-planning-visibility.spec.ts`.
- **PDF-Aushang (#443):** `GET /plans/{id}/export.pdf`, Renderer in
  `app/services/shift_plan_export_service.py` — bewusst **nicht** in
  `export_service.py` (dort liegt die §16-/Calc-Exportfläche, dieser Export berührt
  keine Berechnung). Der Renderer ist eine **reine** Funktion über dem bereits
  gebauten Dict von `_build_plan_detail` (kein eigener `db`-Zugriff), damit der
  Ausdruck kein zweiter Abfragepfad wird und automatisch den #371-Wochentagsfilter
  erbt. Die Unterbesetzung (`understaffed`/`min_staff`) steckt aus demselben Grund
  bereits im Dict; `_cell_paragraph` druckt sie als „Unterbesetzt (x/y)" in die
  Zelle (M-3, Fix-Runde 2) — vorher stand hier fälschlich, das geschähe schon
  "automatisch", ohne dass der Renderer die Felder je gelesen hätte. Zugriff über
  `is_plan_visible_to`, nicht
  `require_admin` — Mitarbeitende drucken nur, was sie ohnehin sehen; Einweisungs-Flags
  stehen nie im PDF. Der Praxisname im Kopf kommt aus
  `practice_name_service.practice_display_name(tenant)` (#495), NIE direkt aus
  `Tenant.name`: SaaS ist das der Signup-Name, on-prem trägt der Mandant dort nur
  den Bootstrap-Platzhalter „Default" (Migration 027/`main.py`) und der Helfer
  liefert stattdessen `PRACTICE_NAME` aus der Konfiguration (`practice_name` ist
  **kein** Settings-Key im Projekt). Alle Nutzertexte (Plan-/Arbeitsplatzname,
  Hinweis) laufen durch `escape_pdf_text`. Der Hinweis-Marker vor `shift_slots.note`
  ist **`»`** (U+00BB), nicht der ursprünglich vorgesehene Pfeil `↳` (U+21B3) — der
  fehlt in reportlabs Standardschrift Helvetica/WinAnsiEncoding und erschien im
  Ausdruck als schwarzes Kästchen. `»` liegt in Helvetica und wird identisch im
  Wochenraster (`WeekGrid.tsx`) **und** — seit #453 — auf der Dashboard-Karte
  „Deine Einteilung heute" (`ShiftTodayCard.tsx`, über `get_my_today`) verwendet,
  damit Bildschirm, Kachel und Ausdruck dasselbe Zeichen zeigen. `shift_slots.note` wird bei `lifecycle_service.anonymize_tenant`
  geleert (reines Anzeigefeld, kein Berechnungsbezug, aber potenziell personenbezogener
  Freitext). **`Table(..., splitInRow=1)` (C-1, Prüfrunde 2):** reportlab kann eine
  Tabellenzeile sonst nicht über einen Seitenumbruch teilen — eine hohe Zeile (z. B.
  drei Einteilungen mit je 500-Zeichen-Hinweis am selben Arbeitsplatz/Tag, oder
  ~100 Personen in einer Einteilung) warf sonst dauerhaft eine `LayoutError` (HTTP
  500, der Plan ließ sich nie wieder drucken). **`_status_note()` (I-1, Prüfrunde
  2):** liest `detail["active_today"]` und schreibt bei `False` fett in die
  Kopfzeile — „Vorschau — gilt derzeit nicht" normalerweise, „Nicht mehr gültig"
  wenn `active_until_date` in der Vergangenheit liegt. Bewusst **nicht** an
  `_validity_text`/ein gesetztes Datumsfenster gekoppelt (Freigabe-Schalter und
  Datumsfelder sind unabhängige Einstellungen, siehe `is_plan_visible_to`).
  **Zeilenreihenfolge (Minor, Prüfrunde 2):** sortiert nach Standort
  (`Location.sort_order`, `Location.name`), dann `Workstation.sort_order`,
  `Workstation.name` — in Python sortiert (nicht per SQL-`ORDER BY`), damit
  ein standortloser Arbeitsplatz (`location_id IS NULL`, fällt bewusst ans
  Ende) nicht von der DB-spezifischen NULLS-FIRST/LAST-Voreinstellung
  abhängt (SQLite sortiert NULL zuerst, PostgreSQL zuletzt).
  **Standort in der Anzeige (#452):** der Endpunkt reicht dem Renderer zusätzlich
  eine Zuordnung Arbeitsplatzname → Standortname (`workstation_locations`)
  hinein — genau wie `workstation_order` selbst, damit der Renderer weiterhin
  ohne eigenen `db`-Zugriff auskommt (#443). `_slot_dict`/das Detail-Dict
  wurden dafür bewusst **nicht** um `location_name` erweitert, das hätte auch
  den Bildschirm (Frontend-Typen, `WeekGrid`) berührt. Tragen **alle**
  Arbeitsplätze, die im Plan tatsächlich vorkommen, denselben (nicht-leeren)
  Standort, steht er **einmal in der Kopfzeile** („Standort: Hauptstelle") —
  der häufigste Fall (eine Praxis, ein Standort, oder ein Plan je Standort)
  bleibt billig und die schmale erste Spalte unangetastet. Andernfalls
  (unterschiedliche Standorte, oder ein Teil ganz ohne) steht er **je Zeile**
  hinter dem Arbeitsplatznamen, z. B. „Tresen (Hauptstelle)"; ein
  Arbeitsplatz ganz ohne Standort bekommt dabei keinen Zusatz. Ist an keinem
  Arbeitsplatz des Plans ein Standort gesetzt, erscheint er an keiner Stelle.
- **Auto-Generierung:** `app/services/shift_planning_generator.py` (Greedy,
  read-only ggü. Calc-Modell), Endpoint `POST /plans/{id}/generate`
  (`target_monday` + `mode=replace|fill_gaps`).
- **Feature-Flag `shift_planning_enabled`** an **drei** Stellen synchron:
  `admin_settings.py` (`_ALLOWED_SETTINGS` + `_BOOL_SETTINGS`), `main.py::system_info()`
  (öffentlich, Default `false`, nie 500), `frontend/src/stores/systemStore.ts`
  (`isShiftPlanningEnabled()`, Default `false`).
- **Frontend:** `pages/admin/ShiftPlanning.tsx` (Editor inkl. Drag & Drop via
  `@dnd-kit/core`), `pages/ShiftPlanning.tsx` (Read-only, Plan-Auswahl + PDF-Knopf,
  #443), `components/ShiftTodayCard.tsx` (Dashboard-Widget), `api/shiftPlanning.ts`,
  `components/shiftplanning/*` (u. a. `PlanSettingsDialog.tsx` mit dem
  Freigabe-Schalter, `SlotDialog.tsx` mit dem Hinweisfeld). ⚠️ **`PUT /slots/{id}`
  ist ein Vollersatz** (kein Patch) — ein Aufrufer, der seine Nutzlast Feld für Feld
  aufzählt statt den bestehenden Slot als Basis zu nehmen, setzt jedes vergessene
  Feld (z. B. `note`) stillschweigend auf `null` zurück. Genau das passierte dem
  Drag-Handler beim Verschieben eines Slots (Fix in derselben #443-Reihe); neuer Code
  gegen diesen Endpunkt übernimmt unveränderte Felder aus dem geladenen Slot.

---

## Website-Text (pzweb) — separater Schritt

Die Produktwebseite (Repo [`pzweb`](https://github.com/phash/pzweb),
`praxiszeit.mr-development.de`) liegt **außerhalb dieses Repos** und hat einen
eigenen Release-/PR-Zyklus. Vorlage zum Übernehmen (z. B. in der Funktionsliste):

> **Schichtplanung (optional).** Erstellen Sie wöchentliche Einsatzpläne: Arbeitsplätze
> (Tresen, Labor, Springer …) je Zeitfenster über die Woche verteilen, Mitarbeitende
> per Drag & Drop zuweisen, Mindestbesetzung prüfen. Mehrere benannte Pläne
> („Normalzustand", „Schulferien") aktiv schalten; jede:r sieht die eigene Einteilung
> im Dashboard. Standardmäßig deaktiviert, jederzeit vom Administrator aktivierbar –
> ein reines Planungswerkzeug, das die Zeiterfassung nicht verändert.

---

*Eingeführt mit Issue #305.*
