"""Tests for the db backup and db restore commands (subprocess is mocked)."""

from datetime import datetime

from click.testing import CliRunner

try:
    from unittest.mock import MagicMock, patch
except ImportError:
    from mock import MagicMock, patch

from skylines.commands import manager


def _proc(returncode=0, stderr=b""):
    """A mocked subprocess.Popen instance with the given exit code."""
    proc = MagicMock()
    proc.returncode = returncode
    proc.communicate.return_value = (b"", stderr)
    proc.wait.return_value = returncode
    return proc


def _invoke(app, args, procs):
    """Run a db command with subprocess.Popen mocked to return `procs` in order."""
    with patch("skylines.commands._create_app", return_value=app), patch(
        "skylines.commands.database.subprocess.Popen"
    ) as popen:
        popen.side_effect = procs
        result = CliRunner().invoke(manager, args)
    return result, popen


def test_backup_builds_pg_dump_args(app, tmp_path, monkeypatch):
    """pg_dump gets --single-transaction, custom format and table exclusions."""
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    output_path = tmp_path / "skylines-20260102-030405.dump.zst"
    output_path.write_bytes(b"x" * 2048)  # mocked zstd creates no file

    pg_dump = _proc()
    zstd = _proc()
    with patch("skylines.commands.database.datetime") as dt_mock:
        dt_mock.utcnow.return_value = datetime(2026, 1, 2, 3, 4, 5)
        result, popen = _invoke(app, ["db", "backup"], [pg_dump, zstd])

    assert result.exit_code == 0, result.output

    cmd = popen.call_args_list[0][0][0]
    assert cmd[0] == "pg_dump"
    assert "--single-transaction" in cmd
    assert cmd[cmd.index("--format") + 1] == "custom"
    assert cmd[cmd.index("--dbname") + 1] == "skylines_test"
    for table in ("elevations", "tracking_fixes", "tracking_fixes_*"):
        assert table in cmd

    # pg_dump output is piped into zstd, which writes the dump file
    zstd_call = popen.call_args_list[1]
    assert zstd_call[0][0] == ["zstd", "-o", str(output_path)]
    assert zstd_call[1]["stdin"] is pg_dump.stdout


def test_backup_reports_failure(app, tmp_path, monkeypatch):
    """A non-zero pg_dump exit code fails the command."""
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    result, _ = _invoke(app, ["db", "backup"], [_proc(returncode=1), _proc()])
    assert result.exit_code == 1
    assert "Backup failed" in result.output


def test_restore_zstd_pipes_into_pg_restore(app, tmp_path):
    """.dump.zst is decompressed with zstd -dc and piped into pg_restore."""
    dump = tmp_path / "skylines-20260102-030405.dump.zst"
    dump.write_bytes(b"fake-zstd-data")

    zstd = _proc()
    pg_restore = _proc()
    result, popen = _invoke(
        app, ["db", "restore", str(dump), "--clean", "--if-exists"], [zstd, pg_restore]
    )

    assert result.exit_code == 0, result.output

    assert popen.call_args_list[0][0][0] == ["zstd", "-dc", str(dump)]

    restore_call = popen.call_args_list[1]
    cmd = restore_call[0][0]
    assert cmd[0] == "pg_restore"
    assert cmd[cmd.index("--dbname") + 1] == "skylines_test"
    assert "--clean" in cmd
    assert "--if-exists" in cmd
    assert restore_call[1]["stdin"] is zstd.stdout


def test_restore_plain_dump_without_flags(app, tmp_path):
    """A plain .dump file is read directly; no --clean/--if-exists by default."""
    dump = tmp_path / "backup.dump"
    dump.write_bytes(b"fake-pg-dump")

    result, popen = _invoke(app, ["db", "restore", str(dump)], [_proc()])

    assert result.exit_code == 0, result.output
    assert popen.call_count == 1  # no zstd involved

    restore_call = popen.call_args_list[0]
    cmd = restore_call[0][0]
    assert cmd[0] == "pg_restore"
    assert "--clean" not in cmd
    assert "--if-exists" not in cmd
    assert restore_call[1]["stdin"].name == str(dump)


def test_restore_reports_failure(app, tmp_path):
    """A non-zero pg_restore exit code fails the command."""
    dump = tmp_path / "backup.dump"
    dump.write_bytes(b"fake-pg-dump")

    result, _ = _invoke(
        app, ["db", "restore", str(dump)], [_proc(returncode=1, stderr=b"boom")]
    )

    assert result.exit_code == 1
    assert "Restore failed" in result.output


def test_restore_rejects_missing_file(app):
    """click.Path(exists=True) rejects a missing dump before any subprocess."""
    with patch("skylines.commands._create_app", return_value=app), patch(
        "skylines.commands.database.subprocess.Popen"
    ) as popen:
        result = CliRunner().invoke(manager, ["db", "restore", "/nonexistent.dump"])

    assert result.exit_code != 0
    popen.assert_not_called()
