"""#314 follow-up: re-classify Betriebsferien absences into VACATION/OVERTIME.

Extracted from ``company_closures.py`` (Fix #3) so the private-vacation write
paths (``absences``, ``admin_vacations``, ``vacation_requests``) can trigger a
re-split WITHOUT importing the router — which would risk a circular import.
``company_closures`` re-imports ``resplit_year_closures`` as
``_resplit_year_closures`` so its existing call sites keep working.
"""
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Set, Tuple
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import User, Absence, AbsenceType, PublicHoliday, CompanyClosure, YearCarryover
from app.services import calculation_service, settings_service, special_days_service


def resplit_year_closures(db: Session, tenant_id, year: int, current_user: User = None,
                          user_ids: Optional[Iterable] = None) -> None:
    """#314 follow-up: re-classify ALL split-able Betriebsferien absences of a
    year into VACATION/OVERTIME in CALENDAR order.

    ``_create_closure_absences`` decides VACATION-vs-OVERTIME per closure at save
    time against the then-current remaining budget. Entering the December closure
    BEFORE the (calendar-earlier) June closure therefore let December "inherit"
    the vacation budget and pushed June onto OVERTIME — the booking followed the
    INPUT order, not the calendar. This second pass fixes that surgically: it
    walks ALL of the year's closure days in DATE order against the gross annual
    budget minus all non-closure vacation consumption (private vacation + free
    special days) and flips only ``absence.type``. The surplus over the budget
    thus lands on the LAST closure of the year (never minus-vacation; once the
    budget is exhausted the walk switches to OVERTIME).

    Only ``absence.type`` of existing closure absences is mutated — no day is
    created or deleted, so every guard in ``_create_closure_absences`` (#298
    employment window, off-day skip, AC-11 free special days, #290 logged-work,
    foreign-absence skip, audit log, half_day, closure_id, hours) stays intact.

    Runs only when the global ``closure_overtime_after_vacation`` toggle is on
    (otherwise legacy all-VACATION). Days without hour tracking (track_hours=False
    laut Snapshot, Teil A: per day) have no overtime account: they stay VACATION
    and consume the budget by day; tracked days take part in the split. An
    employee without any tracked closure day of the year gets VACATION on every
    closure day (rows left on OVERTIME from a tracked period flip back, F003).
    F-026: every query is tenant-scoped. ``current_user`` is accepted for call-
    site compatibility but unused (everything keys off ``tenant_id``).

    ``user_ids``: nur diese Personen (``None`` = alle). #627: Der Rest des Jahres zählt im
    Folgejahr schon vor dem Jahresabschluss (``calculation_service.provisional_carryover``)
    — dessen Schließtage werden deshalb mit aufgeteilt (:func:`_following_years`).
    """
    if not settings_service.get_bool_setting(
        db, "closure_overtime_after_vacation", tenant_id, False
    ):
        return
    ids = None if user_ids is None else set(user_ids)
    for absence, new_type in closure_split(db, tenant_id, year, ids):
        absence.type = new_type
    for following in _following_years(db, tenant_id, year):
        db.flush()  # die Aufteilung des Vorjahres bestimmt dessen Rest
        for absence, new_type in closure_split(db, tenant_id, following, ids, without_carryover=True):
            absence.type = new_type


def _following_years(db: Session, tenant_id, year: int) -> List[int]:
    """Jahre, in die der Rest von ``year`` als vorläufiger Übertrag weiterwirkt
    (``calculation_service.takes_provisional_carryover``), solange sie und ihr Vorjahr nicht abgeschlossen sind."""
    result: List[int] = []
    following = year + 1
    while (calculation_service.takes_provisional_carryover(following)
           and not calculation_service.closed_years_in_range(db, tenant_id, [following - 1, following])):
        result.append(following)
        following += 1
    return result


