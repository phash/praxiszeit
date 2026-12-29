"""#476: Urlaubscountdown zaehlt auch bis zur naechsten Praxisschliessung.

Seit Betriebsferien per #314-Split als Ueberstundenausgleich (OVERTIME) gebucht
werden koennen, fand ``GET /absences/next-vacation`` (nur ``type == VACATION``)
bei aufgebrauchtem Urlaubsbudget nichts mehr — der Countdown blieb leer, obwohl
die Praxis in zwei Wochen zu hat.

Grundlage sind die GEBUCHTEN Schliessungs-Abwesenheiten der Person, nicht die
Tabelle ``company_closures``: so gelten ``receives_company_closures``, das
Beschaeftigungsfenster und Fremd-Abwesenheiten von selbst.
"""
import uuid
from datetime import date

import pytest

from app.models import Absence, AbsenceType, CompanyClosure, PublicHoliday
from app.routers import absences as absences_router
from tests.conftest import DEFAULT_TENANT_ID

TODAY = date(2026, 9, 28)  # Montag


@pytest.fixture(autouse=True)
def _fixed_today(monkeypatch):
    monkeypatch.setattr(absences_router, "today_local", lambda: TODAY)


def _closure(db, admin, start, end, name="Herbstschließung", tenant_id=DEFAULT_TENANT_ID):
    c = CompanyClosure(
        name=name, start_date=start, end_date=end, counts_as_vacation=True,
        tenant_id=tenant_id, created_by=admin.id,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _absence(db, user, d, typ, closure=None, tenant_id=DEFAULT_TENANT_ID):
    a = Absence(
        user_id=user.id, tenant_id=tenant_id, date=d, type=typ, hours=8.0,
        closure_id=closure.id if closure else None,
    )
    db.add(a)
    db.commit()
    return a


def _next(db, user):
    return absences_router.get_next_vacation(db=db, current_user=user)


def test_nur_ueberstunden_schliessung_zeigt_countdown(db, test_user, test_admin):
    """Der gemeldete Fall: kein Urlaub, Schliessung komplett als OVERTIME."""
    c = _closure(db, test_admin, date(2026, 10, 12), date(2026, 10, 16))
    for day in range(12, 17):
        _absence(db, test_user, date(2026, 10, day), AbsenceType.OVERTIME, c)

    res = _next(db, test_user)
    assert res is not None
    assert res.kind == "closure"
    assert res.closure_name == "Herbstschließung"
    assert res.date == date(2026, 10, 12)
    assert res.end_date == date(2026, 10, 16)
    assert res.days_until == 14


def test_laufende_schliessung_zaehlt_ab_heute(db, test_user, test_admin):
    """Mitten in der Schliessung: 0 Tage, Beginn = heute, Ende = Schliessungsende."""
    c = _closure(db, test_admin, date(2026, 9, 21), date(2026, 10, 2))
    for d in (date(2026, 9, 28), date(2026, 9, 29), date(2026, 9, 30),
              date(2026, 10, 1), date(2026, 10, 2)):
        _absence(db, test_user, d, AbsenceType.OVERTIME, c)

    res = _next(db, test_user)
    assert res.kind == "closure"
    assert res.days_until == 0
    assert res.date == TODAY
    assert res.end_date == date(2026, 10, 2)


def test_frueherer_urlaub_gewinnt(db, test_user, test_admin):
    c = _closure(db, test_admin, date(2026, 10, 12), date(2026, 10, 16))
    _absence(db, test_user, date(2026, 10, 12), AbsenceType.OVERTIME, c)
    _absence(db, test_user, date(2026, 10, 5), AbsenceType.VACATION)

    res = _next(db, test_user)
    assert res.kind == "vacation"
    assert res.date == date(2026, 10, 5)
    assert res.closure_name is None


def test_fruehere_schliessung_gewinnt(db, test_user, test_admin):
    c = _closure(db, test_admin, date(2026, 10, 5), date(2026, 10, 9))
    _absence(db, test_user, date(2026, 10, 5), AbsenceType.OVERTIME, c)
    _absence(db, test_user, date(2026, 11, 2), AbsenceType.VACATION)

    res = _next(db, test_user)
    assert res.kind == "closure"
    assert res.date == date(2026, 10, 5)


def test_als_urlaub_gebuchte_schliessung_zeigt_die_schliessung(db, test_user, test_admin):
    """Ein Schliessungstag vom Typ VACATION war bisher 'Urlaub' mit nur einem
    Einzeltag (end_date=None seit #394). Jetzt: Name + ganze Spanne."""
    c = _closure(db, test_admin, date(2026, 10, 12), date(2026, 10, 16))
    for day in range(12, 17):
        _absence(db, test_user, date(2026, 10, day), AbsenceType.VACATION, c)

    res = _next(db, test_user)
    assert res.kind == "closure"
    assert res.end_date == date(2026, 10, 16)


def test_ohne_teilnahme_kein_countdown(db, test_user, test_admin):
    """Schliessung existiert, die Person hat aber keine gebuchten Tage
    (receives_company_closures=False / ausserhalb des Fensters)."""
    _closure(db, test_admin, date(2026, 10, 12), date(2026, 10, 16))
    assert _next(db, test_user) is None


def test_vergangene_schliessung_zaehlt_nicht(db, test_user, test_admin):
    c = _closure(db, test_admin, date(2026, 9, 14), date(2026, 9, 18))
    _absence(db, test_user, date(2026, 9, 14), AbsenceType.OVERTIME, c)
    assert _next(db, test_user) is None


def test_urlaub_allein_bleibt_unveraendert(db, test_user):
    _absence(db, test_user, date(2026, 10, 5), AbsenceType.VACATION)
    res = _next(db, test_user)
    assert res.kind == "vacation"
    assert res.days_until == 7


def test_fremder_mandant_wird_ignoriert(db, test_user, test_admin):
    """F-026: eine Schliessungs-Abwesenheit mit fremder tenant_id zaehlt nicht."""
    other = uuid.uuid4()
    c = _closure(db, test_admin, date(2026, 10, 5), date(2026, 10, 9), tenant_id=other)
    _absence(db, test_user, date(2026, 10, 5), AbsenceType.OVERTIME, c, tenant_id=other)
    assert _next(db, test_user) is None


# Release-Review 1.19.2: Anzeige an den GEBUCHTEN Tagen der Person verankern,
# nicht an den Daten der Schliessung (#298-Fenster, Fremd-Abwesenheiten).


def test_neueintritt_in_der_schliessung_zaehlt_bis_zum_ersten_gebuchten_tag(db, test_user, test_admin):
    c = _closure(db, test_admin, date(2026, 10, 5), date(2026, 10, 16))
    for day in (12, 13, 14, 15, 16):  # first_work_day 12.10.
        _absence(db, test_user, date(2026, 10, day), AbsenceType.VACATION, c)

    res = _next(db, test_user)
    assert res.kind == "closure"
    assert res.date == date(2026, 10, 12)
    assert res.days_until == 14


def test_austritt_in_der_schliessung_endet_am_letzten_gebuchten_tag(db, test_user, test_admin):
    c = _closure(db, test_admin, date(2026, 10, 5), date(2026, 10, 16))
    for day in (5, 6, 7):  # last_work_day 07.10.
        _absence(db, test_user, date(2026, 10, day), AbsenceType.OVERTIME, c)

    res = _next(db, test_user)
    assert res.date == date(2026, 10, 5)
    assert res.end_date == date(2026, 10, 7)


def test_laufende_schliessung_am_wochenende_bleibt_begonnen(db, test_user, test_admin, monkeypatch):
    """Samstag mitten in der Schliessung: naechster gebuchter Tag ist Montag,
    die Schliessung hat fuer die Person aber schon begonnen."""
    sat = date(2026, 10, 3)
    monkeypatch.setattr(absences_router, "today_local", lambda: sat)
    c = _closure(db, test_admin, date(2026, 9, 28), date(2026, 10, 9))
    for day in (date(2026, 9, 28), date(2026, 10, 2), date(2026, 10, 5), date(2026, 10, 9)):
        _absence(db, test_user, day, AbsenceType.OVERTIME, c)

    res = _next(db, test_user)
    assert res.days_until == 0
    assert res.date == sat
    assert res.end_date == date(2026, 10, 9)


def test_fremde_zeilen_zaehlen_nicht_zur_spanne(db, test_user, test_admin):
    """Min/Max der Spanne nur ueber die eigenen Zeilen des eigenen Mandanten."""
    c = _closure(db, test_admin, date(2026, 10, 5), date(2026, 10, 16))
    _absence(db, test_user, date(2026, 10, 6), AbsenceType.OVERTIME, c)
    _absence(db, test_user, date(2026, 10, 15), AbsenceType.OVERTIME, c, tenant_id=uuid.uuid4())

    res = _next(db, test_user)
    assert res.date == date(2026, 10, 6)
    assert res.end_date == date(2026, 10, 6)


# Laufender Privaturlaub: „läuft“ statt jeden Tag „beginnt heute“.


def _booking(db, user, start, end, days):
    """Eine Zeitraumbuchung: eine Zeile je Arbeitstag, alle mit demselben ``end_date``."""
    for d in days:
        db.add(Absence(user_id=user.id, tenant_id=DEFAULT_TENANT_ID, date=d, end_date=end,
                       type=AbsenceType.VACATION, hours=8.0))
    db.commit()


WINTER = [date(2026, 12, d) for d in (28, 29, 30, 31)] + [date(2027, 1, d) for d in (4, 5, 6, 7, 8)]


@pytest.mark.parametrize("today,first,days,started", [
    (date(2026, 12, 25), date(2026, 12, 28), 3, False),
    (date(2026, 12, 28), date(2026, 12, 28), 0, False),  # beginnt heute
    (date(2026, 12, 30), date(2026, 12, 30), 0, True),
    (date(2027, 1, 1), date(2027, 1, 1), 0, True),       # Feiertag mitten im Urlaub
    (date(2027, 1, 8), date(2027, 1, 8), 0, True),
])
def test_laufender_urlaub(db, test_user, monkeypatch, today, first, days, started):
    monkeypatch.setattr(absences_router, "today_local", lambda: today)
    db.add(PublicHoliday(date=date(2027, 1, 1), name="Neujahr", year=2027, tenant_id=DEFAULT_TENANT_ID))
    _booking(db, test_user, WINTER[0], WINTER[-1], WINTER)
    res = _next(db, test_user)
    assert (res.kind, res.date, res.days_until, res.started) == ("vacation", first, days, started)
    assert res.end_date == WINTER[-1]


def test_vorzeitig_beendeter_urlaub_laeuft_nicht_mehr(db, test_user, monkeypatch):
    """Resttage gelöscht: das alte ``end_date`` zählt nicht, der nächste Urlaub schon."""
    monkeypatch.setattr(absences_router, "today_local", lambda: date(2026, 12, 30))
    _booking(db, test_user, WINTER[0], WINTER[-1], WINTER[:2])
    _booking(db, test_user, date(2027, 2, 1), date(2027, 2, 5), [date(2027, 2, 1)])
    res = _next(db, test_user)
    assert res.date == date(2027, 2, 1) and res.started is False


JULY = [date(2026, 7, d) for d in (6, 7, 8, 9, 10)]  # Mo–Fr


@pytest.mark.parametrize("moved_to,today,first,days", [
    # nach hinten: der Rest der Buchung ist vorbei, es zählt der verschobene Tag
    (date(2026, 9, 14), date(2026, 7, 15), date(2026, 9, 14), 61),
    # nach vorn: der Urlaub selbst beginnt erst am 06.07.
    (date(2026, 7, 1), date(2026, 7, 2), date(2026, 7, 6), 4),
    (date(2026, 7, 1), date(2026, 7, 6), date(2026, 7, 6), 0),
])
def test_verschobener_tag_macht_keinen_laufenden_urlaub(db, test_user, monkeypatch, moved_to, today, first, days):
    """Ein genehmigter Änderungsantrag verschiebt den 10.07.; ``end_date`` bleibt stehen."""
    monkeypatch.setattr(absences_router, "today_local", lambda: today)
    _booking(db, test_user, JULY[0], JULY[-1], JULY[:4] + [moved_to])
    res = _next(db, test_user)
    assert (res.date, res.days_until, res.started) == (first, days, False)
    # „Ab 14.09. Bis 10.07.“ gibt es nicht.
    assert res.end_date == (JULY[-1] if first <= JULY[-1] else None)


def test_verschobener_tag_hinter_krankem_urlaubsende(db, test_user, monkeypatch):
    """10.07. krank, sein Urlaubstag auf Mo 13.07. verschoben: am Sa 11.07. ist die
    Buchung (Ende 10.07.) vorbei, obwohl kein Arbeitstag dazwischen liegt."""
    monkeypatch.setattr(absences_router, "today_local", lambda: date(2026, 7, 11))
    _booking(db, test_user, JULY[0], JULY[-1], JULY[:4] + [date(2026, 7, 13)])
    _absence(db, test_user, date(2026, 7, 10), AbsenceType.SICK)
    res = _next(db, test_user)
    assert (res.date, res.started) == (date(2026, 7, 13), False)


def test_krankheit_mitten_im_urlaub_unterbricht_ihn_nicht(db, test_user, monkeypatch):
    monkeypatch.setattr(absences_router, "today_local", lambda: date(2026, 7, 9))
    _booking(db, test_user, JULY[0], JULY[-1], [d for d in JULY if d != date(2026, 7, 8)])
    _absence(db, test_user, date(2026, 7, 8), AbsenceType.SICK)
    assert _next(db, test_user).started is True


def test_laufende_schliessung_ist_begonnen(db, test_user, test_admin):
    c = _closure(db, test_admin, date(2026, 9, 21), date(2026, 10, 2))
    for d in (date(2026, 9, 25), date(2026, 9, 29)):
        _absence(db, test_user, d, AbsenceType.OVERTIME, c)
    assert _next(db, test_user).started is True
