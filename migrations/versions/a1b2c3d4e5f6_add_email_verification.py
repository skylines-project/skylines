# revision identifiers, used by Alembic.
revision = "a1b2c3d4e5f6"
down_revision = "bce55493f1a3"

from alembic import op
import sqlalchemy as sa


def upgrade():
    # Email verification state. Existing accounts are grandfathered as verified.
    op.add_column(
        "users",
        sa.Column(
            "email_verified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("FALSE"),
        ),
    )
    op.add_column(
        "users",
        sa.Column("verification_token", sa.String(64), nullable=True, unique=True),
    )
    op.add_column(
        "users",
        sa.Column("verification_sent_at", sa.DateTime(), nullable=True),
    )

    # Grandfather all existing accounts as verified
    op.execute("UPDATE users SET email_verified = TRUE")


def downgrade():
    op.drop_column("users", "verification_sent_at")
    op.drop_column("users", "verification_token")
    op.drop_column("users", "email_verified")
