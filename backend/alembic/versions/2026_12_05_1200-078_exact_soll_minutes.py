"""#592: Soll aus Arbeitszeit-Blöcken minutengenau (6 Nachkommastellen).

Bis 1.26 rundete ``work_blocks_service.derive_targets`` das Tagessoll aus
Blöcken auf 0,01 h (08:00–12:05 = 245 Min → 4,08 statt 4,0833…), die Spalten
``hours_monday…friday``/``weekly_hours`` (``users`` und
``working_hours_changes``) waren ``Numeric(4,2)``. Seit #592 ist das Ist
minutengenau (``TimeEntry.net_hours`` auf 0,000001); mit dem gerundeten Soll
ergäbe ein genau nach Plan gestempelter Tag +0,2 Min (08:00–12:05) bzw.
−0,2 Min (4 h 10) Saldo je Tag.

Diese Migration

1. verbreitert ``users``/``working_hours_changes``.``weekly_hours`` und
   ``hours_monday…friday`` sowie ``absences.hours``/``raw_hours`` auf
   ``Numeric(8,6)`` (verlustfrei),
2. rechnet ``hours_*`` und ``weekly_hours`` jeder Zeile MIT Blöcken des
   Blockmodells (``blocks``/``work_blocks`` gesetzt, ``pause_minutes`` an allen
   fünf Tagen eine Zahl) neu aus ihren Blöcken — dieselbe Rechnung wie
   ``work_blocks_service.minutes_to_soll_hours`` (hier als Kopie, Migrationen
   importieren keine App-Services). Nur, wenn der gespeicherte Wert jedes Tages
   dem auf 0,01 gerundeten neuen entspricht (sonst stammt er nicht aus den
   Blöcken und bleibt stehen). Altfenster aus 073 (``pause_minutes`` NULL) und
   Zeilen ohne Blöcke (von Hand eingetragene Stunden) bleiben unverändert,
3. zieht die ``hours`` gebuchter Abwesenheiten auf das neue Tagessoll nach,
   wo sich altes (auf 0,01 gerundetes) und neues (minutengenaues) Tagessoll
   unterscheiden — Blockzeilen aus Schritt 2 und der gleichmäßige Modus
   (``weekly_hours ÷ work_days_per_week``, 20 h an 3 Tagen: 6,67 → 6,666667;
   ``get_daily_target_for_date`` rundet seit #592 nicht mehr auf 0,01) —, nur
   wo ``hours`` genau dem alten Tagessoll (ganztägig) bzw. dessen Hälfte
   (``half_day``) entspricht; nicht ``OVERTIME``, nicht mit Uhrzeit, nicht Wochenende, nicht
   24./31.12. oder ein verkürzter Tag des Mandanten. Sonst wiche eine
   Krank-Gutschrift (4,08) um 0,2 Min vom neuen Soll (4,083333) ab.
   ``raw_hours`` bleibt (beim Buchen festgeschrieben, nie ändern).

Abgeschlossene Jahre (``YearCarryover``) werden NIE neu berechnet: ihr
eingefrorener Übertrag bleibt, laufende Summen in diesen Jahren können sich um
Minuten von ihm unterscheiden (erwartet, dokumentiert in CHANGELOG 1.27).

Mandantenübergreifend: auf PostgreSQL ``SET LOCAL app.is_superadmin`` (FORCE
RLS, Muster 073/075/077).

Downgrade: Spalten zurück auf ``Numeric(4,2)`` (``round(…, 2)`` — 4,083333 →
4,08, der Stand vor 078; die Wochensumme eines Tagesplans wieder als Σ der
gerundeten Tage). Verlustbehaftet wie jede Präzisionsreduktion
(Präzedenz 069).
"""
import json
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal

from alembic import op
import sqlalchemy as sa

revision = "078_exact_soll_minutes"
down_revision = "077_legacy_half_day"
branch_labels = None
depends_on = None

SCALE = Decimal("0.000001")
CENT = Decimal("0.01")
DAY_COLUMNS = ("hours_monday", "hours_tuesday", "hours_wednesday", "hours_thursday", "hours_friday")
SPECIAL_DAYS = {(12, 24), (12, 31)}
WIDE = sa.Numeric(8, 6)
NARROW = sa.Numeric(4, 2)
COLUMNS = (
    [("users", c, True) for c in DAY_COLUMNS] + [("users", "weekly_hours", False)]
    + [("working_hours_changes", c, True) for c in DAY_COLUMNS]
    + [("working_hours_changes", "weekly_hours", False)]
    + [("absences", "hours", False), ("absences", "raw_hours", True)]
)


def _minutes(hhmm: str) -> int:
    h, m = str(hhmm).split(":")
    return int(h) * 60 + int(m)


def _soll(minutes: int) -> Decimal:
    """= ``work_blocks_service.minutes_to_soll_hours``."""
    return (Decimal(int(minutes)) / Decimal(60)).quantize(SCALE, ROUND_HALF_EVEN)


