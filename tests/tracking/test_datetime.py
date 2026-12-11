import pytest
from datetime import time

from skylines.tracking.datetime import ms_to_time


@pytest.mark.parametrize(
    "ms,expected",
    [
        (0, time(0, 0, 0, 0)),
        (12 * 3600 * 1000 + 34 * 60 * 1000 + 56 * 1000 + 789, time(12, 34, 56, 789000)),
        (123.789, time(0, 0, 0, 123000)),
        (24 * 3600 * 1000, time(0, 0, 0, 0)),
        (24 * 3600 * 1000 + 1000, time(0, 0, 1, 0)),
        (24 * 3600 * 1000 + 3661789, time(1, 1, 1, 789000)),
        (2 * 24 * 3600 * 1000 + 12 * 3600 * 1000, time(12, 0, 0, 0)),
        (23 * 3600 * 1000 + 59 * 60 * 1000 + 59 * 1000 + 999, time(23, 59, 59, 999000)),
        (1, time(0, 0, 0, 1000)),
    ],
    ids=[
        "zero",
        "hms_with_ms",
        "fractional_truncated",
        "24h_wraps",
        "24h_plus_1s",
        "24h_plus_offset",
        "multiday_wraps",
        "max_precision",
        "single_ms",
    ],
)
def test_ms_to_time(ms, expected):
    """ms_to_time converts milliseconds-since-midnight to datetime.time"""
    assert ms_to_time(ms) == expected
