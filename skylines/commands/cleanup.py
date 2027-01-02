import logging
from datetime import datetime, timedelta

import click
from flask import current_app

from skylines.database import db
from skylines.lib import files
from skylines.model import Club, Event, IGCFile, RefreshToken, TrackingSession, User

log = logging.getLogger(__name__)

DEFAULT_RECOVERY_KEY_TTL_HOURS = 24
DEFAULT_UNVERIFIED_ACCOUNT_TTL_HOURS = 168  # 7 days
DEFAULT_ACTIVITY_FEED_RETENTION_DAYS = 90
DEFAULT_USER_IP_RETENTION_DAYS = 90


def recovery_key_ttl():
    hours = current_app.config.get(
        "RECOVERY_KEY_TTL_HOURS", DEFAULT_RECOVERY_KEY_TTL_HOURS
    )
    if hours < 1:
        raise ValueError("RECOVERY_KEY_TTL_HOURS must be >= 1, got {}".format(hours))
    return timedelta(hours=hours)


def unverified_account_ttl():
    hours = current_app.config.get(
        "UNVERIFIED_ACCOUNT_TTL_HOURS", DEFAULT_UNVERIFIED_ACCOUNT_TTL_HOURS
    )
    if hours < 1:
        raise ValueError(
            "UNVERIFIED_ACCOUNT_TTL_HOURS must be >= 1, got {}".format(hours)
        )
    return timedelta(hours=hours)


def activity_feed_retention():
    days = current_app.config.get(
        "ACTIVITY_FEED_RETENTION_DAYS", DEFAULT_ACTIVITY_FEED_RETENTION_DAYS
    )
    if days < 1:
        raise ValueError(
            "ACTIVITY_FEED_RETENTION_DAYS must be >= 1, got {}".format(days)
        )
    return timedelta(days=days)


def tracking_retention():
    hours = current_app.config.get("TRACKING_RETENTION_HOURS", 48)
    if hours < 1:
        raise ValueError("TRACKING_RETENTION_HOURS must be >= 1, got {}".format(hours))
    return timedelta(hours=hours)


def user_ip_retention():
    days = current_app.config.get(
        "USER_IP_RETENTION_DAYS", DEFAULT_USER_IP_RETENTION_DAYS
    )
    if days < 1:
        raise ValueError("USER_IP_RETENTION_DAYS must be >= 1, got {}".format(days))
    return timedelta(days=days)


def cleanup_tokens():
    """Delete expired OAuth refresh tokens."""
    now = datetime.utcnow()
    count = (
        db.session.query(RefreshToken)
        .filter(RefreshToken.expires_at < now)
        .delete(synchronize_session=False)
    )
    db.session.commit()
    return count


def cleanup_recovery_keys():
    """Clear expired password recovery keys."""
    cutoff = datetime.utcnow() - recovery_key_ttl()
    count = (
        db.session.query(User)
        .filter(User.recover_key.isnot(None), User.recover_time < cutoff)
        .update(
            {
                User.recover_key: None,
                User.recover_time: None,
                User.recover_ip: None,
            },
            synchronize_session=False,
        )
    )
    db.session.commit()
    return count


def cleanup_tracking_sessions():
    """Delete finished tracking sessions past retention.

    Active sessions (time_finished IS NULL) are never touched.
    """
    cutoff = datetime.utcnow() - tracking_retention()
    count = (
        db.session.query(TrackingSession)
        .filter(
            TrackingSession.time_finished.isnot(None),
            TrackingSession.time_created < cutoff,
        )
        .delete(synchronize_session=False)
    )
    db.session.commit()
    return count


def cleanup_unverified_accounts():
    """Delete unverified user accounts past the TTL.

    Only deletes accounts where email_verified is FALSE and created
    is older than UNVERIFIED_ACCOUNT_TTL_HOURS (default 7 days).

    Physical IGC files are removed from disk before each chunk is
    bulk-deleted; the DB cascades alone would orphan the files.
    Users who own clubs are skipped, mirroring User.delete().
    """
    cutoff = datetime.utcnow() - unverified_account_ttl()

    # club.owner_id is nullable; exclude NULLs so NOT IN keeps matching
    club_owners = db.session.query(Club.owner_id).filter(Club.owner_id.isnot(None))
    query = db.session.query(User).filter(
        User.email_verified == False,  # noqa: E712
        User.created < cutoff,
        ~User.id.in_(club_owners),
    )

    count = 0
    while True:
        batch = query.limit(100).all()
        if not batch:
            break
        for user in batch:
            for row in db.session.query(IGCFile).filter_by(owner_id=user.id):
                files.delete_file(row.filename)
        count += (
            db.session.query(User)
            .filter(User.id.in_([user.id for user in batch]))
            .delete(synchronize_session=False)
        )
        db.session.commit()

    return count


