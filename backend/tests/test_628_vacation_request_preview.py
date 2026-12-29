"""#628: Vorschau zum Urlaubsantrag — dieselben Prüfungen wie beim Anlegen/Bearbeiten,
nichts geschrieben, und die Zahlen entsprechen der Karte nach der Genehmigung.

Ausgangslage wie ``test_627_provisional_carryover``: Petra Schulz, heute 16.12.2026,
3 Resttage 2026, 30 Tage Anspruch 2027.
"""
from datetime import date, time
from decimal import Decimal

import pytest

from app.models import (
    Absence, AbsenceType, ChangeRequest, TimeEntry, TimeEntryAuditLog, VacationSupplement, YearCarryover,
)
from app.models.change_request import ChangeRequestStatus, ChangeRequestType
from app.models.vacation_request import VacationRequest
from app.routers import vacation_requests as vr_router
from app.services import calculation_service as cs
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_627_provisional_carryover import (  # noqa: F401  (Fixtures)
    DEC_28, DEC_29, DEC_31, JAN_4, JAN_5, _as, _card, _closure, _days, _request, _row, _set, _types,
    client, petra, split,
)

URL = "/api/vacation-requests/"
MINUS_FOUR = "Nach allen geplanten und beantragten Tagen läge das Stundenkonto bei −4:00 h."


def _body(start, end=None, **kw):
    return {"date": start.isoformat(), "end_date": (end or start).isoformat(), "hours": 8, **kw}


def _preview(client, user, start, end=None, **kw):
    _as(user)
    return client.post(URL + "preview", json=_body(start, end, **kw))


def _ok(client, user, start, end=None, **kw):
    r = _preview(client, user, start, end, **kw)
    assert r.status_code == 200, r.text
    return r.json()


def _approve(client, admin, request_id):
    _as(admin)
    r = client.post(f"/api/admin/vacation-requests/{request_id}/review", json={"action": "approve"})
    assert r.status_code == 200, r.text
    return r.json()


def _create(client, user, start, end=None, **kw):
    _as(user)
    r = client.post(URL, json=_body(start, end, **kw))
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _after(preview):
    return {y["year"]: y["plannable_after"] for y in preview["years"]}


def _cards(client, user, admin, years):
    _as(admin)
    return {y: _card(client, user, y)["plannable_days"] for y in years}


# ---- Beispiele aus dem Plan --------------------------------------------------------

@pytest.mark.parametrize("approve", [False, True])
def test_rest_of_last_year_is_used_first(client, petra, test_admin, approve):
    p = _ok(client, petra, DEC_28, DEC_29)
    assert p["days"] == 2 and p["counted_dates"] == ["2026-12-28", "2026-12-29"]
    assert (p["approval_blocker"], p["warnings"], p["closure_conversion"], p["overtime"]) == (None, [], [], None)
    assert p["years"] == [{
        "year": 2026, "remaining": 3, "available": 3, "provisional_carryover": 0, "reserved_for_next_year": 0,
        "pending_other": 0, "cost": 2, "from_previous_year": 0, "plannable_after": 1}]

    assert _request(client, petra, test_admin, DEC_28, DEC_29, approve).status_code == 201
    (year,) = _ok(client, petra, JAN_5)["years"]
    # Übertrag und Rest wie auf der Karte (um offene Anträge gemindert).
    assert (year["remaining"], year["provisional_carryover"], year["cost"], year["from_previous_year"],
            year["plannable_after"]) == (30, 1, 1, 1, 30)
    assert year["available"] == 31


def test_fixed_carryover_is_named_too(client, db, petra):
    _row(db, petra, 2027, 2, source="year_closing")
    (year,) = _ok(client, petra, JAN_4, date(2027, 1, 8))["years"]
    assert (year["provisional_carryover"], year["cost"], year["from_previous_year"]) == (0, 5, 2)


