import type { Handbook, ShotDef } from '../types';

/**
 * Handbuch für Mitarbeitende (Kapitel 1–9).
 * Quelle: docs/handbuch/HANDBUCH-MITARBEITER.md und die Seiten in frontend/src/pages.
 * Reine Daten (R5). Aufgaben-IDs sind Sprungmarken der Kontexthilfe – nicht umbenennen.
 */

const shots: ShotDef[] = [
  // ── 1. Anmelden ──────────────────────────────────────────────────────────
  {
    id: 'ma-anmelden',
    persona: 'anon',
    viewport: 'desktop',
    route: '/login',
    prepare: [
      { fill: { role: 'textbox', name: 'Benutzername' }, value: 'maria' },
      { fill: { role: 'textbox', name: 'Passwort', exact: true }, value: 'Handbuch2026!' },
    ],
    crop: { around: ['benutzername', 'anmelden'], pad: 150 },
    markers: [
      { n: 1, id: 'benutzername', locator: { role: 'textbox', name: 'Benutzername' } },
      { n: 2, id: 'passwort', locator: { role: 'textbox', name: 'Passwort', exact: true } },
      { n: 3, id: 'anmelden', locator: { role: 'button', name: 'Anmelden', exact: true } },
    ],
    alt: 'Anmeldeseite von PraxisZeit mit ausgefülltem Benutzernamen, verdecktem Passwort und dem Knopf „Anmelden“',
  },
  {
    id: 'ma-navigation',
    persona: 'maria',
    viewport: 'desktop',
    route: '/',
    crop: { around: ['dashboard', 'profil'], pad: 24 },
    markers: [
      { n: 1, id: 'dashboard', locator: { role: 'link', name: 'Dashboard', exact: true, within: 'nav' }, badge: 'right' },
      { n: 2, id: 'zeiterfassung', locator: { role: 'link', name: 'Zeiterfassung', exact: true, within: 'nav' }, badge: 'right' },
      { n: 3, id: 'abwesenheiten', locator: { role: 'link', name: 'Abwesenheiten', exact: true, within: 'nav' }, badge: 'right' },
      { n: 4, id: 'profil', locator: { role: 'link', name: 'Profil', exact: true, within: 'nav' }, badge: 'right' },
    ],
    alt: 'Linke Seitenleiste mit den vier Bereichen Dashboard, Zeiterfassung, Abwesenheiten und Profil',
  },

  // ── 2. Dashboard ─────────────────────────────────────────────────────────
  {
    id: 'ma-dashboard',
    persona: 'maria',
    viewport: 'desktop',
    route: '/',
    crop: 'main',
    markers: [
      { n: 1, id: 'stempelkarte', locator: { css: 'main >> text=Eingestempelt seit >> visible=true' }, badge: 'top' },
      { n: 2, id: 'monatssaldo', locator: { role: 'heading', name: 'Monatssaldo', exact: true }, badge: 'top' },
      { n: 3, id: 'ueberstunden', locator: { role: 'heading', name: 'Überstundenkonto', exact: true }, badge: 'top' },
      { n: 4, id: 'urlaubskonto', locator: { role: 'heading', name: 'Urlaubskonto', exact: true }, badge: 'top' },
      { n: 5, id: 'countdown', locator: { role: 'heading', name: 'Urlaubscountdown', exact: true }, badge: 'top' },
    ],
    alt: 'Dashboard mit Stempelkarte „Eingestempelt seit 07:45“ und den Kacheln Monatssaldo, Überstundenkonto, Urlaubskonto und Urlaubscountdown',
  },
  {
    id: 'ma-wochenuebersicht',
    persona: 'maria',
    viewport: 'desktop',
    route: '/',
    prepare: [
      { click: { role: 'button', name: 'Woche', exact: true, within: 'main' } },
      { waitFor: { role: 'columnheader', name: 'Woche', exact: true } },
      { scrollTo: { role: 'button', name: 'Details anzeigen (Jahresübersicht & Team-Kalender)', exact: true } },
    ],
    crop: 'main',
    markers: [
      { n: 1, id: 'umschalter', locator: { role: 'group', name: 'Zeitraum-Ansicht', exact: true } },
      { n: 2, id: 'saldo', locator: { role: 'columnheader', name: 'Saldo', exact: true } },
      { n: 3, id: 'kumuliert', locator: { role: 'columnheader', name: 'Überstunden kum.' } },
    ],
    alt: 'Wochenübersicht auf dem Dashboard: die letzten acht Kalenderwochen mit Soll, Ist, Saldo und kumuliertem Überstundenkonto',
  },
  {
    id: 'ma-jahresuebersicht',
    persona: 'maria',
    viewport: 'desktop',
    route: '/',
    prepare: [
      { click: { role: 'button', name: 'Details anzeigen (Jahresübersicht & Team-Kalender)', exact: true } },
      { waitFor: { role: 'heading', name: 'Geplante Abwesenheiten im Team', exact: true } },
      { scrollTo: { role: 'heading', name: 'Geplante Abwesenheiten im Team', exact: true } },
    ],
    crop: 'main',
    markers: [
      { n: 1, id: 'stunden', locator: { role: 'heading', name: 'Stunden 01.01. bis heute', exact: true } },
      {
        n: 2,
        id: 'abwesenheiten',
        // die Zahlenreihe unter der Überschrift (Kreis darüber, ohne die Überschrift zu verdecken)
        locator: { css: "xpath=//main//h3[normalize-space()='Abwesenheiten']/following-sibling::div[1]" },
        badge: 'top',
      },
      { n: 3, id: 'team', locator: { role: 'heading', name: 'Geplante Abwesenheiten im Team', exact: true }, badge: 'top' },
    ],
    alt: 'Aufgeklappte Jahresübersicht mit Stunden seit dem 1. Januar, Abwesenheitstagen nach Art und den geplanten Abwesenheiten im Team',
  },

  // ── 3. Zeiterfassung ─────────────────────────────────────────────────────
  {
    id: 'ma-einstempeln',
    persona: 'thomas',
    viewport: 'desktop',
    route: '/',
    crop: { around: ['status', 'einstempeln'], pad: 46 },
    markers: [
      { n: 1, id: 'status', locator: { css: 'main >> text=Nicht eingestempelt >> visible=true' }, badge: 'top' },
      { n: 2, id: 'einstempeln', locator: { role: 'button', name: 'Einstempeln', exact: true, within: 'main' }, badge: 'corner' },
    ],
    alt: 'Stempelkarte auf dem Dashboard mit dem Hinweis „Nicht eingestempelt“ und dem grünen Knopf „Einstempeln“',
  },
  {
    id: 'ma-ausstempeln',
    persona: 'maria',
    viewport: 'desktop',
    route: '/',
    prepare: [
      { click: { role: 'button', name: 'Ausstempeln', exact: true, within: 'main' } },
      { fill: { label: 'Pause (Min.)', within: 'main' }, value: '30' },
    ],
    crop: { around: ['pause', 'jetzt'], pad: 100 },
    markers: [
      { n: 1, id: 'pause', locator: { label: 'Pause (Min.)', within: 'main' }, badge: 'top' },
      { n: 2, id: 'jetzt', locator: { role: 'button', name: 'Jetzt ausstempeln', exact: true, within: 'main' }, badge: 'top' },
      { n: 3, id: 'abbrechen', locator: { role: 'button', name: 'Abbrechen', exact: true, within: 'main' }, badge: 'top' },
    ],
    alt: 'Stempelkarte beim Ausstempeln: Feld „Pause (Min.)“ mit 30 Minuten, daneben „Abbrechen“ und „Jetzt ausstempeln“',
  },
  {
    id: 'ma-eintraege',
    persona: 'maria',
    viewport: 'desktop',
    route: '/time-tracking',
    crop: 'main',
    markers: [
      { n: 1, id: 'tab', locator: { role: 'button', name: 'Einträge', exact: true, within: 'main' }, badge: 'right' },
      { n: 2, id: 'monat', locator: { role: 'button', name: 'Vorheriger Monat', exact: true, within: 'main' }, badge: 'top' },
      { n: 3, id: 'netto', locator: { role: 'columnheader', name: 'Netto', exact: true }, badge: 'top' },
      { n: 4, id: 'aktionen', locator: { role: 'columnheader', name: 'Aktionen', exact: true }, badge: 'top' },
    ],
    alt: 'Zeiterfassung, Tab Einträge: Monatsliste mit Datum, Von, Bis, Pause, Netto und Aktionen, oben der laufende Eintrag von heute',
  },
  {
    id: 'ma-neuer-eintrag',
    persona: 'maria',
    viewport: 'desktop',
    route: '/time-tracking',
    prepare: [{ click: { role: 'button', name: 'Neuer Eintrag', exact: true, within: 'main' } }],
    // ui-17: ab 768 px steht das Formular als Seitenbereich (kein Dialog) über der Liste.
    crop: { mainTo: ['speichern'], pad: 150 },
    markers: [
      { n: 1, id: 'von', locator: { label: 'Von', within: 'main' }, badge: 'top' },
      { n: 2, id: 'bis', locator: { label: 'Bis', within: 'main' }, badge: 'top' },
      { n: 3, id: 'speichern', locator: { role: 'button', name: 'Speichern', exact: true, within: 'main' }, badge: 'top' },
    ],
    alt: 'Formular „Neuer Zeiteintrag“ mit den Feldern Datum, Von, Bis, Pause (Min.) und Notiz sowie dem Knopf „Speichern“',
  },
  {
    id: 'ma-vergangener-tag',
    persona: 'thomas',
    viewport: 'desktop',
    route: '/time-tracking',
    prepare: [
      { click: { role: 'button', name: 'Antrag', exact: true, within: 'main' } },
      // Seed: an diesem Werktag hat Thomas keinen Eintrag (THOMAS_FORGOTTEN_WORKDAY, R19)
      { fill: { label: 'Datum', within: 'dialog' }, value: '{{werktag-4}}' },
      { fill: { label: 'Bis', within: 'dialog' }, value: '16:30' },
      { fill: { label: 'Pause (Min.)', within: 'dialog' }, value: '30' },
      { fill: { label: 'Begründung', within: 'dialog' }, value: 'Einstempeln vergessen – ich war von 8:00 bis 16:30 Uhr in der Praxis.' },
    ],
    crop: 'dialog',
    markers: [
      { n: 1, id: 'datum', locator: { label: 'Datum', within: 'dialog' }, badge: 'top' },
      { n: 2, id: 'von', locator: { label: 'Von', within: 'dialog' }, badge: 'top' },
      { n: 3, id: 'begruendung', locator: { label: 'Begründung', within: 'dialog' }, badge: 'top' },
      { n: 4, id: 'senden', locator: { role: 'button', name: 'Weiter', exact: true, within: 'dialog' }, badge: 'top' },
    ],
    alt: 'Dialog „Änderungsantrag: Neuer Eintrag (vergangener Tag)“ mit Datum, Von, Bis, Pause, Notiz und ausgefüllter Begründung',
  },
  {
    id: 'ma-nicht-angerechnet',
    persona: 'sarah',
    viewport: 'desktop',
    route: '/time-tracking',
    crop: { around: ['zeile'], pad: 32 },
    markers: [
      // Neuester durchgestempelter Tag (die Liste steht absteigend nach Datum): die ganze Tabellenzeile
      { n: 1, id: 'zeile', locator: { css: 'main >> tr:has-text("zwischen den Blöcken nicht angerechnet") >> nth=0' }, badge: 'corner' },
    ],
    alt: 'Zeiteintrag mit Zusatzzeile „gestempelt 08:00–16:00 · angerechnet 5:30 h“ und dem Link „Anrechnung beantragen“',
  },
  {
    id: 'ma-journal',
    persona: 'maria',
    viewport: 'desktop',
    route: '/time-tracking',
    prepare: [
      { click: { role: 'button', name: 'Journal', exact: true, within: 'main' } },
      { waitFor: { role: 'heading', name: 'Mein Journal', exact: true } },
    ],
    crop: 'main',
    markers: [
      { n: 1, id: 'tab', locator: { role: 'button', name: 'Journal', exact: true, within: 'main' }, badge: 'top' },
      { n: 2, id: 'saldo', locator: { role: 'columnheader', name: 'Saldo', exact: true }, badge: 'top' },
      { n: 3, id: 'herunterladen', locator: { role: 'button', name: 'Monatsübersicht als PDF herunterladen', exact: true, within: 'main' }, badge: 'top' },
    ],
    alt: 'Journal in der Zeiterfassung: jeder Tag des Monats mit Art, Von–Bis, Pause, Ist, Soll und Saldo, Urlaubstage blau; oben die Knöpfe zum Herunterladen als PDF, Excel oder ODS',
  },

  // ── 4. Abwesenheiten ─────────────────────────────────────────────────────
  {
    id: 'ma-kalender',
    persona: 'maria',
    viewport: 'desktop',
    route: '/absences',
    crop: 'main',
    markers: [
      // Monat/Jahr ohne Nummer: jede Kreislage verdeckt dort „Kalender“, die Überschrift oder den Pfeil (R20-Rahmen)
      { n: 1, id: 'monat', locator: { role: 'button', name: 'Nächster Monat', exact: true, within: 'main' }, badge: 'right' },
    ],
    alt: 'Abwesenheitskalender des Teams im Monat: farbige Kreise mit Kürzeln, Feiertag und ein verkürzter Tag sind beschriftet',
  },
  {
    id: 'ma-urlaub-planen',
    persona: 'maria',
    viewport: 'desktop',
    route: '/absences',
    prepare: [{ waitFor: { css: 'main [data-testid="vacation-plannable"]' } }],
    crop: { around: ['anspruch', 'verplanbar', 'rest'], pad: 96 },
    markers: [
      { n: 1, id: 'anspruch', locator: { css: 'main section[aria-label^="Urlaub"] dt:has-text("Anspruch")' }, badge: 'top' },
      { n: 2, id: 'gebucht', locator: { css: 'main section[aria-label^="Urlaub"] dt:has-text("Gebucht")' }, badge: 'top' },
      { n: 3, id: 'beantragt', locator: { css: 'main section[aria-label^="Urlaub"] dt:has-text("Beantragt (offen)")' }, badge: 'top' },
      { n: 4, id: 'rest', locator: { css: 'main section[aria-label^="Urlaub"] dt:has-text("Rest nach Buchungen")' }, badge: 'top' },
      { n: 5, id: 'verplanbar', locator: { css: 'main [data-testid="vacation-plannable"]' }, badge: 'top' },
    ],
    alt: 'Karte „Urlaub“ über dem Abwesenheitskalender: Anspruch, gebuchte Tage mit Betriebsferien, offene Anträge, Rest nach Buchungen und „Noch verplanbar“',
  },
  {
    id: 'ma-abwesenheit-eintragen',
    persona: 'maria',
    viewport: 'desktop',
    route: '/absences',
    prepare: [{ click: { role: 'button', name: 'Abwesenheit eintragen', exact: true, within: 'main' } }],
    crop: { around: ['zeitraum', 'speichern'], pad: 72 },
    markers: [
      { n: 1, id: 'zeitraum', locator: { css: 'main >> label:has-text("Zeitraum (mehrere Tage)") >> xpath=..' }, badge: 'top' },
      { n: 2, id: 'datum', locator: { css: 'main form input[type="date"]' } },
      { n: 3, id: 'typ', locator: { css: 'main form select' }, badge: 'top' },
      { n: 4, id: 'speichern', locator: { role: 'button', name: 'Weiter', exact: true, within: 'main' }, badge: 'top' },
    ],
    alt: 'Formular „Abwesenheit eintragen“ mit Zeitraum, Halber Tag, Datum, Typ Urlaub, ausgegrautem Stundenfeld mit Hinweis zum Tagessoll und dem Knopf „Weiter“',
  },
  {
    id: 'ma-halber-tag',
    persona: 'maria',
    viewport: 'desktop',
    route: '/absences',
    prepare: [
      { click: { role: 'button', name: 'Abwesenheit eintragen', exact: true, within: 'main' } },
      { click: { label: 'Halber Tag (zählt als 0,5 Tag)', within: 'main' } },
    ],
    crop: { around: ['halbtag', 'stunden'], pad: 72 },
    markers: [
      { n: 1, id: 'halbtag', locator: { css: 'main >> label:has-text("Halber Tag (zählt als 0,5 Tag)") >> xpath=..' }, badge: 'top' },
      { n: 2, id: 'stunden', locator: { css: 'main form input[type="number"]' }, badge: 'top' },
      { n: 3, id: 'speichern', locator: { role: 'button', name: 'Weiter', exact: true, within: 'main' }, badge: 'top' },
    ],
    alt: 'Formular „Abwesenheit eintragen“ mit Haken bei „Halber Tag (zählt als 0,5 Tag)“ und ausgegrautem Stundenfeld mit dem Hinweis zum halben Tagessoll',
  },
  {
    id: 'ma-loeschung-beantragen',
    persona: 'maria',
    viewport: 'desktop',
    route: '/absences',
    prepare: [{ scrollTo: { css: "main button:has-text('Löschung beantragen') >> visible=true >> nth=0" } }],
    crop: { around: ['knopf'], pad: 520 },
    markers: [
      { n: 1, id: 'knopf', locator: { css: "main button:has-text('Löschung beantragen') >> visible=true >> nth=0" }, badge: 'left' },
    ],
    alt: 'Liste „Meine Abwesenheiten“: an vergangenen Urlaubstagen der Knopf „Löschung beantragen“, an den künftigen Betriebsferien-Tagen kein Knopf',
  },
  {
    id: 'ma-meine-antraege',
    persona: 'maria',
    viewport: 'desktop',
    route: '/absences',
    prepare: [
      { click: { role: 'button', name: 'Meine Anträge', exact: true, within: 'main' } },
      { waitFor: { text: 'Kurzurlaub', within: 'main' } },
    ],
    crop: { around: ['tab', 'karte'], pad: 24 },
    markers: [
      { n: 1, id: 'tab', locator: { role: 'button', name: 'Meine Anträge', exact: true, within: 'main' }, badge: 'right' },
      {
        n: 2,
        id: 'karte',
        locator: { css: "xpath=//main//div[contains(@class,'rounded-xl') and contains(@class,'p-5')][.//text()[contains(.,'Kurzurlaub')]]" },
        badge: 'top',
      },
      { n: 3, id: 'tage', locator: { text: '3 Tage', within: 'main' }, badge: 'right' },
    ],
    alt: 'Tab „Meine Anträge“ mit einem genehmigten Urlaubsantrag über drei Tage und dem Datum, an dem er gestellt wurde',
  },
  // #628: Prüfschritt vor dem Absenden (Seed: Genehmigungspflicht an)
  {
    id: 'ma-pruefen-absenden',
    persona: 'maria',
    viewport: 'desktop',
    route: '/absences',
    prepare: [
      { click: { role: 'button', name: 'Abwesenheit eintragen', exact: true, within: 'main' } },
      { fill: { css: "main form input[type='date']" }, value: '{{montag+42d}}' },
      { click: { role: 'button', name: 'Weiter', exact: true, within: 'main' } },
      { waitFor: { css: "[role='dialog'] dt:has-text('Danach verplanbar')" } },
    ],
    crop: 'dialog',
    markers: [
      { n: 1, id: 'ergebnis', locator: { css: '#request-impact-heading' }, badge: 'top' },
      { n: 2, id: 'zahlen', locator: { css: "[role='dialog'] dt:has-text('Danach verplanbar')" }, badge: 'left' },
      { n: 3, id: 'zurueck', locator: { role: 'button', name: 'Zurück', exact: true, within: 'dialog' }, badge: 'left' },
      { n: 4, id: 'absenden', locator: { role: 'button', name: 'Antrag absenden', exact: true, within: 'dialog' }, badge: 'right' },
    ],
    alt: 'Dialog „Prüfen und absenden“ zu einem Urlaubsantrag: der Satz mit dem Ergebnis, darunter Urlaubskonto, dieser Antrag und „Danach verplanbar“, unten die Knöpfe „Zurück“ und „Antrag absenden“',
  },
  // ── 5. Anträge ───────────────────────────────────────────────────────────
  {
    id: 'ma-antrag-knoepfe',
    persona: 'maria',
    viewport: 'desktop',
    route: '/time-tracking',
    // Ausschnitt um die Aktionen-Spalte: die kleinen Symbole bleiben groß genug zum Erkennen
    crop: { around: ['aendern', 'loeschen'], pad: 120 },
    markers: [
      // Neuester gesperrter Eintrag (Liste absteigend; der heutige oben hat Stift und Papierkorb)
      { n: 1, id: 'aendern', locator: { css: 'main >> button[aria-label^="Änderungsantrag für"] >> nth=0' }, badge: 'top' },
      { n: 2, id: 'loeschen', locator: { css: 'main >> button[aria-label^="Löschantrag für"] >> nth=0' }, badge: 'right' },
    ],
    alt: 'Zeile eines gesperrten Zeiteintrags mit Schloss und den Knöpfen für Änderungsantrag und Löschantrag in der Spalte Aktionen',
  },
  {
    id: 'ma-antrag-aendern',
    persona: 'maria',
    viewport: 'desktop',
    route: '/time-tracking',
    prepare: [
      { click: { css: 'main >> button[aria-label^="Änderungsantrag für"] >> nth=0' } },
      { fill: { label: 'Von', within: 'dialog' }, value: '08:30' },
      { fill: { label: 'Begründung', within: 'dialog' }, value: 'Einstempeln vergessen – ich war ab 8:30 Uhr in der Praxis.' },
    ],
    crop: 'dialog',
    markers: [
      { n: 1, id: 'aktuell', locator: { role: 'heading', name: 'Aktuelle Werte', exact: true }, badge: 'top' },
      { n: 2, id: 'von', locator: { label: 'Von', within: 'dialog' }, badge: 'top' },
      { n: 3, id: 'begruendung', locator: { label: 'Begründung', within: 'dialog' }, badge: 'top' },
      { n: 4, id: 'senden', locator: { role: 'button', name: 'Weiter', exact: true, within: 'dialog' }, badge: 'top' },
    ],
    alt: 'Dialog „Änderungsantrag: Eintrag ändern“: oben die aktuellen Werte des Eintrags, darunter die neuen Werte und die ausgefüllte Begründung',
  },
  {
    id: 'ma-antrag-loeschen',
    persona: 'maria',
    viewport: 'desktop',
    route: '/time-tracking',
    prepare: [
      { click: { css: 'main >> button[aria-label^="Löschantrag für"] >> nth=0' } },
      { fill: { label: 'Begründung', within: 'dialog' }, value: 'Eintrag versehentlich doppelt angelegt.' },
    ],
    crop: 'dialog',
    markers: [
      { n: 1, id: 'eintrag', locator: { role: 'heading', name: 'Eintrag zum Löschen', exact: true }, badge: 'top' },
      { n: 2, id: 'begruendung', locator: { label: 'Begründung', within: 'dialog' }, badge: 'top' },
      { n: 3, id: 'senden', locator: { role: 'button', name: 'Weiter', exact: true, within: 'dialog' }, badge: 'top' },
    ],
    alt: 'Dialog „Änderungsantrag: Eintrag löschen“ mit dem Eintrag, der gelöscht werden soll, und einer ausgefüllten Begründung',
  },
  {
    id: 'ma-antraege-status',
    persona: 'maria',
    viewport: 'desktop',
    route: '/time-tracking?tab=requests',
    prepare: [{ waitFor: { role: 'button', name: 'Zurückziehen', exact: true, within: 'main' } }],
    crop: { around: ['tab', 'karte'], pad: 24 },
    markers: [
      { n: 1, id: 'tab', locator: { role: 'button', name: 'Anträge', exact: true, within: 'main' }, badge: 'top' },
      // Kreis über der Kartenmitte: dort ist rechts neben den Filterknöpfen Platz
      { n: 2, id: 'karte', locator: { css: "xpath=//main//div[contains(@class,'rounded-xl') and contains(@class,'p-6')][.//button[normalize-space()='Zurückziehen']]" }, badge: 'top' },
      { n: 3, id: 'zurueckziehen', locator: { role: 'button', name: 'Zurückziehen', exact: true, within: 'main' }, badge: 'top' },
    ],
    alt: 'Tab „Anträge“ in der Zeiterfassung: offener Änderungsantrag mit aktuellen und gewünschten Werten, Begründung und dem Knopf „Zurückziehen“',
  },
  {
    id: 'ma-antrag-abgelehnt',
    persona: 'thomas',
    viewport: 'desktop',
    route: '/time-tracking?tab=requests',
    prepare: [
      { click: { role: 'button', name: 'Abgelehnt', exact: true, within: 'main' } },
      { waitFor: { text: 'Ablehnungsgrund:', within: 'main' } },
    ],
    // pad 80: der Kreis links neben dem Rahmen des Ablehnungsgrunds (R20) passt ganz hinein (verdeckt sonst „Begründung“)
    crop: { around: ['filter', 'grund'], pad: 80 },
    markers: [
      // Filterknopf „Abgelehnt“ (rechts daneben ist frei); das Kennzeichen „Abgelehnt“ steht dann an jeder Karte
      { n: 1, id: 'filter', locator: { role: 'button', name: 'Abgelehnt', exact: true, within: 'main' }, badge: 'right' },
      { n: 2, id: 'grund', locator: { css: "xpath=//main//div[contains(@class,'bg-red-50')][.//text()[contains(.,'Ablehnungsgrund')]]" }, badge: 'left' },
    ],
    alt: 'Filter „Abgelehnt“ mit einem abgelehnten Änderungsantrag, rotem Kasten „Ablehnungsgrund“ und dem Vermerk, wer ihn wann bearbeitet hat',
  },

  // ── 6. Auf dem Handy ─────────────────────────────────────────────────────
  {
    id: 'ma-handy-start',
    persona: 'maria',
    viewport: 'mobile',
    route: '/',
    // Der Stempel-Knopf heißt erst nach geladenem Stempelstatus „Eingestempelt – …“.
    prepare: [{ waitFor: { role: 'button', name: 'Eingestempelt – Stempeluhr öffnen', exact: true } }],
    crop: 'full',
    markers: [
      { n: 1, id: 'menue', locator: { role: 'button', name: 'Menü öffnen', exact: true }, badge: 'left' },
      { n: 2, id: 'stempel', locator: { role: 'button', name: 'Eingestempelt – Stempeluhr öffnen', exact: true }, badge: 'top' },
      // Die ganze Leiste ist in der Mitte vom Stempel-Knopf verdeckt — Marker auf den ersten Eintrag „Home“.
      // Ecke: am linken Bildrand liegt kein Text der Seite dahinter (über der Mitte stünde „Monatssaldo“).
      { n: 3, id: 'leiste', locator: { role: 'link', name: 'Home', exact: true, within: 'nav' }, badge: 'corner' },
    ],
    alt: 'PraxisZeit auf dem Smartphone: oben das Menü, unten die Leiste mit Home, Journal, Abwes. und Profil, in der Mitte der runde Stempel-Knopf',
  },
  {
    id: 'ma-handy-stempeluhr',
    persona: 'maria',
    viewport: 'mobile',
    route: '/',
    prepare: [
      { click: { role: 'button', name: 'Eingestempelt – Stempeluhr öffnen', exact: true } },
      { waitFor: { text: 'Seit dem Einstempeln', within: 'dialog' } },
    ],
    crop: 'full',
    markers: [
      { n: 1, id: 'uhr', locator: { text: 'Seit dem Einstempeln', within: 'dialog' }, badge: 'left' },
      { n: 2, id: 'ausstempeln', locator: { role: 'button', name: 'Ausstempeln', exact: true, within: 'dialog' }, badge: 'top' },
    ],
    alt: 'Geöffnete Stempeluhr auf dem Smartphone mit laufender Arbeitszeit, Start 07:45, Pause und dem roten Knopf „Ausstempeln“',
  },
  {
    id: 'ma-handy-zeiterfassung',
    persona: 'maria',
    viewport: 'mobile',
    route: '/time-tracking',
    crop: 'full',
    markers: [
      { n: 1, id: 'antrag', locator: { role: 'button', name: 'Antrag', exact: true, within: 'main' }, badge: 'left' },
      { n: 2, id: 'neu', locator: { css: 'main >> button:has(svg.lucide-plus)' }, badge: 'top' },
      { n: 3, id: 'aendern', locator: { css: 'main >> button:has-text("Ändern") >> visible=true >> nth=0' }, badge: 'top' },
    ],
    alt: 'Zeiterfassung auf dem Smartphone: oben die Knöpfe Antrag und Plus, darunter die Einträge als Karten mit Ändern und Löschen',
  },

  // ── 7. Profil ────────────────────────────────────────────────────────────
  {
    id: 'ma-profil',
    persona: 'maria',
    viewport: 'desktop',
    route: '/profile',
    // „Meine Arbeitszeit“ ist mit dem künftigen Verlaufseintrag höher: bis „Weitere Einstellungen“ scrollen
    prepare: [{ scrollTo: { role: 'button', name: 'Weitere Einstellungen', exact: true, within: 'main' } }],
    crop: { around: ['bearbeiten', 'weitere'], pad: 40 },
    markers: [
      { n: 1, id: 'bearbeiten', locator: { role: 'button', name: 'Bearbeiten', exact: true, within: 'main' }, badge: 'top' },
      { n: 2, id: 'passwort', locator: { role: 'button', name: 'Ändern', exact: true, within: 'main' }, badge: 'top' },
      { n: 3, id: 'arbeitszeit', locator: { role: 'heading', name: 'Meine Arbeitszeit', exact: true }, badge: 'top' },
      { n: 4, id: 'weitere', locator: { role: 'button', name: 'Weitere Einstellungen', exact: true, within: 'main' }, badge: 'top' },
    ],
    alt: 'Profilseite mit persönlichen Daten, der Karte „Passwort ändern“, „Meine Arbeitszeit“ und dem Bereich „Weitere Einstellungen“',
  },
  {
    id: 'ma-meine-arbeitszeit',
    persona: 'sarah',
    viewport: 'desktop',
    route: '/profile',
    prepare: [{ scrollTo: { role: 'heading', name: 'Meine Arbeitszeit', exact: true } }],
    crop: { around: ['karte'], pad: 16 },
    markers: [
      // Ecke: der Kreis liegt auf dem Uhr-Symbol, nicht auf der Überschrift
      { n: 1, id: 'karte', locator: { css: "xpath=//main//h2[normalize-space()='Meine Arbeitszeit']/ancestor::div[contains(@class,'rounded-xl')][1]" }, badge: 'corner' },
      // Kreise über der Listenmitte: Überschrift und „Wochenstunden“ stehen links
      { n: 2, id: 'heute', locator: { role: 'list', name: 'Arbeitszeit heute', exact: true }, badge: 'top' },
      { n: 3, id: 'verlauf', locator: { role: 'list', name: 'Verlauf der Arbeitszeit', exact: true }, badge: 'top' },
    ],
    alt: 'Karte „Meine Arbeitszeit“: Arbeitszeit-Blöcke je Wochentag mit Tagessoll, Wochenstunden und darunter der Verlauf der Änderungen',
  },
  {
    id: 'ma-arbeitszeit-wechsel',
    fixture: 'wechsel',
    persona: 'lars',
    viewport: 'desktop',
    route: '/profile',
    prepare: [{ scrollTo: { role: 'list', name: 'Verlauf der Arbeitszeit', exact: true } }],
    crop: { around: ['karte'], pad: 16 },
    markers: [
      { n: 1, id: 'karte', locator: { css: "xpath=//main//h2[normalize-space()='Meine Arbeitszeit']/ancestor::div[contains(@class,'rounded-xl')][1]" }, badge: 'corner' },
      { n: 2, id: 'vermerk', locator: { css: "main p:has-text('Im Wechsel über')" }, badge: 'top' },
      { n: 3, id: 'wochen', locator: { css: "xpath=//main//h3[normalize-space()='Wochen im Wechsel']/.." }, badge: 'top' },
    ],
    alt: 'Karte „Meine Arbeitszeit“ bei Arbeitszeit im Wechsel: Vermerk „Im Wechsel über 2 Wochen – diese Woche: Woche 1 von 2“, die Tage der laufenden Woche und die Liste „Wochen im Wechsel“',
  },
  {
    id: 'ma-passwort-aendern',
    persona: 'maria',
    viewport: 'desktop',
    route: '/profile',
    prepare: [{ click: { role: 'button', name: 'Ändern', exact: true, within: 'main' } }],
    crop: 'main',
    markers: [
      // Die Beschriftungen stehen links über den Feldern; Kreise über der Feldmitte verdecken sie nicht.
      { n: 1, id: 'aktuell', locator: { css: 'main >> input[type="password"] >> nth=0' }, badge: 'top' },
      { n: 2, id: 'neu', locator: { css: 'main >> input[type="password"] >> nth=1' }, badge: 'top' },
      { n: 3, id: 'bestaetigen', locator: { css: 'main >> input[type="password"] >> nth=2' }, badge: 'top' },
    ],
    alt: 'Karte „Passwort ändern“ mit den Feldern Aktuelles Passwort, Neues Passwort und Passwort bestätigen sowie dem Knopf „Speichern“',
  },
  {
    id: 'ma-2fa-einrichten',
    persona: 'maria',
    viewport: 'desktop',
    route: '/profile',
    prepare: [
      // „Weitere Einstellungen“ ist beim Öffnen der Seite schon aufgeklappt
      { click: { role: 'button', name: '2FA aktivieren', exact: true, within: 'main' } },
      { fill: { css: 'main input[placeholder="Ihr aktuelles Passwort"]' }, value: 'Handbuch2026!' },
      { click: { role: 'button', name: 'Weiter', exact: true, within: 'main' } },
      { waitFor: { text: 'Schritt 1: Scannen Sie den QR-Code mit Ihrer Authenticator-App', within: 'main' } },
      // Knöpfe in die Fenstermitte holen: dann stehen QR-Code bis Knöpfe ganz im Fenster
      { scrollTo: { role: 'button', name: 'Bestätigen & 2FA aktivieren', exact: true, within: 'main' } },
    ],
    crop: { around: ['qr', 'code'], pad: 56 },
    markers: [
      { n: 1, id: 'qr', locator: { css: 'main >> svg:has(path) >> xpath=ancestor::div[contains(@class,"bg-white") and contains(@class,"p-3")][1]' }, badge: 'left' },
      // über der Feldmitte: „Schritt 2: …“ steht links
      { n: 2, id: 'code', locator: { css: 'main input[placeholder="000000"]' }, badge: 'top' },
    ],
    alt: 'Einrichtung der Zwei-Faktor-Authentifizierung: QR-Code für die Authenticator-App, Schlüssel zum Abtippen und Feld für den 6-stelligen Code',
  },

  // ── 8. Schichtplan ───────────────────────────────────────────────────────
  {
    id: 'ma-schichtplan',
    persona: 'maria',
    viewport: 'desktop',
    route: '/shift-planning',
    settings: { shift_planning_enabled: true },
    prepare: [{ waitFor: { text: '» Telefondienst bis 9:00', within: 'main' } }],
    // Nur der Hauptbereich: mit Seitenleiste wäre die Schrift im Raster zu klein (Menüpunkt steht im Intro).
    crop: 'main',
    markers: [
      { n: 1, id: 'plan', locator: { role: 'heading', name: 'Wochenplan Praxis', exact: true }, badge: 'right' },
      { n: 2, id: 'pdf', locator: { role: 'button', name: 'PDF', exact: true, within: 'main' }, badge: 'left' },
    ],
    alt: 'Seite Schichtplan: Plan „Wochenplan Praxis“ mit Wochenraster Montag bis Freitag mit den Arbeitsplätzen Anmeldung und Labor und den eingeteilten Personen',
  },
  {
    id: 'ma-einteilung-heute',
    persona: 'maria',
    viewport: 'desktop',
    route: '/',
    settings: { shift_planning_enabled: true },
    prepare: [{ waitFor: { role: 'heading', name: 'Deine Einteilung heute', exact: true } }],
    crop: { around: ['karte'], pad: 24 },
    markers: [
      { n: 1, id: 'karte', locator: { css: "xpath=//main//h3[normalize-space()='Deine Einteilung heute']/ancestor::div[contains(@class,'rounded-2xl')][1]" }, badge: 'corner' },
    ],
    alt: 'Dashboard-Karte „Deine Einteilung heute“ mit Arbeitsplatz, Uhrzeit, Planname und dem Hinweis zur Einteilung',
  },
  // ── #578: Funktionen aus 1.25.0 ────────────────────────────────────────
  {
    id: 'ma-problem-melden',
    persona: 'maria',
    viewport: 'desktop',
    route: '/',
    prepare: [
      { click: { role: 'button', name: 'Hilfe öffnen', exact: true } },
      { click: { role: 'button', name: 'Fehler melden / Feedback', exact: true } },
      { fill: { css: '#fb-title' }, value: 'Stempelkarte zeigt falsche Uhrzeit' },
      { fill: { css: '#fb-desc' }, value: 'Nach dem Einstempeln um 07:45 zeigt die Karte 07:15. Erwartet: 07:45. Rückfragen gern an praxis@beispiel.example' },
      { click: { role: 'button', name: 'Vorschau', exact: true, within: 'dialog' } },
      { waitFor: { css: "[data-testid='feedback-preview-description']" } },
    ],
    // Die Hilfe-Leiste bleibt darunter offen (zweiter Dialog) — Ausschnitt um die Markierungen.
    crop: { around: ['vorschau', 'senden'], pad: 56 },
    markers: [
      { n: 1, id: 'vorschau', locator: { css: "[data-testid='feedback-preview-description']" }, badge: 'left' },
      { n: 2, id: 'senden', locator: { role: 'button', name: 'Senden', exact: true, within: 'dialog' }, badge: 'top' },
    ],
    alt: 'Fenster „Problem melden“ in der Vorschau: Titel und bereinigte Beschreibung (E-Mail-Adresse unkenntlich), darunter Zurück, Als Datei speichern und Senden',
  },
  {
    id: 'ma-kurzhilfe',
    persona: 'maria',
    viewport: 'desktop',
    route: '/',
    prepare: [{ click: { role: 'button', name: 'Hilfe: Überstundenkonto', exact: false } }],
    crop: { around: ['symbol', 'mehr'], pad: 40 },
    markers: [
      { n: 1, id: 'symbol', locator: { role: 'button', name: 'Hilfe: Überstundenkonto', exact: false }, badge: 'left' },
      { n: 2, id: 'mehr', locator: { role: 'link', name: 'Mehr im Handbuch', exact: false }, badge: 'right' },
    ],
    alt: 'Geöffnete Kurzhilfe neben der Kachel Überstundenkonto: kurzer Erklärtext und der Link „Mehr im Handbuch →“',
  },
];

