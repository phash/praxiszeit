"""#628: Vorschau eines Änderungsantrags (``POST /api/change-requests/preview``).

Kern jedes Falls: Die Vorschau nennt genau die Werte, die nach echtem Stellen und
echter Genehmigung in der Datenbank stehen — und hinterlässt selbst nichts, auch
kein Protokoll. Heute = Donnerstag, 03.12.2026; Tagessoll 8 h.
"""
import json
from datetime import date, datetime, time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

import app.routers.time_entries as te
from app.database import Base, get_db
from app.middleware.auth import get_current_user, require_admin
from app.models import (
    Absence, AbsenceReason, AbsenceType, ChangeRequest, PublicHoliday, TimeEntry, User, UserRole, YearCarryover,
)
from app.models.system_setting import SystemSetting
from app.routers import change_requests
from app.services import calculation_service as cs
from app.services import timezone_service
from app.services.timezone_service import LOCAL_TZ
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import (  # noqa: F401 — Fixtures
    _db_session, admin_user, employee_user, endpoints_app, tenant,
)
from tests.wh_change_helpers import freeze
from tests.work_blocks_fixtures import K_BLOCKS, block_week

TODAY = date(2026, 12, 3)
ANCHOR = date(2026, 11, 2)   # Montag: erster Eintrag, Start des Überstundenkontos
MON, TUE, WED = date(2026, 11, 9), date(2026, 11, 10), date(2026, 11, 11)
URL = "/api/change-requests/"


@pytest.fixture(autouse=True)
def _clock(monkeypatch):
    freeze(monkeypatch, TODAY, time(20, 0))
    monkeypatch.setattr(te, "_today_local", lambda: TODAY)
    monkeypatch.setattr(te, "_now_local", lambda: datetime.combine(TODAY, time(20, 0), tzinfo=LOCAL_TZ))
    # Eigener Name im Router: ohne ihn galt dort die echte Uhr (vor 12 Uhr rot).
    monkeypatch.setattr(change_requests, "now_local", timezone_service.now_local)


class World:
    """Eine Praxis mit beschäftigter Person und Verwaltung über dieselbe Sitzung."""

    def __init__(self, db, user, admin):
        self.db, self.user, self.admin, self.who = db, user, admin, user

        def _db():
            yield db
        endpoints_app.dependency_overrides[get_db] = _db
        endpoints_app.dependency_overrides[get_current_user] = lambda: self.who
        endpoints_app.dependency_overrides[require_admin] = lambda: self.admin
        self.client = TestClient(endpoints_app)

    def post(self, url, body, who=None):
        self.who = who or self.user
        return self.client.post(url, json=body)

    def preview(self, body, who=None):
        """Vorschau; nebenbei: kein Commit, keine geänderte Zeile."""
        before, commits = dump(self.db), []
        hook = lambda session: commits.append(1)  # noqa: E731
        event.listen(self.db, "before_commit", hook)
        try:
            r = self.post(URL + "preview", body, who)
        finally:
            event.remove(self.db, "before_commit", hook)
        assert not commits, "die Vorschau hat committet"
        assert not (self.db.new or self.db.dirty or self.db.deleted)
        assert dump(self.db) == before, "die Vorschau hat Spuren hinterlassen"
        return r

    def submit(self, body, who=None):
        r = self.post(URL, body, who)
        assert r.status_code == 201, r.text
        return r.json()["id"]

    def review(self, cr_id):
        return self.post(f"/api/admin/change-requests/{cr_id}/review", {"action": "approve"}, self.admin)

    def entry(self, d, start=time(8), end=time(16, 30), brk=30, **kw):
        e = TimeEntry(tenant_id=DEFAULT_TENANT_ID, user_id=self.user.id, date=d, start_time=start,
                      end_time=end, break_minutes=brk, **kw)
        return self.add(e)

    def absence(self, d, typ=AbsenceType.VACATION, hours=8, **kw):
        return self.add(Absence(tenant_id=DEFAULT_TENANT_ID, user_id=self.user.id, date=d, type=typ,
                                hours=hours, half_day=False, **kw))

    def setting(self, key, value):
        self.db.merge(SystemSetting(key=key, tenant_id=DEFAULT_TENANT_ID, value=value))
        self.db.commit()

    def closure(self, start, end):
        r = self.post("/api/company-closures/", {
            "name": "Betriebsferien", "start_date": start.isoformat(), "end_date": end.isoformat(),
            "counts_as_vacation": True}, self.admin)
        assert r.status_code == 201, r.text

    def add(self, row):
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row


