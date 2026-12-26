"""Audit 2026-12 (R1-A-01/02/03/08): Basis- und Dienst-Images des Docker-Betriebs.

Regel (CLAUDE.md "Docker-Images"): Basis-Images der selbst gebauten Images
(backend/, frontend/) und die fertigen Dienst-Images Prometheus und Grafana
stehen auf einer Patch-Version UND dem Manifest-Digest — ein unter demselben
Tag neu veroeffentlichtes Image kommt nie unbemerkt in den Betrieb, ein
Update kommt bewusst mit einer PraxisZeit-Version.

Ausnahme mit Absicht: ``postgres:18-alpine`` bleibt ein schwimmender Tag. Die
Update-Anleitungen (docs/UPDATE.md, Bundle-README) holen den PostgreSQL-18-
Patchstand per ``docker compose pull db`` — ein Digest machte das wirkungslos.

Die Tests brauchen das Repo-Wurzelverzeichnis und ueberspringen sich im reinen
Backend-Container, wie test_frontend_dockerignore.py.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.yml"
FRONTEND_DOCKERFILE = ROOT / "frontend" / "Dockerfile"
BACKEND_DOCKERFILE = ROOT / "backend" / "Dockerfile"

pytestmark = pytest.mark.skipif(
    not (COMPOSE.is_file() and FRONTEND_DOCKERFILE.is_file()),
    reason=f"Repo-Wurzel nicht erreichbar unter {ROOT} (Backend-Container ohne Repo)",
)

_PINNED = re.compile(r"^[\w./-]+:v?\d+\.\d+\.\d+[\w.-]*@sha256:[0-9a-f]{64}$")


def _from_images(dockerfile: Path) -> list[str]:
    return re.findall(r"^FROM\s+(\S+)", dockerfile.read_text(encoding="utf-8"), re.M)


def _compose_images() -> dict[str, str]:
    images: dict[str, str] = {}
    service = None
    for line in COMPOSE.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^  ([a-z][\w-]*):\s*$", line)
        if m:
            service = m.group(1)
            continue
        m = re.match(r"^    image:\s*(\S+)", line)
        if m and service:
            images[service] = m.group(1)
    return images


@pytest.mark.parametrize("dockerfile", [BACKEND_DOCKERFILE, FRONTEND_DOCKERFILE],
                         ids=["backend", "frontend"])
def test_every_base_image_is_pinned_to_version_and_digest(dockerfile):
    images = _from_images(dockerfile)
    assert images, dockerfile
    for image in images:
        assert _PINNED.match(image), f"{dockerfile.parent.name}: {image} ohne Patch-Version + Digest"


@pytest.mark.parametrize("service", ["prometheus", "grafana"])
def test_monitoring_images_are_pinned_to_version_and_digest(service):
    image = _compose_images()[service]
    assert _PINNED.match(image), f"{service}: {image} ohne Patch-Version + Digest"


def test_prometheus_stays_on_the_lts_line():
    assert _compose_images()["prometheus"].startswith("prom/prometheus:v3.13.")


def test_postgres_tag_floats_for_compose_pull_db():
    """``docker compose pull db`` in den Update-Anleitungen holt den
    18er-Patchstand nur, solange der Tag nicht per Digest festgelegt ist."""
    assert _compose_images()["db"] == "postgres:18-alpine"
