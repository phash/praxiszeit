"""SQLAlchemy 2.1: ``postgresql://`` ohne Treiber bleibt psycopg2.

SQLAlchemy 2.1 nimmt für ``postgresql://`` standardmäßig psycopg 3, das wir
nicht ausliefern. Alle Bestands-URLs (Docker-``.env``, compose,
``praxiszeit-server.py``) haben keinen Treiber — ohne die Registrierung in
``app/__init__.py`` scheiterte jeder Start mit ``No module named 'psycopg'``.
"""
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

import app  # noqa: F401  (registriert den Treiber)


def test_plain_postgresql_url_uses_psycopg2():
    dialect = make_url("postgresql://u:p@localhost/praxiszeit").get_dialect()
    assert dialect.driver == "psycopg2"


def test_engine_for_plain_url_loads_psycopg2_without_connecting():
    engine = create_engine("postgresql://u:p@localhost/praxiszeit")
    try:
        assert engine.dialect.driver == "psycopg2"
        assert engine.dialect.dbapi.__name__ == "psycopg2"
    finally:
        engine.dispose()


def test_explicit_driver_still_wins():
    assert make_url("postgresql+psycopg2://u@h/db").get_dialect().driver == "psycopg2"
