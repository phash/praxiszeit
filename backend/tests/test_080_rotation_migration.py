"""#613: Migration 080 — ``working_hours_changes.rotation`` (Wechsel alle N Wochen)."""
import importlib.util
from pathlib import Path

from sqlalchemy import JSON

from app.models import WorkingHoursChange

_MIGRATION = next((Path(__file__).resolve().parents[1] / "alembic" / "versions").glob("*-080_wh_change_rotation.py"))


def _load():
    spec = importlib.util.spec_from_file_location("m080", _MIGRATION)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_model_has_rotation_column_json_none_as_null():
    col = WorkingHoursChange.__table__.c.rotation
    assert col.nullable is True
    assert isinstance(col.type, JSON)
    assert col.type.none_as_null is True


def test_revision_chain():
    mod = _load()
    assert mod.revision == "080_wh_change_rotation"
    assert mod.down_revision == "079_shift_plan_rotation"
    assert len(mod.revision) <= 32


def test_downgrade_refuses_rows_with_rotation():
    text = _MIGRATION.read_text(encoding="utf-8")
    body = text.split("def downgrade", 1)[1]
    assert "rotation IS NOT NULL" in body
    assert "RuntimeError" in body
