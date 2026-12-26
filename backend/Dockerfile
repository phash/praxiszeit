# F-061 / Audit 2026-11-07 S3-05: base image pinned to a patch release AND
# its manifest-list digest (multi-arch index), so `docker build --pull` gets
# exactly this image and a re-tagged upstream image never enters the build
# unnoticed. Bumping (also for Debian security updates of the same tag) is a
# deliberate change of BOTH stages below:
#   docker buildx imagetools inspect python:3.12.16-slim-bookworm | sed -n 's/^Digest: *//p'
# Digest as of 2026-12-22 (Debian-Sicherheitsupdates, Upstream-Build 2026-12-19):
#   sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
#
# F-038: Multi-stage build.
#
# Stage 1 (builder): installiert die Python-Abhaengigkeiten in ein venv
# /opt/venv — Audit 2026-12 (R1-E1-01): ausschliesslich aus requirements.lock
# (exakte Versionen, SHA256 je Datei, `pip install --require-hashes`), wie die
# nativen Pakete (S3-05). Vorher loeste `pip wheel -r requirements.txt` die
# Wertebereiche am Bautag neu auf — jedes Kunden-Image hatte andere Versionen
# als die im Release gepruefte. Nur Binaerpakete (--only-binary :all:); die
# einzige Ausnahme odfpy (nur Quellarchiv, reines Python) baut mit dem gehashten
# setuptools aus requirements-build.lock ohne Build-Isolation. Kein Compiler
# noetig. Lock neu erzeugen: bash tools/lock-requirements.sh (loest fuer
# Python >= 3.12 auf; tests/test_requirements_lock.py prueft beides).
#
# Stage 2 (runtime): python-slim ohne Build-Werkzeuge, uebernimmt das fertige
# venv. pytest & Co. stehen bewusst im Lock (die Suite laeuft im Image,
# local-ci Schritt 1); die Tests selbst liegen nicht im Docker-Bundle.
#
# psycopg2-binary ships its own libpq so runtime does NOT need
# postgresql-client for the driver (pg_dump kommt unten aus PGDG).

FROM python:3.12.16-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS builder

WORKDIR /build

COPY requirements.lock requirements-build.lock ./

RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --require-hashes --only-binary :all: \
        -r requirements-build.lock \
    && /opt/venv/bin/pip install --no-cache-dir --require-hashes --only-binary :all: \
        --no-binary odfpy --no-build-isolation -r requirements.lock \
    && /opt/venv/bin/pip check


# ─────────────────────────────────────────────────────────────────────────
FROM python:3.12.16-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS runtime

WORKDIR /app

# Runtime system dependencies: libpq5 (psycopg2) + postgresql-client-18 for the
# #213 DB-Backup-Feature (pg_dump). Der Client MUSS zur Server-Major (postgres:18)
# passen — bookworm liefert nur Client 15 (verweigert den Dump eines 18er-Servers),
# daher das PGDG-Repo. curl/gnupg werden nur fuer den Repo-Key gebraucht und danach
# wieder entfernt.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpq5 curl ca-certificates gnupg \
    && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc \
        | gpg --dearmor -o /usr/share/keyrings/pgdg.gpg \
    && echo "deb [signed-by=/usr/share/keyrings/pgdg.gpg] http://apt.postgresql.org/pub/repos/apt bookworm-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update && apt-get install -y --no-install-recommends postgresql-client-18 \
    && apt-get purge -y curl gnupg && apt-get autoremove -y \
    && rm -rf /var/lib/apt/lists/*

# Fertiges venv aus dem Builder (kein Netz, kein Compiler im Laufzeit-Image).
COPY --from=builder /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH \
    VIRTUAL_ENV=/opt/venv

# Copy application code
COPY . .

# Create non-root user and set ownership.
# #213: /app/backups vorab anlegen + dem appuser geben — beim ersten Mount eines
# (leeren) named volumes uebernimmt Docker die Ownership dieses Image-Pfads, sonst
# gehoert der Mountpoint root und der non-root-Backend kann pg_dump nicht schreiben.
RUN groupadd -r appuser && useradd -r -g appuser -d /app appuser \
    && mkdir -p /app/backups \
    && chown -R appuser:appuser /app
USER appuser

# Run migrations, set up the read-only backup role, start uvicorn WITHOUT the
# superuser URL (docker-start.sh, Audit 2026-11-07 S3-13).
CMD ["sh", "/app/docker-start.sh"]
