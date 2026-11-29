"""Sicherheitsaudit 2026-11-28, B-1: Endloeschung einer Verwaltungsperson darf
keine Nachweise ueber Dritte vernichten.

``purge_user`` entfernt alle Protokollzeilen mit ``user_id`` = Zielperson ueber
``audit_chain_service.delete_rows``. Viele dieser Zeilen tragen aber die
HANDELNDE Verwaltung als ``user_id``: Zugriffe auf Gesundheitsdaten
(Art.-9-Nachweis), mandantenweite Einstellungen/Feiertage/verkuerzte Tage,
Betriebsferien — und die Vermerke frueherer Endloeschungen bzw. des
Neusetzens des Kettenendes. Verschwindet ein solcher Vermerk, sind die von ihm
erklaerten Kettenluecken unerklaert und die Pruefung meldet dauerhaft
``audit_integrity_failed``.

SQLite-Teil; der Trigger-/Funktionsweg auf PostgreSQL steht in
``test_076_audit_chain_pg.py`` (``test_b1_*``).
"""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core import audit_integrity
from app.database import get_db
from app.middleware.auth import get_current_user, require_admin
from app.models import TimeEntryAuditLog, User, UserRole
from app.routers import admin_users
from app.services import audit_chain_service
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


def _person(db, username, role=UserRole.EMPLOYEE, active=False, deactivated_days_ago=None):
    u = User(username=username, email=f"{username}@example.invalid", password_hash="x",
             first_name="Petra", last_name="Schulz", role=role, weekly_hours=40,
             vacation_days=30, work_days_per_week=5, is_active=active,
             tenant_id=DEFAULT_TENANT_ID)
    if deactivated_days_ago is not None:
        u.deactivated_at = datetime.now(timezone.utc) - timedelta(days=deactivated_days_ago)
    db.add(u)
    db.commit()
    return u


def _row(db, user, *, changed_by="same", days_ago=0, **kw):
    fields = dict(tenant_id=DEFAULT_TENANT_ID, user_id=user.id,
                  changed_by=user.id if changed_by == "same" else changed_by,
                  action="update", source="manual", new_note="n")
    fields.update(kw)
    row = TimeEntryAuditLog(**fields)
    db.add(row)
    db.flush()
    if days_ago:
        row.created_at = datetime.now(timezone.utc) - timedelta(days=days_ago)
        row.row_hash = audit_integrity.compute_row_hash(row)  # created_at steht in der Pruefsumme
    db.commit()
    return row


def _intact(db):
    result = audit_chain_service.check_tenant(db, DEFAULT_TENANT_ID, actor="t", record_failure=False)
    return result["intact"], result


class TestVermerkeBleiben:
    def test_person_die_frueher_endgeloescht_hat_ist_nicht_endloeschbar(
            self, admin_client, db, test_admin):
        """Kernfall: Verwaltung B hat frueher Person C endgeloescht. B selbst
        endloeschen haette die Vermerke (dsgvo_purge + audit_rows_purged, beide
        mit user_id = B) mitgenommen — die Luecke von C waere unerklaert."""
        b = _person(db, "verwaltung_b", role=UserRole.ADMIN, active=True)
        c = _person(db, "ehemals_c")
        _row(db, c, changed_by=b.id)
        audit_chain_service.seal_chain(db, DEFAULT_TENANT_ID)
        db.commit()
        admin_users.purge_user(str(c.id), db=db, current_user=b)
        db.commit()
        audit_chain_service.seal_chain(db, DEFAULT_TENANT_ID)
        db.commit()
        assert _intact(db)[0]

        b.is_active = False
        b.deactivated_at = datetime.now(timezone.utc) - timedelta(days=3000)
        db.commit()
        before = db.query(TimeEntryAuditLog).count()

        r = admin_client.delete(f"/api/admin/users/{b.id}/purge")
        assert r.status_code == 409, r.text
        assert "anonymisieren" in r.json()["detail"]
        db.expire_all()
        assert db.get(User, b.id) is not None
        assert db.query(TimeEntryAuditLog).count() == before
        ok, result = _intact(db)
        assert ok, result

    def test_neusetzen_des_kettenendes_bleibt_belegt(self, admin_client, db, test_admin):
        b = _person(db, "verwaltung_r", role=UserRole.ADMIN, deactivated_days_ago=3000)
        _row(db, b, action=audit_chain_service.REANCHOR_ACTION,
             source=audit_chain_service.REANCHOR_SOURCE, days_ago=3000)
        r = admin_client.delete(f"/api/admin/users/{b.id}/purge")
        assert r.status_code == 409, r.text
        assert "anonymisieren" in r.json()["detail"]

    def test_delete_rows_lehnt_vermerke_ab(self, db, test_admin):
        """Schutz direkt im einzigen Loeschweg: kein anderer Aufrufer darf einen
        Vermerk entfernen."""
        for action, source in ((audit_chain_service.PURGE_ACTION, "dsgvo"),
                               (audit_chain_service.DSGVO_PURGE_ACTION, "dsgvo"),
                               (audit_chain_service.REANCHOR_ACTION,
                                audit_chain_service.REANCHOR_SOURCE)):
            marker = _row(db, test_admin, action=action, source=source)
            with pytest.raises(audit_chain_service.ProtectedAuditRows):
                audit_chain_service.delete_rows(
                    db, [marker], tenant_id=DEFAULT_TENANT_ID, user_id=test_admin.id,
                    changed_by=test_admin.id, source="dsgvo", reason="Test")
            db.rollback()
            assert db.get(TimeEntryAuditLog, marker.id) is not None