def test_two_years_in_one_request(client, db, petra, test_admin):
    _set(db, "special_day_dec31_mode", "free")
    _set(db, "special_day_dec31_counts_as_vacation", "false")
    p = _ok(client, petra, DEC_28, JAN_5)
    assert p["days"] == 5 and _after(p) == {2026: 0, 2027: 28}
    assert [y["from_previous_year"] for y in p["years"]] == [0, 0]  # 2026 ist danach aufgebraucht
    _approve(client, test_admin, _create(client, petra, DEC_28, JAN_5))
    assert _after(p) == _cards(client, petra, test_admin, (2026, 2027))


# ---- Ablehnung wie beim Speichern, nichts geschrieben --------------------------------

@pytest.mark.parametrize("start,end,extra,status", [
    (DEC_28, JAN_5, {}, 400),                                       # Budget
    (date(2026, 12, 15), None, {}, 409),                            # Vergangenheit
    (date(2026, 12, 21), date(2026, 12, 23), {}, 409),              # offener Antrag
    (date(2026, 12, 17), None, {}, 409),                            # belegter Tag
    (DEC_28, date(2028, 1, 5), {}, 400),                            # über ein Jahr
    (date(2027, 6, 30), date(2027, 7, 2), {}, 400),                 # nach dem Austritt
    (JAN_4, None, {"absence_type": "overtime", "hours": 0}, 400),
    (JAN_4, JAN_5, {"half_day": True}, 422),
])
def test_same_refusal_as_saving(client, db, petra, start, end, extra, status):
    petra.last_work_day = date(2027, 6, 30)
    _days(db, petra, date(2026, 12, 17), 1, typ=AbsenceType.SICK)
    _create(client, petra, date(2026, 12, 22), absence_type="training")
    previewed = _preview(client, petra, start, end, **extra)
    _as(petra)
    saved = client.post(URL, json=_body(start, end, **extra))
    assert previewed.status_code == status, previewed.text
    assert (previewed.status_code, previewed.json()) == (saved.status_code, saved.json())


def test_preview_needs_the_approval_setting(client, db, petra):
    _set(db, "vacation_approval_required", "false")
    r = _preview(client, petra, DEC_28)
    assert r.status_code == 400 and "nicht aktiviert" in r.json()["detail"]


def test_preview_writes_and_locks_nothing(client, db, split, monkeypatch):
    _closure(client, "2026-12-21", "2026-12-23")
    own = _create(client, split, DEC_28)
    counts = lambda: [db.query(m).count() for m in (VacationRequest, Absence, TimeEntryAuditLog)]  # noqa: E731
    before, types = counts(), _types(db, split, 2026)

    def refuse(*a, **k):
        raise AssertionError("Vorschau sperrt")
    monkeypatch.setattr(vr_router, "lock_user_row", refuse)
    monkeypatch.setattr(db, "commit", refuse)
    monkeypatch.setattr(db, "flush", refuse)
    assert _ok(client, split, DEC_29)["closure_conversion"]
    _ok(client, split, DEC_29, request_id=own)
    assert not db.new and not db.dirty and not db.deleted
    monkeypatch.undo()
    assert counts() == before and _types(db, split, 2026) == types


def test_creating_takes_the_user_lock_before_the_checks(client, db, petra, monkeypatch):
    """Doppelklick: ohne Sperre sähen zwei Anlegen-Aufrufe keinen offenen Antrag."""
    order = []
    real_lock, real_check = vr_router.lock_user_row, vr_router._assert_request_range_allowed
    monkeypatch.setattr(vr_router, "lock_user_row", lambda d, t, u: order.append(u) or real_lock(d, t, u))
    monkeypatch.setattr(vr_router, "_assert_request_range_allowed",
                        lambda *a, **k: order.append("check") or real_check(*a, **k))
    _create(client, petra, DEC_28)
    assert order == [petra.id, "check"]


# ---- Bearbeiten ----------------------------------------------------------------------

def test_edit_does_not_count_the_own_request_twice(client, petra, test_admin):
    own = _create(client, petra, DEC_28, DEC_29)
    p = _ok(client, petra, DEC_28, date(2026, 12, 30), request_id=own)
    (year,) = p["years"]
    assert (year["pending_other"], year["cost"], year["plannable_after"]) == (0, 3, 0)
    assert p["warnings"] == []
    _as(petra)
    assert client.patch(URL + own, json=_body(DEC_28, date(2026, 12, 30))).status_code == 200
    _approve(client, test_admin, own)
    assert _cards(client, petra, test_admin, (2026,)) == {2026: 0}


