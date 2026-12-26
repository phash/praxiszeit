"""R1-B1-01: gesetzliche Feiertage für ALLE Jahre mit Datenbestand.

Bis hier legte der Dienststart nur das laufende und das nächste Jahr an, der
Bundesland-Wechsel nur Jahre, die schon Feiertage hatten. Eine Neuinstallation
im Januar mit nachgetragenem Dezember stand ohne Feiertage im Vorjahr da: volles
Soll an jedem Feiertag (Dezember Hessen 184 h statt 168 h).

Regel: `holiday_service.sync_current_and_next_year` (Start + täglicher Lauf)
füllt jedes Jahr ohne gesetzliche Feiertage zwischen dem frühesten Datenbestand
(Zeiteintrag, Abwesenheit, Eintrittsdatum) und dem nächsten Jahr. Abgeschlossene
Jahre (Übertrag Y+1 aus dem Jahresabschluss) füllt der Start NICHT still — er
nennt sie nur; der Bundesland-Wechsel (ausdrückliche Verwaltungsaktion) füllt
sie und meldet sie über `stale_year_closing_warning`. Vorhandene Feiertage,
auch eigene, bleiben unangetastet.
"""
import uuid
from datetime import date, time
from decimal import Decimal

from app.models import Absence, AbsenceType, PublicHoliday, TimeEntry, User, UserRole, YearCarryover
from app.models.system_setting import SystemSetting
from app.services import auth_service, calculation_service as cs, holiday_service
from tests.conftest import DEFAULT_TENANT_ID
from tests.wh_change_helpers import freeze


def _count(db, year, source=None):
    q = db.query(PublicHoliday).filter(PublicHoliday.tenant_id == DEFAULT_TENANT_ID,
                                       PublicHoliday.year == year)
    if source:
        q = q.filter(PublicHoliday.source == source)
    return q.count()


def _person(db, uname, first_work_day=None):
    u = User(
        tenant_id=DEFAULT_TENANT_ID, username=uname, email=f"{uname}@example.invalid",
        password_hash=auth_service.hash_password("Kalender2026!x"),
        first_name="Hanna", last_name="Winter", role=UserRole.EMPLOYEE,
        weekly_hours=Decimal("40"), vacation_days=30, work_days_per_week=5,
        first_work_day=first_work_day,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _entry(db, user, d):
    db.add(TimeEntry(tenant_id=DEFAULT_TENANT_ID, user_id=user.id, date=d,
                     start_time=time(8, 0), end_time=time(16, 30), break_minutes=30))
    db.commit()


def test_startup_fills_previous_year_with_data(db, default_tenant, monkeypatch):
    """Neuinstallation 12.01.2027, Dezember 2026 nachgetragen → 2026 bekommt Feiertage."""
    freeze(monkeypatch, date(2027, 1, 12))
    holiday_service.invalidate_holiday_cache()
    u = _person(db, "hwinter")
    _entry(db, u, date(2026, 12, 1))

    res = holiday_service.sync_current_and_next_year(db, state="Hessen", tenant_id=DEFAULT_TENANT_ID)

    assert _count(db, 2026) > 0
    assert res["filled_years"] == [2026]
    # Dezember 2026 Hessen: 23 Werktage − 25./26.12. (Fr/Sa → nur der Freitag) = 22 × 8 h
    db.expire_all()
    u = db.query(User).filter(User.id == u.id).one()
    assert cs.get_monthly_target(db, u, 2026, 12) == Decimal("176.00")


def test_startup_uses_earliest_first_work_day_and_absence(db, default_tenant, monkeypatch):
    freeze(monkeypatch, date(2027, 1, 12))
    holiday_service.invalidate_holiday_cache()
    _person(db, "frueh", first_work_day=date(2024, 7, 1))
    u = _person(db, "abwesend")
    db.add(Absence(tenant_id=DEFAULT_TENANT_ID, user_id=u.id, date=date(2025, 3, 3),
                   type=AbsenceType.SICK, hours=Decimal("8"), half_day=False))
    db.commit()

    res = holiday_service.sync_current_and_next_year(db, state="Bayern", tenant_id=DEFAULT_TENANT_ID)

    assert res["filled_years"] == [2024, 2025, 2026]
    for y in (2024, 2025, 2027, 2028):
        assert _count(db, y, "workalendar") > 0, y
    assert _count(db, 2023) == 0  # vor dem frühesten Datenbestand nichts


def test_startup_keeps_existing_and_custom_holidays(db, default_tenant, monkeypatch):
    """Ein Jahr mit gesetzlichen Feiertagen wird nicht erneut gefüllt; ein Jahr nur mit
    eigenen Feiertagen bekommt die gesetzlichen dazu, die eigenen bleiben."""
    freeze(monkeypatch, date(2027, 1, 12))
    holiday_service.invalidate_holiday_cache()
    u = _person(db, "eigen", first_work_day=date(2025, 1, 1))
    db.add(PublicHoliday(tenant_id=DEFAULT_TENANT_ID, date=date(2025, 6, 18), name="Stadtfest",
                         year=2025, is_custom=True, source="admin"))
    # 2026 hat genau einen gesetzlichen Feiertag (Teilbestand bleibt wie er ist)
    db.add(PublicHoliday(tenant_id=DEFAULT_TENANT_ID, date=date(2026, 1, 1), name="Neujahr",
                         year=2026, is_custom=False, source="workalendar"))
    db.commit()

    res = holiday_service.sync_current_and_next_year(db, state="Bayern", tenant_id=DEFAULT_TENANT_ID)

    assert res["filled_years"] == [2025]
    assert _count(db, 2026, "workalendar") == 1
    assert _count(db, 2025, "admin") == 1
    assert _count(db, 2025, "workalendar") > 0


def test_startup_does_not_fill_closed_year(db, default_tenant, monkeypatch):
    """Abgeschlossenes Jahr (Übertrag 2026 aus dem Jahresabschluss 2025) → nur nennen."""
    freeze(monkeypatch, date(2027, 1, 12))
    holiday_service.invalidate_holiday_cache()
    u = _person(db, "abschluss", first_work_day=date(2025, 1, 1))
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=u.id, year=2026,
                         overtime_hours=Decimal("0"), vacation_days=Decimal("0"),
                         source="year_closing"))
    db.commit()

    res = holiday_service.sync_current_and_next_year(db, state="Bayern", tenant_id=DEFAULT_TENANT_ID)

    assert res["filled_years"] == [2026]
    assert res["skipped_closed_years"] == [2025]
    assert _count(db, 2025) == 0