def _dec(value) -> Decimal:
    return Decimal(str(value)) if value is not None else Decimal("0")


def derive(raw) -> list:
    """Tageswerte (Mo–Fr) aus einer Blockwoche des Blockmodells, sonst ``None``
    (kein JSON, keine fünf Tage, ein ``pause_minutes`` NULL = Altfenster 073,
    oder kein Tag mit Blöcken).

    Review 2026-12: eine strukturell kaputte Woche (Block ohne ``end``,
    ``blocks`` als Objekt, ``HH:MM:SS``, kaputtes JSON) ergibt ``None`` wie in
    der App (``calculation_service._parsed_blocks``) — sonst brach ``upgrade()``
    mit KeyError/TypeError/ValueError ab und das Update blieb hängen. Reiner
    Python-Code, kein DB-Statement im ``try``."""
    try:
        return _derive(raw)
    except (KeyError, TypeError, ValueError, AttributeError):  # JSONDecodeError ⊂ ValueError
        return None


def _derive(raw) -> list:
    if raw is None:
        return None
    week = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(week, list) or len(week) != 5:
        return None
    hours = []
    for day in week:
        if not isinstance(day, dict):
            return None
        pause = day.get("pause_minutes")
        if pause is None or isinstance(pause, bool) or not isinstance(pause, int):
            return None
        blocks = day.get("blocks") or []
        total = sum(_minutes(b["end"]) - _minutes(b["start"]) for b in blocks)
        hours.append(_soll(total - pause) if blocks else Decimal("0").quantize(SCALE))
    if not any(h > 0 for h in hours):
        return None
    return hours


def _plan(row: dict, raw_blocks):
    """(neue Tageswerte, neue Woche) oder ``None``, wenn die Zeile bleibt."""
    if not row["use_daily_schedule"]:
        return None
    new = derive(raw_blocks)
    if new is None:
        return None
    old = [_dec(row[c]) for c in DAY_COLUMNS]
    if any(n.quantize(CENT, ROUND_HALF_EVEN) != o for n, o in zip(new, old)):
        return None  # Wert stammt nicht aus den Blöcken — stehen lassen
    if new == old and sum(new, Decimal("0")) == _dec(row["weekly_hours"]):
        return None  # schon exakt (z. B. nur ganze Viertelstunden)
    return new, sum(new, Decimal("0"))


def _snapshot_row(user_row: dict, changes: list, d):
    """``get_schedule_for_date``: jüngste Verlaufszeile ≤ Datum, sonst die
    User-Zeile; ``track_hours`` davor von der ERSTEN Verlaufszeile (wie 077)."""
    latest = None
    for change in changes:  # nach effective_from aufsteigend
        if change["effective_from"] <= d:
            latest = change
        else:
            break
    if latest is not None:
        return latest, latest["track_hours"]
    return user_row, (changes[0]["track_hours"] if changes else user_row["track_hours"])


def _daily_target(snap: dict, user_row: dict, weekday: int, scale: Decimal) -> Decimal:
    """``get_daily_target_for_date`` für einen Werktag mit Stundenzählung;
    ``scale`` 0,01 = Regel bis 1.26, 0,000001 = seit #592."""
    if snap["use_daily_schedule"]:
        return _dec(snap[DAY_COLUMNS[weekday]]).quantize(scale, ROUND_HALF_EVEN)
    work_days = _dec(snap["work_days_per_week"] if snap["work_days_per_week"] is not None
                     else user_row["work_days_per_week"])
    if work_days == 0:
        return Decimal("0")
    return (_dec(snap["weekly_hours"]) / work_days).quantize(scale, ROUND_HALF_EVEN)


