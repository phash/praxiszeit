"""R1-D-02: Falltabelle zu § 4 Satz 3 ArbZG („Länger als sechs Stunden
hintereinander dürfen Arbeitnehmer nicht ohne Ruhepause beschäftigt werden“) —
EINE Quelle für die Backend-Tests; ``frontend/src/utils/continuousWorkCases.ts``
führt dieselben IDs und Werte (``breakValidation.test.ts``).

``blocks``: Einträge eines Tages als (Beginn, Ende, erfasste Pause in Min,
Lückensegmente in Min) — angerechnete Zeiten. ``run``: Zeitraum des
Arbeitsblocks, der länger als 6 Stunden ohne Pause läuft („HH:MM–HH:MM“), oder
``None`` (kein Verstoß gegen Satz 3).
"""
from typing import NamedTuple, Optional


class CCase(NamedTuple):
    id: str
    blocks: tuple
    run: Optional[str]


C_CASES = [
    CCase("S1", (("07:30", "14:30", 0, ()),), "07:30–14:30"),                          # 7 h allein
    CCase("S2", (("15:00", "15:05", 0, ()), ("07:30", "14:30", 0, ())), "07:30–14:30"),  # 5-Minuten-Eintrag danach
    CCase("S3", (("17:15", "17:20", 0, ()), ("07:00", "16:30", 0, ())), "07:00–16:30"),  # 9,5 h am Stück
    CCase("S4", (("15:00", "16:00", 0, ()), ("08:00", "14:30", 0, ())), "08:00–14:30"),
    CCase("S5", (("08:00", "12:00", 0, ()), ("12:30", "17:00", 0, ())), None),           # Lücke 30 Min
    CCase("S6", (("14:30", "16:00", 0, ()), ("08:00", "14:00", 0, ())), None),           # genau 6 h
    CCase("S7", (("07:30", "15:00", 30, ()),), None),                                   # erfasste Pause
    CCase("S8", (("08:00", "11:00", 0, ()), ("11:10", "14:30", 0, ())), "08:00–14:30"),  # Lücke 10 Min ist keine Pause
    CCase("S9", (("08:00", "11:00", 0, ()), ("11:15", "14:30", 0, ())), None),           # Lücke 15 Min ist eine
    CCase("S10", (("07:30", "14:30", 0, ()), ("14:35", "15:00", 15, ())), "07:30–15:00"),  # Pause erst im späteren Eintrag
    CCase("S11", (("08:00", "12:00", 0, ()), ("12:05", "15:00", 30, ())), None),         # Pause im 2. Eintrag passt
    CCase("S12", (("08:00", "17:00", 0, (60,)),), None),                                 # Lückensegment 60 Min
    CCase("S13", (("06:00", "19:00", 45, ()),), None),                                   # 45 Min in 3 Abschnitten
    CCase("S14", (("08:00", "14:01", 0, (10,)),), None),                                 # Segment < 15 kürzt nur die Zeit
]


def hm(s: str):
    from datetime import time
    h, m = s.split(":")
    return time(int(h), int(m))
