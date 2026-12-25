"""Audit 2026-12 Runde 3 (R3-E2-03): EINE E-Mail-Regel für Anlegen
(``UserCreate``), Verwaltung (``PUT /admin/users/{id}``) und Profil
(``PUT /auth/profile``).

On-prem ist die Adresse rein informativ (Versand nur im SaaS-Betrieb), deshalb
bewusst locker: Form ``name@domain`` nach dem Muster von HTML
``<input type="email">`` (WHATWG), zusätzlich Umlaute. Interne Domains
(``praxis.local`` = Vorgabe der Installer, ``.lan``, ein einzelner Rechnername)
sind gültig, es gibt keine DNS- oder Zustellbarkeitsprüfung. Längen nach
RFC 5321 (Adresse 254, lokaler Teil 64, Domain 253, Label 63).

Bestandsadressen werden nie nachträglich abgelehnt: Verwaltung und Profil
prüfen nur eine GEÄNDERTE Adresse.
"""
from __future__ import annotations

import re
from typing import Optional

EMAIL_FORMAT_DETAIL = (
    "Ungültiges E-Mail-Format. Erwartet wird eine Adresse der Form name@praxis.de "
    "(interne Adressen wie name@praxis.local sind erlaubt)."
)

_LOCAL = re.compile(r"[\w.!#$%&'*+/=?^`{|}~-]+")
_LABEL = re.compile(r"[^\W_](?:[\w-]{0,61}[^\W_])?")


def email_format_error(value) -> Optional[str]:
    """``None`` = gültig, sonst die deutsche Meldung. Erwartet den bereits
    getrimmten Wert; leere Werte entscheidet der Aufrufer (= keine Adresse)."""
    if not isinstance(value, str) or len(value) > 254 or value.count("@") != 1:
        return EMAIL_FORMAT_DETAIL
    local, domain = value.split("@")
    if not local or len(local) > 64 or not _LOCAL.fullmatch(local):
        return EMAIL_FORMAT_DETAIL
    if not domain or len(domain) > 253:
        return EMAIL_FORMAT_DETAIL
    if "_" in domain or not all(_LABEL.fullmatch(label) for label in domain.split(".")):
        return EMAIL_FORMAT_DETAIL
    return None


def normalize_email(value) -> Optional[str]:
    """Getrimmt; leer → ``None`` (keine Adresse). Andere Typen unverändert
    (die Prüfung lehnt sie ab)."""
    if isinstance(value, str):
        return value.strip() or None
    return value