def upgrade() -> None:
    conn = op.get_bind()
    for table, column, nullable in COLUMNS:
        op.alter_column(table, column, existing_type=NARROW, type_=WIDE, existing_nullable=nullable)
    if conn.dialect.name == "postgresql":
        conn.execute(sa.text("SET LOCAL app.is_superadmin = 'true'"))

    cols = ", ".join(("weekly_hours", "use_daily_schedule", "track_hours", "work_days_per_week") + DAY_COLUMNS)
    users = {str(r["id"]): dict(r) for r in conn.execute(sa.text(
        f"SELECT id, tenant_id, work_blocks, {cols} FROM users")).mappings().all()}
    changes: dict = {}
    for r in conn.execute(sa.text(
        f"SELECT id, user_id, effective_from, blocks, {cols} FROM working_hours_changes "
        "ORDER BY user_id, effective_from"
    )).mappings().all():
        changes.setdefault(str(r["user_id"]), []).append(dict(r))
    # Stand VOR Schritt 2 — das alte Tagessoll (Regel bis 1.26) für Schritt 3.
    orig_users = {k: dict(v) for k, v in users.items()}
    orig_changes = {k: [dict(r) for r in rows] for k, rows in changes.items()}

    # Schritt 2: Soll neu aus den Blöcken.
    upd_changes, upd_users = [], []
    for rows in changes.values():
        for r in rows:
            plan = _plan(r, r["blocks"])
            if plan is None:
                continue
            new, weekly = plan
            upd_changes.append({"id": r["id"], "w": weekly, **dict(zip(DAY_COLUMNS, new))})
            r.update(dict(zip(DAY_COLUMNS, new)), weekly_hours=weekly)
    for uid, r in users.items():
        plan = _plan(r, r["work_blocks"])
        if plan is None:
            continue
        new, weekly = plan
        upd_users.append({"id": r["id"], "w": weekly, **dict(zip(DAY_COLUMNS, new))})
        r.update(dict(zip(DAY_COLUMNS, new)), weekly_hours=weekly)
    sets = ", ".join(f"{c} = :{c}" for c in DAY_COLUMNS) + ", weekly_hours = :w"
    if upd_changes:
        conn.execute(sa.text(f"UPDATE working_hours_changes SET {sets} WHERE id = :id"), upd_changes)
    if upd_users:
        conn.execute(sa.text(f"UPDATE users SET {sets} WHERE id = :id"), upd_users)

    # Schritt 3: gebuchte Abwesenheiten, deren Stunden genau dem alten
    # Tagessoll (bzw. der Hälfte) entsprechen, wo sich altes (0,01) und neues
    # (minutengenaues) Tagessoll unterscheiden — Blockzeilen aus Schritt 2 und
    # der gleichmäßige Modus (20 h an 3 Tagen: 6,67 → 6,666667).
    absence_updates = []
    reduced = {(str(t), d) for t, d in conn.execute(
        sa.text("SELECT tenant_id, date FROM reduced_days")).all()}
    for a in conn.execute(sa.text(
        "SELECT id, tenant_id, user_id, date, hours, half_day FROM absences "
        "WHERE start_time IS NULL AND CAST(type AS VARCHAR) <> 'OVERTIME'"
    )).mappings().all():
        uid = str(a["user_id"])
        if uid not in users:
            continue
        d = a["date"]
        if d.weekday() >= 5 or (d.month, d.day) in SPECIAL_DAYS or (str(a["tenant_id"]), d) in reduced:
            continue
        old_snap, tracked = _snapshot_row(orig_users[uid], orig_changes.get(uid, []), d)
        new_snap, _ = _snapshot_row(users[uid], changes.get(uid, []), d)
        if not tracked:
            continue
        old = _daily_target(old_snap, users[uid], d.weekday(), CENT)
        new = _daily_target(new_snap, users[uid], d.weekday(), SCALE)
        if old <= 0 or old == new:
            continue
        hours = _dec(a["hours"])
        if a["half_day"] is True:
            # Buchungspfade rundeten ``round(float / 2, 2)`` (binär, an …5 oft
            # abwärts: round(6,67 / 2, 2) = 3,33) — alle drei Lesarten zulassen.
            halves = {(old / 2).quantize(CENT, ROUND_HALF_EVEN), (old / 2).quantize(CENT, ROUND_HALF_UP),
                      Decimal(str(round(float(old) / 2, 2)))}
            if hours in halves:
                absence_updates.append({"id": a["id"], "h": (new / 2).quantize(SCALE, ROUND_HALF_EVEN)})
        elif hours == old:
            absence_updates.append({"id": a["id"], "h": new})
    if absence_updates:
        conn.execute(sa.text("UPDATE absences SET hours = :h WHERE id = :id"), absence_updates)

    print(f"078: Soll aus Blöcken minutengenau: {len(upd_changes)} Verlaufszeilen, "
          f"{len(upd_users)} Personen, {len(absence_updates)} Abwesenheiten nachgezogen")


def downgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        conn.execute(sa.text("SET LOCAL app.is_superadmin = 'true'"))
    # Tagesplan-Zeilen, deren Wochensumme die Σ der Tageswerte ist, nach dem
    # Runden wieder als Σ der GERUNDETEN Tage (5 × 4,08 = 20,40, nicht
    # round(20,416665) = 20,42) — die Invariante von ``check_mode``.
    exact_sum = " + ".join(f"COALESCE({c}, 0)" for c in DAY_COLUMNS)
    rounded_sum = " + ".join(f"COALESCE(round({c}, 2), 0)" for c in DAY_COLUMNS)
    for table in ("users", "working_hours_changes"):
        conn.execute(sa.text(
            f"UPDATE {table} SET weekly_hours = {rounded_sum} "
            f"WHERE use_daily_schedule AND weekly_hours = {exact_sum} AND weekly_hours <> {rounded_sum}"))
    for table, column, nullable in COLUMNS:
        op.alter_column(table, column, existing_type=WIDE, type_=NARROW, existing_nullable=nullable,
                        postgresql_using=f"round({column}, 2)")
