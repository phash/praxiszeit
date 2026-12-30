"""§ 3 ArbZG: mehr als 10 Stunden am Tag nur mit Begründung (Migration 085).

Geleistete Zeit muss sich erfassen lassen (§ 16 ArbZG). Bis 1.30.1 lehnten alle
Eingabewege einen Tag über 10 Stunden ohne Ausweg ab. Jetzt gilt an allen Wegen
dieselbe Prüfung (``arbzg_utils.enforce_max_hours``): ohne Begründung 422, mit
Begründung wird gespeichert — bei Mitarbeitenden als Antrag, in der Verwaltung direkt.
Heute = Donnerstag, 03.12.2026, 20:00 Uhr.
"""
from datetime import date, datetime, time

import pytest
from fastapi.testclient import TestClient

import app.routers.time_entries as te
from app.database import get_db
from app.middleware.auth import get_current_user, require_admin
from app.models import (
    Absence, AbsenceType, ChangeRequest, ChangeRequestStatus, ChangeRequestType, TimeEntry,
    TimeEntryAuditLog, User, UserRole,
)
from app.models.system_setting import SystemSetting
from app.routers import reports
from app.services import (
    arbzg_utils, audit_chain_service, export_service, journal_service, lifecycle_service,
    ods_export_service,
)
from app.services.timezone_service import LOCAL_TZ
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import freeze

TODAY = date(2026, 12, 3)
DAY = date(2026, 12, 1)  # Dienstag
REASON = "Notfall kurz vor Feierabend"
OTHER = "Vertretung für erkrankte Kollegin"
HINT = "Begründung für mehr als 10 Stunden"
# 07:00–18:45, 45 Min Pause = 11:00 h
LONG = {"start_time": "07:00", "end_time": "18:45", "break_minutes": 45}


@pytest.fixture(autouse=True)
def _clock(monkeypatch):
    freeze(monkeypatch, TODAY, time(20, 0))
    monkeypatch.setattr(te, "_today_local", lambda: TODAY)
    monkeypatch.setattr(te, "_now_local", lambda: datetime.combine(TODAY, time(20, 0), tzinfo=LOCAL_TZ))


class World:
    def __init__(self, db, user, admin):
        self.db, self.user, self.admin, self.who = db, user, admin, user

        def _db():
            yield db
        test_app.dependency_overrides[get_db] = _db
        test_app.dependency_overrides[get_current_user] = lambda: self.who
        test_app.dependency_overrides[require_admin] = lambda: self.admin
        self.client = TestClient(test_app)

    def call(self, method, url, body, who=None):
        self.who = who or self.user
        r = self.client.request(method, url, json=body)
        if r.status_code >= 400:
            self.db.rollback()  # wie ``get_db`` am Ende der Anfrage
        return r

    def create(self, who=None, **body):
        return self.call("POST", "/api/time-entries/", {"date": TODAY.isoformat(), **LONG, **body}, who)

    def admin_create(self, **body):
        return self.call("POST", f"/api/admin/users/{self.user.id}/time-entries",
                         {"date": DAY.isoformat(), **LONG, **body}, self.admin)

    def update(self, entry, who=None, **body):
        return self.call("PUT", f"/api/time-entries/{entry.id}", body, who)

    def admin_update(self, entry, **body):
        return self.call("PUT", f"/api/admin/time-entries/{entry.id}", body, self.admin)

    def request(self, suffix="", who=None, **body):
        return self.call("POST", f"/api/change-requests/{suffix}", {
            "request_type": "create", "proposed_date": DAY.isoformat(), "proposed_start_time": "07:00",
            "proposed_end_time": "18:45", "proposed_break_minutes": 45, "reason": "Nachtrag", **body}, who)

    def approve(self, cr, **body):
        cr_id = getattr(cr, "id", cr)
        return self.call("POST", f"/api/admin/change-requests/{cr_id}/review",
                         {"action": "approve", **body}, self.admin)

    def add(self, row):
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def entry(self, d=DAY, start=time(7), end=time(18, 45), brk=45, **kw):
        return self.add(TimeEntry(tenant_id=DEFAULT_TENANT_ID, user_id=self.user.id, date=d,
                                  start_time=start, end_time=end, break_minutes=brk, **kw))

    def cr(self, **kw):
        values = dict(request_type=ChangeRequestType.CREATE, proposed_date=DAY, proposed_start_time=time(7),
                      proposed_end_time=time(18, 45), proposed_break_minutes=45, reason="Nachtrag",
                      user_id=self.user.id)
        return self.add(ChangeRequest(tenant_id=DEFAULT_TENANT_ID, entry_kind="time_entry",
                                      status=ChangeRequestStatus.PENDING, **{**values, **kw}))

    def entries(self):
        self.db.expire_all()
        return self.db.query(TimeEntry).order_by(TimeEntry.date, TimeEntry.start_time).all()

    def requests(self):
        self.db.expire_all()
        return self.db.query(ChangeRequest).all()

    def sources(self):
        return [a.source for a in self.db.query(TimeEntryAuditLog).order_by(TimeEntryAuditLog.created_at).all()]


