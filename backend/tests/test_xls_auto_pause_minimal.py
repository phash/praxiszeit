"""R4-D-02: XLS-Automatikpause = kleinste Pause, die die §4-Prüfung der
manuellen Wege besteht.

Der Bedarf wurde aus der Zeit OHNE Automatik-Pause bestimmt: bei 9:01–9:30 h
Spanne zog der Import 45 Min ab, obwohl nach Abzug von 30 Min höchstens 9 h
Arbeit bleiben (§ 4 S. 1 i. V. m. § 2 Abs. 1 ArbZG). Ebenso 6:01–6:30 h: 15 Min
genügen bis 6:15 (Satz 3, Mindeststück nach Satz 2), danach Spanne − 6 h.
"""
from datetime import date, time

import pytest

from app.services.break_validation_service import validate_daily_break
from app.services.xls_import_service import _calc_break_minutes
from tests.conftest import DEFAULT_TENANT_ID


def _end(minutes: int) -> time:
    total = 8 * 60 + minutes
    return time(total // 60, total % 60)


CASES = [  # Spanne (Minuten) → Automatikpause
    (6 * 60, 0),
    (6 * 60 + 1, 15),
    (6 * 60 + 15, 15),
    (6 * 60 + 16, 16),
    (6 * 60 + 30, 30),
    (9 * 60, 30),
    (9 * 60 + 1, 30),
    (9 * 60 + 15, 30),
    (9 * 60 + 30, 30),
    (9 * 60 + 31, 31),
    (9 * 60 + 44, 44),
    (9 * 60 + 45, 45),
    (9 * 60 + 50, 45),
]


@pytest.mark.parametrize("span, expected", CASES)
def test_auto_pause_is_minimal(span, expected):
    assert _calc_break_minutes(time(8, 0), _end(span), []) == expected


@pytest.mark.parametrize("span, expected", CASES)
def test_auto_pause_passes_manual_check_and_one_minute_less_fails(db, test_user, span, expected):
    day = date(2026, 3, 2)

    def check(b):
        return validate_daily_break(db, test_user, day, time(8, 0), _end(span), b,
                                    uncredited_segments=[], tenant_id=DEFAULT_TENANT_ID)

    assert check(expected) is None
    if expected:
        assert check(expected - 1) is not None
