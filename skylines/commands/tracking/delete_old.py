from __future__ import print_function

import logging
import re
from datetime import datetime, timedelta

from flask import current_app
import click
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from skylines.database import db
from skylines.model import TrackingFix

log = logging.getLogger(__name__)

# Partitioned parent table; module-level so tests can point the command at a
# throwaway partitioned table
TRACKING_FIXES_TABLE = "tracking_fixes"

# Days of future partitions to keep pre-created so live ingest never hits a
# missing partition. Run this job at least daily so the lead time never lapses:
# if it does, new fixes land in the DEFAULT partition, and creating a daily
# partition that overlaps those rows would fail.
PARTITION_LEAD_DAYS = 7

_BOUND_RE = re.compile(r"FOR VALUES FROM \('([^']+)'\) TO \('([^']+)'\)")


def partition_name_for_date(day, parent=TRACKING_FIXES_TABLE):
    return "{}_{}".format(parent, day.strftime("%Y_%m_%d"))


def retention_timedelta():
    hours = current_app.config.get("TRACKING_RETENTION_HOURS", 48)
    if hours < 1:
        raise ValueError("TRACKING_RETENTION_HOURS must be >= 1, got {}".format(hours))
    return timedelta(hours=hours)


def is_partitioned(conn, parent=TRACKING_FIXES_TABLE):
    return (
        conn.execute(
            text("SELECT relkind FROM pg_class WHERE relname = :name"), name=parent
        ).scalar()
        == "p"
    )


def list_partitions(conn, parent=TRACKING_FIXES_TABLE):
    """Returns [(name, lower, upper)]; lower/upper are None for DEFAULT."""
    rows = conn.execute(
        text(
            "SELECT c.relname, pg_get_expr(c.relpartbound, c.oid) "
            "FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid "
            "WHERE i.inhparent = CAST(:parent AS regclass)"
        ),
        parent=parent,
    ).fetchall()

    partitions = []
    for name, bound in rows:
        match = _BOUND_RE.search(bound or "")
        if match:
            lower = datetime.strptime(match.group(1), "%Y-%m-%d %H:%M:%S")
            upper = datetime.strptime(match.group(2), "%Y-%m-%d %H:%M:%S")
        else:
            lower = upper = None
        partitions.append((name, lower, upper))
    return partitions


def partitions_to_drop(partitions, cutoff):
    """Names of range partitions whose newest possible row is past the cutoff."""
    return [
        name
        for name, lower, upper in partitions
        if upper is not None and upper <= cutoff
    ]


def ensure_future_partitions(conn, now, parent=TRACKING_FIXES_TABLE):
    today = now.date()
    for i in range(PARTITION_LEAD_DAYS + 1):
        day = today + timedelta(days=i)
        next_day = day + timedelta(days=1)
        partition_name = partition_name_for_date(day, parent)
        try:
            with conn.begin_nested():
                conn.execute(
                    text(
                        "CREATE TABLE IF NOT EXISTS {} PARTITION OF {} "
                        "FOR VALUES FROM ('{}') TO ('{}')".format(
                            partition_name,
                            parent,
                            day.isoformat(),
                            next_day.isoformat(),
                        )
                    )
                )
        except IntegrityError as exc:
            if getattr(exc.orig, "pgcode", None) == "23514":
                log.warning(
                    "Partition %s skipped: conflicting row in DEFAULT for %s",
                    partition_name,
                    day,
                )
                continue
            raise


def drop_partitions(conn, names, parent=TRACKING_FIXES_TABLE):
    expected_re = re.compile(r"^{}_\d{{4}}_\d{{2}}_\d{{2}}$".format(re.escape(parent)))
    for name in names:
        if not expected_re.match(name):
            raise ValueError(
                "Partition name {!r} does not match expected pattern for parent {!r}".format(
                    name, parent
                )
            )
        conn.execute(text("ALTER TABLE {} DETACH PARTITION {}".format(parent, name)))
        conn.execute(text("DROP TABLE IF EXISTS {}".format(name)))


class DeleteOld(object):
    """Drop expired live tracking data: partitions when time-partitioned,
    rows otherwise."""

    def run(self):
        now = datetime.utcnow()
        cutoff = now - retention_timedelta()
        parent = TRACKING_FIXES_TABLE

        # DETACH PARTITION cannot run inside a transaction block on PG < 14
        conn = db.engine.connect().execution_options(isolation_level="AUTOCOMMIT")
        try:
            if is_partitioned(conn, parent):
                # Drop expired partitions and clear stragglers BEFORE creating
                # future partitions. A future-dated row in DEFAULT would block
                # creating that day's partition; dropping first ensures a missed
                # cron or single straggler cannot wedge the job.
                dropped = partitions_to_drop(
                    list_partitions(conn, parent=parent), cutoff
                )
                drop_partitions(conn, dropped, parent=parent)
                stragglers = conn.execute(
                    text("DELETE FROM {}_default WHERE time < :cutoff".format(parent)),
                    cutoff=cutoff,
                ).rowcount
                ensure_future_partitions(conn, now, parent=parent)
                print(
                    "%d live tracking partitions dropped, %d stragglers cleared."
                    % (len(dropped), stragglers)
                )
            else:
                result = (
                    db.session.query(TrackingFix)
                    .filter(TrackingFix.time < cutoff)
                    .delete()
                )
                db.session.commit()
                print("%d live tracking locations cleared." % result)
        finally:
            conn.close()


delete_old_command = click.Command(
    "delete-old",
    callback=DeleteOld().run,
    help=DeleteOld.__doc__,
)
