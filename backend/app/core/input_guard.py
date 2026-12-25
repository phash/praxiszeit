"""Audit 2026-12 (R1-E2-01/02/03): Eingaben, die keine Route verarbeiten kann,
zentral mit 422 beantworten statt mit HTTP 500.

Drei Klassen von Eingaben kamen bis in die Fachlogik bzw. in die Fehlerantwort
und endeten dort in einer unbehandelten Ausnahme (500 + ``error_logs``-Zeile,
teils ohne Anmeldung auslösbar):

1. **NUL-Zeichen** (U+0000) in Zeichenketten — PostgreSQL kann sie nicht
   speichern, psycopg2 wirft beim Binden ``ValueError``. SQLite nimmt sie
   klaglos an, deshalb prüft die Middleware selbst (Rumpf, Query, Pfad).
2. **Nicht-endliche Zahlen** (``NaN``, ``Infinity``, ``1e999``) im JSON —
   Pythons ``json`` nimmt sie an, und die 422-Antwort des Standardhandlers
   spiegelt den Wert in ``input`` zurück, dessen Serialisierung scheitert.
3. **Datumswerte am Rand des Kalenders** (Jahr 1 bzw. 9999) — jede
   Rechenschleife mit ``timedelta`` läuft dort über (``OverflowError``) oder
   baut ``date(10000, 1, 1)`` (``ValueError``).

Bausteine (alle in :func:`register_input_guards`):

- :class:`InputGuardMiddleware` (reines ASGI) lehnt 1.–3. vor jeder Route ab.
  NUL und einzelne UTF-16-Surrogate (Runde 2, R2-E2-03: nicht als UTF-8
  speicher- oder ausgebbar) prüft sie NACH dem Parsen in jeder Zeichenkette
  und jedem Schlüssel, gleich in welcher Kodierung der Rumpf kam.
  Datumsgrenze :data:`DATE_MIN`–:data:`DATE_MAX` für jede Zeichenkette, die
  genau wie ein Datum (``JJJJ-MM-TT``, optional mit Uhrzeit) oder ein Monat
  (``JJJJ-MM``) aussieht — aber nur unter einem Namen, der auf ein Datum deutet
  (:func:`is_date_key`, R2-F-02: eine Notiz oder Suche „0815-12“ ist kein
  Datum), sowie ohne Namen (Listen/Werte auf oberster Ebene, Schlüssel von
  Objekten). Typisierte Datumsfelder begrenzt zusätzlich ``PlausibleDate``.
  Andere Inhaltstypen (Datei-Uploads) bleiben unangetastet.
- :func:`validation_error_handler` ersetzt den FastAPI-Standardhandler:
  gleiches Format (``{"detail": [{"type", "loc", "msg", "ctx"?}]}``, das
  Frontend liest ``detail[].msg``), aber ohne ``input`` (spiegelte sonst auch
  Passwörter in falschem Typ zurück) und JSON-konform.
- :func:`value_error_handler` / :func:`overflow_error_handler` als Netz für
  Fälle, die an der Middleware vorbeikommen (etwa Formularfelder): nur die
  bekannten Meldungen werden 422, jede andere Ausnahme bleibt 500.

Protokoll: WARNING über den Logger ``app.core.input_guard`` (Methode + Route),
nie der Eingabewert und nie nach ``error_logs`` (gleicher Grund wie
``app.core.db_errors``: Scanner-Lärm gehört nicht auf die Admin-Fehlerseite).
"""
from __future__ import annotations

import json
import logging
import math
import re
from datetime import date
from urllib.parse import parse_qsl

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

# EINE Grenze für alle Datumseingaben. 1900 statt 2000: Eintrittsdaten
# langjährig Beschäftigter dürfen vor 2000 liegen; 2100 = Obergrenze aller
# ``year``-Parameter. Beide Ränder liegen weit genug vom Kalenderende entfernt,
# dass keine Rechnung (24-Wochen-Fenster, Wochen-/Jahresschleifen) überläuft.
DATE_MIN = date(1900, 1, 1)
DATE_MAX = date(2100, 12, 31)