def closure_split(db: Session, tenant_id, year: int, user_ids: Optional[Set] = None,
                  without_carryover: bool = False,
                  delta_by_year: Optional[Dict[int, Decimal]] = None) -> List[Tuple[Absence, AbsenceType]]:
    """Die #314-Aufteilung eines Jahres als ``(Schließtag, Typ)`` — rechnet nur, schreibt
    nichts und prüft den Schalter nicht (Regel: :func:`resplit_year_closures`).

    ``without_carryover``: nur Personen ohne Übertragszeile für das Jahr.
    ``delta_by_year``: Privaturlaub, der noch nicht gebucht ist, in Tagen je Jahr — die
    Aufteilung, die danach gälte (Antragsvorschau #628, nur mit EINER Person sinnvoll)."""
    delta = delta_by_year or {}
    split: List[Tuple[Absence, AbsenceType]] = []

    year_start = date(year, 1, 1)
    year_end = date(year, 12, 31)

    # Split-able closures = vacation closures of this tenant that touch the year.
    closures = db.query(CompanyClosure).filter(
        CompanyClosure.tenant_id == tenant_id,
        CompanyClosure.counts_as_vacation == True,
        CompanyClosure.start_date <= year_end,
        CompanyClosure.end_date >= year_start,
    ).all()
    if not closures:
        return split
    closure_ids = [c.id for c in closures]

    # All generated absences of those closures that fall in this year.
    query = db.query(Absence).filter(
        Absence.tenant_id == tenant_id,
        Absence.closure_id.in_(closure_ids),
        Absence.date >= year_start,
        Absence.date <= year_end,
    )
    if user_ids is not None:
        query = query.filter(Absence.user_id.in_(list(user_ids)))
    closure_absences = query.all()

    by_user: dict = {}
    for a in closure_absences:
        by_user.setdefault(a.user_id, []).append(a)
    if without_carryover and by_user:
        for (uid,) in db.query(YearCarryover.user_id).filter(
            YearCarryover.tenant_id == tenant_id,  # F-026
            YearCarryover.year == year,
        ).all():
            by_user.pop(uid, None)
    if not by_user:
        return split

    users = {
        u.id: u
        for u in db.query(User).filter(
            User.id.in_(list(by_user.keys())),
            User.tenant_id == tenant_id,
        ).all()
    }

    # Fix-Welle 4 #3: EINMAL je Tenant/Jahr laden statt je Closure-Absence eine
    # Query (drei get_schedule_for_date-Aufrufe je durchlaufener Zeile weiter
    # unten) — bei 30 MA × 10 Schließtagen bisher bis zu 300 zusätzliche
    # Queries je Re-Split, der aus vielen Urlaubs-Schreibpfaden ausgelöst wird
    # (#314). Muster wie ``admin_users.users_overview``/``company_closures``.
    wh_by_user = calculation_service.wh_changes_by_user(db, tenant_id, by_user.keys())  # F-026
    # #627: wessen Vorjahr nicht vollständig erfasst ist, bekommt daraus noch nichts.
    incomplete: set = set()
    if calculation_service.takes_provisional_carryover(year):
        incomplete = calculation_service.vacation_start_gap_user_ids(
            db, tenant_id, year - 1, users=list(users.values()), wh_by_user=wh_by_user)

    # Free special days (24./31.12.) that cost a vacation day this year — same
    # source get_vacation_account uses, so the budget bookkeeping matches.
    holiday_dates_year = {
        h.date
        for h in db.query(PublicHoliday).filter(
            PublicHoliday.year == year,
            PublicHoliday.tenant_id == tenant_id,
        ).all()
    }
    deduction_dates = special_days_service.vacation_deduction_dates_for_year(
        db, tenant_id, year, holiday_dates_year
    )

    # #394: ein als „halber Feiertag" (24./31.12.) konfigurierter Sondertag kostet
    # nur 0,5 Urlaubstage — get_vacation_account/_create_closure_absences wenden den
    # Faktor an, dieser Re-Split (der ihre Klassifizierung ÜBERSCHREIBT) muss es
    # ebenso, sonst wird ein Halbtags-Closure-Tag fälschlich auf OVERTIME gekippt
    # (Release-Review 1.14.3). Config einmal je Jahr laden; `_wt(d)` = 0,5/1,0.
    special_cfg = special_days_service.get_special_day_config(db, tenant_id, year)

    # R1-B2-01: ein Tag, der nachträglich Feiertag oder `free`-Sondertag wurde,
    # kostet 0 — dieselbe Regel wie ``get_vacation_account``
    # (``calculation_service.vacation_day_weight``).
    def _wt(d: date) -> Decimal:
        return calculation_service.vacation_day_weight(d, holiday_dates_year, special_cfg)

    for user_id, absences in by_user.items():
        employee = users.get(user_id)
        # Missing user (shouldn't happen) → leave untouched.
        if employee is None:
            continue

        emp_wh = wh_by_user.get(user_id, [])

        # Teil A: Stundenzählung je TAG aus dem Snapshot (Preload ``emp_wh``).
        def _tracked(d: date, _e=employee, _wh=emp_wh) -> bool:
            return calculation_service.tracks_hours_on(db, _e, d, _wh)

        # Ohne einen einzigen gezählten Schließtag: kein Überstundenkonto → alle
        # Schließtage sind VACATION (wie bisher für track_hours=False). Zeilen, die
        # noch aus einer Zeit MIT Stundenzählung auf OVERTIME stehen (rückwirkende
        # Umstellung), kippen zurück (F003); VACATION-Zeilen bleiben unverändert.
        if not any(_tracked(a.date) for a in absences):
            split.extend((a, AbsenceType.VACATION) for a in absences)
            continue

        # Gross annual budget (pro-rata + carryover), independent of bookings —
        # #627: samt vorläufigem Übertrag, solange das Vorjahr noch offen ist.
        # Decimal (L2, review 2026-07-14): the walk gate below then compares
        # exactly, no epsilon needed.
        account = calculation_service.get_vacation_account(db, employee, year, wh_changes=emp_wh)
        budget = Decimal(str(account["budget_days"])) + calculation_service.provisional_carryover(
            db, employee, year, Decimal(delta.get(year - 1, 0)), wh_changes=emp_wh,
            incomplete_users=incomplete)[0]

        # Non-closure vacation consumption (private vacation + free special days)
        # is ALL deducted up front, so the closure days only ever take the
        # REMAINING budget — even vacation booked LATER in the year (e.g. summer)
        # reduces the closure budget (#314 reopened: NIE Minus-Urlaub).
        private = db.query(Absence).filter(
            Absence.user_id == user_id,
            Absence.tenant_id == tenant_id,
            Absence.type == AbsenceType.VACATION,
            Absence.closure_id.is_(None),
            Absence.date >= year_start,
            Absence.date <= year_end,
        ).all()
        # Audit 2026-07-31 (Fund B): dieselbe Asymmetrie wie in
        # ``get_vacation_account`` — die Sondertags-Schleife unten filtert das
        # #193-Beschaeftigungsfenster, die Schleife ueber die echten Urlaubszeilen
        # tat es nicht. Hier haengt zusaetzlich das Ergebnis daran: ``consumed``
        # wird vom (fenster-anteiligen) ``budget`` abgezogen, ein Urlaubstag
        # ausserhalb des Fensters verkleinerte also ``closure_budget`` und kippte
        # einen echten Betriebsferien-Tag faelschlich auf OVERTIME. Beide Stellen
        # muessen dieselbe Menge zaehlen, sonst divergieren Budget und Split.
        # Die Walk-Schleife unten traegt denselben Filter (Release-Review
        # 1.18.1) — der #298-Guard in ``_create_closure_absences`` gilt nur zum
        # BUCHUNGS-Zeitpunkt und ist keine Invariante.
        private = [
            a for a in private
            if calculation_service._within_employment_window(employee, a.date)
        ]
        # #627: Urlaub vor dem Start von PraxisZeit ist Verbrauch wie Privaturlaub.
        consumed = Decimal(str(account["taken_before_days"])) + Decimal(delta.get(year, 0))
        for a in private:
            if _wt(a.date) <= 0:
                continue  # R1-B2-01: Feiertag/`free`-Tag kostet nichts
            if not _tracked(a.date):
                # Teil A: ohne Stundenzählung zählt der Tag tagebasiert (#191) —
                # wie ``get_vacation_account``/``absence_days``.
                consumed += (Decimal('0.5') if a.half_day else Decimal('1')) * _wt(a.date)
                continue
            # Fix #3: skip days with Tagessoll 0 (e.g. a use_daily_schedule MA's
            # free weekday) exactly like get_vacation_account's used_days loop —
            # a vacation day on a non-working day consumes 0 budget. Without this
            # ``consumed`` overcounted → closure_budget too small → a closure day
            # wrongly fell to OVERTIME.
            dt_day = calculation_service.get_daily_target_for_date(
                employee, a.date,
                calculation_service.get_schedule_for_date(db, employee, a.date, wh_changes=emp_wh),
            )
            if dt_day <= 0:
                continue
            # Finding 1 (review 2026-07-14): mirror calculation_service's
            # three-way branch (get_vacation_account / absence_days) exactly.
            # ``None`` is falsy, so the old ``(0.5 if a.half_day else 1.0)``
            # fell into the ``else`` branch and charged a FULL day for a
            # legacy (pre-migration-052, half_day IS NULL) hours-based row —
            # only an explicit True/False half_day uses the 0.5/1.0 × special-
            # day-weight shortcut.
            if a.half_day is None:
                consumed += Decimal(str(a.hours)) / Decimal(str(dt_day))
            else:
                # #394: an einem Halbtags-Sondertag kostet der Urlaubstag 0,5.
                consumed += (Decimal('0.5') if a.half_day else Decimal('1')) * _wt(a.date)
        # R1-B2-01: eine echte Zeile auf einem `free`-Tag zählt oben 0, der Tag
        # kostet hier genau einmal (wie ``get_vacation_account``).
        for d in deduction_dates:
            if employee.first_work_day and d < employee.first_work_day:
                continue
            if employee.last_work_day and d > employee.last_work_day:
                continue
            if not _tracked(d):
                consumed += Decimal('1')  # ohne Stundenzählung: 1 Tag (wie get_vacation_account)
                continue
            # Fix #3: same Tagessoll>0 guard get_vacation_account applies to free
            # special days (24./31.12.) — a free day on the MA's non-working
            # weekday costs no vacation, so it must not reduce closure_budget.
            dt_day = calculation_service.get_daily_target_for_date(
                employee, d,
                calculation_service.get_schedule_for_date(db, employee, d, wh_changes=emp_wh),
            )
            if dt_day <= 0:
                continue
            consumed += Decimal('1')

        closure_budget = budget - consumed

        # Walk the closure days in CALENDAR order: VACATION while the remaining
        # closure budget covers a full day, OVERTIME afterwards. The surplus
        # therefore lands on the latest closure of the year.
        used = Decimal('0')
        for a in sorted(absences, key=lambda x: x.date):
            # Release-Review 1.18.1 (Nachzug zu Fund B): eine Closure-Zeile
            # AUSSERHALB des #193-Beschaeftigungsfensters kostet KEIN Budget —
            # ``get_vacation_account`` zaehlt sie seit a1cdc250 mit 0, und der
            # private Urlaub oben ist genauso gefiltert. Der #298-Guard in
            # ``_create_closure_absences`` verhindert nur die ENTSTEHUNG solcher
            # Zeilen zum Buchungszeitpunkt; ``PUT /api/admin/users/{id}``
            # verschiebt ``first_work_day``/``last_work_day`` danach beliebig und
            # raeumt KEINE Abwesenheiten ab. Ohne diesen Filter zehrten die
            # fensterfremden (kalendarisch frueheren) Zeilen das Budget auf und
            # kippten ECHTE Schliesstage auf Ueberstundenausgleich, waehrend das
            # Urlaubskonto daneben Resturlaub meldet — genau die Divergenz
            # zwischen Budget- und Walk-Seite, die a1cdc250 als Fehlerklasse
            # benennt.
            #
            # Der Filter sitzt bewusst HIER und nicht in
            # ``get_daily_target_for_date``: das ist der reine Vertragswert
            # eines Wochentags (er speist u. a. die gebuchten ``hours`` im
            # Direkt-Buchungspfad und die Exporte). Das Fenster ist im
            # ``calculation_service`` durchgaengig eine Sache des AUFRUFERS und
            # wird dort an ~20 Stellen einzeln angewandt.
            if not calculation_service._within_employment_window(employee, a.date):
                split.append((a, AbsenceType.VACATION))  # Basistyp, siehe unten
                continue
            # R1-B2-01: Schließtag, der nachträglich Feiertag/`free`-Sondertag
            # wurde — kostet kein Budget, bleibt auf dem Basistyp.
            if _wt(a.date) <= 0:
                split.append((a, AbsenceType.VACATION))
                continue
            # Teil A: ein Tag ohne Stundenzählung hat kein Überstundenkonto →
            # bleibt Urlaub (auch über das Budget hinaus, wie bisher für
            # track_hours=False) und verbraucht tagebasiert Budget, das den
            # gezählten Tagen danach fehlt (wie ``get_vacation_account``).
            if not _tracked(a.date):
                split.append((a, AbsenceType.VACATION))
                used += _wt(a.date)
                continue
            # #431: eine Closure-Zeile mit Tagessoll 0 (Nicht-Arbeitstag eines
            # Tagesplan-MA) kostet KEIN Urlaubsbudget — genau wie in
            # ``_create_closure_absences``, das den Split auf ``day_target > 0``
            # gated, und wie ``get_vacation_account.used_days``. Ohne diesen
            # Gleichlauf belastete der Re-Split (der die Klassifizierung des
            # Buchungspfads ÜBERSCHREIBT) eine 0-h-Zeile mit einem vollen
            # Urlaubstag und kippte dadurch einen echten 8-h-Arbeitstag auf
            # OVERTIME, obwohl noch Budget da war. Der Modus wird zum DATUM
            # aufgelöst (die User-Zeile trägt nur den heutigen Wert).
            # Ein Tag ohne Stundenzählung (#191) ist oben schon als VACATION
            # verbucht und erreicht diese Stelle nie.
            if calculation_service.get_daily_target_for_date(
                employee, a.date,
                calculation_service.get_schedule_for_date(db, employee, a.date, wh_changes=emp_wh),
            ) <= 0:
                # Basistyp der Schließung; ``closures`` ist oben auf
                # ``counts_as_vacation == True`` gefiltert → immer VACATION.
                split.append((a, AbsenceType.VACATION))
                continue
            # #394: ein Halbtags-Sondertag kostet nur 0,5 Closure-Budget (deckt sich
            # mit day_consumption in _create_closure_absences + used_days).
            day_cost = _wt(a.date)
            # L2 (review 2026-07-14): exact Decimal compare, no epsilon needed.
            if closure_budget - used >= day_cost:
                split.append((a, AbsenceType.VACATION))
                used += day_cost
            else:
                split.append((a, AbsenceType.OVERTIME))
    return split


