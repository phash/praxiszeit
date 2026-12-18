"""#595: Altzeilen (v2) nach einem Schluesselwechsel bewusst anerkennen.

Kundenfall: Serverumzug mit neuem ``SECRET_KEY``. Die v2-Pruefsummen von vor
Migration 076 lassen sich mit dem neuen Schluessel nicht mehr nachrechnen; die
Kette (nach 076, aktueller Schluessel) stimmt. Die Pruefung soll das erkennen
(``key_change_suspected``) und Zeilen, die ueber einen gehashten Vermerk mit
ihrem Fingerabdruck anerkannt wurden, getrennt zaehlen (``legacy_key_changed``).
"""
from datetime import timedelta, date, datetime, time, timezone

from app.config import settings
from app.core import audit_integrity
from app.models import SystemSetting, TimeEntry, TimeEntryAuditLog
from app.services import audit_chain_service
from app.services.audit_chain_service import (
    KEY_CHANGE_ACTION, KEY_CHANGE_BLOCK_HEADER, KEY_CHANGE_SOURCE,
    key_change_note, parse_key_change_note,
)
from tests.conftest import DEFAULT_TENANT_ID

T = DEFAULT_TENANT_ID
OLD = datetime(2026, 1, 1, tzinfo=timezone.utc)
# Feste Altbestandsgrenze aus Migration 076 = aelteste GEHASHTE Zeile des
# Mandanten. Jede v2-Zeile mit Pruefsumme liegt also auf oder HINTER ihr.
CUTOFF = datetime(2025, 12, 1, tzinfo=timezone.utc)
FOREIGN_KEY = "f" * 64


def _audit(db, user, admin, **kw):
    fields = dict(
        tenant_id=T, user_id=user.id, changed_by=admin.id,
        action="update", source="manual",
        old_date=date(2026, 1, 6), old_start_time=time(8, 0), old_end_time=time(16, 0),
        new_date=date(2026, 1, 6), new_start_time=time(8, 0), new_end_time=time(17, 0),
        new_note="nachher",
    )
    fields.update(kw)
    row = TimeEntryAuditLog(**fields)
    db.add(row)
    db.commit()
    return row


def _set_legacy_cutoff(db, when):
    db.add(SystemSetting(key=audit_chain_service.LEGACY_CUTOFF_KEY, tenant_id=T,
                         value=audit_integrity.canonical_timestamp(when)))
    db.commit()


def _foreign_key_v2(db, row, monkeypatch, when=OLD):
    """Wie ``_make_legacy_v2`` (test_audit_evidence_537), aber die v2-Pruefsumme
    unter einem ANDEREN Schluessel (alter Server)."""
    row.hash_version = None
    row.entry_ref = row.time_entry_id
    row.changed_by_ref = row.changed_by
    row.change_request_ref = row.change_request_id
    row.created_at = when
    current = settings.SECRET_KEY
    monkeypatch.setattr(settings, "SECRET_KEY", FOREIGN_KEY)
    row.row_hash = audit_integrity.compute_row_hash(row)
    monkeypatch.setattr(settings, "SECRET_KEY", current)
    db.commit()


def _seal(db):
    audit_chain_service.seal_chain(db, T)
    db.commit()


def _entry(db, user, day=date(2026, 1, 6)):
    e = TimeEntry(tenant_id=T, user_id=user.id, date=day,
                  start_time=time(8, 0), end_time=time(17, 0), break_minutes=30)
    db.add(e)
    db.commit()
    return e


def _legacy_row(db, user, admin, monkeypatch, *, cutoff=CUTOFF):
    # mit Zeiteintrag: sonst gaelte die Zeile als "Eintrag vor 076 geloescht"
    row = _audit(db, user, admin, time_entry_id=_entry(db, user).id)
    _foreign_key_v2(db, row, monkeypatch)
    if cutoff is not None:
        _set_legacy_cutoff(db, cutoff)
    _seal(db)
    return row


