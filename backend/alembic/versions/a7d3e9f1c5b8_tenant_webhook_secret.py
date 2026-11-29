"""tenant webhook signing secret

Revision ID: a7d3e9f1c5b8
Revises: d9f3b5a7c2e4
Create Date: 2026-11-28T00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7d3e9f1c5b8"
down_revision: str | Sequence[str] | None = "d9f3b5a7c2e4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """QA remediation R5: webhooks are signed (HMAC-SHA256) with a secret per
    workspace, created and rotated from Workspace settings. It's a signing
    key, so it has to be readable to sign with — unlike API keys and device
    credentials, which are only ever verified and stay hashed. tenants already
    has its RLS policy; new columns need nothing more."""
    op.add_column("tenants", sa.Column("webhook_secret", sa.Text(), nullable=True))
    op.add_column(
        "tenants", sa.Column("webhook_secret_created_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("tenants", "webhook_secret_created_at")
    op.drop_column("tenants", "webhook_secret")
