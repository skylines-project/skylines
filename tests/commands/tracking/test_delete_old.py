"""Tests for the delete_old tracking command.

Verifies that rolling retention correctly preserves recent fixes while
deleting expired ones, especially around midnight UTC.
"""

from __future__ import absolute_import

from datetime import datetime, timedelta

try:
    from unittest.mock import patch
except ImportError:
    from mock import patch

from skylines.model import TrackingFix
from tests.data import add_fixtures, users, live_fix


def test_delete_old_preserves_recent_fixes(db_session, app):
    """Fixes within the 2-week retention window are preserved"""
    utcnow = datetime(year=2020, month=6, day=15, hour=12, minute=0, second=0)
    max_age = timedelta(weeks=2)

    john = users.john()
    # Recent fix (1 hour ago)
    recent_fix = live_fix.create(john, utcnow - timedelta(hours=1), 10, 20)
    # Fix at retention boundary (13 days, 23 hours ago)
    boundary_fix = live_fix.create(john, utcnow - timedelta(days=13, hours=23), 11, 21)
    # Expired fix (15 days ago)
    old_fix = live_fix.create(john, utcnow - timedelta(days=15), 12, 22)

    add_fixtures(db_session, john, recent_fix, boundary_fix, old_fix)

    with patch("skylines.commands.tracking.delete_old.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        with app.app_context():
            result = (
                db_session.query(TrackingFix)
                .filter(TrackingFix.time < utcnow - max_age)
                .delete()
            )
            db_session.commit()

    assert result == 1  # Only the old fix should be deleted
    remaining = TrackingFix.query().all()
    assert len(remaining) == 2
    times = set([fix.time for fix in remaining])
    assert recent_fix.time in times
    assert boundary_fix.time in times


def test_delete_old_at_midnight_preserves_active_flight(db_session, app):
    """Active flight spanning midnight is preserved at 00:00:05 UTC"""
    utcnow = datetime(year=2020, month=7, day=10, hour=0, minute=0, second=5)
    max_age = timedelta(weeks=2)

    john = users.john()

    # Active flight fixes spanning midnight (all within retention)
    fix_2330 = live_fix.create(john, datetime(2020, 7, 9, 23, 30, 0), 10.0, 20.0)
    fix_2355 = live_fix.create(john, datetime(2020, 7, 9, 23, 55, 0), 10.1, 20.1)
    fix_0005 = live_fix.create(john, datetime(2020, 7, 10, 0, 0, 5), 10.2, 20.2)

    # Expired fix (older than 2 weeks)
    old_fix = live_fix.create(john, utcnow - timedelta(weeks=2, days=1), 12, 22)

    add_fixtures(db_session, john, fix_2330, fix_2355, fix_0005, old_fix)

    with patch("skylines.commands.tracking.delete_old.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        with app.app_context():
            result = (
                db_session.query(TrackingFix)
                .filter(TrackingFix.time < utcnow - max_age)
                .delete()
            )
            db_session.commit()

    assert result == 1  # Only the expired fix is deleted
    remaining = TrackingFix.query().all()
    assert len(remaining) == 3

    times = set([fix.time for fix in remaining])
    assert fix_2330.time in times
    assert fix_2355.time in times
    assert fix_0005.time in times


def test_delete_old_multiple_pilots_at_midnight(db_session, app):
    """Multiple pilots with fixes spanning midnight are handled correctly"""
    utcnow = datetime(year=2020, month=8, day=1, hour=0, minute=0, second=10)
    max_age = timedelta(weeks=2)

    john = users.john()
    jane = users.jane()

    # John's active flight
    john_fix_pre = live_fix.create(john, datetime(2020, 7, 31, 23, 59, 50), 10, 20)
    john_fix_post = live_fix.create(john, datetime(2020, 8, 1, 0, 0, 10), 10.1, 20.1)

    # Jane's active flight
    jane_fix_pre = live_fix.create(jane, datetime(2020, 7, 31, 23, 58, 0), 11, 21)
    jane_fix_post = live_fix.create(jane, datetime(2020, 8, 1, 0, 0, 5), 11.1, 21.1)

    # Both have expired fixes
    john_old = live_fix.create(john, utcnow - timedelta(weeks=3), 12, 22)
    jane_old = live_fix.create(jane, utcnow - timedelta(weeks=3), 13, 23)

    add_fixtures(
        db_session,
        john,
        jane,
        john_fix_pre,
        john_fix_post,
        jane_fix_pre,
        jane_fix_post,
        john_old,
        jane_old,
    )

    with patch("skylines.commands.tracking.delete_old.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        with app.app_context():
            result = (
                db_session.query(TrackingFix)
                .filter(TrackingFix.time < utcnow - max_age)
                .delete()
            )
            db_session.commit()

    assert result == 2  # Both expired fixes deleted
    remaining = TrackingFix.query().all()
    assert len(remaining) == 4


def test_delete_old_exactly_at_boundary(db_session, app):
    """Fix exactly at the retention boundary is preserved"""
    utcnow = datetime(year=2020, month=9, day=1, hour=0, minute=0, second=0)
    max_age = timedelta(weeks=2)
    boundary_time = utcnow - max_age

    john = users.john()

    # Fix exactly at boundary (should be preserved, < is strict)
    boundary_fix = live_fix.create(john, boundary_time, 10, 20)
    # Fix 1 second before boundary (should be deleted)
    before_boundary = live_fix.create(
        john, boundary_time - timedelta(seconds=1), 11, 21
    )

    add_fixtures(db_session, john, boundary_fix, before_boundary)

    with patch("skylines.commands.tracking.delete_old.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow

        with app.app_context():
            result = (
                db_session.query(TrackingFix)
                .filter(TrackingFix.time < utcnow - max_age)
                .delete()
            )
            db_session.commit()

    assert result == 1
    remaining = TrackingFix.query().all()
    assert len(remaining) == 1
    assert remaining[0].time == boundary_time


def test_partition_name_for_date():
    from skylines.commands.tracking.delete_old import partition_name_for_date

    assert (
        partition_name_for_date(datetime(2026, 12, 15).date())
        == "tracking_fixes_2026_12_15"
    )


def test_partitions_to_drop_only_fully_expired():
    from skylines.commands.tracking.delete_old import partitions_to_drop

    cutoff = datetime(2026, 12, 15, 0, 0, 0)
    partitions = [
        ("tracking_fixes_2026_12_13", datetime(2026, 12, 13), datetime(2026, 12, 14)),
        ("tracking_fixes_2026_12_14", datetime(2026, 12, 14), datetime(2026, 12, 15)),
        ("tracking_fixes_2026_12_15", datetime(2026, 12, 15), datetime(2026, 12, 16)),
        ("tracking_fixes_default", None, None),
    ]
    # Only partitions whose upper bound is <= cutoff; DEFAULT is never dropped
    assert partitions_to_drop(partitions, cutoff) == [
        "tracking_fixes_2026_12_13",
        "tracking_fixes_2026_12_14",
    ]


def test_partition_helpers_against_real_partitioned_table(db_session):
    """list/ensure/drop partition helpers against a real partitioned table"""
    from sqlalchemy import text
    from skylines.database import db
    from skylines.commands.tracking.delete_old import (
        drop_partitions,
        ensure_future_partitions,
        is_partitioned,
        list_partitions,
        partitions_to_drop,
    )

    parent = "tracking_fixes_parttest"
    # DETACH PARTITION needs autocommit on PG < 14
    conn = db.engine.connect().execution_options(isolation_level="AUTOCOMMIT")
    try:
        conn.execute(text("DROP TABLE IF EXISTS {} CASCADE".format(parent)))
        conn.execute(
            text(
                "CREATE TABLE {} (id bigint, time timestamp) PARTITION BY RANGE (time)".format(
                    parent
                )
            )
        )
        assert is_partitioned(conn, parent)

        now = datetime(2026, 12, 15, 6, 0, 0)
        ensure_future_partitions(conn, now, parent=parent)

        partitions = list_partitions(conn, parent=parent)
        names = [name for name, _, _ in partitions]
        assert "{}_2026_12_15".format(parent) in names
        assert "{}_2026_12_22".format(parent) in names  # 7 days lead
        # bounds parsed correctly
        entry = [p for p in partitions if p[0] == "{}_2026_12_15".format(parent)][0]
        assert entry[1] == datetime(2026, 12, 15)
        assert entry[2] == datetime(2026, 12, 16)

        # nothing dropped before the first partition's upper bound
        assert partitions_to_drop(partitions, datetime(2026, 12, 15)) == []
        # at cutoff == upper bound the partition is fully expired
        assert partitions_to_drop(partitions, datetime(2026, 12, 16)) == [
            "{}_2026_12_15".format(parent)
        ]

        # cutoff past the first day's upper bound -> drop it
        to_drop = partitions_to_drop(partitions, datetime(2026, 12, 17))
        assert to_drop == [
            "{}_2026_12_15".format(parent),
            "{}_2026_12_16".format(parent),
        ]
        drop_partitions(conn, to_drop, parent=parent)
        remaining = [name for name, _, _ in list_partitions(conn, parent=parent)]
        assert "{}_2026_12_15".format(parent) not in remaining
        assert "{}_2026_12_17".format(parent) in remaining
    finally:
        conn.execute(text("DROP TABLE IF EXISTS {} CASCADE".format(parent)))
        conn.close()


def test_delete_old_command_respects_configured_retention(db_session, app):
    """On a non-partitioned table the command falls back to DELETE with the
    configured TRACKING_RETENTION_HOURS window"""
    from skylines.commands.tracking.delete_old import DeleteOld

    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    app.config["TRACKING_RETENTION_HOURS"] = 48

    john = users.john()
    recent_fix = live_fix.create(john, utcnow - timedelta(hours=47), 10, 20)
    old_fix = live_fix.create(john, utcnow - timedelta(hours=49), 11, 21)
    add_fixtures(db_session, john, recent_fix, old_fix)

    with patch("skylines.commands.tracking.delete_old.datetime") as datetime_mock:
        datetime_mock.utcnow.return_value = utcnow
        with app.app_context():
            DeleteOld().run()

    remaining = TrackingFix.query().all()
    assert len(remaining) == 1
    assert remaining[0].time == recent_fix.time


def test_delete_old_partitioned_at_midnight(db_session, app):
    """DeleteOld().run() on a partitioned table at 00:00:05 UTC: pre-midnight
    fixes inside the rolling window survive, fully expired partitions drop"""
    from sqlalchemy import text
    from skylines.database import db
    import skylines.commands.tracking.delete_old as delete_old
    from skylines.commands.tracking.delete_old import DeleteOld

    parent = "tracking_fixes_midnight_test"
    utcnow = datetime(2026, 7, 10, 0, 0, 5)  # just past midnight UTC
    app.config["TRACKING_RETENTION_HOURS"] = 48

    conn = db.engine.connect().execution_options(isolation_level="AUTOCOMMIT")
    try:
        conn.execute(text("DROP TABLE IF EXISTS {} CASCADE".format(parent)))
        conn.execute(
            text(
                "CREATE TABLE {} (id bigint, time timestamp, pilot_id int) "
                "PARTITION BY RANGE (time)".format(parent)
            )
        )
        # Partitions around the cutoff and around midnight
        for day in ["2026_07_07", "2026_07_08", "2026_07_09", "2026_07_10"]:
            y, m, d = [int(x) for x in day.split("_")]
            start = datetime(y, m, d)
            end = start + timedelta(days=1)
            conn.execute(
                text(
                    "CREATE TABLE {}_{} PARTITION OF {} FOR VALUES FROM ('{}') TO ('{}')".format(
                        parent, day, parent, start, end
                    )
                )
            )
        conn.execute(
            text(
                "CREATE TABLE {}_default PARTITION OF {} DEFAULT".format(parent, parent)
            )
        )
        # Rows: expired (in 07-07 partition), pre-midnight active, post-midnight
        conn.execute(
            text(
                "INSERT INTO {} (id, time, pilot_id) VALUES "
                "(1, '2026-07-07 12:00:00', 1), "
                "(2, '2026-07-09 23:30:00', 1), "
                "(3, '2026-07-09 23:55:00', 1), "
                "(4, '2026-07-10 00:00:05', 1)".format(parent)
            )
        )

        class FakeDatetime(datetime):
            @classmethod
            def utcnow(cls):
                return utcnow

        old_table = delete_old.TRACKING_FIXES_TABLE
        delete_old.TRACKING_FIXES_TABLE = parent
        try:
            # subclass, not a Mock: list_partitions() calls datetime.strptime
            with patch("skylines.commands.tracking.delete_old.datetime", FakeDatetime):
                with app.app_context():
                    DeleteOld().run()
        finally:
            delete_old.TRACKING_FIXES_TABLE = old_table

        # 07-07 partition fully expired (upper bound 07-08 00:00 <= cutoff) -> dropped
        # 07-08 partition: upper bound 07-09 00:00 > cutoff -> kept
        remaining = [
            name for name, _, _ in delete_old.list_partitions(conn, parent=parent)
        ]
        assert "{}_2026_07_07".format(parent) not in remaining
        assert "{}_2026_07_08".format(parent) in remaining

        rows = conn.execute(
            text("SELECT id, time FROM {} ORDER BY id".format(parent))
        ).fetchall()
        assert [r[0] for r in rows] == [2, 3, 4]  # only the expired row is gone
    finally:
        conn.execute(text("DROP TABLE IF EXISTS {} CASCADE".format(parent)))
        conn.close()


def test_retention_timedelta_rejects_zero_or_negative(app):
    """retention_timedelta() raises ValueError for hours < 1"""
    import pytest
    from skylines.commands.tracking.delete_old import retention_timedelta

    with app.app_context():
        app.config["TRACKING_RETENTION_HOURS"] = 0
        with pytest.raises(ValueError) as exc:
            retention_timedelta()
        assert "must be >= 1" in str(exc.value)

        app.config["TRACKING_RETENTION_HOURS"] = -5
        with pytest.raises(ValueError) as exc:
            retention_timedelta()
        assert "must be >= 1" in str(exc.value)

        app.config["TRACKING_RETENTION_HOURS"] = 1
        td = retention_timedelta()
        assert td == timedelta(hours=1)


def test_drop_partitions_rejects_invalid_name(db_session):
    """drop_partitions() raises ValueError for names not matching expected pattern"""
    import pytest
    from sqlalchemy import text
    from skylines.database import db
    from skylines.commands.tracking.delete_old import drop_partitions

    parent = "tracking_fixes_validate_test"
    conn = db.engine.connect().execution_options(isolation_level="AUTOCOMMIT")
    try:
        conn.execute(text("DROP TABLE IF EXISTS {} CASCADE".format(parent)))
        conn.execute(
            text(
                "CREATE TABLE {} (id bigint, time timestamp) PARTITION BY RANGE (time)".format(
                    parent
                )
            )
        )
        # Malicious or malformed partition names should be rejected
        with pytest.raises(ValueError) as exc:
            drop_partitions(conn, ["other_table_2026_01_01"], parent=parent)
        assert "does not match expected pattern" in str(exc.value)

        with pytest.raises(ValueError) as exc:
            drop_partitions(conn, ["{}_malformed".format(parent)], parent=parent)
        assert "does not match expected pattern" in str(exc.value)

        with pytest.raises(ValueError) as exc:
            drop_partitions(
                conn,
                ["tracking_fixes_validate_test; DROP TABLE users--"],
                parent=parent,
            )
        assert "does not match expected pattern" in str(exc.value)
    finally:
        conn.execute(text("DROP TABLE IF EXISTS {} CASCADE".format(parent)))
        conn.close()


def test_drop_before_ensure_handles_default_stragglers(db_session, app, caplog):
    """Drop/cleanup runs BEFORE ensure_future_partitions; a conflicting row in
    DEFAULT skips that day's partition (with warning) but subsequent days are
    still created."""
    import logging
    from sqlalchemy import text
    from skylines.database import db
    import skylines.commands.tracking.delete_old as delete_old
    from skylines.commands.tracking.delete_old import DeleteOld

    parent = "tracking_fixes_order_test"
    utcnow = datetime(2026, 12, 15, 12, 0, 0)
    app.config["TRACKING_RETENTION_HOURS"] = 48
    # cutoff = 2026-12-13 12:00:00

    conn = db.engine.connect().execution_options(isolation_level="AUTOCOMMIT")
    try:
        conn.execute(text("DROP TABLE IF EXISTS {} CASCADE".format(parent)))
        conn.execute(
            text(
                "CREATE TABLE {} (id bigint, time timestamp, pilot_id int) "
                "PARTITION BY RANGE (time)".format(parent)
            )
        )
        # Expired partition (upper bound 2026-12-13 <= cutoff 2026-12-13 12:00)
        conn.execute(
            text(
                "CREATE TABLE {}_2026_12_12 PARTITION OF {} "
                "FOR VALUES FROM ('2026-12-12') TO ('2026-12-13')".format(
                    parent, parent
                )
            )
        )
        # Today's partition
        conn.execute(
            text(
                "CREATE TABLE {}_2026_12_15 PARTITION OF {} "
                "FOR VALUES FROM ('2026-12-15') TO ('2026-12-16')".format(
                    parent, parent
                )
            )
        )
        conn.execute(
            text(
                "CREATE TABLE {}_default PARTITION OF {} DEFAULT".format(parent, parent)
            )
        )
        # Expired straggler in DEFAULT (id=1, before cutoff)
        # Future-dated row in DEFAULT (id=2, will block 2026-12-16 partition)
        conn.execute(
            text(
                "INSERT INTO {} (id, time, pilot_id) VALUES "
                "(1, '2026-12-11 10:00:00', 1), "
                "(2, '2026-12-16 10:00:00', 1)".format(parent)
            )
        )

        class FakeDatetime(datetime):
            @classmethod
            def utcnow(cls):
                return utcnow

        old_table = delete_old.TRACKING_FIXES_TABLE
        delete_old.TRACKING_FIXES_TABLE = parent
        try:
            with caplog.at_level(logging.WARNING):
                with patch(
                    "skylines.commands.tracking.delete_old.datetime", FakeDatetime
                ):
                    with app.app_context():
                        # Should complete without raising; blocked day is skipped
                        DeleteOld().run()
        finally:
            delete_old.TRACKING_FIXES_TABLE = old_table

        # Expired partition SHOULD be dropped
        partitions = conn.execute(
            text(
                "SELECT c.relname FROM pg_inherits i "
                "JOIN pg_class c ON c.oid = i.inhrelid "
                "WHERE i.inhparent = CAST(:parent AS regclass)"
            ),
            parent=parent,
        ).fetchall()
        names = [row[0] for row in partitions]
        assert "{}_2026_12_12".format(parent) not in names  # expired, dropped
        assert "{}_2026_12_15".format(parent) in names  # today, kept

        # Day +1 (2026-12-16) blocked by future row; should be skipped
        assert "{}_2026_12_16".format(parent) not in names

        # Days +2..+7 (2026-12-17 to 2026-12-22) SHOULD still be created
        for day in range(17, 23):
            assert "{}_2026_12_{}".format(parent, day) in names

        # Warning should have been logged for the skipped partition
        assert any(
            "2026_12_16" in record.message and "skipped" in record.message.lower()
            for record in caplog.records
        )

        # Only the future-dated row (id=2) should remain in DEFAULT;
        # the expired straggler (id=1) should have been deleted
        rows = conn.execute(
            text("SELECT id FROM {}_default ORDER BY id".format(parent))
        ).fetchall()
        assert [row[0] for row in rows] == [2]
    finally:
        conn.execute(text("DROP TABLE IF EXISTS {} CASCADE".format(parent)))
        conn.close()
