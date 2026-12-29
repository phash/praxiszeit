"""Ultrareview 1.20 (Fund 3): die Urlaubsbudget-Vorprüfung mit Zeitraum lebt an
EINER Stelle (``admin_helpers.ensure_vacation_budget``) — vorher viermal
ausgeschrieben (Direktbuchung, Antrag anlegen, Antrag bearbeiten,
Antrags-Genehmigung), mit Drift-Risiko bei jeder Regeländerung. Seit #627 nutzt auch
der Änderungsantrag sie (``ensure_vacation_costs``), und die Meldung nennt die Tage."""
import inspect
from datetime import date
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.routers import absences, admin_change_requests, admin_helpers, admin_vacations, vacation_requests
from app.services import calculation_service


def _fake(monkeypatch, costs, shortfall, seen=None):
    seen = {} if seen is None else seen

    def _costs(db, user, dates, half_day, wh_changes=None, year_cache=None):
        seen["cost"] = (dates, half_day, wh_changes, year_cache)
        return costs

    def _short(db, user, cost_by_year, wh_changes=None):
        seen["short"] = (cost_by_year, wh_changes)
        return shortfall

    monkeypatch.setattr(calculation_service, "vacation_day_costs", _costs)
    monkeypatch.setattr(calculation_service, "vacation_budget_shortfall", _short)
    return seen


def test_message_names_the_days_of_the_short_year(monkeypatch):
    _fake(monkeypatch, {date(2026, 12, 30): Decimal("1"), date(2026, 12, 31): Decimal("0.5"),
                        date(2027, 1, 4): Decimal("1")}, (2026, 1.0))
    with pytest.raises(HTTPException) as exc:
        admin_helpers.ensure_vacation_budget(None, None, [], False)
    assert (exc.value.status_code, exc.value.detail) == (
        400, "Nicht genügend Urlaubstage für 2026 (1.0 Tage verfügbar), benötigt 1.5: 30.12., 31.12.")


def test_message_shortens_a_long_list():
    costs = {date(2026, 3, d): Decimal("1") for d in range(2, 15)}
    detail = admin_helpers.vacation_budget_detail(2026, 2.0, costs)
    assert detail.endswith("benötigt 13.0: 02.03., 03.03., 04.03., 05.03., 06.03., 07.03., 08.03., 09.03., "
                           "10.03., 11.03. und 3 weitere")


def test_no_shortfall_passes_and_forwards_the_arguments(monkeypatch):
    seen = _fake(monkeypatch, {date(2026, 3, 2): Decimal("0.5")}, None)
    cache: dict = {}
    admin_helpers.ensure_vacation_budget(None, None, ["d"], True, wh_changes=["w"],
                                         year_cache=cache)
    assert seen == {"cost": (["d"], True, ["w"], cache),
                    "short": ({2026: Decimal("0.5")}, ["w"])}


def test_freed_days_lower_the_cost_of_their_year(monkeypatch):
    seen = _fake(monkeypatch, {}, None)
    admin_helpers.ensure_vacation_costs(None, None, {date(2027, 1, 5): Decimal("1")},
                                        freed_by_year={2026: Decimal("1")})
    assert seen["short"][0] == {2027: Decimal("1"), 2026: Decimal("-1")}


@pytest.mark.parametrize("module", [absences, admin_change_requests, admin_vacations, vacation_requests])
def test_routers_use_the_shared_helper(module):
    src = inspect.getsource(module)
    assert "ensure_vacation_budget(" in src or "ensure_vacation_costs(" in src
    assert "Nicht genügend Urlaubstage" not in src
    assert "vacation_budget_shortfall" not in src