@pytest.fixture
def world(db, test_user, test_admin):
    yield World(db, test_user, test_admin)
    test_app.dependency_overrides.clear()


def _hard(warnings):
    return [w for w in warnings if w.startswith("DAILY_HOURS_HARD:")]


def _missing(resp):
    """422, an der die Oberfläche die fehlende Begründung erkennt."""
    assert resp.status_code == 422, resp.text
    detail = resp.json()["detail"]
    assert isinstance(detail, str) and HINT in detail and "Pause" not in detail
    return detail


class TestEmployeeCreate:
    def test_without_reason_422_and_nothing_saved(self, world):
        detail = _missing(world.create())
        assert "würde 11:00 h betragen" in detail and "Höchstgrenze von 10 h (§3 ArbZG)" in detail
        assert world.entries() == [] and world.requests() == []

    @pytest.mark.parametrize("reason", ["kurz", "   Notfall   "])
    def test_short_reason_422(self, world, reason):
        assert "mindestens 10 Zeichen" in _missing(world.create(max_hours_exception_reason=reason))
        assert world.requests() == []

    def test_with_reason_becomes_request_and_approval_saves_it(self, world):
        r = world.create(max_hours_exception_reason=f"  {REASON} ")
        assert r.status_code == 202, r.text
        body = r.json()
        assert body["status"] == "pending_approval"
        assert [w.split(":")[0] for w in body["warnings"]] == ["MAX_HOURS_PENDING"]
        assert world.entries() == []
        [cr] = world.requests()
        assert str(cr.id) == body["change_request_id"]
        assert (cr.proposed_max_hours_exception_reason, cr.reason, cr.break_waiver_reason) == (REASON, REASON, None)
        r = world.approve(cr)
        assert r.status_code == 200, r.text
        assert len(_hard(r.json()["warnings"])) == 1
        [entry] = world.entries()
        assert entry.max_hours_exception_reason == REASON
        assert world.sources() == ["max_hours_exception"]

    def test_break_waiver_alone_does_not_lift_the_limit(self, world):
        _missing(world.create(break_minutes=0, break_waiver_reason="Keine Vertretung da"))

    def test_both_exceptions_in_one_request(self, world):
        r = world.create(break_minutes=0, break_waiver_reason="Keine Vertretung da",
                         max_hours_exception_reason=REASON)
        assert r.status_code == 202, r.text
        assert [w.split(":")[0] for w in r.json()["warnings"]] == ["BREAK_WAIVER_PENDING", "MAX_HOURS_PENDING"]
        [cr] = world.requests()
        assert (cr.break_waiver_reason, cr.proposed_max_hours_exception_reason) == ("Keine Vertretung da", REASON)
        assert world.approve(cr).status_code == 200
        [entry] = world.entries()
        assert (entry.break_waiver_reason, entry.max_hours_exception_reason) == ("Keine Vertretung da", REASON)
        assert sorted(world.sources()) == ["break_waiver", "max_hours_exception"]

    def test_break_rule_still_checked(self, world):
        r = world.create(break_minutes=0, max_hours_exception_reason=REASON)
        assert r.status_code == 400 and "Pause" in r.json()["detail"]

    def test_reason_ignored_at_exactly_ten_hours(self, world):
        r = world.create(end_time="17:45", max_hours_exception_reason=REASON)
        assert r.status_code == 201, r.text
        assert world.entries()[0].max_hours_exception_reason is None
        assert world.sources() == ["manual"]

    def test_admin_saves_own_entry_directly(self, world):
        _missing(world.create(who=world.admin))
        r = world.create(who=world.admin, max_hours_exception_reason=REASON)
        assert r.status_code == 201, r.text
        assert r.json()["max_hours_exception_reason"] == REASON
        assert len(_hard(r.json()["warnings"])) == 1 and "DAILY_HOURS_WARNING" not in r.json()["warnings"]
        assert world.sources() == ["max_hours_exception"]

    def test_exempt_person_needs_no_reason(self, world):
        world.user.exempt_from_arbzg = True
        world.db.commit()
        assert world.create().status_code == 201


