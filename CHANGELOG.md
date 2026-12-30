# Changelog

## [1.30.2] - 2026-12-30

> **Vor dem Update eine Datensicherung ziehen.** Eine Migration läuft beim ersten Start
> (`085_max_hours_reason`, zwei neue, leere Spalten für die Begründung bei mehr als 10 Stunden).
> Ein Schema-Downgrade auf 1.30.1 bricht ab, solange solche Begründungen erfasst sind; zurück geht es
> dann nur über die Sicherung. Nach dem Update können bei Minijobs auf Arbeitszeitkonto **erstmals
> Hinweise auf überfällige Stunden** erscheinen, auch für alte Stunden. Das ist richtig, siehe unten.
> Einen Jahresabschluss müssen Sie deswegen nicht wiederholen.

### ✨ Neu

- **Mehr als 10 Stunden am Tag lassen sich mit einer Begründung erfassen.** Bisher lehnte PraxisZeit das Eintragen, Bearbeiten und Genehmigen ab, auch wenn die Zeit geleistet war. Jetzt fragt es nach einer Begründung (mindestens 10 Zeichen) und speichert damit. Bei Mitarbeitenden wird aus einem solchen Eintrag für heute ein Änderungsantrag, der erst mit der Genehmigung gilt; für vergangene Tage steht das Feld im Antrag. Die Verwaltung speichert direkt mit Begründung. Fehlt sie in einem Antrag, gibt die genehmigende Person sie ein; die Sammelgenehmigung lässt solche Anträge offen und nennt den Grund an der Karte. Ausstempeln geht wie bisher auch über 10 Stunden, dort ist die Begründung freiwillig und lässt sich am selben Tag nachtragen; eine schon gespeicherte Begründung ändern Mitarbeitende nur per Antrag. Sinkt der Tag auf 10 Stunden oder weniger, weil ein Eintrag gekürzt, verschoben oder gelöscht wird, entfällt die Begründung. **Wichtig:** Die Begründung dokumentiert die Überschreitung, sie macht sie nicht automatisch zulässig. Ob ein außergewöhnlicher Fall nach § 14 ArbZG vorliegt, entscheidet die Praxis. Für Jugendliche, Schwangere und Stillende gelten engere Grenzen, die PraxisZeit nicht prüft.
- **Begründung in den Auswertungen.** Journal, Anträge und die Tageszeilen in Monatsreport und Jahresreport „Detailliert“ (Excel, ODS, PDF, Spalte „Bemerkung“) nennen sie als „Mehr als 10 Stunden: …“. Die Auswertung „Höchstarbeitszeit und Pausenausnahmen“ zeigt sie je Tag und zählt Tage ohne Begründung, das Änderungsprotokoll führt sie unter der Quelle „Mehr als 10 Stunden begründet“.
- **Einstellung „Eigene Anträge von Administratoren“.** Gibt es mehrere Administratoren, genehmigt eigene Änderungs- und Urlaubsanträge weiterhin eine andere Person. Wer das nicht möchte, schaltet unter Einstellungen „Administratoren dürfen eigene Anträge selbst genehmigen“ ein (Standard: aus). Eine eigene Ausnahme von der Pflicht-Pause bleibt davon ausgenommen. Das Umschalten steht im Änderungsprotokoll.
- **Administratoren bearbeiten ihr eigenes Journal direkt.** Unter Zeiterfassung → „Journal“ ändern, ergänzen, löschen und anerkennen sie eigene Einträge bis einschließlich heute, ohne sich selbst einen Antrag zu stellen. Bisher bot das eigene Journal auch ihnen nur einen Antrag an; direkt ging es im Tab „Einträge“, im Admin-Dashboard und über die Benutzerverwaltung. Jede Änderung wird protokolliert. Für Mitarbeitende ändert sich nichts.

### 🔧 Geändert

- **Eigener Antrag, zweite Person nötig:** Die Meldung nennt jetzt den direkten Weg über das eigene Journal bzw. „Abwesenheiten“ und bleibt an der Antragskarte stehen, statt nach einigen Sekunden zu verschwinden. Das gilt für jeden Grund, aus dem sich ein Änderungs- oder Urlaubsantrag nicht genehmigen lässt, auch in der Sammelgenehmigung.
- **Arbeitszeit-Blöcke über 10 Stunden:** Der Hinweis im Plan sagt jetzt, dass ein Eintrag nach diesem Plan beim Erfassen von Hand eine Begründung braucht.
- **Datenauskunft (Art. 15 und 20 DSGVO):** Die Begründungen zu § 3, § 4 und § 10 ArbZG sind jetzt vollständig enthalten. In der Auskunft fehlte bisher die Pausen-Begründung, im eigenen Datenexport fehlten alle.

### ⚠️ Geänderte Hinweise nach dem Update

Zeiteinträge, Salden, Überstundenkonten und Überträge ändern sich nicht. Anders sind nur die Hinweise zur 12-Monats-Frist bei Minijobs mit Arbeitszeitkonto (§ 2 Abs. 2 MiLoG):

- **Alte Stunden zählen auch nach einem Jahresabschluss mit ihrem wirklichen Alter.** Bisher behandelte PraxisZeit das ganze übernommene Guthaben so, als wäre es im Dezember entstanden. Stunden aus dem Januar 2025 galten damit erst nach Dezember 2026 als überfällig statt nach Januar 2026. Jetzt nennt der Hinweis den Monat, aus dem sie stammen, zum Beispiel „Konto-Stunden aus 01/2025 (6:00 h) überfällig“. **Bei manchen Praxen erscheinen dadurch erstmals „überfällig“-Hinweise für alte Stunden.** Bitte prüfen Sie diese Konten: Die Frist gilt für Stunden, die nicht schon mit dem laufenden Lohn bezahlt sind.
- **Junges Guthaben löst nach dem Jahresabschluss keinen Dauerhinweis mehr aus.**
- **Übertrag von Hand:** Weicht er vom berechneten Stand ab, gilt er als neuer Anfang, und PraxisZeit kennt den Entstehungsmonat seiner Stunden nicht. Der Hinweis nennt sie dann „mit unbekanntem Entstehungsmonat“ und bittet, sie von Hand zu prüfen.

### 🐛 Behoben

- **Monatspfeile im Monatsjournal springen nicht mehr (Nachtrag zu 1.30.0).** In Monaten mit nicht angerechneter Zeit schoben die Knöpfe zum Anerkennen die Pfeile noch zur Seite. Sie stehen jetzt in einer eigenen Zeile unter der Monatsauswahl. Die Monatsauswahl hat eine feste Breite, und eine ein- oder ausgeblendete Bildlaufleiste verschiebt die Seite nicht mehr.
- **Admin-Dashboard auf dem Handy:** Die Wochenauswahl passt in die Breite des Bildschirms, „Heute“ steht darunter.
- **Monatsjournal auf dem Handy:** Beim Bearbeiten und Ergänzen fehlten Beginn, Ende und Pause, weil diese Spalten auf schmalen Bildschirmen ausgeblendet sind. Die Felder stehen jetzt in einer eigenen Zeile darunter.
- **Doppelte Anträge aus der Zeiterfassung:** Wird aus einem Eintrag ein Antrag (Pausenausnahme, mehr als 10 Stunden), lehnt PraxisZeit einen zweiten ab, solange der erste offen ist. Bisher entstanden zwei Anträge für denselben Eintrag, und es galt der zuletzt genehmigte.

## [1.30.1] - 2026-12-29

> **Vor dem Update eine Datensicherung ziehen.** Eine Migration läuft beim ersten Start
> (`084_vacation_taken_before`, eine neue, leere Spalte). Ein Schema-Downgrade auf 1.30.0 bricht ab,
> solange Tage unter „Urlaub vor dem Start“ eingetragen sind; zurück geht es dann nur über die
> Sicherung. Nach dem Update bitte zwei Dinge erledigen: **Urlaub vor dem Start nachtragen, bevor Sie
> das Jahr abschließen** (nur wenn der Hinweis erscheint), und die **Frist für Resturlaub** einstellen,
> falls Ihre Praxis mit dem 31.03. arbeitet (beides unten).

### ✨ Neu

- **Urlaub vor dem Start von PraxisZeit nachtragen (#627).** Wer PraxisZeit mitten im Jahr eingeführt hat, sah bisher einen zu hohen Resturlaub, weil das Programm den vorher genommenen Urlaub nicht kennt. Admin-Dashboard und Benutzerverwaltung nennen jetzt die Zahl der Personen, bei denen diese Angabe fehlt. „Urlaub nachtragen“ öffnet eine Liste für alle: Tage eintragen, „Übrige: nichts genommen (0)“, einmal speichern. Gefragt wird nach Personen, die mehr als 31 Tage nach Jahresbeginn oder nach ihrem Eintritt angelegt wurden. Die Angabe einer einzelnen Person steht unter „Vorjahresübernahme“. Die Tage zählen als genommener Urlaub; Benutzerverwaltung, Urlaubskonto und Jahresberichte nennen sie als „davon vor dem Start“, im Kalender entstehen keine Einträge. Der Jahresabschluss weist auf fehlende Angaben hin. Ist das Jahr schon abgeschlossen: Tage nachtragen und den Abschluss erneut erstellen. Jede Änderung steht im Änderungsprotokoll, die Tage auch im eigenen Datenauszug.
- **Urlaub über den Jahreswechsel (#627).** Der Resturlaub des Vorjahres zählt im neuen Jahr schon vor dem Jahresabschluss mit, auch ein Minus. Wer für 2026 noch 3 Tage hat und den 28. und 29. Dezember frei nimmt, kann den dritten Tag schon jetzt für den 5. Januar beantragen. Jeder Resttag lässt sich nur einmal verplanen, auch nach dem Jahresabschluss. Die Karte „Urlaub“ nennt den voraussichtlichen Rest und die Tage, die schon für das nächste Jahr verplant sind.
- **Prüfen und absenden (#628).** Vor jedem Antrag zeigt PraxisZeit, was er ändert: Urlaubstage je Jahr, Überstundenkonto und bei Änderungsanträgen die Werte vorher und danach. „Weiter“ zeigt die Auswirkung, erst „Antrag absenden“ schickt den Antrag an die Verwaltung; „Zurück“ behält die Eingaben. Ein Überstundenkonto im Minus, andere offene Anträge oder Zeiten, die die Genehmigung löscht, führen zu einem Hinweis, nicht zu einer Sperre. Lässt sich der Antrag so nicht genehmigen, steht der Grund schon da. Ist die Vorschau nicht erreichbar, hilft „Erneut prüfen“ oder „Trotzdem absenden“. Direkte Buchungen ohne Genehmigung und Buchungen der Verwaltung laufen wie bisher.
- **Offener Urlaub aus dem Vorjahr.** Das Urlaubskonto der Mitarbeitenden nennt auch im neuen Jahr, wie viele Tage aus dem Vorjahr noch offen sind: bis zur Frist, ohne Frist das ganze Jahr.
- **Vorjahresübernahme mit Vorschlag.** Ist noch nichts eingetragen und das Vorjahr vorbei, zeigt der Dialog den berechneten Stand zum 31.12. (Überstunden und Resturlaub); „Berechnete Werte übernehmen“ trägt ihn ein. Der Dialog warnt außerdem, dass Speichern das Überstundenkonto am 01.01. neu beginnen lässt, auch mit 0 Stunden.

### 🔧 Geändert

- **Keine feste Frist mehr zum 31.03.** PraxisZeit hat Resturlaub nie gestrichen, die Hinweise nannten aber immer den 31.03. als Verfallsdatum. Eine Frist erscheint jetzt nur noch, wenn Sie eine einstellen: unter Einstellungen → „Resturlaub aus dem Vorjahr“ für die ganze Praxis (frühestens der 31.03.) oder bei einer Person im Feld „Resturlaub nehmen bis“ (bisher „Resturlaub verfällt am“). Das Datum bei der Person geht vor, bis es vorbei ist. **Bitte prüfen:** Wer weiter mit dem 31.03. arbeitet, trägt ihn einmal ein.
- **Urlaubsanträge in einem schon abgeschlossenen Jahr.** Wurde ein Jahr vor dem 31.12. abgeschlossen, können Mitarbeitende für heute und künftige Tage trotzdem einen Antrag stellen. Vergangene Tage und Buchungen ohne Genehmigung bleiben gesperrt.
- **Genehmigen eines Urlaubsantrags:** Teilt PraxisZeit dabei Betriebsferien neu auf, sieht die Verwaltung den Hinweis dazu jetzt auch hier.
- **Reicht der Urlaub nicht, nennt die Meldung das Jahr und die Tage,** die etwas kosten: bei direkter Buchung, Urlaubsantrag und Änderungsantrag.
- **Jahre der Reihe nach abschließen.** Ist das Jahr davor noch offen, bitten Jahresabschluss und Admin-Dashboard, zuerst dieses abzuschließen. Sonst fehlt dessen Resturlaub im Übertrag.
- **„Überzählige Betriebsferien als Überstundenabbau“:** Die Aufteilung rechnet den voraussichtlichen Rest aus dem Vorjahr mit und folgt Änderungen ins offene Folgejahr. Bucht eine Person Urlaub, werden nur noch ihre eigenen Schließtage neu aufgeteilt, nicht mehr die aller Mitarbeitenden. Sind Tage aus dem Rest schon für das nächste Jahr verplant, lässt sich im alten Jahr kein weiterer Urlaub auf Kosten der Betriebsferien buchen; bisher konnte daraus ein Minus im neuen Jahr werden. Bestehende Aufteilungen ändern sich erst bei der nächsten Buchung oder Änderung des Urlaubskontos.
- **Datenauskunft (Art. 15 DSGVO):** Die Liste der Datenkategorien nennt jetzt auch ausgezahlte Stunden, Überträge aus dem Vorjahr, ergänzten Urlaub und Urlaub vor dem Start. Ausgezahlte Stunden, Überträge und ergänzter Urlaub waren in den Daten schon enthalten.

### ⚠️ Geänderte Zahlen nach dem Update

Die folgenden Korrekturen ändern Zahlen in Auswertungen, auch für vergangene Jahre. Zeiteinträge und gespeicherte Überträge ändern sich nicht. Das Überstundenkonto ändert sich nur im ersten Punkt, das Urlaubskonto erst, wenn Sie Urlaub vor dem Start nachtragen. **Bitte neu erstellen:** den Jahresreport „Classic“ (Excel), wenn Sie dessen StundenSaldo weiterverwenden, und die ArbZG-Auswertungen „Ersatzruhetage“ und „24-Wochen-Durchschnitt“ für Ihre Unterlagen.

- **Festes Monats-Soll (Minijob) mit freiem 24. oder 31.12.:** Steht einer der Tage auf „Frei“, schreibt PraxisZeit die an diesem Tag geplanten Stunden jetzt gut, wie an einem gesetzlichen Feiertag. Bisher entstanden Minusstunden. Dezember-Ist, Monatssaldo und Überstundenkonto steigen entsprechend, auch in zurückliegenden Jahren. Beispiel: donnerstags 4 Stunden geplant, beide Tage frei: Dezember 2026 +8:00 h. Die Zahl der Urlaubstage bleibt gleich. **Bitte prüfen:** Ist ein betroffenes Jahr schon abgeschlossen, den Jahresabschluss erneut erstellen, damit der Übertrag stimmt.
- **Karte „Urlaub“:** „Noch verplanbar“ enthält den voraussichtlichen Rest aus dem Vorjahr, solange dieses noch nicht abgeschlossen ist, auch ein Minus.
- **Jahresreport „Classic“ (Excel): Der StundenSaldo stimmt jetzt für alle mit dem Monatsbericht überein.** Urlaub oder Krankheit am halben oder verkürzten 24./31.12. wurde mit dem vollen Tag abgezogen (bei einem 8-Stunden-Tag bis zu 4 Stunden zu viel Plus). Fortbildung, Sonstiges, bezahlte Freistellung und das feste Monats-Soll (Minijob) fehlten; dadurch stand zum Beispiel je Fortbildungstag ein Minus von 8 Stunden. Personen ohne Stundenzählung bekamen ein Plus in Höhe ihrer gestempelten Zeit. Der Aufbau des Blatts bleibt. Die Zeile „erbrachte Stunden“ heißt jetzt „erbrachte Stunden + Gutschrift“, und vier Hinweise unter der Tabelle erklären die Rechnung. Das Überstundenkonto im selben Blatt, die ODS-Datei und alle anderen Berichte zeigten schon den richtigen Saldo.
- **Abwesenheiten außerhalb der Beschäftigung zählen in keiner Jahresübersicht mehr.** Krankheit, Fortbildung, Überstundenausgleich, Sonstiges und bezahlte Freistellung vor dem ersten oder nach dem letzten Arbeitstag zählten in der Jahresübersicht (Admin-Dashboard und Dashboard) und in den Jahresreports weiter mit, im Monatsbericht nicht. Der Jahresreport „Classic“ zählte dort auch Urlaub: in der ODS-Datei bei den Urlaubsstunden, in der Excel-Datei bis November beim Resturlaub.
- **Durchschnitte nach § 3 und § 6 ArbZG: Abwesenheitstage zählen anteilig.** Ein halber Abwesenheitstag zählt als halber Werktag, ein Abwesenheitstag mit Arbeit mindestens mit der gearbeiteten Zeit (8 Stunden = 1 Werktag). Bisher fiel der ganze Tag heraus, die gearbeiteten Stunden aber nicht; der Schnitt war dadurch zu hoch. Die Spalte „Werktage“ kann jetzt Nachkommastellen zeigen.
- **24-Wochen-Durchschnitt (§ 3 ArbZG):** Der Zeitraum umfasst genau 168 Tage bis einschließlich Stichtag. Bisher waren es 169.
- **Ersatzruhetage (§ 11 ArbZG): Ein Ruhetag gleicht auch über den Jahreswechsel nur einen Einsatz aus.** Er steht jetzt im Bericht des alten und des neuen Jahres beim selben Einsatz. Bisher konnte ein fehlender Ruhetag in beiden Berichten verschwinden. Außerdem zählt der Einsatztag bei der Frist mit, wie es das Gesetz verlangt; sie endet damit einen Tag früher als bisher angezeigt (Dienst am 25.12.2026: Frist bis 18.02.2027). Berichte vergangener Jahre können deshalb andere Verstöße zeigen als früher. **Bitte prüfen:** den Bericht des vergangenen Jahres, vor allem wenn um den Jahreswechsel an Feiertagen und Sonntagen gearbeitet wurde.
- **Abwesenheitsstunden je Tag in Excel, ODS und PDF gleich gerundet.** Ein Kranktag mit 8:15 Stunden stand in Excel als 8.25h, in ODS und PDF als 8.2h. Jetzt überall mit bis zu zwei Stellen.

### 🐛 Behoben

- **Doppelklick erzeugt keinen zweiten Antrag.** Kamen zwei Urlaubsanträge gleichzeitig an, konnten beide gespeichert werden.
- **Wochenansicht über den Jahreswechsel:** KW 53 nennt ausgezahlte Stunden nur noch, wenn das Überstundenkonto in dieser Woche wirklich sinkt. Bisher standen sie auch dort, wenn der Übertrag ins neue Jahr noch nicht erneuert war.
- **Jahresabschluss nennt Zeiteinträge ohne Ende.** Der Dialog listet Einträge des gewählten Jahres, bei denen das Ende fehlt, mit Name, Datum und Beginn. Sie zählen im Übertrag mit 0 Stunden: bitte vorher ausstempeln oder das Ende nachtragen. Der Abschluss bleibt möglich und wiederholt den Hinweis.
- **Veralteter Übertrag wird an mehr Stellen gemeldet.** Der Hinweis „Jahresabschluss … bereits erfolgt“ erscheint jetzt auch, wenn Sie Änderungsanträge für Abwesenheiten oder Urlaubsanträge in einem abgeschlossenen Jahr genehmigen und wenn Sie den ersten oder letzten Arbeitstag ändern, ohne dass Betriebsferien eingetragen sind. Schließt PraxisZeit einen vergessenen Eintrag erst nach dem Jahresabschluss automatisch, steht der Hinweis in der Karte „Automatisch geschlossene Einträge“, bis Sie das Jahr erneut abschließen. Bei der Sammelgenehmigung von Änderungsanträgen kommt er einmal statt einmal je Antrag.
- **Admin-Dashboard: keine Zahlen des alten Zeitraums mehr.** Nach einem Wechsel von Monat, Woche oder Jahr erscheint die Ladeanzeige, bis die neuen Werte da sind, bei einem Fehler ein Hinweis mit „Erneut laden“. Das gilt auch für das Detailfenster. Wer nach Speichern, Löschen oder Anerkennen sofort eine andere Person öffnet, sieht dort keine Einträge der vorigen Person mehr.
- **Admin-Dashboard, Detailfenster:** In der Wochenansicht zeigt es auch beim ersten Öffnen den Monat, in dem die Woche beginnt (am 01.01.2027 in KW 53 also Dezember statt eines leeren Januars). „Neuer Eintrag“ schlägt in einem anderen Monat dessen letzten Tag vor. Bezahlte Freistellung heißt dort „Bez. Freistellung“ statt „Sonstiges“.
- **Jahresübersicht im Admin-Dashboard:** Die neuen Spalten „Sonstiges“ und „Bez. Freistellung“ machen „Gesamt“ nachvollziehbar. Sind Krankheitstage ausgeblendet, steht dort „ohne Krankheitstage“. Personen ohne Stundenzählung zeigen bei Überstunden „—“ statt „+0:00“.
- **Jahresfelder in Admin-Dashboard und Jahresreport:** Beim Eintippen erscheinen keine Fehlermeldungen mehr, ein geleertes Feld bleibt leer. „Abschluss löschen“ und der Export sind gesperrt, bis ein Jahr zwischen 2000 und 2100 eingetragen ist.
- **ArbZG-Auswertungen:** Wird die Auswahl während der Prüfung geändert, erscheint nicht mehr das Ergebnis der alten Auswahl neben dem neuen Jahr.
- **Urlaubscountdown:** Während eines laufenden Urlaubs steht dort „Dein Urlaub läuft!“ statt jeden Tag „Heute beginnt dein Urlaub!“; an Feiertagen und Wochenenden im Urlaub zählt er nicht mehr auf den nächsten Tag. Verschiebt ein genehmigter Änderungsantrag einen einzelnen Urlaubstag, zeigt er kein Ende mehr, das vor dem Beginn liegt.
- **Dashboard über den Jahreswechsel:** Bleibt die Seite offen, lädt der erste Stempel im neuen Jahr auch Urlaub und Jahresübersicht neu.
- **Änderungsprotokoll: neue Stempel nach einer Korrektur durch die Verwaltung.** Änderte die Verwaltung die Zeiten eines Eintrags oder genehmigte sie einen Änderungsantrag dazu, speicherte das Protokoll als neue tatsächliche Stempel (Beginn, Ende, nicht angerechnete Minuten) noch die alten. Bei einer reinen Notizänderung konnte es außerdem Zeiten nennen, die nie gespeichert wurden. Zeiteinträge, Überstundenkonto und die alten Werte im Protokoll waren richtig. Bereits geschriebene Protokollzeilen bleiben, wie sie sind: Das Protokoll ist gegen nachträgliche Änderung geschützt.

## [1.30.0] - 2026-12-29

> **Vor dem Update eine Datensicherung ziehen.** Eine Migration läuft beim ersten Start
> (`083_overtime_payouts`, neue, leere Tabelle). Zurück auf 1.29.0 geht nur über diese Sicherung:
> ein Schema-Downgrade bricht ab, sobald ausgezahlte Stunden eingetragen sind. Nach dem Update
> bitte zwei Dinge prüfen: Urlaubsanspruch nach einer früheren Änderung der Arbeitstage (#629) und
> einen versehentlich für das laufende Jahr erstellten Jahresabschluss (beides unten).

### ✨ Neu

- **„Stunden auszahlen“.** In der Benutzerverwaltung lässt sich je Person und Monat eintragen, wie viele Stunden ausgezahlt wurden. Sie werden vom Überstundenkonto abgezogen; Ist, Soll und Monatssaldo bleiben unverändert, weil die Stunden gearbeitet wurden. Liegt der Monat vor einem Übertrag (z. B. in einem abgeschlossenen Jahr), ändert sich das heutige Konto erst, wenn der Übertrag erneuert wird. Gedacht vor allem für Minijobs mit Arbeitszeitkonto: Mehrstunden aus einem unvorhersehbaren Bedarf, die direkt bezahlt werden, landen so nicht auf dem Konto. Der Dialog schlägt das Plus des Monats vor, nennt die Obergrenze und warnt, wenn der Grund „Verdienstgrenze überschritten (Minijob)“ in mehr als zwei Monaten innerhalb von zwölf Monaten eingetragen ist. Die MiLoG-Hinweise (50 %, Monatszeit, 12-Monats-Frist) rechnen ohne die ausgezahlten Stunden. Dashboard, Monatsjournal, Admin-Dashboard und die Exporte (XLSX, ODS, PDF) nennen die ausgezahlten Stunden, sobald welche eingetragen sind; jede Änderung steht im Änderungsprotokoll. Ohne Eintrag ändert sich keine Zahl.

### 🐛 Behoben

- **Verlauf der Arbeitszeit: Zeile „Korrigieren“ (#629).** Im Dialog „Arbeitszeit anpassen…“ lässt sich jetzt jede Zeile des Verlaufs berichtigen, nicht nur die früheste. Das Formular zeigt die Werte der Zeile, das Datum bleibt; Vorschau, Bestätigung und die Regeln für rückwirkende Verkürzungen gelten wie bei jeder Änderung, der frühere Stand steht im Änderungsprotokoll. Bisher meldete PraxisZeit für ein belegtes Datum nur „existiert bereits“.
- **Zu wenig Urlaub nach einer Änderung der Arbeitstage vor Version 1.22.0 (#629).** Wer vor dem Update auf 1.22.0 z. B. von 4 auf 5 Arbeitstage gewechselt ist, konnte in dieser Verlaufszeile weiter den alten Urlaubsanspruch stehen haben (24 statt 30 Tage), weil der Dialog den Anspruch damals noch nicht kannte. Der Verlauf weist jetzt an solchen Zeilen darauf hin. **Bitte einmal prüfen:** Benutzerverwaltung → „Arbeitszeit anpassen…“ bei allen, deren Arbeitstage geändert wurden, bevor Ihre Praxis auf 1.22.0 oder neuer aktualisiert hat (1.22.0 erschien am 04.11.2026), und die falsche Zeile bei Bedarf mit „Korrigieren“ berichtigen. Falsch kann auch die Zeile vor dem Wechsel sein (wenn der Anspruch damals schon angepasst war); jüngere Zeilen mit dem alten Wert sind ebenfalls zu korrigieren. PraxisZeit ändert keinen Anspruch von selbst.
- **Woche über den Jahreswechsel: Überstundenkonto stand auf dem Übertrag des neuen Jahres.** War der Übertrag für das neue Jahr schon vorhanden (früher Jahresabschluss oder Resturlaub von Hand), zeigten Wochenbericht und Wochenübersicht in den letzten Dezembertagen ihn statt des aktuellen Stands. Am 1. Januar zeigte der Jahressaldo 0:00 statt des Übertrags.
- **Jahresreport „Classic“: „Vorjahr“ nennt den gespeicherten Übertrag.** Bisher wurde der Wert neu gerechnet und konnte der Zeile „Überstunden / Minusstunden“ widersprechen, etwa bei einem von Hand eingetragenen Übertrag.
- **Wochenbericht: voraussichtlicher Saldo zum Jahresende fehlte in der Woche über den Jahreswechsel.** Endet die laufende Woche erst im neuen Jahr (z. B. 28.12.2026–03.01.2027), zeigte der Wochenbericht im Admin-Dashboard bis zum 31.12. den voraussichtlichen Überstundensaldo zum 31.12. nicht an, obwohl noch Freizeitausgleich geplant war. Monatsbericht und Mitarbeiter-Dashboard waren nicht betroffen; gespeicherte Daten und alle übrigen Zahlen ändern sich nicht.
- **Monats- und Wochenauswahl: Pfeile springen nicht mehr.** Beim Wechsel vom aktuellen in einen anderen Zeitraum erschien „Heute“ und verschob die Pfeile unter dem Mauszeiger. Am Computer und Tablet ist der Platz für „Heute“ jetzt immer reserviert; mehrfaches Zurückklicken geht ohne Nachfassen.

### 🔧 Geändert

- **Jahresabschluss: Jahr im Dialog wählen, neuer Abschluss ersetzt den alten.** „Jahresabschluss“ im Admin-Dashboard fragt jetzt, welches Jahr abgeschlossen werden soll (laufendes Jahr und fünf davor, nichts vorgewählt). Bisher galt das Jahr der Jahresübersicht, anfangs also das laufende; so konnte im Frühjahr versehentlich das laufende statt des vergangenen Jahres abgeschlossen werden. Gibt es für das gewählte Jahr schon einen Abschluss, nennt der Dialog ihn; der neue ersetzt ihn vollständig, auch die Übernahmen inzwischen deaktivierter Mitarbeitender. Mit dem Schalter „Überzählige Betriebsferien als Überstundenabbau“ teilt PraxisZeit beim erneuten Abschließen und beim Löschen auch die Betriebsferien des Jahres neu auf; sind spätere Jahre schon abgeschlossen, nennt es sie. **Bitte prüfen:** Wurde ein noch laufendes Jahr abgeschlossen, bleibt dieser Abschluss bestehen, bis Sie ihn löschen („Abschluss {Jahr} löschen“) oder dasselbe Jahr nach seinem Ende neu abschließen.

## [1.29.0] - 2026-12-27

> **Vor dem Update eine Datensicherung ziehen.** Drei Migrationen laufen beim ersten Start
> (`080_wh_change_rotation`, `081_vacation_supplements`, `082_user_last_seen_notice`). Zurück auf
> 1.28.x geht nur über diese Sicherung: ein Schema-Downgrade bricht ab, sobald eine Arbeitszeit im
> Wechsel oder ergänzter Urlaub eingetragen ist. Keine macOS-Pakete mehr (Umzug siehe unten).

### ✨ Neu

- **Arbeitszeit im Wechsel alle N Wochen (#613).** „Arbeitszeit anpassen…“ bietet bei „Nach Tagen“ und „Nach Arbeitsblöcken“ den Schalter „Im Wechsel alle N Wochen“ (2–12 Wochen) mit Stichtag für Woche 1 und eigenen Tagesstunden bzw. Blöcken je Woche. Soll, Gutschrift bei Krankheit, Kappung, Urlaub und alle Berichte nutzen an jedem Tag die Werte der Zykluswoche dieses Tages; der Saldo pendelt bei planmäßiger Arbeit nicht mehr. Berichte nennen den Wechsel (PDF-Kurzform: „Ø 30,0 h im Wechsel über 2 Wochen ab 14.12.2026: Woche 1 34,0 h, Woche 2 26,0 h“; Bildschirm, Excel und ODS nennen je Woche Tagesplan bzw. Blöcke), die Benutzerliste zeigt das Mittel („Ø 30,0 h (Wechsel 2 Wochen)“), „Meine Arbeitszeit“ im Profil alle Wochen mit der laufenden, die Teamübersicht den Vermerk „Woche k von N“. Personen im Wechsel lassen sich in der Teamübersicht nicht ziehen (Blöcke nur im Dialog). Beim Anlegen einer Person gibt es keinen Wechsel (erst anlegen, dann „Arbeitszeit anpassen…“); der Urlaubsanspruch ändert sich nicht von selbst (Vorschlag 30 × Ø Arbeitstage ÷ 5). Grenze: nur für einen festen Rhythmus – frei von Woche zu Woche verteilte Arbeit bildet der Wechsel nicht ab; Schichtpläne im Wechsel (#607) ändern das Soll weiterhin nicht. **Migration 080** (`working_hours_changes.rotation`); ohne Wechsel ändert sich keine Zahl.
- **Hinweis „Urlaubsanspruch unter dem gesetzlichen Mindesturlaub“ mit „Urlaub ergänzen“.** PraxisZeit rechnet den Urlaub im Ein- und Austrittsjahr anteilig nach Monaten; das kann unter dem gesetzlichen Mindesturlaub nach dem Bundesurlaubsgesetz liegen (z. B. Austritt nach dem 30.06. nach erfüllter Wartezeit: gesetzlich voller Jahresurlaub; Eintritt bis 30.06.). Die Benutzerverwaltung zeigt solche Fälle in einem gelben Kasten (Kennzeichen „Mindesturlaub“) mit eingetragenem und gesetzlichem Wert, den fehlenden Tagen und dem Grund; ebenso als kurze Einblendung (Jahr und fehlende Tage, mit Verweis auf die Benutzerverwaltung) nach dem Anlegen einer Person, nach dem Ändern von erstem/letztem Arbeitstag und nach einer Arbeitszeit-Änderung. Der gesetzliche Wert wird kaufmännisch gerundet angezeigt und ungerundet verglichen; Lücken unter 0,05 Tagen gelten als Rundung und lösen keinen Hinweis aus; die genannten fehlenden Tage passen zu den angezeigten Werten („eingetragen 3,2 Tage, gesetzlich 3,3 Tage – es fehlen 0,1 Tage“, „es fehlt 1 Tag“), der Vorschlag in „Urlaub ergänzen“ ebenso. Geprüft werden das laufende und das nächste Jahr, nie Jahre mit Jahresabschluss; Mitarbeitende sehen den Hinweis nicht. Der Knopf „Urlaub ergänzen“ schlägt die fehlenden Tage vor (änderbar); gespeichert wird erst nach Bestätigung, mit Eintrag im Änderungsprotokoll („Urlaub ergänzt“), danach erscheint eine kurze Bestätigung (bleibt eine Unterschreitung, mit Verweis auf den Hinweis in der Benutzerverwaltung); erlaubt sind Schritte von 0,1 Tagen (andere Werte lehnt der Server mit deutschem Hinweis am Feld ab, statt still zu runden). Im Dialog „Vorjahresübernahme“ zeigt der Abschnitt „Ergänzter Urlaub“ je Jahr Tage, Notiz und letzte Änderung (wann, von wem); für offene Jahre lässt sich der Wert ändern oder (nach Rückfrage) entfernen, für das laufende und nächste Jahr auch ohne Hinweis ergänzen. Der Hinweis „Mindesturlaub“ aktualisiert sich nach dem Speichern sofort; in die Notiz gehören keine Gesundheitsangaben. Der eigene Datenauszug (Profil → Daten exportieren) enthält den ergänzten Urlaub. Ergänzte Tage gelten genau für dieses Jahr, werden nicht anteilig gekürzt und zählen wie Jahresurlaub (Urlaubskonto, Planung, Berichte, Exporte, Jahresabschluss). Die Prüfung folgt §§ 3–5 BUrlG (4 Wochen je Jahr; Eintritt am 01.07. oder später: im Eintrittsjahr Teilurlaub, BAG 17.11.2015 – 9 AZR 179/15; Teilurlaub ab 0,5 Tagen aufgerundet). Zusatzurlaub (Schwerbehinderung, Jugendliche, Tarifvertrag) und Urlaub eines früheren Arbeitgebers kennt PraxisZeit nicht; der Hinweis ist keine Rechtsberatung. **Migration 081** (Tabelle `vacation_supplements`); ein Downgrade bricht ab, solange ergänzter Urlaub eingetragen ist. Zahlen: siehe unten.

- **„Übertrag löschen“.** Im Dialog „Vorjahresübernahme“ lässt sich ein von Hand eingetragener Übertrag jetzt mit Rückfrage löschen. Ein eingetragener Übertrag ist immer ein Startpunkt des Überstundenkontos zum 01.01. – auch mit 0 Überstunden; bisher ließ er sich nicht mehr entfernen, „0“ eintragen stellte den Zustand ohne Übertrag nicht wieder her. Überträge aus dem Jahresabschluss entfernt weiterhin nur „Abschluss löschen“ im Admin-Dashboard. Von Hand eingetragene Überträge aus der Zeit vor 1.12.3 gelten technisch als Jahresabschluss-Übertrag: einmal unverändert speichern, danach lassen sie sich löschen (nicht bei Überträgen aus einem Jahresabschluss anwenden). Das Löschen steht im Änderungsprotokoll der Person.

- **Jahresgruß für die Praxisleitung (einmalig).** Beim ersten Öffnen nach dem Update sieht jede Person mit Verwaltungsrolle einmal ein kurzes Fenster: Dank fürs erste Jahr mit PraxisZeit, Hinweis aufs Jahresende und die Auswertungen und ein Feld für Feedback, das sich direkt abschicken lässt (über den vorhandenen Weg „Fehler melden / Feedback“; mitgesendet werden nur technische Angaben – Version, Betriebssystem und Installationsart des Servers, Zeitpunkt, eine zufällige Kennung der Installation, falls hinterlegt die Lizenzkennung – und auf Wunsch eine E-Mail-Adresse; kein Protokoll, keine Daten aus der Zeiterfassung; die Nachricht ist nicht öffentlich, lesen können der Entwickler und das Kundenkonto der Praxis im PraxisZeit-Portal). Mitarbeitende sehen es nie, ebenso nicht unter „Login als“; es erscheint nicht zusammen mit der Willkommens-Tour und ab dem 01.03.2027 gar nicht mehr. Ob es gesehen wurde, merkt sich PraxisZeit je Konto auf dem Server (neues Feld, Migration 082), also auch auf anderen Geräten nur einmal.

### ⚠️ Geänderte Zahlen nach dem Update

Folgende Korrekturen ändern angezeigte Werte bestehender Daten. Eingefrorene Jahresabschlüsse (Überträge) ändern sich in keinem Fall; wo die Anzeige eines abgeschlossenen Jahres abweicht, lässt sich der Jahresabschluss bei Bedarf wiederholen.

- **Feiertage in Jahren vor der Installation.** Betroffen: nur Installationen mit Zeiten, Abwesenheiten oder Eintrittsdatum in einem Jahr, für das noch gar keine gesetzlichen Feiertage angelegt waren (z. B. nachgetragener Dezember des Vorjahres, XLS-Import alter Monate). Wann: beim ersten Start nach dem Update. Wie viel: an jedem nachgetragenen Feiertag sinkt das Soll je Person um ihr Tagessoll, Monatssaldo und Überstundenkonto steigen um denselben Betrag (Beispiel Vollzeit Hessen, Dezember: 168 h statt 184 h Soll); dort gebuchter Urlaub kostet keinen Urlaubstag mehr. Abgeschlossene Jahre füllt der automatische Lauf nicht (nur Hinweis im Server-Protokoll) – nachtragen über Einstellungen → Feiertage → Bundesland erneut speichern.
- **Urlaub an nachträglich soll-freien Tagen.** Betroffen: Personen mit Urlaub auf einem Tag, der nach der Buchung Feiertag wurde (eigener Feiertag, Bundesland-Wechsel, nachgetragene Feiertage) oder auf einem 24./31.12., der auf „Frei“ steht. Wann: sofort nach dem Update, in allen Jahren. Wie viel: „genommen“ sinkt und der Resturlaub steigt um 1 Tag je solchem Urlaubstag (0,5 bei einem halben Tag), die Urlaubsstunden entsprechend. Ausnahme: ist der 24./31.12. auf „Frei“ mit Anrechnung „Urlaub“ eingestellt, kostet der Tag genau einen Urlaubstag – ein dort gebuchter **halber** Urlaubstag zählt dann 1 statt 0,5 Tage.
- **Festes Monats-Soll (Minijob).** Betroffen: Personen mit festem Monats-Soll. Wann: ab dem Update. Wie viel: Überstundenkonto, Jahressaldo und Verlauf rechnen ungerundet und verschieben sich um wenige Hundertstelstunden (bisher bis 0,005 h je Monat Abweichung, z. B. 34,28 statt 34,32 h nach 11 Monaten). Im Wochenbericht und in der Wochenübersicht des Dashboards ergibt die Summe der Wochen jetzt genau das Monats-Soll (vorher z. B. 46,46 h Wochensumme bei 40,00 h Monats-Soll nach einer Woche unbezahlter Freistellung); gespeichert wird dabei nichts.
- **Personen ohne Stundenzählung.** Betroffen: Personen, die nie Stundenzählung hatten. Wann: sofort. Wie viel: Monats- und Wochenbericht, Admin-Dashboard, Monatsjournal und die Summenzeilen der Exporte (XLSX/ODS/PDF) zeigen Ist und Saldo 0 statt der gestempelten Zeit (vorher z. B. „Saldo Monat +55,78 h“, obwohl das Überstundenkonto 0 war); das Admin-Dashboard zeigt „—“. Überstundenkonto, Urlaub und Jahresabschlüsse ändern sich nicht.
- **Abwesenheit und Arbeit am selben Tag (Misch-Tag).** Betroffen: nur Tage, deren Zeiteintrag nach dem Update geändert, gelöscht, ausgestempelt, per Antrag geändert, automatisch geschlossen oder per XLS-Import ergänzt wird. Wie viel: die Gutschrift der Abwesenheit wird dann auf den nicht gearbeiteten Rest des Tagessolls neu berechnet (Beispiel: Tagessoll 8 h, Eintrag 08–14 Uhr, Krank 2 h, Ende auf 09:00 korrigiert → Krank jetzt 7 h statt Tagessaldo −5 h). Bestehende Tage ändern sich nicht von selbst.
- **Betriebsferien nach einer Feiertagsänderung.** Betroffen: Mandanten mit Betriebsferien, in denen früher ein Feiertag lag, der inzwischen weggefallen ist (eigener Feiertag gelöscht/verschoben, Bundesland gewechselt), sowie mit eingeschaltetem „Überzählige Betriebsferien als Überstundenabbau“. Wann: nicht beim Update selbst. Fällt ein Feiertag nach dem Update weg, bucht die Feiertagsänderung den Schließtag sofort nach. Ein schon vor dem Update weggefallener Feiertag wird nur nachgebucht, wenn die Betriebsferien einmal unverändert gespeichert werden — spätere Feiertagsänderungen buchen nur ihre eigenen Tage, Urlaubsbuchungen und die beim Start bzw. um 03:05 nachgetragenen gesetzlichen Feiertage teilen nur neu auf. Abgeschlossene Jahre nie. Wie viel: je weggefallenem Feiertag in Betriebsferien eine neue Schließtag-Buchung je Teilnehmer:in (bei „zählt als Urlaub“ Urlaub −1 Tag, sonst bezahlte Freistellung; Monatssaldo und Überstundenkonto + Tagessoll; als Überstundenausgleich bleibt der Saldo gleich); bei eingeschaltetem Überstundenabbau wird bei der nächsten Neuaufteilung im Jahr je frei gewordenem Urlaubstag ein Schließtag von Überstundenausgleich auf Urlaub umgebucht (Resturlaub −1 Tag, Überstundenkonto + Tagessoll).
- **Zeiteinträge, die über die Schnittstelle mit nur einer Uhrzeit bearbeitet wurden.** Betroffen: nur Einträge ganz vor oder hinter den Arbeitszeit-Blöcken, die ohne Oberfläche mit nur einem neuen Beginn oder Ende bearbeitet wurden (die Formulare schicken immer beide Zeiten). Wann: beim nächsten Speichern des Eintrags oder der nächsten Neukappung, nicht beim Update. Wie viel: das Ist des Tages sinkt um die zu viel angerechnete Zeit außerhalb der Blöcke.
- **Betriebsferien mit „Überzählige Betriebsferien als Überstundenabbau“ nach einer Änderung des Urlaubsanspruchs.** Betroffen: nur Mandanten mit eingeschaltetem Schalter (Standard aus), deren Aufteilung Urlaub/Überstundenausgleich nach einer früheren Anspruchsänderung (Urlaubstage oder Arbeitstage per Arbeitszeit-Änderung, von Hand eingetragener Übertrag, Jahresabschluss, erster/letzter Arbeitstag) nicht mehr stimmt. Wann: nicht beim Update selbst, sondern beim nächsten Auslöser im Jahr (Privaturlaub, Speichern einer Schließung, Feiertagsänderung, eine der genannten Anspruchsänderungen); sofort erreicht man den richtigen Stand, indem man die Betriebsferien des Jahres einmal unverändert speichert. Abgeschlossene Jahre nie. Wie viel: je umgebuchtem Schließtag ändern sich bei der Person Resturlaub um 1 Tag und Überstundenkonto um ein Tagessoll (mehr Anspruch: Überstundenausgleich wird Urlaub; weniger Anspruch: Urlaub wird Überstundenausgleich statt negativem Resturlaub).
- **Ein- oder Austritt nach eingetragenen Betriebsferien verschoben.** Betroffen: Personen, deren erster Arbeitstag nach dem Update vorverlegt oder deren letzter Arbeitstag nach hinten verschoben wird, wenn im neu abgedeckten Zeitraum Betriebsferien liegen, sowie neu angelegte Personen mit erstem Arbeitstag in der Vergangenheit (nachgebucht wird nur bei Teilnahme an Betriebsferien; nur Jahre ohne Jahresabschluss). Wann: beim Speichern bzw. Anlegen der Person. Wie viel: die Schließtage dieses Zeitraums werden gebucht (je Tag Urlaub (Urlaub −1 Tag) bzw. bezahlte Freistellung — Monatssaldo und Überstundenkonto + Tagessoll gegenüber bisher —, bei eingeschaltetem „Überzählige Betriebsferien als Überstundenabbau“ auch Überstundenausgleich (Saldo unverändert)); beim Verkürzen des Zeitraums entfallen Schließtag-Buchungen außerhalb des neuen Zeitraums. Beim Update selbst ändert sich nichts; wer den Zeitraum früher schon so erweitert hat, speichert die betroffene Schließung einmal unverändert, dann werden die fehlenden Tage nachgebucht.
- **Arbeitszeit-Änderung nach eingetragenen Betriebsferien.** Betroffen: Personen mit Teilnahme an Betriebsferien, bei denen eine nach dem Update angelegte oder gelöschte Arbeitszeit-Änderung einen Schließtag zum Arbeitstag macht (zusätzlicher Arbeitstag im Tagesplan, neuer Block, andere Woche im Wechsel), nur Jahre ohne Jahresabschluss. Wann: beim Speichern bzw. Löschen der Änderung. Wie viel: je solchem Tag eine Schließtag-Buchung (je Tag Urlaub (Urlaub −1 Tag) bzw. bezahlte Freistellung — Monatssaldo und Überstundenkonto + Tagessoll gegenüber bisher —, bei eingeschaltetem „Überzählige Betriebsferien als Überstundenabbau“ auch Überstundenausgleich (Saldo unverändert)). Beim Update selbst ändert sich nichts; fehlt so ein Tag aus früheren Änderungen, die betroffene Schließung einmal unverändert speichern.
- **Eintritt vor die erste Arbeitszeit-Änderung vorverlegt.** Betroffen: Personen mit Arbeitszeitverlauf, deren erster Arbeitstag nach dem Update vor die älteste Verlaufszeile verlegt wird. Wann: beim Speichern der Person. Wie viel: das Speichern legt ab dem neuen Eintritt eine Zeile „Automatisch erfasster Ausgangswert …“ mit dem Vertrag an, der am bisherigen ersten Arbeitstag galt; die neu hinzugekommenen Tage rechnen damit statt mit dem heutigen Vertrag (Soll, Saldo, Überstundenkonto und Urlaubsstunden dieser Monate). Beim Update selbst ändert sich nichts; wurde der Eintritt früher schon so vorverlegt, hilft eine Arbeitszeit-Änderung ab dem Eintritt mit den damaligen Werten.
- **Teilnahme an Betriebsferien nachträglich umgeschaltet.** Betroffen: Personen, bei denen der Haken „Nimmt an Betriebsferien teil“ nach dem Update umgestellt wird. Wann: beim Speichern der Person, nicht beim Update. Wie viel: **Haken aus** – eingetragene Betriebsferien ab morgen werden entfernt (je Schließtag, der als Urlaub zählt, 1 Urlaubstag mehr Rest, bei halben Tagen 0,5; das Soll des Tages ist wieder voll); heutige und vergangene bleiben stehen, ebenso Jahre mit Jahresabschluss. **Haken an** – PraxisZeit trägt alle Betriebsferien offener Jahre im Beschäftigungszeitraum ein, auch vergangene (je Schließtag, der als Urlaub zählt, 1 Urlaubstag weniger, bei halben Tagen 0,5; bei „Bezahlte Freistellung“ kein Urlaub; das Tagessoll fällt weg; bei eingeschaltetem „Überzählige Betriebsferien als Überstundenabbau“ über den Resturlaub hinaus Überstundenausgleich). Tage mit erfasster Arbeitszeit und vorhandene Abwesenheiten bleiben unangetastet, Jahre mit Jahresabschluss werden nicht geändert; ohne eingetragenen ersten Arbeitstag werden wie beim Anlegen nur laufende und künftige Betriebsferien eingetragen. Das Formular sagt das vor dem Speichern, die Meldung danach nennt die Zahl der Tage. Bisher blieben beim Ausschalten künftige Schließtage stehen, und das Einschalten trug nur laufende und künftige Betriebsferien ein.
- **Arbeitszeit-Änderung macht einen Schließtag arbeitsfrei.** Betroffen: Personen, die an Betriebsferien teilnehmen, mit Betriebsferien an einem Wochentag, der durch eine nach dem Update angelegte oder gelöschte Arbeitszeit-Änderung kein Soll mehr hat. Wann: beim Speichern bzw. Löschen der Änderung. Wie viel: Saldo und Urlaub unverändert (der Tag kostete schon vorher nichts); die Schließtag-Zeile verschwindet aus Kalender und Abwesenheitsliste, und die Spalte „Urlaub (Std)“ der Berichte sinkt um ihre Stunden. Schließtage als Überstundenausgleich tragen nach einer Arbeitszeit-Änderung das neue Tagessoll (bisher die alten Stunden; nur Anzeige). Solche Zeilen aus Änderungen vor dem Update bleiben stehen (kosten nichts), bis die Betriebsferien einmal unverändert gespeichert werden.
- **Arbeitszeit-Änderung macht einen Tag mit Urlaub oder Freistellung soll-frei.** Betroffen: Personen mit gebuchtem Urlaub, bezahlter oder unbezahlter Freistellung an einem Wochentag, der durch eine nach dem Update angelegte oder gelöschte Arbeitszeit-Änderung kein Soll mehr hat (auch ohne Betriebsferien). Wann: beim Speichern bzw. Löschen der Änderung. Wie viel: die Abwesenheit bleibt als Eintrag stehen, zählt aber 0 Stunden (bisher die Stunden des alten Vertrags); Saldo und Urlaubstage unverändert (der Tag kostete schon vorher nichts), die Spalte „Urlaub (Std)“ der Berichte und Exporte sinkt. Bekommt der Tag später wieder Soll, zieht die nächste Arbeitszeit-Änderung die Stunden wieder auf das Tagessoll. Krank und Fortbildung behandelte PraxisZeit schon bisher so.
- **XLS-Import: Automatikpause.** Betroffen: nur künftige Importe ohne Pausenangabe mit einer Tagesspanne von 6:01–6:30 h oder 9:01–9:45 h. Wie viel: bis zu 15 Minuten mehr Ist je solchem Tag; bereits importierte Einträge bleiben unverändert.
- **Mindesturlaub-Hinweis ändert keine Zahlen.** Anspruch, Resturlaub, Budget-Prüfungen, Exporte und Jahresabschluss rechnen unverändert, bis die Verwaltung selbst über „Urlaub ergänzen“ Tage einträgt.

### 🔄 Geändert

- **macOS wird nicht mehr angeboten.** Ab 1.29.0 gibt es keine macOS-Pakete mehr (weder Intel noch Apple Silicon). Bestehende Mac-Installationen bekommen keine Updates mehr; für den Umzug auf Linux, Windows oder Docker auf dem Mac eine Sicherung ziehen, den Schlüssel (`secret_key` aus `config/praxiszeit.conf`) mitnehmen und die Sicherung auf dem neuen Rechner einspielen (docs/INSTALL-NATIVE.md, Abschnitt „Umzug von einer macOS-Installation“). Handbuch, Hilfetexte und Installationsanleitungen nennen macOS nicht mehr als Plattform.
- **Abwesenheiten direkt eintragen: höchstens ein Jahr je Eintrag.** Wie bei Urlaubsanträgen und Betriebsferien lehnt PraxisZeit längere Zeiträume mit „Der Zeitraum darf maximal ein Jahr umfassen“ ab, für Mitarbeitende und Verwaltung; die Datumsfelder „Bis“ begrenzen das Ende entsprechend. Ein vertipptes Jahr buchte bisher tausende Tage und konnte beim Eintragen durch die Verwaltung die Zeiteinträge dieser Tage ersetzen. Längere Krankheit bitte in zwei Einträgen erfassen.

### 🐛 Behoben

- **Ein- oder Austritt nachträglich verschoben: Betriebsferien folgen dem Beschäftigungszeitraum.** Wurde der erste Arbeitstag vorverlegt oder der letzte nach hinten verschoben, nachdem Betriebsferien eingetragen waren, blieben die Schließtage im neu abgedeckten Zeitraum ohne Buchung (volles Soll, Pflichturlaub nicht verbraucht); in der umgekehrten Reihenfolge waren sie gebucht. Jetzt bucht das Speichern der Person diese Tage nach denselben Regeln wie beim Anlegen der Schließung (Tage mit erfasster Arbeitszeit, Tage ohne Soll und freie Sondertage bleiben frei), auch für vergangene Schließungen in Jahren ohne Jahresabschluss, und meldet „Betriebsferien im geänderten Beschäftigungszeitraum nachgebucht: N Schließtage“. Ebenso bucht das Anlegen einer Person mit erstem Arbeitstag in der Vergangenheit die Schließtage seit dem Eintritt (bisher nur laufende und künftige Betriebsferien). Abgeschlossene Jahre bleiben unverändert und werden nur gemeldet. Beim Verkürzen entfallen Schließtag-Buchungen außerhalb des neuen Zeitraums, private Abwesenheiten bleiben; die Rückmeldung nennt sie („Betriebsferien außerhalb des geänderten Beschäftigungszeitraums entfernt: …“). Nachbuchen und Entfernen stehen als Sammelzeile im Änderungsprotokoll der betroffenen Person. Danach folgt wie bisher die Aufteilung Urlaub/Überstundenausgleich. Zahlen: siehe oben.
- **Arbeitszeit-Änderung nach eingetragenen Betriebsferien: neue Arbeitstage werden nachgebucht.** Machte eine Arbeitszeit-Änderung (oder ihr Löschen) einen Schließtag zum Arbeitstag, blieb er ohne Buchung (volles Soll, Pflichturlaub nicht verbraucht); in der umgekehrten Reihenfolge war er gebucht. Jetzt bucht das Speichern bzw. Löschen diese Tage nach denselben Regeln wie beim Anlegen der Schließung (Tage mit erfasster Arbeitszeit und freie Sondertage bleiben frei, ein von der Verwaltung entfernter Schließtag kommt nicht zurück), auch vergangene Tage in Jahren ohne Jahresabschluss, und meldet „Betriebsferien an Tagen mit neuem Soll nachgebucht: N Schließtage“; das Nachbuchen steht als Sammelzeile im Änderungsprotokoll der Person. Die Vorschau im Dialog zeigt dieselben Zahlen. Abgeschlossene Jahre bleiben unverändert und werden nur gemeldet. Zahlen: siehe oben.
- **Betriebsferien hängen nicht mehr von der Reihenfolge der Eingaben ab, wenn die Teilnahme umgeschaltet oder eine Arbeitszeit-Änderung einen Schließtag arbeitsfrei macht.** Teilnahme aus/an und ein durch eine Arbeitszeit-Änderung soll-frei gewordener Schließtag führen jetzt zum selben Stand, als wären die Betriebsferien erst danach eingetragen worden (Einzelheiten unter „Geänderte Zahlen“). Entfernte und nachgebuchte Schließtage stehen als Sammelzeile im Änderungsprotokoll der Person.
- **Eintritt vor die erste Arbeitszeit-Änderung vorverlegt: die neuen Tage rechnen mit dem Vertrag bei Eintritt.** Bisher rechneten sie mit dem heutigen Vertrag (z. B. 40 statt damals 30 Wochenstunden). Jetzt legt das Speichern ab dem neuen Eintritt eine Zeile „Automatisch erfasster Ausgangswert …“ mit dem Vertrag an, der am bisherigen ersten Arbeitstag galt (Tagesstunden, Arbeitszeit-Blöcke und Wechsel eingeschlossen); die übrigen Tage rechnen unverändert. Für einen anderen Vertrag in dieser Zeit eine rückwirkende Arbeitszeit-Änderung anlegen. Zahlen: siehe oben.
- **Gleicher erster und letzter Arbeitstag führt nicht mehr zu einem Serverfehler.** Wurde nur eines der beiden Daten so geändert, dass erster und letzter Arbeitstag zusammenfielen, speicherte PraxisZeit den Wert und antwortete danach bei Profil und Benutzerdetails mit einem Fehler. Jetzt wird die Änderung wie beim Anlegen mit „Erster Arbeitstag muss vor dem letzten Arbeitstag liegen.“ abgelehnt. Bereits so gespeicherte Konten sind wieder lesbar und lassen sich in der Benutzerverwaltung korrigieren. Eine Beschäftigung von genau einem Tag bleibt nicht eintragbar.
- **XLS-Import: Automatikpause nicht mehr zu lang.** Ohne Pausenangabe zog der Import bei 9:01–9:30 h Spanne 45 statt 30 Minuten ab (z. B. 08:00–17:15) und bei 6:01–6:30 h 30 Minuten, obwohl weniger genügt. Jetzt zieht er die kleinste Pause ab, mit der der Tag dieselbe Pausenprüfung wie bei der Erfassung von Hand besteht: bis 6:00 h keine, bis 6:15 h 15 Minuten, bis 6:30 h so viel, dass 6 h Arbeit bleiben, bis 9:30 h 30 Minuten, bis 9:45 h so viel, dass 9 h Arbeit bleiben, darüber 45 Minuten. Nur künftige Importe.
- **Hinweis zu Sonn- und Feiertagsarbeit nennt § 10 ArbZG** (die Ausnahme) und verlangt keinen Ausnahmegrund mehr, wenn einer eingetragen ist (Stempeluhr, Zeiterfassung, Verwaltungswege).
- **Dialog „Antrag bearbeiten“ (Urlaubsanträge) liegt wieder über Kopfleiste und Handy-Navigation** und lässt sich scrollen; bisher verdeckte die untere Navigation „Speichern“ und „Abbrechen“ (z. B. bei 200 % Zoom, am Handy quer).
- Meldungen (Toasts) blenden wieder sanft ein; die bisherige Animation wurde nie ausgeführt.
- **Feiertage fehlten in Jahren vor der Installation.** PraxisZeit legte gesetzliche Feiertage nur für das laufende und das nächste Jahr an; in früheren Jahren mit Daten galt an jedem Feiertag volles Soll. Jetzt legt PraxisZeit beim Start, jede Nacht um 03:05 und beim Bundesland-Wechsel die Feiertage für jedes Jahr mit Daten an, in dem noch keine gesetzlichen Feiertage stehen. Jahre mit Feiertagen und eigene Feiertage bleiben unverändert. Zeiteinträge von Personen mit Arbeitszeit-Blöcken an einem nachgetragenen Feiertag behalten ihre Kappung, bis sie neu gespeichert werden. Zahlen: siehe oben.
- **Feiertage und Betriebsferien passen jetzt zueinander, unabhängig von der Reihenfolge.** Fiel ein Feiertag innerhalb der Betriebsferien weg (eigener Feiertag angelegt, verschoben oder gelöscht, Bundesland gewechselt), stand dieser Tag ohne Buchung da (volles Tagessoll, Pflichturlaub fehlte im Urlaubskonto); mit „Überzählige Betriebsferien als Überstundenabbau“ blieb ein Schließtag Überstundenausgleich, obwohl ein Feiertag im Privaturlaub einen Urlaubstag frei gemacht hatte. Jetzt bucht jede Feiertagsänderung die Betriebsferien an den betroffenen Tagen neu (Änderungsprotokoll: „Feiertag geändert, wird neu gebucht“) und prüft die Aufteilung Urlaub/Überstundenausgleich des Jahres neu; ebenso beim Umstellen des 24./31.12. auf „frei“, bei verkürzten Tagen und bei Feiertagen, die PraxisZeit beim Start oder nachts nachträgt. Abgeschlossene Jahre werden nie neu gebucht, es erscheint nur der Hinweis auf den veralteten Übertrag. Zahlen: siehe oben.
- **Änderungen an Zeiteinträgen in einem abgeschlossenen Jahr werden gemeldet.** Anlegen, Ändern und Löschen (auch per Änderungsantrag oder XLS-Import) sowie Einzel- und Sammel-Anerkennen in einem Jahr mit Jahresabschluss zeigt jetzt den Hinweis, dass der Übertrag ins Folgejahr veraltet ist und der Jahresabschluss erneut ausgeführt werden sollte; das gilt auch für die dabei angeglichene Gutschrift einer Abwesenheit am selben Tag. Gerechnet wird nichts automatisch neu.
- **E-Mail-Adressen werden überall gleich geprüft.** Anlegen einer Person, Bearbeiten in der Benutzerverwaltung, eigenes Profil und Start-Konto aus der Konfiguration nutzen dieselbe, bewusst lockere Regel (name@domain); interne Praxis-Adressen wie admin@praxis.local (Vorgabe der Installationsprogramme) oder name@praxis.lan sind erlaubt, ob die Domain existiert, wird nicht geprüft. Bisher nahm das Anlegen jede Zeichenkette an, während das Profil interne Adressen ablehnte – dann ließ sich im Profil nicht einmal der Name ändern. Das Profil prüft die Adresse jetzt nur, wenn sie geändert wird; gespeicherte Adressen bleiben gültig. Adressen mit Umlaut (z. B. info@praxis-müller.de) sperren Benutzerformular und Profil nicht mehr (bisher lehnte sie der Browser ab, obwohl der Server sie annimmt); das Format prüft allein der Server. Ist die Adresse in der Konfiguration beim ersten Start ungültig, bleibt sie beim Start-Konto leer (Hinweis im Protokoll) und kann im Profil nachgetragen werden. Eine E-Mail-Angabe im Profil, die kein Text ist, führte beim Speichern zu einem Serverfehler (500); jetzt erscheint „Ungültiges E-Mail-Format.“ Fehlermeldungen in Formularen beginnen nicht mehr mit „Value error, “ (z. B. Passwort, E-Mail im Profil).
- **XLS-Import:** eine leere oder ungültige Beginn- oder Ende-Zelle (z. B. ein in TimeRec noch offener Eintrag) führte zu einem Serverfehler (500) oder einer englischen Meldung; jetzt nennt die Vorschau die Zeile („Zeile N: Ende ist keine gültige Zeitangabe …“) und die Datei wird nicht übernommen. Ebenso nennt die Vorschau eine Datumszelle außerhalb 01.01.1900–31.12.2100 mit Zeile („Zeile N: Datum … liegt außerhalb des zulässigen Bereichs …“) statt einer englischen technischen Meldung; beim Übernehmen gilt für das Datum jeder Zeile dieselbe Grenze.
- **Monatsjournal der Verwaltung:** ein neuer Eintrag über „+“, den die Pausenregel (§ 4 ArbZG) ablehnt, fragt jetzt wie das Bearbeiten nach einer Begründung für die Ausnahme und wird damit gespeichert; ist die Ausnahme in den Einstellungen abgeschaltet, erscheint nur der Hinweis.
- **Doppelklick** auf einen Knopf, der eine Sicherheitsabfrage öffnet (z. B. „Deaktivieren“, „Antrag zurückziehen“), schließt die Abfrage nicht mehr sofort wieder.
- **Urlaub auf einem nachträglich freien Tag kostete weiter einen Urlaubstag** – je nach Reihenfolge kostete dieselbe Woche 5 oder 4 Tage. Ein Feiertag ist kein Urlaubstag (§ 3 Abs. 2 BUrlG): eine solche Abwesenheit zählt jetzt im Urlaubskonto, in den Berichten, in der Planungskarte, in den Exporten und bei der Betriebsferien-Aufteilung 0 Tage und bleibt im Kalender und im Beleg stehen. Zahlen: siehe oben.
- **Betriebsferien mit „Überzählige Betriebsferien als Überstundenabbau“: die Aufteilung folgt jetzt jeder Änderung des Urlaubsanspruchs.** Bisher teilte PraxisZeit die Schließtage nur neu in Urlaub und Überstundenausgleich auf, wenn sich der Urlaubsverbrauch änderte; nach einer Änderung des Anspruchs blieben sie stehen (mehr Anspruch: Schließtage blieben Überstundenausgleich trotz freiem Resturlaub; weniger Anspruch: Resturlaub negativ). Jetzt wird auch neu aufgeteilt nach „Urlaub ergänzen“ (auch Ändern/Entfernen), einem von Hand eingetragenen Übertrag, dem Jahresabschluss und seinem Löschen (für das Folgejahr), dem Anlegen oder Löschen einer Arbeitszeit-Änderung (ab dem Wirkungsjahr) und einem geänderten ersten oder letzten Arbeitstag; die Antwort meldet „Betriebsferien neu aufgeteilt: …“, wenn sich Schließtage verschieben. Das Ergebnis hängt nicht mehr von der Reihenfolge der Eingaben ab; abgeschlossene Jahre bleiben unverändert. Zahlen: siehe oben.
- **Feiertag fällt mitten in einer Abwesenheit weg.** Wird ein eigener Feiertag gelöscht oder verschoben oder fällt er durch einen Bundesland-Wechsel weg und lag er in gebuchtem Urlaub, Krankheit, Fortbildung oder einer anderen Abwesenheit, steht der Tag ohne Buchung und mit vollem Tagessoll da. PraxisZeit bucht dort weiterhin nicht automatisch nach, nennt aber nach dem Speichern jede betroffene Person mit Datum (Einstellungen → Feiertage bzw. Bundesland). Als Nachbartage zählen die Arbeitstage der Person laut Vertrag, so erscheint der Hinweis auch bei Teilzeit mit freien Werktagen (Tagesplan, Arbeitszeit-Blöcke, Wechsel). Zahlen ändern sich dadurch nicht.
- **Hinweise zum Arbeitszeitgesetz zeigen Stunden als Stunden:Minuten.** Die Meldungen zur Tages- und Wochenarbeitszeit (§ 3), zur Nachtarbeit (§ 6) und zur Ruhezeit im XLS-Import (§ 5) rundeten auf eine Nachkommastelle mit Punkt (bei 8:01 h „Tagesarbeitszeit beträgt 8.0h (>8.0h)“); jetzt z. B. „Tagesarbeitszeit beträgt 8:01 h (> 8 h)“. Ebenso die MiLoG-Hinweise („Erfasste Stunden 43:01 h … (43:00 h)“ statt „43.0h … (43.0h)“), minutengenau und ohne Aufrunden. Die Prüfungen selbst sind unverändert.
- **Eigener Datenauszug** (Profil → Daten exportieren, Auskunft nach Art. 15 DSGVO) enthält jetzt auch die Jahresüberträge der Person (Überstunden, Resturlaub, Herkunft); beide Datenauszüge lesen ergänzten Urlaub und Überträge aus derselben Quelle.
- **Handbuch am PC:** die Kapitel-Seitenleiste ist höchstens so hoch wie das Fenster und lässt sich selbst scrollen; bisher waren im Handbuch für die Praxisleitung die unteren Kapitel erst am Seitenende anklickbar. Mit der Tastatur scrollt die Leiste zum fokussierten Kapitel mit.
- **Privaturlaub nach eingetragenen Betriebsferien wurde abgelehnt.** Mit „Überzählige Betriebsferien als Überstundenabbau“ geht privater Urlaub vor; waren die Betriebsferien schon eingetragen, kam trotzdem „Nicht genügend Urlaubstage“. Jetzt zählen die Schließtage, die in Überstundenausgleich umgebucht werden können, bei der Prüfung nicht mit (Direktbuchung, Urlaubsantrag, Genehmigung, Änderungsantrag); danach werden die letzten Schließtage des Jahres zu Überstundenausgleich – wie in umgekehrter Reihenfolge. Über das Urlaubsbudget (Anspruch plus Übertrag) hinaus bleibt Privaturlaub gesperrt. Keine Wirkung auf Bestandsdaten.
- **Festes Monats-Soll:** Wochenwerte passen zum Monat (keine Woche mit negativem Soll; die Minderung, die eine Woche nicht selbst trägt, geht zulasten anderer Wochen im selben Monat, meist der Wochen davor), Überstundenkonto auf die Minute. Zahlen: siehe oben.
- **Ohne Stundenzählung: kein Ist und kein Saldo mehr** auf allen Flächen; die Zeiteinträge bleiben als Tageszeilen sichtbar. Beim Einschalten der Stundenzählung nennt die Rückfrage zur Verkürzung dieselbe Überstunden-Änderung wie die Vorschau (vorher z. B. −256:00 h statt −159:42 h).
- **Krank/Urlaub und Arbeit am selben Tag:** Die Gutschrift der Abwesenheit folgt jeder Änderung des Zeiteintrags und wird im Änderungsprotokoll vermerkt („… an die geänderte Arbeitszeit des Tages angeglichen“). Zahlen: siehe oben.
- **Ruhezeit (§ 5 ArbZG) an allen Erfassungswegen.** Die Warnung „weniger als 11 Stunden Ruhezeit“ kam bisher nur beim Einstempeln und beim XLS-Import; jetzt auch beim Eintragen und Bearbeiten (Mitarbeitende und Verwaltung) und beim Änderungsantrag (Stellen und Genehmigen), in beiden Richtungen (Vortag und nächster Arbeitstag). Es bleibt eine Warnung, gespeichert wird trotzdem; beim Bearbeiten nur, wenn sich Datum oder Zeiten ändern. Die Ruhezeit steht als Stunden:Minuten, abgerundet (bisher konnten 10:59 h als „11.0h“ erscheinen).
- **Pausenregel: nie länger als 6 Stunden am Stück ohne Pause (§ 4 Satz 3 ArbZG).** Bisher wurden nur Tagesarbeitszeit und Tagespause geprüft, z. B. galten 7 Stunden ohne Pause als zulässig, sobald danach ein zweiter Eintrag mit 15 Minuten Abstand stand. Jetzt gilt Satz 3 an allen Erfassungswegen (Ein-/Ausstempeln, Eintragen, Bearbeiten, Verwaltung, Antrag, Anerkennen, automatisches Schließen). Einträge mit weniger als 15 Minuten Abstand zählen als ein Arbeitsblock, eine eingetragene Pause nur für ihren eigenen Eintrag. Ausnahme „Pflicht-Pause war nicht möglich“ mit Begründung wie bisher, sofern erlaubt; § 18 ArbZG ausgenommen.
- **Handy-Ansicht der Verwaltung (390 px):** abgeschnittene Knöpfe („Neue:r Mitarbeiter:in“, „Ausgeblendete anzeigen“, ODS-/PDF-Export, „Jahresabschluss“/„Abschluss löschen“, „Berichte“, „Ablehnen“, Löschen eigener Abwesenheitsgründe, „+ Eintragen“) brechen jetzt um; Personenfilter werden nie breiter als der Bildschirm; im Notfall lässt sich der Arbeitsbereich waagerecht wischen.
- **Barrierefreiheit:** namenlose Knöpfe („Abwesenheit eintragen“ auf dem Handy, „Jahresabschluss erstellen/löschen“) tragen einen Namen; Formularfelder in Abwesenheits-, Antrags-, Betriebsferien-, Berichts-, Filter-, Feiertags- und Journal-Formularen werden mit ihrer Beschriftung angesagt; im Willkommens-Dialog bleibt die Tab-Taste im Dialog; Symbolknöpfe der Zeiterfassungstabelle und „Block entfernen“ sind mindestens 24 × 24 Pixel; in Verwaltung → Abwesenheiten sind Auf-/Zuklappen und „+ Eintragen“ getrennte Knöpfe. Fehlermeldungen in Profil (Passwortwechsel, Zwei-Faktor-Anmeldung), Registrierung, Abrechnung, Monatsjournal und in der Lösch-Vorschau des Arbeitszeit-Dialogs werden von Screenreadern angesagt; „Neues Passwort“ verweist auf Regelhinweis und Fehlermeldung; QR-Codes (Zwei-Faktor einrichten, „Auf dem Smartphone öffnen“) haben einen zugänglichen Namen; die Symbolknöpfe der Benutzerverwaltung sind mindestens 24 × 24 Pixel; Symbolknöpfe zum Löschen und Anlegen in Zeiterfassung und Monatsjournal sowie der Hover-Zustand von „Ablehnen“ und „Löschen“ (verkürzte Tage) haben genug Kontrast; auf dem Handy und bei vergrößerter Ansicht (z. B. 200 % Zoom) liegen per Tastatur angesteuerte Knöpfe nicht mehr verdeckt unter Kopfleiste oder unterer Navigation. Die Dialoge „Urlaub ergänzen“, „Vorjahresübernahme“, „Änderungsantrag“ und „Löschung beantragen“ (Abwesenheit) setzen den Tastaturfokus beim Öffnen in den Dialog (bisher blieb er auf dem Knopf dahinter, Screenreader sagten den Dialog nicht an); die Zeilen der Übersicht im Admin-Dashboard und die nummerierten Schritte im Handbuch zeigen den Tastaturfokus mit einem deutlichen Rahmen. Auf Handy und Tablet schließen Hilfe, Cheat-Sheet und Schnellstart aus dem Menü das Menü, der Fokus springt ins geöffnete Fenster und beim Schließen zurück auf „Menü öffnen“; am PC springt er beim Öffnen von Cheat-Sheet und Schnellstart in die Schublade und bleibt dort bis zum Schließen; im Stempel-Fenster auf Handy und Tablet bleibt die Tab-Taste im Fenster (Esc schließt, Fokus zurück auf den Stempel-Knopf).

### ✨ Verbessert

- **XLS-Import und § 4 Satz 3:** Läuft ein Arbeitsblock länger als 6 Stunden ohne Pause, legt die automatische Pause dort zuerst 15 Minuten an, danach ergänzt sie die Tagespause wie bisher (Beispiel 06:30–12:45 und 13:15–16:00: jetzt 15 Minuten Pause in der ersten Zeile). Gehört die fehlende Pause in einen bereits vorhandenen Eintrag, übernimmt der Import den Tag nicht („Bitte den Tag von Hand erfassen“). Nur künftige Importe.
- **Bericht „Höchstarbeitszeit und Pausenausnahmen“:** unter „Pause zu kurz“ auch Tage mit mehr als 6 Stunden am Stück ohne Pause (neue Spalte „Am Stück > 6 h“); da rückblickend gerechnet, können ältere Tage neu erscheinen. Gespeicherte Zeiten, Salden, Urlaub und Soll ändern sich durch die ArbZG-Änderungen nicht.
- **Farben für bessere Lesbarkeit (WCAG AA):** Texte und Knöpfe erreichen überall mindestens 4,5 : 1. Blau, Grün, Rot und Grau sind im gleichen Farbton etwas dunkler; bernsteinfarbene Knöpfe und Dialogköpfe tragen dunkle Schrift; Vorlagen für Abwesenheitsgründe zeigen ihre Farbe als Rahmen und Punkt.
- Einstellungen → Feiertage: „Speichern“ ist auch ohne Änderung des Bundeslands aktiv (legt fehlende Feiertage aller Jahre mit Daten an, auch abgeschlossener, mit Hinweis).
- **XLS-Import:** je Datei höchstens 1000 Zeiteinträge (ein ganzes Jahr mit geteilten Diensten passt; gilt für Vorschau und Übernehmen); größere Dateien bitte in kleineren Zeiträumen exportieren und einzeln importieren. Bisher lief die Vorschau bei sehr großen Dateien in eine Zeitüberschreitung.
- Release-Prüfung: ein Test stellt für jedes ausgelieferte Paket (Linux, Windows, Docker) sicher, dass jede Python-Abhängigkeit als fertiges Paket mit Prüfsumme vorliegt.
- Oberfläche auf React 19, zustand 5, date-fns 4, lucide-react 1 und qrcode.react 4. Bedienung, Berechnung und Daten unverändert; in der Fehlerüberwachung zeigen Verweise auf GitHub-Issues ein allgemeines „Externer Link“-Symbol statt des GitHub-Logos, andere Symbole können leicht anders aussehen. Der 2FA-QR-Code wird wie bisher angezeigt.

### 🔒 Sicherheit

- Eingaben mit Steuerzeichen, ungültigen Zahlen (`NaN`, `Infinity`, Überlauf) oder Datumswerten außerhalb 01.01.1900–31.12.2100 werden an allen Schnittstellen (Anfrageinhalt, Suchparameter, Pfade) mit 422 und verständlicher Meldung abgelehnt statt mit einem Serverfehler; ebenso ungültige Unicode-Zeichen in jedem Feld (auch Passwortfeldern), unabhängig von der Zeichenkodierung der Anfrage, und Uhrzeiten mit Zeitzonenangabe oder als Zahl in der Schichtplanung und bei stundenweisen Abwesenheiten („Uhrzeit ohne Zeitzone angeben (HH:MM)“; die Abwesenheit deutete solche Angaben bisher still um). Validierungsfehler geben den eingegebenen Wert nicht mehr zurück. Die Grenze 1900–2100 gilt nur für Datumsfelder beim Anlegen und Ändern sowie Monate/Tage in Berichten und Filtern; Suchbegriffe und Freitexte, die wie ein Datum aussehen (z. B. „0815-12“), bleiben erlaubt. Ungültige Seitengrößen (z. B. negative Werte) in Benutzerliste, Änderungsprotokoll und der Liste der „Login als“-Sitzungen werden mit 422 abgelehnt (dort auch Werte über 500, statt still zu kürzen); ein ausdrücklich leer übergebenes Pflichtfeld beim Bearbeiten einer Person (z. B. Vorname, Benutzername, Rolle, Kalenderfarbe, „Ausgeblendet“) mit 422 „… darf nicht leer sein – zum Beibehalten weglassen“ (E-Mail, Austrittsdatum, Verfallsdatum und Abteilung lassen sich weiter leeren). Die Oberfläche ist davon nicht betroffen.
- **Passwortregel:** neue Passwörter werden zusätzlich gegen eine Liste gängiger Passwörter und naheliegende Wörter (Praxis, Monate, Jahreszeiten, Wochentage, eigener Name, Benutzername, E-Mail, Praxisname) geprüft, auch mit angehängten Ziffern oder einfachen Ersetzungen; Name, Benutzername, E-Mail und Praxisname auch ab vier Zeichen als Teil des Passworts (z. B. „Petra-Schulz-77“); Höchstlänge 128 Zeichen. Gilt beim Anlegen, beim Setzen durch die Verwaltung, beim eigenen Wechsel und für `reset-admin-password`. Bestehende Passwörter bleiben gültig; für das Start-Konto aus der Konfiguration nur ein Hinweis im Protokoll.
- **Sitzungen:** das Anmelde-Cookie wird bei jeder Verlängerung neu ausgestellt und läuft nach 12 Stunden ohne Nutzung ab (neue Einstellung `REFRESH_TOKEN_IDLE_HOURS`, Vorgabe 12; Docker: `.env`/`docker-compose.yml`), spätestens 7 Tage nach der Anmeldung. Die Abfragen im Minutentakt (offene Anträge, Stempelstatus) und die Rückkehr in den Tab verlängern die Sitzung nicht, sodass die Leerlaufgrenze auch bei offen stehender Seite greift; danach erscheint beim nächsten Klick die Anmeldung, mehrere Tabs stören sich nicht, ein vollständiges Neuladen (F5) gilt als Nutzung. Bestehende Sitzungen behalten nach dem Update ihre bisherige 7-Tage-Grenze. Das Einschalten der Zwei-Faktor-Anmeldung meldet alle anderen Sitzungen ab.
- **Zeiteintrag bearbeiten mit nur einer Uhrzeit:** jede Bearbeitung mit einer Uhrzeit oder einem Datum kappt jetzt beide Seiten aus den gestempelten Zeiten neu, wie beim Anlegen (Mitarbeitende und Verwaltung). Bisher blieb bei einem Eintrag außerhalb der Arbeitszeit-Blöcke die nicht mitgeschickte Seite ungekappt. Die Formulare der Oberfläche waren nicht betroffen. Zahlen: siehe oben.
- Ein Datenbankfehler beim Ermitteln des Praxisnamens für die Passwortprüfung wird nicht mehr verschluckt.
- API-Antworten tragen `Cache-Control: no-store`, damit Personendaten und Exporte nicht im Browser-Cache gemeinsam genutzter Rechner bleiben.
- Docker: Das Backend-Image installiert seine Python-Pakete nur noch aus `backend/requirements.lock` mit Prüfsummen (wie die nativen Pakete); bisher erhielt jede Installation die Versionen vom Bautag.
- Docker: nginx 1.31.11 (u. a. CVE-2026-141128, HTTPS-Betrieb), Grafana 13.0.11 → 13.4.1 (u. a. CVE-2026-142621; die 13.0-Linie endet am 09.01.2027; beim ersten Start migriert Grafana einmalig seine Datenbank, Dashboard und Datenquelle bleiben), Prometheus 3.13.5 → 3.13.7 (LTS).
- PDF-Bibliothek reportlab 4.5.1 → 5.2.0 (die 4er-Linie wird nicht mehr gepflegt). Monatsbericht, eigene Monatsübersicht, Schichtplan-Aushang und AVV sehen unverändert aus.

### 📦 Abhängigkeiten

- Backend: fastapi 0.168.4, starlette 1.11.2, uvicorn 0.58.0, python-multipart 0.0.37, SQLAlchemy 2.1 (bestehende `DATABASE_URL=postgresql://…` gelten unverändert), xlrd 1.2.0 → 2.0.2 (Import-Vorschau der Beispieldateien unverändert, `.xlsx` wie bisher mit Hinweis abgelehnt), holidays 0.111 (Feiertage aller 16 Bundesländer 2024–2030 unverändert), stripe 17.2.0 (nur SaaS); pytest-asyncio entfällt. Bekannt, ohne Handlungsbedarf: für Pillow 13.0.0 (nur über reportlab) gibt es eine Meldung (GHSA-rr9w-vmjp-9cg9) ohne verfügbare Korrektur; PraxisZeit nutzt den betroffenen Teil nicht.
- Docker: alle Basis-Images (Backend `python`, Frontend `node` 22.24.0 und `nginx`) sowie Prometheus und Grafana sind auf Version und Digest festgelegt; ihre Sicherheitsupdates kommen mit einer PraxisZeit-Version, `docker compose build --pull` bleibt im Update-Ablauf. `postgres:18-alpine` bleibt auf dem Tag (`docker compose pull db`).
- Entwicklungswerkzeuge: Vitest 5, jsdom 31, ESLint 10, TypeScript 6, vite-plugin-pwa 2, @vitejs/plugin-react 6, Playwright 1.66.1, puppeteer 26; Werkzeug-Container in `scripts/local-ci.sh` und `docs/BUILD.md` auf Node 22 (Node 20 ohne Sicherheitsupdates seit April 2026). Der Service Worker lädt weiterhin die ganze App vor.

### 📖 Dokumentation

- Handbuch: Passwortregel mit Beispielen, automatische Abmeldung nach 12 Stunden ohne Nutzung, Abmeldung anderer Sitzungen beim Einschalten von 2FA, Pause nach 6 Stunden am Stück und Ruhezeit an allen Erfassungswegen; Image-Pins und Lock-Installation im Docker-Betrieb.
- Handbuch und Berechnungsdoku: Ohne Übertrag beginnt das Überstundenkonto mit dem Monat des ersten Zeiteintrags, auch wenn ein Erster Arbeitstag eingetragen ist (Monatssaldo und Benutzerübersicht rechnen ab dem Eintritt); die frühere Aussage, ein Erster Arbeitstag beseitige diese Abweichung, war falsch. Wer die Zeit davor im Konto haben möchte, trägt einen Überstunden-Übertrag ein. Mindesturlaub-Hinweis, „Urlaub ergänzen“ und das Ändern/Entfernen ergänzten Urlaubs in Handbuch, Berechnungsdoku und Kurzhilfe; Neuaufteilung der Betriebsferien nach Änderungen des Urlaubsanspruchs und der Hinweis auf einen weggefallenen Feiertag in einer Abwesenheit in Handbuch und Berechnungsdoku.

## [1.28.2] - 2026-12-22

### 🐛 Behoben

- **Mitarbeitende können eine vergessene Abwesenheit beantragen („gestern krank“).** App und Handbuch schickten sie dafür ins Monatsjournal, dort ließ sich über „+“ aber nur Arbeitszeit beantragen. An einem vergangenen Tag ohne Eintrag wählen sie jetzt die Art: Krank, Fortbildung, Überstundenausgleich, Sonstiges oder einen eigenen Grund. Es entsteht ein Änderungsantrag über den ganzen Tag. Urlaub bleibt ausgenommen, an Wochenenden und Feiertagen gibt es wie bisher nur „Arbeit“.
- **„Gleichmäßig“ mit weniger als 5 Arbeitstagen wird abgelehnt.** Dieser Modus setzt das Tagessoll (Wochenstunden ÷ Arbeitstage) an allen fünf Werktagen an: 20 h an 4 Tagen ergaben 25 h Wochensoll, das Überstundenkonto lief ins Minus und eine Urlaubswoche kostete 5 Tage. Beim Anlegen und bei „Arbeitszeit anpassen…“ verlangt PraxisZeit jetzt „Nach Tagen“ oder „Nach Arbeitsblöcken“ (Ausnahmen: ohne Stundenzählung, 0 Wochenstunden; ein festes Monats-Soll ist keine Ausnahme, weil Feiertage, Urlaub und Fehltage dort ebenfalls über das Tagessoll jedes Werktags zählen). **Bestehende Verträge rechnen unverändert weiter**, kein Saldo ändert sich von selbst; die Benutzerverwaltung nennt die betroffenen Personen und kennzeichnet sie mit „Tagessoll prüfen“. Keine Migration.

### ✨ Verbessert

- Kontexthilfe („?“) auch für Schichtplan der Mitarbeitenden, Anträge, Import, Datensicherung und das Monatsjournal einer Person.
- Unter der Stempeluhr steht „Seit dem Einstempeln“ statt „Arbeitszeit heute“ (die Uhr zählt nur den laufenden Eintrag). Der Hinweis in „Berichte“ nennt das eingestellte Bundesland statt „Bayerische Feiertage“; das Änderungsprotokoll zeigt für alle Quellen eine Beschriftung.

### 🔒 Sicherheit

- Docker: Backend-Basis-Image `python:3.12.16-slim-bookworm` auf den Upstream-Stand vom 19.12.2026 gehoben (18 Debian-Sicherheitsupdates, u. a. glibc, util-linux, pam, zlib).

### 📖 Dokumentation

- Handbücher, Kurzanleitungen, Kontexthilfe und Installationsdoku vollständig mit dem Programm abgeglichen, u. a. Überstundenausgleich (das Konto sinkt immer um das Tagessoll), Genehmigungspflicht (auch Fortbildung, Überstundenausgleich, Sonstiges), Krank im Urlaub, keine Dienste über Mitternacht, Update-Server in der Firewall-Freigabe (`updates.mr-development.de:443`).

## [1.28.1] - 2026-12-18

### 🐛 Behoben

- **„Altzeilen anerkennen…“ erschien nur bei genau einer betroffenen Zeile (#595).** Nach einem Serverumzug oder einer Neuinstallation ohne den alten Schlüssel meldete die Prüfung des Änderungsprotokolls z. B. „69 veränderte Zeile(n)“, bot die Anerkennung aber nicht an: Als anerkennbar galt nur, was nicht jünger war als die feste Altbestandsgrenze aus Migration 076 — und die liegt auf der ältesten Zeile mit Prüfsumme. Jetzt sind alle Altzeilen ab dieser Grenze anerkennbar; die übrigen Bedingungen (Verkettung in Ordnung, keine jüngere stimmende Altzeile, Grund und Passwort) gelten unverändert. Keine Migration, an den Daten ändert sich nichts.

## [1.28.0] - 2026-12-15

### ✨ Neu

- **Schichtpläne im Wechsel alle N Wochen (#607).** In den Plan-Einstellungen gibt es die **Wiederholung** „jede Woche“ (wie bisher) oder „im Wechsel“: alle 2–12 Wochen, „dieser Plan ist Woche k“ und ein Stichtag (wird auf den Montag seiner Woche gelegt), mit Vorschau der nächsten Kalenderwochen. Beispiel: zwei dauerhaft aktive Pläne „Do-Nachmittag A/B“ mit Woche 1 bzw. 2 von 2 wechseln sich jede Woche ab — gezählt ab dem Stichtag, nicht nach gerader/ungerader KW (2026 hat KW 53). Ein Plan in seiner freien Woche liefert keine „Einteilung heute“ und blockiert beim automatischen Füllen eines anderen Plans niemanden; Mitarbeitende sehen ihn weiter mit dem Hinweis „Diese Woche gilt dieser Plan nicht“. Vermerk „Im Wechsel: Woche 1 von 2 (Wochen ab …)“ im Editor, in der Mitarbeiteransicht und im PDF-Aushang; die Jahresübersicht zeigt nur die Wochen des Plans; „Duplizieren“ übernimmt den Rhythmus. Migration 079 (`shift_plans.rotation_weeks`/`rotation_position`/`rotation_anchor_date`, NULL = jede Woche; Bestand unverändert). Rein planerisch: keine Wirkung auf Zeiterfassung, Soll/Ist oder Urlaub.

### 🐛 Behoben

- **Linux-Installer: kein Ausräumen fremder Ordner mehr.** `install.sh` nimmt als Installationsverzeichnis nur noch einen absoluten Pfad, nie `/` und keinen nicht leeren Ordner ohne PraxisZeit-Installation (`praxiszeit-server.py` oder `config/praxiszeit.conf`) — wie bisher schon der macOS-Installer; `install-local.sh` erkennt eine Installation ebenso nicht mehr schon an einem Ordner `config/`. Ein vertipptes `/usr/local` hätte sonst dort `bin/` ersetzt und alle übrigen Einträge in `.quarantaene-*` verschoben. Abbruch mit Meldung direkt nach der Frage, vor jeder Änderung.
- **Update hängt nicht mehr an kaputten Arbeitszeit-Blöcken (Migration 078).** Stand in einer Verlaufszeile oder Person eine strukturell kaputte Blockwoche (Block ohne Ende, Uhrzeit mit Sekunden, `blocks` als Objekt, kaputtes JSON), brach die Migration ab und das Update auf 1.26.1 oder neuer scheiterte. Solche Zeilen bleiben jetzt unverändert, wie die Anwendung sie auch sonst als „keine Blöcke“ liest.

### 📖 Dokumentation

- **„So rechnet PraxisZeit“ mit dem Code abgeglichen:** Überstundenkonto mit Übertrag, Gutschrift für Krank/Fortbildung an freien Sondertagen und verkürzten Tagen, eigene Gründe und Kind-krank-Kontingent, Anspruchswechsel im Jahr, Urlaub ohne Stundenzählung, Jahresend-Warnung, Teilnahme an Betriebsferien, fester Monats-Soll (anteilig bei Eintritt/Austritt), Löschen eines Jahresabschlusses; zwei neue, mit der echten Berechnung geprüfte Rechenbeispiele. `docs/BERECHNUNGEN.md` §8.2 beschrieb die Zählung genommener Urlaubstage noch als Stunden ÷ Tagessoll.
- Kurzanleitungen und `UPDATE.md` nennen die Schichtpläne im Wechsel und den strengeren Linux-Installer.

### 🔧 Abhängigkeiten

- Backend: fastapi 0.162 → 0.168, uvicorn 0.54 → 0.57, holidays 0.107 → 0.110 (Feiertage aller 16 Bundesländer 2025–2029 byte-identisch), transitiv u. a. cryptography 50 → 51, httpx 0.28 → 0.29, sqlalchemy 2.0.57 → 2.0.59, pydantic 2.14.4, python-dateutil 4.0 (nur über holidays). Build-Werkzeug setuptools 80 → 84 (PYSEC-2026-3447, GHSA-xmj3-9gf7-h52w; nur Bau von odfpy in den nativen Paketen).
- Frontend/E2E/Werkzeuge: Patch-/Minor-Stände (u. a. vite 8.4, axios 1.22, react-router-dom 7.18.7, tailwindcss 4.3.5, typescript-eslint 8.76, @playwright/test 1.66, puppeteer 25.19). `npm audit` ohne Befund.

## [1.27.0] - 2026-12-09

### ✨ Neu

- **Mitarbeitende laden ihre Monatsübersicht herunter (#596).** Im Monatsjournal („Mein Monat“) stehen die Knöpfe **Herunterladen: PDF · Excel · ODS**. Die Datei entspricht dem Monatsblatt der Verwaltung, enthält aber nur die eigene Person (`GET /api/journal/me/export?month=YYYY-MM&format=pdf|xlsx|ods`, 20 Aufrufe je Minute, Monat 2000–2100). Eigene Krankheitstage stehen im Klartext; bei „Login als“ werden sie wie in der Ansicht maskiert.
- **Änderungsprotokoll: Altzeilen nach einem Schlüsselwechsel anerkennen (#595).** Wurde eine Sicherung von vor 1.23.0 mit einem anderen `SECRET_KEY` eingespielt, meldet die Prüfung des Änderungsprotokolls die alten Zeilen als verändert. Erkennt sie das Muster (nur alte v2-Zeilen, Kette und Kettenende intakt), bietet die Karte „Prüfung des Änderungsprotokolls“ den Knopf **Altzeilen anerkennen…** (Grund ≥ 10 Zeichen, Passwort-Rückfrage). PraxisZeit schreibt einen versiegelten Vermerk mit den Fingerabdrücken der anerkannten Zeilen; spätere Änderungen an ihnen fallen weiter auf. Das Löschen der anerkennenden Verwaltungsperson ist danach gesperrt (nur Anonymisieren). Bei neueren Sicherungen hilft nur das Zurücklegen des alten Schlüssels (docs/BACKUP.md).

### ✨ Verbessert

- **Arbeitszeit-Dialog: Misch-Tage beim Anerkennen erklärt (#580).** Senkt eine Änderung an einem Tag mit Zeiteintrag und Abwesenheit die Gutschrift der Abwesenheit stärker als das Tagessoll, nennt der Kasten zur Verkürzung jetzt den Tag (z. B. „Mo 05.10. 4:00 h → 2:00 h“). In „Einträge, die Zeit verlieren“ trägt der Eintrag dieses Tages das Kennzeichen „Misch-Tag“, und eine Zeile erklärt: Wird der Eintrag anerkannt, ist die Senkung keine Verkürzung. Steht kein Eintrag dieses Tages in der Liste, sagt die Zeile, dass sich die Senkung nicht durch Anerkennen vermeiden lässt.

### 🐛 Behoben

- **Native Installation: keine Warnung mehr bei einzelnen verspäteten PostgreSQL-Prüfungen (#579).** Der Wachhund meldet „PostgreSQL-Port …: Zustand nicht feststellbar“ erst, wenn die Prüfung dreimal in Folge (etwa 15 s) kein Ergebnis bringt. Ein einzelner Treffer unter Last (Virenscan, Sicherung) steht nur noch als Info im Protokoll. An Neustart- und Abbruchentscheidungen ändert sich nichts.

### 📖 Handbuch

- **Neue Bilder für die Funktionen aus 1.25.0 (#578):** „Arbeitszeit ab dem ersten Arbeitstag“ (Hinweis „Ab … übernehmen“), die Liste „Einträge, die Zeit verlieren“, das Sammel-Anerkennen im Monatsjournal und „Problem melden“ für Mitarbeitende (Vorschau) und Praxisleitung (Protokollauszug). Neue Abschnitte „Einträge, die Zeit verlieren: Was bedeuten die Haken?“, „Wie erkenne ich mehrere Einträge auf einmal an?“ und im Mitarbeiter-Handbuch „Was bedeutet das kleine „?“ neben einer Überschrift?“. Das Bild „Neue:n Benutzer:in anlegen“ zeigt die feste Kopfleiste wieder vollständig.

## [1.26.1] - 2026-12-05

### 🐛 Ist und Soll minutengenau (#592)

- **Ist-Summen um bis zu eine Minute zu hoch/niedrig (Meldung einer Praxis).** `TimeEntry.net_hours` rundete jeden Zeiteintrag auf 0,01 h, die Summen (Ist Monat/Jahr, Saldo, Überstundenkonto, Wochenübersicht, Journal-Summen, Datei-Exporte) addierten die gerundeten Werte: 5 × 4 h 10 + 4 h 20 ergab 25,18 h (25:11) statt 25:10, im gemeldeten Februar Ist 59:31 und Saldo +2:31 statt 59:30 und +2:30. `net_hours` rechnet jetzt aus ganzen Sekunden mit 6 Nachkommastellen (4 h 10 → 4,166667), dazu `TimeEntry.net_minutes` (ganze Minuten). Gerundet wird erst für die Anzeige. Die Summe der Liste „Zeiterfassung“ zählt in ganzen Minuten.
- **Soll aus Arbeitszeit-Blöcken minutengenau (Migration 078).** Das Tagessoll aus Blöcken war ebenfalls auf 0,01 h gerundet (08:00–12:05 → 4,08). `hours_monday…friday`/`weekly_hours` (Personen und Verlaufszeilen) sowie `absences.hours`/`raw_hours` tragen jetzt 6 Nachkommastellen; die Migration rechnet das Soll jeder Verlaufszeile mit Blöcken aus ihren Blöcken neu (4,083333) und zieht die Stunden gebuchter Abwesenheiten nach, die genau dem alten Tagessoll bzw. dessen Hälfte entsprachen. Von Hand eingetragene Tagesstunden und Altfenster (Migration 073) bleiben unverändert. Ein genau nach Plan gestempelter Tag ergibt Saldo 0, auch über einen Monat. Das gleichmäßige Tagessoll (Wochenstunden ÷ Arbeitstage) ist ebenfalls nicht mehr auf 0,01 h gerundet (20 h an 3 Tagen → 6:40 h statt 6,67 h).
- **Verhaltensänderung:** Ist, Soll und Saldo laufender und vergangener Monate können sich gegenüber 1.26 um Minuten verschieben (der bisherige Rundungsfehler entfällt). **Abgeschlossene Jahre werden nicht neu berechnet** — ihr eingefrorener Übertrag bleibt, eine heutige Rechnung über diese Jahre kann um Minuten davon abweichen. ArbZG-Berichte zählen Tage „> 8 h“ bzw. „> 10 h“ jetzt in ganzen Minuten (3 × 2 h 40 = 8:00 h ist kein Tag über 8 h mehr). Datei-Exporte schreiben Tageszellen weiter mit 2 Nachkommastellen; die Farbe der Tages-Differenz folgt dem angezeigten Wert.

### 🔒 Sicherheit (Audit 2026-11-28)

- **Endlöschung von Verwaltungspersonen bewahrt Nachweise über Dritte (B-1).** `DELETE /api/admin/users/{id}/purge` antwortet mit 409 „… Bitte das Konto stattdessen anonymisieren.“, wenn die Person Vermerke früherer Endlöschungen oder Ketten-Neuverankerungen verfasst hat (dauerhaft; ausgenommen der Vermerk des nächtlichen Aufbewahrungs-Purges über die eigenen Zeilen der Person — er geht bei ihrer Endlöschung mit, seine Kettenglieder übernimmt der neue Vermerk) oder Verwaltungsvorgänge bzw. Art.-9-Nachweise (Einstellungen, Feiertage, verkürzte Tage, Betriebsferien, Gesundheitsdaten-Exporte, Lizenzvermerke) innerhalb der letzten 730 Tage bzw. seit der Deaktivierung. Andere Vermerke kann kein Löschpfad mehr entfernen (`audit_chain_service.delete_rows`), und das Anonymisieren leert ihre Notizen nicht mehr — die Prüfung des Änderungsprotokolls bleibt intakt. Die Liste der Löschkandidaten nennt den Grund (`purge_blocked_reason`).
- **Anonymisieren behält Abwesenheiten (B-2).** Abwesenheiten gehören zu Saldo und Urlaubskonto der Aufbewahrungsjahre und bleiben stehen; bereinigt werden nur Notiz und eigener Abwesenheitsgrund. Bisher gelöschte Abwesenheiten früherer Anonymisierungen lassen sich nicht wiederherstellen.
- **Passwort-Rückfrage für Verwaltungszugänge (EXT-01).** Passwort setzen (jedes Konto), ein Admin-Konto anlegen, eine Person zur Verwaltung befördern und ein deaktiviertes Admin-Konto reaktivieren verlangen das Passwort der handelnden Verwaltung (Feld `current_password`; fehlt → 422, falsch → 400, nach fünf Fehlversuchen 429 und Abmeldung). **API-Änderung** für Skripte, die diese Routen nutzen.
- **Linux-Installer: keine root-Operationen auf Pfaden des Dienstkontos (SR-01).** Installationsordner, `bin/`, `app/` und `praxiszeit-server.py` gehören root; `bin/` und `app/` werden beim Update aus dem Paket neu aufgebaut statt überkopiert. Alles unter `data/`, `logs/`, `config/` legt der Installer als Dienstkonto an (eigene Sitzung ohne Terminal); Links an verwalteten Pfaden brechen das Update mit Meldung ab (Hinweis in docs/UPDATE.md). Fremde Einträge in der Installationswurzel werden in einen root-eigenen Ordner `.quarantaene-*` verschoben (nichts gelöscht).
- **macOS-Installer führt keinen Code des Dienstkontos mehr als root aus (SR-02).** `SECRET_KEY` per `openssl`, `bin/`/`app/` root:wheel und beim Update gespiegelt, Prozesse des Dienstkontos vor dem Update beendet, fremde Einträge und root-eigene Protokolldateien in `.quarantaene-*` verschoben; launchd-Protokolle liegen jetzt unter `/Library/Logs/PraxisZeit/`.
- **`praxiszeit-server.py` verweigert root auf dienstkonto-eigenen Installationen** und nennt die passende Zeile `sudo -u praxiszeit …` (bzw. `_praxiszeit`). `reset-admin-password` und `restore` laufen dort nur noch als Dienstkonto.
- **Review-Nachträge zum Audit:** Das Anonymisieren lässt die Angaben zu den Kettengliedern in Vermerken unangetastet (es ersetzt nur Fundstellen von Name/E-Mail). Die Endlöschung sperrt zuerst das Zielkonto und prüft erst danach, was sie entfernen darf. macOS-Installer: vor dem Update werden auch die launchd-Domänen des Dienstkontos (`user/<uid>`, `gui/<uid>`) beendet. Linux-Installer (`install.sh`, `install-local.sh`): root-eigene Einträge direkt in `logs/` (z. B. ein von `reset-admin-password` oder `restore` als root angelegtes `praxiszeit.log`, an dem der Dienst sonst mit `PermissionError` scheiterte) werden wie unter macOS nach `.quarantaene-*/logs/` verschoben; bei aktivem SELinux erhalten `bin/`, `app/` und `praxiszeit-server.py` per `restorecon -RF` den Standardkontext des Zielorts (`install.sh`); liegt das entpackte Paket im Installationsverzeichnis, bricht der Installer vor jeder Änderung mit Meldung ab. root-eigene Reste eines abgebrochenen früheren Laufs (`.bin.new.*` usw.) entfernt `install.sh` statt sie in die Quarantäne zu legen. Benutzerformular: Verlangt der Server die Passwort-Rückfrage, obwohl das Formular sie nicht erwartet hat (Rolle zwischenzeitlich geändert), öffnet sich der Dialog „Ihr Passwort“ statt nur einer Fehlermeldung. `docs/UPDATE.md`: Konfig-Sicherung außerhalb der Installationswurzel, Quarantäne-Ordner prüfen und löschen, Rollback-Hinweis zum vollständigen Ersetzen von `bin/`/`app/`; `docs/INSTALL-NATIVE.md`: Rechte-Fix ohne `chown -R`.

### 🔍 Release-Review 1.26.1

- **Arbeitszeit-Blöcke mit genau 60:00 h pro Woche.** Seit #592 gilt die 60-h-Grenze den Netto-Minuten; bei Tagen, die kein Vielfaches von 3 Minuten sind, ergibt die Summe der minutengenauen Tageswerte 60,000001 h. Das Anlegen einer Person mit solchen Blöcken scheiterte im Formular mit 422 („Die Wochenstunden dürfen höchstens 60 betragen.“), eine solche Arbeitszeit-Änderung wurde gespeichert, aber die Antwort und danach jeder Abruf der Person (Benutzerliste, Profil, Anmeldung) endeten mit HTTP 500. Die Leseschemas haben keine Obergrenze mehr, und beim Anlegen mit Blöcken zählt allein die aus den Blöcken abgeleitete Zahl.
- **macOS-Installer:** Liegt das entpackte Paket im Installationsordner (auch in einem Unterordner), bricht der Installer jetzt vor jeder Änderung ab — wie unter Linux. Bisher verschob die Aufräumprüfung (SR-02) den Paketordner, nachdem `bin/` und `app/` schon entfernt waren, und der Dienst startete ohne Programmdateien neu.
- **ODS-Export:** Eine Tagesdifferenz knapp unter null erscheint als „0.00“ wie in XLSX und PDF, nicht als „-0.00“.
- **Doku:** Admin-Cheatsheet (Anonymisieren: Notizen an Zeiteinträgen bleiben als §16-Beleg), `docs/BACKUP.md` (Sicherung als Dienstkonto nach `data/backups/` schreiben, nie per `sudo cp`/`chown`), `docs/NATIVE-BETRIEB.md` (`restore` als root auf Installationen mit Dienstkonto), Handbuch Praxisleitung (auch „2FA zurücksetzen“ fragt nach dem eigenen Passwort).

### 🔒 Abhängigkeiten

- `npm audit fix` ohne Major-Sprung: Frontend `minimatch` 11.0.10 (GHSA-cf2h-pxjq-68xw u. a., nur Build), `react-router`/`react-router-dom` 7.18.7 (GHSA-qhgm-jj2j-75wj, GHSA-2rq8-3rm6-2w8f), `cross-spawn` 7.1.2, `terser` 5.51.4; `tools/` `ws` (Puppeteer). Der Service Worker lädt weiter alle 43 Dateien vor. Ersetzt Dependabot-PR #591.

### 🧪 Folgeaufgaben 1.26.0 (#589)

- Neun veraltete E2E-Specs an das gewollte Verhalten angeglichen (volle Suite 159/0).
- Urlaubsplanung: offene Änderungsanträge ohne N+1-Abfragen (Abwesenheiten, Feiertage, Sondertage und Vertragsverlauf einmal vorab geladen).
- Windows-Testumgebung (`tools/win-test`): Seed/Verify im Update-Lauf, Fertig-Marke `done.txt`, Abbruch bei `!` im Kennwort.

## [1.26.0] - 2026-11-27

### ✨ Urlaub planen auf der Seite „Abwesenheiten“ (#585, Kundenwunsch)

- **Karte „Urlaub {Jahr}“ über dem Kalender.** Mitarbeitende sehen für das angezeigte Jahr (Monatsansicht: Jahr des Monats, Jahresansicht: gewähltes Jahr) Anspruch und Übertrag, gebuchte Tage mit „davon Betriebsferien“, offene Urlaubs- und Änderungsanträge und „Noch verplanbar“ (Rest − offene Anträge; rot bei Überplanung). Für ein künftiges Jahr ohne Jahresabschluss steht der Hinweis „Resturlaub aus {Vorjahr} kommt erst mit dem Jahresabschluss dazu.“ Bisher gab es das Urlaubskonto nur für das laufende Jahr im Dashboard; das nächste Jahr sah nur die Verwaltung.
- **`GET /api/dashboard/vacation`** liefert zusätzlich `entitlement_days`, `carryover_days`, `closure_days`, `pending_days` und `plannable_days` (`calculation_service.vacation_planning_figures`). Offene Urlaubsanträge zählen nach der Regel der Antrags-Vorprüfung (#496), über den Jahreswechsel nur mit dem Anteil im Jahr. Offene Änderungsanträge auf Abwesenheiten zählen wie bei der Budget-Prüfung der Genehmigung: neuer Urlaubstag = 1 Tag, Änderung = Netto-Neuverbrauch, Löschung gibt erst mit der Genehmigung frei (`calculation_service.vacation_day_contribution`, vorher `admin_change_requests._vacation_day_contribution`). Betriebsferien über `absence_days`. Die übrigen Felder bleiben unverändert.
- **Handbuch Mitarbeitende:** neue Aufgabe „Wie viele Urlaubstage kann ich noch verplanen?“.
- **Release-Review 1.26.0:** Ein offener Änderungsantrag auf Urlaub an einem Tag, an dem schon eine Abwesenheit steht, zählt nicht mehr als beantragt (die Genehmigung verknüpft dort nur oder lehnt mit 409 ab). Verschiebt ein Änderungsantrag eine Urlaubszeile von außerhalb des Beschäftigungsfensters hinein, kostet das jetzt in Karte und Genehmigung den vollen Tag (vorher Netto 0, obwohl das Konto die alte Zeile nie zählte). Ein negativer Übertrag erscheint als „− 2 Tage Übertrag (Minusurlaub aus {Vorjahr})“ statt „+ -2 Tage Übertrag“. Kontexthilfe „Abwesenheiten“, Handbuch (Kennzahl „Rest nach Buchungen“, Minusurlaub) und `docs/BERECHNUNGEN.md` §8.5 beschreiben die Planungszahlen.

### 🔒 „Problem melden“: Bereinigungsregeln aus pzweb 1b2a639

- Die gemeinsame Bereinigung (`app/core/report_sanitize.py`, wörtliche Kopie aus pzweb 1b2a639, und die C#-Kopie im Setup) entfernt zusätzlich Personennamen-Spalten in Tabellen-/CSV-Köpfen, Schlüssel wie `*_ENC_KEY`, `*PASSPHRASE*`, `REPORT_KEY`, Geheimnisse in maskiertem JSON, `gpg --passphrase`/`setx`/`SetEnvironmentVariable`-Formen und lange Base64-Folgen. Testvektoren: 259 Fälle, 53 Regeln.

## [1.25.0] - 2026-11-21

### ✨ Vertrag ab dem ersten Arbeitstag, Anerkennen im Dialog (Kundenfall 2026-11-20)

- **Hinweis „Ab … übernehmen“ im Dialog „Arbeitszeit anpassen…“.** Wurde die vereinbarte Arbeitszeit einer neuen Person mit dem vorgeschlagenen Datum „heute“ gespeichert, galt vom ersten Arbeitstag bis gestern weiter der Vertrag vom Anlegen (im Fall: 8 h Soll an allen fünf Werktagen statt an zwei). Der Dialog erkennt das, auch nachträglich, und bietet an, die heutige Arbeitszeit ab dem ersten Arbeitstag gelten zu lassen. Die automatisch angelegte Ausgangszeile zählt dabei nicht als echte Änderung (`is_baseline` in der Verlaufsantwort).
- **Einträge, die Zeit verlieren, beim Speichern anerkennen.** Die Vorschau listet jeden Eintrag, der durch die Änderung angerechnete Zeit verliert, mit Häkchen; vorausgewählt sind Einträge an einem „Tag ohne Block“ und an Tagen, die bisher nicht gekappt wurden. Gewählte Einträge erkennt PraxisZeit beim Speichern in derselben Transaktion an (`recognize_entry_ids`, Protokoll `credit_override` mit dem Wert vor der Änderung); Vorschau und Speichern rechnen über denselben Pfad. Verliert danach kein Eintrag mehr Zeit und sinken weder Überstundenkonto noch Urlaubsanspruch, entfällt die Verkürzungswahl; für nicht gewählte Verluste (und z. B. einen ab dem ersten Arbeitstag gesenkten Urlaubsanspruch) gilt sie wie bisher. Der Knopf heißt dann „Speichern und N Einträge anerkennen“. Anerkennen bleibt unumkehrbar.
- **Name bleibt beim Scrollen sichtbar.** Das Benutzerformular hat eine feste Leiste „Bearbeiten: Name (Benutzername)“ mit Speichern und Abbrechen; im Monatsjournal der Verwaltung bleiben Name und Monatsnavigation oben stehen.
- **Teamübersicht:** `GET /api/admin/team-schedule` liefert je Zeile `first_work_day`, damit der Hinweis auch aus der Teamübersicht erscheint.
- **Handbuch:** neue Aufgabe „Die Arbeitszeit gilt erst ab heute – wie korrigiere ich sie ab dem ersten Arbeitstag?“ mit Rechenbeispiel; „Was zeigt mir die Auswirkung vor dem Speichern?“ und „Wie rechne ich Zeit außerhalb der Blöcke doch an?“ nennen die Anerkennen-Liste im Dialog.

### ✨ Mehrere Einträge im Monatsjournal auf einmal anerkennen

- **Sammel-Anerkennen.** Im Monatsjournal der Verwaltung hat jeder Eintrag mit nicht angerechneter Zeit ein Häkchen „Auswählen“; „Alle nicht angerechneten auswählen“ wählt alle des Monats. „Ausgewählte anerkennen (n)“ fragt mit Zahl und zusätzlich angerechneter Zeit nach und erkennt alle gewählten Einträge in einer Transaktion an. Offene und automatisch geschlossene Einträge haben kein Häkchen.
- **Neuer Endpunkt `POST /api/admin/users/{user_id}/time-entries/credit-override`** (`entry_ids`, 1–200, alles oder nichts): Fremde oder unbekannte Eintrags-ID → 404 vor jeder Sperre; scheitert ein Eintrag, nennt der Fehler das Datum („07.10.2026: …“) und nichts wird gespeichert. Antwort `recognized`, `already` (schon anerkannt), `warnings`. Protokoll je Eintrag wie beim einzelnen Anerkennen (`credit_override`).
- **Handbuch:** „Wie rechne ich Zeit außerhalb der Blöcke doch an?“ beschreibt das Anerkennen mehrerer Einträge auf einmal.

### ✨ „?“-Kurzhilfen an den Feldern

- **Kurzhilfe neben dem Feld.** An Feldern der Verwaltung (Benutzerformular, „Arbeitszeit anpassen…“, Monatsjournal, Einstellungen (u. a. Puffer, Feiertage, Sondertage, verkürzte Tage, Abwesenheitsgründe), Admin-Dashboard) und der Mitarbeiterseiten (Dashboard, Stempelkarte, Änderungsantrag) steht ein „?“. Ein Klick öffnet eine kurze Erklärung mit dem Link „Mehr im Handbuch →“ auf den passenden Abschnitt; Esc, ein Klick daneben oder ein Fokuswechsel aus der Erklärung hinaus (z. B. mit Tab) schließen sie, auf dem Smartphone erscheint sie unten am Bildschirmrand. Die Erklärungen stehen in einem Register (`constants/handbookHints.ts`); ein Test prüft, dass jedes Sprungziel im Handbuch existiert und jeder Eintrag auf einer Seite eingesetzt ist.
- **Handbuch:** Beide Handbücher und die Hilfe „Hilfe & Navigation“ nennen das „?“-Symbol im Kapitel zur Navigation.

### ✨ Neu: Problem melden (#557, Protokoll mrd-report-1)

- **Fenster „Problem melden“** (Hilfe → „Fehler melden / Feedback“) für alle: Art „Fehler“ oder „Feedback“, Titel, Beschreibung, optional Bildschirmfoto (PNG/JPEG bis 5 MB) und Rückmelde-E-Mail. **„Vorschau“** zeigt genau den Text, der gesendet wird; PraxisZeit bereinigt ihn vorher einmal über den ganzen Text (E-Mail- und IP-Adressen, Kennwörter und Schlüssel, Namen in Protokollzeilen, Notizen und Begründungen aus Zeiteinträgen). Nach dem Senden erscheinen die Nummer der Meldung und „Bekannte Probleme ansehen“. Scheitert das Senden: „Senden fehlgeschlagen – als Datei speichern?“ — die Eingaben bleiben erhalten, kein automatischer Neuversuch; „Als Datei speichern“ geht auch ohne Internet.
- **Für Admins:** „An Entwickler schicken“ an roten Serverfehler-Meldungen und je Eintrag im Fehler-Monitoring (Art „Absturz“, Titel und Fehlerdaten vorausgefüllt); „Protokollauszug anhängen (bereinigt)“ hängt die letzten Fehler-Monitoring-Einträge und nativ die letzten Zeilen von `logs/praxiszeit.log`/`logs/service-stderr.log` an (höchstens 200 Zeilen).
- **Neuer Meldeweg** `POST https://report.mr-development.de/v1/reports`, ersatzweise einmal `praxiszeit.mr-development.de` nur bei DNS- oder TLS-Fehler; höchstens 15 s. Aktiv nur mit Meldeschlüssel: `[feedback] report_key` (nativ) bzw. `FEEDBACK_REPORT_KEY` (Docker). Ohne Schlüssel bleibt der bisherige Meldeweg. Der Schlüssel erscheint nie in Logs, Vorschau oder gespeicherten Dateien. **Firewall ausgehend:** `report.mr-development.de:443`, ersatzweise und für Updates `praxiszeit.mr-development.de:443`.
- **Windows-Einrichtungs-Assistent:** Scheitert Installation oder Update, zeigt die letzte Seite eine Vorschau mit dem bereinigten Setup-Protokoll sowie „An Entwickler schicken“ und „Als Datei speichern“; ohne eingebauten Schlüssel einen Hinweis, die Datei per E-Mail zu schicken.
- `/api/feedback/` ist von der Lizenz-Schreibsperre ausgenommen (melden geht auch bei abgelaufener Lizenz). Die Meldung trägt eine Installations-ID (in der Datenbank, übersteht Updates).

### 🐛 Behoben (Offline-Cache der App seit 1.22.0 leer)

- **Service Worker lud die App nicht mehr vor.** Seit 1.22.0 (npm-Override `minimatch >= 11.0.1`, #525) fanden die Glob-Muster von `workbox-build` (glob 11 erwartet minimatch 10) keine Dateien; `sw.js` enthielt nur Icons und Manifest, nicht `index.html` und die App-Dateien. Der Override setzt jetzt `glob ^14.0.2` unter `workbox-build` (glob 14 nutzt minimatch 11): 43 Dateien werden wieder vorgeladen, `npm audit` meldet keine Funde mehr (auch GHSA-3g3m-2fjr-6pw4 behoben).
- Neuer Prüfschritt `scripts/check-sw-precache.sh` in `scripts/local-ci.sh` und `tools/build-release.sh`: Ohne `index.html` oder mit weniger als 10 vorgeladenen Dateien bricht der Build ab.

### 🔒 Sicherheit (Abhängigkeiten)

- Docker: Web-Server `nginx:1.31.9-alpine` (vorher 1.31.8) — behebt u. a. CVE-2026-125283 (Pufferüberlauf bei `try_files` + `alias`), CVE-2026-123007 und CVE-2026-123633 (HTTP/2).
- Native Installation: python-build-standalone 20261110 (vorher 20261026), weiter CPython 3.13.18 und OpenSSL 3.5.9, jetzt mit expat 2.10.0 (CVE-2026-113351, -115506, -117610, -118370) und zlib 1.4.
- Windows: PostgreSQL 18.7 (EDB-Installer, vorher 18.6) für Neuinstallationen — behebt die PostgreSQL-Sicherheitslücken vom 12.11.2026, u. a. CVE-2026-120154 (`INSERT … ON CONFLICT` liest Zeilen trotz Zeilenschutz). Linux und macOS bleiben vorerst bei PostgreSQL 18.6: das neue 18.7-Paket der Bezugsquelle startet nicht auf Ubuntu 22.04 und RHEL/Rocky 9. **Docker:** PostgreSQL 18.7 kommt mit `docker compose pull db` (siehe `docs/UPDATE.md`).
- Backend (`pip-audit`, auch gegen das gebaute Image) und `npm audit` in `tools/` und `e2e/` ohne Befund; im Frontend-Build bleibt eine mittlere Meldung zu `glob` 11 (über `vite-plugin-pwa` → `workbox-build`, nur beim Bauen, behoben erst in glob 14).

## [1.24.3] - 2026-11-16

### 🐛 Behoben (Windows-Server-Update 2026-11-16: PraxisZeit blieb nach dem Update gestoppt)

- **Rechte-Prüfung braucht keinen C#-Compiler mehr.** `secure-install.ps1` übersetzte die Prüfung auf harte Links bisher mit `Add-Type`; dabei startet Windows `csc.exe` als Kindprozess. Auf einem Windows Server 2019 scheiterte dieser Start sporadisch mit „Dem Client fehlt ein erforderliches Recht“ (`Win32Exception`), am 15.11. im ersten Lauf, am 16.11. in jedem Lauf einschließlich „Reparieren“. Seit 1.24.2 startet das Update den Dienst nach einer gescheiterten Prüfung bewusst nicht, PraxisZeit stand deshalb still. Die beiden Windows-Aufrufe (`CreateFileW`, `GetFileInformationByHandle`) entstehen jetzt im Speicher (Reflection.Emit): kein Compiler, kein Kindprozess, keine Datei in `TEMP`. Die Prüfung bleibt streng: lässt sich die Zahl der harten Links nicht feststellen, gilt das weiter als Befund.

## [1.24.2] - 2026-11-16

### 🐛 Behoben (Windows-Server-Update 2026-11-15: erster Lauf gescheitert, zweiter erfolgreich)

- **Gesperrte Dateien beim Update werden erklärt und abgefangen.** Scheitert das Kopieren an einer gesperrten Datei (robocopy `FEHLER 32`, im Fall `nssm.exe`; bei einer exklusiv gesperrten Quelle meldet robocopy auch `ERROR 2 … Changing File Attributes`, das Protokoll wertet deshalb jede robocopy-Fehlerzeile aus), nennt das Setup-Protokoll jetzt den sperrenden Prozess (Windows Restart Manager, für Paket- und Zielseite) und alle noch laufenden Programme aus dem Installationsordner und dem entpackten Paket (PID, Elternprozess, Sitzung, Kommandozeile). Danach beendet der Assistent Reste aus dem Installationsordner (erst nach 15 s Wartezeit) und versucht das Kopieren bis zu dreimal erneut, jeweils nach 10 s und mit erneuter Sperrer-Abfrage (auch für die gespiegelten Ordner `bin\python` und `app`). Den eigenen Aufrufer (etwa ein `setup.exe`, das im Installationsordner liegt) beendet er dabei nie. Im Windows-Emulator nachgestellt: Sperrer erkannt („PID … Windows PowerShell Sitzung 1“), Update im nächsten Versuch abgeschlossen. Schon beim Dienststopp wartet er bis zu 15 s, bis kein Programm aus dem Installationsordner mehr läuft (bisher nur `python.exe`).
- **Umgebung am Anfang des Setup-Protokolls:** Windows-Version und -Typ (Arbeitsplatz/Server), Benutzer, Administratorrechte, Sitzung, PowerShell-Version, `TEMP` (mit Schreibtest), freier Speicher, Privilegien und Status des Defender-Echtzeitschutzes.
- **Rechte-Prüfung nicht ladbar:** die Meldung „Die Prüfung auf harte Links ließ sich nicht laden“ nennt jetzt Ausnahmetyp, HResult, innere Ausnahme, `TEMP` und Sitzung.
- **Abschlussmeldung nach Kopierfehler stimmt:** Startet der Assistent den Dienst nach einem Kopierfehler wieder, heißt es „PraxisZeit läuft, aber mit teilweise aktualisierten Programmdateien“ statt „PraxisZeit ist derzeit NICHT gestartet“.
- **Zustand von PraxisZeit-PostgreSQL nach dem Start:** der Assistent wartet bis zu 60 s, bis der Datenbankdienst läuft, und protokolliert die Wartezeit; bisher stand dort direkt nach dem Start „STOPPED“.

### 🔧 Intern

- **Handbuch-Aufnahme bricht nicht mehr am Monatsanfang ab:** Der Stichtag der Demodaten rückt eine Woche vor, wenn der „vergessene“ Werktag sonst im Vormonat läge (die Karte „Fehlende Buchungen im Team“ zeigt nur den laufenden Monat).
- **macOS-Prüfung der Release-Pakete:** arm64 läuft auf `macos-15` (GitHub hat `macos-14` abgeschaltet); der Workflow-Token hat nur noch Leserechte.

## [1.24.1] - 2026-11-15

### 🐛 Behoben (Windows-Update, Kundenfall 2026-11-15)

- **Dienst-Stopp unter Windows ist wieder sauber.** NSSM schickt beim Stoppen Ctrl+C an die ganze Konsole; uvicorn beendete sich darauf selbst, und der Wachhund hielt das für einen Absturz („uvicorn hat sich beendet (Exitcode 0), Neustart 1 von 5…“). Der saubere Shutdown (uvicorn und PostgreSQL-Dienst stoppen) kam nie dran, NSSM beendete den Dienst nach 1,5 s hart, PostgreSQL lief während jedes Updates weiter. Der Wachhund prüft den Stoppwunsch jetzt vor jedem Neustart und wartet in 0,5-s-Schritten; NSSM wartet bis zu 30 s auf den Shutdown (`AppStopMethodConsole 30000`, bei Neuinstallation und bei jedem Update gesetzt). NSSM liest den Wert beim Dienststart ein, er wirkt also ab dem nächsten Start. Beim laufenden Update stoppt der Assistent deshalb zusätzlich den Dienst „PraxisZeit-PostgreSQL“ ausdrücklich (siehe unten).
- **„Reparieren“ überschreibt keine Konfiguration mehr.** Brach ein Update nach dem Kopieren ab, meldete der Ordner schon die neue Version, und Setup bot nur noch „Reparieren“ an. Das lief als Neuinstallation: Ports und Admin-Konto wurden neu abgefragt, `config\praxiszeit.conf` neu geschrieben. „Reparieren“ läuft jetzt wie ein Update (Sicherung, Dienst stoppen, Dateien kopieren, prüfen, starten) und lässt Datenbank, Konfiguration und Admin-Konto unangetastet.
- **Setup-Protokoll als Datei.** Das Protokoll der Fortschrittsseite steht zusätzlich in `logs\setup-JJJJMMTT-hhmmss.log`; vorher war es mit dem Schließen des Fensters weg.
- **Update stoppt auch die Datenbank.** Vor dem Kopieren stoppt der Update-Assistent neben dem Dienst „PraxisZeit“ jetzt auch den Dienst „PraxisZeit-PostgreSQL“ und beendet einen noch laufenden `python.exe` aus dem Installationsordner. Seit Juli hatte kein Update PostgreSQL gestoppt; `bin\postgresql` wurde bei laufender Datenbank überschrieben. Der Zustand beider Dienste steht vor und nach dem Stopp als eine lesbare Zeile im Setup-Protokoll (auch auf deutschem Windows). Lässt sich der Dienst nicht stoppen, startet der Assistent die bisherige Version wieder.
- **Kein Update ohne neue Datensicherung.** Vor dem Update muss in `data\backups` eine neue Sicherung entstehen (bisher war eine gescheiterte Sicherung nur eine Warnung). Gelingt das nicht, fragt der grafische Assistent nach: „Ja“ = ohne neue Sicherung weiter, „Nein“ = Abbruch, PraxisZeit läuft unverändert weiter. Das Setup (`setup.exe`) bricht in diesem Fall ab, **bevor** etwas verändert wird. Ausnahme: Lief PraxisZeit schon vor dem Update nicht (abgebrochenes Update, Neustartschleife, Status „Angehalten“ oder „Startet“), läuft das Update weiter, mit der neuesten vorhandenen Sicherung als Rückfallpunkt (egal wie alt) oder notfalls ohne Sicherung, und schreibt eine Warnung ins Protokoll. So lässt sich das Update, das den Fehler behebt, auch per „Reparieren“ einspielen. Neuer Schalter `-ContinueWithoutBackup` für `update-wizard.ps1` erzwingt das Weitermachen. Einen nur für die Sicherung gestarteten Datenbankdienst stoppt der Assistent bei einem Abbruch wieder.
- **Klare Meldung, wenn nach dem Kopieren etwas scheitert.** Das Update nennt den fehlgeschlagenen Schritt, sagt, dass Datenbank, Sicherungen und Einstellungen in `config\` unverändert sind, dass „Setup erneut starten → Reparieren“ das Update abschließt, und wo die Sicherung liegt. Scheitert erst der Dienststart, weist die Meldung darauf hin, dass schon Datenbank-Migrationen gelaufen sein können und die genannte Sicherung der Rückfallpunkt ist. Bei einem Abbruch vor dem Kopieren heißt es „PraxisZeit ist weiterhin gestoppt“, wenn der Dienst schon vorher stand; ein früherer abgebrochener Lauf kann Programmdateien bereits ersetzt haben (danach „Reparieren“ oder den Dienst von Hand starten).
- **Sicherung vor dem Update bleibt erhalten.** Sie heißt jetzt `praxiszeit_<Zeitstempel>_preupdate-<alte Version>-<neue Version>.sql.gz`, sobald die installierte Version das Kennzeichen kennt (also ab dem Update, das von dieser Version ausgeht). Die drei jüngsten `preupdate`-Sicherungen löscht die Aufbewahrungsfrist nie; bisher verfiel die Sicherung vor einem Update nach 31 Tagen.
- **Neustart-Bremse für den Windows-Dienst.** Wiederholt sich ein Startfehler, startet Windows den Dienst nicht mehr im Minutentakt neu (im April 5521 Neustarts in 4 Tagen, 16 MB Protokoll): NSSM wartet vor jedem Neustart 60 s (`AppRestartDelay 60000`); `AppThrottle` bleibt ausdrücklich beim NSSM-Standard 1500 ms (ein größerer Wert hält den Dienst in „Wird gestartet“, und Windows stoppte ihn im Emulator nach rund 20 s mitten im Start). Gilt für Neuinstallationen und wird bei jedem Update nachgerüstet.
- **Dienstprotokolle rotieren auch im laufenden Betrieb** (`AppRotateOnline`, ab 10 MB), nicht nur beim Dienststart. Rotierte Kopien (`logs\service-stdout-*.log`, `service-stderr-*.log`) löscht PraxisZeit beim Dienststart, wenn sie älter als `[logs] retention_days` sind (Vorgabe 30 Tage, `0` = nie löschen; Speicherbegrenzung nach DSGVO, die Dateien enthalten IP-Adressen und Benutzernamen fehlgeschlagener Anmeldungen). Die aktiven Logdateien bleiben unberührt.
- **Tägliche Sicherung um 03:00 wird nachgeholt**, wenn der PC zu der Zeit aus war, und läuft auch im Akkubetrieb (geplante Aufgabe mit „Aufgabe so schnell wie möglich nach einem verpassten Start ausführen“). Bestehende Installationen bekommen das mit dem Update.
- **Dienst-Stopp ohne kurzen Neustart.** Beendete sich das Backend beim Stoppen vor dem Prozessmanager (Ctrl+C kam bei uvicorn zuerst an), startete der Manager es noch einmal neu. Jetzt wartet er bei einem sauberen Ende bis zu 3 s auf den Stoppwunsch.
- **PostgreSQL-Wachhund arbeitet nicht mehr gegen das Herunterfahren von Windows.** PostgreSQL wird erst nach drei fehlgeschlagenen Prüfungen in Folge (etwa 10 s) neu gestartet, und nicht, wenn Windows herunterfährt, der Datenbankdienst gerade stoppt oder startet, sein Zustand nicht feststellbar ist oder PostgreSQL Verbindungen ablehnt (Start, Stopp, Recovery). Ein Fehler der Dienstabfrage gilt nicht mehr als „Dienst fehlt“; registriert wird der Dienst nur beim Dienststart, nie aus dem Wachhund. Damit entfallen die Meldungen „pg_ctl register failed … Servicemanager nicht öffnen“ beim Herunterfahren.
- **Server nimmt nach einem Netzwerkfehler wieder Verbindungen an.** Nach „Accept failed on a socket“ (WinError 64) lief der Prozess weiter, nahm aber keine Verbindungen mehr an; PraxisZeit war nicht erreichbar, obwohl der Dienst lief. Jetzt beendet sich der Server und wird vom Dienst neu gestartet. Die vielen Meldungen WinError 10054 (Verbindung vom Browser zurückgesetzt) erscheinen nicht mehr im Dienstprotokoll.
- **`restore-backup.bat` startet und stoppt die Datenbank über den Windows-Dienst**; `pg_ctl` dient nur noch als Rückfall, wenn der Dienst nicht antwortet. Die Wartezeit von bis zu 15 s auf die Datenbank gilt jetzt auch bei umgeleiteter Eingabe.
- **`backup.bat` ohne Administratorrechte** meldet „Keine Leserechte auf … – bitte als Administrator ausführen“ (bzw. „Rechtsklick – Als Administrator ausführen“) statt eines Python-Tracebacks oder „PostgreSQL is not running“.
- **Neuinstallation mit `setup.exe` scheitert nicht mehr an „Ordner ist nicht leer“.** Das Setup-Protokoll entsteht bei der Erstinstallation zuerst unter `%TEMP%\PraxisZeit-Setup` und wandert nach dem Lauf nach `logs\` (Release-Review 1.24.1; Fehler entstand mit dem Setup-Protokoll selbst).
- **Abgebrochene Erstinstallation lässt sich fortsetzen.** Liegt die gleiche Version im Ordner, wurde die Datenbank aber nie eingerichtet (kein `config\.db-credentials`), bietet das Setup „Installation fortsetzen“ an und läuft wie eine Erstinstallation ohne Leerordner-Prüfung. Fehlt beim Reparieren nur der Windows-Dienst, registriert ihn der Update-Assistent über `install-service.bat`.
- **`[backup] retention_days = 0` löscht nicht mehr alle Sicherungen**; Werte unter 1 gelten als 1 Tag.
- **Hinweisband „Sicherung veraltet“** berücksichtigt den letzten erfolgreichen Lauf: mit eigenem Sicherungsort (der die nächtliche Sicherung in `data\backups` nicht listet) erschien es sonst dauerhaft.

### ✨ Neu (Betrieb, Log-Auswertung Kundenfall 2026-11-15)

- **Hinweisband zur Datensicherung für Admins.** Oben auf jeder Seite erscheint „Die letzte Datensicherung ist fehlgeschlagen (…): <Fehler>.“ oder „Die letzte Datensicherung ist älter als 36 Stunden (…).“, jeweils mit dem Link „Zur Datensicherung“. Das Band „älter als 36 Stunden“ erscheint nur, wenn planmäßig gesichert wird (Zeitplan in der App eingeschaltet oder native Installation mit dem Zeitplan des Betriebssystems); Docker-Installationen mit Host-Cron (`tools/docker/backup.sh`) oder abgeschaltetem Zeitplan sehen es nicht. Ein fehlgeschlagener Lauf wird immer gemeldet. Das Band fehlt im SaaS-Betrieb und während „Ansicht als Mitarbeiter“; der Stand wird höchstens alle 10 Minuten neu geprüft. Bisher stand die Warnung nur auf der Seite „Datensicherung“.
- **Seite „Datensicherung“:** neue Warnung bei fehlgeschlagenem letztem Lauf (mit Fehlertext) und bei fehlgeschlagener Kopie in das zweite Sicherungsziel. Nach „Jetzt sichern“ gleicht sich das Hinweisband sofort an; schlägt „Jetzt sichern“ fehl, zeigt die Seite gleich die rote Fehlermeldung des Laufs.
- **Ergebnis jedes Sicherungslaufs** steht in `data/backups/.last-result.json` (ok, Zeitpunkt, Datei, Größe, Fehler, Spiegel, geprüft); `GET /api/admin/backups` liefert es als `last_result` (fehlende oder kaputte Datei → `null`). Geschrieben von der nativen Sicherung, „Jetzt sichern“ und dem Docker-Zeitplan.
- **Zweites Sicherungsziel (nativ):** `[backup] mirror_dir` in `praxiszeit.conf` (oder Umgebungsvariable `BACKUP_MIRROR_DIR`) kopiert jede Sicherung zusätzlich dorthin, etwa auf eine zweite Platte oder ein Netzlaufwerk. Ein relativer Pfad gilt ab dem Installationsordner; angelegt wird nur der letzte Ordner selbst. Scheitert die Kopie, bleibt die Sicherung gültig, das Protokoll warnt und der Status meldet `mirror_ok: false`. Im Spiegel gilt dieselbe Aufbewahrungsfrist.
- **Jede native Sicherung wird nach dem Schreiben vollständig zurückgelesen** (Lesbarkeit, Schlusszeile von pg_dump, Signatur). Fällt die Prüfung durch, gilt die Sicherung als gescheitert: die Datei bleibt liegen, ältere Sicherungen werden nicht gelöscht. Ist eine Sicherung mehr als 50 % kleiner als die vorige, warnt das Protokoll.
- **`praxiszeit-server.py backup` meldet Fehler im Exitcode:** 0 = Sicherung erstellt und geprüft, 1 = PostgreSQL läuft nicht, sein Zustand ist nicht feststellbar oder es fehlen Leserechte (bitte als Administrator ausführen; bei nicht feststellbarem Zustand entsteht kein Fehlerstatus), 2 = Sicherung gescheitert. Bisher endete auch ein Fehlschlag mit 0. Neue Option `backup --label <text>` (Kleinbuchstaben, Ziffern, Punkt, Bindestrich, höchstens 40 Zeichen) ergibt `praxiszeit_<Zeitstempel>_<label>.sql.gz`.
- **`[server] allowed_hosts` (nativ):** erlaubte Hostnamen bzw. IP-Adressen für den Host-Header-Schutz, kommagetrennt oder als Liste, z. B. `allowed_hosts = "praxis-pc,192.168.1.10"`. Verglichen wird exakt (Kleinschreibung, ohne Port); `localhost` und `127.0.0.1` ergänzt PraxisZeit selbst (außer bei `"*"`), sonst schlüge die eigene Startprüfung mit HTTP 400 fehl. Ohne Eintrag gilt wie bisher `*`.
- **Gesperrte Anmeldungen unter „Konto-Vorgänge“.** Sperren nach zu vielen falschen Anmeldeversuchen (5 von einer Adresse bzw. 50 insgesamt in 15 Minuten) stehen als „Anmeldung vorübergehend gesperrt (zu viele Fehlversuche) – ggf. Passwort zurücksetzen“ mit dem betroffenen Konto in der Liste, je Sperre genau ein Eintrag; das Passwort wird nie gespeichert.

### 🐛 Behoben (Protokolle und Betrieb, Log-Auswertung Kundenfall 2026-11-15)

- **Anmeldung: Leerzeichen vor oder nach dem Benutzernamen werden ignoriert**, z. B. von der Autovervollständigung am Handy. Bisher hieß es dann „falsches Passwort“, und der Versuch zählte für die Sperre mit. Konten, deren Benutzername versehentlich mit einem Leerzeichen am Rand gespeichert wurde, melden sich weiter an. Beim Anlegen und Umbenennen in der Benutzerverwaltung entfernt PraxisZeit Leerzeichen am Rand; ein Name, der sich nur dadurch von einem bestehenden unterscheidet, gilt als „Benutzername bereits vergeben“.
- **Datenbank kurz nicht erreichbar → 503 statt 500.** Läuft eine Anfrage, während PostgreSQL neu startet, antwortet der Server mit HTTP 503 „Datenbank kurz nicht erreichbar – bitte in ein paar Sekunden erneut versuchen.“ und `Retry-After: 5`, ohne Eintrag im Fehler-Monitoring. Dauerhafte Verbindungsfehler (falsches Datenbank-Passwort der App, fehlende Datenbank, zu viele Verbindungen) bleiben ein Fehler 500 mit Eintrag im Fehler-Monitoring. Die Protokollzeile nennt die Ursache.
- **Protokolle mit Uhrzeit:** Meldungen von uvicorn und der Anwendung (z. B. „AUTH login_failed“, Tracebacks, Warnungen) in `service-stderr.log` bzw. `service-stdout.log` tragen Datum, Uhrzeit und Loggername (Konfiguration `data/uvicorn-log.json`, wird beim Start geschrieben). AUTH-Zeilen (Anmeldung, Sperre, Abmeldung, Passwortwechsel) haben Uhrzeit und `ip=…` und stehen genau einmal darin; erfolgreiche Anmeldungen und Abmeldungen werden jetzt auch protokolliert. Gilt auch für das Docker-Log.
- **Weniger Rauschen im Zugriffsprotokoll.** Erfolgreiche Abfragen der Stempeluhr und der Zähler offener Anträge (Polling) erscheinen nicht mehr, Fehler wie 401 oder 500 weiter. Ist die Sitzung abgelaufen, fragt die Oberfläche Zähler und Stempelstatus nicht mehr jede Minute ab (bis zur nächsten Anmeldung oder zum nächsten Seitenwechsel). Listen-Abrufe gehen ohne Umleitung (HTTP 307) direkt an den Server.
- **Sauberes Beenden:** Der Server schließt beim Beenden seine Datenbankverbindungen; die Meldungen „unexpected EOF“ bzw. 10054 im PostgreSQL-Log beim Dienststopp entfallen.
- **PostgreSQL-Log je Wochentag (nativ):** `logs/postgresql-Mon.log` … `postgresql-Sun.log` statt einer Datei `postgresql.log`, die seit der Installation wuchs; gilt auch für bestehende Installationen. Die Dateien reichen rund eine Woche zurück (sechs volle Tage plus heute): beim Dienststart leert PraxisZeit Dateien der Vorwoche, auch auf PCs, die abends ausgeschaltet werden (geleert, nicht gelöscht). Jede Zeile nennt Benutzer@Datenbank/Anwendung (`praxiszeit-app`, `praxiszeit-backup`, `praxiszeit-migrate`). Das alte `postgresql.log` wird nicht mehr geschrieben und nach `[logs] retention_days` gelöscht.
- **Startdiagnose von PostgreSQL unter Windows:** Scheitert der Start, stehen im Protokoll Rückgabecode und Ausgabe von `net start`, der Dienstzustand (`sc queryex`, mit Exitcode) und die PostgreSQL-Einträge der letzten 10 Minuten aus dem Windows-Ereignisprotokoll (Anwendung). Ausgegeben werden nur Logdateien dieses Startversuchs; ein veraltetes `logs\postgresql-startup.log` wird einmalig in `postgresql-startup.log.old` umbenannt. Der Hinweis auf die Visual-C++-Laufzeit erscheint wieder, wenn kein aktuelles Log vorliegt.

## [1.24.0] - 2026-11-12

**Enthält die Datenbank-Migration `077_legacy_half_day`.** Vor dem Update wie immer eine Sicherung anlegen.

### ✨ Neu

- **Grafisches Handbuch in der App.** Die Hilfe unter „Hilfe“ (`/help`) zeigt das Handbuch jetzt mit Bildschirmaufnahmen, Markierungen, Merkkästen, Zeichnungen und Beispielrechnungen statt als Textliste, in drei Büchern: „Praxisleitung“, „Mitarbeitende“ und „So rechnet PraxisZeit“ (Verwaltung sieht alle drei, Mitarbeitende die beiden letzten; Adresse `/help/<Buch>`). Der Menüpunkt „Hilfe“ in der Seitenleiste öffnet diese Seite. Im Schnellzugriff rechts bleiben Cheat-Sheet und Schnellstart; der Reiter „Handbuch“ dort entfällt, und der Download-Knopf bietet nur noch Cheat-Sheet bzw. Schnellstart als `.md` an (die Handbücher als `.md` stehen weiter unter `docs/handbuch/`). In der Kontexthilfe führt „Im Handbuch ansehen →“ direkt zum passenden Kapitel.

- **Verfallsdatum des Resturlaubs je Person im Benutzerformular.** Beim Bearbeiten gibt es das Feld „Resturlaub verfällt am“ (ein festes Datum für alle Jahre – nach Ablauf anpassen oder leeren; leer = 31.03. des Folgejahres; ein Datum in der Vergangenheit wird mit einem Hinweis markiert); das Dashboard der Person und die Jahresend-Warnung der Verwaltung nutzen es bereits.

### 🐛 Behoben (Release-Prüfung 1.24.0)

- **Linux-Installation auf Arch/CachyOS mit OpenSSL 4.** Arch liefert seit November 2026 OpenSSL 4 (`libssl.so.4`); die mitgelieferte PostgreSQL braucht `libssl.so.3` und startete dort nicht. `install.sh` installiert in diesem Fall das Arch-Paket `openssl-3` mit (betrifft auch 1.23.0).

### 🐛 Behoben (Funde beim Schreiben der Handbücher)

- **Ruhezeitbericht (§ 5 ArbZG) erkennt Verstöße über die Monats- und Jahresgrenze.** Spätdienst am 30.04. und Frühdienst am 01.05. mit weniger als 11 h Ruhe erscheinen jetzt im Bericht für Mai (bzw. für Januar/das neue Jahr bei 31.12./01.01.); vorher fehlten sie in jedem Bericht.
- **Zeiterfassung: Monatsliste zeigt alle Einträge.** Die Liste war auf 100 Einträge begrenzt und schnitt Monate mit vielen Teilstempeln still ab (Summe zu niedrig); Standard jetzt 500, ein Limit unter 1 wird mit 422 abgelehnt.
- **Zeiterfassung: „Abbrechen“ oben verwirft das Bearbeiten.** Wer einen Eintrag bearbeitet, oben „Abbrechen“ und danach „Neuer Eintrag“ wählte, bekam das Formular mit den alten Werten und überschrieb beim Speichern den alten Eintrag.
- **Zeiterfassung: Datumswechsel ändert das Ende nicht mehr.** Beim Bearbeiten (und bei Blockvorbelegung) sprang „Bis“ auf einen aus dem heutigen Soll gerechneten Wert.
- **Zeiterfassung: Löschfehler nennt den Grund** (z. B. anerkannter Eintrag nur per Änderungsantrag) statt „Fehler beim Löschen“; die Bestätigung ist gegen Doppelklick geschützt.
- **Stempelwidget: bleibt nicht auf dem falschen Knopf stehen und geht nicht nach.** Nach „Bereits eingestempelt“ (anderes Gerät) lädt es den Status neu, ebenso bei Rückkehr in den Tab; die Laufzeit wird aus der Uhr berechnet statt per Tick gezählt (Hintergrund-Tabs).
- **Mitarbeiter-Dashboard: Abwesenheits-Kachel zählt nach Tagen.** Krank, Fortbildung, Überstundenausgleich und Sonstiges werden serverseitig tagebasiert gezählt (Tagessoll des jeweiligen Tages, Halbtage 0,5, auch ohne Stundenzählung); neu ist die Kachel „Bez. Freistellung“. Vorher rechnete die Seite mit dem heutigen Tagessoll und ließ bezahlte Freistellung weg.
- **Mitarbeiter-Dashboard bleibt bei Teilausfällen benutzbar.** Fällt ein Nebenendpunkt aus, bleiben Soll/Ist/Saldo sichtbar und ein Hinweis bietet „Neu laden“; bei Totalausfall erscheint ein Fehlerblock mit „Erneut laden“. Auch die Aktualisierung nach dem Stempeln übernimmt jede erfolgreiche Quelle einzeln.
- **Monatsjournal protokolliert das Lesen von Gesundheitsdaten nur einmal je Admin, Person und Monat und 10 Minuten.** Bisher erzeugte jedes Neuladen nach dem Speichern eine eigene Zeile im Änderungsprotokoll.

- **Abwesenheiten (Verwaltung): Monatsfilter zeigt nur Tage des Monats** (abw-01). Einzeltage einer Mehrtagesbuchung aus dem Vormonat erschienen im Folgemonat, samt falscher Eintragszahl. Jede Zeile zeigt jetzt ihr eigenes Datum mit Wochentag (auch in „Meine Abwesenheiten“) und, falls vorhanden, den Namen des eigenen Abwesenheitsgrunds (abw-08).
- **Abwesenheits-, Antrags- und Betriebsferien-Listen schneiden nicht mehr bei 100 Zeilen ab; Limit unter 1 wird mit 422 abgelehnt** (abw-02, abw-14). Standard jetzt 500.
- **Abwesenheitskalender: Formular wird sichtbar.** Ein Klick auf einen Tag (oder das Plus der Handy-Liste) scrollt zum Formular und setzt den Fokus auf das Datum (abw-07). Monatswechsel lädt eigene Abwesenheiten und Feiertage nicht mehr neu (abw-15). Die Krankmeldung im Urlaub prüft auch das Nachbarjahr (abw-10). Verwaltungskonten buchen bei Genehmigungspflicht wie bisher direkt (abw-11).
- **Urlaubsanträge: gleiche Sperren wie die Direktbuchung** (abw-03). Mitarbeitende beantragen keine vergangenen Tage und keine Tage in abgeschlossenen Jahren (Änderungsantrag bzw. Verwaltung); eine bestehende Abwesenheit im Zeitraum wird schon beim Stellen gemeldet (409) statt erst bei der Genehmigung. Gilt auch beim Bearbeiten eines Antrags.
- **Überstundenausgleich braucht Stunden über 0** (abw-12): Buchung und Antrag mit 0 Stunden werden mit 400 abgelehnt.
- **Antrag bearbeiten: Halbtag und Stundenfeld.** Der Dialog kennt „Halber Tag“ (nur Einzeltage) und zeigt „Stunden“ nur bei Überstundenausgleich; sonst steht ein Hinweis auf das Tagessoll (abw-06).
- **Abgeschlossenes Jahr: Hinweis bei Direktbuchung und Löschen durch die Verwaltung** (abw-05). Der Übertrag ist danach veraltet; die Meldung erscheint wie beim Löschen von Betriebsferien.
- **Betriebsferien anlegen fragt vorher nach** (abw-04): Der Dialog nennt Zeitraum und dass gestempelte Zeiteinträge der Teilnehmenden an diesen Tagen ersetzt werden. Löschfehler nennen den Grund des Servers, und die Rückfrage zum Löschen eines Tages weist auf genehmigte Anträge und Betriebsferien hin (abw-09).
- **Urlaubsanträge (Verwaltung): „Genehmigen/Ablehnen“ zeigt einen Ladezustand** (abw-13); „Stornieren“ richtet sich nach dem Berliner Datum wie der Server.
- **„Buchung fehlt“ ignoriert freie Sondertage.** Ein freier 24./31.12. (Soll 0) erscheint im Dashboard und im Team-Widget nicht mehr als fehlende Buchung.
- **Sonntagsauswertung (§ 11 ArbZG) rechnet im Beschäftigungszeitraum.** Wer im Jahr ein- oder austritt, wird nur mit den Sonntagen seines Beschäftigungszeitraums gezählt; die Pflicht freier Sonntage gilt dann anteilig (aufgerundet), die Zeile trägt den Hinweis „Teiljahr“.
- **Ruhezeitprüfung: Mindestruhezeit 1–24 Stunden.** Ein leeres Feld oder 0 sperrt „Prüfen“ (vorher meldete die Prüfung mit 0 h „keine Verstöße“, die Antwort nannte aber 11 h); die Antwort nennt den tatsächlich geprüften Wert.
- **Jahresabschluss nur noch für abgelaufene Jahre ohne Rückfrage.** Ein künftiges Jahr wird abgelehnt; das laufende Jahr lässt sich nur nach ausdrücklicher Bestätigung abschließen (der Dialog warnt, dass das Soll der verbleibenden Monate ohne Ist eingefroren würde). Der Dialog nennt außerdem, wie viele von Hand eingetragene Übernahmen für das Folgejahr überschrieben werden. Das Admin-Dashboard öffnet auch ohne Browser-Speicher (privates Fenster).
- **Monats- und Wochenbericht zählen Urlaub und Krank gleich.** Vorgebuchter Urlaub zählt in beiden als verbraucht, Krank nur bis zum Stichtag; Abwesenheiten außerhalb des Beschäftigungszeitraums zählen nicht.
- **Ausgeschiedene Personen mit Daten stehen auch in Monats-, Wochen- und Jahres-Abwesenheitsbericht** (wie in den Dateien desselben Zeitraums). Ausgeblendete Personen mit Daten fehlen dort weiterhin, ein Hinweis nennt jetzt ihre Zahl.
- **Gesundheitsdaten-Export: Protokollzeile erst nach erfolgreicher Erzeugung.** Scheitert ein Export, bleibt kein „exportiert“ ohne Lieferung stehen.
- **Berichte & Export:** Ergebnisse der ArbZG-Auswertungen werden beim Ändern von Jahr, Monat oder „Ausgeblendete einbeziehen“ verworfen, ein geleertes Jahresfeld sendet kein `year=NaN` mehr, und Exportfehler zeigen den Grund (z. B. zu viele Anfragen) statt „Export fehlgeschlagen“.

- **Teamübersicht „Arbeitszeiten im Team“: keine abgeschnittenen Beschriftungen mehr.** Schmale Balken zeigten Zeiten wie „13–16:3C“ oder ein einzelnes „15“. Jetzt zeigt der Balken je nach Breite die volle Kurzzeit, nur den Beginn oder nichts; die volle Zeit steht immer im Hover-Text und für Screenreader.
- **Abwesenheit eintragen (Verwaltung und Mitarbeitende): keine erfundene Stundenvorbelegung mehr.** Das Stundenfeld war vorbelegt (Verwaltung: immer 8), obwohl der Server bei ganztägigen Arten das Tagessoll der Person bucht. Jetzt bleibt das Feld bei diesen Arten leer und gesperrt, mit dem Hinweis „Es wird das Tagessoll laut Vertrag gebucht“; nur beim Überstundenausgleich (auch als eigener Grund) ist es frei und der eingetragene Wert zählt – bei Personen mit Tagesplan bucht das System dort das Tagessoll des Tages. „Halber Tag“ richtet sich jetzt nach der tatsächlich gewählten Art, auch bei eigenen Gründen. Die Buchung selbst ändert sich nicht.
- **Löschung einer vergangenen Abwesenheit beantragen.** Mitarbeitende konnten eine Abwesenheit eines vergangenen Tages weder löschen noch die Löschung beantragen: „Löschen“ im Journal tat an reinen Abwesenheitstagen nichts, der Link „per Antrag“ im Abwesenheitskalender führte ins Journal. Jetzt steht an der Abwesenheit „Löschung beantragen“ (Kalender und Journal, Begründung Pflicht); die Verwaltung entscheidet über den Antrag. Betriebsferien-Tage ändert weiterhin nur die Verwaltung (ein Antrag dafür wird abgelehnt).
- **Urlaubsverbrauch alter Buchungen driftet bei ganzen Tagen nicht mehr.** Abwesenheiten von vor 1.9.0 trugen keine Halbtags-Angabe und zählten als „Stunden ÷ heutiges Tagessoll“ – nach einer Arbeitszeit-Änderung verschob sich dadurch der Urlaubsverbrauch (z. B. Vorschau „3 → 3,1 Tage“ ohne betroffene Abwesenheit). Migration 077 kennzeichnet solche Zeilen als ganzen Tag, wo die Stunden genau dem Tagessoll entsprechen; Soll, Saldo und Urlaubsverbrauch ändern sich dabei nicht; solche Zeilen folgen danach aber späteren Arbeitszeit-Änderungen (Rückrechnung und Vorschau) wie neuere Buchungen. Halbe Tage und alle nicht eindeutigen Zeilen bleiben unverändert.
- **Ein Klick auf Text in einem Dialog lässt den Fokus nicht mehr springen.** In allen Dialogen sprang der Dialog nach oben, sobald man auf Text innerhalb eines Beschriftungs-Elements klickte; im Kasten „Verkürzung“ ließen sich deshalb „Rückwirkend …“ / „Ab heute …“ nur über den Radioknopf wählen. Jetzt wählt auch ein Klick auf den Text die Option.
- **Schichtplanung: Werkzeugleiste und Wochenraster laufen bei 1440 px nicht mehr über die Karte.** Die Knöpfe (bis „Plan löschen“) brechen um; die Mitarbeitendenliste steht erst bei sehr breiten Fenstern neben dem Raster, sonst darunter, damit der Freitag sichtbar bleibt.
- **Barrierefreiheit: Dialoge der Schichtplanung und „Vorjahresübernahme“ sind benannte Dialoge** (`role="dialog"`, modal, Name = Überschrift): Slot, Automatisch füllen, Plan-Einstellungen, Plan duplizieren.
- **Fehler-Monitoring zeigt deutsche Statusnamen** (Offen, Ignoriert, Behoben) auch in den Zählern und der Bestätigung; bisher standen dort „open“, „ignored“, „resolved“.
- **Datensicherung: Hinweis zur geplanten Sicherung getrennt nach Docker und nativ.** „Sicherung läuft um HH:30“ gilt nur für Docker; native Installationen sichern über den Zeitplan des Betriebssystems (Linux 02:00, Windows/macOS 03:00). Seite und Handbuch sagen jetzt auch, dass nativ Aufbewahrung und Speicherort der Seite für „Jetzt sichern“ und die Liste gelten: „Jetzt sichern“ löscht ältere Sicherungen im Sicherungsordner (auch die des Betriebssystem-Zeitplans), und ein gesetzter Speicherort blendet die nächtlichen Sicherungen aus der Liste aus.
- **Admin-Dashboard nennt den Monat deutsch** („Oktober 2026“ statt „October 2026“) in der Kachel „Monat“ und im Detail-Dialog.
- **Barrierefreiheit:** Der Plus-Knopf „Neuer Eintrag“ der Zeiterfassung hat auch am Handy einen Namen; der Schalter „Abwesenheitsanträge genehmigungspflichtig“ trägt seine Überschrift als Namen.
- **Formular „Neue:r Benutzer:in“:** Platzhalter der E-Mail `name@praxis.example` statt einer echten fremden Domain.
- **Eigene Abwesenheitsgründe: Eingabefelder mit sichtbarem Rahmen.** „Bezeichnung“ und „Verhalten“ in den Einstellungen (und die Vorschau-Auswahl der Schichtplanung) hatten keinen erkennbaren Rahmen.
- **Einzahl beim XLS-Import:** „1 Eintrag gefunden“, „1 Konflikt“, „1 Hinweis“, „(1 Eintrag)“ statt „1 Einträge“ usw.
- **Dezimalkomma statt Punkt in Anzeigen:** gesetzlicher Mindestlohn („13,90 €/h“), Kind-krank-Anzeige („2,0/15“), Urlaubstage in Benutzerliste und Jahresübersicht („3,0 Tage“), Übertrags-Dialog, Datensicherungen, Rechnungen. Gespeichert wird weiterhin unverändert.
- **Änderungsanträge: Nachtrag trotz offenem Abwesenheitsantrag, mehrere Schichten pro Tag.** Ein offener Abwesenheitsantrag blockiert keinen Zeiteintrags-Nachtrag desselben Tages mehr (vorher falsche Meldung „für diesen Eintrag“); zwei Nachträge mit unterschiedlicher Startzeit am selben Vortag sind möglich. Ein Doppelklick auf „Antrag stellen“ erzeugt keine zwei offenen Anträge mehr.
- **Änderungsanträge für Abwesenheiten: Prüfung schon beim Stellen.** Ein Datum außerhalb des Beschäftigungszeitraums und das „Umbuchen“ einer heutigen oder künftigen Abwesenheit werden beim Stellen abgelehnt statt erst bei der Genehmigung; ein Antrag auf eine inzwischen zur Betriebsferien-Zeile gewordene Abwesenheit wird bei der Genehmigung mit 400 abgelehnt.
- **Monatsjournal (Verwaltung): Bearbeiten einer Abwesenheit mit eigenem Grund löscht sie nicht mehr.** Bei einem eigenen Grund (z. B. „Kind krank“) schickte das Formular den Grundnamen als Art; der Server lehnte die Neubuchung ab, nachdem die alte Abwesenheit schon gelöscht war. Jetzt sind Grund und Art vorbelegt und bleiben beim Speichern erhalten; ein nicht mehr aktiver Grund wird vor jedem Löschen gemeldet.
- **Urlaubsantrag über eine bestehende Abwesenheit: Meldung ohne Art.** „Am TT.MM.JJJJ existiert bereits eine Abwesenheit.“ statt des englischen Typnamens (z. B. „sick“); unter „Login als …“ verriet die Meldung sonst eine Krankmeldung.
- **Änderungsprotokoll der Genehmigung zeigt Pause und Notiz korrekt.** Lässt ein Antrag Pause oder Notiz offen, behält der Eintrag den Wert, und das Protokoll hält ihn jetzt fest statt „leer“.
- **Änderungsantrag mit Typwechsel entfernt den alten Abwesenheitsgrund.** Wechselt der Typ ohne neuen Grund, bleibt kein nicht mehr passender Grund (Kind-krank-Zählung, Ausblendung für Kollegen) am Eintrag.
- **Verwaltung sieht den beantragten Abwesenheitsgrund.** Die Antragsliste nennt Grund-Namen (z. B. „Kind krank“) vor der Genehmigung.
- **Antragsliste der Verwaltung: Zeitraumfilter in Ortszeit, Limit unter 1 wird mit 422 abgelehnt.** Anträge um Mitternacht am Monatsersten/-letzten landen im richtigen Zeitraum; `limit=-1` führte zu einem 500.
- **Sammelgenehmigung bricht bei einem unerwarteten Fehler nicht mehr ab.** Der betroffene Antrag erscheint als fehlgeschlagen, die übrigen werden weiter bearbeitet; ein Fehler beim Neuaufteilen der Betriebsferien nach der Genehmigung meldet die bereits erteilte Genehmigung nicht mehr als Fehler.
- **Änderungsanträge (Verwaltung): Pausenausnahme und Abwesenheitsgrund sind vor dem Genehmigen sichtbar.** Die Antragskarte zeigt die dokumentierte Begründung der Pausenausnahme (§ 4 ArbZG) hervorgehoben und den beantragten Abwesenheitsgrund; die Sammelauswahl weist auf Anträge mit Pausenausnahme hin. Die Liste lädt über 100 Anträge per „Weitere Anträge laden“ nach, die Zahl offener Anträge kommt vom Server, Genehmigen/Ablehnen zeigen einen Ladezustand und aktualisieren das Menü-Badge sofort; ein Ladefehler zeigt eine Fehlermeldung mit „Erneut versuchen“ statt „Keine Anträge“, späte Antworten überschreiben die Liste nicht mehr.
- **Meine Anträge / Antragskarten: Stunden als H:MM, kein „Stunden: h“, kein Absturz ohne Datum;** Leerzustand siezt („Neue Anträge stellen Sie über …“); Zurückziehen sperrt den Knopf während des Aufrufs.
- **Monatsjournal: Lösch-Antrag über das Antragsformular mit eigener Begründung** (statt der festen Begründung „Eintrag fehlerhaft erfasst“); der Antrag im Journal bietet bei einem § 4-Pausenfehler die dokumentierte Ausnahme an.
- **Antragsformular: Pausenausnahme nur dort angeboten, wo sie hilft.** Bei „Pause ist so lang wie der Eintrag“ erscheint kein Begründungsfeld mehr; das Datum ist auf vergangene Tage begrenzt, das Pausenfeld lässt sich leeren, Fehlermeldungen werden Screenreadern angesagt.

### 🔒 Behoben (Review 2026-11-11: Datenschutz und Fehlermeldungen)

- **„Login als …“ zeigt keine Gesundheitsdaten in der Jahreskachel.** Die Abwesenheits-Kachel im Mitarbeiter-Dashboard lieferte unter „Login als …“ weiterhin die Tage für Krank, Sonstiges und Bezahlte Freistellung; jetzt bleiben sie leer („—“) und zählen nicht in „Gesamt“ (wie in der Abwesenheitsliste).

- **„Login als …“ verrät den Abwesenheitsgrund in Anträgen nicht mehr über die Grund-Kennung.** In maskierten Änderungsanträgen war der Grundname ausgeblendet, die Kennung des Grundes aber noch sichtbar und ließ sich nachschlagen; sie bleibt jetzt ebenfalls leer.

- **Fehlgeschlagener XLS-Import zeigt keine Datenbank-Interna mehr.** Bei unerwarteten Fehlern erscheint nur noch „Import fehlgeschlagen – Details stehen im Protokoll.“; die Einzelheiten stehen im Server-Protokoll und in der Protokollzeile des Imports. Fachliche Meldungen (z. B. zur Pause) bleiben unverändert.

### 🐛 Behoben (Review 2026-11-11: Benutzerverwaltung)

- **Benutzerliste: vollständig, ehrlich und sicher bedienbar** (user-06/07/13/14/15/21). Die Liste fordert bis zu 500 Konten an (vorher stilles Kürzen auf 100); fällt die Urlaubs-/Überstundenübersicht aus, steht dort „Erneut laden“ statt endlosem „Lädt…“; schnelles Umschalten von „Inaktive anzeigen“ lässt keine alte Antwort mehr die Liste überschreiben; „Bearbeiten“ scrollt zum Formular und fragt vor dem Wechsel auf eine andere Person nach; „Passwort setzen“ und „Deaktivieren“ fehlen in der eigenen Zeile; Jahr und Fristen rechnen nach Berliner Datum.
- **Teamübersicht: kein rückwirkender Stichtag vorgeschlagen, Besetzung ohne Platzhalter, Fokus nur nach Pfeiltasten** (user-03/04/18/21). Bei einem vergangenen „Stand am“ schlägt „Änderung speichern…“ als „Gültig ab“ frühestens heute vor (mit Hinweis); Personen ohne Stundenzählung zählen nicht mehr in Besetzung und Zeitachse; Tab/Escape holen den Fokus später nicht mehr auf den Block zurück; „heute“ nach Berliner Datum.
- **Benutzerformular: Minuswerte tippbar, Übertrag bleibt unberührt, MiLoG sauber abwählbar** (user-02/05/12/16/17). Anfangssaldo, Urlaubsübertrag, Tagesstunden, Vorjahresübernahme und Urlaubstage halten den getippten Text ("-12,5“ und "0,5“ lassen sich eintippen, Felder lassen sich leeren); Speichern des Benutzerformulars schreibt den Jahresübertrag nur noch bei einer Änderung (vorher wurde ein Jahresabschluss-Übertrag still auf „manuell“ umgestellt und konnte nicht mehr per „Jahresabschluss rückgängig“ entfernt werden); beim Abwählen des Arbeitszeitkontos wird auch die verborgene vereinbarte Monatsarbeitszeit geleert; Datumsfelder, Kalenderfarbe und Schließen-Knopf sind für Screenreader benannt.
- **Arbeitszeit- und Passwort-Dialog schließen nicht mehr per Klick neben den Dialog** (user-09). Ein Fehlklick verwarf Blockplan, Verkürzungsgrund und Notiz bzw. das getippte Passwort.
- **Anonymisierte Konten bleiben anonymisiert** (user-01). „Reaktivieren“ wird für ein nach Art. 17 anonymisiertes Konto mit 400 abgelehnt, und die Anonymisierung ersetzt das alte Passwort durch einen unbrauchbaren Zufallswert.
- **Verwaltung: E-Mail leer = leer, gültiges Format Pflicht** (user-11). Eine geleerte E-Mail-Adresse wird als „keine“ gespeichert (nicht als leerer Text); eine geänderte Adresse ohne gültiges Format wird mit 422 abgelehnt (unveränderte Altwerte blockieren das Speichern anderer Felder nicht).
- **Ausblenden/Einblenden wird protokolliert und gesperrt** (user-20). „Ausblenden“ und „Sichtbar schalten“ (auch per Benutzerformular) erscheinen mit Wer/Wann im Sicherheitsprotokoll; die Oberfläche sendet das Ziel ausdrücklich, zwei parallele Umschaltungen heben sich nicht mehr auf.
- **Datenauskunft (Art. 15): Vertragswerte im Kopf stimmen mit dem Verlauf überein** (user-19). Wochenstunden, Urlaubsanspruch, Stundenzählung, Tagesplan und Arbeitstage stammen aus dem heute gültigen Vertragsstand, nicht aus der nachgezogenen Benutzerzeile; eine zukunftsdatierte Änderung widerspricht dem Export nicht mehr.
- **Löschkandidaten rechnen wie das Löschen** (user-10). Die (noch nicht angezeigte) Liste berücksichtigt auch Abwesenheiten für die Aufbewahrungsfrist und rechnet die Sperrfrist wie die Anonymisierung nach Berliner Datum.

### 🐛 Behoben (Review 2026-11-11: Anmeldung, Profil, Navigation)

- **2FA im Profil abschalten beendet die eigene Sitzung nicht mehr** (auth-01). Das Abschalten macht andere Sitzungen ungültig; die eigene bekommt dabei ein neues Zugangstoken, statt beim nächsten Klick abgemeldet zu werden.
- **Passwort ändern meldet den Erfolg** (auth-02), Profil: Fehlermeldungen (Bild zu groß, Farbe nicht gespeichert) erscheinen rot und die zuvor gewählte Farbe kommt zurück (auth-03); Beschriftungen sind mit den Feldern verknüpft (auth-14); leere oder nur aus Leerzeichen bestehende Namen werden abgewiesen, „Bearbeiten“ startet immer mit den aktuellen Daten (auth-15); „Kopieren“ des 2FA-Schlüssels funktioniert auch ohne Zwischenablage-Zugriff (http-Installationen) mit Hinweis (auth-12); die 2FA-Schritte sind gegen Doppelklick geschützt (auth-13).
- **„Login als“: keine Willkommens-Tour und keine Schreibsteuerelemente im Profil** (auth-08), mit Hinweis, dass Änderungen dort nicht möglich sind.
- **Kurzer Netz- oder Serverfehler meldet nicht mehr ab** (auth-04). Nur eine tatsächlich abgelehnte Sitzung (401/403) führt zur Abmeldung; bei Netzfehler, Neustart des Servers oder Anfragelimit bleiben Sitzung und ungespeicherte Eingaben erhalten. Ein fehlgeschlagenes Neuladen der Systemeinstellungen setzt die Navigation nicht mehr auf Standardwerte zurück (auth-09).
- **Anmeldung führt zurück zur Seite, von der man kam;** eine bestehende Sitzung wird von `/login` weggeleitet (auth-06). Ein Wechsel des Benutzernamens nimmt das 2FA-Feld zurück und das Erscheinen wird Screenreadern angesagt (auth-21).
- **Einstellungen: Bundesland-Wechsel** meldet bei einem Fehler korrekt „nichts gespeichert“ (ohne technischen Text) (auth-05); Kind-krank-Anspruch und Puffer werden nur als ganze Zahl im erlaubten Bereich gespeichert (0–366 bzw. 0–1439), mit deutschen Fehlertexten (auth-16).
- **Navigation und Hilfe:** Journal-Tab auf dem Handy wird markiert (auth-17); „Escape“ im Feedback-Dialog schließt nur den Dialog, der Fokus kehrt beim Schließen der Hilfe zurück (auth-10); der Download im Mitarbeiter-Handbuch-Fenster passt zum gezeigten Reiter (auth-07); geschlossene Schublade und Seitenleiste sind per Tab nicht mehr erreichbar, das Handbuch wird erst beim Öffnen gerendert (auth-18); die Zähler für offene Anträge laden bei Seitenwechsel nach und pausieren im Hintergrund-Tab (auth-19).
- **Fehlerprotokoll darf Antworten nicht verdrängen** (auth-11): ist die Datenbank nicht erreichbar, liefert `/api/health` weiterhin seine 503-Antwort; toter Lizenz-Code entfernt (auth-20).

### 🐛 Behoben (Review 2026-11-11: Betrieb – Import, Sicherung, Updates, Protokolle)

- **XLS-Import: Fehler beim Import meldet den Grund.** Scheiterte der Import, kam „Fehler beim Import“ ohne Begründung (HTTP 500); jetzt antwortet er mit HTTP 400 — fachliche Gründe im Klartext, technische Fehler (z. B. Sperre, Zeitüberschreitung) mit dem Hinweis auf das Protokoll. Fehlertexte bei ungültigen Eingaben (422) werden ebenfalls als Text angezeigt.
- **XLS-Import: Vorschau zeigt übersprungene Zeilen deutlich.** Zeilen, die „Import bestätigen“ überspringt, tragen das rote Kennzeichen „Wird übersprungen“ mit sichtbarem Grund, und die Zusammenfassung nennt „x Einträge werden importiert, y übersprungen“. Die Dateiauswahl ist per Tastatur bedienbar, die Benutzerliste ist sofort gefüllt.
- **Datensicherung: Speicherort lässt sich auf den Standard zurücksetzen.** Leeren des Felds „Speicherort“ und Speichern setzt auf den Standardordner zurück; ein bloßes Ändern von Uhrzeit oder Aufbewahrung schreibt den Standardpfad nicht mehr als eigenen Ort fest. Relative Pfade werden abgelehnt („Bitte einen absoluten Pfad angeben“). Zahlenfelder lassen sich leeren, ohne zu 0 zu springen; die Seite lädt nach Aktionen ohne Vollbild-Spinner. Ist die letzte Sicherung älter als 36 Stunden, erscheint eine Warnung.
- **Datensicherung: zwei Sicherungen in derselben Sekunde überschreiben sich nicht mehr**, und eine fehlgeschlagene zweite Sicherung löscht die gelungene erste nicht. Die geplante Sicherung (Docker) holt einen Lauf nach, den ein Neustart um HH:30 verdrängt hat. Native Installationen: die nächtliche Sicherung hängt bei einer fremden Tabellensperre nicht mehr endlos, ein Fehler beim Aufräumen alter Sicherungen bricht sie nicht ab; die Hinweise auf der Seite nennen den Standardordner.
- **Fehler-Monitoring: „Ändern“ der GitHub-Issue-URL funktioniert**, mit „Abbrechen“. Die Liste zeigt „x von y“ mit „Mehr laden“, die volle Meldung steht im aufgeklappten Bereich, späte Antworten beim Tabwechsel überschreiben die Liste nicht mehr, und Fehlergründe des Servers (z. B. falsches URL-Format) werden angezeigt.
- **Änderungsprotokoll: richtige Zeilen beim schnellen Wechsel von Monat und Person**, und der Personenfilter enthält auch ausgeschiedene und ausgeblendete Mitarbeitende. Die Karten auf Handy und Tablet zeigen wie die Tabelle Pause, tatsächliche Stempel und Anwesenheitsende.
- **Update-Prüfung: „Server nicht erreichbar“ ist nicht mehr „aktuell“.** Eine fehlgeschlagene Prüfung wird gemeldet und nicht für die Browser-Sitzung gemerkt; Sonderzeichen in der Lizenz-ID verfälschen die Abfrage nicht mehr; ein gesperrter Browserspeicher lässt das Dashboard nicht mehr abstürzen.
- **Fehlermeldung beim Bug-Melden:** antwortet der Meldeserver mit einem unerwarteten JSON-Format, erscheint kein „Interner Fehler“ mehr, obwohl die Meldung angekommen ist.

### 🐛 Behoben (Review 2026-11-11: Schichtplanung, Formulare, Navigation)

- **Schichtplanung: Slot speichern ohne Duplikate.** Scheitert nach dem Anlegen die Zuweisung, meldet die Seite das, behält den Dialog im Bearbeiten-Modus (erneutes Speichern aktualisiert den Slot) und legt keinen zweiten an. „Auf Wochentage kopieren“ meldet je Tag, was kopiert wurde und was fehlt.
- **Schichtplanung: Rückfragen und sichere Voreinstellung.** „Slot löschen“ und das Deaktivieren eines laufenden oder freigegebenen Plans fragen nach. „Automatisch füllen“ steht auf „Nur Lücken auffüllen“; „Alle Zuweisungen neu verteilen“ nennt die Folge und verlangt eine Bestätigung. Bei einem über sein Zeitfenster aktiven Plan heißt der Knopf „Dauerhaft aktiv schalten“.
- **Schichtplanung: richtiger Plan, richtige Zeiten.** Eine späte Antwort des vorher gewählten Plans überschreibt den Editor nicht mehr; bei einem Ladefehler erscheint kein alter Plan. Ein Slot außerhalb 06:00–22:00 behält beim Ziehen auf einen anderen Tag seine Uhrzeiten. „Nicht eingewiesen“ erscheint erst, wenn die Einweisungen geladen sind (bei Ladefehler Hinweis); ein Ladefehler der Mitarbeiterliste wird gemeldet.
- **Schichtplanung: Automatik und Zuweisung.** „Automatisch füllen“ überspringt Feiertage und freie Sondertage (Hinweis im Toast), beachtet zeitlich begrenzte Abwesenheiten und Einteilungen in anderen Plänen und rechnet das Überstundenkonto nur für Kandidaten (mit Saldo-Stichtag, im SAVEPOINT). Deaktivierte Personen lassen sich nicht mehr neu einteilen; Doppelbelegungen (überlappende Slots desselben Tages) werden rot markiert, Deaktivierte als „(inaktiv)“ gekennzeichnet.
- **Schichtplanung: Bedienung.** Reiter und Woche/Tag-Umschalter tragen ARIA-Zustände und scrollen auf dem Handy; Datumsangaben im Editor und in der Jahresübersicht stehen als TT.MM.JJJJ (Sie-Form), die Jahresübersicht ist umschaltbar, zeigt den Zeitraum als Text und stellt manuell aktive Pläne als dauerhaft aktiv dar. Auf Touch-Geräten scrollt die Seite wieder über den Slots (Ziehen nach kurzem Halten); Standort umbenennen per Enter/Escape; Einweisungs-Häkchen behalten den Tastaturfokus.
- **PDF-Aushang: Unicode-Namen und Seitenzahl.** Namen mit Zeichen außerhalb des Westeuropäischen („Małgorzata“, Kyrillisch) erscheinen nicht mehr als schwarze Kästchen; jede Seite trägt die Fußzeile „Planname · Seite x von y“.
- **Pflichtfelder sind echte Pflichtfelder.** Formularfelder mit Stern reichen `required`/`aria-required` an das Feld weiter; die Feld-IDs bleiben über Neuzeichnungen stabil.
- **Mobile Navigation und Stempeln.** Der Stempel-Knopf unten folgt dem Stempeln auf der Dashboard-Karte sofort (nicht erst nach bis zu 60 s). Das geöffnete Handy-Menü ist ein modaler Dialog mit Fokusfalle; die aktive Seite trägt `aria-current`, die Lücke in der unteren Leiste entfällt ohne Stempel-Knopf. Das Zeiteintrags-Formular ist nur auf dem Handy ein modales Sheet (Escape schließt); am Desktop ist es ein normaler Seitenblock. Das QR-Fenster hat eine Fokusfalle und schließt keine darüberliegenden Dialoge mit.
- **Abwesenheiten und Datensicherung auf dem Handy.** Die Tabellen scrollen horizontal, damit „Notiz“, „Aktion“ und die Sicherungs-Aktionen erreichbar bleiben.

### 🐛 Behoben (Code-Review 2026-11-11)

- **Änderungsanträge (Verwaltung): Ein Fehler bei „Weitere Anträge laden“ ersetzt die Liste nicht mehr.** Die bereits geladenen Anträge bleiben stehen, der Knopf bleibt zum erneuten Versuch.
- **Meine Änderungsanträge: bis zu 500 statt 100 Anträge.** Die Liste fragt jetzt mit dem Backend-Höchstwert ab; ältere Anträge werden nicht mehr stillschweigend abgeschnitten.
- **Antragsformular: Obergrenze des Datums nach Berliner Kalendertag.** „Gestern“ kam aus dem Browserdatum und wich in anderen Zeitzonen um einen Tag ab.
- **Benutzerverwaltung: Sperrfrist der Anonymisierung zählt Berliner Kalendertage** (14 Tage ab dem Berliner Tag der Deaktivierung, nicht Uhrzeitdifferenzen oder das UTC-Datum); Anzeige, Frist-Ende und Prüfung rechnen einheitlich.
- **Datumsanzeige: ungültige Kalenderdaten (z. B. 30.02.) erscheinen als „–“** statt als verschobenes Datum; eine Formatierungsroutine statt zwei.
- **Abmelden: die nächste Person landet nicht auf der Seite der vorherigen.** Nach ausdrücklichem „Abmelden“ wird kein Rücksprungziel gemerkt; bei abgelaufener Sitzung bleibt es erhalten.
- **Monatsjournal: Löschen einer Abwesenheit in einem abgeschlossenen Jahr zeigt die Warnung des Servers** (Urlaubsübertrag des Folgejahres bleibt unverändert) auch beim Ersetzen und bei Wechsel zu Arbeit.
- **Urlaubsantrag über ein Wochenende mit alter Abwesenheit wird nicht mehr abgelehnt.** Die Vorabprüfung beim Beantragen prüft nur die Tage, die die Genehmigung auch bucht (Mo–Fr ohne Feiertage/freie Sondertage).
- **Browser-Zugriff: Header `X-Hidden-With-Data-Count` ist für Cross-Origin-Aufrufe lesbar** (Berichte, Hinweis auf ausgeblendete Personen mit Daten).
- **Datensicherung räumt bei Startfehlern auf.** Scheitert die Signatur oder der Start von pg_dump, bleibt keine 0-Byte-Sicherung und kein offener Dateideskriptor zurück.

## [1.23.0] - 2026-11-07

### ✨ Neu

- **Datenbank-Port unter Windows einstellbar.** Läuft auf dem Rechner schon ein anderer PostgreSQL auf Port 5432, kann PraxisZeit mit einem eigenen Port arbeiten: in `config\praxiszeit.conf` unter `[database]` die Zeile `port = 5433` (erlaubt 1024–65535, ohne Eintrag 5432) und den Dienst neu starten. Der GUI-Installer hat dafür auf der Seite „Ports“ das Feld „Datenbank-Port (nur Windows)“ samt Warnung bei belegtem Port. Auf Linux und macOS gibt es weiterhin nur den Socket; ein Eintrag wird dort mit einer Warnung ignoriert.
- **Fremder PostgreSQL wird erkannt.** Belegt ein anderer Server den Port, beendet sich PraxisZeit mit der Meldung „Port … ist von einem anderen PostgreSQL belegt. In config\praxiszeit.conf unter [database] einen freien Port eintragen …“, bevor etwas angelegt wird. Der Windows-Dienst startet dann nicht endlos neu (`AppExit 78 Exit`; der Update-Wizard setzt es auch für bestehende Installationen).
- `restore-backup.bat`, die Sicherung in `uninstall.bat` und `setup.bat` verwenden den konfigurierten Port; neue Befehle `praxiszeit-server.py print-db-port` und `sync-db-port`.
- **Spenden-Link:** Der Link „Unterstützen Sie die Entwicklung mit einer Spende“ unter der Versionsangabe in der Seitenleiste führt jetzt zu PayPal statt zu „Buy me a Coffee“ (#532).

### 🔒 Prüfung 2026-11-07: Arbeitszeitgesetz, Nachweise, Sicherheit

Eine kritische Prüfung von PraxisZeit (Arbeitszeitgesetz-Regeln, §-16-Nachweise, Anmeldung und Rechte, Eingaben und Datenschutz, native Installation) hat Fehler und Lücken gefunden. Alle Funde sind behoben oder unten ausdrücklich als Grenze genannt.

**Enthält die Datenbank-Migration `076_audit_chain`.** Vor dem Update wie immer eine Sicherung anlegen.

#### Änderungsprotokoll als Beweismittel (#537)

- **Tatsächliche Stempel im Protokoll.** Jede Zeile zu einem Zeiteintrag nennt neben der angerechneten Zeit auch den Rohbeginn, das Rohende, das Ende der Anwesenheit und die nicht angerechneten Minuten – auch beim Löschen („gestempelt 06:00 – 18:00“). Bisher war die tatsächliche Arbeitszeit nach dem Löschen eines gekappten Eintrags nirgends mehr belegt.
- **Löschen eines Eintrags meldet keine Manipulation mehr.** Die Prüfsumme lief über den Verweis auf den Eintrag, den die Datenbank beim Löschen leert – jede Löschung ergab dauerhaft „manipuliert“. Neue Prüfsumme (Version 3) über feste Verweise, Zeitpunkt und Stempel; Altbestand bleibt prüfbar (Zeilen zu Einträgen, die schon vor dem Update gelöscht wurden, werden getrennt als „Altbestand“ gezählt).
- **Protokoll nur anfügbar, Löschungen erkennbar.** Das Datenbankkonto der Anwendung darf Protokollzeilen weder ändern noch löschen; die Zeilen werden jede Nacht (03:15 Uhr) zu einer Kette versiegelt. Fehlende oder veränderte Glieder und ein abgeschnittenes Ende fallen bei der Prüfung auf.
- **Prüfung jede Nacht und auf Knopfdruck:** Karte „Prüfung des Änderungsprotokolls“ im Änderungsprotokoll; eine Abweichung erscheint unter „Konto-Vorgänge“ und im Fehler-Monitoring.
- **Kettenende fehlt → gesperrt mit Hinweis.** PraxisZeit legt ein fehlendes oder ungültiges Kettenende nicht still neu an. Bis es nach Klärung über „Kettenende neu setzen…“ mit Begründung neu gesetzt ist (die Begründung steht danach dauerhaft im Protokoll), sind endgültiges Löschen von Personen und das automatische Entfernen alter Zeilen gesperrt.
- **Kettenende und Altbestand fest.** Das Datenbankkonto der Anwendung kann das Kettenende nicht mehr direkt schreiben – es rückt nur beim Versiegeln auf das letzte Glied vor und nie zurück (Ausnahme: „Kettenende neu setzen…“ mit dauerhaftem Vermerk). Eine gelöschte Protokollzeile lässt sich nicht wieder einfügen – auch nicht ein alter Vermerk „Kettenende neu gesetzt“, mit dem sich sonst das Kettenende erneut zurücksetzen und das Entfernen neuerer Zeilen verdecken ließ; das gilt auch, wenn das Wiedereinfügen genau während der Löschung läuft (jede je vergebene Zeilen-id steht dauerhaft in einer eigenen Tabelle mit Primärschlüssel). Notizen im Protokoll lassen sich nur noch leeren oder anonymisieren, nicht umschreiben, und eine Zeile verliert dabei nie ihre Prüfsumme. Welche Zeilen ohne Prüfsumme als Altbestand gelten, hält das Update je Praxis fest, statt es bei jeder Prüfung neu zu bestimmen. Die Vergabe der Zeilen-ids läuft allein im Datenbank-Trigger; das Konto der Anwendung kann keine ids (auch fremder Mandanten) vorab belegen oder abfragen.
- **Neu im Protokoll:** manuelle Überträge, Jahresabschluss anlegen/löschen (je Person), geänderte Einstellungen (z. B. der Puffer), eigene Feiertage, verkürzte Tage sowie Änderungen an § 18 ArbZG, Nachtarbeit und Beschäftigungszeitraum einer Person (A1-17) – jeweils mit altem und neuem Wert.
- **Endgültige Löschung (Art. 17) schreibt keine Urheberschaft mehr um:** Zeilen, die die gelöschte Person an fremden Einträgen geändert hat, zeigen „Gelöschte Person“ statt der löschenden Verwaltung.
- **Grenze:** Ein Datenbank-Superuser kann noch nicht versiegelte Zeilen des laufenden Tages entfernen; versiegelte Zeilen nicht unbemerkt.

#### Überschneidende Zeiteinträge werden abgelehnt (#538)

- Zwei Einträge derselben Person, die sich am selben Tag überschneiden, wurden bisher angenommen und doppelt angerechnet. Jetzt lehnen Einstempeln, Erfassen und Bearbeiten (Mitarbeitende und Verwaltung), Änderungsanträge samt Genehmigung und der XLS-Import (Zeile wird übersprungen) das mit einem Hinweis ab, der den kollidierenden Eintrag nennt. Direkt aneinander anschließende Einträge bleiben erlaubt.
- Bestehende Überschneidungen bleiben bearbeitbar, solange die Zeiten gleich bleiben. Das Ausstempeln sperrt nie (sonst bliebe man eingestempelt), es meldet die Überschneidung nur.

#### ArbZG-Berichte (#539)

- **§ 11 Ersatzruhetag:** Als Ersatzruhetag zählt nur noch ein vergangener freier Tag Mo–Sa, an dem die Person sonst gearbeitet hätte – nicht ein ohnehin freier Samstag, kein Feiertag, kein Urlaub und keine Krankheit. Jeder Ruhetag gleicht genau einen Sonn- oder Feiertagseinsatz aus. Einsätze mit noch laufender Frist stehen unter „Frist läuft“ statt unter den Verstößen. Bisher wurden echte Verstöße als eingehalten gemeldet.
- **Neu: „Höchstarbeitszeit und Pausenausnahmen §3/§4 ArbZG“** – Tage über 10 h und Wochen über 48 h laut Stempel sowie alle Pflicht-Pause-Ausnahmen mit Begründung und Tage mit zu kurzer Pause ohne anerkannte Ausnahme (z. B. Ausnahme beim Ausstempeln beantragt, aber offen oder abgelehnt), rückblickend für einen Monat.
- **24-Wochen-Durchschnitt (§ 3):** geteilt wird durch Werktage Mo–Sa (ohne Feiertage und ohne Tage mit Urlaub, Krankheit, Fortbildung oder Freistellung), nicht mehr durch die Soll-Arbeitstage. Teilzeitkräfte mit wenigen langen Tagen wurden bisher zu streng bewertet.
- **§ 6 Nachtarbeit:** für Nachtarbeitnehmer zusätzlich der Monatsdurchschnitt je Werktag; Hinweis, wenn jemand nach den Zahlen als Nachtarbeitnehmer gilt, das Kennzeichen aber fehlt.
- **Ausgeschiedene und ausgeblendete Mitarbeitende:** Ausgeschiedene mit Einträgen im Zeitraum erscheinen in allen ArbZG-Berichten, ausgeblendete nur mit dem neuen Schalter „Ausgeblendete Mitarbeitende einbeziehen“ (sonst ein Hinweis mit ihrer Anzahl). Der §-5-Bericht zeigte bisher Ausgeblendete immer und Ausgeschiedene nie.

#### ArbZG-Prüfungen an allen Erfassungswegen (#540)

- **Automatisch geschlossene Einträge** (Ausstempeln vergessen) werden nach §§ 3 und 4 geprüft und tragen einen Vermerk in der Notiz. Mitarbeitende sehen an der Stempeluhr einen Hinweis mit der Schaltfläche „Arbeitsende per Antrag nachtragen“ (vorbelegter Änderungsantrag), die Verwaltung eine Dashboard-Karte „Automatisch geschlossene Einträge – Ende fehlt“, bis das tatsächliche Ende eingetragen ist. Ein Ausstempeln am nächsten Morgen schließt den Eintrag und hält den Ausstempelversuch fest, statt mit einem Fehler abzubrechen.
- **Pausenausnahme:** die Begründung braucht mindestens 10 Zeichen (bisher genügte ein Zeichen). Ist „Pausenausnahme muss genehmigt werden“ eingeschaltet, gilt das jetzt auch beim Ausstempeln: der Eintrag wird mit dem echten Ende geschlossen, die Ausnahme als Antrag gestellt. Eine eigene Ausnahme darf ein Admin nie selbst genehmigen; in einer Praxis mit nur einem Admin lässt sich ein solcher Antrag deshalb nur ablehnen (die Meldung sagt das), der Tag steht dann in der Auswertung unter „Pause zu kurz“.
- **XLS-Import:** Tage mit mehr als 10 h angerechneter Zeit werden nicht übernommen; der Server prüft selbst und übernimmt keine Warnungen mehr vom Browser.
- **Ende in der Zukunft** (heute, später als jetzt) und eine Pause, die so lang ist wie der ganze Eintrag, werden abgelehnt.
- **Sommerzeit:** Ruhezeiten (§ 5) über die Zeitumstellung werden in echten Stunden gerechnet (bisher ±1 h falsch).
- **§-10-Grund** kann beim Ausstempeln an Sonn- und Feiertagen angegeben werden; Verwaltungseinträge an diesen Tagen erhalten einen Hinweis.
- **Keine stille Pause mehr:** die Zeiterfassung trägt die fehlende Pause nicht mehr selbst ein, sondern schlägt sie sichtbar vor („30 Min. Pause eintragen“ / „Keine Pause gemacht – ohne Pause speichern“).
- **Grenze: keine Dienste über Mitternacht.** Erfassung und Prüfung nach §§ 3–6 laufen je Kalendertag; ein Eintrag endet spätestens um 23:59. Nachtdienste über Mitternacht werden nicht unterstützt – das steht jetzt ausdrücklich in den Handbüchern.

#### §-16-Exporte mit tatsächlichen Stempelzeiten (#541)

- XLSX und ODS (Monat und Jahres-Mitarbeiterblatt) haben drei neue Spalten am Ende: „Gestempelt (Von–Bis)“, „Anwesenheit laut Stempel (Std)“ (über 10 h hervorgehoben) und „Pausenausnahme (§4 ArbZG)“. Das PDF hat die Spalte „Gestempelt (Anwesenheit)“ und nennt die Pausenausnahme in der Bemerkung. Die Spalten 1–13 bleiben unverändert – eigene Auswertungen laufen weiter.
- Alle Exporte haben den Schalter „Ausgeblendete Mitarbeitende einbeziehen“; Ausgeschiedene mit Daten im Zeitraum sind immer dabei.
- **Kennzeichen „Nachtarbeitnehmer“** erscheint in allen Exporten einheitlich nur mit „Krankheitsdaten einschließen“ (bisher je nach Export unterschiedlich).
- Texte, die mit `=`, `+`, `-` oder `@` beginnen, erscheinen wieder wörtlich (ohne vorangestelltes Apostroph); den Schutz vor Formeln übernimmt jetzt der Zelltyp.

#### Abwesenheiten vergangener Tage nur per Änderungsantrag (#542)

- Mitarbeitende können Abwesenheiten für vergangene Tage nicht mehr selbst eintragen oder löschen, sondern stellen einen Änderungsantrag im Journal. Löschen geht nur ab heute und nur für selbst eingetragene Abwesenheiten; Tage in abgeschlossenen Jahren sind gesperrt. Die Verwaltung ist nicht betroffen.
- **Grenze:** Ob eine Abwesenheit von jemand anderem eingetragen wurde, erkennt PraxisZeit erst für Buchungen ab diesem Update. Ältere Abwesenheiten gelten als selbst eingetragen.

#### Konten, Zwei-Faktor und Sicherungen (#543)

- **Sicherungen herunterladen** nur nach Bestätigung mit dem eigenen Passwort. Erstellen, Herunterladen, Löschen und geänderte Sicherungs-Einstellungen stehen unter „Konto-Vorgänge“, ebenso angelegte und umbenannte Konten.
- **Zwei-Faktor:** nach 10 falschen Codes in einer Stunde ist die Anmeldung für das Konto gesperrt (übersteht einen Neustart); ein Code gilt nur einmal, auch bei zwei gleichzeitigen Anmeldungen. Die Verwaltung kann die Zwei-Faktor-Anmeldung einer Person zurücksetzen (Schild-Symbol in der Benutzerliste, mit Passwort-Bestätigung).
- **Passwort-Rückfragen** (Passwort ändern, 2FA einrichten/abschalten, Sicherung herunterladen) zählen als Fehlversuche; nach dem fünften werden alle Sitzungen beendet.
- **Anmeldesperre:** ein Browser, mit dem man sich schon einmal erfolgreich angemeldet hat, kann sich auch während einer Sperre durch fremde Fehlversuche weiter anmelden. Nach einem Passwortwechsel, einem von der Verwaltung gesetzten Passwort, einer zurückgesetzten Zwei-Faktor-Anmeldung oder „Sitzungen beenden" gilt das nicht mehr, bis man sich erneut erfolgreich angemeldet hat.
- **Impersonation:** abgelaufene Sitzungen erscheinen als beendet.

#### Datenschutz und Eingaben (#544)

- **Keine Werte mehr in Fehlerprotokollen:** Fehlermeldungen der Datenbank landen ohne die eingegebenen Werte im Fehler-Monitoring, im Dienstprotokoll und im PostgreSQL-Protokoll (gilt nach dem Update auch für bestehende Installationen).
- **Obergrenzen** für Pausen, Stunden, Freitexte und Seitenzahlen: zu große Werte ergeben eine verständliche Ablehnung statt eines Serverfehlers.
- **Eigener Datenexport (Art. 15) der Verwaltung** enthält keine Inhalte zu Kolleginnen und Kollegen mehr.
- **Sicherung** hängt nicht mehr, wenn `pg_dump` viele Warnungen schreibt; E-Mail-Versand prüft das Zertifikat des Mailservers; die Sperre für `/api/metrics` in nginx greift jetzt.
- **Akzeptiert:** `/api/system/info` zeigt die Version weiter ohne Anmeldung (dokumentierter Smoke-Test). Sicherungen sind nicht verschlüsselt – `BACKUP.md` und das Handbuch beschreiben, wie man sie verschlüsselt außer Haus lagert.

#### Native Installation und Betrieb (#545)

- **Windows-Installationsordner:** eine Neuinstallation ist nur noch in einen neuen oder leeren Ordner möglich (gesperrt mit Hinweis). Vor dem ersten Start von `python.exe` werden Eigentümer und Rechte des Ordners exakt gesetzt und `bin\` und `app\` mit dem Paketinhalt abgeglichen – fremde Dateien sperren Setup und Update. Die Inhalte von `data`, `logs` und `config` gehen dabei auf die geerbten Rechte zurück (`data\db` bleibt nur unverändert, wenn es samt Inhalt ausschließlich SYSTEM, Administratoren und dem Datenbankdienst gehört und nur ihnen Zugriff gibt – sonst wird es zurückgesetzt und bekommt den Zugriff des Datenbankdienstes neu; eine dort abgelegte `PG_VERSION` erschleicht keine Ausnahme mehr) – ein vorab angelegtes `data\backups` mit eigenem Zugriffseintrag behält so keinen Lesezugriff auf die Sicherungen. Liegt in einem dieser Teilbäume (oder unter `bin\`/`app\`) eine Verknüpfung (Junction, symbolischer Link), eine Datei mit mehreren harten Links oder ein Eintrag, dessen Name mit Leerzeichen oder Punkt endet, sperrt das Setup mit Hinweis, statt beim Zurücksetzen der Rechte Rechte außerhalb des Installationsordners zu ändern. Jeder Teilbaum wird dafür zuerst Ordner für Ordner gesperrt und erst dann geprüft und rekursiv zurückgesetzt – ein Konto mit eigenem Zugriff auf einen Unterordner kann zwischen Prüfung und Zurücksetzen keine Verknüpfung mehr anlegen. Liegen in `data\db` oder `config` schon Dateien, die weder einem Administrator, SYSTEM noch dem Datenbankdienst gehören, und ist für den Ordner kein PraxisZeit-Dienst eingerichtet, sperrt das Setup ebenfalls (eine vorab angelegte Datenbank oder Konfiguration würde sonst übernommen); geprüft wird das, bevor sich ein Eigentümer ändert. Der Sicherungsordner bekommt zudem Administratoren als Eigentümer und eine exakt gesetzte, nachgeprüfte Rechteliste.
- **Sicherungen sind signiert.** Jede Sicherung trägt eine Signatur, die aus dem `SECRET_KEY` der Installation abgeleitet ist. `restore`, `restore-backup.bat` und `restore.sh` spielen nur passend signierte Sicherungen ein; eine Sicherung einer älteren Version oder von einem anderen Rechner nur mit `--force-unverified`. Zusätzlich lehnen `restore` und `restore-backup.bat` – auch mit `--force-unverified` – psql-Befehle und Anweisungen ab, die `pg_dump` nie schreibt (Rollen, Daten-Anweisungen außerhalb von `COPY`, Zugriffe auf Systemkataloge wie `pg_authid`), und psql läuft im eingeschränkten Modus. `restore.sh` (Docker) sperrt nur die psql-Befehle und prüft die Anweisungen nicht; mit `--force-unverified` nennt es das ausdrücklich.
- **Unverifizierte Sicherungen werden ohne Superuser-Rechte geladen (Linux, macOS, Windows).** Mit `--force-unverified` meldet sich psql als kurzlebige Rolle `praxiszeit_restore_load` an (kein Superuser, kein `CREATEROLE`/`CREATEDB`/`BYPASSRLS`, keine Mitgliedschaft); Systemkataloge schreiben, `COPY … PROGRAM`, Server-Dateien und C-Funktionen scheitern damit am Server, nicht erst an der Prüfliste. Danach gehen alle Objekte an den Datenbank-Superuser, die Rolle wird entfernt; das Ergebnis gleicht einem Laden als Superuser (gegen einen echten Dump nachgeprüft). `restore-backup.bat` (Windows) lädt seit Runde 4 genauso (über `praxiszeit-server.py load-restore-db`). Die Zwischendatenbank gehört dabei immer dem Superuser (aus `template0`), die Ladrolle darf nur Objekte im Schema `public` anlegen – keine Erweiterung. Vor der Übergabe an den Superuser müssen Funktionen und Trigger genau denen der Migrationen bis zum Datenbankstand der Sicherung entsprechen (Trigger samt Zeitpunkt, Ereignissen, Spalten, `WHEN` und `FOR EACH ROW`; keine Sichten, Regeln, Ereignis-Trigger; als Erweiterung nur `plpgsql` mit seinen Standard-Bestandteilen), und jede Tabelle mit Zeilenschutz muss ihn mit `FORCE` und genau den Policies der Migrationen haben – sonst liefe eine übersehene Funktion danach mit Superuser-Rechten oder die Mandantentrennung wäre still geschwächt; bei einer Abweichung bricht der Vorgang ab, die bisherige Datenbank bleibt. Die Prüfliste selbst ist strenger: `U&"…"`, `CREATE RULE`, `pg_*`-Namen außerhalb der eigenen Protokollfunktionen, Funktionen ohne `LANGUAGE sql|plpgsql`, `BEGIN ATOMIC`, verschachtelter Code und E-Zeichenketten mit Backslash im Funktionsrumpf sowie Wörter, die erst ein Kommentar oder eine Zeichenkette trennte (`ALTER/**/ROLE`), werden abgelehnt; ebenso `ALTER EXTENSION` und in einer unverifizierten Sicherung jede Erweiterung außer dem No-op `CREATE EXTENSION IF NOT EXISTS plpgsql`. Seit Runde 7 darf eine unverifizierte Sicherung außerdem nur die Tabellen der Migrationen enthalten – keine Vererbung (`INHERITS`), keine Partition, keine Fremdtabelle; eine Kindtabelle hätte weder Trigger noch Zeilenschutz gehabt. Und alle Rechte, die sie an Tabellen, Spalten, Sequenzen oder Funktionen vergibt (etwa `TRUNCATE` auf das Änderungsprotokoll für `PUBLIC`), fallen vor der Übergabe weg; die Rechte der Anwendung setzt `init-db-user.sql` danach neu.
- **Deinstallation (Windows):** gelöscht wird erst nach einer geprüften Sicherung; die automatischen Sicherungen wandern auf den Desktop.
- **Speicherort der Sicherungen:** Netzwerkpfade, Netzlaufwerke, öffentliche Ordner, Systemordner und Laufwerkswurzeln werden abgelehnt. Unter Windows bekommt ein neu angelegter Ordner die Rechte „nur SYSTEM und Administratoren“; ein bestehender Ordner, der für andere Konten zugänglich ist, wird abgelehnt (Hinweis – bitte einen neuen Ordnernamen eintragen).
- **Sicherung aus der Weboberfläche** läuft mit einer nur lesenden Datenbankrolle statt mit dem Superuser (nativ und Docker).
- **Datenbank unter Windows** nur noch mit SCRAM-Anmeldung; ein hängendes `pg_ctl status` beendet den Dienst nicht mehr endgültig.
- **Docker:** Sicherungsskripte schreiben `0600`; Ports nur auf IPv4 veröffentlicht. **macOS:** eigene Dienstgruppe `_praxiszeit`. **Linux-Update** (PG-Major): Passwort nicht mehr in der Prozessliste.
- **`SECRET_KEY` getrennt sichern** – `BACKUP.md` beschreibt, wo er liegt und warum er nicht in die Sicherung gehört.

#### Lieferkette (#546)

- Alle Downloads des Release-Builds (Python, PostgreSQL, VC-Redist, NSSM) sind per SHA256 gepinnt; die Python-Abhängigkeiten kommen aus einer Sperrdatei mit Prüfsummen (`requirements.lock`, `--require-hashes`). `setup.bat` und der Update-Assistent laden beim Kunden nichts mehr aus dem Internet.
- Das signierte Update-Manifest kann ein Ablaufdatum tragen; abgelaufene Manifeste werden abgelehnt.
- **Offen:** ein eigener Signaturschlüssel für Update-Pakete braucht einen neuen Offline-Schlüssel und Änderungen am Update-Server – folgt separat.
- Das Backend-Basis-Image ist per Digest gepinnt; Debian-Sicherheitsupdates kommen damit nur noch mit einem bewussten Digest-Wechsel.

### 🐛 Fehlerbehebungen (Oberfläche, #536)

- Die Schaltfläche „Antrag“ in der Zeiterfassung war weiße Schrift auf Grau und kaum lesbar; sie ist jetzt bernsteinfarben (#533).
- Admin-Seitenleiste: der Zähler klebt nicht mehr am Menüpunkt „Änderungsanträge“ (#534).
- Das Admin-Handbuch nennt den Schalter so wie die App: „Abwesenheitsanträge genehmigungspflichtig“ (#535).

### 🔧 Release-Prüfung 1.23.0

- **Windows: vorab angelegtes `bin\postgresql` sperrt die Erstinstallation.** setup.bat legt diesen Ordner erst nach der Ordnerprüfung an. Lag er schon da (Ordner oder Verknüpfung) und ist noch kein PraxisZeit-Dienst für den Ordner eingerichtet, hätte setup.bat die PostgreSQL-Installation übersprungen und fremde Programmdateien als Datenbankdienst gestartet. Jetzt bricht `secure-install.ps1` mit Exit 2 ab; Updates bestehender Installationen sind nicht betroffen.
- **Windows-Erstinstallation prüft den Ordner zuerst nur lesend** auf Verknüpfungen, harte Links und Namen mit Leerzeichen oder Punkt am Ende. Im Emulator-Test wurde ein harter Link zwar gefunden (Exit 2), die Rechte der verlinkten Datei außerhalb des Ordners hatten sich durch das Sperren der Wurzel aber schon geändert.
- `setup.bat` wertet den Exit-Code der Ordnerprüfung genau aus: jeder Wert außer 0 bricht ab, auch ein negativer.
- `uninstall.bat`: fehlte `config\.db-credentials`, brach die Deinstallation immer ab, auch wenn die Frage „Trotzdem OHNE Backup deinstallieren?“ mit „j“ beantwortet wurde.
- Die Antwort von „Einstempeln“ kennzeichnet Sonn- und Feiertage jetzt wie „Ausstempeln“ und der Stempelstatus (`is_sunday_or_holiday`); vorher stand dort immer „nein“.

### ⚠️ Hinweis

- **Sicherungen von vor 1.23.0 sind unsigniert** – auch die, die Sie direkt vor dem Update ziehen, solange noch die alte Version läuft. `praxiszeit-server.py restore`, `restore-backup.bat` und das Docker-`restore.sh` spielen sie nur mit dem Zusatz `--force-unverified` ein (unter Docker dann ungeprüft als Datenbank-Superuser) – nur mit Dateien der eigenen Installation. Hintergrund: [BACKUP.md → Signatur](docs/BACKUP.md#signatur-der-sicherungen).
- **SMTP prüft das Zertifikat jetzt immer.** Bei `MAIL_STARTTLS=true` (Standard) prüft der Mailversand Zertifikat und Hostnamen des Mailservers gegen die Zertifizierungsstellen des Systems; eine Option zum Abschalten gibt es nicht. Ein Mailserver mit selbst signiertem Zertifikat oder einem Zertifikat nur für eine IP-Adresse nimmt keine Mails mehr an (Fehler im Log `mail_service: failed to send …`). `MAIL_HOST` auf den Namen setzen, auf den das Zertifikat ausgestellt ist, oder ein gültiges Zertifikat einspielen. Betroffen sind die Mails über `MAIL_HOST` (Registrierung/Bestätigung).
- **Docker veröffentlicht die Ports nur noch über IPv4** (`"0.0.0.0:80:80"`, mit SSL `"0.0.0.0:443:443"`). Zugriff über IPv6 braucht einen vorgeschalteten Reverse-Proxy. Wer eigene Ports aus der alten `docker-compose.yml` oder einer `docker-compose.override.yml` übernimmt, behält das Präfix bei (z. B. `"0.0.0.0:8095:80"`).
- **Windows-Setup und -Update brechen bei fremden Inhalten ab** (Ordnerprüfung mit Exit 2, Meldung „Setup gesperrt …“ bzw. im Update-Protokoll): bei Dateien unter `bin\` oder `app\`, die nicht zum Paket gehören, bei Verknüpfungen (Junction, symbolischer Link), Dateien mit mehreren harten Links, Namen mit Leerzeichen oder Punkt am Ende sowie bei Dateien in `data\db` oder `config`, die weder einem Administrator, SYSTEM noch dem Datenbankdienst gehören. Die aufgelisteten Einträge entfernen und erneut ausführen – oder in einen neuen, leeren Ordner installieren.
- Ein **Reparieren** über den GUI-Installer schreibt `praxiszeit.conf` neu und setzt den Datenbank-Port damit auf den Wert des Feldes zurück — den Port dort erneut eintragen.
- Beim ersten Start nach einem Port-Wechsel wird die `port =`-Zeile in `data\db\postgresql.conf` angepasst; läuft der PostgreSQL-Dienst, wird er dafür kurz gestoppt.

## [1.22.0] - 2026-11-04

Minor-Release mit zwei großen Neuerungen: **verkürzte Tage** (z. B. Heiligabend
und Silvester nur bis 12 Uhr) und ein **Vertragsverlauf** für Urlaubsanspruch,
Stundenzählung und Minijob-Einstellungen. Update aus 1.21.x ohne
Zwischenschritte. **Enthält zwei Datenbank-Migrationen** (`074_reduced_days`,
`075_contract_history`). Sie legen eine neue Tabelle an und übernehmen die
heutigen Werte jeder Person in ihren Arbeitszeit-Verlauf — Salden,
Urlaubskonten und Exporte aller bestehenden Daten bleiben unverändert (geprüft
gegen eine echte Praxis-Datenbank). **Vor dem Update ein Backup ziehen**
(`UPDATE.md`).

### ✨ Verkürzte Tage

Für einzelne Tage lässt sich das Soll auf eine Höchststundenzahl begrenzen —
„wer an dem Tag Dienst hat, arbeitet höchstens X Stunden“.

- **Heiligabend und Silvester:** Unter *Einstellungen → „Sondertage (24./31.12.)“*
  gibt es neben „normaler Arbeitstag“, „halber Feiertag“ und „frei“ die neue
  Einstellung **„Verkürzt auf X Stunden“** (Feld „Höchstens (Stunden)“,
  0,25–12 Stunden in Viertelstunden, Vorgabe 4).
- **Eigene Tage:** Die neue Karte **„Verkürzte Tage“** auf derselben Seite nimmt
  beliebige weitere Tage auf, z. B. Rosenmontag (Datum, Bezeichnung,
  Höchststunden).
- **So wird gerechnet:** Das Tagessoll ist die kleinere Zahl aus dem normalen
  Tagessoll und X. Wer an dem Tag ohnehin weniger Soll hat, behält es; wer an
  dem Tag nicht arbeitet, hat weiter kein Soll. Ein Feiertag geht vor, am
  Wochenende hat der Tag keine Wirkung. Gestempelte Zeit wird voll angerechnet
  — wer länger bleibt, baut Überstunden auf.
- **Urlaub** an einem verkürzten Tag kostet einen halben Tag, **Krankheit und
  Fortbildung** werden mit dem verkürzten Soll gutgeschrieben, **Betriebsferien**
  buchen das verkürzte Soll. Das feste Monats-Soll für Minijobs bleibt
  unverändert.
- **Anzeige:** Kalender und Stempelkarte zeigen „verkürzter Tag (max. 4 h)“.
- **Betriebsferien werden automatisch neu gebucht**, sobald Sie einen
  verkürzten Tag oder die 24./31.12.-Einstellung ändern (siehe „Geändertes
  Verhalten“).

### ✨ Vertragsverlauf: Urlaubsanspruch, Stundenzählung und Minijob ab Datum

Urlaubsanspruch, „Stundenzählung aktiv“, MiLoG-Arbeitszeitkonto, vereinbarte
Monatszeit und festes Monats-Soll gelten jetzt — wie die Wochenstunden — **ab
einem Datum**. Frühere Monate rechnen weiter mit dem alten Stand.

- **Ein Ort zum Ändern:** Der Dialog **„Arbeitszeit anpassen…“** hat den neuen
  Abschnitt **„Urlaub und Abrechnung“** mit „Urlaubsanspruch pro Jahr ab
  diesem Datum“, der Stundenzählung und den Minijob-Einstellungen. Im Formular
  „Benutzer bearbeiten“ werden die Werte nur noch angezeigt (beim Anlegen
  bleiben sie dort eingebbar).
- **Vorschlag für den Urlaubsanspruch:** Ändern sich die Arbeitstage, schlägt
  der Dialog den passenden Anspruch vor (alter Anspruch × neue Arbeitstage ÷
  alte Arbeitstage, z. B. 24 Tage bei 4 Tagen → 30 bei 5 Tagen). Der Wert ist
  überschreibbar; „Vorschlag übernehmen (30)“ holt ihn zurück.
- **Anteilig im Wechseljahr:** Wechselt der Anspruch während des Jahres, zählt
  jeder Abschnitt nach Monaten. Beispiel: 24 Tage bis Oktober, 30 ab November
  → 2026 = 24 × 10/12 + 30 × 2/12 = **25 Tage**, ab 2027 **30 Tage**.
- **Vorschau:** Die Auswirkungen zeigen jetzt „Urlaubsanspruch {Jahr}“ vorher →
  nachher für das betroffene und das folgende Jahr (die bisherige Zeile heißt
  „Urlaub verbraucht {Jahr}“).
- **Stundenzählung ab Datum:** Wird die Stundenzählung ab einem Datum an- oder
  ausgeschaltet, gilt das genau ab diesem Tag; rückwirkend rechnet PraxisZeit
  die betroffenen Tage neu (Zeiteinträge und Abwesenheiten — mit Vorschau,
  Begründung und Protokoll wie jede rückwirkende Änderung).
- **Minijob-Einstellungen ab Monatsanfang:** MiLoG-Konto, vereinbarte
  Monatszeit und festes Monats-Soll wirken je Monat.
- **Korrektur der ersten Zeile:** Eine Änderung genau zum Datum der frühesten
  Verlaufszeile korrigiert diese Zeile, statt mit „Datum schon belegt“
  abzulehnen.

### ⚠️ Geändertes Verhalten

- **Urlaubsanspruch, Stundenzählung und Minijob-Einstellungen ändern Sie nur
  noch über „Arbeitszeit anpassen…“.** Die Schnittstelle
  `PUT /api/admin/users/{id}` lehnt diese fünf Felder mit 400 ab.
- **Minijob-Einstellungen gelten immer ab dem Monatsersten.** Ein anderes Datum
  wird abgelehnt: „Änderungen an Minijob-Einstellungen gelten immer ab dem
  Monatsersten.“ Das gilt auch, wenn eine spätere Verlaufszeile dadurch mitten
  im Monat andere Minijob-Werte erben würde.
- **Rückwirkend sinkender Urlaubsanspruch braucht eine Begründung** — wie jede
  rückwirkende Verkürzung (Grund, Begründung, Bestätigung). Das gilt auch, wenn
  Sie eine frühere Erhöhung des Anspruchs löschen oder zurücksetzen.
- **Betriebsferien werden automatisch neu gebucht**, wenn Sie die
  24./31.12.-Einstellung oder einen verkürzten Tag ändern (bisher: von Hand
  erneut speichern). Neu gebucht werden nur aktive Teilnehmende an Tagen ohne
  Zeiteintrag; in abgeschlossenen Jahren wird nichts geändert, dort erscheint
  nur der Hinweis auf den veralteten Übertrag.
- **Personen, deren Stundenzählung wechselt:** Monatsbericht, Exporte und
  Journal zählen an Tagen ohne Stundenzählung kein Ist mehr; die Tagesspalte
  „Differenz“ ist dort 0, Netto und Stempel bleiben sichtbar. Wer nie
  Stundenzählung hatte, sieht keine Änderung.
- **MiLoG-Prüfungen** (50-%-Grenze, Monatsgrenze, 12-Monats-Frist) richten sich
  nach dem Monat des Eintrags und gelten nur für Monate mit MiLoG-Konto und
  Stundenzählung.
- **Wochenübersicht** meldet fehlende Buchungen nur an Tagen mit
  Stundenzählung.
- **Rundung:** Urlaubsanspruch und vereinbarte Monatszeit werden auf eine
  Nachkommastelle gerundet.

### 🐛 Fehlerbehebungen

- **Betriebsferien am halben Feiertag (24./31.12.) behalten ihre Stunden.** Eine
  spätere Arbeitszeit-Änderung zog den gebuchten Betriebsferien-Tag auf das
  volle Tagessoll hoch (z. B. 4 → 8 Stunden; seit 1.18.1). Urlaubstage und
  Saldo waren richtig, die Stundenangabe in Exporten („Urlaub (8.0h)“) und im
  klassischen Jahresbericht aber falsch. **Bestehende Zeilen korrigiert ein
  erneutes Speichern der betroffenen Betriebsferien.**
- **Stundenvorschlag im Abwesenheitsformular** berücksichtigt jetzt halben
  Feiertag, freien Sondertag und verkürzten Tag.
- **Benutzerliste und Dashboard** zeigen Stundenzählung und Minijob-Status nach
  dem heute gültigen Vertragsstand.
- **DSGVO-Auskunft und §16-Notfallexport** enthalten die fünf neuen
  Vertragsfelder.
- **Benutzerübersicht** lädt für Minijob-Mitarbeitende deutlich schneller (eine
  statt bis zu 82 Abfragen der Vertragshistorie je Aufruf).

### 🔧 Update-Hinweise und Technik

- **Nach dem Update** einmal die Betriebsferien speichern, die über den
  24./31.12. gehen, falls die Sondertage auf „halber Feiertag“ stehen (siehe
  Fehlerbehebung oben).
- **Urlaubsanspruch nachträglich korrigieren:** Wurde ein Wechsel der
  Arbeitstage bisher per Hand im Übertrag ausgeglichen, tragen Sie die
  Änderung jetzt im Dialog „Arbeitszeit anpassen…“ mit dem richtigen
  Gültig-ab-Datum ein und nehmen den Handausgleich zurück.
- **Nach dem Update Seite neu laden:** Ein vor dem Update im Browser geöffneter
  Arbeitszeit-Dialog kann beim Zurücksetzen mit „Der vorherige Stand hat sich
  inzwischen geändert“ (409) abbrechen.
- **Neue Schnittstellen:** `/api/admin/reduced-days` (Verwaltung) und
  `GET /api/reduced-days?year=` (angemeldet). Verkürzte Tage stehen bewusst
  **nicht** im öffentlichen `/api/settings`. `/time-entries/clock-status`
  liefert zusätzlich `today_special_day_label`.
- **Migrationen:** `074_reduced_days` (Tabelle `reduced_days` mit
  Mandanten-Schutz), `075_contract_history` (fünf Spalten in
  `working_hours_changes`, aus `users` befüllt). Bitgleichheit geprüft mit
  `tools/migration-075/probe_075.py`.
- **Getestet:** Update 1.21.1 → 1.22.0 mit Docker-Paket, nativer Installation
  und im Windows-Emulator (Update, Neuinstallation, Neustart); Backend 4574,
  PostgreSQL 91, Frontend 1067 Tests grün; Installationsprüfung auf 5
  Linux-Distributionen.

## [1.21.1] - 2026-11-02

### ⚠️ Verhaltensänderung

- **Arbeitszeit-Änderung in ein abgeschlossenes Jahr ist nicht mehr gesperrt.** Reichte eine rückwirkende Verkürzung (Eintrag verliert Zeit, Überstundenkonto oder Gutschrift sinkt) in ein Jahr mit Jahresabschluss, lehnte PraxisZeit sie bisher auch mit Begründung ab („Rückwirkende Verkürzung in das abgeschlossene Jahr … ist gesperrt.“) – Anlegen wie Löschen. Jetzt gilt dieselbe Regel wie für jede rückwirkende Verkürzung: Grund, Begründung und Bestätigung sind Pflicht, das Protokoll hält beides fest, und Dialog wie Antwort weisen darauf hin, den Jahresabschluss für dieses Jahr erneut auszuführen. Der Übertrag wird weiterhin nie automatisch neu berechnet. Betrifft eine Änderung mehrere abgeschlossene Jahre, nennt die Warnung alle.
- **Von Hand eingetragene Überträge sind kein Jahresabschluss.** Bisher machte ein in der „Vorjahresübernahme“ eingetragener Übertrag für das Folgejahr – bei irgendeiner Person – das Jahr für den ganzen Mandanten zum „abgeschlossenen Jahr“, mit Sperre und Warnungen, obwohl niemand einen Jahresabschluss ausgeführt hatte. Als abgeschlossen zählt jetzt nur ein Jahr, für das der Jahresabschluss tatsächlich lief. Das betrifft alle Hinweise „Jahresabschluss … bereits erfolgt“ (Arbeitszeit-Änderung, Betriebsferien, Feiertage, Bundesland, Sondertage, Urlaubsstorno).

### Behoben

- **Jahresabschluss schlug mit PostgreSQL immer fehl (HTTP 500).** Die Sperre, die zwei gleichzeitige Jahresabschlüsse verhindern soll, rief `pg_advisory_xact_lock` mit einem Argument auf, das PostgreSQL nicht annimmt. Der Fehler wurde verschluckt, die Datenbank-Transaktion war danach aber abgebrochen, und jeder Jahresabschluss endete mit „Interner Serverfehler“ – in allen Installationen seit dem Sprint-Review vom April 2026 (Docker und nativ; die Tests auf SQLite sahen es nicht). Der Jahresabschluss läuft jetzt wieder, die Sperre gilt dabei tatsächlich über alle Server-Prozesse hinweg. Ein neuer Test prüft die Sperre gegen echtes PostgreSQL.

## [1.21.0] - 2026-10-30

### ✨ Neu

- **Arbeitszeiten im Team.** Neue Admin-Seite zeigt für alle aktiven Mitarbeitenden die Arbeitszeit-Blöcke je Wochentag als Balken auf einer Zeitachse, Stand am gewählten Tag. Filter „Alle“ oder je Abteilung (Feld „Abteilung/Bereich“, z. B. MFA/Ärzte), eine Besetzungszeile je halbe Stunde und der Hinweis „ab … neu“ für schon eingetragene spätere Änderungen. Mit dem Schieber „Bearbeiten“ rechts oben lassen sich Blöcke ziehen (verschieben, Beginn/Ende ändern, 15-Minuten-Raster, auch per Tastatur). „Änderung speichern…“ öffnet den Dialog „Arbeitszeit & Wochenstunden“ mit den neuen Blöcken und dem gewählten Tag als „Gültig ab“ – wirksam wird die Änderung erst dort, mit Vorschau und Schutzregeln. Neuer Endpunkt `GET /api/admin/team-schedule?date=`.

### ⚠️ Verhaltensänderung

- **Arbeitszeit-Blöcke: Werktag ohne Block zählt 0 Stunden.** Hat eine Person Arbeitszeit-Blöcke, aber an einem Werktag (Mo–Fr) keinen Block, ist das laut Vertrag ihr freier Tag. Dort gestempelte Zeit wird jetzt gespeichert, aber nicht angerechnet: „An diesem Tag sind keine Arbeitszeit-Blöcke hinterlegt — angerechnet werden 0 Stunden. Die gestempelte Zeit bleibt gespeichert.“ Angerechnet wird sie nach „Anerkennen“ oder wenn die Verwaltung eine „Anrechnung beantragen“ mit „Genehmigen und anerkennen“ annimmt („Ohne Anerkennen genehmigen“ lässt es bei 0 h). Auch ein automatisch geschlossener Eintrag (vergessenes Ausstempeln) zählt an einem solchen Tag 0 h. Bis 1.20.3 wurde ein solcher Tag gar nicht gekappt und voll angerechnet; so ließen sich die Zeiten eines Vertrags (z. B. „Di 07:30–13:00, Do 15:00–18:00“) nicht durchsetzen. Unverändert ungekappt bleiben Wochenende, Feiertage, „freie“ Sondertage, Personen ohne Blöcke oder ohne Stundenzählung sowie aus 1.19 übernommene Arbeitszeit-Fenster. Bestehende Einträge rechnet PraxisZeit nicht von selbst neu; eine Arbeitszeit-Änderung, die einen Wochentag frei macht, kappt die Einträge dieses Tages im Wirkungsbereich mit Vorschau. `/clock-status` und `/day-blocks` melden den Tag als `blockless_workday`, damit Stempelkarte und Pausen-Vorprüfung gleich rechnen.

### 🐛 Fehlerbehebungen (Release-Review)

- **Arbeitszeit-Änderung erkennt Wochentage, die ihre Bedeutung wechseln.** Löst eine Woche mit Arbeitszeit-Blöcken einen Stand ohne Blöcke (oder ein übernommenes Fenster) ab, zählt ein leerer Wochentag nicht mehr voll, sondern 0 h — und umgekehrt. Vorschau und Neukappung nehmen diese Tage jetzt mit; vorher behielten Einträge dort still ihre alte Anrechnung, und das Ausstempeln eines heute offenen Eintrags kürzte ohne Vorschau.
- **Auf 0 h zusammengezogene Einträge bleiben bearbeitbar.** Zeiterfassung, Monatsjournal, Admin-Dashboard und Änderungsantrag belegen bei einem solchen Eintrag (Beginn = Ende) das gestempelte Ende vor; eine reine Notiz- oder Pausenänderung scheitert nicht mehr an „Endzeit muss nach Startzeit liegen“.
- **Keine stille Neuberechnung beim Speichern.** Speichert die Verwaltung oder die Person einen Eintrag von vor 1.21 an einem Werktag ohne Block, rechnet PraxisZeit ihn mit der neuen Regel (0 h) — die Antwort nennt das jetzt im Hinweis. Wer die volle Zeit behalten will, erkennt den Eintrag an.
- **„Anrechnung beantragen“ nach vergessenem Ausstempeln.** Ein automatisch geschlossener, auf 0 h zusammengezogener Eintrag (Werktag ohne Block oder ganz hinter dem letzten Block) lässt sich jetzt mit dem tatsächlichen Ende zur Anrechnung beantragen.
- **Teamübersicht:** Personen außerhalb ihres Beschäftigungszeitraums (ausgeschieden, noch nicht angefangen) erscheinen am gewählten Tag nicht; verspätete Ladeantworten überschreiben keine neuere Auswahl; kurze Blöcke lassen sich verschieben; die Zeitachse bleibt beim Ziehen fest; ein verschwundener Abteilungsfilter fällt auf „Alle“ zurück.

## [1.20.3] - 2026-10-29

### 🔒 Sicherheit

- **„Login als …“ maskiert Gesundheitsdaten auch auf der Abwesenheitsseite (#514).** Seit 1.20.2 zeigt das Monatsjournal unter „Login als …“ Krank, Sonstiges, bezahlte Freistellung und eigene Gründe nur als „Abwesend“. Die Abwesenheitsliste, der Kalender und die Teamübersicht (`GET /api/absences/`, `/calendar`, `/team/upcoming`) lieferten Typ, Notiz und Grund noch offen. Jetzt maskieren sie gleich: Typ „absent“, ohne Notiz und Grund. Dasselbe gilt für die eigenen Anträge der Person (`GET /api/change-requests/`, `/api/change-requests/{id}`, `GET /api/vacation-requests/`): Abwesenheitsanträge mit sensiblem Typ oder eigenem Grund zeigen „Abwesend“ ohne Notizen, Begründung und Ablehnungsgrund. Das Monatsjournal maskiert ohne angeforderte Gesundheitsdaten jetzt dieselben Typen wie die Abwesenheitsseite (vorher nur Krank und eigene Gründe) — sonst verriet der Abgleich beider Ansichten, welche „Abwesend“-Tage Krankheit waren. Die Verwaltung liest die Gründe weiter über die Verwaltungsansicht, mit Art.-9-Protokollzeile.
- **„Login als …“: gelöschte Abwesenheiten in Änderungsanträgen.** Wurde die Abwesenheit eines Antrags inzwischen gelöscht, ließ sich ihr eigener Grund nicht mehr nachschlagen, und Notiz und Begründung standen unter „Login als …“ offen. Solche Anträge (Ändern/Löschen, außer Urlaub) werden jetzt vorsorglich maskiert.
- **„Login als …“ ließ sich zum Schreiben nutzen.** Ein Header `Authorization: Bearer  <token>` mit zwei Leerzeichen umging die Nur-Lesen-Sperre: Sie las den Token anders als die Anmeldeprüfung. Alle Stellen lesen ihn jetzt gleich (`auth_service.bearer_token`).
- **Platzhalter aus den Beispieldateien gelten nicht mehr als Geheimnis.** `SECRET_KEY=<generierter-key-…>` aus `.env.example` bricht den Start ab. **Docker-Update:** vor dem Start in der übernommenen `.env` prüfen (`docs/UPDATE.md`, Schritt 3) und einen erzeugten Schlüssel eintragen. Mit `<initiales-admin-pw>` oder `BITTE_AENDERN_min12zeichen` als Admin-Passwort wird kein Admin-Konto mehr angelegt, der Start bricht mit einer Meldung ab. Läuft ein bestehendes Admin-Konto noch mit diesem Passwort, gilt es wie ein schwaches Passwort (Produktionsmodus: Abbruch; nativ bleibt die Installation dann im Entwicklungsmodus und warnt).
- **Ein umbenannter Admin wird beim Neustart nicht mehr neu angelegt.** Bisher entstand nach dem Umbenennen von `admin` beim nächsten Start ein zweites Konto `admin` mit dem Installationspasswort aus der Konfiguration. Angelegt wird jetzt nur noch, wenn der Mandant gar kein Admin-Konto hat.
- **Lokale Installationen: kein stilles Löschen der Praxis mehr.** `POST /api/tenant/request-deletion` und `POST /api/tenant/suspend` sind SaaS-Funktionen; lokal antworten sie jetzt mit 404, und die täglichen Aufträge dafür laufen lokal nicht mehr. Bisher genügte ein Admin-Aufruf, um nach 30 Tagen alle Konten zu sperren und Namen und E-Mails zu anonymisieren, ohne sichtbaren Menüpunkt zum Abbrechen.
- **XLS-Import:** Die Datei wird nur noch mit dem Blatt „Zeiterfassung“ und ohne Auffüllen kurzer Zeilen geladen. Eine 5,6 KB große Datei mit mehreren Blättern belegte vorher über 1 GB Speicher.
- **Docker:** Backend auf `python:3.12.16-slim-bookworm` (vorher 3.12.15, libssl3 `deb12u2`).

### 🐛 Fehlerbehebungen

- **Betriebsferien: freigewordene Schließtage werden nachgebucht (#511).** Hatte eine Person an einem Schließtag schon Urlaub oder eine andere Abwesenheit, ließen die Betriebsferien den Tag aus. Fiel diese Abwesenheit später weg, blieb der Tag leer: volles Tagessoll ohne Abwesenheit, das Überstundenkonto sank, der Pflichturlaub zählte nicht. Jetzt bucht PraxisZeit den Schließtag nach, wenn ein genehmigter Urlaubsantrag zurückgezogen oder storniert, eine Abwesenheit gelöscht oder per Änderungsantrag gelöscht bzw. auf einen anderen Tag verschoben wird. Steht am Tag inzwischen ein Zeiteintrag, bleibt die Arbeit stehen. Ein von der Verwaltung gelöschter Schließtag wird nicht wieder angelegt. Das Stornieren eines Urlaubsantrags entfernt außerdem keine Betriebsferientage mehr, die im Antragszeitraum liegen.
- **Monatsjournal: Abwesenheit an einem Betriebsferientag ändern.** Das Journal ersetzt eine Abwesenheit durch Löschen und Neuanlegen. Mit der Nachbuchung aus #511 belegte das Löschen den Tag sofort wieder mit dem Betriebsferientag, das Neuanlegen scheiterte (409) und die ursprüngliche Abwesenheit (z. B. Krank statt Betriebsurlaub) war weg. Beim Ersetzen bucht das Journal jetzt nicht nach (`DELETE /api/absences/{id}?rebook_closure=false`, nur Verwaltung).
- **Urlaubsantrag gleichzeitig zurückziehen und genehmigen** konnte sich in der Datenbank verklemmen (HTTP 500). Die Genehmigung sperrt jetzt in derselben Reihenfolge wie alle anderen Buchungspfade (Person vor Antrag).

## [1.20.2] - 2026-10-26

### 🔒 Sicherheit (Abhängigkeiten)

- Backend: Pillow ≥ 13.0.0 (kam über reportlab als 12.3.0 mit 37 bekannten Lücken ins Image), certifi ≥ 2026.10.23 (PYSEC-2026-4320). Dazu fastapi 0.141 → 0.162, uvicorn 0.52 → 0.54, alembic 1.18 → 1.20, holidays 0.101 → 0.107 (Feiertage aller 16 Bundesländer 2025–2028 unverändert, SHA256-gleich). stripe bleibt bei 15.x.
- Docker: Web-Server `nginx:1.31.8-alpine` (vorher 1.31.7).
- Native Installation: CPython 3.13.18 (python-build-standalone 20261026, vorher 3.13.16) — Sicherheits-Bugfix-Release (`tarfile`, `tempfile`, `http.cookiejar`, eMudhra-Sperrliste, expat 2.9.0).
- Frontend-Build/Tests: undici ≥ 7.30.1 (DoS im EventSource-Parser, SRI-Umgehung), serialize-javascript ≥ 7.1.3, fast-uri ≥ 4.2.3, vitest 4.1.12, vite 8.3.5; Werkzeuge: puppeteer 25.16 (zod); E2E: Playwright 1.64.1. `npm audit` ohne Befund.

### 🔒 Sicherheit (Installer, native Installation, nginx)

- **Windows: Installationsordner nicht mehr für alle Konten änderbar.** `C:\PraxisZeit` erbte die Rechte von `C:\` („Authentifizierte Benutzer: Ändern“). Da der Dienst als SYSTEM läuft, konnte jedes Windows-Konto am Praxis-PC Programmdateien austauschen und so Code mit Systemrechten ausführen sowie die Datenbanksicherungen lesen. Setup, Update-Assistent und jeder Dienststart setzen die Rechte jetzt fest: Administratoren und SYSTEM Vollzugriff, normale Benutzer nur Lesen auf die Programmteile, `data`, `logs` und `config` ohne Benutzerzugriff. Bestandsinstallationen werden beim ersten Start nach dem Update umgestellt. Folge: `praxiszeit-server.py`-Befehle von Hand brauchen eine Administrator-Konsole.
- **Linux/macOS: Datenbanksicherungen nur noch für den Dienstbenutzer lesbar** (vorher `0644`). Die systemd-Units setzen `UMask=0077`, `install.sh` beschränkt `data/` und `logs/` auf `750`. Zusätzlich zieht jeder Dienststart (`praxiszeit-server.py`) auf Linux und macOS `data/` und `logs/` auf `750`, `data/backups/` auf `700` und ältere Sicherungen auf `0600` nach — auch bei Installationen über das grafische Setup, `install-local.sh` oder macOS.
- **Native PostgreSQL ohne „trust“-Phase.** Die Datenbank wird von Anfang an mit Passwortschutz (`scram-sha-256`) angelegt; Passwörter stehen nicht mehr auf der Kommandozeile von `psql` und sind damit nicht in der Prozessliste sichtbar. `.db-credentials` entsteht direkt mit eingeschränkten Rechten.
- **Native Installation im Produktionsmodus:** die API-Dokumentation (`/docs`, `/redoc`, `/openapi.json`) ist nicht mehr im Praxisnetz abrufbar. Ausnahme mit Hinweis im Protokoll: steht in `[admin] password` noch ein Standardwert oder ein Passwort unter 12 Zeichen, bleibt der Entwicklungsmodus (sonst würde der Start daran scheitern). Abweichend einstellbar über `[server] environment` in `praxiszeit.conf`.
- Docker/nginx: `Permissions-Policy`-Header (Kamera, Mikrofon, Standort u. a. aus); HTTPS (TLS 1.2) nur noch mit ECDHE- und AEAD-Verfahren. `.env.example` steht auf `ENVIRONMENT=production`.
- Sicherheitsbericht `docs/specs/security/security-audit-report-initial.html`: zitierte Altwerte einer `.env` unkenntlich gemacht.

### 🔒 Sicherheit (Exporte, Backup)

- **Tabellen-Exporte (XLSX/ODS) scheitern nicht mehr an Nutzer-Text.** Ein unsichtbares Steuerzeichen (z. B. `\u0001`) in einer Notiz oder im eigenen Namen ließ den XLSX-Monats-, Jahres- und Kompaktbericht der ganzen Praxis mit HTTP 500 abbrechen. Solche Zeichen werden jetzt beim Schreiben jeder Textzelle entfernt (`neutralize_spreadsheet_formula`, gilt für beide Formate); der Schutz gegen Formel-Einschleusung bleibt.
- **Blattnamen aus Mitarbeiternamen sind immer gültig.** Ein Doppelname wie „Müller/Schmidt" (oder `\ * ? : [ ]` im Namen) brach jeden XLSX-Export mit 500 ab. Diese Zeichen werden durch `_` ersetzt, der Name auf 31 Zeichen gekürzt, und zwei gleich heißende Mitarbeitende bekommen „Name (2)" — auch im ODS, wo gleiche Blattnamen bisher doppelt vergeben wurden.
- **Native Installation: Backup-Ort nicht mehr im Web-Verzeichnis.** Der in den Einstellungen wählbare Backup-Ordner durfte im ohne Anmeldung ausgelieferten Frontend-Verzeichnis liegen; die täglichen Datenbank-Sicherungen wären dann für jeden im Netz abrufbar gewesen. Orte im Web- oder Programmverzeichnis (auch über Symlinks) werden jetzt mit 400 abgelehnt, ein bereits gespeicherter solcher Ort wird ignoriert (Rückfall auf das Standard-Verzeichnis).

### 🔒 Sicherheit (Berechtigungen, Impersonation)

- **„Login als …“ (Impersonation) ist jetzt auch bei lesenden Aufrufen ohne Nebenwirkung.** `GET /api/time-entries/clock-status` schließt unter Impersonation keinen offenen Eintrag eines Vortags mehr automatisch (vorher entstand dabei eine Änderung im Namen der Person). Das eigene Monatsjournal (`GET /api/journal/me`) zeigt der Verwaltung in dieser Ansicht Krankheit und sensible Gründe maskiert als „Abwesend“, wie das Admin-Journal ohne Gesundheitsdaten (Art. 9 DSGVO). Der Art.-15-Datenexport (`GET /api/me/data-export`) antwortet unter Impersonation mit 403. Bekannte Lücke: Die Abwesenheitsseite (`GET /api/absences/`, Kalender) maskiert in dieser Ansicht noch nicht (#514).
- **Mitarbeitende können Zeiteinträge vergangener Tage nicht mehr über eine Abwesenheitsbuchung löschen.** `POST /api/absences` löschte ohne `keep_time_entries` die Einträge der gebuchten Tage — auch an vergangenen Tagen, die Mitarbeitende sonst nur per Änderungsantrag ändern. Jetzt: 400 *„Am TT.MM.JJJJ gibt es bereits Zeiteinträge – eine Abwesenheit für einen vergangenen Tag mit Zeiteinträgen bitte per Änderungsantrag im Journal stellen.“* Vergangene Tage ohne Eintrag (Krankmeldung für gestern) und heute bleiben direkt buchbar; für die Verwaltung ändert sich nichts.
- Änderungsantrag „Neuer Eintrag“: eine mitgeschickte `time_entry_id` wird verworfen; die Antragsliste zeigt Zeiten nur von Einträgen der antragstellenden Person (vorher ließen sich so Stempelzeiten von Kolleginnen und Kollegen auslesen).
- Admin-Löschen eines Zeiteintrags nimmt zuerst die Personensperre, dann die Zeilensperre (Sperrreihenfolge P5; unbekannte ID → 404 ohne Sperre).
- Die Art.-9-Protokollzeile beim Admin-Monatsjournal mit Gesundheitsdaten führt die betroffene Person als `user_id` (lesender Admin in `changed_by`), wie bei der Abwesenheitsliste.

### 🔒 Sicherheit (Anmeldung, 2FA)

- **Abmelden wirkt auch nach Ablauf der Anmeldung.** War das 30-Minuten-Zugangstoken abgelaufen, lehnte der Server das Abmelden ab: die Oberfläche war abgemeldet, die Sitzung im Browser aber noch 7 Tage gültig — am geteilten Praxis-PC konnte die nächste Person sie fortsetzen. Jetzt löscht das Abmelden die Sitzungs-Cookies immer und entwertet die Sitzung serverseitig über den Sitzungs-Cookie (neuer Pfad `POST /api/auth/refresh/logout`; `POST /api/auth/logout` bleibt).
- **Zwei-Faktor-Anmeldung:** Bei aktiver 2FA lehnt `POST /api/auth/totp/setup` eine Neueinrichtung ab (400, *„2FA ist bereits aktiv …“*) — bisher war ein noch unbestätigter Schlüssel sofort scharf, und Abbrechen sperrte aus. Abschalten verlangt zusätzlich zum Passwort den aktuellen 6-stelligen Code. Ein- und Abschalten im Profil stehen in „Konto-Vorgänge“.
- **Anmeldesperre je Rechner:** 5 Fehlversuche in 15 Minuten sperren den Benutzernamen nur noch für den Rechner (Client-IP), von dem sie kamen; nach 50 Fehlversuchen insgesamt ist er überall gesperrt. Bisher konnte jeder mit fünf falschen Passwörtern alle 15 Minuten das Admin-Konto aussperren.
- **Anmeldeprotokoll:** Unbekannte Benutzernamen erscheinen nur noch verkürzt (erste zwei Zeichen + Prüfkennung) — ins Namensfeld getippte Passwörter landen nicht mehr lesbar im Serverprotokoll; Steuerzeichen werden eingeebnet (keine gefälschten Protokollzeilen mehr). Benutzernamen beim Login höchstens 100 Zeichen.
- **Admins setzen ihr eigenes Passwort nicht mehr über die Benutzerverwaltung** (`POST /api/admin/users/{id}/set-password` auf sich selbst → 400), sondern unter Profil → Passwort ändern mit dem bisherigen Passwort.
- **Datenauszug (Art. 15/20 DSGVO) nicht in der Ansicht als Mitarbeiter:in:** `GET /api/auth/me/export` antwortet dort mit 403.
- 2FA abschalten: Ein Code, der schon bei der Anmeldung verbraucht wurde, wird weiter abgelehnt (Schutz vor Wiederverwendung), jetzt aber mit der Meldung *„Dieser 2FA-Code wurde bereits verwendet. Bitte den nächsten Code der Authenticator-App abwarten.“* statt „Ungültiger 2FA-Code“.

## [1.20.1] - 2026-10-21

### 🔒 Sicherheit

- Docker: Web-Server `nginx:1.31.7-alpine` (vorher 1.31.6) — behebt u. a. zwei Pufferüberläufe (CVE-2026-15176 alias+rewrite, CVE-2026-93479 Ausdrücke mit Variablen), eine HTTP/3-Request-Body-Injection, eine Sitzungsfälschung bei TLS-Session-Ticket-Rotation und einen Use-after-free. Betrifft nur die Docker-Installation; die native Installation bündelt kein nginx.
- Docker-Monitoring: Grafana 13.0.10 → 13.0.11 (vier CVEs), Prometheus v3.13.4 → v3.13.5 (Go 1.26.10, HTTP/2-Korrekturen in `golang.org/x/net`, CA-Zertifikate).
- Frontend-Build: vite 8.2.0 → 8.3.4 (drei Lücken in `launch-editor`, nur Entwicklungsserver) und follow-redirects ≥ 1.16.1 (Weitergabe von Anmeldedaten bei Weiterleitungen). Ersetzt Dependabot-PR #509.

### ⚠️ Geändertes Verhalten

- **Mitarbeitende können Betriebsferien-Tage und genehmigten Urlaub nicht mehr selbst löschen.** Bisher prüfte `DELETE /api/absences/{id}` nur, ob die Abwesenheit der eigenen Person gehört. So ließ sich genehmigter, auch schon genommener Urlaub tageweise löschen: Die Urlaubstage kamen zurück, der Antrag blieb „genehmigt“, und die Regel „Zurückziehen nur vor Beginn“ war umgangen. Dasselbe ging mit Pflichturlaub aus Betriebsferien. Jetzt antwortet der Server mit 409, und die Liste „Meine Abwesenheiten“ zeigt für diese Zeilen keinen Löschen-Button mehr. Betroffen sind Betriebsferien-Tage und Urlaub, den ein genehmigter Antrag abdeckt oder der bei eingeschalteter Genehmigungspflicht gebucht ist. Für die Verwaltung ändert sich nichts. Das Mitarbeiter-Handbuch (4.3) beschreibt den Weg über „Meine Anträge“ bzw. einen Änderungsantrag.

### 🐞 Korrekturen

- **Docker-Update mit neuem Paket landete in einer leeren Datenbank.** Das Paket entpackt in einen neuen Ordner `praxiszeit-<version>`. Ohne `COMPOSE_PROJECT_NAME` leitet Docker Compose den Projektnamen und damit das Datenbank-Volume aus dem Ordnernamen ab. Die Anleitung behauptete das Gegenteil. `docs/UPDATE.md` 2a, `INSTALL-DOCKER.md`, das `DOCKER-README.md` im Paket und die Web-Anleitung beschreiben jetzt, wie man den alten Projektnamen ermittelt, den alten Stack (ohne `-v`) anhält und den Namen in die neue `.env` übernimmt, mit Prüfung danach. `generate-secrets.sh` schreibt für neue Installationen `COMPOSE_PROJECT_NAME=praxiszeit` in die `.env`.
- **Docker-Schnellstart:** Der erste Login geht mit dem Benutzernamen `admin` (`ADMIN_USERNAME`), nicht mit der E-Mail-Adresse. `generate-secrets.sh` gibt den Benutzernamen jetzt mit aus. Für HTTP-Betrieb steht der Hinweis auf `COOKIE_SECURE=false` jetzt auch in `DOCKER-START.md`.
- **XLS-Import bis 5 MB funktioniert jetzt wirklich.** Die Oberfläche versprach 5 MB, Backend und nginx schnitten Anfragen aber bei 2 MB ab. Für `/api/admin/import/` gelten jetzt 6 MB (Multipart-Anteil), für alles andere bleiben 2 MB.
- XLS-Import: Eine beschädigte oder abgeschnittene `.xls` ergibt eine verständliche Meldung (400) statt eines Serverfehlers (500).
- Betriebsferien-Name: leer oder länger als 255 Zeichen wird mit 422 abgelehnt, statt auf PostgreSQL mit 500 zu scheitern.
- Monats- und Jahresparameter der Berichte, des Dashboards, der Feiertage, Abwesenheiten und Urlaubsanträge sind auf Monat 1–12 und Jahr 2000–2100 begrenzt (422 statt 500, z. B. bei `month=13`).
- Mandanten-Export (`GET /api/tenant/export`): Der Status von Änderungsanträgen steht als `approved` in der Datei, nicht als `ChangeRequestStatus.APPROVED`.
- ODS-Export: Die Spalte „Bemerkung“ zeigt an Tagen mit Zeiteintrag und Abwesenheit sowie außerhalb des Beschäftigungszeitraums die Notiz des Zeiteintrags, wie im XLSX-Export.
- Lizenz: Das Reaktivieren einer Person prüft die Mitarbeitenden-Grenze der Lizenz wie das Anlegen. Wirkt erst ohne Beta-Modus.
- Admin-Handbuch: Die Docker-Variante von `reset_admin_password` nennt auch `--reactivate`.

### 🔧 Entwicklung

- Die E2E-Suite (`e2e/`) wird jetzt typgeprüft: `typescript` und `@types/node` als devDependencies, Fixture- und Helfer-Typen korrigiert (Worker-Fixture `adminApi`, `onboarding_completed_at`, `absence_type` bei `createVacationRequest`). `scripts/local-ci.sh` führt dafür Schritt 4b `tsc --noEmit` über `e2e/` aus (#503).

## [1.20.0] - 2026-10-17

Minor-Release. Update aus jeder 1.19.x ohne
Zwischenschritte. **Enthält eine Datenbank-Migration** (`073_work_blocks`): Sie
übernimmt jedes hinterlegte Arbeitszeit-Fenster (Soll-Beginn/Soll-Ende je
Wochentag) als einen Block je Tag und entfernt die alten Fenster-Spalten.
Tagessoll, angerechnete Zeit und Überstundensaldo aller bestehenden Einträge
bleiben dabei unverändert. Die Ausgabe der Migration nennt die Zahl der
übernommenen Konten und Verlaufszeilen und listet unter „Besonderheiten" die
Personen, die im Dialog „Arbeitszeit anpassen…" zu prüfen sind (`UPDATE.md`).
**Vor dem Update ein Backup ziehen** – der Rückweg auf 1.19.x ist nur über
dieses Backup verlustfrei (`UPDATE.md`).

### ✨ Arbeitszeit als Blöcke je Tag
- **Bis zu drei Arbeitszeit-Blöcke je Wochentag** mit „Pause innerhalb der
  Blöcke", z. B. Mo 08:00–12:00 und 15:00–18:00. Daraus folgt das Tagessoll
  (Summe der Blöcke minus Pause); Wochenstunden und Arbeitstage werden
  abgeleitet – eine zweite Pflegestelle entfällt. Gepflegt mit Wirkungsdatum im
  Dialog „Arbeitszeit & Wochenstunden" (Knopf „Arbeitszeit anpassen…", Modus
  „Nach Arbeitsblöcken"), beim Anlegen direkt im Formular; für Mitarbeitende
  mit Stundenzählung.
- **Zeit zwischen den Blöcken wird nicht angerechnet** – mit Puffer an jedem
  Blockrand. Wer bei obigen Blöcken und 15 Minuten Puffer 08:00–18:00
  durchstempelt, bekommt 7:30 h angerechnet; die gestempelten Zeiten bleiben
  gespeichert (§ 16 ArbZG). Bleiben von der Lücke nach Abzug des Puffers
  mindestens 15 Minuten, zählt sie für die Pausenpflicht (§ 4 ArbZG) als Pause.
- **Nicht angerechnete Zeit ist überall sichtbar:** unter jedem Eintrag
  (Admin-Dashboard, Monatsjournal, Zeiterfassung), als Monatssumme
  „Anwesenheit nicht angerechnet" im Journal und als neue letzte Spalte „Nicht
  angerechnet (Min)" in Excel, ODS und PDF.
- **Anerkennen und „Anrechnung beantragen":** Die Verwaltung kann nicht
  angerechnete Zeit je Eintrag anerkennen (dauerhaft, protokolliert; steht am
  selben Tag eine Abwesenheit, wird deren Gutschrift angeglichen);
  Mitarbeitende können die Anrechnung per Änderungsantrag beantragen, die
  Prüfung bietet „Genehmigen und anerkennen" und zeigt die gestempelten Zeiten.
  Im Tab „Anträge" der Zeiterfassung tragen solche Anträge das Kennzeichen
  „Anrechnung beantragt" (nach der Genehmigung „anerkannt" bzw. „ohne
  Anerkennen genehmigt"). Einen anerkannten Eintrag ändern Mitarbeitende nur
  noch per Änderungsantrag.
- **Rückwirkende Änderungen rechnen neu** – mit Vorschau (Einträge je Monat
  alt → neu, Differenz von Soll, angerechneter Zeit und Überstundenkonto,
  übersprungene Einträge mit Grund), Protokoll je Eintrag und einer Sammelzeile
  je Änderung. Offene Einträge vergangener Tage werden vorher automatisch
  geschlossen.
- **Schutz gegen rückwirkende Verkürzung:** Verliert ein Eintrag angerechnete
  Zeit, sinkt das Überstundenkonto oder sinkt eine Abwesenheits-Gutschrift
  stärker als das Tagessoll, gilt die Änderung standardmäßig erst ab dem
  frühesten Tag, an dem nichts verloren geht (meist heute). Rückwirkend nur mit
  Grund („Arbeitszeit war falsch hinterlegt (Fehlerkorrektur)", „Mit der
  beschäftigten Person vereinbart", „Sonstiges"), Begründung und Bestätigung; in
  abgeschlossene Jahre gesperrt. Notiz, Grund und Begründung zusammen höchstens
  500 Zeichen.
- **Hinweise schon beim Planen:** Der Dialog meldet geplante Pausen, die für
  § 4 ArbZG nicht reichen, Lücken, die im Puffer verschwinden, und ein Tagessoll
  über 10 bzw. 8 Stunden oder ein Wochensoll über 48 Stunden; dazu Kurzhinweise
  zu Arbeitsrecht/Mitbestimmung und zu Jugendlichen.
- **Mitarbeitende werden informiert:** 30 Tage lang der Kasten „Hinweis zu Ihrer
  Arbeitszeit" auf dem Dashboard nach jeder Änderung ihrer Arbeitszeit, im
  Profil die Karte „Meine Arbeitszeit" mit Blöcken und Verlauf; in der geplanten
  Pause zwischen zwei Blöcken zeigt das Dashboard neutral „Pause zwischen den
  Arbeitsblöcken" statt rot.
- **ArbZG auch auf der tatsächlichen Anwesenheit:** Zusätzlich zu den
  Prüfungen auf der angerechneten Zeit weisen Hinweise auf eine Anwesenheit laut
  Stempel über 10 Stunden am Tag, auf eine fehlende Ruhepause laut Stempel und
  auf über 48 Stunden je Woche hin; die 24-Wochen-Auswertung zeigt einen zweiten
  Wert „Anwesenheit laut Stempel". Ein Hinweis meldet, wenn eine Pause
  zusätzlich zur Lücke abgezogen wird.
- **Datenschutz:** Die Datenschutzseite beschreibt die Nichtanrechnung. Die
  Datenexporte nach Art. 15 und 20 DSGVO, der Mandanten-Export und der
  §16-Notfallexport enthalten die Arbeitszeit-Blöcke samt Verlauf und je Eintrag
  die nicht angerechnete Zeit, das Anerkennen, die Kennzeichnung „automatisch
  geschlossen" und den Puffer.

### ⚠️ Geändertes Verhalten
- **Vergessenes Ausstempeln:** Ein automatisch um 23:59 geschlossener Eintrag
  wird jetzt gegen die Arbeitszeit gekappt – der Abend wird nicht mehr voll
  angerechnet. Das automatisch gesetzte 23:59 bleibt gespeichert, gilt aber
  nicht als Stempel – auch die Ruhezeitprüfung (§ 5) rechnet ab dem
  angerechneten Ende. Ein tatsächliches Ende um 23:59 (z. B. nach einem Spät-
  oder Notdienst) lässt sich weiterhin eintragen und gilt dann als echter
  Stempel.
- **Rückwirkende Erhöhung der Wochenstunden oder des Tagesplans** braucht jetzt
  Grund und Bestätigung, wenn das Überstundenkonto dadurch sinkt (bisher genügte
  der Bestätigungshaken). Ab dem frühesten Tag ohne Verlust (meist heute; morgen,
  wenn die Person heute schon gestempelt hat oder eingestempelt ist) bleibt die
  Änderung ohne Grund möglich.
- **Arbeitszeit-Änderung löschen** geht nur noch an der jüngsten Zeile des
  Verlaufs. Verkürzt das Löschen, setzt es standardmäßig ab dem frühesten Tag
  ohne Verlust (meist heute) auf den vorherigen Stand zurück; rückwirkendes
  Löschen nur mit Grund, Begründung und Bestätigung. Wurde inzwischen eine
  weitere Änderung angelegt, lehnt PraxisZeit die Rücksetzung ab
  („Der vorherige Stand hat sich inzwischen geändert – bitte die Vorschau neu
  laden.").
- **Der Puffer wird je Eintrag gespeichert.** Eine Änderung des Puffers in den
  Einstellungen wirkt auf neue Einträge; jeder gekappte Eintrag behält seinen
  Puffer, auch wenn er später bearbeitet wird. Das Speichern der Einstellung
  allein ändert keinen gespeicherten Eintrag.
  Nur eine Arbeitszeit-Änderung mit Neuberechnung kappt die betroffenen
  Einträge mit dem dann gültigen Puffer neu; die Vorschau nennt ihn, und
  verliert dabei ein Eintrag angerechnete Zeit, gilt der Schutz gegen
  rückwirkende Verkürzung. Einträge aus der Zeit vor 1.20.0 werden bei einer
  Bearbeitung mit dem aktuellen Puffer gekappt.
- **Ausstempeln ohne ausreichende Pause wird abgelehnt** (#499): Die
  Pausenpflicht (§ 4 ArbZG) gilt beim Ausstempeln für den ganzen Tag – auch zwei
  aneinandergereihte Einträge zählen zusammen, Lücken unter 15 Minuten sind
  keine Pause. Ohne ausreichende Pause oder Begründung bleibt der Eintrag offen
  (bisher nur eine Warnung). Der neue Schalter „Ausnahme ‚Pflicht-Pause war
  nicht möglich' erlauben" in den Einstellungen (Standard an) schaltet die
  Ausnahme ab.
- **Datum beim Bearbeiten** (#502): Mitarbeitende können das Datum eines
  Eintrags nicht mehr ändern – das Feld ist gesperrt. Gehört die Zeit zu einem
  anderen Tag, den Eintrag löschen und über „Antrag" einen Änderungsantrag für
  diesen Tag stellen (bisher ließ sich ein Eintrag ohne Antrag auf einen
  vergangenen Tag verschieben). Die Verwaltung kann einen Eintrag nicht mehr vor
  den Eintritt oder nach den Austritt einer Person verschieben oder dort
  anlegen; ein Datum in der Zukunft wird auch beim Bearbeiten abgelehnt.
- **XLS-Import außerhalb des Beschäftigungszeitraums:** Zeilen, deren Datum vor
  dem ersten oder nach dem letzten Arbeitstag der Person liegt, überspringt der
  Import jetzt – die Vorschau nennt den Grund („Wird übersprungen — Datum liegt
  nach dem letzten Arbeitstag (25.09.2026)."), das Ergebnis führt die Zeile
  unter den Hinweisen; einen vorhandenen Eintrag ersetzt sie auch mit
  „Konflikte überschreiben" nicht. Bisher wurden solche Zeilen gespeichert,
  fielen aber aus angerechneter Zeit und Saldo heraus. **Vor einer Übernahme
  von Altdaten** aus der Zeit vor PraxisZeit prüfen, dass als erster
  Arbeitstag der tatsächliche Eintritt eingetragen ist und nicht der Starttag
  von PraxisZeit. Die Ergebnisliste heißt dazu „Hinweise" statt
  „ArbZG-Warnungen".
- **Antragsgenehmigung außerhalb des Beschäftigungszeitraums:** Die
  Genehmigung eines Änderungsantrags prüft den Zeitraum erneut. Liegt der Tag
  eines neuen Eintrags – oder das neue Datum eines verschobenen – vor dem
  ersten bzw. nach dem letzten Arbeitstag, lehnt PraxisZeit die Genehmigung ab
  („Datum liegt nach dem letzten Arbeitstag"), auch wenn Ein- oder Austritt
  erst nach dem Stellen des Antrags eingetragen wurden; der Antrag bleibt offen.
  Bisher entstand der Eintrag und fiel still aus Saldo und Exporten.
- **Bisherige Arbeitszeit-Fenster** wirken als „Arbeitszeit-Fenster
  (Altbestand, nur Kappung)" weiter wie bisher – neu kappen sie auch
  automatisch geschlossene Einträge (siehe oben) – und lassen sich im Dialog
  in Blöcke umwandeln oder entfernen.
- **Nach dem Update die Seite neu laden:** Ein noch geöffnetes altes
  Benutzerformular meldet beim Speichern „Bitte Seite neu laden: Die
  Arbeitszeit-Fenster (Soll-Beginn/Soll-Ende) wurden durch Arbeitszeit-Blöcke
  ersetzt."
- **Downgrade auf 1.19.x:** Ein Schema-Downgrade stellt je Tag die Hülle der
  Blöcke (Beginn des ersten bis Ende des letzten Blocks) als Fenster her; Zeit
  zwischen den Blöcken würde dann wieder angerechnet. Empfohlen ist der Rückweg
  über das Backup.

### 🐞 Korrekturen (mit den Blöcken behoben)
- **Datumswechsel durch die Verwaltung:** Ein in der Zeiterfassung auf einen
  anderen Wochentag verschobener Eintrag wird jetzt gegen die Arbeitszeit des
  neuen Tags gekappt.
- **Änderungsanträge mit geteiltem Dienst** (z. B. „08–18, Pause 0" bei einer
  Mittagslücke) ließen sich nicht stellen, weil der Antrag die gestempelte Zeit
  prüfte, die Genehmigung aber die angerechnete; beide prüfen jetzt dasselbe.
- **Nachprüfung nach einer Antrags-Genehmigung** zählte den geänderten Eintrag
  doppelt (zu hohe Wochen- und Nachtarbeits-Hinweise).
- **XLS-Import:** zieht keine automatische Pause mehr doppelt ab, wenn die
  Lücke zwischen den Blöcken die Pausenpflicht deckt; die Ruhezeitprüfung nutzt
  die tatsächlich gestempelte Endzeit. Die automatische Pause gilt dem ganzen
  Tag (mehrere Zeilen und vorhandene Einträge zählen zusammen) und ist nie
  länger als die Zeile, an der sie steht; Höchstarbeitszeit, Pause und Ruhezeit
  meldet die Vorschau einmal je Tag, die Ruhezeit gemessen ab dem vorigen
  Arbeitstag statt ab der vorigen Zeile. Weicht die gespeicherte Pause von der
  Vorschau ab (Konflikte nicht überschrieben), nennt das Ergebnis die Anpassung.
  Eine Zeile, deren Ende nicht nach dem Beginn liegt, ersetzt auch in der
  Vorschau keinen vorhandenen Eintrag mehr; eine zu kurze Ruhezeit bis zu
  einem vorhandenen Eintrag am Folgetag, der nicht in der Datei steht, meldet
  die Vorschau jetzt ebenfalls. Eine Zeile ganz außerhalb der Arbeitszeit-Blöcke
  (z. B. 18:00–20:00 bei einem Block 08:00–12:00) übernimmt der Import wie jeden
  gestempelten Eintrag mit 0 Stunden angerechnet und den Zeiten der Datei als
  Rohstempel; bisher übersprang er sie mit „Endzeit (18:00) liegt nicht nach
  Startzeit (18:00)". Können die Zeilen eines Tages die Pflichtpause nicht
  tragen (z. B. eine kurze Zeile neben einem langen vorhandenen Eintrag),
  übernimmt der Import diesen Tag nicht mehr – unabhängig vom Schalter für die
  Pausen-Ausnahme, der Import kennt keine Begründung; Vorschau und Ergebnis
  nennen den Grund („… die Pause nach § 4 ArbZG lässt sich mit den Zeilen
  dieses Tages nicht abziehen (es fehlen 10 Min). Bitte den Tag von Hand
  erfassen."). Bisher legte er den Tag mit fehlender Pause an.
- **ODS-Jahresbericht:** Das Mitarbeiterblatt nennt wie die Excel-Datei die
  Summe der Nachtarbeitstage (sie wurde gezählt, aber nie ausgegeben).
- **Nachtarbeit:** Ein Eintrag ganz außerhalb der Arbeitszeit-Blöcke (0 h
  angerechnet, etwa nach vergessenem Ausstempeln am Abend) galt als
  Nachtarbeit – mit Kennzeichen „Nacht" in der Zeiterfassung, als Tag in der
  Nachtarbeit-Auswertung und in den Exporten.

### ✨ Weitere Verbesserungen
- **Mitarbeiter-Dashboard: Umschalter Monat/Woche** (#500) – die letzten
  8 Kalenderwochen mit Soll, Ist, Saldo und Überstundenkonto; vergessene
  Einträge fallen pro Woche sofort auf.
- **Stempelkarte „x von y h heute"** (#494) auf dem Smartphone zählt alle
  Einträge des Tages (bei geteiltem Dienst Vormittag und Nachmittag, auch nach
  dem Ausstempeln – dann neutral „Ausgestempelt"); das Tagessoll folgt
  Feiertag, ganztägiger Abwesenheit und Sondertag – kein rotes „Noch nicht
  eingestempelt" mehr an freien Tagen. Der laufende Eintrag zählt wie beim
  Ausstempeln nur die angerechnete Zeit (ohne Lücke zwischen den
  Arbeitszeit-Blöcken und ohne Zeit nach dem Hüllenende).
- **„Arbeitstage" am Abwesenheitsantrag** (#496) zählt nach derselben Regel wie
  die Buchung (Tagesplan, Halbtage, freie Sondertage).
- **Exporte: Tages-Differenz mit Gutschrift, geteilte Dienste sichtbar**
  (#497, #498) – ein Krank- oder Fortbildungstag steht bei ±0, die Summe der
  Spalte ergibt den „Saldo Monat"; neue Spalten „Unterbrechung (Min)" und
  „Zeiteinträge".
- **Jahresend-Warnung zu offenem Urlaub** (#501) erst ab einem ganzen offenen Tag;
  der Hinweis im Admin-Dashboard nennt das tatsächliche Verfallsdatum (auch eine
  abweichende Frist der Person) statt pauschal den 31.03. und die Resttage mit
  Komma.
- **§10-Ausnahmegrund** auch im Antragsformular der Zeiterfassung und bei der
  Direkteingabe an Feiertagen (#491).

### 🐞 Weitere Korrekturen
- **„Letzte Einträge"** auf dem Smartphone zeigt die neuesten statt der ältesten
  Einträge (#493).
- **Schichtplan-Aushang und AVV-Entwurf** zeigen on-prem den Praxisnamen statt
  „Default" (#495).
- **Konto deaktivieren/reaktivieren oder Rolle wechseln** gleichzeitig durch
  zwei Admins führte zu doppelten oder fehlenden Protokollzeilen; das Konto
  konnte im Zustand der ersten Anfrage stehen bleiben, obwohl die zweite Erfolg
  meldete (#491).
- **Nur die Notiz bearbeiten** an einem Eintrag ohne ausreichende Pause, dessen
  Ausnahme schon begründet ist (z. B. beim Ausstempeln), wurde bei
  eingeschalteter Genehmigungspflicht zum Genehmigungsantrag, bei abgeschalteter
  Ausnahme abgelehnt. Bleiben Datum, Zeiten und Pause gleich, wird der Eintrag
  jetzt sofort gespeichert; die Begründung bleibt stehen.
- **Änderungsantrag ohne Angabe einer Pause** zählte beim Stellen und bei der
  Genehmigung als Pause 0: Ein Antrag, der nur die Notiz ändert, galt dadurch
  als Zeitänderung, und § 3/§ 4 ArbZG wurden ohne die gespeicherte Pause geprüft
  (z. B. 08:00–16:30 mit 30 Min Pause abgelehnt). Geprüft wird jetzt mit der
  Pause, die tatsächlich gespeichert wird. Ebenso lehnte die Verwaltung beim
  reinen Notiz-Bearbeiten einen Eintrag ab, dessen gespeicherte Kappung nicht
  mehr zu den aktuellen Arbeitszeit-Blöcken passte – jetzt wie in der
  Zeiterfassung der Mitarbeitenden.
- **Genau 10:00 h am Tag bzw. 48:00 h in der Woche:** Verteilte sich die
  angerechnete Zeit auf mehrere Einträge (z. B. 2:00 + 6:10 + 1:50 h), landete
  die Summe durch Rundung beim Addieren knapp über der Grenze. Anlegen,
  Bearbeiten und Änderungsanträge wurden dann mit „Tagesarbeitszeit würde 10.0h
  betragen und überschreitet die gesetzliche Höchstgrenze von 10h (§3 ArbZG)."
  abgelehnt, das Ausstempeln meldete die Überschreitung, und genau 48:00 h in
  der Woche lösten den Wochenhinweis aus. Die Prüfungen rechnen jetzt in ganzen
  Minuten; erst mehr als 10:00 h bzw. 48:00 h gelten als zu viel.
- **Urlaub in einem Zeitraum mit 0 Wochenstunden** (z. B. Elternzeit): Die
  direkte Urlaubsbuchung verlangte Resturlaub auch für Tage, die sie gar nicht
  bucht, und lehnte deshalb ab. Ein Jahr mit Resturlaub im Minus sperrte außerdem
  Buchungen und Anträge, die in diesem Jahr gar keinen Urlaubstag kosten (etwa
  Urlaub über den Jahreswechsel, dessen Dezember-Tage auf 0 Stunden stehen). Ein
  Änderungsantrag auf Urlaub an einem Tag ohne Soll (auch am Samstag) verlangte
  einen Urlaubstag, den das Konto nie abzieht. Das Urlaubskonto selbst zählt mit
  Stundenzählung nur noch Urlaubstage an Tagen mit Soll: stand die Person heute
  auf 0 Stunden, zählte es bisher jede eingetragene Urlaubszeile als ganzen Tag
  – auch an Tagen ohne Soll – und jeden freien 24./31.12. mit Urlaubsabzug. Ohne
  Stundenzählung bleibt es bei der reinen Tageszählung. Betriebsferien tragen an solchen
  Tagen nichts mehr ein – stand die Arbeitszeit bereits auf 0 Stunden, kostete
  bisher jeder Schließtag einen Urlaubstag (#496). Für bereits eingetragene
  Betriebsferien: einmal öffnen und neu speichern – dann verschwinden die alten
  Einträge an diesen Tagen. Liegt die Schließung in einem Jahr mit
  Jahresabschluss, ändert das den eingefrorenen Übertrag nicht: PraxisZeit weist
  nach dem Speichern darauf hin – den Übertrag unter „Jahresabschluss" prüfen und
  ggf. von Hand korrigieren. Denselben Hinweis gibt es jetzt auch, wenn eine
  Schließung in einem abgeschlossenen Jahr angelegt oder so geändert wird, dass
  sich Buchungen ändern (bisher nur beim Löschen).
- **Abwesenheit über einen freien Tag** (direkt eingetragen oder per Antrag
  genehmigt): Zeiteinträge wurden an allen Werktagen des Zeitraums gelöscht –
  auch an Tagen, an denen gar keine Abwesenheit entsteht (freier Wochentag laut
  Tagesplan, Zeitraum mit 0 Wochenstunden). Eine am freien Dienstag gestempelte
  Vertretung verschwand so mit einer Urlaubswoche ersatzlos. Ersetzt werden jetzt
  nur die Einträge der gebuchten Tage. Ein Antrag nur über Tage ohne geplante
  Arbeitszeit wurde genehmigt, ohne einen Tag zu buchen; die Genehmigung lehnt ihn
  jetzt wie die direkte Buchung ab („0 Stunden geplant"), der Antrag bleibt offen.
- **Bundesland wechseln** (Einstellungen → Feiertage) löschte die gesetzlichen
  Feiertage aller zurückliegenden Jahre und legte nur das laufende und das
  nächste Jahr neu an – in früheren Jahren zählte danach jeder Feiertag als
  Arbeitstag (Soll, Überstundenkonto und Exporte änderten sich still). Jetzt
  werden die gesetzlichen Feiertage aller Jahre für das neue Bundesland neu
  berechnet; eigene Feiertage bleiben. Betrifft das ein Jahr mit
  Jahresabschluss, weist PraxisZeit auf den veralteten Übertrag hin.
- **Feiertag, Bundesland oder Sondertag nachträglich geändert:** Ob ein Tag
  gegen die Arbeitszeit-Blöcke gekappt wird, entscheidet sich beim Speichern des
  Eintrags. Wurde ein Tag danach frei (oder wieder Arbeitstag), behielten
  bestehende Einträge still die alte Anrechnung. Jetzt nennt PraxisZeit nach dem
  Speichern eines eigenen Feiertags, des Bundeslands oder der Sondertage die
  betroffenen Einträge; unverändert neu speichern berechnet sie neu (keine
  automatische rückwirkende Änderung der angerechneten Zeit).
- **Sondertage 24./31.12.** umzustellen änderte Soll und Urlaubskonto auch in
  Jahren mit Jahresabschluss ohne Hinweis (die Einstellung gilt für alle Jahre).
  Jetzt meldet PraxisZeit den veralteten Übertrag, sobald sich der Tag in einem
  abgeschlossenen Jahr tatsächlich ändert.
- **Eigene Feiertage** in einem Jahr mit Jahresabschluss anlegen, verschieben
  oder löschen verschob Soll und Saldo dieses Jahres ohne Hinweis. Jetzt meldet
  PraxisZeit den veralteten Übertrag wie beim Bundesland-Wechsel; ein reines
  Umbenennen bleibt still.
- **Zeiterfassung im Änderungsprotokoll:** Anlegen und Bearbeiten über die
  Zeiterfassung (Mitarbeitende am selben Tag, Admins an eigenen Einträgen jedes
  Tages) hinterlassen jetzt eine Zeile mit alten und neuen Werten – bisher nur
  bei einer Pflicht-Pause-Ausnahme; korrigierte eine Admin einen eigenen Eintrag
  eines vergangenen Tages, blieb das ohne Spur. Die Spalte „Quelle" nennt von
  Hand angelegte oder geänderte Einträge „Manuell" statt „Admin" (wer gehandelt
  hat, steht unter „Geändert von"), Ausstempeln und automatisch geschlossene
  Einträge „Ausstempeln" bzw. „Automatisch geschlossen" statt der Rohwerte.
- **Gleicher Beginn wie ein vorhandener Eintrag:** Wer nach einem Fehlstempel
  aus- und gleich wieder einstempelte und dabei auf dem Beginn eines heutigen
  Eintrags landete (ein Beginn vor dem ersten Block wird nach vorn gekappt,
  z. B. 07:30 → 07:45), bekam einen Serverfehler, und der Stempel ging
  verloren. Jetzt nennt PraxisZeit den Ausweg („Einstempeln nicht möglich: Ein
  Zeiteintrag von heute beginnt bereits um 07:45, …"). Ebenso scheiterte das
  Bearbeiten in der Zeiterfassung mit einem Serverfehler, wenn der gekappte
  Beginn auf den eines anderen Eintrags des Tages fiel; jetzt kommt wie in der
  Verwaltung „Es existiert bereits ein Eintrag mit dieser Startzeit an diesem
  Datum".
- **Krank oder Fortbildung an einem künftig freien Wochentag:** Machte eine
  Arbeitszeit-Änderung einen Wochentag frei (keine Blöcke bzw. 0 Stunden), blieb
  ein dort schon gebuchter Kranken- oder Fortbildungstag mit seinen alten
  Stunden stehen und schrieb sie dem Überstundenkonto gut, obwohl der Tag kein
  Soll mehr hat (z. B. +7:30 h für einen Krankentag am künftig freien
  Dienstag) – ohne Hinweis in der Vorschau und ohne Protokollzeile. Jetzt setzt
  PraxisZeit die Stunden dort auf 0 (Vorschau „Abwesenheit(en) betroffen",
  Protokoll „Krank 7,5 h" → „Krank 0,0 h"); das Löschen der Änderung stellt sie
  wieder her. Urlaub an solchen Tagen bleibt wie bisher stehen und kostet keinen
  Urlaubstag. **Bestand:** Kranken- und Fortbildungstage, die schon vor dem
  Update so stehen (z. B. nach einer früheren Änderung, die einen Wochentag frei
  gemacht hat), ändert das Update nicht – ihre Stunden zählen weiter zum
  Überstundenkonto. Erst die nächste Arbeitszeit-Änderung (Anlegen oder
  Löschen), deren Wirkungsbereich den Tag umfasst, setzt sie auf 0, auch wenn
  sie diesen Wochentag gar nicht ändert. Liegt der Tag in der Vergangenheit,
  sinkt dabei das Überstundenkonto um diese Stunden, und die Auswirkung zeigt
  die Änderung als **Verkürzung** (rückwirkend nur mit Grund, Begründung und
  Bestätigung, in ein abgeschlossenes Jahr gesperrt); „Ab heute" lässt solche
  vergangenen Tage unverändert. **Ausnahme:** Abwesenheiten, die vor dem Update
  auf 1.10.0 gebucht wurden (über einen Änderungsantrag: vor dem Update auf
  1.16.0), passt eine Arbeitszeit-Änderung nie an, weder beim Freimachen des
  Wochentags noch später – ein solcher Kranken- oder Fortbildungstag an einem
  Wochentag ohne Soll zählt weiter zum Überstundenkonto. Bei Bedarf die
  Abwesenheit an diesem Tag von Hand löschen (an einem Tag ohne Soll zählt sie
  ohnehin nicht als Abwesenheitstag).
- **Docker: Backup einer älteren Version einspielen** (`restore.sh`, Update-Weg
  im Docker-Paket, `update-pg-major.sh`): Das abschließende
  `docker compose up -d backend` startete das schon laufende Backend nicht neu.
  Die Migrationen liefen deshalb nicht, und das Backend arbeitete gegen das
  Schema des Backups – bei einem Update auf 1.20.0 auf diesem Weg wäre jede
  Anmeldung mit HTTP 500 gescheitert, während `/api/health` „healthy" meldet. Hatte
  die neuere Version seither eine Tabelle angelegt (Sprung über mehrere
  Versionen, PostgreSQL-Umstieg von 1.9.x), brach das Einspielen sogar ab.
  `restore.sh` hält das Backend jetzt an, legt die Datenbank frisch an, spielt
  das Backup ein, startet das Backend wieder, wartet, bis es bereit ist, und
  zeigt die Hinweise der Migrationen an (`BACKUP.md`, `UPDATE.md`).
- **Linux/macOS: Backup einspielen** mit dem neuen Befehl
  `praxiszeit-server.py restore <datei>` bei angehaltenem Dienst (Windows wie
  bisher `restore-backup.bat`). Die Anleitung leitete das Backup bisher bei
  laufendem Dienst durch `psql`: der Dienst arbeitete danach gegen das Schema
  des Backups (nach dem Update auf 1.20.0: Anmeldung mit HTTP 500 bis zum
  nächsten Neustart), ein Backup von 1.18 oder älter brach an später
  hinzugekommenen Tabellen ab, und `psql` meldete trotz Fehlern Erfolg. `restore`
  spielt das Backup erst in eine Zwischendatenbank ein und ersetzt die bisherige
  Datenbank nur, wenn das gelungen ist und das Backup nicht von einer neueren
  Version stammt; der anschließende Dienststart migriert. Auch für den Rollback:
  Backup mit der installierten Version einspielen, den Ordner `app/` beiseitelegen
  und dann die alte Version installieren. Der Installer ersetzt `app/` nicht, er
  kopiert nur darüber (Windows-Update-Wizard ebenso); ohne diesen Schritt fand die
  alte Version die Migrationen der neueren und wandte sie beim Start erneut an
  (1.20.0 → 1.19.x: `073` erneut, danach startete 1.19.x nicht mehr). `restore` nennt den
  Schritt, wenn das Backup älter ist als die Installation (`BACKUP.md`,
  `UPDATE.md`, `INSTALL-NATIVE.md`). README,
  Einrichtungsanleitung und die In-App-Hilfe nennen für Docker `restore.sh`
  statt des alten `psql`-Wegs bzw. eines „idempotenten" Restores.
- **Windows: `restore-backup.bat` meldet keinen Erfolg mehr für ein kaputtes
  Backup.** Ein abgeschnittenes Backup (Kopie von NAS oder USB abgebrochen)
  wurde eingespielt, soweit es reichte, Fehler beim Einspielen wurden
  übergangen, und am Ende startete das Script den Dienst und meldete
  „Restore abgeschlossen!“ – auf einer halben Datenbank. Die bisherige
  Datenbank wurde zudem nie ersetzt, sondern überschrieben. Jetzt prüft das
  Script das Backup vor jeder Änderung, spielt es in eine Zwischendatenbank
  ein und ersetzt die bisherige erst danach; bei einem Fehler bleibt sie
  unverändert und der Dienst aus. Ein Backup einer neueren PraxisZeit-Version
  lehnt es wie `restore` vor dem Tausch ab, statt die Datenbank zu ersetzen
  und am Dienststart zu scheitern (`BACKUP.md`, `setup-windows.md`).

### 🔧 Technik
- `deploy.sh` und die Update-Anleitung im Docker-Paket ziehen die Basis-Images
  beim Bauen neu (Debian/Alpine-Sicherheitsupdates); der Rollback startet die
  vorherigen Images, statt neu zu bauen (#491).
- Prometheus 3.12.0 → 3.13.4 (LTS) (#491).
- macOS-Build prüft die Mach-O-Abhängigkeiten aller ausgelieferten Bibliotheken
  (#482).
- Ungültige Kennungen in Anfragen werden zusätzlich als Warnung protokolliert
  (#491).
- Expliziter Mandantenfilter (F-026) zusätzlich zur Zeilensicherheit der
  Datenbank in den §6/§11-Berichten, der §5-Ruhezeitprüfung, dem
  Art.-20-Datenexport und den übrigen Abfragen der Saldo-, Jahres- und
  Urlaubsberechnung (externes Zweitreview).
- Ein unbekannter und ein fremder Zeiteintrag antworten mit demselben Text
  („Zeiteintrag nicht gefunden"); die Antwort verrät nicht mehr, ob es den
  Eintrag gibt.

### 📖 Dokumentation
- Handbücher, Kurzanleitungen, In-App-Hilfe, Schnellstart, Berechnungs-Doku und
  Glossar beschreiben Arbeitszeit-Blöcke, Kappung, Rückwirkung, Schutzpaket,
  Anerkennen und „Anrechnung beantragen" – mit Hinweisen zur Vergütung
  (§ 611a, § 612 BGB; MiLoG) und zur Mitbestimmung (§ 87 BetrVG).
- Installations-, Update- und Backup-Anleitungen trennen Linux und macOS
  (Dienstkonto `_praxiszeit`); der Passwort-Reset unter Windows steht nach dem
  ersten Login (#491).
- Neues Prüfskript `scripts/check-doc-sync.sh` hält die fünf Doku-Flächen
  zusammen (Teil von `scripts/local-ci.sh`).

## [1.19.3] - 2026-10-06

Patch-Release. Update aus jeder 1.19.x ohne Zwischenschritte. **Enthält eine
Datenbank-Migration** (`072_cr_sunday_reason`, ein neues Feld an den
Änderungsanträgen); sie läuft beim ersten Start automatisch, bestehende Daten
bleiben unverändert.

### 🔒 Schutz vor Aussperrung (#489)
- **Das letzte aktive Admin-Konto lässt sich weder deaktivieren noch zur
  Mitarbeiterin herabstufen.** Anlass war eine Praxis, die nicht mehr in ihre
  Verwaltung kam: Das Admin-Konto war deaktiviert, und die Anmeldung meldete das
  (aus Datenschutzgründen bewusst) wie ein falsches Passwort.
- **Konto-Vorgänge werden protokolliert und angezeigt.** Wer wann ein Konto
  deaktiviert, reaktiviert, die Rolle gewechselt oder ein fremdes Passwort
  gesetzt hat, steht jetzt im Änderungsprotokoll unter „Konto-Vorgänge" —
  zusammen mit den Notfall-Vorgängen über die Kommandozeile. Bisher war nur zu
  sehen, *dass* ein Konto deaktiviert war.
- **`reset-admin-password --reactivate`** holt ein deaktiviertes Konto über die
  Kommandozeile auf dem Server zurück (protokolliert). Der Benutzername wird wie
  bei der Anmeldung ohne Groß-/Kleinschreibung erkannt; unter `sudo` steht im
  Protokoll die ausführende Person, nicht das Dienstkonto.

### ✨ Verbesserungen
- **§10-Ausnahmegrund auf allen Wegen** (#485). Seit 1.19.2 lassen sich im
  Monatsjournal Einträge an Sonn- und Feiertagen anlegen; der Ausnahmegrund nach
  § 10 ArbZG kam dabei nie am Eintrag an. Jetzt fragt das Journal an Sonn- und
  Feiertagen danach — beim Direkteintrag ebenso wie im Antrag —, Admin-Eintragen
  und -Bearbeiten speichern ihn, Anträge (auch Pausen-Ausnahme-Anträge) tragen
  ihn bis zur Genehmigung mit. Er erscheint unter der Uhrzeit und in den Exporten.
- **Sammel-Genehmigung zeigt Hinweise** (#486). Wer mehrere Änderungsanträge auf
  einmal genehmigt, sieht jetzt dieselben Hinweise wie bei der Einzel-Genehmigung
  (Kappung, Wochen- und Nachtarbeitszeit, Kind-krank-Kontingent), jeweils mit
  dem Namen der Person.

### 🐞 Korrekturen
- **Arbeitszeit-Fenster an Feiertagen** (#484). Ein Feiertag auf einem Werktag
  bekam das Fenster seines Wochentags: ein Notdienst am Ostermontag wurde
  gekappt, derselbe Dienst am Sonntag nicht. Feiertage und als „frei"
  eingestellte Sondertage haben jetzt — wie das Wochenende — kein Fenster.
  Einträge, die vor dem Update gekappt wurden, bleiben so gespeichert; einmal
  in der Verwaltung (Admin-Dashboard oder Monatsjournal) öffnen und unverändert
  speichern rechnet sie mit der tatsächlich gestempelten Zeit neu.
- **Rohstempel im Monatsjournal.** Die Zeile „gestempelt 07:37 · angerechnet ab
  07:45" erschien im Journal nie, weil die Antwort die Rohstempel nicht mitlieferte.
- **Antrags-Genehmigung bewahrt den Rohstempel.** Ein Änderungsantrag, der nur
  Pause oder Ausnahmegrund korrigierte, löschte bei der Genehmigung den
  ursprünglich gestempelten Wert (§ 16 ArbZG-Nachweis, Grundlage der Ruhezeitprüfung).
- **Ungültige Kennung in einer Anfrage** führte zu „Internal Server Error" und
  einem Eintrag im Fehler-Monitoring (#483); jetzt eine verständliche Ablehnung.
- **Admin-Handbuch: Passwort-Reset** (#488). Der genannte Befehl funktionierte
  auf keiner Installation; jetzt stehen die vollständigen Befehle für Linux und
  Windows da. Weitere Handbuch-Angaben an den Programmstand angeglichen
  (Änderungsprotokoll, Deaktivieren).

### 🔧 Technik
- Grafana 13.0.4 → 13.0.10 (elf Sicherheitskorrekturen; Teil des Docker-Pakets).
- source-map-js 1.2.1 → 1.2.2 (nur Bauwerkzeuge).
- Sperrlogik für den Admin-Schutz folgt der projektweiten Regel für
  Benutzerzeilen (keine neuen Deadlock-Kanten).

## [1.19.2] - 2026-10-03

Patch-Release. Update aus jeder 1.19.x ohne Zwischenschritte; **keine neue
Migration** (head bleibt `071_security_events`).

### ✨ Verbesserungen
- **Der Urlaubscountdown zählt auch bis zur nächsten Praxisschließung** (#476,
  Wunsch aus der Praxis). Seit Betriebsferien bei aufgebrauchtem Urlaub als
  Überstundenausgleich gebucht werden können, blieb die Kachel dann leer. Jetzt
  zeigt sie „Noch X Tage bis zur Praxisschließung" mit Namen und Zeitraum —
  egal, ob die Schließtage als Urlaub, Überstundenausgleich oder bezahlte
  Freistellung gebucht sind. Liegt ein eigener Urlaub früher, zeigt sie diesen.
  Maßgeblich sind die für die Person gebuchten Tage: Wer nicht teilnimmt, sieht
  keinen Countdown; wer mitten in der Schließung ein- oder austritt, sieht nur
  seinen Teil.

### 🐞 Korrekturen
- **Monatsjournal: Feiertage bei fester Monatsarbeitszeit ohne Zahlen**
  (aus dem Bug-Tracker). Die Gutschrift stimmte in der Monatssumme, die
  Tageszeile blendete an Feiertagen aber alle Werte aus. Jetzt stehen dort die
  geplanten Stunden unter „Geplant" und „Ist", wie bei einem Urlaubstag.
- **Monatsjournal: Arbeit an Wochenende und Feiertag erschien nur in der
  Monatssumme** (#477, gemeldet auch in #479). Die Tageszeile zeigt jetzt Ist,
  Saldo, Von–Bis und Pause solcher Einträge und beschriftet sie als
  „Arbeitszeit".
- **Monatsjournal: an Wochenend- und Feiertagen ließ sich nichts eintragen**
  (#479, KV-Dienst am Sonntag). Die Zeile hatte dort keinen Knopf zum Anlegen
  oder Bearbeiten — weder für Admins noch für Mitarbeitende. Jetzt legen Admins
  den Eintrag direkt an, Mitarbeitende stellen über das „+" einen Antrag.
  Abwesenheiten bucht der Admin-Direktweg an solchen Tagen weiterhin nicht; das
  Journal bietet dort nur Arbeitszeit an und lehnt das Ändern einer bestehenden
  Wochenend-Abwesenheit ab, bevor etwas gelöscht wird.
- **Monatsjournal: Bearbeiten eines Zeiteintrags an einem Tag mit zusätzlicher
  Abwesenheit** (z. B. halber Urlaubstag) legte den Eintrag doppelt an und
  löschte die Abwesenheit. Jetzt wird nur der Zeiteintrag geändert.
- **Monatsjournal: Lösch-Antrag** einer Mitarbeiterin bezog sich bei mehreren
  Einträgen am Tag immer auf den ersten statt auf den bearbeiteten.

### 📖 Dokumentation
- Mitarbeiter-Handbuch und In-App-Hilfe beschreiben die Countdown-Kachel.
- `UPDATE.md`: Das native Update beginnt jetzt mit einem frischen
  Datenbank-Dump statt nur mit dem Verweis auf das nächtliche Backup.
- Neu: `docs/WINDOWS-EMULATOR-TEST.md` (Windows-Test im Emulator).

### 🔒 Abhängigkeiten
- **PostgreSQL 18.4 → 18.6** in den nativen Paketen (Linux, macOS, Windows-
  Neuinstallation). 18.6 schließt rund 30 CVEs. PraxisZeit nutzt keine der
  Funktionen, die nach dem Update Nacharbeit verlangen (GIN-Indizes, pgcrypto,
  logische Replikation, btree_gist/ltree). Kein Dump/Restore nötig. Eine bei
  einem Windows-Update weiterverwendete PostgreSQL-Installation aktualisiert
  der Installer nicht. **Docker:** vor dem Start `docker compose pull db`
  ausführen — `up` allein nimmt das bereits vorhandene, ältere Image
  (`UPDATE.md`, Paket-README und `deploy.sh` enthalten den Schritt jetzt).
- **Gebündeltes Python:** CPython 3.13.15 → **3.13.16** (python-build-standalone
  20261001; u. a. SSLContext-Use-after-free behoben) mit **OpenSSL 3.5.9**
  (vorher 3.5.8), expat 2.8.5, xz 5.8.4.
- **PyJWT 2.13 → 2.15** (13 Advisories, u. a. Algorithmus-Verwechslung und
  JWKS-Abruf). PraxisZeit prüft Tokens mit genau einem festen Algorithmus
  (HS256 bzw. EdDSA für die Lizenz) und ohne JWKS — die Lücken waren hier
  nicht ausnutzbar; aktualisiert wird trotzdem.
- **axios 1.19 → 1.20** im Frontend (mehrere Advisories zu Prototype-
  Pollution-Gadgets und Header-Injection).
- Docker-Basis-Images: `python:3.12.15-slim-bookworm` (vorher 3.12.13),
  `nginx:1.31.6-alpine` (vorher 1.31.3).
- Nur Entwicklung/Werkzeug: vitest/@vitest/mocker 4.1.11
  (GHSA-82fw-gwwq-j7x9), undici 7.30, brace-expansion 5.0.12, js-yaml 5.4.2,
  fast-uri 4.2.1; im Handbuch-Werkzeug puppeteer 25.12 (beseitigt
  extract-zip, basic-ftp, proxy-agent, ip-address und js-yaml ganz).
- Build: Die Download-Ablage für PostgreSQL und Python trägt jetzt die Version
  im Dateinamen — ein Neubau mit `--skip-download` kann nach einem
  Versionssprung kein altes Paket mehr still mitliefern.

## [1.19.1] - 2026-09-05

Patch-Release. Update aus jeder 1.19.x ohne Zwischenschritte; **keine neue
Migration** (head bleibt `071_security_events`).

### 🐞 Korrekturen
- **Die Kappung auf das Arbeitszeit-Fenster passierte stumm** (aus dem
  Bug-Tracker). Wer 07:37 eintrug, bekam bei hinterlegten Soll-Zeiten 07:45
  gespeichert und erfuhr es nicht — bei einer Zeiterfassung ist die unbemerkte
  Änderung fremder Arbeitszeit das eigentliche Problem, nicht die Kappung.
  Jetzt erscheint beim Speichern ein Hinweis mit den konkreten Zeiten („Beginn
  07:00 → 07:45; Puffer 15 Minuten"), an allen Wegen: Ausstempeln, manuelles
  Anlegen und Bearbeiten in beiden Rollen, Genehmigung eines Änderungsantrags
  und Excel-Import. Der Eintrag wird trotzdem gespeichert; der Hinweis
  blockiert nichts. Eine Rundung auf Viertelstunden gibt es nach wie vor
  nirgends — bei einem Soll-Beginn zur vollen Stunde landet jede zu frühe
  Eingabe auf `hh:45`, was danach aussieht.
- **Der Rohstempel ist jetzt auch im Admin-Dashboard sichtbar** („gestempelt
  07:37 · angerechnet ab 07:45"). Er stand bisher nur im Monatsjournal und in
  der Zeiterfassung — ausgerechnet nicht auf der Fläche, auf der die Meldung
  entstanden ist.
- **Erneutes Speichern eines gekappten Eintrags löschte den Rohstempel.** Das
  Bearbeiten-Formular füllt sich mit der angerechneten Zeit; wer nur Notiz oder
  Pause korrigierte, schickte sie unverändert mit, und die Anwendung sah darin
  eine neue Eingabe. Der Nachweis der tatsächlichen Anwesenheit (§ 16 ArbZG)
  und damit die Grundlage der Ruhezeitprüfung (§ 5) war danach weg. Betraf
  beide Bearbeiten-Wege.
- **Der Excel-Import prüfte die Zeiten nur in der Vorschau.** Der Bestätigen-
  Schritt übernahm Zeiten und Rohstempel unverändert aus dem Aufruf; jetzt
  rechnet der Server erneut, wo ein Arbeitszeit-Fenster hinterlegt ist.
- **Ein Eintrag ganz außerhalb des Fensters** meldete „Beginn 05:00 → 05:00"
  und verschwieg die Folge. Jetzt: „… liegt vollständig außerhalb … es werden 0
  Stunden angerechnet."
- **Weiche Warnungen des Admin-Dashboards erreichten niemanden.** Die Antwort
  der Zeiteintrag-Endpunkte wurde nicht ausgewertet — betraf neben der neuen
  Kappungs-Meldung auch die schon länger vorhandenen Hinweise zu
  Tages-/Wochenarbeitszeit und Nachtarbeit. Im Monatsjournal galt dasselbe für
  einen **neuen** Eintrag, während der bearbeitete längst meldete.
- **`ALLOWED_HOSTS` wirkte im Docker-Betrieb nicht.** Die Einstellung stand in
  `.env.example` und in der Sicherheitsdokumentation, wurde dem Container aber
  nie übergeben — der Host-Header-Schutz blieb damit abgeschaltet, unabhängig
  vom Eintrag in der `.env`. Voreinstellung `*` hält Bestandsinstallationen
  unverändert.

### 📦 Dependencies
- Sicherheitsaktualisierungen für `fast-uri`, `browserslist` und `@humanfs/node`
  (Build- und Lint-Kette des Frontends, nicht Teil der ausgelieferten
  Anwendung). `npm audit`: 0 Schwachstellen.

### 📖 Dokumentation
- Admin- und Mitarbeiter-Handbuch (Datei, Download-Spiegel und In-App-Hilfe)
  beschreiben den neuen Hinweis, die Rohstempel-Zeile und das umbenannte
  Vorschau-Label des Excel-Imports („Hinweise" statt „ArbZG-Warnungen", weil
  dort jetzt auch die Kappung erscheint).

## [1.19.0] - 2026-08-29

Minor-Release. Notfall-Zugang bei verlorenem Admin-Passwort (#425), ehrlicher
Dienststatus im nativen Betrieb (#427), Freitext-Anonymisierung nach Art. 17
DSGVO (#440) und die Schichtplan-Darstellung (#443/#450/#452/#453). Zwei
Migrationen (070, 071).

### ✨ Neu
- **Admin-Passwort-Reset auf dem Server (#425).** Ist kein Administrator-Konto
  mehr erreichbar, setzt `praxiszeit-server.py reset-admin-password` (nativ)
  bzw. `python -m app.cli.reset_admin_password` (Docker) das Passwort direkt in
  der Datenbank neu — ohne Anmeldung, mit denselben Passwortregeln wie die
  Anwendung, und invalidiert alle Sitzungen des Kontos (`token_version`).
  `--disable-2fa` schaltet im selben Zug den zweiten Faktor ab, `--username`
  wählt ein anderes Konto. Jeder Vorgang landet in `security_events` (Zeitpunkt,
  Konto, auslösendes OS-Konto) — Nachweispflicht nach Art. 5 Abs. 2 DSGVO.
- **Schichtplan freigeben, drucken und lesbar darstellen (#443, #450).**
  Neuer Plan-Schalter „Für Mitarbeitende sichtbar" macht einen Plan unabhängig
  vom Aktiv-Datums-Fenster sichtbar (auch vor Beginn und nach Ablauf; eine Kopie
  erbt die Freigabe nicht). Neues Feld **Hinweis** je Einteilung (500 Zeichen,
  Darstellung mit vorangestelltem `»`) — im Raster, im PDF und auf der
  Dashboard-Kachel (#453). PDF-Aushang im Querformat (Arbeitsplatz × Wochentag),
  auch für Mitarbeitende; nicht geltende Pläne tragen den Vermerk „Vorschau —
  gilt derzeit nicht" bzw. „Nicht mehr gültig". Standort einheitlich in der
  Kopfzeile, bei gemischten Standorten hinter dem Arbeitsplatznamen (#452).
  „Auf Wochentage kopieren" nimmt den Hinweis mit.
- **Jahresende-Überstundenprojektion je Mandant abschaltbar (#430).** Zwei
  getrennte Settings (`SHOW_YEAR_END_OVERTIME_EMPLOYEE_DASHBOARD` /
  `..._ADMIN_DASHBOARD`, Default `True`) blenden die Projektion im
  Mitarbeiter- bzw. Admin-Dashboard aus; ist sie aus, wird
  `future_freizeitausgleich_impact` gar nicht erst aufgerufen. Reine
  Anzeige-Gates — das Überstundenkonto rechnet unverändert weiter.

### 🐞 Korrekturen
- **Dienststatus meldete `active` bei totem Backend (#427).** Die
  Gesundheitsprüfung akzeptierte jede Antwort auf dem Port — bei belegtem Port
  also die eines fremden Prozesses. Jetzt entscheidet der eigene Prozess, ein
  belegter Port wird vorab im Klartext gemeldet, und nach wiederholten
  Abstürzen endet der Dienst ehrlich in `failed`.
- **Monatsjournal widersprach der Monatssumme im festen Monats-Soll-Modus
  (#463).** Die Tageszeilen tragen dort die geplante Anwesenheit
  (`_fixed_planned_hours`), kein Tages-Soll — ein solches gibt es im flachen
  Monats-Soll nicht. Bezahlte Fehltage (Feiertag + `_FIXED_PAID_CREDIT_TYPES`)
  schreiben die geplanten Stunden jetzt auch in der Tageszeile dem Ist gut,
  dieselbe Menge wie `fixed_month_credit`. Die Antwort trägt
  `use_fixed_monthly_target`, damit die Oberfläche die Spalte als „Geplant"
  beschriften und den bedeutungslosen Tages-Saldo ausblenden kann; verbindlich
  bleibt `monthly_summary`.
- **Schichtplanung: Release-Nachzug (#461).** PDF-Ausdruck mit
  nicht-lateinischen Plannamen, Reihenfolge der Arbeitsplätze im Aushang,
  Entwürfe erschienen fälschlich als freigegeben.
- **Betriebsferien-Zuordnung neuer Mitarbeitender chronologisch aufteilen
  (#448).** Trat jemand mitten in eine Schließung ein, wurden die Schließtage
  nicht am Eintrittsdatum getrennt.
- **`tenants.slug` blieb bei der Mandanten-Anonymisierung stehen (#435).**

### 🔒 Security / DSGVO
- **Freitexte überstehen die Art.-17-Löschung nicht mehr (#440).**
  Begründungen von Änderungs- und Urlaubsanträgen, Notizen und
  Ablehnungsgründe werden geleert; die Vorgänge selbst bleiben nachweisbar.
- Eingebetteter Interpreter aller nativen Pakete auf **CPython 3.13.15 /
  OpenSSL 3.5.8** (vorher 3.13.13 / 3.5.6).

### ⚡ Performance
- Vertrags-Snapshot je Mitarbeitendem einmal laden statt pro Tag (#449).

### 📖 Dokumentation
- Admin-Handbuch: neuer Abschnitt „Admin-Passwort verloren", Journal im
  Fixmodus, Projektions-Schalter, Schichtplan-Freigabe/Hinweis/PDF.
- Mitarbeiter-Handbuch: Schichtplan-Sichtbarkeit und Vorschau-Auswahl,
  abschaltbare Jahresende-Zeile. Cheat-Sheets und In-App-Hilfe synchron.
- `docs/SCHICHTPLANUNG.md`, `INSTALLATION.md`, `NATIVE-BETRIEB.md`,
  `setup-windows.md` nachgezogen.

### 🗄️ Migration
- `070` — Schichtplan: `visible_to_employees` (Plan) + `note` (Einteilung)
- `071` — `security_events` (Nachweis serverseitiger Eingriffe, Art. 5 Abs. 2 DSGVO)

### Tests
Backend 2187, Frontend 371, E2E 147, nativer Lebenszyklus 68, Postgres-only 44.
Installation + echter Login auf Windows 11 (Emulator, PostgreSQL 18.4), Linux
nativ, Docker sowie als Update einer Bestandsinstallation in beiden Varianten.
`validate-release` auf fünf Distributionen.

## [1.18.2] - 2026-08-12

Patch-Release. Update aus jeder 1.18.x ohne Zwischenschritte; **keine neue
Migration** (head bleibt `069_weekly_hours_precision`).

### 🐞 Korrekturen
- **Betriebsferien-Neuspeichern löschte Schließtage mit gebuchter Arbeitszeit
  ersatzlos.** Bei aktivem „Betriebsferien über Urlaub hinaus als
  Überstundenabbau" genügte ein Umbenennen der Schließung, damit ein Urlaubstag
  verschwand, an dem nachträglich Arbeitszeit erfasst worden war — das
  Protokoll behauptete dabei, die Tage würden neu gebucht.
- **Datumskorrektur eines Zeiteintrags** kappte die bereits gekappte Zeit ein
  zweites Mal und überschrieb den Rohstempel. Der Rohstempel ist der Nachweis
  der tatsächlichen Anwesenheit (§ 16 ArbZG) und die Grundlage der
  Ruhezeitprüfung (§ 5) — ein echter Verstoß wäre dadurch unentdeckt geblieben.
- **Halbtags-Urlaubsantrag ließ sich nachträglich zu einem Zeitraum umbauen**
  und wurde dann an jedem Werktag als halber Tag gebucht: fünf freie Tage
  kosteten 2,5 Urlaubstage, und an jedem Tag blieb ein halbes Tagessoll offen.
- **Betriebsferien akzeptierten beliebig lange Zeiträume.** Ein Zahlendreher im
  Jahr hätte in einem Vorgang die rückwirkende Zeiterfassung der ganzen Praxis
  gelöscht. Jetzt wie beim Urlaubsantrag auf ein Jahr begrenzt.
- **ODS-Export** ließ am Wochenende die Bemerkung der Mitarbeitenden weg,
  sobald ein § 10-Ausnahmegrund erfasst war; Excel und PDF zeigten beides.
- **Farbauswahl in der Benutzerverwaltung** überdeckte Beschriftung und
  Hilfetext (aus dem Bug-Tracker).
- **Wochenstunden beim Anlegen** nehmen jetzt Viertelstunden an — der
  Bearbeiten-Dialog konnte das längst (aus dem Bug-Tracker).

### 📦 Dependencies
- Sicherheitsaktualisierungen für undici, js-yaml, fast-uri, ip-address,
  brace-expansion und nanoid (Build-/Test-Abhängigkeiten, nicht Teil der
  ausgelieferten Anwendung). `npm audit`: 0 Schwachstellen.

### 📖 Dokumentation
- `INSTALLATION.md` weist auf `COOKIE_SECURE=false` für den HTTP-Betrieb hin —
  ohne den Eintrag landet man nach jedem Neuladen wieder auf der Anmeldeseite.
- Admin-Handbuch beschreibt die Wochenstunden-Eingabe korrekt in
  Viertelstunden (Datei und In-App-Hilfe).

### Tests
Backend 2051, Postgres-Integration 44 (RLS, Nebenläufigkeit, Art.-17-Löschung),
Frontend 323, `validate-release` auf 5 Distributionen, Docker- und
Native-Update mit inhaltsgleicher Datenbank über alle 26 Tabellen, Windows 11
im Emulator (Installation, Anmeldung, Dienst-Neustart, Rechte-Härtung).

## [1.18.1] - 2026-08-03

Patch-Release. **Keine neue Migration** — Schema bleibt auf `069`.

### 🐞 Korrekturen
- **Betriebsferien: Schließtage wurden fälschlich als Freizeitausgleich
  gebucht.** Wurde ein Eintrittsdatum nachträglich vorgezogen (Datenkorrektur,
  Wiedereinstellung, nachgetragener Eintritt), zehrten die davor liegenden
  Schließtage das Urlaubsbudget auf, und die echten Schließtage landeten auf
  dem Überstundenkonto — gemessen 40 Stunden zulasten des Kontos, während die
  Urlaubsübersicht daneben fünf Resturlaubstage meldete; die ungenutzten Tage
  gingen anschließend in den Jahresübertrag. Laufende Jahre korrigieren sich
  mit dem Update von selbst, bereits abgeschlossene nicht (Übertrag von Hand
  prüfen).
- **Urlaubsverbrauch respektiert das Beschäftigungsfenster (#193).**
  Urlaubstage vor `first_work_day` oder nach `last_work_day` zählen nicht mehr
  als Verbrauch — zuvor kürzte die Funktion nur das Budget anteilig, zählte
  aber jede gebuchte Zeile mit (Resturlaub 10 statt 15). Der Resturlaub ist die
  Grundlage der Urlaubsabgeltung (§ 7 Abs. 4 BUrlG).
- **Rückrechnung wandte den Sondertagsfaktor doppelt an.** Sie schrieb den
  gewichteten statt des ungewichteten Tagessolls in `Absence.hours`; seit
  `credit_day_weight` auf der Leseseite zählte der Faktor damit zweimal — ein
  als halber Feiertag konfigurierter 24.12. mit Krankmeldung stand mit 2,00 h
  Soll gegen 1,00 h Gutschrift. Verschärfend wich der gespeicherte Wert am
  Sondertag dadurch immer vom neu berechneten ab: die Rückrechnung war an
  diesen Tagen nicht idempotent.

### 🔒 Security / DSGVO
- **Anonymisierung ließ den Klarnamen im Änderungsprotokoll stehen.** Beide
  Wege — einzelne Mitarbeitende wie ganzer Mandant — schrubbten die Stammdaten,
  nicht aber E-Mail-Adresse und Benutzername in den Freitext-Notizen des
  Protokolls. Die Manipulationssicherung des Protokolls bleibt intakt.

### 🐞 Bedienung
- **Nur-Lese-Betrieb wurde nicht erklärt.** Bei ungültiger Lizenzsignatur,
  abgelaufener Demo oder unlesbarem Demo-Datum sperrte die Anwendung jedes
  Speichern mit einer 403-Meldung, ohne dass die Oberfläche den Grund nennen
  konnte.

### 📖 Dokumentation
- Berechnungsdoku, Handbücher und In-App-Hilfe auf den tatsächlichen Stand
  gezogen — inklusive der Einschränkung, dass sich abgeschlossene Jahre nicht
  von selbst korrigieren.

### Tests
Backend 2047 lokal / 2096 in der CI, Postgres 44, Frontend 320, E2E 145,
5/5 Linux-Distributionen (PostgreSQL 18.4), Docker lokal + `.131` nativ (HTTPS)
+ `.131` Docker aus dem Paket (Daten byte-identisch, echter Login),
Windows 11 Neuinstallation.

## [1.18.0] - 2026-07-31

Minor-Release. Wochenstunden mit Wirkungsdatum jetzt auch für individuelle
Tagespläne (#431) — samt Vorschau, Revisionssicherheit und Ausweisung in
Berichten. Drei Migrationen (067, 068, 069).

### ✨ Neu
- **Stundenhistorie für individuelle Tagespläne (#431).** Mitarbeitende mit
  Tagesplan hatten bisher keinen Stundenverlauf: der Button fehlte im Formular,
  der Endpunkt lehnte sie ab. Jede Vertragsänderung verschob damit still das
  Soll bereits abgeschlossener Monate — ohne Protokoll, ohne Rückrechnung der
  gebuchten Abwesenheits-Stunden, ohne Warnung bei abgeschlossenen Jahren.
- **Dialog „Wochenstunden & Tagesplan"** für alle Mitarbeitenden, umschaltbar
  zwischen gleichmäßigen Wochenstunden und Tagesplan (Mo–Fr einzeln,
  Viertelstunden) — immer mit Wirkungsdatum.
- **Vorschau vor dem Speichern:** Tagessoll je Wochentag (alt → neu),
  betroffene Abwesenheiten sowie Überstundensaldo und Urlaubstage
  vorher/nachher. Rückwirkende Änderungen und solche, die gebuchte Zeilen
  umschreiben, müssen ausdrücklich bestätigt werden.
- **Wochenstunden, Tagesstunden, Modus und Arbeitstage sind im
  Bearbeiten-Formular nur noch Anzeige** — geändert wird ausschließlich über
  den Dialog. `PUT /api/admin/users/{id}` lehnt diese Felder mit 400 ab.
- **Berichte und Exporte weisen einen Tagesplan-Wechsel aus**
  („ab 01.03.2026: Mo 8,0 / Di 5,0 / Mi 4,0 = 17,0 h/Woche", bei reinem
  Arbeitstage-Wechsel „ab 16.03.2026: 40,0 Std/Woche auf 4 Arbeitstage").
- **Revisionssicherheit:** der beim Buchen gesetzte Stundenwert einer
  Abwesenheit bleibt erhalten, und jede von einer Stundenänderung nachgezogene
  Abwesenheit wird einzeln protokolliert (Datum, alt, neu, Auslöser). Das
  Änderungsprotokoll zeigt diese Angaben jetzt auch an — bisher blieb der
  Notiztext dort unsichtbar. Stundenhistorie zusätzlich im DSGVO-Export und im
  §16-Notfall-Export des Superadmins.

### 🐞 Korrekturen
- **Phantom-Saldo** bei einer Abwesenheit auf einem Tag mit erfasster
  Arbeitszeit (volles Tagessoll *und* die gearbeiteten Stunden im Ist).
- **§16-Datei-Exporte ignorierten in den Tageszeilen das
  Beschäftigungsfenster** — im Eintrittsmonat widersprachen sich Detail- und
  Summenzeile desselben Blatts. Die Summenzeilen ziehen ihre Ist-Zahl jetzt
  direkt aus `get_monthly_actual`.
- **`users.weekly_hours` auf `Numeric(4,2)`** — der Resync rundete still.
- **Nativer Betrieb verwarf die Ausgabe der Migrationen bei Erfolg**; dort
  benennen Migrationen Konten, die von Hand nachzuziehen sind.

### 🔒 Security / DSGVO
- Zugriffsvermerk für das Änderungsprotokoll (Art. 5 Abs. 2 DSGVO).

### 🗄️ Migration
- `067` — Tagesplan in der Vertragshistorie (+ Backfill `weekly_hours`)
- `068` — Abwesenheits-Rohwert (revisionssichere Stunden)
- `069` — `weekly_hours`-Präzision

> **Beim Update die Migrations-Ausgabe lesen:** bei Mitarbeitenden, deren
> hinterlegte Tagesstunden zusammen mehr als 60 Stunden pro Woche ergeben,
> lässt die Migration den Vertragswert bewusst unverändert und benennt das
> Konto.

## [1.17.0] - 2026-07-26

Minor-Release. **Keine neue Migration** (Stand bleibt `066`).

### ✨ Neu
- **Wochenstunden werden ausschließlich über den Dialog mit Wirkungsdatum
  geändert (#423).** `PUT /api/admin/users/{id}` weist `weekly_hours` mit 400
  ab.

### 🐞 Korrekturen
- **Rückrechnung der Wochenstunden greift jetzt vollständig (#415).** Sie zog
  die gespeicherten Stunden bereits gebuchter Abwesenheiten nur bis heute nach
  — und lief überhaupt nur bei einem Wirkungsdatum in der Vergangenheit.
  Beides war zu eng: Urlaub, Betriebsferien und Fortbildungen werden
  regelmäßig im Voraus gebucht (bei Krankheit und Fortbildung ergab das einen
  falschen Saldo, bei Urlaub einen widersprüchlichen §16-Nachweis), und der
  Regelfall des Dialogs ist ein Datum in der Zukunft. Urlaubs**tage** bleiben
  unberührt (Tagesprinzip), ebenso Freizeitausgleich und Mitarbeitende ohne
  Stundenzählung.
- **Update der nativen Installation repariert (#421).** Unter macOS wurde beim
  Update der Dienst weder gestoppt noch neu geladen — das Update meldete
  Erfolg, die alte Version lief weiter. Brach ein Update ab, blieb der Dienst
  dauerhaft gestoppt. Der Port aus der bestehenden Konfiguration wurde
  ungeprüft übernommen. Die Abschlussprüfung verwarf ihr Ergebnis:
  „erfolgreich installiert" erschien auch bei nicht ansprechbarem Dienst.
- **Ungespeicherte Eingaben im Benutzerformular** gingen bei
  Hintergrund-Aktualisierungen verloren. Der Warnhinweis erschien nur bei
  Datum in der Vergangenheit, obwohl ein zukünftiges Datum genauso bereits
  gebuchte Abwesenheiten trifft. Dazu: sichtbare Begründung, wenn die Vorschau
  blockiert oder scheitert.

### 📦 Dependencies
- Drei Schwachstellen hoher Einstufung in Frontend-Abhängigkeiten geschlossen
  (js-yaml, fast-uri, postcss).

### Tests
Backend 1524, Frontend 245, 5/5 Linux-Distributionen, Docker-Update
1.16.0 → 1.17.0 (Daten unverändert), Docker-Neuinstallation, natives Update
und native Erstinstallation, Windows-Installation in der VM (PostgreSQL 18.4).

## [1.16.0] - 2026-07-25

Minor-Release. Zwei nutzersichtbare Features, vier Security-Fixes und 21
Korrekturen aus dem Release-Review. **Keine Migration** — das Update ist ein
reiner Programm-Austausch.

### ✨ Neu
- **Voraussichtlicher Überstundensaldo zum Jahresende (#402).** Zeigt den
  aktuellen Saldo abzüglich des bereits gebuchten künftigen
  Freizeitausgleichs, im Mitarbeiter-Dashboard und in der Admin-Übersicht.
- **Stundenänderungen in Monats- und Jahresberichten (#415).** Wechselt die
  Wochenstundenzahl mitten im Berichtszeitraum, weisen die Berichte den zu
  Zeitraumsbeginn gültigen Wert aus und nennen die Änderung daneben
  („ab 15.03.2026: 20,0 Std/Woche") — im Admin-Dashboard ebenso wie in Excel,
  ODS und PDF. Die Jahresübersicht bekommt dafür eine zusätzliche Spalte am
  Ende, bestehende Spaltenpositionen bleiben unverändert.

### 🔒 Security / DSGVO
- **2FA-Einrichtung verlangt jetzt das aktuelle Passwort (#416).** Bisher
  konnte jeder mit einer offenen Sitzung den zweiten Faktor austauschen — der
  Authenticator des Kontoinhabers wurde ungültig, der des Angreifers gültig,
  ohne dass das Passwort je bekannt war.
- **`/api/settings` gibt ohne Login keine Lizenznehmer-Identität mehr preis**
  (Praxisname, Mitarbeiterzahl, Ablaufstatus).
- **Impersonation-Token wird beim Logout des Admins ungültig**, die offene
  Sitzung im Nachweis-Log geschlossen.
- **Fehler-Deduplizierung ist tenant-gescoped (#418)** — im
  Mehrmandanten-Betrieb konnte im Fehler-Monitor sonst ein Traceback aus einem
  fremden Mandanten erscheinen.

### 🐞 Korrekturen mit Datenrelevanz
- **Betriebsferien umbenennen konnte Abwesenheiten unwiederbringlich löschen.**
  Bei aktiviertem Überstunden-Split entfernte schon ein reines Speichern die
  Abwesenheiten ausgeschiedener Mitarbeiter, ohne sie neu anzulegen —
  genommener Urlaub verschwand rückwirkend. Beide Löschpfade schreiben jetzt
  zusätzlich einen Nachweis-Eintrag.
- **Datei-Exporte setzten das Tages-Soll bei jeder Abwesenheit auf 0.** Falsch
  bei halben Tagen, bei Krank/Fortbildung und beim Überstundenausgleich: ein
  halber Urlaubstag plus vier gearbeitete Stunden erschien als +4 Überstunden,
  während „Überstunden kumuliert" im selben Dokument etwas anderes sagte.
- **Ausgeschiedene Mitarbeiter fehlten komplett in den §16-Belegen** — obwohl
  das Handbuch anweist, sie auf inaktiv zu setzen statt zu löschen.
- **Eine Stundenänderung mit Wirkungsdatum „heute" verschob still das Soll
  bereits abgeschlossener Monate.**
- **Änderungsantrags-Pfad** buchte halbe Tage falsch, ignorierte Feiertage und
  verdoppelte bei Zeit-Korrekturen die Ist-Gutschrift halbtägiger
  Abwesenheiten.
- **Ein §18-befreiter Admin konnte für eine nicht befreite Mitarbeiterin einen
  12-Stunden-Tag speichern** (Prüfung lief gegen den Admin statt gegen den
  Eintrags-Eigentümer).

### 📖 Dokumentation
- `bash tools/docker/generate-secrets.sh` brach beim dokumentierten Aufruf
  immer ab — behoben. Backup-Cron und Restore-Befehl in der Doku passten nicht
  zusammen. Die In-App-Kurzanleitung behauptete, Betriebsferien kosteten keine
  Urlaubstage; der Standard ist das Gegenteil.

### Tests
Backend 1458, Frontend 217, `validate-release` auf 5 Distros (Ubuntu 22/24,
Debian 12, Rocky 9, Arch), Docker-Upgrade lokal mit echtem Login und
bit-identischen Daten, Windows 11 auf frisch installierter VM
(PostgreSQL 18.4, Health und Login je HTTP 200).

## [1.15.2] - 2026-07-18

Patch-Release. Ein neues, klein umrissenes Feature (#408) + der als Folge nötige
DSGVO-Export-Fix. Eine Migration (066). Kein weiterer Backend-/Berechnungs-Code.

### ✨ Neu
- **Jahresurlaubsanspruch mit Nachkommastelle (#408).** `User.vacation_days` ist
  jetzt dezimal (Migration 066, `Numeric(4,1)`): eine 3-Tage-Teilzeitkraft kann
  z. B. **16,8** Urlaubstage (28×3/5) exakt eingetragen bekommen, statt auf 17
  gerundet zu werden (das erzeugte 0,2 Tage Ungerechtigkeit vs. Kolleg:innen mit
  unterjährigem Eintritt). Eingabefeld akzeptiert 0,1-Schritte. Die Berechnung
  war bereits dezimalfähig (`Decimal`); nur Speicher/Schema/Eingabe blockierten.

### 🐛 Behoben
- **DSGVO-Export lief nach der #408-Umstellung in einen 500-Fehler.** Zwei rohe
  `json.dumps`-Export-Pfade (Art.-15-Selbstauskunft + Admin-Tenant-Export sowie
  Art.-20-Datenübertragbarkeit `/me/export`) schrieben `vacation_days` als
  `Decimal` → „Object of type Decimal is not JSON serializable". Beide casten
  jetzt `float(...)` (wie das benachbarte `weekly_hours`).

## [1.15.1] - 2026-07-15

Patch-Release. Behebt einen Weißbild-Absturz (#382) in der Admin-Dashboard-
Detailansicht und liefert die auf 1.15.0-Stand gebrachte Nutzer-Doku samt
In-App-Hilfe aus. Kein Backend-/Berechnungs-Code geändert, keine Migration,
keine neuen Abhängigkeiten, keine Installer-Änderungen.

### 🐛 Behoben
- **Weißbild „Etwas ist schiefgelaufen" beim Klick auf einen eingestempelten
  Mitarbeiter (#382).** Ein laufender (eingestempelter, noch nicht
  ausgestempelter) Zeiteintrag hat `end_time = null`. Die Zeiteintrags-Tabelle
  der Admin-Dashboard-Detailansicht rief `end_time.substring(…)` ungeguardet
  auf → Render-Absturz (ErrorBoundary) für jeden Mitarbeiter, der gerade
  eingestempelt ist. Neuer null-sicherer Helper `formatClockTime` (offener
  Eintrag → „offen"); der lokale `TimeEntry`-Typ deklariert `end_time` jetzt
  korrekt als nullbar (Compile-Time-Schutznetz gegen erneutes Auftreten).
  Anders als der Teil-Fix in 1.14.1 (#388, der nur den 200-mit-HTML-Body-Fall
  abfing) ist dies ein Render-Crash auf validen Daten.

### 📖 Dokumentation
- **Berechnungsdoku, Handbücher, Cheat-Sheets & In-App-Hilfe auf 1.15.0-Stand.**
  `docs/BERECHNUNGEN.md` deutlich erweitert (Betriebsferien inkl. #314/#394,
  Minijob/MiLoG inkl. festem Monats-Soll, Saldo-Stichtag #313, eigene
  Abwesenheitsgründe/Kind krank, tagebasierte Zählung); Admin-/Mitarbeiter-
  Handbücher + Cheat-Sheets, In-App-Hilfe (`DocViewer` + downloadbarer
  `/help/*.md`-Mirror) synchron nachgezogen. Faktengeprüft gegen den
  Berechnungs-Code.

## [1.15.0] - 2026-07-14

Minor-Release. Neues Minijob-Feature (#377 Baustein 2b) + projektweiter
Multi-Agent-Review-Durchgang (23 Findings ≤ Low gefixt). Eine Migration (065).
Beide Änderungssätze einzeln erschöpfend reviewt, gemergt und als Ganzes erneut
review-geprüft (Merge-Komposition sauber).

### ✨ Neu
- **Minijob-Modus „feste Monatsarbeitszeit" (#377 Baustein 2b).** Opt-in je
  Mitarbeiter (`use_fixed_monthly_target`, Migration 065): das Monats-Soll ist
  fest die vereinbarte Monatsarbeitszeit (`agreed_monthly_hours`) statt der aus
  Wochenstunden × Arbeitstagen schwankenden Summe. Individuelle Tagesstunden
  sind ein reines Anwesenheitsmuster; bezahlte Fehltage (Feiertag/Urlaub/bez.
  Freistellung) auf geplanten Tagen werden dem Konto gutgeschrieben, unbezahlte
  entschuldigte Tage mindern das feste Soll. Weiche `MILOG_MONTHLY_EXCEEDED`-
  Warnung bei Monats-Ist > vereinbarter Zeit. Für alle Nicht-Modus-Mitarbeiter
  byte-identisch (§16-Berechnung unverändert).

### 🐛 Behoben / 🔒 Härtung (Projekt-Review)
- **Doppelklick beim Einstempeln wirklich abgesichert.** Der bisherige
  `SELECT … FOR UPDATE` sperrte den Race gar nicht (Sperre auf einer noch nicht
  existierenden Zeile); jetzt zusätzlich ein User-Zeilen-Anker-Lock — zwei
  gleichzeitige Stempelversuche erzeugen garantiert nur einen offenen Eintrag.
- **Betriebsferien-Umbuchung** zählte historische Halbtags-Urlaube (vor dem
  `half_day`-Feld) falsch als vollen Tag → konnte einen Betriebsferien-Tag zu
  Unrecht auf Überstundenausgleich statt Urlaub kippen. Korrigiert.
- **Jahres-Abwesenheitsübersicht** zählte Krank/Fortbildung/Sonstiges u. a.
  stundenbasiert (0 Tage bei Personen ohne Stundenzählung) → jetzt tagebasiert.
- **Arbeitszeit-Änderung** aktualisierte die zwischengespeicherten Wochenstunden
  nicht sofort (fehlender Flush) → korrigiert (wirkt auf §16-Export/Self-Export).
- **Urlaub auf 24./31.12. („frei")** wurde in Änderungsanträgen und der
  Antrags-Budgetprüfung fälschlich belastet bzw. abgelehnt → soll-freie
  Sondertage jetzt in allen Buchungspfaden korrekt ausgeschlossen.
- **Kein Startabbruch mehr** bei fehlerhaftem Demo-Ablaufdatum (Read-Only statt
  Prozess-Exit); CORS-Header liegen jetzt auch auf 403/413-Kurzschlussantworten.
- Diverse F-026-Mandantenfilter ergänzt, tote Code-/Import-Stellen entfernt,
  mehrere schwache/irreführende Tests inhaltlich verschärft.

## [1.14.3] - 2026-07-14

Patch-Release. Kundenreport (#394) + adversarial multi-agent-Release-Review
(1 Medium + 4 Low gefixt). Keine Migration.

### 🐛 Behoben
- **Betriebsferien beachten „halbe Feiertage" (24./31.12.) korrekt (#394).** Fiel
  ein als `half_day` konfigurierter Sondertag in eine Betriebsferien-Schließung,
  wurde er als **voller** Tag verbucht — voller Überstundenausgleich bzw. ein
  ganzer Urlaubstag für einen halben Arbeitstag. Jetzt: `0,5 × Tagessoll` gebucht,
  0,5 Urlaubstage/Split-Budget verbraucht. Die 0,5-Tage-Kosten laufen zentral über
  `calculation_service.half_special_day_weight()` in `get_vacation_account`,
  `absence_days`, dem #314-Re-Split **und** allen Urlaubs-Budget-Pre-Checks — byte-
  identisch für alle Nicht-Halbtags-Sondertage.
- **Betriebsferien-Abwesenheiten sind Einzeltage (#394).** Jede generierte
  Abwesenheit trug bisher das Ende der ganzen Schließung als `end_date` — die
  Abwesenheitsliste zeigte je Zeile die komplette Spanne („24.12 – 31.12"). Jetzt
  Einzeltag; die Zugehörigkeit steckt weiter in der Notiz „Betriebsferien: …".

## [1.14.2] - 2026-07-13

Patch-Release. Performance + Kundenreport. Eine Migration (064).

### 🐛 Behoben / ⚡ Performance
- **Benutzerübersicht schneller (#204).** Feiertage und Arbeitszeit-Änderungen
  werden einmal vorab geladen statt pro Mitarbeiter (N+1 eliminiert); die
  Berechnung bleibt byte-identisch.
- **Übertrag Urlaubstage mit 2 Nachkommastellen (#383).** Das Feld akzeptiert nun
  z. B. 3,33 statt nur 0,5-Schritte (`YearCarryover.vacation_days` → `Numeric(5,2)`,
  Migration 064).

## [1.14.1] - 2026-07-13

Feature- und Härtungs-Release, adversarial multi-agent-reviewt (0 High/Medium,
2 Low gefixt). Eine additive Migration (063).

### ✨ Neu
- **Abwesenheit/Eintrag für den laufenden Tag (heute) buchen (#375).** Die per-Tag
  „+"/Bearbeiten-Aktion im Monatsjournal war auf `isPastDay` gegated (strikt vor
  heute) — meldete sich jemand für HEUTE krank, konnte der Admin das nicht direkt
  eintragen. `MonthlyJournal.tsx` unterscheidet jetzt `isPastDay`/`isFutureDay`:
  Admins buchen Vergangenheit **und** heute (Zukunft weiter über den Antragsweg
  gesperrt); die MA-Eigenansicht bleibt unverändert vergangenheits-only.
- **„Übertrag Urlaubstage" im UserForm (#383).** Analog zum „Anfangssaldo
  Überstunden" gibt es in den Mitarbeitereigenschaften ein Feld, das
  `YearCarryover.vacation_days` des Startjahres setzt. Bei unterjährigem Start
  („zum Stichtag eingestellt", `first_work_day`) bleibt so Vorjahres-Resturlaub
  erhalten statt nur anteilig gerechnet zu werden. Reiner Frontend-Change (Backend
  `upsert_carryover` bestand bereits), keine Migration.
- **Minijob-Prüfung: vereinbarte Monatsarbeitszeit (#377 Baustein 2a).** Opt-in
  `User.agreed_monthly_hours` (nullable, Migration 063): ist es gesetzt, nutzt
  `milog_service.agreed_monthly_hours()` exakt diese Zahl für die 50-%-Prüfung nach
  § 2 Abs. 2 MiLoG statt der bisherigen flachen Ableitung aus den Wochenstunden
  (× 13/3). Das Aging bleibt Soll-basiert (unverändert). Ohne Eingabe wie bisher.

### 🐞 Behoben
- **Whitescreen-Härtung — Render-Crash bei „Etwas ist schiefgelaufen" (#382).**
  Systemischer Root-Fix: Der Response-Interceptor in `api/client.ts` rejected jetzt
  jede 200-Antwort mit HTML-String-Body (SPA-`index.html` statt JSON, wie sie im
  Auth-/Proxy-/SPA-Fallback-Grenzfall nach einer `token_version`-Invalidierung
  auftreten kann) → Aufrufer landen in ihrem `.catch` statt die App zu
  white-screenen. Schließt die erreichbare Crash-Klasse überall auf einmal.
- **Duplicate-Start-Guards für Admin-Schreibpfade (Review-Low, #389/#393).**
  `admin_create_time_entry` und `admin_update_time_entry` spiegeln jetzt den
  409-Duplicate-Start-Guard des MA-Pfads (self-excluded beim Edit) → sauberes
  HTTP 409 statt UNIQUE-Constraint-500, wenn das neue Journal-„+" für heute mit
  einem offenen Clock-in derselben Startminute kollidiert.

## [1.14.0] - 2026-07-09

Feature-Release (MINOR — inhaltlich das reviewte/getestete 1.13.1, als MINOR
umbenannt wegen neuer nutzersichtbarer Fläche; #386). Zwei additive Migrationen
(061, 062).

### ✨ Neu
- **„Kind krank" + Sonderurlaub-Gründe (#376).** Baut auf den Custom Absence
  Reasons (#312) auf: neues Verhalten `unpaid_free` → `AbsenceType.OTHER`
  (entschuldigt unbezahlt), ein Preset-Katalog gängiger Gründe (1-Klick aktivieren,
  kein DB-Seed) sowie ein „Kind krank"-Zähler je Mitarbeiter:in mit weicher
  Warnung, wenn die üblichen Grenztage nach § 45 SGB V erreicht sind (per-MA-Cap +
  Tenant-Default). Migration 061.
- **Minijob-Compliance: Mindestlohn + § 2 Abs. 2 MiLoG (#377, Baustein 1+3).**
  Baustein 1 blendet den gültigen gesetzlichen Mindestlohn ein (datumsabhängige
  Konstante 13,90 € → 14,60 € ab 2027). Baustein 3 prüft für Minijobber auf
  Arbeitszeitkonto die 50-%-Arbeitszeitgrenze: month-to-date beim Ausstempeln sowie
  im Monatsreport/Konto, mit 12-Monats-Ausgleichsfrist via FIFO-Aging. Per-User-
  Opt-in-Flag (Migration 062), weiche Warnungen, keine Lohndaten. Baustein 2
  (Monatsmodus) folgte in 1.14.1.

### 🐞 Behoben
- **MiLoG `settlement_aging`-Stichtag-Fix + Review-Härtung (#384).**
- **Export-Korrektheit + DSGVO-Fixes aus dem Export-Prozess-Review (#380).**

## [1.13.0] - 2026-07-02

Feature-Release mit zwei Kundenwünschen, je adversarial multi-agent-reviewt
(alle Findings bis Low-Severity gefixt). Eine additive Migration (060).

### ✨ Neu
- **„Login als …" — read-only Ansicht als Mitarbeiter:in (#370).** Admins können
  die App aus der Sicht einer:s aktiven Mitarbeitenden ansehen (Dashboard prüfen,
  Probleme nachstellen) — über das Anmelde-Symbol in der Benutzerübersicht. Die
  Sitzung ist **strikt nur lesend** (jede Schreib-Aktion wird serverseitig
  blockiert), ein Banner „… – nur Lesen" mit **„Zurück zu Admin"** ist dauerhaft
  sichtbar. Jede Sitzung wird protokolliert (DSGVO-Rechenschaftspflicht,
  Art. 5 Abs. 2); da nichts geschrieben werden kann, ist keine Aktion je fälschlich
  der/dem Mitarbeitenden zurechenbar (§ 16 ArbZG). Nur Mitarbeitende (keine Admins)
  sind ansehbar. Neue Tabelle `impersonation_sessions` (Migration 060).
- **Konfigurierbare Wochentage im Schichtplaner (#371).** Unter
  **Einstellungen → Schichtplanung** wählbar, welche Wochentage der Planer anzeigt
  und plant — Standard **Mo–Fr**, Sa/So oder ein Schließtag einzeln zu-/abschaltbar
  (mind. ein Tag). Ein abgeschalteter Tag verschwindet aus der Wochenansicht, nimmt
  keine Slots auf und wird von der Auto-Generierung, Plan-Validierung und der
  MA-Karte „Deine Einteilung heute" übersprungen. Bestehende Slots bleiben erhalten
  und kehren beim Reaktivieren zurück (kein Datenverlust).

## [1.12.3] - 2026-06-28

Härtungs-Release aus einer mehrtägigen Multi-Agenten-Review-Kampagne (rund 30
Fixes über die PRs #357–#366) — technisch, fachlich und an den Specs. Bringt
zwei additive Migrationen (058/059), die u. a. den DSGVO-Hard-Delete entsperren.

### 🐞 Korrekturen
- **Betriebsferien-Urlaub kalenderchronologisch verteilen (#314).** Beim Split
  „erst Urlaub, dann Überstundenausgleich" werden die Arbeitstage jetzt in echter
  Kalenderreihenfolge belegt; ein Re-Save verteilt bestehende Buchungen neu.
- **Halbtags-Soll zählt 0,5× (#361).** Halbe Abwesenheitstage rechneten zuvor mit
  dem vollen Tagessoll → Phantom-Überstunden. Dazu: WHChange lehnt einen
  inkonsistenten Tagesplan ab, Re-Split filtert sauber auf den jeweiligen Tag,
  Änderungsantrag-Budget/-Resplit korrigiert.
- **Arbeitszeit-Fenster außerhalb → 0h (#364, Anti-Abuse).** Stempelungen außerhalb
  des konfigurierten Fensters werden auf 0h gekappt; die Rohstempel bleiben für die
  §16-Aufzeichnung erhalten.
- **Export-Tage tagebasiert (#364).** Urlaubs-/Kranktage im Export zählen nach dem
  Tagesprinzip statt als Stundensumme ÷ Ø-Tagessoll; ArbZG-Warnungen greifen jetzt
  auch in den Admin-Pfaden.
- **7 weitere Lücken im Urlaubsprozess (#358).** U. a. Budget außerhalb des
  Beschäftigungsfensters, Re-Split-Trigger bei Closure-Löschung/Privaturlaub,
  Jahresabschluss-Antrags-Guard.

### 🔒 Security / DSGVO
- **HIGH — FK-Crash `change_requests.absence_id` → ON DELETE SET NULL (Migration
  059, #359).** Der Fremdschlüssel ohne `ondelete` ließ die Antrags-Genehmigung und
  den DSGVO-Art.-17-Hard-Delete auf Postgres mit `ForeignKeyViolation` abbrechen.
- **Weitere Härtungen (#359):** Journal hinter Art.-9-Gate, Schichtplan-Read-Gating,
  eindeutiger SaaS-Login, robustere Scheduler-Billing-Jobs, Rohstempel in
  `update_time_entry`, saubere Zeiteintrag-Löschung über Änderungsanträge.
- `SECURITY.md` mit echter Policy (unterstützte Versionen + Meldekanal, #360).

### ⚡ Performance
- **7 Perf-Fixes (#363):** Dashboard- und Export-Doppelberechnung (war O(Monate²))
  linearisiert, N+1-Queries entfernt, ToastContext-`useMemo` gegen Re-Fetch-Loops.

### 🧹 Intern
- Migrationen **058** (`year_carryovers.source`) + **059**
  (`change_requests.absence_id`-ondelete); up→down→up auf Wegwerf-PG18 verifiziert.
- Spec-Lücken gefüllt + veraltete Spec-Docs korrigiert (#362); Handbücher und
  In-App-Hilfe zu Urlaubsberechnung + Betriebsferien aktualisiert (#357).

## [1.12.2] - 2026-06-28

Patch-Release: kleinere Komfortfunktionen plus eine umfassende UC-Review-Härtung
(drei adversarial verifizierte Runden, 25 Findings, PRs #346–#352).
Keine DB-Migration (alembic bleibt `057`).

### ✨ Neu
- **Schichtplan duplizieren (#338).**
- **Dashboard-Saldo-Label dynamisch + aktiver Schichtplan öffnet automatisch
  (#339/#340).**
- **Durchsuchbares Use-Case-Verzeichnis (177 UCs, `docs/uc/index.html`)** + neues
  **Projekt-Glossar** (Stunden vs. Tage, Soll/Ist/Urlaub/Überstunden) (#341/#346).

### 🐞 Korrekturen
- **Betriebsferien-Split erzeugt keinen irreführenden 0-Std-Urlaub am Nicht-
  Arbeitstag mehr (#314).**
- `backup-db.sh` ausführbar + `deploy.sh`-Health-Timeout für schwache VMs (#337).
- **UC-Review-Findings (#347–#351):** §5-Same-Day, Genehmigungs-Bypass auf
  `POST /absences`, §18-Konsistenz in Reports, `change_password`-Refresh-Cookie,
  Jahresabschluss ohne `track_hours`-Filter, free-Sondertage (24./31.12.) in
  Betriebsferien + Urlaubsgenehmigung ausgeschlossen, Frontend Gründe-Picker und
  Audit-Pagination.

### 🔒 Security / DSGVO
- **§5-Ruhezeit rechnet jetzt gegen die Rohstempel** statt der work-window-gekappten
  Zeit — sonst blieb ein echter Verstoß bei spätem Ausstempeln unentdeckt (#352).
- **DSGVO-Purge brach die Audit-`row_hash`-Kette** (Bulk-`UPDATE` umging den
  Hash-Hook → legitime Zeilen wurden als „manipuliert" gemeldet) → ORM-Load +
  Recompute (#352).
- §16-Rohstempel im Superadmin-Export, DSGVO-Schichtexport, `reason_id`/
  `reason_names` im Selbst- und §16-Export (#347/#352).

### 🧹 Intern
- Doku-Findings (Import, Reports, DSGVO-Löschung, Urlaubsstorno, 2FA) (#349).

## [1.12.1] - 2026-06-28

Patch-Release: zwei Dashboard-/Schichtplan-Komfortfunktionen plus eine Härtung
nach intensivem Multi-Agenten-Pre-Release-Review. Keine DB-Migration (letzte
Migration bleibt `057`).

### ✨ Neu
- **Admin-Dashboard: Monat ↔ Woche umschalten (#329).**
- **Schichtplaner zeigt je MA zugewiesene vs. Wochenarbeitszeit (Auslastung)
  (#330).**

### 🐞 Korrekturen
- **Betriebsferien-Überstunden-Split (#314)** wird beim erneuten Speichern jetzt
  rückwirkend angewendet — ein nachträglich aktivierter Schalter greift per Re-Save
  auf bestehende Betriebsferien (#331).
- **Out-of-range-Monat liefert 400 statt 500.** `?month=2026-13`/`2026-00` warf in
  allen vier Report-Endpoints und im Kalender einen Server-Fehler; neuer Helper
  `parse_year_month` validiert 1–12 (#335).

### 🔒 Security / DSGVO
- **HIGH — DSGVO-Art.-17-Hard-Delete (`purge_user`) brach für jeden je
  ausgestempelten Nutzer ab.** `time_entry_audit_logs.changed_by` ist NOT NULL — das
  bisherige SET NULL warf `IntegrityError`. Fix: Reassign auf den handelnden Admin;
  drei weitere `users.id`-FKs ohne `ON DELETE` bereinigt
  (`company_closure.created_by`, `change_request.reviewed_by`,
  `signup_tokens.user_id`) (#335).

### 🧹 Intern
- Disaster-Recovery-Doku (INSTALL-NATIVE) auf den socket-only Cluster korrigiert;
  neue Tests (`purge_user`-FK-Cleanup, Monats-Param).

## [1.12.0] - 2026-06-27

Funktions-Release: Schichtplanung **M2** (KW-/Ganzjahres-Planung mit
Auto-Generierung, Einweisungs-Matrix, Tagesansicht, Schicht kopieren) sowie eigene
Abwesenheitsgründe und mehrere Kunden-Wünsche. Migrationen 054–057 (additiv).

### ✨ Neu
- **Schichtplanung M2 (#305).** KW-/Ganzjahres-Planung mit Datums-Fenster
  (`active_from/until`) und greedy **Auto-Generierung** (`POST /plans/{id}/generate`,
  `mode=replace|fill_gaps`), **Einweisungs-/Skill-Matrix** (Arbeitsplatz-
  Qualifikationen als weiche Warnung), **Tagesansicht** und **„Schicht auf
  Wochentage kopieren"** (#315/#316/#321/#322). Weiterhin hinter dem Feature-Flag
  `shift_planning_enabled` (Default AUS) und von ArbZG/Soll-Ist entkoppelt.
- **Eigene Abwesenheitsgründe (#312).** Tenantweit pflegbare Gründe (Name, Farbe,
  Grundverhalten) als reines Label-/Farb-Overlay über die eingebauten Typen — die
  Berechnung bleibt typgetrieben. In den Kollegen-Feeds DSGVO-maskiert.
- **Monatssaldo „bis heute" (#313).** Live-Anzeigen (MA-Dashboard, Team-Tabelle,
  Überstundenkonto, YTD) zeigen den Saldo nur bis zum letzten abgeschlossenen
  Arbeitstag; Admin-Report-Toggle `bis_heute|monatsende`. Datei-Exporte und
  §16-Belege bleiben bewusst voller Monat.
- **Betriebsferien über Urlaub hinaus als Überstundenabbau (#314).** Optionales
  Setting `closure_overtime_after_vacation` (Default aus): Closure-Arbeitstage werden
  zuerst als Urlaub und danach als Überstundenausgleich gebucht — statt Minus-Urlaub.
- **Mitarbeitername in der Monatsjournal-Überschrift (Admin-Sicht) (#311).**

### 🧹 Intern
- Migrationen **054** (`workstation_qualifications`), **055** (Schichtplan-
  Datumsfenster), **056** (`absence_reasons`), **057**
  (`change_requests.proposed_reason_id`).
- Playwright-E2E für #311–#314 (#327).

## [1.11.0] - 2026-06-26

Funktions-Release: die neue (optionale) **Schichtplanung**. Die zuvor versehentlich
als 1.10.6 gecuttete Version wurde zurückgezogen und als MINOR neu aufgelegt
(byte-identischer Code).

### ✨ Neu
- **Schichtplanung (#305), M1.** Standorte, Arbeitsplätze und wochentagbasierte
  Schichtpläne mit Slots und Mitarbeiter-Zuweisungen; Dashboard „meine heutigen
  Schichten". Komplett hinter dem Feature-Flag `shift_planning_enabled` (Default AUS
  → Router liefert 404, das Feature „existiert nicht") und vollständig von
  ArbZG/Soll-Ist entkoppelt (keine Auswirkung auf Zeiterfassung oder Berechnung).
  Migration **053** (5 mandantenisolierte Tabellen, RLS).

### 🐞 Korrekturen
- Namens-Race im Schichtplan-Router liefert 409 statt 500.

## [1.10.5] - 2026-06-24

Patch-Release mit komplettem Pre-Build-Review/Fix/Test-Zyklus.

### ✨ Neu
- **Admin kann die Kalenderfarbe je MA setzen (#297)** (geteilte
  `calendarColors`-Utility).

### 🐞 Korrekturen
- **Betriebsferien bei zukünftigen/ausgetretenen MA (#298).**
  `_create_closure_absences` buchte je Closure-Arbeitstag eine Abwesenheit OHNE
  Prüfung des Beschäftigungsfensters — eine noch nicht eingetretene MA (z. B. eine im
  September startende Azubine) bekam bei urlaubsabziehender Betriebsferien heute schon
  Urlaubstage („34 genommene Urlaubstage"). Fix: Pro-MA-Guard
  `_within_employment_window` auch in der Buchungsschleife; `affected_employees` zählt
  nur tatsächlich gebuchte MA.
- Wording „N Einträge" statt „N Eintragträge" (#296).

## [1.10.4] - 2026-06-24

Patch-Release (erster vollständiger `/buildrelease`-Lauf): Windows-Installer-
Härtung, Betriebsferien-Fix und eine vorsichtige Service-/DB-Härtung.

### 🐞 Korrekturen
- **Betriebsferien-Speichern löscht keine erfassten Arbeitszeiten mehr** + Auto-
  Enrollment neuer MA in offene Betriebsferien (#290).
- **Windows-Installer-Härtung (#286).** `.bat`-Dateien jetzt mit CRLF — LF-
  Zeilenenden ließen `cmd` die Sprungmarken nicht finden → falsche „PostgreSQL
  fehlgeschlagen"-Meldung (PG war tatsächlich installiert). Dazu Docker-Upgrade-
  Skripte + Upgrade-Doku.
- Arbeitsbereich nutzt die volle Breite (kein `max-w-7xl`-Cap mehr) (#287).

### 🔒 Security / DSGVO
- **Service-/DB-Review (#15):** Backup-Router on-prem-gated, F-026-Lücken im
  Dashboard geschlossen, stille `except`-Blöcke loggen, Urlaubs-Schranke „max. 1 Jahr"
  auch im PATCH-Pfad.

### 🧹 Intern
- Code-Duplikation entfernt + N+1 im Audit-Log (#219).
- Handbücher korrigiert: der datenzerstörende „Betriebsferien neu speichern"-
  Workaround ist seit #290 obsolet.

## [1.10.3] - 2026-06-24

Bugfix-Release für ein Audit-Log-Phantom.

### 🐞 Korrekturen
- **Änderungsprotokoll zeigt keine Phantom-„Gelöscht"-Einträge mehr (#284).** Jeder
  Admin-Lesezugriff auf die Abwesenheiten eines MA schreibt (DSGVO Art. 5 (2)) eine
  Audit-Zeile `absence_list_read`, die die Per-MA-Änderungsansicht als „Gelöscht"
  fehlinterpretierte. Fix: neuer Parameter `changes_only` (nur create/update/delete)
  für die Änderungsansicht; die Compliance-Seite bleibt unverändert (mit allen
  Zugriffs-Events) (#285).

## [1.10.2] - 2026-06-23

Bugfix-Release: korrekte Tage-Anzeige in der Admin-Übersicht plus eine umfassende
Härtung der gesamten Admin-Sektion (Review, alle Findings bis *low* behoben).

### 🐞 Korrekturen
- **Admin-Monatsübersicht zeigt Urlaub & Krank in *Tagen* statt Stunden (#281).**
  Bisher wurden Urlaub/Krank in Stunden dargestellt (und Krank dauerhaft als 0).
  Jetzt korrekt in **Tagen** nach dem Tagesprinzip (§3 BUrlG) — konsistent mit der
  Jahresübersicht; ein halber Urlaubs-/Kranktag zählt 0,5, ein voller 1,0,
  unabhängig vom individuellen Tagesplan.
- **Krankheitstage sichtbar machen.** Krank ist aus Datenschutzgründen (Art. 9
  DSGVO) standardmäßig maskiert und lässt sich über die Option **„Krankheitstage
  anzeigen"** einblenden; der Zugriff wird protokolliert.

### 🔒 Sicherheit / Robustheit (Admin-Review)
- Durchgängige Mandanten-Filter (Mehrmandanten-Sicherheit) an allen geprüften
  Admin-Abfragen; korrekte Bulk-Lösch-Strategie; saubere Reihenfolge der
  Genehmigungsprüfungen.
- **Änderungsanträge für Abwesenheiten** prüfen jetzt das Urlaubsbudget (Neuanlage)
  bzw. Datums-Konflikte (Änderung) — keine stillen Überbuchungen oder Server-Fehler.
- §16-Export vollständig (mehrere Abwesenheiten pro Tag werden nicht mehr verworfen);
  Zugriffe auf Gesundheitsdaten werden erst nach erfolgreicher Auslieferung
  protokolliert; Ratenbegrenzung auf den Mandanten-Export.

### 🧹 Intern / UI
- Monats- und Jahresübersicht aktualisieren sofort nach Korrekturen; tagbasierte
  Spalten sind sortierbar; robustere Doppelklick- und Zeitzonen-Behandlung in
  mehreren Admin-Dialogen; ODS-Jahresexport reicht die Gesundheitsdaten-Option durch.

## [1.10.1] - 2026-06-23

Patch-Release: korrigiert die Windows-PostgreSQL-Version und härtet 1.10.0
(Review-Findings bis Schweregrad *medium*).

### 🐞 Korrekturen
- **Windows: PostgreSQL 18.4 statt 16.13.** Das Windows-Paket von 1.10.0 bündelte
  versehentlich PostgreSQL **16.13** (ein veralteter, lokal gecachter EDB-Installer),
  während Linux/macOS/Docker bereits auf PG 18.4 liefen. Der Build lädt den
  Windows-PG-Installer jetzt versioniert per direktem EDB-Link und **verifiziert die
  SHA256** des offiziellen `postgresql-18.4-1-windows-x64.exe`; bei falscher/alter
  Datei bricht er ab. Damit bündeln alle Build-Maschinen identisch PG 18.4 —
  end-to-end im Windows-11-Emulator verifiziert (Installation + Dienst + Login +
  `psql 18.4`).

### 🔒 Security / DSGVO / Robustheit
- DB-Backups werden **atomar** mit `0600` angelegt (`os.open`) statt erst per umask
  `0644` mit nachträglichem `chmod` — das kurze World-Read-Fenster ist geschlossen.
- Fehlender expliziter `tenant_id`-Filter in `get_next_vacation` ergänzt (F-026).
- `delete_all_holidays` nutzt `synchronize_session=False` (verhindert seltene
  `InvalidRequestError` beim Bundesland-Resync).
- Windows-`uninstall.bat`: `pg_dump -w` (sonst Endlos-Hänger an der Passwortabfrage).
- Windows-Update-Assistent schließt `cert.pem`/`key.pem` von der Kopie aus
  (verhinderte, dass ein Paket-Platzhalter das echte SSL-Zertifikat überschreibt).
- `install.sh`: Praxisname mit `/` zerstörte den openssl-`-subj`-String (→ kein TLS,
  Login mit `cookie_secure=true` schlug fehl) — jetzt entschärft.
- PG-Upgrade-Restore: Temp-Dump explizit `0600`; klare Fehlermeldung statt
  `UnboundLocalError`, falls das Entpacken scheitert.

### 🧹 Intern / Build
- Windows-PG-Installer **SHA256-gepinnt** — verhindert, dass verschiedene
  Build-Maschinen still unterschiedliche PostgreSQL-Versionen bündeln.
- `build-release`: fehlende `.sha256` → harter Abbruch; zusätzlicher
  `package-lock.json`-Versions-Check und `POSTGRESQL_VERSION`-Format-Assertion;
  SIGPIPE-sichere `gzip`-Prüfungen in den Docker-Backup-Skripten.
- **`docs/BUILD.md`** (neu): vollständige Build-Anleitung für alle OS inkl. Footguns.

## [1.10.0] - 2026-06-23

Funktions- und Wartungs-Release: PostgreSQL 18, gepflegte Feiertagsberechnung
und ein Zeiterfassungs-Fix.

### ✨ Neu
- **PostgreSQL 16 → 18 (#270).** Natives Bundle (theseus-rs 18.4.0,
  glibc-2.34-portabel; validiert auf Ubuntu 22/24, Debian 12, Rocky 9, Arch) und
  Docker (`postgres:18-alpine` + `postgresql-client-18`). Da ein Major-Upgrade
  nicht in-place läuft, überführt ein automatischer dump/restore-Pfad die Daten:
  `install.sh` erkennt den Versions-Sprung, dumpt den alten Cluster nach
  `data/backups/pre-upgrade-pgXX-*.sql.gz`, legt das alte Datenverzeichnis als
  `data/db.pgXX-*` zur Seite (nie gelöscht) und spielt den Dump in den frischen
  PG18-Cluster ein; bricht bei jedem Fehler ab, ohne Daten anzutasten. `PGDATA`
  bleibt explizit auf `.../data` gepinnt (PG18 würde sonst einen Major-Unterordner
  anlegen). *Echter PG16→18-Upgrade auf einem Realhost steht noch aus.*
- **Feiertage über `python-holidays` (#270).** Ersetzt die bisherige
  Feiertagsberechnung durch eine gepflegte Bibliothek inkl. bundeslandspezifischer
  Feiertage.

### 🐞 Korrekturen
- **Fälschliche §3-Tagesstunden-Warnung beim Bearbeiten (#252).**
  `update_time_entry` berechnete die >8h-Warnung nach dem Commit mit
  `exclude_entry_id=None` — der bearbeitete Eintrag wurde dadurch doppelt gezählt
  (ein 6h-Eintrag las als 12h → „Tagesarbeitszeit über 8 Stunden", obwohl der Tag
  <8h hat; gespeichert wurde korrekt). Fix: Tages- und Wochenberechnung nach dem
  Commit nutzen `exclude_entry_id=entry.id`; die Nachtarbeit-Prüfung profitiert mit.

### 🔒 Security / DSGVO
- **DB-Backups owner-only `0600` (Art. 32, #272).** `#213`-`create_backup` und der
  `install.sh`-PG-Upgrade-Dump legten Sicherungen world-readable (`0644`) an —
  beide jetzt explizit `chmod 0600` (Backups enthalten personenbezogene Daten).
  Regressionstest ergänzt.

### 🧹 Intern
- `system_settings`-Lese-Helfer in `settings_service` gebündelt (#271, #219-Nachzug;
  letzter Inline-`SystemSetting`-Read aus `time_entries.py` entfernt).
- e2e Release-Smoke schließt das Onboarding-Modal + tolerantere Backup-Assertion
  (#273); lokale `screenshots-*/`-Verzeichnisse ignoriert (#274).
- PG18 in den operativen Anleitungen (INSTALL-NATIVE/DOCKER, INFRASTRUCTURE,
  arc42, CLAUDE.md) nachgezogen (#272).

## [1.9.0] - 2026-06-23

Funktions-Release rund um die neue **Datensicherung** sowie Korrekturen an
Zeiterfassung, Urlaub und Installation. Enthält auch die nie an Kunden
ausgelieferte Zwischenversion 1.8.15 (Zeiteintrag-Edit-Fix, Docker-Backup-Skripte).

### ✨ Neu
- **Datensicherung / DB-Backup-Verwaltung (#213).** Neuer Admin-Bereich
  „Datensicherung": Sicherungen lassen sich manuell oder zeitgesteuert anlegen —
  sowohl nativ als auch unter Docker — und bei Bedarf wiederherstellen.
  Backend (#257) + Admin-UI (#258), inkl. Docker-Backup/Restore-Skripte (#231).
- **Audit-Log Tamper-Evidence (#121).** Jeder Audit-Log-Eintrag erhält einen
  per-Row-HMAC, sodass nachträgliche Manipulation erkennbar wird (v1).
- **Linux-Rolling-Distro-Support (#177).** `libxml2.so.2` wird ins Linux-Bundle
  eingebettet → Installation läuft auch auf Rolling-Release-Distributionen.
- **Build-Härtung (#81).** Installer-Build-Flags + `dotnet test`-Gate im Release-Build.

### 🐛 Korrekturen
- **Zeiteintrag bearbeiten schlug mit „Input should be None" fehl (#225).**
- **Tagebasierter Urlaubsverbrauch (#205).** Urlaub wird taggenau inklusive
  halber Tage über ein persistiertes `half_day` verbraucht.
- **Journal-/Export-Berechnung (#198).** Ist-Fensterung in den Journal-Tageszeilen
  und die Zwischensummen in den Exporten korrigiert.
- **404 statt 403 bei fremden Same-Tenant-Ressourcen (#120).**
- **Dienst vor Re-Installation stoppen (#217).** Verhindert „Text file busy" beim
  Update bzw. der Neuinstallation.
- **tzdata gebündelt (#139).** Behebt `ZoneInfoNotFound` auf Minimal-Images (Docker).
- **Mandantentrennung F-026.** Explizite `tenant_id`-Filter ergänzt (belt-and-suspenders
  zusätzlich zu RLS).

### ⚡ Performance
- **Überstunden-Dashboard + Monatsreport (#150).** O(Monate²)/N+1-Abfragen entfernt.
- **Firmenschließtage (#204).** Referenzdaten werden gebündelt vorgeladen statt
  ~3 Abfragen je Mitarbeiter×Tag.
- **Code-Splitting der `/admin/*`-Routen + Hilfe (#147).** Schnellere Ladezeiten.

### 🔒 Security / Härtung
- **Prod-Review-Härtung:** Backend-Korrektheit + Security (#260), Frontend
  (Object-URL-Leaks, NaN, Doppelklick, URL-Guard) (#261), Infra/Build
  (Doppel-Backup-Schutz, Version-Single-Source-of-Truth, PG-Sanity) (#262).
- ABBA-Lock-Reihenfolge + HMAC-Kanonisierung gehärtet.
- Hardening aus intensivem Code-/Security-/ArbZG-Review (#251).
- `/system/info`-Leak-Guard um `onboarding_enabled` ergänzt.
- `md-to-pdf` entfernt (verwundbares `js-yaml@3.14.2` raus).

### 📦 Dependencies
- fastapi `0.136.*` → `0.138` (Versions-Cap aus 1.8.10 entfernt) + sichere
  Frontend-Bumps.
- Prometheus v2.54 (EOL) → v3.12.0 (#175).

### 🧹 Refactor
- Gemeinsame Status-Badge-Config (3 Duplikate → 1, #219).
- Gemeinsamer User-Typ statt 4 Duplikaten im Frontend (#151).

## [1.8.14] - 2026-06-22

Hotfix-Release: Dashboard-Hang nach Sitzungsablauf. Enthält auch die nie an
Kunden ausgelieferte Zwischenversion 1.8.13 (Login-Fehleranzeige).

### 🐞 Korrekturen
- **Dashboard-Hang behoben (#229).** Nach Ablauf der Sitzung geriet die App in
  eine Schleife aus automatischem Abmelden und erneutem Anmelden (logout↔refresh-Storm),
  sodass „Lade Dashboard…" nicht mehr fertig lud. Der Logout wird jetzt sauber beendet.

### 🔑 Anmeldung
- **Klarere Falsch-Passwort-Anzeige + Caps-Lock-Hinweis (#227).** Eine
  fehlgeschlagene Anmeldung wird jetzt deutlich angezeigt — mit Hinweis auf
  Groß-/Kleinschreibung und einer Warnung bei aktiver Feststelltaste. Zuvor war
  eine Falscheingabe leicht als „Dashboard lädt nicht" misszuverstehen.

## [1.8.12] - 2026-06-19

Wartungs-Release: erste Datensicherungs-Bausteine, Onboarding-Schnellstart und
Security-/DSGVO-Härtung. Enthält auch die nie an Kunden ausgelieferte
Zwischenversion 1.8.11.

### ✨ Neu
- **Onboarding-Schnellstart.** Schnellstart-Anleitung + Admin-Toggle zum
  Aktivieren des Onboardings; überarbeitetes Cheat-Sheet.
- **macOS-Auto-Backup (launchd).** Automatische Datensicherung unter macOS;
  `docs/BACKUP.md` dokumentiert Backup und Restore.

### 🐞 Korrekturen
- **Backup-Restore (CRITICAL) behoben** sowie `praxiszeit.conf`-Guard und
  Onboarding-Block korrigiert (Review 2026-06-18).

### 🔒 Security / DSGVO / Härtung
- **TOTP-Secrets werden at-rest verschlüsselt** (Audit-Fix aus dem Code-Review).
- Security-/DSGVO-/ArbZG-Audit-Fixes bis Low; Hilfe-Texte aktualisiert.
- **Dependabot-Security:** `undici` + `js-yaml` aktualisiert.

### 🔧 Sonstiges
- Update-Server-URL auf `mr-development.de` umgestellt; Lizenz-Beta-Cleanup;
  Installations-Doku + §3.1-Verfügbarkeits-Matrix aktualisiert.

## [1.8.10] - 2026-06-16

Hotfix zu 1.8.9: die 1.8.9-Dependency-Aktualisierung machte die App auf allen
Plattformen unbenutzbar.

### 🐞 Korrektur
- **HTTP 500 auf Login und fast der gesamten API behoben.** FastAPI 0.137 führt
  intern `_IncludedRouter`-Routen (ohne `.path`) ein; `prometheus-fastapi-instrumentator`
  8.0.0 griff ungeschützt auf `route.path` zu → `AttributeError` → 500 auf jedem
  Endpoint aus einem included-Router (Login inklusive). `/api/health` ist ein
  Top-Level-Endpoint → blieb 200, was den Fehler verschleierte.
- Fix: `fastapi==0.136.*` (knapp unter der brechenden 0.137; restlicher neuer
  Stack bleibt — Starlette 1.3, uvicorn 0.49, alembic 1.18, instrumentator 8).
  Zurück auf 0.137+, sobald der Instrumentator-Fix (Upstream #370/#371) released ist.
- Auf echtem Linux-Host end-to-end verifiziert (Installation, Dienststart,
  echter Login = 200).

## [1.8.9] - 2026-06-16

Wartungs-Release: Dependency-Aktualisierung und Code-Review-Härtung (Security/DSGVO).

### 📦 Dependencies
- **Frontend:** vite-8-Kompatibilität hergestellt (`@vitejs/plugin-react` 5.1.4 → 5.2.0;
  `npm ci` schlug zuvor mit Peer-Konflikt fehl). Sichere Updates: axios 1.16 → 1.18,
  tailwindcss 4.2 → 4.3, vitest 4.1.0 → 4.1.9, jsdom, focus-trap-react, typescript-eslint.
- **Backend:** fastapi 0.115 → 0.137, uvicorn 0.34 → 0.49, alembic 1.14 → 1.18,
  PyJWT 2.12 → 2.13, prometheus-fastapi-instrumentator 7 → 8. Volle Test-Suite grün.

### 🔒 Security / Härtung
- **`install.sh`:** Praxis-Name, Admin-Benutzer/-Mail und -Passwort werden jetzt
  TOML-escaped in die `praxiszeit.conf` geschrieben (ein `"`/`\` zerstörte zuvor die
  Konfiguration → Dienst startete nicht). Die `hostname`-Ausgabe wird vor der SAN-Bildung
  validiert; `ADMIN_PASSWORD` wird nach dem Schreiben aus dem Shell-Environment entfernt.
- **`build-release.sh`:** `nssm.zip` (web.archive-Quelle) wird gegen einen gepinnten
  SHA256 verifiziert, bevor `nssm.exe` ins Windows-Paket eingebettet wird.
- **`praxiszeit-server.py`:** Fehlgeschlagene Migrationen maskieren die DB-Connection-URL
  im Log (kein Passwort mehr); `.secret-key` wird atomar mit 0600 angelegt.

### 🐛 Korrekturen
- **„Krank während Urlaub" gibt den Urlaub wieder zurück** (`refund_vacation`): Der
  Duplikat-Konflikt-Check warf bisher einen 409, bevor die Urlaubsrückgabe greifen
  konnte — das Feature war faktisch wirkungslos.
- **DSGVO:** Nachtarbeitnehmer-Status (gesundheitsnah, §6 ArbZG) wird in den ODS-Exporten
  nur noch bei `include_health_data` ausgegeben (analog zum XLS-Export). Die endgültige
  Nutzer-Löschung (`purge_user`) schreibt keinen Klarnamen mehr ins Audit-Log.
- **Mandantentrennung:** Zeiterfassungs-Endpunkte (`time_entries`) ergänzen den expliziten
  `tenant_id`-Filter (F-026, belt-and-suspenders zusätzlich zu RLS).

## [1.8.8] - 2026-06-16

Korrektur-Release: native Installation lief auf realen Hosts nicht durch
(End-to-End-Test auf echtem Linux-Mint mit belegtem Port 5432).

### 🖥️ Native Installation
- **Falscher „Rolling-Distro"-Abbruch / Installer bricht ohne Ausgabe ab behoben.**
  Mehrere Shell-Pipes in `install.sh` (`ldconfig | grep -q`, `ldd | head`) lösten
  unter `set -o pipefail` SIGPIPE aus → vorhandene Bibliotheken wurden fälschlich
  als fehlend gemeldet bzw. der Installer brach kommentarlos ab (v. a. auf Systemen
  mit vielen Bibliotheken). Geprüft wird jetzt SIGPIPE-sicher (Here-String / `awk`).
- **Dienst-Crash-Loop in den Datenbank-Migrationen behoben.** Eine `%`-Sequenz in
  der internen DB-Verbindung (Unix-Socket, #174) löste in Alembic
  `invalid interpolation syntax` aus → der Dienst startete nicht. `%` wird jetzt
  für configparser escaped.
- Verifiziert: vollständiger Native-Install + Start aus dem ausgelieferten Tarball
  auf Linux Mint 22.3 (Dienst aktiv, DB verbunden, Login erreichbar).

## [1.8.7] - 2026-06-16

Korrektur-Release rund um das selbstsignierte SSL-Zertifikat (Feldreport: Anwender
kommt im Browser nicht an die Anmeldung) plus Review-Härtung.

### 🔒 SSL / Zertifikat
- **Selbstsigniertes Zertifikat ist jetzt ein gültiges End-Entity-Server-Cert.**
  Bisher wurde ein CA-Zertifikat ohne `serverAuth` erzeugt (und der native
  Linux-Installer nutzte einen Ed25519-Schlüssel, den Browser für TLS-Server-
  Zertifikate nicht unterstützen) → Firefox/Chrome verweigerten die Seite ohne
  Ausnahme-Option. Alle Generatoren (Installer, Docker-Skript, Laufzeit-
  Auto-Generator im Server, Tool) erzeugen jetzt **RSA-2048** mit
  `basicConstraints=CA:FALSE`, `keyUsage` und `extendedKeyUsage=serverAuth`.
- **SAN deckt zusätzlich den Hostnamen ab** (Zugriff via `https://<host>/`), und
  ein leeres `hostname -I` bricht die Cert-Erzeugung nicht mehr still ab.

### 🧰 Intern / Härtung
- `pg_env()` erzwingt `PGHOST` auf das eigene Socket-Verzeichnis (ein vererbtes
  `PGHOST`/`PGPORT` kann psql/pg_dump nicht mehr auf einen fremden Cluster lenken).
- Verbindungs-URL kodiert User/Passwort RFC-3986-konform (Sonderzeichen wie
  Leerzeichen/`+` korrekt).
- `ssl/generate-cert.sh` ohne hartcodierten Kundennamen im Zertifikats-Subject.

## [1.8.6] - 2026-06-16

### 🐳 Docker
- **Dashboard-Ladefehler behoben** („Fehler beim Laden des Dashboards", leere
  Urlaubskonto-Karte). Der nginx-Proxy reicht den Host-Header jetzt mit Port
  weiter (`$http_host`), sodass die internen 307-Weiterleitungen (z. B.
  `/api/dashboard`, `/api/absences`) nicht mehr den Port verlieren. Betrifft nur
  Docker-Installationen; native Installationen waren nicht betroffen.

## [1.8.5] - 2026-06-16

### 🖥️ Native Installation
- **Behebt fehlgeschlagene Installation auf Servern mit vorhandener
  PostgreSQL auf Port 5432** (#174). Die mitgelieferte Datenbank läuft unter
  Linux/macOS jetzt ausschließlich über einen eigenen Unix-Socket und kollidiert
  nicht mehr mit einer System-PostgreSQL. Bestehende Installationen bleiben
  erreichbar; Windows ist unverändert.

## [1.8.4] - 2026-06-13

Kleines Sicherheits- und Korrektur-Update (Empfehlung für alle Installationen).

### 🔒 Sicherheit / DSGVO
- **DSGVO Art. 9:** Auch der Feed „kommende Abwesenheiten des Teams" maskiert
  Kranken-/sonstige sensible Abwesenheiten für Nicht-Admins (zuvor nur der
  Kalender) — kein Krankheits-Indikator mehr aus Fremd-Einträgen.
- PDF-Export: Sonderzeichen werden sauber escaped (reportlab); Host-Allowlist
  gehärtet.

### 🧮 Korrektur
- Update-Banner-Link korrigiert; `formatHoursHM` überlaufsicher; XLS-Import lehnt
  Einträge mit Ende ≤ Start ab.

## [1.8.3] - 2026-06-06

Fix-Release aus einem zweiten Gesamt-Codebase-Review (Korrektheit, DSGVO,
Sicherheit). Enthält **eine Datenbank-Migration (049, RLS-Härtung)** — Update
für alle Installationen empfohlen.

### 🧮 Berechnung / Reports
- **Klassischer Jahresreport (XLSX):** Der StundenSaldo war um die Urlaubsstunden
  zu hoch (Phantom-Überstunden, z. B. +32 h statt 0 h), weil das bereits
  netto-bereinigte Soll noch einmal um Urlaub/Krank reduziert wurde. Der Report
  rechnet jetzt im traditionellen Brutto-Stundenkonto und ist konsistent zu den
  übrigen Reports.
- **Monatsjournal:** Tageszeilen berücksichtigen jetzt Sondertage (24./31.12.)
  und das Eintritts-/Austrittsfenster — die Tagessumme passt wieder zum Monats-Soll.
- **Jahres-Abwesenheitsreport:** „Urlaub genommen" wird tagebasiert gezählt
  (konsistent mit dem Resturlaub im selben Bericht).
- **§3-24-Wochen-Mittel** rechnet in lokaler Zeit (Europe/Berlin) statt UTC —
  keine Fenster-Verschiebung um einen Tag mehr.
- **Teilzeit:** Die Genehmigung eines Abwesenheits-Änderungsantrags bucht das
  Tagessoll des Tages statt eines pauschalen 8-h-Werts — kein doppelter
  Urlaubsverbrauch mehr bei z. B. 4-h-Tagen.

### 🔒 Sicherheit / DSGVO
- **RLS-Härtung (Migration 049):** `stripe_events` und `signup_audit_log`
  erhalten Row-Level-Security (ENABLE + FORCE + Mandanten-Policy) — beide hatten
  bisher `tenant_id` ohne RLS.
- **Art. 9:** Die ODS-Jahresexporte maskieren Krankdaten und schreiben ein
  Zugriffs-Audit-Log wie alle übrigen Exporte.
- **Art. 17:** Löschung/Anonymisierung umfasst jetzt Profilbild, TOTP-Secret und
  Abteilung und invalidiert offene Sitzungen.
- **Art. 32:** Export-Services filtern zusätzlich explizit nach Mandant
  (Belt-and-Suspenders über RLS).
- **Art. 5:** Das Aufräumen alter Fehlerprotokolle läuft als täglicher Job
  (nicht mehr nur beim Start).
- Verarbeitungsverzeichnis / DSFA auf Stand 2026-06-06.

### 🐞 Behoben (Frontend)
- **Dashboard:** Nach dem Stempeln aktualisieren Überstunden-/Saldo-Kacheln und
  die letzten Einträge sofort (vorher blieben sie stehen).
- **Monatsjournal:** Stundenformat ohne „7h 60min"- bzw. „NaNh NaNmin"-Anzeige.

## [1.8.2] - 2026-06-02

Reines Härtungs-Release aus einem ArbZG- und Sicherheits-Audit (OWASP). Keine
neuen Funktionen, keine Datenbank-Migration. Empfohlenes Update für alle
Installationen. (Das Audit ergab **keine** kritischen/hochgradigen Befunde; zwei
ältere offene Punkte — RLS-Mandantentrennung, Content-Security-Policy — wurden
als bereits geschlossen bestätigt.)

### 🔒 Sicherheit
- **Update-Schutz gegen Downgrade:** PraxisZeit aktualisiert sich nur noch auf
  echt neuere Versionen. Ein (auch gültig signiertes) älteres Update-Paket wird
  ignoriert — schützt vor erzwungenem Zurückstufen auf eine schwächere Version.
- **Vier-Augen-Prinzip erweitert:** Wer zugleich Administrator und Mitarbeiter
  ist, kann eigene Zeit-Korrekturanträge und Urlaubsanträge nicht mehr selbst
  genehmigen, solange ein weiterer aktiver Administrator existiert. (In der
  Ein-Personen-Verwaltung bleibt die Selbstgenehmigung möglich.)
- **Protokollierung von Anmelde-Ereignissen:** Erfolgreiche und fehlgeschlagene
  Logins, Konto-Sperren, Abmeldungen und Passwortänderungen werden jetzt
  strukturiert protokolliert (ohne Passwörter/Token) — bessere Nachvollziehbarkeit.
- Interne Härtung der Zwei-Faktor-Prüfung.

### 🧮 Arbeitszeitgesetz / Nachweis
- **§16:** Beim Überschreiben eines Eintrags per Excel-Import bleiben die
  tatsächlich gestempelten Roh-Zeiten erhalten (Nachweis der echten Anwesenheit).
- **§3/§14:** Auch ein Änderungsantrag zeigt jetzt die Warnung bei mehr als 48 h
  Wochenarbeitszeit — wie die direkte Zeiterfassung.

## [1.8.1] - 2026-06-02

Fix-Release aus einem intensiven Gesamtreview (Funktion, Robustheit, Sicherheit).

### 🐞 Behoben
- **Urlaub/Krank für Mitarbeitende ohne Stundenzählung** wurde zwar „genehmigt",
  aber nicht tatsächlich gebucht — jetzt korrekt tagebasiert erfasst.
- **Abwesenheits-Änderungsanträge:** Die Genehmigung konnte fehlschlagen und den
  Antrag dauerhaft blockieren, wenn am Tag bereits eine Abwesenheit bestand —
  jetzt saubere Behandlung (idempotent bzw. klarer Hinweis).
- **Ausstempeln über 10 h** wird nicht mehr blockiert: Der Eintrag wird
  gespeichert und der Verstoß als deutliche Warnung gemeldet (die Arbeitszeit ist
  bereits geleistet). Bei manueller Eingabe bleibt die 10-h-Grenze eine harte Sperre.
- **Urlaubsantrag:** Feiertage werden korrekt nicht vom Budget abgezogen; keine
  doppelte Buchung über verschiedene Abwesenheitstypen am selben Tag.
- **Anzeige:** Pausen-Prüfung bei Schichten über Mitternacht; Urlaubs-Fortschritts­
  balken bei noch fehlendem Anspruch.

### 📚 Sonstiges
- Handbücher, Cheat-Sheets und die In-App-Hilfe vollständig überarbeitet.

## [1.8.0] - 2026-06-01

Erste Produktivversion (Beta — ohne Lizenzpflicht).

### ✨ Neu
- **Soll-Arbeitszeit-Fenster:** Pro Mitarbeiter je Wochentag optionale
  Soll-Beginn-/Soll-Ende-Zeiten. Anwesenheit außerhalb des Fensters (plus Puffer)
  wird nicht angerechnet; die echte Stempelzeit bleibt erhalten.
- **Sondertage 24./31.12.:** Im Kalender als arbeitsfrei oder halber Tag
  markierbar; wirkt auf Soll-Zeit und Urlaubskonto.
- **Betriebsferien-Teilnahme** je Mitarbeiter ein-/ausschaltbar (unabhängig von
  der Rolle).
- **Mitarbeitende ohne Stundenzählung:** Keine Soll-/Ist-/Überstundenrechnung;
  Urlaub und Krankheit zählen tagebasiert.
- **Überstunden-Übersicht** je Mitarbeiter in der Benutzerverwaltung.
- **Pflicht-Pause-Ausnahme:** Bei nicht möglicher Pause kann mit Begründung
  dokumentiert werden (optional genehmigungspflichtig); die Pause wird beim
  Ausstempeln aktiv abgefragt.

### 🧱 Plattform
- **Beta-Modus** (keine Lizenz nötig), mehrere akzeptierte Lizenzschlüssel
  (sanfte Rotation), Docker-Bundle, Härtung der nativen Linux-Installation.

## [1.7.0] - 2026-05-28

### 🧮 Korrekte Soll-Stunden in den Berichten an Sondertagen
- Sind der 24.12. oder 31.12. als **halber Tag** oder **frei** konfiguriert,
  zeigen jetzt **alle** Berichte (Monats-/Jahres-Excel, PDF, ODS) in der
  Soll-Spalte den reduzierten Wert — vorher stand dort der volle Tag, wodurch
  die Soll-Summe im Export von der berechneten Monats-Soll abwich (§16-relevant).
- **Bezahlte Freistellung** wird in den Tageszeilen der Exporte jetzt mit
  Klartext-Label „Bez. Freistellung" ausgewiesen.

### ⏱️ Pflicht-Pause (§4 ArbZG): Eingabe und Server urteilen identisch
- Die clientseitige Pausenprüfung spiegelt jetzt die Server-Logik exakt
  (nur Pausenabschnitte ab 15 Min zählen, Bewertung über den ganzen Tag) —
  zuvor ließ die Eingabemaske manche §4-Verstöße durch und der Begründungs-
  Dialog (Pflicht-Pause-Ausnahme) erschien dadurch nicht.

### 🔒 Sicherheit / Wartung
- Abhängigkeiten der internen Handbuch-/Screenshot-Werkzeuge auf sichere
  Versionen aktualisiert (behebt alle gemeldeten Schwachstellen; betrifft nur
  das Build-Tooling, nicht die ausgelieferte Anwendung).
- Härtung des Änderungsantrag-Genehmigungspfads (Sperre gegen gleichzeitige
  Bearbeitung) und kleinere Korrektheits-/Wortlaut-Fixes aus dem Review.

## [1.6.0] - 2026-05-27

### ✨ Fehler/Feedback direkt aus der App melden
- Neuer Dialog **„Fehler melden / Feedback"** (über das Hilfe-Panel erreichbar):
  Titel, Beschreibung und Schweregrad eingeben und absenden. Die Meldung geht an
  das PraxisZeit-Team. App-Version und Betriebssystem werden automatisch
  mitgesendet; es werden keine personenbezogenen Daten automatisch angehängt.
- Technisch: authentifizierter Backend-Proxy (`POST /api/feedback/report`), der
  die Meldung an den zentralen Bug-Tracker weiterleitet (Lizenz-gebunden,
  rate-limitiert). Bei abgelaufener Lizenz oder Netzwerkproblemen erscheint eine
  verständliche Meldung statt eines Fehlers.

## [1.5.5] - 2026-05-27

### 💅 Setup-Assistent (Windows): Feinschliff auf der Abschluss-Seite
- Umlaute korrigiert („Im Browser **öffnen**"), grüner Haken neu gestaltet.
- **Warten auf Server-Start:** „Im Browser öffnen" wird erst aktiv, wenn der
  Webserver wirklich antwortet (vorher „Server startet …") — kein „nicht
  erreichbar" mehr bei zu frühem Klick.

## [1.5.4] - 2026-05-27

### 🐞 Windows-Update stellt die VC++-Runtime sicher
- In-Place-Updates bündeln jetzt `vc_redist.x64.exe` und installieren die
  Microsoft Visual C++ Runtime idempotent mit — schließt die Lücke, dass nur die
  Erstinstallation (setup.bat) die Runtime installierte.

## [1.5.3] - 2026-05-27

### 🐞 Frische Windows-Installation startet wieder (VC++-Runtime)
- Der gebündelte PostgreSQL-Installer installiert jetzt die Microsoft Visual C++
  Runtime (`--install_runtimes 1`). Auf frischem Windows ohne vorhandene Runtime
  scheiterte `initdb.exe` zuvor mit `0xC0000135` und der Dienst startete nie.
  Sofort-Workaround für Bestands-Installs: `vc_redist.x64.exe` von
  `https://aka.ms/vs/17/release/vc_redist.x64.exe` installieren.

## [1.5.2] - 2026-05-26

### 🐞 Lizenz-Fehler legt den Dienst nicht mehr lahm
- **Read-Only statt Absturz:** Ein ungültiger/nicht verifizierbarer `license.key`
  (z.B. nach einer Key-Rotation, oder abgelaufen) führte bisher zu `sys.exit(1)`
  → das Backend startete nicht → **niemand konnte sich mehr einloggen**. Jetzt
  geht der Server in den **Read-Only-Modus**: Anmeldung und Daten-Export
  funktionieren, nur Schreibvorgänge (Stempeln, Anträge stellen/genehmigen) sind
  gesperrt.
- **Ehrliche Fehlermeldungen:** „License signature is invalid — corrupted or
  tampered" war irreführend. Neu: „Signatur passt nicht zum hinterlegten
  Schlüssel — vermutlich für eine ältere/andere Schlüsselversion ausgestellt;
  bitte aktuelle Lizenz im Shop holen."

### 🐞 Native Windows: PostgreSQL startet nach Update zuverlässig
- **Logs-ACL-Fix:** Nach einem Update konnte der PostgreSQL-Dienst (NetworkService)
  `logs/postgresql.log` nicht mehr öffnen (`Permission denied`) → PG startete
  nicht → Login unmöglich. `pg_start` grantet dem Dienstkonto jetzt vor jedem
  Start Schreibrecht auf `data\db` **und** `logs\`.
- **PG-Start-Timeout 30s → 60s** (langsamer Start durch AV/ASLR-„could not
  reserve shared memory"-Retries auf manchen Maschinen).

## [1.5.1] - 2026-05-25

### 🐞 Native Windows-Installation: Startup-Deadlock behoben (ERR_CONNECTION_REFUSED)
Nach einer Windows-Installation lief der Dienst zwar, aber der Server band keinen
Port — der Browser meldete `ERR_CONNECTION_REFUSED`. Mehrere ineinandergreifende
Ursachen (Details: `docs/specs/native-windows-pg-service-2026-05-25.md`):

- **PostgreSQL läuft jetzt als eigener NetworkService-Dienst.** `postgres.exe`
  verweigert den Start unter dem LocalSystem-Token des PraxisZeit-Dienstes.
  `pg_start()` registriert PostgreSQL auf Windows daher via `pg_ctl register`
  als eigenen Dienst (`NT AUTHORITY\NetworkService`, `icacls`-Grant auf das
  Datenverzeichnis) statt es als Kindprozess zu starten. Unix bleibt bei
  `pg_ctl start`.
- **Self-Healing gegen EDB-Leftover-Cluster.** Ein vom EDB-Installer
  hinterlassenes scram-Datenverzeichnis (Superuser `postgres`) ohne
  `.db-credentials` kollidierte mit der trust-Annahme des Servers. Ein
  Cluster-Marker (`.praxiszeit-cluster`) unterscheidet eigene von fremden
  Clustern; fremde werden **zur Seite verschoben (nie gelöscht)** und sauber neu
  initialisiert. Bestehende, credentialed Cluster bekommen den Marker per
  Migration nachgetragen.
- **`psql -w` in allen Setup-Aufrufen** — kein Hängen mehr an einer interaktiven
  Passwort-Abfrage (die im Dienst-Kontext nie beantwortet werden kann), sondern
  klares Fail-fast.
- **Update/Backup hängt nicht mehr bei uninitialisierter DB.** `create_backup`
  nutzt `pg_dump -w` und bricht bei fehlenden `.db-credentials` sauber ab statt
  am Passwort-Prompt zu blockieren; der Update-Wizard überspringt den
  Backup-Schritt, wenn die Datenbank nie initialisiert wurde.
- **Self-Signed-Zertifikat-Fallback.** Ist SSL konfiguriert (`cookie_secure=true`),
  aber `config/ssl/cert.pem`/`key.pem` fehlen, erzeugt der Server jetzt selbst ein
  Self-Signed-Zert → HTTPS funktioniert, Login-Cookie wird nicht abgelehnt.
- **`PYTHONUNBUFFERED=1`** für den NSSM-Dienst — Startup-Fehler landen sofort in
  `service-stderr.log` statt erst beim Prozess-Ende (oder nie).
- **`.db-credentials` bleibt für SYSTEM lesbar.** `_restrict_file_permissions`
  ist jetzt robust: jeder `icacls`-Schritt läuft unabhängig, SYSTEM (S-1-5-18)
  bekommt das Leserecht zuerst, `/inheritance:r` läuft zuletzt. Vorher konnte ein
  fehlschlagender Grant (Machine-Account) die Datei ohne jede ACE zurücklassen →
  `PermissionError` beim Service-Start.
- **Migrationen robuster:** Alembic wird programmatisch (`alembic.config.main`)
  statt via `python -m alembic` aufgerufen (umgeht das "No module named
  alembic.\_\_main\_\_" direkt nach der Installation, während das Paket noch
  indiziert wird) + bis zu 3 Retries.
- **Dependencies landen im gebündelten Python.** `setup.bat` setzt
  `PYTHONNOUSERSITE=1` für `pip install` (+ der Dienst läuft mit diesem Flag).
  Sonst sah das gebündelte Python ein evtl. vorhandenes versionsgleiches
  System-Python-User-Site, pip wertete die Pakete als „erfüllt" und installierte
  nichts ins Bundle → der LocalSystem-Dienst fand alembic/uvicorn nicht.

### ✨ Installer-Politur
- Korrekte deutsche Umlaute in allen user-sichtbaren Wizard-Texten
  (Seiten-Beschreibungen, Validierungsmeldungen, Headlines, Buttons, Done-Seite).
- **Desktop-Verknüpfung & Startmenü-Eintrag** optional (Checkboxen auf der
  Installationsort-Seite, beide Default an). Erzeugt `.url`-Verknüpfungen, die
  den Browser auf `https://localhost` öffnen.
- **Eintrag in „Apps & Features".** Der Installer registriert PraxisZeit unter
  `HKLM\…\Uninstall\PraxisZeit` (DisplayName, Version, Publisher,
  UninstallString → `uninstall.bat`) → in Windows „Apps" sichtbar und von dort
  deinstallierbar. `uninstall.bat` eleviert sich bei Bedarf selbst und entfernt
  Registry-Eintrag + Verknüpfungen wieder.

### 🔗 Verwandt
- Linux-Impact analysiert (frische Installs nicht betroffen; latentes Defizit
  cross-platform behoben) → Tracking-Issue #130.

## [1.4.3] - 2026-05-03

### 🚀 Wizard — drei neue Pages: Installationsort, Ports, Lizenz
- **Install-Location-Page** zwischen Welcome und Konfiguration. User kann
  den Pfad explizit waehlen (Default `C:\PraxisZeit`), Update-Mode
  blockt das Feld auf den existierenden Pfad. Wenn der User Fresh-Install
  ausgewaehlt hat, der Pfad aber bereits eine Installation enthaelt,
  blendet sich eine rote Warnung ein mit zwei CTAs: "Auf Update
  umschalten" oder "Anderen Pfad waehlen". Continue ist gesperrt bis
  der Konflikt aufgeloest ist — verhindert versehentliches
  Daten-Clobbern.
- **Ports-Page** im Fresh/Repair-Flow. HTTPS-Port (Default 443) und
  HTTP-Redirect-Port (Default 80, abschaltbar). Live-Validation auf
  Range 1..65535 + Identitaets-Konflikt; zusaetzlich nicht-blockierende
  Warnung wenn ein Port laut `IPGlobalProperties.GetActiveTcpListeners`
  bereits belegt ist (z.B. anderer Webserver auf dem Setup-Server).
  Neuer Conf-Key `[server].http_redirect_port`, vom Backend in
  `config.py:_TOML_KEY_MAP` aufgenommen.
- **License-Page** im Fresh- *und* Update-Flow (im Update-Pfad fuer
  Lizenz-Erneuerung). User kann entweder einen Lizenz-Token einfuegen /
  per File-Picker eine `.key` waehlen ODER 30 Tage Demo starten.
  Live-Validierung gegen den gleichen Ed25519-Public-Key wie das Backend
  via BouncyCastle (.NET 10 hat keine native Ed25519-Unterstuetzung).
  Bei erfolgreicher Validierung zeigt der Wizard Kunde, Mitarbeiter-
  Limit und Ablaufdatum an. Bei Demo-Mode wird `demo_expires_at` in
  `praxiszeit.conf` geschrieben; Backend erkennt das in `main.py`
  Lifespan und schaltet ab dem Datum in Read-Only.

### 🐞 Wizard-UX-Fixes (aus Customer-Feedback)
- "Bitte warten..."-Button blieb stehen, obwohl die Installation
  fertig war: `NextButtonText` auf `ProgressPageViewModel` ist jetzt
  state-aware (`IsRunning ? "Bitte warten..." : "Weiter"`) und wird
  via `OnIsRunningChanged` neu emittiert.
- Button-Beschriftungen waren links-aligned trotz fixer MinWidth —
  `HorizontalContentAlignment="Center"` auf `.primary`, `.ghost`,
  `.success` ergaenzt.
- DonePageView ohne aeusseren ScrollViewer; bei DPI ≥ 125 % wurde
  der "Schliessen"-Button abgeschnitten. Wrap im ScrollViewer.
- Default-Window von 820x640 auf 900x720 (Min 780x620) — die jetzt
  vorhandenen 6 Pages und der Step-Indicator brauchten mehr Platz.

### Backend — Demo-Mode + Server-Port-Settings
- `LICENSE_DEMO_EXPIRES_AT` (TOML `[license].demo_expires_at`) und
  `SERVER_PORT` / `SERVER_HTTP_REDIRECT_PORT` (TOML `[server].port` /
  `http_redirect_port`) als neue Settings in `app/config.py`.
- `app/main.py` Lifespan: ohne `LICENSE_KEY_PATH` aber mit
  `LICENSE_DEMO_EXPIRES_AT` → Demo-Mode bis zum Datum, danach
  Read-Only (`set_license_state(None, read_only=True)`). Mit echter
  Lizenz unveraendert.

### Tests
- 31 neue Tests (Total 104 / 104 grün) in
  `installer/setup/tests/PraxisZeit.Setup.Core.Tests`:
  Port-Range/Konflikt-Validation, Conf-Roundtrip mit Custom-Ports,
  `demo_expires_at`-Serialisierung, License-Validator
  Negative-Paths (leerer Token, falsches Segment-Count, Non-EdDSA-
  Algorithm, Random-Signatur). License-Positive-Path-Tests laufen im
  Backend (`test_native_mode.py`) gegen denselben Public-Key.

## [1.4.2] - 2026-05-03

### 🐞 Bugfix — Tailwind v4 Spacing-Regression (alle `p-*`/`m-*`/`space-*`)
- **Symptom**: Karten ohne Innen-Padding, Sidebar-Items ohne `px-4 py-3`,
  `Budget`/`Genommen` ohne Spacing — die Oberflaeche sah komplett "kaputt"
  aus, obwohl Hintergruende, Schatten, Rahmen und runde Ecken alle korrekt
  rendeten. Nur die Spacing-Utilities waren stillgelegt.
- **Root Cause**: `frontend/src/index.css` hatte einen globalen
  `* { margin: 0; padding: 0; box-sizing: border-box; }`-Reset *ausserhalb*
  jedes `@layer`. Tailwind v4 wickelt jede Utility in `:where(...)` ein,
  damit User sie mit einfachen Selektoren ueberschreiben koennen — d.h.
  `:where(.p-6)` hat Specificity 0,0,0. Der unlayered `*`-Selektor hat
  ebenfalls 0,0,0, gewinnt aber trotzdem, weil **unlayered Regeln in der
  Cascade ueber layered Regeln stehen**. Ergebnis: jede `p-*`, `m-*`,
  `px-*`, `space-x-*`, `space-y-*` wurde stillschweigend von dem Reset
  ueberschrieben.
- **Fix**: Reset in `@layer base` packen. `@layer base` steht in der
  Tailwind-v4-Reihenfolge unter `@layer utilities`, also gewinnt
  `:where(.p-6)` wieder ueber das `*`. `box-sizing` ist im Reset entfallen,
  weil Tailwind-v4-Preflight das schon auf `*, ::before, ::after` setzt.
- Verifiziert end-to-end im Browser (Playwright gegen lokalen Docker-
  Stack): Card-Padding `0px → 24px`, Nav-Item-Padding `0px → 12px 16px`.
  Sidebar, Karten und Layout sind wieder so, wie sie vor 1.4.0 aussahen.

## [1.4.1] - 2026-05-03

### 🐞 Bugfix — CSS-Bruch nach Update bei stale Service-Worker
- **Symptom**: Nach Update auf 1.4.0 lieferte ein Native-Install dem Browser
  fuer alte hashed CSS-URLs (`/assets/index-OLDHASH.css`) die `index.html`
  zurueck — `200 OK` mit `Content-Type: text/html`. Browser verwirft das
  als Stylesheet, Seite landet komplett ungestyled, bis der User den
  Service Worker manuell unregistert. Erstmals durch Tailwind v3 → v4 in 1.4.0
  ausgeloest, weil sich saemtliche Asset-Hashes aenderten.
- **Root Cause**: `SPAFallbackMiddleware` in `backend/app/main.py` lieferte
  bei *jedem* GET-404 ausserhalb `/api/` die `index.html` aus — auch fuer
  Asset-Pfade. Stale-SW-Klienten bekamen so HTML als CSS und cachten den
  kaputten Zustand.
- **Fix**: Asset-foermige Requests (letztes Pfad-Segment hat eine Endung,
  kein `Accept: text/html`) bekommen jetzt einen echten 404. `/assets/*`
  short-circuit-t unabhaengig vom Accept-Header. SPA-Navigationen
  (`Accept: text/html`) erhalten weiterhin `index.html`. Damit erholt
  sich jeder Browser beim naechsten Refresh selber.
- **Bonus**: Die SPA-Fallback-Response umging bisher die `SecurityHeaders`-
  Middleware — `/login` & Co. lieferten *keine* CSP/HSTS/X-Frame-Options.
  Die Fallback-Response uebernimmt diese Header jetzt aus der inneren
  Middleware-Kette (Defence-in-Depth-Parity mit Docker-Mode + nginx).
- **Refactor**: `SPAFallbackMiddleware` aus dem `if SERVE_FRONTEND:`-Block
  in `backend/app/main.py` nach `app/middleware/static_serving.py`
  ausgelagert (importierbar, testbar). 10 Unit-Tests in
  `backend/tests/test_spa_fallback.py` decken Asset-404, Navigation-mit-
  index.html, Header-Propagation und SPA-Routes-mit-Punkt ab.

### 🚀 Feature — ConfigPage im Setup-Wizard (Erst-Admin-Setup)
- Neue Wizard-Page **"Konfiguration"** zwischen Welcome und Progress,
  nur im Fresh-Install / Repair-Modus aktiv. Fragt Praxis-Stammdaten
  (Name, Adresse, Bundesland-Dropdown mit allen 16 Bundeslaendern fuer
  Feiertags-Sync) und den Admin-Account (Username, Email, Vor-/Nachname,
  Passwort + Wiederholung) ab. Live-Validation matched 1:1 die
  Backend-Bootstrap-Regeln (`backend/app/main.py:_WEAK_ADMIN_PASSWORDS`,
  Min-Length 12) — der Wizard kann nichts durchwinken, was das Backend
  beim Start ablehnen wuerde.
- **PraxisZeitConfigWriter** (Core) generiert daraus eine vollstaendige
  TOML-`praxiszeit.conf` mit korrekt-escaped Strings (Backslash, Quotes,
  Steuerzeichen via `\uXXXX`). Schreibt UTF-8 **ohne BOM** (sonst bricht
  der Backend-TOML-Parser, F-053). Default-Sektionen ([server],
  [database], [security], [backup] etc.) bleiben bei sicheren Werten.
- **ScriptRunner** akzeptiert optional `PraxisZeitConfigValues`: nach
  dem File-Copy aber **vor** `setup.bat` wird die User-Config nach
  `<installDir>\config\praxiszeit.conf` geschrieben. setup.bat sieht
  das File schon und ueberspringt die `conf.example`-Vorlage —
  Backend-Bootstrap legt beim ersten Service-Start den User-gewaehlten
  Admin an, kein "BITTE_AENDERN"-Crash mehr.
- **Update-Pfad bleibt unangetastet**: ConfigPage wird nur fuer
  Fresh/Repair gebaut, im Update behaelt der Wizard die existierende
  praxiszeit.conf (User-Anpassungen wuerden sonst ueberschrieben).
- Step-Indicator im Footer wird **dynamisch** aus der Page-Anzahl
  generiert (3 Dots fuer Update, 4 Dots fuer Fresh). Welcome,
  ConfigPage und Done bekommen Animation/Brand-Colors fuer aktiven
  und abgeschlossenen Status.
- Done-Page zeigt jetzt eine konkrete Login-Anweisung ("Sie koennen
  sich jetzt mit dem Admin-Account `<username>` anmelden") statt der
  alten Formulierung "muss config\\praxiszeit.conf einmalig angepasst
  werden". Customer-Onboarding-Flow ist damit komplett unattended.
- 30 neue Unit-Tests fuer `PraxisZeitConfigWriter` (TOML-Escaping,
  Validation matched Backend-Regeln, UTF-8-ohne-BOM-Roundtrip).
  Gesamt-Testanzahl im Setup-Projekt: **73 / 73 grün**.

## [1.4.0] - 2026-04-25

### 🚀 Feature — Single-File `setup.exe` mit eingebettetem Payload
- **Eine Datei, ein Doppelklick**: `praxiszeit-1.4.0-setup-windows-x64.exe`
  (~445 MB) enthält jetzt das **komplette Payload** (Python-Embeddable,
  PostgreSQL-Installer, Backend, Frontend, nssm, alle .bat/.ps1-Scripts)
  als embedded resource. Beim Doppelklick (UAC → Admin) extrahiert die
  EXE den Payload nach `%TEMP%\praxiszeit-setup-<guid>` und ruft die
  bestehenden Install-Scripts auf — kein vorheriges ZIP-Entpacken,
  kein .NET-Runtime auf dem Zielserver. Cleanup nach Abschluss.
- **DB-Backup vor Update ist Pflicht** und wird in der Welcome-Page
  explizit beworben. Update-Pfad ruft `update-wizard.ps1 -Headless`
  auf, dessen Schritt 2 ein vollstaendiges `pg_dump` nach
  `data\backups\` schreibt — auch bei spaeterem Fehler bleiben alle
  Daten unversehrt.
- **Architektur-Entscheid**: Wir reimplementieren die 1436+ Zeilen
  bewaehrter `.bat`/`.ps1`-Logik (cp1252-Edge-Cases, Junctions,
  EDB-Aufraeumung, RLS-Kontext, robocopy-Excludes, F-037 ACL-Fix)
  bewusst NICHT in C#. Die EXE ist eine GUI-Huelle, die die getesteten
  Scripts unveraendert ausfuehrt → ZERO Regressionsrisiko fuer die
  Install-Logik beim Kunden.
- `update-wizard.ps1` neuer `-Headless`-Switch: ueberspringt die
  WinForms-GUI komplett und emittiert maschinenlesbare Marker
  (`[STEP] <id> <status>`, `[LOG] <text>`, `[PROGRESS] <0..100>`,
  `[DONE] <success|fail>`) auf stdout. Avalonia-Wizard parst die
  Marker und rendert daraus Step-Liste, Live-Log und Progress-Bar.
  Default-Verhalten (ohne `-Headless`) unveraendert — der bestehende
  WinForms-Wizard ist 1:1 funktional als Fallback verfuegbar.
- `setup.bat` und `install-service.bat` honorieren ab sofort
  `PRAXISZEIT_NONINTERACTIVE=1` und ueberspringen alle `pause`-Aufrufe
  → der Avalonia-Wizard kann beide unattended ausfuehren ohne
  Subprocess-Hang. Default-Verhalten (manuelles Aufrufen) unveraendert.

### 🛠️ Setup-Wizard — neue Pages, Orchestrator, Live-Progress
- **Progress-Page** (`ProgressPageView.axaml`): zwei-spaltiges Layout
  mit checklistartiger Step-Liste (Status-Punkte: Pending grau →
  Running blau → Ok gruen / Warn gelb / Fail rot) links und
  Konsolen-Log rechts (Consolas, 1000-Line-Cap), oben dezenter
  Progress-Bar in Brand-Primary. Refektiert pro Modus die genauen
  Schritte: Update zeigt 7 Schritte (ACL/Backup/Stop/Copy/Pip/Start/
  Task), Fresh-Install 4 (Copy/Setup/Service/Start).
- **MainWindowViewModel**: orchestriert Welcome → Progress → Done.
  Auf Welcome-"Weiter" extrahiert `EmbeddedPayloadExtractor` das
  ZIP, der `ScriptRunner` startet den passenden Subprocess, Marker
  fliessen via `IProgress<RunnerEvent>` als typed events
  (`RunnerStepEvent`/`RunnerLogEvent`/`RunnerProgressEvent`/
  `RunnerDoneEvent`) in die ViewModel-Layer. UI marshaling via
  `Progress<T>`-SyncContext-Capture, kein `Dispatcher.Post`-Boilerplate.
- **DonePage**: differenziert Erfolg (gruener Checkmark + URL-Karte +
  "Im Browser oeffnen"-Button) vs. Fehler (roter X-Kreis + Hinweis
  auf das automatische DB-Backup unter `data\backups`).
- **Welcome-Page**: zeigt im Update-Modus einen prominenten
  Backup-Callout ("Datenbank wird vor dem Update gesichert"), damit
  dem Anwender klar ist, dass `pg_dump` automatisch laeuft.
- **app.manifest**: `requireAdministrator` + `dpiAwareness=PerMonitorV2`
  → automatischer UAC-Prompt beim Doppelklick, scharfes Rendering
  auf High-DPI-Displays.
- **Step-Indicator** im Footer: 3 Dots (Welcome / Installation /
  Fertig) zeigen Fortschritt durch die Wizard-Stages, aktiver Step
  in Brand-Primary, abgeschlossene Steps in Accent-Green.

### 🎨 UI — Installer-Redesign
- Neue zentrale Markenpalette in `App.axaml` (Primary `#0E5BA8`,
  Accent `#13B981`) plus globale Button-Klassen (`primary`, `success`,
  `ghost`) und Card-/Pill-Styles.
- `MainWindow.axaml`: Gradient-Header mit stilisiertem Uhren-Logomark,
  Versions-Pill rechts, Step-Indikator-Punkte im Footer. Fenster auf
  820 × 640 vergrößert, hellgraue Surface-Background-Farbe.
- `WelcomePageView.axaml`: Card-Layout mit Icon-Tiles (Plattform,
  Pfad, aktuelle Version, neue Version), klare Typo-Hierarchie.
- `DonePageView.axaml`: gruener Erfolgs-Checkmark im Gradient-Kreis
  mit Soft-Shadow, "Im Browser oeffnen"-Action-Button, separater
  Fehler-Path mit rotem X-Kreis.

### 🔢 Version-Bump
- `backend/app/core/updater.py`, `frontend/package.json` (+ Lockfile)
  und `tools/build-release.sh` von **1.3.7 → 1.4.0**. Der
  Build-Konsistenz-Check (F-055-Followup) haelt die Stellen synchron.

### 📦 Build-Pipeline
- `tools/build-release.sh` Phase 5: erst Windows-Tree zusammenbauen,
  dann **Payload-ZIP als Build-Artefakt** unter
  `build/payload-X.Y.Z-windows-x64.zip`, dann `dotnet publish` mit
  `-p:PayloadZipPath=...` → EXE bekommt das ZIP als Manifest-Resource
  mit stabilem `LogicalName=praxiszeit_payload.zip`. Output-Naming:
  `praxiszeit-${VERSION}-setup-windows-x64.exe` damit der
  Phase-7-`sha256sum`-Glob die EXE mit aufnimmt. Fallbacks fuer
  fehlendes `.NET-SDK` und fehlendes `zip` (PowerShell
  `Compress-Archive`) sind erhalten.

## [1.3.7] - 2026-04-23

### ✨ Feature — Urlaub / Anträge stornieren (Issue #90)
- **`DELETE /api/vacation-requests/{id}`** erlaubt zusätzlich zur
  bisherigen PENDING-Zurücknahme jetzt auch das Stornieren eines
  bereits **genehmigten** Antrags, solange der Zeitraum noch
  **in der Zukunft** liegt (`vr.date > heute`). Beim Storno werden
  die zugehörigen `Absence`-Tage (matched auf `user_id`, Datumsbereich
  der VR, gleicher `absence_type`) gelöscht, ein Audit-Log-Eintrag pro
  Tag geschrieben (`source=vacation_request_cancel`), und die VR auf
  `withdrawn` geflipt. Angefangene/abgelaufene Urlaube sind bewusst
  nicht stornierbar (Arbeitstag ist bereits ausgefallen).
- **Neuer Admin-Endpoint `DELETE /api/admin/vacation-requests/{id}`**
  mit identischer Semantik für Admin-on-behalf-Storno; tenant-scoped
  und per `with_for_update()` gegen Race-Conditions beim gleichzeitigen
  Approve/Cancel-Click abgesichert.
- **Frontend**: "Stornieren"-Button jetzt auch bei genehmigten
  zukünftigen Urlauben sichtbar — im Mitarbeiter-Kalender
  (`AbsenceCalendarPage`) und auf der Admin-Seite
  (`VacationApprovals`). Bestätigungsdialog erklärt, dass die
  Abwesenheitstage mitgelöscht werden.
- **Tests:** Neues `tests/test_vacation_request_cancel.py` (11 Cases)
  deckt alle 4 VR-Status × {future, today, past} × {employee, admin,
  cross-user} Kombinationen ab.

### 🟡 Security — Dependency-Patches (Issue #85)
- **`python-dotenv` 1.0.* -> >=1.2.2** (GHSA-mf9w-mj56-hr94) —
  Symlink-following in `set_key()` erlaubte Arbitrary-File-Overwrite
  via Cross-Device-Rename-Fallback. Nur indirekt durch
  pydantic-settings `.env`-Loading genutzt; Pin hebt Floor auf das
  gepatchte Release.
- **`Tmds.DBus.Protocol` 0.90.3 -> 0.92.0** (GHSA-xrw6-gwf8-vvr9,
  HIGH) — malicious D-Bus peers konnten Signals spoofen und FDs
  erschoepfen. Transitive Dep von Avalonia 12.0.0 im neuen
  `installer/setup/` Projekt; expliziter `PackageReference`-Pin
  in `PraxisZeit.Setup.csproj` bis Avalonia selbst bumped. Macht
  den `dotnet build` NU1903-Warn-Free.

### 🧹 Cleanup
- Template-Stub `installer/setup/src/PraxisZeit.Setup.Core/Class1.cs`
  aus `dotnet new classlib`-Scaffolding entfernt (Issue #87).

### 📝 Docs
- `CLAUDE.md` "Native Installer" erweitert um Abschnitt zum
  Avalonia-Installer unter `installer/setup/` inkl. Build-Commands,
  .NET 10 Abhaengigkeit und Solution-Struktur; Hinweis auf
  `tools/generate-self-signed-cert.py` und auf die BOM-Falle in
  `praxiszeit.conf` (Issue #86).

## [1.3.6] - 2026-04-17

**Hotfix-Release direkt im Anschluss an 1.3.5.** Behebt zwei Fehler
die beim Live-Update eines Kundenservers sofort aufgefallen sind:
Footer-Versionsanzeige und kaputter `Step-PipInstall` im Update-
Wizard.

### 🔴 Frontend-Footer zeigte falsche Version
- **`frontend/package.json` von 1.3.0 auf 1.3.6** gebumpt. Das Feld
  wird in `vite.config.ts` als `__APP_VERSION__`-Define eingebettet
  und in `Layout.tsx:345` als `v{__APP_VERSION__}` im Footer
  gerendert. Seit Release 1.3.0 hat niemand es mehr hochgezogen —
  alle 1.3.1/1.3.2/1.3.3/1.3.4/1.3.5-Pakete haben Backend-Version
  korrekt aber Footer falsch ("v1.3.0") angezeigt. Backend
  (`/api/health`) war immer korrekt, nur die UI hat gelogen.
- **`tools/build-release.sh` Version-Drift-Check** — vor dem Frontend-
  Build wird jetzt `frontend/package.json` gegen `APP_VERSION`
  validiert und der Build bricht mit klarer Fehlermeldung ab wenn
  die zwei divergieren. Verhindert den Rueckfall.

### 🔴 Update-Wizard pip-Install crashte auf Kundenserver
- **F-056: `installer/windows/update-wizard.ps1 Step-PipInstall`** —
  fuehrt jetzt `get-pip.py --force-reinstall` **vor** dem
  `pip install -r requirements.txt` aus. Ursache war: `Step-CopyFiles`
  nutzt Robocopy mit Excludes fuer `data/`, `config/`, `logs/`, aber
  nicht fuer `bin/python/Lib/site-packages/`. Robocopy merged Files,
  loescht aber keine stale Dateien. Beim 1.3.3 -> 1.3.5 Update ist
  dadurch `pip._vendor.resolvelib/` in einem inkonsistenten Mix aus
  alten + neuen Files gelandet und `pip install` hat mit
  `ImportError: cannot import name 'RequirementInformation' from
  pip._vendor.resolvelib.structs` gecrasht. `get-pip.py
  --force-reinstall` baut pip + vendored deps sauber neu, macht den
  Schritt idempotent.

## [1.3.5] - 2026-04-17

**Audit-Response-Release.** Adressiert die Findings aus einem kritischen
Security-/ArbZG-/UX-/Test-Audit (PR #89). Kern: zwei neue Middleware-
Ebenen (License-Readonly, Request-Size-Limit), neuer Superadmin-Router
fuer §16-Notfall-Export, TOTP-Replay-Schutz per DB-Migration, neue
Admin-Change-Request-UI, sowie ein Frontend-Util das ArbZG-Warnungen
einheitlich anzeigt. Reiner Additiv-Release, keine Breaking Changes
ggue. 1.3.4.

### 🔴 Security — Dependency-CVEs gepatcht
- **`axios` 1.13.5 -> 1.15.0** (GHSA-3p68-rc4w-qgx5, GHSA-fvcv-3m26-pcqx)
  — NO_PROXY Hostname Normalization Bypass + Cloud Metadata
  Exfiltration via Header Injection Chain (beide SSRF-Eskalations-
  Vektoren, beide fixed in 1.15.0).
- **`follow-redirects` 1.15.11 -> 1.16.0** (GHSA-r4q5-vmmm-2653) —
  leaks Custom Authentication Headers to Cross-Domain Redirect
  Targets. Ueber `overrides` in `frontend/package.json` forciert, da
  transitive Dep via axios.
- **`pytest` 8.x -> >=9.0.3** (GHSA-6w46-j5rx-g56g) — vulnerable
  tmpdir handling.

### 🔴 Security
  `users`-Table ein `last_totp_counter` (bzw. Replay-Tracking) hinzu.
  Verhindert, dass ein bereits akzeptierter 6-stelliger TOTP-Code im
  selben 30-Sek-Fenster ein zweites Mal akzeptiert wird.
  Test: `tests/test_totp_replay.py`.
- **LicenseReadOnlyMiddleware** (`app/middleware/license.py`) — blockt
  alle schreibenden HTTP-Methoden (POST/PUT/PATCH/DELETE) bei
  abgelaufener Lizenz mit `403` und liefert nur noch Read-Only-API.
  Registriert global in `main.py`, deckt damit neue Writer-Endpoints
  automatisch ab (keine Per-Route-Dependency noetig).
- **Request-Size-Limit** — Middleware-Enforcement fuer Body-Groesse
  plus Regressions-Test `tests/test_request_size_limit.py`.
- **Cross-Tenant-API-Tests** (`tests/test_cross_tenant_api.py`,
  224 LOC) — systematische Negativ-Tests gegen alle Tenant-ueberquerende
  Angriffsvektoren (Read/Write/Delete auf fremde `tenant_id`).
- **Concurrency-Tests** (`tests/test_concurrency.py`, 170 LOC) —
  Postgres-only Race-Tests fuer `clock_out` / Absence-Unique-Constraint
  / Change-Request-Approval.

### 🟡 Superadmin / DSGVO-Art.20
- **Neuer Superadmin-Router** `/api/superadmin/*`
  (`app/routers/superadmin.py`, 205 LOC). Erfordert User **ohne**
  `tenant_id` (`require_superadmin`-Dependency). Zweck: §16-Notfall-
  Export deaktivierter Tenants. Setzt `set_superadmin_context(db)` um
  RLS zu umgehen und kann tenant-uebergreifend lesen/exportieren.

### 🟡 Change-Request-Workflow
- **Admin-Change-Requests-UI** (`pages/admin/ChangeRequests.tsx`,
  130 LOC) — endlich ein Admin-Frontend fuer die CR-Approval. Davor
  war das nur ueber die API ansteuerbar.
- **Precondition-Checks vor Status-Aenderung** in
  `admin_change_requests.py` (Race-Condition-Fix) +
  `change_request.py` Schema erweitert.

### 🟡 ArbZG-Warnings (Frontend)
- **Neues Util `utils/arbzgWarnings.ts`** + Tests
  (`arbzgWarnings.test.ts`). Alle ArbZG-Warnungen aus API-Responses
  werden ab jetzt zentral ueber `showArbzgWarnings(toast, warnings)`
  angezeigt. `StampWidget` und `TimeTracking` wurden umgestellt —
  statt duplizierten `if warnings.includes(...)`-Bloecken pro Seite.
- **ToastContext**: severity-basierte Default-Dauern (success 3s,
  error 8s, warning 6s, info 5s) damit Ruhezeitwarnungen lang genug
  stehen. Aufrufer muessen die Dauer **nicht** mehr pro Call setzen.

### 🟡 Exporte
- **ODS-Export** (`ods_export_service.py`) — Review-Fixes + neuer Test
  `tests/test_ods_export_service.py` (125 LOC).
- **reports.py** um ~80 LOC erweitert (Multi-Entry-Export + Report-
  Fixes, deckt die Mehrfachbuchung pro Tag korrekt ab).

### 🟡 Middleware / Infrastruktur
- **`middleware/static_serving.py`** — SPA-Fallback-Middleware (+75
  LOC): saubere Trennung zwischen API-Pfaden und SPA-Routes fuer den
  Native-Modus (`SERVE_FRONTEND=True`).
- **`middleware/auth.py`** — kleinere Haerteanpassungen (+15 LOC).
- **`auth_service.py`** +60 LOC, **`auth.py` Router** angepasst fuer
  TOTP-Replay + Login-Haertung.

### 🟡 Build / CI
- **`scripts/local-ci.sh`** gruendlich ueberarbeitet — split nach
  SQLite-Unit vs Postgres-Integration (RLS + Concurrency),
  vitest/tsc/eslint/vite build/e2e in einem Wrapper.
- **`frontend/vite.config.ts` + `tsconfig.json`** — Test-Pfade
  integriert, neue Frontend-Utils (`errorMessage.test.ts`,
  `formatters.test.ts`) laufen jetzt in der CI.
- **`deploy.sh`** um Smoke-Test-Steps erweitert (+14 LOC).

### 📝 Vorbereitung fuer 1.4.0
- **Avalonia-UI-Installer-Scaffolding** unter `installer/setup/`
  (C# / Avalonia, `1.4.0-alpha.1`). Noch **nicht** Teil des
  ausgelieferten Pakets — wird ab 1.4.0 als `praxiszeit-setup.exe`
  den NSSM/setup.bat-Stack bei Neuinstallationen ersetzen.

## [1.3.4] - 2026-04-11

**Massives Cleanup-Release nach einer Live-Debugging-Session auf einem
Kunden-Windows-Server.** Alle 1.3.x-ZIPs davor (1.3.0 bis 1.3.3) hatten
einen kritischen Auslieferungs-Bug: das **Frontend-Bundle** war ein
uralter vor-Sprint-1.3.0-Build (ohne CSRF-Interceptor), weil
`tools/build-release.sh` bei existierender `frontend/dist/` den
vite-Build uebersprang. Kombiniert mit dem neuen CSRF-Middleware-Check
im Backend hat das jede mutating Operation aus dem Browser zum 403
gemacht. Der gesamte Tag war im Wesentlichen eine Kaskade aus diesem
einen Auslieferungsfehler + Follow-up-Bugs.

### 🔴 Auslieferungs-Bug (hoch kritisch)
- **F-055: `tools/build-release.sh`** baut das Frontend jetzt **immer**
  neu (vite build, 5-10 Sek). Die alte "skip if dist/ exists"-
  Optimierung wird nur noch greifen wenn explizit `--skip-frontend`
  uebergeben wird, und selbst dann prueft sie dass dist/ wirklich da
  ist. Ohne diesen Fix haben alle 1.3.0-1.3.3-ZIPs stale Frontend
  mitausgeliefert. Der Symptom ist jede mutating Operation -> 403
  CSRF, obwohl Backend+Middleware korrekt waren.

### 🔴 Process Manager Fixes
- **F-053: `praxiszeit-server.py` ssl_cert Pfad-Resolution** —
  relative Pfade in `praxiszeit.conf` (z.B. `"config/ssl/cert.pem"`)
  werden jetzt relativ zu `BASE_DIR` (Install-Root) aufgeloest, nicht
  mehr relativ zu `CONFIG_DIR`. Der alte Code hat aus
  `config/ssl/cert.pem` -> `<install>/config/config/ssl/cert.pem`
  gemacht und die Datei nie gefunden. Resultat: `SSL cert/key not
  found` trotz vorhandener Dateien, Startup ohne TLS.
- **F-054: `praxiszeit-server.py` Health-Check Protocol** — die
  Health-Check-URL wird jetzt an `ssl_enabled` (tatsaechlicher State)
  gekoppelt, nicht an die Truthiness der Config-Strings `ssl_cert` /
  `ssl_key`. Wenn die Config auf Cert-Dateien zeigte die nicht
  existierten, pollte der alte Code `https://localhost:443/api/health`
  gegen einen Plain-HTTP-Server -> TLS-Handshake-Fehler -> 30 Sek
  Timeout -> `uvicorn failed to become healthy` -> NSSM-Restart-Loop.
- **`load_config()` BOM-Toleranz** — `praxiszeit.conf` die mit Notepad
  editiert wurde hat ein UTF-8 BOM am Anfang, `tomllib` knallt dann
  mit `TOMLDecodeError: Invalid statement (at line 1, column 1)` und
  der Service crasht sofort nach dem Start. `load_config` strippt den
  BOM jetzt automatisch mit einer WARN-Meldung und faengt ungueltiges
  UTF-8 / TOML-Syntax-Fehler mit lesbarer Fehlermeldung ab.

### 🔴 Update-Wizard Fixes
- **`update-wizard.ps1` Step-Backup** nutzte
  `$psi.ArgumentList.Add(...)` — das ist eine **.NET 5+ API**, die auf
  Windows-built-in PowerShell 5.1 (.NET Framework 4.x) nicht
  existiert. `$psi.ArgumentList` ist dort `$null`, `.Add()` crasht mit
  "Es ist nicht moeglich, eine Methode fuer einen Ausdruck
  aufzurufen, der den Wert NULL hat". Fix: `$psi.Arguments` als String
  (mit Quoting fuer Pfade mit Spaces).
- **Neue `Step-PipInstall`** — laeuft idempotent nach dem Robocopy
  Dateien-Update und vor dem Service-Start. Fuehrt
  `python -m pip install --quiet -r requirements.txt` aus. Ohne diesen
  Schritt hatten Updates zwischen Releases mit neuen Python-
  Dependencies keine Chance zu funktionieren, weil der Wizard die
  Files kopiert hat aber das site-packages nie aktualisiert wurde.
- **em-dashes entfernt** aus den Script-Strings (war die 1.3.3
  Hotfix-Ursache, dokumentiert hier fuer den Kontext).

### 🟡 Neues Tool
- **`tools/generate-self-signed-cert.py`** — offizielles CLI-Tool zum
  Generieren von self-signed SSL-Certs via `cryptography`. Parameter:
  `<ip> [<practice_name>] [<out_dir>]`. Setzt Subject CN=IP, SAN mit
  `localhost` + `127.0.0.1` + IP, 10 Jahre gueltig, RSA 2048 +
  SHA-256. Auf Unix zusaetzlich `chmod 0600` auf `key.pem`. Ersetzt
  die Linux-install.sh-openssl-Generation cross-platform und wird in
  der kommenden 1.4.0 `praxiszeit.exe` als optionaler Installer-Step
  eingebaut.
- `datetime.utcnow()` -> `datetime.now(timezone.utc)` im Tool (die
  inline-Variante aus der Live-Debugging-Session hatte
  DeprecationWarnings in Python 3.13).

### 🟡 Build
- `tools/build-release.sh` hat jetzt `--skip-frontend` als Flag (als
  Escape-Hatch, nicht als Default). Default-Version auf `1.3.4`.

### 📝 Bekannte Baustellen fuer 1.4.0
- **Service-Worker + self-signed Cert**: Chrome weigert sich, einen SW
  ueber HTTPS mit untrusted Cert zu registrieren. Fuer Offline-/PWA-
  Features muss das Cert als Trusted Root auf jedem Client installiert
  werden. Workaround fuer die Praxis: SW-Registrierung defensiv
  abschalten wenn das Cert nicht trusted ist.
- **`praxiszeit.exe` als Single-File-Installer** (Inno Setup) — war
  schon im Native-Installer-Design (Spec §6) vorgesehen, ersetzt dann
  `setup.bat` + `install-service.bat` + `update-wizard.*` durch einen
  echten Windows-Installer mit Wizard-Pages. Baustelle fuer 1.4.0.

---

## [1.3.3] - 2026-04-11

**Hotfix: update-wizard.ps1 Parse-Fehler auf deutschem Windows.**

### 🔴 Fix
- **`update-wizard.ps1`**: drei em-dashes (`U+2014`) in Warn-Meldungen
  entfernt (Zeile 373, 391, 396). PowerShell 5.1 auf de-DE Windows
  liest PS1-Dateien ohne BOM als Windows-1252; die UTF-8-kodierten
  em-dashes (`0xE2 0x80 0x94`) wurden als ungueltige String-Abschluesse
  interpretiert und rissen die gesamte Funktion `Step-ACLFix` /
  `Step-Backup` mit einer Kaskade von "missing catch / unterminated
  string / missing closing brace"-Fehlern auseinander. Der Wizard war
  in 1.3.2 deshalb ueberhaupt nicht lauffaehig. Jetzt durchgaengig
  7-bit ASCII in allen Meldungsstrings; `parse-file` vor jedem Build
  sicherstellen.

### Hinweis fuer Dev
Beim Ausliefern von PS1-Dateien via Repo: entweder strikt ASCII oder
UTF-8 **mit BOM** — sonst ueberrascht dich PS 5.1 mit
encoding-abhaengigen Parse-Fehlern auf Kunden-Servern.

---

## [1.3.2] - 2026-04-11

**Grafischer Update-Wizard fuer Windows.**

### 🟢 Neue Features
- **`installer/windows/update-wizard.bat` + `update-wizard.ps1`** —
  WinForms-GUI-Wizard, der eine bestehende Installation auf die
  gebuendelte Version aktualisiert. Erkennt Install-Verzeichnis
  automatisch (Fallback: Folder-Browser), zeigt alte/neue Version im
  Welcome-Screen, walkt durch sechs Schritte mit Live-Log und
  Progress-Bar:
  1. **ACL-Fix** auf `.db-credentials` (F-037, idempotent — greift auch
     bei bestehenden 1.3.0-Installs)
  2. **DB-Backup** via `praxiszeit-server.py backup` (Service laeuft
     noch → pg_dump funktioniert)
  3. **Service stoppen**
  4. **`robocopy`** mit Excludes fuer `data/`, `logs/`, `ssl/`,
     `praxiszeit.conf`, `.db-credentials`, `.secret-key`, `license.key`
     → User-Daten bleiben unangetastet
  5. **Service starten** (Alembic-Migrationen laufen beim Start)
  6. **Scheduled Task `PraxisZeit-Backup`** registrieren/aktualisieren
  Der Wizard refust, aus dem Installationsverzeichnis selbst gestartet
  zu werden (verhindert Self-Overwrite-Korruption). Launcher erzwingt
  Admin-Rechte via `net session`-Check und UAC-Prompt.

### 🟡 Build
- **`tools/build-release.sh`** kopiert `update-wizard.bat` und
  `update-wizard.ps1` ins Windows-Paket. Default-Version auf 1.3.2
  gebumpt. End-of-build-Summary unterscheidet jetzt Erstinstallation
  und Update-Flow.

---

## [1.3.1] - 2026-04-11

**Windows Native: Automatisches DB-Backup + ACL-Fix.**

### 🟢 Neue Features
- **`installer/windows/backup.bat`** — dünner Wrapper um
  `praxiszeit-server.py backup`, loggt nach `logs/backup.log`, erzwingt
  `PYTHONUTF8=1`. Manuell aufrufbar oder via Scheduled Task.
- **`install-service.bat`** legt jetzt neben dem NSSM-Service und der
  Firewall-Regel eine Scheduled Task `PraxisZeit-Backup` an (täglich
  03:00, läuft als `SYSTEM`, damit `.db-credentials` gelesen werden
  kann). Retention (31 Tage default, konfigurierbar via
  `[backup] retention_days`) war bereits in 1.3.0 in `create_backup()`.
- **`uninstall-service.bat` + `uninstall.bat`** entfernen die Scheduled
  Task sauber mit `schtasks /delete`.

### 🔴 Security / Fixes
- **F-037: `_restrict_file_permissions()`** gewährt jetzt zusätzlich
  `BUILTIN\Administrators:(R)` auf `.db-credentials` (via SID
  `*S-1-5-32-544`, locale-unabhängig). Vorher konnte ein manueller
  Admin-Aufruf von `praxiszeit-server.py backup` mit
  `PermissionError: [Errno 13] '.db-credentials'` abbrechen, wenn der
  Service die Datei zuvor als `SYSTEM`+`MACHINE$` geschrieben hatte.
  Die scheduled task lief vorher schon korrekt (als `SYSTEM`), der Fix
  betrifft ausschließlich den interaktiven CLI-Workflow.

### 🟡 Build
- **`tools/build-release.sh`** kopiert `backup.bat` ins Windows-Paket.
  Default-Version auf `1.3.1` gebumpt.

### 📝 Bekannte Lücken (nicht geschlossen)
- **`core/updater.py`** hat noch keinen `apply`-Flow — die Admin-API
  bietet nur `/status` + `/check`, kein `/download` + `/apply`. Das
  pre-update-Backup (Spec §5) ist deshalb leer-konstruiert und wird
  erst mit der Umsetzung der Apply-Route relevant.

---

## [1.3.0] - 2026-04-11

**Großer Security-, Stability-, Performance- und UX-Review — 41 gezielte Fixes.**
362/362 Backend-Tests grün (inkl. 13 RLS-Integrationstests gegen echte
Postgres-DB), Frontend TypeScript + Vite-Build clean, ESLint 9 + flat
config installiert (0 Errors, 86 Legacy-Warnings für späteren Cleanup).

### 🔴 Security (CRITICAL + HIGH)
- **Access-Token raus aus `localStorage`** — Token lebt nur noch im
  Modul-Memory, Session-Recovery über HttpOnly-Refresh-Cookie beim
  App-Start. XSS-Steals-Session-Vektor geschlossen.
- **CSRF Double-Submit-Cookie** — neue `CSRFMiddleware`, nicht-HttpOnly
  `csrf_token` Cookie beim Login/Refresh, `X-CSRF-Token`-Header-Check
  auf allen unsafe Methods.
- **Hardcoded `PraxisZeit2025!` aus Installern entfernt** — PowerShell /
  `/dev/urandom` generiert zur Installationszeit ein Einmal-Passwort.
  `uninstall.bat` + neuer `restore-backup.template.bat` lesen
  `.db-credentials` statt Fallback zu verwenden.
- **`.env` Schutz** — neuer `pre-commit-hook.sh` blockiert `.env`-Commits
  (auch mit `-f`), `init-db-user.sh` lehnt schwache `APP_DB_PASSWORD` ab,
  Dev-`.env` auf zufällige Werte rotiert.
- **Multi-Tenant tenant_id-Filter** — `is_holiday()` + alle Bulk-Deletes
  + Admin-User-Lookups kriegen explizite `tenant_id`-Filter zusätzlich
  zu RLS. Neuer Helper `_get_user_in_tenant()` in `admin_users.py`.
- **Auth-Enumeration-Fix** — Dummy-bcrypt-Verify bei nicht-existenten
  Usern gleicht Timing aus, `_failed_logins` als OrderedDict-LRU mit
  O(1)-Eviction, `move_to_end()` hält legitime Opfer-Lockouts "heiß"
  gegen Attacker-Evict-Flood.
- **`bcrypt_sha256` statt bcrypt** — eliminiert die stillschweigende
  72-Byte-Trunkierung. Opportunistischer Re-Hash beim nächsten Login
  migriert Legacy-Hashes ohne User-Reset.
- **Ed25519-signierte Update-Manifeste** — `updater.py` verifiziert
  Manifest-Signatur vor Download-URL-Vertrauen + Host-Allowlist + HTTPS
  erzwungen. Trust-Root aus `license.py` wiederverwendet.
- **HSTS nur noch auf HTTPS** — verhindert Safari-Brick in Native-HTTP-
  Install.
- **GitHub-Issue-URL-Sanitizer** — `sanitizeGithubUrl()` blockt
  `javascript:`-URLs auf Admin-ErrorMonitoring-Seite.
- **`update_profile` Audit-Log** bei E-Mail-Änderungen.

### 🟠 Stability (HIGH)
- **`with_for_update()` auf CR/VR/Absence/TimeEntry Approval-Paths** —
  schließt Double-Click-Races bei `review_change_request`,
  `review_vacation_request`, `create_absence` (Duplicate-Probe) und
  `admin_update_time_entry`.
- **`create_year_closing` pg_advisory_xact_lock(42, hash(tenant,year))**
  + Pending-CR-Refusal.
- **`_close_stale_entry`** committet nicht mehr mitten im Request,
  schreibt `TimeEntryAuditLog(action="update", source="auto_close")` so
  dass §3 ArbZG-Verstöße vom Vortag nachverfolgbar sind.
- **clock-in §5 DST-Fix** — `datetime.combine(..., tzinfo=LOCAL_TZ)`
  statt naive, korrekte Wall-Clock-Rechnung auch bei Umschalttagen.
- **`get_weekly_hours_for_date` Bypass entfernt** — die zwei lokalen
  Shadow-Helpers in `calculation_service.py` gelöscht, authoritative
  Lookup mit optionalem `wh_changes=` Prefetch. Einziger Ort der
  `user.weekly_hours` direkt liest.
- **`company_closures.py:145`** reicht jetzt `weekly_hours` explizit durch.
- **`AbsenceType.OTHER` Semantik** dokumentiert + Pinning-Test
  `test_absence_type_other_reduces_target_and_ignores_actual`.
- **`vacation_requests.create` Validierung** auf Parität mit
  `create_absence` (Range, first/last_work_day, Dedup, Budget).
- **`get_vacation_account` Div-by-Zero-Fix** — früher Return mit
  `track_hours=False` Sentinel für Users ohne Zeiterfassung.
- **`xls_import_service.execute_import` try/except + rollback +
  Failure-Audit-Log** statt halbimportierter DB.

### 🟡 Performance
- **Migration 031 — Composite-Indexe** `(tenant_id, user_id, date)` auf
  `time_entries` und `absences`, `(user_id, effective_from)` auf
  `working_hours_changes`.
- **`net_hours` `@expression`** — `func.sum(TimeEntry.net_hours)` läuft
  jetzt auf SQL-Ebene (dialekt-portabel mit `CASE` statt `GREATEST`).
- **`date_in_year` / `date_in_month` / `date_in_year_up_to_month`** in
  neuer `services/date_filters.py`. **70+ non-sargable
  `extract('year'|'month', date)`-Sites** umgeschrieben in `reports`,
  `calculation_service`, `journal_service`, `export_service`,
  `ods_export_service`, `time_entries`, `admin_time_entries`,
  `absences`, `vacation_requests`, `rest_time_service`.
- **Reports `/yearly-absences` Bulk-Fetch** aller 5 Absence-Typen in
  einem Query statt N+1 per User per Typ.
- **Per-(tenant_id, year) Holiday-Cache** in `holiday_service` — 
  `is_holiday()` ist O(1) nach erstem Zugriff, Invalidierung auf
  `sync_holidays` / `delete_all_holidays`.
- **`db.close()` vor `StreamingResponse`** in allen 6 Export-Endpoints
  (Excel/ODS/PDF × monthly/yearly/yearly-classic) — keine Pool-
  Connection wird mehr während Download gehalten.
- **Audit-Log Cursor-Pagination** — neuer `before`-Query-Parameter
  (ISO-8601) als bevorzugter Modus, Legacy-Offset bleibt backward-compat.
- **`get_deletion_candidates` Single GROUP BY MAX(date)** statt N+1
  per-User-Lookup.

### 🎨 Frontend UX
- **Dashboard + TimeTracking Async-Cleanup** — `cancelled`-Flag-Pattern
  in allen useEffects, keine setState-after-unmount-Warnings mehr.
- **`formatHoursHM` NaN-Guard** + `parseHours()`-Helper. 5 Form-Sites
  (`UserForm`, `WorkingHoursModal`, `AbsenceCalendarPage`,
  `AdminAbsences`, `Reports`) migriert.
- **Toast-IDs via `crypto.randomUUID()`** — keine React-Key-Kollisionen
  bei Burst-Errors mehr.
- **Router-aware ErrorBoundary** (`key={location.pathname}`) — ein
  broken Page lähmt nicht mehr die ganze SPA.
- **PWA `registerType: 'prompt'`** + Confirm-Dialog statt silent reload
  beim Deploy.
- **`Layout.isActive`** highlighted Sub-Routes korrekt
  (`/admin/users/:id/journal` → "Benutzerverwaltung"-Nav-Entry).

### 🏗️ Infrastructure
- **`deploy.sh`** refuses dirty working tree, pre-migration `pg_dump` via
  `scripts/backup-db.sh`, automatischer `git reset --hard` + Rebuild bei
  Healthcheck-Failure, `PREVIOUS_COMMIT` als Rollback-Target gespeichert.
- **Backend multi-stage Dockerfile** — `gcc` und `postgresql-client` aus
  Runtime raus (nur Build-Stage hat sie). Python gepinnt auf
  `3.12.7-slim-bookworm`. Image ~200MB kleiner.
- **Prometheus + Grafana Image-Tags gepinnt** — `v2.54.1` / `11.2.0`.
- **Grafana provisioned Dashboards locked** — `editable: false`,
  `disableDeletion: true`.
- **`praxiszeit-server.py`** konfigurierbares `bind_address` (für
  127.0.0.1-only Deployments) + loud WARNING bei `0.0.0.0` ohne TLS.
- **ESLint 9 Flat Config** installiert (`eslint.config.js`) — 0 Errors,
  86 Legacy-Warnings. `scripts/local-ci.sh` wrappt Backend-Tests,
  TypeScript, ESLint, Vite-Build (und optional E2E) in eine Pipeline.
- **pre-commit Hook** (`scripts/pre-commit-hook.sh` +
  `scripts/install-git-hooks.sh`) blockt `.env`-Commits und
  `PraxisZeit2025!`-Referenzen.

### Breaking Changes / Migration Notes
- **Alembic-Migration 031** läuft automatisch beim nächsten
  `alembic upgrade head`. Erzeugt drei `CREATE INDEX` — keine Daten-
  migration.
- **APP_DB_PASSWORD**: Dev-`.env` auf zufälligen Wert rotiert. Bei
  bestehenden Docker-Volumes muss das DB-User-Passwort einmalig per
  `ALTER ROLE praxiszeit_app PASSWORD '<new>'` synchronisiert werden —
  oder Volume neu anlegen (neues `init-db-user.sh` setzt es dann
  automatisch).
- **SECRET_KEY**: Dev-`.env` rotiert. Existing-Sessions werden beim
  Restart ungültig — User müssen sich einmal neu einloggen.
- **Legacy bcrypt-Hashes** werden beim nächsten erfolgreichen Login
  automatisch auf `bcrypt_sha256` migriert — kein Passwort-Reset nötig.
- **CSRF-Token**: Frontend-Interceptor setzt den neuen Header
  automatisch. Dritt-Client-Integrationen (pure Bearer-API-Clients)
  sind nicht betroffen, die CSRF-Middleware prüft nur bei vorhandenem
  `csrf_token`-Cookie.
- **GitHub-Actions deaktiviert** (Repository-Level) während dieser PR.
  Vor Production-Release wieder aktivieren:
  `gh api repos/phash/praxiszeit/actions/permissions -X PUT --input - <<< '{"enabled":true}'`

### Documentation
- Ausführliche Sprint-Dokumentation in Commit-Message
- PR-Body mit gruppierten Fixes nach Priorität
- neue Migration-Notes für 1.3.0

## [1.2.1] - 2026-04-07

### Bug Fixes (Native Windows Installation)
- **psql -v Interpolation:** Variable-Substitution funktioniert nicht mit `-c` auf PostgreSQL 18.3/Windows — direkte SQL-Strings statt `-v`/`:'var'`
- **Python 3.13 Glob-Expansion:** `*` in subprocess-Argumenten wird auf Windows als Glob expanded — explizite Werte statt Wildcards
- **SYSTEM-Permissions:** `.db-credentials` war fuer NSSM-Service (SYSTEM-Account) nicht lesbar — `SYSTEM:(R,W)` hinzugefuegt
- **cp1252 UnicodeEncodeError:** Emoji-Output crasht im NSSM-Service — `PYTHONUTF8=1` fuer uvicorn-Subprozesse
- **Config-to-Env Bridge:** `SECRET_KEY`, `ADMIN_EMAIL` etc. fehlten als Env-Vars fuer Backend — TOML-Config-Werte werden in `cmd_start()` gesetzt
- **FRONTEND_DIR:** Relativer Pfad im Native-Modus falsch aufgeloest — absoluter Pfad via `APP_DIR / "frontend"`
- **LICENSE_KEY_PATH:** Relativer Pfad nicht auffindbar vom Backend-CWD — wird zu absolutem Pfad aufgeloest
- **SPA-Fallback 405:** Catch-All `@app.get("/{full_path:path}")` verursachte 405 fuer POST/PUT/DELETE API-Requests — ersetzt durch `SPAFallbackMiddleware`
- **Session-Verlust:** `SECRET_KEY` wurde bei jedem Restart neu generiert (alle JWTs ungueltig) — Key wird in `config/.secret-key` persistiert
- **cookie_secure ohne SSL:** Secure-Cookie bei HTTP-Verbindung vom Browser abgelehnt — `cookie_secure=false` fuer Nicht-SSL-Setups

### Documentation
- Neue Doku: `docs/NATIVE-WINDOWS-PITFALLS.md` — 10 Fallstricke mit Loesungen und Deployment-Checkliste
- CLAUDE.md um Native-Windows-Regeln erweitert

## [1.2.0] - 2026-04-03

### Features
- **Überstundenausgleich korrigiert:** Soll bleibt bestehen, Ist = 0h — Überstundenkonto sinkt korrekt um Tagessoll
- **Absences mit Start-/Endzeit:** Abwesenheiten können optional Start-/Endzeit haben ("ganzer Tag" wenn leer)
- **Änderungsanträge für Abwesenheiten:** Mitarbeiter können Krank, Fortbildung, Urlaub etc. per CR beantragen (entry_kind="absence")
- **Journal Multi-Entry:** Tage mit mehreren Einträgen zeigen jeden Eintrag auf eigener Zeile mit Typ
- **Gemischte Tage:** Arbeitszeit + Absence am selben Tag korrekt dargestellt und berechnet
- **Admin CR-Filter:** User-Dropdown + Zeitraum-Filter (1M/3M/Jahr/Vorjahr/freier Zeitraum)
- **Echtzeit-Ruhezeitwarnung:** Warnung beim Einstempeln wenn <11h seit letztem Arbeitsende (§5 ArbZG)
- **Pausen-Mindestdauer:** Warnung bei Pausenabschnitten <15 Minuten (§4 Satz 2 ArbZG)
- **DSGVO sick_hours opt-in:** JSON-Reports maskieren Krankheitsdaten ohne explizites opt-in

### Bug Fixes
- CR-Approval Race Condition: Status wird erst nach Precondition-Checks gesetzt
- CR-Approval: Unique-Constraint-Check bei Datumsänderung
- CR-Approval: Nutzt jetzt CR-Tenant-ID statt Admin-Tenant-ID
- Absence-CRs: Duplikat-Prüfung für pending Anträge
- TimeEntry-CRs: Duplikat-Check für CREATE-Anträge repariert
- UPDATE-CRs: Zukunftsdaten blockiert, start >= end Validierung
- DELETE-CRs: Entry-Existenzprüfung vor Status-Änderung
- Journal: SICK-Tag nutzt daily_target statt absence_sum
- Journal: Absence-Ordering deterministisch (.order_by type)
- Mixed-Day: VACATION/OTHER/OVERTIME reduzieren Soll korrekt
- Mixed-Day: Absence-Erstellung löscht nicht mehr alle TimeEntries (keep_time_entries)
- Mixed-Day: Delete löscht nur gezielten Eintrag, nicht Absence
- Sick Absence: Nutzt historische weekly_hours statt aktuelle
- Cross-Year Vacation: Budget-Check pro Jahr statt nur Startjahr
- Overlapping Absences: Verschiedene Typen am selben Tag blockiert
- net_hours: Floor bei 0 (kann nicht negativ werden)
- Export: Mehrere TimeEntries pro Tag werden korrekt exportiert
- Export: Historische daily_target pro Tag statt statisch
- Export: "Überstundenausgleich" Label in Absence-Type-Maps
- Export: Night-Work-Days zählt unique Dates statt Entries
- Export: PDF zeigt non-sick Absence-Notes unabhängig von health_data Flag
- ODS: Überstundenausgleich-Spalte in Jahresübersicht ergänzt
- Reports: monthly weekly_hours nutzt historischen Wert
- Dashboard: Missing-Bookings-Query mit Datum-Untergrenze (Performance)
- Vacation-Approval: Historische weekly_hours + Cross-Year-Budget-Check
- User-Purge: VacationRequest FK-Bereinigung verhindert IntegrityError
- DSGVO: Kalender maskiert "sick" → "absent" für nicht-Admins
- Absence-Löschung: Audit-Log vor delete
- Alembic: version_num_width=128 verhindert Spalten-Overflow
- formatHoursSimple: Negative Werte korrekt dargestellt
- Admin 8h-Warnung: DAILY_HOURS_WARNING in Admin-Pfaden ergänzt
- Holiday-Service: is_holiday() mit optionalem Tenant-Filter
- Anonymisierung: Grace-Period Null-Check für Legacy-User

### Tests
- 343 Backend-Tests (vorher 275, +68 neue)
- Absence-Typ-Matrix: Parametrisierte Tests für alle 5 Typen
- Überstundenausgleich: 8 Tests (Soll/Ist, Tagesplan, Journal, kumulativ)
- Jahresabschluss: 8 Tests (Übertrag, Resturlaub, Mid-Year-Hire, Idempotenz)
- Mixed-Day: 4 Tests (Work+Training, Work+Sick, Work+Vacation, Work+Overtime)
- Absence-CRs: 8 Tests (Model, Zeiten, Approval, Journal-Integration)
- Berechnungs-Units: 13 Tests (Target, Actual, Balance, Vacation, Carryover)

### Security & Compliance
- 4 Runden Bughunting-Review (31 Bugs gefunden und gefixt)
- ArbZG-Audit: KONFORM (§2-§18 vollständig geprüft)
- DSGVO-Audit: KONFORM (Art. 5/6/9/15/17/20/25/32 geprüft)
- Security-Review: 0 kritische Schwachstellen

### Migration
- `030` — Absence start_time/end_time + Change Request absence fields (entry_kind, absence_id, proposed/original_absence_type/hours)

---

## [1.1.0] - 2026-03-26

- Multi-Tenant Phase 1-3 (RLS, Tenant-Modell, Auth-Middleware)
- VacationRequest absence_type Erweiterung

## [1.0.0] - 2026-02-14

- Initiales Release
