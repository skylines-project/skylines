import re
from functools import wraps

from flask import current_app, request
from werkzeug.exceptions import BadRequest

# JSONP callback names: alphanumeric, underscore, dot, dollar sign.
# Uses \Z (not $) to reject trailing newlines. No empty dot-segments.
# Prevents script injection via the callback parameter.
CALLBACK_RE = re.compile(r"^[A-Za-z0-9_$]+(\.[A-Za-z0-9_$]+)*\Z")

# Dangerous JavaScript property names that must not appear as path segments.
# "constructor.constructor" resolves to the Function constructor, enabling
# arbitrary code execution even though it matches CALLBACK_RE.
CALLBACK_BLOCKED_SEGMENTS = frozenset(["constructor", "__proto__", "prototype"])


def validate_jsonp_callback(callback):
    """Validate a JSONP callback name. Raises BadRequest if invalid.

    Shared by the @jsonp decorator and the widgets views to avoid
    duplication of security-critical validation logic.
    """
    if not CALLBACK_RE.match(callback):
        raise BadRequest("The `callback` parameter contains invalid characters.")

    segments = callback.split(".")
    if any(seg in CALLBACK_BLOCKED_SEGMENTS for seg in segments):
        raise BadRequest("The `callback` parameter contains a forbidden name.")


def jsonp(func):
    """Wraps JSONified output for JSONP requests."""

    @wraps(func)
    def decorated_function(*args, **kwargs):
        callback = request.args.get("callback", False)
        if callback:
            validate_jsonp_callback(callback)

            data = func(*args, **kwargs).get_data(as_text=True)
            content = str(callback) + "(" + data + ")"
            mimetype = "application/javascript"
            return current_app.response_class(content, mimetype=mimetype)
        else:
            return func(*args, **kwargs)

    return decorated_function
