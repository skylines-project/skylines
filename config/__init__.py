import os

BASE_PATH = os.path.abspath(os.path.dirname(__file__))

DEFAULT_CONF_PATH = os.path.join(BASE_PATH, "default.py")
TESTING_CONF_PATH = os.path.join(BASE_PATH, "testing.py")


def to_envvar(path=None):
    """
    Loads the application configuration from a file.
    Returns the configuration or None if no configuration could be found.
    """

    if not path:
        return True

    path = os.path.abspath(path)
    if not os.path.exists(path):
        return

    os.environ["SKYLINES_CONFIG"] = path
    return True
