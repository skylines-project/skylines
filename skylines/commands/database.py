import os

from flask_script import Manager, prompt_bool
from flask_migrate import stamp

from skylines.database import db

manager = Manager(help="Perform database operations")


def _grant_mapserver_access(password=None):
    """Create or update the mapserver role and grant read-only access to GIS tables.

    If password is provided, creates/updates the mapserver role with that password.
    If password is None, only applies table grants (skips if role doesn't exist).

    Also revokes CREATE on schema public from PUBLIC, which prevents all
    non-owner roles (not just mapserver) from creating objects in public.
    The database owner (superuser running alembic) keeps CREATE via ownership.

    This is idempotent: safe to run on fresh or existing databases.
    """
    from sqlalchemy import text

    # Check if we're on PostgreSQL
    if db.engine.dialect.name != "postgresql":
        return

    conn = db.engine.connect()
    trans = conn.begin()
    try:
        # Check if mapserver role exists
        result = conn.execute(
            text("SELECT 1 FROM pg_roles WHERE rolname = 'mapserver'")
        )
        role_exists = result.fetchone() is not None

        if password is not None:
            # Use format() with %L for safe password quoting (handles special chars)
            if role_exists:
                conn.execute(
                    text(
                        "SELECT set_config('mapserver.temp_pw', :pw, true)"
                    ).bindparams(pw=password)
                )
                conn.execute(
                    text(
                        "DO $$ BEGIN "
                        "EXECUTE format('ALTER ROLE mapserver WITH LOGIN PASSWORD %L', "
                        "current_setting('mapserver.temp_pw')); "
                        "END $$"
                    )
                )
            else:
                conn.execute(
                    text(
                        "SELECT set_config('mapserver.temp_pw', :pw, true)"
                    ).bindparams(pw=password)
                )
                conn.execute(
                    text(
                        "DO $$ BEGIN "
                        "EXECUTE format('CREATE ROLE mapserver WITH LOGIN PASSWORD %L', "
                        "current_setting('mapserver.temp_pw')); "
                        "END $$"
                    )
                )
            role_exists = True

            # Restrict role capabilities
            conn.execute(text("ALTER ROLE mapserver NOCREATEDB NOCREATEROLE"))

            # Schema and PostGIS metadata access
            conn.execute(text("REVOKE ALL ON SCHEMA public FROM mapserver"))
            conn.execute(text("GRANT USAGE ON SCHEMA public TO mapserver"))
            conn.execute(text("GRANT SELECT ON TABLE geometry_columns TO mapserver"))
            conn.execute(text("GRANT SELECT ON TABLE spatial_ref_sys TO mapserver"))

        # Revoke CREATE from PUBLIC so non-owner roles cannot create objects
        # in schema public. The superuser/owner keeps CREATE via ownership.
        # This is idempotent and always runs, even without a password.
        conn.execute(text("REVOKE CREATE ON SCHEMA public FROM PUBLIC"))

        # Verify the REVOKE took effect (non-owner REVOKE only warns)
        if role_exists:
            still_has_create = conn.execute(
                text("SELECT has_schema_privilege('mapserver', 'public', 'CREATE')")
            ).scalar()
            if still_has_create:
                raise RuntimeError(
                    "REVOKE CREATE ON SCHEMA public FROM PUBLIC failed: "
                    "mapserver still has CREATE privilege"
                )

        if not role_exists:
            trans.commit()
            return  # No role, nothing more to do

        # Grant SELECT on GIS tables (use savepoints so missing tables don't abort)
        for table in ("airspace", "airports", "mountain_wave_project"):
            try:
                with conn.begin_nested():
                    conn.execute(
                        text("GRANT SELECT ON TABLE {} TO mapserver".format(table))
                    )
            except Exception:
                pass  # Table may not exist yet, savepoint rolled back

        trans.commit()
    except Exception:
        trans.rollback()
        raise
    finally:
        conn.close()


@manager.command
def create():
    """ Initialize the database by creating the necessary tables and indices """

    # create all tables and indices
    db.create_all()

    # create alembic version table
    stamp()

    # Grant read-only access to mapserver role for GIS tables
    password = os.environ.get("MAPSERVER_PGPASSWORD")
    _grant_mapserver_access(password=password)


@manager.command
def drop():
    """ Drops database tables """

    if prompt_bool("Are you sure you want to lose all your data"):
        db.drop_all()


@manager.command
def bootstrap():
    """ Bootstrap the database with some initial data """

    from tests.data.bootstrap import bootstrap as _bootstrap

    _bootstrap()


@manager.command
def grant_mapserver():
    """ Create/update mapserver role and grant read-only access to GIS tables """

    password = os.environ.get("MAPSERVER_PGPASSWORD")
    _grant_mapserver_access(password=password)
    if password:
        print("MapServer role created/updated and grants applied")
    else:
        print("MapServer grants applied (MAPSERVER_PGPASSWORD not set, role unchanged)")
