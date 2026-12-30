# PraxisZeit – Schnellstart für Admins

**In 10 Minuten von der Installation zur laufenden Zeiterfassung.** Diese Kurzanleitung führt durch die ersten Schritte als Administrator. Details stehen im [Admin-Handbuch](HANDBUCH-ADMIN.md).

---

## 0. Anmelden

Öffnen Sie PraxisZeit im Browser (`https://<server-adresse>`) und melden Sie sich mit den **Admin-Zugangsdaten** an, die bei der Installation gesetzt wurden.

> Beim ersten Aufruf erscheint evtl. eine Zertifikatswarnung (selbstsigniertes Zertifikat) → **„Erweitert" → „Weiter zu …"**. Einmalig pro Gerät.

**Passwort sofort ändern:** Profil (unten links) → *Passwort ändern*. Neue Passwörter: mindestens 10 Zeichen mit Groß- und Kleinbuchstabe und Ziffer; gängige Passwörter und der eigene Name werden abgelehnt. Nach 12 Stunden ohne Nutzung meldet PraxisZeit ab.

---

## 1. Praxis konfigurieren (Einstellungen)

**Einstellungen** (Zahnrad in der Navigation) – einmalig festlegen:

| Einstellung | Was tun |
|-------------|---------|
| **Bundesland** | Für die automatischen Feiertage (z. B. Bayern) |
| **Urlaubsgenehmigung** | An, wenn Urlaub erst vom Admin freigegeben werden soll; aus = Mitarbeiter buchen direkt |
| **Resturlaub aus dem Vorjahr** | Frist, bis zu der PraxisZeit an offene Tage erinnert (ohne Einstellung keine; gestrichen wird nichts) |
| **Sondertage 24./31.12.** | Heiligabend / Silvester als *frei*, *halber Tag* oder *verkürzt auf X Stunden* markieren (einzelne Tage unter „Verkürzte Tage") |
| **Onboarding-Tour** | Willkommens-Tour für neue Nutzer (Standard: **an**) |

---

## 2. Mitarbeiter anlegen

**Benutzerverwaltung → „Neue:r Mitarbeiter:in"** – pro Person:

1. **Benutzername** + **Passwort** (Startpasswort nach derselben Regel, Mitarbeiter ändert es selbst)
2. **Vor- / Nachname**, optional E-Mail (auch interne Adressen wie name@praxis.local)
3. **Wochenstunden** (z. B. 40 für Vollzeit, 20 für Teilzeit)
4. **Arbeitstage** bzw. – bei ungleichmäßiger Verteilung – **Tagesplan** (Stunden je Wochentag) oder **Arbeitszeit-Blöcke** (Modus „Nach Arbeitsblöcken"); „Gleichmäßig" gibt es nicht bei weniger als 5 Arbeitstagen pro Woche
5. **Urlaubsanspruch** (Tage/Jahr)
6. **Speichern**

**Sonderfälle:**
- **Ohne Stundenzählung:** Häkchen *„Stundenzählung aktiv (Soll-Stunden werden berechnet)"* entfernen – kein Soll/Ist, keine Überstunden; Urlaub/Krank werden trotzdem tagebasiert geführt. Hat nichts mit § 18 ArbZG zu tun (eigene Checkbox *„ArbZG-Prüfungen aussetzen"*).
- **Ein-/Austritt:** *Erster/Letzter Arbeitstag* setzen – außerhalb zählt kein Soll. Liegt der anteilige Urlaub dadurch unter dem gesetzlichen Mindesturlaub, zeigt die Benutzerverwaltung den Hinweis „Mindesturlaub" mit dem Knopf „Urlaub ergänzen"; PraxisZeit warnt nur, der Anspruch bleibt unverändert, bis Sie selbst Tage ergänzen.
- **Start mitten im Jahr:** Vor PraxisZeit genommenen Urlaub tragen Sie nach dem Anlegen für alle auf einmal ein – Hinweis im Admin-Dashboard und in der Benutzerverwaltung, Knopf „Urlaub nachtragen“.
- **Arbeitszeit-Blöcke (optional):** Modus „Nach Arbeitsblöcken" – je Wochentag bis zu drei Blöcke „von–bis" plus „Pause innerhalb der Blöcke"; daraus folgen Tagessoll und Anrechnung (Zeit vor, nach und zwischen den Blöcken zählt nur bis zum Puffer).
- **Spätere Änderungen:** Wochenstunden, Tagesplan, Blöcke, Modus und Arbeitstage lassen sich nach dem Anlegen nur noch über den Button „Arbeitszeit anpassen…" mit Wirkungsdatum ändern – direkt im Formular sind diese Felder dann nur noch Anzeige (siehe [Admin-Handbuch](HANDBUCH-ADMIN.md#mitarbeiter-bearbeiten)).

---

## 3. Erste Zeiterfassung prüfen

- Mitarbeiter melden sich an und **stempeln** (Dashboard → *Einstempeln* / *Ausstempeln* mit Pauseneingabe) **oder** tragen Zeiten manuell ein (*Zeiterfassung → + Neuer Eintrag*; einen vergangenen Tag beantragen sie über *Antrag*).
- Das **Admin-Dashboard** zeigt Team-Stunden, Salden und fehlende Buchungen.
- Gestempelte Zeit vor, nach oder zwischen den Arbeitszeit-Blöcken zeigt PraxisZeit als „nicht angerechnet"; tatsächlich geleistete Arbeit dort **„Anerkennen"** (Admin-Dashboard → Detailansicht oder Monatsjournal).

---

## 4. Laufender Betrieb

| Aufgabe | Wo |
|---------|-----|
| **Korrekturanträge** prüfen/freigeben | Admin → Änderungsanträge |
| **Urlaubsanträge** genehmigen | Admin → Anträge (bei aktiver Genehmigungspflicht) |
| **Berichte & Excel-Export** | Admin → Berichte (Monat/Jahr, ArbZG-Reports) |
| **Betriebsferien** | Admin → Abwesenheiten → Tab Betriebsferien (gilt für teilnehmende MA) |

---

## 5. Pflichten nicht vergessen (§16 ArbZG)

- **Zeitaufzeichnungen 2 Jahre aufbewahren** – sorgen Sie für **Backups**: Admin → *Datensicherung* (*Jetzt sichern*; unter Docker dort die tägliche Sicherung einschalten, nativ sichert das Betriebssystem täglich). Aufbewahrung für § 16 mindestens 730 Tage (*Datensicherung → Aufbewahrung*; nativ zusätzlich `retention_days` im Abschnitt [backup] der Datei config/praxiszeit.conf, Standard 31) oder Jahresarchive außerhalb des Servers.
- Über **10 h** Nettoarbeitszeit geht das Eintragen nur mit Begründung (Ausstempeln geht mit Warnung), über **8 h** kommt eine Warnung; Pflichtpausen bei mehr als 6 h (30 Min.) und mehr als 9 h (45 Min.), nie mehr als 6 h am Stück ohne Pause.

---

## Hilfe

- **Cheat-Sheet** + **Admin-Handbuch**: unten links in der Seitenleiste (Button „Schnellstart" / „Cheat-Sheet" / „Admin-Handbuch") oder über **Hilfe**.
- Vollständige Doku: [HANDBUCH-ADMIN.md](HANDBUCH-ADMIN.md) · [CHEATSHEET-ADMIN.md](CHEATSHEET-ADMIN.md)

---

*PraxisZeit · Zeiterfassung nach ArbZG · [gesetze-im-internet.de/arbzg](https://www.gesetze-im-internet.de/arbzg/BJNR117100994.html)*
