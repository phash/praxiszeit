# Verarbeitungsverzeichnis nach Art. 30 DSGVO

**Verantwortlicher:** [Name der Praxis / des Unternehmens]
**Stand:** 2026-12 (PraxisZeit 1.30.2)
**Erstellt mit:** PraxisZeit-Zeiterfassungssystem

---

## 1. Allgemeine Angaben zur Verarbeitungstätigkeit

| Feld | Inhalt |
|------|--------|
| **Bezeichnung** | Elektronische Zeiterfassung und Arbeitszeitverwaltung |
| **Zweck** | Erfassung und Auswertung von Arbeitszeiten, Abwesenheiten und Überstunden der Mitarbeitenden; Einhaltung des ArbZG (§16 Aufzeichnungspflicht) |
| **Rechtsgrundlage** | Art. 6 Abs. 1 lit. c DSGVO (rechtliche Verpflichtung: § 16 Abs. 2 ArbZG, § 3 Abs. 2 Nr. 1 ArbSchG i. V. m. BAG 1 ABR 22/21, § 17 MiLoG), Art. 6 Abs. 1 lit. b DSGVO (Durchführung des Beschäftigungsverhältnisses, u. a. Anrechnung der Arbeitszeit); § 26 BDSG nach EuGH C-34/21 nur ergänzend |
| **Besondere Kategorien (Art. 9)** | Ja: Gesundheitsdaten (Krankmeldungen/Abwesenheiten wegen Krankheit) |
| **Rechtsgrundlage Art. 9** | Art. 9 Abs. 2 lit. b DSGVO (Beschäftigungsverhältnis) i.V.m. §26 Abs. 3 BDSG |

---

## 2. Verantwortlicher

