"""Reihenfolge-Unabhängigkeit der Verwaltungseingaben (Audit 2026-12, Strang reihenfolge).

Grundsatz: Dieselbe Menge von Eingaben ergibt über die echten HTTP-Endpunkte
denselben Endzustand, egal in welcher Reihenfolge die Verwaltung sie eingibt.
Verglichen wird je Person: Soll/Ist je Tag (Fokustage), je Monat (12/2025–03/2027)
und Jahr, Überstundenkonto, Urlaubskonto 2026/2027 (Budget, verbraucht, Rest) und
alle gebuchten Abwesenheiten (Datum, Typ, Stunden, halber Tag, Betriebsferien) —
damit auch die #314-Aufteilung.

Anlass: R3-B2-01, R4-B2-01, R4-B1-01 — dieselbe Fehlerart, mehrfach.

Läufe:
- normale Suite: ``FAST_PAIRS`` (alle bekannten Funde + Paare mit hohem Risiko),
  die Umkehrpaare und ein Zufallslauf.
- ausführlich: ``PZ_ORDER_FULL=1`` → alle verträglichen Paare (``PZ_ORDER_TOGGLES=an|aus``
  beschränkt die #314-Stellung), ausgewählte Dreier, Zufallsfolgen (``PZ_ORDER_SEED``,
  ``PZ_ORDER_RANDOM``); ``PZ_ORDER_SHARD=i/n`` teilt die Fälle auf mehrere Läufe auf;
  ``PZ_ORDER_DAILY=1`` vergleicht zusätzlich Soll/Ist je Fokustag (~2 s mehr je Lauf);
  ``PZ_ORDER_REPORT=<datei>`` schreibt jeden Vergleich als JSON-Zeile.
  Beispiel (Backend-Container wie in CLAUDE.md):
  ``PZ_ORDER_FULL=1 PZ_ORDER_SHARD=0/3 python -m pytest tests/test_order_independence.py -q``

Noch nicht behobene Fehler stehen als ``xfail(strict=True)`` mit Befundnummer in
``KNOWN`` — nach der Korrektur fallen sie als XPASS auf und müssen raus.
Gewollte Abhängigkeiten stehen begründet in ``EXPECTED`` (Fundstelle je Eintrag).
"""
from __future__ import annotations

import itertools
import json
import os
import random
import uuid
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from decimal import Decimal
from typing import Callable, Dict, List, Optional, Tuple

import pytest
from fastapi.testclient import TestClient

from app.database import Base, get_db
from app.middleware.auth import get_current_user, require_admin
from app.models import Absence, PublicHoliday, User
from app.models.system_setting import SystemSetting
from app.models.user import UserRole
from app.services import auth_service, calculation_service as cs, holiday_service
from tests.conftest import DEFAULT_TENANT_ID, TestingSessionLocal, engine
from tests.test_endpoints import test_app
from tests.wh_change_helpers import freeze

FULL = os.environ.get("PZ_ORDER_FULL") == "1"
DAILY = os.environ.get("PZ_ORDER_DAILY") == "1"
TODAY = date(2026, 5, 4)          # Montag; Betriebsferien Aug/Dez liegen in der Zukunft
PW = "Kiefernzapfen-73Q-Order"
RETRO = {"retroactive_reason_type": "einvernehmlich",
         "retroactive_reason_text": "Vertragsänderung laut Vereinbarung (Reihenfolgetest)",
         "wage_risk_confirmed": True}

C1 = ("2026-08-03", "2026-08-14")   # Sommer, wird per Vorgang angelegt
C2 = ("2026-12-21", "2026-12-31")   # Jahresende, Bestand
C2_NEW = ("2026-12-28", "2027-01-08")

MONTHS = [(2025, 12)] + [(2026, m) for m in range(1, 13)] + [(2027, m) for m in (1, 2, 3)]


def _days(a: str, b: str) -> List[date]:
    d, e = date.fromisoformat(a), date.fromisoformat(b)
    out = []
    while d <= e:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


# Fokustage: alle Werktage, an denen ein Vorgang etwas bucht oder verschiebt.
FOCUS_DAYS = sorted(set(
    _days("2026-04-20", "2026-04-24") + _days("2026-06-01", "2026-06-19") + _days(*C1)
    + _days("2026-06-29", "2026-07-03") + _days("2026-08-31", "2026-09-11")
    + _days("2026-09-28", "2026-10-09") + _days("2026-11-02", "2026-11-06")
    + _days("2026-11-30", "2026-12-04") + _days("2026-12-14", "2027-01-08")
    + _days("2027-03-29", "2027-04-02")
))


# ---------------------------------------------------------------------------
# Welt: Mandant, Verwaltung, sechs Personen, Bestand
# ---------------------------------------------------------------------------

@dataclass
class World:
    db: object
    client: TestClient
    admin: User
    ids: Dict[str, str] = field(default_factory=dict)
    log: List[Tuple[str, int, str]] = field(default_factory=list)
    warnings: List[Tuple[str, str]] = field(default_factory=list)

    # -- HTTP -------------------------------------------------------------
    def call(self, op: str, method: str, url: str, json_body=None, as_uid: Optional[str] = None,
             ok=(200, 201, 204)):
        if as_uid is not None:
            self.db.expire_all()
            who = self.db.get(User, uuid.UUID(as_uid))
            test_app.dependency_overrides[get_current_user] = lambda: who
        try:
            try:
                r = self.client.request(method, url, json=json_body)
                code, text = r.status_code, (r.text if r.status_code >= 400 else "")
                body = r.json() if r.content and r.headers.get("content-type", "").startswith(
                    "application/json") else None
            except Exception as exc:  # 500 als Exception des TestClient
                code, text, body = 500, f"{type(exc).__name__}: {exc}", None
        finally:
            if as_uid is not None:
                test_app.dependency_overrides[get_current_user] = lambda: self.admin
        self.log.append((op, code, text[:300]))
        if isinstance(body, dict):
            w = body.get("warning")
            if w:
                self.warnings.append((op, w[:200]))
        return code, body

    def uid(self, key: str) -> str:
        return self.ids[key]

    def rows(self, key: str, start: str, end: str, closure: bool = False) -> List[str]:
        self.db.expire_all()
        q = self.db.query(Absence).filter(
            Absence.tenant_id == DEFAULT_TENANT_ID, Absence.user_id == uuid.UUID(self.uid(key)),
            Absence.date >= date.fromisoformat(start), Absence.date <= date.fromisoformat(end))
        q = q.filter(Absence.closure_id.isnot(None) if closure else Absence.closure_id.is_(None))
        return [str(a.id) for a in q.order_by(Absence.date)]


def _set(db, key: str, value: str) -> None:
    db.merge(SystemSetting(key=key, tenant_id=DEFAULT_TENANT_ID, value=value))
    db.commit()


def _reset_db():
    holiday_service.invalidate_holiday_cache()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def _week_hours(mon, tue, wed, thu, fri) -> dict:
    return dict(use_daily_schedule=True, hours_monday=mon, hours_tuesday=tue, hours_wednesday=wed,
                hours_thursday=thu, hours_friday=fri,
                weekly_hours=mon + tue + wed + thu + fri,
                work_days_per_week=sum(1 for h in (mon, tue, wed, thu, fri) if h))


