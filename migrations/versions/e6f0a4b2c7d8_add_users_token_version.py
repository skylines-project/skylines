# revision identifiers, used by Alembic.
revision = "e6f0a4b2c7d8"
down_revision = "d5e9f3a0b1c6"

from alembic import op
import sqlalchemy as sa


def upgrade():
    op.add_column(
        "users",
        sa.Column(
            "token_version",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )


def downgrade():
    op.drop_column("users", "token_version")
