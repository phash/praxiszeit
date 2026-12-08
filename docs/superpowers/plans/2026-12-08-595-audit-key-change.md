# #595 Altzeilen nach Schlüsselwechsel anerkennen — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Verwaltung kann v2-Altzeilen, deren Prüfsumme nach einem `SECRET_KEY`-Wechsel nicht mehr nachrechenbar ist, einmal bewusst anerkennen; danach zählt die Prüfung sie als `legacy_key_changed` statt `tampered`, eine spätere Veränderung fällt wieder auf.

**Architecture:** Kein UPDATE auf Protokollzeilen, keine Migration. Eine neue gehashte (v3, aktueller Schlüssel) und sofort versiegelte Vermerk-Zeile listet je anerkannter Zeile `id` + `sha256(_canonical(row, 2))`. `verify_tenant` liest vorab die Paare aus gültigen Vermerken und zählt eine passende, berechtigte v2-Zeile als `legacy_key_changed`.

**Tech Stack:** FastAPI/SQLAlchemy (Python 3.12), pytest (SQLite + PG18), React 18 + TS + Vitest/RTL.

**Spec:** `docs/superpowers/specs/2026-12-08-595-audit-key-change-design.md`

## Global Constraints

- Repo-Regeln aus `CLAUDE.md` gelten (öffentliches Repo: keine Kunden-/Praxisnamen; F-026-Tenant-Filter an jeder Query; `time_entry_audit_logs.action`/`source` < 40 Zeichen).
- Konstanten: `KEY_CHANGE_ACTION = "audit_legacy_key_accepted"`, `KEY_CHANGE_SOURCE = "audit_key_change"`, Security-Event `EVENT_AUDIT_LEGACY_KEY_ACCEPTED = "audit_legacy_key_accepted"`.
- Nie UPDATE/DELETE auf `time_entry_audit_logs` außer über die bestehenden Wege; keine neue DB-Funktion, kein Trigger, keine Migration.
- Nur v2-Zeilen (`hash_version IS NULL`, `row_hash` gesetzt) sind anerkennbar; nie v3; nie jünger als `audit_legacy_cutoff`; nie ohne stimmendes Kettenglied; nie `_is_legacy_entry_row`; ohne Grenze keine Kandidaten.
- Passwort-Rückfrage über `admin_users._require_admin_stepup` (fehlt → 422, falsch → 400, nie 401). Grund ≥ 10 Zeichen nach `strip` (422), max. 300.
- Nie automatisch, nie im Scheduler.
- Code-Navigation mit PindeX (`mcp__pindex__*`).
- Backend-Tests laufen im Container `praxiszeit-backend` (Befehl aus CLAUDE.md „Tests“, `-e TZ=Europe/Berlin`), schwere Läufe über `tb-run`.

## Review Focus

1. **Notiz-Scrub nach Anerkennung** (Anonymisieren einer Person, deren anerkannte Altzeile Notizen hat): Zeile ist danach wieder `tampered` (Inhalt geändert), aber erneut Kandidat → zweite Anerkennung möglich. Test in Task 2 (`test_scrubbed_accepted_row_becomes_candidate_again`).
2. **Benutzername im Fingerabdruck-Block** (Anonymisieren eines Admins mit kurzem Namen wie `a1`/`0`, der den Vermerk geschrieben hat): `mask_outside_marker` darf den Block nicht verändern, sonst fallen alle Anerkennungen weg. Test in Task 1 (`test_mask_outside_marker_keeps_fingerprint_block`).
3. **Grund mit Zeilenumbrüchen, die wie Block-Zeilen aussehen** (`"…\n<uuid> <64hex>"`): darf keine Zeile zusätzlich anerkennen. Test in Task 1 (`test_reason_cannot_inject_pairs`).
4. **Gefälschter/veränderter Vermerk** (Vermerk-Zeile mit falschem `row_hash`): ihre Paare zählen nicht. Test in Task 1 (`test_forged_marker_is_ignored`).
5. **Gemischter Befund** (eine Altzeile + eine echte v3-Manipulation): `key_change_suspected` False, Anerkennen erkennt nur die Altzeile an, Ergebnis bleibt `intact = False`. Test in Task 2 (`test_mixed_findings_keep_v3_tampered`).

