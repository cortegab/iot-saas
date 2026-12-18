"""create oauth_grants

Revision ID: a1c5e9d3f7b2
Revises: a7d3e9f1c5b8
Create Date: 2026-12-18T14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a1c5e9d3f7b2"
down_revision: str | Sequence[str] | None = "a7d3e9f1c5b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema.

    Account links (app.oauth): one user lets one OAuth client (Alexa) act in
    one workspace. Standard single-tenant RLS predicate (CLAUDE.md §9.4, same
    template as create_push_devices); the refresh token carries the tenant id,
    so the token endpoint sets the tenant context before its lookup and needs
    no SECURITY DEFINER function.
    """
    op.create_table(
        "oauth_grants",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("client_id", sa.String(), nullable=False),
        sa.Column("scopes", sa.ARRAY(sa.String()), nullable=False),
        sa.Column("refresh_hash", sa.String(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        "CREATE INDEX ix_oauth_grants_tenant_user ON oauth_grants (tenant_id, user_id, client_id)"
    )

    op.execute("ALTER TABLE oauth_grants ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE oauth_grants FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON oauth_grants
          USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
          WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON oauth_grants TO iot_app")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON oauth_grants")
    op.drop_table("oauth_grants")
