"""Audit 2026-12 (R1-E2-01/02/03): JEDE Route mit Rumpf, Query oder Datum —
aus der OpenAPI der echten App erzeugt — antwortet auf NUL-Zeichen,
nicht-endliche Zahlen und Datumswerte am Rand nie mit HTTP 500.

Läufe je Route:

- ``outside``: NUL in jeder Zeichenkette, NaN in jeder Zahl, 9999-12-31 bzw.
  0001-01-01 in jedem Datum, 9999 in jeder Ganzzahl der Query.
- ``edge``: Datumswerte genau an der zulässigen Grenze (01.01.1900 bzw.
  31.12.2100), sonst plausible Werte → darf alles sein außer 5xx (die
  Rechnungen dahinter laufen an der Grenze nicht über).
- ``surrogate`` / ``wrongtype`` (Runde 2): ein einzelnes UTF-16-Surrogat in
  jeder Zeichenkette des Rumpfs bzw. ein Objekt statt jeder Zeichenkette.

Ausgenommen sind Routen mit Außenwirkung (Update-Prüfung, Problem melden,
Zahlungsdienst, Sicherungen = pg_dump), Datei-Uploads und SaaS-/Superadmin-Pfade.
"""
import json
import uuid

import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.middleware.auth import get_current_user

_SKIP_PREFIXES = (
    "/metrics", "/api/admin/updates", "/api/feedback", "/api/public", "/api/billing",
    "/api/webhooks", "/api/superadmin", "/api/tenant", "/api/admin/backups",
    "/api/admin/import/preview", "/api/auth/profile-picture", "/api/auth/logout",
    "/api/auth/refresh",
)


def _operations():
    from app.main import app

    spec = app.openapi()
    ops = []
    for path, methods in spec["paths"].items():
        if not path.startswith("/api") or path.startswith(_SKIP_PREFIXES):
            continue
        for method, op in methods.items():
            ops.append((method.upper(), path, op))
    return spec, ops


_SPEC, _OPS = _operations()


def _resolve(schema):
    while "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[-1]
        schema = _SPEC["components"]["schemas"][name]
    if "allOf" in schema:
        merged = {}
        for part in schema["allOf"]:
            merged.update(_resolve(part))
        return merged
    for key in ("anyOf", "oneOf"):
        if key in schema:
            options = [s for s in schema[key] if s.get("type") != "null"]
            return _resolve(options[0]) if options else {"type": "null"}
    return schema


def _value(schema, mode, date_value, depth=0):
    schema = _resolve(schema)
    if depth > 6:
        return None
    if "enum" in schema:
        return schema["enum"][0]
    typ = schema.get("type")
    fmt = schema.get("format")
    if typ == "string":
        if fmt == "date":
            return date_value
        if fmt == "date-time":
            return f"{date_value}T08:00:00"
        if fmt == "time":
            return "08:00"
        if fmt == "uuid":
            return str(uuid.uuid4())
        if mode == "outside":
            return "x\u0000y"
        if mode == "surrogate":
            return "x\ud800y"
        if mode == "wrongtype":
            return {"a": 1}
        return "Probe Text"
    if typ in ("integer", "number"):
        if mode == "outside" and typ == "number":
            return float("nan")
        lo = schema.get("minimum", schema.get("exclusiveMinimum"))
        return lo if lo is not None else 1
    if typ == "boolean":
        return False
    if typ == "array":
        n = schema.get("minItems", 0)
        return [_value(schema.get("items", {}), mode, date_value, depth + 1) for _ in range(n)]
    if typ == "object" or "properties" in schema:
        return {
            name: _value(sub, mode, date_value, depth + 1)
            for name, sub in schema.get("properties", {}).items()
        }
    return None


def _query_value(param, mode, date_value):
    name = param["name"]
    schema = _resolve(param.get("schema", {}))
    if name == "month" and schema.get("type") != "integer":
        return date_value[:7]
    if schema.get("format") == "date" or "date" in name or name in ("week_start", "before"):
        return date_value
    if schema.get("type") == "integer":
        if mode == "outside":
            return 9999
        return schema.get("maximum", schema.get("minimum", 1))
    if schema.get("type") == "boolean":
        return "false"
    if "enum" in schema:
        return schema["enum"][0]
    return "x\u0000" if mode == "outside" else "x"