| Feld | Inhalt |
|------|--------|
| **Name / Firma** | [Name der Praxis / des Unternehmens] |
| **Adresse** | [Straße, PLZ, Ort] |
| **Telefon** | [Telefonnummer] |
| **E-Mail** | [E-Mail-Adresse] |
| **Datenschutzbeauftragter** | [Name, falls vorhanden – sonst „nicht gesetzlich erforderlich"] |

---

## 3. Kategorien betroffener Personen

| Kategorie | Beschreibung |
|-----------|-------------|
| **Mitarbeitende (Arbeitnehmer)** | Alle Beschäftigten der Praxis/des Unternehmens, die das System nutzen |
| **Admins** | Praxisinhaber/in oder beauftragte Person mit erhöhten Zugriffsrechten |

---

## 4. Kategorien personenbezogener Daten

### 4.1 Stammdaten (Nutzerkonto)

| Datenkategorie | Felder | Rechtsgrundlage |
|----------------|--------|-----------------|
| Identifikationsdaten | Benutzername, Vorname, Nachname | Art. 6 Abs. 1 lit. b DSGVO |
| Kontaktdaten | E-Mail-Adresse (optional) | Art. 6 Abs. 1 lit. b DSGVO |
| Zugangs­daten | Passwort-Hash (bcrypt_sha256), JWT-Token-Version, TOTP-Secret (Base32-Klartext, DB-Spalte users.totp_secret – AES-Verschlüsselung ausstehend, siehe TODO), optional | Art. 6 Abs. 1 lit. b DSGVO |
| Vertrags­daten | Wochenstunden, Arbeitstage, Tagesplan, Soll-Arbeitszeiten (Arbeitszeit-Blöcke je Wochentag mit Pause innerhalb der Blöcke), Urlaubstage, Kalenderfarbe | Art. 6 Abs. 1 lit. b DSGVO |
| Organisations­daten | Abteilung/Bereich (optional, Freitext; #162) | Art. 6 Abs. 1 lit. f DSGVO (Organisation/Dienstplanung) |

> **Abteilung (#162):** optionales Gruppierungsmerkmal. Im Team-Abwesenheitskalender wird die Abteilung aus Datenminimierungsgründen **nur Administrator:innen** ausgeliefert (Filter-Use-Case); Kolleg:innen erhalten die Kalenderansicht ohne Abteilungsmerkmal.

### 4.2 Zeiterfassungsdaten

| Datenkategorie | Felder | Rechtsgrundlage |
|----------------|--------|-----------------|
| Arbeitszeitdaten | Datum, Startzeit, Endzeit, Pausenminuten, Notiztxt | Art. 6 Abs. 1 lit. c DSGVO (§16 ArbZG) |
| Sonn-/Feiertagsarbeit | Ausnahmegrund-Dokumentation (§10 ArbZG) | Art. 6 Abs. 1 lit. c DSGVO |
| Begründungen zu Abweichungen (§§ 3, 4 ArbZG) | Pflicht-Pause nicht möglich (`break_waiver_reason`), mehr als 10 Stunden am Tag (`max_hours_exception_reason`, seit 1.30.2); Freitext, keine Gesundheitsangaben (Hinweis am Eingabefeld für mehr als 10 Stunden) | Art. 6 Abs. 1 lit. c DSGVO (§ 16 Abs. 2 ArbZG), lit. f (Nachweis gegenüber der Aufsichtsbehörde) |
| Anrechnung der Arbeitszeit | nicht angerechnete Minuten (`uncredited_minutes`), Anerkennung (`credit_override`), automatisch geschlossen (`auto_closed`), angewandter Puffer (`clamp_grace_minutes`), Rohstempel (`raw_start_time`/`raw_end_time`) | Art. 6 Abs. 1 lit. b DSGVO (Anrechnung), lit. c (§ 16 Abs. 2 ArbZG, § 17 MiLoG) |

### 4.3 Abwesenheitsdaten

| Datenkategorie | Felder | Rechtsgrundlage | Besondere Kategorie |
|----------------|--------|-----------------|---------------------|
| Urlaub | Datum, Zeitraum | Art. 6 Abs. 1 lit. b DSGVO | Nein |
| Ergänzter Urlaub (seit 1.29.0, `vacation_supplements`) | Jahr, Tage, Notiz (Freitext, keine Gesundheitsangaben; bei Anonymisierung geleert), wer/wann geändert | Art. 6 Abs. 1 lit. b DSGVO (Gewährung von Urlaub, u. a. Mindesturlaub nach BUrlG); § 26 BDSG nur ergänzend | Nein |
| Urlaub vor dem Start (seit 1.30.1, `vacation_supplements.taken_before_days`) | Jahr, Zahl der Urlaubstage vor Einführung der Software (keine Kalendertage), wer/wann geändert | Art. 6 Abs. 1 lit. b DSGVO (Führung des Urlaubskontos); § 26 BDSG nur ergänzend | Nein |
| Ausgezahlte Stunden (`overtime_payouts`) | Monat, Minuten, Grund, Notiz (Freitext, keine Gesundheitsangaben; bei Anonymisierung geleert), wer/wann geändert; keine Lohnbeträge | Art. 6 Abs. 1 lit. b DSGVO (Führung des Arbeitszeitkontos); § 26 BDSG nur ergänzend | Nein |
| Fortbildung | Datum, Zeitraum | Art. 6 Abs. 1 lit. b DSGVO | Nein |
| Sonstige Abwesenheit | Datum, Zeitraum | Art. 6 Abs. 1 lit. b DSGVO | Nein |
| **Krankmeldung** | Datum, Zeitraum | Art. 9 Abs. 2 lit. b DSGVO i.V.m. §26 Abs. 3 BDSG | **Ja (Art. 9)** |
| **Nachtarbeitnehmer-Status** | `is_night_worker`-Flag (Bool) gem. §6 ArbZG | Art. 6 Abs. 1 lit. c (ArbZG §6); ggf. Art. 9 Abs. 2 lit. b | **Ja – Gesundheitsbezug** (erhöhtes Berufsrisiko) |

> **Hinweis zu Krankheitsdaten:** Das System unterscheidet Abwesenheiten vom Typ „sick". Diese Gesundheitsdaten werden bei Excel- und ODS-Exporten standardmäßig **nicht** ausgegeben (Privacy by Default gem. Art. 25 DSGVO, maskiert als „Abwesenheit"). Die Anzeige erfordert aktive Freischaltung durch den Admin und wird im Audit-Log protokolliert (Aktion: `health_export`).
>
> **Hinweis zum Nachtarbeitnehmer-Status:** Das `is_night_worker`-Flag ist gesundheitsbezogen (§6 ArbZG: erhöhtes Gesundheitsrisiko) und wird analog zu Krankmeldungsdaten behandelt. JSON-Reportzugriffe werden protokolliert (Aktion: `health_data_read`).

### 4.4 Verlaufsdaten / Änderungshistorie

| Datenkategorie | Felder | Zweck |
|----------------|--------|-------|
| Arbeitszeitenhistorie | Wochenstunden, Tagesplan, Arbeitszeit-Blöcke, Gültigkeitsdatum, Begründung rückwirkender Änderungen (Freitext, bei Anonymisierung geleert) | Korrekte historische Berechnung von Soll und Anrechnung; Nachweis rückwirkender Änderungen |
| Änderungsanträge | Zeiteintrags-Korrekturen mit Begründung, inkl. Antrag auf Anrechnung nicht angerechneter Zeit | Transparenz, Nachvollziehbarkeit, Anfechtung der automatischen Anrechnung |
| Audit-Log | Benutzer, Aktion, Zeitstempel, Details, inkl. Neukappungen und Anerkennungen | Nachvollziehbarkeit von Admin-Aktionen, DSGVO-Compliance |

> **Automatisierte Anrechnung (Art. 22, Art. 13 Abs. 2 lit. f DSGVO):** Die Kappung gegen die Arbeitszeit-Blöcke läuft beim Stempeln automatisch und wirkt auf das Überstundenkonto (Risiko gering bis mittel). Schutzmaßnahmen: jede nicht angerechnete Zeit ist sichtbar (Eintrag, Monatsjournal, Exportspalte), die Verwaltung kann sie anerkennen, Beschäftigte können die Anrechnung mit Begründung beantragen; Arbeitszeit-Änderungen laufen mit Vorschau, Bestätigung, Protokoll und Dashboard-Hinweis an die Betroffenen. Die Logik ist auf der Datenschutzseite der Anwendung beschrieben.

### 4.5 Signup-/Einwilligungs-Nachweisdaten (nur SaaS-Modus)

> Gilt **ausschließlich** im SaaS-Betrieb (`DEPLOYMENT_MODE=saas`, öffentliche Selbst­registrierung). On-Prem-/Native-Installationen erfassen diese Daten nicht (Signup-Endpoints liefern dort 404).

| Datenkategorie | Felder | Rechtsgrundlage | Besondere Kategorie |
|----------------|--------|-----------------|---------------------|
| Registrierungs-Metadaten | IP-Adresse, User-Agent, Zeitstempel | Art. 6 Abs. 1 lit. b + lit. f DSGVO (Vertragsanbahnung, Missbrauchs-/Enumeration-Schutz) | Nein |
| Einwilligungs-Nachweis | Zustimmung AGB/Datenschutz (Bool + Zeitpunkt) | Art. 7 Abs. 1 DSGVO (Nachweis der Einwilligung) | Nein |

Gespeichert in `signup_audit_logs`. IP-Adresse gilt nach Art. 4 Nr. 1 DSGVO als personenbezogenes Datum. Diese Daten werden bei der Tenant-Anonymisierung/-Löschung (`anonymize_tenant`) entfernt.

---

## 5. Aufbewahrungsfristen und Löschkonzept

| Datenkategorie | Aufbewahrungsfrist | Rechtsgrundlage | Löschmechanismus |
|----------------|-------------------|-----------------|------------------|
| Zeiterfassungsdaten | **2 Jahre** | §16 Abs. 2 ArbZG | Anonymisierung nach Deaktivierung; Purge nach Ablauf der Frist |
| Urlaubsdaten | 3 Jahre (steuerlich relevant) | §147 AO | Anonymisierung / Löschung nach Fristablauf |
| Ausgezahlte Stunden, ergänzter Urlaub, Urlaub vor dem Start | wie Zeiterfassungs- bzw. Urlaubsdaten | §16 Abs. 2 ArbZG / §147 AO | Notiz bei Anonymisierung geleert; Zeilen mit der Endlöschung der Person |
| Krankmeldungen | 2 Jahre (ArbZG) | §16 ArbZG | Anonymisierung nach Deaktivierung |
| Audit-Log-Einträge | 2 Jahre | interne Policy | Manuelle Bereinigung nach Fristablauf |
| Stammdaten (aktiver MA) | Für Dauer des Beschäftigungsverhältnisses | §26 BDSG | Deaktivierung bei Austritt |
| Stammdaten (inaktiver MA) | Bis Ablauf aller Aufbewahrungsfristen | §16 ArbZG / §147 AO | Anonymisierung + Purge |
| Passwort-Hashes | Bis Kontoschließung / Anonymisierung | Art. 6 Abs. 1 lit. b DSGVO | Überschreiben bei Anonymisierung |
| Signup-/Einwilligungs-Nachweis (nur SaaS) | 3 Jahre | Art. 7 Abs. 1 DSGVO (Nachweispflicht) / Verjährung | Scrubbing in `anonymize_tenant`, Löschung nach Fristablauf |

### Löschprozess (Implementierung in PraxisZeit)

1. **Deaktivierung:** Mitarbeiter wird auf `is_active = False` gesetzt (kein Login mehr möglich).
2. **Anonymisierung:** Nach Ausscheiden kann der Admin die Person anonymisieren:
   - Name → „Gelöschter Benutzer"
   - Benutzername → `deleted_<UUID-Präfix>`
   - E-Mail → leer
   - Abwesenheitsdaten bleiben (Typ, Stunden — sie tragen Saldo und Urlaubskonto der Aufbewahrungsjahre); Notiz und eigener Abwesenheitsgrund werden geleert (Sicherheitsaudit 2026-11-28, B-2)
   - Freitexte von Änderungs-/Urlaubsanträgen, Vertragshistorie und Änderungsprotokoll werden geleert, die Zeilen bleiben
   - Notiz des ergänzten Urlaubs wird geleert, Jahr und Tage bleiben, auch die Tage vor dem Start (Urlaubskonto)
   - Notiz der ausgezahlten Stunden wird geleert; Monat, Minuten und Grund bleiben (Überstundenkonto)
   - Zeiterfassungsdaten bleiben (ArbZG-Pflicht) samt Notiz und den Begründungen nach §§ 3, 4 und 10 ArbZG am Eintrag, aber ohne Personenbezug; die Zweitschriften im Antrag werden geleert
3. **Endgültige Löschung (Purge):** Erst nach Ablauf der 2-Jahres-Frist (§16 ArbZG) möglich:
   - Alle verbleibenden Daten werden gelöscht
   - Audit-Log-Eintrag bleibt als Nachweis erhalten
   - Verwaltungspersonen (Sicherheitsaudit 2026-11-28, B-1): Protokollzeilen über mandantenweite Vorgänge und Zugriffe auf Gesundheitsdaten (Art.-9-Nachweis) tragen die handelnde Verwaltung; die Endlöschung ist erst 730 Tage nach dem jüngsten solchen Vorgang und nach der Deaktivierung möglich. Vermerke über frühere Endlöschungen, entfernte Protokollzeilen oder das Neusetzen des Kettenendes werden nie gelöscht — ausgenommen der Vermerk des nächtlichen Aufbewahrungs-Purges über die eigenen Zeilen der Person: er geht bei ihrer Endlöschung mit, seine Kettenglieder übernimmt der Vermerk dieser Endlöschung. Eine Person mit solchen Vermerken wird nur anonymisiert (HTTP 409 mit Hinweis). Die Anonymisierung leert die Notizen dieser Vermerke nicht (sie ersetzt nur Benutzername/E-Mail), weil die Integritätsprüfung die erklärten Kettenglieder aus ihnen liest; Zeilen, die nur den Zugriff einer Verwaltung auf die Daten der Person belegen, verzögern deren Endlöschung nicht.

---

## 6. Empfänger der Daten

| Empfänger | Kategorie | Rechtsgrundlage | Dritt­land? |
|-----------|-----------|-----------------|------------|
| Praxisinhaberin / Geschäftsführung | Intern | Art. 6 Abs. 1 lit. b/c DSGVO | Nein |
| Lohnbuchhaltung | Intern / Extern (Steuerberater) | Art. 28 DSGVO (Auftragsverarbeitung) | Nein |
| Datev / Lohnprogramm | Extern (Software) | Art. 28 DSGVO | Nein |
| Finanzamt (im Rahmen Betriebsprüfung) | Behörde | Art. 6 Abs. 1 lit. c DSGVO | Nein |
| GitHub Inc. (Fehler-Monitoring, optional) | Extern (Auftragsverarbeiter) | Art. 28 DSGVO (AVV erforderlich) | Nein (EU-Standardvertragsklauseln) |

> **Auftragsverarbeitung:** Wird PraxisZeit auf einem externen Server (Hosting) betrieben, ist ein Auftragsverarbeitungsvertrag (AVV) nach Art. 28 DSGVO mit dem Hosting-Anbieter abzuschließen.
>
> **GitHub-Integration:** Bei aktivierter `GITHUB_TOKEN`-Konfiguration erstellt PraxisZeit automatisch GitHub Issues bei kritischen Fehlern. Es werden keine direkten personenbezogenen Daten (Name, E-Mail) im Issue-Titel übertragen. Technische Details im Issue-Body können indirekt Rückschlüsse erlauben. AVV mit GitHub Inc. abschließen oder Integration deaktivieren (kein `GITHUB_TOKEN` konfigurieren).

---

## 7. Technische und organisatorische Maßnahmen (TOM, Art. 32 DSGVO)

| Maßnahme | Umsetzung |
|----------|-----------|
| **Zugangskontrolle** | Benutzername + Passwort (bcrypt, 10–128 Zeichen + Komplexität, Abgleich mit einer Liste gängiger Passwörter und naheliegender Wörter beim Setzen), JWT-Tokens, optionale TOTP-2FA für alle Nutzer |
| **Zugriffskontrolle** | Rollenmodell (Admin / Mitarbeiter); Mitarbeitende sehen nur eigene Daten |
| **Token-Sicherheit** | Refresh-Token als HttpOnly-Cookie (XSS-Schutz), bei jeder Verlängerung neu ausgestellt, Ablauf nach 12 h ohne Nutzung (`REFRESH_TOKEN_IDLE_HOURS`), spätestens 7 Tage nach der Anmeldung; Access-Token kurzlebig (30 min) |
| **Weitergabekontrolle** | HTTPS (TLS) für alle Verbindungen (Pflicht in Produktion); kein API-Caching sensibler Daten (`Cache-Control: no-store` für alle `/api`-Antworten) |
| **Eingabekontrolle** | Audit-Log für Admin-Schreibaktionen und DSGVO-relevante Exporte/Lesezugriffe (Gesundheitsdaten) |
| **Verfügbarkeitskontrolle** | Docker-Health-Checks, PostgreSQL-Backups |
| **Trennungsgebot** | Rollenbasierte Datentrennung; Krankheitsdaten in Exporten standardmäßig ausgeblendet |
| **Privacy by Default** | Gesundheitsdaten (Krank + Nachtarbeit) in Exporten deaktiviert; opt-in mit Audit-Log |
| **Pseudonymisierung** | Anonymisierungsfunktion für ausgeschiedene Mitarbeitende (POST /anonymize, DELETE /purge) |
| **Betroffenenrechte (Art. 16)** | PUT /api/auth/profile: Stammdaten selbst korrigierbar |
| **Datenportabilität (Art. 20)** | GET /api/auth/me/export: maschinenlesbarer JSON-Export (Stammdaten + Zeit + Abwesenheiten) |
| **Auskunftsrecht (Art. 15)** | GET /api/me/data-export: vollständiger JSON-Export inkl. Vacation/Change-Requests + Audit-Logs; rate-limited 5/Tag; jeder Aufruf schreibt self_data_export-Audit-Log (Issue #119) |

---

## 8. Rechte der betroffenen Personen

Mitarbeitende haben folgende Rechte gem. DSGVO:

| Recht | Grundlage | Umsetzung |
|-------|-----------|-----------|
| Auskunft | Art. 15 DSGVO | GET /api/me/data-export (vollständig: Stammdaten inkl. ArbZG-Status und Arbeitszeit-Blöcken samt Verlauf, Zeit + Begründungen nach §§ 3, 4 und 10 ArbZG + nicht angerechnete Minuten/Anerkennung, Abwesenheiten, ergänzter Urlaub, Urlaub vor dem Start, Jahresüberträge und ausgezahlte Stunden, Urlaubs- und Änderungsanträge inkl. Begründung + proposed/original + Antrag auf Anrechnung, Audit-Logs mit old/new-Werten); zusätzlich `art15_meta`-Block mit Pflichtangaben Art. 15 (1)(a-h). Profile-Button "Meine Daten exportieren". Self-Export wird selbst als Audit-Eintrag (source=self_data_export) festgehalten. Diese Audit-Rows bleiben auch nach Anonymisierung erhalten (Rechenschaftspflicht Art. 5 Abs. 2). |
| Berichtigung | Art. 16 DSGVO | PUT /api/auth/profile: Name und E-Mail direkt änderbar; Änderungsantrag für Zeiteinträge |
| Löschung | Art. 17 DSGVO | Anonymisierung + Purge-Prozess (s. Abschnitt 5); POST /anonymize, DELETE /purge |
| Einschränkung | Art. 18 DSGVO | Deaktivierung des Kontos auf Anfrage (is_active = False) |
| Datenübertragbarkeit | Art. 20 DSGVO | GET /api/auth/me/export: maschinenlesbarer JSON-Export aller eigenen Daten |
| Widerspruch | Art. 21 DSGVO | An Verantwortlichen zu richten |

**Wahrnehmung unabhängig vom Lizenzstatus (Art. 12 Abs. 2 DSGVO):** Der
Lizenz-Read-Only-Modus (`LicenseReadOnlyMiddleware`, aktiv bei abgelaufener
On-Prem-Lizenz oder SaaS-`suspended`) blockiert **keine** schreibenden
DSGVO-Betroffenenrechts-Endpoints. Konkret durchgelassen werden via
Method+Pattern-Allowlist:

- `POST /api/admin/users/{id}/anonymize` (Art. 17 Anonymisierung)
- `DELETE /api/admin/users/{id}/purge` (Art. 17 endgültige Löschung)
- `POST /api/tenant/request-deletion` (Art. 17 Tenant-Level-Löschung)
- `POST /api/tenant/cancel-deletion` (Reversibilität von request-deletion)
- `PUT /api/auth/profile` (Art. 16 Berichtigung)

Lesende Endpoints (Art. 15 Auskunft, Art. 20 Portabilität) sind ohnehin
nicht von der Middleware erfasst, da nur Schreibmethoden geprüft werden.
Begründung: Aufsichtsbehörden bewerten kommerzielle Druckmittel gegen
Betroffenenrechte als Verstoß gegen Art. 12 Abs. 2 ("Erleichterung der
Wahrnehmung der Rechte").

---

## 9. Gemeinsame Verantwortlichkeit / Auftragsverarbeitung

- Wird PraxisZeit **lokal on-premises** betrieben: Kein AVV erforderlich.
- Wird PraxisZeit bei einem **externen Hosting-Anbieter** betrieben: AVV nach Art. 28 DSGVO erforderlich.
- Der **Steuerberater / die Lohnbuchhaltung** erhält ggf. Exports: Prüfen, ob AVV oder Berufsgeheimnis greift.

---

## 10. Änderungshistorie dieses Dokuments

| Datum | Version | Änderung | Bearbeiter |
|-------|---------|----------|------------|
| 2026-02-28 | 1.0 | Erstversion | [Name] |
| 2026-02-28 | 1.1 | TOTP-2FA-Felder, is_night_worker (Art. 9), GitHub als Empfänger, TOM aktualisiert, Betroffenenrechte vervollständigt | Claude Sonnet 4.6 |
| 2026-05-24 | 1.2 | Self-Service-Art-15-Export `/api/me/data-export` (Issue #119); Vacation-Audit-Purge nach 730 Tagen dokumentiert; Self-Export-Audit-Rows bleiben nach Anonymisierung erhalten (Art. 5 Abs. 2 Rechenschaftspflicht) | Claude Opus 4.7 |
| 2026-05-26 | 1.3 | H2-Fix: `LicenseReadOnlyMiddleware` exempted DSGVO-Betroffenenrechts-Endpoints (Art. 16 PUT /api/auth/profile; Art. 17 anonymize/purge/request-deletion/cancel-deletion) via Method+Pattern-Allowlist — Lizenz ist kein Druckmittel gegen Art. 12 Abs. 2 mehr | Claude Opus 4.7 |
| 2026-10 | 1.4 | PraxisZeit 1.20.0: Arbeitszeit-Blöcke als Vertragsdaten und im Verlauf; neue Kategorie „Anrechnung der Arbeitszeit" (`uncredited_minutes`, `credit_override`, `auto_closed`, `clamp_grace_minutes`); Rechtsgrundlage nach EuGH C-34/21 (§ 26 BDSG nur ergänzend); Hinweis zur automatisierten Anrechnung (Art. 22, Art. 13 Abs. 2 lit. f DSGVO) | Claude Opus 5.5 |
| 2026-12 | 1.5 | PraxisZeit 1.29.0: Kategorie ergänzter Urlaub (`vacation_supplements`); Datenauszug mit ergänztem Urlaub und Jahresüberträgen; Passwortregel 10–128 Zeichen mit Liste gängiger Passwörter; Sitzung endet nach 12 h ohne Nutzung; `Cache-Control: no-store` für API-Antworten | Claude Opus 5.5 |
| 2026-12 | 1.6 | PraxisZeit 1.30.0: Kategorie ausgezahlte Stunden (`overtime_payouts`: Monat, Minuten, Grund, Notiz), auch im Datenauszug | Claude Opus 5.6 |
| 2026-12 | 1.7 | PraxisZeit 1.30.1: Kategorie Urlaub vor dem Start (`taken_before_days`: Zahl der Tage je Jahr), auch im Datenauszug; Datenkategorien der Auskunft (`art15_meta`) um ausgezahlte Stunden, Jahresüberträge, ergänzten Urlaub und Urlaub vor dem Start ergänzt | Claude Opus 5.6 |
| 2026-12 | 1.8 | PraxisZeit 1.30.2: Begründung für mehr als 10 Stunden am Tag (`max_hours_exception_reason`, im Antrag `proposed_max_hours_exception_reason`); Begründungen nach §§ 3, 4 und 10 ArbZG vollständig in Datenauszug (Art. 15) und Datenexport (Art. 20) | Claude Opus 5.6 |

---

*Dieses Dokument ist gemäß Art. 30 DSGVO vom Verantwortlichen zu führen und auf Anfrage der Aufsichtsbehörde vorzulegen.*