def test_edit_over_new_year_frees_the_old_days(client, petra, test_admin):
    own = _create(client, petra, DEC_28, DEC_29)
    (year,) = _ok(client, petra, JAN_5, request_id=own)["years"]
    assert (year["provisional_carryover"], year["from_previous_year"], year["plannable_after"]) == (3, 1, 32)


def test_foreign_unknown_and_decided_requests(client, db, petra, test_admin):
    foreign = VacationRequest(tenant_id=DEFAULT_TENANT_ID, user_id=test_admin.id, date=DEC_28, hours=8)
    db.add(foreign)
    db.commit()
    for request_id in (str(foreign.id), "00000000-0000-0000-0000-0000000000ff"):
        assert _preview(client, petra, DEC_29, request_id=request_id).status_code == 404
    own = _create(client, petra, DEC_28)
    _approve(client, test_admin, own)
    r = _preview(client, petra, DEC_29, request_id=own)
    assert r.status_code == 400 and r.json()["detail"] == "Nur offene Anträge können bearbeitet werden"


# ---- Hinweise und spätere Ablehnung ----------------------------------------------------

def test_request_without_a_bookable_day(client, petra):
    p = _ok(client, petra, date(2027, 1, 1), date(2027, 1, 3))
    assert (p["days"], p["counted_dates"], p["years"]) == (0, [], [])
    assert p["approval_blocker"] == "Keine gültigen Arbeitstage im Zeitraum"


def test_request_on_a_day_without_planned_hours(client, db, petra):
    petra.use_daily_schedule = True
    for field in ("monday", "tuesday", "wednesday", "thursday"):
        setattr(petra, f"hours_{field}", Decimal("8"))
    petra.hours_friday = Decimal("0")
    db.commit()
    p = _ok(client, petra, date(2027, 1, 8))
    assert p["days"] == 0 and p["approval_blocker"].startswith("Für 08.01.2027 sind 0 Stunden geplant")


def test_absence_booked_after_the_request(client, db, petra):
    own = _create(client, petra, DEC_28)
    _days(db, petra, DEC_28, 1, typ=AbsenceType.SICK)
    p = _ok(client, petra, DEC_28, note="mit Notiz", request_id=own)
    assert p["approval_blocker"] == "Am 28.12.2026 existiert bereits eine Abwesenheit."


def test_only_open_requests_are_missing_days_warned(client, petra):
    _create(client, petra, DEC_28, DEC_29)
    p = _ok(client, petra, date(2026, 12, 21), date(2026, 12, 22))
    assert _after(p) == {2026: -1}
    assert p["warnings"] == [
        "Zusammen mit den anderen offenen Anträgen fehlt 1,0 Urlaubstag für 2026. Die Verwaltung entscheidet."]


def test_closed_year_and_missing_start_answer_are_named(client, db, petra, test_admin, monkeypatch):
    monkeypatch.setattr(cs, "vacation_start_gap_user_ids", lambda *a, **k: {petra.id})
    p = _ok(client, petra, JAN_5)
    assert p["years"][0]["provisional_carryover"] == 0
    assert p["warnings"] == ["Der Rest aus 2026 kommt mit dem Jahresabschluss dazu."]
    _row(db, test_admin, 2027, 0, source="year_closing")
    assert _ok(client, petra, DEC_28)["warnings"] == [
        "2026 ist bereits abgeschlossen. Nach der Genehmigung muss die Verwaltung den Jahresabschluss "
        "erneut ausführen."]


# ---- #314: Schließtage werden Überstundenausgleich ---------------------------------------

def test_closure_days_that_become_overtime(client, db, split, twelve, test_admin):
    _closure(client, "2026-12-21", "2026-12-23")  # Rest 2026 danach 0
    p = _ok(client, split, DEC_28, DEC_29)
    assert p["closure_conversion"] == [{"date": "2026-12-22", "hours": 8}, {"date": "2026-12-23", "hours": 8}]
    assert p["overtime"] == {"balance": 12, "planned": 0, "pending": 0, "this_request": -16, "balance_after": -4}
    assert _after(p) == {2026: 1}
    assert p["warnings"] == [MINUS_FOUR]
    _approve(client, test_admin, _create(client, split, DEC_28, DEC_29))
    assert _types(db, split, 2026) == "VOO"
    assert _cards(client, split, test_admin, (2026,)) == {2026: 1}


