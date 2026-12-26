"""Arbeitszeit-Änderung, nachdem Betriebsferien eingetragen sind (R-RF-01).

Bekommt ein Tag durch eine Arbeitszeit-Änderung (Anlegen oder Löschen) neu ein
Soll, bucht PraxisZeit den Schließtag dort in derselben Transaktion nach — mit
derselben Buchungslogik wie beim Anlegen der Schließung (gearbeitete Tage, Tage
ohne Soll, ``free``-Sondertage bleiben frei) und vor der #314-Neuaufteilung.
Das Ergebnis hängt nicht mehr davon ab, ob die Betriebsferien vor oder nach der
Änderung eingetragen wurden. Vergangene Schließtage offener Jahre werden wie bei
R4-B2-01 gebucht, abgeschlossene Jahre nur gemeldet. Die Vorschau zeigt
dieselben Zahlen wie das Speichern und schreibt nichts."""
import uuid
from datetime import date, time

import pytest

from app.models import Absence, TimeEntry, TimeEntryAuditLog, User, YearCarryover
from app.models.system_setting import SystemSetting
from app.services import calculation_service as cs
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client, freeze

PW = "Kiefernzapfen-73Q-w"
RETRO = {"retroactive_reason_type": "einvernehmlich",
         "retroactive_reason_text": "Vertrag rückwirkend angepasst, mit der Mitarbeiterin abgestimmt",
         "wage_risk_confirmed": True}
JAN = (date(2027, 1, 1), date(2027, 1, 31))


@pytest.fixture
def c(db, default_tenant, test_admin, monkeypatch):
    freeze(monkeypatch, date(2026, 12, 1), time(9, 0))
    cl = admin_client(db, test_admin)
    yield cl
    test_app.dependency_overrides.clear()


def _toggle(db, on: bool):
    db.merge(SystemSetting(key="closure_overtime_after_vacation", tenant_id=DEFAULT_TENANT_ID,
                           value="true" if on else "false"))
    db.commit()


def _plan(fri: float) -> dict:
    """Tagesplan Mo–Do 8 h, Freitag ``fri``."""
    days = 4 + (1 if fri else 0)
    return dict(weekly_hours=32 + fri, use_daily_schedule=True, work_days_per_week=days,
                hours_monday=8, hours_tuesday=8, hours_wednesday=8, hours_thursday=8, hours_friday=fri)


