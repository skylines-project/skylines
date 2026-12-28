"""Tests for _grant_mapserver_access in skylines/commands/database.py.

Verifies that REVOKE CREATE ON SCHEMA public FROM PUBLIC runs even when
no password is provided, blocking non-owner roles from creating objects.
"""

from __future__ import absolute_import

import pytest
from sqlalchemy import text

from skylines.database import db


def test_grant_mapserver_revokes_create_from_public(db_session, app):
    """_grant_mapserver_access(password=None) revokes CREATE from PUBLIC.

    After the call:
    - mapserver can SELECT from geometry_columns (a GIS metadata table)
    - mapserver cannot CREATE TABLE in schema public
    - the app role (superuser/owner) can still CREATE TABLE
    """
    from skylines.commands.database import _grant_mapserver_access

    with app.app_context():
        conn = db.engine.connect()
        # Use AUTOCOMMIT so role creation commits immediately
        conn = conn.execution_options(isolation_level="AUTOCOMMIT")

        try:
            # Clean up any existing mapserver role (DROP OWNED BY first to
            # remove dependent privileges, then DROP ROLE)
            if conn.execute(
                text("SELECT 1 FROM pg_roles WHERE rolname = 'mapserver'")
            ).fetchone():
                conn.execute(text("DROP OWNED BY mapserver"))
                conn.execute(text("DROP ROLE mapserver"))

            # Create the mapserver role with a password first (so it exists)
            conn.execute(
                text("CREATE ROLE mapserver WITH LOGIN PASSWORD 'test_password'")
            )

            # Now call _grant_mapserver_access with NO password
            # This should still run REVOKE CREATE ON SCHEMA public FROM PUBLIC
            _grant_mapserver_access(password=None)

            # Verify mapserver can SELECT from geometry_columns
            conn.execute(text("SET ROLE mapserver"))
            result = conn.execute(
                text("SELECT COUNT(*) FROM geometry_columns")
            ).scalar()
            assert result is not None  # SELECT succeeded

            # Verify mapserver CANNOT create a table in public schema
            with pytest.raises(Exception) as exc_info:
                conn.execute(text("CREATE TABLE public.test_mapserver_create (id int)"))
            assert "permission denied" in str(exc_info.value).lower()

            # Reset to the app role (superuser)
            conn.execute(text("RESET ROLE"))

            # Verify the app role CAN still create tables
            conn.execute(text("CREATE TABLE public.test_app_create (id int)"))
            conn.execute(text("DROP TABLE public.test_app_create"))

        finally:
            # Cleanup: reset role and drop mapserver (with dependent privileges)
            conn.execute(text("RESET ROLE"))
            if conn.execute(
                text("SELECT 1 FROM pg_roles WHERE rolname = 'mapserver'")
            ).fetchone():
                conn.execute(text("DROP OWNED BY mapserver"))
                conn.execute(text("DROP ROLE mapserver"))
            conn.close()
