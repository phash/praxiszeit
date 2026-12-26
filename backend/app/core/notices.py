"""Einmalige Hinweise für Verwaltungskonten (Migration 082).

``users.last_seen_notice`` (``varchar(40)``) hält den Schlüssel des zuletzt
gesehenen Hinweises; ``POST /api/auth/notice/seen`` nimmt nur Schlüssel aus
dieser Positivliste an. Neuer Hinweis = neuer Schlüssel hier (≤ 40 Zeichen)
und im Frontend ``constants/notices.ts``.
"""

YEAR_GREETING_NOTICE_KEY = "jahresgruss-2026"

KNOWN_NOTICE_KEYS: frozenset[str] = frozenset({YEAR_GREETING_NOTICE_KEY})

NOTICE_KEY_MAX_LENGTH = 40
