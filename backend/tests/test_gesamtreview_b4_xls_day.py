"""Gesamtreview 1.20 (B4): XLS-Import rechnet je TAG statt je Zeile.

1. Die Vorschau zählt einen Bestandseintrag, den eine SPÄTERE Zeile derselben
   Datei überschreibt, für die früheren Zeilen des Tages nicht mehr mit in §3/§4
   (bis hierher wurde ``replaced_ids`` erst beim Erreichen der überschreibenden
   Zeile gefüllt).
2. Die Automatik-Pause gilt dem Tag (#499: §4 ist eine Tagesprüfung) — alle
   Zeilen des Tages plus der nicht überschriebene Bestand, dieselbe Regel wie
   ``validate_daily_break`` (``daily_break_figures``); der fehlende Rest steht an
   der längsten Zeile. Vorschau und ``/confirm`` rechnen gleich, ``/confirm``
   übernimmt die Pause nicht vom Client (Spec 7.4).
3. §5 misst zwischen Arbeitstagen (wie ``rest_time_service``): Ende des letzten
   Arbeitstags davor gegen den ersten Beginn des Tages — nie gegen die Vorzeile
   desselben Tages (geteilter Dienst).
"""
from datetime import date, time

from app.models import TimeEntry, TimeEntryAuditLog
from app.services.xls_import_service import (
    CREDIT_OVERRIDE_IMPORT_NOTE, ImportedEntry, execute_import, parse_xls,
)
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_xls_import_service import _dt, _make_data_row, _make_xls_bytes
from tests.work_blocks_fixtures import K_BLOCKS, MON, legacy_week

HEADER = ["Datum", "Tag", "Total", "Ein", "Aus", "Tagesnotiz"]
SUN = date(2026, 5, 31)


def _xls(*rows):
    return _make_xls_bytes([HEADER, *[_make_data_row(a, b) for a, b in rows]])


def _mon(h, m=0):
    return _dt(2026, 6, 1, h, m)


def _entry(db, user, start, end, *, day=MON, **kw):
    e = TimeEntry(tenant_id=DEFAULT_TENANT_ID, user_id=user.id, date=day, start_time=start,
                  end_time=end, break_minutes=kw.pop("break_minutes", 0), **kw)
    db.add(e)
    db.commit()
    return e


def _row(start, end, *, break_minutes=0, day=MON, **kw):
    return ImportedEntry(date=day, start_time=start, end_time=end, break_minutes=break_minutes,
                         note=None, has_conflict=False, arbzg_warnings=[], **kw)


def _run(db, user, admin, rows, overwrite=False):
    return execute_import(user.id, rows, overwrite=overwrite, db=db, changed_by_id=admin.id,
                          filename="b4.xls", tenant_id=DEFAULT_TENANT_ID)


def _hard(row):
    """Die harten §3/§4-Meldungen der Vorschau (die weichen Anwesenheits-Hinweise
    beginnen ebenfalls mit „§3/§4 ArbZG:", nennen aber keine Netto-Arbeitszeit)."""
    return [w for w in row.arbzg_warnings if "Netto-Arbeitszeit" in w]


def _rest(row):
    return [w for w in row.arbzg_warnings if w.startswith("§5")]


# ── Punkt 1: ein später überschriebener Bestandseintrag zählt auch vorher nicht ──

def test_first_row_ignores_an_entry_a_later_row_replaces(db, test_user):
    """Bestand 08:00–12:00 und 12:00–19:00; der Re-Import kürzt den Nachmittag auf
    12:00–16:00. Die Vormittagszeile darf den alten Nachmittag (7 h) nicht mehr in
    ihre Tagessumme nehmen — er wird von der zweiten Zeile ersetzt („11.0h")."""
    _entry(db, test_user, time(8), time(12))
    _entry(db, test_user, time(12), time(19))
    rows = parse_xls(_xls((_mon(8), _mon(12)), (_mon(12), _mon(16))), test_user.id, db)
    assert [r.has_conflict for r in rows] == [True, True]
    assert _hard(rows[0]) == [], rows[0].arbzg_warnings
    assert _hard(rows[1]) == [], rows[1].arbzg_warnings


