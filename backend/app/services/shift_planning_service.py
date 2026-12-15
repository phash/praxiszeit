"""Service helpers for Schichtplanung (#305).

Pure-ish helpers kept out of the router: the soft under-staffing validation and
the "my shifts today" resolution (union of the user's assignments across all
*active* plans for today's weekday in Europe/Berlin).

Reminder: this feature is a planning artefact only — nothing here touches the
ArbZG / Soll-Ist calculation model.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import List, Optional

from sqlalchemy import Integer, and_, literal, or_
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.sql.expression import FunctionElement
from sqlalchemy.types import Date

from app.models.shift_planning import (
    ShiftPlan,
    ShiftSlot,
    ShiftAssignment,
    Workstation,
    Location,
    WorkstationQualification,
)
from app.services.timezone_service import today_local
from app.services import settings_service

# #371: configurable planning weekdays (0=Mo … 6=So). Default Mo–Fr.
WEEKDAYS_SETTING_KEY = "shift_planning_weekdays"
DEFAULT_WEEKDAYS = [0, 1, 2, 3, 4]


def parse_weekdays(raw) -> List[int]:
    """Parse a CSV weekday string ("0,2,4") into a sorted, deduped list of
    ints in 0..6. Returns ``DEFAULT_WEEKDAYS`` on empty/garbage input so a
    broken setting never leaves the planner with zero days."""
    if not raw:
        return list(DEFAULT_WEEKDAYS)
    days = set()
    for part in str(raw).split(","):
        part = part.strip()
        if not part:
            continue
        try:
            n = int(part)
        except ValueError:
            return list(DEFAULT_WEEKDAYS)
        if not 0 <= n <= 6:
            return list(DEFAULT_WEEKDAYS)
        days.add(n)
    if not days:
        return list(DEFAULT_WEEKDAYS)
    return sorted(days)


def get_planning_weekdays(db: Session, tenant_id) -> List[int]:
    """Configured planning weekdays for the tenant (0=Mo … 6=So), Default Mo–Fr."""
    raw = settings_service.get_setting(db, WEEKDAYS_SETTING_KEY, tenant_id=tenant_id, default=None)
    return parse_weekdays(raw)


def is_weekday_enabled(db: Session, tenant_id, weekday: int) -> bool:
    """True if ``weekday`` is an enabled planning day for the tenant."""
    return weekday in get_planning_weekdays(db, tenant_id)


# #607: Pläne im Wechsel. Ein Plan mit ``rotation_weeks = N`` gilt nur in jeder
# N-ten Woche, gezählt ab dem Montag ``rotation_anchor_date``; ``rotation_position``
# (0 … N−1) ist seine Woche im Zyklus. NULL = jede Woche (Bestand). Grenzen wie
# die CHECK-Regeln von Migration 079.
ROTATION_MIN_WEEKS = 2
ROTATION_MAX_WEEKS = 12


def week_monday(d: date) -> date:
    """Montag der Woche von ``d`` (Stichtage werden darauf normiert)."""
    return d - timedelta(days=d.weekday())


def rotation_week_of(anchor: date, n: int, d: date) -> int:
    """Position (0 … n−1) der Woche von ``d`` im Zyklus ab ``anchor``.

    Python-Ganzzahldivision rundet ab und ``%`` ist nie negativ — Tage VOR dem
    Stichtag laufen damit lückenlos rückwärts weiter (eine Woche davor = n−1).
    ``plan_active_filter`` rechnet in SQL exakt dasselbe nach.
    """
    return ((d - anchor).days // 7) % n


def is_in_rotation_week(plan, d: date) -> bool:
    """#607: True, wenn der Plan keinen Rhythmus hat oder ``d`` in seiner Woche liegt."""
    n = getattr(plan, "rotation_weeks", None)
    if n is None:
        return True
    anchor, k = plan.rotation_anchor_date, plan.rotation_position
    if anchor is None or k is None:  # verhindert die CHECK-Regel; SQL liefert hier ebenfalls False
        return False
    return rotation_week_of(anchor, n, d) == k


def is_plan_in_force_on(plan, d) -> bool:
    """#305 M2: der Plan ist an ``d`` eingeschaltet — manuell ``is_active`` ODER
    sein optionales Datumsfenster deckt ``d`` ab (NULL = offene Grenze; das
    Fenster zählt nur, wenn mind. eine Grenze gesetzt ist). Ohne Rhythmus (#607);
    "gilt an d" ist ``is_plan_active_on``."""
    if plan.is_active:
        return True
    frm, until = plan.active_from_date, plan.active_until_date
    if frm is None and until is None:
        return False
    return (frm is None or frm <= d) and (until is None or until >= d)