@pytest.fixture
def world(_db_session, employee_user, admin_user):
    employee_user.first_name, employee_user.last_name = "Petra", "Schulz"
    admin_user.receives_company_closures = False
    _db_session.commit()
    w = World(_db_session, employee_user, admin_user)
    w.entry(ANCHOR)
    yield w
    endpoints_app.dependency_overrides.clear()


def dump(db) -> dict:
    """Alle Zeilen aller Tabellen — frisch aus der Datenbank."""
    db.expire_all()
    return {t.name: sorted(repr(tuple(row)) for row in db.execute(t.select()))
            for t in Base.metadata.sorted_tables}


def measure(w, days) -> dict:
    """Dieselben Größen wie die Vorschau, unabhängig von ihr aus der Datenbank."""
    db, u = w.db, w.user
    db.expire_all()
    absences = {}
    for a in db.query(Absence).filter(Absence.user_id == u.id, Absence.date.in_(days)):
        absences[a.date] = a.reason_id and "eigen" or a.type.value
    return {
        "actual": {d: float(cs.get_range_actual(db, u, d, d)) for d in days},
        "absences": absences,
        "overtime": float(cs.get_overtime_account(db, u, TODAY.year, TODAY.month,
                                                  cutoff_date=cs.get_soll_cutoff_date(db, u, TODAY))),
        "vacation": {y: float(cs.get_vacation_account(db, u, y)["remaining_days"]) for y in (2025, 2026, 2027)},
        "entries": {(e.id, e.date, e.start_time, e.end_time) for e in db.query(TimeEntry).filter(
            TimeEntry.user_id == u.id)},
    }


def assert_preview_matches_approval(w, body, days, who=None) -> dict:
    """Vorschau, dann echt stellen und genehmigen; jede Zahl muss übereinstimmen."""
    days = sorted(days)
    before = measure(w, days)
    r = w.preview(body, who)
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["approval_blocker"] is None, p

    cr_id = w.submit(body, who)
    reviewed = w.review(cr_id)
    assert reviewed.status_code == 200, reviewed.text
    after = measure(w, days)

    assert [d["date"] for d in p["days"]] == [d.isoformat() for d in days]
    for row, d in zip(p["days"], days):
        assert (row["actual_before"], row["actual_after"]) == (before["actual"][d], after["actual"][d]), d
        assert row["absence_before"] == before["absences"].get(d), d
        assert row["absence_after"] == after["absences"].get(d), d
    assert p["overtime"] == {"before": before["overtime"], "after": after["overtime"]}
    shown = {v["year"]: (v["before"], v["after"]) for v in p["vacation"]}
    for year in (2025, 2026, 2027):
        real = (before["vacation"][year], after["vacation"][year])
        assert shown.get(year, real) == real
        assert year in shown or real[0] == real[1], f"Urlaub {year} geändert, aber nicht genannt"
    kept = {e[0] for e in after["entries"]}
    assert {(e["date"], e["start_time"], e["end_time"]) for e in p["removed_time_entries"]} == {
        (d.isoformat(), s.isoformat(), e.isoformat()) for i, d, s, e in before["entries"] if i not in kept}
    # Dieselben Hinweise wie an die Verwaltung, nur als Satz (Texte unten einzeln geprüft).
    p["_reviewed_warnings"] = reviewed.json()["warnings"]
    return p


