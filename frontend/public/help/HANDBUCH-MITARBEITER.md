<!-- Erzeugt aus frontend/src/handbuch — nicht von Hand bearbeiten -->

# Handbuch für Mitarbeitende

**Stand:** PraxisZeit 1.30.2

So erfassen Sie Ihre Arbeitszeit, behalten Saldo und Urlaub im Blick und tragen Abwesenheiten ein. Jede Aufgabe beginnt mit einer Frage – suchen Sie sich die passende heraus.

<a id="anmelden-und-erster-start"></a>
## Anmelden & erster Start

*PraxisZeit läuft im Browser – am Praxis-PC, am Tablet oder auf dem Smartphone. Sie brauchen nur Ihren **Benutzernamen** und Ihr **Passwort** von Ihrer Verwaltung.*

<a id="anmelden-mit-passwort"></a>
### Wie melde ich mich an?

Öffnen Sie PraxisZeit im Browser unter der Adresse, die Ihnen Ihre Verwaltung genannt hat.

![Anmeldeseite von PraxisZeit mit ausgefülltem Benutzernamen, verdecktem Passwort und dem Knopf „Anmelden“](/help/img/ma-anmelden.webp)

1. Geben Sie Ihren **Benutzernamen** ein.
2. Geben Sie Ihr **Passwort** ein. Das Auge rechts im Feld zeigt es zur Kontrolle an.
3. Klicken Sie auf `Anmelden`. Sie landen auf dem Dashboard.

> **Gut zu wissen:** **Passwort vergessen?** Wenden Sie sich an Ihre Verwaltung. Achten Sie beim Eintippen auf Groß- und Kleinschreibung und die Feststelltaste.

<a id="anmelden-mit-2fa"></a>
### Wie melde ich mich mit Zwei-Faktor-Code an?

Nur wenn Sie die Zwei-Faktor-Authentifizierung (2FA) in Ihrem Profil eingeschaltet haben. Dann brauchen Sie zusätzlich den wechselnden 6-stelligen Code aus Ihrer Authenticator-App.

1. Geben Sie wie gewohnt Benutzername und Passwort ein und klicken Sie auf `Anmelden`.
2. Es erscheint das Feld `2FA-Code (Authenticator-App)`. Öffnen Sie Ihre Authenticator-App und tippen Sie den 6-stelligen Code ab.
3. Klicken Sie erneut auf `Anmelden`.

> **Achtung:** **Handy verloren?** Die Verwaltung setzt Ihre 2FA zurück. Danach melden Sie sich nur mit dem Passwort an und richten 2FA im Profil neu ein.

<a id="erster-start"></a>
### Was erscheint beim ersten Anmelden?

Beim allerersten Anmelden begrüßt Sie PraxisZeit in der Regel mit einem kurzen Überblick – sofern Ihre Praxis das eingeschaltet hat.

1. Das Fenster `Willkommen bei PraxisZeit` zeigt, was Sie in Zeiterfassung, Abwesenheiten, Änderungsanträgen und Profil tun können.
2. Klicken Sie auf `Los geht's`. Das Fenster erscheint danach nicht wieder.

<a id="seiten-navigation"></a>
### Wo finde ich was?

Am PC steht die Navigation links. Auf dem Smartphone liegt sie unten am Bildschirmrand.

![Linke Seitenleiste mit den vier Bereichen Dashboard, Zeiterfassung, Abwesenheiten und Profil](/help/img/ma-navigation.webp)

1. `Dashboard`: Ihre Stempelkarte, Saldo und Urlaubskonto auf einen Blick.
2. `Zeiterfassung`: Ihre Zeiteinträge, das Journal und Ihre Anträge.
3. `Abwesenheiten`: Teamkalender, Urlaub und andere Abwesenheiten eintragen.
4. `Profil`: Ihre Daten, Ihre Arbeitszeit, Passwort und 2FA.

> **Gut zu wissen:** Unten links in der Seitenleiste: `Hilfe` öffnet die Hilfe zur aktuellen Seite; darüber stehen `Mitarbeiter-Handbuch` und `Cheat-Sheet`. `Abmelden` beendet Ihre Sitzung. In der Regel nach 12 Stunden ohne Nutzung meldet PraxisZeit Sie selbst ab, auch wenn die Seite offen bleibt: Beim nächsten Klick erscheint die Anmeldung. Spätestens nach 7 Tagen ist eine neue Anmeldung nötig.

> **Gut zu wissen:** Das ?-Symbol neben einem Feld erklärt es kurz und führt zum passenden Abschnitt.

<a id="dashboard-saldo-urlaub"></a>
## Dashboard: Saldo, Urlaub, heute

*Das Dashboard ist Ihre Startseite. Es zeigt, ob Sie gerade eingestempelt sind, wie Ihr Saldo steht und wie viele Urlaubstage Ihnen noch bleiben.*

<a id="dashboard-ueberblick"></a>
### Was zeigt mir das Dashboard?

![Dashboard mit Stempelkarte „Eingestempelt seit 07:45“ und den Kacheln Monatssaldo, Überstundenkonto, Urlaubskonto und Urlaubscountdown](/help/img/ma-dashboard.webp)

1. **Stempelkarte:** ob Sie eingestempelt sind, seit wann und wie viel Zeit seit dem Einstempeln vergangen ist.
2. **Monatssaldo:** Soll und Ist des laufenden Monats. Das Soll zählt nur bis zum letzten abgeschlossenen Arbeitstag – heute zählt mit, sobald Sie ausgestempelt haben.
3. **Überstundenkonto:** Ihr kumulierter Saldo über alle Monate. Ist künftiger Überstundenausgleich gebucht, steht darunter „Voraussichtl. Überstunden zum Jahresende“ – sofern Ihre Praxis die Anzeige nicht abgeschaltet hat. Bei Minijobs kann ein gelber Hinweis zum Arbeitszeitkonto dazukommen; er sperrt nichts.
4. **Urlaubskonto:** Budget, genommene und verbleibende Urlaubstage.
5. **Urlaubscountdown:** Tage bis zu Ihrem nächsten Urlaub oder zur nächsten Praxisschließung, an der Sie teilnehmen – das frühere Datum zählt. Hat der Urlaub schon begonnen, steht dort „Dein Urlaub läuft!“.

> **Gut zu wissen:** Stunden stehen als Stunden:Minuten, z. B. **8:30** für 8 Stunden 30 Minuten. Ein Minus wie **-2:15** heißt: weniger gearbeitet als das Soll. Grün sind Plusstunden, rot Minusstunden.

> **Achtung:** **Gelber Hinweis im Urlaubskonto:** Im letzten Quartal erinnert PraxisZeit an offenen Urlaub, sobald noch mindestens ein ganzer Urlaubstag offen ist. Hat die Praxis eine Frist eingestellt, steht das Datum dabei, bis wann Sie ihn nehmen sollten. Im neuen Jahr nennt das Urlaubskonto auch offene Tage aus dem Vorjahr. PraxisZeit streicht keinen Urlaub von selbst. Steht dort „davon vor dem Start genommen“, hat die Verwaltung Urlaub nachgetragen, den Sie vor der Einführung von PraxisZeit genommen haben.