def rebook_freed_closure_days(db: Session, tenant_id, user_id, freed_dates, acting_user: User,
                              lock: bool = True) -> None:
    """#511: book the closure absence on days that just became free.

    ``_create_closure_absences`` skips every day on which the employee already
    has an absence. When that absence later goes away (withdrawn or cancelled
    vacation request, deleted absence, approved DELETE or date-moving UPDATE
    change request), the closure day used to stay empty: full daily target and
    no absence, so the overtime account dropped and the mandatory leave was not
    counted. Callers pass the dates they freed, AFTER the delete or move.

    Callers must leave out dates whose removed absence was itself a closure day
    (``closure_id`` set): an admin who deletes one on purpose (the person
    worked) must not see it come straight back.

    Booking goes through ``_create_closure_absences`` with
    ``delete_time_entries=False``, so all of its guards apply (employment
    window, days without target, free special days, existing absences) and
    logged work on the day wins (#290). Afterwards the touched years are
    re-split in calendar order when ``closure_overtime_after_vacation`` is on,
    exactly like the enrolment path (#448).

    Locking: the caller holds the employee's anchor lock already;
    ``_create_closure_absences`` takes the same row again, which is a no-op
    inside the transaction. ``lock=False`` only for a preview that rolls back
    (R-RF-01: the working-hours previews take no anchor lock).
    """
    # Lazy import: the router imports this module (circular otherwise).
    from app.routers.company_closures import (
        _create_closure_absences, _get_holidays_for_range, _get_workdays,
    )

    freed = set(freed_dates or ())
    if not freed:
        return
    user = db.query(User).filter(
        User.id == user_id,
        User.tenant_id == tenant_id,  # F-026
    ).first()
    if not user or not user.is_active or not user.receives_company_closures:
        return

    lo, hi = min(freed), max(freed)
    closures = db.query(CompanyClosure).filter(
        CompanyClosure.tenant_id == tenant_id,  # F-026
        CompanyClosure.start_date <= hi,
        CompanyClosure.end_date >= lo,
    ).order_by(CompanyClosure.start_date).all()
    if not closures:
        return

    # The freed rows must be gone before ``_create_closure_absences`` reads the
    # days that are still taken.
    db.flush()
    resplit_years: set = set()
    for closure in closures:
        holidays = _get_holidays_for_range(db, closure.start_date, closure.end_date, tenant_id)
        holidays |= special_days_service.free_special_days_in_range(
            db, tenant_id, closure.start_date, closure.end_date
        )
        workdays = [
            d for d in _get_workdays(closure.start_date, closure.end_date, holidays)
            if d in freed
        ]
        if not workdays:
            continue
        if _create_closure_absences(
            db, closure, workdays, [user], acting_user, delete_time_entries=False, lock=lock,
        ):
            # Flush per closure: overlapping closures must see this booking
            # (same reason as in ``_enroll_user_in_open_closures``).
            db.flush()
            if closure.counts_as_vacation:
                resplit_years |= {d.year for d in workdays}

    if resplit_years and settings_service.get_bool_setting(
        db, "closure_overtime_after_vacation", tenant_id, False
    ):
        for yr in sorted(resplit_years):
            resplit_year_closures(db, tenant_id, yr, user_ids=[user_id])


