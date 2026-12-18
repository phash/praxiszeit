# #595 — Änderungsprotokoll: Altzeilen nach Schlüsselwechsel anerkennen

Stand 2026-12-08 · freigegeben (Ansatz A) · Issue https://github.com/phash/praxiszeit/issues/595

## Warum

Eine Praxis hat am 05.11. neu installiert und eine Sicherung des alten Systems eingespielt (vor 1.23.0, ohne Signaturprüfung). Die neue Installation hat einen neuen `SECRET_KEY`. Die v2-Prüfsummen (`row_hash`, HKDF aus `SECRET_KEY`, `app/core/audit_integrity.py`) der 69 Zeilen vom alten System lassen sich nicht nachrechnen. Seit Migration 076 meldet `run_daily_check` deshalb jede Nacht `CRITICAL app.audit_integrity` mit „69 veränderte Zeile(n)“. Es gibt keinen Weg, das zu beenden: `reanchor` setzt nur das Kettenende. Die Dauermeldung verdeckt echte Abweichungen.

## Ziele

- Verwaltung kann nicht prüfbare **v2-Altzeilen** einmal bewusst anerkennen: Passwort-Rückfrage, Pflichtgrund, dauerhafter Beleg.
- Nach der Anerkennung meldet die Prüfung diese Zeilen nicht mehr als `tampered`, sondern als eigene Zahl `legacy_key_changed`.
- Eine anerkannte Zeile, die danach verändert wird, fällt wieder als `tampered` auf.
- Die Karte erklärt den wahrscheinlichen Grund (anderer `SECRET_KEY` nach Serverumzug), bevor jemand anerkennt.

## Nicht-Ziele

- Kein Neusignieren von Protokollzeilen (kein UPDATE auf `time_entry_audit_logs`, keine neue DB-Funktion, keine Trigger-Änderung, keine Migration nötig). Begründung: `pz_audit_guard`, Restore-Routinenprüfung (`_assert_routines_match_migrations`) und das „nur anfügbar“-Prinzip bleiben unberührt.
- Keine Anerkennung von v3-Zeilen (`hash_version = 3`): die entstanden alle mit dem aktuellen Schlüssel — passt ihre Prüfsumme nicht, ist das ein echter Befund.
- Keine automatische Anerkennung, nie im Scheduler.
- Kein Restore-Hinweis in diesem Schritt (optional später).

## Anti-Ziele

- Die Aktion darf nicht zur Waschanlage werden: keine Anerkennung von Zeilen jünger als die Altbestandsgrenze `audit_legacy_cutoff` (`read_legacy_cutoff`), keine Zeilen mit gebrochenem Kettenglied, keine fehlenden Glieder „heilen“. **Korrektur #611 (1.28.1):** die Grenze ist die älteste gehashte Zeile — anerkennbar ist alles *ab* ihr (`>=`), nach oben begrenzt `_key_change_bound`.

## Ansätze (gewählt: A)

- **A — Vermerk mit Fingerabdrücken (gewählt).** Neue Vermerk-Zeile (gehasht mit aktuellem Schlüssel, sofort versiegelt) listet je anerkannter Zeile `id` + Fingerabdruck `sha256(_canonical(row, 2))` (hex). `verify_tenant` sammelt aus gültigen Vermerken die Paare und zählt eine v2-Zeile mit falschem `row_hash` als `legacy_key_changed`, wenn ihr aktueller Fingerabdruck dem gespeicherten entspricht; sonst `tampered`. Keine DB-Änderung.
- B — Altzeilen neu signieren: braucht UPDATE-Weg auf das Protokoll (SECURITY-DEFINER-Funktion, Migration, Restore-Prüfung). Verworfen.
- C — Nur Diagnosehinweis: Meldung bliebe nachts. Zu wenig.

## Entwurf

