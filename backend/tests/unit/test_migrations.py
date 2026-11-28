"""The Alembic history builds exactly the schema the models declare, and its
data steps convert existing rows, on a throwaway SQLite file."""

import json
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy import text

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from src.bootstrap.migrations import alembic_config
from src.bootstrap.models import Base


def test_migrations_match_the_models(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'migrations.db'}"
    engine = create_engine(url)
    config = alembic_config()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()
    assert diff == []


def test_repeated_unit_abbreviations_are_emptied(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'abbreviations.db'}")
    config = alembic_config()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "2e6a715fa3e2")
        connection.execute(
            text(
                "INSERT INTO units"
                " (id, public_id, code, kind, to_base, sort_order, seed_key, created)"
                " VALUES (1, :a, 'clove', 'count', NULL, 0, 'clove', '2026-01-01'),"
                " (2, :b, 'tbsp', 'volume', 15, 0, 'tbsp', '2026-01-01')"
            ),
            {"a": "00000000000000000000000000000001", "b": "00000000000000000000000000000002"},
        )
        connection.execute(
            text(
                "INSERT INTO unit_translations (unit_id, locale, name, plural_name, abbreviation)"
                " VALUES"
                " (1, 'de-AT', 'Zehe', 'Zehen', 'Zehe'), (1, 'en-GB', 'clove', 'cloves', 'clove'),"
                " (2, 'de-AT', 'Esslöffel', 'Esslöffel', 'EL')"
            )
        )
        base = {"names.de-AT": ["Zehe", "Zehen", "Zehe"], "to_base": None}
        connection.execute(
            text(
                "INSERT INTO seeded_keys (kind, key, seeded_at, base)"
                " VALUES ('unit', 'clove', '2026-01-01', :base)"
            ),
            {"base": json.dumps(base)},
        )
        command.upgrade(config, "head")
        command.upgrade(config, "head")
        rows = connection.execute(
            text("SELECT unit_id, locale, abbreviation FROM unit_translations ORDER BY 1, 2")
        ).all()
        stored = connection.execute(text("SELECT base FROM seeded_keys")).scalar_one()
    engine.dispose()
    assert [tuple(r) for r in rows] == [(1, "de-AT", ""), (1, "en-GB", ""), (2, "de-AT", "EL")]
    assert json.loads(stored) == {"names.de-AT": ["Zehe", "Zehen", ""], "to_base": None}