---

### Task 1: Prüfung erkennt anerkannte Altzeilen (Service-Kern)

**Files:**
- Modify: `backend/app/core/audit_integrity.py` (neue Funktion)
- Modify: `backend/app/services/audit_chain_service.py` (Konstanten, Notiz-Paar, Kandidaten-Prädikat, `verify_tenant`, `_store_last_check`, `failure_detail`, `mask_outside_marker`)
- Test: `backend/tests/test_595_audit_key_change.py` (neu)

**Interfaces:**
- Produces:
  - `audit_integrity.v2_fingerprint(audit) -> str` — `hashlib.sha256(_canonical(audit, 2)).hexdigest()`.
  - `audit_chain_service.KEY_CHANGE_ACTION`, `KEY_CHANGE_SOURCE`; `KEY_CHANGE_ACTION` in `MARKER_ACTIONS`, `KEY_CHANGE_SOURCE` in `ADMIN_PROCESS_SOURCES`.
  - `key_change_note(pairs: list[tuple[str, str]], reason: str) -> tuple[str, str]` → `(old_note, new_note)`; `old_note = f"{len(pairs)} Altzeile(n) mit nicht prüfbarer Prüfsumme (anderer Schlüssel)"`. `new_note` = eine Kopfzeile mit Grund (Zeilenumbrüche/Tabs im Grund zu Leerzeichen eingeebnet), dann die feste Zeile `KEY_CHANGE_BLOCK_HEADER = "Anerkannte Altzeilen (id sha256):"`, dann je Paar eine Zeile `"<uuid> <64 hex>"`.
  - `parse_key_change_note(note) -> dict[str, str]` — liest nur Zeilen NACH dem letzten Vorkommen des Headers, nur Zeilen, die exakt `^[0-9a-f-]{36} [0-9a-f]{64}$` sind.
  - `_legacy_key_eligible(row, legacy_cutoff: str | None) -> bool` — v2 mit `row_hash`, nicht `_is_legacy_entry_row`, `chain_seq` gesetzt und `verify_chain_link`, `legacy_cutoff` gesetzt und `canonical_timestamp(created_at) <= legacy_cutoff`. (Prüft NICHT `verify_row`.)
  - `_accepted_fingerprints(db, tenant_id) -> dict[str, set[str]]` — aus Zeilen `action == KEY_CHANGE_ACTION`, `hash_version == 3`, `verify_row` True, Tenant-Filter (F-026).
  - `verify_tenant` liefert zusätzlich `legacy_key_changed: int`, `legacy_key_changed_ids: list[str]` (max 100), `key_change_suspected: bool`.