PERSONAS = {
    # 5-Tage-Woche, Budget knapp genug, dass #314 an den Jahresend-Ferien greift
    "VZ": dict(first_name="Vera", last_name="Vollmer", weekly_hours=40, work_days_per_week=5,
               vacation_days=20, first_work_day="2025-01-01"),
    # Teilzeit mit Tagesplan Mo/Mi/Fr
    "TP": dict(first_name="Tilo", last_name="Teichert", vacation_days=10,
               first_work_day="2025-01-01", **_week_hours(8, 0, 8, 0, 4)),
    # ohne Stundenzählung
    "OZ": dict(first_name="Olga", last_name="Ohlsen", weekly_hours=40, work_days_per_week=5,
               vacation_days=30, track_hours=False, first_work_day="2025-01-01"),
    # Wechsel alle 2 Wochen (Verlaufszeile im Bestand)
    "WE": dict(first_name="Wanda", last_name="Wechsler", weekly_hours=40, work_days_per_week=5,
               vacation_days=25, first_work_day="2025-01-01"),
    # Minijob mit festem Monats-Soll
    "MJ": dict(first_name="Mia", last_name="Minnert", vacation_days=8, first_work_day="2025-01-01",
               milog_working_time_account=True, agreed_monthly_hours=40, use_fixed_monthly_target=True,
               receives_company_closures=False, **_week_hours(5, 0, 0, 5, 0)),
    # Person mit verschiebbarem Beschäftigungsfenster
    "NE": dict(first_name="Nele", last_name="Neubert", weekly_hours=40, work_days_per_week=5,
               vacation_days=30, first_work_day="2026-09-01", last_work_day="2026-12-22"),
    # Eintritt wird vor die älteste Verlaufszeile korrigiert; die Änderung gilt „heute“ schon
    "VE": dict(first_name="Volker", last_name="Vorberg", weekly_hours=30, work_days_per_week=5,
               vacation_days=24, first_work_day="2026-02-02", receives_company_closures=False),
}

ROT_BASE = {"anchor": "2025-01-06", "weeks": [{"hours": [8, 8, 8, 8, 8]}, {"hours": [8, 8, 0, 8, 0]}]}


_FAST_HASH = None
_TEMPLATES: Dict[bool, tuple] = {}


def _attach(db, admin) -> World:
    def _override_db():
        yield db
    test_app.dependency_overrides[get_db] = _override_db
    test_app.dependency_overrides[get_current_user] = lambda: admin
    test_app.dependency_overrides[require_admin] = lambda: admin
    return World(db=db, client=TestClient(test_app), admin=admin)


def build_world(monkeypatch, toggle: bool) -> World:
    """Ausgangswelt je Schalterstellung einmal über die API bauen, danach je Lauf
    per SQLite-Backup wiederherstellen (gleiche IDs, gleiche Zeilen)."""
    global _FAST_HASH
    import sqlite3
    freeze(monkeypatch, TODAY, time(9, 0))
    if _FAST_HASH is None:
        _FAST_HASH = auth_service.hash_password(PW)
    monkeypatch.setattr(auth_service, "hash_password", lambda _p: _FAST_HASH)
    if toggle in _TEMPLATES:
        mem, ids = _TEMPLATES[toggle]
        holiday_service.invalidate_holiday_cache()
        engine.dispose()
        raw = engine.raw_connection()
        try:
            mem.backup(raw.driver_connection)
        finally:
            raw.close()
        db = TestingSessionLocal()
        admin = db.query(User).filter(User.username == "ordadmin").one()
        w = _attach(db, admin)
        w.ids = dict(ids)
        return w
    w = _build_world_api(toggle)
    w.db.commit()
    mem = sqlite3.connect(":memory:", check_same_thread=False)
    raw = engine.raw_connection()
    try:
        raw.driver_connection.backup(mem)
    finally:
        raw.close()
    _TEMPLATES[toggle] = (mem, dict(w.ids))
    return w


def _build_world_api(toggle: bool) -> World:
    _reset_db()
    db = TestingSessionLocal()
    from app.models.tenant import Tenant
    db.add(Tenant(id=DEFAULT_TENANT_ID, name="Default", slug="default", is_active=True, mode="single",
                  seat_limit=50))
    db.commit()
    admin = User(username="ordadmin", email="verwaltung@example.invalid",
                 password_hash=_FAST_HASH, first_name="Ada",
                 last_name="Amtmann", role=UserRole.ADMIN, weekly_hours=40.0, vacation_days=30,
                 work_days_per_week=5, is_active=True, tenant_id=DEFAULT_TENANT_ID,
                 receives_company_closures=False)
    db.add(admin)
    db.commit()
    w = _attach(db, admin)

    _set(db, "holiday_state", "Bayern")
    _set(db, "special_day_dec24_mode", "half_day")
    _set(db, "special_day_dec31_mode", "working_day")
    _set(db, "vacation_approval_required", "true")
    _set(db, "closure_overtime_after_vacation", "true" if toggle else "false")
    for y in (2025, 2026, 2027):
        holiday_service.sync_holidays(db, y, "Bayern", tenant_id=DEFAULT_TENANT_ID)
    db.commit()
    holiday_service.invalidate_holiday_cache()

    for key, spec in PERSONAS.items():
        code, body = w.call("setup", "POST", "/api/admin/users", dict(
            username=f"ord{key.lower()}", password=PW, role="employee", **spec))
        assert code in (200, 201), w.log[-1]
        w.ids[key] = body["user"]["id"]

    # Bestand: Wechsel bei WE, eine löschbare Arbeitszeit-Änderung bei VZ,
    # Privaturlaub VZ (Oktober), genehmigter Antrag TP (November), Jahresend-Ferien.
    code, _ = w.call("setup", "POST", "/api/holidays/", {"date": "2026-06-03", "name": "Praxisjubiläum"})
    assert code in (200, 201), w.log[-1]
    code, _ = w.call("setup", "POST", f"/api/admin/users/{w.uid('WE')}/working-hours-changes", dict(
        effective_from="2025-01-06", rotation=ROT_BASE, vacation_days=25, **RETRO))
    assert code in (200, 201), w.log[-1]
    code, body = w.call("setup", "POST", f"/api/admin/users/{w.uid('VZ')}/working-hours-changes", dict(
        effective_from="2026-03-02", weekly_hours=36, work_days_per_week=5, use_daily_schedule=False,
        vacation_days=20, **RETRO))
    assert code in (200, 201), w.log[-1]
    w.ids["VZ_WHC_BASE"] = body["id"]
    code, _ = w.call("setup", "POST", "/api/absences/", dict(
        user_id=w.uid("VZ"), date="2026-10-05", end_date="2026-10-09", type="vacation", hours=8))
    assert code == 201, w.log[-1]
    code, body = w.call("setup", "POST", "/api/vacation-requests/", dict(
        date="2026-11-02", end_date="2026-11-06", hours=8, absence_type="vacation"), as_uid=w.uid("TP"))
    assert code == 201, w.log[-1]
    vr = body["id"]
    code, _ = w.call("setup", "POST", f"/api/admin/vacation-requests/{vr}/review", {"action": "approve"})
    assert code == 200, w.log[-1]
    w.ids["TP_VR_BASE"] = vr
    code, body = w.call("setup", "POST", "/api/company-closures/", dict(
        name="Jahresende", start_date=C2[0], end_date=C2[1], counts_as_vacation=True))
    assert code == 201, w.log[-1]
    w.ids["C2"] = body["id"]
    w.log.clear()
    w.warnings.clear()
    return w


# ---------------------------------------------------------------------------
# Vorgänge
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Op:
    name: str
    run: Callable[[World], None]
    objects: Tuple[str, ...] = ()      # gleiches Objekt mit anderem Zielwert → nicht vertauschbar
    undo: Optional[Callable[[World], None]] = None
    text: str = ""


def _whc(w: World, op: str, key: str, body: dict):
    code, resp = w.call(op, "POST", f"/api/admin/users/{w.uid(key)}/working-hours-changes", {**body, **RETRO})
    if isinstance(resp, dict) and resp.get("id"):
        w.ids[f"whc:{op}"] = resp["id"]


