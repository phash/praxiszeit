#!/usr/bin/env bash
#
# Doku-Abgleich für die Arbeitszeit-Blöcke (Spec
# docs/superpowers/specs/2026-10-08-arbeitszeit-bloecke-design.md, Abschnitt 16).
#
# Prüft die Nutzer- und Technik-Doku gegen den Code und gegeneinander:
#   code     – jeder Wortlaut, den die Doku zitiert, steht im App-Code (Gate)
#   mirror   – Kurzanleitungen und Schnellstart in frontend/public/help/ sind
#              byte-identisch zu docs/handbuch/ (HANDBUCH-ERSTELLEN.md ist intern,
#              nie spiegeln); die Download-Kopien der Handbücher werden erzeugt
#              und stehen in der Gruppe handbuch_md
#   handbuch_md – docs/handbuch/*.md und frontend/public/help/*.md der drei
#              Handbücher stimmen mit dem Generator überein (frontend/src/handbuch)
#   handbuch_pzweb – pzweb-Kopie des Handbuch-Codes stimmt mit dem Sync-Skript
#              überein (ohne PZWEB_DIR übersprungen, wenn ../pzweb kein Handbuch hat; mit PZWEB_DIR Fehler)
#   links    – jeder In-Page-Link (#anker) der Handbücher hat ein Ziel
#   weitere  – je Doku-Fläche Pflicht- und Verbotsbegriffe (eine Gruppe je Fläche)
#
# Aufruf:  bash scripts/check-doc-sync.sh <gruppe> [<gruppe>…]
#          bash scripts/check-doc-sync.sh all
# Exit 0 = alles stimmt; 1 = Abweichungen (eine Zeile je Fund); 2 = Aufruffehler.
set -uo pipefail
cd "$(dirname "$0")/.."

FAIL=0
CODE_DIRS=(frontend/src backend/app)

