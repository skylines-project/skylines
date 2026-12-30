import pytest

import config
from skylines import create_frontend_app


@pytest.fixture(scope="session")
def app():
    """Frontend Flask app with LiveTrack24, files and widget blueprints."""
    return create_frontend_app(config.TESTING_CONF_PATH)


@pytest.fixture
def client(app):
    with app.test_client(use_cookies=False) as client:
        yield client