export const mitarbeitende: Handbook = {
  id: 'mitarbeitende',
  title: 'Handbuch für Mitarbeitende',
  lead:
    'So erfassen Sie Ihre Arbeitszeit, behalten Saldo und Urlaub im Blick und tragen Abwesenheiten ein. ' +
    'Jede Aufgabe beginnt mit einer Frage – suchen Sie sich die passende heraus.',
  chapters: [
    // ── 1 ───────────────────────────────────────────────────────────────────
    {
      id: 'anmelden-und-erster-start',
      title: 'Anmelden & erster Start',
      blocks: [
        {
          kind: 'comic',
          scene: 'hero',
          text:
            'PraxisZeit läuft im Browser – am Praxis-PC, am Tablet oder auf dem Smartphone. ' +
            'Sie brauchen nur Ihren **Benutzernamen** und Ihr **Passwort** von Ihrer Verwaltung.',
        },
        {
          kind: 'task',
          id: 'anmelden-mit-passwort',
          title: 'Wie melde ich mich an?',
          intro: 'Öffnen Sie PraxisZeit im Browser unter der Adresse, die Ihnen Ihre Verwaltung genannt hat.',
          shot: 'ma-anmelden',
          steps: [
            { n: 1, text: 'Geben Sie Ihren **Benutzernamen** ein.' },
            { n: 2, text: 'Geben Sie Ihr **Passwort** ein. Das Auge rechts im Feld zeigt es zur Kontrolle an.' },
            { n: 3, text: 'Klicken Sie auf [[Anmelden]]. Sie landen auf dem Dashboard.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Passwort vergessen?** Wenden Sie sich an Ihre Verwaltung. ' +
            'Achten Sie beim Eintippen auf Groß- und Kleinschreibung und die Feststelltaste.',
        },
        {
          kind: 'task',
          id: 'anmelden-mit-2fa',
          title: 'Wie melde ich mich mit Zwei-Faktor-Code an?',
          intro:
            'Nur wenn Sie die Zwei-Faktor-Authentifizierung (2FA) in Ihrem Profil eingeschaltet haben. ' +
            'Dann brauchen Sie zusätzlich den wechselnden 6-stelligen Code aus Ihrer Authenticator-App.',
          steps: [
            { n: 1, text: 'Geben Sie wie gewohnt Benutzername und Passwort ein und klicken Sie auf [[Anmelden]].' },
            { n: 2, text: 'Es erscheint das Feld [[2FA-Code (Authenticator-App)]]. Öffnen Sie Ihre Authenticator-App und tippen Sie den 6-stelligen Code ab.' },
            { n: 3, text: 'Klicken Sie erneut auf [[Anmelden]].' },
          ],
        },
        {
          kind: 'tip',
          tone: 'warn',
          text:
            '**Handy verloren?** Die Verwaltung setzt Ihre 2FA zurück. Danach melden Sie sich nur mit dem Passwort an ' +
            'und richten 2FA im Profil neu ein.',
        },
        {
          kind: 'task',
          id: 'erster-start',
          title: 'Was erscheint beim ersten Anmelden?',
          intro: 'Beim allerersten Anmelden begrüßt Sie PraxisZeit in der Regel mit einem kurzen Überblick – sofern Ihre Praxis das eingeschaltet hat.',
          steps: [
            { n: 1, text: 'Das Fenster [[Willkommen bei PraxisZeit]] zeigt, was Sie in Zeiterfassung, Abwesenheiten, Änderungsanträgen und Profil tun können.' },
            { n: 2, text: 'Klicken Sie auf [[Los geht\'s]]. Das Fenster erscheint danach nicht wieder.' },
          ],
        },
        {
          kind: 'task',
          id: 'seiten-navigation',
          title: 'Wo finde ich was?',
          intro: 'Am PC steht die Navigation links. Auf dem Smartphone liegt sie unten am Bildschirmrand.',
          shot: 'ma-navigation',
          steps: [
            { n: 1, text: '[[Dashboard]]: Ihre Stempelkarte, Saldo und Urlaubskonto auf einen Blick.' },
            { n: 2, text: '[[Zeiterfassung]]: Ihre Zeiteinträge, das Journal und Ihre Anträge.' },
            { n: 3, text: '[[Abwesenheiten]]: Teamkalender, Urlaub und andere Abwesenheiten eintragen.' },
            { n: 4, text: '[[Profil]]: Ihre Daten, Ihre Arbeitszeit, Passwort und 2FA.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            'Unten links in der Seitenleiste: [[Hilfe]] öffnet die Hilfe zur aktuellen Seite; darüber stehen [[Mitarbeiter-Handbuch]] und [[Cheat-Sheet]]. ' +
            '[[Abmelden]] beendet Ihre Sitzung. In der Regel nach 12 Stunden ohne Nutzung meldet PraxisZeit Sie selbst ab, auch wenn die Seite offen bleibt: ' +
            'Beim nächsten Klick erscheint die Anmeldung. Spätestens nach 7 Tagen ist eine neue Anmeldung nötig.',
        },
        {
          kind: 'tip',
          tone: 'info',
          text: 'Das ?-Symbol neben einem Feld erklärt es kurz und führt zum passenden Abschnitt.',
        },
      ],
    },

    // ── 2 ───────────────────────────────────────────────────────────────────
    {
      id: 'dashboard-saldo-urlaub',
      title: 'Dashboard: Saldo, Urlaub, heute',
      blocks: [
        {
          kind: 'comic',
          scene: 'uebersicht',
          text:
            'Das Dashboard ist Ihre Startseite. Es zeigt, ob Sie gerade eingestempelt sind, wie Ihr Saldo steht ' +
            'und wie viele Urlaubstage Ihnen noch bleiben.',
        },
        {
          kind: 'task',
          id: 'dashboard-ueberblick',
          title: 'Was zeigt mir das Dashboard?',
          shot: 'ma-dashboard',
          steps: [
            { n: 1, text: '**Stempelkarte:** ob Sie eingestempelt sind, seit wann und wie viel Zeit seit dem Einstempeln vergangen ist.' },
            { n: 2, text: '**Monatssaldo:** Soll und Ist des laufenden Monats. Das Soll zählt nur bis zum letzten abgeschlossenen Arbeitstag – heute zählt mit, sobald Sie ausgestempelt haben.' },
            { n: 3, text: '**Überstundenkonto:** Ihr kumulierter Saldo über alle Monate. Ist künftiger Überstundenausgleich gebucht, steht darunter „Voraussichtl. Überstunden zum Jahresende“ – sofern Ihre Praxis die Anzeige nicht abgeschaltet hat. Bei Minijobs kann ein gelber Hinweis zum Arbeitszeitkonto dazukommen; er sperrt nichts.' },
            { n: 4, text: '**Urlaubskonto:** Budget, genommene und verbleibende Urlaubstage.' },
            { n: 5, text: '**Urlaubscountdown:** Tage bis zu Ihrem nächsten Urlaub oder zur nächsten Praxisschließung, an der Sie teilnehmen – das frühere Datum zählt. Hat der Urlaub schon begonnen, steht dort „Dein Urlaub läuft!“.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            'Stunden stehen als Stunden:Minuten, z. B. **8:30** für 8 Stunden 30 Minuten. ' +
            'Ein Minus wie **-2:15** heißt: weniger gearbeitet als das Soll. Grün sind Plusstunden, rot Minusstunden.',
        },
        {
          kind: 'tip',
          tone: 'warn',
          text:
            '**Gelber Hinweis im Urlaubskonto:** Im letzten Quartal erinnert PraxisZeit an offenen Urlaub, ' +
            'sobald noch mindestens ein ganzer Urlaubstag offen ist. Hat die Praxis eine Frist eingestellt, steht das Datum dabei, bis wann Sie ihn nehmen sollten. ' +
            'Im neuen Jahr nennt das Urlaubskonto auch offene Tage aus dem Vorjahr. PraxisZeit streicht keinen Urlaub von selbst. ' +
            'Steht dort „davon vor dem Start genommen“, hat die Verwaltung Urlaub nachgetragen, den Sie vor der Einführung von PraxisZeit genommen haben.',
        },
        {
          kind: 'tip',
          tone: 'warn',
          text:
            '**Roter Kasten „Buchung fehlt“:** Er nennt zwei Fälle. „kein Eintrag“: An einem vergangenen Arbeitstag des laufenden Monats ' +
            'steht weder ein Zeiteintrag noch eine Abwesenheit – Feiertage und Tage ohne Tagessoll zählen nicht. Tragen Sie den Tag per Antrag nach, ' +
            'siehe [Vergangenen Tag nachtragen](#vergangenen-tag-nachtragen). „offen seit …“: Ein Eintrag eines früheren Tages hat noch kein Ende. ' +
            'Tragen Sie das Ende per [Änderungsantrag](#aenderungsantrag-stellen) nach.',
        },
        {
          kind: 'task',
          id: 'saldo-je-monat-oder-woche',
          title: 'Wie sehe ich meinen Saldo je Monat oder je Woche?',
          intro: 'Unter den Kacheln steht die Monatsübersicht, die neueste Zeile oben.',
          shot: 'ma-wochenuebersicht',
          steps: [
            { n: 1, text: 'Schalten Sie mit [[Monat]] und [[Woche]] um. Die Wochenansicht zeigt die letzten 8 Kalenderwochen; Ihre Wahl merkt sich der Browser.' },
            { n: 2, text: '**Saldo** je Zeile: Ist minus Soll. So fällt sofort auf, wenn in einer Woche etwas fehlt – etwa ein vergessener Eintrag.' },
            { n: 3, text: '**Überstunden kum.**: der Stand Ihres Überstundenkontos am Ende des Monats bzw. der Woche. Steht darunter „… ausgezahlt“, hat Ihre Praxis Ihnen diese Stunden bezahlt; sie sind vom Konto abgezogen, der Saldo des Monats bleibt.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            'Wie sich Soll, Ist und Saldo zusammensetzen, steht unter ' +
            '[So rechnet PraxisZeit: Monatssoll und Saldo „bis heute“](handbuch:so-rechnet#monatssaldo).',
        },
        {
          kind: 'task',
          id: 'jahresuebersicht-team',
          title: 'Wo sehe ich mein Jahr und die Abwesenheiten im Team?',
          intro: 'Klicken Sie unter der Tabelle auf [[Details anzeigen (Jahresübersicht & Team-Kalender)]]. Ohne Stundenzählung heißt der Knopf [[Details anzeigen (Team-Kalender)]].',
          shot: 'ma-jahresuebersicht',
          steps: [
            { n: 1, text: '**Stunden 01.01. bis heute:** Soll, Ist und Überstunden seit Jahresbeginn, dazu „Übertrag Vorjahr“, wenn es einen gibt.' },
            { n: 2, text: '**Abwesenheiten:** Ihre Tage im laufenden Jahr nach Art – Urlaub, Krank, Fortbildung, Überstundenausgleich, Sonstiges, Bez. Freistellung. Gezählt wird nach Tagen (halber Tag = 0,5), nicht nach Stunden.' },
            { n: 3, text: '**Geplante Abwesenheiten im Team:** wer in den nächsten 3 Monaten fehlt.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Keine Stundenzählung für Sie?** Dann fehlen die Stempelkarte (auf dem Handy mit der Anzeige „x von y h heute“), ' +
            'Monatssaldo und Überstundenkonto – das ist so eingestellt und kein Fehler. Ihr Urlaubskonto wird trotzdem geführt.',
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Hinweis zu Ihrer Arbeitszeit:** Ändert die Verwaltung Ihre Arbeitszeit, steht 30 Tage lang ein Kasten ' +
            'mit der Änderung auf dem Dashboard. Der Link [[Arbeitszeit im Profil ansehen]] führt zu den Details.',
        },
      ],
    },

    // ── 3 ───────────────────────────────────────────────────────────────────
    {
      id: 'zeiterfassung-stempeln-eintraege',
      title: 'Zeiterfassung: stempeln, Pause, Einträge, Journal',
      blocks: [
        {
          kind: 'comic',
          scene: 'stempeln',
          text:
            'Am einfachsten erfassen Sie Ihre Zeit live: morgens einstempeln, abends ausstempeln und die Pause eintragen. ' +
            'Jeder Stempel wird zu einem **Zeiteintrag**.',
        },
        {
          kind: 'task',
          id: 'jetzt-einstempeln',
          title: 'Wie stempele ich ein?',
          intro: 'Die Stempelkarte steht oben auf dem Dashboard.',
          shot: 'ma-einstempeln',
          steps: [
            { n: 1, text: 'Steht dort [[Nicht eingestempelt]], läuft gerade keine Uhr.' },
            { n: 2, text: 'Klicken Sie auf [[Einstempeln]]. Die Uhr läuft und zeigt die Zeit seit dem Einstempeln – ohne Pausenabzug und ohne frühere Einträge des Tages.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Zu kurze Ruhezeit (§ 5 ArbZG):** Liegen zwischen Ihrem letzten Arbeitsende an einem früheren Tag und dem Einstempeln weniger als 11 Stunden, erscheint eine Warnung. Eingestempelt sind Sie trotzdem. ' +
            'Dieselbe Warnung erscheint, wenn Sie einen Eintrag oder Antrag erfassen, der die Ruhezeit zum Vortag oder zum nächsten Arbeitstag unterschreitet – ' +
            'beim Bearbeiten nur, wenn sich Datum oder Zeiten ändern. Sie nennt die Ruhezeit in Stunden:Minuten, z. B. „Nur 10:30 h Ruhezeit seit dem Arbeitsende am …“. Gespeichert wird trotzdem.',
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Nicht über Mitternacht:** Jeder Zeiteintrag gehört zu einem Kalendertag, das Ende ist spätestens 23:59. Arbeiten Sie über Mitternacht, tragen Sie zwei Einträge ein: einen bis 23:59 und einen ab 00:00 am Folgetag. Für den vergangenen Tag geht das per [Antrag](#vergangenen-tag-nachtragen).',
        },
        {
          kind: 'task',
          id: 'ausstempeln-mit-pause',
          title: 'Wie stempele ich aus und trage die Pause ein?',
          intro: 'Klicken Sie auf der Stempelkarte auf [[Ausstempeln]]. Daneben erscheint das Pausenfeld.',
          shot: 'ma-ausstempeln',
          steps: [
            { n: 1, text: 'Tragen Sie in [[Pause (Min.)]] ein, wie viele Minuten Pause Sie heute gemacht haben, z. B. 30.' },
            { n: 2, text: 'Klicken Sie auf [[Jetzt ausstempeln]].' },
            { n: 3, text: 'Verklickt? [[Abbrechen]] schließt das Pausenfeld, die Uhr läuft weiter.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'warn',
          text:
            '**Pflicht-Pause (§ 4 ArbZG):** Bei mehr als 6 Stunden am Tag mindestens 30 Minuten, bei mehr als 9 Stunden ' +
            'mindestens 45 Minuten. Es zählen alle Einträge des Tages zusammen; eine Unterbrechung gilt erst ab 15 Minuten als Pause. ' +
            'Außerdem dürfen Sie nicht länger als 6 Stunden am Stück ohne Pause arbeiten: Wer z. B. 7 Stunden durcharbeitet und erst danach Pause macht, ' +
            'verstößt dagegen – die Pause muss spätestens nach 6 Stunden beginnen. Tragen Sie sie im betroffenen Eintrag ein (eine eingetragene Pause zählt nur für ihren eigenen Eintrag). ' +
            'Reicht die Pause nicht, tragen Sie sie nach – oder begründen, warum sie nicht möglich war (mindestens 10 Zeichen), ' +
            'sofern Ihre Praxis diese Ausnahme erlaubt. Verlangt Ihre Praxis dafür eine Genehmigung, geht die Ausnahme als Antrag an die Verwaltung: ' +
            'Beim Ausstempeln wird der Eintrag trotzdem mit Ihrem Ende geschlossen; ein Eintrag von Hand gilt erst nach der Freigabe.',
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Mehr als 10 Stunden?** Ausstempeln können Sie trotzdem. Läuft Ihr Eintrag schon länger als 10 Stunden, bietet die Karte ein Feld für eine Begründung an (freiwillig, z. B. „Notfall kurz vor Praxisschluss“, keine Gesundheitsangaben). ' +
            'Sie können sie am selben Tag noch in der [[Zeiterfassung]] am Eintrag nachtragen.',
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Vergessen auszustempeln?** PraxisZeit schließt einen offenen Eintrag eines früheren Tages automatisch. ' +
            'Die Stempelkarte bietet dann [[Arbeitsende per Antrag nachtragen]] an – tragen Sie dort Ihr tatsächliches Ende ein. **Bis** ist leer und Pflicht, eine Begründung ist schon eingetragen.',
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Automatisch geschlossen:** Das 23:59, das PraxisZeit dabei setzt, ist kein Stempel; angerechnet wird nur bis zum Ende Ihres letzten Blocks plus Puffer. ' +
            'Stellen Sie den Änderungsantrag stattdessen aus der Liste der Einträge, steht dort zunächst das angerechnete Ende (z. B. 18:15) – ersetzen Sie es durch Ihr tatsächliches. Auch ein tatsächliches Ende um **23:59**, z. B. nach einem Notdienst, können Sie eintragen: ' +
            'Es gilt dann als echter Stempel und wird wie jedes Ende an Ihren Blöcken gekürzt; bis 23:59 angerechnet wird es, wenn die Verwaltung den Eintrag anerkennt. ' +
            '**Ausnahmen:** Hat das automatische Schließen bei Ihnen nichts gekappt (keine Arbeitszeit-Blöcke, Wochenende oder Feiertag, keine Stundenzählung), steht als Ende schon 23:59; ein erneut gespeichertes 23:59 lässt sich dann nicht vom automatischen Wert unterscheiden, und die Kennzeichnung bleibt. An einem Werktag ohne Block zählt der automatisch geschlossene Eintrag 0 h. ' +
            'Ebenso bleibt die Kennzeichnung, wenn Sie genau das angerechnete Ende (z. B. 18:15) eintragen – dann fehlt weiter das tatsächliche Ende. Über die Stempelkarte und bei [[Anrechnung beantragen]] lehnt das Formular ein solches unverändertes Ende gleich ab. ' +
            'Anerkennen kann die Verwaltung einen solchen Eintrag erst, wenn das tatsächliche Ende eingetragen ist.',
        },
        {
          kind: 'task',
          id: 'zeiteintraege-ansehen',
          title: 'Wo sehe ich meine Zeiteinträge?',
          intro: 'Klicken Sie in der Navigation auf [[Zeiterfassung]].',
          shot: 'ma-eintraege',
          steps: [
            { n: 1, text: 'Der Tab [[Einträge]] listet alle Zeiteinträge des Monats, der neueste oben. Ein laufender Eintrag steht als **offen** da.' },
            { n: 2, text: 'Mit den Pfeilen neben dem Monatsnamen blättern Sie zwischen den Monaten.' },
            { n: 3, text: '**Netto** ist die angerechnete Arbeitszeit nach Abzug der Pause.' },
            { n: 4, text: 'Unter **Aktionen** bearbeiten (Stift) oder löschen (Papierkorb) Sie heutige Einträge selbst. Ältere Einträge sind gesperrt (Schloss); für sie stellen Sie einen Änderungs- oder Löschantrag.' },
            { text: 'Kennzeichen in der Liste: „So/FT“ für Arbeit an Sonn- und Feiertagen, „Nacht“ für mehr als 2 Stunden Arbeit zwischen 23 und 6 Uhr.' },
          ],
        },
        {
          kind: 'task',
          id: 'zeiteintrag-heute',
          title: 'Wie trage ich die Zeit für heute von Hand ein?',
          intro:
            'Haben Sie heute nicht gestempelt, klicken Sie oben rechts auf [[Neuer Eintrag]]. ' +
            'Das Formular erscheint über der Liste, das **Datum** ist mit heute vorbelegt.',
          shot: 'ma-neuer-eintrag',
          steps: [
            { n: 1, text: '**Von:** Ihr Arbeitsbeginn, z. B. 08:00.' },
            { n: 2, text: '**Bis:** Ihr Arbeitsende. Es darf nicht in der Zukunft liegen – tragen Sie nur bereits geleistete Zeit ein.' },
            { text: '**Pause (Min.):** Ihre Pause in Minuten, z. B. 30. Unter **Notiz** können Sie etwas anmerken (keine Gesundheitsangaben).' },
            { n: 3, text: 'Klicken Sie auf [[Speichern]].' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            'Einträge desselben Tages dürfen sich nicht überschneiden; aneinanderstoßende Zeiten wie 08:00–12:00 und 12:00–13:00 sind erlaubt. ' +
            'Fehlt die Pflicht-Pause, speichert das Formular nicht und nennt die Regel. Tragen Sie die Pause ein – oder setzen Sie, wenn Ihre Praxis das erlaubt, den Haken bei [[Pflicht-Pause war nicht möglich]] und begründen Sie es.',
        },
        {
          kind: 'tip',
          tone: 'warn',
          text:
            '**Mehr als 10 Stunden am Tag** muss die Verwaltung genehmigen. Das Formular fragt nach einer Begründung (mindestens 10 Zeichen); beim Speichern wird daraus ein Antrag. ' +
            'Der Eintrag gilt erst mit der Genehmigung, den Stand sehen Sie im Tab [[Anträge]]. Auch eine schon gespeicherte Begründung ändern Sie nur per Antrag. Die Begründung dokumentiert die Überschreitung, sie macht sie nicht automatisch zulässig.',
        },
        {
          kind: 'task',
          id: 'vergangenen-tag-nachtragen',
          title: 'Ich habe vergessen zu stempeln – wie trage ich einen vergangenen Tag nach?',
          intro:
            'Vergangene Tage tragen Sie nicht selbst ein, Sie beantragen sie. ' +
            'Klicken Sie in der Zeiterfassung oben rechts auf [[Antrag]] (links neben [[Neuer Eintrag]]).',
          shot: 'ma-vergangener-tag',
          steps: [
            { n: 1, text: 'Wählen Sie das **Datum** des vergessenen Tages.' },
            { n: 2, text: 'Tragen Sie **Von**, **Bis** und **Pause (Min.)** ein.' },
            { n: 3, text: 'Schreiben Sie eine **Begründung** – sie ist Pflicht.' },
            { n: 4, text: 'Klicken Sie auf [[Weiter]], [prüfen Sie die Auswirkung](#pruefen-und-absenden) und klicken Sie auf [[Antrag absenden]]. Die Verwaltung prüft den Antrag; den Stand sehen Sie unter Zeiterfassung → Tab [[Anträge]].' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            'Im **Journal** geht es auch über das **+** in der Zeile des Tages; dort wählen Sie die Art, z. B. Arbeit oder Krank. Fehlt an einem vergangenen Werktag ein Eintrag, ' +
            'zeigt das Dashboard oben den roten Kasten „Buchung fehlt“ mit dem Tag und dem Link [[Zur Zeiterfassung →]].',
        },
        {
          kind: 'task',
          id: 'nicht-angerechnete-zeit',
          title: 'Warum wird ein Teil meiner Zeit nicht angerechnet?',
          intro:
            'Hat Ihre Praxis **Arbeitszeit-Blöcke** für Sie hinterlegt, wird nur die Zeit innerhalb der Blöcke angerechnet – ' +
            'mit einem Puffer (Standard 15 Minuten) an jedem Blockrand. Ihre Blöcke stehen im Profil unter „Meine Arbeitszeit“.',
          shot: 'ma-nicht-angerechnet',
          steps: [
            { n: 1, text: 'In der Zeile des Eintrags steht unter der Uhrzeit eine Zusatzzeile, z. B. „gestempelt 08:00–16:00 · angerechnet 5:30 h · 2:30 h zwischen den Blöcken nicht angerechnet“. Ihre gestempelte Zeit bleibt gespeichert.' },
            { text: 'Haben Sie in dieser Zeit gearbeitet, klicken Sie darunter auf [[Anrechnung beantragen]], begründen Sie kurz und senden Sie den Antrag ab. Die Verwaltung entscheidet.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Nicht angerechnet heißt nicht unbezahlt.** Ob gearbeitete Zeit vergütet wird, entscheidet nicht diese Anrechnung. ' +
            'Maßgeblich ist, ob die Arbeit angeordnet, gebilligt oder geduldet war (§ 611a, § 612 BGB). Sprechen Sie Ihre Verwaltung an oder beantragen Sie die Anrechnung. Hat Ihre Praxis gar keine Blöcke für Sie hinterlegt, ' +
            'zählt Ihre gestempelte Zeit ganz normal. ' +
            'Mehr dazu: [So rechnet PraxisZeit: Arbeitszeit-Blöcke und Kappung](handbuch:so-rechnet#bloecke-kappung).',
        },
        {
          kind: 'tip',
          tone: 'warn',
          text:
            '**Werktag ohne Block = freier Tag:** Sind Blöcke für Sie hinterlegt und haben Sie an einem Werktag (Mo–Fr) keinen Block, stempeln dort aber trotzdem, ' +
            'wird die Zeit gespeichert, aber mit **0 Stunden** angerechnet – auch ein vergessenes Ausstempeln. Haben Sie gearbeitet, ' +
            'beantragen Sie die Anrechnung über [[Anrechnung beantragen]]; angerechnet wird erst, wenn die Verwaltung den Antrag genehmigt und anerkennt oder den Eintrag anerkennt. ' +
            'Am Wochenende und an Feiertagen gelten keine Blöcke – dort wird die ganze Zeit angerechnet.',
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Pause und Lücke:** Die Lücke zwischen zwei Blöcken zählt für die Pausenpflicht (§ 4 ArbZG) als Pause, sobald nach Abzug des Puffers an beiden Rändern mindestens 15 Minuten übrig bleiben. Das gilt nur, wenn sie tatsächlich frei war: ' +
            'Haben Sie ohne Pause durchgestempelt, erinnert „Durchgehend über die Lücke zwischen den Arbeitsblöcken gestempelt – eine Ruhepause ist nicht erfasst“ daran. ' +
            'Tragen Sie dagegen eine Pause ein, obwohl Sie über die Lücke durchgestempelt haben, wird beides abgezogen („Pause in der Lücke wird zusätzlich abgezogen: …“); lag die Pause in der Lücke, setzen Sie die Pause auf 0.',
        },
        {
          kind: 'task',
          id: 'journal-monat',
          title: 'Wie sehe ich meinen Monat Tag für Tag?',
          intro: 'Das Journal zeigt jeden Tag des Monats – Arbeitstage, Wochenenden, Feiertage und Abwesenheiten.',
          shot: 'ma-journal',
          steps: [
            { n: 1, text: 'Klicken Sie in der Zeiterfassung auf den Tab [[Journal]].' },
            { n: 2, text: 'Je Tag stehen Art, Von–Bis, Pause, Ist und Soll; **Saldo** ist die Differenz des Tages.' },
            { text: 'Mit den Pfeilen neben dem Monatsnamen blättern Sie zwischen den Monaten.' },
            { text: 'Administratoren ändern ihre eigenen Einträge hier direkt, siehe [Eigene Zeiten ändern](handbuch:praxisleitung#eigenes-journal).' },
            { n: 3, text: 'Neben **Herunterladen:** laden Sie den angezeigten Monat als [[PDF]], [[Excel]] oder [[ODS]] herunter – dasselbe Monatsblatt, das auch die Praxisleitung exportiert: immer der volle Monat, Ihre Krankheitstage im Klartext. Die Datei gibt es auch für Monate ohne Einträge und für Monate außerhalb Ihres Beschäftigungszeitraums (dann ohne Stunden in den Tageszeilen).' },
          ],
        },
      ],
    },

    // ── 4 ───────────────────────────────────────────────────────────────────
    {
      id: 'urlaub-und-abwesenheit',
      title: 'Urlaub & Abwesenheit: Kalender, Antrag, Halbtag',
      blocks: [
        {
          kind: 'comic',
          scene: 'urlaub',
          text:
            'Urlaub, Krankheit, Fortbildung: Abwesenheiten tragen Sie unter **Abwesenheiten** ein. ' +
            'Verlangt Ihre Praxis eine Genehmigung, geht die Buchung als Antrag an die Verwaltung – außer bei Krank und eigenen Gründen der Praxis.',
        },
        {
          kind: 'task',
          id: 'team-abwesenheitskalender',
          title: 'Wer ist wann abwesend?',
          intro:
            'Klicken Sie in der Navigation auf [[Abwesenheiten]]. Der Tab [[Kalender]] zeigt die Abwesenheiten des ganzen Teams: ' +
            'je Person ein Kreis mit ihrem Kürzel – der Ring ist die Farbe der Person, die Mitte die Art der Abwesenheit.',
          shot: 'ma-kalender',
          steps: [
            { text: 'Mit [[Monat]] und [[Jahr]] wechseln Sie die Ansicht. Hat Ihre Praxis Abteilungen, filtert das Feld „Alle Abteilungen“ den Kalender.' },
            { n: 1, text: 'Mit den Pfeilen neben dem Monatsnamen blättern Sie weiter. Die **Legende** unter dem Kalender erklärt die Farben.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Datenschutz:** Bei Kolleginnen und Kollegen sehen Sie nur Urlaub, Fortbildung und Überstundenausgleich mit ihrer Art. ' +
            'Krankheit, bezahlte Freistellung, Sonstiges und eigene Gründe der Praxis erscheinen neutral als **Abwesend**. ' +
            'Ihre eigenen Abwesenheiten sehen Sie immer mit der echten Art.',
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Verkürzte Tage und Sondertage:** Ein verkürzter Tag steht im Kalender z. B. als „Brückentag: verkürzter Tag (max. 4 h)“. ' +
            'An diesem Tag ist Ihr Tagessoll höchstens so hoch wie angegeben, Urlaub kostet einen halben Tag. ' +
            'Mehr dazu: [So rechnet PraxisZeit: Sondertage und verkürzte Tage](handbuch:so-rechnet#sondertage).',
        },
        {
          kind: 'task',
          id: 'urlaub-planen',
          title: 'Wie viele Urlaubstage kann ich noch verplanen?',
          shot: 'ma-urlaub-planen',
          intro:
            'Über dem Kalender unter [[Abwesenheiten]] steht die Karte **Urlaub** für das angezeigte Jahr. ' +
            'Blättern Sie mit [[Jahr]] und den Pfeilen ins nächste Jahr, um Ihren Urlaub dort zu planen.',
          steps: [
            { n: 1, text: '**Anspruch:** Ihre Urlaubstage im Jahr (auch Tage, die die Verwaltung für dieses Jahr ergänzt hat), darunter ein Übertrag aus dem Vorjahr. Ist das Vorjahr noch nicht abgeschlossen, steht dort der voraussichtliche Rest, z. B. „+ voraussichtlich 1 Tag aus 2026“. Ein Übertrag mit Minus („Minusurlaub“) entsteht, wenn Sie im Vorjahr mehr Urlaub hatten, als Ihnen zustand, etwa durch Betriebsferien.' },
            { n: 2, text: '**Gebucht:** eingetragener und genehmigter Urlaub, darunter die Tage aus **Betriebsferien** und Tage, die Sie vor dem Start von PraxisZeit genommen haben.' },
            { n: 3, text: '**Beantragt (offen):** Urlaubsanträge und Änderungsanträge auf Urlaub, die die Verwaltung noch nicht genehmigt hat.' },
            { n: 4, text: '**Rest nach Buchungen:** Anspruch und Übertrag abzüglich des gebuchten Urlaubs, ohne die offenen Anträge.' },
            { n: 5, text: '**Noch verplanbar:** was nach Buchungen und offenen Anträgen übrig bleibt, einschließlich des voraussichtlichen Rests aus dem Vorjahr. Tage, die Sie schon für das nächste Jahr verplant haben, sind abgezogen und stehen darunter. Ein roter Wert heißt: Sie haben mehr geplant, als Ihnen zusteht.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Urlaub über den Jahreswechsel:** Ihr Resturlaub aus diesem Jahr zählt für das nächste schon vor dem Jahresabschluss mit und wird dort zuerst verbraucht. Jeder Resttag lässt sich nur einmal verplanen. ' +
            'Ein Beispiel: Petra Schulz hat 2026 noch 3 Tage. Sie nimmt den 28. und 29. Dezember frei und beantragt dazu den 5. Januar 2027; dafür zählt der dritte Resttag. ' +
            'Steht dort „Der Rest aus 2026 kommt mit dem Jahresabschluss dazu“, fehlt der Verwaltung noch eine Angabe zu Ihrem Urlaub.',
        },
        {
          kind: 'task',
          id: 'abwesenheit-eintragen',
          title: 'Wie trage ich Urlaub oder eine andere Abwesenheit ein?',
          intro: 'Klicken Sie oben rechts auf [[Abwesenheit eintragen]].',
          shot: 'ma-abwesenheit-eintragen',
          steps: [
            { n: 1, text: 'Mehrere Tage? Setzen Sie den Haken bei [[Zeitraum (mehrere Tage)]]. Wochenenden, Feiertage und Ihre freien Tage werden ausgelassen.' },
            { n: 2, text: 'Wählen Sie das **Datum** – beim Zeitraum **Von** und **Bis** (höchstens ein Jahr; Längeres in zwei Einträgen).' },
            { n: 3, text: 'Wählen Sie den **Typ**: Urlaub, Krank, Fortbildung (außer Haus), Überstundenausgleich, Sonstiges – oder einen eigenen Grund Ihrer Praxis.' },
            { text: 'Das Feld **Stunden** bleibt ausgegraut: Gebucht wird Ihr Tagessoll laut Vertrag („Es wird das Tagessoll laut Vertrag gebucht“). Nur beim Überstundenausgleich füllen Sie es aus.' },
            { n: 4, text: 'Klicken Sie auf [[Speichern]]. Urlaubstage gehen automatisch von Ihrem Budget ab. Verlangt Ihre Praxis eine Genehmigung, wird aus Urlaub, Fortbildung, Überstundenausgleich und Sonstiges ein Antrag; der Knopf heißt dann wie im Bild [[Weiter]] und zeigt Ihnen zuerst die Auswirkung, siehe [Prüfen und absenden](#pruefen-und-absenden). Gebucht wird erst, wenn die Verwaltung ihn genehmigt. Krank und eigene Gründe werden sofort gebucht.' },
            { text: '**Reicht der Urlaub nicht,** nennt die Meldung das Jahr, die verfügbaren Tage und die Tage, die etwas kosten. Kürzen Sie den Zeitraum oder stellen Sie zwei Anträge.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Stunden** sind bei allen Arten außer **Überstundenausgleich** gesperrt – gebucht wird Ihr Tagessoll. Beim Überstundenausgleich ' +
            'tragen Sie einen Wert über 0 ein. Für Ihr Überstundenkonto zählt trotzdem immer der ganze Tag: Es sinkt um das Tagessoll, auch wenn Sie weniger Stunden eintragen.',
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Schon Zeit erfasst?** Haben Sie an einem der Tage (z. B. heute) schon gestempelt, ersetzt die Abwesenheit diese Zeiteinträge. ' +
            'Ist ein Eintrag dieses Tages von der Verwaltung anerkannt, geht das nicht – dann trägt die Verwaltung die Abwesenheit ein (siehe unten). ' +
            'Haben Sie nur einen Teil des Tages gearbeitet und waren dann krank, bitten Sie die Verwaltung, den Rest des Tages einzutragen: ' +
            'Dann bleibt Ihr Eintrag stehen, und die Abwesenheit füllt nur den nicht gearbeiteten Rest Ihres Tagessolls auf. ' +
            'Ändert sich danach die Arbeitszeit des Tages (Bearbeiten, Ausstempeln, Antrag), passt PraxisZeit diesen Rest an.',
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Krank im Urlaub:** Melden Sie sich für Tage krank, an denen schon Urlaub gebucht ist, fragt der Dialog „Krankmeldung im Urlaub“ nach. Mit [[Urlaub zurückerstatten]] werden die Tage als Krank gebucht, und Sie bekommen die Urlaubstage zurück. Liegt der Tag in der Vergangenheit, wenden Sie sich an die Verwaltung.',
        },
        {
          kind: 'tip',
          tone: 'warn',
          text:
            '**Vergangene Tage nur per Antrag:** Liegt das Datum in der Vergangenheit, ist [[Speichern]] gesperrt. ' +
            'Stellen Sie den Antrag in Zeiterfassung → [[Journal]] über das **+** in der Zeile des Tages: Wählen Sie die Art – Arbeit, Krank, Fortbildung, ÜSt-Ausgleich, Sonstiges oder einen eigenen Grund Ihrer Praxis –, geben Sie eine Begründung ein, klicken Sie auf [[Weiter]] und nach dem Prüfen auf [[Antrag absenden]]. Daraus wird ein Änderungsantrag. ' +
            'Stunden brauchen Sie bei einer Abwesenheit nicht einzutragen, gebucht wird das Tagessoll. Urlaub geht dort nicht; an Wochenenden und Feiertagen gibt es nur Arbeit. Das **+** steht an vergangenen Tagen ohne Eintrag und ohne Abwesenheit.',
        },
        {
          kind: 'tip',
          tone: 'warn',
          text:
            '**Tag mit anerkanntem Zeiteintrag:** Liegt an einem der Tage ein Zeiteintrag, den die Verwaltung anerkannt hat, lehnt PraxisZeit die Buchung ab und nennt den Tag, ' +
            'z. B. „Am 05.10.2026 gibt es einen anerkannten Zeiteintrag – bitte an die Verwaltung wenden.“ Die Verwaltung trägt die Abwesenheit für diesen Tag ein; die übrigen Tage können Sie getrennt buchen.',
        },
        {
          kind: 'task',
          id: 'halben-tag-urlaub',
          title: 'Wie nehme ich einen halben Tag Urlaub?',
          intro: 'Wie oben über [[Abwesenheit eintragen]] – für einen einzelnen Tag.',
          shot: 'ma-halber-tag',
          steps: [
            { n: 1, text: 'Setzen Sie den Haken bei [[Halber Tag (zählt als 0,5 Tag)]]. Er steht nur bei einem einzelnen Tag bereit, nicht bei Krank oder Überstundenausgleich.' },
            { n: 2, text: 'Das Feld **Stunden** bleibt ausgegraut („Halber Tag: 0,5 × Tagessoll wird automatisch gebucht“): Gebucht wird das halbe Tagessoll.' },
            { n: 3, text: 'Wählen Sie Datum und Typ und klicken Sie auf [[Speichern]] (mit Genehmigungspflicht auf [[Weiter]], dann auf [[Antrag absenden]]). Vom Urlaubskonto gehen 0,5 Tage ab.' },
          ],
        },
        {
          kind: 'task',
          id: 'urlaubsantrag-status',
          title: 'Wie stelle ich einen Urlaubsantrag, und wo sehe ich, ob er genehmigt ist?',
          intro:
            'Verlangt Ihre Praxis eine Genehmigung, tragen Sie den Urlaub wie oben ein. Nach [[Weiter]] und [[Antrag absenden]] erscheint ' +
            '„Antrag gestellt – wartet auf Genehmigung“, und die Seite wechselt zum Tab [[Meine Anträge]]. Ohne Genehmigungspflicht gibt es diesen Tab nicht.',
          shot: 'ma-meine-antraege',
          steps: [
            { n: 1, text: 'Unter [[Meine Anträge]] stehen alle Ihre Anträge: Urlaub, Fortbildung, Überstundenausgleich und Sonstiges.' },
            { n: 2, text: 'Jeder Antrag steht als Karte mit seinem Status – **Offen**, **Genehmigt**, **Abgelehnt** (mit Ablehnungsgrund) oder **Zurückgezogen** – und dem Datum, an dem er gestellt wurde.' },
            { n: 3, text: 'Neben dem Zeitraum steht, wie viele Tage der Antrag kostet. Es zählen nur Ihre Arbeitstage; ein halber Tag zählt 0,5.' },
          ],
        },
        {
          kind: 'task',
          id: 'pruefen-und-absenden',
          title: 'Was zeigt mir „Prüfen und absenden“ vor dem Antrag?',
          intro:
            'Vor jedem Antrag rechnet PraxisZeit aus, was er ändert – bei Urlaub, Überstundenausgleich, Fortbildung und Sonstigem ebenso wie bei Änderungs- und Löschanträgen. ' +
            'Klicken Sie im Formular auf [[Weiter]]. Noch ist nichts gesendet.',
          shot: 'ma-pruefen-absenden',
          steps: [
            { n: 1, text: 'Der erste Satz nennt das Ergebnis, z. B. „Danach ist 2026 noch 1 Tag verplanbar.“ oder „Danach ist Ihr Überstundenkonto mit 4:00 h im Minus.“' },
            { n: 2, text: 'Darunter stehen die Zahlen: gezählte Tage, Urlaub je Jahr, Überstundenkonto. „Aus Betriebsferien frei“ sind Schließtage, die Ihre Praxis dafür als Überstundenausgleich statt als Urlaub bucht. Bei einem Änderungsantrag sehen Sie Ist-Zeit, Konto und Urlaub **vorher** und **danach** und die Zeiteinträge, die dabei gelöscht werden.' },
            { n: 3, text: '[[Zurück]] führt ins Formular; Ihre Eingaben bleiben stehen.' },
            { n: 4, text: 'Erst [[Antrag absenden]] schickt den Antrag an die Verwaltung.' },
            { text: '**Gelbe Hinweise** sperren nichts, etwa ein Überstundenkonto im Minus oder heute schon erfasste Zeiten, die die Genehmigung löscht. Steht dort „Kann so nicht genehmigt werden“, nennt der Satz den Grund; ändern Sie den Antrag dann besser.' },
            { text: 'Die Zahlen gelten für den Moment. Die Verwaltung prüft beim Genehmigen erneut.' },
            { text: '**Auswirkung lässt sich nicht berechnen?** Klicken Sie auf [[Erneut prüfen]] oder senden Sie den Antrag mit [[Trotzdem absenden]] ohne Vorschau.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Jahr schon abgeschlossen?** Verlangt Ihre Praxis eine Genehmigung, können Sie für heute und künftige Tage trotzdem einen Urlaubsantrag stellen. Für vergangene Tage wenden Sie sich an die Verwaltung.',
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Ändern, zurückziehen oder stornieren:** Einen offenen Antrag ändern Sie mit dem Stift [[Antrag bearbeiten]]; vor dem Speichern sehen Sie wieder die Auswirkung. Unter [[Meine Anträge]] steht neben einem offenen Antrag das Löschen-Symbol [[Antrag zurückziehen]], ' +
            'neben einem genehmigten Antrag, der noch nicht begonnen hat, [[Urlaub stornieren]] (der Knopf heißt bei jeder Art so). Bestätigen Sie jeweils im Dialog.',
        },
        {
          kind: 'task',
          id: 'abwesenheit-loeschen',
          title: 'Wie lösche ich eine eingetragene Abwesenheit?',
          intro: 'Unter dem Kalender stehen Ihre Abwesenheiten des Jahres als Liste. Was in der Spalte **Aktionen** steht, hängt vom Tag ab.',
          shot: 'ma-loeschung-beantragen',
          steps: [
            { text: '**Heute oder später:** Klicken Sie in der Zeile auf [[Löschen]] und bestätigen Sie im Dialog.' },
            { n: 1, text: '**Vergangener Tag:** Dort steht [[Löschung beantragen]]. Es öffnet sich der Dialog „Änderungsantrag: Löschung beantragen“ mit der Abwesenheit.' },
            { text: 'Geben Sie die **Begründung** an, klicken Sie auf [[Weiter]] und nach dem Prüfen auf [[Antrag absenden]]. Erst wenn die Verwaltung genehmigt, wird die Abwesenheit gelöscht; den Stand sehen Sie unter Zeiterfassung → Tab [[Anträge]].' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            'Im **Journal** geht es genauso: Neben der Abwesenheit eines vergangenen Tages steht der Papierkorb **Löschung beantragen**.',
        },
        {
          kind: 'tip',
          tone: 'warn',
          text:
            '**Betriebsferien-Tage** ändert nur die Verwaltung – dort steht kein Knopf. Genehmigten Urlaub, der noch nicht begonnen hat, nehmen Sie mit [[Urlaub stornieren]] unter [[Meine Anträge]] zurück. ' +
            'Ebenfalls nicht selbst löschen können Sie Urlaub bei eingeschalteter Genehmigungspflicht, andere Abwesenheiten aus einem genehmigten Antrag (auch dafür: [[Urlaub stornieren]]), Abwesenheiten, die die Verwaltung für Sie eingetragen hat, und Tage eines abgeschlossenen Jahres – wenden Sie sich dann an Ihre Verwaltung.',
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**So zählt Urlaub:** Ein freier Arbeitstag ist genau 1 Urlaubstag – egal, wie viele Stunden Sie an dem Tag arbeiten würden. ' +
            'Eine freie Woche kostet so viele Tage, wie sie Tage mit Tagessoll hat: Arbeiten Sie Montag bis Mittwoch, sind es 3. ' +
            'Kostet sie bei Ihnen 5 Tage, obwohl Sie an weniger Tagen arbeiten, ist Ihre Arbeitszeit noch gleichmäßig auf alle Werktage hinterlegt – sprechen Sie die Verwaltung an. Ohne Stundenzählung zählt immer jeder Werktag. **Betriebsferien** trägt PraxisZeit automatisch für Sie ein. ' +
            'Wird ein gebuchter Urlaubstag nachträglich zum Feiertag, kostet er keinen Urlaubstag mehr; er bleibt im Kalender stehen. ' +
            'Mehr dazu: [So rechnet PraxisZeit: Urlaubskonto](handbuch:so-rechnet#urlaubskonto) und [So rechnet PraxisZeit: Betriebsferien](handbuch:so-rechnet#betriebsferien).',
        },
      ],
    },

    // ── 5 ───────────────────────────────────────────────────────────────────
    {
      id: 'antraege-korrektur-loeschung',
      title: 'Anträge: Korrektur, Löschung, Status, zurückziehen',
      blocks: [
        {
          kind: 'comic',
          scene: 'antrag',
          text:
            'Heutige Zeiteinträge ändern Sie selbst. Ab dem nächsten Tag ist ein Eintrag gesperrt – dann beantragen Sie die Korrektur oder Löschung, ' +
            'und die Verwaltung entscheidet. So bleibt jede Änderung nachvollziehbar (§ 16 ArbZG).',
        },
        {
          kind: 'task',
          id: 'antrag-wann-noetig',
          title: 'Wann brauche ich einen Antrag?',
          intro:
            'In Zeiterfassung → Tab [[Einträge]] zeigt die Spalte **Aktionen**, was Sie tun können: Bei heutigen Einträgen stehen Stift und Papierkorb – ' +
            'Sie bearbeiten oder löschen selbst. Bei älteren Einträgen steht ein Schloss, daneben zwei Antragsknöpfe.',
          shot: 'ma-antrag-knoepfe',
          steps: [
            { n: 1, text: '**Änderungsantrag stellen** (Blatt mit Stift): Zeiten, Pause oder Datum eines gesperrten Eintrags korrigieren.' },
            { n: 2, text: '**Löschantrag stellen** (Papierkorb neben dem Schloss): einen gesperrten Eintrag ganz entfernen lassen.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            'Ganz vergessen zu stempeln? Für einen vergangenen Tag ohne Eintrag gibt es oben rechts den Knopf [[Antrag]] – ' +
            'siehe [Vergangenen Tag nachtragen](#vergangenen-tag-nachtragen).',
        },
        {
          kind: 'task',
          id: 'aenderungsantrag-stellen',
          title: 'Wie korrigiere ich einen älteren Eintrag?',
          intro: 'Klicken Sie in der Zeile des Eintrags auf **Änderungsantrag stellen**. Es öffnet sich der Dialog „Änderungsantrag: Eintrag ändern“.',
          shot: 'ma-antrag-aendern',
          steps: [
            { n: 1, text: '**Aktuelle Werte** zeigt, was heute gespeichert ist.' },
            { n: 2, text: 'Darunter tragen Sie die richtigen Werte ein: **Datum**, **Von**, **Bis**, **Pause (Min.)** und bei Bedarf eine **Notiz**. Im Beispiel wird nur der Beginn korrigiert.' },
            { n: 3, text: 'Schreiben Sie eine **Begründung** – sie ist Pflicht.' },
            { n: 4, text: 'Klicken Sie auf [[Weiter]], [prüfen Sie die Auswirkung](#pruefen-und-absenden) und klicken Sie auf [[Antrag absenden]]. Der Eintrag bleibt unverändert, bis die Verwaltung den Antrag genehmigt.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'warn',
          text:
            '**Pflicht-Pause nicht möglich? (§ 4 ArbZG)** Erfüllen die neuen Zeiten die Pausenregel nicht, erscheint das Feld ' +
            '[[Pflicht-Pause war nicht möglich – Begründung]]. Begründen Sie dort (mindestens 10 Zeichen) und klicken Sie erneut auf ' +
            '[[Weiter]]. Hat Ihre Praxis diese Ausnahme abgeschaltet, fehlt das Feld – tragen Sie dann die Pause ein.',
        },
        {
          kind: 'tip',
          tone: 'warn',
          text:
            '**Mehr als 10 Stunden am Tag? (§ 3 ArbZG)** Dann erscheint nach [[Weiter]] das Feld [[Begründung für mehr als 10 Stunden]]. ' +
            'Schreiben Sie, warum es so war (mindestens 10 Zeichen, z. B. „Notfall kurz vor Praxisschluss“, keine Gesundheitsangaben), und klicken Sie erneut auf [[Weiter]]. Ob die Zeit so übernommen wird, entscheidet die Verwaltung.',
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Sonn- oder Feiertag (§ 10 ArbZG):** Liegt das Datum auf einem Sonntag oder Feiertag, fragt der Antrag zusätzlich nach dem ' +
            '[[Ausnahmegrund (§10 ArbZG)]], z. B. „Notdienst“. Er wird mit der Genehmigung am Eintrag gespeichert.',
        },
        {
          kind: 'task',
          id: 'loeschantrag-stellen',
          title: 'Wie lasse ich einen falschen Eintrag löschen?',
          intro: 'Klicken Sie in der Zeile des Eintrags auf **Löschantrag stellen**. Es öffnet sich der Dialog „Änderungsantrag: Eintrag löschen“.',
          shot: 'ma-antrag-loeschen',
          steps: [
            { n: 1, text: '**Eintrag zum Löschen** zeigt Datum, Von, Bis und Pause des Eintrags. Prüfen Sie, ob es der richtige ist.' },
            { n: 2, text: 'Schreiben Sie eine **Begründung**.' },
            { n: 3, text: 'Klicken Sie auf [[Weiter]], [prüfen Sie die Auswirkung](#pruefen-und-absenden) und klicken Sie auf [[Antrag absenden]]. Gelöscht wird erst, wenn die Verwaltung genehmigt.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Heutiger Eintrag am falschen Tag?** Beim Bearbeiten bleibt das Datum fest. Löschen Sie den heutigen Eintrag und beantragen Sie ' +
            'den richtigen Tag über den Knopf [[Antrag]].',
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Schloss schon heute?** Dann hat die Verwaltung die ganze gestempelte Zeit dieses Eintrags anerkannt ' +
            '(„Anerkannter Eintrag – Änderung per Änderungsantrag oder über die Verwaltung“). Ändern oder löschen Sie ihn auch heute per Antrag.',
        },
        {
          kind: 'task',
          id: 'antrag-status',
          title: 'Wo sehe ich, ob mein Antrag genehmigt ist – und wie ziehe ich ihn zurück?',
          intro: 'Klicken Sie in der Zeiterfassung auf den Tab [[Anträge]]. Darunter stehen unter **Änderungsanträge** alle Ihre Anträge, der neueste oben.',
          shot: 'ma-antraege-status',
          steps: [
            { n: 1, text: 'Der Tab [[Anträge]] öffnet die Liste.' },
            { text: 'Mit [[Alle]], [[Offen]], [[Genehmigt]] und [[Abgelehnt]] filtern Sie nach Status.' },
            { n: 2, text: 'Jeder Antrag ist eine Karte: oben Status (**Offen**, **Genehmigt** oder **Abgelehnt**), Art (**Neuer Eintrag**, **Änderung** oder **Löschung**) und wann Sie ihn gestellt haben; darunter **Aktuell** und **Gewünscht** sowie Ihre Begründung.' },
            { n: 3, text: 'Solange ein Antrag **Offen** ist, steht rechts [[Zurückziehen]]. Bestätigen Sie im Dialog „Antrag zurückziehen“ – der Antrag verschwindet aus der Liste.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            'Genehmigte oder abgelehnte Anträge lassen sich nicht zurückziehen. Bei einem Antrag aus [[Anrechnung beantragen]] steht zusätzlich ' +
            '„Anrechnung beantragt“; nach der Genehmigung „anerkannt“ oder „ohne Anerkennen genehmigt“.',
        },
        {
          kind: 'task',
          id: 'antrag-abgelehnt',
          title: 'Mein Antrag wurde abgelehnt – warum?',
          intro: 'Die Verwaltung gibt bei jeder Ablehnung einen Grund an.',
          shot: 'ma-antrag-abgelehnt',
          steps: [
            { n: 1, text: 'Klicken Sie im Tab [[Anträge]] auf den Filter [[Abgelehnt]].' },
            { n: 2, text: 'Der rote Kasten **Ablehnungsgrund** sagt, was fehlt. Darunter steht, wer den Antrag wann bearbeitet hat.' },
            { text: 'Ist der Grund behoben, stellen Sie einen neuen Antrag – oder sprechen Sie die Verwaltung an.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Anträge auf Urlaub und andere künftige Abwesenheiten** stehen nicht hier, sondern unter Abwesenheiten → [[Meine Anträge]] – ' +
            'siehe [Urlaubsantrag und Status](#urlaubsantrag-status).',
        },
      ],
    },

    // ── 6 ───────────────────────────────────────────────────────────────────
    {
      id: 'auf-dem-handy',
      title: 'Auf dem Handy: Stempel-Knopf, untere Leiste',
      blocks: [
        {
          kind: 'comic',
          scene: 'handy',
          text:
            'PraxisZeit läuft auch im Browser Ihres Smartphones – ohne eigene App. Auf dem schmalen Bildschirm sitzt die Navigation unten, ' +
            'und der runde Stempel-Knopf liegt in der Mitte, gut mit dem Daumen erreichbar.',
        },
        {
          kind: 'task',
          id: 'handy-navigation',
          title: 'Wie finde ich mich auf dem Smartphone zurecht?',
          shot: 'ma-handy-start',
          steps: [
            { n: 1, text: 'Oben rechts öffnet das **Menü** (drei Striche) die ganze Navigation – auch Hilfe, Handbuch und Abmelden.' },
            { n: 2, text: 'Der runde **Stempel-Knopf** in der Mitte der unteren Leiste öffnet die Stempeluhr. Grün mit Uhr heißt: Sie sind eingestempelt.' },
            { n: 3, text: 'Die **untere Leiste**: [[Home]] (Dashboard), [[Journal]] (Zeiterfassung, Tab Journal), [[Abwes.]] (Abwesenheiten) und [[Profil]].' },
            { text: 'Das Dashboard zeigt auf dem Handy außerdem „x von y h heute“ (angerechnete Zeit und Tagessoll) und die Karte **Letzte Einträge**; [[Alle anzeigen →]] öffnet die Zeiterfassung.' },
          ],
        },
        {
          kind: 'task',
          id: 'handy-stempeln',
          title: 'Wie stempele ich auf dem Smartphone ein und aus?',
          intro: 'Tippen Sie auf den runden Stempel-Knopf. Von unten fährt die Stempeluhr herein.',
          shot: 'ma-handy-stempeluhr',
          steps: [
            { n: 1, text: 'Die große Uhr zeigt die Zeit **Seit dem Einstempeln**, darunter **Start** und **Pause**.' },
            { n: 2, text: 'Tippen Sie auf [[Einstempeln]] bzw. [[Ausstempeln]]. Beim Ausstempeln erscheint das Feld **Pause (Minuten)** – tragen Sie Ihre Pause ein und tippen Sie auf [[Jetzt ausstempeln]].' },
            { text: '[[Abbrechen]] schließt das Pausenfeld, das **X** oben rechts die Stempeluhr.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            'Es gelten dieselben Regeln wie am PC – auch die Pflicht-Pause nach § 4 ArbZG, siehe [Ausstempeln mit Pause](#ausstempeln-mit-pause). ' +
            'Führt Ihre Praxis für Sie keine Stundenzählung, fehlt der Stempel-Knopf.',
        },
        {
          kind: 'task',
          id: 'handy-zeiterfassung',
          title: 'Wie trage ich auf dem Smartphone Zeiten nach oder korrigiere sie?',
          intro: 'Öffnen Sie über das Menü die **Zeiterfassung**. Die Einträge stehen dort als Karten, der neueste oben.',
          shot: 'ma-handy-zeiterfassung',
          steps: [
            { n: 1, text: '[[Antrag]]: einen vergangenen Tag ohne Eintrag beantragen.' },
            { n: 2, text: 'Das **Plus** öffnet das Formular für einen neuen Eintrag von heute. Es fährt von unten herein.' },
            { n: 3, text: 'Bei gesperrten Einträgen (Schloss neben dem Datum) stellt [[Ändern]] einen Änderungsantrag und [[Löschen]] einen Löschantrag. Heutige Einträge haben [[Bearbeiten]] und [[Löschen]].' },
          ],
        },
        {
          kind: 'task',
          id: 'handy-qr-code',
          title: 'Wie öffne ich PraxisZeit schnell auf dem Smartphone?',
          intro: 'Sie müssen die Adresse nicht abtippen.',
          steps: [
            { n: 1, text: 'Öffnen Sie PraxisZeit am PC und klicken Sie auf der Anmeldeseite auf [[Auf dem Smartphone öffnen (QR-Code)]].' },
            { n: 2, text: 'Scannen Sie den QR-Code mit der Kamera Ihres Smartphones. Der Browser öffnet dieselbe Anmeldeseite.' },
            { n: 3, text: 'Melden Sie sich wie gewohnt mit Benutzername und Passwort an.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            'Der QR-Code öffnet nur die Seite, er meldet Sie nicht an. Ihr Smartphone muss im selben Netz sein wie der Server (meist das Praxis-WLAN). ' +
            'Bei einem selbst ausgestellten Zertifikat bestätigen Sie die Sicherheitswarnung einmal.',
        },
        {
          kind: 'task',
          id: 'als-app-installieren',
          title: 'Kann ich PraxisZeit wie eine App auf den Startbildschirm legen?',
          intro: 'Ja, auf unterstützten Geräten.',
          steps: [
            { n: 1, text: '**Android (Chrome):** Menü des Browsers → „Zum Startbildschirm hinzufügen“.' },
            { n: 2, text: '**iPhone (Safari):** Teilen-Symbol → „Zum Home-Bildschirm“.' },
          ],
        },
      ],
    },

    // ── 7 ───────────────────────────────────────────────────────────────────
    {
      id: 'profil-passwort-2fa',
      title: 'Profil, Passwort, 2FA',
      blocks: [
        {
          kind: 'comic',
          scene: 'zweifaktor',
          text:
            'Im **Profil** stehen Ihre Daten und Ihre Arbeitszeit. Dort ändern Sie Ihr Passwort und schützen Ihr Konto auf Wunsch zusätzlich ' +
            'mit einem Code aus einer Authenticator-App.',
        },
        {
          kind: 'task',
          id: 'profil-ueberblick',
          title: 'Was steht in meinem Profil, und was kann ich selbst ändern?',
          intro: 'Klicken Sie in der Navigation auf [[Profil]].',
          shot: 'ma-profil',
          steps: [
            { n: 1, text: '[[Bearbeiten]]: Vorname, Nachname und E-Mail ändern und mit [[Speichern]] übernehmen. Auch interne Adressen wie name@praxis.local gehen. Ein Profilbild setzen Sie per Klick auf das runde Bild.' },
            { n: 2, text: '**Passwort ändern** → [[Ändern]], siehe unten.' },
            { n: 3, text: '**Meine Arbeitszeit**: Ihre heute gültige Arbeitszeit, siehe unten.' },
            { n: 4, text: '**Weitere Einstellungen** (aufgeklappt): Zwei-Faktor-Authentifizierung, **Kalenderfarbe** für den Teamkalender und **Meine Daten exportieren** ([[JSON herunterladen]]): eine Datei mit Ihren Stammdaten, Zeiteinträgen, Abwesenheiten, Anträgen, Ihrem Änderungsprotokoll, Ihren Jahresüberträgen, ergänztem Urlaub, Urlaub vor dem Start und ausgezahlten Stunden.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            'Benutzername, Rolle, Urlaubstage und Ihre Arbeitszeit legt die Verwaltung fest. Fehlt dort etwas oder stimmt es nicht, sprechen Sie sie an.',
        },
        {
          kind: 'task',
          id: 'meine-arbeitszeit',
          title: 'Wo sehe ich meine Arbeitszeit und wann sie sich geändert hat?',
          shot: 'ma-meine-arbeitszeit',
          steps: [
            { n: 1, text: 'Die Karte **Meine Arbeitszeit** im Profil.' },
            { n: 2, text: 'Je Wochentag Ihre **Arbeitszeit-Blöcke** und Ihr **Tagessoll**, darunter Ihre **Wochenstunden**. Sind keine Blöcke hinterlegt, steht „–“ statt der Zeiten.' },
            { n: 3, text: 'Der **Verlauf** listet jede Änderung mit dem Datum, ab dem sie gilt.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            'Ändert die Verwaltung Ihre Arbeitszeit, kündigt das Dashboard es 30 Tage lang an. Arbeiten Sie im Minijob mit fester Monatsarbeitszeit, ' +
            'heißen die Tageswerte „geplant“; ohne Stundenzählung gibt es kein Tagessoll. ' +
            '**Übernommenes Arbeitszeit-Fenster:** Hat Ihre Praxis Ihnen vor Version 1.20.0 ein Arbeitszeit-Fenster hinterlegt, gilt es weiter als ein Block je Tag, bis die Verwaltung es umstellt. ' +
            'Die Karte vermerkt dann: „Diese Zeiten begrenzen nur die Anrechnung der erfassten Zeit; das Tagessoll wird nicht aus ihnen berechnet.“',
        },
        {
          kind: 'task',
          id: 'meine-arbeitszeit-wechsel',
          title: 'Wie sehe ich meine Arbeitszeit, wenn ich im Wechsel arbeite?',
          intro: 'Arbeiten Sie in einem festen Rhythmus über mehrere Wochen (z. B. eine lange und eine kurze Woche), zeigt die Karte **Meine Arbeitszeit** alle Wochen.',
          shot: 'ma-arbeitszeit-wechsel',
          steps: [
            { n: 1, text: 'Die Karte **Meine Arbeitszeit** im Profil.' },
            { n: 2, text: 'Oben steht z. B. „Im Wechsel über 2 Wochen – diese Woche: Woche 1 von 2“; die Wochentage darunter zeigen die laufende Woche. Als Wochenstunden steht das Mittel, z. B. „Wochenstunden: Ø 30,0 (diese Woche 26,0)“.' },
            { n: 3, text: 'Unter **Wochen im Wechsel** stehen alle Wochen mit ihren Stunden; die laufende ist markiert.' },
            { text: 'Tagessoll, Anrechnung und Stempelkarte nutzen an jedem Tag die Werte seiner Woche.' },
          ],
        },
        {
          kind: 'task',
          id: 'passwort-aendern',
          title: 'Wie ändere ich mein Passwort?',
          intro: 'Klicken Sie in der Karte **Passwort ändern** auf [[Ändern]].',
          shot: 'ma-passwort-aendern',
          steps: [
            { n: 1, text: '**Aktuelles Passwort** eingeben.' },
            { n: 2, text: '**Neues Passwort** eingeben: mindestens 10 Zeichen, 1 Großbuchstabe, 1 Kleinbuchstabe, 1 Ziffer. Höchstens 128 Zeichen. Gängige Passwörter (zum Beispiel „Sommer2026!“ oder „Praxis2026!“) und Passwörter, die Ihren Namen, Benutzernamen, Ihre E-Mail-Adresse oder den Praxisnamen enthalten, werden abgelehnt – gut sind mehrere zufällige Wörter. Ihr bisheriges Passwort bleibt gültig, bis Sie es ändern.' },
            { n: 3, text: 'Unter **Passwort bestätigen** das neue Passwort wiederholen.' },
            { text: 'Klicken Sie auf [[Speichern]].' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            'Nach dem Ändern bleiben Sie hier angemeldet. Alle anderen Sitzungen – etwa auf dem Smartphone – werden abgemeldet; ' +
            'dort melden Sie sich mit dem neuen Passwort wieder an.',
        },
        {
          kind: 'task',
          id: 'zwei-faktor-einrichten',
          title: 'Wie schütze ich mein Konto mit Zwei-Faktor-Authentifizierung (2FA)?',
          intro:
            'Sie brauchen eine Authenticator-App auf dem Smartphone, z. B. Google Authenticator oder Authy. ' +
            'Im Profil unter **Weitere Einstellungen** → **Zwei-Faktor-Authentifizierung (2FA)** klicken Sie auf [[2FA aktivieren]], ' +
            'bestätigen Ihr aktuelles Passwort und klicken auf [[Weiter]].',
          shot: 'ma-2fa-einrichten',
          steps: [
            { n: 1, text: 'Scannen Sie den **QR-Code** mit Ihrer Authenticator-App. Alternativ tippen Sie den Schlüssel darunter in die App ein.' },
            { n: 2, text: 'Geben Sie den **6-stelligen Code** ein, den die App jetzt anzeigt.' },
            { text: 'Klicken Sie auf [[Bestätigen & 2FA aktivieren]]. Ab jetzt fragt die Anmeldung nach dem Code, siehe [Anmelden mit 2FA](#anmelden-mit-2fa). Hier bleiben Sie angemeldet; alle anderen Sitzungen – etwa auf dem Smartphone – werden abgemeldet.' },
          ],
        },
        {
          kind: 'task',
          id: 'zwei-faktor-ausschalten',
          title: 'Wie schalte ich 2FA aus, z. B. vor einem Handywechsel?',
          intro: 'Solange 2FA aktiv ist, lässt sie sich nicht neu einrichten. Schalten Sie sie erst mit dem alten Gerät aus.',
          steps: [
            { n: 1, text: 'Klicken Sie im Profil unter **Zwei-Faktor-Authentifizierung (2FA)** auf [[2FA deaktivieren]].' },
            { n: 2, text: 'Geben Sie Ihr aktuelles Passwort und den aktuellen 6-stelligen Code aus der App ein.' },
            { n: 3, text: 'Klicken Sie auf [[2FA deaktivieren]]. Danach richten Sie 2FA auf dem neuen Gerät neu ein.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'warn',
          text:
            '**Handy verloren?** Dann haben Sie keinen Code mehr. Die Verwaltung setzt Ihre 2FA zurück; danach melden Sie sich nur mit dem Passwort an ' +
            'und richten 2FA neu ein.',
        },
      ],
    },

    // ── 8 ───────────────────────────────────────────────────────────────────
    {
      id: 'schichtplan',
      title: 'Schichtplan (wenn eingeschaltet)',
      blocks: [
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Nur wenn eingeschaltet:** Den Schichtplan gibt es nur, wenn Ihre Praxis die Schichtplanung nutzt. Sonst fehlt der Menüpunkt – ' +
            'dieses Kapitel können Sie dann überspringen.',
        },
        {
          kind: 'comic',
          scene: 'schichtplan',
          text:
            'Der Schichtplan zeigt, wer wann an welchem Arbeitsplatz eingeteilt ist. Er ist ein reines Planungswerkzeug: ' +
            'Ihre Zeiteinträge, Ihr Urlaub und Ihr Überstundenkonto ändern sich dadurch nicht.',
        },
        {
          kind: 'task',
          id: 'schichtplan-ansehen',
          title: 'Wo sehe ich, wann ich wo eingeteilt bin?',
          intro: 'Klicken Sie in der Navigation auf [[Schichtplan]].',
          shot: 'ma-schichtplan',
          steps: [
            { n: 1, text: 'Jeder Plan steht mit seinem Namen und seiner Beschreibung über einem Wochenraster: je Tag die Arbeitsplätze mit Uhrzeit und den eingeteilten Personen. Ein **»** vor einem Text ist ein Hinweis zur Einteilung, z. B. „» Telefondienst bis 9:00“.' },
            { n: 2, text: '[[PDF]] erstellt den angezeigten Plan als Aushang zum Ausdrucken.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            'Gelten heute mehrere Pläne, z. B. einer je Standort, stehen alle untereinander. Hat die Verwaltung einen Plan für später freigegeben, ' +
            'wählen Sie ihn unter „Vorschau — freigegeben, gilt aber (noch) nicht heute:“. Er trägt dann den Hinweis ' +
            '„Dieser Plan gilt noch nicht — er ist zur Ansicht freigegeben.“ bzw. „Dieser Plan gilt nicht mehr — er ist zur Ansicht freigegeben.“',
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            '**Pläne im Wechsel:** Wechseln Sie sich mit einer Kollegin wochenweise ab, steht über dem Plan zum Beispiel „Im Wechsel: Woche 1 von 2 (Wochen ab …)“ mit Ihren nächsten Wochen. ' +
            'In der Woche, in der der andere Plan dran ist, steht dort „Diese Woche gilt dieser Plan nicht — er wechselt sich mit einem anderen Plan ab.“, und das Dashboard zeigt keine Einteilung aus diesem Plan.',
        },
        {
          kind: 'task',
          id: 'einteilung-heute',
          title: 'Wo sehe ich meine Einteilung für heute?',
          intro: 'Auf dem Dashboard, sobald Sie heute eingeteilt sind.',
          shot: 'ma-einteilung-heute',
          steps: [
            { n: 1, text: 'Die Karte **Deine Einteilung heute** zeigt je Einsatz Arbeitsplatz, Uhrzeit und Plan – und den Hinweis mit **»**, falls einer gesetzt ist.' },
          ],
        },
        {
          kind: 'tip',
          tone: 'info',
          text:
            'Für welche Arbeitsplätze Sie eingewiesen sind, steht im Profil unter **Meine Einweisungen**. Einteilung und Einweisungen pflegt die Verwaltung.',
        },
      ],
    },

    // ── 9 ───────────────────────────────────────────────────────────────────
    {
      id: 'haeufige-fragen',
      title: 'Häufige Fragen',
      blocks: [
        {
          kind: 'task',
          id: 'faq-eintrag-verschwunden',
          title: 'Ich sehe meinen gespeicherten Eintrag nicht mehr.',
          steps: [
            { text: 'Prüfen Sie, ob der richtige Monat angezeigt wird. Blättern Sie mit den Pfeilen neben dem Monatsnamen.' },
          ],
        },
        {
          kind: 'task',
          id: 'faq-warnung-arbeitszeit',
          title: 'Beim Eintragen erscheint eine Warnung zur Arbeitszeit.',
          intro: 'PraxisZeit prüft die Grenzen des Arbeitszeitgesetzes:',
          steps: [
            { text: '**Mehr als 8 Stunden netto:** Hinweis – zulässig, wenn es ausgeglichen wird (§ 3 ArbZG).' },
            { text: '**Mehr als 10 Stunden netto:** beim Eintragen von Hand nur mit Begründung und Genehmigung der Verwaltung; beim Ausstempeln nur eine Warnung, weil die Zeit schon geleistet ist.' },
            { text: '**Zu kurze Pause oder mehr als 6 Stunden am Stück ohne Pause (§ 4 ArbZG):** Speichern und Ausstempeln erst mit ausreichender Pause oder – wenn Ihre Praxis das erlaubt – mit Begründung.' },
            { text: '**Überschneidung** mit einem anderen Eintrag desselben Tages: Speichern und Einstempeln sind gesperrt; der Hinweis nennt den Eintrag.' },
            { text: '**Weniger als 11 Stunden Ruhezeit** seit dem letzten Arbeitsende oder bis zum nächsten Arbeitsbeginn (§ 5 ArbZG): Warnung beim Einstempeln, Eintragen, Bearbeiten und beim Antrag, gesperrt wird nichts.' },
          ],
        },
        {
          kind: 'task',
          id: 'faq-angerechnet-ab',
          title: 'Bei meinem Eintrag steht „gestempelt 07:30 · angerechnet ab 07:45“.',
          steps: [
            { text: 'Für diesen Wochentag sind Arbeitszeit-Blöcke hinterlegt. Vor dem ersten und nach dem letzten Block wird nur bis zum Puffer angerechnet; Ihre Stempelzeit bleibt gespeichert. Siehe [Nicht angerechnete Zeit](#nicht-angerechnete-zeit).' },
          ],
        },
        {
          kind: 'task',
          id: 'faq-datum-grau',
          title: 'Ich will das Datum eines Eintrags ändern, aber das Feld ist grau.',
          steps: [
            { text: 'Beim Bearbeiten bleibt das Datum fest. Löschen Sie den Eintrag und beantragen Sie den richtigen Tag über [[Antrag]] – siehe [Vergangenen Tag nachtragen](#vergangenen-tag-nachtragen).' },
          ],
        },
        {
          kind: 'task',
          id: 'faq-arbeitszeit-geaendert',
          title: 'Auf dem Dashboard steht, dass meine Arbeitszeit geändert wurde.',
          steps: [
            { text: 'Die Verwaltung hat Ihre Arbeitszeit geändert – Wochenstunden, Tagesplan oder Arbeitszeit-Blöcke. Der Hinweis nennt das Datum und, falls erfasste Einträge neu berechnet wurden, wie viele. Er verschwindet nach 30 Tagen; die Einzelheiten stehen unter [Meine Arbeitszeit](#meine-arbeitszeit).' },
          ],
        },
        {
          kind: 'task',
          id: 'faq-urlaubsanspruch',
          title: 'Wie berechnet sich mein Urlaubsanspruch?',
          steps: [
            { text: 'Der Jahresanspruch richtet sich nach Ihren Arbeitstagen pro Woche (z. B. 5 Tage → 30 Tage, 3 Tage → 18 Tage); den genauen Wert legt die Verwaltung fest. Verbraucht wird nach Tagen: ein freier Arbeitstag ist ein Urlaubstag, ein halber Tag 0,5.' },
            { text: 'Resturlaub aus dem Vorjahr kommt dazu. Von selbst streicht PraxisZeit nichts; eine Frist ist nur ein Hinweis.' },
          ],
        },
        {
          kind: 'task',
          id: 'faq-ueberstundenausgleich',
          title: 'Was passiert bei „Überstundenausgleich“?',
          steps: [
            { text: 'Sie bauen Überstunden ab. Ihr Soll für den Tag bleibt, der Tag zählt mit 0 Ist-Stunden: Ihr Überstundenkonto sinkt um das Tagessoll, unabhängig von den eingetragenen Stunden. Urlaub wird nicht abgezogen. Verlangt Ihre Praxis eine Genehmigung, sehen Sie vor dem Absenden, wie Ihr Konto danach steht; geht es ins Minus, warnt PraxisZeit nur.' },
          ],
        },
        {
          kind: 'task',
          id: 'faq-keine-stunden',
          title: 'Bei mir fehlen Monatssaldo, Überstundenkonto und Stempel-Knopf. Ist das ein Fehler?',
          steps: [
            { text: 'Nein. Für manche Mitarbeitende führt die Praxis keine Stundenzählung. Urlaub und Krankheit werden trotzdem nach Tagen geführt, und Abwesenheiten tragen Sie ganz normal ein.' },
          ],
        },
        {
          kind: 'task',
          id: 'faq-minus',
          title: 'Was bedeutet ein rotes Minus beim Saldo?',
          steps: [
            { text: 'Sie haben weniger gearbeitet als Ihr Soll. Ein grüner Wert heißt: mindestens das Soll.' },
          ],
        },
        {
          kind: 'task',
          id: 'faq-wochenende-feiertag',
          title: 'Wie trage ich Arbeit am Wochenende oder Feiertag ein, z. B. einen Notdienst?',
          steps: [
            { text: '**Am selben Tag:** stempeln Sie wie gewohnt oder legen Sie über [[Neuer Eintrag]] einen Eintrag an. An Sonn- und Feiertagen fragen das Formular und beim Ausstempeln die Stempelkarte nach dem **Ausnahmegrund**, z. B. „Notdienst“.' },
            { text: 'Nach dem Speichern erscheint der Hinweis „Sonntagsarbeit eingetragen (§9 ArbZG)“ bzw. „Feiertagsarbeit eingetragen (§9 ArbZG)“. Fehlt der Ausnahmegrund, bittet er darum (§ 10 ArbZG); ist einer eingetragen, bestätigt er ihn.' },
            { text: '**Nachträglich:** über den Knopf [[Antrag]] oder im Journal über das **+** in der Zeile des Tages – beide fragen an Sonn- und Feiertagen nach dem [[Ausnahmegrund (§10 ArbZG)]].' },
            { text: 'An diesen Tagen ist Ihr Soll 0 – die angerechneten Stunden erhöhen Ihren Saldo. Solche Einträge tragen in der Liste das Kennzeichen „So/FT“.' },
          ],
        },
        {
          kind: 'task',
          id: 'faq-passwort-vergessen',
          title: 'Ich habe mein Passwort vergessen.',
          steps: [
            { text: 'Wenden Sie sich an Ihre Verwaltung. Sie setzt Ihr Passwort zurück.' },
          ],
        },
        {
          kind: 'task',
          id: 'kurzhilfe',
          title: 'Was bedeutet das kleine „?“ neben einer Überschrift?',
          intro: 'An vielen Stellen steht neben einer Überschrift ein kleines **?**. Es erklärt die Stelle in zwei, drei Sätzen, ohne die Seite zu verlassen.',
          shot: 'ma-kurzhilfe',
          steps: [
            { n: 1, text: 'Klicken Sie auf das **?**. Ein kleines Fenster mit der Erklärung öffnet sich; ein zweiter Klick, die Escape-Taste oder ein Klick daneben schließt es.' },
            { n: 2, text: '[[Mehr im Handbuch →]] öffnet die passende Stelle in diesem Handbuch.' },
          ],
        },
        {
          kind: 'task',
          id: 'problem-melden',
          title: 'Problem melden: Wie schicke ich einen Fehler oder einen Vorschlag an die Entwickler?',
          shot: 'ma-problem-melden',
          intro: 'Klicken Sie unten links in der Seitenleiste auf [[Hilfe]] und dann unten in der Hilfe auf [[Fehler melden / Feedback]]. Es öffnet sich das Fenster **Problem melden**.',
          steps: [
            { text: 'Wählen Sie die Art: **Fehler**, wenn etwas nicht so funktioniert wie erwartet, oder **Feedback** für Vorschläge und Wünsche.' },
            { text: 'Geben Sie einen **Titel** und eine **Beschreibung** ein: Was haben Sie getan, was ist passiert, was hätten Sie erwartet? Wählen Sie den **Schweregrad** (Niedrig bis Kritisch). Ein Bildschirmfoto und eine Rückmelde-E-Mail sind freiwillig. **Bitte keine Namen von Mitarbeitenden oder Notizen aus Zeiteinträgen eintragen.**' },
            { n: 1, text: 'Klicken Sie auf [[Vorschau]]. Sie sehen genau den Text, der übertragen wird; PraxisZeit hat ihn vorher bereinigt (zum Beispiel E-Mail-Adressen unkenntlich gemacht). Mit [[Zurück]] ändern Sie Ihre Angaben.' },
            { n: 2, text: 'Klicken Sie auf [[Senden]]. Nach dem Senden zeigt PraxisZeit eine **Nummer** der Meldung. Notieren Sie sie, wenn Sie später nachfragen möchten. Der Link [[Bekannte Probleme ansehen]] zeigt bereits gemeldete Probleme; die Seite verlangt eine Anmeldung auf praxiszeit.mr-development.de.' },
            { text: '**Ohne Internet oder wenn das Senden scheitert** („Senden fehlgeschlagen – als Datei speichern?“): Klicken Sie auf [[Als Datei speichern]] und geben Sie die Datei Ihrer Verwaltung. Ihre Eingaben bleiben im Fenster erhalten; der Knopf heißt nach einem Fehlschlag [[Erneut senden]], falls das Netz wieder da ist. Hat Ihre Praxis keinen Meldeschlüssel eingerichtet (älterer Meldeweg), wird die freiwillige Rückmelde-E-Mail nicht übertragen.' },
          ],
        },
      ],
    },
  ],
  shots,
};