def test_first_row_presence_ignores_an_entry_a_later_row_replaces(db, test_user):
    """Dieselbe Menge für die Anwesenheit: der alte Abend (gestempelt bis 23:00,
    angerechnet bis 17:15) eines später ersetzten Eintrags darf keinen
    Tageshinweis „laut Stempel 15:00 h" auslösen."""
    test_user.work_blocks = legacy_week(mon=("08:00", "17:00"))
    db.commit()
    _entry(db, test_user, time(8), time(12))
    _entry(db, test_user, time(12), time(17, 15), raw_end_time=time(23), clamp_grace_minutes=15)
    rows = parse_xls(_xls((_mon(8), _mon(12)), (_mon(12), _mon(16))), test_user.id, db)
    assert [r.has_conflict for r in rows] == [True, True]
    assert not any("Laut Stempel" in w for w in rows[0].arbzg_warnings), rows[0].arbzg_warnings


# ── Punkt 2a: Automatik-Pause je Tag ─────────────────────────────────────────

def test_preview_auto_pause_covers_the_day_not_each_row(db, test_user):
    """08:00–11:00 + 11:05–15:30: einzeln unter 6 h, zusammen 7:25 h mit einem
    Abstand unter 15 Min (keine Pause). Bisher je Zeile 0 → der Tag stand ohne
    Pause da; jetzt 30 Min an der längeren Zeile."""
    rows = parse_xls(_xls((_mon(8), _mon(11)), (_mon(11, 5), _mon(15, 30))), test_user.id, db)
    assert [r.break_minutes for r in rows] == [0, 30]
    assert [r.net_hours for r in rows] == [3.0, 3.916667]  # #592: 235 Min, bis 1.26 3,92
    assert not any(_hard(r) for r in rows), [r.arbzg_warnings for r in rows]


def test_preview_auto_pause_counts_the_gap_between_rows(db, test_user):
    """06:30–12:45 (6:15 h) + 13:15–16:00: der Abstand von 30 Min deckt die
    Pausenpflicht des Tages (9 h → 30 Min) schon. Je Zeile zog der Import für die
    erste Zeile zusätzlich 30 Min ab (Doppelabzug).

    R1-D-02: die erste Zeile läuft 6:15 h am Stück (§ 4 Satz 3) — sie bekommt
    einen Abschnitt von 15 Min, keine 30; Satz 1 bleibt durch den Abstand gedeckt."""
    rows = parse_xls(_xls((_mon(6, 30), _mon(12, 45)), (_mon(13, 15), _mon(16))), test_user.id, db)
    assert [r.break_minutes for r in rows] == [15, 0]
    assert [r.net_hours for r in rows] == [6.0, 2.75]
    assert not any(_hard(r) for r in rows)


def test_preview_auto_pause_rest_goes_to_the_longest_row(db, test_user):
    """07:00–11:45 + 12:15–17:00 (je 4:45 h, Abstand 30): Tag 9:30 h → 45 Min
    Bedarf, 30 gedeckt → Rest 15 an der ersten der beiden gleich langen Zeilen.
    (#540 A1-07: bis dahin 2 × 6:30 h — ein Tag über 10 h wird nicht mehr übernommen.)"""
    rows = parse_xls(_xls((_mon(7), _mon(11, 45)), (_mon(12, 15), _mon(17))), test_user.id, db)
    assert [r.break_minutes for r in rows] == [15, 0]


def test_preview_auto_pause_includes_kept_entries_of_the_day(db, test_user):
    """Bestand 08:00–11:00 ohne Pause bleibt stehen (anderer Beginn); die Zeile
    11:00–15:30 macht den Tag zu 7:30 h am Stück → 30 Min an der Importzeile."""
    _entry(db, test_user, time(8), time(11))
    [row] = parse_xls(_xls((_mon(11), _mon(15, 30))), test_user.id, db)
    assert row.has_conflict is False
    assert row.break_minutes == 30
    assert _hard(row) == []


def test_confirm_auto_pause_per_day_with_blocks(db, test_user, test_admin):
    """``/confirm`` rechnet an Tagen mit Blöcken selbst — ebenfalls je Tag."""
    test_user.work_blocks = legacy_week(mon=("07:00", "17:00"))
    db.commit()
    _run(db, test_user, test_admin, [_row(time(8), time(11)), _row(time(11, 5), time(15, 30))])
    stored = db.query(TimeEntry).order_by(TimeEntry.start_time).all()
    assert [e.break_minutes for e in stored] == [0, 30]


