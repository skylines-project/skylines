import os
import subprocess
from datetime import datetime

import click
from flask_migrate import stamp

from skylines.database import db

manager = click.Group(help="Perform database operations")


@manager.command()
def backup():
    """Create a consistent PostgreSQL backup excluding regenerable tables.

    Excludes `elevations` (23 GB, reproducible from SRTM) and `tracking_fixes`
    (transient, 48h rolling retention). Uses --single-transaction for a
    consistent snapshot with no downtime. Compresses with zstd.

    Output path: BACKUP_DIR env var or /home/skylines/code/backups (default,
    mounted from host via backup_data volume in docker-compose).
    Filename: skylines-YYYYMMDD-HHMMSS.dump.zst
    """
    backup_dir = os.environ.get("BACKUP_DIR", "/home/skylines/code/backups")
    os.makedirs(backup_dir, exist_ok=True)

    timestamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    output_path = os.path.join(backup_dir, "skylines-{}.dump.zst".format(timestamp))

    # Build pg_dump command from SQLAlchemy engine URL
    url = db.engine.url
    cmd = [
        "pg_dump",
        "--host",
        url.host or "localhost",
        "--port",
        str(url.port or 5432),
        "--username",
        url.username or "postgres",
        "--dbname",
        url.database,
        "--format",
        "custom",
        "--single-transaction",
        "--exclude-table",
        "elevations",
        "--exclude-table",
        "tracking_fixes",
        "--exclude-table",
        "tracking_fixes_*",  # partitioned child tables
    ]

    env = os.environ.copy()
    if url.password:
        env["PGPASSWORD"] = url.password

    click.echo(
        "Backing up to {} (excluding elevations, tracking_fixes)...".format(output_path)
    )

    # Run pg_dump, pipe through zstd
    pg_dump = subprocess.Popen(cmd, stdout=subprocess.PIPE, env=env)
    zstd = subprocess.Popen(
        ["zstd", "-o", output_path],
        stdin=pg_dump.stdout,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    pg_dump.stdout.close()
    _, stderr = zstd.communicate()
    pg_dump.wait()

    if pg_dump.returncode != 0 or zstd.returncode != 0:
        click.echo("Backup failed: {}".format(stderr.decode()), err=True)
        raise SystemExit(1)

    size = os.path.getsize(output_path)
    click.echo(
        "Backup complete: {} ({:.1f} MB)".format(output_path, size / 1024 / 1024)
    )


@manager.command()
@click.argument("dump_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--clean", is_flag=True, help="Drop objects before recreating them")
@click.option(
    "--if-exists", is_flag=True, help="Skip errors when dropping missing objects"
)
def restore(dump_file, clean, if_exists):
    """Restore a backup created by `db backup` into the configured database.

    Accepts zstd-compressed (.dump.zst, decompressed on the fly) or plain
    pg_dump custom-format files. Stop the api/worker services first so no
    writes hit the database during the restore. Use --clean --if-exists to
    replace the objects of an existing database.
    """
    url = db.engine.url
    cmd = [
        "pg_restore",
        "--host",
        url.host or "localhost",
        "--port",
        str(url.port or 5432),
        "--username",
        url.username or "postgres",
        "--dbname",
        url.database,
    ]
    if clean:
        cmd.append("--clean")
    if if_exists:
        cmd.append("--if-exists")

    env = os.environ.copy()
    if url.password:
        env["PGPASSWORD"] = url.password

    click.echo("Restoring {} into {}...".format(dump_file, url.database))

    # pg_restore reads the archive from stdin; zstd decompresses on the fly
    if dump_file.endswith(".zst"):
        zstd = subprocess.Popen(["zstd", "-dc", dump_file], stdout=subprocess.PIPE)
        stdin = zstd.stdout
    else:
        zstd = None
        stdin = open(dump_file, "rb")

    pg_restore = subprocess.Popen(cmd, stdin=stdin, stderr=subprocess.PIPE, env=env)
    stdin.close()
    _, stderr = pg_restore.communicate()
    if zstd is not None:
        zstd.wait()

    if pg_restore.returncode != 0 or (zstd is not None and zstd.returncode != 0):
        click.echo("Restore failed: {}".format(stderr.decode()), err=True)
        raise SystemExit(1)

    click.echo("Restore complete.")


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


@manager.command()
def create():
    """Initialize the database by creating the necessary tables and indices"""

    # create all tables and indices
    db.create_all()

    # create alembic version table
    stamp()

    # Grant read-only access to mapserver role for GIS tables
    password = os.environ.get("MAPSERVER_PGPASSWORD")
    _grant_mapserver_access(password=password)


@manager.command()
def drop():
    """Drops database tables"""

    if click.confirm("Are you sure you want to lose all your data"):
        db.drop_all()


@manager.command()
def bootstrap():
    """Bootstrap the database with some initial data"""

    from sqlalchemy.exc import IntegrityError

    from skylines.model import User

    admin = User()
    admin.first_name = "Example"
    admin.last_name = "Manager"
    admin.email_address = "manager@somedomain.com"
    admin.password = "managepass"
    admin.admin = True

    user = User()
    user.first_name = "Example"
    user.last_name = "User"
    user.email_address = "example@test.de"
    user.password = "test"
    user.tracking_key = 123456
    user.tracking_delay = 2

    try:
        db.session.add(admin)
        db.session.add(user)
        db.session.commit()
    except IntegrityError as e:
        print(
            "Warning, there was a problem adding your auth data, it may have already been added:",
            e,
        )
        db.session.rollback()


@manager.command("grant_mapserver")
def grant_mapserver():
    """Create/update mapserver role and grant read-only access to GIS tables"""

    password = os.environ.get("MAPSERVER_PGPASSWORD")
    _grant_mapserver_access(password=password)
    if password:
        print("MapServer role created/updated and grants applied")
    else:
        print("MapServer grants applied (MAPSERVER_PGPASSWORD not set, role unchanged)")