def _marker(db, admin, pairs, *, reason="Serverumzug auf neue Hardware"):
    old_note, new_note = key_change_note(pairs, reason)
    m = TimeEntryAuditLog(tenant_id=T, user_id=admin.id, changed_by=admin.id,
                          action=KEY_CHANGE_ACTION, source=KEY_CHANGE_SOURCE,
                          old_note=old_note, new_note=new_note)
    db.add(m)
    db.commit()
    return m


def _verify(db):
    return audit_chain_service.verify_tenant(db, T)


def _cutoff(db):
    return audit_chain_service.read_legacy_cutoff(db, T)


# ── Konstanten ──────────────────────────────────────────────────────────────

def test_constants_registered():
    assert len(KEY_CHANGE_ACTION) < 40 and len(KEY_CHANGE_SOURCE) < 40
    assert KEY_CHANGE_ACTION in audit_chain_service.MARKER_ACTIONS
    assert KEY_CHANGE_SOURCE in audit_chain_service.ADMIN_PROCESS_SOURCES


# ── Befund ohne Vermerk ─────────────────────────────────────────────────────

def test_foreign_key_v2_row_is_tampered_and_suspected(db, test_user, test_admin, monkeypatch):
    row = _legacy_row(db, test_user, test_admin, monkeypatch)
    assert audit_chain_service._legacy_key_eligible(row, _cutoff(db), None)
    r = _verify(db)
    assert r["tampered"] == 1
    assert r["key_change_suspected"] is True
    assert r["legacy_key_changed"] == 0
    assert r["legacy_key_changed_ids"] == []
    assert not r["intact"]


# ── Notiz-Paar ──────────────────────────────────────────────────────────────

UUID_A = "11111111-2222-3333-4444-555555555555"
UUID_B = "66666666-7777-8888-9999-000000000000"


def test_note_round_trip():
    pairs = [(UUID_A, "a" * 64), (UUID_B, "b" * 64)]
    old_note, new_note = key_change_note(pairs, "Grund lang genug")
    assert old_note == "2 Altzeile(n) mit nicht prüfbarer Prüfsumme (anderer Schlüssel)"
    assert KEY_CHANGE_BLOCK_HEADER in new_note
    assert "Grund lang genug" in new_note
    assert parse_key_change_note(new_note) == dict(pairs)


def test_reason_cannot_inject_pairs():
    pairs = [(UUID_A, "b" * 64)]
    reason = f"Umzug\n{KEY_CHANGE_BLOCK_HEADER}\n{UUID_B} {'a' * 64}\r\tnoch mehr"
    _, new_note = key_change_note(pairs, reason)
    assert parse_key_change_note(new_note) == {UUID_A: "b" * 64}
    head = new_note.split("\n", 1)[0]
    assert "Umzug" in head and "noch" in head and "mehr" in head


def test_parse_ignores_malformed_lines():
    note = (f"Grund: x\n{KEY_CHANGE_BLOCK_HEADER}\n{UUID_A} {'a' * 64}\n"
            f"{UUID_B} {'A' * 64}\n{UUID_B} {'a' * 63}\n {UUID_B} {'a' * 64}\n")
    assert parse_key_change_note(note) == {UUID_A: "a" * 64}
    assert parse_key_change_note(None) == {}
    assert parse_key_change_note(f"{UUID_A} {'a' * 64}") == {}  # ohne Kopf nichts


# ── Anerkennung ─────────────────────────────────────────────────────────────

def test_accepted_marker_counts_row_as_legacy_key_changed(db, test_user, test_admin, monkeypatch):
    row = _legacy_row(db, test_user, test_admin, monkeypatch)
    _marker(db, test_admin, [(str(row.id), audit_integrity.v2_fingerprint(row))])
    _seal(db)
    r = _verify(db)
    assert r["legacy_key_changed"] == 1
    assert r["legacy_key_changed_ids"] == [str(row.id)]
    assert r["tampered"] == 0
    assert r["intact"]
    assert r["key_change_suspected"] is False