def test_confirm_does_not_take_the_break_from_the_client(db, test_user, test_admin):
    """Spec 7.4: ``/confirm`` übernimmt die Pause nicht vom Client — auch an Tagen
    ohne Blöcke (bisher dort ungeprüft übernommen)."""
    _run(db, test_user, test_admin, [
        _row(time(8), time(11), break_minutes=0), _row(time(11, 5), time(15, 30), break_minutes=0),
        _row(time(8), time(17), break_minutes=0, day=date(2026, 6, 2)),
    ])
    stored = db.query(TimeEntry).order_by(TimeEntry.date, TimeEntry.start_time).all()
    assert [e.break_minutes for e in stored] == [0, 30, 30]


def test_confirm_matches_the_preview(db, test_user, test_admin):
    """Unveränderte Vorschau → dieselben Pausen in der Datenbank, das Protokoll
    nennt die gespeicherte Pause."""
    xls = _xls((_mon(7), _mon(11, 45)), (_mon(12, 15), _mon(17)))  # #540: ≤ 10 h
    preview = parse_xls(xls, test_user.id, db)
    _run(db, test_user, test_admin, preview)
    stored = db.query(TimeEntry).order_by(TimeEntry.start_time).all()
    assert [e.break_minutes for e in stored] == [r.break_minutes for r in preview] == [15, 0]
    logs = {
        l.time_entry_id: l.new_break_minutes
        for l in db.query(TimeEntryAuditLog).filter(TimeEntryAuditLog.action == "create").all()
    }
    assert [logs[e.id] for e in stored] == [15, 0]


def test_confirm_keeps_skipped_conflicts_in_the_day(db, test_user, test_admin):
    """Ohne „überschreiben" bleibt der Bestand stehen und zählt für die Tages-Pause
    der neuen Zeile mit: Bestand 08:00–11:00 (Zeile übersprungen) + neue Zeile
    11:00–15:30 → 30 Min an der neuen Zeile."""
    _entry(db, test_user, time(8), time(11))
    result = _run(db, test_user, test_admin, [_row(time(8), time(10)), _row(time(11), time(15, 30))])
    assert (result.imported, result.skipped) == (1, 1)
    new = db.query(TimeEntry).filter(TimeEntry.start_time == time(11)).one()
    assert new.break_minutes == 30


def test_confirm_overwrite_logs_old_and_new_break(db, test_user, test_admin):
    """Die Protokollzeile entsteht erst mit der Tages-Pause — ``new_break_minutes``
    geht in den Manipulationsschutz (#121) ein, die Zeile muss danach prüfbar sein."""
    from app.core.audit_integrity import verify_row

    _entry(db, test_user, time(8), time(17), break_minutes=45)
    _run(db, test_user, test_admin, [_row(time(8), time(16))], overwrite=True)
    log = db.query(TimeEntryAuditLog).filter(TimeEntryAuditLog.action == "update").one()
    assert (log.old_break_minutes, log.new_break_minutes) == (45, 30)
    assert all(verify_row(l) for l in db.query(TimeEntryAuditLog).all())


# ── Punkt 2b: §5 zwischen Arbeitstagen ───────────────────────────────────────

def test_split_shift_gets_no_rest_time_warning(db, test_user):
    """Geteilter Dienst 08:00–12:00 + 14:00–18:00: die zweite Zeile verglich §5
    mit dem Ende der ersten (2 h) — das ist eine Pause, keine Ruhezeit."""
    rows = parse_xls(_xls((_mon(8), _mon(12)), (_mon(14), _mon(18))), test_user.id, db)
    assert [_rest(r) for r in rows] == [[], []]


def test_rest_time_is_reported_once_per_day(db, test_user):
    """Vortag bis 23:00, geteilter Dienst ab 07:00: §5 (8 h) einmal an der ersten
    Zeile des Tages — die zweite wiederholt ihn nicht."""
    _entry(db, test_user, time(15), time(23), day=SUN)
    rows = parse_xls(_xls((_mon(7), _mon(11)), (_mon(11, 30), _mon(15))), test_user.id, db)
    assert [len(_rest(r)) for r in rows] == [1, 0]
    assert _rest(rows[0])[0].startswith("§5 ArbZG: Ruhezeit 8:00 h"), rows[0].arbzg_warnings