def is_plan_active_on(plan, d) -> bool:
    """Gilt der Plan am Tag ``d``? Eingeschaltet (``is_plan_in_force_on``) UND —
    bei einem Plan im Wechsel (#607) — ``d`` liegt in seiner Woche.

    EINZIGE Python-Quelle der Regel; ``plan_active_filter`` ist ihr SQL-Zwilling
    (Paritätstests ``test_shift_rotation.py`` und ``test_shift_rotation_pg.py``).
    """
    return is_plan_in_force_on(plan, d) and is_in_rotation_week(plan, d)


def rotation_next_weeks(plan, d: date, count: int = 3) -> List[date]:
    """Die nächsten ``count`` Wechselwochen (Montage) des Plans ab der Woche von
    ``d`` (einschließlich). Reiner Rhythmus — Datumsfenster/Aktivierung stehen
    daneben. Leer ohne Rhythmus."""
    n = getattr(plan, "rotation_weeks", None)
    if n is None or plan.rotation_anchor_date is None or plan.rotation_position is None:
        return []
    monday = week_monday(d)
    offset = (plan.rotation_position - rotation_week_of(plan.rotation_anchor_date, n, monday)) % n
    first = monday + timedelta(weeks=offset)
    return [first + timedelta(weeks=n * i) for i in range(count)]


def rotation_label(plan, d: date) -> Optional[str]:
    """Vermerk für Editor, Mitarbeiteransicht und PDF-Aushang (#607), z. B.
    „Im Wechsel: Woche 1 von 2 (Wochen ab 14.12.2026, 28.12.2026, 11.01.2027)“.
    Wortgleich mit ``frontend/src/utils/shiftRotation.ts::rotationLabel``."""
    n = getattr(plan, "rotation_weeks", None)
    if n is None or plan.rotation_position is None:
        return None
    weeks = ", ".join(m.strftime("%d.%m.%Y") for m in rotation_next_weeks(plan, d))
    return f"Im Wechsel: Woche {plan.rotation_position + 1} von {n} (Wochen ab {weeks})"


def is_plan_visible_to(plan, d, is_admin: bool) -> bool:
    """#443: Darf dieser Nutzer den Plan sehen?

    Admins sehen jeden Plan ihres Mandanten. Für alle anderen gilt: der Plan ist
    an ``d`` aktiv ODER er wurde ausdrücklich für Mitarbeitende freigegeben.

    Diese Funktion ist die EINZIGE Quelle der Regel. ``list_plans`` und
    ``get_plan`` hatten bis #443 je eine eigene Inline-Kopie — genau das Muster,
    das im Projekt schon mehrfach auseinandergelaufen ist (CR-Genehmigung,
    Feiertags-Guard). Eine neue Lesefläche ruft diesen Helfer, sie baut die
    Bedingung nicht nach.
    """
    if is_admin:
        return True
    # #607: ein eingeschalteter Plan im Wechsel bleibt auch in seiner freien
    # Woche sichtbar — die zweite MFA soll ihren Plan (und ihre nächste Woche)
    # sehen, nicht nur in der Woche, in der er gilt.
    return is_plan_in_force_on(plan, d) or bool(plan.visible_to_employees)


class _rotation_week_sql(FunctionElement):
    """SQL-Zwilling von ``rotation_week_of(anchor, n, d)`` (#607).

    Tage zwischen ``d`` und Stichtag dialektgerecht (PostgreSQL ``date - date``,
    SQLite ``julianday``), danach nur Ganzzahl-Arithmetik. ``/`` und ``%``
    runden in beiden Datenbanken Richtung null — für Tage vor dem Stichtag ≠
    Python. Deshalb: Wochen = (Tage − ((Tage % 7) + 7) % 7) / 7 (exakt teilbar
    = Abrunden) und Position = ((Wochen % n) + n) % n (nie negativ).
    """

    type = Integer()
    name = "rotation_week"
    inherit_cache = True


def _rotation_week_text(compiler, days: str, n: str) -> str:
    # psycopg2/psycopg (pyformat) brauchen ein verdoppeltes Prozentzeichen für
    # den Modulo-Operator, SQLite (qmark) nicht.
    mod = "%%" if compiler.dialect.paramstyle in ("format", "pyformat") else "%"
    weeks = f"(({days}) - (((({days}) {mod} 7) + 7) {mod} 7)) / 7"
    return f"(((({weeks}) {mod} ({n})) + ({n})) {mod} ({n}))"


@compiles(_rotation_week_sql)
def _rotation_week_default(element, compiler, **kw):
    d, anchor, n = (compiler.process(c, **kw) for c in element.clauses)
    return _rotation_week_text(compiler, f"CAST({d} AS DATE) - {anchor}", n)


@compiles(_rotation_week_sql, "sqlite")
def _rotation_week_sqlite(element, compiler, **kw):
    d, anchor, n = (compiler.process(c, **kw) for c in element.clauses)
    return _rotation_week_text(compiler, f"CAST(julianday({d}) - julianday({anchor}) AS INTEGER)", n)


