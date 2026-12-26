"""R1-D-02: XLS-Import und § 4 Satz 3 ArbZG (nie länger als 6 h am Stück ohne
Pause). Die Automatik-Pause deckt Satz 3 mit ab; können die Zeilen der Datei sie
nicht tragen, übernimmt der Import den Tag nicht (wie bei Satz 1, B11)."""
from datetime import time

from app.models import TimeEntry
from app.services.break_validation_service import break_block_for_entry
from app.services.xls_import_service import (
    _day_break_minutes, _day_break_shortfall, execute_import, parse_xls,
)
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_gesamtreview_b11_xls_break import _entry, _mon, _reason, _xls
from tests.work_blocks_fixtures import MON


def test_auto_break_covers_seven_hours_before_a_short_row():
    """07:30–14:30 + 15:00–15:05: Satz 1 ist durch den Abstand gedeckt, die
    Automatik-Pause legt 15 Min in den 7-h-Block (Satz 3)."""
    rows = [(time(7, 30), time(14, 30), ()), (time(15), time(15, 5), ())]
    breaks = _day_break_minutes(rows)
    assert breaks == [15, 0]
    assert _day_break_shortfall([(*r, b) for r, b in zip(rows, breaks)]) == 0


def test_split_shift_with_real_break_gets_no_extra_pause():
    rows = [(time(8), time(12), ()), (time(12, 30), time(17), ())]
    assert _day_break_minutes(rows) == [0, 0]


def test_pause_in_a_later_row_cannot_break_an_earlier_stock_entry(db, test_user):
    """Bestand 07:30–14:30 ohne Pause, Zeile 15:00–15:20: Satz 1 ist durch den
    Abstand gedeckt, die Pause gehörte aber in den Bestand → Fehlbetrag 15 Min,
    der Tag wird übersprungen."""
    _entry(db, test_user, time(7, 30), time(14, 30))
    kept = [break_block_for_entry(db, test_user, e) for e in db.query(TimeEntry).all()]
    rows = [(time(15), time(15, 20), ())]
    breaks = _day_break_minutes(rows, kept)
    assert _day_break_shortfall([(*rows[0], breaks[0])], kept) == 15

    [row] = parse_xls(_xls((_mon(15), _mon(15, 20))), test_user.id, db)
    assert row.arbzg_warnings == [f"Wird übersprungen — {_reason(15)}."]


def test_confirm_writes_the_satz3_pause(db, test_user, test_admin):
    preview = parse_xls(_xls((_mon(7, 30), _mon(14, 30)), (_mon(15), _mon(15, 5))), test_user.id, db)
    result = execute_import(test_user.id, preview, overwrite=False, db=db, changed_by_id=test_admin.id,
                            filename="s3.xls", tenant_id=DEFAULT_TENANT_ID)
    assert result.imported == 2
    stored = [(e.start_time, e.break_minutes) for e in
              db.query(TimeEntry).filter(TimeEntry.date == MON).order_by(TimeEntry.start_time)]
    assert stored == [(time(7, 30), 15), (time(15), 0)]
