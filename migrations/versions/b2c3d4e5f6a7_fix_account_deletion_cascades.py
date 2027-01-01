# revision identifiers, used by Alembic.
revision = "b2c3d4e5f6a7"
down_revision = "a1b2c3d4e5f6"

from alembic import op
import sqlalchemy as sa


def upgrade():
    # igc_files.owner_id: add CASCADE (was no ondelete action)
    op.drop_constraint("igc_files_owner_id_fkey", "igc_files", type_="foreignkey")
    op.create_foreign_key(
        "igc_files_owner_id_fkey",
        "igc_files",
        "users",
        ["owner_id"],
        ["id"],
        ondelete="CASCADE",
    )

    # flights.pilot_id: SET NULL → CASCADE (pilot owns the flight)
    op.drop_constraint("flights_pilot_id_fkey", "flights", type_="foreignkey")
    op.create_foreign_key(
        "flights_pilot_id_fkey",
        "flights",
        "users",
        ["pilot_id"],
        ["id"],
        ondelete="CASCADE",
    )

    # flight_comments.user_id: SET NULL → CASCADE (user owns the comment)
    op.drop_constraint(
        "flight_comments_user_id_fkey", "flight_comments", type_="foreignkey"
    )
    op.create_foreign_key(
        "flight_comments_user_id_fkey",
        "flight_comments",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )

    # clubs.owner_id and flights.co_pilot_id keep SET NULL:
    # - Club ownership is checked in User.delete() (prevent deletion if owner)
    # - Co-pilot doesn't own the flight, SET NULL is correct


def downgrade():
    op.drop_constraint(
        "flight_comments_user_id_fkey", "flight_comments", type_="foreignkey"
    )
    op.create_foreign_key(
        "flight_comments_user_id_fkey",
        "flight_comments",
        "users",
        ["user_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.drop_constraint("flights_pilot_id_fkey", "flights", type_="foreignkey")
    op.create_foreign_key(
        "flights_pilot_id_fkey",
        "flights",
        "users",
        ["pilot_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.drop_constraint("igc_files_owner_id_fkey", "igc_files", type_="foreignkey")
    op.create_foreign_key(
        "igc_files_owner_id_fkey",
        "igc_files",
        "users",
        ["owner_id"],
        ["id"],
    )