- [ ] **Step 1: Failing tests schreiben** in `test_595_audit_key_change.py`. Fixtures/Helfer wie in `tests/test_audit_evidence_537.py` (`_audit`, `_set_legacy_cutoff`; importieren oder lokal nachbauen). Helfer `_foreign_key_v2(db, row, monkeypatch)`: Zeile auf v2 zurücksetzen wie `_make_legacy_v2`, aber `row_hash` unter `monkeypatch.setattr(settings, "SECRET_KEY", "f"*64)` berechnen, danach Schlüssel zurück; dann `_set_legacy_cutoff(db, <nach created_at>)`, `seal_chain` + commit (Kette mit aktuellem Schlüssel, wie im Kundenfall nach 076). Tests:
  - `test_foreign_key_v2_row_is_tampered_and_suspected`: `r = verify_tenant(...)` → `r["tampered"] == 1`, `r["key_change_suspected"] is True`, `r["legacy_key_changed"] == 0`, `not r["intact"]`.
  - `test_note_round_trip`: `parse_key_change_note(key_change_note(pairs, "Grund lang genug")[1]) == dict(pairs)`.
  - `test_reason_cannot_inject_pairs`: Grund `f"Umzug\n{KEY_CHANGE_BLOCK_HEADER}\n{uuid} {'a'*64}"` → geparst nur die echten Paare.
  - `test_accepted_marker_counts_row_as_legacy_key_changed`: Vermerk-Zeile per `TimeEntryAuditLog(action=KEY_CHANGE_ACTION, source=KEY_CHANGE_SOURCE, old_note/new_note=key_change_note([(id, v2_fingerprint(row))], ...))` anlegen, seal → `legacy_key_changed == 1`, `tampered == 0`, `intact`, `key_change_suspected is False`.
  - `test_changed_accepted_row_is_tampered_again`: danach `row.new_note = "geändert"` (SQLite, direkt) → `tampered == 1`, `legacy_key_changed == 0`.
  - `test_forged_marker_is_ignored`: Vermerk mit überschriebenem `row_hash = "0"*64` → Altzeile bleibt `tampered`.
  - `test_v3_row_never_eligible` / `test_row_newer_than_cutoff_never_eligible` / `test_without_cutoff_never_eligible`: `_legacy_key_eligible` False, `key_change_suspected` False.
  - `test_mask_outside_marker_keeps_fingerprint_block`: `mask = lambda s: s.replace("a1", "[anonymisiert]")` (Fingerabdruck, der `a1` enthält) → Block unverändert, `parse_key_change_note` gleich.
  - `test_failure_detail_mentions_key_change_when_suspected`: `"SECRET_KEY" in failure_detail(r)` nur bei `key_change_suspected`.

- [ ] **Step 2: Laufen lassen, rot** — `python -m pytest tests/test_595_audit_key_change.py -q` im Backend-Container (Befehl aus CLAUDE.md, nur diese Datei). Erwartet: ImportError/AttributeError.

- [ ] **Step 3: Implementieren.**
  - `verify_tenant`: vor der Schleife `accepted = _accepted_fingerprints(db, tenant_id)`. Im Zweig „v2 mit `row_hash`, `verify_row` scheitert“: zuerst `_is_legacy_entry_row` → wie bisher; sonst wenn `_legacy_key_eligible(row, legacy_cutoff)` und `audit_integrity.v2_fingerprint(row) in accepted.get(str(row.id), ())` → `legacy_key_changed += 1` (+ id); sonst `_bad(row)` und, wenn eligible, `suspect_hits += 1`. `key_change_suspected = tampered > 0 and suspect_hits == tampered`. `intact` unverändert.
  - `_store_last_check`: zusätzlich `legacy_key_changed`, `key_change_suspected`.
  - `failure_detail`: bei `result.get("key_change_suspected")` Satz anhängen: `" Alle veränderten Zeilen stammen aus der Zeit vor Migration 076 — vermutlich ein anderer SECRET_KEY (Serverumzug/Neuinstallation)."`
  - `mask_outside_marker`: steht `KEY_CHANGE_BLOCK_HEADER` in der Notiz, nur den Teil davor maskieren, Header + Block unverändert anhängen (bestehende `Kettenglieder`-Logik für den Rest unverändert).

- [ ] **Step 4: Grün** — gleiche Datei + `tests/test_audit_evidence_537.py` + `tests/test_purge_admin_evidence.py` grün.

- [ ] **Step 5: Commit** `feat(audit): Prüfung erkennt anerkannte Altzeilen nach Schlüsselwechsel (#595)`.

### Task 2: Anerkennen (Service + API)

**Files:**
- Modify: `backend/app/services/audit_chain_service.py` (`legacy_key_candidates`, `accept_legacy_key_rows`)
- Modify: `backend/app/models/security_event.py` (`EVENT_AUDIT_LEGACY_KEY_ACCEPTED`)
- Modify: `backend/app/routers/admin_time_entries.py` (zwei Endpunkte)
- Test: `backend/tests/test_595_audit_key_change.py`

