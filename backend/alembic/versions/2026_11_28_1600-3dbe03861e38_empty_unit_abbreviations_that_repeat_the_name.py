"""empty unit abbreviations that repeat the name

A unit's abbreviation now holds only a real short form, and an empty one
means the unit's singular or plural name follows an amount. An abbreviation
that repeats the singular name ("Zehe" for "Zehe") hid the plural, so every
unit translation that holds one gets an empty abbreviation instead. The seed
merge bases of seeded units in `seeded_keys` are normalised the same way, so
a unit someone edited does not turn up as an overridden seed update only
because the seed dropped such an abbreviation. Running it again changes
nothing. Downgrade changes nothing either, since an emptied abbreviation
cannot be told apart from one that was empty before.

Revision ID: 3dbe03861e38
Revises: 2e6a715fa3e2
Create Date: 2026-11-28 16:00:00.000000

"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "3dbe03861e38"
down_revision: str | None = "2e6a715fa3e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

unit_translations = sa.table(
    "unit_translations",
    sa.column("name", sa.String),
    sa.column("abbreviation", sa.String),
)

seeded_keys = sa.table(
    "seeded_keys",
    sa.column("kind", sa.String),
    sa.column("key", sa.String),
    sa.column("base", sa.JSON().with_variant(postgresql.JSONB(), "postgresql")),
)


def _normalised(base: dict[str, Any]) -> dict[str, Any] | None:
    """The base with every repeated abbreviation emptied, or None when it holds none."""
    changed = False
    result = dict(base)
    for field, value in base.items():
        if not field.startswith("names.") or not isinstance(value, list) or len(value) != 3:
            continue
        name, plural, abbreviation = value
        repeats = isinstance(name, str) and isinstance(abbreviation, str) and abbreviation != ""
        if repeats and abbreviation.strip() == name.strip():
            result[field] = [name, plural, ""]
            changed = True
    return result if changed else None


def upgrade() -> None:
    op.execute(
        unit_translations.update()
        .where(
            sa.func.trim(unit_translations.c.abbreviation) == sa.func.trim(unit_translations.c.name)
        )
        .where(unit_translations.c.abbreviation != "")
        .values(abbreviation="")
    )

    connection = op.get_bind()
    rows = connection.execute(
        sa.select(seeded_keys.c.key, seeded_keys.c.base).where(seeded_keys.c.kind == "unit")
    ).all()
    for key, base in rows:
        if not isinstance(base, dict):
            continue
        normalised = _normalised(base)
        if normalised is not None:
            connection.execute(
                seeded_keys.update()
                .where(seeded_keys.c.kind == "unit", seeded_keys.c.key == key)
                .values(base=normalised)
            )


def downgrade() -> None:
    pass
