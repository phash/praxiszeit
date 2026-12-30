"""Zentrale Lese-Helfer für ``system_settings`` (#219 Dedup).

Vorher lag dieselbe Query 3× vor (``vacation_requests.get_setting``,
``admin_settings._get_setting`` [tot], ``backup_service._get_setting``) plus
diverse Inline-Reads. Diese Helfer bündeln die Lese-Logik; Schreiber bleiben
bei den jeweiligen Routern/Services.
"""
import re
from datetime import date
from typing import Optional, Tuple

from sqlalchemy.orm import Session

from app.models.system_setting import SystemSetting


def get_setting(db: Session, key: str, tenant_id=None, default: Optional[str] = None) -> Optional[str]:
    """Lies den Roh-Wert eines ``system_settings``-Eintrags.

    ``tenant_id=None`` filtert NICHT nach Tenant (RLS scoped ohnehin); ein
    übergebenes ``tenant_id`` filtert zusätzlich explizit (F-026 belt-and-
    suspenders). Fehlt der Schlüssel, wird ``default`` zurückgegeben.
    """
    q = db.query(SystemSetting).filter(SystemSetting.key == key)
    if tenant_id is not None:
        q = q.filter(SystemSetting.tenant_id == tenant_id)
    s = q.first()
    return s.value if s else default


def get_bool_setting(db: Session, key: str, tenant_id=None, default: bool = False) -> bool:
    """Boolean-Setting (``'true'``/``'false'``, case-insensitive). Fehlt der
    Schlüssel, wird ``default`` zurückgegeben."""
    raw = get_setting(db, key, tenant_id=tenant_id, default=None)
    if raw is None:
        return default
    return raw.strip().lower() == "true"


def get_int_setting(db: Session, key: str, tenant_id=None, default: int = 0) -> int:
    """#376: int-Wert eines Settings; Default bei fehlend/nicht-parsebar."""
    raw = get_setting(db, key, tenant_id=tenant_id, default=None)
    if raw is None:
        return default
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


# #627: Frist der Praxis für Urlaub aus dem Vorjahr, "MM-TT" im Folgejahr; leer = keine Frist.
VACATION_CARRYOVER_DEADLINE_DEFAULT = "vacation_carryover_deadline_default"
CARRYOVER_DEADLINE_ERROR = (
    "Die Frist für Urlaub aus dem Vorjahr muss ein Tag vom 31.03. bis 31.12. sein "
    "(leer = keine Frist)."
)


def parse_carryover_deadline(value: Optional[str]) -> Optional[Tuple[int, int]]:
    """``"MM-TT"`` → (Monat, Tag), leer → None. ``ValueError`` bei ungültigem Datum
    oder einer Frist vor dem 31.03. (kürzer als § 7 Abs. 3 BUrlG)."""
    text = (value or "").strip()
    if not text:
        return None
    if not re.fullmatch(r"\d{2}-\d{2}", text, re.ASCII):
        raise ValueError(text)
    # Nicht-Schaltjahr: die Frist muss es in jedem Jahr geben.
    d = date.fromisoformat(f"2001-{text}")
    if (d.month, d.day) < (3, 31):
        raise ValueError(text)
    return d.month, d.day


def get_carryover_deadline_default(db: Session, tenant_id) -> Optional[Tuple[int, int]]:
    """Frist der Praxis als (Monat, Tag), None = keine Frist (Vorgabe)."""
    try:
        return parse_carryover_deadline(
            get_setting(db, VACATION_CARRYOVER_DEADLINE_DEFAULT, tenant_id=tenant_id))
    except ValueError:
        return None


# Dürfen Administratoren eigene Anträge selbst genehmigen, obwohl es weitere gibt?
# Fehlt der Schlüssel, gilt die Vier-Augen-Regel (Standard aus).
ADMIN_SELF_APPROVAL_ALLOWED = "admin_self_approval_allowed"


SHOW_YEAR_END_OVERTIME_EMPLOYEE_DASHBOARD = (
    "show_year_end_overtime_employee_dashboard"
)

SHOW_YEAR_END_OVERTIME_ADMIN_DASHBOARD = (
    "show_year_end_overtime_admin_dashboard"
)