def _in_window(d: date, window: dict) -> bool:
    first, last = window.get('first_work_day'), window.get('last_work_day')
    return (first is None or d >= first) and (last is None or d <= last)


def window_diff_years(years: Iterable[int], old: dict, new: dict) -> Set[int]:
    """Jahre aus ``years``, in denen sich das Beschäftigungsfenster ändert —
    mindestens ein Tag liegt nur im alten oder nur im neuen Fenster. Die
    Zugehörigkeit wechselt nur an den Grenzen, also genügt der Vergleich an
    Jahresanfang/-ende und an den Grenztagen beider Fenster."""
    out: Set[int] = set()
    bounds = [d for w in (old, new) for f in ('first_work_day', 'last_work_day')
              for d in (w.get(f),) if d is not None]
    for y in years:
        lo, hi = date(y, 1, 1), date(y, 12, 31)
        probes = {lo, hi}
        for b in bounds:
            for p in (b - timedelta(days=1), b, b + timedelta(days=1)):
                if lo <= p <= hi:
                    probes.add(p)
        if any(_in_window(p, old) != _in_window(p, new) for p in probes):
            out.add(y)
    return out


def _stale_years_for_window_change(db: Session, tenant_id, user: User, old: dict, new: dict) -> List[int]:
    """Abgeschlossene Jahre, deren Übertrag das geänderte Fenster veraltet — unabhängig
    von Betriebsferien. Ohne eigenen Übertrag aus dem Abschluss zählt ein Jahr nur, wenn
    das neue Fenster es berührt (sonst meldete jeder nachgetragene Eintritt auch die
    Jahre, die ohne die Person abgeschlossen wurden)."""
    own = {row[0] - 1 for row in db.query(YearCarryover.year).filter(
        YearCarryover.tenant_id == tenant_id,  # F-026
        YearCarryover.user_id == user.id,
        YearCarryover.source == "year_closing",
    ).all()}
    first, last = new.get('first_work_day'), new.get('last_work_day')
    changed = window_diff_years(calculation_service.all_closed_years(db, tenant_id), old, new)
    return sorted(
        y for y in changed
        if y in own or ((first is None or first.year <= y) and (last is None or last.year >= y))
    )


