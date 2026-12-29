"""Unabhängiger Referenzrechner gegen die App (Soll, Ist, Saldo, Konto, Urlaub, Betriebsferien).

``refcalc/refcalc.py`` ist allein aus der Fachbeschreibung geschrieben (docs/BERECHNUNGEN.md,
docs/GLOSSAR.md, Rechenbeispiele des Handbuchs), nicht aus dem Code der App. Drei Teile:

1. ``test_doc_examples``: die festen Rechenbeispiele der Doku gegen den Referenzrechner (< 1 s).
   Fällt einer, widerspricht sich die Doku oder der Referenzrechner wurde nach einer Doku-Änderung
   nicht nachgezogen.
2. ``test_random_scenarios_match_reference``: kleiner Zufallslauf mit festem Seed über die echte API
   (FastAPI-TestClient im Prozess, eigene SQLite-Datenbank): zwei Personen mit Verträgen,
   Einträgen, Abwesenheiten, Betriebsferien, Feiertagen, Budgetänderungen und Jahresabschluss;
   verglichen werden alle Flächen.
3. ``test_budget_resplit_orders_match_reference``: Neuaufteilung der Betriebsferien (#314) nach jedem
   Budget-Schreibweg, in mehreren Reihenfolgen.

„Heute“ ist für App und Referenz fest ``driver.NOW`` (Teile 2 und 3 nutzen feste Jahre 2024–2027).
Abweichungen mit bekannter, dokumentierter Variante (Zählerschlüssel mit „~“) lassen den Test nicht
scheitern.

**Regeländerung:** scheitert der Test nach einer bewussten Änderung einer Rechenregel, zuerst die Doku
(BERECHNUNGEN/GLOSSAR) und danach ``refcalc.py`` an die Doku anpassen — nie die Referenz an die App.
"""
import os
import sys
import types

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "refcalc"))

import doc_cases as DOCS  # noqa: E402
import driver as D  # noqa: E402

SEED = 20261224

@pytest.mark.parametrize("name", sorted(n for n in dir(DOCS) if n.startswith("test_")))
def test_doc_examples(name):
    getattr(DOCS, name)()


def _freeze_clock(mp):
    """Uhr der App auf ``driver.NOW`` (Europe/Berlin): ``timezone_service.now_local`` und jede
    Modulkopie davon (``from … import now_local``); ``today_local`` liest ``now_local`` zur Laufzeit."""
    from datetime import datetime
    from app.services import timezone_service as tz
    original = tz.now_local
    frozen = datetime.combine(D.NOW.date(), D.NOW.time(), tzinfo=tz.LOCAL_TZ)

    def fake_now():
        return frozen

    mp.setattr(tz, "now_local", fake_now)
    for name, mod in list(sys.modules.items()):
        if not name.startswith("app.") or mod is None:
            continue
        for attr, val in list(vars(mod).items()):
            if val is original:
                mp.setattr(mod, attr, fake_now)