def test_rest_time_uses_the_last_end_of_the_previous_day(db, test_user):
    """Der Vortag endet mit einem Bestandseintrag, der nicht in der Datei steht
    (19:00–23:00): §5 misst ab 23:00, nicht ab dem Ende der Vortagszeile der
    Datei (12:00)."""
    _entry(db, test_user, time(19), time(23), day=SUN)
    rows = parse_xls(_xls((_dt(2026, 5, 31, 8, 0), _dt(2026, 5, 31, 12, 0)), (_mon(8), _mon(12))),
                     test_user.id, db)
    assert _rest(rows[1]) and _rest(rows[1])[0].startswith("§5 ArbZG: Ruhezeit 9:00 h"), rows[1].arbzg_warnings


def test_rest_time_ignores_a_replaced_entry_of_the_previous_day(db, test_user):
    """Ein Vortagseintrag, den die Datei überschreibt (früher Feierabend statt
    23:00), zählt für §5 nicht mehr."""
    _entry(db, test_user, time(15), time(23), day=SUN)
    rows = parse_xls(_xls((_dt(2026, 5, 31, 15, 0), _dt(2026, 5, 31, 18, 0)), (_mon(7), _mon(12))),
                     test_user.id, db)
    assert rows[0].has_conflict is True
    assert _rest(rows[1]) == [], rows[1].arbzg_warnings


# ── Review-Nachzug B4 ─────────────────────────────────────────────────────────

def _presence(row):
    """Die weichen Tages-Hinweise zur Anwesenheit laut Stempel (Spec 8.3)."""
    return [w for w in row.arbzg_warnings if "Laut Stempel" in w or "Ruhepause" in w]


def test_presence_hints_see_the_whole_day(db, test_user):
    """08:00–11:00 + 11:05–14:10 + 14:15–17:45 ohne Blöcke: der Tag bekommt seine
    45 Min an der letzten (längsten) Zeile. Die zweite Zeile meldete über den bis
    dahin gelesenen Teil des Tages (6:05 h, ohne Pause) „ohne ausreichende
    erfasste Ruhepause" — obwohl der Tag die Pause bekommt.

    R1-D-02: nach 6:05 h am Stück (Zeile 2) braucht es schon dort einen
    Abschnitt (§ 4 Satz 3) — 15 Min an Zeile 2, der Rest an Zeile 3. R4-D-02: die
    kleinste Pause, nach der höchstens 9 h Arbeit bleiben (9:35 h − 35 Min), nicht 45."""
    rows = parse_xls(
        _xls((_mon(8), _mon(11)), (_mon(11, 5), _mon(14, 10)), (_mon(14, 15), _mon(17, 45))),
        test_user.id, db,
    )
    assert [r.break_minutes for r in rows] == [0, 15, 20]
    assert [_presence(r) for r in rows] == [[], [], []], [r.arbzg_warnings for r in rows]


def test_presence_hints_are_reported_once_at_the_last_row(db, test_user):
    """Blöcke 08:00–12:00 + 15:00–18:00, gestempelt 08:00–11:00, 11:05–14:30 und
    14:35–18:00: angerechnet 7:25 h, die Lücke deckt §4 — laut Stempel 9:50 h
    ohne Pause. Der Hinweis gilt dem Tag und steht einmal an der letzten Zeile
    (bisher schon an der zweiten, über die ersten beiden Zeilen)."""
    test_user.work_blocks = K_BLOCKS
    db.commit()
    rows = parse_xls(
        _xls((_mon(8), _mon(11)), (_mon(11, 5), _mon(14, 30)), (_mon(14, 35), _mon(18))),
        test_user.id, db,
    )
    assert [r.break_minutes for r in rows] == [0, 0, 0]
    assert [len(_presence(r)) for r in rows] == [0, 0, 1], [r.arbzg_warnings for r in rows]
    assert _presence(rows[2])[0].startswith("§4 ArbZG: Durchgehend über die Lücke")


