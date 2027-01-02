from functools import wraps

import redis
from flask import current_app, jsonify, request

# Lua script: atomically INCR and set expiry only if no TTL exists.
# Prevents immortal keys if the process dies between INCR and EXPIRE.
_INCR_WITH_TTL = """
local count = redis.call('INCR', KEYS[1])
if redis.call('TTL', KEYS[1]) < 0 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""


def _get_client():
    """Get or create the Redis client with timeouts for fail-open behavior."""
    client = current_app.extensions.get("rate_limit_redis")
    if client is None:
        client = redis.Redis.from_url(
            current_app.config["BROKER_URL"],
            socket_connect_timeout=1,
            socket_timeout=2,
        )
        current_app.extensions["rate_limit_redis"] = client
    return client


def rate_limit(endpoint, limit=5, window=15 * 60, key_func=None):
    """Limit requests per client IP using a Redis fixed-window counter.

    Fails open: if Redis is unavailable or misconfigured, the request is
    allowed through. Rate limiting is defense-in-depth and should not take
    down authentication during a Redis outage.

    Args:
        endpoint: Base name for the Redis key.
        limit: Max requests per window.
        window: Window size in seconds.
        key_func: Optional callable(request) -> str|None to customize the key
                  suffix. Return None to skip rate limiting for this request.
    """

    def decorator(func):
        @wraps(func)
        def decorated(*args, **kwargs):
            try:
                suffix = key_func(request) if key_func else request.remote_addr
                if suffix is None:
                    return func(*args, **kwargs)

                client = _get_client()
                key = "rate_limit:{}:{}".format(endpoint, suffix)
                count = client.eval(_INCR_WITH_TTL, 1, key, window)

                if count > limit:
                    return (
                        jsonify(error="rate-limit-exceeded"),
                        429,
                        {"Retry-After": str(window)},
                    )
            except (redis.RedisError, ValueError, KeyError) as e:
                current_app.logger.warning("Rate limit error, failing open: %s", e)

            return func(*args, **kwargs)

        return decorated

    return decorator
