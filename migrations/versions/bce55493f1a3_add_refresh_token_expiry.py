# revision identifiers, used by Alembic.
revision = "bce55493f1a3"
down_revision = "e6f0a4b2c7d8"

from alembic import op
import sqlalchemy as sa


def upgrade():
    op.add_column(
        "token",
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )
    op.add_column(
        "token",
        sa.Column(
            "expires_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("NOW() + INTERVAL '30 days'"),
        ),
    )
    op.create_index("ix_token_expires_at", "token", ["expires_at"])


def downgrade():
    op.drop_index("ix_token_expires_at", table_name="token")
    op.drop_column("token", "expires_at")
    op.drop_column("token", "created_at")
