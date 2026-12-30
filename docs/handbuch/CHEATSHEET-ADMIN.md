# PraxisZeit – Kurzanleitung Administrator

---

## Login & Navigation
**URL:** `https://[Server-Adresse]/login` (beim ersten Aufruf Zertifikat-Warnung „Erweitert → Weiter zu …" bestätigen)

**Mitarbeiter-Bereich:** Dashboard · Zeiterfassung · Abwesenheiten · Profil

**Administration:** Admin-Dashboard · Benutzerverwaltung · Arbeitszeiten im Team · Änderungsanträge · Berichte · Abwesenheiten · Änderungsprotokoll · Fehler-Monitoring · Anträge · Import · Einstellungen · Schichtplanung (wenn eingeschaltet) · Datensicherung

**Sitzung:** nach **12 Stunden ohne Nutzung** automatisch abgemeldet (auch bei offener Seite), spätestens nach 7 Tagen. 2FA einschalten oder Passwort ändern meldet alle anderen eigenen Sitzungen ab.

> **Neu hier?** Der **Schnellstart** (Button unten links in der Seitenleiste) führt in wenigen Minuten durch die Ersteinrichtung der Praxis.

---

## Benutzerverwaltung

### Neuen Mitarbeiter anlegen
**Benutzerverwaltung** → **„Neue:r Mitarbeiter:in"**
- Benutzername (Login-Name), Passwort (mind. 10 Zeichen, Groß- + Kleinbuchstabe + Ziffer; gängige Passwörter, Name, Benutzername, Praxisname abgelehnt)
- Vorname / Nachname, E-Mail (optional; Form name@domain, interne Adressen wie name@praxis.local und Umlaute erlaubt)
- Wochenstunden, Arbeitstage/Woche, Urlaubstage
- **Arbeitszeit** (nur bei Stundenzählung): **„Gleichmäßig"** (Wochenstunden + Arbeitstage), **„Nach Tagen"** (Stunden je Wochentag) oder **„Nach Arbeitsblöcken"** (Blöcke je Wochentag, Wochenstunden + Arbeitstage werden abgeleitet – s. u.). „Gleichmäßig" gibt es nicht bei weniger als 5 Arbeitstagen pro Woche (Ausnahmen: ohne Stundenzählung, 0 Wochenstunden)
- Rolle: Mitarbeiter:in oder Admin (Admin anlegen oder zum Admin machen: mit **Ihrem** Passwort bestätigen)
- Optional: **Stundenzählung aktiv** (s. u.), **ArbZG-Prüfungen aussetzen (§18)** (separate Checkbox – s. u.), Nachtarbeitnehmer (§6), **Nimmt an Betriebsferien teil** (Standard an), Erster/Letzter Arbeitstag (Soll nur in diesem Zeitraum), Abteilung/Bereich, **Kalenderfarbe**, Anfangssaldo Überstunden

> **Urlaub (Tagesprinzip):** 1 freier Arbeitstag = 1 Urlaubstag (unabhängig von Tagesstunden/Wochentag). Halbtag = 0,5. Anspruch anteilig: `30 × Arbeitstage/5`. Verbrauch tagebasiert, Stunden nur intern.

> **Vertragsverlauf:** **Urlaubsanspruch pro Jahr ab diesem Datum**, Stundenzählung und Minijob-Einstellungen ändern Sie nur im Dialog **„Arbeitszeit anpassen…"** (Abschnitt **„Urlaub und Abrechnung"**, Vorschlag über **„Vorschlag übernehmen (N)"**). Wechselt der Anspruch im Jahr, wird anteilig nach Monaten gerechnet (24 × 10/12 + 30 × 2/12 = 25,0). Minijob-Änderungen nur zum Monatsersten. Das Bearbeiten-Formular zeigt die Werte nur an.

> **Benutzerübersicht (#194)** zeigt je MA Urlaubskonto **und** aktuellen Überstundensaldo in der Spalte **„Überstunden (JTD)"**; „—" bei Mitarbeitern ohne Stundenzählung.

> **Start mitten im Jahr:** Hinweis **„PraxisZeit kennt den Urlaub vor dem Start nicht“** (Admin-Dashboard, Benutzerverwaltung) → **„Urlaub nachtragen“** → je Person die vorher genommenen Tage, die **nicht** in PraxisZeit stehen (0 = nichts genommen, leer = offen) → Speichern. **Vor dem Jahresabschluss** erledigen; Jahr schon abgeschlossen → Abschluss danach erneut erstellen. Einzelne Angabe ändern: „Vorjahresübernahme“ → „Vor dem Start … genommen (Tage)“.

> **Mindesturlaub:** Liegt der Jahresurlaub (laufendes/nächstes Jahr, ohne abgeschlossene Jahre) unter dem gesetzlichen Mindesturlaub (BUrlG, z. B. nach Ein- oder Austritt), zeigt die Benutzerverwaltung den gelben Kasten **„Urlaubsanspruch unter dem gesetzlichen Mindesturlaub"** und das Kennzeichen **„Mindesturlaub"** (kurze Einblendung auch nach Anlegen, Ein-/Austrittsänderung, Arbeitszeit-Änderung). PraxisZeit **warnt nur**, der Anspruch bleibt unverändert. **„Urlaub ergänzen"** schlägt die fehlenden Tage vor (Schritte 0,1), speichert erst nach Bestätigung, protokolliert („Urlaub ergänzt"); gilt nur für dieses Jahr, ungekürzt. Ändern/entfernen: **„Vorjahresübernahme"** → Abschnitt **„Ergänzter Urlaub"** („Ändern", „Entfernen" → „Ja, entfernen"; „Urlaub ‹Jahr› ergänzen…" für laufendes/nächstes Jahr). Zusatzurlaub (Schwerbehinderung, Jugendliche, Tarif) kennt PraxisZeit nicht; keine Rechtsberatung.

> **Ein-/Austritt nachträglich verschoben:** Schließtage im neu abgedeckten Zeitraum werden nachgebucht („Betriebsferien im geänderten Beschäftigungszeitraum nachgebucht: N Schließtage"), außerhalb des verkürzten Zeitraums entfernt; abgeschlossene Jahre nur Hinweis. Erster Arbeitstag vor die erste Arbeitszeit-Änderung vorverlegt → Verlaufszeile „Automatisch erfasster Ausgangswert …" mit dem Vertrag des bisherigen ersten Arbeitstags.

> **Monatsjournal (#311):** Buch-Symbol in der Aktionsspalte öffnet das Journal; Überschrift jetzt **„Monatsjournal: Vorname Nachname"**.

### Stundenzählung an/aus (#191)

Checkbox **„Stundenzählung aktiv"** (Standard an). Aus = **Mitarbeiter ohne Stundenzählung** (NIE „leitende Angestellte" nennen!).
- Keine Soll-/Ist-/Überstundenberechnung → Spalte „Überstunden (JTD)" zeigt **„—"**.
- Feld Anfangssaldo und Auswahl **„Arbeitszeit"** (Tagesplan/Blöcke) entfallen; Arbeitszeit-Blöcke kappen nicht.
- **Urlaub + Krank zählen trotzdem – tagebasiert** (1 Tag = 1 Tag, halber Tag = 0,5; „Frei"-Sondertag = 1 Tag, „halber Feiertag" 24./31.12. und verkürzter Tag = 0,5 Tag). Anspruch anteilig + Vorjahresübernahme bleiben.

> **Abgrenzung – zwei getrennte Checkboxen, nicht verwechseln:**
> - **„Stundenzählung aktiv"** = ob Soll-/Ist-/Überstunden geführt werden. Hat **nichts** mit §18 zu tun.
> - **„ArbZG-Prüfungen aussetzen (§18)"** = eigene Checkbox, setzt nur die ArbZG-Prüfungen aus (echte leitende Angestellte i. S. §18). Frei kombinierbar.

### Arbeitszeit-Blöcke (ab 1.20.0)

Je MA und Wochentag (Mo–Fr) bis zu **3 Blöcke** „von–bis" + **„Pause innerhalb der Blöcke"** (Raster 5 Min.); gepflegt nur mit Wirkungsdatum über **„Arbeitszeit anpassen…"** (s. u.), beim Anlegen Modus **„Nach Arbeitsblöcken"**.
- **Tagessoll = Σ Blöcke − Pause** (z. B. 08–12 + 15–18, Pause 30 → 6:30 h); Wochenstunden und Arbeitstage werden abgeleitet, ein Wochentag ohne Block ist kein Arbeitstag.
- **Kappung:** vor dem ersten, nach dem letzten und **zwischen** den Blöcken nicht angerechnet; **Puffer an jedem Blockrand** (Einstellungen → „Soll-Arbeitszeit-Fenster", Default **15**). Lücke ≤ 2 × Puffer wird voll angerechnet → geplante Pause als „Pause innerhalb der Blöcke" erfassen, nicht als kurze Lücke.
- Beispiel: Blöcke 08–12 + 15–18, Puffer 15, gestempelt 08:00–18:00 ohne Pause → **7:30 h** angerechnet (08:00–12:15 + 14:45–18:00), 2:30 h nicht; die Stempel bleiben gespeichert (§16).
- **Werktag ohne Block** (bei MA mit Blöcken) = **0 h** angerechnet (Stempel bleibt gespeichert), bis **„Anerkennen“** bzw. **„Genehmigen und anerkennen“**; übernommene Arbeitszeit-Fenster ausgenommen (Tag ohne Fenster bleibt ungekappt).
- **Kein Block → keine Kappung:** Wochenende, Feiertage, „freie" Sondertage („halber Feiertag" und verkürzter Tag behalten die Blöcke); MA ohne Stundenzählung; **anerkannte** Einträge. §18-MA werden trotzdem gekappt. Greift an allen Schreibwegen (Stempeln, manuell, Admin-Korrektur, Antrag, XLS-Import). Feiertag/Bundesland/Sondertag **nachträglich** geändert → bestehende Einträge dieser Tage werden nur genannt, nicht neu berechnet: öffnen + unverändert speichern (fehlt dann die gesetzliche Pause, z. B. bei über die Blocklücke durchgestempeltem Dienst: Pause ergänzen).
- **Auto-Close** (vergessenes Ausstempeln, 23:59) prüft §3/§4 (Vermerk in der Notiz, Hinweis an MA, Dashboard-Karte „Automatisch geschlossene Einträge – Ende fehlt") und rechnet nur bis zum letzten Block + Puffer an („automatisch geschlossen"), an einem Werktag ohne Block 0 h; bis 23:59 nur, wo nichts gekappt wird (keine Blöcke hinterlegt, Wochenende/Feiertag, ohne Stundenzählung); tatsächliches Ende nachtragen (MA per Änderungsantrag) – auch ein echtes Ende 23:59 ist eintragbar (wird gekappt wie jedes Ende, bis 23:59 angerechnet erst nach „Anerkennen").
- **Pausen:** Lücke ab 15 Min. (nach Abzug des Puffers) zählt für §4 als Pause; Pause eingetragen **und** über die Lücke durchgestempelt → beides abgezogen (Hinweis „Pause in der Lücke wird zusätzlich abgezogen: …").
- **Sichtbar:** Zusatzzeile am Eintrag („… 2:30 h zwischen den Blöcken nicht angerechnet"), Journal-Summe „Anwesenheit nicht angerechnet", Export-Spalte „Nicht angerechnet (Min)".
- **Anerkennen** (Admin-Dashboard-Detail, Monatsjournal): ganze gestempelte Zeit zählt, dauerhaft (keine Rücknahme), protokolliert („Anrechnung anerkannt"); offener Eintrag erst nach dem Ausstempeln, automatisch geschlossener erst mit tatsächlichem Ende. MA beantragen das per **„Anrechnung beantragen"**.
- **Mehrere anerkennen** (Monatsjournal): Häkchen **„Auswählen"** je Eintrag oder **„Alle nicht angerechneten auswählen"** → **„Ausgewählte anerkennen (n)"** → bestätigen; alle oder keiner (Meldung nennt den Tag); offene und automatisch geschlossene Einträge ohne Häkchen.
- **Vertrag ab erstem Arbeitstag:** Gilt die Arbeitszeit erst ab heute, bietet der Dialog **„Ab {erster Arbeitstag} übernehmen"** an; Einträge, die dadurch Zeit verlieren (z. B. Aushilfe an einem „Tag ohne Block"), beim Speichern gleich mit anerkennen (**„Speichern und N Einträge anerkennen"**, keine Rücknahme).
- **Altbestand:** frühere Soll-Fenster = „Arbeitszeit-Fenster (Altbestand, nur Kappung)" (kappen nur, ändern das Soll nicht) → im Dialog **„In Arbeitszeit-Blöcke umwandeln"** oder **„Fenster entfernen"**.
- ⚖️ Nichtanrechnung ersetzt keine Vergütungsentscheidung (§ 611a, § 612 BGB; MiLoG) – geduldete Arbeit anerkennen. Mitbestimmung § 87 Abs. 1 Nr. 2, 3, 6 BetrVG; Jugendliche §§ 11, 12 JArbSchG – PraxisZeit prüft das nicht.

### Arbeitszeit ändern (Wochenstunden, Tagesplan, Blöcke)
**Benutzer öffnen** → Button **„Arbeitszeit anpassen…"** (oder Uhr-Symbol in der Benutzerliste) → Dialog **„Arbeitszeit & Wochenstunden"** → **„Gültig ab"** → Modus **„Gleichmäßig"** / **„Nach Tagen"** / **„Nach Arbeitsblöcken"** (live je Tag „Gesamtzeit · Pause · Tagessoll" + Wochensumme; Blöcke nur bei Stundenzählung) → optional Notiz → Auswirkung prüfen → Speichern
→ Gilt für **alle** MA: Wochenstunden, Tagesstunden, Modus, Arbeitstage und Blöcke sind im Bearbeiten-Formular nur Anzeige (Bereich „Arbeitszeit heute") des heute gültigen Stands, mit Blöcken Modus „Nach Arbeitsblöcken"; beim **Anlegen** normale Felder bzw. Block-Editor
→ **„Tagessoll prüfen"** in der Benutzerliste: bestehender Vertrag „Gleichmäßig" mit weniger als 5 Arbeitstagen. Er rechnet unverändert weiter; bei der nächsten Änderung „Nach Tagen" oder „Nach Arbeitsblöcken" wählen
→ **Auswirkung** vor dem Speichern: Tagessoll je Wochentag alt → neu, Einträge je Monat alt → neu, übersprungene (mit Grund), Abwesenheiten, Δ Soll / Δ angerechnet / Überstundenkonto / Urlaubsverbrauch; Haken „Ich habe die Auswirkungen geprüft und möchte speichern" Pflicht, sobald Einträge, Abwesenheiten, Überstundenkonto oder Urlaubsverbrauch betroffen sind (rückwirkend immer)
→ **Rückwirkend:** Einträge an geänderten Wochentagen werden ab Rohstempel mit dem aktuellen Puffer **neu gekappt** (ohne Rohstempel „nicht erweiterbar"), danach Abwesenheits-Stunden aufs neue Tagessoll – auch bei Zukunftsdatum (Urlaubs**tage** bleiben); offene Einträge vergangener Tage werden vorher geschlossen; abgeschlossenes Jahr wird nur gemeldet
→ **Verkürzung** (Eintrag verliert Zeit **oder** Überstundenkonto sinkt – auch durch höheres Soll – **oder** Misch-Tag-Gutschrift sinkt stärker als das Tagessoll – der Kasten nennt den Tag; wird der Eintrag dieses Misch-Tags in „Einträge, die Zeit verlieren“ anerkannt, entfällt das): Standard **„Ab heute (…) wirksam – vergangene Einträge bleiben unverändert"** (verliert kein Eintrag: „… – vergangene Tage bleiben unverändert"; verliert schon der heutige Tag: „Ab TT.MM.JJJJ wirksam – …" = ab morgen); **rückwirkend** nur mit Grund („Arbeitszeit war falsch hinterlegt (Fehlerkorrektur)" / „Mit der beschäftigten Person vereinbart" / „Sonstiges"), Begründung (10–400 Zeichen) + Haken; Protokoll-Kürzel „[Erfassungsfehler korrigiert]" / „[Einvernehmlich vereinbart]" / „[Sonstiges]". Grund, Begründung und Notiz teilen sich das Notizfeld („Notiz und Begründung zusammen höchstens 500 Zeichen."). Falsche **Stempel** am Zeiteintrag korrigieren, nicht über die Arbeitszeit. Reicht sie in ein **abgeschlossenes Jahr**: nur Hinweis, speichern mit Grund, danach Jahresabschluss erneut ausführen (seit 1.21.1)
→ ⚠️ Seit 1.20.0 braucht auch eine rückwirkende **Erhöhung** der Wochenstunden oder des Tagesplans Grund + Haken, wenn das Konto sinkt
→ **Korrigieren:** Knopf an **jeder** Zeile des Verlaufs, ersetzt genau diese Zeile (Datum bleibt, alter Stand im Änderungsprotokoll). Hinweis „Bitte prüfen: Die Arbeitstage ändern sich hier …“ = Urlaubsanspruch wurde beim Wechsel der Arbeitstage nicht angepasst
→ **Löschen:** Papierkorb nur an der **jüngsten** Zeile des Verlaufs, rechnet zurück. Verkürzt es, Standard **„Ab … auf den vorherigen Stand zurücksetzen"** (Knopf „Zurücksetzen", neue Verlaufszeile) oder „Rückwirkend löschen mit Neuberechnung" (Grund + Begründung + Haken). Wurde inzwischen eine Änderung dazwischen angelegt, lehnt PraxisZeit die Rücksetzung ab: „Der vorherige Stand hat sich inzwischen geändert – bitte die Vorschau neu laden."
→ **Betriebsferien:** wird ein Schließtag durch die Änderung (oder ihr Löschen) zum Arbeitstag, bucht PraxisZeit ihn nach („Betriebsferien an Tagen mit neuem Soll nachgebucht: N Schließtage"; die Vorschau rechnet es mit; Tage mit Arbeitszeit und abgeschlossene Jahre ausgenommen)
→ MA sehen 30 Tage den Dashboard-Kasten **„Hinweis zu Ihrer Arbeitszeit"** + Profil „Meine Arbeitszeit"; Protokoll: „Neukappung (Arbeitszeit-Änderung)" je Eintrag + Sammelzeile je Änderung/Löschung
→ Berichte: Wert zu Zeitraumsbeginn + „ab TT.MM.JJJJ: …" (bei Blöcken „Mo 08:00–12:00 + 15:00–18:00 (Pause 30 Min) / …")
→ ⚠️ Arbeitstage-only-Änderung (gleiche Wochenstunden, andere Arbeitstage): Berichtstext nennt bei „Gleichmäßig" zwar die neue Arbeitstage-Zahl, die Wochenstundenzahl selbst bleibt aber gleich – das Tagessoll verschiebt sich trotzdem still; bei „Nach Tagen"/„Nach Arbeitsblöcken" ändert sich stattdessen der Urlaubsverbrauch – immer die Auswirkung prüfen, nicht nur die Wochenstundenzahl
→ **Arbeitszeiten im Team** (Menü): Blöcke aller MA je Wochentag + Besetzung je halbe Stunde, „Stand am" + Abteilungsfilter; Schieber **„Bearbeiten"** einschalten, Blöcke ziehen (15-Min.-Raster) → **„Änderung speichern…"** öffnet den Dialog **„Arbeitszeit & Wochenstunden"** – wirksam erst dort mit Stichtag „Gültig ab" (+ Vorschau) · Personen im Wechsel: Vermerk **„Woche k von N"**, nicht ziehbar („Im Wechsel – Blöcke nur im Dialog ändern."), der Dialog öffnet mit dem Wechsel

### Arbeitszeit im Wechsel (alle N Wochen)
Fester Rhythmus über 2–12 Wochen (z. B. Woche 1 vormittags, Woche 2 ganztags) in **einer** Änderung: **„Arbeitszeit anpassen…"** → Modus **„Nach Tagen"** oder **„Nach Arbeitsblöcken"** → Schalter **„Im Wechsel alle N Wochen"** → **„Wechsel alle … Wochen"** (2–12) + **„Woche 1 beginnt am"** (gezählt ab dem Montag dieser Woche, nie nach gerader/ungerader KW) → Reiter **„Woche 1"** … **„Woche N"** je eigene Tagesstunden bzw. Blöcke (**„Woche 1 in alle Wochen kopieren"**) → Übersicht **„Ø … h/Woche im Wechsel über N Wochen"**, Stunden je Woche, **„Nächste Wochen"**
- Soll, Krank-Gutschrift, Kappung und Urlaub nutzen an jedem Tag die Werte seiner **Zykluswoche**; bei planmäßiger Arbeit bleibt der Saldo jede Woche bei 0. Urlaubstag = 1 Tag in jeder Woche.
- **Urlaubsanspruch** ändert sich nicht von selbst: Vorschlag 30 × Ø Arbeitstage ÷ 5 per **„Vorschlag übernehmen (N)"**.
- **Beim Anlegen** gibt es keinen Wechsel → erst anlegen, dann „Arbeitszeit anpassen…".
- Altfenster (nur Kappung) gilt im Wechsel nach Tagen nicht weiter → **„Fenster entfernen"**. Blockwoche ganz ohne Blöcke = freie Woche: dort gestempelte Zeit zählt 0 h bis zur Anerkennung.
- Anzeige: Benutzerliste **„Ø 30,0 h (Wechsel 2 Wochen)"**; Berichte z. B. (PDF-Kurzform) „Ø 30,0 h im Wechsel über 2 Wochen ab 14.12.2026: Woche 1 34,0 h, Woche 2 26,0 h" – Bildschirm, Excel und ODS nennen je Woche Tagesplan bzw. Blöcke; MA sehen im Profil „Meine Arbeitszeit" alle Wochen, die laufende markiert.
- ⚠️ **Grenze:** nur für einen **festen** Rhythmus. Wird Woche für Woche frei anders verteilt als im Vertrag, stimmt die Krank-Gutschrift nicht (Vertrag 5 × 8 h, Plan Mo 10 h, Di–Fr 7,5 h, krank am Montag → Gutschrift 8 h statt 10 h, die Woche steht bei −2 h). Schichtpläne im Wechsel (#607) ändern das Soll nicht.

### Mitarbeiter deaktivieren (niemals löschen!)
Benutzerliste → Aktionsspalte → **„Deaktivieren"** (Person mit X); das **letzte aktive Admin-Konto** ist nicht deaktivierbar
→ Daten 2 Jahre aufbewahren (§16 ArbZG)

### DSGVO: Anonymisierung & endgültige Löschung (Art. 17)
**Reihenfolge:** Deaktivieren → **14-Tage-Sperrfrist** → Anonymisieren → endgültig löschen
- **Anonymisieren** (nach 14-Tage-Sperrfrist): entfernt persönliche Daten (Name/E-Mail/Lichtbild/2FA), **Zeiteinträge und Abwesenheiten bleiben** (§16 ArbZG); geleert werden die Notizen zu Abwesenheiten und Anträgen, Notizen an Zeiteinträgen bleiben als §16-Beleg
- **Endgültig löschen (Purge):** vollständige Löschung – erst möglich, wenn die jüngste Aufzeichnung **≥ 730 Tage** alt ist (sonst blockiert)
- **Verwaltungspersonen:** ihre Vorgänge (Einstellungen, Feiertage, Betriebsferien, Zugriffe auf Gesundheitsdaten) sperren die Löschung 730 Tage ab dem jüngsten Vorgang bzw. der Deaktivierung; wer selbst endgültig gelöscht oder das Kettenende neu gesetzt hat, ist **nie** endgültig löschbar → Anonymisieren genügt
- Anonymisierte Nutzer können erst **nach 730 Tagen** endgültig gelöscht werden; alles wird im Änderungsprotokoll vermerkt
- **Inaktive anzeigen** einblenden → System zeigt Sperrfrist + ob Anonymisierung/Löschung möglich

---

## Admin-Dashboard

| Spalte | Bedeutung |
|--------|-----------|
| **Soll/Ist** | Stunden des gewählten Monats |
| **Saldo** | Differenz in H:MM |
| **Überstd. kum.** | Stand des Überstundenkontos (alle Monate, einschließlich Übertrag) |
| **Urlaub (Tage)** | Genommene Urlaubstage; der Resturlaub mit Ampel steht in der Jahresübersicht darunter |
| **Krank (Tage)** | Kranktage im Monat – nur mit Haken „Krankheitstage anzeigen" (Art. 9 DSGVO, wird protokolliert) |

„—" bei Soll/Ist/Saldo = im Zeitraum ohne Stundenzählung (Zeiteinträge bleiben sichtbar); ebenso bei Überstunden in der Jahresübersicht.

**Jahresübersicht:** „Gesamt" = Summe aller Abwesenheitstage ohne Resturlaub, ohne den Haken „Krankheitstage anzeigen" auch ohne Krankheitstage. Tage außerhalb der Beschäftigung zählen nicht.

Klick auf Pfeil → Detailansicht des Mitarbeiters

**Monat ↔ Woche (#329):** Umschalter „Monat / Woche" oben → Wochenansicht zeigt die KW (z. B. „22.–28.06.2026 (KW 26)"), Pfeile blättern wochenweise. Auswahl bleibt pro Browser/Gerät gespeichert.
**Soll-Basis (#313):** Dropdown „Soll: bis heute / Monatsende (volle Woche)". „bis heute" (Standard) zählt Soll nur bis zum letzten abgeschlossenen Arbeitstag → kein Monatsanfangs-Minus. Nur Live-Anzeigen; Datei-Exporte bleiben voller Monat.

---

## Berichte & Exporte

| Bericht | Inhalt | Formate |
|---------|--------|---------|
| **Monatsreport** | Tägliche Einträge aller MA | Excel (.xlsx) + ODS (.ods) + PDF (.pdf) |
| **Jahresreport Classic** | 12 Monate kompakt (Excel: Monate als Spalten, ODS: eine Zeile je Monat); Saldo wie im Monatsbericht für den ganzen Monat | Excel (.xlsx) + ODS (.ods) |
| **Jahresreport Detailliert** | 365 Tage, ~5s | Excel (.xlsx) + ODS (.ods) |

**Exportieren:** Berichte → Typ & Zeitraum wählen → Format klicken (**PDF nur beim Monatsreport**)
**Krankheitsdaten:** Checkbox „Krankheitsdaten einschließen" (Art. 9 DSGVO) → nimmt Krank-Daten und das Kennzeichen „Nachtarbeitnehmer" auf, jeder solche Export wird protokolliert
**Ausgeblendete:** Checkbox „Ausgeblendete Mitarbeitende einbeziehen" → auch in der Benutzerliste ausgeblendete Personen (Ausgeschiedene mit Einträgen sind immer dabei)
**Aufbewahrungspflicht: 2 Jahre** (§16 ArbZG)
**Tagesspalten (Monatsreport und Jahresreport Detailliert, Excel/ODS):** hinten angehängt „Unterbrechung (Min)", „Zeiteinträge", – auch im PDF – „Nicht angerechnet (Min)" (Lücke + vor/nach den Blöcken abgeschnittene Zeit) und die tatsächlichen Stempel „Gestempelt (Von–Bis)", „Anwesenheit laut Stempel (Std)" (> 10 h hervorgehoben), „Pausenausnahme (§4 ArbZG)" (PDF: Spalte „Gestempelt (Anwesenheit)", Begründung in der Bemerkung); „Netto (Std)" ist die angerechnete Zeit; der Jahresreport Classic (nur Monatswerte, keine Tageszeilen) hat diese Spalten nicht

---

## Abwesenheitsanträge genehmigen

**Anträge** (Admin-Navigation, Seite: „Abwesenheitsanträge")

**Toggle oben:** Genehmigungspflicht ein-/ausschalten
- **Aus** (Standard): Mitarbeiter buchen Abwesenheiten direkt
- **Ein**: Urlaub, Fortbildung, Überstundenausgleich und Sonstiges landen als „Offen" zur Genehmigung; Krank und eigene Gründe werden direkt gebucht, ebenso alles, was Admins eintragen

**Arbeitstage** auf der Karte = was die Genehmigung kostet: nur Arbeitstage laut Tagesplan zum jeweiligen Datum (4-Tage-Woche, Mi frei: Mo–Fr = 4), ohne Wochenende/Feiertag/„frei"-Sondertag; Halbtag, „halber Feiertag" und verkürzter Tag je 0,5
**Genehmigen:** Grüner Button → Abwesenheiten werden automatisch eingetragen (nur an Arbeitstagen; Zeiteinträge an freien Tagen bleiben stehen). Karte zeigt **0** → Genehmigung nicht möglich (z. B. „0 Stunden geplant"), Antrag bleibt offen
**Ablehnen:** Roter Button → optionalen Ablehnungsgrund eingeben
**Danach melden Hinweise:** Betriebsferien-Tage wurden zu Überstundenausgleich, oder das Jahr ist schon abgeschlossen (→ Abschluss erneut erstellen). Der Resturlaub eines noch offenen Vorjahres zählt bei der Prüfung voraussichtlich mit.

**Stornieren:** Filter „Genehmigt" → Antrag → **„Urlaub stornieren"** (nur wenn Zeitraum noch nicht begonnen) → Abwesenheiten werden **automatisch entfernt** (Betriebsferientage im Zeitraum bleiben bzw. werden nachgebucht), Antrag wird „Zurückgezogen"

---

## Änderungsanträge prüfen

**Änderungsanträge** → Filter **„Offen"** (vorausgewählt)
- Alt vs. Neu vergleichen, Begründung lesen
- **Genehmigen** → Eintrag wird sofort geändert
- **Ablehnen** → optional Ablehnungsgrund eintragen
- **„Anrechnung beantragt"** (MA): **„Genehmigen und anerkennen"** (beantragte Zeiten – vorbelegt die Stempel – zählen ungekappt, dauerhaft) oder **„Ohne Anerkennen genehmigen"** (nur die beantragten Zeiten, an den Blöcken gekappt); bei anderen Anträgen zu Einträgen mit nicht angerechneter Zeit neben „Genehmigen" zusätzlich **„Genehmigen und anerkennen"**; Sammel-Genehmigung mit Anrechnungsanträgen fragt nach (**„Alle genehmigen"**)
- **Mehr als 10 h am Tag (§3):** Begründung steht an der Karte; fehlt sie, fragt „Genehmigen" danach. Sammel-Genehmigung lässt solche Anträge offen → einzeln genehmigen
- **Ablehnungsgrund** (Regel verletzt, zweite Person nötig …) bleibt an der Karte stehen
- **Eigener Antrag:** genehmigt ein anderer Admin; Ausnahme: einziger Admin oder Einstellungen → **„Eigene Anträge von Administratoren"**. Einfacher ohne Antrag: Zeiterfassung → **„Journal"** (eigene Einträge bis heute direkt ändern, ergänzen, löschen, anerkennen), eigener Urlaub unter „Abwesenheiten"

---

## Betriebsferien

**Abwesenheiten → Tab Betriebsferien → „Betriebsferien erstellen"**
- Bezeichnung + Von–Bis + **Verrechnung** → **„Betriebsferien erstellen & Urlaub eintragen"**
- → Alle MA **mit „Nimmt an Betriebsferien teil"** (Standard) erhalten automatisch Einträge an ihren **Arbeitstagen** – rollenunabhängig (auch Admins, die MA sind)
- **Nicht gebucht:** Wochenende, Feiertage, freie Wochentage (Teilzeit), Zeiträume mit 0 Wochenstunden (z. B. Elternzeit; ältere Einträge dort entfernt erneutes Speichern der Betriebsferien), „Frei"-Sondertage (24./31.12.), außerhalb des Beschäftigungszeitraums (Eintritt/Austritt), Tage mit vorhandener Abwesenheit – fällt sie später weg, wird der Schließtag nachgebucht (außer bei Arbeitszeit am Tag)
- **Verrechnung:** *Als Urlaub werten* (**Standard**, zieht 1 Urlaubstag je Tag, an einem Halbtags-Sondertag 24./31.12. nur 0,5, #394) **oder** *Bezahlte Freistellung* (kein Urlaubsabzug, saldoneutral)
- Nachträglich Berechtigte: Option setzen → beim Speichern werden **alle** Betriebsferien offener Jahre im Beschäftigungszeitraum nachgetragen, **auch vergangene** (ohne Ersten Arbeitstag nur laufende und künftige; kostet rückwirkend Urlaub; Tage mit Arbeitszeit/anderer Abwesenheit bleiben, abgeschlossene Jahre nur Hinweis)
- Option entfernt: Betriebsferien **ab morgen** fallen weg, heutige und vergangene bleiben (ebenso Jahre mit Jahresabschluss) (Formular sagt es vorher, Meldung nennt die Zahl, Sammelzeile im Änderungsprotokoll)
- Arbeitszeit-Änderung nimmt einem Schließtag das Soll → Schließtag entfällt („Betriebsferien an Tagen ohne Soll entfernt: N Schließtage“)
- Neue Person mit Eintritt in der Vergangenheit: auch vergangene Betriebsferien seit dem Eintritt werden beim Anlegen gebucht (abgeschlossene Jahre nur Hinweis)
- Löschen: Einträge werden bei allen MA automatisch entfernt
- **Abgeschlossenes Jahr:** ändert Anlegen/Speichern/Löschen dort Buchungen (z. B. Neu-Speichern entfernt 0-h-Altbestand) → Hinweis „Carryover … veraltet" → Übertrag unter *Jahresabschluss* prüfen/korrigieren (wird nicht automatisch neu berechnet)

**Länger als der Jahresurlaub (#314)** – Schalter *Einstellungen → Betriebsferien & Urlaub → „Überzählige Betriebsferien als Überstundenabbau"* (global, Standard **aus**):
- **AUS:** alles Urlaub → Überschuss = **Minus-Urlaub** (Pflichturlaub)
- **AN:** erst Urlaub, dann **Überstundenabbau** (Konto sinkt, darf ins Minus) → **nie** Minus-Urlaub
- Zuteilung **chronologisch nach Datum** (frühere Schließung zuerst, Überstunden-Tage auf die **letzte** Schließung) – unabhängig von der Eingabereihenfolge; privater Urlaub wird **zuerst** verbraucht
- Wirkt beim **Anlegen/erneuten Speichern** → bestehende Betriebsferien einmal öffnen + neu speichern
- **Privaturlaub geht vor (bei AN):** auch nach eingetragenen Betriebsferien bis zum Urlaubsbudget (Anspruch + Übertrag) buchbar; die letzten Schließtage werden dann Überstundenausgleich
- **Anspruch geändert** („Urlaub ergänzen", Übertrag, Jahresabschluss, Urlaubs-/Arbeitstage, Ein-/Austritt) → sofort neu aufgeteilt, Meldung „Betriebsferien neu aufgeteilt: …" (abgeschlossene Jahre nie)

**Feiertagsänderung** (eigener Feiertag, Bundesland – auch unverändert erneut gespeichert –, 24./31.12. „frei", verkürzte Tage) → Betriebsferien an diesen Tagen werden neu gebucht (entfernte Buchungen als Sammelzeile bei der handelnden Person: „… gelöscht — Feiertag geändert, wird neu gebucht" bzw. „… Sondertag oder verkürzter Tag geändert, wird neu gebucht"; neu gebuchte Tage erscheinen dort nicht); abgeschlossene Jahre nur Hinweis. Beim Start oder nachts nachgetragene Feiertage teilen nur die Betriebsferien neu auf.

---

## Einstellungen (Auswahl)

Jeder Bereich hat einen eigenen **Speichern**-Button.

| Bereich | Was |
|---------|-----|
| **Feiertage** | Bundesland wählen (ein Wechsel berechnet die gesetzlichen Feiertage **aller** Jahre neu, auch zurückliegender; abgeschlossenes Jahr betroffen → Hinweis auf veralteten Übertrag) + eigene Feiertage (reduzieren Soll, grau im Kalender; Anlegen/Verschieben/Löschen in einem abgeschlossenen Jahr → derselbe Hinweis). Feiertage legt PraxisZeit für **jedes Jahr mit Daten** an (beim Start und nachts); fehlen sie in einem abgeschlossenen Jahr → Bundesland **unverändert erneut speichern** („Speichern" ist immer aktiv). Fällt ein Feiertag mitten in einer Abwesenheit weg, nennt PraxisZeit Person + Datum (Tag ohne Buchung, volles Soll; nichts wird nachgebucht). Urlaub auf einem nachträglichen Feiertag kostet keinen Urlaubstag. |
| **Sondertage (24./31.12.)** | s. u. (#188) |
| **Urlaubsgenehmigung** | Genehmigungspflicht an/aus |
| **Resturlaub aus dem Vorjahr** | Frist, bis zu der PraxisZeit an offenen Vorjahresurlaub erinnert (Standard: keine; frühestens 31. März). Eigenes Datum je Person: „Resturlaub nehmen bis“. PraxisZeit **streicht keinen Urlaub** |
| **Pflicht-Pause-Ausnahme** | Ausnahme erlauben an/aus (Standard **an**, #499) + Genehmigungspflicht für §4-Ausnahmen (s. o.) |
| **Eigene Anträge von Administratoren** | „Administratoren dürfen eigene Anträge selbst genehmigen" an/aus (Standard **aus**); eigene Pflicht-Pause-Ausnahmen bleiben ausgenommen |
| **Soll-Arbeitszeit-Fenster** | Puffer (Min.) an jedem Rand der Arbeitszeit-Blöcke, Default 15; wirkt auf neue Einträge, jeder Eintrag behält seinen Puffer (s. o.) |
| **Onboarding / Willkommens-Tour** | Erst-Login-Tour für neue Nutzer an/aus (Standard **an**) |
| **Eigene Abwesenheitsgründe** | Bezeichnung + Farbe + Basis-Verhalten (#312) – s. u. |
| **Betriebsferien & Urlaub** | „Überzählige Betriebsferien als Überstundenabbau" (#314, Standard aus – s. Betriebsferien) |
| **Farben** | Farbe je An-/Abwesenheitstyp |

### Sondertage 24./31.12. (#188)

Heiligabend + Silvester sind **keine** gesetzlichen Feiertage → pro Tag getrennt einstellbar:

| Modus | Wirkung | Kalender |
|-------|---------|----------|
| **Arbeitstag** (Standard) | volles Tagessoll | normal |
| **Halbtag** | halbes Tagessoll | **amber/gelb** |
| **Frei** | Tagessoll 0 (wie Feiertag) | **grau** |
| **Verkürzt auf X Stunden** | Soll = kleinere Zahl aus Tagessoll und X (0,25–12 h, Standard 4); Urlaub 0,5 Tage | „verkürzter Tag (max. 4 h)" |

Bei „Frei" zusätzlich **Anrechnung:** Urlaub (vom Konto) oder Bezahlte Freistellung (kein Abzug). Wirkt auf Soll, Urlaubskonto und Kalender. Gilt für **alle** Jahre – betrifft eine Änderung ein abgeschlossenes Jahr → Hinweis auf veralteten Übertrag. Betroffene **Betriebsferien** bucht PraxisZeit beim Speichern automatisch neu (abgeschlossene Jahre: nur Hinweis).

**Verkürzte Tage** (Einstellungen → „Verkürzte Tage"): einzelne Tage wie Rosenmontag mit Bezeichnung + „Höchstens (Stunden)" (0,25–12, Schritt 0,25). Gleiche Regel; der 24./31.12. läuft nur über die Sondertage-Einstellung. Im Kalender: „verkürzter Tag (max. 4 h)".

### Eigene Abwesenheitsgründe (#312)

Frei benannte Gründe (z. B. „Schule" für Azubis) mit Farbe + **Basis-Verhalten** (nach Anlegen **fix**):

| Basis-Verhalten | Wirkung |
|-----------------|---------|
| **zählt als gearbeitet** | Stunden als Arbeitszeit gutgeschrieben (wie Fortbildung) |
| **bezahlt frei** | Tagessoll 0, **kein** Urlaubsabzug |
| **unbezahlt frei** | Tagessoll 0, **kein** Urlaubsabzug, aber **unbezahlt** (Lohn gekürzt) – z. B. Kind krank (§45 SGB V) |
| **Überstundenabbau** | Überstundenkonto sinkt um Tagessoll |

Erscheinen beim Buchen unter „Eigene Gründe". Im Team-Kalender für Kolleg:innen als **„abwesend"** maskiert (Datenschutz); nur Admins sehen die Bezeichnung. Deaktivierbar.

**Kind krank (#376):** Ein „unbezahlt frei"-Grund mit gesetztem **Kind-krank-Limit** zählt gegen den §45-SGB-V-Jahresanspruch (Default 15 Tage, pro MA überschreibbar). Überschreitung → **weiche Warnung** beim Buchen (nie blockierend). Verbrauch je MA in der **Benutzerübersicht**.
**Minijob/MiLoG (#377):** Opt-in „Arbeitszeitkonto (§2 Abs.2 MiLoG)" je MA → weiche Warnungen bei >50 % Monats-Plus + 12-Monats-Ausgleichsfrist (es zählt der Monat, in dem die Stunden entstanden sind, auch nach einem Jahresabschluss). Mindestlohn 13,90 €/h (2026), 14,60 €/h (2027).
**Feste Monatsarbeitszeit (#377 Baustein 2b):** zusätzliches Opt-in je MA (nur bei aktivem Arbeitszeitkonto **+** Stundenzählung, „Vereinbarte Monatsarbeitszeit" wird Pflicht) → Monats-Soll fix = vereinbarte Monatszeit (kalendertag-anteilig bei Ein-/Austritt) statt Tagessoll-Summe. Geplante Tagesstunden = reine Gutschrift-Basis: Feiertag/freier 24. oder 31.12./Urlaub/bez. Freistellung auf geplantem Tag → Ist-Gutschrift (Krank/Fortbildung laufen separat, keine Doppelgutschrift); unbezahlt (Sonstiges) → Soll-Minderung. Weiche Warnung bei Ist > vereinbart. Wochenansicht: Summe der Wochen = Monats-Soll. **Grenze:** ganze Fehlmonate bei deutlich unter der Monatszeit liegenden Tagesstunden gleicht die Automatik nur teilweise aus (Rest = manuelle Korrektur); einzelne Fehltage sind korrekt.

---

## ArbZG-Pflichten – Automatik bei Zeiterfassung

| Prüfung | Grenze | Verhalten | § |
|---------|--------|-----------|---|
| Tagesarbeitszeit Warnung | > 8h Netto | Warnung | §3 |
| Tagesarbeitszeit 10h | > 10h Netto | **Live-Ausstempeln: nur Warnung (keine Sperre)**; Eintragen/Bearbeiten/Genehmigen: nur mit **Begründung** (mind. 10 Zeichen), MA per Antrag | §3 |
| Pausenpflicht | > 6h → 30 Min. / > 9h → 45 Min. über **alle Einträge des Tages**; Lücken < 15 Min. sind keine Pause; **nie > 6 h am Stück** ohne Pause (§4 Satz 3) | **Sperre** an allen Schreibwegen – auch beim Ausstempeln (#499); dokumentierte Ausnahme mit Begründung möglich, sofern erlaubt (s. u.) | §4 |
| Nachtarbeitnehmer | > 8h täglich | Warnung | §6 |
| Sonn-/Feiertagsarbeit | Eintrag an So/Feiertag | Warnung; ohne Ausnahmegrund (§10) bittet PraxisZeit darum, mit Grund nur Feststellung, gespeichert wird immer | §9/§10 |
| Wochenstunden | > 48h | Warnung | §3 |
| Ruhezeitwarnung | < 11h zum Vortag bzw. zum nächsten Arbeitstag – beim Einstempeln, Eintragen, Bearbeiten (auch Verwaltung), Antrag stellen und genehmigen | Warnung (gespeichert wird trotzdem) | §5 |

> **§3-10h (R2):** Live-Ausstempeln über 10h wird **nicht gesperrt** (Zeit ist geleistet → §16-Doku-Pflicht), nur deutlich gewarnt; Begründung dort freiwillig, am selben Tag nachtragbar. Eintragen, Bearbeiten und Genehmigen gehen über 10h mit **Begründung** (ab 1.30.2). Sie **dokumentiert** die Überschreitung, sie macht sie nicht automatisch zulässig (§14 ArbZG: nur außergewöhnliche Fälle; Jugendliche, Schwangere, Stillende: engere Grenzen, die PraxisZeit nicht prüft).

> **Arbeitszeit-Blöcke (ab 1.20.0):** Die Prüfungen nach §3/§4 rechnen mit der **angerechneten** Zeit. Damit eine Kappung keinen Verstoß verdeckt, kommen zusätzlich Hinweise **„laut Stempel"** (nie blockierend): über die Lücke zwischen den Blöcken durchgestempelt ohne erfasste Pause (§4), Anwesenheit > 10 h am Tag bzw. > 48 h in der Woche (§3).

---

## Pflicht-Pause-Ausnahme (§4)

Pause nicht eingehalten? Statt Blockade → Eintrag mit **Pflicht-Begründung** möglich (im Änderungsprotokoll dokumentiert, Quelle „Pausen-Verzicht"). Verwaltung: Bearbeiten oder neuer Eintrag (**„Neuer Eintrag"** im Admin-Dashboard, **+** im Monatsjournal) fragt nach der Begründung (Ausnahme abgeschaltet → nur Hinweis).
**Einstellungen → „Pflicht-Pause-Ausnahme" → „Ausnahme ‚Pflicht-Pause war nicht möglich' erlauben"** (#499):
- **An** (Standard): Begründung wird angeboten (Ausstempeln, Zeiterfassung, Anträge, Admin-Korrektur)
- **Aus**: kein Begründungsfeld mehr; der Server lehnt Ausnahmen ab (auch von Admins) – ein Tag über 6/9 h lässt sich nur mit eingetragener Pause speichern. Offene Ausnahme-Anträge gelten dann als Anträge ohne Ausnahme: Genehmigen klappt nur, wenn die Pause des Tages jetzt reicht (sonst ablehnen → mit Pause neu stellen). Bestehende Ausnahmen bleiben.

Begründung: **mindestens 10 Zeichen** (überall).

**„Genehmigung erforderlich"** (nur bei erlaubter Ausnahme; gilt für Ausnahmen, die MA in der Zeiterfassung beim Anlegen/Bearbeiten **und beim Ausstempeln** begründen):
- **Aus** (Standard): Eintrag sofort wirksam, Abweichung als Warnung
- **Ein**: Ausnahme erst nach Admin-Genehmigung wirksam
- **Ausstempeln:** Eintrag wird sofort mit der echten Ausstempelzeit geschlossen (§16), die Ausnahme ist nur **beantragt** (Änderungsantrag mit unveränderten Zeiten) – genehmigen → Ausnahme am Eintrag, ablehnen → Eintrag bleibt ohne Ausnahme. Keine Ausnahme beim Ausstempeln gewünscht → Ausnahme ganz abschalten.
- **Nur Notiz geändert** (Datum, Zeiten, Pause gleich): keine neue Ausnahme – sofort gespeichert, dokumentierte Begründung bleibt (auch bei Genehmigungspflicht/abgeschalteter Ausnahme)
> **4-Augen:** Eigene Pflicht-Pause-Ausnahme **nie selbst genehmigen** – muss ein anderer Admin prüfen, auch wenn eigene Anträge sonst selbst genehmigt werden dürfen.

**XLS-Import** (Import → Person → .xls → „Datei analysieren" → Vorschau → „Import bestätigen"): höchstens **1000 Zeiteinträge** je Datei (sonst kleinere Zeiträume exportieren), 5 MB. Leere/ungültige Zelle oder Datum außerhalb 01.01.1900–31.12.2100 → Meldung „Zeile N: …", die Datei wird nicht übernommen. Automatikpause je Tag: die kleinste Pause, mit der der Tag die Pausenprüfung besteht (z. B. 08:00–17:15 → 30 Min.); ein Block > 6 h am Stück bekommt zuerst 15 Min., den Rest der Tagespause ergänzt der Import; lässt sich die Pause mit den Zeilen der Datei nicht abziehen → Tag übersprungen („Bitte den Tag von Hand erfassen").

**Überschneidungen** (gleiche Person, gleicher Tag, gestempelte Zeiten) sind an allen Erfassungswegen gesperrt (Hinweis nennt den Eintrag; XLS-Import überspringt die Zeile, Ausstempeln meldet nur). **Ende in der Zukunft** (heute) und Pause ≥ Eintragslänge: gesperrt. **XLS-Import:** Tag über 10 h wird übersprungen (§3) → von Hand mit Begründung eintragen. **Keine Dienste über Mitternacht** (Erfassung und Prüfung je Kalendertag).

---

## Überstundenausgleich

**Abwesenheit → Typ „Überstundenausgleich"**
- Soll bleibt erhalten, Ist = 0h → Konto sinkt um Tagessoll
- Kein Budget-Check — Kontostand manuell prüfen!

---

## Abwesenheits-Änderungsanträge

- MA wählen im Journal in der Zeile eines vergangenen Tages über **+** die Art: Arbeit, Krank, Fortbildung, ÜSt-Ausgleich, Sonstiges oder einen eigenen Grund → Änderungsantrag. **Urlaub** für vergangene Tage trägt die Verwaltung ein
- Krankmeldung per Antrag **möglich** (nur vergangene Tage) — Genehmigung **ersetzt die Zeiteinträge des Tages**
- Genehmigung → Abwesenheit wird automatisch erstellt
- DSGVO: Kranktage im Kalender für Nicht-Admins als „abwesend" maskiert

---

## ArbZG-Compliance-Berichte (regelmäßig prüfen!)

**Berichte** → nach unten scrollen → ArbZG-Berichte

| Bericht | Inhalt | Handlungsbedarf bei |
|---------|--------|-------------------|
| **§5 Ruhezeitverstöße** | Fälle < 11h Ruhezeit | Sofort! Ursachen beseitigen |
| **§6 Nachtarbeit** | MA mit ≥ 48 Nachtarbeitstagen/Jahr; Monats-Ø je Werktag für Nachtarbeitnehmer | Arbeitsmed. Untersuchung anbieten; Monats-Ø > 8 h |
| **§11 Sonntagsarbeit** | Sonntage pro MA (Ziel: max. 37/Jahr) | Dienstplanung anpassen |
| **§11 Ersatzruhetag** | Verstöße mit Datum, laufende Fristen; nur ein sonst gearbeiteter, freier Tag zählt (kein ohnehin freier Samstag), je Einsatz ein Ruhetag, auch über den Jahreswechsel | Ausgleich: Sonntag 2 Wo / Feiertag 8 Wo (Einsatztag zählt mit), als „Sonstiges" eintragen |
| **§3 24-Wochen-Durchschnitt** | Ø je Werktag (Mo–Sa ohne Feiertage und ohne ganze Tage Urlaub/Krankheit/Fortbildung/Sonstiges/Freistellung; halber Abwesenheitstag = halber Werktag, Abwesenheitstag mit Arbeit mindestens gearbeitete Zeit ÷ 8 h; gilt auch für den Monats-Ø bei §6) | Ø > 8 h |
| **§3/§4 Höchstarbeitszeit und Pausenausnahmen** | Tage > 10 h mit Begründung („davon ohne Begründung: N"), Wochen > 48 h (laut Stempel), Pausenausnahmen mit Begründung, Tage mit zu kurzer Pause oder mehr als 6 h am Stück ohne Pause (Spalte „Am Stück > 6 h") ohne anerkannte Ausnahme | Ursachen klären, dokumentieren |

Ausgeschiedene mit Einträgen im Zeitraum erscheinen immer, Ausgeblendete nur mit „Ausgeblendete Mitarbeitende einbeziehen".

---

## Lizenz

- **Beta:** Die Lizenzprüfung ist derzeit **deaktiviert** – PraxisZeit läuft ohne `license.key` mit vollem Funktionsumfang. Es ist **kein** Lizenzierungs-Schritt nötig.
- Ein Lizenzmodell wird zu einem späteren Zeitpunkt eingeführt; Sie werden rechtzeitig informiert.

---

## Audit-Log & Monitoring

**Änderungsprotokoll:** Änderungen an Einträgen, Abwesenheiten, Überträgen, Jahresabschluss, Einstellungen und Feiertagen → Betriebsprüfungsnachweis · tatsächliche Stempel neben der angerechneten Zeit („gestempelt 06:00 - 18:00") · Arbeitszeit-Änderungen: „Neukappung (Arbeitszeit-Änderung)" je Eintrag + Sammelzeile · Anerkennungen: „Anrechnung anerkannt" · mehr als 10 h: „Mehr als 10 Stunden begründet" · Karte „Prüfung des Änderungsprotokolls": nächtliche Prüfung + „Jetzt prüfen" (Abweichung → Konto-Vorgänge + Fehler-Monitoring)
**Fehler-Monitoring:** Technische Fehler → bei wiederkehrenden Fehlern IT kontaktieren oder GitHub Issue öffnen

---

## Wichtige Limits

| Regel | Wert | § |
|-------|------|---|
| Tagesarbeitszeit max. | **10 Stunden** (darüber nur mit Begründung) | §3 |
| Ruhezeit min. | **11 Stunden** | §5 |
| Freie Sonntage min. | **15 pro Jahr** | §11 |
| Ersatzruhetag (Sonntag) | **2 Wochen** einschließlich Einsatztag | §11 |
| Ersatzruhetag (Feiertag) | **8 Wochen** einschließlich Einsatztag | §11 |
| Aufbewahrungspflicht | **2 Jahre** | §16 |

---

## Jahresabschluss

| Aktion | Button | Beschreibung |
|--------|--------|--------------|
| **Erstellen** | 🟠 Jahresabschluss | Berechnet Überstunden-Saldo + Resturlaub aller aktiven MA und übernimmt sie ins Folgejahr. Jahr im Dialog wählen (nichts vorgewählt); Jahre **der Reihe nach** abschließen, vorher **Urlaub vor dem Start** nachtragen – der Dialog warnt bei beidem. Ein neuer Abschluss desselben Jahres ersetzt den alten vollständig. Vorher fehlende Enden nachtragen: Ein Zeiteintrag ohne Ende zählt mit 0 Stunden (der Dialog nennt Person und Datum) |
| **Löschen** | 🔴 Abschluss … löschen (nennt das Jahr) | Entfernt die vom Abschluss erzeugten Übernahmen fürs Folgejahr unwiderruflich (von Hand eingetragene bzw. korrigierte bleiben) |
| **Stunden auszahlen** | Benutzerverwaltung → Symbol Geldschein „Stunden auszahlen“ → Monat, Stunden, Grund | Senkt nur das Überstundenkonto; Ist, Soll und Monatssaldo bleiben. Monat vor einem Übertrag (abgeschlossenes Jahr): Abschluss danach erneut ausführen. Minijob: höchstens zwei Überschreitungsmonate innerhalb von zwölf Monaten, mit der Lohnabrechnung klären. |
| **Übertrag einer Person löschen** | Benutzerverwaltung → Vorjahresübernahme → „Übertrag ‹Jahr› löschen“ | Nur von Hand eingetragene Überträge (von vor 1.12.3: erst einmal speichern), mit Rückfrage; danach rechnet das Jahr wie ohne Übertrag. Eine eingetragene 0 ist ein **Startpunkt** des Überstundenkontos zum 01.01. |

**Wo:** Admin-Dashboard → Jahresübersicht → „Jahresabschluss“, Jahr im Dialog wählen (Löschen: Jahr in der Jahresübersicht wählen → „Abschluss löschen“)
**Achtung:** Löschen betrifft **alle** Mitarbeiter und kann nicht rückgängig gemacht werden. Bestätigungsdialog lesen!
**Änderungen in einem abgeschlossenen Jahr** (Zeiteinträge anlegen/ändern/löschen – auch per Antrag, Import, Anerkennen –, Feiertage, Sondertage, Betriebsferien, Urlaubsstorno, genehmigte Urlaubs- und Änderungsanträge, erster/letzter Arbeitstag): nur Hinweis „Jahresabschluss … bereits erfolgt — Carryover … ist nun veraltet, bitte Jahresabschluss erneut ausführen.", nie automatische Neuberechnung → Übertrag prüfen bzw. Abschluss erneut ausführen. Der Übertrag bleibt bis dahin stehen; die Auswertungen des alten Jahres rechnen mit den geänderten Daten.

---

## Notfall-Checkliste Monatsabschluss

- [ ] Alle Korrekturanträge geprüft und entschieden
- [ ] Monatsreport exportiert und gesichert
- [ ] §5 Ruhezeitbericht geprüft (Verstöße dokumentieren)
- [ ] §11 Ersatzruhetage nachgeführt
- [ ] Offene Urlaubstage geprüft (Ampel-System im Admin-Dashboard)

---

## Notfall-Kontakte

**IT-Support:** ____________________________

**Arbeitsrechtliche Fragen:** ____________________________

---

## Schichtplanung (optional)

- **Aus per Default.** Aktivieren: **Einstellungen → Schichtplanung → Speichern**.
- **Stammdaten:** Standorte (optional) + Arbeitsplätze (mit Farbe) anlegen.
- **Plan:** beliebig viele Wochenpläne; Slots per Drag & Drop / Klick, Mitarbeitende auf Slot ziehen, Mindestbesetzung optional.
- **Aktiv schalten** → für alle sichtbar (mehrere Pläne gleichzeitig aktiv möglich).
- **Freigabe:** Plan-Einstellungen → „Für Mitarbeitende sichtbar" macht einen Plan unabhängig vom Datums-Fenster sichtbar – auch bevor er gilt **und nach dessen Ablauf** (Kopie erbt das nicht). **Falle:** befristeter Plan abgelaufen, Schalter vergessen zurückzusetzen → bleibt für MA sichtbar (als „Nicht mehr gültig" markiert). Freigegebene Pläne erkennbar am **Augen-Symbol** in der Planliste / Abzeichen „Sichtbar" im Plan-Kopf. **Hinweis** je Slot (optional, 500 Zeichen, sichtbar als »-Text). **PDF**-Knopf druckt Arbeitsplatz×Wochentag im Querformat – auch MA können ihren sichtbaren Plan drucken; gilt der gedruckte Plan gerade nicht, trägt der Ausdruck den Vermerk „Vorschau — gilt derzeit nicht" bzw. „Nicht mehr gültig". Einheitlicher Standort → Kopfzeile; unterschiedliche/teils fehlende Standorte → je Arbeitsplatzname, z. B. „Tresen (Hauptstelle)". **Praxisname** in der Kopfzeile = `[practice] name` in `config/praxiszeit.conf` (nativ) bzw. `PRACTICE_NAME` in `.env` (Docker); gilt nach Neustart des Dienstes (Docker: `docker compose up -d`), Vorgabe „Praxis".
- **Einweisungen:** Matrix MA × Arbeitsplätze; nicht eingewiesene Zuweisung → weiche Warnung (blockiert nicht). MA sehen ihre Einweisungen im Profil.
- **KW-/Jahresplanung (#305 M2):** pro Plan optionales Aktiv-Datums-Fenster („von/bis") + Jahres-Zeitstrahl. **Automatisch füllen** verteilt eingewiesene, verfügbare MA greedy auf die Slots (Zielwoche, ausgewogen nach Auslastung/Überstunden) → Entwurf, aktiviert den Plan **nicht**.
- **Im Wechsel (#607):** Plan-Einstellungen → **Wiederholung** „jede Woche" oder „im Wechsel" (alle 2–12 Wochen, „dieser Plan ist Woche k", Stichtag = Montag seiner Woche, Vorschau der nächsten KW). Wochenwechsel zweier Besetzungen: zwei aktive Pläne, gleicher Stichtag, Woche 1 bzw. 2 von 2 – gezählt ab dem Stichtag, nicht nach gerader/ungerader KW. In seiner freien Woche liefert der Plan keine „Einteilung heute" und blockiert beim automatischen Füllen eines anderen Plans niemanden; „Duplizieren" übernimmt den Rhythmus. Ändert das Soll nicht – festen Rhythmus der Vertragsarbeitszeit über „Arbeitszeit anpassen…" → „Im Wechsel alle N Wochen".
- **Woche/Tag-Umschalter** (#321); im Slot-Dialog **„Auf Wochentage kopieren"** → Schicht (Arbeitsplatz, Zeit, Mindestbesetzung, Zuweisungen **und Hinweis**) auf weitere Tage (#322).
- **Auslastung (#330):** unter jedem Namen „zugewiesene Std / Wochenarbeitszeit" (z. B. „15,25 / 17 h") – grün ±30 Min, gelb ±1 Std, sonst rot.
- Reines Planungswerkzeug – **keine** Wirkung auf Zeiterfassung/ArbZG/Urlaub/Überstunden. Details: `docs/SCHICHTPLANUNG.md`.

---

## Problem melden

- **Hilfe → „Fehler melden / Feedback"** öffnet **„Problem melden"** („Fehler" / „Feedback"); zusätzlich für Admins: Knopf **„An Entwickler schicken"** an roten Serverfehler-Meldungen und je Eintrag im **Fehler-Monitoring**.
- **„Protokollauszug anhängen (bereinigt)"** (voreingestellt): letzte Fehler-Monitoring-Einträge, nativ zusätzlich Server-Protokoll. Unkenntlich gemacht: Namen in Protokollzeilen, Notizen und Begründungen aus Zeiteinträgen, E-Mail- und IP-Adressen, Kennwörter und Schlüssel.
- **„Vorschau"** = genau das, was gesendet wird. Ohne Internet oder bei „Senden fehlgeschlagen – als Datei speichern?" → **„Als Datei speichern"**, Datei an den Support.
- Windows-Einrichtungs-Assistent: bei Fehlschlag **„An Entwickler schicken"** (nur mit eingebautem Meldeschlüssel) / **„Als Datei speichern"** auf der letzten Seite; ohne Schlüssel Hinweis auf projekt@phash.de.
- **Firewall ausgehend:** `report.mr-development.de:443`, ersatzweise `praxiszeit.mr-development.de:443`; für Updates `updates.mr-development.de:443`. Meldeschlüssel: `[feedback] report_key` (nativ) bzw. `FEEDBACK_REPORT_KEY` (Docker); leer = bisheriger Meldeweg.

---

*PraxisZeit · ArbZG-Volltext: [gesetze-im-internet.de/arbzg](https://www.gesetze-im-internet.de/arbzg/BJNR117100994.html)*
