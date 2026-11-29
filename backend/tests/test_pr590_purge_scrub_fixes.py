"""PR #590 Review-Runde (Sicherheitsaudit 2026-11-28, B-1/B-2) — Nachzuege an
Anonymisierung und Endloeschung:

* F01: Das Anonymisieren ersetzt den Benutzernamen in Vermerk-Notizen. Der
  Teil ``Kettenglieder <bereiche>`` darf dabei nie veraendert werden, und
  ersetzt wird nur der Name als ganzes Wort — sonst wird aus
  ``Kettenglieder 117-130`` ``Kettenglieder 1deleted_xxxxxxxx-130`` und die
  Pruefung meldet dauerhaft ``missing_links``.
* F07: ``purge_user`` liest ``is_active`` und die Fristen erst nach der Sperre
  auf der Zielzeile (#491 API-2).
* F08: ``delete_rows`` laedt die Zeilen der Person erst unter der Kettensperre,
  ein parallel entstandener Aufbewahrungs-Vermerk geht mit.
* F09: Ein Aufbewahrungs-Vermerk mit ungueltiger Pruefsumme wird nicht still
  mitgeloescht (Beweisstueck).
* F11: ``deletion-candidates`` fragt ``purge_blocker`` nur fuer Personen ab, die
  sonst loeschbar waeren.
* F13: Kuenftige Abwesenheiten verschieben die Frist nicht.
"""
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.middleware.auth import get_current_user, require_admin
from app.models import Absence, AbsenceType, TimeEntry, TimeEntryAuditLog, User, UserRole
from app.routers import admin_users
from app.services import audit_chain_service
from app.services.timezone_service import today_local
from tests.conftest import DEFAULT_TENANT_ID
from tests.test_endpoints import test_app
from tests.test_purge_admin_evidence import _intact, _person, _purge_by, _row


@pytest.fixture
def admin_client(db, test_admin):
    def _override_db():
        yield db
    test_app.dependency_overrides[get_db] = _override_db
    test_app.dependency_overrides[get_current_user] = lambda: test_admin
    test_app.dependency_overrides[require_admin] = lambda: test_admin
    yield TestClient(test_app)
    test_app.dependency_overrides.clear()


def _explained(db):
    db.expire_all()
    return {m.id: audit_chain_service.parse_marker_seqs(m.new_note)
            for m in db.query(TimeEntryAuditLog).filter(
                TimeEntryAuditLog.action == audit_chain_service.PURGE_ACTION)}


# ── F01 ──────────────────────────────────────────────────────────────────────

class TestF01VermerkBleibtLesbar:
    @pytest.mark.parametrize("username", ["1", "3", "e", "Kettenglieder", "-"])
    def test_anonymisierte_verwaltung_mit_kurzem_namen(self, admin_client, db, test_admin,
                                                       username):
        """Die Verwaltung mit kurzem/numerischem Namen hat C endgeloescht; ihre
        Vermerke nennen die Glieder 1-n. Anonymisieren laesst sie lesbar."""
        b = _person(db, username, role=UserRole.ADMIN, active=True)
        c = _person(db, "ehemals_f01")
        for _ in range(3):
            _row(db, c, changed_by=b.id)
        _purge_by(db, b, c)
        before = _explained(db)
        assert before and all(before.values())
        assert _intact(db)[0]

        b.is_active = False
        b.deactivated_at = datetime.now(timezone.utc) - timedelta(days=3000)
        db.commit()
        r = admin_client.post(f"/api/admin/users/{b.id}/anonymize")
        assert r.status_code == 200, r.text
        assert _explained(db) == before
        ok, result = _intact(db)
        assert ok, result
        assert result.get("missing_links", 0) == 0, result
        dsgvo = db.query(TimeEntryAuditLog).filter(
            TimeEntryAuditLog.action == audit_chain_service.DSGVO_PURGE_ACTION).one()
        # Der Benutzername als handelnde Verwaltung ist pseudonymisiert.
        assert dsgvo.old_note.endswith(f"durch Admin deleted_{str(b.id)[:8]}")

    @pytest.mark.parametrize("note", [
        "Kettenglieder 117-130 entfernt (14 Zeilen): Aufbewahrungsfrist",
        "Kettenglieder 5,17,20 entfernt (3 Zeilen): Aufbewahrungsfrist",
        "Kettenglieder 17 entfernt (1 Zeilen): Aufbewahrungsfrist",
    ])
    def test_eigener_retention_vermerk_numerischer_name(self, admin_client, db, test_admin,
                                                        note):
        e = _person(db, "17", deactivated_days_ago=3000)
        marker = _row(db, e, changed_by=None, action=audit_chain_service.PURGE_ACTION,
                      source=audit_chain_service.RETENTION_SOURCE, new_note=note)
        before = audit_chain_service.parse_marker_seqs(marker.new_note)
        r = admin_client.post(f"/api/admin/users/{e.id}/anonymize")
        assert r.status_code == 200, r.text
        db.expire_all()
        after = db.get(TimeEntryAuditLog, marker.id)
        assert audit_chain_service.parse_marker_seqs(after.new_note) == before
        assert after.new_note == note

    def test_fremde_zeile_nur_ganzes_wort(self, admin_client, db, test_admin, test_user):
        """Der Name "17" wird ersetzt, wo er als eigenes Wort steht, nicht in
        "117" oder "17-30"."""
        e = _person(db, "17", deactivated_days_ago=3000)
        row = _row(db, test_user, changed_by=e.id, action="health_data_read", source="dsgvo",
                   new_note="Zeile 117 und 17-30 gelesen von Admin: 17")
        r = admin_client.post(f"/api/admin/users/{e.id}/anonymize")
        assert r.status_code == 200, r.text
        db.expire_all()
        assert db.get(TimeEntryAuditLog, row.id).new_note == (
            f"Zeile 117 und 17-30 gelesen von Admin: deleted_{str(e.id)[:8]}")

    def test_buchstaben_namen_auch_in_wortformen(self, admin_client, db, test_admin, test_user):
        """Die Wortgrenze gilt nur an Ziffern-Raendern: ein Name aus Buchstaben
        wird weiter auch in Wortformen ("annas") ersetzt — sonst bliebe Klartext
        in fremden Notizen stehen (Art. 17)."""
        e = _person(db, "anna", deactivated_days_ago=3000)
        row = _row(db, test_user, changed_by=e.id, action="health_data_read", source="dsgvo",
                   new_note="Laut annas Antrag geprüft")
        r = admin_client.post(f"/api/admin/users/{e.id}/anonymize")
        assert r.status_code == 200, r.text
        db.expire_all()
        assert db.get(TimeEntryAuditLog, row.id).new_note == (
            f"Laut deleted_{str(e.id)[:8]}s Antrag geprüft")