class TestVerwaltungsvorgaengeFrist:
    @pytest.mark.parametrize("action,source", [
        ("health_data_read", "dsgvo"),
        ("health_export", "dsgvo"),
        ("setting_change", "settings"),
        ("holiday_change", "holidays"),
        ("reduced_day_change", "settings"),
        ("delete", "company_closure"),
    ])
    def test_junger_vorgang_sperrt_die_endloeschung(self, admin_client, db, test_admin,
                                                    action, source):
        """Eine Verwaltung ohne eigene Stundenerfassung war bisher sofort nach dem
        Deaktivieren endloeschbar — die Nachweise ueber Dritte gingen mit."""
        b = _person(db, "verwaltung_f", role=UserRole.ADMIN, deactivated_days_ago=3000)
        row = _row(db, b, action=action, source=source, days_ago=100)
        r = admin_client.delete(f"/api/admin/users/{b.id}/purge")
        assert r.status_code == 409, r.text
        detail = r.json()["detail"]
        assert "730" in detail and "anonymisieren" in detail
        db.expire_all()
        assert db.get(TimeEntryAuditLog, row.id) is not None

    def test_frist_laeuft_auch_ab_deaktivierung(self, admin_client, db, test_admin):
        b = _person(db, "verwaltung_d", role=UserRole.ADMIN, deactivated_days_ago=10)
        _row(db, b, action="setting_change", source="settings", days_ago=1000)
        r = admin_client.delete(f"/api/admin/users/{b.id}/purge")
        assert r.status_code == 409, r.text
        assert "730" in r.json()["detail"]

    def test_nach_ablauf_endloeschbar_und_kette_intakt(self, admin_client, db, test_admin):
        b = _person(db, "verwaltung_alt", role=UserRole.ADMIN, deactivated_days_ago=800)
        old = _row(db, b, action="health_data_read", source="dsgvo", days_ago=900)
        audit_chain_service.seal_chain(db, DEFAULT_TENANT_ID)
        db.commit()
        seq = old.chain_seq
        r = admin_client.delete(f"/api/admin/users/{b.id}/purge")
        assert r.status_code == 200, r.text
        db.expire_all()
        marker = db.query(TimeEntryAuditLog).filter(
            TimeEntryAuditLog.action == audit_chain_service.PURGE_ACTION).one()
        assert seq in audit_chain_service.parse_marker_seqs(marker.new_note)
        ok, result = _intact(db)
        assert ok, result

    def test_mitarbeiterin_ohne_verwaltungsvorgaenge_unveraendert(self, admin_client, db,
                                                                   test_admin):
        """Gegenprobe: eigene Zeilen (auch junge, von der Verwaltung verfasste)
        sperren die Endloeschung nicht — die Frist haengt dort an Zeiteintraegen
        und Abwesenheiten."""
        e = _person(db, "mitarbeiterin_e", deactivated_days_ago=1)
        _row(db, e, changed_by=test_admin.id)
        _row(db, e, changed_by=test_admin.id, action="dsgvo_anonymize", source="dsgvo")
        r = admin_client.delete(f"/api/admin/users/{e.id}/purge")
        assert r.status_code == 200, r.text


