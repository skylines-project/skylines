# -*- coding: utf-8 -*-

import os
import pytest

try:
    from unittest.mock import patch
except ImportError:
    from mock import patch

from skylines.lib import files
from skylines.lib.types import is_unicode
from skylines.model import User, IGCFile
from tests.data import users, igcs


def test_user_delete_deletes_user(db_session):
    john = users.john()
    db_session.add(john)
    db_session.commit()

    john_id = john.id
    assert john_id is not None

    assert db_session.query(User).get(john_id) is not None

    john.delete()
    db_session.commit()

    assert db_session.query(User).get(john_id) is None


@pytest.mark.usefixtures("files_folder")
def test_user_delete_deletes_owned_igc_files(db_session):
    with open(igcs.simple_path, "rb") as f:
        filename = files.add_file("simple.igc", f)

    assert filename is not None
    assert os.path.isfile(files.filename_to_path(filename))

    john = users.john()
    igc = igcs.simple(owner=john, filename=filename)
    db_session.add(igc)
    db_session.commit()

    assert db_session.query(IGCFile).count() == 1
    assert db_session.query(IGCFile).get(igc.id).owner_id == john.id

    john.delete()
    db_session.commit()

    assert db_session.query(IGCFile).count() == 0
    assert not os.path.isfile(files.filename_to_path(filename))


def test_repr_is_str(db_session):
    john = users.john(last_name=u"Müller")
    db_session.add(john)
    db_session.commit()

    assert isinstance(repr(john), str)
    assert repr(john) == "<User: email=johnny@doe.com, display=John Müller>"


def test_hash_password():
    hash = User._hash_password(u"secret123", salt=b"abcdef")
    assert (
        hash
        == "bef57ec7f53a6d40beb640a780a639c83bc29ac8a9816f1fc6c5c6dcd93c4721272b82aa344691fb4037f20617b1d19212042e7e6cb39f4ba0dad95d8137104a"
    )
    assert is_unicode(hash)


def test_generate_tracking_key_uniqueness(db_session):
    john = users.john()
    db_session.add(john)
    db_session.commit()

    original_key = john.tracking_key
    assert original_key is not None

    jane = users.jane()
    db_session.add(jane)
    db_session.commit()

    assert jane.tracking_key is not None
    assert jane.tracking_key != original_key


def test_generate_tracking_key_retries_on_collision(db_session):
    john = users.john()
    db_session.add(john)
    db_session.commit()
    existing_key = john.tracking_key

    call_count = [0]
    unique_key = (existing_key + 1) & 0xFFFFFFFF
    real_urandom = os.urandom

    def mock_urandom(n):
        import struct

        if n == 4:
            call_count[0] += 1
            if call_count[0] == 1:
                return struct.pack("I", existing_key)
            else:
                return struct.pack("I", unique_key)
        return real_urandom(n)

    with patch("skylines.model.user.os.urandom", side_effect=mock_urandom):
        jane = users.jane()
        db_session.add(jane)
        db_session.commit()

    assert call_count[0] == 2
    assert jane.tracking_key == unique_key


def test_generate_tracking_key_raises_after_max_retries(db_session):
    john = users.john()
    db_session.add(john)
    db_session.commit()
    existing_key = john.tracking_key
    real_urandom = os.urandom

    def mock_urandom(n):
        import struct

        if n == 4:
            return struct.pack("I", existing_key)
        return real_urandom(n)

    with patch("skylines.model.user.os.urandom", side_effect=mock_urandom):
        with pytest.raises(RuntimeError) as exc_info:
            users.jane()

    assert "Failed to generate unique tracking_key" in str(exc_info.value)
