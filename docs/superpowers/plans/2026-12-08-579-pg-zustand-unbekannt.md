# Plan #579 — Wachhund meldet „Zustand nicht feststellbar“ erst nach Wiederholung

Spec: `docs/superpowers/specs/2026-12-08-579-pg-zustand-unbekannt-design.md`

1. Test zuerst (`backend/tests/test_native_pg_port.py`): ein bzw. zwei „unknown“ in Folge → kein
   WARNING; drittes → WARNING mit „3 von 3“; „own“ dazwischen setzt die Serie zurück; nach
   gemeldeter Serie INFO „wieder feststellbar“; weiterhin kein Neustart/Exit.
2. `praxiszeit-server.py`: `WATCHDOG_UNKNOWN_LIMIT`, `_watchdog_unknown_streak`, Logik in
   `_watchdog_check_pg`.
3. Doku: `docs/NATIVE-BETRIEB.md` (Wachhund/Port-Abschnitt), CHANGELOG „Unreleased“.
4. Native Tests (`test_native_pg_port.py`, `test_native_log_audit.py`) grün, Review.