@pytest.fixture(scope="module")
def ref_app():
    """App mit eigener SQLite-Datenbank (Engine der App), Bootstrap über den echten Lifespan.

    SQLite-Anpassungen nur für die Dauer des Moduls: ``SET LOCAL app.*`` (RLS-Kontext, nur PostgreSQL)
    wird übersprungen, Commits ohne fsync, die Login-Grenze (slowapi, prozessweit) ist aus — das Modul
    meldet sich weit öfter als 5-mal je Minute an. Danach Tabellen, Uhr, Login-Grenze und
    Dependency-Overrides wie vorher.

    R5-F-01: KEIN Tausch der Spaltentypen (früher PostgreSQL-UUID → eigener 32-Hex-Typ). SQLAlchemy
    merkt sich beim ersten Gebrauch die Bindeparameter mit dem damaligen Spaltentyp
    (``Mapper._get_clause``, Lazy-Loader) — je nach Reihenfolge fanden danach dieser Test oder die
    folgenden Testdateien ihre Zeilen nicht mehr. ``conftest.py`` speichert PostgreSQL-UUIDs auf SQLite
    ohnehin prozessweit als 36-Zeichen-Text (keine NUMERIC-Wandlung)."""
    from fastapi.testclient import TestClient
    from sqlalchemy import event, inspect
    import app.database as DB
    import app.main as M
    from datetime import datetime, timezone
    from app.core.limiter import limiter
    from app.models import User
    from app.services.holiday_service import invalidate_holiday_cache

    if DB.engine.url.get_backend_name() != "sqlite":
        pytest.skip("Referenzrechner-Test läuft gegen SQLite")

    def _skip_set_local(cursor, statement, parameters, context):
        return True if statement.lstrip().upper().startswith("SET LOCAL") else None

    def _fast_sqlite(dbapi_conn, _record):
        # Wegwerf-Datenbank: ohne fsync je Commit (halbiert die Laufzeit)
        dbapi_conn.execute("PRAGMA synchronous=OFF")
        dbapi_conn.execute("PRAGMA journal_mode=MEMORY")

    had_tables = bool(inspect(DB.engine).get_table_names())
    overrides = dict(M.app.dependency_overrides)
    M.app.dependency_overrides.clear()
    def _created_now(_mapper, _connection, user):
        # #627: das Anlegedatum entscheidet mit, ob ein Jahr vollständig erfasst ist — sonst echte Uhr.
        user.created_at = datetime.combine(D.NOW.date(), D.NOW.time(), tzinfo=timezone.utc)

    event.listen(DB.engine, "do_execute", _skip_set_local)
    event.listen(DB.engine, "connect", _fast_sqlite)
    event.listen(User, "before_insert", _created_now)
    DB.engine.dispose()
    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(limiter, "enabled", False)  # R5-E1-03: nur für die Moduldauer
        _freeze_clock(mp)
        invalidate_holiday_cache()
        DB.Base.metadata.drop_all(DB.engine)
        DB.Base.metadata.create_all(DB.engine)
        with TestClient(M.app) as client:
            _add_data_years(client)
            yield M.app, client
    finally:
        DB.Base.metadata.drop_all(DB.engine)
        if had_tables:  # vorher angelegte (leere) Tabellen der App-Datenbank wiederherstellen
            DB.Base.metadata.create_all(DB.engine)
        DB.engine.dispose()
        event.remove(DB.engine, "do_execute", _skip_set_local)
        event.remove(DB.engine, "connect", _fast_sqlite)
        event.remove(User, "before_insert", _created_now)
        mp.undo()
        invalidate_holiday_cache()
        M.app.dependency_overrides.clear()
        M.app.dependency_overrides.update(overrides)


def _add_data_years(client):
    """Datenjahre 2024–2027 herstellen (die Feiertage entstehen für alle Jahre mit Daten, sobald der
    Treiber das Bundesland speichert); die Hilfsperson ist ausgeschieden und ausgeblendet."""
    from testclient_api import TestClientApi
    api = TestClientApi(client, *_admin_login())
    u = api.post("/admin/users", {"username": "refcalc-datenjahr", "first_name": "Hilde", "last_name": "Jahr",
                                  "password": D.PW, "role": "employee", "first_work_day": "2024-01-01",
                                  "weekly_hours": 0, "work_days_per_week": 5, "vacation_days": 0})["user"]
    api.delete(f"/admin/users/{u['id']}")
    api.post(f"/admin/users/{u['id']}/toggle-hidden")


def _admin_login():
    from app.config import settings
    return settings.ADMIN_USERNAME, settings.ADMIN_PASSWORD


def _apis(app, client):
    from fastapi.testclient import TestClient
    from testclient_api import TestClientApi
    api = TestClientApi(client, *_admin_login())
    return api, (lambda un, pw: TestClientApi(TestClient(app), un, pw))


def test_random_scenarios_match_reference(ref_app, tmp_path):
    app, client = ref_app
    api, user_api = _apis(app, client)
    args = types.SimpleNamespace(seed=SEED, tag="repo", persons=2, budget_share=1.0, closing_delete_share=0.0,
                                 dash_share=0.34, journal_share=0.34, closing_share=1.0, state_change_share=0.0,
                                 years=(2026,), mix_share=1.0, custom_holiday_share=1.0, focus=None,
                                 partial_share=1.0, supp_share=1.0, hol_closure_share=1.0, edge_share=0.5)
    run = D.Run(args, api=api, user_api=user_api, out=str(tmp_path))
    run.run_batch(0, "Bayern")
    unexplained = {k: v for k, v in run.mism.items() if "~" not in k}
    assert run.stats["compared"] > 2000, dict(run.stats)
    assert not unexplained, (unexplained, {k: v for k, v in run.mism_examples.items() if "~" not in k})


BUDGET_OPS = ["supp_add", "supp_change", "supp_remove", "vac_days", "vac_days_prev", "vac_days_delete", "carry",
              "taken", "taken_remove",
              "carry_down", "closing", "closing_delete", "first_later", "last_set", "last_cross", "closed_contract"]
