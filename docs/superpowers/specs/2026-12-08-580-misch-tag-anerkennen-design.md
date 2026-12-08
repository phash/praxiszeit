# #580 Misch-Tag mit sinkender Gutschrift im Anerkennen-Dialog nennen

## Problem
An einem Misch-Tag (Abwesenheit SICK/TRAINING + Zeiteintrag, Tag mit Soll) kann eine
Arbeitszeit-Änderung die Abwesenheits-Gutschrift stärker senken als das Tagessoll (9.5 (c),
`absence_credit`). Wird ein Eintrag dieses Tages im Dialog anerkannt, zählt der Tag als Ganzes
(`old_kept_net_by_date`) und es ist keine Verkürzung. Die Admin sieht aber weder, welcher Tag es
ist, noch dass das Häkchen am Eintrag dieses Tages die Verkürzung aufhebt.

## Lösung (nur Frontend; das Backend liefert `absence_credit_reductions` mit Datum schon)
1. **Verkürzungswahl:** Die Kopfzeile zu (c) nennt die Tage mit alt → neu, z. B.
   „1 Abwesenheits-Gutschrift sinkt stärker als das Tagessoll (Arbeit und Gutschrift am selben
   Tag): Mo 21.09. 8:00 h → 4:00 h“ (höchstens 5 Tage, danach „und n weitere“).
2. **„Einträge, die Zeit verlieren“:**
   - Ein Eintrag an einem solchen Tag trägt das Kennzeichen „Misch-Tag“.
   - Darunter je Misch-Tag eine Zeile: „Mo 21.09.: Gutschrift der Abwesenheit 8:00 h → 4:00 h.“ +
     „Anerkennen Sie den Eintrag dieses Tages, ist das keine Verkürzung.“ bzw., wenn dort kein
     anerkennbarer Eintrag in der Liste steht, „Kein Eintrag dieses Tages lässt sich hier
     anerkennen – die Senkung zählt als Verkürzung.“
   - Grundlage ist die Vorschau **ohne** Auswahl (wie die Liste selbst), damit Kennzeichen und
     Zeilen beim Setzen der Häkchen stehen bleiben. Die Vorschau mit Auswahl (Kopfzeile der
     Verkürzungswahl) zeigt danach nur noch die verbleibenden Tage.
3. Handbuch (Abschnitt „Einträge, die Zeit verlieren“) und Spickzettel nennen das Verhalten.

## Nicht geändert
Rechenregel (Misch-Tag ist bei Teilauswahl weiterhin eine Verkürzung) — fachlich korrekt (#571).
