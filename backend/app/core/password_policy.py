"""Passwortregel — EINE Stelle für alle Wege, die ein Passwort setzen.

Audit 2026-12 (R1-E1-02, OWASP ASVS 5.0 V6.2.4/6.2.11/6.2.12): zusätzlich zur
bisherigen Regel (mindestens :data:`MIN_LENGTH` Zeichen, Groß- und
Kleinbuchstabe, Ziffer) wird ein neues Passwort gegen eine eingebettete Liste
gängiger Passwörter und gegen naheliegende Wörter geprüft (Praxis, Monate,
Jahreszeiten, Wochentage, der eigene Name, Benutzername, Praxisname).

Geprüft wird die **Normalform**: Kleinschreibung (NFKC), Ziffern und
Sonderzeichen am Anfang und Ende entfernt, einfache Ersetzungen
(``@``→a, ``0``→o, ``3``→e, ``$``→s …) zurückgenommen — „Sommer2026!“,
„P@ssw0rt123“ und „Praxis-Zeit2026“ fallen also wie „sommer“, „passwort“,
„praxiszeit“ unter die Liste. Eine lange Passphrase bleibt erlaubt — außer
sie enthält den eigenen Namen, Benutzernamen, die E-Mail oder den Praxisnamen
(ab vier Zeichen, auch als Teil: „Petra-Schulz-77“). Die Normalform (NFKC)
dient nur dem Vergleich; gehasht wird das Passwort wie eingegeben.

Wirkung nur beim SETZEN (Anlegen, Passwort setzen durch die Verwaltung,
eigenes Passwort ändern, ``reset-admin-password``). Bestehende Passwörter
bleiben gültig; der Login prüft nichts davon.

Liste: ``app/core/data/common-passwords.txt`` — SecLists (MIT-Lizenz,
Copyright (c) 2018 Daniel Miessler): ``100k-most-used-passwords-NCSC.txt``
(die ersten 20 000) und ``German_common-password-list-top-10000.txt``,
kleingeschrieben, ohne Einträge mit weniger als vier Buchstaben. Neu
erzeugen: ``python3 tools/build-common-passwords.py`` (Kopf der Datei).

Zwilling im Frontend: ``frontend/src/utils/passwordRule.ts`` prüft nur Länge
und Zeichenklassen; die Liste bleibt serverseitig (der 422-Text wird
angezeigt).
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Optional

MIN_LENGTH = 10
# Obergrenze VOR jeder Normalisierung (ASVS 6.2.9 verlangt mindestens 64
# erlaubte Zeichen): die Rand-Ausdrücke laufen sonst bei sehr langen Eingaben
# quadratisch. Bestandspasswörter berührt das nicht (der Login prüft nichts).
MAX_LENGTH = 128

LENGTH_DETAIL = f"Passwort muss mindestens {MIN_LENGTH} Zeichen lang sein"
MAX_LENGTH_DETAIL = f"Passwort darf höchstens {MAX_LENGTH} Zeichen lang sein"
UPPER_DETAIL = "Passwort muss mindestens einen Grossbuchstaben enthalten"
LOWER_DETAIL = "Passwort muss mindestens einen Kleinbuchstaben enthalten"
DIGIT_DETAIL = "Passwort muss mindestens eine Ziffer enthalten"
COMMON_DETAIL = (
    "Dieses Passwort ist zu leicht zu erraten (gängiges Passwort oder "
    "naheliegendes Wort wie Praxis, Monat, Jahreszeit oder der eigene Name). "
    "Bitte ein anderes wählen — gut sind mehrere zufällige Wörter."
)

_DATA_FILE = Path(__file__).parent / "data" / "common-passwords.txt"

# Naheliegende Wörter (ASVS 6.2.11, dokumentierte Kontextliste).
CONTEXT_WORDS = frozenset({
    "praxis", "praxiszeit", "arztpraxis", "zahnarztpraxis", "praxisteam", "zeiterfassung",
    "stempeluhr", "arbeitszeit", "passwort", "password", "kennwort", "geheim", "admin",
    "administrator", "verwaltung", "willkommen", "welcome", "start", "startpasswort",
    "januar", "februar", "maerz", "märz", "april", "mai", "juni", "juli", "august",
    "september", "oktober", "november", "dezember",
    "january", "february", "march", "may", "june", "july", "october", "december",
    "fruehling", "frühling", "sommer", "herbst", "winter", "spring", "summer", "autumn",
    "montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag",
    "weihnachten", "ostern", "silvester",
})

_LEET = str.maketrans({
    "@": "a", "4": "a", "3": "e", "1": "i", "!": "i", "0": "o", "$": "s", "5": "s",
    "7": "t", "€": "e",
})
_SYMBOLS = str.maketrans({"@": "a", "$": "s", "€": "e"})
_EDGE = re.compile(r"^[\W\d_]+|[\W\d_]+$")
_EDGE_LOOSE = re.compile(r"^[a-zäöüß]{0,2}[\W\d_]+|[\W\d_]+[a-zäöüß]{0,2}$")
_NON_LETTERS = re.compile(r"[^a-zäöüß]")
_MIN_FORM = 4  # Listeneinträge: kürzere Formen wären zu allgemein
_MIN_CONTEXT_FORM = 3  # Kontextwörter: auch kurze Namen und „Mai“
_MIN_SUBSTRING_FORM = 4  # Kontextwörter als Teil des Passworts: erst ab vier Zeichen


def _lower(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip().lower()


def normal_forms(text: str, min_len: int = _MIN_FORM) -> set[str]:
    """Normalformen eines Passworts bzw. Listeneintrags (mindestens ``min_len`` Zeichen)."""
    low = _lower(text[:MAX_LENGTH])
    forms = {low}
    # Zwei Wege: Ränder zuerst (Sommer2026! → sommer) und Ersatzsymbole zuerst
    # ($ommer2026! → sommer — sonst fiele das „$“ mit dem Rand weg).
    # Dazu je ein Weg ohne ein bis zwei angehängte Buchstaben hinter Ziffern
    # (Passwort123a → passwort).
    for start in (low, low.translate(_SYMBOLS)):
        for edge in (_EDGE, _EDGE_LOOSE):
            base = edge.sub("", start)
            leet = base.translate(_LEET)
            forms |= {base, leet, _NON_LETTERS.sub("", leet)}
    return {f for f in forms if len(f) >= min_len}


@lru_cache(maxsize=1)
def _common_forms() -> frozenset[str]:
    forms: set[str] = set(CONTEXT_WORDS)
    with _DATA_FILE.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            forms |= normal_forms(line)
    return frozenset(forms)


def common_list_size() -> int:
    """Anzahl der Listeneinträge (ohne Kopfzeilen) — für Tests/Diagnose."""
    with _DATA_FILE.open(encoding="utf-8") as fh:
        return sum(1 for line in fh if line.strip() and not line.startswith("#"))


def context_for(*values: Optional[str]) -> list[str]:
    """Kontextwörter aus Benutzername, Namen, E-Mail und Praxisname.

    Mehrteilige Werte („Petra Schulz“, „Praxis Dr. Muster“) gehen als Ganzes
    und je Wort ein; die E-Mail mit dem Teil vor dem ``@``."""
    out: list[str] = []
    for value in values:
        if not value:
            continue
        text = str(value)[:MAX_LENGTH]
        if "@" in text:
            text = text.split("@", 1)[0]
        out.append(text)
        out.extend(re.split(r"[\s.\-_]+", text))
    return [w for w in out if len(w.strip()) >= 3]


def user_context(user, practice_name: Optional[str] = None) -> list[str]:
    return context_for(
        getattr(user, "username", None), getattr(user, "first_name", None),
        getattr(user, "last_name", None), getattr(user, "email", None), practice_name,
    )


def practice_name(db, tenant_id) -> Optional[str]:
    """Praxisname des Mandanten (wie auf Ausdrucken), ``None`` wenn unbekannt."""
    if db is None or tenant_id is None:
        return None
    from app.models.tenant import Tenant
    from app.services import practice_name_service

    # Audit 2026-12 (R2-F-03): Datenbankfehler gehen hoch — ein geschluckter
    # Fehler ließe auf PostgreSQL eine abgebrochene Transaktion zurück, an der
    # der folgende Schreibvorgang mit einem verdeckten Fehler scheitert.
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    try:
        return practice_name_service.practice_display_name(tenant)
    except Exception:  # noqa: BLE001 — Anzeige-Kontext ist Zusatz, nie Grund für einen 500
        return None


def context_for_user(db, user, tenant_id=None) -> list[str]:
    """Kontextwörter einer Person samt Praxisname ihres Mandanten."""
    tid = tenant_id if tenant_id is not None else getattr(user, "tenant_id", None)
    return user_context(user, practice_name(db, tid))


def password_rule_error(password: str, context: Iterable[str] = ()) -> Optional[str]:
    """``None`` = Passwort erfüllt die Regel, sonst die deutsche Meldung."""
    if len(password) < MIN_LENGTH:
        return LENGTH_DETAIL
    if len(password) > MAX_LENGTH:
        return MAX_LENGTH_DETAIL
    if not re.search(r"[A-Z]", password):
        return UPPER_DETAIL
    if not re.search(r"[a-z]", password):
        return LOWER_DETAIL
    if not re.search(r"[0-9]", password):
        return DIGIT_DETAIL
    if normal_forms(password) & _common_forms():
        return COMMON_DETAIL
    short_forms = normal_forms(password, _MIN_CONTEXT_FORM)
    ctx: set[str] = set(CONTEXT_WORDS)
    for word in context:
        ctx |= normal_forms(word, _MIN_CONTEXT_FORM)
    if short_forms & ctx:
        return COMMON_DETAIL
    # Audit 2026-12 (R2-E2-06): Name, Benutzername, E-Mail und Praxisname auch
    # als TEIL des Passworts („Petra-Schulz-77“), ab vier Zeichen.
    haystack = _haystack(password)
    for word in context:
        for form in _substring_forms(word):
            if any(form in h for h in haystack):
                return COMMON_DETAIL
    return None


def _haystack(password: str) -> set[str]:
    low = _lower(password[:MAX_LENGTH])
    return normal_forms(password, 1) | {low.translate(_LEET), low.translate(_SYMBOLS).translate(_LEET)}


def _substring_forms(word: str) -> set[str]:
    """Formen eines Kontextworts für die Teilstring-Prüfung (mindestens
    :data:`_MIN_SUBSTRING_FORM` Zeichen; ohne die Nur-Buchstaben-Form, die bei
    Benutzernamen mit Ziffern zu allgemein würde)."""
    low = _lower(str(word)[:MAX_LENGTH])
    forms = set()
    for start in (low, low.translate(_SYMBOLS)):
        base = _EDGE.sub("", start)
        forms |= {start, base, base.translate(_LEET)}
    return {f for f in forms if len(f) >= _MIN_SUBSTRING_FORM}


def validate_password(password: str, context: Iterable[str] = ()) -> str:
    """Wie :func:`password_rule_error`, wirft ``ValueError`` (Pydantic → 422)."""
    error = password_rule_error(password, context)
    if error:
        raise ValueError(error)
    return password
