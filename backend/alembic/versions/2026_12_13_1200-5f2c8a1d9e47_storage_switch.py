"""storage switch

Prepares the storage switch of the admin area, which keeps the active store
in the database and moves files between stores in the background.

- `stored_files.storage` names the store that holds each file's bytes. Every
  existing row gets `postgres` when `stored_file_contents` holds its original,
  and otherwise the store `STORAGE__PROVIDER` names, the one the previous
  version read every file from. `seaweedfs`, the old name of the S3 store,
  becomes `s3`.
- `storage_moves` records the runs that move every file into one store or
  check them all.
- The settings row `storage` holds the active store, seeded from
  `STORAGE__PROVIDER` when it is missing.

The provider is read from the environment, or from the file `ENV_FILE`
names, as the backend reads it. Downgrade drops the table, the column and
the settings row; the files stay where they are.

Revision ID: 5f2c8a1d9e47
Revises: 8b41d2c7e9a3
Create Date: 2026-12-13 12:00:00.000000

"""

import os
from collections.abc import Sequence
from datetime import UTC
from datetime import datetime
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "5f2c8a1d9e47"
down_revision: str | None = "8b41d2c7e9a3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PROVIDERS = ("postgres", "local", "s3")
_OLD_NAMES = {"seaweedfs": "s3"}

_json = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")

settings = sa.table(
    "settings",
    sa.column("section", sa.String),
    sa.column("data", _json),
    sa.column("changed", sa.DateTime(timezone=True)),
)


def _env_provider() -> str:
    """STORAGE__PROVIDER from the environment, else from ENV_FILE, else the
    default `postgres`. An unknown value counts as `postgres`."""
    value = os.environ.get("STORAGE__PROVIDER")
    env_file = os.environ.get("ENV_FILE")
    if value is None and env_file and Path(env_file).is_file():
        for line in Path(env_file).read_text(encoding="utf-8").splitlines():
            key, sep, raw = line.strip().partition("=")
            if sep and key.strip() == "STORAGE__PROVIDER":
                value = raw.strip().strip("'\"")
    value = (value or "postgres").strip().lower()
    value = _OLD_NAMES.get(value, value)
    return value if value in _PROVIDERS else "postgres"


def upgrade() -> None:
    provider = _env_provider()
    with op.batch_alter_table("stored_files") as batch_op:
        batch_op.add_column(sa.Column("storage", sa.String(length=16), nullable=True))
    op.execute(
        sa.text(
            "UPDATE stored_files SET storage = CASE WHEN EXISTS ("
            " SELECT 1 FROM stored_file_contents c"
            " WHERE c.file_id = stored_files.id AND c.variant = 'original'"
            ") THEN 'postgres' ELSE :provider END WHERE storage IS NULL"
        ).bindparams(provider=provider)
    )
    with op.batch_alter_table("stored_files") as batch_op:
        batch_op.alter_column("storage", existing_type=sa.String(length=16), nullable=False)
        batch_op.create_index(op.f("ix_stored_files_storage"), ["storage"], unique=False)

    op.create_table(
        "storage_moves",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=16), server_default="move", nullable=False),
        sa.Column("target", sa.String(length=16), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("running_slot", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total", sa.Integer(), server_default="0", nullable=False),
        sa.Column("moved", sa.Integer(), server_default="0", nullable=False),
        sa.Column("failures", _json, server_default=sa.text("'[]'"), nullable=False),
        sa.Column("lease_owner", sa.String(length=64), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current", sa.String(length=255), nullable=True),
        sa.Column("cursor", sa.String(length=64), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_storage_moves")),
        sa.UniqueConstraint("running_slot", name=op.f("uq_storage_moves_running_slot")),
    )

    connection = op.get_bind()
    existing = connection.execute(
        sa.select(settings.c.section).where(settings.c.section == "storage")
    ).first()
    if existing is None:
        connection.execute(
            settings.insert().values(
                section="storage", data={"provider": provider}, changed=datetime.now(UTC)
            )
        )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM settings WHERE section = 'storage'"))
    op.drop_table("storage_moves")
    with op.batch_alter_table("stored_files") as batch_op:
        batch_op.drop_index(op.f("ix_stored_files_storage"))
        batch_op.drop_column("storage")
