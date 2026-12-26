import logging
from datetime import date, datetime
from typing import List, Optional
from sqlalchemy.orm import Session
from app.models.public_holiday import PublicHoliday
from app.models.system_setting import SystemSetting
from app.config import settings
from app.services.timezone_service import today_local

logger = logging.getLogger(__name__)


# python-holidays (Sprache "de") liefert bereits deutsche Namen; nur wenige
# weichen von den im Projekt/Handbuch etablierten Schreibweisen ab. Hier auf die
# Projekt-Schreibweise normalisiert, damit Resyncs keine Bestands-Namen umbenennen
# und UI/Handbuch konsistent bleiben.
_NAME_NORMALIZE = {
    "Erster Mai": "Tag der Arbeit",
    "Erster Weihnachtstag": "1. Weihnachtstag",
    "Zweiter Weihnachtstag": "2. Weihnachtstag",
    "Frauentag": "Internationaler Frauentag",
}

# Bundesland-Name -> ISO-3166-2-Subdivisions-Code für python-holidays.
SUPPORTED_STATES = {
    "Baden-Württemberg": "BW",
    "Bayern": "BY",
    "Berlin": "BE",
    "Brandenburg": "BB",
    "Bremen": "HB",
    "Hamburg": "HH",
    "Hessen": "HE",
    "Mecklenburg-Vorpommern": "MV",
    "Niedersachsen": "NI",
    "Nordrhein-Westfalen": "NW",
    "Rheinland-Pfalz": "RP",
    "Saarland": "SL",
    "Sachsen": "SN",
    "Sachsen-Anhalt": "ST",
    "Schleswig-Holstein": "SH",
    "Thüringen": "TH",
}


def _translate_name(name: str) -> str:
    """Normalisiere python-holidays-Namen auf die Projekt-Schreibweise."""
    return _NAME_NORMALIZE.get(name, name)


def get_holiday_state(db: Session, tenant_id=None) -> str:
    """Read the holiday state from SystemSetting, fall back to config."""
    query = db.query(SystemSetting).filter(SystemSetting.key == "holiday_state")
    if tenant_id is not None:
        query = query.filter(SystemSetting.tenant_id == tenant_id)
    s = query.first()
    if s and s.value in SUPPORTED_STATES:
        return s.value
    return settings.HOLIDAY_STATE


def _german_holidays(state: Optional[str], year: int):
    """python-holidays-Feiertage (deutsch) für das Bundesland + Jahr.

    Bayern bekommt zusätzlich die katholische Kategorie, damit Mariä Himmelfahrt
    (in den kath.-geprägten Gemeinden gesetzlich, ~75 % Bayerns) wie zuvor unter
    workalendar als Feiertag gilt; Praxen in den wenigen nicht-kath. Gemeinden
    können den Tag als Custom-Holiday entfernen. python-holidays ist gepflegt und
    bildet u. a. den Frauentag (MV, seit 2023), Weltkindertag (TH) und Oster-/
    Pfingstsonntag (BB) korrekt ab — workalendar (seit 2023 unmaintained) nicht.
    """
    import holidays
    state = state or settings.HOLIDAY_STATE
    code = SUPPORTED_STATES.get(state)
    if code is None:
        # Kein stilles Zurückfallen auf Bayern: ein vertipptes/altes HOLIDAY_STATE
        # würde sonst fremde Feiertage seeden (z. B. NRW bekäme Fronleichnam).
        raise ValueError(
            f"Unbekanntes Bundesland {state!r} — erlaubt: {', '.join(sorted(SUPPORTED_STATES))}"
        )
    kwargs = {"years": year, "subdiv": code, "language": "de"}
    if code == "BY":
        kwargs["categories"] = ("public", "catholic")
    return holidays.Germany(**kwargs)