# need DATEI TEXT — TEXT muss wörtlich in DATEI stehen. CLAUDE.md steht für
# CLAUDE.md samt den ausgelagerten Fachregeln in .claude/rules/.
need() {
  local files=("$1")
  [ "$1" = CLAUDE.md ] && files+=(.claude/rules/*.md)
  grep -qF -e "$2" "${files[@]}" || { echo "FEHLT     $1: $2"; FAIL=1; }
}

# forbid DATEI TEXT — TEXT darf in DATEI nicht (mehr) stehen.
forbid() {
  local files=("$1")
  [ "$1" = CLAUDE.md ] && files+=(.claude/rules/*.md)
  if grep -qF -e "$2" "${files[@]}"; then echo "VERALTET  $1: $2"; FAIL=1; fi
}

# need_code TEXT [VARIANTE…] — mindestens eine Variante steht im App-Code.
# Tests zählen nicht (einen Wortlaut, der nur in einem Test steht, sieht niemand),
# die In-App-Doku auch nicht (DocViewer/helpContent zitieren die Wortlaute selbst
# und würden das Gate sonst ab Task 8 immer erfüllen). Binärdateien ebenso wenig:
# ein veraltetes __pycache__/*.pyc enthält Texte, die im Quelltext längst anders
# lauten oder nur über einen Zeilenumbruch verteilt stehen (-I, --exclude-dir).
need_code() {
  local v
  for v in "$@"; do
    if grep -rqIF --exclude-dir='__pycache__' \
         --exclude='*.test.ts' --exclude='*.test.tsx' \
         --exclude='DocViewer.tsx' --exclude='helpContent.tsx' \
         -e "$v" "${CODE_DIRS[@]}"; then
      return 0
    fi
  done
  echo "NICHT IM CODE: $1"; FAIL=1
}

# need_code_label DATEI TEXT — TEXT ist in DATEI eine eigene Beschriftung: ein
# JSX-Textknoten, der allein auf seiner Zeile steht, direkt vor einem Tag
# (TEXT<span…) oder zwischen zwei Tags (>TEXT<). Für kurze Knopf- und
# Feldtexte („Zurücksetzen", „Einzelheiten"): als bloßes Wort finden sie sich
# auch in Kommentaren, Fehlermeldungen und fremden Komponenten, und need_code
# bliebe grün, obwohl der zitierte Knopf längst anders heißt.
need_code_label() {
  if [[ -f "$1" ]] && awk -v t="$2" '
      { s = $0; sub(/^[ \t]+/, "", s); sub(/[ \t\r]+$/, "", s)
        if (s == t || index(s, t "<") == 1 || index($0, ">" t "<")) { f = 1; exit } }
      END { exit !f }' "$1"; then
    return 0
  fi
  echo "NICHT IM CODE: $2 ($1)"; FAIL=1
}

# Gate: Wortlaute, die die Doku dieses PRs zitiert (Spec 6.2, 8.3, 8.4, 11.4,
# 12.1, 12.3, 13.1, 13.3, 14). Weicht der Code ab, entscheidet Task 0 Step 3.
# Gesamtreview 1.20 B10: kurze Wortlaute, die auch in Kommentaren, fremden
# Komponenten oder Nachbartexten stehen („Anerkennen" in 18 Dateien,
# „automatisch geschlossen" in 18, „Anrechnung beantragen" in 11 …), trafen
# immer – das Gate blieb grün, auch wenn der zitierte Knopf längst anders hieß.
# Solche Einträge sind an ihre Komponente gebunden (need_code_label) oder auf
# den vollständigen Wortlaut geschärft, wie er im Code steht.
group_code() {
  # Dialog, Editor, Benutzerformular (PR3)
  need_code_label frontend/src/pages/admin/users/UserForm.tsx "Arbeitszeit anpassen…"
  need_code_label frontend/src/pages/admin/users/WorkingHoursModal.tsx "Arbeitszeit &amp; Wochenstunden"
  # Modus „Nach Arbeitsblöcken": Radio im Anlegen-Formular und Option des
  # Dialogs. Der bloße Wortlaut stand auch im JSDoc des Dialogs (Spec 12.1)
  # und hielt das Gate grün, wenn beide Beschriftungen anders hießen.
  need_code_label frontend/src/pages/admin/users/UserForm.tsx "Nach Arbeitsblöcken"
  need_code "['blocks', 'Nach Arbeitsblöcken']"
  need_code "Pause innerhalb der Blöcke"
  need_code "Keine Arbeitszeit-Blöcke hinterlegt"
  need_code "Ich habe die Auswirkungen geprüft und möchte speichern"
  need_code "vergangene Einträge bleiben unverändert"
  need_code 'Rückwirkend ab ${formatDate(requestedDate)} mit Neuberechnung'
  need_code "Nur eine Arbeitszeit-Änderung mit Neuberechnung kappt die"
  need_code "Arbeitszeit war falsch hinterlegt (Fehlerkorrektur)"
  need_code "Mit der beschäftigten Person vereinbart"
  need_code "Falsche Stempelzeiten bitte am Zeiteintrag korrigieren, nicht über die Arbeitszeit."
  need_code "Ich habe geprüft, dass die hinterlegte Arbeitszeit falsch war (Fehlerkorrektur)."
  need_code "Ich habe geprüft, dass die rückwirkende Änderung mit der beschäftigten Person vereinbart ist."
  need_code "Ich habe die Gründe geprüft."
  need_code "Mir ist bewusst, dass eine einseitige rückwirkende Kürzung vom Direktionsrecht nicht gedeckt ist."
  need_code "Auf den Mindestlohn für geleistete Stunden kann nicht verzichtet werden (§ 3 MiLoG)."
  need_code "Bei Minijob oder Vergütung in Mindestlohnhöhe kann die Kürzung"
  need_code "auf den vorherigen Stand zurücksetzen"
  need_code "Rückwirkend löschen mit Neuberechnung"
  need_code "Der vorherige Stand hat sich inzwischen geändert"
  need_code "Arbeitszeit-Fenster (Altbestand, nur Kappung)"
  need_code "In Arbeitszeit-Blöcke umwandeln"
  # Knopf im Altfenster-Bereich (Beschriftung wechselt mit „Fenster behalten");
  # „Fenster entfernen" allein trifft auch einen Kommentar desselben Dialogs.
  need_code "'Fenster behalten' : 'Fenster entfernen'"
  need_code "Die Arbeitszeit-Blöcke enden mit dieser Änderung"
  need_code "ohne Wirkung (keine Stundenzählung)"
  need_code "ist nicht länger als der doppelte Puffer"
  need_code "Für Jugendliche gelten strengere Pausen- und Schichtzeitregeln (§§ 11, 12 JArbSchG); PraxisZeit prüft diese nicht."
  need_code "Mit Betriebsrat ist die Änderung mitbestimmungspflichtig"
  need_code "Gespeichert wird mit Begründung; danach bitte den Jahresabschluss"
  need_code "nur rückwirkend mit Begründung oder abbrechen"
  need_code "Zeiteinträge neu berechnet"
  # Kappung und Hinweise (PR1/PR2)
  need_code "Die eingetragene Zeit wurde auf das hinterlegte Arbeitszeit-Fenster"
  need_code "Zwischen den Arbeitsblöcken ("
  need_code "liegt vollständig zwischen"
  need_code "Eingestempelt zwischen zwei Arbeitsblöcken"
  need_code "Zusätzlich werden zwischen den Arbeitsblöcken"
  need_code "beantragen Sie die Anrechnung"
  need_code "Durchgehend über die Lücke zwischen den Arbeitsblöcken gestempelt"
  need_code "Pause in der Lücke wird zusätzlich abgezogen"
  # Server-Hinweis (presence_service, f-String-Stück); der Rückfalltext in
  # arbzgWarnings („Laut Stempel mehr als …") erscheint nur ohne Serverdetail.
  need_code "§3 ArbZG: Laut Stempel "
  need_code "Arbeitszeit-Änderung ab"
  # Sichtbarkeit, Anerkennen, Anträge (PR2)
  need_code "zwischen den Blöcken nicht angerechnet"
  # Zusatzzeile des automatisch geschlossenen Eintrags (RawStampNote), mit und
  # ohne Kappung („… automatisch geschlossen um 23:59").
  need_code 'eingestempelt ${rawStart}, nicht ausgestempelt – automatisch geschlossen'
  need_code '${base} um ${effEnd}'
  need_code_label frontend/src/components/RawStampNote.tsx "Anrechnung beantragen"
  need_code_label frontend/src/components/CreditOverrideButton.tsx "Anerkennen"
  need_code 'Die gesamte gestempelte Zeit (${rawSpan}) wird angerechnet.'
  need_code "Automatisch geschlossener Eintrag: Bitte zuerst das tatsächliche Ende eintragen."
  need_code "Anerkannter Eintrag – Änderung bitte per Änderungsantrag." "Anerkannter Eintrag — Änderung bitte per Änderungsantrag."
  # Abwesenheit buchen an einem Tag mit anerkanntem Eintrag (absences.create_absence,
  # eigener Text seit Gesamtreview 1.20 B1; HANDBUCH-MITARBEITER 4.1).
  need_code "gibt es einen anerkannten Zeiteintrag – bitte an die Verwaltung wenden."
  # Buchung/Genehmigung ohne Tag mit geplanter Arbeitszeit (admin_helpers.
  # ZERO_HOURS_ABSENCE_DETAIL, Gesamtreview 1.20 B5; HANDBUCH-ADMIN 5 + 7, DocViewer).
  need_code "sind 0 Stunden geplant — an einem Tag ohne geplante Arbeitszeit kann keine Abwesenheit gebucht werden."
  # Veralteter Jahresübertrag (calculation_service.closed_year_warning_text) —
  # zitiert bei den Betriebsferien (HANDBUCH-ADMIN 11, DocViewer, Gesamtreview 1.20 B5).
  need_code "veraltet, bitte Jahresabschluss erneut ausführen."
  need_code_label frontend/src/pages/admin/ChangeRequests.tsx "Genehmigen und anerkennen"
  # „Eintrag ist anerkannt …" und „Anwesenheit nicht angerechnet: " prüfen die
  # vollständigen Wortlaute weiter unten (Task 4/Task 5).
  need_code 'NOT_CREDITED_HEADER = "Nicht angerechnet (Min)"'
  need_code "Neukappung (Arbeitszeit-Änderung)"
  need_code "Anrechnung anerkannt"
  need_code_label frontend/src/pages/admin/Reports.tsx "Anwesenheit laut Stempel"
  need_code "Eine Änderung des Puffers wirkt auf neue Einträge."
  need_code_label frontend/src/components/MyWorkScheduleCard.tsx "Meine Arbeitszeit"
  need_code "Pause zwischen den Arbeitsblöcken"
  need_code "Ihre Arbeitszeit wurde ab"
  need_code "Ihre Arbeitszeit wird in Blöcken hinterlegt."
  # Einstellungen: Abschnitt und Feld, die das Handbuch nennt
  need_code_label frontend/src/pages/admin/Settings.tsx "Soll-Arbeitszeit-Fenster"
  need_code "Puffer für Soll-Arbeitszeit-Fenster (Min.)"
  # Nachträge aus PR1–PR3 samt Reviews, die die Doku ebenfalls zitiert:
  # Datum beim Bearbeiten gesperrt (#502; im JSX umbrochen → zwei Stücke),
  # Rücksetzen mit 409, Notizlänge (Gesamtreview PR3), Dashboard-Hinweise (14).
  need_code "Das Datum bleibt beim Bearbeiten fest. Gehört die Zeit zu einem anderen Tag:"
  need_code "Eintrag löschen und oben über „Antrag“ einen Änderungsantrag für diesen Tag stellen."
  need_code "Einträge vergangener Tage können nur per Änderungsantrag geändert werden"
  # Neuanlage durch Mitarbeitende nur für heute (create_time_entry, 403) und
  # der Antragsdialog für einen vergangenen Tag (ChangeRequestForm).
  need_code "Einträge für vergangene Tage können nur per Änderungsantrag erstellt werden"
  need_code "Neuer Eintrag (vergangener Tag)"
  need_code "Der vorherige Stand hat sich inzwischen geändert – bitte die Vorschau neu laden."
  need_code "Notiz und Begründung zusammen höchstens 500 Zeichen."
  need_code "Ihre Arbeitszeit ändert sich ab"
  need_code "auf den vorherigen Stand zurückgesetzt (neu: "
  # Heute anerkannter Eintrag: kein Bearbeiten/Löschen, Schloss mit Hinweis
  # (TimeTracking CREDITED_TODAY_HINT, PR2 T16) und — seit Ultrareview 1.20
  # (Fund 1) schon am selben Tag — „Änderungsantrag stellen"/„Löschantrag stellen".
  # Die 409-Meldung oben erreicht die Oberfläche praktisch nicht mehr.
  need_code "Anerkannter Eintrag – Änderung per Änderungsantrag oder über die Verwaltung"
  need_code "Das Ende liegt in der Zukunft – die Änderung kann erst nach Arbeitsende beantragt werden."
  need_code "Änderungsantrag stellen"
  need_code "Löschantrag stellen"
  # Anrechnungsanträge (Gesamtreview PR2, Fund 1/4/5): zwei Knöpfe statt
  # „Genehmigen = Anerkennen", Nachfrage der Sammel-Genehmigung, Kennzeichen
  # unter Zeiterfassung → „Anträge", Anrechnung heute erst nach Arbeitsende.
  need_code "Ohne Anerkennen genehmigen"
  need_code_label frontend/src/pages/ChangeRequests.tsx "ohne Anerkennen genehmigt"
  need_code_label frontend/src/pages/admin/ChangeRequests.tsx "Anrechnung beantragt"
  need_code_label frontend/src/pages/ChangeRequests.tsx "Anrechnung beantragt"
  need_code "Genehmigen mit Anerkennen"
  need_code "Alle genehmigen"
  need_code " genehmigen, davon "
  need_code "Das Ende liegt in der Zukunft – die Anrechnung kann erst nach Arbeitsende beantragt werden."
  need_code "Antrag auf Anrechnung eingereicht"
  # Meldung für noch geöffnete alte Browser-Tabs (Release-Notes, Spec 11.4)
  # Im Code als zwei Python-Stringstücke umbrochen (admin_users.LEGACY_WINDOW_FIELDS_DETAIL).
  need_code "Bitte Seite neu laden: Die Arbeitszeit-Fenster (Soll-Beginn/Soll-Ende)"
  need_code "wurden durch Arbeitszeit-Blöcke ersetzt."
  # Task 3 (Admin-Handbuch „Arbeitszeit ändern"): Bearbeiten-Formular, Dialog,
  # Auswirkungs-Box (WhImpactBox), Verkürzungs-Kasten (ShorteningChoice),
  # Lösch-Bereich (WhDeletePanel), Plan-Hinweise, Verlauf, Dashboard-Hinweis.
  # Teile aus Template-Strings nur als zusammenhängende Stücke.
  # Kurze Beschriftungen an ihre Komponente gebunden: „Arbeitszeit heute" steht
  # auch über dem Stempel-Timer, „Einzelheiten" in einem Python-Kommentar,
  # „Zurücksetzen" in einem Kommentar von ImportXls und in der Fehlermeldung
  # „Fehler beim Zurücksetzen", „Stundenänderung" in rund zehn Dateien.
  need_code_label frontend/src/pages/admin/users/UserForm.tsx "Arbeitszeit heute"
  need_code "Noch nichts zu speichern — die Eingabe entspricht dem Stand, der"
  need_code "geplanter Verstoß gegen § 3 ArbZG; ein Eintrag "
  need_code "nach diesem Plan braucht beim Erfassen von Hand eine Begründung und wird beim Ausstempeln als Verstoß gemeldet."
  need_code "Automatisch erfasster Ausgangswert vor der ersten Stundenänderung"
  need_code "Rückwirkende Änderung"
  need_code "Betrifft bereits erfasste Zeiteinträge"
  need_code "Betrifft bereits gebuchte Abwesenheiten"
  need_code "Ändert Überstunden oder Urlaubsverbrauch"
  need_code "Auswirkung (Puffer "
  need_code "Tagessoll je Wochentag: "
  # Feste Monatsarbeitszeit (#377 2b): dieselbe Zeile als geplante Anwesenheit
  # (Gesamtreview 1.20, Fund 14 Nachzug).
  need_code "Geplante Anwesenheit je Wochentag: "
  need_code "Zeiteinträge: "
  need_code "ohne Rohstempel – nicht erweiterbar"
  need_code "1 offener Eintrag eines vergangenen Tages wird vorher automatisch geschlossen."
  need_code "1 Abwesenheit an einem Misch-Tag angeglichen "
  need_code "(Arbeit und Gutschrift am selben Tag)"
  need_code "Tage > 10 h: angerechnet bisher "
  need_code_label frontend/src/pages/admin/users/WhImpactBox.tsx "Einzelheiten"
  need_code "Das Überstundenkonto sinkt im Wirkungsbereich um "
  need_code " (höheres Soll), obwohl kein Eintrag angerechnete Zeit verliert"
  need_code "während die Person eingestempelt ist – das Überstundenkonto sinkt beim Ausstempeln."
  need_code "vergangene Tage bleiben unverändert"
  need_code "Eine einseitige rückwirkende Kürzung deckt das Direktionsrecht nicht (§ 106 GewO wirkt nur für die Zukunft); "
  need_code "Notiz und Begründung zusammen höchstens 500 Zeichen."
  need_code "Die Änderung liegt vollständig vor der Änderung ab "
  need_code "wirksam und im Verlauf stehen; ab "
  need_code " gilt wieder der vorherige Stand."
  need_code "Auswirkung des Löschens"
  need_code "Auswirkung der Rücksetzung"
  need_code_label frontend/src/pages/admin/users/WhDeletePanel.tsx "Zurücksetzen"
  need_code "Hinweis zu Ihrer Arbeitszeit"
  need_code "Arbeitszeit im Profil ansehen"
  need_code " neu berechnet, angerechnete Zeit "
  need_code " Überstundenkonto im Zeitraum "
  need_code " Rückwirkende Verkürzung – Grund: "
  need_code "wurde zurückgenommen."
  need_code "wh_change: 'Stundenänderung'"
  # Gesamtreview 1.20: Quelle `manual` heißt „Manuell" (seit die Zeiterfassung
  # Anlegen und Bearbeiten protokolliert, auch jede Selbsterfassung), dazu
  # „Ausstempeln" und „Automatisch geschlossen" statt der Rohwerte.
  need_code "manual: 'Manuell'"
  need_code "clock_out: 'Ausstempeln'"
  need_code "auto_close: 'Automatisch geschlossen'"
  # Spaltenkopf der Jahresübersicht (XLSX/ODS), den „Berichte" nennt.
  need_code '"Stundenänderungen",'
  need_code "Arbeitszeit-Änderung ab "
  # Task 4 (Admin-Handbuch übrige Abschnitte): Exportspalten (#498 → „Zeiteinträge"),
  # Antragsprüfung (Stempelzeile, Abweichung, Aktuell-Kasten), Quellen des
  # Protokolls, Puffertext (Settings), Anwesenheits-Hinweise (presence_service,
  # f-Strings nur als zusammenhängende Stücke), 24-Wochen-Auswertung (Reports).
  need_code '"Unterbrechung (Min)", "Zeiteinträge"'
  need_code "Eintrag ist anerkannt – die neuen Zeiten werden ungekappt angerechnet."
  # XLS-Import ohne „überschreiben": Ergebnis-Hinweis zur Tagespause
  # (xls_import_service._apply_day_breaks, Review-Nachzug B4; f-String-Stück).
  need_code "Pause an den Tag angepasst ("
  # XLS-Vorschau: Ruhezeit bis zu einem Folgetag, den nur der Bestand trägt
  # (xls_import_service._check_arbzg, Review-Nachzug B4; f-String-Stück).
  need_code "nächster vorhandener Eintrag beginnt "
  need_code "Zeiten weichen von den Stempeln ab (gestempelt "
  need_code " · nicht angerechnet aktuell "
  need_code "Nicht angerechnet (Lücke): "
  need_code 'AUDIT_SOURCE = "wh_reclamp"'
  need_code 'CREDIT_OVERRIDE_SOURCE = "credit_override"'
  # Auslöser der Abwesenheitszeile beim Anerkennen (Absatz „Anerkennen" und
  # Protokolltabelle zitieren ihn, Gesamtreview 1.20).
  need_code 'MIXED_DAY_TRIGGER = "an die anerkannte Arbeitszeit des Tages angeglichen"'
  need_code "zwischen zwei Blöcken; eine Lücke bis zum doppelten Puffer wird angerechnet."
  need_code "Einträge ändern sich durch das Speichern dieser Einstellung allein nicht."
  need_code "eine Ruhepause ist nicht erfasst ("
  need_code "Die Lücke gilt nur dann als Pause, wenn sie tatsächlich frei war."
  need_code "(abzüglich erfasster Pausen) – mehr als 10 Stunden. Angerechnet werden "
  need_code " h; die Höchstgrenze gilt für die tatsächliche Arbeitszeit."
  # Überschrift der Auswertung; zwei Kommentare in Reports.tsx tragen denselben
  # Wortlaut.
  need_code_label frontend/src/pages/admin/Reports.tsx "24-Wochen-Durchschnitt §3 ArbZG"
  need_code "Ø angerechnet / Werktag"
  need_code "Anwesenheit laut Stempel (Ø / Werktag)"
  need_code "Anwesenheit laut Stempel gesamt"
  need_code "Wochen &gt; 48 h laut Stempel"
  need_code "laut Stempel Ø &gt; 8 h"
  need_code_label frontend/src/pages/admin/Reports.tsx "keine Werktage im Zeitraum"
  # Audit 2026-11-07: neue Exportspalten (A2-4) und Berichte (A1-08, A2-6) — Handbuch zitiert sie.
  need_code 'STAMPED_HEADER = "Gestempelt (Von–Bis)"'
  need_code 'PRESENCE_HEADER = "Anwesenheit laut Stempel (Std)"'
  need_code 'BREAK_WAIVER_HEADER = "Pausenausnahme (§4 ArbZG)"'
  need_code 'AUTO_CLOSED_MARK = "automatisch geschlossen"'
  need_code_label frontend/src/pages/admin/Reports.tsx "Höchstarbeitszeit und Pausenausnahmen §3/§4 ArbZG"
  need_code_label frontend/src/pages/admin/Reports.tsx "Ausgeblendete Mitarbeitende einbeziehen"
  need_code_label frontend/src/pages/admin/Reports.tsx "Frist läuft"
  need_code "Anrechnung später neu berechnet wird, und die Grenze gilt für die tatsächliche Arbeitszeit."
  # Sammelzeile der Abwesenheits-Rückrechnung (admin_users._log_wh_change_retarget,
  # Review Task 4): Quelle „wh_change", Anlegen und Löschen.
  need_code "Abwesenheit(en) im Zeitraum "
  need_code "auf neues Tagessoll nachgezogen"
  need_code "auf den davor gültigen Wert zurückgerechnet"
  # Gesamtreview 1.20 B10 (Nachzug): Handbuch und CLAUDE.md zitieren die Zeilen
  # vollständig („Krank 4,0 h — Arbeitszeit-Änderung ab 15.03.2026", „Arbeitszeit-
  # Änderung zum 2026-09-01: …", „Löschung der Arbeitszeit-Änderung zum …").
  # „Arbeitszeit-Änderung ab" allein trifft auch reclamp_audit.py und
  # WhDeletePanel.tsx — ein umbenannter Auslöser blieb unentdeckt. Deshalb an
  # Aufruf und Format in admin_users._log_wh_change_retarget gebunden.
  need_code 'prefix="Arbeitszeit-Änderung", suffix="auf neues Tagessoll nachgezogen"'
  need_code 'prefix="Löschung der Arbeitszeit-Änderung", suffix="auf den davor gültigen Wert zurückgerechnet"'
  need_code '{prefix} zum {effective_from.isoformat()}: '
  need_code "trigger = f\"{prefix} ab {effective_from.strftime('%d.%m.%Y')}\""
  need_code ' h — {trigger}'
  # Task 5 (Mitarbeiter-Handbuch): Frühstart-Meldung, wie sie der Server schickt
  # (clock_in, Geviertstrich; der Rückfalltext in arbzgWarnings erscheint nie),
  # Zusatzzeile „angerechnet bis", Antragsformular „Anrechnung beantragen",
  # Profilkarte „Meine Arbeitszeit".
  need_code "Du hast vor deinem Soll-Beginn eingestempelt — angerechnet ab "
  # Gesamtreview 1.20: zweites Einstempeln auf demselben (gekappten) Beginn →
  # 409 statt 500 (time_entries._clock_in_start_taken_detail, f-String-Stücke).
  need_code "Einstempeln nicht möglich: Ein Zeiteintrag von heute beginnt bereits um "
  need_code "vorhandenen Eintrag in der Zeiterfassung bearbeiten oder nach {hhmm} "
  # XLS-Import: Zeilen außerhalb des Beschäftigungsfensters
  # (xls_import_service.employment_window_skip_reason, Vorschau und /confirm).
  need_code 'arbzg_warnings=[f"Wird übersprungen — {skip_reason}."]'
  # Gesamtreview B11: Tag, dessen §4-Pause die Zeilen nicht tragen
  # (xls_import_service.break_shortfall_skip_reason, f-String-Stücke).
  need_code 'f"die Pause nach § 4 ArbZG lässt sich mit den Zeilen dieses Tages nicht "'
  need_code 'f"abziehen (es fehlen {missing_minutes} Min). Bitte den Tag von Hand erfassen"'
  need_code 'reason = break_shortfall_skip_reason(missing) if missing else daily_limit_skip_reason(over)'
  # Audit 2026-11-07 (#538/#540): Wortlaute, die die Handbücher zitieren.
  need_code 'f"die Tagesarbeitszeit beträgt {net_minutes // 60}:{net_minutes % 60:02d} h und "'
  need_code 'f"überschreitet die Höchstgrenze von 10 h nach § 3 ArbZG. Bitte den Tag von Hand erfassen"'
  need_code 'return f"die Zeile überschneidet sich mit {what} (Zeiteinträge einer Person dürfen sich nicht überschneiden)"'
  need_code "f\"Überschneidung mit {what} am {day.strftime('%d.%m.%Y')}: Zeiteinträge \""
  need_code '"Die Begründung ist zu kurz – bitte in mindestens {BREAK_WAIVER_MIN_LENGTH} "'
  need_code '"Das Ende liegt in der Zukunft. Bitte nur bereits geleistete Arbeitszeit "'
  need_code 'f"{AUTO_CLOSE_NOTE_MARK} Nicht ausgestempelt – automatisch geschlossen, "'
  need_code 'f" Ausstempelversuch am {attempted_end.strftime('"'"'%d.%m.%Y'"'"')} "'
  need_code 'Dieser Eintrag ist länger als 6 Stunden und hat keine Pause.'
  need_code_label frontend/src/components/StampWidget.tsx 'Arbeitsende per Antrag nachtragen'
  need_code_label frontend/src/pages/TimeTracking.tsx '30 Min. Pause eintragen'
  need_code_label frontend/src/pages/TimeTracking.tsx 'Keine Pause gemacht – ohne Pause speichern'
  need_code 'Automatisch geschlossene Einträge – Ende fehlt'
  need_code ': übersprungen — {outside}."'
  need_code "return f\"Datum liegt nach dem letzten Arbeitstag ({last.strftime('%d.%m.%Y')})\""
  # Ultrareview 1.20 (Fund 2): XLS-Zeilen mit Datum in der Zukunft.
  need_code 'return "Datum liegt in der Zukunft"'
  need_code 'gestempelt ${rawEnd} · angerechnet bis ${effEnd}'
  need_code 'nach ${hm(breakMinutes)} h Pause'
  need_code "Die gesamte gestempelte Zeit soll angerechnet werden. Bitte begründen Sie, warum Sie in dieser Zeit gearbeitet haben."
  need_code "Der Eintrag wurde automatisch geschlossen – bitte das tatsächliche Ende angeben."
  need_code 'Wochenstunden: ${deHoursExact(today.weekly_hours)}'
  need_code ' Std/Woche`}'
  need_code "Feste Monatsarbeitszeit: "
  need_code "Ohne Stundenzählung: kein Tagessoll; die Arbeitszeit-Blöcke begrenzen die Anrechnung nicht."
  need_code "Anwesenheit nicht angerechnet: "
  # Review Task 5: übernommenes Arbeitszeit-Fenster (Spec 4.4) — Kartenhinweis
  # (MyWorkScheduleCard) und Zusatz im Dashboard-Hinweis (reclamp_audit.contract_text);
  # Knopf „Antrag" der Zeiterfassung, auf den der Datums-Hinweis (#502) verweist.
  need_code "Diese Zeiten begrenzen nur die Anrechnung der erfassten Zeit; das Tagessoll wird nicht aus ihnen berechnet."
  need_code '{base} · {window} (nur Kappung)'
  need_code_label frontend/src/pages/TimeTracking.tsx "Antrag"
  # Gesamtreview 1.20: nachträgliche Feiertags-/Bundesland-/Sondertag-Änderung
  # nennt Einträge mit veralteter Kappung (work_window_service.stale_clamp_hint).
  need_code "Zeiteinträge an geänderten Tagen behalten ihre bisherige Anrechnung gegen "
  need_code "wenn Sie ihn im Admin-Dashboard oder Monatsjournal öffnen und unverändert speichern "
  need_code "(fehlt dann eine gesetzliche Pause, ergänzen Sie sie)."
}

group_mirror() {
  local f
  # Die Handbücher (HANDBUCH-*.md, SO-RECHNET-PRAXISZEIT.md) sind keine Spiegel
  # mehr, sondern erzeugt: Vergleich gegen den Generator in group_handbuch_md.
  for f in CHEATSHEET-ADMIN CHEATSHEET-MITARBEITER SCHNELLSTART; do
    cmp -s "docs/handbuch/$f.md" "frontend/public/help/$f.md" \
      || { echo "SPIEGEL   frontend/public/help/$f.md weicht von docs/handbuch/$f.md ab"; FAIL=1; }
  done
}

group_links() {
  python3 - docs/handbuch/*.md docs/BERECHNUNGEN.md docs/GLOSSAR.md <<'PY' || FAIL=1
import re
import sys


def slug(heading):
    # GitHub-Anker: Kleinbuchstaben, Satzzeichen weg (Umlaute bleiben), Leerzeichen -> "-"
    text = re.sub(r"[`*]", "", heading).strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


bad = 0
for path in sys.argv[1:]:
    with open(path, encoding="utf-8") as fh:
        body = re.sub(r"```.*?```", "", fh.read(), flags=re.S)
    anchors, seen = set(), {}
    for m in re.finditer(r"^#{1,6} (.+?)\s*$", body, re.M):
        s = slug(m.group(1))
        n = seen.get(s, 0)
        seen[s] = n + 1
        anchors.add(s if n == 0 else f"{s}-{n}")
    anchors |= set(re.findall(r'<a id="([^"]+)"', body))
    for m in re.finditer(r"\]\(#([^)\s]+)\)", body):
        if m.group(1) not in anchors:
            print(f"LINK      {path}: #{m.group(1)} hat kein Ziel")
            bad = 1
sys.exit(bad)
PY
}

group_admin_bloecke() {
  local f=docs/handbuch/HANDBUCH-ADMIN.md
  need "$f" '<a id="bloecke-hinterlegen"></a>'
  need "$f" '### Wie hinterlege ich Arbeitszeit-Blöcke?'
  need "$f" 'Tagessoll = Summe der Blöcke minus diese Pause'
  need "$f" '14:45–18:00 = **7:30 h**'
  need "$f" 'Wer von 08:00 bis 18:00 durchstempelt, bekommt 08:00–12:15 und 14:45–18:00'
  need "$f" 'gestempelt 08:00–16:00 · angerechnet 5:30 h · 2:30 h zwischen den Blöcken nicht angerechnet'
  need "$f" '<a id="nicht-angerechnet-anerkennen"></a>'
  need "$f" 'Dann wird die gesamte gestempelte Zeit angerechnet'
  need "$f" 'Nichtanrechnung ersetzt keine Vergütungsentscheidung'
  need "$f" '**Bekannte Grenze:**'
  # Review Task 2: der Antragssatz hängt nur an Lückentexten geschlossener
  # Einträge (Spec 6.2), nie am Einstempeln.
  forbid "$f" 'Mitarbeitende lesen an den Lückenhinweisen zusätzlich'
  # Review Task 2: Reparaturweg für Feiertagseinträge aus ≤ 1.19.2 (#484) bleibt.
  # Review Task 2: Formular kennt den Modus „Nach Tagen", keinen Haken mehr.
  need "$f" '`Nach Tagen` (Stunden je Wochentag)'
  forbid "$f" 'Bei individuellen Tagesstunden (ebenfalls Viertelstunden je Wochentag)'
  # Review Task 2: Altfenster kappen seit 1.20 auch den Auto-Close (bis 1.19.3
  # blieb 23:59 ungekappt, Spec E36/E42) — „genau wie vorher" verschwieg das.
  forbid "$f" 'Diese Fenster kappen weiter genau wie vorher'
  # Review Task 2: hh:45 gilt nur beim Standardpuffer, der Puffer ist einstellbar (§ 13).
  need "$f" 'Standard 15, zulässig 0 bis 1439'
  forbid "$f" 'Bei einem Blockbeginn zur vollen Stunde landet'
  # Gesamtreview PR4/V1: zweiter Grenzfall P18 — ein eingetragenes Ende genau
  # auf dem wirksamen Ende bleibt Echo (end_is_correction), Anerkennen → 400.
  # Task C1 (1.23): Hinweise, die der Umbau auf das grafische Handbuch verlor, neu formuliert.
  need "$f" 'Arbeitszeit-Fenster (Altbestand, nur Kappung)'
  need "$f" 'In Arbeitszeit-Blöcke umwandeln'
  need "$f" 'Eine Änderung in den Modi Gleichmäßig oder Nach Tagen übernimmt ein Altfenster, solange Sie es nicht entfernen – für Altfenster gilt also nicht, dass der Moduswechsel die Blöcke beendet'
  need "$f" 'Bis Version 1.19.2 wurde außerdem ein Feiertag auf einem Werktag wie ein normaler Arbeitstag gekappt'
  need "$f" 'speichern ihn unverändert, wird er mit der tatsächlich gestempelten Zeit neu berechnet.'
  need "$f" 'Das automatisch gesetzte 23:59 ist kein Stempel.'
  need "$f" 'Auch ein tatsächliches Ende um **23:59**'
  # Fix-Runde 1: die Ausnahmen der 23:59-Regel (Echo bei nicht gekapptem Auto-Close, Werktag ohne Block = 0 h).
  need "$f" 'steht als Ende schon 23:59; ein erneut gespeichertes 23:59 lässt sich dann nicht vom automatischen Wert unterscheiden, und die Kennzeichnung bleibt.'
  need "$f" 'An einem Werktag ohne Block (bei Personen mit Blöcken) zählt der automatisch geschlossene Eintrag 0 h.'
  need "$f" 'Ebenso bleibt die Kennzeichnung, wenn das eingetragene Ende genau dem angerechneten Ende entspricht (z. B. 18:15)'
  need "$f" 'Schichtzeit inklusive Lücke höchstens 10 h; weitere Grenzen wie §§ 8, 15 JArbSchG kommen hinzu). PraxisZeit prüft nur die Grenzen für Erwachsene, nicht diese.'
  need "$f" 'Mitarbeitende können einen solchen Eintrag weder selbst ändern noch löschen'
  need "$f" 'Am 05.10.2026 gibt es einen anerkannten Zeiteintrag – bitte an die Verwaltung wenden.'
  forbid "$f" 'Soll-Arbeitszeiten je Wochentag'
  forbid "$f" 'Soll-Arbeitszeit-Fenster, #201'
  forbid "$f" '#soll-arbeitszeiten-soll-arbeitszeit-fenster-201'
}

group_admin_aendern() {
  local f=docs/handbuch/HANDBUCH-ADMIN.md
  need "$f" 'öffnet den Dialog „Arbeitszeit'
  need "$f" 'Arbeitszeit anpassen…'
  need "$f" 'Arbeitszeit & Wochenstunden'
  need "$f" 'Nach Arbeitsblöcken'
  need "$f" 'Tagessoll = Summe der Blöcke minus diese Pause'
  need "$f" 'Ich habe die Auswirkungen geprüft und möchte speichern'
  need "$f" 'Rückwirkend ab … mit Neuberechnung'
  need "$f" '**Verkürzung:** Verliert ein Eintrag angerechnete Zeit'
  need "$f" 'Falsche Stempelzeiten bitte am Zeiteintrag korrigieren, nicht über die Arbeitszeit.'
  need "$f" 'Arbeitszeit war falsch hinterlegt (Fehlerkorrektur)'
  need "$f" 'Mit der beschäftigten Person vereinbart'
  need "$f" 'bestätigen Sie den Haken zum gewählten Grund'
  need "$f" 'Reicht die Änderung in ein abgeschlossenes Jahr, weist der Dialog darauf hin'
  need "$f" 'auf den vorherigen Stand zurück'
  need "$f" 'rückwirkend nur mit Grund'
  need "$f" 'Auch eine Erhöhung kann eine Verkürzung sein'
  need "$f" 'Hinweis zu Ihrer Arbeitszeit'
  need "$f" 'Neukappung (Arbeitszeit-Änderung)'
  need "$f" 'Quelle „Stundenänderung“'
  # Task C1: Recht/Mitbestimmung, Grundtyp-Präfixe, 500-Zeichen-Regel, Rücksetzung.
  need "$f" 'Ändert sich durch die Blöcke der Umfang der Arbeitszeit (Tagessoll/Wochenstunden), ist das eine Vertragsänderung'
  need "$f" 'und die Kappung als technische Einrichtung (Nr. 6) mitbestimmungspflichtig; ohne Zustimmung des Betriebsrats ist die Maßnahme in der Regel unwirksam.'
  need "$f" 'Vereinbarte Arbeitszeiten sind schriftlich nachzuweisen, eine Änderung spätestens am Tag des Wirksamwerdens (§§ 2, 3 NachwG).'
  need "$f" 'PraxisZeit prüft das nicht und ersetzt keine Rechtsberatung'
  need "$f" 'Offene Einträge vergangener Tage (vergessenes Ausstempeln) schließt PraxisZeit vorher automatisch und rechnet sie danach regulär neu'
  need "$f" 'bei Minijob-Einstellungen der 1. des Folgemonats'
  need "$f" 'statt den Vertrag dieser Änderung zu überschreiben'
  need "$f" '\[Erfassungsfehler korrigiert\]'
  need "$f" '\[Einvernehmlich vereinbart\]'
  need "$f" 'Grund, Begründung und Notiz speichert PraxisZeit zusammen im Notizfeld der Änderung, höchstens 500 Zeichen'
  need "$f" 'Notiz und Begründung zusammen höchstens 500 Zeichen.'
  need "$f" 'Der vorherige Stand hat sich inzwischen geändert – bitte die Vorschau neu laden.'
  need "$f" 'weil in einem zweiten Fenster eine weitere Änderung dazwischen angelegt wurde'
  need "$f" 'Eine Änderung, die erst nach heute beginnt, verkürzt beim Löschen nichts'
  need "$f" 'meist heute, morgen, wenn die Person heute schon gestempelt hat oder eingestempelt ist'
  need "$f" 'enden die Arbeitszeit-Blöcke mit dieser Änderung'
  need "$f" 'steht im Dialog „geplant“ statt „Tagessoll“ bzw. „Wochensoll“'
  need "$f" 'heute gültigen Stand, auch nach dem Wirkungsdatum einer zukunftsdatierten Änderung'
  forbid "$f" 'Wochenstunden anpassen…'
  forbid "$f" 'Wochenstunden & Tagesplan'
  forbid "$f" 'Wochenstunden-Änderung ab'
  # Nachträge aus PR3 samt Reviews (Code maßgeblich, Gate Task 0):
  # Verlauf beginnt mit „Ab" (WorkingHoursModal), Bestätigung auch bei reiner
  # Saldo-/Urlaubswirkung, Urlaub/ArbZG-Befunde stehen außerhalb „Einzelheiten"
  # (18a), Notizfeld begrenzt, Rücksetzung mit 409 bei Zwischenzeile
  # (Gesamtreview PR3), Dashboard-Hinweis ohne verschachtelte Klammern.
  need "$f" 'sinkt das Überstundenkonto im Wirkungsbereich'
  need "$f" '`Einzelheiten` listet jeden Eintrag'
  need "$f" '**Begründung:** 10 bis 400 Zeichen.'
  forbid "$f" '(gleichmäßig, 5 Tage))'
  forbid "$f" '**Stundenänderungen:**'
  # Review Task 3: Löschen gibt es nur an der jüngsten Zeile (kein P25). Ab heute
  # → Rücksetzung ab morgen; nach heute → Löschen verkürzt nie. Eine Verkürzung
  # ohne Rücksetzung tritt in der Oberfläche praktisch nicht auf.
  forbid "$f" 'Ist keine Rücksetzung möglich'
  # Review Task 12: auch eine Erhöhung ab heute verkürzt, wenn die Person heute
  # schon gestempelt hat oder eingestempelt ist (earliest_lossless_date = morgen).
  forbid "$f" '„Ab heute" bleibt ohne Grund möglich'
  # Gesamtreview 1.20 B10: die Endung „vergangene Tage bleiben unverändert"
  # hängt nur daran, dass kein Eintrag verliert (workingHoursTexts.losslessLabel,
  # Grund 'entries') – sie kommt auch, wenn nur eine Abwesenheits-Gutschrift sinkt.
  forbid "$f" 'verliert kein Eintrag, sondern nur das Überstundenkonto'
  need "$f" 'Verliert ein Eintrag angerechnete Zeit, sinkt das Überstundenkonto im Wirkungsbereich'
  # Review Task 4: die wh_change-Sammelzeile (nur wenn Abwesenheiten nachgezogen werden).
  need "$f" 'eine Sammelzeile „Stundenänderung“ ohne Datum'
}

group_admin_rest() {
  local f=docs/handbuch/HANDBUCH-ADMIN.md
  # Die Version im Kopf (und ihre Übereinstimmung mit frontend/package.json) prüft die Gruppe versionen.
  need "$f" 'Unter Netto steht bei gekappten Zeilen die nicht angerechnete Zeit'
  need "$f" '| Unterbrechung (Min), Zeiteinträge |'
  need "$f" '| Nicht angerechnet (Min) |'
  # Audit 2026-11-07 A2-4: tatsächliche Stempel in den Exporten (Code: export_service.day_stamps).
  need "$f" '| Gestempelt (Von–Bis), Anwesenheit laut Stempel (Std)'
  forbid "$f" 'Nicht angerechnet (Min)** (letzte Spalte, ab 1.20.0)'
  # Fix-Runde Audit 2026-11-07: Rohstempel stehen seit A2-4 in den Exporten,
  # Krankheit/Fortbildung sind im Durchschnitts-Nenner neutral (A1-13).
  forbid "$f" 'Rohstempel stehen weiterhin nicht in den Exportdateien'
  forbid "$f" 'Krankheits-, Fortbildungs- und Überstundenausgleichstage bleiben Werktage'
  need "$f" 'ohne Tage mit Urlaub, Krankheit, Fortbildung, Sonstiges oder Freistellung'
  need "$f" 'Genehmigen und anerkennen'
  need "$f" 'Ohne Anerkennen genehmigen'
  need "$f" 'Eintrag ist anerkannt – die neuen Zeiten werden ungekappt angerechnet.'
  need "$f" 'Pause an den Tag angepasst (0 → 30 Min)'
  # Gesamtreview 1.20: XLS-Zeilen außerhalb des Beschäftigungsfensters.
  need "$f" 'Wird übersprungen — Datum liegt nach dem letzten Arbeitstag (25.09.2026).'
  need "$f" 'Wird übersprungen — Datum liegt nach dem letzten Arbeitstag (25.09.2026).'
  need "$f" 'Wird übersprungen — Datum liegt in der Zukunft.'
  # Gesamtreview 1.20: die Ergebnisliste heißt wie die Vorschau (#462) „Hinweise"
  # — sie trägt auch die Gründe übersprungener Zeilen, keine ArbZG-Warnungen allein.
  need "$f" 'der Grund jeder übersprungenen Zeile'
  need "$f" 'Ruhezeit (§ 5) und Nachtarbeit (§ 6), die der Server bei der Bestätigung prüft'
  forbid "$f" 'sowie die ArbZG-Warnungen (einschließlich'
  need_code "weitere Gründe bei den Hinweisen)."
  need_code_label frontend/src/pages/admin/ImportXls.tsx '{result.warnings.length} Hinweis(e)'
  forbid frontend/src/pages/admin/ImportXls.tsx 'ArbZG-Warnung(en)'
  forbid frontend/src/pages/admin/ImportXls.tsx '>ArbZG-Warn.<'
  need "$f" '| Arbeitszeit-Änderungen und Anerkennungen |'
  # Gesamtreview 1.20: Quellen-Label „Manuell" statt „Admin" (auditSources.ts) —
  # Handbuch §9, In-App-Hilfe und Kontexthilfe des Änderungsprotokolls.
  need frontend/src/constants/helpContent.tsx 'Spalte „Quelle": Manuell'
  forbid frontend/src/constants/helpContent.tsx 'Spalte „Quelle": Admin'
  # Gesamtreview 1.20: das Anerkennen an einem Misch-Tag schreibt zusätzlich je
  # angeglichener Abwesenheit eine Zeile (credit_override_service, Fund 1) —
  # die Protokolltabelle nannte nur die Zeile des Eintrags.
  need "$f" 'Neukappung (Arbeitszeit-Änderung)'
  need "$f" 'Jeder gekappte Eintrag merkt sich seinen Puffer und behält ihn, auch wenn er später bearbeitet wird'
  need "$f" 'gespeicherte Einträge ändern sich durch das Speichern allein nicht'
  need "$f" 'Anwesenheit laut Stempel'
  need "$f" 'Nicht angerechnete Zeit steht als Zusatzzeile unter der Uhrzeit'
  need "$f" 'Ist** ist die angerechnete Zeit – bei Arbeitszeit-Blöcken nach der Kappung'
  forbid "$f" '#6-benutzer-verwalten'
  forbid "$f" 'Version 2.8 | Stand'
  forbid "$f" 'Ist ein **Soll-Arbeitszeit-Fenster** hinterlegt'
  forbid "$f" 'auf das Fenster gekappte Zeit'
  forbid "$f" 'Kappung auf das Arbeitszeit-Fenster'
  forbid "$f" '**Arbeitsblöcke** die einzelnen Blöcke'
  forbid "$f" 'inkl. Unterbrechung und Arbeitsblöcke'
  # Über den Plan hinaus (Review Focus 3, Code maßgeblich): auch die PDF-Zeile
  # nennt gestempelte Einträge nicht „Blöcke"; Spalte „Arbeitsblöcke" gibt es nicht mehr.
  forbid "$f" 'Im **PDF** stehen die Blöcke'
  forbid "$f" 'die Spalte „Arbeitsblöcke"'
  forbid "$f" 'wenn ein Arbeitszeit-Fenster hinterlegt ist'
  # Antragsprüfung (Gesamtreview PR2, Fund 2): „Genehmigen und anerkennen"
  # rechnet die BEANTRAGTEN Zeiten ungekappt an; die Prüfung zeigt die Stempel.
  need "$f" 'Weichen die beantragten Zeiten von den Stempeln ab, steht das rot unter **Gewünscht**'
  need "$f" 'Unter **Aktuell** stehen die nicht angerechnete Lücke und die Stempel des Eintrags'
  # XLS-Vorschau (PR2 Task 12 + Review): Netto vom Server, Anwesenheitshinweise,
  # Konfliktzeile kann beide Kennzeichen tragen.
  # 24-Wochen-Auswertung (PR2 Task 9 + Reviews): bis 1.19.3 nicht dokumentiert.
  need "$f" '| 24-Wochen-Durchschnitt §3 ArbZG |'
  need "$f" 'angerechnet und laut Stempel je Werktag'
  need "$f" '| Höchstarbeitszeit und Pausenausnahmen §3/§4 ArbZG |'
  forbid "$f" '„keine Soll-Arbeitstage"'
  # Review Task 4: §9 erklärt auch die wh_change-Sammelzeile (Code:
  # admin_users._log_wh_change_retarget, Spec 10.3).
  need "$f" 'je Änderung eine Sammelzeile (Wirkungsdatum, neu berechnete Einträge, Grund)'
  need "$f" 'je nachgezogener Abwesenheit eine Zeile „Stundenänderung“ mit altem und neuem Stundenwert'
  need "$f" 'Quelle „Stundenänderung“'
  # Task C1: Jugendliche, Pause und Lücke, Halbtage ohne Stundenzählung.
  need "$f" 'Für Jugendliche gelten strengere Pausen- und Schichtzeitregeln (§§ 11, 12 JArbSchG'
  need "$f" 'Durchgehend über die Lücke zwischen den Arbeitsblöcken gestempelt'
  need "$f" 'Pause in der Lücke wird zusätzlich abgezogen'
  # Review Task 4 (2. Runde): Die Anwesenheitsprüfungen gelten für alle
  # (Erwachsenenschwellen, kein Kennzeichen „jugendlich" im Code); nur die
  # strengeren JArbSchG-Regeln prüft PraxisZeit nicht (Spec 8.3).
  forbid "$f" 'prüft PraxisZeit keine dieser Grenzen'
  # „Ist" ist die angerechnete Zeit (net_hours, nach der Kappung, 18.3),
  # nicht die tatsächlich erfasste bzw. geleistete (Begriffsregel des Plans).
  need "$f" 'Ist** ist die angerechnete Zeit – bei Arbeitszeit-Blöcken nach der Kappung'
  forbid "$f" '| **Ist** | Tatsächlich erfasste Arbeitszeit'
  forbid "$f" '| **Ist** | Tatsächlich geleistete Stunden'
}

# Review Task 4: Die 48-h-Wochengrenze nennt der Code als § 3 ArbZG
# (WEEKLY_HOURS_WARNING, PRESENCE_WEEKLY_HOURS); § 14 regelt außergewöhnliche
# Fälle. Alle Flächen, die die Wochenwarnung einem Paragraphen zuordnen.
group_arbzg_48h() {
  local f=docs/handbuch/HANDBUCH-ADMIN.md
  need "$f" '| § 3: mehr als 8 Stunden am Tag, mehr als 48 Stunden in der Woche | Warnung |'
  need "$f" '| § 3: mehr als 8 Stunden am Tag, mehr als 48 Stunden in der Woche | Warnung |'
  forbid "$f" 'Warnung | § 14 ArbZG'
  forbid "$f" 'Außergewöhnliche Fälle: 48h/Woche Warnschwelle'
  need docs/handbuch/CHEATSHEET-ADMIN.md '| Wochenstunden | > 48h | Warnung | §3 |'
  forbid docs/handbuch/CHEATSHEET-ADMIN.md '| Wochenstunden | > 48h | Warnung | §14 |'
  forbid frontend/src/components/DocViewer.tsx '§14 (48h-Wochenwarnung)'
  forbid frontend/src/components/DocViewer.tsx '>§14</td><td className="px-3 py-2 border border-gray-200 text-gray-600">48h-Wochenwarnung'
}

group_mitarbeiter() {
  local f=docs/handbuch/HANDBUCH-MITARBEITER.md
  # Version im Kopf: Gruppe versionen.
  need "$f" 'Hat Ihre Praxis **Arbeitszeit-Blöcke** für Sie hinterlegt, wird nur die Zeit innerhalb der Blöcke angerechnet'
  need "$f" 'Diese Zeiten begrenzen nur die Anrechnung der erfassten Zeit; das Tagessoll wird nicht aus ihnen berechnet.'
  need "$f" 'gestempelt 08:00–16:00 · angerechnet 5:30 h · 2:30 h zwischen den Blöcken nicht angerechnet'
  need "$f" 'schließt einen offenen Eintrag eines früheren Tages automatisch'
  need "$f" 'Anrechnung beantragen'
  need "$f" 'Anerkannter Eintrag – Änderung per Änderungsantrag oder über die Verwaltung'
  need "$f" 'Es darf nicht in der Zukunft liegen'
  need "$f" 'ohne Anerkennen genehmigt'
  need "$f" 'Meine Arbeitszeit'
  need "$f" 'Hinweis zu Ihrer Arbeitszeit'
  need "$f" 'Nicht angerechnet heißt nicht unbezahlt'
  # Task C1: automatisch geschlossen, Lücke und Pause, Abwesenheit über anerkanntem Eintrag.
  need "$f" 'Auch ein tatsächliches Ende um **23:59**'
  need "$f" 'steht als Ende schon 23:59; ein erneut gespeichertes 23:59 lässt sich dann nicht vom automatischen Wert unterscheiden, und die Kennzeichnung bleibt.'
  need "$f" 'An einem Werktag ohne Block zählt der automatisch geschlossene Eintrag 0 h.'
  need "$f" 'Maßgeblich ist, ob die Arbeit angeordnet, gebilligt oder geduldet war (§ 611a, § 612 BGB).'
  need "$f" 'Ebenso bleibt die Kennzeichnung, wenn Sie genau das angerechnete Ende (z. B. 18:15) eintragen'
  need "$f" 'Durchgehend über die Lücke zwischen den Arbeitsblöcken gestempelt – eine Ruhepause ist nicht erfasst'
  need "$f" 'Pause in der Lücke wird zusätzlich abgezogen'
  need "$f" 'Am 05.10.2026 gibt es einen anerkannten Zeiteintrag – bitte an die Verwaltung wenden.'
  forbid "$f" 'erfassten Blöcke'
  forbid "$f" 'vergessener Nachmittagsblock'
  forbid "$f" '#33-soll-arbeitszeiten-und-anrechnung'
  forbid "$f" 'Soll-Arbeitszeit hinterlegt'
  forbid "$f" 'Soll-Zeiten für Sie hinterlegt'
  forbid "$f" 'Änderung beantragen'
  # Über den Plan hinaus (Code maßgeblich, Gate Task 0):
  # Fußzeile wie der Kopf auf 1.20.0.
  forbid "$f" 'Mitarbeiter-Handbuch v2.8'
  # Frühstart-Meldung so, wie der Server sie schickt (clock_in): Geviertstrich
  # und konkrete Uhrzeit; den Rückfalltext mit Halbgeviertstrich gibt es nicht.
  forbid "$f" 'eingestempelt – die Anrechnung beginnt ab dem frühestmöglichen Zeitpunkt'
  # Gesamtreview 1.20: zweites Einstempeln vor der Hülle → 409 (clock_in).
  # Alle Zusatzzeilen aus Spec 13.1, auch Ende gekürzt, Hülle + Lücke, Pause,
  # dazu die Monatssumme im Journal (13.2).
  # Anwesenheits-Hinweis bei durchgestempelter Lücke (presence_service, 8.3).
  # Antragsformular „Anrechnung beantragen" (ChangeRequestForm): Hinweis, festes
  # Datum, tatsächliches Ende beim automatisch geschlossenen Eintrag.
  need "$f" 'klicken Sie darunter auf `Anrechnung beantragen`, begründen Sie kurz'
  need "$f" 'tragen Sie dort Ihr tatsächliches Ende ein'
  # V1 (Spec P18, Entschieden 2026-10-11): ein echtes Ende 23:59 ist eintragbar.
  # Gesamtreview PR4/V1: zweiter Grenzfall P18 — ein eingetragenes Ende genau
  # auf dem wirksamen Ende bleibt Echo, auch im Antrag „Anrechnung beantragen"
  # (ChangeRequestForm.lacksActualEnd / credit_override_service.lacks_actual_end).
  # Gesamtreview PR4/V1: Abwesenheit an einem Tag mit anerkanntem Eintrag →
  # 409 (absences.create_absence, PR2 Review Task 5), Abschnitt 4.1. Eigener
  # Text seit Gesamtreview 1.20 B1 — „bitte per Änderungsantrag" passte nicht
  # (kein Antrag bucht dort eine Abwesenheit, für heute gar keiner).
  forbid "$f" 'lehnt PraxisZeit die Buchung ab: *„Anerkannter Eintrag'
  forbid frontend/src/components/DocViewer.tsx 'lehnt PraxisZeit die Buchung ab: „Anerkannter Eintrag'
  # #502: Datum beim Bearbeiten gesperrt, ein anderes Datum nur per Antrag
  # (TimeTracking, im JSX über zwei Zeilen umbrochen).
  need "$f" 'Beim Bearbeiten bleibt das Datum fest.'
  # Dashboard-Hinweis laut Code (reclamp_audit.notice_text): ohne verschachtelte
  # Klammern, Arbeitstage nur bei Änderung, Rücksetzung und Rücknahme.
  need "$f" 'Hinweis zu Ihrer Arbeitszeit'
  need "$f" 'Arbeitszeit im Profil ansehen'
  forbid "$f" '(gleichmäßig, 5 Tage))'
  # Profilkarte (MyWorkScheduleCard): Tage mit „ · ", Wochenstunden mit Komma.
  need "$f" 'listet jede Änderung mit dem Datum, ab dem sie gilt'
  # „Ist" ist die angerechnete Zeit (net_hours), Begriffsregel des Plans wie
  # im Admin-Handbuch (Review Task 4).
  need "$f" '**Netto** ist die angerechnete Arbeitszeit'
  forbid "$f" 'Ihr **Ist** ist Ihre tatsächlich erfasste Arbeitszeit'
  # Review Task 5: übernommenes Arbeitszeit-Fenster (Spec 4.4) — kappt, das
  # Soll kommt weiter aus Wochenstunden/Tageswerten; Kartenhinweis und
  # Dashboard-Zusatz laut Code, §5 nennt die Ausnahme.
  # Review Task 5: Datum gesperrt nur bei heutigen Einträgen; für die gibt es
  # keinen Änderungsantrag, der Weg ist Löschen + Knopf „Antrag".
  forbid "$f" 'Ein anderes Datum gibt es nur per Antrag (→ [Abschnitt 3.5]'
  # Review Task 5 (2. Runde): die Spalte „Netto" der Eintragsliste zeigt
  # net_hours (TimeTracking.tsx) — die angerechnete Zeit, nicht die gestempelte.
  need "$f" '**Netto** ist die angerechnete Arbeitszeit nach Abzug der Pause'
  forbid "$f" 'Tatsächliche Nettoarbeitszeit'
  # Review Task 5 (2. Runde): „+ Neuer Eintrag" speichert für Mitarbeitende nur
  # heute (create_time_entry: 403 für jedes andere Datum); ein vergangener Tag
  # geht über den Knopf „Antrag" (ChangeRequestForm, Typ create).
  need "$f" 'Vergangene Tage nur per Antrag'
  need "$f" 'Änderungsantrag: Neuer Eintrag (vergangener Tag)'
  forbid "$f" 'einen vergangenen Tag nachtragen möchten'
  # Gesamtreview 1.20: Name und E-Mail ändert jede Person selbst (Profile.tsx
  # „Bearbeiten" → PUT /auth/profile, Art. 16 DSGVO) — nicht „vom Administrator
  # hinterlegt" wie Rolle, Urlaubstage und Arbeitszeit.
  forbid "$f" '**persönlichen Daten** (vom Administrator hinterlegt)'
  need "$f" '`Bearbeiten`: Vorname, Nachname und E-Mail ändern'
  need frontend/src/pages/Profile.tsx "{showProfileEdit ? 'Abbrechen' : 'Bearbeiten'}"
}

group_kurz() {
  local a=docs/handbuch/CHEATSHEET-ADMIN.md
  local m=docs/handbuch/CHEATSHEET-MITARBEITER.md
  local s=docs/handbuch/SCHNELLSTART.md
  need "$a" '### Arbeitszeit-Blöcke (ab 1.20.0)'
  need "$a" '### Arbeitszeit ändern (Wochenstunden, Tagesplan, Blöcke)'
  need "$a" 'Arbeitszeit anpassen…'
  need "$a" 'Nach Arbeitsblöcken'
  need "$a" 'Nicht angerechnet (Min)'
  need "$a" 'Genehmigen und anerkennen'
  need "$a" 'Ohne Anerkennen genehmigen'
  need "$a" 'auf den vorherigen Stand zurücksetzen'
  need "$a" '[Erfassungsfehler korrigiert]'
  need "$a" 'Nichtanrechnung ersetzt keine Vergütungsentscheidung'
  forbid "$a" 'Wochenstunden anpassen…'
  forbid "$a" 'Wochenstunden & Tagesplan'
  forbid "$a" '### Soll-Arbeitszeit-Fenster (#201)'
  # Über den Plan hinaus (Code maßgeblich, Gate Task 0): der alte
  # Formularbereich beim Anlegen (#201) und die Tagesstunden-Felder bei
  # ausgeschalteter Stundenzählung (UserForm blendet die ganze Auswahl
  # „Arbeitszeit" aus); Löschen nur an der jüngsten Verlaufszeile, Rücksetzung
  # mit 409 bei Zwischenzeile, Notizfeld begrenzt (Gesamtreview PR3);
  # echtes Ende 23:59 eintragbar (V1, Spec P18); Dashboard-Kasten (14).
  forbid "$a" 'Soll-Arbeitszeiten je Wochentag'
  forbid "$a" 'Felder Anfangssaldo / individuelle Tagesstunden entfallen'
  need "$a" 'Papierkorb nur an der **jüngsten** Zeile'
  need "$a" 'Der vorherige Stand hat sich inzwischen geändert – bitte die Vorschau neu laden.'
  need "$a" 'Notiz und Begründung zusammen höchstens 500 Zeichen.'
  need "$a" 'auch ein echtes Ende 23:59'
  need "$a" 'Hinweis zu Ihrer Arbeitszeit'
  # Review Task 6: das eingetragene 23:59 wird gekappt wie jedes Ende und erst
  # nach „Anerkennen" bis 23:59 angerechnet (Spec P18); „Arbeitszeit heute" ist
  # im UserForm eine Überschrift ohne Doppelpunkt, der Text steht darunter.
  need "$a" 'wird gekappt wie jedes Ende, bis 23:59 angerechnet erst nach „Anerkennen"'
  need "$a" '(Bereich „Arbeitszeit heute")'
  forbid "$a" '„Arbeitszeit heute: …"'
  # Review Task 6 (2. Runde): „Block" heißt jetzt Arbeitszeit-Block – die
  # §3-Zeile sagt „keine Sperre"; die verlustfreie Option endet je nach
  # Kriterium auf „Einträge" oder „Tage" (workingHoursTexts.losslessLabel).
  forbid "$a" '(kein Block)'
  forbid "$a" 'nicht geblockt'
  need "$a" '„… – vergangene Tage bleiben unverändert"'
  need "$m" '### Arbeitszeit-Blöcke'
  need "$m" 'zwischen den Blöcken nicht angerechnet'
  need "$m" 'Anrechnung beantragen'
  need "$m" 'Meine Arbeitszeit'
  forbid "$m" 'aller Blöcke des Tages'
  forbid "$m" 'Fehlende Blöcke'
  forbid "$m" 'für Sie Soll-Zeiten hinterlegt'
  forbid "$m" 'Änderung beantragen'
  # Über den Plan hinaus: Häufige-Probleme-Zeile des #201-Fensters, Neuanlage
  # nur für heute (create_time_entry, 403), Datum beim Bearbeiten gesperrt
  # (#502), echtes Ende 23:59 (V1), Dashboard-Kasten laut Code (14).
  forbid "$m" 'Soll-Zeit-Fenster'
  forbid "$m" '### Soll-Arbeitszeit-Fenster'
  need "$m" 'Einträge für vergangene Tage können nur per Änderungsantrag erstellt werden'
  need "$m" 'Das Datum bleibt beim Bearbeiten fest.'
  need "$m" 'auch ein echtes Ende 23:59'
  need "$m" 'auch dieses Ende wird an den Blöcken gekürzt; die Zeit danach zählt erst, wenn die Verwaltung den Eintrag anerkennt'
  need "$m" 'Hinweis zu Ihrer Arbeitszeit'
  need "$m" 'Ihre Arbeitszeit ändert sich ab'
  # Review Task 6 (2. Runde): die Lücke zählt als Pause, eine zusätzlich
  # eingetragene Pause wird doppelt abgezogen (BREAK_IN_GAP, presence_service).
  need "$m" 'keine zusätzliche Pause eintragen'
  need "$m" 'Pause in der Lücke wird zusätzlich abgezogen'
  need "$s" 'Arbeitszeit anpassen…'
  need "$s" 'Nach Arbeitsblöcken'
  forbid "$s" 'Wochenstunden anpassen…'
  forbid "$s" 'Soll-Beginn/-Ende je Wochentag'
  # Über den Plan hinaus: die Checkbox heißt „Stundenzählung aktiv (…)"
  # (UserForm); „Keine Stundenzählung" gibt es nicht, und „leitende
  # Angestellte" ist § 18, nicht die Stundenzählung (UserForm.tsx: Checkbox
  # „ArbZG-Prüfungen aussetzen (§18 ArbZG – leitende Angestellte)";
  # CHEATSHEET-ADMIN „NIE „leitende Angestellte" nennen").
  need "$s" 'Stundenzählung aktiv (Soll-Stunden werden berechnet)'
  forbid "$s" 'Keine Stundenzählung'
}

# Knopfbeschriftungen, die mehrere Flächen zitieren (Review Task 6): der
# Anlegen-Knopf der Benutzerverwaltung heißt „Neue:r Mitarbeiter:in"
# (pages/admin/Users.tsx); „Neuer Mitarbeiter:in" stand in Kurzanleitung,
# Admin-Handbuch, DocViewer, HANDBUCH-ERSTELLEN und Windows-Setup.
group_beschriftung() {
  local f
  need_code "Neue:r Mitarbeiter:in"
  for f in docs/handbuch/*.md docs/setup-windows.md \
           frontend/src/components/DocViewer.tsx frontend/src/constants/helpContent.tsx; do
    forbid "$f" 'Neuer Mitarbeiter:in'
  done
  # #535: Schalter auf Admin → Anträge (pages/admin/VacationApprovals.tsx).
  need_code_label frontend/src/pages/admin/VacationApprovals.tsx 'Abwesenheitsanträge genehmigungspflichtig'
  need docs/handbuch/HANDBUCH-ADMIN.md '**Abwesenheitsanträge genehmigungspflichtig:**'
  forbid docs/handbuch/HANDBUCH-ADMIN.md 'Urlaubsanträge genehmigungspflichtig'
}

# Begriffe, die mehrere Flächen teilen (Review Task 6, 2. Runde): „ohne
# Stundenzählung" (Checkbox „Stundenzählung aktiv (…)", UserForm) ist NICHT
# „leitende Angestellte" – das ist § 18 (eigene Checkbox „ArbZG-Prüfungen
# aussetzen (§18 ArbZG – leitende Angestellte)"). BERECHNUNGEN.md prüft die
# Gruppe „berechnungen" (Task 7), ARC42.md die Gruppe „technik" und CLAUDE.md
# die Gruppe „claude" (Gesamtreview 1.20 B10); pzweb prüft seine eigenen Tests.
group_begriffe() {
  local f
  need_code "Stundenzählung aktiv (Soll-Stunden werden berechnet)"
  for f in docs/handbuch/*.md docs/setup-windows.md \
           frontend/src/components/DocViewer.tsx frontend/src/constants/helpContent.tsx; do
    forbid "$f" 'ohne Stundenzählung (leitende Angestellte)'
    forbid "$f" 'leitende Angestellte ohne Stundenpflicht'
    forbid "$f" '„Keine Stundenzählung'
    # Review Task 8: gestempelte Einträge heißen nie „Block" (§4-Absatz des
    # DocViewer), und die Spalte „Nicht angerechnet (Min)" steht nur in den
    # Tageszeilen von Monatsreport und Jahresreport Detailliert, nicht im
    # Jahresreport Classic (export_service._create_employee_classic_sheet,
    # ods_export_service._classic_sheet).
    forbid "$f" 'durchgehender Block'
    forbid "$f" 'Spalte aller Formate'
    # Gesamtreview B6 (Nachzug): der Jahresreport Classic hat in Excel die
    # Monate als Spalten, in ODS eine Zeile je Monat – „eine Zeile je Monat"
    # ohne Format stimmt nur zur Hälfte. Die Karte „Konto-Vorgänge" kennt kein
    # selbst geändertes Passwort (security_events: admin_set_password + CLI).
    # Den Weg „offene Anträge → Prüfen" gibt es nicht (Menü „Änderungsanträge",
    # Filter „Offen").
    forbid "$f" 'Jahresreport Classic (eine Zeile je Monat)'
    forbid "$f" 'Rollen- und Passwortänderungen'
    forbid "$f" 'offene Anträge → Prüfen'
    forbid "$f" 'offene Anträge → Antrag öffnen'
    # Gesamtreview 1.20 B10: ohne Stundenzählung zählt ein halber Tag 0,5
    # (#205; get_vacation_account, Zweig daily_target <= 0;
    # tests/test_vacation_half_day.py), nicht als voller Tag.
    forbid "$f" 'Halbtag zählt als voller Tag'
    forbid "$f" 'halber Tag derzeit als voller Tag'
  done
  need docs/handbuch/HANDBUCH-MITARBEITER.md 'Verbraucht wird nach Tagen: ein freier Arbeitstag ist ein Urlaubstag, ein halber Tag 0,5.'
  need docs/handbuch/HANDBUCH-ADMIN.md 'Auch ohne Stundenzählung zählt ein halber freier Tag (Option „Halber Tag“) **0,5 Urlaubstage**'
}

# Rechenregeln und Begriffe (Task 7): BERECHNUNGEN.md und GLOSSAR.md werden
# nicht gespiegelt und sind hart umbrochen. Über den Plan hinaus: das Muster
# '„Wochenstunden' fängt auch den über einen Zeilenumbruch laufenden alten
# Knopfnamen, get_scheduled_window gibt es seit PR1 nicht mehr, und „ohne
# Stundenzählung" ist nicht „leitende Angestellte" (siehe group_begriffe).
group_berechnungen() {
  local b=docs/BERECHNUNGEN.md
  # Fix-Runde Audit 2026-11-07 (A2-4, A1-13).
  forbid "$b" 'die Rohstempel `raw_*` stehen in keiner Datei'
  forbid "$b" 'Fortbildung und Freizeitausgleich bleiben Werktage'
  need "$b" '`VACATION`/`SICK`/`TRAINING`/`OTHER`/`PAID_LEAVE`'
  local g=docs/GLOSSAR.md
  need "$b" 'App-Version 1.20.0'
  need "$b" '| `work_blocks` |'
  need "$b" '### 3.3 Tagesplan aus Arbeitszeit-Blöcken (ab 1.20.0)'
  need "$b" '### 3.4 Allgemeine Regeln'
  need "$b" 'net_hours = max( 0 , (end_time − start_time) − break_minutes − uncredited_minutes )'
  need "$b" '### 4.1 Arbeitszeit-Blöcke und Kappung'
  need "$b" 'grace_for_entry'
  need "$b" 'not_credited_minutes'
  need "$b" 'Bis − Von − Pause − Unterbrechung − Σ uncredited_minutes = Netto'
  need "$b" '### TZ-G: Rückwirkende Änderung der Arbeitszeit-Blöcke (ab 1.20.0)'
  need "$b" 'Arbeitszeit-Änderung ab 01.09.2026: 3 Einträge neu berechnet, Δ -135 Min, Saldo Δ +105 Min'
  need "$b" 'services/reclamp_audit.py'
  need "$b" '### 12.1 Ohne Stundenzählung (`track_hours = false`)'
  forbid "$b" 'scheduled_start_<wd>'
  forbid "$b" 'Wochenstunden anpassen…'
  forbid "$b" '„Wochenstunden'
  forbid "$b" '### 4.1 Arbeitszeit-Fenster (#201)'
  forbid "$b" 'Arbeitsblöcke" als Spalten 11/12'
  forbid "$b" 'get_scheduled_window'
  forbid "$b" '`false` = leitende Angestellte'
  forbid "$b" '### 12.1 Leitende Angestellte'
  forbid "$b" 'Tatsächlich erfasste Arbeitszeit (`net_hours`)'
  need "$b" '| **Ist** | Angerechnete Arbeitszeit (`net_hours`'
  need "$b" 'Abwandlung der Ausgangslage:'
  forbid "$b" '(`grace_for_entry`; NULL bei Bestand vor 1.20.0 → aktueller Puffer)'
  need "$b" 'nie gegen Blöcke gekappt'
  # Gesamtreview PR4/V1: zweiter Grenzfall P18 (Ende = wirksames Ende bleibt Echo).
  need "$b" 'eingetragenes Ende minutengleich mit dem wirksamen Ende (z. B. 18:15) Echo'
  need "$g" '## 7. Arbeitszeit-Blöcke und Anrechnung (ab 1.20.0)'
  need "$g" '| **Arbeitszeit-Block** |'
  need "$g" '| **Lücke** |'
  need "$g" '| **nicht angerechnet** |'
  need "$g" '| **Anerkennen** |'
  need "$g" '| **Neukappung** |'
  need "$g" '(Ende − Beginn) − Pause − `uncredited_minutes`'
}

# Technik-Doku (Spec 16.1 „Technik-Doku", 19 Nr. 6, E24). Über den Plan hinaus:
# die Services, die PR2/PR3 zusätzlich angelegt haben, die Regeln zum Löschen
# und Zurücksetzen einer Verlaufszeile (409) und die Endpunkte im UC-Katalog.
group_technik() {
  local f
  f=docs/BACKEND-ARCHITEKTUR.md
  need "$f" '### Arbeitszeit-Blöcke und Kappung (work_window_service.py, ab 1.20.0)'
  need "$f" 'reclamp_time_entries'
  need "$f" 'clamp_grace_minutes'
  need "$f" 'lock_user_row'
  need "$f" 'wh_change_service.py'
  need "$f" 'credit_override_service.py'
  need "$f" 'presence_service.py'
  need "$f" 'reset_of_change_id'
  need "$f" 'RESET_CONFLICT_DETAIL'
  need "$f" 'request_end_for_approval'
  # Endpunkte mit Präfix wie in den Routern (APIRouter(prefix="/api/admin")) —
  # ohne /api landet die Anfrage im SPA-Fallback (200 + HTML).
  need "$f" '`POST /api/admin/users/{id}/working-hours-changes`'
  need "$f" '`POST /api/admin/time-entries/{id}/credit-override`'
  for m in GET POST PUT PATCH DELETE; do forbid "$f" "\`$m /admin/"; done
  forbid "$f" '### Arbeitszeit-Fenster (#201, work_window_service.py)'
  forbid "$f" 'jeder Pfad, der Einträge schreibt, nimmt'
  forbid "$f" 'scheduled_start_<wd>'
  # Gesamtreview 1.20 B10 (Nachzug): ohne Stundenzählung zählt ein Halbtag 0,5
  # (#205, get_vacation_account-Zweig daily_target <= 0) — der alte Satz stand
  # hier noch, nachdem die Handbücher ihn verloren hatten.
  forbid "$f" 'Halbtage sind ohne Stundenzählung nicht erkennbar'
  need "$f" '`half_day=True` = 0,5 (#205)'
  f=docs/ARC42.md
  need "$f" '| 013 |'
  need "$f" '**Arbeitszeit-Block**'
  need "$f" 'work_blocks_service'
  need "$f" 'working-hours-changes'
  need "$f" '/credit-override'
  forbid "$f" '# #201 Arbeitszeit-Fenster-Kappung mit Rohstempel-Erhalt'
  forbid "$f" 'aktuell **48 Migrationen**'
  forbid "$f" '(26 Domain-Services)'
  forbid "$f" 'Arbeitszeit-Fenster pro Wochentag setzen'
  forbid "$f" '`…/api/admin/users/{id}/working-hours` |'
  forbid "$f" 'Sonntag, Arbeitszeit-Fenster)'
  # Gesamtreview 1.20 B10: ohne Stundenzählung ist nicht „leitende Angestellte"
  forbid "$f" 'Jahresabschluss-Übertrag für leitende Angestellte offen'
  need "$f" 'Jahresabschluss-Übertrag für Mitarbeitende ohne Stundenzählung offen'
  # local-ci Schritt 0 (Review Task 13): auch der Doku-Abgleich läuft nur lokal
  need "$f" '**E2E**, der **Doku-Abgleich** (`scripts/check-doc-sync.sh`)'
  f=README.md
  need "$f" '- `066` -'
  need "$f" '- `073` - Arbeitszeit-Blöcke'
  need "$f" 'Aktuelle Migrationen (001–073)'
  f=docs/specs/dsgvo/verarbeitungsverzeichnis.md
  need "$f" 'Arbeitszeit-Blöcke'
  need "$f" 'uncredited_minutes'
  need "$f" 'EuGH C-34/21'
  need "$f" 'Art. 13 Abs. 2 lit. f'
  forbid "$f" '**Stand:** 2026-06-06'
  # Die DSFA muss dieselbe Aussage zu Art. 22 und zur Rechtsgrundlage machen wie
  # das Verarbeitungsverzeichnis (docs/specs/dsgvo/HOWTO.md: beide synchron).
  f=docs/specs/dsgvo/dsfa.md
  need "$f" 'Anrechnung gegen Arbeitszeit-Blöcke'
  need "$f" 'EuGH C-34/21'
  need "$f" 'Art. 13 Abs. 2 lit. f'
  need "$f" 'Anrechnung beantragen'
  forbid "$f" 'Keine automatisierten Entscheidungen mit Rechtswirkung'
  forbid "$f" '| Art. 6 Abs. 1 lit. b + §26 BDSG |'
  forbid "$f" '**Stand:** 2026-06-06'
  f=docs/UPDATE.md
  need "$f" '### ⚠️ Update auf 1.20.0'
  need "$f" '`073_work_blocks`'
  need "$f" 'Hülle der Blöcke'
  need "$f" '*** HINWEIS (Migration 073) ***'
  need "$f" '*** ENDE HINWEIS ***'
  forbid "$f" 'Der Block'
  # Gesamtreview 1.20: clock-status liefert seit #494 F1 das Präsenz-Soll
  # (get_day_presence_target: 0 an Feiertag, bei ganztägiger Abwesenheit und
  # außerhalb des Beschäftigungsfensters), nicht das Vertrags-Tagessoll laut
  # Snapshot — und gestempelte Einträge heißen nie „Blöcke".
  f=docs/specs/features/dashboard.md
  need "$f" '`today_target_hours` (`calculation_service.get_day_presence_target`'
  forbid "$f" 'alle Blöcke des Tages'
  for f in docs/specs/features/dashboard.md frontend/src/pages/Dashboard.tsx \
           backend/app/routers/time_entries.py; do
    forbid "$f" 'Tagessoll laut Snapshot'
  done
  forbid frontend/src/pages/Dashboard.tsx '// Blöcke (geteilter Dienst)'
  # Gesamtreview 1.20 (Nachzug Fund 27): dieselbe Verwechslung im API-Vertrag
  # (Antwortschema), im Router-Docstring und in den Testkommentaren — das
  # Schema liest eine neue Fläche als Erstes. Dazu die schiefe Grammatik
  # „Basis der Vertrags-Snapshot“ (richtig: „Basis: der Vertrags-Snapshot“).
  for f in backend/app/schemas/time_entry.py backend/app/routers/time_entries.py \
           backend/tests/test_494_clock_status_today.py; do
    forbid "$f" 'Tagessoll von heute aus dem datumsaufgelösten'
    forbid "$f" 'Tagessoll von heute aus dem DATUMSAUFGELÖSTEN'
  done
  # Gesamtreview 1.20 (Nachzug zu Fund 27): auch Testnamen und -kommentare
  # nennen den gestempelten Eintrag nicht „Block“ (Begriffsregel CLAUDE.md),
  # und das #201-„Arbeitszeitfenster“ heißt seit 1.20.0 Hülle der Blöcke.
  f=backend/tests/test_494_clock_status_today.py
  forbid "$f" 'Nachmittagsblock'
  forbid "$f" 'nachmittagsblock'
  forbid "$f" 'offene Block'
  forbid "$f" 'offener_block'
  forbid "$f" 'abgeschlossene_bloecke'
  forbid "$f" 'Arbeitszeitfenster'
  need backend/app/schemas/time_entry.py 'calculation_service.get_day_presence_target'
  forbid frontend/src/pages/Dashboard.test.tsx 'das Tagessoll als `today_target_hours` (Snapshot #431)'
  forbid docs/specs/features/dashboard.md 'Basis der Vertrags-Snapshot'
  # Dashboard.tsx bricht den Satz nach „Basis“ um, grep -F prüft zeilenweise —
  # deshalb das Zeilenende davor („…, Basis“ statt „…; Basis:“).
  forbid frontend/src/pages/Dashboard.tsx '(get_day_presence_target, Basis'
}

# CLAUDE.md (Spec 16.2, zwölf Regeln, plus Doku-Regeln dieses PRs). Über den
# Plan hinaus: die Entscheidungen nach Planstand — eingetragenes 23:59 ist ein
# echtes Ende (P18, 2026-10-11), 404 vor jeder Sperre (16.2 Nr. 8), sofortiger
# Flush in der Neukappung, 409 bei der Rücksetzung, Notizlänge — sowie die
# E2E-/Vitest-Hinweise aus PR3 und die überholte #394-Restschuld.
# Module ohne Bezug zu Soll/Ist, Vertrag, Abwesenheiten oder ArbZG: beim Lesen
# dieser Dateien lädt Claude Code die neun Rechenregeln (77 KB) NICHT. Ausnahmen
# mit „!" versteht `paths:` nicht, deshalb stehen in den Regeldateien Positivlisten.
OHNE_RECHENREGELN=(
  routers/admin_backups routers/admin_updates routers/billing routers/error_logs routers/feedback routers/impersonation routers/public_signup routers/shift_planning routers/tenant_billing
  services/alerting services/auth_service services/avv_generator services/backup_service services/error_log_service services/mail_service services/metrics_refresh services/plan_enforcement services/practice_name_service services/report_client services/report_install_id services/report_log_extract services/report_payload services/rotation_service services/shift_plan_export_service services/shift_planning_service services/signup_service services/stripe_service services/tenant_metrics services/type_colors_service
  models/error_log models/impersonation_session models/security_event models/shift_planning models/signup_token models/stripe_event models/system_setting models/tenant
  schemas/security_event schemas/signup schemas/tenant
)
RECHENREGELN=(aenderungsantraege arbzg berechnung betriebsferien exporte-journal
              milog urlaub-abwesenheiten vertrag zeiteintraege)

# Jedes Backend-Modul ist entweder in den Positivlisten der Rechenregeln oder
# bewusst in OHNE_RECHENREGELN; alle neun Regeldateien tragen dieselbe Liste.
pruefe_rechenregel_pfade() {
  local d f m liste r soll ohne=" ${OHNE_RECHENREGELN[*]} "
  soll="$(grep -E '^  - "backend/app/' .claude/rules/berechnung.md)"
  for r in "${RECHENREGELN[@]}"; do
    [ "$(grep -E '^  - "backend/app/' ".claude/rules/$r.md")" = "$soll" ] ||
      { echo "ABWEICHUNG .claude/rules/$r.md: paths: für backend/app anders als in berechnung.md"; FAIL=1; }
  done
  for d in routers services models schemas; do
    liste="$(sed -n "s|^  - \"backend/app/$d/{\(.*\)}\.py\"\$|,\1,|p" .claude/rules/berechnung.md)"
    for f in "backend/app/$d"/*.py; do
      m="$(basename "$f" .py)"; [ "$m" = __init__ ] && continue
      if [[ "$liste" == *",$m,"* ]]; then
        [[ "$ohne" == *" $d/$m "* ]] && { echo "DOPPELT   $f: in den Rechenregeln und in OHNE_RECHENREGELN"; FAIL=1; }
      elif [[ "$ohne" != *" $d/$m "* ]]; then
        echo "NICHT ZUGEORDNET: $f — in paths: der neun Rechenregeln oder in OHNE_RECHENREGELN eintragen"; FAIL=1
      fi
    done
  done
}

group_claude() {
  pruefe_rechenregel_pfade
  local f=CLAUDE.md
  need "$f" '**Arbeitszeit-Blöcke (1.20.0, ersetzt das #201-Fenster):**'
  need "$f" '**`clamp` liefert `ClampResult(eff_start, eff_end, raw_start, raw_end, uncredited_minutes, grace_minutes)`'
  need "$f" '**`net_hours` = Ende − Beginn − Pause − `uncredited_minutes`**'
  need "$f" '**Puffer je Eintrag (`clamp_grace_minutes`'
  need "$f" '**Ankersperre zuerst (P5):**'
  need "$f" '**`auto_closed`:**'
  need "$f" '= Lücke + Hülle**'
  need "$f" '**Neukappung (`work_window_service.reclamp_time_entries`):**'
  need "$f" '**`credit_override` (Anerkennen)**'
  need "$f" '**Sammelzeile und Grundtypen'
  need "$f" 'Das gilt auch für Kappungsregeln'
  need "$f" '`wh_reclamp` (Neukappung + Sammelzeile, 1.20.0)'
  need "$f" 'Krank 4,0 h — Arbeitszeit-Änderung ab 15.03.2026'
  need "$f" 'bash scripts/check-doc-sync.sh all'
  need "$f" 'Kontexthilfe `frontend/src/constants/helpContent.tsx`'
  need "$f" '**Release-Gate 1.20.0 (Migration 073, Spec 17.8, Risiko 6):**'
  need "$f" 'GET /api/admin/users` mit einer Altfenster-Person (07:37/23:59)'
  forbid "$f" 'Pro MA je Wochentag optionale `scheduled_start_<wd>`'
  forbid "$f" '`get_scheduled_window(db, user, d)` liefert'
  # Entscheidungen nach Planstand (Spec 16.2 Nr. 8/9, 9.2 Schritt 11, 9.7, 11.4)
  need "$f" '**Ein eingetragenes 23:59 ist ein echtes Ende**'
  need "$f" 'kein Pfad füllt ein fehlendes Ende mit dem Rohende auf'
  need "$f" '`request_end_for_approval`'
  forbid "$f" 'das zurückgeschickte Rohende 23:59'
  need "$f" 'Fremde oder unbekannte Eintrags-ID → 404 VOR jeder Sperre'
  need "$f" 'test_update_unknown_entry_takes_no_lock'
  need "$f" 'flusht jeden neuen Beginn sofort'
  need "$f" '`wh_change_service.run_change`'
  need "$f" '409 `RESET_CONFLICT_DETAIL`'
  need "$f" 'zusammen höchstens 500 Zeichen'
  # #498-Spalte und Spalte 13
  need "$f" '12 „Zeiteinträge“'
  need "$f" 'Spalte 13 „Nicht angerechnet (Min)“, dahinter 14 „Gestempelt (Von–Bis)“'
  need "$f" 'Spalte 16 ist die letzte'
  forbid "$f" 'Spalte 13 „Nicht angerechnet (Min)“ ist die letzte'
  forbid "$f" 'Rohstempel in keiner Datei'
  forbid "$f" 'ohne Feiertag/`VACATION`/`OTHER`/`PAID_LEAVE`'
  forbid "$f" 'Füllungen/Zellverbindungen reichen bis Spalte M'
  forbid "$f" '12 „Arbeitsblöcke“'
  forbid "$f" 'Füllungen/Zellverbindungen reichen bis Spalte L'
  forbid "$f" 'Krank 4,0 h — Wochenstunden-Änderung ab 15.03.2026'
  # E2E-/Vitest-Hinweise (PR3 Review Task 22, Speicher; Gesamtreview 1.20 B9:
  # alle Mandanten-Schalter-Specs im Projekt tenant-settings)
  need "$f" 'Projekt `tenant-settings` mit `dependencies:'
  need "$f" 'UND `workers: 1` (Dateien einzeln nacheinander'
  need "$f" 'tests/tenant-settings/grace-setting.spec.ts --no-deps'
  forbid "$f" 'Projekt `grace-setting`'
  forbid "$f" 'tests/admin/grace-setting.spec.ts'
  need "$f" '--maxWorkers=2'
  # #394: die Direktbuchung trägt das ungewichtete Tagessoll (PR3 Task 6)
  need "$f" '`calculation_service.f1_clamp_hours`'
  forbid "$f" 'sind an Halbtags-Sondertagen noch nicht faktoriert'
  # Begriffsregel auch in CLAUDE.md selbst: gestempelte Einträge sind keine
  # „Blöcke" (clock-status liefert seit 1.20.0 auch ``blocks_today`` = Vertrag)
  forbid "$f" 'den laufenden Block'
  forbid "$f" 'laufender Block netto'
  forbid "$f" 'Timer des offenen Blocks'
  # Gesamtreview 1.20 B10: track_hours=False heißt „ohne Stundenzählung";
  # leitende Angestellte sind nur ein Beispiel, § 18 ArbZG ist exempt_from_arbzg.
  forbid "$f" 'Leitende Angestellte = `track_hours=False`'
  forbid "$f" 'untracked/leitende'
  need "$f" '**Ohne Stundenzählung = `track_hours=False` (#191):**'
  # Spiegel nur für die fünf Nutzerdateien — HANDBUCH-ERSTELLEN.md ist intern
  # (Seed-Passwörter) und darf nie nach frontend/public/help/
  need "$f" 'HANDBUCH-ERSTELLEN.md (intern)'
  need "$f" '`bash scripts/check-doc-sync.sh mirror`'
  forbid "$f" 'MUSS byte-identisch zu `docs/handbuch/*.md` sein'
  # Review Task 11 (2. Runde): dritter MA-Pfad mit derselben 409-Sperre,
  # Schema-Zuordnung der Leseflächen, Vorschau ohne Ankersperre
  need "$f" 'MA-`POST /absences` ohne `keep_time_entries`'
  need "$f" '„Genehmigen und anerkennen"'
  forbid "$f" '„genehmigen und anerkennen"'
  need "$f" '`UserListResponse` — Login, Impersonation, `GET /admin/users`'
  forbid "$f" '`UserResponse` — auch Login'
  need "$f" 'Anlegen und Löschen einer Arbeitszeit-Änderung sperren über `admin_users._lock_and_reload`'
  forbid "$f" 'Die Endpunkte der Arbeitszeit-Änderungen sperren'
  need "$f" 'die Vorschauen nehmen bewusst KEINE Ankersperre'
  # Review Task 13: local-ci fährt den Doku-Abgleich als Schritt 0, die
  # GitHub-Actions-Pipeline nicht — beide Aufzählungen müssen ihn nennen
  need "$f" 'All-in-one: `bash scripts/local-ci.sh` (Doku-Abgleich `scripts/check-doc-sync.sh all`,'
  need "$f" 'Frontend, E2E und den Doku-Abgleich fährt der Workflow NICHT'
}

group_changelog() {
  local f=CHANGELOG.md
  need "$f" '## [1.20.0] - 2026-10-17'
  need "$f" '`073_work_blocks`'
  need "$f" '### ✨ Arbeitszeit als Blöcke je Tag'
  need "$f" '### ⚠️ Geändertes Verhalten'
  need "$f" '**Vergessenes Ausstempeln:**'
  need "$f" 'Bitte Seite neu laden'
  need "$f" '**Downgrade auf 1.19.x:**'
  local n
  for n in '(#482)' '(#491)' '(#493)' '(#494)' '(#495)' '(#496)' '(#497, #498)' '(#499)' '(#500)' '(#501)'; do
    need "$f" "$n"
  done
  # Über den Plan hinaus — Stand nach PR1–PR3 samt Reviews: #502 (Datum beim
  # Bearbeiten), V1 (echtes Ende 23:59), Löschen nur an der jüngsten Zeile mit
  # 409 bei Zwischenzeile, verlustfreier Standard „meist heute" statt „ab heute"
  need "$f" '**Datum beim Bearbeiten** (#502)'
  need "$f" 'Ein tatsächliches Ende um 23:59 (z. B. nach einem Spät-'
  need "$f" '**Arbeitszeit-Änderung löschen** geht nur noch an der jüngsten Zeile des'
  need "$f" '(„Der vorherige Stand hat sich inzwischen geändert – bitte die Vorschau neu'
  need "$f" '**Ausstempeln ohne ausreichende Pause wird abgelehnt** (#499)'
  forbid "$f" 'gilt die Änderung standardmäßig erst ab heute'
  forbid "$f" '**Pausenpflicht beim Ausstempeln über den ganzen Tag** (#499)'
  # Begriffsregel: gestempelte Einträge heißen nie „Blöcke"
  forbid "$f" 'erfassten Blöcke'
  forbid "$f" 'Nachmittagsblock'
  # Review Task 12: „Meine Anträge" ist der Urlaubs-Tab unter Abwesenheiten; das
  # Kennzeichen steht im Tab „Anträge" der Zeiterfassung (pages/ChangeRequests.tsx).
  forbid "$f" '„Meine Anträge" kennzeichnet'
  need "$f" 'Im Tab „Anträge" der Zeiterfassung tragen solche Anträge das'
  need_code "label: 'Anträge'"
  need_code_label frontend/src/pages/ChangeRequests.tsx 'Anrechnung beantragt'
  need_code_label frontend/src/pages/ChangeRequests.tsx 'anerkannt'
  need_code_label frontend/src/pages/ChangeRequests.tsx 'ohne Anerkennen genehmigt'
  # Review Task 12: „Ab heute" gilt nicht immer ohne Grund (earliest_lossless_date
  # ist morgen, wenn die Person heute gestempelt hat oder eingestempelt ist).
  forbid "$f" '„Ab heute" bleibt ohne Grund möglich'
  need "$f" 'Ab dem frühesten Tag ohne Verlust (meist heute; morgen,'
  # Review Task 12: die Migration nennt Konten und Verlaufszeilen als Zahl und
  # listet die Personen unter „Besonderheiten" (upgrade_report in 073).
  forbid "$f" 'Personen mit Besonderheiten'
  need "$f" 'übernommenen Konten und Verlaufszeilen'
  need backend/alembic/versions/2026_10_08_1200-073_work_blocks.py "_n(history_rows, 'Verlaufszeile', 'Verlaufszeilen')"
  need backend/alembic/versions/2026_10_08_1200-073_work_blocks.py 'Besonderheiten (bitte im Dialog „Arbeitszeit anpassen…“ prüfen):'
  # Review Task 12: eine Arbeitszeit-Änderung mit Neuberechnung kappt mit dem
  # aktuellen Mandanten-Puffer neu (wh_change_service.run_change →
  # reclamp_time_entries, E47) — eine Puffer-Änderung wirkt also nicht „nur auf
  # neue Einträge" (Wortlaut wie Settings.tsx/Handbuch/DocViewer, Spec 16.1).
  forbid "$f" 'wirkt nur auf neue Einträge'
  need "$f" 'Nur eine Arbeitszeit-Änderung mit Neuberechnung'
  need backend/app/services/wh_change_service.py 'grace = work_window_service.get_grace_minutes('
  # Wortlaute, die nur der CHANGELOG zitiert (die übrigen deckt die Gruppe code)
  need_code "Zeiteintrag nicht gefunden"
  need_code "'Ausgestempelt'"
  need_code "'Noch nicht eingestempelt'"
  # Gesamtreview 1.20 B10 (Nachzug): der bloße Wortlaut „Pflicht-Pause war nicht
  # möglich" steht in neun Dateien, meist in Kommentaren — das Gate blieb immer
  # grün. Zitiert werden der Schalter (Settings.tsx), die Checkbox der
  # Zeiterfassung und das Begründungsfeld im Antrag (ChangeRequestForm.tsx).
  need_code 'Ausnahme „Pflicht-Pause war nicht möglich“ erlauben'
  need_code_label frontend/src/pages/TimeTracking.tsx "Pflicht-Pause war nicht möglich"
  need_code "Pflicht-Pause war nicht möglich – Begründung"
  need_code '"Saldo Monat:"'
  # Gesamtreview 1.20: Protokoll der Zeiterfassung und Quellen-Label „Manuell".
  need "$f" '**Zeiterfassung im Änderungsprotokoll:**'
  need "$f" 'Hand angelegte oder geänderte Einträge „Manuell" statt „Admin"'
  # Gesamtreview 1.20: Beschäftigungszeitraum bei XLS-Import und
  # Antragsgenehmigung (Geändertes Verhalten), 409 statt Serverfehler beim
  # Einstempeln und Bearbeiten (Weitere Korrekturen).
  need "$f" '**XLS-Import außerhalb des Beschäftigungszeitraums:**'
  need "$f" '**Vor einer Übernahme'
  need "$f" '**Antragsgenehmigung außerhalb des Beschäftigungszeitraums:**'
  need "$f" '**Gleicher Beginn wie ein vorhandener Eintrag:**'
  # Gesamtreview 1.20: die §3-/48-h-Summen rechnen in ganzen Minuten (c7a2383);
  # genau 10:00 h bzw. 48:00 h aus mehreren Einträgen galten vorher als zu viel.
  need "$f" '**Genau 10:00 h am Tag bzw. 48:00 h in der Woche:**'
  need_code 'überschreitet die gesetzliche Höchstgrenze von'
  need_code '"Datum liegt nach dem letzten Arbeitstag"'
  need_code '"Es existiert bereits ein Eintrag mit dieser Startzeit an diesem Datum"'
}

# Versionsangaben der beiden Handbücher (Gesamtreview 1.20 B10): Kopf und
# Fußzeile nennen dieselbe PraxisZeit-Version, und beide Handbücher dieselbe.
# Die Fußzeile des Admin-Handbuchs stand nach dem Kopf-Update noch auf 1.19.3.
# Kurzanleitungen und Schnellstart tragen keine Version.
group_versionen() {
  python3 - docs/handbuch/HANDBUCH-ADMIN.md docs/handbuch/HANDBUCH-MITARBEITER.md <<'PY' || FAIL=1
import re
import sys

found, bad = {}, 0
for path in sys.argv[1:]:
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    # Die erzeugten Handbücher tragen die Version nur im Kopf („**Stand:** PraxisZeit x.y.z“).
    for where, chunk in (("Kopf", lines[:6]),):
        versions = sorted(set(re.findall(r"PraxisZeit (\d+\.\d+\.\d+)", "\n".join(chunk))))
        if len(versions) != 1:
            print(f"VERSION   {path}: {where} nennt {', '.join(versions) or 'keine'} statt genau einer PraxisZeit-Version")
            bad = 1
        else:
            found[f"{path} ({where})"] = versions[0]
with open("frontend/package.json", encoding="utf-8") as fh:
    pkg = re.search(r'"version":\s*"([^"]+)"', fh.read()).group(1)
for where, version in found.items():
    if version != pkg:
        print(f"VERSION   {where}: PraxisZeit {version}, frontend/package.json {pkg}")
        bad = 1
if len(set(found.values())) > 1:
    for where, version in found.items():
        print(f"VERSION   {where}: PraxisZeit {version}")
    bad = 1
sys.exit(bad)
PY
}

# Wiederherstellung (Gesamtreview 1.20, migration-native): Docker über
# restore.sh, Linux/macOS über `praxiszeit-server.py restore` bei angehaltenem
# Dienst, Windows über restore-backup.bat — erst der Start danach migriert.
# Die In-App-Hilfe versprach weiter einen „idempotenten" Restore dank
# --clean --if-exists, README und setup-anleitung führten den alten
# psql-Weg bei laufendem Dienst.
group_restore() {
  local f
  need praxiszeit-server.py 'set_defaults(func=cmd_restore)'
  f=docs/handbuch/HANDBUCH-ADMIN.md
  need "$f" 'bash restore.sh backups/'
  need "$f" 'praxiszeit-server.py restore /opt/praxiszeit/data/backups/'
  need "$f" 'restore-backup.bat data'
  forbid "$f" 'idempotent'
  f=frontend/src/components/DocViewer.tsx
  forbid "$f" 'idempotent wiederherstellbar'
  # Signatur der Sicherungen (Audit 2026-11-07, Fix-Runde S3-03): ohne
  # passende Signatur nur mit --force-unverified.
  need praxiszeit-server.py '"--force-unverified", action="store_true"'
  need tools/docker/restore.sh '--force-unverified) FORCE_UNVERIFIED=1 ;;'
  need installer/windows/restore-backup.template.bat 'if /i "%~2"=="--force-unverified"'
  need docs/handbuch/HANDBUCH-ADMIN.md 'nur mit dem Zusatz --force-unverified'
  need docs/BACKUP.md '### Signatur der Sicherungen'
  # Backup-Ort (Fix-Runde S3-04): bestehende Ordner werden nicht umgeschrieben.
  need backend/app/services/backup_service.py 'raise BackupError(EXISTING_DIR_ACL_DETAIL)'
  need docs/handbuch/HANDBUCH-ADMIN.md 'Die Rechte eines bestehenden Ordners ändert PraxisZeit nicht'
  forbid "$f" 'Unter Windows bekommt der gewählte Ordner die Rechte'
  f=README.md
  need "$f" 'bash tools/docker/restore.sh'
  forbid "$f" 'idempotent dank'
  for f in docs/BACKUP.md docs/INSTALL-NATIVE.md docs/setup-anleitung.md docs/UPDATE.md; do
    need "$f" 'praxiszeit-server.py restore'
  done
  forbid docs/BACKUP.md '| "$PZ/bin/postgresql/bin/psql"'
  forbid docs/setup-anleitung.md '| docker compose exec -T db psql -U praxiszeit praxiszeit'
  # Rollback nativ (Gesamtreview 1.20, Runde 2): die Installer kopieren nur über
  # app/ – ohne Beiseitelegen fand die alte Version 073 und wandte sie erneut an.
  f=docs/UPDATE.md
  need "$f" 'sudo mv /opt/praxiszeit/app /opt/praxiszeit/app.neu-$(date +%F)'
  # macOS-Zeile entfaellt seit 1.29.0 (macOS wird nicht mehr angeboten).
  need "$f" 'ren app app.neu'
  forbid "$f" 'Andersherum scheitert schon der'
  need docs/NATIVE-BETRIEB.md '**`app/` beiseitelegen**'
  # Windows-Einrichtung (Gesamtreview 1.20, Runde 2): beschrieb die Backups als
  # Custom-Format und gab pg_restore vor – das bricht an Plain-SQL-Dumps ab.
  f=docs/setup-windows.md
  need "$f" 'restore-backup.bat <datei>'
  forbid "$f" 'pg_restore'
  forbid "$f" 'Custom-Format'
  forbid "$f" 'Custom Format'
}

# section_has DATEI ANFANG ENDE TEXT — TEXT steht zwischen der Zeile ANFANG
# (wörtlich, ganze Zeile) und der nächsten Zeile, die mit ENDE beginnt (z. B.
# „## " für die nächste Überschrift der Ebene 2). Kommentare in Codeblöcken
# beginnen mit einem einzelnen „#" und beenden den Abschnitt nicht.
section_has() {
  awk -v a="$2" -v e="$3" -v t="$4" '
    $0 == a { f = 1; next }
    f && index($0, e) == 1 { exit }
    f && index($0, t) { hit = 1; exit }
    END { exit !hit }' "$1"
}

# Docker-Update-Anleitungen (Gesamtreview 1.20): README, INSTALLATION und die
# Einrichtungsanleitung gaben nur `up -d --build` an — ohne `pull db` (das
# PostgreSQL-Image wird bei `up` nie neu gezogen) und ohne `build --pull`
# (#491 DEP-4: Basis-Images mit Sicherheitsupdates) — und verlangten vor dem
# Update auf 1.20.0 kein Backup, obwohl Migration 073 die Fenster-Spalten
# löscht und nur das Backup verlustfrei auf 1.19.x zurückführt (UPDATE.md).
group_update() {
  local f a e t
  while IFS='|' read -r f a e; do
    for t in 'docker compose pull db' 'docker compose build --pull' '1.20.0' \
             'zurück auf 1.19.x geht es nur über dieses Backup' 'UPDATE.md'; do
      section_has "$f" "$a" "$e" "$t" || { echo "FEHLT     $f ($a): $t"; FAIL=1; }
    done
    if section_has "$f" "$a" "$e" 'up -d --build'; then
      echo "VERALTET  $f ($a): up -d --build"; FAIL=1
    fi
  done <<'EOF'
README.md|**Updates einspielen:**|### 
docs/INSTALLATION.md|## Updates einspielen|## 
docs/setup-anleitung.md|## 10. Updates einspielen|## 
EOF
}

# Keine PDF-Abzüge der lebenden Nutzer-Doku: ein PDF neben der Markdown-Quelle
# veraltet mit der nächsten Änderung unbemerkt (die PDFs unter
# frontend/public/docs/ standen bis 1.20.0 auf Februar 2026, ohne Arbeitszeit-
# Blöcke, und nginx lieferte sie öffentlich aus). Die App liefert die Handbücher
# als frontend/public/help/*.md aus; ein PDF entsteht bei Bedarf außerhalb des
# Repos (docs/handbuch/HANDBUCH-ERSTELLEN.md, Schritt 7).
group_pdf() {
  local f
  while IFS= read -r f; do
    echo "PDF-ABZUG $f (veraltet neben der Quelle — nicht ins Repo legen)"; FAIL=1
  done < <(find frontend/public docs/handbuch -name '*.pdf' 2>/dev/null; \
           ls docs/BERECHNUNGEN.pdf docs/GLOSSAR.pdf 2>/dev/null)
}

# Verkürzte Tage (Teil B, Migration 074): vierte Betriebsart „Verkürzt auf X
# Stunden“ für den 24./31.12. und freie verkürzte Tage. Wortlaute stehen im Code,
# die Doku zitiert sie; das veraltete credit_day_weight-Docstring darf nicht bleiben.
group_verkuerzt() {
  need_code "Für den 24. und 31.12. bitte die Einstellung Sondertage verwenden."
  need_code "verkürzter Tag (max."
  need_code "Die Stundenzahl muss zwischen 0,25 und 12 liegen (in Schritten von 0,25)."
  need_code_label frontend/src/components/ReducedDaysCard.tsx "Verkürzte Tage"
  need docs/handbuch/HANDBUCH-ADMIN.md 'Verkürzt auf X Stunden'
  need docs/handbuch/HANDBUCH-ADMIN.md 'verkürzter Tag (max. 4 h)'
  need docs/GLOSSAR.md 'verkürzter Tag'
  need docs/BERECHNUNGEN.md 'special_day_target'
  need frontend/src/components/DocViewer.tsx 'Verkürzt auf X Stunden'
  need frontend/src/constants/helpContent.tsx 'Verkürzte Tage'
  forbid backend/app/services/calculation_service.py 'legt ausschliesslich die'
}

# Vertragsverlauf (Teil A, Migration 075): Urlaubsanspruch, Stundenzählung und
# Minijob-Einstellungen gelten ab Datum und werden allein im Dialog „Arbeitszeit
# anpassen…“ geändert. Wortlaute stehen im Code, die Doku zitiert sie.
group_vertragsverlauf() {
  need_code "Urlaub und Abrechnung"
  need_code "Urlaubsanspruch pro Jahr ab diesem Datum"
  need_code "Änderungen an Minijob-Einstellungen gelten immer ab dem Monatsersten."
  need docs/handbuch/HANDBUCH-ADMIN.md 'Urlaub und Abrechnung'
  need docs/handbuch/HANDBUCH-ADMIN.md 'Urlaubsanspruch pro Jahr ab diesem Datum'
  need docs/handbuch/HANDBUCH-ADMIN.md 'Vorschlag übernehmen'
  need docs/handbuch/HANDBUCH-ADMIN.md 'Änderungen an Minijob-Einstellungen gelten immer ab dem Monatsersten.'
  need docs/handbuch/CHEATSHEET-ADMIN.md 'Urlaubsanspruch pro Jahr ab diesem Datum'
  need docs/BERECHNUNGEN.md 'vacation_entitlement_days'
  need docs/BERECHNUNGEN.md 'Stundenzählung und Minijob-Einstellungen ab Datum'
  need docs/GLOSSAR.md 'Urlaubsanspruch (anteilig nach Vertragsabschnitten)'
  need frontend/src/components/DocViewer.tsx 'Urlaub und Abrechnung'
  need frontend/src/components/DocViewer.tsx 'Urlaubsanspruch pro Jahr ab diesem Datum'
  need frontend/src/components/DocViewer.tsx 'Vorschlag übernehmen'
  need frontend/src/constants/helpContent.tsx 'Urlaubsanspruch pro Jahr ab diesem Datum'
  forbid frontend/src/pages/admin/AdminDashboard.tsx 'Manuelle Übernahmen für'
  forbid docs/BERECHNUNGEN.md 'Offen (#191)'
  forbid docs/BERECHNUNGEN.md 'nicht datumsabhängig'
  need CLAUDE.md '`calculation_service.vacation_entitlement_days`'
  need CLAUDE.md 'test_no_live_contract_field_read.py'
  forbid CLAUDE.md 'für untracked noch offen'
}

# Datenbank-Port unter Windows ([database] port): Meldung bei fremdem PostgreSQL
# steht im Code, die Doku zitiert sie.
group_db_port() {
  need praxiszeit-server.py 'ist von einem anderen PostgreSQL belegt'
  need docs/INSTALL-NATIVE.md 'ist von einem anderen PostgreSQL belegt'
  need docs/setup-windows.md '[database]'
}

# Erzeugte Handbuch-Markdowns (frontend/src/handbuch -> docs/handbuch, public/help):
# der Generator vergleicht im --check-Modus, schreibt nichts.
# TOOL-1 (Release-Review 1.24.0): local-ci Schritt 0 läuft vor jeder
# Installation; im frischen Checkout (oder mit root-eigenem, älterem
# node_modules ohne tsx) fehlt tsx. Dann prüft ein node:22-Container: Repo nur
# lesend, Kopie von frontend/ + docs/handbuch/ nach /tmp, dort `npm ci` — der
# Host-Checkout bleibt unberührt. Ohne Docker wird die Gruppe mit Hinweis
# übersprungen, statt mit Exit 127 das ganze Gate abzubrechen.
group_handbuch_md() {
  if [ -x frontend/node_modules/.bin/tsx ]; then
    (cd frontend && npm run -s handbuch:md -- --check) || FAIL=1
    return
  fi
  if ! command -v docker >/dev/null 2>&1; then
    echo "ÜBERSPRUNGEN handbuch_md: frontend/node_modules/.bin/tsx fehlt und Docker ist nicht verfügbar"
    echo "             → installieren: docker run --rm --user \$(id -u):\$(id -g) -e HOME=/tmp -v \"\$PWD/frontend\":/app -w /app node:22-alpine npm ci"
    return
  fi
  echo "handbuch_md: tsx fehlt in frontend/node_modules — prüfe im node:22-Container (npm ci, ~1–2 min)"
  docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e npm_config_update_notifier=false \
    -v "$PWD":/repo:ro node:22-alpine sh -c '
      set -e
      mkdir -p /tmp/r
      tar -C /repo --exclude=frontend/node_modules --exclude=frontend/dist -cf - frontend docs/handbuch | tar -C /tmp/r -xf -
      cd /tmp/r/frontend
      npm ci --silent --ignore-scripts --no-audit --no-fund >/dev/null
      npm run -s handbuch:md -- --check' || FAIL=1
}

# pzweb-Kopie des Handbuch-Codes (scripts/sync-handbuch-to-pzweb.sh): das Skript
# läuft in ein Temp-Verzeichnis, Vergleich per diff -r. Ziel = $PZWEB_DIR, sonst
# ../pzweb. Fehlt es oder enthält es noch kein frontend/src/handbuch (z. B. pzweb
# auf main vor dem Auslieferungs-Merge), meldet die Gruppe "übersprungen" (Exit 0,
# CI hat kein pzweb-Checkout). Verglichen wird gegen den Stand, der ausgeliefert wird.
group_handbuch_pzweb() {
  local pz="${PZWEB_DIR:-../pzweb}" tmp
  # Ausdrücklich gesetztes PZWEB_DIR: fehlendes Handbuch ist ein Fehler, kein Überspringen.
  if [ -n "${PZWEB_DIR:-}" ] && [ ! -d "$pz/frontend/src/handbuch" ]; then
    echo "FEHLT     handbuch_pzweb: PZWEB_DIR=$pz hat kein frontend/src/handbuch"
    FAIL=1
    return
  fi
  if [ ! -d "$pz" ] || [ ! -d "$pz/frontend/src/handbuch" ]; then
    echo "handbuch_pzweb: übersprungen (kein pzweb-Checkout mit frontend/src/handbuch unter $pz)"
    return 0
  fi
  tmp="$(mktemp -d)"
  mkdir -p "$tmp/frontend/src/handbuch" "$tmp/frontend/public/handbuch/img"
  echo "{}" > "$tmp/frontend/package.json"
  bash scripts/sync-handbuch-to-pzweb.sh "$tmp" >/dev/null || { FAIL=1; rm -rf "$tmp"; return; }
  if ! diff -r "$tmp/frontend/src/handbuch" "$pz/frontend/src/handbuch" \
     || ! diff -r "$tmp/frontend/public/handbuch/img" "$pz/frontend/public/handbuch/img"; then
    echo "ABWEICHUNG handbuch_pzweb: pzweb-Kopie veraltet -> bash scripts/sync-handbuch-to-pzweb.sh $pz"
    FAIL=1
  fi
  rm -rf "$tmp"
}

# DSGVO Art. 17 (Schlussreview): der Löschweg Deaktivieren -> Anonymisieren -> Löschen
# gehört ins Praxisleitungs-Buch; Fristen und Beschriftungen stehen im Code.
group_dsgvo_art17() {
  need_code "Anonymisieren (DSGVO Art. 17)"
  need_code "Endgültig löschen (DSGVO Art. 17)"
  need_code "if days_since_deactivation < 14:"
  need_code "if days_since < 730:"
  need docs/handbuch/HANDBUCH-ADMIN.md 'Wie entferne ich eine Person endgültig (DSGVO Art. 17)?'
  need docs/handbuch/HANDBUCH-ADMIN.md 'Sperrfrist von 14 Tagen'
  need docs/handbuch/HANDBUCH-ADMIN.md 'mindestens 730 Tage'
  need docs/handbuch/HANDBUCH-ADMIN.md '**Anonymisieren**'
}

# Problem melden (mrd-report-1, #557): die zitierten Beschriftungen stehen im
# Code, beide Handbücher und beide Kurzanleitungen nennen „Problem melden",
# die Installationsanleitungen die ausgehenden Ziele (Meldeweg, Ersatzhost, Updates).
group_report() {
  need_code "An Entwickler schicken"
  need_code "Als Datei speichern"
  need_code "Protokollauszug anhängen (bereinigt)"
  need_code "Bekannte Probleme ansehen"
  local f
  for f in docs/handbuch/HANDBUCH-MITARBEITER.md docs/handbuch/HANDBUCH-ADMIN.md \
           docs/handbuch/CHEATSHEET-MITARBEITER.md docs/handbuch/CHEATSHEET-ADMIN.md; do
    need "$f" "Problem melden"
  done
  for f in docs/INSTALLATION.md docs/INSTALL-NATIVE.md docs/INSTALL-DOCKER.md; do
    need "$f" "report.mr-development.de:443"
    need "$f" "praxiszeit.mr-development.de:443"
    need "$f" "updates.mr-development.de:443"
  done
  need docs/NATIVE-BETRIEB.md "report_key"
  need docs/INSTALL-DOCKER.md "FEEDBACK_REPORT_KEY"
}

# Vertrag ab dem ersten Arbeitstag (Plan 2026-11-21, Task 8): Hinweis- und
# Knopftext im Dialog „Arbeitszeit anpassen…“ (Global Constraints, wörtlich) und
# die Anerkennen-Liste. Die Texte stehen in workingHoursTexts.ts (dort setzen
# WorkingHoursModal.tsx/firstWorkDayHint.ts die Daten ein); das Handbuch zitiert
# sie mit Beispieldaten.
group_vertrag_ab_eintritt() {
  local t=frontend/src/pages/admin/users/workingHoursTexts.ts
  local h=frontend/src/handbuch/content/praxisleitung.ts
  need "$t" '`Vom ${formatDate(firstWorkDay)} (erster Arbeitstag) bis zum ${formatDate(until)} gilt noch der Vertrag `'
  need "$t" '`vom Anlegen (${contract}). Soll die heutige Arbeitszeit schon ab dem ersten Arbeitstag gelten?`'
  need "$t" '`Ab ${formatDate(firstWorkDay)} übernehmen`'
  need "$t" "'Einträge, die Zeit verlieren'"
  need "$t" "'Anerkannte Einträge zählen mit der ganzen gestempelten Zeit, auch bei späteren Änderungen. '"
  need "$t" "'Anerkennen lässt sich nicht zurücknehmen.'"
  need "$t" '`Speichern und ${n} Einträge anerkennen`'
  need_code_label frontend/src/pages/admin/users/RecognizeEntriesList.tsx 'Tag ohne Block'
  need "$h" "id: 'vertrag-ab-eintritt'"
  need "$h" '„Vom 01.10.2026 (erster Arbeitstag) bis zum 19.11.2026 gilt noch der Vertrag vom Anlegen ('
  need "$h" '). Soll die heutige Arbeitszeit schon ab dem ersten Arbeitstag gelten?“'
  need "$h" '[[Ab 01.10.2026 übernehmen]]'
  need "$h" '**Einträge, die Zeit verlieren**'
  need "$h" '[[Speichern und 2 Einträge anerkennen]]'
  need "$h" '„Tag ohne Block“'
  need docs/handbuch/HANDBUCH-ADMIN.md 'Die Arbeitszeit gilt erst ab heute – wie korrigiere ich sie ab dem ersten Arbeitstag?'
  need docs/handbuch/HANDBUCH-ADMIN.md 'Soll die heutige Arbeitszeit schon ab dem ersten Arbeitstag gelten?'
  need docs/handbuch/CHEATSHEET-ADMIN.md 'Ab {erster Arbeitstag} übernehmen'
  # Task 11: Sammel-Anerkennen im Monatsjournal (Knopf, Auswahl, Rückfrage).
  local j=frontend/src/components/MonthlyJournal.tsx
  local c=frontend/src/utils/creditOverride.ts
  need "$j" '`Ausgewählte anerkennen (${selectedEntries.length})`'
  need_code_label "$j" 'Alle nicht angerechneten auswählen'
  need "$c" '`${subject} mit der ganzen gestempelten Zeit angerechnet (zusätzlich ${formatHoursHM(extraMinutes / 60)} h). `'
  need "$c" "'Anerkennen lässt sich nicht zurücknehmen. Der Vorgang wird protokolliert.'"
  need "$h" '[[Ausgewählte anerkennen (2)]]'
  need "$h" '[[Alle nicht angerechneten auswählen]]'
  need "$h" '„2 Einträge werden mit der ganzen gestempelten Zeit angerechnet (zusätzlich 3:00 h). Anerkennen lässt sich nicht zurücknehmen. Der Vorgang wird protokolliert.“'
  need docs/handbuch/HANDBUCH-ADMIN.md 'Ausgewählte anerkennen (2)'
  need docs/handbuch/CHEATSHEET-ADMIN.md 'Ausgewählte anerkennen (n)'
  # #580: Misch-Tag in der Anerkennen-Liste (Kennzeichen + Zeile).
  need "$t" "export const MIXED_DAY_BADGE = 'Misch-Tag';"
  need "$t" "'Anerkennen Sie den Eintrag dieses Tages, ist die Senkung keine Verkürzung.'"
  need "$t" "'Kein Eintrag dieses Tages lässt sich hier anerkennen – die Senkung zählt als Verkürzung.'"
  need "$t" "'Der Eintrag dieses Tages wird anerkannt – die Senkung ist keine Verkürzung.'"
  need "$t" '`${weekdayShortDate(day.date)}: Gutschrift der Abwesenheit ${hm(day.old_hours)} h → ${hm(day.new_hours)} h. ${tail}`'
  need "$h" '„Mo 05.10.: Gutschrift der Abwesenheit 4:00 h → 2:00 h. Anerkennen Sie den Eintrag dieses Tages, ist die Senkung keine Verkürzung.“'
  need "$h" 'das Kennzeichen „Misch-Tag“'
}

# Altzeilen nach Schlüsselwechsel anerkennen (#595): Knopf, Felder und
# Ergebnissatz der Karte „Prüfung des Änderungsprotokolls“, wie sie Handbuch
# und BACKUP.md zitieren.
group_audit_key_change() {
  local k=frontend/src/components/AuditIntegrityCard.tsx
  local h=frontend/src/handbuch/content/praxisleitung.ts
  need_code_label "$k" 'Altzeilen anerkennen…'
  need_code_label "$k" 'Ihr Passwort'
  need "$k" 'Altzeilen nach Schlüsselwechsel anerkannt.'
  need "$h" '[[Altzeilen anerkennen…]]'
  need "$h" '**Ihr Passwort**'
  need "$h" '„Altzeilen nach Schlüsselwechsel anerkannt“'
  need docs/handbuch/HANDBUCH-ADMIN.md 'Altzeilen nach Schlüsselwechsel'
  need docs/BACKUP.md '[Altzeilen anerkennen…]'
  need docs/BACKUP.md '„Altzeilen nach Schlüsselwechsel anerkannt“'
  need CLAUDE.md '`audit_key_change` (#595)'
}

# #613: Arbeitszeit im Wechsel alle N Wochen — Beschriftungen und Wortlaute des
# Dialogs, der Berichte und der Server-Meldungen, die Handbuch, Kurzanleitung und
# Kontexthilfe zitieren.
group_wechsel() {
  local h=frontend/src/handbuch/content/praxisleitung.ts
  need_code 'Im Wechsel alle N Wochen'
  need_code 'Woche 1 in alle Wochen kopieren'
  need_code 'Woche 1 beginnt am'
  need_code 'Wechsel alle … Wochen'
  need_code 'Im Wechsel – Blöcke nur im Dialog ändern.'
  need_code 'h im Wechsel über {len(rot.weeks)} Wochen'
  need_code 'gilt im Wechsel nicht weiter. Bitte „Fenster entfernen“'
  need "$h" '[[Im Wechsel alle N Wochen]]'
  need "$h" '[[Woche 1 in alle Wochen kopieren]]'
  need "$h" '**Wechsel alle … Wochen**'
  need "$h" '„Im Wechsel – Blöcke nur im Dialog ändern.“'
  need docs/handbuch/HANDBUCH-ADMIN.md 'Im Wechsel alle N Wochen'
  need docs/handbuch/CHEATSHEET-ADMIN.md 'Im Wechsel alle N Wochen'
  need frontend/src/constants/helpContent.tsx 'Im Wechsel alle N Wochen'
  need frontend/src/components/DocViewer.tsx 'Im Wechsel alle N Wochen'
  need docs/BERECHNUNGEN.md 'Vertrag 5 × 8 h'
  need docs/GLOSSAR.md 'Zykluswoche'
  need CLAUDE.md 'Wechsel alle N Wochen (#613'
}

# Mehr als 10 Stunden mit Begründung (§ 3), eigene Anträge und eigenes Journal
# der Verwaltung (1.30.2): Beschriftungen wie im Code, keine feste Sperre mehr.
group_mehr_als_10h() {
  local h=frontend/src/handbuch/content/praxisleitung.ts
  local m=frontend/src/handbuch/content/mitarbeitende.ts f
  need_code 'Begründung für mehr als 10 Stunden (z. B. Notfall, § 14 ArbZG)'
  need_code 'Mehr als 10 Stunden am Tag'
  need_code 'Mit Begründung speichern'
  need_code 'Mehr als 10 Stunden begründet'
  need_code 'Administratoren dürfen eigene Anträge selbst genehmigen'
  need_code 'Eigene Anträge von Administratoren'
  need "$h" '„Mehr als 10 Stunden am Tag“'
  need "$h" '[[Mit Begründung speichern]]'
  need "$h" 'Mehr als 10 Stunden begründet'
  need "$h" '[[Administratoren dürfen eigene Anträge selbst genehmigen]]'
  need "$h" 'macht sie nicht automatisch zulässig'
  need "$m" '[[Begründung für mehr als 10 Stunden]]'
  need "$m" 'macht sie nicht automatisch zulässig'
  for f in docs/handbuch/CHEATSHEET-ADMIN.md frontend/src/components/DocViewer.tsx frontend/src/constants/helpContent.tsx; do
    need "$f" 'Eigene Anträge von Administratoren'
  done
  forbid docs/handbuch/CHEATSHEET-ADMIN.md 'manuelle Eingabe/Antrag: **harte Sperre**'
  forbid docs/handbuch/CHEATSHEET-MITARBEITER.md 'manuelle Eingabe gesperrt'
  forbid docs/handbuch/SCHNELLSTART.md 'ist das Eintragen gesperrt'
  forbid frontend/src/components/DocViewer.tsx 'ist das Eintragen gesperrt'
  forbid "$m" 'beim Eintragen von Hand gesperrt'
  # Selbständige Inhaber sind keine Arbeitnehmer, § 18 trifft sie nicht.
  forbid docs/specs/arbzg/arbzg-compliance.md 'Praxisinhaber fallen als'
}

# --- weitere Gruppen werden oberhalb dieser Zeile eingefügt ---

run_group() {
  if declare -F "group_$1" >/dev/null; then
    "group_$1"
  else
    echo "Unbekannte Gruppe: $1"; FAIL=1
  fi
}

if [ "$#" -eq 0 ]; then
  echo "Aufruf: bash scripts/check-doc-sync.sh <gruppe>…|all"
  exit 2
fi
if [ "$1" = "all" ]; then
  set -- $(declare -F | awk '{print $3}' | sed -n 's/^group_//p')
fi
for g in "$@"; do run_group "$g"; done
[ "$FAIL" -eq 0 ] && echo "OK: $*"
exit "$FAIL"
