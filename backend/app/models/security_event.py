"""#425: Ablage fuer sicherheitsrelevante Vorgaenge (Art. 5 Abs. 2 DSGVO).

Bewusst getrennt von ``time_entry_audit_logs``: das ist die §16-Domaene und
ueber ``row_hash`` (#121) manipulationsgeschuetzt — dort gehoert kein
Passwort-Reset hinein. Bewusst auch nicht das rotierende Anwendungsprotokoll:
ein Nachweis, der nach ein paar Wochen weg ist, ist keiner.

``tenant_id`` darf NULL sein (Vorgang ohne Mandantenbezug). ``actor`` beschreibt,
WER gehandelt hat, auch wenn das kein Anwendungskonto war — beim
Kommandozeilen-Reset z. B. ``cli:root@<host>``.
"""
from sqlalchemy import Column, String, Text, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
import uuid

from app.database import Base

# Ereignis-Kennungen. String(50) — laenger schneidet PostgreSQL beim INSERT hart
# ab (dieselbe Falle wie time_entry_audit_logs.source, dort real passiert).
EVENT_ADMIN_PASSWORD_RESET = "admin_password_reset_cli"
EVENT_TOTP_DISABLED = "totp_disabled_cli"
# #489: Kontovorgaenge, die eine Praxis aus ihrer Verwaltung aussperren koennen.
# Bisher stand nur ``users.deactivated_at`` da — wer gehandelt hatte, nirgends.
EVENT_USER_REACTIVATED_CLI = "user_reactivated_cli"
EVENT_USER_DEACTIVATED = "user_deactivated"
EVENT_USER_REACTIVATED = "user_reactivated"
EVENT_USER_ROLE_CHANGED = "user_role_changed"
EVENT_ADMIN_SET_PASSWORD = "admin_set_password"
# Sicherheits-Review 2026-10: Selbstbedienung am zweiten Faktor (Profil).
EVENT_TOTP_ENABLED = "totp_enabled"
EVENT_TOTP_DISABLED_SELF = "totp_disabled"
# #537: Pruefung des Aenderungsprotokolls (audit_chain_service).
EVENT_AUDIT_INTEGRITY_FAILED = "audit_integrity_failed"
EVENT_AUDIT_CHAIN_REANCHORED = "audit_chain_reanchored"
# #595: v2-Altzeilen nach einem Schluesselwechsel (SECRET_KEY) anerkannt.
EVENT_AUDIT_LEGACY_KEY_ACCEPTED = "audit_legacy_key_accepted"
# Audit 2026-11-07 (#543): Konten, Anmeldung und Datenbank-Sicherungen.
EVENT_USER_CREATED = "user_created"                  # S1-03, detail nennt die Rolle
EVENT_USERNAME_CHANGED = "username_changed"          # S1-03
EVENT_TOTP_FAILED = "totp_failed"                    # S1-04, falscher 2FA-Code
EVENT_TOTP_LOCKED = "totp_locked"                    # S1-04, Obergrenze erreicht
EVENT_PASSWORD_CHECK_LOCKOUT = "password_check_lockout"  # S1-06, Sitzungen beendet
EVENT_TOTP_RESET_BY_ADMIN = "totp_reset_by_admin"    # S1-09
EVENT_BACKUP_CREATED = "backup_created"              # S1-02
EVENT_BACKUP_DOWNLOADED = "backup_downloaded"        # S1-02
EVENT_BACKUP_DELETED = "backup_deleted"              # S1-02
EVENT_BACKUP_CONFIG_CHANGED = "backup_config_changed"  # S1-02
# Review 2026-11-11 (user-20): Ausblenden/Einblenden aus Berichten und Uebersichten.
EVENT_USER_HIDDEN = "user_hidden"
EVENT_USER_SHOWN = "user_shown"
# Kundenfall 2026-11-15 (Log-Audit 12): Login-Sperre nach zu vielen falschen
# Passwoertern/2FA-Codes — bisher nur im Dienstprotokoll, die Verwaltung sah sie nie.
EVENT_ACCOUNT_LOCKED = "account_locked"


class SecurityEvent(Base):
    __tablename__ = "security_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=True, index=True)
    event = Column(String(50), nullable=False, index=True)
    # ON DELETE SET NULL: eine Protokollzeile darf den Art.-17-Hard-Delete eines
    # Nutzers niemals blockieren (siehe purge_user; bei #305 real passiert).
    subject_user_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    actor = Column(String(200), nullable=False)
    detail = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    def __repr__(self):
        return f"<SecurityEvent(event={self.event}, actor={self.actor}, at={self.created_at})>"