# ── F07 ──────────────────────────────────────────────────────────────────────

class TestF07SperreVorDemLesen:
    def test_parallele_reaktivierung_wird_gesehen(self, admin_client, db, test_admin,
                                                 monkeypatch):
        e = _person(db, "mitarbeiterin_f07", deactivated_days_ago=3000)
        calls = []

        def _lock(session, tenant_id, user_id):
            # Simuliert die parallele Reaktivierung, die vor der Sperre committet.
            calls.append(user_id)
            session.query(User).filter(User.id == user_id).update(
                {User.is_active: True}, synchronize_session=False)

        monkeypatch.setattr(admin_users, "lock_user_row", _lock)
        r = admin_client.delete(f"/api/admin/users/{e.id}/purge")
        assert calls == [e.id]
        assert r.status_code == 400, r.text
        db.expire_all()
        assert db.get(User, e.id) is not None


# ── F08 ──────────────────────────────────────────────────────────────────────

class TestF08ZeilenUnterDerSperre:
    def test_paralleler_retention_vermerk_geht_mit(self, admin_client, db, test_admin,
                                                  monkeypatch):
        e = _person(db, "mitarbeiterin_f08", deactivated_days_ago=3000)
        _row(db, e, changed_by=test_admin.id)
        real_lock = audit_chain_service._lock_chain
        state = {"done": False}

        def _lock(session, tenant_id):
            real_lock(session, tenant_id)
            if not state["done"]:
                # Der naechtliche Aufbewahrungs-Purge committet in diesem Moment
                # seinen Vermerk mit user_id = Person.
                state["done"] = True
                session.add(TimeEntryAuditLog(
                    tenant_id=DEFAULT_TENANT_ID, user_id=e.id, changed_by=None,
                    action=audit_chain_service.PURGE_ACTION,
                    source=audit_chain_service.RETENTION_SOURCE,
                    new_note="Kettenglieder 5000 entfernt (1 Zeilen): Aufbewahrungsfrist"))
                session.flush()

        monkeypatch.setattr(audit_chain_service, "_lock_chain", _lock)
        r = admin_client.delete(f"/api/admin/users/{e.id}/purge")
        assert r.status_code == 200, r.text
        db.expire_all()
        assert db.query(TimeEntryAuditLog).filter(TimeEntryAuditLog.user_id == e.id).count() == 0
        markers = db.query(TimeEntryAuditLog).filter(
            TimeEntryAuditLog.action == audit_chain_service.PURGE_ACTION).all()
        assert len(markers) == 1
        assert 5000 in audit_chain_service.parse_marker_seqs(markers[0].new_note)


# ── F09 ──────────────────────────────────────────────────────────────────────

