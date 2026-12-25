"""Stunden als H:MM in Meldungstexten (Audit 2026-12, R1-D-08/R2-D-02/R3-D-03).

- :func:`format_hours_hm` — auf die Minute GERUNDET, Zwilling von
  ``frontend/src/utils/formatters.ts::formatHoursHM``; für „überschreitet“-
  Meldungen (§ 3 Tag/Woche, § 6). 8:01 h steht als „8:01“, nie „8.0h“.
- :func:`format_hours_hm_over` — für den Wert, der eine Grenze überschreitet,
  wenn die Grenze daneben steht (MiLoG, R4-D-04): gerundet wie
  :func:`format_hours_hm`; nur wenn er dabei auf die Grenze (oder darunter)
  fiele, eine Minute über der Grenze — 43:00 h und ein paar Sekunden stehen als
  „43:01“ über „43:00“, nie „43:00 über 43:00“. Nicht pauschal aufrunden: Stunden
  sind auf 6 Stellen gespeichert (1 Min = 0,016667 h), aufgerundet stünde aus
  35:01 „35:02“ (R5-D-02).
- :func:`format_rest_hm` — ABGERUNDET; für „unterschreitet“-Meldungen der
  Ruhezeit (§ 5): 10:59 h bleibt 10:59, nie „11:00“ oder „11.0h“.
"""


def format_hours_hm(hours) -> str:
    minutes = round(float(hours) * 60)
    sign = "-" if minutes < 0 else ""
    minutes = abs(minutes)
    return f"{sign}{minutes // 60}:{minutes % 60:02d}"


def format_hours_hm_over(hours, limit) -> str:
    minutes = round(float(hours) * 60)
    limit_minutes = round(float(limit) * 60)
    if float(hours) > float(limit) and minutes <= limit_minutes:
        minutes = limit_minutes + 1
    sign = "-" if minutes < 0 else ""
    minutes = abs(minutes)
    return f"{sign}{minutes // 60}:{minutes % 60:02d}"


def format_rest_hm(hours) -> str:
    minutes = int(float(hours) * 60 + 1e-9)
    return f"{minutes // 60}:{minutes % 60:02d}"