def sync_holidays(db: Session, year: int, state: Optional[str] = None, tenant_id=None) -> int:
    """
    Synchronize public holidays for a given year into the database.
    Caller is responsible for committing.
    Returns number of holidays added.
    """
    cal = _german_holidays(state, year)

    count = 0
    for holiday_date, holiday_name in sorted(cal.items()):
        german_name = _translate_name(holiday_name)

        query = db.query(PublicHoliday).filter(PublicHoliday.date == holiday_date)
        if tenant_id is not None:
            query = query.filter(PublicHoliday.tenant_id == tenant_id)
        existing = query.first()

        if not existing:
            holiday = PublicHoliday(
                date=holiday_date,
                name=german_name,
                year=year,
                tenant_id=tenant_id,
                is_custom=False,
                source="workalendar",
            )
            db.add(holiday)
            count += 1
        elif existing.source == "admin":
            # #143: an admin custom holiday already covers this date — never
            # overwrite its name with the workalendar name. The date is already
            # a holiday for Sollzeit purposes, so no workalendar row is needed.
            continue
        elif existing.name != german_name:
            existing.name = german_name

    # F-034: writes invalidate the cache for this (tenant, year)
    invalidate_holiday_cache(tenant_id=tenant_id, year=year)

    # No commit – let the caller manage the transaction
    return count


def get_holidays(db: Session, year: int, tenant_id=None) -> List[PublicHoliday]:
    """Get all public holidays for a given year, scoped to the tenant.

    F-026: explicit tenant filter — RLS already scopes, but holiday rows
    are global-looking and easy to leak if the GUC is unset for any reason.
    """
    query = db.query(PublicHoliday).filter(PublicHoliday.year == year)
    if tenant_id is not None:
        query = query.filter(PublicHoliday.tenant_id == tenant_id)
    return query.order_by(PublicHoliday.date).all()


def is_holiday(db: Session, check_date: date, tenant_id=None) -> bool:
    """
    Check if a given date is a public holiday.

    F-034: caching. Holidays change only once a year at sync-time, but
    hot loops (reports, list_time_entries enrichment, dashboard team view)
    may call this per entry. We cache the set of holiday dates per
    (tenant_id, year) in process memory; the cache is explicitly
    invalidated in sync_holidays / sync_current_and_next_year /
    delete_all_holidays below.
    """
    holiday_dates = _get_holiday_dates(db, check_date.year, tenant_id=tenant_id)
    return check_date in holiday_dates


# ── F-034: per-(tenant, year) holiday cache ──────────────────────────────
# Key:   (tenant_id, year)      value: frozenset[date]
# Scope: process-local; invalidated on any holiday write.
_HOLIDAY_CACHE: dict = {}


def _get_holiday_dates(db: Session, year: int, tenant_id=None) -> frozenset:
    """Return the cached set of holiday dates for the given (tenant, year).

    On first access, loads via a single SELECT. Thread-safety: a torn cache
    read between two workers is harmless — at worst two workers run the
    same SELECT once; subsequent reads are both O(1).
    """
    key = (tenant_id, year)
    cached = _HOLIDAY_CACHE.get(key)
    if cached is not None:
        return cached

    query = db.query(PublicHoliday.date).filter(PublicHoliday.year == year)
    if tenant_id is not None:
        query = query.filter(PublicHoliday.tenant_id == tenant_id)
    dates = frozenset(row[0] for row in query.all())
    _HOLIDAY_CACHE[key] = dates
    return dates


def invalidate_holiday_cache(tenant_id=None, year: Optional[int] = None) -> None:
    """Drop cached holiday sets. Called after any holiday-table write."""
    if tenant_id is None and year is None:
        _HOLIDAY_CACHE.clear()
        return
    for key in list(_HOLIDAY_CACHE.keys()):
        k_tenant, k_year = key
        if (tenant_id is None or k_tenant == tenant_id) and (
            year is None or k_year == year
        ):
            _HOLIDAY_CACHE.pop(key, None)


