"""#627: Urlaub über den Jahreswechsel — der Rest des offenen Vorjahres zählt im
laufenden und im nächsten Jahr schon vor dem Jahresabschluss mit, und dieselben
Resttage lassen sich nicht zweimal verplanen (auch nicht nach dem Abschluss).

Petra Schulz: 30 Tage Anspruch, 2026 noch 3 Tage übrig. 2026 gilt über die
Übertragszeile FÜR 2026 (−27 Tage) als vollständig erfasst. „Heute“ ist der 16.12.2026.
"""
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from app.middleware.auth import get_current_user
from app.models import Absence, AbsenceType, CompanyClosure, PublicHoliday, SystemSetting, YearCarryover
from app.models.change_request import ChangeRequest, ChangeRequestStatus, ChangeRequestType
from app.models.vacation_request import VacationRequest
from app.services import calculation_service as cs
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze

TODAY = date(2026, 12, 16)  # Mittwoch
DEC_28, DEC_29, DEC_31 = date(2026, 12, 28), date(2026, 12, 29), date(2026, 12, 31)
JAN_4, JAN_5 = date(2027, 1, 4), date(2027, 1, 5)


def _row(db, user, year, days, source="manual"):
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=user.id, year=year,
                         overtime_hours=0, vacation_days=Decimal(str(days)), source=source))
    db.commit()


def _set(db, key, value):
    db.merge(SystemSetting(key=key, tenant_id=DEFAULT_TENANT_ID, value=value))
    db.commit()


@pytest.fixture
def petra(db, test_user):
    test_user.first_name, test_user.last_name = "Petra", "Schulz"
    test_user.first_work_day = date(2020, 1, 1)
    test_user.created_at = datetime(2026, 1, 2, 12)
    db.add(PublicHoliday(tenant_id=DEFAULT_TENANT_ID, date=date(2027, 1, 1), name="Neujahr", year=2027))
    _row(db, test_user, 2026, -27)
    return test_user


@pytest.fixture
def client(db, petra, test_admin, monkeypatch):
    freeze(monkeypatch, TODAY)
    _set(db, "vacation_approval_required", "true")
    yield admin_client(db, test_admin)
    test_app.dependency_overrides.clear()


def _as(user):
    test_app.dependency_overrides[get_current_user] = lambda: user


def _request(client, petra, admin, start, end=None, approve=False):
    _as(petra)
    r = client.post("/api/vacation-requests/", json={
        "date": start.isoformat(), "end_date": (end or start).isoformat(), "hours": 8})
    _as(admin)
    if r.status_code == 201 and approve:
        a = client.post(f"/api/admin/vacation-requests/{r.json()['id']}/review", json={"action": "approve"})
        assert a.status_code == 200, a.text
    return r


def _book(client, petra, start, end=None):
    return client.post("/api/absences/", json={
        "user_id": str(petra.id), "date": start.isoformat(), "end_date": (end or start).isoformat(),
        "type": "vacation", "hours": 8})


def _days(db, user, first, count, closure_id=None, typ=AbsenceType.VACATION):
    """``count`` Werktage ab ``first`` direkt als Urlaub eintragen."""
    d = first
    while count:
        if d.weekday() < 5 and d != date(2027, 1, 1):
            db.add(Absence(tenant_id=DEFAULT_TENANT_ID, user_id=user.id, date=d, type=typ,
                           hours=8, half_day=False, closure_id=closure_id))
            count -= 1
        d += timedelta(days=1)
    db.commit()


def _card(client, petra, year):
    r = client.get(f"/api/dashboard/vacation?year={year}&user_id={petra.id}")
    assert r.status_code == 200, r.text
    return r.json()


def _limit(db, user, year):
    return float(cs.vacation_limits(db, user, year).available)


# ---- Beispiele aus dem Plan, Abschnitt 2 -----------------------------------------

@pytest.mark.parametrize("approve", [False, True])
def test_rest_of_the_open_year_counts_for_the_next(client, db, petra, test_admin, approve):
    assert _card(client, petra, 2026)["plannable_days"] == 3
    assert _request(client, petra, test_admin, DEC_28, DEC_29, approve).status_code == 201
    assert _card(client, petra, 2026)["plannable_days"] == 1
    card = _card(client, petra, 2027)
    assert (card["provisional_carryover_days"], card["plannable_days"]) == (1, 31)
    assert card["carryover_pending"] is False
    # Das Konto selbst bleibt unverändert (Übertrag erst mit dem Jahresabschluss).
    assert (card["carryover_days"], card["remaining_days"]) == (0, 30)

    assert _request(client, petra, test_admin, JAN_5, approve=approve).status_code == 201
    assert _card(client, petra, 2027)["plannable_days"] == 30


