"""Release-Review 1.29.0: ``GET /api/absences/?user_id=<unbekannt>`` (Verwaltung).

Die Route schrieb für jede gezielte Abfrage eine Protokollzeile mit ``user_id`` der
abgefragten Person. Gibt es die Person nicht (gelöscht, fremder Mandant, vertippt),
verletzte die Zeile auf PostgreSQL den Fremdschlüssel → HTTP 500 (E2E-Teardown nach
einem Purge). Jetzt 404 vor jedem Schreiben, kein Protokolleintrag.
"""
import uuid

from app.models import TimeEntryAuditLog
from tests.test_endpoints import test_app
from tests.wh_change_helpers import admin_client


def test_unknown_user_is_404_and_writes_no_audit_row(db, test_admin):
    c = admin_client(db, test_admin)
    try:
        before = db.query(TimeEntryAuditLog).count()
        r = c.get("/api/absences/", params={"user_id": str(uuid.uuid4())})
        assert r.status_code == 404, r.text
        db.expire_all()
        assert db.query(TimeEntryAuditLog).count() == before
    finally:
        test_app.dependency_overrides.clear()


def test_known_user_still_listed_and_logged(db, test_admin, test_user):
    c = admin_client(db, test_admin)
    try:
        r = c.get("/api/absences/", params={"user_id": str(test_user.id)})
        assert r.status_code == 200, r.text
        db.expire_all()
        assert db.query(TimeEntryAuditLog).filter(
            TimeEntryAuditLog.user_id == test_user.id,
            TimeEntryAuditLog.action == "absence_list_read").count() == 1
    finally:
        test_app.dependency_overrides.clear()
