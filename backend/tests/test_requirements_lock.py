"""Audit 2026-11-07 S3-05: die nativen Pakete installieren die Python-
Abhaengigkeiten nur aus ``requirements.lock`` (exakte Versionen, SHA256 je
Datei, ``pip install --require-hashes``).

Die Tests halten die Lock-Datei an ``requirements.txt``: jede Anforderung muss
dort mit einer passenden Version stehen, jede Zeile gepinnt und gehasht sein.
Faellt ein Test, ``bash tools/lock-requirements.sh`` ausfuehren und den Diff
pruefen.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

try:  # packaging liegt im Image transitiv vor, sonst die pip-eigene Kopie
    from packaging.markers import Marker, default_environment
    from packaging.requirements import Requirement
    from packaging.tags import compatible_tags, cpython_tags, mac_platforms
    from packaging.utils import canonicalize_name, parse_wheel_filename
    from packaging.version import Version
except ImportError:  # pragma: no cover
    from pip._vendor.packaging.markers import Marker, default_environment  # type: ignore
    from pip._vendor.packaging.requirements import Requirement  # type: ignore
    from pip._vendor.packaging.tags import compatible_tags, cpython_tags, mac_platforms  # type: ignore
    from pip._vendor.packaging.utils import canonicalize_name, parse_wheel_filename  # type: ignore
    from pip._vendor.packaging.version import Version  # type: ignore

_BACKEND = Path(__file__).resolve().parents[1]
_REQ = _BACKEND / "requirements.txt"
_LOCK = _BACKEND / "requirements.lock"
_BUILD_REQ = _BACKEND / "requirements-build.txt"
_BUILD_LOCK = _BACKEND / "requirements-build.lock"


def _requirements(path: Path = _REQ) -> list[Requirement]:
    reqs = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            reqs.append(Requirement(line))
    return reqs


def _lock_entries(path: Path = _LOCK) -> dict[str, list[tuple[Version, str, list[str]]]]:
    """name -> [(version, marker, hashes)] (ein Paket kann je Plattform/Marker
    mehrfach vorkommen)."""
    text = path.read_text(encoding="utf-8").replace("\\\n", " ")
    entries: dict[str, list] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        assert not line.startswith(("-i", "--index-url", "--extra-index-url", "-e")), line
        m = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s;]+)\s*(?:;\s*([^-]+?))?\s*((?:--hash=sha256:[0-9a-f]{64}\s*)+)$", line)
        assert m, f"Zeile nicht exakt gepinnt und gehasht: {line[:120]}"
        name, ver, marker, hashes = m.groups()
        entries.setdefault(canonicalize_name(name), []).append(
            (Version(ver), (marker or "").strip(), re.findall(r"[0-9a-f]{64}", hashes)))
    return entries


def test_lock_exists_next_to_requirements():
    assert _LOCK.is_file(), "backend/requirements.lock fehlt - bash tools/lock-requirements.sh"


def test_every_lock_line_is_pinned_and_hashed():
    entries = _lock_entries()
    assert len(entries) >= 30
    for name, versions in entries.items():
        for _ver, _marker, hashes in versions:
            assert hashes, name


# --- Ausgelieferte Ziele (Audit 2026-12, R2-A-01) ----------------------------
# Jedes Ziel, auf dem pip aus requirements.lock installiert: die vier nativen
# Pakete aus tools/build-release.sh (gebuendeltes Python, PYTHON_VERSION) und das
# Docker-Image (backend/Dockerfile). Die Marker-Umgebung entscheidet, welche
# Lock-Zeile dort gilt; die Plattform-Tags, welche Wheels pip dort nimmt.
# Untergrenzen: glibc 2.34 (Ubuntu 22.04/RHEL 9, wie das gebuendelte PG),
# Docker bookworm glibc 2.36, macOS 13 (unterstuetzte Mindestversion laut
# docs/setup-anleitung.md; das gebuendelte Python laeuft ab 10.15 bzw. 11.0).
# Neues Ziel oder neue Mindestversion -> hier eintragen.

_NATIVE_PY = (3, 13)
_DOCKER_PY = (3, 12)


def _manylinux(arch: str, glibc_minor: int) -> list[str]:
    plats = [f"manylinux_2_{m}_{arch}" for m in range(glibc_minor, 4, -1)]
    plats += [f"manylinux2014_{arch}", f"manylinux2010_{arch}", f"manylinux1_{arch}", f"linux_{arch}"]
    return plats


def _env(py: tuple[int, int], sys_platform: str, system: str, machine: str, os_name: str) -> dict:
    env = dict(default_environment())
    env.update(
        implementation_name="cpython", platform_python_implementation="CPython",
        python_version=f"{py[0]}.{py[1]}", python_full_version=f"{py[0]}.{py[1]}.0",
        implementation_version=f"{py[0]}.{py[1]}.0",
        sys_platform=sys_platform, platform_system=system, platform_machine=machine, os_name=os_name,
        platform_release="", platform_version="",
    )
    return env


_TARGETS = {
    "linux-x64": (_NATIVE_PY, _env(_NATIVE_PY, "linux", "Linux", "x86_64", "posix"), _manylinux("x86_64", 34)),
    "windows-x64": (_NATIVE_PY, _env(_NATIVE_PY, "win32", "Windows", "AMD64", "nt"), ["win_amd64"]),
    "macos-arm64": (_NATIVE_PY, _env(_NATIVE_PY, "darwin", "Darwin", "arm64", "posix"),
                    list(mac_platforms((13, 0), "arm64"))),
    "macos-x64": (_NATIVE_PY, _env(_NATIVE_PY, "darwin", "Darwin", "x86_64", "posix"),
                  list(mac_platforms((13, 0), "x86_64"))),
    "docker": (_DOCKER_PY, _env(_DOCKER_PY, "linux", "Linux", "x86_64", "posix"), _manylinux("x86_64", 36)),
}

# Nur als Quellarchiv auf PyPI; alle Installationswege bauen es mit
# --no-binary odfpy und dem gehashten setuptools aus requirements-build.lock.
_SDIST_ONLY = {"odfpy"}


def _applies(marker: str, env: dict) -> bool:
    return not marker or Marker(marker).evaluate(env)


def _entry_for(entries: dict, name: str, env: dict):
    """Die eine Lock-Zeile, die in ``env`` gilt (None = Paket dort nicht noetig)."""
    hits = [e for e in entries.get(name, []) if _applies(e[1], env)]
    assert len(hits) <= 1, f"{name}: mehrere Lock-Zeilen gelten gleichzeitig: {hits}"
    return hits[0] if hits else None


@pytest.mark.parametrize("target", sorted(_TARGETS))
@pytest.mark.parametrize("req", _requirements(), ids=lambda r: r.name)
def test_every_requirement_is_satisfied_by_the_lock(req, target):
    """Je Ziel gilt genau die Lock-Zeile, deren Marker dort zutrifft; sie muss
    die Vorgabe aus requirements.txt erfuellen, die dort zutrifft."""
    _py, env, _plats = _TARGETS[target]
    if req.marker is not None and not req.marker.evaluate(env):
        return
    entries = _lock_entries()
    name = canonicalize_name(req.name)
    assert name in entries, f"{req.name} fehlt in requirements.lock - neu erzeugen"
    entry = _entry_for(entries, name, env)
    assert entry is not None, f"{req.name}: keine Lock-Zeile fuer {target}"
    ver = entry[0]
    assert req.specifier.contains(ver, prereleases=True), (
        f"{req.name} ({target}): requirements.txt verlangt {req.specifier}, Lock hat {ver} - "
        "bash tools/lock-requirements.sh"
    )


# --- Wheel-Abdeckung je Ziel (Audit 2026-12, R2-A-01) ------------------------
# Die nativen Pakete und das Docker-Image installieren mit --require-hashes
# --only-binary :all:. Fehlt fuer ein Ziel ein passendes Wheel unter den
# Pruefsummen des Locks, bricht die Installation dort ab - beim Kunden, denn
# macOS installiert erst auf dem Mac (macOS Intel 1.23.0-1.28.2: cryptography
# und bcrypt ohne x86_64-Wheel). Die Dateinamen stehen nicht im Lock, sondern in
# requirements.lock.files (tools/lock_wheel_index.py, aus der PyPI-JSON-API).

_FILES = _BACKEND / "requirements.lock.files"


def _wheel_index() -> dict[str, str]:
    index = {}
    for line in _FILES.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        m = re.match(r"^([0-9a-f]{64})  (\S+)$", line)
        assert m, f"requirements.lock.files: Zeile unlesbar: {line[:100]}"
        index[m.group(1)] = m.group(2)
    return index


def _supported_tags(py: tuple[int, int], plats: list[str]) -> set:
    interp = f"cp{py[0]}{py[1]}"
    tags = set(cpython_tags(py, abis=[interp], platforms=plats))
    tags |= set(compatible_tags(py, interpreter=interp, platforms=plats))
    return tags


def test_wheel_index_lists_exactly_the_lock_hashes():
    """requirements.lock.files muss zum Lock passen - sonst wurde der Lock ohne
    bash tools/lock-requirements.sh geaendert."""
    lock_hashes = set()
    for path in (_LOCK, _BUILD_LOCK):
        for versions in _lock_entries(path).values():
            for _v, _m, hashes in versions:
                lock_hashes.update(hashes)
    index = _wheel_index()
    assert set(index) == lock_hashes, (
        f"requirements.lock.files passt nicht zum Lock (fehlen {len(lock_hashes - set(index))}, "
        f"zu viel {len(set(index) - lock_hashes)}) - bash tools/lock-requirements.sh"
    )


@pytest.mark.parametrize("target", sorted(_TARGETS))
def test_every_locked_package_has_a_wheel_for_each_shipped_target(target):
    py, env, plats = _TARGETS[target]
    tags = _supported_tags(py, plats)
    index = _wheel_index()
    missing = []
    for path in (_LOCK, _BUILD_LOCK):
        entries = _lock_entries(path)
        for name in sorted(entries):
            entry = _entry_for(entries, name, env)
            if entry is None:
                continue
            ver, _marker, hashes = entry
            files = [index[h] for h in hashes if h in index]
            if name in _SDIST_ONLY:
                assert files and all(f.endswith((".tar.gz", ".zip")) for f in files), name
                continue
            wheels = [f for f in files if f.endswith(".whl")]
            if not any(parse_wheel_filename(f)[3] & tags for f in wheels):
                missing.append(f"{name}=={ver}")
    assert not missing, (
        f"{target}: kein passendes Wheel mit Pruefsumme im Lock fuer {missing} - "
        "Plattform-Marker in requirements.txt setzen (Muster cryptography/bcrypt) "
        "oder das Ziel einstellen"
    )


@pytest.mark.skipif(
    os.environ.get("PZ_LOCK_DOWNLOAD_CHECK") != "1",
    reason="Gegenprobe mit pip und Netz: PZ_LOCK_DOWNLOAD_CHECK=1 (laedt die Wheels je Ziel)",
)
@pytest.mark.parametrize("target", sorted(_TARGETS))
def test_pip_downloads_the_lock_for_each_target(target, tmp_path):
    """Gegenprobe zur Offline-Pruefung oben mit pip selbst: je Ziel die dort
    geltenden Lock-Zeilen (Marker vorab ausgewertet - pip werte sie sonst fuer
    den Rechner aus, auf dem der Test laeuft) mit --only-binary :all: und
    --require-hashes fuer Plattform und Python des Ziels herunterladen."""
    py, env, plats = _TARGETS[target]
    lines = []
    for path in (_LOCK, _BUILD_LOCK):
        entries = _lock_entries(path)
        for name in sorted(entries):
            entry = _entry_for(entries, name, env)
            if entry is None or name in _SDIST_ONLY:
                continue
            ver, _marker, hashes = entry
            lines.append(f"{name}=={ver} " + " ".join(f"--hash=sha256:{h}" for h in hashes))
    req = tmp_path / "ziel.txt"
    req.write_text("\n".join(lines) + "\n", encoding="utf-8")
    cmd = [sys.executable, "-m", "pip", "download", "--no-input", "--no-deps",
           "--only-binary", ":all:", "--require-hashes",
           "--python-version", f"{py[0]}.{py[1]}", "--implementation", "cp",
           "--abi", f"cp{py[0]}{py[1]}", "-d", str(tmp_path / "wheels"), "-r", str(req)]
    for plat in plats:
        cmd += ["--platform", plat]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=1200)
    assert res.returncode == 0, f"{target}: pip download scheitert:\n{res.stderr[-3000:]}"
    assert "Successfully downloaded" in res.stdout, res.stdout[-2000:]
    got = sorted(f.name for f in (tmp_path / "wheels").iterdir())
    assert len(got) == len(lines), (target, len(got), len(lines))
    print(f"{target}: " + res.stdout.strip().splitlines()[-1][:60] + f"... ({len(got)} Dateien), u. a. "
          + ", ".join(f for f in got if f.startswith(("bcrypt", "cryptography"))))


@pytest.mark.parametrize("target", ["macos-x64", "macos-arm64", "linux-x64", "windows-x64"])
def test_target_definition_matches_supported_tags(target):
    """Gegenprobe der Tag-Bildung: ein bekanntes abi3-Wheel passt, eines einer
    fremden Plattform nicht."""
    py, _env_, plats = _TARGETS[target]
    tags = _supported_tags(py, plats)
    own = {
        "macos-x64": "x-1.0-cp39-abi3-macosx_10_9_universal2.whl",
        "macos-arm64": "x-1.0-cp39-abi3-macosx_11_0_arm64.whl",
        "linux-x64": "x-1.0-cp39-abi3-manylinux_2_28_x86_64.whl",
        "windows-x64": "x-1.0-cp39-abi3-win_amd64.whl",
    }
    assert parse_wheel_filename(own[target])[3] & tags
    foreign = "x-1.0-cp39-abi3-macosx_11_0_arm64.whl" if target != "macos-arm64" \
        else "x-1.0-cp39-abi3-macosx_10_12_x86_64.whl"
    assert not parse_wheel_filename(foreign)[3] & tags


def test_windows_only_dependencies_are_in_the_lock():
    """Universal-Lock: unter Windows braucht click (uvicorn) colorama. Ein nur
    unter Linux erzeugter Lock scheiterte dort an --require-hashes."""
    entries = _lock_entries()
    assert "colorama" in entries
    assert any("win32" in marker for _v, marker, _h in entries["colorama"])


def test_build_lock_pins_hashed_setuptools_for_the_sdist_only_package():
    """odfpy hat auf PyPI nur ein Quellarchiv: die Pakete bauen es mit dem
    gehashten setuptools aus requirements-build.lock ohne Build-Isolation."""
    build = _lock_entries(_BUILD_LOCK)
    assert set(build) == {"setuptools"}
    for req in _requirements(_BUILD_REQ):
        for ver, _m, hashes in build[canonicalize_name(req.name)]:
            assert req.specifier.contains(ver) and hashes
    odfpy = _lock_entries()["odfpy"]
    assert odfpy and all(len(h) == 1 for _v, _m, h in odfpy)  # nur das sdist


# --- Docker-Image (Audit 2026-12, R1-E1-01) ---------------------------------
# Das Docker-Bundle baut das Backend-Image beim Kunden. Es muss dieselben,
# per SHA256 geprueften Versionen bekommen wie die nativen Pakete — nie eine
# Neuaufloesung von requirements.txt am Bautag.

_DOCKERFILE = _BACKEND / "Dockerfile"
_LOCK_SCRIPT = _BACKEND.parent / "tools" / "lock-requirements.sh"


def _dockerfile_text() -> str:
    # Kommentarzeilen zaehlen nicht (sie erklaeren den alten Weg).
    return "\n".join(
        line for line in _DOCKERFILE.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    )


def test_docker_image_installs_only_from_lock():
    df = _dockerfile_text().replace("\\\n", " ")
    assert "requirements.txt" not in df, "Dockerfile darf requirements.txt nicht aufloesen"
    installs = [line for line in df.splitlines() if "pip install" in line or "pip wheel" in line]
    assert installs, "kein pip-Aufruf im Dockerfile gefunden"
    for line in installs:
        for cmd in re.split(r"&&", line):
            if "pip install" in cmd or "pip wheel" in cmd:
                assert "--require-hashes" in cmd and "--only-binary :all:" in cmd, cmd.strip()
    joined = " ".join(installs)
    assert re.search(r"-r requirements-build\.lock", joined)
    assert re.search(r"--no-build-isolation[^&]*-r requirements\.lock", joined)
    assert "pip check" in df


@pytest.mark.skipif(
    not _LOCK_SCRIPT.exists(),
    reason="tools/ fehlt (Backend-Image ohne Repo); laeuft in local-ci.sh Schritt 3 und GH-CI",
)
def test_lock_is_resolved_for_the_docker_python():
    """Der universelle Lock gilt ab der --python-version; die muss die
    Python-Minor des Docker-Basisimages abdecken (3.12), nicht nur die des
    gebuendelten Interpreters (3.13)."""
    m = re.search(r"^FROM python:(\d+)\.(\d+)\.\d+", _DOCKERFILE.read_text(encoding="utf-8"), re.M)
    assert m, "Basisimage python:<x.y.z> nicht gefunden"
    docker_minor = (int(m.group(1)), int(m.group(2)))
    script = _LOCK_SCRIPT.read_text(encoding="utf-8")
    versions = re.findall(r"--python-version (\d+)\.(\d+)", script)
    assert versions, "tools/lock-requirements.sh ohne --python-version"
    for major, minor in versions:
        assert (int(major), int(minor)) <= docker_minor, (
            f"Lock fuer {major}.{minor} erzeugt, Docker-Image nutzt "
            f"{docker_minor[0]}.{docker_minor[1]}")


_BUILD_RELEASE = _BACKEND.parent / "tools" / "build-release.sh"


def test_docker_target_uses_the_python_of_the_dockerfile():
    m = re.search(r"^FROM python:(\d+)\.(\d+)\.\d+", _DOCKERFILE.read_text(encoding="utf-8"), re.M)
    assert m and (int(m.group(1)), int(m.group(2))) == _DOCKER_PY


@pytest.mark.skipif(
    not _BUILD_RELEASE.exists(),
    reason="tools/ fehlt (Backend-Image ohne Repo); laeuft in local-ci.sh Schritt 3 und GH-CI",
)
def test_shipped_targets_match_build_release():
    """Jedes native Paket aus tools/build-release.sh steht in _TARGETS, mit der
    Python-Minor des gebuendelten Interpreters."""
    script = _BUILD_RELEASE.read_text(encoding="utf-8")
    m = re.search(r'^PYTHON_VERSION="(\d+)\.(\d+)\.\d+"', script, re.M)
    assert m and (int(m.group(1)), int(m.group(2))) == _NATIVE_PY
    shipped = set(re.findall(r'praxiszeit-\$\{APP_VERSION\}-(linux-x64|windows-x64)\.', script))
    shipped |= {f"macos-{a}" for a in re.findall(r'^\s*_build_macos_arch "(\w+)"', script, re.M)}
    assert {"linux-x64", "windows-x64", "macos-x64", "macos-arm64"} <= shipped, shipped
    assert shipped <= set(_TARGETS), f"neues Ziel ohne Wheel-Pruefung: {shipped - set(_TARGETS)}"