def rebook_closures_for_window_change(db: Session, tenant_id, user: User, old: dict, new: dict,
                                      acting_user: User) -> Optional[str]:
    """R4-B2-01 / R4-B1-03: Betriebsferien einem verschobenen Beschäftigungsfenster
    folgen lassen — in der Transaktion des Aufrufers, VOR der #314-Neuaufteilung
    (``resplit_after_budget_change``).

    - Neu abgedeckte Schließtage (im neuen, nicht im alten Fenster) bucht
      ``rebook_freed_closure_days`` mit allen Schutzregeln des Anlegens
      (gearbeitete Tage, Tage ohne Soll laut Snapshot, ``free``-Sondertage,
      bestehende Abwesenheiten, Teilnahme). Auch vergangene Schließungen offener
      Jahre — sonst hinge das Ergebnis von der Reihenfolge der Eingaben ab.
    - Schließtag-Zeilen (``closure_id`` gesetzt) außerhalb des neuen Fensters
      fallen weg (Summenprotokoll je Schließung); private Abwesenheiten bleiben.
    - Abgeschlossene Jahre werden nie angefasst, nur gemeldet (Fix #5).

    Rückgabe: Hinweistext (oder None)."""
    from app.routers.company_closures import (
        _audit_closure_absence_booking, _audit_closure_absence_deletion,
    )

    closures = db.query(CompanyClosure).filter(
        CompanyClosure.tenant_id == tenant_id,  # F-026
    ).order_by(CompanyClosure.start_date).all()
    span_years: Set[int] = set()
    for cl in closures:
        span_years.update(range(cl.start_date.year, cl.end_date.year + 1))
    closed = set(calculation_service.closed_years_in_range(db, tenant_id, span_years))

    # 1. Verkürzt: Schließtag-Zeilen außerhalb des neuen Fensters (offene Jahre).
    outside = [
        a for a in db.query(Absence).filter(
            Absence.tenant_id == tenant_id,  # F-026
            Absence.user_id == user.id,
            Absence.closure_id.isnot(None),
        ).all()
        if not _in_window(a.date, new) and a.date.year not in closed
    ]
    by_closure: Dict = {}
    for a in outside:
        by_closure[a.closure_id] = by_closure.get(a.closure_id, 0) + 1
        db.delete(a)
    closure_by_id = {cl.id: cl for cl in closures}
    for cid, n in by_closure.items():
        if cid in closure_by_id:
            _audit_closure_absence_deletion(
                db, acting_user, closure_by_id[cid], n,
                "Tag außerhalb des geänderten Beschäftigungszeitraums",
                subject_user_id=user.id,
            )
    if outside:
        db.flush()

    # 2. Erweitert: neu abgedeckte Tage der Schließungen (offene Jahre).
    newly = set()
    for cl in closures:
        d = cl.start_date
        while d <= cl.end_date:
            if d.year not in closed and _in_window(d, new) and not _in_window(d, old):
                newly.add(d)
            d += timedelta(days=1)
    booked = 0
    if newly:
        def _count() -> Dict:
            out: Dict = {}
            for (cid,) in db.query(Absence.closure_id).filter(
                Absence.tenant_id == tenant_id,  # F-026
                Absence.user_id == user.id,
                Absence.closure_id.isnot(None),
                Absence.date.in_(sorted(newly)),
            ).all():
                out[cid] = out.get(cid, 0) + 1
            return out
        before = _count()
        rebook_freed_closure_days(db, tenant_id, user.id, newly, acting_user)
        db.flush()
        after = _count()
        for cid, n in after.items():
            added = n - before.get(cid, 0)
            booked += added
            if added and cid in closure_by_id:
                _audit_closure_absence_booking(
                    db, acting_user, closure_by_id[cid], added,
                    "Tag im geänderten Beschäftigungszeitraum", user.id,
                )

    parts = []
    if booked:
        parts.append(
            f"Betriebsferien im geänderten Beschäftigungszeitraum nachgebucht: {_days(booked)}."
        )
    if outside:
        parts.append(
            f"Betriebsferien außerhalb des geänderten Beschäftigungszeitraums entfernt: "
            f"{_days(len(outside))}."
        )
    stale = calculation_service.closed_year_warning_text(
        _stale_years_for_window_change(db, tenant_id, user, old, new))
    if stale:
        parts.append(stale)
    return " ".join(parts) or None


