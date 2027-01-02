# revision identifiers, used by Alembic.
revision = "e8c4f2a91b7d"
down_revision = "b2c3d4e5f6a7"

from alembic import op
import sqlalchemy as sa


def upgrade():
    # Recovery keys are now high-entropy URL-safe tokens (secrets.token_urlsafe)
    # instead of 31-bit integers. to_hex() keeps links from already-sent
    # recovery emails working.
    op.alter_column(
        "users",
        "recover_key",
        existing_type=sa.Integer(),
        type_=sa.String(length=64),
        postgresql_using="to_hex(recover_key)",
    )


def downgrade():
    # URL-safe tokens cannot be mapped back to integers; drop pending keys.
    op.execute("UPDATE users SET recover_key = NULL")
    op.alter_column(
        "users",
        "recover_key",
        existing_type=sa.String(length=64),
        type_=sa.Integer(),
        postgresql_using="recover_key::integer",
    )
