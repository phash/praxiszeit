"""#613: ``WorkingHoursChangeCreate.rotation`` — Prüfung und Mittelspalten."""
import pytest
from pydantic import ValidationError

from app.schemas.working_hours_change import ROTATION_WITH_HOURS_DETAIL, WorkingHoursChangeCreate
from tests.work_blocks_fixtures import block_week


def _body(weeks, anchor="2026-12-14", **extra):
    return {"effective_from": "2026-12-14", "rotation": {"anchor": anchor, "weeks": weeks}, **extra}


def _hours(*mon):
    return [{"hours": [m, 0, 0, 0, 0]} for m in mon]


def test_customer_case_a_sets_mean_columns():
    c = WorkingHoursChangeCreate.model_validate(_body(_hours(5, 9.75)))
    assert c.use_daily_schedule is True
    assert c.weekly_hours == pytest.approx(7.375)
    assert c.hours_monday == pytest.approx(7.375)
    assert c.hours_tuesday == 0
    assert c.work_days_per_week == 1
    assert c.blocks is None
    assert c.rotation_json() == {"anchor": "2026-12-14", "weeks": [
        {"hours": [5.0, 0.0, 0.0, 0.0, 0.0], "blocks": None},
        {"hours": [9.75, 0.0, 0.0, 0.0, 0.0], "blocks": None}]}


def test_work_days_mean_rounds_half_up():
    weeks = [{"hours": [8, 8, 8, 8, 8]}, {"hours": [8, 8, 8, 8, 0]}]
    assert WorkingHoursChangeCreate.model_validate(_body(weeks)).work_days_per_week == 5


def test_anchor_normalised_to_monday():
    c = WorkingHoursChangeCreate.model_validate(_body(_hours(5, 9.75), anchor="2026-12-16"))
    assert c.rotation_json()["anchor"] == "2026-12-14"


@pytest.mark.parametrize("field,value", [("weekly_hours", 20), ("hours_monday", 4),
                                         ("blocks", block_week(mon=[("08:00", "12:00")]))])
def test_hours_or_blocks_next_to_rotation_rejected(field, value):
    with pytest.raises(ValidationError, match=ROTATION_WITH_HOURS_DETAIL):
        WorkingHoursChangeCreate.model_validate(_body(_hours(5, 9.75), **{field: value}))


@pytest.mark.parametrize("n", [1, 13])
def test_cycle_length_bounds(n):
    with pytest.raises(ValidationError, match="2 bis 12 Wochen"):
        WorkingHoursChangeCreate.model_validate(_body(_hours(*([5] * n))))


def test_mixed_modes_rejected():
    weeks = [{"hours": [5, 0, 0, 0, 0]}, {"blocks": block_week(mon=[("08:00", "12:00")])}]
    with pytest.raises(ValidationError, match="gleiche Art"):
        WorkingHoursChangeCreate.model_validate(_body(weeks))


def test_week_over_60_hours_rejected():
    weeks = [{"hours": [12, 12, 12, 12, 12.5]}, {"hours": [8, 0, 0, 0, 0]}]
    with pytest.raises(ValidationError, match="Woche 1.*60"):
        WorkingHoursChangeCreate.model_validate(_body(weeks))


def test_one_free_week_allowed_but_not_all():
    WorkingHoursChangeCreate.model_validate(_body(_hours(5, 0)))
    with pytest.raises(ValidationError, match="mindestens eine Woche"):
        WorkingHoursChangeCreate.model_validate(_body(_hours(0, 0)))


def test_block_weeks_derive_hours():
    weeks = [{"blocks": block_week(mon=[("07:30", "12:30")])},
             {"blocks": block_week(pause=45, mon=[("07:30", "18:00")])}]
    c = WorkingHoursChangeCreate.model_validate(_body(weeks))
    rot = c.rotation_json()
    assert rot["weeks"][0]["hours"] == [5.0, 0.0, 0.0, 0.0, 0.0]
    assert rot["weeks"][1]["hours"] == [9.75, 0.0, 0.0, 0.0, 0.0]
    assert rot["weeks"][1]["blocks"][0]["pause_minutes"] == 45
    assert c.weekly_hours == pytest.approx(7.375)


def test_block_week_rules_apply_with_week_label():
    weeks = [{"blocks": block_week(mon=[("07:32", "12:30")])}, {"blocks": block_week()}]
    with pytest.raises(ValidationError, match="Woche 1"):
        WorkingHoursChangeCreate.model_validate(_body(weeks))


def test_hours_week_needs_five_values():
    with pytest.raises(ValidationError):
        WorkingHoursChangeCreate.model_validate(_body([{"hours": [5, 0, 0]}, {"hours": [5, 0, 0, 0, 0]}]))
