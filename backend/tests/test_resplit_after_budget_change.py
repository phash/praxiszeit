"""R3-B2-01: #314-Aufteilung der Betriebsferien nach jeder Änderung des Urlaubs-BUDGETS.

``resplit_year_closures`` liest das Jahresbudget (``get_vacation_account.budget_days``).
Bisher lief die Neuaufteilung nur, wenn sich der VERBRAUCH änderte (Privaturlaub,
Schließung, Feiertag). Nach einer Budgetänderung blieben die Schließtage stehen:
mehr Budget → Überstundenausgleich trotz freiem Resturlaub, weniger Budget →
Resturlaub negativ. Erwartung je Schreibweg: Zustand nach der Änderung = Zustand
eines frischen Re-Splits (Ergebnis unabhängig von der Reihenfolge der Eingaben).
"""
import uuid
from datetime import date, datetime, time
from decimal import Decimal

import pytest

from app.models import Absence, User
from app.models.system_setting import SystemSetting
from app.services import calculation_service as cs
from app.services.closure_split_service import resplit_year_closures
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import RETRO_REASON, admin_client, freeze


@pytest.fixture
def client(db, test_admin, monkeypatch):
    freeze(monkeypatch, date(2026, 2, 2), time(9, 0))
    yield admin_client(db, test_admin)
    test_app.dependency_overrides.clear()


def _setup(db, u, vac, fwd=date(2020, 1, 1), toggle=True):
    u.vacation_days = Decimal(str(vac))
    u.first_work_day = fwd
    db.merge(SystemSetting(key="closure_overtime_after_vacation", tenant_id=DEFAULT_TENANT_ID,
                           value="true" if toggle else "false"))
    db.commit()


def _closure(client, start="2026-03-09", end="2026-03-12"):
    r = client.post("/api/company-closures/", json={"name": "Frühjahrsschließung", "start_date": start,
                                                    "end_date": end, "counts_as_vacation": True})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _state(db, uid, cid, year=2026):
    db.expire_all()
    types = "".join(a.type.value[0].upper() for a in db.query(Absence).filter(
        Absence.user_id == uid, Absence.closure_id == uuid.UUID(cid)).order_by(Absence.date))
    acc = cs.get_vacation_account(db, db.get(User, uid), year)
    return types, float(acc["remaining_days"]), float(acc["budget_days"])


def _fresh(db, uid, cid):
    """Referenz: was ein unabhängiger Re-Split ergibt."""
    resplit_year_closures(db, DEFAULT_TENANT_ID, 2026)
    db.commit()
    return _state(db, uid, cid)


def test_manual_carryover_resplits(db, test_user, client):
    _setup(db, test_user, 2)
    cid = _closure(client)
    uid = test_user.id
    assert _state(db, uid, cid)[0] == "VVOO"
    r = client.put(f"/api/admin/users/{uid}/carryovers/2026", json={"overtime_hours": 0, "vacation_days": 2})
    assert r.status_code == 200, r.text
    after = _state(db, uid, cid)
    assert after == _fresh(db, uid, cid)
    assert after[0] == "VVVV" and after[1] == 0.0
    # Hinweis: zwei Schließtage wechseln von Überstundenausgleich zu Urlaub.
    assert "Betriebsferien" in (r.json().get("warning") or "")


def test_year_closing_resplits_next_year(db, test_user, client):
    _setup(db, test_user, 2)
    cid = _closure(client)
    uid = test_user.id
    r = client.post("/api/admin/year-closing/2025")
    assert r.status_code == 200, r.text
    after = _state(db, uid, cid)
    assert after == _fresh(db, uid, cid)
    assert after[1] >= 0


def test_year_closing_delete_resplits_next_year(db, test_user, client):
    _setup(db, test_user, 2)
    uid = test_user.id
    r = client.post("/api/admin/year-closing/2025")
    assert r.status_code == 200, r.text
    cid = _closure(client)
    r = client.delete("/api/admin/year-closing/2025")
    assert r.status_code == 200, r.text
    after = _state(db, uid, cid)
    assert after == _fresh(db, uid, cid)
    assert after[1] >= 0, "Resturlaub darf durch die Aufteilung nie negativ werden"


