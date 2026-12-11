# revision identifiers, used by Alembic.
revision = "a3c7f8e1b2d4"
down_revision = "58325345d375"

from alembic import op
import sqlalchemy as sa


def upgrade():
    # Widen tracking_fixes.id from Integer to BigInteger
    op.alter_column(
        "tracking_fixes",
        "id",
        existing_type=sa.Integer(),
        type_=sa.BigInteger(),
        existing_nullable=False,
        autoincrement=True,
    )
    # Alter the sequence to use bigint as well
    op.execute("ALTER SEQUENCE tracking_fixes_id_seq AS bigint")

    with op.get_context().autocommit_block():
        # Create time index on tracking_fixes (idempotent)
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_tracking_fixes_time "
            "ON tracking_fixes (time)"
        )

        # Drop redundant pilot_id index (covered by composite index)
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_tracking_fixes_pilot_id")

        # Replace non-unique tracking_key index with unique index
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_users_tracking_key")
        op.execute(
            "CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS ix_users_tracking_key "
            "ON users (tracking_key)"
        )

        # Hot-path FK indexes on flights
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_flights_igc_file_id "
            "ON flights (igc_file_id)"
        )
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_flights_takeoff_airport_id "
            "ON flights (takeoff_airport_id)"
        )

        # Hot-path FK index on users
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_users_club_id "
            "ON users (club_id)"
        )

        # Hot-path FK index on igc_files
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_igc_files_owner_id "
            "ON igc_files (owner_id)"
        )

        # Hot-path FK indexes on notifications
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_notifications_recipient_id "
            "ON notifications (recipient_id)"
        )
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_notifications_event_id "
            "ON notifications (event_id)"
        )

        # Hot-path FK indexes on events
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_events_actor_id "
            "ON events (actor_id)"
        )
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_events_user_id "
            "ON events (user_id)"
        )
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_events_club_id "
            "ON events (club_id)"
        )
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_events_flight_id "
            "ON events (flight_id)"
        )
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_events_flight_comment_id "
            "ON events (flight_comment_id)"
        )


def downgrade():
    with op.get_context().autocommit_block():
        # Drop event indexes
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_events_flight_comment_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_events_flight_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_events_club_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_events_user_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_events_actor_id")

        # Drop notification indexes
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_notifications_event_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_notifications_recipient_id")

        # Drop igc_files index
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_igc_files_owner_id")

        # Drop users club_id index
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_users_club_id")

        # Drop flights indexes
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_flights_takeoff_airport_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_flights_igc_file_id")

        # Restore non-unique tracking_key index
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_users_tracking_key")
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_users_tracking_key "
            "ON users (tracking_key)"
        )

        # Restore pilot_id index
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_tracking_fixes_pilot_id "
            "ON tracking_fixes (pilot_id)"
        )

        # Drop time index
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_tracking_fixes_time")

    # Narrow tracking_fixes.id back to Integer.
    # This only succeeds while all IDs and sequence value are <= 2^31 - 1
    # (pre-overflow rollback).
    op.execute("ALTER SEQUENCE tracking_fixes_id_seq AS integer")
    op.alter_column(
        "tracking_fixes",
        "id",
        existing_type=sa.BigInteger(),
        type_=sa.Integer(),
        existing_nullable=False,
        autoincrement=True,
    )