class TestF09ManipulierterVermerk:
    def test_endloeschung_mit_manipuliertem_retention_vermerk_409(self, admin_client, db,
                                                                  test_admin):
        e = _person(db, "mitarbeiterin_f09", deactivated_days_ago=3000)
        fake = _row(db, e, changed_by=None, action=audit_chain_service.PURGE_ACTION,
                    source=audit_chain_service.RETENTION_SOURCE,
                    new_note="Kettenglieder 900-905 entfernt (6 Zeilen): x")
        fake.new_note = "Kettenglieder 900-910 entfernt (11 Zeilen): x"  # ohne neuen Hash
        db.commit()
        r = admin_client.delete(f"/api/admin/users/{e.id}/purge")
        assert r.status_code == 409, r.text
        assert "Prüfsumme" in r.json()["detail"]
        db.expire_all()
        assert db.get(TimeEntryAuditLog, fake.id) is not None
        assert db.get(User, e.id) is not None

    def test_kandidatenliste_sperrt_ebenso(self, admin_client, db, test_admin):
        """Paritaet: deletion-candidates zeigt can_purge=False mit Grund, statt
        eine Endloeschung anzubieten, die dann immer mit 409 endet."""
        e = _person(db, "mitarbeiterin_f09b", deactivated_days_ago=3000)
        fake = _row(db, e, changed_by=None, action=audit_chain_service.PURGE_ACTION,
                    source=audit_chain_service.RETENTION_SOURCE,
                    new_note="Kettenglieder 900-905 entfernt (6 Zeilen): x")
        fake.new_note = "Kettenglieder 900-910 entfernt (11 Zeilen): x"  # ohne neuen Hash
        db.commit()
        r = admin_client.get("/api/admin/users/deletion-candidates")
        assert r.status_code == 200, r.text
        row = {x["username"]: x for x in r.json()}["mitarbeiterin_f09b"]
        assert row["can_purge"] is False
        assert "Prüfsumme" in (row["purge_blocked_reason"] or "")


# ── F11 ──────────────────────────────────────────────────────────────────────

class TestF11KandidatenOhneNPlus1:
    def test_purge_blocker_nur_fuer_sonst_loeschbare(self, admin_client, db, test_admin,
                                                     monkeypatch):
        young = _person(db, "mitarbeiterin_jung", deactivated_days_ago=20)
        db.add(TimeEntry(tenant_id=DEFAULT_TENANT_ID, user_id=young.id,
                         date=today_local() - timedelta(days=30),
                         start_time=time(8, 0), end_time=time(12, 0), break_minutes=0))
        db.commit()
        old = _person(db, "mitarbeiterin_alt", deactivated_days_ago=3000)
        called = []
        real = audit_chain_service.purge_blocker

        def _spy(session, tenant_id, user, **kw):
            called.append(user.id)
            return real(session, tenant_id, user, **kw)

        monkeypatch.setattr(audit_chain_service, "purge_blocker", _spy)
        r = admin_client.get("/api/admin/users/deletion-candidates")
        assert r.status_code == 200, r.text
        rows = {row["username"]: row for row in r.json()}
        assert called == [old.id]
        assert rows["mitarbeiterin_jung"]["can_purge"] is False
        assert rows["mitarbeiterin_alt"]["can_purge"] is True


# ── F13 ──────────────────────────────────────────────────────────────────────

class TestF13KuenftigeAbwesenheiten:
    def _setup(self, db):
        e = _person(db, "mitarbeiterin_f13", deactivated_days_ago=800)
        past = today_local() - timedelta(days=800)
        db.add(TimeEntry(tenant_id=DEFAULT_TENANT_ID, user_id=e.id, date=past,
                         start_time=time(8, 0), end_time=time(12, 0), break_minutes=0))
        db.add(Absence(tenant_id=DEFAULT_TENANT_ID, user_id=e.id,
                       date=today_local() + timedelta(days=30), type=AbsenceType.VACATION,
                       hours=Decimal("8")))
        db.commit()
        return e, past

    def test_kandidatenliste_ignoriert_kuenftige_abwesenheit(self, admin_client, db,
                                                            test_admin):
        e, past = self._setup(db)
        r = admin_client.get("/api/admin/users/deletion-candidates")
        assert r.status_code == 200, r.text
        row = {x["username"]: x for x in r.json()}["mitarbeiterin_f13"]
        assert row["last_entry_date"] == past.isoformat()
        assert row["days_since_last_entry"] == 800
        assert row["can_purge"] is True

    def test_endloeschung_ignoriert_kuenftige_abwesenheit(self, admin_client, db, test_admin):
        e, _ = self._setup(db)
        r = admin_client.delete(f"/api/admin/users/{e.id}/purge")
        assert r.status_code == 200, r.text
        db.expire_all()
        assert db.get(User, e.id) is None
        assert db.query(Absence).filter(Absence.user_id == e.id).count() == 0