def test_one_request_over_new_year_names_the_days_that_cost(client, petra, test_admin):
    r = _request(client, petra, test_admin, DEC_28, JAN_5)
    assert r.status_code == 400
    assert r.json()["detail"] == (
        "Nicht genügend Urlaubstage für 2026 (3.0 Tage verfügbar), benötigt 4.0: "
        "28.12., 29.12., 30.12., 31.12.")


def test_one_request_over_new_year_with_a_free_new_years_eve(client, db, petra, test_admin):
    _set(db, "special_day_dec31_mode", "free")
    _set(db, "special_day_dec31_counts_as_vacation", "false")
    assert _request(client, petra, test_admin, DEC_28, JAN_5, approve=True).status_code == 201
    assert _card(client, petra, 2026)["plannable_days"] == 0
    assert _card(client, petra, 2027)["plannable_days"] == 28


def test_free_new_years_eve_that_counts_costs_a_day_itself(client, db, petra, test_admin):
    _set(db, "special_day_dec31_mode", "free")
    _set(db, "special_day_dec31_counts_as_vacation", "true")
    r = _request(client, petra, test_admin, DEC_28, JAN_5)
    assert r.status_code == 400
    assert r.json()["detail"].startswith("Nicht genügend Urlaubstage für 2026 (2.0 Tage verfügbar), benötigt 3.0")


# ---- Kein doppeltes Verplanen ----------------------------------------------------

@pytest.mark.parametrize("closed", [False, True])
def test_days_lent_to_next_year_are_gone_in_december(client, db, petra, closed):
    if closed:
        _row(db, petra, 2027, 3, source="year_closing")
    _days(db, petra, JAN_4, 32)  # 30 eigene + 2 aus 2026
    card = _card(client, petra, 2026)
    assert (card["reserved_for_next_year_days"], card["plannable_days"]) == (2, 1)
    assert _book(client, petra, DEC_28, DEC_29).status_code == 400
    assert _book(client, petra, DEC_28).status_code == 201
    assert _book(client, petra, DEC_29).status_code == 400
    # Der festgeschriebene Übertrag ist bis zum erneuten Abschluss zu hoch (Hinweis der Buchung).
    assert _limit(db, petra, 2027) == (1 if closed else 0)


def test_december_first_leaves_only_the_rest_for_january(client, db, petra):
    assert _book(client, petra, DEC_28, DEC_29).status_code == 201
    _days(db, petra, JAN_4, 30)
    last = date(2027, 3, 1)
    assert _book(client, petra, last).status_code == 201       # der eine Resttag aus 2026
    assert _book(client, petra, last + timedelta(days=1)).status_code == 400
    assert _limit(db, petra, 2026) == 0


def test_pending_january_request_reserves_december_days_on_the_card(client, db, petra, test_admin):
    _days(db, petra, JAN_4, 30)
    assert _request(client, petra, test_admin, date(2027, 3, 1), date(2027, 3, 2)).status_code == 201
    card = _card(client, petra, 2026)
    assert (card["reserved_for_next_year_days"], card["plannable_days"]) == (2, 1)


@pytest.mark.parametrize("rest,closures", [(3, 0), (-2, 5)])
def test_sum_of_both_years_is_the_same_after_the_closing(client, db, petra, test_admin, rest, closures):
    """Auch ein Minus aus Betriebsferien geht über — vorher und nachher gleich."""
    if closures:
        c = CompanyClosure(tenant_id=DEFAULT_TENANT_ID, name="Winterpause", start_date=date(2026, 12, 7),
                           end_date=date(2026, 12, 11), created_by=test_admin.id)
        db.add(c)
        db.flush()
        _days(db, petra, date(2026, 12, 7), closures, closure_id=c.id)
    _days(db, petra, JAN_4, 10)
    before = _limit(db, petra, 2026), _limit(db, petra, 2027)
    assert before == (rest, 20 + rest)
    r = client.post("/api/admin/year-closing/2026", params={"confirm_open_year": True})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert (_limit(db, petra, 2026), _limit(db, petra, 2027)) == before
    assert cs.get_vacation_account(db, petra, 2027)["remaining_days"] == before[1]


