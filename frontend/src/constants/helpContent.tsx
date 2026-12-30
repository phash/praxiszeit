import type { ReactNode } from 'react';
import { matchPath } from 'react-router-dom';
import type { HandbookId } from '../handbuch/types';

interface HelpEntry {
  title: string;
  /** Kapitel oder Aufgabe im Handbuch. Seiten, die auch Praxisleitungen nutzen, verlinken das Mitarbeitenden-Handbuch (beide Rollen dürfen es öffnen). */
  handbook?: { book: HandbookId; anchor: string };
  content: ReactNode;
}

export const helpContent: Record<string, HelpEntry> = {
  '/': {
    handbook: { book: 'mitarbeitende', anchor: 'dashboard-ueberblick' },
    title: 'Dashboard',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Übersicht der Karten</h3>
          <ul className="space-y-2 text-sm text-gray-600">
            <li><span className="font-medium text-gray-700">Monatssaldo:</span> Ist minus Soll im laufenden Monat – das Soll zählt bis zum letzten abgeschlossenen Arbeitstag (heute, sobald Sie ausgestempelt haben). Grün = Mehrarbeit, Rot = Minusstunden.</li>
            <li><span className="font-medium text-gray-700">Überstundenkonto:</span> Kumulierter Saldo; darunter, falls geplant, der voraussichtliche Stand zum Jahresende nach bereits eingetragenem Freizeitausgleich.</li>
            <li><span className="font-medium text-gray-700">Urlaubskonto:</span> Resturlaub, Budget und genommene Tage im laufenden Jahr; dazu offene Tage aus dem Vorjahr und, falls Ihre Praxis eine Frist gesetzt hat, bis wann Sie sie nehmen sollen.</li>
            <li><span className="font-medium text-gray-700">Urlaubscountdown:</span> Tage bis zum nächsten Urlaub oder zur nächsten Praxisschließung; während des Urlaubs „Dein Urlaub läuft!“.</li>
          </ul>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Monats- und Wochenübersicht</h3>
          <p className="text-sm text-gray-600">Tabelle mit Soll, Ist, Saldo und Überstunden kumuliert. Der Umschalter „Monat"/„Woche" zeigt statt der Monate die letzten 8 Kalenderwochen. „Details anzeigen" öffnet Jahresübersicht und Team-Kalender.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Buchung fehlt</h3>
          <p className="text-sm text-gray-600">Ist ein Eintrag eines Vortags noch offen oder fehlt an einem vergangenen Arbeitstag des laufenden Monats jeder Eintrag (und keine Abwesenheit ist eingetragen), steht oben auf der Seite – am Computer wie auf dem Smartphone – der rote Kasten „Buchung fehlt" mit dem Link „Zur Zeiterfassung →".</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Auf dem Smartphone</h3>
          <p className="text-sm text-gray-600">Die Stempelkarte zeigt „x von y h heute" (zählt bei laufendem Eintrag minütlich mit); weiter unten steht die Karte „Letzte Einträge" mit Ihren fünf neuesten Einträgen – auch aus dem Vormonat.</p>
        </section>
      </div>
    ),
  },

  '/time-tracking': {
    handbook: { book: 'mitarbeitende', anchor: 'zeiterfassung-stempeln-eintraege' },
    title: 'Zeiterfassung',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Tabs</h3>
          <ul className="space-y-1 text-sm text-gray-600">
            <li><span className="font-medium">Einträge</span> – Monatliche Zeittabelle, neue Einträge</li>
            <li><span className="font-medium">Journal</span> – Tagesübersicht des Monats; „Herunterladen:“ PDF, Excel oder ODS speichert den Monat als Datei</li>
            <li><span className="font-medium">Anträge</span> – Korrekturanträge stellen &amp; verfolgen</li>
          </ul>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Eintrag erstellen</h3>
          <ol className="space-y-1 text-sm text-gray-600 list-decimal list-inside">
            <li>Klicken Sie auf <span className="font-medium">„+ Neuer Eintrag"</span> (Mitarbeitende: nur für heute; einen vergangenen Tag beantragen Sie über <span className="font-medium">„Antrag"</span>)</li>
            <li>„Von" und „Bis" eintragen (sind Arbeitszeit-Blöcke für Sie hinterlegt, sind die Felder daraus vorbelegt)</li>
            <li>Pause in Minuten eingeben – Pflicht bei mehr als 6 Stunden (siehe unten); eine Lücke zwischen Ihren Arbeitszeit-Blöcken zählt als Pause. Fehlt die Pflichtpause, lässt sich der Eintrag nicht speichern: Pause ergänzen oder, wenn Ihre Praxis es erlaubt, „Pflicht-Pause war nicht möglich" ankreuzen und begründen</li>
            <li>Optional: Notiz hinzufügen</li>
            <li>Auf <span className="font-medium">„Speichern"</span> klicken</li>
          </ol>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">ArbZG-Pflichtpausen (§4)</h3>
          <div className="text-sm bg-amber-50 border border-amber-200 rounded-lg p-3 space-y-1">
            <p className="text-amber-800">⚠️ <span className="font-medium">Über 6 bis 9 Stunden Arbeit</span> → mind. 30 Min. Pause</p>
            <p className="text-amber-800">⚠️ <span className="font-medium">Über 9 Stunden Arbeit</span> → mind. 45 Min. Pause</p>
            <p className="text-amber-800">⚠️ <span className="font-medium">Nie mehr als 6 Stunden am Stück</span> ohne Pause von mind. 15 Min.</p>
            <p className="text-amber-800">Begründung „Pflicht-Pause war nicht möglich": mindestens 10 Zeichen</p>
          </div>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Keine Überschneidungen</h3>
          <p className="text-sm text-gray-600">Einträge eines Tages dürfen sich nicht überschneiden (Stempelzeiten, ein laufender Eintrag bis jetzt) – der Hinweis nennt den vorhandenen Eintrag. Aneinanderstoßend (12:00 Ende, 12:00 Beginn) ist erlaubt. Das Ende darf nicht in der Zukunft liegen. Keine Dienste über Mitternacht (ein Eintrag endet spätestens 23:59).</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Tagesgrenze (§3 ArbZG)</h3>
          <div className="text-sm space-y-1">
            <p className="text-gray-600">🟡 <span className="font-medium">Warnung</span> über 8 Std. Nettoarbeitszeit</p>
            <p className="text-gray-600">🔴 <span className="font-medium">Über 10 Std.</span> Nettoarbeitszeit: Eintragen nur mit Begründung (mindestens 10 Zeichen), daraus wird ein Antrag an die Verwaltung; Ausstempeln geht, mit Warnung</p>
          </div>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Ruhezeit (§5 ArbZG)</h3>
          <p className="text-sm text-gray-600">Weniger als 11 Stunden zwischen Arbeitsende und nächstem Arbeitsbeginn ergeben eine Warnung (z. B. „Nur 10:30 h Ruhezeit seit dem Arbeitsende am …"): beim Einstempeln, Eintragen, Bearbeiten (nur wenn sich Datum oder Zeiten ändern) und beim Antrag, zum Vortag und zum nächsten Arbeitstag. Gespeichert wird trotzdem.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Sonn- und Feiertage</h3>
          <p className="text-sm text-gray-600">An Sonn- und Feiertagen fragen Formular, Antrag und Stempelkarte (beim Ausstempeln) nach dem Ausnahmegrund, z. B. „Notdienst". Nach dem Speichern eines Eintrags bzw. dem Ausstempeln erscheint „Sonntagsarbeit eingetragen (§9 ArbZG)" bzw. „Feiertagsarbeit eingetragen (§9 ArbZG)"; fehlt der Grund, bittet der Hinweis darum (§10 ArbZG).</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Nicht angerechnete Zeit</h3>
          <p className="text-sm text-gray-600">Zeit vor, nach oder zwischen Ihren Arbeitszeit-Blöcken steht unter dem Eintrag als „nicht angerechnet". Haben Sie dort gearbeitet: am Eintrag <span className="font-medium">„Anrechnung beantragen"</span> (für heute erst nach Arbeitsende).</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Datum ändern</h3>
          <p className="text-sm text-gray-600">Für Mitarbeitende ist beim Bearbeiten das Datum gesperrt. Gehört die Zeit zu einem anderen Tag: Eintrag löschen und über <span className="font-medium">„Antrag"</span> einen Änderungsantrag für diesen Tag stellen. Admins ändern das Datum direkt. Ihre eigenen vergangenen Tage bearbeiten sie ohne Antrag, auch im Tab „Journal".</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Monat wählen</h3>
          <p className="text-sm text-gray-600">Die Liste zeigt einen Monat (unten mit der Summe der Netto-Stunden). Mit „Vorheriger Monat" bzw. „Nächster Monat" (Pfeile &larr; &rarr;) blättern, „Heute" springt zum laufenden Monat zurück. Auf dem Smartphone zeigt eine Wochenleiste Punkte für Tage mit Eintrag – ein Tipp springt zum Eintrag.</p>
        </section>
      </div>
    ),
  },

  '/absences': {
    handbook: { book: 'mitarbeitende', anchor: 'urlaub-und-abwesenheit' },
    title: 'Abwesenheiten',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Urlaub planen</h3>
          <p className="text-sm text-gray-600">
            Die Karte <span className="font-medium">„Urlaub"</span> über dem Kalender zeigt für das angezeigte Jahr Anspruch, gebuchten Urlaub (davon Betriebsferien), offene Anträge und was <span className="font-medium">noch verplanbar</span> ist. Mit „Jahr" ins nächste Jahr blättern, um dort zu planen. Der Rest des alten Jahres zählt dort schon mit („voraussichtlich aus …"), bevor die Praxis das Jahr abgeschlossen hat.
          </p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Abwesenheit eintragen</h3>
          <ol className="space-y-1 text-sm text-gray-600 list-decimal list-inside">
            <li>Auf <span className="font-medium">„Abwesenheit eintragen"</span> klicken</li>
            <li>Typ wählen: Urlaub / Krank / Fortbildung / Überstundenausgleich / Sonstiges – oder einen der „Eigene Gründe" Ihrer Praxis</li>
            <li>Einzeltag: nur Datum (optional „Halber Tag", zählt 0,5 Tag); Zeitraum: „Zeitraum (mehrere Tage)" aktivieren + „Bis"</li>
            <li>Optional: Notiz</li>
            <li>„Speichern" – muss die Praxis zustimmen: „Weiter", Auswirkung prüfen, „Antrag absenden"</li>
          </ol>
          <p className="text-sm text-gray-600 mt-2">Vergangene Tage nur per Antrag: Zeiterfassung → Journal, über das „+" (Eintrag anlegen) in der Zeile des Tages. Dort wählen Sie die Art: Arbeit, Krank, Fortbildung, ÜSt-Ausgleich, Sonstiges oder einen eigenen Grund. Urlaub für vergangene Tage trägt die Verwaltung ein.</p>
          <p className="text-sm text-gray-600 mt-2">Haben Sie an einem der Tage schon gestempelt (z. B. heute), ersetzt die Abwesenheit diese Zeiteinträge; ist ein Eintrag des Tages von der Verwaltung anerkannt, trägt die Verwaltung die Abwesenheit ein. Für einen Tag mit Arbeit und Abwesenheit (z. B. vormittags gearbeitet, dann krank) trägt die Verwaltung den Rest des Tages ein.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Abwesenheitstypen</h3>
          <ul className="space-y-1 text-sm text-gray-600">
            <li>🔵 <span className="font-medium">Urlaub</span> – zieht vom Urlaubskonto ab (ein Tag, der nachträglich Feiertag wird, kostet keinen Urlaubstag mehr)</li>
            <li>🔴 <span className="font-medium">Krank</span> – keine Urlaubswirkung</li>
            <li>🟠 <span className="font-medium">Fortbildung (außer Haus)</span> – gilt als Arbeitszeit</li>
            <li>🟣 <span className="font-medium">Überstundenausgleich</span> – Abbau von Überstunden</li>
            <li>⚫ <span className="font-medium">Sonstiges</span> – freie Verwendung</li>
          </ul>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Antrag statt Eintrag</h3>
          <p className="text-sm text-gray-600">Verlangt Ihre Praxis eine Genehmigung, werden Urlaub, Fortbildung, Überstundenausgleich und Sonstiges zu Anträgen; Krank und eigene Gründe werden direkt eingetragen. Stand, Bearbeiten und Zurückziehen finden Sie im Reiter „Meine Anträge".</p>
          <p className="text-sm text-gray-600 mt-2">Nach „Weiter" zeigt „Prüfen und absenden", was der Antrag an Urlaub und Überstundenkonto ändert und ob er so genehmigt werden kann. „Zurück" behält Ihre Eingaben. Gerechnet wird mit dem Stand jetzt; die Verwaltung prüft erneut.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Eintrag löschen</h3>
          <p className="text-sm text-gray-600">Unten in der Liste „Meine Abwesenheiten" auf „Löschen" klicken (Smartphone: Papierkorb-Symbol). Vergangene Tage: „Löschung beantragen" (Lösch-Antrag mit Begründung, entscheidet die Verwaltung); Einträge der Verwaltung ändert die Verwaltung.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Zeiträume</h3>
          <p className="text-sm text-gray-600">Bei Zeiträumen werden Wochenenden, Feiertage und Ihre freien Tage laut Arbeitsplan automatisch ausgeschlossen. Nur Ihre Arbeitstage werden eingetragen – an freien Tagen erfasste Arbeitszeit bleibt stehen.</p>
        </section>
      </div>
    ),
  },

  '/shift-planning': {
    handbook: { book: 'mitarbeitende', anchor: 'schichtplan' },
    title: 'Schichtplan',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Was Sie hier sehen</h3>
          <p className="text-sm text-gray-600">Jeder Plan, der heute gilt, steht als eigenes Wochenraster untereinander. Ein „»" im Raster ist ein Hinweis zur Einteilung.</p>
          <p className="text-sm text-gray-600 mt-2">Freigegebene Pläne, die noch nicht gelten, können Sie als Vorschau ansehen.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Pläne im Wechsel</h3>
          <p className="text-sm text-gray-600">Steht am Plan „Im Wechsel: Woche 1 von 2", gilt er nur in dieser Woche des Wechsels. In den anderen Wochen bleibt er sichtbar, mit dem Hinweis „Diese Woche gilt dieser Plan nicht".</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Drucken</h3>
          <p className="text-sm text-gray-600">Der Knopf „PDF" lädt den Plan als Aushang herunter.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Ihre Einteilung heute</h3>
          <p className="text-sm text-gray-600">Das Dashboard zeigt sie in der Karte „Deine Einteilung heute". Der Schichtplan ist reine Planung und ändert weder Ihre Arbeitszeiten noch Ihr Überstundenkonto.</p>
        </section>
      </div>
    ),
  },

  '/profile': {
    handbook: { book: 'mitarbeitende', anchor: 'profil-passwort-2fa' },
    title: 'Profil',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Passwort ändern</h3>
          <ol className="space-y-1 text-sm text-gray-600 list-decimal list-inside">
            <li>Bei „Passwort ändern" auf <span className="font-medium">„Ändern"</span> klicken</li>
            <li>„Aktuelles Passwort" eingeben</li>
            <li>Neues Passwort wählen und bestätigen</li>
            <li>Auf <span className="font-medium">„Speichern"</span> klicken</li>
          </ol>
          <div className="mt-2 text-xs bg-blue-50 border border-blue-200 rounded-sm p-2 text-blue-700">
            Anforderungen: mind. 10 Zeichen (höchstens 128), Groß- + Kleinbuchstabe, mindestens eine Ziffer. Abgelehnt werden gängige Passwörter (z. B. „Sommer2026!") und Passwörter mit Ihrem Namen, Benutzernamen, Ihrer E-Mail-Adresse oder dem Praxisnamen – gut sind mehrere zufällige Wörter.
          </div>
          <p className="text-sm text-gray-600 mt-2">Nach dem Ändern bleiben Sie hier angemeldet; andere Sitzungen (z. B. auf dem Smartphone) werden abgemeldet.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Kalenderfarbe</h3>
          <p className="text-sm text-gray-600">Wählen Sie Ihre Farbe im Team-Abwesenheitskalender. Die Farbe hilft dem Team, Einträge schnell zuzuordnen.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Persönliche Daten</h3>
          <p className="text-sm text-gray-600">Vorname, Nachname und E-Mail ändern Sie über „Bearbeiten" neben Ihrem Namen, das Profilbild per Klick aufs Bild. Wochenstunden, Urlaubstage und Rolle legt die Verwaltung fest. Ihre Arbeitszeit-Blöcke und deren Verlauf zeigt die Karte „Meine Arbeitszeit".</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Sicherheit und Daten</h3>
          <p className="text-sm text-gray-600">Unter „Zwei-Faktor-Authentifizierung (2FA)" richten Sie einen zweiten Faktor per Authenticator-App ein (dafür fragt PraxisZeit Ihr Passwort ab). Beim Einschalten werden Ihre anderen Sitzungen abgemeldet. „Meine Daten exportieren" lädt Ihre gespeicherten Daten herunter (DSGVO Art. 15/20), auch Jahresüberträge, ergänzten Urlaub und ausgezahlte Stunden.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Automatische Abmeldung</h3>
          <p className="text-sm text-gray-600">In der Regel nach 12 Stunden ohne Nutzung meldet PraxisZeit Sie ab, auch wenn die Seite offen bleibt; spätestens nach 7 Tagen ist eine neue Anmeldung nötig.</p>
        </section>
      </div>
    ),
  },

  '/admin': {
    handbook: { book: 'praxisleitung', anchor: 'dashboard-teamuebersicht' },
    title: 'Admin-Dashboard',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Teamübersicht</h3>
          <p className="text-sm text-gray-600">Monats- bzw. Wochenübersicht aller aktiven Mitarbeitenden mit Wochenstunden, Soll, Ist, Saldo, Überstunden kumuliert und Urlaub. Umschalter „Monat"/„Woche"; die Soll-Basis „bis heute" (Standard, kein Anfangs-Minus) lässt sich auf „Monatsende" bzw. „volle Woche" stellen. Die Suche filtert nach Namen. Bei Personen ohne Stundenzählung im gewählten Zeitraum steht „—" statt Soll, Ist, Saldo und Überstunden.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Ampel (Jahresübersicht, Resturlaub)</h3>
          <ul className="space-y-1 text-sm text-gray-600">
            <li>🟢 Grün – mehr als 5 Tage Resturlaub</li>
            <li>🟡 Gelb – bis 5 Tage</li>
            <li>🔴 Rot – kein Resturlaub mehr</li>
          </ul>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Schnellzugriff</h3>
          <ul className="space-y-1 text-sm text-gray-600">
            <li>Klick auf eine Zeile → Detailansicht (Zeiteinträge, Abwesenheiten, Änderungsprotokoll); dort Einträge anlegen und nicht angerechnete Zeit mit „Anerkennen" anrechnen</li>
            <li>Karte „Automatisch geschlossene Einträge – Ende fehlt": vergessenes Ausstempeln mit §3/§4-Befunden – tatsächliches Ende im Monatsjournal eintragen oder den Antrag der Person prüfen; steht dort „Jahresabschluss … bereits erfolgt“, danach das Jahr erneut abschließen</li>
            <li>„Bitte zuerst … abschließen": Für das Vorjahr fehlt der Jahresabschluss, sein Resturlaub zählt nur vorläufig</li>
            <li>„PraxisZeit kennt den Urlaub vor dem Start nicht" → „Urlaub nachtragen": Tage eintragen, die vor der Einführung genommen wurden – vor dem Jahresabschluss</li>
            <li>Links in der Sidebar führen zu allen Admin-Bereichen</li>
          </ul>
        </section>
      </div>
    ),
  },

  '/admin/users': {
    handbook: { book: 'praxisleitung', anchor: 'benutzerliste' },
    title: 'Benutzerverwaltung',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Neuen Mitarbeiter anlegen</h3>
          <ol className="space-y-1 text-sm text-gray-600 list-decimal list-inside">
            <li>Auf <span className="font-medium">„Neue:r Mitarbeiter:in"</span> klicken</li>
            <li>Benutzername, Name, Passwort eingeben</li>
            <li>Wochenstunden/Arbeitstage, Tagesplan oder Arbeitszeit-Blöcke sowie Urlaubstage festlegen</li>
            <li>Rolle: Mitarbeiter:in oder Administrator (Administrator: mit Ihrem eigenen Passwort bestätigen)</li>
            <li>Speichern</li>
          </ol>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Arbeitszeit ändern</h3>
          <p className="text-sm text-gray-600">Benutzer bearbeiten → <span className="font-medium">„Arbeitszeit anpassen…"</span> → Gültig ab + Modus (Gleichmäßig / Nach Tagen / Nach Arbeitsblöcken) → Auswirkung prüfen → Speichern. Rückwirkende Verkürzungen nur mit Grund und Bestätigung; historische Salden bleiben korrekt. Falsche Zeile im Verlauf: „Korrigieren" (Datum bleibt); löschen nur an der jüngsten Zeile.</p>
          <p className="text-sm text-gray-600">„Gleichmäßig" gibt es nicht bei weniger als 5 Arbeitstagen pro Woche (Ausnahmen: ohne Stundenzählung, 0 Wochenstunden). Bestehende Verträge rechnen unverändert weiter; in der Liste steht dort „Tagessoll prüfen".</p>
          <p className="text-sm text-gray-600">Fester Rhythmus über mehrere Wochen (z. B. Woche 1 vormittags, Woche 2 ganztags): bei „Nach Tagen" oder „Nach Arbeitsblöcken" den Schalter „Im Wechsel alle N Wochen" einschalten, „Wechsel alle … Wochen" (2–12) und „Woche 1 beginnt am" wählen (gezählt ab dem Montag dieser Woche) und je Reiter „Woche 1" … „Woche N" Stunden bzw. Blöcke eintragen („Woche 1 in alle Wochen kopieren" übernimmt die erste Woche). Soll, Krank-Gutschrift und Kappung folgen an jedem Tag seiner Woche des Wechsels; die Liste zeigt das Mittel, z. B. „Ø 30,0 h (Wechsel 2 Wochen)". Der Urlaubsanspruch ändert sich dabei nicht von selbst (Vorschlag 30 × Ø Arbeitstage ÷ 5). Beim Anlegen gibt es keinen Wechsel: erst anlegen, dann „Arbeitszeit anpassen…". Ausführlich im Handbuch: „Wie hinterlege ich eine Arbeitszeit im Wechsel (z. B. alle zwei Wochen)?".</p>
          <p className="text-sm text-gray-600">Im Abschnitt „Urlaub und Abrechnung" des Dialogs stehen „Urlaubsanspruch pro Jahr ab diesem Datum" (Vorschlag über „Vorschlag übernehmen (N)"), Stundenzählung und Minijob-Einstellungen; Minijob-Änderungen gelten immer ab dem Monatsersten.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Ein-/Austritt verschieben, Arbeitszeit ändern</h3>
          <p className="text-sm text-gray-600">Liegen Betriebsferien im neu abgedeckten Beschäftigungszeitraum bzw. an Tagen, die durch eine Arbeitszeit-Änderung (Anlegen oder Löschen) ein Soll bekommen, bucht PraxisZeit diese Schließtage nach und meldet „Betriebsferien im geänderten Beschäftigungszeitraum nachgebucht: N Schließtage" bzw. „Betriebsferien an Tagen mit neuem Soll nachgebucht: N Schließtage" (abgeschlossene Jahre nur Hinweis). Ebenso beim Anlegen einer Person mit erstem Arbeitstag in der Vergangenheit. Beim Verkürzen des Zeitraums entfallen Schließtag-Buchungen außerhalb („Betriebsferien außerhalb des geänderten Beschäftigungszeitraums entfernt: N Schließtage"). Nachbuchen und Entfernen stehen als Sammelzeile im Änderungsprotokoll der Person. Wird der Eintritt vor die erste Zeile des Arbeitszeit-Verlaufs verlegt, legt PraxisZeit ab dem neuen Eintritt die Zeile „Automatisch erfasster Ausgangswert …" mit dem Vertrag an, der am bisherigen ersten Arbeitstag galt.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Teilnahme an Betriebsferien umstellen, Übertrag löschen</h3>
          <p className="text-sm text-gray-600">Haken „Nimmt an Betriebsferien teil" nachträglich gesetzt: Beim Speichern trägt PraxisZeit alle Betriebsferien offener Jahre im Beschäftigungszeitraum ein, auch vergangene – ohne Ersten Arbeitstag nur laufende und künftige (kostet rückwirkend Urlaub; Tage mit Arbeitszeit und andere Abwesenheiten bleiben, abgeschlossene Jahre nur Hinweis). Haken entfernt: Betriebsferien ab morgen fallen weg, heutige und vergangene bleiben (ebenso Jahre mit Jahresabschluss). Das Formular sagt es vorher, die Meldung nennt die Zahl, das Änderungsprotokoll der Person je Schließung eine Sammelzeile. Verliert ein Schließtag durch eine Arbeitszeit-Änderung sein Soll, entfällt er („Betriebsferien an Tagen ohne Soll entfernt: N Schließtage").</p>
          <p className="text-sm text-gray-600">„Vorjahresübernahme" → „Übertrag … löschen" entfernt einen von Hand eingetragenen Übertrag nach Rückfrage; danach rechnet das Jahr wie ohne Übertrag. Eine eingetragene 0 ist dagegen ein Startpunkt des Überstundenkontos zum 01.01. Übernahmen aus dem Jahresabschluss nur über „Abschluss löschen" im Admin-Dashboard; einen Handeintrag von vor 1.12.3 zuerst einmal unverändert speichern.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Urlaub vor dem Start</h3>
          <p className="text-sm text-gray-600">Haben Sie PraxisZeit mitten im Jahr eingeführt, fragt ein Hinweis nach dem vorher genommenen Urlaub. „Urlaub nachtragen" öffnet die Liste: je Person nur Tage eintragen, die nicht in PraxisZeit stehen; 0 heißt nichts genommen, leer heißt noch nicht geprüft. Einzelne Angaben ändern Sie in der „Vorjahresübernahme" im Feld „Vor dem Start … genommen (Tage)".</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Hinweis „Mindesturlaub“</h3>
          <p className="text-sm text-gray-600">Liegt der Jahresurlaub einer Person unter dem gesetzlichen Mindesturlaub (laufendes oder nächstes Jahr, z. B. nach Ein- oder Austritt), steht oben ein gelber Kasten mit eingetragenem und gesetzlichem Wert und dem Grund. PraxisZeit rechnet unverändert weiter. Mit „Urlaub ergänzen" tragen Sie die fehlenden Tage (änderbarer Vorschlag) für genau dieses Jahr ein; gespeichert wird erst nach Bestätigung, mit Protokollzeile. Zusatzurlaub (Schwerbehinderung, Jugendliche, Tarif) kennt PraxisZeit nicht; keine Rechtsberatung. Ergänzten Urlaub ansehen, ändern oder entfernen: „Vorjahresübernahme" → Abschnitt „Ergänzter Urlaub". Ausführlich im Handbuch: „Was bedeutet der Hinweis „Mindesturlaub“?".</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Mitarbeiter deaktivieren</h3>
          <div className="text-sm bg-amber-50 border border-amber-200 rounded-sm p-2 text-amber-800">
            ⚠️ Ausgeschiedene Mitarbeitende nicht löschen, sondern in ihrer Zeile auf „Deaktivieren" klicken: Anmelden ist dann nicht mehr möglich, die Daten bleiben erhalten (§16 ArbZG: 2 Jahre aufbewahren). „Reaktivieren" holt das Konto zurück; „Inaktive anzeigen" blendet deaktivierte Konten ein. Den letzten aktiven Admin kann man nicht deaktivieren.
          </div>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">ArbZG-Ausnahme (§18)</h3>
          <p className="text-sm text-gray-600">Für leitende Angestellte kann die Checkbox „ArbZG-Prüfungen aussetzen (§18 ArbZG – leitende Angestellte)" aktiviert werden – alle Tages- und Wochengrenzwarnungen werden dann deaktiviert. Das ist unabhängig von „Stundenzählung aktiv".</p>
        </section>
      </div>
    ),
  },

  '/admin/users/:userId/journal': {
    handbook: { book: 'praxisleitung', anchor: 'benutzer-aktionen' },
    title: 'Monatsjournal',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Was Sie hier sehen</h3>
          <p className="text-sm text-gray-600">Jeden Tag des Monats mit Zeiteinträgen und Abwesenheiten der Person, dazu Soll, Ist und Saldo.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Eintragen und ändern</h3>
          <p className="text-sm text-gray-600">Über „+" legen Sie einen Eintrag an, der Stift ändert ihn; beides wirkt sofort und nur bis einschließlich heute. Zur Wahl stehen Arbeit, Krank, Fortbildung, ÜSt-Ausgleich, Sonstiges und eigene Gründe, an Wochenenden und Feiertagen nur Arbeit. Urlaub tragen Sie unter „Abwesenheiten" ein. Lehnt die Pausenregel (§4 ArbZG) einen Eintrag ab, fragt PraxisZeit beim Anlegen wie beim Bearbeiten nach einer Begründung für die Ausnahme (nur, wenn sie in den Einstellungen erlaubt ist).</p>
          <p className="text-sm text-gray-600 mt-2">Mitarbeitende stellen für vergangene Tage im eigenen Journal über „+" einen Änderungsantrag. Er erscheint unter „Änderungsanträge".</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Nicht angerechnete Zeit</h3>
          <p className="text-sm text-gray-600">„Anerkennen" rechnet die ganze gestempelte Zeit eines Eintrags an. Für mehrere Einträge: „Auswählen" ankreuzen oder „Alle nicht angerechneten auswählen", dann „Ausgewählte anerkennen". Das lässt sich nicht zurücknehmen.</p>
        </section>
      </div>
    ),
  },

  '/admin/reports': {
    handbook: { book: 'praxisleitung', anchor: 'berichte-exporte' },
    title: 'Berichte & Exporte',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Export-Typen</h3>
          <ul className="space-y-2 text-sm text-gray-600">
            <li><span className="font-medium text-gray-700">Monatsreport:</span> Tägliche Einträge aller MA für einen Monat, als Excel, ODS oder PDF. Ideal für die Gehaltsabrechnung.</li>
            <li><span className="font-medium text-gray-700">Jahresreport Classic:</span> 12 Monate kompakt je Mitarbeiter:in, als Excel (Monate als Spalten) oder ODS (eine Zeile je Monat). Der Saldo entspricht dem Monatsbericht für den ganzen Monat.</li>
            <li><span className="font-medium text-gray-700">Jahresreport Detailliert:</span> 365 Tage pro MA, für Steuerberater, als Excel oder ODS.</li>
          </ul>
          <p className="mt-2 text-sm text-gray-600">Monatsreport und Jahresreport Detailliert: Spalte „Nicht angerechnet (Min)" – gestempelte, nicht angerechnete Zeit vor, nach und zwischen den Arbeitszeit-Blöcken –, dahinter „Gestempelt (Von–Bis)", „Anwesenheit laut Stempel (Std)" und „Pausenausnahme (§4 ArbZG)". „Netto" ist die angerechnete Zeit. Der Jahresreport Classic (nur Monatswerte, keine Tageszeilen) hat diese Spalten nicht.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">ArbZG-Berichte</h3>
          <ul className="space-y-1 text-sm text-gray-600">
            <li>📋 <span className="font-medium">Ruhezeitverstöße (§5):</span> MA unter 11h Ruhezeit</li>
            <li>📋 <span className="font-medium">Sonntagsarbeit (§11):</span> Freie Sonntage + Ersatzruhetage</li>
            <li>📋 <span className="font-medium">Nachtarbeit (§6):</span> Nachtarbeitnehmer-Tracking</li>
            <li>📋 <span className="font-medium">24-Wochen-Durchschnitt (§3):</span> Ø angerechnet / Werktag und Anwesenheit laut Stempel</li>
            <li>📋 <span className="font-medium">Höchstarbeitszeit und Pausenausnahmen (§3/§4):</span> Tage &gt; 10 h mit Begründung oder „fehlt", Wochen &gt; 48 h, Pausenausnahmen mit Begründung, Tage mit zu kurzer Pause ohne anerkannte Ausnahme (Spalte „Am Stück &gt; 6 h" für mehr als 6 Stunden ohne Pause)</li>
          </ul>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Aufbewahrung</h3>
          <div className="text-sm bg-blue-50 border border-blue-200 rounded-sm p-2 text-blue-700">
            §16 ArbZG: Exportierte Berichte mind. 2 Jahre aufbewahren.
          </div>
        </section>
      </div>
    ),
  },

  '/admin/change-requests': {
    handbook: { book: 'praxisleitung', anchor: 'antraege-genehmigen' },
    title: 'Änderungsanträge',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Antrag prüfen</h3>
          <ol className="space-y-1 text-sm text-gray-600 list-decimal list-inside">
            <li>Filter „Offen" (Standard), optional eine Person wählen</li>
            <li>Alt- und Neuwerte vergleichen</li>
            <li>Begründung des Mitarbeiters lesen</li>
            <li><span className="font-medium">Genehmigen</span> oder <span className="font-medium">Ablehnen</span> – mehrere auf einmal: anhaken bzw. „Alle … auswählen", dann „… genehmigen" oder „… ablehnen"</li>
          </ol>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Nach Genehmigung</h3>
          <p className="text-sm text-gray-600">Der Zeiteintrag wird sofort aktualisiert. Mitarbeitende sehen den neuen Status unter Zeiterfassung im Tab „Anträge".</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Anrechnung beantragt</h3>
          <p className="text-sm text-gray-600">Anträge mit dem Kennzeichen „Anrechnung beantragt": „Genehmigen und anerkennen" (die beantragten Zeiten – vorbelegt die Stempel – zählen ungekappt, dauerhaft) oder „Ohne Anerkennen genehmigen" (nur die beantragten Zeiten, an den Arbeitszeit-Blöcken gekappt). Für andere Anträge zu Einträgen mit nicht angerechneter Zeit gibt es neben „Genehmigen" zusätzlich „Genehmigen und anerkennen". Die Sammel-Genehmigung fragt bei Anrechnungsanträgen nach („Alle genehmigen").</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Mehr als 10 Stunden am Tag</h3>
          <p className="text-sm text-gray-600">Die Begründung steht an der Karte. Fehlt sie, fragt PraxisZeit beim Genehmigen danach; die Sammel-Genehmigung lässt solche Anträge offen. Die Begründung dokumentiert die Überschreitung, sie macht sie nicht automatisch zulässig (§14 ArbZG).</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Eigene Anträge</h3>
          <p className="text-sm text-gray-600">Gibt es mehrere Administratoren, genehmigt eine andere Person (änderbar unter Einstellungen → „Eigene Anträge von Administratoren"). Eigene Zeiten ändern Sie ohne Antrag unter Zeiterfassung → „Journal". Lässt sich ein Antrag nicht genehmigen, steht der Grund an der Karte.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Bei Ablehnung</h3>
          <p className="text-sm text-gray-600">Optional einen Ablehnungsgrund eingeben – dieser wird dem MA angezeigt.</p>
        </section>
      </div>
    ),
  },

  '/admin/audit-log': {
    handbook: { book: 'praxisleitung', anchor: 'protokoll-lesen' },
    title: 'Änderungsprotokoll',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Was wird protokolliert?</h3>
          <ul className="space-y-1 text-sm text-gray-600">
            <li>Änderungen an Zeiteinträgen und Abwesenheiten – Spalte „Quelle": Manuell (von Hand angelegt oder geändert – durch die Verwaltung oder in der Zeiterfassung; wer, steht unter „Geändert von"), Ausstempeln, Automatisch geschlossen, Antrag, Import, Pausen-Verzicht, Mehr als 10 Stunden begründet, Stundenänderung, Neukappung (Arbeitszeit-Änderung), Anrechnung anerkannt u. a.</li>
            <li>Zugriffe auf Gesundheitsdaten, Exporte und DSGVO-Vorgänge (Anonymisieren, Endgültig löschen)</li>
            <li>Überträge, Jahresabschluss, Einstellungen, Feiertage und verkürzte Tage – jeweils alter und neuer Wert</li>
            <li>§ 18 ArbZG, Nachtarbeit sowie erster/letzter Arbeitstag einer Person (Benutzerangabe geändert)</li>
            <li>Bei Zeiteinträgen neben der angerechneten auch die tatsächlich gestempelte Zeit („gestempelt …"), auch bei Löschungen</li>
            <li>Karte „Konto-Vorgänge": Konten angelegt/umbenannt, Deaktivieren, Reaktivieren, Rollenwechsel, von der Verwaltung gesetzte Passwörter, Zwei-Faktor im Profil ein-/abgeschaltet oder durch die Verwaltung zurückgesetzt, falsche Zwei-Faktor-Codes, vorübergehend gesperrte Anmeldungen (zu viele Fehlversuche), Datenbank-Sicherungen sowie Notfall-Vorgänge per Kommandozeile (Passwort zurückgesetzt, Zwei-Faktor abgeschaltet)</li>
          </ul>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Filtern</h3>
          <p className="text-sm text-gray-600">Monat wählen (Pfeile) und optional eine Person („Alle Mitarbeitende"). Das Protokoll ist chronologisch sortiert (neueste zuerst).</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Rechtliche Bedeutung</h3>
          <div className="text-sm bg-blue-50 border border-blue-200 rounded-sm p-2 text-blue-700">
            Das Audit-Log dient als Nachweis für Änderungen gemäß §16 ArbZG. PraxisZeit kann Zeilen nur anfügen; jede Zeile trägt eine Prüfsumme, und die Karte „Prüfung des Änderungsprotokolls" (jede Nacht automatisch, „Jetzt prüfen") erkennt Zeilen, die außerhalb von PraxisZeit verändert oder entfernt wurden. Fehlt das Kettenende, sind Löschungen gesperrt, bis es mit Grund neu gesetzt wird. Die Karte steht ganz unten auf dieser Seite. „Altzeilen anerkennen…“ erscheint nur, wenn die Prüfung Altzeilen nach einem Schlüsselwechsel meldet.
          </div>
        </section>
      </div>
    ),
  },

  '/admin/team-schedule': {
    handbook: { book: 'praxisleitung', anchor: 'arbeitszeiten-im-team' },
    title: 'Arbeitszeiten im Team',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Übersicht</h3>
          <p className="text-sm text-gray-600">Je Person und Wochentag die hinterlegten Arbeitszeit-Blöcke, Stand am gewählten Tag. Die Zeile „Besetzung" zeigt je halbe Stunde, wie viele Personen eingeplant sind. Filter oben: „Alle" oder eine Abteilung (Feld „Abteilung/Bereich" der Person, z. B. MFA oder Ärzte). „ab … neu" kündigt eine schon eingetragene spätere Änderung an.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Bearbeiten</h3>
          <ol className="space-y-1 text-sm text-gray-600 list-decimal list-inside">
            <li>Schieber <span className="font-medium">„Bearbeiten"</span> rechts oben einschalten – vorher lässt sich nichts verschieben.</li>
            <li>Block ziehen verschiebt ihn, an den Rändern ziehen ändert Beginn oder Ende (15-Minuten-Raster; Tastatur: Pfeiltasten, mit Umschalt das Ende).</li>
            <li><span className="font-medium">„Änderung speichern…"</span> öffnet den Dialog „Arbeitszeit &amp; Wochenstunden" mit den neuen Blöcken; „Gültig ab" ist der gewählte Tag. Erst dort gespeichert ändert sich das Soll – mit Vorschau wie jede Arbeitszeit-Änderung.</li>
          </ol>
          <p className="text-sm text-gray-600 mt-2">Personen ohne Blöcke, ohne Stundenzählung oder mit übernommenem Arbeitszeit-Fenster ändern Sie über „Ändern…" direkt im Dialog.</p>
          <p className="text-sm text-gray-600 mt-2">Arbeitet eine Person im Wechsel, steht bei ihr „Woche k von N" – die Blöcke der Woche, in die der gewählte Tag fällt. Ziehen ist bei ihr gesperrt („Im Wechsel – Blöcke nur im Dialog ändern."); der Dialog öffnet mit dem Wechsel und allen Wochen.</p>
        </section>
      </div>
    ),
  },

  '/admin/shift-planning': {
    handbook: { book: 'praxisleitung', anchor: 'schichtplanung' },
    title: 'Schichtplanung',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Wann gilt ein Plan?</h3>
          <p className="text-sm text-gray-600">Ein Plan gilt, wenn er aktiv geschaltet ist oder das heutige Datum in seinem Zeitraum liegt (Plan-Einstellungen über „Bearbeiten"). Mehrere Pläne dürfen gleichzeitig gelten; das Dashboard zeigt jeder Person ihre Einteilungen aus allen.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Im Wechsel</h3>
          <p className="text-sm text-gray-600">Unter „Wiederholung" gilt ein Plan nur jede 2., 3. … Woche. Für zwei MFA im Wochenwechsel: zwei Pläne, beide aktiv, gleicher Stichtag, einmal „Woche 1 von 2", einmal „Woche 2 von 2". Gezählt wird ab dem Stichtag, nicht nach gerader/ungerader Kalenderwoche – so bleibt der Wechsel auch über KW 53 gleichmäßig.</p>
          <p className="text-sm text-gray-600 mt-2">Pläne im Wechsel ändern das Soll nicht. Einen festen Rhythmus der Vertragsarbeitszeit hinterlegen Sie über „Arbeitszeit anpassen…" → „Im Wechsel alle N Wochen".</p>
          <p className="text-sm text-gray-600 mt-2">Der Kopf des Plans zeigt „gilt diese Woche" oder „diese Woche nicht"; die Jahresübersicht zeigt nur seine Wochen.</p>
        </section>
      </div>
    ),
  },

  '/admin/absences': {
    handbook: { book: 'praxisleitung', anchor: 'abwesenheit-fuer-person' },
    title: 'Abwesenheiten (Admin)',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Mitarbeiter-Abwesenheiten</h3>
          <p className="text-sm text-gray-600">Abteilung, Mitarbeiter und Monat wählen – die Liste zeigt die Abwesenheiten (bei „Alle Mitarbeiter" je Person aufklappbar, mit „+ Eintragen"); Löschen über das Papierkorb-Symbol in der Spalte „Aktion".</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Abwesenheit für MA eintragen</h3>
          <p className="text-sm text-gray-600">Mitarbeiter in der Dropdown-Liste wählen → „Abwesenheit eintragen" → Formular wie bei der Selbsteintragung, zusätzlich mit „Bezahlte Freistellung (kein Urlaubsabzug)".</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Betriebsferien eintragen</h3>
          <ol className="space-y-1 text-sm text-gray-600 list-decimal list-inside">
            <li>Reiter „Betriebsferien" → <span className="font-medium">„Betriebsferien erstellen"</span></li>
            <li>Bezeichnung + Von–Bis eintragen</li>
            <li>Verrechnung wählen: „Als Urlaub werten" (vom Urlaubskonto abgezogen) oder „Bezahlte Freistellung" (wie ein Feiertag, kein Urlaubsabzug)</li>
            <li>„Betriebsferien erstellen &amp; Urlaub eintragen" → alle teilnehmenden MA erhalten automatisch Einträge</li>
          </ol>
        </section>
      </div>
    ),
  },

  '/admin/vacation-approvals': {
    handbook: { book: 'praxisleitung', anchor: 'urlaubsantrag-genehmigen' },
    title: 'Abwesenheitsanträge',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Genehmigungspflicht</h3>
          <p className="text-sm text-gray-600">Ist der Schalter „Abwesenheitsanträge genehmigungspflichtig" an, werden Urlaub, Fortbildung, Überstundenausgleich und Sonstiges zu Anträgen. Krank und eigene Gründe werden direkt gebucht, ebenso alles, was Admins eintragen. Aus (Standard): alles wird direkt gebucht.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Antrag entscheiden</h3>
          <p className="text-sm text-gray-600">„Arbeitstage" auf der Karte ist das, was die Genehmigung kostet: ohne Wochenenden, Feiertage und freie Tage laut Arbeitsplan, ein halber Tag zählt 0,5. Steht dort 0, lehnt PraxisZeit die Genehmigung ab.</p>
          <p className="text-sm text-gray-600 mt-2">„Genehmigen" trägt die Abwesenheiten ein und ersetzt vorhandene Zeiteinträge dieser Tage. „Bearbeiten" ändert den Antrag vorher. „Ablehnen" fragt nach einem Grund (optional), den die Person unter „Meine Anträge" sieht.</p>
          <p className="text-sm text-gray-600 mt-2">Danach meldet PraxisZeit, wenn Betriebsferien-Tage zu Überstundenausgleich wurden oder der Antrag ein abgeschlossenes Jahr betrifft (dann den Jahresabschluss erneut erstellen).</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Genehmigten Urlaub zurücknehmen</h3>
          <p className="text-sm text-gray-600">Filter „Genehmigt" → „Urlaub stornieren". Das geht nur, solange der Urlaub noch nicht begonnen hat; die Abwesenheitstage werden entfernt.</p>
        </section>
      </div>
    ),
  },

  '/admin/import': {
    handbook: { book: 'praxisleitung', anchor: 'import' },
    title: 'XLS-Import',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Wofür</h3>
          <p className="text-sm text-gray-600">Übernimmt frühere Zeiteinträge aus einer TimeRec-Datei (.xls, höchstens 5 MB und 1000 Zeiteinträge) für eine Person. Größere Dateien in kleineren Zeiträumen exportieren und einzeln importieren. Abwesenheiten werden nicht importiert.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Ablauf</h3>
          <p className="text-sm text-gray-600">Person und Datei wählen → „Datei analysieren →" → Vorschau prüfen → „Import bestätigen →". Gespeichert wird erst mit der Bestätigung.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Vorschau lesen</h3>
          <p className="text-sm text-gray-600">„Wird übersprungen" nennt den Grund in der Zeile, zum Beispiel eine fehlende Pause, mehr als 10 Stunden am Tag, eine Überschneidung oder ein Datum vor dem ersten Arbeitstag. Ein Konflikt heißt: Ein Eintrag mit demselben Beginn ist schon da. Er wird nur ersetzt, wenn Sie „Konflikte überschreiben" ankreuzen. Ist eine Zelle unlesbar (z. B. leeres Ende eines offenen Eintrags), erscheint keine Vorschau, sondern eine Fehlermeldung mit der Zeilennummer; die Datei wird nicht übernommen. Einen Tag über 10 Stunden tragen Sie von Hand mit Begründung ein.</p>
          <p className="text-sm text-gray-600 mt-2">Ohne Pausenangabe zieht der Import die kleinste Pause ab, mit der der Tag die Pausenregel besteht; bei mehr als 6 Stunden am Stück zuerst 15 Minuten im betroffenen Eintrag.</p>
        </section>
      </div>
    ),
  },

  '/admin/backups': {
    handbook: { book: 'praxisleitung', anchor: 'datensicherung' },
    title: 'Datensicherung',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Sofort sichern</h3>
          <p className="text-sm text-gray-600">„Jetzt sichern" erstellt eine vollständige Sicherung der Datenbank und löscht Sicherungen, die älter als die eingestellte Aufbewahrung sind.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Automatisch sichern</h3>
          <p className="text-sm text-gray-600">Bei einer Docker-Installation schalten Sie die tägliche Sicherung hier ein; sie läuft um HH:30. Eine native Installation sichert über den Zeitplan des Betriebssystems, die Uhrzeit hier wirkt dort nicht. Ist die letzte Sicherung älter als 36 Stunden, erscheint ein Hinweis.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Herunterladen</h3>
          <p className="text-sm text-gray-600">Der Download verlangt Ihr eigenes Passwort und wird protokolliert. Die Datei enthält alle Daten einschließlich Gesundheitsdaten und ist nicht verschlüsselt: Bewahren Sie sie geschützt auf.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Wiederherstellen</h3>
          <p className="text-sm text-gray-600">Eine Sicherung wird nicht hier eingespielt, sondern auf dem Server. Den Weg beschreibt das Handbuch.</p>
        </section>
      </div>
    ),
  },

  '/admin/settings': {
    handbook: { book: 'praxisleitung', anchor: 'einstellungen' },
    title: 'Einstellungen',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Sondertage (24./31.12.)</h3>
          <p className="text-sm text-gray-600">Je Tag: Arbeitstag, Halbtag, Frei oder „Verkürzt auf X Stunden" (Soll = die kleinere Zahl aus Tagessoll und X, Urlaub kostet 0,5 Tage). Die Änderung bucht betroffene Betriebsferien automatisch neu; in abgeschlossenen Jahren erscheint nur ein Hinweis.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Verkürzte Tage</h3>
          <p className="text-sm text-gray-600">Einzelne Tage (z. B. Rosenmontag) mit Bezeichnung und „Höchstens (Stunden)" (0,25–12). Der 24. und 31.12. laufen nur über die Sondertage-Einstellung. Mitarbeitende sehen „verkürzter Tag (max. 4 h)" im Kalender und auf der Stempelkarte.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Feiertage</h3>
          <p className="text-sm text-gray-600">Bundesland wählen und speichern. „Speichern" geht auch ohne Änderung: Es legt fehlende gesetzliche Feiertage für alle Jahre mit Daten an, auch für abgeschlossene (mit Hinweis). Eine Feiertagsänderung bucht betroffene Betriebsferien neu (in abgeschlossenen Jahren erscheint nur ein Hinweis); liegt ein weggefallener Feiertag in einer Abwesenheit, nennt der Hinweis Person und Datum.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Betriebsferien &amp; Urlaub</h3>
          <p className="text-sm text-gray-600">Schalter „Überzählige Betriebsferien als Überstundenabbau" (Standard aus): Schließtage, die als Urlaub zählen, verbrauchen erst den Urlaub, danach werden sie Überstundenabbau statt Minus-Urlaub. Privater Urlaub geht vor – er wird nicht abgelehnt, nur weil Betriebsferien schon eingetragen sind (über das Urlaubsbudget (Anspruch plus Übertrag) hinaus bleibt er gesperrt). Ändert sich der Urlaubsanspruch (z. B. Urlaub ergänzen, Übertrag, Jahresabschluss, Arbeitszeit-Änderung, Ein-/Austritt), teilt PraxisZeit die Schließtage neu auf; abgeschlossene Jahre bleiben unverändert. Nach dem Einschalten bereits eingetragene Betriebsferien unter „Betriebsferien" einmal erneut speichern.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Eigene Anträge von Administratoren</h3>
          <p className="text-sm text-gray-600">Schalter „Administratoren dürfen eigene Anträge selbst genehmigen" (Standard: aus). Aus: Gibt es mehrere Administratoren, genehmigt eigene Änderungs- und Urlaubsanträge eine andere Person. Eigene Ausnahmen von der Pflicht-Pause bleiben immer ausgenommen.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Resturlaub aus dem Vorjahr</h3>
          <p className="text-sm text-gray-600">Ohne Einstellung gibt es keine Frist. Mit „Frist für Resturlaub aus dem Vorjahr" erinnert PraxisZeit bis zum gewählten Tag (frühestens 31. März) an offene Tage. Für einzelne Personen geht das Feld „Resturlaub nehmen bis" vor. PraxisZeit streicht keinen Urlaub.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Willkommens-Tour</h3>
          <p className="text-sm text-gray-600">„Willkommens-Tour anzeigen" (Standard: an) zeigt neuen Mitarbeitenden und Admins beim ersten Login eine kurze Tour. Wer sie schon gesehen hat, sieht sie nicht erneut.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Gesetzlicher Mindestlohn</h3>
          <p className="text-sm text-gray-600">Reine Anzeige des aktuellen und des nächsten Werts, hier gibt es nichts einzustellen. Ein Minijob-Arbeitszeitkonto aktivieren Sie bei der Person: beim Anlegen im Formular, später über „Arbeitszeit anpassen…" zum Monatsersten.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Farben</h3>
          <p className="text-sm text-gray-600">Eine Farbe je Anwesenheits- und Abwesenheitstyp für Kalender, Übersichten und Zeiterfassung. Der Kreis „Aa" zeigt, ob die Schrift auf der Farbe lesbar bleibt.</p>
        </section>
      </div>
    ),
  },

  '/admin/errors': {
    handbook: { book: 'praxisleitung', anchor: 'fehler-monitoring' },
    title: 'Fehler-Monitoring',
    content: (
      <div className="space-y-4">
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Fehler-Log</h3>
          <p className="text-sm text-gray-600">Automatisch erfasste Anwendungsfehler (Backend-Exceptions) mit Zeitstempel, Stacktrace und SHA256-Deduplizierung.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Auf GitHub melden</h3>
          <p className="text-sm text-gray-600">„Issue auf GitHub erstellen" im aufgeklappten Eintrag öffnet ein vorbereitetes Issue im Browser (GitHub-Konto nötig). Prüfen Sie den Text vorher auf personenbezogene Daten, denn Issues sind öffentlich. Die Adresse des Issues können Sie danach am Eintrag speichern.</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">Fehler abschließen</h3>
          <p className="text-sm text-gray-600">Nach Behebung eines Fehlers auf das Häkchen „Als behoben markieren" klicken – der Eintrag steht danach unter „Behoben".</p>
        </section>
        <section>
          <h3 className="font-semibold text-gray-800 mb-2">An Entwickler schicken</h3>
          <p className="text-sm text-gray-600">Das Papierflieger-Symbol öffnet „Problem melden“ für diesen Fehler. Mit „Protokollauszug anhängen (bereinigt)“ gehen die letzten Fehler mit; Namen, Notizen und Begründungen aus Zeiteinträgen, E-Mail- und IP-Adressen sowie Kennwörter werden vorher unkenntlich gemacht. Die Vorschau zeigt genau, was gesendet wird; ohne Internet „Als Datei speichern“.</p>
        </section>
      </div>
    ),
  },
};