class TestAufbewahrungsVermerk:
    def test_retention_vermerk_der_person_wird_uebernommen(self, admin_client, db, test_admin):
        """Der naechtliche Aufbewahrungs-Purge schreibt seinen Vermerk mit
        user_id = betroffene Person. Den darf die Endloeschung dieser Person
        mitnehmen (er erklaert nur deren eigene Zeilen) — aber die von ihm
        erklaerten Glieder muessen in den neuen Vermerk wandern, sonst ist die
        Kette danach gebrochen."""
        from app.services.lifecycle_service import purge_expired_vacation_audit_logs
        e = _person(db, "mitarbeiterin_v")
        _row(db, e, changed_by=test_admin.id, source="absence_creation", action="delete",
             days_ago=800)
        _row(db, e, changed_by=test_admin.id)  # bleibt bis zur Endloeschung
        assert purge_expired_vacation_audit_logs(db) == 1
        retention = db.query(TimeEntryAuditLog).filter(
            TimeEntryAuditLog.action == audit_chain_service.PURGE_ACTION).one()
        assert retention.source == "retention" and retention.user_id == e.id
        explained = audit_chain_service.parse_marker_seqs(retention.new_note)
        assert explained
        audit_chain_service.seal_chain(db, DEFAULT_TENANT_ID)
        db.commit()
        assert _intact(db)[0]

        r = admin_client.delete(f"/api/admin/users/{e.id}/purge")
        assert r.status_code == 200, r.text
        db.expire_all()
        markers = db.query(TimeEntryAuditLog).filter(
            TimeEntryAuditLog.action == audit_chain_service.PURGE_ACTION).all()
        assert len(markers) == 1 and markers[0].source == "dsgvo"
        assert explained <= audit_chain_service.parse_marker_seqs(markers[0].new_note)
        ok, result = _intact(db)
        assert ok, result

    def test_gefaelschter_retention_vermerk_wird_nicht_reingewaschen(self, db, test_admin):
        """Ein Vermerk mit ungueltiger Pruefsumme reicht keine Glieder weiter und
        wird auch nicht still mitgeloescht (PR-590-Review F09: das
        Beweisstueck bliebe sonst nur als Luecke erkennbar)."""
        e = _person(db, "mitarbeiterin_g")
        fake = _row(db, e, changed_by=None, action=audit_chain_service.PURGE_ACTION,
                    source="retention", new_note="Kettenglieder 900-905 entfernt (6 Zeilen): x")
        fake.new_note = "Kettenglieder 900-910 entfernt (11 Zeilen): x"  # ohne neuen Hash
        db.commit()
        with pytest.raises(audit_chain_service.ProtectedAuditRows):
            audit_chain_service.delete_rows(
                db, [fake], tenant_id=DEFAULT_TENANT_ID, user_id=test_admin.id,
                changed_by=test_admin.id, source="dsgvo", reason="Test")
        db.rollback()
        assert db.get(TimeEntryAuditLog, fake.id) is not None
        markers = db.query(TimeEntryAuditLog).filter(
            TimeEntryAuditLog.action == audit_chain_service.PURGE_ACTION).all()
        assert [m.id for m in markers] == [fake.id]


# ── Review-Runde B-1: der empfohlene Weg (Anonymisieren) darf die Vermerke ──
# ── nicht leeren, sonst ist die Kette danach dauerhaft unerklaert         ──

def _purge_by(db, admin, target):
    audit_chain_service.seal_chain(db, DEFAULT_TENANT_ID)
    db.commit()
    admin_users.purge_user(str(target.id), db=db, current_user=admin)
    db.commit()
    audit_chain_service.seal_chain(db, DEFAULT_TENANT_ID)
    db.commit()


def _markers(db, action=audit_chain_service.PURGE_ACTION):
    return db.query(TimeEntryAuditLog).filter(TimeEntryAuditLog.action == action).all()


