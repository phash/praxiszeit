<!-- Erzeugt aus frontend/src/handbuch — nicht von Hand bearbeiten -->

# So rechnet PraxisZeit

**Stand:** PraxisZeit 1.30.2

Wie aus Stempelzeiten, Verträgen und Abwesenheiten Soll, Ist, Saldo und Urlaubskonto werden. Jedes Thema beginnt mit einem Satz, zeigt ein Bild und rechnet ein Beispiel vor; die Rechenbeispiele sind mit der echten Berechnung geprüft. PraxisZeit rechnet, was eingestellt und vereinbart ist; ob etwas rechtlich zulässig ist, regeln Gesetz, Arbeitsvertrag und Betriebsvereinbarung. Das Handbuch ersetzt keine Rechtsberatung.

<a id="grundbegriffe"></a>
## Grundbegriffe

Arbeitszeit rechnet PraxisZeit in Stunden, Urlaub in Tagen: Das Soll ist, was laut Vertrag zu arbeiten wäre, das Ist ist, was angerechnet wird, und der Saldo ist die Differenz.

*Beispiel: Vollzeit mit 8,00 h Tagessoll in einem Monat mit 22 Werktagen, 1 Feiertag und 4 Urlaubstagen. Das Ist liegt 1,50 h über dem Soll.*