def rebook_closures_for_participation_change(db: Session, tenant_id, user: User, enabled: bool,
                                             acting_user: User, today: date) -> tuple:
    """R-RF-02 (Entscheidung 2026-12-26): Teilnahme an Betriebsferien nachträglich
    umgeschaltet — in der Transaktion des Aufrufers, NACH dem Setzen von
    ``receives_company_closures`` und vor der #314-Neuaufteilung des Routers.

    - **Aus:** Schließtag-Zeilen (``closure_id`` gesetzt) mit Datum NACH ``today``
      fallen weg (offene Jahre); heutige und vergangene bleiben stehen,
      Privaturlaub wird nie angefasst. Sammelzeile je Schließung im Protokoll
      der Person.
    - **An:** alle Schließtage offener Jahre im Beschäftigungsfenster werden
      gebucht, auch vergangene — wie beim Anlegen einer Person mit vergangenem
      Eintritt (R5-B2-02). Ohne ersten Arbeitstag wie beim Anlegen nur laufende und
      künftige Schließungen (#290). Gebucht wird über :func:`rebook_freed_closure_days`
      mit allen Schutzregeln des Anlegens (gearbeitete Tage, Tage ohne Soll,
      ``free``-Sondertage, vorhandene Abwesenheiten, aktiv). Abgeschlossene Jahre
      werden nie angefasst, nur gemeldet (Fix #5).

    Rückgabe: ``(hinweis oder None, Jahre mit entfernten Zeilen)`` — die Jahre
    braucht der Aufrufer für ``resplit_after_budget_change``."""
    from app.routers.company_closures import (
        _audit_closure_absence_booking, _audit_closure_absence_deletion,
    )

    closures = db.query(CompanyClosure).filter(
        CompanyClosure.tenant_id == tenant_id,  # F-026
    ).order_by(CompanyClosure.start_date).all()
    span_years: Set[int] = set()
    for cl in closures:
        span_years.update(range(cl.start_date.year, cl.end_date.year + 1))
    closed = set(calculation_service.closed_years_in_range(db, tenant_id, span_years))
    closure_by_id = {cl.id: cl for cl in closures}
    window = {"first_work_day": user.first_work_day, "last_work_day": user.last_work_day}

    if not enabled:
        future = [
            a for a in db.query(Absence).filter(
                Absence.tenant_id == tenant_id,  # F-026
                Absence.user_id == user.id,
                Absence.closure_id.isnot(None),
                Absence.date > today,
            ).all()
            if a.date.year not in closed
        ]
        by_closure: Dict = {}
        for a in future:
            by_closure[a.closure_id] = by_closure.get(a.closure_id, 0) + 1
            db.delete(a)
        for cid, n in by_closure.items():
            if cid in closure_by_id:
                _audit_closure_absence_deletion(
                    db, acting_user, closure_by_id[cid], n,
                    "Teilnahme an Betriebsferien beendet", subject_user_id=user.id,
                )
        if future:
            db.flush()
        hint = (f"Künftige Betriebsferien entfernt (Teilnahme beendet): {_days(len(future))}."
                if future else None)
        return hint, {a.date.year for a in future}

    days: Set[date] = set()
    stale_years: Set[int] = set()
    for cl in closures:
        # Ohne ersten Arbeitstag ist der Eintritt unbekannt: wie beim Anlegen (#290)
        # nur laufende und künftige Schließungen — sonst hinge das Ergebnis davon ab,
        # ob die Teilnahme beim Anlegen oder später eingeschaltet wurde.
        if user.first_work_day is None and cl.end_date < today:
            continue
        d = cl.start_date
        while d <= cl.end_date:
            if _in_window(d, window) and d.weekday() < 5:
                if d.year in closed:
                    stale_years.add(d.year)
                else:
                    days.add(d)
            d += timedelta(days=1)
    booked = 0
    if days:
        def _count() -> Dict:
            out: Dict = {}
            for (cid,) in db.query(Absence.closure_id).filter(
                Absence.tenant_id == tenant_id,  # F-026
                Absence.user_id == user.id,
                Absence.closure_id.isnot(None),
                Absence.date.in_(sorted(days)),
            ).all():
                out[cid] = out.get(cid, 0) + 1
            return out
        before = _count()
        rebook_freed_closure_days(db, tenant_id, user.id, days, acting_user)
        db.flush()
        for cid, n in _count().items():
            added = n - before.get(cid, 0)
            booked += added
            if added and cid in closure_by_id:
                _audit_closure_absence_booking(
                    db, acting_user, closure_by_id[cid], added,
                    "Teilnahme an Betriebsferien eingeschaltet", user.id,
                )
    parts = []
    if booked:
        parts.append(f"Betriebsferien nachgebucht (Teilnahme eingeschaltet): {_days(booked)}.")
    if stale_years:
        ys = ", ".join(str(y) for y in sorted(stale_years))
        parts.append(f"Betriebsferien in abgeschlossenen Jahren ({ys}) nicht gebucht — "
                     f"der Jahresabschluss bleibt unverändert.")
    return (" ".join(parts) or None), set()


def closure_billable_days(db: Session, user: User, lo: date, hi: date) -> Dict[date, bool]:
    """R-RF-01: je Werktag einer Schließung zwischen ``lo`` und ``hi`` (offene
    Jahre), ob der Tag laut Snapshot gebucht würde
    (``calculation_service.is_vacation_billable_day``). Aufgenommen VOR einer
    Arbeitszeit-Änderung, verglichen danach in
    :func:`rebook_closure_days_with_new_target`."""
    closures = db.query(CompanyClosure.start_date, CompanyClosure.end_date).filter(
        CompanyClosure.tenant_id == user.tenant_id,  # F-026
        CompanyClosure.start_date <= hi,
        CompanyClosure.end_date >= lo,
    ).all()
    days: Set[date] = set()
    for start, end in closures:
        d = max(start, lo)
        while d <= min(end, hi):
            if d.weekday() < 5:
                days.add(d)
            d += timedelta(days=1)
    if not days:
        return {}
    closed = set(calculation_service.closed_years_in_range(
        db, user.tenant_id, {d.year for d in days}))
    rows = calculation_service.user_wh_changes(db, user)
    return {
        d: calculation_service.is_vacation_billable_day(db, user, d, wh_changes=rows)
        for d in sorted(days) if d.year not in closed
    }