def test_auto_pause_never_exceeds_the_row(db, test_user, test_admin):
    """Bestand 08:00–13:50 ohne Pause bleibt stehen, die Datei bringt 13:50–14:10.
    Der Tag (6:10 h) braucht 30 Min — die 20-Minuten-Zeile trägt höchstens 20
    (danach 5:50 h, keine Pausenpflicht mehr). Bisher standen bis zu 45 Min Pause
    an einem 20-Minuten-Eintrag (§16-Beleg mit einer Pause, die nicht
    hineinpasst). Bleibt dagegen ein Rest, übernimmt der Import den Tag nicht
    (Gesamtreview B11, ``test_gesamtreview_b11_xls_break.py``)."""
    # R1-D-02: zuerst § 4 Satz 3 (15 Min). R4-D-02: danach bleiben 5:55 h Arbeit,
    # Satz 1 verlangt nichts mehr — die kleinste ausreichende Pause sind 15 Min.
    _entry(db, test_user, time(8), time(13, 50))
    [row] = parse_xls(_xls((_mon(13, 50), _mon(14, 10))), test_user.id, db)
    assert row.has_conflict is False
    assert row.break_minutes == 15
    assert _hard(row) == [], row.arbzg_warnings

    _run(db, test_user, test_admin, [row])
    new = db.query(TimeEntry).filter(TimeEntry.start_time == time(13, 50)).one()
    assert new.break_minutes == 15


def test_auto_pause_spreads_over_rows_longest_first(db, test_user):
    """Bestand 08:00–17:00 + Zeilen 17:00–17:20 und 17:20–17:50: der Tag braucht
    45 Min, keine Zeile trägt sie allein. Verteilt längste zuerst, jedes Stück
    mindestens 15 Min (§4 Satz 2), zusammen genau der Bedarf.

    R1-D-02: der Bestand läuft 9 h am Stück ohne Pause (§ 4 Satz 3) — die
    Zeilen danach können das nicht heilen, der Tag wird übersprungen. Die
    Verteilung nach Satz 1 selbst bleibt dieselbe."""
    from app.services.break_validation_service import break_block_for_entry
    from app.services.xls_import_service import _satz1_break_minutes
    stock = _entry(db, test_user, time(8), time(17))
    day = [(time(17), time(17, 20), ()), (time(17, 20), time(17, 50), ())]
    assert _satz1_break_minutes(day, [break_block_for_entry(db, test_user, stock)]) == [15, 30]
    rows = parse_xls(_xls((_mon(17), _mon(17, 20)), (_mon(17, 20), _mon(17, 50))), test_user.id, db)
    assert [r.break_minutes for r in rows] == [0, 0]
    assert all(r.arbzg_warnings[0].startswith("Wird übersprungen — die Pause nach § 4 ArbZG")
               for r in rows), [r.arbzg_warnings for r in rows]


def test_auto_pause_skips_rows_shorter_than_a_break_section(db, test_user):
    """Eine Zeile unter 15 Min kann keinen Pausenabschnitt tragen (§4 Satz 2):
    Bestand 08:00–17:00 + Zeile 17:00–17:10 → keine Pause; es fehlen 45 Min, der
    Import übernimmt den Tag nicht (Gesamtreview B11)."""
    _entry(db, test_user, time(8), time(17))
    [row] = parse_xls(_xls((_mon(17), _mon(17, 10))), test_user.id, db)
    assert row.break_minutes == 0
    assert row.arbzg_warnings == [
        "Wird übersprungen — die Pause nach § 4 ArbZG lässt sich mit den Zeilen dieses "
        "Tages nicht abziehen (es fehlen 45 Min). Bitte den Tag von Hand erfassen."
    ]


def test_confirm_reports_a_break_adjusted_by_a_kept_conflict(db, test_user, test_admin):
    """Ohne „überschreiben" bleibt der Bestand 08:00–11:00 stehen (die Vorschau
    rechnete ihn als ersetzt: 08:00–10:00 + 11:00–15:30 → Abstand 60 Min, keine
    Pause). Gespeichert sind 30 Min — das Ergebnis nennt die Abweichung, statt
    still von der Vorschau abzuweichen."""
    _entry(db, test_user, time(8), time(11))
    preview = parse_xls(_xls((_mon(8), _mon(10)), (_mon(11), _mon(15, 30))), test_user.id, db)
    assert [r.break_minutes for r in preview] == [0, 0]
    result = _run(db, test_user, test_admin, preview)
    new = db.query(TimeEntry).filter(TimeEntry.start_time == time(11)).one()
    assert new.break_minutes == 30
    assert "01.06.2026 11:00: Pause an den Tag angepasst (0 → 30 Min) – Einträge, die stehen " \
           "bleiben (z. B. nicht überschriebene Konflikte), zählen für die Tagespause mit." \
           in result.warnings, result.warnings


