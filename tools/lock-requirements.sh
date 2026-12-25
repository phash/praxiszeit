#!/usr/bin/env bash
# PraxisZeit — backend/requirements.lock neu erzeugen (Audit 2026-11-07 S3-05).
#
# Die nativen Pakete (Linux, Windows, macOS) installieren die Python-
# Abhaengigkeiten ausschliesslich aus requirements.lock mit
# `pip install --require-hashes --only-binary :all:` — exakte Versionen, jede
# Datei mit SHA256. Die Lock-Datei ist "universal": sie enthaelt die Wheels
# fuer alle drei Plattformen (inkl. plattformabhaengiger Pakete wie colorama
# unter Windows). Aufgeloest wird fuer Python >= 3.12: das Docker-Backend-Image
# (python:3.12.x, backend/Dockerfile) installiert seit Audit 2026-12 (R1-E1-01)
# ebenfalls nur aus diesem Lock, die nativen Pakete nutzen 3.13 (PYTHON_VERSION
# in tools/build-release.sh). requirements-build.lock enthaelt setuptools, mit dem
# das einzige Paket ohne Wheel (odfpy) ohne Build-Isolation gebaut wird.
#
# Aufruf nach jeder Aenderung an backend/requirements.txt:
#   bash tools/lock-requirements.sh
# Danach den Diff pruefen (neue Versionen = Abhaengigkeits-Update: Changelog,
# pip-audit, echter Login wie in CLAUDE.md beschrieben) und mitcommitten.
# backend/tests/test_requirements_lock.py prueft, dass jede Zeile aus
# requirements.txt in der Lock-Datei erfuellt ist und alles Hashes hat.
#
# Zusaetzlich entsteht backend/requirements.lock.files (Audit 2026-12, R2-A-01):
# zu jeder Pruefsumme der Dateiname laut PyPI (tools/lock_wheel_index.py). Damit
# prueft test_requirements_lock.py offline, dass jedes Paket fuer JEDES
# ausgelieferte Ziel (linux-x64, windows-x64, macos-arm64, macos-x64, Docker)
# ein passendes Wheel im Lock hat. Faellt ein Ziel heraus (Projekt liefert kein
# Wheel mehr), in requirements.txt per Plattform-Marker eine eigene Version fuer
# dieses Ziel pinnen (Muster cryptography/bcrypt fuer macOS Intel).
# Gegenprobe mit pip selbst (Netz, laedt die Wheels je Ziel, ~1 min): die
# Backend-Testsuite wie in CLAUDE.md, zusaetzlich -e PZ_LOCK_DOWNLOAD_CHECK=1,
# nur tests/test_requirements_lock.py -k download (je Ziel "Successfully downloaded").
#
# uv behaelt dabei die Versionen der vorhandenen Lock-Datei, soweit sie die
# Vorgaben noch erfuellen. Transitive/innerhalb der Vorgabe neuere Versionen
# holt erst ein ausdrueckliches Upgrade:
#   LOCK_UV_ARGS=--upgrade bash tools/lock-requirements.sh
#   LOCK_UV_ARGS='--upgrade-package fastapi' bash tools/lock-requirements.sh
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PY_IMAGE="${LOCK_PYTHON_IMAGE:-python:3.13-slim}"
UV_VERSION="${LOCK_UV_VERSION:-0.9.*}"
UV_ARGS="${LOCK_UV_ARGS:-}"

docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp \
    -v "${REPO_DIR}/backend":/w -v "${REPO_DIR}/tools":/t:ro -w /w "${PY_IMAGE}" sh -euc "
        pip install -q --user 'uv==${UV_VERSION}'
        /tmp/.local/bin/uv pip compile --universal --python-version 3.12 \
            --generate-hashes ${UV_ARGS} \
            --custom-compile-command 'bash tools/lock-requirements.sh' \
            requirements.txt -o requirements.lock
        /tmp/.local/bin/uv pip compile --universal --python-version 3.12 \
            --generate-hashes ${UV_ARGS} \
            --custom-compile-command 'bash tools/lock-requirements.sh' \
            requirements-build.txt -o requirements-build.lock
        python3 -I /t/lock_wheel_index.py requirements.lock.files \
            requirements.lock requirements-build.lock
    "
echo "backend/requirements.lock, requirements-build.lock und requirements.lock.files aktualisiert."