def rebook_closure_days_with_new_target(db: Session, user: User, before: Dict[date, bool],
                                        acting_user: User, lock: bool = True,
                                        audit: bool = True) -> int:
    """R-RF-01: Schließtage, die durch eine Arbeitszeit-Änderung (Anlegen oder
    Löschen) NEU ein Soll bekommen, nachbuchen — in der Transaktion des
    Aufrufers, nach dem Anwenden der Änderung und vor der #314-Neuaufteilung
    des Routers. ``before`` stammt aus :func:`closure_billable_days`.

    Nur Tage, die vorher nicht gebucht würden und jetzt schon: ein Tag, der
    schon vorher Soll hatte und leer ist, wurde bewusst geleert (#511) und
    bleibt leer. Gebucht wird über :func:`rebook_freed_closure_days` mit allen
    Schutzregeln des Anlegens (gearbeitete Tage, Fenster, ``free``-Sondertage,
    bestehende Abwesenheiten, Teilnahme) — auch vergangene Tage offener Jahre,
    wie bei R4-B2-01; abgeschlossene Jahre stehen nicht in ``before``.

    Protokoll wie beim verschobenen Beschäftigungszeitraum (R5-E1-02): je
    Schließung eine Sammelzeile bei der Person — nur mit ``audit=True``; die
    Vorschauen rufen mit ``audit=False`` (sie protokollieren nie).

    Rückgabe: Zahl der gebuchten Schließtage."""
    from app.routers.company_closures import _audit_closure_absence_booking

    if not before:
        return 0
    rows = calculation_service.user_wh_changes(db, user)
    gained = {d for d, was in before.items()
              if not was and calculation_service.is_vacation_billable_day(db, user, d, wh_changes=rows)}
    if not gained:
        return 0

    def _count() -> Dict:
        out: Dict = {}
        for (cid,) in db.query(Absence.closure_id).filter(
            Absence.tenant_id == user.tenant_id,  # F-026
            Absence.user_id == user.id,
            Absence.closure_id.isnot(None),
            Absence.date.in_(sorted(gained)),
        ).all():
            out[cid] = out.get(cid, 0) + 1
        return out

    n_before = _count()
    rebook_freed_closure_days(db, user.tenant_id, user.id, gained, acting_user, lock=lock)
    db.flush()
    booked = 0
    for cid, n in _count().items():
        added = n - n_before.get(cid, 0)
        booked += added
        if added and audit:
            closure = db.query(CompanyClosure).filter(
                CompanyClosure.tenant_id == user.tenant_id,  # F-026
                CompanyClosure.id == cid,
            ).first()
            if closure is not None:
                _audit_closure_absence_booking(
                    db, acting_user, closure, added,
                    "Tag mit neuem Soll nach einer Arbeitszeit-Änderung", user.id,
                )
    return booked


def remove_closure_days_without_target(db: Session, user: User, before: Dict[date, bool],
                                       acting_user: User, audit: bool = True) -> int:
    """R-RF-03: Schließtag-Zeilen an Tagen, die durch eine Arbeitszeit-Änderung
    (Anlegen oder Löschen) ihr Soll VERLIEREN, entfernen — Gegenstück zu
    :func:`rebook_closure_days_with_new_target` und dieselbe Regel wie das
    Neuspeichern einer Schließung (B5): die Schließung bucht an Tagen ohne Soll
    nichts, das Ergebnis hängt so nicht von der Reihenfolge ab. Nur Tage, die
    vorher gebucht würden (``before`` aus :func:`closure_billable_days`, offene
    Jahre); Privaturlaub bleibt unangetastet. Sammelzeile je Schließung im
    Protokoll der Person nur mit ``audit=True`` (Vorschauen nie).

    Rückgabe: Zahl der entfernten Schließtage."""
    from app.routers.company_closures import _audit_closure_absence_deletion

    if not before:
        return 0
    # Wie B5 (update_closure): nur aktive Teilnehmende. Stehengebliebene Zeilen
    # Nicht-(mehr-)Teilnehmender/Inaktiver bleiben — retarget_absence_hours hat sie
    # schon auf 0 h gezogen und zieht sie beim Löschen der Änderung zurück; das
    # Nachbuchen (rebook_freed_closure_days) gilt für sie nicht (Release-Review 1.29.0).
    if not user.is_active or not user.receives_company_closures:
        return 0
    rows = calculation_service.user_wh_changes(db, user)
    lost = {d for d, was in before.items()
            if was and not calculation_service.is_vacation_billable_day(db, user, d, wh_changes=rows)}
    if not lost:
        return 0
    doomed = db.query(Absence).filter(
        Absence.tenant_id == user.tenant_id,  # F-026
        Absence.user_id == user.id,
        Absence.closure_id.isnot(None),
        Absence.date.in_(sorted(lost)),
    ).all()
    by_closure: Dict = {}
    for a in doomed:
        by_closure[a.closure_id] = by_closure.get(a.closure_id, 0) + 1
        db.delete(a)
    if doomed:
        db.flush()
    if audit:
        for cid, n in by_closure.items():
            closure = db.query(CompanyClosure).filter(
                CompanyClosure.tenant_id == user.tenant_id,  # F-026
                CompanyClosure.id == cid,
            ).first()
            if closure is not None:
                _audit_closure_absence_deletion(
                    db, acting_user, closure, n,
                    "Tag ohne Soll nach einer Arbeitszeit-Änderung", subject_user_id=user.id,
                )
    return len(doomed)


def closure_removed_hint(n: int) -> Optional[str]:
    """Hinweis zu :func:`remove_closure_days_without_target` (0 → None)."""
    return f"Betriebsferien an Tagen ohne Soll entfernt: {_days(n)}." if n else None


def closure_rebook_hint(n: int) -> Optional[str]:
    """Hinweis zu :func:`rebook_closure_days_with_new_target` (0 → None)."""
    return f"Betriebsferien an Tagen mit neuem Soll nachgebucht: {_days(n)}." if n else None


