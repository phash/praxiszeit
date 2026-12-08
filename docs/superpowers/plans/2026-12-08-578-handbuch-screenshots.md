# Plan #578 — Handbuch-Screenshots

Spec: `docs/superpowers/specs/2026-12-08-578-handbuch-screenshots-design.md`

1. Seed `create_aushilfe` + `aushilfe_dates` (Test zuerst: `test_handbuch_seed_pg.py`, pure Datumstest
   + Seedfall; bestehende Zähltests um die Aushilfe ergänzen).
2. Shot-Definitionen + Aufgaben in `praxisleitung.ts`/`mitarbeitende.ts`; `content.test.ts` grün.
3. `run.sh all`, `capture.ts --only …`, Kontaktseite/Einzelbilder ansehen, nachbessern.
4. `npm run handbuch:md`, check-doc-sync (mit pzweb-Kopie), CHANGELOG.
5. pzweb: `broschuere-pdf.mjs` — Hängen reproduzieren, beheben, PR.
