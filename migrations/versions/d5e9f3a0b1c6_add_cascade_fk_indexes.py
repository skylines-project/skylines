# revision identifiers, used by Alembic.
revision = "d5e9f3a0b1c6"
down_revision = "c4d8e2f1a903"

from alembic import op


def upgrade():
    with op.get_context().autocommit_block():
        # Cascade FK index on tracking_sessions.pilot_id
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_tracking_sessions_pilot_id "
            "ON tracking_sessions (pilot_id)"
        )

        # Cascade FK index on flights.model_id
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_flights_model_id "
            "ON flights (model_id)"
        )

        # Cascade FK index on flights.landing_airport_id
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_flights_landing_airport_id "
            "ON flights (landing_airport_id)"
        )

        # Cascade FK index on flight_comments.user_id
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_flight_comments_user_id "
            "ON flight_comments (user_id)"
        )

        # Cascade FK index on token.user_id
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_token_user_id "
            "ON token (user_id)"
        )


def downgrade():
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_token_user_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_flight_comments_user_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_flights_landing_airport_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_flights_model_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_tracking_sessions_pilot_id")
