# -*- coding: utf-8 -*-
"""Scratch PostgreSQL databases for schema-bootstrap command tests."""

import os
import subprocess
import sys
import textwrap

import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT


def _pg_connect(dbname):
    return psycopg2.connect(
        dbname=dbname,
        user=os.environ.get("PGUSER", "postgres"),
        password=os.environ.get("PGPASSWORD", "postgres"),
        host=os.environ.get("PGHOST", "127.0.0.1"),
    )


def create_scratch_database(name, with_extensions=True):
    """Create an empty database; optionally enable PostGIS + fuzzystrmatch."""
    drop_scratch_database(name)

    conn = _pg_connect("postgres")
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    try:
        cur = conn.cursor()
        cur.execute("CREATE DATABASE {}".format(name))
        cur.close()
    finally:
        conn.close()

    if with_extensions:
        conn = _pg_connect(name)
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        try:
            cur = conn.cursor()
            cur.execute("CREATE EXTENSION IF NOT EXISTS postgis")
            cur.execute("CREATE EXTENSION IF NOT EXISTS postgis_raster")
            cur.execute("CREATE EXTENSION IF NOT EXISTS fuzzystrmatch")
            cur.close()
        finally:
            conn.close()


def drop_scratch_database(name):
    conn = _pg_connect("postgres")
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = %s AND pid <> pg_backend_pid()",
            (name,),
        )
        cur.execute("DROP DATABASE IF EXISTS {}".format(name))
        cur.close()
    finally:
        conn.close()


def write_scratch_config(path, dbname):
    content = textwrap.dedent("""\
        TESTING = True
        SQLALCHEMY_DATABASE_URI = "postgresql:///{dbname}"
        SQLALCHEMY_TRACK_MODIFICATIONS = False
        SKYLINES_FILES_PATH = "/tmp/skylines-files-{dbname}"
        SKYLINES_TEMPORARY_DIR = "/tmp/skylines-tmp-{dbname}"
        SECRET_KEY = "scratch-test-secret"
        """).format(dbname=dbname)
    with open(path, "w") as handle:
        handle.write(content)
    return path


def run_manage(config_path, *args):
    env = os.environ.copy()
    env.setdefault("PGHOST", "127.0.0.1")
    env.setdefault("PGUSER", "postgres")
    env.setdefault("PGPASSWORD", "postgres")
    env.pop("SKYLINES_CONFIG", None)

    repo_root = os.path.abspath(
        os.path.join(os.path.dirname(__file__), os.pardir, os.pardir, os.pardir)
    )
    command = [sys.executable, "manage.py", "-c", config_path]
    command.extend(args)
    return subprocess.Popen(
        command,
        cwd=repo_root,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )


def run_manage_check(config_path, *args):
    proc = run_manage(config_path, *args)
    output = proc.communicate()[0]
    if proc.returncode != 0:
        raise AssertionError(
            "manage.py {0} failed ({1}):\n{2}".format(
                " ".join(args), proc.returncode, output
            )
        )
    return output


def public_tables(dbname):
    conn = _pg_connect(dbname)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT tablename FROM pg_tables "
            "WHERE schemaname = 'public' ORDER BY tablename"
        )
        rows = [row[0] for row in cur.fetchall()]
        cur.close()
        return rows
    finally:
        conn.close()


def alembic_version(dbname):
    conn = _pg_connect(dbname)
    try:
        cur = conn.cursor()
        cur.execute("SELECT version_num FROM alembic_version")
        row = cur.fetchone()
        cur.close()
        return row[0] if row else None
    finally:
        conn.close()


def column_exists(dbname, table, column):
    conn = _pg_connect(dbname)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = %s AND column_name = %s",
            (table, column),
        )
        found = cur.fetchone() is not None
        cur.close()
        return found
    finally:
        conn.close()


def execute_sql(dbname, sql, params=None):
    conn = _pg_connect(dbname)
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        rows = None
        if cur.description is not None:
            rows = cur.fetchall()
        conn.commit()
        cur.close()
        return rows
    finally:
        conn.close()
