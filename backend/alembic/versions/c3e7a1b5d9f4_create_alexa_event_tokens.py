"""create alexa_event_tokens

Revision ID: c3e7a1b5d9f4
Revises: b2d6f0a4c8e3
Create Date: 2026-12-18T16:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c3e7a1b5d9f4"
down_revision: str | Sequence[str] | None = "b2d6f0a4c8e3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema.

    Amazon's event-gateway tokens per Alexa account link (app.alexa.events),
    for ChangeReports. Standard single-tenant RLS predicate (CLAUDE.md §9.4,
    same template as create_oauth_grants); deleted with the link.
    """
    op.create_table(
        "alexa_event_tokens",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "grant_id",
            sa.Uuid(),
            sa.ForeignKey("oauth_grants.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("access_token", sa.String(), nullable=False),
        sa.Column("refresh_token", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.execute("CREATE INDEX ix_alexa_event_tokens_tenant ON alexa_event_tokens (tenant_id)")

    op.execute("ALTER TABLE alexa_event_tokens ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE alexa_event_tokens FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON alexa_event_tokens
          USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
          WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON alexa_event_tokens TO iot_app")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON alexa_event_tokens")
    op.drop_table("alexa_event_tokens")