class TestEmployeeUpdate:
    def test_over_ten_hours_becomes_request(self, world):
        e = world.entry(TODAY, end=time(15, 45))
        _missing(world.update(e, end_time="18:45"))
        r = world.update(e, end_time="18:45", max_hours_exception_reason=REASON)
        assert r.status_code == 202, r.text
        assert world.entries()[0].end_time == time(15, 45)
        [cr] = world.requests()
        assert (cr.request_type, cr.proposed_end_time, cr.proposed_max_hours_exception_reason) == (
            ChangeRequestType.UPDATE, time(18, 45), REASON)
        assert world.approve(cr).status_code == 200
        assert (world.entries()[0].end_time, world.entries()[0].max_hours_exception_reason) == (time(18, 45), REASON)

    def test_correction_downwards_needs_no_reason(self, world):
        e = world.entry(TODAY, end=time(19, 45))
        r = world.update(e, end_time="18:45")
        assert r.status_code == 200, r.text
        assert len(_hard(r.json()["warnings"])) == 1
        assert world.requests() == [] and world.sources() == ["manual"]
        _missing(world.update(world.entries()[0], end_time="19:00"))

    def test_auto_closed_entry_needs_reason_even_downwards(self, world):
        e = world.entry(TODAY, end=time(19, 45), auto_closed=True)
        _missing(world.update(e, end_time="18:45"))

    def test_reason_added_later_is_saved_directly(self, world):
        e = world.entry(TODAY)
        r = world.update(e, max_hours_exception_reason=REASON)
        assert r.status_code == 200, r.text
        assert world.entries()[0].max_hours_exception_reason == REASON
        assert world.sources() == ["max_hours_exception"]
        # Reine Notizänderung und leeres Feld lassen sie stehen.
        assert world.update(e, note="Übergabe", max_hours_exception_reason="").status_code == 200
        assert world.entries()[0].max_hours_exception_reason == REASON
        assert world.sources()[-1] == "manual"

    def test_reason_goes_when_the_day_drops_below(self, world):
        e = world.entry(TODAY, max_hours_exception_reason=REASON)
        assert world.update(e, end_time="16:45").status_code == 200
        assert world.entries()[0].max_hours_exception_reason is None


    def test_stored_reason_is_replaced_only_by_request(self, world):
        """Eine genehmigte Begründung darf die Person nicht still austauschen."""
        assert world.approve(world.create(max_hours_exception_reason=REASON).json()["change_request_id"]).status_code == 200
        [e] = world.entries()
        r = world.update(e, max_hours_exception_reason=OTHER)
        assert r.status_code == 202, r.text
        assert world.entries()[0].max_hours_exception_reason == REASON
        assert world.approve(r.json()["change_request_id"]).status_code == 200
        assert world.entries()[0].max_hours_exception_reason == OTHER
        # Auch zusammen mit einer Korrektur nach unten; ohne neuen Text direkt.
        assert world.update(e, end_time="18:30", max_hours_exception_reason=REASON).status_code == 202
        world.db.query(ChangeRequest).delete()
        world.db.commit()
        assert world.update(e, end_time="18:30", max_hours_exception_reason=OTHER).status_code == 200
        # Die Verwaltung ändert direkt.
        assert world.admin_update(e, max_hours_exception_reason=REASON).status_code == 200
        assert world.entries()[0].max_hours_exception_reason == REASON

    def test_second_open_request_is_rejected(self, world):
        """Wie ``POST /api/change-requests``: je Eintrag bzw. Beginn nur ein offener Antrag."""
        e = world.entry(TODAY, end=time(15, 45))
        assert world.update(e, end_time="18:45", max_hours_exception_reason=REASON).status_code == 202
        r = world.update(e, end_time="19:30", max_hours_exception_reason=REASON)
        assert (r.status_code, r.json()["detail"]) == (
            400, "Es existiert bereits ein offener Antrag für diesen Eintrag")
        assert [c.proposed_end_time for c in world.requests()] == [time(18, 45)]
        assert world.entries()[0].end_time == time(15, 45)

    def test_second_open_request_for_a_new_entry_is_rejected(self, world):
        assert world.create(max_hours_exception_reason=REASON).status_code == 202
        r = world.create(max_hours_exception_reason=REASON)
        assert (r.status_code, r.json()["detail"]) == (
            400, "Es existiert bereits ein offener Antrag für dieses Datum und diese Uhrzeit")
        assert len(world.requests()) == 1