def plan_in_force_filter(d):
    """SQL-Zwilling von ``is_plan_in_force_on`` (ohne Rhythmus)."""
    has_window = or_(ShiftPlan.active_from_date.isnot(None), ShiftPlan.active_until_date.isnot(None))
    in_window = and_(
        or_(ShiftPlan.active_from_date.is_(None), ShiftPlan.active_from_date <= d),
        or_(ShiftPlan.active_until_date.is_(None), ShiftPlan.active_until_date >= d),
    )
    return or_(ShiftPlan.is_active.is_(True), and_(has_window, in_window))


def plan_active_filter(d):
    """SQLAlchemy filter expression equivalent to ``is_plan_active_on`` for date ``d``
    (inkl. Rhythmus #607 — gleiches Ergebnis auf SQLite und PostgreSQL, auch vor
    dem Stichtag)."""
    in_rotation = or_(
        ShiftPlan.rotation_weeks.is_(None),
        _rotation_week_sql(
            literal(d, Date()), ShiftPlan.rotation_anchor_date, ShiftPlan.rotation_weeks
        ) == ShiftPlan.rotation_position,
    )
    return and_(plan_in_force_filter(d), in_rotation)


def qualified_user_ids(db: Session, tenant_id, workstation_id) -> set:
    """Set of user-ids (as str) trained/qualified for a workstation (#305 M2d)."""
    rows = (
        db.query(WorkstationQualification.user_id)
        .filter(
            WorkstationQualification.tenant_id == tenant_id,
            WorkstationQualification.workstation_id == workstation_id,
        )
        .all()
    )
    return {str(r[0]) for r in rows}


def is_understaffed(min_staff: int, assignment_count: int) -> bool:
    """A slot is under-staffed when it requires staff and has too few assigned.

    ``min_staff == 0`` means "no minimum" → never under-staffed. The flag is a
    soft warning; it never blocks saving or activating a plan.
    """
    return min_staff > 0 and assignment_count < min_staff


def _hhmm(t) -> str:
    """Format a ``datetime.time`` as ``HH:MM`` (no seconds)."""
    return t.strftime("%H:%M")


def get_my_today(db: Session, user) -> dict:
    """Return the logged-in user's shift assignments for *today*.

    Resolution: today's weekday (Europe/Berlin) × all **active** plans of the
    tenant × slots the user is assigned to. Multiple active plans are unioned.
    """
    today = today_local()
    weekday = today.weekday()
    tid = user.tenant_id

    # #371: a weekday switched off in the planner has no shifts — don't surface a
    # legacy assignment left over from when it was enabled.
    if not is_weekday_enabled(db, tid, weekday):
        return {"date": today.isoformat(), "weekday": weekday, "entries": []}

    rows = (
        db.query(
            ShiftPlan.id.label("plan_id"),
            ShiftPlan.name.label("plan_name"),
            ShiftSlot.start_time.label("start_time"),
            ShiftSlot.end_time.label("end_time"),
            ShiftSlot.note.label("note"),
            Workstation.name.label("workstation_name"),
            Location.name.label("location_name"),
        )
        .join(ShiftSlot, ShiftSlot.shift_plan_id == ShiftPlan.id)
        .join(ShiftAssignment, ShiftAssignment.shift_slot_id == ShiftSlot.id)
        .join(
            Workstation,
            # #461 K-5 (F-026): der Mandanten-Filter gehoert in die
            # Verbund-Bedingung, nicht nur in die WHERE-Klausel — die uebrigen
            # vier Tabellen dieser Abfrage tragen ihn laengst, und
            # ``my_qualifications`` im selben Feature ebenfalls. Vorbestehend
            # aus #305; RLS deckt es im normalen Anfragepfad ab, aber genau
            # dieses Muster ist im Projekt schon einmal auseinandergelaufen
            # (Fehler-Protokoll unter ``set_superadmin_context``).
            (ShiftSlot.workstation_id == Workstation.id) & (Workstation.tenant_id == tid),
        )
        .outerjoin(
            Location,
            (Workstation.location_id == Location.id) & (Location.tenant_id == tid),
        )
        .filter(
            ShiftPlan.tenant_id == tid,
            plan_active_filter(today),
            ShiftSlot.tenant_id == tid,
            ShiftSlot.weekday == weekday,
            ShiftAssignment.tenant_id == tid,
            ShiftAssignment.user_id == user.id,
        )
        .order_by(ShiftSlot.start_time, ShiftSlot.end_time)
        .all()
    )

    entries: List[dict] = [
        {
            "plan_id": str(r.plan_id),
            "plan_name": r.plan_name,
            "workstation_name": r.workstation_name,
            "location_name": r.location_name,
            "start_time": _hhmm(r.start_time),
            "end_time": _hhmm(r.end_time),
            # #453: Hinweis je Einteilung (#443, ShiftSlot.note) — leer ist
            # serverseitig NULL, kein leerer String (siehe WeekGrid/PDF).
            "note": r.note,
        }
        for r in rows
    ]

    return {
        "date": today.isoformat(),
        "weekday": weekday,
        "entries": entries,
    }