Backend (`app/services/audit_chain_service.py`):
- Konstanten `KEY_CHANGE_ACTION = "audit_legacy_key_accepted"` (< 40 Zeichen, varchar(40)), `KEY_CHANGE_SOURCE = "audit_key_change"`. Aktion in `MARKER_ACTIONS` aufnehmen (geschützter Vermerk: kein Löschen über `delete_rows`, Notizen beim Anonymisieren nie leeren — `keeps_notes_on_scrub`/`is_protected_marker`), Quelle in `ADMIN_PROCESS_SOURCES` (Endlöschungs-Sperre `purge_blocker` wie `reanchor`).
- `legacy_key_candidates(db, tenant_id)`: v2-Zeilen (`hash_version IS NULL`, `row_hash` gesetzt), deren `verify_row` scheitert, die nicht `_is_legacy_entry_row` sind, deren Kettenglied stimmt (`verify_chain_link`) und deren `created_at` ≥ `audit_legacy_cutoff` (ursprünglich ≤, korrigiert in #611). Noch nicht anerkannte. Ohne Grenze → keine Kandidaten.
- `accept_legacy_key_rows(db, tenant_id, *, changed_by, reason) -> dict`: Kettensperre (`_lock_chain`), Kandidaten neu ermitteln (nach der Sperre), leer → `ValueError("Es gibt keine Altzeilen, die anerkannt werden können.")`. Vermerk-Zeile: `old_note` = Befund (Anzahl), `new_note` = maschinenlesbarer Block (z. B. Zeilen `<id> <sha256>`) + Grund; Schreiben/Lesen nur über ein Funktionspaar `key_change_note()`/`parse_key_change_note()` (Round-Trip-Test). `seal_chain`, `SecurityEvent` (neue Konstante in `models/security_event.py`, z. B. `audit_legacy_key_accepted`, Label in `SecurityEventsCard.EVENT_LABELS`), commit, danach `check_tenant(..., record_failure=True)` zurückgeben (wie `reanchor_chain`).
- `verify_tenant`: vorab (oder in einem zweiten Durchgang) die Paare aus Vermerken mit gültigem Inhalt (`content_ok`) sammeln. Im Zweig „v2 mit row_hash, verify_row scheitert“: Fingerabdruck passt → `legacy_key_changed += 1` (+ ids, max 100), sonst wie bisher (`_is_legacy_entry_row` → legacy_deleted, sonst `_bad`). `intact` unverändert ohne `legacy_key_changed`. Neues Ergebnisfeld `legacy_key_changed`, plus `key_change_suspected: bool` = alle `tampered` sind v2, älter als die Grenze, mit stimmendem Kettenglied (Diagnose für die Karte). `_store_last_check`/`failure_detail` mitziehen.
- Router `admin_time_entries.py`: `GET /api/admin/audit/legacy-key-candidates` (Anzahl, ältestes/jüngstes Datum) und `POST /api/admin/audit/accept-legacy-key` mit Body `{reason, current_password}`: `require_admin`, Passwort-Rückfrage über `admin_users._require_admin_stepup` bzw. `auth.confirm_current_password` (S1-06-Regel: fehlt → 422, falsch → 400, nie 401), Grund ≥ 10 Zeichen (wie reanchor), `ValueError` → 400.

Frontend (`components/AuditIntegrityCard.tsx`):
- Bei `key_change_suspected`: Hinweis „Die veränderten Zeilen stammen alle aus der Zeit vor … Das passt zu einem Serverumzug oder einer Neuinstallation ohne die alte Datei config/.secret-key. Liegt die alte Datei noch vor, zuerst diese zurücklegen …“.
- Knopf „Altzeilen anerkennen …“ → Dialog mit Anzahl, Warntext (Echtheit dieser Zeilen ist danach nicht mehr belegbar; nur nach Klärung), Grund, aktuelles Passwort.
- Anzeige `legacy_key_changed` als neutrale Zeile („n Altzeilen nach Schlüsselwechsel anerkannt“).
- Audit-Quelle/Aktion Label in `constants/auditSources.ts`.

Doku (Doku-Sync-Regeln aus CLAUDE.md beachten): `docs/BACKUP.md` (Abschnitt SECRET_KEY: was passiert ohne alten Schlüssel, die Aktion), Handbuch Praxisleitung `frontend/src/handbuch/content/praxisleitung.ts` (Abschnitt Änderungsprotokoll prüfen) + `npm run handbuch:md`, `docs/CLAUDE-HISTORIE.md`/CLAUDE.md-Regel ergänzen (eine Zeile im #537-Block). `bash scripts/check-doc-sync.sh all` grün. Screenshots nur, falls die Karte im Handbuch abgebildet ist.

Tests:
- SQLite-Unit: Zeilen mit anderem `SECRET_KEY` anlegen (monkeypatch), Migration-076-Zustand nachbilden (Grenze setzen, versiegeln), Prüfung → tampered; Anerkennen → `legacy_key_changed`, intact; anerkannte Zeile verändern → wieder tampered; v3-Zeile mit falschem Hash nie Kandidat; Zeile jünger als Grenze nie Kandidat; ohne Grenze 400; ohne/falsches Passwort 422/400; Vermerk nicht löschbar/anonymisierbar; zweiter Aufruf ohne Kandidaten 400; Note-Round-Trip.
- PG: Falls der Weg rohes SQL oder die Trigger berührt (Vermerk-Insert unter App-Rolle, `pz_audit_guard`, `created_at`-Fenster), Ergänzung in `test_076_audit_chain_pg.py`.

## Dem Umsetzenden überlassen

Format des Vermerk-Blocks, genaue Texte (Ton wie bestehende Karte), ob die Kandidatenermittlung `verify_tenant` wiederverwendet.