class TestReasonGoesWithTheOtherEntry:
    """Sinkt der Tag durch den ANDEREN Eintrag auf 10 Stunden oder weniger, entfällt
    die Begründung ebenso — an allen Wegen, die einen Eintrag ändern oder löschen."""

    def _day(self, world, d=DAY, first_end=time(13), **kw):
        a = world.entry(d, start=time(7), end=first_end, brk=0, **kw)
        b = world.entry(d, start=time(14), end=time(19), brk=0, max_hours_exception_reason=REASON)
        return a, b

    def _reason(self, world, b):
        world.db.expire_all()
        return world.db.get(TimeEntry, b.id).max_hours_exception_reason

    def test_admin_delete(self, world):
        a, b = self._day(world)
        assert world.call("DELETE", f"/api/admin/time-entries/{a.id}", None, world.admin).status_code == 204
        assert self._reason(world, b) is None
        # Der Wegfall steht im Protokoll, ohne den Text der Begründung.
        [row] = world.db.query(TimeEntryAuditLog).filter(TimeEntryAuditLog.time_entry_id == b.id).all()
        assert (row.action, row.source, row.new_note) == ("update", "manual", arbzg_utils.MAX_HOURS_REASON_DROPPED_NOTE)
        assert REASON not in (row.old_note or "")
        # Später wieder über 10 h: die alte Begründung gilt nicht weiter.
        _missing(world.admin_update(b, start_time="06:00", end_time="18:00", break_minutes=45))

    def test_own_delete(self, world):
        a, b = self._day(world, TODAY)
        assert world.call("DELETE", f"/api/time-entries/{a.id}", None).status_code == 204
        assert self._reason(world, b) is None

    def test_admin_shortens_or_moves(self, world):
        a, b = self._day(world)
        assert world.admin_update(a, end_time="12:30").status_code == 200  # 10:30 h
        assert self._reason(world, b) == REASON
        assert world.admin_update(a, end_time="12:00").status_code == 200  # genau 10:00 h
        assert self._reason(world, b) is None
        b.max_hours_exception_reason = REASON
        a.end_time = time(13)
        world.db.commit()
        assert world.admin_update(a, date="2026-12-02").status_code == 200
        assert self._reason(world, b) is None

    def test_own_shortening(self, world):
        a, b = self._day(world, TODAY)
        assert world.update(a, end_time="10:00").status_code == 200
        assert self._reason(world, b) is None

    @pytest.mark.parametrize("kind", ["update", "delete"])
    def test_approved_request(self, world, kind):
        a, b = self._day(world)
        r = world.request(request_type=kind, time_entry_id=str(a.id), proposed_end_time="10:00",
                          proposed_break_minutes=0)
        assert r.status_code == 201, r.text
        assert self._reason(world, b) == REASON
        assert world.approve(r.json()["id"]).status_code == 200
        assert self._reason(world, b) is None

    def test_xls_import_overwrites(self, world):
        from app.services import xls_import_service as xls
        a, b = self._day(world)
        row = xls.ImportedEntryIn(date=DAY, start_time=time(7), end_time=time(11), break_minutes=0, note=None,
                                  has_conflict=True, arbzg_warnings=[])
        result = xls.execute_import(world.user.id, [row], True, world.db, world.admin.id, "x.xls",
                                    tenant_id=DEFAULT_TENANT_ID)
        assert result.overwritten == 1, result
        assert self._reason(world, b) is None

    def test_stale_reason_never_covers_new_time(self, world):
        """Neukappung nach einer Arbeitszeit-Änderung kann einen Tag senken, ohne den
        Text zu löschen — neue Zeit über 10 h braucht dann trotzdem eine Begründung."""
        e = world.entry(end=time(15, 45), max_hours_exception_reason=REASON)
        _missing(world.admin_update(e, end_time="18:45"))


