"""#613 — Befunde des Branch-Reviews (Berechnung, Migration, ArbZG)."""
import logging
from datetime import date, time, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.routers import reports
from app.schemas.working_hours_change import WorkingHoursChangeCreate, WorkingHoursChangeResponse
from app.services import calculation_service as cs, export_service
from app.models import TimeEntry
from tests.conftest import DEFAULT_TENANT_ID
from tests.rotation_fixtures import ANCHOR, rotation_row
from tests.wh_change_helpers import changes_url as url, contract_client_fixture, rows_of
from tests.work_blocks_fixtures import block_week

client = pytest.fixture(name="client")(contract_client_fixture)


# --- § 11 ArbZG: Wochenmuster im Wechsel -------------------------------------

def test_compensatory_rest_free_cycle_monday_does_not_compensate(db, test_user, test_admin, monkeypatch):
    """N = 2: Woche 1 Mo–Fr 8 h, Woche 2 Di–Fr 8 h (Montag frei). Sonntag 11.10. gearbeitet,
    der Folgemontag 12.10. ist laut Vertrag frei (Woche 2). Die Montage der Woche 1 davor
    wurden gearbeitet — das Wochenmuster (2 von 4) darf den vertraglich freien Montag nicht
    zum Ersatzruhetag machen."""
    monkeypatch.setattr(reports, "today_local", lambda: date(2026, 11, 7))
    rotation_row(db, test_user, date(2026, 9, 1), [[8] * 5, [0, 8, 8, 8, 8]], anchor=date(2026, 10, 5))
    d = date(2026, 9, 14)
    while d <= date(2026, 10, 30):
        s = cs.get_schedule_for_date(db, test_user, d)
        if d.weekday() < 5 and cs.get_daily_target_for_date(test_user, d, s) > 0:
            db.add(TimeEntry(user_id=test_user.id, tenant_id=DEFAULT_TENANT_ID, date=d,
                             start_time=time(8), end_time=time(16), break_minutes=0))
        d += timedelta(days=1)
    db.add(TimeEntry(user_id=test_user.id, tenant_id=DEFAULT_TENANT_ID, date=date(2026, 10, 11),
                     start_time=time(9), end_time=time(12), break_minutes=0))
    db.commit()
    report = reports.get_compensatory_rest(year=2026, db=db, current_user=test_admin)
    row = next(r for r in report["employees"] if r["user_id"] == str(test_user.id))
    assert [v["date"] for v in row["violations"]] == ["2026-10-11"]


# --- Lesesicherheit -----------------------------------------------------------

@pytest.mark.parametrize("bad", [float("nan"), 1e30, float("inf"), 25])
def test_non_finite_or_huge_hours_in_db_fall_back_to_mean(db, test_user, caplog, bad):
    row = rotation_row(db, test_user, ANCHOR, [[5, 0, 0, 0, 0], [9.75, 0, 0, 0, 0]])
    row.rotation = {"anchor": "2026-12-14", "weeks": [{"hours": [bad, 0, 0, 0, 0]}, {"hours": [1, 0, 0, 0, 0]}]}
    db.commit()
    with caplog.at_level(logging.WARNING):
        s = cs.get_schedule_for_date(db, test_user, ANCHOR)
    assert s.rotation is None and s.day_hours[0] == Decimal("7.375")


def test_response_outputs_unreadable_rotation_as_null(db, test_user):
    row = rotation_row(db, test_user, ANCHOR, [[5, 0, 0, 0, 0], [9.75, 0, 0, 0, 0]])
    row.rotation = "kaputt"
    db.commit()
    out = WorkingHoursChangeResponse.model_validate(row, from_attributes=True)
    assert out.rotation is None


def test_nan_hours_in_body_is_rejected_not_500():
    with pytest.raises(ValidationError):
        WorkingHoursChangeCreate.model_validate({"effective_from": "2026-12-14", "rotation": {
            "anchor": "2026-12-14", "weeks": [{"hours": [float("nan"), 0, 0, 0, 0]}, {"hours": [5, 0, 0, 0, 0]}]}})


# --- freie Blockwoche ---------------------------------------------------------

