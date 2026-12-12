# -*- coding: utf-8 -*-

import os
import pytest

from skylines.lib import files
from skylines.lib.files import InvalidPathError
from skylines.lib.types import is_unicode


@pytest.mark.parametrize(
    "input,expected",
    [
        (b"foo/bar/baz.igc", u"baz.igc"),
        (u"HERR.müller@123.igc", u"herr.m_ller_123.igc"),
        (u"abc/...1234.igc", u"1234.igc"),
        (u"", u"empty"),
    ],
)
def test_sanitise_filename(input, expected):
    output = files.sanitise_filename(input)

    assert is_unicode(output)
    assert output == expected


def test_safe_filename_to_path_missing_file(app, files_folder):
    """safe_filename_to_path raises InvalidPathError for missing files."""
    with app.app_context():
        with pytest.raises(InvalidPathError) as exc_info:
            files.safe_filename_to_path(u"nonexistent.igc")
        assert "File not found" in str(exc_info.value)


def test_safe_filename_to_path_existing_file(app, files_folder):
    """safe_filename_to_path returns resolved path for existing files."""
    with app.app_context():
        files_path = app.config["SKYLINES_FILES_PATH"]
        test_file = os.path.join(files_path, "test.igc")
        with open(test_file, "w") as f:
            f.write("test")

        result = files.safe_filename_to_path(u"test.igc")
        assert result == os.path.realpath(test_file)


def test_safe_filename_to_path_directory_traversal(app, files_folder):
    """safe_filename_to_path rejects paths that escape the files directory."""
    with app.app_context():
        with pytest.raises(InvalidPathError) as exc_info:
            files.safe_filename_to_path(u"../etc/passwd")
        assert "escapes files directory" in str(exc_info.value)


def test_safe_filename_to_path_symlink_escape(app, files_folder):
    """safe_filename_to_path rejects symlinks that point outside files directory."""
    with app.app_context():
        files_path = app.config["SKYLINES_FILES_PATH"]
        symlink_path = os.path.join(files_path, "escape.igc")
        os.symlink("/etc/passwd", symlink_path)

        with pytest.raises(InvalidPathError) as exc_info:
            files.safe_filename_to_path(u"escape.igc")
        assert "escapes files directory" in str(exc_info.value)


def test_safe_filename_to_path_non_ascii_filename(app, files_folder):
    """safe_filename_to_path raises InvalidPathError (not UnicodeEncodeError) for non-ASCII."""
    with app.app_context():
        with pytest.raises(InvalidPathError) as exc_info:
            files.safe_filename_to_path(u"über.igc")
        assert "File not found" in str(exc_info.value)
