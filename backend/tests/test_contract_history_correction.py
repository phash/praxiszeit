"""Teil A, Task 6: eine Änderung auf dem Datum der FRÜHESTEN Verlaufszeile
ersetzt diese an Ort und Stelle (id und effective_from bleiben); auf späteren
Zeilen bleibt „existiert bereits", außer mit ``replace_change_id`` (#629)."""
from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from app.models import WorkingHoursChange
from app.services import calculation_service as cs
from app.services import reclamp_audit
from tests.wh_change_helpers import (
    contract_client_fixture, changes_url as url, rows_of, add_row, explicit_contract, reclamp_logs,
)

client = pytest.fixture(name="client")(contract_client_fixture)

BASE = date(2020, 1, 1)
LATER = date(2026, 11, 1)


def _history(db, user):
    base = add_row(db, user, BASE, weekly_hours=40, **explicit_contract(vacation_days=Decimal("24")))
    later = add_row(db, user, LATER, weekly_hours=40, **explicit_contract(vacation_days=Decimal("30")))
    return base.id, later.id


def body(eff: str, **extra) -> dict:
    return {"effective_from": eff, "weekly_hours": 40, "work_days_per_week": 5, **extra}


def test_change_at_earliest_row_date_replaces_it(db, test_user, client):
    baseline_id, _ = _history(db, test_user)
    r = client.post(url(test_user), json=body("2020-01-01", vacation_days=28, note="Korrektur"))
    assert r.status_code == 201, r.text
    rows = rows_of(db, test_user)
    assert len(rows) == 2
    assert float(rows[0].vacation_days) == 28.0 and rows[0].id == baseline_id
    assert rows[0].effective_from == BASE and rows[0].note == "Korrektur"
    assert cs.vacation_entitlement_days(db, test_user, 2025) == Decimal("28.0")


def test_same_date_on_later_row_still_400(db, test_user, client):
    _history(db, test_user)
    r = client.post(url(test_user), json=body("2026-11-01", vacation_days=28))
    assert r.status_code == 400
    assert "Eine Stundenänderung für den 01.11.2026 existiert bereits" in r.text
    assert len(rows_of(db, test_user)) == 2


def test_second_row_on_an_existing_date_is_rejected_so_no_tie_exists(db, test_user, client):
    """F135 (3): das Auflösen nach „letzte Zeile gewinnt" setzt voraus, dass es nie
    zwei Zeilen mit gleichem Wirkungsdatum gibt — der Schreibweg lehnt die zweite ab
    (die früheste Zeile wird ersetzt, s. o.) und lässt genau eine Zeile stehen."""
    _history(db, test_user)
    before = [(r.id, r.effective_from, float(r.vacation_days)) for r in rows_of(db, test_user)]
    r = client.post(url(test_user), json=body("2026-11-01", vacation_days=27))
    assert r.status_code == 400, r.text
    assert "existiert bereits" in r.text
    assert [(x.id, x.effective_from, float(x.vacation_days)) for x in rows_of(db, test_user)] == before
    assert sum(1 for x in rows_of(db, test_user) if x.effective_from == date(2026, 11, 1)) == 1


def test_preview_at_earliest_row_has_no_blocked_reason(db, test_user, client):
    _history(db, test_user)
    r = client.post(url(test_user) + "/preview", json=body("2020-01-01", vacation_days=28))
    assert r.status_code == 200, r.text
    assert r.json()["blocked_reason"] is None
    later = client.post(url(test_user) + "/preview", json=body("2026-11-01", vacation_days=28))
    assert "existiert bereits" in later.json()["blocked_reason"]
    assert len(rows_of(db, test_user)) == 2          # Vorschau schreibt nie
    assert float(rows_of(db, test_user)[0].vacation_days) == 24.0


def test_correction_writes_summary_row_and_requires_reason_when_shortening(db, test_user, client):
    _history(db, test_user)
    no_reason = client.post(url(test_user), json=body("2020-01-01", vacation_days=20))
    assert no_reason.status_code == 400, no_reason.text
    ok = client.post(url(test_user), json=body(
        "2020-01-01", vacation_days=20, retroactive_reason_type="erfassungsfehler",
        retroactive_reason_text="Anspruch falsch erfasst", wage_risk_confirmed=True))
    assert ok.status_code == 201, ok.text
    assert "Urlaubsanspruch 2020 24 → 20 Tage" in no_reason.json()["detail"]
    parsed = reclamp_audit.parse_summary_note(reclamp_logs(db, test_user, summary=True)[-1].new_note)
    assert parsed.effective_from == BASE and parsed.shortening and parsed.reason_type == "erfassungsfehler"


