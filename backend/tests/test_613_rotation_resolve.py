"""#613: Auflösung der Zykluswoche in ``get_schedule_for_date``."""
import logging
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.services import calculation_service as cs
from app.services import work_blocks_service as wbs
from tests.rotation_fixtures import ANCHOR, rotation_row
from tests.work_blocks_fixtures import block_week

A1 = [5, 0, 0, 0, 0]
A2 = [9.75, 0, 0, 0, 0]


def _target(db, user, d):
    return cs.get_daily_target_for_date(user, d, cs.get_schedule_for_date(db, user, d))


@pytest.mark.parametrize("n", [2, 3, 12])
def test_week_k_of_n_uses_its_own_hours(db, test_user, n):
    weeks = [[k + 1, 0, 0, 0, 0] for k in range(n)]
    rotation_row(db, test_user, ANCHOR, weeks)
    for k in range(n):
        assert _target(db, test_user, ANCHOR + timedelta(weeks=k)) == Decimal(k + 1)
    # nach einem vollen Zyklus wieder Woche 1
    assert _target(db, test_user, ANCHOR + timedelta(weeks=n)) == Decimal(1)


def test_year_change_counts_days_not_iso_weeks(db, test_user):
    rotation_row(db, test_user, ANCHOR, [A1, A2])
    # 14.12. W1, 21.12. W2, 28.12. (KW 53) W1, 04.01.2027 (KW 1) W2
    assert _target(db, test_user, date(2026, 12, 28)) == Decimal("5")
    assert _target(db, test_user, date(2027, 1, 4)) == Decimal("9.75")
    assert cs.get_schedule_for_date(db, test_user, date(2027, 1, 4)).rotation.week == 1


def test_date_before_anchor_runs_backwards(db, test_user):
    rotation_row(db, test_user, date(2026, 12, 1), [A1, A2, [1, 0, 0, 0, 0]])
    # Woche vor dem Stichtag (07.12.) = letzte Zykluswoche
    s = cs.get_schedule_for_date(db, test_user, date(2026, 12, 7))
    assert s.rotation.week == 2
    assert s.day_hours[0] == Decimal("1")


def test_effective_from_mid_week_keeps_anchor_week(db, test_user):
    # gültig ab Mittwoch 16.12., Woche 1 beginnt Montag 14.12.
    rotation_row(db, test_user, date(2026, 12, 16), [[0, 0, 4, 0, 0], [0, 0, 8, 0, 0]])
    assert _target(db, test_user, date(2026, 12, 16)) == Decimal("4")
    assert _target(db, test_user, date(2026, 12, 23)) == Decimal("8")


def test_mean_stays_in_weekly_hours_and_work_days(db, test_user):
    rotation_row(db, test_user, ANCHOR, [[8, 8, 8, 8, 2], [8, 8, 8, 8, 0]])
    s = cs.get_schedule_for_date(db, test_user, ANCHOR + timedelta(weeks=1))
    assert s.weekly_hours == Decimal("33")
    assert s.work_days_per_week == 5  # (5 + 4) / 2 = 4,5 → kaufmännisch gerundet 5
    assert s.use_daily_schedule is True
    assert s.rotation.mean_day_hours[4] == Decimal("1")
    assert s.day_hours[4] == Decimal("0")


def test_blocks_per_cycle_week(db, test_user):
    w1 = block_week(mon=[("07:30", "12:30")])
    w2 = block_week(mon=[("07:30", "18:00")], pause=45)
    rotation_row(db, test_user, ANCHOR, [A1, A2], weeks_blocks=[w1, w2])
    s1 = cs.get_schedule_for_date(db, test_user, ANCHOR)
    s2 = cs.get_schedule_for_date(db, test_user, ANCHOR + timedelta(weeks=1))
    assert s1.blocks[0] == ((450, 750),)
    assert s2.blocks[0] == ((450, 1080),)
    assert s2.block_pauses[0] == 45


def test_block_week_without_any_block_is_a_closed_week_not_unclamped(db, test_user):
    """Eine Blockwoche ganz ohne Blöcke heißt „laut Vertrag frei" (0 h), nicht „nicht kappen"."""
    from app.services import work_window_service as wws
    w1 = block_week(mon=[("08:00", "13:00")])
    w2 = block_week()
    rotation_row(db, test_user, ANCHOR, [A1, [0, 0, 0, 0, 0]], weeks_blocks=[w1, w2])
    assert wws.credit_blocks(db, test_user, ANCHOR + timedelta(weeks=1)) == []
    assert wws.credit_blocks(db, test_user, ANCHOR) == [(480, 780)]


def test_broken_rotation_json_falls_back_to_mean(db, test_user, caplog):
    row = rotation_row(db, test_user, ANCHOR, [A1, A2])
    row.rotation = {"anchor": "kaputt", "weeks": []}
    db.commit()
    with caplog.at_level(logging.WARNING):
        s = cs.get_schedule_for_date(db, test_user, ANCHOR)
    assert s.rotation is None
    assert s.day_hours[0] == Decimal("7.375")
    assert any("Wechsel" in r.getMessage() for r in caplog.records)


def test_without_rotation_schedule_rotation_is_none(db, test_user):
    assert cs.get_schedule_for_date(db, test_user, ANCHOR).rotation is None


def test_vacation_reference_daily_target_uses_cycle(db, test_user):
    rotation_row(db, test_user, ANCHOR, [[8, 8, 8, 8, 8], [10, 10, 0, 0, 0]])
    s = cs.get_schedule_for_date(db, test_user, ANCHOR)
    # Zyklus 60 h auf 7 Tage mit Soll
    assert cs._vacation_reference_daily_target(db, test_user, 2026, schedule=s) == Decimal("8.57")


def test_rotation_key_equal_for_anchor_shifted_by_whole_cycles():
    def rot(anchor):
        return wbs.parse_rotation({"anchor": anchor.isoformat(),
                                   "weeks": [{"hours": A1, "blocks": None}, {"hours": A2, "blocks": None}]})
    assert wbs.rotation_key(rot(ANCHOR)) == wbs.rotation_key(rot(ANCHOR + timedelta(weeks=4)))
    assert wbs.rotation_key(rot(ANCHOR)) != wbs.rotation_key(rot(ANCHOR + timedelta(weeks=1)))


def test_rotation_key_reduces_to_smallest_period():
    two = wbs.parse_rotation({"anchor": "2026-12-14", "weeks": [{"hours": A1}, {"hours": A2}]})
    four = wbs.parse_rotation({"anchor": "2026-12-14",
                               "weeks": [{"hours": A1}, {"hours": A2}, {"hours": A1}, {"hours": A2}]})
    assert wbs.rotation_key(two) == wbs.rotation_key(four)


def test_rotation_json_round_trip():
    raw = {"anchor": "2026-12-14", "weeks": [{"hours": [5.0, 0, 0, 0, 0], "blocks": None},
                                            {"hours": [9.75, 0, 0, 0, 0], "blocks": block_week(mon=[("08:00", "12:00")])}]}
    rot = wbs.parse_rotation(raw)
    assert wbs.parse_rotation(wbs.rotation_to_json(rot)) == rot