def _user(c, name, fri: float, first="2026-01-01"):
    body = dict(username=name, first_name="Frieda", last_name=name.capitalize(), vacation_days=30,
                password=PW, role="employee", first_work_day=first, **_plan(fri))
    r = c.post("/api/admin/users", json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()["user"]["id"]


def _closure(c, a, b, name="Winterpause"):
    r = c.post("/api/company-closures/", json={"name": name, "start_date": a, "end_date": b,
                                               "counts_as_vacation": True})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _change(c, uid, eff, fri, retro=False):
    body = dict(effective_from=eff, vacation_days=30, **_plan(fri))
    if retro:
        body.update(RETRO)
    return c.post(f"/api/admin/users/{uid}/working-hours-changes", json=body)


def _rows(db, uid, lo, hi):
    db.expire_all()
    return [(a.date, a.type.value, float(a.hours)) for a in db.query(Absence).filter(
        Absence.user_id == uuid.UUID(uid), Absence.date >= lo, Absence.date <= hi,
    ).order_by(Absence.date)]


def _numbers(db, uid, year, month):
    db.expire_all()
    u = db.get(User, uuid.UUID(uid))
    return (float(cs.get_monthly_target(db, u, year, month)),
            float(cs.get_vacation_account(db, u, year)["used_days"]))


@pytest.mark.parametrize("on", [False, True])
def test_new_friday_books_existing_closure_like_reverse_order(db, c, on):
    _toggle(db, on)
    uid = _user(c, "frneu", fri=0)
    ref = _user(c, "frref", fri=0)
    r = _change(c, ref, "2027-01-01", fri=8)            # Referenz: erst Änderung …
    assert r.status_code in (200, 201), r.text
    _closure(c, "2027-01-04", "2027-01-08")             # … dann Betriebsferien
    assert [d.day for d, *_ in _rows(db, uid, *JAN)] == [4, 5, 6, 7]

    r = _change(c, uid, "2027-01-01", fri=8)            # umgekehrte Reihenfolge
    assert r.status_code in (200, 201), r.text
    assert _rows(db, uid, *JAN) == _rows(db, ref, *JAN)
    assert [d.day for d, *_ in _rows(db, uid, *JAN)] == [4, 5, 6, 7, 8]
    assert _numbers(db, uid, 2027, 1) == _numbers(db, ref, 2027, 1)
    assert "1 Schließtag" in (r.json().get("warning") or "")


def test_preview_shows_the_saved_numbers_and_writes_nothing(db, c):
    uid = _user(c, "frprev", fri=0)
    _closure(c, "2027-01-04", "2027-01-08")
    body = dict(effective_from="2027-01-01", vacation_days=30, **_plan(8))
    logs_before = db.query(TimeEntryAuditLog).count()

    p = c.post(f"/api/admin/users/{uid}/working-hours-changes/preview", json=body)
    assert p.status_code == 200, p.text
    assert db.query(TimeEntryAuditLog).count() == logs_before
    assert [d.day for d, *_ in _rows(db, uid, *JAN)] == [4, 5, 6, 7]   # nichts gebucht

    r = c.post(f"/api/admin/users/{uid}/working-hours-changes", json=body)
    assert r.status_code in (200, 201), r.text
    _, used = _numbers(db, uid, 2027, 1)
    assert p.json()["vacation_days_after"] == used == 5.0
    assert p.json()["vacation_days_before"] == 4.0


def test_deleting_change_books_closure_day_that_gets_target_back(db, c):
    uid = _user(c, "frdel", fri=8)
    r = _change(c, uid, "2027-01-01", fri=0)
    assert r.status_code in (200, 201), r.text
    wid = r.json()["id"]
    _closure(c, "2027-01-04", "2027-01-08")
    assert [d.day for d, *_ in _rows(db, uid, *JAN)] == [4, 5, 6, 7]

    p = c.request("POST", f"/api/admin/users/{uid}/working-hours-changes/{wid}/delete-preview", json={})
    r = c.request("DELETE", f"/api/admin/users/{uid}/working-hours-changes/{wid}", json={})
    assert r.status_code in (200, 204), r.text
    assert [d.day for d, *_ in _rows(db, uid, *JAN)] == [4, 5, 6, 7, 8]
    assert p.status_code == 200, p.text
    assert p.json()["vacation_days_after"] == _numbers(db, uid, 2027, 1)[1] == 5.0
    assert "1 Schließtag" in (r.json().get("warning") or "")


def test_past_closure_in_open_year_is_booked_except_worked_day(db, c):
    uid = _user(c, "frpast", fri=0)
    _closure(c, "2026-08-03", "2026-08-14", name="Sommerpause")
    aug = (date(2026, 8, 1), date(2026, 8, 31))
    assert [d.day for d, *_ in _rows(db, uid, *aug)] == [3, 4, 5, 6, 10, 11, 12, 13]
    db.add(TimeEntry(user_id=uuid.UUID(uid), tenant_id=DEFAULT_TENANT_ID, date=date(2026, 8, 14),
                     start_time=time(8, 0), end_time=time(12, 0), break_minutes=0))
    db.commit()

    r = _change(c, uid, "2026-07-01", fri=8, retro=True)
    assert r.status_code in (200, 201), r.text
    assert [d.day for d, *_ in _rows(db, uid, *aug)] == [3, 4, 5, 6, 7, 10, 11, 12, 13]
    assert "1 Schließtag" in r.json()["warning"]


def test_closed_year_is_only_reported(db, c):
    uid = _user(c, "frclosed", fri=0, first="2025-01-01")
    _closure(c, "2025-08-04", "2025-08-08", name="Sommerpause 2025")
    db.add(YearCarryover(user_id=uuid.UUID(uid), tenant_id=DEFAULT_TENANT_ID, year=2026,
                         overtime_hours=0, vacation_days=0, source="year_closing"))
    db.commit()
    aug25 = (date(2025, 8, 1), date(2025, 8, 31))
    before = _rows(db, uid, *aug25)

    r = _change(c, uid, "2025-07-01", fri=8, retro=True)
    assert r.status_code in (200, 201), r.text
    assert _rows(db, uid, *aug25) == before
    assert "2025" in (r.json().get("warning") or "")


def test_closure_day_deleted_on_purpose_stays_empty(db, c):
    """Nur Tage, die NEU ein Soll bekommen: ein bewusst entfernter Schließtag an
    einem Tag, der schon vorher Soll hatte, kommt nicht zurück (#511)."""
    uid = _user(c, "frkeep", fri=0)
    _closure(c, "2027-01-04", "2027-01-08")
    thu = db.query(Absence).filter(Absence.user_id == uuid.UUID(uid), Absence.date == date(2027, 1, 7)).one()
    r = c.delete(f"/api/absences/{thu.id}")
    assert r.status_code in (200, 204), r.text

    r = _change(c, uid, "2027-01-01", fri=8)
    assert r.status_code in (200, 201), r.text
    assert [d.day for d, *_ in _rows(db, uid, *JAN)] == [4, 5, 6, 8]


def _closure_rebook_logs(db, uid):
    db.expire_all()
    return [r.new_note for r in db.query(TimeEntryAuditLog).filter(
        TimeEntryAuditLog.user_id == uuid.UUID(uid),
        TimeEntryAuditLog.time_entry_id.is_(None),
        TimeEntryAuditLog.action == "create",
        TimeEntryAuditLog.new_note.like("Betriebsferien %nachgebucht%"),
    )]


def test_rebooking_writes_summary_row_like_window_change(db, c):
    """Wie beim verschobenen Beschäftigungszeitraum (R5-E1-02): das Nachbuchen
    steht als Sammelzeile im Protokoll der Person — beim Anlegen und beim
    Löschen der Änderung, nie in der Vorschau."""
    uid = _user(c, "frlog", fri=0)
    _closure(c, "2027-01-04", "2027-01-08")
    body = dict(effective_from="2027-01-01", vacation_days=30, **_plan(8))
    p = c.post(f"/api/admin/users/{uid}/working-hours-changes/preview", json=body)
    assert p.status_code == 200, p.text
    assert _closure_rebook_logs(db, uid) == []

    r = c.post(f"/api/admin/users/{uid}/working-hours-changes", json=body)
    assert r.status_code in (200, 201), r.text
    notes = _closure_rebook_logs(db, uid)
    assert len(notes) == 1 and "1 Abwesenheit(en) nachgebucht" in notes[0], notes
    assert "Winterpause" in notes[0]

    uid2 = _user(c, "frlogdel", fri=8)
    r = _change(c, uid2, "2027-01-01", fri=0)
    wid = r.json()["id"]
    _closure(c, "2027-01-11", "2027-01-15", name="Zweite Pause")
    r = c.request("DELETE", f"/api/admin/users/{uid2}/working-hours-changes/{wid}", json={})
    assert r.status_code in (200, 204), r.text
    notes = [n for n in _closure_rebook_logs(db, uid2) if "Zweite Pause" in n]
    assert len(notes) == 1 and "1 Abwesenheit(en) nachgebucht" in notes[0], notes


# --- R-RF-03: Schließtage an Tagen, die ihr Soll VERLIEREN --------------------

def _closure_delete_logs(db, uid):
    db.expire_all()
    return [r.old_note for r in db.query(TimeEntryAuditLog).filter(
        TimeEntryAuditLog.user_id == uuid.UUID(uid),
        TimeEntryAuditLog.time_entry_id.is_(None),
        TimeEntryAuditLog.action == "delete",
        TimeEntryAuditLog.old_note.like("Betriebsferien %gelöscht%"),
    )]


@pytest.mark.parametrize("on", [False, True])
def test_friday_losing_target_drops_closure_row_like_reverse_order(db, c, on):
    """R-RF-03: verliert der Freitag sein Soll, fällt die Schließtag-Zeile weg —
    wie bei umgekehrter Reihenfolge (die Schließung bucht dort nichts)."""
    _toggle(db, on)
    uid = _user(c, "frweg", fri=8)
    ref = _user(c, "frwegref", fri=8)
    assert _change(c, ref, "2027-01-01", fri=0).status_code in (200, 201)
    _closure(c, "2027-01-04", "2027-01-08")
    assert [d.day for d, *_ in _rows(db, uid, *JAN)] == [4, 5, 6, 7, 8]

    r = _change(c, uid, "2027-01-01", fri=0)
    assert r.status_code in (200, 201), r.text
    assert _rows(db, uid, *JAN) == _rows(db, ref, *JAN)
    assert [d.day for d, *_ in _rows(db, uid, *JAN)] == [4, 5, 6, 7]
    assert "Tagen ohne Soll entfernt: 1 Schließtag" in (r.json().get("warning") or "")
    notes = _closure_delete_logs(db, uid)
    assert len(notes) == 1 and "1 generierte Abwesenheit(en) gelöscht" in notes[0], notes


def test_create_then_delete_change_restores_closure_rows(db, c):
    """R-RF-03 (Umkehrprobe): Anlegen bucht den neuen Freitag, Löschen räumt ihn
    wieder — Ausgangszustand."""
    uid = _user(c, "frundo", fri=0)
    _closure(c, "2027-01-04", "2027-01-08")
    before = _rows(db, uid, *JAN)
    r = _change(c, uid, "2027-01-01", fri=8)
    assert r.status_code in (200, 201), r.text
    wid = r.json()["id"]
    assert len(_rows(db, uid, *JAN)) == 5
    p = c.request("POST", f"/api/admin/users/{uid}/working-hours-changes/{wid}/delete-preview", json={})
    assert p.status_code == 200, p.text
    assert len(_rows(db, uid, *JAN)) == 5          # Vorschau schreibt nichts
    r = c.request("DELETE", f"/api/admin/users/{uid}/working-hours-changes/{wid}", json={})
    assert r.status_code in (200, 204), r.text
    assert _rows(db, uid, *JAN) == before


def test_overtime_closure_rows_follow_new_daily_target_314(db, c):
    """R-RF-03: mit #314 an tragen Schließtage als Überstundenausgleich das neue
    Tagessoll wie bei umgekehrter Reihenfolge (nicht die alten Stunden)."""
    _toggle(db, True)

    def mk(name):
        body = dict(username=name, first_name="Frieda", last_name=name.capitalize(), vacation_days=1,
                    password=PW, role="employee", first_work_day="2027-01-01", **_plan(8))
        r = c.post("/api/admin/users", json=body)
        assert r.status_code in (200, 201), r.text
        return r.json()["user"]["id"]

    six = dict(weekly_hours=30, use_daily_schedule=True, work_days_per_week=5, hours_monday=6,
               hours_tuesday=6, hours_wednesday=6, hours_thursday=6, hours_friday=6)
    uid, ref = mk("frot"), mk("frotref")
    assert c.post(f"/api/admin/users/{ref}/working-hours-changes",
                  json=dict(effective_from="2027-01-01", vacation_days=1, **six)).status_code in (200, 201)
    _closure(c, "2027-01-04", "2027-01-08")
    assert "overtime" in [t for _, t, _ in _rows(db, uid, *JAN)]
    r = c.post(f"/api/admin/users/{uid}/working-hours-changes",
               json=dict(effective_from="2027-01-01", vacation_days=1, **six))
    assert r.status_code in (200, 201), r.text
    assert _rows(db, uid, *JAN) == _rows(db, ref, *JAN)
    assert {h for *_, h in _rows(db, uid, *JAN)} == {6.0}


@pytest.mark.parametrize("field", ["receives_company_closures", "is_active"])
def test_non_participant_keeps_closure_row_through_change_and_delete(db, c, field):
    """Release-Review 1.29.0: wer (nicht mehr) teilnimmt oder inaktiv ist, behält
    stehengebliebene Schließtag-Zeilen (R-RF-02 lässt sie als Beleg stehen) — die
    R-RF-03-Aufräumung fasst sie wie B5 nicht an, sonst bucht das Löschen der
    Änderung den Tag nie wieder (Nachbuchen gilt nur für Teilnehmende)."""
    uid = _user(c, f"frnt{field[:4]}", fri=8)
    _closure(c, "2027-01-04", "2027-01-08")
    before = _rows(db, uid, *JAN)
    assert [d.day for d, *_ in before] == [4, 5, 6, 7, 8]
    u = db.get(User, uuid.UUID(uid))
    setattr(u, field, False)
    db.commit()

    r = _change(c, uid, "2027-01-01", fri=0)
    assert r.status_code in (200, 201), r.text
    assert [d.day for d, *_ in _rows(db, uid, *JAN)] == [4, 5, 6, 7, 8]
    assert "Tagen ohne Soll entfernt" not in (r.json().get("warning") or "")
    r = c.request("DELETE", f"/api/admin/users/{uid}/working-hours-changes/{r.json()['id']}", json={})
    assert r.status_code in (200, 204), r.text
    assert _rows(db, uid, *JAN) == before