def test_confirm_with_overwrite_reports_no_adjustment(db, test_user, test_admin):
    """Mit „überschreiben" speichert ``/confirm``, was die Vorschau zeigt — kein
    Anpassungshinweis."""
    _entry(db, test_user, time(8), time(11))
    preview = parse_xls(_xls((_mon(8), _mon(10)), (_mon(11), _mon(15, 30))), test_user.id, db)
    result = _run(db, test_user, test_admin, preview, overwrite=True)
    stored = db.query(TimeEntry).order_by(TimeEntry.start_time).all()
    assert [e.break_minutes for e in stored] == [r.break_minutes for r in preview] == [0, 0]
    assert not any("Pause an den Tag angepasst" in w for w in result.warnings), result.warnings


def test_rest_time_ignores_a_row_confirm_skips(db, test_user):
    """Vortag bis 23:00; die Zeile 09:00–08:00 überspringt ``/confirm`` (Ende vor
    Beginn), der gespeicherte Tag beginnt um 10:00 — 11 h Ruhezeit, kein §5. Die
    übersprungene Zeile trug bisher „§5 … 10.0h"."""
    _entry(db, test_user, time(15), time(23), day=SUN)
    rows = parse_xls(_xls((_mon(9), _mon(8)), (_mon(10), _mon(12))), test_user.id, db)
    assert [_rest(r) for r in rows] == [[], []], [r.arbzg_warnings for r in rows]


def test_rest_time_ignores_the_end_of_a_skipped_row(db, test_user):
    """Eine übersprungene Zeile (22:00–21:00) setzt kein Arbeitsende: der Montag
    endet um 12:00, der Dienstag beginnt 07:00 → 19 h, kein §5."""
    tue = (_dt(2026, 6, 2, 7, 0), _dt(2026, 6, 2, 12, 0))
    rows = parse_xls(_xls((_mon(10), _mon(12)), (_mon(22), _mon(21)), tue), test_user.id, db)
    assert [_rest(r) for r in rows] == [[], [], []], [r.arbzg_warnings for r in rows]


def test_rest_time_is_reported_at_the_first_counted_row(db, test_user):
    """Dieselbe Datei mit Vortag bis 23:30: §5 (10,5 h ab 10:00) steht an der
    ersten Zeile, die zählt — nicht an der übersprungenen davor."""
    _entry(db, test_user, time(15), time(23, 30), day=SUN)
    rows = parse_xls(_xls((_mon(9), _mon(8)), (_mon(10), _mon(12))), test_user.id, db)
    assert [len(_rest(r)) for r in rows] == [0, 1], [r.arbzg_warnings for r in rows]
    assert _rest(rows[1])[0].startswith("§5 ArbZG: Ruhezeit 10:30 h"), rows[1].arbzg_warnings


# ── Review-Nachzug B4 (2) ─────────────────────────────────────────────────────

def test_skipped_row_replaces_no_entry(db, test_user, test_admin):
    """Bestand 06:00–12:00; die Zeile 06:00–05:00 trifft ihn über den Beginn, wird
    aber übersprungen (Ende vor Beginn) — der Bestand bleibt stehen, auch mit
    „überschreiben". Die Vorschau rechnete ihn trotzdem als ersetzt: Zeile
    12:00–18:00 mit Pause 0 und ohne §3/§4, obwohl der gespeicherte Tag 12 h hat;
    ``/confirm`` meldete dann „Pause an den Tag angepasst (0 → 45 Min)"."""
    # #540 (A1-07): Zeile 12:00–15:00 statt bis 18:00 — ein Tag über 10 h wird
    # seitdem gar nicht übernommen (eigener Test in test_audit_1107_lane_b_xls).
    _entry(db, test_user, time(6), time(12))
    rows = parse_xls(_xls((_mon(6), _mon(5)), (_mon(12), _mon(15))), test_user.id, db)
    assert rows[1].break_minutes == 30
    assert not any("übersprungen" in w for w in rows[1].arbzg_warnings), rows[1].arbzg_warnings

    result = _run(db, test_user, test_admin, rows, overwrite=True)
    assert (result.imported, result.overwritten, result.skipped) == (1, 0, 1)
    assert not any("Pause an den Tag angepasst" in w for w in result.warnings), result.warnings
    stored = db.query(TimeEntry).order_by(TimeEntry.start_time).all()
    assert [(e.start_time, e.end_time, e.break_minutes) for e in stored] == [
        (time(6), time(12), 0), (time(12), time(15), 30),
    ]