def test_december_request_converts_next_years_closure(client, db, split, test_admin):
    _days(db, split, JAN_4, 28)
    _closure(client, "2027-08-02", "2027-08-06")
    p = _ok(client, split, DEC_28, DEC_29)
    assert [c["date"] for c in p["closure_conversion"]] == ["2027-08-05", "2027-08-06"]
    _approve(client, test_admin, _create(client, split, DEC_28, DEC_29))
    assert _types(db, split, 2027) == "VVVOO"


def test_closure_days_next_to_an_open_request_of_the_next_year(client, db, split, test_admin):
    """Der offene Antrag für 2027 leiht einen Tag aus 2026. Die Betriebsferien werden
    trotzdem umgebucht: Es fehlt dann genau dieser eine Tag."""
    _days(db, split, JAN_4, 30)
    _create(client, split, date(2027, 3, 1))
    _closure(client, "2026-12-21", "2026-12-23")
    p = _ok(client, split, DEC_28, DEC_29)
    (year,) = p["years"]
    assert (year["remaining"], year["reserved_for_next_year"], year["available"], year["plannable_after"]) == (
        0, 1, 1, -1)
    result = _approve(client, test_admin, _create(client, split, DEC_28, DEC_29))
    assert result["warnings"] == [
        "Betriebsferien neu aufgeteilt: 2 Schließtage jetzt Überstundenausgleich statt Urlaub. "
        "Der Überstundensaldo ändert sich entsprechend."]
    assert _cards(client, split, test_admin, (2026,)) == {2026: -1}


# ---- Überstundenausgleich ------------------------------------------------------------------

@pytest.fixture
def twelve(client, db, petra):
    """Konto heute genau +12 h: Übertrag 2026 gegen das Soll bis gestern gerechnet."""
    row = db.query(YearCarryover).filter_by(user_id=petra.id, year=2026).one()
    now = cs.get_overtime_account(db, petra, 2026, 12, cutoff_date=date(2026, 12, 15))
    row.overtime_hours = Decimal(str(row.overtime_hours)) + Decimal("12") - now
    db.commit()
    return petra


def test_overtime_day_with_planned_days_after_new_year(client, db, twelve, test_admin):
    _days(db, twelve, JAN_4, 1, typ=AbsenceType.OVERTIME)
    p = _ok(client, twelve, DEC_28, absence_type="overtime", hours=3)  # Tagessoll zählt, nicht 3 h
    assert p["years"] == [] and p["days"] == 1
    assert p["overtime"] == {"balance": 12, "planned": -8, "pending": 0, "this_request": -8, "balance_after": -4}
    assert p["warnings"] == [MINUS_FOUR]


def test_overtime_counts_open_requests_of_both_kinds(client, db, twelve):
    own = _create(client, twelve, DEC_31, absence_type="overtime")
    _create(client, twelve, DEC_28, absence_type="overtime")
    _days(db, twelve, DEC_29, 1)
    vacation = db.query(Absence).filter(Absence.date == DEC_29).one()
    common = dict(tenant_id=DEFAULT_TENANT_ID, user_id=twelve.id, status=ChangeRequestStatus.PENDING,
                  entry_kind="absence", proposed_absence_type="overtime", reason="Tausch")
    db.add_all([
        ChangeRequest(request_type=ChangeRequestType.CREATE, proposed_date=JAN_4, **common),
        ChangeRequest(request_type=ChangeRequestType.CREATE, proposed_date=DEC_28, **common),  # derselbe Tag
        ChangeRequest(request_type=ChangeRequestType.CREATE, proposed_date=date(2026, 12, 14), **common),  # vorbei
        ChangeRequest(request_type=ChangeRequestType.UPDATE, absence_id=vacation.id, proposed_date=DEC_29, **common),
    ])
    db.commit()
    p = _ok(client, twelve, DEC_31, request_id=own, absence_type="overtime")
    assert p["overtime"]["pending"] == -24  # 28.12., 04.01. und 29.12., ohne den eigenen Antrag
    assert p["overtime"]["this_request"] == -8


