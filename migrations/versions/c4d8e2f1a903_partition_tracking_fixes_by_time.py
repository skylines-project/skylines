# revision identifiers, used by Alembic.
revision = "c4d8e2f1a903"
down_revision = "a3c7f8e1b2d4"

from datetime import datetime, timedelta

from alembic import op
import sqlalchemy as sa

# Lead time for pre-created future partitions; the `tracking delete-old`
# command keeps this topped up at runtime.
FUTURE_PARTITION_DAYS = 14


def _partition_name(day):
    return "tracking_fixes_" + day.strftime("%Y_%m_%d")


def _create_daily_partitions(parent, start_day, end_day):
    day = start_day
    while day <= end_day:
        next_day = day + timedelta(days=1)
        op.execute(
            "CREATE TABLE IF NOT EXISTS {} PARTITION OF {} "
            "FOR VALUES FROM ('{}') TO ('{}')".format(
                _partition_name(day), parent, day.isoformat(), next_day.isoformat()
            )
        )
        day = next_day


def upgrade():
    conn = op.get_bind()

    # No-op if the table is already partitioned (idempotent re-run)
    relkind = conn.execute(
        sa.text("SELECT relkind FROM pg_class WHERE relname = 'tracking_fixes'")
    ).scalar()
    if relkind == "p":
        return

    # Detach the sequence so it survives the table swap below
    op.execute("ALTER SEQUENCE IF EXISTS tracking_fixes_id_seq OWNED BY NONE")

    op.execute(
        "CREATE TABLE tracking_fixes_new (LIKE tracking_fixes INCLUDING DEFAULTS) "
        "PARTITION BY RANGE (time)"
    )
    # A partitioned table's primary key must include the partition key
    op.execute("ALTER TABLE tracking_fixes_new ADD PRIMARY KEY (id, time)")
    op.execute(
        "ALTER TABLE tracking_fixes_new ADD CONSTRAINT tracking_fixes_pilot_id_fkey "
        "FOREIGN KEY (pilot_id) REFERENCES users (id) ON DELETE CASCADE"
    )

    # Partitions must exist before rows are copied in, otherwise Postgres
    # rejects the INSERT with "no partition of relation found for row"
    min_time = conn.execute(sa.text("SELECT MIN(time) FROM tracking_fixes")).scalar()
    start_day = ((min_time or datetime.utcnow()) - timedelta(days=1)).date()
    # Clamp start_day to at most 30 days ago so a bogus epoch/old MIN(time) row
    # cannot create thousands of daily partitions; ancient rows land in DEFAULT
    earliest_allowed = (datetime.utcnow() - timedelta(days=30)).date()
    start_day = max(start_day, earliest_allowed)
    end_day = (datetime.utcnow() + timedelta(days=FUTURE_PARTITION_DAYS)).date()
    _create_daily_partitions("tracking_fixes_new", start_day, end_day)
    op.execute(
        "CREATE TABLE IF NOT EXISTS tracking_fixes_default "
        "PARTITION OF tracking_fixes_new DEFAULT"
    )

    op.execute("INSERT INTO tracking_fixes_new SELECT * FROM tracking_fixes")
    op.execute("DROP TABLE tracking_fixes")
    op.execute("ALTER TABLE tracking_fixes_new RENAME TO tracking_fixes")
    op.execute(
        "ALTER TABLE tracking_fixes "
        "RENAME CONSTRAINT tracking_fixes_new_pkey TO tracking_fixes_pkey"
    )

    # Re-attach the sequence and sync its value. GREATEST with last_value so
    # the sequence never rewinds (the table may hold few rows while the
    # sequence is far ahead, e.g. after the old-host prune).
    op.execute("ALTER SEQUENCE tracking_fixes_id_seq OWNED BY tracking_fixes.id")
    op.execute(
        "SELECT setval('tracking_fixes_id_seq', GREATEST("
        "(SELECT last_value FROM tracking_fixes_id_seq), "
        "COALESCE((SELECT MAX(id) FROM tracking_fixes), 1)))"
    )

    # Indexes on the partitioned parent cascade to all partitions (PG >= 11).
    # Plain CREATE INDEX (not CONCURRENTLY): the table rewrite above already
    # holds an exclusive lock, and this migration is meant for a quiet window.
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_tracking_fixes_time ON tracking_fixes (time)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS tracking_fixes_pilot_time "
        "ON tracking_fixes (pilot_id, time)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_tracking_fixes_location "
        "ON tracking_fixes USING gist (location)"
    )


def downgrade():
    conn = op.get_bind()

    relkind = conn.execute(
        sa.text("SELECT relkind FROM pg_class WHERE relname = 'tracking_fixes'")
    ).scalar()
    if relkind != "p":
        return

    # DETACH PARTITION cannot run inside a transaction block on PG < 14
    with op.get_context().autocommit_block():
        _downgrade_partitioned(conn)


def _downgrade_partitioned(conn):
    # Detach the sequence first so DROP TABLE does not drop it too
    op.execute("ALTER SEQUENCE IF EXISTS tracking_fixes_id_seq OWNED BY NONE")

    # Copy all data (parent query reads across attached partitions) into a
    # plain table, then detach and drop the partitions
    op.execute(
        "CREATE TABLE tracking_fixes_old (LIKE tracking_fixes INCLUDING DEFAULTS)"
    )
    op.execute("ALTER TABLE tracking_fixes_old ADD PRIMARY KEY (id)")
    op.execute(
        "ALTER TABLE tracking_fixes_old ADD CONSTRAINT tracking_fixes_pilot_id_fkey "
        "FOREIGN KEY (pilot_id) REFERENCES users (id) ON DELETE CASCADE"
    )
    op.execute("INSERT INTO tracking_fixes_old SELECT * FROM tracking_fixes")

    partitions = conn.execute(
        sa.text(
            "SELECT inhrelid::regclass FROM pg_inherits "
            "WHERE inhparent = 'tracking_fixes'::regclass"
        )
    ).fetchall()
    for (partition,) in partitions:
        op.execute("ALTER TABLE tracking_fixes DETACH PARTITION {}".format(partition))

    op.execute("DROP TABLE tracking_fixes")
    for (partition,) in partitions:
        op.execute("DROP TABLE IF EXISTS {}".format(partition))
    op.execute("ALTER TABLE tracking_fixes_old RENAME TO tracking_fixes")

    # Re-attach the surviving sequence to the restored table
    op.execute("ALTER SEQUENCE tracking_fixes_id_seq OWNED BY tracking_fixes.id")

    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_tracking_fixes_time ON tracking_fixes (time)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS tracking_fixes_pilot_time "
        "ON tracking_fixes (pilot_id, time)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_tracking_fixes_location "
        "ON tracking_fixes USING gist (location)"
    )
