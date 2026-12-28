---
paths:
  - "frontend/nginx.conf"
  - "ssl/**"
  - "frontend/vite.config.ts"
  - "frontend/src/api/client.ts"
  - "frontend/src/stores/authStore.ts"
  - "backend/app/main.py"
  - "backend/app/middleware/**"
  - "docker-compose*.yml"
---

# nginx, Proxy, Auth-Client

- nginx SPA vs. Static-Dir: `location = /route` VOR `location /`.
- **`/api/*` mit `Cache-Control: no-store`** (R1-E2-06): setzt `SecurityHeadersMiddleware` (Docker + nativ), eine Route mit eigenem Wert behält ihn; nginx reicht durch. Test `test_real_app_middleware.py::test_api_responses_are_not_stored`.
- **nginx `/api/`-Proxy: `Host $http_host` (NICHT `$host`) (#dashboard-307, 1.8.6)** in `frontend/nginx.conf` UND `ssl/nginx-ssl.conf` — FastAPI baut den 307-Trailing-Slash-Redirect von Bare-Collection-Routes (`@router.get("/")`, z. B. `/api/dashboard`) absolut aus dem Host-Header; `$host` verliert den Port. Schema via `X-Forwarded-Proto` (uvicorn `--proxy-headers`). Nur Docker. Vite-Dev-Proxy (`frontend/vite.config.ts`) analog `changeOrigin: false` (B6, `src/test/viteDevProxy.test.ts`).
- **nginx: `location ^~ /api/` statt reinem Prefix (#443)** — sonst schlägt die Regex-Location `location ~* \.pdf$` jeden API-Pfad mit Dateiendung (`GET /api/shift-planning/plans/{id}/export.pdf` → 404 vor dem Backend). API-Pfade mit Dateiendung (`.pdf`, `.csv`, `.xlsx`) gegen einen laufenden Docker-nginx testen; Backend-Tests sehen das nie.
- **401-Refresh-Interceptor (`frontend/src/api/client.ts`): `/auth/logout` MUSS ausgeschlossen bleiben** (neben `/auth/login` + `/auth/refresh`) — sonst Endlosschleife logout→refresh→`auth:session-expired`, Connection-Pool satt, 429, Nutzer hängen auf „Lade Dashboard…" (#229). Plus Re-Entrancy-Guard am `auth:session-expired`-Listener in `authStore.ts`. (→ docs/CLAUDE-HISTORIE.md#allgemein)