def _entry_body(kind, d=None, start="08:00", end="16:30", brk=30, entry=None, **kw):
    body = {"request_type": kind, "entry_kind": "time_entry", "reason": "Korrektur", **kw}
    if d is not None:
        body.update(proposed_date=d.isoformat(), proposed_start_time=start, proposed_end_time=end,
                    proposed_break_minutes=brk)
    if entry is not None:
        body["time_entry_id"] = str(entry.id)
    return body


def _absence_body(kind, d=None, typ="vacation", absence=None, **kw):
    body = {"request_type": kind, "entry_kind": "absence", "reason": "Korrektur", **kw}
    if d is not None:
        body.update(proposed_date=d.isoformat(), proposed_absence_type=typ, proposed_absence_hours=8)
    if absence is not None:
        body["absence_id"] = str(absence.id)
    return body


# --- Vorschau = Genehmigung, alle sechs Antragsarten ------------------------

def test_entry_create(world):
    p = assert_preview_matches_approval(world, _entry_body("create", MON), [MON])
    assert (p["days"][0]["actual_before"], p["days"][0]["actual_after"]) == (0, 8)
    assert p["overtime"]["after"] - p["overtime"]["before"] == 8
    assert p["vacation"] == [] and p["warnings"] == []


def test_entry_update_one_hour_later(world):
    e = world.entry(MON)
    p = assert_preview_matches_approval(world, _entry_body("update", MON, end="17:30", entry=e), [MON])
    assert (p["days"][0]["actual_before"], p["days"][0]["actual_after"]) == (8, 9)
    assert p["overtime"]["after"] - p["overtime"]["before"] == 1


def test_entry_update_to_another_day(world):
    e = world.entry(MON)
    p = assert_preview_matches_approval(world, _entry_body("update", TUE, entry=e), [MON, TUE])
    assert [(d["actual_before"], d["actual_after"]) for d in p["days"]] == [(8, 0), (0, 8)]
    assert p["removed_time_entries"] == []


def test_entry_delete(world):
    e = world.entry(MON)
    p = assert_preview_matches_approval(world, _entry_body("delete", entry=e), [MON])
    assert p["removed_time_entries"] == [{"date": "2026-11-09", "start_time": "08:00:00", "end_time": "16:30:00"}]


@pytest.mark.parametrize("typ", ["vacation", "sick", "training", "overtime", "other", "paid_leave"])
def test_absence_create_replaces_the_entry(world, typ):
    world.entry(MON, end=time(12), brk=0)
    p = assert_preview_matches_approval(world, _absence_body("create", MON, typ), [MON])
    assert p["days"][0]["absence_after"] == typ
    assert len(p["removed_time_entries"]) == 1
    assert [v["year"] for v in p["vacation"]] == ([2026] if typ == "vacation" else [])


def test_absence_update_changes_type(world):
    a = world.absence(MON)
    p = assert_preview_matches_approval(world, _absence_body("update", MON, "sick", a), [MON])
    [v] = p["vacation"]
    assert v["after"] - v["before"] == 1
    assert (p["days"][0]["absence_before"], p["days"][0]["absence_after"]) == ("vacation", "sick")


def test_absence_update_moves_the_day(world):
    a = world.absence(MON)
    world.entry(TUE)
    p = assert_preview_matches_approval(world, _absence_body("update", TUE, "vacation", a), [MON, TUE])
    [v] = p["vacation"]  # der Rest bleibt gleich, der Urlaub ist aber betroffen
    assert v["before"] == v["after"]
    assert len(p["removed_time_entries"]) == 1


def test_absence_delete(world):
    a = world.absence(MON)
    p = assert_preview_matches_approval(world, _absence_body("delete", absence=a), [MON])
    assert p["overtime"]["after"] - p["overtime"]["before"] == -8


def test_custom_reason_is_named(world):
    reason = world.add(AbsenceReason(tenant_id=DEFAULT_TENANT_ID, name="Notar", color="#123456",
                                     base_behavior="paid_free", is_active=True))
    r = world.preview(_absence_body("create", MON, "other", reason_id=str(reason.id)))
    assert r.json()["days"][0]["absence_after"] == "Notar"