export const getFallbackHelp = (): HelpEntry => ({
  title: 'Hilfe & Navigation',
  content: (
    <div className="space-y-4">
      <section>
        <h3 className="font-semibold text-gray-800 mb-2">Navigation</h3>
        <ul className="space-y-1 text-sm text-gray-600">
          <li>🏠 <span className="font-medium">Dashboard</span> – Ihre tägliche Übersicht</li>
          <li>⏱️ <span className="font-medium">Zeiterfassung</span> – Einträge · Journal · Anträge</li>
          <li>📅 <span className="font-medium">Abwesenheiten</span> – Urlaub, Krank, etc.</li>
          <li>👤 <span className="font-medium">Profil</span> – Passwort & Einstellungen</li>
        </ul>
      </section>
      <section>
        <h3 className="font-semibold text-gray-800 mb-2">Änderungsanträge</h3>
        <p className="text-sm text-gray-600">Zeiterfassung → „Antrag" (vergangener Tag) bzw. am gesperrten Eintrag „Änderungsantrag stellen"; nach „Weiter" die Auswirkung prüfen und absenden. Den Stand zeigt der Tab „Anträge".</p>
      </section>
      <section>
        <h3 className="font-semibold text-gray-800 mb-2">Journal</h3>
        <p className="text-sm text-gray-600">Zeiterfassung → Tab „Journal" – Monatsübersicht mit allen Tagen; über „Herunterladen:“ als PDF, Excel oder ODS.</p>
      </section>
      <section>
        <h3 className="font-semibold text-gray-800 mb-2">Weiteres</h3>
        <p className="text-sm text-gray-600">Klicken Sie auf „Hilfe" in der Sidebar für die vollständige Kurzanleitung und das Handbuch.</p>
        <p className="text-sm text-gray-600 mt-2">Das ?-Symbol neben einem Feld erklärt es kurz und führt zum passenden Abschnitt.</p>
      </section>
    </div>
  ),
});

/** Hilfe zu einem Pfad: erst der exakte Schlüssel, dann Schlüssel mit Parameter (`:userId`), sonst die allgemeine Hilfe. */
export const getHelpForPath = (pathname: string): HelpEntry => {
  const pattern = Object.keys(helpContent).find((key) => key.includes(':') && matchPath(key, pathname));
  return helpContent[pathname] ?? (pattern ? helpContent[pattern] : getFallbackHelp());
};