def _path_value(name, user_id):
    if name == "user_id":
        return str(user_id)
    if name == "year":
        return "2026"
    if name in ("key", "filename"):
        return "x"
    return str(uuid.uuid4())


_VARIANTS = (("outside", "9999-12-31"), ("outside", "0001-01-01"),
             ("edge", "2100-12-31"), ("edge", "1900-01-01"),
             # Runde 2 (R2-E2-02/03): einzelnes UTF-16-Surrogat in jeder Zeichenkette
             # bzw. ein Objekt statt jeder Zeichenkette (z. B. E-Mail) — nie 500.
             ("surrogate", "2026-03-02"), ("wrongtype", "2026-03-02"))


def _cases():
    for method, path, op in _OPS:
        has_body = "requestBody" in op and "application/json" in op["requestBody"].get("content", {})
        has_query = any(p["in"] == "query" for p in op.get("parameters", []))
        if has_body or has_query:
            yield pytest.param(method, path, op, id=f"{method} {path}")


@pytest.fixture
def client_for(db, test_admin, test_user):
    from app.core.limiter import limiter
    from app.main import app

    was = limiter.enabled
    limiter.enabled = False

    def od():
        yield db

    app.dependency_overrides[get_db] = od

    def make(user):
        app.dependency_overrides[get_current_user] = lambda: user
        return TestClient(app, raise_server_exceptions=False)

    yield make
    limiter.enabled = was
    app.dependency_overrides.clear()


@pytest.mark.parametrize("method,path,op", list(_cases()))
def test_route_never_500(client_for, test_admin, test_user, method, path, op):
    url = path
    for p in op.get("parameters", []):
        if p["in"] == "path":
            url = url.replace("{" + p["name"] + "}", _path_value(p["name"], test_user.id))
    users = [test_admin] if path.startswith("/api/admin") else [test_admin, test_user]
    failures = []
    for mode, date_value in _VARIANTS:
        params = {
            p["name"]: _query_value(p, mode, date_value)
            for p in op.get("parameters", []) if p["in"] == "query"
        }
        kwargs = {"params": params}
        content = op.get("requestBody", {}).get("content", {})
        if "application/json" in content:
            body = _value(content["application/json"]["schema"], mode, date_value)
            kwargs["content"] = json.dumps(body, allow_nan=True)
            kwargs["headers"] = {"Content-Type": "application/json"}
        for user in users:
            r = client_for(user).request(method, url, **kwargs)
            if r.status_code >= 500:
                failures.append((mode, date_value, user.username, r.status_code, r.text[:300]))
    assert not failures, (method, url, failures)


# Runde 3 (R3-E2-01): Seitenparameter (limit/skip/offset/page …) brauchen eine
# Unter- UND Obergrenze — sonst landet ein negativer Wert als LIMIT/OFFSET in
# der Datenbank (PostgreSQL: 500; SQLite nimmt LIMIT -1 still hin, daher
# zusätzlich die Prüfung über die OpenAPI).
_PAGING_NAMES = ("limit", "skip", "offset", "page", "per_page", "page_size")


def _paging_cases():
    for method, path, op in _OPS:
        names = [p["name"] for p in op.get("parameters", [])
                 if p["in"] == "query" and p["name"] in _PAGING_NAMES]
        if names:
            yield pytest.param(method, path, op, names, id=f"{method} {path}")


def test_paging_params_have_bounds():
    missing = []
    for method, path, op in _OPS:
        for p in op.get("parameters", []):
            if p["in"] != "query" or p["name"] not in _PAGING_NAMES:
                continue
            schema = _resolve(p.get("schema", {}))
            if "minimum" not in schema or "maximum" not in schema:
                missing.append(f"{method} {path} {p['name']}")
    assert not missing, missing


@pytest.mark.parametrize("method,path,op,names", list(_paging_cases()))
def test_paging_out_of_range_is_422(client_for, test_admin, method, path, op, names):
    url = path
    for p in op.get("parameters", []):
        if p["in"] == "path":
            url = url.replace("{" + p["name"] + "}", _path_value(p["name"], test_admin.id))
    for name in names:
        for bad in (-1, 10**12):
            r = client_for(test_admin).request(method, url, params={name: bad})
            assert r.status_code == 422, (method, url, name, bad, r.status_code, r.text[:200])
