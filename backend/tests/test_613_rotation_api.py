"""#613: Schreibweg der Arbeitszeit-Änderung im Wechsel (Anlegen, Vorschau,
Rücksetzung) — „heute" 2026-11-03, Wechsel ab 14.12.2026."""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.services import calculation_service as cs
from app.services import wh_change_service
from tests.wh_change_helpers import changes_url as url, contract_client_fixture, rows_of
from tests.work_blocks_fixtures import block_week

client = pytest.fixture(name="client")(contract_client_fixture)

EFF = date(2026, 12, 14)
ROT = {"anchor": "2026-12-14", "weeks": [{"hours": [5, 0, 0, 0, 0]}, {"hours": [9.75, 0, 0, 0, 0]}]}


def _post(client, user, **extra):
    return client.post(url(user), json={"effective_from": EFF.isoformat(), "rotation": ROT, **extra})


def test_create_stores_rotation_and_mean(db, test_user, client):
    r = _post(client, test_user)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["rotation"]["anchor"] == "2026-12-14"
    assert body["rotation"]["weeks"][1]["hours"][0] == 9.75
    assert body["weekly_hours"] == pytest.approx(7.375)
    row = rows_of(db, test_user)[-1]
    assert row.blocks is None and row.use_daily_schedule is True
    listed = client.get(url(test_user)).json()
    assert listed[0]["rotation"] is not None
    s = cs.get_schedule_for_date(db, test_user, EFF + timedelta(weeks=1))
    assert cs.get_daily_target_for_date(test_user, EFF + timedelta(weeks=1), s) == Decimal("9.75")


def test_rotation_next_to_weekly_hours_is_422(db, test_user, client):
    r = _post(client, test_user, weekly_hours=20)
    assert r.status_code == 422
    assert "Wechsel" in r.json()["detail"]


def test_shifted_anchor_by_whole_cycle_is_no_change(db, test_user, client):
    assert _post(client, test_user).status_code == 201
    shifted = {**ROT, "anchor": "2026-12-28"}  # zwei Wochen später = ganzer Zyklus
    r = client.post(f"{url(test_user)}/preview",
                    json={"effective_from": "2027-01-04", "rotation": shifted})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["blocked_reason"] is None
    assert p.get("changed_weekdays", []) == []
    assert p["day_targets_current"] == p["day_targets_new"]


def test_preview_shows_cycle_week_of_effective_date(db, test_user, client):
    r = client.post(f"{url(test_user)}/preview", json={"effective_from": "2026-12-21", "rotation": ROT})
    assert r.status_code == 200, r.text
    assert r.json()["day_targets_new"][0] == 9.75  # 21.12. = Woche 2


def test_block_rotation_create(db, test_user, client):
    rot = {"anchor": "2026-12-14", "weeks": [
        {"blocks": block_week(mon=[("07:30", "12:30")])},
        {"blocks": block_week(pause=45, mon=[("07:30", "18:00")])}]}
    r = client.post(url(test_user), json={"effective_from": EFF.isoformat(), "rotation": rot})
    assert r.status_code == 201, r.text
    s = cs.get_schedule_for_date(db, test_user, EFF + timedelta(weeks=1))
    assert s.blocks[0] == ((450, 1080),) and s.block_pauses[0] == 45


def test_reset_body_carries_rotation_and_is_accepted(db, test_user, client):
    assert _post(client, test_user).status_code == 201
    pred = cs.get_schedule_for_date(db, test_user, date(2027, 2, 1))
    body = wh_change_service.reset_body(pred, date(2027, 3, 1), rows_of(db, test_user)[-1].id)
    assert body["rotation"]["weeks"][1] == {"hours": [9.75, 0.0, 0.0, 0.0, 0.0]}
    assert "weekly_hours" not in body and "blocks" not in body
    body.pop("reset_of_change_id")
    r = client.post(url(test_user), json=body)
    assert r.status_code == 201, r.text


def test_baseline_freezes_previous_contract_not_cycle_week(db, test_user, client):
    """Fester Vertrag vorher (40 h) → Ausgangszeile 40 h, danach Wechsel."""
    from app.models import TimeEntry
    from datetime import time
    db.add(TimeEntry(user_id=test_user.id, tenant_id=test_user.tenant_id, date=date(2026, 10, 5),
                     start_time=time(8), end_time=time(16), break_minutes=30))
    db.commit()
    assert _post(client, test_user).status_code == 201
    rows = rows_of(db, test_user)
    assert len(rows) == 2
    assert rows[0].rotation is None and Decimal(str(rows[0].weekly_hours)) == Decimal("40")
    assert rows[1].rotation is not None


def test_hours_rotation_over_legacy_window_needs_explicit_removal(db, test_user, client):
    from tests.work_blocks_fixtures import legacy_week
    test_user.work_blocks = legacy_week(mon=("07:30", "16:30"))
    db.commit()
    r = _post(client, test_user)
    assert r.status_code == 422
    assert "Fenster entfernen" in r.json()["detail"]
    p = client.post(f"{url(test_user)}/preview", json={"effective_from": EFF.isoformat(), "rotation": ROT}).json()
    assert "Fenster entfernen" in p["blocked_reason"]
    assert _post(client, test_user, remove_legacy_window=True).status_code == 201


def test_preview_break_notices_per_block_week(db, test_user, client):
    rot = {"anchor": "2026-12-14", "weeks": [
        {"blocks": block_week(mon=[("07:30", "12:30")])},
        {"blocks": block_week(pause=0, mon=[("07:30", "18:00")])}]}
    p = client.post(f"{url(test_user)}/preview", json={"effective_from": EFF.isoformat(), "rotation": rot}).json()
    assert any(n.startswith("Woche 2, Mo:") for n in p["block_break_notices"])
    assert not any(n.startswith("Woche 1") for n in p["block_break_notices"])


REST_OF_WEEK = {d: [("08:00", "16:30")] for d in ("mon", "tue", "wed", "fri")}


def _thursday_week(thu, thu_pause):
    week = block_week(pause=30, thu=thu, **REST_OF_WEEK)
    week[3]["pause_minutes"] = thu_pause
    return week


def test_future_rotation_only_on_thursday_names_thursday_as_changed(db, test_user, client):
    """Beginn in der Zukunft: Der Wirkungsbereich ist dann nur ein Tag, die
    „geänderten Tage" der Vorschau gelten trotzdem für den ganzen Zyklus."""
    fixed = _thursday_week([("07:30", "12:30")], 0)
    assert client.post(url(test_user), json={"effective_from": "2026-12-01", "blocks": fixed}).status_code == 201
    rot = {"anchor": "2026-12-14", "weeks": [
        {"blocks": fixed}, {"blocks": _thursday_week([("07:30", "18:00")], 45)}]}
    p = client.post(f"{url(test_user)}/preview", json={"effective_from": EFF.isoformat(), "rotation": rot}).json()
    assert p["blocked_reason"] is None
    assert p["changed_weekdays"] == [3]  # weicht erst in Woche 2 ab


def test_future_rotation_over_even_contract_names_all_days(db, test_user, client):
    rot = {"anchor": "2026-12-14", "weeks": [
        {"blocks": _thursday_week([("07:30", "12:30")], 0)}, {"blocks": _thursday_week([("07:30", "18:00")], 45)}]}
    p = client.post(f"{url(test_user)}/preview", json={"effective_from": EFF.isoformat(), "rotation": rot}).json()
    assert p["changed_weekdays"] == [0, 1, 2, 3, 4]
