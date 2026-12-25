"""R3-B2-02: Feiertag entfällt mitten in einer eigenen Abwesenheit.

Die Buchungspfade überspringen Feiertage. Fällt der Feiertag danach weg (eigener
Feiertag gelöscht oder verschoben, Bundesland-Wechsel), steht der Tag ohne Buchung
da. PraxisZeit bucht bewusst NICHT nach (Nachbuchungsregel offen), nennt aber
Personen und Tage im ``warning`` der Antwort.
"""
from datetime import date, time
from decimal import Decimal

import pytest

from app.models import Absence, PublicHoliday
from app.services import holiday_service
from app.services.holiday_gap_service import absence_gaps
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze


@pytest.fixture(autouse=True)
def _clear_holiday_cache():
    holiday_service.invalidate_holiday_cache()
    yield
    holiday_service.invalidate_holiday_cache()


@pytest.fixture
def client(db, test_admin, monkeypatch):
    freeze(monkeypatch, date(2026, 5, 4), time(9, 0))
    yield admin_client(db, test_admin)
    test_app.dependency_overrides.clear()


def _prepare(db, user):
    user.vacation_days = Decimal("30")
    user.first_work_day = date(2020, 1, 1)
    db.commit()


def _book(client, user, start, end, typ):
    r = client.post("/api/absences/", json={"user_id": str(user.id), "date": start, "end_date": end,
                                            "type": typ, "hours": 8})
    assert r.status_code == 201, r.text


def _days(db, user):
    db.expire_all()
    return [a.date.isoformat() for a in db.query(Absence).filter(Absence.user_id == user.id).order_by(Absence.date)]


@pytest.mark.parametrize("typ", ["vacation", "sick", "training"])
def test_delete_custom_holiday_names_the_gap(db, test_user, client, typ):
    _prepare(db, test_user)
    r = client.post("/api/holidays/", json={"name": "Stadtfest", "date": "2026-11-11"})
    assert r.status_code == 201, r.text
    hid = r.json()["id"]
    _book(client, test_user, "2026-11-09", "2026-11-13", typ)
    before = _days(db, test_user)
    assert "2026-11-11" not in before

    r = client.delete(f"/api/holidays/{hid}")
    assert r.status_code == 200, r.text
    warning = r.json()["warning"]
    assert f"{test_user.first_name} {test_user.last_name} (11.11.2026)" in warning
    assert "bucht nichts nach" in warning
    # Art. 9: die Art der Abwesenheit steht nicht im Hinweis.
    assert "Krank" not in warning
    # Nichts nachgebucht (Entscheidung offen).
    assert _days(db, test_user) == before


def test_move_custom_holiday_names_old_day(db, test_user, client):
    _prepare(db, test_user)
    r = client.post("/api/holidays/", json={"name": "Stadtfest", "date": "2026-11-11"})
    hid = r.json()["id"]
    _book(client, test_user, "2026-11-09", "2026-11-13", "vacation")
    r = client.put(f"/api/holidays/{hid}", json={"date": "2026-11-20"})
    assert r.status_code == 200, r.text
    assert "(11.11.2026)" in (r.json().get("warning") or "")


def test_no_hint_without_absence_or_at_span_edge(db, test_user, client):
    """Keine Abwesenheit um den Tag / Feiertag am Rand der Spanne → kein Hinweis, 204."""
    _prepare(db, test_user)
    r = client.post("/api/holidays/", json={"name": "Stadtfest", "date": "2026-11-13"})
    hid = r.json()["id"]
    _book(client, test_user, "2026-11-09", "2026-11-13", "vacation")  # Fr = Rand
    r = client.delete(f"/api/holidays/{hid}")
    assert r.status_code == 204, r.text


def test_no_hint_when_day_was_worked(db, test_user, client):
    from app.models import TimeEntry
    _prepare(db, test_user)
    r = client.post("/api/holidays/", json={"name": "Stadtfest", "date": "2026-11-11"})
    hid = r.json()["id"]
    _book(client, test_user, "2026-11-09", "2026-11-13", "vacation")
    db.add(TimeEntry(user_id=test_user.id, tenant_id=DEFAULT_TENANT_ID, date=date(2026, 11, 11),
                     start_time=time(8, 0), end_time=time(12, 0), break_minutes=0))
    db.commit()
    assert absence_gaps(db, DEFAULT_TENANT_ID, {date(2026, 11, 11)}) == []