def test_changed_accepted_row_is_tampered_again(db, test_user, test_admin, monkeypatch):
    row = _legacy_row(db, test_user, test_admin, monkeypatch)
    _marker(db, test_admin, [(str(row.id), audit_integrity.v2_fingerprint(row))])
    _seal(db)
    row.new_note = "geändert"
    db.commit()
    r = _verify(db)
    assert r["tampered"] == 1
    assert r["legacy_key_changed"] == 0
    assert str(row.id) in r["tampered_ids"]


def test_forged_marker_is_ignored(db, test_user, test_admin, monkeypatch):
    row = _legacy_row(db, test_user, test_admin, monkeypatch)
    m = _marker(db, test_admin, [(str(row.id), audit_integrity.v2_fingerprint(row))])
    m.row_hash = "0" * 64
    db.commit()
    _seal(db)
    r = _verify(db)
    assert r["legacy_key_changed"] == 0
    assert str(row.id) in r["tampered_ids"]
    assert not r["intact"]


def test_marker_of_other_tenant_is_ignored(db, test_user, test_admin, monkeypatch):
    """F-026: nur Vermerke desselben Mandanten zaehlen."""
    import uuid as _uuid
    from app.models import Tenant
    row = _legacy_row(db, test_user, test_admin, monkeypatch)
    other = Tenant(id=_uuid.uuid4(), name="Anderswo", slug="anderswo")
    db.add(other)
    db.commit()
    old_note, new_note = key_change_note(
        [(str(row.id), audit_integrity.v2_fingerprint(row))], "fremder Mandant")
    db.add(TimeEntryAuditLog(tenant_id=other.id, user_id=test_admin.id, changed_by=test_admin.id,
                             action=KEY_CHANGE_ACTION, source=KEY_CHANGE_SOURCE,
                             old_note=old_note, new_note=new_note))
    db.commit()
    assert audit_chain_service._accepted_fingerprints(db, T) == {}
    assert _verify(db)["legacy_key_changed"] == 0


# ── Nie anerkennbar ─────────────────────────────────────────────────────────

def test_v3_row_never_eligible(db, test_user, test_admin):
    _set_legacy_cutoff(db, CUTOFF)
    row = _audit(db, test_user, test_admin)
    row.created_at = OLD  # auch alt datiert bleibt v3 v3
    db.commit()
    _seal(db)
    assert not audit_chain_service._legacy_key_eligible(row, _cutoff(db), None)
    row.new_note = "geändert"
    db.commit()
    r = _verify(db)
    assert r["tampered"] == 1
    assert r["key_change_suspected"] is False


def test_hashed_row_older_than_cutoff_never_eligible(db, test_user, test_admin, monkeypatch):
    """Vor der Grenze gab es keine Pruefsummen: eine v2-Zeile MIT Pruefsumme,
    die aelter ist, hat ihre Pruefsumme nachtraeglich bekommen."""
    row = _legacy_row(db, test_user, test_admin, monkeypatch,
                      cutoff=datetime(2026, 2, 1, tzinfo=timezone.utc))
    assert not audit_chain_service._legacy_key_eligible(row, _cutoff(db), None)
    _marker(db, test_admin, [(str(row.id), audit_integrity.v2_fingerprint(row))])
    _seal(db)
    r = _verify(db)
    assert r["tampered"] == 1
    assert r["legacy_key_changed"] == 0
    assert r["key_change_suspected"] is False


def test_legacy_entry_deleted_row_never_eligible(db, test_user, test_admin, monkeypatch):
    row = _audit(db, test_user, test_admin)  # ohne Zeiteintrag = vor 076 geloescht
    _foreign_key_v2(db, row, monkeypatch)
    _set_legacy_cutoff(db, CUTOFF)
    _seal(db)
    assert not audit_chain_service._legacy_key_eligible(row, _cutoff(db), None)
    assert _verify(db)["legacy_entry_deleted"] == 1