def delete_all_holidays(db: Session, tenant_id=None, source: Optional[str] = None) -> int:
    """Delete holidays from the database. If tenant_id given, only for that tenant.

    ``source`` (#143): when given (e.g. ``'workalendar'``), only rows with that
    provenance are deleted. The Bundesland-change resync passes
    ``source='workalendar'`` so admin-created custom holidays
    (``source='admin'``) survive the resync (REQ-3). Omitting ``source`` keeps
    the original "purge everything" behaviour.

    Caller is responsible for committing."""
    query = db.query(PublicHoliday)
    if tenant_id is not None:
        query = query.filter(PublicHoliday.tenant_id == tenant_id)
    if source is not None:
        query = query.filter(PublicHoliday.source == source)
    count = query.count()
    # synchronize_session=False: count() hat die Rows schon in die Session geladen;
    # die Default-"evaluate"-Strategie kann sonst bei geladenen Objekten brechen.
    query.delete(synchronize_session=False)
    # F-034: invalidate the cache after bulk-delete
    invalidate_holiday_cache(tenant_id=tenant_id)
    # No commit – let the caller manage the transaction
    return count


def sync_current_and_next_year(db: Session, state: Optional[str] = None, tenant_id=None,
                               *, commit: bool = True) -> dict:
    """
    Sync holidays for current and next year — and (R1-B1-01) every earlier or
    later year with data that has no statutory holidays yet (``data_years``),
    except closed years (only named in ``skipped_closed_years``).
    Called during application startup, daily by the scheduler and when the
    Bundesland changes. Performs a single commit at the end.
    """
    if state is None:
        state = get_holiday_state(db, tenant_id=tenant_id)

    current_year = today_local().year
    next_year = current_year + 1

    # Force-update names of all existing workalendar holidays to German
    # (no intermediate commit). #143: skip admin custom holidays — their names
    # are user-chosen and must not be run through the translation table.
    query = db.query(PublicHoliday).filter(PublicHoliday.source == "workalendar")
    if tenant_id is not None:
        query = query.filter(PublicHoliday.tenant_id == tenant_id)
    all_holidays = query.all()
    for h in all_holidays:
        german_name = _translate_name(h.name)
        if german_name != h.name:
            h.name = german_name

    current_count = sync_holidays(db, current_year, state, tenant_id=tenant_id)
    next_count = sync_holidays(db, next_year, state, tenant_id=tenant_id)

    # R1-B1-01: Jahre mit Datenbestand, aber ohne gesetzliche Feiertage (Neu-
    # installation mit Nachtrag/XLS-Import alter Monate, Eintrittsdatum im
    # Vorjahr, Jahreswechsel ohne Neustart) — sonst volles Soll an jedem
    # Feiertag. Nur ganz leere Jahre: ein Jahr mit gesetzlichen Feiertagen
    # bleibt, wie es ist (keine stille Änderung durch neuere Feiertagslisten).
    # Abgeschlossene Jahre füllt dieser stille Lauf nicht (Fix #5: nie still
    # ändern) — er nennt sie; der Bundesland-Wechsel füllt sie mit Hinweis.
    from app.services.calculation_service import all_closed_years  # zirkulär sonst
    # autoflush ist aus: die eben (oder in ``resync_state``) angelegten Zeilen
    # müssen die Lückenprüfung sehen, sonst entstünden Feiertage doppelt.
    db.flush()
    gap_years = missing_statutory_years(
        db, data_years(db, tenant_id=tenant_id), tenant_id=tenant_id
    ) - {current_year, next_year}
    closed = set(all_closed_years(db, tenant_id)) if gap_years else set()
    filled_years = sorted(gap_years - closed)
    skipped_closed_years = sorted(gap_years & closed)
    for year in filled_years:
        sync_holidays(db, year, state, tenant_id=tenant_id)
    if skipped_closed_years:
        logger.warning(
            "Feiertage fehlen in abgeschlossenen Jahren %s (Mandant %s) — nicht automatisch "
            "erzeugt; Bundesland unter Einstellungen erneut speichern, um sie anzulegen.",
            ", ".join(str(y) for y in skipped_closed_years), tenant_id,
        )

    # R2-B2-01: neue Feiertage geben Privaturlaub frei (Gewicht 0) — die
    # #314-Aufteilung der Betriebsferien dieser OFFENEN Jahre neu rechnen
    # (Schalter und Schließungen prüft ``resplit_year_closures`` selbst; es
    # ändert nur VACATION/OVERTIME bestehender Schließtage). Abgeschlossene
    # Jahre nie still (Fix #5). Schließzeilen auf einem neuen Feiertag bleiben
    # hier stehen: sie kosten weder Soll noch Urlaub; ein Neubuchen braucht eine
    # handelnde Person und läuft über die Feiertags-Routen bzw. den
    # Bundesland-Wechsel (``company_closures.resave_closures_for_dates``).
    db.flush()
    added_years = set(filled_years)
    if current_count:
        added_years.add(current_year)
    if next_count:
        added_years.add(next_year)
    resplit_years = []
    if added_years:
        from app.services.calculation_service import all_closed_years as _closed
        from app.services.closure_split_service import resplit_year_closures
        open_years = sorted(added_years - set(_closed(db, tenant_id)))
        for year in open_years:
            resplit_year_closures(db, tenant_id, year)
        db.flush()
        resplit_years = open_years
        if open_years:
            logger.info(
                "Feiertage angelegt (Mandant %s, Jahre %s) — Aufteilung der Betriebsferien "
                "(Urlaub/Überstundenausgleich) neu geprüft.",
                tenant_id, ", ".join(str(y) for y in open_years),
            )

    if commit:
        db.commit()  # Single commit for the entire operation

    return {
        "current_year": current_year,
        "current_count": current_count,
        "next_year": next_year,
        "next_count": next_count,
        "state": state,
        "filled_years": filled_years,
        "skipped_closed_years": skipped_closed_years,
        "resplit_years": resplit_years,
    }


