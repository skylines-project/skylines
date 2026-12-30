# flake8: noqa F821

import sys

from redis.exceptions import ConnectionError

try:
    from kombu.exceptions import OperationalError
except ImportError:
    # Celery 3 publishes Redis errors directly.
    BROKER_CONNECTION_ERRORS = (ConnectionError,)
else:
    # Celery 5 wraps them in Kombu's OperationalError.
    BROKER_CONNECTION_ERRORS = (ConnectionError, OperationalError)


def _xrange(*args, **kwargs):
    if sys.version_info[0] == 2:
        return xrange(*args, **kwargs)
    else:
        return range(*args, **kwargs)


if sys.version_info[0] == 2:
    binary_type = str
    text_type = unicode
else:
    binary_type = bytes
    text_type = str
