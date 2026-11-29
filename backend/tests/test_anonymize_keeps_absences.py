"""Sicherheitsaudit 2026-11-28, B-2: die Einzel-Anonymisierung
(``POST .../users/{id}/anonymize``) loeschte bisher ALLE Abwesenheiten der
Person ("no statutory retention requirement").

Das widerspricht der Endloeschung (``purge_user`` haelt Abwesenheiten 730 Tage
fest, sie sind Teil der aufbewahrungspflichtigen Aufzeichnung) und dem
Mandantenpfad (``lifecycle_service.anonymize_tenant`` behaelt sie). Folge des
Loeschens: Soll/Ist/Saldo und Monatsjournal der Aufbewahrungsjahre stimmten
rueckwirkend nicht mehr — Urlaubs-/Kranktage fehlten, das Konto rutschte ins
Minus.

Richtig: die Zeilen bleiben mit Typ, Stunden und ``raw_hours`` stehen (``type``
treibt die Berechnung), nur der Freitext ``note`` und der eigene Grund
``reason_id`` (reines Label, kann Gesundheitsbezug tragen — "Reha", "Kur";
Art. 9) gehen. Ebenso das Label im Aenderungsantrag
(``change_requests.proposed_reason_id``).
"""
from datetime import date, time
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.middleware.auth import get_current_user, require_admin
from app.models import (
    Absence,
    AbsenceReason,
    ChangeRequest,
    ChangeRequestStatus,
    ChangeRequestType,
    TimeEntry,
    User,
    UserRole,
)
from app.models.absence import AbsenceType
from app.services import calculation_service
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app


@pytest.fixture
def admin_client(db, test_admin):
    def _override_db():
        yield db

    test_app.dependency_overrides[get_db] = _override_db
    test_app.dependency_overrides[get_current_user] = lambda: test_admin
    test_app.dependency_overrides[require_admin] = lambda: test_admin
    yield TestClient(test_app)
    test_app.dependency_overrides.clear()


def _user_with_history(db):
    """Ausgeschiedene Person (Legacy-Zweig ohne ``deactivated_at`` → keine
    14-Tage-Sperrfrist) mit einem Maerz 2026 aus Arbeit, Urlaub, Krank und
    einem eigenen Grund."""
    u = User(
        username="petra.schulz", email="petra.schulz@praxis.invalid",
        password_hash="x", first_name="Petra", last_name="Schulz",
        role=UserRole.EMPLOYEE, weekly_hours=40.0, vacation_days=30,
        work_days_per_week=5, is_active=False, tenant_id=DEFAULT_TENANT_ID,
        first_work_day=date(2025, 1, 1), last_work_day=date(2026, 3, 31),
    )
    db.add(u)
    db.flush()
    reason = AbsenceReason(
        tenant_id=DEFAULT_TENANT_ID, name="Reha-Massnahme",
        base_behavior="paid_free",
    )
    db.add(reason)
    db.flush()
    for d in (date(2026, 3, 2), date(2026, 3, 3)):
        db.add(TimeEntry(
            tenant_id=DEFAULT_TENANT_ID, user_id=u.id, date=d,
            start_time=time(8, 0), end_time=time(17, 0), break_minutes=60,
        ))
    db.add_all([
        Absence(tenant_id=DEFAULT_TENANT_ID, user_id=u.id, date=date(2026, 3, 4),
                type=AbsenceType.VACATION, hours=Decimal("8"),
                note="Urlaub mit Familie Weber"),
        Absence(tenant_id=DEFAULT_TENANT_ID, user_id=u.id, date=date(2026, 3, 5),
                type=AbsenceType.SICK, hours=Decimal("8"),
                note="Bandscheibe, Attest folgt"),
        Absence(tenant_id=DEFAULT_TENANT_ID, user_id=u.id, date=date(2026, 3, 6),
                type=AbsenceType.PAID_LEAVE, hours=Decimal("8"),
                reason_id=reason.id, raw_hours=Decimal("7.5")),
    ])
    db.add(ChangeRequest(
        tenant_id=DEFAULT_TENANT_ID, user_id=u.id,
        request_type=ChangeRequestType.CREATE, status=ChangeRequestStatus.APPROVED,
        entry_kind="absence", reason="Reha", proposed_date=date(2026, 3, 6),
        proposed_absence_type="paid_leave", proposed_reason_id=reason.id,
    ))
    db.commit()
    db.refresh(u)
    return u


def _figures(db, user):
    db.expire_all()
    user = db.get(User, user.id)
    return (
        calculation_service.get_overtime_account(db, user, 2026, 3),
        calculation_service.get_monthly_balance(db, user, 2026, 3),
        calculation_service.get_monthly_actual(db, user, 2026, 3),
        calculation_service.get_vacation_account(db, user, 2026)["used_days"],
    )


def test_anonymize_keeps_absences_and_balance(admin_client, db):
    u = _user_with_history(db)
    before = _figures(db, u)

    r = admin_client.post(f"/api/admin/users/{u.id}/anonymize")
    assert r.status_code == 200, r.text

    # Saldo, Ist und Urlaubsverbrauch der Aufbewahrungsjahre bleiben gleich.
    assert _figures(db, u) == before

    rows = (
        db.query(Absence)
        .filter(Absence.user_id == u.id, Absence.tenant_id == DEFAULT_TENANT_ID)
        .order_by(Absence.date)
        .all()
    )
    assert [(a.date, a.type) for a in rows] == [
        (date(2026, 3, 4), AbsenceType.VACATION),
        (date(2026, 3, 5), AbsenceType.SICK),
        (date(2026, 3, 6), AbsenceType.PAID_LEAVE),
    ]
    # Stunden und der festgeschriebene Buchungswert bleiben unangetastet …
    assert [a.hours for a in rows] == [Decimal("8")] * 3
    assert rows[2].raw_hours == Decimal("7.5")
    # … Freitext und eigener Grund (Label, Art. 9) sind weg.
    assert all(a.note is None for a in rows)
    assert all(a.reason_id is None for a in rows)


def test_anonymize_clears_reason_label_in_change_requests(admin_client, db):
    u = _user_with_history(db)
    assert admin_client.post(f"/api/admin/users/{u.id}/anonymize").status_code == 200
    db.expire_all()
    cr = db.query(ChangeRequest).filter(ChangeRequest.user_id == u.id).one()
    assert cr.proposed_reason_id is None
    assert cr.proposed_absence_type == "paid_leave"


def test_anonymize_leaves_other_users_absences_alone(admin_client, db, test_user):
    other = Absence(
        tenant_id=DEFAULT_TENANT_ID, user_id=test_user.id, date=date(2026, 3, 4),
        type=AbsenceType.SICK, hours=Decimal("8"), note="eigene Notiz",
    )
    db.add(other)
    db.commit()
    u = _user_with_history(db)

    assert admin_client.post(f"/api/admin/users/{u.id}/anonymize").status_code == 200

    db.expire_all()
    kept = db.get(Absence, other.id)
    assert kept is not None and kept.note == "eigene Notiz"


def test_reason_row_itself_survives(admin_client, db):
    """Der Grund ist mandantenweit (andere Beschaeftigte nutzen ihn) — nur die
    Verknuepfung der anonymisierten Person faellt."""
    u = _user_with_history(db)
    assert admin_client.post(f"/api/admin/users/{u.id}/anonymize").status_code == 200
    db.expire_all()
    assert db.query(AbsenceReason).filter(AbsenceReason.name == "Reha-Massnahme").count() == 1