def _whc_undo(op: str):
    def undo(w: World):
        wid = w.ids.get(f"whc:{op}")
        assert wid, f"{op}: keine Zeile zum Löschen"
        key = OPS_BY_NAME[op].objects[0].split(":")[1]
        w.call(op + "~", "DELETE", f"/api/admin/users/{w.uid(key)}/working-hours-changes/{wid}", RETRO)
    return undo


def _put_user(key: str, **fields):
    def run(w: World, _op=None):
        w.call(_op or "put", "PUT", f"/api/admin/users/{w.uid(key)}", fields)
    return run


def _setting(key: str, value: str):
    def run(w: World, _op=None):
        w.call(_op or "setting", "PUT", f"/api/admin/settings/{key}", {"value": value})
    return run


def _absence(key: str, start: str, end: str, typ: str, **extra):
    def run(w: World, _op=None):
        w.call(_op or "absence", "POST", "/api/absences/", dict(
            user_id=w.uid(key), date=start, end_date=end, type=typ, hours=8, **extra))
    return run


def _delete_rows(key: str, start: str, end: str):
    def run(w: World, _op=None):
        for aid in w.rows(key, start, end):
            w.call(_op or "delete", "DELETE", f"/api/absences/{aid}")
    return run


def _hol_id(w: World, d: str) -> Optional[str]:
    w.db.expire_all()
    h = w.db.query(PublicHoliday).filter(PublicHoliday.tenant_id == DEFAULT_TENANT_ID,
                                         PublicHoliday.date == date.fromisoformat(d)).first()
    return str(h.id) if h else None


def _holiday_add(d: str, name: str):
    def run(w: World, _op=None):
        w.call(_op or "holiday", "POST", "/api/holidays/", {"date": d, "name": name})
    return run


def _holiday_delete(d: str):
    def run(w: World, _op=None):
        hid = _hol_id(w, d)
        if hid is None:
            w.log.append((_op or "holiday-", 404, f"kein Feiertag am {d}"))
            return
        w.call(_op or "holiday-", "DELETE", f"/api/holidays/{hid}")
    return run


def _closure_create(w: World, op: str):
    code, body = w.call(op, "POST", "/api/company-closures/", dict(
        name="Sommerpause", start_date=C1[0], end_date=C1[1], counts_as_vacation=True))
    if isinstance(body, dict) and body.get("id"):
        w.ids["C1"] = body["id"]


def _closure_update(w: World, op: str, dates=C2_NEW):
    w.call(op, "PUT", f"/api/company-closures/{w.uid('C2')}", dict(
        name="Jahresende", start_date=dates[0], end_date=dates[1], counts_as_vacation=True))


def _vr_create(w: World, op: str):
    code, body = w.call(op, "POST", "/api/vacation-requests/", dict(
        date="2026-06-08", end_date="2026-06-12", hours=8, absence_type="vacation"), as_uid=w.uid("TP"))
    if code == 201:
        w.ids["TP_VR"] = body["id"]
        w.call(op, "POST", f"/api/admin/vacation-requests/{body['id']}/review", {"action": "approve"})


def _cr_create(w: World, op: str):
    code, body = w.call(op, "POST", "/api/change-requests/", dict(
        request_type="create", entry_kind="absence", proposed_date="2026-04-22",
        proposed_absence_type="vacation", proposed_absence_hours=8, reason="Urlaubstag nachtragen (Reihenfolgetest)"),
        as_uid=w.uid("WE"))
    if code == 201:
        w.call(op, "POST", f"/api/admin/change-requests/{body['id']}/review", {"action": "approve"})


def _reduced_day(w: World, op: str):
    code, body = w.call(op, "POST", "/api/admin/reduced-days/", dict(
        date="2026-08-07", label="Praxisfest", max_hours="4"))
    if isinstance(body, dict) and body.get("id"):
        w.ids["RD"] = body["id"]


def _year_closing(w: World, op: str):
    w.call(op, "POST", "/api/admin/year-closing/2025")


def _toggle_flip(w: World, op: str):
    cur = w.db.query(SystemSetting).filter(SystemSetting.tenant_id == DEFAULT_TENANT_ID,
                                           SystemSetting.key == "closure_overtime_after_vacation").first()
    new = "false" if (cur and cur.value == "true") else "true"
    w.call(op, "PUT", "/api/admin/settings/closure_overtime_after_vacation", {"value": new})


def _mk(name, fn, objects=(), undo=None, text=""):
    return Op(name=name, run=lambda w, _f=fn, _n=name: _f(w, _n), objects=tuple(objects), undo=undo, text=text)


