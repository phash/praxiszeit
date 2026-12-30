# Use-Case-Verzeichnis (UC-Inventar)

[`index.html`](index.html) ist das **durchsuchbare Use-Case-Verzeichnis** von PraxisZeit
— alle aus dem Code inventarisierten Use-Cases (Akteur, Auslöser, Hauptablauf,
beteiligte Endpoints/Frontend-Seiten, relevante ArbZG-/BUrlG-/DSGVO-Regeln) plus
ihr **Doku-Status** (dokumentiert / nicht) und **Implementierungs-Status**
(korrekt / Abweichung). Oben listet die Seite die offenen Findings (≥ medium).

Im Browser öffnen (Datei genügt, kein Server nötig):

```
xdg-open docs/uc/index.html      # Linux
open docs/uc/index.html          # macOS
```

Filter: Volltextsuche (ID/Titel/Endpoint/Ablauf), Akteur, Bereich, „nur
undokumentierte", „nur Impl.-Abweichungen". Karten zum Aufklappen anklicken.

## Pflege

Quelle ist [`uc-inventory.json`](uc-inventory.json) (Form wie das Ergebnis des
UC-Review-Workflows: `result.ucs[]`, `result.findingsActionable[]`, `result.findingsLow[]`,
`result.counts`). Die Seite wird daraus erzeugt:

```
python3 docs/uc/_generate.py                    # liest uc-inventory.json, schreibt index.html
python3 docs/uc/_generate.py <uc-review.json>   # nach einem neuen UC-Review
```

`index.html` nie von Hand ändern, sondern die JSON-Quelle und neu erzeugen; `counts`
(dokumentiert / nicht dokumentiert / Abweichungen) beim Ändern mitzählen.

Stand: Das Inventar stammt aus dem UC-Review vom 28.06.2026 (177 UCs). Zu 1.29.0 wurde die
Quelle aus der damaligen Seite zurückgewonnen und von Hand nachgeführt (neu: ABV-23 Wechsel
alle N Wochen, ABV-24 Hinweis „Mindesturlaub“, ABV-25 Urlaub ergänzen, AC-20 verkürzte Tage,
CS-18 Feiertage nachziehen; aktualisiert u. a. CS-01, CS-02, CS-16, ABV-12, ABV-13, ABV-17,
ABV-18, AUTH-03, AUTH-05, IMP-01, ADM-03, AC-15). Zu 1.30.1 kamen dazu: ABV-27 Urlaub vor dem Start,
MA-VAC-05 Prüfen und absenden (aktualisiert u. a. MZ-12, MA-VAC-01, ABV-13, ABV-14). Zu 1.30.2: MZ-16 Mehr als 10 Stunden mit Begründung,
JNL-03 Eigenes Journal der Verwaltung, AC-21 Eigene Anträge von Administratoren (aktualisiert u. a. MZ-02, MZ-04, MZ-05,
MA-CR-01, AC-01, AC-03, AC-05, ADM-09, ADM-10, CS-03). Funktionen zwischen Juni und Dezember 2026
(z. B. Anerkennen, Teamübersicht, Login als, Problem melden, Schichtpläne im Wechsel) fehlen
noch als eigene Einträge — bei größeren Funktionsänderungen den UC-Review erneut laufen
lassen. Quelle der Wahrheit für das Verhalten bleibt der Code + `CLAUDE.md`/
[`../GLOSSAR.md`](../GLOSSAR.md); dieses Verzeichnis ist die navigierbare Übersicht.
