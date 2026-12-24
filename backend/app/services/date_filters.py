"""
F-033: Sargable date-range filters for hot reporting queries.

``WHERE extract('year', date) = 2026`` is not sargable — Postgres must run a
function on every row before comparing, so it cannot use a plain B-tree
index on the date column. Rewriting to ``WHERE date >= '2026-01-01' AND
date < '2027-01-01'`` is mechanically equivalent and fully index-friendly.

This module provides helpers that return a single SQLAlchemy ``and_()``
clause so the call-site rewrite is a one-line change:

    # Before:
    query.filter(
        extract("year", TimeEntry.date) == year,
        extract("month", TimeEntry.date) == month,
    )

    # After:
    query.filter(date_in_month(TimeEntry.date, year, month))
"""

from calendar import monthrange
from datetime import date
from sqlalchemy import and_


def date_in_year(column, year: int):
    """Range filter ``column IN year`` as a sargable BETWEEN-style expression."""
    return and_(
        column >= date(year, 1, 1),
        column < date(year + 1, 1, 1),
    )


def date_in_month(column, year: int, month: int):
    """Range filter ``column IN year-month`` as a sargable expression."""
    start = date(year, month, 1)
    if month == 12:
        end = date(year + 1, 1, 1)
    else:
        end = date(year, month + 1, 1)
    return and_(column >= start, column < end)


def date_in_range(column, start: date, end: date):
    """Inclusive range filter ``start <= column <= end`` (sargable).

    Used by the #329 weekly admin view, whose range can cross a month/year
    boundary and therefore cannot use ``date_in_month``.
    """
    return and_(column >= start, column <= end)


def parse_year_month(month: str) -> tuple:
    """Parse a ``"YYYY-MM"`` string → ``(year, month)``.

    Raises ``ValueError`` on a malformed string **or an out-of-range month**
    (1–12). Callers wrap this in their existing ``except ValueError → HTTP 400``
    so a syntactically valid but out-of-range value like ``"2026-13"``/``"2026-00"``
    returns 400 instead of leaking an HTTP 500 from a later ``monthrange()`` /
    ``date()`` call (which raise outside the original parse guard).
    """
    from app.core.input_guard import DATE_MAX, DATE_MIN

    year, month_num = map(int, month.split('-'))
    if not (1 <= month_num <= 12):
        raise ValueError(f"month out of range: {month_num}")
    # Audit 2026-12 (R1-E2-03): ``9999-12`` baute später ``date(10000, 1, 1)``
    # (ValueError ausserhalb des Parse-Guards → 500). Gleiche Grenze wie
    # ``app.core.input_guard``.
    if not (DATE_MIN.year <= year <= DATE_MAX.year):
        raise ValueError(f"year out of range: {year}")
    return year, month_num


def date_in_year_up_to_month(column, year: int, month: int):
    """
    Range filter ``column IN year AND month <= :month`` as a sargable
    expression. Used by year-to-date export queries.
    """
    _, last_day = monthrange(year, month)
    return and_(
        column >= date(year, 1, 1),
        column <= date(year, month, last_day),
    )