# R1-B1-01: früheste/späteste Jahre, für die Feiertage angelegt werden. Die
# Feiertagsliste (``GET /api/holidays``) nimmt Jahre ab 2000 an; nach vorn reicht
# der Datenbestand höchstens zehn Jahre über das laufende Jahr hinaus.
EARLIEST_HOLIDAY_YEAR = 2000
MAX_YEARS_AHEAD = 10


def data_years(db: Session, tenant_id=None) -> set:
    """R1-B1-01: alle Jahre, für die der Mandant Feiertage braucht — vom frühesten
    Datenbestand (Zeiteintrag, Abwesenheit, Eintrittsdatum) bis zum spätesten
    (mindestens bis zum nächsten Jahr). Ohne Datenbestand: laufendes + nächstes Jahr."""
    from sqlalchemy import func
    from app.models import Absence, TimeEntry, User

    current_year = today_local().year
    bounds = []
    for column, model in (
        (TimeEntry.date, TimeEntry),
        (Absence.date, Absence),
        (Absence.end_date, Absence),
        (User.first_work_day, User),
    ):
        query = db.query(func.min(column), func.max(column))
        if tenant_id is not None:
            query = query.filter(model.tenant_id == tenant_id)  # F-026
        lo, hi = query.one()
        bounds.extend(d for d in (lo, hi) if d is not None)
    first = max(min([d.year for d in bounds] + [current_year]), EARLIEST_HOLIDAY_YEAR)
    last = min(max([d.year for d in bounds] + [current_year + 1]), current_year + MAX_YEARS_AHEAD)
    return set(range(first, last + 1))


