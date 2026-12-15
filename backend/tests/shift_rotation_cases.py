"""#607: Falltabelle der Wechselregel — EINE Quelle für die Backend-Tests;
``frontend/src/utils/shiftRotationCases.ts`` führt dieselben IDs und Werte
(``shiftRotation.test.ts``).

Regel: ``((Tag − Stichtag).days // 7) % N == k`` (Python-Abrunden, auch vor dem
Stichtag). Stichtag 2026-12-14 = Montag der KW 51/2026; 2026-12-28 liegt in
KW 53, 2027-01-04 in KW 1/2027 (beide ungerade, trotzdem verschiedene Wochen).
"""
from typing import NamedTuple


class RCase(NamedTuple):
    id: str
    anchor: str
    weeks: int
    position: int
    day: str
    applies: bool


ANCHOR = "2026-12-14"

R_CASES = [
    RCase("R1", ANCHOR, 2, 0, "2026-12-14", True),    # Stichtag selbst
    RCase("R2", ANCHOR, 2, 0, "2026-12-20", True),    # Sonntag derselben Woche
    RCase("R3", ANCHOR, 2, 0, "2026-12-21", False),   # Folgewoche
    RCase("R4", ANCHOR, 2, 1, "2026-12-21", True),
    RCase("R5", ANCHOR, 2, 0, "2026-12-28", True),    # KW 53/2026
    RCase("R6", ANCHOR, 2, 0, "2027-01-04", False),   # KW 1/2027 — nicht „ungerade = gleich"
    RCase("R7", ANCHOR, 2, 1, "2027-01-04", True),
    RCase("R8", ANCHOR, 2, 0, "2026-12-13", False),   # Sonntag vor dem Stichtag (Woche −1)
    RCase("R9", ANCHOR, 2, 1, "2026-12-07", True),    # Woche −1
    RCase("R10", ANCHOR, 2, 0, "2026-11-30", True),   # Woche −2
    RCase("R11", ANCHOR, 3, 2, "2026-12-07", True),   # −1 mod 3 = 2
    RCase("R12", ANCHOR, 3, 0, "2026-11-23", True),   # −3 mod 3 = 0
    RCase("R13", ANCHOR, 3, 1, "2026-11-23", False),
    RCase("R14", ANCHOR, 12, 11, "2026-12-07", True),
    RCase("R15", ANCHOR, 3, 2, "2027-01-01", True),   # Freitag der Woche +2
    RCase("R16", ANCHOR, 3, 1, "2027-01-01", False),
    RCase("R17", ANCHOR, 4, 2, "2025-01-01", True),   # 712 Tage davor: Woche −102 → 2
    RCase("R18", ANCHOR, 4, 3, "2025-01-05", False),  # Sonntag derselben Woche −102 → 2, nicht 3
]

# Nächste Wechselwochen ab einem Tag (Montage), (Stichtag, N, k, Tag, erwartet)
NEXT_CASES = [
    ("N1", ANCHOR, 2, 0, "2026-12-15", ["2026-12-14", "2026-12-28", "2027-01-11"]),
    ("N2", ANCHOR, 2, 1, "2026-12-15", ["2026-12-21", "2027-01-04", "2027-01-18"]),
    ("N3", ANCHOR, 3, 0, "2026-12-01", ["2026-12-14", "2027-01-04", "2027-01-25"]),
    ("N4", ANCHOR, 2, 0, "2026-12-27", ["2026-12-28", "2027-01-11", "2027-01-25"]),
]

LABEL = "Im Wechsel: Woche 1 von 2 (Wochen ab 14.12.2026, 28.12.2026, 11.01.2027)"