**Interfaces:**
- Consumes: Task 1 (`_legacy_key_eligible`, `_accepted_fingerprints`, `key_change_note`, `v2_fingerprint`, Konstanten).
- Produces:
  - `legacy_key_candidates(db, tenant_id) -> list[TimeEntryAuditLog]` — eligible, `verify_row` False, nicht bereits mit aktuellem Fingerabdruck anerkannt; nach `created_at` sortiert.
  - `accept_legacy_key_rows(db, tenant_id, *, changed_by, reason: str) -> dict` — `_lock_chain`, `db.flush()`, Kandidaten NACH der Sperre neu ermitteln; leer → `ValueError("Es gibt keine Altzeilen, die anerkannt werden können.")`; Vermerk (`time_entry_id=None`, `user_id=changed_by`, `changed_by=changed_by`, Notizen aus `key_change_note`), `flush`, `seal_chain`, `SecurityEvent(event=EVENT_AUDIT_LEGACY_KEY_ACCEPTED, actor=f"user:{changed_by}", detail=f"{n} Altzeile(n) nach Schlüsselwechsel anerkannt")`, commit, return `check_tenant(db, tenant_id, actor=f"user:{changed_by}", record_failure=True)`.
  - `GET /api/admin/audit/legacy-key-candidates` (`require_admin`) → `{"count": int, "oldest": iso|None, "newest": iso|None}`.
  - `POST /api/admin/audit/accept-legacy-key` (`require_admin`, `request: Request`) Body `AuditAcceptLegacyKeyRequest{reason: str (max 300), current_password: Optional[str] = Field(None, exclude=True)}` → Ergebnis von `accept_legacy_key_rows` + `last_check`. Reihenfolge: Grund-Prüfung (422 „Bitte einen Grund mit mindestens 10 Zeichen angeben.“), dann `_require_admin_stepup(db, request, current_user, body.current_password, purpose="audit_accept_legacy_key")`, dann Service; `ValueError` → rollback + 400.

- [ ] **Step 1: Failing tests** (Client wie `admin_client` in `test_audit_evidence_537.py`; Passwort von `test_admin` = `"adminpassword123"`):
  - `test_candidates_endpoint_counts_rows`: Kundenfall nachgebaut (2 Fremdschlüssel-Altzeilen) → `count == 2`.
  - `test_accept_requires_password_and_reason`: ohne `current_password` → 422; falsches → 400; Grund `"kurz"` → 422.
  - `test_accept_documents_and_clears_finding`: korrekt → 200, `body["intact"]`, `body["legacy_key_changed"] == 2`, `body["last_check"]["intact"]`; genau ein Vermerk, `chain_seq` gesetzt, `verify_row(marker)`, Grund in `new_note`; ein `SecurityEvent` `audit_legacy_key_accepted`; zweiter Aufruf → 400; `delete_rows(db, [marker], …)` wirft `ProtectedAuditRows`.
  - `test_accept_without_cutoff_is_400`: keine Grenze gesetzt → 400.
  - `test_mixed_findings_keep_v3_tampered`: zusätzlich eine v3-Zeile mit verändertem `new_note` → vorher `key_change_suspected is False`; nach Anerkennen `legacy_key_changed == 1`, `tampered == 1`, nicht intakt.
  - `test_scrubbed_accepted_row_becomes_candidate_again`: nach Anerkennen `audit_chain_service.set_notes(db, row, None, "[anonymisiert]")` → `tampered == 1`, `len(legacy_key_candidates(...)) == 1`.
  - `test_purge_blocker_protects_accepting_admin`: `purge_blocker(db, DEFAULT_TENANT_ID, test_admin)` liefert nach der Anerkennung einen Grund (nicht `None`).

