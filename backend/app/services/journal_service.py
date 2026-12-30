"""Monatsjournal-Service: Tagesgenaue Übersicht über Zeit- und Abwesenheitseinträge."""
from datetime import date
from calendar import monthrange
from decimal import Decimal
from typing import Dict, List, Any
from sqlalchemy.orm import Session

from app.models import (
    User, TimeEntry, Absence, PublicHoliday, AbsenceType, MASKED_ABSENCE_TYPES,
)
from app.services import calculation_service, special_days_service, work_window_service
from app.services.date_filters import date_in_month


_ABSENCE_TYPE_MAP = {
    AbsenceType.VACATION: "vacation",
    AbsenceType.SICK: "sick",
    AbsenceType.TRAINING: "training",
    AbsenceType.OVERTIME: "overtime",
    AbsenceType.OTHER: "other",
    AbsenceType.PAID_LEAVE: "paid_leave",  # Fix: sonst als "other" typisiert
}


def get_journal(
    db: Session, user: User, year: int, month: int, include_health_data: bool = True,
) -> Dict[str, Any]:
    """Tagesgenaues Monatsjournal.

    Fix #6 (Art. 9 DSGVO): ``include_health_data=False`` maskiert SICK-Tage
    (Tagestyp + Absence-Label -> "absent"), ohne die Soll-/Ist-/Saldo-Rechnung
    zu verändern (SICK bleibt als gearbeitet angerechnet, wie in reports.py).
    Default True für Abwärtskompatibilität (Eigenansicht ``/journal/me``); der
    Admin-Endpoint gated explizit + auditiert den Zugriff.
    """
    _, last_day = monthrange(year, month)

    # #312/#376 DSGVO: eigene Abwesenheitsgründe können sensibel sein (z. B.
    # „Kind krank"/„Reha") — jede Absence mit reason_id wird (wie SICK) maskiert,
    # wenn keine Gesundheitsdaten angefordert sind. Bei angeforderten Daten zeigt
    # das Label den eigenen Grund-Namen (Parität zu export_/ods_export_service).
    reason_names: Dict[str, str] = {}
    if include_health_data:
        from app.models import AbsenceReason
        reason_names = {
            str(r.id): r.name for r in db.query(AbsenceReason).filter(
                AbsenceReason.tenant_id == user.tenant_id
            ).all()
        }

    def _is_masked(a: Absence) -> bool:
        # #514: dieselbe Menge wie die Abwesenheitsseite — maskierte nur SICK,
        # verriet der Abgleich beider Ansichten, welche „Abwesend“-Tage Krankheit waren.
        return not include_health_data and (a.type in MASKED_ABSENCE_TYPES or a.reason_id is not None)

    def _abs_type_label(a: Absence) -> str:
        if _is_masked(a):
            return "absent"
        if a.reason_id is not None:
            return reason_names.get(str(a.reason_id)) or a.type.value
        return a.type.value

    entries = db.query(TimeEntry).filter(
        TimeEntry.user_id == user.id,
        TimeEntry.tenant_id == user.tenant_id,  # F-026
        date_in_month(TimeEntry.date, year, month),
    ).order_by(TimeEntry.date, TimeEntry.start_time).all()

    entries_by_date: Dict[date, List[TimeEntry]] = {}
    for e in entries:
        entries_by_date.setdefault(e.date, []).append(e)

    absences = db.query(Absence).filter(
        Absence.user_id == user.id,
        Absence.tenant_id == user.tenant_id,  # F-026
        date_in_month(Absence.date, year, month),
    ).order_by(Absence.date, Absence.type).all()

    absences_by_date: Dict[date, List[Absence]] = {}
    for a in absences:
        absences_by_date.setdefault(a.date, []).append(a)

    # F-026 + CLAUDE.md PublicHoliday rule: scope holidays to the user's tenant.
    holidays = db.query(PublicHoliday).filter(
        date_in_month(PublicHoliday.date, year, month),
        PublicHoliday.tenant_id == user.tenant_id,
    ).all()
    holiday_map: Dict[date, str] = {h.date: h.name for h in holidays}
    holiday_dates: set = set(holiday_map)

    # #146/#193: the per-day target rows MUST apply the same special-day rule
    # (24./31.12. and reduced days, ``special_day_target``) and employment-window guard as get_monthly_target — otherwise
    # the day rows do not sum to monthly_summary.target_hours (a half-day 24.12.
    # showed the full Tagessoll; days before first_work_day showed full target).
    #
    # Finding 3 (Whole-Branch-Review, #377 Baustein 2b): for a
    # use_fixed_monthly_target user, this deliberately stays a per-day PLANNED
    # attendance figure (get_daily_target_for_date's use_daily_schedule
    # fallback), NOT a decomposition of the flat monthly Soll — a flat
    # agreed_monthly_hours target has no per-day home, and the "flexible
    # remainder" (see design spec §5 Bekannte Grenze) is intentionally not
    # smeared across days. The day rows will therefore NOT sum to
    # monthly_summary.target_hours for a fixed-mode user; that summary block
    # (below, via get_monthly_target/get_overtime_account) stays the
    # authoritative Soll. Do not "fix" the day rows to reconcile — see Finding 1
    # for why the summary, not the days, is the source of truth here.
    # #463: Fix-Modus einmal bestimmen (identische Bedingung wie in
    # ``get_range_actual``/``get_range_target``: das Flag allein genuegt nicht,
    # ohne ``agreed_monthly_hours`` gibt es kein festes Soll) — unten, nach dem
    # Preload der Verlaufszeilen.
    special_day_config = special_days_service.get_special_day_config(db, user.tenant_id, year)

    # #449: EIN Preload je Mitarbeitendem statt einer WorkingHoursChange-Query
    # pro Tag (bis zu 31× get_schedule_for_date über _eff_daily_target unten).
    # F-026: tenant-gefiltert.
    wh_changes = calculation_service.user_wh_changes(db, user)
    # Teil A (Task 11): Modus aus dem Monatsvertrag dieses Monats.
    fixed_mode = calculation_service.month_contract(db, user, year, month, wh_changes).fixed_mode
    # F901: Ist und Saldo der Tageszeile nur an Tagen, deren Ist zählt — dieselbe
    # Regel wie ``get_range_actual`` (Monatssumme). Die Zeiteinträge selbst
    # bleiben sichtbar (§16).
    ist_counted = calculation_service.ist_counted_predicate(db, user, wh_changes)

    def _raw_daily_target(d: date) -> Decimal:
        """Ungewichtetes Tagessoll laut Snapshot (Gewicht der Gutschrift)."""
        schedule = calculation_service.get_schedule_for_date(db, user, d, wh_changes=wh_changes)
        return calculation_service.get_daily_target_for_date(user, d, schedule)

    def _eff_daily_target(d: date, raw: Decimal) -> Decimal:
        """Tagessoll nach Sondertag-/Verkürzungsregel; ``raw`` = :func:`_raw_daily_target`
        des Tages (einmal je Tag aufgelöst, F085)."""
        if not calculation_service._within_employment_window(user, d):
            return Decimal("0")
        return special_days_service.special_day_target(d, raw, special_day_config)

    def _absence_day_target(d: date, day_absences: List[Absence], worked: Decimal) -> Decimal:
        """L2 + L3 (Audit 2026-07-31): Tages-Soll an einem Tag MIT Abwesenheit —
        aus DERSELBEN Quelle wie die Berechnung (``get_monthly_target``) und die
        §16-Datei (``export_service.absence_day_target``):
        ``calculation_service._day_soll_contribution``.

        Vorher standen hier zwei Einzelpflaster nebeneinander, die beide von der
        maßgeblichen Rechnung abwichen:

        * **L2** (Regression 1.18.0): die Klemmung des soll-reduzierenden Anteils
          auf ``max(0, Tagessoll − gearbeitet)`` wurde auch auf HALBTAGE
          angewandt. ``_day_soll_contribution`` klemmt bewusst nur ganztägige
          Abwesenheiten (``half is False``); ein Halbtag behält immer
          0,5 × Tagessoll. Bei einem Halbtag mit mehr Arbeit als der nicht freien
          Hälfte zeigte die Tageszeile 6/6/0, während die Berechnung im SELBEN
          Response 4/6/+2 sagte (und die §16-Datei ebenfalls 4/6).
        * **L3**: bei einer Abwesenheit OHNE Zeiteintrag wurde
          ``actual = target = Σ absence.hours`` gesetzt. Bei einem Halbtag schrieb
          das die offene Arbeitshälfte als ERBRACHTES Ist gut (4/4/0 statt
          4/0/−4) und färbte ausgerechnet die Zeile grün, in der eine fehlende
          Erfassung auffallen soll.

        Ist-Seite: ``gearbeitete Stunden + gutgeschriebene TRAINING/SICK-Stunden``
        — dieselbe Regel wie ``get_range_actual``. TRAINING/SICK/OVERTIME sind
        nicht soll-reduzierend und fallen daher aus der Half-Map heraus (wie im
        Export-Zwilling; im calculation_service erledigt das die Query).

        Ganztagsfälle bleiben byte-identisch: ohne Zeiteintrag 0 (der Tag fällt
        auch aus ``get_monthly_target``), mit behaltenem Zeiteintrag
        ``min(Tagessoll, gearbeitet)`` — genau die 1.18.0-F1-Klemmung.
        """
        soll_reducing = [
            a for a in day_absences
            if a.type not in (AbsenceType.TRAINING, AbsenceType.SICK, AbsenceType.OVERTIME)
        ]
        half_map = calculation_service._soll_reducing_absence_half_map(soll_reducing)
        return calculation_service._day_soll_contribution(
            db, user, d,
            # Feiertage sind oben schon in einen eigenen Zweig abgebogen.
            holiday_dates=set(),
            absence_half_map=half_map,
            wh_changes=wh_changes,  # #449: derselbe Preload wie _eff_daily_target oben
            special_cfg=special_day_config,
            worked_map={d: worked},
        )

    # Spec 13.2 (P19): Monatssumme der nicht angerechneten Anwesenheit.
    not_credited_total = 0
    days = []
    for day_num in range(1, last_day + 1):
        d = date(year, month, day_num)
        weekday = d.weekday()
        is_weekend = weekday >= 5
        is_holiday_day = d in holiday_map

        day_entries = entries_by_date.get(d, [])
        day_absences = absences_by_date.get(d, [])

        if is_weekend:
            day_type = "weekend"
        elif is_holiday_day:
            day_type = "holiday"
        elif day_entries and day_absences:
            day_type = "mixed"
        elif day_absences:
            # Fix #6 + #312/#376: mask a SICK OR custom-reason day type when health
            # data is not requested. Sonst zeigt das Tages-Farb-/Label die base-type.
            if _is_masked(day_absences[0]):
                day_type = "absent"
            else:
                day_type = _ABSENCE_TYPE_MAP.get(day_absences[0].type, "other")
        elif day_entries:
            day_type = "work"
        else:
            day_type = "empty"

        time_hours = Decimal(str(sum(e.net_hours for e in day_entries)))
        not_credited_total += sum(work_window_service.not_credited_minutes(e) for e in day_entries)

        # Credited absence hours (TRAINING, SICK count as worked)
        # Audit 2026-07-31 (Fund K): mit demselben Tages-Gewicht wie im
        # calculation_service — an Wochenende/Feiertag 0, am Sondertag/verkürzten
        # Tag nach der Regel von ``special_day_target``. Damit sagt die Tageszeile dasselbe wie das
        # ``monthly_summary`` im SELBEN Response (``get_monthly_actual``).
        # Vorlaeufer: der Vorgaenger-Commit dieses Audits addierte ``credited_sum``
        # im Wochenend-/Feiertagszweig, weil ``get_range_actual`` sie damals
        # ungefiltert summierte. Jetzt filtern beide Seiten — der Summand bleibt
        # stehen, ist an solchen Tagen aber per Gewicht 0.
        # #497: EINE Quelle fuer die Tages-Gutschrift — dieselbe Funktion nutzen
        # die Tageszeilen der §16-Datei-Exporte (Spalte „Differenz").
        raw_target = _raw_daily_target(d)  # F085: einmal je Tag
        credited_sum = calculation_service.credited_absence_hours(
            day_absences, d, holiday_dates, special_day_config,
            daily_target=raw_target,
        )

        if is_weekend or is_holiday_day:
            # ``credited_sum`` ist hier per Gewicht 0 → Ist = nur die Zeiteintraege.
            actual_hours = time_hours + credited_sum
            target_hours = Decimal("0")
        elif day_absences:
            # L2 + L3 (Audit 2026-07-31): EINE Quelle fuer Soll und Ist der
            # Abwesenheits-Tageszeile — identisch zu get_monthly_target/
            # get_monthly_actual und zum §16-Dateiexport. Deckt den frueheren
            # "nur Abwesenheit"- und den "Misch-Tag"-Zweig gemeinsam ab:
            # TRAINING/SICK werden ueber credited_sum dem Ist gutgeschrieben
            # (bei reiner Abwesenheit ist time_hours 0, das Ergebnis also
            # unveraendert deren Stundensumme), OVERTIME zaehlt 0 Ist und laesst
            # das Soll stehen.
            actual_hours = time_hours + credited_sum
            target_hours = _absence_day_target(d, day_absences, time_hours)
        else:
            actual_hours = time_hours
            target_hours = _eff_daily_target(d, raw_target)

        # #198: Tage ausserhalb des Beschaeftigungsfensters (vor first_work_day /
        # nach last_work_day) zaehlen kein Ist — symmetrisch zu get_monthly_actual
        # (#195; das Tagessoll ist via _eff_daily_target schon 0). Sonst weicht die
        # Summe der Tageszeilen vom angezeigten Monats-Ist ab, sobald ein TimeEntry/
        # SICK ausserhalb des Fensters liegt (Rehire/Import/Datumskorrektur). Die
        # Roh-Eintraege bleiben sichtbar (§16), zaehlen aber 0. target_hours wird
        # ebenfalls genullt (der Helper selbst kennt das Fenster nicht — er
        # bekaeme fuer einen out-of-window Misch-Tag min(Tagessoll, gearbeitet)
        # und erzeugte damit einen phantom-positiven Tages-Saldo neben dem auf 0
        # gesetzten Ist; Review 2026-06-23).
        if not calculation_service._within_employment_window(user, d):
            actual_hours = Decimal("0")
            target_hours = Decimal("0")
        # F901: Tag ohne Stundenzählung einer Person, die sonst Stunden zählt —
        # kein Ist, kein Soll, Saldo 0 (wie die Monatssumme).
        counted = ist_counted(d)
        if not counted:
            actual_hours = Decimal("0")
            target_hours = Decimal("0")

        # #463: Im festen Monats-Soll (#377 Baustein 2b) erzaehlten die
        # Tageszeilen bisher eine andere Geschichte als die Monatssumme
        # darunter. Ein Urlaubstag stand als 0 Ist / 0 Soll da (die
        # Abwesenheits-Logik oben mindert das Soll — im Fix-Modus mindert Urlaub
        # das flache Soll aber gerade NICHT, er schreibt die geplanten Stunden
        # dem Ist gut), und der Tages-Saldo hatte ueberhaupt keine definierte
        # Bedeutung. Der Melder las daraus einen Rechenfehler.
        #
        # Deshalb hier derselbe Schnitt wie in ``get_range_actual``: das
        # Tagesfeld traegt die GEPLANTE Anwesenheit (die Oberflaeche beschriftet
        # es im Fix-Modus als "Geplant" und blendet den Tages-Saldo aus), und
        # bezahlte Fehltage (Feiertag/freier 24./31.12. + VACATION/PAID_LEAVE) schreiben die
        # geplanten Stunden dem Ist gut — exakt die Menge aus
        # ``_FIXED_PAID_CREDIT_TYPES``/``fixed_month_credit``. SICK/TRAINING
        # laufen unveraendert ueber ``credited_sum`` (kein Doppelzaehlen: deren
        # Gewicht ist an Feiertagen 0).
        #
        # Verbindlich bleibt die Monatssumme — die Tageszeilen summieren sich im
        # Fix-Modus bewusst NICHT auf das flache Monats-Soll (siehe Kommentar am
        # Kopf dieser Funktion).
        if fixed_mode and calculation_service._within_employment_window(user, d):
            planned = calculation_service._fixed_planned_hours(
                db, user, d, special_day_config, wh_changes=wh_changes,
            )
            target_hours = planned
            # Release-Review 1.19.0: die Gutschrift MUSS ueber denselben Helfer
            # laufen wie die Monatssumme. Ein flaches "planned" wich an zwei
            # Stellen ab und erzeugte genau den Widerspruch neu, den #463
            # beheben soll — nur an anderen Tagen: ein HALBTAGS-Urlaub schrieb
            # der Zeile den ganzen Tag gut (Monat: die Haelfte), und an einem
            # Feiertag/Urlaubstag MIT Zeiteintrag (ueber den "+"-Knopf oder
            # normales Stempeln erreichbar) stand "gearbeitet + geplant" statt
            # der geklemmten Summe.
            paid_day_absences = [
                a for a in day_absences
                if a.type in calculation_service._FIXED_PAID_CREDIT_TYPES
                and a.start_time is None  # nur ganztaegig, wie die Monatsschleife
            ]
            fixed_credit = calculation_service.fixed_day_covered_hours(
                planned, paid_day_absences, time_hours,
                calculation_service.is_fixed_mode_holiday(d, holiday_dates, special_day_config),
            )
            actual_hours = (time_hours + credited_sum if counted else Decimal("0")) + fixed_credit

        balance = actual_hours - target_hours

        days.append({
            "date": d.isoformat(),
            "weekday": d.strftime("%A"),
            "type": day_type,
            "is_holiday": is_holiday_day,
            "holiday_name": holiday_map.get(d),
            "time_entries": [
                {
                    "id": str(e.id),
                    "start_time": e.start_time.strftime("%H:%M") if e.start_time else None,
                    "end_time": e.end_time.strftime("%H:%M") if e.end_time else None,
                    "break_minutes": e.break_minutes,
                    "net_hours": float(Decimal(str(e.net_hours)).quantize(Decimal("0.01"))),
                    "raw_start_time": e.raw_start_time.strftime("%H:%M") if e.raw_start_time else None,
                    "raw_end_time": e.raw_end_time.strftime("%H:%M") if e.raw_end_time else None,
                    "sunday_exception_reason": e.sunday_exception_reason,
                    "max_hours_exception_reason": e.max_hours_exception_reason,
                    "uncredited_minutes": int(e.uncredited_minutes or 0),
                    "not_credited_minutes": work_window_service.not_credited_minutes(e),
                    "credit_override": bool(e.credit_override),
                    "auto_closed": bool(e.auto_closed),
                }
                for e in day_entries
            ],
            "absences": [
                {
                    "id": str(a.id),
                    "type": _abs_type_label(a),  # Fix #6: SICK masked unless requested
                    # FE-1 (1.24.0): Grundtyp + eigener Grund fürs Bearbeiten-Formular
                    # (``type`` trägt bei eigenem Grund dessen NAMEN). Maskiert wie ``type``.
                    "base_type": None if _is_masked(a) else a.type.value,
                    "reason_id": (
                        str(a.reason_id) if a.reason_id is not None and not _is_masked(a) else None
                    ),
                    "hours": float(Decimal(str(a.hours)).quantize(Decimal("0.01"))),
                    "start_time": a.start_time.strftime("%H:%M") if a.start_time else None,
                    "end_time": a.end_time.strftime("%H:%M") if a.end_time else None,
                    # P1.1: Betriebsferien-Tag — Mitarbeitende beantragen hier keine Löschung.
                    "closure_day": a.closure_id is not None,
                }
                for a in day_absences
            ],
            "actual_hours": float(actual_hours.quantize(Decimal("0.01"))),
            "target_hours": float(target_hours.quantize(Decimal("0.01"))),
            "balance": float(balance.quantize(Decimal("0.01"))),
        })

    monthly_actual = calculation_service.get_monthly_actual(db, user, year, month)
    monthly_target = calculation_service.get_monthly_target(db, user, year, month)
    monthly_balance = monthly_actual - monthly_target

    yearly_overtime = calculation_service.get_overtime_account(db, user, year, month)

    return {
        "user": {
            "id": str(user.id),
            "first_name": user.first_name,
            "last_name": user.last_name,
        },
        "year": year,
        "month": month,
        "days": days,
        "monthly_summary": {
            "actual_hours": float(monthly_actual.quantize(Decimal("0.01"))),
            "target_hours": float(monthly_target.quantize(Decimal("0.01"))),
            "balance": float(monthly_balance.quantize(Decimal("0.01"))),
            "not_credited_minutes_total": not_credited_total,
            "paid_out_hours": float(
                calculation_service.payout_hours(db, user, year, month).quantize(Decimal("0.01"))),
        },
        "yearly_overtime": float(yearly_overtime.quantize(Decimal("0.01"))),
        # #463: siehe JournalResponse — die Oberflaeche muss den Modus kennen,
        # um die Tagesspalten "Soll"/"Saldo" nicht als verbindliche Zahlen
        # auszugeben. Verbindlich ist im Fix-Modus allein monthly_summary.
        "use_fixed_monthly_target": fixed_mode,
    }