# ---- Wann der Rest nicht angerechnet wird ----------------------------------------

def test_manual_or_closed_carryover_wins(client, db, petra):
    _row(db, petra, 2027, 1)
    card = _card(client, petra, 2027)
    assert (card["provisional_carryover_days"], card["carryover_pending"], card["plannable_days"]) == (0, False, 31)


def test_closed_year_without_own_row_gives_nothing(client, db, petra, test_admin):
    """Jahr mandantenweit abgeschlossen, die Person hat keine Zeile."""
    _row(db, test_admin, 2027, 0, source="year_closing")
    assert _limit(db, petra, 2027) == 30


def test_missing_start_answer_blocks_the_rest(client, db, petra, monkeypatch):
    monkeypatch.setattr(cs, "vacation_start_gap_user_ids", lambda *a, **k: {petra.id})
    card = _card(client, petra, 2027)
    assert (card["provisional_carryover_days"], card["carryover_pending"], card["plannable_days"]) == (0, True, 30)


def test_only_current_and_next_year(client, db, petra):
    assert _limit(db, petra, 2028) == 30  # Rest 2027 kommt erst ab 2027 vorläufig dazu


def test_borrowed_days_do_not_shrink_the_year_after(client, db, petra, monkeypatch):
    """Heute 2027, 2026 noch offen, 32 Tage in 2027: die 2 geliehenen Tage deckt 2026,
    sie dürfen 2028 nicht als Minus erscheinen."""
    _days(db, petra, JAN_4, 32)
    freeze(monkeypatch, date(2027, 6, 1))
    assert _limit(db, petra, 2028) == 30


@pytest.mark.parametrize("today", [DEC_31, date(2027, 1, 1)])
def test_new_year_alone_changes_no_limit(client, db, petra, monkeypatch, today):
    """2025 (Rest 5) und 2026 sind offen, 2026 hat 3 Tage aus 2025 geliehen. Am 1. Januar
    gilt dieselbe Grenze wie am Tag davor, für 2027 und für das gerade beendete Jahr."""
    db.query(YearCarryover).delete()
    petra.created_at = datetime(2025, 1, 2, 12)
    _days(db, petra, date(2025, 3, 3), 25)
    _days(db, petra, date(2026, 3, 2), 33)
    _days(db, petra, JAN_4, 27)
    freeze(monkeypatch, today)
    assert (_limit(db, petra, 2026), _limit(db, petra, 2027)) == (2, 3)
    assert _book(client, petra, date(2027, 6, 1), date(2027, 6, 3)).status_code == 201


def test_days_lent_two_years_on_are_not_planned_twice(client, db, petra, monkeypatch):
    """2028 verbraucht 5 Tage aus 2027. Was 2027 dadurch selbst nicht mehr deckt, kommt
    aus 2026 und ist dort nicht mehr frei."""
    freeze(monkeypatch, JAN_4)
    _days(db, petra, JAN_5, 20)
    _days(db, petra, date(2028, 1, 3), 35)
    assert [_limit(db, petra, y) for y in (2026, 2027, 2028)] == [3, 8, 5]
    _days(db, petra, date(2027, 6, 1), 8)
    assert [_limit(db, petra, y) for y in (2026, 2027)] == [0, 0]
    assert _book(client, petra, DEC_28).status_code == 400


def test_leaving_in_january(client, db, petra):
    petra.last_work_day = date(2027, 1, 31)
    db.commit()
    assert _limit(db, petra, 2027) == 5.5  # 2,5 Tage Anspruch + 3 aus 2026
    petra.last_work_day = DEC_31
    db.commit()
    assert _limit(db, petra, 2027) == 0


def test_entry_in_the_new_year(client, db, petra):
    petra.first_work_day = date(2027, 1, 1)
    db.commit()
    assert _limit(db, petra, 2027) == 30


# ---- Änderungsantrag: Verschieben über den Jahreswechsel --------------------------

def _move(client, db, petra, old, new):
    absence = db.query(Absence).filter(Absence.user_id == petra.id, Absence.date == old).one()
    cr = ChangeRequest(tenant_id=DEFAULT_TENANT_ID, user_id=petra.id, request_type=ChangeRequestType.UPDATE,
                       status=ChangeRequestStatus.PENDING, entry_kind="absence", absence_id=absence.id,
                       original_date=old, proposed_date=new, reason="Tausch mit einer Kollegin")
    db.add(cr)
    db.commit()
    return client.post(f"/api/admin/change-requests/{cr.id}/review", json={"action": "approve"})