def test_overtime_today_replaces_todays_entry(client, db, twelve):
    """Die Genehmigung löscht die heutigen Zeiten: Der Tag zählt nicht doppelt."""
    db.add(TimeEntry(tenant_id=DEFAULT_TENANT_ID, user_id=twelve.id, date=date(2026, 12, 16),
                     start_time=time(8), end_time=time(9), break_minutes=0))
    db.commit()
    p = _ok(client, twelve, date(2026, 12, 16), absence_type="overtime")
    assert p["overtime"] == {"balance": 12, "planned": 0, "pending": 0, "this_request": -8, "balance_after": 4}


def _worked(db, user, d, start=time(8), end=time(12)):
    db.add(TimeEntry(tenant_id=DEFAULT_TENANT_ID, user_id=user.id, date=d,
                     start_time=start, end_time=end, break_minutes=0))
    db.commit()


def test_open_requests_for_worked_past_days_cost_the_worked_hours(client, db, twelve, test_admin):
    """Bis zum Stichtag steht das Soll schon im Konto; die Genehmigung löscht dort die Zeiten."""
    for d in (date(2026, 12, 11), date(2026, 12, 14)):
        _worked(db, twelve, d)
    _days(db, twelve, date(2026, 12, 10), 1, typ=AbsenceType.SICK)
    sick = db.query(Absence).filter(Absence.date == date(2026, 12, 10)).one()
    common = dict(tenant_id=DEFAULT_TENANT_ID, user_id=twelve.id, status=ChangeRequestStatus.PENDING,
                  entry_kind="absence", proposed_absence_type="overtime", reason="Tausch")
    requests = [
        ChangeRequest(request_type=ChangeRequestType.CREATE, proposed_date=date(2026, 12, 14), **common),
        ChangeRequest(request_type=ChangeRequestType.UPDATE, absence_id=sick.id,
                      proposed_date=date(2026, 12, 11), **common),
    ]
    db.add_all(requests)
    db.commit()
    before = _ok(client, twelve, DEC_28, absence_type="overtime")["overtime"]
    assert before["pending"] == -16  # 4 h am 14.12., 4 h am 11.12. und die 8 h Krank-Gutschrift
    for cr in requests:
        _as(test_admin)
        r = client.post(f"/api/admin/change-requests/{cr.id}/review", json={"action": "approve"})
        assert r.status_code == 200, r.text
    after = _ok(client, twelve, DEC_28, absence_type="overtime")["overtime"]
    assert (after["pending"], after["balance_after"]) == (0, before["balance_after"])


def test_moved_overtime_to_a_taken_day_cannot_be_approved_and_does_not_count(client, db, twelve):
    _days(db, twelve, DEC_28, 2)
    first = db.query(Absence).filter(Absence.date == DEC_28).one()
    db.add(ChangeRequest(
        tenant_id=DEFAULT_TENANT_ID, user_id=twelve.id, status=ChangeRequestStatus.PENDING, entry_kind="absence",
        request_type=ChangeRequestType.UPDATE, absence_id=first.id, proposed_absence_type="overtime",
        proposed_date=DEC_29, reason="Tausch"))
    db.commit()
    assert _ok(client, twelve, JAN_4, absence_type="overtime")["overtime"]["pending"] == 0


def test_admin_request_for_a_worked_past_day(client, db, twelve, test_admin):
    twelve.role = test_admin.role
    _worked(db, twelve, date(2026, 12, 14))
    p = _ok(client, twelve, date(2026, 12, 14), absence_type="overtime")
    assert (p["overtime"]["balance"], p["overtime"]["this_request"], p["overtime"]["balance_after"]) == (16, -4, 12)


def test_worked_day_before_the_last_carryover_does_not_move_the_account(client, db, twelve, test_admin):
    twelve.role = test_admin.role
    _worked(db, twelve, date(2025, 12, 15))
    p = _ok(client, twelve, date(2025, 12, 15), absence_type="overtime")
    assert (p["overtime"]["this_request"], p["overtime"]["balance_after"]) == (0, 12)