def test_deleting_wrong_closing_resplits_the_reopened_year(db, test_user, client):
    """Versehentlich 2026 abgeschlossen, dann 2025 nachgeholt: der Übertrag 2026 ändert das
    Budget 2026, das als abgeschlossen übersprungen wird. Löschen des falschen Abschlusses
    öffnet 2026 wieder und muss die Aufteilung nachziehen."""
    _setup(db, test_user, 2)
    cid = _closure(client)
    uid = test_user.id
    r = client.post("/api/admin/year-closing/2026", params={"confirm_open_year": True})
    assert r.status_code == 200, r.text
    r = client.post("/api/admin/year-closing/2025")
    assert r.status_code == 200, r.text
    assert _state(db, uid, cid)[0] == "VVOO", "2026 gilt als abgeschlossen und bleibt unangetastet"
    r = client.delete("/api/admin/year-closing/2026")
    assert r.status_code == 200, r.text
    after = _state(db, uid, cid)
    assert after[2] > 2, "Übertrag aus 2025 zählt zum Budget 2026"
    assert after[0] != "VVOO"
    assert after == _fresh(db, uid, cid)


@pytest.mark.parametrize("old, new", [(1, 3), (3, 1)])
def test_closing_again_equals_delete_and_close(db, test_user, client, old, new):
    """Release-Review 1.30: Budget eines abgeschlossenen Jahres korrigiert (z. B. #629). Der
    erneute Abschluss muss dieselben Zahlen liefern wie „löschen und neu abschließen“."""
    _setup(db, test_user, old)
    cid = _closure(client)
    uid = test_user.id
    closing = lambda: client.post("/api/admin/year-closing/2026", params={"confirm_open_year": True})
    mine = lambda r: next(e for e in r.json()["employees"] if e["user_id"] == str(uid))
    assert closing().status_code == 200
    db.get(User, uid).vacation_days = Decimal(new)
    db.commit()

    again = closing()
    assert "Betriebsferien neu aufgeteilt" in again.json()["warning"]
    direct = (mine(again), _state(db, uid, cid))
    assert client.delete("/api/admin/year-closing/2026").status_code == 200
    assert (mine(closing()), _state(db, uid, cid)) == direct
    assert direct[0]["vacation_days"] >= 0


def test_changing_an_earlier_closing_names_the_later_ones(db, test_user, client):
    _setup(db, test_user, 2)
    for user in db.query(User).all():  # von Anfang an erfasst (#627)
        user.created_at = datetime(2024, 1, 2, 12)
    db.commit()
    assert client.post("/api/admin/year-closing/2024").json()["warning"] is None
    assert client.post("/api/admin/year-closing/2025").json()["warning"] is None
    # wertgleich → kein Hinweis
    assert client.post("/api/admin/year-closing/2024").json()["warning"] is None
    db.get(User, test_user.id).vacation_days = Decimal("5")
    db.commit()
    changed = client.post("/api/admin/year-closing/2024").json()["warning"]
    assert "Jahresabschluss 2025 bereits erfolgt" in changed
    assert "Jahresabschluss 2025 bereits erfolgt" in client.delete("/api/admin/year-closing/2024").json()["warning"]


def test_contract_vacation_days_resplits(db, test_user, client):
    _setup(db, test_user, 2)
    cid = _closure(client)
    uid = test_user.id
    r = client.post(f"/api/admin/users/{uid}/working-hours-changes", json={
        "effective_from": "2026-01-01", "weekly_hours": float(test_user.weekly_hours or 40),
        "vacation_days": 4, "note": "Mehr Urlaub"})
    assert r.status_code == 201, r.text
    after = _state(db, uid, cid)
    assert after == _fresh(db, uid, cid)
    assert after[0] == "VVVV"
    assert "Betriebsferien" in (r.json().get("warning") or "")


def test_contract_change_delete_resplits(db, test_user, client):
    _setup(db, test_user, 2)
    uid = test_user.id
    r = client.post(f"/api/admin/users/{uid}/working-hours-changes", json={
        "effective_from": "2026-01-01", "weekly_hours": float(test_user.weekly_hours or 40),
        "vacation_days": 4, "note": "Mehr Urlaub"})
    assert r.status_code == 201, r.text
    change_id = r.json()["id"]
    cid = _closure(client)
    assert _state(db, uid, cid)[0] == "VVVV"
    r = client.request("DELETE", f"/api/admin/users/{uid}/working-hours-changes/{change_id}",
                       json=RETRO_REASON)
    assert r.status_code in (200, 204), r.text
    after = _state(db, uid, cid)
    assert after == _fresh(db, uid, cid)
    assert after[1] >= 0


