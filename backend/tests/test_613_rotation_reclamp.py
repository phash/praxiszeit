"""#613: Neukappung je DATUM, sobald alter oder neuer Stand ein Wechsel ist."""
from datetime import date, time

import pytest

from app.models import TimeEntry
from tests.wh_change_helpers import (
    RETRO_REASON, add_row, admin_client, changes_url as url, entry, freeze, rows_of, t,
)
from tests.test_endpoints import test_app
from tests.work_blocks_fixtures import block_week

TODAY = date(2026, 11, 3)
W1 = block_week(mon=[("08:00", "12:00")])
W2 = block_week(mon=[("08:00", "11:00")])
MON_W1, MON_W2, MON_W1b = date(2026, 10, 5), date(2026, 10, 12), date(2026, 10, 19)


@pytest.fixture
def client(db, test_admin, monkeypatch):
    freeze(monkeypatch, TODAY)
    yield admin_client(db, test_admin)
    test_app.dependency_overrides.clear()


def _state(e: TimeEntry):
    return (e.start_time, e.end_time, e.raw_start_time, e.raw_end_time, e.uncredited_minutes,
            e.clamp_grace_minutes, e.auto_closed)


@pytest.fixture
def stamped(db, test_user):
    """Fester Blockvertrag Mo 08–12 seit 01.09.; je Montag gestempelt 07:00–13:00,
    gekappt auf 07:45–12:15. Der Eintrag der Woche 1 trägt KEINEN Puffer — eine
    Prüfung durch die Neukappung schriebe ihn (E79)."""
    add_row(db, test_user, date(2026, 9, 1), week=W1)
    a = entry(db, test_user, MON_W1, t(7, 45), t(12, 15), raw_start=t(7), raw_end=t(13), grace=None)
    b = entry(db, test_user, MON_W2, t(7, 45), t(12, 15), raw_start=t(7), raw_end=t(13))
    c = entry(db, test_user, MON_W1b, t(7, 45), t(12, 15), raw_start=t(7), raw_end=t(13), grace=None)
    return a, b, c


def _rotation_body(eff=MON_W1):
    return {"effective_from": eff.isoformat(),
            "rotation": {"anchor": MON_W1.isoformat(), "weeks": [{"blocks": W1}, {"blocks": W2}]},
            **RETRO_REASON}


def test_only_changed_cycle_week_is_reclamped(db, test_user, client, stamped):
    a, b, c = stamped
    before_a, before_c = _state(a), _state(c)
    r = client.post(url(test_user), json=_rotation_body())
    assert r.status_code == 201, r.text
    db.expire_all()
    assert _state(db.get(TimeEntry, a.id)) == before_a
    assert _state(db.get(TimeEntry, c.id)) == before_c
    nb = db.get(TimeEntry, b.id)
    assert (nb.start_time, nb.end_time) == (time(7, 45), time(11, 15))
    assert r.json()["adjusted_time_entries"] == 1


def test_preview_reports_monday_changed_and_shortening(db, test_user, client, stamped):
    body = _rotation_body()
    for k in RETRO_REASON:
        body.pop(k)
    p = client.post(f"{url(test_user)}/preview", json=body).json()
    assert p["blocked_reason"] is None
    assert p["changed_weekdays"] == [0]
    assert p["affected_time_entries"] == 1
    assert p["is_shortening"] is True


def test_create_then_delete_restores_entries_byte_identical(db, test_user, client, stamped):
    before = [_state(e) for e in stamped]
    assert client.post(url(test_user), json=_rotation_body()).status_code == 201
    row = rows_of(db, test_user)[-1]
    r = client.request("DELETE", f"{url(test_user)}/{row.id}", json=RETRO_REASON)
    assert r.status_code in (200, 204), r.text
    db.expire_all()
    assert [_state(db.get(TimeEntry, e.id)) for e in stamped] == before


def test_back_from_rotation_to_fixed_week_reclamps_only_differing_dates(db, test_user, client, stamped):
    a, b, c = stamped
    assert client.post(url(test_user), json=_rotation_body()).status_code == 201
    db.expire_all()
    before_a, before_c = _state(db.get(TimeEntry, a.id)), _state(db.get(TimeEntry, c.id))
    # zurück auf die feste Woche ab 12.10. (Woche 2 wird wieder 08–12) — verlängert nur
    r = client.post(url(test_user), json={"effective_from": MON_W2.isoformat(), "blocks": W1, **RETRO_REASON})
    assert r.status_code == 201, r.text
    db.expire_all()
    assert _state(db.get(TimeEntry, c.id)) == before_c          # 19.10. = Woche 1, unverändert
    assert db.get(TimeEntry, b.id).end_time == time(12, 15)       # 12.10. wieder bis 12:15
    assert _state(db.get(TimeEntry, a.id)) == before_a           # vor dem Wirkungsdatum


def test_without_rotation_weekday_path_unchanged(db, test_user, client, stamped):
    """Gegenprobe: feste Woche → feste Woche prüft jeden Montag (Puffer geschrieben)."""
    a, b, c = stamped
    r = client.post(url(test_user), json={"effective_from": MON_W1.isoformat(), "blocks": W2, **RETRO_REASON})
    assert r.status_code == 201, r.text
    db.expire_all()
    assert db.get(TimeEntry, a.id).clamp_grace_minutes == 15
    assert db.get(TimeEntry, c.id).end_time == time(11, 15)
