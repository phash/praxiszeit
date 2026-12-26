"""Dünner API-Client für den Treiber (get/post/put/delete) über den FastAPI-TestClient im selben
Prozess. Je Konto ein eigener TestClient (eigene Cookies, sonst überschreibt die Anmeldung einer
Person das CSRF-Cookie der Verwaltung). Der Referenzrechner importiert ihn nie."""


class ApiError(Exception):
    def __init__(self, status, body, method, path):
        super().__init__(f"{method} {path} -> {status}: {str(body)[:400]}")
        self.status = status
        self.body = body


class TestClientApi:
    __test__ = False      # kein pytest-Testklasse

    def __init__(self, client, username, password):
        self.c = client
        self.calls = 0
        self.log = None
        self.username, self.password = username, password
        self.login()

    def login(self):
        r = self.c.post("/api/auth/login", json={"username": self.username, "password": self.password})
        if r.status_code != 200:
            raise ApiError(r.status_code, r.text, "POST", "/auth/login")
        self.h = {"Authorization": "Bearer " + r.json()["access_token"]}
        csrf = self.c.cookies.get("csrf_token")
        if csrf:
            self.h["X-CSRF-Token"] = csrf

    def req(self, method, path, body=None, params=None, ok=(200, 201, 204), retry_auth=True):
        self.calls += 1
        r = self.c.request(method, "/api" + path, json=body, params=params, headers=self.h)
        if r.status_code == 401 and retry_auth:
            self.login()
            return self.req(method, path, body, params, ok, retry_auth=False)
        ct = r.headers.get("content-type", "")
        data = r.json() if r.content and ct.startswith("application/json") else None
        if r.status_code not in ok:
            raise ApiError(r.status_code, data, method, path)
        return data

    def get(self, path, **params):
        return self.req("GET", path, params=params or None)

    def post(self, path, body=None, **kw):
        return self.req("POST", path, body=body, **kw)

    def put(self, path, body=None, **kw):
        return self.req("PUT", path, body=body, **kw)

    def delete(self, path, body=None, **kw):
        return self.req("DELETE", path, body=body, **kw)
