"""R1-D-02: § 4 Satz 3 ArbZG — nie länger als 6 Stunden am Stück ohne Pause.

Die Tagesprüfung (``validate_daily_break``) sah bis hierher nur Tagessumme und
Gesamtpause: ein 7-Stunden-Block wurde angenommen, sobald am selben Tag ein
zweiter Eintrag mit Abstand ≥ 15 Min stand (auch ein 5-Minuten-Eintrag).
"""
from datetime import date, time

import pytest

from app.models import TimeEntry
from app.services import break_validation_service as bvs
from app.services.break_validation_service import validate_daily_break
from tests.conftest import DEFAULT_TENANT_ID
from tests.continuous_work_cases import C_CASES, hm

D = date(2026, 3, 10)


def _blocks(case):
    return [bvs.break_block_for_new(hm(s), hm(e), b, list(segs)) for s, e, b, segs in case.blocks]


@pytest.mark.parametrize("case", C_CASES, ids=[c.id for c in C_CASES])
def test_case_table(case):
    runs = bvs.continuous_work_violations(_blocks(case))
    got = f"{bvs._hhmm(runs[0].start)}–{bvs._hhmm(runs[0].end)}" if runs else None
    assert got == case.run


def _entry(db, user, s, e, brk=0):
    entry = TimeEntry(user_id=user.id, tenant_id=DEFAULT_TENANT_ID, date=D,
                      start_time=s, end_time=e, break_minutes=brk)
    db.add(entry)
    db.commit()
    return entry


def test_short_later_entry_no_longer_covers_seven_hours(db, test_user):
    """Fall b des Audits: erst 15:00–15:05, dann 07:30–14:30 → Fehler nach Satz 3."""
    _entry(db, test_user, time(15, 0), time(15, 5))
    err = validate_daily_break(db, test_user, D, time(7, 30), time(14, 30), 0,
                               uncredited_segments=[], tenant_id=DEFAULT_TENANT_ID)
    assert err is not None
    assert "§4 Satz 3" in err
    assert "07:30–14:30" in err
    # Der Ausnahmeweg der Oberfläche erkennt die Meldung als Pausenfehler.
    assert "Pause" in err


def test_order_does_not_matter(db, test_user):
    """Fall d/e: dieselben Einträge in anderer Reihenfolge → dasselbe Ergebnis."""
    _entry(db, test_user, time(8, 0), time(14, 30))
    err = validate_daily_break(db, test_user, D, time(15, 0), time(16, 0), 0,
                               uncredited_segments=[], tenant_id=DEFAULT_TENANT_ID)
    assert err is not None and "§4 Satz 3" in err


def test_split_shift_with_real_break_passes(db, test_user):
    _entry(db, test_user, time(8, 0), time(12, 0))
    assert validate_daily_break(db, test_user, D, time(12, 30), time(17, 0), 0,
                                uncredited_segments=[], tenant_id=DEFAULT_TENANT_ID) is None


def test_satz1_message_wins_when_total_break_is_missing(db, test_user):
    """Fehlt schon die Tagespause, bleibt die bekannte Satz-1-Meldung."""
    err = validate_daily_break(db, test_user, D, time(7, 30), time(14, 30), 0,
                               uncredited_segments=[], tenant_id=DEFAULT_TENANT_ID)
    assert "30 Minuten" in err and "Satz 3" not in err


def test_waiver_mechanism_applies(db, test_user):
    """Gleiche Ausnahme wie Satz 1: Begründung ≥ 10 Zeichen lässt durch."""
    _entry(db, test_user, time(15, 0), time(15, 5))
    err = validate_daily_break(db, test_user, D, time(7, 30), time(14, 30), 0,
                               uncredited_segments=[], tenant_id=DEFAULT_TENANT_ID)
    assert bvs.break_waiver_rejection(db, DEFAULT_TENANT_ID, err, "Notfall in der Praxis") is None
    assert bvs.break_waiver_rejection(db, DEFAULT_TENANT_ID, err, None) == err