def test_first_work_day_later_resplits(db, test_user, client):
    _setup(db, test_user, 4)
    cid = _closure(client)
    uid = test_user.id
    assert _state(db, uid, cid)[0] == "VVVV"
    r = client.put(f"/api/admin/users/{uid}", json={"first_work_day": "2026-03-01"})
    assert r.status_code == 200, r.text
    after = _state(db, uid, cid)
    assert after == _fresh(db, uid, cid)
    assert after[1] >= 0, "späterer Eintritt darf den Resturlaub nicht ins Minus drücken"
    assert "Betriebsferien" in (r.json().get("warning") or "")


def test_supplement_up_resplits(db, test_user, client):
    _setup(db, test_user, 2)
    uid = test_user.id
    cid = _closure(client)
    r = client.put(f"/api/admin/users/{uid}/vacation-supplements/2026", json={"days": 2})
    assert r.status_code == 200, r.text
    after = _state(db, uid, cid)
    assert after == _fresh(db, uid, cid)
    assert after[0] == "VVVV"
    assert "Betriebsferien" in (r.json().get("warning") or "")


def test_supplement_withdrawn_resplits(db, test_user, client):
    _setup(db, test_user, 2)
    uid = test_user.id
    r = client.put(f"/api/admin/users/{uid}/vacation-supplements/2026", json={"days": 2})
    assert r.status_code == 200, r.text
    cid = _closure(client)
    assert _state(db, uid, cid)[0] == "VVVV"
    r = client.put(f"/api/admin/users/{uid}/vacation-supplements/2026", json={"days": 0})
    assert r.status_code == 200, r.text
    after = _state(db, uid, cid)
    assert after == _fresh(db, uid, cid)
    assert after == ("VVOO", 0.0, 2.0)


def test_toggle_off_leaves_closures_alone(db, test_user, client):
    """Schalter aus: alle Schließtage bleiben Urlaub, kein Hinweis."""
    _setup(db, test_user, 2, toggle=False)
    uid = test_user.id
    cid = _closure(client)
    r = client.put(f"/api/admin/users/{uid}/vacation-supplements/2026", json={"days": 2})
    assert r.status_code == 200, r.text
    assert _state(db, uid, cid)[0] == "VVVV"
    assert not r.json().get("warning")


def test_order_independent_with_supplement_last(db, test_user, client, test_admin):
    """Reihenfolgetest: Privaturlaub, Betriebsferien, Übertrag, Ergänzen — in
    jeder Reihenfolge dieselben Zahlen, auch mit „Urlaub ergänzen“ zuletzt."""
    import itertools
    from app.models import YearCarryover, VacationSupplement, CompanyClosure

    def _reset():
        db.query(Absence).filter(Absence.user_id == test_user.id).delete(synchronize_session=False)
        db.query(CompanyClosure).delete(synchronize_session=False)
        db.query(YearCarryover).delete(synchronize_session=False)
        db.query(VacationSupplement).delete(synchronize_session=False)
        db.commit()

    uid = test_user.id
    ops = {
        "P": lambda: client.post("/api/absences/", json={
            "user_id": str(uid), "date": "2026-02-16", "end_date": "2026-02-17", "type": "vacation", "hours": 8}),
        "C": lambda: client.post("/api/company-closures/", json={
            "name": "Frühjahrsschließung", "start_date": "2026-03-09", "end_date": "2026-03-13",
            "counts_as_vacation": True}),
        "T": lambda: client.put(f"/api/admin/users/{uid}/carryovers/2026",
                                json={"overtime_hours": 0, "vacation_days": 1}),
        "U": lambda: client.put(f"/api/admin/users/{uid}/vacation-supplements/2026", json={"days": 2}),
    }
    results = {}
    for order in itertools.permutations("PCTU"):
        _reset()
        _setup(db, test_user, 3)
        for op in order:
            r = ops[op]()
            assert r.status_code in (200, 201), (order, op, r.text)
        db.expire_all()
        types = tuple(a.type.value for a in db.query(Absence).filter(
            Absence.user_id == uid, Absence.closure_id.isnot(None)).order_by(Absence.date))
        acc = cs.get_vacation_account(db, db.get(User, uid), 2026)
        results["".join(order)] = (types, float(acc["remaining_days"]), float(acc["used_days"]))
    distinct = set(results.values())
    assert len(distinct) == 1, results
    (types, remaining, used), = distinct
    # Budget 3 + 1 + 2 = 6: 2 Tage Privaturlaub, 4 Schließtage Urlaub, 1 Überstundenausgleich.
    assert types.count("overtime") == 1 and remaining == 0.0