# --- Wechselwirkungen --------------------------------------------------------

def test_mixed_day_credit_follows_the_entry(world):
    """Krank neben 6 h Arbeit (Gutschrift 2 h); Ende auf 09:00 → Gutschrift 7 h, Ist bleibt 8 h."""
    e = world.entry(MON, end=time(14), brk=0)
    world.absence(MON, AbsenceType.SICK, 2)
    p = assert_preview_matches_approval(world, _entry_body("update", MON, end="09:00", brk=0, entry=e), [MON])
    assert (p["days"][0]["actual_before"], p["days"][0]["actual_after"]) == (8, 8)


def test_closure_days_are_split_again(world):
    """#314: Der nachgetragene Urlaubstag nimmt dem letzten Schließtag das Budget."""
    world.user.vacation_days = 3
    world.db.commit()
    world.setting("closure_overtime_after_vacation", "true")
    world.closure(date(2026, 11, 23), date(2026, 11, 25))
    p = assert_preview_matches_approval(world, _absence_body("create", TUE), [TUE])
    assert p["vacation"] == [{"year": 2026, "before": 0, "after": 0}]
    # Der 10.11. ist nicht mehr leer (+8 h), der 25.11. wird Ausgleich (−8 h).
    assert p["overtime"]["before"] == p["overtime"]["after"]
    assert any("1 Schließtag jetzt Überstundenausgleich statt Urlaub" in w for w in p["warnings"])


def test_deleted_absence_inside_closure_is_refilled(world):
    """#511 + #314: Statt Krank bucht die Genehmigung den Schließtag nach."""
    a = world.absence(date(2026, 11, 24), AbsenceType.SICK)
    world.user.vacation_days = 2
    world.db.commit()
    world.setting("closure_overtime_after_vacation", "true")
    world.closure(date(2026, 11, 23), date(2026, 11, 25))
    p = assert_preview_matches_approval(world, _absence_body("delete", absence=a), [a.date])
    assert p["days"][0]["absence_after"] == "vacation"


def test_clamped_time_is_explained_to_the_employee(world):
    world.user.work_blocks = K_BLOCKS
    world.db.commit()
    p = assert_preview_matches_approval(world, _entry_body("create", MON, start="07:00", end="12:00", brk=0), [MON])
    [text] = p["warnings"]
    assert "07:00" in text and "WORK_WINDOW_CLAMPED" not in text
    assert "WORK_WINDOW_CLAMPED" in p["_reviewed_warnings"][0]


def test_credit_request_is_previewed_as_recognized(world):
    world.user.work_blocks = K_BLOCKS
    world.db.commit()
    e = world.entry(MON, start=time(7, 45), end=time(12), brk=0, raw_start_time=time(6), clamp_grace_minutes=15)
    p = assert_preview_matches_approval(
        world, _entry_body("update", MON, start="07:45", end="12:00", brk=0, entry=e, request_credit_override=True),
        [MON])
    assert (p["days"][0]["actual_before"], p["days"][0]["actual_after"]) == (4.25, 6)


def test_credit_request_for_today_counts_today(world):
    """Der einzige Antrag für heute; der Stichtag (#313) schließt den Tag mit ein."""
    world.user.work_blocks = block_week(thu=[("08:00", "12:00")])
    world.db.commit()
    e = world.entry(TODAY, start=time(7, 45), end=time(12), brk=0, raw_start_time=time(6), clamp_grace_minutes=15)
    p = assert_preview_matches_approval(
        world, _entry_body("update", TODAY, start="07:45", end="12:00", brk=0, entry=e, request_credit_override=True),
        [TODAY])
    assert p["overtime"]["after"] - p["overtime"]["before"] == pytest.approx(1.75)