> **Achtung:** **Roter Kasten „Buchung fehlt“:** Er nennt zwei Fälle. „kein Eintrag“: An einem vergangenen Arbeitstag des laufenden Monats steht weder ein Zeiteintrag noch eine Abwesenheit – Feiertage und Tage ohne Tagessoll zählen nicht. Tragen Sie den Tag per Antrag nach, siehe [Vergangenen Tag nachtragen](#vergangenen-tag-nachtragen). „offen seit …“: Ein Eintrag eines früheren Tages hat noch kein Ende. Tragen Sie das Ende per [Änderungsantrag](#aenderungsantrag-stellen) nach.

<a id="saldo-je-monat-oder-woche"></a>
### Wie sehe ich meinen Saldo je Monat oder je Woche?

Unter den Kacheln steht die Monatsübersicht, die neueste Zeile oben.

![Wochenübersicht auf dem Dashboard: die letzten acht Kalenderwochen mit Soll, Ist, Saldo und kumuliertem Überstundenkonto](/help/img/ma-wochenuebersicht.webp)

1. Schalten Sie mit `Monat` und `Woche` um. Die Wochenansicht zeigt die letzten 8 Kalenderwochen; Ihre Wahl merkt sich der Browser.
2. **Saldo** je Zeile: Ist minus Soll. So fällt sofort auf, wenn in einer Woche etwas fehlt – etwa ein vergessener Eintrag.
3. **Überstunden kum.**: der Stand Ihres Überstundenkontos am Ende des Monats bzw. der Woche. Steht darunter „… ausgezahlt“, hat Ihre Praxis Ihnen diese Stunden bezahlt; sie sind vom Konto abgezogen, der Saldo des Monats bleibt.

> **Gut zu wissen:** Wie sich Soll, Ist und Saldo zusammensetzen, steht unter [So rechnet PraxisZeit: Monatssoll und Saldo „bis heute“](SO-RECHNET-PRAXISZEIT.md#monatssaldo).

<a id="jahresuebersicht-team"></a>
### Wo sehe ich mein Jahr und die Abwesenheiten im Team?

Klicken Sie unter der Tabelle auf `Details anzeigen (Jahresübersicht & Team-Kalender)`. Ohne Stundenzählung heißt der Knopf `Details anzeigen (Team-Kalender)`.

![Aufgeklappte Jahresübersicht mit Stunden seit dem 1. Januar, Abwesenheitstagen nach Art und den geplanten Abwesenheiten im Team](/help/img/ma-jahresuebersicht.webp)

1. **Stunden 01.01. bis heute:** Soll, Ist und Überstunden seit Jahresbeginn, dazu „Übertrag Vorjahr“, wenn es einen gibt.
2. **Abwesenheiten:** Ihre Tage im laufenden Jahr nach Art – Urlaub, Krank, Fortbildung, Überstundenausgleich, Sonstiges, Bez. Freistellung. Gezählt wird nach Tagen (halber Tag = 0,5), nicht nach Stunden.
3. **Geplante Abwesenheiten im Team:** wer in den nächsten 3 Monaten fehlt.

> **Gut zu wissen:** **Keine Stundenzählung für Sie?** Dann fehlen die Stempelkarte (auf dem Handy mit der Anzeige „x von y h heute“), Monatssaldo und Überstundenkonto – das ist so eingestellt und kein Fehler. Ihr Urlaubskonto wird trotzdem geführt.

> **Gut zu wissen:** **Hinweis zu Ihrer Arbeitszeit:** Ändert die Verwaltung Ihre Arbeitszeit, steht 30 Tage lang ein Kasten mit der Änderung auf dem Dashboard. Der Link `Arbeitszeit im Profil ansehen` führt zu den Details.

<a id="zeiterfassung-stempeln-eintraege"></a>
## Zeiterfassung: stempeln, Pause, Einträge, Journal

*Am einfachsten erfassen Sie Ihre Zeit live: morgens einstempeln, abends ausstempeln und die Pause eintragen. Jeder Stempel wird zu einem **Zeiteintrag**.*

<a id="jetzt-einstempeln"></a>
### Wie stempele ich ein?

Die Stempelkarte steht oben auf dem Dashboard.

![Stempelkarte auf dem Dashboard mit dem Hinweis „Nicht eingestempelt“ und dem grünen Knopf „Einstempeln“](/help/img/ma-einstempeln.webp)

1. Steht dort `Nicht eingestempelt`, läuft gerade keine Uhr.
2. Klicken Sie auf `Einstempeln`. Die Uhr läuft und zeigt die Zeit seit dem Einstempeln – ohne Pausenabzug und ohne frühere Einträge des Tages.

> **Gut zu wissen:** **Zu kurze Ruhezeit (§ 5 ArbZG):** Liegen zwischen Ihrem letzten Arbeitsende an einem früheren Tag und dem Einstempeln weniger als 11 Stunden, erscheint eine Warnung. Eingestempelt sind Sie trotzdem. Dieselbe Warnung erscheint, wenn Sie einen Eintrag oder Antrag erfassen, der die Ruhezeit zum Vortag oder zum nächsten Arbeitstag unterschreitet – beim Bearbeiten nur, wenn sich Datum oder Zeiten ändern. Sie nennt die Ruhezeit in Stunden:Minuten, z. B. „Nur 10:30 h Ruhezeit seit dem Arbeitsende am …“. Gespeichert wird trotzdem.

> **Gut zu wissen:** **Nicht über Mitternacht:** Jeder Zeiteintrag gehört zu einem Kalendertag, das Ende ist spätestens 23:59. Arbeiten Sie über Mitternacht, tragen Sie zwei Einträge ein: einen bis 23:59 und einen ab 00:00 am Folgetag. Für den vergangenen Tag geht das per [Antrag](#vergangenen-tag-nachtragen).

<a id="ausstempeln-mit-pause"></a>
### Wie stempele ich aus und trage die Pause ein?

Klicken Sie auf der Stempelkarte auf `Ausstempeln`. Daneben erscheint das Pausenfeld.

![Stempelkarte beim Ausstempeln: Feld „Pause (Min.)“ mit 30 Minuten, daneben „Abbrechen“ und „Jetzt ausstempeln“](/help/img/ma-ausstempeln.webp)

1. Tragen Sie in `Pause (Min.)` ein, wie viele Minuten Pause Sie heute gemacht haben, z. B. 30.
2. Klicken Sie auf `Jetzt ausstempeln`.
3. Verklickt? `Abbrechen` schließt das Pausenfeld, die Uhr läuft weiter.

> **Achtung:** **Pflicht-Pause (§ 4 ArbZG):** Bei mehr als 6 Stunden am Tag mindestens 30 Minuten, bei mehr als 9 Stunden mindestens 45 Minuten. Es zählen alle Einträge des Tages zusammen; eine Unterbrechung gilt erst ab 15 Minuten als Pause. Außerdem dürfen Sie nicht länger als 6 Stunden am Stück ohne Pause arbeiten: Wer z. B. 7 Stunden durcharbeitet und erst danach Pause macht, verstößt dagegen – die Pause muss spätestens nach 6 Stunden beginnen. Tragen Sie sie im betroffenen Eintrag ein (eine eingetragene Pause zählt nur für ihren eigenen Eintrag). Reicht die Pause nicht, tragen Sie sie nach – oder begründen, warum sie nicht möglich war (mindestens 10 Zeichen), sofern Ihre Praxis diese Ausnahme erlaubt. Verlangt Ihre Praxis dafür eine Genehmigung, geht die Ausnahme als Antrag an die Verwaltung: Beim Ausstempeln wird der Eintrag trotzdem mit Ihrem Ende geschlossen; ein Eintrag von Hand gilt erst nach der Freigabe.

> **Gut zu wissen:** **Mehr als 10 Stunden?** Ausstempeln können Sie trotzdem. Läuft Ihr Eintrag schon länger als 10 Stunden, bietet die Karte ein Feld für eine Begründung an (freiwillig, z. B. „Notfall kurz vor Praxisschluss“, keine Gesundheitsangaben). Sie können sie am selben Tag noch in der `Zeiterfassung` am Eintrag nachtragen.

> **Gut zu wissen:** **Vergessen auszustempeln?** PraxisZeit schließt einen offenen Eintrag eines früheren Tages automatisch. Die Stempelkarte bietet dann `Arbeitsende per Antrag nachtragen` an – tragen Sie dort Ihr tatsächliches Ende ein. **Bis** ist leer und Pflicht, eine Begründung ist schon eingetragen.

> **Gut zu wissen:** **Automatisch geschlossen:** Das 23:59, das PraxisZeit dabei setzt, ist kein Stempel; angerechnet wird nur bis zum Ende Ihres letzten Blocks plus Puffer. Stellen Sie den Änderungsantrag stattdessen aus der Liste der Einträge, steht dort zunächst das angerechnete Ende (z. B. 18:15) – ersetzen Sie es durch Ihr tatsächliches. Auch ein tatsächliches Ende um **23:59**, z. B. nach einem Notdienst, können Sie eintragen: Es gilt dann als echter Stempel und wird wie jedes Ende an Ihren Blöcken gekürzt; bis 23:59 angerechnet wird es, wenn die Verwaltung den Eintrag anerkennt. **Ausnahmen:** Hat das automatische Schließen bei Ihnen nichts gekappt (keine Arbeitszeit-Blöcke, Wochenende oder Feiertag, keine Stundenzählung), steht als Ende schon 23:59; ein erneut gespeichertes 23:59 lässt sich dann nicht vom automatischen Wert unterscheiden, und die Kennzeichnung bleibt. An einem Werktag ohne Block zählt der automatisch geschlossene Eintrag 0 h. Ebenso bleibt die Kennzeichnung, wenn Sie genau das angerechnete Ende (z. B. 18:15) eintragen – dann fehlt weiter das tatsächliche Ende. Über die Stempelkarte und bei `Anrechnung beantragen` lehnt das Formular ein solches unverändertes Ende gleich ab. Anerkennen kann die Verwaltung einen solchen Eintrag erst, wenn das tatsächliche Ende eingetragen ist.

<a id="zeiteintraege-ansehen"></a>
### Wo sehe ich meine Zeiteinträge?

Klicken Sie in der Navigation auf `Zeiterfassung`.

![Zeiterfassung, Tab Einträge: Monatsliste mit Datum, Von, Bis, Pause, Netto und Aktionen, oben der laufende Eintrag von heute](/help/img/ma-eintraege.webp)

1. Der Tab `Einträge` listet alle Zeiteinträge des Monats, der neueste oben. Ein laufender Eintrag steht als **offen** da.
2. Mit den Pfeilen neben dem Monatsnamen blättern Sie zwischen den Monaten.
3. **Netto** ist die angerechnete Arbeitszeit nach Abzug der Pause.
4. Unter **Aktionen** bearbeiten (Stift) oder löschen (Papierkorb) Sie heutige Einträge selbst. Ältere Einträge sind gesperrt (Schloss); für sie stellen Sie einen Änderungs- oder Löschantrag.
5. Kennzeichen in der Liste: „So/FT“ für Arbeit an Sonn- und Feiertagen, „Nacht“ für mehr als 2 Stunden Arbeit zwischen 23 und 6 Uhr.

<a id="zeiteintrag-heute"></a>
### Wie trage ich die Zeit für heute von Hand ein?

Haben Sie heute nicht gestempelt, klicken Sie oben rechts auf `Neuer Eintrag`. Das Formular erscheint über der Liste, das **Datum** ist mit heute vorbelegt.

![Formular „Neuer Zeiteintrag“ mit den Feldern Datum, Von, Bis, Pause (Min.) und Notiz sowie dem Knopf „Speichern“](/help/img/ma-neuer-eintrag.webp)

1. **Von:** Ihr Arbeitsbeginn, z. B. 08:00.
2. **Bis:** Ihr Arbeitsende. Es darf nicht in der Zukunft liegen – tragen Sie nur bereits geleistete Zeit ein.
3. **Pause (Min.):** Ihre Pause in Minuten, z. B. 30. Unter **Notiz** können Sie etwas anmerken (keine Gesundheitsangaben).
4. Klicken Sie auf `Speichern`.

> **Gut zu wissen:** Einträge desselben Tages dürfen sich nicht überschneiden; aneinanderstoßende Zeiten wie 08:00–12:00 und 12:00–13:00 sind erlaubt. Fehlt die Pflicht-Pause, speichert das Formular nicht und nennt die Regel. Tragen Sie die Pause ein – oder setzen Sie, wenn Ihre Praxis das erlaubt, den Haken bei `Pflicht-Pause war nicht möglich` und begründen Sie es.

> **Achtung:** **Mehr als 10 Stunden am Tag** muss die Verwaltung genehmigen. Das Formular fragt nach einer Begründung (mindestens 10 Zeichen); beim Speichern wird daraus ein Antrag. Der Eintrag gilt erst mit der Genehmigung, den Stand sehen Sie im Tab `Anträge`. Auch eine schon gespeicherte Begründung ändern Sie nur per Antrag. Die Begründung dokumentiert die Überschreitung, sie macht sie nicht automatisch zulässig.

<a id="vergangenen-tag-nachtragen"></a>
### Ich habe vergessen zu stempeln – wie trage ich einen vergangenen Tag nach?

Vergangene Tage tragen Sie nicht selbst ein, Sie beantragen sie. Klicken Sie in der Zeiterfassung oben rechts auf `Antrag` (links neben `Neuer Eintrag`).

![Dialog „Änderungsantrag: Neuer Eintrag (vergangener Tag)“ mit Datum, Von, Bis, Pause, Notiz und ausgefüllter Begründung](/help/img/ma-vergangener-tag.webp)

1. Wählen Sie das **Datum** des vergessenen Tages.
2. Tragen Sie **Von**, **Bis** und **Pause (Min.)** ein.
3. Schreiben Sie eine **Begründung** – sie ist Pflicht.
4. Klicken Sie auf `Weiter`, [prüfen Sie die Auswirkung](#pruefen-und-absenden) und klicken Sie auf `Antrag absenden`. Die Verwaltung prüft den Antrag; den Stand sehen Sie unter Zeiterfassung → Tab `Anträge`.

> **Gut zu wissen:** Im **Journal** geht es auch über das **+** in der Zeile des Tages; dort wählen Sie die Art, z. B. Arbeit oder Krank. Fehlt an einem vergangenen Werktag ein Eintrag, zeigt das Dashboard oben den roten Kasten „Buchung fehlt“ mit dem Tag und dem Link `Zur Zeiterfassung →`.

<a id="nicht-angerechnete-zeit"></a>
### Warum wird ein Teil meiner Zeit nicht angerechnet?

Hat Ihre Praxis **Arbeitszeit-Blöcke** für Sie hinterlegt, wird nur die Zeit innerhalb der Blöcke angerechnet – mit einem Puffer (Standard 15 Minuten) an jedem Blockrand. Ihre Blöcke stehen im Profil unter „Meine Arbeitszeit“.

![Zeiteintrag mit Zusatzzeile „gestempelt 08:00–16:00 · angerechnet 5:30 h“ und dem Link „Anrechnung beantragen“](/help/img/ma-nicht-angerechnet.webp)

1. In der Zeile des Eintrags steht unter der Uhrzeit eine Zusatzzeile, z. B. „gestempelt 08:00–16:00 · angerechnet 5:30 h · 2:30 h zwischen den Blöcken nicht angerechnet“. Ihre gestempelte Zeit bleibt gespeichert.
2. Haben Sie in dieser Zeit gearbeitet, klicken Sie darunter auf `Anrechnung beantragen`, begründen Sie kurz und senden Sie den Antrag ab. Die Verwaltung entscheidet.

> **Gut zu wissen:** **Nicht angerechnet heißt nicht unbezahlt.** Ob gearbeitete Zeit vergütet wird, entscheidet nicht diese Anrechnung. Maßgeblich ist, ob die Arbeit angeordnet, gebilligt oder geduldet war (§ 611a, § 612 BGB). Sprechen Sie Ihre Verwaltung an oder beantragen Sie die Anrechnung. Hat Ihre Praxis gar keine Blöcke für Sie hinterlegt, zählt Ihre gestempelte Zeit ganz normal. Mehr dazu: [So rechnet PraxisZeit: Arbeitszeit-Blöcke und Kappung](SO-RECHNET-PRAXISZEIT.md#bloecke-kappung).

> **Achtung:** **Werktag ohne Block = freier Tag:** Sind Blöcke für Sie hinterlegt und haben Sie an einem Werktag (Mo–Fr) keinen Block, stempeln dort aber trotzdem, wird die Zeit gespeichert, aber mit **0 Stunden** angerechnet – auch ein vergessenes Ausstempeln. Haben Sie gearbeitet, beantragen Sie die Anrechnung über `Anrechnung beantragen`; angerechnet wird erst, wenn die Verwaltung den Antrag genehmigt und anerkennt oder den Eintrag anerkennt. Am Wochenende und an Feiertagen gelten keine Blöcke – dort wird die ganze Zeit angerechnet.

> **Gut zu wissen:** **Pause und Lücke:** Die Lücke zwischen zwei Blöcken zählt für die Pausenpflicht (§ 4 ArbZG) als Pause, sobald nach Abzug des Puffers an beiden Rändern mindestens 15 Minuten übrig bleiben. Das gilt nur, wenn sie tatsächlich frei war: Haben Sie ohne Pause durchgestempelt, erinnert „Durchgehend über die Lücke zwischen den Arbeitsblöcken gestempelt – eine Ruhepause ist nicht erfasst“ daran. Tragen Sie dagegen eine Pause ein, obwohl Sie über die Lücke durchgestempelt haben, wird beides abgezogen („Pause in der Lücke wird zusätzlich abgezogen: …“); lag die Pause in der Lücke, setzen Sie die Pause auf 0.

<a id="journal-monat"></a>
### Wie sehe ich meinen Monat Tag für Tag?

Das Journal zeigt jeden Tag des Monats – Arbeitstage, Wochenenden, Feiertage und Abwesenheiten.

![Journal in der Zeiterfassung: jeder Tag des Monats mit Art, Von–Bis, Pause, Ist, Soll und Saldo, Urlaubstage blau; oben die Knöpfe zum Herunterladen als PDF, Excel oder ODS](/help/img/ma-journal.webp)

1. Klicken Sie in der Zeiterfassung auf den Tab `Journal`.
2. Je Tag stehen Art, Von–Bis, Pause, Ist und Soll; **Saldo** ist die Differenz des Tages.
3. Mit den Pfeilen neben dem Monatsnamen blättern Sie zwischen den Monaten.
4. Administratoren ändern ihre eigenen Einträge hier direkt, siehe [Eigene Zeiten ändern](HANDBUCH-ADMIN.md#eigenes-journal).
5. Neben **Herunterladen:** laden Sie den angezeigten Monat als `PDF`, `Excel` oder `ODS` herunter – dasselbe Monatsblatt, das auch die Praxisleitung exportiert: immer der volle Monat, Ihre Krankheitstage im Klartext. Die Datei gibt es auch für Monate ohne Einträge und für Monate außerhalb Ihres Beschäftigungszeitraums (dann ohne Stunden in den Tageszeilen).

<a id="urlaub-und-abwesenheit"></a>
## Urlaub & Abwesenheit: Kalender, Antrag, Halbtag

*Urlaub, Krankheit, Fortbildung: Abwesenheiten tragen Sie unter **Abwesenheiten** ein. Verlangt Ihre Praxis eine Genehmigung, geht die Buchung als Antrag an die Verwaltung – außer bei Krank und eigenen Gründen der Praxis.*

<a id="team-abwesenheitskalender"></a>
### Wer ist wann abwesend?

Klicken Sie in der Navigation auf `Abwesenheiten`. Der Tab `Kalender` zeigt die Abwesenheiten des ganzen Teams: je Person ein Kreis mit ihrem Kürzel – der Ring ist die Farbe der Person, die Mitte die Art der Abwesenheit.

![Abwesenheitskalender des Teams im Monat: farbige Kreise mit Kürzeln, Feiertag und ein verkürzter Tag sind beschriftet](/help/img/ma-kalender.webp)

1. Mit `Monat` und `Jahr` wechseln Sie die Ansicht. Hat Ihre Praxis Abteilungen, filtert das Feld „Alle Abteilungen“ den Kalender.
2. Mit den Pfeilen neben dem Monatsnamen blättern Sie weiter. Die **Legende** unter dem Kalender erklärt die Farben.

> **Gut zu wissen:** **Datenschutz:** Bei Kolleginnen und Kollegen sehen Sie nur Urlaub, Fortbildung und Überstundenausgleich mit ihrer Art. Krankheit, bezahlte Freistellung, Sonstiges und eigene Gründe der Praxis erscheinen neutral als **Abwesend**. Ihre eigenen Abwesenheiten sehen Sie immer mit der echten Art.

> **Gut zu wissen:** **Verkürzte Tage und Sondertage:** Ein verkürzter Tag steht im Kalender z. B. als „Brückentag: verkürzter Tag (max. 4 h)“. An diesem Tag ist Ihr Tagessoll höchstens so hoch wie angegeben, Urlaub kostet einen halben Tag. Mehr dazu: [So rechnet PraxisZeit: Sondertage und verkürzte Tage](SO-RECHNET-PRAXISZEIT.md#sondertage).

<a id="urlaub-planen"></a>
### Wie viele Urlaubstage kann ich noch verplanen?

Über dem Kalender unter `Abwesenheiten` steht die Karte **Urlaub** für das angezeigte Jahr. Blättern Sie mit `Jahr` und den Pfeilen ins nächste Jahr, um Ihren Urlaub dort zu planen.

![Karte „Urlaub“ über dem Abwesenheitskalender: Anspruch, gebuchte Tage mit Betriebsferien, offene Anträge, Rest nach Buchungen und „Noch verplanbar“](/help/img/ma-urlaub-planen.webp)

1. **Anspruch:** Ihre Urlaubstage im Jahr (auch Tage, die die Verwaltung für dieses Jahr ergänzt hat), darunter ein Übertrag aus dem Vorjahr. Ist das Vorjahr noch nicht abgeschlossen, steht dort der voraussichtliche Rest, z. B. „+ voraussichtlich 1 Tag aus 2026“. Ein Übertrag mit Minus („Minusurlaub“) entsteht, wenn Sie im Vorjahr mehr Urlaub hatten, als Ihnen zustand, etwa durch Betriebsferien.
2. **Gebucht:** eingetragener und genehmigter Urlaub, darunter die Tage aus **Betriebsferien** und Tage, die Sie vor dem Start von PraxisZeit genommen haben.
3. **Beantragt (offen):** Urlaubsanträge und Änderungsanträge auf Urlaub, die die Verwaltung noch nicht genehmigt hat.
4. **Rest nach Buchungen:** Anspruch und Übertrag abzüglich des gebuchten Urlaubs, ohne die offenen Anträge.
5. **Noch verplanbar:** was nach Buchungen und offenen Anträgen übrig bleibt, einschließlich des voraussichtlichen Rests aus dem Vorjahr. Tage, die Sie schon für das nächste Jahr verplant haben, sind abgezogen und stehen darunter. Ein roter Wert heißt: Sie haben mehr geplant, als Ihnen zusteht.

> **Gut zu wissen:** **Urlaub über den Jahreswechsel:** Ihr Resturlaub aus diesem Jahr zählt für das nächste schon vor dem Jahresabschluss mit und wird dort zuerst verbraucht. Jeder Resttag lässt sich nur einmal verplanen. Ein Beispiel: Petra Schulz hat 2026 noch 3 Tage. Sie nimmt den 28. und 29. Dezember frei und beantragt dazu den 5. Januar 2027; dafür zählt der dritte Resttag. Steht dort „Der Rest aus 2026 kommt mit dem Jahresabschluss dazu“, fehlt der Verwaltung noch eine Angabe zu Ihrem Urlaub.

<a id="abwesenheit-eintragen"></a>
### Wie trage ich Urlaub oder eine andere Abwesenheit ein?

Klicken Sie oben rechts auf `Abwesenheit eintragen`.

![Formular „Abwesenheit eintragen“ mit Zeitraum, Halber Tag, Datum, Typ Urlaub, ausgegrautem Stundenfeld mit Hinweis zum Tagessoll und dem Knopf „Weiter“](/help/img/ma-abwesenheit-eintragen.webp)

1. Mehrere Tage? Setzen Sie den Haken bei `Zeitraum (mehrere Tage)`. Wochenenden, Feiertage und Ihre freien Tage werden ausgelassen.
2. Wählen Sie das **Datum** – beim Zeitraum **Von** und **Bis** (höchstens ein Jahr; Längeres in zwei Einträgen).
3. Wählen Sie den **Typ**: Urlaub, Krank, Fortbildung (außer Haus), Überstundenausgleich, Sonstiges – oder einen eigenen Grund Ihrer Praxis.
4. Das Feld **Stunden** bleibt ausgegraut: Gebucht wird Ihr Tagessoll laut Vertrag („Es wird das Tagessoll laut Vertrag gebucht“). Nur beim Überstundenausgleich füllen Sie es aus.
5. Klicken Sie auf `Speichern`. Urlaubstage gehen automatisch von Ihrem Budget ab. Verlangt Ihre Praxis eine Genehmigung, wird aus Urlaub, Fortbildung, Überstundenausgleich und Sonstiges ein Antrag; der Knopf heißt dann wie im Bild `Weiter` und zeigt Ihnen zuerst die Auswirkung, siehe [Prüfen und absenden](#pruefen-und-absenden). Gebucht wird erst, wenn die Verwaltung ihn genehmigt. Krank und eigene Gründe werden sofort gebucht.
6. **Reicht der Urlaub nicht,** nennt die Meldung das Jahr, die verfügbaren Tage und die Tage, die etwas kosten. Kürzen Sie den Zeitraum oder stellen Sie zwei Anträge.

> **Gut zu wissen:** **Stunden** sind bei allen Arten außer **Überstundenausgleich** gesperrt – gebucht wird Ihr Tagessoll. Beim Überstundenausgleich tragen Sie einen Wert über 0 ein. Für Ihr Überstundenkonto zählt trotzdem immer der ganze Tag: Es sinkt um das Tagessoll, auch wenn Sie weniger Stunden eintragen.

> **Gut zu wissen:** **Schon Zeit erfasst?** Haben Sie an einem der Tage (z. B. heute) schon gestempelt, ersetzt die Abwesenheit diese Zeiteinträge. Ist ein Eintrag dieses Tages von der Verwaltung anerkannt, geht das nicht – dann trägt die Verwaltung die Abwesenheit ein (siehe unten). Haben Sie nur einen Teil des Tages gearbeitet und waren dann krank, bitten Sie die Verwaltung, den Rest des Tages einzutragen: Dann bleibt Ihr Eintrag stehen, und die Abwesenheit füllt nur den nicht gearbeiteten Rest Ihres Tagessolls auf. Ändert sich danach die Arbeitszeit des Tages (Bearbeiten, Ausstempeln, Antrag), passt PraxisZeit diesen Rest an.

> **Gut zu wissen:** **Krank im Urlaub:** Melden Sie sich für Tage krank, an denen schon Urlaub gebucht ist, fragt der Dialog „Krankmeldung im Urlaub“ nach. Mit `Urlaub zurückerstatten` werden die Tage als Krank gebucht, und Sie bekommen die Urlaubstage zurück. Liegt der Tag in der Vergangenheit, wenden Sie sich an die Verwaltung.

> **Achtung:** **Vergangene Tage nur per Antrag:** Liegt das Datum in der Vergangenheit, ist `Speichern` gesperrt. Stellen Sie den Antrag in Zeiterfassung → `Journal` über das **+** in der Zeile des Tages: Wählen Sie die Art – Arbeit, Krank, Fortbildung, ÜSt-Ausgleich, Sonstiges oder einen eigenen Grund Ihrer Praxis –, geben Sie eine Begründung ein, klicken Sie auf `Weiter` und nach dem Prüfen auf `Antrag absenden`. Daraus wird ein Änderungsantrag. Stunden brauchen Sie bei einer Abwesenheit nicht einzutragen, gebucht wird das Tagessoll. Urlaub geht dort nicht; an Wochenenden und Feiertagen gibt es nur Arbeit. Das **+** steht an vergangenen Tagen ohne Eintrag und ohne Abwesenheit.

> **Achtung:** **Tag mit anerkanntem Zeiteintrag:** Liegt an einem der Tage ein Zeiteintrag, den die Verwaltung anerkannt hat, lehnt PraxisZeit die Buchung ab und nennt den Tag, z. B. „Am 05.10.2026 gibt es einen anerkannten Zeiteintrag – bitte an die Verwaltung wenden.“ Die Verwaltung trägt die Abwesenheit für diesen Tag ein; die übrigen Tage können Sie getrennt buchen.

<a id="halben-tag-urlaub"></a>
### Wie nehme ich einen halben Tag Urlaub?

Wie oben über `Abwesenheit eintragen` – für einen einzelnen Tag.

![Formular „Abwesenheit eintragen“ mit Haken bei „Halber Tag (zählt als 0,5 Tag)“ und ausgegrautem Stundenfeld mit dem Hinweis zum halben Tagessoll](/help/img/ma-halber-tag.webp)

1. Setzen Sie den Haken bei `Halber Tag (zählt als 0,5 Tag)`. Er steht nur bei einem einzelnen Tag bereit, nicht bei Krank oder Überstundenausgleich.
2. Das Feld **Stunden** bleibt ausgegraut („Halber Tag: 0,5 × Tagessoll wird automatisch gebucht“): Gebucht wird das halbe Tagessoll.
3. Wählen Sie Datum und Typ und klicken Sie auf `Speichern` (mit Genehmigungspflicht auf `Weiter`, dann auf `Antrag absenden`). Vom Urlaubskonto gehen 0,5 Tage ab.

<a id="urlaubsantrag-status"></a>
### Wie stelle ich einen Urlaubsantrag, und wo sehe ich, ob er genehmigt ist?

Verlangt Ihre Praxis eine Genehmigung, tragen Sie den Urlaub wie oben ein. Nach `Weiter` und `Antrag absenden` erscheint „Antrag gestellt – wartet auf Genehmigung“, und die Seite wechselt zum Tab `Meine Anträge`. Ohne Genehmigungspflicht gibt es diesen Tab nicht.

![Tab „Meine Anträge“ mit einem genehmigten Urlaubsantrag über drei Tage und dem Datum, an dem er gestellt wurde](/help/img/ma-meine-antraege.webp)

1. Unter `Meine Anträge` stehen alle Ihre Anträge: Urlaub, Fortbildung, Überstundenausgleich und Sonstiges.
2. Jeder Antrag steht als Karte mit seinem Status – **Offen**, **Genehmigt**, **Abgelehnt** (mit Ablehnungsgrund) oder **Zurückgezogen** – und dem Datum, an dem er gestellt wurde.
3. Neben dem Zeitraum steht, wie viele Tage der Antrag kostet. Es zählen nur Ihre Arbeitstage; ein halber Tag zählt 0,5.

<a id="pruefen-und-absenden"></a>
### Was zeigt mir „Prüfen und absenden“ vor dem Antrag?

Vor jedem Antrag rechnet PraxisZeit aus, was er ändert – bei Urlaub, Überstundenausgleich, Fortbildung und Sonstigem ebenso wie bei Änderungs- und Löschanträgen. Klicken Sie im Formular auf `Weiter`. Noch ist nichts gesendet.

![Dialog „Prüfen und absenden“ zu einem Urlaubsantrag: der Satz mit dem Ergebnis, darunter Urlaubskonto, dieser Antrag und „Danach verplanbar“, unten die Knöpfe „Zurück“ und „Antrag absenden“](/help/img/ma-pruefen-absenden.webp)

1. Der erste Satz nennt das Ergebnis, z. B. „Danach ist 2026 noch 1 Tag verplanbar.“ oder „Danach ist Ihr Überstundenkonto mit 4:00 h im Minus.“
2. Darunter stehen die Zahlen: gezählte Tage, Urlaub je Jahr, Überstundenkonto. „Aus Betriebsferien frei“ sind Schließtage, die Ihre Praxis dafür als Überstundenausgleich statt als Urlaub bucht. Bei einem Änderungsantrag sehen Sie Ist-Zeit, Konto und Urlaub **vorher** und **danach** und die Zeiteinträge, die dabei gelöscht werden.
3. `Zurück` führt ins Formular; Ihre Eingaben bleiben stehen.
4. Erst `Antrag absenden` schickt den Antrag an die Verwaltung.
5. **Gelbe Hinweise** sperren nichts, etwa ein Überstundenkonto im Minus oder heute schon erfasste Zeiten, die die Genehmigung löscht. Steht dort „Kann so nicht genehmigt werden“, nennt der Satz den Grund; ändern Sie den Antrag dann besser.
6. Die Zahlen gelten für den Moment. Die Verwaltung prüft beim Genehmigen erneut.
7. **Auswirkung lässt sich nicht berechnen?** Klicken Sie auf `Erneut prüfen` oder senden Sie den Antrag mit `Trotzdem absenden` ohne Vorschau.

> **Gut zu wissen:** **Jahr schon abgeschlossen?** Verlangt Ihre Praxis eine Genehmigung, können Sie für heute und künftige Tage trotzdem einen Urlaubsantrag stellen. Für vergangene Tage wenden Sie sich an die Verwaltung.

> **Gut zu wissen:** **Ändern, zurückziehen oder stornieren:** Einen offenen Antrag ändern Sie mit dem Stift `Antrag bearbeiten`; vor dem Speichern sehen Sie wieder die Auswirkung. Unter `Meine Anträge` steht neben einem offenen Antrag das Löschen-Symbol `Antrag zurückziehen`, neben einem genehmigten Antrag, der noch nicht begonnen hat, `Urlaub stornieren` (der Knopf heißt bei jeder Art so). Bestätigen Sie jeweils im Dialog.

<a id="abwesenheit-loeschen"></a>
### Wie lösche ich eine eingetragene Abwesenheit?

Unter dem Kalender stehen Ihre Abwesenheiten des Jahres als Liste. Was in der Spalte **Aktionen** steht, hängt vom Tag ab.

![Liste „Meine Abwesenheiten“: an vergangenen Urlaubstagen der Knopf „Löschung beantragen“, an den künftigen Betriebsferien-Tagen kein Knopf](/help/img/ma-loeschung-beantragen.webp)

1. **Heute oder später:** Klicken Sie in der Zeile auf `Löschen` und bestätigen Sie im Dialog.
2. **Vergangener Tag:** Dort steht `Löschung beantragen`. Es öffnet sich der Dialog „Änderungsantrag: Löschung beantragen“ mit der Abwesenheit.
3. Geben Sie die **Begründung** an, klicken Sie auf `Weiter` und nach dem Prüfen auf `Antrag absenden`. Erst wenn die Verwaltung genehmigt, wird die Abwesenheit gelöscht; den Stand sehen Sie unter Zeiterfassung → Tab `Anträge`.

> **Gut zu wissen:** Im **Journal** geht es genauso: Neben der Abwesenheit eines vergangenen Tages steht der Papierkorb **Löschung beantragen**.

> **Achtung:** **Betriebsferien-Tage** ändert nur die Verwaltung – dort steht kein Knopf. Genehmigten Urlaub, der noch nicht begonnen hat, nehmen Sie mit `Urlaub stornieren` unter `Meine Anträge` zurück. Ebenfalls nicht selbst löschen können Sie Urlaub bei eingeschalteter Genehmigungspflicht, andere Abwesenheiten aus einem genehmigten Antrag (auch dafür: `Urlaub stornieren`), Abwesenheiten, die die Verwaltung für Sie eingetragen hat, und Tage eines abgeschlossenen Jahres – wenden Sie sich dann an Ihre Verwaltung.

> **Gut zu wissen:** **So zählt Urlaub:** Ein freier Arbeitstag ist genau 1 Urlaubstag – egal, wie viele Stunden Sie an dem Tag arbeiten würden. Eine freie Woche kostet so viele Tage, wie sie Tage mit Tagessoll hat: Arbeiten Sie Montag bis Mittwoch, sind es 3. Kostet sie bei Ihnen 5 Tage, obwohl Sie an weniger Tagen arbeiten, ist Ihre Arbeitszeit noch gleichmäßig auf alle Werktage hinterlegt – sprechen Sie die Verwaltung an. Ohne Stundenzählung zählt immer jeder Werktag. **Betriebsferien** trägt PraxisZeit automatisch für Sie ein. Wird ein gebuchter Urlaubstag nachträglich zum Feiertag, kostet er keinen Urlaubstag mehr; er bleibt im Kalender stehen. Mehr dazu: [So rechnet PraxisZeit: Urlaubskonto](SO-RECHNET-PRAXISZEIT.md#urlaubskonto) und [So rechnet PraxisZeit: Betriebsferien](SO-RECHNET-PRAXISZEIT.md#betriebsferien).

<a id="antraege-korrektur-loeschung"></a>
## Anträge: Korrektur, Löschung, Status, zurückziehen

*Heutige Zeiteinträge ändern Sie selbst. Ab dem nächsten Tag ist ein Eintrag gesperrt – dann beantragen Sie die Korrektur oder Löschung, und die Verwaltung entscheidet. So bleibt jede Änderung nachvollziehbar (§ 16 ArbZG).*

<a id="antrag-wann-noetig"></a>
### Wann brauche ich einen Antrag?

In Zeiterfassung → Tab `Einträge` zeigt die Spalte **Aktionen**, was Sie tun können: Bei heutigen Einträgen stehen Stift und Papierkorb – Sie bearbeiten oder löschen selbst. Bei älteren Einträgen steht ein Schloss, daneben zwei Antragsknöpfe.

![Zeile eines gesperrten Zeiteintrags mit Schloss und den Knöpfen für Änderungsantrag und Löschantrag in der Spalte Aktionen](/help/img/ma-antrag-knoepfe.webp)

1. **Änderungsantrag stellen** (Blatt mit Stift): Zeiten, Pause oder Datum eines gesperrten Eintrags korrigieren.
2. **Löschantrag stellen** (Papierkorb neben dem Schloss): einen gesperrten Eintrag ganz entfernen lassen.

> **Gut zu wissen:** Ganz vergessen zu stempeln? Für einen vergangenen Tag ohne Eintrag gibt es oben rechts den Knopf `Antrag` – siehe [Vergangenen Tag nachtragen](#vergangenen-tag-nachtragen).

<a id="aenderungsantrag-stellen"></a>
### Wie korrigiere ich einen älteren Eintrag?

Klicken Sie in der Zeile des Eintrags auf **Änderungsantrag stellen**. Es öffnet sich der Dialog „Änderungsantrag: Eintrag ändern“.

![Dialog „Änderungsantrag: Eintrag ändern“: oben die aktuellen Werte des Eintrags, darunter die neuen Werte und die ausgefüllte Begründung](/help/img/ma-antrag-aendern.webp)

1. **Aktuelle Werte** zeigt, was heute gespeichert ist.
2. Darunter tragen Sie die richtigen Werte ein: **Datum**, **Von**, **Bis**, **Pause (Min.)** und bei Bedarf eine **Notiz**. Im Beispiel wird nur der Beginn korrigiert.
3. Schreiben Sie eine **Begründung** – sie ist Pflicht.
4. Klicken Sie auf `Weiter`, [prüfen Sie die Auswirkung](#pruefen-und-absenden) und klicken Sie auf `Antrag absenden`. Der Eintrag bleibt unverändert, bis die Verwaltung den Antrag genehmigt.

> **Achtung:** **Pflicht-Pause nicht möglich? (§ 4 ArbZG)** Erfüllen die neuen Zeiten die Pausenregel nicht, erscheint das Feld `Pflicht-Pause war nicht möglich – Begründung`. Begründen Sie dort (mindestens 10 Zeichen) und klicken Sie erneut auf `Weiter`. Hat Ihre Praxis diese Ausnahme abgeschaltet, fehlt das Feld – tragen Sie dann die Pause ein.

> **Achtung:** **Mehr als 10 Stunden am Tag? (§ 3 ArbZG)** Dann erscheint nach `Weiter` das Feld `Begründung für mehr als 10 Stunden`. Schreiben Sie, warum es so war (mindestens 10 Zeichen, z. B. „Notfall kurz vor Praxisschluss“, keine Gesundheitsangaben), und klicken Sie erneut auf `Weiter`. Ob die Zeit so übernommen wird, entscheidet die Verwaltung.

> **Gut zu wissen:** **Sonn- oder Feiertag (§ 10 ArbZG):** Liegt das Datum auf einem Sonntag oder Feiertag, fragt der Antrag zusätzlich nach dem `Ausnahmegrund (§10 ArbZG)`, z. B. „Notdienst“. Er wird mit der Genehmigung am Eintrag gespeichert.

<a id="loeschantrag-stellen"></a>
### Wie lasse ich einen falschen Eintrag löschen?

Klicken Sie in der Zeile des Eintrags auf **Löschantrag stellen**. Es öffnet sich der Dialog „Änderungsantrag: Eintrag löschen“.

![Dialog „Änderungsantrag: Eintrag löschen“ mit dem Eintrag, der gelöscht werden soll, und einer ausgefüllten Begründung](/help/img/ma-antrag-loeschen.webp)

1. **Eintrag zum Löschen** zeigt Datum, Von, Bis und Pause des Eintrags. Prüfen Sie, ob es der richtige ist.
2. Schreiben Sie eine **Begründung**.
3. Klicken Sie auf `Weiter`, [prüfen Sie die Auswirkung](#pruefen-und-absenden) und klicken Sie auf `Antrag absenden`. Gelöscht wird erst, wenn die Verwaltung genehmigt.

> **Gut zu wissen:** **Heutiger Eintrag am falschen Tag?** Beim Bearbeiten bleibt das Datum fest. Löschen Sie den heutigen Eintrag und beantragen Sie den richtigen Tag über den Knopf `Antrag`.

> **Gut zu wissen:** **Schloss schon heute?** Dann hat die Verwaltung die ganze gestempelte Zeit dieses Eintrags anerkannt („Anerkannter Eintrag – Änderung per Änderungsantrag oder über die Verwaltung“). Ändern oder löschen Sie ihn auch heute per Antrag.

<a id="antrag-status"></a>
### Wo sehe ich, ob mein Antrag genehmigt ist – und wie ziehe ich ihn zurück?

Klicken Sie in der Zeiterfassung auf den Tab `Anträge`. Darunter stehen unter **Änderungsanträge** alle Ihre Anträge, der neueste oben.

![Tab „Anträge“ in der Zeiterfassung: offener Änderungsantrag mit aktuellen und gewünschten Werten, Begründung und dem Knopf „Zurückziehen“](/help/img/ma-antraege-status.webp)

1. Der Tab `Anträge` öffnet die Liste.
2. Mit `Alle`, `Offen`, `Genehmigt` und `Abgelehnt` filtern Sie nach Status.
3. Jeder Antrag ist eine Karte: oben Status (**Offen**, **Genehmigt** oder **Abgelehnt**), Art (**Neuer Eintrag**, **Änderung** oder **Löschung**) und wann Sie ihn gestellt haben; darunter **Aktuell** und **Gewünscht** sowie Ihre Begründung.
4. Solange ein Antrag **Offen** ist, steht rechts `Zurückziehen`. Bestätigen Sie im Dialog „Antrag zurückziehen“ – der Antrag verschwindet aus der Liste.

> **Gut zu wissen:** Genehmigte oder abgelehnte Anträge lassen sich nicht zurückziehen. Bei einem Antrag aus `Anrechnung beantragen` steht zusätzlich „Anrechnung beantragt“; nach der Genehmigung „anerkannt“ oder „ohne Anerkennen genehmigt“.

<a id="antrag-abgelehnt"></a>
### Mein Antrag wurde abgelehnt – warum?

Die Verwaltung gibt bei jeder Ablehnung einen Grund an.

![Filter „Abgelehnt“ mit einem abgelehnten Änderungsantrag, rotem Kasten „Ablehnungsgrund“ und dem Vermerk, wer ihn wann bearbeitet hat](/help/img/ma-antrag-abgelehnt.webp)

1. Klicken Sie im Tab `Anträge` auf den Filter `Abgelehnt`.
2. Der rote Kasten **Ablehnungsgrund** sagt, was fehlt. Darunter steht, wer den Antrag wann bearbeitet hat.
3. Ist der Grund behoben, stellen Sie einen neuen Antrag – oder sprechen Sie die Verwaltung an.

> **Gut zu wissen:** **Anträge auf Urlaub und andere künftige Abwesenheiten** stehen nicht hier, sondern unter Abwesenheiten → `Meine Anträge` – siehe [Urlaubsantrag und Status](#urlaubsantrag-status).

<a id="auf-dem-handy"></a>
## Auf dem Handy: Stempel-Knopf, untere Leiste

*PraxisZeit läuft auch im Browser Ihres Smartphones – ohne eigene App. Auf dem schmalen Bildschirm sitzt die Navigation unten, und der runde Stempel-Knopf liegt in der Mitte, gut mit dem Daumen erreichbar.*

<a id="handy-navigation"></a>
### Wie finde ich mich auf dem Smartphone zurecht?

![PraxisZeit auf dem Smartphone: oben das Menü, unten die Leiste mit Home, Journal, Abwes. und Profil, in der Mitte der runde Stempel-Knopf](/help/img/ma-handy-start.webp)

1. Oben rechts öffnet das **Menü** (drei Striche) die ganze Navigation – auch Hilfe, Handbuch und Abmelden.
2. Der runde **Stempel-Knopf** in der Mitte der unteren Leiste öffnet die Stempeluhr. Grün mit Uhr heißt: Sie sind eingestempelt.
3. Die **untere Leiste**: `Home` (Dashboard), `Journal` (Zeiterfassung, Tab Journal), `Abwes.` (Abwesenheiten) und `Profil`.
4. Das Dashboard zeigt auf dem Handy außerdem „x von y h heute“ (angerechnete Zeit und Tagessoll) und die Karte **Letzte Einträge**; `Alle anzeigen →` öffnet die Zeiterfassung.

<a id="handy-stempeln"></a>
### Wie stempele ich auf dem Smartphone ein und aus?

Tippen Sie auf den runden Stempel-Knopf. Von unten fährt die Stempeluhr herein.

![Geöffnete Stempeluhr auf dem Smartphone mit laufender Arbeitszeit, Start 07:45, Pause und dem roten Knopf „Ausstempeln“](/help/img/ma-handy-stempeluhr.webp)

1. Die große Uhr zeigt die Zeit **Seit dem Einstempeln**, darunter **Start** und **Pause**.
2. Tippen Sie auf `Einstempeln` bzw. `Ausstempeln`. Beim Ausstempeln erscheint das Feld **Pause (Minuten)** – tragen Sie Ihre Pause ein und tippen Sie auf `Jetzt ausstempeln`.
3. `Abbrechen` schließt das Pausenfeld, das **X** oben rechts die Stempeluhr.

> **Gut zu wissen:** Es gelten dieselben Regeln wie am PC – auch die Pflicht-Pause nach § 4 ArbZG, siehe [Ausstempeln mit Pause](#ausstempeln-mit-pause). Führt Ihre Praxis für Sie keine Stundenzählung, fehlt der Stempel-Knopf.

<a id="handy-zeiterfassung"></a>
### Wie trage ich auf dem Smartphone Zeiten nach oder korrigiere sie?

Öffnen Sie über das Menü die **Zeiterfassung**. Die Einträge stehen dort als Karten, der neueste oben.

![Zeiterfassung auf dem Smartphone: oben die Knöpfe Antrag und Plus, darunter die Einträge als Karten mit Ändern und Löschen](/help/img/ma-handy-zeiterfassung.webp)

1. `Antrag`: einen vergangenen Tag ohne Eintrag beantragen.
2. Das **Plus** öffnet das Formular für einen neuen Eintrag von heute. Es fährt von unten herein.
3. Bei gesperrten Einträgen (Schloss neben dem Datum) stellt `Ändern` einen Änderungsantrag und `Löschen` einen Löschantrag. Heutige Einträge haben `Bearbeiten` und `Löschen`.

<a id="handy-qr-code"></a>
### Wie öffne ich PraxisZeit schnell auf dem Smartphone?

Sie müssen die Adresse nicht abtippen.

1. Öffnen Sie PraxisZeit am PC und klicken Sie auf der Anmeldeseite auf `Auf dem Smartphone öffnen (QR-Code)`.
2. Scannen Sie den QR-Code mit der Kamera Ihres Smartphones. Der Browser öffnet dieselbe Anmeldeseite.
3. Melden Sie sich wie gewohnt mit Benutzername und Passwort an.

> **Gut zu wissen:** Der QR-Code öffnet nur die Seite, er meldet Sie nicht an. Ihr Smartphone muss im selben Netz sein wie der Server (meist das Praxis-WLAN). Bei einem selbst ausgestellten Zertifikat bestätigen Sie die Sicherheitswarnung einmal.

<a id="als-app-installieren"></a>
### Kann ich PraxisZeit wie eine App auf den Startbildschirm legen?

Ja, auf unterstützten Geräten.

1. **Android (Chrome):** Menü des Browsers → „Zum Startbildschirm hinzufügen“.
2. **iPhone (Safari):** Teilen-Symbol → „Zum Home-Bildschirm“.

<a id="profil-passwort-2fa"></a>
## Profil, Passwort, 2FA

*Im **Profil** stehen Ihre Daten und Ihre Arbeitszeit. Dort ändern Sie Ihr Passwort und schützen Ihr Konto auf Wunsch zusätzlich mit einem Code aus einer Authenticator-App.*

<a id="profil-ueberblick"></a>
### Was steht in meinem Profil, und was kann ich selbst ändern?

Klicken Sie in der Navigation auf `Profil`.

![Profilseite mit persönlichen Daten, der Karte „Passwort ändern“, „Meine Arbeitszeit“ und dem Bereich „Weitere Einstellungen“](/help/img/ma-profil.webp)

1. `Bearbeiten`: Vorname, Nachname und E-Mail ändern und mit `Speichern` übernehmen. Auch interne Adressen wie name@praxis.local gehen. Ein Profilbild setzen Sie per Klick auf das runde Bild.
2. **Passwort ändern** → `Ändern`, siehe unten.
3. **Meine Arbeitszeit**: Ihre heute gültige Arbeitszeit, siehe unten.
4. **Weitere Einstellungen** (aufgeklappt): Zwei-Faktor-Authentifizierung, **Kalenderfarbe** für den Teamkalender und **Meine Daten exportieren** (`JSON herunterladen`): eine Datei mit Ihren Stammdaten, Zeiteinträgen, Abwesenheiten, Anträgen, Ihrem Änderungsprotokoll, Ihren Jahresüberträgen, ergänztem Urlaub, Urlaub vor dem Start und ausgezahlten Stunden.

> **Gut zu wissen:** Benutzername, Rolle, Urlaubstage und Ihre Arbeitszeit legt die Verwaltung fest. Fehlt dort etwas oder stimmt es nicht, sprechen Sie sie an.

<a id="meine-arbeitszeit"></a>
### Wo sehe ich meine Arbeitszeit und wann sie sich geändert hat?

![Karte „Meine Arbeitszeit“: Arbeitszeit-Blöcke je Wochentag mit Tagessoll, Wochenstunden und darunter der Verlauf der Änderungen](/help/img/ma-meine-arbeitszeit.webp)

1. Die Karte **Meine Arbeitszeit** im Profil.
2. Je Wochentag Ihre **Arbeitszeit-Blöcke** und Ihr **Tagessoll**, darunter Ihre **Wochenstunden**. Sind keine Blöcke hinterlegt, steht „–“ statt der Zeiten.
3. Der **Verlauf** listet jede Änderung mit dem Datum, ab dem sie gilt.

> **Gut zu wissen:** Ändert die Verwaltung Ihre Arbeitszeit, kündigt das Dashboard es 30 Tage lang an. Arbeiten Sie im Minijob mit fester Monatsarbeitszeit, heißen die Tageswerte „geplant“; ohne Stundenzählung gibt es kein Tagessoll. **Übernommenes Arbeitszeit-Fenster:** Hat Ihre Praxis Ihnen vor Version 1.20.0 ein Arbeitszeit-Fenster hinterlegt, gilt es weiter als ein Block je Tag, bis die Verwaltung es umstellt. Die Karte vermerkt dann: „Diese Zeiten begrenzen nur die Anrechnung der erfassten Zeit; das Tagessoll wird nicht aus ihnen berechnet.“

<a id="meine-arbeitszeit-wechsel"></a>
### Wie sehe ich meine Arbeitszeit, wenn ich im Wechsel arbeite?

Arbeiten Sie in einem festen Rhythmus über mehrere Wochen (z. B. eine lange und eine kurze Woche), zeigt die Karte **Meine Arbeitszeit** alle Wochen.

![Karte „Meine Arbeitszeit“ bei Arbeitszeit im Wechsel: Vermerk „Im Wechsel über 2 Wochen – diese Woche: Woche 1 von 2“, die Tage der laufenden Woche und die Liste „Wochen im Wechsel“](/help/img/ma-arbeitszeit-wechsel.webp)

1. Die Karte **Meine Arbeitszeit** im Profil.
2. Oben steht z. B. „Im Wechsel über 2 Wochen – diese Woche: Woche 1 von 2“; die Wochentage darunter zeigen die laufende Woche. Als Wochenstunden steht das Mittel, z. B. „Wochenstunden: Ø 30,0 (diese Woche 26,0)“.
3. Unter **Wochen im Wechsel** stehen alle Wochen mit ihren Stunden; die laufende ist markiert.
4. Tagessoll, Anrechnung und Stempelkarte nutzen an jedem Tag die Werte seiner Woche.

<a id="passwort-aendern"></a>
### Wie ändere ich mein Passwort?

Klicken Sie in der Karte **Passwort ändern** auf `Ändern`.

![Karte „Passwort ändern“ mit den Feldern Aktuelles Passwort, Neues Passwort und Passwort bestätigen sowie dem Knopf „Speichern“](/help/img/ma-passwort-aendern.webp)

1. **Aktuelles Passwort** eingeben.
2. **Neues Passwort** eingeben: mindestens 10 Zeichen, 1 Großbuchstabe, 1 Kleinbuchstabe, 1 Ziffer. Höchstens 128 Zeichen. Gängige Passwörter (zum Beispiel „Sommer2026!“ oder „Praxis2026!“) und Passwörter, die Ihren Namen, Benutzernamen, Ihre E-Mail-Adresse oder den Praxisnamen enthalten, werden abgelehnt – gut sind mehrere zufällige Wörter. Ihr bisheriges Passwort bleibt gültig, bis Sie es ändern.
3. Unter **Passwort bestätigen** das neue Passwort wiederholen.
4. Klicken Sie auf `Speichern`.

> **Gut zu wissen:** Nach dem Ändern bleiben Sie hier angemeldet. Alle anderen Sitzungen – etwa auf dem Smartphone – werden abgemeldet; dort melden Sie sich mit dem neuen Passwort wieder an.

<a id="zwei-faktor-einrichten"></a>
### Wie schütze ich mein Konto mit Zwei-Faktor-Authentifizierung (2FA)?

Sie brauchen eine Authenticator-App auf dem Smartphone, z. B. Google Authenticator oder Authy. Im Profil unter **Weitere Einstellungen** → **Zwei-Faktor-Authentifizierung (2FA)** klicken Sie auf `2FA aktivieren`, bestätigen Ihr aktuelles Passwort und klicken auf `Weiter`.

![Einrichtung der Zwei-Faktor-Authentifizierung: QR-Code für die Authenticator-App, Schlüssel zum Abtippen und Feld für den 6-stelligen Code](/help/img/ma-2fa-einrichten.webp)

1. Scannen Sie den **QR-Code** mit Ihrer Authenticator-App. Alternativ tippen Sie den Schlüssel darunter in die App ein.
2. Geben Sie den **6-stelligen Code** ein, den die App jetzt anzeigt.
3. Klicken Sie auf `Bestätigen & 2FA aktivieren`. Ab jetzt fragt die Anmeldung nach dem Code, siehe [Anmelden mit 2FA](#anmelden-mit-2fa). Hier bleiben Sie angemeldet; alle anderen Sitzungen – etwa auf dem Smartphone – werden abgemeldet.

<a id="zwei-faktor-ausschalten"></a>
### Wie schalte ich 2FA aus, z. B. vor einem Handywechsel?

Solange 2FA aktiv ist, lässt sie sich nicht neu einrichten. Schalten Sie sie erst mit dem alten Gerät aus.

1. Klicken Sie im Profil unter **Zwei-Faktor-Authentifizierung (2FA)** auf `2FA deaktivieren`.
2. Geben Sie Ihr aktuelles Passwort und den aktuellen 6-stelligen Code aus der App ein.
3. Klicken Sie auf `2FA deaktivieren`. Danach richten Sie 2FA auf dem neuen Gerät neu ein.

> **Achtung:** **Handy verloren?** Dann haben Sie keinen Code mehr. Die Verwaltung setzt Ihre 2FA zurück; danach melden Sie sich nur mit dem Passwort an und richten 2FA neu ein.

<a id="schichtplan"></a>
## Schichtplan (wenn eingeschaltet)

> **Gut zu wissen:** **Nur wenn eingeschaltet:** Den Schichtplan gibt es nur, wenn Ihre Praxis die Schichtplanung nutzt. Sonst fehlt der Menüpunkt – dieses Kapitel können Sie dann überspringen.

*Der Schichtplan zeigt, wer wann an welchem Arbeitsplatz eingeteilt ist. Er ist ein reines Planungswerkzeug: Ihre Zeiteinträge, Ihr Urlaub und Ihr Überstundenkonto ändern sich dadurch nicht.*

<a id="schichtplan-ansehen"></a>
### Wo sehe ich, wann ich wo eingeteilt bin?

Klicken Sie in der Navigation auf `Schichtplan`.

![Seite Schichtplan: Plan „Wochenplan Praxis“ mit Wochenraster Montag bis Freitag mit den Arbeitsplätzen Anmeldung und Labor und den eingeteilten Personen](/help/img/ma-schichtplan.webp)

1. Jeder Plan steht mit seinem Namen und seiner Beschreibung über einem Wochenraster: je Tag die Arbeitsplätze mit Uhrzeit und den eingeteilten Personen. Ein **»** vor einem Text ist ein Hinweis zur Einteilung, z. B. „» Telefondienst bis 9:00“.
2. `PDF` erstellt den angezeigten Plan als Aushang zum Ausdrucken.

> **Gut zu wissen:** Gelten heute mehrere Pläne, z. B. einer je Standort, stehen alle untereinander. Hat die Verwaltung einen Plan für später freigegeben, wählen Sie ihn unter „Vorschau — freigegeben, gilt aber (noch) nicht heute:“. Er trägt dann den Hinweis „Dieser Plan gilt noch nicht — er ist zur Ansicht freigegeben.“ bzw. „Dieser Plan gilt nicht mehr — er ist zur Ansicht freigegeben.“

> **Gut zu wissen:** **Pläne im Wechsel:** Wechseln Sie sich mit einer Kollegin wochenweise ab, steht über dem Plan zum Beispiel „Im Wechsel: Woche 1 von 2 (Wochen ab …)“ mit Ihren nächsten Wochen. In der Woche, in der der andere Plan dran ist, steht dort „Diese Woche gilt dieser Plan nicht — er wechselt sich mit einem anderen Plan ab.“, und das Dashboard zeigt keine Einteilung aus diesem Plan.

<a id="einteilung-heute"></a>
### Wo sehe ich meine Einteilung für heute?

Auf dem Dashboard, sobald Sie heute eingeteilt sind.

![Dashboard-Karte „Deine Einteilung heute“ mit Arbeitsplatz, Uhrzeit, Planname und dem Hinweis zur Einteilung](/help/img/ma-einteilung-heute.webp)

1. Die Karte **Deine Einteilung heute** zeigt je Einsatz Arbeitsplatz, Uhrzeit und Plan – und den Hinweis mit **»**, falls einer gesetzt ist.

> **Gut zu wissen:** Für welche Arbeitsplätze Sie eingewiesen sind, steht im Profil unter **Meine Einweisungen**. Einteilung und Einweisungen pflegt die Verwaltung.

<a id="haeufige-fragen"></a>
## Häufige Fragen

<a id="faq-eintrag-verschwunden"></a>
### Ich sehe meinen gespeicherten Eintrag nicht mehr.

1. Prüfen Sie, ob der richtige Monat angezeigt wird. Blättern Sie mit den Pfeilen neben dem Monatsnamen.

<a id="faq-warnung-arbeitszeit"></a>
### Beim Eintragen erscheint eine Warnung zur Arbeitszeit.

PraxisZeit prüft die Grenzen des Arbeitszeitgesetzes:

1. **Mehr als 8 Stunden netto:** Hinweis – zulässig, wenn es ausgeglichen wird (§ 3 ArbZG).
2. **Mehr als 10 Stunden netto:** beim Eintragen von Hand nur mit Begründung und Genehmigung der Verwaltung; beim Ausstempeln nur eine Warnung, weil die Zeit schon geleistet ist.
3. **Zu kurze Pause oder mehr als 6 Stunden am Stück ohne Pause (§ 4 ArbZG):** Speichern und Ausstempeln erst mit ausreichender Pause oder – wenn Ihre Praxis das erlaubt – mit Begründung.
4. **Überschneidung** mit einem anderen Eintrag desselben Tages: Speichern und Einstempeln sind gesperrt; der Hinweis nennt den Eintrag.
5. **Weniger als 11 Stunden Ruhezeit** seit dem letzten Arbeitsende oder bis zum nächsten Arbeitsbeginn (§ 5 ArbZG): Warnung beim Einstempeln, Eintragen, Bearbeiten und beim Antrag, gesperrt wird nichts.

<a id="faq-angerechnet-ab"></a>
### Bei meinem Eintrag steht „gestempelt 07:30 · angerechnet ab 07:45“.

1. Für diesen Wochentag sind Arbeitszeit-Blöcke hinterlegt. Vor dem ersten und nach dem letzten Block wird nur bis zum Puffer angerechnet; Ihre Stempelzeit bleibt gespeichert. Siehe [Nicht angerechnete Zeit](#nicht-angerechnete-zeit).

<a id="faq-datum-grau"></a>
### Ich will das Datum eines Eintrags ändern, aber das Feld ist grau.

1. Beim Bearbeiten bleibt das Datum fest. Löschen Sie den Eintrag und beantragen Sie den richtigen Tag über `Antrag` – siehe [Vergangenen Tag nachtragen](#vergangenen-tag-nachtragen).

<a id="faq-arbeitszeit-geaendert"></a>
### Auf dem Dashboard steht, dass meine Arbeitszeit geändert wurde.

1. Die Verwaltung hat Ihre Arbeitszeit geändert – Wochenstunden, Tagesplan oder Arbeitszeit-Blöcke. Der Hinweis nennt das Datum und, falls erfasste Einträge neu berechnet wurden, wie viele. Er verschwindet nach 30 Tagen; die Einzelheiten stehen unter [Meine Arbeitszeit](#meine-arbeitszeit).

<a id="faq-urlaubsanspruch"></a>
### Wie berechnet sich mein Urlaubsanspruch?

1. Der Jahresanspruch richtet sich nach Ihren Arbeitstagen pro Woche (z. B. 5 Tage → 30 Tage, 3 Tage → 18 Tage); den genauen Wert legt die Verwaltung fest. Verbraucht wird nach Tagen: ein freier Arbeitstag ist ein Urlaubstag, ein halber Tag 0,5.
2. Resturlaub aus dem Vorjahr kommt dazu. Von selbst streicht PraxisZeit nichts; eine Frist ist nur ein Hinweis.

<a id="faq-ueberstundenausgleich"></a>
### Was passiert bei „Überstundenausgleich“?

1. Sie bauen Überstunden ab. Ihr Soll für den Tag bleibt, der Tag zählt mit 0 Ist-Stunden: Ihr Überstundenkonto sinkt um das Tagessoll, unabhängig von den eingetragenen Stunden. Urlaub wird nicht abgezogen. Verlangt Ihre Praxis eine Genehmigung, sehen Sie vor dem Absenden, wie Ihr Konto danach steht; geht es ins Minus, warnt PraxisZeit nur.

<a id="faq-keine-stunden"></a>
### Bei mir fehlen Monatssaldo, Überstundenkonto und Stempel-Knopf. Ist das ein Fehler?

1. Nein. Für manche Mitarbeitende führt die Praxis keine Stundenzählung. Urlaub und Krankheit werden trotzdem nach Tagen geführt, und Abwesenheiten tragen Sie ganz normal ein.

<a id="faq-minus"></a>
### Was bedeutet ein rotes Minus beim Saldo?

1. Sie haben weniger gearbeitet als Ihr Soll. Ein grüner Wert heißt: mindestens das Soll.

<a id="faq-wochenende-feiertag"></a>
### Wie trage ich Arbeit am Wochenende oder Feiertag ein, z. B. einen Notdienst?

1. **Am selben Tag:** stempeln Sie wie gewohnt oder legen Sie über `Neuer Eintrag` einen Eintrag an. An Sonn- und Feiertagen fragen das Formular und beim Ausstempeln die Stempelkarte nach dem **Ausnahmegrund**, z. B. „Notdienst“.
2. Nach dem Speichern erscheint der Hinweis „Sonntagsarbeit eingetragen (§9 ArbZG)“ bzw. „Feiertagsarbeit eingetragen (§9 ArbZG)“. Fehlt der Ausnahmegrund, bittet er darum (§ 10 ArbZG); ist einer eingetragen, bestätigt er ihn.
3. **Nachträglich:** über den Knopf `Antrag` oder im Journal über das **+** in der Zeile des Tages – beide fragen an Sonn- und Feiertagen nach dem `Ausnahmegrund (§10 ArbZG)`.
4. An diesen Tagen ist Ihr Soll 0 – die angerechneten Stunden erhöhen Ihren Saldo. Solche Einträge tragen in der Liste das Kennzeichen „So/FT“.

<a id="faq-passwort-vergessen"></a>
### Ich habe mein Passwort vergessen.

1. Wenden Sie sich an Ihre Verwaltung. Sie setzt Ihr Passwort zurück.

<a id="kurzhilfe"></a>
### Was bedeutet das kleine „?“ neben einer Überschrift?

An vielen Stellen steht neben einer Überschrift ein kleines **?**. Es erklärt die Stelle in zwei, drei Sätzen, ohne die Seite zu verlassen.

![Geöffnete Kurzhilfe neben der Kachel Überstundenkonto: kurzer Erklärtext und der Link „Mehr im Handbuch →“](/help/img/ma-kurzhilfe.webp)

1. Klicken Sie auf das **?**. Ein kleines Fenster mit der Erklärung öffnet sich; ein zweiter Klick, die Escape-Taste oder ein Klick daneben schließt es.
2. `Mehr im Handbuch →` öffnet die passende Stelle in diesem Handbuch.

<a id="problem-melden"></a>
### Problem melden: Wie schicke ich einen Fehler oder einen Vorschlag an die Entwickler?

Klicken Sie unten links in der Seitenleiste auf `Hilfe` und dann unten in der Hilfe auf `Fehler melden / Feedback`. Es öffnet sich das Fenster **Problem melden**.

![Fenster „Problem melden“ in der Vorschau: Titel und bereinigte Beschreibung (E-Mail-Adresse unkenntlich), darunter Zurück, Als Datei speichern und Senden](/help/img/ma-problem-melden.webp)

1. Wählen Sie die Art: **Fehler**, wenn etwas nicht so funktioniert wie erwartet, oder **Feedback** für Vorschläge und Wünsche.
2. Geben Sie einen **Titel** und eine **Beschreibung** ein: Was haben Sie getan, was ist passiert, was hätten Sie erwartet? Wählen Sie den **Schweregrad** (Niedrig bis Kritisch). Ein Bildschirmfoto und eine Rückmelde-E-Mail sind freiwillig. **Bitte keine Namen von Mitarbeitenden oder Notizen aus Zeiteinträgen eintragen.**
3. Klicken Sie auf `Vorschau`. Sie sehen genau den Text, der übertragen wird; PraxisZeit hat ihn vorher bereinigt (zum Beispiel E-Mail-Adressen unkenntlich gemacht). Mit `Zurück` ändern Sie Ihre Angaben.
4. Klicken Sie auf `Senden`. Nach dem Senden zeigt PraxisZeit eine **Nummer** der Meldung. Notieren Sie sie, wenn Sie später nachfragen möchten. Der Link `Bekannte Probleme ansehen` zeigt bereits gemeldete Probleme; die Seite verlangt eine Anmeldung auf praxiszeit.mr-development.de.
5. **Ohne Internet oder wenn das Senden scheitert** („Senden fehlgeschlagen – als Datei speichern?“): Klicken Sie auf `Als Datei speichern` und geben Sie die Datei Ihrer Verwaltung. Ihre Eingaben bleiben im Fenster erhalten; der Knopf heißt nach einem Fehlschlag `Erneut senden`, falls das Netz wieder da ist. Hat Ihre Praxis keinen Meldeschlüssel eingerichtet (älterer Meldeweg), wird die freiwillige Rückmelde-E-Mail nicht übertragen.