def test_free_block_week_is_allowed():
    c = WorkingHoursChangeCreate.model_validate({"effective_from": "2026-12-14", "rotation": {
        "anchor": "2026-12-14", "weeks": [{"blocks": block_week(mon=[("08:00", "16:30")], pause=30)},
                                         {"blocks": block_week()}]}})
    weeks = c.rotation_json()["weeks"]
    assert weeks[1]["hours"] == [0.0] * 5
    assert all(d["blocks"] == [] for d in weeks[1]["blocks"])
    assert c.weekly_hours == pytest.approx(4.0)


def test_all_block_weeks_free_still_rejected():
    with pytest.raises(ValidationError, match="mindestens eine Woche"):
        WorkingHoursChangeCreate.model_validate({"effective_from": "2026-12-14", "rotation": {
            "anchor": "2026-12-14", "weeks": [{"blocks": block_week()}, {"blocks": block_week()}]}})


# --- Vorschau: § 3-Hinweise im Tagesmodus ------------------------------------

def test_preview_hours_mode_notices(db, test_user, client):
    rot = {"anchor": "2026-12-14", "weeks": [{"hours": [10.5, 0, 0, 0, 0]}, {"hours": [9.75] * 5}]}
    p = client.post(f"{url(test_user)}/preview", json={"effective_from": "2026-12-14", "rotation": rot}).json()
    notices = p["block_break_notices"]
    assert any(n.startswith("Woche 1, Mo: Tagessoll 10:30 h – geplanter Verstoß") for n in notices)
    assert any(n.startswith("Woche 2, Wochensoll 48:45 h") for n in notices)


# --- Löschen der einzigen Zeile im Wechsel ----------------------------------

def test_deleting_only_rotation_row_is_blocked(db, test_user, client):
    rotation_row(db, test_user, ANCHOR, [[5, 0, 0, 0, 0], [9.75, 0, 0, 0, 0]])
    rows = rows_of(db, test_user)
    assert len(rows) == 1
    d = client.request("DELETE", f"{url(test_user)}/{rows[0].id}")
    assert d.status_code == 400
    assert "einzige erfasste Arbeitszeit-Änderung" in d.json()["detail"]


# --- „Meine Arbeitszeit": laufende Woche auch im Verlauf ----------------------

def test_history_row_marks_todays_cycle_week(db, test_user):
    from app.services.work_schedule_service import build_my_work_schedule
    rotation_row(db, test_user, ANCHOR, [[8] * 5, [4] * 5])
    out = build_my_work_schedule(db, test_user, date(2026, 12, 22))  # Woche 2
    assert out["history"][0]["rotation"]["current_week"] == 1


# --- Rundung: kaufmännisch, Zwilling zum Frontend ----------------------------

@pytest.mark.parametrize("value, text", [
    (30.125, "30,13"), (7.625, "7,63"), (7.375, "7,38"), (0.285, "0,29"), (4.083333, "4,08"),
    (8, "8,0"), (8.25, "8,25"), (1e-7, "0,0"), (-0.0, "0,0"), (36.875, "36,88"),
])
def test_de_hours_exact_half_up(value, text):
    assert export_service._de_hours_exact(value) == text


# --- Wechsel schon zu Beginn des Berichtszeitraums ---------------------------

def test_history_names_rotation_valid_at_period_start(db, test_user):
    rotation_row(db, test_user, date(2026, 11, 2), [[8, 8, 8, 8, 2], [8, 8, 8, 2, 0]], anchor=ANCHOR)
    segs = cs.weekly_hours_segments(db, test_user, date(2026, 12, 1), date(2026, 12, 31))
    assert len(segs) == 1
    assert export_service.format_weekly_hours_history(segs, compact=True) == (
        "Ø 30,0 h im Wechsel über 2 Wochen ab 01.12.2026 (Woche 1 ab 14.12.2026): Woche 1 34,0 h, Woche 2 26,0 h")
    from app.schemas.reports import WeeklyHoursChangeInPeriod
    base = WeeklyHoursChangeInPeriod.base_rotation(segs)
    assert base.rotation["anchor"] == "2026-12-14" and str(base.effective_from) == "2026-12-01"


def test_history_without_rotation_single_segment_stays_empty(db, test_user):
    segs = cs.weekly_hours_segments(db, test_user, date(2026, 12, 1), date(2026, 12, 31))
    assert export_service.format_weekly_hours_history(segs) == ""
    from app.schemas.reports import WeeklyHoursChangeInPeriod
    assert WeeklyHoursChangeInPeriod.base_rotation(segs) is None
