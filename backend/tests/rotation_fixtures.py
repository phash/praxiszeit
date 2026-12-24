"""Test-Helfer #613: Verlaufszeilen im Wechsel alle N Wochen."""
from datetime import date
from decimal import Decimal

from app.models import WorkingHoursChange
from app.services import work_blocks_service
from tests.conftest import DEFAULT_TENANT_ID

ANCHOR = date(2026, 12, 14)  # Montag, Woche 1


def rotation_json(weeks_hours, anchor=ANCHOR, weeks_blocks=None):
    """``weeks_hours`` = Liste von 5er-Listen (Mo–Fr); ``weeks_blocks`` optional je Woche."""
    weeks = []
    for i, hours in enumerate(weeks_hours):
        weeks.append({"hours": [float(h) for h in hours],
                      "blocks": weeks_blocks[i] if weeks_blocks else None})
    return {"anchor": anchor.isoformat(), "weeks": weeks}


def mean_columns(weeks_hours):
    n = len(weeks_hours)
    per_day = [round(sum(Decimal(str(w[i])) for w in weeks_hours) / n, 6) for i in range(5)]
    weekly = round(sum(sum(Decimal(str(h)) for h in w) for w in weeks_hours) / n, 6)
    days = max(1, int((Decimal(sum(sum(1 for h in w if h) for w in weeks_hours)) / n).quantize(Decimal("1"), "ROUND_HALF_UP")))
    return per_day, weekly, days


def rotation_row(db, user, effective_from, weeks_hours, anchor=ANCHOR, weeks_blocks=None, commit=True):
    per_day, weekly, days = mean_columns(weeks_hours)
    row = WorkingHoursChange(
        user_id=user.id, tenant_id=DEFAULT_TENANT_ID, effective_from=effective_from,
        weekly_hours=weekly, use_daily_schedule=True,
        hours_monday=per_day[0], hours_tuesday=per_day[1], hours_wednesday=per_day[2],
        hours_thursday=per_day[3], hours_friday=per_day[4], work_days_per_week=days,
        blocks=None, rotation=rotation_json(weeks_hours, anchor, weeks_blocks),
    )
    db.add(row)
    if commit:
        db.commit()
    return row
