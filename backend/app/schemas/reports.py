from pydantic import BaseModel, ConfigDict, Field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, List, Literal, Optional
from app.schemas.vacation_supplement import StatutoryVacationWarning


class ScheduleChangeNotice(BaseModel):
    """Spec 14/P20: ein Hinweis zu einer Arbeitszeit-Änderung (letzte 30 Tage).
    Der Text kommt fertig aus ``reclamp_audit.notice_text`` — eine Quelle für
    Wortlaut, Grundtyp-Beschriftung und „neu: …"."""
    created_at: datetime
    effective_from: date
    kind: Literal["change", "reset", "delete"]
    text: str


class MonthlyDashboard(BaseModel):
    """Dashboard data for current month."""
    year: int
    month: int
    target_hours: float
    actual_hours: float
    balance: float
    # Spec 14: Hinweise zu Arbeitszeit-Änderungen der letzten 30 Tage, jüngste zuerst.
    schedule_change_notices: List[ScheduleChangeNotice] = []


class OvertimeHistory(BaseModel):
    """Overtime history by month."""
    year: int
    month: int
    target: float
    actual: float
    balance: float
    cumulative: float
    paid_out_hours: float = 0.0  # „Stunden auszahlen“: in cumulative abgezogen, nicht im Saldo


class OvertimeAccount(BaseModel):
    """Complete overtime account."""
    current_balance: float
    history: List[OvertimeHistory]
    milog_warnings: List[str] = []  # #377 §2 Abs.2 MiLoG (self-scoped; leer wenn Flag aus)
    # #402: bereits feststehender künftiger Freizeitausgleich (Σ Tages-Soll der
    # OVERTIME-Abwesenheiten bis 31.12.) + projizierter Saldo am Jahresende.
    # projected_year_end ist None, wenn kein künftiger Freizeitausgleich existiert
    # (Frontend blendet die Zeile dann aus).
    future_comp_hours: float = 0.0
    projected_year_end: Optional[float] = None


class WeeklyOverviewRow(BaseModel):
    """#500: eine ISO-Woche der Wochenübersicht im Mitarbeiter-Dashboard.

    Gleiche Bedeutung wie eine Zeile von :class:`OvertimeHistory`, nur je Woche:
    Soll/Ist/Saldo der Woche (laufende Woche bis zum #313-Stichtag) und das
    Überstundenkonto zum Wochenende.
    """
    week_start: date  # Montag
    week_end: date  # Sonntag
    iso_year: int
    iso_week: int
    target: float
    actual: float
    balance: float
    cumulative: float
    paid_out_hours: float = 0.0  # „Stunden auszahlen“: in dieser Woche vom Konto abgezogen


class YtdOvertime(BaseModel):
    """Year-to-date overtime summary (Jan 1 to today)."""
    year: int
    target_hours: float
    actual_hours: float
    overtime: float
    carryover_hours: float = 0.0
    paid_out_hours: float = 0.0  # in overtime abgezogen


class AbsenceYearSummary(BaseModel):
    """calc-03: Abwesenheitstage des eigenen Jahres, tagebasiert (Tagesprinzip)."""
    year: int
    vacation_days: float
    sick_days: Optional[float] = None  # None = unter Impersonation maskiert (Art. 9)
    training_days: float
    overtime_days: float
    other_days: Optional[float] = None
    paid_leave_days: Optional[float] = None
    total_days: float


class VacationAccount(BaseModel):
    """Vacation account for a year."""
    year: int
    budget_hours: float
    budget_days: float
    used_hours: float
    used_days: float
    remaining_hours: float
    remaining_days: float
    taken_before_days: Optional[float] = None  # #627: davon vor dem Start von PraxisZeit genommen
    # Year-end warning info
    carryover_deadline: Optional[date] = None  # Frist für den Rest dieses Jahres, None = keine (#627)
    has_carryover_warning: bool = False  # True if remaining vacation at year end
    # #585: Planungszahlen (nur ``GET /api/dashboard/vacation``, sonst None)
    entitlement_days: Optional[float] = None  # Anspruch des Jahres ohne Übertrag
    carryover_days: Optional[float] = None    # Übertrag aus dem Vorjahr
    closure_days: Optional[float] = None      # davon Betriebsferien (in used_days enthalten)
    pending_days: Optional[float] = None      # offene Urlaubsanträge im Jahr
    plannable_days: Optional[float] = None    # Grenze der Antragsprüfung − offene Anträge
    # #627: Urlaub über den Jahreswechsel (``calculation_service.vacation_limits``)
    provisional_carryover_days: float = 0.0   # voraussichtlicher Übertrag aus dem offenen Vorjahr
    carryover_pending: bool = False           # Vorjahresrest noch nicht angerechnet (Angabe vor dem Start fehlt)
    reserved_for_next_year_days: float = 0.0  # schon für das Folgejahr verplant
    # #627: noch offener Urlaub aus dem Vorjahr (0 nach Ablauf der Frist) und seine Frist
    previous_year_open_days: Optional[float] = None
    previous_year_deadline: Optional[date] = None  # None = keine Frist