def test_state_change_fills_data_years_and_warns_for_closed(db, default_tenant, monkeypatch):
    """Bundesland-Wechsel: Jahre mit Datenbestand ohne Feiertage werden erzeugt, auch
    ein abgeschlossenes — das meldet der Aufrufer über ``stale_year_closing_warning``."""
    freeze(monkeypatch, date(2027, 1, 12))
    holiday_service.invalidate_holiday_cache()
    u = _person(db, "wechsel", first_work_day=date(2025, 1, 1))
    db.add(YearCarryover(tenant_id=DEFAULT_TENANT_ID, user_id=u.id, year=2026,
                         overtime_hours=Decimal("0"), vacation_days=Decimal("0"),
                         source="year_closing"))
    db.commit()

    changed = holiday_service.resync_state(db, "Hessen", tenant_id=DEFAULT_TENANT_ID)

    assert 2025 in changed and 2026 in changed
    assert _count(db, 2025, "workalendar") > 0
    assert _count(db, 2026, "workalendar") > 0
    assert cs.stale_year_closing_warning(db, DEFAULT_TENANT_ID, changed) is not None
    dates = [d for (d,) in db.query(PublicHoliday.date).filter(PublicHoliday.tenant_id == DEFAULT_TENANT_ID)]
    assert len(dates) == len(set(dates)), "kein Feiertag doppelt"


def test_daily_scheduler_job_syncs_holidays(db, default_tenant, monkeypatch):
    """Der tägliche Lauf deckt den Jahreswechsel ohne Neustart ab (und Nachträge)."""
    from app.services import scheduler_service
    from tests.conftest import TestingSessionLocal

    freeze(monkeypatch, date(2027, 1, 12))
    holiday_service.invalidate_holiday_cache()
    u = _person(db, "nacht", first_work_day=date(2026, 11, 2))
    monkeypatch.setattr(scheduler_service, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr("app.services.scheduler_service.set_tenant_context",
                        lambda _db, _tid: None, raising=False)

    scheduler_service._run_holiday_sync()

    db.expire_all()
    assert _count(db, 2026, "workalendar") > 0
    assert _count(db, 2028, "workalendar") > 0
