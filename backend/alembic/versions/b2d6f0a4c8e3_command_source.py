"""command source

Revision ID: b2d6f0a4c8e3
Revises: a1c5e9d3f7b2
Create Date: 2026-12-18T15:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b2d6f0a4c8e3"
down_revision: str | Sequence[str] | None = "a1c5e9d3f7b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema.

    Where a command came from, for the command log ("alexa", later
    "assistant"). Null for rule and dashboard commands, which rule_id and
    requested_by already tell apart. The table keeps its RLS policy.
    """
    op.add_column("commands", sa.Column("source", sa.String(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("commands", "source")