NUL_DETAIL = "Die Eingabe enthält ein unzulässiges Steuerzeichen."
UNICODE_DETAIL = "Die Eingabe enthält ein ungültiges Zeichen."
NON_FINITE_DETAIL = "Die Eingabe enthält eine ungültige Zahl."
DATE_RANGE_DETAIL = (
    f"Datum außerhalb des zulässigen Bereichs "
    f"({DATE_MIN.strftime('%d.%m.%Y')}–{DATE_MAX.strftime('%d.%m.%Y')})."
)

# ``JJJJ-MM`` bzw. ``JJJJ-MM-TT`` am Anfang, danach höchstens eine Uhrzeit.
_DATE_LIKE = re.compile(r"^([+-]?\d{4,6})-(\d{2})(?:-(\d{2})(?:[Tt ][0-9:.+\-Zz]*)?)?$")

# Ein ``\u0000`` im JSON-Text — nur, wenn der Rückstrich davor nicht selbst
# maskiert ist (``\\u0000`` ist der harmlose Text „\u0000").
_JSON_NUL = re.compile(rb"(?<!\\)(?:\\\\)*\\u0000")

# Einzelne (unpaarige) UTF-16-Surrogate — nur über ``\\uD800``-Escapes im JSON
# erzeugbar, nicht als UTF-8 kodierbar (``UnicodeEncodeError`` beim Speichern
# oder beim Ausgeben einer Meldung, die die Eingabe zitiert).
_SURROGATE = re.compile("[\ud800-\udfff]")

# R2-F-02: Namensbestandteile (getrennt an ``_``, ``-`` und Groß-/Kleinschreibung),
# die auf ein Datum oder einen Monat deuten. Lieber einer zu viel — ein
# zusätzlicher Name macht die Prüfung nur strenger.
_DATE_TOKENS = frozenset({
    "date", "dates", "day", "days", "month", "months", "week", "weeks", "year", "years",
    "from", "to", "until", "since", "before", "after", "start", "end", "begin",
    "deadline", "monday", "effective", "valid", "anchor", "period", "cutoff", "at", "on",
})
# Freitext-Namen: dort ist ein „Datum" Teil des Textes, nie eine Datumseingabe.
_FREE_TEXT_TOKENS = frozenset({
    "note", "notes", "reason", "search", "q", "query", "description", "name", "label",
    "comment", "title", "department", "message", "text",
})
_KEY_TOKEN = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+")

_BODY_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def date_in_range(value: date) -> bool:
    """DIE Prüfung für Schemas (:data:`app.schemas.validators.PlausibleDate`)."""
    return DATE_MIN <= value <= DATE_MAX


def _year_out_of_range(text: str) -> bool:
    m = _DATE_LIKE.match(text)
    if not m:
        return False
    try:
        year = int(m.group(1))
    except ValueError:  # pragma: no cover — die Regex erlaubt nur Ziffern
        return False
    return not (DATE_MIN.year <= year <= DATE_MAX.year)


class _Reject(Exception):
    def __init__(self, kind: str, loc: str, detail: str):
        super().__init__(detail)
        self.kind = kind
        self.loc = loc
        self.detail = detail


def _reject_constant(name: str):
    raise _Reject("non_finite", "body", NON_FINITE_DETAIL)


def _parse_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):  # 1e999 → inf
        raise _Reject("non_finite", "body", NON_FINITE_DETAIL)
    return value


def is_date_key(name: str | None) -> bool:
    """True, wenn ein Feld-/Parametername auf ein Datum deutet (R2-F-02).

    Freitext-Namen (``note``, ``*_reason``, ``search``, ``*_name`` …) nie;
    Passwortfelder nie (ein Passwort darf wie ein Datum aussehen und muss bis
    zur Passwortprüfung kommen). Wächter ``test_input_guard_surrogates_dates`` prüft, dass
    jeder Datumsname der App darunter fällt."""
    if not name:
        return False
    if "password" in name.lower():
        return False
    tokens = {t.lower() for t in _KEY_TOKEN.findall(name)}
    if tokens & _FREE_TEXT_TOKENS:
        return False
    return bool(tokens & _DATE_TOKENS) or "date" in name.lower()


