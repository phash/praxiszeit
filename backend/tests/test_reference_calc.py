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
    wird übersprungen, Commits ohne fsync, PostgreSQL-UUID-Spalten speichern als Text (sonst NUMERIC-Affinität: die
    Mandanten-ID …0001 käme als Zahl 1 zurück). Danach Tabellen, Spaltentypen, Uhr und
    Dependency-Overrides wie vorher."""
    import uuid as _uuid
    from fastapi.testclient import TestClient
    from sqlalchemy import CHAR, event
    from sqlalchemy.dialects.postgresql import UUID as PG_UUID
    from sqlalchemy.types import TypeDecorator
    import app.database as DB
    import app.main as M
    from app.services.holiday_service import invalidate_holiday_cache

    if DB.engine.url.get_backend_name() != "sqlite":
        pytest.skip("Referenzrechner-Test läuft gegen SQLite")

    class _Guid(TypeDecorator):
        impl = CHAR(32)
        cache_ok = True

        def __init__(self, as_uuid=True):
            super().__init__()
            self.as_uuid = as_uuid

        def process_bind_param(self, value, dialect):
            if value is None:
                return None
            return (value if isinstance(value, _uuid.UUID) else _uuid.UUID(str(value))).hex

        def process_result_value(self, value, dialect):
            if value is None:
                return None
            u = value if isinstance(value, _uuid.UUID) else _uuid.UUID(str(value))
            return u if self.as_uuid else str(u)

    def _skip_set_local(cursor, statement, parameters, context):
        return True if statement.lstrip().upper().startswith("SET LOCAL") else None

    def _fast_sqlite(dbapi_conn, _record):
        # Wegwerf-Datenbank: ohne fsync je Commit (halbiert die Laufzeit)
        dbapi_conn.execute("PRAGMA synchronous=OFF")
        dbapi_conn.execute("PRAGMA journal_mode=MEMORY")

    swapped = []
    for table in DB.Base.metadata.tables.values():
        for col in table.columns:
            if isinstance(col.type, PG_UUID):
                swapped.append((col, col.type))
                col.type = _Guid(as_uuid=getattr(col.type, "as_uuid", True))
    overrides = dict(M.app.dependency_overrides)
    M.app.dependency_overrides.clear()
    event.listen(DB.engine, "do_execute", _skip_set_local)
    event.listen(DB.engine, "connect", _fast_sqlite)
    DB.engine.dispose()
    mp = pytest.MonkeyPatch()
    try:
        _freeze_clock(mp)
        invalidate_holiday_cache()
        DB.Base.metadata.drop_all(DB.engine)
        DB.Base.metadata.create_all(DB.engine)
        with TestClient(M.app) as client:
            _add_data_years(client)
            yield M.app, client
    finally:
        DB.Base.metadata.drop_all(DB.engine)
        DB.engine.dispose()
        event.remove(DB.engine, "do_execute", _skip_set_local)
        event.remove(DB.engine, "connect", _fast_sqlite)
        for col, typ in swapped:
            col.type = typ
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
              "carry_down", "closing", "closing_delete", "first_later", "last_set", "last_cross", "closed_contract"]
BUDGET_FIRST_TOO = {"supp_add", "vac_days", "carry_down", "closing", "last_set"}   # zusätzlich „Budgetänderung zuerst“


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