class AdminUserOverview(BaseModel):
    """#194: per-user vacation account + YTD overtime for the admin user list.

    Bulk-served by GET /api/admin/users-overview so the frontend needs a
    single request instead of the former per-user N+1 vacation fetch.
    """
    user_id: str
    first_name: str
    last_name: str
    track_hours: bool
    vacation: VacationAccount
    overtime: YtdOvertime
    child_sick_used: float = 0.0   # #376 §45 SGB V: verbrauchte Kind-krank-Tage im Jahr
    child_sick_cap: int = 15       # #376: persönlicher Cap (MA-Feld → Tenant-Default → 15)
    milog_warnings: List[str] = [] # #377 §2 Abs.2 MiLoG (leer wenn Flag aus / nichts überschritten)
    # „Gleichmäßig“ mit < 5 Arbeitstagen: heute gültiges Soll liegt über dem Vertrag (None = kein Fall)
    even_schedule_warning: Optional[str] = None
    # R2-D-01: Jahresanspruch unter dem gesetzlichen Mindesturlaub (laufendes und
    # nächstes Jahr, ohne abgeschlossene Jahre) — ``statutory_vacation_warnings``.
    vacation_minimum_warnings: List[StatutoryVacationWarning] = []


class WeeklyHoursChangeInPeriod(BaseModel):
    """#415: eine Vertragsänderung, die INNERHALB des Berichtszeitraums wirksam
    wird. Änderungen davor stecken bereits im Startwert.

    #431: die Zeile trägt den vollständigen Snapshot. Für Mitarbeitende mit
    individuellem Tagesplan ist `weekly_hours` nur die Summe der Tageswerte und
    steuert kein einziges Tagessoll — ohne `day_hours` könnte die Oberfläche
    dieselbe nichtssagende Zahl zeigen wie vor #431, und eine Umverteilung bei
    gleicher Wochensumme sähe aus wie „keine Änderung".

    `work_days_per_week` ist Teil des Snapshots: eine Änderung von 40 h/5 Tage
    auf 40 h/4 Tage verschiebt das Tagessoll und erzeugt genau deshalb ein
    eigenes Segment. Gerendert wird der Wert nur, wenn er sich gegenüber dem
    vorhergehenden Segment ändert — siehe `work_days_changed`.
    """
    effective_from: date
    weekly_hours: float
    use_daily_schedule: bool = False
    # Immer fünf Einträge, Index 0 = Montag; `None` = kein geplanter Arbeitstag.
    # Im gleichmäßigen Modus durchgehend `None` (dort sind die Tageswerte inert).
    day_hours: List[Optional[float]] = Field(default_factory=lambda: [None] * 5)
    work_days_per_week: Optional[int] = None
    # Abschluss-Review #431, Fund 1: ändert diese Zeile die ARBEITSTAGE
    # gegenüber dem unmittelbar davor gültigen Zustand? Der Befund kommt vom
    # Server, weil die Antwort nur die Änderungen trägt (`segments[1:]`) — das
    # Basissegment davor sieht der Bildschirm nie und könnte die Frage für die
    # ERSTE Änderung eines Zeitraums gar nicht beantworten. Genau die Frage
    # entscheidet in beiden Zwillingen über den Zusatz „auf 4 Arbeitstage";
    # ein serverseitig berechnetes Ja/Nein kann zwischen Datei und Bildschirm
    # nicht auseinanderlaufen. Default `False` = nichts behaupten.
    work_days_changed: bool = False
    # Spec 15.2: Blöcke des Segments (kanonische JSON-Woche, locker) und ob sie
    # sich gegenüber dem vorhergehenden Segment ändern — vom Server, aus
    # derselben Regel wie der Datei-Export (`calculation_service.blocks_changed`).
    blocks: Optional[Any] = None
    blocks_changed: bool = False
    # #613: Wechsel alle N Wochen (``{"anchor", "weeks": [{"hours", "blocks"}]}``) oder
    # None. Dann sind ``weekly_hours``/``day_hours`` das Mittel; der Satz entsteht im
    # Frontend wortgleich zu ``export_service.format_rotation``.
    rotation: Optional[Any] = None

    @classmethod
    def base_rotation(cls, segments) -> Optional["WeeklyHoursChangeInPeriod"]:
        """#613: das ERSTE Segment, wenn es ein Wechsel ist — sonst None."""
        if segments and getattr(segments[0], "rotation", None) is not None:
            return cls.from_segment(segments[0])
        return None

    @classmethod
    def from_segment(cls, segment, previous=None) -> "WeeklyHoursChangeInPeriod":
        """DIE eine Übersetzung eines `calculation_service.ScheduleSegment` in die
        API-Form — genutzt vom Monats- UND vom Wochenbericht. Zwei getrennte
        Umwandlungen wären zwei Stellen, die auseinanderlaufen können.

        `previous` ist das unmittelbar davor gültige Segment (`None` = keins);
        daraus entsteht `work_days_changed`, über dieselbe Regel, die auch der
        Datei-Export benutzt (`calculation_service.work_days_changed`).

        `float`-Cast wie überall bei Response-Schemas (CLAUDE.md: `float` statt
        `Decimal`)."""
        # Lokaler Import: die Schema-Schicht soll den Service nicht schon beim
        # Modul-Laden ziehen (die Router importieren beide, aber in eigener
        # Reihenfolge) — die Regel selbst darf trotzdem nur EINMAL existieren.
        from app.services.calculation_service import blocks_changed, work_days_changed
        from app.services.work_blocks_service import rotation_to_json, week_blocks_to_json
        return cls(
            effective_from=segment.start,
            weekly_hours=float(segment.weekly_hours),
            use_daily_schedule=bool(segment.use_daily_schedule),
            day_hours=[None if h is None else float(h) for h in segment.day_hours],
            work_days_per_week=segment.work_days_per_week,
            work_days_changed=work_days_changed(previous, segment),
            blocks=week_blocks_to_json(getattr(segment, "blocks", None), getattr(segment, "block_pauses", None)),
            blocks_changed=blocks_changed(previous, segment),
            rotation=rotation_to_json(getattr(segment, "rotation", None)),
        )


