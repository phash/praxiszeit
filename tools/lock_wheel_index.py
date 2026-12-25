"""PraxisZeit — Dateinamen zu den Pruefsummen der Lock-Dateien (Audit 2026-12, R2-A-01).

requirements.lock enthaelt je Paket nur Version und SHA256-Pruefsummen, nicht die
Dateinamen. Ob es fuer eine ausgelieferte Plattform (macOS Intel, Windows, ...)
ein passendes Wheel gibt, steht aber nur im Dateinamen (Plattform-Tag). Dieses
Skript schreibt deshalb neben die Lock-Datei eine Liste

    <sha256>  <dateiname>

fuer jede Pruefsumme aus den uebergebenen Lock-Dateien. Quelle ist die
JSON-Schnittstelle von PyPI; eine Pruefsumme, die PyPI nicht kennt, bricht ab.
backend/tests/test_requirements_lock.py prueft damit offline, dass jedes Paket
fuer jedes ausgelieferte Ziel ein Wheel mit Pruefsumme im Lock hat.

Aufruf (aus tools/lock-requirements.sh):
    python3 lock_wheel_index.py <ausgabe> <lock> [<lock> ...]
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

_PIN = re.compile(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]*\])?==([^\s;\\]+)")
_HASH = re.compile(r"--hash=sha256:([0-9a-f]{64})")


def _lock_pins(path: Path) -> list[tuple[str, str, set[str]]]:
    text = path.read_text(encoding="utf-8").replace("\\\n", " ")
    pins = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = _PIN.match(line)
        if not m:
            raise SystemExit(f"{path}: Zeile ohne exakte Version: {line[:100]}")
        pins.append((m.group(1), m.group(2), set(_HASH.findall(line))))
    return pins


def _pypi_files(name: str, version: str) -> dict[str, str]:
    url = f"https://pypi.org/pypi/{name}/{version}/json"
    with urllib.request.urlopen(url, timeout=60) as resp:  # noqa: S310 (feste https-URL)
        data = json.load(resp)
    return {f["digests"]["sha256"]: f["filename"] for f in data["urls"]}


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    out = Path(argv[1])
    index: dict[str, str] = {}
    missing = []
    for lock in argv[2:]:
        for name, version, hashes in _lock_pins(Path(lock)):
            files = _pypi_files(name, version)
            for h in hashes:
                if h in files:
                    index[h] = files[h]
                else:
                    missing.append(f"{name}=={version} {h}")
    if missing:
        print("Pruefsummen ohne Datei auf PyPI:\n  " + "\n  ".join(missing), file=sys.stderr)
        return 1
    lines = [f"{h}  {fn}" for h, fn in sorted(index.items(), key=lambda kv: (kv[1], kv[0]))]
    out.write_text(
        "# Erzeugt von tools/lock_wheel_index.py (bash tools/lock-requirements.sh) - nicht von Hand aendern.\n"
        "# <sha256>  <dateiname> fuer jede Pruefsumme aus requirements.lock und requirements-build.lock.\n"
        + "\n".join(lines) + "\n",
        encoding="utf-8",
    )
    print(f"{out}: {len(lines)} Dateien")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
