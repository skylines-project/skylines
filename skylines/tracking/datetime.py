from __future__ import absolute_import

from datetime import time


def ms_to_time(ms):
    """Convert milliseconds-since-midnight to a datetime.time.

    Wraps values >= 24h (86400000 ms) to fit within a single day, as allowed
    by XCSoar Protocol.hpp for flights spanning midnight.
    """
    ms = ms % (24 * 3600 * 1000)

    hour = int((ms / (1000 * 60 * 60)) % 24)
    minute = int((ms / (1000 * 60)) % 60)
    second = int((ms / 1000) % 60)
    millisecond = int(ms % 1000)

    return time(hour, minute, second, millisecond * 1000)
