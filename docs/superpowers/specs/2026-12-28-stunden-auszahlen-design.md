# „Stunden auszahlen“ (Kundenwunsch Minijob, Verdienstgrenze)

## Anlass

Minijobber:innen mit Arbeitszeitkonto dürfen bei unvorhersehbarem Mehrbedarf in höchstens zwei
Kalendermonaten innerhalb eines Zeitjahres über die Verdienstgrenze kommen, höchstens bis zum
Doppelten (§ 8 Abs. 1b SGB IV). Diese Mehrstunden werden direkt bezahlt. PraxisZeit stellte sie
bisher trotzdem auf das Überstundenkonto ein; eigene Abwesenheitsgründe helfen nicht, weil sie auf
Tagen ohne geplante Zeit nichts bewirken.

## Entscheidungen

| Frage | Entscheidung | Grund |
|---|---|---|
| Was ändert sich? | Nur das Überstundenkonto. Ist, Soll, Monatssaldo, Zeiteinträge bleiben. | Arbeitszeitnachweis (§ 16 ArbZG, § 17 MiLoG): die Stunden wurden gearbeitet. |
| Einheit | Eine Zeile je Person und Monat mit ganzen Minuten, nicht je Zeiteintrag. | Ausgezahlt wird mit der Monatsabrechnung; ganze Minuten gehen im minutengenauen Konto (#592) exakt auf. |
| Für wen? | Alle Personen mit Stundenzählung im Monat; Grund „Verdienstgrenze überschritten (Minijob)“ oder „Überstunden“. | Überstunden auszuzahlen ist auch ohne Minijob üblich, die Rechnung ist dieselbe. |
| Obergrenze | max(Monatsplus, Kontostand nach dem Monat), jeweils ohne die schon eingetragene Zeile. | Das Monatsplus zählt auch bei negativem Konto: direkt bezahlte Stunden kommen nie aufs Konto. |
| Ab wann? | `booked_on` = Monatsende; im laufenden Monat der Vortag. | Wochenstände mitten im Monat bleiben stehen, eine neue Auszahlung ist trotzdem sofort sichtbar (Stichtag #313). |
| Verdienstgrenze | Keine Euro-Prüfung. Hinweistext im Dialog und weiche Warnung ab dem dritten Überschreitungsmonat in zwölf Monaten. | PraxisZeit speichert keine Lohndaten. |
| Abgeschlossenes Jahr | Erlaubt, mit Hinweis; der Übertrag wird nie neu gerechnet. | Wie jede andere Änderung in abgeschlossenen Jahren. |
| MiLoG | 50-%-Prüfung, „Monatszeit überschritten“ und 12-Monats-Frist rechnen ohne die ausgezahlten Stunden. | Sie werden nicht auf das Konto eingestellt. |

## Nicht enthalten

- Kennzeichnung einzelner Zeiteinträge oder Tage.
- Prüfung der Verdienstgrenze in Euro und der Unvorhersehbarkeit.
- Eintragen durch Mitarbeitende (sie sehen die Auszahlung in Dashboard und Journal).