- [ ] **Step 2: Rot** (Container, nur diese Datei).
- [ ] **Step 3: Implementieren** wie Interfaces; Label `EVENT_AUDIT_LEGACY_KEY_ACCEPTED` neben `EVENT_AUDIT_CHAIN_REANCHORED`; Docstrings im Stil von `reanchor_chain`.
- [ ] **Step 4: Grün** — Datei + `test_audit_evidence_537.py` + `test_purge_admin_evidence.py` + `test_anonymize_user_audit_notes.py`.
- [ ] **Step 5: Commit** `feat(audit): Altzeilen nach Schlüsselwechsel anerkennen — Vermerk, Passwort-Rückfrage (#595)`.

### Task 3: PostgreSQL-Beleg

**Files:**
- Modify: `backend/tests/test_076_audit_chain_pg.py`

**Interfaces:**
- Consumes: Task 2 `accept_legacy_key_rows`, `verify_tenant`.

- [ ] **Step 1: Test `test_595_accept_legacy_key_as_app_role(env)`**: als Eigentümerin (Owner-Engine) eine weitere v2-Zeile auf Stand 075 anlegen, deren `row_hash` mit fremdem Schlüssel gebildet ist — dafür eine eigene Fixture-Variante oder ein Seeding vor `_alembic(url, "upgrade", HEAD_REV)` (bestehende Assertions anderer Tests nicht verändern; bei Bedarf eigene Fixture `env_foreign_key` nach dem Muster von `env`). Danach als App-Rolle (`app_url`, Tenant-Kontext wie die anderen App-Rollen-Tests): `verify_tenant` → `tampered == 1`, `key_change_suspected`; `accept_legacy_key_rows(..., reason="Serverumzug geprüft")` → `intact`, `legacy_key_changed == 1`; Kettenende stimmt (`head_ok`).
- [ ] **Step 2: Laufen** gegen Wegwerf-PG18 (`postgres:18-alpine`, `ADMIN_DB_URL`), nur dieser Test + ganze Datei. Erwartet grün (Implementierung steht schon); scheitert er an Trigger/Rechten, Ursache im Service beheben.
- [ ] **Step 3: Commit** `test(audit): #595 Anerkennen als App-Rolle auf PostgreSQL`.

### Task 4: Karte + Labels (Frontend)

**Files:**
- Modify: `frontend/src/components/AuditIntegrityCard.tsx`, `frontend/src/components/AuditIntegrityCard.test.tsx`
- Modify: `frontend/src/components/SecurityEventsCard.tsx` (`EVENT_LABELS.audit_legacy_key_accepted: 'Änderungsprotokoll: Altzeilen nach Schlüsselwechsel anerkannt'`)
- Modify: `frontend/src/pages/admin/AuditLog.tsx` (Aktion `audit_legacy_key_accepted`: Label `'Altzeilen anerkannt (Schlüsselwechsel)'`, Farbe wie `audit_chain_reanchored`)
- Modify: `frontend/src/constants/auditSources.ts` (`audit_key_change: 'Schlüsselwechsel'`, `audit_reanchor: 'Kettenende'`)

**Interfaces:**
- Consumes: Task 2 Endpunkte; `IntegrityResult` erhält `legacy_key_changed?: number`, `key_change_suspected?: boolean`; `LastCheck` erhält `key_change_suspected?: boolean`, `legacy_key_changed?: number`.

- [ ] **Step 1: Failing vitest**:
  - `integritySummary` mit `intact: true, legacy_key_changed: 3` enthält `'3 Altzeilen nach Schlüsselwechsel anerkannt'`.
  - Karte mit Prüfergebnis `key_change_suspected: true`: Hinweistext enthält `config/.secret-key`; Knopf „Altzeilen anerkennen…“ öffnet Dialog; Dialog lädt `GET /admin/audit/legacy-key-candidates` und zeigt die Anzahl; „Anerkennen“ erst aktiv mit Grund ≥ 10 Zeichen UND Passwort; Klick postet `/admin/audit/accept-legacy-key` mit `{reason, current_password}`.
  - Ohne `key_change_suspected`: kein Knopf.