def cleanup_activity_feed():
    """Delete events (and cascaded notifications) past retention.

    Uses a rolling UTC cutoff based on Event.time. Notifications are
    deleted via database ON DELETE CASCADE. Flight comments, flights,
    and user accounts are never touched.
    """
    cutoff = datetime.utcnow() - activity_feed_retention()
    count = (
        db.session.query(Event)
        .filter(Event.time < cutoff)
        .delete(synchronize_session=False)
    )
    db.session.commit()
    return count


def cleanup_user_ips():
    """Null user IP columns past retention (no rows are deleted).

    created_ip is cleared when created is older than the retention window,
    login_ip when login_time is older. Users without a login_time fall back
    to the account creation time (created) for the age check, so a login_ip
    is never retained forever.
    """
    cutoff = datetime.utcnow() - user_ip_retention()
    created_count = (
        db.session.query(User)
        .filter(User.created_ip.isnot(None), User.created < cutoff)
        .update({User.created_ip: None}, synchronize_session=False)
    )
    login_count = (
        db.session.query(User)
        .filter(
            User.login_ip.isnot(None),
            User.login_time.isnot(None),
            User.login_time < cutoff,
        )
        .update({User.login_ip: None}, synchronize_session=False)
    )
    no_login_count = (
        db.session.query(User)
        .filter(
            User.login_ip.isnot(None),
            User.login_time.is_(None),
            User.created < cutoff,
        )
        .update({User.login_ip: None}, synchronize_session=False)
    )
    db.session.commit()
    return created_count + login_count + no_login_count


@click.group(
    help="TTL-based cleanup of expired tokens, keys, sessions, accounts, events and user IPs"
)
def manager():
    pass


@manager.command("tokens")
def tokens_command():
    """Delete expired OAuth refresh tokens."""
    count = cleanup_tokens()
    click.echo("{} expired refresh tokens deleted.".format(count))


@manager.command("recovery-keys")
def recovery_keys_command():
    """Clear expired password recovery keys."""
    count = cleanup_recovery_keys()
    click.echo("{} expired recovery keys cleared.".format(count))


@manager.command("tracking-sessions")
def tracking_sessions_command():
    """Delete finished tracking sessions past retention."""
    count = cleanup_tracking_sessions()
    click.echo("{} old tracking sessions deleted.".format(count))


@manager.command("unverified-accounts")
def unverified_accounts_command():
    """Delete unverified user accounts past TTL."""
    count = cleanup_unverified_accounts()
    click.echo("{} unverified accounts deleted.".format(count))


@manager.command("activity-feed")
def activity_feed_command():
    """Delete old events and cascaded notifications."""
    count = cleanup_activity_feed()
    click.echo("{} old events deleted.".format(count))


@manager.command("user-ips")
def user_ips_command():
    """Null user IP columns past retention."""
    count = cleanup_user_ips()
    click.echo("{} old user IP addresses cleared.".format(count))


@manager.command("all")
def all_command():
    """Run all cleanup tasks."""
    tokens = cleanup_tokens()
    click.echo("{} expired refresh tokens deleted.".format(tokens))
    recovery = cleanup_recovery_keys()
    click.echo("{} expired recovery keys cleared.".format(recovery))
    sessions = cleanup_tracking_sessions()
    click.echo("{} old tracking sessions deleted.".format(sessions))
    unverified = cleanup_unverified_accounts()
    click.echo("{} unverified accounts deleted.".format(unverified))
    events = cleanup_activity_feed()
    click.echo("{} old events deleted.".format(events))
    ips = cleanup_user_ips()
    click.echo("{} old user IP addresses cleared.".format(ips))