| Begriff | Bedeutung |
| --- | --- |
| **Soll** | Die Stunden, die Sie an einem Tag oder in einem Monat laut Vertrag arbeiten müssten. |
| **Ist** | Die angerechnete Arbeitszeit der Zeiteinträge nach Pause und nicht angerechneter Lücke, plus gutgeschriebene Abwesenheiten (Krank, Fortbildung). |
| **Saldo** | Ist minus Soll. Positiv heißt Mehrarbeit, negativ Minusstunden. |
| **Überstundenkonto** | Der jüngste Überstunden-Übertrag (aus dem Jahresabschluss oder von der Praxisleitung eingetragen) plus die Monatssalden ab Januar des Jahres, für das dieser Übertrag gilt, zusammengezählt, abzüglich ausgezahlter Stunden. Gibt es für die Person gar keinen Übertrag, beginnt es mit dem Monat des ersten Zeiteintrags, auch wenn ein Erster Arbeitstag eingetragen ist (siehe [Monatssoll und Saldo](#monatssaldo)). Das Konto darf negativ sein. |
| **Tagessoll** | Das Soll eines einzelnen Arbeitstags in Stunden. Es ist die Brücke zwischen Stunden und Urlaubstagen. |
| **Tagesprinzip** | Urlaub zählt in Tagen: Ein freier Arbeitstag ist ein Urlaubstag, ein halber Tag 0,5. |
| **Übertrag** | Überstundensaldo und Resturlaub, die zum Jahreswechsel ins Folgejahr gehen. |

<a id="soll-ist-journal"></a>
### Wo sehe ich Soll, Ist und Saldo eines Tages?

Öffnen Sie `Zeiterfassung` und dort den Reiter `Journal`.

![Journal in der Zeiterfassung: jeder Tag des Monats mit Typ, Von–Bis, Pause, Ist, Soll und Saldo, Urlaubstage blau](/help/img/sr-journal.webp)

1. Der Reiter `Journal` zeigt jeden Tag des Monats mit Typ, Von–Bis, Pause, Ist und Soll.
2. In der Spalte `Saldo` steht je Tag Ist minus Soll; am Monatsende ergibt die Summe der Tages-Differenzen in der Regel den Monatssaldo. Bei festem Monats-Soll gibt es keine Spalte Saldo (siehe [Minijob](#minijob)).

[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#1-grundbegriffe): die genauen Formeln und weitere Fälle.

<a id="tagessoll"></a>
## Tagessoll

Das Tagessoll gilt für genau einen Tag und kommt aus Ihrem Vertrag: Wochenstunden geteilt durch Arbeitstage, ein fester Tagesplan oder die Summe Ihrer Arbeitszeit-Blöcke.

| Vertrag | Rechnung | Tagessoll |
| --- | --- | --- |
| Vollzeit, gleichmäßig | 40 h ÷ 5 Tage | 8,00 h |
| Teilzeit, gleichmäßig | 25 h ÷ 5 Tage | 5,00 h |
| Älterer Vertrag: gleichmäßig an 3 Tagen | 24 h ÷ 3 Tage | 8,00 h |
| Nach Tagen (Tagesplan) | Mo, Di, Mi je 8 h; Do, Fr 0 h | Mo bis Mi 8,00 h · Do und Fr 0,00 h |
| Arbeitszeit-Blöcke | 08:00–12:00 und 15:00–18:00, Pause 30 min (7:00 h − 30 min) | 6,50 h |
| Arbeitszeit-Block | 08:00–12:05, keine Pause (4:05 h) | 4,08 h |
| Im Wechsel alle 2 Wochen | Woche 1 Mo–Fr je 5 h, Woche 2 Mo–Fr je 9,75 h | Woche 1 5,00 h · Woche 2 9,75 h |

Am Wochenende ist das Tagessoll immer 0. „Gleichmäßig“ teilt die Wochenstunden durch die Arbeitstage und gilt an jedem Werktag von Montag bis Freitag. Deshalb geht es nicht bei weniger als 5 Arbeitstagen pro Woche; ausgenommen sind Verträge ohne Stundenzählung oder mit 0 Wochenstunden; auch ein festes Monats-Soll ist keine Ausnahme, weil Feiertage, Urlaub und Fehltage über das Tagessoll an jedem Werktag zählen. Bei weniger Arbeitstagen hinterlegt die Praxisleitung die Stunden nach Tagen oder nach Arbeitsblöcken, dann haben freie Wochentage kein Soll. Bei Arbeitszeit-Blöcken ergibt sich das Tagessoll aus der Summe der Blöcke minus der Pause innerhalb der Blöcke.

> **Achtung:** **Ältere Verträge mit „Gleichmäßig“ und weniger als 5 Arbeitstagen** rechnen unverändert weiter: 24 Stunden an 3 Tagen ergeben 8 Stunden Soll an jedem Werktag, also 40 statt 24 Stunden in der Woche. Das Soll ist zu hoch, und eine Urlaubswoche kostet 5 statt 3 Tage. PraxisZeit kennzeichnet solche Verträge in der Benutzerverwaltung; die Praxisleitung stellt sie auf „Nach Tagen“ oder „Nach Arbeitsblöcken“ um.

**Arbeitszeit im Wechsel:** Wechselt sich die Arbeitszeit in einem festen Rhythmus über 2 bis 12 Wochen ab, hinterlegt die Praxisleitung das über `Arbeitszeit anpassen…` mit dem Schalter `Im Wechsel alle N Wochen`. Dann gilt an jedem Tag das Tagessoll der Woche, in die der Tag fällt. Gezählt wird ab der Woche, die im Feld `Woche 1 beginnt am` steht (immer ab deren Montag), nicht nach gerader oder ungerader Kalenderwoche; auch vor diesem Datum läuft der Rhythmus rückwärts weiter. Krankheit wird mit dem Tagessoll dieser Woche gutgeschrieben. Ein ganzer Urlaubstag kostet in jeder Woche einen Urlaubstag, ein in dieser Woche freier Tag keinen. Als Wochenstunden zeigt PraxisZeit das Mittel über alle Wochen; es dient der Anzeige und, wenn keine eigene hinterlegt ist, der vereinbarten Monatszeit beim Minijob. Den Urlaubsanspruch passt PraxisZeit nicht von selbst an.

| Im Wechsel: Woche 1 Mo–Fr je 6 h, Woche 2 Mo–Do je 9 h | Rechnung | Ergebnis |
| --- | --- | --- |
| Wochenstunden (Mittel über beide Wochen) | (30 h + 36 h) ÷ 2 | 33,00 h |
| Krank am Mittwoch der Woche 2 | Gutschrift = Tagessoll dieser Woche | 9,00 h |
| Urlaub Montag bis Freitag in Woche 1 | jeder Tag hat Soll | 5 Tage |
| Urlaub Montag bis Freitag in Woche 2 | der Freitag hat kein Soll und kostet nichts | 4 Tage |
| Beide Wochen nach Plan gearbeitet | 66 h Ist − 66 h Soll | ±0,00 h |
| Montag drei Wochen nach dem Stichtag | Woche 1, 2, 1, dann wieder 2 | Woche 2 |
| Montag eine Woche vor dem Stichtag | rückwärts weitergezählt | Woche 2 |

> **Achtung:** **Nur für einen festen Rhythmus:** Wird die Arbeitszeit Woche für Woche frei anders verteilt als im Vertrag, stimmt die Gutschrift bei Krankheit nicht. Beispiel: Vertrag 5 × 8 h, geplant sind Montag 10 h und Dienstag bis Freitag je 7,5 h; krank am Montag ergibt eine Gutschrift von 8 h statt der geplanten 10 h; obwohl der Rest der Woche nach Plan gearbeitet wird, steht die Woche bei −2 h. Der Schichtplan ändert das Tagessoll nicht.

> **Gut zu wissen:** Jeder Tag rechnet mit dem Vertrag, der an diesem Tag galt. Gilt eine Änderung erst ab einem späteren Datum, bleiben frühere Tage unverändert. Tragen Sie sie rückwirkend ein, rechnet PraxisZeit gebuchte Abwesenheiten und Kappungen ab dem Wirkungsdatum neu; Tage davor bleiben unverändert. Bekommt ein Tag in eingetragenen Betriebsferien durch die Änderung ein Soll, bucht PraxisZeit den Schließtag dort nach (siehe [Betriebsferien](#betriebsferien)). Wird der Erste Arbeitstag vor die älteste Arbeitszeit-Änderung vorverlegt, rechnen die neuen Tage mit dem Vertrag, der am bisherigen Ersten Arbeitstag galt (Zeile „Automatisch erfasster Ausgangswert …“ im Verlauf).

[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#3-tagessoll-daily-target): die genauen Formeln und weitere Fälle.

<a id="ist-pausen"></a>
## Ist und Pausen

Ihr Ist ist die Zeit zwischen Beginn und Ende, abzüglich Pause und nicht angerechneter Lücken, und nie weniger als null.

| Zeiteintrag | Pause | Ist |
| --- | --- | --- |
| 08:00–16:30 | 30 min | 8,00 h |
| 08:00–12:05 | keine | 4,08 h |
| 08:00–08:20 | 30 min | 0,00 h |

PraxisZeit rechnet minutengenau und rundet erst für die Anzeige: 4:05 h steht hier als 4,08 h, gerechnet wird mit genau 4:05 h – auch in Monats- und Jahressummen und beim Tagessoll aus Arbeitszeit-Blöcken. Ein offener Eintrag ohne Ende zählt noch 0 h. Zusätzlich zählen Krank und Fortbildung als Ist (siehe [Abwesenheiten](#abwesenheiten)).

**Pausen nach § 4 ArbZG** prüft PraxisZeit je Tag, über alle Zeiteinträge zusammen: mehr als 6 Stunden Arbeit brauchen 30 Minuten Pause, mehr als 9 Stunden 45 Minuten, und nach spätestens 6 Stunden am Stück ist eine Pause fällig. Als Pause zählen eine eingetragene Pause ab 15 Minuten, ein Abstand von mindestens 15 Minuten zwischen zwei Zeiteinträgen und die nicht angerechnete Lücke zwischen zwei Arbeitszeit-Blöcken (ab 15 Minuten). Einträge mit weniger als 15 Minuten Abstand zählen als eine zusammenhängende Arbeitszeit. Wann eine eingetragene Pause lag, weiß PraxisZeit nicht; sie unterbricht deshalb nur ihren eigenen Eintrag und zählt dort so günstig wie möglich.

| Zeiteinträge eines Tages | Prüfung | Ergebnis |
| --- | --- | --- |
| 07:00–14:00 und 14:30–15:00 | 30 min Abstand reichen für den Tag, aber vorher 7:00 h am Stück | Pause fehlt (6 h am Stück) |
| 07:00–13:00 und 13:30–15:00 | höchstens 6:00 h am Stück, 30 min Abstand | in Ordnung |
| 07:00–14:00 mit 30 min Pause | eine eingetragene Pause unterbricht ihren Eintrag | in Ordnung |
| 08:00–12:00 und 12:10–15:00 | 10 min Abstand sind keine Pause: 6:50 h ohne Pause | Pause fehlt (Tagespause) |

> **Gut zu wissen:** Fehlt die Pause, speichert PraxisZeit den Eintrag nicht; beim Ausstempeln bleibt er offen. Erlaubt die Praxis Ausnahmen, lässt er sich mit „Pflicht-Pause war nicht möglich“ und einer Begründung von mindestens 10 Zeichen erfassen, je nach Einstellung als Antrag an die Praxisleitung. Für Mitarbeitende, die nach § 18 ArbZG ausgenommen sind, gilt die Prüfung nicht.

**Automatische Pause beim XLS-Import:** Enthält die Datei keine Pause, zieht PraxisZeit je Tag die kleinste Pause ab, mit der der Tag dieselbe Prüfung besteht wie bei der Erfassung von Hand. Dauert eine zusammenhängende Arbeitszeit länger als 6 Stunden, legt der Import dort zuerst 15 Minuten an. Gehört die fehlende Pause in einen schon vorhandenen Eintrag, übernimmt der Import den Tag nicht. Bereits importierte Einträge ändern sich nicht.

| XLS-Import ohne Pausenangabe | Automatische Pause | Angerechnet |
| --- | --- | --- |
| 08:00–14:00 (6:00 h) | keine | 6:00 h |
| 08:00–14:10 (6:10 h) | 15 min | 5:55 h |
| 08:00–14:20 (6:20 h) | 20 min | 6:00 h |
| 08:00–17:15 (9:15 h) | 30 min | 8:45 h |
| 08:00–17:40 (9:40 h) | 40 min | 9:00 h |
| 08:00–18:00 (10:00 h) | 45 min | 9:15 h |
| 06:30–12:45 und 13:15–16:00 | 15 min in der ersten Zeile | 8:45 h |

[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#4-ist-stunden-net_hours): die genauen Formeln und weitere Fälle.

<a id="bloecke-kappung"></a>
## Arbeitszeit-Blöcke und Kappung

Arbeitszeit-Blöcke legen fest, wann Zeit angerechnet wird: Was jenseits des Puffers vor dem ersten und nach dem letzten Block liegt, wird nicht angerechnet, und die Lücke zwischen zwei Blöcken, an beiden Rändern um den Puffer verkürzt, zählt nicht.

*Beispiel: Blöcke 08:00–12:00 und 15:00–16:00, Puffer 15 min, Hülle 07:45–16:15. Zeiteintrag 07:30–12:10: angerechnet ab 07:45, das Ende liegt noch im Puffer, Ist 4:25 h. Zeiteintrag 13:00–16:30: der Beginn in der Lücke bleibt, die Lücke (105 min) zählt nicht, das Ende wird auf 16:15 gekappt, Ist 1:30 h.*

| Fall | Gestempelt | Gespeichert | Lücke | Angerechnet | Nicht angerechnet |
| --- | --- | --- | --- | --- | --- |
| Durchgestempelt | 08:00–18:00 | 08:00–18:00 | 150 min | 7,50 h | 150 min |
| Ausstempeln um 12:05 | 08:00–12:05 | 08:00–12:05 | 0 min | 4,08 h | 0 min |
| Ganz in der Lücke | 12:30–14:30 | 12:30–14:30 | 120 min | 0,00 h | 120 min |
| Vor und nach der Hülle, dazu die Lücke | 07:00–19:00 | 07:45–18:15 | 150 min | 8,00 h | 240 min |
| Ganz vor der Hülle | 05:00–07:00 | 05:00–05:00 (Beginn = Ende) | 0 min | 0,00 h | 120 min |
| Durchgestempelt, 30 min Pause | 08:00–18:00 | 08:00–18:00 | 150 min | 7,00 h | 150 min |
| Werktag ohne Arbeitszeit-Block (Dienstag) | 09:00–12:00 | 09:00–09:00 (Beginn = Ende) | 0 min | 0,00 h | 180 min |

Die Tabelle rechnet mit den Blöcken Montag 08:00–12:00 und 15:00–18:00 (anders als im Bild) und 15 min Puffer; die Hülle reicht dann von 07:45 bis 18:15. Der Werktag ohne Block ist ein Dienstag, an dem der Vertrag keinen Block vorsieht.

**Puffer:** Vor dem ersten und nach dem letzten Block gilt ein Puffer, Standard 15 Minuten. **Hülle:** erster Block minus Puffer bis letzter Block plus Puffer; was außerhalb liegt, wird auf die Hülle verschoben, ganz außerhalb zählt 0 h. **Lücke:** die Zeit zwischen zwei Blöcken, an beiden Rändern um den Puffer verkürzt; ist sie höchstens doppelt so lang wie der Puffer, verschwindet sie. Ihre gestempelten Zeiten bleiben gespeichert. Bei einer Arbeitszeit im Wechsel gelten an jedem Tag die Blöcke der Woche, in die der Tag fällt.

> **Achtung:** Die Kappung ist die Voreinstellung der Anrechnung, keine Aussage darüber, was Arbeitszeit ist: Tatsächlich angeordnete oder geduldete Arbeit ist Arbeitszeit, die Praxisleitung sollte sie anerkennen. Ein Werktag, an dem Ihr Vertrag keinen Block vorsieht, zählt 0 h, bis die Zeit anerkannt wird. Die gestempelten Zeiten bleiben immer gespeichert. Keine Kappung gibt es an Wochenenden, an Feiertagen, an freien Sondertagen, für Mitarbeitende ohne Stundenzählung und bei Arbeitszeiten, die aus einer älteren Version stammen (ein Block je Tag ohne Pause): Dort bleibt ein Tag ohne Fenster ungekappt.

[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#41-arbeitszeit-blöcke-und-kappung): die genauen Formeln und weitere Fälle.

<a id="monatssaldo"></a>
## Monatssoll und Saldo „bis heute“

Der Monatssaldo ist Ist minus Soll; das Überstundenkonto addiert die Monatssalden und zieht ausgezahlte Stunden ab, und die Anzeige rechnet bis heute, wenn heute schon ausgestempelt wurde, sonst bis gestern.

*Beispiel: Januar und Februar entsprechen den Rechenbeispielen unten, März und April sind frei gewählte Beispielwerte. Die Linie ist das Überstundenkonto.*

| Schritt | Rechnung | Ergebnis |
| --- | --- | --- |
| Soll | 22 Werktage − 1 Feiertag − 4 Urlaubstage = 17 Tage × 8,00 h | 136,00 h |
| Ist | 14 Tage × 8,00 h + 3 Tage × 8,50 h | 137,50 h |
| Saldo | 137,50 h − 136,00 h | \+1,50 h |
| Monat mit einem Tag Überstundenausgleich (Beispiel Februar) | 19 Tage × 8,00 h gearbeitet, 1 Tag Ausgleich, Soll 20 × 8,00 h | −8,00 h |
| Überstundenkonto | Januar +1,50 h, Februar −8,00 h | Ende Januar +1,50 h · Ende Februar −6,50 h |

**Wann das Überstundenkonto beginnt:** Ist für ein Jahr ein Überstunden-Übertrag eingetragen (aus dem Jahresabschluss oder von der Praxisleitung), beginnt das Konto im Januar dieses Jahres mit dem Übertrag. Auch ein Übertrag mit 0 Überstunden ist so ein Beginn; erst „Übertrag löschen“ in der Vorjahresübernahme macht daraus wieder „kein Übertrag“. Gibt es für Sie gar keinen Übertrag, beginnt es mit dem Monat Ihres ersten Zeiteintrags – auch dann, wenn ein früherer Erster Arbeitstag eingetragen ist. Monatssaldo und Monatsbericht rechnen dagegen jeden Monat ab dem Eintritt, die Spalte `Überstunden (JTD)` der Benutzerverwaltung ab Jahresbeginn bzw. ab dem Eintritt (ohne Übertrag). Beginnt die Zeiterfassung erst nach dem Eintritt, weichen Konto und diese Werte deshalb voneinander ab.

| Beispiel: Eintritt 01.09.2026, erste Zeiteinträge im Oktober (Vollzeit, jeder Werktag 8 h) | Rechnung | Ergebnis |
| --- | --- | --- |
| Monatssaldo September (noch keine Zeiteinträge) | 0,00 h Ist − 22 Werktage × 8,00 h Soll | −176,00 h |
| Überstundenkonto Ende Oktober, ohne Übertrag | beginnt im Oktober, dem Monat des ersten Zeiteintrags; Oktober ±0,00 h | ±0,00 h |
| Spalte „Überstunden (JTD)“ der Benutzerverwaltung Ende Oktober | ab dem Eintritt: September −176,00 h, Oktober ±0,00 h | −176,00 h |
| Überstundenkonto Ende Oktober, Übertrag +10,00 h für 2026 eingetragen | \+10,00 h, September −176,00 h, Oktober ±0,00 h | −166,00 h |

[Technische Details zum Beginn des Überstundenkontos](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#18-beginn-des-überstundenkontos): Beginn mit und ohne Übertrag.

**Stichtag „bis heute“:** Live-Anzeigen rechnen Soll und Ist bis zum Stichtag, damit der Monat nicht am Ersten mit einem vollen Monats-Soll gegen ein leeres Ist beginnt. Heute zählt erst, wenn für heute ein ausgestempelter Zeiteintrag existiert, sonst ist der Stichtag gestern.

| Situation | Stichtag |
| --- | --- |
| Beispiel: Heute (11.03.) ist bereits ausgestempelt | 11\.03. |
| Beispiel: Heute (11.03.) ist noch nicht ausgestempelt | 10\.03. |

<a id="saldo-dashboard"></a>
### Wo sehe ich meinen Saldo?

Das `Dashboard` zeigt Ihre Zahlen bis zum Stichtag.

![Dashboard mit den Kacheln Monatssaldo und Überstundenkonto, die Ist minus Soll des Monats und den Stand des Kontos zeigen](/help/img/sr-dashboard.webp)

1. `Monatssaldo`: Ist minus Soll des laufenden Monats.
2. `Überstundenkonto`: Ihr Konto, also der jüngste Überstunden-Übertrag plus die Monatssalden seither, abzüglich ausgezahlter Stunden; ohne Übertrag ab dem Monat Ihres ersten Zeiteintrags.

<a id="saldo-admin"></a>
### Wo stelle ich als Praxisleitung den Stichtag um?

Im `Admin-Dashboard` steht über der Übersicht der Schalter `Soll`.

![Admin-Dashboard, Monatsübersicht: oben der Schalter „Soll: bis heute“, darunter die Tabelle mit Soll, Ist und Saldo je Person](/help/img/sr-admin.webp)

1. Wählen Sie bei `Soll` zwischen „bis heute“ und „Monatsende“.
2. Die Spalte `Saldo` rechnet danach bis zum Stichtag oder für den vollen Monat.

> **Gut zu wissen:** Datei-Exporte, Monatsjournal und Jahresabschluss rechnen immer den vollen Zeitraum ohne Stichtag, damit ein Beleg nie von einer Live-Anzeige abweicht.

[Technische Details zum Stichtag](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#74-saldo-stichtag-bis-heute-313): die genauen Formeln und weitere Fälle.

[Technische Details zum Monats-Soll](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#5-monats-soll): die genauen Formeln und weitere Fälle.

<a id="abwesenheiten"></a>
## Abwesenheiten

Jede Art von Abwesenheit wirkt anders auf Soll, Ist und Urlaubskonto; die Tabelle zeigt es für einen Tag mit 8,00 h Soll.

| Art | Soll | Ist | Saldo des Tages | Urlaubstage | Wirkung |
| --- | --- | --- | --- | --- | --- |
| Urlaub | 0,00 h | 0,00 h | ±0,00 h | 1 Tag | Soll sinkt, ein Urlaubstag wird verbraucht |
| Krank | 8,00 h | 8,00 h | ±0,00 h | 0 Tage | Soll bleibt, die Stunden zählen als Ist |
| Fortbildung | 8,00 h | 8,00 h | ±0,00 h | 0 Tage | Soll bleibt, die Stunden zählen als Ist |
| Bezahlte Freistellung | 0,00 h | 0,00 h | ±0,00 h | 0 Tage | Soll sinkt, kein Urlaubstag |
| Sonstiges (auch unbezahlt entschuldigt) | 0,00 h | 0,00 h | ±0,00 h | 0 Tage | Soll sinkt, kein Urlaubstag; ob die Zeit bezahlt wird, regelt der Vertrag |
| Überstundenausgleich | 8,00 h | 0,00 h | −8,00 h | 0 Tage | Soll bleibt, Ist ist 0: das Überstundenkonto sinkt |

Gebucht werden bei jeder Art außer Überstundenausgleich die Stunden des Tagessolls, bei einem halben Tag die Hälfte. Beim Überstundenausgleich ändern die eingetragenen Stunden das Konto nicht, es sinkt um das Tagessoll. Krank und Fortbildung zählen nur dort als Ist, wo auch ein Soll steht: An Wochenenden, Feiertagen und freien Sondertagen gibt es keine Gutschrift, an einem halben Feiertag die Hälfte und an einem verkürzten Tag höchstens das verkürzte Soll (siehe [Sondertage](#sondertage)). Unter den Abwesenheitsarten senkt nur der Überstundenausgleich das Überstundenkonto; im Modus mit festem Monats-Soll (siehe [Minijob](#minijob)) gelten eigene Regeln. Steht am selben Tag auch ein Zeiteintrag, gilt [Abwesenheit und Arbeit am selben Tag](#misch-tag).

Eigene Abwesenheitsgründe, die die Praxisleitung anlegt, rechnen immer wie die Art, auf der sie beruhen. „Kind krank“ rechnet wie Sonstiges (unbezahlt entschuldigt). Ist ein Grund als Kind-krank-Grund gekennzeichnet, zählt PraxisZeit seine Tage im Kalenderjahr wie Urlaubstage (ein halber Tag 0,5) und warnt, ohne zu sperren, sobald der Jahresanspruch überschritten ist (Standard 15 Tage, je Person änderbar).

[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#6-abwesenheits-typen-matrix): die genauen Formeln und weitere Fälle.

<a id="misch-tag"></a>
## Abwesenheit und Arbeit am selben Tag

Steht an einem Tag neben Krank oder Fortbildung auch ein Zeiteintrag, schreibt PraxisZeit nur den nicht gearbeiteten Rest des Tagessolls gut, und diese Gutschrift folgt jeder Änderung des Zeiteintrags.

Ein solcher Tag entsteht, wenn an einem Tag mit Abwesenheit ein Zeiteintrag erfasst wird oder die Praxisleitung im Monatsjournal an einem Tag mit Zeiteinträgen über „+“ eine Abwesenheit ergänzt. Wird eine Abwesenheit dagegen über den Abwesenheitskalender oder einen Antrag gebucht, ersetzt sie die Zeiteinträge dieses Tages.

| Fall (Tagessoll 8,00 h) | Rechnung | Gutschrift Krank | Saldo des Tages |
| --- | --- | --- | --- |
| Zeiteintrag 08:00–14:00, danach krank | 8,00 h − 6,00 h gearbeitet | 2,00 h | ±0,00 h |
| Ende danach auf 09:00 korrigiert | 8,00 h − 1,00 h gearbeitet | 7,00 h | ±0,00 h |
| Zeiteintrag danach gelöscht | nichts gearbeitet: volles Tagessoll | 8,00 h | ±0,00 h |
| Zeiteintrag 08:00–17:00 mit 30 min Pause, danach krank | 8,50 h gearbeitet, mehr als das Tagessoll | 0,00 h | \+0,50 h |

Neu gerechnet wird bei jedem Weg, der den Zeiteintrag ändert: Anlegen, Bearbeiten, Löschen, Ausstempeln, automatisches Schließen, Änderungsantrag, XLS-Import, Anerkennen und Arbeitszeit-Änderung. Das Änderungsprotokoll vermerkt jede Anpassung, z. B. „… an die geänderte Arbeitszeit des Tages angeglichen“. Bei Urlaub, bezahlter Freistellung und Sonstigem am selben Tag fällt nur der nicht gearbeitete Teil des Tagessolls weg; die gearbeitete Zeit bleibt Ist. Der Überstundenausgleich wird nicht angeglichen. Tage, deren Zeiteintrag sich nicht mehr ändert, bleiben, wie sie sind.

> **Gut zu wissen:** Liegt der Tag in einem abgeschlossenen Jahr, rechnet PraxisZeit zwar den Tag neu, den Übertrag ins Folgejahr aber nicht; es erscheint ein Hinweis (siehe [Jahresabschluss](#jahresabschluss)).

[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#17-misch-tage-abwesenheit-und-arbeit-am-selben-tag): die genauen Formeln und weitere Fälle.

<a id="urlaubskonto"></a>
## Urlaubskonto

Urlaub rechnet PraxisZeit in Tagen: Anspruch plus Übertrag minus genommene Tage ergibt den Rest, und ein freier Arbeitstag kostet genau einen Tag.

*Beispiel mit 2 Übertragstagen. Ohne Übertrag blieben nach 4 genommenen Tagen 26 Tage übrig, mit Übertrag 28.*

| Posten | Rechnung | Ergebnis |
| --- | --- | --- |
| Beispiel Vollzeit, ohne Übertrag | 30 Tage Anspruch − 4 Tage genommen | Rest 26 Tage |
| Beispiel mit Übertrag (wie im Diagramm) | 30 Tage Anspruch + 2 Tage Übertrag = 32 Tage Budget − 4 Tage genommen | Rest 28 Tage |
| Vorschlag beim Anlegen einer Person mit 3 Arbeitstagen pro Woche (überschreibbar) | 30 × 3 ÷ 5 | 18 Tage |
| Urlaub am 24.12. als „halber Feiertag“ | Tagesprinzip: halber Tag | 0,5 Tage |
| Beispiel: Eintritt am 15.04., Anspruch 30 Tage | 30 × (8 + 16/30) ÷ 12, also 8 volle Monate plus 16 von 30 Tagen im April | 21,3 Tage |
| Beispiel: Anspruch ab 01.11. von 24 auf 30 Tage erhöht | 24 × 10 ÷ 12 + 30 × 2 ÷ 12, je Abschnitt anteilig nach Monaten | 25 Tage |
| Frist für den Resturlaub aus 2026 (Einstellung der Praxis: 31.03.) | 31\. März des Folgejahres; ohne Einstellung keine Frist | 31\.03.2027 |
| Teilzeit Mo–Mi mit Stunden nach Tagen, eine ganze Urlaubswoche (Mo–Fr) | nur Tage mit Soll zählen | 3 Tage |

Ein Urlaubstag kostet einen Tag, egal wie lang der Tag laut Vertrag ist; ein Halbtag kostet 0,5. Wochenenden, Feiertage und Tage ohne Soll kosten nichts – auch dann nicht, wenn ein Tag erst nach der Buchung zum Feiertag oder zum freien 24./31.12. wird (die Buchung zählt dann 0; ist der freie Tag mit Anrechnung „Urlaub“ eingestellt, zieht PraxisZeit dafür genau einen Urlaubstag ab, siehe [Sondertage](#sondertage)). Bei Mitarbeitenden ohne Stundenzählung kostet jeder gebuchte Werktag einen Tag (ein halber Feiertag oder verkürzter Tag 0,5), Feiertage kosten nichts. 30 Tage Anspruch sind ein Beispiel für einen vertraglichen Anspruch. Die Eintritts-Rechnung ist die taggenaue Regel von PraxisZeit, beim Austritt gilt sie ebenso; gesetzliche und vertragliche Regeln können abweichen (siehe Mindesturlaub unten). Ändert die Praxisleitung den Anspruch über eine Arbeitszeit-Änderung ab einem Datum, zählt jeder Abschnitt des Jahres anteilig. Ab Oktober weist PraxisZeit darauf hin, wenn vom laufenden Jahr noch mindestens ein Urlaubstag offen ist.

**Frist für den Resturlaub:** PraxisZeit streicht keinen Urlaub; eine Frist ist nur ein Hinweis. Ohne Einstellung gibt es keine Frist. Die Praxisleitung kann in den Einstellungen Tag und Monat des Folgejahres festlegen (frühestens den 31. März) und bei einzelnen Personen ein eigenes Datum, das vorgeht, bis es vorbei ist. Ob Resturlaub tatsächlich verfällt, setzt nach der Rechtsprechung zu § 7 Abs. 3 BUrlG voraus, dass die Praxis ihre Mitarbeitenden rechtzeitig auf den drohenden Verfall hingewiesen und zum Urlaubnehmen aufgefordert hat; der Hinweis in PraxisZeit ersetzt das nicht.

**Urlaub über den Jahreswechsel:** Ist das Vorjahr noch nicht abgeschlossen, zählt sein Rest voraussichtlich schon mit, auch ein Minus. Beispiel Petra Schulz: Rest 2026 3 Tage, Anspruch 2027 30 Tage. Nimmt sie am 28. und 29.12.2026 frei, bleibt 1 Tag; 2027 kann sie 30 + 1 = 31 Tage verplanen. Nimmt sie am 05.01.2027 frei, ist das der Tag aus 2026, und es bleiben 30. Jeder Resttag lässt sich nur einmal verplanen: Tage, die das neue Jahr aus dem alten nimmt, fehlen im alten – auch nach dem Jahresabschluss. Im Urlaubskonto auf dem Dashboard steht der Übertrag erst mit dem Jahresabschluss; bis dahin zeigt ihn die Karte „Urlaub“ unter Abwesenheiten.

**Urlaub vor dem Start:** Hat die Praxis mitten im Jahr mit PraxisZeit begonnen, trägt die Praxisleitung die vorher genommenen Tage als Zahl nach. Sie zählen wie genommener Urlaub. Beispiel: 30 Tage Anspruch, 12,5 Tage vor dem Start, 5 Tage in PraxisZeit gebucht, Rest 30 − 12,5 − 5 = 12,5 Tage. Solange die Angabe fehlt, zählt der Rest dieses Jahres im nächsten noch nicht mit.

**Ein- und Austrittsjahr und gesetzlicher Mindesturlaub:** Im Jahr des Eintritts oder Austritts rechnet PraxisZeit den Anspruch immer anteilig (je Monat, angebrochene Monate taggenau). Das kann unter dem gesetzlichen Mindesturlaub liegen, etwa bei einem Eintritt bis 30.06. oder einem Austritt nach dem 30.06. nach erfüllter Wartezeit; dann gilt gesetzlich der volle Mindesturlaub (4 Wochen, bei 5 Arbeitstagen 20 Tage). Der Hinweis erscheint ebenso, wenn der eingetragene Jahresurlaub auch in einem ganzen Jahr unter 4 Wochen liegt. PraxisZeit **rechnet damit nicht**, sondern zeigt der Praxisleitung in der Benutzerverwaltung einen Hinweis mit dem Kennzeichen `Mindesturlaub`, den fehlenden Tagen und dem Grund. Geprüft werden das laufende und das nächste Jahr, nie Jahre mit Jahresabschluss; Mitarbeitende sehen den Hinweis nicht. Mit `Urlaub ergänzen` trägt die Praxisleitung die fehlenden Tage ein. Ergänzter Urlaub gilt genau für dieses Jahr, wird nicht anteilig gekürzt und zählt wie Jahresurlaub, auch beim Jahresabschluss; Ansehen, Ändern und Entfernen im Dialog `Vorjahresübernahme` unter „Ergänzter Urlaub“.

| Ein- und Austrittsjahr (5-Tage-Woche) | Rechnung | Ergebnis |
| --- | --- | --- |
| Eintritt 01.06., Anspruch 30 Tage | 30 × 7 ÷ 12 | 17,5 Tage |
| Gesetzlicher Mindesturlaub dazu (nur Hinweis an die Praxisleitung) | Wartezeit von 6 Monaten im Jahr erfüllt: 4 Wochen × 5 Arbeitstage; es fehlen 2,5 Tage | 20 Tage |
| Anspruch nach „Urlaub ergänzen“ mit 2,5 Tagen | 17,5 + 2,5, gilt nur für dieses Jahr | 20 Tage |
| Eintritt 01.09., Anspruch 30 Tage | 30 × 4 ÷ 12 | 10 Tage |
| Gesetzlicher Mindesturlaub dazu (Teilurlaub) | 20 × 4 ÷ 12 = 6,67, ab 0,5 aufgerundet; kein Hinweis | 7 Tage |
| Austritt 31.08., Anspruch 24 Tage, seit Jahren beschäftigt | 24 × 8 ÷ 12 | 16 Tage |
| Gesetzlicher Mindesturlaub dazu | Austritt nach dem 30.06.: voller Mindesturlaub 4 × 5; es fehlen 4 Tage | 20 Tage |

> **Achtung:** Der Hinweis ist keine Rechtsberatung. Zusatzurlaub (z. B. Schwerbehinderung, Jugendliche, Tarifvertrag) und Urlaub bei einem früheren Arbeitgeber im selben Jahr kennt PraxisZeit nicht. Bei einem Eintritt am 01.07. oder später besteht im Eintrittsjahr nur Teilurlaub.

<a id="urlaubskonto-dashboard"></a>
### Wo sehe ich meinen Resturlaub?

Das `Dashboard` zeigt Ihr Urlaubskonto.

![Dashboard-Kachel Urlaubskonto mit Budget, genommenen Urlaubstagen und Resturlaub in Tagen](/help/img/sr-urlaubskonto.webp)

1. `Urlaubskonto`: Budget (Anspruch plus Übertrag), genommene Tage und Resturlaub in Tagen.

[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#8-urlaubskonto): die genauen Formeln und weitere Fälle.

[Technische Details zum Mindesturlaub](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#811-hinweis-urlaubsanspruch-unter-dem-gesetzlichen-mindesturlaub-r2-d-01): Prüfregel und Gründe des Hinweises.

<a id="betriebsferien"></a>
## Betriebsferien

Betriebsferien bucht PraxisZeit für alle Teilnehmenden automatisch als Urlaub oder als bezahlte Freistellung; mit der Einstellung „Überzählige Betriebsferien als Überstundenabbau“ wird bei Mitarbeitenden mit Stundenzählung ein Schließtag Überstundenausgleich, sobald der Resturlaub seine Kosten nicht mehr deckt.

*Beispiel: 3 Tage Resturlaub vor einer Schließung von Montag bis Freitag, Einstellung eingeschaltet. Die Tage werden der Reihe nach gebucht.*

| Tag | Resturlaub vorher (nach Abzug des übrigen Urlaubs im Jahr) | Buchung | Resturlaub nachher |
| --- | --- | --- | --- |
| Mo | 3 Tage | Urlaub | 2 Tage |
| Di | 2 Tage | Urlaub | 1 Tag |
| Mi | 1 Tag | Urlaub | 0 Tage |
| Do | 0 Tage | Überstundenausgleich | 0 Tage |
| Fr | 0 Tage | Überstundenausgleich | 0 Tage |

| Fall | Rechnung | Ergebnis |
| --- | --- | --- |
| Überstundenkonto nach der Schließung | 2 Tage Überstundenausgleich × 8,00 h | −16,00 h |
| Einstellung aus | alle 5 Tage als Urlaub | Resturlaub −2 Tage |

Ein Schließtag kostet einen Urlaubstag, an einem halben Feiertag oder einem verkürzten Tag einen halben. PraxisZeit geht die Schließtage des Jahres der Reihe nach durch: Deckt der Resturlaub die Kosten des Tages, wird er Urlaub, sonst Überstundenausgleich. Auf Überstundenausgleich kann deshalb noch ein halber Urlaubstag folgen. Ist die Einstellung eingeschaltet, geht Privaturlaub vor: Er lässt sich bis zum Urlaubsbudget (Anspruch plus Übertrag, vor dem Jahresabschluss mit dem voraussichtlichen Rest aus dem Vorjahr) buchen, auch wenn die Betriebsferien schon eingetragen sind; die letzten Schließtage werden dann Überstundenausgleich. Sind Resttage schon für das nächste Jahr verplant, werden dafür keine Schließtage frei. Bei ausgeschalteter Einstellung zählen eingetragene Betriebsferien wie anderer Urlaub gegen den Resturlaub. Bei eingeschalteter Einstellung gilt außerdem: Ändert sich später der Jahresanspruch (ergänzter Urlaub, Übertrag, Jahresabschluss, Vertrag, Ein- oder Austritt), teilt PraxisZeit die Schließtage neu auf und meldet das („Betriebsferien neu aufgeteilt: …“) – die Reihenfolge der Eingaben spielt keine Rolle.

| Tag (Resturlaub 1,5 Tage, 24.12. als halber Feiertag, Einstellung eingeschaltet) | Resturlaub vorher | Buchung | Resturlaub nachher |
| --- | --- | --- | --- |
| Mo 21.12. | 1,5 Tage | Urlaub | 0,5 Tage |
| Di 22.12. | 0,5 Tage | Überstundenausgleich | 0,5 Tage |
| Mi 23.12. | 0,5 Tage | Überstundenausgleich | 0,5 Tage |
| Do 24.12. (halber Feiertag, kostet 0,5 Tage) | 0,5 Tage | Urlaub | 0 Tage |

**Nachbuchen, wenn sich etwas ändert:** Liegen Betriebsferien schon im Kalender, bucht PraxisZeit Schließtage nach denselben Regeln nach, wenn ein Tag erst später dazugehört: wenn der Erste Arbeitstag vorverlegt oder der Letzte Arbeitstag nach hinten verschoben wird („Betriebsferien im geänderten Beschäftigungszeitraum nachgebucht: …“) oder eine Person mit Erstem Arbeitstag in der Vergangenheit angelegt wird, wenn eine Arbeitszeit-Änderung einem Schließtag ein Soll gibt („Betriebsferien an Tagen mit neuem Soll nachgebucht: …“, auch beim Löschen einer Änderung und in der Vorschau des Dialogs) und wenn ein Feiertag in den Betriebsferien wegfällt. Wird der Beschäftigungszeitraum kürzer, entfallen Schließtage außerhalb; private Abwesenheiten bleiben. Tage mit erfasster Arbeitszeit bleiben beim Nachbuchen frei; nach einer Arbeitszeit-Änderung kommt ein Schließtag, den die Praxisleitung gelöscht hat, nicht zurück. Das gilt auch für vergangene Tage; in abgeschlossenen Jahren erscheint nur ein Hinweis.

| Teilzeit Mo–Do je 8 h, Betriebsferien Mo 12.04.–Fr 16.04.2027 | Rechnung | Urlaub in den Betriebsferien |
| --- | --- | --- |
| Betriebsferien eingetragen | der Freitag hat kein Soll und wird nicht gebucht | 4 Tage |
| Danach Arbeitszeit-Änderung ab 01.04.2027: auch freitags 8 h | der Freitag hat jetzt Soll und wird nachgebucht | 5 Tage |

Wer teilnimmt, legt die Praxisleitung je Person mit dem Häkchen „Nimmt an Betriebsferien teil“ fest, unabhängig von der Rolle. Wird das Häkchen nachträglich gesetzt, bucht PraxisZeit alle Betriebsferien offener Jahre im Beschäftigungszeitraum, auch vergangene; wird es entfernt, fallen die Betriebsferien ab morgen weg, heutige und vergangene bleiben. Verliert ein Schließtag durch eine Arbeitszeit-Änderung sein Soll, fällt seine Buchung weg (er kostete ohnehin nichts). Gebucht wird nicht an Wochenenden, Feiertagen, Tagen ohne Tagessoll (bei Mitarbeitenden ohne Stundenzählung zählt jeder Werktag), freien Sondertagen, Tagen außerhalb Ihrer Beschäftigung und Tagen, an denen schon eine andere Abwesenheit steht. Beim Anlegen einer Schließung ersetzt die Buchung Zeiteinträge an diesen Tagen (mit Eintrag im Änderungsprotokoll); beim späteren Speichern oder Nachbuchen bleiben Tage mit Zeiteintrag frei. Die Einstellung ist standardmäßig aus; schalten Sie sie ein, müssen die Betriebsferien einmal erneut gespeichert werden, damit die Tage neu aufgeteilt werden. Wer die Schließung als bezahlte Freistellung buchen lässt, verbraucht keinen Urlaub. Die Aufteilung gilt nur für Mitarbeitende mit Stundenzählung; alle anderen bekommen an als Urlaub gewerteten Schließtagen immer Urlaub.

> **Achtung:** PraxisZeit bucht, was eingestellt ist. Ob ein Vorgriff auf künftigen Urlaub (Minus-Urlaub) oder ein Überstundenabbau zulässig ist, regeln Arbeitsvertrag und Betriebsvereinbarung; für Schließtage, die nicht durch Urlaub gedeckt sind, trägt die Praxis grundsätzlich das Vergütungsrisiko (§ 615 BGB). Im Zweifel fragen Sie eine Fachanwältin oder einen Fachanwalt für Arbeitsrecht.

[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#94-betriebsferien-über-jahresurlaub-hinaus--überstundenausgleich-314): die genauen Formeln und weitere Fälle.

[Technische Details zum Buchen und Nachbuchen](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#91-werwas-wird-gebucht): welche Tage gebucht werden.

<a id="feiertage"></a>
## Feiertage

An einem Feiertag ist das Soll 0 und ein Urlaubstag kostet nichts; die gesetzlichen Feiertage Ihres Bundeslands legt PraxisZeit für jedes Jahr an, in dem es Daten gibt.

| Fall | Rechnung | Ergebnis |
| --- | --- | --- |
| Dezember 2025, Vollzeit in Hessen, noch ohne Feiertage | 23 Werktage × 8,00 h | Soll 184,00 h |
| Derselbe Monat nach dem Nachtrag (25. und 26.12. Feiertag) | 21 Werktage × 8,00 h | Soll 168,00 h |
| Urlaub Montag bis Freitag gebucht, danach eigener Feiertag am Mittwoch | der Feiertag kostet keinen Urlaubstag | 4 Tage |
| Krank an einem Feiertag | kein Soll, keine Gutschrift | Saldo ±0,00 h |

**Nachtrag für frühere Jahre:** PraxisZeit legt die gesetzlichen Feiertage beim Start und jede Nacht um 03:05 an – für das laufende und das nächste Jahr und für jedes Jahr vom frühesten bis zum spätesten Datenbestand (Zeiteinträge, Abwesenheiten, Erster Arbeitstag), in dem noch gar keine gesetzlichen Feiertage stehen. Das betrifft vor allem nachgetragene Monate aus dem Vorjahr oder einen XLS-Import alter Monate. Beim Start und nachts bleiben Jahre, die schon gesetzliche Feiertage haben, unverändert; das Speichern des Bundeslands legt die gesetzlichen Feiertage aller Jahre neu an. Eigene Feiertage bleiben immer erhalten. Abgeschlossene Jahre füllt der automatische Lauf nicht; dafür unter `Einstellungen` → `Feiertage` das Bundesland erneut speichern, PraxisZeit weist dann auf den veralteten Übertrag hin.

**Feiertag in einer Abwesenheit:** Wird ein Tag erst nach der Buchung zum Feiertag (eigener Feiertag, Bundesland gewechselt, Feiertag nachgetragen), bleibt die Abwesenheit im Kalender stehen, kostet aber keinen Urlaubstag und schreibt nichts gut. Fällt umgekehrt ein Feiertag mitten in einem gebuchten Urlaub, einer Krankheit oder einer anderen Abwesenheit weg, steht der Tag ohne Buchung und mit vollem Tagessoll da. PraxisZeit bucht dort nicht von selbst nach, sondern nennt nach dem Speichern die betroffenen Personen mit Datum (bei vielen die ersten zehn); die Praxisleitung entscheidet, was gebucht wird. Betriebsferien bucht PraxisZeit an solchen Tagen selbst neu (siehe [Betriebsferien](#betriebsferien)).

> **Gut zu wissen:** Arbeitszeit, die an einem nachgetragenen Feiertag erfasst ist, zählt weiter als Ist. Bei Arbeitszeit-Blöcken bleibt die Kappung solcher Einträge, bis sie neu gespeichert werden.

[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#16-feiertage): Nachtrag der Feiertage und Feiertage in Abwesenheiten.

[Technische Details zum Urlaub an Feiertagen](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#82-verbrauch-tagesprinzip): nachträglich freie und weggefallene Feiertage.

<a id="sondertage"></a>
## Sondertage und verkürzte Tage

Der 24. und 31.12. sowie frei gewählte verkürzte Tage verändern das Soll und die Kosten eines Urlaubstags, nicht aber Ihre gestempelte Zeit.

| 24\.12. eingestellt als | Tagessoll bei 8 h pro Tag | Urlaubskonto |
| --- | --- | --- |
| Arbeitstag | 8,00 h | 1 Tag |
| Halbtag (halber Feiertag) | 4,00 h | 0,5 Tage |
| Frei, Anrechnung Urlaub | 0,00 h | Kein Urlaub zu buchen; 1 Tag wird automatisch vom Urlaubskonto abgezogen |
| Frei, Anrechnung Bezahlte Freistellung | 0,00 h | Kein Urlaub zu buchen; 0 Tage werden abgezogen |
| Verkürzt auf 4 Stunden | 4,00 h | 0,5 Tage |

| Fall | Soll | Ist | Saldo |
| --- | --- | --- | --- |
| Krank am 24.12., verkürzt auf 4 Stunden | 4,00 h | 4,00 h | ±0,00 h |

Bei „Verkürzt auf X Stunden“ gilt das Tagessoll als Höchstgrenze: Wer an dem Tag ohnehin weniger Soll hat, behält es, bei 3 h Tagessoll und einer Grenze von 4 Stunden bleibt es bei 3,00 h. Ein Urlaubstag kostet an einem verkürzten Tag trotzdem für alle 0,5 Tage. Dieselbe Regel gilt für Tage, die Sie unter `Verkürzte Tage` in den Einstellungen eintragen, zum Beispiel Rosenmontag. Ein Feiertag geht vor, am Wochenende wirkt ein verkürzter Tag nicht. Ob ein betriebsfreier Tag auf den Urlaub angerechnet werden darf, regeln Arbeitsvertrag und Betriebsübung. Beim [festen Monats-Soll](#minijob) bleibt das Soll des Monats gleich; ein freier 24. oder 31.12. schreibt dafür die geplanten Stunden gut, wie ein Feiertag.

**Nachträglich umgestellt:** Stellen Sie den 24. oder 31.12. auf „Frei“, nachdem dort schon Urlaub gebucht ist, bleibt die Buchung stehen, zählt aber 0. Bei Modus „Frei“ mit Anrechnung „Urlaub“ kostet der Tag dann genau einen Urlaubstag – auch wenn dort vorher nur ein halber Tag gebucht war.

| Urlaub am 24.12., danach umgestellt | Rechnung | Urlaubskonto |
| --- | --- | --- |
| Ganzer Urlaubstag gebucht, danach „Frei“ mit Anrechnung „Urlaub“ | die Buchung zählt 0, der freie Tag kostet genau einen Urlaubstag | 1 Tag |
| Halber Urlaubstag gebucht, danach „Frei“ mit Anrechnung „Urlaub“ | die Buchung zählt 0, der freie Tag kostet genau einen Urlaubstag | 1 Tag |
| Ganzer Urlaubstag gebucht, danach „Frei“ mit Anrechnung „Bezahlte Freistellung“ | die Buchung zählt 0 | 0 Tage |

> **Gut zu wissen:** Ändern Sie einen verkürzten Tag, die Einstellung für den 24./31.12. oder einen Feiertag, bucht PraxisZeit die betroffenen Betriebsferien neu und prüft die Aufteilung in Urlaub und Überstundenausgleich. In bereits abgeschlossenen Jahren erscheint nur ein Hinweis.

[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#122-sondertage-2412--3112-146): die genauen Formeln und weitere Fälle.

<a id="minijob"></a>
## Minijob und Mindestlohn

Für Minijobs mit Arbeitszeitkonto warnt PraxisZeit nur, ohne zu sperren, wenn die Plusstunden eines Monats die Hälfte der vereinbarten Monatszeit übersteigen oder Guthaben älter als zwölf Monate wird. Es zählt der Monat, in dem die Stunden entstanden sind; ein Jahresabschluss macht sie nicht jünger.

| Fall | Rechnung | Ergebnis |
| --- | --- | --- |
| Beispiel: 10 h pro Woche vereinbart, 66 h erfasst | Monatszeit 10 × 13 ÷ 3 = 43,33 h; Grenze 21,67 h; Plusstunden 66 − 43,33 = 22,67 h | Warnung |
| Beispiel: festes Monats-Soll 40 h, Eintritt am 16.04. | 40 h × 15 ÷ 30 Kalendertage im April | Soll April 20,00 h |

| Gültig ab | Mindestlohn |
| --- | --- |
| Gesetzlicher Mindestlohn ab 01.01.2026 | 13,90 € pro Stunde |
| Gesetzlicher Mindestlohn ab 01.01.2027 | 14,60 € pro Stunde |

Die vereinbarte Monatszeit ist, wenn nichts anderes hinterlegt ist, die Wochenstundenzahl mal 13 geteilt durch 3. Die Warnungen blockieren nie das Stempeln oder Buchen und gelten, sofern die Stunden zur Mindestlohnhöhe vergütet werden; PraxisZeit speichert keine Lohndaten und zeigt den Mindestlohn nur zur Information an. Mit festem Monats-Soll gilt die vereinbarte Monatszeit als Soll des Monats, bei Eintritt oder Austritt im Monat anteilig nach Kalendertagen. In diesem Modus schreiben ein Feiertag, ein freier 24. oder 31.12., Urlaub und bezahlte Freistellung an einem geplanten Arbeitstag die geplanten Stunden dem Ist gut; Sonstiges (unbezahlt) senkt stattdessen das Soll um die geplanten Stunden; Krank und Fortbildung zählen wie sonst als Ist. Übersteigt das Ist die vereinbarte Monatszeit, warnt PraxisZeit ebenfalls. Minijob-Einstellungen gelten immer ab dem Monatsersten.

**Festes Monats-Soll in Wochen:** Wochenbericht und Wochenübersicht teilen das Monats-Soll nach Kalendertagen auf die Wochen auf. Die Wochen ergeben zusammen genau das Monats-Soll, keine Woche hat ein negatives Soll. Eine unbezahlte Freistellung mindert das Soll der Woche, in der sie liegt; was eine Woche nicht selbst tragen kann, geht zulasten anderer Wochen desselben Monats. Gespeichert wird dabei nichts; Überstundenkonto und Jahressaldo rechnen ungerundet.

| Festes Monats-Soll 40 h, Februar 2027, geplant Mo, Mi, Fr je 3 h | Rechnung | Soll |
| --- | --- | --- |
| Woche 1 (01.–07.02.), unbezahlt frei | 40 h × 7 ÷ 28 Tage = 10,00 h, minus 9,00 h geplante Stunden | 1,00 h |
| Woche 2 (08.–14.02.) | 40 h × 7 ÷ 28 Tage | 10,00 h |
| Woche 3 (15.–21.02.) | 40 h × 7 ÷ 28 Tage | 10,00 h |
| Woche 4 (22.–28.02.) | 40 h × 7 ÷ 28 Tage | 10,00 h |
| Monat Februar, gleich der Summe der Wochen | 40,00 h − 9,00 h | 31,00 h |

**Ausgezahlte Stunden:** Trägt die Praxisleitung für einen Monat ausgezahlte Stunden ein, sinkt nur das Überstundenkonto um diese Stunden. Ist, Soll und Monatssaldo bleiben, wie sie sind. Beispiel: Soll 40:00 h, Ist 52:05 h, ausgezahlt 12:05 h. Der Monatssaldo bleibt +12:05 h, das Überstundenkonto steht wie am Ende des Vormonats. Die drei Warnungen rechnen ohne die ausgezahlten Stunden. Liegt der Monat vor einem Übertrag, etwa aus einem abgeschlossenen Jahr, ändert sich das heutige Konto erst, wenn der Übertrag erneuert wird. Das gilt für alle Mitarbeitenden mit Stundenzählung.

[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#10-minijob--milog-arbeitszeitkonto): die genauen Formeln und weitere Fälle.

[Technische Details zum festen Monats-Soll](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#105-baustein-2b--festes-monats-soll-use_fixed_monthly_target): Monat, Wochen und Fehltage.

<a id="ohne-stundenzaehlung"></a>
## Mitarbeitende ohne Stundenzählung

Ist bei einer Person „Stundenzählung aktiv“ ausgeschaltet, rechnet PraxisZeit für sie kein Soll, kein Ist und keinen Saldo, zählt aber Urlaub in Tagen.

| Mitarbeitende ohne Stundenzählung | Rechnung | Ergebnis |
| --- | --- | --- |
| Soll im Juni 2026 | Tagessoll immer 0 | 0,00 h |
| Ist im Juni 2026, an 22 Tagen je 8 h gestempelt | gestempelte Zeit zählt nicht als Ist | 0,00 h |
| Monatssaldo und Überstundenkonto | kein Ist, kein Soll | ±0,00 h |
| Urlaub Montag bis Freitag | jeder gebuchte Werktag ist ein Urlaubstag | 5 Tage |
| Urlaub am 24.12. als „halber Feiertag“ | halber Tag | 0,5 Tage |

Die Zeiteinträge bleiben als Tageszeilen sichtbar (Stempeluhr, Journal, Exporte) und werden nach dem Arbeitszeitgesetz geprüft. Ist und Saldo stehen auf allen Flächen bei 0 bzw. „—“, etwa im Monats- und Wochenbericht, im Admin-Dashboard, im Monatsjournal und in den Summenzeilen der Exporte. Urlaub und Krank zählen in Tagen: ein ganzer Tag 1, ein halber Tag 0,5, ein halber Feiertag oder verkürzter Tag 0,5; Feiertage kosten nichts. Anspruch, Übertrag und Jahresabschluss rechnen wie bei allen anderen. Betriebsferien werden nie als Überstundenausgleich gebucht; als Urlaub gewertete Betriebsferien sind für sie immer Urlaub. Arbeitszeit-Blöcke kappen nicht.

> **Gut zu wissen:** Gemeint sind Personen, deren Stunden nicht gezählt werden sollen; mit der Befreiung nach § 18 ArbZG hat der Schalter nichts zu tun. Beide Einstellungen sind unabhängig voneinander. Gilt die Stundenzählung erst ab einem Datum, entscheidet PraxisZeit je Tag nach dem Vertrag, der an diesem Tag galt.

[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#121-ohne-stundenzählung-track_hours--false): die genauen Formeln und weitere Fälle.

<a id="jahresabschluss"></a>
## Jahresabschluss

Der Jahresabschluss friert Ihren Überstundensaldo und Ihren Resturlaub zum 31.12. als Übertrag ins Folgejahr ein, und ein erneuter Abschluss überschreibt ihn, auch von Hand angepasste Überträge.

Beispiel: Vollzeit mit 30 Tagen Anspruch, im Dezember 2025 eine Stunde Mehrarbeit und 4 genommene Urlaubstage.

| Situation | Überstunden-Übertrag | Urlaubs-Übertrag |
| --- | --- | --- |
| Erster Abschluss 2025 | \+1,00 h | 26 Tage |
| Nach nachträglicher Änderung (+1,00 h) erneut abgeschlossen | \+2,00 h | 26 Tage |

**Vor dem Abschluss:** Offene Stempel nachtragen. Ein Zeiteintrag ohne Ende zählt im Übertrag mit 0 Stunden; der Dialog nennt solche Einträge. Fehlt bei Personen der [Urlaub vor dem Start](#urlaubskonto), tragen Sie ihn ebenfalls vorher nach, sonst geht ein zu hoher Resturlaub ins Folgejahr über. Sind mehrere Jahre offen, schließen Sie sie der Reihe nach ab: Der Übertrag nimmt nur den Rest des abgeschlossenen Jahres und dessen eigenen Übertrag mit.

Ändert sich ein abgeschlossenes Jahr nachträglich, zum Beispiel durch einen stornierten Urlaub, rechnet PraxisZeit den Übertrag nicht von selbst neu, sondern weist auf den veralteten Übertrag hin. Mit einem erneuten Jahresabschluss übernehmen Sie die neuen Werte. Wird ein Jahresabschluss gelöscht, entfernt PraxisZeit nur die Überträge, die ein Abschluss angelegt hat; von Hand eingetragene Überträge bleiben stehen, solange kein Abschluss sie überschrieben hat. Der Abschluss gilt für alle aktiven Mitarbeitenden und schließt auch Mitarbeitende ohne Stundenzählung ein, für sie zählt der Resturlaub.

**Fest ist nur der Übertrag:** Er bleibt stehen, bis der Abschluss neu erstellt wird. Die Auswertungen des alten Jahres rechnen weiter mit den geänderten Daten und können deshalb vom Übertrag abweichen. Als abgeschlossen gilt ein Jahr, sobald ein Jahresabschluss den Übertrag ins Folgejahr angelegt hat; ein nur von Hand eingetragener Übertrag schließt kein Jahr ab. Ändert sich danach etwas in diesem Jahr, rechnet PraxisZeit den Übertrag nie von selbst neu, sondern zeigt einen Hinweis. Das gilt auch für genehmigte Urlaubs- und Änderungsanträge, einen geänderten ersten oder letzten Arbeitstag, Zeiteinträge (Anlegen, Ändern, Löschen, XLS-Import, Anerkennen) und die dabei angeglichene Gutschrift einer Abwesenheit am selben Tag. Von selbst bucht PraxisZeit in abgeschlossenen Jahren nichts nach: Betriebsferien werden dort nicht nachgebucht oder neu aufgeteilt, Feiertage nicht nachgetragen, und der Hinweis zum Mindesturlaub prüft sie nicht.

[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#11-jahresabschluss--carryover): die genauen Formeln und weitere Fälle.