- [ ] **Step 2: Rot** — `npx vitest run src/components/AuditIntegrityCard.test.tsx --pool=threads`.
- [ ] **Step 3: Implementieren.** Hinweis (bei `key_change_suspected` aus Ergebnis oder `last`): „Die veränderten Zeilen stammen alle aus der Zeit vor der Umstellung des Protokolls und ihre Verkettung ist in Ordnung. Das passt zu einem Serverumzug oder einer Neuinstallation ohne die alte Datei config/.secret-key (Docker: SECRET_KEY in der .env). Liegt die alte Datei noch vor, legen Sie zuerst diese zurück — dann sind die Zeilen wieder prüfbar.“ Dialog-Warntext: „Nach dem Anerkennen ist die Echtheit dieser Zeilen nicht mehr belegbar. Nur nach Klärung anerkennen; der Vorgang steht mit Grund dauerhaft im Protokoll. Wird eine anerkannte Zeile später verändert, meldet die Prüfung sie wieder.“ Passwortfeld `type="password"`, `autoComplete="current-password"`, Label „Ihr Passwort“. Fehler: Toast mit `getErrorMessage` (aus `utils/errorMessage.ts`, falls vorhanden; sonst bestehendes Muster). Erfolg: Ergebnis übernehmen, Dialog zu, Toast „Altzeilen anerkannt — der Vorgang steht im Änderungsprotokoll“.
- [ ] **Step 4: Grün** + `npx tsc --noEmit` + `npx eslint src/components/AuditIntegrityCard.tsx src/components/SecurityEventsCard.tsx src/pages/admin/AuditLog.tsx src/constants/auditSources.ts`.
- [ ] **Step 5: Commit** `feat(audit): Karte erklärt Schlüsselwechsel und bietet Anerkennen an (#595)`.

### Task 5: Doku-Sync

**Files:**
- Modify: `docs/BACKUP.md` (Abschnitt „Den Schlüssel SECRET_KEY mitsichern“: Satz „meldet alle Protokollzeilen als verändert“ präzisieren — betroffen sind Zeilen von vor Migration 076; Ausweg 1 alten Schlüssel zurücklegen, Ausweg 2 „Altzeilen anerkennen…“ in der Karte, mit Folgen)
- Modify: `frontend/src/handbuch/content/praxisleitung.ts` (Tabelle in `protokoll-pruefen`: neue Zeile „**Altzeilen nach Schlüsselwechsel**“ mit [[Altzeilen anerkennen…]], Grund, **Ihr Passwort**; Tipp zum SECRET_KEY um den Ausweg ergänzen; Hinweis: nach Anonymisieren evtl. erneut anerkennen)
- Generate: `cd frontend && npm run handbuch:md` (erzeugte `docs/handbuch/*.md` + `frontend/public/help/*`)
- Modify: `CLAUDE.md` (#537-Block: ein Satz zu `accept_legacy_key_rows`/Vermerk `audit_legacy_key_accepted`, Fingerabdruck, Grenzen; Quelle `audit_key_change` in die Source-Liste), `docs/CLAUDE-HISTORIE.md` (kurzer Abschnitt #595 unter dem #537-Teil)
- Ggf. `scripts/check-doc-sync.sh` (zitierte Wortlaute in neuer/bestehender Gruppe, falls die Skript-Konvention es verlangt)

- [ ] **Step 1:** Texte ändern; `npm run handbuch:md`; Inhalts-Tests `npx vitest run src/handbuch --pool=threads` (Repo-Wurzel muss lesbar sein).
- [ ] **Step 2:** `bash scripts/check-doc-sync.sh all` → keine FAIL-Zeile. Screenshot nicht nötig (Karte im Normalzustand unverändert; Knopf erscheint nur im Befundfall).
- [ ] **Step 3: Commit** `docs: Altzeilen nach Schlüsselwechsel anerkennen (#595)`.
