from __future__ import absolute_import


import pytest
from click.testing import CliRunner

try:
    from unittest.mock import patch
except ImportError:
    from mock import patch

from skylines.commands import manager


def test_root_help():
    result = CliRunner().invoke(manager, ["--help"])
    assert result.exit_code == 0, result.output
    assert "runserver" in result.output


@pytest.mark.parametrize(
    "group, command",
    [
        ("aircraft", "add_model"),
        ("celery", "runworker"),
        ("db", "grant_mapserver"),
        ("flights", "analyze"),
        ("import", "cup"),
        ("import", "welt2000"),
        ("migrate", "upgrade"),
        ("notifications", "mark-all-unread"),
        ("tracking", "runserver"),
        ("users", "merge"),
    ],
)
def test_group_help(app, group, command):
    with patch("skylines.commands._create_app", return_value=app):
        result = CliRunner().invoke(manager, [group, "--help"])
    assert result.exit_code == 0, result.output
    assert command in result.output


def test_celery_runworker_starts_worker(app):
    with patch("skylines.commands._create_app", return_value=app), patch(
        "skylines.commands.celery.create_celery_app"
    ) as create_celery_app, patch(
        "skylines.commands.celery.celery.worker_main"
    ) as worker_main:
        result = CliRunner().invoke(manager, ["celery", "runworker"])

    assert result.exit_code == 0, result.output
    create_celery_app.assert_called_once_with()
    worker_main.assert_called_once_with(["worker", "--loglevel=INFO"])


def test_missing_config_exits_with_error():
    result = CliRunner().invoke(manager, ["-c", "missing.py", "aircraft", "kind_enum"])
    assert result.exit_code == 1
    assert 'Config file "missing.py" not found.' in result.output


def test_command_runs_in_app_context(app, db_session):
    with patch("skylines.commands.create_app", return_value=app):
        result = CliRunner().invoke(manager, ["tracking", "delete-old"])
    assert result.exit_code == 0, result.output
    assert "live tracking" in result.output