class TestAdminRoutes:
    def test_create(self, world):
        _missing(world.admin_create())
        r = world.admin_create(max_hours_exception_reason=REASON)
        assert r.status_code == 201, r.text
        assert r.json()["max_hours_exception_reason"] == REASON
        assert len(_hard(r.json()["warnings"])) == 1
        assert world.sources() == ["max_hours_exception"]

    def test_second_entry_counts_the_whole_day(self, world):
        world.entry(end=time(13), brk=0)
        r = world.admin_create(start_time="14:00", end_time="19:00", break_minutes=0)
        assert "würde 11:00 h betragen" in _missing(r)

    def test_update(self, world):
        e = world.entry(end=time(15, 45))
        _missing(world.admin_update(e, end_time="18:45"))
        r = world.admin_update(e, end_time="18:45", max_hours_exception_reason=REASON)
        assert r.status_code == 200, r.text
        assert world.entries()[0].max_hours_exception_reason == REASON
        assert world.sources() == ["max_hours_exception"]
        # Neue Zeit über 10 h: die gespeicherte Begründung gilt am selben Tag weiter …
        assert world.admin_update(e, end_time="19:00").status_code == 200
        # … am anderen Tag nicht.
        _missing(world.admin_update(e, date="2026-12-02"))

    def test_downwards_without_reason_unless_auto_closed(self, world):
        e = world.entry(end=time(19, 45))
        assert world.admin_update(e, end_time="18:45").status_code == 200
        e.auto_closed = True
        world.db.commit()
        _missing(world.admin_update(e, end_time="18:15"))


class TestClockOut:
    def _out(self, world, **body):
        world.entry(TODAY, start=time(8), end=None, brk=0)
        r = world.call("POST", "/api/time-entries/clock-out", {"break_minutes": 60, **body})
        assert r.status_code == 200, r.text
        [warning] = _hard(r.json()["warnings"])
        return world.entries()[0], warning

    def test_never_blocks(self, world):
        entry, warning = self._out(world)
        assert entry.end_time == time(20) and entry.max_hours_exception_reason is None
        assert HINT in warning and "nachtragen" in warning

    def test_reason_is_saved(self, world):
        entry, warning = self._out(world, max_hours_exception_reason=REASON)
        assert entry.max_hours_exception_reason == REASON and HINT not in warning
        assert sorted(world.sources()) == ["clock_out", "max_hours_exception"]

    def test_short_reason_only_warns(self, world):
        entry, warning = self._out(world, max_hours_exception_reason="kurz")
        assert entry.end_time == time(20) and entry.max_hours_exception_reason is None
        assert "mindestens 10 Zeichen" in warning