OPS: List[Op] = [
    # Betriebsferien
    _mk("BF_anlegen", _closure_create, ["closure:C1"],
        undo=lambda w: w.call("BF_anlegen~", "DELETE", f"/api/company-closures/{w.uid('C1')}"),
        text="Betriebsferien 03.–14.08.2026 anlegen"),
    _mk("BF_aendern", _closure_update, ["closure:C2"],
        undo=lambda w: _closure_update(w, "BF_aendern~", C2),
        text="Jahresend-Ferien auf 28.12.2026–08.01.2027 ändern"),
    _mk("BF_loeschen", lambda w, op: w.call(op, "DELETE", f"/api/company-closures/{w.uid('C2')}"),
        ["closure:C2"], text="Jahresend-Ferien löschen"),
    _mk("Teilnahme_aus_TP", _put_user("TP", receives_company_closures=False), ["user:TP:closures"],
        undo=lambda w: _put_user("TP", receives_company_closures=True)(w, "Teilnahme_aus_TP~"),
        text="TP nimmt nicht mehr an Betriebsferien teil"),
    _mk("Teilnahme_an_MJ", _put_user("MJ", receives_company_closures=True), ["user:MJ:closures"],
        undo=lambda w: _put_user("MJ", receives_company_closures=False)(w, "Teilnahme_an_MJ~"),
        text="MJ nimmt an Betriebsferien teil"),
    # Beschäftigungsfenster
    _mk("Eintritt_vor_NE", _put_user("NE", first_work_day="2026-07-01"), ["user:NE:first"],
        undo=lambda w: _put_user("NE", first_work_day="2026-09-01")(w, "Eintritt_vor_NE~"),
        text="Eintritt NE 01.09. → 01.07.2026"),
    _mk("Eintritt_nach_NE", _put_user("NE", first_work_day="2026-10-01"), ["user:NE:first"],
        undo=lambda w: _put_user("NE", first_work_day="2026-09-01")(w, "Eintritt_nach_NE~"),
        text="Eintritt NE 01.09. → 01.10.2026"),
    _mk("Austritt_nach_NE", _put_user("NE", last_work_day="2027-03-31"), ["user:NE:last"],
        undo=lambda w: _put_user("NE", last_work_day="2026-12-22")(w, "Austritt_nach_NE~"),
        text="Austritt NE 22.12.2026 → 31.03.2027"),
    _mk("Austritt_vor_NE", _put_user("NE", last_work_day="2026-11-30"), ["user:NE:last"],
        undo=lambda w: _put_user("NE", last_work_day="2026-12-22")(w, "Austritt_vor_NE~"),
        text="Austritt NE 22.12. → 30.11.2026"),
    # Arbeitszeit-Änderungen (jede Zeile vollständig ausgefüllt)
    _mk("AZ_Tage_VZ", lambda w, op: _whc(w, op, "VZ", dict(
        effective_from="2026-07-01", vacation_days=20, **_week_hours(8, 8, 8, 8, 0))),
        ["whc:VZ"], undo=_whc_undo("AZ_Tage_VZ"), text="VZ ab 01.07.2026 Mo–Do 8 h (Tage)"),
    _mk("AZ_loeschen_VZ", lambda w, op: w.call(
        op, "DELETE", f"/api/admin/users/{w.uid('VZ')}/working-hours-changes/{w.uid('VZ_WHC_BASE')}", RETRO),
        ["whc:VZ:base"], text="VZ: Änderung 36 h ab 02.03.2026 löschen"),
    _mk("AZ_Stunden_NE", lambda w, op: _whc(w, op, "NE", dict(
        effective_from="2026-11-02", weekly_hours=30, work_days_per_week=5, use_daily_schedule=False,
        vacation_days=30)), ["whc:NE"], undo=_whc_undo("AZ_Stunden_NE"), text="NE ab 02.11.2026 30 h"),
    _mk("AZ_Stunden_VE", lambda w, op: _whc(w, op, "VE", dict(
        effective_from="2026-04-01", weekly_hours=40, work_days_per_week=5, use_daily_schedule=False,
        vacation_days=24)), ["whc:VE"], undo=_whc_undo("AZ_Stunden_VE"), text="VE ab 01.04.2026 40 statt 30 h"),
    _mk("Eintritt_vor_VE", _put_user("VE", first_work_day="2025-12-01"), ["user:VE:first"],
        undo=lambda w: _put_user("VE", first_work_day="2026-02-02")(w, "Eintritt_vor_VE~"),
        text="Eintritt VE 02.02.2026 → 01.12.2025 (Korrektur)"),
    _mk("AZ_Bloecke_TP", lambda w, op: _whc(w, op, "TP", dict(
        effective_from="2026-10-05", vacation_days=10, blocks=[
            {"blocks": [{"start": "08:00", "end": "12:00"}], "pause_minutes": 0},
            {"blocks": [{"start": "08:00", "end": "12:00"}], "pause_minutes": 0},
            {"blocks": [{"start": "08:00", "end": "16:30"}], "pause_minutes": 30},
            {"blocks": [], "pause_minutes": 0},
            {"blocks": [{"start": "08:00", "end": "12:00"}], "pause_minutes": 0}])),
        ["whc:TP"], undo=_whc_undo("AZ_Bloecke_TP"), text="TP ab 05.10.2026 Arbeitszeit-Blöcke Mo/Di/Mi/Fr (20 h)"),
    _mk("AZ_Wechsel_WE", lambda w, op: _whc(w, op, "WE", dict(
        effective_from="2026-09-07", vacation_days=25,
        rotation={"anchor": "2026-09-07", "weeks": [{"hours": [8, 8, 8, 8, 8]}, {"hours": [0, 8, 8, 8, 8]}]})),
        ["whc:WE"], undo=_whc_undo("AZ_Wechsel_WE"), text="WE ab 07.09.2026 neuer Wechsel 40/32 h"),
    _mk("Stundenzaehlung_an_OZ", lambda w, op: _whc(w, op, "OZ", dict(
        effective_from="2026-10-01", weekly_hours=40, work_days_per_week=5, use_daily_schedule=False,
        vacation_days=30, track_hours=True)), ["whc:OZ"], undo=_whc_undo("Stundenzaehlung_an_OZ"),
        text="OZ ab 01.10.2026 mit Stundenzählung"),
    _mk("Monatssoll_MJ", lambda w, op: _whc(w, op, "MJ", dict(
        effective_from="2026-07-01", vacation_days=8, milog_working_time_account=True,
        agreed_monthly_hours=50, use_fixed_monthly_target=True, track_hours=True,
        **_week_hours(5, 0, 0, 5, 0))), ["whc:MJ"], undo=_whc_undo("Monatssoll_MJ"),
        text="MJ ab 01.07.2026 festes Monats-Soll 50 h"),
    # Urlaubsbudget
    _mk("Jahresurlaub_TP", lambda w, op: _whc(w, op, "TP", dict(
        effective_from="2026-07-01", vacation_days=14, **_week_hours(8, 0, 8, 0, 4))),
        ["whc:TP:2"], undo=_whc_undo("Jahresurlaub_TP"), text="TP ab 01.07.2026 14 statt 10 Urlaubstage"),
    _mk("Urlaub_ergaenzen_VZ", lambda w, op: w.call(
        op, "PUT", f"/api/admin/users/{w.uid('VZ')}/vacation-supplements/2026", {"days": 3}),
        ["supplement:VZ"], undo=lambda w: w.call(
            "Urlaub_ergaenzen_VZ~", "PUT", f"/api/admin/users/{w.uid('VZ')}/vacation-supplements/2026",
            {"days": 0}), text="VZ 2026 +3 Tage ergänzt"),
    _mk("Uebertrag_VZ", lambda w, op: w.call(
        op, "PUT", f"/api/admin/users/{w.uid('VZ')}/carryovers/2026", {"overtime_hours": 0, "vacation_days": 2}),
        ["carryover:2026"], undo=lambda w: w.call(
            "Uebertrag_VZ~", "PUT", f"/api/admin/users/{w.uid('VZ')}/carryovers/2026",
            {"overtime_hours": 0, "vacation_days": 0}), text="VZ manueller Übertrag 2026 = 2 Tage"),
    _mk("Jahresabschluss_2025", _year_closing, ["carryover:2026"],
        undo=lambda w: w.call("Jahresabschluss_2025~", "DELETE", "/api/admin/year-closing/2025"),
        text="Jahresabschluss 2025"),
    # Feiertage, Sondertage
    _mk("Feiertag_neu_BF", _holiday_add("2026-08-12", "Ortsfest Sommer"), ["holiday:2026-08-12"],
        undo=lambda w: _holiday_delete("2026-08-12")(w, "Feiertag_neu_BF~"),
        text="eigener Feiertag 12.08.2026 (in den Sommerferien)"),
    _mk("Feiertag_neu_Urlaub", _holiday_add("2026-06-02", "Ortsfest Juni"), ["holiday:2026-06-02"],
        undo=lambda w: _holiday_delete("2026-06-02")(w, "Feiertag_neu_Urlaub~"),
        text="eigener Feiertag 02.06.2026 (im Privaturlaub VZ)"),
    _mk("Feiertag_neu_Dez", _holiday_add("2026-12-22", "Ortsfest Winter"), ["holiday:2026-12-22"],
        undo=lambda w: _holiday_delete("2026-12-22")(w, "Feiertag_neu_Dez~"),
        text="eigener Feiertag 22.12.2026 (in den Jahresend-Ferien)"),
    _mk("Feiertag_loeschen", _holiday_delete("2026-06-03"), ["holiday:2026-06-03"],
        text="eigenen Feiertag 03.06.2026 löschen (im Privaturlaub VZ)"),
    _mk("Bundesland_HH", _setting("holiday_state", "Hamburg"), ["state"],
        undo=lambda w: _setting("holiday_state", "Bayern")(w, "Bundesland_HH~"),
        text="Bundesland Bayern → Hamburg"),
    _mk("Verkuerzter_Tag", _reduced_day, ["reduced:2026-08-07"],
        undo=lambda w: w.call("Verkuerzter_Tag~", "DELETE", f"/api/admin/reduced-days/{w.uid('RD')}"),
        text="verkürzter Tag 07.08.2026 (max. 4 h)"),
    _mk("Heiligabend_frei", _setting("special_day_dec24_mode", "free"), ["dec24"],
        undo=lambda w: _setting("special_day_dec24_mode", "half_day")(w, "Heiligabend_frei~"),
        text="24.12. halber Tag → frei"),
    _mk("Silvester_halb", _setting("special_day_dec31_mode", "half_day"), ["dec31"],
        undo=lambda w: _setting("special_day_dec31_mode", "working_day")(w, "Silvester_halb~"),
        text="31.12. Arbeitstag → halber Tag"),
    # Privaturlaub, Krankheit
    _mk("Urlaub_direkt_VZ", _absence("VZ", "2026-06-01", "2026-06-05", "vacation"), ["abs:VZ:06"],
        undo=lambda w: _delete_rows("VZ", "2026-06-01", "2026-06-05")(w, "Urlaub_direkt_VZ~"),
        text="VZ Privaturlaub 01.–05.06.2026 direkt"),
    _mk("Urlaub_Antrag_TP", _vr_create, ["abs:TP:06a"],
        undo=lambda w: w.call("Urlaub_Antrag_TP~", "DELETE", f"/api/admin/vacation-requests/{w.uid('TP_VR')}"),
        text="TP Urlaubsantrag 08.–12.06.2026, genehmigt"),
    _mk("Urlaub_CR_WE", _cr_create, ["abs:WE:04"], text="WE Urlaubstag 22.04.2026 per Änderungsantrag"),
    _mk("Urlaub_direkt_NE", _absence("NE", "2026-12-14", "2026-12-18", "vacation"), ["abs:NE:12"],
        undo=lambda w: _delete_rows("NE", "2026-12-14", "2026-12-18")(w, "Urlaub_direkt_NE~"),
        text="NE Privaturlaub 14.–18.12.2026 direkt"),
    _mk("Storno_direkt_VZ", _delete_rows("VZ", "2026-10-05", "2026-10-09"), ["abs:VZ:10"],
        text="VZ Privaturlaub 05.–09.10.2026 löschen"),
    _mk("Storno_Antrag_TP", lambda w, op: w.call(
        op, "DELETE", f"/api/admin/vacation-requests/{w.uid('TP_VR_BASE')}"), ["abs:TP:11"],
        text="genehmigten TP-Antrag 02.–06.11.2026 stornieren"),
    _mk("Krank_VZ_BF", _absence("VZ", "2026-12-22", "2026-12-22", "sick", refund_vacation=True),
        ["abs:VZ:12-22"], undo=lambda w: _delete_rows("VZ", "2026-12-22", "2026-12-22")(w, "Krank_VZ_BF~"),
        text="VZ krank 22.12.2026 (in den Jahresend-Ferien, Urlaub zurück)"),
    _mk("Krank_TP", _absence("TP", "2026-06-15", "2026-06-19", "sick"), ["abs:TP:06k"],
        undo=lambda w: _delete_rows("TP", "2026-06-15", "2026-06-19")(w, "Krank_TP~"),
        text="TP krank 15.–19.06.2026"),
    _mk("Schalter_314", _toggle_flip, ["toggle"], undo=lambda w: _toggle_flip(w, "Schalter_314~"),
        text="#314 Überstundenabbau nach Urlaub umschalten"),
]
OPS_BY_NAME = {o.name: o for o in OPS}