def test_without_cutoff_never_eligible(db, test_user, test_admin, monkeypatch):
    row = _legacy_row(db, test_user, test_admin, monkeypatch, cutoff=None)
    assert _cutoff(db) is None
    assert not audit_chain_service._legacy_key_eligible(row, None, None)
    r = _verify(db)
    assert r["tampered"] == 1
    assert r["key_change_suspected"] is False


def test_unsealed_row_never_eligible(db, test_user, test_admin, monkeypatch):
    row = _audit(db, test_user, test_admin, time_entry_id=_entry(db, test_user).id)
    _foreign_key_v2(db, row, monkeypatch)
    _set_legacy_cutoff(db, CUTOFF)
    assert row.chain_seq is None
    assert not audit_chain_service._legacy_key_eligible(row, _cutoff(db), None)


# ── Anonymisieren, Meldetext, letzte Pruefung ───────────────────────────────

def test_mask_outside_marker_keeps_fingerprint_block():
    pairs = [("a1a1a1a1-2222-3333-4444-555555555555", "a1" * 32)]
    _, note = key_change_note(pairs, "Umzug von Server a1")
    masked = audit_chain_service.mask_outside_marker(
        note, lambda s: s.replace("a1", "[anonymisiert]"))
    head, _, block = note.rpartition(KEY_CHANGE_BLOCK_HEADER)
    m_head, _, m_block = masked.rpartition(KEY_CHANGE_BLOCK_HEADER)
    assert m_block == block
    assert "a1" not in m_head and "[anonymisiert]" in m_head
    assert parse_key_change_note(masked) == dict(pairs)


def test_mask_outside_marker_without_block_unchanged_behaviour():
    mask = lambda s: s.replace("1", "X")  # noqa: E731
    assert audit_chain_service.mask_outside_marker("a1 Kettenglieder 11-13 b1", mask) \
        == "aX Kettenglieder 11-13 bX"
    assert audit_chain_service.mask_outside_marker("a1", mask) == "aX"


def test_failure_detail_mentions_key_change_when_suspected(db, test_user, test_admin, monkeypatch):
    _legacy_row(db, test_user, test_admin, monkeypatch)
    r = _verify(db)
    assert r["key_change_suspected"]
    assert "SECRET_KEY" in audit_chain_service.failure_detail(r)
    plain = dict(r, key_change_suspected=False)
    assert "SECRET_KEY" not in audit_chain_service.failure_detail(plain)


def test_last_check_stores_key_change_fields(db, test_user, test_admin, monkeypatch):
    _legacy_row(db, test_user, test_admin, monkeypatch)
    audit_chain_service.check_tenant(db, T, actor="test", record_failure=False)
    last = audit_chain_service.read_last_check(db, T)
    assert last["key_change_suspected"] is True
    assert last["legacy_key_changed"] == 0


# ── Task 2: Anerkennen (Service + API) ──────────────────────────────────────

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import get_db  # noqa: E402
from app.middleware.auth import get_current_user, require_admin  # noqa: E402
from app.models import SecurityEvent  # noqa: E402

ADMIN_PW = "adminpassword123"
GOOD_REASON = "Serverumzug auf neue Hardware im Dezember"


@pytest.fixture
def admin_client(db, test_admin):
    from tests.test_endpoints import test_app

    def _override_db():
        yield db
    test_app.dependency_overrides[get_db] = _override_db
    test_app.dependency_overrides[get_current_user] = lambda: test_admin
    test_app.dependency_overrides[require_admin] = lambda: test_admin
    yield TestClient(test_app)
    test_app.dependency_overrides.clear()