def _walk_strings(obj):
    """``(name, text)`` für jede Zeichenkette des Rumpfs — Werte UND Schlüssel,
    in jeder Tiefe (iterativ, ohne Rekursionsgrenze). ``name`` ist der
    Schlüssel, unter dem der Wert steht (Listen erben ihn); Schlüssel selbst
    und Werte ohne Namen kommen mit ``None``."""
    stack = [(None, obj)]
    while stack:
        name, node = stack.pop()
        if isinstance(node, str):
            yield name, node
        elif isinstance(node, dict):
            for k, v in node.items():
                yield None, k
                stack.append((k, v))
        elif isinstance(node, list):
            for v in node:
                stack.append((name, v))


def _date_checked(name: str | None) -> bool:
    if name is None:
        return True
    return is_date_key(name)


def check_query_and_path(path: str, query_string: bytes) -> None:
    """Wirft :class:`_Reject` für NUL bzw. ein Datum außerhalb der Grenze."""
    # ``scope["path"]`` ist schon dekodiert: ``%00`` steht hier als U+0000.
    if "\x00" in path:
        raise _Reject("nul", "path", NUL_DETAIL)
    if _SURROGATE.search(path):
        raise _Reject("unicode", "path", UNICODE_DETAIL)
    if not query_string:
        return
    raw = query_string.decode("latin-1")
    if "%00" in raw or "\x00" in raw:
        raise _Reject("nul", "query", NUL_DETAIL)
    for key, value in parse_qsl(raw, keep_blank_values=True):
        if "\x00" in key or "\x00" in value:  # pragma: no cover — oben abgefangen
            raise _Reject("nul", "query", NUL_DETAIL)
        if _SURROGATE.search(key) or _SURROGATE.search(value):
            raise _Reject("unicode", "query", UNICODE_DETAIL)
        # R2-F-02: nur Parameter mit Datumsnamen (``month``, ``date_from`` …);
        # eine Suche „0815-12" ist kein Datum.
        if is_date_key(key) and _year_out_of_range(value.strip()):
            raise _Reject("date_range", "query", DATE_RANGE_DETAIL)


def check_json_body(body: bytes) -> None:
    """Wirft :class:`_Reject` für NUL, einzelne Surrogate, nicht-endliche
    Zahlen und Datumsränder.

    Kein gültiges JSON → nichts tun; die Route meldet den Syntaxfehler selbst.
    """
    if not body:
        return
    # Schneller Weg für den Normalfall (UTF-8); der Lauf über die geparsten
    # Zeichenketten unten erfasst auch UTF-16/32-kodierte Rümpfe (R2-E1-03).
    if _JSON_NUL.search(body):
        raise _Reject("nul", "body", NUL_DETAIL)
    try:
        parsed = json.loads(body, parse_constant=_reject_constant, parse_float=_parse_float)
    except _Reject:
        raise
    except Exception:  # noqa: BLE001 — kaputtes JSON beantwortet FastAPI
        return
    for name, text in _walk_strings(parsed):
        if "\x00" in text:
            raise _Reject("nul", "body", NUL_DETAIL)
        if _SURROGATE.search(text):
            raise _Reject("unicode", "body", UNICODE_DETAIL)
        if _date_checked(name) and _year_out_of_range(text):
            raise _Reject("date_range", "body", DATE_RANGE_DETAIL)


def _is_json(headers) -> bool:
    content_type = ""
    for name, value in headers:
        if name.lower() == b"content-type":
            content_type = value.decode("latin-1").split(";", 1)[0].strip().lower()
            break
    # FastAPI liest einen Rumpf OHNE Content-Type ebenfalls als JSON.
    return not content_type or content_type == "application/json" or content_type.endswith("+json")


def _rejection_response(rej: _Reject) -> JSONResponse:
    type_ = {
        "nul": "string_nul", "unicode": "string_unicode",
        "non_finite": "finite_number", "date_range": "date_range",
    }[rej.kind]
    return JSONResponse(
        status_code=422,
        content={"detail": [{"type": type_, "loc": [rej.loc], "msg": rej.detail}]},
    )