def compatible(names) -> bool:
    """Zwei Vorgänge auf demselben Objekt mit anderem Zielwert sind per Definition
    nicht vertauschbar (z. B. Austritt vor- UND nachverlegen, Ferien ändern UND löschen)."""
    seen = set()
    for n in names:
        for o in OPS_BY_NAME[n].objects:
            if o in seen:
                return False
        seen.update(OPS_BY_NAME[n].objects)
    return True


# ---------------------------------------------------------------------------
# Endzustand
# ---------------------------------------------------------------------------

def _q(x) -> str:
    return str(Decimal(str(x)).quantize(Decimal("0.01")))


def _soll_free_days(db) -> set:
    """Tage, an denen eine private Zeile nichts kostet (Feiertag, freier Sondertag)."""
    days = {h.date for h in db.query(PublicHoliday).filter(PublicHoliday.tenant_id == DEFAULT_TENANT_ID)}
    from app.services import special_days_service
    for y in (2025, 2026, 2027):
        days |= set(special_days_service.free_special_days_in_range(
            db, DEFAULT_TENANT_ID, date(y, 1, 1), date(y, 12, 31)))
    return days


STICHTAGE = [date(y, m, d) for y, m in MONTHS for d in (1, 15)]


def _norm(value) -> str:
    def conv(x):
        if isinstance(x, Decimal):
            return format(x.normalize(), "f")
        if isinstance(x, tuple):
            return [conv(i) for i in x]
        if isinstance(x, (list, dict)):
            return json.loads(json.dumps(x, default=str))
        return x if isinstance(x, (int, float, str, bool, type(None))) else str(x)
    return json.dumps(conv(value), sort_keys=True, default=str)


def snapshot(w: World) -> dict:
    db = w.db
    db.expire_all()
    holiday_service.invalidate_holiday_cache()
    free = _soll_free_days(db)
    out = {}
    for key in PERSONAS:
        u = db.get(User, uuid.UUID(w.uid(key)))
        whc = cs.user_wh_changes(db, u)
        months = {f"{y}-{m:02d}": (_q(cs.get_monthly_target(db, u, y, m, wh_changes=whc)),
                                   _q(cs.get_monthly_actual(db, u, y, m, wh_changes=whc)))
                  for y, m in MONTHS}
        years = {}
        for y in (2026, 2027):
            acc = cs.get_vacation_account(db, u, y)
            years[y] = {k: _q(acc[k]) for k in ("budget_days", "used_days", "remaining_days")}
        rows, hidden = [], []
        for a in db.query(Absence).filter(Absence.tenant_id == DEFAULT_TENANT_ID, Absence.user_id == u.id) \
                .order_by(Absence.date, Absence.type):
            row = (a.date.isoformat(), a.type.value, _q(a.hours), bool(a.half_day),
                   "BF" if a.closure_id else "")
            # EXPECTED X1: private Zeile an später soll-frei gewordenem Tag bleibt, kostet 0
            (hidden if (a.closure_id is None and a.date in free) else rows).append(row)
        # Tageswerte kosten ~2 s je Lauf → nur im ausführlichen Lauf; der Vertrag
        # (Verlaufszeilen, Fenster) steht immer im Vergleich, Tage verschieben sich
        # sonst nur über ihn oder über Zeilen.
        days = {d.isoformat(): (_q(cs.get_range_target(db, u, d, d)), _q(cs.get_range_actual(db, u, d, d)))
                for d in FOCUS_DAYS} if DAILY else {}
        # Vertrag je Stichtag aufgelöst (nicht die rohen Zeilen: eine verschobene
        # einzige Zeile und eine Rückfall-Auflösung mit gleichem Inhalt sind gleich).
        contract = [(d.isoformat(), _norm(cs.get_schedule_for_date(db, u, d, wh_changes=whc))) for d in STICHTAGE]
        window = (str(u.first_work_day), str(u.last_work_day), bool(u.receives_company_closures))
        out[key] = {"months": months, "ot_2027_03": _q(cs.get_overtime_account(db, u, 2027, 3)),
                    "vacation": years, "rows": rows, "days": days, "contract": contract,
                    "window": window}
    return out