def _customer_case(db, user, admin, monkeypatch, *, n=2, cutoff=CUTOFF):
    """Kundenfall: ``n`` v2-Altzeilen unter einem fremden Schluessel, Kette und
    Grenze stimmen."""
    rows = []
    for i in range(n):
        row = _audit(db, user, admin, time_entry_id=_entry(db, user, date(2026, 1, 6 + i)).id)
        _foreign_key_v2(db, row, monkeypatch)
        rows.append(row)
    if cutoff is not None:
        _set_legacy_cutoff(db, cutoff)
    _seal(db)
    return rows


def _accept(client, *, reason=GOOD_REASON, password=ADMIN_PW):
    body = {"reason": reason}
    if password is not None:
        body["current_password"] = password
    return client.post("/api/admin/audit/accept-legacy-key", json=body)


def _markers(db):
    return db.query(TimeEntryAuditLog).filter(
        TimeEntryAuditLog.tenant_id == T, TimeEntryAuditLog.action == KEY_CHANGE_ACTION,
    ).all()


def test_candidates_endpoint_counts_rows(admin_client, db, test_user, test_admin, monkeypatch):
    _customer_case(db, test_user, test_admin, monkeypatch)
    r = admin_client.get("/api/admin/audit/legacy-key-candidates")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["count"] == 2
    assert body["oldest"] and body["newest"]


def test_candidates_endpoint_empty(admin_client, db):
    r = admin_client.get("/api/admin/audit/legacy-key-candidates")
    assert r.status_code == 200
    assert r.json() == {"count": 0, "oldest": None, "newest": None}


def test_accept_requires_password_and_reason(admin_client, db, test_user, test_admin, monkeypatch):
    _customer_case(db, test_user, test_admin, monkeypatch)
    assert _accept(admin_client, password=None).status_code == 422
    assert _accept(admin_client, password="falschesPasswort1").status_code == 400
    assert _accept(admin_client, reason="kurz").status_code == 422
    assert _markers(db) == []


def test_accept_documents_and_clears_finding(admin_client, db, test_user, test_admin, monkeypatch):
    rows = _customer_case(db, test_user, test_admin, monkeypatch)
    r = _accept(admin_client)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["intact"]
    assert body["legacy_key_changed"] == 2
    assert sorted(body["legacy_key_changed_ids"]) == sorted(str(x.id) for x in rows)
    assert body["last_check"]["intact"]
    assert "current_password" not in r.text

    markers = _markers(db)
    assert len(markers) == 1
    marker = markers[0]
    assert marker.chain_seq is not None
    assert marker.time_entry_id is None
    assert marker.user_id == test_admin.id and marker.changed_by == test_admin.id
    assert marker.source == KEY_CHANGE_SOURCE
    assert audit_integrity.verify_row(marker)
    assert GOOD_REASON in marker.new_note
    assert set(parse_key_change_note(marker.new_note)) == {str(x.id) for x in rows}

    events = db.query(SecurityEvent).filter(
        SecurityEvent.tenant_id == T, SecurityEvent.event == "audit_legacy_key_accepted",
    ).all()
    assert len(events) == 1
    assert events[0].actor == f"user:{test_admin.id}"
    assert "2 Altzeile(n)" in events[0].detail

    again = _accept(admin_client)
    assert again.status_code == 400
    assert again.json()["detail"] == "Es gibt keine Altzeilen, die anerkannt werden können."

    with pytest.raises(audit_chain_service.ProtectedAuditRows):
        audit_chain_service.delete_rows(
            db, [marker], tenant_id=T, user_id=test_admin.id, changed_by=test_admin.id,
            source="manual", reason="Versuch",
        )
    db.rollback()


def test_accept_without_cutoff_is_400(admin_client, db, test_user, test_admin, monkeypatch):
    _customer_case(db, test_user, test_admin, monkeypatch, cutoff=None)
    assert admin_client.get("/api/admin/audit/legacy-key-candidates").json()["count"] == 0
    r = _accept(admin_client)
    assert r.status_code == 400
    assert _markers(db) == []


