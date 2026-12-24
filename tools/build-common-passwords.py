#!/usr/bin/env python3
"""Erzeugt backend/app/core/data/common-passwords.txt (Audit 2026-12, R1-E1-02).

Quellen (SecLists, MIT-Lizenz, Copyright (c) 2018 Daniel Miessler,
https://github.com/danielmiessler/SecLists):

  Passwords/Common-Credentials/100k-most-used-passwords-NCSC.txt  (erste 20 000 Zeilen)
  Passwords/Common-Credentials/Language-Specific/German_common-password-list-top-10000.txt

Aufruf (Dateien vorher herunterladen, Inhalt ist nur Daten):

  python3 -I tools/build-common-passwords.py ncsc.txt de10k.txt

Behalten werden Einträge, deren Normalform (``app.core.password_policy.normal_forms``)
mindestens vier Buchstaben hat; kleingeschrieben, ohne Dubletten, Reihenfolge
der Quellen.
"""
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.core.password_policy import _DATA_FILE, normal_forms  # noqa: E402

NCSC_LIMIT = 20000

HEADER = """\
# Gängige Passwörter für app.core.password_policy (Audit 2026-12, R1-E1-02).
# Quelle: SecLists (https://github.com/danielmiessler/SecLists), MIT-Lizenz,
# Copyright (c) 2018 Daniel Miessler. Auszug aus
# Passwords/Common-Credentials/100k-most-used-passwords-NCSC.txt (erste 20 000)
# und Passwords/Common-Credentials/Language-Specific/German_common-password-list-top-10000.txt,
# kleingeschrieben und gefiltert. Erzeugt mit tools/build-common-passwords.py — nicht von Hand ändern.
"""


def main(argv):
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    seen, entries = set(), []
    for idx, src in enumerate(argv[1:]):
        lines = Path(src).read_text(encoding="utf-8", errors="ignore").splitlines()
        if idx == 0:
            lines = lines[:NCSC_LIMIT]
        for line in lines:
            word = unicodedata.normalize("NFKC", line.strip()).lower()
            if not word or len(word) > 64 or not word.isprintable() or word.startswith("#"):
                continue
            if not any(f.isalpha() for f in normal_forms(word)):
                continue
            if word not in seen:
                seen.add(word)
                entries.append(word)
    _DATA_FILE.write_text(HEADER + "\n".join(entries) + "\n", encoding="utf-8")
    print(f"{len(entries)} Einträge -> {_DATA_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