def diff(a: dict, b: dict) -> List[str]:
    out = []
    for key in a:
        pa, pb = a[key], b[key]
        for m in pa["months"]:
            if pa["months"][m] != pb["months"][m]:
                out.append(f"{key} Monat {m} Soll/Ist {pa['months'][m]} ≠ {pb['months'][m]}")
        if pa["ot_2027_03"] != pb["ot_2027_03"]:
            out.append(f"{key} Überstundenkonto 03/2027 {pa['ot_2027_03']} ≠ {pb['ot_2027_03']}")
        for y in pa["vacation"]:
            if pa["vacation"][y] != pb["vacation"][y]:
                out.append(f"{key} Urlaub {y} {pa['vacation'][y]} ≠ {pb['vacation'][y]}")
        ra, rb = set(pa["rows"]), set(pb["rows"])
        for r in sorted(ra - rb):
            out.append(f"{key} Zeile nur in 1: {r}")
        for r in sorted(rb - ra):
            out.append(f"{key} Zeile nur in 2: {r}")
        if pa["window"] != pb["window"]:
            out.append(f"{key} Fenster/Teilnahme {pa['window']} ≠ {pb['window']}")
        for (d, c1), (_, c2) in zip(pa["contract"], pb["contract"]):
            if c1 != c2:
                out.append(f"{key} Vertrag am {d}: {c1} ≠ {c2}")
        for d in pa["days"]:
            if pa["days"][d] != pb["days"][d]:
                out.append(f"{key} Tag {d} Soll/Ist {pa['days'][d]} ≠ {pb['days'][d]}")
    return out


# ---------------------------------------------------------------------------
# Läufe
# ---------------------------------------------------------------------------

@dataclass
class RunResult:
    order: Tuple[str, ...]
    state: dict
    log: List[Tuple[str, int, str]]
    warnings: List[Tuple[str, str]]

    def rejected(self) -> List[Tuple[str, int, str]]:
        return [entry for entry in self.log if entry[1] >= 400]


def run_order(monkeypatch, order, toggle: bool, undo_after: bool = False) -> RunResult:
    import time as _t
    t0 = _t.perf_counter()
    w = build_world(monkeypatch, toggle)
    try:
        t1 = _t.perf_counter()
        for n in order:
            OPS_BY_NAME[n].run(w)
        if undo_after:
            for n in reversed(order):
                OPS_BY_NAME[n].undo(w)
        t2 = _t.perf_counter()
        state = snapshot(w)
        if os.environ.get("PZ_ORDER_PROFILE"):
            print(f"PROFILE {order} build={t1 - t0:.2f} ops={t2 - t1:.2f} snap={_t.perf_counter() - t2:.2f}")
        return RunResult(tuple(order), state, list(w.log), list(w.warnings))
    finally:
        w.db.close()
        test_app.dependency_overrides.clear()


def baseline(monkeypatch, toggle: bool) -> RunResult:
    return run_order(monkeypatch, (), toggle)


# Gewollte Abhängigkeiten und offene Entscheidungen. Jede Ausnahme prüft ihre
# Bedingung am tatsächlichen Lauf (Antworttext, betroffene Zeilen), nie pauschal
# am Vorgangsnamen. Ein so erklärtes Paar wird übersprungen und im Bericht gezählt.
EXPECTED: Dict[str, str] = {
    "X1": "Private Abwesenheit an einem später soll-frei gewordenen Tag (eigener Feiertag, Bundesland, "
          "24./31.12. frei) bleibt stehen und kostet 0 — CLAUDE.md „Urlaubsverbrauch beim LESEN: "
          "Feiertag/free-Sondertag = 0 (R1-B2-01)“, BERECHNUNGEN §8.4. Nur die ZEILE wird in snapshot() "
          "ausgeblendet, Soll/Ist/Urlaub werden weiter verglichen.",
    "X2": "Privaturlaub (direkt, Antrag) über das Restbudget → 400, Betriebsferien dagegen über das Budget "
          "hinaus — CLAUDE.md Betriebsferien „Pflichturlaub bewusst über das Budget hinaus (Fix #6) … "
          "Direkt-/Antragspfade cappen dagegen hart (400)“.",
    "X3": "Abgeschlossenes Jahr bleibt eingefroren, spätere Änderungen mit Wirkung auf 2025 werden nur "
          "gemeldet — CLAUDE.md „Rückwirkende Änderungen an abgeschlossenen Jahren warnen, NIE "
          "auto-neuberechnen (Fix #5)“.",
    "X4": "Buchung an einem Tag ohne Soll (inzwischen Feiertag) → 400 ZERO_HOURS_ABSENCE_DETAIL, in der "
          "anderen Reihenfolge bleibt die Zeile stehen und kostet 0 (X1) — CLAUDE.md „Gebuchte Tage "
          "entscheidet absence_booking_dates … leer → 400“.",
    "X5": "Buchung außerhalb des Beschäftigungsfensters → 400 (#193/#195), nur Antwortcode verschieden — "
          "CLAUDE.md „Beschäftigungsfenster“.",
    "E1": "ENTSCHEIDUNG OFFEN: weggefallener Feiertag mitten in einer gebuchten Abwesenheit wird nicht "
          "nachgebucht, nur gemeldet (R3-B2-02, BERECHNUNGEN §8.4, Audit r4-B2 „E2“). In der anderen "
          "Reihenfolge ist der Tag gebucht: Saldo −Tagessoll, ein Urlaubstag weniger verbraucht.",
    "E2": "ENTSCHEIDUNG OFFEN: der Schalter #314 teilt bestehende Betriebsferien nicht selbst neu auf, erst "
          "das nächste Neuspeichern bzw. der nächste Re-Split-Auslöser — CLAUDE.md #314 „Jedes PUT … so "
          "greift ein nachträglich aktivierter Schalter“.",
}

GAP_DATES = {"2026-06-03", "2026-06-04"}   # Feiertage, die Feiertag_loeschen/Bundesland_HH entfernen


def _rejections(*runs) -> str:
    return " ".join(t for r in runs for _, _, t in r.rejected())


def explain(r1: RunResult, r2: RunResult, problems: List[str]) -> Optional[str]:
    ops = set(r1.order)
    rest = [p for p in problems if not p.startswith("Antwortcodes")]
    rows = [p for p in rest if " Zeile nur in " in p]
    rej = _rejections(r1, r2)
    if "Nicht genügend Urlaubstage" in rej:
        return "X2"
    if "Keine gültigen Arbeitstage" in rej and not rest:
        return "X4"
    if ("nach dem letzten Arbeitstag" in rej or "vor dem ersten Arbeitstag" in rej) and not rest:
        return "X5"
    if "Jahresabschluss_2025" in ops and rest and all(" Urlaub 2026 " in p for p in rest) and any(
            "Jahresabschluss" in w for r in (r1, r2) for _, w in r.warnings):
        return "X3"   # nur mit Hinweis — ohne Hinweis ist es ein Befund (R-RF-05)
    if ops & {"Feiertag_loeschen", "Bundesland_HH"} and rows and all(
            any(d in p for d in GAP_DATES) for p in rows) and any(
            "Feiertag" in w for r in (r1, r2) for _, w in r.warnings):
        persons = {p.split()[0] for p in rows}
        if all(p.split()[0] in persons and (" Monat 2026-06 " in p or " Urlaub 2026 " in p or " Zeile " in p
                                             or any(f"Tag {d}" in p for d in GAP_DATES)) for p in rest):
            return "E1"
    if "Schalter_314" in ops and rows and all("'BF')" in p for p in rows):
        return "E2"
    return None


def compare(r1: RunResult, r2: RunResult) -> List[str]:
    problems = diff(r1.state, r2.state)
    codes1 = sorted((o, c) for o, c, _ in r1.rejected())
    codes2 = sorted((o, c) for o, c, _ in r2.rejected())
    if codes1 != codes2:
        problems.insert(0, f"Antwortcodes {r1.rejected()} ≠ {r2.rejected()}")
    return problems


def _report(kind: str, r1: RunResult, r2: RunResult, problems: List[str], why: Optional[str], toggle: bool):
    path = os.environ.get("PZ_ORDER_REPORT")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"kind": kind, "toggle": toggle, "order1": r1.order, "order2": r2.order,
                             "problems": problems, "expected": why, "log1": r1.rejected(),
                             "log2": r2.rejected(), "warn1": r1.warnings, "warn2": r2.warnings},
                            ensure_ascii=False) + "\n")