BUDGET_FIRST_TOO = {"supp_add", "vac_days", "carry_down", "closing", "last_set", "taken"}   # zusätzlich „Budgetänderung zuerst“


def test_budget_resplit_orders_match_reference(ref_app, tmp_path):
    """Jede Budgetänderung teilt die Betriebsferien neu auf, unabhängig von der Reihenfolge."""
    import budget_orders as B
    app, client = ref_app
    api, user_api = _apis(app, client)
    B.RESULTS.clear()
    B.TAG = "bo"
    args = types.SimpleNamespace(seed=0, tag="budget", persons=0, dash_share=0, journal_share=0,
                                 closing_share=0, mix_share=0)
    run = D.Run(args, api=api, user_api=user_api, out=str(tmp_path))
    run.batch = 41
    run.setup_tenant(B.base_cfg("Bayern", flag314=True))
    first = ("budget", "closure", "private")
    for op in BUDGET_OPS:
        for order in (("closure", "private", "budget"),) + ((first,) if op in BUDGET_FIRST_TOO else ()):
            B.scenario(run, op, order, True, full=False)
    bad = [r for r in B.RESULTS if not r["ok"]]
    assert len(B.RESULTS) > 120
    assert not bad, bad[:5]
    unexplained = {k: v for k, v in run.mism.items() if "~" not in k}
    assert not unexplained, unexplained
# --- Anhang für backend/tests/test_reference_calc.py (R5-B1): Teil 4–6 -------------------------------------------
# Voraussetzung: refcalc/refcalc.py mit refcalc.py.patch (Basiszeile beim Vorverlegen, Betriebsferien folgen dem
# Fenster, Mindesturlaub-Vorschlag = angezeigt − eingetragen) und refcalc/window_cases.py; refcalc/driver.py mit driver.py.patch (Fenster-Wege über
# Betriebsferien nicht mehr ausgespart, Hinweis-Vergleich nur für gemeinsame Tage).

_R5_API = {}


def _run(app, client, tmp_path, batch, cfg):
    """Eine Anmeldung für alle Teil-4–6-Tests (Login-Rate-Limit 5/min), kein Dashboard je Person (Personen-Logins)."""
    import budget_orders as B
    if "api" not in _R5_API:
        _R5_API["api"] = _apis(app, client)
    api, user_api = _R5_API["api"]
    args = types.SimpleNamespace(seed=0, tag=f"r5-{batch}", persons=0, dash_share=0, journal_share=0,
                                 closing_share=0, mix_share=0)
    run = D.Run(args, api=api, user_api=user_api, out=str(tmp_path))
    run.batch = batch
    run.setup_tenant(B.base_cfg(**cfg))
    return run


def _check(run, minimum):
    import window_cases as W
    bad = [r for r in W.RESULTS if not r["ok"]]
    assert len(W.RESULTS) >= minimum, len(W.RESULTS)
    assert not bad, bad[:5]
    unexplained = {k: v for k, v in run.mism.items() if "~" not in k}
    assert not unexplained, unexplained


@pytest.mark.parametrize("flag", [True, False])
def test_window_change_follows_closures(ref_app, tmp_path, flag):
    """BER §9.1 (R4-B2-01): Ein-/Austritt über Betriebsferien verschieben bucht nach bzw. entfernt — gleich wie bei
    einer Person, die das Fenster schon vorher hatte; abgeschlossenes Jahr bleibt."""
    import window_cases as W
    app, client = ref_app
    W.RESULTS.clear()
    run = _run(app, client, tmp_path, 60 + int(flag), dict(state="Bayern", flag314=flag))
    W.window_closures(run, flag)
    if flag:
        W.window_closed_year(run)
    _check(run, 30 if flag else 25)


@pytest.mark.parametrize("flag", [True, False])
def test_contract_change_books_closure_days_with_new_target(ref_app, tmp_path, flag):
    """BER TZ-E (R-RF-01): Arbeitszeit-Änderung nach den Betriebsferien bucht neu soll-tragende Schließtage —
    gleich wie in umgekehrter Reihenfolge; ebenso beim Löschen der Änderung."""
    import window_cases as W
    app, client = ref_app
    W.RESULTS.clear()
    run = _run(app, client, tmp_path, 62 + int(flag), dict(state="Bayern", flag314=flag))
    W.contract_change_after_closures(run, flag)
    _check(run, 5)


