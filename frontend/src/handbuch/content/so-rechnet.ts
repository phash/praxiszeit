import type { Handbook, ShotDef } from '../types';

/**
 * Handbuch „So rechnet PraxisZeit" (11 Themen, Spec 6.6).
 * Quelle: docs/BERECHNUNGEN.md (Abschnittsnummern in rechenbeispiele.json) und docs/GLOSSAR.md.
 * Reine Daten (R5). Jede Zahl in den Beispieltabellen steht in rechenbeispiele.json; ein Test
 * (backend/tests/test_handbuch_rechenbeispiele.py) rechnet sie mit dem echten Berechnungscode nach,
 * `rechenbeispiele.test.ts` gleicht Tabellen und Diagramm-Konstanten mit der Datei ab.
 * Die Zeilen der Beispieltabellen nicht von Hand ändern: erst die JSON-Datei, dann der Test.
 */

const shots: ShotDef[] = [
  {
    id: 'sr-journal',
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
    ],
    alt: 'Journal in der Zeiterfassung: jeder Tag des Monats mit Art, Von–Bis, Pause, Ist, Soll und Saldo, Urlaubstage blau',
  },
  {
    id: 'sr-dashboard',
    persona: 'maria',
    viewport: 'desktop',
    route: '/',
    crop: { around: ['monatssaldo', 'ueberstunden'], pad: 120 },
    markers: [
      { n: 1, id: 'monatssaldo', locator: { role: 'heading', name: 'Monatssaldo', exact: true }, badge: 'top' },
      { n: 2, id: 'ueberstunden', locator: { role: 'heading', name: 'Überstundenkonto', exact: true }, badge: 'top' },
    ],
    alt: 'Dashboard mit den Kacheln Monatssaldo und Überstundenkonto, die Ist minus Soll des Monats und den Stand des Kontos zeigen',
  },
  {
    id: 'sr-admin',
    persona: 'admin',
    viewport: 'desktop',
    route: '/admin',
    crop: { around: ['soll-basis', 'saldo'], pad: 80 },
    markers: [
      { n: 1, id: 'soll-basis', locator: { css: 'main select[title^="Soll nur bis"]' }, badge: 'top' },
      { n: 2, id: 'saldo', locator: { role: 'columnheader', name: 'Saldo', exact: true }, badge: 'top' },
    ],
    alt: 'Admin-Dashboard, Monatsübersicht: oben der Schalter „Soll: bis heute“, darunter die Tabelle mit Soll, Ist und Saldo je Person',
  },
  {
    id: 'sr-urlaubskonto',
    persona: 'maria',
    viewport: 'desktop',
    route: '/',
    crop: { around: ['urlaubskonto'], pad: 150 },
    markers: [
      { n: 1, id: 'urlaubskonto', locator: { role: 'heading', name: 'Urlaubskonto', exact: true }, badge: 'top' },
    ],
    alt: 'Dashboard-Kachel Urlaubskonto mit Budget, genommenen Urlaubstagen und Resturlaub in Tagen',
  },
];