def test_mixed_findings_keep_v3_tampered(admin_client, db, test_user, test_admin, monkeypatch):
    _customer_case(db, test_user, test_admin, monkeypatch, n=1)
    v3 = _audit(db, test_user, test_admin)
    _seal(db)
    v3.new_note = "nachträglich geändert"
    db.commit()
    before = _verify(db)
    assert before["tampered"] == 2
    assert before["key_change_suspected"] is False
    assert len(audit_chain_service.legacy_key_candidates(db, T)) == 1

    r = _accept(admin_client)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["legacy_key_changed"] == 1
    assert body["tampered"] == 1
    assert body["tampered_ids"] == [str(v3.id)]
    assert not body["intact"]


def test_scrubbed_accepted_row_becomes_candidate_again(admin_client, db, test_user, test_admin, monkeypatch):
    rows = _customer_case(db, test_user, test_admin, monkeypatch, n=1)
    assert _accept(admin_client).status_code == 200
    assert audit_chain_service.legacy_key_candidates(db, T) == []
    audit_chain_service.set_notes(db, rows[0], None, "[anonymisiert]")
    db.commit()
    r = _verify(db)
    assert r["tampered"] == 1
    assert r["legacy_key_changed"] == 0
    cands = audit_chain_service.legacy_key_candidates(db, T)
    assert [c.id for c in cands] == [rows[0].id]


def test_purge_blocker_protects_accepting_admin(admin_client, db, test_user, test_admin, monkeypatch):
    _customer_case(db, test_user, test_admin, monkeypatch)
    assert _accept(admin_client).status_code == 200
    assert audit_chain_service.purge_blocker(db, DEFAULT_TENANT_ID, test_admin) is not None


def test_service_accept_raises_without_candidates(db, test_admin):
    with pytest.raises(ValueError, match="keine Altzeilen"):
        audit_chain_service.accept_legacy_key_rows(
            db, T, changed_by=test_admin.id, reason=GOOD_REASON)


# ── Final-Review: Zeitgrenze, Kettenzustand, Kettenende ─────────────────────

def _v2_current_key(db, row, when):
    """v2-Zeile, deren Pruefsumme unter dem AKTUELLEN Schluessel stimmt."""
    row.hash_version = None
    row.entry_ref = row.time_entry_id
    row.changed_by_ref = row.changed_by
    row.change_request_ref = row.change_request_id
    row.created_at = when
    row.row_hash = audit_integrity.compute_row_hash(row)
    db.commit()


def test_time_bound_excludes_rows_newer_than_a_verifying_v2_row(db, test_user, test_admin, monkeypatch):
    """Echter Schluesselwechsel: jede scheiternde v2-Zeile ist AELTER als jede
    v2-Zeile, die unter dem aktuellen Schluessel stimmt. Eine scheiternde Zeile
    hinter einer stimmenden ist veraendert, nie anerkennbar."""
    older = _audit(db, test_user, test_admin, time_entry_id=_entry(db, test_user).id)
    _foreign_key_v2(db, older, monkeypatch)  # 2026-01-01, alter Schluessel
    good = _audit(db, test_user, test_admin,
                  time_entry_id=_entry(db, test_user, date(2026, 1, 7)).id)
    _v2_current_key(db, good, datetime(2026, 1, 15, tzinfo=timezone.utc))
    newer = _audit(db, test_user, test_admin,
                   time_entry_id=_entry(db, test_user, date(2026, 1, 8)).id)
    _v2_current_key(db, newer, datetime(2026, 1, 20, tzinfo=timezone.utc))
    _set_legacy_cutoff(db, CUTOFF)
    _seal(db)
    newer.new_note = "nachträglich geändert"  # Manipulation nach dem Versiegeln
    db.commit()

    bound = audit_chain_service._key_change_bound(db, T)
    assert bound == audit_integrity.canonical_timestamp(good.created_at)
    cutoff = _cutoff(db)
    assert audit_chain_service._legacy_key_eligible(older, cutoff, bound)
    assert not audit_chain_service._legacy_key_eligible(newer, cutoff, bound)

    assert [c.id for c in audit_chain_service.legacy_key_candidates(db, T)] == [older.id]
    r = _verify(db)
    assert r["tampered"] == 2
    assert r["key_change_suspected"] is False

    # Ein Vermerk ueber die neuere Zeile hilft nicht
    _marker(db, test_admin, [(str(older.id), audit_integrity.v2_fingerprint(older)),
                             (str(newer.id), audit_integrity.v2_fingerprint(newer))])
    _seal(db)
    r = _verify(db)
    assert r["legacy_key_changed"] == 1
    assert r["tampered_ids"] == [str(newer.id)]