@pytest.mark.parametrize("flag", [True, False])
def test_contract_change_removes_closure_days_without_target(ref_app, tmp_path, flag):
    """BER TZ-E (R-RF-03): verliert ein Schließtag durch die Arbeitszeit-Änderung sein Soll, entfällt die Zeile;
    Überstundenausgleich trägt das neue Tagessoll; andere Abwesenheiten bleiben mit 0 h — unabhängig von der
    Reihenfolge; ebenso beim Löschen der Änderung."""
    import window_cases as W
    app, client = ref_app
    W.RESULTS.clear()
    run = _run(app, client, tmp_path, 64 + int(flag), dict(state="Bayern", flag314=flag))
    W.contract_change_loses_target(run, flag)
    _check(run, 10)


@pytest.mark.parametrize("flag", [True, False])
def test_participation_toggle_follows_closures(ref_app, tmp_path, flag):
    """BER §9.1 (R-RF-02): Teilnahme aus entfernt künftige Schließtage, an bucht alle Schließtage offener Jahre im
    Fenster (auch vergangene) — gleich wie bei einer Person, die von Anfang an teilnahm; abgeschlossenes Jahr bleibt."""
    import window_cases as W
    app, client = ref_app
    W.RESULTS.clear()
    run = _run(app, client, tmp_path, 66 + int(flag), dict(state="Bayern", flag314=flag))
    W.participation_change(run, flag)
    _check(run, 14 if flag else 11)


@pytest.mark.parametrize("flag", [True, False])
def test_delete_carryover_restores_year_without_carry(ref_app, tmp_path, flag):
    """BER §11 (R-RF-04): nach dem Löschen eines manuellen Übertrags rechnet das Jahr wie ohne Übertrag (Urlaub,
    Überstundenkonto ab dem ersten Zeiteintrag, #314-Neuaufteilung)."""
    import window_cases as W
    app, client = ref_app
    W.RESULTS.clear()
    run = _run(app, client, tmp_path, 68 + int(flag), dict(state="Bayern", flag314=flag))
    W.carry_delete(run, flag)
    _check(run, 10)


@pytest.mark.parametrize("counts_as_vacation", [True, False])
def test_fixed_month_free_special_day(ref_app, tmp_path, counts_as_vacation):
    """BER §10.5: beim festen Monats-Soll schreibt der freie 24./31.12. die geplanten Stunden gut wie ein Feiertag."""
    import window_cases as W
    app, client = ref_app
    W.RESULTS.clear()
    free = ("free", 4, counts_as_vacation)
    run = _run(app, client, tmp_path, 72 + int(counts_as_vacation), dict(state="Bayern", dec24=free, dec31=free))
    W.fixed_month_free_special_day(run)
    _check(run, 3)


def test_first_work_day_before_oldest_row(ref_app, tmp_path):
    """BER TZ-E (R4-B1-01): Vorverlegen vor die älteste Verlaufszeile hält den Vertrag fest."""
    import window_cases as W
    app, client = ref_app
    W.RESULTS.clear()
    run = _run(app, client, tmp_path, 70, dict(state="Niedersachsen"))
    W.first_before_oldest_row(run)
    _check(run, 18)


def test_first_work_day_before_oldest_row_contract_of_entry_day(ref_app, tmp_path):
    """R5-B1-01 (Regressionstest, behoben mit bfdeef8e): liegt die älteste Zeile vor dem bisherigen Eintritt (Basiszeile am
    Vortag einer Änderung zum Eintrittstag, oder Eintritt vorher nach hinten verschoben), gilt der Vertrag des
    bisherigen Eintrittstags — nicht der der ältesten Zeile."""
    import window_cases as W
    app, client = ref_app
    W.RESULTS.clear()
    run = _run(app, client, tmp_path, 71, dict(state="Niedersachsen"))
    W.first_before_oldest_row(run, regression=True)
    _check(run, 8)


def test_xls_import_minimal_auto_pause(ref_app, tmp_path):
    """BER §4 (R4-D-02): Automatikpause des XLS-Imports = kleinste zulässige Pause, Vorschau = confirm,
    /confirm übernimmt nie die Pause des Clients."""
    import window_cases as W
    app, client = ref_app
    W.RESULTS.clear()
    run = _run(app, client, tmp_path, 80, dict(state="Sachsen"))
    W.xls_auto_pause(run, client)
    _check(run, 700)