@pytest.mark.parametrize("d, expected", [
    (date(2026, 11, 10), [2026, 2027]),
    (date(2025, 11, 10), [2025, 2026]),  # 2027 bleibt: aus 2025 geliehene Tage sind 2026 kein Minus
])
def test_closure_days_of_later_years_follow_the_vacation(world, d, expected):
    """#627 + #314: Der Rest zählt vorläufig in den offenen Folgejahren; ein Urlaubstag
    weniger macht dort einen Schließtag zu Überstundenausgleich."""
    world.user.created_at = datetime(2025, 1, 2, tzinfo=LOCAL_TZ)
    world.user.vacation_days = 3
    world.db.commit()
    world.setting("closure_overtime_after_vacation", "true")
    if d.year == 2025:
        world.closure(date(2026, 11, 23), date(2026, 11, 30))
    world.closure(date(2027, 1, 4), date(2027, 1, 14))
    p = assert_preview_matches_approval(world, _absence_body("create", d), [d])
    assert [v["year"] for v in p["vacation"]] == expected


def test_arbzg_hints_are_sentences(world):
    """Sechs Tage je 9 h → über 48 h; dazu zu kurze Ruhezeit nach dem Vorabend."""
    for day in range(9, 14):
        world.entry(date(2026, 11, day), start=time(13), end=time(22, 30))
    p = assert_preview_matches_approval(
        world, _entry_body("create", date(2026, 11, 14), start="07:00", brk=30), [date(2026, 11, 14)])
    assert any("48h-Grenze" in w for w in p["warnings"])
    assert any(w.startswith("Nur 8:30 h Ruhezeit") for w in p["warnings"])


def test_break_waiver(world):
    body = _entry_body("create", MON, end="15:00", brk=0, break_waiver_reason="Notfall in der Praxis")
    p = assert_preview_matches_approval(world, body, [MON])
    assert p["days"][0]["actual_after"] == 7


def test_missing_break_without_waiver_is_rejected_like_submitting(world):
    _assert_same_rejection(world, _entry_body("create", MON, end="15:00", brk=0), 400)


def test_closed_year_hint_speaks_to_the_employee(world):
    world.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=world.user.id, year=2026,
                            overtime_hours=0, vacation_days=0, source="year_closing"))
    d = date(2025, 11, 10)
    p = assert_preview_matches_approval(world, _absence_body("create", d, "sick"), [d])
    [text] = p["warnings"]
    assert "2025" in text and "Verwaltung" in text and "Carryover" not in text
    assert "Carryover 2026" in p["_reviewed_warnings"][0]


def test_overtime_account_below_zero_is_only_a_warning(world):
    """Entscheidung 4 (#628): Ausgleich ins Minus warnt, sperrt aber nicht."""
    world.entry(MON)
    p = assert_preview_matches_approval(world, _absence_body("create", MON, "overtime"), [MON])
    assert p["overtime"]["after"] < 0
    [text] = p["warnings"]
    assert text.startswith("Nach der Genehmigung läge das Stundenkonto bei −")


def test_without_hour_tracking_there_is_no_account(world):
    world.user.track_hours = False
    world.db.commit()
    p = world.preview(_absence_body("create", MON)).json()
    assert p["overtime"] is None
    [v] = p["vacation"]
    assert v["after"] - v["before"] == -1


def test_admin_as_applicant_next_to_another_admin(world):
    """Vier-Augen-Regel (A01) gilt der Genehmigung, nicht der Vorschau."""
    boss = world.add(User(
        username="petra.leitung", email="petra@example.invalid", password_hash="x", first_name="Petra",
        last_name="Schulz", role=UserRole.ADMIN, weekly_hours=40, vacation_days=30, work_days_per_week=5,
        is_active=True, tenant_id=DEFAULT_TENANT_ID))
    world.user = boss
    world.entry(ANCHOR)
    assert_preview_matches_approval(world, _entry_body("create", MON), [MON], who=boss)
    body = _entry_body("create", TUE, end="15:00", brk=0, break_waiver_reason="Notfall in der Praxis")
    assert_preview_matches_approval(world, body, [TUE], who=boss)


