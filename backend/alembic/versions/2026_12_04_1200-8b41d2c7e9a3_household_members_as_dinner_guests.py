"""household members as dinner guests

Adds `households.members_as_dinner_guests`, whether the recipe browser starts
with the other members of the household as dinner guests. Every existing
household gets false, so the browser no longer preselects anyone until a
member switches it on. Downgrade drops the column.

Revision ID: 8b41d2c7e9a3
Revises: 3dbe03861e38
Create Date: 2026-12-04 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "8b41d2c7e9a3"
down_revision: str | None = "3dbe03861e38"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "households",
        sa.Column(
            "members_as_dinner_guests",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    with op.batch_alter_table("households") as batch_op:
        batch_op.drop_column("members_as_dinner_guests")