def assert_same(r1: RunResult, r2: RunResult, kind: str = "pair", toggle: bool = True, known: bool = False):
    problems = compare(r1, r2)
    why = explain(r1, r2, problems) if problems else None
    _report(kind, r1, r2, problems, why, toggle)
    if not problems:
        return
    if why:
        if known:
            return  # bekannter Befund nur noch durch eine gewollte Abhängigkeit erklärt → XPASS
        pytest.skip(f"{why}: {EXPECTED[why][:120]}")
    raise AssertionError(f"{' → '.join(r1.order)} ≠ {' → '.join(r2.order)}:\n  " + "\n  ".join(problems[:25])
                         + (f"\n  … {len(problems) - 25} weitere" if len(problems) > 25 else ""))


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _leave_no_tables():
    """Die wiederhergestellte Welt darf nicht in die nächste Testdatei durchsickern
    (``create_all`` der conftest-Fixture legt bestehende Tabellen nicht neu an)."""
    yield
    test_app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    holiday_service.invalidate_holiday_cache()


@pytest.mark.skipif(not FULL, reason="ausführlicher Lauf: PZ_ORDER_FULL=1")
def test_every_op_succeeds_alone(monkeypatch):
    """Grundprobe: jeder Vorgang läuft allein ohne Fehlercode (sonst taugt der Paarvergleich nicht)."""
    bad = {}
    for op in OPS:
        r = run_order(monkeypatch, (op.name,), True)
        if r.rejected():
            bad[op.name] = r.rejected()
    assert not bad, json.dumps(bad, indent=1, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Paare
# ---------------------------------------------------------------------------

# Noch nicht behobene Befunde: Paar → Befund. ``xfail(strict=True)`` — nach der
# Korrektur scheitert der Test als XPASS und der Eintrag muss raus.
BOTH = (True, False)
ON = (True,)
KNOWN: Dict[frozenset, Tuple[str, Tuple[bool, ...]]] = {
    # R-RF-01 behoben (neu soll-tragende Tage werden nachgebucht); beim Wechsel bleibt
    # nur die Schließtag-Zeile am soll-frei gewordenen 04.01.2027 (kostet 0) → R-RF-03
    frozenset({"AZ_Wechsel_WE", "BF_aendern"}): ("R-RF-03 (Wechsel: Zeile an soll-frei gewordenem Tag)", BOTH),
    # R-RF-02 (neu, Entscheidung): „Teilnahme aus“ lässt gebuchte künftige Betriebsferien stehen
    frozenset({"BF_anlegen", "Teilnahme_aus_TP"}): ("R-RF-02", BOTH),
    frozenset({"BF_aendern", "Teilnahme_aus_TP"}): ("R-RF-02", BOTH),
    # seit R-RF-01 bucht die Blöcke-Änderung die neuen Dienstage; „Teilnahme aus“ danach lässt sie stehen
    frozenset({"AZ_Bloecke_TP", "Teilnahme_aus_TP"}): ("R-RF-02 (nach Nachbuchen durch Arbeitszeit-Änderung)", BOTH),
    # R-RF-03 (neu, niedrig): Stunden/Zeilen der Betriebsferien nach Arbeitszeit-Änderung (nur Anzeige)
    frozenset({"AZ_Tage_VZ", "BF_anlegen"}): ("R-RF-03", BOTH),
    frozenset({"AZ_Tage_VZ", "BF_aendern"}): ("R-RF-03", BOTH),
    frozenset({"AZ_loeschen_VZ", "BF_anlegen"}): ("R-RF-03 (Überstundenausgleich-Zeilen)", ON),
    frozenset({"AZ_Bloecke_TP", "BF_anlegen"}): ("R-RF-03 (Überstundenausgleich-Zeilen)", ON),
    frozenset({"AZ_Tage_VZ", "AZ_loeschen_VZ"}): ("R-RF-03 (Urlaubszeile an Tag ohne Soll)", BOTH),
    # R-RF-05 (neu): Eintritt in ein abgeschlossenes Jahr verlegt → Übertrag veraltet, ohne Hinweis
    frozenset({"Eintritt_vor_VE", "Jahresabschluss_2025"}): ("R-RF-05", BOTH),
    # R4-B1-03 (Privaturlaub): Privatzeilen außerhalb eines verkürzten Fensters bleiben stehen —
    # die Korrektur entfernt nur Schließtag-Zeilen (r4-G: private Abwesenheiten nicht anfassen)
    frozenset({"Austritt_vor_NE", "Urlaub_direkt_NE"}): ("R4-B1-03 (Privaturlaub)", BOTH),
}

# Schnelle Auswahl der normalen Suite (zusätzlich zu KNOWN): je Vorgangsart die
# Paare mit Betriebsferien, Budget und Fenster, an denen die Fehlerart bisher auftrat.
FAST_PAIRS: List[Tuple[str, str]] = [
    ("BF_anlegen", "Urlaub_direkt_VZ"), ("BF_anlegen", "Urlaub_ergaenzen_VZ"), ("BF_anlegen", "Uebertrag_VZ"),
    ("BF_anlegen", "Jahresabschluss_2025"), ("BF_anlegen", "Verkuerzter_Tag"), ("BF_anlegen", "Feiertag_neu_BF"),
    ("BF_aendern", "Heiligabend_frei"), ("BF_aendern", "Feiertag_neu_Dez"), ("BF_anlegen", "Teilnahme_an_MJ"),
    ("BF_anlegen", "Urlaub_Antrag_TP"), ("BF_aendern", "Stundenzaehlung_an_OZ"), ("Krank_VZ_BF", "Schalter_314"),
    ("Eintritt_nach_NE", "BF_aendern"), ("AZ_Tage_VZ", "Urlaub_ergaenzen_VZ"),
    # behoben in Runde 4, bleiben als Wächter: R4-B2-01, R4-B1-01, R4-B1-03
    ("BF_anlegen", "Eintritt_vor_NE"), ("BF_aendern", "Austritt_nach_NE"), ("Silvester_halb", "Austritt_nach_NE"),
    ("AZ_Stunden_VE", "Eintritt_vor_VE"), ("AZ_Stunden_NE", "Austritt_vor_NE"),
    # R-RF-01 behoben: Arbeitszeit-Änderung bucht Betriebsferien an neu soll-tragenden Tagen
    ("BF_aendern", "AZ_Bloecke_TP"),
]

ALL_PAIRS = [(a.name, b.name) for a, b in itertools.combinations(OPS, 2) if compatible((a.name, b.name))]


def _shard(cases):
    spec = os.environ.get("PZ_ORDER_SHARD")
    if not spec:
        return cases
    i, n = (int(x) for x in spec.split("/"))
    return [c for k, c in enumerate(cases) if k % n == i]


def _pair_params():
    if FULL:
        toggles = {"an": (True,), "aus": (False,)}.get(os.environ.get("PZ_ORDER_TOGGLES", ""), (True, False))
        cases = [(a, b, t) for a, b in ALL_PAIRS for t in toggles]
    else:
        seen, cases = set(), []
        for pair in list(KNOWN) + [frozenset(p) for p in FAST_PAIRS]:
            if pair not in seen:
                seen.add(pair)
                a, b = sorted(pair, key=lambda n: [o.name for o in OPS].index(n))
                cases.append((a, b, True))
    params = []
    for a, b, t in _shard(cases):
        marks = []
        fid, toggles = KNOWN.get(frozenset((a, b)), (None, ()))
        if fid and t in toggles:
            marks.append(pytest.mark.xfail(strict=True, reason=fid))
        params.append(pytest.param(a, b, t, marks=marks, id=f"{a}+{b}-{'an' if t else 'aus'}"))
    return params


@pytest.mark.parametrize("a,b,toggle", _pair_params())
def test_pair_order_independent(monkeypatch, a, b, toggle):
    r1 = run_order(monkeypatch, (a, b), toggle)
    r2 = run_order(monkeypatch, (b, a), toggle)
    fid, toggles = KNOWN.get(frozenset((a, b)), (None, ()))
    assert_same(r1, r2, "pair", toggle, known=bool(fid) and toggle in toggles)


# ---------------------------------------------------------------------------
# Umkehrpaare: Vorgang + Rücknahme = Ausgangszustand
# ---------------------------------------------------------------------------

UNDO_KNOWN: Dict[str, str] = {
    "Teilnahme_an_MJ": "R-RF-02 (Teilnahme wieder aus: gebuchte Betriebsferien bleiben)",
    "Uebertrag_VZ": "R-RF-04 (Übertrag 0/0 ≠ kein Übertrag: Startpunkt des Überstundenkontos)",
    # R-RF-01 bucht neu soll-tragende Schließtage; das Löschen der Änderung lässt die Zeile
    # am wieder soll-freien Tag stehen (kostet 0, Zahlen gleich)
    "AZ_Bloecke_TP": "R-RF-03 (Löschen lässt nachgebuchte Zeile am soll-freien Tag stehen)",
    "AZ_Wechsel_WE": "R-RF-03 (Löschen lässt nachgebuchte Zeile am soll-freien Tag stehen)",
}
FAST_UNDO = ["BF_anlegen", "Eintritt_vor_NE", "AZ_Stunden_NE", "Urlaub_ergaenzen_VZ", "Jahresabschluss_2025",
             "Krank_VZ_BF", *UNDO_KNOWN]


def _undo_params():
    out = []
    for op in OPS:
        if op.undo is None or (not FULL and op.name not in FAST_UNDO):
            continue
        for t in ((True, False) if FULL else (True,)):
            marks = [pytest.mark.xfail(strict=True, reason=UNDO_KNOWN[op.name])] if op.name in UNDO_KNOWN else []
            out.append(pytest.param(op.name, t, marks=marks, id=f"{op.name}-{'an' if t else 'aus'}"))
    return _shard(out)


@pytest.mark.parametrize("name,toggle", _undo_params())
def test_op_and_undo_restore_baseline(monkeypatch, name, toggle):
    r0 = baseline(monkeypatch, toggle)
    r1 = run_order(monkeypatch, (name,), toggle, undo_after=True)
    assert_same(r0, r1, "undo", toggle, known=name in UNDO_KNOWN)


# ---------------------------------------------------------------------------
# Dreier und Zufallsfolgen (ausführlich), mit Verkleinerung auf den kleinsten Fall
# ---------------------------------------------------------------------------

TRIPLES: List[Tuple[str, str, str]] = [
    ("BF_anlegen", "Urlaub_direkt_VZ", "Urlaub_ergaenzen_VZ"),
    ("BF_anlegen", "Feiertag_neu_BF", "Verkuerzter_Tag"),
    ("BF_aendern", "AZ_Stunden_NE", "Urlaub_direkt_NE"),
    ("BF_anlegen", "Eintritt_nach_NE", "AZ_Stunden_NE"),
    ("Heiligabend_frei", "Feiertag_neu_Dez", "Krank_VZ_BF"),
    ("Schalter_314", "Jahresabschluss_2025", "Urlaub_direkt_VZ"),
    ("Schalter_314", "AZ_Tage_VZ", "Urlaub_ergaenzen_VZ"),
    ("BF_anlegen", "Urlaub_Antrag_TP", "Jahresurlaub_TP"),
    ("BF_anlegen", "Jahresurlaub_TP", "Krank_TP"),
    ("Bundesland_HH", "Feiertag_neu_Urlaub", "Urlaub_direkt_VZ"),
    ("Teilnahme_an_MJ", "Monatssoll_MJ", "BF_anlegen"),
    ("Stundenzaehlung_an_OZ", "BF_aendern", "Schalter_314"),
    ("AZ_Wechsel_WE", "BF_anlegen", "Urlaub_CR_WE"),
    ("Storno_direkt_VZ", "Uebertrag_VZ", "Schalter_314"),
    ("Storno_Antrag_TP", "BF_aendern", "Jahresurlaub_TP"),
]


def _differs(monkeypatch, o1, o2, toggle) -> Optional[List[str]]:
    r1 = run_order(monkeypatch, o1, toggle)
    r2 = run_order(monkeypatch, o2, toggle)
    p = compare(r1, r2)
    return p if p and not explain(r1, r2, p) else None


def shrink(monkeypatch, o1, o2, toggle):
    """Vorgänge weglassen, solange die beiden Reihenfolgen weiter voneinander abweichen."""
    o1, o2 = list(o1), list(o2)
    changed = True
    while changed and len(o1) > 2:
        changed = False
        for n in list(o1):
            t1, t2 = [x for x in o1 if x != n], [x for x in o2 if x != n]
            if t1 != t2 and _differs(monkeypatch, t1, t2, toggle):
                o1, o2, changed = t1, t2, True
                break
    return o1, o2


def _sequence_check(monkeypatch, orders, toggle, kind):
    first = run_order(monkeypatch, orders[0], toggle)
    for o in orders[1:]:
        r = run_order(monkeypatch, o, toggle)
        problems = compare(first, r)
        if problems and not explain(first, r, problems):
            m1, m2 = shrink(monkeypatch, first.order, r.order, toggle)
            raise AssertionError(f"{kind}: {' → '.join(first.order)} ≠ {' → '.join(o)}\n"
                                 f"  kleinster Fall: {' → '.join(m1)} ≠ {' → '.join(m2)}\n  "
                                 + "\n  ".join(problems[:20]))
        assert_same(first, r, kind, toggle)


@pytest.mark.skipif(not FULL, reason="ausführlicher Lauf: PZ_ORDER_FULL=1")
@pytest.mark.parametrize("triple", _shard(TRIPLES), ids=["+".join(t) for t in _shard(TRIPLES)])
def test_triple_all_orders(monkeypatch, triple):
    known = [KNOWN[frozenset(p)][0] for p in itertools.combinations(triple, 2) if frozenset(p) in KNOWN]
    if known:
        pytest.skip(f"enthält bekannten Befund {known}")
    _sequence_check(monkeypatch, list(itertools.permutations(triple)), True, "triple")


def _random_cases(n: int, seed: int):
    rng = random.Random(seed)
    names = [o.name for o in OPS]
    cases = []
    while len(cases) < n:
        k = rng.randint(4, 7)
        pick = rng.sample(names, k)
        if not compatible(pick):
            continue
        orders = [tuple(pick)] + [tuple(rng.sample(pick, k)) for _ in range(2)]
        cases.append((orders, rng.random() < 0.5))
    return cases


_SEED = int(os.environ.get("PZ_ORDER_SEED", "20261225"))
_NRAND = int(os.environ.get("PZ_ORDER_RANDOM", "40" if FULL else "1"))


@pytest.mark.parametrize("k", _shard(list(range(_NRAND))))
def test_random_sequences(monkeypatch, k):
    orders, toggle = _random_cases(_NRAND, _SEED)[k]
    known = [KNOWN[frozenset(p)][0] for p in itertools.combinations(orders[0], 2) if frozenset(p) in KNOWN]
    if known:
        pytest.skip(f"enthält bekannten Befund {known}")
    _sequence_check(monkeypatch, orders, toggle, "random")