@pytest.mark.parametrize("absence_type", ["vacation", "overtime"])
def test_todays_entries_are_named_before_the_approval_deletes_them(client, db, twelve, test_admin, absence_type):
    today = date(2026, 12, 16)
    _worked(db, twelve, today)
    _worked(db, twelve, today, time(13), None)
    db.add(TimeEntry(tenant_id=DEFAULT_TENANT_ID, user_id=test_admin.id, date=today,
                     start_time=time(7), end_time=time(9), break_minutes=0))
    db.commit()
    p = _ok(client, twelve, today, absence_type=absence_type)
    assert p["warnings"] == [
        "Am 16.12.2026 sind schon Zeiten erfasst (08:00–12:00, ab 13:00). Die Genehmigung löscht sie."]
    _approve(client, test_admin, _create(client, twelve, today, absence_type=absence_type))
    assert db.query(TimeEntry).filter_by(user_id=twelve.id, date=today).count() == 0


def test_no_overtime_without_hour_tracking(client, db, petra):
    petra.track_hours = False
    db.commit()
    p = _ok(client, petra, DEC_28, absence_type="overtime")
    assert p["overtime"] is None and p["days"] == 1


def test_overtime_after_equals_the_account_after_approval(client, db, twelve, test_admin):
    p = _ok(client, twelve, DEC_28, DEC_29, absence_type="overtime")
    _approve(client, test_admin, _create(client, twelve, DEC_28, DEC_29, absence_type="overtime"))
    db.expire_all()
    cutoff = date(2026, 12, 15)
    left = cs.get_overtime_account(db, twelve, 2026, 12, cutoff_date=cutoff) - cs.future_freizeitausgleich_impact(
        db, twelve, cutoff_date=cutoff)
    assert p["overtime"]["balance_after"] == float(left) == -4


# ---- Vorschau = Karte nach der Genehmigung, viele Lagen --------------------------------------

@pytest.mark.parametrize("overtime_split", [False, True])
@pytest.mark.parametrize("closure", [None, ("2026-12-21", "2026-12-23"), ("2027-08-02", "2027-08-06")])
@pytest.mark.parametrize("booked_2027,taken_before", [(0, 1), (28, 0), (31, 0)])
def test_preview_equals_the_card_after_approval(
        client, db, petra, test_admin, overtime_split, closure, booked_2027, taken_before):
    if overtime_split:
        _set(db, "closure_overtime_after_vacation", "true")
    if taken_before:
        db.add(VacationSupplement(tenant_id=DEFAULT_TENANT_ID, user_id=petra.id, year=2026, days=0,
                                     taken_before_days=taken_before))
    _days(db, petra, JAN_4, booked_2027)
    if closure:
        _closure(client, *closure)
    other = _preview(client, petra, date(2027, 9, 1))
    if other.status_code == 200:
        _create(client, petra, date(2027, 9, 1))  # bleibt offen
    checked = 0
    for start, end, half in [
        (DEC_28, None, True), (DEC_29, None, False), (DEC_31, date(2027, 4, 1), False),
        (date(2027, 9, 6), None, True), (DEC_31, None, False), (date(2027, 9, 7), None, False),
    ]:
        p = _preview(client, petra, start, end, half_day=half)
        _as(petra)
        if p.status_code != 200:
            assert client.post(URL, json=_body(start, end, half_day=half)).status_code == p.status_code
            continue
        before = {y: _types(db, petra, y) for y in (2026, 2027)}
        _approve(client, test_admin, _create(client, petra, start, end, half_day=half))
        after = {y: _types(db, petra, y) for y in (2026, 2027)}
        label = (start, end, half, before, after)
        assert _after(p.json()) == _cards(client, petra, test_admin, _after(p.json())), label
        flipped = sum(a == "V" and b == "O" for y in before for a, b in zip(before[y], after[y]))
        assert len(p.json()["closure_conversion"]) == flipped, label
        checked += 1
    assert checked or booked_2027  # sonst war jede Vorschau wie das Anlegen abgelehnt