def test_skipped_row_carries_no_credit_override_note(db, test_user):
    """Trifft die übersprungene Zeile einen anerkannten Eintrag, ersetzt sie ihn
    nicht — der Hinweis „Eintrag ist anerkannt – die neuen Zeiten werden ungekappt
    angerechnet." wäre falsch."""
    _entry(db, test_user, time(6), time(12), credit_override=True)
    rows = parse_xls(_xls((_mon(6), _mon(5)), (_mon(12), _mon(13))), test_user.id, db)
    assert CREDIT_OVERRIDE_IMPORT_NOTE not in rows[0].arbzg_warnings, rows[0].arbzg_warnings


def test_rest_time_to_a_kept_entry_on_the_next_day(db, test_user):
    """Datei Mo 14:00–22:00 + Mi 08:00–12:00, Bestand Di 05:00–12:00 (nicht in der
    Datei): die Ruhezeit Mo → Di beträgt 7 h. Keine Zeile prüfte sie — der Dienstag
    hat keine Zeile, ``rest_time_service`` meldet den Verstoß nach dem Import.
    Die Meldung steht an der letzten Zeile des Montags."""
    _entry(db, test_user, time(5), time(12), day=date(2026, 6, 2))
    rows = parse_xls(_xls((_mon(14), _mon(22)), (_dt(2026, 6, 3, 8, 0), _dt(2026, 6, 3, 12, 0))),
                     test_user.id, db)
    assert [len(_rest(r)) for r in rows] == [1, 0], [r.arbzg_warnings for r in rows]
    assert _rest(rows[0]) == [
        "§5 ArbZG: Ruhezeit 7:00 h unterschreitet das 11h-Minimum "
        "(nächster vorhandener Eintrag beginnt 02.06.2026 05:00)"
    ]


def test_rest_time_to_a_kept_entry_after_the_last_file_day(db, test_user):
    """Dasselbe nach dem letzten Tag der Datei: Mo 08:00–09:00 + 14:00–22:00, Bestand
    Di 06:00–12:00 (Rohstempel, angerechnet erst ab 06:30) — 8 h ab dem Rohstempel,
    gemeldet an der letzten Zeile des Montags."""
    _entry(db, test_user, time(6, 30), time(12), raw_start_time=time(6), day=date(2026, 6, 2))
    rows = parse_xls(_xls((_mon(8), _mon(9)), (_mon(14), _mon(22))), test_user.id, db)
    assert [len(_rest(r)) for r in rows] == [0, 1], [r.arbzg_warnings for r in rows]
    assert _rest(rows[1])[0].startswith("§5 ArbZG: Ruhezeit 8:00 h"), rows[1].arbzg_warnings
    assert "beginnt 02.06.2026 06:00" in _rest(rows[1])[0]


def test_rest_time_to_the_next_day_ignores_a_day_with_rows(db, test_user):
    """Hat der Folgetag selbst gültige Zeilen, meldet dessen erste Zeile die
    Ruhezeit (wie bisher) — die letzte Zeile des Vortags wiederholt sie nicht."""
    _entry(db, test_user, time(5), time(6), day=date(2026, 6, 2))
    rows = parse_xls(_xls((_mon(14), _mon(22)), (_dt(2026, 6, 2, 8, 0), _dt(2026, 6, 2, 12, 0))),
                     test_user.id, db)
    assert [len(_rest(r)) for r in rows] == [0, 1], [r.arbzg_warnings for r in rows]
    assert _rest(rows[1])[0].startswith("§5 ArbZG: Ruhezeit 7:00 h"), rows[1].arbzg_warnings


def test_rest_time_to_the_next_day_respects_the_exemption(db, test_user):
    """§18 ArbZG: keine Ruhezeit-Meldung, auch nicht zum Folgetag."""
    test_user.exempt_from_arbzg = True
    db.commit()
    _entry(db, test_user, time(5), time(12), day=date(2026, 6, 2))
    rows = parse_xls(_xls((_mon(14), _mon(22)),), test_user.id, db)
    assert _rest(rows[0]) == []
