# -*- coding: utf-8 -*-
from skylines.lib.changelog import parse_latest_release


SAMPLE = u"""# Changelog

## [0.2.2] - Unreleased

### Added

- First new thing
- Second new thing
- Third new thing
- Fourth new thing

## [0.2.1] - 2026-12-12

### Fixed

- Older fix
"""


def test_parse_latest_release_takes_first_section_and_caps_items():
    latest = parse_latest_release(SAMPLE)

    assert latest["title"] == u"0.2.2 — Unreleased"
    assert latest["items"] == [
        u"First new thing",
        u"Second new thing",
        u"Third new thing",
    ]


def test_parse_latest_release_respects_max_items():
    latest = parse_latest_release(SAMPLE, max_items=2)
    assert latest["items"] == [u"First new thing", u"Second new thing"]


def test_parse_latest_release_returns_none_without_headings():
    assert parse_latest_release(u"No releases here\n") is None


def test_parse_latest_release_handles_heading_without_date():
    latest = parse_latest_release(u"## [1.0.0]\n\n- Only bullet\n")
    assert latest == {u"title": u"1.0.0", u"items": [u"Only bullet"]}