class EmployeeMonthlyReport(BaseModel):
    """Monthly report for a single employee."""
    user_id: str
    first_name: str
    last_name: str
    weekly_hours: float
    target_hours: float
    actual_hours: float
    balance: float
    overtime_cumulative: float
    # #402: projizierter Überstundensaldo am 31.12. = overtime_cumulative − bereits
    # feststehender künftiger Freizeitausgleich. None, wenn kein künftiger
    # Freizeitausgleich existiert (Admin-Spalte zeigt dann „—").
    future_comp_hours: float = 0.0
    projected_year_end_overtime: Optional[float] = None
    paid_out_hours: float = 0.0  # ausgezahlte Stunden des Monats (in overtime_cumulative abgezogen)
    vacation_used_hours: float
    vacation_used_days: float   # Tagesprinzip: Stunden ÷ Tagessoll (für die Anzeige)
    sick_hours: float
    sick_days: float            # 0 ohne include_health_data (DSGVO Art. 9)
    exempt_from_arbzg: bool = False  # #159: leitende Angestellte (§18) — Filter im Dashboard-Schnitt
    track_hours: bool = True    # Finding 14: #191-untracked MA aus "Ø Saldo" ausschließbar
    # #415: Stundenänderungen INNERHALB des Berichtsmonats. `weekly_hours` oben ist
    # der zum Monatsbeginn gültige Wert; ohne diese Liste zeigt die UI eine
    # Wochenstundenzahl, die für den halben Monat nicht galt.
    weekly_hours_changes: List["WeeklyHoursChangeInPeriod"] = []
    # #613: gilt zu Beginn des Zeitraums ein Wechsel, steht er hier (Form wie
    # ``WeeklyHoursChangeInPeriod`` mit ``rotation``) — ``weekly_hours`` ist dann
    # das Mittel. Der Bildschirm setzt den Satz wie ``format_weekly_hours_history``
    # davor (``formatWeeklyHoursChanges``).
    weekly_hours_rotation: Optional["WeeklyHoursChangeInPeriod"] = None


class PublicHolidayResponse(BaseModel):
    """Public holiday response."""
    model_config = ConfigDict(from_attributes=True)

    date: date
    name: str
    year: int


class MissingBookingEntry(BaseModel):
    """A single missing or incomplete booking."""
    date: date
    type: str  # "open" (end_time NULL) or "missing" (no entry on workday)
    start_time: Optional[str] = None  # For open entries

class MissingBookings(BaseModel):
    """Missing bookings for a single user."""
    user_id: str
    first_name: str
    last_name: str
    entries: List[MissingBookingEntry]

class EmployeeYearlyAbsences(BaseModel):
    """Yearly absence summary for a single employee."""
    user_id: str
    first_name: str
    last_name: str
    vacation_days: float
    remaining_vacation_days: float
    # #627: vor dem Start von PraxisZeit genommen — nicht in vacation_days, aber im Rest
    taken_before_days: float = 0.0
    sick_days: float
    training_days: float
    overtime_comp_days: float = 0.0
    other_days: float
    paid_leave_days: float = 0.0
    overtime_year: float
    total_days: float
    # #501: Banner „Jahresend-Warnung: Offene Urlaubstage" im Admin-Dashboard —
    # dieselbe Regel wie VacationAccount.has_carryover_warning
    # (calculation_service.has_year_end_vacation_warning).
    has_year_end_warning: bool = False
    # Gesamtreview 1.20 B5: bis wann der Rest genommen sein soll — Frist der Person
    # oder der Praxis, None = keine Frist (calculation_service.vacation_carryover_deadline,
    # dieselbe Regel wie VacationAccount.carryover_deadline, #627).
    carryover_deadline: Optional[date] = None
    # Zählt die Person an irgendeinem Tag des Jahres Stunden
    # (calculation_service.tracks_hours_in_range)? False → Überstunden „—" statt „+0:00".
    track_hours: bool = True
