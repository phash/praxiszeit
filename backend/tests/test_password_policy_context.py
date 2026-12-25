"""Audit 2026-12, Runde 2: Passwortregel.

- R2-E2-06: Namensbestandteile (≥ 4 Zeichen, Normalform) werden auch als TEIL
  eines Passworts erkannt; kürzere bleiben bei der Gleichheitsprüfung.
  NFKC wirkt nur beim Vergleich, nie auf den gespeicherten Hash.
- R2-F-03: ``practice_name`` schluckt keine Datenbankfehler (eine gescheiterte
  Abfrage hätte auf PostgreSQL die Transaktion abgebrochen und der
  Folge-Schreibvorgang wäre mit einem verdeckten Fehler gescheitert).
"""
import uuid

import pytest

from app.core import password_policy as pp
from app.services import auth_service

CTX = pp.context_for("pschulz", "Petra", "Schulz", "petra.schulz@praxis.invalid",
                     "Praxis am Lindenplatz")


@pytest.mark.parametrize("pw", [
    "Petra-Schulz-77",        # Vor- und Nachname
    "Meine-Petra-Wolke9",     # Vorname mitten im Satz
    "Wolkenschulz2026",       # Nachname angehängt
    "pschulz@X1yQwert",       # Benutzername + Anhang
    "5chulz-Kartei-73x",      # Ersatzziffer
    "Kartei-SCHULZ-73a",      # Großschreibung
    "Kartei-Ｓｃｈｕｌｚ-73a",  # Vollbreite (NFKC)
    "Lindenplatz-Wolke-9A",   # Praxisname
])
def test_name_contained_in_password_is_rejected(pw):
    assert pp.password_rule_error(pw, CTX) == pp.COMMON_DETAIL


@pytest.mark.parametrize("pw", ["KorrektPferdBatterie9", "Kartei-Wolke-73Abend"])
def test_passphrase_without_names_still_passes(pw):
    assert pp.password_rule_error(pw, CTX) is None


def test_short_name_only_counts_as_whole_word():
    """Dreibuchstabige Namen („Ali“) nur als ganzes Wort — sonst fiele jedes
    Passwort mit „ali“ irgendwo heraus."""
    ctx = pp.context_for("ali.k", "Ali", "Kaya")
    assert pp.password_rule_error("Ali-2026!!!", ctx) == pp.COMMON_DETAIL
    assert pp.password_rule_error("Kalinka-Wolke-73", ctx) is None


def test_username_with_digits_contained_is_rejected():
    ctx = pp.context_for("mk2024", "Mia", "Ko")
    assert pp.password_rule_error("Xy-mk2024-Abend9", ctx) == pp.COMMON_DETAIL


def test_hash_uses_the_password_as_typed():
    """NFKC nur beim Listenvergleich: die vollbreite Form ist ein anderes
    Passwort als die schmale und wird nie still umgeschrieben."""
    wide = "Ｋartei-Wolke-73Abend"
    h = auth_service.hash_password(wide)
    assert auth_service.verify_password(wide, h)
    assert not auth_service.verify_password("Kartei-Wolke-73Abend", h)


# ------------------------------------------------------------------ R2-F-03

class _BrokenQuery:
    def __init__(self, exc):
        self.exc = exc

    def query(self, *_a, **_k):
        raise self.exc


def test_practice_name_does_not_swallow_db_errors():
    from sqlalchemy.exc import OperationalError

    with pytest.raises(OperationalError):
        pp.practice_name(_BrokenQuery(OperationalError("SELECT", {}, Exception("weg"))), uuid.uuid4())


def test_practice_name_display_error_is_not_fatal(db, monkeypatch):
    from app.services import practice_name_service
    from tests.conftest import DEFAULT_TENANT_ID

    def boom(_tenant):
        raise RuntimeError("Anzeige kaputt")

    monkeypatch.setattr(practice_name_service, "practice_display_name", boom)
    assert pp.practice_name(db, DEFAULT_TENANT_ID) is None


def test_practice_name_normal(db):
    from tests.conftest import DEFAULT_TENANT_ID

    name = pp.practice_name(db, DEFAULT_TENANT_ID)
    assert name is None or isinstance(name, str)