class TestRequests:
    def test_submit(self, world):
        _missing(world.request())
        r = world.request(proposed_max_hours_exception_reason=REASON)
        assert r.status_code == 201, r.text
        assert r.json()["proposed_max_hours_exception_reason"] == REASON
        assert len(_hard(r.json()["warnings"])) == 1

    def test_reason_not_stored_below_ten_hours(self, world):
        r = world.request(proposed_end_time="16:45", proposed_max_hours_exception_reason=REASON)
        assert r.status_code == 201 and r.json()["proposed_max_hours_exception_reason"] is None

    def test_preview(self, world):
        _missing(world.request("preview"))
        r = world.request("preview", proposed_max_hours_exception_reason=REASON)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["approval_blocker"] is None and body["days"][0]["actual_after"] == 11
        [warning] = [w for w in body["warnings"] if "Höchstgrenze" in w]
        assert "DAILY_HOURS_HARD" not in warning
        assert world.entries() == [] and world.requests() == []

    def test_approval_asks_the_reviewer_when_the_reason_is_missing(self, world):
        """Seit dem Antrag kam ein Eintrag dazu: die genehmigende Person ergänzt."""
        cr = world.cr(proposed_end_time=time(13), proposed_break_minutes=0)
        world.entry(start=time(14), end=time(19), brk=0)
        _missing(world.approve(cr))
        assert "mindestens 10 Zeichen" in _missing(world.approve(cr, max_hours_exception_reason="kurz"))
        assert world.requests()[0].status == ChangeRequestStatus.PENDING and len(world.entries()) == 1
        r = world.approve(cr, max_hours_exception_reason=OTHER)
        assert r.status_code == 200, r.text
        assert world.entries()[0].max_hours_exception_reason == OTHER

    def test_reason_of_the_request_wins(self, world):
        cr = world.cr(proposed_max_hours_exception_reason=REASON)
        assert world.approve(cr, max_hours_exception_reason=OTHER).status_code == 200
        assert world.entries()[0].max_hours_exception_reason == REASON

    def test_bulk_reports_the_missing_reason_per_item(self, world):
        ok = world.cr(proposed_max_hours_exception_reason=REASON)
        missing = world.cr(proposed_date=date(2026, 12, 2))
        r = world.call("POST", "/api/admin/change-requests/bulk-review",
                       {"action": "approve", "request_ids": [str(ok.id), str(missing.id)]}, world.admin)
        assert r.status_code == 200, r.text
        assert [i["status"] for i in r.json()["items"]] == ["approved", "failed"]
        assert HINT in r.json()["items"][1]["error"]

    def test_sole_admin_may_approve_own_request(self, world):
        """Nur die Pausenausnahme verlangt eine zweite Person."""
        cr = world.cr(user_id=world.admin.id, proposed_max_hours_exception_reason=REASON)
        assert world.approve(cr).status_code == 200

    def test_ordinary_four_eyes_rule_applies(self, world):
        world.add(User(username="zweite", email="z@example.invalid", password_hash="x", first_name="Petra",
                       last_name="Schulz", role=UserRole.ADMIN, weekly_hours=40, vacation_days=30,
                       work_days_per_week=5, is_active=True, tenant_id=DEFAULT_TENANT_ID))
        cr = world.cr(user_id=world.admin.id, proposed_max_hours_exception_reason=REASON)
        assert world.approve(cr).status_code == 403


def test_one_rule_for_all_input_routes():
    """Kein Router entscheidet die 10-h-Grenze noch selbst."""
    import inspect
    from app.routers import admin_change_requests, admin_time_entries, change_requests
    for module in (te, admin_time_entries, change_requests, admin_change_requests):
        source = inspect.getsource(module)
        assert "enforce_max_hours(" in source, module.__name__
        assert "würde {format_hours_hm(daily_hours" not in source, module.__name__
    assert len(arbzg_utils.MAX_HOURS_SOURCE) <= 40
    assert arbzg_utils.MAX_HOURS_SOURCE in audit_chain_service._CR_SOURCES


