# -*- coding: utf-8 -*-
"""Tests for ``db create`` and ``migrate upgrade`` on isolated scratch DBs."""

from __future__ import absolute_import

import os

import pytest

from tests.commands.helpers.scratch_db import (
    alembic_version,
    column_exists,
    create_scratch_database,
    drop_scratch_database,
    execute_sql,
    public_tables,
    run_manage,
    run_manage_check,
    write_scratch_config,
)

MAIN_TABLES = frozenset(
    [
        "users",
        "clubs",
        "flights",
        "igc_files",
        "airports",
        "airspace",
        "mountain_wave_project",
        "tracking_fixes",
        "tracking_sessions",
        "alembic_version",
    ]
)

# Explicit revisions for a real upgrade of users.token_version.
REVISION_BEFORE_TOKEN_VERSION = "d5e9f3a0b1c6"
REVISION_WITH_TOKEN_VERSION = "e6f0a4b2c7d8"


def _alembic_head():
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    repo_root = os.path.abspath(
        os.path.join(os.path.dirname(__file__), os.pardir, os.pardir, os.pardir)
    )
    cfg = Config(os.path.join(repo_root, "migrations", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(repo_root, "migrations"))
    heads = ScriptDirectory.from_config(cfg).get_heads()
    assert len(heads) == 1
    return heads[0]


@pytest.fixture
def scratch_env(tmpdir):
    dbname = "skylines_scratch_{0}".format(os.getpid())
    config_path = str(tmpdir.join("scratch_config.py"))
    write_scratch_config(config_path, dbname)
    create_scratch_database(dbname, with_extensions=True)
    try:
        yield {"dbname": dbname, "config": config_path}
    finally:
        drop_scratch_database(dbname)


def test_db_create_needs_postgis_extension(tmpdir):
    dbname = "skylines_scratch_noext_{0}".format(os.getpid())
    config_path = str(tmpdir.join("noext_config.py"))
    write_scratch_config(config_path, dbname)
    create_scratch_database(dbname, with_extensions=False)
    try:
        proc = run_manage(config_path, "db", "create")
        output = proc.communicate()[0]
        assert proc.returncode != 0
        assert b'type "geometry" does not exist' in output
    finally:
        drop_scratch_database(dbname)


def test_db_create_builds_schema_and_stamps_head(scratch_env):
    run_manage_check(scratch_env["config"], "db", "create")

    tables = set(public_tables(scratch_env["dbname"]))
    missing = MAIN_TABLES - tables
    assert not missing, "missing tables: {0}".format(sorted(missing))
    assert alembic_version(scratch_env["dbname"]) == _alembic_head()


def test_migrate_upgrade_at_head_is_noop(scratch_env):
    run_manage_check(scratch_env["config"], "db", "create")
    before_tables = public_tables(scratch_env["dbname"])
    before_version = alembic_version(scratch_env["dbname"])
    head = _alembic_head()

    output = run_manage_check(scratch_env["config"], "migrate", "upgrade")

    assert alembic_version(scratch_env["dbname"]) == before_version == head
    assert public_tables(scratch_env["dbname"]) == before_tables
    assert b"Running upgrade" not in output


def test_migrate_upgrade_applies_head_revision(scratch_env):
    """Downgrade past token_version, insert a user, upgrade back to head."""
    dbname = scratch_env["dbname"]
    config = scratch_env["config"]

    run_manage_check(config, "db", "create")
    assert column_exists(dbname, "users", "token_version")

    run_manage_check(config, "migrate", "downgrade", REVISION_BEFORE_TOKEN_VERSION)
    assert alembic_version(dbname) == REVISION_BEFORE_TOKEN_VERSION
    assert not column_exists(dbname, "users", "token_version")

    rows = execute_sql(
        dbname,
        """
        INSERT INTO users (
            email_address, first_name, password, created,
            tracking_key, tracking_delay,
            distance_unit, speed_unit, lift_unit, altitude_unit, admin
        ) VALUES (
            %s, %s, %s, now(),
            42, 0,
            1, 1, 1, 1, false
        ) RETURNING id, email_address
        """,
        (u"upgrade-test@example.com", u"Test", u"x" * 128),
    )
    user_id, email = rows[0]

    run_manage_check(config, "migrate", "upgrade", REVISION_WITH_TOKEN_VERSION)
    assert alembic_version(dbname) == REVISION_WITH_TOKEN_VERSION
    assert column_exists(dbname, "users", "token_version")

    run_manage_check(config, "migrate", "upgrade")
    assert alembic_version(dbname) == _alembic_head()

    kept = execute_sql(
        dbname,
        "SELECT id, email_address, token_version FROM users WHERE id = %s",
        (user_id,),
    )
    assert kept == [(user_id, email, 0)]