def test_sole_admin_cannot_get_the_own_waiver_approved(world):
    """Niemand kann diesen Antrag genehmigen: Der Grund steht schon in der Vorschau."""
    world.user = world.admin
    world.entry(ANCHOR)
    body = _entry_body("create", MON, end="15:00", brk=0, break_waiver_reason="Notfall in der Praxis")
    p = world.preview(body, world.admin).json()
    refused = world.review(world.submit(body, world.admin))
    assert refused.status_code == 403
    assert p["approval_blocker"] == refused.json()["detail"]
    assert "nur ablehnen" in p["approval_blocker"] and p["days"] == []


# --- Ablehnungen -------------------------------------------------------------

def _assert_same_rejection(world, body, status):
    preview = world.preview(body)
    real = world.post(URL, body)
    assert (preview.status_code, preview.json()) == (real.status_code, real.json())
    assert preview.status_code == status, preview.text


def test_rejected_like_submitting(world):
    e = world.entry(MON)
    colleague = world.add(User(
        username="kollegin", email="kollegin@example.invalid", password_hash="x", first_name="Anna",
        last_name="Beispiel", role=UserRole.EMPLOYEE, weekly_hours=40, vacation_days=30, work_days_per_week=5,
        is_active=True, tenant_id=DEFAULT_TENANT_ID))
    foreign = world.add(TimeEntry(tenant_id=DEFAULT_TENANT_ID, user_id=colleague.id, date=MON,
                                  start_time=time(8), end_time=time(12), break_minutes=0))
    _assert_same_rejection(world, _entry_body("create", TODAY), 400)                       # nicht vergangen
    _assert_same_rejection(world, _entry_body("create", TUE, end="19:30", brk=60), 422)    # §3
    _assert_same_rejection(world, _entry_body("create", MON, start="16:00", end="18:00", brk=0), 409)
    _assert_same_rejection(world, _entry_body("delete", entry=foreign), 404)
    _assert_same_rejection(world, {**_entry_body("create", TUE), "reason": ""}, 422)
    world.submit(_entry_body("delete", entry=e))
    _assert_same_rejection(world, _entry_body("delete", entry=e), 400)                     # offener Antrag


@pytest.mark.parametrize("case", ["feiertag", "belegt", "budget"])
def test_approval_blocker_is_the_text_of_the_approval(world, case):
    if case == "feiertag":
        world.add(PublicHoliday(tenant_id=DEFAULT_TENANT_ID, date=TUE, name="Praxisjubiläum", year=2026))
    elif case == "belegt":
        world.absence(TUE, AbsenceType.SICK)
    else:
        world.user.vacation_days = 0
        world.db.commit()
    body = _absence_body("create", TUE)
    r = world.preview(body)
    assert r.status_code == 200, r.text
    refused = world.review(world.submit(body))
    assert refused.status_code in (400, 409)
    assert r.json() == {"days": [], "overtime": None, "vacation": [], "removed_time_entries": [],
                        "approval_blocker": refused.json()["detail"], "warnings": []}


def test_taken_day_is_named_in_german(world):
    text = "Am 10.11.2026 existiert bereits eine Abwesenheit (Krank)"
    moved = world.absence(MON)
    world.absence(TUE, AbsenceType.SICK)
    assert world.preview(_absence_body("create", TUE)).json()["approval_blocker"] == text
    assert world.preview(_absence_body("update", TUE, "vacation", moved)).json()["approval_blocker"] == text


def test_unexpected_error_leaves_nothing_behind(world, monkeypatch):
    from app.services import change_request_preview_service as svc

    def boom(*a, **kw):
        raise RuntimeError("Test")
    monkeypatch.setattr(svc, "resplit_after_budget_change", boom)
    with pytest.raises(RuntimeError):
        world.preview(_absence_body("create", MON))
    assert world.db.query(ChangeRequest).count() == 0
    assert world.db.query(Absence).count() == 0
    assert not world.db.new and not world.db.dirty