def test_key_change_bound_none_without_verifying_v2_rows(db, test_user, test_admin, monkeypatch):
    _legacy_row(db, test_user, test_admin, monkeypatch)
    assert audit_chain_service._key_change_bound(db, T) is None


def test_suspected_requires_intact_linking(db, test_user, test_admin, monkeypatch):
    """Die Karte sagt „Verkettung in Ordnung“ — also nur ohne fehlende Glieder."""
    _legacy_row(db, test_user, test_admin, monkeypatch)
    a = _audit(db, test_user, test_admin)
    _audit(db, test_user, test_admin)
    _seal(db)
    assert _verify(db)["key_change_suspected"] is True
    db.delete(a)
    db.commit()
    r = _verify(db)
    assert r["missing_links"] == 1
    assert r["key_change_suspected"] is False


def test_suspected_requires_head_ok(db, test_user, test_admin, monkeypatch):
    _legacy_row(db, test_user, test_admin, monkeypatch)
    head = db.query(SystemSetting).filter(
        SystemSetting.key == audit_chain_service.HEAD_SETTING_KEY,
        SystemSetting.tenant_id == T).one()
    head.value = "1:kaputt:kaputt"
    db.commit()
    r = _verify(db)
    assert r["head_ok"] is False
    assert r["key_change_suspected"] is False


def test_accept_with_broken_chain_end_is_409(admin_client, db, test_user, test_admin, monkeypatch):
    _customer_case(db, test_user, test_admin, monkeypatch, n=1)
    head = db.query(SystemSetting).filter(
        SystemSetting.key == audit_chain_service.HEAD_SETTING_KEY,
        SystemSetting.tenant_id == T).one()
    head.value = "1:kaputt:kaputt"
    db.commit()
    r = _accept(admin_client)
    assert r.status_code == 409, r.text
    assert r.json()["detail"] == (
        "Das Kettenende fehlt oder stimmt nicht. Bitte zuerst das Kettenende neu setzen.")
    assert _markers(db) == []


def test_rows_behind_the_oldest_hashed_row_are_eligible(db, test_user, test_admin, monkeypatch):
    """Kundenfall 2026-12-15 (69 Zeilen, keine Schaltflaeche): Migration 076
    legt die Grenze auf die AELTESTE gehashte Zeile. Alle weiteren Altzeilen
    liegen dahinter und muessen ebenso anerkennbar sein."""
    rows = []
    for i in range(3):
        row = _audit(db, test_user, test_admin,
                     time_entry_id=_entry(db, test_user, date(2026, 1, 6 + i)).id)
        _foreign_key_v2(db, row, monkeypatch, when=OLD + timedelta(days=i))
        rows.append(row)
    _set_legacy_cutoff(db, min(r.created_at for r in rows))  # wie LEGACY_CUTOFF_SQL
    _seal(db)

    cutoff = _cutoff(db)
    assert all(audit_chain_service._legacy_key_eligible(r, cutoff, None) for r in rows)
    result = _verify(db)
    assert result["tampered"] == 3
    assert result["key_change_suspected"] is True
    assert [c.id for c in audit_chain_service.legacy_key_candidates(db, T)] == [r.id for r in rows]
