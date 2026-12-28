"""Regeln für „Stunden auszahlen“: Obergrenze, Buchungstag, Hinweise.

Die Wirkung auf das Konto rechnet allein ``calculation_service`` (``payout_hours``).
"""
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import NamedTuple, Optional

from sqlalchemy.orm import Session

from app.core.hours_format import format_hours_hm
from app.models import OvertimePayout, User, YearCarryover
from app.models.overtime_payout import REASON_MINIJOB_EXCEEDANCE
from app.services import calculation_service

# § 8 Abs. 1b SGB IV: höchstens zwei Kalendermonate innerhalb eines Zeitjahres.
MAX_EXCEEDANCE_MONTHS = 2


class PayoutLimit(NamedTuple):
    month_surplus_minutes: int
    max_minutes: int


def _minutes(hours: Decimal) -> int:
    return max(0, int((Decimal(str(hours)) * 60).quantize(Decimal("1"), rounding=ROUND_HALF_UP)))


def booked_on_for(year: int, month: int, today: date) -> date:
    """Monatsende, im laufenden Monat der Vortag (immer ≤ Saldo-Stichtag #313).
    Am Monatsersten liegt er im Vormonat; der Monat der Zeile bleibt maßgeblich."""
    return min(calculation_service.month_end(year, month), today - timedelta(days=1))


def payout_limit(db: Session, user: User, year: int, month: int, today: date) -> PayoutLimit:
    """Höchstens auszahlbar: das Plus des Monats oder der Kontostand nach dem
    Monat (ohne die schon eingetragene Auszahlung), je nachdem, was größer ist.

    Das Monatsplus allein zählt auch bei negativem Konto: direkt bezahlte
    Mehrstunden werden nie auf das Konto eingestellt."""
    running = (year, month) == (today.year, today.month)
    cutoff: Optional[date] = calculation_service.get_soll_cutoff_date(db, user) if running else None
    surplus = calculation_service.get_monthly_balance(db, user, year, month, up_to_date=cutoff)
    account = calculation_service.get_overtime_account(db, user, year, month, cutoff_date=cutoff)
    account += calculation_service.payout_hours(db, user, year, month, cutoff)
    return PayoutLimit(_minutes(surplus), max(_minutes(surplus), _minutes(account)))


def next_carryover(db: Session, user: User, year: int) -> Optional[YearCarryover]:
    """Der erste Übertrag nach ``year``: ab dessen Januar beginnt das Konto neu, eine
    Auszahlung davor wirkt dort nicht mehr (gleich welcher Herkunft)."""
    return db.query(YearCarryover).filter(
        YearCarryover.tenant_id == user.tenant_id,  # F-026
        YearCarryover.user_id == user.id,
        YearCarryover.year > year,
    ).order_by(YearCarryover.year).first()


def manual_carryover_warning(db: Session, user: User, year: int) -> Optional[str]:
    """Wie ``stale_year_closing_warning``, für einen von Hand eingetragenen Übertrag
    (ohne Jahresabschluss gilt das Jahr nicht als abgeschlossen)."""
    carryover = next_carryover(db, user, year)
    if carryover is None or carryover.source != "manual":
        return None
    return (
        f"Für {carryover.year} ist ein Übertrag von Hand eingetragen. Das Überstundenkonto ab "
        f"{carryover.year} ändert sich erst, wenn Sie diesen Übertrag anpassen."
    )


def exceedance_warning(db: Session, user: User, year: int, month: int) -> Optional[str]:
    """Weicher Hinweis, wenn durch diesen Monat ein Zwölfmonatszeitraum mehr als
    zwei Überschreitungsmonate enthält (Zeitjahr rückwirkend vom jeweiligen Monat)."""
    marked = sorted(
        r.year * 12 + r.month
        for r in db.query(OvertimePayout).filter(
            OvertimePayout.tenant_id == user.tenant_id,  # F-026
            OvertimePayout.user_id == user.id,
            OvertimePayout.reason == REASON_MINIJOB_EXCEEDANCE,
        ).all()
    )
    this = year * 12 + month
    worst = max(
        (sum(1 for m in marked if end - 11 <= m <= end)
         for end in marked if this <= end <= this + 11),
        default=0,
    )
    if worst <= MAX_EXCEEDANCE_MONTHS:
        return None
    return (
        f"Damit sind {worst} Monate innerhalb von zwölf Monaten als Überschreitung der "
        f"Verdienstgrenze eingetragen. Zulässig sind höchstens {MAX_EXCEEDANCE_MONTHS} "
        "(§ 8 Abs. 1b SGB IV) – bitte mit der Lohnabrechnung klären."
    )


def negative_account_warning(db: Session, user: User, today: date) -> Optional[str]:
    cutoff = calculation_service.get_soll_cutoff_date(db, user)
    balance = calculation_service.get_overtime_account(db, user, today.year, today.month, cutoff_date=cutoff)
    if balance >= 0:
        return None
    return f"Das Überstundenkonto steht jetzt bei {format_hours_hm(balance)} h."