@pytest.mark.parametrize("old,new", [(DEC_29, date(2027, 3, 1)), (date(2027, 3, 1), DEC_29)])
def test_moving_over_new_year_uses_the_freed_day(client, db, petra, old, new):
    """Beide Jahre sind bis auf den verschobenen Tag voll verplant."""
    _days(db, petra, date(2026, 12, 21), 3 if old == DEC_29 else 2)  # 21., 22., (23.)
    db.query(Absence).filter(Absence.date == date(2026, 12, 23)).update({"date": DEC_29})
    _days(db, petra, JAN_4, 30 if old == DEC_29 else 31)
    db.query(Absence).filter(Absence.date == date(2027, 2, 15)).update({"date": date(2027, 3, 1)})
    db.commit()
    assert _limit(db, petra, 2026) == 0 and _limit(db, petra, 2027) == 0
    r = _move(client, db, petra, old, new)
    assert r.status_code == 200, r.text
    db.expire_all()
    assert _limit(db, petra, 2026) == 0 and _limit(db, petra, 2027) == 0


def test_change_request_create_uses_limit_and_message(client, db, petra):
    def approve(day):
        cr = ChangeRequest(tenant_id=DEFAULT_TENANT_ID, user_id=petra.id, request_type=ChangeRequestType.CREATE,
                           status=ChangeRequestStatus.PENDING, entry_kind="absence",
                           proposed_date=day, proposed_absence_type="vacation", reason="Urlaub")
        db.add(cr)
        db.commit()
        return client.post(f"/api/admin/change-requests/{cr.id}/review", json={"action": "approve"})

    _days(db, petra, JAN_4, 32)
    assert approve(date(2027, 3, 1)).status_code == 200  # letzter Tag aus 2026
    r = approve(date(2027, 3, 2))
    assert r.status_code == 400
    assert r.json()["detail"] == "Nicht genügend Urlaubstage für 2027 (0.0 Tage verfügbar), benötigt 1.0: 02.03."


# ---- #314: Betriebsferien ---------------------------------------------------------

def _closure(client, start, end):
    r = client.post("/api/company-closures/", json={"name": "Pause", "start_date": start, "end_date": end,
                                                    "counts_as_vacation": True})
    assert r.status_code == 201, r.text


def _types(db, user, year):
    db.expire_all()
    return "".join(a.type.value[0].upper() for a in db.query(Absence).filter(
        Absence.user_id == user.id, Absence.closure_id.isnot(None),
        Absence.date >= date(year, 1, 1), Absence.date <= date(year, 12, 31)).order_by(Absence.date))


@pytest.fixture
def split(client, db, petra):
    _set(db, "closure_overtime_after_vacation", "true")
    return petra


def test_closure_day_paid_from_last_year_stays_vacation(client, db, split):
    _days(db, split, JAN_4, 28)
    _closure(client, "2027-08-02", "2027-08-06")  # 2 eigene + 3 aus 2026
    assert _types(db, split, 2027) == "VVVVV"
    r = client.post("/api/admin/year-closing/2026", params={"confirm_open_year": True})
    assert r.status_code == 200, r.text
    assert _types(db, split, 2027) == "VVVVV"


def test_december_vacation_pulls_next_years_closure_along(client, db, split):
    """2026 hat keine Betriebsferien — die Aufteilung 2027 folgt trotzdem."""
    _days(db, split, JAN_4, 28)
    _closure(client, "2027-08-02", "2027-08-06")
    assert _book(client, split, DEC_28, DEC_29).status_code == 201
    assert _types(db, split, 2027) == "VVVOO"
    absence = db.query(Absence).filter(Absence.user_id == split.id, Absence.date == DEC_29).one()
    assert client.delete(f"/api/absences/{absence.id}").status_code in (200, 204)
    assert _types(db, split, 2027) == "VVVVO"


def test_december_closure_after_january_request_keeps_the_minus(client, db, split):
    """Bewusst (Plan, Risiken): Betriebsferien verbrauchen den schon verplanten Rest."""
    _days(db, split, JAN_4, 32)
    _closure(client, "2026-12-28", "2026-12-30")
    assert _types(db, split, 2026) == "VVV"
    assert _limit(db, split, 2027) == -2