class TestOutputs:
    def test_report_names_and_counts(self, world):
        world.entry(end=time(13), brk=0, max_hours_exception_reason=REASON)
        world.entry(start=time(14), end=time(19), brk=0, max_hours_exception_reason=OTHER)
        world.entry(date(2026, 12, 2))
        report = reports.get_arbzg_limits(year=2026, month=12, db=world.db, current_user=world.admin)
        row = next(r for r in report["employees"] if r["user_id"] == str(world.user.id))
        assert [(d["reason"], d["reason_missing"]) for d in row["days_over_10h"]] == [
            (f"{REASON} | {OTHER}", False), (None, True)]
        assert (report["total_days_over_10h"], report["total_days_over_10h_without_reason"]) == (2, 1)

    @pytest.mark.parametrize("absence", [False, True])
    def test_exports_carry_the_reason(self, world, absence):
        from openpyxl import load_workbook
        world.entry(note="Übergabe", max_hours_exception_reason=REASON)
        if absence:
            world.add(Absence(user_id=world.user.id, tenant_id=DEFAULT_TENANT_ID, date=DAY, half_day=True,
                              type=AbsenceType.VACATION, hours=4, note="Urlaubsnotiz"))
        expected = f"Mehr als 10 Stunden: {REASON} | " + ("Urlaubsnotiz" if absence else "Übergabe")

        def cells(bio, ods):
            bio.seek(0)
            if ods:
                from odf import table, teletype
                from odf.opendocument import load
                return {teletype.extractText(c) for c in load(bio).getElementsByType(table.TableCell)}
            return {c.value for s in load_workbook(bio) for r in s.iter_rows() for c in r}

        db, tid = world.db, DEFAULT_TENANT_ID
        for service, ods in ((export_service, False), (ods_export_service, True)):
            month = service.generate_monthly_report(db, 2026, 12, tenant_id=tid)
            year = service.generate_yearly_report(db, 2026, tenant_id=tid)
            assert expected in cells(month, ods), (service.__name__, "Monat")
            assert expected in cells(year, ods), (service.__name__, "Jahr")

    def test_formula_text_is_neutralized(self):
        entry = TimeEntry(max_hours_exception_reason="=1+1 Notfall")
        [remark] = export_service.max_hours_remarks([entry])
        assert not remark.startswith("=")

    def test_journal(self, world):
        world.entry(max_hours_exception_reason=REASON)
        days = journal_service.get_journal(world.db, world.user, 2026, 12)["days"]
        [entry] = [e for d in days for e in d["time_entries"]]
        assert entry["max_hours_exception_reason"] == REASON

    def test_personal_data_exports(self, world):
        from app.routers import superadmin
        entry = world.entry(max_hours_exception_reason=REASON, break_waiver_reason="Keine Vertretung da",
                            sunday_exception_reason="Notdienst")
        cr = world.cr(proposed_max_hours_exception_reason=REASON, break_waiver_reason="Keine Vertretung da")
        for row in (lifecycle_service._time_entry_dict(entry), superadmin._time_entry_dict(entry)):
            assert (row["max_hours_exception_reason"], row["break_waiver_reason"]) == (REASON, "Keine Vertretung da")
        row = lifecycle_service._change_request_dict(cr)
        assert (row["proposed_max_hours_exception_reason"], row["break_waiver_reason"]) == (REASON, "Keine Vertretung da")
        r = world.call("GET", "/api/auth/me/export", None)
        assert r.status_code == 200, r.text
        [row] = r.json()["zeiteintraege"]
        assert (row["max_hours_exception_reason"], row["break_waiver_reason"], row["sunday_exception_reason"]) == (
            REASON, "Keine Vertretung da", "Notdienst")