def _log(method: str, path: str, rej: _Reject) -> None:
    from app.core.db_errors import _CONTROL_CHARS

    logger.warning(
        "Eingabe abgelehnt (%s, %s) mit 422: %s %s",
        rej.kind, rej.loc, method or "-", _CONTROL_CHARS.sub(" ", path)[:200],
    )


class InputGuardMiddleware:
    """Reines ASGI: liest JSON-Rümpfe vollständig (die Größe begrenzt
    ``RequestSizeLimitMiddleware`` weiter außen) und reicht sie unverändert
    weiter."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        method = scope.get("method", "")
        path = scope.get("path", "")
        # Nur die API: SPA-Routen (nativer Betrieb) liefern immer die Seite aus.
        if not path.startswith("/api"):
            return await self.app(scope, receive, send)
        try:
            check_query_and_path(path, scope.get("query_string", b""))
        except _Reject as rej:
            _log(method, path, rej)
            return await _rejection_response(rej)(scope, receive, send)

        if method not in _BODY_METHODS or not _is_json(scope.get("headers", [])):
            return await self.app(scope, receive, send)

        chunks: list[bytes] = []
        disconnected = None
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                disconnected = message
                break
            chunks.append(message.get("body", b""))
            if not message.get("more_body", False):
                break
        body = b"".join(chunks)

        if disconnected is None:
            try:
                check_json_body(body)
            except _Reject as rej:
                _log(method, path, rej)
                return await _rejection_response(rej)(scope, receive, send)

        replayed = False

        async def replay():
            nonlocal replayed
            if not replayed:
                replayed = True
                if disconnected is not None:
                    return disconnected
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        return await self.app(scope, replay, send)


# ---------------------------------------------------------------------------
# Handler
# ---------------------------------------------------------------------------

def _finite(obj):
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    if isinstance(obj, dict):
        return {k: _finite(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_finite(v) for v in obj]
    return obj


async def validation_error_handler(request: Request, exc: RequestValidationError):
    errors = []
    for err in exc.errors():
        item = {k: v for k, v in err.items() if k not in ("input", "url")}
        # R1-C-06: Pydantic setzt vor jede Meldung eines eigenen Validators
        # „Value error, " — die (deutschen) Meldungen erscheinen ohne Präfix.
        if isinstance(item.get("msg"), str):
            item["msg"] = item["msg"].removeprefix("Value error, ")
        errors.append(item)
    return JSONResponse(status_code=422, content={"detail": _finite(jsonable_encoder(errors))})


_NUL_VALUE_ERROR = "NUL (0x00)"
_YEAR_OUT_OF_RANGE = re.compile(r"^year -?\d+ is out of range$")


def _route_label(request: Request) -> str:
    from app.core.db_errors import _route_of

    return _route_of(request)


async def value_error_handler(request: Request, exc: ValueError):
    text = str(exc)
    if _NUL_VALUE_ERROR in text:
        detail = NUL_DETAIL
    elif isinstance(exc, UnicodeEncodeError) and exc.reason == "surrogates not allowed":
        # Netz hinter der Middleware (R2-E2-03), etwa für Formularfelder.
        detail = UNICODE_DETAIL
    elif _YEAR_OUT_OF_RANGE.match(text):
        detail = DATE_RANGE_DETAIL
    else:
        # Jeder andere ValueError ist ein Programmfehler: weiter als 500.
        raise exc
    logger.warning("ValueError als 422 beantwortet: %s %s", getattr(request, "method", "-"), _route_label(request))
    return JSONResponse(status_code=422, content={"detail": detail})


async def overflow_error_handler(request: Request, exc: OverflowError):
    if "date value out of range" not in str(exc):
        raise exc
    logger.warning("OverflowError als 422 beantwortet: %s %s", getattr(request, "method", "-"), _route_label(request))
    return JSONResponse(status_code=422, content={"detail": DATE_RANGE_DETAIL})


def register_input_guards(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(ValueError, value_error_handler)
    app.add_exception_handler(OverflowError, overflow_error_handler)
    app.add_middleware(InputGuardMiddleware)
