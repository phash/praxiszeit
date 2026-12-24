"""Wechsel alle N Wochen — die EINE Wochenrechnung für Schichtpläne (#607) und
Vertrags-Snapshots (#613). Reine Funktionen ohne Datenbank.

Frontend-Zwilling: ``utils/shiftRotation.ts`` (``weekMonday``, ``rotationWeekOf``).
"""
from datetime import date, timedelta

# Grenzen wie die CHECK-Regeln von Migration 079 (Schichtpläne) und das Schema
# von ``working_hours_changes.rotation`` (Migration 080).
ROTATION_MIN_WEEKS = 2
ROTATION_MAX_WEEKS = 12


def week_monday(d: date) -> date:
    """Montag der Woche von ``d`` (Stichtage werden darauf normiert)."""
    return d - timedelta(days=d.weekday())


def rotation_week_of(anchor: date, n: int, d: date) -> int:
    """Position (0 … n−1) der Woche von ``d`` im Zyklus ab ``anchor``.

    Python-Ganzzahldivision rundet ab und ``%`` ist nie negativ — Tage VOR dem
    Stichtag laufen damit lückenlos rückwärts weiter (eine Woche davor = n−1).
    Nie gerade/ungerade Kalenderwoche: 2026 hat 53 ISO-Wochen.
    ``shift_planning_service.plan_active_filter`` rechnet in SQL exakt dasselbe nach.
    """
    return ((d - anchor).days // 7) % n
