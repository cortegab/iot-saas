"""create assistant_requests

Revision ID: d4f8b2c6e0a5
Revises: c3e7a1b5d9f4
Create Date: 2026-12-18T17:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4f8b2c6e0a5"
down_revision: str | Sequence[str] | None = "c3e7a1b5d9f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema.

    Assistant usage (app.assistant): one row per question, tokens only, for
    the monthly quota. Standard single-tenant RLS predicate (CLAUDE.md §9.4).
    """
    op.create_table(
        "assistant_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("channel", sa.String(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cache_read_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("channel IN ('web', 'alexa')", name="ck_assistant_requests_channel"),
    )
    op.execute(
        "CREATE INDEX ix_assistant_requests_tenant_time ON assistant_requests (tenant_id, created_at)"
    )
    op.execute("ALTER TABLE assistant_requests ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE assistant_requests FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON assistant_requests
          USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
          WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON assistant_requests TO iot_app")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON assistant_requests")
    op.drop_table("assistant_requests")
