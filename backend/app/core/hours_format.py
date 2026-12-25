"""Stunden als H:MM in Meldungstexten (Audit 2026-12, R1-D-08/R2-D-02/R3-D-03).

- :func:`format_hours_hm` — auf die Minute GERUNDET, Zwilling von
  ``frontend/src/utils/formatters.ts::formatHoursHM``; für „überschreitet“-
  Meldungen (§ 3 Tag/Woche, § 6). 8:01 h steht als „8:01“, nie „8.0h“.
- :func:`format_hours_hm_up` — AUFGERUNDET; für den Wert, der eine Grenze
  überschreitet, wenn die Grenze daneben steht (MiLoG, R4-D-04): 43:00 h und
  ein paar Sekunden stehen als „43:01“ über „43:00“, nie „43:00 über 43:00“.
- :func:`format_rest_hm` — ABGERUNDET; für „unterschreitet“-Meldungen der
  Ruhezeit (§ 5): 10:59 h bleibt 10:59, nie „11:00“ oder „11.0h“.
"""
import math


def format_hours_hm(hours) -> str:
    minutes = round(float(hours) * 60)
    sign = "-" if minutes < 0 else ""
    minutes = abs(minutes)
    return f"{sign}{minutes // 60}:{minutes % 60:02d}"


def format_hours_hm_up(hours) -> str:
    minutes = math.ceil(float(hours) * 60 - 1e-9)
    sign = "-" if minutes < 0 else ""
    minutes = abs(minutes)
    return f"{sign}{minutes // 60}:{minutes % 60:02d}"


def format_rest_hm(hours) -> str:
    minutes = int(float(hours) * 60 + 1e-9)
    return f"{minutes // 60}:{minutes % 60:02d}"
