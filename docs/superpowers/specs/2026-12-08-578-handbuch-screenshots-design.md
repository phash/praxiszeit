# #578 Handbuch-Screenshots für 1.25.0-Funktionen, pl-neu-anlegen-Zuschnitt

## Ziel
Fehlende Bilder für die Funktionen aus 1.25.0 aufnehmen, den abgeschnittenen Shot `pl-neu-anlegen`
korrigieren, den Seed passend erweitern; Broschüren-PDF-Skript in pzweb beendet sich sauber.

## Entscheidungen
- **pl-neu-anlegen:** Ausschnitt `{ mainTo: ['urlaub'], pad: 24 }` statt `around` — beginnt am
  oberen Rand des Hauptbereichs, die feste Kopfleiste mit Speichern/Abbrechen ist ganz im Bild.
- **Seed:** neue Person **Nina Krüger** (`nina`), **ausgeblendet** (`is_hidden`), damit Listen,
  Dashboard, Kalender, Teamübersicht und Berichte der übrigen 60+ Aufnahmen unverändert bleiben.
  Kundenfall #571: angelegt mit 40 h/5 Tage, erster Arbeitstag Montag 5 Wochen vor dem Stichtag,
  Ausgangszeile (BASELINE_ROW_NOTE) ab dem ersten Arbeitstag und eine echte Zeile mit Blöcken
  Mo + Di 08–12 + 13–17 ab dem Montag der Stichtag-Woche; Einträge Mo/Di genau in den Blöcken,
  dazu zwei Mittwochs-Einsätze 08–12. Urlaubsanspruch unverändert (kein Grund nötig).
- **Neue Aufnahmen und Aufgaben** (Markierung ↔ nummerierter Schritt, `validateHandbook`):
  - `pl-vertrag-ab-eintritt` (Aufgabe `vertrag-ab-eintritt`): Hinweis + „Ab … übernehmen“.
  - `pl-zeit-verlieren` (neue Aufgabe `zeit-verlieren`, Absatz aus `auswirkung-pruefen`
    dorthin verschoben): Liste mit zwei „Tag ohne Block“-Einträgen, „Alle auswählen“.
  - `pl-sammel-anerkennen` (neue Aufgabe `mehrere-anerkennen`, Schritt aus
    `nicht-angerechnet-anerkennen` verschoben): „Alle nicht angerechneten auswählen“ +
    „Ausgewählte anerkennen (2)“ im Monatsjournal von Sarah.
  - `pl-problem-melden`: Formular der Praxisleitung mit „Protokollauszug anhängen (bereinigt)“ und
    „Vorschau“; `ma-problem-melden`: Vorschau-Schritt mit bereinigter Beschreibung und „Senden“.
    Die Hilfe-Leiste ist ein zweiter offener Dialog → Ausschnitt `around` statt `'dialog'`.
    Nummerierung der Schritte angepasst (Wege dorthin und „Senden“/„Ohne Internet“ unnummeriert).
  - `ma-kurzhilfe` (neue Aufgabe `kurzhilfe` im Mitarbeiter-Handbuch): geöffnete Kurzhilfe
    „Überstundenkonto“ mit „Mehr im Handbuch →“. Die Kurzhilfe war bisher nirgends beschrieben.
- **#595/#596:** `ma-journal` (Download-Knöpfe) wurde mit #596 neu aufgenommen; die Karte
  „Prüfung des Änderungsprotokolls“ (#595) sieht im Normalzustand unverändert aus — kein Shot.
- **pzweb:** `scripts/broschuere-pdf.mjs` startet `vite preview` in eigener Prozessgruppe und
  beendet die Gruppe (eigener pzweb-PR). Handbuch-Kopie folgt mit dem Release.
