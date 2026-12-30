# F-011 – 4-Augen-Prinzip

**Status:** Technisch umgesetzt für eigene Anträge von Administratoren (Stand 1.30.2), ergänzt durch organisatorische Regeln
**Kategorie:** Datenschutz / Interne Governance

---

## Risiko

PraxisZeit kennt zwei Rollen:

- **Employee** – verwaltet eigene Zeiteinträge und Abwesenheiten
- **Admin** – Vollzugriff auf Daten, Berichte, Exporte und Einstellungen der Praxis

Ein einzelner Admin kann alle Daten einsehen, ändern und exportieren. Eigene Zeiten und Abwesenheiten kann er direkt ändern, ohne dass eine zweite Person zustimmt.

---

## Was PraxisZeit technisch verhindert

| Fall | Verhalten |
|------|-----------|
| Eigener Änderungs- oder Urlaubsantrag, es gibt einen weiteren aktiven Admin | gesperrt (403), eine andere Person entscheidet |
| Derselbe Fall mit der Einstellung „Administratoren dürfen eigene Anträge selbst genehmigen“ | erlaubt; Standard ist **aus**, das Umschalten steht im Änderungsprotokoll |
| Eigener Antrag, es gibt keinen weiteren aktiven Admin | erlaubt, sonst wäre die Praxis blockiert |
| Eigene Ausnahme von der Pflicht-Pause (§ 4 ArbZG), die genehmigt werden muss | im Antrag immer gesperrt, auch mit der Einstellung und beim einzigen Admin; ablehnen geht |

Code: `admin_users.self_approval_forbidden`, für die Pausenausnahme `admin_change_requests.review_change_request`; Einstellung `admin_self_approval_allowed`.

## Was PraxisZeit nicht verhindert

- **Direkte Änderungen eigener Zeiten.** Administratoren ändern eigene Einträge ohne Antrag: in der eigenen Zeiterfassung (seit 1.30.2 auch im Tab „Journal“), im Admin-Dashboard und über die Benutzerverwaltung. Auch Abwesenheiten tragen sie direkt ein. Über Admin-Dashboard und Benutzerverwaltung gilt das auch für eine eigene Pausenausnahme mit Begründung; in der eigenen Zeiterfassung wird sie zum Antrag, wenn die Praxis eine Genehmigung verlangt. Das 4-Augen-Prinzip gilt für Anträge, nicht für die direkten Wege.
- Der Ausgleich ist die Nachvollziehbarkeit: Jede Änderung steht mit handelnder Person, Zeitpunkt sowie alten und neuen Werten im **Änderungsprotokoll**. Es ist gegen nachträgliche Änderung geschützt (Prüfsummen-Kette, seit 1.23.0) und wird nachts geprüft.

Eine Praxis, die auch eigene Zeiten der Administratoren durch eine zweite Person prüfen lassen will, regelt das organisatorisch (siehe unten).

---

## Weitere technische Maßnahmen

| Maßnahme | Beschreibung |
|----------|-------------|
| **Änderungsprotokoll** | Zeiteinträge, Abwesenheiten, Überträge, Einstellungen, Zugriffe auf Gesundheitsdaten |
| **Konto-Vorgänge** | angelegte, deaktivierte und umgestellte Konten, Zwei-Faktor, gesperrte Anmeldungen |
| **Token-Versionierung** | Alle Sitzungen enden bei einer Passwortänderung |
| **Rate Limiting** | Login-Versuche auf 5/Minute begrenzt |
| **Passwortregel** | 10–128 Zeichen, Groß-/Kleinbuchstaben und Ziffer, keine gängigen Passwörter |
| **2FA** | TOTP für alle Benutzer verfügbar (F-019) |

---

## Empfohlene organisatorische Maßnahmen

1. **Zwei Admin-Konten** ab etwa drei Mitarbeitenden, z. B. Praxisinhaber:in und Praxismanagement
2. **Einstellung ausgeschaltet lassen**, wenn mehrere Administratoren vorhanden sind; eine bewusste Abweichung schriftlich festhalten
3. **Änderungsprotokoll prüfen**, mindestens monatlich, auch die Änderungen der Administratoren an eigenen Zeiten (Personenfilter)
4. **Passwörter nicht teilen**, jeder Admin hat ein eigenes Konto; 2FA für Admin-Konten einschalten
5. **Minimalprinzip:** Admin-Rechte nur für Personen, die sie brauchen; bei Personalwechsel das alte Konto sofort deaktivieren

---

## DSGVO-Relevanz

Nach **Art. 5 Abs. 1 lit. f DSGVO** (Integrität und Vertraulichkeit) und **Art. 32 DSGVO** sind geeignete technische und organisatorische Maßnahmen nötig, um unbefugte oder unrichtige Verarbeitung zu verhindern. Die Maßnahmen oben gehören zu den TOMs.

Vollständige Verarbeitungsübersicht: [verarbeitungsverzeichnis.md](verarbeitungsverzeichnis.md)