def missing_statutory_years(db: Session, years, tenant_id=None) -> set:
    """Die Jahre aus ``years`` ganz ohne gesetzliche Feiertage (``source='workalendar'``;
    eigene Feiertage zählen nicht — sie ersetzen die gesetzlichen nicht)."""
    years = set(years)
    if not years:
        return set()
    query = db.query(PublicHoliday.year).filter(
        PublicHoliday.source == "workalendar", PublicHoliday.year.in_(sorted(years))
    )
    if tenant_id is not None:
        query = query.filter(PublicHoliday.tenant_id == tenant_id)
    return years - {y for (y,) in query.distinct().all()}


def _holiday_dates_by_year(db: Session, years, tenant_id=None) -> dict:
    """{Jahr: Menge der Feiertagsdaten (alle Quellen)} für ``years``."""
    query = db.query(PublicHoliday.year, PublicHoliday.date).filter(
        PublicHoliday.year.in_(list(years))
    )
    if tenant_id is not None:
        query = query.filter(PublicHoliday.tenant_id == tenant_id)
    result: dict = {}
    for year, holiday_date in query.all():
        result.setdefault(year, set()).add(holiday_date)
    return result


def resync_state(db: Session, state: str, tenant_id=None, *, commit: bool = True) -> List[int]:
    """Bundesland-Wechsel: die gesetzlichen Feiertage ALLER Jahre neu erzeugen.

    Gesamtreview 1.20 (B9): der Wechsel löschte die gesetzlichen Feiertage
    (``source='workalendar'``) über alle Jahre, legte aber nur das laufende und
    das nächste Jahr neu an — frühere Jahre standen danach ohne Feiertage da
    (jeder Feiertag ein Arbeitstag; Soll, Saldo und §16-Exporte dieser Jahre
    änderten sich still). Jetzt wird jedes Jahr, für das der Mandant gesetzliche
    Feiertage hatte, für das neue Bundesland neu erzeugt, dazu wie bisher das
    laufende und das nächste Jahr. Ein Jahr mit ausschließlich eigenen
    Feiertagen bleibt unberührt; eigene Feiertage (``source='admin'``, #143)
    überstehen den Wechsel.

    Eine Transaktion, ein Commit am Ende (über ``sync_current_and_next_year``;
    ``commit=False``: der Aufrufer commitet, z. B. nach dem Neubuchen der
    Betriebsferien, R2-B2-02).
    Liefert aufsteigend die Jahre, deren Feiertagsdaten (alle Quellen) sich
    geändert haben — der Aufrufer prüft damit abgeschlossene Jahre (Fix #5).
    """
    current_year = today_local().year
    statutory = db.query(PublicHoliday.year).filter(PublicHoliday.source == "workalendar")
    if tenant_id is not None:
        statutory = statutory.filter(PublicHoliday.tenant_id == tenant_id)
    # R1-B1-01: dazu jedes Jahr mit Datenbestand — auch eines, das (Neuinstallation,
    # Wechsel vor 1.20) gar keine Feiertage hatte; liegt es abgeschlossen, meldet
    # der Aufrufer es über die geänderten Jahre (``stale_year_closing_warning``).
    years = ({y for (y,) in statutory.distinct().all()} | {current_year, current_year + 1}
             | data_years(db, tenant_id=tenant_id))

    before = _holiday_dates_by_year(db, years, tenant_id=tenant_id)
    delete_all_holidays(db, tenant_id=tenant_id, source="workalendar")  # kein Commit
    for year in sorted(years - {current_year, current_year + 1}):
        sync_holidays(db, year, state, tenant_id=tenant_id)  # kein Commit
    sync_current_and_next_year(db, state=state, tenant_id=tenant_id, commit=commit)
    db.flush()
    after = _holiday_dates_by_year(db, years, tenant_id=tenant_id)

    return sorted(y for y in years if before.get(y, set()) != after.get(y, set()))


def get_supported_states() -> List[str]:
    """Return list of supported German federal states."""
    return sorted(SUPPORTED_STATES.keys())
