# -*- coding: utf-8 -*-

import pytest

from skylines.lib.string import normalize_whitespace, import_ascii, import_alnum


def test_normalize_whitespace():
    assert normalize_whitespace(b"abc def"), b"abc def"
    assert normalize_whitespace(b"  abc def  "), b"abc def"
    assert normalize_whitespace(b"abc   def"), b"abc   def"
    assert normalize_whitespace(b"abc\ndef"), b"abc def"
    assert normalize_whitespace(b"abc \r\ndef  "), b"abc   def"

    with pytest.raises(AssertionError):
        normalize_whitespace(None)
    with pytest.raises(AssertionError):
        normalize_whitespace(5)
    with pytest.raises(AssertionError):
        normalize_whitespace([])


def test_import_ascii():
    assert import_ascii(b"abc def"), "abc def"
    assert import_ascii("abc äöü def".encode("utf-8")), "abc  def"
    assert import_ascii(b"abc +-. def"), "abc +-. def"

    with pytest.raises(AssertionError):
        import_ascii("abc def")
    with pytest.raises(AssertionError):
        import_ascii(None)


def test_import_alnum():
    assert import_alnum(b"abc def"), "abcdef"
    assert import_alnum(b"abc +-. def"), "abcdef"

    with pytest.raises(AssertionError):
        import_alnum("abc def")
    with pytest.raises(AssertionError):
        import_alnum(None)