export const soRechnet: Handbook = {
  id: 'so-rechnet',
  title: 'So rechnet PraxisZeit',
  lead:
    'Wie aus Stempelzeiten, Verträgen und Abwesenheiten Soll, Ist, Saldo und Urlaubskonto werden. ' +
    'Jedes Thema beginnt mit einem Satz, zeigt ein Bild und rechnet ein Beispiel vor; die Rechenbeispiele sind mit der echten Berechnung geprüft. PraxisZeit rechnet, was eingestellt und vereinbart ist; ob etwas rechtlich zulässig ist, regeln Gesetz, Arbeitsvertrag und Betriebsvereinbarung. Das Handbuch ersetzt keine Rechtsberatung.',
  chapters: [
    {
      id: 'grundbegriffe',
      title: 'Grundbegriffe',
      blocks: [
        { kind: 'prose', text:
            'Arbeitszeit rechnet PraxisZeit in Stunden, Urlaub in Tagen: Das Soll ist, was laut Vertrag zu arbeiten wäre, das Ist ist, was angerechnet wird, und der Saldo ist die Differenz.' },
        { kind: 'diagram', diagram: 'soll-ist', caption:
            'Beispiel: Vollzeit mit 8,00 h Tagessoll in einem Monat mit 22 Werktagen, 1 Feiertag und 4 Urlaubstagen. Das Ist liegt 1,50 h über dem Soll.' },
        {
          kind: 'table',
          head: ['Begriff', 'Bedeutung'],
          rows: [
            ['**Soll**', 'Die Stunden, die Sie an einem Tag oder in einem Monat laut Vertrag arbeiten müssten.'],
            ['**Ist**', 'Die angerechnete Arbeitszeit der Zeiteinträge nach Pause und nicht angerechneter Lücke, plus gutgeschriebene Abwesenheiten (Krank, Fortbildung).'],
            ['**Saldo**', 'Ist minus Soll. Positiv heißt Mehrarbeit, negativ Minusstunden.'],
            ['**Überstundenkonto**', 'Der Überstunden-Übertrag aus dem letzten Jahresabschluss plus die Monatssalden seither, zusammengezählt; ohne Übertrag beginnt es mit dem Monat des ersten Zeiteintrags. Das Konto darf negativ sein.'],
            ['**Tagessoll**', 'Das Soll eines einzelnen Arbeitstags in Stunden. Es ist die Brücke zwischen Stunden und Urlaubstagen.'],
            ['**Tagesprinzip**', 'Urlaub zählt in Tagen: Ein freier Arbeitstag ist ein Urlaubstag, ein halber Tag 0,5.'],
            ['**Übertrag**', 'Überstundensaldo und Resturlaub, die zum Jahreswechsel ins Folgejahr gehen.'],
          ],
        },
        {
          kind: 'task',
          id: 'soll-ist-journal',
          title: 'Wo sehe ich Soll, Ist und Saldo eines Tages?',
          intro: 'Öffnen Sie [[Zeiterfassung]] und dort den Reiter [[Journal]].',
          shot: 'sr-journal',
          steps: [
            { n: 1, text: 'Der Reiter [[Journal]] zeigt jeden Tag des Monats mit Art, Von–Bis, Pause, Ist und Soll.' },
            { n: 2, text: 'In der Spalte [[Saldo]] steht je Tag Ist minus Soll; am Monatsende ergibt die Summe der Tages-Differenzen in der Regel den Monatssaldo.' },
          ],
        },
        { kind: 'prose', text:
            '[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#1-grundbegriffe): die genauen Formeln und weitere Fälle.' },
      ],
    },
    {
      id: 'tagessoll',
      title: 'Tagessoll',
      blocks: [
        { kind: 'prose', text:
            'Das Tagessoll gilt für genau einen Tag und kommt aus Ihrem Vertrag: Wochenstunden geteilt durch Arbeitstage, ein fester Tagesplan oder die Summe Ihrer Arbeitszeit-Blöcke.' },
        {
          kind: 'table',
          head: ['Vertrag', 'Rechnung', 'Tagessoll'],
          rows: [
            ['Vollzeit, gleichmäßig', '40 h ÷ 5 Tage', '8,00 h'],
            ['Teilzeit, gleichmäßig', '25 h ÷ 5 Tage', '5,00 h'],
            ['Älterer Vertrag: gleichmäßig an 3 Tagen', '24 h ÷ 3 Tage', '8,00 h'],
            ['Individueller Tagesplan', 'Mo, Di, Mi je 8 h; Do, Fr 0 h', 'Mo bis Mi 8,00 h · Do und Fr 0,00 h'],
            ['Arbeitszeit-Blöcke', '08:00–12:00 und 15:00–18:00, Pause 30 min (7:00 h − 30 min)', '6,50 h'],
            ['Arbeitszeit-Block', '08:00–12:05, keine Pause (4:05 h)', '4,08 h'],
            ['Im Wechsel alle 2 Wochen', 'Woche 1 Mo–Fr je 5 h, Woche 2 Mo–Fr je 9,75 h', 'Woche 1 5,00 h · Woche 2 9,75 h'],
          ],
        },
        { kind: 'prose', text:
            'Am Wochenende ist das Tagessoll immer 0. „Gleichmäßig“ teilt die Wochenstunden durch die Arbeitstage und gilt an jedem Werktag von Montag bis Freitag. Deshalb geht es nicht bei weniger als 5 Arbeitstagen pro Woche; ausgenommen sind Verträge ohne Stundenzählung oder mit 0 Wochenstunden; auch ein festes Monats-Soll ist keine Ausnahme, weil Feiertage, Urlaub und Fehltage über das Tagessoll an jedem Werktag zählen. Bei weniger Arbeitstagen hinterlegt die Praxisleitung die Stunden nach Tagen oder nach Arbeitsblöcken, dann haben freie Wochentage kein Soll. Bei Arbeitszeit-Blöcken ergibt sich das Tagessoll aus der Summe der Blöcke minus der Pause innerhalb der Blöcke.' },
        { kind: 'tip', tone: 'warn', text:
            '**Ältere Verträge mit „Gleichmäßig“ und weniger als 5 Arbeitstagen** rechnen unverändert weiter: 24 Stunden an 3 Tagen ergeben 8 Stunden Soll an jedem Werktag, also 40 statt 24 Stunden in der Woche. Das Soll ist zu hoch, und eine Urlaubswoche kostet 5 statt 3 Tage. PraxisZeit kennzeichnet solche Verträge in der Benutzerverwaltung; die Praxisleitung stellt sie auf „Nach Tagen“ oder „Nach Arbeitsblöcken“ um.' },
        { kind: 'tip', tone: 'info', text:
            '**Arbeitszeit im Wechsel:** Wechselt sich die Arbeitszeit in einem festen Rhythmus über 2 bis 12 Wochen ab, gilt an jedem Tag das Tagessoll der Woche, in die der Tag fällt. Gezählt wird ab dem Montag der Woche 1, nicht nach gerader oder ungerader Kalenderwoche. Krankheit wird mit dem Tagessoll dieser Woche gutgeschrieben; ein ganzer Urlaubstag an einem Tag mit Soll kostet in jeder Woche einen Urlaubstag, ein in dieser Woche freier Tag keinen. Als Wochenstunden steht das Mittel über alle Wochen.' },
        { kind: 'tip', tone: 'warn', text:
            '**Nur für einen festen Rhythmus:** Wird die Arbeitszeit Woche für Woche frei anders verteilt als im Vertrag, stimmt die Gutschrift bei Krankheit nicht. Beispiel: Vertrag 5 × 8 h, geplant sind Montag 10 h und Dienstag bis Freitag je 7,5 h; krank am Montag ergibt eine Gutschrift von 8 h statt der geplanten 10 h; obwohl der Rest der Woche nach Plan gearbeitet wird, steht die Woche bei −2 h. Der Schichtplan ändert das Tagessoll nicht.' },
        { kind: 'tip', tone: 'info', text:
            'Jeder Tag rechnet mit dem Vertrag, der an diesem Tag galt. Gilt eine Änderung erst ab einem späteren Datum, bleiben frühere Tage unverändert. Tragen Sie sie rückwirkend ein, rechnet PraxisZeit gebuchte Abwesenheiten und Kappungen ab dem Wirkungsdatum neu; Tage davor bleiben unverändert.' },
        { kind: 'prose', text:
            '[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#3-tagessoll-daily-target): die genauen Formeln und weitere Fälle.' },
      ],
    },
    {
      id: 'ist-pausen',
      title: 'Ist und Pausen',
      blocks: [
        { kind: 'prose', text:
            'Ihr Ist ist die Zeit zwischen Beginn und Ende, abzüglich Pause und nicht angerechneter Lücken, und nie weniger als null.' },
        {
          kind: 'table',
          head: ['Zeiteintrag', 'Pause', 'Ist'],
          rows: [
            ['08:00–16:30', '30 min', '8,00 h'],
            ['08:00–12:05', 'keine', '4,08 h'],
            ['08:00–08:20', '30 min', '0,00 h'],
          ],
        },
        { kind: 'prose', text:
            'PraxisZeit rechnet minutengenau und rundet erst für die Anzeige: 4:05 h steht hier als 4,08 h, gerechnet wird mit genau 4:05 h – auch in Monats- und Jahressummen und beim Tagessoll aus Arbeitszeit-Blöcken. Ein offener Eintrag ohne Ende zählt noch 0 h. Zusätzlich zählen Krank und Fortbildung als Ist (siehe [Abwesenheiten](#abwesenheiten)).' },
        { kind: 'tip', tone: 'info', text:
            'Die Ruhepausen nach § 4 ArbZG prüft PraxisZeit je Tag; aneinandergereihte Zeiteinträge eines Tages zählen dafür zusammen. Die Lage der Pause prüft PraxisZeit nicht.' },
        { kind: 'prose', text:
            '[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#4-ist-stunden-net_hours): die genauen Formeln und weitere Fälle.' },
      ],
    },
    {
      id: 'bloecke-kappung',
      title: 'Arbeitszeit-Blöcke und Kappung',
      blocks: [
        { kind: 'prose', text:
            'Arbeitszeit-Blöcke legen fest, wann Zeit angerechnet wird: Was jenseits des Puffers vor dem ersten und nach dem letzten Block liegt, wird nicht angerechnet, und die Lücke zwischen zwei Blöcken, an beiden Rändern um den Puffer verkürzt, zählt nicht.' },
        { kind: 'diagram', diagram: 'tag-zeitstrahl', caption:
            'Beispiel: Blöcke 08:00–12:00 und 15:00–16:00, Puffer 15 min, Hülle 07:45–16:15. Zeiteintrag 07:30–12:10: angerechnet ab 07:45, das Ende liegt noch im Puffer, Ist 4:25 h. Zeiteintrag 13:00–16:30: der Beginn in der Lücke bleibt, die Lücke (105 min) zählt nicht, das Ende wird auf 16:15 gekappt, Ist 1:30 h.' },
        {
          kind: 'table',
          head: ['Fall', 'Gestempelt', 'Gespeichert', 'Lücke', 'Angerechnet', 'Nicht angerechnet'],
          rows: [
            ['Durchgestempelt', '08:00–18:00', '08:00–18:00', '150 min', '7,50 h', '150 min'],
            ['Ausstempeln um 12:05', '08:00–12:05', '08:00–12:05', '0 min', '4,08 h', '0 min'],
            ['Ganz in der Lücke', '12:30–14:30', '12:30–14:30', '120 min', '0,00 h', '120 min'],
            ['Vor und nach der Hülle, dazu die Lücke', '07:00–19:00', '07:45–18:15', '150 min', '8,00 h', '240 min'],
            ['Ganz vor der Hülle', '05:00–07:00', '05:00–05:00 (Beginn = Ende)', '0 min', '0,00 h', '120 min'],
            ['Durchgestempelt, 30 min Pause', '08:00–18:00', '08:00–18:00', '150 min', '7,00 h', '150 min'],
            ['Werktag ohne Arbeitszeit-Block (Dienstag)', '09:00–12:00', '09:00–09:00 (Beginn = Ende)', '0 min', '0,00 h', '180 min'],
          ],
        },
        { kind: 'prose', text:
            'Die Tabelle rechnet mit den Blöcken Montag 08:00–12:00 und 15:00–18:00 (anders als im Bild) und 15 min Puffer; die Hülle reicht dann von 07:45 bis 18:15. Der Werktag ohne Block ist ein Dienstag, an dem der Vertrag keinen Block vorsieht.' },
        { kind: 'prose', text:
            '**Puffer:** Vor dem ersten und nach dem letzten Block gilt ein Puffer, Standard 15 Minuten. **Hülle:** erster Block minus Puffer bis letzter Block plus Puffer; was außerhalb liegt, wird auf die Hülle verschoben, ganz außerhalb zählt 0 h. **Lücke:** die Zeit zwischen zwei Blöcken, an beiden Rändern um den Puffer verkürzt; ist sie höchstens doppelt so lang wie der Puffer, verschwindet sie. Ihre gestempelten Zeiten bleiben gespeichert.' },
        { kind: 'tip', tone: 'warn', text:
            'Die Kappung ist die Voreinstellung der Anrechnung, keine Aussage darüber, was Arbeitszeit ist: Tatsächlich angeordnete oder geduldete Arbeit ist Arbeitszeit, die Praxisleitung sollte sie anerkennen. Ein Werktag, an dem Ihr Vertrag keinen Block vorsieht, zählt 0 h, bis die Zeit anerkannt wird. Die gestempelten Zeiten bleiben immer gespeichert. Keine Kappung gibt es an Wochenenden, an Feiertagen, an freien Sondertagen, für Mitarbeitende ohne Stundenzählung und bei Arbeitszeiten, die aus einer älteren Version stammen (ein Block je Tag ohne Pause): Dort bleibt ein Tag ohne Fenster ungekappt.' },
        { kind: 'prose', text:
            '[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#41-arbeitszeit-blöcke-und-kappung): die genauen Formeln und weitere Fälle.' },
      ],
    },
    {
      id: 'monatssaldo',
      title: 'Monatssoll und Saldo „bis heute“',
      blocks: [
        { kind: 'prose', text:
            'Der Monatssaldo ist Ist minus Soll; das Überstundenkonto addiert die Monatssalden, und die Anzeige rechnet bis heute, wenn heute schon ausgestempelt wurde, sonst bis gestern.' },
        { kind: 'diagram', diagram: 'saldo-monat', caption:
            'Beispiel: Januar und Februar entsprechen den Rechenbeispielen unten, März und April sind frei gewählte Beispielwerte. Die Linie ist das Überstundenkonto.' },
        {
          kind: 'table',
          head: ['Schritt', 'Rechnung', 'Ergebnis'],
          rows: [
            ['Soll', '22 Werktage − 1 Feiertag − 4 Urlaubstage = 17 Tage × 8,00 h', '136,00 h'],
            ['Ist', '14 Tage × 8,00 h + 3 Tage × 8,50 h', '137,50 h'],
            ['Saldo', '137,50 h − 136,00 h', '+1,50 h'],
            ['Monat mit einem Tag Überstundenausgleich (Beispiel Februar)', '19 Tage × 8,00 h gearbeitet, 1 Tag Ausgleich, Soll 20 × 8,00 h', '−8,00 h'],
            ['Überstundenkonto', 'Januar +1,50 h, Februar −8,00 h', 'Ende Januar +1,50 h · Ende Februar −6,50 h'],
          ],
        },
        { kind: 'prose', text:
            '**Stichtag „bis heute“:** Live-Anzeigen rechnen Soll und Ist bis zum Stichtag, damit der Monat nicht am Ersten mit einem vollen Monats-Soll gegen ein leeres Ist beginnt. Heute zählt erst, wenn für heute ein ausgestempelter Zeiteintrag existiert, sonst ist der Stichtag gestern.' },
        {
          kind: 'table',
          head: ['Situation', 'Stichtag'],
          rows: [
            ['Beispiel: Heute (11.03.) ist bereits ausgestempelt', '11.03.'],
            ['Beispiel: Heute (11.03.) ist noch nicht ausgestempelt', '10.03.'],
          ],
        },
        {
          kind: 'task',
          id: 'saldo-dashboard',
          title: 'Wo sehe ich meinen Saldo?',
          intro: 'Das [[Dashboard]] zeigt Ihre Zahlen bis zum Stichtag.',
          shot: 'sr-dashboard',
          steps: [
            { n: 1, text: '[[Monatssaldo]]: Ist minus Soll des laufenden Monats.' },
            { n: 2, text: '[[Überstundenkonto]]: Ihr Konto, also der Übertrag aus dem Vorjahr plus die Monatssalden zusammengezählt.' },
          ],
        },
        {
          kind: 'task',
          id: 'saldo-admin',
          title: 'Wo stelle ich als Praxisleitung den Stichtag um?',
          intro: 'Im [[Admin-Dashboard]] steht über der Übersicht der Schalter [[Soll]].',
          shot: 'sr-admin',
          steps: [
            { n: 1, text: 'Wählen Sie bei [[Soll]] zwischen „bis heute“ und „Monatsende“.' },
            { n: 2, text: 'Die Spalte [[Saldo]] rechnet danach bis zum Stichtag oder für den vollen Monat.' },
          ],
        },
        { kind: 'tip', tone: 'info', text:
            'Datei-Exporte, Monatsjournal und Jahresabschluss rechnen immer den vollen Zeitraum ohne Stichtag, damit ein Beleg nie von einer Live-Anzeige abweicht.' },
        { kind: 'prose', text:
            '[Technische Details zum Stichtag](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#74-saldo-stichtag-bis-heute-313): die genauen Formeln und weitere Fälle.' },
        { kind: 'prose', text:
            '[Technische Details zum Monats-Soll](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#5-monats-soll): die genauen Formeln und weitere Fälle.' },
      ],
    },
    {
      id: 'abwesenheiten',
      title: 'Abwesenheiten',
      blocks: [
        { kind: 'prose', text:
            'Jede Art von Abwesenheit wirkt anders auf Soll, Ist und Urlaubskonto; die Tabelle zeigt es für einen Tag mit 8,00 h Soll.' },
        {
          kind: 'table',
          head: ['Art', 'Soll', 'Ist', 'Saldo des Tages', 'Urlaubstage', 'Wirkung'],
          rows: [
            ['Urlaub', '0,00 h', '0,00 h', '±0,00 h', '1 Tag', 'Soll sinkt, ein Urlaubstag wird verbraucht'],
            ['Krank', '8,00 h', '8,00 h', '±0,00 h', '0 Tage', 'Soll bleibt, die Stunden zählen als Ist'],
            ['Fortbildung', '8,00 h', '8,00 h', '±0,00 h', '0 Tage', 'Soll bleibt, die Stunden zählen als Ist'],
            ['Bezahlte Freistellung', '0,00 h', '0,00 h', '±0,00 h', '0 Tage', 'Soll sinkt, kein Urlaubstag'],
            ['Sonstiges (auch unbezahlt entschuldigt)', '0,00 h', '0,00 h', '±0,00 h', '0 Tage', 'Soll sinkt, kein Urlaubstag; ob die Zeit bezahlt wird, regelt der Vertrag'],
            ['Überstundenausgleich', '8,00 h', '0,00 h', '−8,00 h', '0 Tage', 'Soll bleibt, Ist ist 0: das Überstundenkonto sinkt'],
          ],
        },
        { kind: 'prose', text:
            'Gebucht werden bei jeder Art außer Überstundenausgleich die Stunden des Tagessolls, bei einem halben Tag die Hälfte. Beim Überstundenausgleich ändern die eingetragenen Stunden das Konto nicht, es sinkt um das Tagessoll. Krank und Fortbildung zählen nur dort als Ist, wo auch ein Soll steht: An Wochenenden, Feiertagen und freien Sondertagen gibt es keine Gutschrift, an einem halben Feiertag die Hälfte und an einem verkürzten Tag höchstens das verkürzte Soll (siehe [Sondertage](#sondertage)). Unter den Abwesenheitsarten senkt nur der Überstundenausgleich das Überstundenkonto; im Modus mit festem Monats-Soll (siehe [Minijob](#minijob)) gelten eigene Regeln.' },
        { kind: 'prose', text:
            'Eigene Abwesenheitsgründe, die die Praxisleitung anlegt, rechnen immer wie die Art, auf der sie beruhen. „Kind krank“ rechnet wie Sonstiges (unbezahlt entschuldigt). Ist ein Grund als Kind-krank-Grund gekennzeichnet, zählt PraxisZeit seine Tage im Kalenderjahr wie Urlaubstage (ein halber Tag 0,5) und warnt, ohne zu sperren, sobald der Jahresanspruch überschritten ist (Standard 15 Tage, je Person änderbar).' },
        { kind: 'prose', text:
            '[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#6-abwesenheits-typen-matrix): die genauen Formeln und weitere Fälle.' },
      ],
    },
    {
      id: 'urlaubskonto',
      title: 'Urlaubskonto',
      blocks: [
        { kind: 'prose', text:
            'Urlaub rechnet PraxisZeit in Tagen: Anspruch plus Übertrag minus genommene Tage ergibt den Rest, und ein freier Arbeitstag kostet genau einen Tag.' },
        { kind: 'diagram', diagram: 'urlaubskonto', caption:
            'Beispiel mit 2 Übertragstagen. Ohne Übertrag blieben nach 4 genommenen Tagen 26 Tage übrig, mit Übertrag 28.' },
        {
          kind: 'table',
          head: ['Posten', 'Rechnung', 'Ergebnis'],
          rows: [
            ['Beispiel Vollzeit, ohne Übertrag', '30 Tage Anspruch − 4 Tage genommen', 'Rest 26 Tage'],
            ['Beispiel mit Übertrag (wie im Diagramm)', '30 Tage Anspruch + 2 Tage Übertrag = 32 Tage Budget − 4 Tage genommen', 'Rest 28 Tage'],
            ['Vorschlag beim Anlegen einer Person mit 3 Arbeitstagen pro Woche (überschreibbar)', '30 × 3 ÷ 5', '18 Tage'],
            ['Urlaub am 24.12. als „halber Feiertag“', 'Tagesprinzip: halber Tag', '0,5 Tage'],
            ['Beispiel: Eintritt am 15.04., Anspruch 30 Tage', '30 × (8 + 16/30) ÷ 12, also 8 volle Monate plus 16 von 30 Tagen im April', '21,3 Tage'],
            ['Beispiel: Anspruch ab 01.11. von 24 auf 30 Tage erhöht', '24 × 10 ÷ 12 + 30 × 2 ÷ 12, je Abschnitt anteilig nach Monaten', '25 Tage'],
            ['Frist für den Resturlaub aus 2026 (Standard)', '31. März des Folgejahres', '31.03.2027'],
            ['Teilzeit Mo–Mi mit Stunden nach Tagen, eine ganze Urlaubswoche (Mo–Fr)', 'nur Tage mit Soll zählen', '3 Tage'],
          ],
        },
        { kind: 'prose', text:
            'Ein Urlaubstag kostet einen Tag, egal wie lang der Tag laut Vertrag ist; ein Halbtag kostet 0,5. Wochenenden, Feiertage und Tage ohne Soll kosten nichts – auch dann nicht, wenn ein Tag erst nach der Buchung zum Feiertag oder zum freien 24./31.12. wird; bei Mitarbeitenden ohne Stundenzählung kostet jeder gebuchte Werktag außer Feiertagen einen Tag. 30 Tage Anspruch sind ein Beispiel für einen vertraglichen Anspruch. Die Eintritts-Rechnung ist die taggenaue Regel von PraxisZeit, beim Austritt gilt sie ebenso; gesetzliche und vertragliche Regeln können abweichen. Liegt der Anspruch dadurch unter dem gesetzlichen Mindesturlaub, weist PraxisZeit die Praxisleitung darauf hin; sie kann die fehlenden Tage für dieses Jahr mit „Urlaub ergänzen“ eintragen. Ändert die Praxisleitung den Anspruch über eine Arbeitszeit-Änderung ab einem Datum, zählt jeder Abschnitt des Jahres anteilig. Die Praxisleitung kann für einzelne Personen eine andere Frist hinterlegen (ein festes Datum, das für alle Jahre gilt). Ab Oktober warnt PraxisZeit, wenn vom laufenden Jahr noch mindestens ein Urlaubstag offen ist. **Frist:** Das ist die Voreinstellung von PraxisZeit. Ob Resturlaub tatsächlich verfällt, setzt nach § 7 Abs. 3 BUrlG voraus, dass die Praxis ihre Mitarbeitenden rechtzeitig auf den drohenden Verfall hingewiesen und zum Urlaubnehmen aufgefordert hat; die Warnung in PraxisZeit ersetzt diesen Hinweis nicht.' },
        {
          kind: 'task',
          id: 'urlaubskonto-dashboard',
          title: 'Wo sehe ich meinen Resturlaub?',
          intro: 'Das [[Dashboard]] zeigt Ihr Urlaubskonto.',
          shot: 'sr-urlaubskonto',
          steps: [
            { n: 1, text: '[[Urlaubskonto]]: Budget (Anspruch plus Übertrag), genommene Tage und Resturlaub in Tagen.' },
          ],
        },
        { kind: 'prose', text:
            '[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#8-urlaubskonto): die genauen Formeln und weitere Fälle.' },
      ],
    },
    {
      id: 'betriebsferien',
      title: 'Betriebsferien',
      blocks: [
        { kind: 'prose', text:
            'Betriebsferien bucht PraxisZeit für alle Teilnehmenden automatisch als Urlaub oder als bezahlte Freistellung; mit der Einstellung „Überzählige Betriebsferien als Überstundenabbau“ folgt bei Mitarbeitenden mit Stundenzählung auf den letzten Urlaubstag der Überstundenausgleich. Privaturlaub geht dabei vor: Er lässt sich bis zum Jahresanspruch buchen, auch wenn die Betriebsferien schon eingetragen sind; die letzten Schließtage werden dann Überstundenausgleich. Ändert sich später der Jahresanspruch (ergänzter Urlaub, Übertrag, Jahresabschluss, Vertrag, Ein- oder Austritt), teilt PraxisZeit die Schließtage neu auf – die Reihenfolge der Eingaben spielt keine Rolle.' },
        { kind: 'diagram', diagram: 'betriebsferien-split', caption:
            'Beispiel: 3 Tage Resturlaub vor einer Schließung von Montag bis Freitag, Einstellung eingeschaltet. Die Tage werden der Reihe nach gebucht.' },
        {
          kind: 'table',
          head: ['Tag', 'Urlaubsbudget vorher (nach Abzug des übrigen Urlaubs im Jahr)', 'Buchung', 'Urlaubsbudget nachher'],
          rows: [
            ['Mo', '3 Tage', 'Urlaub', '2 Tage'],
            ['Di', '2 Tage', 'Urlaub', '1 Tag'],
            ['Mi', '1 Tag', 'Urlaub', '0 Tage'],
            ['Do', '0 Tage', 'Überstundenausgleich', '0 Tage'],
            ['Fr', '0 Tage', 'Überstundenausgleich', '0 Tage'],
          ],
        },
        {
          kind: 'table',
          head: ['Fall', 'Rechnung', 'Ergebnis'],
          rows: [
            ['Überstundenkonto nach der Schließung', '2 Tage Überstundenausgleich × 8,00 h', '−16,00 h'],
            ['Einstellung aus', 'alle 5 Tage als Urlaub', 'Resturlaub −2 Tage'],
          ],
        },
        { kind: 'prose', text:
            'Wer teilnimmt, legt die Praxisleitung je Person mit dem Häkchen „Nimmt an Betriebsferien teil“ fest, unabhängig von der Rolle. Gebucht wird nicht an Wochenenden, Feiertagen, Tagen ohne Tagessoll (bei Mitarbeitenden ohne Stundenzählung zählt jeder Werktag), freien Sondertagen, Tagen außerhalb Ihrer Beschäftigung und Tagen, an denen schon eine andere Abwesenheit steht. Die Einstellung ist standardmäßig aus; schalten Sie sie ein, müssen die Betriebsferien einmal erneut gespeichert werden, damit die Tage neu aufgeteilt werden. Wer die Schließung als bezahlte Freistellung buchen lässt, verbraucht keinen Urlaub. Die Aufteilung gilt nur für Mitarbeitende mit Stundenzählung; alle anderen bekommen immer Urlaub.' },
        { kind: 'tip', tone: 'warn', text:
            'PraxisZeit bucht, was eingestellt ist. Ob ein Vorgriff auf künftigen Urlaub (Minus-Urlaub) oder ein Überstundenabbau zulässig ist, regeln Arbeitsvertrag und Betriebsvereinbarung; bei einseitig angeordneten Betriebsferien trägt die Praxis grundsätzlich das Vergütungsrisiko (§ 615 BGB). Im Zweifel fragen Sie eine Fachanwältin oder einen Fachanwalt für Arbeitsrecht.' },
        { kind: 'prose', text:
            '[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#94-betriebsferien-über-jahresurlaub-hinaus--überstundenausgleich-314): die genauen Formeln und weitere Fälle.' },
      ],
    },
    {
      id: 'sondertage',
      title: 'Sondertage und verkürzte Tage',
      blocks: [
        { kind: 'prose', text:
            'Der 24. und 31.12. sowie frei gewählte verkürzte Tage verändern das Soll und die Kosten eines Urlaubstags, nicht aber Ihre gestempelte Zeit.' },
        {
          kind: 'table',
          head: ['24.12. eingestellt als', 'Tagessoll bei 8 h pro Tag', 'Urlaubskonto'],
          rows: [
            ['Arbeitstag', '8,00 h', '1 Tag'],
            ['Halbtag (halber Feiertag)', '4,00 h', '0,5 Tage'],
            ['Frei, als Urlaub gewertet', '0,00 h', 'Kein Urlaub zu buchen; 1 Tag wird automatisch vom Urlaubskonto abgezogen'],
            ['Frei, als bezahlte Freistellung gewertet', '0,00 h', 'Kein Urlaub zu buchen; 0 Tage werden abgezogen'],
            ['Verkürzt auf 4 Stunden', '4,00 h', '0,5 Tage'],
          ],
        },
        {
          kind: 'table',
          head: ['Fall', 'Soll', 'Ist', 'Saldo'],
          rows: [
            ['Krank am 24.12., verkürzt auf 4 Stunden', '4,00 h', '4,00 h', '±0,00 h'],
          ],
        },
        { kind: 'prose', text:
            'Bei „Verkürzt auf X Stunden“ gilt das Tagessoll als Höchstgrenze: Wer an dem Tag ohnehin weniger Soll hat, behält es, bei 3 h Tagessoll und einer Grenze von 4 Stunden bleibt es bei 3,00 h. Ein Urlaubstag kostet an einem verkürzten Tag trotzdem für alle 0,5 Tage. Dieselbe Regel gilt für Tage, die Sie unter [[Verkürzte Tage]] in den Einstellungen eintragen, zum Beispiel Rosenmontag. Ein Feiertag geht vor, am Wochenende wirkt ein verkürzter Tag nicht. Ob ein betriebsfreier Tag auf den Urlaub angerechnet werden darf, regeln Arbeitsvertrag und Betriebsübung.' },
        { kind: 'tip', tone: 'info', text:
            'Ändern Sie einen verkürzten Tag oder die Einstellung für den 24./31.12., bucht PraxisZeit die betroffenen Betriebsferien neu. In bereits abgeschlossenen Jahren erscheint nur ein Hinweis.' },
        { kind: 'prose', text:
            '[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#122-sondertage-2412--3112-146): die genauen Formeln und weitere Fälle.' },
      ],
    },
    {
      id: 'minijob',
      title: 'Minijob und Mindestlohn',
      blocks: [
        { kind: 'prose', text:
            'Für Minijobs mit Arbeitszeitkonto warnt PraxisZeit nur, ohne zu sperren, wenn die Plusstunden eines Monats die Hälfte der vereinbarten Monatszeit übersteigen oder Guthaben älter als zwölf Monate wird.' },
        {
          kind: 'table',
          head: ['Fall', 'Rechnung', 'Ergebnis'],
          rows: [
            ['Beispiel: 10 h pro Woche vereinbart, 66 h erfasst', 'Monatszeit 10 × 13 ÷ 3 = 43,33 h; Grenze 21,67 h; Plusstunden 66 − 43,33 = 22,67 h', 'Warnung'],
            ['Beispiel: festes Monats-Soll 40 h, Eintritt am 16.04.', '40 h × 15 ÷ 30 Kalendertage im April', 'Soll April 20,00 h'],
          ],
        },
        {
          kind: 'table',
          head: ['Gültig ab', 'Mindestlohn'],
          rows: [
            ['Gesetzlicher Mindestlohn ab 01.01.2026', '13,90 € pro Stunde'],
            ['Gesetzlicher Mindestlohn ab 01.01.2027', '14,60 € pro Stunde'],
          ],
        },
        { kind: 'prose', text:
            'Die vereinbarte Monatszeit ist, wenn nichts anderes hinterlegt ist, die Wochenstundenzahl mal 13 geteilt durch 3. Die Warnungen blockieren nie das Stempeln oder Buchen und gelten, sofern die Stunden zur Mindestlohnhöhe vergütet werden; PraxisZeit speichert keine Lohndaten und zeigt den Mindestlohn nur zur Information an. Mit festem Monats-Soll gilt die vereinbarte Monatszeit als Soll des Monats, bei Eintritt oder Austritt im Monat anteilig nach Kalendertagen. In diesem Modus schreiben ein Feiertag, Urlaub und bezahlte Freistellung an einem geplanten Arbeitstag die geplanten Stunden dem Ist gut; Sonstiges (unbezahlt) senkt stattdessen das Soll um die geplanten Stunden; Krank und Fortbildung zählen wie sonst als Ist. Übersteigt das Ist die vereinbarte Monatszeit, warnt PraxisZeit ebenfalls. Minijob-Einstellungen gelten immer ab dem Monatsersten.' },
        { kind: 'prose', text:
            '[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#10-minijob--milog-arbeitszeitkonto): die genauen Formeln und weitere Fälle.' },
      ],
    },
    {
      id: 'jahresabschluss',
      title: 'Jahresabschluss',
      blocks: [
        { kind: 'prose', text:
            'Der Jahresabschluss friert Ihren Überstundensaldo und Ihren Resturlaub zum 31.12. als Übertrag ins Folgejahr ein, und ein erneuter Abschluss überschreibt ihn, auch von Hand angepasste Überträge.' },
        { kind: 'prose', text:
            'Beispiel: Vollzeit mit 30 Tagen Anspruch, im Dezember 2025 eine Stunde Mehrarbeit und 4 genommene Urlaubstage.' },
        {
          kind: 'table',
          head: ['Situation', 'Überstunden-Übertrag', 'Urlaubs-Übertrag'],
          rows: [
            ['Erster Abschluss 2025', '+1,00 h', '26 Tage'],
            ['Nach nachträglicher Änderung (+1,00 h) erneut abgeschlossen', '+2,00 h', '26 Tage'],
          ],
        },
        { kind: 'prose', text:
            'Ändert sich ein abgeschlossenes Jahr nachträglich, zum Beispiel durch einen stornierten Urlaub, rechnet PraxisZeit den Übertrag nicht von selbst neu, sondern weist auf den veralteten Übertrag hin. Mit einem erneuten Jahresabschluss übernehmen Sie die neuen Werte. Wird ein Jahresabschluss gelöscht, entfernt PraxisZeit nur die Überträge, die ein Abschluss angelegt hat; von Hand eingetragene Überträge bleiben stehen, solange kein Abschluss sie überschrieben hat. Der Abschluss gilt für alle aktiven Mitarbeitenden und schließt auch Mitarbeitende ohne Stundenzählung ein, für sie zählt der Resturlaub.' },
        { kind: 'prose', text:
            '[Technische Details](https://github.com/phash/praxiszeit/blob/master/docs/BERECHNUNGEN.md#11-jahresabschluss--carryover): die genauen Formeln und weitere Fälle.' },
      ],
    },
  ],
  shots,
};