def test_multi_year_request_with_convertible_days(client, db, split):
    """Dezemberurlaub kostet Schließtage 2026 — aus dem Minus wird kein Übertrag."""
    _closure(client, "2026-12-21", "2026-12-23")  # Rest 2026 danach 0
    limits = cs.vacation_limits(db, split, 2027, {2026: Decimal(2), 2027: Decimal(1)})
    assert (limits.provisional_carryover, limits.available) == (0, 30)
    assert _book(client, split, DEC_28, JAN_5).status_code == 400  # 4 Tage, 3 umwandelbar
    assert _book(client, split, DEC_29, JAN_5).status_code == 201
    assert _types(db, split, 2026) == "OOO"
    # Frei werdende Tage 2026 gehen zuerst zurück an die Betriebsferien.
    assert cs.vacation_limits(db, split, 2027, {2026: Decimal(-2)}).provisional_carryover == 0


@pytest.mark.parametrize("january_first", [True, False])
@pytest.mark.parametrize("as_request", [True, False])
def test_closure_days_do_not_free_a_day_lent_to_next_year(client, db, split, test_admin, january_first, as_request):
    """Rest 3, zwei Schließtage im Dezember, 31 Tage in 2027 (einer davon aus 2026). Die
    Aufteilung hielte den verliehenen Tag nicht frei: In jeder Reihenfolge ist nach der
    ersten Buchung Schluss, und 2027 gerät nicht ins Minus."""
    _closure(client, "2026-12-21", "2026-12-22")
    _days(db, split, JAN_4, 30)

    def book(start, end=None):
        if as_request:
            return _request(client, split, test_admin, start, end, approve=True).status_code
        return _book(client, split, start, end).status_code

    december, january = (DEC_28, DEC_29), (date(2027, 3, 1),)
    first, second = (january, december) if january_first else (december, january)
    assert (book(*first), book(*second)) == (201, 400)
    assert _types(db, split, 2026) == ("VV" if january_first else "VO")
    # Ohne verliehenen Tag darf der zweite Schließtag weiter Überstundenausgleich werden.
    assert (_limit(db, split, 2026), _limit(db, split, 2027)) == (0 if january_first else 1, 0)
    r = client.post("/api/admin/year-closing/2026", params={"confirm_open_year": True})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert cs.get_vacation_account(db, split, 2027)["remaining_days"] == 0


def test_new_year_alone_changes_no_split(client, db, split, monkeypatch):
    """Frei werdender Urlaub 2026 macht im Januar aus Schließtagen keinen
    Überstundenausgleich, solange 2025 offen ist (Rest 5)."""
    db.query(YearCarryover).delete()
    split.created_at = datetime(2025, 1, 2, 12)
    _days(db, split, date(2025, 3, 3), 25)
    _days(db, split, date(2026, 3, 2), 32)
    _closure(client, "2026-12-21", "2026-12-23")
    assert _types(db, split, 2026) == "VVV"
    freeze(monkeypatch, date(2027, 1, 1))
    absence = db.query(Absence).filter(Absence.user_id == split.id, Absence.date == date(2026, 3, 2)).one()
    assert client.delete(f"/api/absences/{absence.id}").status_code in (200, 204)
    assert _types(db, split, 2026) == "VVV"


def test_closed_year_keeps_its_split(client, db, split):
    """Privaturlaub in einem abgeschlossenen Jahr: nur Hinweis, keine Umbuchung."""
    _closure(client, "2026-12-21", "2026-12-23")
    _row(db, split, 2027, 0, source="year_closing")
    r = _book(client, split, DEC_28)
    assert r.status_code == 201, r.text
    assert _types(db, split, 2026) == "VVV"


def test_only_the_own_person_is_resplit(client, db, split, test_admin):
    """Eine Urlaubsbuchung ändert die Aufteilung anderer Personen nicht."""
    _closure(client, "2026-12-21", "2026-12-23")
    db.query(Absence).filter(Absence.user_id == test_admin.id).update({"type": AbsenceType.OVERTIME})
    db.commit()
    assert _book(client, split, DEC_28).status_code == 201
    assert _types(db, test_admin, 2026) == "OOO"


def test_read_only(client, db, petra):
    """Die Grenze schreibt nichts (Vorschau #628)."""
    cs.vacation_limits(db, petra, 2027, {2026: Decimal(1)})
    assert not db.new and not db.dirty and not db.deleted