def vacation_closure_years(db: Session, tenant_id, lo: Optional[date] = None,
                           hi: Optional[date] = None) -> Set[int]:
    """Jahre, die eine Betriebsferien-Schließung mit ``counts_as_vacation`` berührt,
    beschränkt auf den Zeitraum ``lo..hi`` (``None`` = offen). Für Budget-Schreibwege
    ohne festes Jahr (Arbeitszeit-Änderung ab Datum, Ein-/Austritt verschoben)."""
    q = db.query(CompanyClosure.start_date, CompanyClosure.end_date).filter(
        CompanyClosure.tenant_id == tenant_id,  # F-026
        CompanyClosure.counts_as_vacation == True,  # noqa: E712
    )
    if lo is not None:
        q = q.filter(CompanyClosure.end_date >= lo)
    if hi is not None:
        q = q.filter(CompanyClosure.start_date <= hi)
    years: Set[int] = set()
    for start, end in q.all():
        first = max(start.year, lo.year) if lo is not None else start.year
        last = min(end.year, hi.year) if hi is not None else end.year
        years.update(range(first, last + 1))
    return years


def _closure_types(db: Session, tenant_id, years: Iterable[int], user_ids) -> Dict[tuple, AbsenceType]:
    q = db.query(Absence.id, Absence.user_id, Absence.date, Absence.type).filter(
        Absence.tenant_id == tenant_id,  # F-026
        Absence.closure_id.isnot(None),
        Absence.date >= date(min(years), 1, 1),
        Absence.date <= date(max(years), 12, 31),
    )
    if user_ids is not None:
        q = q.filter(Absence.user_id.in_(list(user_ids)))
    return {(r.id, r.user_id, r.date): r.type for r in q.all()}


def resplit_after_budget_change(db: Session, tenant_id, years: Iterable[int],
                                user_ids: Optional[Iterable] = None,
                                include_closed: bool = False) -> Optional[str]:
    """R3-B2-01: #314-Aufteilung nach einer Änderung des Urlaubs-BUDGETS neu rechnen.

    ``resplit_year_closures`` verteilt das Jahresbudget (``get_vacation_account.
    budget_days``) auf Privaturlaub und Schließtage. Ändert sich das Budget —
    „Urlaub ergänzen“, Vertrags-``vacation_days`` (Arbeitszeit-Änderung anlegen/
    löschen), manueller Übertrag, Jahresabschluss anlegen/löschen (Übertrag ins
    Folgejahr), Ein-/Austritt verschoben —, oder wird Privaturlaub gebucht oder frei,
    muss die Aufteilung folgen, sonst hängt das Ergebnis von der Reihenfolge der
    Eingaben ab (BERECHNUNGEN §9.4) und der Resturlaub kann negativ werden.

    Nur bei eingeschaltetem ``closure_overtime_after_vacation``; abgeschlossene Jahre
    (``closed_years_in_range``) bleiben unangetastet (Fix #5: nur melden, das tun die
    Aufrufer über ``stale_year_closing_warning``). Umgebucht wird nur bei ``user_ids``
    (``None`` = alle). Rückgabe: Hinweistext, wenn sich dabei Schließtage zwischen Urlaub und
    Überstundenausgleich verschoben haben — der Saldo ändert sich dann sichtbar.

    ``include_closed`` nur für den ERNEUTEN Jahresabschluss: er rechnet das Jahr
    bewusst neu, also auch dessen Aufteilung (sonst andere Zahlen als „löschen und
    neu abschließen“).
    """
    if not settings_service.get_bool_setting(db, "closure_overtime_after_vacation", tenant_id, False):
        return None
    wanted = set(years)
    if not wanted:
        return None
    db.flush()  # die Budgetänderung muss für ``get_vacation_account`` sichtbar sein
    open_years = sorted(wanted if include_closed else
                        wanted - set(calculation_service.closed_years_in_range(db, tenant_id, wanted)))
    if not open_years:
        return None
    ids = set(user_ids) if user_ids is not None else None
    # #627: der Rest wirkt ins offene Folgejahr weiter — auch dessen Schließtage beobachten.
    touched = sorted(set(open_years).union(
        *(_following_years(db, tenant_id, yr) for yr in open_years)))
    before = _closure_types(db, tenant_id, touched, ids)
    if not before:
        return None
    for yr in open_years:
        resplit_year_closures(db, tenant_id, yr, user_ids=ids)
    db.flush()
    after = _closure_types(db, tenant_id, touched, ids)
    to_overtime = sum(1 for k, t in before.items()
                      if t == AbsenceType.VACATION and after.get(k) == AbsenceType.OVERTIME)
    to_vacation = sum(1 for k, t in before.items()
                      if t == AbsenceType.OVERTIME and after.get(k) == AbsenceType.VACATION)
    return budget_resplit_hint(to_vacation, to_overtime,
                               len({k[1] for k, t in before.items() if after.get(k) != t}))


def _days(n: int) -> str:
    return "1 Schließtag" if n == 1 else f"{n} Schließtage"


def budget_resplit_hint(to_vacation: int, to_overtime: int, persons: int = 1) -> Optional[str]:
    """Deutscher Hinweis zu ``resplit_after_budget_change`` (keine Änderung → None)."""
    parts = []
    if to_vacation:
        parts.append(f"{_days(to_vacation)} jetzt Urlaub statt Überstundenausgleich")
    if to_overtime:
        parts.append(f"{_days(to_overtime)} jetzt Überstundenausgleich statt Urlaub")
    if not parts:
        return None
    who = f" ({persons} Personen)" if persons > 1 else ""
    return ("Betriebsferien neu aufgeteilt" + who + ": " + ", ".join(parts)
            + ". Der Überstundensaldo ändert sich entsprechend.")