class TestAnonymisierungBehaeltVermerke:
    def test_anonymisierte_verwaltung_behaelt_vermerke_und_kette_intakt(
            self, admin_client, db, test_admin):
        b = _person(db, "verwaltung_anon", role=UserRole.ADMIN, active=True)
        c = _person(db, "ehemals_anon")
        _row(db, c, changed_by=b.id)
        _purge_by(db, b, c)
        explained = audit_chain_service.parse_marker_seqs(_markers(db)[0].new_note)
        assert explained and _intact(db)[0]

        b.is_active = False
        b.deactivated_at = datetime.now(timezone.utc) - timedelta(days=3000)
        db.commit()
        assert admin_client.delete(f"/api/admin/users/{b.id}/purge").status_code == 409
        r = admin_client.post(f"/api/admin/users/{b.id}/anonymize")
        assert r.status_code == 200, r.text
        db.expire_all()

        marker = _markers(db)[0]
        assert audit_chain_service.parse_marker_seqs(marker.new_note) == explained
        purge_note = _markers(db, audit_chain_service.DSGVO_PURGE_ACTION)[0]
        # Beleg bleibt, der Benutzername ist pseudonymisiert
        assert purge_note.old_note and "verwaltung_anon" not in purge_note.old_note
        assert "Endgültige Löschung von User-ID" in purge_note.old_note
        ok, result = _intact(db)
        assert ok, result

    def test_anonymisierte_mitarbeiterin_behaelt_retention_vermerk(
            self, admin_client, db, test_admin):
        from app.services.lifecycle_service import purge_expired_vacation_audit_logs
        e = _person(db, "mitarbeiterin_anon", deactivated_days_ago=3000)
        _row(db, e, changed_by=test_admin.id, source="absence_creation", action="delete",
             days_ago=800)
        _row(db, e, changed_by=test_admin.id)
        assert purge_expired_vacation_audit_logs(db) == 1
        db.commit()
        explained = audit_chain_service.parse_marker_seqs(_markers(db)[0].new_note)
        audit_chain_service.seal_chain(db, DEFAULT_TENANT_ID)
        db.commit()

        r = admin_client.post(f"/api/admin/users/{e.id}/anonymize")
        assert r.status_code == 200, r.text
        db.expire_all()
        assert audit_chain_service.parse_marker_seqs(_markers(db)[0].new_note) == explained
        ok, result = _intact(db)
        assert ok, result

        # spaetere Endloeschung reicht die Glieder weiter
        r = admin_client.delete(f"/api/admin/users/{e.id}/purge")
        assert r.status_code == 200, r.text
        db.expire_all()
        markers = _markers(db)
        assert len(markers) == 1 and explained <= audit_chain_service.parse_marker_seqs(
            markers[0].new_note)
        ok, result = _intact(db)
        assert ok, result

    def test_mandanten_anonymisierung_behaelt_kettenvermerke(self, db, test_admin):
        from app.models import Tenant
        from app.services.lifecycle_service import anonymize_tenant
        b = _person(db, "verwaltung_mandant", role=UserRole.ADMIN, active=True)
        c = _person(db, "ehemals_mandant")
        _row(db, c, changed_by=b.id)
        _purge_by(db, b, c)
        explained = audit_chain_service.parse_marker_seqs(_markers(db)[0].new_note)
        anonymize_tenant(db, db.get(Tenant, DEFAULT_TENANT_ID))
        db.expire_all()
        assert audit_chain_service.parse_marker_seqs(_markers(db)[0].new_note) == explained
        ok, result = _intact(db)
        assert ok, result


class TestFristNurEigeneVorgaenge:
    @pytest.mark.parametrize("action,source", [
        ("health_data_read", "dsgvo"),     # journal/absences/admin_time_entries
        ("delete", "company_closure"),     # Eintrag der Person beim Anlegen geloescht
    ])
    def test_vorgang_ueber_die_person_sperrt_nicht(self, admin_client, db, test_admin,
                                                    action, source):
        """Zeilen UEBER die Person (user_id = Person, changed_by = lesende/
        handelnde Verwaltung) sind keine Verwaltungsvorgaenge der Person."""
        e = _person(db, "mitarbeiterin_gelesen", deactivated_days_ago=20)
        _row(db, e, changed_by=test_admin.id, action=action, source=source)
        r = admin_client.delete(f"/api/admin/users/{e.id}/purge")
        assert r.status_code == 200, r.text

    def test_lizenz_vermerk_beim_start_sperrt(self, admin_client, db, test_admin):
        """main.py schreibt den mandantenweiten Lizenz-Vermerk mit user_id =
        aeltester aktiver Verwaltung."""
        from app.main import LICENSE_AUDIT_SOURCE
        b = _person(db, "verwaltung_lizenz", role=UserRole.ADMIN, deactivated_days_ago=3000)
        _row(db, b, action="license_readonly_mode_entered", source=LICENSE_AUDIT_SOURCE,
             days_ago=100)
        r = admin_client.delete(f"/api/admin/users/{b.id}/purge")
        assert r.status_code == 409, r.text
        assert "730" in r.json()["detail"]


class TestLoeschkandidaten:
    def test_kandidatenliste_kennt_die_sperre(self, admin_client, db, test_admin):
        b = _person(db, "verwaltung_kandidat", role=UserRole.ADMIN, deactivated_days_ago=3000)
        _row(db, b, action=audit_chain_service.REANCHOR_ACTION,
             source=audit_chain_service.REANCHOR_SOURCE, days_ago=3000)
        e = _person(db, "mitarbeiterin_kandidat", deactivated_days_ago=3000)
        r = admin_client.get("/api/admin/users/deletion-candidates")
        assert r.status_code == 200, r.text
        rows = {row["username"]: row for row in r.json()}
        assert rows["verwaltung_kandidat"]["can_purge"] is False
        assert "anonymisieren" in rows["verwaltung_kandidat"]["purge_blocked_reason"]
        assert rows["mitarbeiterin_kandidat"]["can_purge"] is True
        assert rows["mitarbeiterin_kandidat"]["purge_blocked_reason"] is None
