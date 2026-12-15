"""Review 2026-12: Migration 078 darf an kaputten Blockwochen nicht abbrechen.

Die App haelt strukturell kaputte ``blocks``/``work_blocks`` aus
(``calculation_service._parsed_blocks``: "keine Bloecke" + Log-Warnung,
``test_broken_work_blocks_robust.py``). ``derive`` in 078 warf dagegen
KeyError/TypeError/ValueError -> ``upgrade()`` bricht ab, das Update auf
1.26.1+ bleibt haengen. Kaputte Wochen werden wie "nicht aus Bloecken" behandelt
(Zeile bleibt unveraendert).
"""
import importlib.util
from decimal import Decimal
from pathlib import Path

import pytest

_MIG = next((Path(__file__).resolve().parents[1] / "alembic" / "versions").glob("*-078_exact_soll_minutes.py"))
_spec = importlib.util.spec_from_file_location("mig078", _MIG)
mig078 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mig078)


def _day(blocks, pause=0):
    return {"blocks": blocks, "pause_minutes": pause}


_OK = {"start": "08:00", "end": "12:05"}


@pytest.mark.parametrize("week", [
    [_day([{"start": "08:00"}])] + [_day([_OK])] * 4,             # Block ohne end
    [_day({"start": "08:00", "end": "12:00"})] + [_day([_OK])] * 4,  # blocks als Objekt
    [_day([{"start": "08:00:00", "end": "12:00"}])] + [_day([_OK])] * 4,  # HH:MM:SS
    [_day(["08:00-12:00"])] + [_day([_OK])] * 4,                  # Block als Text
    [_day([{"start": None, "end": "12:00"}])] + [_day([_OK])] * 4,  # start null
    [_day([{"start": "ab:cd", "end": "12:00"}])] + [_day([_OK])] * 4,
    "{kein json",                                                 # kaputtes JSON
])
def test_derive_returns_none_for_broken_weeks(week):
    assert mig078.derive(week) is None


def test_derive_still_computes_a_valid_week():
    hours = mig078.derive([_day([_OK])] * 5)
    assert hours == [Decimal("4.083333")] * 5