def test_state_change_names_removed_holiday(db, test_user, client):
    """Bayern → Hamburg: Fronleichnam (Do 04.06.2026) entfällt mitten im Urlaub."""
    _prepare(db, test_user)
    assert client.put("/api/admin/settings/holiday_state", json={"value": "Bayern"}).status_code == 200
    assert db.query(PublicHoliday).filter(PublicHoliday.tenant_id == DEFAULT_TENANT_ID,
                                          PublicHoliday.date == date(2026, 6, 4)).first() is not None
    _book(client, test_user, "2026-06-01", "2026-06-05", "vacation")
    assert "2026-06-04" not in _days(db, test_user)
    r = client.put("/api/admin/settings/holiday_state", json={"value": "Hamburg"})
    assert r.status_code == 200, r.text
    assert "(04.06.2026)" in (r.json().get("warning") or "")
    assert "2026-06-04" not in _days(db, test_user)


def _part_timer(client, name, **kw):
    body = dict(username=name, first_name="Tara", last_name=name.capitalize(), vacation_days=30,
                password="Kiefernzapfen-73Q-h", role="employee", first_work_day="2020-01-01", **kw)
    r = client.post("/api/admin/users", json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()["user"]


@pytest.mark.parametrize("kind", ["tagesplan", "bloecke"])
def test_part_time_neighbours_are_own_workdays(db, client, kind):
    """R4-B2-02: Mo/Mi/Fr-Kraft, Urlaub Mo–Fr, Feiertag Mi gelöscht. Di und Do
    haben kein Soll und damit keine Zeile — Nachbarn sind Mo und Fr der Person."""
    from tests.work_blocks_fixtures import block_week
    if kind == "tagesplan":
        kw = dict(weekly_hours=24, work_days_per_week=3, use_daily_schedule=True,
                  hours_monday=8, hours_tuesday=0, hours_wednesday=8, hours_thursday=0, hours_friday=8)
    else:
        kw = dict(work_blocks=block_week(mon=[("08:00", "16:00")], wed=[("08:00", "16:00")],
                                         fri=[("08:00", "16:00")]))
    u = _part_timer(client, f"tara{kind}", **kw)
    r = client.post("/api/holidays/", json={"name": "Stadtfest", "date": "2026-11-11"})
    assert r.status_code == 201, r.text
    hid = r.json()["id"]
    r = client.post("/api/absences/", json={"user_id": u["id"], "date": "2026-11-09",
                                            "end_date": "2026-11-13", "type": "vacation", "hours": 8})
    assert r.status_code == 201, r.text

    r = client.delete(f"/api/holidays/{hid}")
    assert r.status_code == 200, r.text  # 204 = kein Hinweis
    assert f"Tara {u['last_name']} (11.11.2026)" in (r.json().get("warning") or "")


def test_part_time_free_day_is_no_gap(db, client):
    """Fällt der Feiertag auf einen freien Tag der Person (Do), gibt es keine Lücke."""
    u = _part_timer(client, "taradonn", weekly_hours=24, work_days_per_week=3, use_daily_schedule=True,
                    hours_monday=8, hours_tuesday=0, hours_wednesday=8, hours_thursday=0, hours_friday=8)
    r = client.post("/api/holidays/", json={"name": "Stadtfest", "date": "2026-11-12"})
    hid = r.json()["id"]
    r = client.post("/api/absences/", json={"user_id": u["id"], "date": "2026-11-09",
                                            "end_date": "2026-11-13", "type": "vacation", "hours": 8})
    assert r.status_code == 201, r.text
    r = client.delete(f"/api/holidays/{hid}")
    assert r.status_code in (200, 204), r.text
    assert "Taradonn" not in ((r.json().get("warning") or "") if r.content else "")