# ---- #629: eine spätere Verlaufszeile gezielt korrigieren ---------------------------


def test_replace_change_id_corrects_a_later_row_in_place(db, test_user, client):
    """Kundenfall #629: 4 → 5 Arbeitstage mit unverändertem Urlaubsanspruch. Vorschau
    und Speichern ersetzen genau diese Zeile; Notiz und Protokoll zeigen den alten Stand."""
    add_row(db, test_user, BASE, weekly_hours=30, **explicit_contract(vacation_days=Decimal("24")))
    later = add_row(db, test_user, LATER, weekly_hours=30, **explicit_contract(vacation_days=Decimal("24")))
    later_id = later.id
    assert cs.vacation_entitlement_days(db, test_user, 2026) == Decimal("24.0")
    payload = body("2026-11-01", weekly_hours=30, vacation_days=30, replace_change_id=str(later_id))
    seen = client.post(url(test_user) + "/preview", json=payload).json()
    assert seen["blocked_reason"] is None
    assert {(e["year"], e["before"], e["after"]) for e in seen["vacation_entitlement"]} >= {(2026, 24.0, 25.0)}
    r = client.post(url(test_user), json=payload)
    assert r.status_code == 201, r.text
    rows = rows_of(db, test_user)
    assert [(x.effective_from, float(x.vacation_days)) for x in rows] == [(BASE, 24.0), (LATER, 30.0)]
    assert rows[1].id == later_id
    assert cs.vacation_entitlement_days(db, test_user, 2026) == Decimal("25.0")
    assert cs.vacation_entitlement_days(db, test_user, 2027) == Decimal("30.0")
    log = reclamp_logs(db, test_user, summary=True)[-1]
    assert reclamp_audit.REPLACED_LATER_MARK in log.new_note
    assert "Ersetzte Verlaufszeile ab 01.11.2026" in log.old_note


def test_replace_change_id_must_match_the_row_on_that_date(db, test_user, client):
    """Zeile gelöscht, anderes Datum oder fremde ID → 409, nie eine neue Zeile."""
    base_id, later_id = _history(db, test_user)
    cases = [("2026-11-01", base_id), ("2026-12-01", later_id), ("2026-11-01", uuid4())]
    for eff, row_id in cases:
        payload = body(eff, vacation_days=28, replace_change_id=str(row_id))
        r = client.post(url(test_user), json=payload)
        assert r.status_code == 409, (eff, r.text)
        assert "neu öffnen" in client.post(url(test_user) + "/preview", json=payload).json()["blocked_reason"]
    assert [float(x.vacation_days) for x in rows_of(db, test_user)] == [24.0, 30.0]


def test_replace_change_id_keeps_the_shortening_protection(db, test_user, client):
    """Weniger Urlaub rückwirkend bleibt auch an der späteren Zeile begründungspflichtig."""
    _, later_id = _history(db, test_user)
    r = client.post(url(test_user), json=body("2026-11-01", vacation_days=20, replace_change_id=str(later_id)))
    assert r.status_code == 400, r.text
    assert [float(x.vacation_days) for x in rows_of(db, test_user)] == [24.0, 30.0]


def test_stale_dialog_cannot_undo_a_correction_made_meanwhile(db, test_user, client):
    """Zwei offene Dialoge: der zweite trägt noch den alten Stand der Zeile → 409."""
    _, later_id = _history(db, test_user)
    revision = next(x["revision"] for x in client.get(url(test_user)).json() if x["id"] == str(later_id))
    first = body("2026-11-01", vacation_days=31, replace_change_id=str(later_id), replace_revision=revision)
    assert client.post(url(test_user), json=first).status_code == 201
    stale = body("2026-11-01", vacation_days=32, replace_change_id=str(later_id), replace_revision=revision)
    r = client.post(url(test_user), json=stale)
    assert r.status_code == 409, r.text
    assert "inzwischen geändert" in client.post(url(test_user) + "/preview", json=stale).json()["blocked_reason"]
    assert float(rows_of(db, test_user)[1].vacation_days) == 31.0
