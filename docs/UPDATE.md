# PraxisZeit aktualisieren (Docker & Native)

So bringen Sie eine **bestehende** Installation auf eine neue Version — ohne
Datenverlust. Datenbank-Migrationen laufen bei jedem Start automatisch.

> **Immer zuerst: Backup.** Vor jedem Update eine Datensicherung ziehen (siehe
> unten je Variante). PraxisZeit speichert ArbZG-pflichtige Daten — §16 verlangt
> 2 Jahre Aufbewahrung.

> **Nach jedem Update: Browser-Hard-Refresh** (`Strg`+`F5` bzw. `Cmd`+`Shift`+`R`)
> oder einmal im Inkognito-Fenster öffnen — sonst lädt der Browser das alte
> Frontend aus dem Cache (Service-Worker/PWA).

> ### ⚠️ Update auf 1.20.0 = Arbeitszeit-Fenster werden zu Arbeitszeit-Blöcken
>
> Die Migration `073_work_blocks` läuft beim ersten Start automatisch. Sie übernimmt
> jedes hinterlegte Soll-Arbeitszeit-Fenster als einen Block je Tag
> („Arbeitszeit-Fenster (Altbestand, nur Kappung)") und **entfernt die alten
> Fenster-Spalten**. Tagessoll, angerechnete Zeit und Überstundensaldo bestehender
> Einträge bleiben unverändert. Danach:
> - Seite neu laden (siehe oben) – ein noch geöffnetes altes Benutzerformular meldet
>   beim Speichern „Bitte Seite neu laden: Die Arbeitszeit-Fenster (Soll-Beginn/Soll-Ende)
>   wurden durch Arbeitszeit-Blöcke ersetzt."
> - Ausgabe der Migration lesen (Docker: `docker compose logs backend`; nativ:
>   `logs/praxiszeit.log`, Zeilen mit `alembic:`). Der Abschnitt zwischen
>   `*** HINWEIS (Migration 073) ***` und `*** ENDE HINWEIS ***` nennt die Zahl
>   der übernommenen Konten und Verlaufszeilen; steht dort „Besonderheiten", die
>   genannten Personen im Dialog „Arbeitszeit anpassen…" prüfen.
> - **Zurück auf 1.19.x nur über das Backup** von vor dem Update. Ein Schema-Downgrade
>   stellt je Tag nur die Hülle der Blöcke (Beginn des ersten bis Ende des letzten
>   Blocks) als Fenster her – Zeit zwischen den Blöcken würde dann wieder angerechnet.

> ### Update auf 1.30.2
>
> Eine Migration läuft beim ersten Start automatisch: `085_max_hours_reason` (zwei neue,
> leere Spalten für die Begründung bei mehr als 10 Stunden am Tag; bestehende Einträge
> bleiben unverändert). Das Update geht aus 1.30.1 oder älter ohne Zwischenschritte
> (Docker mit 1.9.x oder älter: zuerst das PostgreSQL-Upgrade, siehe unten). **Zurück auf
> 1.30.1 nur über das Backup** von vor dem Update: ein Schema-Downgrade bricht ab, solange
> Begründungen für mehr als 10 Stunden erfasst sind.
>
> **Nach dem Update:**
> - **Minijobs mit Arbeitszeitkonto:** Es können erstmals Hinweise auf überfällige Stunden
>   erscheinen. Das ist richtig: PraxisZeit rechnet das Alter der Stunden jetzt ab dem Monat,
>   in dem sie entstanden sind, auch wenn seither ein Jahresabschluss lief. Prüfen Sie die
>   genannten Konten. Den Jahresabschluss müssen Sie nicht wiederholen.
> - **Mehrere Administratoren:** Eigene Anträge genehmigt weiterhin eine andere Person. Soll
>   das anders sein: Einstellungen → „Eigene Anträge von Administratoren“.
>
> Geänderte Hinweise: [Was sich bei Ihren Zahlen ändern kann](#was-sich-bei-ihren-zahlen-ändern-kann).

> ### Update auf 1.30.1
>
> Eine Migration läuft beim ersten Start automatisch: `084_vacation_taken_before`
> (eine neue, leere Spalte in `vacation_supplements`; bestehende Angaben bleiben
> unverändert). Das Update geht aus 1.30.0 oder älter ohne Zwischenschritte (Docker mit
> 1.9.x oder älter: zuerst das PostgreSQL-Upgrade, siehe unten). **Zurück auf 1.30.0 nur
> über das Backup** von vor dem Update: ein Schema-Downgrade bricht ab, solange Tage
> unter „Urlaub vor dem Start“ eingetragen sind.
>
> **Nach dem Update, vor dem Jahresabschluss:**
> - **Urlaub vor dem Start eintragen.** Haben Sie PraxisZeit mitten im Jahr eingeführt,
>   fragt das Programm einmal nach dem Urlaub, der vorher genommen wurde. Gefragt wird
>   nach Personen, die mehr als 31 Tage nach Jahresbeginn (bzw. nach ihrem Eintritt)
>   angelegt wurden; der Hinweis steht im Admin-Dashboard und in der Benutzerverwaltung.
>   „Urlaub nachtragen“ öffnet die Liste. Ist das Jahr schon abgeschlossen, danach den
>   Jahresabschluss erneut erstellen. Erscheint kein Hinweis, ist nichts zu tun.
> - **Frist für Resturlaub einstellen, falls Ihre Praxis eine hat.** Der 31.03. gilt nicht
>   mehr von selbst: Einstellungen → „Resturlaub aus dem Vorjahr“. Ein eigenes Datum bei
>   einzelnen Personen bleibt erhalten (Feld „Resturlaub nehmen bis“). PraxisZeit streicht
>   keinen Urlaub, die Frist ist nur ein Hinweis.
> - **Minijobs mit fester Monatsarbeitszeit und freiem 24. oder 31.12.:** Die an diesen
>   Tagen geplanten Stunden zählen jetzt als Ist. Ist ein betroffenes Jahr schon
>   abgeschlossen, den Jahresabschluss erneut erstellen.
>
> Geänderte Zahlen: [Was sich bei Ihren Zahlen ändern kann](#was-sich-bei-ihren-zahlen-ändern-kann).

> ### Update auf 1.30.0
>
> Eine Migration läuft beim ersten Start automatisch: `083_overtime_payouts` (neue,
> leere Tabelle für „Stunden auszahlen“). Das Update geht aus 1.29.0 oder älter ohne
> Zwischenschritte (Docker mit 1.9.x oder älter: zuerst das PostgreSQL-Upgrade, siehe
> unten). **Zurück auf 1.29.0 nur über das Backup** von vor dem Update: ein
> Schema-Downgrade bricht ab, sobald ausgezahlte Stunden eingetragen sind.
>
> **Nach dem Update bitte prüfen:**
> - **Urlaubsanspruch nach geänderten Arbeitstagen (#629).** Hat jemand seine
>   Arbeitstage pro Woche geändert, bevor Ihre Praxis auf 1.22.0 oder neuer
>   aktualisiert hat, kann im Verlauf noch der alte Anspruch stehen (z. B. 24 statt
>   30 Tage nach dem Wechsel von 4 auf 5 Tage). Benutzerverwaltung → „Arbeitszeit
>   anpassen…“ öffnen: Der Verlauf weist an solchen Zeilen darauf hin, „Korrigieren“
>   berichtigt sie. PraxisZeit ändert keinen Anspruch von selbst.
> - **Jahresabschluss für das laufende Jahr.** Bisher nahm „Jahresabschluss“ das
>   Jahr der Jahresübersicht. Wurde so ein noch laufendes Jahr abgeschlossen, diesen
>   Abschluss löschen („Abschluss {Jahr} löschen“) oder dasselbe Jahr nach seinem Ende
>   neu abschließen: Der neue Abschluss ersetzt den alten vollständig.
>
> Geänderte Zahlen: [Was sich bei Ihren Zahlen ändern kann](#was-sich-bei-ihren-zahlen-ändern-kann).

> ### Update auf 1.29.0
>
> Drei Migrationen laufen beim ersten Start automatisch: `080_wh_change_rotation`
> (Arbeitszeit im Wechsel alle N Wochen, eine neue, leere Spalte in
> `working_hours_changes`), `081_vacation_supplements` (neue Tabelle für
> „Urlaub ergänzen“) und `082_user_last_seen_notice` (neue, leere Spalte in
> `users`: merkt sich je Verwaltungskonto, dass der einmalige Jahresgruß gesehen
> wurde). Das Update geht aus 1.28.2 oder älter ohne Zwischenschritte.
> **Zurück auf 1.28.x nur über das Backup** von vor dem Update: ein
> Schema-Downgrade bricht ab, sobald eine Arbeitszeit im Wechsel oder ergänzter
> Urlaub eingetragen ist. Außerdem neu:
> - **Einmaliger Jahresgruß** für Personen mit Verwaltungsrolle beim ersten Öffnen
>   (Dank, Feedback-Feld – gesendet werden nur Ihr Text, optional eine E-Mail und technische Angaben; nicht öffentlich, lesen können der Entwickler und das Kundenkonto Ihrer Praxis –, Link zur Homepage); nur bis 28.02.2027, Mitarbeitende
>   sehen ihn nie.
> - **Einige angezeigte Zahlen ändern sich** (Korrekturen, meist nur in
>   Sonderfällen) — was wen betrifft: [Was sich bei Ihren Zahlen ändern kann](#was-sich-bei-ihren-zahlen-ändern-kann).
> - **Automatische Abmeldung** nach 12 Stunden ohne Nutzung (spätestens 7 Tage
>   nach der Anmeldung). Docker: änderbar über `REFRESH_TOKEN_IDLE_HOURS` in der
>   `.env`; nativ fest 12 Stunden. Wer beim Update angemeldet ist, bleibt angemeldet; die 7-Tage-Grenze
>   zählt für ihn weiter ab seiner ursprünglichen Anmeldung.
> - **Strengere Passwortregel** für neue Passwörter (keine gängigen Passwörter,
>   kein Praxisname, Monat oder eigener Name, höchstens 128 Zeichen). Bestehende
>   Passwörter bleiben gültig.
> - **E-Mail-Adressen** werden überall gleich geprüft; interne Adressen wie
>   `admin@praxis.local` sind erlaubt. Eine ungültige Adresse für das Start-Konto
>   in der Konfiguration bleibt leer (Hinweis im Protokoll) und lässt sich im
>   Profil nachtragen.
> - **macOS** wird nicht mehr angeboten — siehe [Native → macOS](#macos).
> - **Docker:** Basis-Images und Python-Pakete sind fest eingetragen (Version +
>   Prüfsumme); nginx 1.31.11, Grafana 13.4.1 (migriert beim ersten Start einmalig
>   seine eigene Datenbank, Dashboard und Datenquelle bleiben), Prometheus 3.13.7.
>   Der Update-Ablauf unten bleibt gleich.

> ### Update auf 1.28.2
>
> Korrekturversion ohne Migration (Datenbank bleibt auf `079`). Mitarbeitende
> können im Monatsjournal an einem vergangenen Tag ohne Eintrag eine vergessene
> Abwesenheit beantragen (Krank, Fortbildung, Überstundenausgleich, Sonstiges,
> eigene Gründe). „Gleichmäßig“ mit weniger als 5 Arbeitstagen pro Woche lässt
> sich nicht mehr neu anlegen und nicht auf andere Stunden oder Tage ändern.
> **Bestehende Verträge rechnen unverändert
> weiter**; die Benutzerverwaltung kennzeichnet sie mit **„Tagessoll prüfen“** –
> diese Personen nach dem Update auf „Nach Tagen“ oder „Nach Arbeitsblöcken“
> umstellen. Das Update geht aus 1.28.1 oder älter ohne Zwischenschritte.

> ### Update auf 1.28.1
>
> Korrekturversion ohne Migration (Datenbank bleibt auf `079`). Behoben:
> „Altzeilen anerkennen…“ in der Prüfung des Änderungsprotokolls erscheint jetzt
> für alle betroffenen Altzeilen, nicht nur bei genau einer (relevant nach einem
> Serverumzug oder einer Neuinstallation mit einer Sicherung von vor 1.23.0 ohne
> den alten Schlüssel). Das Update geht aus 1.28.0 oder älter ohne
> Zwischenschritte; für ältere Ausgangsversionen gelten die Hinweise unten.

> ### Update auf 1.28.0
>
> Die Migration `079_shift_plan_rotation` ergänzt Schichtpläne um die Wiederholung
> „im Wechsel“ (drei neue, leere Spalten in `shift_plans`). Bestehende Pläne gelten
> weiter jede Woche; Zeiterfassung, Soll/Ist und Urlaub bleiben unverändert. Das
> Update geht aus 1.27.0 oder älter ohne Zwischenschritte. **Linux nativ:**
> `install.sh` nimmt als Installationsverzeichnis nur noch einen absoluten Pfad und
> bricht bei einem fremden, nicht leeren Ordner vor jeder Änderung ab – für ein
> Update den Ordner der bestehenden Installation angeben (enthält
> `praxiszeit-server.py` bzw. `config/praxiszeit.conf`).

---

## Was sich bei Ihren Zahlen ändern kann

**Mit 1.30.2** ändert sich keine Zahl: Zeiteinträge, Salden, Überstundenkonten und Überträge
bleiben gleich. Anders sind nur die Hinweise zur 12-Monats-Frist bei Minijobs mit
Arbeitszeitkonto. Nach einem Jahresabschluss galt altes Guthaben bisher als im Dezember
entstanden; jetzt zählt der Monat, aus dem die Stunden stammen. Für alte Stunden kann deshalb
erstmals „überfällig“ erscheinen, für junge entfällt ein Dauerhinweis. Weicht ein Übertrag von
Hand vom berechneten Stand ab, nennt der Hinweis Stunden „mit unbekanntem Entstehungsmonat“.

**Mit 1.30.1** ändern sich gespeicherte Zeiteinträge und Überträge nicht. Mit fester
Monatsarbeitszeit (Minijob) und „Frei“ am 24. oder 31.12. steigen Dezember-Ist, Monatssaldo
und Überstundenkonto um die an diesen Tagen geplanten Stunden, auch in früheren Jahren.
„Noch verplanbar“ in der Karte „Urlaub“ enthält den voraussichtlichen Rest aus einem noch
nicht abgeschlossenen Vorjahr. Der Resturlaub sinkt erst, wenn Sie Urlaub vor dem Start
nachtragen. Weitere Korrekturen in ArbZG-Auswertungen und im Jahresreport „Classic“ nennt
das [Änderungsverzeichnis](https://github.com/phash/praxiszeit/blob/master/CHANGELOG.md).

**Mit 1.30.0** ändern sich nur Anzeigen in Sonderfällen, gespeicherte Daten nicht:
In der Woche über den Jahreswechsel und am 1. Januar zeigt PraxisZeit das richtige
Überstundenkonto, auch wenn der Übertrag fürs neue Jahr schon eingetragen ist. Der
Jahresreport „Classic“ nennt als „Vorjahr“ den gespeicherten Übertrag. Führen Sie einen
Jahresabschluss erneut aus oder löschen Sie ihn, teilt PraxisZeit dabei auch die Betriebsferien des Jahres
neu auf (nur mit dem Schalter „Überzählige Betriebsferien als Überstundenabbau“).
Ausgezahlte Stunden senken das Konto erst, wenn Sie welche eintragen.

Mit 1.29.0 korrigiert PraxisZeit einige Rechenfälle. Die meisten Praxen merken
davon nichts: betroffen sind nur bestimmte Konstellationen, und vieles ändert
sich erst, wenn Sie etwas Neues speichern. Die Liste hilft Ihnen, eine
veränderte Zahl einzuordnen.

**Zwei Grundregeln:**

- **Überträge abgeschlossener Jahre ändern sich nie von selbst.** Ein
  Jahresabschluss ist eingefroren: Überträge ins Folgejahr bleiben, wie sie sind.
  Die Anzeige eines abgeschlossenen Jahres kann sich durch die Korrekturen unten
  trotzdem ändern; dann können Sie den Jahresabschluss bei Bedarf erneut
  ausführen. PraxisZeit weist darauf hin, wenn eine Änderung einen Übertrag
  veralten lässt.
- **Der neue Hinweis „Mindesturlaub“ ändert keine Zahl.** Urlaubsanspruch,
  Resturlaub, Prüfungen, Exporte und Jahresabschluss bleiben, wie sie sind. Erst
  wenn die Verwaltung über „Urlaub ergänzen“ selbst Tage einträgt, steigt der
  Anspruch der Person in diesem Jahr.

### Sofort nach dem Update (oder beim ersten Start)

| Was | Wer ist betroffen | Was ändert sich | Was tun |
|---|---|---|---|
| **Feiertage in früheren Jahren** | Nur Praxen mit Zeiten, Abwesenheiten oder einem Eintrittsdatum in einem Jahr, für das noch gar keine gesetzlichen Feiertage angelegt waren (z. B. nachgetragener Dezember des Vorjahres, XLS-Import alter Monate). | Beim ersten Start legt PraxisZeit die fehlenden Feiertage an (danach jede Nacht um 03:05). An jedem nachgetragenen Feiertag ohne Abwesenheit sinkt das Soll um das Tagessoll der Person; Monatssaldo und Überstundenkonto steigen um denselben Betrag (Beispiel Vollzeit, Dezember 2025 in Hessen: 168 h statt 184 h Soll). Lag an dem Tag Urlaub, kostet er keinen Urlaubstag mehr; der Saldo bleibt dann gleich (ebenso an einem Kranktag: Soll und Gutschrift entfallen zusammen). | Nichts. Abgeschlossene Jahre füllt der automatische Lauf nicht; dort bei Bedarf **Einstellungen → Feiertage → Speichern** (auch ohne Änderung des Bundeslands), danach den Jahresabschluss erneut ausführen. |
| **Urlaub an einem nachträglich freien Tag** | Personen mit Urlaub auf einem Tag, der nach der Buchung Feiertag wurde (eigener Feiertag, Bundesland-Wechsel, nachgetragene Feiertage), oder auf einem 24./31.12., der auf „Frei“ steht. | „Genommen“ sinkt, der Resturlaub steigt um 1 Tag je solchem Tag (0,5 bei einem halben Tag), die Urlaubsstunden entsprechend. Ausnahme: steht der 24./31.12. auf „Frei“ mit Anrechnung „Urlaub“, kostet der Tag genau einen Urlaubstag — ein dort gebuchter halber Urlaubstag zählt dann 1 statt 0,5 Tage. Die Abwesenheit bleibt im Kalender stehen. | Nichts. |
| **Festes Monats-Soll (Minijob)** | Personen mit festem Monats-Soll. | Überstundenkonto, Jahressaldo und Verlauf rechnen auf die Minute statt mit gerundeten Monatswerten; das verschiebt sie um wenige Hundertstelstunden (z. B. 34,28 statt 34,32 h nach 11 Monaten). Im Wochenbericht und in der Wochenübersicht des Dashboards ergibt die Summe der Wochen jetzt genau das Monats-Soll (vorher z. B. 46,46 h bei 40,00 h Monats-Soll nach einer Woche unbezahlter Freistellung); gespeichert wird dabei nichts. | Nichts. |
| **Bericht „Höchstarbeitszeit und Pausenausnahmen“** | Tage mit mehr als 6 Stunden am Stück ohne Pause. | Sie erscheinen jetzt unter „Pause zu kurz“ (Spalte „Am Stück > 6 h“), auch rückwirkend für ältere Tage. Zeiten, Salden, Urlaub und Soll ändern sich nicht. | Nichts. |
| **Mitarbeitende ohne Stundenzählung** | Personen, die nie eine Stundenzählung hatten. | Monats- und Wochenbericht, Monatsjournal und die Summenzeilen der Exporte zeigen Ist und Saldo 0 statt der gestempelten Zeit; das Admin-Dashboard zeigt „—“. Die Zeiteinträge selbst bleiben sichtbar. Überstundenkonto, Urlaub und Jahresabschlüsse ändern sich nicht. | Nichts. |

### Erst, wenn Sie nach dem Update etwas speichern

Hier ändert das Update selbst nichts. Die Korrektur greift beim nächsten
passenden Speichern — sie lässt sich aber auch gezielt auslösen.

| Was | Wer ist betroffen | Wann und wie viel | Was tun |
|---|---|---|---|
| **Abwesenheit und Arbeit am selben Tag** | Tage mit Abwesenheit (z. B. Krank) und Zeiteintrag. | Wird am Tag ein Zeiteintrag angelegt, geändert, gelöscht, ausgestempelt, per Antrag geändert, automatisch geschlossen oder per XLS-Import ergänzt, rechnet PraxisZeit die Gutschrift der Abwesenheit auf den nicht gearbeiteten Rest des Tagessolls neu (Beispiel: Tagessoll 8 h, Eintrag 08:00–14:00, Krank 2 h, Ende auf 09:00 korrigiert → Krank 7 h, Tagessaldo ±0 statt −5 h). | Nichts. |
| **Betriebsferien, in denen ein Feiertag weggefallen ist** | Praxen mit Betriebsferien, in denen früher ein Feiertag lag, der inzwischen entfallen ist (eigener Feiertag gelöscht oder verschoben, Bundesland gewechselt). | Je weggefallenem Feiertag kommt eine Schließtag-Buchung je Teilnehmer:in hinzu (als Urlaub oder bezahlte Freistellung: Monatssaldo und Überstundenkonto + Tagessoll, bei Urlaub 1 Urlaubstag weniger; als Überstundenausgleich bleibt der Saldo gleich). Künftige Feiertagsänderungen buchen die betroffenen Tage sofort mit; ein schon vor dem Update weggefallener Feiertag kommt nur über das Speichern der Betriebsferien zurück (eine spätere Feiertagsänderung oder Urlaubsbuchung bucht ihn nicht nach). | Für den Altbestand die Betriebsferien einmal unverändert speichern: **Abwesenheiten → Betriebsferien → Stift „Betriebsferien bearbeiten“ → „Änderungen speichern“**. |
| **„Überzählige Betriebsferien als Überstundenabbau“** | Nur Praxen mit diesem Schalter (Einstellungen → Betriebsferien & Urlaub, Standard aus), deren Aufteilung Urlaub/Überstundenausgleich nach einer früheren Änderung nicht mehr stimmt — nach einer Feiertagsänderung oder einer Änderung des Urlaubsanspruchs (Urlaubs- oder Arbeitstage per Arbeitszeit-Änderung, von Hand eingetragener Übertrag, Jahresabschluss, erster/letzter Arbeitstag). | Beim nächsten Auslöser im Jahr (Privaturlaub, Speichern einer Schließung, Feiertagsänderung, eine der genannten Anspruchsänderungen) wird neu aufgeteilt. Je umgebuchtem Schließtag ändert sich der Resturlaub um 1 Tag und das Überstundenkonto um ein Tagessoll — in die eine oder andere Richtung. | Sofort richtig: die Betriebsferien des Jahres einmal unverändert speichern (wie oben). |
| **Ein- oder Austritt verschoben** | Personen mit Teilnahme an Betriebsferien, deren erster Arbeitstag vorverlegt oder letzter Arbeitstag nach hinten verschoben wird, wenn im neuen Zeitraum Betriebsferien liegen; ebenso neu angelegte Personen mit erstem Arbeitstag in der Vergangenheit. | Beim Speichern bzw. Anlegen der Person werden diese Schließtage gebucht (als Urlaub oder bezahlte Freistellung: Monatssaldo und Überstundenkonto + Tagessoll, bei Urlaub 1 Urlaubstag weniger; als Überstundenausgleich bleibt der Saldo gleich), auch vergangene in Jahren ohne Jahresabschluss. Beim Verkürzen entfallen Schließtag-Buchungen außerhalb des neuen Zeitraums. Die Rückmeldung nennt nachgebuchte und entfernte Schließtage, das Änderungsprotokoll der Person je Schließung eine Sammelzeile. | Wurde der Zeitraum schon vor dem Update erweitert: die betroffene Schließung einmal unverändert speichern. |
| **Eintritt vor die erste Arbeitszeit-Änderung vorverlegt** | Personen mit Arbeitszeitverlauf, deren erster Arbeitstag vor die älteste Verlaufszeile verlegt wird. | Beim Speichern legt PraxisZeit ab dem neuen Eintritt eine Zeile „Automatisch erfasster Ausgangswert …“ mit dem Vertrag an, der am bisherigen ersten Arbeitstag galt. Die neuen Tage rechnen damit statt mit dem heutigen Vertrag (z. B. 30 statt 40 Wochenstunden). | Wurde der Eintritt schon vor dem Update so vorverlegt: im Dialog „Arbeitszeit anpassen…“ eine Änderung ab dem Eintritt mit den damaligen Werten anlegen. |
| **Arbeitszeit-Änderung bei eingetragenen Betriebsferien** | Personen mit Teilnahme an Betriebsferien, bei denen eine neue oder gelöschte Arbeitszeit-Änderung einen Schließtag zum Arbeitstag macht. | Je solchem Tag eine Schließtag-Buchung (als Urlaub oder bezahlte Freistellung: Monatssaldo und Überstundenkonto + Tagessoll, bei Urlaub 1 Urlaubstag weniger; als Überstundenausgleich bleibt der Saldo gleich), mit Rückmeldung und einer Sammelzeile je Schließung im Änderungsprotokoll der Person. Die Vorschau im Dialog zeigt die Zahlen vorher. | Fehlt so ein Tag aus einer früheren Änderung: die betroffene Schließung einmal unverändert speichern. |
| **Teilnahme an Betriebsferien umgeschaltet** | Personen, bei denen nach dem Update der Haken „Nimmt an Betriebsferien teil“ umgestellt wird. | **Aus:** eingetragene Betriebsferien ab morgen werden entfernt (je Schließtag, der als Urlaub zählt, 1 Urlaubstag mehr Rest, Soll wieder voll); heutige und vergangene bleiben, ebenso Jahre mit Jahresabschluss. **An:** alle Betriebsferien offener Jahre im Beschäftigungszeitraum werden eingetragen, auch vergangene – ohne eingetragenen ersten Arbeitstag nur laufende und künftige (je Schließtag, der als Urlaub zählt, 1 Urlaubstag weniger bzw. Überstundenausgleich, bei „Bezahlte Freistellung“ kein Urlaub; Tagessoll entfällt); Tage mit erfasster Arbeitszeit und vorhandene Abwesenheiten bleiben. Das Formular sagt es vor dem Speichern, die Rückmeldung nennt die Zahl, das Änderungsprotokoll der Person je Schließung eine Sammelzeile. | Nichts – bewusst entscheiden, bevor Sie den Haken umstellen. |
| **Arbeitszeit-Änderung macht einen Schließtag arbeitsfrei** | Personen, bei denen eine neue oder gelöschte Arbeitszeit-Änderung einem Schließtag das Soll nimmt. | Die Schließtag-Buchung entfällt (Saldo und Urlaub unverändert, „Urlaub (Std)“ im Bericht sinkt). | Solche Zeilen aus Änderungen vor dem Update räumt das einmalige unveränderte Speichern der Betriebsferien (bei aktiven Teilnehmenden; bei anderen bleiben sie, kosten aber nichts). |
| **Arbeitszeit-Änderung macht einen Urlaubs- oder Freistellungstag soll-frei** | Personen mit Urlaub, bezahlter oder unbezahlter Freistellung an einem Wochentag, der durch eine neue oder gelöschte Arbeitszeit-Änderung kein Soll mehr hat (auch ohne Betriebsferien). | Die Abwesenheit bleibt stehen, zählt aber 0 Stunden (bisher die Stunden des alten Vertrags); Saldo und Urlaubstage unverändert, „Urlaub (Std)“ sinkt. | Nichts. |
| **Übertrag löschen** | Personen mit einem von Hand eingetragenen Übertrag. | Neuer Knopf „Übertrag {Jahr} löschen“ im Dialog „Vorjahresübernahme“ (eigene Handeinträge von vor 1.12.3 erst einmal unverändert speichern, dann erscheint er – nicht bei Überträgen aus einem Jahresabschluss anwenden): danach rechnet das Jahr wie ohne Übertrag (übertragene Urlaubstage fallen weg, das Überstundenkonto beginnt nicht mehr am 01.01. mit diesem Wert). Eine eingetragene 0 bleibt ein Startpunkt des Kontos. | Wer nur einen Urlaubsübertrag eintragen wollte und damit das Überstundenkonto ungewollt auf 0 gesetzt hat: Übertrag löschen und ggf. mit den richtigen Überstunden neu eintragen. |
| **XLS-Import ohne Pausenangabe** | Nur künftige Importe mit einer Tagesspanne von 6:01–6:30 h oder 9:01–9:45 h. | Bis zu 15 Minuten mehr Ist je solchem Tag, weil der Import nur noch die nötige Pause abzieht. Bereits importierte Einträge bleiben. | Nichts. |
| **XLS-Import: mehr als 6 Stunden am Stück** | Nur künftige Importe mit einem Zeitblock über 6 h ohne Pause. | Die automatische Pause setzt dort zuerst 15 Minuten an (bis zu 15 Minuten weniger Ist je Tag). Gehört die Pause in einen schon vorhandenen Eintrag, wird der Tag nicht übernommen („Bitte den Tag von Hand erfassen“). Bereits importierte Einträge bleiben. | Einen übersprungenen Tag von Hand erfassen. |
| **Zeiteinträge, die ohne Oberfläche mit nur einer Uhrzeit bearbeitet wurden** | Nur Einträge ganz vor oder hinter den Arbeitszeit-Blöcken, die über die Schnittstelle mit nur einem neuen Beginn oder Ende geändert wurden (die Formulare schicken immer beide Zeiten). | Beim nächsten Speichern des Eintrags oder einer Arbeitszeit-Änderung, die diesen Wochentag neu kappt, sinkt das Ist des Tages um die zu viel angerechnete Zeit außerhalb der Blöcke. | Nichts. |

Neu gebucht oder umgebucht wird nur in Jahren ohne Jahresabschluss. Berührt eine
Änderung ein abgeschlossenes Jahr, bucht PraxisZeit dort nichts um, sondern zeigt
den Hinweis auf den veralteten Übertrag. Hintergrund zu den Regeln:
[So rechnet PraxisZeit](https://praxiszeit.mr-development.de/anleitung/berechnungen)
und [CHANGELOG](../CHANGELOG.md).

---

## Docker

Die Daten liegen im Docker-Volume `postgres_data` und bleiben über Updates
hinweg erhalten — der `docker compose down`/`up`-Zyklus löscht sie **nicht**
(nur `down -v` würde das Volume entfernen — niemals ungesichert tun).

> ### ⚠️ Update auf 1.10.0 = PostgreSQL-Major-Upgrade (16 → 18)
>
> Ab **1.10.0** bündelt PraxisZeit **PostgreSQL 18** (vorher 16). Ein PG-Major-
> Upgrade ist **nicht in-place**: `postgres:18` kann ein von `postgres:16`
> angelegtes `postgres_data`-Volume nicht starten (es bricht mit einer
> „incompatible"-Meldung ab). Kommst du von **1.9.x oder älter**, nutze den
> **geführten Helfer im Docker-Bundle** statt eines einfachen `up`:
>
> ```bash
> bash update-pg-major.sh   # alter Stack muss noch laufen
> ```
>
> Er sichert die laufende DB, entfernt **nur** das `*_postgres_data`-Volume (die
> #213-Backups im `praxiszeit_backups`-Volume bleiben), startet den frischen
> PG18-Stack und spielt den Dump wieder ein. Manuell:
> `bash backup.sh` → `docker compose down` → `docker volume rm <projekt>_postgres_data`
> → neuen Stack `up -d --build` → `bash restore.sh backups/praxiszeit_<ts>.sql.gz --force-unverified`
> (die alte Version signiert ihre Sicherung noch nicht; der Helper setzt den Zusatz selbst).
> Verifiziert (PG16→18, Daten byte-genau identisch + Login). Spätere 1.10.x-Updates
> bleiben wieder normale In-Place-Updates.

### 1. Backup

```bash
# Im Ordner der LAUFENDEN (alten) Installation ausführen, der Stack muss laufen.
bash backup.sh                 # git-Checkout: bash tools/docker/backup.sh
```

`backup.sh` liest Datenbank und Benutzer aus der `.env` und schreibt die Sicherung
nach `backups/praxiszeit_<JJJJMMTT_HHMMSS>.sql.gz` im Ordner der alten Installation
(git-Checkout: `backups/` im Repo-Root). Den ausgegebenen Dateinamen notieren — die
folgenden Schritte nennen ihn `backups/praxiszeit_<ts>.sql.gz`.

> **Signatur:** Ab 1.23.0 signiert `backup.sh` die Sicherung, und `restore.sh` spielt
> nur signierte Sicherungen ohne Weiteres ein. Läuft noch **1.22.0 oder älter**, schreibt
> das `backup.sh` dieser Version eine Sicherung **ohne** Signatur; die neue Version spielt
> sie nur mit `--force-unverified` ein (siehe unten). Ein von Hand gezogenes
> `pg_dump | gzip` ist ebenfalls unsigniert. Hintergrund:
> [BACKUP.md – Signatur](BACKUP.md#signatur-der-sicherungen).

### 2a. Mit Docker-Paket (Tarball/ZIP, ohne git)

Neues Paket `praxiszeit-<neu>-docker.(tar.gz|zip)` herunterladen und entpacken.
Es entpackt in einen **neuen** Ordner `praxiszeit-<neu>/`.

> **Achtung, Projektname:** Docker Compose leitet den Projektnamen — und damit die
> Namen der Volumes `<projekt>_postgres_data` und `<projekt>_praxiszeit_backups` —
> aus dem **Ordnernamen** ab, solange in der `.env` kein `COMPOSE_PROJECT_NAME`
> steht. Der neue Ordner `praxiszeit-<neu>` ergäbe einen anderen Projektnamen als
> der alte (z. B. `praxiszeit-1201` statt `praxiszeit-1200`) und damit eine
> **neue, leere Datenbank**: Anmelden ginge nur mit dem Initial-Admin, keine
> Mitarbeitenden, keine Zeiten. Der alte Stack liefe zudem weiter und hielte
> Port 80. Deshalb den alten Projektnamen in die `.env` übernehmen (unten,
> Schritt 3). Installationen ab 1.20.1, deren `.env` von `generate-secrets.sh`
> erzeugt wurde, tragen bereits `COMPOSE_PROJECT_NAME=praxiszeit`.

**Die bestehende `.env` übernehmen** (NICHT `generate-secrets.sh` erneut laufen
lassen — das überschriebe Secrets und das Admin-Passwort). Kopierfertig, nur die
beiden Pfade anpassen:

```bash
ALT=/pfad/zur/alten/installation          # Ordner mit der laufenden Version
NEU=/pfad/zum/neuen/praxiszeit-<neu>      # frisch entpacktes Paket

# 1. Projektnamen der alten Installation ermitteln — er bestimmt die Volumes:
PROJEKT="$(cd "$ALT" && docker compose config | sed -n 's/^name: //p')"
echo "Projektname: $PROJEKT"
docker volume ls | grep "${PROJEKT}_postgres_data"   # MUSS eine Zeile zeigen
```

**Nur weitermachen, wenn die letzte Zeile ein Volume `<projekt>_postgres_data`
angezeigt hat.** Bleibt sie leer, stimmt `ALT` nicht oder die alte Installation
läuft unter einem anderen Projektnamen — dann hier abbrechen und `docker volume ls`
prüfen. (In derselben Shell weiter, damit `ALT`, `NEU` und `PROJEKT` gesetzt bleiben.)

```bash
# 2. Alten Stack anhalten — OHNE -v, die Volumes (= Daten) bleiben erhalten:
(cd "$ALT" && docker compose down)

# 3. .env übernehmen und den alten Projektnamen festschreiben:
cd "$NEU"
cp "$ALT/.env" .env
grep -q '^COMPOSE_PROJECT_NAME=' .env || echo "COMPOSE_PROJECT_NAME=${PROJEKT}" >> .env
docker compose config | grep -E '^name:|_postgres_data'   # muss ${PROJEKT} zeigen
# Ab 1.20.3 startet das Backend nicht mehr mit Vorlagenwerten. Diese Zeile muss
# LEER bleiben — sonst den Wert ersetzen (SECRET_KEY: python3 -c "import secrets;
# print(secrets.token_hex(64))", meldet alle Sitzungen ab):
grep -nE '^(SECRET_KEY|ADMIN_PASSWORD)=(<|BITTE_AENDERN|CHANGE_ME)' .env
# Falls SSL genutzt wird, auch das Zertifikat übernehmen:
cp "$ALT/ssl/cert.pem" ssl/cert.pem 2>/dev/null || true
cp "$ALT/ssl/key.pem"  ssl/key.pem  2>/dev/null || true

# 4. Eigene Anpassungen an docker-compose.yml (Port, Prometheus-Port) aus "$ALT"
#    übernehmen — siehe Hinweis unter dem Block —, dann Images aktualisieren und starten.
# Datenbank-Image auf den neuesten 18.x-Patchstand holen (Sicherheitsupdates —
# `up` allein nimmt sonst das bereits vorhandene, ältere Image):
docker compose pull db
# Backend und Frontend neu bauen. Ihre Basis-Images (python, node, nginx) sind
# per Digest festgelegt (backend/Dockerfile, frontend/Dockerfile), ebenso
# Prometheus und Grafana (docker-compose.yml): deren Sicherheitsupdates kommen
# mit der PraxisZeit-Version, `up` lädt ein neu festgelegtes Image selbst.
# Das Backend installiert seine Python-Pakete nur aus requirements.lock
# (geprüfte Versionen mit Prüfsummen) — das Image enthält exakt den Release-Stand.
docker compose build --pull
# HTTP:
docker compose up -d
# ODER HTTPS:
docker compose -f docker-compose.yml -f docker-compose.ssl.yml up -d

# 5. Prüfen, dass die alten Daten da sind:
docker compose ps                                        # alle Dienste "running"/"healthy"
docker compose exec -T db psql -U praxiszeit -d praxiszeit -tAc 'SELECT count(*) FROM users'
```

Danach im Browser mit einem **bestehenden** Konto anmelden und unter
**Mitarbeitende** nachsehen, ob alle Personen und ihre Zeiten da sind. Zeigt
`count(*)` nur `1` (der Initial-Admin) oder fehlen die Mitarbeitenden, lief der
Stack gegen ein neues, leeres Volume:

```bash
cd "$NEU" && docker compose down                     # OHNE -v
docker volume ls | grep postgres_data                # richtiges <projekt>_postgres_data suchen
# COMPOSE_PROJECT_NAME in .env auf dieses <projekt> korrigieren, dann Schritt 4 wiederholen.
# Notfalls: Stack starten und das Backup aus Schritt 1 einspielen:
#   bash restore.sh "$ALT/backups/praxiszeit_<ts>.sql.gz" --force-unverified
```

`--force-unverified` ist nötig, wenn die alte Version 1.22.0 oder älter war: deren
Sicherung trägt keine Signatur, und `restore.sh` bräche sonst ab, ohne die Datenbank
anzufassen. Die Datei stammt aus der eigenen Installation; bei einer signierten
Sicherung schadet der Zusatz nicht.

Das versehentlich angelegte, leere Volume lässt sich danach mit
`docker volume rm <falsches-projekt>_postgres_data` entfernen — **nur** nach
Prüfung, dass es wirklich das leere ist.

> **Eigene Anpassungen an `docker-compose.yml`** (z. B. ein anderer Port als 80
> oder ein freigegebener Prometheus-Port) stehen im neuen Paket wieder auf dem
> Auslieferungsstand und gehen beim Update verloren — die Anwendung lauscht dann
> still wieder auf Port 80. Vor dem `up` übernehmen, oder dauerhaft in eine
> eigene `docker-compose.override.yml` neben der `docker-compose.yml` legen (Compose
> liest sie automatisch mit) und beim Update mitkopieren. **Ports dort mit
> `!override` angeben** — sonst *ergänzt* Compose die Ports der Grunddatei, statt
> sie zu ersetzen, und bindet weiter zusätzlich Port 80 bzw. 9090:
>
> ```yaml
> services:
>   frontend:
>     ports: !override
>       - "8095:80"
>   prometheus:
>     ports: !override
>       - "9090"
> ```
>
> `!override` braucht Docker Compose ≥ 2.24 (`docker compose version`). Prüfen mit
> `docker compose config | grep -A4 "ports:"`.
>
> **Den alten Paket-Ordner nicht mehr starten.** Ein `docker compose up` dort
> nutzt — sobald der Projektname übereinstimmt — dieselben Volumes und startet die
> alte Version gegen die bereits aktualisierte Datenbank. Nach erfolgreichem
> Update löschen oder umbenennen (vorher die `backups/`-Dateien **und** das
> Update-Backup `backups/praxiszeit_<ts>.sql.gz` aus Schritt 1 sichern — es liegt im alten Ordner).

### 2b. Aus dem Quellcode (nur mit git-Zugriff)

> **Von 1.9.x oder älter? Erst das PostgreSQL-Major-Upgrade fahren** — sonst
> scheitert `up --build` am inkompatiblen PG16-Volume (siehe Box oben). Der Helfer
> funktioniert auch aus dem git-Checkout (er findet die `docker-compose.yml` im
> Repo-Root und nutzt `backup.sh`/`restore.sh` daneben):
> ```bash
> cd praxiszeit && git pull                 # holt PG18-Compose + den Helfer
> bash tools/docker/update-pg-major.sh      # Backup → frischer PG18 → Restore
> ```
> Bereits auf 1.10.x? Dann ist es ein normales In-Place-Update:

```bash
cd praxiszeit
git pull
docker compose down
docker compose pull db                 # PostgreSQL-18-Patchstand
docker compose build --pull            # Backend + Frontend neu (Basis-Images per Digest fest)
docker compose -f docker-compose.yml -f docker-compose.ssl.yml up -d   # oder ohne -f … für HTTP
```

### 3. Prüfen

```bash
docker compose ps                      # alle Dienste "Up"/"healthy"
# Bei geändertem Port: http://localhost:<port>/… (bzw. https://…, mit -k bei eigenem Zertifikat)
curl http://localhost/api/health       # {"status":"healthy","database":"connected"}
curl http://localhost/api/system/info   # enthält die neue Version
```

⚠️ Prüfen Sie den **Inhalt** der Antwort, nicht nur den Statuscode: unbekannte
Pfade beantwortet der Webserver mit der Oberfläche (HTTP 200 + HTML), damit die
App auch nach einem Neuladen funktioniert. Ein reiner Statuscode-Test meldet
deshalb auch dann Erfolg, wenn der Pfad gar nicht existiert.

Migrationen werden beim Backend-Start automatisch angewendet
(`docker compose logs backend` zeigt die alembic-Ausgabe). **Lesen Sie diese
Ausgabe:** Migrationen benennen dort Datensätze, die von Hand nachzuziehen sind
— zum Beispiel Mitarbeitende, deren hinterlegte Tagesstunden zusammen mehr als
60 Stunden pro Woche ergeben; deren Vertragswert lässt die Migration bewusst
unverändert.

---

## Native (ohne Docker)

Die native Installation aktualisiert man durch **erneutes Ausführen des
Installers in dasselbe Verzeichnis**. Daten (`data/db`), Konfiguration
(`config/`, inkl. `praxiszeit.conf` mit dem Schlüssel `secret_key` bzw. unter Windows `.secret-key`, `.db-credentials`, `license.key`) und
das Backup-Verzeichnis bleiben dabei erhalten.

### Linux

```bash
# 1. Backup — frischer DB-Dump (Dienst läuft dabei), dann Konfiguration sichern
sudo -u praxiszeit /opt/praxiszeit/bin/python/bin/python3 \
    /opt/praxiszeit/praxiszeit-server.py backup
sudo ls /opt/praxiszeit/data/backups/                  # der neue Dump liegt hier (data/ ist chmod 750)
sudo systemctl stop praxiszeit
sudo cp -a /opt/praxiszeit/config /root/praxiszeit-config.bak-$(date +%F)   # außerhalb der Installationswurzel (siehe unten);
                                                        # config/ ist nur fürs Dienstkonto lesbar

# 2. Neues Tarball flach in einen Ordner entpacken + Installer erneut ausführen
mkdir -p praxiszeit-<neu>
tar xzf praxiszeit-<neu>-linux-x64.tar.gz -C praxiszeit-<neu>
cd praxiszeit-<neu>
sudo ./install.sh                                       # erkennt die bestehende Installation,
                                                        # behält Daten/Config/Lizenz, spielt nur Code + Migrationen ein

# 3. Dienst läuft danach wieder; Status prüfen
sudo systemctl status praxiszeit
```

**Ab dem Sicherheitsaudit 2026-11-28 (SR-01):** Der Installer bricht mit
„Sicherheitsabbruch: … ist ein symbolischer Link, der nicht root gehoert“ ab,
wenn unter `data/` oder `config/` ein Link liegt, der nicht `root` gehört.
Frühere Installer haben auch selbst angelegte Links (z. B. `data/backups` oder
`data/db` auf eine andere Platte) per `chown -R` dem Dienstkonto übertragen.
Wer so etwas eingerichtet hat, gibt den Link vor dem Update an root zurück:
`sudo chown -h root:root /opt/praxiszeit/data/backups` (Pfad anpassen). Ein
Link, den Sie nicht kennen, gehört entfernt und geprüft, wer ihn angelegt hat.
Kommandos von `praxiszeit-server.py` (`backup`, `restore`,
`reset-admin-password`) laufen nur noch als Dienstkonto (`sudo -u praxiszeit …`);
als root brechen sie mit der kopierfertigen Zeile ab.

> Der Installer legt `data/`, `config/` und `logs/` mit `mkdir -p` an (dort
> löscht er nichts), übernimmt eine vorhandene `license.key` und lässt ein bereits initialisiertes
> PostgreSQL-Datenverzeichnis unangetastet. **`config/` niemals vorher löschen**
> — dort liegen der Schlüssel (`secret_key` in `praxiszeit.conf`) und `.db-credentials` (sonst Session-/DB-Verlust,
> siehe „Disaster Recovery" in [INSTALL-NATIVE.md](INSTALL-NATIVE.md)).
>
> **Ab dem Sicherheitsaudit 2026-11-28 (SR-01/SR-02):** `bin/`, `app/` und
> `praxiszeit-server.py` werden **vollständig ersetzt** — eigene Dateien darin
> gehen verloren. Alle anderen Einträge direkt in der Installationswurzel
> (außer `data/`, `config/`, `logs/`) legt der Installer in einen Ordner
> `.quarantaene-XXXXXX` in der Wurzel beiseite (nur für root lesbar, Unterordner
> `installordner/`). Der Linux-Installer legt zusätzlich root-eigene
> Einträge direkt in `logs/`, etwa ein von einem root-Aufruf (`reset-admin-password`,
> `restore`) angelegtes oder rotiertes `praxiszeit.log`, im Unterordner `logs/`
> beiseite; der Dienst legt die Protokolldatei beim Start neu an. Gelöscht wird
> dabei nichts — außer root-eigenen Resten eines abgebrochenen früheren
> Installerlaufs (`.bin.new.*`, `.app.new.*`, `.bin.old.*`, `.app.old.*`), die der
> Linux-Installer entfernt; jeder beiseitegelegte Eintrag
> (Datei oder ganzer Ordner) meldet eine Zeile
> „Sicherheitspruefung: beiseitegelegt … -> …“. Gemeint sind Reste, die das
> Dienstkonto früher in seiner Wurzel anlegen konnte (z. B. eine `json.py`, die
> ein root-Aufruf von `praxiszeit-server.py` statt der Standardbibliothek
> geladen hätte) — aber auch eigene Sicherungen wie ein früheres
> `config.bak-<datum>` oder ein `app.neu-<datum>` aus einem Rollback landen dort.
> Deshalb Sicherungen nie in der Installationswurzel ablegen. Prüfen und
> aufräumen:
>
> ```bash
> sudo ls -laR /opt/praxiszeit/.quarantaene-*
> # Unbekannte Dateien (v. a. *.py oder Ordner mit Modulnamen) ansehen, bevor Sie sie löschen —
> # das Dienstkonto hätte sie nicht anlegen sollen. Eigene Sicherungen herausholen, dann:
> sudo rm -rf /opt/praxiszeit/.quarantaene-XXXXXX      # den konkreten Ordnernamen einsetzen
> ```
>
> Spätere Läufe lassen eine root-eigene `.quarantaene-*` stehen; der Installer
> räumt sie nie selbst weg.

### Windows

```bat
:: Als Administrator. Neues praxiszeit-<neu>-windows-x64.zip in einen eigenen Ordner
:: entpacken (nicht in den Installationsordner), dann dort:
update-wizard.bat
```

Alternativ den GUI-Installer `praxiszeit-<neu>-setup-windows-x64.exe` starten (Modus
„Update“ bzw. „Reparieren“). Er ist ein eigener Download und liegt nicht im ZIP; unten
heißt er kurz `setup.exe`.

Der Update-Wizard (`installer/windows/update-wizard.ps1`) arbeitet in dieser
Reihenfolge:

1. **Zugriffsrechte** des Installationsordners absichern (Eigentümer und Rechte,
   `secure-install.ps1`).
2. **Sicherung** bei laufendem Dienst: `praxiszeit-server.py backup --label
   preupdate-<alt>-<neu>` → `data\backups\praxiszeit_<zeitstempel>_preupdate-<alt>-<neu>.sql.gz`.
   Die drei jüngsten `preupdate`-Sicherungen löscht die Aufbewahrungsfrist nie.
   Kennt die **installierte** (alte) Version das Kennzeichen noch nicht, sichert
   der Wizard ohne Kennzeichen. Ob eine neue Datei entstanden ist, prüft der
   Wizard selbst. Entsteht keine neue Sicherung:
   - **Grafischer Wizard:** Rückfrage „Ja = Update trotzdem ausführen (ohne neue
     Sicherung) / Nein = Update abbrechen“. „Nein“ lässt alles unverändert.
   - **`setup.exe` bzw. `-Headless`:** Abbruch, **bevor** etwas verändert wird;
     PraxisZeit läuft unverändert weiter. Mit dem Schalter
     `-ContinueWithoutBackup` geht es trotzdem weiter.
   - **Ausnahme — PraxisZeit lief schon vorher nicht** (abgebrochenes Update,
     Neustartschleife, Dienststatus „Angehalten“ oder „Startet“): das Update
     läuft weiter, mit der neuesten vorhandenen Sicherung als Rückfallpunkt (egal
     wie alt) oder notfalls ohne Sicherung, mit einer Warnung im Protokoll. So
     lässt sich das Update, das den Fehler behebt, auch per „Reparieren“
     einspielen. Den Datenbankdienst startet der Wizard dafür nur für die Dauer
     der Sicherung und stoppt ihn bei einem Abbruch wieder.
3. **Dienste stoppen:** vorher die Dienstwerte nachrüsten (idempotent, beim
   Start noch einmal): `AppExit 78 Exit`, `AppStopMethodConsole 30000` (30 s für
   den sauberen Shutdown; NSSM liest den Wert beim Dienststart, er wirkt also ab
   dem nächsten Start), Neustart-Bremse `AppRestartDelay 60000`
   (`AppThrottle` ausdrücklich auf den Standard 1500), Log-Rotation im Betrieb (`AppRotateOnline`, ab
   10 MB). Dann zuerst „PraxisZeit“ stoppen, danach ausdrücklich
   „PraxisZeit-PostgreSQL“; ein noch laufender `python.exe` aus dem
   Installationsordner wird beendet. Der Zustand beider Dienste steht vor und
   nach dem Stopp im Setup-Protokoll. Lässt sich der Dienst nicht stoppen,
   startet der Wizard die bisherige Version wieder. Für den Stopp dieses
   Updates gilt noch die alte Wartezeit des Dienstes; dass beim Kopieren keine
   Datenbank mehr läuft, stellt der ausdrückliche Stopp von
   „PraxisZeit-PostgreSQL“ sicher.
4. **Dateien kopieren:** `app` und `bin\python` werden **gespiegelt**
   (`robocopy /MIR` — Dateien der Vorversion, die das neue Paket nicht mehr hat,
   verschwinden), der Rest wird darüber kopiert. Es wird
   **nichts aus dem Internet geladen** und kein `pip` ausgeführt: die
   Python-Abhängigkeiten liegen fertig im Paket (`bin\python`).
5. **VC++-Runtime** bei Bedarf nachinstallieren, dann **prüfen:**
   `secure-install.ps1` gleicht `bin\` und `app\` mit der Paketliste
   `bin\payload-manifest.txt` ab. Liegt dort eine Datei, die nicht zum Paket
   gehört (Exit 2), startet der Wizard den Dienst **nicht** und nennt die
   Dateien — erst entfernen, dann den Wizard erneut ausführen.
6. **Dienst starten** und die geplante Aufgabe `PraxisZeit-Backup` neu anlegen
   (täglich 03:00, holt einen verpassten Lauf nach, auch im Akkubetrieb; gelingt
   das nicht, Rückfall auf `schtasks`, Schritt „warn“).

Konfiguration und Datenbank bleiben erhalten. Beim ersten Start der neuen
Version kann die `port =`-Zeile in `data\db\postgresql.conf` auf den
konfigurierten Port gesetzt werden (ohne `[database] port` bleibt 5432
unverändert) — dazu ist nichts zu tun.

**Wenn ein Schritt nach dem Kopieren scheitert,** nennt der Wizard den Schritt
und sagt, dass Datenbank, Sicherungen und Einstellungen in `config\`
(`praxiszeit.conf`, Zugangsdaten, Zertifikat) unverändert sind und wo die
Sicherung liegt. Abschließen: **Setup erneut starten → „Reparieren“** —
„Reparieren“ läuft wie ein Update und fragt weder Ports noch Admin-Konto neu ab.
Scheitert erst der Dienststart, können die Datenbank-Migrationen der neuen
Version schon gelaufen sein; Rückfallpunkt ist dann die genannte Sicherung
(siehe [Rollback](#rollback)). Lief das Update über `setup.exe`, steht das
vollständige Protokoll in `logs\setup-JJJJMMTT-hhmmss.log`; beim direkten
Aufruf von `update-wizard.bat` nur im Fenster des Wizards.

Details + Stolperfallen: [NATIVE-WINDOWS-PITFALLS.md](NATIVE-WINDOWS-PITFALLS.md).

### macOS

Ab 1.29.0 entfallen die macOS-Pakete (Intel und Apple Silicon); eine
macOS-Installation lässt sich nicht mehr auf eine neue Version bringen. Umzug
auf Linux, Windows oder Docker: [INSTALL-NATIVE.md](INSTALL-NATIVE.md#umzug-von-einer-macos-installation).

### Update-Hinweis in der App

Als Admin sehen Sie im Dashboard ein **Update-Banner**, sobald eine neue Version
verfügbar ist (Abgleich gegen `updates.mr-development.de`, signiertes Manifest) —
bei nativen Installationen unter Windows und Linux. Mit Docker ist
kein Update-Server eingerichtet, dort erscheint kein Banner: auf der Download-Seite
nachsehen.
Das Banner informiert nur — eingespielt wird das Update über die oben
beschriebenen Schritte.

---

## Versionsstand prüfen

- **App-Footer** (unten links, nach Hard-Refresh): zeigt die aktive Version.
- `GET /api/system/info` liefert die Version auf **jeder** Installationsart.
- `GET /openapi.json` enthält sie ebenfalls — aber nur, solange `ENVIRONMENT` nicht auf `production` steht. Die Docker-Installation setzt das über `generate-secrets.sh` automatisch, dort liefert der Pfad keine Versionsangabe (über den Frontend-Port kommt die HTML-Startseite der Anwendung, direkt am Backend ein **404**).
- `GET /api/health` liefert die Version bewusst **nicht** (nur Status und Datenbank).

---

## Rollback

Es gibt keinen automatischen Rollback. Im Problemfall: die alte Paket-/Code-Version
erneut einspielen und das **vor** dem Update gezogene DB-Backup zurückspielen.
Docker (zum `--clean`-gzip-Backup aus Schritt 1) — Backend anhalten, Datenbank
frisch anlegen, Backup einspielen, Backend wieder starten:

```bash
docker compose stop backend
docker compose exec -T db psql -v ON_ERROR_STOP=1 -U praxiszeit -d postgres \
    -c 'DROP DATABASE IF EXISTS praxiszeit WITH (FORCE)' -c 'CREATE DATABASE praxiszeit'
gunzip -c backup-JJJJ-MM-TT.sql.gz | docker compose exec -T db psql -v ON_ERROR_STOP=1 -U praxiszeit -d praxiszeit
docker compose start backend           # Migrationen laufen nur beim Start des Containers
```

Frisch anlegen, weil `--clean` nur entfernt, was im Backup vorkommt: eine Tabelle,
die erst die neuere Version angelegt hat, bliebe stehen und könnte das Einspielen
abbrechen. Und `docker compose up -d backend` startet ein schon laufendes Backend
**nicht** neu – die Migrationen liefen dann nicht, das Backend arbeitete gegen das
Schema des Backups. Ab 1.20.0 erledigt `bash restore.sh backup-JJJJ-MM-TT.sql.gz`
(Docker-Paket; im git-Checkout `bash tools/docker/restore.sh …`) genau diese
Schritte und meldet sich erst, wenn das Backend wieder gesund ist.

Nativ (Linux) in dieser Reihenfolge: **zuerst** mit der noch installierten
neuen Version das Backup einspielen, **dann** den Anwendungsordner `app/` beiseitelegen
und **danach** die alte Version installieren – deren Start findet den Stand des
Backups vor.

Das Backup von vor dem Update hat noch die **alte** Version geschrieben (etwa die
nächtliche Sicherung). Stammt sie aus der Zeit vor den signierten Sicherungen, trägt
es keine Signatur, und `restore` bricht mit „keine PraxisZeit-Signatur“ ab. Da die
Datei aus der eigenen Installation stammt, steht in den Befehlen unten deshalb
`--force-unverified` – bei einem signierten Backup schadet der Zusatz nicht
(Hintergrund: [BACKUP.md](BACKUP.md)). Unter Windows spielt das `restore-backup.bat`
der alten Version ein (siehe unten); es prüft das von ihr geschriebene Backup selbst.

```bash
sudo systemctl stop praxiszeit
sudo -u praxiszeit /opt/praxiszeit/bin/python/bin/python3 /opt/praxiszeit/praxiszeit-server.py restore /opt/praxiszeit/data/backups/<backup-vor-dem-update>.sql.gz --force-unverified
sudo mv /opt/praxiszeit/app /opt/praxiszeit/app.neu-$(date +%F)
# danach das alte Paket wie unter „Native → Linux“ installieren (legt app/ neu an und startet den Dienst)
```

**Warum `app/` beiseite:** Die Installer bis 1.26.0 ersetzen `app/` nicht, sie
kopieren das Paket nur darüber. Ohne diesen Schritt blieben die
Migrationsdateien der neueren Version in `app/backend/alembic/versions` liegen; schon
der erste Start der alten Version fände sie und höbe die Datenbank gleich wieder auf
den neuen Stand – mit Programmcode, der dieses Schema nicht kennt. Beim Rückweg von
1.20.0 auf 1.19.x wendet er `073` erneut an: die alten Fenster-Spalten sind wieder
weg, und **die alte Version startet nicht mehr** (sie fragt diese Spalten ab:
„column users.scheduled_start_monday does not exist“). `restore` erinnert daran, wenn
das Backup älter ist als die installierte Version. Den beiseitegelegten Ordner nach
erfolgreichem Rollback löschen. Ist das Ziel eine Version mit dem Installer ab dem
Sicherheitsaudit 2026-11-28, ersetzt er `bin/` und `app/` vollständig; der
`mv`-Schritt schadet dann nicht, und den übrigen Ordner `app.neu-<datum>` legt er
selbst nach `.quarantaene-*/installordner/` beiseite (siehe oben) — dort löschen.

Den Dienst zwischen `restore` und dem alten Paket **nicht** starten: die noch
installierte neue Version höbe das Backup beim Start wieder auf ihren Stand.
Andersherum (erst das alte Paket, dann das Backup) geht es nicht: mit frischem `app/`
startet die alte Version auf dem Datenbankstand der neueren gar nicht („Can't locate
revision“), und vor 1.20.0 kennt der Prozessmanager kein `restore`.

Windows (Administrator-Eingabeaufforderung) in dieser Reihenfolge: Dienst anhalten,
den Ordner `app` umbenennen, das alte Paket mit **dessen** `update-wizard.bat`
einspielen und **danach** mit `restore-backup.bat` das Backup einspielen. Die
Update-Wizards bis 1.22.x mischen nur darüber (robocopy ohne Löschen); neuere
spiegeln `app` und `bin\python` (`/MIR`) — das Umbenennen schadet dann nicht und
bleibt für den Rückweg auf eine ältere Version nötig. Der Dienststart
am Ende des Wizards kann scheitern – die alte Version kennt den Datenbankstand der
neueren nicht; `restore-backup.bat` hält den Dienst an, spielt das Backup ein und
startet ihn wieder. Andersherum ginge es nicht: das Script startet den Dienst am Ende,
und die noch installierte neue Version höbe das Backup sofort wieder auf ihren Stand.

```bat
net stop PraxisZeit
cd C:\PraxisZeit
ren app app.neu
:: im entpackten alten Paket: update-wizard.bat (legt app neu an)
:: danach im Installationsordner:
restore-backup.bat data\backups\<backup-vor-dem-update>.sql.gz
```

Migrationen sind in der Regel vorwärtskompatibel; ein Downgrade des Schemas wird
**nicht** unterstützt — daher das Backup. Ab 1.20.0 gilt das besonders: Migration `073` entfernt die Spalten der alten Arbeitszeit-Fenster (siehe Kasten oben).
