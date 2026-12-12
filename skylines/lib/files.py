# -*- coding: utf-8 -*-
"""This library helps storing data files in the server file system."""

import os
import shutil
import re

from flask import current_app

from skylines.lib.types import is_string, is_bytes


class InvalidPathError(Exception):
    """Path escapes SKYLINES_FILES_PATH or points to a missing file."""

    pass


igc_filename_numbers_regex = re.compile(r"([\w_-]+)_(\d+)")


def sanitise_filename(name):
    assert is_string(name)

    # strip the parent directory name
    name = os.path.basename(name)

    # replace all non-ASCII or dangerous characters
    if is_bytes(name):
        name = re.sub(br"[^-_.a-zA-Z0-9]", "_", name)

        # convert to unicode string
        name = name.decode("ascii")
    else:
        name = re.sub(r"[^-_.a-zA-Z0-9]", "_", name)

    # dots at the beginning of a file name are "special", remove them
    name = name.lstrip(".")

    # normalise to lower case
    name = name.lower()

    # empty file names are illegal, replace
    if name == "":
        name = u"empty"
    return name


def filename_to_path(name):
    assert is_string(name)

    return os.path.join(current_app.config["SKYLINES_FILES_PATH"], name)


def safe_filename_to_path(name):
    """Resolve filename to full path, validating containment and existence.

    Raises InvalidPathError if the resolved path escapes SKYLINES_FILES_PATH
    (e.g. via symlinks or ".." components) or if the file does not exist.
    """
    assert is_string(name)

    files_path = current_app.config["SKYLINES_FILES_PATH"]
    real_base = os.path.realpath(files_path)
    candidate = os.path.join(files_path, name)

    try:
        real_path = os.path.realpath(candidate)
    except UnicodeEncodeError:
        raise InvalidPathError("File not found: {!r}".format(name))

    # Path containment: resolved path must start with base directory + separator.
    # This prevents sibling-prefix collisions (e.g. /files2/...) and rejects
    # real_path == real_base since the directory itself is not a valid file.
    real_base_prefix = real_base.rstrip(os.sep) + os.sep
    if not real_path.startswith(real_base_prefix):
        raise InvalidPathError("Path escapes files directory: {!r}".format(name))

    if not os.path.isfile(real_path):
        raise InvalidPathError("File not found: {!r}".format(name))

    return real_path


def open_file(name):
    assert is_string(name)

    return open(filename_to_path(name), "rb")


def next_filename(name):
    assert is_string(name)

    i = name.rfind(".")

    match = igc_filename_numbers_regex.match(name[:i])

    try:
        number = int(match.group(2))
        return "%s_%i%s" % (match.group(1), number + 1, name[i:])

    except AttributeError:
        pass

    return "%s_1%s" % (name[:i], name[i:])


def add_file(name, f):
    assert is_string(name)

    while True:
        path = filename_to_path(name)
        if not os.access(path, os.F_OK):
            break
        name = next_filename(name)

    dest = open(path, "wb")
    shutil.copyfileobj(f, dest)
    dest.close()

    return name


def delete_file(name):
    assert is_string(name)

    path = filename_to_path(name)
    try:
        os.unlink(path)
    except OSError:
        pass
